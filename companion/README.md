# GoodBuilds Companion (v1.1)

Aplicación local opcional para Windows que conecta el cliente de **League of Legends** con la web de **GoodBuilds** (sin modificar archivos del juego):

- **Champ Select (LCU API):** lee el `lockfile` local para detectar tu campeón, rol y los campeones enemigos en tiempo real.
- **En Partida (Live Client Data API):** consulta `https://127.0.0.1:2999/liveclientdata/allgamedata` para leer los 10 jugadores reales.
- **Puente HTTP local:** expone `GET http://127.0.0.1:4747/status` con CORS para `https://good-builds.vercel.app` y `http://localhost:5173`.

## Ejecutar en local (Python)

```powershell
cd companion
pip install -r requirements.txt
python companion.py
```

## Compilar `GoodBuilds-Companion.exe` (Windows)

```powershell
cd companion
.\build_exe.bat
```

El ejecutable se genera en `companion/dist/GoodBuilds-Companion.exe` (ignorado por Git para subirse a GitHub Releases).
