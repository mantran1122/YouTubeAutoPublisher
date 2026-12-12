@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title DangVideoTuDong - Khoi dong he thong
echo ========================================================
echo  DangVideoTuDong - YouTube Auto Publisher
echo ========================================================

cd /d "%~dp0.."

if not exist ".env" (
    echo [THONG BAO] Chua co .env, dang tao tu .env.example...
    copy ".env.example" ".env" >nul
)

rem --- Doc HOST / PORT / FRONTEND_PORT tu .env (khong hard-code cong trong script) ---
set "BACKEND_HOST=127.0.0.1"
set "BACKEND_PORT=8010"
set "FRONTEND_PORT=5280"
for /f "usebackq tokens=1,2 delims==" %%A in (".env") do (
    if /i "%%A"=="HOST" set "BACKEND_HOST=%%B"
    if /i "%%A"=="PORT" set "BACKEND_PORT=%%B"
    if /i "%%A"=="FRONTEND_PORT" set "FRONTEND_PORT=%%B"
)

rem --- Canh bao neu cong dang bi ung dung khac chiem ---
netstat -ano | findstr /r /c:"127.0.0.1:%BACKEND_PORT% .*LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo [CANH BAO] Cong %BACKEND_PORT% da co tien trinh khac dang lang nghe.
    echo            Backend se KHONG khoi dong duoc. Doi PORT trong .env hoac tat ung dung do.
    echo.
    pause
)

echo.
echo [1/2] Dang khoi dong Backend FastAPI tai http://%BACKEND_HOST%:%BACKEND_PORT% ...
start "DangVideoTuDong - Backend (%BACKEND_PORT%)" cmd /k "set PYTHONPATH=backend && python -m uvicorn app.main:app --host %BACKEND_HOST% --port %BACKEND_PORT% --reload"

timeout /t 3 /nobreak >nul

echo.
echo [2/2] Dang khoi dong Frontend Dashboard tai cong %FRONTEND_PORT% ...
start "DangVideoTuDong - Frontend (%FRONTEND_PORT%)" cmd /k "cd frontend && npm run dev"

timeout /t 4 /nobreak >nul

echo.
echo ========================================================
echo  He thong da khoi dong!
echo  - Dashboard: http://localhost:%FRONTEND_PORT%
echo  - API Docs:  http://%BACKEND_HOST%:%BACKEND_PORT%/docs
echo ========================================================
start "" "http://localhost:%FRONTEND_PORT%"
endlocal
pause
