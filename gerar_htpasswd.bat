@echo off
rem Gera o .htpasswd (usuario e senha) do painel no Hostinger. A senha e digitada so aqui.
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" "%~dp0gerar_htpasswd.py"
echo.
pause
