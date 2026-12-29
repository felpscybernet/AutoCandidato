"""Celular: Histórico de envios (modules/celular_historico.py): a lista dos envios por e-mail (o log que a página Histórico do PC lê), os filtros de período e de texto, o detalhe
de cada envio com a candidatura do contato, os dados ruins que chegam do celular e a garantia de que nada muda. O relógio da função é fixo (segunda-feira, 28/12, 10h).
Tudo com log e banco temporários; nomes, e-mails e telefones são inventados."""
import csv
import hashlib
import re
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_historico as historico
import modules.celular_telas as celular
import modules.email_manager as email_mgr
import modules.utils as utils
from modules.utils import REGEX_EMAIL

AGORA = datetime(2026, 12, 28, 10, 0)  # segunda-feira
ZEROS = "0" * 4  # O telefone de exemplo é montado aqui: nenhum arquivo do projeto guarda número de telefone escrito por extenso
FONE = f"(61) 9{ZEROS}-{ZEROS}"
CAMINHO = r"C:\Users\usuario\Documentos\curriculo.pdf"
CHAVE_DO_GOOGLE = "AIza" + "a" * 30
RH, VAGAS, ANA = "rh@empresa-exemplo.com.br", "vagas@example.com", "ana.souza@exemplo.com.br"


def antes(**tempo):
    return AGORA - timedelta(**tempo)


def registro(quando, destinatario=RH, assunto="Candidatura: Analista de Suporte", modelo="Padrão", status="Sucesso", detalhe="", perfil="Principal"):
    """Uma linha do log de envios, na ordem das colunas do arquivo."""
    return [quando.strftime(utils.FORMATO_DATA_LOG), destinatario, assunto, modelo, status, detalhe, perfil]


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _itens(tela):
    """Os envios da lista (as opções que abrem o detalhe), do mais novo para o mais antigo."""
    return [i for b in _blocos(tela, "opcoes") for i in b["itens"] if i["acao"] == "ver"]


def _textos(tela):
    """Todo texto que a tela mostra, bloco por bloco (rótulos e explicações dos botões também)."""
    saida = []
    for b in tela["blocos"]:
        saida += [b[c] for c in ("texto", "rotulo") if c in b]
        saida += [x for i in b.get("itens", []) for x in (i["rotulo"], i["detalhe"])]
    return saida


def _tudo(tela):
    return "\n".join(_textos(tela))


def _toques(tela):
    """(rótulo, ação, dados, função) de tudo que dá para tocar: botões e opções."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"], b.get("funcao")))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"], i.get("funcao")) for i in b["itens"]]
    return achados


def _foto(caminho_do_log):
    """O log de envios e o banco como estão agora, para provar que nada mudou."""
    try:
        with open(caminho_do_log, "rb") as arquivo:
            log = hashlib.sha256(arquivo.read()).hexdigest()
    except OSError:
        log = None
    with closing(sqlite3.connect(cand_db._caminho_db)) as con:
        return log, list(con.iterdump())


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.log = email_mgr._caminho_log()  # Na pasta temporária do ambiente, ao lado do banco do teste
        # Como será depois da junção: a função na lista do celular, para o teste passar pelo motor de verdade
        for patcher in (mock.patch.object(celular, "ADAPTADORES", (*[a for a in celular.ADAPTADORES if a != "celular_historico"], "celular_historico")),
                        mock.patch.dict(celular._cache, {"modulos": None}), mock.patch.object(historico, "_agora", return_value=AGORA)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def escrever(self, *registros):
        with open(self.log, "w", newline="", encoding="utf-8") as arquivo:
            escritor = csv.writer(arquivo)
            escritor.writerow(utils.LOG_COLUNAS)
            escritor.writerows(registros)

    def abrir(self):
        return celular.agir(historico.ID)

    def agir(self, acao, dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere o nome da ação, o tamanho dos dados e a tela devolvida)."""
        return celular.agir(historico.ID, acao, dados or {}, campos or {})

    def tocar(self, tela, parte):
        """Toca no primeiro botão cujo rótulo tem `parte`, como a página faz: manda os campos da tela e abre a função do botão, se ele tiver uma."""
        _, acao, dados, funcao = next(b for b in _toques(tela) if parte in b[0])
        campos = {b["nome"]: b["valor"] for b in _blocos(tela, "campo")}
        return celular.agir(funcao or historico.ID, acao, dados, campos)

    def detalhe_de(self, posicao_na_lista=0, **dados_da_lista):
        """O detalhe do envio que está nessa posição da lista (a 0 é o mais novo)."""
        item = _itens(self.agir("lista", dados_da_lista))[posicao_na_lista]
        return self.agir(item["acao"], item["dados"])

    def sem_contato(self, tela):
        """Nenhum texto da tela tem e-mail inteiro nem número de 8 dígitos ou mais."""
        for texto in _textos(tela):
            self.assertIsNone(re.search(r"\d{8,}", texto), texto)
            self.assertIsNone(re.search(REGEX_EMAIL, texto), texto)


