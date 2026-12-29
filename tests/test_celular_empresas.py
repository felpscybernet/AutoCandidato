"""Celular: Empresas (modules/celular_empresas.py): a lista com os mesmos números da página do PC, a busca por nome, o filtro de período, o histórico de cada empresa com o
contato escondido e os limites do motor de telas. É só leitura: nada muda no banco e nada sai por e-mail nem por WhatsApp. O relógio da função é fixo (segunda-feira,
28/12/2026, 10h). Empresas, vagas, e-mails e telefones são inventados e ficam só no banco temporário do teste."""
import ast
import json
import os
import re
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.celular_empresas as empresas_celular
import modules.celular_telas as celular
import modules.email_manager as email_mgr
import modules.empresas_gui as empresas_gui

ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORMATO = "%Y-%m-%d %H:%M:%S"
AGORA = datetime(2026, 12, 28, 10, 0)  # segunda-feira
NUMERO = "61" + "90000" + "4333"  # Montado aqui: um número comprido escrito direto no arquivo confunde a faxina de privacidade
NUMERO_FORMATADO = "(61) 90000-4333"
EMAIL = "joana.rh@example.com"
LOJA, CAFE, CLINICA = "Loja Boa Ltda.", "Café Central", "Clínica Vida"
PALAVRAS_DA_LUPA = ("empresas", "empresa", "candidaturas", "respostas", "entrevistas", "busca", "nome", "periodo", "historico", "leitura")
ARQUIVOS_REAIS = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json", "candidaturas.db", "autocandidato.log")


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados)."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _empresas(tela):
    """As empresas da lista (os itens que abrem o histórico), na ordem da tela."""
    return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"] if i["acao"] == "ver"]


