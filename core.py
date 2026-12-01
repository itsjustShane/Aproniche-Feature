"""
core.py - the small set of functions shared by several notebooks and the app.

In plain English: if two notebooks (or a notebook and the app) need the exact
same piece of logic, it lives here, written once, so the copies can never drift
apart. Notebooks do `import core` and then call, for example,
`core.link_ingredient(...)`.

What's inside:
  Part 1  talking to Gemini (with a cache and retries)
  Part 2  linking an ingredient name to a FoodOn class   (notebooks 03, 05, 07)
  Part 3  copying a FoodOn class into our small ontology (notebooks 04, 05)
  Part 4  query-time functions: load the project ontology, check a recipe,
          find substitutes, vegetarianize, explain        (notebook 06, the app)
"""

import csv
import json
import os
import time
import types
from typing import List, Literal

import owlready2
from dotenv import load_dotenv
from google import genai
from google.genai import errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

import config


# ===========================================================================
# Part 1: talking to Gemini
# ===========================================================================

def make_gemini_client():
    """
    In plain English: creates the "telephone line" to Google's Gemini service.

    Input:  nothing (the API key is read from the .env file).
    Output: a genai.Client we pass to every function that asks Gemini something.

    Example: gemini_client = make_gemini_client()
    """
    # load_dotenv copies GEMINI_API_KEY from .env into os.environ, so the key
    # never has to appear in any code or notebook.
    load_dotenv(config.PROJECT_ROOT / ".env")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if api_key == "":
        raise RuntimeError("GEMINI_API_KEY is missing - copy .env.example to .env and add your key")
    return genai.Client(api_key=api_key)


def ask_gemini_for_json(gemini_client, prompt: str, answer_shape):
    """
    In plain English: sends one question to Gemini and insists the answer comes
    back as JSON in a fixed shape (`answer_shape`, a pydantic model). If Google
    says "too many requests", it waits and tries again.

    Input:  the client, the question text, and the pydantic model describing
            the answer's shape.
    Output: the answer as a plain Python dict, or None if every retry failed.

    Example: ask_gemini_for_json(client, "Pick one...", LinkChoice)
             -> {"ingredient": "bacon", "chosen_id": "FOODON_00001061", ...}
    """
    # temperature=0 -> least random answers; response_schema -> Gemini must
    # fill in exactly the fields of our pydantic model, as JSON.
    settings = genai_types.GenerateContentConfig(
        temperature=config.GEMINI_TEMPERATURE,
        response_mime_type="application/json",
        response_schema=answer_shape,
    )
    # One first try, then one retry after each wait in RETRY_WAIT_SECONDS (5, 10, 20).
    waits_before_each_try = [0] + config.RETRY_WAIT_SECONDS
    for wait_seconds in waits_before_each_try:
        if wait_seconds > 0:
            print("   Gemini is busy; waiting", wait_seconds, "seconds before retrying...")
            time.sleep(wait_seconds)
        try:
            response = gemini_client.models.generate_content(
                model=config.GEMINI_MODEL, contents=prompt, config=settings
            )
            # model_validate_json double-checks the JSON really has our shape.
            validated_answer = answer_shape.model_validate_json(response.text)
            return validated_answer.model_dump()
        except errors.APIError as error:
            # 429 = "too many requests"; 503 = "overloaded". Both are worth a retry.
            if error.code == 429 or error.code == 503:
                continue
            raise  # any other error (bad key, no billing...) should stop us loudly
        except ValidationError:
            print("   Gemini's answer didn't match the expected shape; retrying...")
    print("   Gave up after", len(waits_before_each_try), "tries.")
    return None


def read_cache(cache_file) -> dict:
    """
    In plain English: opens a cache file (a saved dictionary of earlier Gemini
    answers). Returns an empty dictionary if the file doesn't exist yet.

    Input:  a path such as config.LINKING_CACHE_JSON.
    Output: a dict mapping each question key (e.g. an ingredient name) to the saved answer.

    Example: read_cache(config.LINKING_CACHE_JSON)["bacon"]["response"]["chosen_id"]
             -> "FOODON_00001061"
    """
    if not cache_file.exists():
        return {}
    with open(cache_file, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_cache(cache_file, cache: dict) -> None:
    """
    In plain English: saves the whole cache dictionary back to disk as JSON.

    Input:  the path and the dict.   Output: nothing (the file is written).
    Example: write_cache(config.LINKING_CACHE_JSON, cache)
    """
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_file, "w", encoding="utf-8") as handle:
        json.dump(cache, handle, indent=2, ensure_ascii=False, sort_keys=True)


# ===========================================================================
# Part 2: linking an ingredient name to a FoodOn class ("entity linking")
# ===========================================================================

