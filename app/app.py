"""
app.py - the Aproniche vegetarian-substitution demo (one Streamlit page).

Run it from the project folder, with .venv activated:
    streamlit run app\app.py

In plain English: Streamlit turns this ordinary Python script into a web page.
Every time you click or type something, Streamlit re-runs the WHOLE script from
top to bottom and redraws the page. All the real work (reasoning, SPARQL,
substitutions, explanations) happens in core.py, exactly as in notebook 06;
this file only displays it.

Look and feel:
  - colors come from .streamlit/config.toml (deep green, sage, warm cream,
    tomato red), plus a little CSS below for the banner, cards and lists;
  - icons are Google "Material Symbols", written like ":material/eco:";
  - the sidebar has search (title, ingredient), a verdict filter and a
    "hidden ingredient" switch.
"""

import html
import json
import sys
from pathlib import Path

import streamlit as st

# This file lives in app/, but config.py and core.py live one folder up.
# We tell Python to look there too, so the imports below work.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

import config  # noqa: E402  (must come after the sys.path line above)
import core    # noqa: E402

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
LOGO_FILE = ASSETS_DIR / "logo.svg"   # leaf + "Aproniche" wordmark
ICON_FILE = ASSETS_DIR / "icon.svg"   # leaf only (browser tab, collapsed sidebar)

VERDICT_OPTIONS = ["vegetarian", "not vegetarian", "unknown"]

# How each verdict looks: its label, Material icon, and badge color.
VERDICT_STYLE = {
    "vegetarian": {"label": "Vegetarian", "icon": ":material/eco:", "color": "green"},
    "not vegetarian": {"label": "Not vegetarian", "icon": ":material/block:", "color": "red"},
    "unknown": {"label": "Unknown", "icon": ":material/help:", "color": "gray"},
}

# The page's extra styling. Colors match .streamlit/config.toml:
# green #2F6B3B, sage #E3ECDD, cream #FBF8F1, tomato #D64933, charcoal #1E2B22.
CUSTOM_CSS = """
<style>
.hero {
    background: linear-gradient(120deg, #2F6B3B 0%, #4E8A5A 100%);
    color: #FFFFFF; border-radius: 16px; padding: 1.4rem 1.8rem; margin-bottom: 0.4rem;
}
.hero h1 { color: #FFFFFF; font-size: 1.9rem; margin: 0; padding: 0; }
.hero p { margin: 0.35rem 0 0 0; opacity: 0.92; font-size: 1.02rem; }
.hero .steps { margin-top: 0.8rem; }
.hero .step {
    display: inline-block; background: rgba(255,255,255,0.16); border-radius: 999px;
    padding: 0.18rem 0.75rem; margin: 0 0.35rem 0.35rem 0; font-size: 0.85rem;
}
.ing-list { margin: 0.2rem 0 0.2rem 0; }
.ing-list.grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 0.45rem;
}
.ing-list.grid .ing { margin-bottom: 0; }
.ing {
    display: flex; align-items: flex-start; gap: 0.7rem; padding: 0.5rem 0.65rem;
    border-radius: 10px; margin-bottom: 0.3rem; background: #FFFFFF; border: 1px solid #E4EADF;
}
.ing.swapped { background: #EEF6EC; border-color: #B9D5B4; }
.ing.nonveg { background: #FCEFEC; border-color: #F1C7BE; }
.dot { width: 0.8rem; height: 0.8rem; border-radius: 50%; margin-top: 0.32rem; flex-shrink: 0; }
.dot.veg { background: #3C8D4F; }
.dot.nonveg { background: #D64933; }
.dot.unknown { background: #A3A79C; }
.ing-name { font-weight: 600; color: #1E2B22; }
.ing-name s { color: #9A6B62; font-weight: 400; }
.ing-sub { font-size: 0.82rem; color: #5B6B5E; }
.chain {
    background: #FFFFFF; border: 1px solid #E4EADF; border-left: 4px solid #D64933;
    border-radius: 10px; padding: 0.55rem 0.8rem; margin-bottom: 0.45rem; font-size: 0.93rem;
}
.chain.unknown { border-left-color: #A3A79C; }
.chain .arrow { color: #2F6B3B; font-weight: 700; padding: 0 0.3rem; }
.chain .first { font-weight: 600; }
.footer { text-align: center; color: #6B776D; font-size: 0.82rem; margin-top: 1.5rem; }
</style>
"""


