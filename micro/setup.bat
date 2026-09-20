@echo off
setlocal

set "STUB_LOC=typings\esp32c3"
set "STUB_PKG=micropython-esp32-esp32_generic_c3-stubs"

:: Check for python3 or python using 'where'
where python3 >nul 2>&1
if not errorlevel 1 (
    set "PYTHON=python3"
) else (
    where python >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON=python"
    ) else (
        echo [!] python not found
        exit /b 1
    )
)

:: Create .venv
if not exist ".venv" (
    %PYTHON% -m venv .venv
    if errorlevel 1 exit /b %errorlevel%
    echo [+] Created venv
) else (
    echo [*] venv found
)

:: Activate venv (using 'call' ensures execution returns to this script)
call .venv\Scripts\activate.bat
if errorlevel 1 exit /b %errorlevel%

:: Install build tools
pip install --upgrade pip
if errorlevel 1 exit /b %errorlevel%
pip install -q -r requirements.txt
if errorlevel 1 exit /b %errorlevel%

:: Install esp32c3 stubs
if not exist "%STUB_LOC%" (
    echo [+] Installing stub files
    mkdir "%STUB_LOC%"
    if errorlevel 1 exit /b %errorlevel%
    pip install "%STUB_PKG%" --target "%STUB_LOC%" --no-user
    if errorlevel 1 exit /b %errorlevel%
) else (
    echo [*] Stubs found
)

echo [*] Success!