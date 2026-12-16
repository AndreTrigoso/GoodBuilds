import type {
  ClashPlayerProfile,
  DraftState,
  LiveState,
  Role,
} from "../types/api";

export const COMPANION_DOWNLOAD_URL =
  import.meta.env.VITE_COMPANION_DOWNLOAD_URL ||
  "https://github.com/AndreTrigoso/GoodBuilds/releases/latest/download/GoodBuilds-Companion.exe";

export const COMPANION_BASE_URL = "http://127.0.0.1:4747";
export const COMPANION_STATUS_URL = `${COMPANION_BASE_URL}/status`;
export const COMPANION_SCOUT_URL = `${COMPANION_BASE_URL}/scout`;

export type CompanionPhase = "None" | "ChampSelect" | "InProgress";

export interface CompanionStatus {
  connected: boolean;
  client_detected?: boolean;
  phase: CompanionPhase;
  my_champion: string | null;
  my_role: Role | null;
  enemies: string[];
  draft_state: DraftState | null;
  live_state: LiveState | null;
  version?: string;
}

export interface CompanionScoutResponse {
  client_detected: boolean;
  players: ClashPlayerProfile[];
}

const VALID_ROLES = new Set<Role>(["TOP", "JUNGLE", "MID", "ADC", "SUPPORT"]);

function normalizeRole(raw: unknown): Role | null {
  if (typeof raw !== "string") return null;
  const upper = raw.trim().toUpperCase() as Role;
  return VALID_ROLES.has(upper) ? upper : null;
}

function normalizePhase(raw: unknown): CompanionPhase {
  if (raw === "ChampSelect" || raw === "InProgress") return raw;
  return "None";
}

/**
 * Silently poll the optional local GoodBuilds Companion bridge at 127.0.0.1:4747.
 * Returns null without throwing or logging when the Companion is not running.
 */
export async function fetchCompanionStatus(
  timeoutMs = 1500,
): Promise<CompanionStatus | null> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(COMPANION_STATUS_URL, {
      method: "GET",
      signal: controller.signal,
      cache: "no-store",
    });
    if (!response.ok) return null;
    const data = (await response.json()) as Record<string, unknown>;
    if (data.connected !== true) return null;

    const enemies = Array.isArray(data.enemies)
      ? data.enemies.filter((e): e is string => typeof e === "string" && e.trim().length > 0)
      : [];

    const draftState =
      data.draft_state && typeof data.draft_state === "object"
        ? (data.draft_state as DraftState)
        : null;

    const liveState =
      data.live_state && typeof data.live_state === "object"
        ? (data.live_state as LiveState)
        : null;

    return {
      connected: true,
      client_detected: Boolean(data.client_detected),
      phase: normalizePhase(data.phase),
      my_champion:
        typeof data.my_champion === "string" && data.my_champion.trim()
          ? data.my_champion.trim()
          : null,
      my_role: normalizeRole(data.my_role),
      enemies,
      draft_state: draftState,
      live_state: liveState,
      version: typeof data.version === "string" ? data.version : undefined,
    };
  } catch {
    return null;
  } finally {
    window.clearTimeout(timer);
  }
}

/**
 * Scout Riot IDs via local GoodBuilds Companion LCU API (POST /scout).
 */
export async function scoutPlayersViaCompanion(
  players: string[],
): Promise<CompanionScoutResponse> {
  const response = await fetch(COMPANION_SCOUT_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ players }),
  });
  if (!response.ok) {
    throw new Error(`Companion /scout devolvió HTTP ${response.status}`);
  }
  return (await response.json()) as CompanionScoutResponse;
}
