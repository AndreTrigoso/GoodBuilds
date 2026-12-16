@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Compilando GoodBuilds-Companion.exe (PyInstaller)
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual local en companion\.venv...
    python -m venv .venv
)

echo Instalando dependencias...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt

echo Generando ejecutable en companion\dist\GoodBuilds-Companion.exe...
.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --console --name GoodBuilds-Companion companion.py

if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Fallo la compilacion con PyInstaller.
    exit /b %ERRORLEVEL%
)

echo.
echo [OK] Ejecutable generado en: %~dp0dist\GoodBuilds-Companion.exe
echo Sube ese archivo a GitHub Releases como GoodBuilds-Companion.exe.
endlocal
