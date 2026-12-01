# How Aproniche Works: a plain-English guide

*Reading time: about 20 minutes. Written for someone who knows basic Python but is new to ontologies, OWL, SPARQL and LLM APIs.*

---

## 1. The whole project in one story

Let's follow one real recipe from our data: **Broccoli Chowder** (RecipeNLG recipe #174886). Its ingredient list is:

> chicken broth, carrot, broccoli, velveeta cheese, milk

A vegetarian can't eat this as written, but nothing in the list *says* "meat". The problem is hidden inside **chicken broth**. Here is what the system does with it.

**Step 1: Pick the recipe (notebook 02).** We read the first 300,000 of RecipeNLG's 2.2 million recipes and pick a fixed random sample of 150: 50 for building and debugging (the *dev* set, which includes Broccoli Chowder) and 100 held back for the final test (the *eval* set). RecipeNLG already provides cleaned ingredient names ("chicken broth", not "1 large can chicken broth").

**Step 2: Identify each ingredient (notebook 03).** The computer doesn't know what "chicken broth" *is*, so we connect each name to a class in **FoodOn**, a large, expert-built food ontology (a family tree of ~40,000 food categories). Our code first pulls a **shortlist** of up to 15 FoodOn classes whose labels share words with the name, like a librarian pulling possibly relevant books off the shelf. Then **Gemini** (an LLM) picks the best match *from that shortlist only*, or says NONE. Result: "chicken broth" → FoodOn class `FOODON_03303004` *chicken broth*. "velveeta cheese" → *cheese food product*. "milk" → *animal milk*.

