from src.agent.report_docx import build_docx
from pathlib import Path

import streamlit as st

from src.agent.auditor import audit_company, build_report, write_report
from src.chunking.chunker import chunk_documents
from src.ingestion.loaders import load_document
from src.vectorstore.store import add_chunks, get_collection

RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

ICONS = {"Conforme": "🟢", "Partiel": "🟠", "Non conforme": "🔴", "Non documenté": "⚪"}

st.set_page_config(page_title="Compliance Agent - Loi 09-08", page_icon="⚖️")
st.title("⚖️ Compliance Agent : Loi 09-08")
st.warning(
    "Outil d'aide à la vérification : ne remplace pas un avis juridique. "
    "Chaque verdict doit être validé à partir des preuves citées."
)


def sources_by_type(doc_type: str) -> list[str]:
    result = get_collection().get(where={"doc_type": doc_type}, include=["metadatas"])
    return sorted({meta["source"] for meta in result["metadatas"]})


st.subheader("1. Document de l'entreprise")
uploaded = st.file_uploader("Politique de confidentialité, procédure...", type=["pdf", "docx", "txt"])
if st.button("Indexer ce document") and uploaded:
    path = RAW_DIR / uploaded.name
    path.write_bytes(uploaded.getbuffer())
    with st.spinner(f"Indexation de {uploaded.name}..."):
        try:
            chunks = chunk_documents(load_document(str(path)))
            add_chunks(chunks, doc_type="company")
            st.success(f"{uploaded.name} : {len(chunks)} extraits indexés")
        except Exception as error:
            st.error(f"{uploaded.name} : {error}")

law_sources = sources_by_type("law")
company_sources = sources_by_type("company")
st.write("**Loi de référence :** " + (", ".join(law_sources) or "aucune (indexe la Loi 09-08)"))
st.write("**Documents de l'entreprise :** " + (", ".join(company_sources) or "aucun"))

st.subheader("2. Audit")
company_name = st.text_input("Nom de l'entreprise auditée", value="Atlas Services (document fictif)")

if st.button("Lancer l'audit", type="primary"):
    bar = st.progress(0.0, text="Démarrage...")

    def on_progress(index: int, total: int, title: str) -> None:
        bar.progress((index - 1) / total, text=f"[{index}/{total}] {title}")

    try:
        results = audit_company(progress=on_progress)
        bar.progress(1.0, text="Audit terminé")
        st.session_state.audit_results = results
        st.session_state.audit_company = company_name
        st.session_state.audit_path = write_report(results, company_name)
    except ValueError as error:
        st.error(str(error))

results = st.session_state.get("audit_results")
if results:
    st.subheader("3. Résultats")
    verdicts = list(ICONS) + ["Erreur d'analyse"]
    columns = st.columns(len(verdicts))
    for column, verdict in zip(columns, verdicts):
        column.metric(verdict, sum(1 for r in results if r["verdict"] == verdict))

    st.dataframe(
        [
            {
                "Exigence": r["title"],
                "Verdict": f"{ICONS.get(r['verdict'], '⚠️')} {r['verdict']}",
                "Références": ", ".join(r["law_refs"]),
            }
            for r in results
        ],
        use_container_width=True,
    )

    for r in results:
        with st.expander(f"{ICONS.get(r['verdict'], '⚠️')} {r['id']}. {r['title']}"):
            st.write(r["justification"])
            st.markdown("**Preuves dans le document :**")
            for quote in r["evidence"] or ["aucune"]:
                st.markdown(f"> {quote}")
            st.markdown("**Recommandation :** " + r["recommendation"])

    st.download_button(
        "Télécharger le rapport (Word)",
        data=build_docx(results, st.session_state.audit_company),
        file_name="rapport_audit.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        key="download_compliance_report",
    )
    st.caption(f"Rapport aussi enregistré dans : {st.session_state.audit_path}")