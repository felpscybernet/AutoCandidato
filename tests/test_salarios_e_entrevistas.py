"""4.14.0: salário líquido estimado (tabelas de 2026), salário dos anúncios por tipo de vaga, conferência anúncio x entrevista x proposta,
temperatura da resposta, objeções do recrutador, notas da entrevista, portfólio por vaga, melhor horário de cada recrutador, chance de
resposta, mudança no mercado e empresas que contratam sempre. Os dados são inventados."""
import tkinter
import unittest
from datetime import datetime, timedelta

from apoio import AmbienteDeTeste
from test_inbox import ImapFalso, _email

import modules.analise_da_busca as analise
import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.divergencias_oferta as divergencias
import modules.inbox_monitor as inbox
import modules.inteligencia_salarial as salarial
import modules.melhor_horario as melhor_horario
import modules.objecoes as objecoes
import modules.painel_da_busca as painel
import modules.portfolio as portfolio
import modules.processo_gui as processo_gui
import modules.processo_seletivo as processo
import modules.proximas_acoes as proximas_acoes
import modules.revisao_gui as revisao_gui
import modules.salario_liquido as liquido
import modules.temperatura as temperatura

AGORA = datetime(2026, 11, 5, 10, 0)


def _data(dias=0, hora=None, base=None):
    momento = (base or datetime.now()) - timedelta(days=dias)
    if hora is not None:
        momento = momento.replace(hour=hora, minute=15)
    return momento.strftime("%Y-%m-%d %H:%M:%S")

def _janela(teste):
    root = tkinter.Tk()
    root.withdraw()
    teste.addCleanup(root.destroy)
    return root


class TestSalarioLiquido(unittest.TestCase):
    def test_inss_e_ir_de_2026(self):
        self.assertEqual(liquido.inss(1621.00), 121.58)  # Meio centavo arredonda para cima, como na folha
        self.assertEqual(liquido.inss(2500.00), 200.69)
        self.assertEqual(liquido.inss(20000.00), 988.09)  # O teto
        self.assertEqual(liquido.imposto_de_renda(5000.00, liquido.inss(5000.00)), 0.0)  # Até R$ 5.000 não paga
        self.assertEqual(liquido.imposto_de_renda(6000.00, 649.60), 382.88)  # O exemplo da Receita Federal
        self.assertEqual(liquido.imposto_de_renda(7350.00, liquido.inss(7350.00)), 884.13)  # Em R$ 7.350 a redução acaba
        self.assertLess(liquido.imposto_de_renda(6000.00, liquido.inss(6000.00), dependentes=2), liquido.imposto_de_renda(6000.00, liquido.inss(6000.00)))

    def test_estimativas(self):
        clt = liquido.estimar(1800.00)
        self.assertEqual((clt["inss"], clt["ir"], clt["liquido"]), (137.69, 0.0, 1662.31))
        com_vt = liquido.estimar(1800.00, vale_transporte=True, custo_transporte=200)
        self.assertEqual((com_vt["vale_transporte"], com_vt["efetivo"]), (108.00, 1554.31))  # 6% do salário, a passagem já vem paga
        barato = liquido.estimar(1800.00, vale_transporte=True, custo_transporte=80)
        self.assertEqual(barato["vale_transporte"], 80.00)  # Nunca desconta mais que a passagem
        sem_vt = liquido.estimar(1800.00, custo_transporte=200)
        self.assertEqual(sem_vt["efetivo"], 1462.31)
        self.assertIn("depois de R$ 200,00 de transporte", liquido.resumo(sem_vt))
        self.assertEqual(liquido.estimar(1200.00, contrato=liquido.ESTAGIO)["liquido"], 1200.00)  # Estágio não tem INSS
        self.assertIn("incompleto", liquido.estimar(3000.00, contrato=liquido.PJ))
        self.assertIn("incompleto", liquido.estimar(0))

    def test_contrato_e_vale_transporte_no_texto(self):
        self.assertEqual([liquido.tipo_de_contrato(t) for t in ("Contratação CLT", "Estágio remunerado", "PJ", "Jovem Aprendiz", "a combinar")],
                         [liquido.CLT, liquido.ESTAGIO, liquido.PJ, liquido.CLT, ""])
        self.assertTrue(liquido.tem_vale_transporte(["Vale-transporte", "Vale-refeição"]))
        self.assertTrue(liquido.tem_vale_transporte("VT + VR"))
        self.assertFalse(liquido.tem_vale_transporte("Vale-refeição"))


