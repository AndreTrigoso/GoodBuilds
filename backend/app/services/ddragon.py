"""Data Dragon service: patch sync, caching, item auto-tagging, and champion profiling."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.schemas.models import ChampionProfile, ChampionSummary, DamageType, TaggedItem
from app.services.cache import CacheService

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STATS_BLOCK_RE = re.compile(r"<stats>(.*?)</stats>", re.IGNORECASE | re.DOTALL)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]")

# Aliases for common colloquial/short champion names -> normalized Data Dragon IDs
CHAMPION_ALIASES: dict[str, str] = {
    "mundo": "drmundo",
    "drmundo": "drmundo",
    "wukong": "monkeyking",
    "monkeyking": "monkeyking",
    "nunu": "nunu",
    "nunuwillump": "nunu",
    "nunuywillump": "nunu",
    "renata": "renata",
    "renataglasc": "renata",
    "tf": "twistedfate",
    "mf": "missfortune",
    "j4": "jarvaniv",
    "gp": "gangplank",
    "asol": "aurelionsol",
    "tk": "tahmkench",
    "yi": "masteryi",
    "kha": "khazix",
    "belveth": "belveth",
    "ksante": "ksante",
    "chogath": "chogath",
    "velkoz": "velkoz",
    "kogmaw": "kogmaw",
    "reksai": "reksai",
    "kaisa": "kaisa",
}

# Lightweight curated overrides for iconic threats where Data Dragon tags/info alone
# do not capture heavy healing, shields, hard CC, or true damage profile.
CHAMPION_OVERRIDES: dict[str, dict[str, Any]] = {
    # Iconic heavy healers / sustain monsters
    "Soraka": {"damage_type": "AP", "has_heavy_heal": True, "has_heavy_cc": False, "has_shields": False},
    "Vladimir": {"damage_type": "AP", "has_heavy_heal": True, "has_heavy_cc": False, "has_shields": False},
    "Aatrox": {"damage_type": "AD", "has_heavy_heal": True, "has_heavy_cc": True, "has_shields": False},
    "DrMundo": {"damage_type": "MIXED", "is_tank": True, "has_heavy_heal": True, "has_heavy_cc": False},
    "Briar": {"damage_type": "AD", "has_heavy_heal": True, "has_heavy_cc": True},
    "Warwick": {"damage_type": "MIXED", "has_heavy_heal": True, "has_heavy_cc": True},
    "Yuumi": {"damage_type": "AP", "has_heavy_heal": True, "has_shields": True},
    "Sylas": {"damage_type": "AP", "has_heavy_heal": True, "has_heavy_cc": True},
    "Swain": {"damage_type": "AP", "has_heavy_heal": True, "has_heavy_cc": True},
    "Illaoi": {"damage_type": "AD", "has_heavy_heal": True},
    "Fiora": {"damage_type": "AD", "has_heavy_heal": True},
    "Olaf": {"damage_type": "AD", "has_heavy_heal": True},
    "Trundle": {"damage_type": "AD", "has_heavy_heal": True},
    "Darius": {"damage_type": "AD", "has_heavy_heal": True},
    "Irelia": {"damage_type": "MIXED", "has_heavy_heal": True, "has_heavy_cc": True},
    "Hecarim": {"damage_type": "AD", "has_heavy_heal": True, "has_heavy_cc": True},
    "Kayn": {"damage_type": "AD", "has_heavy_heal": True},
    "RedKayn": {"damage_type": "AD", "has_heavy_heal": True, "has_heavy_cc": True},
    "Zac": {"damage_type": "AP", "is_tank": True, "has_heavy_heal": True, "has_heavy_cc": True},
    "Maokai": {"damage_type": "AP", "is_tank": True, "has_heavy_heal": True, "has_heavy_cc": True},
    "Nami": {"damage_type": "AP", "has_heavy_heal": True, "has_heavy_cc": True},
    "Sona": {"damage_type": "AP", "has_heavy_heal": True, "has_shields": True, "has_heavy_cc": True},
    "Milio": {"damage_type": "AP", "has_heavy_heal": True, "has_shields": True},
    "Seraphine": {"damage_type": "AP", "has_heavy_heal": True, "has_shields": True, "has_heavy_cc": True},
    "Taric": {"damage_type": "AP", "is_tank": True, "has_heavy_heal": True, "has_shields": True, "has_heavy_cc": True},
    "Nilah": {"damage_type": "AD", "has_heavy_heal": True, "has_shields": True},
    "Samira": {"damage_type": "AD", "has_heavy_heal": True},
    "Senna": {"damage_type": "AD", "has_heavy_heal": True, "has_shields": True},
    # Iconic tanks & heavy CC champions
    "Ornn": {"damage_type": "MIXED", "is_tank": True, "has_heavy_cc": True},
    "Malphite": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Sion": {"damage_type": "AD", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Sejuani": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True},
    "Amumu": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True},
    "Nautilus": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Leona": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True},
    "Alistar": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_heavy_heal": True},
    "Braum": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True},
    "Rell": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Thresh": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Rakan": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Shen": {"damage_type": "MIXED", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Poppy": {"damage_type": "AD", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Rammus": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True},
    "TahmKench": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_shields": True, "has_heavy_heal": True},
    "Chogath": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True},
    "KSante": {"damage_type": "AD", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Skarner": {"damage_type": "AD", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Galio": {"damage_type": "AP", "is_tank": True, "has_heavy_cc": True, "has_shields": True},
    "Gragas": {"damage_type": "AP", "is_tank": False, "has_heavy_cc": True, "has_heavy_heal": True},
    # Iconic AP / CC / Shield mages & enchanters
    "Lissandra": {"damage_type": "AP", "has_heavy_cc": True},
    "Morgana": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Lux": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Orianna": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Syndra": {"damage_type": "AP", "has_heavy_cc": True},
    "Ahri": {"damage_type": "AP", "has_heavy_cc": True},
    "Annie": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Veigar": {"damage_type": "AP", "has_heavy_cc": True},
    "Malzahar": {"damage_type": "AP", "has_heavy_cc": True},
    "TwistedFate": {"damage_type": "AP", "has_heavy_cc": True},
    "Neeko": {"damage_type": "AP", "has_heavy_cc": True},
    "Zyra": {"damage_type": "AP", "has_heavy_cc": True},
    "Fiddlesticks": {"damage_type": "AP", "has_heavy_cc": True, "has_heavy_heal": True},
    "Kennen": {"damage_type": "AP", "has_heavy_cc": True},
    "Lulu": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Janna": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Karma": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Ivern": {"damage_type": "AP", "has_heavy_cc": True, "has_shields": True},
    "Mordekaiser": {"damage_type": "AP", "is_tank": False, "has_shields": True},
    "Gwen": {"damage_type": "AP", "has_heavy_heal": True},
    "Diana": {"damage_type": "AP", "has_shields": True, "has_heavy_cc": True},
    "Ekko": {"damage_type": "AP", "has_shields": True, "has_heavy_cc": True},
    "Evelynn": {"damage_type": "AP", "has_heavy_cc": True},
    "Elise": {"damage_type": "AP", "has_heavy_cc": True},
    "Lillia": {"damage_type": "AP", "has_heavy_cc": True},
    "Rumble": {"damage_type": "AP", "has_shields": True},
    "Brand": {"damage_type": "AP", "has_heavy_cc": True},
    "Viktor": {"damage_type": "AP", "has_shields": True, "has_heavy_cc": True},
    # Iconic AD fighters / bruisers / ADCs with notable traits
    "Sett": {"damage_type": "AD", "has_shields": True, "has_heavy_cc": True},
    "Riven": {"damage_type": "AD", "has_shields": True, "has_heavy_cc": True},
    "Yasuo": {"damage_type": "AD", "has_shields": True},
    "Yone": {"damage_type": "MIXED", "has_shields": True, "has_heavy_cc": True},
    "Vi": {"damage_type": "AD", "has_shields": True, "has_heavy_cc": True},
    "JarvanIV": {"damage_type": "AD", "is_tank": False, "has_shields": True, "has_heavy_cc": True},
    "Camille": {"damage_type": "AD", "has_shields": True, "has_heavy_cc": True},
    "Renekton": {"damage_type": "AD", "has_heavy_cc": True},
    "Pantheon": {"damage_type": "AD", "has_heavy_cc": True},
    "Jax": {"damage_type": "MIXED", "has_heavy_cc": True},
    "Kaisa": {"damage_type": "MIXED", "has_shields": True},
    "KogMaw": {"damage_type": "MIXED"},
    "Corki": {"damage_type": "MIXED"},
    "Varus": {"damage_type": "MIXED", "has_heavy_cc": True},
    "Ashe": {"damage_type": "AD", "has_heavy_cc": True},
    "Kayle": {"damage_type": "AP"},
    "Volibear": {"damage_type": "MIXED", "is_tank": True, "has_shields": True, "has_heavy_cc": True, "has_heavy_heal": True},
    "Udyr": {"damage_type": "MIXED", "is_tank": True, "has_shields": True, "has_heavy_cc": True},
    "LeeSin": {"damage_type": "AD", "has_shields": True},
    "Zed": {"damage_type": "AD"},
    "Talon": {"damage_type": "AD"},
    "Jinx": {"damage_type": "AD"},
    "Caitlyn": {"damage_type": "AD"},
    "Jhin": {"damage_type": "AD"},
    "Lucian": {"damage_type": "AD"},
    "Ezreal": {"damage_type": "MIXED"},
    "Vayne": {"damage_type": "AD"},
    "Draven": {"damage_type": "AD"},
    "MissFortune": {"damage_type": "AD"},
    "Garen": {"damage_type": "AD", "has_shields": True},
    "Katarina": {"damage_type": "AP"},
    "Akali": {"damage_type": "AP"},
}

# Excluded raw Data Dragon item tags for non-equipment items
_EXCLUDED_RAW_TAGS = {"Consumable", "Trinket", "Vision"}


def normalize_key(value: str) -> str:
    """Normalize a champion name or ID for case/punctuation-insensitive matching."""
    return _NON_ALNUM_RE.sub("", value.lower())


def strip_html(raw: str) -> str:
    """Remove HTML/XML markup from Data Dragon descriptions."""
    if not raw:
        return ""
    text = raw.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    text = _HTML_TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_stat_value(stats_text: str, patterns: list[str]) -> float:
    """Extract the first numeric stat value matching any regex pattern from a <stats> block."""
    for pattern in patterns:
        match = re.search(pattern, stats_text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1).replace(",", "."))
            except ValueError:
                continue
    return 0.0


def parse_item_stats(item_data: dict[str, Any], en_description: str | None = None) -> dict[str, float]:
    """Combine Data Dragon's `stats` dict with numeric values parsed from `<stats>` HTML."""
    raw_stats = item_data.get("stats") or {}
    parsed: dict[str, float] = {
        "ad": float(raw_stats.get("FlatPhysicalDamageMod", 0.0) or 0.0),
        "ap": float(raw_stats.get("FlatMagicDamageMod", 0.0) or 0.0),
        "hp": float(raw_stats.get("FlatHPPoolMod", 0.0) or 0.0),
        "armor": float(raw_stats.get("FlatArmorMod", 0.0) or 0.0),
        "mr": float(raw_stats.get("FlatSpellBlockMod", 0.0) or 0.0),
        "attack_speed": float(raw_stats.get("PercentAttackSpeedMod", 0.0) or 0.0) * 100.0,
        "crit": float(raw_stats.get("FlatCritChanceMod", 0.0) or 0.0) * 100.0,
        "lifesteal": float(raw_stats.get("PercentLifeStealMod", 0.0) or 0.0) * 100.0,
        "move_speed": float(raw_stats.get("FlatMovementSpeedMod", 0.0) or 0.0),
        "lethality": 0.0,
        "armor_pen_pct": 0.0,
        "magic_pen_pct": 0.0,
        "magic_pen_flat": 0.0,
        "tenacity": 0.0,
        "heal_shield_power": 0.0,
        "ability_haste": 0.0,
        "mana_regen": 0.0,
    }

    # Combine <stats> blocks from both localized and English descriptions
    blocks: list[str] = []
    for desc in (item_data.get("description", ""), en_description or ""):
        if not desc:
            continue
        m = _STATS_BLOCK_RE.search(desc)
        blocks.append(strip_html(m.group(1)) if m else strip_html(desc))
    stats_text = " | ".join(blocks)

    if not stats_text:
        return parsed

    if parsed["ad"] == 0.0:
        parsed["ad"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)\s*(?:attack damage|daño de ataque)"],
        )
    if parsed["ap"] == 0.0:
        parsed["ap"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)\s*(?:ability power|poder de habilidad)"],
        )
    if parsed["hp"] == 0.0:
        parsed["hp"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)\s*(?:health|vida)(?!\s*(?:regen|regeneración|%))"],
        )
    if parsed["armor"] == 0.0:
        parsed["armor"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)\s*(?:armor|armadura)(?!\s*(?:penetration|penetración))"],
        )
    if parsed["mr"] == 0.0:
        parsed["mr"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)\s*(?:magic resist|resistencia mágica)"],
        )
    if parsed["attack_speed"] == 0.0:
        parsed["attack_speed"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)%\s*(?:attack speed|velocidad de ataque)"],
        )
    if parsed["crit"] == 0.0:
        parsed["crit"] = _extract_stat_value(
            stats_text,
            [r"(\d+(?:\.\d+)?)%\s*(?:critical strike chance|probabilidad de golpe crítico)"],
        )

    parsed["lethality"] = _extract_stat_value(
        stats_text,
        [r"(\d+(?:\.\d+)?)\s*(?:lethality|letalidad)"],
    )
    parsed["armor_pen_pct"] = _extract_stat_value(
        stats_text,
        [
            r"(\d+(?:\.\d+)?)%\s*(?:armor penetration|penetración de armadura)",
        ],
    )
    parsed["magic_pen_pct"] = _extract_stat_value(
        stats_text,
        [
            r"(\d+(?:\.\d+)?)%\s*(?:magic penetration|penetración de magia|penetración mágica)",
        ],
    )
    parsed["magic_pen_flat"] = _extract_stat_value(
        stats_text,
        [
            r"(?<!%)(\d+(?:\.\d+)?)\s*(?:magic penetration|penetración de magia|penetración mágica)",
        ],
    )
    parsed["tenacity"] = _extract_stat_value(
        stats_text,
        [r"(\d+(?:\.\d+)?)%\s*(?:tenacity|tenacidad)"],
    )
    parsed["heal_shield_power"] = _extract_stat_value(
        stats_text,
        [
            r"(\d+(?:\.\d+)?)%\s*(?:heal and shield power|poder de curación y escudo|potencia de curación y escudo)",
        ],
    )
    parsed["ability_haste"] = _extract_stat_value(
        stats_text,
        [r"(\d+(?:\.\d+)?)\s*(?:ability haste|aceleración de habilidad)"],
    )
    parsed["mana_regen"] = _extract_stat_value(
        stats_text,
        [r"(\d+(?:\.\d+)?)%\s*(?:base mana regen|regeneración de maná base)"],
    )

    return parsed


