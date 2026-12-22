#!/bin/bash
# Déploie le commit demandé (ou la tête de main) sur ce serveur.
# Lancé par GitHub Actions à travers une clé SSH qui ne peut exécuter que ce script,
# ou à la main :  ./deploiement/deployer.sh [commit]
set -euo pipefail

# Tout le script est dans une fonction : git peut le remplacer pendant qu'il tourne.
principal() {
  cd "$(dirname "$0")/.."
  local commit="${SSH_ORIGINAL_COMMAND:-${1:-}}"
  local compose="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

  git fetch --quiet origin main
  if [ -n "$commit" ]; then
    [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "Commit invalide." >&2; exit 2; }
    git merge-base --is-ancestor "$commit" origin/main || { echo "Ce commit n'est pas sur main." >&2; exit 2; }
  else
    commit="$(git rev-parse origin/main)"
  fi
  if git merge-base --is-ancestor "$commit" HEAD; then
    echo "Le serveur est déjà à jour ($(git rev-parse --short HEAD))."
  else
    # Les migrations s'appliquent au démarrage : on sauvegarde la base avant.
    sudo -n ./deploiement/sauvegarde.sh
    git merge --quiet --ff-only "$commit"
    echo "Code passé à $(git rev-parse --short HEAD)."
  fi

  $compose up -d --build --remove-orphans > /tmp/ederg-deploiement.log 2>&1 || { tail -40 /tmp/ederg-deploiement.log; exit 1; }

  set -a; . ./.env; set +a
  for _ in $(seq 1 30); do
    if curl -fsS -m 5 "https://$DOMAINE/api/sante" > /dev/null 2>&1; then
      echo "Application en ligne sur https://$DOMAINE ($(git rev-parse --short HEAD))."
      docker image prune -f > /dev/null
      return 0
    fi
    sleep 3
  done
  echo "L'application ne répond pas après le déploiement." >&2
  $compose ps
  $compose logs --tail 40 api
  exit 1
}

principal "$@"
