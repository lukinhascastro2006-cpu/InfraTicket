# InfraTicket 2.0 — Service Desk de TI local

Sistema de gerenciamento de chamados de TI com **triagem e direcionamento automáticos**, **SLA**, **dashboards**, **relatórios**, **auditoria** e **backup**. Funciona 100% no próprio computador (Windows 10/11), sem hospedagem, nuvem ou internet para as funções principais.

- **Frontend:** HTML5, CSS3 e JavaScript puro (mesma identidade visual da versão 1).
- **Backend:** Python + FastAPI + SQLAlchemy + Pydantic.
- **Banco:** SQLite, criado automaticamente na primeira execução.


![Dashboard do gestor](docs/imagens/05-dashboard-gestor.png)

## Telas

| Abertura do chamado com prévia da triagem | Ticket na visão do técnico |
|---|---|
| ![Abrir chamado](docs/imagens/02-abrir-chamado-triagem.png) | ![Ticket do técnico](docs/imagens/04-ticket-tecnico.png) |
| **Fila de atendimento ordenada por SLA e prioridade** | **Regras de triagem com teste** |
| ![Fila](docs/imagens/03-fila-tecnico.png) | ![Regras de triagem](docs/imagens/06-regras-de-triagem.png) |
| **Relatórios em PDF, Excel e CSV** | **Auditoria com verificação de integridade** |
| ![Relatórios](docs/imagens/07-relatorios.png) | ![Auditoria](docs/imagens/08-auditoria.png) |

<p align="center">
  <img src="docs/imagens/09-celular-colaborador.png" width="230" alt="Celular — colaborador">
  &nbsp;&nbsp;
  <img src="docs/imagens/10-celular-dashboard.png" width="230" alt="Celular — dashboard">
</p>

> Os prints usam chamados de exemplo criados só para a demonstração. O sistema começa sem nenhum ticket.

---

## 1. Como executar (Windows)

1. Instale o **Python 3.10 ou superior** em <https://www.python.org/downloads/> e marque **"Add python.exe to PATH"** durante a instalação.
2. Extraia o ZIP e dê **dois cliques em `iniciar.bat`**.
   - Na primeira vez, o script cria o ambiente (`.venv`) e instala as dependências. Isso exige internet **apenas uma vez** (veja a instalação offline abaixo).
   - O banco `dados/infraticket.db` é criado automaticamente.
   - O navegador abre em **http://127.0.0.1:8000**.
3. Para **encerrar**, feche a janela preta do InfraTicket ou pressione `Ctrl+C` nela. Os dados ficam salvos.

> O sistema fica acessível **somente neste computador** (127.0.0.1). Ele não é exposto à rede local.

**Instalação offline (computador sem internet):** em um computador com internet e a mesma versão do Python, execute `preparar_instalacao_offline.bat`. Ele cria a pasta `pacotes`. Copie a pasta `InfraTicket` inteira para o outro computador e use `iniciar.bat`, que instala a partir de `pacotes`.

**Outros sistemas (Linux/macOS):** `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cd backend && ../.venv/bin/python -m app`.

| Arquivo | Para que serve |
|---|---|
| `iniciar.bat` | Verifica o Python, prepara o ambiente, inicia o servidor e abre o navegador |
| `backup.bat` | Gera um backup manual (`backup.bat restaurar arquivo.zip` restaura, com o sistema fechado) |
| `redefinir_senha.bat` | Recupera o acesso de qualquer usuário (inclusive do gestor) gerando uma senha temporária |
| `preparar_instalacao_offline.bat` | Baixa as dependências para instalar sem internet |

---

## 2. Contas de demonstração

Todas usam a senha **`Infra@2026`**. Também é possível entrar com o e-mail (`login@empresa.local`).

| Perfil | Login | Departamento |
|---|---|---|
| Colaborador | `ana`, `bruno`, `carla` | — |
| Técnico | `diego`, `gabriel` | Infraestrutura |
| Técnico | `elisa` | Redes |
| Técnico | `fabio` | Hardware |
| Técnico | `helena` | Software |
| Técnico | `igor` | Segurança da Informação |
| Técnico | `julia` | Sistemas |
| Técnico | `lucas` | Acessos e Permissões |
| Gestor | `marina` | — |

