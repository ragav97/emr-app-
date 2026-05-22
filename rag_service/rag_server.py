"""
NeuroAlert — RAG retrieval + local-LLM generation microservice.

Endpoints:
  GET  /health
  POST /api/clinical-evidence   — retrieve top-k chunks → Ollama → grounded answer
  POST /api/search               — retrieval-only (debug)
  GET  /api/stats                — collection size

Env vars:
  CHROMA_PERSIST_DIR   default: ./chroma_store
  CHROMA_COLLECTION    default: neuroalert_clinical_evidence
  EMBED_MODEL          default: BAAI/bge-base-en-v1.5
  OLLAMA_HOST          default: http://localhost:11434
  OLLAMA_MODEL         default: qwen2.5:7b-instruct
  RAG_SERVICE_TOKEN    optional shared-secret Bearer token for all /api calls
  RAG_TOP_K            default: 3
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

import chromadb  # type: ignore[import]
from chromadb.config import Settings  # type: ignore[import]
from fastapi import FastAPI, HTTPException, Header, status
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer  # type: ignore[import]
import ollama  # type: ignore[import]

# ──────────────────────────────────────────────────────────────────────────────
# Config
# ──────────────────────────────────────────────────────────────────────────────
CHROMA_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", Path(__file__).parent / "chroma_store"))
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION", "neuroalert_clinical_evidence")
EMBED_MODEL_NAME = os.getenv("EMBED_MODEL", "BAAI/bge-base-en-v1.5")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
RAG_SERVICE_TOKEN = os.getenv("RAG_SERVICE_TOKEN")
DEFAULT_TOP_K = int(os.getenv("RAG_TOP_K", "3"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("rag")


# ──────────────────────────────────────────────────────────────────────────────
# Startup: load embedder + Chroma once
# ──────────────────────────────────────────────────────────────────────────────
logger.info(f"Loading embed model {EMBED_MODEL_NAME}...")
embedder = SentenceTransformer(EMBED_MODEL_NAME)

chroma_client = chromadb.PersistentClient(
    path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False)
)
collection = chroma_client.get_or_create_collection(
    name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
)

ollama_client = ollama.Client(host=OLLAMA_HOST)


# ──────────────────────────────────────────────────────────────────────────────
# Schemas
# ──────────────────────────────────────────────────────────────────────────────
class PatientPayload(BaseModel):
    patient_id: Optional[str] = None
    diagnosis: Optional[str] = None
    vitals: Optional[Dict[str, Any]] = None
    symptoms: Optional[List[str]] = None
    soap: Optional[Dict[str, str]] = None
    question: Optional[str] = None
    top_k: int = Field(default=DEFAULT_TOP_K, ge=1, le=10)


class Source(BaseModel):
    reference: str
    page: int
    chunk_index: int
    score: float


class EvidenceAnswer(BaseModel):
    answer: str
    sources: List[Source]
    grounded: bool
    model: str
    top_k: int


# ──────────────────────────────────────────────────────────────────────────────
# Auth (optional shared-secret)
# ──────────────────────────────────────────────────────────────────────────────
def _check_auth(authorization: Optional[str]):
    if not RAG_SERVICE_TOKEN:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    if authorization[7:].strip() != RAG_SERVICE_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid bearer token")


# ──────────────────────────────────────────────────────────────────────────────
# Query building
# ──────────────────────────────────────────────────────────────────────────────
def build_query(p: PatientPayload) -> str:
    """Compose a retrieval query that emphasizes the clinically actionable signal."""
    parts: List[str] = []
    if p.question:
        parts.append(p.question)
    if p.diagnosis:
        parts.append(f"Diagnosis: {p.diagnosis}")
    if p.symptoms:
        parts.append("Symptoms: " + ", ".join(p.symptoms))
    if p.vitals:
        readable = [f"{k.upper()} {v}" for k, v in p.vitals.items() if v is not None]
        if readable:
            parts.append("Vitals: " + "; ".join(readable))
    if p.soap:
        for k, v in p.soap.items():
            if v:
                parts.append(f"{k}: {v}")
    if not parts:
        raise HTTPException(status_code=400,
                             detail="Provide at least one of: question, diagnosis, symptoms, vitals, soap")
    return "\n".join(parts)


def retrieve(query: str, top_k: int) -> Dict[str, Any]:
    emb = embedder.encode([query], normalize_embeddings=True).tolist()
    res = collection.query(
        query_embeddings=emb, n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )
    hits = []
    for doc, meta, dist in zip(
        res.get("documents", [[]])[0],
        res.get("metadatas", [[]])[0],
        res.get("distances", [[]])[0],
    ):
        hits.append({
            "content": doc,
            "source": meta.get("source", "unknown"),
            "page": int(meta.get("page", 0)),
            "chunk_index": int(meta.get("chunk", 0)),
            "score": 1.0 - float(dist),   # cosine distance → similarity
        })
    return {"hits": hits}


# ──────────────────────────────────────────────────────────────────────────────
# LLM prompt + call
# ──────────────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a clinical decision-support assistant for an NABH-compliant \
Indian neurosurgery/neurology ward. You MUST follow these rules absolutely:

1. Answer ONLY from the TEXTBOOK CONTEXT provided below.
2. If the context does not contain information needed to answer the question, reply exactly:
   "I don't know based on the provided textbook evidence."
3. NEVER fabricate drug doses, trial names, guideline numbers, or citations.
4. Always quote the source (title + page) inline, e.g. "(Greenberg, p. 412)".
5. Keep the response concise: 2-4 sentences.
6. If multiple sources disagree, state both and attribute each.
7. End with a single-line "SOURCES:" footer listing every textbook + page you used."""


