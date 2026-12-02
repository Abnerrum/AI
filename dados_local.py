"""Localizacao e migracao dos dados persistentes do AIO."""

import os
import shutil
import sqlite3
import sys
import time
import uuid


_MIGRACAO = ".migracao-dados-local-v1"
_TRAVA_MIGRACAO = ".migracao-dados-local.lock"
_DIRETORIOS = ("painel_dados", "anexos", "relatorios", "sessoes")
_ARQUIVOS = ("APRENDIZADO.md", "assistente.db")


def diretorio_dados() -> str:
    configurado = os.environ.get("AIO_DATA_DIR")
    if configurado:
        return os.path.abspath(os.path.expanduser(configurado))
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local"
        )
        return os.path.join(base, "AssistenteNucleo", "AIO")
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "share"
    )
    return os.path.join(base, "aio")


def _copiar_arquivo(origem: str, destino: str, banco_sqlite: bool = False) -> None:
    if os.path.exists(destino) or not os.path.isfile(origem):
        return
    temporario = destino + "." + uuid.uuid4().hex + ".tmp"
    try:
        if banco_sqlite:
            fonte = sqlite3.connect(origem, timeout=30)
            copia = sqlite3.connect(temporario)
            try:
                fonte.backup(copia)
            finally:
                copia.close()
                fonte.close()
        else:
            shutil.copyfile(origem, temporario)
        if not os.path.exists(destino):
            os.replace(temporario, destino)
    finally:
        if os.path.exists(temporario):
            os.remove(temporario)


def _copiar_diretorio(origem: str, destino: str) -> None:
    os.makedirs(destino, exist_ok=True)
    with os.scandir(origem) as entradas:
        for entrada in entradas:
            caminho_destino = os.path.join(destino, entrada.name)
            if entrada.is_dir(follow_symlinks=False):
                _copiar_diretorio(entrada.path, caminho_destino)
            elif entrada.is_file(follow_symlinks=False):
                _copiar_arquivo(entrada.path, caminho_destino)
            else:
                raise OSError(f"Tipo de arquivo nao suportado na migracao: {entrada.path}")


def migrar_dados_legados(pasta_aplicacao: str, destino: str) -> None:
    """Copia os dados existentes sem apagar os originais nem sobrescrever o destino."""
    pasta_aplicacao = os.path.abspath(pasta_aplicacao)
    destino = os.path.abspath(destino)
    try:
        dentro_do_app = os.path.commonpath((pasta_aplicacao, destino)) == pasta_aplicacao
    except ValueError:
        dentro_do_app = False
    if dentro_do_app:
        raise ValueError("O armazenamento local precisa ficar fora da pasta do aplicativo.")

    os.makedirs(destino, exist_ok=True)
    marcador = os.path.join(destino, _MIGRACAO)
    trava = os.path.join(destino, _TRAVA_MIGRACAO)
    limite = time.monotonic() + 120
    while True:
        if os.path.isfile(marcador):
            return
        try:
            descritor = os.open(trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                idade = time.time() - os.path.getmtime(trava)
                if idade > 600:
                    os.remove(trava)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() >= limite:
                raise TimeoutError("Outra instancia ainda esta migrando os dados do AIO.")
            time.sleep(0.1)
            continue
        else:
            os.close(descritor)
            break

    try:
        if os.path.isfile(marcador):
            return
        for nome in _DIRETORIOS:
            origem = os.path.join(pasta_aplicacao, nome)
            if os.path.isdir(origem):
                _copiar_diretorio(origem, os.path.join(destino, nome))
        for nome in _ARQUIVOS:
            _copiar_arquivo(
                os.path.join(pasta_aplicacao, nome),
                os.path.join(destino, nome),
                banco_sqlite=nome == "assistente.db",
            )

        with open(marcador, "x", encoding="utf-8") as arquivo:
            arquivo.write("Dados copiados para armazenamento local.\n")
    finally:
        try:
            os.remove(trava)
        except FileNotFoundError:
            pass
