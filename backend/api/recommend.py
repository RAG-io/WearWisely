"""Recommendation endpoints: popular items and personalised picks.

Loads recommender.npz + rec_catalog.jsonl, made by recommender/export_recommender.py.
"""
import logging
import os
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, Body, HTTPException, Query

from .. import config  # noqa: F401  (importing it loads the .env file)
from ..services.recommend_logic import BadRequest, parse_request, popular_items, probs_from_query, recommend_both

log = logging.getLogger("wearwisely.recommend")
router = APIRouter(prefix="/recommend", tags=["recommend"])


@lru_cache(maxsize=1)
def get_recommender():
    # Step 1: load the recommender once, from local files or the Hugging Face Hub
    from recommender.serve import Recommender

    model = os.getenv("REC_MODEL_PATH", "data/recommender.npz")
    catalog = os.getenv("REC_CATALOG_PATH", "data/rec_catalog.jsonl")
    if not (os.path.exists(model) and os.path.exists(catalog)):
        repo = os.getenv("REC_REPO", "")
        if not repo:
            raise RuntimeError("recommender files not found: set REC_MODEL_PATH / REC_CATALOG_PATH or REC_REPO")
        from huggingface_hub import hf_hub_download
        token = os.getenv("HF_TOKEN") or None
        model = hf_hub_download(repo, os.getenv("REC_MODEL_FILENAME", "recommender.npz"), token=token)
        catalog = hf_hub_download(repo, os.getenv("REC_CATALOG_FILENAME", "rec_catalog.jsonl"), token=token)
    return Recommender.load(model, catalog)


def _recommender_or_503():
    try:
        return get_recommender()
    except Exception:                                      # log the details, answer with a clean 503
        log.exception("could not load the recommender")
        raise HTTPException(status_code=503, detail="Recommendations are not available right now.")


@router.get("/popular")
def popular(garment: str = Query("upper"), n: int = Query(24),
            ectomorph: Optional[float] = Query(None), endomorph: Optional[float] = Query(None),
            mesomorph: Optional[float] = Query(None)):
    """Popular items, tilted towards the body type when its probabilities are given."""
    rec = _recommender_or_503()
    try:
        return {"items": popular_items(rec, garment, n, probs_from_query(ectomorph, endomorph, mesomorph))}
    except BadRequest as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("")
def recommend(payload: dict = Body(...)):
    rec = _recommender_or_503()
    try:
        return recommend_both(rec, parse_request(payload))
    except BadRequest as e:
        raise HTTPException(status_code=400, detail=str(e))
