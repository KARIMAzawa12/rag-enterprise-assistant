from src.chunking.cleaning import clean_text
from src.ingestion.loaders import Document


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")
    chunks = []
    start = 0
    while start < len(text):
        piece = text[start:start + chunk_size].strip()
        if piece:
            chunks.append(piece)
        start += chunk_size - overlap
    return chunks


def chunk_documents(
    documents: list[Document], chunk_size: int = 800, overlap: int = 150
) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = chunk_text(clean_text(doc.text), chunk_size, overlap)
        for index, piece in enumerate(pieces):
            chunks.append(
                Document(text=piece, metadata={**doc.metadata, "chunk_index": index})
            )
    return chunks