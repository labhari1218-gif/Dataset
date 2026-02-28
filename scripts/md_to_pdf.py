#!/usr/bin/env python3
"""Convert walkthrough.md to a styled PDF using markdown + weasyprint."""

import sys
import markdown
from weasyprint import HTML

INPUT = sys.argv[1] if len(sys.argv) > 1 else "walkthrough.md"
OUTPUT = sys.argv[2] if len(sys.argv) > 2 else INPUT.replace(".md", ".pdf")

CSS = """
@page {
    size: A4;
    margin: 2cm 2.5cm;
    @bottom-center { content: counter(page); font-size: 9pt; color: #666; }
}
body {
    font-family: 'DejaVu Sans', 'Noto Sans', Arial, sans-serif;
    font-size: 11pt;
    line-height: 1.6;
    color: #1a1a1a;
}
h1 { font-size: 22pt; color: #1a365d; border-bottom: 3px solid #2b6cb0; padding-bottom: 8px; page-break-after: avoid; }
h2 { font-size: 16pt; color: #2b6cb0; border-bottom: 1px solid #bee3f8; padding-bottom: 4px; margin-top: 28px; page-break-after: avoid; }
h3 { font-size: 13pt; color: #2c5282; margin-top: 20px; page-break-after: avoid; }
h4 { font-size: 11pt; color: #2d3748; margin-top: 16px; }
code { font-family: 'DejaVu Sans Mono', 'Courier New', monospace; font-size: 9pt; background: #f7fafc; padding: 1px 4px; border-radius: 3px; }
pre { background: #1a202c; color: #e2e8f0; padding: 12px 16px; border-radius: 6px; font-size: 8.5pt; line-height: 1.4; overflow-x: auto; white-space: pre-wrap; word-wrap: break-word; }
pre code { background: none; color: inherit; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 10pt; }
th { background: #2b6cb0; color: white; padding: 8px 10px; text-align: left; }
td { padding: 6px 10px; border-bottom: 1px solid #e2e8f0; }
tr:nth-child(even) { background: #f7fafc; }
blockquote { border-left: 4px solid #2b6cb0; margin: 12px 0; padding: 8px 16px; background: #ebf8ff; color: #2c5282; font-style: italic; }
strong { color: #1a365d; }
hr { border: none; border-top: 2px solid #e2e8f0; margin: 24px 0; }
a { color: #2b6cb0; text-decoration: none; }
ul, ol { padding-left: 24px; }
li { margin-bottom: 4px; }
"""

with open(INPUT, "r", encoding="utf-8") as f:
    md_text = f.read()

# Remove file:// links that won't work in PDF — keep just the text
import re
md_text = re.sub(r'\[([^\]]+)\]\(file:///[^)]+\)', r'`\1`', md_text)

html_body = markdown.markdown(
    md_text,
    extensions=["tables", "fenced_code", "codehilite", "toc"],
    extension_configs={"codehilite": {"guess_lang": False, "css_class": "highlight"}},
)

full_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>{CSS}</style></head>
<body>{html_body}</body></html>"""

HTML(string=full_html).write_pdf(OUTPUT)
print(f"✅ PDF saved to: {OUTPUT}")
