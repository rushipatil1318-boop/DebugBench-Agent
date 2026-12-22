# DebugBench on Azure

## Public results

The [interactive report](https://debugbench-rushikesh.azurewebsites.net/) runs on an F1 Linux App Service plan in Sweden Central. The app serves nine static files from [site](../site). Visitors can compare models, filter attempts and download the CSVs. The app has no model credentials or test runner. The [Docker jobs](../evidence/docker/sources.json) ran in GitHub Actions. Azure OpenAI generated the hosted proposals. The public page only reads saved results. The site may take a little time to wake up after inactivity.

To preview it locally, run `python -m http.server 8080 --bind 127.0.0.1 --directory site` and open [localhost](http://127.0.0.1:8080/).

### Publish a reviewed revision

The deployment uses a dedicated resource group, an F1 Linux plan and HTTPS. Check regional availability and quota before creating resources. The commands below target a new application. Skip the creation steps for an existing report app.

```bash
az login
az account list -o table
read -rp 'Subscription ID: ' AZURE_SUBSCRIPTION
read -rp 'New resource group: ' AZURE_GROUP
read -rp 'Globally unique web app name: ' AZURE_APP
export AZURE_SUBSCRIPTION AZURE_GROUP AZURE_APP
az group create -n "$AZURE_GROUP" -l swedencentral --subscription "$AZURE_SUBSCRIPTION"
az appservice plan create -n debugbench-free -g "$AZURE_GROUP" -l swedencentral \
  --sku F1 --is-linux --subscription "$AZURE_SUBSCRIPTION"
az webapp create -n "$AZURE_APP" -g "$AZURE_GROUP" --plan debugbench-free \
  --runtime 'PHP:8.4' --https-only true --subscription "$AZURE_SUBSCRIPTION" -o none
```

For an existing app set the three variables above to its subscription, group and name. The [publish script](../azure/publish-report.sh) replaces the website content. Use a dedicated F1 app. It packages the listed files from the selected commit. It also checks the live responses against the Git files, with retries while the site restarts.

```bash
bash azure/publish-report.sh HEAD
```

See [App Service ZIP deployment](https://learn.microsoft.com/azure/app-service/deploy-zip) and [Linux plan limits](https://azure.microsoft.com/pricing/details/app-service/linux/).

## Optional experiment VM

Use this option if you want to leave a batch of experiments running away from your laptop. The VM runs the same Docker tests as the [local setup](setup.md). You connect over SSH, start the experiment and copy the report back. The VM does not publish private run directories.

**Deployment status** — GitHub Actions checks the offline plan. The separate VM deployment has not been verified on Azure. The `--apply` step creates billable resources.

## 1. Check your subscription and planned VM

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

The plan prints your settings locally. Check quota and prices separately.

## 2. Create the VM and connect

Only proceed if you intend to pay for the resources. Choose a new resource group. The [deployment script](../azure/deploy.sh) limits SSH to your IPv4 address and stores a private key in `azure/.state/`. Keep that directory private. It checks the VM host key through Azure before connecting.

The [upload script](../azure/sync.sh) waits for cloud-init, copies the project, builds the Docker image and runs one reproduction check. Look for `eligible` before starting a model run.

```bash
bash azure/deploy.sh --apply
bash azure/connect.sh
```

A VM that has already been created may still incur charges if a later setup step fails. Inspect it using `az vm show -d -g "$AZURE_GROUP" -n debugbench --subscription "$AZURE_SUBSCRIPTION" -o table`. Once SSH is configured, retry the upload with `bash azure/sync.sh`. The script transfers public evidence and rebuilds the pilot report. It excludes local keys, private runs and cached upstream code. Local source files overwrite matching remote source files. Keep the state directory private.

## 3. Start the model on the VM

```bash
cd ~/DebugBench-Agent
source .venv/bin/activate
docker run -d --name debugbench-ollama --restart unless-stopped \
  -v debugbench-models:/root/.ollama -p 127.0.0.1:11434:11434 ollama/ollama
docker exec debugbench-ollama ollama pull qwen2.5-coder:1.5b
tmux new -s debugbench
```

Inside tmux, run `python -m debugbench run --cases sample --steps 3 --out runs/sample`. For remote models follow the [API instructions](setup.md) inside that session. Never put API keys in cloud-init, a Git commit or an image. Detach with Ctrl+B then D. Reconnect with `tmux attach -t debugbench`. The VM is scheduled to shut down daily at 21:00 UTC. That can interrupt experiments. Resume from the saved directory after starting it again.

## 4. Download the results and stop the VM

Run these commands in the original local shell where you set the Azure variables.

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

See the [Linux VM quickstart](https://learn.microsoft.com/azure/virtual-machines/linux/quick-create-cli), [NSG rule reference](https://learn.microsoft.com/cli/azure/network/nsg/rule), [VM CLI reference](https://learn.microsoft.com/cli/azure/vm) and [cloud-init guidance](https://learn.microsoft.com/azure/virtual-machines/linux/using-cloud-init).
