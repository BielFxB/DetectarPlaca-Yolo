from pathlib import Path
import os

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
MODELS_DIR = BACKEND_DIR / "models"
AI_ASSETS_DIR = Path(
    os.getenv("AI_ASSETS_DIR", str(PROJECT_ROOT / "projetofinal"))
)


def _resolve_model(local_name: str, fallback_rel_path: Path) -> Path:
    """Usa o peso em backend/models/ (ideal para deploy/Docker) com fallback para projetofinal/."""
    local_candidate = MODELS_DIR / local_name
    if local_candidate.exists():
        return local_candidate
    return AI_ASSETS_DIR / fallback_rel_path


VEHICLE_MODEL_PATH = _resolve_model("yolov8n.pt", Path("yolov8n.pt"))

# Modelos treinados de detecção de placas (em ordem de prioridade)
# dataset2: mAP50=0.976, mAP50-95=0.846 (classifica Placa Antiga vs Placa Mercosul)
# dataset4: mAP50=0.995, mAP50-95=0.794
# dataset1: mAP50=0.995, mAP50-95=0.735
PLATE_MODELS_IMAGE = [
    ("db2", _resolve_model("db2_best.pt", Path("yolo_runs/dataset2/weights/best.pt"))),
    ("db4", _resolve_model("db4_best.pt", Path("yolo_runs/dataset4/weights/best.pt"))),
    ("db1", _resolve_model("db1_best.pt", Path("yolo_runs/dataset1/weights/best.pt"))),
]

# Para vídeos usamos o melhor modelo classificador como principal para manter boa velocidade
PLATE_MODEL_VIDEO = (
    "db2",
    _resolve_model("db2_best.pt", Path("yolo_runs/dataset2/weights/best.pt")),
)

# Classes COCO usadas internamente para refinamento de placas pequenas/distantes
VEHICLE_CLASS_NAMES = {
    2: "carro",
    3: "moto",
    5: "ônibus",
    7: "caminhão",
}
VEHICLE_CLASS_IDS = list(VEHICLE_CLASS_NAMES.keys())

CONF_VEHICLE = 0.35
CONF_PLATE_IMAGE = 0.25
CONF_PLATE_VIDEO = 0.30
IOU_DEDUP = 0.45
VEHICLE_CROP_MARGIN = 15
PLATE_CROP_MARGIN = 10
DIST_MAX_SAME_PLATE_PX = 90.0

OUTPUT_DIR = BACKEND_DIR / "outputs"
UPLOAD_DIR = BACKEND_DIR / "uploads"
CACHE_DIR = BACKEND_DIR / ".cache"
YOLO_CONFIG_DIR = CACHE_DIR / "ultralytics"
EASYOCR_CACHE_DIR = CACHE_DIR / "easyocr"

for _dir in (OUTPUT_DIR, UPLOAD_DIR, YOLO_CONFIG_DIR, EASYOCR_CACHE_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("YOLO_CONFIG_DIR", str(YOLO_CONFIG_DIR))

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
