"""Bancos de questões de treino da CompTIA A+ e da CompTIA Network+ (módulos só de dados): o formato inteiro, o espalhamento das letras certas e
textos sem site, preço, contato, número longo nem versão do app. O teste só lê os dois módulos: não abre janela, banco de dados nem internet.
No fim, quebra cópias dos bancos de propósito para provar que o validador pega cada defeito."""
import ast
import os
import re
import sys
import unicodedata
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # Como o tests/apoio.py: o teste roda de dentro da pasta tests

import modules.cert_a_plus as cert_a_plus  # noqa: E402
import modules.cert_network_plus as cert_network_plus  # noqa: E402

BANCOS = (cert_a_plus, cert_network_plus)
QUESTOES, MIN_POR_DOMINIO, LETRAS_MIN, LETRAS_MAX = 40, 5, 0.20, 0.30
MAX_CERTA_MAIS_LONGA = 14  # Quando a certa é quase sempre a mais comprida, quem decora esse truque acerta sem estudar
FRASES = re.compile(r"[.!?](?:\s|$)")  # shortcut: frase = ponto final seguido de espaço; abreviação com ponto ('ex.') contaria a mais, trocar a contagem se o banco passar a usá-las
OPCAO_TIPO_TODAS = re.compile(r"\b(?:todas|todos|nenhuma|nenhum|ambas|ambos|as duas|os dois)\b[^.?]{0,25}\b(?:anteriores|acima|alternativas|opcoes|respostas|corretas?|certas?)\b")
LETRA_NO_PORQUE = re.compile(r"\b(?:alternativa|letra|opcao|item)\s+[a-d]\b")  # Quem monta a prova pode embaralhar as alternativas: o porquê não pode citar letras
LETRA_DE_LISTA = re.compile(r"^[a-d][).:-]\s")  # As letras A a D são postas na tela, não escritas no banco
# Tudo conferido no texto sem acento e em minúsculas
SITE = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|org|net|gov|edu|br|io|dev)\b")  # shortcut: só os finais mais comuns de site, acrescentar outros se aparecerem
PRECO = re.compile(r"\$|€|£|\bpreco|\bdolar")
CONTATO = re.compile(r"@|\b[a-z]:\\")
NUMERO_LONGO = re.compile(r"\d{9,}")
VERSAO_DO_APP = re.compile(r"\b5\.0\.\d+")


