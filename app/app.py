"""
app.py - the Aproniche vegetarian-substitution demo (one Streamlit page).

Run it from the project folder, with .venv activated:
    streamlit run app\app.py

In plain English: Streamlit turns this ordinary Python script into a web page.
Every time you click something, Streamlit re-runs the WHOLE script from top to
bottom and redraws the page. All the real work (reasoning, SPARQL,
substitutions, explanations) happens in core.py, exactly as in notebook 06;
this file only displays it.
"""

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

STATUS_ICONS = {"vegetarian": "🟢", "non-vegetarian": "🔴", "unknown": "⚪"}


# ---------------------------------------------------------------------------
# Loading (done ONCE, not on every click)
# ---------------------------------------------------------------------------

def load_everything():
    """
    In plain English: loads the project ontology (and runs the reasoner, which
    takes a few seconds), all 150 recipes, and the name -> FoodOn links.

    Output: [project ontology, dict of recipe id -> recipe, links dict]
    """
    project = core.load_project()
    recipes_by_id = {}
    for recipe_file in [config.RECIPES_DEV_JSON, config.RECIPES_EVAL_JSON]:
        with open(recipe_file, "r", encoding="utf-8") as handle:
            for recipe in json.load(handle):
                recipes_by_id[recipe["id"]] = recipe
    links = core.read_links()
    return [project, recipes_by_id, links]


# Because Streamlit re-runs this script on every click, we'd otherwise reload
# the ontology and re-run the reasoner every time. st.cache_resource wraps our
# function so it runs only the FIRST time; after that it hands back the same
# loaded objects instantly. (This is the same as the "@st.cache_resource"
# decorator in Streamlit's docs, written as a plain function call.)
load_everything_once = st.cache_resource(load_everything, show_spinner="Loading the ontology and running the reasoner...")


# ---------------------------------------------------------------------------
# Small display helpers
# ---------------------------------------------------------------------------

def show_status_badge(status: str) -> None:
    """
    In plain English: a coloured box with the recipe's verdict.

    Example: show_status_badge("vegetarian") draws a green "Vegetarian" box.
    """
    if status == "vegetarian":
        st.success("🟢 **Vegetarian**: every ingredient was identified, and none is non-vegetarian.")
    elif status == "not vegetarian":
        st.error("🔴 **Not vegetarian**: at least one ingredient is non-vegetarian.")
    else:
        st.warning("⚪ **Unknown**: nothing non-vegetarian was found, but some ingredient couldn't be "
                   "identified, so we can't promise it's vegetarian (open-world assumption).")


def recipe_choice_label(recipe_id: int) -> str:
    """
    In plain English: the text shown for one recipe in the dropdown.

    Example: recipe_choice_label(174886) -> "⭐ Broccoli Chowder (#174886)"
    """
    recipe = recipes_by_id[recipe_id]
    label = recipe["title"] + " (#" + str(recipe_id) + ")"
    if recipe_id in config.SHOWCASE_RECIPE_IDS:
        label = "⭐ " + label
    return label


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Aproniche: vegetarian substitution", page_icon="🥕")
st.title("🥕 Aproniche: make a recipe vegetarian")
st.write("An LLM (Gemini) **proposes** substitutes; a food ontology (FoodOn) and an OWL reasoner "
         "**decide** what is vegetarian, and every decision comes with a reason.")

project, recipes_by_id, links = load_everything_once()

# Dropdown: the three showcase recipes first, then everything else.
recipe_ids = []
for recipe_id in config.SHOWCASE_RECIPE_IDS:
    recipe_ids.append(recipe_id)
for recipe_id in recipes_by_id:
    if recipe_id not in recipe_ids:
        recipe_ids.append(recipe_id)
chosen_id = st.selectbox("Pick a recipe", recipe_ids, format_func=recipe_choice_label)

recipe = recipes_by_id[chosen_id]
recipe_individual = project.world[config.PROJECT_IRI + "recipe_" + str(chosen_id)]

# --- Original ingredients, each with a coloured dot ---
st.subheader("Original ingredients")
flagged_ingredients = []   # for the "Why?" section
unknown_names = []
for name in recipe["NER"]:
    ingredient = core.ingredient_for_name(project, name, links)
    status = core.ingredient_status(ingredient)
    if ingredient is None:
        unknown_names.append(name)
        st.markdown(STATUS_ICONS[status] + " " + name + "  \n:gray[not found in FoodOn]")
    else:
        if status == "non-vegetarian" and ingredient not in flagged_ingredients:
            flagged_ingredients.append(ingredient)
        foodon_label = core.label_of(core.foodon_class_of(ingredient))
        st.markdown(STATUS_ICONS[status] + " " + name + "  \n:gray[FoodOn: " + foodon_label + "]")
show_status_badge(core.check_recipe(recipe_individual))

# --- "Why?" : the reasoner's explanation for each flagged ingredient ---
with st.expander("Why? (the reasoning behind each 🔴 and ⚪)"):
    if len(flagged_ingredients) == 0 and len(unknown_names) == 0:
        st.write("Every ingredient was identified in FoodOn and none is non-vegetarian.")
    for ingredient in flagged_ingredients:
        st.markdown("🔴 " + core.explain(ingredient))
    for name in unknown_names:
        st.markdown("⚪ **" + name + "**: couldn't be linked to any FoodOn class, so the system "
                    "can't tell whether it is vegetarian.")

# --- The button and the vegetarian version ---
if st.button("Make it vegetarian", type="primary"):
    # vegetarianize builds a NEW recipe; the original above is never changed.
    result = core.vegetarianize(recipe_individual)

    st.subheader("New ingredient list")
    for original_name, new_name, swapped in core.rewrite_ingredient_names(recipe["NER"], result, project, links):
        if swapped:
            st.markdown("✏️ ~~" + original_name + "~~ → **" + new_name + "**")
        else:
            st.markdown("&nbsp;&nbsp;&nbsp;&nbsp;" + new_name)

    if len(result["swaps"]) > 0:
        st.subheader("Swap summary")
        swap_rows = []
        for swap in result["swaps"]:
            swap_rows.append({
                "original": swap["original_label"],
                "substitute": swap["substitute_name"],
                "ratio": swap["ratio"],
                "note": swap["note"],
            })
        st.table(swap_rows)
    else:
        st.write("Nothing needed swapping.")

    for message in result["messages"]:
        st.warning(message)
    show_status_badge(result["status"])
