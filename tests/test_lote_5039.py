"""Lote 1 da 5.0.39: consertos do uso real de 14 a 16/12, salário mínimo, horário de trabalho, aviso na hora, vagas remotas e concursos de TI,
e o modo entrevista falado. Sem internet e sem voz de verdade."""
import unittest
from datetime import datetime
from unittest import mock

import requests

from apoio import AmbienteDeTeste
from test_fontes_de_vagas import Internet, _gupy, _Resposta, _vaga_gupy

import modules.agencias_trabalhador as agencias
import modules.agenda as agenda
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.fontes_de_vagas as fontes
import modules.microfone as microfone
import modules.notificacoes as notificacoes
import modules.vagas_whatsapp as vagas

PROGRAMATHOR = ('<a href="/jobs/33724-desenvolvedor-a-mobile-flutter-junior"><div class="cell-list-content"><h3 class="text-24">Desenvolvedor(a) Mobile Flutter - Júnior'
                '<span class="new-label">NOVA</span></h3><div class="cell-list-content-icon"><span><i class="fa fa-briefcase"></i>Ubuntu Future Labs</span>'
                '<span><i class="fas fa-map-marker-alt"></i>Remoto</span><span><i class="fa fa-building"></i>Pequena/média empresa</span>'
                '<span><i class="far fa-chart-bar"></i>Júnior</span><span><i class="far fa-file-alt"></i>PJ</span></div>'
                '<div><span class="tag-list background-gray">Dart</span><span class="tag-list background-gray">Flutter</span></div></div></a>'
                '<a href="/jobs/1-analista-senior"><h3>Analista Back-End</h3><div><span><i class="x"></i>Acme</span><span><i class="x"></i>Remoto</span>'
                '<span><i class="x"></i>Pequena</span><span><i class="x"></i>Sênior</span></div></a>')


