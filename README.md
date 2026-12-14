<p align="center">
  <a href="package.json"><img src="https://img.shields.io/badge/Vite-5-646CFF?logo=vite&amp;logoColor=white" alt="Vite 5" /></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/FastAPI-0.129-009688?logo=fastapi&amp;logoColor=white" alt="FastAPI" /></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&amp;logoColor=white" alt="Python 3.12" /></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/TensorFlow-2.16-FF6F00?logo=tensorflow&amp;logoColor=white" alt="TensorFlow 2.16" /></a>
</p>

# WearWisely

Body-type-aware fashion recommendations for men. Upload one full-body photo; a frozen
MobileNetV2 backbone with a trained softmax head reads your build (ectomorph, mesomorph or
endomorph), a learned recommender pulls garments from a real 5,534-item catalogue, and an
upper-body virtual fitting room shows how a top would look. No account or database required.

## What it does

- **Two models, one flow** — a body-type classifier and a catalogue recommender, combined with
  transparent body-fit styling rules.
- **Real catalogue** — 5,534 Amazon men's items (4,553 upper / 981 lower) built from 32,753
  interactions, served with live product photos and shop links.
- **Virtual fitting room** — upper-body try-on with `yisol/IDM-VTON` on Hugging Face.
- **Shop by occasion** — eight occasions, each with pre-filled searches for Amazon, Flipkart,
  H&M, Myntra and AJIO.
- **Editorial UI** — React + Vite, light/dark themes, a body-type reading, catalogue cards and a
  single-column result page from phone to desktop.

## The two models

### 1. Body-type classifier (`dl/`, `backend/services/classifier.py`)

A frozen MobileNetV2 backbone feeds a trained softmax head (exported from a logistic-regression
fit). Only the head is trained, which keeps the app's model at 9.6 MB and avoids overfitting
126 photos. Input contract: 224×224 RGB, `mobilenet_v2.preprocess_input`, class order
`ectomorph, endomorph, mesomorph`.

| Metric | Value |
| --- | --- |
| Cross-validation accuracy (126 photos, 5-fold × 3 repeats) | **77.8%** (95% CI 70–84%) |
| Held-out test accuracy (23 unseen photos, app loader) | **82.6%** (19/23; 95% CI 63–93%) |
| Average confidence / ECE | 0.77 / 0.044 |
| Per-class recall (ecto / endo / meso) | 0.89 / 0.71 / 0.67 |

The 4 wrong test photos were predicted at 0.51–0.60 confidence, so the model hedges when it is
unsure. Caveats are real: 126 original photos (58 ectomorph, 31 endomorph, 37 mesomorph),
subjective labels, one scraped dataset. Treat the reading as styling guidance, not a measurement.

### 2. Recommendation model (`recommender/`)

A numpy-only recommender trained on 13,717 users, 5,534 items and 32,753 interactions. It blends
**item-kNN** (co-occurrence cosine) with a **visual BPR model** (`MeanPoolRec`, a FISM-style user
embedding over frozen MobileNetV2 image features) using reciprocal-rank fusion (k=60, 0.5/0.5).
The variant used by the API pairs item-kNN with the visual-only model: NDCG@10 0.095 vs 0.096 for
the best blend, a tie to three decimals, and it can rank any item that has an image.

Offline protocol: per user, last item = test, second-last = validation, rank all ~5.5k untouched
items, 3,116 test users.

| Model | HR@10 | NDCG@10 | AUC |
| --- | --- | --- | --- |
| Popularity | 0.042 | 0.022 | 0.680 |
| Item-kNN (best baseline) | 0.121 | 0.076 | 0.614 |
| Visual similarity (no learning) | 0.059 | 0.030 | 0.780 |
| Learned FISM (ids only) | 0.114 | 0.064 | 0.740 |
| **Rank-fusion: item-kNN + best learned model** | **0.165** (0.152–0.178) | **0.096** (0.088–0.104) | 0.850 |

