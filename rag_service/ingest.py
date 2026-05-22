"""
NeuroAlert — RAG ingestion script.

Reads PDF textbooks from /data, chunks them with medical-context-aware separators,
generates embeddings using a local HuggingFace model, and persists them in a local
ChromaDB collection.

Usage:
    # Drop your PDFs into ./data/ then run:
    python ingest.py
    python ingest.py --reset                 # wipe and reindex
    python ingest.py --data /path/to/pdfs --chunk-size 900 --overlap 150
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import os
import re
import sys
from pathlib import Path
from typing import Iterable, List, Optional

from tqdm import tqdm
from langchain_community.document_loaders import PyPDFLoader  # type: ignore[import]
from langchain_text_splitters import RecursiveCharacterTextSplitter  # type: ignore[import]
from sentence_transformers import SentenceTransformer  # type: ignore[import]
import chromadb  # type: ignore[import]
from chromadb.config import Settings  # type: ignore[import]

# ──────────────────────────────────────────────────────────────────────────────
# Config
# ──────────────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent
DEFAULT_DATA_DIR = ROOT / "data"
DEFAULT_CHROMA_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", ROOT / "chroma_store"))
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION", "neuroalert_clinical_evidence")
EMBED_MODEL_NAME = os.getenv("EMBED_MODEL", "BAAI/bge-base-en-v1.5")

# Medical-context-aware separators (most specific first).
# Preserves chapter/section boundaries; falls back to paragraphs, then sentences.
MEDICAL_SEPARATORS = [
    "\n\n\n",             # large gap between chapters / sections
    "\nCHAPTER ", "\nChapter ",
    "\nSECTION ", "\nSection ",
    "\nPART ", "\nPart ",
    "\n## ", "\n### ",    # Markdown headings
    "\n\n",               # paragraph
    ".\n", "?\n", "!\n",  # end-of-sentence at line break
    ". ", "? ", "! ",     # sentence
    "\n",
    " ",
    "",
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("ingest")


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────
def clean_text(text: str) -> str:
    """Normalize PDF extraction artifacts."""
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)      # de-hyphenate line-broken words
    text = re.sub(r"[ \t]+\n", "\n", text)            # trailing spaces on lines
    text = re.sub(r"\n{3,}", "\n\n", text)            # collapse 3+ newlines
    text = re.sub(r"[ \t]{2,}", " ", text)            # multiple spaces
    # Strip page-footer noise like "Greenberg's Handbook • 9e    12"
    text = re.sub(r"\n\s*\d+\s*(?=\n)", "\n", text)
    return text.strip()


def doc_id_for(source: str, page: int, chunk_idx: int, content: str) -> str:
    """Deterministic doc id so reruns are idempotent."""
    h = hashlib.sha1(f"{source}|{page}|{chunk_idx}|{len(content)}".encode()).hexdigest()
    return h[:20]


def discover_pdfs(data_dir: Path) -> List[Path]:
    if not data_dir.exists():
        logger.error(f"Data directory does not exist: {data_dir}")
        sys.exit(1)
    pdfs = sorted(data_dir.rglob("*.pdf"))
    if not pdfs:
        logger.warning(f"No PDFs found in {data_dir}. Drop .pdf files there and rerun.")
    return pdfs


# ──────────────────────────────────────────────────────────────────────────────
# Main pipeline
# ──────────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="Ingest PDFs into NeuroAlert RAG ChromaDB.")
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    ap.add_argument("--chroma-dir", type=Path, default=DEFAULT_CHROMA_DIR)
    ap.add_argument("--chunk-size", type=int, default=900)
    ap.add_argument("--overlap", type=int, default=150)
    ap.add_argument("--reset", action="store_true", help="Wipe existing collection first")
    ap.add_argument("--batch-size", type=int, default=64)
    args = ap.parse_args()

    data_dir: Path = args.data
    chroma_dir: Path = args.chroma_dir
    chroma_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Data dir:   {data_dir}")
    logger.info(f"Chroma dir: {chroma_dir}")
    logger.info(f"Embed model: {EMBED_MODEL_NAME}")

    # 1. Embedding model (CPU-safe)
    logger.info("Loading embedding model (first run ~300MB download)...")
    embedder = SentenceTransformer(EMBED_MODEL_NAME)

    # 2. ChromaDB persistent client
    client = chromadb.PersistentClient(path=str(chroma_dir),
                                        settings=Settings(anonymized_telemetry=False))
    if args.reset:
        try:
            client.delete_collection(COLLECTION_NAME)
            logger.info("Dropped existing collection.")
        except Exception:
            pass
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine", "embed_model": EMBED_MODEL_NAME},
    )

    # 3. Splitter
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=args.chunk_size,
        chunk_overlap=args.overlap,
        separators=MEDICAL_SEPARATORS,
        length_function=len,
        is_separator_regex=False,
    )

    pdfs = discover_pdfs(data_dir)
    if not pdfs:
        return

    total_chunks = 0
    for pdf in pdfs:
        logger.info(f"Loading {pdf.name}")
        try:
            docs = PyPDFLoader(str(pdf)).load()
        except Exception as e:
            logger.error(f"  Skipping {pdf.name}: {e}")
            continue

        # Clean + chunk per page (preserves page numbers in metadata)
        ids_buf: List[str] = []
        texts_buf: List[str] = []
        metas_buf: List[dict] = []

        for page_doc in docs:
            page_num = int(page_doc.metadata.get("page", 0)) + 1
            cleaned = clean_text(page_doc.page_content)
            if len(cleaned) < 40:
                continue
            chunks = splitter.split_text(cleaned)
            for ci, chunk in enumerate(chunks):
                cid = doc_id_for(pdf.name, page_num, ci, chunk)
                ids_buf.append(cid)
                texts_buf.append(chunk)
                metas_buf.append({
                    "source": pdf.name,
                    "source_path": str(pdf.relative_to(data_dir)) if pdf.is_relative_to(data_dir) else pdf.name,
                    "page": page_num,
                    "chunk": ci,
                })

        if not texts_buf:
            logger.warning(f"  {pdf.name}: no content after cleaning.")
            continue

        # Embed + upsert in batches
        logger.info(f"  {len(texts_buf)} chunks → embedding + upserting...")
        for start in tqdm(range(0, len(texts_buf), args.batch_size), leave=False):
            end = min(start + args.batch_size, len(texts_buf))
            emb = embedder.encode(texts_buf[start:end], normalize_embeddings=True,
                                   show_progress_bar=False).tolist()
            collection.upsert(
                ids=ids_buf[start:end],
                documents=texts_buf[start:end],
                metadatas=metas_buf[start:end],
                embeddings=emb,
            )
        total_chunks += len(texts_buf)
        logger.info(f"  ✓ {pdf.name}: {len(texts_buf)} chunks indexed.")

    size = collection.count()
    logger.info(f"=== Done. Collection '{COLLECTION_NAME}' now holds {size} chunks "
                f"(added {total_chunks} this run).")


if __name__ == "__main__":
    main()
