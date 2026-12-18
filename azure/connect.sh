#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Use the host key recorded at deployment, even if a different VM later gets this IP.
key="azure/.state/${AZURE_GROUP:-debugbench-lab}"
exec ssh -i "$key" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$key.hosts" "benchuser@$(cat "$key.ip")" "$@"
