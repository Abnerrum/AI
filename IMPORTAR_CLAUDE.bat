@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "EXPORT="
for /f "delims=" %%f in ('dir /b /o-d "%USERPROFILE%\Downloads\data-*.zip" 2^>nul') do if not defined EXPORT set "EXPORT=%USERPROFILE%\Downloads\%%f"
if not defined EXPORT (
 echo Nenhum export do claude.ai encontrado em Downloads ^(data-....zip^).
 echo No claude.ai: Configuracoes ^> Privacidade ^> Exportar dados. Baixe o .zip do e-mail e rode de novo.
 pause
 exit /b 1
)
echo Importando "%EXPORT%"...
"venv\Scripts\python.exe" importar_claude.py "%EXPORT%"
echo.
echo Reinicie o painel e aperte Ctrl+F5 para ver as pastas.
pause