**Step 3: Build a small ontology (notebook 04).** FoodOn is too big for the reasoner (it didn't finish in 8 minutes), so we copy just the classes we need (each linked class plus its whole chain of parents: 774 classes) into our own small ontology, `aproniche.owl`. We add:
- a **definition**: an ingredient is a `NonVegetarianIngredient` if it sits under one of our **meat roots** (mammalian meat, poultry meat, fish, shellfish, plus three "piece of animal" roots), **or** if it *contains* something non-vegetarian;
- **hidden-ingredient facts** that FoodOn is missing, written by hand in `data/hidden_ingredients.csv`, e.g. *chicken broth contains chicken meat*;
- one **individual** (a specific thing) per ingredient and per recipe: `recipe_174886 has_ingredient ing_FOODON_03303004`.

**Step 4: Let the reasoner think (notebook 04).** The **HermiT reasoner** reads all of that and works out, purely by logic: chicken broth *contains* chicken meat; chicken meat is a kind of *poultry meat*; poultry meat is a meat root; so chicken broth is a `NonVegetarianIngredient`. Nobody typed that conclusion in. It was **inferred**. Milk, carrot, broccoli and cheese are not.

**Step 5: Check the recipe with SPARQL (notebook 06).** A **SPARQL** query asks: "which ingredients of recipe #174886 are non-vegetarian?" Answer: chicken broth. Verdict: **not vegetarian**.

**Step 6: Find a vetted substitute (notebook 05, done ahead of time).** Earlier, for every non-vegetarian ingredient, Gemini *proposed* up to three vegetarian substitutes with a ratio and a usage note. For chicken broth it proposed *vegetable broth*, *mushroom broth* and *water*. Each proposal was linked to FoodOn ("vegetable broth" → *vegetable stock*), added to the ontology, and **checked by the reasoner**. Anything the reasoner found non-vegetarian was deleted. (We also planted a deliberately bad candidate, *chicken bouillon cube*, and the reasoner rejected it: it contains chicken.)

**Step 7: Swap and re-check (notebook 06 / the app).** `vegetarianize` builds a **new** recipe (the original is untouched), swaps chicken broth for the first vetted substitute, vegetable broth (1:1 by volume), and runs the SPARQL check again. Verdict: **vegetarian**. And it can say *why* chicken broth had to go:

> chicken broth → contains chicken meat food product → is a poultry meat food product → non-vegetarian

**The core principle throughout: the LLM proposes, the ontology decides.** Gemini helps with language (matching names, suggesting substitutes) but never decides whether something is vegetarian.

---

## 2. The pipeline at a glance

```mermaid
flowchart LR
    A[RecipeNLG recipes] --> B[Link each ingredient name<br/>shortlist from FoodOn + Gemini picks]
    B --> C[Small project ontology<br/>FoodOn extract + our hidden-ingredient facts]
    C --> D[HermiT reasoner<br/>infers which ingredients are non-vegetarian]
    D --> E[SPARQL check<br/>vegetarian / not vegetarian / unknown]
    E --> F[Vetted substitutes<br/>Gemini proposes, reasoner verifies]
    F --> G[Re-check with SPARQL]
    G --> H[Output: new ingredient list,<br/>swaps, verdict, reason chains]
```

| Step | Where it lives |
|---|---|
| Setup check, download FoodOn | `notebooks/00_setup_check.ipynb` |
| Explore FoodOn, show its gaps | `notebooks/01_explore_foodon.ipynb` |
| Sample recipes | `notebooks/02_recipe_sample.ipynb` |
| Link ingredients | `notebooks/03_link_ingredients.ipynb` + `core.link_ingredient` |
| Build ontology, reason | `notebooks/04_build_project_ontology.ipynb` |
| Substitutes | `notebooks/05_substitutions.ipynb` |
| Check, swap, explain | `core.py` (Part 4), used by `notebooks/06_vegetarianize.ipynb` and `app/app.py` |
| Evaluation | `notebooks/07_evaluation.ipynb` |

---

## 3. Glossary

**Ontology.** A carefully organized description of a subject: its categories, how they relate, and rules about them. *Example:* FoodOn is an ontology of food; `aproniche.owl` is our small one.

**Class.** A category of things. *Example:* "bacon food product", "NonVegetarianIngredient".

**Individual.** One specific thing, as opposed to a category. *Example:* `ing_FOODON_00001061` is "the bacon used in our recipes"; `recipe_174886` is Broccoli Chowder. (We use one shared individual per kind of ingredient, a deliberate simplification.)

**Property.** A named relationship. *Object properties* link two things (`recipe_174886 has_ingredient ing_FOODON_03303004`); *data properties* attach a value such as text (`ratio = "1:1 by volume"`).

**Subclass.** If every bacon is a pork product, *bacon* is a subclass of *pork*. *Example:* chicken meat food product is a subclass of poultry meat food product.

**Ancestor.** A parent, a parent's parent, and so on up the tree. *Example:* "mammalian meat food product" is an ancestor of bacon.

**OWL (Web Ontology Language).** The standard language for writing ontologies, with precise logical meaning so reasoners can draw conclusions. *Example:* FoodOn and `aproniche.owl` are OWL files.

**RDF.** The data format underneath OWL: everything is stored as *triples*. *Example:* `aproniche.owl` is saved in RDF/XML.

**Triple.** One fact in the form *subject – relationship – object*. *Example:* "chicken broth – subClassOf – chicken soup food product".

**IRI.** A permanent ID written like a web address. *Example:* `http://purl.obolibrary.org/obo/FOODON_00001061` is bacon. Our copies keep FoodOn's IRIs, so they mean exactly the same thing.

**FoodOn.** A public, expert-maintained food ontology (Dooley et al., 2018) with ~40,000 classes. *Example:* it knows bacon is a pork product but not that Worcestershire sauce contains anchovy.

**Reasoner / HermiT.** A program that reads an ontology and works out everything that logically follows. HermiT is the one owlready2 uses (it's written in Java, which is why Java must be installed). *Example:* it concludes "Worcestershire sauce is non-vegetarian".

**Inference.** A conclusion the reasoner worked out rather than one we typed. *Example:* we never wrote "bacon is a NonVegetarianIngredient".

**Defined (equivalent) class.** A class with a full definition: anything that meets the definition is automatically a member. *Example:* `NonVegetarianIngredient` ≡ (under a meat root) OR (contains some NonVegetarianIngredient).

**Open-world assumption.** OWL's rule that anything not stated is *unknown*, not *false*. *Example:* "oleo" couldn't be linked before we added synonyms. Not knowing it's meat doesn't prove it isn't, so a recipe with an unidentified ingredient is "unknown", not "vegetarian".

**SPARQL.** A query language for RDF/OWL data, a bit like SQL for databases. *Example:* "which ingredients of this recipe are non-vegetarian?"

**`FILTER NOT EXISTS`.** A SPARQL line meaning "keep only results for which this pattern is *not* found". *Example:* `find_substitutes` keeps only substitutes that are **not** non-vegetarian.

**Entity linking.** Connecting a piece of text to the exact thing it refers to in a knowledge base. *Example:* "boneless skinless chicken breasts" → *chicken breast (skinless, boneless)*.

**LLM (large language model).** An AI trained on huge amounts of text that can read and write language. *Example:* Gemini.

**Structured output.** Making the LLM answer in an exact, machine-readable format instead of free text. *Example:* `{"chosen_id": "FOODON_00001061", "confidence": "high", ...}`.

**JSON.** A simple text format for data (lists, key–value pairs). *Example:* our cache files.

**pydantic.** A Python library that checks data has the right shape. *Example:* `core.LinkChoice` describes the fields Gemini must return; answers that don't fit are retried.

**Cache.** A saved copy of earlier answers so we never ask twice. *Example:* `data/cache/linking.json`. Re-running the notebooks makes zero Gemini linking calls, which also makes results repeatable.

**API key.** A secret password that lets our code use Gemini. *Example:* stored only in `.env`, which git ignores.

**Rate limit.** A service's limit on requests per minute; exceeding it returns HTTP 429 ("slow down"). *Example:* `core.ask_gemini_for_json` waits 5, 10, then 20 seconds and retries.

---

## 4. Design decisions and why

**A small extract instead of all of FoodOn.** HermiT did not finish in 8 minutes on full FoodOn, but classifies our ~775-class extract in about 8 seconds. Because we copy each class *with its entire parent chain* and keep the original IRIs, nothing our questions need is lost.

**Non-vegetarian means "under a meat root", not "animal food product".** Eggs, milk, cheese and honey are animal food products in FoodOn, but vegetarians eat them. So the definition points at the meat roots instead.

**Three extra meat roots (a finding).** The spec's four roots (mammalian meat, poultry meat, fish, shellfish *food products*) miss FoodOn's separate "piece of animal" branch, where butcher's cuts live: beef tenderloin, pork roast, veal shank, ground turkey, crab meat. "turkey" can even link to the live animal. We added *piece of animal*, *piece(s) of animal* and *animal* as roots, after checking that no egg, dairy or honey class sits under them. Without them, Beef Tenderloin Steaks would have been called vegetarian.

**The hidden-ingredient layer (the main contribution).** FoodOn classifies foods by *what they are*, not *what they're made from*: chicken broth is a "soup", Worcestershire sauce a "condiment", lard an "animal fat", gelatin a "jellying aid". None sits under a meat root. Our small, hand-checked `hidden_ingredients.csv` adds facts like *Worcestershire sauce contains anchovy*. Because the definition is recursive ("contains some NonVegetarianIngredient"), one fact is enough: the reasoner chains *Worcestershire → anchovy → fish → non-vegetarian* automatically. Gemini may *suggest* new facts (`data/review/hidden_suggestions.csv`), but they're never added without a human copying them over. Shane approved 8 of Gemini's suggestions (e.g. *cream of chicken soup contains chicken*, *hamburger sandwich contains beef*). One later suggestion, *cream soup contains chicken*, was left out because it was far too broad (see Known limitations).

**Generic "broth" is treated as non-vegetarian.** A recipe that just says "broth" usually means meat broth. To be cautious, both FoodOn's *broth* and *broth or stock food product* classes are marked non-vegetarian. *Vegetable stock* is not under either, so it stays a valid substitute. "Chicken-*flavored*" bouillon was deliberately left out, because it may or may not contain chicken.

**Three-valued result: vegetarian, not vegetarian, unknown.** This follows the open-world assumption. If we can't identify an ingredient, we refuse to promise "vegetarian". For a strict vegetarian, an honest "unknown" beats a false "vegetarian". Example: FoodOn has **no Caesar dressing class** (its only "caesar" is *Caesar's mushroom*), so a recipe with Caesar dressing is "unknown", which is the correct, honest answer, since Caesar dressing traditionally contains anchovy.

**"The LLM proposes, the ontology decides."** Gemini is used only where language skill helps: choosing a link *from a shortlist we built*, proposing substitutes, and suggesting hidden facts. Every decision about vegetarian status is made by the reasoner, using rules a human can read, and comes with an explanation chain. In notebook 05 the reasoner rejects a planted bad substitute (chicken bouillon cube for chicken broth). In an earlier development run it also rejected a real Gemini proposal, "condensed vegetable broth", which had been linked to generic *broth*. After the linker improvements that name links to *vegetable stock* and passes, so in the final run every reasoner rejection is the planted test.

**Shared ingredient individuals.** All recipes that use bacon point to the same `ing_FOODON_00001061`. We only care *what kind of thing* an ingredient is, not its quantity or brand, so one individual per kind keeps the ontology small and simple.

**Why eggs and dairy are allowed.** The project's definition of vegetarian is lacto-ovo vegetarian, the most common kind. A vegan mode would add milk, eggs and honey as roots, but that is out of scope.

**The parmesan question.** Traditional Parmigiano-Reggiano is made with animal rennet (from calves' stomachs), which some vegetarians avoid. FoodOn doesn't record rennet for parmesan, and this project treats all cheese as vegetarian. We say so openly; a stricter version could add a hidden fact such as "parmesan cheese contains animal rennet".

**owlready2's built-in SPARQL instead of rdflib.** The original proposal listed rdflib, but owlready2's own SPARQL engine handles everything we need (including `??1` parameters and `FILTER NOT EXISTS`) and sees the reasoner's conclusions directly. One library is simpler than two.

**A SPARQL lesson: `a/rdfs:subClassOf*` (a finding).** The spec's query used `?ingredient a ex:NonVegetarianIngredient`. In owlready2, `a` only matches an individual's *direct* types. After reasoning, the chicken broth individual is directly typed NonVegetarianIngredient, but the chicken individual is only directly a *chicken meat food product*; the non-vegetarian conclusion is one step up, on *poultry meat*. The plain query caught hidden ingredients but **missed ordinary meat**: Chicken Cacciatore came out "vegetarian". The fix is the standard property path `?ingredient a/rdfs:subClassOf* ex:NonVegetarianIngredient` ("has a type that is, or is under, NonVegetarianIngredient"). We found it by cross-checking SPARQL against the reasoner on every recipe; they now agree on all 150. Notebook 06 shows both queries side by side.

**Linker details.** FoodOn's wording differs from recipes': it has "vegetable *stock*" but no "vegetable broth", and "wheat gluten" but no "seitan". A tiny one-way synonym list (`config.SEARCH_SYNONYMS`) adds FoodOn's word to the search. No meat names are mapped, so unlinkable meats like "beef" and "beef stock" stay "unknown". The shortlist also gives each word of a name a fair turn, so a common word ("smoked") can't crowd out the important one ("paprika"). A cached Gemini answer is reused only if the shortlist is identical, because a different shortlist means a different question.

---

## 5. Known limitations

- **Linking is the weakest link.** About 7% of ingredient occurrences don't link (brand names like "velveeta", vague words like "white", or foods FoodOn lacks like "beef stock"). Those recipes end up "unknown". A wrong link can also mislead the reasoner, in either direction.
- **FoodOn has no plain "beef" class.** It's called *bovine meat food product*, and Gemini (correctly following its rules) wouldn't link the word "beef" to it. Recipes with plain "beef" are "unknown".
- **Hidden-ingredient facts are hand-written and incomplete.** They cover what we found in our 150 recipes (20 rows), not every product in the world. Gemini helps find gaps (`hidden_suggestions.csv`), but a human must approve each row.
- **A fact about a broad class spreads to everything beneath it.** This is the reasoner doing its job, but it means one careless row can do damage. In one run Gemini suggested "*cream soup* contains chicken". Approving it would also have made cream of *mushroom* soup non-vegetarian. Notebook 04 now prints how many kinds of food each fact reaches ("also affects N kinds below it"), so broad rows stand out.
- **"Vegetarian X" is linked to plain X.** FoodOn has no "vegetarian Worcestershire sauce" or "vegetarian gravy" class, so the linker maps those names to the ordinary (non-vegetarian) classes. In the evaluation, this makes the LLM-only baseline look worse than it is, which is why every flagged violation is confirmed by hand.
- **Product variation.** Some Worcestershire sauces are vegetarian; some cheeses use animal rennet. The ontology describes the typical product, not the specific bottle in your cupboard.
- **Substitutes are verified as vegetarian, not as tasty.** The reasoner guarantees the swap is vegetarian (as far as our facts go); culinary quality is judged by a human (`substitution_review.csv`).
- **One substitute per ingredient, no quantities.** We swap in the top-ranked vetted substitute and report a ratio, but we don't rewrite quantities or recipe directions (out of scope).
- **The evaluation judges the baseline with our own ontology.** That's biased in our favour, which is why every flagged violation is confirmed by hand (notebook 07).
- **Small scale.** 150 recipes, one LLM, one run at temperature 0. The numbers are indicative, not definitive.
