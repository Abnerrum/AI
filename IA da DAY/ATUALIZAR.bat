@echo off
rem Atualiza o Assistente a partir do ZIP da versao nova, sem perder memorias,
rem conversas, anexos, skills e configuracoes deste computador.
rem Feche o painel antes de atualizar.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0atualizar.ps1" %*
pause