class LinkChoice(BaseModel):
    # This Python `class` is how pydantic describes the SHAPE of an answer we
    # expect from Gemini (field names and types). It's a template, not normal
    # object-oriented programming; we never add methods to it.
    ingredient: str
    chosen_id: str  # a FoodOn ID from the shortlist, or "NONE"
    confidence: Literal["high", "medium", "low"]
    reason: str


def words_to_search(ingredient_name: str, skip_stopwords: bool = True) -> list:
    """
    In plain English: splits an ingredient name into the useful words to look
    up in FoodOn, dropping little words like "of" and "fresh".

    Input:  an ingredient name, e.g. "fresh chicken breasts". Pass
            skip_stopwords=False to keep descriptive words like "ground".
    Output: a list of words, e.g. ["chicken", "breasts"].

    Example: words_to_search("cream of mushroom soup") -> ["cream", "mushroom", "soup"]
             words_to_search("ground beef", skip_stopwords=False) -> ["ground", "beef"]
    """
    useful_words = []
    for raw_word in ingredient_name.lower().split():
        # Keep only letters, so "chicken," or "half-and-half" don't confuse the search.
        word = ""
        for character in raw_word:
            if character.isalpha():
                word = word + character
        if len(word) < 3 or word in useful_words:
            continue
        if skip_stopwords and word in config.STOPWORDS:
            continue
        useful_words.append(word)
    return useful_words


def singular(word: str) -> str:
    """
    In plain English: a rough "remove the plural" so "breasts" also finds "breast".

    Example: singular("breasts") -> "breast";  singular("tomatoes") -> "tomato";
             singular("berries") -> "berry";  singular("rice") -> "rice"
    """
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("oes") and len(word) > 4:
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def label_words(label: str) -> list:
    """
    In plain English: splits a FoodOn label into lowercase words (letters only).

    Example: label_words("chicken breast (raw)") -> ["chicken", "breast", "raw"]
    """
    words = []
    current_word = ""
    for character in label.lower() + " ":
        if character.isalpha():
            current_word = current_word + character
        elif current_word != "":
            words.append(current_word)
            current_word = ""
    return words


def word_in_label(word: str, words_of_label: list) -> bool:
    """
    In plain English: does `word` appear as a WHOLE word in the label, allowing
    simple plurals? This stops "egg" from matching "eggplant" and "lard" from
    matching "mallard".

    Example: word_in_label("breasts", ["chicken", "breast"]) -> True
             word_in_label("egg", ["eggplant"])              -> False
    """
    for label_word in words_of_label:
        if word == label_word or singular(word) == label_word or word == singular(label_word):
            return True
    return False


def build_shortlist(ingredient_name: str, world_foodon) -> list:
    """
    In plain English: like a librarian pulling about 15 possibly relevant books
    off the shelf. For each useful word in the name (plus any synonyms from
    config.SEARCH_SYNONYMS), search FoodOn's labels, keep only FoodOn's own
    food classes, and rank them by how many of the name's words their label
    contains. The 5 best overall go on the shortlist first; then every word
    takes turns adding its own best matches, so one common word (like
    "smoked") can't crowd out the important one (like "paprika").

    Input:  an ingredient name, and the World holding FoodOn.
    Output: up to config.SHORTLIST_SIZE [FoodOn ID, label] pairs.

    Example: build_shortlist("chicken broth", world_foodon)[0]
             -> ["FOODON_03303004", "chicken broth"]
    """
    search_words = add_synonyms(words_to_search(ingredient_name))
    # For SCORING we use every word of the name, including descriptive ones,
    # so "ground beef" ranks "beef (ground)" above "beef fat".
    scoring_words = add_synonyms(words_to_search(ingredient_name, skip_stopwords=False))

    all_candidates = {}   # FoodOn ID -> ranking entry (each class kept once)
    entries_by_word = {}  # search word -> {FoodOn ID: ranking entry} for that word
    for word in search_words:
        entries_by_word[word] = {}
        # Search with the singular form too, so "breasts" finds "chicken breast".
        for search_form in [word, singular(word)]:
            matches = world_foodon.search(label="*" + search_form + "*", _case_sensitive=False)
            for match in matches:
                # Only FoodOn's own classes (other imported ontologies use other prefixes).
                if "FOODON_" not in match.iri or len(match.label) == 0:
                    continue
                label = str(match.label.first())
                entry = rank_candidate(label, match.name, scoring_words)
                # Keep it for this word only if the word is a WHOLE word of the label.
                if entry is not None and word_in_label(word, label_words(label)):
                    all_candidates[match.name] = entry
                    entries_by_word[word][match.name] = entry

    # Sorting ranking entries puts: highest score first, then fewest extra
    # words, then shortest label.
    overall_ranking = sorted(all_candidates.values())
    ranking_by_word = {}
    longest_ranking = 0
    for word in search_words:
        ranking_by_word[word] = sorted(entries_by_word[word].values())
        longest_ranking = max(longest_ranking, len(ranking_by_word[word]))

    # 1. The best 5 overall go first.
    chosen_entries = overall_ranking[:5]
    # 2. Then each word takes a turn adding its next-best candidate.
    position = 0
    while len(chosen_entries) < config.SHORTLIST_SIZE and position < longest_ranking:
        for word in search_words:
            word_ranking = ranking_by_word[word]
            if position < len(word_ranking) and word_ranking[position] not in chosen_entries:
                if len(chosen_entries) < config.SHORTLIST_SIZE:
                    chosen_entries.append(word_ranking[position])
        position = position + 1

    shortlist = []
    for negative_score, extra_words, label_length, label, class_id in chosen_entries:
        shortlist.append([class_id, label])
    return shortlist