⚠ São contas de **demonstração**: o sistema mostra um aviso enquanto a senha padrão estiver em uso. Antes de usar com dados reais, o gestor deve ir em **Usuários → Desativar contas de demonstração**, criar as contas reais (cada uma recebe uma senha temporária) e trocar a própria senha. Nenhum ticket fictício é criado: os indicadores começam zerados.

---

## 3. Como testar cada perfil (roteiro de 10 minutos)

Use **janelas anônimas** ou **navegadores diferentes** para ficar logado em mais de um perfil ao mesmo tempo, porque o cookie de sessão é compartilhado entre as abas do mesmo navegador.

**Colaborador (`ana`)**
1. *Abrir chamado* → Título `PC superaquecendo`, descrição `Meu computador está desligando sozinho e apresenta superaquecimento.`
2. Veja a **Prévia da triagem**: Hardware → Infraestrutura, criticidade sugerida Alta, justificativa e procedimentos iniciais.
3. Escolha a criticidade **Média** (aparece o aviso de divergência), anexe um print e envie.
4. Em *Meus chamados*, abra o ticket: prazos de SLA, conversa e acompanhamento.

**Técnico de outro departamento (`elisa`, Redes)** → o ticket não aparece, nem acessando o endereço direto.

**Técnico responsável (`diego`, Infraestrutura)**
1. A *Fila de atendimento* mostra o ticket em **Não atribuídos**, e o sino traz a notificação.
2. Abra o ticket e veja a **Triagem automática**, com a pontuação e o motivo do direcionamento.
3. **Assumir ticket** → *Alterar status* → "Aguardando informações" com uma pergunta (o SLA de resolução pausa).
4. Escreva uma **nota interna** (marque a caixa): ela não aparece para o colaborador.
5. Em *Mais ações*, teste **Atualizar criticidade**, **Corrigir classificação**, **Transferir departamento** e **Alterar responsável** (para `gabriel`).

**Colaborador** responde na conversa → o ticket volta sozinho para *Em atendimento*.

**Técnico** → **Resolver** com a descrição da solução.

**Colaborador** → *Confirmar solução e avaliar* (1 a 5 estrelas) → *Encerrado*. Ou *O problema continua*, que reabre o ticket.

**Gestor (`marina`)**
- *Indicadores*: KPIs, gráfico por período, cumprimento de SLA, distribuição por departamento e categoria, produtividade e tickets que precisam de atenção, com filtros por data, departamento, responsável, criticidade, status e categoria.
- *Relatórios*: 7 relatórios em **PDF, Excel e CSV**.
- *SLA e horários*, *Regras de triagem* (com "Testar triagem"), *Departamentos*, *Usuários*, *Configurações*.
- *Auditoria* → **Verificar integridade**. *Backup* → gerar, baixar e restaurar.

**Para ver o SLA estourar rápido:** em *SLA e horários*, defina 1 minuto de primeiro atendimento para a prioridade Baixa, abra um ticket Baixa e aguarde 1 a 2 minutos dentro do horário de atendimento. O sino mostra "SLA atrasado" e o dashboard conta o atraso.

---

## 4. Direcionamento automático dos tickets

```
Título + descrição + categoria escolhida + tipo (incidente/solicitação) + criticidade informada
        │
        ▼  pontuação por palavras-chave (peso 1–5; ×2 no título; palavra inteira)
Categoria vencedora ──► Departamento responsável (tabela editável pelo gestor)
        │
        ├─ Criticidade sugerida (termos de urgência; impacto coletivo +1 nível)
        ├─ Prioridade = maior entre a informada e a sugerida  ──► prazos de SLA
        ├─ Confiança (alta / média / baixa) + justificativa em texto
        └─ Procedimentos iniciais da categoria (mostrados ao colaborador)
```

Exemplos (cobertos pelos testes automatizados):

| Texto | Categoria | Departamento | Criticidade sugerida |
|---|---|---|---|
| "Meu computador está desligando sozinho e apresenta superaquecimento." | Hardware | Infraestrutura | Alta (prioridade Alta) |
| "Não consigo acessar a internet e a conexão está indisponível." | Conectividade | Redes | Alta |

| Categoria inicial | Departamento |
|---|---|
| Hardware, Servidores e Datacenter, Outros / Triagem manual | Infraestrutura |
| Conectividade | Redes |
| Periféricos | Hardware |
| Software e Aplicativos | Software |
| Segurança | Segurança da Informação |
| Sistemas Corporativos | Sistemas |
| Acessos e Senhas | Acessos e Permissões |

