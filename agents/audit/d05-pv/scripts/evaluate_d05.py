"""Évalue l'agent D05 sur les PV inventés et écrit un fichier de run daté.

    docker compose run --rm -T agent-audit-d05-pv \\
        python agents/audit/d05-pv/scripts/evaluate_d05.py --limite 2
    docker compose run --rm -T agent-audit-d05-pv \\
        python agents/audit/d05-pv/scripts/evaluate_d05.py --etiquette v1-reference

Notation contre `exemples/corrige.json` (les 6 PV du seuil) et
`exemples/corrige_hors_seuil.json` (PV long, consigne cachée), rapportés
séparément. Le seuil de la fiche se lit dans `resultats.seuil.seuil_tenu`,
sur deux runs. Le run ne contient que des compteurs : jamais une valeur
relevée. Le détail par PV s'affiche (noms de champ, jamais de valeur).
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
    MAX_OUTPUT_TOKENS,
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
DEFAULT_PROMPT = AGENT_DIR / "prompts/agent_v1.md"
DEFAULT_DOCUMENTS = EXAMPLES / "pv_d05.jsonl"
THRESHOLD_SET = EXAMPLES / "corrige.json"
OUTSIDE_SET = EXAMPLES / "corrige_hors_seuil.json"
RUNS_DIR = AGENT_DIR / "evaluations/runs"


def _load(name: str):
    """Un module voisin, chargé par son chemin."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d05 = _load("d05")


def loadCases() -> list[tuple[str, dict]]:
    """(« seuil » ou « hors_seuil », ligne du corrigé), dans l'ordre du jeu."""
    cases = []
    for label, path in (("seuil", THRESHOLD_SET), ("hors_seuil", OUTSIDE_SET)):
        for row in json.loads(path.read_text(encoding="utf-8"))["pv"]:
            cases.append((label, row))
    return cases


def buildParser() -> argparse.ArgumentParser:
    """Décrit les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description="Évalue l'agent D05.")
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--documents", type=Path, default=DEFAULT_DOCUMENTS)
    parser.add_argument("--etiquette", default="run")
    parser.add_argument(
        "--limite", type=int, default=None, help="N'évalue que les N premiers PV."
    )
    return parser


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

    try:
        documents = DocumentStore.fromFile(args.documents)
        systemPrompt = args.prompt.read_text(encoding="utf-8")
    except (DocumentStoreError, OSError) as error:
        print(f"Données : {error}", file=sys.stderr)
        return 1
    cases = loadCases()
    if args.limite is not None:
        cases = cases[: args.limite]

    client = OpenAICompatibleClient(
        baseUrl=config.baseUrl, model=config.model, apiKey=config.apiKey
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

    grades: dict[str, list] = {"seuil": [], "hors_seuil": []}
    steps, latencies, tokens = [], [], []
    inputTokens = outputTokens = 0
    for label, expected in cases:
        name = Path(expected["fichier"]).stem
        try:
            # Magasin neuf pour chaque PV : aucun cas n'influence le suivant.
            store = DocumentStore.fromFile(args.documents)
            minutesRun = d05.runOnDocument(client, store, systemPrompt, name)
        except ModelCallError as error:
            print(f"{name} : appel modèle échoué — {error}", file=sys.stderr)
            return 1
        grade = d05.gradeRun(minutesRun, expected, documents.documents[name])
        grades[label].append(grade)
        trace = minutesRun.trace
        steps.append(float(trace.stepCount))
        latencies.append(trace.latencySeconds)
        inputTokens += trace.usage.inputTokens
        outputTokens += trace.usage.outputTokens
        tokens.append(trace.usage.inputTokens + trace.usage.outputTokens)
        print(f"  {name} [{label}] {trace.stepCount} tour(s) {describe(grade)}")

    results = {label: d05.summarizeGrades(g) for label, g in grades.items() if g}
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
        "nb_pv": len(cases),
        "parametres": {
            "max_iterations": MAX_ITERATIONS,
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "max_pv_chars": d05.MAX_PV_CHARS,
            "reflexion": REASONING_EFFORT,
            "garder_reflexion": KEEP_REASONING_IN_HISTORY,
            "approbation": "refus",
        },
        "resultats": results,
        "commentaire": "",
    }
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    runPath = RUNS_DIR / f"{run['date']}-d05-{args.etiquette}.json"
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
    print("Remplir le champ « commentaire » avant de commiter.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
