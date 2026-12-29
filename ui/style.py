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
  /* light-dark(light, dark): the browser picks, so a switch of the theme shows at once */
  :root {--page: %(page)s; --good: light-dark(#008a17, #34d17b); --warn: light-dark(#a66e00, #f5b83d);
     --ink: light-dark(#18181b, #ededef); --quiet: light-dark(#63636b, #a0a0a8);
     --line: light-dark(rgba(0,0,0,.10), rgba(255,255,255,.09)); --card: light-dark(#ffffff, #121214);
     --hover: light-dark(rgba(0,0,0,.035), rgba(255,255,255,.04)); --raised: light-dark(rgba(0,0,0,.06), rgba(255,255,255,.08));
     --chosen: light-dark(#ffffff, #2a2a2f);}
  .block-container {padding-top: 3rem; max-width: 1180px;}
  h1, h2, h3 {letter-spacing: -.022em;}
  textarea[aria-label="SQL"] {font-family: "Cascadia Code", Consolas, monospace; font-size: .85rem;}
  [data-testid="stHeader"] {background: transparent;}

  /* Streamlit's own menu, reduced to its light/dark switch */
  [data-testid="stMainMenuButton"] svg {display: none;}
  [data-testid="stMainMenuButton"]::before {content: "contrast"; font: 400 1.25rem/1 "Material Symbols Rounded"; color: var(--quiet);
     font-feature-settings: "liga";}
  [data-testid="stMainMenuButton"]:hover::before {color: var(--ink);}
  [data-testid="stMainMenuDivider"], [data-testid="stMainMenuItem-print"], [data-testid="stMainMenuItem-recordScreencast"],
  [data-testid="stMainMenuPopover"] > div > :not([data-testid="stMainMenuList"]) {display: none;}

  [class*="st-key-follow_theme"] {display: none;}      /* no gap for the invisible part of follow_theme() */

  /* While Python works, the page still shows the old numbers and choices: cover it, so that nothing can be clicked. Only
     after 0.4 s, otherwise every quick click would flash. Streamlit marks the page itself (data-test-script-state). */
  @keyframes work-show {to {visibility: visible; opacity: 1;}}
  @keyframes work-turn {to {rotate: 360deg;}}
  [data-testid="stApp"][data-test-script-state="running"][data-test-connection-state="CONNECTED"]::before,
  [data-testid="stApp"][data-test-script-state="running"][data-test-connection-state="CONNECTED"]::after {position: fixed;
     z-index: 2000000; visibility: hidden; opacity: 0;}
  [data-testid="stApp"][data-test-script-state="running"][data-test-connection-state="CONNECTED"]::before {content: "Working on it…";
     inset: 0; display: grid; place-items: center; padding-top: 5.5rem; cursor: progress; color: var(--ink); font-size: .95rem;
     background: light-dark(rgba(255,255,255,.72), rgba(10,10,11,.72)); animation: work-show .15s .4s forwards;}
  [data-testid="stApp"][data-test-script-state="running"][data-test-connection-state="CONNECTED"]::after {content: "";
     top: calc(50%% - 1.1rem); left: calc(50%% - 1.1rem); width: 2.2rem; height: 2.2rem; border-radius: 50%%; box-sizing: border-box;
     border: 3px solid var(--line); border-top-color: var(--page); animation: work-show .15s .4s forwards, work-turn .8s linear infinite;}

  /* help: small and quiet */
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {font-size: .78rem; line-height: 1.45;}
  [data-testid="stTooltipIcon"] svg {width: .72rem; height: .72rem; opacity: .55;}

  /* page header: a plain title, the icon in the colour of the page */
  [class*="st-key-page_head"] {padding-bottom: 1rem; margin-bottom: .4rem; border-bottom: 1px solid var(--line);}
  [class*="st-key-page_head"] h1 {padding: 0; margin: 0; font-size: 1.6rem; display: flex; align-items: center;}
  [class*="st-key-page_head"] [data-testid="stMarkdownContainer"] {margin: 0;}
  [class*="st-key-page_head"] h1 span[role="img"] {color: var(--page); font-size: 1.5rem; margin-right: .6rem; line-height: 1;}

  /* menu */
  [data-testid="stSidebar"] {border-right: 1px solid var(--line);}
  [data-testid="stSidebar"] h1 {font-size: 1.05rem; padding: 0 0 .5rem .65rem;}
  [data-testid="stSidebar"] [role="radiogroup"] {gap: 1px; width: 100%%;}
  [data-testid="stSidebar"] [role="radiogroup"] > div {width: 100%%;}
  [data-testid="stSidebar"] [role="radiogroup"] label {width: 100%%; padding: .38rem .65rem; border-radius: 7px; margin: 0;}
  [data-testid="stSidebar"] [role="radiogroup"] label p {display: flex; align-items: center; font-size: .875rem; color: var(--quiet);}
  [data-testid="stSidebar"] [role="radiogroup"] label span[role="img"] {margin-right: .6rem; font-size: 1.1rem;}
  [data-testid="stSidebar"] [role="radiogroup"] label:hover {background: var(--hover);}
  [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background: var(--raised);}
  [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {color: var(--ink); font-weight: 500;}
  [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) span[role="img"] {color: var(--page);}

  /* a choice between a few options: one bar with the chosen part raised, no circles */
  [data-testid="stRadio"] label[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {display: none;}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] {gap: 2px; width: fit-content; padding: 3px; border-radius: 9px;
     background: var(--hover); border: 1px solid var(--line);}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label {margin: 0; padding: .25rem .8rem; border-radius: 6px;}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label p {font-size: .84rem; color: var(--quiet);}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) {background: var(--chosen);
     box-shadow: 0 1px 2px rgba(0,0,0,.18);}
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) p,
  [data-testid="stMain"] [data-testid="stRadio"] [role="radiogroup"] label:hover p {color: var(--ink);}
  [role="radiogroup"] label:has(input:focus-visible) {outline: 2px solid var(--page); outline-offset: 1px;}

  /* number cards */
  [data-testid="stMetric"] {padding: .85rem 1rem; border-radius: 10px; border: 1px solid var(--line); background: var(--card);}
  [data-testid="stMetricLabel"] p {font-size: .8rem; color: var(--quiet);}
  [data-testid="stMetricValue"] {font-size: 1.95rem; font-weight: 600; letter-spacing: -.03em; font-variant-numeric: tabular-nums;}
  [class*="st-key-card_good"] [data-testid="stMetricValue"] {color: var(--good);}
  [class*="st-key-card_warn"] [data-testid="stMetricValue"] {color: var(--warn);}

  /* buttons: the main one is black on white (white on black in the light theme) */
  [data-testid="stBaseButton-primary"] {background: var(--ink); color: var(--card); border: 1px solid var(--ink);}
  [data-testid="stBaseButton-primary"]:hover {background: var(--ink); color: var(--card); border-color: var(--ink); opacity: .86;}
  [data-testid="stBaseButton-secondary"] {background: var(--card); border: 1px solid var(--line);}
  [data-testid="stBaseButton-secondary"]:hover {background: var(--raised); border-color: var(--line); color: inherit;}

  /* charts, tabs, chosen columns */
  [data-testid="stMultiSelect"] [data-tag] {background: var(--chosen); color: var(--ink); border: 1px solid var(--line);}
  [data-testid="stMultiSelect"] [data-tag] button {color: var(--quiet);}
  [data-testid="stVegaLiteChart"] {border-radius: 10px; overflow: hidden; box-shadow: 0 0 0 1px var(--line);}
  [data-testid="stTabs"] [role="tab"] p {font-size: .875rem;}
  [data-testid="stTabs"] [role="tab"][aria-selected="true"], [data-testid="stTabs"] [role="tab"][aria-selected="true"] p
     {color: var(--ink); font-weight: 500;}
  [data-testid="stTabs"] .react-aria-SelectionIndicator {background: var(--page) !important;}
</style>
"""

# Asks for a rerun when the browser's theme is not the one Python drew the charts for. Streamlit switches the theme in the
# browser only, without a rerun, so the charts would keep the colours of the old theme.
FOLLOW_THEME = """
let asked = null;
export default function({data, setTriggerValue}) {
  const app = document.querySelector('[data-testid="stApp"]');
  const check = () => {
    const now = getComputedStyle(app).colorScheme;
    if (now === data.drawn) asked = null;
    else if (now !== asked) { asked = now; setTriggerValue("theme", now); }
  };
  const watch = new MutationObserver(check);
  watch.observe(app, {attributes: true, attributeFilter: ["class"]});
  check();
  return () => watch.disconnect();
}
"""


def is_dark() -> bool:
    return getattr(st.context.theme, "type", None) == "dark"


def follow_theme() -> None:
    """Rerun when the user switches between light and dark: for pages whose colours are chosen in Python (charts)."""
    st.components.v2.component("follow_theme", js=FOLLOW_THEME)(
        key="follow_theme", data={"drawn": "dark" if is_dark() else "light"}, on_theme_change=lambda: None)


def apply(page: str) -> None:
    _, dark, light = PAGE_LOOK[page]
    st.markdown(CSS % {"page": f"light-dark({light}, {dark})"}, unsafe_allow_html=True)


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
