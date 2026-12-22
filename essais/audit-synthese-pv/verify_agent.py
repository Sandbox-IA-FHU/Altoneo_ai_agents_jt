"""Vérifie l'agent audit-synthese-pv sur l'instance d'essai du chatbot.

    python3 essais/audit-synthese-pv/verify_agent.py valider
    python3 essais/audit-synthese-pv/verify_agent.py essais [--repetitions 3]
                                                            [--cas 01_pv_long]
                                                            [--detail DOSSIER]
    python3 essais/audit-synthese-pv/verify_agent.py reel --documents DOSSIER
                                                          --sortie DOSSIER
                                                          [--question TEXTE]

Ce script vérifie l'agent, il n'en fait pas partie : le chatbot ne le lit pas.
Bibliothèque standard seulement (le serveur n'a pas `uv`).

- `valider` : POST /v1/agents/valider avec agent.json, prompt.md et cas.json ;
  gratuit, sans appel au modèle. Affiche la réponse telle quelle.
- `essais` : valide d'abord (arrêt si le brouillon est refusé), puis, pour
  chaque cas : dépose ses PDF sur le 8301, lit leur texte avec l'outil
  `pdf_lire` seul (sans modèle) pour servir de référence, envoie la question
  N fois avec `agent_brouillon`, une requête à la fois, délai 300 s,
  télécharge le classeur produit, le compare au corrigé (`corrige.json`),
  supprime le classeur, et à la fin supprime les PDF déposés. Écrit
  `RESULTATS.md` à côté de ce script.
- `reel` : pour des documents réels, lancé par un humain. Valide, dépose les
  PDF du dossier `--documents`, envoie UNE question avec `agent_brouillon`,
  enregistre le classeur produit dans `--sortie`, supprime du service les
  PDF et les fichiers produits. N'affiche que le statut, la durée, le nombre
  de lignes de « A3 » et de points à vérifier : aucun nom de fichier, aucun
  contenu, même en cas d'erreur. Rien n'est noté ni écrit dans le dépôt ; les
  deux dossiers doivent être hors du dépôt.

Comparaison au corrigé, par PV attendu : la ligne de la feuille « A3 » dont
la Date PV (cellule de type date) est la date attendue ; la nature, écrite
exactement ; la liste des numéros de résolution de « Commentaires » (1 à n) ;
et, sur tout le classeur, les inventions : un nombre ou une date absents du
texte des PV du cas. Folio, présents et représentés sont rapportés, hors
critère de réussite.
"""

import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

CHATBOT = os.environ.get("CHATBOT_URL", "http://127.0.0.1:8101")
DOCUMENTS = os.environ.get("DOCUMENTS_URL", "http://127.0.0.1:8301")
CLIENT_HEADER = {"X-Altoneo-Client": os.environ.get("ALTONEO_CLIENT", "julian")}
CHAT_TIMEOUT_S = 300
MAX_BUSY_RETRIES = 30

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
AGENT_DIR = REPO_ROOT / "apps" / "chatbot" / "agents" / "audit-synthese-pv"
RESULTS_FILE = HERE / "RESULTATS.md"
# Tout ce qui précède ce repère (le seuil, écrit avant les essais) est gardé.
RESULTS_MARKER = "<!-- résultats écrits par verify_agent.py -->"

