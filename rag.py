import os
from functools import lru_cache

import chromadb
from sentence_transformers import SentenceTransformer

import re

MODEL_NAME = "all-MiniLM-L6-v2"
RAG_DIR = os.getenv("RAG_DIR", "rag_store")
REPO_DOCS = "repo_docs"
TOOL_TEMPLATES = "tool_templates"
DOC_EXTS = {".md", ".rst", ".txt"}


@lru_cache(maxsize=1)
def _model():
    return SentenceTransformer(MODEL_NAME)


def embed(texts: list[str]) -> list[list[float]]:
    return _model().encode(texts, normalize_embeddings=True).tolist()


def get_collection(name: str, rag_dir: str | None = None):
    client = chromadb.PersistentClient(path=rag_dir or RAG_DIR)
    return client.get_or_create_collection(name=name, metadata={"hnsw:space": "cosine"})


def add_docs(name, ids, texts, metadatas=None, rag_dir=None):
    col = get_collection(name, rag_dir)
    col.upsert(ids=ids, documents=texts, embeddings=embed(texts), metadatas=metadatas)


def search(name, query, k=4, rag_dir=None):
    col = get_collection(name, rag_dir)
    if col.count() == 0:
        return []
    res = col.query(query_embeddings=embed([query]), n_results=min(k, col.count()))
    out = []
    for doc, meta, dist in zip(
        res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        out.append(
            {
                "source": (meta or {}).get("source", "unknown"),
                "snippet": doc,
                "score": round(1 - dist, 3),
            }
        )
    return out


def reset_collection(name, rag_dir=None):
    client = chromadb.PersistentClient(path=rag_dir or RAG_DIR)
    try:
        client.delete_collection(name)
    except Exception:
        pass  # did not exist yet


def _chunks(text, max_chars=800):
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if cur and len(cur) + len(para) > max_chars:
            out.append(cur)
            cur = para
        else:
            cur = f"{cur}\n\n{para}" if cur else para
    if cur:
        out.append(cur)
    return out


def _comment_block(text):
    lines = [l.strip() for l in text.splitlines() if l.strip().startswith(("#", "//"))]
    return "\n".join(lines)


def index_repo_docs(snapshot, rag_dir=None):
    reset_collection(REPO_DOCS, rag_dir)
    ids, texts, metas = [], [], []

    def add(source, text, kind):
        ids.append(f"{source}::{len(ids)}")
        texts.append(text)
        metas.append({"source": source, "kind": kind})

    for c in _chunks(snapshot.get("readme") or ""):
        add("README", c, "readme")
    for f in snapshot.get("files", []):
        content = f.get("content")
        if not content or f["path"].lower().startswith("readme"):
            continue
        if f.get("ext") in DOC_EXTS:
            for c in _chunks(content):
                add(f["path"], c, "doc")
        else:
            block = _comment_block(content)
            if block:
                add(f["path"], block[:1500], "comments")
    if texts:
        add_docs(REPO_DOCS, ids, texts, metas, rag_dir)
    return len(texts)