def add_synonyms(words: list) -> list:
    """
    In plain English: FoodOn sometimes uses a different word than recipes do
    ("vegetable STOCK" vs "vegetable broth"). This adds the FoodOn wording from
    config.SEARCH_SYNONYMS, keeping the original words too.

    Example: add_synonyms(["vegetable", "broth"]) -> ["vegetable", "broth", "stock"]
    """
    expanded = []
    for word in words:
        expanded.append(word)
    for word in words:
        if word in config.SEARCH_SYNONYMS:
            for extra_word in config.SEARCH_SYNONYMS[word].split():
                if extra_word not in expanded:
                    expanded.append(extra_word)
    return expanded


def rank_candidate(label: str, class_id: str, scoring_words: list):
    """
    In plain English: scores one candidate label against the ingredient's words.

    Input:  the label, its FoodOn ID, and the ingredient's words.
    Output: a ranking entry [-score, extra words, label length, label, ID]
            (smaller sorts first = better), or None if the candidate is useless
            (a retired "obsolete" class, or no whole-word match at all).

    Example: rank_candidate("beef (ground)", "FOODON_00001282", ["ground", "beef"])
             -> [-2, 0, 13, "beef (ground)", "FOODON_00001282"]
    """
    if label.lower().startswith("obsolete"):
        return None  # retired FoodOn classes; never link to these
    words_of_label = label_words(label)
    # Score = how many of the ingredient's words appear as whole words in the label.
    score = 0
    for word in scoring_words:
        if word_in_label(word, words_of_label):
            score = score + 1
    if score == 0:
        return None  # only a partial-word match, e.g. "mallard" for "lard"
    # Extra words = label words that aren't in the ingredient name. Fewer
    # extras usually means a more general class. "food", "product" and
    # "meat" don't count, so "bacon food product" ranks above "bacon (raw)".
    extra_words = 0
    for label_word in words_of_label:
        if label_word in ["food", "product", "meat"]:
            continue
        if not word_in_label(label_word, scoring_words):
            extra_words = extra_words + 1
    return [-score, extra_words, len(label), label, class_id]


def make_linking_prompt(ingredient_name: str, shortlist: list) -> str:
    """
    In plain English: writes the question we send to Gemini: "which of these
    FoodOn classes means the same food as this ingredient?"

    Input:  the ingredient name and its shortlist of [ID, label] pairs.
    Output: the full prompt text.

    Example: make_linking_prompt("bacon", [["FOODON_00001061", "bacon food product"]])
    """
    candidate_lines = ""
    for class_id, label in shortlist:
        candidate_lines = candidate_lines + "- " + class_id + ": " + label + "\n"
    return (
        "You are linking a recipe ingredient to a class in the FoodOn food ontology.\n"
        "Ingredient name: \"" + ingredient_name + "\"\n\n"
        "Candidate FoodOn classes (ID: label):\n" + candidate_lines + "\n"
        "Rules:\n"
        "1. chosen_id MUST be exactly one of the IDs listed above, or the word NONE.\n"
        "2. Choose the class that means the same food as the ingredient. Prefer the general "
        "food product class (e.g. 'chicken meat food product') over a specific preparation "
        "(e.g. 'chicken meat (raw, frozen)').\n"
        "3. Do not choose a class that is only related (e.g. 'chicken egg' for 'chicken', "
        "or 'butterfish' for 'butter'). If no candidate means the same food, answer NONE.\n"
        "4. confidence is high, medium or low. Keep the reason to one short sentence.\n"
    )


