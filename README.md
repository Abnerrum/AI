# Assistente Web com ChatGPT — versao corrigida

Automacao local em Python com comandos JSON copiados do **site do ChatGPT**, sem API. O ChatGPT nao acessa o computador automaticamente e nao existe interpretacao livre de linguagem natural no programa: ele executa as acoes JSON documentadas.

## Iniciar no Windows

1. Instale Python **3.11 a 3.13** e marque Add Python to PATH.
2. Extraia o ZIP e abra a pasta assistente-web.
3. Execute **INICIAR.bat**. A primeira execucao instala dependencias e Chromium.
4. Para testar o sistema demonstrativo, abra tambem **DEMO.bat**.
5. Cole os comandos de EXEMPLOS_JSON.md no terminal do assistente.

Nao copie ambientes venv de outro computador. O instalador cria um ambiente novo dentro da pasta do projeto. Dados de conversas, anexos, relatorios, sessoes e configuracoes sao mantidos localmente fora da pasta do projeto (no Windows, em `%LOCALAPPDATA%\AssistenteNucleo\AIO`) para evitar bloqueios do OneDrive. Na primeira abertura, o AIO copia os dados antigos para esse local e mantem a copia original intacta. Nenhuma chave de API e necessaria.

## ChatGPT

Cole a instrucao de PROMPT_CHATGPT.md no ChatGPT. Descreva a tarefa, copie o JSON produzido e cole no assistente. O programa mostra resultado e resumo compacto. Confira o comando antes de executar. Nao envie senhas, cookies ou documentos financeiros completos ao chat.

Cole JSON em uma unica linha. Para login, use fazer_login (janela local de senha) ou faca no navegador visivel e pressione ENTER no terminal. Isso inclui verificacoes em duas etapas feitas manualmente.

## Outro computador

1. Neste PC, clique em **EMPACOTAR.bat**. Ele cria `assistente-web.zip` sem venv, sessoes, banco, anexos, conversas e relatorios (cookies e dados nao vao junto).
2. No outro PC, extraia o ZIP e clique em **INICIAR.bat**. Se faltar Python ou Claude Code, ele oferece instalar.
3. Escolha no menu:
   - **1 Claude Desktop**: funciona no plano **gratis** (dentro do limite de mensagens dele) e no pago. Instale o app em https://claude.ai/download e entre com a conta da pessoa.
   - **2 Claude Code**: so plano pago (Pro ou superior). Abre com o modelo Sonnet, que gasta menos.
   - **3 Copiar e colar**: claude.ai ou ChatGPT gratis, sem app.
4. Cada pessoa entra com a propria conta Claude. As senhas dos sites ficam no cofre do Windows daquele PC; na primeira vez a janela de login pede de novo.

Para gastar menos: pecas diretas, conversa nova para cada tarefa, e salve tarefas repetidas como fluxo (depois so "executa o fluxo X").

## Link temporario ou endereco estavel

- A opcao **6 - Gerar link para compartilhar o painel** cria um link rapido temporario, copia-o para a area de transferencia e o mostra no terminal. Cole o link para compartilhar; ele muda quando o tunel e recriado e nao tem prazo de validade garantido.
- Para reutilizar um endereco estavel, registre um dominio, configure-o na sua conta Cloudflare e escolha **7 - Link estavel com dominio Cloudflare**. Na primeira configuracao, o Cloudflare abre a autorizacao da conta e cria um tunel nomeado e um DNS para o dominio. Nas proximas vezes, o programa reutiliza o mesmo hostname.
- Esse endereco estavel ainda encaminha para o painel e Claude executados neste computador. Mantenha o PC ligado, sem suspensao, e deixe aberta a janela da opcao 7; fechar a janela encerra o acesso. Para funcionar com o PC desligado, e necessario migrar a execucao do Claude e os dados para uma hospedagem.
- Compartilhe o endereco apenas com pessoas autorizadas; a senha do painel continua sendo solicitada. Nao envie senhas do painel pelo mesmo canal publico do link.

## Claude (sem copiar e colar)

No INICIAR.bat escolha **1** (Desktop) ou **2** (Code). Ele registra o servidor `servidor_mcp.py` no Claude Code (todas as pastas) e abre o Claude. Tambem funciona no Claude do VS Code numa conversa nova. Peca em portugues, por exemplo: "abre o navegador em http://localhost:5000, eu faco login, depois extrai as ordens e gera um Excel".

