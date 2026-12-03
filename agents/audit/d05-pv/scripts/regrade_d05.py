"""Re-note un run D05 depuis son fichier de détail, sans relancer le modèle.

    docker compose run --rm -T -v ~/sorties-runs/d05:/sorties:ro \\
        agent-audit-d05-pv python agents/audit/d05-pv/scripts/regrade_d05.py \\
        --jeu reserve /sorties/detail-2026-12-03-d05-v3-reserve.txt

Sert quand le contrôle change après une mesure (bug corrigé) : la sortie de
l'agent, gardée dans le détail, est notée de nouveau par le code actuel. Les
drapeaux de la trace (tours, outils, coupe, plafond, lecture) sont relus dans
l'en-tête de chaque bloc. N'affiche que des compteurs, comme le fichier de
run : jamais une valeur, et n'écrit rien.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

from agent.toolbox import DocumentStore


def _load(name: str):
    """Un module voisin, chargé par son chemin."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d05 = _load("d05")
evaluation = _load("evaluate_d05")

_HEADER = re.compile(r"^===== (\S+) — (\d+) tour\(s\), outils \[(.*?)\], (.*)$")
_OUTPUT_MARK = "--- sortie de l'agent ---\n"


def readDetail(text: str) -> dict[str, tuple[d05.Grade, dict | None]]:
    """Par PV : la note portant les drapeaux de la trace, et la sortie lue."""
    blocks = {}
    for block in re.split(r"^(?====== )", text, flags=re.M):
        header, _, rest = block.partition("\n")
        match = _HEADER.match(header)
        if not match or _OUTPUT_MARK not in block:
            continue
        name, _, tools, flags = match.groups()
        grade = d05.Grade(caseId=name)
        grade.hitLimit = "PLAFOND" in flags
        grade.notRead = "NON LU" in flags
        grade.truncated = "TRONQUÉ" in flags
        grade.forbiddenTool = any(
            tool != d05.READ_TOOL for tool in re.findall(r"'([^']*)'", tools)
        )
        finalText = rest.partition(_OUTPUT_MARK)[2]
        blocks[name] = (grade, None if grade.hitLimit else d05.readOutput(finalText))
    return blocks


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée. Rend 0, ou 1 si un détail est incomplet."""
    parser = argparse.ArgumentParser(description="Re-note un run D05 sans LLM.")
    parser.add_argument("--jeu", choices=("principal", "reserve"), default="principal")
    parser.add_argument("details", type=Path, nargs="+")
    args = parser.parse_args(argv)

    cases = evaluation.loadCases(args.jeu)
    store = DocumentStore.fromFile(
        evaluation.RESERVE_DOCUMENTS
        if args.jeu == "reserve"
        else evaluation.DEFAULT_DOCUMENTS
    )
    code = 0
    for path in args.details:
        blocks = readDetail(path.read_text(encoding="utf-8"))
        grades: dict[str, list] = {label: [] for label, _ in cases}
        for label, expected in cases:
            name = Path(expected["fichier"]).stem
            if name not in blocks:
                print(f"{path.name} : {name} absent du détail.", file=sys.stderr)
                code = 1
                continue
            grade, output = blocks[name]
            grade.caseId = str(expected["fichier"])
            grades[label].append(
                d05.gradeOutput(grade, output, expected, store.documents[name])
            )
        print(path.name)
        for label, found in grades.items():
            summary = d05.summarizeGrades(found, reserve=label == "reserve")
            print(f"  {label} : {json.dumps(summary, ensure_ascii=False)}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
