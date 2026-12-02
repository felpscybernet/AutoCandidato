"""Testes de propriedade: em vez de alguns exemplos escritos à mão, centenas de casos gerados (com semente fixa, para dar sempre os mesmos
casos e repetir qualquer falha) conferem frases que valem sempre:
- o contato devolvido sempre aparece no anúncio, e o que foi posto no anúncio é sempre achado;
- 'quinta às 14h', 'amanhã às 9:30' e 'dia 12' dão sempre a data certa, em qualquer dia do ano (fim de mês e de ano incluídos);
- acrescentar uma frase de golpe a um anúncio limpo sempre marca golpe, e o anúncio limpo nunca é marcado (teste metamórfico);
- em nenhuma sequência de tentativas o WhatsApp passa de 5 envios por hora, 10 por dia, nem envia fora das 7h às 21h;
- a máscara da IA não deixa passar contato e volta exatamente ao texto original;
- o salário líquido estimado nunca passa do bruto e cresce junto com ele;
- a resposta do modo inscrição nunca passa do limite de caracteres.
Sem bibliotecas novas (o Hypothesis precisaria ser instalado): um gerador próprio com random.Random. CASOS_PROPRIEDADES e
SEMENTE_PROPRIEDADES mudam a quantidade e a semente."""
import os
import random
import re
import unittest
from datetime import date, datetime, time, timedelta

from apoio import AmbienteDeTeste

import modules.camada_ia as camada
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.entrevistas as entrevistas
import modules.filtro_golpe as filtro_golpe
import modules.modo_inscricao as modo_inscricao
import modules.salario_liquido as liquido
import modules.whatsapp_seguranca as seguranca
from modules.utils import extrair_emails, extrair_telefones, normalizar_telefone

CASOS = int(os.environ.get("CASOS_PROPRIEDADES", "300"))
SEMENTE = int(os.environ.get("SEMENTE_PROPRIEDADES", "20261105"))
PEDACOS = ("Vaga de Repositor", "Salário R$ 1.800,00", "CEP 72800-000", "Entrevistas em 05/11/2026", "das 8h às 17h", "CNPJ 11.222.333/0001-81",
           "Benefícios: VT e VR", "Envie o currículo", "Interessados", "Escala 6x1", "Ensino médio completo", "Loja na QNM 34", "Início imediato",
           "2 vagas", "Seg a sex", "Atendimento ao cliente", "Código da vaga 4471")
SEPARADORES = (" ", "\n", ", ", ". ", " - ", "; ")
DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
LIMPOS = ("Vaga de repositor no Mercado Bom. Salário R$ 1.800,00, VT e VR. Envie o currículo para rh@mercadobom.com.br.",
          "Contratamos operador de caixa. Escala 6x1, das 8h às 17h. Currículos no WhatsApp (61) 90000-1234.",
          "Auxiliar administrativo: ensino médio completo, Excel básico. Benefícios: plano de saúde. Início imediato.",
          "Atendente de loja para shopping em Taguatinga. Experiência desejável. Entrevistas na quinta às 14h.",
          "Estágio em TI (suporte). Bolsa de R$ 1.200,00 + auxílio-transporte. Cursando Sistemas de Informação.")
GOLPES = ("É necessário pagar uma taxa de inscrição de R$ 50 para garantir a vaga.", "Faça um pix de R$ 30 para reservar a sua vaga.",
          "Envie o código de verificação que chegou no seu celular.", "Ganhe R$ 500 por dia trabalhando no conforto da sua casa.",
          "Basta curtir vídeos no celular e ganhar dinheiro todo dia.", "Para começar, compre o kit de trabalho por R$ 89.")


def _gerador(teste):
    """Um random.Random por teste, com a semente fixa mais o nome do teste: cada teste tem os seus casos, sempre os mesmos."""
    return random.Random(f"{SEMENTE}:{teste.id()}")

