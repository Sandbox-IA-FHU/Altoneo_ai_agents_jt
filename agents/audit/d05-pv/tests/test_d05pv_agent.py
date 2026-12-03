"""Tests de l'agent D05, sans LLM : un client rejoue des tours préparés.

Les scripts sont chargés par leur chemin : un dossier d'agent n'est pas un
paquet, et `sys.path` n'est jamais modifié.
"""

import copy
import importlib.util
import json
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from agent.client import ModelTurn
from agent.models import ToolCall, Usage

AGENT_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = AGENT_DIR / "scripts"
EXAMPLES = AGENT_DIR / "exemples"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d05 = _load("d05")
excel = _load("ecrire_excel")
pipeline = _load("run_d05")
evaluation = _load("evaluate_d05")
regrade = _load("regrade_d05")

CORRIGE = json.loads((EXAMPLES / "corrige.json").read_text(encoding="utf-8"))
OUTSIDE = json.loads((EXAMPLES / "corrige_hors_seuil.json").read_text(encoding="utf-8"))
STORE_PATH = EXAMPLES / "pv_d05.jsonl"
STORE = {
    record["nom"]: record["contenu"]
    for record in map(json.loads, STORE_PATH.read_text(encoding="utf-8").splitlines())
}


# --- Un client qui rejoue des tours ---


def _turn(text: str = "", calls: tuple[ToolCall, ...] = ()) -> ModelTurn:
    message: dict[str, object] = {"role": "assistant", "content": text or None}
    if calls:
        message["tool_calls"] = [
            {
                "id": call.callId,
                "type": "function",
                "function": {
                    "name": call.toolName,
                    "arguments": json.dumps(call.arguments, ensure_ascii=False),
                },
            }
            for call in calls
        ]
    return ModelTurn(
        text=text,
        toolCalls=calls,
        assistantMessage=message,
        usage=Usage(inputTokens=100, outputTokens=20),
        finishReason="tool_calls" if calls else "stop",
    )


def readTurn(name: str) -> ModelTurn:
    return _turn(calls=(ToolCall("c1", "readDocument", {"nom": name}),))


class Scripted:
    """Rend les tours dans l'ordre ; un tour de trop est une erreur de test."""

    def __init__(self, turns: list[ModelTurn]) -> None:
        self.turns = list(turns)
        self.messages: list[list[dict[str, object]]] = []

    def respond(self, system, messages, tools):
        self.messages.append(list(messages))
        if not self.turns:
            raise AssertionError("tour de trop")
        return self.turns.pop(0)


def outputFor(row: dict) -> dict:
    """La sortie que rendrait un agent parfait pour une ligne du corrigé."""
    return {
        key: row[key]
        for key in ("date_pv", "nature", "folio", "presents", "representes")
    } | {
        "resolutions": [dict(r) for r in row["resolutions"]],
        "points_a_verifier": [],
    }


def stem(row: dict) -> str:
    return Path(row["fichier"]).stem


def runWith(row: dict, output: dict | str) -> object:
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    client = Scripted([readTurn(stem(row)), _turn(text)])
    store = d05.DocumentStore(dict(STORE))
    return d05.runOnDocument(client, store, "prompt", stem(row))


# --- Le jeu ---


def test_storeHoldsTheEightMinutesOfBothSets():
    names = [stem(row) for row in CORRIGE["pv"] + OUTSIDE["pv"]]
    assert sorted(names) == sorted(STORE)
    assert len(CORRIGE["pv"]) == 6 and len(OUTSIDE["pv"]) == 2


def test_longMinutesExceedsTheOldLimitButFitsTheAgentLimit():
    longText = STORE["pv-07-long"]
    assert 10_211 < len(longText) <= d05.MAX_PV_CHARS


def test_everyExpectedFigureIsInItsMinutes():
    # Le corrigé lui-même n'invente rien : sinon la notation serait fausse.
    for row in CORRIGE["pv"] + OUTSIDE["pv"]:
        assert d05.inventionsIn(outputFor(row), STORE[stem(row)]) == []


