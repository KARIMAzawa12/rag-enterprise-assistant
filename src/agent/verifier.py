import re
import unicodedata

EVIDENCE_VERDICTS = {"Conforme", "Partiel", "Non conforme"}
MIN_FRAGMENT_LENGTH = 10
ELLIPSIS = re.compile(r"\.{3}|…")

_REPLACEMENTS = str.maketrans(
    {
        "’": "'",
        "‘": "'",
        "`": "'",
        "“": '"',
        "”": '"',
        "«": '"',
        "»": '"',
        "œ": "oe",
        "Œ": "oe",
        "æ": "ae",
        "\u00a0": " ",
    }
)
_REF = re.compile(r"article\s*(premier|\d+)(?:.*?page\s*(\d+))?", re.IGNORECASE | re.DOTALL)


def normalize(text: str) -> str:
    text = text.translate(_REPLACEMENTS).lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip()


def _words(text: str) -> str:
    return re.sub(r"[\W_]+", " ", normalize(text)).strip()


def quote_in_text(quote: str, text: str) -> bool:
    haystack = f" {_words(text)} "
    fragments = [_words(part) for part in ELLIPSIS.split(quote)]
    fragments = [fragment for fragment in fragments if len(fragment) >= MIN_FRAGMENT_LENGTH]
    if not fragments:
        return False
    position = 0
    for fragment in fragments:
        needle = f" {fragment} "
        found = haystack.find(needle, position)
        if found == -1:
            return False
        position = found + len(needle) - 1
    return True


def quote_in_any(quote: str, texts: list[str]) -> bool:
    return any(quote_in_text(quote, text) for text in texts)


def verify_evidence(evidence: list[str], texts: list[str]) -> dict:
    verified, unverified = [], []
    for quote in evidence:
        (verified if quote_in_any(quote, texts) else unverified).append(quote)
    return {"verified": verified, "unverified": unverified}


def _article_pattern(number: str) -> re.Pattern:
    body = r"(?:premier|1)" if number in ("1", "premier") else re.escape(number)
    return re.compile(rf"\barticle\s*{body}\b")


def verify_law_refs(law_refs: list[str], law_hits: list[dict]) -> dict:
    prepared = [(normalize(hit["text"]), hit["metadata"].get("page")) for hit in law_hits]
    verified, unverified = [], []
    for ref in law_refs:
        match = _REF.search(normalize(ref))
        if not match:
            unverified.append(ref)
            continue
        number = match.group(1)
        page = int(match.group(2)) if match.group(2) else None
        pattern = _article_pattern(number)
        found = any(
            pattern.search(text) and (page is None or hit_page == page)
            for text, hit_page in prepared
        )
        (verified if found else unverified).append(ref)
    return {"verified": verified, "unverified": unverified}


def verification_status(verdict: str, evidence: dict, refs: dict) -> str:
    if verdict == "Non documenté":
        return "ok"
    if verdict not in EVIDENCE_VERDICTS:
        return "error"
    if not evidence["verified"]:
        return "unsupported"
    if evidence["unverified"] or refs["unverified"]:
        return "partial"
    return "verified"


def verify_result(result: dict, company_texts: list[str], law_hits: list[dict]) -> dict:
    evidence = verify_evidence(result.get("evidence", []), company_texts)
    refs = verify_law_refs(result.get("law_refs", []), law_hits)
    return {
        "status": verification_status(result.get("verdict", ""), evidence, refs),
        "evidence_verified": evidence["verified"],
        "evidence_unverified": evidence["unverified"],
        "refs_verified": refs["verified"],
        "refs_unverified": refs["unverified"],
    }