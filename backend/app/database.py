"""
Conexão com o banco SQLite (via SQLAlchemy).

- O arquivo do banco é criado automaticamente na primeira execução.
- A integridade referencial (chaves estrangeiras) é ATIVADA em toda conexão,
  porque o SQLite vem com ela desligada por padrão.
- Todo acesso ao banco usa o ORM do SQLAlchemy, que envia os valores como
  parâmetros — isso impede SQL Injection.
"""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config


class Base(DeclarativeBase):
    """Classe base de todos os modelos (tabelas)."""


def _criar_engine():
    eng = create_engine(
        f"sqlite:///{config.BANCO}",
        connect_args={"check_same_thread": False, "timeout": 15},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _ao_conectar(conexao, _):
        cur = conexao.cursor()
        cur.execute("PRAGMA foreign_keys = ON")      # integridade referencial
        cur.execute("PRAGMA busy_timeout = 10000")
        # WAL: leituras e gravações simultâneas sem travar o banco
        cur.execute("PRAGMA journal_mode = WAL")
        cur.execute("PRAGMA synchronous = NORMAL")
        cur.close()

    return eng


engine = _criar_engine()
SessaoLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def obter_db():
    """Dependência do FastAPI: abre uma sessão por requisição e fecha ao final."""
    db = SessaoLocal()
    try:
        yield db
    finally:
        db.close()


def fechar_conexoes() -> None:
    """Grava todo o conteúdo do WAL no arquivo principal e fecha as conexões."""
    try:
        with engine.connect() as c:
            c.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:  # noqa: BLE001
        pass
    engine.dispose()


def reconectar() -> None:
    """Recria a conexão (usado após restaurar um backup)."""
    global engine
    engine.dispose()
    engine = _criar_engine()
    SessaoLocal.configure(bind=engine)
