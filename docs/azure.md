# Azure deployment runbook

The deployment scripts provision a dedicated Ubuntu 24.04 VM, install Docker and Python, upload the benchmark by SSH and run one BugsInPy control. The VM runs the same Docker-based evaluator as a laptop. The optional local model runs on the VM. Reports stay behind SSH. This is a batch workload with no public web service.

## Inspect first

Use Bash or WSL2, an Azure subscription with permission to create a resource group, Azure CLI, Python 3, OpenSSH and tar. Check the [Azure calculator](https://azure.microsoft.com/pricing/calculator/) and regional quota first. The default is a CPU VM with a 64 GiB OS disk and a public IP. Choose a size with enough memory for the controller, Docker and your model. The default region and VM SKU are configurable.

```bash
az login
az account list -o table
read -rp 'Subscription ID: ' AZURE_SUBSCRIPTION
read -rp 'Your public IPv4 address with /32: ' ADMIN_CIDR
export AZURE_SUBSCRIPTION ADMIN_CIDR
export AZURE_GROUP=debugbench-lab
export AZURE_LOCATION=germanywestcentral
export AZURE_SIZE=Standard_D4s_v5
bash azure/deploy.sh --plan
```

The plan prints local defaults. It does not validate quota, provision resources or calculate prices. The following step creates billable resources. The group must be new. SSH access is limited to the specified public IPv4 address. The script creates a local private key under the ignored azure/.state directory, queries the VM host key through Azure and connects with strict verification.

```bash
bash azure/deploy.sh --apply
bash azure/connect.sh
```

A VM that has already been created may still incur charges if a later setup step fails. Inspect it using `az vm show -d -g "$AZURE_GROUP" -n debugbench --subscription "$AZURE_SUBSCRIPTION" -o table`. Once SSH is configured, retry the upload with `bash azure/sync.sh`. The script transfers public evidence and rebuilds the pilot report. It excludes local keys, private runs and cached upstream code. Local source files overwrite matching remote source files. Keep the state directory private.

## On the VM

```bash
cd ~/DebugBench-Agent
source .venv/bin/activate
docker run -d --name debugbench-ollama --restart unless-stopped \
  -v debugbench-models:/root/.ollama -p 127.0.0.1:11434:11434 ollama/ollama
docker exec debugbench-ollama ollama pull qwen2.5-coder:1.5b
tmux new -s debugbench
```

Inside tmux, run `python -m debugbench run --cases sample --steps 3 --out runs/sample`. For remote models follow the [API instructions](setup.md) inside that session. Never put API keys in cloud-init, a Git commit or an image. Detach with Ctrl+B then D. Reconnect with `tmux attach -t debugbench`. The VM is scheduled to shut down daily at 21:00 UTC. That can interrupt experiments. Resume from the saved directory after starting it again.

## Back on your own machine

```bash
mkdir -p runs/azure
bash azure/connect.sh 'cat ~/DebugBench-Agent/runs/sample/report.html' > runs/azure/report.html
bash azure/connect.sh 'cd ~/DebugBench-Agent && tar -czf - runs/sample' > runs/azure/sample.tar.gz
az vm deallocate -g "$AZURE_GROUP" -n debugbench --subscription "$AZURE_SUBSCRIPTION"
```

Disks and other retained resources can still cost money. To resume, run `az vm start -g "$AZURE_GROUP" -n debugbench --subscription "$AZURE_SUBSCRIPTION"`. Once you have verified your downloads, review the entire resource group before removing it. Deletion also destroys the VM disk and anything saved there.

```bash
az resource list -g "$AZURE_GROUP" --subscription "$AZURE_SUBSCRIPTION" -o table
az group delete -n "$AZURE_GROUP" --subscription "$AZURE_SUBSCRIPTION"
```

The scripts passed Bash syntax checks and the offline plan. No Azure resource deployment has been verified. See the [Linux VM quickstart](https://learn.microsoft.com/azure/virtual-machines/linux/quick-create-cli), [NSG rule reference](https://learn.microsoft.com/cli/azure/network/nsg/rule), [VM CLI reference](https://learn.microsoft.com/cli/azure/vm) and [cloud-init guidance](https://learn.microsoft.com/azure/virtual-machines/linux/using-cloud-init).
