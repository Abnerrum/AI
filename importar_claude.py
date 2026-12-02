"""
importar_claude.py - Traz projetos e conversas exportados do claude.ai para o painel.

No claude.ai: Configuracoes > Privacidade > Exportar dados. O link chega por e-mail com um .zip.

Uso: importar_claude.py <export.zip ou pasta extraida> [departamento]
- Sem departamento, cada projeto vai para o departamento de MAPA_DEPARTAMENTOS (pelo nome do
  projeto); o que nao estiver no mapa e as conversas sem projeto vao para claude-ia.
  Com departamento, tudo vai para ele.
- Cada projeto vira uma pasta; os documentos e as instrucoes do projeto viram arquivos da pasta.
- Cada conversa vira uma conversa arquivada, dentro da pasta do projeto quando o export indicar
  o projeto; senao fica em "Sem pasta" (da para mover depois pelo painel).
- Pode rodar de novo com um export mais novo: o que ja foi importado e pulado.
"""

import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from tempfile import TemporaryDirectory

import painel

LIMITE_ANEXO = 20_000
LIMITE_ARQUIVO_EXPORTACAO = 200 * 1024 * 1024
LIMITE_TOTAL_EXPORTACAO = 500 * 1024 * 1024
LIMITE_ARQUIVO_MEMORIA = 10 * 1024 * 1024
LIMITE_TOTAL_MEMORIAS = 100 * 1024 * 1024

# Nome do projeto no claude.ai (sem acento, maiusculas) -> departamento do painel.
MAPA_DEPARTAMENTOS = {
    "CONTROLADORIA": "financeiro",
    "CONCILIACAO FINANCEIRO": "financeiro",
    "DRE NUCLEO": "financeiro",
    "DRE": "financeiro",
    "RECIBOS": "financeiro",
    "CONTAS A PAGAR": "financeiro",
    "JURIDICO": "administrativo",
    "CONTRATOS": "administrativo",
    "ANALISE JURIDICA DO TRABALHO": "administrativo",
    "MEDICAL CARE": "administrativo",
}


def _chave_projeto(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.upper().split())


def _ler_export(origem: str) -> tuple[list, list]:
    def carregar(nome: str, bruto: bytes | None) -> list:
        if bruto is None:
            return []
        dados = json.loads(bruto.decode("utf-8-sig"))
        if not isinstance(dados, list):
            raise ValueError(f"{nome} nao tem o formato esperado.")
        return dados

    if isinstance(origem, list):
        arquivos = origem
    elif zipfile.is_zipfile(origem):
        arquivos = [origem]
    else:
        arquivos = None

    def projeto_avulso(nome: str, bruto: bytes) -> list:
        # Export dividido em partes: um arquivo por projeto em projects/<uuid>.json.
        dados = json.loads(bruto.decode("utf-8-sig"))
        if isinstance(dados, dict):
            return [dados]
        if isinstance(dados, list):
            return dados
        raise ValueError(f"{nome} nao tem o formato esperado.")

    def eh_projeto_avulso(caminho: str) -> bool:
        partes = caminho.replace("\\", "/").split("/")
        return len(partes) >= 2 and partes[-2] == "projects" and partes[-1].endswith(".json")

    if arquivos is not None:
        resultados = {"conversations.json": [], "projects.json": []}
        for caminho in arquivos:
            with zipfile.ZipFile(caminho) as pacote:
                for nome_zip in pacote.namelist():
                    nome = os.path.basename(nome_zip)
                    if nome in resultados:
                        resultados[nome].extend(carregar(nome, pacote.read(nome_zip)))
                    elif eh_projeto_avulso(nome_zip):
                        resultados["projects.json"].extend(projeto_avulso(nome, pacote.read(nome_zip)))
        return resultados["conversations.json"], _sem_exemplos(resultados["projects.json"])

    conversas, projetos = [], []
    for raiz, _, arquivos in os.walk(origem):
        for nome in arquivos:
            caminho = os.path.join(raiz, nome)
            if nome in ("conversations.json", "projects.json"):
                with open(caminho, "rb") as arquivo:
                    destino = conversas if nome == "conversations.json" else projetos
                    destino.extend(carregar(nome, arquivo.read()))
            elif eh_projeto_avulso(caminho):
                with open(caminho, "rb") as arquivo:
                    projetos.extend(projeto_avulso(nome, arquivo.read()))
    return conversas, _sem_exemplos(projetos)


