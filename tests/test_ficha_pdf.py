"""Ficha de cadastro em PDF (4.24.0): o app acha as perguntas e as bolinhas, sugere as respostas só com os seus dados e o currículo e grava a
cópia preenchida com campos editáveis. Em 18/11/2026 a Sasse Uniformes mandou uma ficha assim pelo WhatsApp, um dia antes da entrevista.
A ficha dos testes é desenhada aqui mesmo (texto com a Helvetica, linhas para escrever e bolinhas de curva), como as do Canva e do Word."""
import os
import tempfile
import tkinter
import unittest
from datetime import date
from unittest import mock

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from apoio import AmbienteDeTeste
import modules.config_manager as config_mgr
import modules.ficha_gui as ficha_gui
import modules.ficha_pdf as ficha

CURRICULO = """MARIA SILVA SOUZA
ANALISTA JÚNIOR | TECNOLOGIA
📍 Taguatinga – DF
📞 (61) 90000-0000
✉ maria.teste@example.com
🔗 linkedin.com/in/maria-teste
EXPERIÊNCIA PROFISSIONAL
Auxiliar Administrativo | Loja Exemplo | Jan 2024 – Mar 2025
▸ Atendimento ao cliente e organização de documentos.
Monitora de Informática | Escola Exemplo | 2023
FORMAÇÃO ACADÊMICA
Bacharelado em Sistemas de Informação | Faculdade Exemplo | 5º semestre – em andamento
Ensino Médio Completo | Colégio Exemplo · Inglês básico
FERRAMENTAS
• Git / GitHub
• VS Code"""
PERFIL = {"seu_nome_completo": "Maria Silva Souza", "seu_primeiro_nome": "Maria", "email_usuario": "maria.teste@example.com"}
K = 0.5523


def _desenhar_ficha(caminho):
    escritor = PdfWriter()
    pagina = escritor.add_blank_page(595, 842)
    fonte = escritor._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                                   NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
    pagina[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): fonte})})
    partes = []

    def texto(x, y, conteudo):
        partes.append(f"BT /F1 10 Tf {x} {y} Td ({conteudo.replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj ET")

    def linha(x0, x1, y):
        partes.append(f"{x0} {y} {x1 - x0} 0.6 re f")

    def bolinha(cx, cy, r=4):
        partes.append(f"{cx + r} {cy} m {cx + r} {cy + K * r} {cx + K * r} {cy + r} {cx} {cy + r} c {cx - K * r} {cy + r} {cx - r} {cy + K * r} {cx - r} {cy} c "
                      f"{cx - r} {cy - K * r} {cx - K * r} {cy - r} {cx} {cy - r} c {cx + K * r} {cy - r} {cx + r} {cy - K * r} {cx + r} {cy} c h S")

    texto(40, 800, "Nome:"); linha(40, 555, 797)
    texto(40, 775, "Data de Nascimento:"); texto(330, 775, "Idade:"); texto(440, 775, "Sexo: F"); bolinha(486, 778.5); texto(494, 775, "/M")
    bolinha(512, 778.5); linha(40, 555, 772)
    texto(40, 750, "Telefone / WhatsApp:"); texto(330, 750, "E-mail:"); linha(40, 555, 747)
    texto(40, 725, "Estuda atualmente? Não"); bolinha(170, 728.5); texto(180, 725, "Sim"); bolinha(204, 728.5); texto(214, 725, ". Horário/Turno:")
    linha(40, 555, 722)
    texto(40, 700, "Qual a vaga pretendida?"); linha(40, 555, 697)
    texto(40, 675, "Qual a sua formação? (Escolaridade / Cursos):"); linha(40, 555, 672); linha(40, 555, 650)
    texto(200, 620, "BÁSICO"); texto(300, 620, "INTERMEDIÁRIO"); texto(430, 620, "AVANÇADO")
    texto(40, 600, "Word:"); bolinha(215, 603.5); bolinha(335, 603.5); bolinha(452, 603.5)
    for y, rotulo in ((570, "Empresa:"), (550, "Cargo que ocupava:"), (530, "Tempo de Empresa:"), (510, "Empresa:"), (490, "Cargo que ocupava:"),
                      (470, "Tempo de Empresa:")):
        texto(40, y, rotulo); linha(40, 555, y - 3)
    texto(200, 430, ","); texto(260, 430, "de"); texto(400, 430, ","); linha(40, 555, 427)
    linha(150, 450, 395); texto(270, 380, "Assinatura")
    texto(120, 330, "PARA USO EXCLUSIVO DA EMPRESA (NÃO PREENCHER)")
    texto(40, 300, "Avaliador:"); linha(40, 555, 297)
    fluxo = DecodedStreamObject()
    fluxo.set_data("\n".join(partes).encode("cp1252"))
    pagina[NameObject("/Contents")] = escritor._add_object(fluxo)
    with open(caminho, "wb") as arquivo:
        escritor.write(arquivo)
    return caminho


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.pdf = _desenhar_ficha(os.path.join(self.pasta.name, "Ficha da Empresa.pdf"))

    def _perguntas(self, cfg=None):
        dados = ficha.meus_dados(dados_perfil=PERFIL, cfg=cfg or {}, texto_cv=CURRICULO, vaga="Auxiliar de Escritório", hoje=date(2026, 11, 18))
        return ficha.sugerir(ficha.perguntas_da_ficha(self.pdf), dados)

    def _por_chave(self, perguntas):
        return {p.chave: p for p in perguntas}