- No painel, selecione um dos cinco agentes: **RH, Frotas, Financeiro, Operacional ou Administrativo**. Cada departamento tem conversa, sessao e memoria de procedimentos isoladas, pode receber texto, imagens e documentos e pode trabalhar em paralelo com outro departamento. Sao perfis especializados do mesmo modelo, nao cinco modelos treinados. RH pode usar uma conta Claude Code separada; os demais departamentos continuam usando a conta principal configurada neste computador.
- Em **Mini-agentes**, use os especialistas prontos ou crie ate seis por departamento. O assistente encaminha tarefas automaticamente quando a especialidade combina; eles usam Haiku com limite de quatro turnos. Perguntas simples e tarefas curtas de texto tambem usam Haiku sem delegacao; arquivos, navegacao e tarefas com varias etapas usam Sonnet. Isso evita uma chamada adicional de classificacao; o gasto real depende do contexto, da tarefa e do plano Claude.
- O administrador pode criar um login separado em **Configurar acesso RH**. A conta do RH entra pelo link **Acesso exclusivo do RH** na tela de login, acessa somente o agente de Recursos Humanos e nao pode trocar para outros departamentos. O login fica no cofre do Windows deste computador e a senha e guardada apenas como hash com salt; redefina-a pelo painel administrador.
- Para vincular o Claude do RH, o administrador abre **Conta Claude RH** e inicia o login oficial de `selecao@gruponucleoservice.com.br`. A autenticacao abre em uma nova janela neste computador e deve ser concluida no site oficial da Anthropic; nao digite a senha Claude no painel. A configuracao de autenticacao e isolada da conta Claude principal. O uso requer um plano Claude Code/Claude compativel para essa conta e usa a cota/faturamento dela.
- Marque **Ensinar ou corrigir um processo** ao demonstrar uma rotina. O agente organiza os passos e pede autorizacao antes de registrar ou alterar a memoria daquele departamento. Em **Conhecimentos**, consulte/edite a memoria ativa. Novas memorias ficam em `%LOCALAPPDATA%\AssistenteNucleo\AIO\painel_dados\agentes\<departamento>\`; conhecimentos existentes em `APRENDIZADO.md` sao copiados para os departamentos relacionados na primeira utilizacao.
- Frotas, Financeiro, Operacional e Administrativo podem usar trechos relevantes das conversas anteriores arquivadas do proprio departamento como referencia, sem enviar o historico inteiro. Quando o usuario solicita uma tarefa, a solicitacao autoriza as ferramentas e etapas necessarias dentro do escopo pedido; o agente nao pede autorizacao adicional. Conversas antigas servem apenas como referencia, nao como autorizacao para novas tarefas.
- Ao pedir um relatorio web ou dashboard como Power BI, esses quatro agentes usam somente arquivos enviados ou fontes indicadas pelo usuario. Se faltar algum dado essencial, perguntam para esclarecer; caso contrario, geram um HTML local, responsivo e interativo na pasta local do AIO `relatorios/<departamento>/`, sem bibliotecas ou conexoes externas, e respondem com um link para abrir no painel. Use **Compartilhar** ao lado do link do relatorio para criar um link publico somente de leitura; qualquer pessoa com o link podera ver aquele relatorio. O link permanece ativo ate ser revogado em **Links publicos**, onde tambem e possivel copia-lo novamente. O relatorio continua servido sem cache e em contexto isolado do navegador; o compartilhamento nao publica no servico Power BI. Para abrir fora da rede local, inicie antes a opcao **6** (link temporario) ou **7** (dominio Cloudflare); o computador e o tunel precisam permanecer ligados.
- Login automatico: na primeira vez em cada site abre uma janela no PC pedindo usuario e senha; fica no Gerenciador de Credenciais do Windows (nem o Claude nem arquivos do projeto veem a senha). Para trocar, peca "esquece o login do site X".
- Codigo de verificacao (2FA) voce digita no navegador e avisa no chat.
- O Claude tambem clica, digita, escolhe opcoes, le a pagina e lista botoes/campos, sempre devolvendo pouco texto.
- Tabelas ficam no computador; o Claude recebe so total, colunas e 3 linhas.
- Envio de formulario usa a ferramenta `submeter_formulario`: a solicitacao do usuario autoriza o envio, sem pedir confirmacao adicional. A ferramenta continua exigindo previa, chave unica e verificacao de sucesso.
- Fluxos com envio dentro sao cancelados no modo Claude; envie pela ferramenta propria.
- No painel, **Conhecimentos** abre a memoria local `APRENDIZADO.md`, que voce pode consultar e editar. So as secoes relacionadas a pergunta sao enviadas, e Claude pede confirmacao antes de guardar um novo procedimento; isso evita repetir instrucoes e mandar o arquivo inteiro em toda conversa.
- O painel limita inicialmente o uso a **150 mensagens por dia**, com contador salvo localmente e reiniciado a cada dia. Ao atingir o teto, use **Destravar** para liberar mensagens sem esse limite; **Ativar trava** volta a limitar. O contador mede mensagens, nao creditos exatos, e nao controla o uso feito fora do painel. A selecao automatica de Haiku/Sonnet reduz o custo em tarefas simples, mas nao garante um valor especifico de economia.

## Importar conversas e projetos do Claude

No Claude, solicite uma exportacao em **Configuracoes > Privacidade > Exportar dados**. Abra **Mais > Importar conversas do Claude**. Se recebeu um manifesto JSON, escolha **Abrir manifesto JSON**: a AIO valida o formato localmente e mostra os links sem acessa-los, pois o Claude informa que eles podem ser de uso unico. Abra cada link no navegador, baixe todos os ZIPs e depois escolha **Selecionar ZIPs baixados** para importa-los juntos. Tambem sao aceitos ZIPs de memoria Claude com arquivos Markdown: memórias gerais ficam na pasta **Claude - Memórias Gerais** e memórias de projeto vão para a pasta correspondente no departamento mapeado. ZIPs sem projetos, conversas ou memórias reconhecidos retornam uma mensagem de erro em vez de um resultado vazio. Se uma versao anterior da AIO ja tentou acessar o manifesto, solicite uma nova exportacao, pois algum link pode ter sido usado. A mesma exportacao pode ser enviada novamente sem duplicar o que ja foi importado. Os arquivos baixados sao processados temporariamente e nao ficam guardados pelo painel.

## Relatorio sem reenviar os dados

Apos extrair a tabela, os registros ficam na memoria, separados por usuario. Gere o Excel assim:

```json
{"acao":"gerar_excel","usuario":"abner","params":{"nome_arquivo":"relatorio.xlsx"}}
```

Os arquivos sao salvos em relatorios/abner. Ao encerrar, os dados em memoria sao descartados. Uma nova extracao que falha invalida os dados anteriores, evitando exportar uma consulta antiga por engano.

## Lancamentos

Preencha primeiro com preencher_formulario. O envio exige chave_unica e texto_sucesso ou seletor_sucesso, verifica a previa e pede confirmacao no terminal, inclusive dentro de fluxos. O indicador de sucesso deve ser especifico e ausente antes do envio.

A chave fica registrada como incerta antes de enviar. So e marcada concluida apos verificar sucesso. Se a confirmacao falhar, consulte o site antes de reenviar. O programa nao faz retry automatico e nao fornece reconciliacao automatica de resultados incertos.

## Limites e privacidade

- **Clara ainda nao integrada**: e preciso configurar e testar URLs, seletores, filtros, campos e indicador de sucesso do sistema real. Nao foram feitos lancamentos na Clara.
- O controle de duplicidade local depende de uma chave unica consistente; nao substitui a verificacao do registro no site.
- Extracao suporta tabelas HTML convencionais. Tabelas virtualizadas, iframes e interfaces especiais precisam de adaptacao.
- Sessoes do navegador contem cookies locais; proteja a pasta sessoes. Historico guarda metadados, sem valores dos formularios.
- Fluxos sao compartilhados no programa local. Separacao de sessoes nao e autenticacao multiusuario; use contas Windows separadas em computadores compartilhados.
- O site demo tem dados simulados em memoria e credenciais admin/1234. Use somente para testes locais.

## Verificacao realizada

11 testes de regressao e teste real de navegador contra o demo: login, 67 registros em 7 paginas, Excel e envio com verificacao. Windows .bat foi revisado, mas nao executado neste ambiente Linux. Clara e acesso ao site do ChatGPT nao foram testados.

Para repetir: instale pytest separadamente (`python -m pip install pytest`) e execute `python -m pytest -q`. O teste `python tests/verificar_demo.py` inicia seu proprio servidor local na porta 5000; feche DEMO.bat antes.
