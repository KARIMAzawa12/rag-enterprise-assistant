import sys

from src.agent.graph import build_graph, real_tools

source = sys.argv[1]
max_iterations = int(sys.argv[2]) if len(sys.argv) > 2 else 2

graph = build_graph(real_tools(), max_iterations=max_iterations, batch_size=4)
fixes, human, summary = [], [], []
for update in graph.stream({"source": source, "trace": []}, stream_mode="updates"):
    for node, delta in update.items():
        for line in delta.get("trace", []):
            print(f"[{node}] {line}")
        if node == "fix":
            fixes = delta["fixes"]
        if node == "reaudit":
            human = delta["human_todo"]
        if node == "finish":
            summary = delta["summary"]

print("\nClauses proposées :")
for fix in fixes:
    print(f"--- {fix['id']}. {fix['title']} | champs à compléter : {fix['placeholders']} | "
          f"alertes : {fix['flags'] or 'aucune'}")
    print("   ", fix["clause_text"])
print("\nAvant / après :")
for row in summary:
    if row["change"] != "inchangé":
        print(f"{row['id']:>2}. {row['before']:<14} -> {row['after']:<14} {row['change']}  {row['title']}")
print("\nÀ compléter par un humain :", human or "aucun")