"""Modelos de e-mail no celular: a lista da página Modelos de e-mail do PC, ver e copiar o texto e editar o texto de um modelo que já existe, com as mesmas conferências do PC e sem
perder os marcadores. Tudo grava só no arquivo temporário do teste (o ambiente de teste troca os caminhos e cada teste confere isso); os modelos e nomes são inventados."""
import json
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.celular_modelos as modelos
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.profile_manager as profile_mgr
import modules.utils as utils

ARQUIVOS_REAIS = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json")
VAGA = "Vaga Exemplo"
CONFIRMAR = "Confirmar Exemplo"
SIMPLES = "Texto Simples"
INVENTADOS = {
    VAGA: "Olá, equipe da {nome_empresa},\n\nQuero me candidatar à vaga de {nome_vaga}.\n\nAtenciosamente,\n{seu_nome_completo}",
    CONFIRMAR: "Olá, tudo bem?\n\nConfirmo a entrevista da vaga de {nome_vaga}.\n\nAtenciosamente,\n{seu_nome_completo}",
    SIMPLES: "Olá! Obrigada pelo contato e até breve.",
}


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
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b and b["t"] != "copiar")


def _botoes(tela):
    return [(b["rotulo"], b["acao"], b["dados"]) for b in _blocos(tela, "botao")]


def _itens(tela):
    return [i for b in _blocos(tela, "opcoes") for i in b["itens"]]


def _tudo(tela):
    return json.dumps(tela, ensure_ascii=False)


def _avisos(tela, ok):
    return [b["texto"] for b in _blocos(tela, "aviso") if b["ok"] is ok]


def _campo(tela, nome="texto"):
    return next(c for c in _blocos(tela, "campo") if c["nome"] == nome)


class ListaFalsa:
    """O lugar da lista na página do PC: guarda o que seria escrito nela."""
    def __init__(self):
        self.itens = []

    def delete(self, *_):
        self.itens.clear()

    def insert(self, _fim, valor):
        self.itens.append(valor)

    def curselection(self):
        return (0,) if self.itens else ()

    def get(self, indice):
        return self.itens[indice]


class Variavel:
    def __init__(self, valor):
        self.valor = valor

    def get(self):
        return self.valor

    def set(self, valor):
        self.valor = valor


class Caixa:
    """O quadro de texto do corpo na página do PC (o Tk devolve uma quebra de linha a mais no fim)."""
    def __init__(self, valor):
        self.valor = valor

    def get(self, *_):
        return self.valor + "\n"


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
        self.modelos(INVENTADOS)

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

    def modelos(self, novos):
        email_mgr.get_email_models().clear()
        email_mgr.get_email_models().update(novos)

    def agora(self):
        return dict(email_mgr.get_email_models())

    def agir(self, acao, dados=None, campos=None):
        return celular.validar(modelos.agir(acao, dados or {}, campos or {}))

    def chave(self, nome):
        return {"h": modelos._chave(nome)}

    def salvar(self, nome, texto):
        return self.agir("salvar", self.chave(nome), {"texto": texto})

    def arquivo(self):
        if not os.path.exists(email_mgr.EMAIL_TEMPLATES_FILE):
            return None
        with open(email_mgr.EMAIL_TEMPLATES_FILE, encoding="utf-8") as f:
            return json.load(f)


