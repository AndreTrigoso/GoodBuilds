import { useEffect, useRef, useState } from "react";
import { AlertCircle, Sparkles } from "lucide-react";
import { AnimatedBackground } from "./components/AnimatedBackground";
import { ClashScoutTab } from "./components/ClashScoutTab";
import { CompanionBanner } from "./components/CompanionBanner";
import { Header, type ActiveTab } from "./components/Header";
import { LiveTab } from "./components/LiveTab";
import { MatchupGuidePanel } from "./components/MatchupGuidePanel";
import { ResultsDashboard } from "./components/ResultsDashboard";
import { SimulatorTab } from "./components/SimulatorTab";
import { useCompanion } from "./hooks/useCompanion";
import { ApiError, api } from "./services/api";
import type {
  ChampionSummary,
  LiveGameResponse,
  PlatformId,
  PresetScenario,
  RecommendationResponse,
  Role,
} from "./types/api";

const EMPTY_ENEMIES: [string, string, string, string, string] = ["", "", "", "", ""];
const BG_PREF_KEY = "goodbuilds_animated_bg";
const COMPANION_BANNER_DISMISSED_KEY = "goodbuilds_companion_banner_dismissed";

function getInitialBannerDismissed(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(COMPANION_BANNER_DISMISSED_KEY) === "true";
  } catch {
    return false;
  }
}

function inferFallbackRole(champQuery: string, champions: ChampionSummary[]): Role {
  const match = champions.find(
    (c) =>
      c.id.toLowerCase() === champQuery.toLowerCase() ||
      c.name.toLowerCase() === champQuery.toLowerCase(),
  );
  const tags = new Set(match?.tags ?? []);
  if (tags.has("Marksman")) return "ADC";
  if (tags.has("Support")) return "SUPPORT";
  if (tags.has("Mage") || tags.has("Assassin")) return "MID";
  if (tags.has("Fighter") || tags.has("Tank")) return "TOP";
  return "MID";
}

