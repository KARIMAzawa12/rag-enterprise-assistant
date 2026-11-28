from src.agent.verifier import (
    normalize,
    quote_in_any,
    quote_in_text,
    verification_status,
    verify_evidence,
    verify_law_refs,
    verify_result,
)

COMPANY = [
    "Les données des clients sont conservées sans limitation de durée.",
    "En utilisant le site web, le client est réputé accepter la présente politique.",
]

LAW_HITS = [
    {"text": "Article 7 Droit d’accès La personne concernée a le droit d’obtenir...", "metadata": {"page": 7}},
    {"text": "Article23 Le responsable du traitement doit mettre en œuvre...", "metadata": {"page": 15}},
    {"text": "Article premier L’informatique est au service du citoyen...", "metadata": {"page": 2}},
]


def test_normalize():
    assert normalize("  L’Équipe   a  décidé ") == "l'equipe a decide"


def test_exact_quote_found():
    assert quote_in_text("Les données des clients sont conservées sans limitation de durée", COMPANY[0])


def test_quote_with_different_accents_and_apostrophes():
    assert quote_in_text("les donnees des clients sont conservees sans limitation de duree", COMPANY[0])


def test_invented_quote_rejected():
    assert not quote_in_text("Les données sont supprimées après trois ans", COMPANY[0])


def test_quote_wrapped_in_quotes():
    assert quote_in_text('"Les données des clients sont conservées"', COMPANY[0])


def test_ellipsis_fragments_in_order():
    assert quote_in_text("Les données des clients … sans limitation de durée", COMPANY[0])


def test_ellipsis_wrong_order_rejected():
    assert not quote_in_text("sans limitation de durée ... Les données des clients", COMPANY[0])


def test_short_quote_rejected():
    assert not quote_in_text("Oui", COMPANY[0])


def test_quote_must_come_from_a_single_excerpt():
    assert not quote_in_any("Les données des clients … réputé accepter", COMPANY)


def test_verify_evidence_splits_real_and_invented():
    out = verify_evidence(
        ["Les données des clients sont conservées", "Chiffrement AES-256 de toutes les données"],
        COMPANY,
    )
    assert len(out["verified"]) == 1
    assert len(out["unverified"]) == 1


def test_law_refs_verified():
    refs = ["Article 7 (page 7)", "Article 23 (page 15)", "Article premier (page 2)"]
    assert verify_law_refs(refs, LAW_HITS)["unverified"] == []


def test_law_refs_rejected():
    refs = ["Article 7 (page 9)", "Article 99 (page 7)", "Loi sur tout"]
    assert verify_law_refs(refs, LAW_HITS)["verified"] == []


def test_status_rules():
    good = {"verified": ["a quote long enough"], "unverified": []}
    mixed = {"verified": ["a quote long enough"], "unverified": ["invented"]}
    none = {"verified": [], "unverified": ["invented"]}
    ok_refs = {"verified": ["Article 7 (page 7)"], "unverified": []}
    bad_refs = {"verified": [], "unverified": ["Article 99 (page 7)"]}
    assert verification_status("Conforme", good, ok_refs) == "verified"
    assert verification_status("Partiel", mixed, ok_refs) == "partial"
    assert verification_status("Conforme", good, bad_refs) == "partial"
    assert verification_status("Non conforme", none, ok_refs) == "unsupported"
    assert verification_status("Non documenté", none, ok_refs) == "ok"
    assert verification_status("Erreur d'analyse", good, ok_refs) == "error"


def test_verify_result_end_to_end():
    result = {
        "verdict": "Non conforme",
        "evidence": ["Les données des clients sont conservées sans limitation de durée"],
        "law_refs": ["Article 7 (page 7)", "Article 99 (page 7)"],
    }
    out = verify_result(result, COMPANY, LAW_HITS)
    assert out["status"] == "partial"
    assert out["refs_unverified"] == ["Article 99 (page 7)"]
    assert out["evidence_unverified"] == []