# Changelog

Todas as mudanças relevantes do SYS-RID. O projeto segue [versionamento semântico](https://semver.org/lang/pt-BR/).

## [2.0.0] — 2026-11-01

Reescrita completa do sistema. A 2.0 substitui o código PHP/MySQL de 2018 por uma aplicação Python pronta para produção em servidor Linux, com interface no padrão visual do Painel Tx.

### Adicionado
- **Ordens de Serviço** completas: corretiva, preventiva, preditiva, inspeção e demanda externa; origem programada/não programada; prioridades; fluxo de status; relatório de conclusão; horas trabalhadas; custos com NF; peças com baixa de estoque; anexos; histórico de apontamentos; impressão A4.
- **Planos de manutenção** com geração automática diária de OS preventivas (sem duplicidade).
- **Abrigos** com tipo, ordem de importância, situação, coordenadas, UC de energia, contatos e acesso; cadastro inicial dos abrigos da Gazeta Vix.
- **Equipamentos** com categorias herdadas da 1.x (TX, RX, SW, SU, NB, LK) e novas (EX, MUX, ANT, GMG, CLI, ENE), nº de série, patrimônio, firmware, canal, frequência, potência, IP e garantia.
- **Estoque** com mínimo, entradas/saídas/ajustes e histórico.
- **Manuais e documentos** vinculados a abrigo, equipamento ou OS.
- **Painel** com KPIs, mapa dos abrigos por situação, gráficos e listas de prioridades, atrasadas, reposição e atividade.
- **Relatórios**: tempo médio de atendimento, preventivas no prazo, horas, custos, ranking de equipamentos e produtividade da equipe; exportação CSV.
- **Busca global** (OS, equipamentos, nº de série, patrimônio, IP, abrigos, estoque, documentos).
- **Perfis de acesso** (administrador, operador, técnico, leitura), **auditoria**, **API REST** com tokens e endpoint `/saude`.
- **Telegram**: OS alta/crítica, preventivas geradas e resumo diário.
- **Backup** diário automático com retenção e download pela tela Sistema.
- **Modo offline**: fontes, ícones, Chart.js, Leaflet e mapa base dos municípios do ES embutidos.
- Tema escuro (padrão) e claro.
- Instalador `install.sh` (venv, systemd, nginx com HTTPS autoassinado, timer diário), `update.sh` e utilitário `bin/sysrid`.
- Testes automatizados (`pytest`).

### Alterado
- Stack: PHP 5 + MySQL + XAMPP → Python 3 + Flask + SQLite + Gunicorn + nginx.
- Estrutura de dados única e normalizada (antes havia tabelas e pastas copiadas por posto).

### Removido
- Código PHP, scripts Python de criação de postos por cópia de pastas, bibliotecas JavaScript sem uso, dumps SQL de teste e credenciais de banco embutidas no código. A versão anterior permanece na tag `v1.0.0`.

### Segurança
- Senhas com hash, bloqueio após tentativas, CSRF, cookies seguros, cabeçalhos de segurança, uploads com nome aleatório e extensões perigosas bloqueadas, serviço systemd sem privilégios.

## [1.0.0] — 2018

- Protótipo em PHP/MySQL: login, cadastro de postos por região, equipamentos, manuais e relatórios de inspeção.