class TestFuncao(Base):
    def test_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(historico.ID, r"^[a-z0-9_]{1,40}$")
        self.assertEqual((historico.ID, historico.TITULO), ("historico", "🕑 Histórico de envios"))
        self.assertGreaterEqual(len(historico.RESUMO), 25)
        self.assertTrue(callable(historico.abrir) and callable(historico.agir))

    def test_nao_repete_id_nem_emoji_de_outra_funcao(self):
        todas = celular.funcoes()
        outras = [f for f in todas if f.ID != historico.ID]
        self.assertEqual(len(todas), len(outras) + 1)
        self.assertNotIn(historico.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_acha_a_funcao_pelas_palavras_do_historico(self):
        for palavra in ("historico", "envios", "e-mail", "periodo", "texto", "falhou", "curriculo", "candidatura"):
            with self.subTest(palavra):
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")
                self.assertIn(historico.ID, [i.get("funcao") for i in lista["itens"]])


class TestLista(Base):
    def test_sem_log_diz_que_nao_ha_envios_e_ainda_mostra_os_filtros(self):
        tela = self.abrir()  # O arquivo do teste ainda nem existe
        self.assertIn("Nenhum envio por e-mail registrado ainda.", _tudo(tela))
        self.assertEqual(_itens(tela), [])
        self.assertEqual([r for r, *_ in _toques(tela)], ["🔄 Atualizar", "Hoje", "7 dias", "30 dias", "✔ Tudo", "🔎 Procurar"])
        self.assertTrue(tela["manter"])

    def test_do_mais_novo_para_o_mais_antigo_com_o_contato_mascarado(self):
        self.escrever(registro(antes(hours=3), RH, "Vaga de redes"), registro(antes(hours=2), VAGAS, "Vaga de suporte"), registro(antes(hours=1), ANA, "Vaga de infra"))
        itens = _itens(self.abrir())
        self.assertEqual([(i["rotulo"], i["detalhe"]) for i in itens],
                         [("Vaga de infra", "✔ 28/12 09:00 · a***@exemplo.com.br"), ("Vaga de suporte", "✔ 28/12 08:00 · v***@example.com"),
                          ("Vaga de redes", "✔ 28/12 07:00 · r***@empresa-exemplo.com.br")])
        self.assertEqual([(i["acao"], i["dados"]["n"]) for i in itens], [("ver", 2), ("ver", 1), ("ver", 0)])  # A posição de cada envio no log
        self.sem_contato(self.abrir())

    def test_falha_aparece_com_x_e_a_palavra_do_log(self):
        self.escrever(registro(antes(hours=2), status="Falha", detalhe="caixa cheia"), registro(antes(hours=1), VAGAS))
        self.assertEqual([i["detalhe"] for i in _itens(self.abrir())], ["✔ 28/12 09:00 · v***@example.com", "✘ Falha · 28/12 08:00 · r***@empresa-exemplo.com.br"])

    def test_so_os_30_mais_recentes_e_avisa(self):
        self.escrever(*[registro(antes(minutes=100 - n), assunto=f"Vaga {n:03d}") for n in range(35)])
        tela = self.abrir()
        itens = _itens(tela)
        self.assertEqual(len(itens), historico.MAX_NA_TELA)
        self.assertEqual((itens[0]["rotulo"], itens[-1]["rotulo"]), ("Vaga 034", "Vaga 005"))
        self.assertIn("35 envio(s)", _tudo(tela))
        self.assertIn("Mostro os 30 mais recentes.", _tudo(tela))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_resumo_conta_sucessos_falhas_e_contatos_diferentes_so_dos_que_deram_certo(self):
        self.escrever(registro(antes(hours=5), RH), registro(antes(hours=4), RH.upper()), registro(antes(hours=3), VAGAS), registro(antes(hours=2), ANA, status="Falha"))
        self.assertIn("4 envio(s): ✔ 3 com sucesso, ✘ 1 com falha, para 2 contato(s) diferente(s).", _tudo(self.abrir()))  # O mesmo e-mail em maiúsculas é o mesmo contato

    def test_linhas_estranhas_do_csv_nao_derrubam_a_lista(self):
        with open(self.log, "w", newline="", encoding="utf-8") as arquivo:
            escritor = csv.writer(arquivo)
            escritor.writerow(utils.LOG_COLUNAS)
            escritor.writerow([antes(hours=1).strftime(utils.FORMATO_DATA_LOG), VAGAS])  # Linha curta: faltam as colunas
            escritor.writerow(["ontem", RH, "", "Padrão", "Sucesso", "", ""])  # Data que não dá para ler e sem assunto
            escritor.writerow(registro(antes(hours=2), ANA, f"Contato {VAGAS} {FONE} " + "x" * 5000) + ["coluna", "a mais"])  # Longa e com coluna a mais
            escritor.writerow(["", "", "", "", "", "", ""])  # Sem destinatário: o PC também ignora
        itens = _itens(self.abrir())  # Do mais novo (a última linha do arquivo) para o mais antigo
        self.assertEqual(len(itens), 3)
        self.assertTrue(itens[0]["rotulo"].startswith("Contato [e-mail] [telefone] x"))
        self.assertEqual((itens[1]["rotulo"], itens[1]["detalhe"]), ("(sem assunto)", "✔ ontem · r***@empresa-exemplo.com.br"))
        self.assertEqual((itens[2]["rotulo"], itens[2]["detalhe"]), ("(sem assunto)", "✘ Falha · 28/12 09:00 · v***@example.com"))  # Sem status vale como falha, como no PC
        self.sem_contato(self.abrir())
        self.assertEqual(len(_itens(self.agir("lista", {"p": "7"}))), 2)  # A data que não dá para ler só aparece em Tudo
        for item in itens:
            self.assertEqual(self.agir(item["acao"], item["dados"])["blocos"][0]["rotulo"], "← Histórico")  # E o detalhe de cada uma abre

    def test_log_ilegivel_vira_aviso_e_os_botoes_continuam(self):
        with open(self.log, "wb") as arquivo:
            arquivo.write(b"data_hora,destinatario\n2026-12-28 09:00:00,caf\xe9@example.com\n")
        tela = self.abrir()
        avisos = _blocos(tela, "aviso")
        self.assertEqual(len(avisos), 1)
        self.assertFalse(avisos[0]["ok"])
        self.assertIn("Não consegui ler o histórico agora (UnicodeDecodeError). Toque em 🔄 Atualizar", avisos[0]["texto"])
        self.assertEqual(_itens(tela), [])
        self.assertIn("🔄 Atualizar", [r for r, *_ in _toques(tela)])
        tela = self.agir("ver", {"n": 0, "h": "2026-12-28 09:00:00"})  # Sem ler o log, o detalhe volta para a lista, com o aviso
        self.assertEqual(_blocos(tela, "aviso")[0]["texto"], "Esse envio não está mais no histórico (ou o histórico não abriu agora). Veja a lista de novo.")


class TestFiltros(Base):
    def test_periodos_hoje_7_30_e_tudo(self):
        self.escrever(registro(antes(days=40), assunto="quarenta"), registro(antes(days=30, seconds=1), assunto="trinta e um"), registro(antes(days=30), assunto="trinta"),
                      registro(antes(days=7, seconds=1), assunto="sete e um"), registro(antes(days=7), assunto="sete"), registro(antes(days=1, hours=1), assunto="ontem"),
                      registro(antes(hours=9, minutes=59), assunto="hoje cedo"), registro(antes(hours=10, seconds=1), assunto="ontem a noite"), registro(antes(minutes=1), assunto="agora"))
        rotulos = lambda periodo: [i["rotulo"] for i in _itens(self.agir("lista", {"p": periodo}))]
        self.assertEqual(rotulos("hoje"), ["agora", "hoje cedo"])  # Hoje começa à meia-noite
        self.assertEqual(rotulos("7"), ["agora", "ontem a noite", "hoje cedo", "ontem", "sete"])  # O limite exato entra, um segundo antes não
        self.assertEqual(rotulos("30"), ["agora", "ontem a noite", "hoje cedo", "ontem", "sete", "sete e um", "trinta"])
        self.assertEqual(len(rotulos("tudo")), 9)
        self.assertEqual(len(_itens(self.abrir())), 9)  # Ao abrir é Tudo

    def test_o_periodo_escolhido_aparece_marcado_e_vai_nos_botoes_das_linhas(self):
        self.escrever(registro(antes(hours=1)))
        tela = self.agir("lista", {"p": "30"})
        self.assertEqual([r for r, *_ in _toques(tela) if r.endswith(("Hoje", "7 dias", "30 dias", "Tudo"))], ["Hoje", "7 dias", "✔ 30 dias", "Tudo"])
        self.assertEqual(_itens(tela)[0]["dados"]["p"], "30")

    def test_o_texto_vale_para_assunto_dominio_status_e_perfil_sem_ligar_para_acento_nem_maiuscula(self):
        self.escrever(registro(antes(hours=4), RH, "Candidatura: Técnico de Suporte"), registro(antes(hours=3), VAGAS, "Vaga de redes"),
                      registro(antes(hours=2), ANA, "Vaga de infra", status="Falha", detalhe="caixa cheia"), registro(antes(hours=1), "gente@example.org", "Vaga de dados", perfil="Reserva"))
        achados = lambda texto, **dados: [i["rotulo"] for i in _itens(self.agir("lista", dados, {"busca": texto}))]
        self.assertEqual(achados("TECNICO"), ["Candidatura: Técnico de Suporte"])  # O assunto, sem acento nem maiúscula
        self.assertEqual(achados("empresa-exemplo"), ["Candidatura: Técnico de Suporte"])  # O domínio dá o nome da empresa
        self.assertEqual(achados("falha"), ["Vaga de infra"])  # O status
        self.assertEqual(achados("caixa cheia"), ["Vaga de infra"])  # O motivo da falha
        self.assertEqual(achados("reserva"), ["Vaga de dados"])  # O perfil
        self.assertEqual(len(achados("  vaga de  ")), 3)  # Espaços do começo e do fim saem; no meio valem
        self.assertEqual(achados("vaga  de"), [])
        self.assertEqual(achados("zzz"), [])
        self.assertIn("Nenhum envio encontrado com esse período e esse texto.", _tudo(self.agir("lista", {}, {"busca": "zzz"})))
        self.assertEqual(achados("", p="7"), achados("", p="tudo"))  # Sem texto, só vale o período
        self.assertEqual(achados("vaga", p="hoje"), ["Vaga de dados", "Vaga de infra", "Vaga de redes"])  # Texto e período juntos

    def test_o_texto_acha_pela_empresa_e_pela_vaga_da_candidatura_do_contato(self):
        cand_db.registrar_candidatura(VAGAS, assunto="Candidatura", empresa="Loja Boa Ltda.", vaga="Técnico de Informática")
        self.escrever(registro(antes(hours=2), VAGAS, "Candidatura"), registro(antes(hours=1), RH, "Candidatura"))
        achados = lambda texto: [i["detalhe"] for i in _itens(self.agir("lista", {}, {"busca": texto}))]
        self.assertEqual(achados("loja boa"), ["✔ 28/12 08:00 · v***@example.com"])  # O log só tem o e-mail: a empresa vem da candidatura
        self.assertEqual(achados("Informática"), ["✔ 28/12 08:00 · v***@example.com"])  # E a vaga também
        self.assertEqual(achados("padaria"), [])

    def test_banco_ocupado_deixa_a_busca_so_com_o_que_o_log_tem(self):
        self.escrever(registro(antes(hours=1), RH, "Vaga de redes"))
        with mock.patch.object(cand_db, "listar", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertEqual([i["rotulo"] for i in _itens(self.agir("lista", {}, {"busca": "redes"}))], ["Vaga de redes"])
            self.assertEqual(_itens(self.agir("lista", {}, {"busca": "loja boa"})), [])

    def test_o_texto_digitado_vem_do_campo_ou_dos_dados_e_e_cortado_em_60_letras(self):
        self.escrever(registro(antes(hours=1), assunto="Vaga de redes"))
        tela = self.agir("lista", {}, {"busca": "a" * 500})
        self.assertEqual(_blocos(tela, "campo")[0]["valor"], "a" * historico.MAX_BUSCA)
        self.assertEqual(_blocos(self.agir("lista", {"q": "redes"}, {"busca": "outra coisa"}), "campo")[0]["valor"], "redes")  # Voltar do detalhe traz o texto de antes
        self.assertEqual(_blocos(self.agir("lista", {"q": "x" * 1000}), "campo")[0]["valor"], "x" * historico.MAX_BUSCA)
        self.escrever(registro(antes(hours=1), assunto="a" * 500))
        self.assertEqual(_itens(self.agir("lista", {}, {"busca": "a" * 500}))[0]["dados"]["q"], "a" * historico.MAX_BUSCA)  # O que vai nos botões também
        self.assertEqual(_itens(self.agir("lista", {"q": ["x"]}, {"busca": "aaa"}))[0]["dados"]["q"], "aaa")  # Dado que não é texto não vale
        with self.assertRaises(ValueError):
            self.agir("lista", {"q": "x" * 3000})  # O motor já barra dados grandes demais


class TestDetalhe(Base):
    def test_mostra_data_canal_situacao_assunto_modelo_perfil_e_contato_mascarado(self):
        self.escrever(registro(antes(hours=1), RH, "Candidatura: Analista de Suporte"))
        tela = self.agir("ver", {"n": 0, "h": "2026-12-28 09:00:00", "p": "7", "q": "analista"})
        self.assertEqual(tela["blocos"][1], {"t": "secao", "texto": "Candidatura: Analista de Suporte"})
        self.assertEqual(tela["blocos"][2]["texto"], "Envio: ✔ Sucesso\nData: 28/12/2026 às 09:00\nCanal: E-mail\nContato: r***@empresa-exemplo.com.br\nModelo: Padrão\nPerfil: Principal")
        self.assertEqual(_toques(tela)[0], ("← Histórico", "lista", {"p": "7", "q": "analista"}, None))  # Voltar mantém o período e o texto
        self.assertEqual(_toques(tela)[-1], ("🔄 Atualizar", "ver", {"n": 0, "h": "2026-12-28 09:00:00", "p": "7", "q": "analista"}, None))  # E atualizar abre o mesmo envio
        self.assertFalse(tela["manter"])
        self.sem_contato(tela)

    def test_falha_mostra_o_motivo_sem_contato_nem_chave_nem_caminho(self):
        motivo = f"Servidor recusou {RH}: caixa cheia. Fone {FONE}, arquivo {CAMINHO}, chave {CHAVE_DO_GOOGLE}"
        self.escrever(registro(antes(hours=1), RH, f"Currículo para {VAGAS}", status="Falha", detalhe=motivo))
        tela = self.detalhe_de()
        texto = _tudo(tela)
        self.assertIn("Envio: ✘ Falha", texto)
        self.assertIn("Detalhe: Servidor recusou [e-mail]: caixa cheia. Fone [telefone], arquivo [caminho], chave [segredo]", texto)
        self.assertIn("Currículo para [e-mail]", texto)
        for valor in (RH, VAGAS, FONE, CAMINHO, CHAVE_DO_GOOGLE, "curriculo.pdf"):
            self.assertNotIn(valor, texto)
        self.sem_contato(tela)

    def test_mostra_a_candidatura_do_contato_e_o_botao_abre_em_candidaturas(self):
        cand_db.registrar_candidatura(RH, assunto="Antiga", empresa="Loja Velha", vaga="Auxiliar", data="2026-12-01 09:00:00")
        mais_nova = cand_db.registrar_candidatura(RH, assunto="Candidatura", empresa="Loja Boa Ltda.", vaga="Analista de Suporte", data="2026-12-28 09:00:00")
        cand_db.alterar_status(mais_nova, cand_db.RESPONDEU)
        self.escrever(registro(antes(hours=1), RH))
        tela = self.detalhe_de()
        self.assertIn("Loja Boa Ltda. — Analista de Suporte\nSituação: Respondeu", _tudo(tela))  # A mais recente do contato, com a situação de agora
        self.assertNotIn("Loja Velha", _tudo(tela))
        self.assertEqual([t for t in _toques(tela) if t[3]], [("📨 Abrir em Candidaturas", "ver", {"id": mais_nova, "sit": ""}, "candidaturas")])
        self.assertIn("candidaturas", [f.ID for f in celular.funcoes()])  # O botão aponta para uma função que existe
        aberta = self.tocar(tela, "Abrir em Candidaturas")  # E de fato abre a candidatura lá, onde se muda a situação
        self.assertEqual(aberta["titulo"], "📨 Candidaturas")
        self.assertIn("Loja Boa Ltda. — Analista de Suporte", _tudo(aberta))
        self.assertIn("Mudar a situação", _tudo(aberta))
        cand_db.alterar_status(mais_nova, cand_db.ENTREVISTA)
        self.assertIn("Situação: Entrevista", _tudo(self.tocar(tela, "Atualizar")))  # Atualizar traz a situação nova sem voltar à lista
        self.sem_contato(tela)

    def test_sem_candidatura_do_contato_nao_tem_botao(self):
        self.escrever(registro(antes(hours=1), RH))
        tela = self.detalhe_de()
        self.assertIn("Não achei a candidatura deste contato no app", _tudo(tela))
        self.assertEqual([t for t in _toques(tela) if t[3]], [])

    def test_banco_ocupado_so_tira_a_parte_da_candidatura(self):
        self.escrever(registro(antes(hours=1), RH))
        with mock.patch.object(cand_db, "ultima_para_destinatario", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.detalhe_de()
        self.assertIn("Envio: ✔ Sucesso", _tudo(tela))
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("Não consegui ler a candidatura agora (OperationalError)", _blocos(tela, "aviso")[0]["texto"])

    def test_envio_que_sumiu_ou_mudou_entre_dois_toques_volta_para_a_lista_com_aviso(self):
        self.escrever(registro(antes(hours=3), RH, "Primeiro"), registro(antes(hours=2), VAGAS, "Segundo"), registro(antes(hours=1), ANA, "Terceiro"))
        toque = next(i for i in _itens(self.abrir()) if i["rotulo"] == "Segundo")
        self.escrever(registro(antes(hours=3), RH, "Primeiro"), registro(antes(hours=1), ANA, "Terceiro"))  # O "Segundo" saiu e o "Terceiro" ocupou o lugar dele
        for dados in (toque["dados"], {**toque["dados"], "n": 50}):
            tela = self.agir("ver", dados)
            self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
            self.assertIn("Esse envio não está mais no histórico", _tudo(tela))
            self.assertNotIn("Envio:", _tudo(tela))  # Não abriu o envio que ocupou o lugar
            self.assertEqual([i["rotulo"] for i in _itens(tela)], ["Terceiro", "Primeiro"])  # Mostra a lista de agora
        self.escrever()  # O log sem nenhuma linha
        self.assertIn("Esse envio não está mais no histórico", _tudo(self.agir("ver", toque["dados"])))


class TestEntradaRuim(Base):
    def test_posicao_data_ou_periodo_que_nao_servem_sao_erro_e_nada_abre(self):
        self.escrever(registro(antes(hours=1)))
        for ruim in ("0", "", None, True, 0.5, -1, 10 ** 10, [0]):
            with self.assertRaises(ValueError, msg=f"n={ruim!r}") as erro:
                historico.agir("ver", {"n": ruim, "h": "2026-12-28 09:00:00"}, {})
            self.assertEqual(str(erro.exception), "envio inválido")
        for ruim in (None, 5, ["x"], "x" * 41):
            with self.assertRaises(ValueError, msg=f"h={ruim!r}") as erro:
                historico.agir("ver", {"n": 0, "h": ruim}, {})
            self.assertEqual(str(erro.exception), "envio inválido")
        with self.assertRaises(ValueError):
            historico.agir("ver", {"h": "2026-12-28 09:00:00"}, {})
        for acao in ("lista", "ver"):
            for ruim in ("semana", "", None, 7, ["hoje"], {"p": "hoje"}):
                with self.assertRaises(ValueError, msg=f"{acao} p={ruim!r}") as erro:
                    historico.agir(acao, {"p": ruim, "n": 0, "h": "2026-12-28 09:00:00"}, {})
                self.assertEqual(str(erro.exception), "esse período não existe")

    def test_acao_desconhecida_e_erro(self):
        for acao in ("apagar", "enviar", "mudar", ""):
            with self.assertRaises(ValueError, msg=acao) as erro:
                historico.agir(acao, {}, {})
            self.assertEqual(str(erro.exception), "essa ação não existe")
        with self.assertRaises(ValueError):
            celular.agir(historico.ID, "Ação Inválida", {}, {})  # O motor também barra o nome fora do formato

    def test_campos_que_nao_servem_sao_ignorados(self):
        self.escrever(registro(antes(hours=1)))
        tela = self.agir("lista", {}, {"busca": 5, "nome ruim": "z", "outro": "y"})  # O motor só deixa passar campo de texto com nome simples
        self.assertEqual((_blocos(tela, "campo")[0]["valor"], len(_itens(tela))), ("", 1))


class TestSoLeitura(Base):
    def test_nada_muda_no_log_nem_no_banco(self):
        cand_db.registrar_candidatura(RH, assunto="Candidatura", empresa="Loja Boa Ltda.", vaga="Analista")
        self.escrever(registro(antes(hours=2), RH), registro(antes(hours=1), VAGAS, status="Falha", detalhe="caixa cheia"))
        antes_de_tudo = _foto(self.log)
        for periodo in ("hoje", "7", "30", "tudo"):
            self.agir("lista", {"p": periodo}, {"busca": "redes"})
        for item in _itens(self.abrir()):
            for _, acao, dados, funcao in _toques(self.agir(item["acao"], item["dados"])):
                celular.agir(funcao or historico.ID, acao, dados, {})  # Cada botão de cada detalhe, inclusive o que abre em Candidaturas
        self.assertEqual(_foto(self.log), antes_de_tudo)
        self.assertIsNotNone(antes_de_tudo[0])  # O log existia e continua igual

    def test_os_unicos_botoes_sao_de_ver_e_o_unico_que_sai_da_funcao_abre_a_candidatura(self):
        cand_db.registrar_candidatura(RH, assunto="Candidatura", empresa="Loja Boa Ltda.", vaga="Analista")
        self.escrever(registro(antes(hours=1), RH))
        todos = _toques(self.abrir()) + _toques(self.detalhe_de())
        self.assertEqual({a for _, a, _, f in todos if not f}, {"lista", "ver"})
        self.assertEqual([(a, f) for _, a, _, f in todos if f], [("ver", "candidaturas")])
        self.assertFalse([r for r, *_ in todos if re.search(r"apagar|excluir|remover|enviar|reenviar|limpar", r, re.I)])

    def test_le_o_mesmo_log_que_o_pc_escreve_e_so_o_da_pasta_temporaria(self):
        self.assertTrue(self.log.startswith(self.ambiente.pasta.name))  # Nunca o log_envios.csv de verdade
        utils.salvar_log_envio(self.log, VAGAS, "Candidatura: Redes", "Padrão", "Sucesso", perfil="Principal")  # O jeito que o app grava, não o do teste
        utils.salvar_log_envio(self.log, RH, "Candidatura: Suporte", "Padrão", "Falha", "caixa cheia", "Principal")
        with mock.patch.object(historico, "ler_log_envios", wraps=utils.ler_log_envios) as lido:
            itens = _itens(self.abrir())
        lido.assert_called_once_with(self.log)
        self.assertEqual([i["rotulo"] for i in itens], ["Candidatura: Suporte", "Candidatura: Redes"])
        self.assertTrue(itens[0]["detalhe"].startswith("✘ Falha · "))

    def test_pelo_motor_cada_tela_cabe_e_nenhuma_mostra_contato_inteiro(self):
        cand_db.registrar_candidatura(RH, assunto="Candidatura", empresa="Loja Boa Ltda.", vaga="Analista")
        self.escrever(*[registro(antes(minutes=n), [RH, VAGAS, ANA][n % 3], f"Vaga {n}", status="Falha" if n % 4 == 0 else "Sucesso", detalhe=f"erro com {FONE}") for n in range(1, 45)])
        telas = [self.abrir(), self.agir("lista", {"p": "hoje"}, {"busca": "vaga"}), self.detalhe_de(), self.detalhe_de(3), self.detalhe_de(0, p="30")]
        for tela in telas:
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
            self.sem_contato(tela)
        self.assertEqual([t["manter"] for t in telas], [True, True, False, False, False])
        bruto = historico.abrir()
        self.assertEqual([b.get("texto") for b in celular.validar(bruto)["blocos"]], [b.get("texto") for b in bruto["blocos"]])  # O motor não precisou cortar nada


if __name__ == "__main__":
    unittest.main()