def link_ingredient(ingredient_name: str, world_foodon, gemini_client, cache: dict) -> dict:
    """
    In plain English: the whole linking step for one ingredient name:
    shortlist -> (cached) Gemini choice -> safety check that Gemini picked
    from the shortlist.

    Input:  the ingredient name, the FoodOn World, the Gemini client, and the
            cache dict (updated in place when Gemini is asked something new).
    Output: a dict with ingredient, chosen_id ("NONE" if no match), label,
            confidence, reason, and status ("linked", "none", "rejected" or "error").

    Example: link_ingredient("bacon", world_foodon, client, cache)["chosen_id"]
             -> "FOODON_00001061"
    """
    shortlist = build_shortlist(ingredient_name, world_foodon)
    # from_cache tells the caller whether Gemini was actually asked this time.
    result = {"ingredient": ingredient_name, "chosen_id": "NONE", "label": "",
              "confidence": "", "reason": "", "status": "none", "from_cache": True}
    if len(shortlist) == 0:
        result["reason"] = "no FoodOn label contains any word of this name"
        return result

    # Check the cache first: if we've asked this exact question before, reuse
    # the answer. "Exact question" = same name AND same shortlist. If the
    # shortlist changed (FoodOn or our shortlist code changed), the old answer
    # was to a different question, so we ask again.
    shortlist_ids = []
    for class_id, label in shortlist:
        shortlist_ids.append(class_id)
    cached = cache.get(ingredient_name)
    if cached is not None and cached["shortlist"] == shortlist_ids:
        answer = cached["response"]
    else:
        result["from_cache"] = False
        prompt = make_linking_prompt(ingredient_name, shortlist)
        answer = ask_gemini_for_json(gemini_client, prompt, LinkChoice)
        if answer is None:
            result["status"] = "error"
            result["reason"] = "Gemini did not answer (gave up after retries)"
            return result  # not cached, so the next run tries again
        cache[ingredient_name] = {"shortlist": shortlist_ids, "response": answer}

    result["confidence"] = answer["confidence"]
    result["reason"] = answer["reason"]
    chosen_id = answer["chosen_id"].strip()

    # Safety check: Gemini may only pick from the shortlist we gave it.
    labels_by_id = {}
    for class_id, label in shortlist:
        labels_by_id[class_id] = label
    if chosen_id == "NONE":
        result["status"] = "none"
    elif chosen_id in labels_by_id:
        result["chosen_id"] = chosen_id
        result["label"] = labels_by_id[chosen_id]
        result["status"] = "linked"
    else:
        result["status"] = "rejected"
        result["reason"] = "REJECTED: Gemini chose " + chosen_id + ", which was not in the shortlist"
    return result


# ---------------------------------------------------------------------------
# Answer shapes for notebooks 04 and 05. Like LinkChoice above, each `class`
# here is only a pydantic TEMPLATE for the JSON we want back from Gemini.
# ---------------------------------------------------------------------------

class HiddenSuggestion(BaseModel):
    foodon_id: str
    label: str
    # Must be one of the keys of config.HIDDEN_TARGET_MENU.
    usually_contains: Literal["chicken", "beef", "pork", "poultry", "fish",
                              "anchovy", "shellfish", "other animal product"]
    reason: str


class HiddenSuggestionList(BaseModel):
    suggestions: List[HiddenSuggestion]


class SubstituteIdea(BaseModel):
    name: str
    ratio: str
    role: Literal["protein", "fat", "liquid base", "umami/seasoning", "binder/gelling", "other"]
    note: str


class SubstituteList(BaseModel):
    original: str
    substitutes: List[SubstituteIdea]


class RewrittenIngredientList(BaseModel):
    # Notebook 07's LLM-only baseline: the whole new ingredient list.
    ingredients: List[str]


# ===========================================================================
# Part 3: copying a FoodOn class into our small project ontology
# ===========================================================================