class TestSalarioDosAnuncios(unittest.TestCase):
    def test_valor_mensal(self):
        self.assertEqual(salarial.valor_mensal("R$ 1.800,00"), (1800.0, salarial.MENSAL))
        self.assertEqual(salarial.valor_mensal("R$ 1.500 a R$ 2.000"), (1750.0, salarial.MENSAL))  # Faixa conta pelo meio
        self.assertEqual(salarial.valor_mensal("A combinar"), (None, salarial.A_COMBINAR))
        self.assertEqual(salarial.valor_mensal("R$ 12,50", "por hora")[1], salarial.POR_HORA)
        self.assertEqual(salarial.valor_mensal("R$ 28,00")[0], None)  # Valor de vale, não de salário

    def test_estatisticas_por_tipo(self):
        vagas = [{"recebida_em": _data(5, base=AGORA), "categoria": "Operacional", "cargo": f"Repositor {i}", "empresa": "Mercado Bom",
                  "texto": f"Salário: R$ {valor}", "condicoes": ""} for i, valor in enumerate(("1.600,00", "1.700,00", "1.800,00", "1.900,00", "2.400,00"))]
        vagas.append({**vagas[0]})  # O mesmo anúncio repetido conta uma vez
        vagas.append({**vagas[1], "recebida_em": _data(200, base=AGORA), "cargo": "Antigo"})  # Fora dos 90 dias
        vagas += [{"recebida_em": _data(3, base=AGORA), "categoria": "Administrativo", "cargo": "Auxiliar", "empresa": "Loja Boa", "texto": "Salário: R$ 2.000,00", "condicoes": ""}]
        estatisticas = salarial.estatisticas(vagas, AGORA)
        self.assertEqual(estatisticas["Operacional"], {"n": 5, "mediana": 1800.0, "media": 1880.0, "minimo": 1600.0, "maximo": 2400.0})
        self.assertEqual(estatisticas["Administrativo"], {"n": 1, "pouco": True})  # Pouco para comparar: o app não dá número
        texto = salarial.texto_das_estatisticas(estatisticas)
        self.assertIn("Operacional: mediana R$ 1.800 (5 anúncios", texto)
        self.assertIn("Administrativo: só 1 anúncio(s), pouco para comparar", texto)
        self.assertIn("acima da mediana", salarial.comparar_com_os_anuncios(2200, "Operacional", estatisticas))
        self.assertIn("perto da mediana", salarial.comparar_com_os_anuncios(1850, "Operacional", estatisticas))
        self.assertEqual(salarial.comparar_com_os_anuncios(2200, "Administrativo", estatisticas), "")


