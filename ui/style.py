"""The look of the app: one icon and one colour per page, and the CSS that Streamlit's theme settings
(.streamlit/config.toml) cannot express. The colours are the chart palette, checked for colour blindness."""
import streamlit as st

# page: (Material icon, colour on dark, colour on light)
PAGE_LOOK = {
    "Overview": ("space_dashboard", "#338ced", "#257de0"),
    "Data Explorer": ("table_chart", "#00a888", "#008f73"),
    "Statistics": ("bar_chart", "#9887ef", "#6a4ce2"),
    "Data Model": ("account_tree", "#e76624", "#cf5312"),
    "SQL Workbench": ("terminal", "#e24d8b", "#cc3a77"),
    "Power BI": ("rocket_launch", "#d28e05", "#a66e00"),
    "Help": ("help", "#8a96ad", "#5d6880"),
}

CSS = """
<style>
  :root {%(glass)s --page: %(page)s; --good: %(good)s; --warn: %(warn)s; --soft: rgba(128,140,170,.09); --numbers: Bahnschrift, "DIN Alternate", "Segoe UI", sans-serif;}
  .block-container {padding-top: 2.2rem; max-width: 1300px;}
  textarea[aria-label="SQL"] {font-family: monospace;}

  /* help: small and quiet */
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {font-size: .78rem; line-height: 1.45;}
  [data-testid="stTooltipIcon"] svg {width: .72rem; height: .72rem; opacity: .65;}

  /* page header: the icon on a tile in the colour of the page */
  [class*="st-key-page_head"] {padding: .85rem 1.1rem; border-radius: 14px;}
  [class*="st-key-page_head"] h1 {padding: 0; margin: 0; font-size: 1.9rem; display: flex; align-items: center;}
  [class*="st-key-page_head"] [data-testid="stMarkdownContainer"] {margin: 0;}
  [class*="st-key-page_head"] h1 span[role="img"] {color: #fff; font-size: 1.5rem;
     border-radius: 10px; padding: .45rem; margin-right: .7rem; line-height: 1;}

  /* menu */
  [data-testid="stSidebar"] [role="radiogroup"] {gap: .2rem; width: 100%%;}
  [data-testid="stSidebar"] [role="radiogroup"] label {width: 100%%; padding: .5rem .7rem; border-radius: 10px; margin: 0;
     border: 1px solid transparent;}
  [data-testid="stSidebar"] [role="radiogroup"] > div {width: 100%%;}
  [data-testid="stSidebar"] [role="radiogroup"] label span[role="img"] {margin-right: .5rem; font-size: 1.15rem;}
  [data-testid="stSidebar"] [role="radiogroup"] label p {display: flex; align-items: center;}
  [data-testid="stSidebar"] [role="radiogroup"] label:hover {background: var(--soft);}
  [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {font-weight: 600;}
  [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) span[role="img"] {color: var(--page);}

  /* every choice between a few options: a row of buttons instead of circles */
  [data-testid="stRadio"] label[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {display: none;}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] {gap: .35rem;}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label {margin: 0; padding: .35rem .85rem; border-radius: 10px;}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label:hover {border-color: var(--page);}
  [role="radiogroup"] label:has(input:focus-visible) {outline: 2px solid var(--page); outline-offset: 2px;}
  [data-testid="stRadioCaption"] {padding: .15rem 0 0 .2rem; margin: 0;}
  [data-testid="stRadio"] [data-testid="stCaptionContainer"] p {font-size: .68rem; line-height: 1.2;}

  /* number cards */
  [data-testid="stMetric"] {padding: .8rem 1rem; border-radius: 14px;}
  [data-testid="stMetricValue"] {font-family: var(--numbers); font-weight: 600;}
  [class*="st-key-card_good"] [data-testid="stMetricValue"] {color: var(--good);}
  [class*="st-key-card_warn"] [data-testid="stMetricValue"] {color: var(--warn);}
  [class*="st-key-card_warn"] [data-testid="stMetric"] {border-color: color-mix(in srgb, var(--warn) 45%%, transparent);}

  /* tabs in the colour of the page */
  [data-testid="stTabs"] [role="tab"][aria-selected="true"], [data-testid="stTabs"] [role="tab"][aria-selected="true"] p
     {color: var(--page); font-weight: 600;}
  [data-testid="stTabs"] .react-aria-SelectionIndicator {background: var(--page) !important;}

  /* Aero: soft light behind, glass panels above it. No blur filter: it is slow and the light is already soft. */
  [data-testid="stApp"] {background:
     radial-gradient(85vw 75vh at 90%% -10%%, color-mix(in srgb, var(--page) %(glow)s, transparent), transparent 70%%),
     radial-gradient(85vw 75vh at 35%% 112%%, color-mix(in srgb, #14b8d4 %(glow)s, transparent), transparent 70%%),
     radial-gradient(60vw 60vh at 0%% 0%%, color-mix(in srgb, #3b82f6 %(glow)s, transparent), transparent 70%%),
     var(--base); background-attachment: fixed;}
  [data-testid="stHeader"] {background: transparent;}
  [data-testid="stVegaLiteChart"] {border-radius: 12px; overflow: hidden; box-shadow: 0 0 0 1px var(--edge);}
  [data-testid="stSidebar"] {background: linear-gradient(180deg, var(--glass-top), var(--glass)); border-right: 1px solid var(--edge);}
  [class*="st-key-page_head"], [data-testid="stMetric"], [data-testid="stExpander"] details, [data-testid="stFileUploaderDropzone"],
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label, [data-testid="stBaseButton-secondary"] {
     background: linear-gradient(180deg, var(--glass-top), var(--glass) 52%%, var(--glass-low)); border: 1px solid var(--edge);
     box-shadow: inset 0 1px 0 var(--shine), 0 6px 20px var(--shadow);}
  [class*="st-key-page_head"] {background: linear-gradient(180deg, var(--shine), transparent 50%%),
     linear-gradient(90deg, color-mix(in srgb, var(--page) 42%%, transparent), var(--glass) 75%%);}

  /* gloss: the bright upper half of an Aero button */
  [class*="st-key-page_head"] h1 span[role="img"], [data-testid="stBaseButton-primary"] {
     background: linear-gradient(180deg, rgba(255,255,255,.30), rgba(255,255,255,.08) 49%%, transparent 51%%), var(--fill);
     border: 1px solid color-mix(in srgb, var(--fill) 70%%, #fff);
     box-shadow: inset 0 1px 0 rgba(255,255,255,.45), 0 4px 16px color-mix(in srgb, var(--fill) 45%%, transparent);}
  [data-testid="stBaseButton-primary"] {--fill: var(--button); color: #fff;}
  [class*="st-key-page_head"] h1 span[role="img"] {--fill: var(--page);}
  [data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-secondary"]:hover {filter: brightness(1.1);}
  [data-testid="stBaseButton-secondary"]:hover {border-color: var(--page); color: inherit;}
  [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked),
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) {
     background: linear-gradient(180deg, color-mix(in srgb, var(--page) 48%%, transparent), color-mix(in srgb, var(--page) 24%%, transparent));
     border-color: var(--page); box-shadow: inset 0 1px 0 var(--shine), 0 0 16px color-mix(in srgb, var(--page) 35%%, transparent);}
</style>
"""

