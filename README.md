# ⚡ DecideAI — Smart Decisions, Not Just Answers

> **GARAGE_INFERENCE 2026 · Tier 1 Submission**
> *"Weak model, strong system" — engineered to the extreme.*

[![Model](https://img.shields.io/badge/Model-Qwen%201.8B%20(Tier%201)-blue?style=flat-square)](https://ollama.com/library/qwen)
[![Pipeline](https://img.shields.io/badge/Pipeline-8%20Steps%20Deterministic-green?style=flat-square)]()
[![LLM%20Role](https://img.shields.io/badge/LLM%20Role-Explainer%20Only%20(0%25%20ranking)-orange?style=flat-square)]()
[![Deploy](https://img.shields.io/badge/Deploy-One%20Command%20Docker-blueviolet?style=flat-square)]()

---

## 🏆 What We Built

**DecideAI** is a **constraint-aware decision engine** — not a chatbot. It turns messy, natural-language questions into clear, data-backed decisions using a tiny 1.8B model combined with a deterministic 8-step engineering pipeline.

**The Core Insight:** The LLM does *zero* ranking. All intelligence comes from the pipeline — real-time web data, regex constraint extraction, weighted math scoring, and hard constraint validation. Qwen 1.8B is used *only* to format the final explanation in natural language.

### 🎯 The Hackathon Theme Alignment

| Theme | Our Implementation |
|---|---|
| **Weak model** | Qwen 1.8B via Ollama (Tier 1 — smallest allowed) |
| **Strong system** | 8-step deterministic pipeline replaces large-model reasoning |
| **Real-world data** | SERPER API fetches live web results — no stale training data |
| **0% LLM in ranking** | All scoring is pure math: budget fit + relevance + source quality + consistency |

---

## 🧠 How It Works — The 8-Step Pipeline

```
User Query
    │
    ▼
① Constraint Extraction  ──  Regex + rules parse budget, category, user type, intent
    │
    ▼
② Query Expansion  ──  Deterministic templates generate targeted search queries
    │
    ▼
③ Web Search (SERPER)  ──  Live Google results fetched in real-time
    │
    ▼
④ Data Structuring  ──  Brand DB + regex extracts products, prices, specs
    │
    ▼
⑤ Validation Layer  ──  Hard constraint filter (budget, category, availability)
    │
    ▼
⑥ Decision Engine  ──  Weighted scoring: Budget Fit 40% · Relevance 30% · Source 20% · Consistency 10%
    │
    ▼
⑦ LLM Explanation  ──  Qwen 1.8B formats the final explanation (does NOT rank)
    │
    ▼
⑧ Final Answer  ──  Best pick + alternatives + confidence score + sources
```

All 8 steps are **streamed live** to the UI via Server-Sent Events (SSE), so users see the pipeline executing in real time.

---

## ✨ Key Features

- **Real-time pipeline streaming** — watch the 8-step engine work live in the browser
- **Confidence score ring** — animated visual showing decision certainty (0–100)
- **Weighted score breakdown** — transparent 4-axis scoring for every ranked option
- **Alternatives panel** — full ranked list with budget status for every option considered
- **Sources** — every decision is backed by real web links
- **Zero cold-start bias** — no training data, only current web results
- **Runs locally** — Ollama model runs on-machine, no external LLM API cost
- **One-command deploy** — `docker compose up -d --build`

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        NGINX (Port 80)                       │
│                    Reverse Proxy + SSE                       │
└──────────────────────┬──────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────┐
│              FastAPI Backend (Port 8000)                      │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  constraint_extractor → serper_client → data_structurer│  │
│  │  → validation_layer → decision_engine → llm_explainer │  │
│  └─────────────────────────────────────────────────────┘    │
│              Streams SSE events to browser                    │
└──────────────────────┬──────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────┐
│              Ollama (Port 11434)                              │
│              Qwen 1.8B — local inference                      │
└─────────────────────────────────────────────────────────────┘
```

**Tech Stack:**
- **Backend:** Python 3.11 · FastAPI · Uvicorn · httpx · Pydantic
- **LLM Runtime:** Ollama · Qwen 1.8B
- **Search:** SERPER Google Search API
- **Frontend:** Vanilla HTML/CSS/JS · Server-Sent Events
- **Infra:** Docker · Docker Compose · Nginx

---

## 🚀 Quick Start (Local)

### Prerequisites
- Docker Desktop installed and running
- A free SERPER API key from [serper.dev](https://serper.dev)

### 1. Clone the repo
```bash
git clone <your-repo-url>
cd GARAGEINFERENCE
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env and add your SERPER_API_KEY
```

```env
SERPER_API_KEY=your_key_here
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen:1.8b
MAX_SEARCH_RESULTS=10
LLM_TIMEOUT=60
```

### 3. Launch
```bash
docker compose up -d --build
```

> ⏳ First run takes ~5 minutes — Ollama downloads the Qwen 1.8B model (~1.1 GB).
> Subsequent starts are instant (model is cached in a Docker volume).

### 4. Open the app
```
http://localhost
```

---

## 🖥️ AWS EC2 Setup — Fresh Instance

Follow these steps to deploy DecideAI on a new EC2 instance from scratch.

### Recommended Instance
| Spec | Minimum | Recommended |
|---|---|---|
| **Instance** | t3.medium | t3.large |
| **RAM** | 4 GB | 8 GB |
| **Storage** | 20 GB | 30 GB |
| **OS** | Ubuntu 22.04 LTS | Ubuntu 22.04 LTS |
| **Ports** | 22 (SSH), 80 (HTTP) | 22, 80 |

### Step 1 — Connect to your EC2 instance
```bash
ssh -i your-key.pem ubuntu@<EC2_PUBLIC_IP>
```

### Step 2 — Update system packages
```bash
sudo apt-get update && sudo apt-get upgrade -y
```

### Step 3 — Install Docker
```bash
# Install Docker
curl -fsSL https://get.docker.com | sudo sh

# Add your user to the docker group (no sudo needed)
sudo usermod -aG docker ubuntu

# Apply group change without logout
newgrp docker

# Verify
docker --version
```

### Step 4 — Install Docker Compose
```bash
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" \
  -o /usr/local/bin/docker-compose

sudo chmod +x /usr/local/bin/docker-compose

docker-compose --version
```

### Step 5 — Clone the project
```bash
git clone <your-repo-url> DecideAI
cd DecideAI
```

### Step 6 — Configure environment
```bash
cp .env.example .env
nano .env
```

Set your SERPER API key:
```env
SERPER_API_KEY=your_serper_key_here
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen:1.8b
MAX_SEARCH_RESULTS=10
LLM_TIMEOUT=60
LLM_MAX_RETRIES=3
```

### Step 7 — Open firewall port
In AWS Console → EC2 → Security Groups → Inbound Rules:
- Add rule: **Type = HTTP**, **Port = 80**, **Source = 0.0.0.0/0**

### Step 8 — Launch
```bash
docker compose up -d --build
```

> ⏳ First launch downloads the Qwen 1.8B model (~1.1 GB). On EC2 this takes 2–4 minutes depending on network speed.

### Step 9 — Check status
```bash
# All containers should show "healthy"
docker compose ps

# Watch logs
docker compose logs -f backend
```

### Step 10 — Access the app
```
http://<EC2_PUBLIC_IP>
```

---

## 📁 Project Structure

```
GARAGEINFERENCE/
├── backend/
│   ├── main.py                    # FastAPI app, SSE endpoint
│   ├── config.py                  # Environment config
│   ├── models.py                  # Pydantic data models
│   ├── services/
│   │   ├── constraint_extractor.py  # Step 1+2: regex constraint parsing
│   │   ├── serper_client.py         # Step 3: SERPER web search
│   │   ├── data_structurer.py       # Step 4: product extraction
│   │   ├── validation_layer.py      # Step 5: hard constraint filter
│   │   ├── decision_engine.py       # Step 6: weighted scoring
│   │   └── llm_explainer.py         # Step 7: Qwen 1.8B explanation
│   └── utils/
│       └── helpers.py
├── frontend/
│   ├── index.html                 # Landing page + dashboard (SPA)
│   ├── style.css                  # Premium dark UI
│   └── script.js                  # SSE streaming + routing
├── nginx/
│   └── nginx.conf                 # Reverse proxy config
├── Dockerfile                     # Multi-stage Python build
├── docker-compose.yml             # Full stack orchestration
├── requirements.txt
└── .env.example
```

---

## 🔑 Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `SERPER_API_KEY` | ✅ Yes | — | Google Search API key from serper.dev |
| `OLLAMA_BASE_URL` | No | `http://ollama:11434` | Ollama service URL |
| `OLLAMA_MODEL` | No | `qwen:1.8b` | Model to use |
| `MAX_SEARCH_RESULTS` | No | `10` | Max search results per query |
| `LLM_TIMEOUT` | No | `60` | LLM inference timeout (seconds) |
| `LLM_MAX_RETRIES` | No | `3` | LLM retry count |

---

## 🧪 Example Queries

| Query | What It Extracts |
|---|---|
| `Gift for father age 60 under ₹20K` | Budget: ₹20K · Category: gift · User: elderly |
| `Best laptop for coding under ₹70K` | Budget: ₹70K · Category: laptop · User: developer |
| `Wireless headphones under ₹5000` | Budget: ₹5K · Category: audio · Intent: buy |
| `Which course should I take for DevOps?` | Category: education · Intent: compare |
| `Best gaming phone under 30K` | Budget: ₹30K · Category: mobile · User: gamer |

---

## 🛑 Troubleshooting

**Container stuck starting:**
```bash
docker compose logs ollama
docker compose logs model-pull
```

**Model pull failed:**
```bash
docker exec decideai-ollama ollama pull qwen:1.8b
```

**Backend not healthy:**
```bash
docker compose logs backend
# Check if SERPER_API_KEY is set correctly in .env
```

**Port 80 in use:**
```bash
# Change port in docker-compose.yml
ports:
  - "8080:80"   # access via http://localhost:8080
```

---

## 📊 Scoring Breakdown

The decision engine scores every product across 4 axes:

| Dimension | Weight | Logic |
|---|---|---|
| **Budget Fit** | 40/100 | Exponential penalty for over-budget; bonus for value deals |
| **Relevance** | 30/100 | Keyword matching score against query constraints |
| **Source Quality** | 20/100 | Number and diversity of web sources mentioning the product |
| **Consistency** | 10/100 | Cross-source agreement on product specs and price |

**Total Score = Budget Fit + Relevance + Source Quality + Consistency** (max 100)

---

## 👥 Team

**GARAGE_INFERENCE 2026 — Tier 1 Submission**

---

*Built with ⚡ for GARAGE_INFERENCE 2026 · "Weak model, strong system"*
