"""Shared pytest fixtures with fast offline Data Dragon mocks and in-memory DB."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.database import Base, get_db
from app.dependencies import get_cache_service, get_ddragon_service
from app.main import create_app
from app.services.cache import CacheService
from app.services.ddragon import DataDragonService

MOCK_PATCH = "15.24.1"


def build_mock_champions(locale: str = "es_MX") -> dict[str, Any]:
    """Representative Data Dragon champion.json `data` dictionary (including numeric Riot `key`)."""
    champs = {
        "Jinx": {"id": "Jinx", "key": "222", "name": "Jinx", "title": "La Bala Perdida", "tags": ["Marksman"], "info": {"attack": 9, "defense": 2, "magic": 4, "difficulty": 6}},
        "Caitlyn": {"id": "Caitlyn", "key": "51", "name": "Caitlyn", "title": "La Sheriff de Piltóver", "tags": ["Marksman"], "info": {"attack": 8, "defense": 2, "magic": 2, "difficulty": 6}},
        "Jhin": {"id": "Jhin", "key": "202", "name": "Jhin", "title": "El Virtuoso", "tags": ["Marksman", "Mage"], "info": {"attack": 10, "defense": 2, "magic": 6, "difficulty": 6}},
        "Ahri": {"id": "Ahri", "key": "103", "name": "Ahri", "title": "La Mujer Zorro de Nueve Colas", "tags": ["Mage", "Assassin"], "info": {"attack": 3, "defense": 4, "magic": 8, "difficulty": 5}},
        "Zed": {"id": "Zed", "key": "238", "name": "Zed", "title": "El Maestro de las Sombras", "tags": ["Assassin"], "info": {"attack": 9, "defense": 2, "magic": 1, "difficulty": 7}},
        "Darius": {"id": "Darius", "key": "122", "name": "Darius", "title": "La Mano de Noxus", "tags": ["Fighter", "Tank"], "info": {"attack": 9, "defense": 5, "magic": 1, "difficulty": 2}},
        "Aatrox": {"id": "Aatrox", "key": "266", "name": "Aatrox", "title": "La Espada de los Darkin", "tags": ["Fighter"], "info": {"attack": 8, "defense": 4, "magic": 3, "difficulty": 4}},
        "Vladimir": {"id": "Vladimir", "key": "8", "name": "Vladimir", "title": "El Segador Carmesí", "tags": ["Mage"], "info": {"attack": 2, "defense": 6, "magic": 8, "difficulty": 7}},
        "Soraka": {"id": "Soraka", "key": "16", "name": "Soraka", "title": "La Hija de las Estrellas", "tags": ["Support", "Mage"], "info": {"attack": 2, "defense": 5, "magic": 7, "difficulty": 3}},
        "DrMundo": {"id": "DrMundo", "key": "36", "name": "Dr. Mundo", "title": "El Loco de Zaun", "tags": ["Fighter", "Tank"], "info": {"attack": 5, "defense": 7, "magic": 6, "difficulty": 5}},
        "Briar": {"id": "Briar", "key": "233", "name": "Briar", "title": "El Hambre Contenida", "tags": ["Fighter", "Assassin"], "info": {"attack": 9, "defense": 5, "magic": 3, "difficulty": 3}},
        "Warwick": {"id": "Warwick", "key": "19", "name": "Warwick", "title": "La Ira Desatada de Zaun", "tags": ["Fighter", "Tank"], "info": {"attack": 9, "defense": 5, "magic": 3, "difficulty": 3}},
        "Yuumi": {"id": "Yuumi", "key": "350", "name": "Yuumi", "title": "La Gata Mágica", "tags": ["Support", "Mage"], "info": {"attack": 5, "defense": 1, "magic": 8, "difficulty": 2}},
        "Malphite": {"id": "Malphite", "key": "54", "name": "Malphite", "title": "El Fragmento del Monolito", "tags": ["Tank", "Mage"], "info": {"attack": 5, "defense": 9, "magic": 7, "difficulty": 2}},
        "Amumu": {"id": "Amumu", "key": "32", "name": "Amumu", "title": "La Momia Triste", "tags": ["Tank", "Support"], "info": {"attack": 2, "defense": 6, "magic": 8, "difficulty": 3}},
        "Lissandra": {"id": "Lissandra", "key": "127", "name": "Lissandra", "title": "La Bruja de Hielo", "tags": ["Mage"], "info": {"attack": 2, "defense": 5, "magic": 8, "difficulty": 6}},
        "Morgana": {"id": "Morgana", "key": "25", "name": "Morgana", "title": "La Desolada", "tags": ["Support", "Mage"], "info": {"attack": 1, "defense": 6, "magic": 8, "difficulty": 1}},
        "Lux": {"id": "Lux", "key": "99", "name": "Lux", "title": "La Dama Luminosa", "tags": ["Mage", "Support"], "info": {"attack": 2, "defense": 4, "magic": 9, "difficulty": 5}},
        "Sion": {"id": "Sion", "key": "14", "name": "Sion", "title": "El Coloso No Muerto", "tags": ["Tank", "Fighter"], "info": {"attack": 5, "defense": 9, "magic": 3, "difficulty": 5}},
        "Poppy": {"id": "Poppy", "key": "78", "name": "Poppy", "title": "La Guardiana del Martillo", "tags": ["Tank", "Fighter"], "info": {"attack": 6, "defense": 7, "magic": 2, "difficulty": 6}},
        "JarvanIV": {"id": "JarvanIV", "key": "59", "name": "Jarvan IV", "title": "El Ejemplo de Demacia", "tags": ["Fighter", "Tank"], "info": {"attack": 6, "defense": 8, "magic": 3, "difficulty": 5}},
        "Ornn": {"id": "Ornn", "key": "516", "name": "Ornn", "title": "El Fuego Bajo la Montaña", "tags": ["Tank"], "info": {"attack": 5, "defense": 9, "magic": 3, "difficulty": 5}},
        "Lulu": {"id": "Lulu", "key": "117", "name": "Lulu", "title": "La Hechicera Hada", "tags": ["Support", "Mage"], "info": {"attack": 4, "defense": 5, "magic": 7, "difficulty": 5}},
        "Janna": {"id": "Janna", "key": "40", "name": "Janna", "title": "La Furia de la Tormenta", "tags": ["Support", "Mage"], "info": {"attack": 3, "defense": 5, "magic": 7, "difficulty": 7}},
        "LeeSin": {"id": "LeeSin", "key": "64", "name": "Lee Sin", "title": "El Monje Ciego", "tags": ["Fighter", "Assassin"], "info": {"attack": 8, "defense": 5, "magic": 3, "difficulty": 6}},
        "Thresh": {"id": "Thresh", "key": "412", "name": "Thresh", "title": "El Carcelero Implacable", "tags": ["Support", "Tank"], "info": {"attack": 5, "defense": 6, "magic": 6, "difficulty": 7}},
        "Zeri": {"id": "Zeri", "key": "221", "name": "Zeri", "title": "La Chispa de Zaun", "tags": ["Marksman"], "info": {"attack": 8, "defense": 5, "magic": 3, "difficulty": 6}},
        "Yasuo": {"id": "Yasuo", "key": "157", "name": "Yasuo", "title": "El Imperdonable", "tags": ["Fighter", "Assassin"], "info": {"attack": 8, "defense": 4, "magic": 4, "difficulty": 10}},
        "Kaisa": {"id": "Kaisa", "key": "145", "name": "Kai'Sa", "title": "La Hija del Vacío", "tags": ["Marksman"], "info": {"attack": 8, "defense": 5, "magic": 3, "difficulty": 6}},
    }
    for champ_id, entry in champs.items():
        entry["image"] = {"full": f"{champ_id}.png"}
        if locale == "en_US":
            entry["title"] = f"{champ_id} Title"
    return champs


def build_mock_items(locale: str = "es_MX") -> dict[str, Any]:
    """Representative Data Dragon item.json `data` dictionary (SR items, boots, and filtered edge cases)."""
    is_es = locale == "es_MX"
    return {
        # --- Filtered-out items (must NOT appear in valid SR final items / boots) ---
        "1001": {
            "name": "Botas" if is_es else "Boots",
            "description": "<stats><attention>25</attention> Velocidad de Movimiento</stats>",
            "gold": {"base": 300, "total": 300, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Boots"],
            "into": ["3111", "3047", "3006"],
            "stats": {"FlatMovementSpeedMod": 25},
        },
        "2003": {
            "name": "Poción de Vida" if is_es else "Health Potion",
            "description": "Restaura vida.",
            "gold": {"base": 50, "total": 50, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Consumable"],
            "stats": {},
        },
        "3123": {
            "name": "Llamado del Verdugo" if is_es else "Executioner's Calling",
            "description": "<stats><attention>15</attention> Attack Damage</stats><passive>Grievous Wounds</passive>",
            "gold": {"base": 800, "total": 800, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage"],
            "into": ["3033"],
            "stats": {"FlatPhysicalDamageMod": 15},
        },
        "9999": {
            "name": "Ítem Exclusivo ARAM",
            "description": "<stats><attention>100</attention> Attack Damage</stats>",
            "gold": {"base": 2800, "total": 2800, "purchasable": True},
            "maps": {"11": False, "12": True},
            "tags": ["Damage"],
            "stats": {"FlatPhysicalDamageMod": 100},
        },
        # --- Tier-2 Boots ---
        "3111": {
            "name": "Botas de Mercurio" if is_es else "Mercury's Treads",
            "description": (
                "<stats><attention>20</attention> Resistencia Mágica<br><attention>45</attention> Velocidad de Movimiento<br><attention>30%</attention> Tenacidad</stats>"
                if is_es
                else "<stats><attention>20</attention> Magic Resist<br><attention>45</attention> Move Speed<br><attention>30%</attention> Tenacity</stats>"
            ),
            "gold": {"base": 500, "total": 1200, "purchasable": True},
            "maps": {"11": True},
            "from": ["1001", "1033"],
            "tags": ["Boots", "SpellBlock", "Tenacity"],
            "stats": {"FlatSpellBlockMod": 20, "FlatMovementSpeedMod": 45},
        },
        "3047": {
            "name": "Punteras de Acero Revestidas" if is_es else "Plated Steelcaps",
            "description": (
                "<stats><attention>25</attention> Armadura<br><attention>45</attention> Velocidad de Movimiento</stats> Reduce el daño de ataques básicos."
                if is_es
                else "<stats><attention>25</attention> Armor<br><attention>45</attention> Move Speed</stats> Reduces basic attack damage."
            ),
            "gold": {"base": 500, "total": 1200, "purchasable": True},
            "maps": {"11": True},
            "from": ["1001", "1029"],
            "tags": ["Boots", "Armor"],
            "stats": {"FlatArmorMod": 25, "FlatMovementSpeedMod": 45},
        },
        "3006": {
            "name": "Grebas de Berserker" if is_es else "Berserker's Greaves",
            "description": "<stats><attention>30%</attention> Attack Speed<br><attention>45</attention> Move Speed</stats>",
            "gold": {"base": 500, "total": 1100, "purchasable": True},
            "maps": {"11": True},
            "from": ["1001", "1042"],
            "tags": ["Boots", "AttackSpeed"],
            "stats": {"PercentAttackSpeedMod": 0.30, "FlatMovementSpeedMod": 45},
        },
        "3020": {
            "name": "Botas de Hechicero" if is_es else "Sorcerer's Shoes",
            "description": "<stats><attention>15</attention> Magic Penetration<br><attention>45</attention> Move Speed</stats>",
            "gold": {"base": 500, "total": 1100, "purchasable": True},
            "maps": {"11": True},
            "from": ["1001"],
            "tags": ["Boots", "MagicPenetration"],
            "stats": {"FlatMovementSpeedMod": 45},
        },
        "3158": {
            "name": "Botas Jonias de la Lucidez" if is_es else "Ionian Boots of Lucidity",
            "description": "<stats><attention>10</attention> Ability Haste<br><attention>45</attention> Move Speed</stats>",
            "gold": {"base": 350, "total": 900, "purchasable": True},
            "maps": {"11": True},
            "from": ["1001"],
            "tags": ["Boots", "AbilityHaste"],
            "stats": {"FlatMovementSpeedMod": 45},
        },
        # --- ADC / Marksman items ---
        "3031": {
            "name": "Filo del Infinito" if is_es else "Infinity Edge",
            "description": "<stats><attention>70</attention> Attack Damage<br><attention>25%</attention> Critical Strike Chance</stats>",
            "gold": {"base": 625, "total": 3400, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "CriticalStrike"],
            "stats": {"FlatPhysicalDamageMod": 70, "FlatCritChanceMod": 0.25},
        },
        "6672": {
            "name": "Verdugo de Krakens" if is_es else "Kraken Slayer",
            "description": "<stats><attention>45</attention> Attack Damage<br><attention>40%</attention> Attack Speed</stats>",
            "gold": {"base": 600, "total": 3100, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "AttackSpeed"],
            "stats": {"FlatPhysicalDamageMod": 45, "PercentAttackSpeedMod": 0.40},
        },
        "3046": {
            "name": "Bailarín Espectral" if is_es else "Phantom Dancer",
            "description": "<stats><attention>60%</attention> Attack Speed<br><attention>25%</attention> Critical Strike Chance</stats>",
            "gold": {"base": 600, "total": 2650, "purchasable": True},
            "maps": {"11": True},
            "tags": ["AttackSpeed", "CriticalStrike"],
            "stats": {"PercentAttackSpeedMod": 0.60, "FlatCritChanceMod": 0.25},
        },
        "6676": {
            "name": "La Recaudadora" if is_es else "The Collector",
            "description": "<stats><attention>50</attention> Attack Damage<br><attention>25%</attention> Critical Strike Chance<br><attention>10</attention> Lethality</stats>",
            "gold": {"base": 500, "total": 3000, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "CriticalStrike", "ArmorPenetration"],
            "stats": {"FlatPhysicalDamageMod": 50, "FlatCritChanceMod": 0.25},
        },
        "3033": {
            "name": "Recordatorio Mortal" if is_es else "Mortal Reminder",
            "description": (
                "<stats><attention>35</attention> Daño de Ataque<br><attention>30%</attention> Penetración de Armadura<br><attention>25%</attention> Probabilidad de Golpe Crítico</stats> Infligir daño físico aplica Heridas Graves."
                if is_es
                else "<stats><attention>35</attention> Attack Damage<br><attention>30%</attention> Armor Penetration<br><attention>25%</attention> Critical Strike Chance</stats> Dealing physical damage applies Grievous Wounds."
            ),
            "gold": {"base": 600, "total": 3200, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "CriticalStrike", "ArmorPenetration"],
            "stats": {"FlatPhysicalDamageMod": 35, "FlatCritChanceMod": 0.25},
        },
        "3036": {
            "name": "Recuerdos de Lord Dominik" if is_es else "Lord Dominik's Regards",
            "description": (
                "<stats><attention>35</attention> Daño de Ataque<br><attention>35%</attention> Penetración de Armadura<br><attention>25%</attention> Probabilidad de Golpe Crítico</stats>"
                if is_es
                else "<stats><attention>35</attention> Attack Damage<br><attention>35%</attention> Armor Penetration<br><attention>25%</attention> Critical Strike Chance</stats>"
            ),
            "gold": {"base": 700, "total": 3000, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "CriticalStrike", "ArmorPenetration"],
            "stats": {"FlatPhysicalDamageMod": 35, "FlatCritChanceMod": 0.25},
        },
        "3153": {
            "name": "Espada del Rey Arruinado" if is_es else "Blade of the Ruined King",
            "description": (
                "<stats><attention>40</attention> Daño de Ataque<br><attention>25%</attention> Velocidad de Ataque</stats> Los ataques infligen 8% de la vida actual del objetivo como daño físico adicional."
                if is_es
                else "<stats><attention>40</attention> Attack Damage<br><attention>25%</attention> Attack Speed</stats> Attacks deal 8% current health physical damage on-hit."
            ),
            "gold": {"base": 600, "total": 3200, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "AttackSpeed", "LifeSteal"],
            "stats": {"FlatPhysicalDamageMod": 40, "PercentAttackSpeedMod": 0.25},
        },
        "3156": {
            "name": "Fauces de Malmortius" if is_es else "Maw of Malmortius",
            "description": (
                "<stats><attention>60</attention> Daño de Ataque<br><attention>40</attention> Resistencia Mágica<br><attention>15</attention> Aceleración de Habilidad</stats> Otorga un escudo mágico."
                if is_es
                else "<stats><attention>60</attention> Attack Damage<br><attention>40</attention> Magic Resist<br><attention>15</attention> Ability Haste</stats> Grants a magic shield."
            ),
            "gold": {"base": 600, "total": 3100, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "SpellBlock", "Fighter"],
            "stats": {"FlatPhysicalDamageMod": 60, "FlatSpellBlockMod": 40},
        },
        "3139": {
            "name": "Cimitarra Mercurial" if is_es else "Mercurial Scimitar",
            "description": (
                "<stats><attention>40</attention> Daño de Ataque<br><attention>40</attention> Resistencia Mágica</stats> Activa - Fajín de Mercurio: elimina todos los efectos de control de masas."
                if is_es
                else "<stats><attention>40</attention> Attack Damage<br><attention>40</attention> Magic Resist</stats> Active - Quicksilver: removes all crowd control debuffs."
            ),
            "gold": {"base": 500, "total": 3200, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "SpellBlock", "LifeSteal"],
            "stats": {"FlatPhysicalDamageMod": 40, "FlatSpellBlockMod": 40},
        },
        "3026": {
            "name": "Ángel Guardián" if is_es else "Guardian Angel",
            "description": (
                "<stats><attention>55</attention> Daño de Ataque<br><attention>45</attention> Armadura</stats> Revive al morir."
                if is_es
                else "<stats><attention>55</attention> Attack Damage<br><attention>45</attention> Armor</stats> Revives upon lethal damage."
            ),
            "gold": {"base": 650, "total": 3200, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "Armor"],
            "stats": {"FlatPhysicalDamageMod": 55, "FlatArmorMod": 45},
        },
        # --- AD Assassin & Bruiser items ---
        "3142": {
            "name": "Espada Fantasma de Youmuu" if is_es else "Youmuu's Ghostblade",
            "description": "<stats><attention>55</attention> Attack Damage<br><attention>18</attention> Lethality</stats>",
            "gold": {"base": 600, "total": 2800, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "ArmorPenetration"],
            "stats": {"FlatPhysicalDamageMod": 55},
        },
        "6695": {
            "name": "Colmillo de Serpiente" if is_es else "Serpent's Fang",
            "description": (
                "<stats><attention>55</attention> Daño de Ataque<br><attention>15</attention> Letalidad</stats> Pasiva - Rompeescudos: reduce los escudos de campeones enemigos en un 50%."
                if is_es
                else "<stats><attention>55</attention> Attack Damage<br><attention>15</attention> Lethality</stats> Passive - Shield Reaver: reduces any shields on enemy champions by 50%."
            ),
            "gold": {"base": 625, "total": 2500, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "ArmorPenetration"],
            "stats": {"FlatPhysicalDamageMod": 55},
        },
        "3071": {
            "name": "Cuchilla Oscura" if is_es else "Black Cleaver",
            "description": (
                "<stats><attention>40</attention> Daño de Ataque<br><attention>400</attention> Vida<br><attention>20</attention> Aceleración de Habilidad</stats> Reduce la armadura del objetivo hasta en un 30%."
                if is_es
                else "<stats><attention>40</attention> Attack Damage<br><attention>400</attention> Health<br><attention>20</attention> Ability Haste</stats> Reduces target armor by up to 30%."
            ),
            "gold": {"base": 400, "total": 3000, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "Health", "Fighter"],
            "stats": {"FlatPhysicalDamageMod": 40, "FlatHPPoolMod": 400},
        },
        "6609": {
            "name": "Espada Sierra Quimio-punk" if is_es else "Chempunk Chainsword",
            "description": (
                "<stats><attention>45</attention> Daño de Ataque<br><attention>450</attention> Vida<br><attention>15</attention> Aceleración de Habilidad</stats> Infligir daño físico aplica Heridas Graves."
                if is_es
                else "<stats><attention>45</attention> Attack Damage<br><attention>450</attention> Health<br><attention>15</attention> Ability Haste</stats> Dealing physical damage applies Grievous Wounds."
            ),
            "gold": {"base": 500, "total": 3100, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "Health", "Fighter"],
            "stats": {"FlatPhysicalDamageMod": 45, "FlatHPPoolMod": 450},
        },
        "6333": {
            "name": "Baile de la Muerte" if is_es else "Death's Dance",
            "description": "<stats><attention>60</attention> Attack Damage<br><attention>50</attention> Armor<br><attention>15</attention> Ability Haste</stats>",
            "gold": {"base": 500, "total": 3300, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "Armor", "Fighter"],
            "stats": {"FlatPhysicalDamageMod": 60, "FlatArmorMod": 50},
        },
        "3078": {
            "name": "Fuerza de la Trinidad" if is_es else "Trinity Force",
            "description": "<stats><attention>36</attention> Attack Damage<br><attention>333</attention> Health<br><attention>30%</attention> Attack Speed<br><attention>15</attention> Ability Haste</stats>",
            "gold": {"base": 333, "total": 3333, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Damage", "Health", "AttackSpeed", "Fighter"],
            "stats": {"FlatPhysicalDamageMod": 36, "FlatHPPoolMod": 333, "PercentAttackSpeedMod": 0.30},
        },
        # --- AP / Mage items ---
        "6655": {
            "name": "Compañera de Luden" if is_es else "Luden's Companion",
            "description": "<stats><attention>100</attention> Ability Power<br><attention>600</attention> Mana<br><attention>10</attention> Ability Haste</stats>",
            "gold": {"base": 550, "total": 2850, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "Mana"],
            "stats": {"FlatMagicDamageMod": 100},
        },
        "3089": {
            "name": "Sombrero Mortífero de Rabadon" if is_es else "Rabadon's Deathcap",
            "description": "<stats><attention>130</attention> Ability Power</stats>",
            "gold": {"base": 1100, "total": 3600, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage"],
            "stats": {"FlatMagicDamageMod": 130},
        },
        "4645": {
            "name": "Llamasombría" if is_es else "Shadowflame",
            "description": "<stats><attention>110</attention> Ability Power<br><attention>15</attention> Magic Penetration</stats>",
            "gold": {"base": 750, "total": 3200, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "MagicPenetration"],
            "stats": {"FlatMagicDamageMod": 110},
        },
        "3165": {
            "name": "Morellonomicón" if is_es else "Morellonomicon",
            "description": (
                "<stats><attention>75</attention> Poder de Habilidad<br><attention>350</attention> Vida</stats> Infligir daño mágico aplica Heridas Graves."
                if is_es
                else "<stats><attention>75</attention> Ability Power<br><attention>350</attention> Health</stats> Dealing magic damage applies Grievous Wounds."
            ),
            "gold": {"base": 600, "total": 2950, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "Health"],
            "stats": {"FlatMagicDamageMod": 75, "FlatHPPoolMod": 350},
        },
        "6653": {
            "name": "Tormento de Liandry" if is_es else "Liandry's Torment",
            "description": (
                "<stats><attention>70</attention> Poder de Habilidad<br><attention>300</attention> Vida</stats> Quema al objetivo por 2% de la vida máxima como daño mágico."
                if is_es
                else "<stats><attention>70</attention> Ability Power<br><attention>300</attention> Health</stats> Burns enemies for 2% max health magic damage."
            ),
            "gold": {"base": 800, "total": 3000, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "Health"],
            "stats": {"FlatMagicDamageMod": 70, "FlatHPPoolMod": 300},
        },
        "3135": {
            "name": "Báculo del Vacío" if is_es else "Void Staff",
            "description": (
                "<stats><attention>95</attention> Poder de Habilidad<br><attention>40%</attention> Penetración de Magia</stats>"
                if is_es
                else "<stats><attention>95</attention> Ability Power<br><attention>40%</attention> Magic Penetration</stats>"
            ),
            "gold": {"base": 1050, "total": 3000, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "MagicPenetration"],
            "stats": {"FlatMagicDamageMod": 95},
        },
        "3157": {
            "name": "Reloj de Arena de Zhonya" if is_es else "Zhonya's Hourglass",
            "description": "<stats><attention>105</attention> Ability Power<br><attention>50</attention> Armor</stats>",
            "gold": {"base": 450, "total": 3250, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "Armor"],
            "stats": {"FlatMagicDamageMod": 105, "FlatArmorMod": 50},
        },
        "3102": {
            "name": "Velo de la Banshee" if is_es else "Banshee's Veil",
            "description": "<stats><attention>105</attention> Ability Power<br><attention>40</attention> Magic Resist</stats> Grants a Spell Shield that blocks the next enemy ability.",
            "gold": {"base": 200, "total": 3000, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "SpellBlock"],
            "stats": {"FlatMagicDamageMod": 105, "FlatSpellBlockMod": 40},
        },
        # --- Tank & Support items ---
        "3075": {
            "name": "Cota de Espinas" if is_es else "Thornmail",
            "description": (
                "<stats><attention>150</attention> Vida<br><attention>75</attention> Armadura</stats> Al recibir ataques aplica Heridas Graves."
                if is_es
                else "<stats><attention>150</attention> Health<br><attention>75</attention> Armor</stats> When struck by attacks, applies Grievous Wounds."
            ),
            "gold": {"base": 550, "total": 2450, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Health", "Armor"],
            "stats": {"FlatHPPoolMod": 150, "FlatArmorMod": 75},
        },
        "3110": {
            "name": "Corazón de Hielo" if is_es else "Frozen Heart",
            "description": "<stats><attention>75</attention> Armor<br><attention>400</attention> Mana<br><attention>20</attention> Ability Haste</stats>",
            "gold": {"base": 600, "total": 2500, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Armor", "Mana"],
            "stats": {"FlatArmorMod": 75},
        },
        "2504": {
            "name": "Rookern Kaénico" if is_es else "Kaenic Rookern",
            "description": "<stats><attention>400</attention> Health<br><attention>80</attention> Magic Resist</stats>",
            "gold": {"base": 650, "total": 2900, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Health", "SpellBlock"],
            "stats": {"FlatHPPoolMod": 400, "FlatSpellBlockMod": 80},
        },
        "3068": {
            "name": "Égida de Fuego Solar" if is_es else "Sunfire Aegis",
            "description": "<stats><attention>350</attention> Health<br><attention>50</attention> Armor<br><attention>10</attention> Ability Haste</stats>",
            "gold": {"base": 800, "total": 2700, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Health", "Armor"],
            "stats": {"FlatHPPoolMod": 350, "FlatArmorMod": 50},
        },
        "6617": {
            "name": "Renovador de Piedra Lunar" if is_es else "Moonstone Renewer",
            "description": (
                "<stats><attention>25</attention> Poder de Habilidad<br><attention>200</attention> Vida<br><attention>125%</attention> Regeneración de Maná Base<br><attention>20</attention> Aceleración de Habilidad</stats> Curar o proteger con escudo a un aliado encadena el efecto."
                if is_es
                else "<stats><attention>25</attention> Ability Power<br><attention>200</attention> Health<br><attention>125%</attention> Base Mana Regen<br><attention>20</attention> Ability Haste</stats> Healing or shielding an ally chains the effect."
            ),
            "gold": {"base": 600, "total": 2200, "purchasable": True},
            "maps": {"11": True},
            "tags": ["SpellDamage", "Health", "ManaRegen"],
            "stats": {"FlatMagicDamageMod": 25, "FlatHPPoolMod": 200},
        },
        "3222": {
            "name": "Bendición de Mikael" if is_es else "Mikael's Blessing",
            "description": (
                "<stats><attention>250</attention> Vida<br><attention>12%</attention> Poder de Curación y Escudo<br><attention>100%</attention> Regeneración de Maná Base</stats> Activa: elimina todos los efectos de control de masas de un aliado."
                if is_es
                else "<stats><attention>250</attention> Health<br><attention>12%</attention> Heal and Shield Power<br><attention>100%</attention> Base Mana Regen</stats> Active: removes all crowd control debuffs from an allied champion."
            ),
            "gold": {"base": 600, "total": 2300, "purchasable": True},
            "maps": {"11": True},
            "tags": ["Health", "ManaRegen"],
            "stats": {"FlatHPPoolMod": 250},
        },
    }


def make_mock_ddragon_service() -> DataDragonService:
    """Create a DataDragonService backed by an offline httpx.MockTransport + memory cache."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/api/versions.json"):
            return httpx.Response(200, json=[MOCK_PATCH, "15.23.1"])
        if path.endswith("/es_MX/champion.json"):
            return httpx.Response(200, json={"data": build_mock_champions("es_MX")})
        if path.endswith("/en_US/champion.json"):
            return httpx.Response(200, json={"data": build_mock_champions("en_US")})
        if path.endswith("/es_MX/item.json"):
            return httpx.Response(200, json={"data": build_mock_items("es_MX")})
        if path.endswith("/en_US/item.json"):
            return httpx.Response(200, json={"data": build_mock_items("en_US")})
        return httpx.Response(404, json={"error": f"Unhandled mock URL: {path}"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    cache = CacheService(redis_url=None)
    settings = Settings(database_url="sqlite+aiosqlite:///:memory:", redis_url="")
    return DataDragonService(cache=cache, settings=settings, http_client=client)


@pytest.fixture
def mock_items_es() -> dict[str, Any]:
    return build_mock_items("es_MX")


@pytest.fixture
def mock_items_en() -> dict[str, Any]:
    return build_mock_items("en_US")


@pytest.fixture
def ddragon_service() -> DataDragonService:
    return make_mock_ddragon_service()


@pytest_asyncio.fixture
async def async_session_factory() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    from app.models import ProMatchSnapshot  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.fixture
def api_client(
    ddragon_service: DataDragonService,
    async_session_factory: async_sessionmaker[AsyncSession],
) -> TestClient:
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with async_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ddragon_service] = lambda: ddragon_service
    app.dependency_overrides[get_cache_service] = lambda: ddragon_service.cache

    with TestClient(app) as client:
        yield client
