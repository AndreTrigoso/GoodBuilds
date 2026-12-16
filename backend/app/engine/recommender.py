"""Deterministic, transparent situational League of Legends build recommendation engine."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
import math
from typing import Any

from app.schemas.models import (
    BuildPhase,
    CCLevel,
    ChampionProfile,
    EnemyCompAnalysis,
    LiveState,
    RecommendationResponse,
    RecommendationSource,
    RecommendedItem,
    Role,
    SlotType,
    TaggedItem,
)
from app.services.ddragon import normalize_key
from app.services.matchup_engine import build_matchup_guide

# Mutually exclusive item groups in League of Legends (cannot buy two from the same group)
EXCLUSIVE_GROUPS: dict[str, set[str]] = {
    "armor_pen_pct": {"3036", "3033", "6694", "3071", "3302"},  # LDR, Mortal, Serylda, Cleaver, Terminus
    "magic_pen_pct": {"3135", "3137", "8010"},  # Void Staff, Cryptbloom, Bloodletter's
    "lifeline": {"3156", "3053", "6673", "3040"},  # Maw, Sterak, Shieldbow, Seraph
    "anti_heal": {"3033", "3165", "6609", "3075"},  # Mortal, Morello, Chempunk, Thornmail
    "hydra": {"3074", "3748", "6698", "6699"},  # Ravenous, Titanic, Profane, Stridebreaker
    "immolate": {"3068", "6664"},  # Sunfire Aegis, Hollow Radiance
}

# Preferred boot item IDs (canonical Riot Data Dragon IDs)
BOOT_MERCURY_TREADS = "3111"
BOOT_PLATED_STEELCAPS = "3047"
BOOT_BERSERKERS = "3006"
BOOT_SORCERERS = "3020"
BOOT_IONIAN = "3158"
BOOT_SWIFTNESS = "3009"

# 800g early anti-heal component names in Spanish by archetype
ANTI_HEAL_COMPONENT_BY_ARCHETYPE: dict[str, str] = {
    "marksman_ad": "Llamado del Verdugo (800 oro)",
    "assassin_ad": "Llamado del Verdugo (800 oro)",
    "bruiser_ad": "Llamado del Verdugo o Cota de Zarzas (800 oro)",
    "mage_ap": "Orbe del Olvido (800 oro)",
    "assassin_ap": "Orbe del Olvido (800 oro)",
    "bruiser_ap": "Orbe del Olvido (800 oro)",
    "enchanter_support": "Orbe del Olvido (800 oro)",
    "tank": "Cota de Zarzas (800 oro)",
    "engage_support": "Cota de Zarzas (800 oro)",
}

# Canonical core preference boosts so builds prioritize iconic class staples when present
ARCHETYPE_CORE_STAPLES: dict[str, set[str]] = {
    "marksman_ad": {"3031", "6672", "3046", "6676", "3094", "3087", "3153", "3072", "3508", "3032"},
    "assassin_ad": {"3142", "6697", "6701", "6698", "3814", "6696", "6692", "6695"},
    "bruiser_ad": {"3078", "6610", "6692", "3071", "6631", "3053", "6333", "3161", "3153", "3748"},
    "mage_ap": {"6655", "3089", "4645", "4646", "6653", "3040", "3157", "4628", "6657"},
    "assassin_ap": {"4646", "4645", "3089", "3100", "3157", "3152", "3115", "6655"},
    "bruiser_ap": {"4633", "6653", "3116", "4629", "3157", "3152", "3089", "3027"},
    "tank": {"3068", "6664", "3084", "6665", "3110", "3143", "3065", "2504", "3075", "3742"},
    "enchanter_support": {"6617", "3107", "3504", "6616", "2065", "3222", "6620", "6621"},
    "engage_support": {"3190", "3109", "3050", "2502", "3075", "3110", "3143", "3742"},
}

# Build-path ordering sets (First-item power spikes vs Late-game / % pen scaling items)
FIRST_ITEM_SPIKE_IDS: set[str] = {
    # Mages (Lost Chapter / Mana / RoA)
    "6655", "6653", "3027", "3040", "2503", "3118", "4628", "6657",
    # Marksmen
    "6672", "3032", "3508", "3153", "3087", "6676",
    # Bruisers (Sheen / Tiamat / Eclipse / Sundered Sky)
    "3078", "6692", "6610", "3074", "3748", "6631", "3071",
    # Assassins
    "3142", "6697", "6701", "6698", "4646", "3152", "3100", "3115",
    # Tanks & Supports
    "3068", "6664", "3084", "3110", "2502", "6617", "3190", "3107", "2065", "3109", "3050",
}

LATE_CAPSTONE_IDS: set[str] = {
    "3089",  # Rabadon's Deathcap
    "3026",  # Guardian Angel
    "6665",  # Jak'Sho, The Protean
}

DELAY_FROM_FIRST_SLOT_IDS: set[str] = {
    "3089",  # Rabadon's Deathcap
    "3031",  # Infinity Edge (requires prior crit / bad 1st item spike)
    "3026",  # Guardian Angel
    "6665",  # Jak'Sho
    "3135",  # Void Staff
    "3137",  # Cryptbloom
    "8010",  # Bloodletter's Curse
    "3036",  # Lord Dominik's Regards
    "3033",  # Mortal Reminder
    "6694",  # Serylda's Grudge
    "3302",  # Terminus
}


def _has_pct_penetration(item: RecommendedItem, tagged: TaggedItem | None) -> bool:
    if item.item_id in {"3135", "3137", "8010", "3036", "3033", "6694", "3302"}:
        return True
    if tagged is not None:
        stats = tagged.parsed_stats
        if stats.get("armor_pen_pct", 0.0) > 0 or stats.get("magic_pen_pct", 0.0) > 0:
            return True
    return False


def _has_early_spike_component(tagged: TaggedItem | None) -> bool:
    if tagged is None:
        return False
    text = f"{tagged.name} {tagged.en_name} {tagged.description}".lower()
    if any(kw in text for kw in ("lost chapter", "capítulo perdido", "sheen", "brillo", "tiamat", "mana", "maná")):
        return True
    return tagged.stats.get("FlatMPPoolMod", 0.0) >= 300.0


def sort_build_order(
    items: Sequence[RecommendedItem],
    *,
    archetype: str = "",
    item_lookup: Mapping[str, TaggedItem] | None = None,
) -> list[RecommendedItem]:
    """Order recommended items into a realistic LoL buy path: 1st -> Boots -> 2nd -> 3rd -> 4th -> 5th.

    Assigns `buy_order` (1..6) and `phase` ('Early', 'Core', 'Mid Game', 'Late Game').
    """
    if not items:
        return []

    lookup = item_lookup or {}
    boots_items = [item for item in items if item.slot_type == "boots"]
    legendaries = [item for item in items if item.slot_type != "boots"]

    if not legendaries:
        return [
            item.model_copy(update={"buy_order": idx, "phase": "Early"})
            for idx, item in enumerate(boots_items, start=1)
        ]

    remaining = list(legendaries)

    def _first_item_score(item: RecommendedItem) -> tuple[float, float, str]:
        tagged = lookup.get(item.item_id)
        is_delayed = (
            item.item_id in DELAY_FROM_FIRST_SLOT_IDS
            or _has_pct_penetration(item, tagged)
        )
        score = 0.0
        if is_delayed:
            score -= 100.0
        if item.slot_type == "core":
            score += 30.0
        if item.item_id in FIRST_ITEM_SPIKE_IDS:
            score += 35.0
        if _has_early_spike_component(tagged):
            score += 12.0
        if "anti_heal" in item.tags:
            score -= 18.0
        if archetype not in ("tank", "engage_support") and (
            "defensive_ad" in item.tags or "defensive_ap" in item.tags
        ):
            score -= 12.0
        return (score, item.score, item.item_id)

    # 1. Pick Slot 1 (Early / 1st item spike)
    slot_1 = max(remaining, key=_first_item_score)
    remaining.remove(slot_1)

    # 2. Reserve Slot 6 (Late Game capstone) if we have >= 4 legendaries left (i.e. 5 total legendaries)
    slot_6: RecommendedItem | None = None
    if len(remaining) >= 4:
        def _late_capstone_score(item: RecommendedItem) -> tuple[float, float, int]:
            tagged = lookup.get(item.item_id)
            score = 0.0
            if item.item_id in LATE_CAPSTONE_IDS:
                score += 60.0
            if item.item_id in DELAY_FROM_FIRST_SLOT_IDS and item.item_id != "3031":
                score += 20.0
            if _has_pct_penetration(item, tagged):
                score += 12.0
            if item.slot_type == "core" and item.item_id not in FIRST_ITEM_SPIKE_IDS:
                score += 10.0
            if "anti_heal" in item.tags and item.item_id not in LATE_CAPSTONE_IDS:
                score -= 10.0
            return (score, item.score, item.gold)

        slot_6 = max(remaining, key=_late_capstone_score)
        remaining.remove(slot_6)

    # 3. Pick Slot 3 (Core / 2nd legendary item)
    slot_3: RecommendedItem | None = None
    if remaining:
        def _second_core_score(item: RecommendedItem) -> tuple[float, float, str]:
            tagged = lookup.get(item.item_id)
            score = 0.0
            if item.slot_type == "core":
                score += 35.0
            if item.item_id == "3031":  # Infinity Edge shines as 2nd item
                score += 25.0
            if item.item_id in FIRST_ITEM_SPIKE_IDS:
                score += 10.0
            if _has_pct_penetration(item, tagged):
                score -= 12.0
            if "anti_heal" in item.tags:
                score -= 15.0
            return (score, item.score, item.item_id)

        slot_3 = max(remaining, key=_second_core_score)
        remaining.remove(slot_3)

    # 4. Slots 4 & 5 (Mid Game / Situational reactive items first, ordered by score)
    remaining.sort(
        key=lambda item: (
            1 if item.slot_type == "situational" else 0,
            item.score,
        ),
        reverse=True,
    )

    ordered: list[RecommendedItem] = [slot_1]
    if boots_items:
        ordered.extend(boots_items)
    if slot_3 is not None:
        ordered.append(slot_3)
    ordered.extend(remaining)
    if slot_6 is not None:
        ordered.append(slot_6)

    def _phase_for_position(pos: int, slot_type: SlotType) -> BuildPhase:
        if slot_type == "boots" or pos == 1:
            return "Early"
        if pos == 3 or (pos == 2 and not boots_items):
            return "Core"
        if pos in (4, 5):
            return "Mid Game"
        return "Late Game"

    return [
        item.model_copy(
            update={
                "buy_order": idx,
                "phase": _phase_for_position(idx, item.slot_type),
            }
        )
        for idx, item in enumerate(ordered, start=1)
    ]


_SIMILARITY_WEIGHTS: tuple[tuple[str, float], ...] = (
    ("ad_ratio", 1.5),
    ("ap_ratio", 1.5),
    ("tanks", 1.2),
    ("healers", 1.3),
    ("cc_score", 1.2),
    ("shields", 0.8),
)


def enemy_analysis_to_profile_dict(analysis: EnemyCompAnalysis) -> dict[str, float | int]:
    """Serialize EnemyCompAnalysis into the compact `enemy_profile_json` format stored in DB."""
    return {
        "ad_ratio": round(analysis.ad_damage_pct / 100.0, 3),
        "ap_ratio": round(analysis.ap_damage_pct / 100.0, 3),
        "tanks": analysis.tank_count,
        "healers": analysis.heavy_heal_count,
        "cc_score": analysis.cc_count,
        "shields": analysis.shield_count,
    }


def _extract_normalized_vector(profile: dict[str, Any]) -> dict[str, float]:
    """Normalize an `enemy_profile_json` dict (Phase 2 or legacy keys) into [0.0, 1.0] features."""
    if "ad_ratio" in profile:
        ad_val = float(profile.get("ad_ratio", 0.5))
        if ad_val > 1.0:
            ad_val /= 100.0
    else:
        ad_val = float(profile.get("ad_damage_pct", 50.0)) / 100.0

    if "ap_ratio" in profile:
        ap_val = float(profile.get("ap_ratio", 1.0 - ad_val))
        if ap_val > 1.0:
            ap_val /= 100.0
    else:
        ap_val = float(profile.get("ap_damage_pct", (1.0 - ad_val) * 100.0)) / 100.0

    tanks_raw = float(profile.get("tanks", profile.get("tank_count", 0)))
    healers_raw = float(profile.get("healers", profile.get("heavy_heal_count", 0)))
    cc_raw = float(profile.get("cc_score", profile.get("cc_count", 0)))
    shields_raw = float(profile.get("shields", profile.get("shield_count", 0)))

    return {
        "ad_ratio": max(0.0, min(1.0, ad_val)),
        "ap_ratio": max(0.0, min(1.0, ap_val)),
        "tanks": max(0.0, min(1.0, tanks_raw / 5.0)),
        "healers": max(0.0, min(1.0, healers_raw / 5.0)),
        "cc_score": max(0.0, min(1.0, cc_raw / 5.0)),
        "shields": max(0.0, min(1.0, shields_raw / 5.0)),
    }


def compute_comp_similarity(
    current_analysis: EnemyCompAnalysis,
    stored_profile: dict[str, Any],
) -> float:
    """Compute weighted normalized Euclidean similarity in [0.0, 1.0] between enemy profiles."""
    if not stored_profile:
        return 0.0

    vec_a = _extract_normalized_vector(enemy_analysis_to_profile_dict(current_analysis))
    vec_b = _extract_normalized_vector(stored_profile)

    weighted_sq_sum = 0.0
    total_weight = 0.0
    for key, weight in _SIMILARITY_WEIGHTS:
        diff = vec_a[key] - vec_b[key]
        weighted_sq_sum += weight * (diff * diff)
        total_weight += weight

    distance = math.sqrt(weighted_sq_sum / total_weight) if total_weight > 0 else 1.0
    return round(max(0.0, min(1.0, 1.0 - distance)), 4)


def analyze_enemy_comp(enemy_profiles: Sequence[ChampionProfile]) -> EnemyCompAnalysis:
    """Compute damage split, tank/heal/shield counts, and CC threat level for 5 enemies."""
    if not enemy_profiles:
        raise ValueError("Se requiere al menos un campeón enemigo para el análisis")

    ad_weight = 0.0
    ap_weight = 0.0
    tanks: list[str] = []
    healers: list[str] = []
    shielders: list[str] = []
    cc_sources: list[str] = []

    for champ in enemy_profiles:
        if champ.damage_type == "AD":
            ad_weight += 1.0
        elif champ.damage_type == "AP":
            ap_weight += 1.0
        else:
            ad_weight += 0.5
            ap_weight += 0.5

        if champ.is_tank:
            tanks.append(champ.name)
        if champ.has_heavy_heal:
            healers.append(champ.name)
        if champ.has_shields:
            shielders.append(champ.name)
        if champ.has_heavy_cc:
            cc_sources.append(champ.name)

    total_weight = ad_weight + ap_weight or 1.0
    ad_pct = round((ad_weight / total_weight) * 100.0, 1)
    ap_pct = round(100.0 - ad_pct, 1)

    cc_count = len(cc_sources)
    if cc_count >= 3:
        cc_level: CCLevel = "HIGH"
    elif cc_count == 2:
        cc_level = "MEDIUM"
    else:
        cc_level = "LOW"

    threat_summary: list[str] = []
    if ap_pct > 65.0:
        threat_summary.append(
            f"Alto daño mágico enemigo ({ap_pct:.1f}% AP): prioriza Resistencia Mágica y Botas de Mercurio."
        )
    elif ad_pct > 65.0:
        threat_summary.append(
            f"Alto daño físico enemigo ({ad_pct:.1f}% AD): prioriza Armadura y Punteras de Acero Revestidas."
        )
    else:
        threat_summary.append(
            f"Perfil de daño balanceado ({ad_pct:.1f}% AD / {ap_pct:.1f}% AP): enfócate en tu núcleo y amenazas específicas."
        )

    if len(healers) >= 2:
        threat_summary.append(
            f"Curación extrema ({len(healers)} fuentes: {', '.join(healers)}): Heridas Graves obligatorias."
        )
    if len(tanks) >= 2:
        threat_summary.append(
            f"Línea frontal pesada ({len(tanks)} tanques: {', '.join(tanks)}): prioriza penetración porcentual o daño por % de vida."
        )
    if cc_count >= 3:
        threat_summary.append(
            f"Control de masas duro elevado ({cc_count} fuentes: {', '.join(cc_sources)}): prioriza Tenacidad o limpieza de CC."
        )
    if len(shielders) >= 2:
        threat_summary.append(
            f"Alta generación de escudos ({len(shielders)} fuentes: {', '.join(shielders)})."
        )

    return EnemyCompAnalysis(
        ad_damage_pct=ad_pct,
        ap_damage_pct=ap_pct,
        tank_count=len(tanks),
        heavy_heal_count=len(healers),
        shield_count=len(shielders),
        cc_count=cc_count,
        cc_level=cc_level,
        tanks=tanks,
        healers=healers,
        shielders=shielders,
        cc_sources=cc_sources,
        threat_summary=threat_summary,
        enemy_profiles=list(enemy_profiles),
    )


def determine_archetype(my_champion: ChampionProfile, role: Role) -> str:
    """Classify the user's champion + role into an itemization archetype."""
    tags = set(my_champion.tags)

    if role == "SUPPORT":
        if my_champion.is_tank or ("Tank" in tags and "Support" in tags):
            return "engage_support"
        if "Support" in tags and my_champion.damage_type == "AP":
            return "enchanter_support"
        if my_champion.damage_type == "AP":
            return "mage_ap"
        if "Assassin" in tags:
            return "assassin_ad"
        return "engage_support"

    if role == "ADC":
        if my_champion.damage_type == "AP" and "Marksman" not in tags:
            return "mage_ap"
        return "marksman_ad"

    if my_champion.is_tank:
        return "tank"

    if "Marksman" in tags and my_champion.damage_type in ("AD", "MIXED"):
        return "marksman_ad"

    if "Assassin" in tags:
        return "assassin_ap" if my_champion.damage_type == "AP" else "assassin_ad"

    if "Fighter" in tags:
        if my_champion.damage_type == "AP":
            return "bruiser_ap"
        return "bruiser_ad"

    if "Mage" in tags or my_champion.damage_type == "AP":
        return "mage_ap"

    return "bruiser_ad"


