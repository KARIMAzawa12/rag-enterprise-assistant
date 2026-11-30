import re

FIXABLE = {"Non conforme", "Partiel", "Non documenté"}
RANK = {"Non conforme": 0, "Non documenté": 1, "Partiel": 2, "Conforme": 3}
ARTICLE_OFFSET = 100

PLACEHOLDER = re.compile(r"\[\s*[AÀ]\s+COMPL[ÉE]TER[^\]]*\]", re.IGNORECASE)
NUMBER = re.compile(r"\d+")
ARTICLE_CITATION = re.compile(
    r"\barticle\s*\d+\b(?!\s+de\s+la\s+(?:pr[ée]sente\s+)?politique)", re.IGNORECASE
)

def find_flags(clause: str, source_texts: list[str]) -> list[str]:
    visible = PLACEHOLDER.sub("", clause)
    flags = []
    if ARTICLE_CITATION.search(visible):
        flags.append("cite un numéro d'article")
    known = set(NUMBER.findall(" ".join(source_texts)))
    unsourced = sorted({n for n in NUMBER.findall(visible) if n not in known})
    if unsourced:
        flags.append("chiffres non sourcés : " + ", ".join(unsourced))
    return flags


def build_amended_text(original_text: str, fixes: list[dict]) -> str:
    lines = [original_text.strip()]
    for fix in fixes:
        if fix.get("clause_text"):
            number = ARTICLE_OFFSET + fix["id"]
            lines += [
                "",
                f"Article {number} {fix['title']} (avenant : prévaut sur toute disposition contraire)",
                fix["clause_text"],
            ]
    return "\n".join(lines) + "\n"


def compare_results(before: list[dict], after: dict) -> list[dict]:
    rows = []
    for result in before:
        new = after.get(result["id"])
        if new is None:
            rows.append(
                {"id": result["id"], "title": result["title"], "before": result["verdict"],
                 "after": result["verdict"], "change": "inchangé", "status": None}
            )
            continue
        if new["verdict"] not in RANK:
            change = "erreur d'analyse"
        else:
            delta = RANK[new["verdict"]] - RANK.get(result["verdict"], -1)
            change = "amélioré" if delta > 0 else "dégradé" if delta < 0 else "inchangé"
        rows.append(
            {"id": result["id"], "title": result["title"], "before": result["verdict"],
             "after": new["verdict"], "change": change,
             "status": new.get("verification", {}).get("status")}
        )
    return rows