# Fiche — tableau-dividendes-client

<!--
Fiche de suivi, lue par Florian. Ce dépôt est public : aucun nom de client,
aucune donnée réelle, aucun montant ni date tirés d'un vrai dossier.
« Demandé par » : prénom et pôle, ou rôle — rien de plus.
-->

| | |
|---|---|
| **Pôle** | Droit des affaires |
| **Réf. catalogue** | — |
| **Demandé par** | Séverine |
| **Date de la demande** | 2026-12-02 |
| **Fiche de demande** | [docs/demandes/droit-des-affaires/tableau-dividendes-client.md](../../../docs/demandes/droit-des-affaires/tableau-dividendes-client.md) |
| **Statut** | en pause <!-- idée / cadrage / en cours / test / validé / déployé / en pause / abandonné --> |
| **Données utilisées** | inventées uniquement |

## Problème à résoudre

Poly produit un tableau récapitulatif des dividendes en Word, que le pôle
remet en forme à la main avant l'envoi au client : police, mise en évidence
de la colonne des dividendes nets, deux phrases ajoutées en bas, renommage du
fichier. Le skill automatise cette mise en forme.

## Spécification

<!-- Spécification de la demande, non validée : voir « Questions ouvertes ».
Le script de mise en forme n'est pas écrit tant qu'elle n'est pas cadrée. -->

### Entrée

Le tableau Word produit par Poly. Exemple inventé, avant mise en forme :
`exemples/tableau-avant-mise-en-forme.docx` (généré par
`scripts/generate_example.py`).

### Colonnes

Dans cet ordre :

| Repère | Intitulé |
|---|---|
| | Bénéficiaires |
| (a) | Dividendes bruts alloués |
| (b) | Dividendes soumis aux Prlvts sociaux |
| | Dividendes soumis à charges sociales |
| (c) | Montant de la retenue à la source* |
| (d) | Montant du PFU (12,8% des dividendes bruts hors PEA) |
| (e) | Total versé au trésor public (c+d) |
| | Dividendes nets versés (a-e) |

### Mise en forme

- Police Calibri sur tout le document.
- Colonne « Dividendes nets versés (a-e) » en jaune.
- En bas du tableau, deux phrases surlignées, dans cet ordre :
  1. « Pour information, la transmission de la déclaration ainsi que le
     paiement, relatifs aux prélèvements sociaux sur les dividendes ont été
     effectués par nos soins. »
  2. « Le prélèvement de {montant} euros sera effectué sur votre compte au
     plus tard le {date}. »
- `{montant}` : la colonne (e), ligne total, recopiée du tableau.

### Nom du fichier

`AAAAMM-TAB RECAP DIV-<référence AG>`

### Contrôles par le code

- Sur chaque ligne, total compris : e = c + d, et net = a − e.
- Un écart est **signalé, jamais corrigé** : le tableau rendu garde les
  valeurs de Poly.
- Les montants sont lus comme des nombres (espaces, virgule décimale), comme
  dans `src/agent/amounts.py`.

### Questions ouvertes

À trancher avec le pôle avant d'écrire le script :

1. **Date du prélèvement** : quelle règle de calcul ? Deux règles
   différentes sont sur la table, la question reste ouverte :
   - Séverine (2026-12-02) : « le prélèvement est le 15 du mois suivant la
     date de déclaration ». Son exemple : dividendes en décembre, 2777 en
     janvier, prélèvement en février. Un exemple précis lui est demandé.
   - L'agent dividendes : échéance 2777 le 15 du mois suivant la mise en
     paiement.

   En attendant, la date est fournie à la main au script
   (`--date-prelevement`).
2. **AAAAMM et référence AG** : d'où viennent-ils ? Écrits dans le document
   Poly, dans son nom de fichier, ou saisis par le collaborateur ?
3. **Surlignage** : quelle couleur pour les deux phrases ? Le même jaune que
   la colonne ?
4. **Montant du prélèvement** : constaté sur un tableau réel (2026-12-02),
   le montant de la phrase correspond à la colonne (e) « Total versé au
   trésor public », ligne total. Reste ouvert : la cohérence avec la phrase
   précédente, qui parle de prélèvements sociaux, alors que (e) = retenue +
   PFU. Question posée au pôle.
5. **L'astérisque de (c)** : à quelle note renvoie-t-il, et la note fait-elle
   partie du tableau Poly ?
6. **Format réel de la sortie Poly** : police, formats de montants, titre,
   lignes avant le tableau. L'exemple inventé suppose une forme ; un document
   Poly anonymisé par le pôle permettrait de la vérifier, sans entrer dans le
   dépôt.

## Journal des décisions

<!-- Une ligne par décision ou changement de statut, la plus récente en bas.
Chaque changement de statut se reporte dans l'index du README racine. -->

| Date | Décision | Par |
|---|---|---|
| 2026-12-02 | Fiche créée, statut « idée ». | Julian |
| 2026-12-02 | Spécification de la demande écrite, questions ouvertes listées ; pas de script de mise en forme avant cadrage. | Julian |
| 2026-12-02 | Statut « cadrage ». Montant de la phrase = colonne (e) ligne total, constaté sur un tableau réel ; règle de date de Séverine notée, différente de celle de l'agent : question ouverte. | Julian |
| 2026-12-03 | Statut « en pause » : le pôle Droit des affaires est en pause, priorité au skill Audit D05. Le script de mise en forme et ses tests sont écrits ; les questions ouvertes restent posées. Rangé sous `skills/droit-des-affaires/`. | Julian |
