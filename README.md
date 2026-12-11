# WearWisely

Body-type-aware fashion recommendations for men. Upload one full-body photo; a fine-tuned
MobileNetV2 classifier reads your build (ectomorph, mesomorph or endomorph), and the app pulls
garments from a real 5,534-item catalogue, with an upper-body virtual fitting room.

## What it does

- **Body-type classifier** — frozen MobileNetV2 backbone + trained head, served by FastAPI.
- **Catalogue recommendations** — item-kNN fused with a visual model trained on 32,753 real
  interactions, then adjusted by explicit body-fit styling rules.
- **Virtual fitting room** — upper-body try-on with `yisol/IDM-VTON` on Hugging Face.
- **Shop by occasion** — eight occasions, each with pre-filled searches for Amazon, Flipkart,
  H&M, Myntra and AJIO.
- **Editorial UI** — React + Vite, light/dark themes, body-type reading, catalogue cards.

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
    styling.py            curated body-type descriptions (legacy content)

recommender/              recommender package and offline pipeline
  serve.py                numpy-only recommender used by the API
  body_fit.py             transparent body-fit styling rules
  rec_models.py           item-kNN + visual model
  export_recommender.py   freezes rec_data.npz -> recommender.npz + catalog
  ...                     dataset building, evaluation and exploration scripts

dl/                       classifier training and evaluation pipeline
  train.py                training entry point
  cross_validate.py       CV and held-out evaluation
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

## Architecture

```
photo ──> /predict ──> classifier ──> body type + probabilities
                              │
                              └──> /recommend/popular ──> catalog (recommender/serve.py)
                                                                  │
recommended card "Try It On" ──> /try-on ──> IDM-VTON (Hugging Face) ──> preview
```

`/predict` still returns the curated `description` / `recommendations` fields, but the current UI
uses the recommender endpoints and the body-type probabilities.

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
   Set `MODEL_REPO` / `MODEL_FILENAME` (or `LOCAL_MODEL_PATH`) for the classifier and, optionally,
   `HF_TOKEN` to raise the try-on quota. The recommender files default to
   `data/recommender.npz` and `data/rec_catalog.jsonl`; if they are absent, set `REC_REPO` to a
   Hugging Face repo that holds them.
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

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/predict` | Body-type classification from an image |
| `GET` | `/recommend/popular?garment=upper&n=6` | Body-aware first-screen items |
| `POST` | `/recommend` | Personalised picks from liked item ids |
| `POST` | `/try-on` | Upper-body virtual try-on (IDM-VTON) |

## Generated files

Datasets, trained models and uploads are not committed: `data/`, `temp/`, `*.npz`, `*.keras`,
`*.pkl`, `docs/`, `tools/` and demo screenshots are ignored. Regenerate the recommender bundle with
`python3 recommender/export_recommender.py`; the classifier training lives in `dl/`.
