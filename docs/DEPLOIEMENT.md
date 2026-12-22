# Mise en production

L'application tourne sur un seul serveur, sous Docker. Caddy sert le HTTPS et renouvelle le certificat seul.

## Préparer le serveur (une fois)

```bash
# Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"      # puis se reconnecter

# Pare-feu : SSH, HTTP, HTTPS uniquement
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443 && sudo ufw --force enable
```

Recommandé : connexion SSH par clé uniquement (`PasswordAuthentication no`) et mises à jour de sécurité automatiques (`unattended-upgrades`).

## Installer l'application

```bash
sudo mkdir -p /opt/ederg && sudo chown "$USER" /opt/ederg
git clone https://github.com/doukoure2018/ederg-io.git /opt/ederg
cd /opt/ederg
cp .env.example .env && chmod 600 .env
```

Remplir `.env` :

| Variable | Valeur |
|---|---|
| `POSTGRES_PASSWORD` | mot de passe long et aléatoire |
| `JWT_SECRET` | `python3 -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `ADMIN_PASSWORD` | mot de passe initial de l'administrateur, à changer à la première connexion |
| `DOMAINE` | nom du site, sans `https://` |
| `DOMAINES_ALIAS` | facultatif : autres noms qui redirigent vers `DOMAINE`, séparés par une virgule |

Le nom `DOMAINE` doit déjà pointer vers l'adresse du serveur, sinon le certificat ne peut pas être délivré.

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
curl -s https://$DOMAINE/api/sante        # {"etat":"ok"}
```

## Déploiement automatique

Un push sur `main` lance `.github/workflows/ci-cd.yml` : tests de l'API, build du frontend, puis déploiement si tout passe. Une pull request est testée mais jamais déployée.

Le déploiement se connecte au serveur avec une clé SSH dédiée, limitée dans `~/.ssh/authorized_keys` à la seule commande `deploiement/deployer.sh`. Le script sauvegarde la base, passe au commit testé, reconstruit les conteneurs et vérifie que l'application répond.

Secrets du dépôt GitHub : `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_HOST`, `DEPLOY_USER`.

## Mettre à jour à la main

```bash
cd /opt/ederg && ./deploiement/deployer.sh
```

Les migrations de la base s'appliquent au démarrage de l'API.

## Sauvegardes

```bash
sudo crontab -e
# 15 2 * * * cd /opt/ederg && ./deploiement/sauvegarde.sh >> /var/log/ederg-sauvegarde.log 2>&1
```

Les 14 dernières sauvegardes sont gardées dans `/var/backups/ederg`. Elles restent sur le même serveur : copiez-les régulièrement ailleurs.

Restaurer :

```bash
gunzip -c /var/backups/ederg/ederg_AAAA-MM-JJ_HHMM.sql.gz | docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
```
