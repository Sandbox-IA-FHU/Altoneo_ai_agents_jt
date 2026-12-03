"""Tests de la mise en forme du tableau des dividendes, sur des données inventées.

Le script est chargé depuis son chemin : un script de skill n'est pas un
paquet, et `sys.path` n'est jamais modifié.
"""

import importlib.util
from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml.ns import qn

SKILL_DIR = Path(__file__).resolve().parents[1]
EXAMPLE = SKILL_DIR / "exemples/tableau-avant-mise-en-forme.docx"
ARGS = ["--date-prelevement", "15/02/2027", "--reference", "AGOA-2026-000000"]
ARGS += ["--mois", "202612"]
OUTPUT_NAME = "202612-TAB RECAP DIV-AGOA-2026-000000.docx"


def _loadScript():
    """Charge scripts/mettre_en_forme.py comme un module."""
    spec = importlib.util.spec_from_file_location(
        "mettre_en_forme", SKILL_DIR / "scripts/mettre_en_forme.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = _loadScript()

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


def _writeTable(path: Path, rows: list[list[str]]) -> Path:
    """Écrit un tableau inventé au format supposé de Poly."""
    document = Document()
    document.add_paragraph("Tableau inventé pour les tests")
    table = document.add_table(rows=1, cols=len(HEADERS))
    for cell, header in zip(table.rows[0].cells, HEADERS, strict=True):
        cell.text = header
    for row in rows:
        for cell, value in zip(table.add_row().cells, row, strict=True):
            cell.text = value
    document.save(str(path))
    return path


CONSISTENT_ROWS = [
    [
        "Associé Un",
        "1 000,00",
        "1 000,00",
        "0,00",
        "0,00",
        "128,00",
        "128,00",
        "872,00",
    ],
    ["Total", "1 000,00", "1 000,00", "0,00", "0,00", "128,00", "128,00", "872,00"],
]


@pytest.fixture
def outputDir(tmp_path: Path) -> Path:
    folder = tmp_path / "sortie"
    folder.mkdir()
    return folder


def _netCellsFills(table) -> list[str | None]:
    """Couleur de remplissage de chaque cellule de la dernière colonne."""
    fills = []
    for row in table.rows:
        shading = row.cells[-1]._tc.get_or_add_tcPr().find(qn("w:shd"))
        fills.append(None if shading is None else shading.get(qn("w:fill")))
    return fills


def test_parseAmountReadsFrenchFormats():
    assert script.parseAmount("12 000,00") == script.Decimal("12000.00")
    assert script.parseAmount("12 000,00 €") == script.Decimal("12000.00")
    assert script.parseAmount("0") == script.Decimal("0")


def test_parseAmountRefusesText():
    with pytest.raises(script.FormattingError):
        script.parseAmount("non indiqué")


def test_exampleIsFormattedAndControlsPass(outputDir: Path, capsys):
    assert script.run([str(EXAMPLE), str(outputDir), *ARGS]) == 0

    output = outputDir / OUTPUT_NAME
    document = Document(str(output))
    table = document.tables[0]
    assert _netCellsFills(table) == ["FFFF00"] * len(table.rows)

    last, beforeLast = document.paragraphs[-1], document.paragraphs[-2]
    assert beforeLast.text == script.SOCIAL_SENTENCE
    assert last.text == (
        "Le prélèvement de 2 560,00 euros sera effectué sur votre compte "
        "au plus tard le 15/02/2027."
    )
    for paragraph in (beforeLast, last):
        assert all(
            r.font.highlight_color == WD_COLOR_INDEX.YELLOW for r in paragraph.runs
        )

    out = capsys.readouterr().out
    assert "ligne 1 : OK" in out
    assert "ligne total : OK" in out


def test_everyRunAndStyleIsCalibri(outputDir: Path):
    script.run([str(EXAMPLE), str(outputDir), *ARGS])
    document = Document(str(outputDir / OUTPUT_NAME))
    for root in (document.styles.element, document.element.body):
        for rFonts in root.iter(qn("w:rFonts")):
            assert rFonts.get(qn("w:ascii")) == "Calibri"
            assert rFonts.get(qn("w:asciiTheme")) is None
    for run in document.element.body.iter(qn("w:r")):
        assert run.find(qn("w:rPr")).find(qn("w:rFonts")) is not None


def test_gapIsReportedNeverCorrected(tmp_path: Path, outputDir: Path, capsys):
    rows = [list(row) for row in CONSISTENT_ROWS]
    rows.insert(
        1,
        [
            "Associé Deux",
            "500,00",
            "500,00",
            "0,00",
            "0,00",
            "64,00",
            "70,00",
            "436,00",
        ],
    )  # e faux (≠ c + d) et net faux (≠ a − e)
    source = _writeTable(tmp_path / "poly.docx", rows)

    assert script.run([str(source), str(outputDir), *ARGS]) == 2

    out = capsys.readouterr().out
    assert "ligne 1 : OK" in out
    assert "ligne 2 : ÉCART — e ≠ c + d, net ≠ a − e" in out
    table = Document(str(outputDir / OUTPUT_NAME)).tables[0]
    assert table.rows[2].cells[6].text == "70,00"
    assert table.rows[2].cells[7].text == "436,00"


def test_outputShowsNoNameNorAmount(outputDir: Path, capsys):
    script.run([str(EXAMPLE), str(outputDir), *ARGS])
    captured = capsys.readouterr()
    shown = captured.out + captured.err
    for secret in ("Moutonfeu", "Brumelaine", "Lanternes", "2 560", "12 000", "15/02"):
        assert secret not in shown


def test_refusesToWriteInTheRepository(capsys):
    assert script.run([str(EXAMPLE), str(SKILL_DIR / "exemples"), *ARGS]) == 1
    assert "dans le dépôt" in capsys.readouterr().err
    assert not (SKILL_DIR / "exemples" / OUTPUT_NAME).exists()


def test_neverOverwritesAnExistingFile(outputDir: Path):
    existing = outputDir / OUTPUT_NAME
    existing.write_bytes(b"deja la")
    assert script.run([str(EXAMPLE), str(outputDir), *ARGS]) == 1
    assert existing.read_bytes() == b"deja la"


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--date-prelevement", "2027-02-15"),
        ("--mois", "202613"),
        ("--reference", "../AGOA"),
    ],
)
def test_refusesMalformedArguments(outputDir: Path, option: str, value: str):
    args = list(ARGS)
    args[args.index(option) + 1] = value
    assert script.run([str(EXAMPLE), str(outputDir), *args]) == 1
    assert not any(outputDir.iterdir())


def test_refusesATableWithoutTotalRow(tmp_path: Path, outputDir: Path):
    source = _writeTable(tmp_path / "poly.docx", CONSISTENT_ROWS[:1])
    assert script.run([str(source), str(outputDir), *ARGS]) == 1
    assert not any(outputDir.iterdir())