def is_valid_sr_final_or_boot(
    item_id: str,
    item_data: dict[str, Any],
    all_items: dict[str, Any] | None = None,
) -> bool:
    """Return True if an item is a purchasable Summoner's Rift completed item or Tier-2 boot."""
    maps = item_data.get("maps") or {}
    if not maps.get("11", False):
        return False

    gold = item_data.get("gold") or {}
    if not gold.get("purchasable", False):
        return False

    if item_data.get("inStore") is False:
        return False

    # Exclude champion-specific (Viktor/Gangplank/Kalista/Ornn masterwork) or quest/arena items
    if item_data.get("requiredChampion") or item_data.get("requiredAlly"):
        return False
    if item_data.get("specialRecipe"):
        return False

    raw_tags = set(item_data.get("tags") or [])
    if raw_tags & _EXCLUDED_RAW_TAGS:
        return False

    total_gold = int(gold.get("total", 0) or 0)
    is_boot = "Boots" in raw_tags

    if is_boot:
        # Tier-2 boots cost ~900-1300g and upgrade from basic 300g boots
        has_components = bool(item_data.get("from"))
        return has_components and 900 <= total_gold <= 1400

    # Completed Legendary items cost >= 2000g and do not build into another purchasable SR item
    if total_gold < 2000:
        return False

    into_ids = item_data.get("into") or []
    if into_ids:
        if all_items is None:
            return False
        # Allow if every `into` item is non-purchasable or an Ornn Masterwork / special upgrade
        for target_id in into_ids:
            target = all_items.get(str(target_id))
            if not target:
                continue
            target_maps = target.get("maps") or {}
            target_gold = target.get("gold") or {}
            if (
                target_maps.get("11", False)
                and target_gold.get("purchasable", False)
                and not target.get("requiredAlly")
                and not target.get("requiredChampion")
            ):
                return False

    return True


