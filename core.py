"""
core.py - the small set of functions shared by several notebooks and the app.

In plain English: if two notebooks need the exact same piece of logic, it lives
here, written once, so the two can never drift apart. Notebooks do
`import core` and then call, for example, `core.link_ingredient(...)`.

Right now this file holds the "entity linker" (used by notebooks 03, 05 and 07),
which connects an ingredient name like "chicken breasts" to a FoodOn class.
The query-time functions (load_project, check_recipe, vegetarianize, ...) are
added in milestone 3.
"""

import json
import os
import time
from typing import Literal

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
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
    settings = types.GenerateContentConfig(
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
    off the shelf. For each useful word in the name, search FoodOn's labels,
    keep only FoodOn's own food classes, and rank them by how many of the
    name's words their label contains.

    Input:  an ingredient name, and the World holding FoodOn.
    Output: up to config.SHORTLIST_SIZE [FoodOn ID, label] pairs, best first.

    Example: build_shortlist("chicken broth", world_foodon)[0]
             -> ["FOODON_03303004", "chicken broth"]
    """
    search_words = words_to_search(ingredient_name)
    # For SCORING we use every word of the name, including descriptive ones,
    # so "ground beef" ranks "beef (ground)" above "beef fat".
    scoring_words = words_to_search(ingredient_name, skip_stopwords=False)
    candidates = {}  # FoodOn ID -> label (a dict, so each class is kept once)
    for word in search_words:
        # Search with the singular form too, so "breasts" finds "chicken breast".
        for search_form in [word, singular(word)]:
            matches = world_foodon.search(label="*" + search_form + "*", _case_sensitive=False)
            for match in matches:
                # Only FoodOn's own classes (other imported ontologies use other prefixes).
                if "FOODON_" in match.iri and len(match.label) > 0:
                    candidates[match.name] = str(match.label.first())

    scored = []
    for class_id in candidates:
        label = candidates[class_id]
        if label.lower().startswith("obsolete"):
            continue  # retired FoodOn classes; never link to these
        words_of_label = label_words(label)
        # Score = how many of the ingredient's words appear as whole words in the label.
        score = 0
        for word in scoring_words:
            if word_in_label(word, words_of_label):
                score = score + 1
        if score == 0:
            continue  # only a partial-word match, e.g. "mallard" for "lard"
        # Extra words = label words that aren't in the ingredient name. Fewer
        # extras usually means a more general class. "food", "product" and
        # "meat" don't count, so "bacon food product" ranks above "bacon (raw)".
        extra_words = 0
        for label_word in words_of_label:
            if label_word in ["food", "product", "meat"]:
                continue
            if not word_in_label(label_word, scoring_words):
                extra_words = extra_words + 1
        # Sorting these lists puts: highest score first, then fewest extra
        # words, then shortest label.
        scored.append([-score, extra_words, len(label), label, class_id])
    scored.sort()

    shortlist = []
    for negative_score, extra_words, label_length, label, class_id in scored[:config.SHORTLIST_SIZE]:
        shortlist.append([class_id, label])
    return shortlist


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
    result = {"ingredient": ingredient_name, "chosen_id": "NONE", "label": "",
              "confidence": "", "reason": "", "status": "none"}
    if len(shortlist) == 0:
        result["reason"] = "no FoodOn label contains any word of this name"
        return result

    # Check the cache first: if we've asked about this name before, reuse the answer.
    if ingredient_name in cache:
        answer = cache[ingredient_name]["response"]
    else:
        prompt = make_linking_prompt(ingredient_name, shortlist)
        answer = ask_gemini_for_json(gemini_client, prompt, LinkChoice)
        if answer is None:
            result["status"] = "error"
            result["reason"] = "Gemini did not answer (gave up after retries)"
            return result  # not cached, so the next run tries again
        shortlist_ids = []
        for class_id, label in shortlist:
            shortlist_ids.append(class_id)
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
