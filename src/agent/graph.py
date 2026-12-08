import operator
from dataclasses import dataclass
from typing import Annotated, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from src.agent.amend import PLACEHOLDER, compare_results
from src.agent.risk import assess_risks

ERROR_VERDICT = "Erreur d'analyse"


class AgentState(TypedDict, total=False):
    source: str
    iteration: int
    results: list[dict]
    baseline: list[dict]
    fixes: list[dict]
    approved_fixes: list[dict]
    rejected: list[int]
    targets: list[int]
    fixed_now: list[int]
    human_todo: list[int]
    amended_source: str
    summary: list[dict]
    trace: Annotated[list[str], operator.add]


@dataclass
class AgentTools:
    audit: Callable[[str], list[dict]]
    fix: Callable[[list[dict], str], list[dict]]
    index_amended: Callable[[str, list[dict]], str]
    reaudit: Callable[[list[int], str], dict]


def merge_by_id(old: list[dict], new: list[dict]) -> list[dict]:
    merged = {item["id"]: item for item in old}
    merged.update({item["id"]: item for item in new})
    return [merged[key] for key in sorted(merged)]


def select_targets(results: list[dict], human_todo: list[int], batch_size: int) -> list[int]:
    skip = set(human_todo)
    gaps = [gap for gap in assess_risks(results) if gap["id"] not in skip]
    return [gap["id"] for gap in gaps[:batch_size]]


def cap_for_placeholders(after: dict, fixes: list[dict]) -> tuple[dict, list[int]]:
    needs_input = {fix["id"] for fix in fixes if fix.get("placeholders", 0) > 0}
    capped, human = {}, []
    for requirement_id, result in after.items():
        if requirement_id in needs_input:
            human.append(requirement_id)
            if result["verdict"] == "Conforme":
                result = {
                    **result,
                    "verdict": "Partiel",
                    "justification": (result.get("justification", "") +
                                      " [Plafonné : la clause contient des champs à compléter.]").strip(),
                    "capped": True,
                }
        capped[requirement_id] = result
    return capped, sorted(human)


def apply_review(pending: list[dict], decisions) -> tuple[list[dict], list[int], int]:
    """Nothing is approved unless a decision says so explicitly."""
    by_id = {}
    for decision in decisions or []:
        if not isinstance(decision, dict):
            continue
        try:
            by_id[int(decision["id"])] = decision
        except (KeyError, TypeError, ValueError):
            continue
    approved, rejected, edited = [], [], 0
    for fix in pending:
        decision = by_id.get(fix["id"], {})
        if decision.get("action") != "approve":
            rejected.append(fix["id"])
            continue
        text = str(decision.get("clause_text") or "").strip()
        if text and text != fix["clause_text"]:
            fix = {
                **fix,
                "clause_text": text,
                "placeholders": len(PLACEHOLDER.findall(text)),
                "flags": ["modifiée par un humain"],
            }
            edited += 1
        approved.append(fix)
    return approved, rejected, edited


