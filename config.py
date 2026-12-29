"""Central configuration. Everything tunable lives here, nowhere else."""
from pathlib import Path

try:  # .env is optional in Phase 1; the API key is first needed in Phase 3
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
DB_PATH = DATA_DIR / "workbench.duckdb"

# Upload limits: validate before parsing, not after.
MAX_UPLOAD_MB = 50
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xlsm"}

# Encodings tried in order for CSVs. cp1254 (Turkish Windows) matters here:
# Excel on a Turkish system saves "CSV" in this encoding, not UTF-8.
CSV_ENCODINGS = ("utf-8-sig", "cp1254", "latin-1")

# Database schemas (see database_manager.py for the reasoning)
RAW_SCHEMA = "raw"
META_SCHEMA = "meta"
CLEAN_SCHEMA = "clean"   # cleaned copies of raw tables (the raw schema is never modified)
SQL_MAX_ROWS = 1000      # the SQL Workbench shows at most this many result rows
SQL_TIMEOUT_SECONDS = 30 # a SQL Workbench query running longer than this is stopped

# AI assistant: when the user opts in, distinct values of a text column are sent only if it has at most this many
AI_MAX_CATEGORY_VALUES = 12

# Typo suggestions (Text check): only text columns with at most this many distinct values are compared,
# and two spellings count as similar from this similarity (0-1, difflib ratio) upwards
TYPO_MAX_DISTINCT = 100
TYPO_MIN_SIMILARITY = 0.85
TYPO_MAX_ROWS = 50         # a value in more rows than this, and in more than TYPO_MAX_SHARE of the rows of the look-alike,
TYPO_MAX_SHARE = 0.1       # is a real value (Austria / Australia), unless the allowed list says otherwise
TYPO_MIN_LENGTH = 4       # shorter values (Ali / Alp) are never compared
TYPO_MAX_LENGTH = 40      # columns whose values are longer on average are free text: skipped

# Data Explorer on big tables: above this many rule violations the decisions are made per column, not per row,
# and no table on the page shows more than PREVIEW_MAX_ROWS rows (the browser would slow down on every click)
RULES_EDITOR_MAX_ROWS = 500
PREVIEW_MAX_ROWS = 1000
# Text check: spellings listed per group before "and N more"
SPELLINGS_IN_LABEL = 6
# Messages that name rows list at most this many
ROWS_IN_MESSAGE = 10
# SQL Workbench: height of the list of tables and columns (about five rows, so the editor stays on screen)
SQL_NAMES_HEIGHT_PX = 215

# Data model: a column is suggested as pointing to a key of another table when at least this share of its distinct
# values is found in that key (the rest are orphans, like #N/A from XLOOKUP)
RELATIONSHIP_MIN_MATCH = 0.8

# Statistics
STATS_ALPHA = 0.05              # p-values below this count as significant; intervals are 1 - this (95%)
STATS_MAX_CATEGORIES = 20       # a text column with more distinct values is not used as groups
STATS_RATING_MAX_VALUES = 11    # whole numbers with at most this many distinct values (0-10) are treated as a rating
STATS_MIN_GROUP = 3             # smaller groups are shown but not tested
STATS_SHAPIRO_MAX_ROWS = 5000   # the Shapiro-Wilk p-value is not accurate above this
STATS_EXACT_ROWS = 8            # Spearman's p-value is counted exactly up to this many rows (8! orders)
STATS_EXACT_SPLITS = 20_000     # the same for the Mann-Whitney test: up to this many ways to split the rows
STATS_SMALL_GROUP = 5           # below this the Kruskal-Wallis p-value is called approximate
STATS_MAX_R_GAP = 0.2           # Pearson and Spearman further apart than this are pointed out
STATS_SKEW_LIMIT = 0.5          # skewness closer to 0 than this is called even
STATS_QQ_POINTS = 300
STATS_MAX_BINS = 60             # bars in a histogram
STATS_MAX_POINTS = 2000         # points drawn in a scatter chart
STATS_MATRIX_COLUMNS = 12       # columns preselected for the correlation matrix

# Dates stored as text (Data Explorer, Dates tab)
DATE_MIN_SHARE = 0.8            # a text column is offered when at least this share of its values are dates
DATE_MIN_YEAR, DATE_MAX_YEAR = 1900, 2100      # a year outside this is taken for a typing error
DATE_SAMPLE = 200               # distinct values looked at before all of them are read
DATE_EXAMPLES = 10              # dates shown before they are approved
DATE_SWAP_MIN_ROWS = 5          # real dates needed before "day and month may be swapped" is said
