"""Clash Scout & Real-Time Draft recommendation engine."""

from __future__ import annotations

from typing import Any

from app.schemas.models import (
    ChampionProfile,
    ClashAnalyzeResponse,
    ClashBanRecommendation,
    ClashPickOption,
    ClashPlayerProfile,
    ClashRolePickRecommendation,
    DraftPickEntry,
    DraftState,
    Role,
    ScoutMastery,
    ScoutRank,
    ScoutRecentChamp,
)
from app.services.ddragon import DataDragonService, normalize_key
from app.services.matchup_engine import _compute_lane_stance

STANDARD_ROLES: tuple[Role, ...] = ("TOP", "JUNGLE", "MID", "ADC", "SUPPORT")


def build_demo_clash_payload() -> tuple[list[ClashPlayerProfile], list[ClashPlayerProfile], DraftState]:
    """Return a realistic 5v5 Clash demo scenario ready to evaluate with 1 click."""
    allies = [
        ClashPlayerProfile(
            riot_id="TitanTop#LAS",
            role="TOP",
            rank=ScoutRank(tier="EMERALD", division="II", lp=58, wins=62, losses=51),
            recent_champs=[
                ScoutRecentChamp(champion="Ornn", games=7, wins=5, winrate=71.4),
                ScoutRecentChamp(champion="Darius", games=5, wins=3, winrate=60.0),
                ScoutRecentChamp(champion="Malphite", games=4, wins=3, winrate=75.0),
            ],
            masteries=[
                ScoutMastery(champion="Darius", points=310_000, level=24, last_played_days_ago=2, last_played_date="2026-12-13"),
                ScoutMastery(champion="Ornn", points=195_000, level=17, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Malphite", points=140_000, level=13, last_played_days_ago=5, last_played_date="2026-12-10"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="ShadowJg#LAS",
            role="JUNGLE",
            rank=ScoutRank(tier="DIAMOND", division="IV", lp=34, wins=84, losses=70),
            recent_champs=[
                ScoutRecentChamp(champion="LeeSin", games=8, wins=5, winrate=62.5),
                ScoutRecentChamp(champion="JarvanIV", games=6, wins=4, winrate=66.7),
                ScoutRecentChamp(champion="Warwick", games=4, wins=3, winrate=75.0),
            ],
            masteries=[
                ScoutMastery(champion="LeeSin", points=420_000, level=31, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="JarvanIV", points=210_000, level=18, last_played_days_ago=3, last_played_date="2026-12-12"),
                ScoutMastery(champion="Poppy", points=115_000, level=11, last_played_days_ago=9, last_played_date="2026-12-06"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="ArcaneMid#LAS",
            role="MID",
            rank=ScoutRank(tier="EMERALD", division="I", lp=77, wins=73, losses=59),
            recent_champs=[
                ScoutRecentChamp(champion="Ahri", games=8, wins=6, winrate=75.0),
                ScoutRecentChamp(champion="Lissandra", games=6, wins=4, winrate=66.7),
                ScoutRecentChamp(champion="Lux", games=4, wins=2, winrate=50.0),
            ],
            masteries=[
                ScoutMastery(champion="Ahri", points=355_000, level=27, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Lissandra", points=180_000, level=16, last_played_days_ago=4, last_played_date="2026-12-11"),
                ScoutMastery(champion="Yasuo", points=130_000, level=12, last_played_days_ago=40, last_played_date="2026-11-05"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="HyperADC#LAS",
            role="ADC",
            rank=ScoutRank(tier="DIAMOND", division="III", lp=45, wins=91, losses=74),
            recent_champs=[
                ScoutRecentChamp(champion="Jinx", games=9, wins=7, winrate=77.8),
                ScoutRecentChamp(champion="Kaisa", games=5, wins=3, winrate=60.0),
                ScoutRecentChamp(champion="Zeri", games=4, wins=2, winrate=50.0),
            ],
            masteries=[
                ScoutMastery(champion="Jinx", points=510_000, level=38, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Kaisa", points=290_000, level=22, last_played_days_ago=3, last_played_date="2026-12-12"),
                ScoutMastery(champion="Caitlyn", points=160_000, level=14, last_played_days_ago=12, last_played_date="2026-12-03"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="PeelSup#LAS",
            role="SUPPORT",
            rank=ScoutRank(tier="PLATINUM", division="I", lp=82, wins=55, losses=46),
            recent_champs=[
                ScoutRecentChamp(champion="Thresh", games=7, wins=5, winrate=71.4),
                ScoutRecentChamp(champion="Lulu", games=6, wins=4, winrate=66.7),
                ScoutRecentChamp(champion="Janna", games=4, wins=3, winrate=75.0),
            ],
            masteries=[
                ScoutMastery(champion="Thresh", points=380_000, level=29, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Lulu", points=230_000, level=19, last_played_days_ago=2, last_played_date="2026-12-13"),
                ScoutMastery(champion="Morgana", points=150_000, level=13, last_played_days_ago=18, last_played_date="2026-11-27"),
            ],
        ),
    ]

    enemies = [
        ClashPlayerProfile(
            riot_id="DarkinKing#LAS",
            role="TOP",
            rank=ScoutRank(tier="DIAMOND", division="IV", lp=61, wins=79, losses=64),
            recent_champs=[
                ScoutRecentChamp(champion="Aatrox", games=8, wins=6, winrate=75.0),
                ScoutRecentChamp(champion="Sion", games=5, wins=3, winrate=60.0),
                ScoutRecentChamp(champion="DrMundo", games=3, wins=2, winrate=66.7),
            ],
            masteries=[
                ScoutMastery(champion="Aatrox", points=430_000, level=32, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Sion", points=190_000, level=16, last_played_days_ago=4, last_played_date="2026-12-11"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="MummyDiff#LAS",
            role="JUNGLE",
            rank=ScoutRank(tier="EMERALD", division="I", lp=24, wins=66, losses=58),
            recent_champs=[
                ScoutRecentChamp(champion="Amumu", games=7, wins=5, winrate=71.4),
                ScoutRecentChamp(champion="Briar", games=6, wins=5, winrate=83.3),
                ScoutRecentChamp(champion="Warwick", games=3, wins=2, winrate=66.7),
            ],
            masteries=[
                ScoutMastery(champion="Briar", points=285_000, level=22, last_played_days_ago=2, last_played_date="2026-12-13"),
                ScoutMastery(champion="Amumu", points=210_000, level=18, last_played_days_ago=1, last_played_date="2026-12-14"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="ZedOnly99#LAS",
            role="MID",
            rank=ScoutRank(tier="DIAMOND", division="II", lp=70, wins=102, losses=71),
            recent_champs=[
                ScoutRecentChamp(champion="Zed", games=10, wins=8, winrate=80.0),
                ScoutRecentChamp(champion="Vladimir", games=5, wins=4, winrate=80.0),
                ScoutRecentChamp(champion="Yasuo", games=3, wins=2, winrate=66.7),
            ],
            masteries=[
                ScoutMastery(champion="Zed", points=680_000, level=49, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Vladimir", points=245_000, level=20, last_played_days_ago=3, last_played_date="2026-12-12"),
                ScoutMastery(champion="Yasuo", points=170_000, level=15, last_played_days_ago=14, last_played_date="2026-12-01"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="HeadshotBot#LAS",
            role="ADC",
            rank=ScoutRank(tier="EMERALD", division="II", lp=40, wins=58, losses=52),
            recent_champs=[
                ScoutRecentChamp(champion="Caitlyn", games=8, wins=6, winrate=75.0),
                ScoutRecentChamp(champion="Jhin", games=6, wins=4, winrate=66.7),
            ],
            masteries=[
                ScoutMastery(champion="Caitlyn", points=390_000, level=29, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Jhin", points=260_000, level=21, last_played_days_ago=5, last_played_date="2026-12-10"),
            ],
        ),
        ClashPlayerProfile(
            riot_id="StarHeal#LAS",
            role="SUPPORT",
            rank=ScoutRank(tier="EMERALD", division="III", lp=15, wins=49, losses=45),
            recent_champs=[
                ScoutRecentChamp(champion="Soraka", games=8, wins=6, winrate=75.0),
                ScoutRecentChamp(champion="Morgana", games=6, wins=4, winrate=66.7),
                ScoutRecentChamp(champion="Yuumi", games=3, wins=2, winrate=66.7),
            ],
            masteries=[
                ScoutMastery(champion="Soraka", points=340_000, level=26, last_played_days_ago=1, last_played_date="2026-12-14"),
                ScoutMastery(champion="Morgana", points=275_000, level=22, last_played_days_ago=2, last_played_date="2026-12-13"),
            ],
        ),
    ]

    draft_state = DraftState(
        ally_bans=["Soraka"],
        enemy_bans=["LeeSin"],
        ally_picks=[DraftPickEntry(champion="Jinx", role="ADC")],
        enemy_picks=[
            DraftPickEntry(champion="Aatrox", role="TOP"),
            DraftPickEntry(champion="Amumu", role="JUNGLE"),
        ],
        my_champion="Jinx",
        my_role="ADC",
    )
    return allies, enemies, draft_state


def _format_points(points: int) -> str:
    if points >= 1_000_000:
        return f"{points / 1_000_000:.1f}M"
    if points >= 1_000:
        return f"{round(points / 1_000)}k"
    return str(points)


def _recency_multiplier(days_ago: int | None) -> float:
    if days_ago is None:
        return 0.75
    if days_ago <= 14:
        return 1.0
    if days_ago <= 45:
        return 0.85
    if days_ago <= 120:
        return 0.65
    return 0.45


async def analyze_clash_draft(
    *,
    allies: list[ClashPlayerProfile],
    enemies: list[ClashPlayerProfile],
    draft_state: DraftState | None,
    ddragon: DataDragonService,
    is_demo: bool = False,
) -> ClashAnalyzeResponse:
    """Compute Top 5 bans and Top 2 comfort/matchup/comp picks per open ally role."""
    patch = await ddragon.get_latest_version()
    draft = draft_state or DraftState()

    profile_cache: dict[str, ChampionProfile | None] = {}

    async def _resolve(champ_query: str) -> ChampionProfile | None:
        key = normalize_key(champ_query)
        if not key:
            return None
        if key in profile_cache:
            return profile_cache[key]
        try:
            prof = await ddragon.get_champion_profile(champ_query, patch=patch)
            profile_cache[key] = prof
            return prof
        except ValueError:
            profile_cache[key] = None
            return None

    # Collect unavailable champions (already banned or picked)
    unavailable_ids: set[str] = set()
    for champ_name in list(draft.ally_bans) + list(draft.enemy_bans):
        prof = await _resolve(champ_name)
        if prof:
            unavailable_ids.add(prof.id)
        elif champ_name:
            unavailable_ids.add(champ_name)

    ally_pick_profiles: list[tuple[Role | None, ChampionProfile]] = []
    for entry in draft.ally_picks:
        prof = await _resolve(entry.champion)
        if prof:
            unavailable_ids.add(prof.id)
            ally_pick_profiles.append((entry.role, prof))

    enemy_pick_profiles: list[tuple[Role | None, ChampionProfile]] = []
    for entry in draft.enemy_picks:
        prof = await _resolve(entry.champion)
        if prof:
            unavailable_ids.add(prof.id)
            enemy_pick_profiles.append((entry.role, prof))

    # Build ally comp state for counter/balance evaluation
    ally_has_immobile_carry = any(
        "Marksman" in p.tags or ("Mage" in p.tags and not p.is_tank)
        for _, p in ally_pick_profiles
    )
    ally_ad_count = sum(1 for _, p in ally_pick_profiles if p.damage_type == "AD")
    ally_ap_count = sum(1 for _, p in ally_pick_profiles if p.damage_type == "AP")
    ally_has_frontline = any(
        p.is_tank or "Fighter" in p.tags for _, p in ally_pick_profiles
    )
    ally_has_cc = any(p.has_heavy_cc for _, p in ally_pick_profiles)

    # 1. Compute Top 5 Recommended Bans from enemy pools
    enemy_picked_roles: set[Role] = {r for r, _ in enemy_pick_profiles if r is not None}
    ban_candidates: dict[str, tuple[float, ClashBanRecommendation]] = {}

    for enemy in enemies:
        role_already_picked = enemy.role is not None and enemy.role in enemy_picked_roles
        recent_map: dict[str, ScoutRecentChamp] = {}
        for rc in enemy.recent_champs:
            prof = await _resolve(rc.champion)
            if prof:
                recent_map[prof.id] = rc

        mastery_map: dict[str, ScoutMastery] = {}
        for mast in enemy.masteries:
            prof = await _resolve(mast.champion)
            if prof:
                mastery_map[prof.id] = mast

        candidate_ids = set(recent_map.keys()) | set(mastery_map.keys())
        for cid in candidate_ids:
            if cid in unavailable_ids:
                continue
            prof = await _resolve(cid)
            if prof is None:
                continue

            rc = recent_map.get(cid)
            mast = mastery_map.get(cid)

            recent_score = 0.0
            if rc:
                recent_score = min(
                    38.0,
                    (rc.games * 2.8) + max(0.0, rc.winrate - 45.0) * 0.35,
                )

            mastery_score = 0.0
            if mast:
                raw_m = min(26.0, (mast.points / 25_000.0))
                mastery_score = raw_m * _recency_multiplier(mast.last_played_days_ago)

            counter_score = 0.0
            counter_notes: list[str] = []
            if ally_has_immobile_carry and "Assassin" in prof.tags:
                counter_score += 12.0
                counter_notes.append("amenaza directa de asesinato contra tus carries")
            if prof.has_heavy_heal:
                counter_score += 6.0
                counter_notes.append("curación difícil de cortar")
            if prof.has_heavy_cc:
                counter_score += 5.0
                counter_notes.append("fuerte control de masas/iniciación")

            # Check lane bullying against revealed ally picks
            for ally_role, ally_prof in ally_pick_profiles:
                if enemy.role and ally_role and enemy.role == ally_role:
                    stance, _ = _compute_lane_stance(prof, ally_prof, ally_role)
                    if stance == "Agresivo":
                        counter_score += 9.0
                        counter_notes.append(f"presiona fuerte en línea a {ally_prof.name}")

            raw_priority = 15.0 + recent_score + mastery_score + counter_score
            if role_already_picked:
                # Heavily discount bans for enemy roles that have already locked in a champion
                raw_priority *= 0.45
            priority = round(min(99.5, raw_priority), 1)

            reason_parts: list[str] = []
            if rc:
                reason_parts.append(f"{rc.games} partidas recientes ({rc.winrate:.0f}% WR)")
            if mast:
                recency_str = (
                    f", jugado hace {mast.last_played_days_ago}d"
                    if mast.last_played_days_ago is not None
                    else ""
                )
                reason_parts.append(f"{_format_points(mast.points)} maestría{recency_str}")
            if counter_notes:
                reason_parts.append(counter_notes[0])

            reason_text = (
                f"Pick prioritario de {enemy.riot_id}: " + " · ".join(reason_parts) + "."
                if reason_parts
                else f"Campeón de comodidad de {enemy.riot_id}."
            )

            rec = ClashBanRecommendation(
                champion_id=prof.id,
                champion_name=prof.name,
                icon_url=prof.icon_url,
                target_player=enemy.riot_id,
                priority_score=priority,
                reason=reason_text,
            )

            prev = ban_candidates.get(prof.id)
            if prev is None or priority > prev[0]:
                ban_candidates[prof.id] = (priority, rec)

    sorted_bans = [
        entry[1]
        for entry in sorted(
            ban_candidates.values(),
            key=lambda x: (-x[0], x[1].champion_id),
        )[:5]
    ]

    # 2. Compute Composition Notes
    comp_notes: list[str] = []
    if ally_pick_profiles:
        picked_names = ", ".join(p.name for _, p in ally_pick_profiles)
        if ally_ad_count >= 2 and ally_ap_count == 0:
            comp_notes.append(
                f"Composición aliada ({picked_names}) con mucho daño físico: prioriza al menos 1–2 picks de daño AP."
            )
        elif ally_ap_count >= 2 and ally_ad_count == 0:
            comp_notes.append(
                f"Composición aliada ({picked_names}) muy cargada a AP: añade daño AD sostenido."
            )
        if not ally_has_frontline:
            comp_notes.append(
                "Aún falta línea frontal (Tanque/Luchador) para proteger a tus carries en peleas de equipo."
            )
        if not ally_has_cc:
            comp_notes.append(
                "Falta iniciación / CC duro confiable para abrir peleas o frenar al rival."
            )
    else:
        comp_notes.append(
            "Draft inicial: prioriza confort de tu equipo y bloquea los OTPs/picks calientes del rival."
        )

    # 3. Compute Top 2 Picks per open ally role from each player's own pool
    picked_roles: set[Role] = {r for r, _ in ally_pick_profiles if r is not None}
    recommended_picks: list[ClashRolePickRecommendation] = []

    for idx, ally in enumerate(allies):
        role: Role = ally.role or STANDARD_ROLES[idx % len(STANDARD_ROLES)]
        if role in picked_roles:
            continue

        recent_map = {}
        for rc in ally.recent_champs:
            prof = await _resolve(rc.champion)
            if prof:
                recent_map[prof.id] = rc

        mastery_map = {}
        for mast in ally.masteries:
            prof = await _resolve(mast.champion)
            if prof:
                mastery_map[prof.id] = mast

        pool_ids = [cid for cid in (set(recent_map.keys()) | set(mastery_map.keys())) if cid not in unavailable_ids]
        options: list[ClashPickOption] = []

        for cid in pool_ids:
            prof = await _resolve(cid)
            if prof is None:
                continue

            rc = recent_map.get(cid)
            mast = mastery_map.get(cid)

            # (a) Comfort score (0..100)
            comfort = 45.0
            if rc:
                comfort += min(32.0, (rc.games * 3.5) + max(0.0, rc.winrate - 45.0) * 0.4)
            if mast:
                comfort += min(23.0, (mast.points / 18_000.0)) * _recency_multiplier(mast.last_played_days_ago)
            comfort = round(min(99.0, comfort), 1)

            # (b) Matchup score vs revealed enemy picks (0..100)
            matchup = 68.0
            matchup_note = ""
            direct_enemy = next(
                (ep for er, ep in enemy_pick_profiles if er == role),
                None,
            )
            if direct_enemy is not None:
                stance, _ = _compute_lane_stance(prof, direct_enemy, role)
                if stance == "Agresivo":
                    matchup = 88.0
                    matchup_note = f"buena presión temprana contra {direct_enemy.name}"
                elif stance == "Controlado (Trades Cortos)":
                    matchup = 74.0
                    matchup_note = f"línea estable frente a {direct_enemy.name}"
                else:
                    matchup = 56.0
                    matchup_note = f"escala seguro ante {direct_enemy.name}"
            elif enemy_pick_profiles:
                enemy_has_divers = any("Assassin" in ep.tags or "Fighter" in ep.tags for _, ep in enemy_pick_profiles)
                enemy_has_tanks = any(ep.is_tank for _, ep in enemy_pick_profiles)
                if enemy_has_divers and (prof.has_heavy_cc or prof.has_shields):
                    matchup += 12.0
                    matchup_note = "aporta peel/CC frente al dive enemigo"
                if enemy_has_tanks and ("Marksman" in prof.tags or prof.damage_type == "MIXED"):
                    matchup += 8.0
                    matchup_note = matchup_note or "escala muy bien contra la línea frontal rival"
            matchup = round(min(99.0, matchup), 1)

            # (c) Composition balance score (0..100)
            comp = 65.0
            comp_reasons: list[str] = []
            if ally_ad_count >= 1 and ally_ap_count == 0 and prof.damage_type == "AP":
                comp += 18.0
                comp_reasons.append("equilibra daño mágico (AP)")
            elif ally_ap_count >= 1 and ally_ad_count == 0 and prof.damage_type == "AD":
                comp += 18.0
                comp_reasons.append("aporta daño físico (AD)")
            if not ally_has_frontline and (prof.is_tank or "Fighter" in prof.tags):
                comp += 14.0
                comp_reasons.append("suma frontline sólida")
            if not ally_has_cc and prof.has_heavy_cc:
                comp += 12.0
                comp_reasons.append("añade engage/CC duro")
            comp = round(min(99.0, comp), 1)

            total = round((comfort * 0.45) + (matchup * 0.30) + (comp * 0.25), 1)

            bits: list[str] = []
            if rc:
                bits.append(f"{rc.games} partidas recientes ({rc.winrate:.0f}% WR)")
            elif mast:
                bits.append(f"{_format_points(mast.points)} maestría")
            if matchup_note:
                bits.append(matchup_note)
            if comp_reasons:
                bits.append(" y ".join(comp_reasons))

            reason = " · ".join(bits).capitalize() + "." if bits else "Opción sólida de tu pool de comodidad."

            options.append(
                ClashPickOption(
                    champion_id=prof.id,
                    champion_name=prof.name,
                    icon_url=prof.icon_url,
                    comfort_score=comfort,
                    matchup_score=matchup,
                    comp_score=comp,
                    total_score=total,
                    reason=reason,
                )
            )

        options.sort(key=lambda o: (-o.total_score, o.champion_id))
        recommended_picks.append(
            ClashRolePickRecommendation(
                role=role,
                player_riot_id=ally.riot_id,
                options=options[:2],
            )
        )

    return ClashAnalyzeResponse(
        patch=patch,
        is_demo=is_demo,
        allies=allies,
        enemies=enemies,
        draft_state=draft,
        recommended_bans=sorted_bans,
        recommended_picks=recommended_picks,
        comp_notes=comp_notes,
    )
