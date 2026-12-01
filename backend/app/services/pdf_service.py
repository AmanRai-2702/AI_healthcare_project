import io
from html import escape


def build_pdf(title, sections):
    # Lazy import allows the API to expose a clear dependency failure at startup checks.
    try:
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    except ImportError:
        from fastapi import HTTPException
        raise HTTPException(503, "PDF generation dependency is missing. Install backend requirements.")

    output = io.BytesIO()
    styles = getSampleStyleSheet()
    content = [Paragraph(escape(title), styles["Title"])]
    for heading, text in sections:
        content.extend([Spacer(1, 12), Paragraph(escape(heading), styles["Heading2"])])
        # Escape markup and break long content into manageable paragraphs.
        for start in range(0, len(text), 2000):
            content.append(Paragraph(escape(text[start:start + 2000]).replace("\n", "<br/>"), styles["BodyText"]))
    SimpleDocTemplate(output, title=title).build(content)
    return output.getvalue()
