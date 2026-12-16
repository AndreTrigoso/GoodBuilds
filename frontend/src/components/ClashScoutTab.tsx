import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  Download,
  ExternalLink,
  Info,
  Loader2,
  Radio,
  Search,
  Shield,
  Sparkles,
  Swords,
  Trophy,
  Users,
} from "lucide-react";
import type { CompanionState } from "../hooks/useCompanion";
import { ApiError, api } from "../services/api";
import {
  COMPANION_DOWNLOAD_URL,
  scoutPlayersViaCompanion,
} from "../services/companion";
import type {
  ClashAnalyzeResponse,
  ClashPlayerProfile,
  DraftState,
  Role,
} from "../types/api";

const ALL_ROLES: Role[] = ["TOP", "JUNGLE", "MID", "ADC", "SUPPORT"];

const OPGG_REGIONS = [
  { id: "las", label: "LAS" },
  { id: "lan", label: "LAN" },
  { id: "na", label: "NA" },
  { id: "euw", label: "EUW" },
  { id: "kr", label: "KR" },
  { id: "br", label: "BR" },
] as const;

interface AllyInputRow {
  riotId: string;
  role: Role;
}

const DEFAULT_ALLIES: AllyInputRow[] = [
  { riotId: "", role: "TOP" },
  { riotId: "", role: "JUNGLE" },
  { riotId: "", role: "MID" },
  { riotId: "", role: "ADC" },
  { riotId: "", role: "SUPPORT" },
];

const DEFAULT_ENEMIES: string[] = ["", "", "", "", ""];

function formatPoints(points: number): string {
  if (points >= 1_000_000) return `${(points / 1_000_000).toFixed(1)}M`;
  if (points >= 1_000) return `${Math.round(points / 1_000)}k`;
  return String(points);
}

function formatRank(profile: ClashPlayerProfile): string {
  const rank = profile.rank;
  if (!rank || !rank.tier || rank.tier === "UNRANKED") return "Unranked";
  const div = rank.division ? ` ${rank.division}` : "";
  const total = rank.wins + rank.losses;
  const wr = total > 0 ? ` · ${Math.round((rank.wins / total) * 100)}% WR` : "";
  return `${rank.tier}${div} (${rank.lp} LP${wr})`;
}