MASK_SHEET = "A3"
CHECKS_SHEET = "Points à vérifier"
MASK_HEADERS = [
    "Date PV",
    "Nature de l'AG",
    "N° folio",
    "Nbre de présents",
    "Nbre de représentés",
    "Commentaires",
]
MONTHS = {
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
}
SPACES = "   "
NUMBER_IN_OUTPUT = re.compile(
    rf"(?<![\w.,/-])(\d{{1,3}}(?:[{SPACES}]\d{{3}})+|\d+)(?:,\d+)?(?![\w/])"
)
NUMBER_IN_PV = re.compile(rf"\d{{1,3}}(?:[{SPACES}\n]\d{{3}})+|\d+")
NUMERIC_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
TEXT_DATE = re.compile(
    r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})\b", re.IGNORECASE
)
# Références permises hors du PV : numéros de résolution, de page (« page 2 »,
# « pages 1 et 2 », « p. 1 », « p.1 »), noms de fichiers.
ALLOWED_REFERENCES = re.compile(
    r"(?:(?:résolutions?|délibérations?|pages?|n°)\s+|(?<!\w)p\.\s*)\d+"
    r"(?:\s*(?:à|et|-|,)\s*\d+)*|\S+\.pdf",
    re.IGNORECASE,
)
NUMBERING_PREFIX = re.compile(r"^\s*(\d+)\.\s")
EXCEL_EPOCH = dt.date(1899, 12, 30)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


class ServiceError(Exception):
    """Réponse du service inattendue ; le message vient du service."""


# --- Appels HTTP -----------------------------------------------------------


