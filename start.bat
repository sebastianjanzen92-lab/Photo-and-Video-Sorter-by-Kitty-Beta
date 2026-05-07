@echo off
title PhotoSort AI v3
setlocal

REM Python 3.10.x required (any patch version). insightface/onnxruntime-gpu
REM only ship wheels for cp310 — 3.11+ is NOT supported.
py -3.10 -V >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.10 nicht gefunden.
    echo Bitte Python 3.10.x installieren: https://www.python.org/downloads/
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%v in ('py -3.10 -V 2^>^&1') do set "PYV=%%v"
echo Using Python %PYV%

py -3.10 photosort_ai.py
if errorlevel 1 (
    echo.
    echo Fehler beim Start - siehe errorlog.log
    pause
)

endlocal