def is_item_compatible(item: TaggedItem, archetype: str, role: Role) -> bool:
    """Strict class/role compatibility filter to prevent off-class item recommendations."""
    if item.is_boots:
        return False

    tags = set(item.tags)
    stats = item.parsed_stats
    ad = stats.get("ad", 0.0)
    ap = stats.get("ap", 0.0)
    hp = stats.get("hp", 0.0)
    crit = stats.get("crit", 0.0)
    attack_speed = stats.get("attack_speed", 0.0)
    lethality = stats.get("lethality", 0.0)

    if archetype == "marksman_ad":
        # Never AP items, pure support items, or pure tank items
        if ap > 0 and ad == 0 and attack_speed == 0:
            return False
        if "support" in tags or "tank" in tags or "burst_ap" in tags:
            return False
        # Must provide AD, AS, Crit, or AD-compatible utility (e.g. Mercurial, Maw, GA)
        return (
            ad > 0
            or crit > 0
            or attack_speed >= 20
            or bool(tags & {"dps_ad", "lethality"})
        )

    if archetype == "assassin_ad":
        if ap > 0 or "support" in tags or "tank" in tags or "burst_ap" in tags:
            return False
        # AD assassins don't build pure attack-speed crit items without AD
        if ad == 0:
            return False
        return bool(
            tags
            & {
                "lethality",
                "anti_shield",
                "anti_tank",
                "anti_heal",
                "defensive_ad",
                "defensive_ap",
                "bruiser",
                "tenacity",
            }
        ) or ad >= 45

    if archetype == "bruiser_ad":
        if ap > 0 or "support" in tags or "burst_ap" in tags:
            return False
        # Exclude pure crit ADC items (no HP/defensive stats and has crit)
        if crit > 0 and hp == 0 and "defensive_ad" not in tags and "defensive_ap" not in tags:
            return False
        return (
            ad > 0
            or "tank" in tags
            or "defensive_ad" in tags
            or "defensive_ap" in tags
            or "anti_heal" in tags
        )

    if archetype in ("mage_ap", "assassin_ap"):
        # Never AD, crit, lethality, or pure tank items
        if ad > 0 or crit > 0 or lethality > 0:
            return False
        if "tank" in tags or "dps_ad" in tags or "bruiser" in tags or "lethality" in tags:
            return False
        if "support" in tags and role != "SUPPORT":
            return False
        return ap > 0 or "burst_ap" in tags

    if archetype == "bruiser_ap":
        if ad > 0 or crit > 0 or lethality > 0:
            return False
        if "support" in tags or "dps_ad" in tags or "lethality" in tags:
            return False
        return ap > 0 or "tank" in tags or "defensive_ad" in tags or "defensive_ap" in tags

    if archetype == "tank":
        if crit > 0 or lethality > 0 or "dps_ad" in tags or "lethality" in tags:
            return False
        if "support" in tags and role != "SUPPORT":
            return False
        # Tanks only buy pure tank/defensive items (or occasional AP+HP anti-tank/bruiser items like Liandry/Riftmaker if AP tank)
        return (
            "tank" in tags
            or (hp >= 200 and ("defensive_ad" in tags or "defensive_ap" in tags))
            or (ad == 0 and ap == 0 and ("defensive_ad" in tags or "defensive_ap" in tags))
        )

    if archetype == "enchanter_support":
        if ad > 0 or crit > 0 or lethality > 0 or "tank" in tags:
            return False
        return "support" in tags or (ap > 0 and bool(tags & {"anti_heal", "defensive_ap", "defensive_ad", "tenacity", "burst_ap"}))

    if archetype == "engage_support":
        if crit > 0 or lethality > 0 or "dps_ad" in tags or "lethality" in tags:
            return False
        if ap > 0 and "support" not in tags and "defensive_ad" not in tags and "defensive_ap" not in tags:
            return False
        return (
            "support" in tags
            or "tank" in tags
            or "defensive_ad" in tags
            or "defensive_ap" in tags
        )

    return False