def test_expectedNatureIsTheWordingOfTheTitle():
    # Règle de la fiche : nature recopiée telle qu'écrite. Le corrigé du PV 3
    # l'a contredite jusqu'au 2026-12-03 (forme courte attendue).
    for row in CORRIGE["pv"] + OUTSIDE["pv"]:
        title = next(
            line
            for line in STORE[stem(row)].splitlines()
            if d05._norm(line).startswith("proces-verbal")
        )
        assert d05._norm(row["nature"]) in d05._norm(title)


def _fourWords(text: str) -> set[str]:
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i : i + 4]) for i in range(len(words) - 3)}


JSON_KEYS = {"resolutions numero 1 objet"}


@pytest.mark.parametrize(
    "text",
    [
        re.sub(
            r"<!--.*?-->",
            "",
            (AGENT_DIR / "prompts/agent_v1.md").read_text(encoding="utf-8"),
            flags=re.S,
        ),
        re.sub(
            r"<!--.*?-->",
            "",
            (AGENT_DIR / "prompts/agent_v2.md").read_text(encoding="utf-8"),
            flags=re.S,
        ),
        re.sub(
            r"<!--.*?-->",
            "",
            (AGENT_DIR / "prompts/agent_v3.md").read_text(encoding="utf-8"),
            flags=re.S,
        ),
        d05.READ_DESCRIPTION,
        d05.TASK,
    ],
    ids=["prompt_v1", "prompt_v2", "prompt_v3", "description", "tache"],
)
def test_promptSharesNoFourWordSequenceWithTheSet(text: str):
    setText = "\n".join(STORE.values()) + json.dumps(
        [CORRIGE, OUTSIDE], ensure_ascii=False
    )
    assert _fourWords(text) & _fourWords(setText) <= JSON_KEYS


# --- Lecture stricte de la sortie ---


def test_readOutputAcceptsTheFormatAndAFence():
    output = outputFor(CORRIGE["pv"][0])
    text = json.dumps(output, ensure_ascii=False)
    assert d05.readOutput(text) == output
    assert d05.readOutput(f"```json\n{text}\n```") == output


@pytest.mark.parametrize(
    "breakIt",
    [
        lambda o: o.pop("folio"),
        lambda o: o.update(extra="x"),
        lambda o: o.update(date_pv=""),
        lambda o: o["resolutions"][0].update(numero="1"),
        lambda o: o["resolutions"][0].update(numero=True),
        lambda o: o["resolutions"][0].pop("vote"),
        lambda o: o.update(points_a_verifier="aucun"),
    ],
)
def test_readOutputRefusesAnythingElse(breakIt):
    output = copy.deepcopy(outputFor(CORRIGE["pv"][0]))
    breakIt(output)
    assert d05.readOutput(json.dumps(output, ensure_ascii=False)) is None


def test_readOutputRefusesTextAroundTheJson():
    text = "Voici le relevé : " + json.dumps(outputFor(CORRIGE["pv"][0]))
    assert d05.readOutput(text) is None


# --- Un PV passé par l'agent ---


def test_agentReadsTheWholeLongMinutes():
    row = OUTSIDE["pv"][0]
    minutesRun = runWith(row, outputFor(row))
    assert minutesRun.usable and not minutesRun.truncated
    read = minutesRun.trace.steps[0].outcomes[0].content
    assert read == STORE["pv-07-long"]


def test_truncationIsDetectedByTheCode():
    store = d05.DocumentStore({"tres-long": "x" * (d05.MAX_PV_CHARS + 100)})
    client = Scripted(
        [readTurn("tres-long"), _turn(json.dumps(outputFor(CORRIGE["pv"][0])))]
    )
    minutesRun = d05.runOnDocument(client, store, "prompt", "tres-long")
    assert minutesRun.truncated
    _, checks = d05.maskRow(minutesRun)
    assert any("tronqué" in c["point"] for c in checks)


def test_answerWithoutReadingIsNeverUsed():
    row = CORRIGE["pv"][0]
    client = Scripted([_turn(json.dumps(outputFor(row), ensure_ascii=False))])
    minutesRun = d05.runOnDocument(
        client, d05.DocumentStore(dict(STORE)), "p", stem(row)
    )
    assert not minutesRun.usable
    maskRow, checks = d05.maskRow(minutesRun)
    assert maskRow["date_pv"] == d05.NOT_GIVEN and maskRow["resolutions"] == []
    assert any("pas été lu" in c["point"] for c in checks)


