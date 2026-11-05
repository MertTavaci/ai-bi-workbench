# AI-Assisted BI Workbench (Phase 1: Foundation)

## Run
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    streamlit run app.py

## Test
    pytest -v

## Layout
- `modules/` pure Python logic, no Streamlit imports (testable)
- `ui/` Streamlit pages, thin: call modules, render results
- `data/workbench.duckdb` created on first run (git-ignored)
