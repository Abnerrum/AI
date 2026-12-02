import asyncio
import json
import os
import sys
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

cofre = {}
keyring_falso = types.ModuleType("keyring")
keyring_falso.get_password = lambda servico, usuario: cofre.get((servico, usuario))
keyring_falso.set_password = lambda servico, usuario, valor: cofre.__setitem__((servico, usuario), valor)
with patch.dict(sys.modules, {"keyring": keyring_falso}):
    import painel


class AgentesDepartamentoTest(unittest.TestCase):
    def setUp(self):
        cofre.clear()
        self.temp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.temp.name)
        legado = self.pasta / "APRENDIZADO.md"
        legado.write_text(
            "# Aprendizado\n\n"
            "## Usuario\n- Prefere respostas curtas.\n\n"
            "## Como trabalhar\n- Confirmar antes de executar.\n\n"
            "## Fatura Clara\n- Conferir contas no Conta Azul.\n\n"
            "## Cobli\n- Consultar veiculos da frota.\n\n"
            "## COS (mapa do menu)\n- Abrir ordem de servico.\n",
            encoding="utf-8",
        )
        self.conversa_legada = self.pasta / "conversa.json"
        patches = (
            patch.object(painel, "DADOS", str(self.pasta)),
            patch.object(painel, "AGENTES_DIR", str(self.pasta / "agentes")),
            patch.object(painel, "CONVERSA", str(self.conversa_legada)),
            patch.object(painel, "CONHECIMENTO", str(legado)),
            patch.object(painel, "USO_CLAUDE", str(self.pasta / "uso.json")),
            patch.object(painel, "LIMITE_DIARIO", 150),
            patch.dict(painel.atuais, {}, clear=True),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.addCleanup(self.temp.cleanup)

    def cliente(self):
        cliente = painel.app.test_client()
        with cliente.session_transaction() as sessao:
            sessao["ok"] = True
        return cliente

    def test_disponibiliza_os_cinco_departamentos(self):
        resposta = self.cliente().get("/api/agentes")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json["perfil"], "admin")
        self.assertEqual(
            [agente["id"] for agente in resposta.json["agentes"]],
            ["rh", "frotas", "financeiro", "operacional", "administrativo"],
        )

    def test_login_rh_tem_acesso_exclusivo_ao_departamento(self):
        administrador = self.cliente()
        acesso_inicial = administrador.get("/api/acesso-rh")
        self.assertEqual(acesso_inicial.status_code, 200)
        self.assertFalse(acesso_inicial.json["configurado"])
        configuracao = administrador.post(
            "/api/acesso-rh",
            json={"usuario": "Equipe-Área", "senha": "senha-segura-123",
                  "repetir": "senha-segura-123"},
            headers={"X-Painel": "1"},
        )
        self.assertEqual(configuracao.status_code, 200)
        self.assertNotIn("senha-segura-123", configuracao.get_data(as_text=True))
        self.assertNotIn("senha-segura-123", cofre[(painel.COFRE_RH, "conta")])

        rh = painel.app.test_client()
        login = rh.post(
            "/login-rh",
            data={"usuario": "equipe-área", "senha": "senha-segura-123"},
        )
        self.assertEqual(login.status_code, 302)

        agentes = rh.get("/api/agentes")
        self.assertEqual(agentes.status_code, 200)
        self.assertEqual(agentes.json["perfil"], "rh")
        self.assertEqual([agente["id"] for agente in agentes.json["agentes"]], ["rh"])
        self.assertEqual(rh.get("/api/conversa").json["agente"], "rh")
        negado = rh.get("/api/conversa?agente=financeiro")
        self.assertEqual(negado.status_code, 403)
        self.assertIn("somente o departamento de RH", negado.json["erro"])
        self.assertEqual(rh.get("/api/conhecimentos?agente=operacional").status_code, 403)
        self.assertEqual(
            rh.post(
                "/api/mensagem",
                data={"agente": "frotas", "texto": "Consultar frota"},
                headers={"X-Painel": "1"},
            ).status_code,
            403,
        )
        self.assertEqual(rh.get("/api/acesso-rh").status_code, 403)
        self.assertEqual(rh.get("/api/claude-rh").status_code, 403)
        self.assertEqual(
            rh.post("/api/claude-rh/login", headers={"X-Painel": "1"}).status_code,
            403,
        )
        self.assertEqual(rh.get("/api/limite").status_code, 403)

    def test_mensagem_de_rh_exige_a_conta_claude_correta(self):
        with patch.object(painel, "_status_claude_rh", return_value={
            "instalado": True,
            "conectado": False,
            "email_esperado": painel.CLAUDE_RH_EMAIL,
        }):
            resposta = self.cliente().post(
                "/api/mensagem",
                data={"agente": "rh", "texto": "Olá"},
                headers={"X-Painel": "1"},
            )

        self.assertEqual(resposta.status_code, 503)
        self.assertIn(painel.CLAUDE_RH_EMAIL, resposta.json["erro"])

    def test_login_rh_recusa_senha_incorreta(self):
        painel.definir_acesso_rh("equipe-rh", "senha-segura-123")
        resposta = self.cliente().post(
            "/login-rh",
            data={"usuario": "equipe-rh", "senha": "senha-incorreta"},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("Login ou senha incorretos", resposta.get_data(as_text=True))

    def test_conta_claude_rh_usa_configuracao_de_autenticacao_separada(self):
        saida = json.dumps({
            "loggedIn": True,
            "email": painel.CLAUDE_RH_EMAIL,
        })
        resultado = subprocess.CompletedProcess(
            args=["claude", "auth", "status", "--json"],
            returncode=0,
            stdout=saida,
            stderr="",
        )
        with (
            patch.dict(os.environ, {
                "ANTHROPIC_API_KEY": "nao-usar",
                "CLAUDE_CODE_OAUTH_TOKEN": "nao-usar",
            }),
            patch.object(painel, "_caminho_claude", return_value="claude"),
            patch.object(painel.subprocess, "run", return_value=resultado) as executar,
        ):
            status = painel._status_claude_rh()

        self.assertTrue(status["conectado"])
        self.assertEqual(status["email_esperado"], painel.CLAUDE_RH_EMAIL)
        self.assertEqual(
            executar.call_args.kwargs["env"]["CLAUDE_CONFIG_DIR"],
            painel.CLAUDE_RH_CONFIG,
        )
        self.assertNotIn("ANTHROPIC_API_KEY", executar.call_args.kwargs["env"])

    def test_conta_claude_rh_recusa_outra_conta(self):
        resultado = subprocess.CompletedProcess(
            args=["claude", "auth", "status", "--json"],
            returncode=0,
            stdout=json.dumps({"loggedIn": True, "email": "outra-conta@example.com"}),
            stderr="",
        )
        with (
            patch.object(painel, "_caminho_claude", return_value="claude"),
            patch.object(painel.subprocess, "run", return_value=resultado),
        ):
            status = painel._status_claude_rh()

        self.assertFalse(status["conectado"])
        self.assertEqual(status["email_conectado"], "outra-conta@example.com")

    def test_login_oficial_claude_do_rh_abre_configuracao_separada(self):
        class ProcessoFalso:
            def poll(self):
                return None

        painel._login_claude_rh = None
        with (
            patch.object(painel, "_caminho_claude", return_value="claude.exe"),
            patch.object(painel.os, "makedirs"),
            patch.object(painel.subprocess, "Popen", return_value=ProcessoFalso()) as iniciar,
        ):
            self.assertTrue(painel._iniciar_login_claude_rh())

        argumentos, opcoes = iniciar.call_args
        self.assertEqual(
            argumentos[0],
            [
                "claude.exe", "auth", "login", "--claudeai",
                "--email", painel.CLAUDE_RH_EMAIL,
            ],
        )
        self.assertEqual(opcoes["env"]["CLAUDE_CONFIG_DIR"], painel.CLAUDE_RH_CONFIG)
        self.assertNotIn("ANTHROPIC_API_KEY", opcoes["env"])
        self.assertFalse(painel._iniciar_login_claude_rh())
        painel._login_claude_rh = None

    def test_memorias_departamentais_nao_compartilham_procedimentos(self):
        memoria_financeira = Path(painel._arquivo_memoria("financeiro")).read_text(encoding="utf-8")
        memoria_frotas = Path(painel._arquivo_memoria("frotas")).read_text(encoding="utf-8")
        self.assertIn("Fatura Clara", memoria_financeira)
        self.assertNotIn("Fatura Clara", memoria_frotas)
        self.assertIn("Cobli", memoria_frotas)
        self.assertNotEqual(
            painel._arquivo_memoria("financeiro"),
            painel._arquivo_memoria("frotas"),
        )

    def test_conversa_antiga_e_preservada_no_agente_operacional(self):
        self.conversa_legada.write_text(
            json.dumps({"session_id": "sessao-antiga", "mensagens": [{"texto": "historico"}]}),
            encoding="utf-8",
        )
        caminho = Path(painel._arquivo_conversa("operacional"))
        self.assertTrue(caminho.exists())
        self.assertFalse(self.conversa_legada.exists())
        self.assertEqual(painel.carregar("operacional")["session_id"], "sessao-antiga")

    def test_conversas_isoladas_e_execucoes_independentes(self):
        cliente = self.cliente()
        chamadas = []

        class ThreadFalsa:
            def __init__(self, **opcoes):
                chamadas.append(opcoes)

            def start(self):
                pass

        with patch.object(painel.threading, "Thread", ThreadFalsa):
            financeiro = cliente.post(
                "/api/mensagem",
                data={"agente": "financeiro", "texto": "Conferir uma conta"},
                headers={"X-Painel": "1"},
            )
            frotas = cliente.post(
                "/api/mensagem",
                data={"agente": "frotas", "texto": "Consultar os veiculos"},
                headers={"X-Painel": "1"},
            )
            self.assertEqual(financeiro.status_code, 200)
            self.assertEqual(frotas.status_code, 200)
            self.assertEqual(chamadas[0]["args"][3], "financeiro")
            self.assertEqual(chamadas[1]["args"][3], "frotas")

            repetida = cliente.post(
                "/api/mensagem",
                data={"agente": "financeiro", "texto": "Nao deve iniciar em paralelo"},
                headers={"X-Painel": "1"},
            )
            self.assertEqual(repetida.status_code, 409)

        conversa_financeira = cliente.get("/api/conversa?agente=financeiro").json
        conversa_frotas = cliente.get("/api/conversa?agente=frotas").json
        self.assertEqual(conversa_financeira["mensagens"][0]["texto"], "Conferir uma conta")
        self.assertEqual(conversa_frotas["mensagens"][0]["texto"], "Consultar os veiculos")
        self.assertTrue(conversa_financeira["rodando"])
        self.assertTrue(conversa_frotas["rodando"])

    def test_rejeita_departamento_inexistente(self):
        resposta = self.cliente().get("/api/conversa?agente=juridico")
        self.assertEqual(resposta.status_code, 400)

    def test_recupera_conversas_anteriores_relevantes_somente_do_agente(self):
        historico_frotas = Path(painel.AGENTES_DIR) / "frotas" / "historico"
        historico_frotas.mkdir(parents=True)
        (historico_frotas / "2026-10-20_120000.json").write_text(
            json.dumps({"mensagens": [
                {"papel": "usuario", "texto": "Como conferir abastecimento na Cobli?"},
                {"papel": "claude", "texto": "Abra a tela de abastecimento e confira placa e data."},
            ]}),
            encoding="utf-8",
        )
        historico_financeiro = Path(painel.AGENTES_DIR) / "financeiro" / "historico"
        historico_financeiro.mkdir(parents=True)
        (historico_financeiro / "2026-10-20_120001.json").write_text(
            json.dumps({"mensagens": [
                {"papel": "usuario", "texto": "Como pagar uma fatura?"},
                {"papel": "claude", "texto": "Confira a fatura no sistema financeiro."},
            ]}),
            encoding="utf-8",
        )

        trechos = painel.selecionar_conversas_anteriores(
            "Conferir abastecimento na Cobli", "frotas"
        )

        self.assertEqual(len(trechos), 1)
        self.assertIn("placa e data", trechos[0])
        self.assertEqual(
            painel.selecionar_conversas_anteriores("abastecimento Cobli", "rh"),
            [],
        )

    def test_modo_preparacao_requer_autorizacao_para_ferramentas_de_escrita(self):
        opcoes_criadas = []

        class OpcaoFalsa:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                opcoes_criadas.append(self)

        class MatcherFalso:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        class ClienteFalso:
            def __init__(self, options):
                self.options = options

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def query(self, mensagem):
                return None

            async def receive_response(self):
                if False:
                    yield None

        sdk_falso = types.ModuleType("claude_agent_sdk")
        sdk_falso.AssistantMessage = type("AssistantMessage", (), {})
        sdk_falso.ClaudeAgentOptions = OpcaoFalsa
        sdk_falso.ClaudeSDKClient = ClienteFalso
        sdk_falso.HookMatcher = MatcherFalso
        sdk_falso.PermissionResultAllow = type("PermissionResultAllow", (), {})
        sdk_falso.PermissionResultDeny = type("PermissionResultDeny", (), {})
        sdk_falso.ResultMessage = type("ResultMessage", (), {})
        sdk_falso.SystemMessage = type("SystemMessage", (), {})
        sdk_falso.TextBlock = type("TextBlock", (), {})
        sdk_falso.ToolUseBlock = type("ToolUseBlock", (), {})
        with patch.dict(sys.modules, {"claude_agent_sdk": sdk_falso}):
            asyncio.run(painel._conversar(painel.Execucao(), [], None, "financeiro"))
            asyncio.run(painel._conversar(painel.Execucao(), [], None, "rh"))

        financeiro = opcoes_criadas[0].kwargs
        self.assertIn("MODO PREPARAR E CONFIRMAR", financeiro["system_prompt"]["append"])
        hook_financeiro = financeiro["hooks"]["PreToolUse"][0].kwargs["hooks"][0]
        escrita = asyncio.run(hook_financeiro(
            {"tool_name": "Write", "tool_input": {"file_path": "arquivo.txt"}},
            "tool-escrita",
            {},
        ))
        # O usuario autorizou tudo o que pedir: so acoes criticas pedem Permitir/Negar.
        self.assertEqual(
            escrita["hookSpecificOutput"]["permissionDecision"],
            "allow",
        )
        leitura = asyncio.run(hook_financeiro(
            {"tool_name": "Read", "tool_input": {"file_path": "arquivo.txt"}},
            "tool-leitura",
            {},
        ))
        self.assertEqual(leitura["hookSpecificOutput"]["permissionDecision"], "allow")

        rh = opcoes_criadas[1].kwargs
        self.assertNotIn("MODO PREPARAR E CONFIRMAR", rh["system_prompt"]["append"])
        hook_rh = rh["hooks"]["PreToolUse"][0].kwargs["hooks"][0]
        escrita_rh = asyncio.run(hook_rh(
            {"tool_name": "Write", "tool_input": {"file_path": "arquivo.txt"}},
            "tool-rh",
            {},
        ))
        self.assertEqual(escrita_rh["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_relatorio_web_somente_com_login_e_com_isolamento_de_conteudo(self):
        pasta_relatorios = self.pasta / "relatorios" / "financeiro"
        pasta_relatorios.mkdir(parents=True)
        (pasta_relatorios / "relatorio-2026-10-22-teste.html").write_text(
            "<!doctype html><title>Relatorio local</title>",
            encoding="utf-8",
        )
        with patch.object(painel, "RELATORIOS", str(self.pasta / "relatorios")):
            anonimo = painel.app.test_client()
            resposta_anonima = anonimo.get(
                "/relatorios/financeiro/relatorio-2026-10-22-teste.html"
            )
            self.assertEqual(resposta_anonima.status_code, 302)

            cliente = self.cliente()
            resposta = cliente.get(
                "/relatorios/financeiro/relatorio-2026-10-22-teste.html"
            )
            self.assertEqual(resposta.status_code, 200)
            self.assertEqual(resposta.mimetype, "text/html")
            self.assertIn("sandbox allow-scripts", resposta.headers["Content-Security-Policy"])
            self.assertIn("connect-src 'none'", resposta.headers["Content-Security-Policy"])
            self.assertEqual(resposta.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(resposta.headers["Cache-Control"], "no-store")
            self.assertEqual(
                cliente.get("/relatorios/financeiro/../segredo.html").status_code,
                404,
            )
            self.assertEqual(
                cliente.get("/relatorios/rh/relatorio-2026-10-22-teste.html").status_code,
                404,
            )
            resposta.close()

            rh = painel.app.test_client()
            with rh.session_transaction() as sessao:
                sessao["ok"] = True
                sessao["perfil"] = "rh"
            self.assertEqual(
                rh.get("/relatorios/financeiro/relatorio-2026-10-22-teste.html").status_code,
                403,
            )

    def test_identifica_acoes_criticas_sem_bloquear_navegacao_comum(self):
        self.assertTrue(painel._acao_critica(
            "mcp__assistente-web__submeter_formulario",
            {"confirmar": True},
        ))
        self.assertTrue(painel._acao_critica(
            "mcp__claude-in-chrome__click",
            {"text": "Emitir Nota Fiscal"},
        ))
        self.assertTrue(painel._acao_critica(
            "mcp__assistente-web__assistente",
            {"acao": "PAGAR"},
        ))
        self.assertFalse(painel._acao_critica(
            "mcp__claude-in-chrome__click",
            {"text": "Abrir menu"},
        ))

    def test_perfil_define_especialidade_memoria_e_confirmacao_critica(self):
        opcoes_criadas = []

        class OpcaoFalsa:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                opcoes_criadas.append(self)

        class MatcherFalso:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        class ClienteFalso:
            def __init__(self, options):
                self.options = options

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def query(self, mensagem):
                self.mensagem = mensagem

            async def receive_response(self):
                if False:
                    yield None

        sdk_falso = types.ModuleType("claude_agent_sdk")
        sdk_falso.AssistantMessage = type("AssistantMessage", (), {})
        sdk_falso.ClaudeAgentOptions = OpcaoFalsa
        sdk_falso.ClaudeSDKClient = ClienteFalso
        sdk_falso.HookMatcher = MatcherFalso

        class PermissaoPermitidaFalsa:
            def __init__(self, updated_input=None):
                self.updated_input = updated_input

        sdk_falso.PermissionResultAllow = PermissaoPermitidaFalsa
        sdk_falso.PermissionResultDeny = type("PermissionResultDeny", (), {})
        sdk_falso.ResultMessage = type("ResultMessage", (), {})
        sdk_falso.SystemMessage = type("SystemMessage", (), {})
        sdk_falso.TextBlock = type("TextBlock", (), {})
        sdk_falso.ToolUseBlock = type("ToolUseBlock", (), {})
        painel.definir_modo_direto(False)
        with patch.dict(sys.modules, {"claude_agent_sdk": sdk_falso}):
            asyncio.run(painel._conversar(painel.Execucao(), [], None, "financeiro"))
            asyncio.run(painel._conversar(painel.Execucao(), [], None, "rh"))
            painel.definir_modo_direto(True)
            asyncio.run(painel._conversar(painel.Execucao(), [], None, "financeiro"))
            asyncio.run(painel._conversar(painel.Execucao(), [], None, "rh"))

        # Modo direto ligado: nada pede Permitir e o agente nao pergunta (so departamentos, nao o RH).
        direto = opcoes_criadas[2].kwargs
        hook_direto = direto["hooks"]["PreToolUse"][0].kwargs["hooks"][0]
        critico = {"tool_name": "mcp__claude-in-chrome__click", "tool_input": {"text": "Aprovar pagamento"}}
        self.assertEqual(asyncio.run(hook_direto(critico, "t", {}))["hookSpecificOutput"]["permissionDecision"], "allow")
        self.assertIsInstance(asyncio.run(direto["can_use_tool"](
            "mcp__claude-in-chrome__click", {"text": "Aprovar pagamento"}, {})), PermissaoPermitidaFalsa)
        self.assertIn("MODO DIRETO LIGADO", direto["system_prompt"]["append"])
        self.assertEqual(direto["disallowed_tools"], ["AskUserQuestion"])
        rh_direto = opcoes_criadas[3].kwargs
        hook_rh = rh_direto["hooks"]["PreToolUse"][0].kwargs["hooks"][0]
        self.assertEqual(asyncio.run(hook_rh(critico, "t", {}))["hookSpecificOutput"]["permissionDecision"], "ask")
        self.assertNotIn("MODO DIRETO LIGADO", rh_direto["system_prompt"]["append"])

        configuracao = opcoes_criadas[0].kwargs
        entrada_chrome = {"tabId": "123"}
        chrome_leitura = asyncio.run(configuracao["can_use_tool"](
            "mcp__claude-in-chrome__tabs_context_mcp", entrada_chrome, {}))
        self.assertIsInstance(chrome_leitura, PermissaoPermitidaFalsa)
        self.assertEqual(chrome_leitura.updated_input, entrada_chrome)
        orientacao = configuracao["system_prompt"]["append"]
        self.assertIn("Financeiro", orientacao)
        self.assertIn("painel_dados/agentes/financeiro/conhecimento.md", orientacao)
        self.assertIn("confirmacao explicita", orientacao)
        self.assertIn("RELATORIOS WEB", orientacao)
        self.assertIn("relatorios/financeiro/", orientacao)
        self.assertIn("sem CDN", orientacao)
        self.assertEqual(configuracao["permission_mode"], "auto")
        self.assertEqual(configuracao["env"], {})
        hook = configuracao["hooks"]["PreToolUse"][0].kwargs["hooks"][0]
        bloqueio = asyncio.run(hook(
            {"tool_name": "mcp__claude-in-chrome__click",
             "tool_input": {"text": "Aprovar pagamento"}},
            "tool-1",
            {},
        ))
        self.assertEqual(
            bloqueio["hookSpecificOutput"]["permissionDecision"],
            "ask",
        )
        liberacao = asyncio.run(hook(
            {"tool_name": "mcp__claude-in-chrome__click",
             "tool_input": {"text": "Abrir menu"}},
            "tool-2",
            {},
        ))
        self.assertEqual(
            liberacao["hookSpecificOutput"]["permissionDecision"],
            "allow",
        )
        for ferramenta, entrada in (
            ("mcp__claude-in-chrome__navigate", {"url": "https://gspn2.samsungcsportal.com"}),
            ("mcp__claude-in-chrome__get_page_text", {"tabId": 1}),
            ("mcp__claude-in-chrome__computer", {"action": "screenshot"}),
            ("mcp__claude-in-chrome__computer", {"action": "left_click", "coordinate": [10, 10]}),
        ):
            livre = asyncio.run(hook({"tool_name": ferramenta, "tool_input": entrada}, "t", {}))
            self.assertEqual(livre["hookSpecificOutput"]["permissionDecision"], "allow")

        rh_configuracao = opcoes_criadas[1].kwargs
        self.assertEqual(
            rh_configuracao["env"]["CLAUDE_CONFIG_DIR"],
            painel.CLAUDE_RH_CONFIG,
        )
        self.assertEqual(rh_configuracao["env"]["ANTHROPIC_API_KEY"], "")
        self.assertEqual(rh_configuracao["env"]["ANTHROPIC_AUTH_TOKEN"], "")
        self.assertIn(
            painel.CLAUDE_RH_EMAIL,
            rh_configuracao["system_prompt"]["append"],
        )


if __name__ == "__main__":
    unittest.main()
