# AI-Assisted BI Workbench

**A Streamlit + DuckDB app that takes a raw CSV or Excel file through profiling, cleaning, statistics, SQL analysis and data modeling to a Power BI-ready package, with an optional Claude API assistant that drafts SQL for review.**

Portfolio project by **Mert Tavacı**, Statistics graduate (Mimar Sinan Fine Arts University) working towards Data / BI Analyst roles. [LinkedIn](https://www.linkedin.com/in/mert-tavaci)

| Area | What this project shows |
|---|---|
| Data quality | Profiling, validity rules, Turkish-aware text consistency and typo checks; every fix is approved by the user and logged |
| Statistics | Confidence intervals, group comparisons, correlation and chi-squared tests with effect sizes, checked against textbook formulas in the tests |
| SQL | Read-only SQL Workbench over DuckDB; every query is validated with SQLGlot before it runs |
| Data modeling | Key candidate detection, confirmed relationships between tables and a star schema suggestion (fact and dimension tables, `model.md` in the Power BI package) |
| Power BI | DAX measure suggestions, a Power Query (M) script and a ready-to-import export package |
| Engineering | Logic in `modules/` with no UI code, thin Streamlit `ui/`, pytest suite, CI with ruff |

**Status:** data preparation, statistics, SQL Workbench, AI-assisted SQL, DAX generation and a Power BI export package
are implemented, and so is data modeling: key candidates, relationship detection, confirming relationships and
a star schema suggestion.

## Screenshots

All pictures show the built-in demo data (**Load demo data** on the Overview page).

**Text check:** spelling variants are found, and nothing changes until you choose which one to keep.
![Text check on the Data Explorer page listing four spellings of İstanbul](docs/images/text-check.png)

**Statistics:** the test follows from the data, the result is a plain sentence, and a doubtful one gets a warning. Here one
extreme order makes the link look stronger than it is.
![Statistics page: Pearson and Spearman disagree, and the scatter chart shows the single outlier behind it](docs/images/statistics.png)

**Data model:** confirmed relationships, orphan rows and the suggested star schema.
![Data Model page with two confirmed relationships and the fact and dimension tables](docs/images/data-model.png)

**SQL Workbench:** read-only queries over the loaded tables.
![SQL Workbench with a join and its result](docs/images/sql-workbench.png)

**Power BI:** suggested DAX measures, each with an explanation and its assumptions.
![Power BI page showing the Average Order Value measure](docs/images/power-bi.png)

## What it does today

**Data Explorer**
- Upload CSV and Excel files up to 50 MB (Turkish encodings, `;` delimiters and decimal commas such as `1.234,50` handled; one table per Excel sheet)
- Blank rows inside the data are kept (and reported) so row numbers match the file, counting the header
  as row 1; blank lines before the header or at the end are ignored
- Profiling: types, missing values, duplicates
- Warnings for values pandas would otherwise change silently (text-stored numbers, `N/A` read as blank)
- An Excel column that mixes numbers, dates and text is kept as text, with a warning naming the rows to check
- Validity rules (for example "satisfaction must be 1 to 5") with violations highlighted by Excel row number
- Text consistency check: finds `Antalya ` vs `Antalya`, `ISTANBUL` vs `İstanbul` (Turkish casing aware)
- Possible typos: a rare spelling very similar to another value (`Yazılm` vs `Yazılım`) is suggested as a fix,
  towards the allowed-values list when the column has one; nothing changes until the user ticks it
- Dates stored as text (`15.01.2026`, `15 Ocak 2026`, `Jan 15, 2026`) become real dates after approval. When every value
  could be day or month first (`03.04.2026`) the user chooses; values that are no date are listed first. A warning says
  when Excel has probably swapped day and month before the upload

**Cleaning with review and approval**
- The original upload is never modified; cleaning creates a separate cleaned copy
- For each issue the user chooses: keep flagged, set blank, replace with a value, or drop the row
- Duplicates, Missing and Rules: one click gives every row of the decision table the same choice; single rows can
  still be changed before applying
- A value that Text check has already corrected is marked in Rules, and dropping its row asks for a confirmation
- Every change is written to a transformation log and can be replayed from the original

**Statistics**
- All columns: mean with its 95% confidence interval, median, standard deviation, quartiles, skewness, kurtosis and
  IQR outliers for numbers; category counts. IDs and dates are left out, and the page says so
- One column: histogram, box plot, normal curve, Q-Q plot and Shapiro-Wilk, or a frequency table for ratings and categories
- Two columns: the test follows from the data. Number by category: Welch's t-test or ANOVA next to Mann-Whitney or
  Kruskal-Wallis, with corrected pairwise comparisons. Two numbers: Pearson, Spearman and a scatter chart. Two
  categories: chi-squared with Cramér's V, or Fisher's exact test when a 2x2 table is too small for it
- Every term in the tables has a question mark with a one-sentence explanation, and every chart says how to read it
- Every result has a plain sentence, an effect size and a note when the test is not reliable. Ratings such as 1-5
  are judged by the rank test
- Correlation matrix with p-values corrected for the number of pairs (Benjamini-Hochberg)
- A warning when Pearson and Spearman disagree about a pair, which a few extreme values can cause
- Works on the cleaned copy or the original; values that break a rule can be left out, and repeated rows or one
  group spelled in two ways are pointed out because they distort the results
- "What does this mean?" explains a result in plain words with fixed rules (no AI): how sure it is, what it does not say and
  what to check next. It names a single row that changes a correlation a lot

**Data Model**
- Key candidates per table: columns with no blanks and no repeats; an ID-like name (`customer_id`, `Müşteri No`,
  `Kod`) makes a likely key, other unique columns are shown as possible keys. Decimal, date-typed and TRUE/FALSE
  columns are never suggested. Text that is unique only by case or spaces (`a`, `A `) is flagged, because Power BI
  matches those as one value.
- Relationships between tables: a column whose name points to a key of another table (`customer_id` in both, or
  `customer_id` to `customers.id`) and whose values are found there; orphan rows (values missing from the key
  table, like `#N/A` from XLOOKUP) are counted with examples. Names must agree, so small numbers such as 1, 2, 3
  that overlap by chance are not linked.
- Confirm or reject each suggested relationship; the decision is saved and can be undone. A rejected
  link is not suggested again; a confirmed link stays listed with its current match figures (blank if it is no longer found).
- Star schema: from the confirmed relationships, each table is labelled fact (the events to count and sum,
  like sales lines), dimension (who, what, where) or snowflake (a dimension that points to another one).
- Demo data: one click loads customers, products and sales with problems put in on purpose (spelling variants,
  repeated rows, blank revenue, quantities 0 / -2 / 99, orphans `C999` and `P099`).

**SQL Workbench**
- SQL editor over the loaded data with results, execution time, readable errors, history and saved queries
- Read-only: queries are parsed with SQLGlot and must be a single SELECT over known tables;
  table functions and file paths are rejected, and DuckDB's own parser is used as a second check;
  the database connection itself has file access switched off as a third line of defence
- Simplified column names (`Memnuniyet (1-5)` becomes `memnuniyet_1_5`) with a visible mapping

**Power BI export**
- Suggests DAX measures from the shape of the data: row and distinct-ID counts, averages, blanks, top-box %
  for rating scales, NPS for 0-10 scales, yes/no and TRUE/FALSE shares, and a Date table with month-over-month measures.
  Sales tables (recognised by column names such as revenue, amount, quantity, order or Turkish tutar, satış, adet,
  fatura) also get totals, Total Orders, Average Order Value and the monthly change in revenue
- Number columns named like an ID (`order_id`, `Müşteri No`) are counted, not averaged; a saved range rule overrides this
- For tables linked by a confirmed relationship, measure names that could repeat end with the table name
  (`Total Rows (sales)`), because Power BI allows a measure name only once per model
- Each measure comes with an explanation and its assumptions; choosing a measure also includes the measures it
  depends on (NPS needs Promoters % and Detractors %)
- Downloads a .zip with the data (CSV, plus Parquet when pyarrow is installed), a Power Query (M) script with
  column types, the DAX file, a data dictionary and, for the cleaned version, the cleaning log
- When relationships are confirmed, `model.md` lists the fact and dimension tables and each relationship with
  the Power BI settings (cardinality, single cross filter direction) and how to create it
- It does not create a .pbix or .pbip file, and the DAX has not been run inside Power BI by the app:
  the README in the package lists the import steps and asks you to check the numbers

## Design principles
- Never change data without making it visible and approved; always keep the original
- Validate before executing SQL, and never invent analytical results
- Logic lives in `modules/` (no Streamlit imports, unit-tested); `ui/` stays thin

 Validity rules (number ranges, allowed values) are configured per table inside the app, not hardcoded
- The text check ignores case, spaces and accents (Eskişehir / Eskisehir, ISTANBUL / İstanbul)

## Structure
    app.py            Streamlit entry point
    config.py         settings
    modules/          data_ingestion, data_profiling, text_dates, data_cleaning, validation,
                      database_manager (all DuckDB access), sql_validator, sql_engine,
                      ai_assistant, statistics, interpretation, dax_generator, powerbi_export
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

## AI assistant (optional)
Ask a question in plain English and the app drafts SQL with the Claude API.
- By default the model sees only structure: table and column names, types and row counts. An opt-in box
  also sends the distinct values of text columns with 12 or fewer values (so the AI spells categories right);
  those are real values from your data. Rows are never sent as rows, and an expander shows exactly what was sent.
- The SQL is checked by the same SQLGlot validator as hand-written queries (single read-only SELECT,
  known tables only) and is placed in the editor for review. It never runs automatically.
- Without an API key the app works unchanged; the AI box explains how to enable it.
- Tested with a fake client, so the suite runs without a key, network or cost.

## Known limitations
- Statistics: the tests assume that rows are independent cases. There are no paired tests, regression with several
  columns or analysis over time, and a text column with more than 20 different values is not used as groups.
- Typo suggestions compare spellings letter by letter: they miss synonyms (Online vs Internet), very short
  values, long free text and typos at the very end of a word (they look like a suffix) unless the allowed list
  knows the word. Two real names that look alike can still be suggested, so each one needs a person's check.
- Dates stored as text: years with two digits (`15.01.26`) and AM/PM times are not recognised. Text dates written like
  `2026-01-15` are not offered, because they already sort correctly and the app reads them as dates.
- Warnings about values changed while loading appear only at upload time.
- Rules cover number ranges and allowed lists; there are no rules that compare columns.
- Duplicate detection finds fully identical rows only.
- Big tables: with more than 500 rule violations the choice is made per column (it applies to every flagged
  value in that column), with more than 500 groups of repeated rows one choice applies to all groups, and
  the preview tables show at most 1,000 rows.
- SQL results are capped at 1,000 rows (only those rows are fetched) and a query is stopped after 30 seconds.
- Built for single-user local use: one app window at a time can open the database file.
- Data modeling: key candidates are single columns only (no two-column keys) and are chosen partly from the
  column name, so a unique `Telefon No` can look like a key. Relationships need matching names: a generic
  `id` key needs a name that points to its table (`customer_id`, also from `dim_customer`), so `client_ref` to
  `customers.id` is missed; a link that is not suggested cannot be added by hand. Each package holds one table;
  `model.md` describes the relationships, which are created by hand in Power BI.
- Power BI: the package is imported by hand. On 2026-12-28 the generated Power Query scripts and measures were run in
  Power BI Desktop on the demo model and a small made-up survey, and matched SQL; measures for your own data are not run by the app.
- Sales measures are chosen from column names, so a column with an unusual name is missed, and an amount column
  that stays text (a CSV column with even one non-number in it, or an Excel cell stored as text) gets no total.
- In a CSV, a text column is read as decimal-comma numbers only if every value is one, and a note names it.
  A column whose commas all look like `1,234` (thousands or decimal?) is kept as text with a warning.
  Thousands dots (`2.500`, `1.250.000`) are read as thousands when another column of the file uses decimal
  commas; otherwise the value is kept as read (2.5, or text) and a warning asks you to check it.


## Roadmap
1. Data preparation: upload, profiling, validity rules, reviewed cleaning (done)
2. SQL Workbench with read-only validation (done)
3. Claude API: schema-aware text-to-SQL with validation and user approval before execution (done)
4. Data modeling: key candidates, relationship detection, confirming relationships, star schema
   recommendations (done)
5. Power BI: DAX measure generator, CSV/Parquet/Power Query export package (done)
6. Hardening, documentation, demo dataset and video

## License
Copyright (c) 2026 Mert Tavacı. All rights reserved.
<img width="1917" height="916" alt="image" src="https://github.com/user-attachments/assets/d5f40108-a08b-4265-acc7-44f04a9033fe" />
