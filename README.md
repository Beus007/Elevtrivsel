## `elevtrivsel`: Uddannelsesstatistik API script

Dette folder indeholder et lille Python-script som kan kalde Uddannelsesstatistik API'et.

- **API docs**: `https://api.uddannelsesstatistik.dk/api-docs/index.html#section/Eksempler`

### Setup (PowerShell)

```powershell
cd D:\OneDrive\Dokumenter\HC\Arbejde\hcApps\elevtrivsel
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Sæt token i miljø-variabel (se også `env.example`):

```powershell
$env:UDD_API_TOKEN = "Bearer <DIT_TOKEN>"
```

### 1) Skema (find muligheder)

Hent skema (schema/dimensioner) for at se hvilke værdier du kan bruge i næste kald:

```powershell
python .\udd_api.py skema --out .\out\skema.json
```

Du kan også filtrere skemaet:

```powershell
python .\udd_api.py skema --omraade "..." --emne "..." --underemne "..." --out .\out\skema.json
```

### 2) Statistik (hent data)

Du kan enten sende en hel payload som JSON-fil:

```powershell
python .\udd_api.py statistik --payload .\payload.json --out .\out\data.json
```

…eller bygge payload fra flags:

```powershell
python .\udd_api.py statistik `
  --omraade "..." `
  --emne "..." `
  --underemne "..." `
  --noegletal "..." `
  --detaljering "..." `
  --out .\out\data.json
```

Eksempel med filtre:

```powershell
python .\udd_api.py statistik `
  --omraade "..." `
  --emne "..." `
  --underemne "..." `
  --noegletal "..." `
  --detaljering "..." `
  --filter "KØN=dreng,pige" `
  --filter "KLASSETRIN=4,5" `
  --out .\out\data.json
```

Hvis API'et understøtter CSV output kan du prøve:

```powershell
python .\udd_api.py statistik --payload .\payload.json --formattering csv --out .\out\data.csv
```

### Statistik: hent alle sider (append til samme CSV)

Hvis du får store resultater tilbage, kan du hente side 1, 2, 3, ... og **append'e** til samme CSV-fil.
Scriptet stopper automatisk når API'et returnerer **HTTP 401** (som du bad om).

```powershell
python .\udd_api.py statistik-paginate `
  --payload .\payloads\trivsel_gs_triv_trivsp_csv.json `
  --out .\out\trivsel_alle_sider.csv `
  --start-side 1 `
  --max-pages 100000
```

### 3) Metadata

```powershell
python .\udd_api.py metadata --out .\out\metadata.txt
```

### Tilføj kolonnen `Julemærkehjem` (kommune → Julemærkehjem)Når du har `out\trivsel_alle_sider.csv`, kan du tilføje en ny kolonne `Julemærkehjem` baseret på kommunen:```powershell
python .\add_julemaerkehjem.py --in .\out\trivsel_alle_sider.csv --inplace
```Det laver en backup én gang som `out\trivsel_alle_sider.csv.bak`.