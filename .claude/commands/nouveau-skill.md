---
description: Créer un skill — branche, dossier copié du modèle, fiche remplie, ligne d'index
---

Crée un nouveau skill selon « Conventions des skills » dans `CLAUDE.md`.

Arguments éventuels : $ARGUMENTS

## 1. Recueillir les informations

**Le pôle d'abord**, seul : Droit des affaires, Audit, ou un autre. Il décide
du dossier (`skills/<pôle>/`, kebab-case sans accents) et de la question
suivante. Un pôle sans dossier : le dire, et ne créer le dossier qu'avec
accord.

Puis, en une seule question groupée, ce qui manque dans les arguments :

- **pour l'Audit, la référence du catalogue** : identifiant et onglet
  (ex. « D05, onglet A3 ») ;
- **le nom** : en français, kebab-case, sans accents. Pour l'Audit, il
  commence par l'identifiant du catalogue en minuscules (`d05-…`) ;
- **le demandeur** : prénom, ou rôle — aucun nom de client ; « à préciser »
  s'il n'est pas connu ;
- **le besoin** : deux ou trois phrases, sans donnée réelle.

Refuse et redemande si le nom ne respecte pas `^[a-z0-9]+(-[a-z0-9]+)*$`,
commence par `_`, ne commence pas par l'identifiant du catalogue (Audit), ou
si `skills/<pôle>/<nom>/` ou la branche `skill/<pôle>-<nom>` existe déjà. Si
le besoin cite un client, un montant ou une date réels, dis-le et demande une
reformulation inventée : ce dépôt est public.

## 2. Avant de toucher à Git

- Sur le serveur de staging, applique la règle des horaires (`date`).
- `git status --short` : si l'arbre n'est pas propre, arrête-toi et demande
  quoi faire des modifications en cours. Ne les emporte pas sur la branche
  du skill sans accord.

## 3. Créer

```bash
git fetch origin
git switch -c skill/<pôle>-<nom> origin/staging
cp -r skills/_modele skills/<pôle>/<nom>
```

Puis :

- `skills/<pôle>/<nom>/SKILL.md` : `name: <nom>` ; laisse la `description` et
  les sections à remplir, avec leurs commentaires.
- `skills/<pôle>/<nom>/README.md` : titre, Pôle, Réf. catalogue (« — » hors
  catalogue), Demandé par, Date de la demande (date du jour, lue par
  `date`), Problème à résoudre (le besoin, reformulé sans l'enrichir),
  statut « idée », fiche de demande (`docs/demandes/<pôle>/<nom>.md` si elle
  existe, sinon « aucune »), première ligne datée du journal.
- Statuts possibles, pour la fiche comme pour l'index : idée, cadrage, en
  cours, test, validé, déployé, en pause, abandonné. Un skill neuf est
  « idée ».
- `README.md` racine : une ligne à la fin du tableau « Index » —
  `| <nom> | skill | <pôle> | <réf. catalogue> | <demandeur> | idée | skills/<pôle>/<nom>/ |`.

## 4. Rendre la main

Montre `git status` et `git diff`, puis propose le commit
`[<nom>] Créer la fiche du skill`. **Tu ne commites pas et tu ne pousses pas
sans accord explicite.** Tu ne crées pas de PR.
