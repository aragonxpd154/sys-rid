"""Comandos de linha de comando (flask --app wsgi <comando>  ou  bin/sysrid <comando>)."""
import getpass
import random
from datetime import datetime, timedelta

import click

from . import servicos
from .auth import hash_senha, validar_senha
from .backup import fazer_backup
from .db import execute, get_db, init_db, query, scalar

# Abrigos da Rede Gazeta (Gazeta Vix). Coordenadas APROXIMADAS — ajuste em Abrigos › Editar.
ABRIGOS_REDE_GAZETA = [
    # nome, tipo, cidade, regiao, lat, lng, prioridade, situacao, obs
    ("Fonte Grande", "Abrigo", "Vitória", "Grande Vitória", -20.3069, -40.3381, 1, "operando",
     "Parque Estadual da Fonte Grande — site principal de transmissão."),
    ("Sede", "Sede", "Vitória", "Grande Vitória", -20.3045, -40.3150, 2, "operando",
     "Rua Chafic Murad, 902 — Monte Belo. Elétrica predial é da área de elétrica."),
    ("Serra", "RTV", "Serra", "Grande Vitória", -20.1650, -40.3020, 3, "operando", None),
    ("Morro do Céu", "RTV", "Guarapari", "Litoral Sul", -20.6550, -40.5100, 4, "operando", None),
    ("Morro do Moreno", "Abrigo", "Vila Velha", "Grande Vitória", -20.3185, -40.2805, 5, "ativacao",
     "RTV em ativação (transmissor Rohde & Schwarz)."),
    ("Viana", "RTV", "Viana", "Grande Vitória", -20.3900, -40.4960, 6, "operando", None),
    ("Domingos Martins", "RTV", "Domingos Martins", "Região Serrana", -20.3630, -40.6590, 7, "operando", None),
    ("Pedra Azul", "RTV", "Domingos Martins", "Região Serrana", -20.4030, -41.0140, 8, "operando", None),
    ("Santa Maria de Jetibá", "RTVD", "Santa Maria de Jetibá", "Região Serrana", -20.0250, -40.7440, 9, "ativacao",
     "RTVD em etapa de ativação (sem telemetria)."),
    ("Afonso Cláudio", "PDB", "Afonso Cláudio", "Região Serrana", -20.0770, -41.1240, 20, "operando",
     "Recebe o sinal de Pedra Azul."),
    ("Alfredo Chaves", "PDB", "Alfredo Chaves", "Litoral Sul", -20.6360, -40.7490, 21, "operando",
     "Recebe o sinal de Domingos Martins."),
    ("Santa Leopoldina", "PDB", "Santa Leopoldina", "Região Serrana", -20.1000, -40.5300, 22, "operando",
     "Recebe o sinal de Vitória (parte da cidade também é coberta pela RTV Serra)."),
]