def copy_foodon_class(foodon_class, project):
    """
    In plain English: makes a copy of one FoodOn class inside our small
    ontology, keeping its original FoodOn IRI. To copy a class we first copy
    its parents; to copy those, we first copy THEIR parents; and so on, until
    we reach the top of the tree. (A function that calls itself like this is
    called "recursive".) Classes that were already copied are reused.

    Input:  a class from the big FoodOn World, and our project ontology.
    Output: the matching class inside the project ontology.

    Example: copy_foodon_class(foodon_bacon, project) -> obo.FOODON_00001061
             (and its whole parent chain up to "food product" now exists in
              the project ontology too)
    """
    # Already copied earlier? The project World can look a class up by its IRI.
    already_copied = project.world[foodon_class.iri]
    if already_copied is not None:
        return already_copied

    # Copy every named parent first (this is the recursive step).
    parent_copies = []
    for parent in foodon_class.is_a:
        # is_a can also hold rules ("restrictions"); we only copy real named
        # classes, and never owlready's built-in top class Thing.
        if isinstance(parent, owlready2.ThingClass) and parent is not owlready2.Thing:
            parent_copies.append(copy_foodon_class(parent, project))
    if len(parent_copies) == 0:
        parent_copies = [owlready2.Thing]  # no parents: hang it from the very top

    # Creating the class "inside" the OBO namespace gives it the same IRI it
    # has in FoodOn, e.g. http://purl.obolibrary.org/obo/FOODON_00001061.
    obo_namespace = project.get_namespace(config.OBO_PREFIX)
    with obo_namespace:
        new_class = types.new_class(foodon_class.name, tuple(parent_copies))
    if len(foodon_class.label) > 0:
        new_class.label = [str(foodon_class.label.first())]
    return new_class


def get_or_create_ingredient(project, foodon_obo, class_id: str, everyday_name: str):
    """
    In plain English: finds the ingredient individual ing_<class_id> in our
    ontology, or makes it (copying the class from FoodOn first) if it isn't
    there yet. Also remembers the everyday name it was called by.
    Used by notebook 05 (new substitutes) and notebook 07 (evaluation outputs).

    Input:  the project ontology, FoodOn's OBO namespace (from the FoodOn
            World), a FoodOn ID, and the name a cook would use.
    Output: the ingredient individual.

    Example: get_or_create_ingredient(project, foodon_obo, "FOODON_03315835", "vegetable broth")
             -> aproniche.ing_FOODON_03315835
    """
    individual = project.world[config.PROJECT_IRI + "ing_" + class_id]
    if individual is None:
        food_class = copy_foodon_class(foodon_obo[class_id], project)
        individual = project.Ingredient("ing_" + class_id, namespace=project)
        individual.is_a.append(food_class)
    if everyday_name not in individual.ingredient_name:
        individual.ingredient_name.append(everyday_name)
    return individual


# ===========================================================================
# Part 4: query-time functions (notebook 06 and the Streamlit app)
# ===========================================================================

# Asks: "which of this recipe's ingredients are non-vegetarian?"
# ??1 is a blank that owlready2 fills in with the first item of the list we
# pass to world.sparql(query, [recipe]).
#
# Why "a/rdfs:subClassOf*" and not just "a"? In owlready2, "?x a C" only
# matches x's DIRECT types. The reasoner records chicken broth's individual as
# directly a NonVegetarianIngredient, but the chicken individual's direct type
# is "chicken meat food product"; the non-vegetarian conclusion sits one step
# up the tree (poultry meat -> NonVegetarianIngredient). The path
# "a/rdfs:subClassOf*" means "has a type that is, or is anywhere under,
# NonVegetarianIngredient". (Found in milestone 3; the plain "a" missed most meats.)
# DISTINCT: an ingredient can reach NonVegetarianIngredient by more than one
# path up the tree; we want it listed once.
VIOLATIONS_QUERY = """
PREFIX ex: <http://example.org/aproniche.owl#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT DISTINCT ?ingredient WHERE {
    ??1 ex:has_ingredient ?ingredient .
    ?ingredient a/rdfs:subClassOf* ex:NonVegetarianIngredient .
}
"""

# Asks: "which stored substitutions replace this ingredient, where the
# replacement is NOT non-vegetarian?" The FILTER NOT EXISTS line puts the
# vegetarian check inside the query itself (same a/rdfs:subClassOf* path).
SUBSTITUTES_QUERY = """
PREFIX ex: <http://example.org/aproniche.owl#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?substitution ?substitute WHERE {
    ?substitution a ex:Substitution .
    ?substitution ex:replaces ??1 .
    ?substitution ex:replaced_by ?substitute .
    FILTER NOT EXISTS { ?substitute a/rdfs:subClassOf* ex:NonVegetarianIngredient }
}
"""


def load_project():
    """
    In plain English: opens our saved project ontology (aproniche.owl) in a
    fresh World and runs the HermiT reasoner, so every ingredient gets its
    "non-vegetarian or not" conclusions recomputed. Takes a few seconds.

    Input:  nothing (the file path comes from config.py).
    Output: the project ontology, ready to query.

    Example: project = load_project();  project.recipe_174886 -> a Recipe
    """
    world = owlready2.World()
    # We open the file ourselves and tell owlready2 the ontology's real IRI.
    # (Passing a Windows path to owlready2 directly works too, but then it
    # names the ontology after the file path, which looks messy when printed.)
    with open(config.PROJECT_OWL, "rb") as handle:
        project = world.get_ontology(config.PROJECT_ONTOLOGY_IRI).load(fileobj=handle)
    # infer_property_values=False: we only need class membership, which is faster.
    # debug=0 keeps HermiT's progress messages quiet.
    owlready2.sync_reasoner(world, infer_property_values=False, debug=0)
    return project