def tag_item(
    item_data: dict[str, Any],
    en_description: str | None = None,
    en_name: str | None = None,
) -> list[str]:
    """Automatically tag a Summoner's Rift item based on its stats and description.

    Supported tags:
      anti_heal, anti_tank, anti_shield, defensive_ad, defensive_ap, tenacity,
      burst_ap, dps_ad, lethality, bruiser, tank, support.
    """
    parsed = parse_item_stats(item_data, en_description=en_description)
    raw_tags = set(item_data.get("tags") or [])

    combined_text = " ".join(
        filter(
            None,
            [
                item_data.get("name", ""),
                en_name or "",
                strip_html(item_data.get("description", "")),
                strip_html(en_description or ""),
            ],
        )
    ).lower()

    tags: set[str] = set()

    # 1. anti_heal (Grievous Wounds / Heridas Graves)
    if re.search(
        r"grievous wounds|heridas graves|reduces? healing|reduce la curaci[oó]n|reduce curaciones",
        combined_text,
    ):
        tags.add("anti_heal")

    # 2. anti_tank (% armor/MR pen, armor shred, or % max/current health damage)
    has_pct_pen = parsed["armor_pen_pct"] > 0 or parsed["magic_pen_pct"] > 0
    has_anti_tank_passive = bool(
        re.search(
            r"armor penetration|penetraci[oó]n de armadura|magic penetration.*%|"
            r"reduces? (?:target'?s? )?armor|reduce la armadura|shred.*armor|"
            r"%\s*(?:of the target'?s? )?(?:max|maximum|current|bonus)\s*health|"
            r"%\s*de la vida (?:m[aá]xima|actual|adicional)|"
            r"vida m[aá]xima.*da[ñn]o|da[ñn]o.*vida m[aá]xima|"
            r"max health (?:magic |physical )?damage|current health (?:physical )?damage|"
            r"penetraci[oó]n m[aá]gica.*%",
            combined_text,
        )
    )
    if has_pct_pen or has_anti_tank_passive:
        tags.add("anti_tank")

    # 3. anti_shield (shield reduction / breaking shields)
    if re.search(
        r"shield reaver|rompeescudos|reduces? (?:any )?(?:future )?shields?|"
        r"reduce(?:n)? los escudos|destruye.*escudos|shatter.*shields?",
        combined_text,
    ):
        tags.add("anti_shield")

    # 4. defensive_ad (Armor)
    if parsed["armor"] >= 15:
        tags.add("defensive_ad")

    # 5. defensive_ap (Magic Resist)
    if parsed["mr"] >= 15:
        tags.add("defensive_ap")

    # 6. tenacity (Tenacity stat or CC cleanse active like Quicksilver / Mercurial / Mikael's)
    if parsed["tenacity"] > 0 or re.search(
        r"\btenacity\b|\btenacidad\b|"
        r"removes? all crowd control|elimina todos los efectos de control|"
        r"cleanse.*crowd control|quicksilver|mercurial|faj[ií]n de mercurio|"
        r"mikael",
        combined_text,
    ):
        tags.add("tenacity")

    # 7. lethality
    if parsed["lethality"] > 0 or re.search(r"\blethality\b|\bletalidad\b", combined_text):
        tags.add("lethality")

    # 8. support (Heal & Shield power, ally-buffing passives, or mana regen support items)
    is_support_item = (
        parsed["heal_shield_power"] > 0
        or (parsed["mana_regen"] >= 75 and parsed["ap"] <= 70)
        or bool(
            re.search(
                r"heal and shield power|poder de curaci[oó]n y escudo|"
                r"healing or shielding an ally|curar o proteger con escudo a un aliado|"
                r"grant(?:s|ing)? an? allied champion|otorga a un campe[oó]n aliado|"
                r"nearby allied champions|campeones aliados cercanos|"
                r"bound ally|aliado vinculado|vow|promesa del caballero|"
                r"solari|redemption|redenci[oó]n|ardent censer|pebetero ardiente|"
                r"moonstone|piedra lunar|shurelya|mikael|dawncore|echoes of helia",
                combined_text,
            )
        )
    )
    if is_support_item:
        tags.add("support")

    # 9. burst_ap (AP offensive items, excluding pure support-only items with very low AP)
    if parsed["ap"] >= 45 and not (is_support_item and parsed["ap"] < 65):
        tags.add("burst_ap")

    # 10. dps_ad (AD + Attack Speed or Crit, or strong Attack Speed/On-Hit carry items)
    if (
        (parsed["ad"] >= 20 and (parsed["crit"] > 0 or parsed["attack_speed"] >= 15))
        or (parsed["crit"] >= 20 and parsed["attack_speed"] >= 20)
        or (parsed["ad"] >= 50 and parsed["crit"] >= 20)
        or (parsed["attack_speed"] >= 35 and parsed["ap"] == 0 and parsed["hp"] == 0)
    ):
        tags.add("dps_ad")

    # 11. bruiser (AD + defensive stats like HP / Armor / MR / Omnivamp, excluding pure crit ADC items)
    if parsed["ad"] >= 25 and parsed["crit"] == 0 and (
        parsed["hp"] >= 200
        or parsed["armor"] >= 25
        or parsed["mr"] >= 25
        or "Fighter" in raw_tags
    ):
        tags.add("bruiser")

    # 12. tank (Pure defensive items: HP + Armor/MR or high HP/resistances with no AD/AP)
    is_boot = "Boots" in raw_tags
    if (
        not is_boot
        and parsed["ad"] == 0
        and parsed["ap"] == 0
        and not is_support_item
        and (
            (parsed["hp"] >= 200 and (parsed["armor"] >= 25 or parsed["mr"] >= 25))
            or parsed["hp"] >= 550
            or parsed["armor"] >= 55
            or parsed["mr"] >= 55
        )
    ):
        tags.add("tank")

    return sorted(tags)


