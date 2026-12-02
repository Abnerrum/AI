import asyncio
import base64
import json
import os
import sys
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
    import gravador_edge


def sdk_falso(opcoes_criadas):
    class OpcaoFalsa:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            opcoes_criadas.append(self)

    class MatcherFalso:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class ClienteFalso:
        def __init__(self, options):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def query(self, mensagem):
            return None

        async def receive_response(self):
            if False:
                yield None

    sdk = types.ModuleType("claude_agent_sdk")
    for nome in ("AssistantMessage", "PermissionResultAllow", "PermissionResultDeny",
                 "ResultMessage", "SystemMessage", "TextBlock", "ToolUseBlock"):
        setattr(sdk, nome, type(nome, (), {}))
    sdk.ClaudeAgentOptions = OpcaoFalsa
    sdk.ClaudeSDKClient = ClienteFalso
    sdk.HookMatcher = MatcherFalso
    return sdk


class EnsinoTest(unittest.TestCase):
    def setUp(self):
        cofre.clear()
        self.temp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.temp.name)
        legado = self.pasta / "APRENDIZADO.md"
        legado.write_text("# Aprendizado\n\n## Usuario\n- Curto.\n", encoding="utf-8")
        patches = (
            patch.object(painel, "keyring", keyring_falso),
            patch.object(painel, "DADOS", str(self.pasta)),
            patch.object(painel, "AGENTES_DIR", str(self.pasta / "agentes")),
            patch.object(painel, "CONVERSA", str(self.pasta / "conversa.json")),
            patch.object(painel, "CONHECIMENTO", str(legado)),
            patch.object(painel, "USO_CLAUDE", str(self.pasta / "uso.json")),
            patch.object(painel, "ANEXOS", str(self.pasta / "anexos")),
            patch.dict(painel.atuais, {}, clear=True),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.addCleanup(self.temp.cleanup)

    def hook(self, agente, ensinar):
        opcoes = []
        with patch.dict(sys.modules, {"claude_agent_sdk": sdk_falso(opcoes)}):
            asyncio.run(painel._conversar(painel.Execucao(), [], None, agente, ensinar))
        return opcoes[0].kwargs, opcoes[0].kwargs["hooks"]["PreToolUse"][0].kwargs["hooks"][0]

    def decisao(self, hook, ferramenta, caminho):
        resultado = asyncio.run(hook({"tool_name": ferramenta, "tool_input": {"file_path": caminho}}, "t", {}))
        return resultado.get("hookSpecificOutput", {}).get("permissionDecision")

    def test_modo_ensino_grava_memoria_de_qualquer_departamento_sem_pedir(self):
        opcoes, hook = self.hook("operacional", ensinar=True)
        self.assertIn("MODO ENSINO ATIVO", opcoes["system_prompt"]["append"])
        self.assertIn("qualquer area", opcoes["system_prompt"]["append"])
        propria = painel._arquivo_memoria("operacional")
        financeiro = painel._arquivo_memoria("financeiro")
        self.assertEqual(self.decisao(hook, "Edit", propria), "allow")
        self.assertEqual(self.decisao(hook, "Edit", financeiro), "allow")
        # Memoria existente nunca e reescrita inteira: so acrescentar com Edit.
        if os.path.isfile(financeiro):
            self.assertEqual(self.decisao(hook, "Write", financeiro), "deny")
        # O usuario autorizou tudo o que pedir; so acoes criticas pedem Permitir/Negar.
        self.assertEqual(self.decisao(hook, "Write", str(self.pasta / "outro.txt")), "allow")

    def test_sem_modo_ensino_nao_pede_permissao_na_pagina(self):
        opcoes, hook = self.hook("operacional", ensinar=False)
        self.assertNotIn("MODO ENSINO ATIVO", opcoes["system_prompt"]["append"])
        self.assertEqual(self.decisao(hook, "Edit", painel._arquivo_memoria("operacional")), "allow")

    def test_rh_so_grava_a_propria_memoria(self):
        liberadas = set(painel._memorias_gravaveis("rh").values())
        self.assertEqual(liberadas, {"rh"})
        self.assertEqual(set(painel._memorias_gravaveis("frotas").values()), set(painel.AGENTES))

    def test_extensao_exige_chave(self):
        cliente = painel.app.test_client()
        resposta = cliente.get("/api/extensao/agentes")
        self.assertEqual(resposta.status_code, 401)
        token = painel._token_extensao()
        resposta = cliente.get("/api/extensao/agentes", headers={"X-Extensao-Token": token})
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("financeiro", [a["id"] for a in resposta.get_json()["agentes"]])
        resposta = cliente.get("/api/extensao/agentes", headers={"X-Extensao-Token": "errada"})
        self.assertEqual(resposta.status_code, 401)

    def test_extensao_envia_gravacao_em_modo_ensino(self):
        chamadas = []

        class ThreadFalsa:
            def __init__(self, **opcoes):
                chamadas.append(opcoes)

            def start(self):
                pass

        token = painel._token_extensao()
        jpeg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xd9").decode()
        corpo = {
            "agente": "financeiro",
            "observacao": "Lancar conta no sistema",
            "duracao": 75,
            "passos": [
                {"acao": "abriu_pagina", "url": "https://exemplo.com/contas"},
                {"acao": "preencher", "texto": "Valor", "valor": "10,00", "seletor": "#valor"},
                {"acao": "preencher", "texto": "Senha", "valor": "[oculto]", "seletor": "#senha"},
                {"acao": "clique", "texto": "Salvar", "seletor": "#salvar", "extra": "ignorado"},
                {"acao": "rodar_js", "texto": "invalido"},
            ],
            "prints": [{"n": 4, "dados": jpeg}, {"n": 99, "dados": jpeg}, {"n": 1, "dados": "lixo"}],
        }
        with patch.object(painel.threading, "Thread", ThreadFalsa):
            resposta = painel.app.test_client().post(
                "/api/extensao/ensinar", data=json.dumps(corpo),
                headers={"X-Extensao-Token": token, "X-Painel": "1", "Content-Type": "application/json"},
            )
        self.assertEqual(resposta.status_code, 200, resposta.get_data(as_text=True))
        self.assertEqual(resposta.get_json()["passos"], 4)
        args = chamadas[0]["args"]
        self.assertEqual(args[3], "financeiro")
        self.assertTrue(args[4])  # ensinar
        texto = "\n".join(b["text"] for b in args[1] if b["type"] == "text")
        self.assertIn("[MODO ENSINO]", texto)
        self.assertIn("Clicou em \"Salvar\"", texto)
        self.assertIn("Preencheu \"Senha\" com \"[oculto]\"", texto)
        self.assertNotIn("rodar_js", texto)
        imagens = [b for b in args[1] if b["type"] == "image"]
        self.assertEqual(len(imagens), 1)
        prints = list((self.pasta / "anexos").rglob("passo_*.jpg"))
        self.assertEqual([p.name for p in prints], ["passo_004.jpg"])

    def test_gravacao_edge_somente_no_proprio_pc(self):
        cliente = painel.app.test_client()
        with cliente.session_transaction() as sessao:
            sessao["ok"] = True
        resposta = cliente.post(
            "/api/gravacao/iniciar", json={"agente": "operacional"},
            headers={"X-Painel": "1"}, environ_base={"REMOTE_ADDR": "10.0.0.5"},
        )
        self.assertEqual(resposta.status_code, 403)

    def test_roteiro_agrupa_campos_e_ignora_pagina_repetida(self):
        gravacao = gravador_edge.Gravacao("operacional", str(self.pasta / "g"), "dia/g")
        gravacao._registrar({"acao": "abriu_pagina", "url": "https://a"})
        gravacao._registrar({"acao": "abriu_pagina", "url": "https://a"})
        gravacao._registrar({"acao": "preencher", "seletor": "#x", "texto": "Nome", "valor": "J"})
        gravacao._registrar({"acao": "preencher", "seletor": "#x", "texto": "Nome", "valor": "Joao"})
        self.assertEqual(len(gravacao.passos), 2)
        self.assertIn("Preencheu \"Nome\" com \"Joao\"", gravacao.roteiro())


if __name__ == "__main__":
    unittest.main()
