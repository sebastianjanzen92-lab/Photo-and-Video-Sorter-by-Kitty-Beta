@echo off
title PhotoSort AI v3
setlocal

set "REQUIRED_VER=3.10.11"

py -3.10 -V >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.10 nicht gefunden.
    echo Bitte Python %REQUIRED_VER% installieren: https://www.python.org/downloads/release/python-31011/
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%v in ('py -3.10 -V 2^>^&1') do set "PYV=%%v"

if not "%PYV%"=="%REQUIRED_VER%" (
    echo ERROR: Python %PYV% gefunden, benoetigt wird exakt %REQUIRED_VER%.
    echo Andere Versionen brechen insightface/onnxruntime.
    echo Download: https://www.python.org/downloads/release/python-31011/
    pause
    exit /b 1
)

py -3.10 photosort_ai.py
if errorlevel 1 (
    echo.
    echo Fehler beim Start - siehe photosort_ai.log
    pause
)

endlocal
