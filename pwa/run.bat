@echo off
echo.
echo ========================================
echo   Biometric Wearable PWA
echo ========================================
echo.

if exist node_modules (
    echo Starting development server...
) else (
    echo Installing dependencies...
    call npm install
)

call npm run dev

pause