def _periodos(tela):
    return [i["rotulo"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"] if i["acao"] == "lista"]


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _tudo(tela):
    """A tela inteira como a página recebe (botões e dados também), para conferir que um contato não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _campo(tela):
    return next(b for b in tela["blocos"] if b["t"] == "campo")


def _foto_do_banco():
    with closing(sqlite3.connect(cand_db._caminho_db)) as con:
        return list(con.iterdump())


def _foto_dos_arquivos_reais():
    """Se existe, de quando é e quanto pesa cada arquivo de dados do app (o de verdade, na pasta do app, não o temporário do teste)."""
    achados = {}
    for nome in ARQUIVOS_REAIS:
        caminho = os.path.join(PASTA, nome)
        achados[nome] = (os.path.getmtime(caminho), os.path.getsize(caminho)) if os.path.exists(caminho) else None
    return achados


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp, self.n = SmtpFalso(), 0
        for p in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),
                  mock.patch.object(celular, "ADAPTADORES", ("celular_empresas",)), mock.patch.dict(celular._cache, {"modulos": None}),  # Só esta função na lista do celular
                  mock.patch.object(empresas_celular, "_agora", return_value=AGORA)):
            p.start()
            self.addCleanup(p.stop)

    def agir(self, acao="abrir", dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere nome da ação, tamanho dos dados e a tela devolvida)."""
        return celular.agir("empresas", acao, dados or {}, campos or {})

    def tocar(self, item):
        return self.agir(item["acao"], item["dados"])

    def candidatura(self, empresa, vaga="Analista de Suporte", destino=None, dias=0, status=None, **campos):
        """Uma candidatura feita `dias` antes do relógio da função (às 10h). Devolve o id."""
        self.n += 1
        cid = cand_db.registrar_candidatura(destino or f"rh{self.n}@example.com", assunto="Candidatura", remetente="eu@example.com", empresa=empresa, vaga=vaga,
                                            data=(AGORA - timedelta(days=dias)).strftime(FORMATO))
        if status:
            cand_db.alterar_status(cid, status)
        if campos:
            cand_db.atualizar(cid, **campos)
        return cid

    def da_empresa(self, rotulo):
        return next(i for i in _empresas(self.agir()) if i["rotulo"] == rotulo)


class TestLista(Base):
    def test_sem_candidatura_diz_que_ainda_nao_ha_empresa_e_deixa_a_busca_na_tela(self):
        tela = self.agir()
        self.assertEqual(tela["titulo"], "🏢 Empresas")
        self.assertFalse(tela["manter"])  # Abrir leva ao topo
        self.assertIn("Nenhuma empresa por aqui ainda", _texto(tela))
        self.assertEqual(_empresas(tela), [])
        self.assertEqual(_campo(tela)["nome"], "busca")
        self.assertEqual(_periodos(tela), ["✔ Tudo", "Últimos 30 dias", "Últimos 90 dias"])
        self.assertIn(("🔎 Procurar", "lista", {"p": "tudo"}), _botoes(tela))

    def test_lista_com_os_mesmos_numeros_da_pagina_do_pc_a_mais_recente_primeiro(self):
        loja = self.candidatura(LOJA, dias=3)
        self.candidatura("loja boa ltda.", "Atendente", dias=10, status=cand_db.RESPONDEU)  # A mesma empresa, escrita de outro jeito
        self.candidatura(CAFE, "Técnico de TI", dias=1, status=cand_db.ENTREVISTA)
        self.candidatura(CLINICA)
        self.candidatura("Confidencial", dias=2)  # Sem nome de empresa: o PC não lista
        cand_db.agendar_entrevista(loja, AGORA + timedelta(days=2), "", "Online", "", cand_db.ENTREVISTA_AGENDADA)  # Entrevista marcada conta, mesmo com a situação "Enviado"
        tela = self.agir()
        self.assertEqual([(i["rotulo"], i["detalhe"]) for i in _empresas(tela)],
                         [(CLINICA, "1 candidatura(s) · 0 resposta(s) · 0 entrevista(s) · última 28/12/2026 10:00"),
                          (CAFE, "1 candidatura(s) · 1 resposta(s) · 1 entrevista(s) · última 27/12/2026 10:00"),
                          (LOJA, "2 candidatura(s) · 1 resposta(s) · 1 entrevista(s) · última 25/12/2026 10:00")])
        self.assertIn("3 empresa(s), 4 candidatura(s), 2 resposta(s).", _texto(tela))
        for do_pc, na_tela in zip(cand_db.empresas(), _empresas(tela)):  # Os números são os do módulo que a página do PC usa
            self.assertEqual(na_tela["rotulo"], do_pc["empresa"])
            self.assertTrue(na_tela["detalhe"].startswith(f"{do_pc['candidaturas']} candidatura(s) · {do_pc['respostas']} resposta(s) · {do_pc['entrevistas']} entrevista(s)"))
        self.assertTrue(tela["manter"] is False and all(i["acao"] == "ver" for i in _empresas(tela)))

    def test_busca_pelo_pedaco_do_nome_sem_ligar_para_acento_nem_maiuscula(self):
        for nome in (CAFE, LOJA, CLINICA):
            self.candidatura(nome)
        casos = (("cafe", [CAFE]), ("CAFÉ", [CAFE]), ("boa", [LOJA]), ("  vida  ", [CLINICA]), ("clinica", [CLINICA]), ("ltda", [LOJA]), ("", [CLINICA, LOJA, CAFE]))
        for busca, esperado in casos:
            with self.subTest(busca=busca):
                tela = self.agir("lista", {}, {"busca": busca})
                self.assertEqual(sorted(i["rotulo"] for i in _empresas(tela)), sorted(esperado))
                self.assertEqual(_campo(tela)["valor"], busca.strip())  # O que você escreveu continua no campo
                self.assertTrue(tela["manter"])  # Procurar não joga você para o topo
        sem = self.agir("lista", {}, {"busca": "xyz"})
        self.assertEqual(_empresas(sem), [])
        self.assertIn("Nenhuma empresa com esse filtro", _texto(sem))

    def test_o_filtro_de_periodo_e_o_da_pagina_do_pc(self):
        self.candidatura(LOJA, dias=5)
        self.candidatura(CAFE, dias=45)
        self.candidatura(CLINICA, dias=100)
        nomes = lambda p: [i["rotulo"] for i in _empresas(self.agir("lista", {"p": p}))]
        self.assertEqual(nomes("tudo"), [LOJA, CAFE, CLINICA])
        self.assertEqual(nomes("30"), [LOJA])
        self.assertEqual(nomes("90"), [LOJA, CAFE])
        self.assertEqual(_periodos(self.agir("lista", {"p": "30"})), ["Tudo", "✔ Últimos 30 dias", "Últimos 90 dias"])
        self.assertEqual([i["dados"] for b in self.agir()["blocos"] if b["t"] == "opcoes" for i in b["itens"] if i["acao"] == "lista"], [{"p": "tudo"}, {"p": "30"}, {"p": "90"}])
        self.assertIn("Nenhuma empresa com esse filtro", _texto(self.agir("lista", {"p": "30"}, {"busca": "clinica"})))

    def test_o_periodo_conta_o_dia_inteiro_do_limite_e_so_as_candidaturas_dele(self):
        self.candidatura(LOJA, dias=30)  # Exatamente 30 dias: entra, como no PC
        self.candidatura(CAFE, dias=31)
        self.candidatura(LOJA, "Atendente", dias=60)  # Mesma empresa, mas antes do período
        tela = self.agir("lista", {"p": "30"})
        self.assertEqual([(i["rotulo"], i["detalhe"][:16]) for i in _empresas(tela)], [(LOJA, "1 candidatura(s)")])
        self.assertIn("1 empresa(s), 1 candidatura(s), 0 resposta(s).", _texto(tela))
        self.assertIn("2 candidatura(s)", _empresas(self.agir())[0]["detalhe"])  # Sem o filtro, as duas contam

    def test_os_periodos_sao_os_mesmos_da_pagina_do_pc(self):
        self.assertEqual([(rotulo, dias) for _, rotulo, dias in empresas_celular.PERIODOS], list(empresas_gui.PERIODOS.items()))

    def test_mostra_no_maximo_30_e_diz_que_ha_mais(self):
        for numero in range(empresas_celular.MAX_NA_TELA + 5):
            self.candidatura(f"Empresa {numero:03d}", dias=numero % 20)
        tela = self.agir()
        self.assertEqual(len(_empresas(tela)), empresas_celular.MAX_NA_TELA)
        self.assertIn(f"{empresas_celular.MAX_NA_TELA + 5} empresa(s), {empresas_celular.MAX_NA_TELA + 5} candidatura(s), 0 resposta(s) (mostro as 30 com candidatura mais recente).", _texto(tela))
        achada = _empresas(self.agir("lista", {}, {"busca": "Empresa 034"}))  # A que ficou de fora se acha pela busca
        self.assertEqual([i["rotulo"] for i in achada], ["Empresa 034"])

    def test_acao_de_busca_com_texto_estranho_nao_derruba(self):
        self.candidatura(CAFE)
        for busca in ("[(*", "' OR 1=1 --", "%", "\\", "a" * 5000, "\n\t  \n"):
            with self.subTest(busca=busca[:20]):
                tela = self.agir("lista", {}, {"busca": busca})
                self.assertLessEqual(len(_campo(tela)["valor"]), empresas_celular.MAX_BUSCA)
        self.assertEqual([i["rotulo"] for i in _empresas(self.agir("lista", {"q": 123}, {"busca": "cafe"}))], [CAFE])  # "q" que não é texto vale o campo
        self.assertEqual([i["rotulo"] for i in _empresas(self.agir("lista", {"q": "cafe"}, {"busca": "boa"}))], [CAFE])  # O do botão de voltar ganha do campo


class TestDetalhe(Base):
    def test_mostra_todas_as_candidaturas_com_vaga_situacao_quando_e_motivo(self):
        self.candidatura(LOJA, "Analista de Suporte", "rh@example.com", dias=2)
        self.candidatura(LOJA, "Atendente de TI", "vagas@example.org", dias=9, status=cand_db.RECUSADO, motivo_recusa="Escolheram outra pessoa")
        self.candidatura(CAFE, "Técnico de TI")
        tela = self.tocar(self.da_empresa(LOJA))
        texto = _texto(tela)
        for esperado in ("Ao todo: 2 candidatura(s) · 1 resposta(s) · 0 entrevista(s) · última 26/12/2026 10:00", "Histórico com a empresa (2)",
                         "26/12/2026 10:00 · Analista de Suporte\nSituação: Enviado · Contato: r***@example.com",
                         "19/12/2026 10:00 · Atendente de TI\nSituação: Recusado · Contato: v***@example.org\nMotivo da recusa: Escolheram outra pessoa"):
            self.assertIn(esperado, texto)
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "secao"], [LOJA, "Histórico com a empresa (2)"])
        self.assertNotIn("Técnico de TI", texto)  # Só a empresa tocada
        self.assertLess(texto.index("Analista de Suporte"), texto.index("Atendente de TI"))  # A mais nova primeiro

    def test_o_historico_mostra_tudo_mesmo_com_o_filtro_de_periodo_como_no_pc(self):
        self.candidatura(LOJA, "Analista de Suporte", dias=5)
        self.candidatura(LOJA, "Atendente de TI", dias=60)
        item = next(i for i in _empresas(self.agir("lista", {"p": "30"})) if i["rotulo"] == LOJA)
        self.assertIn("1 candidatura(s)", item["detalhe"])  # A lista conta só o período
        texto = _texto(self.tocar(item))
        self.assertIn("Histórico com a empresa (2)", texto)  # O histórico, todo
        self.assertIn("Atendente de TI", texto)

    def test_o_contato_aparece_escondido_em_qualquer_tipo_de_envio(self):
        self.candidatura(LOJA, destino=EMAIL, dias=1)
        self.candidatura(LOJA, destino="whatsapp:" + NUMERO, dias=2)
        self.candidatura(LOJA, destino="link:https://empresa.gupy.io/jobs/123?token=abc", dias=3)
        self.candidatura(LOJA, destino="presencial:", dias=4)
        tela = self.tocar(self.da_empresa(LOJA))
        for esperado in ("Contato: j***@example.com", "Contato: WhatsApp final 4333", "Contato: Link (empresa.gupy.io)", "Contato: Presencial"):
            self.assertIn(esperado, _texto(tela))
        for contato in (EMAIL, "joana.rh", NUMERO, NUMERO_FORMATADO, "90000", "token=abc", "/jobs/123"):
            self.assertNotIn(contato, _tudo(tela))
        self.assertNotIn(EMAIL, _tudo(self.agir()))  # Nem na lista (os botões da lista não carregam contato)

    def test_contato_escrito_no_nome_da_empresa_da_vaga_e_do_motivo_sai_escondido(self):
        self.candidatura(f"Loja Boa {EMAIL}", f"Atendente (ligar {NUMERO_FORMATADO} ou {EMAIL})", status=cand_db.RECUSADO, motivo_recusa=f"Falar com {EMAIL} ou {NUMERO}")
        lista = self.agir()
        item, = _empresas(lista)
        self.assertEqual(item["rotulo"], "Loja Boa [e-mail]")
        detalhe = self.tocar(item)  # O toque ainda acha a empresa pelo nome escondido
        self.assertIn("Atendente (ligar [telefone] ou [e-mail])", _texto(detalhe))
        self.assertIn("Motivo da recusa: Falar com [e-mail] ou [telefone]", _texto(detalhe))
        for tela in (lista, detalhe):
            for contato in (EMAIL, "joana.rh", NUMERO, NUMERO_FORMATADO, "90000"):
                self.assertNotIn(contato, _tudo(tela))

    def test_voltar_leva_para_a_lista_com_o_mesmo_periodo_e_a_mesma_busca(self):
        self.candidatura(LOJA, dias=5)
        self.candidatura(CAFE, dias=5)
        lista = self.agir("lista", {"p": "30"}, {"busca": "boa"})
        detalhe = self.tocar(_empresas(lista)[0])
        voltar = next(b for b in _botoes(detalhe) if b[0] == "← Empresas")
        self.assertEqual(voltar[1:], ("lista", {"p": "30", "q": "boa"}))
        de_volta = self.agir(voltar[1], voltar[2])
        self.assertEqual(([i["rotulo"] for i in _empresas(de_volta)], _campo(de_volta)["valor"], _periodos(de_volta)), ([LOJA], "boa", ["Tudo", "✔ Últimos 30 dias", "Últimos 90 dias"]))
        self.assertFalse(de_volta["manter"])  # Vindo do detalhe, volta ao topo

    def test_no_maximo_30_candidaturas_e_diz_quantas_faltam(self):
        for numero in range(empresas_celular.MAX_NA_TELA + 4):
            self.candidatura(LOJA, f"Vaga {numero:02d}", dias=numero)
        tela = self.tocar(self.da_empresa(LOJA))
        self.assertIn(f"Histórico com a empresa ({empresas_celular.MAX_NA_TELA + 4})", _texto(tela))
        self.assertEqual(_texto(tela).count("Situação: Enviado"), empresas_celular.MAX_NA_TELA)
        self.assertIn("E mais 4: veja todas na página Empresas do PC.", _texto(tela))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_candidatura_sem_vaga_anotada_e_sem_data_valida_nao_quebra(self):
        cid = self.candidatura(LOJA, vaga="")
        with closing(sqlite3.connect(cand_db._caminho_db)) as con:
            con.execute("UPDATE candidaturas SET criado_em = 'ontem' WHERE id = ?", (cid,))
            con.commit()
        texto = _texto(self.tocar(self.da_empresa(LOJA)))
        self.assertIn("sem data · vaga não anotada", texto)

    def test_empresa_que_sumiu_entre_dois_toques_volta_para_a_lista_com_aviso(self):
        sumiu = self.candidatura(LOJA)
        self.candidatura(CAFE)
        item = self.da_empresa(LOJA)
        cand_db.excluir(sumiu)
        tela = self.tocar(item)
        aviso = tela["blocos"][0]
        self.assertEqual((aviso["t"], aviso["ok"]), ("aviso", False))
        self.assertIn("Essa empresa não aparece mais", aviso["texto"])
        self.assertEqual([i["rotulo"] for i in _empresas(tela)], [CAFE])

    def test_dados_impossiveis_do_celular_levantam_erro(self):
        self.candidatura(LOJA)
        for p in ("7", "", None, 30, ["tudo"], {"a": 1}, True):
            with self.subTest(p=p):
                with self.assertRaises(ValueError):
                    self.agir("lista", {"p": p})
                with self.assertRaises(ValueError):
                    self.agir("ver", {"e": LOJA, "p": p})
        for e in (None, "", "   ", 5, [LOJA], {"a": 1}, True, "x" * (empresas_celular.MAX_NOME + 1)):
            with self.subTest(e=e):
                with self.assertRaises(ValueError):
                    self.agir("ver", {"e": e})
        with self.assertRaises(ValueError):
            self.agir("ver", {})  # Sem a empresa
        for acao in ("apagar", "bloquear", "anotar", "mudar", "x"):  # A função é só de leitura: não existe ação que mude algo
            with self.subTest(acao=acao):
                with self.assertRaises(ValueError):
                    self.agir(acao, {"e": LOJA})

    def test_nome_e_vaga_enormes_nao_derrubam_a_tela_e_o_toque_ainda_acha_a_empresa(self):
        self.candidatura("Empresa Gigante " * 400, "Vaga " * 2000, status=cand_db.RECUSADO, motivo_recusa="Motivo " * 2000)
        item, = _empresas(self.agir())
        self.assertLessEqual(len(item["rotulo"]), empresas_celular.MAX_NOME)
        detalhe = self.tocar(item)
        self.assertLessEqual(len(detalhe["blocos"]), celular.MAX_BLOCOS)
        self.assertIn("Histórico com a empresa (1)", _texto(detalhe))


