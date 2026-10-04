@echo off
title SmartSeat AI Launcher
set ROOT=%~dp0..
set PYTHON=python
if exist "%ROOT%\backend\.venv\Scripts\python.exe" set PYTHON="%ROOT%\backend\.venv\Scripts\python.exe"

echo ========================================================
echo   SmartSeat AI - Zone Occupancy
echo ========================================================
echo.
echo [1/2] Starting backend (FastAPI + YOLOv8)...
start "SmartSeat AI - Backend (8000)" cmd /k "cd /d %ROOT%\backend && %PYTHON% run.py"

echo [2/2] Starting frontend (React dashboard)...
start "SmartSeat AI - Frontend (5173)" cmd /k "cd /d %ROOT%\frontend && npm run dev"

echo.
echo ========================================================
echo   Dashboard:    http://localhost:5173
echo   Status API:   http://localhost:8000/api/status
echo   Swagger docs: http://localhost:8000/docs
echo   CCTV stream:  http://localhost:8000/view
echo ========================================================
pause