def project_class(any_entity, class_name: str):
    """
    In plain English: finds one of OUR vocabulary classes (like
    "NonVegetarianIngredient") in the same World as `any_entity`. Every item
    in an ontology remembers which World it was loaded into.

    Example: project_class(bacon, "Recipe") -> aproniche.Recipe
    """
    return any_entity.namespace.world[config.PROJECT_IRI + class_name]


def label_of(entity) -> str:
    """
    In plain English: a readable name for a class or ingredient.

    Example: label_of(obo.FOODON_00001061) -> "bacon food product"
    """
    if len(entity.label) > 0:
        return str(entity.label.first())
    return entity.name


def is_non_vegetarian(ingredient_individual) -> bool:
    """
    In plain English: asks "did the reasoner decide this ingredient is
    non-vegetarian?"

    Input:  an ingredient from our small ontology (for example the one for "bacon").
    Output: True if the reasoner put it in the NonVegetarianIngredient group,
            otherwise False.

    Example: is_non_vegetarian(bacon) -> True
             is_non_vegetarian(tofu)  -> False
    """
    non_vegetarian_class = project_class(ingredient_individual, "NonVegetarianIngredient")
    # After the reasoner runs, every ingredient carries a list of the
    # categories ("classes") it belongs to, including ones the reasoner
    # *figured out* rather than ones we typed in by hand.
    for category in ingredient_individual.is_a:
        # A category can itself sit inside bigger categories (bacon -> pork ->
        # meat), so we check the category AND everything above it.
        if non_vegetarian_class in category.ancestors():
            return True
    return False


def find_violations(recipe) -> list:
    """
    In plain English: runs the SPARQL "violations" query: which of this
    recipe's ingredients did the reasoner classify as non-vegetarian?

    Input:  a Recipe individual.
    Output: a list of ingredient individuals (empty if none).

    Example: find_violations(project.recipe_174886) -> [aproniche.ing_FOODON_03303004]
             (chicken broth)
    """
    world = recipe.namespace.world
    violations = []
    for row in world.sparql(VIOLATIONS_QUERY, [recipe]):
        violations.append(row[0])  # each row has one column: ?ingredient
    return violations


def check_recipe(recipe) -> str:
    """
    In plain English: gives a recipe one of three verdicts.
      "not vegetarian" - at least one ingredient is non-vegetarian
      "unknown"        - nothing non-vegetarian FOUND, but at least one
                         ingredient couldn't be identified, so we can't promise
      "vegetarian"     - every ingredient was identified and none is non-vegetarian

    This is the OPEN-WORLD ASSUMPTION in action: OWL treats "we don't know"
    as different from "no". An ingredient we couldn't link might be meat, so
    we refuse to call the recipe vegetarian.

    Example: check_recipe(project.recipe_174886) -> "not vegetarian"
    """
    if len(find_violations(recipe)) > 0:
        return "not vegetarian"
    if len(recipe.unknown_ingredient) > 0:
        return "unknown"
    return "vegetarian"


def find_substitutes(ingredient_individual) -> list:
    """
    In plain English: looks up the stored, reasoner-verified vegetarian
    substitutes for one ingredient, best first.

    Input:  a (non-vegetarian) ingredient individual.
    Output: a list of dicts with substitute, name, ratio, role and note.

    Example: find_substitutes(chicken_broth)[0]["name"] -> "vegetable broth"
    """
    world = ingredient_individual.namespace.world
    found = []
    for substitution, substitute in world.sparql(SUBSTITUTES_QUERY, [ingredient_individual]):
        found.append({
            "substitution": substitution,
            "substitute": substitute,
            "name": substitution.ingredient_name[0],  # Gemini's everyday name
            "ratio": substitution.ratio,
            "role": substitution.role,
            "note": substitution.note,
        })
    # Substitutions are named sub_<original>_1, _2, _3 in Gemini's order of
    # preference, so sorting by name puts the best one first.
    found.sort(key=sort_by_substitution_name)
    return found


def sort_by_substitution_name(substitute_info: dict) -> str:
    """Helper for find_substitutes: the value to sort each result by."""
    return substitute_info["substitution"].name


