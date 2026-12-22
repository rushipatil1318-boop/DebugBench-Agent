# DebugBench-Agent कसा वापरायचा

या प्रोजेक्टमध्ये AI ने सुचवलेला बदल खरोखर चालतो का हे आपण जुन्या bugs वर तपासतो. एका उदाहरणात error गेला, पण संध्याकाळचे ११:१५ सकाळचे ११:१५ झाले. [त्या bug चा निकाल](evidence/README.md#youtube-dl-5) GitHub वरच वाचता येईल. त्यासाठी काहीही install करावं लागत नाही.

## १. Windows वर सुरुवात

Windows वर WSL2 मधील Ubuntu 24.04 वापर. Docker Desktop मध्ये Ubuntu साठी WSL integration चालू कर. फोल्डर आधीच असेल तर त्यात जा आणि थेट `docker info` पासून सुरुवात कर. Ubuntu वर venv नसेल तर आधी `sudo apt update && sudo apt install python3-venv git make` चालव.

```bash
cd ~
git clone https://github.com/rushipatil1318-boop/DebugBench-Agent.git
cd DebugBench-Agent
docker info
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pytest -q -m "not docker"
python -m debugbench controls --cases youtube-dl-5 --out runs/first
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

पैसे न खर्च करता संपूर्ण चाचणी पुन्हा करायची असेल तर `python -m tools.azure_run` चालव. यात Docker वर ४८ bugs तपासले जातात. [२२ डिसेंबरच्या चाचणीत](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions/runs/51064115106) आधीचे ४२ bugs पुन्हा दिसले. Azure ला एकही prompt पाठवला नाही.

दोन models ची तुलना करण्यापूर्वी [API setup](docs/setup.md) वाच. Model चे input आणि output rates भर. खर्चाची मर्यादा सेट कर. `make benchmark` या command ने paid API वर अनेक requests जाऊ शकतात.

## ५. GitHub वर काय तपासायचं?

[Actions](https://github.com/rushipatil1318-boop/DebugBench-Agent/actions) मध्ये `checks` आणि `docker-smoke` या दोन्ही jobs चे निकाल बघ. त्या पास झाल्या म्हणजे आपली चाचणी करणारी यंत्रणा चालते. AI ने किती bugs दुरुस्त केले ते [Docker प्रयोगाच्या निकालात](evidence/docker/README.md) वेगळं दिसेल.

## ६. Azure

[Live report](https://debugbench-rushikesh.azurewebsites.net/) मध्ये `youtube-dl-37` शोध. S2 ने केलेला बदल आधी fail होणारी test पास करतो आणि आधीच्या २३ passing tests टिकवतो. ४२ पात्र bugs वर प्रत्येकी सात प्रयोग झाले. Qwen चे २९४ निकाल इथे पाहता येतात. त्यात `youtube-dl-6` शोध. मॉडेलने function दुरुस्त करण्याऐवजी test मध्ये दोन्ही बाजूंना `None` लिहायचं सुचवलं होतं. आपला code तो बदल का थांबवतो हे [इथे पाहता येईल](evidence/docker/README.md#where-the-edits-went-wrong). प्रयोग GitHub Actions वर चालले आणि Azure वर त्यांचा report आहे.

[Azure guide](docs/azure.md) मध्ये VM, SSH, Ollama, report download आणि संसाधनं बंद करण्याची पद्धत आहे. `bash azure/deploy.sh --plan` ने फक्त नियोजन दिसतं. `--apply` ने खर्च सुरू होऊ शकतो. सुरुवात local प्रयोगाने कर. VM वरील reports डाउनलोड करून घेतल्यावर resource group मधल्या वस्तू तपासून cleanup कर.
