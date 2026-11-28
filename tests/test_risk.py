from src.agent.risk import assess_risks, needs_review, risk_level


def make(id_, verdict, status="verified"):
    return {
        "id": id_,
        "title": f"Exigence {id_}",
        "verdict": verdict,
        "verification": {"status": status},
    }


def test_conforme_is_not_a_gap():
    assert assess_risks([make(1, "Conforme")]) == []


def test_gaps_sorted_by_score_then_id():
    results = [make(10, "Partiel"), make(1, "Non conforme"), make(4, "Non documenté")]
    assert [gap["id"] for gap in assess_risks(results)] == [1, 4, 10]


def test_score_and_level():
    gap = assess_risks([make(1, "Non conforme")])[0]
    assert (gap["score"], gap["level"]) == (9, "Élevé")


def test_unknown_requirement_uses_default_criticality():
    gap = assess_risks([make(99, "Non conforme")])[0]
    assert gap["criticality"] == 2
    assert gap["score"] == 6


def test_risk_level_thresholds():
    levels = [risk_level(score) for score in (0, 1, 2, 3, 5, 6, 9)]
    assert levels == ["Aucun", "Faible", "Faible", "Moyen", "Moyen", "Élevé", "Élevé"]


def test_error_verdict_is_not_a_gap_but_needs_review():
    result = make(1, "Erreur d'analyse", "error")
    assert assess_risks([result]) == []
    assert needs_review(result)


def test_needs_review_rules():
    assert not needs_review(make(1, "Conforme", "verified"))
    assert needs_review(make(1, "Conforme", "unsupported"))
    assert needs_review(make(1, "Partiel", "partial"))
    assert not needs_review(make(1, "Non documenté", "ok"))