def init_app(app):

    @app.cli.command("init-db")
    def cmd_init_db():
        """Cria/atualiza as tabelas do banco."""
        init_db()
        click.echo(f"Banco pronto em {app.config['DATABASE']}")

    @app.cli.command("criar-admin")
    @click.option("--usuario", default="admin")
    @click.option("--nome", default="Administrador")
    @click.option("--email", default=None)
    @click.option("--senha", default=None, help="Se omitida, será pedida no terminal.")
    def cmd_criar_admin(usuario, nome, email, senha):
        """Cria (ou redefine a senha de) um usuário administrador."""
        if not senha:
            senha = getpass.getpass("Senha do administrador: ")
            if senha != getpass.getpass("Confirme a senha: "):
                raise click.ClickException("As senhas não conferem.")
        erro = validar_senha(senha)
        if erro:
            raise click.ClickException(erro)
        existente = query("SELECT id FROM users WHERE username=?", (usuario,), one=True)
        if existente:
            execute("UPDATE users SET password_hash=?, role='admin', ativo=1, falhas_login=0, bloqueado_ate=NULL "
                    "WHERE id=?", (hash_senha(senha), existente["id"]))
            click.echo(f"Senha de '{usuario}' redefinida (perfil admin).")
        else:
            execute("INSERT INTO users(username, nome, email, role, password_hash) VALUES(?,?,?,?,?)",
                    (usuario, nome, email, "admin", hash_senha(senha)))
            click.echo(f"Administrador '{usuario}' criado.")

    @app.cli.command("seed-abrigos")
    def cmd_seed_abrigos():
        """Cadastra os abrigos da Rede Gazeta (pula os que já existem)."""
        n = 0
        for nome, tipo, cidade, regiao, lat, lng, prio, sit, obs in ABRIGOS_REDE_GAZETA:
            if scalar("SELECT 1 FROM abrigos WHERE nome=?", (nome,)):
                continue
            execute("""INSERT INTO abrigos(nome, tipo, cidade, regiao, latitude, longitude, prioridade, situacao,
                                           observacoes) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (nome, tipo, cidade, regiao, lat, lng, prio, sit, obs))
            n += 1
        click.echo(f"{n} abrigo(s) cadastrado(s). Revise as coordenadas no sistema.")

    @app.cli.command("tarefas")
    @click.option("--sem-backup", is_flag=True)
    @click.option("--sem-resumo", is_flag=True)
    def cmd_tarefas(sem_backup, sem_resumo):
        """Rotina diária: gera preventivas, faz backup e envia resumo no Telegram."""
        criadas = servicos.gerar_preventivas()
        click.echo(f"Preventivas geradas: {len(criadas)} {' '.join(criadas)}")
        if criadas:
            servicos.telegram(f"🗓 <b>SYS-RID</b> · {len(criadas)} OS preventiva(s) gerada(s): {', '.join(criadas)}",
                              sincrono=True)
        if not sem_backup:
            click.echo(f"Backup: {fazer_backup()}")
        if not sem_resumo:
            enviado = servicos.telegram(servicos.resumo_diario(), sincrono=True)
            click.echo("Resumo enviado ao Telegram." if enviado else "Telegram não configurado — resumo não enviado.")

    @app.cli.command("backup")
    def cmd_backup():
        """Faz um backup imediato do banco."""
        click.echo(fazer_backup())

    @app.cli.command("seed-demo")
    @click.confirmation_option(prompt="Isto insere DADOS FICTÍCIOS para demonstração. Continuar?")
    def cmd_seed_demo():
        """Popula o banco com dados fictícios (apenas para testes e capturas de tela)."""
        seed_demo()
        click.echo("Dados de demonstração inseridos.")


def seed_demo():
    """Dados fictícios para demonstração. Não usar em produção."""
    random.seed(7)
    conn = get_db()
    if not scalar("SELECT COUNT(*) FROM abrigos"):
        for nome, tipo, cidade, regiao, lat, lng, prio, sit, obs in ABRIGOS_REDE_GAZETA:
            execute("""INSERT INTO abrigos(nome, tipo, cidade, regiao, latitude, longitude, prioridade, situacao,
                                           observacoes) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (nome, tipo, cidade, regiao, lat, lng, prio, sit, obs))
    usuarios = [("ana.tecnica", "Ana Souza", "tecnico"), ("bruno.tecnico", "Bruno Lima", "tecnico"),
                ("carla.estagio", "Carla Mendes", "leitura"), ("diego.operador", "Diego Rocha", "operador")]
    for u, n, r in usuarios:
        if not scalar("SELECT 1 FROM users WHERE username=?", (u,)):
            execute("INSERT INTO users(username, nome, role, password_hash) VALUES(?,?,?,?)",
                    (u, n, r, hash_senha("demo1234")))
    uids = [r["id"] for r in query("SELECT id FROM users WHERE role IN ('tecnico','operador','admin')")]
    abrigos = query("SELECT id, nome FROM abrigos ORDER BY prioridade")
    modelos = [
        ("TX", "Transmissor ISDB-T", "Fabricante A", "TX-5000"), ("TX", "Transmissor ISDB-T reserva", "Fabricante A", "TX-5000"),
        ("EX", "Excitador", "Fabricante B", "EXC-200"), ("RX", "Receptor IRD", "Fabricante C", "IRD-10"),
        ("LK", "Enlace micro-ondas", "Fabricante D", "MW-STM1"), ("SW", "Switch de distribuição", "Fabricante E", "SW-24G"),
        ("NB", "Nobreak 10 kVA", "Fabricante F", "UPS-10K"), ("GMG", "Grupo gerador", "Fabricante G", "GMG-80"),
        ("CLI", "Ar-condicionado sala TX", "Fabricante H", "AC-36K"), ("SU", "Remota de telemetria", "Fabricante I", "RT-SNMP"),
        ("ANT", "Sistema irradiante UHF", "Fabricante J", "ANT-UHF"),
    ]
    equips = []
    for a in abrigos:
        if scalar("SELECT COUNT(*) FROM equipamentos WHERE abrigo_id=?", (a["id"],)):
            continue
        qtd = 9 if a["nome"] in ("Fonte Grande", "Sede") else random.randint(3, 6)
        for cat, nome, fab, mod in random.sample(modelos, min(qtd, len(modelos))):
            status = random.choices(["operando", "reserva", "manutencao", "falha"], [80, 10, 6, 4])[0]
            eid = execute("""INSERT INTO equipamentos(abrigo_id, nome, categoria, fabricante, modelo, numero_serie,
                                                    patrimonio, firmware, status, data_instalacao, ip)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                          (a["id"], nome, cat, fab, mod, f"SN{random.randint(100000, 999999)}",
                           f"PAT-{random.randint(10000, 99999)}", f"v{random.randint(1, 4)}.{random.randint(0, 9)}",
                           status, f"20{random.randint(15, 25)}-0{random.randint(1, 9)}-1{random.randint(0, 9)}",
                           f"10.10.{a['id']}.{random.randint(10, 200)}"), commit=False)
            equips.append((eid, a["id"], nome))
    conn.commit()
    itens = [("PC-001", "Fusível 10 A", "consumivel", "un", 40, 20, 0.8), ("PC-002", "Módulo amplificador UHF", "peca", "un", 1, 2, 4200),
             ("PC-003", "Fonte chaveada 48 V", "peca", "un", 3, 2, 650), ("PC-004", "Cabo coaxial 7/8\"", "consumivel", "m", 35, 50, 95),
             ("PC-005", "Conector N macho", "consumivel", "un", 22, 10, 28), ("SB-001", "IRD sobressalente", "sobressalente", "un", 1, 1, 7800),
             ("FR-001", "Wattímetro de RF", "ferramenta", "un", 1, 1, 9500), ("PC-006", "Filtro de ar condicionado", "peca", "un", 4, 6, 120),
             ("PC-007", "Bateria 12 V 100 Ah", "peca", "un", 8, 16, 1150), ("PC-008", "Cooler 120 mm", "peca", "un", 12, 6, 45)]
    for cod, nome, cat, un, qtd, mn, custo in itens:
        if scalar("SELECT 1 FROM estoque_itens WHERE codigo=?", (cod,)):
            continue
        iid = execute("INSERT INTO estoque_itens(codigo, nome, categoria, unidade, minimo, custo_unitario, local) "
                      "VALUES(?,?,?,?,?,?,?)", (cod, nome, cat, un, mn, custo, "Almoxarifado Fonte Grande"))
        servicos.movimentar_estoque(iid, "entrada", qtd, "Saldo inicial")
    titulos = {
        "corretiva": ["Alarme de VSWR alto", "Falha na fonte do excitador", "Perda de sinal no IRD", "Queda do enlace",
                      "Nobreak em bypass", "Superaquecimento na sala TX", "Ventilador do TX parado"],
        "preventiva": ["Limpeza e inspeção do transmissor", "Teste de autonomia do nobreak", "Manutenção do gerador",
                       "Troca de filtros do ar-condicionado", "Medição de potência e espectro"],
        "preditiva": ["Termografia do quadro elétrico", "Análise de vibração do GMG"],
        "inspecao": ["Inspeção visual da torre", "Ronda mensal do abrigo"],
        "externa": ["Apoio à visita técnica da Anatel", "Acompanhamento de concessionária de energia"],
    }
    hoje = datetime.now()
    for i in range(70):
        tipo = random.choices(list(titulos), [40, 32, 8, 12, 8])[0]
        a = random.choice(abrigos[:9])
        eqs = [e for e in equips if e[1] == a["id"]]
        eq = random.choice(eqs)[0] if eqs else None
        criado = hoje - timedelta(days=int(random.triangular(0, 175, 8)), hours=random.randint(0, 20))
        dias_ate = (hoje - criado).days
        if dias_ate > 30:
            status = "concluida" if random.random() < 0.95 else random.choice(["aguardando", "andamento"])
        else:
            status = "concluida" if random.random() < 0.35 else random.choice(["aberta", "aberta", "andamento", "aguardando"])
        if random.random() < 0.04:
            status = "cancelada"
        prio = random.choices(["baixa", "media", "alta", "critica"], [15, 50, 25, 10])[0]
        previsto = (criado + timedelta(days=random.randint(3, 40))).strftime("%Y-%m-%d")
        oid, _n = servicos.criar_os({
            "tipo": tipo, "origem": "nao_programada" if tipo == "corretiva" and random.random() < 0.6 else "programada",
            "prioridade": prio, "titulo": random.choice(titulos[tipo]), "abrigo_id": a["id"], "equipamento_id": eq,
            "executor_id": random.choice(uids), "previsto_para": previsto, "solicitante": "Equipe de Transmissão",
            "descricao": "Registro de demonstração.",
        }, user_id=random.choice(uids), notificar=False)
        cs = criado.strftime("%Y-%m-%d %H:%M:%S")
        sets = {"created_at": cs}
        if status != "aberta":
            sets["iniciado_em"] = (criado + timedelta(hours=random.randint(1, 30))).strftime("%Y-%m-%d %H:%M:%S")
        if status == "concluida":
            fim = criado + timedelta(hours=random.randint(3, 24 * 9))
            sets.update(concluido_em=min(fim, hoje).strftime("%Y-%m-%d %H:%M:%S"),
                        horas_trabalhadas=round(random.uniform(1, 9), 1),
                        relatorio="Serviço executado conforme procedimento. Sistema normalizado.")
        sets["status"] = status
        execute(f"UPDATE ordens SET {', '.join(k + '=?' for k in sets)} WHERE id=?", (*sets.values(), oid), commit=False)
        execute("UPDATE os_eventos SET created_at=? WHERE ordem_id=?", (cs, oid), commit=False)
        if status == "concluida" and random.random() < 0.35:
            execute("INSERT INTO os_custos(ordem_id, categoria, descricao, valor) VALUES(?,?,?,?)",
                    (oid, random.choice(["compra", "servico", "deslocamento"]), "Lançamento de demonstração",
                     round(random.uniform(80, 3800), 2)), commit=False)
    conn.commit()
    if not scalar("SELECT COUNT(*) FROM planos"):
        fg = abrigos[0]["id"]
        for titulo, per, ab in [("Preventiva mensal do transmissor principal", 30, fg),
                                ("Teste de autonomia dos nobreaks", 90, fg),
                                ("Manutenção do grupo gerador", 30, abrigos[2]["id"]),
                                ("Ronda e limpeza do abrigo", 15, abrigos[3]["id"]),
                                ("Troca de filtros de climatização", 60, abrigos[1]["id"])]:
            execute("""INSERT INTO planos(titulo, tipo, abrigo_id, periodicidade_dias, antecedencia_dias, proxima_data,
                                          checklist, responsavel_id) VALUES(?,?,?,?,?,?,?,?)""",
                    (titulo, "preventiva", ab, per, 7, (hoje + timedelta(days=random.randint(2, 40))).strftime("%Y-%m-%d"),
                     "- Verificar alarmes\n- Medir potência direta/refletida\n- Limpar filtros\n- Registrar leituras",
                     random.choice(uids)))