def vegetarianize(recipe) -> dict:
    """
    In plain English: makes a vegetarian version of a recipe. It creates a NEW
    recipe (the original is never changed), swaps each non-vegetarian
    ingredient for its first available vetted substitute, then re-checks the
    new recipe with check_recipe.

    Input:  a Recipe individual.
    Output: a dict with
              "recipe"      - the new Recipe individual
              "ingredients" - the new ingredient list (readable names)
              "swaps"       - list of {original, substitute, ratio, note, ...}
              "status"      - the new recipe's verdict
              "messages"    - problems, e.g. "no vetted substitute for X"

    Example: vegetarianize(project.recipe_174886)["status"] -> "vegetarian"
    """
    Recipe = project_class(recipe, "Recipe")
    new_name = recipe.name + "_vegetarian"
    # If we made one before (e.g. the button was clicked twice), start fresh.
    old_version = recipe.namespace.world[config.PROJECT_IRI + new_name]
    if old_version is not None:
        owlready2.destroy_entity(old_version)
    new_recipe = Recipe(new_name, namespace=recipe.namespace)
    new_recipe.label = [label_of(recipe) + " (vegetarian)"]

    violations = find_violations(recipe)
    new_ingredients = []
    swaps = []
    messages = []
    for ingredient in recipe.has_ingredient:
        # Individuals have no label of their own; show their FoodOn class's label.
        ingredient_label = label_of(foodon_class_of(ingredient))
        if ingredient not in violations:
            new_recipe.has_ingredient.append(ingredient)  # fine as it is
            new_ingredients.append(ingredient_label)
            continue
        substitutes = find_substitutes(ingredient)
        if len(substitutes) == 0:
            # Nothing vetted to swap in: keep it, and say so clearly.
            new_recipe.has_ingredient.append(ingredient)
            new_ingredients.append(ingredient_label)
            messages.append("No vetted vegetarian substitute for '" + ingredient_label + "'")
            continue
        best = substitutes[0]
        new_recipe.has_ingredient.append(best["substitute"])
        new_ingredients.append(best["name"])
        swaps.append({
            "original": ingredient,
            "original_label": ingredient_label,
            "substitute": best["substitute"],
            "substitute_name": best["name"],
            "ratio": best["ratio"],
            "role": best["role"],
            "note": best["note"],
        })

    # Ingredients we could never identify stay "unknown" in the new recipe too.
    for unknown_name in recipe.unknown_ingredient:
        new_recipe.unknown_ingredient.append(unknown_name)
        new_ingredients.append(unknown_name + " (unidentified)")

    return {
        "recipe": new_recipe,
        "ingredients": new_ingredients,
        "swaps": swaps,
        "status": check_recipe(new_recipe),
        "messages": messages,
    }