class TestLista(Base):
    def test_lista_os_modelos_por_ordem_de_nome_sem_mostrar_o_texto(self):
        tela = celular.validar(modelos.abrir())
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in _itens(tela)], [(n, "ver", self.chave(n)) for n in sorted(INVENTADOS)])
        self.assertNotIn("Obrigada pelo contato", _tudo(tela))
        self.assertIn("página Modelos de e-mail do PC", _textos(tela))

    def test_sem_nenhum_modelo_diz_que_esta_vazio(self):
        self.modelos({})
        tela = celular.validar(modelos.abrir())
        self.assertIn("Nenhum modelo cadastrado.", _textos(tela))
        self.assertEqual(_itens(tela), [])

    def test_mostra_so_os_primeiros_e_avisa_que_ha_mais(self):
        self.modelos({f"Modelo {n:02d}": "Texto." for n in range(modelos.MAX_NA_TELA + 1)})
        tela = celular.validar(modelos.abrir())
        self.assertEqual(len(_itens(tela)), modelos.MAX_NA_TELA)
        self.assertIn(f"Mostrando {modelos.MAX_NA_TELA} de {modelos.MAX_NA_TELA + 1}", _textos(tela))

    def test_lixo_no_arquivo_nao_derruba_a_tela(self):
        self.modelos({"Bom": "Texto bom.", 5: "nome que não é texto", "Sem texto": None, "Lista": ["x"], "x" * 300: "nome enorme"})
        tela = celular.validar(modelos.abrir())
        self.assertEqual(len(_itens(tela)), 2)  # O que não é nome e texto fica de fora; o nome enorme é cortado na tela e achado pelo código
        enorme = self.agir("ver", self.chave("x" * 300))
        self.assertIn("nome enorme", _textos(enorme))
        self.assertEqual(_avisos(self.agir("ver", {"h": "0" * 12}), False), [modelos.SUMIU])

    def test_todos_os_modelos_do_app_abrem_e_o_formulario_cabe_na_tela(self):
        self.modelos(email_mgr.DEFAULT_EMAIL_TEMPLATES)
        itens = _itens(celular.validar(modelos.abrir()))
        self.assertEqual(len(itens), len(email_mgr.DEFAULT_EMAIL_TEMPLATES))
        for item in itens:
            nome = next(n for n in email_mgr.DEFAULT_EMAIL_TEMPLATES if modelos._chave(n) == item["dados"]["h"])
            self.assertIn(email_mgr.DEFAULT_EMAIL_TEMPLATES[nome].splitlines()[0], _textos(self.agir("ver", item["dados"])), nome)
            self.assertEqual(_campo(self.agir("editar", item["dados"]))["valor"], email_mgr.DEFAULT_EMAIL_TEMPLATES[nome], nome)


class TestVer(Base):
    def test_mostra_o_texto_os_marcadores_e_o_botao_de_copiar_com_o_texto_inteiro(self):
        tela = self.agir("ver", self.chave(VAGA))
        self.assertIn(INVENTADOS[VAGA], _textos(tela))
        self.assertIn("Marcadores que o app preenche em cada envio: {nome_empresa}, {nome_vaga}, {seu_nome_completo}.", _textos(tela))
        self.assertEqual([(c["rotulo"], c["texto"]) for c in _blocos(tela, "copiar")], [("📋 Copiar o texto", INVENTADOS[VAGA])])
        self.assertEqual(_botoes(tela), [("← Modelos", "abrir", {}), ("✏ Editar o texto", "editar", self.chave(VAGA))])

    def test_modelo_sem_marcadores_diz_nenhum(self):
        self.assertIn("Marcadores que o app preenche em cada envio: nenhum.", _textos(self.agir("ver", self.chave(SIMPLES))))

    def test_texto_grande_e_cortado_na_tela_mas_o_copiar_leva_tudo(self):
        grande = "Olá, {nome_vaga}!\n" + "linha de texto exemplo " * 300
        self.modelos({VAGA: grande})
        tela = self.agir("ver", self.chave(VAGA))
        mostrado = next(b["texto"] for b in _blocos(tela, "texto") if b["texto"].startswith("Olá"))
        self.assertLessEqual(len(mostrado), celular.MAX_TEXTO)
        self.assertTrue(mostrado.endswith("(texto cortado na tela: use Copiar para pegar tudo)"))
        self.assertEqual(_blocos(tela, "copiar")[0]["texto"], grande)

    def test_texto_enorme_avisa_que_o_resto_so_no_pc(self):
        self.modelos({VAGA: "abc " * 6000})
        tela = self.agir("ver", self.chave(VAGA))
        self.assertIn("grande demais para o celular, veja o resto no PC", _textos(tela))
        self.assertLessEqual(len(_blocos(tela, "copiar")[0]["texto"]), celular.MAX_COPIA)

    def test_texto_grande_demais_para_editar_so_pode_ser_visto(self):
        grande = "Olá {nome_vaga}! " + "x" * modelos.MAX_LETRAS
        self.modelos({VAGA: grande})
        tela = self.agir("editar", self.chave(VAGA))
        self.assertEqual(_blocos(tela, "campo"), [])
        self.assertEqual(len(_avisos(tela, False)), 1)
        self.assertIn(f"Este texto tem {len(grande)} letras", _avisos(tela, False)[0])
        self.assertEqual(self.agora(), {VAGA: grande})


