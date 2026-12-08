from __future__ import annotations

import math
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "2")


def _cpu_lacks_avx2() -> bool:
    """Detecta em Linux se a CPU não possui AVX2 (ex.: Intel Sandy/Ivy Bridge)."""
    if os.getenv("DISABLE_MKLDNN", "").lower() in ("1", "true", "yes"):
        return True
    try:
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            flags_text = cpuinfo.read_text(encoding="utf-8", errors="ignore").lower()
            if "flags" in flags_text and " avx2" not in flags_text:
                return True
    except Exception:
        pass
    return False


_NO_AVX2 = _cpu_lacks_avx2()
if _NO_AVX2:
    os.environ.setdefault("ATEN_CPU_CAPABILITY", "default")
    os.environ.setdefault("ONEDNN_MAX_CPU_ISA", "AVX")
    os.environ.setdefault("DNNL_MAX_CPU_ISA", "AVX")

from . import config
from .video_utils import BrowserVideoWriter

import cv2
import numpy as np
import torch

if _NO_AVX2:
    torch.backends.mkldnn.enabled = False
    if hasattr(torch.backends, "nnpack") and hasattr(torch.backends.nnpack, "set_flags"):
        torch.backends.nnpack.set_flags(False)

from ultralytics import YOLO

FORMATOS = {
    "mercosul": {
        "tipos": ["L", "L", "L", "N", "L", "N", "N"],
        "regex": re.compile(r"^[A-Z]{3}[0-9][A-Z][0-9]{2}$"),
    },
    "antiga": {
        "tipos": ["L", "L", "L", "N", "N", "N", "N"],
        "regex": re.compile(r"^[A-Z]{3}[0-9]{4}$"),
    },
}

PARA_LETRA = {
    "0": "O",
    "1": "I",
    "2": "Z",
    "4": "A",
    "5": "S",
    "6": "G",
    "8": "B",
}

PARA_NUMERO = {
    "O": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "L": "1",
    "Z": "2",
    "A": "4",
    "S": "5",
    "G": "6",
    "B": "8",
}


def _eh_compativel_sem_troca(ch: str, tipo_esperado: str) -> bool:
    if tipo_esperado == "L":
        return "A" <= ch <= "Z"
    return "0" <= ch <= "9"


def _converter_char(ch: str, tipo_esperado: str) -> str | None:
    if tipo_esperado == "L":
        if "A" <= ch <= "Z":
            return ch
        return PARA_LETRA.get(ch)
    if "0" <= ch <= "9":
        return ch
    return PARA_NUMERO.get(ch)


def avaliar_janela_7(janela: str, formato: str, bonus_formato: int = 0):
    cfg = FORMATOS[formato]
    tipos_esperados = cfg["tipos"]
    regex = cfg["regex"]

    convertidos = []
    score = bonus_formato

    for ch, tipo_esp in zip(janela, tipos_esperados):
        if _eh_compativel_sem_troca(ch, tipo_esp):
            convertidos.append(ch)
            score += 3
        else:
            conv = _converter_char(ch, tipo_esp)
            if conv is None:
                return None
            convertidos.append(conv)
            score += 1

    candidato = "".join(convertidos)
    if not regex.match(candidato):
        return None

    return score, candidato


def extrair_placa_generica(texto_raw: str, tipo_placa: str = ""):
    limpo = re.sub(r"[^A-Z0-9]", "", (texto_raw or "").upper())
    if len(limpo) < 7:
        return None, None, (limpo or None)

    # Remove palavras comuns da faixa superior da placa (ex: BRASIL, MERCOSUL)
    # para evitar que sejam confundidas com os 7 caracteres da placa
    sem_ruido = re.sub(r"(?:MERCOSUL|[BE8]RASIL)", "", limpo)
    texto_busca = sem_ruido if len(sem_ruido) >= 7 else limpo

    tipo_lower = (tipo_placa or "").lower()
    bonus = {
        "mercosul": 2 if "mercosul" in tipo_lower else 0,
        "antiga": 2 if "antiga" in tipo_lower else 0,
    }

    melhor = None
    for start in range(len(texto_busca) - 7 + 1):
        janela = texto_busca[start : start + 7]
        for idx_fmt, fmt in enumerate(["mercosul", "antiga"]):
            avaliacao = avaliar_janela_7(janela, fmt, bonus_formato=bonus[fmt])
            if avaliacao is not None:
                score, placa_cand = avaliacao
                score += start * 0.1
                chave = (score, -idx_fmt)
                if melhor is None or chave > melhor[0]:
                    melhor = (chave, placa_cand, fmt)

    if melhor is not None:
        return melhor[1], melhor[2], limpo

    return None, None, limpo


