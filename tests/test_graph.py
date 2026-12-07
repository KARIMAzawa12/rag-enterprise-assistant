from src.agent.graph import (
    AgentTools,
    build_graph,
    cap_for_placeholders,
    merge_by_id,
    select_targets,
)


def res(id_, verdict):
    return {
        "id": id_, "title": f"E{id_}", "verdict": verdict,
        "justification": "", "verification": {"status": "verified"},
    }


class FakeTools:
    def __init__(self, audit_results, after_verdict, placeholders=0, clause=True):
        self.audit_results = audit_results
        self.after_verdict = after_verdict
        self.placeholders = placeholders
        self.clause = clause
        self.fix_calls = []
        self.reaudit_calls = []

    def tools(self):
        return AgentTools(self._audit, self._fix, self._index, self._reaudit)

    def _audit(self, source):
        return self.audit_results

    def _fix(self, to_fix, source):
        self.fix_calls.append([r["id"] for r in to_fix])
        return [
            {"id": r["id"], "title": r["title"], "verdict": r["verdict"],
             "clause_text": f"clause {r['id']}" if self.clause else "",
             "placeholders": self.placeholders, "flags": []}
            for r in to_fix
        ]

    def _index(self, source, fixes):
        return f"{source}_amende"

    def _reaudit(self, ids, amended):
        self.reaudit_calls.append(list(ids))
        return {i: res(i, self.after_verdict) for i in ids}


def run(fake, max_iterations=2, batch_size=2):
    graph = build_graph(fake.tools(), max_iterations=max_iterations, batch_size=batch_size)
    return graph.invoke({"source": "doc.txt", "trace": []})


AUDIT = [res(1, "Non conforme"), res(2, "Conforme"), res(3, "Partiel")]


def test_happy_path_one_iteration():
    fake = FakeTools(AUDIT, "Conforme")
    final = run(fake)
    assert fake.fix_calls == [[1, 3]]
    assert final["iteration"] == 1
    assert all(r["verdict"] == "Conforme" for r in final["results"])
    changes = {row["id"]: row["change"] for row in final["summary"]}
    assert changes == {1: "amélioré", 2: "inchangé", 3: "amélioré"}
    assert final["human_todo"] == []


def test_placeholders_cap_conforme_and_stop_the_loop():
    fake = FakeTools(AUDIT, "Conforme", placeholders=1)
    final = run(fake)
    verdicts = {r["id"]: r["verdict"] for r in final["results"]}
    assert verdicts == {1: "Partiel", 2: "Conforme", 3: "Partiel"}
    assert final["human_todo"] == [1, 3]
    assert len(fake.fix_calls) == 1


def test_iteration_cap_stops_the_loop():
    fake = FakeTools(AUDIT, "Non conforme")
    final = run(fake, max_iterations=2)
    assert fake.fix_calls == [[1, 3], [1, 3]]
    assert final["iteration"] == 2


def test_no_gaps_means_no_fix():
    fake = FakeTools([res(1, "Conforme")], "Conforme")
    final = run(fake)
    assert fake.fix_calls == []
    assert fake.reaudit_calls == []
    assert final["summary"][0]["change"] == "inchangé"


def test_no_clause_generated_skips_reaudit():
    fake = FakeTools(AUDIT, "Conforme", clause=False)
    run(fake)
    assert len(fake.fix_calls) == 1
    assert fake.reaudit_calls == []


def test_reaudit_error_keeps_previous_verdict():
    fake = FakeTools(AUDIT, "Erreur d'analyse")
    final = run(fake)
    verdicts = {r["id"]: r["verdict"] for r in final["results"]}
    assert verdicts == {1: "Non conforme", 2: "Conforme", 3: "Partiel"}
    assert any("erreur" in line for line in final["trace"])


def test_trace_is_ordered_and_complete():
    final = run(FakeTools(AUDIT, "Conforme"))
    trace = final["trace"]
    assert "exigences auditées" in trace[0]
    assert trace[-1].startswith("terminé")
    assert any("itération 1" in line for line in trace)
    assert any("re-audit #1" in line for line in trace)


def test_merge_by_id_replaces_and_sorts():
    merged = merge_by_id([res(3, "Partiel"), res(1, "Non conforme")], [res(3, "Conforme")])
    assert [r["id"] for r in merged] == [1, 3]
    assert merged[1]["verdict"] == "Conforme"


def test_select_targets_skips_human_and_respects_batch():
    results = [res(1, "Non conforme"), res(3, "Partiel"), res(4, "Non documenté")]
    assert select_targets(results, [1], 4) == [3, 4] or select_targets(results, [1], 4) == [4, 3]
    assert len(select_targets(results, [], 2)) == 2


def test_cap_for_placeholders():
    after = {1: res(1, "Conforme"), 2: res(2, "Non conforme")}
    fixes = [{"id": 1, "placeholders": 1}, {"id": 2, "placeholders": 0}]
    capped, human = cap_for_placeholders(after, fixes)
    assert capped[1]["verdict"] == "Partiel" and capped[1]["capped"] is True
    assert capped[2]["verdict"] == "Non conforme"
    assert human == [1]