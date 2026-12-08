import React, { useEffect, useRef, useState } from "react";
import { API_BASE_URL, checkApiHealth, detectMedia, resolveMediaUrl } from "./api";

const IMAGE_ACCEPT = ".jpg,.jpeg,.png,.webp,.bmp";
const VIDEO_ACCEPT = ".mp4,.mov,.avi,.mkv,.webm";
const ALL_ACCEPT = `${IMAGE_ACCEPT},${VIDEO_ACCEPT}`;

function getMediaKind(file) {
  if (!file) return null;
  if (file.type?.startsWith("image/")) return "image";
  if (file.type?.startsWith("video/")) return "video";
  const ext = file.name?.split(".").pop()?.toLowerCase() || "";
  if (["jpg", "jpeg", "png", "webp", "bmp"].includes(ext)) return "image";
  if (["mp4", "mov", "avi", "mkv", "webm"].includes(ext)) return "video";
  return null;
}

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatSeconds(sec) {
  if (sec === undefined || sec === null) return "";
  const m = Math.floor(sec / 60);
  const s = (sec % 60).toFixed(1).padStart(4, "0");
  return `${String(m).padStart(2, "0")}:${s}`;
}

function PlateBadge({ text, pattern, plateType, rawOcr }) {
  const isMercosul =
    pattern === "mercosul" ||
    (plateType || "").toLowerCase().includes("mercosul");

  const display = text || rawOcr || "SEM LEITURA";
  const formatted =
    text && !isMercosul && text.length === 7
      ? `${text.slice(0, 3)}-${text.slice(3)}`
      : display;

  return (
    <div className={`plate-visual ${isMercosul ? "plate-mercosul" : "plate-antiga"}`}>
      <div className="plate-header">
        <span>{isMercosul ? "BRASIL" : "BR"}</span>
      </div>
      <div className="plate-code">{formatted}</div>
    </div>
  );
}