function getInitialAnimatedBg(): boolean {
  if (typeof window === "undefined") return true;
  try {
    const saved = window.localStorage.getItem(BG_PREF_KEY);
    if (saved === "true") return true;
    if (saved === "false") return false;
  } catch {
    // Ignore storage access restrictions
  }
  const prefersReduced =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return !prefersReduced;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("simulator");
  const [animatedBg, setAnimatedBg] = useState<boolean>(getInitialAnimatedBg);

  const handleToggleAnimatedBg = () => {
    setAnimatedBg((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(BG_PREF_KEY, String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  };

  // Global metadata from backend
  const [patch, setPatch] = useState<string | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [champions, setChampions] = useState<ChampionSummary[]>([]);
  const [presets, setPresets] = useState<PresetScenario[]>([]);
  const [bootstrapError, setBootstrapError] = useState<string | null>(null);

  // Simulator tab state
  const [myChampion, setMyChampion] = useState<string>("Jinx");
  const [role, setRole] = useState<Role>("ADC");
  const [enemyTeam, setEnemyTeam] =
    useState<[string, string, string, string, string]>(EMPTY_ENEMIES);
  const [activePresetId, setActivePresetId] = useState<string | null>(null);
  const [simLoading, setSimLoading] = useState<boolean>(false);
  const [simError, setSimError] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<RecommendationResponse | null>(null);

  // Live tab state
  const [liveLoading, setLiveLoading] = useState<boolean>(false);
  const [liveErrorStatus, setLiveErrorStatus] = useState<number | null>(null);
  const [liveErrorMessage, setLiveErrorMessage] = useState<string | null>(null);
  const [liveData, setLiveData] = useState<LiveGameResponse | null>(null);

  // GoodBuilds Companion state (polls 127.0.0.1:4747/status silently every 3s)
  const companion = useCompanion(3000);
  const [bannerDismissed, setBannerDismissed] = useState<boolean>(
    getInitialBannerDismissed,
  );
  const [companionAutoLoading, setCompanionAutoLoading] = useState<boolean>(false);
  const [companionResult, setCompanionResult] =
    useState<RecommendationResponse | null>(null);
  const lastCompanionSigRef = useRef<string | null>(null);

  const handleDismissBanner = () => {
    setBannerDismissed(true);
    try {
      window.localStorage.setItem(COMPANION_BANNER_DISMISSED_KEY, "true");
    } catch {
      // Ignore storage errors
    }
  };

  // Automatically compute build when Companion detects ChampSelect or InProgress with 5 enemies
  useEffect(() => {
    if (
      !companion.connected ||
      !companion.myChampion ||
      companion.enemies.length !== 5 ||
      (companion.phase !== "ChampSelect" && companion.phase !== "InProgress")
    ) {
      return;
    }

    const resolvedRole: Role =
      companion.myRole ?? inferFallbackRole(companion.myChampion, champions);
    const enemiesTuple = companion.enemies.slice(0, 5) as [
      string,
      string,
      string,
      string,
      string,
    ];
    const liveStateForReq =
      companion.phase === "InProgress" ? companion.liveState : null;
    const liveSig = liveStateForReq
      ? JSON.stringify({
          my_items: liveStateForReq.my_items,
          enemies: liveStateForReq.enemies_live.map((e) => [
            e.champion,
            e.kills,
            e.deaths,
            e.items,
          ]),
        })
      : "";
    const sig = `${companion.phase}|${companion.myChampion}|${resolvedRole}|${enemiesTuple.join(",")}|${liveSig}`;
    if (lastCompanionSigRef.current === sig) {
      return;
    }
    lastCompanionSigRef.current = sig;

    let cancelled = false;
    setCompanionAutoLoading(true);
    setLiveErrorStatus(null);
    setLiveErrorMessage(null);

    void api
      .recommendBuild({
        my_champion: companion.myChampion,
        role: resolvedRole,
        enemy_team: enemiesTuple,
        live_state: liveStateForReq,
      })
      .then((res) => {
        if (cancelled) return;
        setLiveData(null);
        setCompanionResult(res);
      })
      .catch(() => {
        // Keep silent if a champion name is not yet finalized in Champ Select
        if (!cancelled) {
          lastCompanionSigRef.current = null;
        }
      })
      .finally(() => {
        if (!cancelled) setCompanionAutoLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [
    companion.connected,
    companion.phase,
    companion.myChampion,
    companion.myRole,
    companion.enemies,
    companion.liveState,
    champions,
  ]);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        const [health, champList, presetList] = await Promise.all([
          api.getHealth(),
          api.getChampions("es_MX"),
          api.getPresets(),
        ]);
        if (cancelled) return;
        setPatch(health.ddragon_patch);
        setApiOnline(true);
        setChampions(champList);
        setPresets(presetList);
        setBootstrapError(null);
      } catch (err) {
        if (cancelled) return;
        setApiOnline(false);
        const msg =
          err instanceof Error
            ? err.message
            : "No se pudo conectar con el servidor de GoodBuilds.";
        setBootstrapError(msg);
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  const runRecommendation = async (
    champ: string,
    selectedRole: Role,
    enemies: [string, string, string, string, string],
  ) => {
    setSimLoading(true);
    setSimError(null);
    try {
      const response = await api.recommendBuild({
        my_champion: champ,
        role: selectedRole,
        enemy_team: enemies,
      });
      setSimResult(response);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : "Ocurrió un error al calcular la build recomendada.";
      setSimError(msg);
    } finally {
      setSimLoading(false);
    }
  };

  const handleSelectPreset = (preset: PresetScenario) => {
    setMyChampion(preset.my_champion);
    setRole(preset.role);
    setEnemyTeam([...preset.enemy_team] as [string, string, string, string, string]);
    setActivePresetId(preset.id);
    void runRecommendation(preset.my_champion, preset.role, preset.enemy_team);
  };

  const handleEnemyChange = (index: number, champId: string) => {
    setActivePresetId(null);
    setEnemyTeam((prev) => {
      const next = [...prev] as [string, string, string, string, string];
      next[index] = champId;
      return next;
    });
  };

  const handleResetSimulator = () => {
    setActivePresetId(null);
    setEnemyTeam(EMPTY_ENEMIES);
    setSimResult(null);
    setSimError(null);
  };

  const handleDetectLive = async (
    platform: PlatformId,
    gameName: string,
    tagLine: string,
  ) => {
    setLiveLoading(true);
    setLiveErrorStatus(null);
    setLiveErrorMessage(null);
    try {
      const data = await api.getLiveGame(platform, gameName, tagLine);
      setLiveData(data);
    } catch (err) {
      setLiveData(null);
      if (err instanceof ApiError) {
        setLiveErrorStatus(err.status);
        setLiveErrorMessage(err.detail);
      } else {
        setLiveErrorStatus(500);
        setLiveErrorMessage("Error inesperado al consultar Spectator-V5.");
      }
    } finally {
      setLiveLoading(false);
    }
  };

  const handleRunLiveDemo = async () => {
    setLiveLoading(true);
    setLiveErrorStatus(null);
    setLiveErrorMessage(null);
    try {
      const data = await api.getLiveGame("la2", "DemoPlayer", "LAS", {
        demo: true,
      });
      setLiveData(data);
    } catch (err) {
      setLiveData(null);
      if (err instanceof ApiError) {
        setLiveErrorStatus(err.status);
        setLiveErrorMessage(err.detail);
      } else {
        setLiveErrorStatus(500);
        setLiveErrorMessage("No se pudo iniciar la partida en vivo de demostración.");
      }
    } finally {
      setLiveLoading(false);
    }
  };

  const activeResult: RecommendationResponse | null =
    activeTab === "simulator"
      ? simResult
      : activeTab === "live"
        ? liveData?.recommendation ?? companionResult
        : null;

  return (
    <div className="relative min-h-screen text-slate-100">
      <AnimatedBackground enabled={animatedBg} />

      <div className="relative z-10">
        <Header
          activeTab={activeTab}
          onTabChange={setActiveTab}
          patch={patch}
          apiOnline={apiOnline}
          animatedBg={animatedBg}
          onToggleAnimatedBg={handleToggleAnimatedBg}
          companionConnected={companion.connected}
        />

        <main className="relative mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:py-8">
        {/* Optional Companion Announcement Banner (hidden when connected or dismissed) */}
        {!companion.connected && !bannerDismissed && (
          <CompanionBanner
            onDismiss={handleDismissBanner}
            onGoToLive={() => setActiveTab("live")}
          />
        )}
        {/* Global Backend Connection Warning */}
        {bootstrapError && (
          <div className="flex items-start gap-3 rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
            <div>
              <p className="font-bold text-rose-100">
                Backend no disponible en este momento
              </p>
              <p className="mt-0.5 text-xs text-rose-200/80">{bootstrapError}</p>
            </div>
          </div>
        )}

        {/* Active Tab Input Area */}
        {activeTab === "simulator" ? (
          <>
            <SimulatorTab
              champions={champions}
              presets={presets}
              myChampion={myChampion}
              role={role}
              enemyTeam={enemyTeam}
              activePresetId={activePresetId}
              loading={simLoading}
              onMyChampionChange={(id) => {
                setMyChampion(id);
                setActivePresetId(null);
              }}
              onRoleChange={(r) => {
                setRole(r);
                setActivePresetId(null);
              }}
              onEnemyChange={handleEnemyChange}
              onSelectPreset={handleSelectPreset}
              onAnalyze={() => void runRecommendation(myChampion, role, enemyTeam)}
              onReset={handleResetSimulator}
            />

            {simError && (
              <div className="flex items-center gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                <span>{simError}</span>
              </div>
            )}
          </>
        ) : activeTab === "live" ? (
          <LiveTab
            loading={liveLoading}
            errorStatus={liveErrorStatus}
            errorMessage={liveErrorMessage}
            liveData={liveData}
            companion={companion}
            companionAutoLoading={companionAutoLoading}
            hasCompanionResult={companionResult !== null}
            onDetectLive={(plat, name, tag) => void handleDetectLive(plat, name, tag)}
            onRunDemo={() => void handleRunLiveDemo()}
            onSwitchToSimulator={() => setActiveTab("simulator")}
          />
        ) : (
          <ClashScoutTab companion={companion} />
        )}

        {/* Simulator Loading Skeleton */}
        {activeTab === "simulator" && simLoading && (
          <div className="grid animate-pulse grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="h-96 rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 backdrop-blur-md lg:col-span-5" />
            <div className="space-y-3 rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md lg:col-span-7">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div key={idx} className="h-20 rounded-xl bg-slate-800/70" />
              ))}
            </div>
          </div>
        )}

        {/* Shared Results Dashboard + Laning / Jungle Tactical Guide */}
        {activeResult &&
          !(activeTab === "simulator" && simLoading) &&
          !(activeTab === "live" && liveLoading) && (
            <>
              <ResultsDashboard result={activeResult} />
              {activeResult.matchup_guide && (
                <MatchupGuidePanel
                  myChampion={activeResult.my_champion}
                  role={activeResult.role}
                  guide={activeResult.matchup_guide}
                />
              )}
            </>
          )}

        {/* Empty State Prompt */}
        {!activeResult && !simLoading && !liveLoading && activeTab === "simulator" && (
          <div className="rounded-2xl border border-dashed border-[#1F2937]/80 bg-[#111827]/70 px-6 py-12 text-center backdrop-blur-md">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-cyan-500/30 bg-cyan-500/10">
              <Sparkles className="h-6 w-6 text-cyan-400" />
            </div>
            <h3 className="text-base font-bold text-slate-200">
              Listo para calcular tu build situacional
            </h3>
            <p className="mx-auto mt-1 max-w-md text-xs text-slate-400">
              Elige uno de los 3 escenarios rápidos arriba o selecciona tu campeón, rol y los 5 rivales para ver el análisis de daño, amenazas y los 6 ítems explicados.
            </p>
          </div>
        )}
      </main>
      </div>
    </div>
  );
}
