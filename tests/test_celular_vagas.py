"""Celular: Vagas para revisar. A fila da janela “Revisar vagas” do PC no celular (resumo, anúncio, enviar com confirmação, depois, descartar e desfazer), com o contato
sempre escondido. Aqui o banco é o do AmbienteDeTeste, o e-mail vai para um SMTP falso e a fila do WhatsApp fica em memória: nenhum teste manda nada de verdade.
Nomes, empresas, e-mails e números são inventados."""
import ast
import importlib
import inspect
import json
import os
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.celular_telas as celular
import modules.celular_vagas as celular_vagas
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.pausa_geral as pausa_geral
import modules.profile_manager as profile_mgr
import modules.vagas_whatsapp as vagas
from modules.utils import FORMATO_DATA_LOG

ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DDD, FINAL = "61", "4837"
NUMERO = f"{DDD}90000{FINAL}"  # Como a vaga guarda: só dígitos. Montados aqui: um número comprido escrito direto no arquivo confunde a faxina de privacidade
NUMERO_FORMATADO = f"({DDD}) 90000-{FINAL}"
SEM_DDD = f"90000-{FINAL}"
ESPACADO = f"9 0000 {FINAL}"
OUTRO_NUMERO = f"({DDD}) 90000-1111"
EMAIL_RH = "ana.rh@lojaboa.test"
OUTRO_EMAIL = "gerente@lojaboa.test"
PALAVRAS_DA_LUPA = ("vagas", "revisar", "vagas para revisar", "curriculo", "aprovar", "enviar", "descartar", "depois", "anuncio", "confirmacao", "resumo")


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados)."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _itens(tela):
    return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _avisos(tela):
    return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]


def _tudo(tela):
    """A tela inteira como a página recebe, para conferir que um contato não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _devagar(original):
    """A mesma função, 0,3 s mais lenta: dá tempo de o segundo toque chegar enquanto o primeiro ainda está passando pela conferência."""
    def com_atraso(*args, **kwargs):
        time.sleep(0.3)
        return original(*args, **kwargs)
    return com_atraso


def _em_dois_fios(toque):
    """Dois toques ao mesmo tempo (a página não trava o botão enquanto o PC responde). Devolve as duas respostas, ou o erro de quem falhou."""
    respostas = []

    def tocar():
        try:
            respostas.append(toque())
        except Exception as erro:
            respostas.append(erro)
    fios = [threading.Thread(target=tocar) for _ in range(2)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    return respostas


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp = SmtpFalso()
        for p in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),  # Nada de e-mail de verdade
                  mock.patch.object(celular, "ADAPTADORES", ("celular_vagas",)), mock.patch.dict(celular._cache, {"modulos": None})):  # Só esta função na lista do celular
            p.start()
            self.addCleanup(p.stop)

    def agir(self, acao="abrir", dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere nome da ação, tamanho dos dados e a tela devolvida)."""
        return celular.agir("vagas", acao, dados or {}, campos or {})

    def tocar(self, tela, parte, id_=None):
        """Toca no botão da tela cujo rótulo tem `parte` (e, se for o caso, que é da vaga `id_`)."""
        _, acao, dados = next(b for b in _botoes(tela) if parte in b[0] and (id_ is None or b[2].get("id") == id_))
        return self.agir(acao, dados)

    def vaga(self, **campos):
        padrao = dict(cargo="Técnico de Suporte de TI", empresa="Loja Boa", email=EMAIL_RH, texto="Vaga de suporte de TI na Loja Boa. Enviar currículo.", categoria="TI",
                      compatibilidade=82, decisao=vagas.AGUARDANDO, motivo="Nota perto do mínimo: confira antes de enviar", prioridade=50)
        return cand_db.registrar_vaga_recebida(**{**padrao, **campos})

    def estado(self, vaga_id):
        return cand_db.obter_vaga_recebida(vaga_id)["decisao"]

    def nada_saiu(self, *candidaturas_do_teste):
        """Esta função só agenda: nenhum e-mail, nenhuma mensagem na fila do WhatsApp e nenhuma candidatura nova (só as que o próprio teste criou)."""
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(sorted(c["id"] for c in cand_db.listar()), sorted(candidaturas_do_teste))


