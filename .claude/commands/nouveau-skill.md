---
description: Créer un skill — branche, dossier copié du modèle, fiche remplie, ligne d'index
---

Crée un nouveau skill selon « Conventions des skills » dans `CLAUDE.md`.

Arguments éventuels : $ARGUMENTS

## 1. Recueillir les informations

Demande ce qui manque dans les arguments, en une seule question groupée :

- **le nom** : en français, kebab-case, sans accents ;
- **le demandeur** : prénom et pôle, ou rôle — aucun nom de client ;
- **le besoin** : deux ou trois phrases, sans donnée réelle.

Si le pôle n'est pas donné, écris « à préciser » : ne le devine pas.

Refuse et redemande si le nom ne respecte pas `^[a-z0-9]+(-[a-z0-9]+)*$`,
commence par `_`, ou si `skills/<nom>/` ou la branche `skill/<nom>` existe
déjà. Si le besoin cite un client, un montant ou une date réels, dis-le et
demande une reformulation inventée : ce dépôt est public.

## 2. Avant de toucher à Git

- Sur le serveur de staging, applique la règle des horaires (`date`).
- `git status --short` : si l'arbre n'est pas propre, arrête-toi et demande
  quoi faire des modifications en cours. Ne les emporte pas sur la branche
  du skill sans accord.

## 3. Créer

```bash
git fetch origin
git switch -c skill/<nom> origin/staging
cp -r skills/_modele skills/<nom>
```

Puis :

- `skills/<nom>/SKILL.md` : `name: <nom>` ; laisse la `description` et les
  sections à remplir, avec leurs commentaires.
- `skills/<nom>/README.md` : titre, Demandé par, Date de la demande (date du
  jour, lue par `date`), Problème à résoudre (le besoin, reformulé sans
  l'enrichir), statut « idée », fiche de demande (`docs/demandes/<nom>.md`
  si elle existe, sinon « aucune »), première ligne datée du journal.
- Statuts possibles, pour la fiche comme pour l'index : idée, cadrage, en
  cours, test, validé, déployé, en pause, abandonné. Un skill neuf est
  « idée ».
- `README.md` racine : une ligne à la fin du tableau « Index » —
  `| <nom> | skill | <pôle> | <demandeur> | idée | skills/<nom>/ |`.

## 4. Rendre la main

Montre `git status` et `git diff`, puis propose le commit
`[<nom>] Créer la fiche du skill`. **Tu ne commites pas et tu ne pousses pas
sans accord explicite.** Tu ne crées pas de PR.
