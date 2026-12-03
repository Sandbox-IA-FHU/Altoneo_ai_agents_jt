"""Écrit le masque D05 (onglet A3) en .xlsx, à partir du JSON des PV.

    python agents/audit/d05-pv/scripts/ecrire_excel.py synthese.json synthese.xlsx

Appelé aussi par run_d05.py, en fin de chaîne. `openpyxl` est une dépendance
du projet : l'image écrit le .xlsx.

Une ligne par PV : Date PV | Nature de l'AG | N° folio | Nbre de présents |
Nbre de représentés | Commentaires. **Date PV** : le modèle recopie la date
telle qu'écrite, le code la convertit ici en JJ/MM/AAAA ; si la conversion
échoue, le texte est gardé et un point à vérifier est ajouté. Les autres
valeurs sont recopiées telles que le JSON les donne ; la colonne
Commentaires est assemblée ici, une résolution
par ligne de la cellule : « 1. Objet : décision, montants, résultat du vote ».
Une seconde feuille liste les points à vérifier : ceux de l'agent, puis ceux
des contrôles du script.

Contrôle : les résolutions de chaque PV sont numérotées 1, 2, 3… sans trou
ni désordre. Un écart est signalé, jamais corrigé : le fichier est écrit tel
quel, et l'écart est ajouté aux points à vérifier.

Il traite des PV réels : il n'affiche que des compteurs et des statuts,
jamais une valeur du PV. Il n'écrase aucun fichier et refuse d'écrire dans
le dépôt Git qui le contient.

Codes de sortie : 0 aucun écart ; 1 entrée refusée, rien n'est écrit ;
2 fichier écrit, avec au moins un écart de numérotation ou une date non
convertie.
"""

import argparse
import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from agent.amounts import parseDate

NOT_GIVEN = "non indiqué"
MASK_SHEET = "A3"
CHECKS_SHEET = "Points à vérifier"
COLUMNS = [
    ("date_pv", "Date PV", 16),
    ("nature", "Nature de l'AG", 30),
    ("folio", "N° folio", 10),
    ("presents", "Nbre de présents", 12),
    ("representes", "Nbre de représentés", 14),
]
COMMENTS_HEADER, COMMENTS_WIDTH = "Commentaires", 100
TEXT_FIELDS = [key for key, _, _ in COLUMNS]
RESOLUTION_FIELDS = ["objet", "decision", "vote"]


class InputError(Exception):
    """JSON refusé. Le message ne cite jamais une valeur du PV."""


def _repositoryRoot(start: Path) -> Path | None:
    """Le dépôt Git qui contient le script, s'il y en a un (absent une fois déployé)."""
    return next((p for p in start.parents if (p / ".git").exists()), None)


REPO_ROOT = _repositoryRoot(Path(__file__).resolve())


def validate(data: object) -> list[dict]:
    """Vérifie la forme du JSON ; rend la liste des PV."""
    if not isinstance(data, dict) or not isinstance(data.get("pv"), list):
        raise InputError("clé « pv » absente ou qui n'est pas une liste")
    if not isinstance(data.get("points_a_verifier", []), list):
        raise InputError("« points_a_verifier » n'est pas une liste")
    for index, minutes in enumerate(data["pv"], start=1):
        if not isinstance(minutes, dict):
            raise InputError(f"PV {index} : objet attendu")
        for key in [*TEXT_FIELDS, "resolutions"]:
            if key not in minutes:
                raise InputError(f"PV {index} : clé « {key} » absente")
        for key in TEXT_FIELDS:
            if not isinstance(minutes[key], str) or not minutes[key].strip():
                raise InputError(f"PV {index} : « {key} » vide ou non textuel")
        if not isinstance(minutes["resolutions"], list):
            raise InputError(f"PV {index} : « resolutions » n'est pas une liste")
        for position, resolution in enumerate(minutes["resolutions"], start=1):
            if not isinstance(resolution, dict) or not isinstance(
                resolution.get("numero"), int
            ):
                raise InputError(
                    f"PV {index}, résolution {position} : numéro entier attendu"
                )
            for key in RESOLUTION_FIELDS:
                if (
                    not isinstance(resolution.get(key), str)
                    or not resolution[key].strip()
                ):
                    raise InputError(
                        f"PV {index}, résolution {position} : « {key} » vide"
                    )
    return data["pv"]


def formatDate(text: str) -> str | None:
    """« 18 juin 2026 » ou « 18/06/2026 » → « 18/06/2026 » ; `None` si illisible.

    Une seule date doit être lue : un texte qui en contient deux, ou aucune
    (date en toutes lettres, « non indiqué »), n'est pas converti.
    """
    parsed = parseDate(text)
    return parsed.strftime("%d/%m/%Y") if parsed else None


def numberingGaps(resolutions: list[dict]) -> list[str]:
    """Écarts à la suite 1, 2, 3… ; ne cite que des numéros."""
    if not resolutions:
        return ["aucune résolution"]
    gaps = []
    for expected, resolution in enumerate(resolutions, start=1):
        if resolution["numero"] != expected:
            gaps.append(
                f"résolution {expected} attendue, {resolution['numero']} trouvée"
            )
            break  # le premier écart suffit : la suite est décalée
    return gaps