class TestPerguntasDaFicha(Base):
    def test_acha_cada_pergunta_e_o_que_ela_pede(self):
        perguntas = ficha.perguntas_da_ficha(self.pdf)
        self.assertEqual([p.chave for p in perguntas], [
            "nome", "sexo", "data_nascimento", "idade", "telefone", "email", "estuda", "turno", "vaga", "formacao", "nivel:Word",
            "empresa_1", "cargo_1", "tempo_1", "empresa_2", "cargo_2", "tempo_2", "local_data", "assinatura"])

    def test_as_bolinhas_viram_opcoes(self):
        chaves = self._por_chave(ficha.perguntas_da_ficha(self.pdf))
        self.assertEqual([o.nome for o in chaves["sexo"].opcoes], ["F", "M"])
        self.assertEqual(chaves["sexo"].texto, "Sexo:")
        self.assertEqual([o.nome for o in chaves["estuda"].opcoes], ["Não", "Sim"])
        self.assertEqual([o.nome for o in chaves["nivel:Word"].opcoes], ["BÁSICO", "INTERMEDIÁRIO", "AVANÇADO"])

    def test_cada_resposta_tem_o_seu_espaco(self):
        chaves = self._por_chave(ficha.perguntas_da_ficha(self.pdf))
        nascimento, idade = chaves["data_nascimento"].areas[0], chaves["idade"].areas[0]
        self.assertLess(nascimento[2], 330)  # Termina antes de 'Idade:'
        self.assertLess(idade[2], 440)  # E 'Idade:' antes de 'Sexo:'
        self.assertEqual(len(chaves["formacao"].areas), 2)  # A linha de baixo, sem texto, é a continuação
        self.assertEqual(len(chaves["local_data"].areas), 4)
        self.assertEqual(chaves["turno"].texto, "Estuda atualmente? Horário/Turno:")

    def test_a_parte_da_empresa_fica_de_fora(self):
        self.assertFalse(any("Avaliador" in p.texto for p in ficha.perguntas_da_ficha(self.pdf)))

    def test_pdf_sem_texto_nao_tem_perguntas(self):
        escritor = PdfWriter()
        escritor.add_blank_page(595, 842)
        caminho = os.path.join(self.pasta.name, "foto.pdf")
        with open(caminho, "wb") as arquivo:
            escritor.write(arquivo)
        self.assertEqual(ficha.perguntas_da_ficha(caminho), [])


