const API_BASE_URL = (
  import.meta.env.VITE_API_URL || "https://apidpy.gamycoins.com.br"
).replace(/\/+$/, "");

export function resolveMediaUrl(path) {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

export async function checkApiHealth() {
  const response = await fetch(`${API_BASE_URL}/api/health`);
  if (!response.ok) {
    throw new Error("API indisponível");
  }
  return response.json();
}

function uploadFormData(url, file, onUploadProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onUploadProgress) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        onUploadProgress(pct);
      }
    };

    xhr.onload = () => {
      let payload = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        payload = null;
      }
      resolve({ status: xhr.status, payload });
    };

    xhr.onerror = () => {
      reject(
        new Error(
          "Não foi possível conectar à API. Verifique sua conexão ou se o servidor está online."
        )
      );
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function detectMedia(file, mediaKind, onProgress) {
  const report = (percent, stage, phase = "upload") => {
    if (onProgress) {
      onProgress({
        percent: Math.max(0, Math.min(100, Math.round(percent))),
        stage,
        phase,
      });
    }
  };

  report(2, "Preparando envio do arquivo...", "upload");

  // 1. Tenta o endpoint assíncrono com progresso real quadro a quadro (/api/jobs)
  const createRes = await uploadFormData(
    `${API_BASE_URL}/api/jobs`,
    file,
    (uploadPct) => {
      const mapped = Math.max(2, Math.round(uploadPct * 0.15));
      report(mapped, `Enviando arquivo... (${uploadPct}%)`, "upload");
    }
  );

  // Fallback automático se a API remota ainda não tiver /api/jobs
  if (createRes.status === 404) {
    return detectMediaFallback(file, mediaKind, report);
  }

  if (createRes.status < 200 || createRes.status >= 300 || !createRes.payload?.job_id) {
    throw new Error(
      createRes.payload?.detail || `Erro na API (status ${createRes.status})`
    );
  }

  const { job_id: jobId } = createRes.payload;
  report(16, "Arquivo enviado! Iniciando análise com IA...", "detect");

  // 2. Acompanha o progresso real em tempo real via polling
  while (true) {
    await sleep(450);

    const pollRes = await fetch(`${API_BASE_URL}/api/jobs/${jobId}`);
    let job = null;
    try {
      job = await pollRes.json();
    } catch {
      job = null;
    }

    if (!pollRes.ok || !job) {
      throw new Error(
        job?.detail || `Erro ao consultar andamento (status ${pollRes.status})`
      );
    }

    const mappedPct = 15 + Math.round((job.progress || 0) * 0.85);
    const stageLower = (job.stage || "").toLowerCase();
    const phase =
      stageLower.includes("ocr") || stageLower.includes("caracter")
        ? "ocr"
        : job.status === "done"
          ? "done"
          : "detect";

    report(mappedPct, job.stage || "Processando com IA...", phase);

    if (job.status === "done") {
      report(100, "Análise concluída!", "done");
      return job.result;
    }

    if (job.status === "error") {
      throw new Error(job.error || "Erro ao processar arquivo na IA.");
    }
  }
}

async function detectMediaFallback(file, mediaKind, report) {
  const endpoint =
    mediaKind === "video"
      ? `${API_BASE_URL}/api/detect/video`
      : mediaKind === "image"
        ? `${API_BASE_URL}/api/detect/image`
        : `${API_BASE_URL}/api/detect`;

  let fakePct = 20;
  let timer = null;

  try {
    const res = await uploadFormData(endpoint, file, (uploadPct) => {
      if (uploadPct < 100) {
        report(
          Math.max(2, Math.round(uploadPct * 0.2)),
          `Enviando arquivo... (${uploadPct}%)`,
          "upload"
        );
      } else if (!timer) {
        report(
          22,
          mediaKind === "video"
            ? "Analisando quadros do vídeo com IA..."
            : "Detectando placas e lendo caracteres...",
          "detect"
        );
        timer = setInterval(() => {
          fakePct = Math.min(92, fakePct + (mediaKind === "video" ? 3 : 8));
          report(
            fakePct,
            fakePct > 72
              ? "Lendo caracteres das placas (OCR)..."
              : mediaKind === "video"
                ? "Analisando quadros do vídeo com IA..."
                : "Detectando placas na imagem...",
            fakePct > 72 ? "ocr" : "detect"
          );
        }, 700);
      }
    });

    if (res.status < 200 || res.status >= 300) {
      throw new Error(res.payload?.detail || `Erro na API (status ${res.status})`);
    }

    report(100, "Análise concluída!", "done");
    return res.payload;
  } finally {
    if (timer) clearInterval(timer);
  }
}

export { API_BASE_URL };
