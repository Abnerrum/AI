@echo off
rem Abre o Edge que o Assistente consegue acessar (porta local 9222, so neste PC).
rem Perfil proprio: faca login nos sites (COS, GSPN...) uma vez; ele guarda.
set "PERFIL=%LOCALAPPDATA%\AssistenteNucleo\Edge-usuario"
set "EXE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EXE%" set "EXE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EXE%" set "EXE=%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EXE%" (echo Microsoft Edge nao encontrado. & pause & exit /b 1)
if not exist "%PERFIL%" mkdir "%PERFIL%"
start "" "%EXE%" --remote-debugging-port=9222 --remote-debugging-address=127.0.0.1 --user-data-dir="%PERFIL%" --no-first-run %*
