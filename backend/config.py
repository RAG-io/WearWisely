"""Environment settings for the backend.

Copy .env.example to .env and fill it in; never commit real values.
"""
import os
from dotenv import load_dotenv

load_dotenv()  # read .env if present


def _list(value: str):
    return [v.strip() for v in value.split(",") if v.strip()]


# Hugging Face token (optional, raises the try-on quota).
HF_TOKEN = os.getenv("HF_TOKEN") or None

# Where the trained classifier lives on the Hugging Face Hub.
MODEL_REPO = os.getenv("MODEL_REPO", "")                      # e.g. "username/wearwisely-model"
MODEL_FILENAME = os.getenv("MODEL_FILENAME", "final_body_model.keras")

# Optional: use a local file instead of downloading.
LOCAL_MODEL_PATH = os.getenv("LOCAL_MODEL_PATH", "")

# Frontend origins allowed to call this API (comma-separated).
ALLOWED_ORIGINS = _list(os.getenv("ALLOWED_ORIGINS", "http://localhost:5173"))

# Temp folder for uploaded photos.
UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "temp")

# Upload limits shared by /predict and /try-on.
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/jpg"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024   # 15 MB
