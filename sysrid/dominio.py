"""Vocabulário do domínio: tipos, status e rótulos exibidos na interface."""

ROLES = {
    "admin": "Administrador",
    "operador": "Operador / Especialista",
    "tecnico": "Técnico",
    "leitura": "Somente leitura",
}

TIPOS_ABRIGO = ["Abrigo", "Sede", "RTV", "RTVD", "PDB", "Estúdio", "Outro"]
SITUACAO_ABRIGO = {
    "operando": "Operando",
    "ativacao": "Em ativação",
    "manutencao": "Em manutenção",
    "desativado": "Desativado",
}

# Sufixos herdados do SYS-RID 1.x (TX, SW, RX, SU, NB, LK) + novas categorias
CATEGORIAS_EQUIP = {
    "TX": "Transmissor",
    "EX": "Excitador / Modulador",
    "RX": "Receptor / IRD",
    "LK": "Enlace / Micro-ondas",
    "SW": "Switch / Rede",
    "MUX": "Multiplexador / Encoder",
    "ANT": "Antena / Sistema irradiante",
    "NB": "Nobreak / UPS",
    "GMG": "Gerador",
    "SU": "Supervisão / Telemetria",
    "CLI": "Climatização",
    "ENE": "Energia / Quadro elétrico",
    "OUT": "Outros",
}

STATUS_EQUIP = {
    "operando": "Operando",
    "reserva": "Reserva",
    "manutencao": "Em manutenção",
    "falha": "Em falha",
    "desativado": "Desativado",
}

TIPOS_OS = {
    "corretiva": "Corretiva",
    "preventiva": "Preventiva",
    "preditiva": "Preditiva",
    "inspecao": "Inspeção",
    "externa": "Demanda externa",
}

ORIGENS_OS = {
    "programada": "Programada",
    "nao_programada": "Não programada",
}

STATUS_OS = {
    "aberta": "Aberta",
    "andamento": "Em andamento",
    "aguardando": "Aguardando peça/terceiro",
    "concluida": "Concluída",
    "cancelada": "Cancelada",
}
STATUS_OS_ABERTOS = ("aberta", "andamento", "aguardando")

PRIORIDADES = {
    "baixa": "Baixa",
    "media": "Média",
    "alta": "Alta",
    "critica": "Crítica",
}
PESO_PRIORIDADE = {"baixa": 1, "media": 2, "alta": 3, "critica": 4}

CATEGORIAS_CUSTO = {
    "compra": "Compra de material",
    "servico": "Serviço de terceiro",
    "deslocamento": "Deslocamento / diária",
    "outro": "Outro",
}

CATEGORIAS_ESTOQUE = {
    "peca": "Peça de reposição",
    "sobressalente": "Equipamento sobressalente",
    "ferramenta": "Ferramenta",
    "consumivel": "Consumível",
}

CATEGORIAS_DOC = {
    "manual": "Manual",
    "procedimento": "Procedimento / IT",
    "laudo": "Laudo / Relatório",
    "nota_fiscal": "Nota fiscal",
    "foto": "Foto",
    "projeto": "Projeto / Diagrama",
    "outro": "Outro",
}

# Permissões por papel
PERMISSOES = {
    "cadastros.editar": {"admin", "operador"},
    "os.criar": {"admin", "operador"},
    "os.criar_nao_programada": {"admin", "operador", "tecnico"},
    "os.editar_todas": {"admin", "operador"},
    "planos.editar": {"admin", "operador"},
    "estoque.movimentar": {"admin", "operador", "tecnico"},
    "docs.enviar": {"admin", "operador", "tecnico"},
    "excluir": {"admin"},
    "admin": {"admin"},
}
