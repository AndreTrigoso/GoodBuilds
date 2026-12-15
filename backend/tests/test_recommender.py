"""Unit tests for the deterministic situational build recommendation engine."""

from __future__ import annotations

import pytest

from app.engine.recommender import SituationalRecommender
from app.services.ddragon import DataDragonService


@pytest.mark.asyncio
async def test_recommends_anti_heal_against_soraka_vladimir_aatrox(ddragon_service: DataDragonService):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)

    my_champ = await ddragon_service.get_champion_profile("Jinx", patch=patch)
    enemies = [
        await ddragon_service.get_champion_profile(name, patch=patch)
        for name in ["Aatrox", "Warwick", "Vladimir", "Caitlyn", "Soraka"]
    ]

    result = recommender.recommend(
        patch=patch,
        my_champion=my_champ,
        role="ADC",
        enemy_profiles=enemies,
        items=items,
    )

    assert result.enemy_analysis.heavy_heal_count >= 3
    assert len(result.build) == 6

    anti_heal_items = [item for item in result.build if "anti_heal" in item.tags]
    assert len(anti_heal_items) == 1
    assert anti_heal_items[0].item_id == "3033"  # Mortal Reminder for ADC
    assert "800" in anti_heal_items[0].reason
    assert any("800" in note for note in result.tactical_notes)


@pytest.mark.asyncio
async def test_recommends_anti_heal_for_mage_against_healers(ddragon_service: DataDragonService):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)

    my_champ = await ddragon_service.get_champion_profile("Ahri", patch=patch)
    enemies = [
        await ddragon_service.get_champion_profile(name, patch=patch)
        for name in ["Aatrox", "Briar", "Vladimir", "Caitlyn", "Soraka"]
    ]

    result = recommender.recommend(
        patch=patch,
        my_champion=my_champ,
        role="MID",
        enemy_profiles=enemies,
        items=items,
    )

    anti_heal_items = [item for item in result.build if "anti_heal" in item.tags]
    assert len(anti_heal_items) == 1
    assert anti_heal_items[0].item_id == "3165"  # Morellonomicon for Mage
    assert "Orbe del Olvido" in anti_heal_items[0].reason


@pytest.mark.asyncio
async def test_recommends_defensive_ap_and_mercs_against_4ap_plus_cc(ddragon_service: DataDragonService):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)

    my_champ = await ddragon_service.get_champion_profile("Jinx", patch=patch)
    enemies = [
        await ddragon_service.get_champion_profile(name, patch=patch)
        for name in ["Malphite", "Amumu", "Lissandra", "Jhin", "Morgana"]
    ]

    result = recommender.recommend(
        patch=patch,
        my_champion=my_champ,
        role="ADC",
        enemy_profiles=enemies,
        items=items,
    )

    assert result.enemy_analysis.ap_damage_pct == 80.0
    assert result.enemy_analysis.cc_count >= 4
    assert result.enemy_analysis.cc_level == "HIGH"
    assert len(result.build) == 6

    boots = [item for item in result.build if item.slot_type == "boots"]
    assert len(boots) == 1
    assert boots[0].item_id == "3111"  # Botas de Mercurio

    defensive_ap_legendaries = [
        item for item in result.build if item.slot_type != "boots" and "defensive_ap" in item.tags
    ]
    assert len(defensive_ap_legendaries) >= 1
    # Should also include tenacity/cleanse (Mercurial Scimitar) or Mercury's Treads
    assert any("tenacity" in item.tags for item in result.build)


@pytest.mark.asyncio
async def test_recommends_defensive_ad_steelcaps_and_anti_tank_against_full_ad_tanks(
    ddragon_service: DataDragonService,
):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)

    my_champ = await ddragon_service.get_champion_profile("Jinx", patch=patch)
    enemies = [
        await ddragon_service.get_champion_profile(name, patch=patch)
        for name in ["Sion", "JarvanIV", "Zed", "Caitlyn", "Poppy"]
    ]

    result = recommender.recommend(
        patch=patch,
        my_champion=my_champ,
        role="ADC",
        enemy_profiles=enemies,
        items=items,
    )

    assert result.enemy_analysis.ad_damage_pct == 100.0
    assert result.enemy_analysis.tank_count == 2

    boots = [item for item in result.build if item.slot_type == "boots"]
    assert len(boots) == 1
    assert boots[0].item_id == "3047"  # Punteras de Acero Revestidas

    assert any("defensive_ad" in item.tags and item.slot_type != "boots" for item in result.build)
    anti_tank_items = [item for item in result.build if "anti_tank" in item.tags]
    assert len(anti_tank_items) >= 1
    assert any(item.item_id == "3036" for item in anti_tank_items)  # Lord Dominik's over Mortal Reminder when 0 healers


