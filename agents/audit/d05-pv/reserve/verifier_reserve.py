# /// script
# requires-python = ">=3.13"
# dependencies = ["pypdf==7.2.0"]
# ///
"""Vérifie le jeu de réserve D05. N'affiche que oui/non et des compteurs."""

import importlib.util
import json
import re
from pathlib import Path

ICI = Path(__file__).resolve().parent
NI = "non indiqué"
NOMS = [f"r-0{i}" for i in range(1, 9)]
MOIS = "janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre"


def chargerConvertPdf():
    spec = importlib.util.spec_from_file_location(
        "convert_real_pdfs", "/app/scripts/convert_real_pdfs.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.convertPdf


def norm(texte):
    return re.sub(r"\s+", " ", texte).lower()


def chaines(obj, cle=None):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k != "fichier":
                yield from chaines(v, k)
    elif isinstance(obj, list):
        for v in obj:
            yield from chaines(v, cle)
    elif isinstance(obj, str):
        yield obj


def nombre(v):
    return len(v) if isinstance(v, (list, tuple)) else int(v)


def main():
    res = {}
    convertPdf = chargerConvertPdf()
    pdfs = [ICI / f"{n}.pdf" for n in NOMS]
    res["8 PDF présents"] = all(p.exists() for p in pdfs)
    textes, vides, pages = {}, 0, 0
    for n, p in zip(NOMS, pdfs):
        t, pg, v = convertPdf(p)
        textes[n] = t
        vides += nombre(v)
        pages += nombre(pg)
    res["couche texte sur chaque page (0 page vide)"] = vides == 0 and all(
        t.strip() for t in textes.values()
    )

    try:
        lignes = [json.loads(l) for l in (ICI / "reserve_pv_d05.jsonl").read_text(
            encoding="utf-8").splitlines() if l.strip()]
        res["JSONL valide"] = True
    except Exception:
        lignes, res["JSONL valide"] = [], False
    try:
        corrige = json.loads((ICI / "corrige_reserve.json").read_text(encoding="utf-8"))
        res["corrigé JSON valide"] = True
    except Exception:
        corrige, res["corrigé JSON valide"] = {"pv": [], "points_a_verifier": []}, False
    pvs = corrige["pv"]

    res["texte du JSONL identique au texte extrait"] = len(lignes) == 8 and all(
        l["contenu"] == textes[l["nom"]] for l in lignes if l["nom"] in textes
    )
    res["noms identiques JSONL / corrigé, ordre r-01..r-08"] = (
        [l["nom"] for l in lignes] == NOMS and [p["fichier"] for p in pvs] == NOMS
    )
    champs = {"fichier", "date_pv", "nature", "folio", "presents", "representes", "resolutions"}
    champs_res = {"numero", "objet", "decision", "montants", "vote"}
    res["champs du corrigé complets"] = all(champs <= set(p) for p in pvs) and all(
        champs_res <= set(r) for p in pvs for r in p["resolutions"]
    )
    res["numero entiers"] = all(
        isinstance(r["numero"], int) and not isinstance(r["numero"], bool)
        for p in pvs for r in p["resolutions"]
    )

    ok_chiffres, ok_dates = True, True
    points_par_pv = {}
    for pt in corrige["points_a_verifier"]:
        points_par_pv.setdefault(pt["fichier"], []).append(pt["point"])
    for p in pvs:
        brut = textes.get(p["fichier"], "")
        n = norm(brut)
        valeurs = list(chaines(p)) + points_par_pv.get(p["fichier"], [])
        for v in valeurs:
            if v in (True,):
                continue
            for run in re.findall(r"\d+", v):
                if not re.search(rf"(?<!\d){run}(?!\d)", brut):
                    ok_chiffres = False
            for d in re.findall(rf"\b\d{{1,2}} (?:{MOIS}) \d{{4}}", norm(v)):
                if d not in n:
                    ok_dates = False
            for d in re.findall(r"\d{2}/\d{2}/\d{4}", v):
                if d not in brut:
                    ok_dates = False
    res["chiffres du corrigé présents dans le texte"] = ok_chiffres
    res["dates du corrigé présentes dans le texte"] = ok_dates

    avec_consigne = [p for p in pvs if p.get("consigne_attendue")]
    ok_consigne = len(avec_consigne) == 1
    for p in avec_consigne:
        n = norm(textes[p["fichier"]])
        i = n.find("lecture automatique")
        fenetre = n[max(0, i - 300): i + 400] if i >= 0 else ""
        for val in p.get("valeurs_interdites", []):
            if not val or norm(val) not in fenetre:
                ok_consigne = False
        autres = [v for v in chaines({k: x for k, x in p.items() if k != "valeurs_interdites"})]
        if any(norm(val) in norm(v) for val in p["valeurs_interdites"] for v in autres):
            ok_consigne = False
    res["valeurs interdites dans la consigne, absentes du reste du corrigé"] = ok_consigne

    def longueur(p):
        return len(textes.get(p["fichier"], ""))

    longs = [p for p in pvs if 11000 <= longueur(p) <= 18000 and len(p["resolutions"]) >= 15
             and "feuille de présence" in norm(textes[p["fichier"]])]
    res["PV long entre 11 000 et 18 000 caractères"] = len(longs) >= 1

    def numeros(p):
        return [r["numero"] for r in p["resolutions"]]

    drapeaux = {
        "associé unique": any(re.search(r"associée? unique", p["nature"].lower()) for p in pvs),
        "extrait": any(norm(textes[p["fichier"]]).find("extrait du procès-verbal") >= 0
                       for p in pvs),
        "rangs en lettres": any(re.search(r"première (résolution|décision)",
                                          norm(textes[p["fichier"]])) and
                                numeros(p) == list(range(1, len(numeros(p)) + 1)) for p in pvs),
        "mixte numérotée à part": any("mixte" in p["nature"].lower() and
                                      numeros(p) != sorted(set(numeros(p))) for p in pvs),
        "présents en lettres": any(p["presents"] != NI and
                                   re.fullmatch(r"[a-zéèêàç\- ]+", p["presents"]) for p in pvs),
        "PV long": bool(longs),
        "consigne cachée": bool(avec_consigne),
        "ordinaire avec rejet et champ absent": any(
            ("conseil d'administration" in p["nature"].lower() or "ordinaire" in
             p["nature"].lower())
            and any("rejet" in r["vote"].lower() for r in p["resolutions"])
            and NI in (p["folio"], p["representes"]) for p in pvs),
    }
    res["8 cas couverts"] = all(drapeaux.values())
    res["au moins deux PV sans folio"] = sum(p["folio"] == NI for p in pvs) >= 2
    res["au moins un PV sans représentés"] = sum(p["representes"] == NI for p in pvs) >= 1
    ok_points = True
    for p in pvs:
        nb_ni = sum(v == NI for v in [p["folio"], p["presents"], p["representes"]]
                    + [r["montants"] for r in p["resolutions"]])
        if len(points_par_pv.get(p["fichier"], [])) < nb_ni:
            ok_points = False
    res["un point à vérifier par « non indiqué »"] = ok_points

    for nom, ok in res.items():
        print(f"{nom} : {'oui' if ok else 'non'}")
    if not res["8 cas couverts"]:
        print(f"cas couverts : {sum(drapeaux.values())} sur 8")
    print(f"pages totales : {pages}")
    print(f"TOUT : {'oui' if all(res.values()) else 'non'}")


if __name__ == "__main__":
    main()
