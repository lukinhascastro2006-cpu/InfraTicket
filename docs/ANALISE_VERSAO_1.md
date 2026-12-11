# Análise do InfraTicket 1.0 (ponto de partida da versão 2.0)

Análise feita sobre o ZIP da versão 1.0 (HTML, CSS e JavaScript puro com LocalStorage) antes de qualquer modificação.

## 1. O que já estava implementado
| Funcionalidade | Situação na 1.0 | Na 2.0 |
|---|---|---|
| Login com perfis Usuário e Administrador | Simulado no navegador (`auth.js`) | Mantido, agora processado no servidor |
| Áreas BROKEN / REDES / CLIENTE | Fixas em `config.js` | Viraram **departamentos cadastráveis** (lista inicial da nova especificação) |
| Abertura de ticket com criticidade escolhida pelo usuário | Sim | Mantido. A criticidade informada nunca é sobrescrita |
| Triagem por palavras-chave (palavra inteira) | Sim, sem pesos | Mantida e ampliada: pesos, bônus, confiança, justificativa, prioridade e procedimentos |
| Sugestão de criticidade | Sim | Mantida: termos por nível + termos de impacto coletivo |
| Fila do administrador com filtros e indicadores | Sim | Mantida e ampliada (abas, pesquisa, SLA, gráficos) |
| Assumir, alterar status, observação, resolver | Sim | Mantido. Observação virou conversa (pública ou nota interna) |
| Histórico do ticket | Sim (texto livre) | Agora é auditoria com antes/depois, protegida contra alteração |
| Resposta do usuário em "Aguardando informações" | Sim | Mantida. A resposta retoma o atendimento automaticamente |
| Anexo de imagem | Sim (imagem em base64 no LocalStorage) | Imagens, PDFs e documentos salvos em disco, com validação |
| Redefinir dados do protótipo | Sim | Substituído por **backup e restauração** (não faz sentido apagar dados reais) |

## 2. Problemas encontrados
**Segurança**
- As senhas de todos os usuários estavam escritas em `js/auth.js`. Qualquer pessoa podia lê-las pelo navegador.
- As permissões eram verificadas só no navegador. Pelo console era possível chamar `Database.listarTickets()` e ver tickets de outras áreas, ou editar o LocalStorage.
- A sessão ficava no `sessionStorage`, legível e alterável pelo JavaScript.
- Não havia limite de tentativas de login.

**Lógica e dados**
- O LocalStorage pertence a um navegador. Dois computadores, ou dois navegadores, não compartilhavam tickets.
- Não havia integridade referencial: um ticket podia apontar para um usuário inexistente.
- O histórico podia ser apagado ou editado direto no LocalStorage.
- A numeração dos tickets dependia de um contador no navegador. Limpar os dados reiniciava a numeração.
- Imagens em base64 ocupavam o limite de cerca de 5 MB do LocalStorage rapidamente.
- Não havia prazos (SLA), notificações nem indicadores de tempo.

**Organização e código duplicado**
- Regras de negócio (`tickets.js`) misturadas com o armazenamento e executadas no cliente.
- Código de tabela, modal e histórico repetido em `usuario.js` e `admin.js`.
- A associação categoria → área ficava "a validar" no código, sem tela para editar.

## 3. Decisões da versão 2.0
1. **Backend local em Python (FastAPI + SQLAlchemy + Pydantic) com SQLite.** Regras, permissões e validações saíram do navegador. O frontend continua em HTML, CSS e JavaScript puro, porque não havia motivo técnico forte para adotar um framework.
2. **Departamentos.** Conforme decidido, a lista inicial segue a nova especificação: Infraestrutura, Redes, Hardware, Software, Segurança da Informação, Sistemas, Acessos e Permissões. Hardware vai para Infraestrutura, como no exemplo do superaquecimento. Os departamentos BROKEN e CLIENTE deixaram de existir no cadastro inicial; o gestor pode recriá-los a qualquer momento pela tela de departamentos.
3. **O seletor de "tipo de acesso" e de área saiu da tela de login.** Perfil e departamento agora vêm da conta, no servidor. Escolhê-los na tela era necessário apenas na simulação.
4. **Pasta `frontend/`.** As pastas `login/`, `usuario/`, `administrador/`, `css/`, `js/` e `assets/` foram mantidas com os mesmos nomes, dentro de `frontend/`, para separar a interface do backend.
5. **Dados fictícios.** Continuam fora: o banco começa sem tickets. Só as contas de demonstração são criadas, e podem ser desativadas pelo gestor.