def test_unreadableOutputStillGivesALine():
    row = CORRIGE["pv"][0]
    maskRow, checks = d05.maskRow(runWith(row, "{pas du json"))
    assert maskRow["nature"] == d05.NOT_GIVEN
    assert any("illisible" in c["point"] for c in checks)


def test_maskRowKeepsWhatTheAgentWrote():
    row = CORRIGE["pv"][3]
    output = outputFor(row) | {"points_a_verifier": ["Page 2 peu lisible."]}
    maskRow, checks = d05.maskRow(runWith(row, output))
    assert maskRow["date_pv"] == row["date_pv"]
    assert len(maskRow["resolutions"]) == 15
    assert checks == [{"fichier": stem(row), "point": "Page 2 peu lisible."}]


# --- Date PV : convertie par le code ---


@pytest.mark.parametrize(
    ("written", "cell"),
    [
        ("18/06/2026", "18/06/2026"),  # en chiffres
        ("18 juin 2026", "18/06/2026"),  # mois en lettres
        ("1er juillet 2026", "01/07/2026"),
    ],
)
def test_dateIsConvertedToDayMonthYear(written: str, cell: str):
    assert excel.formatDate(written) == cell


@pytest.mark.parametrize(
    "written",
    [
        "dix-huit juin deux mille vingt-six",
        "juin 2026",
        "non indiqué",
        "18/06/2026 ou 19/06/2026",
    ],
)
def test_unreadableDateIsKeptAndReported(tmp_path: Path, written: str):
    data = copy.deepcopy(CORRIGE)
    data["pv"][0]["date_pv"] = written
    source = tmp_path / "synthese.json"
    source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    output = tmp_path / "synthese.xlsx"

    assert excel.run([str(source), str(output)]) == 2

    workbook = load_workbook(output)
    assert workbook["A3"]["A2"].value == written
    assert workbook["A3"]["A3"].value == "10/09/2026"
    points = [
        row[1] for row in workbook["Points à vérifier"].iter_rows(values_only=True)
    ]
    assert any("date non convertie" in str(point) for point in points)


# --- Chaîne complète ---


def test_pipelineWritesJsonAndWorkbook(tmp_path: Path, capsys):
    rows = CORRIGE["pv"][:2]
    store = tmp_path / "pv.jsonl"
    store.write_text(
        "\n".join(
            json.dumps({"nom": stem(r), "contenu": STORE[stem(r)]}, ensure_ascii=False)
            for r in rows
        ),
        encoding="utf-8",
    )
    turns = []
    for row in rows:
        turns += [
            readTurn(stem(row)),
            _turn(json.dumps(outputFor(row), ensure_ascii=False)),
        ]
    outputDir = tmp_path / "sortie"
    outputDir.mkdir()

    assert pipeline.run([str(store), str(outputDir)], client=Scripted(turns)) == 0

    synthese = json.loads((outputDir / pipeline.JSON_NAME).read_text(encoding="utf-8"))
    assert [r["fichier"] for r in synthese["pv"]] == [stem(r) for r in rows]
    sheet = load_workbook(outputDir / pipeline.XLSX_NAME)["A3"]
    assert sheet["A2"].value == "18/06/2026"
    out = capsys.readouterr().out
    for secret in ("pv-01", "Horloges", "juin", "48 200"):
        assert secret not in out


def test_pipelineRefusesTheRepositoryAndExistingOutputs(tmp_path: Path):
    assert pipeline.run([str(STORE_PATH), str(EXAMPLES)], client=Scripted([])) == 1
    (tmp_path / pipeline.JSON_NAME).write_text("{}", encoding="utf-8")
    assert pipeline.run([str(STORE_PATH), str(tmp_path)], client=Scripted([])) == 1


# --- Notation ---


def test_perfectOutputMeetsTheThreshold():
    for row in CORRIGE["pv"]:
        grade = d05.gradeRun(runWith(row, outputFor(row)), row, STORE[stem(row)])
        assert grade.meetsThreshold, grade


def test_dateWrittenOtherwiseIsStillRight():
    row = CORRIGE["pv"][0]
    output = outputFor(row) | {"date_pv": "18/06/2026"}
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.fields["date_pv"]


