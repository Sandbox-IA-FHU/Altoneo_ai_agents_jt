# /// script
# requires-python = ">=3.13"
# dependencies = ["python-docx==1.2.0"]
# ///
"""Met en forme le tableau récapitulatif des dividendes produit par Poly.

    S=skills/droit-des-affaires/tableau-dividendes-client
    docker compose run --rm -T \\
        -v <dossier du .docx>:/entree:ro -v <dossier de sortie>:/sortie \\
        agent-dividendes uv run --script $S/scripts/mettre_en_forme.py \\
        /entree/<fichier>.docx /sortie \\
        --date-prelevement JJ/MM/AAAA --reference AGOA-2026-000000 --mois AAAAMM

Ce qu'il fait, selon la spécification de la fiche du skill :

1. police Calibri sur tout le document ;
2. colonne « Dividendes nets versés (a-e) » remplie en jaune, entête comprise ;
3. deux phrases ajoutées en bas, surlignées en jaune ; le montant est le texte
   de la colonne (e), ligne total, recopié tel quel ;
4. contrôles e = c + d et net = a − e sur chaque ligne : un écart est signalé,
   jamais corrigé ;
5. écriture sous « AAAAMM-TAB RECAP DIV-<référence>.docx ».

Il traite de vrais tableaux : il n'affiche que des compteurs et des statuts,
jamais un nom, un montant, ni le message d'une exception. Il refuse d'écrire
dans le dépôt et n'écrase jamais un fichier.

Codes de sortie : 0 tout est contrôlé sans écart ; 1 entrée refusée, rien
n'est écrit ; 2 document écrit, mais un contrôle est en écart ou illisible.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.table import Table


def _repositoryRoot(start: Path) -> Path | None:
    """Le dépôt Git qui contient le script, s'il y en a un (absent une fois déployé)."""
    return next((p for p in start.parents if (p / ".git").exists()), None)


REPO_ROOT = _repositoryRoot(Path(__file__).resolve())

FONT_NAME = "Calibri"
YELLOW_FILL = "FFFF00"
NET_HEADER = "Dividendes nets versés (a-e)"
TOTAL_LABEL = "total"
# Repère placé en tête de l'entête de chaque colonne contrôlée.
COLUMN_MARKERS = {"a": "(a)", "c": "(c)", "d": "(d)", "e": "(e)"}

SOCIAL_SENTENCE = (
    "Pour information, la transmission de la déclaration ainsi que le "
    "paiement, relatifs aux prélèvements sociaux sur les dividendes ont été "
    "effectués par nos soins."
)
DEBIT_SENTENCE = (
    "Le prélèvement de {montant} euros sera effectué sur votre compte au plus "
    "tard le {date}."
)
OUTPUT_NAME = "{mois}-TAB RECAP DIV-{reference}.docx"

REFERENCE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MONTH_PATTERN = re.compile(r"^\d{4}(0[1-9]|1[0-2])$")
AMOUNT_SPACES = re.compile(r"[\s  ]")
FONT_ATTRIBUTES = ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia")
THEME_ATTRIBUTES = ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme")


class FormattingError(Exception):
    """Entrée refusée. Le message ne cite jamais le contenu du document."""


@dataclass(frozen=True)
class RowCheck:
    """Résultat des contrôles d'une ligne, sans aucune valeur."""

    label: str
    failures: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.failures


@dataclass(frozen=True)
class Columns:
    """Position des colonnes utiles dans le tableau."""

    a: int
    c: int
    d: int
    e: int
    net: int


def parseAmount(text: str) -> Decimal:
    """« 12 000,00 » → Decimal('12000.00'). Lève FormattingError si illisible."""
    cleaned = AMOUNT_SPACES.sub("", text).replace("€", "").replace("EUR", "")
    cleaned = cleaned.replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
        raise FormattingError("montant illisible")
    try:
        return Decimal(cleaned)
    except InvalidOperation as error:
        raise FormattingError("montant illisible") from error


def findTable(document: DocumentObject) -> tuple[Table, Columns]:
    """Le tableau dont l'entête contient la colonne des dividendes nets."""
    for table in document.tables:
        headers = [cell.text.strip() for cell in table.rows[0].cells]
        if NET_HEADER not in headers:
            continue
        positions: dict[str, int] = {}
        for key, marker in COLUMN_MARKERS.items():
            matches = [i for i, h in enumerate(headers) if h.startswith(marker)]
            if len(matches) != 1:
                raise FormattingError(f"colonne {marker} introuvable ou en double")
            positions[key] = matches[0]
        return table, Columns(net=headers.index(NET_HEADER), **positions)
    raise FormattingError(f"aucun tableau avec la colonne « {NET_HEADER} »")


def findTotalRow(table: Table) -> int:
    """Index de la ligne total (première cellule « Total »), unique."""
    matches = [
        index
        for index, row in enumerate(table.rows)
        if index > 0 and row.cells[0].text.strip().lower() == TOTAL_LABEL
    ]
    if len(matches) != 1:
        raise FormattingError("ligne total introuvable ou en double")
    return matches[0]


def checkRows(table: Table, columns: Columns, totalIndex: int) -> list[RowCheck]:
    """Contrôle e = c + d et net = a − e sur chaque ligne. Ne modifie rien."""
    checks: list[RowCheck] = []
    for index, row in enumerate(table.rows):
        if index == 0:
            continue
        label = "total" if index == totalIndex else str(index)
        cells = row.cells
        try:
            a, c, d, e, net = (
                parseAmount(cells[position].text)
                for position in (
                    columns.a,
                    columns.c,
                    columns.d,
                    columns.e,
                    columns.net,
                )
            )
        except FormattingError:
            checks.append(RowCheck(label, ("montant illisible",)))
            continue
        failures = []
        if e != c + d:
            failures.append("e ≠ c + d")
        if net != a - e:
            failures.append("net ≠ a − e")
        checks.append(RowCheck(label, tuple(failures)))
    return checks


