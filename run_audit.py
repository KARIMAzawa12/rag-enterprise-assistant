from src.agent.auditor import audit_company, write_report

COMPANY_NAME = "Atlas Services (document fictif)"

results = audit_company(progress=lambda i, n, title: print(f"[{i}/{n}] {title}..."))
print()
for r in results:
    print(f"{r['id']}. {r['title']} -> {r['verdict']} {r['law_refs']}")
print()
print("Rapport :", write_report(results, COMPANY_NAME))