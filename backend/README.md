---
title: Detector de Placas API
emoji: 🚘
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# Backend — API de Detecção de Placas

API REST construída com **FastAPI** para executar a IA de detecção de placas (YOLO + EasyOCR) em **imagens** e **vídeos**.

Pronta para rodar localmente ou em **Hugging Face Spaces (Docker)**.

## Rodar localmente

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Documentação interativa (Swagger): `http://127.0.0.1:8000/docs`

## Deploy no Hugging Face Spaces (Grátis — 16 GB RAM)

1. Crie uma conta em [huggingface.co](https://huggingface.co) e clique em **New Space**.
2. Preencha o nome (ex.: `detector-placas-api`), escolha **SDK: Docker** (template **Blank**) e hardware **CPU basic (Free - 2 vCPU, 16 GB RAM)**.
3. Envie o conteúdo da pasta `backend/` (arquivos `Dockerfile`, `.dockerignore`, `requirements.txt`, `README.md`, pasta `app/` e pasta `models/`).
   - **Dica:** não precisa enviar `.venv/`, `outputs/`, `uploads/` nem `.cache/`.
4. Aguarde o build finalizar (~3 a 5 minutos na primeira vez).
5. Sua API ficará disponível em `https://SEU-USUARIO-SEU-SPACE.hf.space`.
   - Teste abrindo `https://SEU-USUARIO-SEU-SPACE.hf.space/api/health`.
6. *(Opcional)* Em **Settings → Variables and secrets**, defina `CORS_ORIGINS` com a URL do seu frontend na Vercel (ex.: `https://seu-site.vercel.app`). Por padrão, `CORS_ORIGINS=*` já permite testes imediatos.

## Endpoints

- `GET /` — status básico
- `GET /api/health` — status da API e dos modelos carregados
- `POST /api/detect` — detecta automaticamente imagem ou vídeo (`multipart/form-data`, campo `file`)
- `POST /api/detect/image` — processa imagem
- `POST /api/detect/video` — processa vídeo e gera MP4 H.264 compatível com navegador
- `GET /outputs/{job_id}/...` — arquivos gerados (imagem/vídeo anotado e recortes)