def _sem_exemplos(projetos: list) -> list:
    """Ignora o projeto de exemplo que o Claude cria sozinho em toda conta."""
    return [p for p in projetos if isinstance(p, dict) and not p.get("is_starter_project")]


def _ler_memorias(origem: str | list[str]) -> dict[str, list[dict]]:
    memorias: dict[str, list[dict]] = {}
    total = 0

    def adicionar(caminho: str, bruto: bytes):
        nonlocal total
        partes = [parte for parte in caminho.replace("\\", "/").split("/") if parte not in ("", ".", "..")]
        if partes and partes[0].casefold().startswith("claude-memory-"):
            partes = partes[1:]
        if not partes or not partes[-1].casefold().endswith(".md"):
            return

        categoria = partes[0].casefold()
        if categoria == "projects" and len(partes) >= 3:
            nome_projeto = partes[1].strip()
            restante = partes[2:]
            destino = nome_projeto
        elif categoria in {"areas", "people", "topics"} or partes[0].casefold() in {
            "profile.md", "preferences.md",
        }:
            restante = partes
            destino = "Claude - Memórias Gerais"
        else:
            return
        if not _nome_projeto_valido(destino):
            return
        if len(bruto) > LIMITE_ARQUIVO_MEMORIA:
            raise ValueError(f"O arquivo de memoria {partes[-1]} excede o limite de tamanho.")
        total += len(bruto)
        if total > LIMITE_TOTAL_MEMORIAS:
            raise ValueError("As memorias do Claude excedem o limite total de tamanho.")
        try:
            conteudo = bruto.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Nao foi possivel ler o arquivo de memoria {partes[-1]} como UTF-8.") from exc
        if not conteudo.strip():
            return
        nome_arquivo = _nome_arquivo("__".join(restante))
        memorias.setdefault(destino, []).append({
            "filename": nome_arquivo,
            "content": conteudo,
        })

    caminhos = origem if isinstance(origem, list) else [origem]
    for caminho in caminhos:
        if os.path.isdir(caminho):
            for raiz, _, nomes in os.walk(caminho):
                for nome in nomes:
                    if nome.casefold().endswith(".md"):
                        arquivo = os.path.join(raiz, nome)
                        relativo = os.path.relpath(arquivo, caminho)
                        with open(arquivo, "rb") as fonte:
                            adicionar(relativo, fonte.read(LIMITE_ARQUIVO_MEMORIA + 1))
        elif zipfile.is_zipfile(caminho):
            with zipfile.ZipFile(caminho) as pacote:
                for item in pacote.infolist():
                    if item.is_dir() or not item.filename.casefold().endswith(".md"):
                        continue
                    if item.file_size > LIMITE_ARQUIVO_MEMORIA:
                        raise ValueError(f"O arquivo de memoria {os.path.basename(item.filename)} excede o limite de tamanho.")
                    with pacote.open(item) as fonte:
                        bruto = fonte.read(LIMITE_ARQUIVO_MEMORIA + 1)
                    adicionar(item.filename, bruto)
    return memorias


def _nome_projeto_valido(nome: str) -> bool:
    return bool(nome and nome.strip() and nome not in {".", ".."})


def _url_exportacao_valida(url: str) -> bool:
    try:
        partes = urllib.parse.urlsplit(url)
        return (
            partes.scheme == "https"
            and partes.hostname == "claude.ai"
            and partes.port in (None, 443)
            and partes.username is None
            and partes.password is None
            and not partes.query
            and not partes.fragment
            and re.fullmatch(
                r"/export/[0-9a-f-]{36}/download/[0-9a-f]{32}",
                partes.path,
                re.IGNORECASE,
            ) is not None
        )
    except ValueError:
        return False


