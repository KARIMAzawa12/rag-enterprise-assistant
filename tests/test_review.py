import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from src.agent.graph import AgentTools, apply_review, build_graph


def res(id_, verdict):
    return {
        "id": id_, "title": f"E{id_}", "verdict": verdict,
        "justification": "", "verification": {"status": "verified"},
    }


class Fake:
    def __init__(self, audit_results, after_verdict="Conforme"):
        self.audit_results = audit_results
        self.after_verdict = after_verdict
        self.fix_calls = []
        self.index_calls = []
        self.reaudit_calls = []

    def tools(self):
        return AgentTools(self._audit, self._fix, self._index, self._reaudit)

    def _audit(self, source):
        return self.audit_results

    def _fix(self, to_fix, source):
        self.fix_calls.append([r["id"] for r in to_fix])
        return [
            {"id": r["id"], "title": r["title"], "verdict": r["verdict"],
             "clause_text": f"clause {r['id']}", "placeholders": 0, "flags": []}
            for r in to_fix
        ]

    def _index(self, source, fixes):
        self.index_calls.append([(f["id"], f["clause_text"]) for f in fixes])
        return f"{source}_amende"

    def _reaudit(self, ids, amended):
        self.reaudit_calls.append(list(ids))
        return {i: res(i, self.after_verdict) for i in ids}


AUDIT = [res(1, "Non conforme"), res(2, "Conforme"), res(3, "Partiel")]
AUDIT_3_GAPS = [res(1, "Non conforme"), res(3, "Partiel"), res(4, "Non documenté")]


def start(fake, thread="t", batch_size=2, max_iterations=2):
    graph = build_graph(
        fake.tools(), human_review=True, checkpointer=MemorySaver(),
        batch_size=batch_size, max_iterations=max_iterations,
    )
    config = {"configurable": {"thread_id": thread}}
    out = graph.invoke({"source": "doc.txt", "trace": []}, config)
    return graph, config, out


def approve(id_, text=None):
    decision = {"id": id_, "action": "approve"}
    if text:
        decision["clause_text"] = text
    return decision


def reject(id_):
    return {"id": id_, "action": "reject"}


def test_human_review_requires_a_checkpointer():
    with pytest.raises(ValueError):
        build_graph(Fake(AUDIT).tools(), human_review=True)


def test_graph_pauses_before_anything_is_indexed():
    fake = Fake(AUDIT)
    _, _, out = start(fake)
    payload = out["__interrupt__"][0].value
    assert payload["kind"] == "clause_review"
    assert [c["id"] for c in payload["clauses"]] == [1, 3]
    assert fake.index_calls == []
    assert fake.reaudit_calls == []


def test_approve_edit_and_reject():
    fake = Fake(AUDIT)
    graph, config, _ = start(fake)
    final = graph.invoke(Command(resume=[approve(1, "clause modifiée"), reject(3)]), config)
    assert fake.index_calls == [[(1, "clause modifiée")]]
    assert fake.reaudit_calls == [[1]]
    assert final["rejected"] == [3]
    verdicts = {r["id"]: r["verdict"] for r in final["results"]}
    assert verdicts == {1: "Conforme", 2: "Conforme", 3: "Partiel"}
    assert any("1 approuvée(s) (dont 1 modifiée(s)), 1 rejetée(s)" in line for line in final["trace"])


def test_rejecting_everything_ends_without_amending():
    fake = Fake(AUDIT)
    graph, config, _ = start(fake)
    final = graph.invoke(Command(resume=[reject(1), reject(3)]), config)
    assert fake.index_calls == []
    assert fake.reaudit_calls == []
    assert final["rejected"] == [1, 3]
    assert final["trace"][-1].startswith("terminé")


def test_missing_decision_counts_as_rejection():
    fake = Fake(AUDIT)
    graph, config, _ = start(fake)
    final = graph.invoke(Command(resume=[approve(1)]), config)
    assert final["rejected"] == [3]
    assert fake.index_calls == [[(1, "clause 1")]]


def test_rejected_requirement_is_not_proposed_again_and_approvals_accumulate():
    fake = Fake(AUDIT_3_GAPS)
    graph, config, _ = start(fake)
    second = graph.invoke(Command(resume=[approve(1), reject(3)]), config)
    payload = second["__interrupt__"][0].value
    assert payload["iteration"] == 2
    assert [c["id"] for c in payload["clauses"]] == [4]
    final = graph.invoke(Command(resume=[approve(4)]), config)
    assert fake.fix_calls == [[1, 3], [4]]
    assert fake.index_calls[1] == [(1, "clause 1"), (4, "clause 4")]
    assert final["rejected"] == [3]


def test_edit_with_placeholder_caps_the_reaudit_verdict():
    fake = Fake(AUDIT, after_verdict="Conforme")
    graph, config, _ = start(fake)
    final = graph.invoke(
        Command(resume=[approve(1, "Durée : [À COMPLÉTER : durée en années]."), reject(3)]), config
    )
    verdicts = {r["id"]: r["verdict"] for r in final["results"]}
    assert verdicts[1] == "Partiel"
    assert final["human_todo"] == [1]


def test_apply_review_normalizes_ids_and_ignores_garbage():
    pending = [{"id": 1, "clause_text": "a"}, {"id": 2, "clause_text": "b"}]
    approved, rejected, edited = apply_review(
        pending, [{"id": "1", "action": "approve"}, "bruit", {"action": "approve"}, None]
    )
    assert [f["id"] for f in approved] == [1]
    assert rejected == [2]
    assert edited == 0


def test_apply_review_without_decisions_rejects_everything():
    pending = [{"id": 1, "clause_text": "a"}]
    assert apply_review(pending, None) == ([], [1], 0)


def test_edit_recomputes_placeholders_and_marks_the_clause():
    pending = [{"id": 1, "clause_text": "a", "placeholders": 0, "flags": []}]
    approved, _, edited = apply_review(
        pending, [approve(1, "Nouvelle clause [À COMPLÉTER : nom du prestataire].")]
    )
    assert edited == 1
    assert approved[0]["placeholders"] == 1
    assert approved[0]["flags"] == ["modifiée par un humain"]