"""
config.py - every setting for the project lives here, in ONE place.

In plain English: instead of scattering file paths and "magic numbers" across
eight notebooks, we write them down once here. Every notebook (and the app)
does `import config` and reads what it needs, for example `config.FOODON_OWL`.
If something needs to change (say, the Gemini model name), we change it here
and everything else picks it up automatically.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Folders and files
# ---------------------------------------------------------------------------
# `__file__` is the path of THIS file (config.py). Its parent folder is the
# project root. Building every other path from it means the project works no
# matter where it is on disk, and pathlib picks the right Windows separators.
PROJECT_ROOT = Path(__file__).resolve().parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CACHE_DIR = DATA_DIR / "cache"
REVIEW_DIR = DATA_DIR / "review"
ONTOLOGY_DIR = PROJECT_ROOT / "ontology"
RESULTS_DIR = PROJECT_ROOT / "results"

# The big RecipeNLG file (downloaded by hand, never committed).
RECIPENLG_CSV = RAW_DIR / "full_dataset.csv"

# Small recipe samples written by notebook 02.
RECIPES_DEV_JSON = DATA_DIR / "recipes_dev.json"
RECIPES_EVAL_JSON = DATA_DIR / "recipes_eval.json"

# Hand-written facts that FoodOn is missing (notebook 04).
HIDDEN_INGREDIENTS_CSV = DATA_DIR / "hidden_ingredients.csv"

# Ingredient -> FoodOn links written by notebook 03.
LINKS_CSV = DATA_DIR / "links.csv"

# FoodOn (downloaded by notebook 00, never committed) and our own small ontology.
FOODON_OWL = ONTOLOGY_DIR / "foodon.owl"
FOODON_URL = "https://raw.githubusercontent.com/FoodOntology/foodon/master/foodon.owl"
PROJECT_OWL = ONTOLOGY_DIR / "aproniche.owl"

# The "web address" (IRI) that names our own ontology and everything we add to it.
PROJECT_IRI = "http://example.org/aproniche.owl#"

# ---------------------------------------------------------------------------
# Gemini (the LLM)
# ---------------------------------------------------------------------------
# Checked against the live model list on 11/30/26: "gemini-3.5-flash" is available.
GEMINI_MODEL = "gemini-3.5-flash"
GEMINI_TEMPERATURE = 0  # 0 = least random, so answers are as repeatable as possible

# Seconds to wait before each retry when Gemini says "too many requests" (HTTP 429).
RETRY_WAIT_SECONDS = [5, 10, 20]

# ---------------------------------------------------------------------------
# Randomness and sample sizes
# ---------------------------------------------------------------------------
RANDOM_SEED = 42  # same seed -> same "random" picks every time we run

ROWS_TO_SCAN = 300000      # only read the first 300,000 RecipeNLG rows
CHUNK_SIZE = 50000         # read the big CSV 50,000 rows at a time
MIN_INGREDIENTS = 3
MAX_INGREDIENTS = 20

DEV_WITH_KEYWORD = 40      # dev set: 40 recipes that mention a meat keyword...
DEV_WITHOUT_KEYWORD = 10   # ...plus 10 that don't
EVAL_WITH_KEYWORD = 80     # eval set: 80 with a keyword...
EVAL_WITHOUT_KEYWORD = 20  # ...plus 20 "control" recipes without one

LINKING_REVIEW_SIZE = 50
SUBSTITUTION_REVIEW_SIZE = 30
SHORTLIST_SIZE = 15

# Every Gemini answer is saved here, so re-running a notebook never pays for
# (or waits for) the same question twice. One JSON file per kind of question.
LINKING_CACHE_JSON = CACHE_DIR / "linking.json"

# Ingredient -> FoodOn links and the hand-review file (notebook 03).
LINKING_REVIEW_CSV = REVIEW_DIR / "linking_review.csv"

# Little words that don't help find a food in FoodOn ("cup OF flour").
STOPWORDS = [
    "of", "and", "or", "the", "a", "an", "with", "for", "to", "in", "fresh",
    "freshly", "chopped", "sliced", "diced", "minced", "large", "small",
    "medium", "whole", "ground", "dried", "frozen", "canned", "cooked",
    "boneless", "skinless", "lean", "low", "fat", "free", "light", "optional",
]

# ---------------------------------------------------------------------------
# FoodOn "meat roots": anything underneath one of these is non-vegetarian.
# ---------------------------------------------------------------------------
MEAT_ROOT_IDS = {
    "FOODON_00001006": "mammalian meat food product",
    "FOODON_00001131": "poultry meat food product",
    "FOODON_00001248": "fish food product",
    "FOODON_00001293": "shellfish food product",
}

# Test classes from the build spec (Section 2.1), with the label we expect
# FoodOn to give each one. Notebooks check these at runtime because FoodOn
# changes over time.
TEST_CLASS_IDS = {
    "FOODON_00001061": "bacon food product",
    "FOODON_00001040": "chicken meat food product",
    "FOODON_00001589": "anchovy food product",
    "FOODON_03303004": "chicken broth",
    "FOODON_03302091": "beef broth",
    "FOODON_03305003": "worcestershire sauce",
    "FOODON_03302051": "lard",
    "FOODON_03315281": "gelatin product",
    "FOODON_00001275": "chicken egg food product",
    "FOODON_00004697": "tofu",
}

# Words that suggest a recipe might not be vegetarian. Used ONLY to pick a
# balanced sample of recipes in notebook 02, never to decide anything.
MEAT_KEYWORDS = [
    "chicken", "beef", "pork", "bacon", "ham", "sausage", "pepperoni",
    "salami", "turkey", "lamb", "veal", "fish", "salmon", "tuna", "cod",
    "shrimp", "prawn", "crab", "lobster", "clam", "oyster", "anchovy",
    "broth", "stock", "bouillon", "gelatin", "lard", "suet",
    "worcestershire", "fish sauce", "oyster sauce", "caesar",
]
