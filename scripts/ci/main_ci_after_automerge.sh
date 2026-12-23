#!/usr/bin/env bash
# Lance la CI de `main` quand son dernier commit n'en a aucune (fusion automatique d'une PR Dependabot).
# Un push fait avec GITHUB_TOKEN ne déclenche aucun workflow ; `workflow_dispatch` est l'exception prévue par GitHub.
# Appelé par .github/workflows/main-ci-after-automerge.yml.
#   HEAD_BRANCH, HEAD_SHA : PR dont la CI vient de finir ; on attend sa fusion. Vides : contrôle immédiat.
#   ATTEMPTS, DELAY       : nombre d'essais et secondes entre deux essais.
set -euo pipefail

repo=$GITHUB_REPOSITORY

merged() {
  gh pr list --repo "$repo" --head "$HEAD_BRANCH" --state merged --json headRefOid --jq '.[].headRefOid' | grep -Fxq "$HEAD_SHA"
}

if [ -n "${HEAD_BRANCH:-}" ]; then
  for ((i = 1; ; i++)); do
    merged && break
    if [ "$i" -ge "${ATTEMPTS:-12}" ]; then
      echo "PR de $HEAD_BRANCH non fusionnée : rien à lancer."
      exit 0
    fi
    sleep "${DELAY:-15}"
  done
fi

sha=$(gh api "repos/$repo/commits/main" --jq .sha)
runs=$(gh run list --repo "$repo" --workflow ci.yml --commit "$sha" --json databaseId,event \
  --jq '.[] | select(.event == "push" or .event == "workflow_dispatch") | .databaseId')
if [ -n "$runs" ]; then
  echo "La CI a déjà été lancée sur $sha."
  exit 0
fi
echo "Aucune CI sur $sha : lancement."
gh workflow run ci.yml --repo "$repo" --ref main
