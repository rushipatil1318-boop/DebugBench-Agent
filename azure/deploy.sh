#!/usr/bin/env bash
# Preview settings with --plan. Use --apply only when ready to pay for a new VM.
set -euo pipefail
cd "$(dirname "$0")/.."
region=${AZURE_LOCATION:-germanywestcentral}
size=${AZURE_SIZE:-Standard_D4s_v5}
group=${AZURE_GROUP:-debugbench-lab}
vm=debugbench
state=azure/.state
echo "Plan: $group / $region / $size / Ubuntu 24.04 / 64 GiB / public IP with restricted SSH"
echo "The VM, disk, IP and bandwidth may incur charges. Daily shutdown: 21:00 UTC."
if [[ ${1:-} == --plan ]]; then exit 0; fi
if [[ ${1:-} != --apply ]]; then
    echo "Use --plan to inspect, or --apply to provision." >&2
    exit 2
fi
: "${AZURE_SUBSCRIPTION:?Set the target subscription ID}"
: "${ADMIN_CIDR:?Set your public IPv4 address with a /32 suffix}"
python3 - "$ADMIN_CIDR" <<'PY'
import ipaddress, sys
network = ipaddress.IPv4Network(sys.argv[1])
if network.prefixlen != 32 or not network.network_address.is_global:
    sys.exit("ADMIN_CIDR must be one public IPv4 /32 address.")
PY
[[ "$group" =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
for cmd in az ssh ssh-keygen tar; do command -v "$cmd" >/dev/null; done
az account show --subscription "$AZURE_SUBSCRIPTION" --query '{name:name,id:id}' -o table
azure_cli() { az "$@" --subscription "$AZURE_SUBSCRIPTION" --only-show-errors; }
if [[ $(azure_cli group exists -n "$group") != false ]]; then
    echo "Choose a new AZURE_GROUP. This script only provisions an empty dedicated group." >&2
    exit 2
fi
umask 077
mkdir -p "$state"
key="$state/$group"
if [[ ! -s "$key" ]]; then ssh-keygen -q -t rsa -b 4096 -N '' -f "$key"; fi
azure_cli group create -n "$group" -l "$region" --tags project=DebugBench-Agent -o none
echo "Group created. If setup fails, inspect the group in Azure to avoid unexpected charges."
azure_cli network nsg create -g "$group" -n bench-nsg -l "$region" -o none
azure_cli network nsg rule create -g "$group" --nsg-name bench-nsg -n admin-ssh \
    --priority 100 --access Allow --direction Inbound --protocol Tcp \
    --source-address-prefixes "$ADMIN_CIDR" --destination-port-ranges 22 -o none
azure_cli vm create -g "$group" -n "$vm" -l "$region" --size "$size" \
    --image Canonical:ubuntu-24_04-lts:server:latest --admin-username benchuser \
    --authentication-type ssh --ssh-key-values "$key.pub" --nsg bench-nsg --nsg-rule NONE \
    --public-ip-sku Standard --os-disk-size-gb 64 --storage-sku StandardSSD_LRS \
    --custom-data azure/cloud-init.yaml -o none
azure_cli vm auto-shutdown -g "$group" -n "$vm" --time 2100 -o none
ip=$(azure_cli vm show -d -g "$group" -n "$vm" --query publicIps -o tsv)
echo "$ip" > "$key.ip"
echo "VM $ip. Fetching the public SSH host key through Azure."
hostkey=$(azure_cli vm run-command invoke -g "$group" -n "$vm" --command-id RunShellScript \
    --scripts 'cat /etc/ssh/ssh_host_ed25519_key.pub' --query 'value[0].message' -o tsv |
    awk '/^ssh-ed25519 / {print $1, $2; exit}')
[[ "$hostkey" == ssh-ed25519* ]] || { echo "Host key lookup failed. Check the VM in Azure." >&2; exit 1; }
echo "$ip $hostkey" > "$key.hosts"
bash azure/sync.sh
