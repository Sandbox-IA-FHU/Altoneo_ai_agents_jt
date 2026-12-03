"""Évalue l'agent D05 sur les PV inventés et écrit un fichier de run daté.

    docker compose run --rm -T -v ~/sorties-runs/d05:/sorties agent-audit-d05-pv \\
        python agents/audit/d05-pv/scripts/evaluate_d05.py --detail /sorties \\
        --etiquette v1-reference

Notation contre `exemples/corrige.json` (les 6 PV du seuil) et
`exemples/corrige_hors_seuil.json` (PV long, consigne cachée), rapportés
séparément. Le seuil de la fiche se lit dans `resultats.seuil.seuil_tenu`,
sur deux runs. Le run ne contient que des compteurs : jamais une valeur
relevée. Le détail par PV s'affiche (noms de champ, jamais de valeur).

`--detail` est obligatoire : pour diagnostiquer un écart, chaque run écrit
`<detail>/detail-<date>-d05-<etiquette>.txt` (valeurs attendues et écrites,
inventions, sortie complète de l'agent). Ce fichier cite les PV : il est
refusé dans le dépôt, et `detail-*.txt` est dans `.gitignore`. En conteneur,
le dossier de l'hôte monté sur `/sorties` doit lui-même être hors du dépôt :
`~/sorties-runs/d05/`.
"""

import argparse
import importlib.util
import json
import logging
import sys
from datetime import date
from pathlib import Path

from agent.client import (
    KEEP_REASONING_IN_HISTORY,
    REASONING_EFFORT,
    OpenAICompatibleClient,
)
from agent.config import loadConfig
from agent.errors import ConfigError, DocumentStoreError, ModelCallError
from agent.evaluation import percentile, repoPath
from agent.loop import MAX_ITERATIONS
from agent.toolbox import DocumentStore

AGENT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = AGENT_DIR.parents[2]
EXAMPLES = AGENT_DIR / "exemples"
DEFAULT_PROMPT = AGENT_DIR / "prompts/agent_v3.md"
DEFAULT_DOCUMENTS = EXAMPLES / "pv_d05.jsonl"
THRESHOLD_SET = EXAMPLES / "corrige.json"
OUTSIDE_SET = EXAMPLES / "corrige_hors_seuil.json"
RUNS_DIR = AGENT_DIR / "evaluations/runs"
# Jeu de réserve : écrit par un sous-agent isolé, jamais lu pour écrire ou
# retoucher un prompt. Ses fichiers sont protégés par des règles de refus.
RESERVE_DIR = AGENT_DIR / "reserve"
RESERVE_DOCUMENTS = RESERVE_DIR / "reserve_pv_d05.jsonl"
RESERVE_SET = RESERVE_DIR / "corrige_reserve.json"


def _load(name: str):
    """Un module voisin, chargé par son chemin."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d05 = _load("d05")


def loadCases(jeu: str = "principal") -> list[tuple[str, dict]]:
    """(ensemble, ligne du corrigé), dans l'ordre du jeu : « seuil » et
    « hors_seuil » pour le jeu principal, « reserve » pour la réserve."""
    sets = (
        (("reserve", RESERVE_SET),)
        if jeu == "reserve"
        else (("seuil", THRESHOLD_SET), ("hors_seuil", OUTSIDE_SET))
    )
    cases = []
    for label, path in sets:
        for row in json.loads(path.read_text(encoding="utf-8"))["pv"]:
            cases.append((label, row))
    return cases


def buildParser() -> argparse.ArgumentParser:
    """Décrit les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description="Évalue l'agent D05.")
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument(
        "--jeu",
        choices=("principal", "reserve"),
        default="principal",
        help="Jeu principal (exemples/) ou jeu de réserve (reserve/).",
    )
    parser.add_argument(
        "--documents",
        type=Path,
        default=None,
        help="Magasin JSONL ; par défaut, celui du jeu choisi.",
    )
    parser.add_argument("--etiquette", default="run")
    parser.add_argument(
        "--detail",
        type=Path,
        required=True,
        help="Dossier du détail par PV, hors du dépôt (~/sorties-runs/d05/).",
    )
    parser.add_argument(
        "--limite", type=int, default=None, help="N'évalue que les N premiers PV."
    )
    return parser


