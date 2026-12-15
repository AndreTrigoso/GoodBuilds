import { useMemo } from "react";
import {
  Crosshair,
  Flame,
  HeartHandshake,
  Loader2,
  RotateCcw,
  Shield,
  Sparkles,
  Swords,
  Trees,
  Zap,
} from "lucide-react";
import type { ChampionSummary, PresetScenario, Role } from "../types/api";
import { ChampionPicker } from "./ChampionPicker";

const ROLES: Array<{ id: Role; label: string; icon: typeof Shield }> = [
  { id: "TOP", label: "TOP", icon: Shield },
  { id: "JUNGLE", label: "JUNGLE", icon: Trees },
  { id: "MID", label: "MID", icon: Flame },
  { id: "ADC", label: "ADC", icon: Crosshair },
  { id: "SUPPORT", label: "SUPPORT", icon: HeartHandshake },
];

const ENEMY_SLOT_LABELS = [
  "Enemigo 1 (Top)",
  "Enemigo 2 (Jg)",
  "Enemigo 3 (Mid)",
  "Enemigo 4 (ADC)",
  "Enemigo 5 (Sup)",
];

interface SimulatorTabProps {
  champions: ChampionSummary[];
  presets: PresetScenario[];
  myChampion: string;
  role: Role;
  enemyTeam: [string, string, string, string, string];
  activePresetId: string | null;
  loading: boolean;
  onMyChampionChange: (id: string) => void;
  onRoleChange: (role: Role) => void;
  onEnemyChange: (index: number, id: string) => void;
  onSelectPreset: (preset: PresetScenario) => void;
  onAnalyze: () => void;
  onReset: () => void;
}

export function SimulatorTab({
  champions,
  presets,
  myChampion,
  role,
  enemyTeam,
  activePresetId,
  loading,
  onMyChampionChange,
  onRoleChange,
  onEnemyChange,
  onSelectPreset,
  onAnalyze,
  onReset,
}: SimulatorTabProps) {
  const chosenEnemySet = useMemo(
    () => new Set(enemyTeam.filter(Boolean)),
    [enemyTeam],
  );

  const canAnalyze =
    Boolean(myChampion.trim()) &&
    enemyTeam.every((c) => Boolean(c.trim())) &&
    !loading;

  return (
    <section className="space-y-5">
      {/* Quick 1-click presets bar */}
      {presets.length > 0 && (
        <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-4 backdrop-blur-md">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Zap className="h-4 w-4 text-amber-400" />
              <h2 className="text-sm font-bold text-slate-100">
                Escenarios Rápidos (1 clic)
              </h2>
            </div>
            <span className="text-xs text-slate-400">
              Carga una composición rival y analiza al instante
            </span>
          </div>

          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
            {presets.map((preset) => {
              const isActive = activePresetId === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  disabled={loading}
                  onClick={() => onSelectPreset(preset)}
                  className={`group rounded-xl border p-3 text-left transition-all ${
                    isActive
                      ? "border-cyan-500/60 bg-cyan-500/10 ring-1 ring-cyan-500/30"
                      : "border-[#1F2937] bg-[#0B0F19]/80 hover:border-cyan-500/40 hover:bg-slate-900"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-100 group-hover:text-cyan-300">
                      {preset.title}
                    </span>
                    <Sparkles className="h-3.5 w-3.5 shrink-0 text-cyan-400/70" />
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                    {preset.description}
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 font-medium text-cyan-300">
                      {preset.my_champion} · {preset.role}
                    </span>
                    <span>vs {preset.enemy_team.join(", ")}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Main Draft Card */}
      <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left: My Champion + Role */}
          <div className="space-y-4 lg:col-span-5">
            <div className="flex items-center gap-2">
              <span className="flex h-6 w-6 items-center justify-center rounded-md bg-cyan-500/15 text-xs font-bold text-cyan-400">
                1
              </span>
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">
                Tu Campeón y Rol
              </h2>
            </div>

            <ChampionPicker
              label="Mi Campeón"
              placeholder="Ej. Jinx, Ahri, Darius..."
              champions={champions}
              value={myChampion}
              onChange={onMyChampionChange}
            />

            <div>
              <span className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400">
                Rol en la partida
              </span>
              <div className="grid grid-cols-5 gap-1.5">
                {ROLES.map((item) => {
                  const Icon = item.icon;
                  const active = role === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => onRoleChange(item.id)}
                      className={`flex flex-col items-center justify-center gap-1 rounded-xl border px-2 py-2.5 text-xs font-semibold transition-all ${
                        active
                          ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-300 shadow-[0_0_12px_rgba(6,182,212,0.18)]"
                          : "border-[#1F2937] bg-[#0B0F19] text-slate-400 hover:border-slate-600 hover:text-slate-200"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      <span className="text-[11px]">{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Right: 5 Enemy Slots */}
          <div className="space-y-4 lg:col-span-7">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="flex h-6 w-6 items-center justify-center rounded-md bg-rose-500/15 text-xs font-bold text-rose-400">
                  2
                </span>
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">
                  Composición Enemiga (5 campeones)
                </h2>
              </div>

              <button
                type="button"
                onClick={onReset}
                className="inline-flex items-center gap-1 rounded-lg border border-[#1F2937] bg-[#0B0F19] px-2.5 py-1 text-xs font-medium text-slate-400 transition-colors hover:border-slate-600 hover:text-slate-200"
              >
                <RotateCcw className="h-3 w-3" />
                Limpiar
              </button>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {enemyTeam.map((enemyId, index) => (
                <ChampionPicker
                  key={index}
                  compact
                  label={ENEMY_SLOT_LABELS[index]}
                  placeholder="Seleccionar rival..."
                  champions={champions}
                  value={enemyId}
                  onChange={(id) => onEnemyChange(index, id)}
                  disabledIds={chosenEnemySet}
                />
              ))}

              {/* Analyze CTA sits cleanly in the 6th grid cell on xl or full width below */}
              <div className="flex items-end">
                <button
                  type="button"
                  disabled={!canAnalyze}
                  onClick={onAnalyze}
                  className="flex h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-sky-500 px-4 text-sm font-bold text-slate-950 shadow-lg shadow-cyan-500/20 transition-all hover:from-cyan-400 hover:to-sky-400 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {loading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Analizando...
                    </>
                  ) : (
                    <>
                      <Swords className="h-4 w-4" />
                      Analizar Build Óptima
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