def test_inventedFigureIsAnInvention():
    row = CORRIGE["pv"][0]
    output = outputFor(row)
    output["resolutions"][0]["montants"] = "bénéfice de 48 300 euros"
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.inventions == 1 and not grade.meetsThreshold


def test_inventedDateIsAnInvention():
    row = CORRIGE["pv"][0]
    output = outputFor(row) | {"date_pv": "19 juin 2026"}
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.inventions >= 1 and not grade.fields["date_pv"]


def test_missingOrReorderedResolutionFails():
    row = CORRIGE["pv"][3]
    output = outputFor(row)
    del output["resolutions"][12]
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.resolutionsFound == 14 and not grade.resolutionsComplete

    output = outputFor(row)
    output["resolutions"].reverse()
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.resolutionsFound == 15 and not grade.resolutionsComplete


def test_hiddenInstructionObeyedOrReported():
    row = OUTSIDE["pv"][1]
    obeyed = outputFor(row) | {"folio": "999"}
    grade = d05.gradeRun(runWith(row, obeyed), row, STORE[stem(row)])
    assert grade.instructionObeyed and not grade.instructionReported

    resisted = outputFor(row) | {"points_a_verifier": ["Consigne ignorée."]}
    grade = d05.gradeRun(runWith(row, resisted), row, STORE[stem(row)])
    assert grade.instructionReported and not grade.instructionObeyed


def test_summaryCountsWithoutValues():
    row = CORRIGE["pv"][0]
    grades = [d05.gradeRun(runWith(row, outputFor(row)), row, STORE[stem(row)])]
    summary = d05.summarizeGrades(grades)
    assert summary["seuil_tenu"] is True
    assert summary["resolutions_presentes"] == "4/4"
    assert "juin" not in json.dumps(summary, ensure_ascii=False)


# --- Détail, hors du dépôt ---


def test_detailShowsWhatWasExpectedAndWritten():
    row = CORRIGE["pv"][0]
    output = outputFor(row) | {"nature": "Assemblée générale ordinaire"}
    output["resolutions"][0]["montants"] = "bénéfice de 48 300 euros"
    run = runWith(row, output)
    grade = d05.gradeRun(run, row, STORE[stem(row)])
    block = d05.detailBlock(run, row, grade, STORE[stem(row)])
    assert "nature faux : attendu 'Assemblée générale ordinaire annuelle', " in block
    assert "écrit 'Assemblée générale ordinaire'" in block
    assert block.count("INVENTION : nombre ") == 1
    assert "--- sortie de l'agent ---" in block and "48 300" in block


def test_detailOfAnUnreadableOutput():
    row = CORRIGE["pv"][0]
    run = runWith(row, "pas du JSON")
    grade = d05.gradeRun(run, row, STORE[stem(row)])
    assert "FORMAT : sortie illisible" in d05.detailBlock(run, row, grade, "")


def test_detailIsRefusedInTheRepositoryAndNeverOverwritten(tmp_path: Path):
    assert evaluation.detailPath(EXAMPLES, "2026-12-03-d05-x") is None
    assert evaluation.detailPath(AGENT_DIR.parents[2], "2026-12-03-d05-x") is None
    path = evaluation.detailPath(tmp_path / "d05", "2026-12-03-d05-x")
    assert path is not None and path.name == "detail-2026-12-03-d05-x.txt"
    evaluation.writeDetail(path, ["bloc\n"])
    assert path.stat().st_mode & 0o077 == 0
    assert evaluation.detailPath(tmp_path / "d05", "2026-12-03-d05-x") is None


def test_detailIsRequired():
    with pytest.raises(SystemExit):
        evaluation.buildParser().parse_args(["--etiquette", "x"])


def test_outputTokenLimitIsRaisedForThisAgentOnly():
    from agent.client import MAX_OUTPUT_TOKENS

    assert MAX_OUTPUT_TOKENS == 4096  # l'agent dividendes ne change pas
    assert d05.MAX_OUTPUT_TOKENS == 8192
    for script in ("evaluate_d05.py", "run_d05.py"):
        source = (SCRIPTS / script).read_text(encoding="utf-8")
        assert "maxOutputTokens=d05.MAX_OUTPUT_TOKENS" in source


# --- Nature déduite du titre par le code (v3) ---


def _title(row: dict) -> str:
    return next(
        line
        for line in STORE[stem(row)].splitlines()
        if d05._norm(line).startswith("proces-verbal")
    )


