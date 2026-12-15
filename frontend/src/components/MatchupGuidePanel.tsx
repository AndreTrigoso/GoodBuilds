import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Compass,
  Crosshair,
  Eye,
  Flame,
  Scale,
  Shield,
  Swords,
  Trees,
} from "lucide-react";
import type {
  ChampionProfile,
  EarlyStance,
  JungleMatchupGuide,
  LaneMatchupGuide,
  MatchupGuide,
  Role,
  ScuttleVerdict,
} from "../types/api";

interface MatchupGuidePanelProps {
  myChampion: ChampionProfile;
  role: Role;
  guide: MatchupGuide;
}

function getStanceVisual(stance: EarlyStance): {
  emoji: string;
  label: string;
  badgeClass: string;
  icon: typeof Flame;
} {
  if (stance === "Agresivo") {
    return {
      emoji: "🔥",
      label: "Agresivo",
      badgeClass:
        "border-orange-500/45 bg-orange-500/15 text-orange-200 shadow-[0_0_20px_rgba(249,115,22,0.15)]",
      icon: Flame,
    };
  }
  if (stance === "Pasivo / Escalar") {
    return {
      emoji: "🛡️",
      label: "Pasivo / Escalar",
      badgeClass:
        "border-indigo-500/45 bg-indigo-500/15 text-indigo-200 shadow-[0_0_20px_rgba(99,102,241,0.15)]",
      icon: Shield,
    };
  }
  return {
    emoji: "⚖️",
    label: "Trades Cortos",
    badgeClass:
      "border-cyan-500/45 bg-cyan-500/15 text-cyan-200 shadow-[0_0_20px_rgba(6,182,212,0.15)]",
    icon: Scale,
  };
}

function getScuttleVisual(verdict: ScuttleVerdict): {
  badgeClass: string;
  label: string;
} {
  if (verdict === "Pelear 1v1") {
    return {
      label: "⚔️ Pelear 1v1 en Cangrejo",
      badgeClass: "border-emerald-500/45 bg-emerald-500/15 text-emerald-300",
    };
  }
  if (verdict === "Cross-Map (Evitar 1v1)") {
    return {
      label: "🧭 Cross-Map (Evitar 1v1)",
      badgeClass: "border-amber-500/45 bg-amber-500/15 text-amber-300",
    };
  }
  return {
    label: "⚖️ Depende de prioridad de líneas",
    badgeClass: "border-cyan-500/45 bg-cyan-500/15 text-cyan-300",
  };
}