function PlayerScoutCard({
  profile,
  tone,
}: {
  profile: ClashPlayerProfile;
  tone: "ally" | "enemy";
}) {
  const accentBorder =
    tone === "ally" ? "border-cyan-500/25" : "border-rose-500/25";
  const roleBadge =
    tone === "ally"
      ? "bg-cyan-500/15 text-cyan-300 border-cyan-500/35"
      : "bg-rose-500/15 text-rose-300 border-rose-500/35";

  return (
    <div className={`rounded-xl border ${accentBorder} bg-[#0B0F19]/85 p-3`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {profile.role && (
            <span
              className={`rounded border px-1.5 py-0.5 text-[10px] font-extrabold uppercase ${roleBadge}`}
            >
              {profile.role}
            </span>
          )}
          <span className="text-sm font-bold text-white">{profile.riot_id}</span>
        </div>
        <span className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-semibold text-amber-200 tabular-nums">
          {formatRank(profile)}
        </span>
      </div>

      {profile.error ? (
        <p className="mt-2 text-xs text-rose-300">{profile.error}</p>
      ) : (
        <div className="mt-2.5 space-y-2">
          {/* Recent champs (~20 games) */}
          {profile.recent_champs.length > 0 && (
            <div>
              <span className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Recientes (~20 partidas)
              </span>
              <div className="flex flex-wrap gap-1.5">
                {profile.recent_champs.slice(0, 4).map((rc) => (
                  <span
                    key={rc.champion}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-[#111827] px-2 py-0.5 text-[11px] text-slate-200 tabular-nums"
                  >
                    <strong className="text-white">{rc.champion}</strong>
                    <span className="text-slate-400">{rc.games}g</span>
                    <span
                      className={
                        rc.winrate >= 60
                          ? "font-bold text-emerald-400"
                          : rc.winrate <= 45
                            ? "text-rose-400"
                            : "text-cyan-300"
                      }
                    >
                      {Math.round(rc.winrate)}%
                    </span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Top Masteries + last played recency */}
          {profile.masteries.length > 0 && (
            <div>
              <span className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Top Maestrías
              </span>
              <div className="flex flex-wrap gap-1.5">
                {profile.masteries.slice(0, 4).map((m) => (
                  <span
                    key={m.champion}
                    className="inline-flex items-center gap-1 rounded-md border border-amber-500/20 bg-amber-500/5 px-2 py-0.5 text-[11px] text-slate-300 tabular-nums"
                  >
                    <strong className="text-amber-200">{m.champion}</strong>
                    <span>{formatPoints(m.points)}</span>
                    {m.last_played_days_ago !== null && (
                      <span className="text-[10px] text-slate-400">
                        · hace {m.last_played_days_ago}d
                      </span>
                    )}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

interface ClashScoutTabProps {
  companion: CompanionState;
}

export function ClashScoutTab({ companion }: ClashScoutTabProps) {
  const [allyInputs, setAllyInputs] = useState<AllyInputRow[]>(DEFAULT_ALLIES);
  const [enemyInputs, setEnemyInputs] = useState<string[]>(DEFAULT_ENEMIES);
  const [opggRegion, setOpggRegion] = useState<string>("las");

  const [alliesScouted, setAlliesScouted] = useState<ClashPlayerProfile[]>([]);
  const [enemiesScouted, setEnemiesScouted] = useState<ClashPlayerProfile[]>([]);
  const [manualDraft, setManualDraft] = useState<DraftState | null>(null);
  const [analysis, setAnalysis] = useState<ClashAnalyzeResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const lastSyncedDraftSigRef = useRef<string | null>(null);

  const isLiveChampSelect =
    companion.connected &&
    companion.phase === "ChampSelect" &&
    companion.draftState !== null;

  // Automatically sync live ChampSelect bans/picks from Companion and recalculate Clash analysis
  useEffect(() => {
    if (!isLiveChampSelect || !companion.draftState) return;
    if (alliesScouted.length === 0 && enemiesScouted.length === 0) return;

    const sig = JSON.stringify(companion.draftState);
    if (lastSyncedDraftSigRef.current === sig) return;
    lastSyncedDraftSigRef.current = sig;

    let cancelled = false;
    void api
      .analyzeClash({
        allies: alliesScouted,
        enemies: enemiesScouted,
        draft_state: companion.draftState,
      })
      .then((res) => {
        if (!cancelled) {
          setAnalysis(res);
          setManualDraft(companion.draftState);
          setStatusMessage("Draft sincronizado automáticamente desde Champ Select.");
        }
      })
      .catch(() => {
        // Keep last valid analysis visible
      });

    return () => {
      cancelled = true;
    };
  }, [isLiveChampSelect, companion.draftState, alliesScouted, enemiesScouted]);

  const handleLoadDemo = async () => {
    setLoading(true);
    setError(null);
    setStatusMessage(null);
    try {
      const res = await api.analyzeClash(undefined, { demo: true });
      setAnalysis(res);
      setAlliesScouted(res.allies);
      setEnemiesScouted(res.enemies);
      setManualDraft(res.draft_state);

      setAllyInputs(
        ALL_ROLES.map((role, idx) => ({
          riotId: res.allies[idx]?.riot_id ?? "",
          role: res.allies[idx]?.role ?? role,
        })),
      );
      setEnemyInputs(
        Array.from({ length: 5 }, (_, idx) => res.enemies[idx]?.riot_id ?? ""),
      );
      setStatusMessage("Escenario Clash Demo cargado con scouting completo y draft activo.");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "No se pudo cargar el escenario Clash Demo.",
      );
    } finally {
      setLoading(false);
    }
  };

  const handleScanViaCompanion = async () => {
    const validAllies = allyInputs.filter((a) => a.riotId.trim().length > 0);
    const validEnemies = enemyInputs.filter((e) => e.trim().length > 0);

    if (validAllies.length === 0 && validEnemies.length === 0) {
      setError("Ingresa al menos un Riot ID (Nombre#TAG) o usa 'Cargar Clash Demo'.");
      return;
    }

    if (!companion.connected) {
      setError(
        "GoodBuilds Companion no está corriendo en 127.0.0.1:4747. Descarga/abre el .exe o prueba 'Cargar Clash Demo'.",
      );
      return;
    }

    setLoading(true);
    setError(null);
    setStatusMessage(null);

    try {
      const allIds = [
        ...validAllies.map((a) => a.riotId.trim()),
        ...validEnemies.map((e) => e.trim()),
      ];
      const scoutRes = await scoutPlayersViaCompanion(allIds);

      if (!scoutRes.client_detected) {
        setError(
          "Companion activo, pero el cliente de League of Legends está cerrado. Abre LoL para escanear perfiles.",
        );
        return;
      }

      const byId = new Map<string, ClashPlayerProfile>();
      for (const p of scoutRes.players) {
        byId.set(p.riot_id.trim().toLowerCase(), p);
      }

      const allyProfiles: ClashPlayerProfile[] = validAllies.map((a) => {
        const found = byId.get(a.riotId.trim().toLowerCase());
        return {
          riot_id: a.riotId.trim(),
          role: a.role,
          rank: found?.rank ?? null,
          recent_champs: found?.recent_champs ?? [],
          masteries: found?.masteries ?? [],
          error: found?.error ?? null,
        };
      });

      const enemyProfiles: ClashPlayerProfile[] = validEnemies.map((e, idx) => {
        const found = byId.get(e.trim().toLowerCase());
        return {
          riot_id: e.trim(),
          role: ALL_ROLES[idx] ?? null,
          rank: found?.rank ?? null,
          recent_champs: found?.recent_champs ?? [],
          masteries: found?.masteries ?? [],
          error: found?.error ?? null,
        };
      });

      setAlliesScouted(allyProfiles);
      setEnemiesScouted(enemyProfiles);

      const activeDraft =
        (isLiveChampSelect ? companion.draftState : manualDraft) ?? undefined;

      const analyzed = await api.analyzeClash({
        allies: allyProfiles,
        enemies: enemyProfiles,
        draft_state: activeDraft,
      });
      setAnalysis(analyzed);
      setStatusMessage(
        `Escaneo LCU completado (${allIds.length} jugadores). Los datos quedan en caché local por 15 min.`,
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Ocurrió un error al escanear los equipos con Companion.",
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSimulateBan = async (championId: string) => {
    if (!analysis) return;
    const baseDraft: DraftState = manualDraft ?? analysis.draft_state;
    if (baseDraft.ally_bans.includes(championId)) return;

    const updatedDraft: DraftState = {
      ...baseDraft,
      ally_bans: [...baseDraft.ally_bans, championId],
    };
    setManualDraft(updatedDraft);
    setLoading(true);
    try {
      const updated = await api.analyzeClash({
        allies: alliesScouted,
        enemies: enemiesScouted,
        draft_state: updatedDraft,
      });
      setAnalysis(updated);
    } catch {
      // Keep previous analysis if request fails
    } finally {
      setLoading(false);
    }
  };

  const handleOpenOpggMultiSearch = () => {
    const validEnemies = enemyInputs.map((e) => e.trim()).filter(Boolean);
    if (validEnemies.length === 0) {
      setError("Ingresa al menos un Riot ID en el Equipo Rival para abrir OP.GG Multi-Search.");
      return;
    }
    const summonersParam = encodeURIComponent(validEnemies.join(","));
    window.open(
      `https://www.op.gg/multisearch/${opggRegion}?summoners=${summonersParam}`,
      "_blank",
      "noopener,noreferrer",
    );
  };

  const activeDraft = analysis?.draft_state ?? manualDraft;

  return (
    <section className="space-y-6">
      {/* Top Control & Actions Card */}
      <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
        <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Trophy className="h-5 w-5 text-amber-400" />
              <h2 className="text-base font-extrabold text-white">
                Clash Scout &amp; Draft en Tiempo Real
              </h2>
              {isLiveChampSelect && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/45 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-bold text-emerald-300">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
                  Champ Select Sincronizado
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Escanea rangos, maestrías y últimas ~20 partidas directo desde tu cliente de LoL vía Companion para calcular Top 5 Bans y los mejores picks de comodidad por línea.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Región OP.GG"
              value={opggRegion}
              onChange={(e) => setOpggRegion(e.target.value)}
              className="h-10 rounded-xl border border-[#1F2937] bg-[#0B0F19] px-3 text-xs font-bold text-slate-200 focus:border-cyan-500/60 focus:outline-none"
            >
              {OPGG_REGIONS.map((r) => (
                <option key={r.id} value={r.id}>
                  OP.GG: {r.label}
                </option>
              ))}
            </select>

            <button
              type="button"
              disabled={loading}
              onClick={() => void handleLoadDemo()}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-amber-500/45 bg-amber-500/15 px-3.5 text-xs font-bold text-amber-200 transition-colors hover:bg-amber-500/25 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Cargar Clash Demo
            </button>

            <button
              type="button"
              onClick={handleOpenOpggMultiSearch}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-slate-700 bg-[#0B0F19] px-3.5 text-xs font-semibold text-slate-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Abrir rivales en OP.GG Multi-Search
            </button>
          </div>
        </div>

        {/* Two Team Panels: Allies (5 Riot IDs + Role) & Enemies (5 Riot IDs) */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {/* Ally Team Inputs */}
          <div className="rounded-xl border border-cyan-500/25 bg-[#0B0F19]/80 p-4">
            <div className="mb-3 flex items-center justify-between">
              <span className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-cyan-300">
                <Users className="h-4 w-4" />
                Tu Equipo (5 Riot IDs + Rol)
              </span>
            </div>
            <div className="space-y-2">
              {allyInputs.map((row, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <select
                    value={row.role}
                    onChange={(e) => {
                      const nextRole = e.target.value as Role;
                      setAllyInputs((prev) =>
                        prev.map((item, i) =>
                          i === idx ? { ...item, role: nextRole } : item,
                        ),
                      );
                    }}
                    className="h-10 w-28 shrink-0 rounded-lg border border-[#1F2937] bg-[#111827] px-2 text-xs font-bold text-cyan-300 focus:border-cyan-500/60 focus:outline-none"
                  >
                    {ALL_ROLES.map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={row.riotId}
                    onChange={(e) => {
                      const val = e.target.value;
                      setAllyInputs((prev) =>
                        prev.map((item, i) =>
                          i === idx ? { ...item, riotId: val } : item,
                        ),
                      );
                    }}
                    placeholder={`Aliado ${idx + 1} (Nombre#TAG)`}
                    className="h-10 w-full rounded-lg border border-[#1F2937] bg-[#111827] px-3 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500/60 focus:outline-none"
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Enemy Team Inputs */}
          <div className="rounded-xl border border-rose-500/25 bg-[#0B0F19]/80 p-4">
            <div className="mb-3 flex items-center justify-between">
              <span className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-rose-300">
                <Swords className="h-4 w-4" />
                Equipo Rival (5 Riot IDs)
              </span>
            </div>
            <div className="space-y-2">
              {enemyInputs.map((val, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <span className="flex h-10 w-16 shrink-0 items-center justify-center rounded-lg border border-rose-500/20 bg-rose-500/10 text-[11px] font-bold text-rose-300">
                    {ALL_ROLES[idx]}
                  </span>
                  <input
                    type="text"
                    value={val}
                    onChange={(e) => {
                      const nextVal = e.target.value;
                      setEnemyInputs((prev) =>
                        prev.map((item, i) => (i === idx ? nextVal : item)),
                      );
                    }}
                    placeholder={`Rival ${idx + 1} (Nombre#TAG)`}
                    className="h-10 w-full rounded-lg border border-[#1F2937] bg-[#111827] px-3 text-sm text-slate-100 placeholder-slate-500 focus:border-rose-500/60 focus:outline-none"
                  />
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Scan CTA + Companion availability hint */}
        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {companion.connected ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 font-semibold text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Companion listo para escanear vía LCU (sin RIOT_API_KEY)
              </span>
            ) : (
              <span className="inline-flex flex-wrap items-center gap-2 text-slate-400">
                <span>Para escanear equipos reales necesitas el Companion local:</span>
                <a
                  href={COMPANION_DOWNLOAD_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-bold text-cyan-300 underline-offset-2 hover:underline"
                >
                  <Download className="h-3.5 w-3.5" />
                  Descargar (.exe)
                </a>
              </span>
            )}
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={() => void handleScanViaCompanion()}
            className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-sky-500 px-5 text-sm font-extrabold text-slate-950 shadow-lg shadow-cyan-500/20 transition-all hover:from-cyan-400 hover:to-sky-400 disabled:opacity-50"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Escaneando y analizando...
              </>
            ) : (
              <>
                <Search className="h-4 w-4" />
                Escanear Equipos (vía Companion)
              </>
            )}
          </button>
        </div>

        {statusMessage && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs font-medium text-emerald-200">
            <Radio className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
            <span>{statusMessage}</span>
          </div>
        )}

        {error && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs font-medium text-rose-200">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* Analysis Output: Draft Board + Top 5 Bans + Recommended Picks + Scouting Cards */}
      {analysis && (
        <>
          {/* Live Draft State Strip */}
          {activeDraft && (
            <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-4 backdrop-blur-md">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Shield className="h-4 w-4 text-cyan-400" />
                  <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-100">
                    Estado Actual del Draft {analysis.is_demo && "(Demo)"}
                  </h3>
                </div>
                <span className="text-[11px] text-slate-400">
                  Los bans y picks ya fijados se excluyen automáticamente de las recomendaciones
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="rounded-xl border border-cyan-500/20 bg-[#0B0F19]/80 p-3 text-xs">
                  <div className="mb-1.5 font-bold text-cyan-300">Tu Equipo</div>
                  <div className="flex flex-wrap gap-1.5">
                    <span className="text-slate-400">Bans:</span>
                    {activeDraft.ally_bans.length > 0 ? (
                      activeDraft.ally_bans.map((b) => (
                        <span
                          key={b}
                          className="rounded border border-rose-500/35 bg-rose-500/15 px-2 py-0.5 font-semibold text-rose-200 line-through"
                        >
                          {b}
                        </span>
                      ))
                    ) : (
                      <span className="text-slate-500">Ninguno aún</span>
                    )}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <span className="text-slate-400">Picks:</span>
                    {activeDraft.ally_picks.length > 0 ? (
                      activeDraft.ally_picks.map((p, i) => (
                        <span
                          key={`${p.champion}-${i}`}
                          className="rounded border border-cyan-500/40 bg-cyan-500/15 px-2 py-0.5 font-bold text-cyan-200"
                        >
                          {p.role ? `${p.role}: ` : ""}
                          {p.champion}
                        </span>
                      ))
                    ) : (
                      <span className="text-slate-500">Ninguno aún</span>
                    )}
                  </div>
                </div>

                <div className="rounded-xl border border-rose-500/20 bg-[#0B0F19]/80 p-3 text-xs">
                  <div className="mb-1.5 font-bold text-rose-300">Equipo Rival</div>
                  <div className="flex flex-wrap gap-1.5">
                    <span className="text-slate-400">Bans:</span>
                    {activeDraft.enemy_bans.length > 0 ? (
                      activeDraft.enemy_bans.map((b) => (
                        <span
                          key={b}
                          className="rounded border border-rose-500/35 bg-rose-500/15 px-2 py-0.5 font-semibold text-rose-200 line-through"
                        >
                          {b}
                        </span>
                      ))
                    ) : (
                      <span className="text-slate-500">Ninguno aún</span>
                    )}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <span className="text-slate-400">Picks:</span>
                    {activeDraft.enemy_picks.length > 0 ? (
                      activeDraft.enemy_picks.map((p, i) => (
                        <span
                          key={`${p.champion}-${i}`}
                          className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-bold text-amber-200"
                        >
                          {p.role ? `${p.role}: ` : ""}
                          {p.champion}
                        </span>
                      ))
                    ) : (
                      <span className="text-slate-500">Ninguno aún</span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Strategy Grid: Top 5 Bans (Left) + Best Picks per Open Role (Right) */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Top 5 Recommended Bans */}
            <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md lg:col-span-5">
              <div className="mb-4 flex items-center justify-between gap-2 border-b border-[#1F2937] pb-3">
                <div className="flex items-center gap-2">
                  <Ban className="h-4 w-4 text-rose-400" />
                  <h3 className="text-sm font-extrabold uppercase tracking-wider text-white">
                    Top 5 Bans Recomendados
                  </h3>
                </div>
                <span className="text-[11px] font-semibold text-rose-300">
                  Prioridad de amenaza
                </span>
              </div>

              <div className="space-y-3">
                {analysis.recommended_bans.map((ban, idx) => (
                  <div
                    key={ban.champion_id}
                    className="rounded-xl border border-rose-500/25 bg-[#0B0F19]/85 p-3"
                  >
                    <div className="flex items-start gap-3">
                      <div className="relative shrink-0">
                        <img
                          src={ban.icon_url}
                          alt={ban.champion_name}
                          className="h-12 w-12 rounded-xl border border-rose-500/40 object-cover"
                        />
                        <span className="absolute -left-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-md bg-rose-600 text-[10px] font-extrabold text-white">
                          #{idx + 1}
                        </span>
                      </div>

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <h4 className="text-sm font-extrabold text-white">
                              {ban.champion_name}
                            </h4>
                            <span className="text-[11px] font-semibold text-rose-300">
                              Objetivo: {ban.target_player}
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <span className="rounded-md border border-rose-500/35 bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold tabular-nums text-rose-200">
                              {ban.priority_score.toFixed(0)} pts
                            </span>
                            {!isLiveChampSelect && (
                              <button
                                type="button"
                                onClick={() => void handleSimulateBan(ban.champion_id)}
                                className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-bold text-slate-200 hover:border-rose-500/50 hover:text-rose-200"
                              >
                                Banear
                              </button>
                            )}
                          </div>
                        </div>
                        <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                          {ban.reason}
                        </p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Best Picks per Open Ally Role */}
            <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md lg:col-span-7">
              <div className="mb-4 flex items-center justify-between gap-2 border-b border-[#1F2937] pb-3">
                <div className="flex items-center gap-2">
                  <Trophy className="h-4 w-4 text-amber-400" />
                  <h3 className="text-sm font-extrabold uppercase tracking-wider text-white">
                    Mejores Picks por Línea (Pool Propio)
                  </h3>
                </div>
                <span className="text-[11px] font-semibold text-cyan-300">
                  Comodidad · Matchup · Balance
                </span>
              </div>

              {analysis.comp_notes.length > 0 && (
                <div className="mb-4 rounded-xl border border-cyan-500/25 bg-cyan-500/5 p-3">
                  <div className="mb-1 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                    <Info className="h-3.5 w-3.5" />
                    Balance de Composición
                  </div>
                  <ul className="space-y-1 text-xs text-slate-300">
                    {analysis.comp_notes.map((note, idx) => (
                      <li key={idx}>• {note}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="space-y-4">
                {analysis.recommended_picks.map((roleRec) => (
                  <div
                    key={`${roleRec.role}-${roleRec.player_riot_id}`}
                    className="rounded-xl border border-[#1F2937] bg-[#0B0F19]/80 p-3.5"
                  >
                    <div className="mb-2.5 flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="rounded-md border border-cyan-500/40 bg-cyan-500/15 px-2 py-0.5 text-xs font-extrabold text-cyan-300">
                          {roleRec.role}
                        </span>
                        <span className="text-sm font-bold text-white">
                          {roleRec.player_riot_id}
                        </span>
                      </div>
                      <span className="text-[11px] text-slate-400">
                        Top 2 opciones de su pool
                      </span>
                    </div>

                    {roleRec.options.length === 0 ? (
                      <p className="text-xs text-slate-500">
                        Sin campeones disponibles en su historial/maestría reciente.
                      </p>
                    ) : (
                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        {roleRec.options.map((opt, oIdx) => (
                          <div
                            key={opt.champion_id}
                            className={`rounded-xl border p-3 ${
                              oIdx === 0
                                ? "border-amber-500/40 bg-amber-500/5"
                                : "border-[#1F2937] bg-[#111827]/80"
                            }`}
                          >
                            <div className="flex items-center gap-2.5">
                              <img
                                src={opt.icon_url}
                                alt={opt.champion_name}
                                className="h-11 w-11 rounded-lg border border-slate-700 object-cover"
                              />
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center justify-between gap-1">
                                  <span className="truncate text-sm font-extrabold text-white">
                                    {opt.champion_name}
                                  </span>
                                  <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[11px] font-extrabold tabular-nums text-amber-300">
                                    {opt.total_score.toFixed(0)}
                                  </span>
                                </div>
                                <div className="mt-1 flex flex-wrap gap-1.5 text-[10px] tabular-nums text-slate-400">
                                  <span>Confort {opt.comfort_score.toFixed(0)}</span>
                                  <span>·</span>
                                  <span>Matchup {opt.matchup_score.toFixed(0)}</span>
                                  <span>·</span>
                                  <span>Comp {opt.comp_score.toFixed(0)}</span>
                                </div>
                              </div>
                            </div>
                            <p className="mt-2 text-xs leading-relaxed text-slate-300">
                              {opt.reason}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Detailed Player Scouting Cards (Allies vs Enemies) */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
              <h3 className="mb-3 text-xs font-extrabold uppercase tracking-wider text-cyan-300">
                Scouting — Tu Equipo ({analysis.allies.length})
              </h3>
              <div className="space-y-2.5">
                {analysis.allies.map((p) => (
                  <PlayerScoutCard key={`ally-${p.riot_id}`} profile={p} tone="ally" />
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
              <h3 className="mb-3 text-xs font-extrabold uppercase tracking-wider text-rose-300">
                Scouting — Equipo Rival ({analysis.enemies.length})
              </h3>
              <div className="space-y-2.5">
                {analysis.enemies.map((p) => (
                  <PlayerScoutCard key={`enemy-${p.riot_id}`} profile={p} tone="enemy" />
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
