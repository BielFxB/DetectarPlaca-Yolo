from __future__ import annotations

import os
import shutil
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config
from .detector import detector_service

MAX_OUTPUT_DIRS = int(os.getenv("MAX_OUTPUT_DIRS", "40"))
MAX_OUTPUT_AGE_SECONDS = int(os.getenv("MAX_OUTPUT_AGE_SECONDS", "7200"))

_jobs_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}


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

    with _jobs_lock:
        if len(_jobs) > 100:
            ordenados = sorted(
                _jobs.items(), key=lambda kv: kv[1].get("created_at", 0)
            )
            for old_id, _ in ordenados[:-60]:
                _jobs.pop(old_id, None)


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
    version="1.2.0",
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


def _update_job(job_id: str, **fields):
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(fields)


def _run_job_worker(job_id: str, temp_path: Path, media_kind: str, original_filename: str):
    def progress_cb(pct: int, stage: str, frames_done: int | None = None, frames_total: int | None = None):
        payload: dict[str, Any] = {
            "status": "processing",
            "progress": max(0, min(100, int(pct))),
            "stage": stage,
        }
        if frames_done is not None:
            payload["frames_processed"] = frames_done
        if frames_total is not None:
            payload["total_frames"] = frames_total
        _update_job(job_id, **payload)

    try:
        _update_job(job_id, status="processing", progress=2, stage="Iniciando processamento...")
        if media_kind == "video":
            result = detector_service.process_video(temp_path, job_id, progress_cb=progress_cb)
        else:
            result = detector_service.process_image(temp_path, job_id, progress_cb=progress_cb)
        result["original_filename"] = original_filename
        _update_job(
            job_id,
            status="done",
            progress=100,
            stage="Análise concluída!",
            result=result,
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="error",
            stage="Erro durante o processamento.",
            error=str(exc),
        )
    finally:
        temp_path.unlink(missing_ok=True)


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


@app.post("/api/jobs")
def create_detection_job(file: UploadFile = File(...)):
    """Cria uma tarefa assíncrona com acompanhamento de progresso em tempo real."""
    _cleanup_old_outputs()
    filename = file.filename or "arquivo"
    ext = Path(filename).suffix.lower()
    if ext in config.ALLOWED_IMAGE_EXTENSIONS:
        media_kind = "image"
        allowed = config.ALLOWED_IMAGE_EXTENSIONS
    elif ext in config.ALLOWED_VIDEO_EXTENSIONS:
        media_kind = "video"
        allowed = config.ALLOWED_VIDEO_EXTENSIONS
    else:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Formato não suportado ({ext or 'sem extensão'}). "
                f"Envie uma imagem ({', '.join(sorted(config.ALLOWED_IMAGE_EXTENSIONS))}) "
                f"ou vídeo ({', '.join(sorted(config.ALLOWED_VIDEO_EXTENSIONS))})."
            ),
        )

    temp_path, job_id = _save_upload(file, allowed)

    with _jobs_lock:
        _jobs[job_id] = {
            "job_id": job_id,
            "media_type": media_kind,
            "status": "queued",
            "progress": 0,
            "stage": "Na fila para análise...",
            "frames_processed": 0,
            "total_frames": None,
            "result": None,
            "error": None,
            "created_at": time.time(),
        }

    worker = threading.Thread(
        target=_run_job_worker,
        args=(job_id, temp_path, media_kind, filename),
        daemon=True,
    )
    worker.start()

    return {
        "job_id": job_id,
        "media_type": media_kind,
        "status": "queued",
    }


@app.get("/api/jobs/{job_id}")
def get_detection_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
        return {k: v for k, v in job.items() if k != "created_at"}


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
