"""
Criação automática do banco na primeira execução + dados iniciais.

Dados iniciais = ESTRUTURA (departamentos, categorias, regras de triagem,
SLA, configurações) e CONTAS DE DEMONSTRAÇÃO. Nenhum ticket fictício é criado:
todos os indicadores começam zerados e refletem apenas o uso real.
"""
import logging
import os

from sqlalchemy import select

from . import config
from . import database
from .database import Base, SessaoLocal
from .models import (Categoria, Configuracao, Departamento, PalavraChave, PoliticaSLA,
                     TermoCriticidade, Usuario)
from .security import gerar_hash
from .services.auditoria import criar_gatilhos, registrar_auditoria

log = logging.getLogger("infraticket")

SENHA_DEMO = "Infra@2026"

DEPARTAMENTOS = [
    ("Infraestrutura", "Computadores, servidores, datacenter e triagem geral."),
    ("Redes", "Internet, Wi-Fi, VPN, cabeamento e equipamentos de rede."),
    ("Hardware", "Periféricos e equipamentos: impressoras, monitores, teclados, projetores."),
    ("Software", "Instalação, atualização e licenciamento de programas."),
    ("Segurança da Informação", "Vírus, phishing, incidentes de segurança e vazamentos."),
    ("Sistemas", "Sistemas corporativos (ERP, CRM, sistemas internos) e integrações."),
    ("Acessos e Permissões", "Senhas, contas bloqueadas, permissões e liberação de acesso."),
]

