"""
Esquemas Pydantic: validação de TODOS os dados recebidos pela API.
Textos chegam já sem espaços nas pontas e com tamanho mínimo/máximo conferido.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Criticidade = Literal["Baixa", "Média", "Alta", "Crítica"]
Status = Literal["Aberto", "Em atendimento", "Aguardando informações", "Resolvido", "Encerrado"]
Perfil = Literal["colaborador", "tecnico", "gestor"]


def Texto(minimo: int = 1, maximo: int = 5000):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=minimo, max_length=maximo)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")  # recusa campos inesperados


# ---------- Autenticação ----------
class LoginEntrada(Entrada):
    identificador: Texto(1, 120)
    senha: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class TrocaSenhaEntrada(Entrada):
    senha_atual: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    nova_senha: Annotated[str, StringConstraints(min_length=8, max_length=128)]


# ---------- Tickets ----------
class TicketCriar(Entrada):
    titulo: Texto(5, 120)
    descricao: Texto(15, 5000)
    categoria_id: int | None = None
    criticidade: Criticidade
    tipo_problema: Literal["incidente", "solicitacao"] = "incidente"


class TriagemPrevia(Entrada):
    titulo: Texto(0, 120) = ""
    descricao: Texto(0, 5000) = ""
    categoria_id: int | None = None
    criticidade: Criticidade = "Média"
    tipo_problema: Literal["incidente", "solicitacao"] = "incidente"


class ComentarioEntrada(Entrada):
    texto: Texto(1, 5000)
    interno: bool = False


class StatusEntrada(Entrada):
    status: Status
    comentario: Texto(0, 2000) | None = None


class SolucaoEntrada(Entrada):
    solucao: Texto(10, 5000)


class AtribuirEntrada(Entrada):
    responsavel_id: int


class TransferirEntrada(Entrada):
    departamento_id: int
    motivo: Texto(5, 500)


class ReclassificarEntrada(Entrada):
    categoria_id: int
    motivo: Texto(5, 500)


class CriticidadeEntrada(Entrada):
    criticidade: Criticidade
    motivo: Texto(5, 500)


class AvaliacaoEntrada(Entrada):
    confirmar: bool = True
    nota: int | None = Field(default=None, ge=1, le=5)
    comentario: Texto(0, 1000) | None = None


# ---------- Gestão ----------
class DepartamentoEntrada(Entrada):
    nome: Texto(2, 60)
    descricao: Texto(0, 255) = ""
    ativo: bool = True


class PalavraEntrada(Entrada):
    termo: Texto(2, 60)
    peso: int = Field(ge=1, le=5)


class CategoriaEntrada(Entrada):
    nome: Texto(2, 60)
    descricao: Texto(0, 255) = ""
    departamento_id: int
    procedimentos: Texto(0, 3000) = ""
    ativo: bool = True
    palavras: list[PalavraEntrada] = Field(default_factory=list, max_length=200)


class TermoCriticidadeEntrada(Entrada):
    termo: Texto(2, 60)
    nivel: Criticidade
    tipo: Literal["nivel", "impacto"] = "nivel"


class PoliticaSLAEntrada(Entrada):
    criticidade: Criticidade
    primeiro_atendimento_min: int = Field(ge=1, le=60 * 24 * 30)
    resolucao_min: int = Field(ge=1, le=60 * 24 * 90)
    atualizacao_min: int = Field(ge=1, le=60 * 24 * 30)


class UsuarioCriar(Entrada):
    nome: Texto(3, 100)
    login: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z0-9._-]{3,50}$")]
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=120,
                                            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    perfil: Perfil
    departamento_id: int | None = None


class UsuarioAtualizar(Entrada):
    nome: Texto(3, 100)
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=120,
                                            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    perfil: Perfil
    departamento_id: int | None = None
    ativo: bool = True


class ConfiguracaoEntrada(Entrada):
    valor: object
