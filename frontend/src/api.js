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

export async function detectMedia(file, mediaKind) {
  const formData = new FormData();
  formData.append("file", file);

  const endpoint =
    mediaKind === "video"
      ? `${API_BASE_URL}/api/detect/video`
      : mediaKind === "image"
        ? `${API_BASE_URL}/api/detect/image`
        : `${API_BASE_URL}/api/detect`;

  const response = await fetch(endpoint, {
    method: "POST",
    body: formData,
  });

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    throw new Error(
      payload?.detail || `Erro na API (status ${response.status})`
    );
  }

  return payload;
}

export { API_BASE_URL };
