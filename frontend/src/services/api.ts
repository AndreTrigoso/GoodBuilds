import type {
  ChampionSummary,
  ClashAnalyzeRequest,
  ClashAnalyzeResponse,
  HealthResponse,
  LiveGameResponse,
  PlatformId,
  PresetScenario,
  RecommendationRequest,
  RecommendationResponse,
  Role,
} from "../types/api";

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers || {}),
      },
      ...init,
    });
  } catch {
    throw new ApiError(
      0,
      `No se pudo conectar con el backend en ${API_BASE_URL}. Verifica que FastAPI esté ejecutándose.`,
    );
  }

  if (!response.ok) {
    let detail = `Error HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string | Array<{ msg?: string }> };
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        detail = body.detail[0].msg;
      }
    } catch {
      // Keep default error message
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export const api = {
  getHealth: () => requestJson<HealthResponse>("/api/health"),

  getChampions: (locale: "es_MX" | "en_US" = "es_MX") =>
    requestJson<ChampionSummary[]>(`/api/champions?locale=${locale}`),

  getPresets: () => requestJson<PresetScenario[]>("/api/presets"),

  recommendBuild: (payload: RecommendationRequest) =>
    requestJson<RecommendationResponse>("/api/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getLiveGame: (
    platform: PlatformId,
    gameName: string,
    tagLine: string,
    options?: { demo?: boolean; role?: Role },
  ) => {
    const params = new URLSearchParams();
    if (options?.demo) params.set("demo", "true");
    if (options?.role) params.set("role", options.role);
    const qs = params.toString();
    const encodedName = encodeURIComponent(gameName.trim());
    const encodedTag = encodeURIComponent(tagLine.trim());
    return requestJson<LiveGameResponse>(
      `/api/live/${platform}/${encodedName}/${encodedTag}${qs ? `?${qs}` : ""}`,
    );
  },

  analyzeClash: (
    payload?: ClashAnalyzeRequest,
    options?: { demo?: boolean },
  ) => {
    const qs = options?.demo ? "?demo=true" : "";
    return requestJson<ClashAnalyzeResponse>(`/api/clash/analyze${qs}`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    });
  },
};