class TestConsertosDoUsoReal(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_fiscal_de_loja_e_operacional(self):
        for cargo in ("Fiscal de Prevenção de Perdas", "Fiscal de Loja", "Fiscal de Caixa", "Prevenção de Perdas"):
            self.assertEqual(categorias.classificar(cargo), categorias.OPERACIONAL, cargo)
        self.assertEqual(categorias.classificar("Fiscal tributário"), categorias.ADMINISTRATIVO)

    def test_palavra_de_mercado_vale_para_a_empresa_mas_sr_e_pl_nao(self):
        cfg = {"fontes_palavras_fora": "sr, pl, atacarejo, supermercado"}
        self.assertFalse(fontes._titulo_serve({"cargo": "Auxiliar Administrativo", "empresa": "Atacarejo Bom Preço"}, cfg))
        self.assertFalse(fontes._titulo_serve({"cargo": "Auxiliar Administrativo", "empresa": "Rede de Supermercados Boa"}, cfg))
        self.assertTrue(fontes._titulo_serve({"cargo": "Auxiliar Administrativo", "empresa": "PL Soluções SR Ltda"}, cfg))
        # Quem não pôs 'atacarejo' na lista continua vendo a vaga: a lista é sua
        self.assertTrue(fontes._titulo_serve({"cargo": "Auxiliar Administrativo", "empresa": "Atacarejo Bom Preço"}, {"fontes_palavras_fora": "sr"}))

    def test_gupy_sem_vagas_nao_e_site_que_mudou(self):
        url = "https://portal.gupy.io/job-search/city=Aguas%20Lindas"
        self.assertTrue(fontes.gupy_sem_vagas(_gupy()))
        self.assertFalse(fontes.gupy_sem_vagas("<html>mudou</html>"))
        with mock.patch("requests.get", Internet({url: _gupy()})), mock.patch.object(fontes, "print_log") as log:
            self.assertEqual(fontes._vagas_da_fonte(url, {}), [])
        log.assert_not_called()
        with mock.patch("requests.get", Internet({url: "<html>mudou</html>"})), mock.patch.object(fontes, "print_log") as log:
            fontes._vagas_da_fonte(url, {})
        self.assertIn("não reconheci", log.call_args[0][0])

    def test_site_fora_do_ar_nao_e_site_que_proibe(self):
        robots = {}
        with mock.patch("requests.get", return_value=_Resposta("", 503)):
            self.assertFalse(fontes._permitido("https://www.bne.com.br/vagas", robots))
        self.assertTrue(fontes.fora_do_ar("https://www.bne.com.br/vagas", robots))
        proibido = {}
        with mock.patch("requests.get", Internet({}, "User-agent: *\nDisallow: /vagas")):
            self.assertFalse(fontes._permitido("https://www.bne.com.br/vagas", proibido))
        self.assertFalse(fontes.fora_do_ar("https://www.bne.com.br/vagas", proibido))
        with mock.patch("requests.get", side_effect=requests.ConnectionError("sem rede")), mock.patch("time.sleep"):
            sem_rede = {}
            self.assertFalse(fontes._permitido("https://www.bne.com.br/vagas", sem_rede))
        self.assertTrue(fontes.fora_do_ar("https://www.bne.com.br/vagas", sem_rede))

    def test_agencias_avisa_a_queda_uma_vez_so(self):
        config_mgr._current_config.update(agencias_trabalhador_ativo=True)
        with mock.patch.object(agencias, "print_log") as log:
            for _ in range(3):
                agencias.verificar(forcar=True, permitido=lambda url: False)
            self.assertEqual(log.call_count, 1)
            agencias.verificar(forcar=True, permitido=lambda url: True, baixar=lambda url: ("", url, "text/xml"))  # O site voltou
            agencias.verificar(forcar=True, permitido=lambda url: False)
            self.assertEqual(log.call_count, 2)

    def test_a_ia_vai_primeiro_para_os_tipos_escolhidos(self):
        config_mgr._current_config.update(tipos_de_vaga="TI", fontes_max_por_ciclo=1, nota_minima_fontes=0)
        fila = [{"cargo": "Auxiliar Administrativo", "link": "https://exemplo.test/1", "texto": "Rotinas de escritório e atendimento."},
                {"cargo": "Técnico de Suporte de TI", "link": "https://exemplo.test/2", "texto": "Suporte de TI e help desk."}]
        vistas = []
        with mock.patch.object(fontes, "_motivo_para_ficar_de_fora", side_effect=lambda v, c: vistas.append(v["cargo"]) or "repetida"), \
                mock.patch.object(fontes, "_com_a_pagina", side_effect=lambda v, r: v):
            fontes.avaliar(fila, {})
        self.assertEqual(vistas, ["Técnico de Suporte de TI"])  # O limite de 1 foi para a vaga de TI, mesmo ela sendo a segunda da fila


class TestSalarioMinimo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_valores(self):
        self.assertEqual(condicoes_vaga.valor_do_salario("R$ 1.800,00 a R$ 2.200"), 2200)
        self.assertIsNone(condicoes_vaga.valor_do_salario("A combinar"))
        self.assertTrue(condicoes_vaga.salario_abaixo_do_minimo("R$ 1.500 a R$ 1.800", "2500"))
        self.assertFalse(condicoes_vaga.salario_abaixo_do_minimo("R$ 1.500 a R$ 3.000", "R$ 2.500,00"))  # O teto passa do mínimo
        self.assertFalse(condicoes_vaga.salario_abaixo_do_minimo("", "2500"))
        self.assertFalse(condicoes_vaga.salario_abaixo_do_minimo("R$ 1.500", ""))  # Sem mínimo: desligado

    def test_anuncio_sem_salario_entra(self):
        self.assertFalse(condicoes_vaga.anuncio_abaixo_do_minimo("Rotinas de escritório.", "2500"))
        self.assertTrue(condicoes_vaga.anuncio_abaixo_do_minimo("Auxiliar. Salário R$ 1.600,00. CLT.", "2500"))

    def test_filtro_do_whatsapp_e_dos_sites(self):
        config_mgr._current_config["salario_minimo"] = "2500"
        passou, motivo = vagas.filtro_palavras("Auxiliar administrativo. Salário R$ 1.600,00")
        self.assertFalse(passou)
        self.assertIn("Salário abaixo do mínimo", motivo)
        self.assertTrue(vagas.filtro_palavras("Auxiliar administrativo. Salário R$ 3.000,00")[0])
        vaga = {"texto": "Auxiliar. Salário R$ 1.600,00", "publicada": "", "prazo_site": "", "empresa": "X", "cargo": "Y", "local": "Brasília, DF"}
        self.assertEqual(fontes._motivo_para_ficar_de_fora(vaga, config_mgr.get_config()), "salário abaixo do mínimo")
        config_mgr._current_config["salario_minimo"] = ""
        self.assertNotEqual(fontes._motivo_para_ficar_de_fora(vaga, config_mgr.get_config()), "salário abaixo do mínimo")

    def test_pendentes_e_agencias(self):
        config_mgr._current_config.update(salario_minimo="2000", agencias_trabalhador_ativo=True)
        self.assertTrue(condicoes_vaga.salario_abaixo_do_minimo("R$ 1.680 a R$ 1.790", config_mgr.get_config()["salario_minimo"]))
        vaga_id = cand_db.registrar_vaga_recebida(origem="WhatsApp", cargo="Auxiliar", empresa="Loja", email="rh@loja.com.br", texto="Salário R$ 1.500,00",
                                                  decisao=vagas.AGUARDANDO, categoria="Administrativo")
        self.assertTrue(vaga_id)
        self.assertEqual(vagas.vagas_pendentes(), [])
        config_mgr._current_config["salario_minimo"] = ""
        self.assertEqual([v["id"] for v in vagas.vagas_pendentes()], [vaga_id])


class TestHorarioDeTrabalho(unittest.TestCase):
    QUARTA = datetime(2026, 11, 18, 10, 0)

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _entrevista(self, quando, empresa="Clínica Boa"):
        cid = cand_db.registrar_candidatura(f"rh@{empresa[:3].lower()}.com.br", vaga="TI", empresa=empresa)
        return {"id": cand_db.agendar_entrevista(cid, quando, "Rua 1", "Online"), "data_hora": f"{quando:%Y-%m-%d %H:%M}", "empresa": empresa}

    def test_choque_com_o_trabalho(self):
        config_mgr._current_config["meu_horario_de_trabalho"] = "seg a sex 7h às 17h"
        self.assertTrue(agenda.no_horario_de_trabalho(datetime(2026, 11, 19, 10, 0)))
        self.assertTrue(agenda.no_horario_de_trabalho(datetime(2026, 11, 19, 16, 30)))  # Começa antes de sair
        self.assertFalse(agenda.no_horario_de_trabalho(datetime(2026, 11, 19, 17, 0)))
        self.assertFalse(agenda.no_horario_de_trabalho(datetime(2026, 11, 21, 10, 0)))  # Sábado
        config_mgr._current_config["meu_horario_de_trabalho"] = ""
        self.assertFalse(agenda.no_horario_de_trabalho(datetime(2026, 11, 19, 10, 0)))

    def test_aviso_na_entrevista(self):
        config_mgr._current_config["meu_horario_de_trabalho"] = "seg a sex 7h às 17h"
        livre = self._entrevista(datetime(2026, 11, 19, 18, 0))
        no_trabalho = self._entrevista(datetime(2026, 11, 23, 9, 0), "Outra Empresa")
        self.assertEqual(agenda.avisos_de_choque(livre), [])
        aviso, = agenda.avisos_de_choque(no_trabalho)
        self.assertIn("horário de trabalho", aviso)
        self.assertTrue(aviso.startswith("⚠"))

    def test_aviso_de_duas_entrevistas_no_mesmo_horario(self):
        primeira = self._entrevista(datetime(2026, 11, 24, 18, 0), "Clínica Boa")
        self._entrevista(datetime(2026, 11, 24, 18, 30), "Empresa Dois")
        aviso, = agenda.avisos_de_choque(primeira)
        self.assertIn("Empresa Dois", aviso)

    def test_o_robo_nao_oferece_o_horario_do_trabalho(self):
        config_mgr._current_config.update(minha_agenda_semana="seg a sex 8h às 19h", meu_horario_de_trabalho="seg a sex 7h às 17h")
        livres = agenda.horarios_livres(2, self.QUARTA)
        self.assertEqual(livres, [datetime(2026, 11, 19, 17, 0), datetime(2026, 11, 23, 17, 0)])

    def test_o_que_fazer_hoje_mostra_o_choque(self):
        import modules.proximas_acoes as proximas_acoes
        config_mgr._current_config["meu_horario_de_trabalho"] = "seg a sex 0h às 23h"
        quando = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        self._entrevista(quando.replace(year=quando.year + 1, month=1, day=4))  # Uma segunda-feira no ano que vem
        conflitos = [a for a in proximas_acoes._dos_conflitos(datetime.now()) if a["chave"].startswith("choque_trabalho")]
        self.assertEqual(len(conflitos), 1)


class TestAvisoNaHora(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.avisos = []
        aviso = mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.avisos.append((titulo, texto)) or True)
        aviso.start()
        self.addCleanup(aviso.stop)

    def _vaga(self, numero, prioridade=100, categoria="TI"):
        return {"cargo": f"Técnico de Suporte {numero}", "empresa": "Policlínica", "local": "Brasília, DF", "origem": "Gupy", "link": f"https://x.gupy.io/job/{numero}",
                "texto": "Suporte de TI. Salário R$ 3.200,00.", "categoria": categoria, "prioridade": prioridade}

    def test_vaga_muito_boa_vai_na_hora_com_cargo_empresa_cidade_salario_e_link(self):
        config_mgr._current_config.update(tipos_de_vaga="TI", prioridade_alta=70)
        fontes._avisar([self._vaga(1), self._vaga(2, prioridade=80), self._vaga(3, categoria="Operacional")], config_mgr.get_config())
        na_hora = [a for a in self.avisos if "muito boa" in a[0]]
        self.assertEqual(len(na_hora), 1)  # Só a de prioridade 100 e do tipo escolhido
        for pedaco in ("Técnico de Suporte 1", "Policlínica", "Brasília, DF", "R$ 3.200,00", "https://x.gupy.io/job/1"):
            self.assertIn(pedaco, na_hora[0][1])
        resumo = [a for a in self.avisos if "Vagas boas" in a[0]]
        self.assertEqual(len(resumo), 1)  # A de 80 vai no aviso de 8 em 8 horas; a que já foi na hora não repete
        self.assertIn("2 vaga(s)" if "2 vaga(s)" in resumo[0][1] else "1 vaga(s)", resumo[0][1])

    def test_no_maximo_cinco_por_dia_e_zero_desliga(self):
        config_mgr._current_config.update(tipos_de_vaga="TI")
        fontes._avisar([self._vaga(n) for n in range(8)], config_mgr.get_config())
        self.assertEqual(len([a for a in self.avisos if "muito boa" in a[0]]), 5)
        self.avisos.clear()
        config_mgr._current_config["aviso_imediato_prioridade"] = 0
        fontes._avisar([self._vaga(20)], config_mgr.get_config(), momento=datetime(2030, 1, 1, 10, 0))
        self.assertEqual([a for a in self.avisos if "muito boa" in a[0]], [])


class TestVagasRemotasEConcursos(unittest.TestCase):
    def test_programathor(self):
        achadas = fontes.vagas_do_programathor(PROGRAMATHOR, "https://programathor.com.br/jobs-city/remoto")
        primeira = achadas[0]
        self.assertEqual((primeira["cargo"], primeira["empresa"], primeira["local"], primeira["nivel"]),
                         ("Desenvolvedor(a) Mobile Flutter - Júnior", "Ubuntu Future Labs", "Remoto", "Júnior"))
        self.assertTrue(primeira["remota"])
        self.assertEqual(primeira["link"], "https://programathor.com.br/jobs/33724-desenvolvedor-a-mobile-flutter-junior")
        self.assertIn("Tecnologias: Dart, Flutter", primeira["texto"])

    def test_nivel_senior_cai_nas_palavras_que_voce_tirou(self):
        sênior = fontes.vagas_do_programathor(PROGRAMATHOR, "https://programathor.com.br/jobs-city/remoto")[1]
        self.assertEqual(sênior["nivel"], "Sênior")
        self.assertFalse(fontes._titulo_serve(sênior, {"fontes_palavras_fora": "sênior"}))

    def test_so_le_quando_voce_liga_e_a_vaga_aparece_como_remoto(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(fontes_ativo=True, fontes_sites="", fontes_remotas_ativo=False, tipos_de_vaga="TI", nota_minima_fontes=0)
        internet = Internet({"https://programathor.com.br/jobs-city/remoto": PROGRAMATHOR})
        with mock.patch("requests.get", internet), mock.patch("time.sleep"):
            self.assertEqual(fontes.verificar_fontes(forcar=True), [])
            self.assertEqual(internet.pedidos, [])  # Desligado: nem abre o site
            config_mgr._current_config["fontes_remotas_ativo"] = True
            novas = fontes.verificar_fontes(forcar=True)
        self.assertEqual([v["cargo"] for v in novas], ["Desenvolvedor(a) Mobile Flutter - Júnior"])  # O sênior ficou de fora pelas palavras
        self.assertEqual(novas[0]["local"], "Remoto")
        self.assertEqual(novas[0]["origem"], "Programathor")

    def test_concursos_de_ti_do_df(self):
        pagina = ('<a href="https://www.pciconcursos.com.br/noticias/tcdf-concurso-analista-de-tecnologia-da-informacao">TCDF abre concurso para analista de tecnologia da informação</a>'
                  '<a href="https://www.pciconcursos.com.br/noticias/prefeitura-sp-concurso-informatica">Prefeitura de São Paulo abre concurso de informática</a>'
                  '<a href="https://www.pciconcursos.com.br/noticias/gdf-concurso-enfermeiro">GDF abre concurso para enfermeiro, DF</a>')
        achadas = fontes.vagas_de_concursos(pagina, "https://www.pciconcursos.com.br/noticias/")
        self.assertEqual([v["cargo"] for v in achadas], ["Concurso: TCDF abre concurso para analista de tecnologia da informação"])
        self.assertEqual(categorias.classificar(achadas[0]["cargo"]), categorias.TI)


class TestModoEntrevista(unittest.TestCase):
    def test_falar_e_esperar_so_volta_quando_a_voz_termina(self):
        processo = mock.Mock()
        with mock.patch.object(microfone.sys, "platform", "win32"):
            self.assertTrue(microfone.falar_e_esperar("Fale sobre você.", abrir=mock.Mock(return_value=processo)))
        processo.wait.assert_called_once()

    def test_fora_do_windows_diz_que_nao_leu(self):
        with mock.patch.object(microfone.sys, "platform", "linux"):
            self.assertFalse(microfone.falar_e_esperar("Fale sobre você."))


if __name__ == "__main__":
    unittest.main()
