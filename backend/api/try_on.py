"""POST /try-on — upper-body virtual try-on through IDM-VTON on Hugging Face.

Tops only: the Space has no garment-type option, and lower-body results were not good enough yet.
"""
import asyncio
import base64
import mimetypes
import os
import uuid

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from gradio_client import Client, handle_file

from .. import config

router = APIRouter(tags=["try-on"])

IDM_VTON_SPACE = "yisol/IDM-VTON"


def _predict_idm_vton(user_path: str, garm_path: str, token):
    client = Client(IDM_VTON_SPACE, token=token) if token else Client(IDM_VTON_SPACE)
    result_tuple = client.predict(
        dict(background=handle_file(user_path), layers=[], composite=None),
        handle_file(garm_path),
        "Garment on upper body",
        True,   # is_checked (use auto mask)
        False,  # is_checked_crop (False preserves full body/head)
        30,     # denoise_steps
        42,     # seed
        api_name="/tryon"
    )
    # Result tuple is (output_filepath, masked_image_output_filepath)
    return result_tuple[0]


async def _predict_with_retry(fn, *args):
    """Run a blocking Gradio call off the event loop, retrying transient GPU errors."""
    for attempt in range(3):
        try:
            return await asyncio.to_thread(fn, *args)
        except Exception as e:
            message = str(e)
            transient = "No GPU was available" in message or "GPU task aborted" in message
            if transient and attempt < 2:
                print(f"ZeroGPU busy. Retrying {attempt + 1}/3 in 5s...")
                await asyncio.sleep(5)
                continue
            raise


@router.post("/try-on")
async def try_on(user_image: UploadFile = File(...), garm_url: str = Form(...), category: str = Form("upper_body")):
    # Step 1: only tops are supported
    if category != "upper_body":
        raise HTTPException(
            status_code=422,
            detail="Only upper-body try-on is supported at the moment."
        )

    # Step 2: check the uploaded photo
    if user_image.content_type not in config.ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported user image type.")

    user_bytes = await user_image.read()
    if len(user_bytes) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large.")

    # Step 3: save both files in the temp folder
    ext = os.path.splitext(user_image.filename)[-1] or ".jpg"
    user_path = os.path.join(config.UPLOAD_FOLDER, f"vton_user_{uuid.uuid4().hex}{ext}")
    garm_path = os.path.join(config.UPLOAD_FOLDER, f"vton_garm_{uuid.uuid4().hex}.jpg")

    with open(user_path, "wb") as f:
        f.write(user_bytes)

    try:
        # Step 4: download the garment image
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True) as http_client:
            resp = await http_client.get(garm_url)
            resp.raise_for_status()
            with open(garm_path, "wb") as f:
                f.write(resp.content)

        # Step 5: run the try-on
        hf_token = config.HF_TOKEN
        output_filepath = await _predict_with_retry(_predict_idm_vton, user_path, garm_path, hf_token)

        # Step 6: return the image to the browser
        mime = mimetypes.guess_type(output_filepath)[0] or "image/webp"
        with open(output_filepath, "rb") as final_img:
            encoded_str = base64.b64encode(final_img.read()).decode("utf-8")

        return {"image_base64": f"data:{mime};base64,{encoded_str}"}

    except HTTPException:
        raise
    except httpx.HTTPError as he:
        raise HTTPException(status_code=400, detail=f"Failed to fetch garment image from Amazon: {str(he)}")
    except Exception as e:
        error_msg = str(e)
        lower_msg = error_msg.lower()
        if "quota" in lower_msg or "zerogpu runs limit" in lower_msg or "exceeded your zerogpu" in lower_msg:
            raise HTTPException(
                status_code=429,
                detail="Hugging Face GPU quota is used up for now. Please try again later, or use a PRO account token.",
            )
        if "No GPU was available" in error_msg or "GPU task aborted" in error_msg:
            raise HTTPException(status_code=503, detail="The try-on service is busy right now. Please try again in a moment.")
        if "invalid user token" in lower_msg or "invalid username or password" in lower_msg:
            raise HTTPException(status_code=503, detail="The Hugging Face token is invalid. Update HF_TOKEN and restart the backend.")
        raise HTTPException(status_code=500, detail=f"Virtual Try-On processing failed: {error_msg}")
    finally:
        if os.path.exists(user_path): os.remove(user_path)
        if os.path.exists(garm_path): os.remove(garm_path)
