# /// script
# requires-python = ">=3.13"
# dependencies = ["pypdf==7.2.0"]
# ///
"""Convertit un dossier de PDF en magasin JSONL `{nom, contenu}` pour DocumentStore.

    docker compose run --rm -v <pdf>:/pdf:ro -v <sortie>:/sortie \\
        agent-dividendes uv run --script scripts/convert_real_pdfs.py \\
        /pdf /sortie/magasin.jsonl --seulement-pv

Pourquoi `pypdf` est déclaré ici et pas dans `pyproject.toml` : la conversion
d'un PDF est hors du périmètre de la mesure (l'agent lit du texte). La
dépendance ne sert qu'à ce script, `uv run --script` l'installe à part, sans
toucher à `uv.lock` ni à l'image.

Ce script sert à de **vrais** PV. Il n'affiche donc que des compteurs, numérotés
1, 2, 3… : jamais un nom de fichier, jamais un extrait, jamais le message d'une
exception (qui peut citer le fichier). Le nom de chaque document dans le magasin
est le nom du fichier sans `.pdf` ; il n'est écrit que dans le magasin.

Il refuse d'écrire le magasin dans le dépôt : un vrai PV n'y entre jamais.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from pypdf import PdfReader

PV_MARKER = "-PV-"
REPO_ROOT = Path(__file__).resolve().parents[1]


def buildParser() -> argparse.ArgumentParser:
    """Décrit les arguments de la ligne de commande."""
    parser = argparse.ArgumentParser(description="Convertit des PDF en magasin JSONL.")
    parser.add_argument("dossier", type=Path, help="Dossier des PDF à convertir.")
    parser.add_argument("sortie", type=Path, help="Fichier JSONL à écrire.")
    parser.add_argument(
        "--seulement-pv",
        action="store_true",
        dest="onlyPv",
        help=f"Ne garder que les fichiers dont le nom contient « {PV_MARKER} ».",
    )
    parser.add_argument(
        "--ecraser",
        action="store_true",
        dest="overwrite",
        help="Remplacer le fichier de sortie s'il existe.",
    )
    return parser


def convertPdf(path: Path) -> tuple[str, int, int]:
    """Rend le texte du PDF, son nombre de pages et de pages sans texte."""
    reader = PdfReader(path)
    pageTexts = [(page.extract_text() or "").strip() for page in reader.pages]
    emptyPages = sum(1 for text in pageTexts if not text)
    return "\n\n".join(text for text in pageTexts if text), len(pageTexts), emptyPages


def main() -> int:
    """Point d'entrée. Rend 0 si tout est converti, 1 sinon."""
    args = buildParser().parse_args()
    # Les avertissements de pypdf ne sortent pas : on ne sait pas ce qu'ils citent.
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)

    output = args.sortie.resolve()
    if output.is_relative_to(REPO_ROOT):
        print("Sortie refusée : elle est dans le dépôt.", file=sys.stderr)
        return 1
    if output.exists() and not args.overwrite:
        print("Sortie refusée : le fichier existe (--ecraser).", file=sys.stderr)
        return 1
    if not args.dossier.is_dir():
        print("Dossier des PDF introuvable.", file=sys.stderr)
        return 1

    pdfs = sorted(
        path
        for path in args.dossier.iterdir()
        if path.is_file() and path.suffix.lower() == ".pdf"
    )
    kept = [path for path in pdfs if not args.onlyPv or PV_MARKER in path.name]
    print(f"PDF trouvés : {len(pdfs)}, retenus : {len(kept)}")

    records: list[dict[str, str]] = []
    failures = 0
    for number, path in enumerate(kept, start=1):
        try:
            content, pages, emptyPages = convertPdf(path)
        except Exception as error:  # compté et signalé, jamais avalé
            failures += 1
            print(f"{number} : illisible ({type(error).__name__})")
            continue
        records.append({"nom": path.stem, "contenu": content})
        print(
            f"{number} : {pages} pages, {len(content)} caractères, "
            f"{emptyPages} pages sans texte"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    output.chmod(0o600)

    print(f"Documents écrits : {len(records)}, illisibles : {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
