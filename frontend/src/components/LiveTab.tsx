import { FormEvent, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Download,
  KeyRound,
  Loader2,
  Monitor,
  Play,
  Radio,
  Search,
  Sparkles,
  Users,
} from "lucide-react";
import type { CompanionState } from "../hooks/useCompanion";
import {
  COMPANION_DOWNLOAD_URL,
  type CompanionPhase,
} from "../services/companion";
import type { LiveGameResponse, PlatformId } from "../types/api";

const PLATFORMS: Array<{ id: PlatformId; label: string }> = [
  { id: "la2", label: "LAS (la2)" },
  { id: "la1", label: "LAN (la1)" },
  { id: "na1", label: "NA (na1)" },
  { id: "euw1", label: "EUW (euw1)" },
  { id: "kr", label: "KR (kr)" },
  { id: "br1", label: "BR (br1)" },
];

interface LiveTabProps {
  loading: boolean;
  errorStatus: number | null;
  errorMessage: string | null;
  liveData: LiveGameResponse | null;
  companion: CompanionState;
  companionAutoLoading: boolean;
  hasCompanionResult: boolean;
  onDetectLive: (platform: PlatformId, gameName: string, tagLine: string) => void;
  onRunDemo: () => void;
  onSwitchToSimulator: () => void;
}