# ---------------------------------------------------------------------------
# Loading (done ONCE, not on every click)
# ---------------------------------------------------------------------------

def load_everything():
    """
    In plain English: loads the project ontology (and runs the reasoner, which
    takes a few seconds), all 150 recipes and the name -> FoodOn links. It also
    works out, once, each recipe's verdict and whether it has a hidden
    ingredient, so the sidebar filters are instant.

    Output: [project, recipes_by_id, links, verdict_by_id, hidden_by_id]
    """
    project = core.load_project()
    recipes_by_id = {}
    for recipe_file in [config.RECIPES_DEV_JSON, config.RECIPES_EVAL_JSON]:
        with open(recipe_file, "r", encoding="utf-8") as handle:
            for recipe in json.load(handle):
                recipes_by_id[recipe["id"]] = recipe
    links = core.read_links()

    verdict_by_id = {}
    hidden_by_id = {}
    for recipe_id in recipes_by_id:
        recipe_individual = project.world[config.PROJECT_IRI + "recipe_" + str(recipe_id)]
        verdict_by_id[recipe_id] = core.check_recipe(recipe_individual)
        hidden_by_id[recipe_id] = False
        for name in recipes_by_id[recipe_id]["NER"]:
            ingredient = core.ingredient_for_name(project, name, links)
            if ingredient is not None and core.uses_hidden_fact(ingredient):
                hidden_by_id[recipe_id] = True
    return [project, recipes_by_id, links, verdict_by_id, hidden_by_id]


# Because Streamlit re-runs this script on every click, we'd otherwise reload
# the ontology and re-run the reasoner every time. st.cache_resource wraps our
# function so it runs only the FIRST time; after that it hands back the same
# loaded objects instantly. (This is the same as the "@st.cache_resource"
# decorator in Streamlit's docs, written as a plain function call.)
load_everything_once = st.cache_resource(load_everything, show_spinner="Loading the ontology and running the reasoner...")


# ---------------------------------------------------------------------------
# Button actions. Streamlit runs these BEFORE redrawing the page, so the page
# already knows whether to show the vegetarian version.
# ---------------------------------------------------------------------------

def show_vegetarian_version(recipe_id: int) -> None:
    """Remember that the vegetarian version of this recipe should be shown."""
    st.session_state["vegetarian_for"] = recipe_id


def hide_vegetarian_version() -> None:
    """Forget the vegetarian version (the Reset button)."""
    st.session_state["vegetarian_for"] = None


# ---------------------------------------------------------------------------
# Small helpers: searching and building pieces of the page
# ---------------------------------------------------------------------------

def recipe_matches(recipe_id: int, title_query: str, ingredient_query: str,
                   verdict_choices: list, hidden_only: bool) -> bool:
    """
    In plain English: does this recipe pass every search box and filter in the sidebar?

    Example: recipe_matches(174886, "chowder", "", ["not vegetarian"], True) -> True
    """
    recipe = recipes_by_id[recipe_id]
    if title_query != "" and title_query not in recipe["title"].lower():
        return False
    if ingredient_query != "":
        found = False
        for name in recipe["NER"]:
            if ingredient_query in name.lower():
                found = True
        if not found:
            return False
    if verdict_by_id[recipe_id] not in verdict_choices:
        return False
    if hidden_only and not hidden_by_id[recipe_id]:
        return False
    return True


def recipe_choice_label(recipe_id: int) -> str:
    """
    In plain English: the text shown for one recipe in the results dropdown.

    Example: recipe_choice_label(174886) -> "⭐ Broccoli Chowder"
    """
    title = recipes_by_id[recipe_id]["title"]
    if recipe_id in config.SHOWCASE_RECIPE_IDS:
        return "⭐ " + title
    return title


