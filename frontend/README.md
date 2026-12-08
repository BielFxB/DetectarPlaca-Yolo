# Frontend — Site Detector de Placas IA

Interface web em **React + Vite**, separada do backend, consumindo a API REST de detecção de placas.

## Rodar localmente

```powershell
cd frontend
npm install
npm run dev
```

Acesse `http://127.0.0.1:5173`.

## Deploy na Vercel (Grátis)

1. Suba o projeto para um repositório no **GitHub** (ou importe a pasta `frontend/`).
2. Acesse [vercel.com](https://vercel.com) → **Add New → Project** e selecione o repositório.
3. Em **Root Directory**, clique em *Edit* e escolha **`frontend`**.
4. Em **Environment Variables**, adicione:
   - **Name:** `VITE_API_URL`
   - **Value:** `https://SEU-USUARIO-SEU-SPACE.hf.space` *(URL da sua API no Hugging Face Spaces, sem barra no final)*
5. Clique em **Deploy**.

O arquivo `vercel.json` já está configurado para Vite + SPA.
