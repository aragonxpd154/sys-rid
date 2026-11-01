<h1 align="center">
  <img alt="SYS-RID" src="sysrid/static/img/sysrid-azul.png" width="300"/>
</h1>

<h4 align="center">Gestão de manutenção, ativos e estoque da Transmissão — Ordens de Serviço, preventivas automáticas, inventário de equipamentos, documentação técnica e indicadores.</h4>

<p align="center">
  <img alt="Versão" src="https://img.shields.io/badge/vers%C3%A3o-2.0.0-1b357e">
  <img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-3987e5">
  <img alt="Flask" src="https://img.shields.io/badge/flask-3.x-0e1a2e">
  <img alt="Banco" src="https://img.shields.io/badge/banco-SQLite-0ca30c">
  <img alt="Licença" src="https://img.shields.io/github/license/aragonxpd154/sys-rid">
  <img alt="Último commit" src="https://img.shields.io/github/last-commit/aragonxpd154/sys-rid">
</p>

<p align="center">
  <a href="#-visão-geral">Visão geral</a> ·
  <a href="#-telas">Telas</a> ·
  <a href="#-funcionalidades">Funcionalidades</a> ·
  <a href="#-instalação-em-produção-linux">Instalação</a> ·
  <a href="#-operação">Operação</a> ·
  <a href="#-api-de-integração">API</a> ·
  <a href="#-desenvolvimento">Desenvolvimento</a>
</p>

<p align="center">
  <img alt="Painel do SYS-RID" src="docs/screenshots/02-painel.png">
</p>

## 📡 Visão geral

O **SYS-RID** nasceu na Transmissão da **Rede Gazeta** (Vitória/ES) como um sistema PHP para registrar postos, equipamentos e manuais. A **versão 2.0** é uma reescrita completa: o sistema agora organiza toda a rotina de manutenção da equipe — da corretiva aberta às 3h da manhã à preventiva trimestral do gerador — em uma interface moderna, no mesmo padrão visual do **Painel Tx**, pronta para rodar em um servidor Linux da rede interna.

- **Ordens de Serviço** de 5 tipos: corretiva, preventiva, preditiva, inspeção e demanda externa — programadas ou não programadas.
- **Planos de preventiva** que geram as OS sozinhos todo dia, sem duplicar.
- **Abrigos e equipamentos** com mapa, ficha técnica, histórico de manutenção e manuais anexados.
- **Estoque** de peças, sobressalentes e ferramentas, com baixa automática quando a peça é aplicada numa OS.
- **Relatórios gerenciais**: tempo médio de atendimento, preventivas no prazo, horas trabalhadas, custos por abrigo, produtividade da equipe.
- **Funciona offline** (sem internet): fontes, ícones, gráficos e o mapa base dos municípios do ES vêm embutidos.
- **Integra** com o Painel Tx/Zabbix por API REST e avisa no **Telegram**.

## 🖥 Telas

| | |
|---|---|
| **Login** <br><img src="docs/screenshots/01-login.png" alt="Login"> | **Painel** com KPIs, mapa dos abrigos e gráficos <br><img src="docs/screenshots/02-painel.png" alt="Painel"> |
| **Ordens de serviço** com abas, filtros e exportação <br><img src="docs/screenshots/03-ordens-servico.png" alt="Lista de OS"> | **Detalhe da OS**: andamento, custos, peças, anexos e histórico <br><img src="docs/screenshots/04-os-detalhe.png" alt="Detalhe da OS"> |
| **Abrigo** com equipamentos, OS, mapa e documentos <br><img src="docs/screenshots/05-abrigo.png" alt="Abrigo"> | **Equipamentos** (inventário de ativos) <br><img src="docs/screenshots/06-equipamentos.png" alt="Equipamentos"> |
| **Planos de preventiva** <br><img src="docs/screenshots/07-preventivas.png" alt="Preventivas"> | **Estoque** com mínimo e reposição <br><img src="docs/screenshots/08-estoque.png" alt="Estoque"> |
| **Relatórios e indicadores** <br><img src="docs/screenshots/09-relatorios.png" alt="Relatórios"> | **Nova OS** / registro de demanda já executada <br><img src="docs/screenshots/11-nova-os.png" alt="Nova OS"> |
| **API de integração** (tokens) <br><img src="docs/screenshots/10-api.png" alt="API"> | **Tema claro** (alternável no topo) <br><img src="docs/screenshots/12-painel-tema-claro.png" alt="Tema claro"> |

> As capturas usam **dados fictícios** gerados por `flask seed-demo`.

## ✅ Funcionalidades