class TestDadosDoCurriculo(unittest.TestCase):
    def test_tira_contatos_cidade_empregos_e_formacao(self):
        dados = ficha.dados_do_curriculo(CURRICULO)
        self.assertEqual((dados["telefone"], dados["email"], dados["linkedin"], dados["cidade"]),
                         ("(61) 90000-0000", "maria.teste@example.com", "linkedin.com/in/maria-teste", "Taguatinga – DF"))
        self.assertEqual(dados["empregos"], [{"cargo": "Auxiliar Administrativo", "empresa": "Loja Exemplo", "tempo": "Jan 2024 – Mar 2025"},
                                             {"cargo": "Monitora de Informática", "empresa": "Escola Exemplo", "tempo": "2023"}])
        self.assertEqual(dados["formacao"], ["Bacharelado em Sistemas de Informação – Faculdade Exemplo (5º semestre – em andamento)",
                                             "Ensino Médio Completo – Colégio Exemplo"])
        self.assertTrue(dados["estuda"])
        self.assertEqual(dados["ferramentas"], "Git/GitHub, VS Code")

    def test_curriculo_vazio(self):
        dados = ficha.dados_do_curriculo("")
        self.assertEqual((dados["empregos"], dados["formacao"], dados["estuda"]), ([], [], False))

    def test_idade(self):
        self.assertEqual(ficha.idade("15/03/2004", date(2026, 11, 18)), "22")
        self.assertEqual(ficha.idade("20/12/2004", date(2026, 11, 18)), "21")
        self.assertEqual(ficha.idade("2004", date(2026, 11, 18)), "")


class TestRespostasSugeridas(Base):
    def test_so_o_que_os_seus_dados_dizem(self):
        chaves = self._por_chave(self._perguntas())
        self.assertEqual(chaves["nome"].resposta, "Maria Silva Souza")
        self.assertEqual(chaves["telefone"].resposta, "(61) 90000-0000")
        self.assertEqual(chaves["email"].resposta, "maria.teste@example.com")
        self.assertEqual(chaves["vaga"].resposta, "Auxiliar de Escritório")
        self.assertEqual(chaves["estuda"].resposta, "Sim")
        self.assertEqual((chaves["empresa_1"].resposta, chaves["cargo_2"].resposta), ("Loja Exemplo", "Monitora de Informática"))
        self.assertEqual(chaves["local_data"].resposta, "Taguatinga|18|novembro|2026")
        for chave in ("sexo", "data_nascimento", "idade", "turno", "nivel:Word", "assinatura"):  # O app não sabe: fica com você
            self.assertEqual(chaves[chave].resposta, "", chave)

    def test_seus_dados_das_configuracoes_vem_primeiro(self):
        chaves = self._por_chave(self._perguntas({"minha_data_nascimento": "15/03/2004", "meu_telefone": "(61) 90000-9999",
                                                  "minha_disponibilidade": "imediata"}))
        self.assertEqual((chaves["data_nascimento"].resposta, chaves["idade"].resposta, chaves["telefone"].resposta),
                         ("15/03/2004", "22", "(61) 90000-9999"))

    def test_faltando(self):
        faltam = {p.chave for p in ficha.faltando(self._perguntas())}
        self.assertIn("sexo", faltam)
        self.assertNotIn("nome", faltam)


class TestCopiaPreenchida(Base):
    def test_grava_ao_lado_com_campos_editaveis(self):
        destino = ficha.gerar(self.pdf, self._perguntas())
        self.assertEqual(os.path.basename(destino), "Ficha da Empresa - preenchida.pdf")
        campos = {nome: str(campo.get("/V") or "") for nome, campo in PdfReader(destino).get_fields().items()}
        valores = set(campos.values())
        self.assertIn("Maria Silva Souza", valores)
        self.assertIn("(61) 90000-0000", valores)
        self.assertIn("Taguatinga", valores)
        self.assertEqual(campos[next(n for n in campos if "Estuda atualmente? Sim" in n)], "X")
        self.assertEqual(campos[next(n for n in campos if "Estuda atualmente? Não" in n)], "")
        self.assertTrue(any(n.endswith("Sexo: F") and v == "" for n, v in campos.items()))  # Em branco, mas existe: dá para marcar no navegador
        self.assertFalse(any("–" in v for v in valores))  # O travessão vira hífen
        self.assertIsNone(PdfReader(self.pdf).get_fields())  # O original não mudou

    def test_formacao_continua_na_linha_de_baixo(self):
        destino = ficha.gerar(self.pdf, self._perguntas())
        campos = {nome: str(campo.get("/V") or "") for nome, campo in PdfReader(destino).get_fields().items()}
        linha1 = campos[next(n for n in campos if "formação" in n and n.endswith(" 1"))]
        linha2 = campos[next(n for n in campos if "formação" in n and n.endswith(" 2"))]
        self.assertTrue(linha1.startswith("Bacharelado em Sistemas de Informação"))
        self.assertNotIn("(5º", linha1)  # O que está entre parênteses não se quebra no meio
        self.assertIn("Ensino Médio Completo", linha2)

    def test_a_segunda_copia_nao_apaga_a_primeira(self):
        primeira = ficha.gerar(self.pdf, self._perguntas())
        segunda = ficha.gerar(self.pdf, self._perguntas())
        self.assertNotEqual(primeira, segunda)
        self.assertTrue(segunda.endswith("preenchida (2).pdf"))

    def test_ficha_que_ja_tem_campos(self):  # Ficha feita para preencher no computador: o app usa os campos dela
        escritor = PdfWriter()
        escritor.add_blank_page(595, 842)
        vazia = os.path.join(self.pasta.name, "vazia.pdf")
        with open(vazia, "wb") as arquivo:
            escritor.write(arquivo)
        gravador = ficha._Gravador(vazia)
        gravador.campo(0, "Nome completo", (100, 700, 400, 715), "", 10)
        com_campos = gravador.salvar(os.path.join(self.pasta.name, "com_campos.pdf"))
        perguntas = ficha.sugerir(ficha.perguntas_da_ficha(com_campos), ficha.meus_dados(dados_perfil=PERFIL, cfg={}, texto_cv=CURRICULO))
        self.assertEqual([(p.texto, p.chave, p.resposta) for p in perguntas], [("Nome completo", "nome", "Maria Silva Souza")])
        destino = ficha.gerar(com_campos, perguntas)
        self.assertEqual(str(PdfReader(destino).get_fields()["Nome completo"].get("/V")), "Maria Silva Souza")


