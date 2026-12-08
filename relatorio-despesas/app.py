"""Núcleo Service | Relatório web de despesas.

Dados persistidos em MySQL, PostgreSQL ou SQLite; planilhas XLSX originais também
são guardadas no banco junto com as despesas importadas.
"""
import csv
import hashlib
import io
import os
import re
import secrets
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from openpyxl import load_workbook
from sqlalchemy import BigInteger, Date, DateTime, Integer, LargeBinary, String, Text, create_engine, select, func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.mysql import LONGBLOB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from urllib.parse import quote
import urllib.request as _url_req
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
SHEETS_CSV_URL = os.getenv("SHEETS_CSV_URL", "https://docs.google.com/spreadsheets/d/1Q7SEEYhjRKY2Ro1eLPQh0fvXVbNj7ehyqc4OkM4lzOA/export?format=csv&gid=1901102031")
CLARA_CSV_URL = os.getenv("CLARA_CSV_URL", "https://docs.google.com/spreadsheets/d/1Q7SEEYhjRKY2Ro1eLPQh0fvXVbNj7ehyqc4OkM4lzOA/export?format=csv&gid=1901102029")
MAPA_CARTOES_CSV_URL = os.getenv("MAPA_CARTOES_CSV_URL", "https://docs.google.com/spreadsheets/d/1Q7SEEYhjRKY2Ro1eLPQh0fvXVbNj7ehyqc4OkM4lzOA/export?format=csv&gid=1901102051")
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{ROOT / 'dados' / 'despesas.db'}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("mysql://"):
    DATABASE_URL = DATABASE_URL.replace("mysql://", "mysql+pymysql://", 1)

