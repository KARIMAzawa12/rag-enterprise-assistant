import re
import unicodedata
from pathlib import Path

from src.retrieval.retriever import retrieve
from src.vectorstore.store import get_collection

TRACE: list[str] = []


def list_documents() -> list[str]:
    """Liste les noms des documents indexés dans la base."""
    metadatas = get_collection().get(include=["metadatas"])["metadatas"]
    names = sorted({meta["source"] for meta in metadatas})
    TRACE.append(f"📚 list_documents() → {len(names)} document(s)")
    return names


def search_documents(query: str, top_k: int = 5) -> list[dict]:
    """Recherche sémantique dans les documents. Retourne les extraits les plus
    pertinents avec leur source, leur page et leur score."""
    hits = retrieve(query, top_k=top_k)
    TRACE.append(f'🔍 search_documents("{query}")')
    return [
        {
            "source": hit["metadata"]["source"],
            "page": hit["metadata"]["page"],
            "score": hit["score"],
            "text": hit["text"],
        }
        for hit in hits
    ]


def read_page(source: str, page: int) -> str:
    """Retourne le texte complet d'une page d'un document (source = nom du fichier)."""
    result = get_collection().get(
        where={"$and": [{"source": {"$eq": source}}, {"page": {"$eq": page}}]},
        include=["documents", "metadatas"],
    )
    TRACE.append(f"📄 read_page({source}, {page})")
    if not result["ids"]:
        return "Page introuvable."
    ordered = sorted(
        zip(result["metadatas"], result["documents"]),
        key=lambda pair: pair[0]["chunk_index"],
    )
    return "\n".join(text for _, text in ordered)


def save_report(title: str, content: str) -> str:
    """Enregistre un rapport au format Markdown et retourne le chemin du fichier."""
    folder = Path("reports")
    folder.mkdir(exist_ok=True)
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_title)[:80] or "rapport"
    path = folder / f"{name}.md"
    path.write_text(f"# {title}\n\n{content}", encoding="utf-8")
    TRACE.append(f"💾 save_report → {path}")
    return str(path)