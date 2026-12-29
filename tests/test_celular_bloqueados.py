"""E-mails bloqueados no celular: a lista da página Bloqueados do PC com os endereços escondidos, a busca, bloquear mais um (com a mesma conferência de formato do PC) e
desbloquear com o segundo toque. Tudo grava só no arquivo temporário do teste (o ambiente de teste troca os caminhos e cada teste confere isso); os endereços são inventados."""
import json
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.celular_bloqueados as bloqueados
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.profile_manager as profile_mgr
import modules.utils as utils

DOMINIO = "empresa-exemplo.com.br"
ANA, BETO, JOANA = f"ana.rh@{DOMINIO}", "beto.silva@exemplo.com.br", "joana.exemplo@example.org"
NOREPLY, NAORESPONDA = f"noreply@{DOMINIO}", f"naoresponda@{DOMINIO}"  # Os dois começam com n: ficam iguais depois de escondidos
SPAM = "@example.org"
ARQUIVOS_REAIS = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json")


def _marcas_dos_arquivos_reais():
    """Só os dados de arquivo (existe, tamanho, hora) dos nomes que uma gravação sem o ambiente de teste atingiria; o conteúdo nunca é lido."""
    marcas = {}
    for nome in ARQUIVOS_REAIS:
        try:
            estado = os.stat(nome)
            marcas[nome] = (estado.st_size, estado.st_mtime_ns)
        except OSError:
            marcas[nome] = None
    return marcas


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _botoes(tela):
    return [(b["rotulo"], b["acao"], b["dados"]) for b in _blocos(tela, "botao")]


def _itens(tela):
    return [i for b in _blocos(tela, "opcoes") for i in b["itens"]]


