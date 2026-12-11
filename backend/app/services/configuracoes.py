"""
Configurações gerais (tabela 'configuracao'), com valores padrão.
O gestor altera esses valores pela tela de Configurações.
"""
import json

from sqlalchemy.orm import Session

from ..models import Configuracao

PADROES: dict[str, dict] = {
    "horario_atendimento": {
        "valor": {"inicio": "08:00", "fim": "18:00", "dias": [0, 1, 2, 3, 4]},  # 0 = segunda
        "descricao": "Horário de atendimento e dias úteis usados na contagem do SLA.",
    },
    "feriados": {
        "valor": [],
        "descricao": "Datas sem expediente (AAAA-MM-DD). Não contam no SLA.",
    },
    "criticos_24x7": {
        "valor": False,
        "descricao": "Se ativo, o SLA de tickets de prioridade Crítica corre 24 h por dia, 7 dias por semana.",
    },
    "sla_alerta_percentual": {
        "valor": 80,
        "descricao": "Percentual do prazo consumido a partir do qual o ticket é considerado 'próximo do vencimento'.",
    },
    "encerramento_automatico_dias": {
        "valor": 3,
        "descricao": "Dias após a resolução para encerrar automaticamente se o colaborador não responder (0 = desativado).",
    },
    "anexo_tamanho_max_mb": {
        "valor": 10,
        "descricao": "Tamanho máximo de cada anexo, em MB.",
    },
    "backup_automatico": {
        "valor": True,
        "descricao": "Gera um backup automático por dia enquanto o sistema estiver em execução.",
    },
    "backup_retencao": {
        "valor": 7,
        "descricao": "Quantidade de backups AUTOMÁTICOS mantidos (os mais antigos são apagados).",
    },
    "triagem_motor": {
        "valor": "regras",
        "descricao": "Motor de classificação. 'regras' funciona offline. Outros motores (ex.: IA local) podem ser adicionados.",
    },
    "triagem_bonus_categoria": {
        "valor": 4,
        "descricao": "Pontos extras dados à categoria escolhida pelo colaborador na triagem.",
    },
    "departamento_padrao": {
        "valor": "Infraestrutura",
        "descricao": "Departamento que recebe os tickets que a triagem não conseguiu classificar.",
    },
}


def obter(db: Session, chave: str):
    reg = db.get(Configuracao, chave)
    if reg is None:
        return PADROES[chave]["valor"]
    return json.loads(reg.valor)


def definir(db: Session, chave: str, valor) -> None:
    if chave not in PADROES:
        raise KeyError(chave)
    reg = db.get(Configuracao, chave)
    texto = json.dumps(valor, ensure_ascii=False)
    if reg:
        reg.valor = texto
    else:
        db.add(Configuracao(chave=chave, valor=texto))


def todas(db: Session) -> list[dict]:
    return [{"chave": c, "valor": obter(db, c), "descricao": p["descricao"]} for c, p in PADROES.items()]
