import sys

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from src.agent.graph import build_graph, real_tools


def run_session(graph, source, ask, thread_id="cli"):
    config = {"configurable": {"thread_id": thread_id}}
    payload = {"source": source, "trace": []}
    state = {"fixes": [], "human": [], "summary": []}
    while True:
        pending = None
        for update in graph.stream(payload, config, stream_mode="updates"):
            for node, delta in update.items():
                if node == "__interrupt__":
                    pending = delta[0].value
                    continue
                for line in delta.get("trace", []):
                    print(f"[{node}] {line}")
                if node == "review":
                    state["fixes"] = delta["approved_fixes"]
                if node == "reaudit":
                    state["human"] = delta["human_todo"]
                if node == "finish":
                    state["summary"] = delta["summary"]
        if pending is None:
            return state
        payload = Command(resume=ask(pending["clauses"]))


def ask_in_terminal(clauses):
    decisions = []
    for clause in clauses:
        print(f"\n--- Clause pour #{clause['id']} {clause['title']} [{clause['verdict']}]")
        print(clause["clause_text"])
        print(f"champs à compléter : {clause['placeholders']} | alertes : {clause['flags'] or 'aucune'}")
        answer = input("Approuver cette clause ? [o/N] ").strip().lower()
        decisions.append(
            {"id": clause["id"], "action": "approve" if answer in ("o", "y") else "reject"}
        )
    return decisions


def main():
    args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    review = "--review" in sys.argv
    if not args:
        sys.exit("Usage : python run_agent.py <fichier> [max_iterations] [--review]")
    source = args[0]
    max_iterations = int(args[1]) if len(args) > 1 else 2
    graph = build_graph(
        real_tools(),
        max_iterations=max_iterations,
        batch_size=4,
        human_review=review,
        checkpointer=MemorySaver() if review else None,
    )
    ask = ask_in_terminal if review else (lambda clauses: [])
    state = run_session(graph, source, ask)

    print("\nClauses approuvées :")
    for fix in state["fixes"]:
        print(f"--- {fix['id']}. {fix['title']} | champs à compléter : {fix['placeholders']} | "
              f"alertes : {fix['flags'] or 'aucune'}")
        print("   ", fix["clause_text"])
    print("\nAvant / après :")
    for row in state["summary"]:
        if row["change"] != "inchangé":
            print(f"{row['id']:>2}. {row['before']:<14} -> {row['after']:<14} {row['change']}  {row['title']}")
    print("\nÀ compléter par un humain :", state["human"] or "aucun")


if __name__ == "__main__":
    main()