class TestLista(Base):
    def test_sem_vaga_nenhuma(self):
        tela = self.agir()
        self.assertEqual(tela["titulo"], celular_vagas.TITULO)
        self.assertIn("Nenhuma vaga esperando você 🎉", _texto(tela))
        self.assertEqual([b[0] for b in _botoes(tela)], ["🔄 Atualizar"])
        self.assertEqual(_avisos(tela), [])

    def test_lista_na_ordem_do_pc_com_o_resumo_de_cada_vaga(self):
        config_mgr._current_config.update(minha_regiao="Taguatinga")
        amanha = (date.today() + timedelta(days=1)).isoformat()
        fraca = self.vaga(cargo="Auxiliar de Escritório", empresa="Casa Azul", categoria="Administrativo", compatibilidade=61, prioridade=10)
        forte = self.vaga(cargo="Analista de Suporte", empresa="Loja Boa", compatibilidade=88, prioridade=90, local="Ceilândia", prazo=amanha,
                          condicoes=condicoes_vaga.em_json({"salario": "R$ 2.500,00"}), duvida="parece com a vaga 'Analista de Suporte' recebida em 2026-12-01")
        media = self.vaga(cargo="Estagiário de TI", empresa="Casa Verde", email="", whatsapp=NUMERO, decisao=vagas.VIA_WHATSAPP, compatibilidade=None, prioridade=50,
                          motivo="Só tem WhatsApp")
        tela = self.agir()
        itens = _itens(tela)
        self.assertEqual([i["dados"]["id"] for i in itens], [forte, media, fraca])
        self.assertEqual([i["dados"]["id"] for i in itens], [v["id"] for v in vagas.vagas_para_revisar()])  # A mesma ordem da janela do PC
        self.assertEqual({i["acao"] for i in itens}, {"ver"})
        self.assertEqual([i["rotulo"] for i in itens], ["Analista de Suporte — Loja Boa", "Estagiário de TI — Casa Verde", "Auxiliar de Escritório — Casa Azul"])
        self.assertEqual(itens[0]["detalhe"], "Tipo: TI · Nota: 88 · Salário: R$ 2.500,00 · Prazo: Vence amanhã · Deslocamento: Perto (cerca de 40 min)"
                                              " — parece com a vaga 'Analista de Suporte' recebida em 2026-12-01")  # A dúvida vale mais que o motivo
        self.assertEqual(itens[1]["detalhe"], "Tipo: TI · Nota: — · Salário: Não informado · Prazo: — · Deslocamento: — — Só tem WhatsApp")
        self.assertEqual(itens[2]["detalhe"], "Tipo: Administrativo · Nota: 61 · Salário: Não informado · Prazo: — · Deslocamento: — — Nota perto do mínimo: confira antes de enviar")
        self.assertIn("3 vaga(s) esperando o seu sim.", _texto(tela))
        for contato in (EMAIL_RH, NUMERO, NUMERO_FORMATADO, SEM_DDD):  # A lista não mostra contato nenhum
            self.assertNotIn(contato, _tudo(tela))

    def test_so_aparece_o_que_espera_o_seu_sim(self):
        na_fila = self.vaga(cargo="Na fila")
        limite = self.vaga(cargo="Passou do limite", decisao=vagas.LIMITE, prioridade=40)
        so_whatsapp = self.vaga(cargo="Só WhatsApp", decisao=vagas.VIA_WHATSAPP, email="", whatsapp=NUMERO, prioridade=30)
        candidatura = cand_db.registrar_candidatura("rh@lojaboa.test", vaga="Já enviada")
        for decisao in (vagas.ENVIADA, vagas.AGENDADA, vagas.CANCELADA, vagas.DUPLICADA, vagas.SEM_CONTATO, vagas.ERRO):
            self.vaga(cargo=f"Fora: {decisao}", decisao=decisao)
        self.vaga(cargo="Já virou candidatura", candidatura_id=candidatura)
        self.vaga(cargo="Sem contato nenhum", email="", whatsapp="")
        adiada = self.vaga(cargo="Ficou para depois")
        vagas.adiar_revisao(adiada)
        tela = self.agir()
        self.assertEqual([i["dados"]["id"] for i in _itens(tela)], [na_fila, limite, so_whatsapp])
        self.assertIn("3 vaga(s) esperando o seu sim.", _texto(tela))

    def test_no_maximo_12_na_tela_diz_quantas_faltam_e_cabe_no_motor(self):
        for i in range(30):
            self.vaga(cargo=f"Vaga {i}", prioridade=i)
        tela = self.agir()
        itens = _itens(tela)
        self.assertEqual(len(itens), celular_vagas.MAX_NA_TELA)
        self.assertEqual(len(itens), 12)
        self.assertEqual([i["rotulo"] for i in itens[:2]], ["Vaga 29 — Loja Boa", "Vaga 28 — Loja Boa"])  # As mais importantes primeiro
        self.assertIn("30 vaga(s) esperando o seu sim.", _texto(tela))
        self.assertIn("E mais 18: resolva estas e toque em 🔄 Atualizar.", _texto(tela))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        celular.validar(celular_vagas.abrir())

    def test_pausa_geral_avisa_no_topo_na_confirmacao_e_depois_de_aprovar(self):
        vaga_id = self.vaga()
        self.assertNotIn("pausa geral", _texto(self.agir()))
        fim = datetime.now() + timedelta(hours=3)
        cand_db.meta_salvar(pausa_geral.CHAVE, fim.strftime(FORMATO_DATA_LOG))
        esperado = f"A pausa geral está ligada até {fim:%d/%m às %H:%M}: o que você aprovar fica na agenda e só sai depois dela."
        lista = self.agir()
        self.assertEqual(_avisos(lista), [(esperado, False)])
        self.assertEqual(lista["blocos"][0]["texto"], esperado)  # No topo
        confirmar = self.agir("enviar", {"id": vaga_id})
        self.assertEqual(_avisos(confirmar), [(esperado, False)])
        depois = self.tocar(confirmar, "Sim, enviar")
        self.assertIn((esperado, False), _avisos(depois))
        self.assertEqual(self.estado(vaga_id), vagas.AGENDADA)  # A pausa segura o envio na agenda do PC: aqui só se agenda
        self.nada_saiu()


