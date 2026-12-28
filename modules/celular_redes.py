"""Celular: Calculadora de redes. Calcular um endereço com máscara (rede, broadcast, hosts úteis, binário), dividir um bloco em sub-redes (iguais ou uma
por setor, VLSM) e treinar com exercícios sorteados. O exercício do treino se refaz a partir de uma semente que vai e volta no botão."""
import random

import modules.calculadora_de_redes as redes
import modules.celular_telas as t

ID = "redes"
TITULO = "🧮 Calculadora de redes"
RESUMO = "Digite 192.168.10.37/26 e veja rede, broadcast, hosts úteis e binário; divida um bloco em sub-redes e treine para a prova técnica."
MAX_SEMENTE = 10 ** 9
MAX_LINHAS_NA_TELA = 100  # shortcut: a tela mostra até 100 sub-redes (a cópia leva até 20 mil letras); subir se alguém precisar de mais


def _principal(endereco="192.168.10.37/26", resultado=None, aviso=None):
    blocos = [aviso] if aviso else []
    blocos += [t.texto("Escreva um endereço com a máscara: 192.168.10.37/26 ou 192.168.10.37 255.255.255.192."), t.campo("endereco", "Endereço e máscara", endereco),
               t.botao("🧮 Calcular", "calcular")]
    if resultado:
        blocos += [t.tabela(("O quê", "Valor"), redes.campos(resultado)), t.copiar("📋 Copiar o resultado", redes.texto_do_calculo(resultado))]
    blocos.append(t.opcoes(t.opcao("✂ Dividir em sub-redes", "dividir"), t.opcao("🏋 Treinar", "treinar"), em_linha=True))
    return t.tela(TITULO, *blocos, manter=bool(resultado or aviso))


def _dividir(bloco="192.168.0.0/24", quantidade="4", setores="Vendas 100\nTI 50\nRH 25", resultado=None, aviso=None):
    blocos = [aviso] if aviso else []
    blocos += [t.botao("← Calculadora", "abrir"), t.secao("Dividir um bloco em sub-redes"), t.campo("bloco", "Bloco (ex.: 192.168.0.0/24)", bloco),
               t.campo("quantidade", "Quantas sub-redes iguais?", quantidade), t.botao("✂ Dividir em iguais", "iguais"),
               t.campo("setores", "Ou um setor por linha: o nome e quantos hosts", setores, linhas=4), t.botao("✂ Uma sub-rede por setor (VLSM)", "vlsm")]
    if resultado:
        linhas = redes.linhas_da_divisao(resultado)
        blocos += [t.tabela(redes.CABECALHO, linhas[:MAX_LINHAS_NA_TELA]), t.texto("\n".join(resultado.avisos)), t.copiar("📋 Copiar a tabela", redes.texto_da_divisao(resultado))]
        if len(linhas) > MAX_LINHAS_NA_TELA:
            blocos.append(t.texto(f"A tela mostra as primeiras {MAX_LINHAS_NA_TELA} de {len(linhas)} sub-redes; o botão Copiar leva a tabela toda."))
    return t.tela(TITULO, *blocos, manter=bool(resultado or aviso))


def _treino(semente, aviso=None, resposta=""):
    ex = redes.gerar_exercicio(random.Random(semente))
    acertos, erros = redes.placar()
    blocos = [aviso] if aviso else []
    blocos += [t.botao("← Calculadora", "abrir"), t.texto(f"Placar: {acertos} acerto(s) e {erros} erro(s)."), t.secao(ex.pergunta), t.texto(ex.formato),
               t.campo("resposta", "Sua resposta", resposta),
               t.opcoes(t.opcao("✔ Conferir", "conferir", s=semente), t.opcao("🎲 Outro exercício", "treinar"), em_linha=True)]
    return t.tela(TITULO, *blocos, manter=bool(aviso))


def _conferir(semente, resposta):
    ex = redes.gerar_exercicio(random.Random(semente))
    certo, mensagem = redes.conferir(ex, resposta)  # Resposta que não dá para ler: ErroRede (vai para a tela como aviso e não conta)
    redes.registrar(certo)
    acertos, erros = redes.placar()
    return t.tela(TITULO, t.aviso(("🎉 " if certo else "") + mensagem, certo), t.texto(f"Placar: {acertos} acerto(s) e {erros} erro(s)."), t.secao(ex.pergunta),
                  t.secao("A conta passo a passo"), t.texto(ex.passos), t.botao("🎲 Próximo exercício", "treinar"), t.botao("← Calculadora", "abrir"), manter=False)


def abrir():
    return _principal()


def agir(acao, dados, campos):
    try:
        if acao == "calcular":
            return _principal(campos.get("endereco", ""), redes.calcular(campos.get("endereco", "")))
        if acao in ("dividir", "iguais", "vlsm"):
            bloco, quantidade, setores = campos.get("bloco", "192.168.0.0/24"), campos.get("quantidade", "4"), campos.get("setores", "")
            if acao == "dividir":
                return _dividir()
            if acao == "iguais":
                if not quantidade.strip().isdigit():
                    raise redes.ErroRede("Escreva quantas sub-redes você quer, só o número (por exemplo 4).")
                return _dividir(bloco, quantidade, setores, redes.dividir_igual(bloco, int(quantidade)))
            return _dividir(bloco, quantidade, setores, redes.dividir_vlsm(bloco, setores))
        if acao == "treinar":
            return _treino(random.randrange(MAX_SEMENTE))
        if acao == "conferir":
            return _conferir(t.inteiro(dados.get("s"), 0, MAX_SEMENTE, "semente"), campos.get("resposta", ""))
    except redes.ErroRede as erro:  # Erro de digitação: a mesma tela, com o aviso em vermelho e o que você digitou
        aviso = t.aviso(str(erro), False)
        if acao == "calcular":
            return _principal(campos.get("endereco", ""), aviso=aviso)
        if acao == "conferir":
            return _treino(dados["s"], aviso, campos.get("resposta", ""))
        return _dividir(campos.get("bloco", ""), campos.get("quantidade", ""), campos.get("setores", ""), aviso=aviso)
    return _principal()
