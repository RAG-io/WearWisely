"""POST /predict — classify the body type of an uploaded photo."""
import os
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile

from .. import config
from ..services.classifier import predict_body_type
from ..services.styling import get_recommendations

router = APIRouter(tags=["predict"])


@router.post("/predict")
async def predict(file: UploadFile = File(...)):
    # Step 1: check the file type
    if file.content_type not in config.ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type '{file.content_type}'. Please upload a JPEG, PNG, or WEBP image."
        )

    # Step 2: check the file size
    file_bytes = await file.read()
    if len(file_bytes) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="File too large. Please upload an image smaller than 15 MB."
        )

    # Step 3: save to a unique temp file
    ext       = os.path.splitext(file.filename)[-1] or ".jpg"
    safe_name = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(config.UPLOAD_FOLDER, safe_name)

    try:
        with open(file_path, "wb") as f:
            f.write(file_bytes)

        # Step 4: classify the photo and load the styling content
        body_type, confidence, all_probs = predict_body_type(file_path)
        recommendation_data = get_recommendations(body_type)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(e)}")

    finally:
        # Step 5: always delete the temp file
        if os.path.exists(file_path):
            os.remove(file_path)

    # Step 6: send the result
    return {
        "body_type":       body_type,
        "confidence":      confidence,
        "all_probabilities": all_probs,
        "description":     recommendation_data.get("description", []),
        "recommendations": recommendation_data.get("recommendations", {}),
    }
