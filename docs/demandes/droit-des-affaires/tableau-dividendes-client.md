# Demande — mise en forme du tableau des dividendes pour le client

| | |
|---|---|
| **Demandeur** | Séverine |
| **Pôle** | Droit des affaires |
| **Date** | 2026-12-02 |

## Besoin exprimé

« Poly produit un tableau récapitulatif des dividendes en Word, que le pôle
remet en forme à la main avant l'envoi au client : police Calibri, colonne
“Dividendes nets versés (a-e)” en jaune, ajout en bas de deux phrases
surlignées (prélèvements sociaux effectués par le cabinet, montant et date du
prélèvement), renommage du fichier. »

## Outil actuel

Poly produit le tableau ; le pôle le retouche à la main dans Word avant
l'envoi.

## Problème constaté

Une retouche manuelle répétée à chaque dossier : police, couleur de colonne,
deux phrases à écrire avec un montant et une date, renommage. Temps passé et
fréquence non chiffrés à ce jour.

## Pistes

- Un skill Claude Team qui applique la mise en forme au document Poly :
  `skills/droit-des-affaires/tableau-dividendes-client/` (spécification et questions ouvertes
  dans sa fiche).
- Le code fait les contrôles (e = c + d, net = a − e) et signale les écarts
  sans les corriger ; le montant de la phrase est recopié du tableau, jamais
  calculé par le modèle.
- À évaluer aussi : un modèle Word ou un réglage de Poly qui produirait
  directement la bonne forme, sans skill.
