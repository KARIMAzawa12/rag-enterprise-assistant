import chromadb

from src.embeddings.embedder import embed_texts
from src.ingestion.loaders import Document

DB_PATH = "chroma_db"
COLLECTION_NAME = "documents"


def get_collection():
    client = chromadb.PersistentClient(path=DB_PATH)
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}},
    )


def make_chunk_id(metadata: dict) -> str:
    return f"{metadata['source']}::p{metadata['page']}::c{metadata['chunk_index']}"


def add_chunks(chunks: list[Document], doc_type: str = "company", batch_size: int = 64) -> int:
    collection = get_collection()
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        texts = [chunk.text for chunk in batch]
        collection.upsert(
            ids=[make_chunk_id(chunk.metadata) for chunk in batch],
            documents=texts,
            embeddings=embed_texts(texts),
            metadatas=[{**chunk.metadata, "doc_type": doc_type} for chunk in batch],
        )
    return collection.count()