"""Inventário: peças, sobressalentes, ferramentas e consumíveis."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import servicos
from ..auth import audit, login_required, requer
from ..db import execute, now, query, scalar
from ..dominio import CATEGORIAS_ESTOQUE
from ..util import Paginacao, csv_response, f, f_float, f_int, pagina_atual

bp = Blueprint("estoque", __name__, url_prefix="/estoque")


def _ler_form():
    d = {
        "codigo": f("codigo"),
        "nome": f("nome"),
        "categoria": f("categoria") if f("categoria") in CATEGORIAS_ESTOQUE else "peca",
        "unidade": f("unidade") or "un",
        "minimo": f_float("minimo") or 0,
        "local": f("local"),
        "abrigo_id": f_int("abrigo_id"),
        "custo_unitario": f_float("custo_unitario"),
        "observacoes": f("observacoes"),
    }
    return d


def _get(iid):
    i = query("SELECT i.*, a.nome AS abrigo FROM estoque_itens i LEFT JOIN abrigos a ON a.id=i.abrigo_id WHERE i.id=?",
              (iid,), one=True)
    if i is None:
        abort(404)
    return i


def _abrigos():
    return query("SELECT id, nome FROM abrigos ORDER BY prioridade, nome")


@bp.route("/")
@login_required
def lista():
    fl = {k: request.args.get(k, "").strip() for k in ("q", "categoria", "abrigo", "baixo")}
    where, args = [], []
    if fl["q"]:
        where.append("(i.nome LIKE ? OR i.codigo LIKE ? OR i.local LIKE ?)")
        args += [f"%{fl['q']}%"] * 3
    if fl["categoria"]:
        where.append("i.categoria=?")
        args.append(fl["categoria"])
    if fl["abrigo"]:
        where.append("i.abrigo_id=?")
        args.append(fl["abrigo"])
    if fl["baixo"]:
        where.append("i.minimo>0 AND i.quantidade<i.minimo")
    w = (" WHERE " + " AND ".join(where)) if where else ""
    base = f"FROM estoque_itens i LEFT JOIN abrigos a ON a.id=i.abrigo_id{w}"
    if request.args.get("formato") == "csv":
        rows = query("SELECT i.*, a.nome AS abrigo " + base + " ORDER BY i.nome", args)
        return csv_response("estoque", ["Código", "Item", "Categoria", "Quantidade", "Unidade", "Mínimo", "Local",
                                        "Abrigo", "Custo unitário", "Valor em estoque"],
                            [(r["codigo"], r["nome"], CATEGORIAS_ESTOQUE.get(r["categoria"]),
                              f"{r['quantidade']:g}".replace(".", ","), r["unidade"], f"{r['minimo']:g}".replace(".", ","),
                              r["local"], r["abrigo"], r["custo_unitario"],
                              round((r["custo_unitario"] or 0) * r["quantidade"], 2)) for r in rows])
    total = scalar("SELECT COUNT(*) " + base, args)
    pag = Paginacao(total, pagina_atual(), 30)
    itens = query("SELECT i.*, a.nome AS abrigo " + base +
                  " ORDER BY (i.minimo>0 AND i.quantidade<i.minimo) DESC, i.nome LIMIT ? OFFSET ?",
                  (*args, pag.por_pagina, pag.offset))
    resumo = {
        "itens": scalar("SELECT COUNT(*) FROM estoque_itens"),
        "baixo": scalar("SELECT COUNT(*) FROM estoque_itens WHERE minimo>0 AND quantidade<minimo"),
        "valor": scalar("SELECT SUM(quantidade*COALESCE(custo_unitario,0)) FROM estoque_itens") or 0,
        "mov30": scalar("SELECT COUNT(*) FROM estoque_mov WHERE created_at >= datetime('now','localtime','-30 days')"),
    }
    return render_template("estoque/lista.html", itens=itens, pag=pag, fl=fl, abrigos=_abrigos(), resumo=resumo)


@bp.route("/novo", methods=["GET", "POST"])
@requer("cadastros.editar")
def novo():
    if request.method == "POST":
        d = _ler_form()
        inicial = f_float("quantidade") or 0
        if not d["nome"]:
            flash("Informe o nome do item.", "erro")
            return render_template("estoque/form.html", i=d, abrigos=_abrigos())
        if d["codigo"] and scalar("SELECT 1 FROM estoque_itens WHERE codigo=?", (d["codigo"],)):
            flash("Já existe um item com esse código.", "erro")
            return render_template("estoque/form.html", i=d, abrigos=_abrigos())
        iid = execute(f"INSERT INTO estoque_itens({', '.join(d)}) VALUES({','.join('?' * len(d))})", tuple(d.values()))
        if inicial > 0:
            servicos.movimentar_estoque(iid, "entrada", inicial, "Saldo inicial", user_id=g.user["id"])
        audit("criar", "estoque_itens", iid, d["nome"])
        flash("Item cadastrado.", "ok")
        return redirect(url_for("estoque.detalhe", iid=iid))
    return render_template("estoque/form.html", i={"categoria": "peca", "unidade": "un", "minimo": 0},
                           abrigos=_abrigos())


@bp.route("/<int:iid>")
@login_required
def detalhe(iid):
    i = _get(iid)
    movs = query("""SELECT m.*, u.nome AS usuario, o.numero AS os_numero FROM estoque_mov m
                    LEFT JOIN users u ON u.id=m.user_id LEFT JOIN ordens o ON o.id=m.ordem_id
                    WHERE m.item_id=? ORDER BY m.id DESC LIMIT 100""", (iid,))
    return render_template("estoque/detalhe.html", i=i, movs=movs)


@bp.route("/<int:iid>/editar", methods=["GET", "POST"])
@requer("cadastros.editar")
def editar(iid):
    i = _get(iid)
    if request.method == "POST":
        d = _ler_form()
        if not d["nome"]:
            flash("Informe o nome do item.", "erro")
            return render_template("estoque/form.html", i={**d, "id": iid, "quantidade": i["quantidade"]},
                                   abrigos=_abrigos())
        d["updated_at"] = now()
        execute(f"UPDATE estoque_itens SET {', '.join(k + '=?' for k in d)} WHERE id=?", (*d.values(), iid))
        audit("editar", "estoque_itens", iid, d["nome"])
        flash("Item atualizado.", "ok")
        return redirect(url_for("estoque.detalhe", iid=iid))
    return render_template("estoque/form.html", i=i, abrigos=_abrigos())


@bp.route("/<int:iid>/movimentar", methods=["POST"])
@requer("estoque.movimentar")
def movimentar(iid):
    i = _get(iid)
    tipo = f("tipo")
    qtd = f_float("quantidade")
    if tipo not in ("entrada", "saida", "ajuste") or qtd is None:
        flash("Informe o tipo e a quantidade.", "erro")
    elif tipo == "ajuste" and g.user["role"] not in ("admin", "operador"):
        abort(403)
    else:
        try:
            saldo = servicos.movimentar_estoque(iid, tipo, qtd, f("motivo"), user_id=g.user["id"])
            audit(f"estoque_{tipo}", "estoque_itens", iid, f"{qtd} — {f('motivo') or ''}")
            flash(f"Movimentação registrada. Saldo atual: {saldo:g} {i['unidade']}.", "ok")
        except (servicos.EstoqueInsuficiente, ValueError) as exc:
            flash(str(exc), "erro")
    return redirect(url_for("estoque.detalhe", iid=iid))


@bp.route("/<int:iid>/excluir", methods=["POST"])
@requer("excluir")
def excluir(iid):
    i = _get(iid)
    execute("DELETE FROM estoque_itens WHERE id=?", (iid,))
    audit("excluir", "estoque_itens", iid, i["nome"])
    flash("Item excluído.", "ok")
    return redirect(url_for("estoque.lista"))