class TestAbrirEAnuncio(Base):
    def test_abrir_mostra_o_resumo_o_contato_escondido_e_os_botoes(self):
        config_mgr._current_config.update(minha_regiao="Taguatinga")
        amanha = (date.today() + timedelta(days=1)).isoformat()
        vaga_id = self.vaga(local="Ceilândia", prazo=amanha, condicoes=condicoes_vaga.em_json({"salario": "R$ 2.500,00"}), duvida="o e-mail parece ter erro de digitação")
        tela = self.agir("ver", {"id": vaga_id})
        self.assertEqual(tela["titulo"], celular_vagas.TITULO)
        self.assertEqual(next(b["texto"] for b in tela["blocos"] if b["t"] == "secao"), "Técnico de Suporte de TI — Loja Boa")
        self.assertIn("Empresa: Loja Boa\nContato: a***@lojaboa.test\nTipo: TI\nNota: 82\nSalário: R$ 2.500,00\nPrazo: Vence amanhã\nDeslocamento: Perto (cerca de 40 min)\n"
                      "Por que está aqui: o e-mail parece ter erro de digitação", _texto(tela))
        self.assertEqual([b[:2] for b in _botoes(tela)], [("← Vagas para revisar", "abrir"), ("📄 Ver anúncio", "anuncio"), ("✔ Enviar o currículo", "enviar"), ("⏳ Depois", "depois"),
                                                         ("✘ Descartar", "descartar")])
        self.assertTrue(all(b[2] in ({}, {"id": vaga_id}) for b in _botoes(tela)))
        self.assertFalse(tela["manter"])
        self.assertNotIn("Conferência", _texto(tela))  # Currículo, perfil e e-mail em ordem: nada a avisar
        self.assertNotIn(EMAIL_RH, _tudo(tela))

    def test_vaga_so_com_whatsapp_mostra_o_numero_escondido_e_so_vai_para_a_agenda(self):
        vaga_id = self.vaga(email="", whatsapp=NUMERO, decisao=vagas.VIA_WHATSAPP, texto=f"Vaga de suporte. Chame no zap {NUMERO_FORMATADO}")
        detalhe = self.agir("ver", {"id": vaga_id})
        self.assertIn(f"Contato: WhatsApp final {FINAL}", _texto(detalhe))
        confirmar = self.tocar(detalhe, "Enviar o currículo")
        self.assertIn(f"Para: WhatsApp final {FINAL} (pelo WhatsApp)", _texto(confirmar))
        agendada = self.tocar(confirmar, "Sim, enviar")
        for tela in (self.agir(), detalhe, confirmar, agendada, self.agir("anuncio", {"id": vaga_id})):
            for contato in (NUMERO, NUMERO_FORMATADO, SEM_DDD):
                self.assertNotIn(contato, _tudo(tela))
        self.assertEqual(self.estado(vaga_id), vagas.AGENDADA)
        self.nada_saiu()  # Quem manda, no horário e dentro dos limites, é a agenda do PC

    def test_conferencia_do_pc_avisa_do_curriculo_que_falta_e_nao_mostra_e_mail_inteiro(self):
        vaga_id = self.vaga()
        profile_mgr._current_profiles["Teste"]["curriculo_path"] = os.path.join(self.ambiente.pasta.name, "nao_existe.pdf")
        self.assertIn("Conferência: o currículo não foi encontrado", _texto(self.agir("ver", {"id": vaga_id})))
        email_mgr._blocked_emails_list.append("@lojaboa.test")
        tela = self.agir("ver", {"id": vaga_id})
        self.assertIn("Conferência: o currículo não foi encontrado; [e-mail] está na lista de bloqueio", _texto(tela))
        self.assertNotIn(EMAIL_RH, _tudo(tela))

    def test_conferencia_de_numero_invalido_nao_mostra_o_numero(self):
        invalido = f"9{'0' * 4}{FINAL}"  # Sem DDD: a conferência do PC diz que o número é inválido e cita o número
        vaga_id = self.vaga(email="", whatsapp=invalido, decisao=vagas.VIA_WHATSAPP)
        tela = self.agir("ver", {"id": vaga_id})
        self.assertIn("Conferência: número de WhatsApp inválido: '[telefone]'", _texto(tela))
        self.assertNotIn(invalido, _tudo(tela))

    def test_se_a_conferencia_falhar_a_vaga_abre_do_mesmo_jeito_com_um_aviso(self):
        vaga_id = self.vaga()
        with mock.patch.object(celular_vagas.checklist, "conferir", side_effect=RuntimeError("falhou")):
            tela = self.agir("ver", {"id": vaga_id})
        self.assertIn("Conferência: não consegui conferir o perfil e o currículo agora: confira no PC antes de aprovar", _texto(tela))
        self.assertIn("✔ Enviar o currículo", [b[0] for b in _botoes(tela)])
        self.assertNotIn("falhou", _tudo(tela))

    def test_anuncio_sem_contato_em_qualquer_formato(self):
        texto = (f"Vaga de suporte.\nCurrículo para {EMAIL_RH} ou {OUTRO_EMAIL.upper()}.\nZap: {NUMERO_FORMATADO} ou {SEM_DDD} ou {ESPACADO} ou {NUMERO}.\n"
                 f"Outro contato: {OUTRO_NUMERO}.\nSalário R$ 2.500,00.")
        vaga_id = self.vaga(email=EMAIL_RH, whatsapp=NUMERO, texto=texto)
        tela = self.agir("anuncio", {"id": vaga_id})
        for contato in (EMAIL_RH, OUTRO_EMAIL, OUTRO_EMAIL.upper(), NUMERO_FORMATADO, SEM_DDD, ESPACADO, NUMERO, OUTRO_NUMERO, FINAL):
            self.assertNotIn(contato, _tudo(tela))
        anuncio = next(b["texto"] for b in tela["blocos"] if b["t"] == "texto" and "Vaga de suporte" in b["texto"])
        self.assertEqual(anuncio, "Vaga de suporte.\nCurrículo para [e-mail] ou [e-mail].\nZap: [telefone] ou [telefone] ou [telefone] ou [telefone].\nOutro contato: [telefone].\n"
                                  "Salário R$ 2.500,00.\n(telefone e e-mail escondidos: veja no PC)")
        self.assertTrue(tela["manter"])  # O anúncio aparece logo abaixo do botão que você tocou
        self.assertEqual([b["t"] for b in tela["blocos"]].count("secao"), 2)  # O título da vaga e “Anúncio”
        self.assertIn(("✔ Enviar o currículo", "enviar"), [b[:2] for b in _botoes(tela)])

    def test_anuncio_longo_vem_cortado_e_o_contato_na_beira_do_corte_nao_aparece_pela_metade(self):
        texto = "a" * (celular_vagas.MAX_ANUNCIO - 14) + f" {EMAIL_RH} " + "z" * 500  # O e-mail começa 13 letras antes do corte
        tela = self.agir("anuncio", {"id": self.vaga(texto=texto)})
        anuncio = next(b["texto"] for b in tela["blocos"] if b["t"] == "texto" and b["texto"].startswith("aaaa"))
        self.assertIn("…\n(anúncio cortado: leia inteiro no PC)", anuncio)
        self.assertIn("[e-mail]", anuncio)
        self.assertNotIn("ana.rh", _tudo(tela))
        self.assertNotIn("rh@loja", _tudo(tela))  # (o “a***@lojaboa.test” do contato da vaga, escondido, tem “@loja” mesmo assim)
        self.assertLessEqual(len(anuncio), celular_vagas.MAX_ANUNCIO + 120)
        self.assertNotIn("z" * 100, anuncio)

    def test_anuncio_curto_nao_diz_que_foi_cortado_e_linhas_em_branco_demais_viram_uma(self):
        vaga_id = self.vaga(texto="Primeira linha.\n\n\n\n\nSegunda linha.")
        anuncio = _texto(self.agir("anuncio", {"id": vaga_id}))
        self.assertIn("Primeira linha.\n\nSegunda linha.", anuncio)
        self.assertNotIn("cortado", anuncio)
        self.assertNotIn("escondidos", anuncio)

    def test_anuncio_vazio_e_vaga_sem_whatsapp_nao_estragam_o_texto(self):
        self.assertIn("(o app não guardou o texto desta vaga)", _texto(self.agir("anuncio", {"id": self.vaga(texto="")})))
        texto = "Vaga de suporte na Loja Boa, 3 anos de experiência. Salário a combinar."
        self.assertIn(texto, _texto(self.agir("anuncio", {"id": self.vaga(texto=texto)})))  # Sem número da vaga para esconder, nada vira [telefone]
        self.assertEqual(celular_vagas._sem_contato("abc 123 4567", {"whatsapp": ""}), "abc 123 4567")
        self.assertEqual(celular_vagas._sem_contato("abc 123 4567", {"whatsapp": None}), "abc 123 4567")

    def test_texto_hostil_nao_quebra_nem_mostra_contato_nem_passa_dos_limites(self):
        hostil = f"<script>alert(1)</script> {EMAIL_RH} " * 400
        vaga_id = self.vaga(cargo=hostil, empresa=hostil, categoria=hostil, motivo=hostil, duvida=hostil, texto=hostil)
        telas = [self.agir(), *[self.agir(acao, {"id": vaga_id}) for acao in ("ver", "anuncio", "enviar")]]
        for tela in telas:
            self.assertNotIn(EMAIL_RH, _tudo(tela))
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
            self.assertTrue({b["t"] for b in tela["blocos"]} <= {"texto", "secao", "aviso", "botao", "opcoes"})  # Nunca HTML, link nem campo vindos do anúncio
            for b in tela["blocos"]:
                if "texto" in b:
                    self.assertLessEqual(len(b["texto"]), celular.MAX_TEXTO)
        item, = _itens(telas[0])
        self.assertLessEqual(len(item["rotulo"]), 101)
        self.assertLessEqual(len(item["detalhe"]), 300)
        self.assertIn("<script>", _texto(telas[2]))  # Aparece como texto, e só como texto


