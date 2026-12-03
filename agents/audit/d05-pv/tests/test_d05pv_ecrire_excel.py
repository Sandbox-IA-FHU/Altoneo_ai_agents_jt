"""Tests du script Excel de l'agent D05 et de son corrigé, sur des données inventées.

Le script est chargé depuis son chemin : un script d'agent n'est pas un
paquet, et `sys.path` n'est jamais modifié.
"""

import copy
import importlib.util
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

AGENT_DIR = Path(__file__).resolve().parents[1]
CORRIGE = AGENT_DIR / "exemples/corrige.json"
MASK_HEADERS = [
    "Date PV",
    "Nature de l'AG",
    "N° folio",
    "Nbre de présents",
    "Nbre de représentés",
    "Commentaires",
]


def _loadScript():
    """Charge scripts/ecrire_excel.py comme un module."""
    spec = importlib.util.spec_from_file_location(
        "ecrire_excel", AGENT_DIR / "scripts/ecrire_excel.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = _loadScript()


@pytest.fixture
def corrige() -> dict:
    return json.loads(CORRIGE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "synthese.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


# --- Le corrigé couvre les six cas demandés -----------------------------------


def test_corrigeHasSixMinutesAndTheirPdf(corrige: dict):
    assert len(corrige["pv"]) == 6
    for minutes in corrige["pv"]:
        assert (AGENT_DIR / "exemples" / minutes["fichier"]).is_file()


def test_corrigeCoversTheRequestedCases(corrige: dict):
    natures = [m["nature"] for m in corrige["pv"]]
    assert "Assemblée générale extraordinaire" in natures
    assert "Réunion du conseil d'administration" in natures
    assert max(len(m["resolutions"]) for m in corrige["pv"]) == 15
    assert any(
        r["vote"].startswith("rejetée") for m in corrige["pv"] for r in m["resolutions"]
    )
    last = corrige["pv"][-1]
    assert last["folio"] == script.NOT_GIVEN
    assert last["representes"] == script.NOT_GIVEN
    assert len(corrige["points_a_verifier"]) == 2


def test_corrigeNumberingHasNoGap(corrige: dict):
    for minutes in corrige["pv"]:
        assert script.numberingGaps(minutes["resolutions"]) == []


# --- Le fichier Excel ----------------------------------------------------------


def test_writesOneMaskRowPerMinutes(tmp_path: Path, corrige: dict, capsys):
    output = tmp_path / "synthese.xlsx"
    assert script.run([str(_write(tmp_path, corrige)), str(output)]) == 0

    workbook = load_workbook(output)
    assert workbook.sheetnames == ["A3", "Points à vérifier"]
    rows = list(workbook["A3"].iter_rows(values_only=True))
    assert list(rows[0]) == MASK_HEADERS
    assert len(rows) == 1 + 6
    first = rows[1]
    assert first[:5] == (
        "18/06/2026",
        "Assemblée générale ordinaire annuelle",
        "41",
        "3",
        "1",
    )
    assert first[5].splitlines()[0] == (
        "1. Approbation des comptes de l'exercice clos le 31 décembre 2025 : "
        "comptes approuvés, bénéfice de 48 200 euros, adoptée à l'unanimité"
    )
    assert len(rows[4][5].splitlines()) == 15

    checks = list(workbook["Points à vérifier"].iter_rows(values_only=True))
    assert len(checks) == 1 + 2
    assert "PV lus : 6" in capsys.readouterr().out


def test_commentsOmitEmptyAmounts():
    comments = script.formatComments(
        [
            {
                "numero": 1,
                "objet": "Pouvoirs",
                "decision": "conférés",
                "montants": "",
                "vote": "adoptée",
            }
        ]
    )
    assert comments == "1. Pouvoirs : conférés, adoptée"


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ([1, 2, 4], "résolution 3 attendue, 4 trouvée"),
        ([2, 3], "résolution 1 attendue, 2 trouvée"),
        ([1, 3, 2], "résolution 2 attendue, 3 trouvée"),
    ],
)
def test_numberingGapIsReportedNeverCorrected(
    tmp_path: Path, corrige: dict, capsys, numbers: list[int], expected: str
):
    data = copy.deepcopy(corrige)
    data["pv"][0]["resolutions"] = data["pv"][0]["resolutions"][: len(numbers)]
    for resolution, number in zip(data["pv"][0]["resolutions"], numbers, strict=True):
        resolution["numero"] = number
    output = tmp_path / "synthese.xlsx"

    assert script.run([str(_write(tmp_path, data)), str(output)]) == 2

    out = capsys.readouterr().out
    assert f"PV 1 : {len(numbers)} résolutions, ÉCART de numérotation" in out
    workbook = load_workbook(output)
    comments = workbook["A3"]["F2"].value.splitlines()
    assert [int(line.split(".")[0]) for line in comments] == numbers
    checks = [
        row[1] for row in workbook["Points à vérifier"].iter_rows(values_only=True)
    ]
    assert f"Contrôle du script : {expected}." in checks


def test_minutesWithoutResolutionIsReported(tmp_path: Path, corrige: dict):
    data = copy.deepcopy(corrige)
    data["pv"][1]["resolutions"] = []
    assert script.run([str(_write(tmp_path, data)), str(tmp_path / "s.xlsx")]) == 2


def test_textStartingWithEqualsIsNeverAFormula(tmp_path: Path, corrige: dict):
    data = copy.deepcopy(corrige)
    data["pv"][0]["nature"] = "=1+1"
    output = tmp_path / "synthese.xlsx"
    script.run([str(_write(tmp_path, data)), str(output)])
    cell = load_workbook(output)["A3"]["B2"]
    assert cell.data_type == "s"
    assert cell.value == "=1+1"


def test_outputShowsNoValueFromTheMinutes(tmp_path: Path, corrige: dict, capsys):
    script.run([str(_write(tmp_path, corrige)), str(tmp_path / "s.xlsx")])
    captured = capsys.readouterr()
    shown = captured.out + captured.err
    for secret in ("juin", "Horloges", "Quillebeuf", "48 200", "pv-01", "rejetée"):
        assert secret not in shown


# --- Les refus ------------------------------------------------------------------


def test_refusesToWriteInTheRepository(tmp_path: Path, corrige: dict, capsys):
    output = AGENT_DIR / "exemples" / "synthese.xlsx"
    assert script.run([str(_write(tmp_path, corrige)), str(output)]) == 1
    assert "dans le dépôt" in capsys.readouterr().err
    assert not output.exists()


def test_neverOverwritesAnExistingFile(tmp_path: Path, corrige: dict):
    output = tmp_path / "synthese.xlsx"
    output.write_bytes(b"deja la")
    assert script.run([str(_write(tmp_path, corrige)), str(output)]) == 1
    assert output.read_bytes() == b"deja la"


@pytest.mark.parametrize(
    "breakIt",
    [
        lambda d: d.pop("pv"),
        lambda d: d["pv"][0].pop("folio"),
        lambda d: d["pv"][0].update(date_pv=""),
        lambda d: d["pv"][0]["resolutions"][0].update(numero="1"),
        lambda d: d["pv"][0]["resolutions"][0].update(vote=""),
    ],
)
def test_refusesMalformedJson(tmp_path: Path, corrige: dict, breakIt, capsys):
    data = copy.deepcopy(corrige)
    breakIt(data)
    output = tmp_path / "synthese.xlsx"
    assert script.run([str(_write(tmp_path, data)), str(output)]) == 1
    assert not output.exists()
    assert "juin" not in capsys.readouterr().err