# (categoria, departamento, descrição, {termo: peso}, procedimentos iniciais)
CATEGORIAS = [
    ("Hardware", "Infraestrutura", "Computador ou notebook com defeito ou mau funcionamento.",
     {"computador": 2, "notebook": 2, "desktop": 2, "cpu": 2, "pc": 2, "gabinete": 2,
      "desligando sozinho": 4, "desliga sozinho": 4, "superaquecimento": 5, "superaquecendo": 5,
      "esquentando": 4, "nao liga": 4, "tela azul": 4, "fonte": 2, "bateria": 3, "memoria ram": 3,
      "hd": 3, "ssd": 3, "ventoinha": 3, "cooler": 3, "barulho": 2, "travando": 2},
     "Salve seus arquivos abertos, se possível.\nVerifique se os cabos de energia estão bem conectados.\n"
     "Em caso de superaquecimento, desligue o equipamento e deixe as saídas de ar livres.\n"
     "Anote mensagens de erro que aparecerem na tela."),
    ("Periféricos", "Hardware", "Impressora, monitor, teclado, mouse, webcam, projetor.",
     {"impressora": 5, "scanner": 4, "monitor": 3, "teclado": 4, "mouse": 4, "webcam": 4, "headset": 4,
      "fone": 2, "projetor": 4, "toner": 5, "cartucho": 5, "papel atolado": 5, "docking": 3, "cabo hdmi": 3},
     "Desligue e ligue novamente o equipamento.\nConfira os cabos e a conexão USB/HDMI.\n"
     "Na impressora, verifique papel, toner e se há papel atolado."),
    ("Conectividade", "Redes", "Internet, Wi-Fi, VPN e conexão de rede.",
     {"internet": 4, "wi-fi": 4, "wifi": 4, "rede": 3, "conexao": 3, "conectar": 2, "vpn": 5, "roteador": 4,
      "switch": 3, "cabo de rede": 5, "sem sinal": 4, "sinal": 2, "dns": 4, "ping": 3,
      "desconectando": 3, "caindo": 2, "navegar": 2},
     "Verifique se o cabo de rede está conectado ou se o Wi-Fi está ativado.\n"
     "Teste se outros sites ou outros computadores próximos também estão sem acesso.\n"
     "Reinicie o computador.\nSe usar VPN, desconecte e conecte novamente."),
    ("Servidores e Datacenter", "Infraestrutura", "Servidores, armazenamento, virtualização e pastas de rede.",
     {"servidor": 4, "storage": 4, "datacenter": 5, "virtualizacao": 4, "maquina virtual": 4, "nobreak": 4,
      "rack": 3, "pasta compartilhada": 3, "unidade de rede": 3, "backup do servidor": 4},
     "Informe o nome do servidor ou da pasta afetada.\nVerifique se outros colegas têm o mesmo problema."),
    ("Software e Aplicativos", "Software", "Instalação, erros e licenças de programas.",
     {"instalar": 3, "instalacao": 3, "programa": 3, "software": 4, "aplicativo": 3, "office": 4, "excel": 4,
      "word": 4, "outlook": 4, "teams": 4, "navegador": 3, "chrome": 3, "atualizacao": 2, "licenca": 4,
      "versao": 2, "pdf": 2},
     "Feche e abra o programa novamente.\nReinicie o computador.\nAnote a mensagem de erro e o nome do programa."),
    ("Sistemas Corporativos", "Sistemas", "ERP, CRM, sistemas internos e integrações.",
     {"sistema": 3, "erp": 5, "crm": 5, "sistema interno": 5, "relatorio do sistema": 4, "modulo": 3,
      "cadastro": 2, "integracao": 3, "banco de dados": 4, "portal": 3},
     "Informe o nome do sistema, a tela e a operação que gerou o problema.\n"
     "Anexe um print da mensagem de erro.\nVerifique se o problema acontece com outro usuário."),
    ("Segurança", "Segurança da Informação", "Vírus, phishing, golpes e incidentes de segurança.",
     {"virus": 5, "malware": 5, "phishing": 5, "e-mail suspeito": 5, "email suspeito": 5, "link suspeito": 4,
      "ransomware": 5, "invasao": 5, "hacker": 4, "vazamento": 5, "antivirus": 4, "golpe": 4,
      "senha vazada": 5, "arquivo suspeito": 4},
     "NÃO clique em links nem abra anexos suspeitos.\nNão encaminhe o e-mail suspeito para colegas.\n"
     "Se suspeitar de vírus, desconecte o cabo de rede/Wi-Fi e não desligue o computador.\n"
     "Se informou sua senha em um site suspeito, avise imediatamente."),
    ("Acessos e Senhas", "Acessos e Permissões", "Senhas, contas bloqueadas e permissões de acesso.",
     {"senha": 4, "login": 3, "acesso": 3, "acessar": 1, "bloqueado": 3, "bloqueio": 3, "permissao": 4,
      "liberar acesso": 5, "usuario bloqueado": 5, "conta": 2, "mfa": 4, "autenticacao": 3,
      "redefinir senha": 5, "esqueci minha senha": 5},
     "Confira se o Caps Lock está desligado.\nAguarde 15 minutos se a conta foi bloqueada por tentativas.\n"
     "Nunca envie sua senha no ticket."),
    ("Outros / Triagem manual", "Infraestrutura", "Tickets que a triagem não conseguiu classificar.", {},
     "Descreva o problema com o máximo de detalhes possível."),
]

TERMOS_CRITICIDADE = [
    # Crítica
    *[(t, "Crítica", "nivel") for t in ("fora do ar", "producao parada", "sistema parado", "setor parado",
                                         "ninguem consegue", "ransomware", "vazamento de dados", "invasao",
                                         "servidor caiu", "paralisado", "paralisacao")],
    # Alta
    *[(t, "Alta", "nivel") for t in ("nao consigo", "nao funciona", "indisponivel", "nao liga",
                                      "desligando sozinho", "desliga sozinho", "superaquecimento",
                                      "superaquecendo", "sem acesso", "bloqueado", "urgente", "virus",
                                      "phishing", "travou", "tela azul", "sem internet", "parou")],
    # Média
    *[(t, "Média", "nivel") for t in ("lento", "lentidao", "intermitente", "as vezes", "erro", "falhando",
                                       "demora", "instavel", "caindo")],
    # Baixa
    *[(t, "Baixa", "nivel") for t in ("duvida", "quando possivel", "sem pressa", "gostaria", "solicito")],
    # Impacto coletivo (eleva um nível)
    *[(t, "Alta", "impacto") for t in ("todos", "todo o setor", "setor inteiro", "varios usuarios",
                                        "toda a empresa", "todos os usuarios", "departamento inteiro",
                                        "clientes", "ninguem")],
]