class TestEnviar(Base):
    def test_primeiro_toque_so_confere_e_o_segundo_agenda_uma_vez(self):
        vaga_id, outra = self.vaga(prioridade=90), self.vaga(cargo="Auxiliar de Escritório", empresa="Casa Azul", prioridade=10)
        with mock.patch.object(vagas, "aprovar_em_lote", wraps=vagas.aprovar_em_lote) as espiao:
            confirmar = self.tocar(self.agir("ver", {"id": vaga_id}), "Enviar o currículo")  # 1º toque
            espiao.assert_not_called()
            self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)
            texto = _texto(confirmar)
            for esperado in ("Confirme o envio do currículo", "Nada foi enviado ainda: só o toque em “Sim, enviar o currículo” aprova.", "Vaga: Técnico de Suporte de TI",
                             "Empresa: Loja Boa", "Para: a***@lojaboa.test (por e-mail)", "só sai no horário permitido, respeitando os limites do dia e a pausa geral"):
                self.assertIn(esperado, texto)
            self.assertNotIn(EMAIL_RH, _tudo(confirmar))
            self.assertEqual([b[:2] for b in _botoes(confirmar)], [("✔ Sim, enviar o currículo", "confirmar"), ("← Voltar à vaga", "ver"), ("✘ Cancelar", "abrir")])
            final = self.tocar(confirmar, "Sim, enviar")  # 2º toque
            espiao.assert_called_once_with([vaga_id])
        self.assertEqual(self.estado(vaga_id), vagas.AGENDADA)
        self.assertEqual(self.estado(outra), vagas.AGUARDANDO)  # Só a vaga conferida
        self.assertEqual(_avisos(final), [("✔ Agendada: Técnico de Suporte de TI — Loja Boa. O currículo sai no horário permitido, respeitando os limites do dia. "
                                           "Foi sem querer? Toque em ↩ Desfazer.", True)])
        self.assertEqual([i["dados"]["id"] for i in _itens(final)], [outra])  # A vaga some da lista e a outra continua
        self.assertIn("1 vaga(s) esperando o seu sim.", _texto(final))
        self.assertEqual([b[:2] for b in _botoes(final)][0], ("↩ Desfazer", "desfazer"))
        self.nada_saiu()

    def test_voltar_e_cancelar_nao_aprovam(self):
        vaga_id = self.vaga()
        confirmar = self.agir("enviar", {"id": vaga_id})
        with mock.patch.object(vagas, "aprovar_em_lote") as falso:
            voltou = self.tocar(confirmar, "Voltar")
            cancelou = self.tocar(confirmar, "Cancelar")
            falso.assert_not_called()
        self.assertIn("✔ Enviar o currículo", [b[0] for b in _botoes(voltou)])
        self.assertEqual([i["dados"]["id"] for i in _itens(cancelou)], [vaga_id])
        self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)

    def test_toque_duplo_no_sim_agenda_uma_vez_so_e_continua_dando_para_desfazer(self):
        vaga_id = self.vaga()
        confirmar = self.agir("enviar", {"id": vaga_id})
        with mock.patch.object(vagas, "aprovar_em_lote", wraps=vagas.aprovar_em_lote) as espiao:
            primeira = self.tocar(confirmar, "Sim, enviar")
            segunda = self.tocar(confirmar, "Sim, enviar")  # O toque duplo da página
            self.assertEqual(espiao.call_count, 1)
        self.assertIn("✔ Agendada:", _avisos(primeira)[0][0])
        self.assertEqual(_avisos(segunda), [("✔ Técnico de Suporte de TI — Loja Boa já está na agenda: o currículo sai no horário permitido. Não aprovei de novo.", True)])
        self.assertIn("↩ Desfazer", [b[0] for b in _botoes(segunda)])  # Quem ficou com a tela da segunda resposta não perde o desfazer
        self.assertEqual(self.estado(vaga_id), vagas.AGENDADA)
        self.nada_saiu()

    def test_dois_toques_ao_mesmo_tempo_no_sim_chamam_a_aprovacao_uma_vez(self):
        vaga_id = self.vaga()
        _, acao, dados = next(b for b in _botoes(self.agir("enviar", {"id": vaga_id})) if "Sim, enviar" in b[0])
        with mock.patch.object(vagas, "aprovar_em_lote", side_effect=_devagar(vagas.aprovar_em_lote)) as lento:
            respostas = _em_dois_fios(lambda: self.agir(acao, dados))
            self.assertEqual(lento.call_count, 1)
        self.assertEqual([r for r in respostas if isinstance(r, Exception)], [])
        avisos = [_avisos(r)[0][0] for r in respostas]
        self.assertEqual((sum("✔ Agendada:" in a for a in avisos), sum("já está na agenda" in a for a in avisos)), (1, 1))  # Uma aprovou, a outra só viu que já estava agendada
        self.assertEqual(self.estado(vaga_id), vagas.AGENDADA)
        self.nada_saiu()

    def test_se_a_vaga_mudar_entre_a_conferencia_e_o_agendamento_nada_e_agendado(self):
        vaga_id = self.vaga()
        confirmar = self.agir("enviar", {"id": vaga_id})
        with mock.patch.object(vagas, "aprovar_em_lote", return_value=0) as falso:
            tela = self.tocar(confirmar, "Sim, enviar")
            falso.assert_called_once_with([vaga_id])
        self.assertEqual(_avisos(tela), [("Não consegui agendar essa vaga (ela mudou agora há pouco): nada foi enviado.", False)])
        self.assertNotIn("↩ Desfazer", [b[0] for b in _botoes(tela)])
        self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)

    def test_vaga_tratada_no_pc_entre_os_dois_toques_nao_e_aprovada(self):
        candidatura = cand_db.registrar_candidatura("rh@lojaboa.test", vaga="Já enviada")
        for mudanca in ({"decisao": vagas.CANCELADA}, {"decisao": vagas.ENVIADA}, {"decisao": vagas.ENVIANDO_WHATSAPP}, {"candidatura_id": candidatura}):
            vaga_id = self.vaga()
            confirmar = self.agir("enviar", {"id": vaga_id})
            cand_db.atualizar_vaga_recebida(vaga_id, **mudanca)
            with mock.patch.object(vagas, "aprovar_em_lote") as falso:
                tela = self.tocar(confirmar, "Sim, enviar")
                falso.assert_not_called()
            self.assertEqual(_avisos(tela), [(celular_vagas.JA_TRATADA, False)], mudanca)
            self.assertEqual({k: cand_db.obter_vaga_recebida(vaga_id)[k] for k in mudanca}, mudanca)  # Nada foi mexido
            self.assertNotIn(vaga_id, [i["dados"]["id"] for i in _itens(tela)])
        self.nada_saiu(candidatura)

    def test_a_vaga_que_ja_estava_na_agenda_nao_e_aprovada_de_novo(self):
        vaga_id = self.vaga(decisao=vagas.AGENDADA)
        with mock.patch.object(vagas, "aprovar_em_lote") as falso:
            tela = self.agir("confirmar", {"id": vaga_id})
            falso.assert_not_called()
        self.assertIn("já está na agenda", _avisos(tela)[0][0])


