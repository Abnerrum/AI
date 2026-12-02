@echo off
rem Rotina semanal (segunda 20h) chamada pelo Agendador de Tarefas: baixa os informes Samsung novos.
rem Permissoes explicitas (--allowedTools): so o necessario para buscar e-mails, ler/gravar a pasta Fechamentos Samsung e usar o Chrome.
cd /d "C:\Users\Samsung\OneDrive - NUCLEO SERVICE COMERCIO E SERVICOS EM TELECOMUNICACOES LTDA\Área de Trabalho\IA\IA\assistente-web"
echo [%date% %time%] inicio >> "%~dp0rotina_informes_samsung.log"
"C:\Users\Samsung\.local\bin\claude.exe" --chrome -p "Rode a skill baixar-informes-samsung: baixe do Outlook (FECHAMENTO SAMSUNG) os informes 2446971_Informe.xls novos para ESTOQUE\01 ESTOQUE TÉCNICO CSP\Fechamentos Samsung, sem repetir os ja baixados. Nao envie nem responda e-mails. Ao final, diga quantos arquivos foram baixados." --allowedTools "mcp__claude_ai_Microsoft_365__outlook_email_search" "Read" "Glob" "PowerShell" "mcp__claude-in-chrome__tabs_context_mcp" "mcp__claude-in-chrome__tabs_create_mcp" "mcp__claude-in-chrome__navigate" "mcp__claude-in-chrome__javascript_tool" "mcp__claude-in-chrome__computer" "mcp__claude-in-chrome__find" "mcp__claude-in-chrome__read_page" "mcp__claude-in-chrome__get_page_text" >> "%~dp0rotina_informes_samsung.log" 2>&1
echo [%date% %time%] fim >> "%~dp0rotina_informes_samsung.log"
