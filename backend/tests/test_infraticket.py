"""
Testes automatizados do InfraTicket (unittest — não precisa instalar nada além
das dependências do sistema).

Executar (dentro da pasta backend):
    python -m unittest discover -s tests -v

Os testes usam uma pasta de dados TEMPORÁRIA: o banco real não é tocado.
"""
import io
import os
import sqlite3
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta

DADOS_TESTE = tempfile.mkdtemp(prefix="infraticket_teste_")
os.environ["INFRATICKET_DADOS"] = DADOS_TESTE
os.environ["INFRATICKET_SEM_AGENDADOR"] = "1"  # os testes chamam as tarefas diretamente

from fastapi.testclient import TestClient  # noqa: E402

from app import config, database  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Ticket  # noqa: E402
from app.seed import SENHA_DEMO  # noqa: E402
from app.services import agendador, sla  # noqa: E402

H = {config.CABECALHO_CSRF: "1"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def cliente(login: str | None = None, senha: str = SENHA_DEMO) -> TestClient:
    c = TestClient(app)
    c.__enter__()
    if login:
        r = c.post("/api/auth/login", json={"identificador": login, "senha": senha}, headers=H)
        assert r.status_code == 200, r.text
    return c


def abrir(c, titulo="Notebook não liga", descricao="O notebook não liga desde ontem, já testei outra tomada.",
          criticidade="Média", **extra):
    r = c.post("/api/tickets", json={"titulo": titulo, "descricao": descricao, "criticidade": criticidade, **extra}, headers=H)
    assert r.status_code == 201, r.text
    return r.json()


class TestTriagem(unittest.TestCase):
    """Exemplos exigidos na especificação."""

    @classmethod
    def setUpClass(cls):
        cls.ana = cliente("ana")

    def previa(self, texto, crit="Média"):
        return self.ana.post("/api/triagem/previa", json={"titulo": "Problema", "descricao": texto, "criticidade": crit},
                             headers=H).json()

    def test_exemplo_superaquecimento(self):
        r = self.previa("Meu computador está desligando sozinho e apresenta superaquecimento.")
        self.assertEqual((r["categoria"], r["departamento"], r["criticidade_sugerida"], r["prioridade"]),
                         ("Hardware", "Infraestrutura", "Alta", "Alta"))
        self.assertTrue(r["justificativa"])

    def test_exemplo_internet(self):
        r = self.previa("Não consigo acessar a internet e a conexão está indisponível.")
        self.assertEqual((r["categoria"], r["departamento"], r["criticidade_sugerida"]), ("Conectividade", "Redes", "Alta"))

    def test_palavra_inteira(self):
        r = self.previa("O quadro caiu da parede da sala de reunião.")
        self.assertNotEqual(r["categoria"], "Conectividade")

    def test_impacto_coletivo_eleva_nivel(self):
        r = self.previa("A impressora está lenta para todos os usuários do setor.")
        self.assertEqual(r["criticidade_sugerida"], "Alta")  # Média (lento) + impacto coletivo

    def test_sem_palavras_vai_para_padrao(self):
        r = self.previa("Gostaria de uma orientação geral sobre um assunto.")
        self.assertEqual(r["departamento"], "Infraestrutura")
        self.assertEqual(r["confianca"], "baixa")

    def test_prioridade_nunca_menor_que_informada(self):
        r = self.previa("Gostaria de instalar o Excel quando possível.", crit="Alta")
        self.assertEqual(r["prioridade"], "Alta")


class TestSegurancaAutenticacao(unittest.TestCase):
    def test_csrf_sem_cabecalho(self):
        c = cliente()
        r = c.post("/api/auth/login", json={"identificador": "ana", "senha": SENHA_DEMO})
        self.assertEqual(r.status_code, 403)

    def test_origem_estrangeira_bloqueada(self):
        c = cliente()
        r = c.post("/api/auth/login", json={"identificador": "ana", "senha": SENHA_DEMO},
                   headers={**H, "Origin": "http://site-malicioso.com"})
        self.assertEqual(r.status_code, 403)

    def test_bloqueio_por_tentativas(self):
        c = cliente()
        for _ in range(config.LOGIN_MAX_FALHAS_CONTA):
            self.assertEqual(c.post("/api/auth/login", json={"identificador": "carla", "senha": "errada1"}, headers=H).status_code, 401)
        r = c.post("/api/auth/login", json={"identificador": "carla", "senha": SENHA_DEMO}, headers=H)
        self.assertEqual(r.status_code, 429)  # mesmo com a senha certa, fica bloqueado

    def test_senha_guardada_com_argon2(self):
        con = sqlite3.connect(config.BANCO)
        try:
            h = con.execute("SELECT senha_hash FROM usuario WHERE login='ana'").fetchone()[0]
        finally:
            con.close()
        self.assertTrue(h.startswith("$argon2id$"))

    def test_cookie_httponly(self):
        c = cliente()
        r = c.post("/api/auth/login", json={"identificador": "bruno", "senha": SENHA_DEMO}, headers=H)
        cookie = r.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)

    def test_cabecalhos_de_seguranca(self):
        r = cliente().get("/login/login.html")
        self.assertIn("script-src 'self'", r.headers["content-security-policy"])
        self.assertEqual(r.headers["x-frame-options"], "DENY")

    def test_logout_invalida_sessao(self):
        c = cliente("bruno")
        c.post("/api/auth/logout", headers=H)
        self.assertEqual(c.get("/api/auth/eu").status_code, 401)

    def test_validacao_backend(self):
        c = cliente("ana")
        r = c.post("/api/tickets", json={"titulo": "a", "descricao": "curta", "criticidade": "Urgentíssima"}, headers=H)
        self.assertEqual(r.status_code, 422)
        r = c.post("/api/tickets", json={"titulo": "Título ok", "descricao": "Descrição suficiente aqui.",
                                         "criticidade": "Baixa", "campo_extra": 1}, headers=H)
        self.assertEqual(r.status_code, 422)

    def test_senha_temporaria_obriga_troca(self):
        g = cliente("marina")
        r = g.post("/api/gestao/usuarios", json={"nome": "Novo Colaborador", "login": "novo.colab",
                                                 "email": "novo@empresa.local", "perfil": "colaborador"}, headers=H)
        self.assertEqual(r.status_code, 201)
        temp = r.json()["senha_temporaria"]
        c = cliente("novo.colab", temp)
        self.assertEqual(c.get("/api/tickets").status_code, 403)  # precisa trocar a senha antes
        r = c.post("/api/auth/trocar-senha", json={"senha_atual": temp, "nova_senha": "curta"}, headers=H)
        self.assertEqual(r.status_code, 422)
        r = c.post("/api/auth/trocar-senha", json={"senha_atual": temp, "nova_senha": "NovaSenha123"}, headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get("/api/tickets").status_code, 200)


class TestPermissoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ana, cls.bruno = cliente("ana"), cliente("bruno")
        cls.diego, cls.elisa, cls.marina = cliente("diego"), cliente("elisa"), cliente("marina")
        cls.t = abrir(cls.ana)  # Hardware → Infraestrutura

    def test_colaborador_nao_ve_ticket_de_outro(self):
        self.assertEqual(self.bruno.get(f"/api/tickets/{self.t['id']}").status_code, 404)
        self.assertNotIn(self.t["id"], [x["id"] for x in self.bruno.get("/api/tickets").json()])

    def test_tecnico_de_outra_area(self):
        self.assertEqual(self.elisa.get(f"/api/tickets/{self.t['id']}").status_code, 404)
        self.assertEqual(self.elisa.post(f"/api/tickets/{self.t['id']}/assumir", headers=H).status_code, 404)
        self.assertNotIn(self.t["id"], [x["id"] for x in self.elisa.get("/api/tickets").json()])

    def test_colaborador_nao_altera_status(self):
        r = self.ana.post(f"/api/tickets/{self.t['id']}/status", json={"status": "Encerrado"}, headers=H)
        self.assertEqual(r.status_code, 403)

    def test_resolver_exige_assumir(self):
        t = abrir(self.ana, titulo="Notebook travando", descricao="O notebook trava várias vezes ao dia e reinicia.")
        r = self.diego.post(f"/api/tickets/{t['id']}/resolver", json={"solucao": "Cabo trocado e testado."}, headers=H)
        self.assertEqual(r.status_code, 409)

    def test_gestor_ve_tudo_mas_nao_atua(self):
        self.assertEqual(self.marina.get(f"/api/tickets/{self.t['id']}").status_code, 200)
        self.assertEqual(self.marina.post(f"/api/tickets/{self.t['id']}/assumir", headers=H).status_code, 403)

    def test_rotas_de_gestao_exigem_gestor(self):
        self.assertEqual(self.diego.get("/api/gestao/usuarios").status_code, 403)
        self.assertEqual(self.ana.get("/api/relatorios/tickets").status_code, 403)
        self.assertEqual(self.ana.get("/api/dashboard").status_code, 403)

    def test_dashboard_do_tecnico_e_do_proprio_departamento(self):
        d = self.elisa.get("/api/dashboard?departamento_id=1").json()  # tenta forçar outro departamento
        self.assertTrue(all(x["nome"] == "Redes" for x in d["por_departamento"]))


