# AI-Assisted BI Workbench

A desktop-accessible web app for preparing data and querying it with SQL, built as a portfolio project
to practise Python, SQL, ETL, data quality and BI engineering.
Built by an analyst learning to build analytical tools, with every feature checked against real data.

**Status:** Phases 1-2 of 6 (data preparation and SQL Workbench). AI features, data modeling, DAX and
Power BI export are planned (see Roadmap) and are not implemented yet.

## What it does today

**Data Explorer**
- Upload CSV and Excel files (Turkish encodings and `;` delimiters handled; one table per Excel sheet)
- Profiling: types, missing values, duplicates, IQR outliers, descriptive statistics
- Warnings for values pandas would otherwise change silently (text-stored numbers, `N/A` read as blank)
- Validity rules (for example "satisfaction must be 1 to 5") with violations highlighted by Excel row number
- Text consistency check: finds `Antalya ` vs `Antalya`, `ISTANBUL` vs `İstanbul` (Turkish casing aware)

**Cleaning with review and approval**
- The original upload is never modified; cleaning creates a separate cleaned copy
- For each issue the user chooses: keep flagged, set blank, replace with a value, or drop the row
- Every change is written to a transformation log and can be replayed from the original

**SQL Workbench**
- SQL editor over the loaded data with results, execution time, readable errors, history and saved queries
- Read-only: queries are parsed with SQLGlot and must be a single SELECT over known tables;
  table functions and file paths are rejected, and DuckDB's own parser is used as a second check
- Simplified column names (`Memnuniyet (1-5)` becomes `memnuniyet_1_5`) with a visible mapping

## Design principles
- Never change data without making it visible and approved; always keep the original
- Validate before executing SQL, and never invent analytical results
- Logic lives in `modules/` (no Streamlit imports, unit-tested); `ui/` stays thin

 Validity rules (number ranges, allowed values) are configured per table inside the app, not hardcoded
- The text check ignores case, spaces and accents (Eskişehir / Eskisehir, ISTANBUL / İstanbul)

## Structure
    app.py            Streamlit entry point
    config.py         settings
    modules/          data_ingestion, data_profiling, data_cleaning, validation,
                      database_manager (all DuckDB access), sql_validator, sql_engine
    ui/               Streamlit pages
    tests/            pytest suite

Data is stored in a local DuckDB file with schemas `raw` (untouched uploads), `clean` (cleaned copies)
and `meta` (catalogue, transformation log, query history, saved queries).

## Run
    python -m venv .venv
    .venv\Scripts\activate          (macOS/Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    python -m streamlit run app.py

## Test
    python -m pytest -v

## Known limitations
- The text check finds spelling variants (case, spaces, accents). It does not detect real typos
  (Istnbul) or synonyms (Online vs Internet); those need a person or AI assistance.
- Dates stored as text are not flagged or converted yet.
- Warnings about values changed while loading appear only at upload time.
- Rules cover number ranges and allowed lists; there are no rules that compare columns.
- Duplicate detection finds fully identical rows only.
- SQL results are capped at 1,000 rows. Built for single-user local use.
- AI features, data modeling, DAX and Power BI exports are not built yet (see Roadmap).


## Roadmap
3. Claude API: schema-aware text-to-SQL with validation and user approval before execution
4. Data modeling: key and relationship detection, star schema recommendations
5. Power BI: DAX measure generator, dashboard preview, CSV/Parquet/Power Query exports
6. Hardening, documentation, demo dataset and video

## License
Copyright (c) 2026 Mert Tavacı. All rights reserved.
<img width="1917" height="916" alt="image" src="https://github.com/user-attachments/assets/d5f40108-a08b-4265-acc7-44f04a9033fe" />