class TestDepoisDescartarDesfazer(Base):
    def test_depois_esconde_a_vaga_por_um_dia_e_nao_muda_o_estado(self):
        vaga_id, outra = self.vaga(prioridade=90), self.vaga(cargo="Outra vaga", prioridade=10)
        with mock.patch.object(vagas, "adiar_revisao", wraps=vagas.adiar_revisao) as espiao:
            tela = self.tocar(self.agir("ver", {"id": vaga_id}), "Depois")
            espiao.assert_called_once_with(vaga_id)
        self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)
        self.assertEqual([i["dados"]["id"] for i in _itens(tela)], [outra])
        self.assertEqual(_avisos(tela), [("⏳ Fica para depois: Técnico de Suporte de TI — Loja Boa. Ela volta para esta lista amanhã.", True)])
        self.assertEqual([v["id"] for v in vagas.vagas_para_revisar(datetime.now() + timedelta(days=2))], [vaga_id, outra])  # No dia seguinte ela volta
        self.nada_saiu()

    def test_descartar_tira_da_lista_cancela_o_envio_e_nao_manda_nada(self):
        vaga_id, outra = self.vaga(prioridade=90), self.vaga(cargo="Outra vaga", prioridade=10)
        with mock.patch.object(vagas, "cancelar_envio", wraps=vagas.cancelar_envio) as espiao:
            tela = self.tocar(self.agir("ver", {"id": vaga_id}), "Descartar")
            espiao.assert_called_once_with(vaga_id)
        self.assertEqual(self.estado(vaga_id), vagas.CANCELADA)
        self.assertEqual(self.estado(outra), vagas.AGUARDANDO)
        self.assertEqual(_avisos(tela), [("🗑 Descartada: o currículo não vai para Técnico de Suporte de TI — Loja Boa.", True)])
        self.assertEqual([i["dados"]["id"] for i in _itens(tela)], [outra])
        self.assertIn("1 vaga(s) esperando o seu sim.", _texto(tela))
        self.nada_saiu()

    def test_descartar_duas_vezes_ou_o_que_ja_foi_tratado_nao_mexe_em_nada(self):
        vaga_id = self.vaga()
        descartar = ("descartar", {"id": vaga_id})
        with mock.patch.object(vagas, "cancelar_envio", wraps=vagas.cancelar_envio) as espiao:
            self.agir(*descartar)
            segunda = self.agir(*descartar)  # O toque duplo
            self.assertEqual(espiao.call_count, 1)
        self.assertEqual(_avisos(segunda), [(celular_vagas.JA_TRATADA, False)])
        candidatura = cand_db.registrar_candidatura("rh@lojaboa.test", vaga="Já enviada")
        enviada = self.vaga(decisao=vagas.ENVIADA, motivo="Enviada pelo app.", candidatura_id=candidatura)
        agendada = self.vaga(decisao=vagas.AGENDADA, motivo="Agendada: aprovada por você.")
        with mock.patch.object(vagas, "cancelar_envio") as falso, mock.patch.object(vagas, "adiar_revisao") as adiar:
            for id_ in (enviada, agendada):
                for acao in ("descartar", "depois"):
                    self.assertEqual(_avisos(self.agir(acao, {"id": id_})), [(celular_vagas.JA_TRATADA, False)], (id_, acao))
            falso.assert_not_called()
            adiar.assert_not_called()
        self.assertEqual((self.estado(enviada), self.estado(agendada)), (vagas.ENVIADA, vagas.AGENDADA))  # Descartar não apaga o registro de que saiu

    def test_dois_toques_ao_mesmo_tempo_em_descartar_cancelam_uma_vez(self):
        vaga_id = self.vaga()
        with mock.patch.object(vagas, "cancelar_envio", side_effect=_devagar(vagas.cancelar_envio)) as lento:
            respostas = _em_dois_fios(lambda: self.agir("descartar", {"id": vaga_id}))
            self.assertEqual(lento.call_count, 1)
        self.assertEqual([r for r in respostas if isinstance(r, Exception)], [])
        self.assertEqual(self.estado(vaga_id), vagas.CANCELADA)

    def test_desfazer_cancela_o_envio_de_quem_ainda_esta_na_agenda(self):
        vaga_id = self.vaga()
        agendada = self.tocar(self.agir("enviar", {"id": vaga_id}), "Sim, enviar")
        with mock.patch.object(vagas, "cancelar_envio", wraps=vagas.cancelar_envio) as espiao:
            desfeita = self.tocar(agendada, "Desfazer")
            espiao.assert_called_once_with(vaga_id)
        self.assertEqual(self.estado(vaga_id), vagas.CANCELADA)
        self.assertEqual(_avisos(desfeita), [("↩ Desfeito: o currículo não vai para Técnico de Suporte de TI — Loja Boa. A vaga ficou como “Cancelada” e não volta para esta lista.", True)])
        self.assertNotIn("↩ Desfazer", [b[0] for b in _botoes(desfeita)])
        with mock.patch.object(vagas, "cancelar_envio") as falso:  # Tocar de novo no botão velho não faz nada
            de_novo = self.agir("desfazer", {"id": vaga_id})
            falso.assert_not_called()
        self.assertIn("Não mexi em nada", _avisos(de_novo)[0][0])
        self.nada_saiu()

    def test_desfazer_depois_que_a_vaga_ja_saiu_ou_mudou_nao_mexe_em_nada(self):
        for decisao in (vagas.ENVIADA, vagas.ENVIANDO_WHATSAPP, vagas.ERRO, vagas.CANCELADA, vagas.AGUARDANDO):
            vaga_id = self.vaga()
            agendada = self.tocar(self.agir("enviar", {"id": vaga_id}), "Sim, enviar")
            cand_db.atualizar_vaga_recebida(vaga_id, decisao=decisao, motivo="a agenda do PC mexeu")  # Entre os toques, a agenda do PC soltou a vaga
            with mock.patch.object(vagas, "cancelar_envio") as falso:
                tela = self.tocar(agendada, "Desfazer")
                falso.assert_not_called()
            self.assertEqual(_avisos(tela), [(f"Não mexi em nada: essa vaga já não está na agenda (agora está como “{decisao}”). Se o currículo já saiu, veja em Candidaturas.", False)])
            self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["motivo"], "a agenda do PC mexeu")
            self.assertEqual(self.estado(vaga_id), decisao)

    def test_sem_agendar_antes_nao_ha_o_que_desfazer(self):
        vaga_id = self.vaga()
        with mock.patch.object(vagas, "cancelar_envio") as falso:
            tela = self.agir("desfazer", {"id": vaga_id})  # Uma vaga que ainda espera o seu sim não é “desfeita”
            falso.assert_not_called()
        self.assertIn("Não mexi em nada", _avisos(tela)[0][0])
        self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)

    def test_o_botao_desfazer_so_aparece_se_a_vaga_ainda_esta_na_agenda(self):
        vaga_id = self.vaga()
        real = vagas.aprovar_em_lote

        def aprova_e_a_agenda_ja_solta(ids):  # A agenda do PC soltou a vaga logo depois de ela ser agendada
            aprovadas = real(ids)
            cand_db.atualizar_vaga_recebida(ids[0], decisao=vagas.ENVIADA)
            return aprovadas
        with mock.patch.object(vagas, "aprovar_em_lote", side_effect=aprova_e_a_agenda_ja_solta):
            tela = self.tocar(self.agir("enviar", {"id": vaga_id}), "Sim, enviar")
        self.assertIn("✔ Agendada:", _avisos(tela)[0][0])
        self.assertNotIn("↩ Desfazer", [b[0] for b in _botoes(tela)])


