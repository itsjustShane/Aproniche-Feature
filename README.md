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
| 2 | Notebooks 02 (recipe sample) and 03 (ingredient linking) | ✅ done (92.2% of ingredient occurrences linked) |
| 3 | Notebooks 04–06, `core.py`, hidden-ingredient facts | not started |
| 4 | Notebook 07 (evaluation), Streamlit app, `HOW_IT_WORKS.md`, `PRESENTATION_NOTES.md` | not started |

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
├── notebooks/             # 00-07, run in order
├── app/                   # Streamlit demo (milestone 4)
├── data/
│   ├── raw/               # full_dataset.csv goes here (not committed)
│   ├── cache/             # saved Gemini responses
│   └── review/            # CSVs to fill in by hand
├── ontology/
│   ├── foodon.owl         # downloaded by notebook 00 (not committed)
│   └── aproniche.owl      # our small project ontology (milestone 3)
└── results/               # evaluation tables and charts (milestone 4)
```

## 6. References

- Dooley, D. M., et al. (2018). FoodOn: A harmonized food ontology to increase global food traceability, quality control and data integration. *npj Science of Food*, 2, 23.
- Bień, M., et al. (2020). RecipeNLG: A Cooking Recipes Dataset for Semi-Structured Text Generation. *INLG 2020*.
- Shirai, S. S., et al. (2021). Identifying Ingredient Substitutions Using a Knowledge Graph of Food. *Frontiers in Artificial Intelligence*, 3.
- owlready2 documentation: https://owlready2.readthedocs.io
- Gemini structured output docs: https://ai.google.dev/gemini-api/docs/structured-output