def _tudo(tela):
    """A tela inteira como a página recebe, para conferir que um endereço não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _avisos(tela, ok):
    return [b["texto"] for b in _blocos(tela, "aviso") if b["ok"] is ok]


class ListaFalsa:
    """O lugar da lista na página do PC: guarda o que seria escrito nela."""
    def __init__(self):
        self.itens = []

    def delete(self, *_):
        self.itens.clear()

    def insert(self, _fim, valor):
        self.itens.append(valor)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = os.path.normcase(os.path.realpath(self.ambiente.pasta.name))
        self.gravados, self.fora = [], []
        for modulo in (email_mgr, profile_mgr, config_mgr):  # Toda gravação de JSON passa por aqui e só vale dentro da pasta temporária
            guarda = mock.patch.object(modulo, "salvar_json_para_arquivo", self._guardar(modulo.salvar_json_para_arquivo))
            guarda.start()
            self.addCleanup(guarda.stop)
        refs = mock.patch.dict(email_mgr._refs, clear=True)  # Nenhuma janela de outro teste
        refs.start()
        self.addCleanup(refs.stop)
        marcas = _marcas_dos_arquivos_reais()
        self.addCleanup(lambda: self.assertEqual(_marcas_dos_arquivos_reais(), marcas, "um arquivo real foi tocado"))
        self.addCleanup(lambda: self.assertEqual(self.fora, [], "gravou fora da pasta temporária"))
        self.so_na_pasta_temporaria()
        self.lista(ANA, BETO, SPAM)

    def _dentro(self, caminho):
        pasta = os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(caminho))))
        return pasta == self.pasta or pasta.startswith(self.pasta + os.sep)

    def _guardar(self, original):
        def salvar(dados, caminho, *args, **kwargs):
            if not self._dentro(caminho):
                self.fora.append(str(caminho))
                return False  # Nunca grava fora da pasta temporária
            self.gravados.append(os.path.basename(caminho))
            return original(dados, caminho, *args, **kwargs)
        return salvar

    def so_na_pasta_temporaria(self):
        """Confere que os quatro arquivos do dono apontam para a pasta temporária do teste (cada teste que grava chama isto no começo)."""
        for modulo, nome in ((config_mgr, "CONFIG_FILE"), (profile_mgr, "PROFILES_FILE"), (email_mgr, "EMAIL_TEMPLATES_FILE"), (email_mgr, "BLOCKED_EMAILS_FILE")):
            self.assertTrue(self._dentro(getattr(modulo, nome)), f"{nome} não aponta para a pasta temporária")

    def lista(self, *entradas):
        email_mgr.get_blocked_emails()[:] = list(entradas)

    def agora(self):
        return sorted(email_mgr.get_blocked_emails())

    def agir(self, acao, dados=None, campos=None):
        return celular.validar(bloqueados.agir(acao, dados or {}, campos or {}))

    def chave(self, entrada):
        return {"h": bloqueados._chave(entrada)}

    def arquivo(self):
        if not os.path.exists(email_mgr.BLOCKED_EMAILS_FILE):
            return None
        with open(email_mgr.BLOCKED_EMAILS_FILE, encoding="utf-8") as f:
            return json.load(f)


class TestLista(Base):
    def test_sem_nada_bloqueado_diz_que_esta_vazio_e_oferece_bloquear_e_procurar(self):
        self.lista()
        tela = celular.validar(bloqueados.abrir())
        self.assertIn("Nenhum endereço bloqueado.", _textos(tela))
        self.assertEqual(_blocos(tela, "opcoes"), [])
        self.assertEqual(_botoes(tela), [("🚫 Bloquear", "bloquear", {}), ("🔎 Procurar", "lista", {})])
        self.assertEqual({c["nome"] for c in _blocos(tela, "campo")}, {"novo", "busca"})

    def test_lista_na_ordem_da_pagina_do_pc_com_o_endereco_escondido_e_o_dominio_como_esta(self):
        tela = celular.validar(bloqueados.abrir())
        self.assertEqual([i["rotulo"] for i in _itens(tela)], [SPAM, "a***@" + DOMINIO, "b***@exemplo.com.br"])  # '@' vem antes das letras, como no PC
        self.assertIn("domínio inteiro", _itens(tela)[0]["detalhe"])
        self.assertEqual([i["dados"] for i in _itens(tela)], [self.chave(SPAM), self.chave(ANA), self.chave(BETO)])
        for inteiro in (ANA, BETO, "ana.rh", "beto.silva"):
            self.assertNotIn(inteiro, _tudo(tela))

    def test_dois_enderecos_que_ficam_iguais_depois_de_escondidos_ganham_o_tamanho_para_distinguir(self):
        self.lista(NOREPLY, NAORESPONDA, ANA)
        rotulos = [i["rotulo"] for i in _itens(celular.validar(bloqueados.abrir()))]
        self.assertEqual(rotulos, ["a***@" + DOMINIO, f"n***@{DOMINIO} ({len('naoresponda')} letras antes do @)", f"n***@{DOMINIO} ({len('noreply')} letras antes do @)"])

    def test_a_busca_acha_pelo_endereco_inteiro_mas_mostra_escondido(self):
        tela = self.agir("lista", campos={"busca": "  BETO.sil "})
        self.assertEqual([i["rotulo"] for i in _itens(tela)], ["b***@exemplo.com.br"])
        self.assertIn("1 encontrado(s) de 3.", _textos(tela))
        self.assertNotIn(BETO, _tudo(tela))  # O que foi digitado volta no campo, mas o endereço inteiro não aparece
        vazia = self.agir("lista", campos={"busca": "ninguem"})
        self.assertIn("Nenhum com esse pedaço de texto.", _textos(vazia))
        self.assertEqual(_itens(vazia), [])

    def test_mostra_so_os_primeiros_e_avisa_que_ha_mais(self):
        self.lista(*[f"pessoa{n:02d}@exemplo.com.br" for n in range(bloqueados.MAX_NA_TELA + 1)])
        tela = celular.validar(bloqueados.abrir())
        self.assertEqual(len(_itens(tela)), bloqueados.MAX_NA_TELA)
        self.assertIn(f"Mostrando {bloqueados.MAX_NA_TELA} de {bloqueados.MAX_NA_TELA + 1}", _textos(tela))

    def test_lixo_no_arquivo_nao_derruba_a_tela(self):
        self.lista(ANA, None, 5, "", "   ", ["x"], "x" * 3000, "sem arroba")
        tela = celular.validar(bloqueados.abrir())
        self.assertEqual(len(_itens(tela)), 3)  # ANA e os dois textos; o que não é texto ou está vazio fica de fora
        self.assertEqual(celular.validar(bloqueados.agir("lista", {}, {"busca": "y" * 7000, "novo": "z" * 7000}))["titulo"], bloqueados.TITULO)


class TestBloquear(Base):
    def test_endereco_entra_em_minusculas_e_grava_so_na_pasta_temporaria(self):
        self.so_na_pasta_temporaria()
        tela = self.agir("bloquear", campos={"novo": f"  {JOANA.upper()} "})
        self.assertIn(JOANA, email_mgr.get_blocked_emails())
        self.assertTrue(email_mgr.esta_bloqueado(JOANA))
        self.assertEqual(self.arquivo(), sorted({ANA, BETO, SPAM, JOANA}))
        self.assertEqual(self.gravados, ["blocked_emails.json"])
        self.assertEqual(_avisos(tela, True), ["🚫 Bloqueado: j***@example.org. O app não manda mais currículo para ele."])
        self.assertEqual([c["valor"] for c in _blocos(tela, "campo") if c["nome"] == "novo"], [""])
        self.assertNotIn("joana", _tudo(tela))

    def test_dominio_inteiro_pede_o_segundo_toque_e_so_o_segundo_grava(self):
        self.so_na_pasta_temporaria()
        tela = self.agir("bloquear", campos={"novo": "@Example.COM"})
        self.assertIn("Bloquear todo o domínio @example.com?", _textos(tela))
        self.assertEqual(_botoes(tela), [("✔ Sim, bloquear o domínio", "bloquear_sim", {"d": "@example.com"}), ("✘ Não, voltar", "abrir", {})])
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))
        self.assertEqual(self.gravados, [])
        feito = self.agir("bloquear_sim", {"d": "@example.com"})
        self.assertTrue(email_mgr.esta_bloqueado("qualquer@example.com"))
        self.assertEqual(self.arquivo(), sorted([ANA, BETO, SPAM, "@example.com"]))
        self.assertIn("nenhum endereço desse domínio", _avisos(feito, True)[0])

    def test_o_formato_e_o_mesmo_da_pagina_do_pc(self):
        """A conferência do celular aceita e recusa o mesmo que o botão Adicionar da página do PC (rodado aqui de verdade, com a janela trocada por uma variável)."""
        class Variavel:
            def __init__(self, valor):
                self.valor = valor

            def get(self):
                return self.valor

            def set(self, valor):
                self.valor = valor
        curto = DOMINIO.split(".")[0]
        entradas = ["", "   ", ANA, f"  ANA@{DOMINIO.upper()}  ", f"a.b+c_d%e@{DOMINIO}", f"{ANA}\n", f"@{DOMINIO}", f"@{DOMINIO.upper()}", "@", "@x", "@.com", f"@{curto}",
                    f"ana@@{DOMINIO}", f"ana b@{DOMINIO}", f"ana@{DOMINIO}.", f"ana@{curto}", f"ana@{curto}.c", f"@{curto}.c", "sem-arroba." + DOMINIO, f"ána@{DOMINIO}",
                    f"ana@{DOMINIO}\nsegunda linha", f"ana@{DOMINIO.replace('.', '..', 1)}", f"@-{DOMINIO}"]
        for texto in entradas:
            self.lista()
            with mock.patch.dict(email_mgr._refs, {"entry_add_blocked_email_var": Variavel(texto)}), mock.patch.object(email_mgr, "messagebox"):
                email_mgr.adicionar_email_bloqueado_gui()
            pc_aceitou = bool(email_mgr.get_blocked_emails())
            self.lista()
            tela = self.agir("bloquear", campos={"novo": texto})
            celular_aceitou = bool(email_mgr.get_blocked_emails()) or "Bloquear todo o domínio" in _textos(tela)
            self.assertEqual(celular_aceitou, pc_aceitou, repr(texto))

    def test_so_o_tamanho_absurdo_e_recusado_alem_do_que_o_pc_recusa(self):
        enorme = "a" * bloqueados.MAX_ENDERECO + "@" + DOMINIO
        tela = self.agir("bloquear", campos={"novo": enorme})
        self.assertEqual(_avisos(tela, False), ["Use um e-mail (nome@empresa.com) ou um domínio (@empresa.com)."])
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))

    def test_o_que_ja_esta_bloqueado_nao_repete_nem_regrava(self):
        for texto in (ANA.upper(), SPAM, "  " + BETO):
            tela = self.agir("bloquear", campos={"novo": texto})
            self.assertEqual(len(_avisos(tela, False)), 1, texto)
            self.assertIn("já está bloqueado", _avisos(tela, False)[0])
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))
        self.assertEqual(self.gravados, [])

    def test_vazio_ou_formato_ruim_nao_grava_e_guarda_o_que_foi_digitado(self):
        for ruim in ("", "   "):
            self.assertEqual(_avisos(self.agir("bloquear", campos={"novo": ruim}), False), ["Digite um e-mail ou um domínio (ex.: @empresa.com)."])
        for ruim in ("sem-arroba." + DOMINIO, f"ana@{DOMINIO.split('.')[0]}", f"ana@@{DOMINIO}", f"ana b@{DOMINIO}", "@", "@exemplo", "x" * 400):
            tela = self.agir("bloquear", campos={"novo": ruim})
            self.assertEqual(_avisos(tela, False), ["Use um e-mail (nome@empresa.com) ou um domínio (@empresa.com)."], ruim)
            self.assertEqual([c["valor"] for c in _blocos(tela, "campo") if c["nome"] == "novo"], [ruim])
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))
        self.assertEqual(self.gravados, [])

    def test_o_segundo_toque_do_dominio_confere_de_novo_o_que_veio_do_botao(self):
        for ruim in (None, "", ANA, "@", "@x", "@" + "a" * 300 + ".com", 5, ["@exemplo.com"], "@Example.com", "@exemplo.com\n"):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                bloqueados.agir("bloquear_sim", {"d": ruim}, {})
        with self.assertRaises(ValueError):
            bloqueados.agir("bloquear_sim", {}, {})
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))
        self.assertEqual(self.gravados, [])


class TestDesbloquear(Base):
    def test_o_primeiro_toque_so_pergunta_e_nao_mexe_na_lista(self):
        tela = self.agir("desbloquear", self.chave(ANA))
        self.assertEqual(_botoes(tela), [("✔ Sim, desbloquear", "desbloquear_sim", self.chave(ANA)), ("✘ Não, voltar", "abrir", {})])
        self.assertIn("Desbloquear a***@" + DOMINIO + "?", _textos(tela))
        self.assertIn("Nada foi mudado ainda", _textos(tela))
        self.assertIn("volta a poder mandar currículo", _textos(tela))
        self.assertNotIn("ana.rh", _tudo(tela))
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))
        self.assertEqual(self.gravados, [])

    def test_o_segundo_toque_tira_so_aquele_endereco_e_grava_na_pasta_temporaria(self):
        self.so_na_pasta_temporaria()
        tela = self.agir("desbloquear_sim", self.chave(ANA))
        self.assertEqual(self.agora(), sorted([BETO, SPAM]))
        self.assertFalse(email_mgr.esta_bloqueado(ANA))
        self.assertEqual(self.arquivo(), sorted([BETO, SPAM]))
        self.assertEqual(self.gravados, ["blocked_emails.json"])
        self.assertEqual(_avisos(tela, True), ["✔ Desbloqueado: a***@" + DOMINIO + "."])
        self.assertNotIn("ana.rh", _tudo(tela))

    def test_desbloquear_um_dominio_diz_o_que_muda_e_nao_solta_os_enderecos_dele(self):
        self.lista(SPAM, JOANA)
        self.assertIn("qualquer endereço desse domínio", _textos(self.agir("desbloquear", self.chave(SPAM))))
        self.agir("desbloquear_sim", self.chave(SPAM))
        self.assertEqual(self.agora(), [JOANA])
        self.assertTrue(email_mgr.esta_bloqueado(JOANA))

    def test_endereco_que_sumiu_entre_os_dois_toques_nao_derruba_a_tela_nem_tira_outro(self):
        self.agir("desbloquear", self.chave(ANA))
        self.lista(BETO, SPAM)  # O PC já tirou o endereço
        tela = self.agir("desbloquear_sim", self.chave(ANA))
        self.assertEqual(_avisos(tela, False), [bloqueados.SUMIU])
        self.assertEqual(self.agora(), sorted([BETO, SPAM]))
        self.assertEqual(_avisos(self.agir("desbloquear", self.chave(ANA)), False), [bloqueados.SUMIU])
        self.assertEqual(self.gravados, [])

    def test_o_segundo_toque_repetido_nao_tira_outro_nem_regrava(self):
        self.agir("desbloquear_sim", self.chave(ANA))
        tela = self.agir("desbloquear_sim", self.chave(ANA))
        self.assertEqual(_avisos(tela, False), [bloqueados.SUMIU])
        self.assertEqual(self.agora(), sorted([BETO, SPAM]))
        self.assertEqual(self.gravados, ["blocked_emails.json"])

    def test_se_o_arquivo_nao_grava_o_endereco_continua_bloqueado(self):
        with mock.patch.object(email_mgr, "salvar_json_para_arquivo", return_value=False):
            tela = self.agir("desbloquear_sim", self.chave(ANA))
        self.assertEqual(_avisos(tela, False), ["Não consegui gravar o arquivo no PC: o endereço continua bloqueado."])
        self.assertTrue(email_mgr.esta_bloqueado(ANA))
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))

    def test_dado_ruim_vindo_do_celular(self):
        for ruim in (None, "", 1, True, 1.5, [], {}, "abc", "ABCDEF012345", "g" * 12, "a" * 13, "a" * 11, "../../x", ["abcdefabcdef"]):
            for acao in ("desbloquear", "desbloquear_sim"):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    bloqueados.agir(acao, {"h": ruim}, {})
        for acao, dados in (("desbloquear", {}), ("desbloquear_sim", {}), ("apagar_tudo", {}), ("", {}), ("Lista", {}), (None, {})):
            with self.assertRaises(ValueError, msg=acao):
                bloqueados.agir(acao, dados, {})
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))
        self.assertEqual(self.gravados, [])


class TestSeguranca(Base):
    def test_a_gravacao_roda_na_thread_da_janela_do_pc(self):
        with mock.patch.object(bloqueados, "na_ui_e_esperar", side_effect=utils.na_ui_e_esperar) as espiao:
            self.agir("bloquear", campos={"novo": JOANA})
            self.agir("desbloquear_sim", self.chave(ANA))
        self.assertEqual([c.args[0] for c in espiao.call_args_list], [email_mgr.bloquear_email, bloqueados._remover])

    def test_a_pagina_do_pc_se_atualiza_junto(self):
        lb = ListaFalsa()
        with mock.patch.dict(email_mgr._refs, {"lb_blocked_emails": lb}):
            self.agir("bloquear", campos={"novo": JOANA})
            self.assertEqual(lb.itens, self.agora())
            self.agir("desbloquear_sim", self.chave(BETO))
            self.assertEqual(lb.itens, sorted([ANA, SPAM, JOANA]))

    def test_erro_inesperado_vira_aviso_curto_sem_o_texto_do_erro(self):
        with mock.patch.object(bloqueados, "na_ui_e_esperar", side_effect=RuntimeError("segredo-do-sistema C:\\pasta\\x")):
            for tela in (self.agir("bloquear", campos={"novo": JOANA}), self.agir("desbloquear_sim", self.chave(ANA))):
                self.assertEqual(_avisos(tela, False), ["Algo deu errado agora. Veja a lista abaixo e tente de novo."])
                self.assertNotIn("segredo", _tudo(tela))
                self.assertNotIn("C:", _tudo(tela))
        self.assertEqual(self.agora(), sorted([ANA, BETO, SPAM]))

    def test_o_fluxo_inteiro_so_escreve_o_arquivo_de_bloqueio_na_pasta_temporaria(self):
        self.so_na_pasta_temporaria()
        self.agir("bloquear", campos={"novo": JOANA})
        self.agir("bloquear_sim", {"d": "@example.com"})
        self.agir("desbloquear_sim", self.chave(SPAM))
        self.assertEqual(set(self.gravados), {"blocked_emails.json"})
        escritos = {n for n in os.listdir(self.pasta) if n.endswith(".json")}
        self.assertEqual(escritos, {"blocked_emails.json"})  # Nem perfis, nem modelos, nem configuração
        self.assertEqual(self.arquivo(), sorted([ANA, BETO, JOANA, "@example.com"]))


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular_e_achado_pela_busca_da_lista_de_funcoes(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_bloqueados",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["bloqueados"])
            for palavra in ("desbloquear", "bloquear", "bloqueados", "domínios"):
                lista = celular.agir("", "buscar", {}, {"busca": palavra})
                self.assertEqual([i["rotulo"] for i in _itens(lista)], [bloqueados.TITULO], palavra)
            celular.agir("bloqueados", "bloquear", {}, {"novo": JOANA, "Campo Ruim": "x"})
            tela = celular.agir("bloqueados", "abrir", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("bloqueados", "acao_que_nao_existe", {}, {})
        self.assertIn(JOANA, email_mgr.get_blocked_emails())
        self.assertEqual(tela["titulo"], bloqueados.TITULO)


if __name__ == "__main__":
    unittest.main()