class _RedirecionamentoClaude(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            destino = urllib.parse.urlsplit(newurl)
            host = (destino.hostname or "").casefold()
            permitido = (
                destino.scheme == "https"
                and (host == "claude.ai" or host.endswith(".claude.ai"))
                and destino.port in (None, 443)
                and destino.username is None
                and destino.password is None
            )
        except ValueError:
            permitido = False
        if not permitido:
            raise ValueError("O servidor de exportacao redirecionou para um endereco nao permitido.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _baixar_manifesto(origem: str, destino: str) -> list[str]:
    try:
        with open(origem, "r", encoding="utf-8-sig") as arquivo:
            manifesto = json.load(arquivo)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Nao foi possivel ler o manifesto JSON do Claude.") from exc

    partes = manifesto.get("data_files") if isinstance(manifesto, dict) else None
    if (
        not isinstance(partes, list)
        or not 1 <= len(partes) <= 10
        or manifesto.get("version") != "1.0"
        or manifesto.get("total_files") != len(partes)
    ):
        raise ValueError("O manifesto do Claude nao tem o formato esperado.")

    urls = []
    for parte in partes:
        if not isinstance(parte, dict):
            raise ValueError("O manifesto do Claude contem um arquivo invalido.")
        url = parte.get("export_url")
        nome = parte.get("filename")
        if (
            not isinstance(url, str)
            or not _url_exportacao_valida(url)
            or not isinstance(nome, str)
            or re.fullmatch(r"[a-z][a-z0-9_-]*-\d{3}\.zip", nome) is None
        ):
            raise ValueError("O manifesto do Claude contem um link ou nome de arquivo invalido.")
        urls.append(url)

    opener = urllib.request.build_opener(_RedirecionamentoClaude())
    baixados = []
    total = 0
    for indice, url in enumerate(urls):
        caminho = os.path.join(destino, f"parte-{indice:03}.zip")
        tipo_resposta = "desconhecido"
        try:
            requisicao = urllib.request.Request(
                url, headers={"User-Agent": "AIO Claude export importer"}
            )
            with opener.open(requisicao, timeout=45) as resposta:
                tipo_resposta = resposta.headers.get_content_type().casefold()
                with open(caminho, "wb") as arquivo:
                    tamanho = 0
                    while True:
                        bloco = resposta.read(1024 * 1024)
                        if not bloco:
                            break
                        tamanho += len(bloco)
                        total += len(bloco)
                        if tamanho > LIMITE_ARQUIVO_EXPORTACAO or total > LIMITE_TOTAL_EXPORTACAO:
                            raise ValueError("A exportacao excede o limite de tamanho permitido.")
                        arquivo.write(bloco)
        except urllib.error.HTTPError as exc:
            raise ValueError(
                f"O Claude nao permitiu baixar uma parte da exportacao (HTTP {exc.code}). "
                "O link pode ter expirado; solicite uma nova exportacao."
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ValueError(
                "Nao foi possivel baixar uma parte da exportacao do Claude. "
                "Verifique a internet e se o link ainda esta valido."
            ) from exc
        if not zipfile.is_zipfile(caminho):
            if tipo_resposta in {"text/html", "application/xhtml+xml"}:
                detalhe = (
                    "O Claude respondeu com uma pagina da web em vez do arquivo ZIP. "
                    "Confirme que esta conectado ao claude.ai e tente novamente."
                )
            elif tipo_resposta in {"application/json", "text/json"}:
                detalhe = (
                    "O Claude respondeu com JSON em vez do arquivo ZIP. "
                    "O link pode ter expirado; solicite uma nova exportacao se continuar."
                )
            else:
                detalhe = (
                    f"O Claude respondeu com {tipo_resposta} em vez do arquivo ZIP. "
                    "Confirme que o link de exportacao ainda esta valido."
                )
            raise ValueError(f"A parte {indice + 1} da exportacao nao foi baixada como ZIP. {detalhe}")
        baixados.append(caminho)
    return baixados


def _data(valor) -> datetime:
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
    except ValueError:
        return datetime.now()


def _nome_arquivo(nome: str) -> str:
    nome = re.sub(r"[^\w.\-]+", "_", os.path.basename(nome or "documento"))[-100:].lstrip(".") or "documento"
    return nome if os.path.splitext(nome)[1] else nome + ".txt"


def _texto_mensagem(mensagem: dict) -> str:
    texto = mensagem.get("text") or ""
    if not texto.strip():
        texto = "\n\n".join(
            bloco.get("text", "") for bloco in mensagem.get("content") or []
            if isinstance(bloco, dict) and bloco.get("type") == "text"
        )
    for anexo in mensagem.get("attachments") or []:
        conteudo = (anexo.get("extracted_content") or "").strip()
        nome = anexo.get("file_name") or "anexo"
        if conteudo:
            cortado = conteudo[:LIMITE_ANEXO] + ("\n[...]" if len(conteudo) > LIMITE_ANEXO else "")
            texto += f"\n\n[Anexo: {nome}]\n{cortado}"
    for arquivo in mensagem.get("files") or []:
        if arquivo.get("file_name"):
            texto += f"\n\n[Arquivo enviado: {arquivo['file_name']} (conteudo nao vem no export)]"
    return texto.strip()


def _projeto_da_conversa(conversa: dict):
    projeto = conversa.get("project")
    if isinstance(projeto, dict):
        return projeto.get("uuid")
    return conversa.get("project_uuid")


def importar(origem: str, agente: str = "claude-ia", mapa: dict | None = None) -> dict:
    """Importa o export. Com mapa, cada projeto vai para o departamento do mapa (pelo nome);
    o resto, e as conversas sem projeto, vao para `agente`."""
    agente = painel._validar_agente(agente)
    if str(origem).casefold().endswith(".json"):
        with TemporaryDirectory(prefix="aio-export-claude-") as temporario:
            arquivos = _baixar_manifesto(origem, temporario)
            return _importar_arquivos(arquivos, agente, mapa)
    return _importar_arquivos(origem, agente, mapa)


def _importar_arquivos(origem: str | list[str], agente: str, mapa: dict | None) -> dict:
    conversas, projetos = _ler_export(origem)
    memorias = _ler_memorias(origem)
    if not conversas and not projetos and not memorias:
        raise ValueError(
            "O ZIP nao contem projetos, conversas ou arquivos de memoria Claude reconhecidos."
        )

    projetos_por_nome = {_chave_projeto(p.get("name")): p for p in projetos}
    for nome, documentos in memorias.items():
        chave = _chave_projeto(nome)
        projeto = projetos_por_nome.get(chave)
        if projeto is None:
            projeto = {
                "uuid": f"memorias:{chave}",
                "name": nome,
                "docs": [],
            }
            projetos.append(projeto)
            projetos_por_nome[chave] = projeto
        projeto.setdefault("docs", []).extend(documentos)

    destino_projeto = {
        p.get("uuid"): painel._validar_agente((mapa or {}).get(_chave_projeto(p.get("name")), agente))
        for p in projetos
    }
    resumo = {"pastas": 0, "documentos": 0, "conversas": 0, "puladas": 0, "vazias": 0, "departamentos": {}}
    for departamento in dict.fromkeys([agente, *destino_projeto.values()]):
        parcial = _importar_departamento(
            departamento,
            [c for c in conversas if destino_projeto.get(_projeto_da_conversa(c), agente) == departamento],
            [p for p in projetos if destino_projeto[p.get("uuid")] == departamento],
        )
        for chave in ("pastas", "documentos", "conversas", "puladas", "vazias"):
            resumo[chave] += parcial[chave]
        resumo["departamentos"][departamento] = parcial
    return resumo


def _importar_departamento(agente: str, conversas: list, projetos: list) -> dict:
    registro_caminho = painel._arquivo_agente(agente, "importados_claude.json")
    try:
        with open(registro_caminho, encoding="utf-8") as arquivo:
            registro = json.load(arquivo)
    except FileNotFoundError:
        registro = {"projetos": {}, "conversas": []}
    ja_importadas = set(registro["conversas"])
    resumo = {"pastas": 0, "documentos": 0, "conversas": 0, "puladas": 0, "vazias": 0}

    raiz = painel._dir_pastas(agente)
    for projeto in projetos:
        nome = (projeto.get("name") or "").strip()
        if re.match(r"^[A-Za-z]:[\\/]|^\\\\", nome):
            # Projeto criado pelo app do Claude no PC: o nome e o caminho da pasta; fica so o final.
            nome = re.split(r"[\\/]+", nome.rstrip("\\/"))[-1]
        uuid, nome = projeto.get("uuid"), (nome or "Projeto sem nome")[:60]
        if uuid in registro["projetos"] and os.path.isdir(os.path.join(raiz, registro["projetos"][uuid])):
            pasta_id = registro["projetos"][uuid]
        else:
            existente = next((p["id"] for p in painel.listar_pastas(agente)
                              if p["nome"].casefold() == nome.casefold()), None)
            pasta_id = existente or os.urandom(4).hex()
            caminho = os.path.join(raiz, pasta_id)
            os.makedirs(os.path.join(caminho, "conversas"), exist_ok=True)
            os.makedirs(os.path.join(caminho, "arquivos"), exist_ok=True)
            if not existente:
                painel._salvar_pasta(caminho, {"nome": nome, "criada": painel._hora(), "claude_uuid": uuid})
                resumo["pastas"] += 1
            registro["projetos"][uuid] = pasta_id
        arquivos = os.path.join(raiz, pasta_id, "arquivos")
        documentos = list(projeto.get("docs") or [])
        instrucoes = "\n\n".join(filter(None, [
            (projeto.get("description") or "").strip(),
            (projeto.get("prompt_template") or "").strip(),
        ]))
        if instrucoes:
            documentos.insert(0, {"filename": "INSTRUCOES_DO_PROJETO.md", "content": instrucoes})
        for documento in documentos:
            destino = os.path.join(arquivos, _nome_arquivo(documento.get("filename")))
            if os.path.exists(destino):
                continue
            with open(destino, "w", encoding="utf-8", newline="\n") as arquivo:
                arquivo.write(documento.get("content") or "")
            resumo["documentos"] += 1

    historico = painel._dir_conversas(agente, "historico")
    for conversa in conversas:
        uuid = conversa.get("uuid")
        mensagens = [
            {
                "papel": "usuario" if m.get("sender") == "human" else "claude",
                "texto": _texto_mensagem(m),
                "anexos": [],
                "hora": _data(m.get("created_at")).strftime("%d/%m/%Y %H:%M"),
            }
            for m in conversa.get("chat_messages") or [] if isinstance(m, dict)
        ]
        mensagens = [m for m in mensagens if m["texto"]]
        if uuid in ja_importadas or not mensagens:
            resumo["puladas"] += 1
            if uuid not in ja_importadas:
                resumo["vazias"] += 1  # veio sem titulo e sem texto no proprio export do Claude
            continue
        pasta_id = registro["projetos"].get(_projeto_da_conversa(conversa))
        destino = os.path.join(raiz, pasta_id, "conversas") if pasta_id else historico
        os.makedirs(destino, exist_ok=True)
        nome = _data(conversa.get("created_at")).strftime("%Y-%m-%d_%H%M%S") + ".json"
        with open(painel._destino_livre(destino, nome), "w", encoding="utf-8") as arquivo:
            json.dump({
                "session_id": None,
                "titulo": (conversa.get("name") or "").strip(),
                "claude_uuid": uuid,
                "mensagens": mensagens,
            }, arquivo, ensure_ascii=False, indent=1)
        registro["conversas"].append(uuid)
        resumo["conversas"] += 1

    with open(registro_caminho, "w", encoding="utf-8") as arquivo:
        json.dump(registro, arquivo, ensure_ascii=False, indent=1)
    return resumo


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if len(sys.argv) > 2:
        r = importar(sys.argv[1], sys.argv[2])
    else:
        r = importar(sys.argv[1], "claude-ia", MAPA_DEPARTAMENTOS)
    for departamento, p in r["departamentos"].items():
        print(f"  {departamento}: {p['pastas']} pastas, {p['documentos']} documentos, {p['conversas']} conversas")
    print(f"Importado: {r['pastas']} pastas, {r['documentos']} documentos, {r['conversas']} conversas "
          f"({r['puladas'] - r['vazias']} ja importadas; {r['vazias']} vieram vazias no export do Claude).")
