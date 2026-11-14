from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader
from docx import Document as DocxDocument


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
def load_docx(path: str) -> Document:
    file_path = Path(path)
    docx_file = DocxDocument(str(file_path))
    paragraphs = [p.text for p in docx_file.paragraphs if p.text.strip()]
    return Document(
        text="\n".join(paragraphs),
        metadata={"source": file_path.name, "page": 1},
    )

def load_document(path: str) -> list[Document]:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    extension = file_path.suffix.lower()
    if extension == ".pdf":
        return load_pdf(path)
    if extension == ".txt":
        return [load_txt(path)]
    if extension == ".docx":
        return [load_docx(path)]
    raise ValueError(f"Unsupported file type: '{extension}'")