### Ordens de Serviço
- Numeração automática `OS-AAAA-NNNN`, tipo, origem (programada / não programada), prioridade (baixa → crítica), abrigo, equipamento, solicitante, executor, equipe, data prevista e checklist.
- Fluxo de status: **Aberta → Em andamento → Aguardando peça/terceiro → Concluída** (ou Cancelada), com reabertura.
- Conclusão exige **relatório final**; registra horas trabalhadas, início e término.
- **Custos** (compras, serviços, deslocamento) com nota fiscal; **peças** com baixa no estoque; **anexos** (fotos, laudos, NFs); **histórico** de apontamentos.
- Técnicos podem registrar demandas **já executadas** direto como concluídas.
- OS atrasadas destacadas; abas *Em aberto · Atrasadas · Minhas · Concluídas · Todas*; exportação CSV; **impressão A4** com campos de assinatura.

### Preventivas
- Planos por abrigo/equipamento com periodicidade, antecedência, responsável, prioridade e checklist.
- A rotina diária (06:40) gera as OS automaticamente; também há o botão **Gerar OS agora**.
- Nunca duplica: enquanto houver OS em aberto do plano, aguarda.

### Abrigos e equipamentos
- Abrigos com tipo (Abrigo, Sede, RTV, RTVD, PDB…), ordem de importância, situação, coordenadas, UC de energia, contatos e instruções de acesso.
- O instalador já cadastra os abrigos da Gazeta Vix (Fonte Grande, Sede, Serra, Morro do Céu, Morro do Moreno, Viana, Domingos Martins, Pedra Azul, Santa Maria de Jetibá e os PDBs). **As coordenadas são aproximadas — revise em Abrigos › Editar.**
- Equipamentos com as categorias do SYS-RID 1.x (`TX`, `RX`, `SW`, `SU`, `NB`, `LK`) e novas (`EX`, `MUX`, `ANT`, `GMG`, `CLI`, `ENE`), nº de série, patrimônio, firmware, canal, frequência, potência, IP, instalação e garantia.
- Mapa com cor por situação: verde (sem OS), azul (OS em aberto), laranja (prioridade alta), vermelho pulsante (crítica).

### Estoque, documentos, relatórios
- Itens com código, unidade, mínimo, local e custo; entradas, saídas e ajustes de inventário com histórico e saldo.
- Biblioteca de manuais, ITs, laudos, projetos e fotos, vinculada a abrigo/equipamento/OS.
- Relatórios por período e abrigo: total de OS, taxa de conclusão, **tempo médio de atendimento** das corretivas, **% de preventivas no prazo**, horas, custos + peças, equipamentos com mais corretivas, produtividade por executor. CSV e impressão.

### Segurança e administração
- Senhas com hash (scrypt/PBKDF2), **bloqueio** após 5 tentativas, proteção **CSRF**, cookies `HttpOnly`/`Secure`/`SameSite`, cabeçalhos de segurança e HTTPS no nginx.
- Perfis: **Administrador**, **Operador/Especialista** (abre OS e edita cadastros), **Técnico** (registra demandas e executa as próprias OS) e **Somente leitura**.
- **Auditoria** de logins e alterações; **backup** diário automático com retenção configurável; tela **Sistema** com backup sob demanda e teste do Telegram.

## 🚀 Instalação em produção (Linux)

Testado em **Debian 12 / Ubuntu 22.04+**. Requisitos mínimos: 1 vCPU, 1 GB RAM — roda tranquilamente no mesmo servidor do Painel Tx.

```bash
sudo apt install -y git
sudo git clone https://github.com/aragonxpd154/sys-rid.git /opt/sys-rid
cd /opt/sys-rid
sudo ./install.sh
```

O instalador:

1. instala Python, nginx, SQLite e OpenSSL;
2. cria o usuário de serviço `sysrid` e o ambiente virtual em `/opt/sys-rid/venv`;
3. gera `/etc/sys-rid/sysrid.env` com uma chave secreta aleatória;
4. cria o banco em `/var/lib/sys-rid`, cadastra os abrigos e pede o **primeiro administrador**;
5. gera um **certificado HTTPS autoassinado** (10 anos, com o IP do servidor);
6. publica no nginx em **`https://IP-DO-SERVIDOR:8443`** (porta escolhida para não conflitar com outros sistemas);
7. ativa os serviços `sysrid.service` e `sysrid-tarefas.timer` (rotina diária às 06:40).

Opções: `--https-porta 443`, `--http-porta 80`, `--bind 127.0.0.1:8091`, `--sem-nginx`, `--sem-abrigos`.

### Configuração (`/etc/sys-rid/sysrid.env`)

| Variável | Para quê |
|---|---|
| `SYSRID_TELEGRAM_TOKEN` / `SYSRID_TELEGRAM_CHAT_ID` | Avisos de OS alta/crítica, preventivas geradas e resumo diário (pode ser o mesmo grupo do Painel Tx) |
| `SYSRID_URL_PUBLICA` | Endereço usado nos links das mensagens |
| `SYSRID_TILE_URL` | Camada OpenStreetMap; deixe vazio para **modo 100% offline** |
| `SYSRID_BACKUP_DIR` / `SYSRID_BACKUP_RETENCAO_DIAS` | Pasta e retenção dos backups (aponte para um pendrive/NAS montado) |
| `SYSRID_MAX_UPLOAD_MB` | Limite de upload de manuais e anexos |

