"""Formato dos dois bancos de questões de treino de certificação (CompTIA Security+ e Microsoft AZ-900, 40 questões cada): os campos, os domínios, as 4 alternativas
diferentes, a letra certa bem espalhada e os textos sem endereço de site, preço, número comprido nem número de versão. O conferidor também é provado com bancos
quebrados de propósito (só na memória). Só lê dados: sem janela, sem o banco do app, sem internet e sem IA."""
import os
import re
import sys
import unittest
from collections import Counter

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import modules.cert_az900 as az900  # noqa: E402
import modules.cert_security_plus as security_plus  # noqa: E402

TOTAL = 40
MIN_POR_DOMINIO = 5
CHAVES = {"id", "nome", "para_quem", "dominios", "questoes"}
SITE = re.compile(r"(?i)https?:|www\.|\b[\w-]+\.(?:com|org|net|br|io|edu|gov|dev|app|ai)\b")
PRECO = re.compile(r"(?i)R\$|US\$|\$|€|£|\bUSD\b|\bBRL\b|\b(?:reais|dólares|dolares|euros)\b")
VERSAO = re.compile(r"\b\d+\.\d+\.\w+")
TODAS = re.compile(r"(?i)\banteriores\b|\b(?:todas|nenhuma)\s+(?:as|das)\s+(?:alternativas|opções|opcoes|acima)\b")
PROIBIDOS = (("endereço de site", SITE), ("preço", PRECO), ("número de versão", VERSAO), ("'todas as anteriores'", TODAS))
VERSAO_DE_EXEMPLO = ".".join("123")  # Montada aqui para o arquivo de teste não ter nenhum número de versão escrito
BANCOS = ((security_plus, "security_plus", "CompTIA Security+"), (az900, "az900", "Microsoft Azure Fundamentals (AZ-900)"))


def texto_ok(valor):
    """Texto de verdade: não vazio e sem espaço sobrando nas pontas."""
    return isinstance(valor, str) and valor != "" and valor == valor.strip()


def numero_comprido(texto):
    """9 ou mais dígitos seguidos, mesmo com espaço, ponto ou traço no meio: a faxina de privacidade os confunde com CPF ou telefone."""
    return bool(re.search(r"\d{9,}", re.sub(r"(?<=\d)[ .\-/](?=\d)", "", texto)))


def erros_do_banco(cert, id_do_arquivo):
    """Tudo o que está fora do formato do banco, em frases curtas. Lista vazia = banco certo."""
    if not isinstance(cert, dict) or set(cert) != CHAVES:
        return ["as chaves do banco devem ser id, nome, para_quem, dominios e questoes"]
    erros = []
    if cert["id"] != id_do_arquivo:
        erros.append("o id do banco é diferente do nome do arquivo")
    for chave in ("nome", "para_quem"):
        if not texto_ok(cert[chave]):
            erros.append(f"{chave} vazio")
    dominios, questoes = cert["dominios"], cert["questoes"]
    if not 4 <= len(dominios) <= 6 or not all(map(texto_ok, dominios)) or len(set(dominios)) != len(dominios):
        erros.append("os domínios devem ser de 4 a 6 nomes diferentes")
    if len(questoes) != TOTAL:
        erros.append(f"{len(questoes)} questões em vez de {TOTAL}")
    por_dominio, letras, enunciados = Counter(), Counter(), Counter()
    for n, questao in enumerate(questoes, 1):
        if len(questao) != 5:
            erros.append(f"questão {n}: deve ter 5 partes")
            continue
        dominio, enunciado, alternativas, certa, porque = questao
        if type(dominio) is not int or not 0 <= dominio < len(dominios):
            erros.append(f"questão {n}: domínio inválido")
        else:
            por_dominio[dominio] += 1
        if not texto_ok(enunciado):
            erros.append(f"questão {n}: enunciado vazio")
        enunciados[enunciado] += 1
        if not isinstance(alternativas, (tuple, list)) or len(alternativas) != 4 or not all(map(texto_ok, alternativas)):
            erros.append(f"questão {n}: precisa de 4 alternativas com texto")
            alternativas = ()
        elif len({a.lower() for a in alternativas}) != 4:
            erros.append(f"questão {n}: alternativas repetidas")
        if type(certa) is not int or not 0 <= certa <= 3:
            erros.append(f"questão {n}: índice da certa fora de 0 a 3")
        else:
            letras[certa] += 1
        if not texto_ok(porque):
            erros.append(f"questão {n}: sem o porquê")
        for texto in (enunciado, porque, *alternativas):
            if not isinstance(texto, str):
                continue
            erros.extend(f"questão {n}: {nome}" for nome, padrao in PROIBIDOS if padrao.search(texto))
            if numero_comprido(texto):
                erros.append(f"questão {n}: número de 9 ou mais dígitos")
    erros.extend(f"enunciado repetido: {e!r}" for e, vezes in enunciados.items() if vezes > 1)
    erros.extend(f"o domínio {d} tem {por_dominio[d]} questões (mínimo {MIN_POR_DOMINIO})" for d in range(len(dominios)) if por_dominio[d] < MIN_POR_DOMINIO)
    total = len(questoes)
    erros.extend(f"a letra {'ABCD'[i]} é a certa em {letras[i]} de {total} questões (o certo é de 20% a 30%)"
                 for i in range(4) if not 2 * total <= 10 * letras[i] <= 3 * total)
    return erros


