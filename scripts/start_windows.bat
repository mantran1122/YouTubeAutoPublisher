@echo off
chcp 65001 >nul
title DangVideoTuDong - Khoi dong he thong
echo ========================================================
echo  DangVideoTuDong - YouTube Auto Publisher
echo ========================================================

cd /d "%~dp0.."

if not exist ".env" (
    echo [THONG BAO] Chua co .env, dang tao tu .env.example...
    copy ".env.example" ".env"
)

echo.
echo [1/2] Dang khoi dong Backend FastAPI tai cong 8000...
start "DangVideoTuDong - Backend (Port 8000)" cmd /k "set PYTHONPATH=backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

timeout /t 2 /nobreak >nul

echo.
echo [2/2] Dang khoi dong Frontend Dashboard tai cong 5173...
start "DangVideoTuDong - Frontend (Port 5173)" cmd /k "cd frontend && npm run dev"

timeout /t 2 /nobreak >nul

echo.
echo ========================================================
echo  He thong da khoi dong thanh cong!
echo  - Dashboard: http://localhost:5173
echo  - API Docs:  http://127.0.0.1:8000/docs
echo ========================================================
start http://localhost:5173
pause