class TestSoLeitura(Base):
    def _tudo_que_se_toca(self):
        telas = [self.agir(), self.agir("lista", {"p": "30"}, {"busca": "boa"}), self.agir("lista", {"p": "90"})]
        for tela in list(telas):
            telas += [self.tocar(i) for i in _empresas(tela)]
        return telas

    def test_nada_muda_no_banco_nos_arquivos_do_app_nem_sai_mensagem(self):
        self.candidatura(LOJA, destino=EMAIL, status=cand_db.RESPONDEU)
        self.candidatura(CAFE, destino="whatsapp:" + NUMERO, dias=40)
        banco, arquivos = _foto_do_banco(), _foto_dos_arquivos_reais()
        telas = self._tudo_que_se_toca()
        self.assertGreater(len(telas), 6)
        self.assertEqual(_foto_do_banco(), banco)
        self.assertEqual(_foto_dos_arquivos_reais(), arquivos)  # Nem config.json, nem perfis, nem o banco ou o log de verdade
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(self.ambiente.sessoes_whatsapp, [])

    def test_o_modulo_so_usa_funcoes_de_leitura_do_banco(self):
        with open(os.path.join(PASTA, "modules", "celular_empresas.py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        usados = {no.attr for no in ast.walk(arvore) if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name) and no.value.id == "cand_db"}
        self.assertEqual(usados, {"empresas", "candidaturas_da_empresa", "dominio_do_link", "PREFIXO_LINK", "PREFIXO_PRESENCIAL"})

    def test_leitura_que_falha_vira_aviso_sem_o_texto_do_erro_e_a_busca_continua(self):
        self.candidatura(LOJA)
        erro = sqlite3.OperationalError("database is locked: C:\\Pasta\\Exemplo\\banco.db")
        with mock.patch.object(cand_db, "empresas", side_effect=erro):
            tela = self.agir("lista", {"p": "30"}, {"busca": "boa"})
        aviso = next(b for b in tela["blocos"] if b["t"] == "aviso")
        self.assertFalse(aviso["ok"])
        self.assertIn("Não consegui ler as empresas agora (OperationalError)", aviso["texto"])
        self.assertEqual((_campo(tela)["valor"], _periodos(tela)), ("boa", ["Tudo", "✔ Últimos 30 dias", "Últimos 90 dias"]))  # A busca e o filtro continuam na tela
        self.assertIn(("🔎 Procurar", "lista", {"p": "30"}), _botoes(tela))
        for vazado in ("locked", "Exemplo", "banco.db"):
            self.assertNotIn(vazado, _tudo(tela))
        item = self.da_empresa(LOJA)
        with mock.patch.object(cand_db, "candidaturas_da_empresa", side_effect=erro):
            detalhe = self.tocar(item)
        self.assertIn("Não consegui ler o histórico agora (OperationalError)", _texto(detalhe))
        self.assertIn("← Empresas", [b[0] for b in _botoes(detalhe)])
        self.assertNotIn("locked", _tudo(detalhe))
        with mock.patch.object(cand_db, "empresas", side_effect=erro):  # O banco cai entre a lista e o toque na empresa
            self.assertIn("Não consegui ler o histórico agora", _texto(self.tocar(item)))

    def test_todas_as_telas_cabem_nos_limites_do_motor(self):
        for numero in range(60):
            self.candidatura(f"Empresa {numero:02d}", "Vaga " * 300, f"rh{numero}@example.com", dias=numero)
        for tela in self._tudo_que_se_toca():
            self.assertLessEqual(len(celular.validar(tela)["blocos"]), celular.MAX_BLOCOS)


class TestIdentidade(Base):
    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(empresas_celular.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual((empresas_celular.ID, empresas_celular.TITULO), ("empresas", "🏢 Empresas"))
        self.assertGreaterEqual(len(empresas_celular.RESUMO), 25)
        self.assertEqual([f.ID for f in celular.funcoes()], ["empresas"])  # Pelo motor, com a lista trocada pela do teste

    def test_nao_repete_id_nem_emoji_de_outra_funcao_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_empresas")))), mock.patch.dict(celular._cache, {"modulos": None}):
            todas = celular.funcoes()
            outras = [f for f in todas if f.ID != empresas_celular.ID]  # Ignora a própria (depois da junção ela também está na lista)
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertEqual([f.ID for f in todas].count("empresas"), 1)
            self.assertNotIn(empresas_celular.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_do_celular_acha_a_funcao_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_empresas")))), mock.patch.dict(celular._cache, {"modulos": None}):
            for palavra in PALAVRAS_DA_LUPA:
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")
                self.assertIn(("🏢 Empresas", "empresas"), [(i["rotulo"], i.get("funcao")) for i in lista["itens"]], palavra)

    def test_os_arquivos_da_funcao_nao_tem_numero_comprido_nem_versao_do_app(self):
        for caminho in (os.path.join(PASTA, "modules", "celular_empresas.py"), os.path.abspath(__file__)):
            with open(caminho, encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", fonte), caminho)  # O app proíbe número de versão fora do main_app


if __name__ == "__main__":
    unittest.main()