function LaneGuideView({
  myChampion,
  role,
  guide,
}: {
  myChampion: ChampionProfile;
  role: Role;
  guide: LaneMatchupGuide;
}) {
  const stance = getStanceVisual(guide.early_stance);

  return (
    <div className="space-y-5">
      {/* Header: Matchup visual + Early Stance badge */}
      <div className="flex flex-col gap-4 border-b border-[#1F2937]/80 pb-4 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2.5">
            <img
              src={myChampion.icon_url}
              alt={myChampion.name}
              className="h-12 w-12 rounded-xl border border-cyan-500/50 object-cover shadow-md"
            />
            <div>
              <span className="block text-[10px] font-bold uppercase tracking-wider text-cyan-400">
                Tu Campeón · {role}
              </span>
              <span className="text-sm font-extrabold text-white">
                {myChampion.name}
              </span>
            </div>
          </div>

          <div className="flex h-8 w-8 items-center justify-center rounded-full border border-[#1F2937] bg-[#0B0F19]/90 text-xs font-black text-slate-400">
            VS
          </div>

          <div className="flex items-center gap-2.5">
            <img
              src={guide.lane_opponent.icon_url}
              alt={guide.lane_opponent.name}
              className="h-12 w-12 rounded-xl border border-rose-500/50 object-cover shadow-md"
            />
            <div>
              <span className="block text-[10px] font-bold uppercase tracking-wider text-rose-400">
                Rival de Línea
              </span>
              <span className="text-sm font-extrabold text-white">
                {guide.lane_opponent.name}
              </span>
            </div>
          </div>
        </div>

        {/* Prominent Early Stance Badge */}
        <div
          className={`inline-flex items-center gap-2.5 self-start rounded-xl border px-4 py-2.5 md:self-center ${stance.badgeClass}`}
        >
          <span className="text-lg leading-none" aria-hidden="true">
            {stance.emoji}
          </span>
          <div>
            <div className="text-[10px] font-bold uppercase tracking-wider opacity-80">
              Postura en Early (Niv. 1–6)
            </div>
            <div className="text-sm font-extrabold">{stance.label}</div>
          </div>
        </div>
      </div>

      {/* Stance Reason */}
      <p className="rounded-xl border border-[#1F2937]/80 bg-[#0B0F19]/75 px-4 py-3 text-sm leading-relaxed text-slate-200">
        {guide.stance_reason}
      </p>

      {/* Grid: Engage Window + Quick Wave/Level Tips */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Highlighted Engage / Trade Window Card */}
        <div className="rounded-xl border border-amber-500/35 bg-gradient-to-br from-amber-500/10 via-[#0B0F19]/85 to-[#0B0F19]/90 p-4 lg:col-span-6">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-amber-300">
              <Crosshair className="h-4 w-4 text-amber-400" />
              Ventana para Iniciar / Tradear
            </div>
            <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[11px] font-bold text-amber-200">
              <Clock className="h-3 w-3" />
              {guide.engage_window.cooldown_early}
            </span>
          </div>

          <div className="mb-2 rounded-lg border border-amber-500/25 bg-[#0B0F19]/80 px-3 py-2">
            <span className="block text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Habilidad clave de {guide.lane_opponent.name} a baitear / castigar
            </span>
            <span className="text-sm font-extrabold text-amber-200">
              {guide.engage_window.ability_name}
            </span>
          </div>

          <p className="text-xs leading-relaxed text-slate-200">
            {guide.engage_window.punish_action}
          </p>
        </div>

        {/* Key Lane Tips */}
        <div className="rounded-xl border border-[#1F2937]/80 bg-[#0B0F19]/75 p-4 lg:col-span-6">
          <div className="mb-3 flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-cyan-300">
            <Swords className="h-4 w-4 text-cyan-400" />
            Consejos de Oleada, Visión y Niveles Clave
          </div>
          <ul className="space-y-2.5">
            {guide.key_tips.map((tip, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-200"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                <span>{tip}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

function JungleGuideView({
  myChampion,
  guide,
}: {
  myChampion: ChampionProfile;
  guide: JungleMatchupGuide;
}) {
  const scuttle = getScuttleVisual(guide.scuttle_verdict);

  return (
    <div className="space-y-5">
      {/* Header: My Jungler vs Enemy Jungler + Scuttle Verdict */}
      <div className="flex flex-col gap-4 border-b border-[#1F2937]/80 pb-4 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2.5">
            <img
              src={myChampion.icon_url}
              alt={myChampion.name}
              className="h-12 w-12 rounded-xl border border-cyan-500/50 object-cover shadow-md"
            />
            <div>
              <span className="block text-[10px] font-bold uppercase tracking-wider text-cyan-400">
                Tu Jungla
              </span>
              <span className="text-sm font-extrabold text-white">
                {myChampion.name}
              </span>
            </div>
          </div>

          <div className="flex h-8 w-8 items-center justify-center rounded-full border border-[#1F2937] bg-[#0B0F19]/90 text-xs font-black text-slate-400">
            VS
          </div>

          <div className="flex items-center gap-2.5">
            <img
              src={guide.enemy_jungler.icon_url}
              alt={guide.enemy_jungler.name}
              className="h-12 w-12 rounded-xl border border-rose-500/50 object-cover shadow-md"
            />
            <div>
              <span className="block text-[10px] font-bold uppercase tracking-wider text-rose-400">
                Jungla Rival
              </span>
              <span className="text-sm font-extrabold text-white">
                {guide.enemy_jungler.name}
              </span>
            </div>
          </div>
        </div>

        <span
          className={`inline-flex items-center self-start rounded-xl border px-3.5 py-2 text-xs font-extrabold md:self-center ${scuttle.badgeClass}`}
        >
          {scuttle.label}
        </span>
      </div>

      {/* Optimal First Clear Pathing Flow Diagram */}
      <div className="rounded-xl border border-cyan-500/30 bg-[#0B0F19]/80 p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-cyan-300">
            <Trees className="h-4 w-4 text-cyan-400" />
            Pathing Óptimo — {guide.optimal_pathing}
          </div>
        </div>

        <div className="my-3 flex flex-wrap items-center gap-2">
          {guide.route_steps.map((step, idx) => (
            <div key={`${step}-${idx}`} className="flex items-center gap-2">
              <div className="flex items-center gap-1.5 rounded-lg border border-cyan-500/30 bg-[#111827]/90 px-3 py-1.5 text-xs font-bold text-slate-100 shadow-sm">
                <span className="flex h-4 w-4 items-center justify-center rounded bg-cyan-500/20 text-[10px] font-extrabold text-cyan-300">
                  {idx + 1}
                </span>
                <span>{step}</span>
              </div>
              {idx < guide.route_steps.length - 1 && (
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-cyan-500/70" />
              )}
            </div>
          ))}
        </div>

        <p className="text-xs leading-relaxed text-slate-300">
          {guide.pathing_reason}
        </p>
      </div>

      {/* Enemy Jungler Tracking + 1v1 Scuttle Macro */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="rounded-xl border border-amber-500/30 bg-[#0B0F19]/80 p-4 lg:col-span-7">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-amber-300">
              <Compass className="h-4 w-4 text-amber-400" />
              Tracking de {guide.enemy_jungler.name}
            </div>
            <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[11px] font-bold tabular-nums text-amber-200">
              <Clock className="h-3 w-3" />
              1.º Gank / Clear: {guide.enemy_first_gank_window}
            </span>
          </div>

          <p className="text-xs leading-relaxed text-slate-200">
            {guide.enemy_usual_start}
          </p>

          <div className="mt-3 flex items-start gap-2 rounded-lg border border-slate-700/80 bg-[#111827]/80 px-3 py-2 text-xs text-slate-300">
            <Eye className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
            <span>
              <strong className="text-cyan-300">Ward defensivo:</strong>{" "}
              {guide.defensive_ward_tip}
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-[#1F2937]/80 bg-[#0B0F19]/80 p-4 lg:col-span-5">
          <div className="mb-2 flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-emerald-300">
            <Swords className="h-4 w-4 text-emerald-400" />
            Duelo en Cangrejo y Macro Early
          </div>
          <p className="text-xs leading-relaxed text-slate-200">
            {guide.jungle_matchup_tip}
          </p>
        </div>
      </div>
    </div>
  );
}

export function MatchupGuidePanel({
  myChampion,
  role,
  guide,
}: MatchupGuidePanelProps) {
  return (
    <section className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h3 className="text-sm font-extrabold uppercase tracking-wider text-slate-100">
          {guide.mode === "jungle"
            ? "Plan de Jungla & Tracking del Rival"
            : "Guía Táctica de Fase de Líneas (Early Game)"}
        </h3>
        <span className="rounded-md border border-slate-700/80 bg-[#0B0F19]/80 px-2.5 py-0.5 text-[11px] font-semibold text-cyan-300">
          {guide.mode === "jungle" ? "Macro Jungla" : `Matchup ${role}`}
        </span>
      </div>

      {guide.mode === "jungle" ? (
        <JungleGuideView myChampion={myChampion} guide={guide} />
      ) : (
        <LaneGuideView myChampion={myChampion} role={role} guide={guide} />
      )}
    </section>
  );
}
