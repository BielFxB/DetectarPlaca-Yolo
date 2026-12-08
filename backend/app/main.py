from __future__ import annotations

import os
import shutil
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config
from .detector import detector_service

MAX_OUTPUT_DIRS = int(os.getenv("MAX_OUTPUT_DIRS", "40"))
MAX_OUTPUT_AGE_SECONDS = int(os.getenv("MAX_OUTPUT_AGE_SECONDS", "7200"))


def _cleanup_old_outputs():
    """Remove resultados antigos para evitar acúmulo de disco em ambientes em nuvem."""
    try:
        dirs = [p for p in config.OUTPUT_DIR.iterdir() if p.is_dir()]
        now = time.time()
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for idx, d in enumerate(dirs):
            age = now - d.stat().st_mtime
            if idx >= MAX_OUTPUT_DIRS or age > MAX_OUTPUT_AGE_SECONDS:
                shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Pré-carrega os modelos na inicialização se PRELOAD_MODELS != "0"
    if os.getenv("PRELOAD_MODELS", "1") != "0":
        try:
            detector_service.ensure_loaded()
        except Exception as exc:
            print(f"[AVISO] Falha ao pré-carregar modelos no startup: {exc}")
    yield


app = FastAPI(
    title="API de Detecção de Placas",
    description="API REST para detecção de placas e leitura OCR em imagens e vídeos.",
    version="1.1.0",
    lifespan=lifespan,
)

cors_origins_env = os.getenv("CORS_ORIGINS", "*").strip()
if cors_origins_env == "*":
    allowed_origins = ["*"]
    allow_credentials = False
else:
    allowed_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
    allow_credentials = True

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/outputs", StaticFiles(directory=str(config.OUTPUT_DIR)), name="outputs")


def _save_upload(upload: UploadFile, allowed_exts: set[str]) -> tuple[Path, str]:
    filename = upload.filename or "arquivo"
    ext = Path(filename).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Formato não suportado ({ext or 'sem extensão'}). Permitidos: {', '.join(sorted(allowed_exts))}",
        )

    job_id = uuid.uuid4().hex[:12]
    temp_path = config.UPLOAD_DIR / f"{job_id}{ext}"
    with temp_path.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)
    return temp_path, job_id


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "API de Detecção de Placas",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ai": detector_service.status(),
    }


@app.post("/api/detect/image")
def detect_image(file: UploadFile = File(...)):
    _cleanup_old_outputs()
    temp_path, job_id = _save_upload(file, config.ALLOWED_IMAGE_EXTENSIONS)
    try:
        result = detector_service.process_image(temp_path, job_id)
        result["original_filename"] = file.filename
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Erro ao processar imagem: {exc}"
        ) from exc
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/api/detect/video")
def detect_video(file: UploadFile = File(...)):
    _cleanup_old_outputs()
    temp_path, job_id = _save_upload(file, config.ALLOWED_VIDEO_EXTENSIONS)
    try:
        result = detector_service.process_video(temp_path, job_id)
        result["original_filename"] = file.filename
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Erro ao processar vídeo: {exc}"
        ) from exc
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/api/detect")
def detect_auto(file: UploadFile = File(...)):
    filename = file.filename or ""
    ext = Path(filename).suffix.lower()
    if ext in config.ALLOWED_IMAGE_EXTENSIONS:
        return detect_image(file)
    if ext in config.ALLOWED_VIDEO_EXTENSIONS:
        return detect_video(file)
    raise HTTPException(
        status_code=400,
        detail=(
            f"Formato não suportado ({ext or 'sem extensão'}). "
            f"Envie uma imagem ({', '.join(sorted(config.ALLOWED_IMAGE_EXTENSIONS))}) "
            f"ou vídeo ({', '.join(sorted(config.ALLOWED_VIDEO_EXTENSIONS))})."
        ),
    )