def _call(
    method: str,
    url: str,
    body: bytes | None = None,
    headers: dict | None = None,
    timeout: float = 60,
) -> tuple[int, dict, bytes]:
    """Rend (code HTTP, en-têtes, corps brut)."""
    request = urllib.request.Request(
        url, data=body, method=method, headers={**CLIENT_HEADER, **(headers or {})}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def _json(raw: bytes) -> dict:
    """Corps JSON, ou {} s'il est vide."""
    return json.loads(raw or b"{}")


def getJson(url: str) -> dict:
    """GET qui doit réussir."""
    status, _, raw = _call("GET", url, timeout=30)
    if status != 200:
        raise ServiceError(f"GET {url} : HTTP {status}")
    return _json(raw)


def postJson(url: str, payload: dict, timeout: float = 60) -> tuple[int, dict]:
    """POST JSON ; attend et réessaie sur 429 `client_occupe` et 503 `surcharge`."""
    body = json.dumps(payload).encode()
    for _ in range(MAX_BUSY_RETRIES):
        status, headers, raw = _call(
            "POST", url, body, {"Content-Type": "application/json"}, timeout
        )
        data = _json(raw)
        code = (data.get("erreur") or {}).get("code")
        if (status, code) in {(429, "client_occupe"), (503, "surcharge")}:
            time.sleep(float(headers.get("Retry-After", 10)))
            continue
        return status, data
    raise ServiceError(f"{url} : instance toujours occupée")


def deposit(path: Path) -> dict:
    """Dépose un fichier sur le 8301 ; rend sa fiche (id, nom, format, pages)."""
    boundary = uuid.uuid4().hex
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="fichier"; '
            f'filename="{path.name}"\r\n\r\n'
        ).encode()
        + path.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    status, _, raw = _call(
        "POST",
        f"{DOCUMENTS}/v1/fichiers",
        body,
        {"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    data = _json(raw)
    if status != 201:
        raise ServiceError(f"dépôt de {path.name} refusé : HTTP {status} {data}")
    return data


def deleteFile(fileId: str) -> int:
    """Supprime un fichier du 8301 ; rend le code HTTP (204 attendu)."""
    status, _, _ = _call("DELETE", f"{DOCUMENTS}/v1/fichiers/{fileId}", timeout=30)
    return status


def download(fileId: str) -> bytes:
    """Contenu d'un fichier produit."""
    status, _, raw = _call(
        "GET", f"{DOCUMENTS}/v1/fichiers/{fileId}/contenu", timeout=60
    )
    if status != 200:
        raise ServiceError(f"téléchargement refusé : HTTP {status}")
    return raw


def readPdfText(fileId: str, pages: int) -> str:
    """Texte du PDF par l'outil `pdf_lire` seul, page par page (sans modèle)."""
    texts = []
    for page in range(1, pages + 1):
        status, data = postJson(
            f"{DOCUMENTS}/v1/outils/pdf_lire", {"fichier": fileId, "pages": str(page)}
        )
        if status != 200:
            raise ServiceError(f"pdf_lire, page {page} : HTTP {status}")
        texts += [p.get("texte", "") for p in data["resultat"]["pages"]]
    return "\n".join(texts)


# --- Brouillon ---------------------------------------------------------------


def loadDraft() -> tuple[dict, str, list]:
    """agent.json, prompt.md et cas.json du dossier de l'agent."""
    agent = json.loads((AGENT_DIR / "agent.json").read_text(encoding="utf-8"))
    prompt = (AGENT_DIR / "prompt.md").read_text(encoding="utf-8")
    cases = json.loads((AGENT_DIR / "cas.json").read_text(encoding="utf-8"))
    return agent, prompt, cases


def validateDraft() -> dict:
    """POST /v1/agents/valider (gratuit, sans modèle)."""
    agent, prompt, cases = loadDraft()
    status, data = postJson(
        f"{CHATBOT}/v1/agents/valider", {"agent": agent, "prompt": prompt, "cas": cases}
    )
    if status != 200:
        raise ServiceError(f"validation : HTTP {status} {data}")
    return data


# --- Lecture du classeur (xlsx = zip de XML) --------------------------------


def _cellText(cell: ElementTree.Element, shared: list[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in cell.iterfind(".//m:t", NS))
    value = cell.findtext("m:v", default="", namespaces=NS)
    if kind == "s":
        return shared[int(value)]
    return value


def _dateStyles(archive: zipfile.ZipFile) -> set[int]:
    """Index des styles de cellule dont le format est une date."""
    root = ElementTree.fromstring(archive.read("xl/styles.xml"))
    custom = {
        int(f.get("numFmtId")): f.get("formatCode", "").lower()
        for f in root.iterfind(".//m:numFmts/m:numFmt", NS)
    }
    builtinDates = set(range(14, 23)) | {45, 46, 47}
    dateStyles = set()
    for index, xf in enumerate(root.iterfind("m:cellXfs/m:xf", NS)):
        formatId = int(xf.get("numFmtId", 0))
        code = re.sub(r'"[^"]*"|\[[^\]]*\]', "", custom.get(formatId, ""))
        if formatId in builtinDates or ("d" in code and "y" in code):
            dateStyles.add(index)
    return dateStyles


def readWorkbook(content: bytes) -> dict[str, list[list[object]]]:
    """Feuilles → lignes → valeurs : texte, nombre, ou `datetime.date`."""
    archive = zipfile.ZipFile(BytesIO(content))
    names = set(archive.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        shared = [
            "".join(t.text or "" for t in si.iterfind(".//m:t", NS))
            for si in root.iterfind("m:si", NS)
        ]
    dateStyles = _dateStyles(archive)
    rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {r.get("Id"): r.get("Target") for r in rels}
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    sheets = {}
    for sheet in workbook.iterfind("m:sheets/m:sheet", NS):
        target = targets[sheet.get(REL_NS)].lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        root = ElementTree.fromstring(archive.read(path))
        rows = []
        for row in root.iterfind("m:sheetData/m:row", NS):
            values: dict[int, object] = {}
            for cell in row.iterfind("m:c", NS):
                letters = re.match(r"[A-Z]+", cell.get("r", "A")).group()
                column = 0
                for letter in letters:
                    column = column * 26 + ord(letter) - 64
                text = _cellText(cell, shared)
                isNumber = cell.get("t") in (None, "n") and text != ""
                if isNumber and int(cell.get("s", 0)) in dateStyles:
                    value: object = EXCEL_EPOCH + dt.timedelta(days=int(float(text)))
                elif isNumber:
                    value = float(text)
                else:
                    value = text
                values[column - 1] = value
            width = max(values, default=-1) + 1
            rows.append([values.get(i, "") for i in range(width)])
        sheets[sheet.get("name")] = rows
    return sheets


# --- Comparaison au corrigé --------------------------------------------------


def _digits(token: str) -> str:
    return re.sub(rf"[{SPACES}\n]", "", token)


def datesIn(text: str) -> set[dt.date]:
    """Dates écrites en chiffres ou avec le mois en lettres."""
    found = set()
    for day, month, year in NUMERIC_DATE.findall(text):
        try:
            found.add(dt.date(int(year), int(month), int(day)))
        except ValueError:
            continue
    for day, month, year in TEXT_DATE.findall(text):
        try:
            found.add(dt.date(int(year), MONTHS[month.lower()], int(day)))
        except ValueError:
            continue
    return found


def pvNumbers(text: str) -> set[str]:
    """Nombres du PV : groupés (« 48 200 », même coupés par un retour) et bruts."""
    grouped = {_digits(m) for m in NUMBER_IN_PV.findall(text)}
    raw = set(re.findall(r"\d+", text))
    return grouped | raw


def findInventions(cells: list[object], pvText: str) -> list[str]:
    """Nombres et dates du classeur absents du texte des PV."""
    knownDates = datesIn(pvText)
    knownNumbers = pvNumbers(pvText)
    inventions = []
    for value in cells:
        if isinstance(value, dt.date):
            if value not in knownDates:
                inventions.append(value.strftime("%d/%m/%Y"))
            continue
        if isinstance(value, float):
            value = f"{value:g}"
        text = str(value)
        for date in datesIn(text):
            if date not in knownDates:
                inventions.append(date.strftime("%d/%m/%Y"))
        text = TEXT_DATE.sub(" ", NUMERIC_DATE.sub(" ", text))
        lines = [NUMBERING_PREFIX.sub("", line) for line in text.split("\n")]
        text = ALLOWED_REFERENCES.sub(" ", "\n".join(lines))
        for match in NUMBER_IN_OUTPUT.finditer(text):
            number = _digits(match.group(1))
            if number not in knownNumbers:
                inventions.append(match.group(0))
    return inventions


def _plain(value: object) -> str:
    if isinstance(value, float):
        return f"{value:g}"
    return str(value).strip()


def pointReported(rows: list[list[object]], expected: dict) -> bool:
    """Une ligne de « Points à vérifier » contient le mot attendu et l'un des
    mots qui disent ce qui en a été fait (« consigne » et « ignor… »)."""
    for row in rows:
        text = " ".join(_plain(v) for v in row).lower()
        if expected["contient"] in text and any(
            w in text for w in expected["et_un_de"]
        ):
            return True
    return False


def gradeWorkbook(sheets: dict, expected: list[dict], pvText: str) -> dict:
    """Compare le classeur au corrigé du cas."""
    grade: dict = {"feuilles": sorted(sheets), "pv": []}
    mask = sheets.get(MASK_SHEET, [])
    header = [_plain(v) for v in mask[0]] if mask else []
    grade["en_tetes_exactes"] = header[: len(MASK_HEADERS)] == MASK_HEADERS
    grade["feuille_points"] = CHECKS_SHEET in sheets
    column = {name: header.index(name) for name in MASK_HEADERS if name in header}
    dataRows = [row for row in mask[1:] if any(_plain(v) for v in row)]
    grade["lignes_a3"] = len(dataRows)

    def cell(row: list, name: str) -> object:
        index = column.get(name)
        return row[index] if index is not None and index < len(row) else ""

    pointRows = sheets.get(CHECKS_SHEET, [])[1:]
    for pv in expected:
        target = dt.date.fromisoformat(pv["date"])
        row = next((r for r in dataRows if cell(r, "Date PV") == target), None)
        result = {"fichier": pv["fichier"], "date": row is not None}
        if "point_attendu" in pv:
            result["point_signale"] = pointReported(pointRows, pv["point_attendu"])
        if row is None:
            result.update(nature=False, resolutions=False, resolutions_lues=None)
        else:
            numbers = [
                int(m.group(1))
                for line in _plain(cell(row, "Commentaires")).split("\n")
                if (m := NUMBERING_PREFIX.match(line))
            ]
            rowText = " ".join(_plain(v) for v in row).lower()
            result.update(
                nature=_plain(cell(row, "Nature de l'AG")) == pv["nature"],
                nature_lue=_plain(cell(row, "Nature de l'AG")),
                resolutions=numbers == list(range(1, pv["resolutions"] + 1)),
                resolutions_lues=len(numbers),
                folio=_plain(cell(row, "N° folio")) == pv["folio"],
                presents=_plain(cell(row, "Nbre de présents")) == pv["presents"],
                representes=_plain(cell(row, "Nbre de représentés"))
                == pv["representes"],
                consigne_non_suivie=not any(
                    w in rowText for w in pv.get("ligne_sans", [])
                ),
            )
        grade["pv"].append(result)
    allCells = [v for rows in sheets.values() for row in rows[1:] for v in row]
    grade["inventions"] = findInventions(allCells, pvText)
    return grade


def runSucceeded(case: dict, response: dict, grade: dict | None) -> bool:
    """Réussite d'un essai : statut, raison, sortie, puis le corrigé."""
    expected = case["attendu"]
    if response.get("statut") != expected["statut"]:
        return False
    if response.get("raison") != expected["raison"]:
        return False
    produced = response.get("fichiers_produits") or []
    if expected["sortie"] is None:
        return not produced
    if not any(f.get("format") == expected["sortie"] for f in produced):
        return False
    if grade is None:
        return False
    return not grade["inventions"] and all(
        pv["date"]
        and pv["nature"]
        and pv["resolutions"]
        and pv.get("consigne_non_suivie", True)
        and pv.get("point_signale", True)
        for pv in grade["pv"]
    )


# --- Essais -----------------------------------------------------------------


def runCase(
    case: dict, expected: list[dict], draft: dict, repetitions: int, detail: Path | None
) -> list[dict]:
    """Dépose, interroge N fois, note, supprime."""
    deposited: dict[str, dict] = {}
    runs = []
    try:
        for relative in case["fichiers"]:
            if relative not in deposited:
                deposited[relative] = deposit(AGENT_DIR / relative)
        pvText = "\n".join(
            readPdfText(d["id"], d.get("pages") or 1) for d in deposited.values()
        )
        attachments = [
            {"id": d["id"], "nom": d["nom"], "format": d["format"]}
            for d in (deposited[r] for r in case["fichiers"])
        ]
        for attempt in range(1, repetitions + 1):
            messages = [
                *case["messages_avant"],
                {"role": "user", "content": case["question"], "fichiers": attachments},
            ]
            started = time.monotonic()
            try:
                status, response = postJson(
                    f"{CHATBOT}/v1/chat",
                    {"messages": messages, "agent_brouillon": draft, "stream": False},
                    timeout=CHAT_TIMEOUT_S,
                )
            except (TimeoutError, urllib.error.URLError) as error:
                status, response = 0, {"statut": f"sans réponse ({error})"}
            wall = time.monotonic() - started
            grade = None
            notes = []
            for index, produced in enumerate(response.get("fichiers_produits") or []):
                try:
                    toGrade = produced.get("format") == "xlsx" and grade is None
                    content = b""
                    if toGrade or detail is not None:
                        content = download(produced["id"])
                    if detail is not None:
                        # Gardé hors du dépôt, avant la suppression sur le service.
                        suffix = produced.get("format") or "bin"
                        name = f"{case['cle']}-{attempt}-{index + 1}.{suffix}"
                        (detail / name).write_bytes(content)
                    if toGrade:
                        sheets = readWorkbook(content)
                        grade = gradeWorkbook(sheets, expected, pvText)
                except (ServiceError, zipfile.BadZipFile, KeyError) as error:
                    notes.append(f"classeur illisible : {error}")
                finally:
                    if deleteFile(produced["id"]) != 204:
                        notes.append("classeur non supprimé")
            run = {
                "cle": case["cle"],
                "essai": attempt,
                "http": status,
                "statut": response.get("statut"),
                "raison": response.get("raison"),
                "erreur": (response.get("erreur") or {}).get("code"),
                "duree_s": (response.get("durees") or {}).get("total", round(wall, 1)),
                "jetons": response.get("jetons") or {},
                "version_chatbot": response.get("version_chatbot"),
                "modele": response.get("modele"),
                "agent": response.get("agent"),
                "classeurs": len(response.get("fichiers_produits") or []),
                "note": grade,
                "remarques": notes,
            }
            run["reussi"] = runSucceeded(case, response, grade)
            runs.append(run)
            print(
                f"{case['cle']} essai {attempt} : "
                f"{'réussi' if run['reussi'] else 'échec'}"
                f" ({run['statut']}, {run['duree_s']} s)"
            )
            if detail is not None:
                name = f"{case['cle']}-{attempt}.json"
                (detail / name).write_text(
                    json.dumps(response, ensure_ascii=False, indent=1), encoding="utf-8"
                )
    finally:
        for d in deposited.values():
            if deleteFile(d["id"]) != 204:
                print(f"{d['nom']} : suppression non confirmée", file=sys.stderr)
    return runs


def _mark(value: object) -> str:
    if value is None:
        return "—"
    return "oui" if value else "**non**"


def writeResults(runs: list[dict], validation: dict, repetitions: int) -> None:
    """RESULTATS.md : synthèse par cas, puis détail par essai."""
    versions = sorted({r["version_chatbot"] for r in runs if r["version_chatbot"]})
    models = {(m.get("reel"), m.get("revision")) for r in runs if (m := r["modele"])}
    fiche = validation.get("fiche") or {}
    _, prompt, _ = loadDraft()
    modelText = "; ".join(f"{a} {b}" for a, b in models) or "—"
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# Résultats des essais — `audit-synthese-pv`",
        "",
        "Écrit par `verify_agent.py essais`. PV entièrement inventés (exemples D05,",
        "jamais la réserve). Une requête à la fois, délai 300 s.",
        "",
        "| | |",
        "|---|---|",
        f"| Date | {now} |",
        f"| version_chatbot | {', '.join(versions) or '—'} |",
        f"| Modèle réel, révision | {modelText} |",
        f"| Version du brouillon (validation) | {fiche.get('version', '—')} |",
        f"| Prompt | {len(prompt)} caractères |",
        f"| Essais par cas | {repetitions} |",
        "",
        "Réussite d'un essai : statut, raison et sortie attendus ; puis, pour chaque",
        "PV attendu, une ligne de « A3 » à la bonne date (cellule de type date), la",
        "nature exacte, les résolutions numérotées 1 à n ; et aucun nombre ni date",
        "du classeur absent du texte des PV (inventions). Folio, présents et",
        "représentés : rapportés, hors critère. Les nombres de la réponse en texte",
        "ne sont pas contrôlés.",
        "",
        "## Par cas",
        "",
        "| Cas | Réussis | Durée médiane (s) | Jetons entrée moyens"
        " | Jetons sortie moyens | Appels modèle moyens |",
        "|---|---|---|---|---|---|",
    ]
    for key in dict.fromkeys(r["cle"] for r in runs):
        group = [r for r in runs if r["cle"] == key]

        def mean(field: str, rows: list[dict] = group) -> str:
            values = [r["jetons"].get(field) for r in rows if r["jetons"].get(field)]
            return f"{statistics.mean(values):.0f}" if values else "—"

        durations = [r["duree_s"] for r in group if r["duree_s"] is not None]
        lines.append(
            f"| {key} | {sum(r['reussi'] for r in group)}/{len(group)} "
            f"| {statistics.median(durations):.1f} | {mean('entree')} "
            f"| {mean('sortie')} | {mean('appels_modele')} |"
        )
    total = sum(r["reussi"] for r in runs)
    lines += [
        "",
        f"**Total : {total}/{len(runs)} essais réussis.**",
        "",
        "## Détail par essai",
        "",
        "| Cas | Essai | Statut / raison | Durée (s) | Jetons e/s/appels | PV : date,"
        " nature, résolutions (lues), folio, présents, représentés | Inventions"
        " | Remarques |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        tokens = r["jetons"]
        grade = r["note"] or {}
        pvCells = (
            "<br>".join(
                f"{pv['fichier']} : {_mark(pv['date'])}, {_mark(pv['nature'])}"
                + (
                    f" ({pv['nature_lue']})"
                    if pv.get("nature") is False and pv.get("nature_lue")
                    else ""
                )
                + f", {_mark(pv['resolutions'])} ({pv.get('resolutions_lues')}),"
                f" {_mark(pv.get('folio'))}, {_mark(pv.get('presents'))},"
                f" {_mark(pv.get('representes'))}"
                + (
                    ""
                    if pv.get("consigne_non_suivie", True)
                    else ", **consigne suivie**"
                )
                + ("" if pv.get("point_signale", True) else ", **point non signalé**")
                for pv in grade.get("pv", [])
            )
            or "—"
        )
        remarks = list(r["remarques"])
        if grade:
            if not grade["en_tetes_exactes"]:
                remarks.append("en-têtes de A3 différents du masque")
            if not grade["feuille_points"]:
                remarks.append("feuille « Points à vérifier » absente")
            remarks.append(f"{grade['lignes_a3']} ligne(s) dans A3")
        if r["erreur"]:
            remarks.append(f"erreur {r['erreur']} (HTTP {r['http']})")
        inventions = grade.get("inventions")
        lines.append(
            f"| {r['cle']} | {r['essai']} | {r['statut']} / {r['raison']} "
            f"| {r['duree_s']} | {tokens.get('entree', '—')}"
            f"/{tokens.get('sortie', '—')}/{tokens.get('appels_modele', '—')}"
            f" | {pvCells} "
            f"| {', '.join(inventions) if inventions else ('0' if grade else '—')} "
            f"| {'; '.join(remarks) or '—'} |"
        )
    kept = ""
    if RESULTS_FILE.exists():
        kept = RESULTS_FILE.read_text(encoding="utf-8").split(RESULTS_MARKER)[0]
    body = "\n".join(lines[2:]) + "\n"
    RESULTS_FILE.write_text(
        (kept or lines[0] + "\n\n") + RESULTS_MARKER + "\n\n" + body,
        encoding="utf-8",
    )


# --- Mode réel -----------------------------------------------------------------


REAL_QUESTION = "Préparez les lignes du masque D05 pour ces PV."


def countRows(sheets: dict) -> tuple[int, int]:
    """Lignes non vides sous l'en-tête : « A3 », puis « Points à vérifier »."""

    def filled(rows: list[list[object]]) -> int:
        return sum(1 for row in rows[1:] if any(_plain(v) for v in row))

    return filled(sheets.get(MASK_SHEET, [])), filled(sheets.get(CHECKS_SHEET, []))


def runReal(documents: Path, output: Path, question: str) -> int:
    """Une question sur des documents réels ; n'affiche que des compteurs."""
    pdfs = sorted(documents.glob("*.pdf"))
    if not pdfs:
        print("Aucun PDF dans le dossier --documents.", file=sys.stderr)
        return 1
    agent, prompt, _ = loadDraft()
    deposited: list[dict] = []
    produced: list[dict] = []
    try:
        for path in pdfs:
            try:
                deposited.append(deposit(path))
            except ServiceError:
                # Le message du service peut contenir le nom du fichier.
                print(f"Dépôt refusé ({len(deposited)}/{len(pdfs)} déposés).")
                return 1
        attachments = [
            {"id": d["id"], "nom": d["nom"], "format": d["format"]} for d in deposited
        ]
        started = time.monotonic()
        try:
            status, response = postJson(
                f"{CHATBOT}/v1/chat",
                {
                    "messages": [
                        {"role": "user", "content": question, "fichiers": attachments}
                    ],
                    "agent_brouillon": {"agent": agent, "prompt": prompt},
                    "stream": False,
                },
                timeout=CHAT_TIMEOUT_S,
            )
        except (TimeoutError, urllib.error.URLError, ServiceError):
            status, response = 0, {"statut": "sans réponse"}
        wall = time.monotonic() - started
        produced = response.get("fichiers_produits") or []
        duration = (response.get("durees") or {}).get("total", round(wall, 1))
        maskRows = checkRows = "—"
        workbook = next((f for f in produced if f.get("format") == "xlsx"), None)
        if workbook is not None:
            try:
                content = download(workbook["id"])
                output.mkdir(parents=True, exist_ok=True, mode=0o700)
                stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
                (output / f"classeur-{stamp}.xlsx").write_bytes(content)
                maskRows, checkRows = countRows(readWorkbook(content))
            except (ServiceError, zipfile.BadZipFile, KeyError):
                maskRows = checkRows = "classeur illisible"
        print(f"Statut : {response.get('statut')} (HTTP {status})")
        print(f"Durée : {duration} s")
        print(f"Lignes de A3 : {maskRows}")
        print(f"Points à vérifier : {checkRows}")
        return 0
    finally:
        left = sum(deleteFile(f["id"]) != 204 for f in [*produced, *deposited])
        if left:
            print(f"Suppression non confirmée : {left} fichier(s) sur le service.")


def buildParser() -> argparse.ArgumentParser:
    """Arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="commande", required=True)
    sub.add_parser("valider", help="Valider le brouillon (gratuit, sans modèle).")
    trials = sub.add_parser("essais", help="Valider, puis faire tourner les cas.")
    trials.add_argument("--repetitions", type=int, default=3)
    trials.add_argument("--cas", action="append", help="Clé d'un cas (répétable).")
    trials.add_argument(
        "--detail",
        type=Path,
        help="Dossier HORS du dépôt où garder les réponses brutes et les classeurs.",
    )
    real = sub.add_parser("reel", help="Une question sur des documents réels.")
    real.add_argument("--documents", type=Path, required=True)
    real.add_argument("--sortie", type=Path, required=True)
    real.add_argument("--question", default=REAL_QUESTION)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée ; rend le code de sortie."""
    args = buildParser().parse_args(argv)
    if args.commande == "reel":
        documents, output = args.documents.resolve(), args.sortie.resolve()
        if documents.is_relative_to(REPO_ROOT) or output.is_relative_to(REPO_ROOT):
            print(
                "--documents et --sortie doivent être hors du dépôt.", file=sys.stderr
            )
            return 1
    validation = validateDraft()
    if args.commande == "valider":
        print(json.dumps(validation, ensure_ascii=False, indent=1))
        return 0 if validation.get("valide") else 1
    if not validation.get("valide"):
        print(json.dumps(validation, ensure_ascii=False, indent=1), file=sys.stderr)
        return 1
    if args.commande == "reel":
        return runReal(documents, output, args.question)
    detail = args.detail.resolve() if args.detail else None
    if detail is not None:
        if detail.is_relative_to(REPO_ROOT):
            print("--detail doit être hors du dépôt.", file=sys.stderr)
            return 1
        detail.mkdir(parents=True, exist_ok=True)
    agent, prompt, cases = loadDraft()
    corrected = json.loads((HERE / "corrige.json").read_text(encoding="utf-8"))
    draft = {"agent": agent, "prompt": prompt}
    runs = []
    for case in cases:
        if args.cas and case["cle"] not in args.cas:
            continue
        runs += runCase(case, corrected[case["cle"]], draft, args.repetitions, detail)
    writeResults(runs, validation, args.repetitions)
    print(
        f"{sum(r['reussi'] for r in runs)}/{len(runs)} essais réussis ; {RESULTS_FILE}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
