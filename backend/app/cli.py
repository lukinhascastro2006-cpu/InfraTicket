"""
Ferramentas de linha de comando (usadas pelos arquivos .bat).

  python -m app.cli redefinir-senha <login>   → gera senha temporária (gestor sem acesso)
  python -m app.cli backup                     → gera um backup manual
  python -m app.cli restaurar <arquivo.zip>    → restaura um backup (com backup de segurança antes)
  python -m app.cli verificar                  → confere a integridade do banco e da auditoria

Quem executa estes comandos precisa ter acesso ao computador e à pasta do
sistema — por isso eles servem como recuperação de acesso no ambiente local.
"""
import sys
from pathlib import Path

from sqlalchemy import func, select

from . import database
from .models import Sessao, Usuario
from .security import encerrar_todas_sessoes, gerar_hash, gerar_senha_temporaria
from .seed import inicializar_banco
from .services import backup
from .services.auditoria import registrar_auditoria, verificar_integridade


def redefinir_senha(login: str) -> int:
    with database.SessaoLocal() as db:
        u = db.scalar(select(Usuario).where(func.lower(Usuario.login) == login.lower().strip()))
        if not u:
            print(f"[ERRO] Usuário '{login}' não encontrado.")
            gestores = db.scalars(select(Usuario.login).where(Usuario.perfil == "gestor", Usuario.ativo.is_(True))).all()
            if gestores:
                print("       Gestores ativos:", ", ".join(gestores))
            return 1
        senha = gerar_senha_temporaria()
        u.senha_hash, u.trocar_senha, u.ativo = gerar_hash(senha), True, True
        encerrar_todas_sessoes(db, u.id)
        db.query(Sessao).filter(Sessao.usuario_id == u.id).delete()
        registrar_auditoria(db, None, "Senha redefinida pela linha de comando", "usuario", u.id, u.login)
        db.commit()
        print(f"\n  Usuário: {u.login} ({u.nome})")
        print(f"  Senha temporária: {senha}")
        print("  No próximo login será obrigatório criar uma nova senha.\n")
    return 0


def principal(args: list[str]) -> int:
    inicializar_banco()
    if not args:
        print(__doc__)
        return 1
    cmd = args[0]
    if cmd == "redefinir-senha" and len(args) == 2:
        return redefinir_senha(args[1])
    if cmd == "backup":
        arq = backup.gerar("manual")
        with database.SessaoLocal() as db:
            registrar_auditoria(db, None, "Backup gerado pela linha de comando", "backup", "", arq.name)
            db.commit()
        print(f"Backup gerado: {arq}")
        return 0
    if cmd == "restaurar" and len(args) == 2:
        caminho = Path(args[1])
        if not caminho.is_file():
            print(f"[ERRO] Arquivo não encontrado: {caminho}")
            return 1
        try:
            r = backup.restaurar(caminho)
        except backup.ErroBackup as e:
            print(f"[ERRO] {e}")
            return 1
        inicializar_banco()
        with database.SessaoLocal() as db:
            db.query(Sessao).delete()
            registrar_auditoria(db, None, "Backup restaurado pela linha de comando", "backup", "",
                                f"{caminho.name}; backup de segurança {r['backup_de_seguranca']}")
            db.commit()
        print(f"Backup restaurado. Backup de segurança do estado anterior: {r['backup_de_seguranca']}")
        return 0
    if cmd == "verificar":
        import sqlite3
        from . import config
        con = sqlite3.connect(config.BANCO)
        ok_banco = con.execute("PRAGMA integrity_check").fetchone()[0]
        con.close()
        with database.SessaoLocal() as db:
            r = verificar_integridade(db)
        print(f"Banco de dados: {ok_banco}")
        for nome, v in r.items():
            print(f"{nome}: {v['registros_verificados']} registro(s) — "
                  f"{'íntegro' if v['integro'] else 'INCONSISTENTE a partir do registro ' + str(v['primeiro_registro_inconsistente'])}")
        return 0 if ok_banco == "ok" and all(v["integro"] for v in r.values()) else 2
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
