# Modelo de post para o LinkedIn

**Imagens sugeridas (até 4):** `05-dashboard-gestor.png`, `02-abrir-chamado-triagem.png`, `04-ticket-tecnico.png` e `10-celular-dashboard.png`, todas em `docs/imagens/`.

---

🎫 Apresento o InfraTicket 2.0, um Service Desk de TI que desenvolvi no curso de Engenharia de Software.

A ideia começou simples: um protótipo em HTML, CSS e JavaScript para abrir chamados de infraestrutura. Na versão 2.0 ele virou um sistema completo, que roda 100% local, sem nuvem e sem hospedagem.

🔹 O diferencial: triagem automática
Quando o colaborador descreve o problema, o sistema pontua palavras-chave, identifica a categoria, direciona o ticket para o departamento certo e sugere a prioridade. E ele explica por que tomou cada decisão. Exemplo: "meu computador está desligando sozinho e superaquecendo" vai para Hardware → Infraestrutura, com prioridade Alta.

🔹 O que mais tem
• 3 perfis com permissões diferentes: colaborador, técnico e gestor
• SLA contado em horas úteis, com alertas de prazo vencendo e atrasado
• Dashboards com indicadores reais e relatórios em PDF, Excel e CSV
• Histórico de auditoria que não pode ser alterado, com verificação de integridade
• Backup e restauração com validação
• Segurança: senhas com Argon2id, proteção contra CSRF, XSS e SQL Injection, e validação de anexos

🛠️ Tecnologias: Python, FastAPI, SQLAlchemy, Pydantic, SQLite, HTML, CSS e JavaScript puro
✅ 42 testes automatizados no backend + testes de ponta a ponta no navegador

O maior aprendizado foi tirar as regras de negócio do navegador e levá-las para o servidor: é ali que a segurança de verdade acontece.

🔗 Código no GitHub: [LINK DO REPOSITÓRIO]

Feedbacks são muito bem-vindos!

#EngenhariaDeSoftware #Python #FastAPI #ServiceDesk #DesenvolvimentoDeSoftware #Estudante #Tecnologia

---

## Versão curta

🎫 Projeto novo no portfólio: InfraTicket 2.0!

É um sistema de chamados de TI que desenvolvi na faculdade de Engenharia de Software. Ele recebe o problema descrito pelo colaborador e, sozinho, identifica a categoria, envia para o departamento responsável e define a prioridade, explicando o motivo de cada decisão.

Também tem controle de SLA, dashboards, relatórios em PDF/Excel/CSV, auditoria e backup, tudo rodando localmente.

🛠️ Python · FastAPI · SQLAlchemy · SQLite · JavaScript

🔗 [LINK DO REPOSITÓRIO]

#EngenhariaDeSoftware #Python #FastAPI #Portfolio