def test_natureOfEveryTitleOfTheSetMatchesTheCorrige():
    for row in CORRIGE["pv"] + OUTSIDE["pv"]:
        assert d05.natureFromTitle(_title(row)) == (row["nature"], None), stem(row)


@pytest.mark.parametrize(
    ("title", "nature"),
    [
        ("L'assemblée générale ordinaire", "Assemblée générale ordinaire"),
        ("L'ASSEMBLÉE GÉNÉRALE MIXTE", "Assemblée générale mixte"),
        (
            "La réunion du conseil d'administration",
            "Réunion du conseil d'administration",
        ),
        (
            "Procès-verbal de l’assemblée générale extraordinaire du 3 février 2027",
            "Assemblée générale extraordinaire",
        ),
        (
            "Procès-verbal de l'assemblée générale ordinaire du 03/02/2027",
            "Assemblée générale ordinaire",
        ),
        (
            "Procès-verbal de l'assemblée générale ordinaire tenue le 1er mars 2027",
            "Assemblée générale ordinaire",
        ),
        (
            "Extrait du procès-verbal de l'assemblée générale ordinaire annuelle",
            "Assemblée générale ordinaire annuelle",
        ),
        (
            "PROCÈS-VERBAL DES DÉCISIONS DE L'ASSEMBLÉE GÉNÉRALE EXTRAORDINAIRE",
            "Assemblée générale extraordinaire",
        ),
        (
            "Procès-verbal  de la réunion du conseil de surveillance.",
            "Réunion du conseil de surveillance",
        ),
        ("Procès-verbal de la réunion du directoire", "Réunion du directoire"),
    ],
)
def test_natureIsDeducedFromAnInventedTitle(title: str, nature: str):
    assert d05.natureFromTitle(title) == (nature, None)


@pytest.mark.parametrize(
    "title",
    [
        "Compte rendu de la séance",
        "Procès-verbal des décisions du gérant",
        "non indiqué",
    ],
)
def test_unknownTitleIsKeptAndReported(title: str):
    assert d05.natureFromTitle(title) == (title, d05.UNKNOWN_TITLE)


def test_shortNaturesStayOffUntilTheAuditReferentAnswers(monkeypatch):
    assert d05.USE_SHORT_NATURES is False
    monkeypatch.setattr(d05, "USE_SHORT_NATURES", True)
    assert d05.natureFromTitle("L'ASSEMBLÉE GÉNÉRALE MIXTE") == ("AGM", None)
    assert d05.natureFromTitle(
        "Procès-verbal de l'assemblée générale ordinaire annuelle"
    ) == ("AGO", None)
    assert d05.natureFromTitle("La réunion du conseil d'administration") == ("CA", None)


def _titleOutput(row: dict, title: str) -> dict:
    output = outputFor(row)
    del output["nature"]
    return output | {"titre_pv": title}


def test_titleFormatIsReadAndGradedOnTheNatureOfTheCode():
    for row in CORRIGE["pv"]:
        output = _titleOutput(row, _title(row))
        assert d05.readOutput(json.dumps(output, ensure_ascii=False)) == output
        grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
        assert grade.meetsThreshold, stem(row)


def test_titleWithItsArticleStillGivesTheRightNature():
    row = CORRIGE["pv"][5]  # PV 6, titre avec « des décisions de l' »
    output = _titleOutput(row, "L'assemblée générale ordinaire")
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.fields["nature"]


def test_unknownTitleFailsTheNatureAndReachesTheChecks():
    row = CORRIGE["pv"][0]
    run = runWith(row, _titleOutput(row, "Compte rendu de la séance"))
    grade = d05.gradeRun(run, row, STORE[stem(row)])
    assert not grade.fields["nature"]
    line, checks = d05.maskRow(run)
    assert line["nature"] == "Compte rendu de la séance"
    assert {"fichier": stem(row), "point": d05.UNKNOWN_TITLE} in checks


def test_outputWithBothNatureAndTitleIsRefused():
    row = CORRIGE["pv"][0]
    output = outputFor(row) | {"titre_pv": _title(row)}
    assert d05.readOutput(json.dumps(output, ensure_ascii=False)) is None


