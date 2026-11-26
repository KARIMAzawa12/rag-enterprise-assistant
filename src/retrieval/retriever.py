from src.embeddings.embedder import embed_texts
from src.vectorstore.store import get_collection


def build_where(doc_type: str | None = None, source: str | None = None) -> dict | None:
    conditions = []
    if doc_type:
        conditions.append({"doc_type": doc_type})
    if source:
        conditions.append({"source": source})
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def retrieve(
    question: str,
    top_k: int = 5,
    doc_type: str | None = None,
    source: str | None = None,
) -> list[dict]:
    collection = get_collection()
    result = collection.query(
        query_embeddings=embed_texts([question]),
        n_results=top_k,
        where=build_where(doc_type, source),
        include=["documents", "metadatas", "distances"],
    )
    hits = []
    for text, metadata, distance in zip(
        result["documents"][0], result["metadatas"][0], result["distances"][0]
    ):
        hits.append({"text": text, "metadata": metadata, "score": round(1 - distance, 3)})
    return hits