def build_champion_profile(
    champion_data: dict[str, Any],
    patch: str = "",
    base_url: str = "https://ddragon.leagueoflegends.com",
) -> ChampionProfile:
    """Build a ChampionProfile from Data Dragon's champion entry plus curated overrides."""
    champ_id = str(champion_data.get("id", ""))
    champ_name = str(champion_data.get("name", champ_id))
    tags = list(champion_data.get("tags") or [])
    info = champion_data.get("info") or {}

    attack = int(info.get("attack", 5) or 5)
    defense = int(info.get("defense", 5) or 5)
    magic = int(info.get("magic", 5) or 5)

    # Heuristic defaults from Data Dragon tags + info
    if "Marksman" in tags:
        damage_type: DamageType = "MIXED" if magic >= 6 and attack >= 6 else "AD"
    elif "Mage" in tags and "Assassin" not in tags and "Fighter" not in tags:
        damage_type = "AP"
    elif magic >= attack + 2:
        damage_type = "AP"
    elif attack >= magic + 2:
        damage_type = "AD"
    elif "Assassin" in tags or "Fighter" in tags:
        damage_type = "AP" if magic > attack else "AD"
    elif "Support" in tags:
        damage_type = "AP"
    else:
        damage_type = "MIXED"

    is_tank = "Tank" in tags and (defense >= 7 or tags[0] == "Tank")
    has_heavy_heal = False
    has_heavy_cc = "Tank" in tags and defense >= 7
    has_shields = "Support" in tags and "Mage" in tags

    # Apply curated overrides if available
    override = CHAMPION_OVERRIDES.get(champ_id)
    if override:
        damage_type = override.get("damage_type", damage_type)
        is_tank = override.get("is_tank", is_tank)
        has_heavy_heal = override.get("has_heavy_heal", has_heavy_heal)
        has_heavy_cc = override.get("has_heavy_cc", has_heavy_cc)
        has_shields = override.get("has_shields", has_shields)

    image_full = (champion_data.get("image") or {}).get("full") or f"{champ_id}.png"
    icon_url = f"{base_url}/cdn/{patch}/img/champion/{image_full}" if patch else ""

    return ChampionProfile(
        id=champ_id,
        name=champ_name,
        icon_url=icon_url,
        tags=tags,
        damage_type=damage_type,
        is_tank=is_tank,
        has_heavy_heal=has_heavy_heal,
        has_heavy_cc=has_heavy_cc,
        has_shields=has_shields,
    )