class TestFluxoCompleto(unittest.TestCase):
    def test_fluxo(self):
        ana, diego, gabriel = cliente("ana"), cliente("diego"), cliente("gabriel")
        t = abrir(ana, titulo="Computador superaquecendo",
                  descricao="Meu computador está desligando sozinho e apresenta superaquecimento.")
        self.assertEqual((t["departamento"], t["prioridade"], t["status"]), ("Infraestrutura", "Alta", "Aberto"))
        tid = t["id"]

        # técnico recebeu notificação
        self.assertTrue(any(n["ticket_id"] == tid for n in diego.get("/api/notificacoes").json()["itens"]))

        d = diego.post(f"/api/tickets/{tid}/assumir", headers=H).json()
        self.assertEqual((d["status"], d["responsavel"]), ("Em atendimento", "Diego Rocha"))
        self.assertEqual(d["sla"]["primeiro"]["situacao"], "cumprido")

        d = diego.post(f"/api/tickets/{tid}/status", json={"status": "Aguardando informações",
                                                         "comentario": "Qual o patrimônio do equipamento?"}, headers=H).json()
        self.assertEqual(d["sla"]["resolucao"]["situacao"], "pausado")

        # nota interna não aparece para o colaborador
        diego.post(f"/api/tickets/{tid}/comentarios", json={"texto": "Verificar garantia", "interno": True}, headers=H)
        textos = [c["texto"] for c in ana.get(f"/api/tickets/{tid}").json()["comentarios"]]
        self.assertNotIn("Verificar garantia", textos)

        # resposta do colaborador retoma o atendimento
        d = ana.post(f"/api/tickets/{tid}/comentarios", json={"texto": "Patrimônio 12345"}, headers=H).json()
        self.assertEqual(d["status"], "Em atendimento")

        # outro técnico assume (transferência) e resolve
        gabriel.post(f"/api/tickets/{tid}/assumir", headers=H)
        d = gabriel.post(f"/api/tickets/{tid}/resolver", json={"solucao": "Limpeza interna e troca da pasta térmica."},
                         headers=H).json()
        self.assertEqual(d["status"], "Resolvido")

        # colaborador confirma e avalia → Encerrado
        d = ana.post(f"/api/tickets/{tid}/avaliacao", json={"confirmar": True, "nota": 5, "comentario": "Ótimo"},
                     headers=H).json()
        self.assertEqual((d["status"], d["avaliacao"]["nota"]), ("Encerrado", 5))
        self.assertEqual(ana.post(f"/api/tickets/{tid}/comentarios", json={"texto": "oi"}, headers=H).status_code, 409)

        # histórico com antes/depois
        hist = cliente("marina").get(f"/api/tickets/{tid}").json()["historico"]
        acoes = [h["acao"] for h in hist]
        for a in ("Ticket aberto", "Triagem automática", "Ticket assumido", "Status alterado",
                  "Informação enviada pelo solicitante", "Ticket resolvido", "Atendimento avaliado"):
            self.assertIn(a, acoes)
        assumido = [h for h in hist if h["acao"] == "Ticket assumido"][-1]
        self.assertEqual(assumido["responsavel"], ["Diego Rocha", "Gabriel Torres"])

    def test_reclassificacao_e_transferencia(self):
        ana, diego, elisa = cliente("ana"), cliente("diego"), cliente("elisa")
        t = abrir(ana, titulo="Computador sem rede", descricao="Meu computador não tem acesso a nada desde hoje cedo.")
        cats = {c["nome"]: c["id"] for c in diego.get("/api/categorias").json()}
        r = diego.post(f"/api/tickets/{t['id']}/classificacao",
                       json={"categoria_id": cats["Conectividade"], "motivo": "Problema é de rede"}, headers=H).json()
        self.assertTrue(r["saiu_da_fila"])
        self.assertEqual(diego.get(f"/api/tickets/{t['id']}").status_code, 404)   # saiu da área dele
        self.assertEqual(elisa.get(f"/api/tickets/{t['id']}").json()["departamento"], "Redes")
        self.assertTrue(cliente("marina").get("/api/gestao/triagem/correcoes").json())

    def test_recusar_solucao_reabre(self):
        ana, diego = cliente("ana"), cliente("diego")
        t = abrir(ana)
        diego.post(f"/api/tickets/{t['id']}/assumir", headers=H)
        diego.post(f"/api/tickets/{t['id']}/resolver", json={"solucao": "Fonte substituída."}, headers=H)
        d = ana.post(f"/api/tickets/{t['id']}/avaliacao", json={"confirmar": False, "comentario": "Continua sem ligar"},
                     headers=H).json()
        self.assertEqual(d["status"], "Em atendimento")
        self.assertIsNone(d["solucao"])