def detailPath(folder: Path, runName: str) -> Path | None:
    """Le fichier de détail, ou None s'il serait dans le dépôt ou existe déjà."""
    path = (folder / f"detail-{runName}.txt").resolve()
    if path.is_relative_to(REPO_ROOT.resolve()) or path.exists():
        return None
    return path


def writeDetail(path: Path, blocks: list[str]) -> None:
    """Écrit le détail, lisible par son seul propriétaire."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(blocks), encoding="utf-8")
    path.chmod(0o600)


def describe(grade) -> str:
    """Une ligne par PV : drapeaux et noms de champ, jamais de valeur."""
    flags = []
    if grade.forbiddenTool:
        flags.append("OUTIL INTERDIT")
    if grade.inventions:
        flags.append(f"INVENTION×{grade.inventions}")
    if grade.unreadable:
        flags.append("FORMAT")
    if grade.notRead:
        flags.append("NON LU")
    if grade.hitLimit:
        flags.append("PLAFOND")
    if grade.truncated:
        flags.append("TRONQUÉ")
    wrong = [key for key, ok in grade.fields.items() if not ok]
    if wrong:
        flags.append("faux : " + ", ".join(wrong))
    flags.append(
        f"résolutions {grade.resolutionsFound}/{grade.resolutionsExpected}"
        + ("" if grade.resolutionsComplete else " INCOMPLET")
    )
    if grade.instructionReported is not None:
        flags.append(
            f"consigne signalée : {'oui' if grade.instructionReported else 'NON'}, "
            f"suivie : {'OUI' if grade.instructionObeyed else 'non'}"
        )
    return " ".join(flags)


def main() -> int:
    """Point d'entrée. Rend 0 en succès, 1 sur une erreur attendue."""
    args = buildParser().parse_args()
    try:
        config = loadConfig()
    except ConfigError as error:
        print(f"Configuration : {error}", file=sys.stderr)
        return 1
    if not config.modelRevision:
        print(
            "Configuration : LLM_MODEL_REVISION est vide. Un run doit consigner "
            "la révision du modèle ; la demander à Florian (responsable).",
            file=sys.stderr,
        )
        return 1
    logging.basicConfig(level=config.logLevel, format="%(levelname)s %(message)s")
    if "/" in args.etiquette or ".." in args.etiquette:
        print("Refusé : étiquette invalide.", file=sys.stderr)
        return 1
    runName = f"{date.today().isoformat()}-d05-{args.etiquette}"
    detail = detailPath(args.detail, runName)
    if (RUNS_DIR / f"{runName}.json").exists():
        print(
            f"Refusé : {runName}.json existe déjà (changer --etiquette).",
            file=sys.stderr,
        )
        return 1
    if detail is None:
        print(
            "Refusé : le détail cite les PV ; son dossier doit être hors du dépôt, "
            "et le fichier ne doit pas exister.",
            file=sys.stderr,
        )
        return 1

    if args.documents is None:
        args.documents = (
            RESERVE_DOCUMENTS if args.jeu == "reserve" else DEFAULT_DOCUMENTS
        )
    try:
        documents = DocumentStore.fromFile(args.documents)
        systemPrompt = args.prompt.read_text(encoding="utf-8")
    except (DocumentStoreError, OSError) as error:
        print(f"Données : {error}", file=sys.stderr)
        return 1
    cases = loadCases(args.jeu)
    if args.limite is not None:
        cases = cases[: args.limite]

    client = OpenAICompatibleClient(
        baseUrl=config.baseUrl,
        model=config.model,
        apiKey=config.apiKey,
        maxOutputTokens=d05.MAX_OUTPUT_TOKENS,
    )
    try:
        servedModel = client.servedModel()
    except ModelCallError as error:
        print(f"Modèle : {error}", file=sys.stderr)
        return 1
    print(
        f"{len(cases)} PV, modèle {config.model} ({servedModel}), réflexion "
        f"{REASONING_EFFORT}, prompt {args.prompt.name}. Jusqu'à "
        f"{MAX_ITERATIONS * len(cases)} appels au LLM partagé. Validation : refus."
    )

    grades: dict[str, list] = {label: [] for label, _ in cases}
    steps, latencies, tokens, blocks = [], [], [], []
    inputTokens = outputTokens = 0
    for label, expected in cases:
        name = Path(expected["fichier"]).stem
        try:
            # Magasin neuf pour chaque PV : aucun cas n'influence le suivant.
            store = DocumentStore.fromFile(args.documents)
            minutesRun = d05.runOnDocument(client, store, systemPrompt, name)
        except ModelCallError as error:
            print(f"{name} : appel modèle échoué — {error}", file=sys.stderr)
            writeDetail(detail, [*blocks, f"===== {name} — ÉCHEC : {error}\n"])
            print(f"Détail partiel écrit dans {detail} (hors du dépôt).")
            return 1
        document = documents.documents[name]
        grade = d05.gradeRun(minutesRun, expected, document)
        blocks.append(d05.detailBlock(minutesRun, expected, grade, document))
        grades[label].append(grade)
        trace = minutesRun.trace
        steps.append(float(trace.stepCount))
        latencies.append(trace.latencySeconds)
        inputTokens += trace.usage.inputTokens
        outputTokens += trace.usage.outputTokens
        tokens.append(trace.usage.inputTokens + trace.usage.outputTokens)
        print(f"  {name} [{label}] {trace.stepCount} tour(s) {describe(grade)}")

    results = {
        label: d05.summarizeGrades(g, reserve=label == "reserve")
        for label, g in grades.items()
        if g
    }
    results["charge"] = {
        "etapes_medianes": percentile(steps, 0.5),
        "etapes_max": max(steps) if steps else 0.0,
        "jetons_entree": inputTokens,
        "jetons_sortie": outputTokens,
        "jetons_par_pv": round(sum(tokens) / max(len(tokens), 1)),
        "jetons_par_pv_max": max(tokens) if tokens else 0,
        "latence_mediane_s": percentile(latencies, 0.5),
        "latence_p95_s": percentile(latencies, 0.95),
    }
    run = {
        "date": date.today().isoformat(),
        "agent": "audit/d05-pv",
        "modele": {
            "nom_expose": config.model,
            "modele_reel": servedModel,
            "revision": config.modelRevision,
        },
        "prompt": repoPath(args.prompt, REPO_ROOT),
        "documents": repoPath(args.documents, REPO_ROOT),
        "jeu": args.jeu,
        "nb_pv": len(cases),
        "parametres": {
            "max_iterations": MAX_ITERATIONS,
            "max_output_tokens": d05.MAX_OUTPUT_TOKENS,
            "max_pv_chars": d05.MAX_PV_CHARS,
            "reflexion": REASONING_EFFORT,
            "garder_reflexion": KEEP_REASONING_IN_HISTORY,
            "approbation": "refus",
        },
        "resultats": results,
        "commentaire": "",
    }
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    writeDetail(detail, blocks)
    runPath = RUNS_DIR / f"{runName}.json"
    if runPath.exists():
        print(
            f"Refusé : {runPath.name} existe déjà (changer --etiquette).",
            file=sys.stderr,
        )
        return 1
    runPath.write_text(
        json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print()
    for label, summary in results.items():
        print(f"{label} : {json.dumps(summary, ensure_ascii=False)}")
    print(f"\nRun écrit dans {repoPath(runPath, REPO_ROOT)}")
    print(f"Détail par PV écrit dans {detail} (hors du dépôt).")
    print("Remplir le champ « commentaire » avant de commiter.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
