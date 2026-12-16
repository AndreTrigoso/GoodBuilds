"""Pydantic v2 schemas for GoodBuilds API and internal domain objects."""

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, field_validator

Role = Literal["TOP", "JUNGLE", "MID", "ADC", "SUPPORT"]
DamageType = Literal["AD", "AP", "MIXED"]
CCLevel = Literal["LOW", "MEDIUM", "HIGH"]
SlotType = Literal["core", "boots", "situational"]
BuildPhase = Literal["Early", "Core", "Mid Game", "Late Game"]
EarlyStance = Literal["Agresivo", "Controlado (Trades Cortos)", "Pasivo / Escalar"]
ScuttleVerdict = Literal["Pelear 1v1", "Cross-Map (Evitar 1v1)", "Depende de prioridad de líneas"]


class ChampionSummary(BaseModel):
    """Lightweight champion DTO for frontend selectors."""

    id: str = Field(..., description="Canonical Data Dragon champion ID (e.g. LeeSin)")
    name: str = Field(..., description="Localized champion display name")
    title: str = Field(default="", description="Localized champion title")
    tags: list[str] = Field(default_factory=list)
    icon_url: str = Field(..., description="Official Data Dragon square icon URL")


class ChampionProfile(BaseModel):
    """Threat and gameplay profile of a champion."""

    id: str
    name: str
    icon_url: str = ""
    tags: list[str] = Field(default_factory=list)
    damage_type: DamageType
    is_tank: bool = False
    has_heavy_heal: bool = False
    has_heavy_cc: bool = False
    has_shields: bool = False


class TaggedItem(BaseModel):
    """Normalized Summoner's Rift item with auto-generated situational tags."""

    item_id: str
    name: str
    en_name: str = ""
    description: str = ""
    icon_url: str
    gold: int
    is_boots: bool = False
    stats: dict[str, float] = Field(default_factory=dict)
    parsed_stats: dict[str, float] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    raw_tags: list[str] = Field(default_factory=list)


class EnemyCompAnalysis(BaseModel):
    """Aggregated threat breakdown of the 5-champion enemy composition."""

    ad_damage_pct: float = Field(..., ge=0.0, le=100.0)
    ap_damage_pct: float = Field(..., ge=0.0, le=100.0)
    tank_count: int = Field(..., ge=0, le=5)
    heavy_heal_count: int = Field(..., ge=0, le=5)
    shield_count: int = Field(..., ge=0, le=5)
    cc_count: int = Field(..., ge=0, le=5)
    cc_level: CCLevel
    tanks: list[str] = Field(default_factory=list)
    healers: list[str] = Field(default_factory=list)
    shielders: list[str] = Field(default_factory=list)
    cc_sources: list[str] = Field(default_factory=list)
    threat_summary: list[str] = Field(default_factory=list)
    enemy_profiles: list[ChampionProfile] = Field(default_factory=list)


class RecommendedItem(BaseModel):
    """A single recommended item with buy order, game phase, score, and Spanish explanation."""

    item_id: str
    name: str
    icon_url: str
    gold: int
    slot_type: SlotType
    buy_order: int = Field(default=1, ge=1, le=6)
    phase: BuildPhase = "Core"
    score: float
    tags: list[str] = Field(default_factory=list)
    reason: str
    already_owned: bool = False
    live_adapted: bool = False


class LiveEnemyPlayer(BaseModel):
    """Real-time enemy stats and bought items from Companion Live Client Data API."""

    champion: str
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    level: int = 1
    items: list[str] = Field(default_factory=list)


class LiveState(BaseModel):
    """Real-time active game state sent by GoodBuilds Companion."""

    game_time: int = 0
    my_items: list[str] = Field(default_factory=list)
    enemies_live: list[LiveEnemyPlayer] = Field(default_factory=list)