class TestSeguranca(Base):
    ACOES = ("ver", "anuncio", "enviar", "confirmar", "depois", "descartar", "desfazer")

    def test_vaga_que_nao_existe_mais_vira_aviso_em_portugues_e_nada_muda(self):
        with mock.patch.object(vagas, "aprovar_em_lote") as aprovar, mock.patch.object(vagas, "cancelar_envio") as cancelar, \
                mock.patch.object(vagas, "adiar_revisao") as adiar:
            for acao in self.ACOES:
                tela = self.agir(acao, {"id": 987654})
                self.assertEqual(_avisos(tela), [(celular_vagas.JA_TRATADA, False)], acao)
                self.assertEqual(tela["blocos"][0]["t"], "aviso")
            for falso in (aprovar, cancelar, adiar):
                falso.assert_not_called()

    def test_vaga_que_nao_esta_mais_na_fila_nao_abre_nem_confirma(self):
        for decisao in (vagas.ENVIADA, vagas.AGENDADA, vagas.CANCELADA):
            vaga_id = self.vaga(decisao=decisao)
            for acao in ("ver", "anuncio", "enviar", "depois", "descartar", *(("confirmar",) if decisao != vagas.AGENDADA else ())):  # Confirmar o que já está na agenda tem resposta própria (o toque duplo)
                self.assertEqual(_avisos(self.agir(acao, {"id": vaga_id})), [(celular_vagas.JA_TRATADA, False)], (decisao, acao))
        self.assertEqual(vagas.vagas_para_revisar(), [])

    def test_dados_impossiveis_levantam_erro_e_nada_acontece(self):
        vaga_id = self.vaga()
        for acao in self.ACOES:
            for dados in ({}, {"id": "1"}, {"id": True}, {"id": 0}, {"id": -3}, {"id": 10 ** 10}, {"id": None}, {"id": [1]}, {"id": 1.0}):
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    self.agir(acao, dados)
        self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)
        self.nada_saiu()

    def test_acao_desconhecida_ou_a_abertura_voltam_para_a_lista_sem_mexer_em_nada(self):
        vaga_id = self.vaga()
        for acao in ("abrir", "nao_existe", "enviar_agora", "aprovar"):
            tela = self.agir(acao, {"id": vaga_id})
            self.assertEqual([i["dados"]["id"] for i in _itens(tela)], [vaga_id], acao)
        with self.assertRaises(ValueError):
            self.agir("Ação Ruim", {"id": vaga_id})  # O motor recusa nome de ação fora do formato
        self.assertEqual(self.estado(vaga_id), vagas.AGUARDANDO)

    def test_o_modulo_nao_depende_de_tela_nem_de_navegador_e_so_decide_pelas_funcoes_do_pc(self):
        with open(os.path.join(PASTA, "modules", "celular_vagas.py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        importados = {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
        self.assertEqual([i for i in importados if i.split(".")[0] in ("tkinter", "customtkinter", "selenium") or i.endswith("_gui")], [])
        usadas = {n.attr for n in ast.walk(arvore) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "vagas"}
        usadas |= {nome for nome, _ in celular_vagas._DECISOES.values()}
        permitidas = {"vagas_para_revisar", "aprovar_em_lote", "adiar_revisao", "cancelar_envio", "_perfil_envio", "_perfil_da_vaga", "AGUARDANDO", "LIMITE", "VIA_WHATSAPP", "AGENDADA", "CANCELADA"}
        self.assertEqual(usadas - permitidas, set())  # Nenhuma lógica nova de envio: quem manda é a agenda do PC


class TestAdaptador(Base):
    def test_o_adaptador_tem_o_que_o_motor_pede(self):
        self.assertEqual(celular_vagas.ID, "vagas")
        self.assertRegex(celular_vagas.ID, r"^[a-z0-9_]{1,30}$")
        self.assertRegex(celular_vagas.TITULO, r"^\W+ \w")  # Começa com um emoji
        self.assertTrue(40 < len(celular_vagas.RESUMO) < 200)
        self.assertNotIn(". ", celular_vagas.RESUMO)
        self.assertNotIn("Novo na", celular_vagas.RESUMO)
        inspect.signature(celular_vagas.abrir).bind()
        inspect.signature(celular_vagas.agir).bind("ver", {}, {})

    def test_o_id_e_o_emoji_nao_repetem_os_das_outras_funcoes_do_celular(self):
        outros = [importlib.import_module("modules." + n) for n in ADAPTADORES_REAIS if n != "celular_vagas"]  # A minha ainda pode não estar na lista
        self.assertTrue(outros)
        self.assertNotIn(celular_vagas.ID, [m.ID for m in outros])
        self.assertNotIn(celular_vagas.TITULO, [m.TITULO for m in outros])
        self.assertNotIn(celular_vagas.TITULO.split()[0], [m.TITULO.split()[0] for m in outros])

    def test_pelo_motor_do_celular_a_lupa_acha_e_a_funcao_abre(self):
        """A lista ADAPTADORES é acrescentada na junção: aqui o motor só tem esta função, como ela vai ficar na lista."""
        lista = next(b for b in celular.agir("")["blocos"] if b["t"] == "opcoes")
        item, = lista["itens"]
        self.assertEqual((item["rotulo"], item["detalhe"], item["funcao"]), (celular_vagas.TITULO, celular_vagas.RESUMO, "vagas"))
        for palavras in PALAVRAS_DA_LUPA:
            achadas = next(b for b in celular.agir("", "buscar", {}, {"busca": palavras})["blocos"] if b["t"] == "opcoes")
            self.assertIn(celular_vagas.TITULO, [i["rotulo"] for i in achadas["itens"]], palavras)
        vaga_id = self.vaga()
        tela = celular.agir(item["funcao"], item["acao"], item["dados"], {})
        self.assertEqual((tela["titulo"], [i["dados"]["id"] for i in _itens(tela)]), (celular_vagas.TITULO, [vaga_id]))

    def test_o_motor_aceita_todas_as_telas(self):
        for i in range(3):
            self.vaga(cargo=f"Vaga {i}", prioridade=i, texto=f"Anúncio {i} com {EMAIL_RH}")
        for acao, dados in (("abrir", {}), ("ver", {"id": 1}), ("anuncio", {"id": 1}), ("enviar", {"id": 1}), ("confirmar", {"id": 1}), ("desfazer", {"id": 1}), ("depois", {"id": 2}),
                            ("descartar", {"id": 3})):
            bruta = celular_vagas.agir(acao, dados, {})  # Direto do módulo, sem o motor
            self.assertEqual(celular.validar(bruta)["blocos"], bruta["blocos"], acao)  # A página não corta nem muda nada do que a função mandou


if __name__ == "__main__":
    unittest.main()
