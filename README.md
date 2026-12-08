<div align="center">

# 🏢 Aqarak

**Modular Egyptian Real-Estate Assistant · Hybrid RAG, Deterministic Financial Modeling & Analytics**
FastAPI · Streamlit · SQLite · ChromaDB · Multi-Provider LLM Fallback

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

</div>

---

## 📖 Project Overview

**Aqarak** is a modular Egyptian real-estate assistant built for bilingual property search, deterministic installment-plan comparisons, ROI estimation, and operational analytics. The backend is powered by **FastAPI**, and the multipage dashboard is built with **Streamlit**, communicating with the backend over HTTP.

> **Data Notice:** Original fictional sample inventories, area guides, and developer profiles are preserved in `data/sample/`. Real Bayut-sourced market tables (`data/source/Tables/*.xlsx`) and enriched synthetic demo listings (`data/demo/`) are transformed via `scripts/` into `data/raw/` for hybrid SQLite + ChromaDB retrieval. Missing source values remain unknown and are never inferred.

| Feature / Module | Summary |
| :--- | :--- |
| **💬 Bilingual Hybrid RAG Chat** | Ask in English or Arabic (`/v1/chat`). Executes exact metadata filtering in **SQLite** before semantic ranking in **ChromaDB**, returning structured property listing cards. |
| **📊 Deterministic Installment Comparison** | Search and select 2 to 4 listings to compare stored installment terms side-by-side. Mortgage annual rates are processed strictly as decimal fractions (e.g., `0.08` = 8%). |
| **📈 ROI & Appreciation Estimator** | Computes rental yield and capital growth using explicit rent, annual appreciation, and horizon inputs, returning all assumptions alongside every estimate. |
| **📉 Operational Analytics** | Tracks request latency, cache hit rates, inventory distribution by area, listing view counts, and LLM token consumption. |
| **🔄 Multi-Provider LLM Fallback** | Supports **Google Gemini** (`gemini-3.8-flash`) as primary provider with automatic cooldown-based failover to **Groq** (`openai/gpt-oss-120b`) and optional **OpenRouter** backup. |
| **🛠️ Real & Demo Data Pipelines** | Automated ETL scripts (`prepare_real_data.py` & `generate_demo_data.py`) convert scraped Excel market tables into normalized CSVs and enriched demo inventories (`is_synthetic` flagged). |

---

## 🗂️ Repository Structure

```text
Aqarak/
├── agent/                  # LLM provider routing, fallback/cooldown logic, and prompts
├── api/                    # FastAPI application (main.py), /v1 endpoints, X-API-Key auth, calculators
├── data/
│   ├── source/Tables/      # Raw scraped Egyptian real-estate Excel tables (*.xlsx)
│   ├── sample/             # Archived original sample listings, area_guides, and developers
│   ├── demo/               # Generated synthetic demo listings and enriched guides
│   ├── raw/                # Active normalized listings.csv, area_guides/, and developers/
│   └── processed/          # Generated SQLite database (listings.db) and ChromaDB vector store
├── docs/                   # Architecture notes, limitations.md, and review templates
├── rag/                    # Ingestion (ingest.py), hybrid retriever (retriever.py), and evaluation (evaluate.py)
├── scripts/
│   ├── prepare_real_data.py    # Maps source .xlsx tables into normalized data/raw/ schema
│   └── generate_demo_data.py   # Generates synthetic demo listings & enriches area/developer guides
├── tests/                  # Mocked unit & integration test suites (pytest)
├── ui/                     # Multipage Streamlit dashboard (app.py, Chat, Compare Plans, Analytics)
├── docker-compose.yml      # Multi-container API + UI orchestration with persistent volumes
├── Dockerfile.api          # FastAPI container definition
├── Dockerfile.ui           # Streamlit container definition
├── requirements.txt        # Python dependencies (including pandas & openpyxl)
├── .env.example            # Environment variable template
└── README.md
```

---

## ⚙️ Local Setup