class TestConferenciaDaProposta(unittest.TestCase):
    ANUNCIO = "Operador de Caixa. Salário: R$ 2.500,00. CLT. Segunda a sexta, das 8h às 17h. Benefícios: vale-transporte e vale-refeição."

    def test_o_que_mudou(self):
        c = {"texto_vaga": self.ANUNCIO}
        diario = {"salario": "R$ 2.200,00", "jornada": "", "beneficios": ""}
        proposta = {"salario_bruto": 2200.0, "contrato": "CLT", "beneficios": "Vale-transporte", "jornada": "", "modalidade": ""}
        linhas = {rotulo: situacao for rotulo, _, _, _, situacao in divergencias.conferencia(c, diario, proposta)}
        self.assertEqual((linhas["Salário"], linhas["Contrato"], linhas["Benefícios"], linhas["Modalidade"]),
                         (divergencias.DIFERENTE, divergencias.IGUAL, divergencias.DIFERENTE, divergencias.SEM_INFORMACAO))
        diferencas = divergencias.diferencas(c, diario, proposta)
        self.assertTrue(any(d.startswith("Salário: anúncio R$ 2.500,00, entrevista R$ 2.200,00, proposta R$ 2.200") for d in diferencas), diferencas)
        self.assertEqual(divergencias.diferencas(c, None, {"salario_bruto": 2500.0, "contrato": "CLT"}), [])  # Mesmo salário: nada a perguntar

    def test_na_proposta_e_na_comparacao(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(custo_transporte_mensal=150)
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Operador de Caixa", empresa="Loja Boa", texto_vaga=self.ANUNCIO, categoria="Atendimento")
        proposta_id = processo.registrar_proposta(None, c, salario="2.200,00", empresa="Loja Boa", cargo="Operador de Caixa", contrato="CLT", beneficios="Vale-transporte")
        texto = processo_gui._depois_de_salvar_a_proposta(cand_db.obter(c), cand_db.proposta_obter(proposta_id))
        self.assertIn("Líquido ~R$", texto)
        self.assertIn("Mudou desde o anúncio ou a entrevista", texto)
        self.assertIn("Não é contabilidade", texto)
        extras = dict(processo.linhas_extras(cand_db.propostas_listar()))
        rotulo_liquido = next(r for r in extras if r.startswith("Líquido estimado"))
        self.assertTrue(extras[rotulo_liquido][0].startswith("~R$ "))
        self.assertTrue(extras["Sobra depois do transporte"][0].startswith("~R$ "))
        self.assertEqual(extras["Comparado aos anúncios"], ["poucos anúncios para comparar"])
        self.assertIn("Salário: anúncio R$ 2.500,00", extras["Diferenças do anúncio e da entrevista"][0])


class TestTemperatura(unittest.TestCase):
    def test_nota(self):
        casos = ((cand_db.RECUSADO, "Infelizmente seguimos com outro candidato.", 1), (cand_db.ENTREVISTA, "", 5),
                 (cand_db.RESPONDEU, "Pode vir amanhã às 9h para uma entrevista?", 5), (cand_db.RESPONDEU, "Qual a sua pretensão salarial?", 4),
                 (cand_db.RESPONDEU, "Recebemos seu currículo, obrigado pelo interesse!", 2), (cand_db.RESPONDEU, "Olá, tudo bem? Vamos olhar com calma.", 3),
                 (cand_db.RESPONDEU, "Gostamos do seu perfil.", 4), (cand_db.RESPONDEU, "Envie seus documentos, por favor.", 5))
        for status, texto, esperado in casos:
            self.assertEqual(temperatura.nota(status, texto), esperado, texto)
        self.assertEqual((temperatura.rotulo(5), temperatura.rotulo(3), temperatura.rotulo(1), temperatura.rotulo(None)),
                         (temperatura.QUENTE, temperatura.MEDIA, temperatura.FRIA, ""))

    def test_resposta_quente_sobe_e_tem_filtro(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        agora = datetime.now()
        morna = cand_db.registrar_candidatura("rh@lojaboa.com.br", assunto="Vaga Caixa", remetente="eu@gmail.com", message_id="<c1@gmail.com>", data=_data(3))
        quente = cand_db.registrar_candidatura("rh@mercadobom.com.br", assunto="Vaga Repositor", remetente="eu@gmail.com", message_id="<c2@gmail.com>", data=_data(3))
        inbox.verificar_respostas(fabrica=ImapFalso({
            "20": _email("ana@mercadobom.com.br", "Re: Vaga Repositor", "Qual a sua pretensão salarial e quando pode começar?", agora - timedelta(hours=5), "<r2@mercadobom.com.br>",
                         in_reply_to="<c2@gmail.com>"),
            "21": _email("rh@lojaboa.com.br", "Re: Vaga Caixa", "Olá! Vamos olhar o seu perfil com calma.", agora - timedelta(hours=1), "<r1@lojaboa.com.br>",
                         in_reply_to="<c1@gmail.com>")}))
        self.assertEqual((cand_db.obter(quente)["temperatura"], cand_db.obter(morna)["temperatura"]), (5, 3))
        responder = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.RESPONDER]
        self.assertEqual([a["candidatura_id"] for a in responder], [quente, morna])  # A quente primeiro, mesmo sendo a mais antiga
        self.assertTrue(responder[0]["detalhe"].startswith(temperatura.QUENTE))
        self.assertEqual([c["id"] for c in cand_gui.candidaturas_do_filtro(cand_gui.FILTRO_QUENTES)], [quente])


class TestObjecoes(unittest.TestCase):
    FATOS = "Cursando Sistemas de Informação (7º semestre). Conhecimentos em Python e redes."

    def test_as_que_combinam_com_a_vaga(self):
        cfg = {"minha_disponibilidade": "imediata, de segunda a sábado", "minha_regiao": "Luziânia"}
        lista = objecoes.objecoes({"categoria": "Operacional", "cargo": "Repositor", "texto": "Escala 6x1"}, self.FATOS, cfg, "1h40 de ônibus")
        perguntas = [p for p, _, _ in lista]
        self.assertIn("Você estuda TI. Por que quer trabalhar como Repositor?", perguntas)
        self.assertIn("Você vai sair quando aparecer uma vaga na sua área?", perguntas)
        self.assertIn("Sim. Minha disponibilidade é: imediata, de segunda a sábado.", [r for _, _, r in lista])
        self.assertTrue(any("Moro em Luziânia" in r for _, _, r in lista))
        self.assertTrue(any("não tem experiência" in p for p in perguntas))  # O texto não fala de experiência
        de_ti = objecoes.objecoes({"categoria": "TI", "cargo": "Suporte Técnico", "texto": ""}, self.FATOS + " Experiência de 1 ano.", {})
        self.assertFalse(any("estuda TI" in p for p, _, _ in de_ti))
        texto = objecoes.texto_para_treinar(lista).lower()
        for palavra in ("treinado", "treinada", "obrigado", "interessado", "interessada"):  # Nada que suponha o seu gênero
            self.assertNotIn(palavra, texto)

    def test_aba_objecoes(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config["robo_sobre_mim"] = self.FATOS
        c = cand_db.registrar_candidatura("rh@mercadobom.com.br", vaga="Repositor", empresa="Mercado Bom", categoria="Operacional", texto_vaga="Repositor. Escala 6x1.")
        janela = processo_gui.abrir(_janela(self), c, aba="Objeções", modal=False)
        janela["mostrar_objecoes"]()
        self.assertIn("Por que quer trabalhar como Repositor?", janela["objecoes_caixa"].get("1.0", "end"))
        janela["dialogo"].destroy()


class TestNotasDaEntrevista(unittest.TestCase):
    def test_medias(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa")
        processo.registrar_entrevista(c, nota_comunicacao="4", nota_tecnico="3", notas="Foi bem")
        processo.registrar_entrevista(c, nota_comunicacao="2", nota_interesse="5")
        processo.registrar_entrevista(c, notas="Sem nota")  # Entrevista sem nota não conta como zero
        medias = cand_db.medias_das_entrevistas()
        self.assertEqual(medias, {"Comunicação": (3.0, 2), "Parte técnica": (3.0, 1), "Seu interesse": (5.0, 1)})
        self.assertIn("Comunicação 3.0 (2)", painel.resumo())

    def test_na_tela_do_diario(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa")
        janela = processo_gui.abrir(_janela(self), c, aba="Diário da entrevista", modal=False)
        janela["diario_criterios"]["nota_fit"].set("4")
        janela["diario_entrevistador"].set("Ana")
        self.assertTrue(janela["salvar_diario"]())
        self.assertEqual(cand_db.diarios_da_candidatura(c)[0]["nota_fit"], 4)
        janela["dialogo"].destroy()


class TestPortfolio(unittest.TestCase):
    PROJETOS = [{"id": 1, "nome": "AutoCandidato", "tecnologias": "Python, SQLite, Selenium", "descricao": "Envia currículos e acompanha as respostas",
                 "link": "github.com/exemplo/autocandidato"},
                {"id": 2, "nome": "Planilha de estoque", "tecnologias": "Excel, VBA", "descricao": "Controle de entrada e saída", "link": ""}]

    def test_sugere_pelo_que_a_vaga_pede(self):
        sugeridos = portfolio.sugerir("Desenvolvedor Python júnior, com banco de dados e Git", self.PROJETOS)
        self.assertEqual([(p["nome"], comuns) for p, comuns in sugeridos], [("AutoCandidato", ["python", "sql"])])
        self.assertEqual([p["nome"] for p, _ in portfolio.sugerir("Auxiliar administrativo com Excel avançado", self.PROJETOS)], ["Planilha de estoque"])
        self.assertEqual(portfolio.sugerir("Repositor de mercadorias", self.PROJETOS), [])
        texto = portfolio.apresentacao(sugeridos, "Desenvolvedor Python")
        self.assertIn("• AutoCandidato (Python, SQLite, Selenium): Envia currículos e acompanha as respostas — github.com/exemplo/autocandidato", texto)
        self.assertNotIn("Git", texto)  # O anúncio pede, mas o projeto não diz: o app não inventa

    def test_telas(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        root = _janela(self)
        tela = revisao_gui.abrir_projetos(root, modal=False)
        self.assertFalse(tela["salvar"]())  # Sem nome não salva
        for chave, valor in (("nome", "AutoCandidato"), ("tecnologias", "Python, SQLite"), ("link", "github.com/exemplo/autocandidato")):
            tela["campos"][chave].insert(0, valor)
        self.assertTrue(tela["salvar"]())
        self.assertEqual([p["nome"] for p in cand_db.projetos_listar()], ["AutoCandidato"])
        tela["dialogo"].destroy()
        vaga = revisao_gui.abrir_projetos_da_vaga(root, {"cargo": "Estágio em Python", "texto": "Conhecimento em Python e SQL"}, modal=False)
        self.assertIn("AutoCandidato", vaga["texto"])
        vaga["dialogo"].destroy()


class TestMelhorHorario(unittest.TestCase):
    def test_faixa(self):
        self.assertEqual(melhor_horario.faixa([9, 9, 10, 15]), (9, 11))
        self.assertIsNone(melhor_horario.faixa([8, 13, 17]))  # Espalhadas pelo dia: não há hábito
        self.assertIsNone(melhor_horario.faixa([9, 10]))  # Pouco
        self.assertEqual(melhor_horario.chave_do_contato("Ana@LojaBoa.com.br"), "lojaboa.com.br")
        self.assertEqual(melhor_horario.chave_do_contato("maria.rh@gmail.com"), "maria.rh@gmail.com")  # E-mail de provedor vale pelo endereço

    def test_pelas_respostas_do_mesmo_recrutador(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        for i, hora in enumerate((9, 10, 9)):
            c = cand_db.registrar_candidatura(f"vaga{i}@lojaboa.com.br", vaga=f"Vaga {i}", data=_data(10 + i))
            cand_db.registrar_resposta(c, f"<r{i}@lojaboa.com.br>", _data(5 + i, hora), "rh@lojaboa.com.br", "Re: vaga", cand_db.RESPONDEU, "ok")
        self.assertEqual(melhor_horario.texto("nova@lojaboa.com.br"), "Melhor horário estimado: 9h às 11h (com base em 3 respostas)")
        cedo, na_hora = datetime.now().replace(hour=7), datetime.now().replace(hour=9, minute=30)
        self.assertFalse(melhor_horario.agora_e_bom("nova@lojaboa.com.br", cedo))
        self.assertTrue(melhor_horario.agora_e_bom("nova@lojaboa.com.br", na_hora))
        self.assertTrue(melhor_horario.agora_e_bom("rh@outra.com.br", cedo))  # Sem hábito conhecido, nada muda


class TestMercado(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _vaga(self, dias, categoria="Operacional", empresa="Mercado Bom", cargo="Repositor"):
        vaga_id = cand_db.registrar_vaga_recebida(origem="Rainha", cargo=cargo, empresa=empresa, categoria=categoria, decisao="Enviada", texto=cargo)
        with cand_db._conexao(escrita=True) as con:
            con.execute("UPDATE vagas_recebidas SET recebida_em = ? WHERE id = ?", (_data(dias), vaga_id))
        return vaga_id

    def test_chance_de_resposta(self):
        lista = [{"id": i, "status": cand_db.RESPONDEU if i < 3 else cand_db.ENTREVISTA if i == 3 else cand_db.ENVIADO, "categoria": "Operacional",
                  "destinatario": f"rh{i}@empresa.com.br", "criado_em": _data(20)} for i in range(12)]
        lista.append({"id": 99, "status": cand_db.ENVIADO, "categoria": "Operacional", "destinatario": "nova@empresa.com.br", "criado_em": _data(1)})  # Recente: fora
        texto = analise.chance_de_resposta({"categoria": "Operacional", "email": "rh@x.com.br"}, lista)
        self.assertEqual(texto, "Chance de resposta: 33% (4 de 12 envios de Operacional por E-mail; 1 viraram entrevista)")
        self.assertEqual(analise.chance_de_resposta({"categoria": "TI", "whatsapp": "5561900001111"}, lista), "")  # Sem grupo com 10 envios

    def test_mudanca_de_mercado_e_empresas_que_contratam(self):
        for dias in range(5):
            self._vaga(40 + dias, categoria="Administrativo", empresa="Loja Boa", cargo="Auxiliar")
        for dias in range(8):
            self._vaga(5 + dias, categoria="Administrativo", empresa="Loja Boa", cargo="Auxiliar")
        for dias in range(6):
            self._vaga(35 + dias, categoria="Atendimento", empresa="Outra", cargo="Atendente")
        self._vaga(3, categoria="Atendimento", empresa="Outra", cargo="Atendente")
        self.assertEqual(analise.mudanca_de_mercado(), ["Administrativo: +60% (5 → 8 vagas)", "Atendimento: -83% (6 → 1 vagas)"])
        for cargo in ("Repositor", "Operador de Caixa", "Açougueiro", "Repositor Jr"):
            self._vaga(10, empresa="Mercado Bom Ltda." if cargo == "Açougueiro" else "MERCADO BOM", cargo=cargo)
        contratam = analise.empresas_que_contratam()
        self.assertEqual([(nome, cargos) for nome, cargos, _ in contratam], [("MERCADO BOM", 3)])  # 'Repositor Jr' é o mesmo cargo; Ltda. é a mesma empresa
        self.assertIn("Empresas que contratam sempre", painel.resumo())


if __name__ == "__main__":
    unittest.main()