class TestAnexos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ana, cls.bruno, cls.diego = cliente("ana"), cliente("bruno"), cliente("diego")
        cls.t = abrir(cls.ana)

    def enviar(self, c, nome, dados, interno=False):
        return c.post(f"/api/tickets/{self.t['id']}/anexos", files={"arquivo": (nome, dados)},
                      data={"interno": str(interno).lower()}, headers=H)

    def test_imagem_valida(self):
        r = self.enviar(self.ana, "../../print tela.png", PNG)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["nome"], "print_tela.png")  # nome higienizado
        aid = r.json()["id"]
        r = self.ana.get(f"/api/anexos/{aid}")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertIn("attachment", r.headers["content-disposition"])
        self.assertEqual(self.bruno.get(f"/api/anexos/{aid}").status_code, 404)  # controle de acesso

    def test_extensao_proibida(self):
        self.assertEqual(self.enviar(self.ana, "virus.exe", b"MZ\x90\x00").status_code, 422)

    def test_conteudo_falso(self):
        self.assertEqual(self.enviar(self.ana, "documento.pdf", b"MZ\x90\x00executavel").status_code, 422)

    def test_office_com_macro(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("[Content_Types].xml", "x")
            z.writestr("word/document.xml", "x")
            z.writestr("word/vbaProject.bin", "macro")
        self.assertEqual(self.enviar(self.ana, "planilha.docx", buf.getvalue()).status_code, 422)

    def test_anexo_interno_oculto(self):
        r = self.enviar(self.diego, "log.txt", b"log interno", interno=True)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.ana.get(f"/api/anexos/{r.json()['id']}").status_code, 404)
        nomes = [a["nome"] for a in self.ana.get(f"/api/tickets/{self.t['id']}").json()["anexos"]]
        self.assertNotIn("log.txt", nomes)

    def test_limite_de_tamanho(self):
        grande = PNG + b"\x00" * (11 * 1024 * 1024)
        self.assertEqual(self.enviar(self.ana, "grande.png", grande).status_code, 413)


class TestAuditoria(unittest.TestCase):
    def test_historico_nao_pode_ser_alterado(self):
        abrir(cliente("ana"))
        con = sqlite3.connect(config.BANCO)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                con.execute("UPDATE historico SET detalhe='adulterado' WHERE id=1")
            with self.assertRaises(sqlite3.DatabaseError):
                con.execute("DELETE FROM auditoria")
        finally:
            con.rollback()
            con.close()

    def test_integridade_da_cadeia(self):
        r = cliente("marina").get("/api/gestao/auditoria/integridade").json()
        self.assertTrue(r["historico"]["integro"] and r["auditoria"]["integro"])

    def test_adulteracao_e_detectada(self):
        # Simula alguém editando o arquivo do banco por fora (removendo o gatilho)
        from app.services.auditoria import verificar_integridade
        con = sqlite3.connect(config.BANCO)
        try:
            con.execute("DROP TRIGGER historico_bloqueia_update")
            con.execute("UPDATE historico SET detalhe = detalhe || ' (editado)' WHERE id = 2")
            con.commit()
            with database.SessaoLocal() as db:
                self.assertFalse(verificar_integridade(db)["historico"]["integro"])
            # desfaz, para não afetar os outros testes
            con.execute("UPDATE historico SET detalhe = replace(detalhe, ' (editado)', '') WHERE id = 2")
            con.commit()
        finally:
            con.close()
        from app.seed import inicializar_banco
        inicializar_banco()  # recria o gatilho
        with database.SessaoLocal() as db:
            self.assertTrue(verificar_integridade(db)["historico"]["integro"])