The blend beats item-kNN by **+0.020 NDCG@10** (95% CI +0.014 to +0.026), replicated on two more
seeds. With only one liked item it raises kNN's hit rate from 0.076 to 0.129; within the same
garment type it is 0.188 vs 0.137. After ranking, `body_fit.py` applies explicit styling rules
(penalise "avoid" items, favour body-appropriate cuts), which is why the list is body-aware even
before the user picks anything.

Honest limits: Amazon-reviewer data, sparse histories (~2.7 items/user), offline metrics rather
than this app's users, and a small lower-body catalogue (981 items).

## Architecture

```mermaid
flowchart LR
  subgraph FE["Browser · React 18 + Vite 5"]
    UP["Upload + photo preview"]
    CARD["ResultCard<br/>reading · catalogue · fitting room"]
    OCC["Shop by occasion"]
  end

  subgraph BE["FastAPI · backend/"]
    PRED["POST /predict"]
    RECAPI["GET /recommend/popular<br/>POST /recommend"]
    TRY["POST /try-on"]
  end

  subgraph MODELS["Models · loaded once per process"]
    CLS["Body-type classifier<br/>frozen MobileNetV2 + softmax head"]
    RECM["Recommender<br/>item-kNN + visual BPR, rank fusion"]
    RULES["Body-fit rules<br/>body_fit.py"]
    CAT[("rec_catalog.jsonl<br/>5,534 items")]
  end

  HF["Hugging Face Space<br/>yisol/IDM-VTON"]

  UP -->|"photo"| PRED
  PRED --> CLS
  CLS -->|"body type + probabilities"| CARD
  CARD -->|"garment, n, probabilities"| RECAPI
  RECAPI --> RECM
  RECM --> CAT
  RECM --> RULES
  RULES -->|"re-ranked picks"| CARD
  CARD -->|"photo + garment URL"| TRY
  TRY --> HF
  HF -->|"try-on image"| CARD
  CARD --> OCC
```

Request flow:

1. **Upload** — the browser sends the photo to `POST /predict`; the backend stores it briefly in
   `temp/`, resizes it, and returns the body type plus all three class probabilities.
2. **First screen** — `GET /recommend/popular` returns six tops and four bottoms tilted towards
   the predicted body type, using the catalogue already loaded in memory.
3. **Refine** — optional liked items go to `POST /recommend`, which ranks the catalogue with the
   kNN + visual blend, then applies body-fit rules.
4. **Try on** — "Try it on" sends the photo and garment URL to `POST /try-on`, which calls the
   IDM-VTON Space and returns a base64 preview.

## Repository layout

```
backend/                  FastAPI application
  main.py                 app setup, CORS, router wiring
  config.py               environment settings and upload limits
  api/                    HTTP routes
    predict.py            POST /predict          photo -> body type + styling content
    recommend.py          /recommend/*           catalogue recommendations
    try_on.py             POST /try-on           IDM-VTON virtual try-on
  services/               business logic used by the routes
    classifier.py         TensorFlow body-type model
    recommend_logic.py    request validation and response shaping
    styling.py            curated body-type content returned by /predict

recommender/              recommender package and offline pipeline
  serve.py                numpy-only recommender used by the API
  body_fit.py             transparent body-fit styling rules
  rec_models.py           item-kNN + visual model
  make_rec_data.py        builds rec_data.npz from the interaction dataset
  export_recommender.py   freezes rec_data.npz -> recommender.npz + catalogue
  rec_eval.py             offline ranking evaluation
  body_fit_check.py       sanity checks for the styling rules
  build_dataset.py        dataset preparation and exploration scripts
  explore_amazon.py
  filter_garments.py
  fetch_images.py

dl/                       classifier training and evaluation pipeline
  train.py                training entry point
  evaluate.py             held-out evaluation, calibration and error analysis
  cross_validate.py       repeated cross-validation
  augment.py              data augmentation
  v1/                     archived first-version scripts

src/                      React frontend
  main.jsx                entry point
  App.jsx                 router shell and theme
  pages/                  Home, How It Works, About
  components/             Navbar, Upload, ResultCard, BodyTypeCard, OccasionPicker, SiteFooter
  lib/                    API URL, occasions, reason labels
  styles/                 App.css, OccasionPicker.css

data/                     datasets and generated models (gitignored)
temp/                     upload scratch space (gitignored)
```

