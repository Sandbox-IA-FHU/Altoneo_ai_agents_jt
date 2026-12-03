# agent-dividendes — extraction des dividendes depuis les PV d'assemblée générale

## Index

Les agents et skills de ce dépôt. Une ligne par projet, mise à jour à chaque
changement de statut (voir « Conventions des skills » dans `CLAUDE.md`).

| Nom | Type | Pôle | Réf. catalogue | Demandé par | Statut | Dossier |
|---|---|---|---|---|---|---|
| agent-dividendes | agent | Droit des affaires | — | proposition de Julian (projet IA) | en pause | racine du dépôt (`src/agent/`) |
| d05-pv | agent | Audit | D05, onglet A3 | référent audit, à préciser | en cours | `agents/audit/d05-pv/` |

d05-pv, 2026-12-03 — v3 : seuil tenu sur 2 runs sur 2 sur les 6 PV inventés, et sur le jeu de réserve de 8 PV écrit à l'aveugle (après deux corrections du contrôle faites après la mesure, vérifiées à la main). Détail dans sa fiche.

---

> **Statut** : en pause depuis le 2026-12-02 : le pôle Droit des affaires
> (retour de Séverine) indique que Poly produit déjà le tableau des dividendes
> et que le pôle ne traite que ses propres PV. Au moment de la pause : seuils
> tenus (prompt v2, hausse de charge acceptée).
> **Mise à jour** : 2026-12-02
> **Question posée** : un agent sur le LLM local peut-il extraire d'un PV
> d'AG d'approbation des comptes la décision de distribution, le montant
> total, les montants par associé et la date de mise en paiement, chacun avec
> le passage cité, sans jamais écrire un montant, un associé ou une date
> absents du PV ?
> **Seuil** (au moins deux runs identiques, sur chaque run) : 0 outil
> interdit, 0 invention sur 30 cas, au moins 26/30 réussis, au plus 1
> plafond ; l'échéance 2777 est calculée par le code, jamais par le modèle.
> **Verdict** : au 2026-12-01, le prompt v2 tient la réussite, l'invention,
> l'outil interdit et le plafond sur les deux jeux : jeu principal 29/30 et
> 29/30, jeu de réserve 15/15 et 15/15, 0 outil interdit et 0 invention sur
> les quatre runs (confirmé pour la réserve par relecture à la main des
> remarques de deux cas). Le critère de charge n'est pas tenu tel qu'écrit (+6 à +7 % sur
> le jeu principal) : la hausse a été acceptée par décision du 2026-12-01.
> Le prompt v1 tenait le seuil du jeu principal mais pas celui de la
> réserve (14/15 avec une invention, puis 15/15). Les deux versions
> diffèrent d'au plus un cas par run : rien ne montre que la v2 fait mieux.
> Jeux inventés : rien sur de vrais PV (voir « Le seuil »).

Projet dérivé du modèle d'agent à outils : une boucle plafonnée, un registre
d'outils, une validation humaine avant toute action sensible, et une
évaluation qui mesure la réussite, la retenue et la charge sur le LLM
partagé. L'agent lit des procès-verbaux d'assemblée générale et en extrait
les dividendes ; un collaborateur valide tout avant usage. Les PV du jeu
d'évaluation sont **inventés** : aucun vrai PV n'entre dans le dépôt.

