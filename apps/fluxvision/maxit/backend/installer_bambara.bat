@echo off
REM Installe les dependances et telecharge les modeles bambara (une seule fois, ~3 Go)
cd /d "%~dp0"
python -m pip install -r requirements.txt -r requirements-bambara.txt
if errorlevel 1 (
  echo.
  echo Echec de l'installation. Si NeMo ne s'installe pas sous Windows, voir le README section "Bambara en local".
  pause
  exit /b 1
)
python telecharger_modeles_bambara.py
python telecharger_modeles_bambara.py --verifier
pause