def copia(cert):
    """Cópia que o teste pode estragar: as questões e as alternativas viram listas."""
    return {**cert, "questoes": [[q[0], q[1], list(q[2]), q[3], q[4]] for q in cert["questoes"]]}


def banco_de_exemplo():
    """Um banco certo e fácil de montar (5 domínios de 8 questões, cada letra certa 10 vezes), para provar o conferidor sem depender dos bancos reais."""
    questoes = [[n // 8, f"Enunciado {n}?", [f"Alternativa {n}{letra}" for letra in "ABCD"], n % 4, f"Porque {n}."] for n in range(TOTAL)]
    return {"id": "exemplo", "nome": "Exemplo", "para_quem": "Quem testa o conferidor.", "dominios": ("a", "b", "c", "d", "e"), "questoes": questoes}


def trocar(questoes, n, parte, valor):
    questoes[n][parte] = valor


def juntar(questoes, n, parte, texto):
    questoes[n][parte] += texto


def concentrar_letras(questoes):
    for q in questoes:
        q[3] = 0


def mover_dominio(questoes, de, para):
    for q in questoes:
        if q[0] == de:
            q[0] = para


# (o que se estraga, como se estraga, o pedaço da mensagem de erro que o conferidor tem de dar)
DEFEITOS = (
    ("39 questões", lambda qs: qs.pop(), "39 questões em vez de 40"),
    ("alternativas iguais", lambda qs: trocar(qs, 3, 2, [qs[3][2][0]] * 2 + qs[3][2][2:]), "questão 4: alternativas repetidas"),
    ("só 3 alternativas", lambda qs: trocar(qs, 3, 2, qs[3][2][:3]), "questão 4: precisa de 4 alternativas"),
    ("certa fora de 0 a 3", lambda qs: trocar(qs, 5, 3, 4), "questão 6: índice da certa fora de 0 a 3"),
    ("domínio que não existe", lambda qs: trocar(qs, 5, 0, 9), "questão 6: domínio inválido"),
    ("domínio com poucas questões", lambda qs: mover_dominio(qs, 3, 0), "o domínio 3 tem 0 questões"),
    ("todas as certas na letra A", concentrar_letras, "a letra A é a certa em 40 de 40"),
    ("enunciado repetido", lambda qs: trocar(qs, 1, 1, qs[0][1]), "enunciado repetido"),
    ("porquê vazio", lambda qs: trocar(qs, 0, 4, ""), "questão 1: sem o porquê"),
    ("'todas as anteriores'", lambda qs: trocar(qs, 0, 2, qs[0][2][:3] + ["Todas as anteriores"]), "questão 1: 'todas as anteriores'"),
    ("endereço de site", lambda qs: juntar(qs, 0, 1, " Veja https://exemplo.test"), "questão 1: endereço de site"),
    ("preço", lambda qs: juntar(qs, 0, 4, " Custa 10 reais."), "questão 1: preço"),
    ("número de 9 dígitos", lambda qs: juntar(qs, 0, 4, " Código " + "9" * 9 + "."), "questão 1: número de 9 ou mais dígitos"),
    ("número de versão", lambda qs: juntar(qs, 0, 4, " Versão " + VERSAO_DE_EXEMPLO + "."), "questão 1: número de versão"),
)


class TestFormatoDosBancos(unittest.TestCase):
    def test_cada_modulo_tem_o_id_e_o_nome_do_seu_arquivo(self):
        for modulo, id_, nome in BANCOS:
            with self.subTest(id_):
                self.assertEqual(modulo.__name__, "modules.cert_" + id_)
                self.assertEqual((modulo.CERTIFICACAO["id"], modulo.CERTIFICACAO["nome"]), (id_, nome))

    def test_os_dois_bancos_estao_no_formato(self):
        for modulo, id_, _ in BANCOS:
            with self.subTest(id_):
                self.assertEqual(erros_do_banco(modulo.CERTIFICACAO, id_), [])

    def test_quarenta_questoes_com_a_certa_espalhada(self):
        for modulo, id_, _ in BANCOS:
            with self.subTest(id_):
                questoes = modulo.CERTIFICACAO["questoes"]
                self.assertEqual(len(questoes), TOTAL)
                letras = Counter(q[3] for q in questoes)
                self.assertEqual(sorted(letras), [0, 1, 2, 3])
                self.assertTrue(all(8 <= vezes <= 12 for vezes in letras.values()), letras)  # De 20% a 30% de 40 questões
                self.assertTrue(all(len(q[2]) == 4 and len(set(q[2])) == 4 for q in questoes))

    def test_o_modulo_diz_que_sao_questoes_proprias(self):
        for modulo, id_, _ in BANCOS:
            with self.subTest(id_):
                texto = " ".join(modulo.__doc__.split())  # Sem quebras de linha no meio das frases
                self.assertIn("PRÓPRIAS", texto)
                self.assertIn("não são questões da prova oficial", texto)


class TestOConferidorPegaOsDefeitos(unittest.TestCase):
    def test_o_banco_de_exemplo_esta_certo(self):
        self.assertEqual(erros_do_banco(banco_de_exemplo(), "exemplo"), [])
        self.assertEqual(erros_do_banco(copia(banco_de_exemplo()), "exemplo"), [])  # A cópia sem defeito continua certa

    def test_cada_defeito_e_apontado(self):
        for defeito, estragar, esperado in DEFEITOS:
            with self.subTest(defeito):
                cert = copia(banco_de_exemplo())
                estragar(cert["questoes"])
                erros = erros_do_banco(cert, "exemplo")
                self.assertTrue(any(esperado in erro for erro in erros), (esperado, erros))

    def test_id_diferente_do_arquivo_e_campos_vazios_sao_apontados(self):
        cert = banco_de_exemplo()
        self.assertIn("o id do banco é diferente do nome do arquivo", erros_do_banco(cert, "az900"))
        self.assertIn("nome vazio", erros_do_banco({**cert, "nome": " "}, "exemplo"))
        self.assertIn("os domínios devem ser de 4 a 6 nomes diferentes", erros_do_banco({**cert, "dominios": ("a", "a", "b", "c")}, "exemplo"))
        self.assertEqual(len(erros_do_banco({"id": "exemplo"}, "exemplo")), 1)

    def test_numero_comprido_vale_com_separadores_no_meio(self):
        grupo = "123"  # Os exemplos são montados aqui para o próprio arquivo de teste não ter nenhum número comprido escrito
        self.assertTrue(numero_comprido("9" * 9))
        self.assertTrue(numero_comprido(" ".join([grupo] * 3)))
        self.assertTrue(numero_comprido(".".join([grupo] * 3)))
        self.assertFalse(numero_comprido("3-2-1 e 90 dias, 40 questões"))


if __name__ == "__main__":
    unittest.main()
