"""
Backup e restauração locais.

Um backup é um arquivo .zip em dados/backups/ contendo:
  manifest.json    → versão, data, tipo, contagens e hash SHA-256 do banco
  infraticket.db   → cópia consistente do banco (API de backup do SQLite,
                     segura mesmo com o sistema em uso)
  anexos/…         → todos os arquivos anexados

A restauração valida o arquivo (estrutura, hash, integridade do SQLite e
versão), cria AUTOMATICAMENTE um backup do estado atual e só então substitui
os dados. Em caso de falha, o estado anterior é recolocado.
"""
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from .. import config, database

PADRAO_NOME = re.compile(r"^infraticket_backup_\d{8}_\d{6}_(manual|automatico|pre-restauracao)\.zip$")


class ErroBackup(Exception):
    pass


def _sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _contagens(caminho_db: Path) -> dict:
    con = sqlite3.connect(caminho_db)
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # nomes fixos, não vêm do usuário
                for t in ("ticket", "usuario", "anexo", "historico")}
    finally:
        con.close()


def gerar(tipo: str = "manual") -> Path:
    config.PASTA_BACKUPS.mkdir(parents=True, exist_ok=True)
    instante = datetime.now()
    nome = f"infraticket_backup_{instante:%Y%m%d_%H%M%S}_{tipo}.zip"
    destino = config.PASTA_BACKUPS / nome
    if destino.exists():  # dois backups no mesmo segundo
        raise ErroBackup("Aguarde alguns segundos antes de gerar outro backup.")

    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "infraticket.db"
        origem = sqlite3.connect(config.BANCO)
        alvo = sqlite3.connect(copia)
        try:
            origem.backup(alvo)          # cópia consistente, mesmo com o banco em uso
        finally:
            alvo.close()
            origem.close()
        manifest = {"sistema": "InfraTicket", "versao": config.VERSAO, "versao_esquema": config.VERSAO_ESQUEMA,
                    "criado_em": instante.isoformat(timespec="seconds"), "tipo": tipo,
                    "sha256_banco": _sha256(copia), "contagens": _contagens(copia)}
        parcial = destino.with_suffix(".parcial")
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            z.write(copia, "infraticket.db")
            if config.PASTA_ANEXOS.exists():
                for arq in sorted(config.PASTA_ANEXOS.rglob("*")):
                    if arq.is_file():
                        z.write(arq, "anexos/" + arq.relative_to(config.PASTA_ANEXOS).as_posix())
        parcial.rename(destino)  # só aparece na lista quando estiver completo
    return destino


def listar() -> list[dict]:
    if not config.PASTA_BACKUPS.exists():
        return []
    itens = []
    for arq in sorted(config.PASTA_BACKUPS.glob("infraticket_backup_*.zip"), reverse=True):
        if not PADRAO_NOME.match(arq.name):
            continue
        info = {"nome": arq.name, "tamanho": arq.stat().st_size,
                "tipo": arq.stem.rsplit("_", 1)[-1]}
        try:
            with zipfile.ZipFile(arq) as z:
                m = json.loads(z.read("manifest.json"))
            info.update(criado_em=m.get("criado_em"), contagens=m.get("contagens"), versao=m.get("versao"))
        except Exception:  # noqa: BLE001
            info.update(criado_em=None, contagens=None, invalido=True)
        itens.append(info)
    return itens


def localizar(nome: str) -> Path:
    if not PADRAO_NOME.match(nome or ""):
        raise ErroBackup("Nome de backup inválido.")
    p = config.PASTA_BACKUPS / nome
    if not p.is_file():
        raise ErroBackup("Backup não encontrado.")
    return p


def limpar_automaticos(retencao: int) -> int:
    autos = sorted(config.PASTA_BACKUPS.glob("infraticket_backup_*_automatico.zip"), reverse=True)
    removidos = 0
    for arq in autos[max(1, retencao):]:
        arq.unlink(missing_ok=True)
        removidos += 1
    return removidos


def _membro_seguro(nome: str) -> bool:
    """Bloqueia 'zip slip' (../, caminhos absolutos) e arquivos inesperados."""
    if nome in ("manifest.json", "infraticket.db"):
        return True
    return bool(re.fullmatch(r"anexos/\d{4}/\d{2}/[0-9a-f]{32}\.[a-z]{2,5}", nome))


def validar(caminho_zip: Path, destino_tmp: Path) -> dict:
    """Extrai em pasta temporária e confere tudo. Devolve o manifesto."""
    try:
        z = zipfile.ZipFile(caminho_zip)
    except zipfile.BadZipFile:
        raise ErroBackup("O arquivo não é um backup válido (zip corrompido).")
    with z:
        nomes = [n for n in z.namelist() if not n.endswith("/")]
        if "manifest.json" not in nomes or "infraticket.db" not in nomes:
            raise ErroBackup("O arquivo não é um backup do InfraTicket.")
        invalidos = [n for n in nomes if not _membro_seguro(n)]
        if invalidos:
            raise ErroBackup(f"O backup contém arquivos não permitidos: {invalidos[0]}")
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("sistema") != "InfraTicket":
            raise ErroBackup("O arquivo não é um backup do InfraTicket.")
        if int(manifest.get("versao_esquema", 0)) > config.VERSAO_ESQUEMA:
            raise ErroBackup("Backup gerado por uma versão mais nova do InfraTicket.")
        z.extractall(destino_tmp, members=nomes)

    banco = destino_tmp / "infraticket.db"
    if _sha256(banco) != manifest.get("sha256_banco"):
        raise ErroBackup("O banco dentro do backup foi alterado ou está corrompido (hash diferente).")
    con = sqlite3.connect(banco)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ErroBackup("O banco dentro do backup está corrompido.")
        tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"ticket", "usuario", "historico"} <= tabelas:
            raise ErroBackup("O backup não contém as tabelas do InfraTicket.")
    finally:
        con.close()
    return manifest


def restaurar(caminho_zip: Path) -> dict:
    """Restaura um backup. Antes, salva o estado atual (backup pré-restauração)."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        extraido = tmp / "novo"
        extraido.mkdir()
        manifest = validar(caminho_zip, extraido)
        seguranca = gerar("pre-restauracao")

        antigo = tmp / "antigo"
        antigo.mkdir()
        database.fechar_conexoes()  # grava o WAL e fecha as conexões antes de trocar o arquivo
        try:
            shutil.copy2(config.BANCO, antigo / "infraticket.db")
            if config.PASTA_ANEXOS.exists():
                shutil.move(str(config.PASTA_ANEXOS), antigo / "anexos")
            for extra in ("-wal", "-shm"):  # arquivos auxiliares do modo WAL do banco antigo
                Path(str(config.BANCO) + extra).unlink(missing_ok=True)
            shutil.copy2(extraido / "infraticket.db", config.BANCO)
            if (extraido / "anexos").exists():
                shutil.copytree(extraido / "anexos", config.PASTA_ANEXOS)
            else:
                config.PASTA_ANEXOS.mkdir(parents=True, exist_ok=True)
        except Exception:
            # Desfaz: recoloca o estado anterior
            shutil.copy2(antigo / "infraticket.db", config.BANCO)
            if (antigo / "anexos").exists():
                shutil.rmtree(config.PASTA_ANEXOS, ignore_errors=True)
                shutil.move(str(antigo / "anexos"), config.PASTA_ANEXOS)
            database.reconectar()
            raise
        database.reconectar()
    return {"manifest": manifest, "backup_de_seguranca": seguranca.name}