def _normal(texto):
    """Minúsculas, sem acento e sem espaço sobrando: para comparar e procurar."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def _problemas_de_texto(onde, texto):
    norma = _normal(texto)
    regras = (("endereço de site", SITE), ("preço", PRECO), ("e-mail ou caminho do computador", CONTATO), ("número com 9 dígitos ou mais", NUMERO_LONGO),
              ("número de versão", VERSAO_DO_APP))
    return [f"{onde}: {defeito}" for defeito, padrao in regras if padrao.search(norma)]


def _problemas_da_questao(n, q, quantos_dominios):
    if not (isinstance(q, tuple) and len(q) == 5):
        return [f"questão {n}: tem que ser uma tupla de 5 itens"]
    dominio, enunciado, alternativas, certa, porque = q
    achados = []
    if type(dominio) is not int or not 0 <= dominio < quantos_dominios:
        achados.append(f"questão {n}: domínio inexistente ({dominio!r})")
    if not (isinstance(enunciado, str) and 10 <= len(enunciado) <= 170):
        achados.append(f"questão {n}: enunciado vazio ou comprido demais")
    if not (isinstance(alternativas, tuple) and len(alternativas) == 4 and all(isinstance(a, str) and 1 <= len(a.strip()) <= 120 for a in alternativas)):
        return achados + [f"questão {n}: tem que ter 4 alternativas de texto, de até 120 letras"]
    if len({_normal(a) for a in alternativas}) != 4:
        achados.append(f"questão {n}: alternativas repetidas")
    if type(certa) is not int or not 0 <= certa <= 3:
        achados.append(f"questão {n}: índice da certa fora de 0 a 3 ({certa!r})")
    if not (isinstance(porque, str) and 1 <= len(FRASES.findall(porque)) <= 3 and len(porque) <= 600):
        achados.append(f"questão {n}: o porquê tem que ter de 1 a 3 frases")
    if any(OPCAO_TIPO_TODAS.search(_normal(t)) for t in (enunciado, *alternativas)):
        achados.append(f"questão {n}: alternativa do tipo 'todas as anteriores'")
    if any(LETRA_DE_LISTA.match(_normal(a)) for a in alternativas):
        achados.append(f"questão {n}: alternativa começa com letra de lista")
    if isinstance(porque, str) and LETRA_NO_PORQUE.search(_normal(porque)):
        achados.append(f"questão {n}: o porquê cita a letra de uma alternativa")
    for texto in (enunciado, *alternativas, porque):
        achados += _problemas_de_texto(f"questão {n}", str(texto))
    return achados


def problemas(cert):
    """Tudo o que está fora do combinado em um banco (lista vazia = banco bom)."""
    dominios, questoes = cert["dominios"], cert["questoes"]
    if not (isinstance(dominios, tuple) and 4 <= len(dominios) <= 6 and all(isinstance(d, str) and d.strip() for d in dominios) and len(set(dominios)) == len(dominios)):
        return ["domínios: de 4 a 6 nomes diferentes, em tupla"]
    achados = [] if len(questoes) == QUESTOES else [f"{len(questoes)} questões em vez de {QUESTOES}"]
    if not (isinstance(cert["nome"], str) and cert["nome"].strip()) or len(FRASES.findall(cert["para_quem"])) != 1:
        achados.append("nome vazio ou 'para quem' que não é uma frase só")
    for onde, texto in (("nome", cert["nome"]), ("para quem", cert["para_quem"]), *(("domínio", d) for d in dominios)):
        achados += _problemas_de_texto(onde, texto)
    for n, q in enumerate(questoes, 1):
        achados += _problemas_da_questao(n, q, len(dominios))
    validas = [q for q in questoes if isinstance(q, tuple) and len(q) == 5]
    enunciados = Counter(_normal(str(q[1])) for q in validas)
    achados += [f"enunciado repetido: {e[:40]}" for e, vezes in enunciados.items() if vezes > 1]
    por_dominio, letras = Counter(q[0] for q in validas), Counter(q[3] for q in validas)
    achados += [f"domínio {d} tem só {por_dominio[d]} questões (o mínimo é {MIN_POR_DOMINIO})" for d in range(len(dominios)) if por_dominio[d] < MIN_POR_DOMINIO]
    achados += [f"a letra {'ABCD'[i]} é a certa em {letras[i]} de {len(validas)} questões (o combinado é de 20% a 30%)" for i in range(4)
                if not LETRAS_MIN <= letras[i] / max(len(validas), 1) <= LETRAS_MAX]
    return achados


def quebrar(cert, mexer):
    """Cópia do banco com um defeito: mexer(lista de questões, cada uma em lista) estraga o que quiser."""
    questoes = [list(q) for q in cert["questoes"]]
    mexer(questoes)
    return {**cert, "questoes": tuple(tuple(q) for q in questoes)}


def _estragar_alternativas(q, novas):
    q[2] = tuple(novas)


def _dominio_fraco(qs):
    for q in [q for q in qs if q[0] == 0][MIN_POR_DOMINIO - 1:]:
        q[0] = 1  # O domínio 0 fica com só 4 questões


def _tudo_letra_a(qs):
    for q in qs:
        q[3] = 0


# (o que foi estragado, como estragar, pedaço da mensagem que o validador tem que dar). Textos feitos em pedaços: nenhum arquivo daqui tem endereço, preço ou versão de verdade
DEFEITOS = (
    ("39 questões", lambda qs: qs.pop(), "39 questões"),
    ("duas alternativas iguais", lambda qs: _estragar_alternativas(qs[0], (qs[0][2][0], qs[0][2][0], qs[0][2][2], qs[0][2][3])), "alternativas repetidas"),
    ("só três alternativas", lambda qs: _estragar_alternativas(qs[1], qs[1][2][:3]), "4 alternativas"),
    ("índice da certa 4", lambda qs: qs[2].__setitem__(3, 4), "índice da certa"),
    ("domínio que não existe", lambda qs: qs[3].__setitem__(0, 9), "domínio inexistente"),
    ("domínio com 4 questões", _dominio_fraco, "tem só"),
    ("todas as certas na letra A", _tudo_letra_a, "a letra A é a certa"),
    ("enunciado repetido", lambda qs: qs[5].__setitem__(1, qs[4][1]), "enunciado repetido"),
    ("'todas as anteriores'", lambda qs: _estragar_alternativas(qs[6], (*qs[6][2][:3], "Todas as anteriores")), "todas as anteriores"),
    ("letra de lista na alternativa", lambda qs: _estragar_alternativas(qs[7], ("B) " + qs[7][2][0], *qs[7][2][1:])), "letra de lista"),
    ("porquê vazio", lambda qs: qs[8].__setitem__(4, ""), "de 1 a 3 frases"),
    ("porquê que cita a letra", lambda qs: qs[9].__setitem__(4, qs[9][4] + " A alternativa B está errada."), "cita a letra"),
    ("preço", lambda qs: qs[10].__setitem__(4, qs[10][4] + " Custa R" + "$ 10."), "preço"),
    ("número de 9 dígitos", lambda qs: qs[11].__setitem__(4, qs[11][4] + " Código " + "1" * 9 + "."), "9 dígitos"),
    ("número de versão do app", lambda qs: qs[12].__setitem__(4, qs[12][4] + " Versão 5.0." + "7."), "número de versão"),
    ("endereço de site", lambda qs: qs[13].__setitem__(1, qs[13][1] + " Veja www" + ".exemplo" + ".com"), "endereço de site"),
    ("e-mail", lambda qs: qs[14].__setitem__(4, qs[14][4] + " Escreva para fulano" + "@" + "exemplo.com."), "e-mail"),
)


class TestBancosDeCertificacao(unittest.TestCase):
    def test_os_dois_bancos_estao_no_formato_combinado(self):
        for modulo in BANCOS:
            with self.subTest(modulo.__name__):
                self.assertEqual(problemas(modulo.CERTIFICACAO), [])

    def test_chaves_id_e_nome(self):
        for modulo in BANCOS:
            with self.subTest(modulo.__name__):
                cert = modulo.CERTIFICACAO
                self.assertEqual(set(cert), {"id", "nome", "para_quem", "dominios", "questoes"})
                self.assertEqual(cert["id"], modulo.__name__.rsplit(".", 1)[-1].removeprefix("cert_"))  # O id é o nome do arquivo sem o 'cert_'
        self.assertEqual([m.CERTIFICACAO["nome"] for m in BANCOS], ["CompTIA A+", "CompTIA Network+"])

    def test_quarenta_questoes_e_pelo_menos_cinco_por_dominio(self):
        for modulo in BANCOS:
            with self.subTest(modulo.__name__):
                cert = modulo.CERTIFICACAO
                self.assertEqual(len(cert["questoes"]), QUESTOES)
                self.assertTrue(4 <= len(cert["dominios"]) <= 6)
                por_dominio = Counter(q[0] for q in cert["questoes"])
                self.assertEqual(sorted(por_dominio), list(range(len(cert["dominios"]))))
                self.assertGreaterEqual(min(por_dominio.values()), MIN_POR_DOMINIO)

    def test_cada_letra_certa_entre_20_e_30_por_cento(self):
        for modulo in BANCOS:
            with self.subTest(modulo.__name__):
                letras = Counter(q[3] for q in modulo.CERTIFICACAO["questoes"])
                self.assertEqual(sorted(letras), [0, 1, 2, 3])
                for i in range(4):
                    self.assertTrue(LETRAS_MIN <= letras[i] / QUESTOES <= LETRAS_MAX, (modulo.__name__, "ABCD"[i], letras[i]))

    def test_enunciados_unicos_nos_dois_bancos(self):
        todos = [_normal(q[1]) for m in BANCOS for q in m.CERTIFICACAO["questoes"]]
        self.assertEqual(len(set(todos)), 2 * QUESTOES)

    def test_a_certa_nao_e_sempre_a_alternativa_mais_comprida(self):
        for modulo in BANCOS:
            with self.subTest(modulo.__name__):
                mais_longa = sum(1 for _, _, alts, certa, _ in modulo.CERTIFICACAO["questoes"]
                                 if len(alts[certa]) > max(len(a) for i, a in enumerate(alts) if i != certa))
                self.assertLessEqual(mais_longa, MAX_CERTA_MAIS_LONGA)

    def test_modulo_so_de_dados_com_a_descricao_no_topo(self):
        for modulo in BANCOS:
            with self.subTest(modulo.__name__):
                with open(modulo.__file__, encoding="utf-8") as arquivo:
                    fonte = arquivo.read()
                arvore = ast.parse(fonte)
                descricao = " ".join((ast.get_docstring(arvore) or "").split())
                self.assertIn("questões PRÓPRIAS", descricao)
                self.assertIn("Não são questões reais de prova", descricao)
                self.assertIn("confira o guia de objetivos atual no site oficial", descricao)
                self.assertEqual([type(no).__name__ for no in arvore.body], ["Expr", "Assign"])  # Só a descrição e a CERTIFICACAO: nada de import, função ou classe
                self.assertEqual(_problemas_de_texto("arquivo", fonte), [])  # Comentários e descrição também

    def test_o_validador_pega_cada_defeito_feito_de_proposito(self):
        for modulo in BANCOS:
            for defeito, mexer, pedaco in DEFEITOS:
                with self.subTest(modulo.__name__, defeito=defeito):
                    achados = problemas(quebrar(modulo.CERTIFICACAO, mexer))
                    self.assertTrue(any(pedaco in a for a in achados), achados)

    def test_o_banco_de_verdade_nao_muda_quando_se_quebra_uma_copia(self):
        antes = [problemas(m.CERTIFICACAO) for m in BANCOS]
        quebrar(cert_a_plus.CERTIFICACAO, lambda qs: qs.pop())
        self.assertEqual(antes, [problemas(m.CERTIFICACAO) for m in BANCOS])
        self.assertEqual(len(cert_a_plus.CERTIFICACAO["questoes"]), QUESTOES)


if __name__ == "__main__":
    unittest.main()
