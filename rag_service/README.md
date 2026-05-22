# NeuroAlert RAG Microservice

Local, open-source, **hallucination-resistant** clinical evidence service. Retrieves from your PDF textbook corpus (Greenberg, Youmans, Bradley's, local protocols…), grounds every answer in retrieved chunks, and refuses to speculate when the corpus has no answer.

**Stack:** FastAPI · ChromaDB · HuggingFace sentence-transformers (`BAAI/bge-base-en-v1.5`) · Ollama (Qwen 2.5 or Llama 3) · LangChain splitters.

---

## Architecture

```
┌─────────────────────────┐       ┌──────────────────────────────┐
│  NeuroAlert backend     │       │   rag_service (this folder)  │
│  /api/clinical-evidence │──────▶│   /api/clinical-evidence     │
│  (proxies when          │       │   ├─ retrieve top-k chunks   │
│   RAG_SERVICE_URL set)  │       │   └─ Ollama grounded answer  │
└─────────────────────────┘       └──────────────────────────────┘
                                         │
                                    ┌────┴────┐
                                    │ ChromaDB│  ← persistent/on-disk
                                    └────┬────┘
                                         │
                                   ┌─────┴─────┐
                                   │  /data    │  ← your PDFs
                                   └───────────┘
```

## Quick start (Docker Compose — recommended)

```bash
cd rag_service/
cp .env.example .env
mkdir -p data && cp ~/Downloads/*.pdf data/

docker compose up -d
docker compose exec ollama ollama pull qwen2.5:7b-instruct
docker compose exec rag python ingest.py --reset

curl -s http://localhost:8002/health | jq
```

### Sample query

```bash
curl -s -X POST http://localhost:8002/api/clinical-evidence \
  -H "Content-Type: application/json" \
  -d '{
        "diagnosis": "Acute SAH Hunt-Hess grade 3, post-coiling Day 3",
        "vitals": {"gcs": 12, "bp_sys": 165, "hr": 98},
        "question": "What are the target MAP and cerebral vasospasm surveillance protocols?"
      }' | jq
```

Expected response shape:
```json
{
  "answer": "Target MAP for cerebral perfusion in post-coiling SAH should be... (Greenberg, p. 1184).\nSOURCES: Greenberg Handbook of Neurosurgery — Ch 78, p. 1184.",
  "sources": [
    {"reference": "Greenberg_9e.pdf", "page": 1184, "chunk_index": 3, "score": 0.81}
  ],
  "grounded": true,
  "model": "qwen2.5:7b-instruct",
  "top_k": 3
}
```

## Quick start (bare metal)

```bash
cd rag_service/
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Install Ollama separately: https://ollama.com/download
ollama pull qwen2.5:7b-instruct

cp .env.example .env
mkdir -p data && cp ~/your_textbooks/*.pdf data/
python ingest.py --reset
uvicorn rag_server:app --host 0.0.0.0 --port 8002
```

## Endpoints

| Method | Path                      | Purpose                                      |
|:------:|---------------------------|----------------------------------------------|
| GET    | `/health`                 | Liveness + corpus/model info (no auth)       |
| GET    | `/api/stats`              | Chunk count                                  |
| POST   | `/api/search`             | Retrieval only (debug — no LLM call)         |
| POST   | `/api/clinical-evidence`  | Retrieve → LLM → grounded answer + sources   |

### Request schema

```json
{
  "patient_id": "optional-uhid",
  "diagnosis": "EDH post-RTA Day 2",
  "vitals": {"hr": 96, "bp_sys": 150, "gcs": 12},
  "symptoms": ["vomiting", "diminished LOC"],
  "soap": {"A": "cerebral oedema", "P": "ICP control"},
  "question": "First-line ICP-lowering agent?",
  "top_k": 3
}
```

At least one of `question`, `diagnosis`, `symptoms`, `vitals`, `soap` must be provided.

## Ingestion

`ingest.py` reads all `.pdf` files under `data/`, cleans text, and splits with medical-context-aware separators (chapter > section > paragraph > sentence > word). Default chunk size 900 chars, overlap 150.

```bash
python ingest.py                      # incremental upsert
python ingest.py --reset              # drop collection + reindex
python ingest.py --chunk-size 1200 --overlap 200
python ingest.py --data /mnt/pdfs
```

Chunk ids are deterministic (`sha1(source|page|chunk_idx|len)`) so reruns are idempotent.

## How hallucinations are prevented

1. **System prompt forces refusal:** if the context is silent, the model MUST reply *"I don't know based on the provided textbook evidence."*
2. **Temperature 0.15 + num_predict 400** — focused, terse generation.
3. **Inline citation required** (`(Greenberg, p. 412)`) plus a mandatory `SOURCES:` footer.
4. **`grounded: bool` heuristic** in the response flags replies that lack citations so the UI can visually down-weight them.
5. **Zero outside-world access** — Ollama runs locally, no API egress.

## Wire into main NeuroAlert backend

Set on the main backend's `.env`:

```bash
RAG_SERVICE_URL=http://<your-rag-host>:8002
RAG_SERVICE_TOKEN=<optional-shared-secret>
```

When set, `/api/clinical-evidence` in the main backend forwards to this service. When unset, it falls back to Gemini 2.5 Flash (zero-infra default). **No UI changes required** — the JSON schema is compatible.

## Performance notes

| Stage                                  | Time (CPU, 16GB)      |
|----------------------------------------|------------------------|
| Embedding model first-load             | ~15 s (one-time)       |
| Ingest 1,000-page PDF                  | ~3-6 min               |
| Retrieval (top-3 from 50k chunks)      | ~40-80 ms              |
| Ollama (Qwen 2.5 7B)                   | ~6-15 s per answer     |
| Ollama (Qwen 2.5 7B, GPU)              | ~1-3 s per answer      |

For production ICU use, run Ollama with a GPU (~consumer RTX 3060 is enough).

## Troubleshooting

- `Connection refused on 11434` → Ollama not running. Run `ollama serve` or check docker.
- `model "qwen2.5:7b-instruct" not found` → Run `ollama pull qwen2.5:7b-instruct`.
- `No PDFs found` → Drop files under `rag_service/data/`.
- `All answers are "I don't know"` → Run `POST /api/search` first to confirm chunks are retrieved; if retrieval is empty, reingest.