def format_context(hits: List[Dict[str, Any]]) -> str:
    lines = []
    for i, h in enumerate(hits, 1):
        lines.append(f"[CTX {i}] Source: {h['source']} · Page {h['page']}\n{h['content']}\n")
    return "\n".join(lines)


def ask_llm(question: str, context: str) -> str:
    user_prompt = f"""TEXTBOOK CONTEXT:
{context}

---
CLINICAL QUESTION / PATIENT SCENARIO:
{question}

Provide your grounded answer now, quoting sources inline and finishing with a SOURCES: line.
If the context does not contain the answer, reply exactly: I don't know based on the provided textbook evidence."""
    resp = ollama_client.chat(
        model=OLLAMA_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        options={"temperature": 0.15, "num_predict": 400},
    )
    return resp["message"]["content"].strip()


def is_grounded(answer: str) -> bool:
    a = answer.lower()
    if "i don't know based on the provided" in a:
        return False
    # Look for an inline source citation or a SOURCES: footer
    return ("sources:" in a) or ("(p." in a) or (" p. " in a and "," in a)


# ──────────────────────────────────────────────────────────────────────────────
# FastAPI app
# ──────────────────────────────────────────────────────────────────────────────
app = FastAPI(title="NeuroAlert RAG Service", version="1.0")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "collection": COLLECTION_NAME,
        "chunks_indexed": collection.count(),
        "embed_model": EMBED_MODEL_NAME,
        "ollama_host": OLLAMA_HOST,
        "ollama_model": OLLAMA_MODEL,
    }


@app.get("/api/stats")
async def stats(authorization: Optional[str] = Header(default=None)):
    _check_auth(authorization)
    return {"chunks": collection.count(), "collection": COLLECTION_NAME,
            "embed_model": EMBED_MODEL_NAME, "llm_model": OLLAMA_MODEL}


@app.post("/api/search")
async def search(p: PatientPayload, authorization: Optional[str] = Header(default=None)):
    """Retrieval-only (no LLM) — useful for debugging which chunks are pulled."""
    _check_auth(authorization)
    q = build_query(p)
    return {"query": q, **retrieve(q, p.top_k)}


@app.post("/api/clinical-evidence", response_model=EvidenceAnswer)
async def clinical_evidence(p: PatientPayload,
                             authorization: Optional[str] = Header(default=None)):
    _check_auth(authorization)
    query = build_query(p)
    retrieval = retrieve(query, p.top_k)
    hits = retrieval["hits"]

    if not hits:
        return EvidenceAnswer(
            answer="I don't know based on the provided textbook evidence. "
                   "No relevant material was retrieved from the local corpus.",
            sources=[], grounded=False, model=OLLAMA_MODEL, top_k=p.top_k,
        )

    context = format_context(hits)
    try:
        answer_text = ask_llm(query, context)
    except Exception as e:
        logger.error(f"Ollama call failed: {e}")
        raise HTTPException(
            status_code=503,
            detail=f"Local LLM unavailable: {e}. Verify Ollama is running at {OLLAMA_HOST} "
                   f"and the model '{OLLAMA_MODEL}' is pulled."
        )

    return EvidenceAnswer(
        answer=answer_text,
        sources=[Source(reference=h["source"], page=h["page"],
                        chunk_index=h["chunk_index"], score=round(h["score"], 4))
                 for h in hits],
        grounded=is_grounded(answer_text),
        model=OLLAMA_MODEL,
        top_k=p.top_k,
    )
