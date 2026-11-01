"""Ordens de Serviço (programadas e demandas não programadas)."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import servicos
from ..auth import audit, login_required, pode, pode_editar_os, requer
from ..db import execute, now, query, scalar, today
from ..dominio import CATEGORIAS_CUSTO, ORIGENS_OS, PRIORIDADES, STATUS_OS, TIPOS_OS
from ..util import Paginacao, csv_response, f, f_float, f_int, pagina_atual
from .documentos import salvar_upload

bp = Blueprint("ordens", __name__, url_prefix="/os")

ABERTOS_SQL = "('aberta','andamento','aguardando')"


def _get(oid):
    o = query("""SELECT o.*, a.nome AS abrigo, e.nome AS equipamento, e.categoria AS equip_cat,
                        u.nome AS executor, c.nome AS criador, p.titulo AS plano
                 FROM ordens o
                 LEFT JOIN abrigos a ON a.id=o.abrigo_id
                 LEFT JOIN equipamentos e ON e.id=o.equipamento_id
                 LEFT JOIN users u ON u.id=o.executor_id
                 LEFT JOIN users c ON c.id=o.created_by
                 LEFT JOIN planos p ON p.id=o.plano_id
                 WHERE o.id=?""", (oid,), one=True)
    if o is None:
        abort(404)
    return o


def _opcoes():
    return {
        "abrigos": query("SELECT id, nome FROM abrigos ORDER BY prioridade, nome"),
        "equipamentos": query("""SELECT e.id, e.nome, e.abrigo_id, a.nome AS abrigo FROM equipamentos e
                                 LEFT JOIN abrigos a ON a.id=e.abrigo_id ORDER BY a.prioridade, e.nome"""),
        "usuarios": query("SELECT id, nome FROM users WHERE ativo=1 AND role!='leitura' ORDER BY nome"),
    }


def _filtros():
    return {k: request.args.get(k, "").strip() for k in
            ("q", "vista", "status", "tipo", "origem", "abrigo", "prioridade", "executor", "de", "ate")}


@bp.route("/")
@login_required
def lista():
    fl = _filtros()
    vista = fl["vista"] or ("abertas" if not any(v for k, v in fl.items() if k != "vista") else "todas")
    where, args = [], []
    if vista == "abertas":
        where.append(f"o.status IN {ABERTOS_SQL}")
    elif vista == "atrasadas":
        where.append(f"o.status IN {ABERTOS_SQL} AND o.previsto_para < ?")
        args.append(today())
    elif vista == "minhas":
        where.append(f"o.executor_id=? AND o.status IN {ABERTOS_SQL}")
        args.append(g.user["id"])
    elif vista == "concluidas":
        where.append("o.status='concluida'")
    if fl["q"]:
        where.append("(o.numero LIKE ? OR o.titulo LIKE ? OR o.descricao LIKE ? OR o.solicitante LIKE ?)")
        args += [f"%{fl['q']}%"] * 4
    for campo, col in (("status", "o.status"), ("tipo", "o.tipo"), ("origem", "o.origem"),
                       ("abrigo", "o.abrigo_id"), ("prioridade", "o.prioridade"), ("executor", "o.executor_id")):
        if fl[campo]:
            where.append(f"{col}=?")
            args.append(fl[campo])
    if fl["de"]:
        where.append("substr(o.created_at,1,10) >= ?")
        args.append(fl["de"])
    if fl["ate"]:
        where.append("substr(o.created_at,1,10) <= ?")
        args.append(fl["ate"])
    w = (" WHERE " + " AND ".join(where)) if where else ""
    base = f"""FROM ordens o LEFT JOIN abrigos a ON a.id=o.abrigo_id
               LEFT JOIN equipamentos e ON e.id=o.equipamento_id
               LEFT JOIN users u ON u.id=o.executor_id{w}"""
    ordem = """ ORDER BY CASE WHEN o.status IN ('concluida','cancelada') THEN 1 ELSE 0 END,
               CASE o.prioridade WHEN 'critica' THEN 0 WHEN 'alta' THEN 1 WHEN 'media' THEN 2 ELSE 3 END,
               o.id DESC"""
    sel = "SELECT o.*, a.nome AS abrigo, e.nome AS equipamento, u.nome AS executor "
    if request.args.get("formato") == "csv":
        rows = query(sel + base + ordem, args)
        custos = {r["ordem_id"]: r["t"] for r in query("SELECT ordem_id, SUM(valor) t FROM os_custos GROUP BY ordem_id")}
        return csv_response("ordens-servico",
                            ["Número", "Tipo", "Origem", "Status", "Prioridade", "Título", "Abrigo", "Equipamento",
                             "Solicitante", "Executor", "Previsto", "Aberta em", "Iniciada em", "Concluída em",
                             "Horas", "Custo (R$)"],
                            [(r["numero"], TIPOS_OS.get(r["tipo"]), ORIGENS_OS.get(r["origem"]), STATUS_OS.get(r["status"]),
                              PRIORIDADES.get(r["prioridade"]), r["titulo"], r["abrigo"], r["equipamento"],
                              r["solicitante"], r["executor"], r["previsto_para"], r["created_at"], r["iniciado_em"],
                              r["concluido_em"], r["horas_trabalhadas"],
                              f"{custos.get(r['id'], 0):.2f}".replace(".", ",")) for r in rows])
    total = scalar("SELECT COUNT(*) " + base, args)
    pag = Paginacao(total, pagina_atual(), 25)
    rows = query(sel + base + ordem + " LIMIT ? OFFSET ?", (*args, pag.por_pagina, pag.offset))
    contagem = {
        "abertas": scalar(f"SELECT COUNT(*) FROM ordens WHERE status IN {ABERTOS_SQL}"),
        "atrasadas": scalar(f"SELECT COUNT(*) FROM ordens WHERE status IN {ABERTOS_SQL} AND previsto_para < ?", (today(),)),
        "minhas": scalar(f"SELECT COUNT(*) FROM ordens WHERE executor_id=? AND status IN {ABERTOS_SQL}", (g.user["id"],)),
    }
    return render_template("ordens/lista.html", ordens=rows, pag=pag, fl=fl, vista=vista,
                           contagem=contagem, hoje=today(), **_opcoes())


def _ler_form(restrito=False):
    d = {
        "tipo": f("tipo") if f("tipo") in TIPOS_OS else "corretiva",
        "origem": f("origem") if f("origem") in ORIGENS_OS else "programada",
        "prioridade": f("prioridade") if f("prioridade") in PRIORIDADES else "media",
        "titulo": f("titulo"),
        "descricao": f("descricao"),
        "abrigo_id": f_int("abrigo_id"),
        "equipamento_id": f_int("equipamento_id"),
        "solicitante": f("solicitante"),
        "solicitante_contato": f("solicitante_contato"),
        "executor_id": f_int("executor_id"),
        "equipe": f("equipe"),
        "previsto_para": f("previsto_para"),
        "checklist": f("checklist"),
    }
    if restrito:
        d["origem"] = "nao_programada"
        d["executor_id"] = g.user["id"]
    return d


@bp.route("/nova", methods=["GET", "POST"])
@login_required
def nova():
    completo = pode("os.criar")
    if not completo and not pode("os.criar_nao_programada"):
        abort(403)
    if request.method == "POST":
        d = _ler_form(restrito=not completo)
        if not d["titulo"]:
            flash("Informe o título da OS.", "erro")
            return render_template("ordens/form.html", o=d, completo=completo, **_opcoes())
        if f("ja_concluida") == "1":
            d["status"] = "concluida"
            d["relatorio"] = f("relatorio")
            d["horas_trabalhadas"] = f_float("horas_trabalhadas")
            d["iniciado_em"] = (f("iniciado_em") or "").replace("T", " ") or None
            d["concluido_em"] = (f("concluido_em") or "").replace("T", " ") or None
            if d["iniciado_em"] and len(d["iniciado_em"]) == 16:
                d["iniciado_em"] += ":00"
            if d["concluido_em"] and len(d["concluido_em"]) == 16:
                d["concluido_em"] += ":00"
        oid, numero = servicos.criar_os(d, user_id=g.user["id"])
        audit("criar", "ordens", oid, f"{numero} {d['titulo']}")
        flash(f"{numero} registrada.", "ok")
        return redirect(url_for("ordens.detalhe", oid=oid))
    o = {
        "tipo": request.args.get("tipo", "corretiva"),
        "origem": "programada" if completo else "nao_programada",
        "prioridade": "media",
        "abrigo_id": request.args.get("abrigo", type=int),
        "equipamento_id": request.args.get("equipamento", type=int),
        "executor_id": None if completo else g.user["id"],
    }
    if o["equipamento_id"] and not o["abrigo_id"]:
        o["abrigo_id"] = scalar("SELECT abrigo_id FROM equipamentos WHERE id=?", (o["equipamento_id"],))
    return render_template("ordens/form.html", o=o, completo=completo, **_opcoes())


@bp.route("/<int:oid>")
@login_required
def detalhe(oid):
    o = _get(oid)
    eventos = query("""SELECT e.*, u.nome AS usuario FROM os_eventos e LEFT JOIN users u ON u.id=e.user_id
                       WHERE e.ordem_id=? ORDER BY e.id DESC""", (oid,))
    custos = query("SELECT * FROM os_custos WHERE ordem_id=? ORDER BY id", (oid,))
    pecas = query("""SELECT m.*, i.nome, i.unidade, i.codigo, i.custo_unitario FROM estoque_mov m
                     JOIN estoque_itens i ON i.id=m.item_id WHERE m.ordem_id=? ORDER BY m.id""", (oid,))
    docs = query("SELECT * FROM documentos WHERE ordem_id=? ORDER BY id DESC", (oid,))
    itens = query("SELECT id, nome, codigo, quantidade, unidade FROM estoque_itens WHERE quantidade>0 ORDER BY nome")
    total_custos = sum(c["valor"] for c in custos)
    total_pecas = sum(p["quantidade"] * (p["custo_unitario"] or 0) for p in pecas if p["tipo"] == "saida")
    return render_template("ordens/detalhe.html", o=o, eventos=eventos, custos=custos, pecas=pecas, docs=docs,
                           itens=itens, total_custos=total_custos, total_pecas=total_pecas,
                           editavel=pode_editar_os(o), hoje=today())


@bp.route("/<int:oid>/editar", methods=["GET", "POST"])
@login_required
def editar(oid):
    o = _get(oid)
    if not pode_editar_os(o):
        abort(403)
    completo = pode("os.editar_todas")
    if request.method == "POST":
        d = _ler_form()
        if not completo:  # técnico não troca executor nem origem
            d["executor_id"] = o["executor_id"]
            d["origem"] = o["origem"]
        if not d["titulo"]:
            flash("Informe o título da OS.", "erro")
            return render_template("ordens/form.html", o={**d, "id": oid, "numero": o["numero"]},
                                   completo=completo, **_opcoes())
        d["updated_at"] = now()
        if o["status"] == "concluida":
            d["relatorio"] = f("relatorio")
            d["horas_trabalhadas"] = f_float("horas_trabalhadas")
        execute(f"UPDATE ordens SET {', '.join(k + '=?' for k in d)} WHERE id=?", (*d.values(), oid))
        if d["executor_id"] != o["executor_id"]:
            nome = scalar("SELECT nome FROM users WHERE id=?", (d["executor_id"],)) if d["executor_id"] else "ninguém"
            servicos.evento(oid, g.user["id"], "edicao", f"Executor alterado para {nome}")
        servicos.evento(oid, g.user["id"], "edicao", "Dados da OS editados")
        audit("editar", "ordens", oid, o["numero"])
        flash("OS atualizada.", "ok")
        return redirect(url_for("ordens.detalhe", oid=oid))
    return render_template("ordens/form.html", o=o, completo=completo, **_opcoes())


@bp.route("/<int:oid>/status", methods=["POST"])
@login_required
def status(oid):
    o = _get(oid)
    if not pode_editar_os(o):
        abort(403)
    novo = f("status")
    if novo not in STATUS_OS:
        abort(400)
    relatorio = f("relatorio")
    horas = f_float("horas_trabalhadas")
    if novo == "concluida" and not (relatorio or o["relatorio"]):
        flash("Para concluir, descreva o serviço executado no relatório final.", "erro")
        return redirect(url_for("ordens.detalhe", oid=oid) + "#concluir")
    servicos.mudar_status(o, novo, g.user["id"], relatorio=relatorio, horas=horas)
    if f("comentario"):
        servicos.evento(oid, g.user["id"], "comentario", f("comentario"))
    audit("status", "ordens", oid, f"{o['numero']} → {novo}")
    flash(f"{o['numero']}: {STATUS_OS[novo]}.", "ok")
    return redirect(url_for("ordens.detalhe", oid=oid))


@bp.route("/<int:oid>/comentario", methods=["POST"])
@login_required
def comentario(oid):
    _get(oid)
    if g.user["role"] == "leitura":
        abort(403)
    texto = f("texto")
    if texto:
        servicos.evento(oid, g.user["id"], "comentario", texto)
    return redirect(url_for("ordens.detalhe", oid=oid) + "#historico")


@bp.route("/<int:oid>/custo", methods=["POST"])
@login_required
def custo(oid):
    o = _get(oid)
    if not pode_editar_os(o):
        abort(403)
    desc, valor = f("descricao"), f_float("valor")
    cat = f("categoria") if f("categoria") in CATEGORIAS_CUSTO else "outro"
    if not desc or valor is None:
        flash("Informe descrição e valor do custo.", "erro")
    else:
        execute("INSERT INTO os_custos(ordem_id, categoria, descricao, valor, nota_fiscal) VALUES(?,?,?,?,?)",
                (oid, cat, desc, valor, f("nota_fiscal")))
        servicos.evento(oid, g.user["id"], "custo", f"Custo lançado: {desc} — R$ {valor:,.2f}"
                        .replace(",", "X").replace(".", ",").replace("X", "."))
        audit("custo", "ordens", oid, f"{desc} {valor}")
    return redirect(url_for("ordens.detalhe", oid=oid) + "#custos")


@bp.route("/<int:oid>/custo/<int:cid>/excluir", methods=["POST"])
@login_required
def custo_excluir(oid, cid):
    o = _get(oid)
    if not pode_editar_os(o):
        abort(403)
    c = query("SELECT * FROM os_custos WHERE id=? AND ordem_id=?", (cid, oid), one=True)
    if c:
        execute("DELETE FROM os_custos WHERE id=?", (cid,))
        servicos.evento(oid, g.user["id"], "custo", f"Custo removido: {c['descricao']}")
    return redirect(url_for("ordens.detalhe", oid=oid) + "#custos")


@bp.route("/<int:oid>/peca", methods=["POST"])
@login_required
def peca(oid):
    o = _get(oid)
    if not pode_editar_os(o) or not pode("estoque.movimentar"):
        abort(403)
    item_id, qtd = f_int("item_id"), f_float("quantidade")
    if not item_id or not qtd or qtd <= 0:
        flash("Selecione o item e a quantidade.", "erro")
    else:
        try:
            servicos.movimentar_estoque(item_id, "saida", qtd, motivo=f"Aplicado na {o['numero']}",
                                        ordem_id=oid, user_id=g.user["id"])
            nome = scalar("SELECT nome FROM estoque_itens WHERE id=?", (item_id,))
            servicos.evento(oid, g.user["id"], "peca", f"Baixa de estoque: {qtd:g} × {nome}")
            audit("estoque_saida", "estoque_itens", item_id, f"{qtd} na {o['numero']}")
        except (servicos.EstoqueInsuficiente, ValueError) as exc:
            flash(str(exc), "erro")
    return redirect(url_for("ordens.detalhe", oid=oid) + "#pecas")


@bp.route("/<int:oid>/anexo", methods=["POST"])
@login_required
def anexo(oid):
    o = _get(oid)
    if not pode("docs.enviar"):
        abort(403)
    arq = request.files.get("arquivo")
    if not arq or not arq.filename:
        flash("Selecione um arquivo.", "erro")
    else:
        try:
            did = salvar_upload(arq, titulo=f("titulo") or arq.filename, categoria=f("categoria") or "foto",
                                ordem_id=oid, abrigo_id=o["abrigo_id"], equipamento_id=o["equipamento_id"])
            servicos.evento(oid, g.user["id"], "anexo", f"Anexo enviado: {f('titulo') or arq.filename}")
            audit("upload", "documentos", did, o["numero"])
        except ValueError as exc:
            flash(str(exc), "erro")
    return redirect(url_for("ordens.detalhe", oid=oid) + "#anexos")


@bp.route("/<int:oid>/imprimir")
@login_required
def imprimir(oid):
    o = _get(oid)
    custos = query("SELECT * FROM os_custos WHERE ordem_id=? ORDER BY id", (oid,))
    pecas = query("""SELECT m.*, i.nome, i.unidade, i.codigo FROM estoque_mov m
                     JOIN estoque_itens i ON i.id=m.item_id WHERE m.ordem_id=? ORDER BY m.id""", (oid,))
    eventos = query("""SELECT e.*, u.nome AS usuario FROM os_eventos e LEFT JOIN users u ON u.id=e.user_id
                       WHERE e.ordem_id=? AND e.tipo='comentario' ORDER BY e.id""", (oid,))
    return render_template("ordens/imprimir.html", o=o, custos=custos, pecas=pecas, eventos=eventos,
                           total_custos=sum(c["valor"] for c in custos))


@bp.route("/<int:oid>/excluir", methods=["POST"])
@requer("excluir")
def excluir(oid):
    o = _get(oid)
    execute("DELETE FROM ordens WHERE id=?", (oid,))
    audit("excluir", "ordens", oid, f"{o['numero']} {o['titulo']}")
    flash(f"{o['numero']} excluída.", "ok")
    return redirect(url_for("ordens.lista"))
