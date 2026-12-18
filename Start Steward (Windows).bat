@echo off
rem Double-click this file to start Steward. The first run sets everything up (a few minutes).
title Steward
cd /d "%~dp0"
if exist "app\steward.py" cd app

set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY goto nopython

if exist ".venv\Scripts\python.exe" goto venvready
echo First run: getting Steward ready. This takes a few minutes, once.
%PY% -m venv .venv
if errorlevel 1 goto fail
:venvready
call ".venv\Scripts\activate.bat"
rem Get the newest Steward first. (One line on purpose: this file may be replaced by the update.)
python update.py & if errorlevel 3 (start "Steward" "%~f0" %* & exit)

if exist ".venv\steward-installed.txt" goto installed
echo.
echo Downloading and installing the parts Steward needs. This can take a few minutes...
python -m pip install --upgrade pip
python install_deps.py
if errorlevel 1 goto fail
echo done> ".venv\steward-installed.txt"
echo Parts installed.
:installed

if defined ANTHROPIC_API_KEY goto run
if defined GEMINI_API_KEY goto run
if exist "gemini_key.txt" set /p GEMINI_API_KEY=<"gemini_key.txt"
if defined GEMINI_API_KEY goto run
if exist "api_key.txt" set /p ANTHROPIC_API_KEY=<"api_key.txt"
if defined ANTHROPIC_API_KEY goto run

echo.
echo Steward needs a brain. Pick one (you only do this once):
echo   1 = Google Gemini: FREE key, daily limits. Google may use your requests to improve its products.
echo   2 = Claude: paid, about 1 to 2 cents a command, the smartest.
choice /c 12 /n /m "Press 1 or 2: "
if errorlevel 2 goto claudekey

:geminikey
echo.
echo Opening Google AI Studio. Sign in with Google, click "Create API key", and copy it.
start "" "https://aistudio.google.com/apikey"
set /p GEMINI_API_KEY=Paste your Gemini key here and press Enter: 
if not defined GEMINI_API_KEY goto geminikey
>"gemini_key.txt" echo %GEMINI_API_KEY%
cls
echo Key saved in gemini_key.txt (cleared from the screen so it stays private).
goto run

:claudekey
echo.
echo Get a Claude key at https://console.anthropic.com  (API Keys, then Create Key).
echo Paste it below and press Enter. It is saved in api_key.txt in this folder.
echo (Signed in with "ant auth login" instead? Just press Enter.)
set /p ANTHROPIC_API_KEY=API key: 
if defined ANTHROPIC_API_KEY (>"api_key.txt" echo %ANTHROPIC_API_KEY%)
cls

:run
echo.
echo Starting Steward. Say "Steward" to wake him. Press Ctrl+Shift+X to stop him at any time.
python steward.py %*
pause
exit /b

:nopython
echo Steward needs Python 3.10 or newer.
echo Opening python.org now. Install it, tick "Add Python to PATH", then double-click this file again.
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:fail
echo.
echo Something went wrong during setup. Scroll up to see the error, or delete the .venv folder and try again.
pause
exit /b 1
