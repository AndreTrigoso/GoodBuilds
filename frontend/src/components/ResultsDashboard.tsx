import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Coins,
  Cpu,
  Footprints,
  Info,
  Shield,
  Sparkles,
  Swords,
  Trophy,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { BuildPhase, RecommendationResponse, RecommendedItem, SlotType } from "../types/api";

interface ResultsDashboardProps {
  result: RecommendationResponse;
}

const ARCHETYPE_LABELS: Record<string, string> = {
  marksman_ad: "Tirador AD",
  assassin_ad: "Asesino AD",
  bruiser_ad: "Luchador AD",
  mage_ap: "Mago AP",
  assassin_ap: "Asesino AP",
  bruiser_ap: "Luchador AP",
  tank: "Tanque",
  enchanter_support: "Soporte Encantador",
  engage_support: "Soporte de Iniciación",
};

const TAG_LABELS: Record<string, { label: string; className: string }> = {
  anti_heal: {
    label: "Cortacuras",
    className: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  },
  anti_tank: {
    label: "Anti-Tanque",
    className: "border-orange-500/30 bg-orange-500/10 text-orange-300",
  },
  anti_shield: {
    label: "Rompeescudos",
    className: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  },
  defensive_ad: {
    label: "Armadura",
    className: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  },
  defensive_ap: {
    label: "Res. Mágica",
    className: "border-violet-500/30 bg-violet-500/10 text-violet-300",
  },
  tenacity: {
    label: "Tenacidad / Limpieza",
    className: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  },
  burst_ap: {
    label: "Burst AP",
    className: "border-purple-500/30 bg-purple-500/10 text-purple-300",
  },
  dps_ad: {
    label: "DPS AD",
    className: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  },
  lethality: {
    label: "Letalidad",
    className: "border-red-500/30 bg-red-500/10 text-red-300",
  },
  bruiser: {
    label: "Luchador",
    className: "border-orange-500/30 bg-orange-500/10 text-orange-300",
  },
  tank: {
    label: "Tanque",
    className: "border-slate-500/30 bg-slate-500/15 text-slate-300",
  },
  support: {
    label: "Soporte",
    className: "border-teal-500/30 bg-teal-500/10 text-teal-300",
  },
};

function getSlotMeta(slot: SlotType): {
  label: string;
  badgeClass: string;
  borderClass: string;
} {
  if (slot === "boots") {
    return {
      label: "Botas",
      badgeClass: "border-sky-500/40 bg-sky-500/15 text-sky-300",
      borderClass: "border-sky-500/25 hover:border-sky-500/50",
    };
  }
  if (slot === "situational") {
    return {
      label: "Situacional",
      badgeClass: "border-amber-500/40 bg-amber-500/15 text-amber-300",
      borderClass: "border-amber-500/25 hover:border-amber-500/50",
    };
  }
  return {
    label: "Core",
    badgeClass: "border-cyan-500/40 bg-cyan-500/15 text-cyan-300",
    borderClass: "border-[#1F2937] hover:border-cyan-500/40",
  };
}

function getPhaseClass(phase: BuildPhase): string {
  switch (phase) {
    case "Early":
      return "border-emerald-500/35 bg-emerald-500/10 text-emerald-300";
    case "Core":
      return "border-cyan-500/35 bg-cyan-500/10 text-cyan-300";
    case "Mid Game":
      return "border-amber-500/35 bg-amber-500/10 text-amber-300";
    case "Late Game":
      return "border-purple-500/35 bg-purple-500/10 text-purple-300";
  }
}

function getBuildStepLabel(item: RecommendedItem, orderedBuild: RecommendedItem[]): {
  shortLabel: string;
  cardBadge: string;
} {
  if (item.slot_type === "boots") {
    return { shortLabel: "Botas", cardBadge: "Botas" };
  }
  let legendaryIndex = 0;
  for (const entry of orderedBuild) {
    if (entry.slot_type !== "boots") {
      legendaryIndex += 1;
    }
    if (entry.item_id === item.item_id && entry.buy_order === item.buy_order) {
      return { shortLabel: `${legendaryIndex}`, cardBadge: `#${legendaryIndex}` };
    }
  }
  return { shortLabel: `${item.buy_order}`, cardBadge: `#${item.buy_order}` };
}

