from pathlib import Path

import streamlit as st
from google.genai import errors

from src.chunking.chunker import chunk_documents
from src.generation.generator import generate_answer
from src.ingestion.loaders import load_document
from src.vectorstore.store import add_chunks, get_collection

RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title="RAG Enterprise Assistant", page_icon="📚")
st.title("📚 RAG Enterprise Assistant")


def indexed_sources() -> list[str]:
    metadatas = get_collection().get(include=["metadatas"])["metadatas"]
    return sorted({meta["source"] for meta in metadatas})


def show_sources(sources: list[dict]) -> None:
    with st.expander("Sources"):
        for number, hit in enumerate(sources, start=1):
            meta = hit["metadata"]
            st.markdown(
                f"**[{number}] {meta['source']} (page {meta['page']})** "
                f"- similarité {hit['score']}"
            )
            st.caption(hit["text"])


with st.sidebar:
    st.header("Documents")
    uploaded_files = st.file_uploader(
        "PDF, DOCX ou TXT", type=["pdf", "docx", "txt"], accept_multiple_files=True
    )
    if st.button("Indexer les documents") and uploaded_files:
        for uploaded in uploaded_files:
            path = RAW_DIR / uploaded.name
            path.write_bytes(uploaded.getbuffer())
            with st.spinner(f"Indexation de {uploaded.name}..."):
                try:
                    chunks = chunk_documents(load_document(str(path)))
                    add_chunks(chunks)
                    st.success(f"{uploaded.name} : {len(chunks)} extraits")
                except Exception as error:
                    st.error(f"{uploaded.name} : {error}")
    sources = indexed_sources()
    st.markdown("**Documents indexés :**")
    for name in sources:
        st.write(f"- {name}")
    top_k = st.slider("Extraits utilisés (top-k)", 3, 10, 6)

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("sources"):
            show_sources(message["sources"])

question = st.chat_input("Pose une question sur tes documents...")
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        if not sources:
            st.info("Indexe d'abord au moins un document.")
        else:
            try:
                with st.spinner("Recherche et génération..."):
                    result = generate_answer(question, top_k=top_k)
                st.markdown(result["answer"])
                show_sources(result["sources"])
                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "content": result["answer"],
                        "sources": result["sources"],
                    }
                )
            except errors.APIError:
                st.error("Service momentanément surchargé, réessaie dans un instant.")