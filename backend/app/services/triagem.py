"""
TRIAGEM AUTOMÁTICA — classificação e direcionamento dos tickets.

Funciona 100 % offline, com regras e pontuação guardadas no banco
(o gestor edita palavras-chave, pesos e termos de criticidade na interface).

Como a pontuação funciona
-------------------------
1. O texto (título + descrição) é normalizado: minúsculas, sem acentos.
2. Para cada categoria, cada palavra-chave encontrada soma pontos:
      peso da palavra (1 a 5) × 2  se aparece no TÍTULO
      peso da palavra (1 a 5) × 1  se aparece na DESCRIÇÃO
   A busca é por palavra/expressão inteira (aceitando plural com "s"/"es"),
   então "rede" não é encontrada dentro de "parede".
3. A categoria escolhida pelo colaborador recebe um bônus configurável.
4. Vence a categoria com mais pontos. O departamento vem da categoria.
5. A confiança depende da pontuação e da diferença para a 2ª colocada.
6. A criticidade sugerida vem dos termos de criticidade; termos de
   impacto coletivo ("todos", "setor inteiro"...) elevam um nível.
7. Prioridade = o MAIOR nível entre o informado pelo colaborador e o
   sugerido (princípio da precaução). O técnico pode ajustar depois.

Preparado para IA
-----------------
Todo motor de triagem segue a interface `MotorTriagem`. Para integrar uma
IA no futuro (por exemplo, um modelo executado localmente), basta criar
uma classe com o método `classificar` e registrá-la em MOTORES. O motor de
regras continua sendo usado como reserva se a IA não estiver disponível,
então nenhuma API externa se torna obrigatória.
"""
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import CRITICIDADES, Categoria, Departamento, TermoCriticidade
from . import configuracoes

NOME_CATEGORIA_PADRAO = "Outros / Triagem manual"


# --------------------------------------------------------------------------
# Estruturas de entrada e saída
# --------------------------------------------------------------------------
@dataclass
class EntradaTriagem:
    titulo: str
    descricao: str
    criticidade_informada: str
    categoria_informada_id: int | None = None
    tipo_problema: str = "incidente"          # incidente | solicitacao


@dataclass
class ResultadoTriagem:
    categoria_id: int
    categoria: str
    departamento_id: int
    departamento: str
    criticidade_sugerida: str
    prioridade: str
    confianca: str                            # alta | media | baixa
    procedimentos: list[str]
    justificativa: list[str]
    ranking: list[dict] = field(default_factory=list)
    termos_criticidade: list[str] = field(default_factory=list)
    motor: str = "regras"

    def como_dict(self) -> dict:
        return asdict(self)


class MotorTriagem(Protocol):
    nome: str

    def classificar(self, db: Session, entrada: EntradaTriagem) -> ResultadoTriagem: ...


# --------------------------------------------------------------------------
# Funções de texto
# --------------------------------------------------------------------------
def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto or "")
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


_cache_regex: dict[str, re.Pattern] = {}


def _regex(termo: str) -> re.Pattern:
    if termo not in _cache_regex:
        t = re.escape(normalizar(termo)).replace(r"\ ", r"\s+").replace("\\-", "[- ]?")
        _cache_regex[termo] = re.compile(rf"(?<![a-z0-9]){t}(?:s|es)?(?![a-z0-9])")
    return _cache_regex[termo]


def contem(texto_normalizado: str, termo: str) -> bool:
    return bool(_regex(termo).search(texto_normalizado))


def _nivel(n: str) -> int:
    return CRITICIDADES.index(n)


