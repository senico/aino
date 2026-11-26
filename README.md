# AINO — Agentic Network Operations & Autonomous Reliability Auditing

**AINO** is an open-source **AIOps and NetOps platform** for autonomous network reliability auditing, configuration drift detection, and AI-assisted incident triage. It continuously monitors multi-vendor network devices, validates live operational state against High-Level/Low-Level Design (HLD/LLD) and cabling standards using **RAG (Retrieval-Augmented Generation)**, correlates anomalies with active **ServiceNow** change tickets, and generates actionable troubleshooting playbooks in a **Streamlit** command center.

---

## Key Capabilities

* **Multi-Vendor Network Auditing**: Specialized device agents collect configuration and operational state across **Cisco ACI**, **Cisco Nexus**, **Cisco IOS (Switches & Routers)**, **Palo Alto Networks**, and **F5 BIG-IP**.
* **RAG-Powered Compliance Checks**: Ingests PDF, Markdown, and text design standards (HLD, LLD, cabling, and security policies) into **ChromaDB** using local **FastEmbed** multilingual embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) for semantic compliance matching.
* **ServiceNow Ticket Correlation**: Syncs active ServiceNow Change Requests, RITMs, and Incidents, automatically downgrading anomaly severity when an approved change window permits the detected state.
* **Multi-LLM Agent Orchestration**: Supports **OpenAI**, **Google Gemini**, **Anthropic Claude**, **Ollama** (local models), and custom OpenAI-compatible endpoints configurable per agent via `params.json`.
* **NOC Command Center Dashboard**: Interactive **Streamlit** UI (`dashboard.py`) for viewing audit metrics, device registers, ServiceNow correlations, RAG context, and AI-generated remediation playbooks, plus manual or scheduled daemon execution.

---

## Architecture Diagram

Here is a block diagram showing how AINO's ingestion, RAG, agent orchestration, and dashboard components interact:

![AINO Architecture Diagram](architecture_diagram.png)

### Diagram Source (Mermaid)
```mermaid
graph TD
    %% User and UI
    User([NOC / Network Engineer]) <-->|Interacts with| UI[Streamlit Dashboard: dashboard.py]
    
    %% Processes
    UI -.->|Controls Background Daemon| Daemon[Audit Runtime Daemon: main.py]
    
    %% Database and Storage
    DB[(SQLite DB: aino.db)] <-->|Reads findings, states & tickets| UI
    
    %% Direct Dashboard AI features
    UI -->|Queries context| RAG[RAG Engine: rag_engine.py]
    UI -->|Requests recommendations| LLM[LLM Factory: llm_factory.py]
    
    subgraph Data Ingestion & Telemetry [Phase 1: Ingestion & Telemetry]
        Daemon -->|Syncs tickets & docs| Mgr[Manager: agents/manager.py]
        Daemon -->|Triggers device audits| Specs[Specialized Device Agents: agents/*]
        
        Mgr -->|Persists ServiceNow records| DB
        Specs -->|Persists device operational states| DB
        
        Mgr -->|Ingests PDF/TXT/MD guidelines| RAG
        RAG <-->|Stores & queries embeddings| Chroma[(ChromaDB)]
    end
    
    subgraph AI Orchestration [Phase 2: Orchestration & Analysis]
        Daemon -->|Runs analysis cycle| Orch[Orchestrator: agents/orchestrator.py]
        
        Orch -->|Reads telemetry & tickets| DB
        Orch -->|Retrieves design guidelines| RAG
        Orch -->|Sends structured prompt| LLM
        LLM <-->|Requests reasoning| Providers[AI Providers: Gemini / OpenAI / Anthropic / Ollama]
        
        Orch -->|Persists final audit findings| DB
    end
```

---

## Core Components

1. **Dashboard ([dashboard.py](dashboard.py))**:
   * Streamlit web interface displaying audit metrics, detected anomalies, ServiceNow change tickets, and active device registers.
   * Supports triggering on-demand audits, controlling the background daemon, and reviewing RAG context and AI troubleshooting playbooks.
2. **Audit Daemon ([main.py](main.py))**:
   * Runs full site audit cycles in one-shot mode or as a continuous polling daemon (`--interval`).
   * Coordinates document ingestion, ServiceNow sync, specialized device agents, and the LLM Orchestrator.
3. **Specialized Agents ([agents/](agents/))**:
   * **[manager.py](agents/manager.py)**: Ingests local/SharePoint design documentation into ChromaDB and syncs ServiceNow change requests, RITMs, and incidents.
   * **Device Agents** (`cisco_aci.py`, `cisco_nexus.py`, `cisco_ios_switch.py`, `cisco_ios_router.py`, `palo_alto.py`, `f5.py`): Collect device configuration and operational telemetry (VLANs, stack redundancy, routing states, port metrics).
   * **[orchestrator.py](agents/orchestrator.py)**: Combines live device state, active ServiceNow tickets, and RAG design context; evaluates compliance with structured LLM output; adjusts severity against active tickets; and persists findings.
4. **RAG & Vector Store ([rag_engine.py](rag_engine.py))**:
   * Chunks and indexes HLD, LLD, and security policy documents into per-site ChromaDB collections using FastEmbed.
5. **AI Engine ([llm_factory.py](llm_factory.py))**:
   * Unified LangChain adapter supporting OpenAI, Google Gemini, Anthropic Claude, Ollama, and custom OpenAI-compatible `base_url` endpoints.
6. **Database Schema ([models.py](models.py), [database.py](database.py))**:
   * SQLAlchemy models backed by SQLite (`aino.db`) for device telemetry, file checksums, ServiceNow records, and audit findings.

---

## Tech Stack

* **AI & Orchestration**: LangChain (`langchain-openai`, `langchain-google-genai`, `langchain-anthropic`, `langchain-ollama`), Pydantic
* **RAG & Embeddings**: ChromaDB, FastEmbed, PyPDF
* **Network & Automation**: Netmiko, Watchdog
* **Backend & Storage**: Python, SQLAlchemy, SQLite, Pandas
* **Frontend**: Streamlit

---

## Quick Start

### 1. Install Dependencies
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment & Inventory
Copy `.env.example` to `.env` and set your AI provider API keys and device credentials:
```bash
cp .env.example .env
```
* `.env`: API keys (`OPENAI_API_KEY`, `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`) and `TACACS_USERNAME` / `TACACS_PASSWORD`.
* `inventory.json`: Sites, design document folders, and target network devices.
* `params.json`: Per-agent LLM provider, model, and temperature settings.

### 3. Run the Audit Cycle (One-Shot or Daemon)
Run a single audit scan across all registered sites:
```bash
python main.py
```

Run as a continuous background service polling every 60 seconds:
```bash
python main.py --interval 60
```

### 4. Launch the Streamlit Command Center
```bash
streamlit run dashboard.py
```
