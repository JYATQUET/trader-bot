@echo off
setlocal enabledelayedexpansion

REM ============================================================
REM   Trader-Bot Dashboard - Launcher Windows
REM   Double-clique pour demarrer le dashboard FastAPI
REM   et ouvrir l'interface dans le navigateur par defaut.
REM ============================================================

cd /d "%~dp0"

echo ============================================================
echo   Trader-Bot Dashboard Launcher
echo ============================================================
echo.

REM [1/4] Activer le venv si present (.venv ou venv standard)
if exist ".venv\Scripts\activate.bat" (
    echo [1/4] Activation du venv .venv ...
    call .venv\Scripts\activate.bat
) else if exist "venv\Scripts\activate.bat" (
    echo [1/4] Activation du venv venv ...
    call venv\Scripts\activate.bat
) else (
    echo [1/4] Pas de venv detecte, utilisation Python global du PATH.
)

REM [2/4] Configurer le mode operating (PAPER_TRADING par defaut)
if "%TRADER_BOT_OPERATING_MODE%"=="" (
    set TRADER_BOT_OPERATING_MODE=PAPER_TRADING
)
echo [2/4] Mode: !TRADER_BOT_OPERATING_MODE!

REM [3/4] Initialiser data\state.db si absent (idempotent ensure_schema)
if not exist "data\state.db" (
    echo [3/4] Initialisation de data\state.db ...
    if not exist "data" mkdir data
    python -c "from pathlib import Path; from trader_bot.state.persistence import PersistenceStore; s = PersistenceStore(db_path=Path('./data/state.db'), operating_mode='!TRADER_BOT_OPERATING_MODE!'); s.ensure_schema(); s.close(); print('   state.db OK')"
    if errorlevel 1 (
        echo.
        echo [ERREUR] Echec initialisation state.db.
        echo Verifiez que Python + trader_bot sont installes ^(pip install -e .^).
        echo.
        pause
        exit /b 1
    )
) else (
    echo [3/4] state.db existant ^(data\state.db^)
)

REM [4/4] Programmer l'ouverture du navigateur dans ~3 secondes
echo [4/4] Demarrage du serveur FastAPI sur http://127.0.0.1:8000/
echo        Le navigateur s'ouvrira automatiquement dans ~3 secondes.
echo        Ctrl+C dans cette fenetre pour arreter le serveur.
echo.
echo   Chart engine: Lightweight Charts (Apache 2.0) via CDN unpkg
echo                 avec SRI sha384, fallback self-host bundle.
echo                 Override debug: set DASHBOARD_CHART_ENGINE=tv_js
echo                 pour forcer l'ancien widget tv.js (regression).
echo.
start "" /B cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000/"

REM Lancer le dashboard (bloquant, Ctrl+C pour arreter)
trader-bot dashboard run --host 127.0.0.1 --port 8000 --persistence-path .\data\state.db

echo.
echo Dashboard arrete.
pause