# Glass on dark and on light: base colour, panel shades, edge, top highlight, shadow, strength of the light behind.
GLASS = {
    True: "--base: #0b1530; --glass-top: rgba(150,180,240,.17); --glass: rgba(120,150,215,.09); --glass-low: rgba(120,150,215,.05);"
          " --edge: rgba(165,195,255,.20); --shine: rgba(255,255,255,.14); --shadow: rgba(0,0,0,.28); --button: #2563eb;",
    False: "--base: #eef5fd; --glass-top: rgba(255,255,255,.95); --glass: rgba(255,255,255,.62); --glass-low: rgba(255,255,255,.45);"
           " --edge: rgba(90,130,190,.28); --shine: rgba(255,255,255,.85); --shadow: rgba(50,90,150,.10); --button: #2563eb;",
}


def is_dark() -> bool:
    return getattr(st.context.theme, "type", None) == "dark"


def apply(page: str) -> None:
    dark = is_dark()
    st.markdown(CSS % {"page": PAGE_LOOK[page][1 if dark else 2], "good": "#0aac23" if dark else "#008a17",
                       "warn": "#f2a600" if dark else "#a66e00",
                       "glass": GLASS[dark], "glow": "34%" if dark else "26%"}, unsafe_allow_html=True)


def menu_label(page: str) -> str:
    return f":material/{PAGE_LOOK[page][0]}: {page}"


def page_title(page: str) -> None:
    with st.container(key="page_head"):
        st.title(menu_label(page))


def problem_card(place, label: str, count: int | None, help: str) -> None:
    """A number card that is green at 0 and amber above it; None (not checked) stays neutral."""
    state = "none" if count is None else "warn" if count else "good"
    with place.container(key=f"card_{state}_{label}"):
        st.metric(label, "–" if count is None else f"{count:,}", help=help)