def shadeColumn(table: Table, position: int) -> None:
    """Remplit en jaune chaque cellule d'une colonne, entête comprise."""
    for row in table.rows:
        tcPr = row.cells[position]._tc.get_or_add_tcPr()
        for existing in tcPr.findall(qn("w:shd")):
            tcPr.remove(existing)
        shading = OxmlElement("w:shd")
        shading.set(qn("w:val"), "clear")
        shading.set(qn("w:color"), "auto")
        shading.set(qn("w:fill"), YELLOW_FILL)
        tcPr.append(shading)


def addSentences(document: DocumentObject, amount: str, date: str) -> None:
    """Ajoute les deux phrases en bas du document, surlignées en jaune."""
    for sentence in (SOCIAL_SENTENCE, DEBIT_SENTENCE.format(montant=amount, date=date)):
        run = document.add_paragraph().add_run(sentence)
        run.font.highlight_color = WD_COLOR_INDEX.YELLOW


def _child(parent: BaseOxmlElement, tag: str, first: bool = False) -> BaseOxmlElement:
    """Le premier enfant `tag` de `parent`, créé s'il manque."""
    child = parent.find(qn(tag))
    if child is None:
        child = OxmlElement(tag)
        if first:
            parent.insert(0, child)
        else:
            parent.append(child)
    return child


def _setFonts(rPr: BaseOxmlElement) -> None:
    """Calibri pour les quatre familles d'écriture ; le thème ne prime plus."""
    rFonts = _child(rPr, "w:rFonts", first=True)
    for attribute in THEME_ATTRIBUTES:
        rFonts.attrib.pop(qn(attribute), None)
    for attribute in FONT_ATTRIBUTES:
        rFonts.set(qn(attribute), FONT_NAME)


def applyFont(document: DocumentObject) -> None:
    """Calibri partout : valeurs par défaut, styles, corps, en-têtes et pieds."""
    # Les valeurs par défaut d'abord : un style sans police en hérite.
    defaults = _child(document.styles.element, "w:docDefaults", first=True)
    _child(_child(defaults, "w:rPrDefault", first=True), "w:rPr")
    roots = [document.styles.element, document.element.body]
    for section in document.sections:
        for part in (section.header, section.footer):
            if not part.is_linked_to_previous:
                roots.append(part._element)
    for root in roots:
        for run in root.iter(qn("w:r")):
            run.get_or_add_rPr()
        for rPr in root.iter(qn("w:rPr")):
            _setFonts(rPr)


def validateArguments(date: str, reference: str, month: str) -> None:
    """Refuse une date, une référence ou un mois mal formés."""
    try:
        datetime.strptime(date, "%d/%m/%Y")
    except ValueError as error:
        raise FormattingError("date attendue au format JJ/MM/AAAA") from error
    if not REFERENCE_PATTERN.fullmatch(reference):
        raise FormattingError("référence : lettres, chiffres, « . », « _ », « - »")
    if not MONTH_PATTERN.fullmatch(month):
        raise FormattingError("mois attendu au format AAAAMM")


def buildParser() -> argparse.ArgumentParser:
    """Décrit les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description="Met en forme le tableau Poly.")
    parser.add_argument("source", type=Path, help="Le .docx produit par Poly.")
    parser.add_argument("sortie", type=Path, help="Dossier de sortie.")
    parser.add_argument("--date-prelevement", required=True, dest="debitDate")
    parser.add_argument("--reference", required=True)
    parser.add_argument("--mois", required=True, dest="month")
    return parser


def run(argv: list[str] | None = None) -> int:
    """Point d'entrée, testable. Rend le code de sortie."""
    args = buildParser().parse_args(argv)
    try:
        validateArguments(args.debitDate, args.reference, args.month)
        outputDir = args.sortie.resolve()
        if REPO_ROOT is not None and outputDir.is_relative_to(REPO_ROOT):
            raise FormattingError("le dossier de sortie est dans le dépôt")
        if not outputDir.is_dir():
            raise FormattingError("dossier de sortie introuvable")
        output = outputDir / OUTPUT_NAME.format(
            mois=args.month, reference=args.reference
        )
        if output.exists():
            raise FormattingError("le fichier de sortie existe déjà")
        if not args.source.is_file():
            raise FormattingError("document source introuvable")
        try:
            document = Document(str(args.source))
        except Exception as error:  # compté et signalé, jamais avalé
            raise FormattingError(
                f"document illisible ({type(error).__name__})"
            ) from error

        table, columns = findTable(document)
        totalIndex = findTotalRow(table)
        checks = checkRows(table, columns, totalIndex)
        amount = table.rows[totalIndex].cells[columns.e].text.strip()
        if not amount:
            raise FormattingError("colonne (e) vide sur la ligne total")
    except FormattingError as error:
        print(f"Refusé : {error}. Rien n'est écrit.", file=sys.stderr)
        return 1

    shadeColumn(table, columns.net)
    addSentences(document, amount, args.debitDate)
    applyFont(document)
    document.save(str(output))

    print(f"Lignes lues : {len(checks)} (dont la ligne total)")
    for check in checks:
        status = "OK" if check.ok else "ÉCART — " + ", ".join(check.failures)
        print(f"ligne {check.label} : {status}")
    gaps = sum(1 for check in checks if not check.ok)
    print("Mise en forme : police, colonne en jaune, 2 phrases ajoutées.")
    print("Document écrit dans le dossier de sortie.")
    if gaps:
        print(f"ATTENTION : {gaps} ligne(s) en écart, non corrigée(s) : à vérifier.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
