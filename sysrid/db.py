"""Camada de banco de dados do SYS-RID (SQLite).

SQLite foi escolhido para simplificar a operação no servidor da Transmissão:
um único arquivo, backup trivial e desempenho de sobra para a equipe.
"""
import os
import sqlite3
from datetime import datetime

from flask import current_app, g

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    chave TEXT PRIMARY KEY,
    valor TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nome TEXT NOT NULL,
    email TEXT,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'leitura'
        CHECK (role IN ('admin','operador','tecnico','leitura')),
    ativo INTEGER NOT NULL DEFAULT 1,
    falhas_login INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TEXT,
    ultimo_login TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS abrigos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    codigo TEXT UNIQUE,
    tipo TEXT NOT NULL DEFAULT 'Abrigo',
    regiao TEXT,
    cidade TEXT,
    endereco TEXT,
    latitude REAL,
    longitude REAL,
    prioridade INTEGER NOT NULL DEFAULT 99,
    uc_energia TEXT,
    contato TEXT,
    acesso TEXT,
    observacoes TEXT,
    situacao TEXT NOT NULL DEFAULT 'operando',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS equipamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abrigo_id INTEGER REFERENCES abrigos(id) ON DELETE SET NULL,
    nome TEXT NOT NULL,
    categoria TEXT NOT NULL DEFAULT 'OUT',
    fabricante TEXT,
    modelo TEXT,
    numero_serie TEXT,
    patrimonio TEXT,
    firmware TEXT,
    canal TEXT,
    frequencia TEXT,
    potencia TEXT,
    ip TEXT,
    status TEXT NOT NULL DEFAULT 'operando',
    data_instalacao TEXT,
    garantia_ate TEXT,
    observacoes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_equip_abrigo ON equipamentos(abrigo_id);

CREATE TABLE IF NOT EXISTS planos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'preventiva',
    abrigo_id INTEGER REFERENCES abrigos(id) ON DELETE CASCADE,
    equipamento_id INTEGER REFERENCES equipamentos(id) ON DELETE SET NULL,
    periodicidade_dias INTEGER NOT NULL DEFAULT 30,
    antecedencia_dias INTEGER NOT NULL DEFAULT 7,
    proxima_data TEXT NOT NULL,
    checklist TEXT,
    responsavel_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    prioridade TEXT NOT NULL DEFAULT 'media',
    ativo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS ordens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    numero TEXT NOT NULL UNIQUE,
    tipo TEXT NOT NULL,
    origem TEXT NOT NULL DEFAULT 'programada',
    status TEXT NOT NULL DEFAULT 'aberta',
    prioridade TEXT NOT NULL DEFAULT 'media',
    titulo TEXT NOT NULL,
    descricao TEXT,
    abrigo_id INTEGER REFERENCES abrigos(id) ON DELETE SET NULL,
    equipamento_id INTEGER REFERENCES equipamentos(id) ON DELETE SET NULL,
    plano_id INTEGER REFERENCES planos(id) ON DELETE SET NULL,
    solicitante TEXT,
    solicitante_contato TEXT,
    executor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    equipe TEXT,
    previsto_para TEXT,
    iniciado_em TEXT,
    concluido_em TEXT,
    horas_trabalhadas REAL,
    checklist TEXT,
    relatorio TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_os_status ON ordens(status);
CREATE INDEX IF NOT EXISTS ix_os_abrigo ON ordens(abrigo_id);
CREATE INDEX IF NOT EXISTS ix_os_created ON ordens(created_at);

CREATE TABLE IF NOT EXISTS os_eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ordem_id INTEGER NOT NULL REFERENCES ordens(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    tipo TEXT NOT NULL DEFAULT 'comentario',
    texto TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_eventos_os ON os_eventos(ordem_id);

CREATE TABLE IF NOT EXISTS os_custos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ordem_id INTEGER NOT NULL REFERENCES ordens(id) ON DELETE CASCADE,
    categoria TEXT NOT NULL DEFAULT 'compra',
    descricao TEXT NOT NULL,
    valor REAL NOT NULL DEFAULT 0,
    nota_fiscal TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS estoque_itens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT UNIQUE,
    nome TEXT NOT NULL,
    categoria TEXT NOT NULL DEFAULT 'peca',
    unidade TEXT NOT NULL DEFAULT 'un',
    quantidade REAL NOT NULL DEFAULT 0,
    minimo REAL NOT NULL DEFAULT 0,
    local TEXT,
    abrigo_id INTEGER REFERENCES abrigos(id) ON DELETE SET NULL,
    custo_unitario REAL,
    observacoes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS estoque_mov (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES estoque_itens(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL CHECK (tipo IN ('entrada','saida','ajuste')),
    quantidade REAL NOT NULL,
    saldo_apos REAL,
    motivo TEXT,
    ordem_id INTEGER REFERENCES ordens(id) ON DELETE SET NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_mov_item ON estoque_mov(item_id);

CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    categoria TEXT NOT NULL DEFAULT 'manual',
    arquivo TEXT NOT NULL,
    nome_original TEXT NOT NULL,
    mime TEXT,
    tamanho INTEGER,
    descricao TEXT,
    abrigo_id INTEGER REFERENCES abrigos(id) ON DELETE SET NULL,
    equipamento_id INTEGER REFERENCES equipamentos(id) ON DELETE SET NULL,
    ordem_id INTEGER REFERENCES ordens(id) ON DELETE SET NULL,
    uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    acao TEXT NOT NULL,
    entidade TEXT,
    entidade_id INTEGER,
    detalhe TEXT,
    ip TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_audit_created ON auditoria(created_at);

CREATE TABLE IF NOT EXISTS api_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    nome TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    prefixo TEXT NOT NULL,
    ultimo_uso TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(
            current_app.config["DATABASE"],
            detect_types=sqlite3.PARSE_DECLTYPES,
            timeout=15,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def scalar(sql, args=()):
    row = get_db().execute(sql, args).fetchone()
    return row[0] if row else None


def execute(sql, args=(), commit=True):
    conn = get_db()
    cur = conn.execute(sql, args)
    if commit:
        conn.commit()
    return cur.lastrowid


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return datetime.now().strftime("%Y-%m-%d")


def init_db():
    os.makedirs(os.path.dirname(current_app.config["DATABASE"]), exist_ok=True)
    conn = get_db()
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT INTO meta(chave, valor) VALUES('schema_version', ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
