#!/usr/bin/env bash
# Update a dedicated F1 app from a reviewed Git commit, never from untracked files.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AZURE_GROUP:?Set AZURE_GROUP to the report resource group}"
: "${AZURE_APP:?Set AZURE_APP to the existing report app}"
: "${AZURE_SUBSCRIPTION:?Set AZURE_SUBSCRIPTION to the target subscription ID}"
azure_cli() { az "$@" --subscription "$AZURE_SUBSCRIPTION" --only-show-errors; }
app=(-g "$AZURE_GROUP" -n "$AZURE_APP")
ref=$(git rev-parse --verify "${1:-HEAD}^{commit}")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
files=(index.html ollama.csv ollama.json results.js style.css)
git archive --format=zip -o "$tmp/public.zip" "$ref:site" "${files[@]}"
unzip -l "$tmp/public.zip"
plan=$(azure_cli webapp show "${app[@]}" --query serverFarmId -o tsv)
[[ $(azure_cli appservice plan show --ids "$plan" --query sku.name -o tsv) == F1 ]]
host=$(azure_cli webapp show "${app[@]}" --query defaultHostName -o tsv)
[[ "$host" == *.azurewebsites.net ]]
echo "Deploying $ref to https://$host/"
azure_cli webapp deploy "${app[@]}" --src-path "$tmp/public.zip" --type zip -o none
for file in "${files[@]}"; do
    git show "$ref:site/$file" > "$tmp/$file"
    curl -fsS --retry 4 --retry-all-errors --max-time 120 "https://$host/$file" | cmp - "$tmp/$file"
    echo "Verified $file"
done
