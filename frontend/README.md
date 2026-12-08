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
4. *(Opcional)* O frontend já aponta por padrão para `https://apidpy.gamycoins.com.br`. Se quiser sobrescrever em **Environment Variables**, adicione:
   - **Name:** `VITE_API_URL`
   - **Value:** `https://apidpy.gamycoins.com.br`
5. Clique em **Deploy**.

O arquivo `vercel.json` já está configurado para Vite + SPA.
