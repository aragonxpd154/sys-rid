"""Relatórios gerenciais e indicadores."""
from datetime import datetime, timedelta

from flask import Blueprint, render_template, request

from ..auth import login_required
from ..db import query, scalar
from ..dominio import TIPOS_OS
from ..util import csv_response

bp = Blueprint("relatorios", __name__, url_prefix="/relatorios")


def _periodo():
    hoje = datetime.now()
    de = request.args.get("de") or (hoje - timedelta(days=90)).strftime("%Y-%m-%d")
    ate = request.args.get("ate") or hoje.strftime("%Y-%m-%d")
    return de, ate


@bp.route("/")
@login_required
def index():
    de, ate = _periodo()
    abrigo = request.args.get("abrigo", "").strip()
    filtro, args = "substr(o.created_at,1,10) BETWEEN ? AND ?", [de, ate]
    if abrigo:
        filtro += " AND o.abrigo_id=?"
        args.append(abrigo)

    def sc(extra="", extra_args=()):
        return scalar(f"SELECT COUNT(*) FROM ordens o WHERE {filtro}{extra}", (*args, *extra_args))

    k = {
        "total": sc(),
        "concluidas": sc(" AND o.status='concluida'"),
        "abertas": sc(" AND o.status IN ('aberta','andamento','aguardando')"),
        "canceladas": sc(" AND o.status='cancelada'"),
        "nao_programadas": sc(" AND o.origem='nao_programada'"),
        "horas": scalar(f"SELECT SUM(horas_trabalhadas) FROM ordens o WHERE {filtro}", args) or 0,
        "mttr": scalar(f"""SELECT AVG((julianday(o.concluido_em)-julianday(o.created_at))*24) FROM ordens o
                           WHERE {filtro} AND o.tipo='corretiva' AND o.status='concluida'""", args),
        "custo": scalar(f"SELECT SUM(c.valor) FROM os_custos c JOIN ordens o ON o.id=c.ordem_id WHERE {filtro}", args) or 0,
        "pecas": scalar(f"""SELECT SUM(m.quantidade*COALESCE(i.custo_unitario,0)) FROM estoque_mov m
                            JOIN estoque_itens i ON i.id=m.item_id JOIN ordens o ON o.id=m.ordem_id
                            WHERE m.tipo='saida' AND {filtro}""", args) or 0,
    }
    prev_total = sc(" AND o.tipo='preventiva' AND o.status='concluida' AND o.previsto_para IS NOT NULL")
    prev_prazo = sc(" AND o.tipo='preventiva' AND o.status='concluida' AND o.previsto_para IS NOT NULL "
                    "AND substr(o.concluido_em,1,10) <= o.previsto_para")
    k["prev_prazo_pct"] = (prev_prazo / prev_total * 100) if prev_total else None
    k["taxa_conclusao"] = (k["concluidas"] / k["total"] * 100) if k["total"] else None

    por_tipo = {r["tipo"]: r["n"] for r in query(
        f"SELECT o.tipo, COUNT(*) n FROM ordens o WHERE {filtro} GROUP BY o.tipo", args)}

    por_abrigo = query(f"""
        SELECT a.id, COALESCE(a.nome,'(sem abrigo)') AS nome,
               COUNT(o.id) AS total,
               SUM(o.tipo='corretiva') AS corretivas,
               SUM(o.tipo='preventiva') AS preventivas,
               SUM(o.tipo NOT IN ('corretiva','preventiva')) AS outras,
               SUM(o.status IN ('aberta','andamento','aguardando')) AS abertas,
               ROUND(SUM(COALESCE(o.horas_trabalhadas,0)),1) AS horas,
               (SELECT SUM(c.valor) FROM os_custos c JOIN ordens o2 ON o2.id=c.ordem_id
                 WHERE o2.abrigo_id IS a.id AND substr(o2.created_at,1,10) BETWEEN ? AND ?) AS custo
        FROM ordens o LEFT JOIN abrigos a ON a.id=o.abrigo_id
        WHERE {filtro} GROUP BY a.id ORDER BY total DESC""", (de, ate, *args))

    top_equip = query(f"""SELECT e.id, e.nome, a.nome AS abrigo, COUNT(*) AS n FROM ordens o
                          JOIN equipamentos e ON e.id=o.equipamento_id LEFT JOIN abrigos a ON a.id=e.abrigo_id
                          WHERE {filtro} AND o.tipo='corretiva' GROUP BY e.id ORDER BY n DESC LIMIT 8""", args)
    por_executor = query(f"""SELECT u.nome, COUNT(*) AS total, SUM(o.status='concluida') AS concluidas,
                                    ROUND(SUM(COALESCE(o.horas_trabalhadas,0)),1) AS horas
                             FROM ordens o JOIN users u ON u.id=o.executor_id
                             WHERE {filtro} GROUP BY u.id ORDER BY concluidas DESC""", args)

    if request.args.get("formato") == "csv":
        return csv_response(f"relatorio-{de}-a-{ate}",
                            ["Abrigo", "Total OS", "Corretivas", "Preventivas", "Outras", "Em aberto", "Horas", "Custo (R$)"],
                            [(r["nome"], r["total"], r["corretivas"], r["preventivas"], r["outras"], r["abertas"],
                              str(r["horas"]).replace(".", ","), f"{(r['custo'] or 0):.2f}".replace(".", ","))
                             for r in por_abrigo])

    grafico = {
        "labels": [r["nome"] for r in por_abrigo[:10]],
        "corretivas": [r["corretivas"] or 0 for r in por_abrigo[:10]],
        "preventivas": [r["preventivas"] or 0 for r in por_abrigo[:10]],
        "outras": [r["outras"] or 0 for r in por_abrigo[:10]],
    }
    abrigos = query("SELECT id, nome FROM abrigos ORDER BY prioridade, nome")
    return render_template("relatorios/index.html", k=k, de=de, ate=ate, abrigo=abrigo, abrigos=abrigos,
                           por_tipo=por_tipo, por_abrigo=por_abrigo, top_equip=top_equip,
                           por_executor=por_executor, grafico=grafico, TIPOS=TIPOS_OS,
                           gerado=datetime.now().strftime("%d/%m/%Y %H:%M"))
