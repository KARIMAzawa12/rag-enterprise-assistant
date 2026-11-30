import json
import os
import re
from pathlib import Path

from google import genai
from google.genai import errors, types

from src.agent.amend import FIXABLE, PLACEHOLDER, build_amended_text, find_flags
from src.agent.auditor import _block, _models, audit_requirement
from src.agent.checklist import CHECKLIST
from src.agent.risk import assess_risks
from src.chunking.chunker import chunk_documents
from src.generation.generator import generate_with_fallback
from src.ingestion.loaders import load_document
from src.retrieval.retriever import retrieve
from src.vectorstore.store import add_chunks, get_collection

RAW_DIR = Path("data/raw")
AMENDED_DIR = Path("data/amended")

FIX_PROMPT = """Tu es juriste en protection des données (loi marocaine 09-08).
On te donne une exigence, le constat d'audit, des extraits de la LOI (L1, L2...) et des
extraits de la politique actuelle de l'entreprise (E1, E2...).
Rédige une clause en français, à ajouter à la politique, qui satisfait l'exigence.
Réponds uniquement avec un objet JSON : {"clause_text": "..."}
Règles :
- N'invente jamais un fait propre à l'entreprise (durée précise, numéro de récépissé CNDP,
  nom du prestataire, mesure technique non mentionnée). Écris à la place un champ qui
  nomme précisément l'information manquante, par exemple [À COMPLÉTER : durée de
  conservation en années] ou [À COMPLÉTER : nom du prestataire d'hébergement].
- Ne cite aucun numéro d'article.
- 3 phrases maximum, style contractuel, à l'indicatif.
- Si une disposition actuelle est contraire à la loi, la clause la remplace explicitement."""


def _parse_fix(text: str) -> dict | None:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not str(data.get("clause_text", "")).strip():
        return None
    return {"clause_text": str(data["clause_text"]).strip()}


def propose_fix(client, models: list[str], result: dict, company_source: str | None) -> dict:
    item = next(c for c in CHECKLIST if c["id"] == result["id"])
    law_hits = retrieve(item["law_query"], top_k=4, doc_type="law")
    company_hits = retrieve(
        item["company_query"], top_k=2, doc_type="company", source=company_source
    )
    contents = (
        f"Exigence : {item['title']}\n"
        f"Constat d'audit : {result['verdict']}. {result['justification']}\n\n"
        f"EXTRAITS DE LA LOI :\n{_block('L', law_hits)}\n\n"
        f"EXTRAITS DE LA POLITIQUE ACTUELLE :\n{_block('E', company_hits)}"
    )
    config = types.GenerateContentConfig(
        system_instruction=FIX_PROMPT,
        max_output_tokens=2048,
        response_mime_type="application/json",
    )
    fix = {
        "id": result["id"], "title": result["title"], "verdict": result["verdict"],
        "clause_text": "", "placeholders": 0, "flags": [],
    }
    try:
        response = generate_with_fallback(client, models, contents, config)
        parsed = _parse_fix(response.text or "")
    except errors.APIError:
        parsed = None
    if parsed is None:
        fix["flags"] = ["génération échouée"]
        return fix
    clause = parsed["clause_text"]
    fix["clause_text"] = clause
    fix["placeholders"] = len(PLACEHOLDER.findall(clause))
    fix["flags"] = find_flags(clause, [hit["text"] for hit in law_hits + company_hits])
    return fix


def propose_fixes(results, company_source, progress=None, limit=None) -> list[dict]:
    order = {gap["id"]: position for position, gap in enumerate(assess_risks(results))}
    targets = sorted(
        (r for r in results if r["verdict"] in FIXABLE), key=lambda r: order.get(r["id"], 99)
    )
    if limit:
        targets = targets[:limit]
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    models = _models()
    fixes = []
    for index, result in enumerate(targets, start=1):
        if progress:
            progress(index, len(targets), result["title"])
        fixes.append(propose_fix(client, models, result, company_source))
    return fixes


def index_amended(company_source: str, fixes: list[dict]) -> str:
    original = "\n".join(doc.text for doc in load_document(str(RAW_DIR / company_source)))
    amended_name = f"{Path(company_source).stem}_amende.txt"
    path = AMENDED_DIR / amended_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_amended_text(original, fixes), encoding="utf-8")
    get_collection().delete(where={"source": amended_name})
    add_chunks(chunk_documents(load_document(str(path))), doc_type="amended")
    return amended_name


def reaudit(requirement_ids, amended_source: str, progress=None) -> dict:
    items = [c for c in CHECKLIST if c["id"] in set(requirement_ids)]
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    models = _models()
    after = {}
    for index, item in enumerate(items, start=1):
        if progress:
            progress(index, len(items), item["title"])
        after[item["id"]] = audit_requirement(client, models, item, amended_source, "amended")
    return after