def normalizar_tipo_placa(nome_classe_yolo: str) -> str:
    nome = (nome_classe_yolo or "").strip()
    low = nome.lower()
    if "mercosul" in low:
        return "Placa Mercosul"
    if "antiga" in low or "old" in low:
        return "Placa Antiga"
    return "Placa"


def calcular_iou(box_a: list[float], box_b: list[float]) -> float:
    x_a = max(box_a[0], box_b[0])
    y_a = max(box_a[1], box_b[1])
    x_b = min(box_a[2], box_b[2])
    y_b = min(box_a[3], box_b[3])

    inter_w = max(0.0, x_b - x_a)
    inter_h = max(0.0, y_b - y_a)
    inter_area = inter_w * inter_h

    area_a = max(0.0, (box_a[2] - box_a[0]) * (box_a[3] - box_a[1]))
    area_b = max(0.0, (box_b[2] - box_b[0]) * (box_b[3] - box_b[1]))
    uniao = area_a + area_b - inter_area

    return inter_area / uniao if uniao > 0 else 0.0


def cobertura_sobre_caixa(inner_box: list[float], outer_box: list[float]) -> float:
    x_a = max(inner_box[0], outer_box[0])
    y_a = max(inner_box[1], outer_box[1])
    x_b = min(inner_box[2], outer_box[2])
    y_b = min(inner_box[3], outer_box[3])
    inter = max(0.0, x_b - x_a) * max(0.0, y_b - y_a)
    area_inner = max(1.0, (inner_box[2] - inner_box[0]) * (inner_box[3] - inner_box[1]))
    return inter / area_inner


def centro_caixa(box: list[float] | tuple[int, int, int, int]) -> tuple[float, float]:
    return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)


def distancia_centros(box_a, box_b) -> float:
    ax, ay = centro_caixa(box_a)
    bx, by = centro_caixa(box_b)
    return math.hypot(ax - bx, ay - by)


