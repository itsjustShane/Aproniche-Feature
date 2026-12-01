# Aproniche Feature: Ontology-Grounded Vegetarian Ingredient Substitution

A CPSC 583 (Knowledge Representation and Reasoning, Cal State Fullerton) term project by Shane Smeaton.
It is a standalone prototype of a feature that will later go into the larger Aproniche app.

**What it does:** given a recipe's ingredient list, it links each ingredient to the **FoodOn** food ontology, uses an **OWL reasoner** (HermiT) to work out which ingredients are non-vegetarian, swaps those for **reasoner-verified** vegetarian substitutes, and re-checks the result with **SPARQL**. Each recipe ends up as *vegetarian*, *not vegetarian*, or *unknown*.

**Core principle:** *the LLM proposes, the ontology decides.* Gemini suggests ingredient links and substitutes, but it never decides whether something is vegetarian.

---

## Project status

| Milestone | Contents | Status |
|---|---|---|
| 1 | Skeleton, `config.py`, notebooks 00 (setup check) and 01 (explore FoodOn) | ✅ done |
| 2 | Notebooks 02 (recipe sample) and 03 (ingredient linking) | ✅ done (93.3% of ingredient occurrences linked) |
| 3 | Notebooks 04–06, `core.py`, hidden-ingredient facts | ✅ done (all test cases pass; bad substitute rejected; 3 showcases work) |
| 4 | Notebook 07 (evaluation), Streamlit app, `HOW_IT_WORKS.md`, `PRESENTATION_NOTES.md` | not started |

### Changes from the build spec (and why)

| Change | Why |
|---|---|
| Python 3.14 instead of 3.12 | Shane's choice; everything was tested on 3.14.7 |
| FoodOn is loaded with `get_ontology(str(path))` | The spec's `Path.as_uri()` form fails on Windows paths |
| 3 extra meat roots: *piece of animal*, *piece(s) of animal*, *animal* | FoodOn files butcher's cuts (beef tenderloin, pork roast), animal pieces (crab meat, ground turkey) and "turkey" outside the spec's 4 roots; without these they counted as vegetarian. No egg, dairy or honey class is under them. |
| SPARQL uses `?x a/rdfs:subClassOf* ex:NonVegetarianIngredient` instead of `?x a ex:NonVegetarianIngredient` | In owlready2, `a` only matches *direct* types, so the spec's query missed ordinary meat (e.g. chicken) and only caught hidden-ingredient items. Notebook 06 demonstrates this and cross-checks all 150 recipes. |
| Two extra hidden facts: generic *broth* and *broth or stock food product* are non-vegetarian | Shane's decision to treat unspecified broth cautiously (vegetable stock is not affected) |
| Linker: `config.SEARCH_SYNONYMS` (e.g. broth → stock, seitan → wheat gluten) and a "fair turn" shortlist | FoodOn says "vegetable stock", never "vegetable broth", so good substitutes couldn't be verified; the fair turn stops one common word ("smoked") crowding out the key word ("paprika") |
| Cached link answers are reused only if the shortlist is the same | If the shortlist changes, it's a different question for Gemini |

---

## 1. One-time manual setup (you do these by hand)

