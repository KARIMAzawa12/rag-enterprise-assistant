from src.embeddings.embedder import embed_texts
from src.vectorstore.store import get_collection


def retrieve(question: str, top_k: int = 5, doc_type: str | None = None) -> list[dict]:
    collection = get_collection()
    result = collection.query(
        query_embeddings=embed_texts([question]),
        n_results=top_k,
        where={"doc_type": doc_type} if doc_type else None,
        include=["documents", "metadatas", "distances"],
    )
    hits = []
    for text, metadata, distance in zip(
        result["documents"][0], result["metadatas"][0], result["distances"][0]
    ):
        hits.append({"text": text, "metadata": metadata, "score": round(1 - distance, 3)})
    return hits