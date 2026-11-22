import sys

from src.ingestion.loaders import load_document
from src.chunking.chunker import chunk_documents
from src.vectorstore.store import add_chunks

for path in sys.argv[1:]:
    chunks = chunk_documents(load_document(path))
    total = add_chunks(chunks)
    print(f"{path}: {len(chunks)} chunks (total in DB: {total})")