1. **Python 3.12 or newer** from python.org. During install, tick **"Add python.exe to PATH."** This project was built and tested on **Python 3.14.7**.
2. **Java 21.** Install Eclipse Temurin 21 from https://adoptium.net and enable **"Set JAVA_HOME"** and **"Add to PATH"** (Oracle Java 21 also works and is what this project was tested with). The HermiT reasoner is a Java program. Check it with `java -version` in a *new* PowerShell window.
3. **VS Code** with the **Python** and **Jupyter** extensions.
4. **Gemini API key** from Google AI Studio (https://aistudio.google.com). Copy `.env.example` to `.env` and replace the placeholder with your key. Never paste the key into code; `.env` is git-ignored.
   - If notebook 00 reports *"The Gemini API free tier is not available for this project"*, either enable billing for that Google Cloud project at https://aistudio.google.com/billing, or create a key in a project that still has the free tier.
5. **RecipeNLG dataset:** go to https://recipenlg.cs.put.poznan.pl/, accept the terms, and download `dataset.zip`. Unzip it and put `full_dataset.csv` (about 2 GB) in `data\raw\`.
   - If that site is down (it was unreachable on 11/30/26), the identical file (same size, 2,294,981,083 bytes, and same content hash), including the RecipeNLG license and paper, is mirrored at https://huggingface.co/datasets/innovate-data/RecipeNLG. Download it with the command below. The RecipeNLG license allows non-commercial research and educational use only.

     ```powershell
     curl.exe -L -o data\raw\full_dataset.csv "https://huggingface.co/datasets/innovate-data/RecipeNLG/resolve/main/RecipeNLG_dataset.csv"
     ```

> **OneDrive note:** if the project folder is inside OneDrive, consider pausing sync while you work (or excluding `.venv`, `data\raw` and `ontology\foodon.owl`). Those are large, and OneDrive can lock files while it uploads.

## 2. Create the Python environment (PowerShell)

From the project folder (the one containing this README):

```powershell
py -3.14 -m venv .venv          # or: py -3.12 -m venv .venv
# If the next line errors with "running scripts is disabled", run this once:
#   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

In VS Code, open a notebook, click **Select Kernel** (top right), and choose the `.venv` Python.

### Package versions (pinned in `requirements.txt`, tested 11/30/26)

| Package | Version | Used for |
|---|---|---|
| owlready2 | 0.51 | loading OWL ontologies, SPARQL, running the HermiT reasoner |
| pandas | 3.1.2 | reading the recipe CSV, tables |
| google-genai | 3.6.1 | calling Gemini |
| pydantic | 2.14.4 | checking Gemini's JSON answers have the right shape |
| python-dotenv | 1.2.4 | reading the API key from `.env` |
| streamlit | 1.67.0 | the demo app |
| jupyter | 1.1.1 | running the notebooks |
| matplotlib | 3.11.2 | evaluation charts |

## 3. How to run

Run the notebooks **in order**, top to bottom (in VS Code: **Run All**).

| Notebook | What it does |
|---|---|
| `notebooks\00_setup_check.ipynb` | Pre-flight checklist (Python, packages, Java, API key, dataset); downloads FoodOn if missing |
| `notebooks\01_explore_foodon.ipynb` | Loads FoodOn, searches it, shows family trees, runs a SPARQL query, and demonstrates FoodOn's gaps |
| `notebooks\02_recipe_sample.ipynb` | Picks the seeded dev (50) and eval (100) recipe sets from RecipeNLG (takes a few minutes) |
| `notebooks\03_link_ingredients.ipynb` | Links every ingredient name to a FoodOn class (shortlist + Gemini); writes `links.csv` and the review CSV |
| `notebooks\04_build_project_ontology.ipynb` | Builds our small ontology (FoodOn extract + hidden-ingredient facts + recipes), runs the HermiT reasoner, checks the test cases, saves `ontology\aproniche.owl`; writes Gemini's hidden-fact suggestions for review |
| `notebooks\05_substitutions.ipynb` | Gemini proposes vegetarian substitutes; each is linked to FoodOn and checked by the reasoner; non-vegetarian ones are rejected (including a planted bad candidate) |
| `notebooks\06_vegetarianize.ipynb` | End-to-end demo on the three showcase recipes, using the query-time functions in `core.py` |

Notebooks 04–06 take about 1–2 minutes each once the Gemini caches are filled (the committed caches already are).

### Files you can edit by hand

| File | What it's for |
|---|---|
| `data\hidden_ingredients.csv` | Facts FoodOn is missing ("worcestershire sauce contains anchovy"). Add a row, then re-run notebooks 04 → 05 → 06. |
| `data\review\hidden_suggestions.csv` | Gemini's suggested extra facts. Copy any row you agree with into `hidden_ingredients.csv`. Never applied automatically. |
| `data\review\linking_review.csv` | 50 links to mark correct (y/n), for notebook 07 |
| `data\review\substitution_review.csv` | 30 substitutions to score 1–5, for notebook 07 |

To run a notebook from PowerShell instead (with `.venv` activated):

```powershell
jupyter nbconvert --to notebook --execute --inplace notebooks\00_setup_check.ipynb
```

## 4. Troubleshooting

**owlready2 can't find Java.** Find where Java is installed:

```powershell
where.exe java
```

Then add this near the top of the notebook, using your real path:

```python
import owlready2
owlready2.JAVA_EXE = r"C:\Program Files\Eclipse Adoptium\jdk-21...\bin\java.exe"  # adjust to the real path
```

**Loading FoodOn fails with `OSError: [Errno 22] Invalid argument: '/C:/...'`.** Pass owlready2 a plain file path, `get_ontology(str(path)).load()`, not `path.as_uri()`. The URI form breaks on Windows paths; the notebooks already use the working form.

**PowerShell says "running scripts is disabled".** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate `.venv` again.

**`nbconvert` prints red warnings about "Proactor event loop" or "TCP without encryption".** These are harmless. The notebook still runs, and the line `Writing ... bytes` means it succeeded.

## 5. Project layout

```
Aproniche-Feature/
├── README.md              # this file
├── requirements.txt       # pinned Python packages
├── .env.example           # copy to .env and add your Gemini key
├── config.py              # every path and setting, in one place
├── core.py                # shared functions: Gemini, linker, class copier, query-time checks
├── notebooks/             # 00-07, run in order
├── app/                   # Streamlit demo (milestone 4)
├── data/
│   ├── raw/               # full_dataset.csv goes here (not committed)
│   ├── recipes_dev.json   # 50 recipes for building and debugging
│   ├── recipes_eval.json  # 100 held-out recipes for evaluation
│   ├── links.csv          # ingredient name -> FoodOn class
│   ├── hidden_ingredients.csv  # hand-written facts FoodOn is missing
│   ├── cache/             # saved Gemini responses
│   └── review/            # CSVs to fill in by hand
├── ontology/
│   ├── foodon.owl         # downloaded by notebook 00 (not committed)
│   └── aproniche.owl      # our small project ontology
└── results/               # evaluation tables and charts (milestone 4)
```

## 6. References

- Dooley, D. M., et al. (2018). FoodOn: A harmonized food ontology to increase global food traceability, quality control and data integration. *npj Science of Food*, 2, 23.
- Bień, M., et al. (2020). RecipeNLG: A Cooking Recipes Dataset for Semi-Structured Text Generation. *INLG 2020*.
- Shirai, S. S., et al. (2021). Identifying Ingredient Substitutions Using a Knowledge Graph of Food. *Frontiers in Artificial Intelligence*, 3.
- owlready2 documentation: https://owlready2.readthedocs.io
- Gemini structured output docs: https://ai.google.dev/gemini-api/docs/structured-output
