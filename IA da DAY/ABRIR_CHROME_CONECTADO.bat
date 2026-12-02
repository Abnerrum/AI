@echo off
rem Abre o Chrome que o Assistente consegue acessar (porta local 9223, so neste PC).
rem Perfil proprio: faca login nos sites (COS, GSPN...) uma vez; ele guarda.
set "PERFIL=%LOCALAPPDATA%\AssistenteNucleo\Chrome-usuario"
set "EXE=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%EXE%" set "EXE=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%EXE%" set "EXE=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not exist "%EXE%" (echo Google Chrome nao encontrado. & pause & exit /b 1)
if not exist "%PERFIL%" mkdir "%PERFIL%"
start "" "%EXE%" --remote-debugging-port=9223 --remote-debugging-address=127.0.0.1 --user-data-dir="%PERFIL%" --no-first-run %*
