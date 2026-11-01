"""Cadastro de abrigos / postos de transmissão."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..auth import audit, login_required, requer
from ..db import execute, now, query, today
from ..dominio import TIPOS_ABRIGO, SITUACAO_ABRIGO
from ..util import f, f_float, f_int, csv_response

bp = Blueprint("abrigos", __name__, url_prefix="/abrigos")

CAMPOS = ["nome", "codigo", "tipo", "regiao", "cidade", "endereco", "latitude", "longitude",
          "prioridade", "uc_energia", "contato", "acesso", "observacoes", "situacao"]


def _ler_form():
    d = {c: f(c) for c in CAMPOS}
    d["latitude"] = f_float("latitude")
    d["longitude"] = f_float("longitude")
    d["prioridade"] = f_int("prioridade", 99)
    if d["tipo"] not in TIPOS_ABRIGO:
        d["tipo"] = "Abrigo"
    if d["situacao"] not in SITUACAO_ABRIGO:
        d["situacao"] = "operando"
    return d


def _get(aid):
    a = query("SELECT * FROM abrigos WHERE id=?", (aid,), one=True)
    if a is None:
        abort(404)
    return a


@bp.route("/")
@login_required
def lista():
    q = request.args.get("q", "").strip()
    sql = """SELECT a.*,
               (SELECT COUNT(*) FROM equipamentos e WHERE e.abrigo_id=a.id) AS n_equip,
               (SELECT COUNT(*) FROM ordens o WHERE o.abrigo_id=a.id AND o.status IN ('aberta','andamento','aguardando')) AS n_os,
               (SELECT MAX(o.prioridade='critica') FROM ordens o WHERE o.abrigo_id=a.id AND o.status IN ('aberta','andamento','aguardando')) AS tem_critica
             FROM abrigos a"""
    args = ()
    if q:
        sql += " WHERE a.nome LIKE ? OR a.cidade LIKE ? OR a.codigo LIKE ? OR a.regiao LIKE ?"
        args = (f"%{q}%",) * 4
    sql += " ORDER BY a.prioridade, a.nome"
    abrigos = query(sql, args)
    if request.args.get("formato") == "csv":
        return csv_response("abrigos", ["Prioridade", "Nome", "Código", "Tipo", "Situação", "Região", "Cidade",
                                        "Endereço", "Latitude", "Longitude", "UC energia", "Equipamentos", "OS abertas"],
                            [(a["prioridade"], a["nome"], a["codigo"], a["tipo"], SITUACAO_ABRIGO.get(a["situacao"]),
                              a["regiao"], a["cidade"], a["endereco"], a["latitude"], a["longitude"], a["uc_energia"],
                              a["n_equip"], a["n_os"]) for a in abrigos])
    return render_template("abrigos/lista.html", abrigos=abrigos, q=q)


@bp.route("/novo", methods=["GET", "POST"])
@requer("cadastros.editar")
def novo():
    if request.method == "POST":
        d = _ler_form()
        if not d["nome"]:
            flash("Informe o nome do abrigo.", "erro")
        else:
            cols = ", ".join(d)
            aid = execute(f"INSERT INTO abrigos({cols}) VALUES({','.join('?' * len(d))})", tuple(d.values()))
            audit("criar", "abrigos", aid, d["nome"])
            flash("Abrigo cadastrado.", "ok")
            return redirect(url_for("abrigos.detalhe", aid=aid))
        return render_template("abrigos/form.html", a=d)
    return render_template("abrigos/form.html", a={"tipo": "Abrigo", "situacao": "operando", "prioridade": 99})


@bp.route("/<int:aid>")
@login_required
def detalhe(aid):
    a = _get(aid)
    equipamentos = query("SELECT * FROM equipamentos WHERE abrigo_id=? ORDER BY categoria, nome", (aid,))
    ordens = query("""SELECT o.*, u.nome AS executor FROM ordens o LEFT JOIN users u ON u.id=o.executor_id
                      WHERE o.abrigo_id=? ORDER BY o.status IN ('concluida','cancelada'), o.id DESC LIMIT 30""", (aid,))
    planos = query("SELECT * FROM planos WHERE abrigo_id=? AND ativo=1 ORDER BY proxima_data", (aid,))
    docs = query("SELECT * FROM documentos WHERE abrigo_id=? ORDER BY id DESC LIMIT 20", (aid,))
    estoque = query("SELECT * FROM estoque_itens WHERE abrigo_id=? ORDER BY nome", (aid,))
    return render_template("abrigos/detalhe.html", a=a, equipamentos=equipamentos, ordens=ordens,
                           planos=planos, docs=docs, estoque=estoque, hoje=today())


@bp.route("/<int:aid>/editar", methods=["GET", "POST"])
@requer("cadastros.editar")
def editar(aid):
    a = _get(aid)
    if request.method == "POST":
        d = _ler_form()
        if not d["nome"]:
            flash("Informe o nome do abrigo.", "erro")
            return render_template("abrigos/form.html", a={**d, "id": aid})
        d["updated_at"] = now()
        execute(f"UPDATE abrigos SET {', '.join(k + '=?' for k in d)} WHERE id=?", (*d.values(), aid))
        audit("editar", "abrigos", aid, d["nome"])
        flash("Abrigo atualizado.", "ok")
        return redirect(url_for("abrigos.detalhe", aid=aid))
    return render_template("abrigos/form.html", a=a)


@bp.route("/<int:aid>/excluir", methods=["POST"])
@requer("excluir")
def excluir(aid):
    a = _get(aid)
    execute("DELETE FROM abrigos WHERE id=?", (aid,))
    audit("excluir", "abrigos", aid, a["nome"])
    flash(f"Abrigo {a['nome']} excluído. Equipamentos e OS foram mantidos sem vínculo.", "ok")
    return redirect(url_for("abrigos.lista"))