@pytest.mark.asyncio
async def test_strict_class_compatibility_never_recommends_wrong_class_items(
    ddragon_service: DataDragonService,
):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)

    # Pure ADC should never receive AP or Support items
    jinx = await ddragon_service.get_champion_profile("Jinx", patch=patch)
    enemies = [
        await ddragon_service.get_champion_profile(name, patch=patch)
        for name in ["Malphite", "Amumu", "Lissandra", "Caitlyn", "Soraka"]
    ]
    adc_result = recommender.recommend(
        patch=patch,
        my_champion=jinx,
        role="ADC",
        enemy_profiles=enemies,
        items=items,
    )
    for item in adc_result.build:
        assert "burst_ap" not in item.tags
        assert "support" not in item.tags

    # AD Assassin should never receive AP or Support items
    zed = await ddragon_service.get_champion_profile("Zed", patch=patch)
    assassin_result = recommender.recommend(
        patch=patch,
        my_champion=zed,
        role="MID",
        enemy_profiles=enemies,
        items=items,
    )
    for item in assassin_result.build:
        assert "burst_ap" not in item.tags
        assert "support" not in item.tags
        assert "tank" not in item.tags

    # Pure Mage should never receive AD / Lethality / DPS AD items
    ahri = await ddragon_service.get_champion_profile("Ahri", patch=patch)
    mage_result = recommender.recommend(
        patch=patch,
        my_champion=ahri,
        role="MID",
        enemy_profiles=enemies,
        items=items,
    )
    for item in mage_result.build:
        assert "dps_ad" not in item.tags
        assert "lethality" not in item.tags
        assert "bruiser" not in item.tags


@pytest.mark.asyncio
async def test_build_order_is_sequential_with_boots_second_and_no_late_item_first(
    ddragon_service: DataDragonService,
):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)

    # 1. ADC (Jinx) -> Kraken Slayer / 1st spike in slot 1, Boots in slot 2, no IE (3031) or LDR (3036) in slot 1
    jinx = await ddragon_service.get_champion_profile("Jinx", patch=patch)
    tanks_enemies = [
        await ddragon_service.get_champion_profile(c, patch=patch)
        for c in ["Sion", "Ornn", "Zed", "Caitlyn", "Poppy"]
    ]
    adc_res = recommender.recommend(
        patch=patch,
        my_champion=jinx,
        role="ADC",
        enemy_profiles=tanks_enemies,
        items=items,
    )
    assert [it.buy_order for it in adc_res.build] == [1, 2, 3, 4, 5, 6]
    assert [it.phase for it in adc_res.build] == [
        "Early",
        "Early",
        "Core",
        "Mid Game",
        "Mid Game",
        "Late Game",
    ]
    assert adc_res.build[1].slot_type == "boots"
    assert adc_res.build[0].item_id not in {"3031", "3036", "3033", "3026"}

    # 2. Mage (Ahri) -> Luden's / Lost Chapter item in slot 1, Boots in slot 2, never Rabadon (3089) or Void Staff (3135) in slot 1
    ahri = await ddragon_service.get_champion_profile("Ahri", patch=patch)
    ahri_res = recommender.recommend(
        patch=patch,
        my_champion=ahri,
        role="MID",
        enemy_profiles=tanks_enemies,
        items=items,
    )
    assert [it.buy_order for it in ahri_res.build] == [1, 2, 3, 4, 5, 6]
    assert ahri_res.build[1].slot_type == "boots"
    assert ahri_res.build[0].item_id == "6655"  # Luden's Companion first
    assert ahri_res.build[0].item_id not in {"3089", "3135"}
    # Rabadon should be pushed to Late Game (slot 6) when present
    if any(it.item_id == "3089" for it in ahri_res.build):
        rabadon = next(it for it in ahri_res.build if it.item_id == "3089")
        assert rabadon.buy_order == 6
        assert rabadon.phase == "Late Game"
