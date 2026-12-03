# /// script
# requires-python = ">=3.13"
# dependencies = ["pypdf==7.2.0"]
# ///
"""Cherche dans le jeu de réserve D05 des motifs de données réelles.

    docker compose run --rm -T agent-audit-d05-pv uv run --script \\
        agents/audit/d05-pv/scripts/check_reserve_d05.py

Parcourt `reserve/` : le texte des PDF et leurs métadonnées, le magasin
JSONL, le corrigé et les scripts du sous-agent. N'affiche **que des
compteurs par motif**, jamais une valeur ni un nom de fichier : la session
qui le lance ne doit rien apprendre du jeu. Rend 0 si les motifs bloquants
sont à 0, sinon 1.

Les motifs ratissent large (un montant de neuf chiffres peut ressembler à un
SIREN) : un compteur non nul se relit à la main, par quelqu'un qui n'écrit
pas de prompt. Une adresse avec numéro et rue est comptée sans bloquer ; elle
ne bloque que suivie d'un code postal hors 99xxx ou d'une ville réelle connue.
"""

import json
import re
import sys
from pathlib import Path

RESERVE_DIR = Path(__file__).resolve().parents[1] / "reserve"

_SP = r"[   .]?"
PATTERNS = {
    # Neuf chiffres (SIREN) ou quatorze (SIRET), groupés ou non, clé de Luhn
    # valide : la clé écarte la plupart des montants.
    "siren_siret": re.compile(
        rf"(?<![\d,])\d{{3}}{_SP}\d{{3}}{_SP}\d{{3}}(?:{_SP}\d{{5}})?(?![\d,])"
    ),
    "rcs": re.compile(r"\bR\.?\s?C\.?\s?S\.?\b|\bregistre du commerce\b", re.I),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "telephone": re.compile(r"(?<!\d)(?:\+33[ .]?|0)[1-9](?:[ . -]?\d{2}){4}(?!\d)"),
    "iban": re.compile(
        r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b"
    ),
    "adresse_numero_rue": re.compile(
        r"\b\d{1,4}(?:\s?(?:bis|ter))?,?\s+"
        r"(?:rue|avenue|av\.|boulevard|bd|place|chemin|allée|impasse|quai|route|"
        r"cours|square|passage|voie)\b",
        re.I,
    ),
}
# Une adresse n'est bloquante que suivie d'un code postal hors 99xxx (les
# codes inventés du jeu) ou d'une ville réelle connue (décision du
# 2026-12-03 : les adresses fictives du jeu ont été relues à la main).
REAL_POSTCODE = re.compile(r"\b(?!99)\d{5}\b")
REAL_CITIES = re.compile(
    r"\b(?:Paris|Marseille|Lyon|Toulouse|Nice|Nantes|Montpellier|Strasbourg|"
    r"Bordeaux|Lille|Rennes|Reims|Toulon|Saint-[ÉE]tienne|Le Havre|Grenoble|"
    r"Dijon|Angers|N[îi]mes|Villeurbanne|Clermont-Ferrand|Le Mans|Aix-en-Provence|"
    r"Brest|Tours|Amiens|Limoges|Annecy|Perpignan|Boulogne-Billancourt|Metz|"
    r"Besan[çc]on|Orl[ée]ans|Rouen|Mulhouse|Caen|Nancy|Argenteuil|Montreuil|"
    r"Roubaix|Tourcoing|Avignon|Poitiers|Versailles|Pau|La Rochelle|Bayonne|"
    r"Neuilly-sur-Seine|Levallois-Perret|Courbevoie|Nanterre|Cr[ée]teil|"
    r"Saint-Denis|Vannes|Lorient|Quimper|Niort|Troyes|Chamb[ée]ry|Valence)\b"
)
# Ce qui suit une adresse, jusqu'à la fin de ligne ou 120 caractères.
_AFTER = 120


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def countPatterns(text: str) -> dict[str, int]:
    """Nombre d'occurrences de chaque motif dans un texte."""
    counts = {}
    for name, pattern in PATTERNS.items():
        found = pattern.findall(text)
        if name == "siren_siret":
            found = [f for f in found if _luhn(re.sub(r"\D", "", f))]
        counts[name] = len(found)
    counts["adresse_bloquante"] = sum(
        1
        for match in PATTERNS["adresse_numero_rue"].finditer(text)
        if REAL_POSTCODE.search(after := text[match.end() : match.end() + _AFTER])
        or REAL_CITIES.search(after)
    )
    return counts


# Comptés et affichés, mais non bloquants : une adresse fictive en a la forme.
NOT_BLOCKING = {"adresse_numero_rue"}


def reserveTexts(folder: Path) -> list[str]:
    """Tout le texte du jeu : PDF (texte et métadonnées), JSONL, JSON, scripts."""
    from pypdf import PdfReader

    texts = []
    for path in sorted(folder.iterdir()):
        if path.suffix == ".pdf":
            reader = PdfReader(path)
            texts += [page.extract_text() or "" for page in reader.pages]
            texts += [str(value) for value in (reader.metadata or {}).values()]
        elif path.suffix == ".jsonl":
            texts += [
                json.loads(line)["contenu"]
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        elif path.suffix in (".json", ".py"):
            texts.append(path.read_text(encoding="utf-8"))
    return texts


def main() -> int:
    """Affiche les compteurs par motif ; 0 si tous les motifs bloquants sont à 0."""
    if not RESERVE_DIR.is_dir():
        print("Dossier reserve/ introuvable.", file=sys.stderr)
        return 1
    texts = reserveTexts(RESERVE_DIR)
    totals = dict.fromkeys([*PATTERNS, "adresse_bloquante"], 0)
    for text in texts:
        for name, count in countPatterns(text).items():
            totals[name] += count
    print(f"Textes parcourus : {len(texts)}")
    for name, count in totals.items():
        note = " (non bloquant)" if name in NOT_BLOCKING else ""
        print(f"  {name} : {count}{note}")
    blocking = [count for name, count in totals.items() if name not in NOT_BLOCKING]
    print("Résultat :", "rien de bloquant" if not any(blocking) else "À RELIRE")
    return 0 if not any(blocking) else 1


if __name__ == "__main__":
    raise SystemExit(main())
