# Presentation Notes: Aproniche Vegetarian Substitution

*Draft by the coding agent; Shane edits. Numbers come from `results/summary.csv` (notebook 07). Rows marked ⏳ are waiting for Shane's hand reviews: fill in the CSVs in `data/review/`, re-run notebook 07, and copy the new values here.*

---

## 1. 30-second pitch

> Ask an LLM to make a recipe vegetarian and it usually does a decent job, but it can't *show* you why, and it confidently says "vegetarian" even about ingredients it can't really check. I built a system where **the LLM proposes and an ontology decides**. Each ingredient is linked to FoodOn, a 40,000-class food ontology. An OWL reasoner works out which ingredients are non-vegetarian, including *hidden* ones like chicken broth or Worcestershire sauce that FoodOn alone misses. Then the system swaps in substitutes that the reasoner has verified. Every decision comes with a reason chain, and when the system can't identify an ingredient it says "unknown" instead of guessing.

---

## 2. Demo script (about 5 minutes)

**Before class:** activate `.venv` and run `streamlit run app\app.py`. The first load takes about 10 seconds (the reasoner runs once). Keep notebook 06 open in a second tab as a backup.

1. **Chicken Cacciatore (⭐ first in the results): obvious meat.**
   - Point out the red *Not vegetarian* badge and the 🔴 *chicken* row with its FoodOn class.
   - Open **Why?**: `chicken meat food product → is a poultry meat food product → non-vegetarian`. *"The reasoner worked this out from FoodOn's family tree."*
   - Click **Make it vegetarian**: Original and Vegetarian version appear side by side, chicken → **firm tofu** (1:1 by weight), then the green *verified* banner.
