import { Eye, EyeOff, Radio, ShieldCheck, Swords, Trophy, WifiOff } from "lucide-react";

export type ActiveTab = "simulator" | "live" | "clash";

interface HeaderProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  patch: string | null;
  apiOnline: boolean | null;
  animatedBg: boolean;
  onToggleAnimatedBg: () => void;
  companionConnected: boolean;
}

export function Header({
  activeTab,
  onTabChange,
  patch,
  apiOnline,
  animatedBg,
  onToggleAnimatedBg,
  companionConnected,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-[#1F2937]/80 bg-[#0B0F19]/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        {/* Brand + Patch badge */}
        <div className="flex items-center justify-between gap-4 sm:justify-start">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-500/30 bg-gradient-to-br from-cyan-500/20 to-amber-500/10 shadow-[0_0_20px_rgba(6,182,212,0.18)]">
              <Swords className="h-5 w-5 text-cyan-400" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-extrabold tracking-tight text-white">
                  Good<span className="text-cyan-400">Builds</span>
                </h1>
                {patch ? (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-cyan-300">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                    Parche {patch}
                  </span>
                ) : apiOnline === false ? (
                  <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/30 bg-rose-500/10 px-2.5 py-0.5 text-xs font-medium text-rose-300">
                    <WifiOff className="h-3 w-3" />
                    API desconectada
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800/80 px-2.5 py-0.5 text-xs text-slate-400">
                    Sincronizando parche...
                  </span>
                )}
                {companionConnected && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
                    Companion Conectado
                  </span>
                )}
              </div>
              <p className="hidden text-xs text-slate-400 sm:block">
                Analítica situacional &amp; builds en tiempo real para League of Legends
              </p>
            </div>
          </div>

          {/* Mobile background toggle */}
          <button
            type="button"
            onClick={onToggleAnimatedBg}
            title={animatedBg ? "Desactivar fondo animado" : "Activar fondo animado"}
            aria-label={animatedBg ? "Desactivar fondo animado" : "Activar fondo animado"}
            aria-pressed={animatedBg}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#1F2937]/80 bg-[#111827]/80 text-slate-400 transition-colors hover:border-cyan-500/40 hover:text-cyan-300 sm:hidden"
          >
            {animatedBg ? <Eye className="h-4 w-4 text-cyan-400" /> : <EyeOff className="h-4 w-4" />}
          </button>
        </div>

        {/* Navigation Tabs + Desktop Background Toggle */}
        <div className="flex items-center gap-2.5">
          <nav
            aria-label="Modos de análisis"
            className="inline-flex w-full rounded-xl border border-[#1F2937]/80 bg-[#111827]/80 p-1 backdrop-blur-md sm:w-auto"
          >
            <button
              type="button"
              onClick={() => onTabChange("simulator")}
              className={`flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-all sm:flex-none ${
                activeTab === "simulator"
                  ? "bg-cyan-500/15 text-cyan-300 shadow-sm ring-1 ring-cyan-500/40"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`}
            >
              <ShieldCheck className="h-4 w-4" />
              <span>Simulador / Champ Select</span>
            </button>

            <button
              type="button"
              onClick={() => onTabChange("live")}
              className={`flex flex-1 items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition-all sm:flex-none ${
                activeTab === "live"
                  ? "bg-cyan-500/15 text-cyan-300 shadow-sm ring-1 ring-cyan-500/40"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`}
            >
              <Radio className="h-4 w-4" />
              <span>Modo En Vivo</span>
            </button>

            <button
              type="button"
              onClick={() => onTabChange("clash")}
              className={`flex flex-1 items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition-all sm:flex-none ${
                activeTab === "clash"
                  ? "bg-amber-500/15 text-amber-300 shadow-sm ring-1 ring-amber-500/40"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`}
            >
              <Trophy className="h-4 w-4" />
              <span>Clash Scout</span>
            </button>
          </nav>

          <button
            type="button"
            onClick={onToggleAnimatedBg}
            title={animatedBg ? "Fondo animado activado (clic para desactivar)" : "Fondo sólido (clic para activar animación)"}
            aria-label={animatedBg ? "Desactivar fondo animado" : "Activar fondo animado"}
            aria-pressed={animatedBg}
            className={`hidden h-10 w-10 items-center justify-center rounded-xl border backdrop-blur-md transition-all sm:inline-flex ${
              animatedBg
                ? "border-cyan-500/40 bg-cyan-500/10 text-cyan-300 hover:bg-cyan-500/20"
                : "border-[#1F2937]/80 bg-[#111827]/80 text-slate-400 hover:border-slate-600 hover:text-slate-200"
            }`}
          >
            {animatedBg ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
          </button>
        </div>
      </div>
    </header>
  );
}