## Running locally

Prerequisites: Node 18+, Python 3.10+, and a virtual environment with the backend requirements.

1. Install frontend dependencies:
   ```bash
   npm install
   ```
2. Create and fill the environment file:
   ```bash
   cp .env.example .env
   ```
   Set `MODEL_REPO` + `MODEL_FILENAME=head_final.keras` (the head used by the app) or
   `LOCAL_MODEL_PATH=dl/saved_model/head_final.keras`, and optionally `HF_TOKEN` to raise the
   try-on quota. The recommender files default to `data/recommender.npz` and
   `data/rec_catalog.jsonl`; if they are absent, set `REC_REPO` to a Hugging Face repo that holds
   them.
3. Install the Python dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Start the backend from the project root:
   ```bash
   uvicorn backend.main:app --reload --port 8000
   ```
5. Start the frontend in a second terminal:
   ```bash
   VITE_API_URL=http://127.0.0.1:8000 npm run dev
   ```

Open `http://localhost:5173`.

### Configuration

| Variable | Side | Purpose |
| --- | --- | --- |
| `HF_TOKEN` | backend | Optional Hugging Face token; raises try-on quota |
| `MODEL_REPO` / `MODEL_FILENAME` | backend | Classifier download from the Hub |
| `LOCAL_MODEL_PATH` | backend | Local classifier file (dev shortcut) |
| `ALLOWED_ORIGINS` | backend | Comma-separated CORS origins |
| `REC_MODEL_PATH` / `REC_CATALOG_PATH` | backend | Local recommender files |
| `REC_REPO` / `REC_MODEL_FILENAME` / `REC_CATALOG_FILENAME` | backend | Recommender files on the Hub |
| `VITE_API_URL` | frontend | Backend base URL |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/predict` | Body-type classification from an image |
| `GET` | `/recommend/popular` | First-screen items; `garment=upper\|lower`, `n`, optional `ectomorph` / `mesomorph` / `endomorph` |
| `POST` | `/recommend` | Personalised picks: `{ "liked": [asin...], "k": 6, "garment": "upper", "body_probs": {...} }` |
| `POST` | `/try-on` | Upper-body virtual try-on (IDM-VTON) |

Example:

```bash
curl -F "file=@temp/full-shot-fit-man-posing.jpg" http://127.0.0.1:8000/predict

curl "http://127.0.0.1:8000/recommend/popular?garment=upper&n=6&ectomorph=0.1&endomorph=0.2&mesomorph=0.7"
```

## Reproducing the results

```bash
# Classifier (run from dl/; paths are relative to that folder)
cd dl
python3 evaluate.py --model saved_model/head_holdout.keras --split test --loader app
python3 cross_validate.py
cd ..

# Recommender (run from the project root)
python3 recommender/rec_eval.py
python3 recommender/rec_eval.py --ablation
python3 recommender/rec_eval.py --seed 1
```

## Layout and limitations

The results page is a single full-width column: body-type reading → recommendations → fitting room
→ shop by occasion. It is verified in light and dark at 1440, 1024, 768 and 390 px wide with no
horizontal overflow.

- Try-on is **upper-body only**. IDM-VTON has no garment-type control, so lower-body items appear in
  the catalogue without a fitting-room button.
- Try-on calls a Hugging Face Space and shares its quota; without `HF_TOKEN`, requests can be
  rate-limited.
- Product photos come from Amazon's image CDN. A few older listings fail to load and fall back to the
  garment placeholder.
- Body-fit rules are styling guidance, not medical advice.

## Generated files

Datasets, trained models and uploads are not committed: `data/`, `temp/`, `*.npz`, `*.keras`,
`*.pkl`, `docs/`, `tools/` and demo screenshots are ignored. `.env` is ignored too; only
`.env.example` is tracked. Regenerate the recommender bundle with
`python3 recommender/export_recommender.py`; classifier training lives in `dl/`.

## License

MIT — see [LICENSE](LICENSE).