function getPhaseLabel(phase: CompanionPhase): {
  label: string;
  badgeClass: string;
} {
  if (phase === "InProgress") {
    return {
      label: "En Partida",
      badgeClass: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
    };
  }
  if (phase === "ChampSelect") {
    return {
      label: "En Champ Select",
      badgeClass: "border-amber-500/40 bg-amber-500/15 text-amber-300",
    };
  }
  return {
    label: "Esperando partida",
    badgeClass: "border-slate-600 bg-slate-800/80 text-slate-300",
  };
}

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function LiveTab({
  loading,
  errorStatus,
  errorMessage,
  liveData,
  companion,
  companionAutoLoading,
  hasCompanionResult,
  onDetectLive,
  onRunDemo,
  onSwitchToSimulator,
}: LiveTabProps) {
  const [platform, setPlatform] = useState<PlatformId>("la2");
  const [riotIdInput, setRiotIdInput] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const cleaned = riotIdInput.trim();
    const hashIdx = cleaned.indexOf("#");
    if (hashIdx <= 0 || hashIdx === cleaned.length - 1) {
      setInputError("Ingresa un Riot ID válido con formato Nombre#TAG (ej. Faker#KR1).");
      return;
    }
    const gameName = cleaned.slice(0, hashIdx).trim();
    const tagLine = cleaned.slice(hashIdx + 1).trim();
    if (!gameName || !tagLine) {
      setInputError("Tanto el nombre como el TAG son obligatorios.");
      return;
    }
    setInputError(null);
    onDetectLive(platform, gameName, tagLine);
  };

  const phaseMeta = getPhaseLabel(companion.phase);

  return (
    <section className="space-y-5">
      {/* GoodBuilds Companion Card (Automatic Detection — Optional) */}
      <div
        className={`rounded-2xl border p-5 backdrop-blur-md transition-all ${
          companion.connected
            ? "border-emerald-500/40 bg-[#111827]/85 shadow-[0_0_28px_rgba(16,185,129,0.10)]"
            : "border-cyan-500/35 bg-[#111827]/80 shadow-[0_0_24px_rgba(6,182,212,0.08)]"
        }`}
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <div
                className={`flex h-9 w-9 items-center justify-center rounded-xl border ${
                  companion.connected
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                    : "border-cyan-500/40 bg-cyan-500/15 text-cyan-300"
                }`}
              >
                <Monitor className="h-4 w-4" />
              </div>
              <h2 className="text-base font-extrabold text-white">
                GoodBuilds Companion{" "}
                <span className="text-xs font-semibold text-slate-400">
                  (Detección Automática — Opcional)
                </span>
              </h2>

              {companion.connected && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/45 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-bold text-emerald-300">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
                  Companion Activo
                </span>
              )}
            </div>

            {companion.connected ? (
              <p className="text-xs text-slate-300">
                Conectado al puente local (<code className="text-cyan-300">127.0.0.1:4747</code>). Al entrar a Champ Select o a una partida, tu build y guía de líneas/jungla se calculan automáticamente.
              </p>
            ) : (
              <p className="text-xs text-slate-400">
                Detecta automáticamente tu Champ Select y tus partidas activas de League of Legends en Windows, sin buscar tu Riot ID manualmente.
              </p>
            )}
          </div>

          {!companion.connected ? (
            <a
              href={COMPANION_DOWNLOAD_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-sky-500 px-5 py-3 text-sm font-extrabold text-slate-950 shadow-lg shadow-cyan-500/20 transition-all hover:from-cyan-400 hover:to-sky-400"
            >
              <Download className="h-4 w-4" />
              Descargar GoodBuilds Companion (.exe)
            </a>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold ${phaseMeta.badgeClass}`}
              >
                <Radio className="h-3.5 w-3.5" />
                {phaseMeta.label}
              </span>
              {companionAutoLoading && (
                <span className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-300">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Calculando build...
                </span>
              )}
              {!companionAutoLoading && hasCompanionResult && (
                <span className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/35 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Build actualizada
                </span>
              )}
            </div>
          )}
        </div>

        {/* Not connected: 3 concise onboarding mini-steps */}
        {!companion.connected ? (
          <div className="mt-4 flex flex-col gap-2 rounded-xl border border-[#1F2937]/80 bg-[#0B0F19]/75 p-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-200">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-cyan-500/20 text-[11px] font-extrabold text-cyan-300">
                1
              </span>
              <span>Descarga y abre el .exe</span>
            </div>
            <ArrowRight className="hidden h-3.5 w-3.5 shrink-0 text-slate-600 sm:block" />
            <div className="flex items-center gap-2 text-xs font-medium text-slate-200">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-cyan-500/20 text-[11px] font-extrabold text-cyan-300">
                2
              </span>
              <span>Entra a tu partida de LoL</span>
            </div>
            <ArrowRight className="hidden h-3.5 w-3.5 shrink-0 text-slate-600 sm:block" />
            <div className="flex items-center gap-2 text-xs font-medium text-slate-200">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-cyan-500/20 text-[11px] font-extrabold text-cyan-300">
                3
              </span>
              <span>La build se calcula sola aquí</span>
            </div>
          </div>
        ) : (
          /* Connected: show detected champion, role, and enemy picks progress */
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-[#1F2937]/80 bg-[#0B0F19]/80 px-3.5 py-2.5 text-xs">
            <span className="text-slate-400">
              Tu campeón:{" "}
              <strong className="text-white">
                {companion.myChampion ?? "Sin seleccionar"}
              </strong>
              {companion.myRole && (
                <span className="ml-1.5 rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-bold text-cyan-300">
                  {companion.myRole}
                </span>
              )}
            </span>
            <span className="text-slate-600">|</span>
            <span className="text-slate-400">
              Enemigos detectados ({companion.enemies.length}/5):{" "}
              <strong className="text-slate-200">
                {companion.enemies.length > 0
                  ? companion.enemies.join(", ")
                  : "Esperando picks enemigos..."}
              </strong>
            </span>
          </div>
        )}
      </div>

      {/* Live Search Card */}
      <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
        <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Radio className="h-4 w-4 text-cyan-400" />
              <h2 className="text-base font-bold text-white">
                Modo En Vivo (Spectator-V5)
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Detecta tu partida activa de SoloQ/Normal y calcula la build situacional contra los 5 rivales reales.
            </p>
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={onRunDemo}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs font-bold text-amber-300 transition-all hover:border-amber-400 hover:bg-amber-500/20 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            Probar Partida en Vivo (Demo)
          </button>
        </div>

        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="md:col-span-3">
            <label
              htmlFor="live-platform"
              className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Región
            </label>
            <select
              id="live-platform"
              value={platform}
              onChange={(e) => setPlatform(e.target.value as PlatformId)}
              className="h-[46px] w-full rounded-xl border border-[#1F2937] bg-[#0B0F19] px-3 text-sm font-medium text-slate-100 focus:border-cyan-500/60 focus:outline-none focus:ring-2 focus:ring-cyan-500/20"
            >
              {PLATFORMS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-6">
            <label
              htmlFor="live-riot-id"
              className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Riot ID (Nombre#TAG)
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                id="live-riot-id"
                type="text"
                value={riotIdInput}
                onChange={(e) => {
                  setRiotIdInput(e.target.value);
                  if (inputError) setInputError(null);
                }}
                placeholder="Ej. Faker#KR1 o MiInvocador#LAS"
                className="h-[46px] w-full rounded-xl border border-[#1F2937] bg-[#0B0F19] pl-10 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500/60 focus:outline-none focus:ring-2 focus:ring-cyan-500/20"
              />
            </div>
          </div>

          <div className="flex items-end md:col-span-3">
            <button
              type="submit"
              disabled={loading}
              className="flex h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-sky-500 px-4 text-sm font-bold text-slate-950 shadow-lg shadow-cyan-500/20 transition-all hover:from-cyan-400 hover:to-sky-400 disabled:opacity-50"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Buscando...
                </>
              ) : (
                <>
                  <Radio className="h-4 w-4" />
                  Detectar Partida
                </>
              )}
            </button>
          </div>
        </form>

        {inputError && (
          <p className="mt-2.5 text-xs font-medium text-rose-400">{inputError}</p>
        )}
      </div>

      {/* Loading Skeleton */}
      {loading && (
        <div className="animate-pulse space-y-4 rounded-2xl border border-[#1F2937] bg-[#111827] p-5">
          <div className="flex items-center justify-between">
            <div className="h-5 w-48 rounded bg-slate-800" />
            <div className="h-5 w-24 rounded bg-slate-800" />
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-xl border border-[#1F2937] bg-[#0B0F19] p-4">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-9 rounded-lg bg-slate-800/80" />
              ))}
            </div>
            <div className="space-y-2 rounded-xl border border-[#1F2937] bg-[#0B0F19] p-4">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-9 rounded-lg bg-slate-800/80" />
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Specific Error States: 404, 503, or generic */}
      {!loading && errorMessage && (
        <div
          className={`rounded-2xl border p-5 ${
            errorStatus === 503
              ? "border-amber-500/40 bg-amber-500/10"
              : errorStatus === 404
                ? "border-cyan-500/30 bg-cyan-500/10"
                : "border-rose-500/40 bg-rose-500/10"
          }`}
        >
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex items-start gap-3">
              {errorStatus === 503 ? (
                <KeyRound className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
              ) : (
                <AlertTriangle
                  className={`mt-0.5 h-5 w-5 shrink-0 ${
                    errorStatus === 404 ? "text-cyan-400" : "text-rose-400"
                  }`}
                />
              )}
              <div>
                <h3 className="text-sm font-bold text-white">
                  {errorStatus === 404
                    ? "El jugador no está en partida actualmente"
                    : errorStatus === 503
                      ? "Riot API Key no activa — usa el botón Demo o el Simulador"
                      : "No se pudo consultar la partida en vivo"}
                </h3>
                <p className="mt-1 text-xs text-slate-300">{errorMessage}</p>
              </div>
            </div>

            <div className="flex shrink-0 flex-wrap gap-2">
              <button
                type="button"
                onClick={onRunDemo}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-bold text-slate-950 hover:bg-amber-400"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Probar Demo
              </button>
              <button
                type="button"
                onClick={onSwitchToSimulator}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
              >
                Ir al Simulador
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Active Live Match Teams Banner */}
      {!loading && liveData && (
        <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[#1F2937] pb-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-bold text-emerald-300">
                <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
                EN PARTIDA
              </span>
              {liveData.is_demo && (
                <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-xs font-bold text-amber-300">
                  MODO DEMO SIMULADO
                </span>
              )}
              <span className="text-sm font-bold text-white">
                {liveData.player_riot_id}
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-semibold uppercase text-slate-300">
                {liveData.platform}
              </span>
            </div>

            <div className="flex items-center gap-3 text-xs text-slate-400 tabular-nums">
              <span className="inline-flex items-center gap-1">
                <Users className="h-3.5 w-3.5" />
                {liveData.game_mode}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" />
                {formatDuration(liveData.game_length_seconds)}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Ally Team */}
            <div className="rounded-xl border border-cyan-500/20 bg-[#0B0F19]/90 p-3.5">
              <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-cyan-400">
                Tu Equipo
              </h3>
              <ul className="space-y-1.5">
                {liveData.ally_team.map((p) => (
                  <li
                    key={`${p.team_id}-${p.champion_id}-${p.riot_id}`}
                    className={`flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 ${
                      p.is_target_player
                        ? "border border-cyan-500/40 bg-cyan-500/10"
                        : "bg-slate-900/60"
                    }`}
                  >
                    <img
                      src={p.icon_url}
                      alt={p.champion_name}
                      className="h-7 w-7 rounded-md border border-slate-700 object-cover"
                    />
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-100">
                      {p.riot_id}
                    </span>
                    <span className="text-xs font-semibold text-slate-400">
                      {p.champion_name}
                    </span>
                    {p.is_target_player && (
                      <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-cyan-300">
                        Tú
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>

            {/* Enemy Team */}
            <div className="rounded-xl border border-rose-500/20 bg-[#0B0F19]/90 p-3.5">
              <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-rose-400">
                Equipo Enemigo
              </h3>
              <ul className="space-y-1.5">
                {liveData.enemy_team.map((p) => (
                  <li
                    key={`${p.team_id}-${p.champion_id}-${p.riot_id}`}
                    className="flex items-center gap-2.5 rounded-lg bg-slate-900/60 px-2.5 py-1.5"
                  >
                    <img
                      src={p.icon_url}
                      alt={p.champion_name}
                      className="h-7 w-7 rounded-md border border-slate-700 object-cover"
                    />
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-100">
                      {p.riot_id}
                    </span>
                    <span className="text-xs font-semibold text-slate-400">
                      {p.champion_name}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
