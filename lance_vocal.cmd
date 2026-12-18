@echo off
title Agent vocal (prototype Python)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo === Agent vocal local (Parakeet + Qwen3) ===
echo [Entree] ecouter / couper   [q] quitter
C:\ProgramData\anaconda3\envs\thoth\python.exe src\main.py
echo.
echo === arrete ===
pause
