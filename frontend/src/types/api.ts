export type Role = "TOP" | "JUNGLE" | "MID" | "ADC" | "SUPPORT";
export type DamageType = "AD" | "AP" | "MIXED";
export type CCLevel = "LOW" | "MEDIUM" | "HIGH";
export type SlotType = "core" | "boots" | "situational";
export type BuildPhase = "Early" | "Core" | "Mid Game" | "Late Game";
export type EarlyStance = "Agresivo" | "Controlado (Trades Cortos)" | "Pasivo / Escalar";
export type ScuttleVerdict =
  | "Pelear 1v1"
  | "Cross-Map (Evitar 1v1)"
  | "Depende de prioridad de líneas";
export type RecommendationSource = "challenger_data" | "situational_engine";
export type PlatformId = "la2" | "la1" | "na1" | "euw1" | "kr" | "br1";

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  ddragon_patch: string | null;
  redis_status: string;
  database_status: string;
}

export interface ChampionSummary {
  id: string;
  name: string;
  title: string;
  tags: string[];
  icon_url: string;
}

export interface ChampionProfile {
  id: string;
  name: string;
  icon_url: string;
  tags: string[];
  damage_type: DamageType;
  is_tank: boolean;
  has_heavy_heal: boolean;
  has_heavy_cc: boolean;
  has_shields: boolean;
}

export interface EnemyCompAnalysis {
  ad_damage_pct: number;
  ap_damage_pct: number;
  tank_count: number;
  heavy_heal_count: number;
  shield_count: number;
  cc_count: number;
  cc_level: CCLevel;
  tanks: string[];
  healers: string[];
  shielders: string[];
  cc_sources: string[];
  threat_summary: string[];
  enemy_profiles: ChampionProfile[];
}

export interface RecommendedItem {
  item_id: string;
  name: string;
  icon_url: string;
  gold: number;
  slot_type: SlotType;
  buy_order: number;
  phase: BuildPhase;
  score: number;
  tags: string[];
  reason: string;
  already_owned?: boolean;
  live_adapted?: boolean;
}

export interface LiveEnemyPlayer {
  champion: string;
  kills: number;
  deaths: number;
  assists: number;
  level: number;
  items: string[];
}

export interface LiveState {
  game_time: number;
  my_items: string[];
  enemies_live: LiveEnemyPlayer[];
}

export interface RecommendationRequest {
  my_champion: string;
  role: Role;
  enemy_team: [string, string, string, string, string];
  live_state?: LiveState | null;
}

export interface MatchupOpponent {
  id: string;
  name: string;
  icon_url: string;
}

export interface EngageWindow {
  ability_name: string;
  cooldown_early: string;
  punish_action: string;
}

export interface LaneMatchupGuide {
  mode: "lane";
  lane_opponent: MatchupOpponent;
  early_stance: EarlyStance;
  stance_reason: string;
  engage_window: EngageWindow;
  key_tips: string[];
}

export interface JungleMatchupGuide {
  mode: "jungle";
  enemy_jungler: MatchupOpponent;
  optimal_pathing: string;
  route_steps: string[];
  pathing_reason: string;
  enemy_usual_start: string;
  enemy_first_gank_window: string;
  defensive_ward_tip: string;
  scuttle_verdict: ScuttleVerdict;
  jungle_matchup_tip: string;
}

export type MatchupGuide = LaneMatchupGuide | JungleMatchupGuide;

export interface RecommendationResponse {
  patch: string;
  my_champion: ChampionProfile;
  role: Role;
  archetype: string;
  source: RecommendationSource;
  sample_size: number;
  avg_similarity: number | null;
  enemy_analysis: EnemyCompAnalysis;
  build: RecommendedItem[];
  tactical_notes: string[];
  live_alerts?: string[];
  game_time?: number | null;
  matchup_guide?: MatchupGuide | null;
}

// --- Clash Scout & Draft Types ---

export interface ScoutRank {
  tier: string;
  division: string;
  lp: number;
  wins: number;
  losses: number;
}

export interface ScoutRecentChamp {
  champion: string;
  games: number;
  wins: number;
  winrate: number;
}

export interface ScoutMastery {
  champion: string;
  points: number;
  level: number;
  last_played_days_ago: number | null;
  last_played_date: string | null;
}

export interface ClashPlayerProfile {
  riot_id: string;
  role?: Role | null;
  rank?: ScoutRank | null;
  recent_champs: ScoutRecentChamp[];
  masteries: ScoutMastery[];
  error?: string | null;
}

export interface DraftPickEntry {
  champion: string;
  role?: Role | null;
}

export interface DraftState {
  ally_bans: string[];
  enemy_bans: string[];
  ally_picks: DraftPickEntry[];
  enemy_picks: DraftPickEntry[];
  my_champion?: string | null;
  my_role?: Role | null;
}

export interface ClashAnalyzeRequest {
  allies?: ClashPlayerProfile[];
  enemies?: ClashPlayerProfile[];
  draft_state?: DraftState | null;
}

export interface ClashBanRecommendation {
  champion_id: string;
  champion_name: string;
  icon_url: string;
  target_player: string;
  priority_score: number;
  reason: string;
}

export interface ClashPickOption {
  champion_id: string;
  champion_name: string;
  icon_url: string;
  comfort_score: number;
  matchup_score: number;
  comp_score: number;
  total_score: number;
  reason: string;
}

export interface ClashRolePickRecommendation {
  role: Role;
  player_riot_id: string;
  options: ClashPickOption[];
}

export interface ClashAnalyzeResponse {
  patch: string;
  is_demo: boolean;
  allies: ClashPlayerProfile[];
  enemies: ClashPlayerProfile[];
  draft_state: DraftState;
  recommended_bans: ClashBanRecommendation[];
  recommended_picks: ClashRolePickRecommendation[];
  comp_notes: string[];
}

export interface PresetScenario {
  id: string;
  title: string;
  description: string;
  my_champion: string;
  role: Role;
  enemy_team: [string, string, string, string, string];
}

export interface LiveParticipant {
  riot_id: string;
  champion_id: string;
  champion_name: string;
  icon_url: string;
  team_id: number;
  is_target_player: boolean;
}

export interface LiveGameResponse {
  is_demo: boolean;
  platform: string;
  game_id: string;
  game_mode: string;
  game_length_seconds: number;
  player_riot_id: string;
  ally_team: LiveParticipant[];
  enemy_team: LiveParticipant[];
  recommendation: RecommendationResponse;
}
