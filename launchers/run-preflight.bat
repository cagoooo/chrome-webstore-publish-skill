@echo off
setlocal
chcp 65001 >nul

echo ============================================================
echo   Chrome Web Store Pre-Submission Preflight Check
echo ============================================================
echo.

set "SCRIPT=%~dp0..\skills\chrome-webstore-publish\scripts\preflight_check.py"
if not exist "%SCRIPT%" (
  echo [ERROR] Cannot find preflight_check.py:
  echo   %SCRIPT%
  pause
  exit /b 1
)

set "EXT_DIR=%~1"
if "%EXT_DIR%"=="" (
  set /p EXT_DIR=Enter or drag-and-drop your extension folder path: 
)
set "EXT_DIR=%EXT_DIR:"=%"

if "%EXT_DIR%"=="" (
  echo [INFO] No folder path provided. Cancelled.
  pause
  exit /b 1
)

set "LISTING_FILE="
set /p LISTING_FILE=Optional store listing file path (press Enter to skip): 
set "LISTING_FILE=%LISTING_FILE:"=%"

set "BASELINE_FILE="
set /p BASELINE_FILE=Optional store-baseline.json path (press Enter to skip): 
set "BASELINE_FILE=%BASELINE_FILE:"=%"

where py >nul 2>&1
if %errorlevel%==0 (
  set "PY_CMD=py -3"
) else (
  where python >nul 2>&1
  if %errorlevel%==0 (
    set "PY_CMD=python"
  ) else (
    echo [ERROR] Python 3 not found. Please install Python 3.9+ first.
    pause
    exit /b 1
  )
)

echo.
echo Running preflight check...
echo.

if not "%LISTING_FILE%"=="" (
  if not "%BASELINE_FILE%"=="" (
    %PY_CMD% "%SCRIPT%" --ext-dir "%EXT_DIR%" --listing "%LISTING_FILE%" --baseline "%BASELINE_FILE%"
  ) else (
    %PY_CMD% "%SCRIPT%" --ext-dir "%EXT_DIR%" --listing "%LISTING_FILE%"
  )
) else (
  if not "%BASELINE_FILE%"=="" (
    %PY_CMD% "%SCRIPT%" --ext-dir "%EXT_DIR%" --baseline "%BASELINE_FILE%"
  ) else (
    %PY_CMD% "%SCRIPT%" --ext-dir "%EXT_DIR%"
  )
)

set "EXIT_CODE=%errorlevel%"
echo.
if %EXIT_CODE%==0 (
  echo [OK] Preflight passed with exit code 0.
) else (
  echo [BLOCKED] Preflight found blocking issues (exit code %EXIT_CODE%).
)
echo.
pause
exit /b %EXIT_CODE%
