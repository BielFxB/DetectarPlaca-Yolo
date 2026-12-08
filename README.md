# Detector de Placas IA (Frontend + Backend API)

Sistema separado em dois projetos independentes para executar a IA de detecção de placas (YOLO + EasyOCR) em **imagens** e **vídeos**:

- **`backend/`** — API REST em Python (**FastAPI**) com os modelos `.pt` em `backend/models/` e `Dockerfile` pronto para **Hugging Face Spaces**.
- **`frontend/`** — Interface web em **React + Vite** pronta para deploy na **Vercel** (`vercel.json`).
- **`projetofinal/`** — Arquivos originais do treinamento e mídia de teste.

## Rodar localmente

### 1. Backend (porta 8000)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (porta 5173)

Em outro terminal:

```powershell
cd frontend
npm run dev
```

Abra `http://127.0.0.1:5173`.

## Hospedagem

- **API (Backend):** `https://apidpy.gamycoins.com.br`
- **Site (Frontend na Vercel):** importe o repositório na Vercel com **Root Directory = `frontend`** (o frontend já aponta por padrão para `https://apidpy.gamycoins.com.br`, podendo ser sobrescrito via `VITE_API_URL`).
