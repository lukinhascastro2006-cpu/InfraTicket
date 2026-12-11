"""
Histórico dos tickets e auditoria do sistema.

Proteções contra alterações silenciosas:
1. Gatilhos (triggers) no SQLite bloqueiam UPDATE e DELETE nas tabelas
   'historico' e 'auditoria' — nem o próprio sistema consegue apagar.
2. Cada registro guarda o hash SHA-256 do registro anterior (encadeamento,
   como em um livro-razão). Se alguém editar o arquivo do banco por fora,
   a verificação de integridade aponta exatamente onde a cadeia quebrou.
"""
import hashlib
import json
import threading

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import Auditoria, Historico, Usuario, agora

_trava = threading.Lock()  # garante a ordem da cadeia com requisições simultâneas
HASH_INICIAL = "0" * 64

GATILHOS = [
    f"""CREATE TRIGGER IF NOT EXISTS {tabela}_bloqueia_{op.lower()}
        BEFORE {op} ON {tabela}
        BEGIN SELECT RAISE(ABORT, 'Registros de auditoria nao podem ser alterados ou excluidos'); END;"""
    for tabela in ("historico", "auditoria") for op in ("UPDATE", "DELETE")
]


def criar_gatilhos(conexao) -> None:
    for sql in GATILHOS:
        conexao.execute(text(sql))


def _calcular_hash(anterior: str, campos: dict) -> str:
    conteudo = anterior + "|" + json.dumps(campos, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


_CAMPOS_HIST = ("ticket_id", "usuario_id", "usuario_nome", "acao", "status_anterior", "status_novo",
                "departamento_anterior", "departamento_novo", "responsavel_anterior",
                "responsavel_novo", "detalhe", "publico", "criado_em")
_CAMPOS_AUD = ("usuario_id", "usuario_nome", "acao", "entidade", "entidade_id", "detalhe", "criado_em")


def _campos(obj, nomes) -> dict:
    return {n: getattr(obj, n) for n in nomes}


def registrar_historico(db: Session, ticket_id: int, usuario: Usuario | None, acao: str, *,
                        status=(None, None), departamento=(None, None), responsavel=(None, None),
                        detalhe: str = "", publico: bool = True) -> Historico:
    """Adiciona um evento ao histórico do ticket (antes/depois de cada campo)."""
    with _trava:
        db.flush()
        anterior = db.scalar(select(Historico.hash).order_by(Historico.id.desc()).limit(1)) or HASH_INICIAL
        h = Historico(
            ticket_id=ticket_id, usuario_id=usuario.id if usuario else None,
            usuario_nome=usuario.nome if usuario else "Sistema", acao=acao,
            status_anterior=status[0], status_novo=status[1],
            departamento_anterior=departamento[0], departamento_novo=departamento[1],
            responsavel_anterior=responsavel[0], responsavel_novo=responsavel[1],
            detalhe=detalhe or "", publico=publico, criado_em=agora(), hash_anterior=anterior)
        h.hash = _calcular_hash(anterior, _campos(h, _CAMPOS_HIST))
        db.add(h)
        db.flush()
        return h


def registrar_auditoria(db: Session, usuario: Usuario | None, acao: str, entidade: str = "",
                        entidade_id="", detalhe: str = "") -> None:
    """Registra um evento do sistema. NUNCA coloque senhas ou tokens no detalhe."""
    with _trava:
        db.flush()
        anterior = db.scalar(select(Auditoria.hash).order_by(Auditoria.id.desc()).limit(1)) or HASH_INICIAL
        a = Auditoria(usuario_id=usuario.id if usuario else None,
                      usuario_nome=usuario.nome if usuario else "Sistema", acao=acao,
                      entidade=entidade, entidade_id=str(entidade_id or ""), detalhe=detalhe or "",
                      criado_em=agora(), hash_anterior=anterior)
        a.hash = _calcular_hash(anterior, _campos(a, _CAMPOS_AUD))
        db.add(a)
        db.flush()


def verificar_integridade(db: Session) -> dict:
    """Recalcula as duas cadeias e informa o primeiro registro inconsistente."""
    resultado = {}
    for nome, modelo, campos in (("historico", Historico, _CAMPOS_HIST), ("auditoria", Auditoria, _CAMPOS_AUD)):
        anterior, total, problema = HASH_INICIAL, 0, None
        for reg in db.scalars(select(modelo).order_by(modelo.id)):
            total += 1
            esperado = _calcular_hash(anterior, _campos(reg, campos))
            if reg.hash_anterior != anterior or reg.hash != esperado:
                problema = reg.id
                break
            anterior = reg.hash
        resultado[nome] = {"registros_verificados": total, "integro": problema is None,
                           "primeiro_registro_inconsistente": problema}
    return resultado