class RecommendationRequest(BaseModel):
    """Input payload for POST /api/recommend."""

    my_champion: str = Field(..., min_length=1, description="User's champion ID or name")
    role: Role
    enemy_team: list[str] = Field(
        ...,
        min_length=5,
        max_length=5,
        description="Exactly 5 enemy champion IDs or names",
    )
    live_state: LiveState | None = None

    @field_validator("my_champion")
    @classmethod
    def strip_champion(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("my_champion no puede estar vacío")
        return cleaned

    @field_validator("enemy_team")
    @classmethod
    def validate_enemy_team(cls, value: list[str]) -> list[str]:
        cleaned = [champ.strip() for champ in value if champ.strip()]
        if len(cleaned) != 5:
            raise ValueError("enemy_team debe contener exactamente 5 campeones válidos")
        return cleaned


RecommendationSource = Literal["challenger_data", "situational_engine"]


class MatchupOpponent(BaseModel):
    """Direct lane or jungle opponent summary."""

    id: str
    name: str
    icon_url: str = ""


class EngageWindow(BaseModel):
    """Key enemy cooldown to bait and punish during laning phase."""

    ability_name: str
    cooldown_early: str
    punish_action: str


class LaneMatchupGuide(BaseModel):
    """Laning phase tactical guide for TOP, MID, ADC, and SUPPORT."""

    mode: Literal["lane"] = "lane"
    lane_opponent: MatchupOpponent
    early_stance: EarlyStance
    stance_reason: str
    engage_window: EngageWindow
    key_tips: list[str] = Field(default_factory=list)


class JungleMatchupGuide(BaseModel):
    """Early clear pathing and enemy jungle tracking guide for JUNGLE."""

    mode: Literal["jungle"] = "jungle"
    enemy_jungler: MatchupOpponent
    optimal_pathing: str
    route_steps: list[str] = Field(default_factory=list)
    pathing_reason: str
    enemy_usual_start: str
    enemy_first_gank_window: str
    defensive_ward_tip: str
    scuttle_verdict: ScuttleVerdict
    jungle_matchup_tip: str


MatchupGuide = Annotated[
    Union[LaneMatchupGuide, JungleMatchupGuide],
    Field(discriminator="mode"),
]


class RecommendationResponse(BaseModel):
    """Output payload for POST /api/recommend."""

    patch: str
    my_champion: ChampionProfile
    role: Role
    archetype: str
    source: RecommendationSource = "situational_engine"
    sample_size: int = 0
    avg_similarity: float | None = None
    enemy_analysis: EnemyCompAnalysis
    build: list[RecommendedItem]
    tactical_notes: list[str] = Field(default_factory=list)
    live_alerts: list[str] = Field(default_factory=list)
    game_time: int | None = None
    matchup_guide: MatchupGuide | None = None


# --- Clash Scout & Real-Time Draft Schemas ---


class ScoutRank(BaseModel):
    tier: str = "UNRANKED"
    division: str = ""
    lp: int = 0
    wins: int = 0
    losses: int = 0


class ScoutRecentChamp(BaseModel):
    champion: str
    games: int = 0
    wins: int = 0
    winrate: float = 0.0


class ScoutMastery(BaseModel):
    champion: str
    points: int = 0
    level: int = 0
    last_played_days_ago: int | None = None
    last_played_date: str | None = None


class ClashPlayerProfile(BaseModel):
    riot_id: str
    role: Role | None = None
    rank: ScoutRank | None = None
    recent_champs: list[ScoutRecentChamp] = Field(default_factory=list)
    masteries: list[ScoutMastery] = Field(default_factory=list)
    error: str | None = None


class DraftPickEntry(BaseModel):
    champion: str
    role: Role | None = None


class DraftState(BaseModel):
    ally_bans: list[str] = Field(default_factory=list)
    enemy_bans: list[str] = Field(default_factory=list)
    ally_picks: list[DraftPickEntry] = Field(default_factory=list)
    enemy_picks: list[DraftPickEntry] = Field(default_factory=list)
    my_champion: str | None = None
    my_role: Role | None = None


class ClashAnalyzeRequest(BaseModel):
    allies: list[ClashPlayerProfile] = Field(default_factory=list)
    enemies: list[ClashPlayerProfile] = Field(default_factory=list)
    draft_state: DraftState | None = None


class ClashBanRecommendation(BaseModel):
    champion_id: str
    champion_name: str
    icon_url: str
    target_player: str
    priority_score: float
    reason: str


class ClashPickOption(BaseModel):
    champion_id: str
    champion_name: str
    icon_url: str
    comfort_score: float
    matchup_score: float
    comp_score: float
    total_score: float
    reason: str


class ClashRolePickRecommendation(BaseModel):
    role: Role
    player_riot_id: str
    options: list[ClashPickOption] = Field(default_factory=list)


class ClashAnalyzeResponse(BaseModel):
    patch: str
    is_demo: bool = False
    allies: list[ClashPlayerProfile] = Field(default_factory=list)
    enemies: list[ClashPlayerProfile] = Field(default_factory=list)
    draft_state: DraftState = Field(default_factory=DraftState)
    recommended_bans: list[ClashBanRecommendation] = Field(default_factory=list)
    recommended_picks: list[ClashRolePickRecommendation] = Field(default_factory=list)
    comp_notes: list[str] = Field(default_factory=list)


class LiveParticipant(BaseModel):
    """Participant entry returned by the Live Game Mode endpoint."""

    riot_id: str
    champion_id: str
    champion_name: str
    icon_url: str
    team_id: int
    is_target_player: bool = False


class LiveGameResponse(BaseModel):
    """Output payload for GET /api/live/{platform}/{game_name}/{tag_line}."""

    is_demo: bool = False
    platform: str
    game_id: str
    game_mode: str = "CLASSIC"
    game_length_seconds: int = 0
    player_riot_id: str
    ally_team: list[LiveParticipant]
    enemy_team: list[LiveParticipant]
    recommendation: RecommendationResponse


class PresetScenario(BaseModel):
    """One-click preset scenario returned by GET /api/presets."""

    id: str
    title: str
    description: str
    my_champion: str
    role: Role
    enemy_team: list[str]


class HealthResponse(BaseModel):
    """Service health response for GET /api/health."""

    status: Literal["ok", "degraded"]
    version: str
    ddragon_patch: str | None = None
    redis_status: str
    database_status: str
