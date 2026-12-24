# Attribution
## Datasets
| Dataset | Use | Licence | Link |
|---|---|---|---|
| State of Oklahoma general ledger (quarterly CSVs, data.ok.gov) | Chart of accounts and spend scale for the synthetic company; real historical format change (FY24Q3→Q4, revert in FY25Q1) | Partly verified: dataset-level catalog metadata lists **CC BY**, file-level metadata says *other-license-specified*; confirm on data.ok.gov. Not redistributed (git-ignored; fetched by script) | https://catalog.data.gov/dataset/general-ledger |
| deepset/prompt-injections | Public prompt-injection texts (train = learning, test = held-out) | Apache-2.0 | https://huggingface.co/datasets/deepset/prompt-injections |
| Frankfurter API (European Central Bank reference rates) | Live FX rates; recorded responses in `data/fixtures` | Free public API, no key | https://frankfurter.dev |
| ACFE Fraud Tree ("Report to the Nations") | Typology the fraud families are coded from (no data used) | n/a | https://www.acfe.com/fraud-resources/fraud-tree |
## Open-source dependencies
Python: FastAPI, Uvicorn, Pydantic, SQLAlchemy, Alembic, psycopg, LangGraph (+ checkpoint-postgres), redis-py, httpx, RapidFuzz, pypdf, pdfplumber, pytesseract (+ Tesseract OCR, Apache-2.0),
ofxparse, ReportLab, scikit-learn, NumPy, PyJWT, python-multipart, pgserver (dev: bundled PostgreSQL), pytest, ruff, mypy, PyYAML.
Web: Next.js, React, Tailwind CSS, TypeScript, Playwright. Infrastructure: PostgreSQL, Redis, Docker. Each is used under its own licence; see the package metadata.
## Models
The hosted LLM is whichever `LLM_PROVIDER`/`LLM_MODEL` you configure (none is bundled). The detector is trained in-repo with scikit-learn.