def verdict_option_label(verdict: str) -> str:
    """The label (icon + word) for one option of the verdict filter."""
    return VERDICT_STYLE[verdict]["icon"] + " " + VERDICT_STYLE[verdict]["label"]


def show_verdict_badge(verdict: str) -> None:
    """A small colored badge with the verdict, e.g. a red "Not vegetarian"."""
    style = VERDICT_STYLE[verdict]
    st.badge(style["label"], icon=style["icon"], color=style["color"])


def ingredient_item_html(css_class: str, dot_class: str, name_html: str, sub_text: str) -> str:
    """
    In plain English: the HTML for one ingredient row (colored dot, name, small grey line).

    Example: ingredient_item_html("", "veg", "milk", "FoodOn: animal milk")
    """
    return ('<div class="ing ' + css_class + '"><span class="dot ' + dot_class + '"></span><div>'
            '<div class="ing-name">' + name_html + '</div>'
            '<div class="ing-sub">' + html.escape(sub_text) + '</div></div></div>')


def original_list_html(recipe: dict, layout_class: str) -> str:
    """
    In plain English: the original ingredient list, each with a green, red or
    grey dot and the FoodOn class it was linked to. layout_class "grid" lays
    the rows out in several columns (used when there's room); "" stacks them.
    """
    rows = ""
    for name in recipe["NER"]:
        ingredient = core.ingredient_for_name(project, name, links)
        status = core.ingredient_status(ingredient)
        if ingredient is None:
            rows = rows + ingredient_item_html("", "unknown", html.escape(name), "Not found in FoodOn")
        else:
            foodon_label = "FoodOn: " + core.label_of(core.foodon_class_of(ingredient))
            if status == "non-vegetarian":
                rows = rows + ingredient_item_html("nonveg", "nonveg", html.escape(name), foodon_label)
            else:
                rows = rows + ingredient_item_html("", "veg", html.escape(name), foodon_label)
    return '<div class="ing-list ' + layout_class + '">' + rows + "</div>"


def vegetarian_list_html(recipe: dict, result: dict) -> str:
    """
    In plain English: the new ingredient list in the recipe's own words, with
    swapped items highlighted ("~~chicken~~ → firm tofu") and their ratio.
    """
    ratio_by_substitute = {}
    for swap in result["swaps"]:
        ratio_by_substitute[swap["substitute_name"]] = swap["ratio"]

    rows = ""
    for original_name, new_name, swapped in core.rewrite_ingredient_names(recipe["NER"], result, project, links):
        if swapped:
            name_html = "<s>" + html.escape(original_name) + "</s> → " + html.escape(new_name)
            sub_text = "Swapped in · ratio " + ratio_by_substitute[new_name]
            rows = rows + ingredient_item_html("swapped", "veg", name_html, sub_text)
            continue
        status = core.ingredient_status(core.ingredient_for_name(project, original_name, links))
        if status == "unknown":
            rows = rows + ingredient_item_html("", "unknown", html.escape(new_name), "Not found in FoodOn")
        elif status == "non-vegetarian":
            rows = rows + ingredient_item_html("nonveg", "nonveg", html.escape(new_name), "No vetted substitute")
        else:
            rows = rows + ingredient_item_html("", "veg", html.escape(new_name), "Unchanged")
    return '<div class="ing-list">' + rows + "</div>"


def reason_chain_html(chain: str, css_class: str) -> str:
    """
    In plain English: draws an explanation chain as a card, with the arrows
    highlighted. Example input: "chicken broth → contains chicken meat ... → non-vegetarian"
    """
    steps = chain.split(" → ")
    pieces = '<span class="first">' + html.escape(steps[0]) + "</span>"
    for step in steps[1:]:
        pieces = pieces + '<span class="arrow">→</span>' + html.escape(step)
    return '<div class="chain ' + css_class + '">' + pieces + "</div>"