def desenhar_caixa_com_rotulo(
    img: np.ndarray,
    bbox: list[int] | tuple[int, int, int, int],
    rotulo: str,
    cor_bgr: tuple[int, int, int],
    espessura: int = 2,
):
    x1, y1, x2, y2 = map(int, bbox)
    h, w = img.shape[:2]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w - 1, x2), min(h - 1, y2)

    cv2.rectangle(img, (x1, y1), (x2, y2), cor_bgr, espessura)

    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = max(0.48, min(0.7, w / 1600.0))
    text_thickness = 2
    (tw, th), baseline = cv2.getTextSize(rotulo, font, scale, text_thickness)

    pad_x, pad_y = 6, 4
    bg_y2 = y1 if y1 - th - pad_y * 2 >= 0 else min(h - 1, y1 + th + pad_y * 2)
    bg_y1 = max(0, bg_y2 - th - pad_y * 2)
    bg_x1 = x1
    bg_x2 = min(w - 1, x1 + tw + pad_x * 2)

    cv2.rectangle(img, (bg_x1, bg_y1), (bg_x2, bg_y2), cor_bgr, -1)
    cv2.putText(
        img,
        rotulo,
        (bg_x1 + pad_x, bg_y2 - pad_y - baseline // 2),
        font,
        scale,
        (255, 255, 255),
        text_thickness,
        cv2.LINE_AA,
    )


def recortar_com_margem(img: np.ndarray, bbox: list[int] | tuple[int, int, int, int], margem: int) -> np.ndarray:
    h, w = img.shape[:2]
    x1, y1, x2, y2 = map(int, bbox)
    cx1 = max(0, x1 - margem)
    cy1 = max(0, y1 - margem)
    cx2 = min(w, x2 + margem)
    cy2 = min(h, y2 + margem)
    return img[cy1:cy2, cx1:cx2]


class PlateDetectorService:
    """
    Serviço de detecção de veículos e placas.

    Correção principal aplicada:
    - Placas são detectadas DIRETAMENTE na imagem/frame completo, de forma independente
      da detecção de veículos.
    - Veículos (carro, moto, ônibus, caminhão) são detectados separadamente e associados
      às placas por posição/sobreposição.
    - Quando veículos são detectados sem placa no frame inteiro, uma passagem complementar
      no recorte do veículo ajuda a detectar placas pequenas/distantes.
    - Se nenhum veículo for reconhecido (close-up, corte parcial, ângulo difícil), a placa
      continua sendo detectada, marcada e lida normalmente.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._ocr_reader = None
        self._vehicle_model = None
        self._plate_models_image: list[tuple[str, YOLO]] = []
        self._plate_model_video: tuple[str, YOLO] | None = None
        self._loaded = False

    def ensure_loaded(self):
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return

            if not config.VEHICLE_MODEL_PATH.exists():
                raise FileNotFoundError(
                    f"Modelo de veículos não encontrado: {config.VEHICLE_MODEL_PATH}"
                )
            self._vehicle_model = YOLO(str(config.VEHICLE_MODEL_PATH))

            for nome_db, peso_path in config.PLATE_MODELS_IMAGE:
                if peso_path.exists():
                    self._plate_models_image.append((nome_db, YOLO(str(peso_path))))

            if not self._plate_models_image:
                raise FileNotFoundError(
                    "Nenhum modelo treinado de detecção de placas (.pt) foi encontrado."
                )

            nome_vid, path_vid = config.PLATE_MODEL_VIDEO
            for nome_db, modelo in self._plate_models_image:
                if nome_db == nome_vid:
                    self._plate_model_video = (nome_db, modelo)
                    break
            if self._plate_model_video is None:
                if path_vid.exists():
                    self._plate_model_video = (nome_vid, YOLO(str(path_vid)))
                else:
                    self._plate_model_video = self._plate_models_image[0]

            import easyocr

            self._ocr_reader = easyocr.Reader(
                ["pt", "en"],
                gpu=False,
                quantize=not _NO_AVX2,
                model_storage_directory=str(config.EASYOCR_CACHE_DIR),
            )
            self._loaded = True

    def status(self) -> dict[str, Any]:
        return {
            "loaded": self._loaded,
            "vehicle_model": str(config.VEHICLE_MODEL_PATH.name),
            "plate_models_available": [
                nome for nome, p in config.PLATE_MODELS_IMAGE if p.exists()
            ],
            "video_plate_model": config.PLATE_MODEL_VIDEO[0],
        }

    def _ler_ocr(self, crop_bgr: np.ndarray, tipo_placa: str = "") -> tuple[str | None, str | None, str | None]:
        if crop_bgr is None or crop_bgr.size == 0:
            return None, None, None

        gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
        realcado = clahe.apply(gray)
        zoom_clahe = cv2.resize(
            realcado, (0, 0), fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC
        )

        leituras = self._ocr_reader.readtext(
            zoom_clahe,
            detail=0,
            allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
        )
        texto_raw = "".join(leituras)
        placa_ok, padrao, bruto = extrair_placa_generica(texto_raw, tipo_placa)

        # Fallback: tenta sem CLAHE se a primeira leitura não fechou 7 caracteres válidos
        if placa_ok is None:
            zoom_gray = cv2.resize(
                gray, (0, 0), fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC
            )
            leituras_2 = self._ocr_reader.readtext(
                zoom_gray,
                detail=0,
                allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            )
            texto_raw_2 = "".join(leituras_2)
            p2, pad2, b2 = extrair_placa_generica(texto_raw_2, tipo_placa)
            if p2 is not None:
                return p2, pad2, b2
            if not bruto and b2:
                bruto = b2

        return placa_ok, padrao, bruto

    def _detectar_veiculos(
        self, frame: np.ndarray, track: bool = False, conf_min: float = config.CONF_VEHICLE
    ) -> list[dict[str, Any]]:
        if track:
            res = self._vehicle_model.track(
                frame,
                classes=config.VEHICLE_CLASS_IDS,
                conf=conf_min,
                persist=True,
                device="cpu",
                verbose=False,
            )[0]
        else:
            res = self._vehicle_model.predict(
                frame,
                classes=config.VEHICLE_CLASS_IDS,
                conf=conf_min,
                device="cpu",
                verbose=False,
            )[0]

        veiculos: list[dict[str, Any]] = []
        if res.boxes is None:
            return veiculos

        for idx, box in enumerate(res.boxes):
            vx1, vy1, vx2, vy2 = map(int, box.xyxy[0].tolist())
            v_conf = float(box.conf[0].item())
            v_cls_id = int(box.cls[0].item())
            v_nome = config.VEHICLE_CLASS_NAMES.get(v_cls_id, "veículo")
            track_id = (
                int(box.id[0].item())
                if (track and box.id is not None)
                else None
            )
            veiculos.append(
                {
                    "id": idx + 1,
                    "track_id": track_id,
                    "label": v_nome,
                    "conf": v_conf,
                    "bbox": [vx1, vy1, vx2, vy2],
                }
            )
        return veiculos

    def _extrair_caixas_placa(
        self,
        modelo: YOLO,
        nome_db: str,
        img_source: np.ndarray,
        conf_min: float,
        offset_x: int = 0,
        offset_y: int = 0,
    ) -> list[dict[str, Any]]:
        res = modelo.predict(
            source=img_source,
            conf=conf_min,
            imgsz=640,
            device="cpu",
            verbose=False,
        )[0]
        caixas: list[dict[str, Any]] = []
        if res.boxes is None:
            return caixas

        for box in res.boxes:
            x1, y1, x2, y2 = map(float, box.xyxy[0].tolist())
            conf = float(box.conf[0].item())
            cls_id = int(box.cls[0].item())
            nome_cls = (
                modelo.names.get(cls_id, str(cls_id))
                if isinstance(modelo.names, dict)
                else modelo.names[cls_id]
            )
            tipo_placa = normalizar_tipo_placa(nome_cls)
            caixas.append(
                {
                    "bbox": [x1 + offset_x, y1 + offset_y, x2 + offset_x, y2 + offset_y],
                    "conf": conf,
                    "tipo_placa": tipo_placa,
                    "modelo": nome_db,
                    "has_specific_type": tipo_placa in ("Placa Mercosul", "Placa Antiga"),
                }
            )
        return caixas

    def _consolidar_caixas_placa(
        self, caixas: list[dict[str, Any]], iou_thresh: float = config.IOU_DEDUP
    ) -> list[dict[str, Any]]:
        # Ordena por confiança, mas ao fundir duplicatas preserva o tipo específico (Mercosul/Antiga)
        ordenadas = sorted(caixas, key=lambda item: item["conf"], reverse=True)
        finais: list[dict[str, Any]] = []

        for cand in ordenadas:
            duplicada = None
            for mantida in finais:
                if calcular_iou(cand["bbox"], mantida["bbox"]) >= iou_thresh:
                    duplicada = mantida
                    break

            if duplicada is None:
                finais.append(cand)
            else:
                # Se a duplicada tem tipo genérico "Placa" e a candidata tem tipo específico, enriquecemos o tipo
                if not duplicada["has_specific_type"] and cand["has_specific_type"]:
                    duplicada["tipo_placa"] = cand["tipo_placa"]
                    duplicada["has_specific_type"] = True

        return finais

    def _associar_placa_a_veiculo(
        self, plate_bbox: list[float], veiculos: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        if not veiculos:
            return None

        pcx, pcy = centro_caixa(plate_bbox)
        melhor_v = None
        melhor_score = None

        for v in veiculos:
            vx1, vy1, vx2, vy2 = v["bbox"]
            margem = 15
            centro_dentro = (vx1 - margem <= pcx <= vx2 + margem) and (
                vy1 - margem <= pcy <= vy2 + margem
            )
            cobertura = cobertura_sobre_caixa(plate_bbox, v["bbox"])
            if centro_dentro or cobertura >= 0.45:
                area_v = max(1.0, (vx2 - vx1) * (vy2 - vy1))
                # Prefere maior cobertura e, em empate, o veículo mais justo (menor área)
                score = (round(cobertura, 2), -area_v)
                if melhor_score is None or score > melhor_score:
                    melhor_score = score
                    melhor_v = v

        return melhor_v

    def _detectar_placas_independente(
        self,
        frame: np.ndarray,
        veiculos: list[dict[str, Any]],
        modelos_placa: list[tuple[str, YOLO]],
        conf_min: float,
        usar_refinamento_veiculo: bool = True,
    ) -> list[dict[str, Any]]:
        h, w = frame.shape[:2]
        todas_caixas: list[dict[str, Any]] = []

        # 1. SEMPRE detecta placas diretamente na imagem/frame inteiro (não depende de detectar carro!)
        for nome_db, modelo in modelos_placa:
            todas_caixas.extend(
                self._extrair_caixas_placa(modelo, nome_db, frame, conf_min)
            )

        consolidadas = self._consolidar_caixas_placa(todas_caixas)

        # 2. Refinamento complementar: se algum veículo foi detectado mas não recebeu placa
        # no frame inteiro (ex: veículo distante com placa pequena), roda no recorte dele.
        if usar_refinamento_veiculo and veiculos:
            nome_pri, modelo_pri = modelos_placa[0]
            for v in veiculos:
                ja_tem_placa = any(
                    cobertura_sobre_caixa(p["bbox"], v["bbox"]) >= 0.45
                    for p in consolidadas
                )
                if ja_tem_placa:
                    continue

                vx1, vy1, vx2, vy2 = v["bbox"]
                cx1 = max(0, vx1 - config.VEHICLE_CROP_MARGIN)
                cy1 = max(0, vy1 - config.VEHICLE_CROP_MARGIN)
                cx2 = min(w, vx2 + config.VEHICLE_CROP_MARGIN)
                cy2 = min(h, vy2 + config.VEHICLE_CROP_MARGIN)
                crop_v = frame[cy1:cy2, cx1:cx2]
                if crop_v.size == 0:
                    continue

                novas = self._extrair_caixas_placa(
                    modelo_pri, nome_pri, crop_v, conf_min, offset_x=cx1, offset_y=cy1
                )
                if novas:
                    todas_caixas.extend(novas)

            consolidadas = self._consolidar_caixas_placa(todas_caixas)

        return consolidadas

    def process_image(
        self,
        image_path: Path,
        job_id: str,
        progress_cb=None,
    ) -> dict[str, Any]:
        def report(pct: int, stage: str):
            if progress_cb:
                progress_cb(pct, stage)

        report(5, "Carregando modelos de IA...")
        self.ensure_loaded()
        inicio = time.perf_counter()

        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError("Não foi possível ler a imagem enviada.")

        job_dir = config.OUTPUT_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        with self._lock:
            report(20, "Analisando imagem...")
            veiculos = self._detectar_veiculos(img, track=False)
            report(45, "Detectando placas...")
            placas_det = self._detectar_placas_independente(
                img,
                veiculos,
                self._plate_models_image,
                conf_min=config.CONF_PLATE_IMAGE,
                usar_refinamento_veiculo=True,
            )

            img_anotada = img.copy()

            placas_out = []
            total_placas = len(placas_det)
            for idx, det in enumerate(placas_det, start=1):
                pct_ocr = 60 + int((idx / max(1, total_placas)) * 32)
                report(pct_ocr, f"Lendo caracteres da placa ({idx}/{total_placas})...")
                px1, py1, px2, py2 = map(int, det["bbox"])
                bbox_int = [px1, py1, px2, py2]

                crop_placa = recortar_com_margem(img, bbox_int, config.PLATE_CROP_MARGIN)
                placa_texto, padrao, ocr_bruto = self._ler_ocr(
                    crop_placa, det["tipo_placa"]
                )

                tipo_final = det["tipo_placa"]
                if tipo_final == "Placa" and padrao == "mercosul":
                    tipo_final = "Placa Mercosul"
                elif tipo_final == "Placa" and padrao == "antiga":
                    tipo_final = "Placa Antiga"

                crop_filename = f"placa_{idx:02d}.jpg"
                crop_path = job_dir / crop_filename
                if crop_placa.size > 0:
                    cv2.imwrite(str(crop_path), crop_placa)

                rotulo_p = (
                    f"{placa_texto} | {tipo_final}"
                    if placa_texto
                    else f"{tipo_final} {int(round(det['conf'] * 100))}%"
                )

                desenhar_caixa_com_rotulo(
                    img_anotada, bbox_int, rotulo_p, (40, 195, 65), espessura=2
                )

                placas_out.append(
                    {
                        "id": idx,
                        "plate_text": placa_texto,
                        "raw_ocr": ocr_bruto,
                        "pattern": padrao,
                        "plate_type": tipo_final,
                        "confidence": round(det["conf"], 3),
                        "model": det["modelo"],
                        "bbox": bbox_int,
                        "plate_crop_url": f"/outputs/{job_id}/{crop_filename}",
                    }
                )

            annotated_name = "resultado_anotado.jpg"
            cv2.imwrite(str(job_dir / annotated_name), img_anotada)
            report(100, "Análise concluída!")

        elapsed = round(time.perf_counter() - inicio, 2)
        return {
            "job_id": job_id,
            "media_type": "image",
            "processing_time_s": elapsed,
            "annotated_url": f"/outputs/{job_id}/{annotated_name}",
            "plates_detected": len(placas_out),
            "plates": placas_out,
        }

    def process_video(
        self,
        video_path: Path,
        job_id: str,
        progress_cb=None,
    ) -> dict[str, Any]:
        def report(pct: int, stage: str, frames_done: int | None = None, frames_total: int | None = None):
            if progress_cb:
                progress_cb(pct, stage, frames_done=frames_done, frames_total=frames_total)

        report(3, "Carregando modelos de IA...")
        self.ensure_loaded()
        inicio = time.perf_counter()

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError("Não foi possível abrir o vídeo enviado.")

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        largura = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        altura = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        job_dir = config.OUTPUT_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        video_saida_path = job_dir / "resultado_anotado.mp4"

        placas_unicas: list[dict[str, Any]] = []
        frame_idx = 0

        report(6, "Preparando análise do vídeo...", 0, total_frames or None)

        with self._lock:
            # Reinicia o estado do tracker entre vídeos diferentes
            if getattr(self._vehicle_model, "predictor", None) is not None:
                self._vehicle_model.predictor = None

            writer = BrowserVideoWriter(video_saida_path, fps, largura, altura)
            try:
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break

                    if total_frames > 0 and (frame_idx == 0 or frame_idx % 2 == 0 or frame_idx == total_frames - 1):
                        pct = 8 + int(((frame_idx + 1) / total_frames) * 76)
                        report(
                            min(84, pct),
                            f"Analisando quadros do vídeo ({frame_idx + 1}/{total_frames})...",
                            frame_idx + 1,
                            total_frames,
                        )
                    elif total_frames <= 0 and frame_idx % 5 == 0:
                        report(
                            min(80, 10 + frame_idx // 2),
                            f"Analisando quadro {frame_idx + 1}...",
                            frame_idx + 1,
                            None,
                        )

                    frame_limpo = frame.copy()
                    timestamp_seg = frame_idx / fps

                    # 1. Rastreia veículos nos bastidores apenas para auxiliar na deduplicação
                    # e refinamento de placas pequenas/distantes (sem desenhar rótulo de veículo)
                    veiculos = self._detectar_veiculos(frame_limpo, track=True)

                    # 2. Detecta placas no frame completo + refinamento em veículos sem placa
                    placas_frame = self._detectar_placas_independente(
                        frame_limpo,
                        veiculos,
                        [self._plate_model_video],
                        conf_min=config.CONF_PLATE_VIDEO,
                        usar_refinamento_veiculo=True,
                    )

                    for det in placas_frame:
                        px1, py1, px2, py2 = map(int, det["bbox"])
                        bbox_atual = [px1, py1, px2, py2]
                        p_conf = det["conf"]
                        p_nome = det["tipo_placa"]

                        crop_placa = recortar_com_margem(
                            frame_limpo, bbox_atual, config.PLATE_CROP_MARGIN
                        )
                        if crop_placa.size == 0:
                            continue

                        veiculo_assoc = self._associar_placa_a_veiculo(det["bbox"], veiculos)
                        track_id = veiculo_assoc["track_id"] if veiculo_assoc else None

                        desenhar_caixa_com_rotulo(
                            frame,
                            bbox_atual,
                            f"{p_nome} {int(round(p_conf * 100))}%",
                            (40, 195, 65),
                            espessura=2,
                        )

                        # Deduplicação temporal + espacial (funciona com ou sem track_id de veículo)
                        registro_existente = None
                        for reg in placas_unicas:
                            delta_frames = abs(frame_idx - reg["ultimo_frame"])
                            mesmo_track = (
                                track_id is not None
                                and reg["track_id"] == track_id
                                and delta_frames <= int(fps * 2.5)
                            )
                            perto_no_espaco = delta_frames <= int(fps * 1.5) and (
                                distancia_centros(reg["bbox_placa"], bbox_atual)
                                <= config.DIST_MAX_SAME_PLATE_PX
                                or calcular_iou(reg["bbox_placa"], bbox_atual) >= 0.25
                            )
                            if mesmo_track or perto_no_espaco:
                                registro_existente = reg
                                break

                        area_placa = max(1, (px2 - px1) * (py2 - py1))
                        qualidade = p_conf * math.log1p(area_placa)

                        if registro_existente is None:
                            placas_unicas.append(
                                {
                                    "track_id": track_id,
                                    "tipo_placa": p_nome,
                                    "conf_placa": p_conf,
                                    "qualidade": qualidade,
                                    "frame": frame_idx,
                                    "ultimo_frame": frame_idx,
                                    "tempo_s": round(timestamp_seg, 2),
                                    "bbox_placa": bbox_atual,
                                    "crop": crop_placa.copy(),
                                    "frame_melhor": frame_limpo.copy(),
                                }
                            )
                        else:
                            registro_existente["ultimo_frame"] = frame_idx
                            if track_id is not None and registro_existente["track_id"] is None:
                                registro_existente["track_id"] = track_id
                            # Atualiza para o melhor frame (mais nítido/confiável)
                            if qualidade > registro_existente["qualidade"]:
                                registro_existente["qualidade"] = qualidade
                                registro_existente["conf_placa"] = p_conf
                                registro_existente["tipo_placa"] = p_nome
                                registro_existente["frame"] = frame_idx
                                registro_existente["tempo_s"] = round(timestamp_seg, 2)
                                registro_existente["bbox_placa"] = bbox_atual
                                registro_existente["crop"] = crop_placa.copy()
                                registro_existente["frame_melhor"] = frame_limpo.copy()

                    writer.write(frame)
                    frame_idx += 1
            finally:
                cap.release()
                writer.release()

            # Executa OCR apenas 1 vez por placa única (no melhor frame capturado)
            placas_out = []
            total_unicas = len(placas_unicas)
            if total_unicas == 0:
                report(95, "Finalizando vídeo...", frame_idx, total_frames or frame_idx)
            for idx, item in enumerate(placas_unicas, start=1):
                pct_ocr = 86 + int((idx / max(1, total_unicas)) * 12)
                report(
                    min(98, pct_ocr),
                    f"Lendo caracteres da placa ({idx}/{total_unicas})...",
                    frame_idx,
                    total_frames or frame_idx,
                )
                crop_melhor = recortar_com_margem(
                    item["frame_melhor"], item["bbox_placa"], config.PLATE_CROP_MARGIN
                )
                placa_ok, padrao, bruto = self._ler_ocr(crop_melhor, item["tipo_placa"])

                tipo_final = item["tipo_placa"]
                if tipo_final == "Placa" and padrao == "mercosul":
                    tipo_final = "Placa Mercosul"
                elif tipo_final == "Placa" and padrao == "antiga":
                    tipo_final = "Placa Antiga"

                crop_name = f"placa_{idx:03d}.jpg"
                cv2.imwrite(str(job_dir / crop_name), crop_melhor)

                rotulo_p = (
                    f"{placa_ok} | {tipo_final}"
                    if placa_ok
                    else f"{tipo_final} {int(round(item['conf_placa'] * 100))}%"
                )

                # Salva o melhor frame anotado apenas com a placa marcada
                frame_destaque = item["frame_melhor"].copy()
                desenhar_caixa_com_rotulo(
                    frame_destaque,
                    item["bbox_placa"],
                    rotulo_p,
                    (40, 195, 65),
                    espessura=2,
                )
                frame_name = f"frame_{idx:03d}.jpg"
                cv2.imwrite(str(job_dir / frame_name), frame_destaque)

                placas_out.append(
                    {
                        "id": idx,
                        "plate_text": placa_ok,
                        "raw_ocr": bruto,
                        "pattern": padrao,
                        "plate_type": tipo_final,
                        "confidence": round(item["conf_placa"], 3),
                        "frame": item["frame"],
                        "timestamp_s": item["tempo_s"],
                        "bbox": item["bbox_placa"],
                        "plate_crop_url": f"/outputs/{job_id}/{crop_name}",
                        "best_frame_url": f"/outputs/{job_id}/{frame_name}",
                    }
                )

        elapsed = round(time.perf_counter() - inicio, 2)
        report(100, "Análise concluída!", frame_idx, total_frames or frame_idx)

        return {
            "job_id": job_id,
            "media_type": "video",
            "processing_time_s": elapsed,
            "frames_processed": frame_idx,
            "total_frames": total_frames or frame_idx,
            "fps": round(fps, 2),
            "annotated_url": f"/outputs/{job_id}/resultado_anotado.mp4",
            "plates_detected": len(placas_out),
            "plates": placas_out,
        }


detector_service = PlateDetectorService()