2. **Broccoli Chowder: the hidden ingredient (the key slide).** Type **chowder** in the sidebar's *Recipe title* box (press Enter), or flip on *Only recipes with a hidden ingredient* to show the filter.
   - Note the orange **Hidden ingredient** badge. Nothing in the list *says* meat; point at 🔴 *chicken broth*.
   - **Why?**: `chicken broth → contains chicken meat food product → is a poultry meat food product → non-vegetarian`.
   - *"FoodOn files chicken broth under 'soup'. It doesn't know it contains chicken. That 'contains' fact is ours. This layer of hidden-ingredient facts is the project's main contribution."*
   - Click: chicken broth → **vegetable broth**, which the reasoner verified (it linked to FoodOn's *vegetable stock*).
3. **Crazy Cheese Straws: the control.**
   - Parmesan and egg are 🟢. *"They're animal products, but vegetarian. The definition points at meat roots, not 'animal food product'."* (Be ready for the rennet question; see Q&A.)
4. **(Optional) search by ingredient.** Type **worcestershire** in *Contains ingredient* to show 11 recipes with the anchovy-containing sauce, or set the *Verdict* filter to **Unknown**. *"It found nothing non-vegetarian, but couldn't identify an ingredient, so it won't promise. That's the open-world assumption."*
5. **(Optional, notebook 05)** Show the ❌ REJECTED cell: the planted *chicken bouillon cube* plus Gemini's own *cream of celery soup* suggestion, both rejected by the reasoner.

---

## 3. Results

### Building the knowledge

| What | Number |
|---|---|
| FoodOn classes / our extract | 40,107 / 774 (each linked class plus its parent chain) |
| Reasoner time on the extract | ≈ 7–10 s (full FoodOn: didn't finish in 8 min) |
| Ingredient occurrences linked to FoodOn | **93.3%** (1,074 of 1,151) |
| FoodOn's tree alone, on the spec's 10 test foods | 5 of 10 right (misses both broths, Worcestershire, lard, gelatin) |
| With our hidden-ingredient layer | **10 of 10** (+ beef tenderloin and milk checks) |
| Hidden-ingredient facts | 20 (12 hand-written + 8 Gemini suggestions approved by Shane) |
| Substitutes proposed by Gemini / accepted | 156 / **139** |
| …rejected: not in FoodOn (can't verify) / duplicate / **reasoner said non-vegetarian** | 14 / 1 / **3** (planted bouillon cube, Gemini's "cream of celery soup", "vegetarian herb stuffing mix") |
| Recipes where SPARQL and the reasoner disagree | 0 of 150 |

### All 150 recipes, our system

| | Vegetarian | Not vegetarian | Unknown |
|---|---|---|---|
| Before | 19 | 118 | 13 |
| After `vegetarianize` | 85 | **0** | 65 |

### Evaluation on the 100 held-out recipes (notebook 07)

| Metric | Value |
|---|---|
| Original recipes flagged not vegetarian | 79% |
| LLM-only baseline: auto-flagged violations | 14% (*biased; many are wording artifacts, see below*) |
| Our system: auto-flagged violations | 0% (*by construction*) |
| LLM-only baseline: **confirmed** violations | ⏳ |
| Our system: **confirmed** violations | ⏳ |
| Misses found in 20 random unflagged outputs | ⏳ |
| Recipes with a hidden ingredient | 30 |
| …baseline auto-flagged on those | 46.7% |
| …ours | 0% |
| Control recipes flagged | 2 of 20, **both real catches** (hamburger, meat drippings) that the keyword sampler missed ⏳ confirm |
| Our "unknown" rate after vegetarianizing | 46% |
| Linking accuracy (50 sampled links) | ⏳ |
| Substitute quality (30 sampled, 1–5) | ⏳ |

Charts: `results/verdicts_by_system.png`, `results/hidden_ingredient_breakdown.png`, `results/substitute_quality.png`.

### How to talk about the results honestly

- **The auto-flagged baseline numbers overstate its mistakes.** Gemini often wrote "*vegetarian* worcestershire sauce" or "*vegetarian* gravy": it *knew* about the hidden ingredient. But FoodOn has no vegetarian Worcestershire class, so our linker mapped it to the ordinary one. Those should be confirmed as **not** violations. Real baseline slips are the cases where it kept or swapped in something that hides meat: *stuffing mix* (×2) and *cream of celery soup* (×3, used as a swap for cream of chicken soup; whether that counts depends on our approved fact that cream of celery soup usually contains chicken stock).
- **Likely bottom line (confirm after review):** a well-prompted LLM is already decent at vegetarian rewriting; our system **(a) never left a known violation, (b) explains every decision, (c) caught hidden meat that both the LLM and the keyword filter missed**, at the cost of saying "unknown" for 46% of recipes it can't fully verify.
- **Biggest lever for improvement:** the unknown rate (better linking; FoodOn lacks plain "beef", "beef stock", "oil", "bread crumbs").

---

## 4. Likely questions (short answers)

**Why not just ask the LLM?**
It's often right, but (1) it can't prove it: no reason chain you can check; (2) it's confidently wrong in a way you can't detect (it swapped cream of chicken soup for cream of celery soup, which usually contains chicken stock); (3) it never says "I don't know". Our system's decisions come from explicit rules and facts a human can inspect and fix.

**Why not reason over all of FoodOn?**
HermiT didn't finish in 8 minutes on 40,000 classes. We copy only the classes our recipes need plus their parent chains (774) and keep the original FoodOn IRIs, so the reasoner finishes in seconds with nothing relevant lost.

**What is the open-world assumption and where does it show up?**
In OWL, what isn't stated is *unknown*, not *false*. It's why we have three verdicts: if an ingredient can't be identified, the recipe is "unknown", not "vegetarian". Not knowing that "beef stock" is meat doesn't prove it isn't.

**Why aren't eggs non-vegetarian if they're animal products?**
Because our definition is lacto-ovo vegetarian: no meat, poultry, fish or shellfish, or products made from them. The definition points at the *meat roots*, not FoodOn's "animal food product" class, which also contains eggs, milk and honey.

**What does "hidden ingredient" mean, and why is that your contribution?**
Foods whose names don't say meat but are made from it: broth, Worcestershire sauce (anchovy), gelatin, lard, cream of chicken soup. FoodOn classifies them by *what they are* (soup, condiment), not by *what they contain*. We add a small layer of "contains" facts, and the recursive definition lets the reasoner chain them (Worcestershire → anchovy → fish → non-vegetarian).

**How do you know the substitutes are good?**
Two separate checks. *Vegetarian:* guaranteed by the reasoner; three were rejected, including one of Gemini's. *Culinary quality:* a human scored 30 random substitutes from 1 to 5 (⏳ average).

**What did the LLM do, and not do?**
It *did*: pick the right FoodOn class from a shortlist we built, propose substitutes, propose candidate hidden facts, and act as the baseline. It did *not* decide anything about vegetarian status. Its links are checked against the shortlist, its substitutes are checked by the reasoner, and its suggested facts are approved by a human (one too-broad suggestion, "cream soup contains chicken", was left out because it would have hit cream of mushroom soup).

**What went wrong along the way?** (Good to volunteer one.)
The spec's SPARQL query (`?x a ex:NonVegetarianIngredient`) only matched *direct* types in owlready2, so it caught chicken broth but **missed plain chicken**. We found it by cross-checking SPARQL against the reasoner on every recipe, and fixed it with `a/rdfs:subClassOf*`. We also found that FoodOn keeps butcher's cuts outside the meat-product branch, so beef tenderloin was "vegetarian" until we added a "piece of animal" root.

**What about parmesan (animal rennet)?**
Traditional parmesan uses animal rennet, which some vegetarians avoid. We treat all cheese as vegetarian and say so; one extra hidden fact ("parmesan contains animal rennet") would change that.

**What would you do with more time?**
Reduce the 46% unknown rate (better linking, a few more FoodOn classes or synonyms); ranked substitutes chosen by role and co-occurrence; quantities and recipe directions; more diets (vegan, allergens) by adding roots and facts; integrate it into the Aproniche app.
