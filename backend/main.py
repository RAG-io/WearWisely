"""WearWisely API — app setup and router wiring.

Run locally from the project root:
    uvicorn backend.main:app --reload --port 8001
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .api import predict as predict_api
from .api import recommend as recommend_api
from .api import try_on as try_on_api

app = FastAPI(title="WearWisely API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(predict_api.router)
app.include_router(recommend_api.router)
app.include_router(try_on_api.router)

os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)