# (criticidade, primeiro atendimento, resolução, atualização) — em minutos úteis
SLA_PADRAO = [("Crítica", 15, 240, 30), ("Alta", 60, 480, 120),
              ("Média", 240, 960, 480), ("Baixa", 480, 2400, 960)]

# (nome, login, perfil, departamento)
USUARIOS_DEMO = [
    ("Ana Souza", "ana", "colaborador", None),
    ("Bruno Lima", "bruno", "colaborador", None),
    ("Carla Mendes", "carla", "colaborador", None),
    ("Diego Rocha", "diego", "tecnico", "Infraestrutura"),
    ("Gabriel Torres", "gabriel", "tecnico", "Infraestrutura"),
    ("Elisa Martins", "elisa", "tecnico", "Redes"),
    ("Fábio Nunes", "fabio", "tecnico", "Hardware"),
    ("Helena Prado", "helena", "tecnico", "Software"),
    ("Igor Batista", "igor", "tecnico", "Segurança da Informação"),
    ("Júlia Campos", "julia", "tecnico", "Sistemas"),
    ("Lucas Ferreira", "lucas", "tecnico", "Acessos e Permissões"),
    ("Marina Alves", "marina", "gestor", None),
]


def inicializar_banco() -> None:
    """Cria tabelas, gatilhos de auditoria e dados iniciais (se necessário)."""
    config.preparar_pastas()
    Base.metadata.create_all(database.engine)
    with database.engine.begin() as conexao:
        criar_gatilhos(conexao)

    with SessaoLocal() as db:
        if db.scalar(select(Departamento).limit(1)):
            return  # banco já existente
        log.info("Primeira execução: criando estrutura inicial do banco.")
        deps = {}
        for nome, desc in DEPARTAMENTOS:
            d = Departamento(nome=nome, descricao=desc)
            db.add(d)
            deps[nome] = d
        db.flush()
        for nome, dep, desc, palavras, proced in CATEGORIAS:
            c = Categoria(nome=nome, descricao=desc, departamento_id=deps[dep].id, procedimentos=proced)
            c.palavras = [PalavraChave(termo=t, peso=p) for t, p in palavras.items()]
            db.add(c)
        for termo, nivel, tipo in TERMOS_CRITICIDADE:
            db.add(TermoCriticidade(termo=termo, nivel=nivel, tipo=tipo))
        for crit, p1, res, atu in SLA_PADRAO:
            db.add(PoliticaSLA(criticidade=crit, primeiro_atendimento_min=p1, resolucao_min=res, atualizacao_min=atu))
        db.add(Configuracao(chave="_versao_esquema", valor=str(config.VERSAO_ESQUEMA)))

        if os.environ.get("INFRATICKET_SEM_DEMO") != "1":
            hash_demo = gerar_hash(SENHA_DEMO)  # mesmo hash para todas: só demonstração
            for nome, login, perfil, dep in USUARIOS_DEMO:
                db.add(Usuario(nome=nome, login=login, email=f"{login}@empresa.local", senha_hash=hash_demo,
                               perfil=perfil, departamento_id=deps[dep].id if dep else None, demo=True))
        db.flush()
        registrar_auditoria(db, None, "Banco de dados criado", "sistema", "",
                            f"Versão {config.VERSAO}. Estrutura inicial e contas de demonstração criadas.")
        db.commit()