O técnico pode **corrigir** uma classificação errada; a correção encaminha o ticket e fica registrada para ajustar as regras. Detalhes e a preparação para IA estão em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

---

## 5. Perfis e permissões

| Ação | Colaborador | Técnico | Gestor |
|---|:-:|:-:|:-:|
| Abrir ticket, anexar, responder, avaliar | Só os próprios | — | — |
| Ver tickets | Só os próprios | Só do seu departamento | Todos (somente leitura) |
| Assumir, atribuir, transferir, reclassificar, alterar criticidade | — | ✔ (departamento) | — |
| Alterar status e resolver | — | Só o responsável (precisa assumir) | — |
| Notas internas | — | ✔ | Lê |
| Dashboard | — | Do departamento | Geral |
| Relatórios, SLA, regras, departamentos, usuários, configurações, auditoria, backup | — | — | ✔ |

---

## 6. Estrutura do projeto

```
InfraTicket/
├── iniciar.bat · backup.bat · redefinir_senha.bat · preparar_instalacao_offline.bat
├── requirements.txt
├── backend/
│   ├── app/
│   │   ├── __main__.py      (inicialização local e abertura do navegador)
│   │   ├── main.py          (FastAPI, segurança, erros)
│   │   ├── config.py · database.py · models.py · schemas.py · security.py · seed.py · cli.py
│   │   ├── routers/         (auth, tickets, painel, gestao)
│   │   └── services/        (triagem, sla, tickets, auditoria, notificacoes, anexos,
│   │                         indicadores, relatorios, backup, agendador, configuracoes)
│   └── tests/test_infraticket.py
├── frontend/
│   ├── login/ · usuario/ · administrador/ · gestor/      (uma pasta por área)
│   ├── js/   (api, ui, layout, ticket, fila, dashboard, charts)
│   ├── css/  (global.css = identidade visual · layout.css = menu lateral e componentes)
│   └── assets/images/logo.svg
├── docs/  (ANALISE_VERSAO_1.md · ARQUITETURA.md · SEGURANCA.md)
└── dados/ (criada na 1ª execução: banco, anexos, backups, logs; não vai para o Git)
```

---

## 7. Backup e restauração
- **Automático:** um por dia enquanto o sistema estiver aberto. Os 7 mais recentes são mantidos (configurável).
- **Manual:** *Gestor → Backup → Gerar backup agora* ou `backup.bat`.
- **Restaurar:** pela tela (de um backup da lista ou de um .zip enviado) ou por `backup.bat restaurar arquivo.zip`. O arquivo é validado, e antes de restaurar é criado automaticamente um backup do estado atual.
- Guarde cópias da pasta `dados/backups` fora do computador (pendrive, outro disco).

## 8. Segurança e LGPD
Resumo: Argon2id, sessão em cookie HttpOnly, proteção contra CSRF, XSS e SQL Injection, limite de tentativas de login, permissões verificadas no servidor, anexos validados e nunca executados, auditoria à prova de alteração (com verificação de integridade), logs sem dados sensíveis e anonimização de usuários (LGPD).

> **Importante:** como o sistema é local, a proteção do banco, dos anexos e dos backups também depende da segurança do computador (conta do Windows com senha, antivírus, criptografia de disco, acesso restrito à pasta `dados`).

Detalhes em [`docs/SEGURANCA.md`](docs/SEGURANCA.md).

## 9. Testes automatizados
```bat
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
São 42 testes, cobrindo triagem (os exemplos da especificação), autenticação, bloqueio por tentativas, CSRF, permissões por perfil e departamento, o fluxo completo do ticket, SLA (horas úteis, feriados, alertas), anexos maliciosos, imutabilidade e integridade da auditoria, relatórios nos 3 formatos e backup/restauração. Eles usam uma pasta temporária: o banco real não é alterado.

## 10. Melhorias futuras
- Integrar um motor de IA local à triagem, usando as correções registradas como base de exemplos.
- Uso em rede pela empresa: HTTPS, cookie `Secure`, servidor dedicado e, se o volume crescer, PostgreSQL (o SQLAlchemy facilita a troca).
- Envio opcional de e-mail para notificações, se houver servidor de e-mail interno.
- Base de conhecimento com as soluções mais frequentes.
- Pesquisa de satisfação consolidada por período.