class TestEditar(Base):
    def test_o_formulario_vem_com_o_texto_atual_e_os_marcadores_a_manter(self):
        tela = self.agir("editar", self.chave(CONFIRMAR))
        self.assertEqual(_campo(tela)["valor"], INVENTADOS[CONFIRMAR])
        self.assertEqual(_campo(tela)["linhas"], 12)
        self.assertIn("{nome_vaga}, {seu_nome_completo}", _textos(tela))
        self.assertIn("não tire nenhum", _textos(tela))
        self.assertEqual(_botoes(tela), [("💾 Salvar", "salvar", self.chave(CONFIRMAR)), ("✘ Cancelar", "ver", self.chave(CONFIRMAR))])
        self.assertEqual([(c["rotulo"], c.get("campo")) for c in _blocos(tela, "copiar")], [("📋 Copiar o que está escrito", "texto")])
        self.assertEqual(self.gravados, [])


class TestSalvar(Base):
    def test_troca_so_o_texto_daquele_modelo_e_grava_so_na_pasta_temporaria(self):
        self.so_na_pasta_temporaria()
        antes = self.agora()
        novo = INVENTADOS[CONFIRMAR].replace("Olá, tudo bem?", "Boa tarde!")
        tela = self.salvar(CONFIRMAR, novo)
        depois = self.agora()
        self.assertEqual(depois[CONFIRMAR], novo)
        self.assertEqual({n: c for n, c in depois.items() if n != CONFIRMAR}, {n: c for n, c in antes.items() if n != CONFIRMAR})
        self.assertEqual(list(depois), list(antes))  # Nenhum modelo novo, nenhum a menos, o nome é o mesmo
        self.assertEqual(self.arquivo(), depois)
        self.assertEqual(self.gravados, ["email_templates.json"])
        self.assertEqual(_avisos(tela, True), ["✔ Texto salvo. Os próximos e-mails que usarem este modelo saem com o texto novo."])
        self.assertIn("Boa tarde!", _textos(tela))
        self.assertEqual(_blocos(tela, "copiar")[0]["texto"], novo)

    def test_a_pagina_do_pc_se_atualiza_junto(self):
        lb = ListaFalsa()
        with mock.patch.dict(email_mgr._refs, {"lb_modelos": lb}):
            self.salvar(SIMPLES, "Texto novo.")
        self.assertEqual(lb.itens, sorted(INVENTADOS))

    def test_texto_igual_diz_que_nada_mudou_e_nao_grava(self):
        for igual in (INVENTADOS[SIMPLES], "  " + INVENTADOS[SIMPLES] + "\n\n", INVENTADOS[SIMPLES].replace("\n", "\r\n")):
            self.assertEqual(_avisos(self.salvar(SIMPLES, igual), True), ["Nada mudou: o texto é o mesmo."])
        self.assertEqual(self.gravados, [])
        self.assertEqual(self.agora(), INVENTADOS)

    def test_vazio_ou_so_espacos_nao_grava_e_guarda_o_que_foi_digitado(self):
        for vazio in ("", "   ", "\n\n \t\r\n"):
            tela = self.salvar(CONFIRMAR, vazio)
            self.assertEqual(_avisos(tela, False), ["O texto do modelo está vazio."])
            self.assertEqual(_campo(tela)["valor"], vazio)
        self.assertEqual(self.agir("salvar", self.chave(CONFIRMAR), {})["blocos"][0]["texto"], "O texto do modelo está vazio.")  # Sem o campo, o texto não some
        self.assertEqual(self.agora(), INVENTADOS)
        self.assertEqual(self.gravados, [])

    def test_linha_so_com_reticencias_nao_grava(self):
        for ruim in ("Olá!\n...\nAtenciosamente", "Olá!\n  …  \nAtenciosamente", "Olá!\n[...]\nAtenciosamente"):
            tela = self.salvar(SIMPLES, ruim)
            self.assertIn("uma linha só com '...'", _avisos(tela, False)[0])
            self.assertEqual(_campo(tela)["valor"], ruim)
        self.assertEqual(self.agora(), INVENTADOS)
        self.assertEqual(self.gravados, [])

    def test_o_limite_de_tamanho_vale_para_o_texto_e_no_limite_ainda_grava(self):
        no_limite = "a" * modelos.MAX_LETRAS
        self.assertEqual(len(_avisos(self.salvar(SIMPLES, no_limite), True)), 1)
        self.assertEqual(self.agora()[SIMPLES], no_limite)
        tela = self.salvar(SIMPLES, no_limite + "b")
        self.assertEqual(_avisos(tela, False), [f"O texto tem {modelos.MAX_LETRAS + 1} letras e o máximo no celular é {modelos.MAX_LETRAS}. Encurte o texto."])
        self.assertEqual(self.agora()[SIMPLES], no_limite)
        self.salvar(SIMPLES, "b" * 100000)  # O que passa do tamanho da tela é cortado antes: continua recusado e nada é gravado
        self.assertEqual(self.agora()[SIMPLES], no_limite)

    def test_marcador_que_faltou_nao_grava_e_diz_qual(self):
        sem = INVENTADOS[VAGA].replace("{nome_vaga}", "tal cargo").replace("{seu_nome_completo}", "")
        tela = self.salvar(VAGA, sem)
        self.assertEqual(_avisos(tela, False), ["Faltam estes marcadores, que o app preenche em cada envio: {nome_vaga}, {seu_nome_completo}. Ponha de volta no texto."])
        self.assertEqual(_campo(tela)["valor"], sem)
        self.assertIn("{nome_empresa}, {nome_vaga}, {seu_nome_completo}", _textos(tela))  # O formulário continua mostrando os do texto salvo
        self.assertEqual(self.agora(), INVENTADOS)
        self.assertEqual(self.gravados, [])

    def test_marcador_novo_ou_em_outro_lugar_pode(self):
        novo = "{seu_nome_completo} aqui, sobre {nome_vaga} e {nome_empresa}. Contato: {telefone_exemplo}"
        self.assertEqual(len(_avisos(self.salvar(VAGA, novo), True)), 1)
        self.assertEqual(self.agora()[VAGA], novo)
        self.assertEqual(len(_avisos(self.salvar(SIMPLES, "Oi {nome_vaga}!"), True)), 1)  # Um modelo sem marcadores pode ganhar

    def test_tira_as_pontas_e_acerta_as_quebras_de_linha_do_windows(self):
        self.salvar(SIMPLES, "  \r\nLinha um\r\n\r\nLinha dois\r\n\n  ")
        self.assertEqual(self.agora()[SIMPLES], "Linha um\n\nLinha dois")
        self.assertEqual(self.arquivo()[SIMPLES], "Linha um\n\nLinha dois")

    def test_modelo_que_sumiu_entre_os_toques_nao_e_recriado(self):
        self.agir("editar", self.chave(SIMPLES))
        del email_mgr.get_email_models()[SIMPLES]  # O PC apagou o modelo
        for tela in (self.salvar(SIMPLES, "Texto que não deve voltar."), self.agir("editar", self.chave(SIMPLES)), self.agir("ver", self.chave(SIMPLES))):
            self.assertEqual(_avisos(tela, False), [modelos.SUMIU])
        self.assertNotIn(SIMPLES, self.agora())
        self.assertEqual(self.gravados, [])

    def test_se_o_arquivo_nao_grava_o_modelo_continua_como_era(self):
        with mock.patch.object(email_mgr, "salvar_json_para_arquivo", return_value=False):
            tela = self.salvar(SIMPLES, "Texto que não gravou.")
        self.assertEqual(_avisos(tela, False), ["Não consegui gravar o arquivo no PC: o modelo continua como era."])
        self.assertEqual(_campo(tela)["valor"], "Texto que não gravou.")
        self.assertEqual(self.agora(), INVENTADOS)

    def test_as_conferencias_sao_as_mesmas_do_botao_salvar_da_pagina_do_pc(self):
        """Para um modelo sem marcadores, o celular aceita e recusa o mesmo texto que o botão Salvar modelo do PC (rodado aqui de verdade, com a janela trocada por pecinhas)."""
        textos = ["", "   ", "\n", "...", "Olá!\n...\nAtenciosamente", "  …  ", "Texto bom.", "  Texto bom com espaços.  ", "Texto com {marcador} novo.", "a" * 400]
        for texto in textos:
            self.modelos({SIMPLES: "Texto de antes."})
            lb = ListaFalsa()
            with mock.patch.dict(email_mgr._refs, {"entry_nome_modelo_var": Variavel(SIMPLES), "text_corpo_modelo": Caixa(texto), "lb_modelos": lb}), \
                    mock.patch.object(email_mgr, "messagebox"), mock.patch.object(email_mgr, "limpar_formulario_modelo"):
                lb.itens.append(SIMPLES)
                email_mgr.salvar_modelo_atual_gui()
            no_pc = self.agora()[SIMPLES]
            self.modelos({SIMPLES: "Texto de antes."})
            self.salvar(SIMPLES, texto)
            self.assertEqual(self.agora()[SIMPLES], no_pc, repr(texto))


