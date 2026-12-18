#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
key="azure/.state/${AZURE_GROUP:-debugbench-lab}"
exec ssh -i "$key" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$key.hosts" "benchuser@$(cat "$key.ip")" "$@"
