# EDERG Stock

Suivi du stock de décodeurs Canal+ du distributeur EDERG : entrepôts, approvisionnement des points de vente (DA) et rapprochement avec le rapport journalier de Canal+.

| Partie | Technologie | Dossier |
|---|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy, Alembic | `backend/` |
| Backoffice et application mobile (PWA) | React, TypeScript, Vite | `frontend/` |
| Base de données | PostgreSQL 17 | service `db` |

## Démarrer

```bash
cp .env.example .env      # puis remplir JWT_SECRET, ADMIN_PASSWORD, POSTGRES_PASSWORD
docker compose up -d --build
```

- Application : http://localhost:5180
- Documentation de l'API : http://localhost:5180/api/docs

Au premier démarrage, le compte administrateur défini par `ADMIN_IDENTIFIANT` et `ADMIN_PASSWORD` est créé. Son mot de passe doit être changé à la première connexion.

## Profils

| Profil | Rôle |
|---|---|
| `ADMIN` | Crée les comptes, attribue les profils, réinitialise les mots de passe |
| `LOGISTIQUE` | Entrepôts, stocks, points de vente, import du rapport, validation des approvisionnements |
| `SUIVI_ENTREPOT` | Scan des décodeurs sur mobile uniquement |

## Développer

API seule avec rechargement à chaud, base dans Docker :

```bash
docker compose up -d db
cd backend
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
set -a && . ../.env && set +a
export DATABASE_URL="postgresql+psycopg://$POSTGRES_USER:$POSTGRES_PASSWORD@localhost:$DB_PORT/$POSTGRES_DB"
.venv/bin/alembic upgrade head && .venv/bin/python -m app.bootstrap
.venv/bin/uvicorn app.main:app --reload --port 8010
```

Frontend (relaie `/api` vers `localhost:8010`) :

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

## Tests

Les tests de l'API tournent sur une vraie base PostgreSQL, `ederg_test`, créée automatiquement dans le service `db`.

```bash
docker compose up -d db
cd backend && .venv/bin/python -m pytest
```

## Migrations

```bash
cd backend
.venv/bin/alembic revision --autogenerate -m "description"   # puis relire le fichier généré
.venv/bin/alembic upgrade head
```

Les migrations sont appliquées automatiquement au démarrage du conteneur `api`.

## Sécurité

- Mots de passe hachés avec Argon2 ; mot de passe temporaire généré par le serveur et affiché une seule fois.
- Jeton d'accès de 30 minutes gardé en mémoire du navigateur ; session de 7 jours dans un cookie `HttpOnly`, `SameSite=Strict`, renouvelé à chaque usage.
- Compte verrouillé 15 minutes après 5 mots de passe faux.
- Désactiver un compte ou réinitialiser son mot de passe coupe ses sessions immédiatement.
- Les actions sur les comptes sont tracées dans la table `journal_actions`.

**En production** : voir [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md). HTTPS y est automatique et `COOKIE_SECURE` forcé à `true`.

## Approvisionnement d'un point de vente

Le stock d'un entrepôt est tenu **en quantité** : la logistique saisit le nombre de décodeurs reçus, sans leurs numéros (`mouvements_entrepot` : entrées, retraits avec motif, sorties vers les points de vente). Un décodeur n'est identifié qu'au scan d'une commande.

1. La logistique crée la commande (point de vente, entrepôt, quantité) : état *À préparer*.
2. Le gestionnaire d'entrepôt scanne les décodeurs : c'est à ce moment que leur numéro est enregistré. Chacun est pris sur la quantité disponible de l'entrepôt et passe à `RESERVE`. Le compte atteint, il envoie la commande : état *À valider*.
3. La logistique valide (les décodeurs passent à `CHEZ_PDV`) ou rejette (ils retournent en stock).

Le scan accepte la saisie au clavier, une douchette, ou la caméra du téléphone. La caméra utilise le détecteur de codes-barres du navigateur : disponible sur Chrome Android, pas sur Safari iPhone. Elle exige que l'application soit servie en HTTPS.

## Rapport journalier

Le « Rapport d'Activité Distributeur Détaillé » de Canal+ s'importe depuis *Rapports*, tel que reçu (`.csv` ou `.xlsx`).

- Un aperçu est toujours montré avant l'écriture.
- Un recrutement = les lignes `CREAT` d'un abonné pour une carte. Son `NUMCARTE` est cherché dans les décodeurs (numéro principal ou numéro de carte).
- Un décodeur détenu par un point de vente passe à `VENDU`. Tout autre cas est un **écart**, listé dans *Écarts*, sans effet sur le stock.
- Réimporter le rapport d'une même période remplace le précédent : rien n'est compté deux fois. Un import peut aussi être annulé.
- Un fichier réenregistré par Excel (numéros de carte en `2,44101E+13`) est refusé.

## Feuille de route

1. Socle, connexion, gestion des comptes — **fait**
2. Entrepôts, points de vente (import + édition), saisie du stock — **fait**
3. Import du rapport journalier, rapprochement sur le numéro de carte (`NUMCARTE`), stock par DA, écarts — **fait**
4. Commandes d'approvisionnement, scan sur téléphone, validation — **fait**
5. Tableau de bord, alertes de stock bas, exports Excel — **fait**

## Intégration et déploiement continus

Chaque push et chaque pull request lancent les tests de l'API et le build du frontend (`.github/workflows/ci-cd.yml`). Un push sur `main` qui passe est déployé automatiquement en production. Détails dans [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).
