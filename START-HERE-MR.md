# DebugBench-Agent कसा वापरायचा

सुरुवातीला `evidence/DebugBench-Pilot.html` ब्राउझरमध्ये उघड. त्यात चार्टवर तीन strategies दिसतील. खाली प्रत्येक bug वर क्लिक केल्यावर कुठे चूक झाली ते वाचता येईल. रिपोर्ट पाहायला API key, Python किंवा Docker लागत नाही.

## १. Windows वर सुरुवात

Windows वर WSL2 मधील Ubuntu 24.04 वापर. Docker Desktop मध्ये Ubuntu साठी WSL integration चालू कर. ZIP extract केल्यावर प्रोजेक्टचा फोल्डर WSL मधल्या home directory मध्ये कॉपी कर. खालील commands त्या फोल्डरमध्ये चालव. Ubuntu वर venv नसेल तर आधी `sudo apt update && sudo apt install python3-venv git make` चालव.

```bash
cd ~/DebugBench-Agent
docker info
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pytest -q -m "not docker"
python -m debugbench controls --cases youtube-dl-1 --out runs/first
```

शेवटच्या command मध्ये `eligible` आलं की मूळ code वर bug दिसला आणि developer च्या दुरुस्तीनंतर test पास झाला. हा AI चा निकाल नाही.

## २. एका bug वर AI चालव

Ollama चा Linux setup [इथे दिला आहे](docs/setup.md). पहिल्यांदा फक्त एक bug निवड. WSL आणि Ollama एकाच Linux environment मध्ये ठेवल्यास लोकल कनेक्शन सोपं पडतं.

```bash
ollama pull qwen2.5-coder:1.5b
python -m debugbench run --cases youtube-dl-5 --out runs/one
explorer.exe "$(wslpath -w "$PWD/runs/one/report.html")"
```

Ollama Docker मध्ये चालवत असशील तर model डाउनलोड करण्यासाठी `docker exec debugbench-ollama ollama pull qwen2.5-coder:1.5b` वापर. या local प्रयोगाला paid API लागत नाही. CPU वर वेळ लागू शकतो.

## ३. निकाल समजून घे

- **Rejected** म्हणजे मॉडेलने नियमाबाहेरचा बदल सुचवला. उदाहरणार्थ, test मधलं expected answer बदलणं.
- **Invalid** म्हणजे JSON, source मधला नेमका मजकूर किंवा Python syntax यापैकी काहीतरी चुकलं.
- **Applicable** म्हणजे बदल फाइलला लागू झाला. तो खरा fix आहे का हे अजून तपासायचं आहे.
- **Target failed** म्हणजे मूळ bug अजून दिसतोय.
- **Regression** म्हणजे मूळ test पास झाला पण दुसऱ्या test वर परिणाम झाला.
- **Fixed** म्हणजे निवडलेले target tests पास झाले आणि आधीचे पास होणारे tests टिकले.

`youtube-dl-5` मध्ये exception गेल्यानंतरही उत्तर १२ तासांनी चुकलं. म्हणून फक्त error गायब झाली एवढ्यावर fix झाला असं म्हणायचं नाही.

## ४. मोठा प्रयोग

```bash
python -m debugbench run --cases sample --steps 3 --out runs/sample
python -m debugbench run --strategies S3 --require-tool --ablations --out runs/tools
```

दोन models ची तुलना करण्यापूर्वी [API setup](docs/setup.md) वाच. Model चे input आणि output rates भर. खर्चाची मर्यादा सेट कर. `make benchmark` या command ने paid API वर अनेक requests जाऊ शकतात.

## ५. GitHub

GitHub वर रिकामी repository तयार कर. नाव DebugBench-Agent ठेव. GitHub वर वेगळी README तयार करू नकोस. ZIP नव्हे तर त्यातून काढलेल्या प्रोजेक्ट फोल्डरमधून पुढील commands वापर.

```bash
git init -b main
git add .
git status --short
git diff --cached --stat
```

फाइल लिस्टमध्ये `.github/workflows/ci.yml` आहे आणि `.env`, `.venv`, `.cache`, `runs`, `azure/.state` किंवा कोणतीही private key नाही हे तपास. रिकामी `.env.example` ठेव. मग पुढील commands वापर.

```bash
git commit -m "Benchmark Python bug reproduction and model repair attempts"
read -rp 'GitHub username: ' GH_USER
git remote add origin "https://github.com/${GH_USER}/DebugBench-Agent.git"
git push -u origin main
```

GitHub च्या Actions tab मध्ये checks आणि docker-smoke बघ. प्रत्यक्ष run यशस्वी झाल्यावरच Docker verification पूर्ण झालं असं सांग.

## ६. Azure

[Azure guide](docs/azure.md) मध्ये VM, SSH, Ollama, report download आणि संसाधनं बंद करण्याची पद्धत आहे. `bash azure/deploy.sh --plan` ने फक्त नियोजन दिसतं. `--apply` ने खर्च सुरू होऊ शकतो. सुरुवात local प्रयोगाने कर. VM वरील reports डाउनलोड करून घेतल्यावर resource group मधल्या वस्तू तपासून cleanup कर.
