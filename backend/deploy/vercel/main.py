import os

os.environ.setdefault(
    "AGROSCAN_DATA_DIR",
    "/tmp/agroscan"
)

variables = [
    "AGROSCAN_DATABASE_URL",
    "AGROSCAN_JWT_SECRET",
    "AGROSCAN_SUPABASE_URL",
    "AGROSCAN_SUPABASE_SECRET_KEY"
]

for variable in variables:
    if not os.getenv(variable):
        raise RuntimeError(
            f"Variable requerida no configurada: {variable}"
        )

from pathlib import Path

CLOUD_ROOT = Path(__file__).resolve().parent

os.environ.setdefault(
    "AGROSCAN_ONNX_MODEL_PATH",
    str(CLOUD_ROOT / "cloud_models" / "vision" / "yoloe-26n-seg.onnx")
)

os.environ.setdefault(
    "AGROSCAN_V2_MODELS_PATH",
    str(CLOUD_ROOT / "cloud_models" / "ag055_v2" / "models")
)

from app.main import app
from app.database import engine
from sqlalchemy import text
from fastapi import HTTPException


@app.get("/api/cloud-health", include_in_schema=False)
def cloud_health():

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected",
            "environment": "cloud",
            "application": "AgroScan"
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Base de datos no disponible"
        ) from None


@app.get("/api/vision/cloud-health", include_in_schema=False)
def vision_cloud_health():
    import numpy as np
    from app.routers.images import get_vision_model, _VISION_INFERENCE_LOCK

    try:
        model = get_vision_model()

        with _VISION_INFERENCE_LOCK:
            result = model.predict(
                source=np.zeros((512, 512, 3), dtype=np.uint8),
                imgsz=512
            )[0]

        from app.routers.quality_prediction import _v2_models

        quality = {}

        for product in ("mango", "tomate"):
            models = _v2_models(product)

            if not models:
                raise RuntimeError("Modelo de calidad no disponible")

            quality[product] = [
                {
                    "version": model["version"],
                    "labels": model["labels"],
                    "sha256": digest
                }
                for model, digest in models
            ]

        return {
            "status": "ok",
            "quality_validation": quality,
            "runtime": "ONNX Runtime",
            "model": "YOLOE-26n-seg",
            "classes": model.names,
            "inference": "successful",
            "detections": len(result.boxes),
            "quality_models": {
                "mango": (CLOUD_ROOT / "cloud_models/ag055_v2/models/ag055_v2_mango.json").is_file(),
                "tomate": (CLOUD_ROOT / "cloud_models/ag055_v2/models/ag055_v2_tomate.json").is_file()
            }
        }

    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=type(exc).__name__
        ) from None
