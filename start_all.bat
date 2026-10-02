@echo off
title Smart Space & Energy Optimizer Launcher
echo ========================================================
echo   Smart Space ^& Energy Optimizer - Hackathon PoC
echo ========================================================
echo.
echo [1/2] Starting Backend (FastAPI + YOLOv8 AI CCTV Engine)...
start "Smart Space - Backend (Port 8000)" cmd /k "cd /d %~dp0backend && python main.py"

echo [2/2] Starting Frontend (React + Tailwind Dashboard)...
start "Smart Space - Frontend (Port 5173)" cmd /k "cd /d %~dp0smart-space-poc && npm run dev"

echo.
echo ========================================================
echo Servers launched successfully in dedicated windows!
echo   - Frontend Dashboard: http://localhost:5173
echo   - Backend REST API:   http://localhost:8000/api/tables
echo   - Swagger Docs:       http://localhost:8000/docs
echo   - Live CCTV Stream:   http://localhost:8000/video_feed
echo ========================================================
pause
