# Demande — synthèse des PV pour le masque D05

| | |
|---|---|
| **Demandeur** | référent audit, à préciser |
| **Pôle** | Audit |
| **Réf. catalogue** | D05, onglet A3 |
| **Date** | 2026-12-03 |

## Besoin exprimé

« Pour chaque PV d'AG ou de CA, remplir une ligne du masque Revisaudit :
Date PV | Nature de l'AG | N° folio | Nbre de présents | Nbre de
représentés | Commentaires. “Commentaires” = synthèse des résolutions
numérotées (“1. Objet : décision, montants, résultat du vote”). »

Contexte : audit légal, phase finale, tous utilisateurs. Échéance : deux
jours (2026-12-04).

## Outil actuel

Saisie manuelle dans le masque Revisaudit, PV par PV.

## Problème constaté

Une ligne à remplir à la main pour chaque PV du dossier, avec la synthèse
de toutes ses résolutions. Temps passé et fréquence non chiffrés à ce jour.

## Pistes

- Un agent sur le LLM local, `agents/audit/d05-pv/` : le modèle recopie,
  le code écrit le .xlsx et contrôle la numérotation des résolutions ;
  l'auditeur relit et reporte. Les PV restent au cabinet (décision du
  2026-12-03 : pas de skill Claude Team).
- À éclaircir avec le référent audit : import direct dans Revisaudit, ou
  copier-coller depuis le .xlsx.