class TestSeguranca(Base):
    def test_dado_ruim_vindo_do_celular(self):
        for ruim in (None, "", 1, True, 1.5, [], {}, "abc", "ABCDEF012345", "g" * 12, "a" * 13, "a" * 11, "../../x", ["abcdefabcdef"]):
            for acao in ("ver", "editar", "salvar"):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    modelos.agir(acao, {"h": ruim}, {"texto": "Texto."})
        for acao in ("ver", "editar", "salvar"):
            with self.assertRaises(ValueError, msg=acao):
                modelos.agir(acao, {}, {})
        for acao in ("novo", "criar", "excluir", "apagar", "duplicar", "renomear", "nome", "", "Ver", None, 7):
            with self.assertRaises(ValueError, msg=acao):
                modelos.agir(acao, self.chave(SIMPLES), {"texto": "Texto.", "nome": "Outro"})
        self.assertEqual(self.agora(), INVENTADOS)
        self.assertEqual(self.gravados, [])

    def test_o_nome_nunca_muda_e_modelo_nenhum_e_criado_nem_apagado(self):
        for nome in INVENTADOS:
            self.salvar(nome, INVENTADOS[nome] + "\nMais uma linha.")
        self.assertEqual(list(self.agora()), list(INVENTADOS))
        self.assertEqual(self.arquivo().keys(), INVENTADOS.keys())
        self.assertEqual({n for n in os.listdir(self.pasta) if n.endswith(".json")}, {"email_templates.json"})

    def test_a_gravacao_roda_na_thread_da_janela_do_pc(self):
        with mock.patch.object(modelos, "na_ui_e_esperar", side_effect=utils.na_ui_e_esperar) as espiao:
            self.salvar(SIMPLES, "Texto novo.")
        self.assertEqual([c.args[0] for c in espiao.call_args_list], [modelos._gravar])

    def test_erro_inesperado_vira_aviso_curto_sem_o_texto_do_erro(self):
        with mock.patch.object(modelos, "na_ui_e_esperar", side_effect=RuntimeError("segredo-do-sistema C:\\pasta\\x")):
            tela = self.salvar(SIMPLES, "Texto novo.")
        self.assertEqual(_avisos(tela, False), ["Algo deu errado agora. Abra o modelo de novo para ver como ficou e tente outra vez."])
        self.assertNotIn("segredo", _tudo(tela))
        self.assertNotIn("C:", _tudo(tela))
        self.assertEqual(self.agora(), INVENTADOS)


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular_e_achado_pela_busca_da_lista_de_funcoes(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_modelos",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["modelos"])
            for palavra in ("modelo", "modelos", "e-mail", "editar", "copiar", "marcadores"):
                lista = celular.agir("", "buscar", {}, {"busca": palavra})
                self.assertEqual([i["rotulo"] for i in _itens(lista)], [modelos.TITULO], palavra)
            celular.agir("modelos", "salvar", self.chave(SIMPLES), {"texto": "Texto novo.", "Campo Ruim": "x"})
            tela = celular.agir("modelos", "abrir", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("modelos", "excluir", self.chave(SIMPLES), {})
        self.assertEqual(self.agora()[SIMPLES], "Texto novo.")
        self.assertEqual(tela["titulo"], modelos.TITULO)


if __name__ == "__main__":
    unittest.main()