def read_hidden_facts() -> dict:
    """
    In plain English: reads data/hidden_ingredients.csv (our hand-written facts
    that FoodOn is missing) into a dict keyed by FoodOn ID.

    Example: read_hidden_facts()["FOODON_03305003"]["target_label"] -> "anchovy food product"
    """
    facts = {}
    with open(config.HIDDEN_INGREDIENTS_CSV, "r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            facts[row["foodon_id"]] = row
    return facts


def with_article(label: str) -> str:
    """
    In plain English: puts "a" or "an" in front of a label.

    Example: with_article("fish food product") -> "a fish food product"
             with_article("animal") -> "an animal"
    """
    if label[0].lower() in "aeiou":
        return "an " + label
    return "a " + label


def explain_class(food_class, hidden_facts: dict) -> list:
    """
    In plain English: builds the chain of reasons why a food class is
    non-vegetarian, as a list of steps. Checks, in order:
      1. a hidden-ingredient fact about this very class ("contains anchovy"),
      2. a meat root somewhere above it in the family tree,
      3. a parent class that has a hidden-ingredient fact (e.g. "leaf lard" is a "lard").

    Example: explain_class(worcestershire_sauce, facts)
             -> ["worcestershire sauce", "contains anchovy food product",
                 "is a fish food product", "non-vegetarian"]
    """
    world = food_class.namespace.world
    label = label_of(food_class)

    # 1. Our own fact about this class.
    if food_class.name in hidden_facts:
        fact = hidden_facts[food_class.name]
        if fact["fact_type"] == "contains":
            target_class = world[config.OBO_PREFIX + fact["target_id"]]
            # Explain the target the same way (recursion), then glue it on.
            target_steps = explain_class(target_class, hidden_facts)
            return [label, "contains " + target_steps[0]] + target_steps[1:]
        return [label, "listed as non-vegetarian in our hidden-ingredient facts (" + fact["source_note"] + ")"]

    # 2. A meat root above it. We check the roots in a fixed order (the four
    #    original roots first) so the explanation is the same every time.
    ancestors = food_class.ancestors()
    all_root_ids = list(config.MEAT_ROOT_IDS) + list(config.EXTRA_MEAT_ROOT_IDS)
    for root_id in all_root_ids:
        root_class = world[config.OBO_PREFIX + root_id]
        if root_class is food_class:
            return [label, "non-vegetarian"]  # it IS one of the roots
        if root_class in ancestors:
            return [label, "is " + with_article(label_of(root_class)), "non-vegetarian"]

    # 3. A parent class that one of our facts is about.
    for fact_id in hidden_facts:
        fact_class = world[config.OBO_PREFIX + fact_id]
        if fact_class is not None and fact_class in ancestors:
            parent_steps = explain_class(fact_class, hidden_facts)
            return [label, "is " + with_article(parent_steps[0])] + parent_steps[1:]

    return [label, "no reason found (not non-vegetarian)"]


def foodon_class_of(ingredient_individual):
    """
    In plain English: an ingredient individual belongs to our "Ingredient"
    class AND to one FoodOn class; this returns the FoodOn one.

    Example: foodon_class_of(project.ing_FOODON_00001061) -> obo.FOODON_00001061
    """
    for category in ingredient_individual.is_a:
        if category.iri.startswith(config.OBO_PREFIX):
            return category
    return None


def explain(ingredient_individual) -> str:
    """
    In plain English: a human-readable reason chain for why an ingredient is
    non-vegetarian.

    Example: explain(project.ing_FOODON_03305003)
             -> "worcestershire sauce → contains anchovy food product →
                 is a fish food product → non-vegetarian"
    """
    food_class = foodon_class_of(ingredient_individual)
    steps = explain_class(food_class, read_hidden_facts())
    return " → ".join(steps)


def uses_hidden_fact(ingredient_individual) -> bool:
    """
    In plain English: is this ingredient non-vegetarian because of one of OUR
    hidden-ingredient facts (something FoodOn's family tree alone would miss)?
    We can tell from its explanation chain: "contains ..." or "listed as
    non-vegetarian" steps come from hidden_ingredients.csv.

    Example: uses_hidden_fact(chicken_broth) -> True
             uses_hidden_fact(bacon)         -> False  (FoodOn's tree already says meat)
    """
    if not is_non_vegetarian(ingredient_individual):
        return False
    chain = explain(ingredient_individual)
    return "→ contains " in chain or "listed as non-vegetarian" in chain


def read_links() -> dict:
    """
    In plain English: reads data/links.csv into a dict from each recipe
    ingredient name to its FoodOn ID ("NONE" if it couldn't be linked).

    Example: read_links()["bacon"] -> "FOODON_00001061"
    """
    links = {}
    with open(config.LINKS_CSV, "r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            links[row["name"]] = row["chosen_id"]
    return links


def ingredient_for_name(project, ingredient_name: str, links: dict):
    """
    In plain English: finds the ingredient individual for a recipe's
    ingredient name, or None if the name couldn't be linked to FoodOn.

    Example: ingredient_for_name(project, "bacon", links) -> aproniche.ing_FOODON_00001061
    """
    foodon_id = links.get(ingredient_name.lower().strip(), "NONE")
    if foodon_id == "NONE":
        return None
    return project.world[config.PROJECT_IRI + "ing_" + foodon_id]


def ingredient_status(ingredient_individual) -> str:
    """
    In plain English: the verdict for ONE ingredient: "vegetarian",
    "non-vegetarian", or "unknown" (couldn't be linked, passed in as None).

    Example: ingredient_status(None) -> "unknown"
    """
    if ingredient_individual is None:
        return "unknown"
    if is_non_vegetarian(ingredient_individual):
        return "non-vegetarian"
    return "vegetarian"


def rewrite_ingredient_names(ner_names: list, result: dict, project, links: dict) -> list:
    """
    In plain English: shows the vegetarianized recipe in the recipe's OWN
    wording. For each original ingredient name, says what it became.

    Input:  the recipe's ingredient names (its NER list), the dict returned by
            vegetarianize(), the project ontology, and read_links().
    Output: a list of [original name, new name, was it swapped? (True/False)].

    Example: rewrite_ingredient_names(["chicken broth", "milk"], result, project, links)
             -> [["chicken broth", "vegetable broth", True], ["milk", "milk", False]]
    """
    # Which ingredient individuals were swapped, and for what?
    swap_by_original = {}
    for swap in result["swaps"]:
        swap_by_original[swap["original"].name] = swap

    lines = []
    for name in ner_names:
        individual = ingredient_for_name(project, name, links)
        if individual is not None and individual.name in swap_by_original:
            lines.append([name, swap_by_original[individual.name]["substitute_name"], True])
        else:
            lines.append([name, name, False])
    return lines
