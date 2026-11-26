import io

from docx import Document
from docx.shared import RGBColor

from src.agent.auditor import ERROR_VERDICT, VERDICTS

DISCLAIMER = (
    "Outil d'aide à la vérification : ne remplace pas un avis juridique. "
    "Chaque verdict doit être validé par un humain à partir des preuves citées."
)

COLORS = {
    "Conforme": RGBColor(0x1E, 0x84, 0x49),
    "Partiel": RGBColor(0xD6, 0x8A, 0x00),
    "Non conforme": RGBColor(0xC0, 0x39, 0x2B),
    "Non documenté": RGBColor(0x7F, 0x8C, 0x8D),
}
DEFAULT_COLOR = RGBColor(0x55, 0x55, 0x55)


def _labeled(doc, label: str, value: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.add_run(f"{label} : ").bold = True
    paragraph.add_run(value)


def build_docx(results: list[dict], company_name: str) -> bytes:
    doc = Document()
    doc.add_heading("Audit de conformité - Loi 09-08", level=0)
    doc.add_paragraph(f"Entreprise auditée : {company_name}")
    doc.add_paragraph().add_run(DISCLAIMER).italic = True

    doc.add_heading("Synthèse", level=1)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Light Grid Accent 1"
    table.rows[0].cells[0].text = "Verdict"
    table.rows[0].cells[1].text = "Nombre"
    for verdict in VERDICTS + [ERROR_VERDICT]:
        count = sum(1 for r in results if r["verdict"] == verdict)
        if count:
            cells = table.add_row().cells
            cells[0].text = verdict
            cells[1].text = str(count)

    doc.add_heading("Détail par exigence", level=1)
    for r in results:
        heading = doc.add_heading(level=2)
        heading.add_run(f"{r['id']}. {r['title']} : ")
        verdict_run = heading.add_run(r["verdict"])
        verdict_run.font.color.rgb = COLORS.get(r["verdict"], DEFAULT_COLOR)

        _labeled(doc, "Justification", r["justification"])
        _labeled(doc, "Références légales", ", ".join(r["law_refs"]) or "aucune")
        doc.add_paragraph().add_run("Preuves dans le document de l'entreprise :").bold = True
        for quote in r["evidence"] or ["aucune"]:
            doc.add_paragraph(f"« {quote} »", style="List Bullet")
        _labeled(doc, "Recommandation", r["recommendation"])

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()