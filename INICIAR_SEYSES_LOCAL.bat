@echo off
chcp 65001 >nul
title SEYSES Labor Compliance 360 - Servidor Local
cd /d "%~dp0"

echo ============================================================
echo   SEYSES Labor Compliance 360 - Inicio Independiente (Local)
echo ============================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3 no esta instalado en este PC.
    echo Descargalo desde: https://www.python.org/downloads/
    echo (Marca la casilla "Add Python to PATH" al instalar.)
    pause
    exit /b 1
)

echo Verificando dependencias de Python...
python -c "import aiohttp, openpyxl, xlsxwriter, tzdata" >nul 2>&1
if errorlevel 1 (
    echo Instalando dependencias necesarias por primera vez...
    python -m pip install aiohttp openpyxl XlsxWriter tzdata
    if errorlevel 1 (
        echo [ERROR] No se pudieron instalar las dependencias. Verifica conexion a Internet.
        pause
        exit /b 1
    )
)

set APP_HOST=127.0.0.1
set APP_PORT=8080

echo.
echo Iniciando servidor en http://127.0.0.1:8080 ...
echo (No cierres esta ventana mientras uses la plataforma.)
echo.
start "" /min cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8080"
python "%~dp0run.py"
pause
