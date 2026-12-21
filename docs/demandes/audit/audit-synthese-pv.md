# Demande — synthèse des PV pour le masque D05

| | |
|---|---|
| **Demandeur** | référent audit, à préciser |
| **Pôle** | Audit |
| **Réf. catalogue** | D05, onglet A3 |
| **Date** | 2026-12-03 (reprise le 2026-12-21 pour le chatbot IAltonéo) |

## Besoin exprimé

« Pour chaque PV d'AG ou de CA, remplir une ligne du masque Revisaudit :
Date PV | Nature de l'AG | N° folio | Nbre de présents | Nbre de
représentés | Commentaires. “Commentaires” = synthèse des résolutions
numérotées (“1. Objet : décision, montants, résultat du vote”). »

Contexte : audit légal, phase finale, tous utilisateurs.

## Outil actuel

Saisie manuelle dans le masque Revisaudit, PV par PV.

## Problème constaté

Une ligne à remplir à la main pour chaque PV du dossier, avec la synthèse
de toutes ses résolutions. Temps passé et fréquence non chiffrés à ce jour.

## Pistes

- 2026-12-03 : un agent sur le LLM local (`agents/audit/d05-pv/`, branche
  `staging`), où le code écrivait le .xlsx, convertissait la date et
  déduisait la nature du titre. Seuil tenu sur deux runs avec le prompt v3.
- 2026-12-21 : nouveau cadre (feu vert de Florian) : l'agent devient un
  dossier au format du chatbot IAltonéo,
  `apps/chatbot/agents/audit-synthese-pv/`. Plus de code dans l'agent : le
  modèle lit le PDF avec les outils du chatbot et écrit lui-même le classeur
  (feuille « A3 » et feuille « Points à vérifier »). La date et la nature,
  que le code corrigeait, sont désormais à la charge du prompt. Le code ne
  sert plus qu'à vérifier l'agent (`essais/audit-synthese-pv/`).
- Les questions ouvertes au référent audit (nature courte ou longue,
  présents en personnes, parts ou voix, folio sur plusieurs pages, longueur
  des commentaires, import ou copier-coller) restent ouvertes : voir
  `BESOIN.md`.
