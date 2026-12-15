"""Laning Phase & Jungle Pathing tactical matchup engine."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.schemas.models import (
    ChampionProfile,
    EarlyStance,
    EngageWindow,
    JungleMatchupGuide,
    LaneMatchupGuide,
    MatchupGuide,
    MatchupOpponent,
    Role,
    ScuttleVerdict,
)

ROLE_TO_STANDARD_INDEX: dict[Role, int] = {
    "TOP": 0,
    "JUNGLE": 1,
    "MID": 2,
    "ADC": 3,
    "SUPPORT": 4,
}

# Early-game power rating (1 = weak/scaling early, 5 = dominant lane bully / early duelist)
# and range flag ("ranged" | "melee") for iconic champions.
EARLY_COMBAT_PROFILES: dict[str, tuple[int, str]] = {
    # Top laners
    "Darius": (5, "melee"),
    "Renekton": (5, "melee"),
    "Pantheon": (5, "melee"),
    "Sett": (5, "melee"),
    "Olaf": (5, "melee"),
    "Warwick": (5, "melee"),
    "Rumble": (5, "melee"),
    "Riven": (4, "melee"),
    "Aatrox": (4, "melee"),
    "Fiora": (4, "melee"),
    "Irelia": (4, "melee"),
    "Mordekaiser": (4, "melee"),
    "Illaoi": (4, "melee"),
    "Poppy": (4, "melee"),
    "Volibear": (5, "melee"),
    "Trundle": (4, "melee"),
    "Gnar": (4, "ranged"),
    "Kennen": (4, "ranged"),
    "Jayce": (5, "ranged"),
    "Teemo": (4, "ranged"),
    "Garen": (3, "melee"),
    "Camille": (3, "melee"),
    "Jax": (3, "melee"),
    "Shen": (4, "melee"),
    "Ornn": (3, "melee"),
    "Sion": (3, "melee"),
    "Malphite": (2, "melee"),
    "KSante": (3, "melee"),
    "TahmKench": (4, "melee"),
    "Chogath": (2, "melee"),
    "DrMundo": (1, "melee"),
    "Kayle": (1, "melee"),
    "Nasus": (1, "melee"),
    "Gwen": (2, "melee"),
    "Vladimir": (2, "ranged"),
    # Mid laners
    "LeBlanc": (5, "ranged"),
    "Syndra": (4, "ranged"),
    "Orianna": (4, "ranged"),
    "Ahri": (3, "ranged"),
    "Lux": (4, "ranged"),
    "Viktor": (4, "ranged"),
    "Hwei": (4, "ranged"),
    "Xerath": (4, "ranged"),
    "Brand": (4, "ranged"),
    "Lissandra": (3, "ranged"),
    "Neeko": (4, "ranged"),
    "Annie": (3, "ranged"),
    "TwistedFate": (3, "ranged"),
    "Zed": (3, "melee"),
    "Talon": (5, "melee"),
    "Qiyana": (4, "melee"),
    "Yasuo": (4, "melee"),
    "Yone": (3, "melee"),
    "Akali": (3, "melee"),
    "Fizz": (3, "melee"),
    "Sylas": (4, "melee"),
    "Ekko": (3, "melee"),
    "Diana": (3, "melee"),
    "Katarina": (2, "melee"),
    "Galio": (3, "melee"),
    "Veigar": (1, "ranged"),
    "Malzahar": (2, "ranged"),
    "Kassadin": (1, "melee"),
    "AurelionSol": (1, "ranged"),
    "Ryze": (2, "ranged"),
    "Azir": (2, "ranged"),
    "Swain": (3, "ranged"),
    # ADCs
    "Draven": (5, "ranged"),
    "Caitlyn": (5, "ranged"),
    "Lucian": (5, "ranged"),
    "Kalista": (5, "ranged"),
    "MissFortune": (4, "ranged"),
    "Varus": (4, "ranged"),
    "Ashe": (4, "ranged"),
    "Jhin": (4, "ranged"),
    "Tristana": (4, "ranged"),
    "Ezreal": (3, "ranged"),
    "Kaisa": (3, "ranged"),
    "Xayah": (3, "ranged"),
    "Samira": (3, "ranged"),
    "Sivir": (3, "ranged"),
    "Jinx": (2, "ranged"),
    "Vayne": (2, "ranged"),
    "Zeri": (2, "ranged"),
    "KogMaw": (2, "ranged"),
    "Smolder": (1, "ranged"),
    "Twitch": (2, "ranged"),
    "Aphelios": (2, "ranged"),
    "Nilah": (2, "melee"),
    # Supports
    "Karma": (5, "ranged"),
    "Nautilus": (5, "melee"),
    "Leona": (5, "melee"),
    "Pyke": (5, "melee"),
    "Blitzcrank": (4, "melee"),
    "Thresh": (4, "ranged"),
    "Alistar": (3, "melee"),
    "Rell": (4, "melee"),
    "Rakan": (3, "melee"),
    "Braum": (3, "melee"),
    "Lulu": (4, "ranged"),
    "Nami": (4, "ranged"),
    "Zyra": (4, "ranged"),
    "Morgana": (3, "ranged"),
    "Janna": (3, "ranged"),
    "Soraka": (3, "ranged"),
    "Senna": (4, "ranged"),
    "Seraphine": (3, "ranged"),
    "Milio": (2, "ranged"),
    "Sona": (1, "ranged"),
    "Yuumi": (1, "ranged"),
    "Taric": (2, "melee"),
}

# Curated database of ~60+ iconic lane champions' key abilities to bait & punish in early game.
KEY_ABILITIES_TO_PUNISH: dict[str, dict[str, str]] = {
    # --- MID ---
    "Zed": {
        "ability_name": "W — Sombra Viviente",
        "cooldown_early": "~20s en early",
        "punish_action": "Apenas gaste su W para pokear o farmear, pierde su único escape y gran parte de su combo: presiona la oleada y fuerza un trade largo durante esos 15–20 segundos.",
    },
    "Ahri": {
        "ability_name": "E — Encanto",
        "cooldown_early": "~12s en early",
        "punish_action": "Juega detrás de tus súbditos para bloquear el Encanto. En cuanto falle su E, avanza para ganar el intercambio porque pierde su herramienta principal de peel y burst.",
    },
    "Lux": {
        "ability_name": "Q — Hechizo Luminoso",
        "cooldown_early": "~11s en early",
        "punish_action": "Esquiva su Q con movimiento lateral (no te quedes detrás de un solo súbdito). Cuando la falle, queda totalmente vulnerable: busca all-in o zoneo agresivo.",
    },
    "Yasuo": {
        "ability_name": "W — Muro de Viento (y Pasiva de escudo)",
        "cooldown_early": "~25s en early",
        "punish_action": "Rómpele primero el escudo pasivo con un autoataque y baitea su Muro de Viento. Sin su W tienes una ventana enorme de 25 segundos para castigarlo con proyectiles y CC.",
    },
    "Yone": {
        "ability_name": "E — Alma Desatada (y Q3 cargada)",
        "cooldown_early": "~22s en early",
        "punish_action": "Respeta cuando tenga Q3 cargada. Apenas regrese de su E, tiene más de 20 segundos sin su herramienta de trade seguro: castígalo mientras intenta farmear.",
    },
    "Syndra": {
        "ability_name": "E — Dispersar a los Débiles",
        "cooldown_early": "~17s en early",
        "punish_action": "Evita alinearte con sus esferas en el suelo. Si gasta su E para empujarte o falla el stun, no tiene movilidad: busca un trade decisivo de inmediato.",
    },
    "Orianna": {
        "ability_name": "Q/W — Posición de la Bola",
        "cooldown_early": "~6–7s en early",
        "punish_action": "Cuando mande la bola lejos para limpiar oleada o fallar su W, aprovecha su alto coste de maná y entra en rango antes de que pueda reposicionarla.",
    },
    "Viktor": {
        "ability_name": "W — Campo Gravitatorio",
        "cooldown_early": "~17s en early",
        "punish_action": "Tradéale cuando use su E en la oleada y baitea su W sin quedarte dentro. Sin Campo Gravitatorio es inmóvil y muy castigable en intercambios prolongados.",
    },
    "Vladimir": {
        "ability_name": "W — Estanque Sangriento (y Q carmesí)",
        "cooldown_early": "~28s en early",
        "punish_action": "Retrocede cuando su barra roja de Q empoderada esté llena. Si logras forzar su W (Estanque Sangriento), pierde 20% de su vida actual y queda sin escape por 28 segundos.",
    },
    "Lissandra": {
        "ability_name": "E — Sendero Glacial",
        "cooldown_early": "~24s en early",
        "punish_action": "Si utiliza su E agresivamente para acercarse o limpiar oleada, queda sin escapatoria durante más de 20 segundos: coordina un gank o castígalo en trades extendidos.",
    },
    "Sylas": {
        "ability_name": "E — Fuga / Rapto",
        "cooldown_early": "~13s en early",
        "punish_action": "Quédate detrás de tus súbditos para evitar las cadenas de E2. Si falla su E, entra en trade corto antes de que pueda curarse repetidamente con W.",
    },
    "Fizz": {
        "ability_name": "E — Juguetón / Bromista",
        "cooldown_early": "~16s en early",
        "punish_action": "No lances tu CC principal hasta que haya bajado de su tridente (E). Apenas gaste su E para acercarse o farmear, castígalo al caer porque pierde su invulnerabilidad y escape.",
    },
    "Akali": {
        "ability_name": "W — Manto Crepuscular",
        "cooldown_early": "~20s en early",
        "punish_action": "Aléjate del humo mientras dure su W para no regalar trades gratis. Cuando se disipe, tienes 20 segundos de ventana real para tradear y denegarle súbditos.",
    },
    "LeBlanc": {
        "ability_name": "W — Distorsión",
        "cooldown_early": "~15s en early",
        "punish_action": "Si usa su W sobre la oleada para pushear o falla el daño, pierde tanto su movilidad como su principal fuente de burst en early: devuélvele el trade de inmediato.",
    },
    "Katarina": {
        "ability_name": "E — Shunpo (y posición de dagas)",
        "cooldown_early": "~14s sin reset",
        "punish_action": "Nunca te pares encima de las dagas que caen al suelo. Si salta sin recoger daga para escapar o farmear, castígala mientras Shunpo está en enfriamiento.",
    },
    "Veigar": {
        "ability_name": "E — Horizonte de Sucesos",
        "cooldown_early": "~20s en early",
        "punish_action": "Baitea su jaula (E) amagando hacia adelante. Una vez gastada, Veigar no tiene defensa ni movilidad por 20 segundos: presiona all-in o zónalo de la experiencia.",
    },
    "Brand": {
        "ability_name": "Q — Abrasar (requiere marca de fuego)",
        "cooldown_early": "~8s en early",
        "punish_action": "Si te alcanza con W o E, cúbrete detrás de los súbditos para que su Q no te aturda. Cuando falle Q o W, tradéale fuerte antes de que recupere su combo.",
    },
    "Xerath": {
        "ability_name": "E — Orbe Impactante",
        "cooldown_early": "~13s en early",
        "punish_action": "No te quedes encima de tu oleada para obligarlo a elegir entre pokear o pushear. Si falla su E, acorta distancia sin miedo porque carece de movilidad.",
    },
    "Hwei": {
        "ability_name": "Libro E (EQ / EE — Control de masas)",
        "cooldown_early": "~12–13s en early",
        "punish_action": "Todas sus habilidades de CC comparten el enfriamiento de la tecla E. Apenas use cualquier hechizo morado (EQ/EW/EE), entra agresivamente porque no tendrá forma de frenarte.",
    },
    "Malzahar": {
        "ability_name": "Pasiva — Alteración del Vacío (Escudo anti-CC)",
        "cooldown_early": "~30s en early",
        "punish_action": "Quítale primero el escudo pasivo con un autoataque o habilidad barata y mata sus entes del vacío (W) con AoE para frenar su push y abrir ventana de all-in.",
    },
    "Annie": {
        "ability_name": "Pasiva — Piromanía (4 cargas de Stun)",
        "cooldown_early": "Depende de cargas",
        "punish_action": "Revisa siempre su barra blanca bajo la vida. Cuando gaste su stun en un súbdito o tras un trade corto y vuelva a 0–1 cargas, presiona inmediatamente.",
    },
    "Talon": {
        "ability_name": "W — Rastrillo (2.º golpe)",
        "cooldown_early": "~9s en early",
        "punish_action": "Esquiva la vuelta de sus cuchillas (W2) para evitar que active su sangrado pasivo a nivel 2. Cuando gaste W en la oleada, castígalo a rango.",
    },
    "TwistedFate": {
        "ability_name": "W — Escoge una Carta",
        "cooldown_early": "~6s en early",
        "punish_action": "Cuando use Carta Azul en un súbdito para recuperar maná, entra en trade inmediato porque pierde su carta dorada de stun durante 6 segundos.",
    },
    # --- TOP ---
    "Darius": {
        "ability_name": "E — Aprehender (y borde exterior de Q)",
        "cooldown_early": "~24s en early",
        "punish_action": "Nunca te dejes enganchar gratis ni le regales 5 acumulaciones de Hemorragia. Si falla su E (24s CD), tienes ventana para trades cortos; si lanza Q, entra al círculo interior para evitar su curación y daño completo.",
    },
    "Aatrox": {
        "ability_name": "Q — La Espada Darkin y E — Deslizamiento Sombrío",
        "cooldown_early": "~14s Q / ~9s E",
        "punish_action": "Cuando su Q entre en enfriamiento completo (tras Q3 o al vencer el temporizador) pierde casi todo su daño: busca trade agresivo en esa ventana y entra hacia él en Q1/Q2 para esquivar el borde crítico.",
    },
    "Mordekaiser": {
        "ability_name": "E — Garra de la Muerte",
        "cooldown_early": "~18s en early",
        "punish_action": "Muévete de costado para esquivar su E y pelea dentro de tus súbditos para que su Q no te pegue daño aislado. Si falla su E, gana el trade antes de que active su pasiva.",
    },
    "Renekton": {
        "ability_name": "E — Cortar y Trocear (y barra de Furia >50)",
        "cooldown_early": "~16s en early",
        "punish_action": "Respeta sus trades cuando tenga >50 de Furia roja. Apenas gaste E y W en un intercambio o para farmear, su enfriamiento largo te permite devolverle el daño y zonearlo.",
    },
    "Jax": {
        "ability_name": "E — Contraataque",
        "cooldown_early": "~15s en early",
        "punish_action": "No le pegues autoataques mientras gira el farol (E). Apenas termine su Contraataque, queda 15 segundos sin evasión ni stun: castígalo de inmediato.",
    },
    "Camille": {
        "ability_name": "E — Tiro de Gancho (y escudo pasivo)",
        "cooldown_early": "~16s en early",
        "punish_action": "Aléjate de los muros para tener tiempo de esquivar su E. Si falla el gancho o gasta su escudo pasivo, pierde su principal herramienta de engage y escape.",
    },
    "Fiora": {
        "ability_name": "W — Estocada (Parry)",
        "cooldown_early": "~24s en early",
        "punish_action": "Si tienes un CC predecible, baitea primero su W. Sin Estocada durante 24 segundos pierde su duelo contra CC y puedes castigarla sin miedo; reinicia marcas frontales saliendo de rango.",
    },
    "Sett": {
        "ability_name": "W — Haymaker (escudo + daño verdadero)",
        "cooldown_early": "~18s en early",
        "punish_action": "Haz trades cortos y guarda tu desplazamiento o movimiento lateral para salir de la línea central blanca de su W. Sin W y E, Sett pierde su herramienta de vuelta en duelos.",
    },
    "Illaoi": {
        "ability_name": "E — Prueba de Espíritu",
        "cooldown_early": "~16s en early",
        "punish_action": "Toda la fase de líneas de Illaoi depende de acertar su E. Juega detrás de súbditos y, en cuanto falle su E, ve all-in inmediatamente porque pierde más de la mitad de su presión.",
    },
    "Garen": {
        "ability_name": "W — Coraje (y Q para limpiar slows)",
        "cooldown_early": "~23s W en early",
        "punish_action": "No gastes tu burst fuerte mientras tenga su escudo/reducción de daño de W activo. Además, dale daño periódico cada pocos segundos para cortar su regeneración pasiva.",
    },
    "Sion": {
        "ability_name": "Q — Impacto Aniquilador",
        "cooldown_early": "~10s en early",
        "punish_action": "Interrumpe su canalización de Q con cualquier CC o sal del cono hacia sus espaldas. Cuando su Q sea cancelada o fallada, castiga libremente.",
    },
    "Ornn": {
        "ability_name": "W — Aliento de Fuelle (Imparable + Fragilidad)",
        "cooldown_early": "~12s en early",
        "punish_action": "Evita recibir el último tick de su W para que no te aplique la marca de Fragilidad (que mete muchísimo daño en el siguiente autoataque). Cuando gaste W y E, tradéale fuerte.",
    },
    "Malphite": {
        "ability_name": "Pasiva — Escudo de Granito (y maná de Q)",
        "cooldown_early": "~8s sin daño",
        "punish_action": "Tócalo cada pocos segundos para impedir que regenere su escudo pasivo. En niveles 1–5 sufre mucho de maná si spamea Q: castígalo cuando se quede sin escudo ni maná.",
    },
    "Poppy": {
        "ability_name": "W — Presencia Inalterable (Anti-dash)",
        "cooldown_early": "~20s en early",
        "punish_action": "Evita acercarte a las paredes (para no recibir el stun de E) y pisa su escudo pasivo en el suelo. Si eres campeón con dash, baitea primero su W antes de saltar.",
    },
    "Riven": {
        "ability_name": "E — Valor y Q3",
        "cooldown_early": "~10–13s en early",
        "punish_action": "Cuando use varias cargas de Q para acercarse o limpiar súbditos, queda sin daño ni movilidad al terminar la rotación: castígala en esa pausa.",
    },
    "DrMundo": {
        "ability_name": "Pasiva — Va Donde Quiere (Cápsula anti-CC)",
        "cooldown_early": "~60s en early",
        "punish_action": "Rómpele la cápsula pasiva con un CC rápido y pisa el bote en el suelo para quitarle vida y evitar el reset de cooldown. Juega detrás de súbditos para bloquear sus cuchillas (Q).",
    },
    "Gwen": {
        "ability_name": "W — Niebla Consagrada (y 4 cargas de Q)",
        "cooldown_early": "~22s W en early",
        "punish_action": "Respeta cuando tenga 4 tijeras cargadas bajo su barra de vida. Si gasta su W defensivamente, pierde su inmunidad a rango y resistencias extra durante 22 segundos.",
    },
    # --- ADC ---
    "Caitlyn": {
        "ability_name": "E — Red Calibre 90 (y 6.º disparo Headshot)",
        "cooldown_early": "~16s en early",
        "punish_action": "Cuenta sus ataques para no comerte el Headshot gratis. Apenas gaste su Red (E) para escapar o pokear, pierde su único dash: fuerza un all-in con tu soporte.",
    },
    "Jinx": {
        "ability_name": "E — Mascafuegos",
        "cooldown_early": "~24s en early",
        "punish_action": "Jinx es inmóvil en early y depende de sus trampas (E) para frenar engages. Apenas gaste Mascafuegos, busca all-in inmediato en botlane.",
    },
    "Ezreal": {
        "ability_name": "E — Desplazamiento Arcano",
        "cooldown_early": "~26s en early",
        "punish_action": "Pelea detrás de tus súbditos para bloquear su Q. Si usa su E agresivamente hacia adelante o para esquivar un skillshot, queda vulnerable más de 20 segundos: castígalo sin piedad.",
    },
    "Lucian": {
        "ability_name": "E — Persecución Implacable",
        "cooldown_early": "~19s en early",
        "punish_action": "Evita darle trades cortos a nivel 2–3 cuando tiene E + pasiva. Si usa su E para farmear o falla su ráfaga, devuélvele el trade largo porque su rango es corto.",
    },
    "Tristana": {
        "ability_name": "W — Salto Cohete (y E — Carga Explosiva)",
        "cooldown_early": "~22s W / ~16s E",
        "punish_action": "Nunca te quedes en trade largo si te pone la bomba (E) para no regalarle el reset de salto. Si gasta su E en la torre o en la oleada, fuerza el intercambio inmediatamente.",
    },
    "Draven": {
        "ability_name": "E — A un Lado (y punto de caída de sus hachas)",
        "cooldown_early": "~18s en early",
        "punish_action": "No le juegues all-in 1v1 en early si lleva dos hachas activas. Lanza tus habilidades de CC o poke justo al círculo brillante donde caerá su hacha para forzarlo a soltarla.",
    },
    "Jhin": {
        "ability_name": "Recarga tras la 4.ª bala (y W — Florecer Mortal)",
        "cooldown_early": "2.5s de recarga fija",
        "punish_action": "Respeta su 4.ª bala crítica (ejecuta por vida faltante). En el instante en que la dispare y empiece a recargar, entra en trade porque no puede devolver autoataques.",
    },
    "Vayne": {
        "ability_name": "E — Condena",
        "cooldown_early": "~20s en early",
        "punish_action": "Aléjate de los muros de botlane para evitar el stun de E. Abusa de su rango corto y falta de limpieza de oleada empujando y castigándola bajo torre.",
    },
    "Kaisa": {
        "ability_name": "Q aislada (y E — Supercarga)",
        "cooldown_early": "~16s E en early",
        "punish_action": "Pelea siempre cerca de tus súbditos para repartir los misiles de su Q y evitar el daño aislado. Castiga su corto rango en los primeros niveles antes de que evolucione su Q.",
    },
    "Ashe": {
        "ability_name": "W — Descarga",
        "cooldown_early": "~18s a nivel 1",
        "punish_action": "Quédate detrás de tus súbditos para bloquear su W. A nivel 1–3 su W tiene enfriamiento alto: si la gasta en la oleada, busca un trade corto rápido.",
    },
    "MissFortune": {
        "ability_name": "Q — Doble Bala (rebote) y E — Lluvia de Balas",
        "cooldown_early": "~18s E en early",
        "punish_action": "Nunca te pares detrás de un súbdito con poca vida porque el rebote crítico de su Q te quita media barra. Si gasta su E, pierde su slow para frenar engages.",
    },
    "Samira": {
        "ability_name": "W — Giro de Espada (bloquea proyectiles)",
        "cooldown_early": "~30s en early",
        "punish_action": "Guarda tu CC principal hasta que haya gastado su W. Sin Giro de Espada durante 30 segundos, es muy fácil frenarla en seco y castigar su rango corto.",
    },
    "Zeri": {
        "ability_name": "E — Chispa Acelerada",
        "cooldown_early": "~22s en early",
        "punish_action": "Bloquea su Q detrás de súbditos. Cuando use su E para reposicionarse o limpiar oleada, pierde su salto sobre muros por más de 20 segundos.",
    },
    "Varus": {
        "ability_name": "R / E y falta de movilidad",
        "cooldown_early": "~18s E en early",
        "punish_action": "Varus no tiene movilidad. Esquiva sus flechas cargadas (Q) moviéndote lateralmente y busca all-in directo cuando gaste sus habilidades en la oleada.",
    },
    # --- SUPPORT ---
    "Blitzcrank": {
        "ability_name": "Q — Agarre Cohete",
        "cooldown_early": "~20s en early",
        "punish_action": "Mantén súbditos entre tú y Blitzcrank todo el tiempo. En el segundo en que falle su Q, pasa a ser casi un súbdito por 20 segundos: presiona al ADC enemigo sin piedad.",
    },
    "Thresh": {
        "ability_name": "Q — Sentencia de Muerte (y E — Despellejar)",
        "cooldown_early": "~19s Q en early",
        "punish_action": "Si falla su gancho (Q), tienes una ventana de casi 20 segundos para tradear fuerte. Ojo con su linterna (W) cuando el jungla enemigo pueda aparecer por detrás.",
    },
    "Nautilus": {
        "ability_name": "Q — Línea de Dragado",
        "cooldown_early": "~14s en early",
        "punish_action": "Respeta su hitbox ancho de Q jugando detrás de tus súbditos. Apenas falle el ancla, castígalo a distancia mientras retrocede porque no tiene sustain.",
    },
    "Leona": {
        "ability_name": "E — Espada del Cénit",
        "cooldown_early": "~12s en early",
        "punish_action": "A diferencia de los ganchos, su E atraviesa súbditos. Mantén distancia al nivel 2 y, en cuanto falle su E o termine su escudo (W), castígala a rango antes de que recupere el combo.",
    },
    "Morgana": {
        "ability_name": "E — Escudo Negro (y Q — Hechizo Oscuro)",
        "cooldown_early": "~26s E / ~10s Q",
        "punish_action": "Si falla su Q o gasta su Escudo Negro (26s CD) en un trade falso, cambia inmediatamente de objetivo o fuerza all-in con CC porque no podrá proteger a su ADC.",
    },
    "Lulu": {
        "ability_name": "W — Capricho (Polimorfia)",
        "cooldown_early": "~17s en early",
        "punish_action": "Si usa su W para darle velocidad de ataque a su ADC, pierde su polimorfia defensiva durante 17 segundos: ese es el momento exacto para iniciar all-in.",
    },
    "Soraka": {
        "ability_name": "E — Equinoccio (Silencio) y Q — Invocación Estelar",
        "cooldown_early": "~20s E en early",
        "punish_action": "Esquiva su Q para que no se cure gratis y enfoca siempre el daño en Soraka (no en su ADC) cuando gaste su silencio (E). Compra componente de Heridas Graves (800g) temprano.",
    },
    "Janna": {
        "ability_name": "Q — Tornado (y E — Ojo de la Tormenta)",
        "cooldown_early": "~14s Q / ~16s E",
        "punish_action": "Baitea su tornado y espera a que expire su escudo (E). Sin su Q para cortar tu entrada, puedes forzar un trade largo ventajoso.",
    },
    "Pyke": {
        "ability_name": "Q — Mondahuesos y E — Corriente Fantasma",
        "cooldown_early": "~10s Q / ~15s E",
        "punish_action": "Al cargar su Q se ralentiza y hace sonido claro: cúbrete tras los súbditos. Si usa su E agresivamente y falla el stun, queda muy blando y sin escape para matarlo al instante.",
    },
    "Alistar": {
        "ability_name": "Combo W+Q — Testarazo + Pulverizar",
        "cooldown_early": "~14s en early",
        "punish_action": "Castígalo fuerte a nivel 1 antes de que tenga ambos hechizos. Si gasta W+Q o falla el combo, no tiene daño ni herramientas de peel durante 14 segundos.",
    },
    "Nami": {
        "ability_name": "Q — Prisión Acuática",
        "cooldown_early": "~12s en early",
        "punish_action": "Esquiva su burbuja con movimiento lateral cuando use E+W para ralentizarte. Si falla su Q, queda muy frágil ante un all-in directo.",
    },
    "Karma": {
        "ability_name": "R — Mantra (Q empoderada)",
        "cooldown_early": "~35–40s base (baja al pegar)",
        "punish_action": "No te pares junto a los súbditos para no comerte el daño en área de Mantra+Q. Apenas gaste su R+Q sin conectarte, busca un trade porque su daño cae drásticamente.",
    },
    "Zyra": {
        "ability_name": "E — Raíces Atrapadoras",
        "cooldown_early": "~12s en early",
        "punish_action": "Pisa las semillas pasivas cuando sea seguro y respeta su E (atraviesa súbditos). Si falla su E, Zyra es extremadamente frágil y muy fácil de eliminar en all-in.",
    },
    "Rakan": {
        "ability_name": "W — Entrada Triunfal",
        "cooldown_early": "~16s en early",
        "punish_action": "Si falla su levantamiento (W), pierde su principal herramienta de engage: castígalo mientras intenta volver con E hacia su aliado.",
    },
    "Braum": {
        "ability_name": "E — Inquebrantable (Escudo) y Q — Mordisco Invernal",
        "cooldown_early": "~16s E en early",
        "punish_action": "Evita que te acumule 4 marcas de su pasiva. Si gasta su escudo (E) para bloquear poke, fuerza el trade justo cuando se baje.",
    },
}

# Curated Jungle Pathing & Enemy Jungler Tracking profiles
# duel_early: 1 (weak early 1v1) .. 5 (strong early invader/skirmisher)
JUNGLE_PROFILES: dict[str, dict[str, Any]] = {
    "LeeSin": {
        "duel_early": 5,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Gank rápido / Invasión",
        "route_steps": ["Red Buff", "Picuchillos / Lobos", "Blue Buff", "Gromp (Nivel 3)", "Gank rápido o Cangrejo (3:30)"],
        "pathing_reason": "Lee Sin tiene uno de los picos de nivel 3 más fuertes del juego; prioriza presión temprana y escaramuzas en río antes de que el rival escale.",
        "enemy_usual_start": "Suele empezar en Red Buff (o Picuchillos → Red) buscando nivel 3 rápido para gankear o invadir.",
        "enemy_first_gank_window": "2:45–3:15",
        "defensive_ward_tip": "Coloca un ward en el arbusto del río o entrada de tu Blue/Red al 1:25 para anticipar un gank de nivel 3 o invasión.",
    },
    "JarvanIV": {
        "duel_early": 4,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Gank temprano",
        "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Gank Mid/Side", "Cangrejo (3:30)"],
        "pathing_reason": "El combo E+Q de Jarvan IV a nivel 2–3 fuerza destellos o kills casi garantizados en líneas adelantadas.",
        "enemy_usual_start": "Suele empezar en Red Buff para aprovechar el slow en un gank de nivel 2–3 hacia Mid o Bot.",
        "enemy_first_gank_window": "2:40–3:10",
        "defensive_ward_tip": "Avisa a tu Mid al 2:30 y wardea Picuchillos enemigos al 1:20 para detectar si hace gank de nivel 2–3.",
    },
    "Amumu": {
        "duel_early": 2,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Amumu limpia muy rápido campamentos múltiples con su E/W y necesita nivel 4 y 6 para brillar en peleas, evitando 1v1 aislados tempranos.",
        "enemy_usual_start": "Suele empezar en Blue Buff (dependiente de maná) o Picuchillos para un Full Clear de 6 campamentos.",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Wardea su entrada de Picuchillos al 1:25; si tienes un jungla fuerte en early, puedes invadirlo en su segundo buff al ~2:45.",
    },
    "Warwick": {
        "duel_early": 5,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Escaramuza / Cangrejo",
        "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Gank línea baja de vida", "Cangrejo (3:30)"],
        "pathing_reason": "Warwick gana casi cualquier 1v1 temprano gracias a su Q/E y velocidad de ataque de W; prioriza nivel 3 rápido y peleas por el cangrejo.",
        "enemy_usual_start": "Suele empezar en Red o Blue buscando nivel 3 rápido (3 campamentos) y pelear el primer cangrejo.",
        "enemy_first_gank_window": "2:50–3:15",
        "defensive_ward_tip": "Evita quedarte bajo de vida en tu clear (activa su olfato W) y wardea el río al 2:45 para rastrear su rotación.",
    },
    "Briar": {
        "duel_early": 4,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo / Gank",
        "route_steps": ["Picuchillos", "Red Buff", "Krugs", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "Briar tiene gran sustain y velocidad de clear con su frenesí (W) y alcanza un pico muy fuerte a nivel 4 en escaramuzas de río.",
        "enemy_usual_start": "Suele empezar en Picuchillos o Red Buff para completar un Full Clear saludable hacia Bot o Top.",
        "enemy_first_gank_window": "3:10–3:30",
        "defensive_ward_tip": "Coloca ward en el río al 3:00 y guarda tu CC para cortarle el frenesí si intenta pelear el cangrejo.",
    },
    "Kayn": {
        "duel_early": 2,
        "optimal_pathing": "Start Picuchillos → Krugs → Red → Full Clear",
        "route_steps": ["Picuchillos", "Krugs", "Red Buff", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "El AoE de la Q de Kayn derrite Picuchillos sin ayuda (leash) y acelera su Full Clear para conseguir nivel 4 y orbes de transformación.",
        "enemy_usual_start": "Suele empezar sin leash en Picuchillos → Krugs → Red (clear AoE muy rápido).",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Wardea sus Picuchillos al 1:20 para confirmar su ruta; antes de transformarse es débil en 1v1 puro.",
    },
    "Viego": {
        "duel_early": 4,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Viego limpia saludable y rápido hasta nivel 4, donde su combinación W+Q+pasiva le permite disputar el cangrejo o contragankear.",
        "enemy_usual_start": "Suele hacer Full Clear flexible hacia Botlane (empezando en el buff opuesto).",
        "enemy_first_gank_window": "3:15–3:30",
        "defensive_ward_tip": "Wardea Picuchillos enemigos al 1:20 para saber hacia qué lado de la grieta terminará al minuto 3:15.",
    },
    "Graves": {
        "duel_early": 5,
        "optimal_pathing": "Full Clear rápido o 3 Campamentos → Invasión",
        "route_steps": ["Red Buff", "Krugs", "Picuchillos", "Lobos", "Blue Buff", "Gromp", "Cangrejo / Invasión"],
        "pathing_reason": "Graves mantiene las cargas de armadura (E) limpiando sin perder vida y domina duelos tempranos contra junglas de daño físico.",
        "enemy_usual_start": "Suele empezar en Red Buff y buscar invadir tu jungla o pelear el cangrejo con cargas de E acumuladas.",
        "enemy_first_gank_window": "2:50–3:20",
        "defensive_ward_tip": "Wardea la entrada de tu segundo buff al 1:30 para evitar que te sorprenda invadiendo a nivel 2–3.",
    },
    "Vi": {
        "duel_early": 4,
        "optimal_pathing": "Full Clear (6 campamentos) → Gank Nivel 4 / Cangrejo",
        "route_steps": ["Red Buff", "Krugs", "Picuchillos", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "Vi mantiene un clear muy limpio con su escudo pasivo y a nivel 4 tiene gran potencial de gank y escaramuza con Q cargada.",
        "enemy_usual_start": "Suele hacer Full Clear desde Red o Blue buscando gank a nivel 3–4 en una línea sin movilidad.",
        "enemy_first_gank_window": "3:05–3:30",
        "defensive_ward_tip": "Coloca un ward profundo en el río o Picuchillos al 1:25; esquivar su Q le quita casi todo su daño en 1v1.",
    },
    "Sejuani": {
        "duel_early": 3,
        "optimal_pathing": "Full Clear (6 campamentos) → Gank con aliados cuerpo a cuerpo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Sejuani limpia eficientemente con su W y busca gankear líneas con aliados cuerpo a cuerpo para activar rápido su stun (E).",
        "enemy_usual_start": "Suele empezar en Blue o Red haciendo Full Clear hacia su línea con aliado cuerpo a cuerpo.",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Wardea el lado de tu línea melee más volátil al 3:00; en 1v1 aislado sin aliados su daño sostenido es limitado.",
    },
    "Zac": {
        "duel_early": 2,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo / Gank creativo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Zac necesita nivel 4–5 para aumentar el alcance de su salto (E); su prioridad es completar el Full Clear sin perder vida.",
        "enemy_usual_start": "Suele hacer Full Clear de 6 campamentos evitando peleas 1v1 tempranas.",
        "enemy_first_gank_window": "3:20–3:40",
        "defensive_ward_tip": "Coloca wards profundos detrás de muros (no solo en arbustos de río) para verlo cargar su salto E.",
    },
    "Maokai": {
        "duel_early": 2,
        "optimal_pathing": "Full Clear (6 campamentos) → Gank con W garantizada",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Maokai aprovecha sus pimpollos (E) para limpiar seguro y buscar ganks de utilidad a nivel 4 en lugar de duelos 1v1.",
        "enemy_usual_start": "Suele empezar en Blue/Red con pimpollos preparados para un Full Clear hacia Botlane.",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Respeta sus pimpollos en los arbustos del río y presiona el cangrejo si tienes ventaja de 1v1.",
    },
    "Hecarim": {
        "duel_early": 3,
        "optimal_pathing": "Full Clear rápido (6 campamentos) → Cangrejo (antes de 3:30)",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Hecarim tiene uno de los Full Clear más rápidos del juego acumulando Q; busca terminar antes del 3:20 para llegar primero al cangrejo o gankear.",
        "enemy_usual_start": "Suele empezar en Blue Buff (dependiente de maná para spamear Q) rumbo a Full Clear veloz.",
        "enemy_first_gank_window": "3:10–3:30",
        "defensive_ward_tip": "Wardea el río temprano al 3:05; pelea contra él solo cuando no tenga 3 cargas de Q acumuladas.",
    },
    "Lillia": {
        "duel_early": 2,
        "optimal_pathing": "Start Picuchillos → Krugs → Red → Full Clear",
        "route_steps": ["Picuchillos", "Krugs", "Red Buff", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "Lillia arrasa campamentos múltiples con su Q en área y escala fuerte al primer ítem; evita duelos forzados a nivel 3.",
        "enemy_usual_start": "Suele empezar en Picuchillos o Blue para un Full Clear rapidísimo priorizando farmeo.",
        "enemy_first_gank_window": "3:20–3:40",
        "defensive_ward_tip": "Si juegas un jungla de early fuerte, puedes invadirla a nivel 3 en su segundo buff antes de que escale.",
    },
    "Evelynn": {
        "duel_early": 1,
        "optimal_pathing": "Full Clear (6 campamentos) → Reset → Rush Nivel 6",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo seguro"],
        "pathing_reason": "Evelynn es vulnerable antes del nivel 6; prioriza Full Clear consistente y pathing opuesto al jungla rival para llegar rápido a su camuflaje.",
        "enemy_usual_start": "Suele hacer Full Clear completo (evitando confrontaciones) para llegar cuanto antes a nivel 6.",
        "enemy_first_gank_window": "3:25–3:45 (o tras nivel 6)",
        "defensive_ward_tip": "Coloca wards en sus campamentos (Picuchillos/Lobos) en lugar del río porque después de nivel 6 los wards normales no la ven, pero sí al farmear.",
    },
    "MasterYi": {
        "duel_early": 3,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Master Yi necesita oro y nivel 6/primer ítem para snowballear; limpia muy rápido los 6 campamentos con Q+E.",
        "enemy_usual_start": "Suele hacer Full Clear de 6 campamentos hacia Botlane buscando farmeo limpio y un gank oportunista.",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Wardea Picuchillos al 1:20 para rastrear su rotación y castigarlo con CC apenas use Q.",
    },
    "Nocturne": {
        "duel_early": 4,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo → Rush Nivel 6",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Nocturne limpia rapidísimo con su pasiva/Q y gana muchos 1v1 en el cangrejo con su miedo (E) y escudo de hechizos (W) mientras corre hacia nivel 6.",
        "enemy_usual_start": "Suele hacer Full Clear rápido para disputar el cangrejo y apresurar su definitiva (nivel 6).",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "No pelees 1v1 en el cangrejo si no puedes romper su escudo (W) ni cortar su cadena de miedo (E).",
    },
    "Khazix": {
        "duel_early": 4,
        "optimal_pathing": "Full Clear (6 campamentos) → Escaramuza aislada",
        "route_steps": ["Red Buff", "Krugs", "Picuchillos", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "Kha'Zix castiga durísimo en 1v1 aislado en el río a nivel 4 y busca snowball temprano.",
        "enemy_usual_start": "Suele empezar en Red o Blue haciendo Full Clear hacia una línea frágil o buscando 1v1 aislado en río.",
        "enemy_first_gank_window": "3:10–3:30",
        "defensive_ward_tip": "Wardea las entradas del río al 3:00 y evita pelear aislado sin aliados ni súbditos cerca.",
    },
    "Elise": {
        "duel_early": 5,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Gank / Dive Nivel 3",
        "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Gank / Dive temprano", "Cangrejo (3:30)"],
        "pathing_reason": "Elise es la reina del nivel 3 con 6 habilidades y Rappel para divear torres temprano; no desperdicies su early haciendo Full Clear pasivo.",
        "enemy_usual_start": "Suele hacer 3 campamentos (Red → Blue → Gromp) para gankear o divear al minuto 2:45–3:00.",
        "enemy_first_gank_window": "2:40–3:05",
        "defensive_ward_tip": "Avisa a tus líneas de un posible dive al 2:50 y coloca ward en el río/tribush antes del 2:35.",
    },
    "Nidalee": {
        "duel_early": 5,
        "optimal_pathing": "Full Clear veloz o 3 Campamentos → Invasión",
        "route_steps": ["Picuchillos", "Red Buff", "Krugs", "Lobos", "Blue Buff", "Gromp", "Cangrejo / Invasión"],
        "pathing_reason": "Nidalee limpia rapidísimo y genera presión enorme invadiendo la jungla rival con su movilidad sobre muros.",
        "enemy_usual_start": "Suele empezar en Red/Picuchillos buscando tempo alto e invadir tu segundo lado de jungla.",
        "enemy_first_gank_window": "2:50–3:15",
        "defensive_ward_tip": "Coloca un ward defensivo en la entrada de tu segundo buff al 1:25 para no comerte una lanza a ciegas.",
    },
    "XinZhao": {
        "duel_early": 5,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Gank / Cangrejo",
        "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Gank rápido", "Cangrejo (3:30)"],
        "pathing_reason": "Xin Zhao domina escaramuzas de nivel 3 y peleas 1v1 en el río gracias a su Q/E y curación pasiva.",
        "enemy_usual_start": "Suele hacer 3 campamentos (Red → Blue → Gromp) buscando gank temprano o disputar el primer cangrejo.",
        "enemy_first_gank_window": "2:45–3:10",
        "defensive_ward_tip": "Wardea el río al 2:40 y evita forzar 1v1 en el cangrejo si juegas un jungla de escalado.",
    },
    "Kindred": {
        "duel_early": 5,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Invasión / Marca de Cangrejo",
        "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Invasión o Gank", "Cangrejo marcado (3:30)"],
        "pathing_reason": "Kindred abusa de su rango y movilidad en muros a nivel 3 para presionar invasiones y asegurar su primera marca en el cangrejo.",
        "enemy_usual_start": "Suele hacer 3 campamentos rápidos desde Red para invadir o asegurar el primer cangrejo marcado al 3:30.",
        "enemy_first_gank_window": "2:45–3:15",
        "defensive_ward_tip": "Vigila dónde aparece la primera marca al 3:30 y avisa a tus líneas para rotar o negársela.",
    },
    "Diana": {
        "duel_early": 3,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Diana tiene uno de los clears más rápidos y saludables con su pasiva y escudo (W); llega a nivel 4 con gran ventaja de tempo.",
        "enemy_usual_start": "Suele hacer Full Clear completo priorizando farmeo rápido y nivel 6.",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Wardea Picuchillos al 1:25; si falla su Q pierde el reset de su E.",
    },
    "Ekko": {
        "duel_early": 3,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo / Gank",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Ekko limpia muy bien con Q+pasiva y busca llegar a nivel 4 con W para ganks por flanco.",
        "enemy_usual_start": "Suele hacer Full Clear flexible hacia Botlane o Mid buscando flanquear con su W.",
        "enemy_first_gank_window": "3:15–3:35",
        "defensive_ward_tip": "Wardea los flancos de Mid/Bot al 3:05 para ver la sombra de su W antes de que caiga.",
    },
    "Fiddlesticks": {
        "duel_early": 1,
        "optimal_pathing": "Full Clear doble-campamento (6 campamentos) → Nivel 6",
        "route_steps": ["Lobos + Blue Buff", "Gromp", "Picuchillos + Red Buff", "Krugs", "Cangrejo seguro (3:30)"],
        "pathing_reason": "Fiddlesticks limpia rapidísimo drenando dos campamentos a la vez y su meta es llegar a nivel 6 sin ser invadido.",
        "enemy_usual_start": "Suele empezar en Lobos/Blue o Picuchillos/Red haciendo doble campamento con W.",
        "enemy_first_gank_window": "3:15–3:35 (pico real en Nivel 6)",
        "defensive_ward_tip": "Invádelo temprano con cualquier CC para cortarle su W (Drenaje) y frenar completamente su clear.",
    },
    "Karthus": {
        "duel_early": 2,
        "optimal_pathing": "Full Clear ultrarrápido (6 campamentos) → Reset y Farmeo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": "Karthus es el rey del Full Clear rápido; su plan es superar en farmeo al rival y escalar con ítems de AP.",
        "enemy_usual_start": "Suele empezar en Blue Buff (altamente dependiente de maná) para completar Full Clear antes del 3:10.",
        "enemy_first_gank_window": "3:15–3:35 (prioriza farmeo)",
        "defensive_ward_tip": "Wardea su Blue al 1:15 e invádelo temprano si juegas un jungla agresivo: en 1v1 sin espacio sufre mucho.",
    },
    "Volibear": {
        "duel_early": 5,
        "optimal_pathing": "Full Clear o 3 Campamentos → Escaramuza en Cangrejo",
        "route_steps": ["Red Buff", "Krugs", "Picuchillos", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "Volibear combina clear saludable con uno de los mejores 1v1 de nivel 3–4 gracias a su escudo (E) y curación (W).",
        "enemy_usual_start": "Suele empezar en Red/Blue hacia Bot o Top buscando pelear el cangrejo o divear a nivel 6.",
        "enemy_first_gank_window": "3:00–3:25",
        "defensive_ward_tip": "Wardea el río al 3:00 y evita pelearlo dentro de su círculo eléctrico (E).",
    },
    "Udyr": {
        "duel_early": 4,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
        "route_steps": ["Picuchillos", "Krugs", "Red Buff", "Lobos", "Blue Buff", "Gromp", "Cangrejo (3:30)"],
        "pathing_reason": "Udyr arrasa la jungla con su postura de Fénix (R) y llega con ventaja de nivel y vida completa al primer cangrejo.",
        "enemy_usual_start": "Suele empezar en Picuchillos o Blue para un Full Clear muy rápido hacia el cangrejo.",
        "enemy_first_gank_window": "3:15–3:30",
        "defensive_ward_tip": "Wardea sus Picuchillos al 1:20 para trackear su dirección y evitar peleas cuerpo a cuerpo innecesarias.",
    },
    "Shaco": {
        "duel_early": 4,
        "optimal_pathing": "Start Cajas en Picuchillos → Red → Krugs → Gank / Invasión Nivel 3",
        "route_steps": ["Picuchillos (con Cajas)", "Red Buff", "Krugs (Nivel 3)", "Gank rápido o Invasión"],
        "pathing_reason": "Shaco llega a nivel 3 antes que nadie usando sus cajas (W) en Picuchillos + Red para castigar líneas adelantadas o invadir al minuto 2:30.",
        "enemy_usual_start": "Suele empezar con cajas en Picuchillos → Red → Krugs para un gank o invasión muy temprana (~2:35).",
        "enemy_first_gank_window": "2:30–2:55",
        "defensive_ward_tip": "Coloca un ward en sus Picuchillos al 0:55–1:15 o pide ayuda para romperle las cajas antes de que salgan los monstruos.",
    },
    "Poppy": {
        "duel_early": 4,
        "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Gank / Contra-gank",
        "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Gank en muros", "Cangrejo (3:30)"],
        "pathing_reason": "Poppy castiga durísimo a rivales con movilidad (W) y tiene un gank letal contra paredes desde nivel 3.",
        "enemy_usual_start": "Suele hacer 3 campamentos o Full Clear buscando contragankear a campeones con dashes.",
        "enemy_first_gank_window": "2:55–3:20",
        "defensive_ward_tip": "No pelees pegado a las paredes del río en el cangrejo para no regalarle el stun de su E.",
    },
}


def _get_early_profile(champ: ChampionProfile) -> tuple[int, str]:
    """Return (early_power 1..5, 'ranged'|'melee') for any champion."""
    if champ.id in EARLY_COMBAT_PROFILES:
        return EARLY_COMBAT_PROFILES[champ.id]

    tags = set(champ.tags)
    is_ranged = bool(tags & {"Marksman", "Mage"}) or (
        "Support" in tags and not champ.is_tank
    )
    range_kind = "ranged" if is_ranged else "melee"

    if "Assassin" in tags:
        return (4, range_kind)
    if "Fighter" in tags:
        return (4, range_kind)
    if "Marksman" in tags:
        return (3, "ranged")
    if "Mage" in tags:
        return (3, "ranged")
    if champ.is_tank or "Tank" in tags:
        return (2, "melee")
    return (3, range_kind)


def select_direct_opponent(
    enemy_profiles: Sequence[ChampionProfile],
    role: Role,
    explicit_opponent: ChampionProfile | None = None,
) -> ChampionProfile:
    """Identify the direct lane/jungle opponent from the 5-champion enemy team."""
    if explicit_opponent is not None:
        return explicit_opponent

    idx = ROLE_TO_STANDARD_INDEX.get(role, 0)
    if 0 <= idx < len(enemy_profiles):
        return enemy_profiles[idx]
    return enemy_profiles[0]


def _build_engage_window(opponent: ChampionProfile) -> EngageWindow:
    """Return curated key cooldown to bait/punish, or an intelligent Data Dragon tag-based fallback."""
    curated = KEY_ABILITIES_TO_PUNISH.get(opponent.id)
    if curated is not None:
        return EngageWindow(
            ability_name=curated["ability_name"],
            cooldown_early=curated["cooldown_early"],
            punish_action=curated["punish_action"],
        )

    tags = set(opponent.tags)
    if "Assassin" in tags:
        return EngageWindow(
            ability_name="Habilidad principal de movilidad / escape",
            cooldown_early="~14–20s en early",
            punish_action=(
                f"Espera a que {opponent.name} gaste su dash o herramienta de escape para farmear o entrar: "
                "durante esa ventana queda vulnerable a trades largos y ganks."
            ),
        )
    if "Mage" in tags and opponent.has_heavy_cc:
        return EngageWindow(
            ability_name="Hechizo principal de CC (inmovilización / aturdimiento)",
            cooldown_early="~11–16s en early",
            punish_action=(
                f"Baitea el CC principal de {opponent.name} con movimiento lateral. "
                "En cuanto lo falle, avanza de inmediato para castigar su baja movilidad."
            ),
        )
    if "Tank" in tags or opponent.is_tank:
        return EngageWindow(
            ability_name="Habilidad de iniciación o escudo defensivo",
            cooldown_early="~12–18s en early",
            punish_action=(
                f"Evita su herramienta de engage directo y castiga a {opponent.name} con trades cortos "
                "mientras su habilidad defensiva o de CC esté en enfriamiento."
            ),
        )
    if "Marksman" in tags:
        return EngageWindow(
            ability_name="Habilidad de movilidad o poke principal",
            cooldown_early="~14–20s en early",
            punish_action=(
                f"Apenas {opponent.name} gaste su habilidad de reposicionamiento o limpieza de oleada, "
                "busca un intercambio decidido coordinado con tu línea."
            ),
        )
    if "Support" in tags:
        return EngageWindow(
            ability_name="Habilidad de peel, escudo o gancho",
            cooldown_early="~14–20s en early",
            punish_action=(
                f"Fuerza el intercambio en botlane justo cuando {opponent.name} falle su CC "
                "o gaste su escudo/curación principal."
            ),
        )
    return EngageWindow(
        ability_name="Habilidad principal de trade o control",
        cooldown_early="~12–16s en early",
        punish_action=(
            f"Observa el enfriamiento de la habilidad clave de {opponent.name} cuando la use en los súbditos "
            "y aprovecha esa ventana para ganar el intercambio."
        ),
    )


def _compute_lane_stance(
    my_champ: ChampionProfile,
    opponent: ChampionProfile,
    role: Role,
) -> tuple[EarlyStance, str]:
    """Compare early combat strength and range to pick early-game laning stance."""
    my_power, my_range = _get_early_profile(my_champ)
    opp_power, opp_range = _get_early_profile(opponent)

    score_diff = my_power - opp_power
    range_advantage = my_range == "ranged" and opp_range == "melee"
    range_disadvantage = my_range == "melee" and opp_range == "ranged"

    if range_advantage:
        score_diff += 1
    elif range_disadvantage:
        score_diff -= 1

    if score_diff >= 1 and my_power >= 3:
        stance: EarlyStance = "Agresivo"
        if range_advantage:
            reason = (
                f"{my_champ.name} tiene ventaja clara de rango y presión temprana frente a {opponent.name} "
                "en niveles 1–6: castiga cada súbdito que intente farmear y busca prioridad de oleada."
            )
        else:
            reason = (
                f"{my_champ.name} supera a {opponent.name} en poder de intercambio en niveles 1–6: "
                "pelea por el nivel 2/3 primero y fuerza trades frecuentes para sacar ventaja temprana."
            )
    elif score_diff <= -1 or my_power <= 2 and opp_power >= 3:
        stance = "Pasivo / Escalar"
        if range_disadvantage:
            reason = (
                f"{opponent.name} te supera en rango y hostigamiento temprano: protege tu barra de vida "
                "cediendo súbditos peligrosos en niveles 1–3 y espera tu pico de nivel 6 o primer ítem."
            )
        else:
            reason = (
                f"{opponent.name} tiene un pico temprano más fuerte que {my_champ.name} en niveles 1–6: "
                "evita all-ins innecesarios, farmea seguro y juega para escalar al primer ítem core."
            )
    else:
        stance = "Controlado (Trades Cortos)"
        reason = (
            f"El enfrentamiento {my_champ.name} vs. {opponent.name} en {role} es parejo en niveles 1–6: "
            "prioriza intercambios cortos alrededor de enfriamientos clave sin sobreextenderte."
        )

    return stance, reason


def _build_lane_tips(
    my_champ: ChampionProfile,
    opponent: ChampionProfile,
    role: Role,
    stance: EarlyStance,
) -> list[str]:
    """Generate 3 concise, actionable laning tips covering wave, vision, and level spikes."""
    tips: list[str] = []

    # 1. Wave management tip based on stance & role
    if stance == "Agresivo":
        if role in ("ADC", "SUPPORT"):
            tips.append(
                "Oleada y Nivel 2: mata los primeros 9 súbditos (1.ª oleada + 3 melees de la 2.ª) antes que el rival para iniciar apenas subas a nivel 2."
            )
        else:
            tips.append(
                "Manejo de oleada: construye un slow push en las 3 primeras oleadas para estrellarla bajo torre (crash) y conseguir un recall gratis o rotación."
            )
    elif stance == "Pasivo / Escalar":
        tips.append(
            "Manejo de oleada: deja que la oleada empuje hacia tu lado y congélala (freeze) frente a tu torre para farmear seguro y exponer al rival a ganks."
        )
    else:
        tips.append(
            "Manejo de oleada: mantén la oleada equilibrada en el centro/tu lado y empuja solo cuando tengas visión del jungla enemigo o quieras rotar."
        )

    # 2. Vision / Jungle awareness tip tailored to lane
    if role == "TOP":
        tips.append(
            "Visión clave: pon tu primer ward en el río/tribush entre el 2:45 y 3:15 (ventana del primer gank del jungla rival tras su clear)."
        )
    elif role == "MID":
        tips.append(
            "Visión clave: wardea los Picuchillos enemigos al ~1:25 o un costado del río al 2:45 y apóyate siempre en el lado con visión."
        )
    else:
        tips.append(
            "Visión clave: coloca ward en el río/tribush entre el 2:50 y 3:15 para evitar el primer gank del jungla rival al terminar su rotación hacia Bot."
        )

    # 3. Opponent-specific or spike tip
    if opponent.has_heavy_heal:
        tips.append(
            f"Contra curación de {opponent.name}: no alargues trades incompletos; considera el componente de Heridas Graves (800g) en tu primer o segundo recall."
        )
    elif "Assassin" in opponent.tags:
        tips.append(
            f"Pico de Nivel 6: respeta el all-in de {opponent.name} al nivel 6 y avisa con pings si desaparece hacia las líneas laterales."
        )
    elif opponent.has_heavy_cc:
        tips.append(
            f"Posicionamiento: respeta el control de masas de {opponent.name} especialmente cuando su jungla esté cerca de tu línea."
        )
    else:
        tips.append(
            f"Ventana de escalado: aprovecha tu primer pico de ítem con {my_champ.name} para forzar objetivos neutrales (Larvas / Dragón)."
        )

    return tips[:3]


def _get_jungle_profile(champ: ChampionProfile) -> dict[str, Any]:
    """Return curated jungle pathing/tracking profile or smart archetype-based fallback."""
    if champ.id in JUNGLE_PROFILES:
        return JUNGLE_PROFILES[champ.id]

    tags = set(champ.tags)
    if "Assassin" in tags or ("Fighter" in tags and champ.damage_type == "AD"):
        return {
            "duel_early": 4,
            "optimal_pathing": "3 Campamentos (Red → Blue → Gromp) → Gank rápido / Cangrejo",
            "route_steps": ["Red Buff", "Blue Buff", "Gromp (Nivel 3)", "Gank temprano", "Cangrejo (3:30)"],
            "pathing_reason": (
                f"{champ.name} aprovecha su presión temprana de nivel 3 para buscar escaramuzas rápidas "
                "o castigar líneas adelantadas antes del primer cangrejo."
            ),
            "enemy_usual_start": f"Suele empezar en Red Buff buscando nivel 3 rápido o Full Clear hacia una línea volátil.",
            "enemy_first_gank_window": "2:55–3:20",
            "defensive_ward_tip": "Coloca un ward en Picuchillos enemigos al 1:25 o en el río al 2:50 para rastrear su primera rotación.",
        }
    if champ.damage_type == "AP" and not champ.is_tank:
        return {
            "duel_early": 2,
            "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
            "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
            "pathing_reason": (
                f"{champ.name} maximiza su oro y experiencia completando los 6 campamentos "
                "para escalar de forma segura hacia nivel 6 y su primer ítem."
            ),
            "enemy_usual_start": "Suele empezar en Blue Buff (dependiente de maná) para completar un Full Clear de 6 campamentos.",
            "enemy_first_gank_window": "3:15–3:35",
            "defensive_ward_tip": "Wardea Picuchillos o río al 3:00; si juegas un duelista fuerte, puedes presionarlo en su segundo buff.",
        }
    return {
        "duel_early": 3,
        "optimal_pathing": "Full Clear (6 campamentos) → Cangrejo",
        "route_steps": ["Blue Buff", "Gromp", "Lobos", "Picuchillos", "Red Buff", "Krugs", "Cangrejo (3:30)"],
        "pathing_reason": (
            f"{champ.name} saca mayor consistencia de un Full Clear ordenado hasta nivel 4 "
            "para pelear el cangrejo con ventaja de nivel y utilidad."
        ),
        "enemy_usual_start": "Start flexible (Blue o Red) haciendo Full Clear hacia Botlane.",
        "enemy_first_gank_window": "3:10–3:35",
        "defensive_ward_tip": "Wardea los Picuchillos enemigos al 1:20 para identificar hacia qué lado de la grieta rotará al minuto 3:15.",
    }


def build_matchup_guide(
    *,
    my_champion: ChampionProfile,
    role: Role,
    enemy_profiles: Sequence[ChampionProfile],
    explicit_opponent: ChampionProfile | None = None,
) -> MatchupGuide:
    """Build either a LaneMatchupGuide (TOP/MID/ADC/SUPPORT) or JungleMatchupGuide (JUNGLE)."""
    opponent = select_direct_opponent(
        enemy_profiles=enemy_profiles,
        role=role,
        explicit_opponent=explicit_opponent,
    )
    opp_dto = MatchupOpponent(
        id=opponent.id,
        name=opponent.name,
        icon_url=opponent.icon_url,
    )

    if role == "JUNGLE":
        my_jg = _get_jungle_profile(my_champion)
        opp_jg = _get_jungle_profile(opponent)

        duel_diff = int(my_jg["duel_early"]) - int(opp_jg["duel_early"])
        if duel_diff >= 1:
            verdict: ScuttleVerdict = "Pelear 1v1"
            tip = (
                f"{my_champion.name} gana el 1v1 temprano contra {opponent.name} en el cangrejo (3:30): "
                "haz pathing hacia el mismo lado que él para disputar el río, invadir o forzar un contragank."
            )
        elif duel_diff <= -1:
            verdict = "Cross-Map (Evitar 1v1)"
            tip = (
                f"{opponent.name} es más fuerte en el 1v1 de niveles 3–4: "
                "empieza en el lado opuesto (pathing cross-map) para asegurar el cangrejo libre sin chocar en el río."
            )
        else:
            verdict = "Depende de prioridad de líneas"
            tip = (
                f"El duelo 1v1 entre {my_champion.name} y {opponent.name} al 3:30 es muy parejo: "
                "pelea el cangrejo solo si tu Mid o línea lateral tiene prioridad para rotar primero; si no, toma el cangrejo opuesto."
            )

        return JungleMatchupGuide(
            mode="jungle",
            enemy_jungler=opp_dto,
            optimal_pathing=str(my_jg["optimal_pathing"]),
            route_steps=list(my_jg["route_steps"]),
            pathing_reason=str(my_jg["pathing_reason"]),
            enemy_usual_start=str(opp_jg["enemy_usual_start"]),
            enemy_first_gank_window=str(opp_jg["enemy_first_gank_window"]),
            defensive_ward_tip=str(opp_jg["defensive_ward_tip"]),
            scuttle_verdict=verdict,
            jungle_matchup_tip=tip,
        )

    stance, stance_reason = _compute_lane_stance(my_champion, opponent, role)
    engage_window = _build_engage_window(opponent)
    key_tips = _build_lane_tips(my_champion, opponent, role, stance)

    return LaneMatchupGuide(
        mode="lane",
        lane_opponent=opp_dto,
        early_stance=stance,
        stance_reason=stance_reason,
        engage_window=engage_window,
        key_tips=key_tips,
    )