function ItemCard({
  item,
  cardBadge,
}: {
  item: RecommendedItem;
  cardBadge: string;
}) {
  const slotMeta = getSlotMeta(item.slot_type);
  const phaseClass = getPhaseClass(item.phase);

  const cardBorder = item.live_adapted
    ? "border-amber-400/70 bg-gradient-to-r from-amber-500/10 via-[#0B0F19]/90 to-[#0B0F19]/90 shadow-[0_0_20px_rgba(245,158,11,0.14)]"
    : item.already_owned
      ? "border-emerald-500/40 bg-[#0B0F19]/75 opacity-90"
      : `bg-[#0B0F19]/90 ${slotMeta.borderClass}`;

  return (
    <article
      className={`group rounded-xl border p-3.5 transition-all ${cardBorder}`}
    >
      <div className="flex items-start gap-3.5">
        {/* Official Data Dragon Item Icon + Prominent Buy Order Badge */}
        <div className="relative shrink-0">
          <img
            src={item.icon_url}
            alt={item.name}
            className="h-14 w-14 rounded-xl border border-slate-700 bg-slate-900 object-cover shadow-md"
          />
          <span
            className={`absolute -left-2 -top-2 inline-flex min-w-[24px] items-center justify-center rounded-md border px-1.5 py-0.5 text-[10px] font-extrabold tabular-nums shadow ${
              item.slot_type === "boots"
                ? "border-sky-500/60 bg-sky-950 text-sky-200"
                : "border-cyan-500/60 bg-[#111827] text-cyan-300"
            }`}
          >
            {cardBadge}
          </span>
        </div>

        {/* Item Header + Explanation */}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-sm font-bold text-white">{item.name}</h4>
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide ${slotMeta.badgeClass}`}
              >
                {item.slot_type === "boots" && <Footprints className="h-3 w-3" />}
                {slotMeta.label}
              </span>
              <span
                className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold ${phaseClass}`}
              >
                {item.phase}
              </span>
              {item.already_owned && (
                <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/45 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-extrabold uppercase text-emerald-300">
                  <CheckCircle2 className="h-3 w-3" />
                  Comprado
                </span>
              )}
              {item.live_adapted && (
                <span className="inline-flex items-center gap-1 rounded-md border border-amber-400/60 bg-amber-500/20 px-2 py-0.5 text-[10px] font-extrabold uppercase text-amber-200">
                  <Zap className="h-3 w-3" />
                  Adaptado en Vivo
                </span>
              )}
            </div>

            <div className="flex items-center gap-2.5 text-xs tabular-nums">
              <span className="inline-flex items-center gap-1 font-semibold text-amber-300">
                <Coins className="h-3.5 w-3.5" />
                {item.gold.toLocaleString("es-ES")}
              </span>
              <span
                title="Puntuación situacional"
                className="rounded-md border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[11px] font-bold text-cyan-300"
              >
                {item.score.toFixed(1)} pts
              </span>
            </div>
          </div>

          {/* Item Auto-Tags */}
          {item.tags.length > 0 && (
            <div className="mt-1.5 flex flex-wrap gap-1">
              {item.tags.slice(0, 4).map((tag) => {
                const meta = TAG_LABELS[tag] ?? {
                  label: tag,
                  className: "border-slate-700 bg-slate-800 text-slate-300",
                };
                return (
                  <span
                    key={tag}
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${meta.className}`}
                  >
                    {meta.label}
                  </span>
                );
              })}
            </div>
          )}

          {/* Tactical Reason */}
          <p className="mt-2 text-xs leading-relaxed text-slate-300">
            {item.reason}
          </p>
        </div>
      </div>
    </article>
  );
}

export function ResultsDashboard({ result }: ResultsDashboardProps) {
  const { enemy_analysis: enemy, build: rawBuild, source, sample_size, avg_similarity } = result;
  const build = [...rawBuild].sort((a, b) => a.buy_order - b.buy_order);
  const totalGold = build.reduce((acc, item) => acc + item.gold, 0);

  const threatChartData = [
    {
      name: "Tanques",
      value: enemy.tank_count,
      color: "#F59E0B",
      detail: enemy.tanks.length ? enemy.tanks.join(", ") : "Ninguno",
    },
    {
      name: "Curación",
      value: enemy.heavy_heal_count,
      color: "#10B981",
      detail: enemy.healers.length ? enemy.healers.join(", ") : "Ninguno",
    },
    {
      name: "Escudos",
      value: enemy.shield_count,
      color: "#38BDF8",
      detail: enemy.shielders.length ? enemy.shielders.join(", ") : "Ninguno",
    },
    {
      name: "CC Duro",
      value: enemy.cc_count,
      color: "#A855F7",
      detail: enemy.cc_sources.length ? enemy.cc_sources.join(", ") : "Ninguno",
    },
  ];

  // Quick alert pills derived from EnemyCompAnalysis
  const alerts: Array<{ text: string; tone: "amber" | "emerald" | "violet" | "orange" | "cyan" }> = [];
  if (enemy.heavy_heal_count >= 2) {
    alerts.push({
      text: `⚠️ Curación Alta (${enemy.heavy_heal_count}) — Priorizar Cortacuras`,
      tone: "emerald",
    });
  }
  if (enemy.tank_count >= 2) {
    alerts.push({
      text: `🛡️ ${enemy.tank_count}+ Tanques — Penetración % / % Vida`,
      tone: "amber",
    });
  }
  if (enemy.cc_count >= 3) {
    alerts.push({
      text: `⚡ Alto CC Duro (${enemy.cc_count}) — Tenacidad / Fajín`,
      tone: "violet",
    });
  }
  if (enemy.ap_damage_pct > 65) {
    alerts.push({
      text: `🔮 Daño AP Dominante (${enemy.ap_damage_pct.toFixed(0)}%) — Res. Mágica`,
      tone: "violet",
    });
  }
  if (enemy.ad_damage_pct > 65) {
    alerts.push({
      text: `⚔️ Daño AD Dominante (${enemy.ad_damage_pct.toFixed(0)}%) — Armadura`,
      tone: "orange",
    });
  }
  if (enemy.shield_count >= 2) {
    alerts.push({
      text: `🫧 Escudos Elevados (${enemy.shield_count} fuentes)`,
      tone: "cyan",
    });
  }

  const alertStyles: Record<string, string> = {
    emerald: "border-emerald-500/35 bg-emerald-500/10 text-emerald-300",
    amber: "border-amber-500/35 bg-amber-500/10 text-amber-300",
    violet: "border-violet-500/35 bg-violet-500/10 text-violet-300",
    orange: "border-orange-500/35 bg-orange-500/10 text-orange-300",
    cyan: "border-cyan-500/35 bg-cyan-500/10 text-cyan-300",
  };

  return (
    <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* LEFT COLUMN: Enemy Threat Profile */}
      <div className="space-y-5 lg:col-span-5">
        <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-rose-400" />
              <h3 className="text-sm font-bold uppercase tracking-wider text-slate-100">
                Perfil de Amenaza Enemiga
              </h3>
            </div>
            <span className="rounded-md border border-slate-700 bg-[#0B0F19] px-2 py-0.5 text-[11px] font-semibold text-slate-300">
              CC: {enemy.cc_level}
            </span>
          </div>

          {/* Enemy Portraits with Damage Type pills */}
          <div className="mb-4 grid grid-cols-5 gap-2">
            {enemy.enemy_profiles.map((champ) => (
              <div
                key={champ.id}
                className="flex flex-col items-center rounded-xl border border-[#1F2937] bg-[#0B0F19] p-1.5 text-center"
              >
                <img
                  src={champ.icon_url}
                  alt={champ.name}
                  className="h-10 w-10 rounded-lg border border-slate-700 object-cover"
                />
                <span className="mt-1 w-full truncate text-[11px] font-medium text-slate-200">
                  {champ.name}
                </span>
                <span
                  className={`mt-0.5 rounded px-1.5 py-0.2 text-[9px] font-bold uppercase ${
                    champ.damage_type === "AD"
                      ? "bg-orange-500/20 text-orange-300"
                      : champ.damage_type === "AP"
                        ? "bg-violet-500/20 text-violet-300"
                        : "bg-cyan-500/20 text-cyan-300"
                  }`}
                >
                  {champ.damage_type}
                </span>
              </div>
            ))}
          </div>

          {/* AD vs AP Horizontal Split Bar */}
          <div className="mb-5 rounded-xl border border-[#1F2937] bg-[#0B0F19] p-3.5">
            <div className="mb-2 flex items-center justify-between text-xs font-bold tabular-nums">
              <span className="flex items-center gap-1.5 text-orange-400">
                <Swords className="h-3.5 w-3.5" />
                Daño Físico (AD): {enemy.ad_damage_pct.toFixed(1)}%
              </span>
              <span className="flex items-center gap-1.5 text-violet-400">
                <Zap className="h-3.5 w-3.5" />
                Daño Mágico (AP): {enemy.ap_damage_pct.toFixed(1)}%
              </span>
            </div>

            <div className="flex h-3.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                style={{ width: `${enemy.ad_damage_pct}%` }}
                className="h-full bg-gradient-to-r from-orange-600 to-orange-400 transition-all duration-500"
              />
              <div
                style={{ width: `${enemy.ap_damage_pct}%` }}
                className="h-full bg-gradient-to-r from-violet-500 to-indigo-400 transition-all duration-500"
              />
            </div>
          </div>

          {/* Recharts Horizontal BarChart for Threat Dimensions */}
          <div className="mb-4 rounded-xl border border-[#1F2937] bg-[#0B0F19] p-3.5">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-300">
                Intensidad de Amenazas (0–5 campeones)
              </span>
              <span className="text-[11px] text-slate-500">Escala de composición</span>
            </div>
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={threatChartData}
                  layout="vertical"
                  margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                >
                  <CartesianGrid
                    stroke="#1F2937"
                    strokeDasharray="3 3"
                    horizontal={false}
                  />
                  <XAxis
                    type="number"
                    domain={[0, 5]}
                    ticks={[0, 1, 2, 3, 4, 5]}
                    tick={{ fill: "#94A3B8", fontSize: 11 }}
                    axisLine={{ stroke: "#1F2937" }}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={68}
                    tick={{ fill: "#E2E8F0", fontSize: 12, fontWeight: 600 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    cursor={{ fill: "rgba(31, 41, 55, 0.45)" }}
                    contentStyle={{
                      backgroundColor: "#111827",
                      borderColor: "#374151",
                      borderRadius: "0.75rem",
                      fontSize: "12px",
                      color: "#F8FAFC",
                    }}
                    formatter={(value: number, _name: string, item: { payload?: { detail?: string } }) => [
                      `${value}/5 (${item.payload?.detail ?? ""})`,
                      "Fuentes",
                    ]}
                  />
                  <Bar dataKey="value" radius={[0, 6, 6, 0]} barSize={18}>
                    {threatChartData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Quick Alert Tags */}
          {alerts.length > 0 && (
            <div className="mb-4 space-y-2">
              <span className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                Alertas Rápidas
              </span>
              <div className="flex flex-wrap gap-2">
                {alerts.map((alert) => (
                  <span
                    key={alert.text}
                    className={`inline-flex items-center rounded-lg border px-2.5 py-1 text-xs font-semibold ${alertStyles[alert.tone]}`}
                  >
                    {alert.text}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Tactical Notes */}
          {result.tactical_notes.length > 0 && (
            <div className="rounded-xl border border-cyan-500/25 bg-cyan-500/5 p-3.5">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-cyan-300">
                <Info className="h-3.5 w-3.5" />
                Notas Tácticas de la Partida
              </div>
              <ul className="space-y-1.5 text-xs leading-relaxed text-slate-300">
                {result.tactical_notes.map((note, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>

      {/* RIGHT COLUMN: Recommended 6-Item Build + Explanations */}
      <div className="lg:col-span-7">
        <div className="rounded-2xl border border-[#1F2937]/80 bg-[#111827]/80 p-5 backdrop-blur-md">
          {/* Header: My Champion + Data Source Badge */}
          <div className="mb-4 flex flex-col gap-3 border-b border-[#1F2937] pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-3">
              <img
                src={result.my_champion.icon_url}
                alt={result.my_champion.name}
                className="h-12 w-12 rounded-xl border border-cyan-500/40 object-cover shadow-md"
              />
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-extrabold text-white">
                    Build Óptima para {result.my_champion.name}
                  </h3>
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs font-bold text-cyan-300">
                    {result.role}
                  </span>
                </div>
                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                  <span>
                    {ARCHETYPE_LABELS[result.archetype] ?? result.archetype}
                  </span>
                  <span>·</span>
                  <span className="inline-flex items-center gap-1 font-medium text-amber-300 tabular-nums">
                    <Coins className="h-3 w-3" />
                    {totalGold.toLocaleString("es-ES")} oro total
                  </span>
                </div>
              </div>
            </div>

            {/* Source Badge: Challenger Gold vs Situational Cyan */}
            {source === "challenger_data" ? (
              <div className="inline-flex items-center gap-2 self-start rounded-xl border border-amber-500/45 bg-amber-500/15 px-3 py-2 text-xs font-bold text-amber-300 shadow-[0_0_20px_rgba(245,158,11,0.14)] sm:self-center">
                <Trophy className="h-4 w-4 shrink-0 text-amber-400" />
                <div>
                  <div>Basado en {sample_size} partidas de Challenger</div>
                  {avg_similarity !== null && (
                    <div className="text-[10px] font-medium text-amber-200/80">
                      Similitud promedio {(avg_similarity * 100).toFixed(0)}%
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="inline-flex items-center gap-2 self-start rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs font-bold text-cyan-300 sm:self-center">
                <Cpu className="h-4 w-4 shrink-0 text-cyan-400" />
                <span>Motor Situacional Data Dragon</span>
              </div>
            )}
          </div>

          {/* Dynamic Live Adaptation Alerts Bar (when Companion sends live_state) */}
          {((result.live_alerts && result.live_alerts.length > 0) ||
            (result.game_time !== null && result.game_time !== undefined)) && (
            <div className="mb-4 rounded-xl border border-amber-500/45 bg-gradient-to-r from-amber-500/15 via-rose-500/10 to-[#0B0F19]/90 p-3.5">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-amber-300">
                  <Zap className="h-3.5 w-3.5 text-amber-400" />
                  Adaptación Dinámica en Vivo
                </span>
                {result.game_time !== null && result.game_time !== undefined && (
                  <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/35 bg-[#0B0F19]/80 px-2 py-0.5 text-[11px] font-bold tabular-nums text-amber-200">
                    <Clock className="h-3 w-3" />
                    Min {Math.floor(result.game_time / 60)}:
                    {(result.game_time % 60).toString().padStart(2, "0")}
                  </span>
                )}
              </div>
              {result.live_alerts && result.live_alerts.length > 0 ? (
                <ul className="space-y-1.5 text-xs font-medium text-amber-100">
                  {result.live_alerts.map((alert, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                      <span>{alert}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-300">
                  Partida en vivo sincronizada: tus ítems comprados están marcados y monitoreando amenazas del equipo rival.
                </p>
              )}
            </div>
          )}

          {/* Compact Buy Path Sequence Strip */}
          {build.length > 0 && (
            <div className="mb-4 rounded-xl border border-[#1F2937] bg-[#0B0F19]/90 p-3">
              <div className="mb-2 flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-slate-400">
                <span>Ruta de Compra Recomendada</span>
                <span className="text-cyan-400">1.º → Botas → 2.º → 3.º → 4.º → 5.º</span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                {build.map((item, idx) => {
                  const { shortLabel } = getBuildStepLabel(item, build);
                  return (
                    <div key={`path-${item.item_id}-${idx}`} className="flex items-center gap-1.5 sm:gap-2">
                      <div
                        title={`${shortLabel} · ${item.name} (${item.phase})`}
                        className="flex flex-col items-center gap-1"
                      >
                        <div className="relative">
                          <img
                            src={item.icon_url}
                            alt={item.name}
                            className={`h-10 w-10 rounded-lg border object-cover ${
                              item.slot_type === "boots"
                                ? "border-sky-500/50"
                                : "border-slate-700"
                            }`}
                          />
                        </div>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-extrabold leading-none ${
                            item.slot_type === "boots"
                              ? "bg-sky-500/20 text-sky-300"
                              : "bg-slate-800 text-cyan-300"
                          }`}
                        >
                          {shortLabel}
                        </span>
                      </div>
                      {idx < build.length - 1 && (
                        <ArrowRight className="mb-4 h-3.5 w-3.5 shrink-0 text-slate-600" />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* 6 Ordered Item Cards */}
          {build.length === 0 ? (
            <div className="flex items-center gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
              <AlertTriangle className="h-4 w-4" />
              No se encontraron ítems compatibles para esta combinación.
            </div>
          ) : (
            <div className="space-y-3">
              {build.map((item, idx) => {
                const { cardBadge } = getBuildStepLabel(item, build);
                return (
                  <ItemCard
                    key={`${item.item_id}-${idx}`}
                    item={item}
                    cardBadge={cardBadge}
                  />
                );
              })}
            </div>
          )}

          {/* Footer metadata */}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#1F2937] pt-3 text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1">
              <Sparkles className="h-3 w-3 text-cyan-400" />
              Íconos y estadísticas sincronizadas con Data Dragon Parche {result.patch}
            </span>
            <span>Ruta de compra: 1.º → Botas → 2.º → 3.º → 4.º → 5.º</span>
          </div>
        </div>
      </div>
    </section>
  );
}
