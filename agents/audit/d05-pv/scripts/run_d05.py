"""Chaîne D05 : magasin de PV → agent → synthese.json → .xlsx du masque.

    # 1. PDF → magasin JSONL (hors du dépôt), compteurs seulement
    docker compose run --rm -T -v <pdf>:/pdf:ro -v <travail>:/travail \\
        agent-audit-d05-pv uv run --script scripts/convert_real_pdfs.py \\
        /pdf /travail/pv.jsonl
    # 2. Agent, puis Excel
    docker compose run --rm -T -v <travail>:/travail agent-audit-d05-pv \\
        python agents/audit/d05-pv/scripts/run_d05.py /travail/pv.jsonl /travail

Écrit dans le dossier de sortie `synthese.json` (les lignes du masque et les
points à vérifier, valeurs telles que recopiées) puis `synthese-pv-D05.xlsx`
(par `ecrire_excel.py`, qui convertit la date et contrôle la numérotation).
Un PV dont la sortie est inutilisable donne quand même une ligne, « non
indiqué », avec la raison dans les points à vérifier.

Il traite de vrais PV : il n'affiche que des numéros et des compteurs,
jamais un nom de fichier ni une valeur. Il refuse d'écrire dans le dépôt et
n'écrase aucun fichier. La validation est toujours en mode refus.
"""

import argparse
import importlib.util
import json
import logging
import sys
from pathlib import Path

from agent.client import OpenAICompatibleClient
from agent.config import loadConfig
from agent.errors import ConfigError, DocumentStoreError, ModelCallError
from agent.loop import MAX_ITERATIONS
from agent.toolbox import DocumentStore

AGENT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PROMPT = AGENT_DIR / "prompts/agent_v3.md"
JSON_NAME = "synthese.json"
XLSX_NAME = "synthese-pv-D05.xlsx"


def _load(name: str):
    """Un module voisin, chargé par son chemin."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d05 = _load("d05")
excel = _load("ecrire_excel")


def buildParser() -> argparse.ArgumentParser:
    """Décrit les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description="Chaîne D05 : PV → masque Excel.")
    parser.add_argument("documents", type=Path, help="Magasin JSONL des PV.")
    parser.add_argument("sortie", type=Path, help="Dossier de sortie, hors du dépôt.")
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    return parser


def run(argv: list[str] | None = None, client=None) -> int:
    """Point d'entrée, testable avec un client injecté. Rend le code de sortie."""
    args = buildParser().parse_args(argv)
    outputDir = args.sortie.resolve()
    jsonPath, xlsxPath = outputDir / JSON_NAME, outputDir / XLSX_NAME
    if excel.REPO_ROOT is not None and outputDir.is_relative_to(excel.REPO_ROOT):
        print("Refusé : le dossier de sortie est dans le dépôt.", file=sys.stderr)
        return 1
    if not outputDir.is_dir():
        print("Refusé : dossier de sortie introuvable.", file=sys.stderr)
        return 1
    if jsonPath.exists() or xlsxPath.exists():
        print("Refusé : une sortie existe déjà dans ce dossier.", file=sys.stderr)
        return 1
    try:
        store = DocumentStore.fromFile(args.documents)
        systemPrompt = args.prompt.read_text(encoding="utf-8")
    except (DocumentStoreError, OSError) as error:
        print(f"Refusé : entrée illisible ({type(error).__name__}).", file=sys.stderr)
        return 1

    if client is None:
        try:
            config = loadConfig()
        except ConfigError as error:
            print(f"Configuration : {error}", file=sys.stderr)
            return 1
        logging.basicConfig(level=config.logLevel, format="%(levelname)s %(message)s")
        client = OpenAICompatibleClient(
            baseUrl=config.baseUrl,
            model=config.model,
            apiKey=config.apiKey,
            maxOutputTokens=d05.MAX_OUTPUT_TOKENS,
        )

    names = store.listNames()
    print(
        f"PV à relever : {len(names)}. "
        f"Jusqu'à {MAX_ITERATIONS * len(names)} appels au LLM."
    )
    rows, checks = [], []
    for number, name in enumerate(names, start=1):
        try:
            minutesRun = d05.runOnDocument(client, store, systemPrompt, name)
        except ModelCallError as error:
            print(f"PV {number} : appel modèle échoué ({type(error).__name__}).")
            return 1
        row, rowChecks = d05.maskRow(minutesRun)
        rows.append(row)
        checks += rowChecks
        status = "OK" if minutesRun.usable else "INUTILISABLE"
        print(
            f"PV {number} : {minutesRun.trace.stepCount} tour(s), "
            f"{'TRONQUÉ' if minutesRun.truncated else 'lu en entier'}, {status}, "
            f"{len(row['resolutions'])} résolutions"
        )

    jsonPath.write_text(
        json.dumps(
            {"pv": rows, "points_a_verifier": checks}, ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    jsonPath.chmod(0o600)
    code = excel.run([str(jsonPath), str(xlsxPath)])
    if xlsxPath.exists():
        xlsxPath.chmod(0o600)
    return code


if __name__ == "__main__":
    raise SystemExit(run())
