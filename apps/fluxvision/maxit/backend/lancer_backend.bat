@echo off
REM Lance l'API du conseiller IA (accessible depuis le telephone sur le meme reseau Wi-Fi)
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env" >nul
python -m pip install -r requirements.txt --quiet
if not exist "donnees\communes.json" python preparer_donnees.py
echo.
echo Adresse a saisir dans l'application : http://VOTRE_IP_LOCALE:8000  (voir ipconfig, carte Wi-Fi)
echo.
python -m uvicorn main:app --host 0.0.0.0 --port 8000
pause