def formatComments(resolutions: list[dict]) -> str:
    """« 1. Objet : décision, montants, résultat du vote », une par ligne."""
    lines = []
    for resolution in resolutions:
        parts = [resolution["decision"]]
        amounts = str(resolution.get("montants") or "").strip()
        if amounts and amounts != NOT_GIVEN:
            parts.append(amounts)
        parts.append(resolution["vote"])
        lines.append(
            f"{resolution['numero']}. {resolution['objet']} : " + ", ".join(parts)
        )
    return "\n".join(lines)


def buildWorkbook(minutesList: list[dict], checks: list[tuple[str, str]]) -> Workbook:
    """Le classeur : le masque, puis les points à vérifier."""
    workbook = Workbook()
    mask = workbook.active
    mask.title = MASK_SHEET
    mask.append([label for _, label, _ in COLUMNS] + [COMMENTS_HEADER])
    for minutes in minutesList:
        values = [minutes[key] for key in TEXT_FIELDS]
        values[0] = formatDate(values[0]) or values[0]
        mask.append([*values, formatComments(minutes["resolutions"])])
    widths = [width for _, _, width in COLUMNS] + [COMMENTS_WIDTH]
    for column, width in zip("ABCDEF", widths, strict=True):
        mask.column_dimensions[column].width = width
    for cell in mask[1]:
        cell.font = Font(bold=True)
    for row in mask.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    mask.freeze_panes = "A2"
    _neverFormulas(mask)

    sheet = workbook.create_sheet(CHECKS_SHEET)
    sheet.append(["PV", "Point à vérifier"])
    for source, point in checks:
        sheet.append([source, point])
    sheet.column_dimensions["A"].width = 40
    sheet.column_dimensions["B"].width = 100
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    _neverFormulas(sheet)
    return workbook


def _neverFormulas(sheet) -> None:
    """Un texte recopié d'un PV qui commence par « = » reste du texte."""
    for row in sheet.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"


def buildParser() -> argparse.ArgumentParser:
    """Décrit les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description="Écrit le masque D05 en .xlsx.")
    parser.add_argument(
        "entree", type=Path, help="JSON des PV (sortie de l'agent rassemblée)."
    )
    parser.add_argument("sortie", type=Path, help="Fichier .xlsx à écrire.")
    return parser


def run(argv: list[str] | None = None) -> int:
    """Point d'entrée, testable. Rend le code de sortie."""
    args = buildParser().parse_args(argv)
    output = args.sortie.resolve()
    try:
        if output.suffix.lower() != ".xlsx":
            raise InputError("la sortie doit être un fichier .xlsx")
        if REPO_ROOT is not None and output.is_relative_to(REPO_ROOT):
            raise InputError("la sortie est dans le dépôt")
        if output.exists():
            raise InputError("le fichier de sortie existe déjà")
        if not output.parent.is_dir():
            raise InputError("dossier de sortie introuvable")
        try:
            data = json.loads(args.entree.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise InputError(f"JSON illisible ({type(error).__name__})") from error
        minutesList = validate(data)
    except InputError as error:
        print(f"Refusé : {error}. Rien n'est écrit.", file=sys.stderr)
        return 1

    checks: list[tuple[str, str]] = []
    for point in data.get("points_a_verifier", []):
        if isinstance(point, dict):
            checks.append((str(point.get("fichier", "")), str(point.get("point", ""))))
        else:
            checks.append(("", str(point)))
    agentChecks = len(checks)

    print(f"PV lus : {len(minutesList)}")
    gapCount = 0
    dateCount = 0
    for index, minutes in enumerate(minutesList, start=1):
        gaps = numberingGaps(minutes["resolutions"])
        notGiven = sum(1 for key in TEXT_FIELDS if minutes[key].strip() == NOT_GIVEN)
        status = "numérotation OK" if not gaps else "ÉCART de numérotation"
        print(
            f"PV {index} : {len(minutes['resolutions'])} résolutions, {status}, "
            f"{notGiven} valeur(s) non indiquée(s)"
        )
        source = str(minutes.get("fichier") or f"PV {index}")
        if formatDate(minutes["date_pv"]) is None:
            dateCount += 1
            checks.append(
                (
                    source,
                    "Contrôle du script : date non convertie en JJ/MM/AAAA, "
                    "texte du PV gardé.",
                )
            )
        for gap in gaps:
            gapCount += 1
            checks.append((source, f"Contrôle du script : {gap}."))

    buildWorkbook(minutesList, checks).save(output)
    print(
        f"Points à vérifier : {agentChecks} de l'agent, {gapCount} de "
        f"numérotation, {dateCount} de date non convertie."
    )
    print("Fichier écrit.")
    return 2 if gapCount or dateCount else 0


if __name__ == "__main__":
    raise SystemExit(run())