Depois de editar: `sudo systemctl restart sysrid`.

## 🔧 Operação

```bash
sudo /opt/sys-rid/bin/sysrid criar-admin --usuario marcos   # cria/redefine senha de admin
sudo /opt/sys-rid/bin/sysrid backup                         # backup imediato do banco
sudo /opt/sys-rid/bin/sysrid tarefas                        # roda a rotina diária agora
sudo systemctl status sysrid                                # estado do serviço
journalctl -u sysrid -f                                     # logs
cd /opt/sys-rid && sudo ./update.sh                         # atualiza para a versão mais nova do GitHub
```

**Backup:** o banco é um único arquivo SQLite. Copie `/var/lib/sys-rid/backups/` (banco) e `/var/lib/sys-rid/uploads/` (arquivos) para fora do servidor. Para restaurar: pare o serviço, substitua `/var/lib/sys-rid/sysrid.db` pelo backup e inicie de novo.

**Monitoramento:** `GET /saude` responde `{"status":"ok"}` sem login — use no Painel Tx ou no Zabbix.

## 🔌 API de integração

Crie um token em **Admin › API**. O token herda o perfil do usuário escolhido.

```bash
# OS em aberto
curl -k -H "Authorization: Bearer srid_..." https://SERVIDOR:8443/api/v1/os?status=abertas

# Abrir corretiva a partir de um alarme do Painel Tx
curl -k -X POST https://SERVIDOR:8443/api/v1/os \
  -H "Authorization: Bearer srid_..." -H "Content-Type: application/json" \
  -d '{"titulo":"Alarme de VSWR alto","abrigo":"Fonte Grande","prioridade":"alta","descricao":"Disparado pelo Painel Tx"}'
```

| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/v1/status` | Versão e usuário do token |
| GET | `/api/v1/abrigos` | Abrigos com nº de OS abertas |
| GET | `/api/v1/equipamentos?abrigo=ID` | Equipamentos |
| GET | `/api/v1/os?status=abertas&abrigo=ID&limite=100` | Ordens de serviço |
| POST | `/api/v1/os` | Abre OS (`titulo` obrigatório; `abrigo` aceita nome ou código) |

## 🧑‍💻 Desenvolvimento

```bash
python3 -m venv venv && . venv/bin/activate
pip install -r requirements-dev.txt
export SYSRID_DATA_DIR=./data
flask --app wsgi criar-admin --usuario admin
flask --app wsgi seed-demo        # dados fictícios (opcional)
flask --app wsgi run --debug --port 8091
pytest -q                         # testes
```

### Estrutura

```
sysrid/
├── __init__.py        # create_app, configuração, segurança
├── db.py              # schema SQLite e helpers
├── auth.py            # login, sessão, CSRF, perfis, auditoria
├── servicos.py        # regras: OS, estoque, preventivas, Telegram
├── cli.py             # comandos (init-db, criar-admin, tarefas, backup, seed-*)
├── views/             # telas: main, ordens, planos, abrigos, equipamentos, estoque,
│                      #        documentos, relatorios, admin, api
├── templates/         # Jinja2 (layout no padrão Painel Tx)
└── static/            # CSS, JS, fontes Inter/JetBrains Mono, Chart.js, Leaflet, mapa do ES
deploy/                # systemd (serviço + timer) e nginx
install.sh · update.sh · bin/sysrid
```

**Stack:** Python 3 · Flask · SQLite (WAL) · Gunicorn · nginx · Chart.js · Leaflet · Inter. Sem CDN — tudo servido localmente.

### Do SYS-RID 1.x para o 2.0

A versão 1.x (PHP + MySQL, 2018) continua disponível na tag [`v1.0.0`](https://github.com/aragonxpd154/sys-rid/tree/v1.0.0) e no histórico do Git. A 2.0 não reaproveita o banco antigo — ele continha apenas registros de teste. Veja o [CHANGELOG](CHANGELOG.md).

## 📝 Licença

GPL v3.0 — veja [LICENSE](LICENSE).

Créditos de terceiros: [Chart.js](https://www.chartjs.org/) (MIT), [Leaflet](https://leafletjs.com/) (BSD-2), [Lucide](https://lucide.dev/) (ISC), fontes [Inter](https://rsms.me/inter/) e [JetBrains Mono](https://www.jetbrains.com/lp/mono/) (OFL), limites municipais do ES do IBGE via [geodata-br](https://github.com/tbrugz/geodata-br).

---

Feito com ♥ por **Marcos Santos (Obel)** — Transmissão · Rede Gazeta · [LinkedIn](https://www.linkedin.com/in/marcosobel)
