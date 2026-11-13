from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader


@dataclass
class Document:
    text: str
    metadata: dict = field(default_factory=dict)


def load_txt(path: str) -> Document:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    return Document(
        text=text,
        metadata={"source": file_path.name, "page": 1},
    )


def load_pdf(path: str) -> list[Document]:
    file_path = Path(path)
    reader = PdfReader(file_path)
    documents = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        documents.append(
            Document(
                text=text,
                metadata={"source": file_path.name, "page": page_number},
            )
        )
    return documents