import json
import os
import re

from google import genai
from google.genai import errors, types

from src.agent.checklist import CHECKLIST
from src.agent.tools import save_report
from src.agent.verifier import verify_result
from src.generation.generator import generate_with_fallback
from src.retrieval.retriever import build_where, retrieve
from src.vectorstore.store import get_collection

DISCLAIMER = (
    "> ⚠️ Outil d'aide à la vérification : ne remplace pas un avis juridique. "
    "Chaque verdict doit être validé par un humain à partir des preuves citées."
)

VERDICTS = ["Conforme", "Partiel", "Non conforme", "Non documenté"]
ERROR_VERDICT = "Erreur d'analyse"
_EMPTY = {
    "verdict": ERROR_VERDICT,
    "justification": "",
    "law_refs": [],
    "evidence": [],
    "recommendation": "",
}

AUDIT_PROMPT = """Tu es un auditeur de conformité à la loi marocaine 09-08.
On te donne une exigence, des extraits de la LOI (notés L1, L2...) et des extraits de la
POLITIQUE de l'entreprise (notés E1, E2...). Évalue si la politique satisfait l'exigence,
en t'appuyant UNIQUEMENT sur ces extraits.
Réponds uniquement avec un objet JSON de la forme :
{"verdict": "Conforme|Partiel|Non conforme|Non documenté",
 "justification": "...", "law_refs": ["Article N (page P)"],
 "evidence": ["citation exacte de la politique"], "recommendation": "..."}
Règles :
- Si aucun extrait de la politique ne traite l'exigence, le verdict est "Non documenté"
  et evidence est une liste vide.
- Dans law_refs, n'indique que des articles dont le numéro apparaît dans les extraits de la loi,
  avec leur page.
- justification : 2 phrases maximum. recommendation : 1 phrase."""


def _block(prefix: str, hits: list[dict]) -> str:
    return "\n\n".join(
        f"[{prefix}{number}] (page {hit['metadata']['page']})\n{hit['text']}"
        for number, hit in enumerate(hits, start=1)
    )


def _parse(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return {**_EMPTY, "justification": text[:300]}
    if not isinstance(data, dict):
        return {**_EMPTY, "justification": text[:300]}
    result = {**_EMPTY, **data}
    if result["verdict"] not in VERDICTS:
        result["verdict"] = ERROR_VERDICT
    return result


def _models() -> list[str]:
    names = (os.getenv("GEMINI_MODEL", "gemini-3.8-flash"), os.getenv("GEMINI_FALLBACK_MODEL"))
    return [name for name in names if name]


def _as_str_list(value) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return []


def audit_requirement(
    client,
    models: list[str],
    item: dict,
    company_source: str | None = None,
    company_doc_type: str = "company",
) -> dict:
    law_hits = retrieve(item["law_query"], top_k=4, doc_type="law")
    company_hits = retrieve(
        item["company_query"], top_k=3, doc_type=company_doc_type, source=company_source
    )
    contents = (
        f"Exigence : {item['title']}\n\n"
        f"EXTRAITS DE LA LOI :\n{_block('L', law_hits)}\n\n"
        f"EXTRAITS DE LA POLITIQUE DE L'ENTREPRISE :\n{_block('E', company_hits)}"
    )
    config = types.GenerateContentConfig(
        system_instruction=AUDIT_PROMPT,
        max_output_tokens=4096,
        response_mime_type="application/json",
    )
    try:
        response = generate_with_fallback(client, models, contents, config)
        result = _parse(response.text or "")
    except errors.APIError:
        result = {**_EMPTY, "justification": "Service indisponible pour cette exigence."}
    result["id"] = item["id"]
    result["title"] = item["title"]
    for key in ("evidence", "law_refs"):
        result[key] = _as_str_list(result.get(key))
    result["verification"] = verify_result(
        result, [hit["text"] for hit in company_hits], law_hits
    )
    return result


def audit_company(
    progress=None,
    company_source: str | None = None,
    company_doc_type: str = "company",
) -> list[dict]:
    collection = get_collection()
    if not collection.get(where={"doc_type": "law"}, limit=1)["ids"]:
        raise ValueError("Aucun document indexé avec doc_type='law'.")
    company_where = build_where(company_doc_type, company_source)
    if not collection.get(where=company_where, limit=1)["ids"]:
        target = (
            f"source='{company_source}'"
            if company_source
            else f"doc_type='{company_doc_type}'"
        )
        raise ValueError(f"Aucun document indexé avec {target}.")
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    models = _models()
    results = []
    for index, item in enumerate(CHECKLIST, start=1):
        if progress:
            progress(index, len(CHECKLIST), item["title"])
        results.append(
            audit_requirement(client, models, item, company_source, company_doc_type)
        )
    return results


def build_report(results: list[dict], company_name: str) -> str:
    lines = [
        DISCLAIMER,
        "",
        f"**Entreprise auditée :** {company_name}",
        "",
        "## Synthèse",
        "",
        "| Verdict | Nombre |",
        "|---|---|",
    ]
    for verdict in VERDICTS + [ERROR_VERDICT]:
        count = sum(1 for r in results if r["verdict"] == verdict)
        if count:
            lines.append(f"| {verdict} | {count} |")
    lines += ["", "## Détail par exigence", ""]
    for r in results:
        lines += [
            f"### {r['id']}. {r['title']} : {r['verdict']}",
            "",
            f"**Justification :** {r['justification']}",
            "",
            "**Références légales :** " + (", ".join(r["law_refs"]) or "aucune"),
            "",
            "**Preuves dans le document de l'entreprise :**",
        ]
        lines += [f"- « {quote} »" for quote in r["evidence"]] or ["- aucune"]
        lines += ["", f"**Recommandation :** {r['recommendation']}", ""]
    return "\n".join(lines)


def write_report(results: list[dict], company_name: str) -> str:
    return save_report(
        f"Audit de conformité Loi 09-08 - {company_name}",
        build_report(results, company_name),
    )