class TestSLA(unittest.TestCase):
    def test_calendario_util(self):
        cal = sla.Calendario(8 * 60, 18 * 60, {0, 1, 2, 3, 4}, set())
        sexta = datetime(2026, 11, 6, 17, 30)                     # sexta-feira, 17:30
        self.assertEqual(cal.adicionar(sexta, 60), datetime(2026, 11, 9, 8, 30))  # segunda 08:30
        self.assertEqual(cal.minutos_entre(sexta, datetime(2026, 11, 9, 8, 30)), 60)
        sabado = datetime(2026, 11, 7, 10, 0)
        self.assertEqual(cal.adicionar(sabado, 15), datetime(2026, 11, 9, 8, 15))

    def test_feriado(self):
        from datetime import date
        cal = sla.Calendario(8 * 60, 18 * 60, {0, 1, 2, 3, 4}, {date(2026, 11, 20)})
        self.assertEqual(cal.adicionar(datetime(2026, 11, 19, 17, 0), 120), datetime(2026, 11, 23, 9, 0))

    def test_alerta_de_atraso(self):
        ana = cliente("ana")
        t = abrir(ana, criticidade="Crítica")
        with database.SessaoLocal() as db:   # simula um ticket aberto há 5 dias
            tk = db.get(Ticket, t["id"])
            tk.criado_em = tk.criado_em - timedelta(days=5)
            sla.recalcular_prazos(db, tk)
            db.commit()
        self.assertGreater(agendador.verificar_sla(), 0)
        self.assertEqual(agendador.verificar_sla(), 0)  # não repete o mesmo alerta
        notifs = cliente("diego").get("/api/notificacoes").json()["itens"]
        self.assertTrue(any(n["tipo"] == "sla_atrasado" and n["ticket_id"] == t["id"] for n in notifs))
        d = cliente("marina").get("/api/dashboard").json()
        self.assertGreaterEqual(d["kpis"]["atrasados"], 1)


class TestRelatoriosEBackup(unittest.TestCase):
    def setUp(self):
        self.g = cliente("marina")  # novo login a cada teste (a restauração encerra as sessões)

    @classmethod
    def setUpClass(cls):
        abrir(cliente("bruno"), titulo="=HYPERLINK(\"x\") teste", descricao="Teste de injeção de fórmula em planilha.")

    def test_formatos(self):
        for formato, inicio in (("csv", b"\xef\xbb\xbf"), ("xlsx", b"PK"), ("pdf", b"%PDF")):
            for tipo in ("tickets", "departamentos", "responsaveis", "criticidade", "sla", "produtividade", "periodo"):
                r = self.g.get(f"/api/relatorios/{tipo}?formato={formato}")
                self.assertEqual(r.status_code, 200, f"{tipo}.{formato}: {r.text[:200]}")
                self.assertTrue(r.content.startswith(inicio), f"{tipo}.{formato}")

    def test_csv_sem_injecao_de_formula(self):
        texto = self.g.get("/api/relatorios/tickets?formato=csv").content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", texto)

    def test_backup_e_restauracao(self):
        r = self.g.post("/api/gestao/backups", headers=H)
        self.assertEqual(r.status_code, 201)
        nome = r.json()["nome"]
        antes = len(self.g.get("/api/tickets").json())
        abrir(cliente("ana"), titulo="Ticket depois do backup", descricao="Este ticket deve sumir após a restauração.")
        self.assertEqual(len(self.g.get("/api/tickets").json()), antes + 1)
        r = self.g.post(f"/api/gestao/backups/{nome}/restaurar", headers=H)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.g.get("/api/auth/eu").status_code, 401)  # sessões encerradas
        g2 = cliente("marina")
        self.assertEqual(len(g2.get("/api/tickets").json()), antes)
        self.assertTrue(any(b["tipo"] == "pre-restauracao" for b in g2.get("/api/gestao/backups").json()))
        self.assertTrue(g2.get("/api/gestao/auditoria/integridade").json()["auditoria"]["integro"])

    def test_backup_malicioso_recusado(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("manifest.json", '{"sistema": "InfraTicket", "versao_esquema": 1}')
            z.writestr("infraticket.db", "x")
            z.writestr("../../fora.txt", "zip slip")
        g = cliente("marina")
        r = g.post("/api/gestao/backups/restaurar-arquivo", files={"arquivo": ("b.zip", buf.getvalue())}, headers=H)
        self.assertEqual(r.status_code, 422)

    def test_nome_de_backup_invalido(self):
        self.assertEqual(self.g.get("/api/gestao/backups/..%2F..%2Finfraticket.db").status_code, 404)


if __name__ == "__main__":
    unittest.main()