export default function App() {
  const inputRef = useRef(null);

  const [apiStatus, setApiStatus] = useState("checking"); // checking | online | offline
  const [selectedFile, setSelectedFile] = useState(null);
  const [mediaKind, setMediaKind] = useState(null); // image | video
  const [previewUrl, setPreviewUrl] = useState(null);
  const [isDragging, setIsDragging] = useState(false);

  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState({
    percent: 0,
    stage: "",
    phase: "upload",
  });
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [viewMode, setViewMode] = useState("annotated"); // annotated | original

  useEffect(() => {
    if (!loading) return;
    setElapsedSec(0);
    const start = Date.now();
    const interval = setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - start) / 1000));
    }, 500);
    return () => clearInterval(interval);
  }, [loading]);

  useEffect(() => {
    let active = true;
    async function ping() {
      try {
        await checkApiHealth();
        if (active) setApiStatus("online");
      } catch {
        if (active) setApiStatus("offline");
      }
    }
    ping();
    const timer = setInterval(ping, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  function handleSelectFile(file) {
    if (!file) return;
    const kind = getMediaKind(file);
    if (!kind) {
      setError("Formato inválido. Selecione uma imagem (JPG, PNG, WEBP) ou vídeo (MP4, MOV, AVI, MKV, WEBM).");
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setMediaKind(kind);
    setPreviewUrl(URL.createObjectURL(file));
    setResult(null);
    setError("");
    setViewMode("annotated");
  }

  function handleClear() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setMediaKind(null);
    setPreviewUrl(null);
    setResult(null);
    setError("");
    if (inputRef.current) inputRef.current.value = "";
  }

  function handleDrop(event) {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer?.files?.[0];
    if (file) handleSelectFile(file);
  }

  async function handleAnalyze() {
    if (!selectedFile || loading) return;
    setLoading(true);
    setProgress({
      percent: 2,
      stage: "Preparando envio do arquivo...",
      phase: "upload",
    });
    setError("");
    try {
      const data = await detectMedia(selectedFile, mediaKind, (info) => {
        setProgress(info);
      });
      setResult(data);
      setViewMode("annotated");
      setApiStatus("online");
    } catch (err) {
      setError(
        err.message ||
          "Não foi possível conectar à API. Verifique se o backend está em execução."
      );
    } finally {
      setLoading(false);
    }
  }

  const annotatedUrl = resolveMediaUrl(result?.annotated_url);

  return (
    <div className="page">
      <header className="topbar">
        <div className="container topbar-inner">
          <div className="brand">
            <div className="brand-icon" aria-hidden="true">
              IA
            </div>
            <div>
              <h1>Detector de Placas</h1>
              <p>Reconhecimento de placas em imagens e vídeos</p>
            </div>
          </div>

          <div className={`api-pill api-${apiStatus}`} title={`API: ${API_BASE_URL}`}>
            <span className="api-dot" />
            {apiStatus === "online" && "API Online"}
            {apiStatus === "offline" && "API Offline"}
            {apiStatus === "checking" && "Verificando API..."}
          </div>
        </div>
      </header>

      <main className="container main-content">
        <section className="card upload-card">
          <div className="section-head">
            <h2>Enviar Imagem ou Vídeo</h2>
          </div>

          <div
            className={`dropzone ${isDragging ? "dragging" : ""} ${selectedFile ? "has-file" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") inputRef.current?.click();
            }}
          >
            <input
              ref={inputRef}
              type="file"
              accept={ALL_ACCEPT}
              hidden
              onChange={(e) => handleSelectFile(e.target.files?.[0])}
            />

            {!selectedFile ? (
              <div className="dropzone-empty">
                <div className="upload-glyph" aria-hidden="true">
                  +
                </div>
                <p className="dropzone-title">
                  Arraste uma foto ou vídeo aqui, ou clique para escolher
                </p>
                <p className="dropzone-sub">
                  Imagens: JPG, PNG, WEBP, BMP &bull; Vídeos: MP4, MOV, AVI, MKV, WEBM
                </p>
              </div>
            ) : (
              <div className="selected-file-bar">
                <div className="file-meta">
                  <span className={`kind-badge kind-${mediaKind}`}>
                    {mediaKind === "video" ? "Vídeo" : "Imagem"}
                  </span>
                  <strong>{selectedFile.name}</strong>
                  <span className="file-size">{formatBytes(selectedFile.size)}</span>
                </div>
                <span className="change-link">Clique para trocar</span>
              </div>
            )}
          </div>

          {selectedFile && !result && (
            <div className="local-preview">
              {mediaKind === "image" ? (
                <img src={previewUrl} alt="Prévia selecionada" />
              ) : (
                <video src={previewUrl} controls playsInline />
              )}
            </div>
          )}

          {error && <div className="alert-error">{error}</div>}

          <div className="actions-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleAnalyze}
              disabled={!selectedFile || loading}
            >
              {loading
                ? mediaKind === "video"
                  ? "Processando vídeo com IA..."
                  : "Analisando imagem com IA..."
                : "Detectar Placas"}
            </button>

            {selectedFile && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleClear}
                disabled={loading}
              >
                Limpar
              </button>
            )}
          </div>

          {loading && (
            <div className="progress-panel" role="status" aria-live="polite">
              <div className="progress-top">
                <div className="progress-stage">
                  <span className="spinner" />
                  <span>{progress.stage || "Processando com IA..."}</span>
                </div>
                <div className="progress-meta">
                  <strong>{progress.percent}%</strong>
                  <span className="progress-time">{elapsedSec}s</span>
                </div>
              </div>

              <div
                className="progress-track"
                role="progressbar"
                aria-valuenow={progress.percent}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="progress-fill"
                  style={{ width: `${Math.max(4, progress.percent)}%` }}
                />
              </div>

              <div className="progress-steps">
                <span
                  className={`p-step ${
                    progress.phase === "upload" ? "active" : "done"
                  }`}
                >
                  1. Envio
                </span>
                <span
                  className={`p-step ${
                    progress.phase === "detect"
                      ? "active"
                      : progress.phase === "ocr" || progress.phase === "done"
                        ? "done"
                        : ""
                  }`}
                >
                  2. Detecção IA
                </span>
                <span
                  className={`p-step ${
                    progress.phase === "ocr"
                      ? "active"
                      : progress.phase === "done"
                        ? "done"
                        : ""
                  }`}
                >
                  3. Leitura OCR
                </span>
              </div>
            </div>
          )}
        </section>

        {result && (
          <section className="results-stack">
            <div className="summary-grid">
              <div className="card stat-card">
                <span className="stat-label">Placas Detectadas</span>
                <strong className="stat-value stat-green">
                  {result.plates_detected}
                </strong>
              </div>
              <div className="card stat-card">
                <span className="stat-label">Tempo de Análise</span>
                <strong className="stat-value">
                  {result.processing_time_s}s
                </strong>
              </div>
            </div>

            <div className="card media-result-card">
              <div className="section-head">
                <div>
                  <h2>
                    {result.media_type === "video"
                      ? "Vídeo Analisado"
                      : "Imagem Analisada"}
                  </h2>
                  <div className="legend">
                    <span className="legend-item">
                      <i className="swatch swatch-green" /> Placa marcada
                    </span>
                  </div>
                </div>

                <div className="media-controls">
                  {result.media_type === "image" && previewUrl && (
                    <div className="segmented">
                      <button
                        type="button"
                        className={viewMode === "annotated" ? "active" : ""}
                        onClick={() => setViewMode("annotated")}
                      >
                        Com marcação
                      </button>
                      <button
                        type="button"
                        className={viewMode === "original" ? "active" : ""}
                        onClick={() => setViewMode("original")}
                      >
                        Original
                      </button>
                    </div>
                  )}

                  {annotatedUrl && (
                    <a
                      href={annotatedUrl}
                      download
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-outline"
                    >
                      Abrir / Baixar
                    </a>
                  )}
                </div>
              </div>

              <div className="media-stage">
                {result.media_type === "video" ? (
                  <video
                    key={annotatedUrl}
                    src={annotatedUrl}
                    controls
                    playsInline
                  />
                ) : (
                  <img
                    src={viewMode === "original" ? previewUrl : annotatedUrl}
                    alt="Resultado da detecção"
                  />
                )}
              </div>
            </div>

            <div className="card plates-section">
              <div className="section-head">
                <h2>Placas Encontradas ({result.plates.length})</h2>
                {result.media_type === "video" && (
                  <span className="hint">
                    {result.frames_processed} quadros analisados ({result.fps} FPS)
                  </span>
                )}
              </div>

              {result.plates.length === 0 ? (
                <div className="empty-state">
                  Nenhuma placa foi encontrada neste arquivo. Tente uma imagem ou vídeo
                  com a placa mais nítida ou iluminada.
                </div>
              ) : (
                <div className="plates-grid">
                  {result.plates.map((plate) => {
                    const plateCrop = resolveMediaUrl(plate.plate_crop_url);
                    const bestFrame = resolveMediaUrl(plate.best_frame_url);

                    return (
                      <article key={plate.id} className="plate-card">
                        <div className="plate-card-top">
                          <PlateBadge
                            text={plate.plate_text}
                            pattern={plate.pattern}
                            plateType={plate.plate_type}
                            rawOcr={plate.raw_ocr}
                          />

                          <div className="plate-info">
                            <div className="tags-row">
                              <span className="tag tag-green">
                                {plate.plate_type}
                              </span>
                              <span className="tag tag-neutral">
                                Confiança {Math.round(plate.confidence * 100)}%
                              </span>
                            </div>

                            <div className="plate-details-text">
                              {plate.plate_text ? (
                                <span>
                                  Leitura validada:{" "}
                                  <strong>{plate.plate_text}</strong>
                                </span>
                              ) : (
                                <span>
                                  OCR bruto:{" "}
                                  <strong>{plate.raw_ocr || "Não legível"}</strong>
                                </span>
                              )}

                              {result.media_type === "video" && (
                                <span className="timestamp">
                                  Instante {formatSeconds(plate.timestamp_s)} (frame #
                                  {plate.frame})
                                </span>
                              )}
                            </div>
                          </div>
                        </div>

                        <div className="crops-grid">
                          <figure className="crop-box">
                            <figcaption>Placa recortada</figcaption>
                            <div className="crop-img-wrap">
                              <img src={plateCrop} alt={`Recorte placa ${plate.id}`} />
                            </div>
                          </figure>

                          {bestFrame && (
                            <figure className="crop-box">
                              <figcaption>
                                Melhor quadro com a placa marcada
                              </figcaption>
                              <div className="crop-img-wrap">
                                <img
                                  src={bestFrame}
                                  alt={`Quadro da placa ${plate.id}`}
                                />
                              </div>
                            </figure>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