def show_final_banner(status: str) -> None:
    """The big colored verdict message under the vegetarian version."""
    if status == "vegetarian":
        st.success("**Vegetarian**: every ingredient was identified, and the reasoner found nothing "
                   "non-vegetarian.", icon=":material/verified:")
    elif status == "not vegetarian":
        st.error("**Still not vegetarian**: at least one ingredient has no vetted substitute.",
                 icon=":material/block:")
    else:
        st.warning("**Unknown**: nothing non-vegetarian was found, but some ingredient couldn't be "
                   "identified, so we can't promise it's vegetarian (open-world assumption).",
                   icon=":material/help:")


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Aproniche · Vegetarian Swap", page_icon=str(ICON_FILE), layout="wide")
st.logo(str(LOGO_FILE), icon_image=str(ICON_FILE), size="large")
st.html(CUSTOM_CSS)

project, recipes_by_id, links, verdict_by_id, hidden_by_id = load_everything_once()

# --- Sidebar: search and filters ---
with st.sidebar:
    st.markdown("#### :material/search: Find a recipe")
    title_query = st.text_input("Recipe title", placeholder="e.g. chowder", icon=":material/menu_book:")
    ingredient_query = st.text_input("Contains ingredient", placeholder="e.g. worcestershire",
                                     icon=":material/kitchen:")
    verdict_choices = st.segmented_control("Verdict", VERDICT_OPTIONS, selection_mode="multi",
                                           default=VERDICT_OPTIONS, format_func=verdict_option_label)
    if len(verdict_choices) == 0:
        verdict_choices = VERDICT_OPTIONS  # nothing selected means "don't filter"
    hidden_only = st.toggle("Only recipes with a hidden ingredient",
                            help="Broth, Worcestershire sauce, gelatin, ...: non-vegetarian "
                                 "ingredients that FoodOn's family tree alone would miss.")

    # Showcase recipes first, then everything else, keeping only the matches.
    ordered_ids = []
    for recipe_id in config.SHOWCASE_RECIPE_IDS:
        ordered_ids.append(recipe_id)
    for recipe_id in recipes_by_id:
        if recipe_id not in ordered_ids:
            ordered_ids.append(recipe_id)
    matching_ids = []
    for recipe_id in ordered_ids:
        if recipe_matches(recipe_id, title_query.lower().strip(), ingredient_query.lower().strip(),
                          verdict_choices, hidden_only):
            matching_ids.append(recipe_id)

    st.caption(str(len(matching_ids)) + " of " + str(len(recipes_by_id)) + " recipes match")
    chosen_id = None
    if len(matching_ids) > 0:
        chosen_id = st.selectbox("Results", matching_ids, format_func=recipe_choice_label)

    st.divider()
    with st.expander("How it works", icon=":material/info:"):
        st.markdown(
            "1. **Link**: each ingredient is matched to a class in **FoodOn**, a food ontology "
            "(Gemini picks from a shortlist).\n"
            "2. **Reason**: the **HermiT** reasoner decides what is non-vegetarian, using FoodOn's "
            "family tree plus our *hidden-ingredient facts* (e.g. broth contains chicken).\n"
            "3. **Check**: a **SPARQL** query lists the recipe's non-vegetarian ingredients.\n"
            "4. **Swap**: each one is replaced by a substitute Gemini proposed and the reasoner verified, "
            "then the recipe is checked again.\n\n"
            "*The LLM proposes; the ontology decides.*"
        )
    st.caption(":green[●] vegetarian · :red[●] non-vegetarian · :gray[●] unknown")

# --- Banner ---
st.html(
    '<div class="hero"><h1>Make any recipe vegetarian</h1>'
    "<p>Gemini proposes substitutes. FoodOn and an OWL reasoner decide what is vegetarian, "
    "and every decision comes with a reason.</p>"
    '<div class="steps"><span class="step">1 · Link to FoodOn</span><span class="step">2 · Reason</span>'
    '<span class="step">3 · Check with SPARQL</span><span class="step">4 · Swap &amp; re-check</span></div></div>'
)

if chosen_id is None:
    st.info("No recipes match your search. Try clearing a search box or a filter.", icon=":material/search_off:")
    st.stop()