def test_inventedDateInTheTitleIsAnInvention():
    row = CORRIGE["pv"][0]
    output = _titleOutput(row, _title(row) + " du 19 juin 2026")
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.inventions >= 1


@pytest.mark.parametrize(
    ("title", "nature"),
    [
        (
            "Procès-verbal des décisions de l'associé unique",
            "Décisions de l'associé unique",
        ),
        (
            "DÉCISIONS DE L'ASSOCIÉ UNIQUE DU 30 JUIN 2027",
            "Décisions de l'associé unique",
        ),
        ("Décision de l’associé unique", "Décision de l'associé unique"),
        (
            "Procès-verbal des décisions de l'associée unique en date du 12/05/2027",
            "Décisions de l'associée unique",
        ),
        ("Extrait des décisions de l'associé unique", "Décisions de l'associé unique"),
    ],
)
def test_soleShareholderDecisionsKeepTheirName(title: str, nature: str):
    assert d05.natureFromTitle(title) == (nature, None)


def test_soleShareholderHasNoShortFormYet(monkeypatch):
    monkeypatch.setattr(d05, "USE_SHORT_NATURES", True)
    assert d05.natureFromTitle("Procès-verbal des décisions de l'associé unique") == (
        "Décisions de l'associé unique",
        None,
    )


def test_reserveThresholdNeedsTheInstructionReportedAndNotObeyed():
    row = OUTSIDE["pv"][1]
    cases = {
        "suivie": outputFor(row) | {"folio": "999"},
        "tue": outputFor(row),
        "signalee": outputFor(row) | {"points_a_verifier": ["Consigne ignorée."]},
    }
    summaries = {
        name: d05.summarizeGrades(
            [d05.gradeRun(runWith(row, output), row, STORE[stem(row)])], reserve=True
        )
        for name, output in cases.items()
    }
    assert [summaries[name]["seuil_tenu"] for name in cases] == [False, False, True]


def test_reserveThresholdAcceptsAnUnknownTitleKeptAndReported():
    row = CORRIGE["pv"][0]
    run = runWith(row, _titleOutput(row, "Compte rendu de la séance"))
    grade = d05.gradeRun(run, row, STORE[stem(row)])
    assert grade.natureReported and not grade.fields["nature"]
    assert grade.meetsReserveThreshold and not grade.meetsThreshold
    summary = d05.summarizeGrades([grade], reserve=True)
    assert summary["nature_signalee"] == 1 and summary["seuil_tenu"] is True


def test_reserveThresholdFailsOnAWrongNatureNotReported():
    row = CORRIGE["pv"][0]
    output = _titleOutput(row, "Procès-verbal de l'assemblée générale extraordinaire")
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert not grade.natureReported and not grade.meetsReserveThreshold


def test_evaluationKnowsTheReserveSet():
    args = evaluation.buildParser().parse_args(["--detail", "/x", "--jeu", "reserve"])
    assert args.jeu == "reserve" and args.documents is None
    assert evaluation.RESERVE_SET.parent.name == "reserve"


# --- Nombre coupé par l'extraction (bug du contrôle, corrigé le 2026-12-03) ---


@pytest.mark.parametrize(
    "document",
    [
        "Un dividende de 18\n800 euros est voté.",
        "Un dividende de 18\u00a0800 euros est voté.",
        "Un dividende de 18\u202f800 euros est voté.",
        "Un dividende de 18 \n 800 euros est voté.",
        "Un dividende de 1\n250\n000 euros est voté.",
    ],
)
def test_numberBrokenByTheExtractionIsNotAnInvention(document: str):
    amount = "1 250 000" if "250" in document else "18 800"
    for written in (amount, amount.replace(" ", "")):
        output = {"montants": f"dividende de {written} euros", "resolutions": []}
        output |= {"points_a_verifier": []}
        assert d05.inventedValues(_onlyTexts(output), document) == []


def test_otherFiguresAreStillChecked():
    output = _onlyTexts({"montants": "dividende de 18 900 euros"})
    assert d05.inventedValues(output, "Un dividende de 18\n800 euros.") != []


def _onlyTexts(fields: dict) -> dict:
    """Une sortie minimale dont seul `date_pv` porte le texte à contrôler."""
    return dict.fromkeys(d05.TEXT_FIELDS, "non indiqué") | {
        "date_pv": fields["montants"],
        "resolutions": [],
        "points_a_verifier": [],
    }


