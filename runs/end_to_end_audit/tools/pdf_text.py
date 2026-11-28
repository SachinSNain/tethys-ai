"""Extract page text and link URIs from PDFs: uv run --with pypdf python pdf_text.py out.json a.pdf [...]"""

import json
import sys

from pypdf import PdfReader

result = {}
for path in sys.argv[2:]:
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        uris = []
        for annotation in page.get("/Annots") or []:
            action = annotation.get_object().get("/A")
            if action and action.get("/URI"):
                uris.append(str(action["/URI"]))
        pages.append({"text": page.extract_text() or "", "uris": uris,
                      "size_pt": [float(page.mediabox.width), float(page.mediabox.height)]})
    result[path] = pages
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    json.dump(result, handle, indent=1)
print(json.dumps({k: len(v) for k, v in result.items()}))
