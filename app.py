"""
app.py — Universal Product Scraper · Streamlit Application
Build: 2026-streamlit-v1

Launch with:
    streamlit run app.py

Architecture:
    app.py                   — entry point, session state, action dispatch
    components/sidebar.py    — sidebar UI
    components/tabs.py       — main content tabs
    browser/manager.py       — Playwright BrowserContext pool
    browser/js_payloads.py   — JS snippets injected into pages
    scrapers/orchestrator.py — smart scraper dispatch
    architecture/detector.py — site architecture detection
    pagination/engine.py     — universal pagination engine
    ci/monitor.py            — SQLite CI monitoring (unchanged from original)
    ai/enrichment.py         — OpenAI enrichment pipeline
    exports/csv_exporter.py  — CSV serialisation
    config/settings.py       — central configuration
    utils/helpers.py         — shared utilities
    utils/logging_config.py  — in-memory log capture
"""
import sys
import os
import logging


import streamlit as st

# ── Path setup ─────────────────────────────────────────────────────────────────
# Allow imports from any sub-package without installing as a package.
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

# ── Logging ────────────────────────────────────────────────────────────────────
from utils.logging_config import setup_logging
setup_logging(logging.DEBUG)
logger = logging.getLogger(__name__)

# ── Page config (MUST be first Streamlit call) ─────────────────────────────────
st.set_page_config(
    page_title="Universal Product Scraper",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Imports ────────────────────────────────────────────────────────────────────
from config.settings import BUILD_VERSION, OPENAI_API_KEY
from browser.manager import BrowserManager
from browser.js_payloads import MANUAL_PICK_JS, MANUAL_SCRAPE_JS, RESET_MANUAL_JS
from scrapers.orchestrator import ScraperOrchestrator
from pagination.engine import PaginationEngine
from ci.monitor import generate_changes, compute_hash, get_change_history, get_all_domains
from ai.enrichment import enrich_batch, analyze_change_intelligence
from utils.helpers import extract_domain, build_snapshot_items, dedup
from components.sidebar import render_sidebar
from components.tabs import (
    render_products_tab, render_ai_tab, render_ci_tab,
    render_history_tab, render_logs_tab, render_architecture_tab, render_debug_tab,
)

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [data-testid="stAppViewContainer"] {
    font-family: 'Inter', sans-serif !important;
    background: linear-gradient(135deg, #f0f4ff 0%, #faf0ff 50%, #fff0f6 100%) !important;
}

[data-testid="stSidebar"] > div:first-child {
    background: linear-gradient(180deg, #3730a3 0%, #6d28d9 60%, #9333ea 100%) !important;
}

/* Force ALL sidebar text white - wildcard catches every element */
[data-testid="stSidebar"] * {
    color: #ffffff !important;
}

/* Override inputs back to readable */
[data-testid="stSidebar"] input {
    background: rgba(255,255,255,0.18) !important;
    color: #ffffff !important;
    border: 1px solid rgba(255,255,255,0.45) !important;
    border-radius: 8px !important;
}
[data-testid="stSidebar"] input::placeholder { color: rgba(255,255,255,0.6) !important; }

/* Sidebar button styling */
[data-testid="stSidebar"] button {
    background: rgba(255,255,255,0.15) !important;
    border: 1.5px solid rgba(255,255,255,0.4) !important;
    border-radius: 10px !important;
    width: 100% !important;
}
[data-testid="stSidebar"] button:hover {
    background: rgba(255,255,255,0.3) !important;
}

/* Select box in sidebar */
[data-testid="stSidebar"] select,
[data-testid="stSidebar"] [data-baseweb="select"] * {
    background: rgba(255,255,255,0.15) !important;
    color: #ffffff !important;
}

[data-testid="stHeader"] {
    background: rgba(255,255,255,0.8) !important;
    backdrop-filter: blur(10px) !important;
    border-bottom: 1px solid rgba(99,102,241,0.15) !important;
}

div.stButton > button {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    border: none !important;
    border-radius: 10px !important;
    color: #ffffff !important;
}
div.stButton > button * { color: #ffffff !important; }
div.stButton > button:hover {
    background: linear-gradient(135deg, #4f46e5, #7c3aed) !important;
    box-shadow: 0 4px 16px rgba(99,102,241,0.4) !important;
}

div[data-testid="metric-container"] {
    background: linear-gradient(135deg, #ffffff, #f5f3ff) !important;
    border: 1px solid rgba(99,102,241,0.2) !important;
    border-radius: 14px !important;
    padding: 14px !important;
    box-shadow: 0 2px 10px rgba(99,102,241,0.08) !important;
}
div[data-testid="metric-container"] label { color: #6366f1 !important; font-weight: 600 !important; }
div[data-testid="metric-container"] [data-testid="stMetricValue"] { color: #1e1b4b !important; font-weight: 700 !important; }

.stTabs [data-baseweb="tab-list"] {
    background: rgba(255,255,255,0.9) !important;
    border-radius: 12px !important;
    padding: 4px !important;
    border: 1px solid rgba(99,102,241,0.15) !important;
    gap: 4px !important;
}
.stTabs [data-baseweb="tab"] { border-radius: 8px !important; color: #6b7280 !important; }
.stTabs [data-baseweb="tab"][aria-selected="true"] {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    color: #ffffff !important;
}
.stTabs [data-baseweb="tab"][aria-selected="true"] * { color: #ffffff !important; }

.stTextInput input {
    background: #ffffff !important;
    border: 1.5px solid #e0e7ff !important;
    border-radius: 10px !important;
    color: #1e1b4b !important;
}
.stTextInput input:focus {
    border-color: #6366f1 !important;
    box-shadow: 0 0 0 3px rgba(99,102,241,0.15) !important;
}

.stDataFrame { border: 1px solid rgba(99,102,241,0.18) !important; border-radius: 12px !important; }
div[data-testid="stNotification"], div.stAlert { border-radius: 10px !important; }
hr { border-color: rgba(99,102,241,0.12) !important; }
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: #f0f4ff; }
::-webkit-scrollbar-thumb { background: linear-gradient(#6366f1, #a855f7); border-radius: 3px; }
div.stDownloadButton > button {
    background: linear-gradient(135deg, #0ea5e9, #6366f1) !important;
    color: #ffffff !important;
}
div.stDownloadButton > button * { color: #ffffff !important; }
</style>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# SESSION STATE INITIALISATION
# ══════════════════════════════════════════════════════════════════════════════

def _init_state():
    defaults = {
        "url":                    "",
        "headless":               False,
        "channel":                "chromium",
        "browser_ready":          False,
        "page_ready":             False,
        "scraped_items":          [],
        "ai_enriched_items":      [],
        "detected_changes":       [],
        "ai_change_intelligence": [],
        "architecture_profile":   None,
        "status":                 "Idle",
        "page_screenshot":        None,
        "page_title":             "",
        "enrichment_progress":    0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Singletons -- survive Streamlit reruns via session_state
    # BrowserManager is created but NOT started here -- Playwright starts lazily
    # when the user clicks Open Page.  Starting eagerly caused a 60s hang on
    # Windows Store Python because orphaned threads from failed attempts block
    # the next _ready.wait(timeout=60).
    if "browser" not in st.session_state:
        st.session_state["browser"]       = BrowserManager()
        st.session_state["browser_ready"] = False
        st.session_state.pop("browser_error", None)

    if "orchestrator" not in st.session_state:
        st.session_state["orchestrator"] = ScraperOrchestrator()

    if "pagination_engine" not in st.session_state:
        st.session_state["pagination_engine"] = PaginationEngine()


_init_state()
bm:    BrowserManager      = st.session_state["browser"]
orch:  ScraperOrchestrator  = st.session_state["orchestrator"]
pag:   PaginationEngine     = st.session_state["pagination_engine"]
state  = st.session_state


# ══════════════════════════════════════════════════════════════════════════════
# CI HELPER
# ══════════════════════════════════════════════════════════════════════════════

def _run_ci():
    """Run CI monitoring on current scraped_items and update state."""
    items = state["scraped_items"]
    url   = state["url"]
    if not items or not url:
        return
    domain  = extract_domain(url)
    snap    = build_snapshot_items(items, compute_hash)
    changes = generate_changes(domain, snap)
    logger.info(f"[ci] {len(changes)} changes for {domain}")

    state["detected_changes"] = []
    for c in changes:
        if c.strip().startswith(("NEW:", "REMOVED:", "RENAMED:")):
            import re
            m    = re.search(r'(?:NEW|REMOVED|RENAMED):\s+"?([^"→\n]+)', c)
            name = m.group(1).strip() if m else ""
            link = next((i["link"] for i in items if i["name"] == name), url)
            state["detected_changes"].append((c, link))


# ══════════════════════════════════════════════════════════════════════════════
# ACTION HANDLERS
# ══════════════════════════════════════════════════════════════════════════════

def handle_open_page():
    url = state["url"].strip()
    if not url:
        st.warning("Enter a URL first.")
        return
    with st.spinner("Opening browser…"):
        try:
            # Lazy-start Playwright on first use
            if not bm.is_ready:
                bm.start(channel=state.get("channel", "chromium"))
                state["browser_ready"] = True
            msg = bm.navigate(url, headless=state["headless"])
            state["page_ready"] = True
            state["status"]     = msg
            logger.info(f"[action] open_page: {msg}")
            # Capture screenshot for in-app preview
            try:
                state["page_screenshot"] = bm.take_screenshot(full_page=False)
                state["page_title"]      = bm.get_page_title()
            except Exception as ss_exc:
                logger.warning(f"[action] screenshot failed: {ss_exc}")
                state["page_screenshot"] = None
            st.success(msg)
        except Exception as exc:
            import traceback as _tb
            err      = str(exc)
            full_err = _tb.format_exc()
            state["status"]     = f"Error: {err}"
            state["page_ready"] = False
            logger.error(f"[action] open_page error:\n{full_err}")
            st.error(err)
            with st.expander("Traceback", expanded=False):
                st.code(full_err, language="python")


def handle_expand_pages():
    if not bm.has_page:
        st.warning("Open a page first.")
        return
    with st.spinner("Running universal pagination expansion…"):
        try:
            rounds = pag.expand(bm.page, strategy="auto")
            rounds += pag.expand_tabs_and_accordions(bm.page)
            msg = f"Expansion complete ({rounds} extra rounds)"
            state["status"] = msg
            logger.info(f"[action] expand_pages: {msg}")
            st.success(msg)
        except Exception as exc:
            logger.error(f"[action] expand_pages error: {exc}")
            st.error(str(exc))


def handle_auto_scrape():
    if not bm.has_page:
        st.warning("Open a page first.")
        return
    url = state["url"].strip()
    progress_bar = st.progress(0, text="Detecting architecture…")
    try:
        items, profile = orch.scrape(bm.page, url)
        progress_bar.progress(70, text=f"Scraped {len(items)} items, running CI…")
        state["scraped_items"]       = items
        state["architecture_profile"] = profile
        _run_ci()
        progress_bar.progress(100, text="Done")
        msg = f"Smart scrape complete — {len(items)} items ({profile.scraper_strategy})"
        state["status"] = msg
        logger.info(f"[action] auto_scrape: {msg}")
        st.success(msg)
    except Exception as exc:
        logger.error(f"[action] auto_scrape error: {exc}")
        st.error(str(exc))
    finally:
        progress_bar.empty()


def handle_manual_pick():
    if not bm.has_page:
        st.warning("Open a page first.")
        return
    try:
        bm._run(bm._page_r.evaluate, MANUAL_PICK_JS)
        state["status"] = "Manual picker active — click any element in the browser"
        st.info("✅ **Manual picker activated!**  "
                "Click any product element in the browser window.  "
                "Then click **Manual Scrape** here to collect the results.")
        logger.info("[action] manual_pick: activated")
    except Exception as exc:
        logger.error(f"[action] manual_pick error: {exc}")
        st.error(str(exc))


def handle_manual_scrape():
    if not bm.has_page:
        st.warning("Open a page first.")
        return
    try:
        new_items = bm._run(bm._page_r.evaluate, MANUAL_SCRAPE_JS) or []
        existing  = {(i["name"], i["link"]) for i in state["scraped_items"]}
        added     = 0
        for item in new_items:
            k = (item.get("name", ""), item.get("link", ""))
            if k not in existing and k[0]:
                state["scraped_items"].append(item)
                existing.add(k)
                added += 1
        _run_ci()
        msg = f"Manual scrape — added {added} items (total {len(state['scraped_items'])})"
        state["status"] = msg
        logger.info(f"[action] manual_scrape: {msg}")
        st.success(msg)
    except Exception as exc:
        logger.error(f"[action] manual_scrape error: {exc}")
        st.error(str(exc))


def handle_reset_picker():
    if not bm.has_page:
        return
    try:
        bm._run(bm._page_r.evaluate, RESET_MANUAL_JS)
        st.success("Manual picker reset (scraped results preserved)")
        logger.info("[action] reset_picker")
    except Exception as exc:
        st.error(str(exc))


def handle_scrape_schneider():
    """A–Z Schneider catalogue scrape — all PW calls run on worker thread."""
    if not bm.has_page:
        st.warning("Open the Schneider A–Z page first.")
        return
    import re
    from urllib.parse import quote

    BLACKLIST = {
        "cookie","login","register","support","privacy","terms","search",
        "menu","home","products","software","solutions","services",
        "company","window","uxa","opens in new window","filter","range","brand",
    }

    def ok(t):
        t = (t or "").strip()
        if len(t) < 4 or len(t) > 60: return False
        if re.fullmatch(r"[A-Z]", t):  return False
        if any(b in t.lower() for b in BLACKLIST): return False
        return not t.isdigit()

    # ── Phase 1: collect product names — runs entirely on PW worker thread ──
    def _collect_names(pg):
        pg.wait_for_timeout(4_000)
        texts = []
        for li in pg.query_selector_all("li"):
            try:
                t = li.inner_text() or ""
            except Exception:
                continue
            if "\n" not in t and ok(t):
                texts.append(t.strip())
        return sorted(set(texts))

    with st.spinner("Collecting product names from page…"):
        names = bm._run(_collect_names, bm._page_r)

    if not names:
        st.warning("No product names found. Make sure you are on the Schneider A-Z catalogue page.")
        return

    # ── Phase 2: resolve each name to a product URL — one _run per name ──
    results = []
    prog = st.progress(0, text=f"Resolving 0 / {len(names)}…")

    def _resolve(pg, search_url):
        """Navigate to search URL and return first product href found."""
        pg.goto(search_url, wait_until="domcontentloaded", timeout=30_000)
        pg.wait_for_timeout(2_500)
        for a in pg.query_selector_all("a"):
            try:
                href = a.get_attribute("href") or ""
            except Exception:
                continue
            if "/product-range/" in href or "/product/" in href:
                return href
        return None

    for i, name in enumerate(names, 1):
        prog.progress(i / len(names), text=f"Resolving {i}/{len(names)}: {name}")
        try:
            search_url = f"https://www.se.com/in/en/search/{quote(name)}"
            href = bm._run(_resolve, bm._page_r, search_url)
            if href:
                results.append({
                    "name": name,
                    "link": href if href.startswith("http") else "https://www.se.com" + href,
                })
        except Exception as e:
            logger.warning(f"[schneider] resolve failed for {name!r}: {e}")
            continue

    prog.empty()
    state["scraped_items"] = results
    # Refresh screenshot after all the navigation
    try:
        state["page_screenshot"] = bm.take_screenshot(full_page=False)
    except Exception:
        pass
    _run_ci()
    msg = f"Schneider A-Z complete — {len(results)} items"
    state["status"] = msg
    logger.info(f"[action] schneider: {msg}")
    st.success(msg)


def handle_ai_enrich():
    items = state["scraped_items"]
    if not items:
        st.warning("No items to enrich. Scrape first.")
        return
    if not OPENAI_API_KEY:
        st.error("OPENAI_API_KEY environment variable not set.")
        return

    state["ai_enriched_items"] = []
    prog = st.progress(0, text=f"Enriching 0 / {len(items)}")
    done_count = [0]

    def on_done(idx, result):
        done_count[0] += 1
        prog.progress(done_count[0] / len(items),
                      text=f"Enriching {done_count[0]} / {len(items)}")

    with st.spinner("Running AI enrichment…"):
        enriched = enrich_batch(items, on_item_done=on_done)

    state["ai_enriched_items"] = enriched
    prog.empty()
    msg = f"AI enrichment complete — {len(enriched)} items"
    state["status"] = msg
    logger.info(f"[action] ai_enrich: {msg}")
    st.success(msg)


def handle_analyze_changes():
    changes = state["detected_changes"]
    if not changes:
        st.warning("No changes detected. Run a scrape first.")
        return

    state["ai_change_intelligence"] = []
    prog    = st.progress(0, text="Preparing change intelligence…")
    page    = bm.page
    inputs  = []

    def _fetch_page_text(pg, url):
        pg.goto(url, wait_until="domcontentloaded", timeout=60_000)
        pg.wait_for_timeout(1_500)
        return pg.inner_text("body")[:10_000]

    for ct, lnk in changes:
        pc = ""
        if lnk and bm.has_page:
            try:
                pc = bm._run(_fetch_page_text, bm._page_r, lnk)
            except Exception:
                pc = "Unable to retrieve page content."
        inputs.append((ct, pc, lnk))

    for i, (ct, pc, lnk) in enumerate(inputs):
        prog.progress((i + 1) / len(inputs), text=f"Analyzing change {i+1}/{len(inputs)}")
        intel = analyze_change_intelligence(ct, pc, lnk)
        state["ai_change_intelligence"].append({"change": ct, "url": lnk, "intelligence": intel})

    prog.empty()
    msg = f"Change intelligence complete — {len(inputs)} items"
    state["status"] = msg
    logger.info(f"[action] analyze_changes: {msg}")
    st.success(msg)


def handle_reload_schema():
    from config import settings
    import importlib
    importlib.reload(settings)
    st.success("Enrichment schema reloaded from enrichment_config.json")
    logger.info("[action] reload_schema")


def handle_reset_app():
    state["scraped_items"]          = []
    state["ai_enriched_items"]      = []
    state["detected_changes"]       = []
    state["ai_change_intelligence"] = []
    state["architecture_profile"]   = None
    state["url"]                    = ""
    state["status"]                 = "Reset complete"
    state["page_ready"]             = False
    state["page_screenshot"]        = None
    state["page_title"]             = ""
    logger.info("[action] reset_app")
    st.success("Session reset.")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN LAYOUT
# ══════════════════════════════════════════════════════════════════════════════

# Render sidebar and capture triggered actions
actions = render_sidebar(state)

# Dispatch actions
ACTION_MAP = {
    "open_page":      handle_open_page,
    "expand_pages":   handle_expand_pages,
    "auto_scrape":    handle_auto_scrape,
    "manual_pick":    handle_manual_pick,
    "manual_scrape":  handle_manual_scrape,
    "reset_picker":   handle_reset_picker,
    "scrape_schneider": handle_scrape_schneider,
    "ai_enrich":      handle_ai_enrich,
    "analyze_changes": handle_analyze_changes,
    "reload_schema":  handle_reload_schema,
    "reset_app":      handle_reset_app,
}

for action_key, handler in ACTION_MAP.items():
    if actions.get(action_key):
        handler()
        st.rerun()

# ── Top status bar ─────────────────────────────────────────────────────────────
status     = state.get("status", "Idle")
n_items    = len(state.get("scraped_items", []))
n_enriched = len(state.get("ai_enriched_items", []))
n_changes  = len(state.get("detected_changes", []))

col1, col2, col3, col4 = st.columns(4)
_status_short = status[:60] + ("…" if len(status) > 60 else "")
col1.metric("Status", _status_short)
col2.metric("Scraped Items", n_items)
col3.metric("AI Enriched",   n_enriched)
col4.metric("CI Changes",    n_changes)

# Show full error inline when status starts with Error
if status.startswith("Error:"):
    with st.expander("Full error details", expanded=True):
        st.code(status, language="text")

st.divider()

# Main tabs
tab_names = [
    "\U0001f4e6 Products",
    "\U0001f916 AI Enrichment",
    "\U0001f50d CI Monitoring",
    "\U0001f4dc History",
    "\U0001f4cb Logs",
    "\U0001f3d7 Architecture",
    "\U0001f41b Debug Console",
]

(tab_products, tab_ai, tab_ci,
 tab_history, tab_logs, tab_arch, tab_debug) = st.tabs(tab_names)

with tab_products:
    render_products_tab(state, bm)

with tab_ai:
    render_ai_tab(state)

with tab_ci:
    render_ci_tab(state)

with tab_history:
    render_history_tab(state)

with tab_logs:
    render_logs_tab(state)

with tab_arch:
    render_architecture_tab(state)

with tab_debug:
    render_debug_tab(state)
