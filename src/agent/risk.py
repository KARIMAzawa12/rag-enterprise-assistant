from src.agent.verifier import EVIDENCE_VERDICTS

ERROR_VERDICT = "Erreur d'analyse"  # même valeur que dans auditor.py

# Pondération indicative par numéro d'exigence (1 = faible, 3 = élevée). À ajuster.
CRITICALITY = {
    1: 3, 7: 3, 8: 3, 9: 3, 13: 3,
    2: 2, 3: 2, 4: 2, 5: 2, 6: 2, 14: 2, 16: 2, 17: 2,
    10: 1, 11: 1, 12: 1, 15: 1,
}
DEFAULT_CRITICALITY = 2
SEVERITY = {"Non conforme": 3, "Partiel": 2, "Non documenté": 1}


def risk_level(score: int) -> str:
    if score >= 6:
        return "Élevé"
    if score >= 3:
        return "Moyen"
    if score >= 1:
        return "Faible"
    return "Aucun"


def needs_review(result: dict) -> bool:
    verdict = result.get("verdict")
    if verdict == ERROR_VERDICT:
        return True
    if verdict in EVIDENCE_VERDICTS:
        return result.get("verification", {}).get("status") != "verified"
    return False


def assess_risks(results: list[dict]) -> list[dict]:
    gaps = []
    for result in results:
        severity = SEVERITY.get(result.get("verdict"), 0)
        if severity == 0:
            continue
        criticality = CRITICALITY.get(result["id"], DEFAULT_CRITICALITY)
        score = criticality * severity
        gaps.append(
            {
                "id": result["id"],
                "title": result["title"],
                "verdict": result["verdict"],
                "criticality": criticality,
                "severity": severity,
                "score": score,
                "level": risk_level(score),
                "review": needs_review(result),
            }
        )
    return sorted(gaps, key=lambda gap: (-gap["score"], gap["id"]))