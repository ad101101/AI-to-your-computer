@echo off
rem Double-click this file to start Steward. The first run sets everything up (a few minutes).
title Steward
set "SELF=%~f0"
cd /d "%~dp0"
if exist "app\steward.py" cd app

set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY goto nopython

rem Open Steward's own window. It does all the setting up, so this black window can close.
rem The rest of this file is the old way, in this window: for when that can't open, or if you
rem start this file with something after its name, like --text.
if "%~1"=="" (%PY% app.py --launch && exit 0)

if exist ".venv\Scripts\python.exe" goto venvready
echo First run: getting Steward ready. This takes a few minutes, once.
%PY% -m venv .venv
if errorlevel 1 goto fail
:venvready
call ".venv\Scripts\activate.bat"
rem Get the newest Steward first. (One line on purpose: this file may be replaced by the update.)
python update.py & if errorlevel 3 (start "Steward" "%SELF%" %* & exit)

if exist ".venv\steward-installed.txt" goto installed
echo.
echo Downloading and installing the parts Steward needs. This can take a few minutes...
python -m pip install --upgrade pip
python install_deps.py
if errorlevel 1 goto fail
echo done> ".venv\steward-installed.txt"
echo Parts installed.
:installed
python make_shortcut.py --first-run

if not defined GROQ_API_KEY if exist "groq_key.txt" set /p GROQ_API_KEY=<"groq_key.txt"
if not defined GEMINI_API_KEY if exist "gemini_key.txt" set /p GEMINI_API_KEY=<"gemini_key.txt"
if not defined ANTHROPIC_API_KEY if exist "api_key.txt" set /p ANTHROPIC_API_KEY=<"api_key.txt"
if defined GROQ_API_KEY goto run
if defined GEMINI_API_KEY goto offergroq
if defined ANTHROPIC_API_KEY goto offergroq

echo.
echo Steward needs a brain. Pick one (you only do this once):
echo   1 = Groq: FREE with a free account. The fastest. (Recommended)
echo   2 = Google Gemini: FREE key, daily limits. Google may use your requests to improve its products.
echo   3 = Claude: paid, about 1 to 2 cents a command, the smartest.
choice /c 123 /n /m "Press 1, 2 or 3: "
if errorlevel 3 goto claudekey
if errorlevel 2 goto geminikey
goto groqkey

:offergroq
if exist "groq_skip.txt" goto run
echo.
echo ================================================================
echo  NEW: Steward can think with Groq. FREE with a free account,
echo  and much faster. Your current key stays as the backup.
echo ================================================================
choice /c GS /n /m "Press G to set up Groq (2 minutes), or S to skip: "
if errorlevel 2 goto skipgroq

:groqkey
echo.
echo How to get your free Groq key:
echo   1. A web page opens now (console.groq.com).
echo   2. Sign in or make a free account. "Continue with Google" is the easiest.
echo   3. Click "Create API Key", type any name (like Steward), click Submit.
echo   4. Click the Copy button next to the key.
echo   5. Come back to this window, right-click to paste, and press Enter.
start "" "https://console.groq.com/keys"
set /p GROQ_API_KEY=Paste your Groq key here and press Enter: 
if not defined GROQ_API_KEY goto skipgroq
>"groq_key.txt" echo %GROQ_API_KEY%
cls
echo Groq key saved in groq_key.txt (cleared from the screen so it stays private).
goto run
:skipgroq
echo skipped> "groq_skip.txt"
echo OK, no Groq for now. (To add it later, delete groq_skip.txt in the app folder.)
if defined GEMINI_API_KEY goto run
if defined ANTHROPIC_API_KEY goto run
echo Steward still needs a brain, so let's set up Google Gemini instead.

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
echo Starting Steward. Just ask him a question. Press Ctrl+Shift+X to stop him at any time.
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
