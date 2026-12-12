import os
from functools import lru_cache

import chromadb
from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
RAG_DIR = os.getenv("RAG_DIR", "rag_store")
REPO_DOCS = "repo_docs"
TOOL_TEMPLATES = "tool_templates"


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
