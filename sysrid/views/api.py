"""API REST v1 — integração com Painel Tx, Zabbix e scripts.

Autenticação: cabeçalho ``Authorization: Bearer <token>`` (tokens criados em Admin › API).
O token herda as permissões do usuário ao qual pertence.
"""
import functools
import hashlib

from flask import Blueprint, g, jsonify, request

from .. import __version__, servicos
from ..auth import pode
from ..db import execute, now, query
from ..dominio import ORIGENS_OS, PRIORIDADES, STATUS_OS, TIPOS_OS

bp = Blueprint("api", __name__, url_prefix="/api/v1")


def _erro(msg, codigo):
    return jsonify(erro=msg), codigo


def token_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        cab = request.headers.get("Authorization", "")
        if not cab.startswith("Bearer "):
            return _erro("Token ausente. Use Authorization: Bearer <token>.", 401)
        h = hashlib.sha256(cab[7:].strip().encode()).hexdigest()
        t = query("""SELECT t.id AS tid, u.* FROM api_tokens t JOIN users u ON u.id=t.user_id
                     WHERE t.token_hash=? AND u.ativo=1""", (h,), one=True)
        if t is None:
            return _erro("Token inválido.", 401)
        execute("UPDATE api_tokens SET ultimo_uso=? WHERE id=?", (now(), t["tid"]))
        g.user = t
        return view(*args, **kwargs)
    return wrapped


@bp.route("/status")
@token_required
def status():
    return jsonify(sistema="SYS-RID", versao=__version__, usuario=g.user["username"], papel=g.user["role"])


@bp.route("/abrigos")
@token_required
def abrigos():
    rows = query("""SELECT a.id, a.nome, a.codigo, a.tipo, a.cidade, a.latitude, a.longitude, a.situacao, a.prioridade,
                      (SELECT COUNT(*) FROM ordens o WHERE o.abrigo_id=a.id
                        AND o.status IN ('aberta','andamento','aguardando')) AS os_abertas
                    FROM abrigos a ORDER BY a.prioridade, a.nome""")
    return jsonify([dict(r) for r in rows])


@bp.route("/equipamentos")
@token_required
def equipamentos():
    args, where = [], ""
    if request.args.get("abrigo"):
        where, args = " WHERE e.abrigo_id=?", [request.args["abrigo"]]
    rows = query(f"""SELECT e.id, e.nome, e.categoria, e.fabricante, e.modelo, e.numero_serie, e.patrimonio,
                            e.firmware, e.canal, e.frequencia, e.potencia, e.ip, e.status, e.abrigo_id,
                            a.nome AS abrigo
                     FROM equipamentos e LEFT JOIN abrigos a ON a.id=e.abrigo_id{where}
                     ORDER BY a.prioridade, e.nome""", args)
    return jsonify([dict(r) for r in rows])


@bp.route("/os")
@token_required
def ordens():
    where, args = [], []
    st = request.args.get("status")
    if st == "abertas":
        where.append("o.status IN ('aberta','andamento','aguardando')")
    elif st in STATUS_OS:
        where.append("o.status=?")
        args.append(st)
    if request.args.get("abrigo"):
        where.append("o.abrigo_id=?")
        args.append(request.args["abrigo"])
    w = (" WHERE " + " AND ".join(where)) if where else ""
    limite = min(int(request.args.get("limite", 100)), 500)
    rows = query(f"""SELECT o.id, o.numero, o.tipo, o.origem, o.status, o.prioridade, o.titulo, o.descricao,
                            o.abrigo_id, a.nome AS abrigo, o.equipamento_id, e.nome AS equipamento,
                            o.previsto_para, o.created_at, o.concluido_em
                     FROM ordens o LEFT JOIN abrigos a ON a.id=o.abrigo_id
                     LEFT JOIN equipamentos e ON e.id=o.equipamento_id{w}
                     ORDER BY o.id DESC LIMIT ?""", (*args, limite))
    return jsonify([dict(r) for r in rows])


@bp.route("/os", methods=["POST"])
@token_required
def criar_os():
    """Abre uma OS — ex.: Painel Tx abrindo corretiva a partir de um alarme."""
    if not (pode("os.criar") or pode("os.criar_nao_programada")):
        return _erro("Sem permissão para abrir OS.", 403)
    d = request.get_json(silent=True) or {}
    if not d.get("titulo"):
        return _erro("Campo 'titulo' é obrigatório.", 400)
    abrigo_id = d.get("abrigo_id")
    if not abrigo_id and d.get("abrigo"):
        a = query("SELECT id FROM abrigos WHERE nome=? COLLATE NOCASE OR codigo=? COLLATE NOCASE",
                  (d["abrigo"], d["abrigo"]), one=True)
        abrigo_id = a["id"] if a else None
    dados = {
        "titulo": str(d["titulo"])[:200],
        "descricao": d.get("descricao"),
        "tipo": d.get("tipo") if d.get("tipo") in TIPOS_OS else "corretiva",
        "origem": d.get("origem") if d.get("origem") in ORIGENS_OS else "nao_programada",
        "prioridade": d.get("prioridade") if d.get("prioridade") in PRIORIDADES else "media",
        "abrigo_id": abrigo_id,
        "equipamento_id": d.get("equipamento_id"),
        "solicitante": d.get("solicitante") or f"API ({g.user['nome']})",
        "previsto_para": d.get("previsto_para"),
    }
    oid, numero = servicos.criar_os(dados, user_id=g.user["id"])
    return jsonify(id=oid, numero=numero), 201
