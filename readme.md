# ZMA — SEC Filing Risk Analysis

ZMA is a Python application for reviewing corporate risks disclosed in **SEC Form 10-Q and 10-Q/A filings**. It downloads a filing from SEC EDGAR, extracts selected report sections, splits the extracted text into manageable chunks, and uses a locally hosted Qwen model to identify and consolidate material business risks.

The project also calculates a rule-based risk score and can generate text embeddings for storage in Qdrant. The Streamlit interface is currently branded **FinSight AI**.

## What the application does

- Downloads a 10-Q or 10-Q/A filing by its SEC accession number.
- Extracts filing metadata, the complete filing in Markdown, and selected report sections.
- Splits extracted sections into overlapping text chunks.
- Uses **Qwen 3 via Ollama** to identify material risks in each chunk and assign categories, severity, likelihood, status, and supporting quotations.
- Consolidates similar findings into a company-level risk profile.
- Calculates a deterministic risk assessment from the severity and likelihood assigned to each consolidated risk.
- Optionally generates embeddings with **`BAAI/bge-small-en-v1.5`** and uploads them to **Qdrant**.
- Provides a Streamlit interface with **Documents**, **Risk Analysis**, and **Dashboard** pages.

## How it works

The workflow is run from the Streamlit interface. Each processing stage can be started separately, and intermediate results are saved locally so they can be inspected and reused.

1. **Filing download and extraction** — `core.data_loader.Loader` retrieves the filing through EdgarTools, stores the original filing as Markdown, extracts selected sections, and saves filing metadata.
2. **Chunking** — `core.chunking.Chunker` splits section Markdown files into chunks. The current implementation uses a maximum chunk length of 7,000 characters and a 600-character overlap.
3. **Risk classification** — `core.risk_classifier.RiskClassifier` sends chunks to the local Ollama API using `qwen3:latest`. Qwen returns structured risk findings, including an exact supporting quotation from the current chunk.
4. **Risk aggregation** — `core.risk_aggregator.RiskAggregator` uses the same Qwen model to merge findings that describe the same underlying risk while keeping distinct risks separate.
5. **Company risk assessment** — `core.risk_scorer.RiskScorer` calculates individual, category, and overall scores from the consolidated risk profile. This stage uses deterministic rules rather than another LLM call.
6. **Vector embeddings (optional)** — `core.embedding.Embedder` generates embeddings with `BAAI/bge-small-en-v1.5` and uploads them to the Qdrant collection `sec_10q_chunks`.

## Risk categories

The classifier uses six categories:

| Category | Examples |
|---|---|
| Financial | Debt, liquidity, cash flow, and credit risks |
| Operational | Production, supply chain, infrastructure, and personnel |
| Market | Competition, demand, pricing, and market conditions |
| Regulatory & Legal | Laws and regulations, litigation, investigations, and fines |
| Geopolitical | Sanctions, trade restrictions, and political instability |
| Cybersecurity & Technology | Cyberattacks, data breaches, and technology failures |

For each finding, the classifier is instructed to provide a concise description, severity, likelihood, risk status, and an exact quotation from the current chunk. It should not create risks that are not supported by the filing text.

## Quickstart (Windows)

These instructions use the Windows dependency list in [`requirements/win.txt`](requirements/win.txt).

### Prerequisites

Install the following tools before starting:

- **Git** — to clone the repository.
- **64-bit Python** — use a version compatible with the pinned packages in `requirements/win.txt`.
- **Ollama for Windows** — required for Qwen-based risk classification and aggregation.
- **Docker Desktop** — required only for the optional Qdrant embedding-storage step.

### 1. Clone the repository

```powershell
git clone https://github.com/roumerchi/ZMA.git
cd ZMA
```

### 2. Create and activate a virtual environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, allow script execution for the current terminal session and try again:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\.venv\Scripts\Activate.ps1
```

### 3. Install Python dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements/win.txt
```

The requirements file includes the Python packages used by the application, including Streamlit, EdgarTools, PyTorch, Transformers, Sentence Transformers, and the Qdrant client. Ollama itself is a separate application and is not installed by `pip`.

### 4. Set your SEC identity

Before downloading filings, open [`src/utils/settings.py`](src/utils/settings.py) and replace the current `SEC_IDENTITY` value with your own contact email address:

```python
SEC_IDENTITY = "your.email@example.com"
```

The application passes this value to EdgarTools through `set_identity()`. Use a real contact address rather than leaving the example value in place.

### 5. Install and prepare the local Qwen model

Install and start Ollama, then download the model used by the application:

```powershell
ollama pull qwen3:latest
ollama list
```

The risk-classification and risk-aggregation components call Ollama at:

```text
http://localhost:11434/api/chat
```

Make sure the Ollama service is running before starting either of those stages. If Ollama is not already running as a background service, start it with `ollama serve` in a separate terminal.

### 6. Start Qdrant (optional)

Qdrant is only needed when you choose **Generate Embeddings and Upload to Qdrant** in the Risk Analysis page. Start it from the repository root:

```powershell
docker compose -f compose.yml up -d
```

Check that the container is running:

```powershell
docker compose -f compose.yml ps
```

The Compose configuration exposes:

- Qdrant HTTP API: `http://localhost:6333`
- Qdrant gRPC API: `localhost:6334`
- Qdrant dashboard: `http://localhost:6333/dashboard`

Qdrant data is persisted in the local `qdrant_storage/` directory.

### 7. Launch the Streamlit application

From the repository root, with the virtual environment activated, run:

```powershell
streamlit run src/app.py
```

Open the local URL printed by Streamlit (by default, `http://localhost:8501`).

## Using the application

### 1. Download an SEC filing

1. Open **Documents** from the sidebar.
2. Enter the filing's **SEC Accession Number**.
3. Click **Download Filing**.
4. Review the extracted filing metadata and section previews.

The loader accepts **10-Q** and **10-Q/A** filings only. An accession number has the format `##########-YY-######`; for example, `0000104169-26-000102` is a format example.

### 2. Run the risk-analysis workflow

Open **Risk Analysis** and run the stages in this order:

1. **Run Chunking** — creates text chunks from the extracted Markdown sections.
2. **Run Risk Classification** — sends the chunks to Qwen through Ollama. This step requires the Ollama service and the `qwen3:latest` model.
3. **Aggregate Company Risks** — consolidates similar findings into a company-level risk profile. This step also requires Ollama.
4. **Calculate Company Risk Assessment** — calculates the overall and category-level scores from the consolidated risk profile.
5. **Generate Embeddings and Upload to Qdrant** — optional; requires the Qdrant container to be running. The first run may download the embedding model from Hugging Face.

Run the stages in order because each stage uses files produced by the preceding stage. If you rerun chunking or classification, downstream aggregation and assessment results are invalidated and need to be generated again.

### 3. Review the dashboard

The **Dashboard** page displays an overview of downloaded filings, companies, and extracted sections, together with a list of recent filings.

## Risk scoring methodology

The company assessment is calculated from the consolidated risk profile. The current scoring rules assign these points:

| Level | Severity points |
|---|---:|
| Low | 1 |
| Medium | 2 |
| High | 3 |
| Critical | 4 |

Likelihood uses a three-level scale: Low = 1, Medium = 2, and High = 3.

The individual risk score is calculated as:

```text
(severity_points × likelihood_points / 12) × 100
```

Category scores are the arithmetic mean of scored, active risks in each category. The overall score is the equal-weight arithmetic mean of category scores for categories with available scores. Resolved risks are excluded from current exposure. Risks with unknown severity or likelihood are not assigned an estimated score. The resulting score is labeled **Low** (< 25), **Moderate** (25–49.99), **High** (50–74.99), or **Critical** (75–100).

The score describes the risks identified in the analyzed filing. It is **not** a probability of bankruptcy, financial failure, or investment loss.

## Data storage

The application creates its data directory automatically. Downloaded filings and processing artifacts are stored under `data/sec/`:

```text
data/
└── sec/
    └── <CIK>/
        └── <ACCESSION_NUMBER_WITHOUT_DASHES>/
            ├── metadata.json
            ├── raw/
            │   └── <ACCESSION_NUMBER_WITHOUT_DASHES>.md
            └── sections/
                ├── <section_name>.md
                └── chunks/
                    ├── metadata.json
                    ├── <chunk_file>.md
                    ├── chunk_risks.json
                    ├── risk_profile.json
                    └── risk_assessment.json
```

Not every file is present immediately after download. Chunking creates the `chunks/` directory and its chunk metadata; classification, aggregation, and scoring create their respective JSON outputs as those stages are run.

