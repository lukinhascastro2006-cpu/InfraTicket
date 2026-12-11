# Segurança e proteção de dados

## Medidas implementadas
| Tema | Como o InfraTicket trata |
|---|---|
| Senhas | Hash **Argon2id** (argon2-cffi, 64 MiB, 3 iterações). Política mínima: 8 caracteres com letras e números. Nenhuma senha fica no código do navegador |
| Autenticação | Feita no servidor. O tempo de resposta é o mesmo com login existente ou inexistente, para não revelar quais contas existem |
| Tentativas excessivas | 5 falhas por conta ou 20 por origem em 15 minutos bloqueiam novas tentativas por 15 minutos |
| Sessão | Token aleatório de 256 bits em cookie **HttpOnly** e **SameSite=Strict**. O banco guarda só o hash SHA-256 do token. A sessão expira após 60 min sem uso ou 10 h no total. Trocar a senha encerra as outras sessões |
| CSRF | Toda requisição que altera dados exige o cabeçalho `X-InfraTicket` e, se houver `Origin`, ele precisa ser o próprio sistema |
| Permissões | Verificadas no servidor em cada rota (perfil, departamento e dono do ticket). Um ticket sem permissão responde "não encontrado", sem revelar que existe |
| SQL Injection | Todo acesso usa o ORM SQLAlchemy com parâmetros. Não há SQL montado com texto do usuário |
| XSS | Todo texto é escapado (`UI.esc`) antes de entrar no HTML, e a política CSP proíbe scripts que não venham do próprio sistema (`script-src 'self'`) |
| Validação | Pydantic em todas as entradas (tamanhos, valores permitidos, campos extras recusados) |
| Anexos | Lista de extensões permitidas, conferência do conteúdo real (assinatura do arquivo), Office com macro recusado, limite de tamanho e de quantidade, nome aleatório fora da pasta pública, download só com permissão e com `Content-Disposition: attachment` + `nosniff` + CSP `sandbox`. Nada enviado é executado |
| Auditoria | Gatilhos no SQLite impedem UPDATE e DELETE no histórico e na auditoria. Cada registro guarda o hash do anterior, e a tela Auditoria → "Verificar integridade" detecta edições feitas fora do sistema |
| Relatórios | Proteção contra injeção de fórmulas em CSV e Excel (`=`, `+`, `-` e `@` no início viram texto) |
| Backup | Validação de estrutura, hash e integridade antes de restaurar, bloqueio de "zip slip" e backup de segurança automático antes de cada restauração |
| Rede | O servidor escuta **somente em 127.0.0.1**: outros computadores da rede não acessam |
| Erros e logs | Mensagens de erro sem detalhes internos. O log (`dados/logs`, com rotação) registra rota, status e duração, nunca senhas, tokens, e-mails ou conteúdo de tickets |

## LGPD — princípios aplicados
- **Finalidade e necessidade:** guardamos só nome, login, e-mail corporativo, departamento e o conteúdo dos chamados.
- **Transparência:** o aviso de privacidade fica na tela de login, e o histórico registra todas as alterações.
- **Segurança:** medidas da tabela acima.
- **Eliminação:** o gestor pode **anonimizar** um usuário desligado (nome, login e e-mail são apagados e a conta é desativada), preservando os tickets e a auditoria, que são registros do serviço.
- **Orientação aos usuários:** o formulário avisa para não informar senhas ou dados pessoais sensíveis nos chamados.

## Limites (leia antes de usar com dados reais)
O InfraTicket roda **localmente**. A proteção do banco (`dados/infraticket.db`), dos anexos e dos backups **depende também da segurança do computador**:
- use uma conta do Windows com senha e bloqueio de tela;
- mantenha o Windows e o antivírus atualizados;
- ative a criptografia de disco (BitLocker) se possível;
- restrinja o acesso à pasta `dados/` e guarde cópias dos backups em local seguro;
- antes do uso real, **desative as contas de demonstração** (Gestor → Usuários) e troque a senha do gestor.

O cookie não usa a opção `Secure` porque o sistema funciona em `http://127.0.0.1`. Para disponibilizar o sistema em rede, seria necessário configurar HTTPS e ativar `secure=True` em `security.configurar_cookie`.