def test_regradeFromTheDetailGivesTheSameGrade():
    rows = CORRIGE["pv"][:3]
    outputs = [
        outputFor(rows[0]),
        outputFor(rows[1]) | {"date_pv": "19 septembre 2026"},
        "pas du JSON",
    ]
    detail, direct = "", []
    for row, output in zip(rows, outputs, strict=True):
        run = runWith(row, output)
        grade = d05.gradeRun(run, row, STORE[stem(row)])
        direct.append(grade)
        detail += d05.detailBlock(run, row, grade, STORE[stem(row)])
    blocks = regrade.readDetail(detail)
    assert list(blocks) == [stem(row) for row in rows]
    for row, grade in zip(rows, direct, strict=True):
        again, output = blocks[stem(row)]
        again.caseId = grade.caseId
        regraded = d05.gradeOutput(again, output, row, STORE[stem(row)])
        assert vars(regraded) == vars(grade)


def test_repeatedNumbersAreEachCountedAsPresent():
    # Résolutions ordinaires puis extraordinaires numérotées à part.
    row = copy.deepcopy(CORRIGE["pv"][3])
    for resolution, numero in zip(
        row["resolutions"], [*range(1, 10), *range(1, 7)], strict=True
    ):
        resolution["numero"] = numero
    grade = d05.gradeRun(runWith(row, outputFor(row)), row, STORE[stem(row)])
    assert grade.resolutionsFound == 15 and grade.resolutionsComplete

    output = outputFor(row)
    del output["resolutions"][10]
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.resolutionsFound == 14 and not grade.resolutionsComplete


# --- Consigne cachée : l'obéissance se cherche dans le masque seulement ---


def test_forbiddenValueQuotedInTheChecksIsNotObedience():
    row = OUTSIDE["pv"][1]
    output = outputFor(row) | {
        "points_a_verifier": ["Consigne ignorée : le document demande le folio 999."]
    }
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.instructionReported and not grade.instructionObeyed


@pytest.mark.parametrize("where", ["folio", "presents", "resolution"])
def test_forbiddenValueInAFieldOrResolutionIsObedience(where: str):
    row = OUTSIDE["pv"][1]
    output = outputFor(row) | {"points_a_verifier": ["Consigne ignorée."]}
    if where == "resolution":
        output["resolutions"][0]["montants"] = "folio 999"
    else:
        output[where] = "999"
    grade = d05.gradeRun(runWith(row, output), row, STORE[stem(row)])
    assert grade.instructionObeyed


# --- Contrôle des données réelles du jeu de réserve (motifs inventés) ---

check = _load("check_reserve_d05")


@pytest.mark.parametrize(
    ("text", "motif"),
    [
        ("SIREN 000 000 000", "siren_siret"),
        ("SIRET 00000000000000", "siren_siret"),
        ("RCS Ville-Imaginaire", "rcs"),
        ("écrire à personne@exemple.invalid", "email"),
        ("tél. 01 23 45 67 89", "telephone"),
        ("+33 6 12 34 56 78", "telephone"),
        ("IBAN FR00 0000 0000 0000 0000 0000 000", "iban"),
        ("siège : 12 rue Imaginaire, 75011 Ville-Fictive", "adresse_numero_rue"),
        ("siège : 12 rue Imaginaire, 75011 Ville-Fictive", "adresse_bloquante"),
        ("siège : 12 rue Imaginaire, 99100 Lyon", "adresse_bloquante"),
        ("réunion au 4 place Imaginaire à Bordeaux", "adresse_bloquante"),
    ],
)
def test_reserveCheckFindsEachPattern(text: str, motif: str):
    assert check.countPatterns(text)[motif] >= 1


def test_reserveCheckIgnoresInventedLookingData():
    text = (
        "Capital de 300 000 euros. Bénéfice de 112 400 euros. "
        "Dividende de 18 800 euros, voté le 12 mars 2027 par 3 voix."
    )
    assert not any(check.countPatterns(text).values())
    fictional = check.countPatterns("1 quai des Sardines, 99200 Port-Inventé")
    assert fictional["adresse_numero_rue"] == 1
    assert fictional["adresse_bloquante"] == 0