Qdrant stores embeddings separately in the `sec_10q_chunks` collection. Its persistent local storage is `qdrant_storage/`.

## SEC sections currently extracted

The loader currently attempts to extract the following sections from each supported filing:

| Filing part | Item | Section |
|---|---|---|
| Part I | Item 1 | Financial Statements and Notes |
| Part I | Item 2 | Management's Discussion and Analysis (MD&A) |
| Part I | Item 3 | Quantitative and Qualitative Disclosures About Market Risk |
| Part I | Item 4 | Controls and Procedures |
| Part II | Item 1 | Legal Proceedings |
| Part II | Item 1A | Risk Factors |
| Part II | Item 2 | Unregistered Sales of Equity Securities |
| Part II | Item 5 | Other Information |
| Part II | Item 6 | Exhibits |

A section may be absent from an individual filing. Extraction warnings are recorded in the document metadata and displayed in the Documents page.

## Repository structure

```text
ZMA/
├── requirements/
│   └── win.txt                 # Pinned Python dependencies for Windows
├── src/
│   ├── app.py                  # Streamlit application entry point
│   ├── core/
│   │   ├── data_loader.py      # SEC filing download and section extraction
│   │   ├── chunking.py         # Section-to-chunk processing
│   │   ├── risk_classifier.py  # Qwen-based risk identification
│   │   ├── risk_aggregator.py  # Consolidation of similar risk findings
│   │   ├── risk_scorer.py      # Deterministic company risk scoring
│   │   └── embedding.py        # Embedding generation and Qdrant upload
│   ├── pages/
│   │   ├── documents.py        # SEC filing management UI
│   │   ├── risk_analysis.py    # Processing and risk assessment UI
│   │   └── dashboard.py        # Filing overview dashboard
│   └── utils/
│       └── settings.py         # Project paths and SEC identity
├── compose.yml                 # Qdrant service configuration
└── README.md
```

## Configuration and implementation notes

- The Ollama model name (`qwen3:latest`) and API URL (`http://localhost:11434/api/chat`) are currently set in the risk-classification and risk-aggregation code. They are not configured through a `.env` file in the current implementation.
- The embedding model defaults to `BAAI/bge-small-en-v1.5`; the Qdrant URL defaults to `http://localhost:6333` and the collection name to `sec_10q_chunks`.
- Qdrant upload is implemented, but the current Streamlit interface does not expose a semantic-search or cross-company comparison screen. The presence of vectors in Qdrant should not be mistaken for a finished search UI.
- The checked-in dependency list is Windows-specific. The Quickstart above does not claim Linux or macOS installation support.


## Troubleshooting

- **`streamlit` is not recognized:** make sure the virtual environment is activated. You can also launch Streamlit with `python -m streamlit run src/app.py`.
- **The app cannot connect to Ollama:** confirm that Ollama is running, that `qwen3:latest` appears in `ollama list`, and that the local API is available at `http://localhost:11434`.
- **The app cannot connect to Qdrant:** check `docker compose -f compose.yml ps` and confirm that port `6333` is available. Qdrant is only needed for the embedding-upload step.
- **A filing download fails:** verify the accession-number format and make sure the filing is a 10-Q or 10-Q/A. Some filings may not contain every section that the loader attempts to extract; check the extraction warnings on the Documents page.
- **Risk analysis shows no filing:** download a filing first in the Documents page, then open Risk Analysis and run the processing stages in order.

## Limitations and disclaimer

- Only SEC 10-Q and 10-Q/A filings are accepted by the current loader.
- Extraction coverage depends on the structure and availability of sections in the source filing.
- LLM-generated risk findings may be incomplete or incorrect. Always review the supporting quotations and verify material findings against the original SEC filing.
- Risk scores depend on the severity and likelihood assigned by the model and on the scoring rules documented above. They are analytical indicators, not independently verified forecasts.
- ZMA is a research and analysis tool. It does not provide financial, investment, accounting, or legal advice.

## Data source

- [SEC EDGAR — Company Filings Search](https://www.sec.gov/edgar/search/)
- [EdgarTools](https://github.com/dgunning/edgartools)

## License

No license file is currently included in the repository. Unless a license is added, all rights remain with the copyright holder and reuse or redistribution is not automatically permitted.