class DataDragonService:
    """Async client for Riot's Data Dragon CDN with Redis/memory caching and auto-tagging."""

    def __init__(
        self,
        cache: CacheService | None = None,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache = cache or CacheService(self.settings.redis_url)
        self._external_client = http_client

    async def _fetch_json(self, url: str) -> Any:
        if self._external_client is not None:
            response = await self._external_client.get(url)
            response.raise_for_status()
            return response.json()

        async with httpx.AsyncClient(timeout=self.settings.ddragon_timeout_seconds) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.json()

    async def get_latest_version(self) -> str:
        """Fetch and cache the latest League of Legends patch version."""
        cache_key = "ddragon:version:latest"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, str) and cached:
            return cached

        versions = await self._fetch_json(f"{self.settings.ddragon_base_url}/api/versions.json")
        if not isinstance(versions, list) or not versions:
            raise RuntimeError("Invalid versions response from Data Dragon")

        latest = str(versions[0])
        await self.cache.set_json(cache_key, latest, ttl_seconds=self.settings.ddragon_cache_ttl_seconds)
        return latest

    async def get_champions_raw(self, locale: str = "es_MX", patch: str | None = None) -> dict[str, Any]:
        """Download and cache champion.json for the given locale (`es_MX` or `en_US`)."""
        version = patch or await self.get_latest_version()
        cache_key = f"ddragon:{version}:{locale}:champions"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, dict) and cached:
            return cached

        url = f"{self.settings.ddragon_base_url}/cdn/{version}/data/{locale}/champion.json"
        payload = await self._fetch_json(url)
        data = payload.get("data", {})
        await self.cache.set_json(cache_key, data, ttl_seconds=self.settings.ddragon_cache_ttl_seconds)
        return data

    async def get_items_raw(self, locale: str = "es_MX", patch: str | None = None) -> dict[str, Any]:
        """Download and cache item.json for the given locale (`es_MX` or `en_US`)."""
        version = patch or await self.get_latest_version()
        cache_key = f"ddragon:{version}:{locale}:items"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, dict) and cached:
            return cached

        url = f"{self.settings.ddragon_base_url}/cdn/{version}/data/{locale}/item.json"
        payload = await self._fetch_json(url)
        data = payload.get("data", {})
        await self.cache.set_json(cache_key, data, ttl_seconds=self.settings.ddragon_cache_ttl_seconds)
        return data

    async def get_champion_summaries(self, locale: str = "es_MX") -> list[ChampionSummary]:
        """Return lightweight champion list with official icons sorted alphabetically."""
        version = await self.get_latest_version()
        champions = await self.get_champions_raw(locale=locale, patch=version)

        summaries: list[ChampionSummary] = []
        for champ_id, data in champions.items():
            image_full = (data.get("image") or {}).get("full") or f"{champ_id}.png"
            summaries.append(
                ChampionSummary(
                    id=str(data.get("id", champ_id)),
                    name=str(data.get("name", champ_id)),
                    title=str(data.get("title", "")),
                    tags=list(data.get("tags") or []),
                    icon_url=f"{self.settings.ddragon_base_url}/cdn/{version}/img/champion/{image_full}",
                )
            )
        summaries.sort(key=lambda c: c.name.lower())
        return summaries

    async def resolve_champion_data(
        self,
        champion_query: str,
        patch: str | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Resolve a champion ID or display name (es_MX or en_US) to its Data Dragon entry."""
        version = patch or await self.get_latest_version()
        champs_es = await self.get_champions_raw(locale="es_MX", patch=version)
        champs_en = await self.get_champions_raw(locale="en_US", patch=version)

        norm_query = normalize_key(champion_query)
        alias_target = CHAMPION_ALIASES.get(norm_query, norm_query)

        # Direct exact ID match first
        if champion_query in champs_es:
            return version, champs_es[champion_query]

        # Normalized match across IDs, es_MX names, and en_US names
        for champ_id, data in champs_es.items():
            en_data = champs_en.get(champ_id, {})
            candidates = {
                normalize_key(champ_id),
                normalize_key(str(data.get("id", ""))),
                normalize_key(str(data.get("name", ""))),
                normalize_key(str(en_data.get("name", ""))),
            }
            if norm_query in candidates or alias_target in candidates:
                return version, data

        raise ValueError(f"Campeón no encontrado en Data Dragon: '{champion_query}'")

    async def get_champion_profile(
        self,
        champion_query: str,
        patch: str | None = None,
    ) -> ChampionProfile:
        """Return the threat profile for a champion by ID or name."""
        version, champ_data = await self.resolve_champion_data(champion_query, patch=patch)
        return build_champion_profile(
            champ_data,
            patch=version,
            base_url=self.settings.ddragon_base_url,
        )

    async def get_champion_profile_by_key(
        self,
        champion_key: int | str,
        patch: str | None = None,
    ) -> ChampionProfile:
        """Resolve a numeric Riot championId (e.g. 222 -> Jinx) via Data Dragon's `key` field."""
        version = patch or await self.get_latest_version()
        champs_es = await self.get_champions_raw(locale="es_MX", patch=version)
        target_key = str(champion_key)
        for data in champs_es.values():
            if str(data.get("key", "")) == target_key:
                return build_champion_profile(
                    data,
                    patch=version,
                    base_url=self.settings.ddragon_base_url,
                )
        raise ValueError(f"Campeón con ID numérico '{champion_key}' no encontrado en Data Dragon")

    async def get_tagged_items(self, patch: str | None = None) -> list[TaggedItem]:
        """Return all valid purchasable Summoner's Rift final items and boots with auto-tags."""
        version = patch or await self.get_latest_version()
        cache_key = f"ddragon:{version}:tagged_items"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, list) and cached:
            return [TaggedItem.model_validate(item) for item in cached]

        items_es = await self.get_items_raw(locale="es_MX", patch=version)
        items_en = await self.get_items_raw(locale="en_US", patch=version)

        tagged_items: list[TaggedItem] = []
        for item_id, item_es in items_es.items():
            if not is_valid_sr_final_or_boot(item_id, item_es, all_items=items_es):
                continue

            item_en = items_en.get(item_id) or {}
            en_desc = item_en.get("description", "")
            en_name = item_en.get("name", item_es.get("name", ""))
            parsed = parse_item_stats(item_es, en_description=en_desc)
            auto_tags = tag_item(item_es, en_description=en_desc, en_name=en_name)
            raw_tags = list(item_es.get("tags") or [])
            gold_total = int((item_es.get("gold") or {}).get("total", 0) or 0)

            tagged_items.append(
                TaggedItem(
                    item_id=str(item_id),
                    name=str(item_es.get("name", en_name)),
                    en_name=str(en_name),
                    description=strip_html(str(item_es.get("description", ""))),
                    icon_url=f"{self.settings.ddragon_base_url}/cdn/{version}/img/item/{item_id}.png",
                    gold=gold_total,
                    is_boots="Boots" in raw_tags,
                    stats={k: float(v) for k, v in (item_es.get("stats") or {}).items()},
                    parsed_stats=parsed,
                    tags=auto_tags,
                    raw_tags=raw_tags,
                )
            )

        tagged_items.sort(key=lambda item: item.item_id)
        await self.cache.set_json(
            cache_key,
            [item.model_dump() for item in tagged_items],
            ttl_seconds=self.settings.ddragon_cache_ttl_seconds,
        )
        return tagged_items

    async def warm_cache(self) -> str:
        """Pre-warm latest version, es_MX/en_US champions & items, and tagged items."""
        version = await self.get_latest_version()
        await self.get_champions_raw(locale="es_MX", patch=version)
        await self.get_champions_raw(locale="en_US", patch=version)
        await self.get_tagged_items(patch=version)
        return version