Use **Python 3.11 or newer**. In PowerShell, from the repository root:

```powershell
if (-not (Test-Path .venv)) { python -m venv .venv }
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 1. Generate a Local API Authentication Key

Generate a private key locally and set `API_KEY` in `.env` (this secures local UI-to-API requests via `X-API-Key` and is separate from your LLM provider keys):

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 2. Configure `.env`

Open `.env` (never commit this file) and configure your primary and backup LLM providers:

```env
# ---- Main model (free): Google Gemini via AI Studio -> https://aistudio.google.com/api-keys
LLM_PROVIDER=gemini
LLM_API_KEY=your-gemini-key-here
LLM_MODEL=gemini-3.8-flash

# ---- Backup model (used automatically if the main one fails or is rate-limited)
# Free: Groq -> https://console.groq.com/keys
LLM_BACKUP_PROVIDER=groq
LLM_BACKUP_API_KEY=your-groq-key-here
LLM_BACKUP_MODEL=openai/gpt-oss-120b

# ---- Optional second backup (OpenRouter free models end with ":free") -> https://openrouter.ai/keys
# LLM_BACKUP2_PROVIDER=openrouter
# LLM_BACKUP2_API_KEY=your-openrouter-key-here
# LLM_BACKUP2_MODEL=openai/gpt-oss-120b:free

# After a model fails, skip it for this many seconds (default 60)
# LLM_COOLDOWN_SECONDS=60

# ---- Aqarak API (the Streamlit chat page sends this as the X-API-Key header)
API_BASE_URL=http://127.0.0.1:8000
API_KEY=your-generated-secret-key
```

*(Note: `LLM_PROVIDER` also supports `groq` or `openai` directly as the primary provider, e.g., `LLM_MODEL=llama-3.3-70b-versatile`).*

### 3. Prepare Data & Ingest into SQLite + ChromaDB

If rebuilding `data/raw/` and `data/demo/` from the source Excel tables (`data/source/Tables`):

```powershell
.\.venv\Scripts\python.exe scripts/prepare_real_data.py --source data/source/Tables --out data/raw
.\.venv\Scripts\python.exe scripts/generate_demo_data.py --source data/source/Tables --real data/raw --out data/demo
```

Ingest the inventory and knowledge documents into SQLite (`data/processed/listings.db`) and ChromaDB (downloads Chroma's local embedding model on first run):

```powershell
.\.venv\Scripts\python.exe -m rag.ingest
.\.venv\Scripts\python.exe -m rag.evaluate
```

---

## 🚀 Run the Application

Open **two PowerShell terminals** in the repository root.

**Terminal 1 — Start the FastAPI backend:**
```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --reload
```

**Terminal 2 — Start the Streamlit dashboard:**
```powershell
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

Open **`http://localhost:8501`** in your browser and use the sidebar navigation:
- **Chat**: Query listings in English or Arabic with structured property cards.
- **Compare Plans**: Search, select 2–4 listings, and compare stored installment terms.
- **Analytics**: Monitor request latency, cache hit rate, area counts, listing views, and LLM token usage.

> **API Security & Docs:** All `/v1` endpoints require the `X-API-Key` header (`API_KEY` from `.env`). `/health` is public. Interactive Swagger API documentation is available at **`http://127.0.0.1:8000/docs`**.

---

## 🐳 Docker Compose

After creating `.env` and configuring `API_KEY` and your LLM provider keys, build and initialize the persistent sample-data volume:

```powershell
docker compose run --rm api python -m rag.ingest
docker compose up --build
```

Open **`http://localhost:8501`** for the Streamlit UI and **`http://localhost:8000/docs`** for the API documentation. The Compose stack persists SQLite and ChromaDB data in a named volume.

---

## 🧪 Tests & Known Limits

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
```

- Tests use mocked LLM providers and do not require live API keys.
- Live Gemini, Groq, and OpenAI availability and rate limits depend on your configured provider accounts.
- See [docs/limitations.md](docs/limitations.md) for known system limitations and the required project review template.

---

