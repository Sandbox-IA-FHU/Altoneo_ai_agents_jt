# /// script
# requires-python = ">=3.13"
# dependencies = ["python-docx==1.2.0"]
# ///
"""Génère l'exemple INVENTÉ de tableau des dividendes, avant mise en forme.

    docker compose run --rm agent-dividendes uv run --script \\
        skills/droit-des-affaires/tableau-dividendes-client/scripts/generate_example.py

Tout est inventé : société, associés et montants. La forme (police, titre,
format des montants) est une supposition sur la sortie de Poly, à vérifier
(question ouverte de la fiche). Les montants sont cohérents : e = c + d et
net = a − e sur chaque ligne.

`python-docx` est déclaré dans l'en-tête du script, pas dans `pyproject.toml` :
il ne sert qu'à produire cet exemple.
"""

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt

OUTPUT = (
    Path(__file__).resolve().parents[1] / "exemples/tableau-avant-mise-en-forme.docx"
)
FIXED_DATE = datetime(2026, 12, 2)  # pour que les métadonnées ne bougent pas

HEADERS = [
    "Bénéficiaires",
    "(a) Dividendes bruts alloués",
    "(b) Dividendes soumis aux Prlvts sociaux",
    "Dividendes soumis à charges sociales",
    "(c) Montant de la retenue à la source*",
    "(d) Montant du PFU (12,8% des dividendes bruts hors PEA)",
    "(e) Total versé au trésor public (c+d)",
    "Dividendes nets versés (a-e)",
]

# Bénéficiaire, a, b, charges sociales, c, d — en centimes. e et net en découlent.
ASSOCIATES = [
    ("Léandre Moutonfeu", 1_200_000, 1_200_000, 0, 0, 153_600),
    ("Capucine Brumelaine", 800_000, 800_000, 0, 0, 102_400),
]


def formatCents(cents: int) -> str:
    """12345600 → « 123 456,00 »."""
    euros, rest = divmod(cents, 100)
    return f"{euros:,}".replace(",", " ") + f",{rest:02d}"


def buildRows() -> list[list[str]]:
    """Lignes des associés puis ligne total, e et net calculés."""
    rows: list[list[int]] = []
    for _, a, b, social, c, d in ASSOCIATES:
        e = c + d
        rows.append([a, b, social, c, d, e, a - e])
    totals = [sum(column) for column in zip(*rows, strict=True)]
    names = [associate[0] for associate in ASSOCIATES] + ["Total"]
    return [
        [name, *map(formatCents, values)]
        for name, values in zip(names, [*rows, totals], strict=True)
    ]


def main() -> None:
    """Écrit le document d'exemple."""
    document = Document()
    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10)

    properties = document.core_properties
    properties.author = ""
    properties.last_modified_by = ""
    properties.created = FIXED_DATE
    properties.modified = FIXED_DATE

    document.add_paragraph("EXEMPLE INVENTÉ — aucune donnée réelle")
    document.add_paragraph(
        "SAS Les Lanternes du Mont Pâle — tableau récapitulatif des dividendes "
        "— exercice 2025"
    )

    table = document.add_table(rows=1, cols=len(HEADERS))
    table.style = "Table Grid"
    for cell, header in zip(table.rows[0].cells, HEADERS, strict=True):
        cell.text = header
    for row in buildRows():
        for cell, value in zip(table.add_row().cells, row, strict=True):
            cell.text = value

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUTPUT)


if __name__ == "__main__":
    main()
