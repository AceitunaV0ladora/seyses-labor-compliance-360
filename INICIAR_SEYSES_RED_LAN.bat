@echo off
chcp 65001 >nul
title SEYSES Labor Compliance 360 - Servidor Red Local (LAN)
cd /d "%~dp0"

echo ============================================================
echo   SEYSES Labor Compliance 360 - Acceso desde otros PCs (LAN)
echo ============================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3 no esta instalado en este PC.
    echo Descargalo desde: https://www.python.org/downloads/
    pause
    exit /b 1
)

python -c "import aiohttp, openpyxl, xlsxwriter, tzdata" >nul 2>&1
if errorlevel 1 (
    echo Instalando dependencias necesarias por primera vez...
    python -m pip install aiohttp openpyxl XlsxWriter tzdata
)

set APP_HOST=0.0.0.0
set APP_PORT=8080

echo Direcciones IP de este equipo (comparte http://IP:8080 con otros PCs de tu red):
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do (
    echo    -^> http://%%a:8080
)
echo    -^> Local en este PC: http://127.0.0.1:8080
echo.
echo NOTA: Si Windows Firewall muestra un aviso, pulsa "Permitir acceso" en redes privadas.
echo (No cierres esta ventana mientras otros PCs usen la plataforma.)
echo.
python "%~dp0run.py"
pause
