"""Cadastro de equipamentos (ativos)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..auth import audit, login_required, requer
from ..db import execute, now, query, scalar
from ..dominio import CATEGORIAS_EQUIP, STATUS_EQUIP
from ..util import Paginacao, csv_response, f, f_int, pagina_atual

bp = Blueprint("equipamentos", __name__, url_prefix="/equipamentos")

CAMPOS = ["abrigo_id", "nome", "categoria", "fabricante", "modelo", "numero_serie", "patrimonio",
          "firmware", "canal", "frequencia", "potencia", "ip", "status", "data_instalacao",
          "garantia_ate", "observacoes"]


def _ler_form():
    d = {c: f(c) for c in CAMPOS}
    d["abrigo_id"] = f_int("abrigo_id")
    if d["categoria"] not in CATEGORIAS_EQUIP:
        d["categoria"] = "OUT"
    if d["status"] not in STATUS_EQUIP:
        d["status"] = "operando"
    return d


def _get(eid):
    e = query("""SELECT e.*, a.nome AS abrigo FROM equipamentos e
                 LEFT JOIN abrigos a ON a.id=e.abrigo_id WHERE e.id=?""", (eid,), one=True)
    if e is None:
        abort(404)
    return e


def _abrigos():
    return query("SELECT id, nome FROM abrigos ORDER BY prioridade, nome")


@bp.route("/")
@login_required
def lista():
    filtros = {k: request.args.get(k, "").strip() for k in ("q", "abrigo", "categoria", "status")}
    where, args = [], []
    if filtros["q"]:
        where.append("(e.nome LIKE ? OR e.modelo LIKE ? OR e.fabricante LIKE ? OR e.numero_serie LIKE ? "
                     "OR e.patrimonio LIKE ? OR e.ip LIKE ? OR e.canal LIKE ?)")
        args += [f"%{filtros['q']}%"] * 7
    if filtros["abrigo"]:
        where.append("e.abrigo_id=?")
        args.append(filtros["abrigo"])
    if filtros["categoria"]:
        where.append("e.categoria=?")
        args.append(filtros["categoria"])
    if filtros["status"]:
        where.append("e.status=?")
        args.append(filtros["status"])
    w = (" WHERE " + " AND ".join(where)) if where else ""
    base = f"FROM equipamentos e LEFT JOIN abrigos a ON a.id=e.abrigo_id{w}"
    ordem = " ORDER BY a.prioridade, a.nome, e.categoria, e.nome"
    if request.args.get("formato") == "csv":
        rows = query(f"SELECT e.*, a.nome AS abrigo {base}{ordem}", args)
        return csv_response("equipamentos",
                            ["Abrigo", "Nome", "Categoria", "Fabricante", "Modelo", "Nº série", "Patrimônio",
                             "Firmware", "Canal", "Frequência", "Potência", "IP", "Status", "Instalação", "Garantia"],
                            [(r["abrigo"], r["nome"], CATEGORIAS_EQUIP.get(r["categoria"]), r["fabricante"], r["modelo"],
                              r["numero_serie"], r["patrimonio"], r["firmware"], r["canal"], r["frequencia"],
                              r["potencia"], r["ip"], STATUS_EQUIP.get(r["status"]), r["data_instalacao"],
                              r["garantia_ate"]) for r in rows])
    total = scalar(f"SELECT COUNT(*) {base}", args)
    pag = Paginacao(total, pagina_atual(), 30)
    rows = query(f"SELECT e.*, a.nome AS abrigo {base}{ordem} LIMIT ? OFFSET ?", (*args, pag.por_pagina, pag.offset))
    return render_template("equipamentos/lista.html", equipamentos=rows, pag=pag, filtros=filtros,
                           abrigos=_abrigos())


@bp.route("/novo", methods=["GET", "POST"])
@requer("cadastros.editar")
def novo():
    if request.method == "POST":
        d = _ler_form()
        if not d["nome"]:
            flash("Informe o nome do equipamento.", "erro")
            return render_template("equipamentos/form.html", e=d, abrigos=_abrigos())
        eid = execute(f"INSERT INTO equipamentos({', '.join(d)}) VALUES({','.join('?' * len(d))})", tuple(d.values()))
        audit("criar", "equipamentos", eid, d["nome"])
        flash("Equipamento cadastrado.", "ok")
        return redirect(url_for("equipamentos.detalhe", eid=eid))
    e = {"status": "operando", "categoria": "TX", "abrigo_id": request.args.get("abrigo", type=int)}
    return render_template("equipamentos/form.html", e=e, abrigos=_abrigos())


@bp.route("/<int:eid>")
@login_required
def detalhe(eid):
    e = _get(eid)
    ordens = query("""SELECT o.*, u.nome AS executor FROM ordens o LEFT JOIN users u ON u.id=o.executor_id
                      WHERE o.equipamento_id=? ORDER BY o.id DESC LIMIT 50""", (eid,))
    docs = query("SELECT * FROM documentos WHERE equipamento_id=? ORDER BY id DESC", (eid,))
    planos = query("SELECT * FROM planos WHERE equipamento_id=? ORDER BY proxima_data", (eid,))
    stats = {
        "corretivas": sum(1 for o in ordens if o["tipo"] == "corretiva"),
        "abertas": sum(1 for o in ordens if o["status"] in ("aberta", "andamento", "aguardando")),
        "custo": scalar("""SELECT SUM(c.valor) FROM os_custos c JOIN ordens o ON o.id=c.ordem_id
                           WHERE o.equipamento_id=?""", (eid,)) or 0,
    }
    return render_template("equipamentos/detalhe.html", e=e, ordens=ordens, docs=docs, planos=planos, stats=stats)


@bp.route("/<int:eid>/editar", methods=["GET", "POST"])
@requer("cadastros.editar")
def editar(eid):
    e = _get(eid)
    if request.method == "POST":
        d = _ler_form()
        if not d["nome"]:
            flash("Informe o nome do equipamento.", "erro")
            return render_template("equipamentos/form.html", e={**d, "id": eid}, abrigos=_abrigos())
        mudou_status = d["status"] != e["status"]
        d["updated_at"] = now()
        execute(f"UPDATE equipamentos SET {', '.join(k + '=?' for k in d)} WHERE id=?", (*d.values(), eid))
        audit("editar", "equipamentos", eid,
              d["nome"] + (f" (status {e['status']} → {d['status']})" if mudou_status else ""))
        flash("Equipamento atualizado.", "ok")
        return redirect(url_for("equipamentos.detalhe", eid=eid))
    return render_template("equipamentos/form.html", e=e, abrigos=_abrigos())


@bp.route("/<int:eid>/excluir", methods=["POST"])
@requer("excluir")
def excluir(eid):
    e = _get(eid)
    execute("DELETE FROM equipamentos WHERE id=?", (eid,))
    audit("excluir", "equipamentos", eid, e["nome"])
    flash(f"Equipamento {e['nome']} excluído.", "ok")
    return redirect(url_for("equipamentos.lista"))


@bp.route("/por-abrigo/<int:aid>")
@login_required
def por_abrigo(aid):
    """Lista JSON usada pelos formulários para filtrar equipamentos do abrigo."""
    rows = query("SELECT id, nome, categoria FROM equipamentos WHERE abrigo_id=? ORDER BY categoria, nome", (aid,))
    return {"itens": [dict(r) for r in rows]}
