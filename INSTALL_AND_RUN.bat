@echo off
setlocal
cd /d "%~dp0"
title Smart VLSM Planner
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py") else (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10+ from python.org, tick "Add Python to PATH", then run this file again.
  pause
  exit /b 1
)
%PY% -m pip install -r requirements.txt
echo Starting Smart VLSM Planner...
%PY% smart_vlsm_planner.py
if errorlevel 1 pause
