import re

from src.chunking.cleaning import clean_text
from src.ingestion.loaders import Document

ARTICLE_START = re.compile(r"(?=\bArticle\s*(?:\d+|premier)\b)")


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


def split_by_articles(text: str) -> list[str]:
    sections = [s.strip() for s in ARTICLE_START.split(text)]
    return [s for s in sections if s]


def chunk_documents(
    documents: list[Document], chunk_size: int = 800, overlap: int = 150
) -> list[Document]:
    chunks = []
    for doc in documents:
        index = 0
        for section in split_by_articles(clean_text(doc.text)):
            for piece in chunk_text(section, chunk_size, overlap):
                chunks.append(
                    Document(text=piece, metadata={**doc.metadata, "chunk_index": index})
                )
                index += 1
    return chunks