# --------------------------------------------------------------------------
# Motor de regras (padrão, offline)
# --------------------------------------------------------------------------
class MotorRegras:
    nome = "regras"

    def classificar(self, db: Session, e: EntradaTriagem) -> ResultadoTriagem:
        titulo, descricao = normalizar(e.titulo), normalizar(e.descricao)
        bonus = int(configuracoes.obter(db, "triagem_bonus_categoria"))
        categorias = db.scalars(select(Categoria).where(Categoria.ativo.is_(True))
                                .options(selectinload(Categoria.palavras),
                                         selectinload(Categoria.departamento))).all()

        # 1) Pontuação por categoria
        ranking = []
        for cat in categorias:
            pontos, termos = 0, []
            for p in cat.palavras:
                no_titulo, na_desc = contem(titulo, p.termo), contem(descricao, p.termo)
                if no_titulo or na_desc:
                    ganho = p.peso * (2 if no_titulo else 0) + p.peso * (1 if na_desc else 0)
                    pontos += ganho
                    termos.append(f"{p.termo} (+{ganho})")
            escolhida = cat.id == e.categoria_informada_id
            if escolhida:
                pontos += bonus
            ranking.append({"categoria_id": cat.id, "categoria": cat.nome, "departamento": cat.departamento.nome,
                            "pontos": pontos, "termos": termos, "escolhida_pelo_usuario": escolhida})
        ranking.sort(key=lambda r: (r["pontos"], r["escolhida_pelo_usuario"]), reverse=True)

        justificativa: list[str] = []
        vencedora = ranking[0] if ranking and ranking[0]["pontos"] > 0 else None
        if vencedora:
            cat = next(c for c in categorias if c.id == vencedora["categoria_id"])
            segunda = ranking[1]["pontos"] if len(ranking) > 1 else 0
            margem = vencedora["pontos"] - segunda
            confianca = "alta" if vencedora["pontos"] >= 6 and margem >= 3 else \
                        "media" if vencedora["pontos"] >= 3 else "baixa"
            if vencedora["termos"]:
                justificativa.append(f"Termos que indicam a categoria {cat.nome}: " + ", ".join(vencedora["termos"]) + ".")
            if vencedora["escolhida_pelo_usuario"]:
                justificativa.append(f"O colaborador selecionou a categoria {cat.nome} (+{bonus} pontos).")
            justificativa.append(f"Pontuação: {vencedora['pontos']} pontos; segunda colocada com {segunda}.")
            if e.categoria_informada_id and not vencedora["escolhida_pelo_usuario"]:
                informada = next((r for r in ranking if r["categoria_id"] == e.categoria_informada_id), None)
                if informada:
                    justificativa.append(
                        f"A categoria informada ({informada['categoria']}) teve {informada['pontos']} pontos; "
                        f"o texto indica com mais força {cat.nome}.")
        else:
            cat = self._categoria_padrao(db, categorias)
            confianca = "baixa"
            justificativa.append("Nenhuma palavra-chave conhecida foi encontrada no texto.")
        justificativa.append(f"Categoria {cat.nome} → departamento responsável: {cat.departamento.nome}.")
        if confianca == "baixa":
            justificativa.append("Confiança baixa: recomenda-se conferir a classificação na triagem manual.")

        # 2) Criticidade sugerida
        sugerida, termos_crit, motivo = self._criticidade(db, titulo + " " + descricao, e.tipo_problema)
        justificativa.append(motivo)

        # 3) Prioridade
        prioridade = CRITICIDADES[max(_nivel(e.criticidade_informada), _nivel(sugerida))]
        if prioridade == e.criticidade_informada == sugerida:
            justificativa.append(f"Prioridade {prioridade}: criticidade informada e sugerida coincidem.")
        else:
            justificativa.append(
                f"Prioridade {prioridade}: maior nível entre o informado pelo colaborador "
                f"({e.criticidade_informada}) e o sugerido pelo sistema ({sugerida}).")

        procedimentos = [linha.strip() for linha in (cat.procedimentos or "").splitlines() if linha.strip()]
        return ResultadoTriagem(
            categoria_id=cat.id, categoria=cat.nome, departamento_id=cat.departamento_id,
            departamento=cat.departamento.nome, criticidade_sugerida=sugerida, prioridade=prioridade,
            confianca=confianca, procedimentos=procedimentos, justificativa=justificativa,
            ranking=[{k: r[k] for k in ("categoria", "departamento", "pontos")} for r in ranking[:4] if r["pontos"] > 0],
            termos_criticidade=termos_crit, motor=self.nome)

    def _criticidade(self, db: Session, texto: str, tipo: str):
        termos = db.scalars(select(TermoCriticidade)).all()
        niveis = [t for t in termos if t.tipo == "nivel" and contem(texto, t.termo)]
        impacto = [t for t in termos if t.tipo == "impacto" and contem(texto, t.termo)]
        if niveis:
            maior = max(niveis, key=lambda t: _nivel(t.nivel))
            nivel = _nivel(maior.nivel)
            achados = [f"{t.termo} ({t.nivel})" for t in niveis]
            motivo = f"Criticidade sugerida a partir de: {', '.join(achados)}."
        else:
            nivel = _nivel("Baixa" if tipo == "solicitacao" else "Média")
            achados = []
            motivo = ("Sem termos de urgência: solicitações começam em Baixa e incidentes em Média.")
        if impacto:
            nivel = min(nivel + 1, len(CRITICIDADES) - 1)
            achados += [f"{t.termo} (impacto coletivo)" for t in impacto]
            motivo += " Impacto coletivo detectado (" + ", ".join(t.termo for t in impacto) + "): +1 nível."
        return CRITICIDADES[nivel], achados, motivo

    def _categoria_padrao(self, db: Session, categorias) -> Categoria:
        cat = next((c for c in categorias if c.nome == NOME_CATEGORIA_PADRAO), None)
        if cat:
            return cat
        # Garante a existência da categoria de reserva
        nome_dep = configuracoes.obter(db, "departamento_padrao")
        dep = db.scalar(select(Departamento).where(Departamento.nome == nome_dep)) or \
            db.scalar(select(Departamento).order_by(Departamento.id))
        cat = Categoria(nome=NOME_CATEGORIA_PADRAO, descricao="Tickets não classificados automaticamente.",
                        departamento_id=dep.id)
        db.add(cat)
        db.flush()
        db.refresh(cat)
        return cat


# --------------------------------------------------------------------------
# Registro de motores
# --------------------------------------------------------------------------
MOTORES: dict[str, MotorTriagem] = {"regras": MotorRegras()}


def classificar(db: Session, entrada: EntradaTriagem) -> ResultadoTriagem:
    """Usa o motor configurado; se falhar, volta para o motor de regras."""
    motor = MOTORES.get(configuracoes.obter(db, "triagem_motor"), MOTORES["regras"])
    try:
        return motor.classificar(db, entrada)
    except Exception:  # noqa: BLE001 — qualquer falha do motor alternativo cai nas regras
        if motor is MOTORES["regras"]:
            raise
        return MOTORES["regras"].classificar(db, entrada)
