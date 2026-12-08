FROM python:3.11-slim

# Dependências de sistema para OpenCV e codificação de vídeo H.264
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Usuário não-root exigido pelo Hugging Face Spaces
RUN useradd -m -u 1000 user

WORKDIR /app

# Instala PyTorch versão CPU primeiro (reduz muito o tamanho da imagem)
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir \
    torch torchvision \
    --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia código e modelos treinados (~25 MB)
COPY --chown=user:user app ./app
COPY --chown=user:user models ./models

# Cria diretórios de trabalho com permissão para o usuário 1000
RUN mkdir -p /app/outputs /app/uploads /app/.cache/ultralytics /app/.cache/easyocr && \
    chown -R user:user /app

USER user

ENV HOME=/home/user \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=2 \
    YOLO_CONFIG_DIR=/app/.cache/ultralytics \
    CORS_ORIGINS="*" \
    PRELOAD_MODELS=1

# Pré-baixa os pesos do EasyOCR durante o build para startup rápido no Space
RUN python -c "import easyocr; easyocr.Reader(['pt', 'en'], gpu=False, model_storage_directory='/app/.cache/easyocr')"

EXPOSE 7860

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
