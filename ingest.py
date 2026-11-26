import sys

from src.chunking.chunker import chunk_documents
from src.ingestion.loaders import load_document
from src.vectorstore.store import add_chunks

if len(sys.argv) < 3 or sys.argv[1] not in ("law", "company"):
    sys.exit("Usage : python ingest.py <law|company> <fichier> [fichier...]")

doc_type, paths = sys.argv[1], sys.argv[2:]
for path in paths:
    chunks = chunk_documents(load_document(path))
    total = add_chunks(chunks, doc_type=doc_type)
    print(f"{path} [{doc_type}] : {len(chunks)} chunks (total en base : {total})")