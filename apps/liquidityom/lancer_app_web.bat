@echo off
REM Lance l application web Liquidity OM (console Orange + espace prestataires)
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env" >nul
python -m pip install -r requirements.txt --quiet
echo.
echo Ouvrir http://localhost:8010  (depuis un telephone : http://ADRESSE_IP_DU_PC:8010)
echo.
cd backend
python -m uvicorn main:app --host 0.0.0.0 --port 8010
pause