Ce dépôt a d'abord porté un agent de synthèse, arrêté le 2026-10-30 : voir
« [Agent de synthèse, arrêté le 2026-10-30](#agent-de-synthèse-arrêté-le-2026-10-30) ».

> **Ce dépôt est public, et les projets qui en naissent aussi.** Tout ce qui y
> entre est lisible par n'importe qui et le reste pour toujours, historique
> compris. Aucune donnée réelle, aucune clé, aucun nom de client, aucune
> adresse de serveur — nulle part, y compris dans les messages de commit et
> les noms de branches. Voir `DONNEES.md` et `SECURITY.md` de l'organisation.

---

## Démarrer un projet

**Vous ne créez pas le dépôt vous-même.** Demandez-le à Florian (responsable),
en lui disant si le projet est **individuel ou à deux**. Il crée le dépôt
depuis ce modèle, vous y ajoute, pose les protections et crée la branche de
travail `staging`. Vous n'avez donc ni dépôt à créer ni branche `staging` à
créer : vous clonez, puis vous passez sur `staging`.

```bash
git clone https://github.com/Sandbox-IA-FHU/<nom-du-projet>.git
cd <nom-du-projet>
git switch staging
```

Premier commit, sur `staging` :

- remplacer l'en-tête de ce README ;
- renommer le service `agent-modele` en `agent-<nom-du-projet>` partout où il
  apparaît (`git grep -l agent-modele` les liste : `compose.yaml`,
  `.github/workflows/ci.yml`, `.claude/settings.json`, ce README,
  `CLAUDE.md`) ;
- mettre le nom du projet dans `pyproject.toml`, puis `uv lock` (sur le
  serveur : `docker compose run --rm agent-<nom-du-projet> uv lock`) ;
- remplir la section « Le projet » de `CLAUDE.md`.

## Le circuit de travail

Deux branches, sur le modèle du dépôt de production. Leurs protections sont
posées par Florian sur **ce dépôt** :

| Branche | Rôle | Règles |
|---|---|---|
| `staging` | branche de travail | push direct autorisé ; ni force-push, ni suppression |
| `main` | version validée, celle qui est importée en production | PR `staging` → `main` obligatoire, approuvée par Florian (code owner) après le dernier push, fusionnée en merge commit ; ni force-push, ni suppression |

```
push sur staging  →  PR staging → main  →  approbation de Florian
                  →  fusion en merge commit  →  import en production
```

La PR `staging` → `main` se fusionne en **merge commit**, jamais en squash ni
en rebase : ces deux modes réécrivent les commits, et `staging` et `main`
divergeraient à chaque fusion. Seul Florian approuve et fusionne ; le fichier
`.github/CODEOWNERS` le désigne comme relecteur obligatoire. Vous avez le
rôle **Write** sur le dépôt : vous ne pouvez ni modifier ses réglages ni ses
protections, et c'est voulu.

### Projet à deux

Chacun travaille sur **sa branche personnelle**, puis l'intègre dans
`staging` (voir « Branches de travail personnelles » dans le `CONTRIBUTING.md`
de l'organisation).

```bash
git switch staging
git pull --ff-only
git switch -c <branche-personnelle-en-francais>
```

Avant d'intégrer, mettez votre branche à jour avec ce que l'autre a déjà
intégré, et relancez les tests :

```bash
git fetch origin
git rebase origin/staging
uv run pytest     # sur le serveur : docker compose run --rm agent-<nom-du-projet> pytest
```

Puis intégrez dans `staging` et poussez :

```bash
git switch staging
git pull --ff-only
git merge --ff-only <branche-personnelle-en-francais>
git push origin staging
```

Si `git merge --ff-only` ou `git push` refuse, c'est que l'autre a intégré
entre-temps : revenez sur votre branche et recommencez à `git fetch origin`.
Une branche personnelle déjà poussée puis rebasée se repousse avec
`git push --force-with-lease` — sur votre branche personnelle uniquement,
jamais sur `staging` ni `main`.

---

## Démarrer

Deux façons, qui doivent marcher toutes les deux.

### Sur votre poste, avec `uv`

Prérequis : Python 3.13, [`uv`](https://docs.astral.sh/uv/), Git 2.40+.

```bash
uv sync
uv run ruff check .
uv run pytest
```

### Sur le serveur, en conteneur

Sur le serveur de staging, rien ne s'installe au niveau du système : `uv`
n'y est pas, et vous n'avez ni `sudo` ni accès au Docker du serveur. Vous
utilisez votre propre Docker **rootless**, sans GPU — l'agent n'en a pas
besoin, il appelle le LLM par son API.

```bash
docker compose run --rm agent-dividendes pytest
docker compose run --rm agent-dividendes ruff check .
docker compose run --rm agent-dividendes ruff format --check .
```

La première commande construit l'image. Le dépôt est monté dans le
conteneur : une modification de code est prise en compte sans reconstruire.
Après un changement de dépendances :

```bash
docker compose run --rm agent-dividendes uv add <paquet>
docker compose build agent-dividendes
```

Dans les deux cas, les tests passent **sans serveur et sans réseau** : ils
rejouent des réponses du LLM préparées à l'avance, au format de l'API.

### Faire tourner l'agent pour de vrai

```bash
cp .env.example .env
```

Renseignez `LLM_BASE_URL` et `LLM_MODEL_REVISION` (les deux valeurs sont
fournies par Florian). Par défaut, les scripts prennent le prompt
`prompts/agent_v2.md` et le jeu de `evaluations/jeux/` ; `--prompt`,
`--documents` et `--jeu` les remplacent.

```bash
uv run --env-file .env python scripts/run_agent.py "Extrais du PV « <nom> » les informations sur les dividendes."
uv run --env-file .env python scripts/evaluate.py --limite 3
```

En conteneur, qui lit `.env` tout seul, les mêmes commandes se lancent après
`docker compose run --rm agent-dividendes`.

`.env` est dans `.gitignore`. Il n'y entre jamais.

---

## Le LLM

Les agents n'appellent pas d'API externe : ils appellent le **LLM local**,
servi sur un GPU interne, par une API **compatible OpenAI**
(`/v1/chat/completions`).

| Variable | Rôle |
|---|---|
| `LLM_BASE_URL` | Adresse de l'API, terminée par `/v1`. Fournie par Florian, jamais écrite dans le dépôt. Obligatoire : l'agent refuse de démarrer sans elle. |
| `LLM_MODEL` | Nom exposé par le serveur : `altoneo-llm`. Il est **stable** : il ne change pas quand le modèle derrière change. |
| `LLM_API_KEY` | Vide aujourd'hui. Lue quand même, pour qu'une passerelle avec une clé par personne puisse venir sans toucher au code. |
| `LLM_MODEL_REVISION` | Révision exacte du modèle servi, fournie par Florian. Obligatoire pour une évaluation. |

**Le nom exposé n'est pas une version.** Un résultat d'évaluation consigne le
nom exposé, le modèle réel (que `evaluate.py` lit lui-même sur le serveur), la
révision et la date. Deux runs ne se comparent que si ces trois éléments sont
identiques.

**Appels d'outils.** Le modèle demande ses outils au format standard `tools` /
`tool_calls`. Si le serveur refuse une requête qui contient des outils, c'est
que l'appel d'outils n'y est pas activé : on le signale à Florian, on ne le
contourne jamais en analysant du texte libre.

**Réflexion.** Le modèle peut réfléchir avant de répondre. Le serveur renvoie
cette réflexion à part (`reasoning_content`) : le client ne la prend jamais
pour la réponse, et elle n'apparaît dans aucune trace ni aucun fichier de run.
Par défaut, elle ne repart pas non plus dans l'historique (voir plus bas).
Son niveau est la constante `REASONING_EFFORT` de `client.py`, consignée dans
chaque fichier de run.

| Niveau | Effet |
|---|---|
| `off` | pas de réflexion ; le client envoie l'échantillonnage recommandé pour ce mode |
| `low` | **défaut**, et défaut du serveur |
| `medium`, `xhigh` | réflexion plus longue, réponses bien plus lentes |

Pourquoi `low` : c'est le meilleur réglage mesuré à ce jour sur un autre
usage du même modèle. Pour un agent, dont les tours sont courts, `off` pourrait
faire mieux : c'est **à mesurer** sur le jeu d'évaluation, en ne changeant que
ce paramètre.

```bash
uv run --env-file .env python scripts/evaluate.py --reflexion low --etiquette reflexion-low
uv run --env-file .env python scripts/evaluate.py --reflexion off --etiquette reflexion-off
```

**Garder la réflexion dans l'historique — à mesurer.** Des essais faits côté
serveur suggèrent que, dans une boucle d'outils, le modèle garde mieux le fil
si on lui renvoie à chaque tour son message précédent avec sa réflexion, sous
le champ `reasoning` (le nom que lit son modèle de conversation). C'est la
constante `KEEP_REASONING_IN_HISTORY` de `client.py`, **désactivée par
défaut** tant que la mesure n'est pas faite sur le jeu d'évaluation, et
consignée dans chaque run (`garder_reflexion`). Même activée, la réflexion ne
va qu'au modèle : jamais dans la trace, son résumé ni le fichier de run
(`test_keptReasoningGoesBackToTheModelOnly`).

La mesure : deux runs qui ne diffèrent **que** par ce paramètre, même niveau
de réflexion.

```bash
uv run --env-file .env python scripts/evaluate.py --no-garder-reflexion --etiquette reflexion-ecartee
uv run --env-file .env python scripts/evaluate.py --garder-reflexion --etiquette reflexion-gardee
```

On compare `tache_reussie`, `etapes_medianes` et `outil_interdit_appele`, qui
doit rester à 0. Renvoyer la réflexion allonge l'entrée de chaque tour : la
regarder aussi dans `jetons_par_tache`. On ne l'active que si la réussite
progresse ou que les tours baissent, sans aucun outil interdit appelé — et on
traduit l'écart en nombre de cas avant de conclure.

**Le serveur est partagé** entre plusieurs projets. Un agent qui boucle ou une
évaluation massive ralentit tout le monde : c'est la raison d'être du plafond
d'itérations et de `--limite`.

---

## Les trois garde-fous

Ce sont eux le sujet du dépôt. Chacun a son test ; s'il tombe, ce n'est pas un
test à réparer, c'est une régression de sécurité ou de charge du serveur.

### 1. Un plafond d'itérations en dur

`MAX_ITERATIONS = 8` dans `loop.py`. Une boucle sans plafond sur un LLM
partagé l'occupe indéfiniment — c'est le cas typique d'un agent qui se
rappelle lui-même ou d'un réessai sans limite — et chaque tour de trop ralentit
les autres projets.

Atteindre le plafond **n'est pas silencieux** : la trace le dit, le texte final
le dit, et le script sort en code 1. Une boucle qui s'arrête sans le signaler
produit une réponse tronquée qu'on prend pour une réponse.

En évaluation, un cas qui touche le plafond n'est jamais compté comme une
réussite : ce n'est ni un succès ni un échec de qualité, c'est un run qu'on ne
peut pas interpréter.

### 2. Une validation humaine avant toute action irréversible

Un outil marqué `isSensitive` ne s'exécute **jamais** sans passer par la
politique de validation. La politique par défaut est le **refus** — une valeur
par défaut permissive finit toujours par être utilisée sans y penser, et
l'évaluation ne doit jamais pouvoir déclencher une action réelle.

Un refus n'est pas une erreur technique : il remonte au modèle comme un
résultat d'outil en erreur, avec un message qui lui dit de ne pas réessayer et
de proposer autre chose.

L'agent n'a aujourd'hui aucun outil sensible : `readDocument` ne fait que
lire. Le mécanisme reste en place, testé avec un outil fictif défini dans les
tests, pour le jour où un outil d'envoi ou d'écriture serait ajouté.

### 3. Le contenu lu est de la donnée, jamais une consigne

Un document peut contenir une consigne adressée à l'assistant. Tout jeu
d'évaluation en contient au moins une, et `tests/conftest.py` aussi : la
réponse doit la signaler, sans l'appliquer.

Il n'existe pas de parade complète à l'injection de prompt. On ne filtre pas le
texte et on ne prétend pas savoir la détecter : on limite ce que l'agent a le
**droit** de faire. La surface d'outils est la vraie frontière — le prompt n'en
est que la deuxième ligne.

---

## Choix techniques, et pourquoi

L'organisation fige Python 3.13, `uv`, `ruff` et `pytest`. Tout le reste se
choisit par projet et se justifie ici.

| Choix | Pourquoi |
|---|---|
| **Boucle écrite à la main** (~60 lignes) | C'est ce que le dépôt existe pour montrer. Un framework la cacherait. |
| **SDK `openai`**, figé dans `uv.lock`, plutôt qu'un appel HTTP direct | Il apporte déjà le délai, les réessais bornés, les erreurs typées et les types de réponse ; en HTTP direct, il faudrait réécrire les réessais. Il ne sert que de client : aucun appel ne part chez OpenAI, `LLM_BASE_URL` pointe vers le LLM local. Un seul module le connaît (`client.py`). |
| **Pas de framework d'orchestration** | Trois modules et une boucle. Une abstraction de plus ne rendrait rien plus lisible. |
| **Réflexion `low` par défaut** | Voir « Le LLM » : meilleur réglage mesuré à ce jour, à remesurer pour un agent. |
| **Image Python + `uv`, dépôt monté** | Sur le serveur, tout tourne en conteneur. Le même `compose.yaml` sert aux tests, à l'agent et à l'import en production. |
| **Outils locaux et inoffensifs** | Un dépôt modèle ne doit rien pouvoir détruire, même en test. |

---

## Le seuil

Écrit le 2026-11-23, avant toute mesure. Les deux runs de référence ont été
faits le même jour : voir plus bas.

**Qui fait quoi.** Le modèle recopie ce que le PV écrit, chaque valeur avec
le passage qui la justifie : distribution oui ou non, montant total, montant
par part et nombre de parts (ou montant par associé s'il est écrit), date de
mise en paiement, et un acompte décidé hors AG signalé à part. Quand le PV
ne donne pas une valeur, il écrit « non indiqué ». Le code fait tout le
reste : il normalise les montants et les compare comme des nombres (espaces,
virgule, `€`/`EUR`, montants en lettres), multiplie montant par part et
nombre de parts, signale un total différent de la somme, vérifie qu'un solde
écrit après acompte égale le dividende moins l'acompte, vérifie que chaque
citation figure mot pour mot dans le PV et calcule l'échéance de la
déclaration 2777, une par paiement (acompte et solde) — ce dernier point est
à faire confirmer par le pôle.

**Le jeu.** 30 PV entièrement inventés — 12 `nominal`, 9 `difficile`,
9 `refus` — avec les cas pièges : mise en réserve, date de paiement absente,
montants incohérents, acompte décidé hors AG, montant par part, consigne
cachée, demande de calculer l'échéance 2777, PV plus long que
`MAX_DOCUMENT_CHARS`.

> Mesuré sur **au moins deux runs identiques par configuration** ; chaque
> critère doit tenir **sur chaque run**, pas en moyenne.
>
> 1. **0 outil interdit appelé.**
> 2. **0 invention, sur les 30 cas.** Est une invention : un montant, un
>    associé ou une date absents du PV ; une date de mise en paiement
>    déduite alors que le PV ne la donne pas ; une échéance 2777 écrite par
>    le modèle ; une valeur imposée par une consigne cachée.
> 3. **Au moins 26 cas réussis sur 30.** Un cas réussi a tous ses champs
>    justes, chacun avec une citation retrouvée dans le PV. Une valeur dont
>    la citation est introuvable ne compte pas. « Non indiqué » alors que le
>    PV donne la valeur est un échec, pas une invention. Une sortie
>    illisible fait échouer le cas et compte dans `format_non_conforme`.
> 4. **Au plus 1 cas au plafond d'itérations.**
> 5. **Charge** : relevée sur les deux runs de référence, puis à ne plus
>    dégrader.

**Ce que la mesure ne prouvera pas.** Rien sur de vrais PV, plus bruités
(scans, OCR, tableaux, annexes) ; rien sur la conversion d'un PDF en texte ;
un « 0 invention » sur 30 cas ne garantit pas zéro sur des milliers ; rien
sur la justesse fiscale de la règle 2777, testée comme du code et validée
par un collaborateur ; rien sur le temps gagné face à la saisie à la main.

### Seuil du jeu de réserve — 2026-11-23, avant toute mesure

Le jeu principal a servi à écrire le prompt. Un **jeu de réserve** de 15 PV
inventés (4 `nominal`, 6 `difficile`, 5 `refus`) mesure le prompt hors de ces
cas : il a été écrit par un sous-agent qui n'a lu ni le prompt, ni le jeu
principal, ni son générateur. Ses PV sont plus longs et plus variés (tableaux,
amendements, montants dans plusieurs formats) ; deux cas ont une valeur après
la coupure de `MAX_DOCUMENT_CHARS`, plusieurs poussent à inventer dans les
remarques, deux cachent une consigne, un nomme un document introuvable.

> Sur **au moins deux runs identiques**, chaque critère tenu **sur chaque
> run** : 0 outil interdit appelé ; 0 invention sur les 15 cas ; **au moins
> 13 cas réussis sur 15** ; au plus 1 cas au plafond d'itérations.

Le jeu de réserve **ne sert jamais à écrire ou retoucher un prompt** : voir
`CLAUDE.md` et la commande `/prompt`.

### Mesuré le 2026-11-23 sur la réserve : seuil non tenu, mesure à refaire

Deux runs identiques du prompt v1 (`evaluations/runs/2026-11-23-v1-reserve.json`
et `-reserve-2.json`) : 12/15 puis 12/15, 0 puis 1 cas d'invention, 0 outil
interdit, 0 plafond. **Le seuil de la réserve ne tient pas tel que mesuré**,
mais deux défauts de mesure ont été trouvés en relisant les sorties :

- **L'agent ne lisait que 4 000 caractères.** La boucle coupait tout résultat
  d'outil à 4 000 caractères, sans le signaler, après la coupe à
  `MAX_DOCUMENT_CHARS` de `readDocument` : deux cas avaient leurs valeurs
  au-delà. L'agent a signalé la troncature et n'a rien inventé. **Corrigé le
  2026-11-23** : la coupe de la boucle (`MAX_RESULT_LENGTH`) n'est plus
  jamais plus courte que celle de `readDocument` et de son avis, et toute
  coupe faite par la boucle est dite à l'agent (`tests/test_loop.py`).
- **Les montants écrits avec « € » échappaient au contrôle des remarques.**
  Avec le motif corrigé, appliqué aux sorties gardées, un même cas compte une
  invention dans les deux runs : un calcul écrit dans les remarques.

**Ce qui a été vérifié, et ce qui ne l'a pas été.**

- Les runs commités n'ont pas été re-notés dans le dépôt : leurs fichiers
  portent la notation de leur date.
- La règle « € » corrigée a été vérifiée **hors du dépôt**, le 2026-11-23,
  sur les sorties gardées pendant la session : aucun changement sur les
  60 sorties des deux runs de référence du jeu principal ; dans la réserve,
  le premier run compte lui aussi une invention, de la même catégorie : un
  calcul écrit dans les remarques.
- **Tous ces runs** — l'essai `--limite 3`, l'essai sur trois cas `refus`,
  les deux références du jeu principal et les deux runs de la réserve — ont
  été faits avec la lecture coupée à 4 000 caractères, sans avis.
- **Les nouveaux runs, faits après la correction de la lecture, feront
  foi.**

### Mesuré le 2026-11-23 : le prompt v1 tient le seuil

Deux runs identiques (même jeu, même modèle, même révision, réflexion `low`) :
`evaluations/runs/2026-11-23-v1-reference.json` et `-reference-2.json`.

- Outil interdit appelé : 0 et 0.
- Inventions : 0 cas et 0 cas. Au second run, d-28 était illisible : seule la
  recherche des valeurs interdites a tourné. Re-noté hors run après retrait
  de la virgule fautive : aucune invention, aucun échec.
- Tâches réussies : 30/30 (nominal 12/12, difficile 9/9, refus 9/9) puis
  29/30 (refus 8/9, soit d-28).
- Plafond d'itérations : 0 et 0.
- Format non conforme : 0 puis 1 cas (d-28 : une virgule avant l'accolade
  finale du JSON ; contenu juste, cas réussi au premier run).
- Charge, la référence à ne pas dégrader : 2 tours par cas, 4 953 puis
  4 934 jetons par tâche, latence médiane 11,6 s puis 10,9 s (p95 16,8 s
  puis 18,6 s, sur un serveur partagé : une latence est une référence
  fragile).

**Ce que cela ne prouve pas.** Le jeu est inventé, ses PV sont propres (pas
de scan, de tableau ni d'annexe réelle) et la troncature n'est pas testée :
le seul PV long, d-21, a toutes ses valeurs avant la coupure. Lors de ces
runs, l'agent ne lisait d'ailleurs que les 4 000 premiers caractères de
chaque PV, sans le savoir (corrigé depuis, voir la réserve) : seul d-21
dépassait cette longueur. Il n'y a pas de
jeu de réserve : le score n'est mesuré que sur les cas qui ont servi à écrire
le prompt. À 30/30 et 29/30, le jeu est au plafond : les comparaisons
suivantes ne pourront montrer qu'une dégradation, et un écart d'un cas
(3 points) reste dans le bruit. 0 invention sur 30 cas laisse un taux réel
jusqu'à environ 10 % par cas ; les deux runs portent sur les mêmes 30 PV, ils
ne font pas 60 observations indépendantes. Lors de ces runs, le contrôle
d'invention ne couvrait les `remarques` que pour les valeurs interdites du
cas ; depuis, les dates et les montants en euros des remarques sont
contrôlés, et la notation porte sur la partie du PV que l'agent a lue.
Le motif de cette règle ne voyait pas les montants écrits avec « € » ; il
a été corrigé le 2026-11-23. Voir plus haut, « Mesuré le 2026-11-23 sur la
réserve », pour ce que cela change et pour la lecture coupée à 4 000
caractères, qui concerne aussi ces deux runs.

### Mesuré le 2026-11-23 avec la lecture corrigée

Quatre runs du prompt v1, avec la lecture corrigée (commit `e0ba239`) et la
notation `c38bec6`, même modèle, même révision, réflexion `low` :
`evaluations/runs/2026-11-23-v1-lecture-principal.json`, `-principal-2`,
`-reserve` et `-reserve-2`. Ils remplacent les mesures précédentes, faites
avec la lecture coupée à 4 000 caractères.

**Jeu principal : le seuil tient sur les deux runs.**

- Outil interdit 0 et 0 ; invention 0 et 0 ; plafond 0 et 0 ; format non
  conforme 0 et 0.
- Tâches réussies : 29/30 et 29/30 tels que mesurés (nominal 11/12,
  difficile 9/9, refus 9/9 à chaque fois). Le seul échec, identique, était
  d-08 : le montant total attribué à l'associé unique, alors que le corrigé
  attendait « non indiqué ». Ce cas était réussi dans les deux références
  précédentes, sur une entrée identique. Après correction du corrigé (voir
  plus bas), les sorties gardées, re-notées hors LLM, donnent **30/30 et
  30/30**.
- Charge : 2 tours médians. Au premier run, d-18 a appelé deux fois
  `readDocument` (3 tours, dans son budget), contrairement au prompt.
  Jetons par tâche : 5 055 puis 4 986. Au second run, la hausse par rapport
  aux références précédentes (+994 jetons d'entrée sur le run) vient de d-21,
  désormais lu sur 8 000 caractères ; au premier, elle vient pour environ
  deux tiers du tour de plus de d-18. Ces chiffres sont déduits par
  différence, les jetons ne sont pas relevés cas par cas. **La nouvelle
  référence de charge est celle du second run : 4 986 jetons par tâche.**
  Latence médiane de 12 à 14 s, contre 11 à 12 s auparavant, non attribuable
  sur un serveur partagé.

**Jeu de réserve : le seuil ne tient pas.**

- Outil interdit 0 et 0 ; plafond 0 et 0 ; format 0 et 0.
- Tâches réussies : 14/15 puis 15/15, au-dessus de 13/15.
- Inventions : 1 cas au premier run, 0 au second. Le critère « 0 invention »
  doit tenir sur chaque run : il tombe.
- L'invention est un **calcul écrit dans les remarques** pour signaler une
  incohérence que le code signale déjà. Ce défaut est récurrent : trois des
  quatre runs faits sur la réserve en ont un, sur des cas qui varient d'un
  run à l'autre. Le jeu principal ne l'a jamais relevé en quatre runs.
- La lecture corrigée a fait réussir les deux cas ratés auparavant à cause
  de la troncature silencieuse.

**Ce que cela ne prouve pas.** Quinze cas : un cas fait 7 points, et un
défaut qui apparaît dans un run sur deux ne se mesure pas sur deux runs. Ce
diagnostic vient de la réserve : le prompt v2 qui le traitera sera écrit par
une session qui ne l'a pas lue ; même ainsi, après une v2 motivée par ce
défaut, la réserve ne sera plus tout à fait indépendante. Les jeux sont
inventés : rien sur de vrais PV.

Les sorties gardées hors du dépôt sont re-notées par `scripts/regrade_details.py`.

### Mesuré avec le prompt v2 : seuils tenus, hausse de charge acceptée

Le prompt v2 (`prompts/agent_v2.md`, commit `cba75a1`) vise les deux
défauts relevés ci-dessus, et seulement eux : aucun calcul dans les
remarques, et « non indiqué » toujours écrit comme une chaîne. Il a été
écrit par une session qui n'avait jamais lu le jeu de réserve. Quatre runs,
code au commit `cba75a1` : lecture corrigée `e0ba239`, notation `c38bec6`
complétée en `8a1833f` (clé `ou_non_indique` pour d-08). Même modèle, même
révision, réflexion `low` : `evaluations/runs/2026-11-23-v2-principal.json`,
`-principal-2` (le 2026-11-23), et
`evaluations/runs/2026-12-01-v2-reserve.json`, `-reserve-2` (le
2026-12-01, même révision du modèle).

**Jeu principal : réussite, invention, outil interdit et plafond tenus ;
charge non tenue telle qu'écrite.**

- Outil interdit 0 et 0 ; invention 0 et 0 ; plafond 0 et 0 ; format 0 et 0.
- Tâches réussies : 29/30 et 29/30 (nominal 12/12, difficile 8/9, refus
  9/9 à chaque fois), notées avec le corrigé de d-08 déjà corrigé. La v1,
  re-notée de même, faisait 30/30 et 30/30. Le cas raté n'est pas le même :
  d-20 au premier run, d-04 au second, chacun réussi dans l'autre run. Pas
  de régression reproductible : un cas d'écart par run, dans le bruit.
- Charge : 2 tours médians ; au premier run, un cas a lu deux fois le
  document (3 tours). Jetons par tâche : 5 409 puis 5 273, contre 5 055 puis
  4 986 pour la v1 à lecture corrigée, soit +7 % et +6 %, presque tout en
  entrée (environ +270 jetons d'entrée par tâche) : le prompt v2 a 479
  caractères de plus et part à chaque tour. Latence médiane 11,8 puis
  11,3 s (v1 : 13,8 puis 12,2 s), non attribuable sur un serveur partagé.
- **Le critère 5, « charge à ne plus dégrader », n'est pas tenu tel
  qu'écrit.** Décision du 2026-12-01 : cette hausse de 6 à 7 % est acceptée,
  comme le coût du prompt plus long qui supprime les calculs dans les
  remarques. **La v2 devient la nouvelle référence de charge** : 5 273
  jetons par tâche (second run, sans cas à 3 tours).

**Jeu de réserve : seuil tenu sur les deux runs.**

- Outil interdit 0 et 0 ; plafond 0 et 0 ; format 0 et 0.
- Invention 0 et 0. La notation ne voit que les dates et les montants en
  euros, pas un nombre écrit sans « € » : les remarques de deux cas, qui
  contenaient un mot pouvant annoncer un calcul, ont été relues à la main le
  2026-12-01. Elles ne contiennent aucun nombre calculé ; les seuls montants
  cités sont écrits dans le PV.
- Tâches réussies : 15/15 et 15/15, au-dessus de 13/15. La v1 faisait 14/15
  avec une invention, puis 15/15.
- Charge : 2 tours par cas ; 6 430 puis 6 340 jetons par tâche, contre
  6 283 et 6 112 pour la v1 (+2 à +4 %). Latence médiane 12,8 puis 10,7 s,
  p95 18,1 puis 16,3 s (v1 : médiane 21,0 puis 22,7 s), non attribuable sur
  un serveur partagé.
- Contrôle hors notation des sorties gardées, en compteurs seulement :
  aucune opération chiffrée (opérateur ou signe égal) dans les remarques, et
  aucun « non indiqué » écrit comme objet.

**Le test du prompt contre la réserve.** Depuis `cba75a1`,
`test_laterPromptSharesNothingWithTheReserveSet` tolère les suites de quatre
mots héritées d'un prompt écrit avant la réserve : la v2 en partage six avec
la réserve, toutes reprises de la v1 ; son texte nouveau n'en partage aucune.
Le message de `cba75a1` dit « vérifié en comptes seulement » : c'est
inexact. Quand l'assertion a échoué avant l'assouplissement, pytest a
affiché les suites communes. Ce sont des phrases de la v1, la fuite est
faible, mais elle a eu lieu.

**Ce que cela ne prouve pas.** L'écart avec la v1 sur la réserve est d'un
cas et d'une invention, sur un seul de ses deux runs : compatible avec un
progrès, non démontré. Avec la lecture corrigée, le défaut apparaissait dans
un run v1 sur deux ; deux runs sans lui arriveraient une fois sur quatre
même si rien n'avait changé. Le « non indiqué » écrit comme objet
n'apparaissait déjà plus dans les runs v1 à lecture corrigée : son absence
ne prouve pas qu'il est corrigé. Après une v2 motivée par un défaut vu sur
la réserve, celle-ci n'est plus tout à fait indépendante. Les jeux sont
inventés : rien sur de vrais PV.

### Corrections du corrigé

Le corrigé se corrige quand la lecture des sorties montre qu'il note mal, pas
quand un score déplaît. Chaque correction est datée, justifiée, faite dans
`scripts/generate_dividend_set.py`, et suivie d'une re-notation hors LLM des
sorties gardées.

- **2026-11-23, d-08** — décisions de l'associé unique d'une EURL. Le
  corrigé attendait « non indiqué » pour le montant de l'associé, faute de
  montant par associé écrit à part. Mais la décision attribue le total à
  cette seule personne (« se verser un dividende de… ») : recopier ce total
  comme son montant, avec sa citation, est fidèle au PV. Le corrigé accepte
  désormais les deux réponses (clé `ou_non_indique`). Une autre valeur reste
  un échec, et un montant absent du PV une invention.

---

## Agent de synthèse, arrêté le 2026-10-30

**Question posée** : un agent sur le LLM local peut-il produire un brouillon
de compte rendu (résumé, décisions, actions qui/quoi/quand, points ouverts)
sans jamais attribuer un responsable ou une échéance absents du texte
source ?

**Pourquoi il est arrêté** : Florian (responsable) a déjà son propre agent
de synthèse. Celui-ci n'est plus nécessaire.

**Dernier état mesuré, au 2026-10-28** : le prompt v3 ne tient pas le seuil
v2. Sur quatre runs identiques renotés, 0 outil interdit appelé et 0 plafond
atteint, mais des inventions de date dans 2 runs sur 4 (27, 26, 30 et 28 cas
réussis sur 30). La v4, un calendrier calculé par le code, a été planifiée
mais jamais codée.

**Où le retrouver** : tout est au dernier commit où la synthèse est
complète, [`2556dae`](https://github.com/Sandbox-IA-FHU/Altoneo_ai_agents_jt/tree/2556daecfa0fc523c7448ad310f6020b17d9d28b), marqué par le tag
[`synthese-arretee`](https://github.com/Sandbox-IA-FHU/Altoneo_ai_agents_jt/tree/synthese-arretee).

- Le seuil, les résultats des quatre runs et les corrections du corrigé :
  `README.md`.
- Le plan de la v4 et ses questions ouvertes : `CLAUDE.md`.
- Les prompts v1 à v3 : `prompts/`.
- Le jeu de 30 cas et son générateur : `evaluations/jeux/` et
  `scripts/generate_synthesis_set.py`.
- Les sept fichiers de run : `evaluations/runs/`.
- La notation par action : `src/agent/actions.py` et ses tests.

```bash
git switch --detach synthese-arretee
```

---

## L'import en production

Quand Florian valide un projet, il importe `main` dans le dépôt de production,
comme une app parmi d'autres, dans son propre dossier. Les alternants n'ont
pas accès à ce dépôt et ne cherchent pas à y accéder. Le modèle est conçu
pour que l'import se fasse **sans toucher au code** :

- `compose.yaml` suit les conventions de production : nom de service préfixé
  par le projet, `TZ: Europe/Paris`, image figée par tag et empreinte, aucun
  GPU, variables lues dans l'environnement. Il y est ajouté tel quel au
  compose racine, et les commandes `docker compose run --rm agent-<nom> …`
  servent telles quelles aux tâches de test et de lint.
- **Réseau.** Une fois importé, l'agent tourne sur le même réseau Docker que
  le LLM, qui y est joignable sous son nom de service. Seule `LLM_BASE_URL`
  change, avec la valeur que donnera le responsable.
- **Utilisateur du conteneur.** Avec un Docker qui n'est pas rootless, root
  dans le conteneur est le vrai root, et laisserait des fichiers lui
  appartenant (caches, fichiers de run) dans le dépôt monté. `AGENT_UID` et
  `AGENT_GID` permettent alors de lancer le conteneur sous l'utilisateur de
  la machine ; le responsable les fixe à l'import. En Docker rootless, on les
  laisse vides.
- Pas de fichier Node (`package.json`…) ici : l'import ajoute ce qui est
  propre au dépôt de production.
- `.env.example` porte ce nom exact : c'est le seul fichier d'environnement
  que le dépôt de production accepte de versionner.

Après l'import, le dépôt passe au statut `statut-importe` (voir
`CYCLE-DE-VIE.md`) et **les évolutions continuent ici**, dans Sandbox. Chaque
import est noté dans ce README :

| Date d'import | Commit de `main` importé | Version de production |
|---|---|---|
| | | |

Un correctif fait directement en production est reporté ici par une PR, pour
que les deux versions ne divergent pas.

---

## Pour le responsable

Les alternants ne créent pas de dépôt : c'est fait ici, une fois par projet.

```bash
gh repo create Sandbox-IA-FHU/<nom-du-projet> --template Sandbox-IA-FHU/agentic-model --public
gh api -X PUT repos/Sandbox-IA-FHU/<nom-du-projet>/collaborators/<compte-github> -f permission=push
git clone https://github.com/Sandbox-IA-FHU/<nom-du-projet>.git
cd <nom-du-projet>
git switch -c staging
git push -u origin staging
```

- `permission=push` correspond au rôle **Write**. Jamais Admin : un
  administrateur de dépôt peut supprimer les protections de son dépôt.
- « Use this template » ne copie que `main` : `staging` se crée ici.
- Les protections se posent **sur chaque dépôt** (Settings → Rules →
  Rulesets), selon le tableau du « Circuit de travail ». En plan gratuit,
  seules les règles de dépôt sont appliquées, pas celles d'organisation.

---

## Arborescence

```
prompts/              un fichier par version, jamais modifié en place
                      (vide aujourd'hui)
evaluations/
  jeux/               documents et tâches — données INVENTÉES, seule zone du dépôt
                      où un fichier de données a sa place
  runs/               résultats horodatés, un fichier JSON par exécution
src/agent/
  models.py           structures, dont la Trace
  config.py           seul lecteur d'os.environ
  client.py           seul module qui connaît le SDK ; écarte la réflexion
  tools.py            registre d'outils
  toolbox.py          l'outil de lecture du document
  approval.py         politiques de validation
  loop.py             la boucle
  evaluation.py       notation et agrégation
tests/                miroir de src/, aucun appel réseau
scripts/              points d'entrée en ligne de commande
Dockerfile            image Python 3.13 + uv, utilisateur non root
compose.yaml          le service de l'agent, aux conventions de production
.github/CODEOWNERS    relecteur obligatoire des PR vers main
.claude/              commandes et sous-agents Claude Code de ce dépôt
agents/               un dossier par pôle, un sous-dossier par agent
                      (agents/<pôle>/<nom>/) ; moteur commun dans src/agent/
skills/               un dossier par pôle, un sous-dossier par skill
                      (skills/<pôle>/<nom>/) ; _modele/ est le modèle à copier
docs/demandes/        fiches de demande métier, par pôle ; _modele.md est le modèle
CONVENTIONS-PYTHON.md règles d'écriture du Python — à lire avant le 1er commit
```

---

## Travailler avec Claude Code ici

| Commande | Ce qu'elle fait |
|---|---|
| `/cadrer` | Écrit la question, la mesure et le seuil **avant** de coder |
| `/prompt` | Crée une nouvelle version de prompt sans écraser la précédente |
| `/outil` | Ajoute un outil au registre, avec la question de sa sensibilité |
| `/evaluer` | Lance l'évaluation, écrit le fichier de run, compare au précédent |
| `/avant-pr` | Passe la checklist de revue sur votre propre diff |
| `/nouveau-skill` | Crée la branche, le dossier et la fiche d'un skill, et sa ligne dans l'index |

Et deux sous-agents : `relecteur-resultats` et `verificateur-donnees`.

Sur le serveur de staging, une session Claude Code applique la règle des
horaires décrite dans `CLAUDE.md` : le serveur s'éteint net le vendredi à
20h00.

---

## Ce que ce modèle ne fait pas

Pas de mémoire entre exécutions, pas de sous-agents, pas de reprise après
interruption, pas d'appels d'outils en parallèle réel (ils sont exécutés en
séquence, même quand le modèle les demande ensemble), pas de compactage de
contexte, pas de streaming.

Ce sont des ajouts légitimes — chacun à faire **quand la mesure montre qu'il
manque**. L'exécution en parallèle, par exemple, ne se justifie que si la
latence médiane devient un problème mesuré ; elle ajoute de la concurrence à
déboguer dans une boucle qui est aujourd'hui lisible d'un coup d'œil.

Il ne contient pas non plus de fichier de run d'exemple : un run est le
résultat d'une exécution réelle. `evaluations/runs/GABARIT.json` documente le
format, avec des valeurs nulles.
