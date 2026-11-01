"""Utilitários compartilhados pelas telas."""
import csv
import io
import math
from datetime import datetime

from flask import Response, request


def f(name, default=None):
    """Lê um campo do formulário, devolvendo None para vazio."""
    v = request.form.get(name, default)
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def f_float(name):
    v = f(name)
    if v is None:
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def f_int(name, default=None):
    v = f(name)
    try:
        return int(v) if v is not None else default
    except ValueError:
        return default


class Paginacao:
    def __init__(self, total, pagina, por_pagina=25):
        self.total = total
        self.por_pagina = por_pagina
        self.paginas = max(1, math.ceil(total / por_pagina))
        self.pagina = min(max(1, pagina), self.paginas)
        self.offset = (self.pagina - 1) * por_pagina

    def url(self, pagina):
        from flask import url_for
        args = request.args.to_dict()
        args["p"] = pagina
        return url_for(request.endpoint, **(request.view_args or {}), **args)


def pagina_atual():
    try:
        return int(request.args.get("p", 1))
    except ValueError:
        return 1


def csv_response(nome, cabecalho, linhas):
    buf = io.StringIO()
    buf.write("﻿")  # BOM para o Excel abrir com acentos
    w = csv.writer(buf, delimiter=";")
    w.writerow(cabecalho)
    for row in linhas:
        w.writerow(["" if c is None else c for c in row])
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nome}-{stamp}.csv"'},
    )


def fmt_data(v, com_hora=False):
    if not v:
        return "—"
    try:
        if len(v) > 10:
            d = datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S")
            return d.strftime("%d/%m/%Y %H:%M") if com_hora else d.strftime("%d/%m/%Y")
        return datetime.strptime(v, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return v


def fmt_moeda(v):
    if v is None:
        return "—"
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_num(v, casas=0):
    if v is None:
        return "—"
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_bytes(n):
    if not n:
        return "—"
    for unidade in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unidade}" if unidade == "B" else f"{n:.1f} {unidade}"
        n /= 1024
    return f"{n:.1f} TB"


def tempo_relativo(v):
    if not v:
        return ""
    try:
        d = datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return v
    s = (datetime.now() - d).total_seconds()
    if s < 60:
        return "agora"
    if s < 3600:
        return f"há {int(s // 60)} min"
    if s < 86400:
        return f"há {int(s // 3600)} h"
    dias = int(s // 86400)
    return "ontem" if dias == 1 else f"há {dias} dias"
