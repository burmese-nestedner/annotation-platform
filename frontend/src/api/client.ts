import axios from "axios";

const TOKEN_KEY = "nestedner.token";

// localStorage can throw (private mode, blocked storage); treat that as "no token"
export const tokenStore = {
  get(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(token: string | null) {
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore */
    }
  },
};

export const api = axios.create({ baseURL: "/api" });

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/** Message from a FastAPI error ({detail: "..."} or {detail: {message}}), else a fallback. */
export function errorMessage(err: unknown, fallback = "Something went wrong. Please try again."): string {
  if (axios.isAxiosError(err)) {
    if (!err.response) return "Can't reach the server. Is the backend running?";
    const detail = (err.response.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object" && "message" in detail) return String(detail.message);
    // the Vite dev proxy answers 5xx with an empty body when the backend is down
    if (err.response.status >= 500) return "The server isn't responding. Is the backend running?";
  }
  return fallback;
}

export async function getHealth(): Promise<{ status: string; database?: string }> {
  const res = await api.get("/health/db");
  return res.data;
}
