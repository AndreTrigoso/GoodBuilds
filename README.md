# GoodBuilds — Analítica y Recomendador de Builds Situacionales para League of Legends

- **Demo en Vivo (Frontend):** https://good-builds.vercel.app
- **API Backend (Render):** https://goodbuilds-api.onrender.com
- **Documentación API (Swagger):** https://goodbuilds-api.onrender.com/docs

**GoodBuilds** es una plataforma full-stack de analítica en tiempo real para *League of Legends* que analiza la composición del equipo rival (reparto AD/AP, tanques, curaciones, escudos y control de masas) y recomienda una build óptima de **6 ítems + botas**, explicando en español **por qué** se elige cada objeto.

---

## Arquitectura del Sistema

```text
┌───────────────────────────┐        REST / JSON        ┌──────────────────────────────────────────┐
│  Frontend (Vercel / Vite) │ ────────────────────────► │        Backend FastAPI (Render)          │
│  React + TS + Tailwind    │                           │                                          │
│  • Simulador Champ Select │                           │  1. Data Dragon Auto-Tagger              │
│  • Modo En Vivo + Demo    │                           │     (Parche vivo + Redis/Memory 12h TTL) │
│  • Gráficos Recharts      │                           │  2. Motor Híbrido de Recomendación       │
└───────────────────────────┘                           │     • Similitud Euclidiana Challenger/GM │
                                                        │     • Fallback Determinista Situacional  │
                                                        │  3. Riot API Client + Rate-Limiter       │
                                                        │     • Sliding Window (20/s, 100/2m)      │
                                                        │     • Retry-After 429 + Spectator-V5     │
                                                        └──────────────┬──────────────┬────────────┘
                                                                       │              │
                                                         PostgreSQL / SQLite       Redis (opcional)
                                                        (ProMatchSnapshot)        (Caché + Rate-Limit)
```

### Componentes principales

1. **Data Dragon Service & Auto-Tagger (`backend/app/services/ddragon.py`)**
   - Sincroniza automáticamente el último parche desde `versions.json` y cachea `champion.json` e `item.json` (`es_MX` y `en_US`) en **Redis** (TTL 12 h) con fallback transparente en memoria.
   - Escanea estadísticas y descripciones HTML de cada ítem comprable de Grieta del Invocador para asignarle etiquetas situacionales (`anti_heal`, `anti_tank`, `anti_shield`, `defensive_ad`, `defensive_ap`, `tenacity`, `burst_ap`, `dps_ad`, `lethality`, `bruiser`, `tank`, `support`).
   - Perfila a los 170+ campeones según tipo de daño (`AD`, `AP`, `MIXED`), tanquedad, curación fuerte, escudos y CC duro.

2. **Motor Híbrido de Recomendación (`backend/app/engine/recommender.py`)**
   - **Búsqueda por similitud:** Consulta `ProMatchSnapshot` (partidas de Challenger/GM en PostgreSQL o SQLite) y calcula una similitud euclidiana ponderada normalizada (`0.0`–`1.0`) frente al perfil de la composición rival actual. Si encuentra ≥ 3 partidas con similitud ≥ `0.70`, pondera los ítems por similitud + `winrate` (`source: "challenger_data"`).
   - **Respaldo situacional determinista:** Cuando no hay suficientes muestras pro para ese campeón/escenario, aplica reglas situacionales transparentes (`>65% AP/AD`, `≥2` curadores con aviso del componente de 800 oro, `≥2` tanques, `≥3` fuentes de CC duro) protegiendo la compatibilidad de clase (`source: "situational_engine"`).

3. **Riot API Client con Rate-Limiter (`backend/app/services/riot_client.py`) & ETL (`backend/app/scripts/ingest_pro_matches.py`)**
   - Traducción automática de plataforma a routing regional (`la2`/`na1`/`br1` → `americas`, `kr` → `asia`, `euw1` → `europe`).
   - Limitador de ventana deslizante (`20 req/1s`, `100 req/120s`) en Redis con fallback `asyncio` en memoria y reintentos automáticos ante `429 Retry-After`.
   - Script CLI ETL para ingestar partidas reales de Challenger (`League-V4` + `Match-V5`) o sembrar 41 partidas sintéticas realistas (`--seed-demo`).

4. **Modo En Vivo (`backend/app/routers/live.py`)**
   - `GET /api/live/{platform}/{game_name}/{tag_line}` consulta `Account-V1` + `Spectator-V5`, detecta los 10 participantes en partida activa y genera el análisis completo en tiempo real. Incluye `?demo=true` para probar el flujo sin estar en partida ni requerir `RIOT_API_KEY`.

---

## Ejecución en Local

### Requisitos
- Python 3.11+ y Node.js 20+
- *(Opcional)* Docker para PostgreSQL 16 y Redis 7 (`docker compose up -d`). Si no los levantas, el backend usa **SQLite** y **caché en memoria** automáticamente.

### 1. Backend (sin `RIOT_API_KEY` — modo demo automático)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# Opcional: sembrar manualmente (también se ejecuta automático al iniciar si la DB está vacía)
python -m app.scripts.ingest_pro_matches --seed-demo

# Levantar API en http://localhost:8000
uvicorn app.main:app --reload --port 8000
```

### 2. Backend (con `RIOT_API_KEY` para Modo En Vivo real y ETL Challenger)
Copia `.env.example` a `.env` en la raíz, añade tu clave en `RIOT_API_KEY=RGAPI-...` y ejecuta:
```bash
cd backend
python -m app.scripts.ingest_pro_matches --platform kr --players 10 --matches 5
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Abre `http://localhost:5173`.

---

## Tests

La suite de tests (`pytest`) utiliza mocks offline de Data Dragon y Riot API junto con SQLite en memoria:

```bash
cd backend
pytest -v
```

Para verificar el tipado y build de producción del frontend:

```bash
cd frontend
npx tsc --noEmit
npm run build
```

---

## Despliegue en Producción

- **Backend (Render):** configurado mediante [`render.yaml`](render.yaml) (o [`backend/Dockerfile`](backend/Dockerfile)). Soporta `DATABASE_URL` (`postgres://` / `postgresql://` o vacío para SQLite) y `CORS_ORIGINS`. Al arrancar crea las tablas y ejecuta `--seed-demo` automáticamente si `ProMatchSnapshot` está vacía.
- **Frontend (Vercel):** configurado mediante [`frontend/vercel.json`](frontend/vercel.json) con rewrite SPA y variable `VITE_API_URL` apuntando al servicio de Render.
