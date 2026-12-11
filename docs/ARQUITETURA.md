# Arquitetura do InfraTicket 2.0

```
Navegador (127.0.0.1:8000)
  frontend/  HTML + CSS + JavaScript puro
     │  fetch /api/...  (cookie de sessão HttpOnly + cabeçalho X-InfraTicket)
     ▼
backend/app  FastAPI (uvicorn, somente 127.0.0.1)
  routers/   auth · tickets · painel (dashboard, relatórios, notificações) · gestao
  services/  triagem · sla · tickets · auditoria · notificacoes · anexos
             indicadores · relatorios · backup · agendador · configuracoes
  models.py  SQLAlchemy  ──►  dados/infraticket.db (SQLite, modo WAL)
                              dados/anexos/AAAA/MM/<uuid>.<ext>
                              dados/backups/*.zip   dados/logs/infraticket.log
```

## Camadas
| Camada | Responsabilidade |
|---|---|
| `routers/` | Recebe a requisição, valida com Pydantic (`schemas.py`), confere o perfil (`security.exigir_perfil`) e chama o serviço |
| `services/tickets.py` | Regras de negócio: quem pode o quê, transições de status, histórico e notificações |
| `services/triagem.py` | Classificação e direcionamento (motor de regras com interface para IA) |
| `services/sla.py` | Calendário de horas úteis, prazos, pausas e situação de cada prazo |
| `services/agendador.py` | A cada minuto: alertas de SLA, encerramento automático, fotografia diária e backup automático |
| `models.py` | Tabelas, chaves estrangeiras e restrições (CHECK) |

## Banco de dados (SQLite)
| Tabela | Conteúdo |
|---|---|
| `usuario`, `sessao`, `tentativa_login` | Contas (hash Argon2id), sessões (hash do token) e proteção contra força bruta |
| `departamento`, `categoria`, `palavra_chave`, `termo_criticidade` | Estrutura e regras de triagem |
| `ticket` | Chamado, triagem (JSON com justificativa), prazos e cumprimento de SLA, avaliação |
| `comentario`, `anexo` | Conversa (pública ou interna) e arquivos |
| `historico` | Auditoria de cada ticket: status, departamento e responsável antes/depois |
| `auditoria` | Eventos do sistema: login, usuários, regras, configurações, relatórios, backup |
| `notificacao`, `sla_alerta` | Notificações exibidas na interface e controle para não repetir alertas |
| `politica_sla`, `configuracao` | Prazos por prioridade e configurações gerais |
| `indicador_diario` | Fotografia diária dos indicadores (histórico) |
| `correcao_triagem` | Correções de classificação feitas pelos técnicos (base para ajustar regras ou treinar IA) |

O banco tem `PRAGMA foreign_keys = ON` em toda conexão e restrições `CHECK` para status, criticidade, perfil e nota. Tickets e histórico nunca são excluídos.

## Triagem automática
1. Normaliza título e descrição (minúsculas, sem acentos).
2. Pontua cada categoria: peso da palavra (1 a 5) × 2 no título e × 1 na descrição. A busca é por palavra inteira e aceita plural.
3. A categoria escolhida pelo colaborador ganha um bônus configurável (padrão +4).
4. Vence a maior pontuação. O departamento vem da categoria. Sem nenhuma palavra encontrada, o ticket vai para "Outros / Triagem manual" (departamento padrão configurável).
5. Confiança: **alta** (≥ 6 pontos e 3 à frente da segunda), **média** (≥ 3) ou **baixa**.
6. Criticidade sugerida: o maior nível entre os termos encontrados. Termos de impacto coletivo ("todos", "setor inteiro") sobem um nível. Sem termos, solicitações começam em Baixa e incidentes em Média.
7. Prioridade = maior entre a criticidade informada e a sugerida. É ela que define o SLA.
8. Tudo é gravado em `ticket.triagem_json` e mostrado como justificativa ao técnico. O técnico pode corrigir a categoria; se ela pertencer a outro departamento, o ticket é encaminhado para lá e a correção fica registrada em `correcao_triagem`.

**Integração futura com IA:** `MotorTriagem` é uma interface com o método `classificar(db, entrada) -> ResultadoTriagem`. Para adicionar uma IA (por exemplo, um modelo executado localmente), crie a classe, registre-a em `MOTORES` e escolha o motor em Configurações (`triagem_motor`). Se a IA falhar ou estiver indisponível, `classificar()` volta automaticamente para o motor de regras, então nenhuma API externa é obrigatória.

## SLA
- Três prazos por prioridade, em minutos úteis: **primeiro atendimento**, **resolução** e **atualização**.
- Contagem apenas no horário de atendimento, nos dias úteis e fora dos feriados. Opcionalmente, a prioridade Crítica conta 24×7.
- "Aguardando informações" pausa o prazo de resolução. O tempo pausado é somado ao prazo quando o atendimento é retomado.
- O primeiro atendimento é registrado na primeira ação de um técnico do departamento (assumir, responder, mudar status...).
- Situações: no prazo · vence em breve (≥ percentual configurado, padrão 80%) · atrasado · cumprido · violado · pausado.
- O agendador gera **um** alerta por prazo (tabela `sla_alerta`): "próximo" para a equipe e "atrasado" para a equipe e os gestores.

## API (principais rotas)
Documentação interativa em `http://127.0.0.1:8000/api/docs` com o sistema em execução.

| Rota | Perfil |
|---|---|
| `POST /api/auth/login`, `/logout`, `/trocar-senha`, `GET /api/auth/eu` | todos |
| `POST /api/triagem/previa` | todos (não grava nada) |
| `POST /api/tickets` | colaborador |
| `GET /api/tickets`, `GET /api/tickets/{id}` | escopo por perfil |
| `POST /api/tickets/{id}/assumir`, `/atribuir`, `/departamento`, `/classificacao`, `/criticidade`, `/status`, `/resolver` | técnico do departamento |
| `POST /api/tickets/{id}/comentarios`, `/anexos` | colaborador dono ou técnico do departamento |
| `POST /api/tickets/{id}/avaliacao` | colaborador dono |
| `GET /api/dashboard` | técnico (próprio departamento) e gestor |
| `GET /api/relatorios/{tipo}?formato=csv|xlsx|pdf` | gestor |
| `/api/gestao/...` (departamentos, categorias, termos, SLA, usuários, configurações, auditoria, backups) | gestor |