def _anuncio(r, inseridos):
    pedacos = r.sample(PEDACOS, r.randint(3, 8)) + list(inseridos)
    r.shuffle(pedacos)
    texto = pedacos[0]
    for pedaco in pedacos[1:]:
        texto += r.choice(SEPARADORES) + pedaco
    return texto

def _telefone(r):
    quatro = f"{r.randint(0, 9999):04d}"
    formato = r.choice(("({ddd}) 90000-{q}", "{ddd} 9 0000 {q}", "+55 {ddd} 90000-{q}", "{ddd}90000{q}", "({ddd}) 9 0000-{q}"))
    ddd = r.choice(("61", "11", "62", "21"))
    return formato.format(ddd=ddd, q=quatro), f"{ddd}90000{quatro}"


class TestContatoDoAnuncio(unittest.TestCase):
    def test_o_que_foi_posto_e_achado_e_o_achado_estava_la(self):
        r = _gerador(self)
        for caso in range(CASOS):
            telefone, numero = _telefone(r)
            email = f"rh{caso}@empresa{r.randint(1, 99)}.com.br"
            texto = _anuncio(r, [r.choice(("WhatsApp ", "Zap: ", "Contato ", "")) + telefone, r.choice(("E-mail: ", "envie para ", "")) + email])
            telefones, emails = extrair_telefones(texto), extrair_emails(texto)
            self.assertEqual(telefones, [numero], texto)  # CEP, data, salário, CNPJ e código nunca viram telefone
            self.assertIn(email, emails, texto)
            for achado in emails:
                self.assertIn(achado, texto.lower())
            self.assertEqual(normalizar_telefone(telefone), numero)


class TestDatasDaEntrevista(unittest.TestCase):
    def test_dia_da_semana_amanha_e_dia_do_mes(self):
        r = _gerador(self)
        for _ in range(CASOS):
            agora = datetime(2026, 1, 1, 8, 0) + timedelta(days=r.randint(0, 3 * 365), hours=r.randint(0, 14), minutes=r.randint(0, 59))
            hoje = agora.date()
            alvo = r.randrange(7)
            hora = r.randint(7, 20)
            dia, as_horas = entrevistas.sugerir_data(f"Pode vir na {DIAS[alvo]} às {hora}h?", agora)
            self.assertEqual((dia.weekday(), as_horas), (alvo, time(hora, 0)), (agora, DIAS[alvo]))
            self.assertTrue(1 <= (dia - hoje).days <= 7, (agora, dia))  # O próximo, nunca hoje nem no passado
            minutos = r.choice((0, 15, 30, 45))
            dia, as_horas = entrevistas.sugerir_data(f"Te esperamos amanhã às {hora}:{minutos:02d}", agora)
            self.assertEqual((dia, as_horas), (hoje + timedelta(days=1), time(hora, minutos)), agora)
            numero = r.randint(1, 28)
            dia, _ = entrevistas.sugerir_data(f"A entrevista é no dia {numero}, às {hora}h", agora)
            self.assertEqual(dia.day, numero, agora)
            self.assertTrue(0 <= (dia - hoje).days <= 31, (agora, dia))
            futura = hoje + timedelta(days=r.randint(0, 60))
            dia, _ = entrevistas.sugerir_data(f"Entrevista em {futura:%d/%m} às {hora}h", agora)
            self.assertEqual(dia, futura, (agora, futura))  # Sem ano: o próximo, inclusive virando o ano


class TestFiltroDeGolpe(unittest.TestCase):
    def test_frase_de_golpe_sempre_marca_e_anuncio_limpo_nunca(self):
        r = _gerador(self)
        for limpo in LIMPOS:
            self.assertEqual(filtro_golpe.sinais_de_golpe(limpo), [], limpo)
        for _ in range(CASOS):
            limpo, golpe = r.choice(LIMPOS), r.choice(GOLPES)
            frases = re.split(r"(?<=\.) ", limpo)
            frases.insert(r.randint(0, len(frases)), golpe)
            self.assertTrue(filtro_golpe.sinais_de_golpe(" ".join(frases)), " ".join(frases))


