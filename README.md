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

## Hospedagem Gratuita (Hugging Face Spaces + Vercel)

1. **API no Hugging Face Spaces:**
   - Crie um novo Space com **SDK: Docker** (template Blank) e hardware **CPU basic (Free - 16 GB RAM)**.
   - Envie o conteúdo da pasta `backend/` (`Dockerfile`, `.dockerignore`, `requirements.txt`, `README.md`, `app/`, `models/`).
   - Aguarde o build e copie a URL gerada: `https://SEU-USUARIO-SEU-SPACE.hf.space`.
2. **Site na Vercel:**
   - Importe o repositório na Vercel com **Root Directory = `frontend`**.
   - Adicione a variável de ambiente `VITE_API_URL=https://SEU-USUARIO-SEU-SPACE.hf.space`.
   - Clique em **Deploy**.
3. *(Opcional)* No Hugging Face Space (**Settings → Variables**), defina `CORS_ORIGINS=https://seu-site.vercel.app`.