if DATABASE_URL.startswith("sqlite:///"):
    Path(DATABASE_URL.removeprefix("sqlite:///" )).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Despesa(Base):
    __tablename__ = "despesas"
    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    categoria: Mapped[str] = mapped_column(String(160), index=True)
    descricao: Mapped[str] = mapped_column(Text, default="")
    placa: Mapped[str] = mapped_column(String(100), default="")
    atendimento: Mapped[str] = mapped_column(String(100), index=True, default="")
    origem: Mapped[str] = mapped_column(String(150), index=True, default="")
    fornecedor: Mapped[str] = mapped_column(Text, default="")
    valor_centavos: Mapped[int] = mapped_column(BigInteger, nullable=False)
    situacao: Mapped[str] = mapped_column(String(100), default="")
    id_origem: Mapped[str] = mapped_column(String(240), default="")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class IdentificacaoUso(Base):
    """Complemento de rastreabilidade, independente das despesas financeiras."""
    __tablename__ = "identificacoes_uso"
    despesa_pk: Mapped[int] = mapped_column(Integer, primary_key=True)
    responsavel: Mapped[str] = mapped_column(String(255), default="")
    material_utilizado: Mapped[str] = mapped_column(Text, default="")
    referencia_os: Mapped[str] = mapped_column(String(255), default="")
    observacoes: Mapped[str] = mapped_column(Text, default="")
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class PessoaFonte(Base):
    """Titular informado pela fonte Clara; NÃO equivale ao consumidor/usuário comprovado."""
    __tablename__ = "pessoas_fonte"
    id_origem: Mapped[str] = mapped_column(String(240), primary_key=True)
    titular_cartao: Mapped[str] = mapped_column(String(255), default="")
    descricao_origem: Mapped[str] = mapped_column(Text, default="")
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class TitularCartao(Base):
    """Vínculo por últimos quatro dígitos; titular não comprova uso da despesa."""
    __tablename__ = "titulares_cartoes"
    cartao: Mapped[str] = mapped_column(String(4), primary_key=True)
    titular: Mapped[str] = mapped_column(String(255), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class FonteDados(Base):
    __tablename__ = "fontes_dados"
    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    login: Mapped[str] = mapped_column(String(255), default="")
    senha: Mapped[str] = mapped_column(String(255), default="")
    ativo: Mapped[int] = mapped_column(Integer, default=1)
    ultima_sync: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ArquivoExcel(Base):
    __tablename__ = "arquivos_excel"
    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    conteudo: Mapped[bytes] = mapped_column(
        LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class LoteImportado(Base):
    __tablename__ = "lotes_importados"
    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class EdicaoDespesa(Base):
    __tablename__ = "edicoes_despesa"
    chave: Mapped[str] = mapped_column(String(400), primary_key=True)
    dados: Mapped[str] = mapped_column(Text, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class InfracaoLocaliza(Base):
    __tablename__ = "infracoes_localiza"
    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    empresa: Mapped[str] = mapped_column(String(150), nullable=False)
    dados: Mapped[str] = mapped_column(Text, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc))


Base.metadata.create_all(engine)

app = FastAPI(title="Relatório Financeiro — Núcleo Service", docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
                   same_site="lax", https_only=os.environ.get("COOKIE_SECURE") == "1")
templates = Jinja2Templates(directory=str(ROOT / "templates"))

@app.middleware("http")
async def privacy_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path != "/health":
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
AUTH_ATTEMPTS = {}


def normalized(value):
    t = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")

COLUMN_MAP = {
    "data": ["data", "date", "dt"],
    "categoria": ["categoria", "categoria_despesa", "category"],
    "descricao": ["descricao", "historico", "detalhes", "description"],
    "placa": ["placa_cartao", "placa", "cartao", "veiculo"],
    "atendimento": ["tipo_de_atendimento", "tipo_atendimento", "atendimento", "garantia"],
    "origem": ["origem", "fonte", "empresa"],
    "fornecedor": ["fornecedor_posto", "fornecedor", "posto"],
    "valor": ["valor_r", "valor", "total", "valor_rs", "valor_despesa"],
    "situacao": ["situacao", "status_pagamento", "status"],
    "id_origem": ["id_origem", "id", "codigo", "numero_documento"],
    "status_bi": ["status_bi", "incluir_bi"],
}


def parse_date(raw):
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, (int, float)):
        return date(1899, 12, 30) + timedelta(days=int(raw))
    s = str(raw or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Data inválida: {s[:40]}")


def parse_money(raw):
    if raw is None or str(raw).strip() == "":
        raise ValueError("Valor em branco")
    if isinstance(raw, (int, float, Decimal)):
        number = Decimal(str(raw))
    else:
        value = str(raw).replace("R$", "").replace("\xa0", "").replace(" ", "").strip()
        if "," in value and "." in value:
            value = value.replace(".", "").replace(",", ".") if value.rfind(",") > value.rfind(".") else value.replace(",", "")
        elif "," in value:
            value = value.replace(",", ".")
        elif value.count(".") > 1:
            value = value.replace(".", "")
        try:
            number = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError("Valor monetário inválido") from exc
    if not number.is_finite() or abs(number) > 10**12:
        raise ValueError("Valor monetário fora do limite")
    return int((number * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def map_header(headers):
    norm = [normalized(h) for h in headers]
    found = {}
    for attr, options in COLUMN_MAP.items():
        for n, h in enumerate(norm):
            if h in options:
                found[attr] = n
                break
    if "data" not in found or "categoria" not in found or "valor" not in found:
        return None
    return found


def detalhe_localiza_novembro(payload):
    """Complementa somente as três faturas comprovadas; mantém a chave original."""
    if normalized(payload.get("origem")) != "localiza":
        return payload
    import json
    details = {}
    for env in ("NUCLEO_LOCALIZA_DETALHES_202611", "NUCLEO_LOCALIZA_DETALHES_202609", "NUCLEO_LOCALIZA_DETALHES_202610"):
        raw = os.environ.get(env, "")
        if raw:
            details.update(json.loads(raw))
    if not details:
        return payload
    reference = str(payload.get("id_origem", "")) + " " + str(payload.get("descricao", ""))
    matches = set(re.findall(r"\b(A[FG]MTZ)\s+(\d+)\b", reference.upper()))
    if len(matches) != 1:
        return payload
    key = " ".join(next(iter(matches)))
    item = details.get(key)
    if not item or payload.get("valor_centavos") != item["valor_centavos"]:
        return payload
    payload["placa"] = item["placa"]
    payload["descricao"] = item["descricao"]
    return payload


def row_to_expense(row, mapping, index):
    def field(name):
        pos = mapping.get(name)
        return row[pos] if pos is not None and pos < len(row) else ""
    if not field("data") or not field("categoria"):
        return None
    status = normalized(field("status_bi"))
    if status and status not in ("incluir", "sim", "true", "1", "yes"):
        return None
    d = parse_date(field("data"))
    amount = parse_money(field("valor"))
    payload = {key: str(field(key) or "").strip()[:240] for key in
               ("categoria", "descricao", "placa", "atendimento", "origem", "fornecedor", "situacao", "id_origem")}
    payload["data"] = d
    payload["valor_centavos"] = amount
    ident = "|".join((d.isoformat(), payload["categoria"], payload["descricao"], payload["origem"], payload["id_origem"], str(amount), payload["atendimento"], payload["placa"]))
    if not payload["id_origem"]:
        ident += f"|linha:{index}"
    payload["chave"] = hashlib.sha256(ident.encode("utf-8")).hexdigest()
    return detalhe_localiza_novembro(payload)


def parse_uploaded_file(file_name, stream):
    ext = Path(file_name).suffix.lower()
    if ext == ".csv":
        raw = stream.read()
        if not raw:
            raise ValueError("O CSV está vazio.")
        for codec in ("utf-8-sig", "cp1252"):
            try:
                text = raw.decode(codec)
                break
            except UnicodeDecodeError:
                continue
        lines = io.StringIO(text)
        sample = text[:10000]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        except csv.Error:
            dialect = csv.excel
        rows = csv.reader(lines, dialect=dialect)
        header = next(rows, None)
        mapping = map_header(header or [])
        if not mapping:
            raise ValueError("CSV sem as colunas obrigatórias: Data, Categoria e Valor.")
        return rows, mapping, None
    if ext == ".xlsx":
        try:
            book = load_workbook(stream, read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError("Excel inválido ou danificado.") from exc
        ordered = sorted(book.worksheets, key=lambda ws: (ws.title != "BI_GRAFICOS", ws.title != "BASE_NOVA"))
        for sheet in ordered:
            it = sheet.iter_rows(values_only=True)
            header = next(it, None)
            mapping = map_header(header or [])
            if mapping:
                return it, mapping, book
        book.close()
        raise ValueError("Não encontrei uma aba com Data, Categoria e Valor. Use o modelo BI_GRAFICOS.")
    raise ValueError("Envie um arquivo .xlsx ou .csv.")


def import_records(file_name, stream, original_file=None):
    rows, mapping, workbook = parse_uploaded_file(file_name, stream)
    candidates, errors, ignored = [], [], 0
    try:
        for idx, row in enumerate(rows, start=2):
            if idx > 100002:
                raise ValueError("Máximo de 100.000 linhas por arquivo.")
            if not row or not any(x is not None and str(x).strip() for x in row):
                continue
            try:
                converted = row_to_expense(row, mapping, idx)
                if converted is None:
                    ignored += 1
                    continue
                candidates.append(converted)
            except (ValueError, TypeError) as err:
                if len(errors) < 8:
                    errors.append(f"Linha {idx}: {str(err)}")
        if not candidates:
            raise ValueError("Nenhuma despesa válida encontrada. " + (errors[0] if errors else "Verifique Status BI e valores."))
        unique = {x["chave"]: x for x in candidates}
        original_digest = hashlib.sha256(original_file).hexdigest() if original_file is not None else None
        original_name = file_name.replace("\\", "/").rsplit("/", 1)[-1][:255]
        original_already_saved = False
        with SessionLocal.begin() as db:
            for i in range(0, len(unique), 500):
                chunk = list(unique.values())[i:i+500]
                if engine.dialect.name == "postgresql":
                    stmt = pg_insert(Despesa).values(chunk).on_conflict_do_nothing(index_elements=["chave"])
                elif engine.dialect.name == "sqlite":
                    stmt = sqlite_insert(Despesa).values(chunk).on_conflict_do_nothing(index_elements=["chave"])
                elif engine.dialect.name == "mysql":
                    stmt = mysql_insert(Despesa).values(chunk)
                    stmt = stmt.on_duplicate_key_update(chave=stmt.inserted.chave)
                else:
                    raise RuntimeError(f"Banco de dados não suportado: {engine.dialect.name}")
                db.execute(stmt)
            if original_file is not None:
                original_already_saved = db.scalar(
                    select(ArquivoExcel.pk).where(ArquivoExcel.sha256 == original_digest)
                ) is not None
                values = {
                    "nome": original_name,
                    "sha256": original_digest,
                    "tamanho_bytes": len(original_file),
                    "conteudo": original_file,
                }
                if engine.dialect.name == "postgresql":
                    stmt = pg_insert(ArquivoExcel).values(**values).on_conflict_do_nothing(index_elements=["sha256"])
                elif engine.dialect.name == "sqlite":
                    stmt = sqlite_insert(ArquivoExcel).values(**values).on_conflict_do_nothing(index_elements=["sha256"])
                elif engine.dialect.name == "mysql":
                    stmt = mysql_insert(ArquivoExcel).values(**values)
                    stmt = stmt.on_duplicate_key_update(sha256=stmt.inserted.sha256)
                else:
                    raise RuntimeError(f"Banco de dados não suportado: {engine.dialect.name}")
                db.execute(stmt)
        return {"analisadas": len(candidates), "duplicadas_na_planilha": len(candidates) - len(unique),
                "ignoradas": ignored, "erros_amostra": errors, "total_no_banco": count_records(),
                "arquivo_original_guardado": original_file is not None,
                "arquivo_original_ja_existia": original_already_saved}
    finally:
        if workbook:
            workbook.close()



def sync_google_sheets_rows(stream):
    """Merge the BI_GRAFICOS sheet into PostgreSQL/SQLite using Origem + ID origem.

    New rows are inserted and edits to existing source IDs are updated in place.
    Entries removed from the sheet are intentionally not deleted from the database.
    """
    rows, mapping, workbook = parse_uploaded_file("google-sheets.csv", stream)
    candidates, errors, ignored = {}, [], 0
    try:
        for line_number, row in enumerate(rows, start=2):
            if line_number > 100002:
                raise ValueError("Máximo de 100.000 linhas por arquivo.")
            if not row or not any(x is not None and str(x).strip() for x in row):
                continue
            try:
                payload = row_to_expense(row, mapping, line_number)
                if payload is None:
                    ignored += 1
                    continue
                unique_id = (payload["origem"], payload["id_origem"]) if payload["id_origem"] else ("hash", payload["chave"])
                candidates[unique_id] = payload
            except (ValueError, TypeError) as exc:
                if len(errors) < 8:
                    errors.append(f"Linha {line_number}: {str(exc)}")
        if not candidates:
            raise ValueError("A planilha BI_GRAFICOS não possui lançamentos válidos para incluir.")

        added = updated = 0
        with SessionLocal.begin() as db:
            existing = db.scalars(select(Despesa)).all()
            by_id = {(r.origem, r.id_origem): r for r in existing if r.id_origem}
            by_hash = {r.chave: r for r in existing}
            fields = ("chave", "data", "categoria", "descricao", "placa", "atendimento", "origem", "fornecedor", "valor_centavos", "situacao", "id_origem")
            for payload in candidates.values():
                key = (payload["origem"], payload["id_origem"])
                target = by_id.get(key) if payload["id_origem"] else None
                if target is None:
                    target = by_hash.get(payload["chave"])
                if target is not None:
                    if any(getattr(target, name) != payload[name] for name in fields):
                        collision = by_hash.get(payload["chave"])
                        if collision is not None and collision is not target:
                            if len(errors) < 8:
                                errors.append("Atualização ignorada por conflito entre identificadores.")
                            continue
                        old_hash = target.chave
                        for name in fields:
                            setattr(target, name, payload[name])
                        if old_hash != payload["chave"]:
                            by_hash.pop(old_hash, None)
                        by_hash[payload["chave"]] = target
                        updated += 1
                else:
                    target = Despesa(**payload)
                    db.add(target)
                    by_hash[payload["chave"]] = target
                    if payload["id_origem"]:
                        by_id[key] = target
                    added += 1
        return {"analisadas": len(candidates), "novas": added, "atualizadas": updated,
                "ignoradas": ignored, "erros_amostra": errors,
                "total_no_banco": count_records()}
    finally:
        if workbook:
            workbook.close()


def count_records():
    with SessionLocal() as db:
        return db.scalar(select(func.count(Despesa.pk))) or 0


def locacao_fora_garantia(x):
    return (normalized(x.origem) == "localiza"
            and normalized(x.categoria) == "locacao"
            and re.sub(r"[^A-Z0-9]", "", (x.placa or "").upper()) in {"TEU2C47", "TXI5B84"})


@app.on_event("startup")
def corrigir_locacao_fora_garantia():
    with SessionLocal.begin() as db:
        rows = db.scalars(select(Despesa).where(
            Despesa.data >= date(2026, 9, 1), Despesa.data < date(2026, 12, 1)
        )).all()
        for row in rows:
            if locacao_fora_garantia(row):
                row.atendimento = "Fora de Garantia"


def classificacao_alimentacao(x):
    if normalized(x.categoria) != "alimentacao" or normalized(x.origem) != "clara":
        return None
    match = re.search(r"(\d{4})\s*$", x.placa or "")
    if not match:
        return None
    return "Fora de Garantia" if match.group(1) in {"9281", "1042", "8410", "2236"} else "Garantia"


@app.on_event("startup")
def corrigir_alimentacao_cartoes_reyner():
    with SessionLocal.begin() as db:
        rows = db.scalars(select(Despesa).where(
            Despesa.data >= date(2026, 9, 1), Despesa.data < date(2026, 12, 1),
            func.upper(Despesa.origem) == "CLARA"
        )).all()
        changed = 0
        for row in rows:
            classification = classificacao_alimentacao(row)
            if classification and row.atendimento != classification:
                row.atendimento = classification
                changed += 1
        print(f"ALIMENTACAO_CARTOES_REYNER: corrigidos={changed}", flush=True)


def manutencao_localiza_tey9f33(x):
    return (normalized(x.origem) == "localiza"
            and x.data.year == 2026 and x.data.month == 11
            and x.valor_centavos == 64950
            and "TEY9F33" in (x.placa or "").upper()
            and "3536304" in ((x.descricao or "") + " " + (x.id_origem or "")))


@app.on_event("startup")
def corrigir_manutencao_localiza_tey9f33():
    with SessionLocal.begin() as db:
        rows = db.scalars(select(Despesa).where(
            Despesa.data >= date(2026, 11, 1), Despesa.data < date(2026, 12, 1),
            Despesa.valor_centavos == 64950
        )).all()
        for row in rows:
            if manutencao_localiza_tey9f33(row):
                row.categoria = "Manutenção"
                row.atendimento = "Garantia"


def serialize_expense(x, identificacao=None, pessoa_fonte=None, titular_por_cartao=""):
    titular_direto = pessoa_fonte.titular_cartao if pessoa_fonte else ""
    titular = titular_direto or titular_por_cartao
    vinculo = "transacao" if titular_direto else ("cartao" if titular_por_cartao else "")
    material_reyner = (normalized(x.categoria) == "material_de_os"
                       and normalized(x.origem) == "clara"
                       and (re.search(r"\breyner\b", normalized(titular).replace("_", " "))
                            or re.search(r"(?:^|\D)(9281|1042|8410|2236)\s*$", x.placa or "")))

    return {"pk": x.pk, "data": x.data.isoformat(), "categoria": "Manutenção" if manutencao_localiza_tey9f33(x) else x.categoria,
            "descricao": x.descricao, "placa": x.placa, "atendimento": "Fora de Garantia" if material_reyner else ("Garantia" if manutencao_localiza_tey9f33(x) else (classificacao_alimentacao(x) or ("Fora de Garantia" if locacao_fora_garantia(x) else x.atendimento))),
            "origem": x.origem, "fornecedor": x.fornecedor,
            "valor": x.valor_centavos / 100, "situacao": x.situacao, "id": x.id_origem,
            "responsavel_uso": identificacao.responsavel if identificacao else "",
            "material_utilizado": identificacao.material_utilizado if identificacao else "",
            "referencia_os": identificacao.referencia_os if identificacao else "",
            "observacoes_identificacao": identificacao.observacoes if identificacao else "",
            "titular_cartao_fonte": titular,
            "titular_vinculo": vinculo,
            "descricao_origem_fonte": pessoa_fonte.descricao_origem if pessoa_fonte else ""}


def authenticated(request: Request):
    return request.session.get("authenticated") is True


def require_auth(request: Request):
    if not authenticated(request):
        raise HTTPException(401, "Faça login para acessar os dados.")


def require_persistent_storage():
    # Render gratuito tem disco efêmero. Nunca permita uploads persistidos em SQLite online.
    if os.environ.get("COOKIE_SECURE") == "1" and engine.dialect.name == "sqlite":
        raise HTTPException(503, "Configure DATABASE_URL com MySQL ou PostgreSQL persistente antes de adicionar despesas na hospedagem.")


def require_csrf(request: Request, body=None):
    token = request.headers.get("X-CSRF-Token") or ((body or {}).get("csrf_token") if isinstance(body, dict) else None)
    valid = request.session.get("csrf_token")
    if not (token and valid and secrets.compare_digest(str(token), str(valid))):
        raise HTTPException(403, "Token de segurança inválido.")


@app.on_event("startup")
def importar_lote_privado():
    """Importação única, sem substituir despesas existentes ou expor dados no Git."""
    raw = os.environ.get("NUCLEO_LOTE_COMBUSTIVEL_20261130", "")
    if not raw:
        return
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Importação requer PostgreSQL persistente.")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    rows, mapping, _ = parse_uploaded_file("lote.csv", io.BytesIO(raw.encode("utf-8")))
    candidates = [row_to_expense(row, mapping, i) for i, row in enumerate(rows, 2) if row]
    if len(candidates) != 11 or any(x is None for x in candidates) or sum(x["valor_centavos"] for x in candidates) != 205566:
        raise ValueError("Lote de combustível não confere.")
    with SessionLocal.begin() as db:
        # Serializa este lote entre processos concorrentes.
        claimed = db.execute(pg_insert(LoteImportado).values(chave=digest).on_conflict_do_nothing(index_elements=["chave"]).returning(LoteImportado.chave)).scalar_one_or_none()
        if claimed is None:
            return
        added = 0
        skipped = 0
        for item in candidates:
            # Também reconhece importações anteriores com origem/descrição diferentes.
            existing = db.scalar(select(Despesa.pk).where(
                Despesa.data == item["data"],
                func.upper(Despesa.placa) == item["placa"].upper(),
                Despesa.valor_centavos == item["valor_centavos"],
            ).limit(1))
            if existing is not None:
                skipped += 1
                continue
            db.add(Despesa(**item))
            db.flush()
            added += 1
    print(f"LOTE_COMBUSTIVEL_20261130: inseridos={added}, existentes={skipped}", flush=True)


@app.on_event("startup")
def importar_clara_20261130():
    raw = os.environ.get("NUCLEO_LOTE_CLARA_20261130", "")
    if not raw:
        return
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Importação requer PostgreSQL persistente.")
    digest = hashlib.sha256(("CLARA:" + raw).encode("utf-8")).hexdigest()
    rows, mapping, _ = parse_uploaded_file("clara.csv", io.BytesIO(raw.encode("utf-8")))
    candidates = [row_to_expense(row, mapping, i) for i, row in enumerate(rows, 2) if row]
    if len(candidates) != 32 or any(x is None for x in candidates) or sum(x["valor_centavos"] for x in candidates) != 299463:
        raise ValueError("Lote Clara não confere.")
    with SessionLocal.begin() as db:
        claimed = db.execute(pg_insert(LoteImportado).values(chave=digest).on_conflict_do_nothing(index_elements=["chave"]).returning(LoteImportado.chave)).scalar_one_or_none()
        if claimed is None:
            return
        added = skipped = 0
        for item in candidates:
            uid = item["id_origem"]
            existing = db.scalar(select(Despesa.pk).where(
                func.upper(Despesa.origem) == "CLARA",
                Despesa.id_origem.in_([uid, uid.removeprefix("CLARA:")])
            ).limit(1))
            if existing is not None:
                skipped += 1
                continue
            db.add(Despesa(**item))
            db.flush()
            added += 1
    print(f"LOTE_CLARA_20261130: inseridos={added}, existentes={skipped}", flush=True)


@app.on_event("startup")
def classificar_lotes_novembro_20261130():
    """Corrige apenas os registros importados nesta atualização, sem alterar outros campos."""
    if engine.dialect.name != "postgresql":
        return
    with SessionLocal.begin() as db:
        changed = 0
        for env in ("NUCLEO_LOTE_COMBUSTIVEL_20261130", "NUCLEO_LOTE_CLARA_20261130"):
            raw = os.environ.get(env, "")
            if not raw:
                continue
            rows, mapping, _ = parse_uploaded_file("lote.csv", io.BytesIO(raw.encode("utf-8")))
            for i, row in enumerate(rows, 2):
                item = row_to_expense(row, mapping, i)
                if not item:
                    continue
                stored = db.scalar(select(Despesa).where(Despesa.origem == item["origem"], Despesa.id_origem == item["id_origem"], Despesa.data == item["data"], Despesa.valor_centavos == item["valor_centavos"]).limit(1))
                if stored is None or stored.atendimento not in ("Não informado", "Não classificado", ""):
                    continue
                plate = stored.placa.strip().upper()
                classification = None
                if env == "NUCLEO_LOTE_COMBUSTIVEL_20261130":
                    if plate in ("TEU2C47", "TXI5B84"):
                        classification = "Fora de Garantia"
                    elif plate in ("TEW0F24", "TEW0F15", "TXA3E97"):
                        classification = "Garantia"
                elif stored.categoria == "Material de OS":
                    # Regra específica para materiais: somente Reyner Machado é fora de garantia.
                    if plate in ("9281", "1042", "8410", "2236"):
                        classification = "Fora de Garantia"
                    elif plate == "0689":
                        classification = "Garantia"
                else:
                    # Não presumir classificação de uma transação a partir de um único histórico.
                    history = db.execute(select(Despesa.atendimento, func.count(Despesa.pk)).where(
                        Despesa.origem == "CLARA", Despesa.placa.in_([plate, plate.lstrip("0"), "Cartão " + plate]),
                        Despesa.categoria == stored.categoria, Despesa.data < date(2026, 11, 23),
                        Despesa.atendimento.in_(["Garantia", "Fora de Garantia"])
                    ).group_by(Despesa.atendimento)).all()
                    if len(history) == 1:
                        classification = history[0][0]
                if classification:
                    stored.atendimento = classification
                    changed += 1
    print(f"CLASSIFICACAO_20261130: corrigidos={changed}", flush=True)


@app.on_event("startup")
def corrigir_origem_webposto_20261130():
    """Normaliza a origem dos abastecimentos WebPosto do lote semanal."""
    if engine.dialect.name != "postgresql":
        return
    raw = os.environ.get("NUCLEO_LOTE_COMBUSTIVEL_20261130", "")
    if not raw:
        return
    rows, mapping, _ = parse_uploaded_file("lote.csv", io.BytesIO(raw.encode("utf-8")))
    changed = 0
    with SessionLocal.begin() as db:
        for i, row in enumerate(rows, 2):
            item = row_to_expense(row, mapping, i)
            if not item:
                continue
            stored = db.scalar(select(Despesa).where(
                Despesa.origem == "VELOE GO / WEBPOSTO",
                Despesa.id_origem == item["id_origem"],
                Despesa.data == item["data"],
                Despesa.valor_centavos == item["valor_centavos"]
            ).limit(1))
            if stored is not None:
                stored.origem = "POSTO XODÓ"
                changed += 1
    print(f"ORIGEM_WEBPOSTO_20261130: corrigidos={changed}", flush=True)


@app.on_event("startup")
def complementar_localiza_novembro_20261130():
    if engine.dialect.name != "postgresql" or not any(os.environ.get(env) for env in ("NUCLEO_LOCALIZA_DETALHES_202611", "NUCLEO_LOCALIZA_DETALHES_202609", "NUCLEO_LOCALIZA_DETALHES_202610")):
        return
    changed = matched = 0
    with SessionLocal.begin() as db:
        records = db.scalars(select(Despesa).where(func.upper(Despesa.origem) == "LOCALIZA")).all()
        for stored in records:
            payload = {"origem": stored.origem, "id_origem": stored.id_origem,
                       "descricao": stored.descricao, "placa": stored.placa,
                       "valor_centavos": stored.valor_centavos}
            result = detalhe_localiza_novembro(payload)
            if (result["placa"], result["descricao"]) != (stored.placa, stored.descricao):
                stored.placa = result["placa"]
                stored.descricao = result["descricao"]
                changed += 1
    print(f"DETALHES_LOCALIZA_202611: corrigidos={changed}", flush=True)

@app.on_event("startup")
def conferir_locacao_localiza_fora_garantia():
    """Confere as seis cobranças comprovadas, sem criar lançamentos duplicados."""
    expected = {
        (9, "TEU2C47"): 337000, (9, "TXI5B84"): 399800,
        (10, "TEU2C47"): 351235, (10, "TXI5B84"): 416685,
        (11, "TEU2C47"): 351235, (11, "TXI5B84"): 416685,
    }
    with SessionLocal.begin() as db:
        rows = db.scalars(select(Despesa).where(
            func.upper(Despesa.origem) == "LOCALIZA",
            Despesa.data >= date(2026, 9, 1), Despesa.data < date(2026, 12, 1)
        )).all()
        for (month, plate), amount in expected.items():
            matches = [r for r in rows if r.data.month == month
                       and normalized(r.categoria) == "locacao"
                       and re.sub(r"[^A-Z0-9]", "", (r.placa or "").upper()) == plate
                       and r.valor_centavos == amount]
            if len(matches) == 1:
                matches[0].atendimento = "Fora de Garantia"
            print(f"LOCALIZA_FG_CONFERENCIA: mes={month} placa={plate} valor_centavos={amount} encontrados={len(matches)}", flush=True)



@app.on_event("startup")
def importar_custos_fg_imagem_20261203():
    # Valores mensais transcritos da tabela fornecida pelo usuário.
    dados = [
        ("Folha", 1208349, 1785310, 1691879),
        ("Premiação", 305735, 193540, 150000),
        ("Vale Transporte", 114380, 208120, 168560),
        ("Vale Alimentação", 310000, 424000, 417480),
        ("Energia", 9863, 19306, 22063),
        ("Água", 12063, 13461, 15500),
        ("Telefone", 18397, 18397, 18397),
        ("Internet", 11999, 11999, 11999),
    ]
    with SessionLocal.begin() as db:
        for categoria, *valores in dados:
            for mes, valor in zip((9, 10, 11), valores):
                ref = f"IMG-CUSTOS-FG-2026-{mes:02d}-{normalized(categoria)}"
                chave = hashlib.sha256(ref.encode()).hexdigest()
                row = db.scalar(select(Despesa).where(Despesa.chave == chave))
                if row is None:
                    db.add(Despesa(chave=chave, data=date(2026, mes + 1, 1)-timedelta(days=1),
                        categoria=categoria, descricao=f"{categoria} — competência {mes:02d}/2026 — tabela fornecida",
                        placa="", atendimento="Não se aplica", origem="CUSTOS FIXOS",
                        fornecedor="", valor_centavos=valor, situacao="Informado por imagem", id_origem=ref))
                else:
                    row.valor_centavos = valor
                    row.atendimento = "Não se aplica"


@app.on_event("startup")
def importar_pedagio_veloe_novembro():
    raw = os.environ.get("NUCLEO_PEDAGIO_202611_CSV", "")
    if not raw:
        return
    entries = [(ref, plate, int(day), int(amount)) for ref, plate, day, amount
               in (line.split() for line in raw.strip().splitlines())]
    if len(entries) != 92 or len({r[0] for r in entries}) != 92 or sum(r[3] for r in entries) != 83135:
        raise ValueError("Extrato de pedágio não confere.")
    fg = {"TEU2C47", "TXI5B84"}
    with SessionLocal.begin() as db:
        rows = db.scalars(select(Despesa).where(
            Despesa.data >= date(2026, 11, 1), Despesa.data < date(2026, 12, 1)
        )).all()
        existing = [r for r in rows if normalized(r.categoria) == "pedagio" and "veloe" in normalized(r.origem)]
        added = skipped = 0
        # Não insere se houver despesas anteriores sem ID que possam representar o mesmo extrato.
        refs = {r.id_origem: r for r in existing}
        for ref, plate, day, amount in entries:
            d = date(2026, 11, day)
            found = refs.get(ref) or refs.get("VELOE:" + ref)
            if found is None:
                matches = [r for r in existing if ref in (r.id_origem or "") or ref in (r.descricao or "")]
                found = matches[0] if len(matches) == 1 else None
            if found is not None:
                found.atendimento = "Fora de Garantia" if plate in fg else "Garantia"
                skipped += 1
                continue
            ambiguous = any(r.data == d and r.valor_centavos == amount and
                            (r.placa or "").strip().upper() == plate and
                            not (r.id_origem or "").startswith("VELOE:") for r in existing)
            if ambiguous:
                skipped += 1
                continue
            key = hashlib.sha256(("VELOE:" + ref).encode()).hexdigest()
            if db.scalar(select(Despesa.pk).where(Despesa.chave == key)):
                skipped += 1
                continue
            db.add(Despesa(chave=key, data=d, categoria="Pedágio",
                descricao=("Estorno de pedágio" if amount < 0 else "Pedágio") + " — VELOE — transação " + ref,
                placa=plate, atendimento="Fora de Garantia" if plate in fg else "Garantia",
                origem="PORTAL VELOEGO", fornecedor="VELOE", valor_centavos=amount,
                situacao="Extrato VELOE", id_origem="VELOE:"+ref))
            added += 1
        print(f"PEDAGIO_VELOE_202611: inseridos={added} existentes_ou_ambiguos={skipped}", flush=True)


@app.get("/health")
def health():
    try:
        with SessionLocal() as db:
            db.execute(select(func.count(Despesa.pk))).scalar()
        return {"status": "ok"}
    except Exception:
        return JSONResponse({"status": "database_unavailable"}, status_code=503)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if authenticated(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html", {
        "error": None if ADMIN_PASSWORD else "Configure ADMIN_PASSWORD no ambiente antes de usar o sistema.",
    }, status_code=200 if ADMIN_PASSWORD else 503)


@app.post("/login", response_class=HTMLResponse)
async def login(request: Request):
    if not ADMIN_PASSWORD:
        return templates.TemplateResponse(request, "login.html", {"error": "Configure ADMIN_PASSWORD no ambiente."}, status_code=503)
    form = await request.form()
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    attempts = [t for t in AUTH_ATTEMPTS.get(ip, []) if now - t < 600]
    if len(attempts) >= 10:
        error = "Muitas tentativas. Tente novamente mais tarde."
    elif secrets.compare_digest(str(form.get("username", "")), ADMIN_USERNAME) and secrets.compare_digest(str(form.get("password", "")), ADMIN_PASSWORD):
        request.session.clear()
        request.session["authenticated"] = True
        request.session["csrf_token"] = secrets.token_hex(32)
        AUTH_ATTEMPTS.pop(ip, None)
        return RedirectResponse("/", status_code=303)
    else:
        attempts.append(now)
        AUTH_ATTEMPTS[ip] = attempts
        error = "Usuário ou senha incorretos."
    return templates.TemplateResponse(request, "login.html", {"error": error}, status_code=401)


@app.post("/logout")
async def logout(request: Request):
    require_auth(request)
    form = await request.form()
    require_csrf(request, dict(form))
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    if not authenticated(request):
        return RedirectResponse("/login", status_code=303)
    import json
    with SessionLocal() as db:
        infracoes = [json.loads(row.dados) for row in db.scalars(
            select(InfracaoLocaliza).order_by(InfracaoLocaliza.empresa, InfracaoLocaliza.chave)).all()]
    return templates.TemplateResponse(request, "index.html", {
        "csrf_token": request.session["csrf_token"], "username": ADMIN_USERNAME,
        "infracoes_localiza": infracoes,
    })


@app.get("/axt-via-dre", response_class=HTMLResponse)
def axt_via_dre(request: Request):
    if not authenticated(request):
        return RedirectResponse("/login", status_code=303)
    import json
    with (ROOT / "dados" / "axt_via_dre.json").open(encoding="utf-8") as source:
        dre_data = json.load(source)
    return templates.TemplateResponse(request, "axt_via_dre.html", {"dre_data": dre_data})


@app.get("/api/records")
def records(request: Request):
    require_auth(request)
    with SessionLocal() as db:
        records = db.scalars(select(Despesa).where(
            Despesa.data >= date(2026, 9, 1),
            Despesa.data < date(2027, 1, 1),
        ).order_by(Despesa.data.desc(), Despesa.pk.desc())).all()
        identificacoes = {r.despesa_pk: r for r in db.scalars(select(IdentificacaoUso)).all()}
        pessoas_fonte = {r.id_origem: r for r in db.scalars(select(PessoaFonte)).all()}
        titulares_cartoes = {r.cartao: r.titular for r in db.scalars(select(TitularCartao)).all()}

        def titular_correspondente(x):
            if x.origem != "CLARA":
                return ""
            match = re.search(r"(\d{4})$", x.placa or "")
            return titulares_cartoes.get(match.group(1), "") if match else ""

        registros = []
        # Rateio comprovado pelas imagens: mantém a fatura original no banco,
        # mas apresenta os dois veículos FG separadamente, sem duplicar o total.
        rateios = {
            (9, "3695303"): (4864882, 337000, 399800),
            (10, "3784565"): (4896002, 351235, 416685),
            (11, "3873083"): (4896002, 351235, 416685),
        }
        for x in records:
            item = serialize_expense(x, identificacoes.get(x.pk),
                                     pessoas_fonte.get(x.id_origem), titular_correspondente(x))
            match = re.search(r"\bAFMTZ\s+(\d+)\b", (x.descricao or "").upper())
            rateio = rateios.get((x.data.month, match.group(1))) if match else None
            if (rateio and normalized(x.origem) == "localiza"
                and normalized(x.categoria) == "locacao"
                and x.data.year == 2026 and x.valor_centavos == rateio[0]
                and all(p in (x.placa or "").upper() for p in ("TEU2C47", "TXI5B84"))):
                total, saveiro, fiorino = rateio
                item["valor"] = (total - saveiro - fiorino) / 100
                item["placa"] = ",".join(p.strip() for p in x.placa.split(",")
                                         if p.strip().upper() not in ("TEU2C47", "TXI5B84"))
                item["descricao"] = re.sub(r";?\s*TEU2C47\s*\([^)]*\);?\s*TXI5B84\s*\([^)]*\)\.?","", item["descricao"])
                item["descricao"] = item["descricao"].replace("12 veículos", "10 veículos") + " | Saldo da fatura após rateio FG."
                registros.append(item)
                for n, (plate, model, amount) in enumerate([
                    ("TEU2C47", "Saveiro Robust 1.6", saveiro),
                    ("TXI5B84", "Fiorino Endurance 1.3", fiorino),
                ], 1):
                    child = dict(item)
                    child.update(pk=-(x.pk * 10 + n), placa=plate,
                                 atendimento="Fora de Garantia", valor=amount / 100,
                                 descricao=f"Locação {model} | {plate} | AFMTZ {match.group(1)} | {x.data.month:02d}/2026 | Rateio conforme imagem da fatura",
                                 id=f"RATEIO-{match.group(1)}-{plate}")
                    registros.append(child)
            else:
                registros.append(item)
        import json
        edicoes = {e.chave: json.loads(e.dados) for e in db.scalars(select(EdicaoDespesa)).all()}
        return {"registros": registros, "edicoes": edicoes,
                "total": len(registros),
                "storage_ready": not (os.environ.get("COOKIE_SECURE") == "1" and engine.dialect.name == "sqlite")}


@app.post("/api/identificacoes/{pk}")
async def salvar_identificacao(pk: int, request: Request):
    """Identifica quem consumiu alimentação ou quem usou qual material de OS.

    Combustível e frota continuam rastreados pela placa, fora deste controle.
    A despesa original, valores e classificação financeira não são alterados.
    """
    require_auth(request)
    require_csrf(request)
    require_persistent_storage()
    try:
        payload = await request.json()
    except (ValueError, TypeError):
        raise HTTPException(400, "Dados da identificação inválidos.")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Envie um objeto de identificação.")

    field_limits = {"responsavel_uso": 255, "material_utilizado": 1000,
                    "referencia_os": 255, "observacoes_identificacao": 1000}
    values = {}
    for name, limit in field_limits.items():
        raw = payload.get(name, "")
        if raw is not None and not isinstance(raw, str):
            raise HTTPException(400, f"Campo {name} inválido.")
        value = (raw or "").strip()
        if len(value) > limit:
            raise HTTPException(400, f"Campo {name} excede o limite de {limit} caracteres.")
        values[name] = value

    with SessionLocal.begin() as db:
        despesa = db.get(Despesa, pk)
        if not despesa:
            raise HTTPException(404, "Despesa não encontrada.")
        if despesa.categoria not in ("Alimentação", "Material de OS"):
            raise HTTPException(400, "Somente Alimentação e Material de OS exigem identificação pessoal.")
        item = db.get(IdentificacaoUso, pk)
        if item is None:
            item = IdentificacaoUso(despesa_pk=pk)
            db.add(item)
        item.responsavel = values["responsavel_uso"]
        item.material_utilizado = values["material_utilizado"] if despesa.categoria == "Material de OS" else ""
        item.referencia_os = values["referencia_os"] if despesa.categoria == "Material de OS" else ""
        item.observacoes = values["observacoes_identificacao"]
        item.atualizado_em = datetime.now(timezone.utc)

    return {"status": "salvo", "despesa_pk": pk}


@app.post("/api/import")
async def upload(request: Request):
    require_auth(request)
    require_csrf(request)
    require_persistent_storage()
    form = await request.form()
    file = form.get("file")
    if not file or not getattr(file, "filename", None):
        raise HTTPException(400, "Selecione um arquivo Excel ou CSV.")
    if Path(file.filename).suffix.lower() not in (".xlsx", ".csv"):
        raise HTTPException(400, "Somente .xlsx ou .csv são aceitos.")
    try:
        content = await file.read(20 * 1024 * 1024 + 1)
        if len(content) > 20 * 1024 * 1024:
            raise HTTPException(413, "Arquivo muito grande: limite de 20 MB.")
        before = count_records()
        result = import_records(
            file.filename,
            io.BytesIO(content),
            original_file=content if Path(file.filename).suffix.lower() == ".xlsx" else None,
        )
    except ValueError as err:
        raise HTTPException(400, str(err))
    finally:
        await file.close()
    result["novas"] = result["total_no_banco"] - before
    return {"resultado": result}

@app.get("/api/excel-files")
def list_excel_files(request: Request):
    require_auth(request)
    with SessionLocal() as db:
        files = db.scalars(select(ArquivoExcel).order_by(ArquivoExcel.criado_em.desc())).all()
        return {"arquivos": [
            {"id": item.pk, "nome": item.nome, "tamanho_bytes": item.tamanho_bytes,
             "criado_em": item.criado_em.isoformat() if item.criado_em else None}
            for item in files
        ]}

@app.get("/api/excel-files/{file_id}")
def download_excel_file(file_id: int, request: Request):
    require_auth(request)
    with SessionLocal() as db:
        item = db.get(ArquivoExcel, file_id)
        if item is None:
            raise HTTPException(404, "Arquivo Excel não encontrado.")
        name = quote(item.nome)
        return Response(
            content=item.conteudo,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"},
        )


@app.put("/api/edicoes-despesa")
async def editar_despesa_completa(request: Request):
    require_auth(request)
    require_csrf(request)
    require_persistent_storage()
    import json
    try:
        payload = await request.json()
        pk = int(payload["pk"])
        ref = str(payload["id"])
        key = f"{pk}:{ref}"
        if len(key) > 400:
            raise ValueError("Identificador inválido.")
        values = {}
        for field, limit in {"categoria":160,"descricao":2000,"placa":100,"atendimento":100,
                             "origem":150,"fornecedor":2000,"situacao":100,
                             "responsavel_uso":255,"material_utilizado":1000,
                             "referencia_os":255,"observacoes_identificacao":1000}.items():
            value = payload.get(field, "")
            if not isinstance(value, str) or len(value.strip()) > limit:
                raise ValueError(f"Campo {field} inválido.")
            values[field] = value.strip()
        if not all(values[k] for k in ("categoria","descricao","origem")):
            raise ValueError("Categoria, descrição e origem são obrigatórias.")
        if values["atendimento"] not in ("Garantia","Fora de Garantia","Não informado","Não se aplica","Não classificado",""):
            raise ValueError("Atendimento inválido.")
        d = parse_date(payload["data"])
        if not d or not date(2026,9,1) <= d < date(2026,12,1):
            raise ValueError("Data deve estar entre setembro e novembro de 2026.")
        values["data"] = d.isoformat()
        values["valor"] = parse_money(payload["valor"]) / 100
    except (ValueError, TypeError, KeyError, ArithmeticError) as err:
        raise HTTPException(400, str(err))
    with SessionLocal.begin() as db:
        parent = pk if pk > 0 else abs(pk)//10
        if not db.get(Despesa, parent):
            raise HTTPException(404, "Lançamento não encontrado.")
        row = db.get(EdicaoDespesa, key)
        if row is None:
            row = EdicaoDespesa(chave=key, dados=json.dumps(values, ensure_ascii=False))
            db.add(row)
        else:
            row.dados = json.dumps(values, ensure_ascii=False)
            row.atualizado_em = datetime.now(timezone.utc)
    return {"chave":key,"edicao":values}


@app.post("/api/manual", status_code=201)
async def create_manual(request: Request):
    require_auth(request)
    require_csrf(request)
    require_persistent_storage()
    payload = await request.json()
    try:
        data = parse_date(payload.get("data"))
        categoria = str(payload.get("categoria") or "").strip()
        descricao = str(payload.get("descricao") or "").strip()
        if not categoria or not descricao:
            raise ValueError("Categoria e descrição são obrigatórias.")
        valor = parse_money(payload.get("valor"))
        novo = Despesa(
            chave=hashlib.sha256(f"manual:{uuid4()}".encode()).hexdigest(), data=data,
            categoria=categoria[:160], descricao=descricao[:2000],
            placa=str(payload.get("placa") or "")[:100],
            atendimento=str(payload.get("atendimento") or "Não informado")[:100],
            origem=str(payload.get("origem") or "MANUAL")[:150],
            fornecedor=str(payload.get("fornecedor") or "")[:2000],
            valor_centavos=valor, situacao=str(payload.get("situacao") or "")[:100],
            id_origem="MANUAL:" + str(uuid4()))
        with SessionLocal.begin() as db:
            db.add(novo)
            db.flush()
            return {"registro": serialize_expense(novo)}
    except ValueError as err:
        raise HTTPException(400, str(err))


def serialize_fonte(f: FonteDados):
    return {
        "pk": f.pk, "nome": f.nome, "url": f.url, "login": f.login,
        "tem_senha": bool(f.senha), "ativo": bool(f.ativo),
        "ultima_sync": f.ultima_sync.isoformat() if f.ultima_sync else None,
        "criado_em": f.criado_em.isoformat() if f.criado_em else None,
    }


@app.get("/api/fontes")
def list_fontes(request: Request):
    require_auth(request)
    with SessionLocal() as db:
        rows = db.scalars(select(FonteDados).order_by(FonteDados.criado_em.desc())).all()
        return {"fontes": [serialize_fonte(f) for f in rows]}


@app.post("/api/fontes", status_code=201)
async def create_fonte(request: Request):
    require_auth(request)
    require_csrf(request)
    payload = await request.json()
    nome = str(payload.get("nome") or "").strip()[:255]
    url = str(payload.get("url") or "").strip()[:2048]
    login = str(payload.get("login") or "").strip()[:255]
    senha = str(payload.get("senha") or "").strip()[:255]
    if not nome or not url:
        raise HTTPException(400, "Nome e URL são obrigatórios.")
    fonte = FonteDados(nome=nome, url=url, login=login, senha=senha)
    with SessionLocal.begin() as db:
        db.add(fonte)
        db.flush()
        return {"fonte": serialize_fonte(fonte)}


@app.delete("/api/fontes/{pk}")
async def delete_fonte(pk: int, request: Request):
    require_auth(request)
    require_csrf(request)
    with SessionLocal.begin() as db:
        f = db.get(FonteDados, pk)
        if not f:
            raise HTTPException(404, "Fonte não encontrada.")
        db.delete(f)
    return {"ok": True}


@app.post("/api/fontes/{pk}/sync")
async def sync_fonte_pk(pk: int, request: Request):
    require_auth(request)
    require_csrf(request)
    require_persistent_storage()
    with SessionLocal() as db:
        fonte = db.get(FonteDados, pk)
        if not fonte:
            raise HTTPException(404, "Fonte não encontrada.")
        url, login, senha, nome = fonte.url, fonte.login, fonte.senha, fonte.nome
    try:
        import httpx
        auth = (login, senha) if login and senha else None
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            resp = await client.get(url, auth=auth)
            resp.raise_for_status()
            content = resp.content
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(413, "Arquivo muito grande: limite de 10 MB.")
        fname = url.rstrip("/").split("/")[-1].split("?")[0] or "fonte.csv"
        if not fname.lower().endswith((".csv", ".xlsx")):
            fname = fname + ".csv"
        before = count_records()
        result = import_records(fname, io.BytesIO(content))
        result["novas"] = result["total_no_banco"] - before
        with SessionLocal.begin() as db:
            f = db.get(FonteDados, pk)
            if f:
                f.ultima_sync = datetime.now(timezone.utc)
        return {"resultado": result, "fonte": nome}
    except HTTPException:
        raise
    except ValueError as err:
        raise HTTPException(400, str(err))
    except Exception as err:
        raise HTTPException(502, f"Erro ao buscar '{nome}': {str(err)[:200]}")



def sincronizar_titulares_clara(stream):
    """Importa nomes da aba CLARA pela chave original, sem atribuir uso ou consumo."""
    raw = stream.read().decode("utf-8-sig")
    if raw.lstrip().lower().startswith(("<html", "<!doctype html")):
        raise ValueError("Acesso ao CSV Clara indisponível.")
    leitor = csv.DictReader(io.StringIO(raw))
    if not leitor.fieldnames or "Identificador único" not in leitor.fieldnames or "Responsável" not in leitor.fieldnames:
        raise ValueError("A aba CLARA não possui as colunas de identificação esperadas.")
    registros = {}
    titulares_por_cartao = {}
    for linha in leitor:
        uid = str(linha.get("Identificador único") or "").strip()
        if not uid:
            continue
        titular = " ".join(str(linha.get("Responsável") or "").split())
        descricao = str(linha.get("Descrição") or "").strip()
        registros["CLARA:" + uid] = (titular[:255], descricao[:2000])
        cartao = re.sub(r"\D", "", str(linha.get("Cartão (últimos 4)") or "")).zfill(4)[-4:]
        if cartao != "0000" and titular:
            titulares_por_cartao.setdefault(cartao, {})[titular.casefold()] = titular
    # Não atribuir nomes a cartões que tiveram múltiplos responsáveis diferentes.
    titulares_unicos = {cartao: next(iter(nomes.values())) for cartao, nomes in titulares_por_cartao.items()
                       if len(nomes) == 1}
    inseridos = atualizados = 0
    cartoes_novos = cartoes_atualizados = 0
    with SessionLocal.begin() as db:
        existentes = {p.id_origem: p for p in db.scalars(select(PessoaFonte)).all()}
        for chave, (titular, descricao) in registros.items():
            pessoa = existentes.get(chave)
            if pessoa is None:
                db.add(PessoaFonte(id_origem=chave, titular_cartao=titular,
                                   descricao_origem=descricao))
                inseridos += 1
            elif pessoa.titular_cartao != titular or pessoa.descricao_origem != descricao:
                pessoa.titular_cartao = titular
                pessoa.descricao_origem = descricao
                pessoa.atualizado_em = datetime.now(timezone.utc)
                atualizados += 1
        cartoes_anteriores = {p.cartao: p for p in db.scalars(select(TitularCartao)).all()}
        for cartao, titular in titulares_unicos.items():
            ref = cartoes_anteriores.get(cartao)
            if ref is None:
                db.add(TitularCartao(cartao=cartao, titular=titular))
                cartoes_novos += 1
            elif ref.titular.casefold() != titular:
                ref.titular = titular
                ref.atualizado_em = datetime.now(timezone.utc)
                cartoes_atualizados += 1
        # Se um cartão ficar ambíguo num CSV posterior, remover o vínculo
        # antigo para evitar atribuição indevida de titular.
        ambiguos = set(titulares_por_cartao) - set(titulares_unicos)
        for cartao in ambiguos:
            ref = cartoes_anteriores.get(cartao)
            if ref is not None:
                db.delete(ref)
                cartoes_atualizados += 1
    return {"titulares_novos": inseridos, "titulares_atualizados": atualizados,
            "cartoes_novos": cartoes_novos, "cartoes_atualizados": cartoes_atualizados,
            "fonte_clara": len(registros)}


def sincronizar_mapa_cartoes_clara(stream):
    """Mapeia cartões aos titulares informados; não comprova quem consumiu/usou."""
    raw = stream.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Mapa de cartões excede 2 MB.")
    contents = raw.decode("utf-8-sig")
    if contents.lstrip().lower().startswith(("<html", "<!doctype html")):
        raise ValueError("Acesso ao mapa de cartões indisponível.")
    reader = csv.DictReader(io.StringIO(contents))
    if not reader.fieldnames or not {"Cartão Clara", "Titular / responsável"}.issubset(reader.fieldnames):
        raise ValueError("Colunas de identificação do mapa Clara ausentes.")
    entries = {}
    for row in reader:
        card = str(row.get("Cartão Clara") or "").strip()
        holder = " ".join(str(row.get("Titular / responsável") or "").split())
        if not card and not holder:
            continue
        if not re.fullmatch(r"\d{4}", card) or not holder or len(holder) > 255:
            raise ValueError("Cartão ou titular inválido no mapa.")
        if card in entries and entries[card] != holder:
            raise ValueError("Titulares conflitantes para o mesmo cartão.")
        entries[card] = holder
    if not entries:
        raise ValueError("Mapa de cartões Clara vazio.")

    inserted = updated = 0
    with SessionLocal.begin() as db:
        stored = {x.cartao: x for x in db.scalars(select(TitularCartao)).all()}
        for card, holder in entries.items():
            existing = stored.get(card)
            if existing is None:
                db.add(TitularCartao(cartao=card, titular=holder))
                inserted += 1
            elif existing.titular != holder:
                existing.titular = holder
                existing.atualizado_em = datetime.now(timezone.utc)
                updated += 1
    return {"cartoes_novos": inserted, "cartoes_atualizados": updated,
            "cartoes_mapeados": len(entries)}


@app.post("/api/sync-sheets")
async def sync_sheets(request: Request):
    require_auth(request)
    require_csrf(request)
    require_persistent_storage()
    try:
        req = _url_req.Request(SHEETS_CSV_URL, headers={"User-Agent": "Mozilla/5.0"})
        with _url_req.urlopen(req, timeout=30) as resp:
            content = resp.read(10 * 1024 * 1024 + 1)
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(413, "Planilha muito grande: limite de 10 MB.")
        if content.lstrip()[:20].lower().startswith((b"<!doctype html", b"<html")):
            raise ValueError("Google Sheets retornou uma página de login em vez do CSV. Configure acesso autorizado à fonte.")
        result = sync_google_sheets_rows(io.BytesIO(content))
        # Atualização complementar: nomes da Clara identificam o TITULAR do cartão.
        # Acesso indisponível não deve interromper a sincronização das despesas.
        try:
            req_clara = _url_req.Request(CLARA_CSV_URL, headers={"User-Agent": "Mozilla/5.0"})
            with _url_req.urlopen(req_clara, timeout=30) as resp:
                dados_clara = resp.read(10 * 1024 * 1024 + 1)
            if len(dados_clara) > 10 * 1024 * 1024:
                raise ValueError("CSV Clara excede o limite de 10 MB.")
            result.update(sincronizar_titulares_clara(io.BytesIO(dados_clara)))
        except Exception:
            # Sem adivinhar nomes: conservar registros já obtidos e permitir
            # que o administrador continue identificando os casos pendentes.
            result["aviso_titulares"] = "Não foi possível sincronizar os titulares da aba CLARA."
        # O mapa explícito informado pelo gestor prevalece sobre a grafia e
        # os vínculos inferidos do relatório de transações. É independente
        # da importação da aba CLARA, para manter os nomes mesmo se ela falhar.
        try:
            req_mapa = _url_req.Request(MAPA_CARTOES_CSV_URL, headers={"User-Agent": "Mozilla/5.0"})
            with _url_req.urlopen(req_mapa, timeout=30) as resp:
                dados_mapa = resp.read(2 * 1024 * 1024 + 1)
            resultado_mapa = sincronizar_mapa_cartoes_clara(io.BytesIO(dados_mapa))
            result["cartoes_novos"] = result.get("cartoes_novos", 0) + resultado_mapa["cartoes_novos"]
            result["cartoes_atualizados"] = result.get("cartoes_atualizados", 0) + resultado_mapa["cartoes_atualizados"]
            result["cartoes_mapeados"] = resultado_mapa["cartoes_mapeados"]
        except Exception:
            result["aviso_mapa"] = "Não foi possível sincronizar o mapa de cartões Clara."
        return {"resultado": result}
    except HTTPException:
        raise
    except ValueError as err:
        raise HTTPException(400, str(err))
    except Exception as err:
        raise HTTPException(502, f"Erro ao buscar planilha Google Sheets: {str(err)[:200]}")



@app.on_event("startup")
def importar_clara_20261208():
    """Importa o extrato aprovado de dezembro de forma transacional e idempotente."""
    import json
    raw = os.environ.get("NUCLEO_LOTE_CLARA_20261208_JSON", "")
    if not raw:
        return
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Importação Clara requer PostgreSQL persistente.")
    rows = json.loads(raw)
    if (len(rows) != 18 or len({r[0] for r in rows}) != 18
            or sum(r[3] for r in rows) != 213187
            or any(not re.fullmatch(r"[0-9a-f-]{36}", r[0])
                   or not date(2026, 12, 1) <= parse_date(r[1]) <= date(2026, 12, 4)
                   or type(r[3]) is not int or r[3] <= 0
                   or not re.fullmatch(r"\d{4}", r[4])
                   or r[6] not in ("Alimentação", "Hospedagem", "Material de OS")
                   for r in rows)):
        raise ValueError("Lote Clara dezembro não confere.")
    digest = hashlib.sha256(("CLARA_20261208:" + raw).encode()).hexdigest()
    with SessionLocal.begin() as db:
        claimed = db.execute(pg_insert(LoteImportado).values(chave=digest)
            .on_conflict_do_nothing(index_elements=["chave"])
            .returning(LoteImportado.chave)).scalar_one_or_none()
        if claimed is None:
            print("LOTE_CLARA_20261208: lote já importado", flush=True)
            return
        added = skipped = conflicts = pending = inserted_total = 0
        for uid, day, supplier, cents, card, holder, category, description in rows:
            original_id = "CLARA:" + uid
            d = parse_date(day)
            existing = db.scalars(select(Despesa).where(
                func.upper(Despesa.origem) == "CLARA",
                Despesa.id_origem.in_([original_id, uid]))).all()
            if existing:
                skipped += 1
                if len(existing) != 1 or existing[0].data != d or existing[0].valor_centavos != cents:
                    conflicts += 1
                    continue
                person_id = existing[0].id_origem
            else:
                # Mesmas regras operacionais: Reyner fora de garantia;
                # alimentação dos demais cartões e material dos demais técnicos em garantia.
                if "reyner" in holder.casefold() or card in {"9281", "1042", "8410", "2236"}:
                    classification = "Fora de Garantia"
                elif category in ("Alimentação", "Material de OS"):
                    classification = "Garantia"
                else:
                    history = db.scalars(select(Despesa.atendimento).where(
                        func.upper(Despesa.origem) == "CLARA",
                        Despesa.placa.in_([card, card.lstrip("0"), "Cartão " + card]),
                        Despesa.categoria == category,
                        Despesa.data < date(2026, 12, 1),
                        Despesa.atendimento.in_(["Garantia", "Fora de Garantia"])
                    ).distinct()).all()
                    classification = history[0] if len(history) == 1 else "Não classificado"
                pending += int(classification == "Não classificado")
                db.add(Despesa(
                    chave=hashlib.sha256(original_id.encode()).hexdigest(),
                    data=d, categoria=category, descricao=description[:240],
                    placa=card, atendimento=classification, origem="CLARA",
                    fornecedor=supplier, valor_centavos=cents, situacao="Aprovada",
                    id_origem=original_id))
                db.flush()
                person_id = original_id
                added += 1
                inserted_total += cents
            # Titular de origem não equivale à pessoa que efetivamente utilizou o item.
            if db.get(PessoaFonte, person_id) is None:
                db.add(PessoaFonte(id_origem=person_id, titular_cartao=holder,
                                   descricao_origem=description[:2000]))
        db.flush()
    print(f"LOTE_CLARA_20261208: inseridos={added}, existentes={skipped}, "
          f"conflitos={conflicts}, pendentes={pending}, centavos_inseridos={inserted_total}", flush=True)



@app.on_event("startup")
def importar_infracoes_localiza_20261208():
    """Controle separado de notificações, sem impacto no financeiro faturado."""
    import json
    raw = os.environ.get("NUCLEO_LOCALIZA_INFRACOES_20261208_JSON", "")
    if not raw:
        return
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Importação Localiza requer PostgreSQL persistente.")
    rows = json.loads(raw)
    if (len(rows) != 2 or sum(r["valor_centavos"] for r in rows) != 39046
            or len({(r["orgao"], r["ait"]) for r in rows}) != 2
            or any(r["faturamento"] != "Não informado"
                   or r["situacao"] != "Pendente Indicação"
                   or r["empresa"] not in ("Núcleo Service", "TXM Vitória")
                   or not re.fullmatch(r"[A-Z0-9]{7}", r["placa"])
                   for r in rows)):
        raise ValueError("Lote de infrações Localiza não confere.")
    inserted = 0
    with SessionLocal.begin() as db:
        for item in rows:
            key = hashlib.sha256(("LOCALIZA:" + item["orgao"] + ":" + item["ait"]).encode()).hexdigest()
            added = db.execute(pg_insert(InfracaoLocaliza).values(
                chave=key, empresa=item["empresa"], dados=json.dumps(item, ensure_ascii=False))
                .on_conflict_do_nothing(index_elements=["chave"])
                .returning(InfracaoLocaliza.chave)).scalar_one_or_none()
            inserted += int(added is not None)
    print(f"LOCALIZA_INFRACOES_20261208: inseridas={inserted}, existentes={len(rows)-inserted}, valor_notificado_centavos=39046, impacto_despesas=0", flush=True)



@app.on_event("startup")
def importar_veloe_combustivel_20261208():
    """Adiciona somente abastecimentos novos do extrato Veloe, sem substituir registros."""
    import json
    raw = os.environ.get("NUCLEO_LOTE_VELOE_COMBUSTIVEL_20261208_JSON", "")
    if not raw:
        return
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Importação Veloe requer PostgreSQL persistente.")
    rows = json.loads(raw)
    if (len(rows) != 7 or sum(r[7] for r in rows) != 110149
            or len({(r[0], r[2], r[3]) for r in rows}) != 7
            or any(len(r) != 8 or not date(2026, 12, 1) <= parse_date(r[0]) <= date(2026, 12, 4)
                   or not re.fullmatch(r"\d+", r[2])
                   or r[3] not in {"TEW0F15", "TEW0F14", "TXA3E97"}
                   or type(r[7]) is not int or r[7] <= 0
                   for r in rows)):
        raise ValueError("Lote Veloe combustível não confere.")
    digest = hashlib.sha256(("VELOE_COMBUSTIVEL_20261208:" + raw).encode()).hexdigest()
    with SessionLocal.begin() as db:
        claimed = db.execute(pg_insert(LoteImportado).values(chave=digest)
            .on_conflict_do_nothing(index_elements=["chave"])
            .returning(LoteImportado.chave)).scalar_one_or_none()
        if claimed is None:
            print("VELOE_COMBUSTIVEL_20261208: lote já importado", flush=True)
            return
        added = skipped = conflicts = pending = inserted_total = 0
        for day, hour, auth, plate, supplier, city, liters, cents in rows:
            d = parse_date(day)
            uid = "VELOE:COMBUSTIVEL:14955823:" + day + ":" + plate + ":" + auth
            matches = db.scalars(select(Despesa).where(
                Despesa.data == d, func.upper(Despesa.placa) == plate,
                Despesa.valor_centavos == cents)).all()
            same = [x for x in matches if normalized(x.categoria) == "combustivel"]
            exact = [x for x in same if x.id_origem == uid or
                     (("veloe" in normalized(x.origem)) and
                      (x.id_origem == auth or re.search(r"(?<!\d)" + re.escape(auth) + r"(?!\d)", x.id_origem or "")))]
            if exact:
                skipped += 1
                continue
            if same:
                # Não duplicar lançamentos antigos sem identificador compatível.
                skipped += 1
                conflicts += 1
                continue
            if plate in {"TEW0F15", "TXA3E97"}:
                classification = "Garantia"
            else:
                history = db.scalars(select(Despesa.atendimento).where(
                    func.upper(Despesa.placa) == plate,
                    Despesa.data < date(2026, 12, 1),
                    func.lower(Despesa.categoria).in_(["combustível", "combustivel"]),
                    Despesa.atendimento.in_(["Garantia", "Fora de Garantia"])
                ).distinct()).all()
                classification = history[0] if len(history) == 1 else "Não classificado"
            pending += int(classification == "Não classificado")
            db.add(Despesa(chave=hashlib.sha256(uid.encode()).hexdigest(), data=d,
                categoria="Combustível", descricao=f"Etanol | {liters} L | {city} | {hour} | Autorização {auth}",
                placa=plate, atendimento=classification, origem="VELOE GO",
                fornecedor=supplier, valor_centavos=cents,
                situacao="Extrato VELOE", id_origem=uid))
            db.flush()
            added += 1
            inserted_total += cents
    print(f"VELOE_COMBUSTIVEL_20261208: inseridos={added}, existentes_ou_ambiguos={skipped}, "
          f"ambiguos={conflicts}, pendentes={pending}, centavos_inseridos={inserted_total}", flush=True)



@app.on_event("startup")
def importar_posto_xodo_20261208():
    """Importa o valor líquido de abastecimentos WebPosto / Posto Xodó."""
    import json
    raw = os.environ.get("NUCLEO_LOTE_XODO_20261208_JSON", "")
    if not raw:
        return
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Importação Xodó requer PostgreSQL persistente.")
    rows = json.loads(raw)
    if (len(rows) != 25 or len({r[2] for r in rows}) != 25
            or sum(r[7] for r in rows) != 332935
            or sum(r[8] for r in rows) != 68527
            or sum(r[7]-r[8]+r[9] for r in rows) != 264408
            or any(len(r) != 11
                   or not date(2026, 12, 1) <= parse_date(r[0]) <= date(2026, 12, 8)
                   or not re.fullmatch(r"\d+", r[2])
                   or not re.fullmatch(r"[A-Z0-9]{7}", r[3])
                   or r[5] not in ("NUCLEO", "AXT VIA")
                   or (r[5] == "AXT VIA") != (r[3] in {"TEU2C47", "TXI5B84"})
                   or r[7]-r[8]+r[9] <= 0 for r in rows)):
        raise ValueError("Lote Posto Xodó não confere.")
    digest = hashlib.sha256(("XODO_20261208:" + raw).encode()).hexdigest()
    with SessionLocal.begin() as db:
        claimed = db.execute(pg_insert(LoteImportado).values(chave=digest)
            .on_conflict_do_nothing(index_elements=["chave"])
            .returning(LoteImportado.chave)).scalar_one_or_none()
        if claimed is None:
            print("XODO_20261208: lote já importado", flush=True)
            return
        added = skipped = ambiguous = total = garantia = fora = 0
        for day, hour, coupon, plate, driver, center, liters, gross, discount, extra, nfe in rows:
            d = parse_date(day)
            net = gross - discount + extra
            uid = "WEBPOSTO:PX01:" + d.isoformat() + ":" + coupon
            possible = db.scalars(select(Despesa).where(
                Despesa.data == d,
                func.replace(func.upper(Despesa.placa), "-", "") == plate
            )).all()
            source = [x for x in possible if normalized(x.categoria) == "combustivel"
                      and any(t in normalized((x.origem or "") + " " + (x.fornecedor or "")) for t in ("xodo", "webposto"))]
            exact = [x for x in source if x.id_origem == uid or
                     re.search(r"(?<!\d)0*" + re.escape(coupon) + r"(?!\d)",
                               (x.id_origem or "") + " " + (x.descricao or ""))]
            if exact:
                skipped += 1
                continue
            if any(x.valor_centavos in {net, gross} for x in source):
                skipped += 1
                ambiguous += 1
                continue
            classification = "Fora de Garantia" if center == "AXT VIA" else "Garantia"
            descricao = (f"Etanol | {liters} L | {hour} | Cupom {coupon} | NF-e {nfe} | "
                         f"Motorista: {driver} | CC: {center} | Bruto R$ {gross/100:.2f} | "
                         f"Desconto R$ {discount/100:.2f} | Acréscimo R$ {extra/100:.2f}")
            db.add(Despesa(chave=hashlib.sha256(uid.encode()).hexdigest(), data=d,
                categoria="Combustível", descricao=descricao[:240], placa=plate,
                atendimento=classification, origem="POSTO XODÓ", fornecedor="POSTO XODÓ",
                valor_centavos=net, situacao="Extrato WebPosto", id_origem=uid))
            db.flush()
            added += 1
            total += net
            if center == "AXT VIA":
                fora += net
            else:
                garantia += net
    print(f"XODO_20261208: inseridos={added}, existentes_ou_ambiguos={skipped}, "
          f"ambiguos={ambiguous}, centavos_inseridos={total}, garantia={garantia}, fora={fora}", flush=True)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", 5000)))
