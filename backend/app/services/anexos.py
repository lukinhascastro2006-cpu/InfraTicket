"""
Gestão de anexos.

Segurança aplicada a cada arquivo enviado:
  • limite de tamanho (configurável) e de quantidade por ticket;
  • extensão permitida (lista branca em config.py);
  • conteúdo real conferido pela "assinatura" do arquivo (magic bytes) —
    um .exe renomeado para .pdf é recusado;
  • documentos do Office com macros (vbaProject.bin) são recusados;
  • o arquivo é gravado com um nome aleatório (UUID), fora da pasta pública,
    em dados/anexos/AAAA/MM/ — o nome original só é guardado no banco, já higienizado;
  • o download passa por uma rota que confere a permissão e envia o arquivo
    com cabeçalhos que impedem o navegador de executá-lo.
"""
import hashlib
import io
import re
import unicodedata
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..models import Anexo, Ticket, Usuario, agora
from . import configuracoes

MAX_POR_TICKET = 20


def nome_seguro(nome: str) -> str:
    """'../../Relatório final?.pdf' → 'Relatorio_final_.pdf'"""
    nome = Path(nome or "arquivo").name
    nome = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    nome = re.sub(r"[^A-Za-z0-9._ -]", "_", nome).strip(" .") or "arquivo"
    nome = re.sub(r"\s+", "_", nome)
    base, ext = (nome.rsplit(".", 1) + [""])[:2]
    return (base[:90] + ("." + ext.lower() if ext else ""))


def _conteudo_valido(ext: str, dados: bytes) -> bool:
    inicio = dados[:16]
    if ext == ".png":
        return inicio.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return inicio.startswith(b"\xff\xd8\xff")
    if ext == ".gif":
        return inicio[:6] in (b"GIF87a", b"GIF89a")
    if ext == ".webp":
        return inicio[:4] == b"RIFF" and dados[8:12] == b"WEBP"
    if ext == ".pdf":
        return inicio.startswith(b"%PDF-")
    if ext in (".txt", ".csv", ".log"):
        amostra = dados[:65536]
        if b"\x00" in amostra:
            return False
        for cod in ("utf-8", "cp1252"):
            try:
                amostra.decode(cod)
                return True
            except UnicodeDecodeError:
                continue
        return False
    if ext in (".docx", ".xlsx", ".pptx", ".odt", ".ods"):
        if not inicio.startswith(b"PK\x03\x04"):
            return False
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                nomes = z.namelist()
                if any(n.lower().endswith("vbaproject.bin") for n in nomes):
                    return False  # documento com macros
                if ext in (".odt", ".ods"):
                    return "mimetype" in nomes
                pasta = {".docx": "word/", ".xlsx": "xl/", ".pptx": "ppt/"}[ext]
                return "[Content_Types].xml" in nomes and any(n.startswith(pasta) for n in nomes)
        except zipfile.BadZipFile:
            return False
    return False


async def salvar(db: Session, u: Usuario, t: Ticket, arquivo: UploadFile, interno: bool = False) -> Anexo:
    limite_mb = int(configuracoes.obter(db, "anexo_tamanho_max_mb"))
    limite = limite_mb * 1024 * 1024
    total = db.scalar(select(func.count()).select_from(Anexo).where(Anexo.ticket_id == t.id))
    if total >= MAX_POR_TICKET:
        raise HTTPException(422, f"Limite de {MAX_POR_TICKET} anexos por ticket atingido.")

    nome = nome_seguro(arquivo.filename or "")
    ext = Path(nome).suffix.lower()
    if ext not in config.ANEXO_EXTENSOES:
        permitidas = ", ".join(sorted(config.ANEXO_EXTENSOES))
        raise HTTPException(422, f"Tipo de arquivo não permitido. Extensões aceitas: {permitidas}.")

    # Lê no máximo limite+1 bytes (não carrega arquivos gigantes na memória)
    dados = await arquivo.read(limite + 1)
    if len(dados) > limite:
        raise HTTPException(413, f"Arquivo maior que o limite de {limite_mb} MB.")
    if not dados:
        raise HTTPException(422, "Arquivo vazio.")
    if not _conteudo_valido(ext, dados):
        raise HTTPException(422, "O conteúdo do arquivo não corresponde à extensão informada ou não é permitido.")

    instante = agora()
    relativo = Path(f"{instante:%Y}") / f"{instante:%m}" / f"{uuid.uuid4().hex}{ext}"
    destino = config.PASTA_ANEXOS / relativo
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "xb") as f:   # 'x' = nunca sobrescreve um arquivo existente
        f.write(dados)

    anexo = Anexo(ticket_id=t.id, enviado_por_id=u.id, nome_original=nome, caminho_relativo=relativo.as_posix(),
                  tipo_mime=config.ANEXO_EXTENSOES[ext], tamanho=len(dados),
                  sha256=hashlib.sha256(dados).hexdigest(), interno=interno)
    db.add(anexo)
    db.flush()
    return anexo


def caminho(anexo: Anexo) -> Path:
    p = (config.PASTA_ANEXOS / anexo.caminho_relativo).resolve()
    if config.PASTA_ANEXOS.resolve() not in p.parents:  # proteção extra contra path traversal
        raise HTTPException(404, "Anexo não encontrado.")
    return p
