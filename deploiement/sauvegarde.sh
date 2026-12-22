#!/bin/sh
# Sauvegarde quotidienne de la base. À lancer par cron depuis le dossier du projet :
#   15 2 * * * cd /opt/ederg && ./deploiement/sauvegarde.sh >> /var/log/ederg-sauvegarde.log 2>&1
# Garde les 14 dernières sauvegardes dans /var/backups/ederg.
set -eu

DOSSIER="${DOSSIER_SAUVEGARDES:-/var/backups/ederg}"
JOURS="${JOURS_CONSERVES:-14}"
FICHIER="$DOSSIER/ederg_$(date +%Y-%m-%d_%H%M).sql.gz"

mkdir -p "$DOSSIER"
. ./.env
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner | gzip > "$FICHIER.tmp"
# Une sauvegarde vide ou tronquée ne doit jamais remplacer une bonne.
gzip -t "$FICHIER.tmp"
mv "$FICHIER.tmp" "$FICHIER"
find "$DOSSIER" -name 'ederg_*.sql.gz' -mtime +"$JOURS" -delete
echo "$(date '+%F %T') sauvegarde écrite : $FICHIER ($(du -h "$FICHIER" | cut -f1))"
