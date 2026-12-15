"""Unit tests for Data Dragon item auto-tagger, filtering, and champion profiler."""

from __future__ import annotations

import pytest

from app.services.ddragon import (
    DataDragonService,
    is_valid_sr_final_or_boot,
    tag_item,
)


def test_tag_item_anti_heal(mock_items_es, mock_items_en):
    mortal_tags = tag_item(mock_items_es["3033"], en_description=mock_items_en["3033"]["description"])
    morello_tags = tag_item(mock_items_es["3165"], en_description=mock_items_en["3165"]["description"])
    thornmail_tags = tag_item(mock_items_es["3075"], en_description=mock_items_en["3075"]["description"])
    chempunk_tags = tag_item(mock_items_es["6609"], en_description=mock_items_en["6609"]["description"])

    assert "anti_heal" in mortal_tags
    assert "anti_tank" in mortal_tags
    assert "dps_ad" in mortal_tags

    assert "anti_heal" in morello_tags
    assert "burst_ap" in morello_tags

    assert "anti_heal" in thornmail_tags
    assert "defensive_ad" in thornmail_tags
    assert "tank" in thornmail_tags

    assert "anti_heal" in chempunk_tags
    assert "bruiser" in chempunk_tags


def test_tag_item_anti_tank_and_anti_shield(mock_items_es, mock_items_en):
    ldr_tags = tag_item(mock_items_es["3036"], en_description=mock_items_en["3036"]["description"])
    botrk_tags = tag_item(mock_items_es["3153"], en_description=mock_items_en["3153"]["description"])
    liandry_tags = tag_item(mock_items_es["6653"], en_description=mock_items_en["6653"]["description"])
    void_tags = tag_item(mock_items_es["3135"], en_description=mock_items_en["3135"]["description"])
    cleaver_tags = tag_item(mock_items_es["3071"], en_description=mock_items_en["3071"]["description"])
    serpent_tags = tag_item(mock_items_es["6695"], en_description=mock_items_en["6695"]["description"])

    assert "anti_tank" in ldr_tags
    assert "anti_tank" in botrk_tags
    assert "anti_tank" in liandry_tags
    assert "anti_tank" in void_tags
    assert "anti_tank" in cleaver_tags

    assert "anti_shield" in serpent_tags
    assert "lethality" in serpent_tags


def test_tag_item_defensive_tenacity_and_class_tags(mock_items_es, mock_items_en):
    mercs = tag_item(mock_items_es["3111"], en_description=mock_items_en["3111"]["description"])
    steelcaps = tag_item(mock_items_es["3047"], en_description=mock_items_en["3047"]["description"])
    scimitar = tag_item(mock_items_es["3139"], en_description=mock_items_en["3139"]["description"])
    banshee = tag_item(mock_items_es["3102"], en_description=mock_items_en["3102"]["description"])
    zhonya = tag_item(mock_items_es["3157"], en_description=mock_items_en["3157"]["description"])
    kaenic = tag_item(mock_items_es["2504"], en_description=mock_items_en["2504"]["description"])
    moonstone = tag_item(mock_items_es["6617"], en_description=mock_items_en["6617"]["description"])
    mikael = tag_item(mock_items_es["3222"], en_description=mock_items_en["3222"]["description"])

    assert {"defensive_ap", "tenacity"} <= set(mercs)
    assert "defensive_ad" in steelcaps
    assert {"defensive_ap", "tenacity"} <= set(scimitar)
    assert {"defensive_ap", "burst_ap"} <= set(banshee)
    assert {"defensive_ad", "burst_ap"} <= set(zhonya)
    assert {"defensive_ap", "tank"} <= set(kaenic)
    assert "support" in moonstone
    assert {"support", "tenacity"} <= set(mikael)


def test_filter_sr_final_items_and_boots(mock_items_es):
    # Basic boots (300g), consumables, intermediate components, and ARAM-only items must be excluded
    assert is_valid_sr_final_or_boot("1001", mock_items_es["1001"], mock_items_es) is False
    assert is_valid_sr_final_or_boot("2003", mock_items_es["2003"], mock_items_es) is False
    assert is_valid_sr_final_or_boot("3123", mock_items_es["3123"], mock_items_es) is False
    assert is_valid_sr_final_or_boot("9999", mock_items_es["9999"], mock_items_es) is False

    # Tier-2 boots and completed legendary items must pass
    assert is_valid_sr_final_or_boot("3111", mock_items_es["3111"], mock_items_es) is True
    assert is_valid_sr_final_or_boot("3031", mock_items_es["3031"], mock_items_es) is True
    assert is_valid_sr_final_or_boot("3033", mock_items_es["3033"], mock_items_es) is True


@pytest.mark.asyncio
async def test_champion_profiles_and_iconic_healer_overrides(ddragon_service: DataDragonService):
    for champ_query in ("Soraka", "Vladimir", "Aatrox", "Mundo", "Briar", "Warwick", "Yuumi"):
        profile = await ddragon_service.get_champion_profile(champ_query)
        assert profile.has_heavy_heal is True, f"{champ_query} debería tener has_heavy_heal=True"

    mundo = await ddragon_service.get_champion_profile("Mundo")
    assert mundo.id == "DrMundo"
    assert mundo.is_tank is True

    malphite = await ddragon_service.get_champion_profile("Malphite")
    assert malphite.damage_type == "AP"
    assert malphite.is_tank is True
    assert malphite.has_heavy_cc is True

    jinx = await ddragon_service.get_champion_profile("Jinx")
    assert jinx.damage_type == "AD"
    assert jinx.is_tank is False


@pytest.mark.asyncio
async def test_ddragon_service_caching_and_tagged_items(ddragon_service: DataDragonService):
    patch = await ddragon_service.get_latest_version()
    assert patch == "15.24.1"

    tagged = await ddragon_service.get_tagged_items(patch=patch)
    ids = {item.item_id for item in tagged}
    assert "3031" in ids
    assert "3111" in ids
    # Excluded items should not appear
    assert "1001" not in ids
    assert "2003" not in ids
    assert "3123" not in ids
    assert "9999" not in ids

    # Second call should hit cache cleanly
    tagged_cached = await ddragon_service.get_tagged_items(patch=patch)
    assert len(tagged_cached) == len(tagged)