def build_graph(
    tools: AgentTools,
    max_iterations: int = 2,
    batch_size: int = 4,
    human_review: bool = False,
    checkpointer=None,
):
    if human_review and checkpointer is None:
        raise ValueError("human_review=True nécessite un checkpointer (ex. MemorySaver()).")

    def skipped(state: AgentState) -> list[int]:
        return sorted(set(state["human_todo"]) | set(state["rejected"]))

    def audit_node(state: AgentState) -> dict:
        results = tools.audit(state["source"])
        return {
            "results": results,
            "baseline": results,
            "iteration": 0,
            "fixes": [],
            "approved_fixes": [],
            "rejected": [],
            "human_todo": [],
            "trace": [f"{len(results)} exigences auditées, {len(assess_risks(results))} écarts"],
        }

    def plan_node(state: AgentState) -> dict:
        targets = select_targets(state["results"], skipped(state), batch_size)
        iteration = state["iteration"] + 1
        return {
            "targets": targets,
            "iteration": iteration,
            "trace": [f"itération {iteration} : exigences ciblées {targets}"],
        }

    def fix_node(state: AgentState) -> dict:
        by_id = {result["id"]: result for result in state["results"]}
        new_fixes = tools.fix([by_id[i] for i in state["targets"]], state["source"])
        with_clause = [fix["id"] for fix in new_fixes if fix.get("clause_text")]
        return {
            "fixes": merge_by_id(state["fixes"], new_fixes),
            "fixed_now": with_clause,
            "trace": [f"{len(with_clause)} clause(s) proposée(s) sur {len(new_fixes)}"],
        }

    def review_node(state: AgentState) -> dict:
        by_id = {fix["id"]: fix for fix in state["fixes"]}
        pending = [by_id[i] for i in state["fixed_now"]]
        if human_review:
            decisions = interrupt(
                {
                    "kind": "clause_review",
                    "iteration": state["iteration"],
                    "clauses": [
                        {
                            "id": fix["id"],
                            "title": fix["title"],
                            "verdict": fix["verdict"],
                            "clause_text": fix["clause_text"],
                            "placeholders": fix.get("placeholders", 0),
                            "flags": fix.get("flags", []),
                        }
                        for fix in pending
                    ],
                }
            )
            approved, rejected, edited = apply_review(pending, decisions)
            mode = "revue humaine"
        else:
            approved, rejected, edited = pending, [], 0
            mode = "approbation automatique"
        return {
            "approved_fixes": merge_by_id(state["approved_fixes"], approved),
            "fixed_now": [fix["id"] for fix in approved],
            "rejected": sorted(set(state["rejected"]) | set(rejected)),
            "trace": [
                f"{mode} : {len(approved)} approuvée(s) (dont {edited} modifiée(s)), "
                f"{len(rejected)} rejetée(s)"
            ],
        }

    def amend_node(state: AgentState) -> dict:
        amended = tools.index_amended(state["source"], state["approved_fixes"])
        return {"amended_source": amended, "trace": [f"document amendé : {amended}"]}

    def reaudit_node(state: AgentState) -> dict:
        ids = state["fixed_now"]
        raw = tools.reaudit(ids, state["amended_source"])
        ok = {i: result for i, result in raw.items() if result["verdict"] != ERROR_VERDICT}
        errored = sorted(set(raw) - set(ok))
        approved = [fix for fix in state["approved_fixes"] if fix["id"] in ids]
        after, human = cap_for_placeholders(ok, approved)
        before = {result["id"]: result["verdict"] for result in state["results"]}
        lines = []
        for i in sorted(after):
            note = " (plafonné : champs à compléter)" if after[i].get("capped") else ""
            lines.append(f"re-audit #{i} : {before.get(i)} -> {after[i]['verdict']}{note}")
        lines += [f"re-audit #{i} : erreur, résultat précédent conservé" for i in errored]
        return {
            "results": merge_by_id(state["results"], list(after.values())),
            "human_todo": sorted(set(state["human_todo"]) | set(human)),
            "trace": lines,
        }

    def finish_node(state: AgentState) -> dict:
        current = {result["id"]: result for result in state["results"]}
        rows = compare_results(state["baseline"], current)
        changed = sum(1 for row in rows if row["change"] != "inchangé")
        return {
            "summary": rows,
            "trace": [
                f"terminé : {changed} exigence(s) modifiée(s), "
                f"{len(state['human_todo'])} à compléter par un humain, "
                f"{len(state['rejected'])} clause(s) rejetée(s)"
            ],
        }

    def after_plan(state: AgentState) -> str:
        return "fix" if state["targets"] else "finish"

    def after_fix(state: AgentState) -> str:
        return "review" if state["fixed_now"] else "finish"

    def after_review(state: AgentState) -> str:
        return "amend" if state["fixed_now"] else "finish"

    def after_reaudit(state: AgentState) -> str:
        if state["iteration"] >= max_iterations:
            return "finish"
        remaining = select_targets(state["results"], skipped(state), batch_size)
        return "plan" if remaining else "finish"

    graph = StateGraph(AgentState)
    graph.add_node("audit", audit_node)
    graph.add_node("plan", plan_node)
    graph.add_node("fix", fix_node)
    graph.add_node("review", review_node)
    graph.add_node("amend", amend_node)
    graph.add_node("reaudit", reaudit_node)
    graph.add_node("finish", finish_node)
    graph.add_edge(START, "audit")
    graph.add_edge("audit", "plan")
    graph.add_conditional_edges("plan", after_plan, {"fix": "fix", "finish": "finish"})
    graph.add_conditional_edges("fix", after_fix, {"review": "review", "finish": "finish"})
    graph.add_conditional_edges("review", after_review, {"amend": "amend", "finish": "finish"})
    graph.add_edge("amend", "reaudit")
    graph.add_conditional_edges("reaudit", after_reaudit, {"plan": "plan", "finish": "finish"})
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=checkpointer)


def _progress(label: str):
    return lambda index, total, title: print(f"  [{label} {index}/{total}] {title}...", flush=True)


def real_tools(use_cache: bool = True) -> AgentTools:
    from src.agent.auditor import audit_company
    from src.agent.cache import load_cached, save_cached
    from src.agent.fixer import index_amended, propose_fixes, reaudit

    def audit(source: str) -> list[dict]:
        if use_cache:
            cached = load_cached(source)
            if cached is not None:
                return cached
        results = audit_company(progress=_progress("audit"), company_source=source)
        save_cached(source, results)
        return results

    def fix(to_fix: list[dict], source: str) -> list[dict]:
        return propose_fixes(to_fix, source, progress=_progress("fix"))

    def reaudit_with_progress(requirement_ids: list[int], amended_source: str) -> dict:
        return reaudit(requirement_ids, amended_source, progress=_progress("re-audit"))

    return AgentTools(
        audit=audit,
        fix=fix,
        index_amended=index_amended,
        reaudit=reaudit_with_progress,
    )