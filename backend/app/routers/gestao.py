"""Rotas exclusivas do GESTOR: cadastros, regras de triagem, SLA, usuários,
configurações, auditoria e backup."""
import logging
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import database
from ..database import obter_db
from ..models import (Auditoria, Categoria, CorrecaoTriagem, Departamento, PalavraChave, PoliticaSLA, Sessao,
                      TermoCriticidade, Ticket, Usuario)
from ..schemas import (CategoriaEntrada, ConfiguracaoEntrada, DepartamentoEntrada, PoliticaSLAEntrada,
                       TermoCriticidadeEntrada, UsuarioAtualizar, UsuarioCriar)
from ..security import encerrar_todas_sessoes, exigir_perfil, gerar_hash, gerar_senha_temporaria
from ..services import backup as srv_backup
from ..services import configuracoes
from ..services.auditoria import registrar_auditoria, verificar_integridade

router = APIRouter(prefix="/api/gestao", tags=["Gestão"])
gestor = exigir_perfil("gestor")
log = logging.getLogger("infraticket")


def _salvar(db: Session, mensagem_conflito: str):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, mensagem_conflito)


# ---------------- Departamentos ----------------
@router.get("/departamentos")
def listar_departamentos(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    deps = db.scalars(select(Departamento).order_by(Departamento.nome)).all()
    tecnicos = dict(db.execute(select(Usuario.departamento_id, func.count()).where(Usuario.perfil == "tecnico",
                               Usuario.ativo.is_(True)).group_by(Usuario.departamento_id)).all())
    return [{"id": d.id, "nome": d.nome, "descricao": d.descricao, "ativo": d.ativo,
             "tecnicos": tecnicos.get(d.id, 0)} for d in deps]


@router.post("/departamentos", status_code=201)
def criar_departamento(dados: DepartamentoEntrada, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    d = Departamento(**dados.model_dump())
    db.add(d)
    db.flush()
    registrar_auditoria(db, u, "Departamento criado", "departamento", d.id, d.nome)
    _salvar(db, "Já existe um departamento com este nome.")
    return {"id": d.id}


@router.put("/departamentos/{dep_id}")
def editar_departamento(dep_id: int, dados: DepartamentoEntrada, u: Usuario = Depends(gestor),
                        db: Session = Depends(obter_db)):
    d = db.get(Departamento, dep_id) or _404()
    if not dados.ativo and d.ativo:
        if db.scalar(select(func.count()).select_from(Categoria).where(Categoria.departamento_id == d.id,
                                                                       Categoria.ativo.is_(True))):
            raise HTTPException(409, "Mova as categorias ativas deste departamento antes de desativá-lo.")
    antes = f"{d.nome} (ativo={d.ativo})"
    for k, v in dados.model_dump().items():
        setattr(d, k, v)
    registrar_auditoria(db, u, "Departamento alterado", "departamento", d.id, f"{antes} → {d.nome} (ativo={d.ativo})")
    _salvar(db, "Já existe um departamento com este nome.")
    return {"ok": True}


def _404():
    raise HTTPException(404, "Registro não encontrado.")


# ---------------- Categorias e palavras-chave ----------------
def _categoria_json(c: Categoria) -> dict:
    return {"id": c.id, "nome": c.nome, "descricao": c.descricao, "departamento_id": c.departamento_id,
            "departamento": c.departamento.nome, "procedimentos": c.procedimentos, "ativo": c.ativo,
            "palavras": [{"termo": p.termo, "peso": p.peso} for p in c.palavras]}


@router.get("/categorias")
def listar_categorias(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    q = select(Categoria).options(selectinload(Categoria.palavras), selectinload(Categoria.departamento))
    return [_categoria_json(c) for c in db.scalars(q.order_by(Categoria.nome))]


def _aplicar_categoria(db: Session, c: Categoria, dados: CategoriaEntrada):
    dep = db.get(Departamento, dados.departamento_id)
    if not dep or not dep.ativo:
        raise HTTPException(422, "Departamento inválido.")
    c.nome, c.descricao, c.departamento_id = dados.nome, dados.descricao, dados.departamento_id
    c.procedimentos, c.ativo = dados.procedimentos, dados.ativo
    termos = {}
    for p in dados.palavras:
        termos[p.termo.lower()] = p.peso  # remove duplicadas
    c.palavras.clear()
    db.flush()
    c.palavras.extend(PalavraChave(termo=t, peso=p) for t, p in termos.items())


@router.post("/categorias", status_code=201)
def criar_categoria(dados: CategoriaEntrada, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    c = Categoria(nome=dados.nome, departamento_id=dados.departamento_id)
    db.add(c)
    _aplicar_categoria(db, c, dados)
    db.flush()
    registrar_auditoria(db, u, "Categoria criada", "categoria", c.id,
                        f"{c.nome} → departamento {dados.departamento_id}; {len(dados.palavras)} palavra(s)-chave")
    _salvar(db, "Já existe uma categoria com este nome.")
    return {"id": c.id}


@router.put("/categorias/{cat_id}")
def editar_categoria(cat_id: int, dados: CategoriaEntrada, u: Usuario = Depends(gestor),
                     db: Session = Depends(obter_db)):
    c = db.get(Categoria, cat_id) or _404()
    antes = f"{c.nome}, departamento {c.departamento.nome}, {len(c.palavras)} palavra(s)"
    _aplicar_categoria(db, c, dados)
    db.flush()
    db.refresh(c)
    registrar_auditoria(db, u, "Regra de triagem alterada", "categoria", c.id,
                        f"Antes: {antes}. Depois: {c.nome}, departamento {c.departamento.nome}, "
                        f"{len(c.palavras)} palavra(s).")
    _salvar(db, "Já existe uma categoria com este nome.")
    return {"ok": True}


@router.get("/termos-criticidade")
def listar_termos(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    return [{"id": t.id, "termo": t.termo, "nivel": t.nivel, "tipo": t.tipo}
            for t in db.scalars(select(TermoCriticidade).order_by(TermoCriticidade.tipo, TermoCriticidade.termo))]


@router.post("/termos-criticidade", status_code=201)
def criar_termo(dados: TermoCriticidadeEntrada, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    t = TermoCriticidade(termo=dados.termo.lower(), nivel=dados.nivel, tipo=dados.tipo)
    db.add(t)
    db.flush()
    registrar_auditoria(db, u, "Termo de criticidade criado", "termo", t.id, f"{t.termo} → {t.nivel} ({t.tipo})")
    _salvar(db, "Este termo já está cadastrado.")
    return {"id": t.id}


@router.delete("/termos-criticidade/{termo_id}")
def excluir_termo(termo_id: int, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    t = db.get(TermoCriticidade, termo_id) or _404()
    registrar_auditoria(db, u, "Termo de criticidade removido", "termo", t.id, f"{t.termo} → {t.nivel} ({t.tipo})")
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.get("/triagem/correcoes")
def correcoes(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    """Correções feitas pelos técnicos: ajudam a ajustar as palavras-chave."""
    itens = db.scalars(select(CorrecaoTriagem).order_by(CorrecaoTriagem.id.desc()).limit(100)).all()
    return [{"ticket_id": c.ticket_id, "codigo": f"IT-{c.ticket_id:05d}", "de": c.categoria_anterior,
             "para": c.categoria_nova, "dep_de": c.departamento_anterior, "dep_para": c.departamento_novo,
             "texto": c.texto[:300], "em": c.criado_em.isoformat()} for c in itens]


# ---------------- SLA ----------------
@router.get("/sla")
def listar_sla(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    from ..models import CRITICIDADES
    pol = {p.criticidade: p for p in db.scalars(select(PoliticaSLA))}
    return {"politicas": [{"criticidade": c, "primeiro_atendimento_min": pol[c].primeiro_atendimento_min,
                           "resolucao_min": pol[c].resolucao_min, "atualizacao_min": pol[c].atualizacao_min}
                          for c in CRITICIDADES if c in pol],
            "horario_atendimento": configuracoes.obter(db, "horario_atendimento"),
            "feriados": configuracoes.obter(db, "feriados"),
            "criticos_24x7": configuracoes.obter(db, "criticos_24x7"),
            "sla_alerta_percentual": configuracoes.obter(db, "sla_alerta_percentual")}


@router.put("/sla")
def salvar_sla(politicas: list[PoliticaSLAEntrada], u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    for p in politicas:
        reg = db.scalar(select(PoliticaSLA).where(PoliticaSLA.criticidade == p.criticidade)) or _404()
        if p.resolucao_min < p.primeiro_atendimento_min:
            raise HTTPException(422, f"{p.criticidade}: o prazo de resolução deve ser maior que o de primeiro atendimento.")
        reg.primeiro_atendimento_min, reg.resolucao_min, reg.atualizacao_min = \
            p.primeiro_atendimento_min, p.resolucao_min, p.atualizacao_min
    registrar_auditoria(db, u, "Política de SLA alterada", "sla", "",
                        "; ".join(f"{p.criticidade}: {p.primeiro_atendimento_min}/{p.resolucao_min}/"
                                  f"{p.atualizacao_min} min" for p in politicas) +
                        ". Vale para tickets abertos a partir de agora.")
    db.commit()
    return {"ok": True}


# ---------------- Configurações ----------------
@router.get("/configuracoes")
def listar_config(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    return configuracoes.todas(db)


def _validar_config(chave: str, valor):
    import re
    from datetime import date
    if chave not in configuracoes.PADROES:
        raise HTTPException(404, "Configuração desconhecida.")
    padrao = configuracoes.PADROES[chave]["valor"]
    if isinstance(padrao, bool):
        if not isinstance(valor, bool):
            raise HTTPException(422, "Valor deve ser verdadeiro ou falso.")
    elif isinstance(padrao, int):
        if not isinstance(valor, int) or isinstance(valor, bool) or not 0 <= valor <= 1000:
            raise HTTPException(422, "Valor numérico inválido.")
        if chave == "anexo_tamanho_max_mb" and not 1 <= valor <= 50:
            raise HTTPException(422, "O limite de anexo deve ficar entre 1 e 50 MB.")
        if chave == "sla_alerta_percentual" and not 10 <= valor <= 99:
            raise HTTPException(422, "O alerta deve ficar entre 10% e 99% do prazo.")
    elif chave == "horario_atendimento":
        ok = isinstance(valor, dict) and all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d|24:00", str(valor.get(k, "")))
                                             for k in ("inicio", "fim"))
        dias = valor.get("dias") if isinstance(valor, dict) else None
        if not ok or not isinstance(dias, list) or not dias or any(d not in range(7) for d in dias) \
                or valor["inicio"] >= valor["fim"]:
            raise HTTPException(422, "Horário inválido: use HH:MM, início antes do fim e ao menos um dia útil.")
    elif chave == "feriados":
        if not isinstance(valor, list) or len(valor) > 200:
            raise HTTPException(422, "Lista de feriados inválida.")
        try:
            [date.fromisoformat(v) for v in valor]
        except (TypeError, ValueError):
            raise HTTPException(422, "Use datas no formato AAAA-MM-DD.")
    elif chave == "triagem_motor":
        from ..services.triagem import MOTORES
        if valor not in MOTORES:
            raise HTTPException(422, f"Motor desconhecido. Disponíveis: {', '.join(MOTORES)}.")
    elif chave == "departamento_padrao":
        if not isinstance(valor, str) or not valor.strip():
            raise HTTPException(422, "Informe o nome do departamento.")


@router.put("/configuracoes/{chave}")
def salvar_config(chave: str, dados: ConfiguracaoEntrada, u: Usuario = Depends(gestor),
                  db: Session = Depends(obter_db)):
    _validar_config(chave, dados.valor)
    if chave == "departamento_padrao" and not db.scalar(select(Departamento).where(Departamento.nome == dados.valor)):
        raise HTTPException(422, "Departamento não encontrado.")
    anterior = configuracoes.obter(db, chave)
    configuracoes.definir(db, chave, dados.valor)
    registrar_auditoria(db, u, "Configuração alterada", "configuracao", chave, f"{anterior} → {dados.valor}")
    db.commit()
    return {"ok": True}


# ---------------- Usuários ----------------
def _usuario_json(x: Usuario) -> dict:
    return {"id": x.id, "nome": x.nome, "login": x.login, "email": x.email, "perfil": x.perfil,
            "departamento_id": x.departamento_id, "departamento": x.departamento.nome if x.departamento else None,
            "ativo": x.ativo, "demo": x.demo, "trocar_senha": x.trocar_senha,
            "ultimo_login_em": x.ultimo_login_em.isoformat() if x.ultimo_login_em else None}


@router.get("/usuarios")
def listar_usuarios(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    q = select(Usuario).options(selectinload(Usuario.departamento)).order_by(Usuario.perfil, Usuario.nome)
    return [_usuario_json(x) for x in db.scalars(q)]


def _validar_departamento_perfil(db, perfil, departamento_id):
    if perfil == "tecnico":
        d = db.get(Departamento, departamento_id) if departamento_id else None
        if not d or not d.ativo:
            raise HTTPException(422, "Técnicos precisam estar vinculados a um departamento ativo.")
        return departamento_id
    return None


@router.post("/usuarios", status_code=201)
def criar_usuario(dados: UsuarioCriar, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    dep = _validar_departamento_perfil(db, dados.perfil, dados.departamento_id)
    senha = gerar_senha_temporaria()
    novo = Usuario(nome=dados.nome, login=dados.login, email=dados.email, perfil=dados.perfil,
                   departamento_id=dep, senha_hash=gerar_hash(senha), trocar_senha=True)
    db.add(novo)
    db.flush()
    registrar_auditoria(db, u, "Usuário criado", "usuario", novo.id, f"{novo.login} ({novo.perfil})")
    _salvar(db, "Login ou e-mail já cadastrado.")
    # A senha temporária é mostrada UMA vez para o gestor entregar ao usuário
    return {"id": novo.id, "senha_temporaria": senha}


@router.put("/usuarios/{uid}")
def editar_usuario(uid: int, dados: UsuarioAtualizar, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    x = db.get(Usuario, uid) or _404()
    if x.id == u.id and (dados.perfil != "gestor" or not dados.ativo):
        raise HTTPException(409, "Você não pode remover seu próprio acesso de gestor.")
    dep = _validar_departamento_perfil(db, dados.perfil, dados.departamento_id)
    antes = f"{x.perfil}/{x.departamento_id}/ativo={x.ativo}"
    x.nome, x.email, x.perfil, x.departamento_id, x.ativo = dados.nome, dados.email, dados.perfil, dep, dados.ativo
    if not x.ativo:
        encerrar_todas_sessoes(db, x.id)
    registrar_auditoria(db, u, "Usuário alterado", "usuario", x.id,
                        f"{x.login}: {antes} → {x.perfil}/{x.departamento_id}/ativo={x.ativo}")
    _salvar(db, "E-mail já cadastrado.")
    return {"ok": True}


@router.post("/usuarios/{uid}/redefinir-senha")
def redefinir_senha(uid: int, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    """Recuperação de senha adequada ao ambiente local: o gestor gera uma senha
    temporária, que o usuário é obrigado a trocar no próximo login."""
    x = db.get(Usuario, uid) or _404()
    senha = gerar_senha_temporaria()
    x.senha_hash, x.trocar_senha = gerar_hash(senha), True
    encerrar_todas_sessoes(db, x.id)
    registrar_auditoria(db, u, "Senha redefinida pelo gestor", "usuario", x.id, x.login)
    db.commit()
    return {"senha_temporaria": senha}


@router.post("/usuarios/{uid}/anonimizar")
def anonimizar(uid: int, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    """LGPD: remove os dados pessoais de um usuário desligado, mantendo os
    tickets e a auditoria (que precisam continuar íntegros)."""
    x = db.get(Usuario, uid) or _404()
    if x.id == u.id:
        raise HTTPException(409, "Você não pode anonimizar a própria conta.")
    x.nome, x.email, x.login = f"Usuário removido #{x.id}", f"removido-{x.id}@anonimizado.local", f"removido-{x.id}"
    x.ativo, x.senha_hash = False, gerar_hash(gerar_senha_temporaria())
    encerrar_todas_sessoes(db, x.id)
    registrar_auditoria(db, u, "Usuário anonimizado (LGPD)", "usuario", x.id, "Dados pessoais removidos.")
    db.commit()
    return {"ok": True}


@router.post("/demo/desativar")
def desativar_demo(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    contas = db.scalars(select(Usuario).where(Usuario.demo.is_(True), Usuario.id != u.id)).all()
    for x in contas:
        x.ativo = False
        encerrar_todas_sessoes(db, x.id)
    registrar_auditoria(db, u, "Contas de demonstração desativadas", "usuario", "", f"{len(contas)} conta(s)")
    db.commit()
    return {"desativadas": len(contas)}


# ---------------- Auditoria ----------------
@router.get("/auditoria")
def auditoria(acao: str | None = None, pagina: int = 1, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    q = select(Auditoria)
    if acao:
        q = q.where(Auditoria.acao.ilike(f"%{acao[:60]}%"))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    itens = db.scalars(q.order_by(Auditoria.id.desc()).offset((max(1, pagina) - 1) * 50).limit(50)).all()
    return {"total": total, "pagina": pagina,
            "itens": [{"id": a.id, "usuario": a.usuario_nome, "acao": a.acao, "entidade": a.entidade,
                       "entidade_id": a.entidade_id, "detalhe": a.detalhe, "criado_em": a.criado_em.isoformat()}
                      for a in itens]}


@router.get("/auditoria/integridade")
def integridade(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    return verificar_integridade(db)


@router.get("/resumo-sistema")
def resumo_sistema(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    from .. import config
    tamanho_banco = config.BANCO.stat().st_size if config.BANCO.exists() else 0
    tamanho_anexos = sum(p.stat().st_size for p in config.PASTA_ANEXOS.rglob("*") if p.is_file()) \
        if config.PASTA_ANEXOS.exists() else 0
    return {"versao": config.VERSAO, "pasta_dados": str(config.DADOS), "tamanho_banco": tamanho_banco,
            "tamanho_anexos": tamanho_anexos, "tickets": db.scalar(select(func.count()).select_from(Ticket)),
            "usuarios_ativos": db.scalar(select(func.count()).select_from(Usuario).where(Usuario.ativo.is_(True))),
            "contas_demo_ativas": db.scalar(select(func.count()).select_from(Usuario)
                                            .where(Usuario.demo.is_(True), Usuario.ativo.is_(True))),
            "sessoes_ativas": db.scalar(select(func.count()).select_from(Sessao))}


# ---------------- Backup ----------------
@router.get("/backups")
def listar_backups(u: Usuario = Depends(gestor)):
    return srv_backup.listar()


@router.post("/backups", status_code=201)
def gerar_backup(u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    try:
        arq = srv_backup.gerar("manual")
    except srv_backup.ErroBackup as e:
        raise HTTPException(409, str(e))
    registrar_auditoria(db, u, "Backup gerado", "backup", "", arq.name)
    db.commit()
    log.info("Backup manual gerado: %s", arq.name)
    return {"nome": arq.name}


@router.get("/backups/{nome}")
def baixar_backup(nome: str, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    try:
        arq = srv_backup.localizar(nome)
    except srv_backup.ErroBackup as e:
        raise HTTPException(404, str(e))
    registrar_auditoria(db, u, "Backup baixado", "backup", "", nome)
    db.commit()
    return FileResponse(arq, media_type="application/zip", filename=nome)


def _restaurar(caminho: Path, nome: str, u: Usuario, db: Session):
    usuario_nome = u.nome
    db.close()
    try:
        resultado = srv_backup.restaurar(caminho)
    except srv_backup.ErroBackup as e:
        raise HTTPException(422, str(e))
    # Após restaurar: recria o que faltar, encerra todas as sessões e registra
    from ..seed import inicializar_banco
    inicializar_banco()
    with database.SessaoLocal() as nova:
        nova.query(Sessao).delete()
        registrar_auditoria(nova, None, "Backup restaurado", "backup", "",
                            f"Arquivo {nome} restaurado por {usuario_nome}. "
                            f"Backup de segurança: {resultado['backup_de_seguranca']}")
        nova.commit()
    log.warning("Backup restaurado: %s (backup de segurança %s)", nome, resultado["backup_de_seguranca"])
    return {"ok": True, **resultado,
            "mensagem": "Backup restaurado. Todas as sessões foram encerradas: faça login novamente."}


@router.post("/backups/{nome}/restaurar")
def restaurar_backup(nome: str, u: Usuario = Depends(gestor), db: Session = Depends(obter_db)):
    try:
        arq = srv_backup.localizar(nome)
    except srv_backup.ErroBackup as e:
        raise HTTPException(404, str(e))
    return _restaurar(arq, nome, u, db)


@router.post("/backups/restaurar-arquivo")
async def restaurar_de_arquivo(arquivo: UploadFile = File(...), u: Usuario = Depends(gestor),
                               db: Session = Depends(obter_db)):
    if not (arquivo.filename or "").lower().endswith(".zip"):
        raise HTTPException(422, "Envie o arquivo .zip gerado pelo InfraTicket.")
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "enviado.zip"
        with open(destino, "wb") as f:
            shutil.copyfileobj(arquivo.file, f)
        return _restaurar(destino, arquivo.filename, u, db)