def _conflict_groups_for(item_id: str) -> set[str]:
    return {group for group, ids in EXCLUSIVE_GROUPS.items() if item_id in ids}


def _conflicts_with_selected(item_id: str, selected_ids: set[str]) -> bool:
    if item_id in selected_ids:
        return True
    item_groups = _conflict_groups_for(item_id)
    if not item_groups:
        return False
    for chosen_id in selected_ids:
        if item_groups & _conflict_groups_for(chosen_id):
            return True
    return False


def _is_cleanse_item(item: TaggedItem) -> bool:
    text = f"{item.name} {item.en_name} {item.description}".lower()
    return any(
        kw in text
        for kw in (
            "quicksilver",
            "mercurial",
            "fajín de mercurio",
            "elimina todos los efectos de control",
            "removes all crowd control",
            "mikael",
        )
    )


class SituationalRecommender:
    """Scores and assembles a 6-item build (Boots + Core + Situational) with explanations."""

    def recommend(
        self,
        *,
        patch: str,
        my_champion: ChampionProfile,
        role: Role,
        enemy_profiles: Sequence[ChampionProfile],
        items: Sequence[TaggedItem],
        pro_snapshots: Sequence[Any] | None = None,
        pro_min_samples: int = 3,
        similarity_threshold: float = 0.70,
        direct_opponent: ChampionProfile | None = None,
        live_state: LiveState | None = None,
    ) -> RecommendationResponse:
        enemy_analysis = analyze_enemy_comp(enemy_profiles)
        archetype = determine_archetype(my_champion, role)

        # Hybrid similarity search over Challenger/GM ProMatchSnapshot records
        pro_item_scores, sample_size, avg_similarity = self._compute_pro_item_boosts(
            enemy_analysis=enemy_analysis,
            role=role,
            pro_snapshots=pro_snapshots or [],
            min_samples=pro_min_samples,
            similarity_threshold=similarity_threshold,
        )
        source: RecommendationSource = (
            "challenger_data" if sample_size >= pro_min_samples else "situational_engine"
        )
        effective_sample_size = sample_size if source == "challenger_data" else 0
        effective_avg_similarity = avg_similarity if source == "challenger_data" else None

        boots_pool = [item for item in items if item.is_boots]
        item_pool = [item for item in items if is_item_compatible(item, archetype, role)]

        tactical_notes: list[str] = []
        if source == "challenger_data" and effective_avg_similarity is not None:
            tactical_notes.append(
                f"Datos Challenger/GM activos: basado en {effective_sample_size} partidas similares "
                f"(similitud promedio {effective_avg_similarity * 100:.0f}%) combinados con reglas situacionales."
            )

        # 1. Select Boots (1 slot)
        selected_boot = self._select_boots(
            boots_pool=boots_pool,
            archetype=archetype,
            analysis=enemy_analysis,
            pro_item_scores=pro_item_scores,
        )

        # 2. Identify active situational priorities
        active_rules = self._evaluate_situational_rules(
            archetype=archetype,
            analysis=enemy_analysis,
            tactical_notes=tactical_notes,
        )

        selected_ids: set[str] = set()
        if selected_boot:
            selected_ids.add(selected_boot.item_id)

        # 3. Pick Situational items first for triggered rules (up to 3 slots so core stays >= 2)
        situational_picks: list[RecommendedItem] = []
        covered_tags: set[str] = set()

        for rule in active_rules:
            if len(situational_picks) >= 3:
                break
            req_tag = rule["tag"]
            # If an already picked situational item already covers this tag, enrich its reason
            existing = next(
                (pick for pick in situational_picks if req_tag in pick.tags),
                None,
            )
            if existing is not None:
                if rule["extra_note"] and rule["extra_note"] not in existing.reason:
                    existing.reason = f"{existing.reason} {rule['extra_note']}"
                    existing.score = round(min(99.5, existing.score + 4.0), 1)
                covered_tags.add(req_tag)
                continue

            candidate = self._pick_best_situational_item(
                item_pool=item_pool,
                selected_ids=selected_ids,
                rule=rule,
                archetype=archetype,
                analysis=enemy_analysis,
                pro_item_scores=pro_item_scores,
            )
            if candidate is not None:
                selected_ids.add(candidate.item_id)
                situational_picks.append(candidate)
                covered_tags.update(candidate.tags)

        # 4. Fill Core items (target: total 6 items including 1 boot -> 5 legendary items total)
        target_legendaries = 5 if selected_boot else 6
        core_needed = max(2, target_legendaries - len(situational_picks))
        if len(situational_picks) + core_needed > target_legendaries:
            situational_picks = situational_picks[: target_legendaries - core_needed]

        core_picks = self._select_core_items(
            item_pool=item_pool,
            selected_ids=selected_ids,
            count=core_needed,
            archetype=archetype,
            analysis=enemy_analysis,
            pro_item_scores=pro_item_scores,
        )
        for pick in core_picks:
            selected_ids.add(pick.item_id)

        # Fill any remaining slots from best compatible items
        remaining = target_legendaries - (len(core_picks) + len(situational_picks))
        if remaining > 0:
            extras = self._select_core_items(
                item_pool=item_pool,
                selected_ids=selected_ids,
                count=remaining,
                archetype=archetype,
                analysis=enemy_analysis,
                pro_item_scores=pro_item_scores,
                slot_type="situational",
            )
            situational_picks.extend(extras)

        # Assemble and sort into realistic LoL buy path: 1st -> Boots -> 2nd -> 3rd -> 4th -> 5th
        raw_build: list[RecommendedItem] = []
        raw_build.extend(core_picks)
        if selected_boot:
            raw_build.append(selected_boot)
        raw_build.extend(situational_picks)

        item_lookup = {item.item_id: item for item in items}
        build = sort_build_order(raw_build, archetype=archetype, item_lookup=item_lookup)

        live_alerts: list[str] = []
        game_time: int | None = None
        if live_state is not None:
            game_time = live_state.game_time
            build, live_alerts = self._apply_live_state_adaptation(
                build=build,
                live_state=live_state,
                my_champion=my_champion,
                archetype=archetype,
                enemy_profiles=enemy_profiles,
                item_pool=item_pool,
                item_lookup=item_lookup,
            )

        matchup_guide = build_matchup_guide(
            my_champion=my_champion,
            role=role,
            enemy_profiles=enemy_profiles,
            explicit_opponent=direct_opponent,
        )

        return RecommendationResponse(
            patch=patch,
            my_champion=my_champion,
            role=role,
            archetype=archetype,
            source=source,
            sample_size=effective_sample_size,
            avg_similarity=effective_avg_similarity,
            enemy_analysis=enemy_analysis,
            build=build,
            tactical_notes=tactical_notes,
            live_alerts=live_alerts,
            game_time=game_time,
            matchup_guide=matchup_guide,
        )

    def _apply_live_state_adaptation(
        self,
        *,
        build: list[RecommendedItem],
        live_state: LiveState,
        my_champion: ChampionProfile,
        archetype: str,
        enemy_profiles: Sequence[ChampionProfile],
        item_pool: Sequence[TaggedItem],
        item_lookup: Mapping[str, TaggedItem],
    ) -> tuple[list[RecommendedItem], list[str]]:
        """Adapt the build dynamically to real-time owned items, fed enemies, and enemy resistance stacking."""
        owned_ids = {str(iid) for iid in live_state.my_items if str(iid)}
        working = [
            item.model_copy(update={"already_owned": item.item_id in owned_ids})
            for item in build
        ]

        # Ensure completed SR items already bought by the player are reflected as owned
        existing_ids = {it.item_id for it in working}
        for owned_id in live_state.my_items:
            iid = str(owned_id)
            if iid in existing_ids or iid not in item_lookup:
                continue
            tagged = item_lookup[iid]
            if tagged.is_boots:
                boot_idx = next((i for i, it in enumerate(working) if it.slot_type == "boots"), None)
                if boot_idx is not None and not working[boot_idx].already_owned:
                    working[boot_idx] = RecommendedItem(
                        item_id=tagged.item_id,
                        name=tagged.name,
                        icon_url=tagged.icon_url,
                        gold=tagged.gold,
                        slot_type="boots",
                        buy_order=working[boot_idx].buy_order,
                        phase="Early",
                        score=working[boot_idx].score,
                        tags=tagged.tags,
                        reason="Botas ya compradas en tu partida actual.",
                        already_owned=True,
                        live_adapted=False,
                    )
                    existing_ids.add(iid)
            else:
                # Replace the last unowned core/non-situational legendary item
                replace_idx = next(
                    (
                        i
                        for i in range(len(working) - 1, -1, -1)
                        if working[i].slot_type != "boots" and not working[i].already_owned
                    ),
                    None,
                )
                if replace_idx is not None:
                    working[replace_idx] = RecommendedItem(
                        item_id=tagged.item_id,
                        name=tagged.name,
                        icon_url=tagged.icon_url,
                        gold=tagged.gold,
                        slot_type="core",
                        buy_order=working[replace_idx].buy_order,
                        phase="Early",
                        score=85.0,
                        tags=tagged.tags,
                        reason="Ítem ya completado en tu partida actual.",
                        already_owned=True,
                        live_adapted=False,
                    )
                    existing_ids.add(iid)

        # Map live enemies to their ChampionProfile
        profile_by_norm: dict[str, ChampionProfile] = {}
        for prof in enemy_profiles:
            profile_by_norm[normalize_key(prof.id)] = prof
            profile_by_norm[normalize_key(prof.name)] = prof

        fed_ad_enemies = []
        fed_ap_enemies = []
        fed_healers = []
        enemy_armor_items = 0
        enemy_mr_items = 0
        enemy_heal_items = 0

        _HEAL_ITEM_IDS = {"3153", "3072", "3074", "6610", "3065", "6617", "3078"}

        for live_enemy in live_state.enemies_live:
            prof = profile_by_norm.get(normalize_key(live_enemy.champion))
            is_fed = live_enemy.kills >= 4 and live_enemy.kills > live_enemy.deaths
            if prof is not None and is_fed:
                if prof.damage_type == "AP":
                    fed_ap_enemies.append((live_enemy, prof))
                else:
                    fed_ad_enemies.append((live_enemy, prof))
                if prof.has_heavy_heal:
                    fed_healers.append((live_enemy, prof))

            for raw_iid in live_enemy.items:
                tagged_enemy_item = item_lookup.get(str(raw_iid))
                if tagged_enemy_item is None:
                    continue
                stats = tagged_enemy_item.parsed_stats
                if stats.get("armor", 0.0) >= 30.0:
                    enemy_armor_items += 1
                if stats.get("mr", 0.0) >= 30.0:
                    enemy_mr_items += 1
                if stats.get("lifesteal", 0.0) > 0.0 or str(raw_iid) in _HEAL_ITEM_IDS:
                    enemy_heal_items += 1

        # Determine urgent live counter triggers in priority order
        urgent_triggers: list[dict[str, Any]] = []

        if fed_ad_enemies:
            fed_ad_enemies.sort(key=lambda pair: -(pair[0].kills - pair[0].deaths))
            top_e, top_p = fed_ad_enemies[0]
            urgent_triggers.append(
                {
                    "tag": "defensive_ad",
                    "preferred_ids": ["3157", "3026", "6333", "3143", "3110", "3075"],
                    "alert_prefix": f"⚠️ {top_p.name} va {top_e.kills}/{top_e.deaths}",
                    "reason_detail": f"Adaptación en vivo: {top_p.name} va {top_e.kills}/{top_e.deaths}; prioriza Armadura/supervivencia ahora.",
                }
            )

        if fed_ap_enemies:
            fed_ap_enemies.sort(key=lambda pair: -(pair[0].kills - pair[0].deaths))
            top_e, top_p = fed_ap_enemies[0]
            urgent_triggers.append(
                {
                    "tag": "defensive_ap",
                    "preferred_ids": ["3156", "3102", "3091", "3139", "2504", "4401", "3065"],
                    "alert_prefix": f"⚠️ {top_p.name} va {top_e.kills}/{top_e.deaths}",
                    "reason_detail": f"Adaptación en vivo: {top_p.name} va {top_e.kills}/{top_e.deaths}; prioriza Resistencia Mágica para frenar su burst.",
                }
            )

        if my_champion.damage_type in ("AD", "MIXED") and enemy_armor_items >= 2:
            urgent_triggers.append(
                {
                    "tag": "anti_tank",
                    "preferred_ids": ["3036", "3071", "3033", "6694", "3153"],
                    "alert_prefix": f"🛡️ Rivales acumulando Armadura ({enemy_armor_items} ítems)",
                    "reason_detail": f"Adaptación en vivo: los enemigos ya tienen {enemy_armor_items} ítems de Armadura; adelanta penetración porcentual.",
                }
            )
        elif my_champion.damage_type == "AP" and enemy_mr_items >= 2:
            urgent_triggers.append(
                {
                    "tag": "anti_tank",
                    "preferred_ids": ["3135", "3137", "6653"],
                    "alert_prefix": f"🛡️ Rivales acumulando Res. Mágica ({enemy_mr_items} ítems)",
                    "reason_detail": f"Adaptación en vivo: los enemigos ya tienen {enemy_mr_items} ítems de Resistencia Mágica; adelanta penetración mágica %.",
                }
            )

        if fed_healers or enemy_heal_items >= 2:
            healer_label = (
                f"{fed_healers[0][1].name} va {fed_healers[0][0].kills}/{fed_healers[0][0].deaths}"
                if fed_healers
                else f"curación/robo de vida elevado ({enemy_heal_items} ítems rivales)"
            )
            urgent_triggers.append(
                {
                    "tag": "anti_heal",
                    "preferred_ids": ["3033", "3165", "6609", "3075"],
                    "alert_prefix": f"🩸 {healer_label}",
                    "reason_detail": f"Adaptación en vivo: {healer_label}; adelanta Cortacuras (compra el componente de 800 oro de inmediato).",
                }
            )

        # Partition build into boots + owned legendaries + unowned legendaries
        boots_list = [it for it in working if it.slot_type == "boots"]
        owned_legendaries = [it for it in working if it.slot_type != "boots" and it.already_owned]
        unowned_legendaries = [it for it in working if it.slot_type != "boots" and not it.already_owned]

        adapted_front: list[RecommendedItem] = []
        live_alerts: list[str] = []
        used_ids = {it.item_id for it in boots_list + owned_legendaries}

        for trigger in urgent_triggers:
            if len(owned_legendaries) + len(adapted_front) >= 5:
                break

            req_tag = trigger["tag"]
            # If player already owns an item with this tag, no need to duplicate
            if any(req_tag in it.tags for it in owned_legendaries + adapted_front):
                continue

            # Check if an item with req_tag is already in unowned_legendaries
            existing_unowned = next((it for it in unowned_legendaries if req_tag in it.tags), None)
            chosen_item: RecommendedItem | None = None

            if existing_unowned is not None:
                unowned_legendaries.remove(existing_unowned)
                chosen_item = existing_unowned.model_copy(
                    update={
                        "slot_type": "situational",
                        "live_adapted": True,
                        "score": round(min(99.5, max(existing_unowned.score, 93.0)), 1),
                        "reason": f"{trigger['reason_detail']} {existing_unowned.reason}",
                    }
                )
            else:
                # Pick best compatible item from item_pool matching req_tag without exclusive conflicts
                pref_rank = {iid: idx for idx, iid in enumerate(trigger["preferred_ids"])}
                candidates = [
                    it
                    for it in item_pool
                    if req_tag in it.tags and not _conflicts_with_selected(it.item_id, used_ids)
                ]
                if candidates:
                    candidates.sort(
                        key=lambda it: (
                            0 if it.item_id in pref_rank else 1,
                            pref_rank.get(it.item_id, 99),
                            -self._archetype_stat_synergy(it, archetype),
                            it.item_id,
                        )
                    )
                    best = candidates[0]
                    # Drop lowest-priority remaining unowned legendary to stay at 5 legendaries
                    if unowned_legendaries:
                        unowned_legendaries.pop()
                    chosen_item = RecommendedItem(
                        item_id=best.item_id,
                        name=best.name,
                        icon_url=best.icon_url,
                        gold=best.gold,
                        slot_type="situational",
                        score=94.5,
                        tags=best.tags,
                        reason=trigger["reason_detail"],
                        already_owned=False,
                        live_adapted=True,
                    )

            if chosen_item is not None:
                used_ids.add(chosen_item.item_id)
                adapted_front.append(chosen_item)
                # Compute human-readable legendary slot label (e.g. "2.º ítem", "3.º ítem")
                # If player has 0 owned items, adapted item goes after 1st core spike (2.º or 3.º ítem)
                if len(owned_legendaries) == 0 and unowned_legendaries:
                    legendary_ordinal = 1 + len(adapted_front)
                else:
                    legendary_ordinal = len(owned_legendaries) + len(adapted_front)
                slot_label = f"{legendary_ordinal}.º ítem"
                live_alerts.append(
                    f"{trigger['alert_prefix']} — {chosen_item.name} adelantado al {slot_label}."
                )

        # Reassemble final 5 legendaries preserving 1st core spike if player has 0 owned items
        final_legendaries: list[RecommendedItem] = []
        if owned_legendaries:
            final_legendaries.extend(owned_legendaries)
            final_legendaries.extend(adapted_front)
            final_legendaries.extend(unowned_legendaries)
        elif adapted_front and unowned_legendaries:
            # Keep 1st-item spike in Slot 1, then place adapted reactive counter immediately after Boots
            final_legendaries.append(unowned_legendaries[0])
            final_legendaries.extend(adapted_front)
            final_legendaries.extend(unowned_legendaries[1:])
        else:
            final_legendaries.extend(adapted_front)
            final_legendaries.extend(unowned_legendaries)

        final_legendaries = final_legendaries[: (5 if boots_list else 6)]

        # Place Boots always in Slot 2 and re-index buy_order 1..6 & phase
        ordered: list[RecommendedItem] = []
        if final_legendaries:
            ordered.append(final_legendaries[0])
        if boots_list:
            ordered.extend(boots_list[:1])
        ordered.extend(final_legendaries[1:])

        def _phase_for_pos(pos: int, slot_type: SlotType) -> BuildPhase:
            if slot_type == "boots" or pos == 1:
                return "Early"
            if pos == 3 or (pos == 2 and not boots_list):
                return "Core"
            if pos in (4, 5):
                return "Mid Game"
            return "Late Game"

        reindexed = [
            it.model_copy(
                update={
                    "buy_order": idx,
                    "phase": _phase_for_pos(idx, it.slot_type),
                }
            )
            for idx, it in enumerate(ordered, start=1)
        ]

        return reindexed, live_alerts

    def _compute_pro_item_boosts(
        self,
        *,
        enemy_analysis: EnemyCompAnalysis,
        role: Role,
        pro_snapshots: Sequence[Any],
        min_samples: int,
        similarity_threshold: float,
    ) -> tuple[dict[str, tuple[float, float]], int, float | None]:
        """Score items from similar Challenger/GM snapshots weighted by similarity + winrate."""
        if not pro_snapshots:
            return {}, 0, None

        role_matched: list[tuple[float, Any]] = []
        all_matched: list[tuple[float, Any]] = []

        for snap in pro_snapshots:
            profile = getattr(snap, "enemy_profile_json", None) or {}
            sim = compute_comp_similarity(enemy_analysis, profile)
            if sim >= similarity_threshold:
                snap_role = str(getattr(snap, "role", "")).upper()
                if snap_role == role:
                    role_matched.append((sim, snap))
                all_matched.append((sim, snap))

        # Prefer exact role matches when enough samples exist; otherwise use all champion matches
        chosen = role_matched if len(role_matched) >= min_samples else all_matched
        if len(chosen) < min_samples:
            return {}, len(chosen), None

        weighted_picks: dict[str, float] = {}
        pick_counts: Counter[str] = Counter()
        win_counts: Counter[str] = Counter()
        total_sim_weight = 0.0

        for sim, snap in chosen:
            items_list = getattr(snap, "items_json", None) or []
            won = bool(getattr(snap, "win", False))
            outcome_mult = 1.25 if won else 0.75
            snap_weight = sim * outcome_mult
            total_sim_weight += sim
            for item_id in set(str(i) for i in items_list):
                pick_counts[item_id] += 1
                weighted_picks[item_id] = weighted_picks.get(item_id, 0.0) + snap_weight
                if won:
                    win_counts[item_id] += 1

        boosts: dict[str, tuple[float, float]] = {}
        total_matches = len(chosen)
        avg_sim = round(total_sim_weight / total_matches, 3)

        for item_id, picks in pick_counts.items():
            weighted_rate = weighted_picks[item_id] / max(total_sim_weight, 1e-6)
            win_rate = win_counts[item_id] / picks
            # Up to +24 points combining similarity-weighted frequency and winrate
            boost = round(min(24.0, (weighted_rate * 14.0) + (win_rate * 10.0)), 2)
            boosts[item_id] = (boost, round(win_rate * 100.0, 1))

        return boosts, total_matches, avg_sim

    def _evaluate_situational_rules(
        self,
        *,
        archetype: str,
        analysis: EnemyCompAnalysis,
        tactical_notes: list[str],
    ) -> list[dict[str, Any]]:
        """Translate enemy comp thresholds into prioritized situational item rules."""
        rules: list[dict[str, Any]] = []

        # Rule: >= 2 heavy healers -> anti_heal + 800g component tactical note
        if analysis.heavy_heal_count >= 2:
            component = ANTI_HEAL_COMPONENT_BY_ARCHETYPE.get(
                archetype, "componente de Heridas Graves (800 oro)"
            )
            healers_str = ", ".join(analysis.healers)
            note = (
                f"Tip táctico: compra temprano {component} antes de completar el ítem entero "
                f"para cortar la curación de {healers_str}."
            )
            tactical_notes.append(note)
            rules.append(
                {
                    "tag": "anti_heal",
                    "priority": 100,
                    "reason": (
                        f"Aplica Heridas Graves contra {analysis.heavy_heal_count} fuentes fuertes de curación "
                        f"({healers_str}). Compra primero {component} y mejora el ítem más adelante."
                    ),
                    "extra_note": f"Además corta la curación de {healers_str} (compra {component} temprano).",
                }
            )

        # Rule: > 65% AP enemy -> defensive_ap
        if analysis.ap_damage_pct > 65.0:
            tactical_notes.append(
                f"Composición enemiga con {analysis.ap_damage_pct:.1f}% de daño mágico: "
                "prioriza Botas de Mercurio y un ítem de Resistencia Mágica."
            )
            rules.append(
                {
                    "tag": "defensive_ap",
                    "priority": 95,
                    "reason": (
                        f"Mitiga el daño mágico dominante enemigo ({analysis.ap_damage_pct:.1f}% AP) "
                        "otorgando Resistencia Mágica clave para sobrevivir al burst."
                    ),
                    "extra_note": f"También aporta Resistencia Mágica frente al {analysis.ap_damage_pct:.1f}% de daño AP enemigo.",
                }
            )

        # Rule: > 65% AD enemy -> defensive_ad
        if analysis.ad_damage_pct > 65.0:
            tactical_notes.append(
                f"Composición enemiga con {analysis.ad_damage_pct:.1f}% de daño físico: "
                "prioriza Punteras de Acero Revestidas y un ítem de Armadura."
            )
            rules.append(
                {
                    "tag": "defensive_ad",
                    "priority": 95,
                    "reason": (
                        f"Reduce drásticamente el daño físico enemigo ({analysis.ad_damage_pct:.1f}% AD) "
                        "con Armadura eficiente para peleas en equipo."
                    ),
                    "extra_note": f"Además otorga Armadura frente al {analysis.ad_damage_pct:.1f}% de daño AD enemigo.",
                }
            )

        # Rule: >= 2 tanks -> anti_tank
        if analysis.tank_count >= 2:
            tanks_str = ", ".join(analysis.tanks)
            tactical_notes.append(
                f"Enemigos con {analysis.tank_count} tanques ({tanks_str}): "
                "necesitas penetración porcentual o daño por % de vida máxima."
            )
            rules.append(
                {
                    "tag": "anti_tank",
                    "priority": 90,
                    "reason": (
                        f"Esencial para derretir la línea frontal de {analysis.tank_count} tanques "
                        f"({tanks_str}) mediante penetración porcentual o daño por % de vida."
                    ),
                    "extra_note": f"También ayuda a penetrar a los tanques enemigos ({tanks_str}).",
                }
            )

        # Rule: >= 3 heavy CC sources -> tenacity / QSS cleanse
        if analysis.cc_count >= 3:
            cc_str = ", ".join(analysis.cc_sources)
            tactical_notes.append(
                f"Alto control de masas enemigo ({analysis.cc_count} fuentes: {cc_str}): "
                "considera Fajín de Mercurio temprano o Tenacidad."
            )
            rules.append(
                {
                    "tag": "tenacity",
                    "priority": 88,
                    "reason": (
                        f"Contrarresta las {analysis.cc_count} fuentes de CC duro enemigo ({cc_str}) "
                        "con Tenacidad o limpieza de control de masas (Fajín de Mercurio)."
                    ),
                    "extra_note": f"Además mitiga el CC duro de {cc_str}.",
                }
            )

        # Bonus rule: >= 2 shielders -> anti_shield for AD assassins/bruisers
        if analysis.shield_count >= 2 and archetype in ("assassin_ad", "bruiser_ad"):
            shielders_str = ", ".join(analysis.shielders)
            rules.append(
                {
                    "tag": "anti_shield",
                    "priority": 75,
                    "reason": (
                        f"Reduce los escudos de {analysis.shield_count} campeones enemigos ({shielders_str}) "
                        "para asegurar eliminaciones rápidas."
                    ),
                    "extra_note": f"También rompe escudos de {shielders_str}.",
                }
            )

        rules.sort(key=lambda r: -r["priority"])
        return rules

    def _select_boots(
        self,
        *,
        boots_pool: Sequence[TaggedItem],
        archetype: str,
        analysis: EnemyCompAnalysis,
        pro_item_scores: dict[str, tuple[float, float]],
    ) -> RecommendedItem | None:
        if not boots_pool:
            return None

        best_item: TaggedItem | None = None
        best_score = -1.0
        best_reason = ""

        for boot in boots_pool:
            score = 50.0
            reasons: list[str] = []
            tags = set(boot.tags)

            # High AP (>65%) or High CC (>=3) -> Mercury's Treads
            is_mercury = boot.item_id == BOOT_MERCURY_TREADS or (
                "defensive_ap" in tags and "tenacity" in tags
            )
            is_steelcaps = boot.item_id == BOOT_PLATED_STEELCAPS or "defensive_ad" in tags

            if analysis.ap_damage_pct > 65.0 and is_mercury:
                score += 40.0
                reasons.append(
                    f"el equipo enemigo inflige {analysis.ap_damage_pct:.1f}% de daño mágico"
                )
            if analysis.cc_count >= 3 and (is_mercury or "tenacity" in tags):
                score += 30.0
                reasons.append(
                    f"aporta Tenacidad clave contra {analysis.cc_count} fuentes de CC ({', '.join(analysis.cc_sources)})"
                )
            if analysis.ad_damage_pct > 65.0 and is_steelcaps:
                score += 42.0
                reasons.append(
                    f"el equipo enemigo inflige {analysis.ad_damage_pct:.1f}% de daño físico y reduce daño de autoataques"
                )

            # Archetype default boots when no extreme defensive boot overrides
            if archetype == "marksman_ad" and boot.item_id == BOOT_BERSERKERS:
                score += 24.0
            elif archetype in ("mage_ap", "assassin_ap") and boot.item_id == BOOT_SORCERERS:
                score += 24.0
            elif archetype in ("enchanter_support", "assassin_ad") and boot.item_id == BOOT_IONIAN:
                score += 20.0
            elif archetype in ("tank", "engage_support", "bruiser_ad", "bruiser_ap"):
                if is_steelcaps and analysis.ad_damage_pct >= analysis.ap_damage_pct:
                    score += 22.0
                elif is_mercury and (analysis.ap_damage_pct > analysis.ad_damage_pct or analysis.cc_count >= 2):
                    score += 22.0
                elif boot.item_id == BOOT_SWIFTNESS:
                    score += 12.0

            if boot.item_id in pro_item_scores:
                pro_boost, pro_wr = pro_item_scores[boot.item_id]
                score += pro_boost
                reasons.append(f"respaldado por partidas Challenger/GM ({pro_wr:.1f}% WR)")

            score = round(min(99.5, score), 1)
            if reasons:
                reason_text = "Botas recomendadas porque " + " y ".join(reasons) + "."
            else:
                reason_text = (
                    f"Botas óptimas para tu arquetipo ({archetype.replace('_', ' ')}) "
                    "ante una composición enemiga equilibrada."
                )

            if (score > best_score) or (
                score == best_score and best_item is not None and boot.item_id < best_item.item_id
            ):
                best_item = boot
                best_score = score
                best_reason = reason_text

        if best_item is None:
            return None

        return RecommendedItem(
            item_id=best_item.item_id,
            name=best_item.name,
            icon_url=best_item.icon_url,
            gold=best_item.gold,
            slot_type="boots",
            score=best_score,
            tags=best_item.tags,
            reason=best_reason,
        )

    def _pick_best_situational_item(
        self,
        *,
        item_pool: Sequence[TaggedItem],
        selected_ids: set[str],
        rule: dict[str, Any],
        archetype: str,
        analysis: EnemyCompAnalysis,
        pro_item_scores: dict[str, tuple[float, float]],
    ) -> RecommendedItem | None:
        req_tag = rule["tag"]
        candidates = [
            item
            for item in item_pool
            if req_tag in item.tags and not _conflicts_with_selected(item.item_id, selected_ids)
        ]
        if not candidates:
            return None

        scored: list[tuple[float, str, TaggedItem, str]] = []
        for item in candidates:
            score = 72.0 + self._archetype_stat_synergy(item, archetype)
            tags = set(item.tags)

            # Bonus if item solves multiple active threats simultaneously!
            if analysis.heavy_heal_count >= 2 and "anti_heal" in tags and req_tag != "anti_heal":
                score += 6.0
            if analysis.tank_count >= 2 and "anti_tank" in tags and req_tag != "anti_tank":
                score += 6.0
            if analysis.ap_damage_pct > 65.0 and "defensive_ap" in tags and req_tag != "defensive_ap":
                score += 7.0
            if analysis.ad_damage_pct > 65.0 and "defensive_ad" in tags and req_tag != "defensive_ad":
                score += 7.0
            if req_tag == "anti_tank":
                # Prefer stronger % penetration when picking dedicated anti-tank items
                score += item.parsed_stats.get("armor_pen_pct", 0.0) * 0.15
                score += item.parsed_stats.get("magic_pen_pct", 0.0) * 0.15
                if "anti_heal" in tags and analysis.heavy_heal_count < 2:
                    score -= 4.0
            if req_tag == "tenacity" and _is_cleanse_item(item):
                score += 10.0

            reason = rule["reason"]
            if item.item_id in pro_item_scores:
                pro_boost, pro_wr = pro_item_scores[item.item_id]
                score += pro_boost
                reason = f"{reason} Priorizado en Challenger/GM ({pro_wr:.1f}% WR)."

            scored.append((round(min(99.5, score), 1), item.item_id, item, reason))

        # Deterministic sort: highest score first, then item_id ascending
        scored.sort(key=lambda entry: (-entry[0], entry[1]))
        best_score, _, best_item, best_reason = scored[0]
        return RecommendedItem(
            item_id=best_item.item_id,
            name=best_item.name,
            icon_url=best_item.icon_url,
            gold=best_item.gold,
            slot_type="situational",
            score=best_score,
            tags=best_item.tags,
            reason=best_reason,
        )

    def _select_core_items(
        self,
        *,
        item_pool: Sequence[TaggedItem],
        selected_ids: set[str],
        count: int,
        archetype: str,
        analysis: EnemyCompAnalysis,
        pro_item_scores: dict[str, tuple[float, float]],
        slot_type: SlotType = "core",
    ) -> list[RecommendedItem]:
        picks: list[RecommendedItem] = []
        working_selected = set(selected_ids)
        staples = ARCHETYPE_CORE_STAPLES.get(archetype, set())

        for _ in range(count):
            candidates = [
                item
                for item in item_pool
                if not _conflicts_with_selected(item.item_id, working_selected)
            ]
            if not candidates:
                break

            scored: list[tuple[float, str, TaggedItem, str]] = []
            for item in candidates:
                score = 62.0 + self._archetype_stat_synergy(item, archetype)
                tags = set(item.tags)

                if item.item_id in staples:
                    score += 12.0

                # Slight penalty for pure niche situational items when picking general core items
                # unless the threat is actually present
                if "anti_heal" in tags and analysis.heavy_heal_count < 2:
                    score -= 10.0
                if "anti_shield" in tags and analysis.shield_count < 2:
                    score -= 10.0

                # Subtle defensive leaning for tanks/bruisers even in core slots
                if archetype in ("tank", "engage_support", "bruiser_ad", "bruiser_ap"):
                    if analysis.ap_damage_pct > 55.0 and "defensive_ap" in tags:
                        score += 6.0
                    elif analysis.ad_damage_pct > 55.0 and "defensive_ad" in tags:
                        score += 6.0

                reason = self._build_core_reason(item, archetype, slot_type)
                if item.item_id in pro_item_scores:
                    pro_boost, pro_wr = pro_item_scores[item.item_id]
                    score += pro_boost
                    reason = f"{reason} Validado en partidas Challenger/GM ({pro_wr:.1f}% WR)."

                scored.append((round(min(99.5, score), 1), item.item_id, item, reason))

            scored.sort(key=lambda entry: (-entry[0], entry[1]))
            best_score, _, best_item, best_reason = scored[0]
            working_selected.add(best_item.item_id)
            picks.append(
                RecommendedItem(
                    item_id=best_item.item_id,
                    name=best_item.name,
                    icon_url=best_item.icon_url,
                    gold=best_item.gold,
                    slot_type=slot_type,
                    score=best_score,
                    tags=best_item.tags,
                    reason=best_reason,
                )
            )

        return picks

    def _archetype_stat_synergy(self, item: TaggedItem, archetype: str) -> float:
        """Deterministic base stat synergy score (0..22) for an item within an archetype."""
        stats = item.parsed_stats
        tags = set(item.tags)
        synergy = 0.0

        if archetype == "marksman_ad":
            if "dps_ad" in tags:
                synergy += 10.0
            synergy += min(6.0, stats.get("ad", 0.0) / 12.0)
            synergy += min(4.0, stats.get("crit", 0.0) / 8.0)
            synergy += min(4.0, stats.get("attack_speed", 0.0) / 12.0)
        elif archetype == "assassin_ad":
            if "lethality" in tags:
                synergy += 11.0
            synergy += min(7.0, stats.get("ad", 0.0) / 10.0)
            synergy += min(4.0, stats.get("ability_haste", 0.0) / 6.0)
        elif archetype == "bruiser_ad":
            if "bruiser" in tags:
                synergy += 10.0
            synergy += min(6.0, stats.get("ad", 0.0) / 10.0)
            synergy += min(5.0, stats.get("hp", 0.0) / 100.0)
            synergy += min(3.0, stats.get("ability_haste", 0.0) / 8.0)
        elif archetype in ("mage_ap", "assassin_ap"):
            if "burst_ap" in tags:
                synergy += 10.0
            synergy += min(8.0, stats.get("ap", 0.0) / 14.0)
            synergy += min(4.0, (stats.get("magic_pen_flat", 0.0) + stats.get("magic_pen_pct", 0.0)) / 8.0)
        elif archetype == "bruiser_ap":
            if "burst_ap" in tags:
                synergy += 7.0
            synergy += min(6.0, stats.get("ap", 0.0) / 15.0)
            synergy += min(6.0, stats.get("hp", 0.0) / 80.0)
        elif archetype == "tank":
            if "tank" in tags:
                synergy += 11.0
            synergy += min(6.0, stats.get("hp", 0.0) / 100.0)
            synergy += min(5.0, (stats.get("armor", 0.0) + stats.get("mr", 0.0)) / 18.0)
        elif archetype == "enchanter_support":
            if "support" in tags:
                synergy += 12.0
            synergy += min(5.0, stats.get("heal_shield_power", 0.0) / 3.0)
            synergy += min(4.0, stats.get("ability_haste", 0.0) / 6.0)
        elif archetype == "engage_support":
            if "support" in tags:
                synergy += 9.0
            if "tank" in tags:
                synergy += 7.0
            synergy += min(5.0, (stats.get("armor", 0.0) + stats.get("mr", 0.0)) / 15.0)

        return min(22.0, round(synergy, 2))

    def _build_core_reason(self, item: TaggedItem, archetype: str, slot_type: SlotType) -> str:
        prefix = "Núcleo de daño/escalado" if slot_type == "core" else "Complemento flexible"
        descriptions = {
            "marksman_ad": f"{prefix}: maximiza tu DPS sostenido con estadísticas clave de tirador (AD, crítico o velocidad de ataque).",
            "assassin_ad": f"{prefix}: potencia tu daño explosivo con Letalidad y Daño de Ataque para eliminar objetivos prioritarios.",
            "bruiser_ad": f"{prefix}: equilibra Daño de Ataque y aguante para dominar duelos y peleas prolongadas.",
            "mage_ap": f"{prefix}: maximiza tu Poder de Habilidad y capacidad de ráfaga en peleas de equipo.",
            "assassin_ap": f"{prefix}: maximiza tu burst mágico para deletear carries enemigos.",
            "bruiser_ap": f"{prefix}: combina Poder de Habilidad con vida y aguante para peleas extendidas.",
            "tank": f"{prefix}: incrementa tu resistencia y vida para absorber daño e iniciar peleas de equipo.",
            "enchanter_support": f"{prefix}: amplifica tu utilidad, curaciones, escudos y aceleración de habilidad para tu equipo.",
            "engage_support": f"{prefix}: brinda durabilidad económica y utilidad para iniciar y proteger a tus aliados.",
        }
        return descriptions.get(
            archetype,
            f"{prefix}: excelente sinergia de estadísticas base para tu campeón.",
        )