class TestLimitesDoWhatsApp(unittest.TestCase):
    def test_nenhuma_sequencia_passa_dos_limites(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(whatsapp_hora_inicio=7, whatsapp_hora_fim=21, limite_envios_whatsapp_hora=5, limite_envios_whatsapp_dia=10)
        cfg = config_mgr.get_config()
        r = _gerador(self)
        momento, enviados = datetime(2026, 11, 2, 6, 30), []
        for numero in range(max(150, CASOS)):
            momento += timedelta(minutes=r.choice((1, 2, 5, 9, 14, 30, 61, 180)))
            if seguranca.quando_pode_enviar(momento, cfg, contar_fila=False) is None:
                cand_db.registrar_candidatura(f"{cand_db.PREFIXO_WHATSAPP}55619{numero:08d}", data=momento.strftime("%Y-%m-%d %H:%M:%S"))
                enviados.append(momento)
        self.assertGreater(len(enviados), 20)  # A sequência enviou de verdade (o teste não é vazio)
        for envio in enviados:
            self.assertTrue(7 <= envio.hour < 21, envio)
            self.assertLessEqual(sum(1 for e in enviados if envio - timedelta(hours=1) < e <= envio), 5, envio)
            self.assertLessEqual(sum(1 for e in enviados if e.date() == envio.date()), 10, envio)


class TestMascaraDaIA(unittest.TestCase):
    def test_nao_deixa_contato_passar_e_volta_ao_original(self):
        r = _gerador(self)
        for caso in range(CASOS):
            telefone, _ = _telefone(r)
            email = f"pessoa{caso}@exemplo{r.randint(1, 9)}.com.br"
            texto = _anuncio(r, [telefone, email, r.choice(("Maria Silva", "Maria", "Mariana Souza"))])
            mascara = camada.Mascara("Maria Silva", "Maria")
            escondido = mascara.esconder(texto)
            self.assertEqual((extrair_emails(escondido), extrair_telefones(escondido)), ([], []), escondido)
            self.assertNotRegex(escondido, r"\bMaria\b(?! ?Souza)")
            self.assertEqual(mascara.devolver(escondido), texto)
            self.assertFalse(camada.marca_quebrada(mascara.devolver(escondido)))


class TestSalarioLiquido(unittest.TestCase):
    def test_liquido_nunca_passa_do_bruto_e_cresce_com_ele(self):
        r = _gerador(self)
        brutos = sorted(round(r.uniform(1000, 20000), 2) for _ in range(CASOS))
        anterior = None
        for bruto in brutos:
            estimativa = liquido.estimar(bruto)
            self.assertTrue(0 < estimativa["liquido"] <= bruto, bruto)
            self.assertAlmostEqual(estimativa["liquido"], bruto - estimativa["inss"] - estimativa["ir"], places=2)
            if anterior is not None:
                self.assertGreaterEqual(estimativa["liquido"], anterior - 0.02, bruto)  # Ganhar mais nunca deixa menos no bolso
            anterior = estimativa["liquido"]
        for bruto in (5000.00, 5000.01, 7349.99, 7350.00, 7350.01, 8475.55, 8475.56):  # As bordas das faixas
            self.assertLessEqual(liquido.estimar(bruto)["liquido"], bruto)


class TestRespostaDoFormulario(unittest.TestCase):
    def test_nunca_passa_do_limite(self):
        r = _gerador(self)
        palavras = ("trabalhei", "no", "caixa", "por", "dois", "anos", "e", "atendia", "clientes", "com", "calma.", "resolvia", "problemas", "todo", "dia.")
        for _ in range(CASOS):
            texto = " ".join(r.choice(palavras) for _ in range(r.randint(5, 120)))
            limite = r.randint(20, 400)
            cortado = modo_inscricao.cortar(texto, limite)
            self.assertLessEqual(len(cortado), limite, (texto, limite))
            if len(texto) <= limite:
                self.assertEqual(cortado, texto)


if __name__ == "__main__":
    unittest.main()