class TestTelaDaFicha(Base):
    def setUp(self):
        super().setUp()
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def _abrir(self):
        dados = ficha.meus_dados(dados_perfil=PERFIL, cfg={}, texto_cv=CURRICULO, hoje=date(2026, 11, 18))
        with mock.patch.object(ficha, "meus_dados", return_value=dados):
            return ficha_gui.abrir(self.root, caminho=self.pdf)

    def test_voce_completa_e_o_app_guarda_os_seus_dados(self):
        tela = self._abrir()
        campos = {p.chave: variavel for p, variavel in tela["campos"]}
        campos["data_nascimento"].set("15/03/2004")
        campos["sexo"].set("F")
        with mock.patch.object(ficha_gui.messagebox, "askyesno", return_value=False), mock.patch.object(ficha_gui, "print_log"):
            destino = tela["gerar"]()
        valores = {nome: str(campo.get("/V") or "") for nome, campo in PdfReader(destino).get_fields().items()}
        self.assertIn("15/03/2004", valores.values())
        self.assertEqual(valores[next(n for n in valores if n.endswith("Sexo: F"))], "X")
        self.assertEqual(config_mgr.get_config()["minha_data_nascimento"], "15/03/2004")  # Para a próxima ficha
        self.assertEqual(config_mgr.get_config()["meu_telefone"], "(61) 90000-0000")

    def test_sem_guardar_nada_fica_nos_seus_dados(self):
        tela = self._abrir()
        tela["guardar"].set(False)
        with mock.patch.object(ficha_gui.messagebox, "askyesno", return_value=False), mock.patch.object(ficha_gui, "print_log"):
            tela["gerar"]()
        self.assertEqual(config_mgr.get_config()["meu_telefone"], "")

    def test_cidade_e_data_na_tela(self):
        pergunta = ficha.Pergunta(0, "Cidade e data", "local_data", resposta="Taguatinga|18|novembro|2026")
        self.assertEqual(ficha_gui.texto_da_resposta(pergunta), "Taguatinga, 18 de novembro de 2026")
        self.assertEqual(ficha_gui.resposta_do_texto(pergunta, "Ceilândia, 19 de novembro de 2026"), "Ceilândia|19|novembro|2026")

    def test_pdf_que_nao_e_ficha(self):
        escritor = PdfWriter()
        escritor.add_blank_page(595, 842)
        caminho = os.path.join(self.pasta.name, "foto.pdf")
        with open(caminho, "wb") as arquivo:
            escritor.write(arquivo)
        with mock.patch.object(ficha_gui.messagebox, "showinfo") as aviso:
            self.assertIsNone(ficha_gui.abrir(self.root, caminho=caminho))
        self.assertIn("foto", aviso.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
