from src.agent.amend import build_amended_text, compare_results, find_flags


def result(id_, verdict, status="verified"):
    return {"id": id_, "title": f"E{id_}", "verdict": verdict, "verification": {"status": status}}


def test_unsourced_number_is_flagged():
    flags = find_flags("Les données sont conservées 5 ans.", ["délai de dix jours"])
    assert any("5" in flag for flag in flags)


def test_number_found_in_sources_is_ok():
    assert find_flags("Réponse sous 10 jours.", ["délai de 10 jours"]) == []


def test_digits_inside_placeholder_are_ignored():
    assert find_flags("Durée : [À COMPLÉTER : nombre d'années, ex. 3].", []) == []


def test_article_citation_is_flagged():
    assert "cite un numéro d'article" in find_flags("Conformément à l'article 7, ...", [])


def test_amended_text_keeps_original_and_numbers_clauses():
    fixes = [
        {"id": 3, "title": "Durée de conservation", "clause_text": "Conservation : [À COMPLÉTER : durée]."},
        {"id": 5, "title": "Rectification", "clause_text": ""},
    ]
    text = build_amended_text("Article 1 Données\nTexte.", fixes)
    assert text.startswith("Article 1 Données")
    assert "Article 103 Durée de conservation" in text
    assert "Article 105" not in text


def test_compare_detects_improvement_regression_and_untouched():
    before = [result(1, "Non conforme"), result(2, "Conforme"), result(3, "Partiel"), result(4, "Partiel")]
    after = {1: result(1, "Conforme"), 3: result(3, "Non conforme"), 4: result(4, "Partiel")}
    changes = {row["id"]: row["change"] for row in compare_results(before, after)}
    assert changes == {1: "amélioré", 2: "inchangé", 3: "dégradé", 4: "inchangé"}


def test_compare_flags_analysis_error():
    before = [result(1, "Non conforme")]
    after = {1: result(1, "Erreur d'analyse", "error")}
    assert compare_results(before, after)[0]["change"] == "erreur d'analyse"

def test_reference_to_the_companys_own_article_is_not_flagged():
    flags = find_flags("L'article 2 de la politique actuelle est remplacé.", ["Article 2 Consentement"])
    assert flags == []


def test_law_article_citation_is_still_flagged():
    flags = find_flags("Conformément à l'article 7 de la loi, ...", ["Article 7 Droit d'accès"])
    assert "cite un numéro d'article" in flags