recipe = recipes_by_id[chosen_id]
recipe_individual = project.world[config.PROJECT_IRI + "recipe_" + str(chosen_id)]
showing_vegetarian = st.session_state.get("vegetarian_for") == chosen_id

# --- Recipe header card: title, badges, source link, action buttons ---
with st.container(border=True):
    title_column, link_column = st.columns([5, 1], vertical_alignment="center")
    with title_column:
        st.subheader(recipe["title"])
        with st.container(horizontal=True):
            show_verdict_badge(verdict_by_id[chosen_id])
            if hidden_by_id[chosen_id]:
                st.badge("Hidden ingredient", icon=":material/visibility_off:", color="orange")
            if chosen_id in config.SHOWCASE_RECIPE_IDS:
                st.badge("Showcase", icon=":material/star:", color="primary")
            st.badge(str(len(recipe["NER"])) + " ingredients", icon=":material/kitchen:", color="gray")
    with link_column:
        source_url = recipe["link"]
        if not source_url.startswith("http"):
            source_url = "http://" + source_url
        st.link_button("Source", source_url, icon=":material/open_in_new:")

    with st.container(horizontal=True):
        st.button("Make it vegetarian", type="primary", icon=":material/eco:",
                  on_click=show_vegetarian_version, args=[chosen_id])
        st.button("Reset", icon=":material/restart_alt:", on_click=hide_vegetarian_version,
                  disabled=not showing_vegetarian)

# --- Ingredients: original only, or original and vegetarian side by side ---
result = None
if showing_vegetarian:
    # vegetarianize builds a NEW recipe; the original is never changed.
    result = core.vegetarianize(recipe_individual)
    original_column, vegetarian_column = st.columns(2)
    with original_column:
        with st.container(border=True):
            st.markdown("##### :material/menu_book: Original")
            show_verdict_badge(verdict_by_id[chosen_id])
            st.html(original_list_html(recipe, ""))
    with vegetarian_column:
        with st.container(border=True):
            st.markdown("##### :material/eco: Vegetarian version")
            show_verdict_badge(result["status"])
            st.html(vegetarian_list_html(recipe, result))
else:
    with st.container(border=True):
        st.markdown("##### :material/menu_book: Ingredients")
        st.html(original_list_html(recipe, "grid"))

# --- Why? The reasoner's explanation for each flagged ingredient ---
flagged_ingredients = []
unknown_names = []
for name in recipe["NER"]:
    ingredient = core.ingredient_for_name(project, name, links)
    if ingredient is None:
        unknown_names.append(name)
    elif core.is_non_vegetarian(ingredient) and ingredient not in flagged_ingredients:
        flagged_ingredients.append(ingredient)

with st.expander("Why? The reasoning behind each red and grey dot", icon=":material/psychology:"):
    if len(flagged_ingredients) == 0 and len(unknown_names) == 0:
        st.write("Every ingredient was identified in FoodOn and none is non-vegetarian.")
    chains = ""
    for ingredient in flagged_ingredients:
        chains = chains + reason_chain_html(core.explain(ingredient), "")
    for name in unknown_names:
        chains = chains + reason_chain_html(name + " → not found in FoodOn → can't be verified (unknown)", "unknown")
    if chains != "":
        st.html(chains)

# --- Swap summary and final verdict (only after the button) ---
if result is not None:
    if len(result["swaps"]) > 0:
        with st.container(border=True):
            st.markdown("##### :material/swap_horiz: Swap summary")
            swap_rows = []
            for swap in result["swaps"]:
                swap_rows.append({
                    "Original": swap["original_label"],
                    "Substitute": swap["substitute_name"],
                    "Ratio": swap["ratio"],
                    "Role": swap["role"],
                    "Tip": swap["note"],
                })
            st.dataframe(swap_rows, hide_index=True, width="stretch")
    for message in result["messages"]:
        st.warning(message, icon=":material/warning:")
    show_final_banner(result["status"])

st.html('<div class="footer">Aproniche · CPSC 583 Knowledge Representation &amp; Reasoning · '
        "FoodOn + HermiT + SPARQL + Gemini · The LLM proposes, the ontology decides.</div>")
