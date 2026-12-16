import { useEffect, useState } from "react";
import {
  fetchCompanionStatus,
  type CompanionPhase,
  type CompanionStatus,
} from "../services/companion";
import type { DraftState, LiveState, Role } from "../types/api";

export interface CompanionState {
  connected: boolean;
  clientDetected: boolean;
  phase: CompanionPhase;
  myChampion: string | null;
  myRole: Role | null;
  enemies: string[];
  draftState: DraftState | null;
  liveState: LiveState | null;
}

const DISCONNECTED_STATE: CompanionState = {
  connected: false,
  clientDetected: false,
  phase: "None",
  myChampion: null,
  myRole: null,
  enemies: [],
  draftState: null,
  liveState: null,
};

function toState(status: CompanionStatus | null): CompanionState {
  if (!status || !status.connected) return DISCONNECTED_STATE;
  return {
    connected: true,
    clientDetected: Boolean(status.client_detected),
    phase: status.phase,
    myChampion: status.my_champion,
    myRole: status.my_role,
    enemies: status.enemies,
    draftState: status.draft_state ?? null,
    liveState: status.live_state ?? null,
  };
}

/**
 * Polls `http://127.0.0.1:4747/status` every `intervalMs` (default 3s) without
 * raising visible errors when GoodBuilds Companion is not installed.
 */
export function useCompanion(intervalMs = 3000): CompanionState {
  const [state, setState] = useState<CompanionState>(DISCONNECTED_STATE);

  useEffect(() => {
    let active = true;
    let inFlight = false;

    const poll = async () => {
      if (inFlight || !active) return;
      inFlight = true;
      try {
        const res = await fetchCompanionStatus();
        if (!active) return;
        const next = toState(res);
        setState((prev) => {
          if (
            prev.connected === next.connected &&
            prev.clientDetected === next.clientDetected &&
            prev.phase === next.phase &&
            prev.myChampion === next.myChampion &&
            prev.myRole === next.myRole &&
            prev.enemies.join("|") === next.enemies.join("|") &&
            JSON.stringify(prev.draftState) === JSON.stringify(next.draftState) &&
            JSON.stringify(prev.liveState) === JSON.stringify(next.liveState)
          ) {
            return prev;
          }
          return next;
        });
      } finally {
        inFlight = false;
      }
    };

    void poll();
    const timer = window.setInterval(() => {
      void poll();
    }, intervalMs);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [intervalMs]);

  return state;
}
