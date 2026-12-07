from langgraph.checkpoint.memory import MemorySaver

from run_agent import run_session
from src.agent.graph import AgentTools, build_graph


def res(id_, verdict):
    return {
        "id": id_, "title": f"E{id_}", "verdict": verdict,
        "justification": "", "verification": {"status": "verified"},
    }


def make_tools():
    audit = [res(1, "Non conforme"), res(2, "Conforme"), res(3, "Partiel")]

    def fix(to_fix, source):
        return [
            {"id": r["id"], "title": r["title"], "verdict": r["verdict"],
             "clause_text": f"clause {r['id']}", "placeholders": 0, "flags": []}
            for r in to_fix
        ]

    return AgentTools(
        audit=lambda source: audit,
        fix=fix,
        index_amended=lambda source, fixes: f"{source}_amende",
        reaudit=lambda ids, amended: {i: res(i, "Conforme") for i in ids},
    )


def test_session_with_human_review_applies_the_decisions():
    graph = build_graph(make_tools(), human_review=True, checkpointer=MemorySaver(), batch_size=2)

    def ask(clauses):
        return [
            {"id": c["id"], "action": "approve" if c["id"] == 1 else "reject"} for c in clauses
        ]

    state = run_session(graph, "doc.txt", ask)
    assert [fix["id"] for fix in state["fixes"]] == [1]
    changes = {row["id"]: row["change"] for row in state["summary"]}
    assert changes == {1: "amélioré", 2: "inchangé", 3: "inchangé"}


def test_session_without_review_never_asks():
    graph = build_graph(make_tools(), batch_size=2)

    def ask(clauses):
        raise AssertionError("ask must not be called without human review")

    state = run_session(graph, "doc.txt", ask)
    assert [fix["id"] for fix in state["fixes"]] == [1, 3]