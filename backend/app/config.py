"""
InfraTicket 2.0 — Configurações da aplicação.

Valores fixos de infraestrutura (caminhos, porta, limites técnicos).
As REGRAS DE NEGÓCIO editáveis (SLA, horário de atendimento, departamentos,
palavras-chave...) ficam no banco de dados e são alteradas pelo gestor na
interface — não neste arquivo.
"""
import os
from pathlib import Path

# Pasta raiz do projeto (…/InfraTicket)
RAIZ = Path(__file__).resolve().parents[2]

# Pasta de dados: banco, anexos, backups e logs. Pode ser trocada pela
# variável de ambiente INFRATICKET_DADOS (usado nos testes automatizados).
DADOS = Path(os.environ.get("INFRATICKET_DADOS", RAIZ / "dados"))
BANCO = DADOS / "infraticket.db"
PASTA_ANEXOS = DADOS / "anexos"
PASTA_BACKUPS = DADOS / "backups"
PASTA_LOGS = DADOS / "logs"
FRONTEND = RAIZ / "frontend"

# Servidor: SOMENTE na própria máquina (não fica visível na rede local)
HOST = "127.0.0.1"
PORTA = int(os.environ.get("INFRATICKET_PORTA", "8000"))

VERSAO = "2.0.0"
VERSAO_ESQUEMA = 1  # incrementar quando a estrutura do banco mudar

# Sessão
COOKIE_SESSAO = "infraticket_sessao"
SESSAO_INATIVIDADE_MIN = 60        # expira após 60 min sem uso
SESSAO_DURACAO_MAX_H = 10          # expira de qualquer forma após 10 h

# Proteção contra tentativas excessivas de login
LOGIN_MAX_FALHAS_CONTA = 5         # falhas por conta…
LOGIN_MAX_FALHAS_ORIGEM = 20       # …ou por origem (IP)
LOGIN_JANELA_MIN = 15              # dentro desta janela → bloqueio temporário

# Cabeçalho exigido em requisições que alteram dados (proteção CSRF)
CABECALHO_CSRF = "X-InfraTicket"

# Anexos
ANEXO_EXTENSOES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".pdf": "application/pdf",
    ".txt": "text/plain", ".csv": "text/csv", ".log": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
}
ANEXO_IMAGENS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def preparar_pastas() -> None:
    """Cria as pastas de dados se ainda não existirem."""
    for pasta in (DADOS, PASTA_ANEXOS, PASTA_BACKUPS, PASTA_LOGS):
        pasta.mkdir(parents=True, exist_ok=True)
