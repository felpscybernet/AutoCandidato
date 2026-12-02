"""Filtro anti-golpe: anúncio que pede dinheiro, senha ou código, ou que promete ganho fácil, não recebe o currículo
sozinho. Ele fica marcado como suspeito para você conferir (empresa séria não cobra para você se candidatar)."""
import re

from .utils import remover_acentos

# Os textos são comparados sem acentos e em minúsculas
_PAGAMENTO = re.compile(
    r"taxa\s+(?:de\s+)?(?:inscricao|cadastro|adesao|matricula|treinamento|uniforme|exame|reserva\s+da\s+vaga)"
    r"|taxa\s+administrativa|(?:pagar|pague|pagamento\s+d[ae])\s+(?:uma\s+|a\s+)?taxa"
    r"|(?:deposite|depositar|deposito\s+de)\s+r\$|(?:faca|fazer|envie|enviar|mande|mandar)\s+(?:um\s+|o\s+)?pix\s+(?:de|no\s+valor)"
    r"|investimento\s+(?:inicial|de\s+r\$)|(?:comprar|compre|adquirir|adquira|compra\s+d[oe])\s+(?:o\s+|um\s+|seu\s+)?kit"
    r"|curso\s+(?:obrigatorio\s+)?pago|valor\s+(?:simbolico|do\s+curso|da\s+inscricao)|apenas\s+r\$\s*\d+[\d.,]*\s+para\s+(?:se\s+)?(?:inscrever|cadastrar|garantir)")
_DADOS_SENSIVEIS = re.compile(
    r"(?:envie|enviar|mande|mandar|passe|passar|informe|informar)\s+(?:a\s+|o\s+|sua\s+|seu\s+)?"
    r"(?:senha|codigo\s+(?:de\s+)?(?:verificacao|seguranca|confirmacao|6\s+digitos)|dados\s+do\s+cartao|numero\s+do\s+cartao"
    r"|foto\s+do\s+cartao)|codigo\s+que\s+(?:chegou|voce\s+(?:vai\s+)?receb)")
_TAREFA_PAGA = re.compile(r"(?:curtir|avaliar|seguir|assistir|dar\s+like\s+em)\s+(?:\w+\s+){0,2}(?:videos|produtos|perfis|hoteis|anuncios|posts)"
                          r".{0,60}\bganh|renda\s+extra\s+garantida|trabalhe\s+(?:de|em)\s+casa\s+e\s+ganhe")
# A seleção levada para o Telegram, com código, recrutadora para procurar ou 'pré-aprovado' por perto: o roteiro do golpe da vaga de emprego
# (em 10/11/2026: 'entre em contato pelo Telegram... procure pela recrutadora... informe o seu código de seleção')
_SELECAO_NO_TELEGRAM = re.compile(r"(?:\btelegram\b|\bt\.me/).{0,240}?(?:\bcodigo\b|\brecrutador|\bselecao\b|\bprocesso seletivo\b|\bpre-?aprovad)"
                                  r"|(?:\bcodigo de (?:selecao|candidat\w*|recrutamento)\b|\brecrutador\w*\b|\bselecao\b|\bprocesso seletivo\b|\bpre-?aprovad)"
                                  r".{0,240}?(?:\btelegram\b|\bt\.me/)")
_GANHO = re.compile(r"ganh\w*\s+(?:ate\s+|mais\s+de\s+)?r\$\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,\d{2})?\s*(?:reais\s+)?(?:por|/|ao|a)\s*(dia|hora)")


def _ganho_irreal(texto):
    """'Ganhe R$ 500 por dia' ou 'R$ 150 por hora' sem experiência: bom demais para ser verdade."""
    for valor, periodo in _GANHO.findall(texto):
        if int(valor.replace(".", "")) >= (300 if periodo == "dia" else 100):
            return True
    return False

def sinais_de_golpe(texto):
    """Motivos para desconfiar do anúncio (lista vazia quando não há nada suspeito)."""
    normalizado = re.sub(r"\s+", " ", remover_acentos(texto or "").lower())
    sinais = []
    if _PAGAMENTO.search(normalizado):
        sinais.append("pede pagamento para se candidatar")
    if _DADOS_SENSIVEIS.search(normalizado):
        sinais.append("pede senha, código ou dados do cartão")
    if _TAREFA_PAGA.search(normalizado) or _ganho_irreal(normalizado):
        sinais.append("promete ganho fácil")
    if _SELECAO_NO_TELEGRAM.search(normalizado):
        sinais.append("leva a seleção para o Telegram")
    return sinais

def descrever(sinais):
    return "Possível golpe: " + ", ".join(sinais) + ". Empresa séria não cobra nem pede senha para você se candidatar."

PREFIXO_DA_RESPOSTA = "⚠ Possível golpe"

def resumo_de_golpe(sinais, resumo=""):
    """O resumo da resposta de recrutador com sinal de golpe: o aviso vem primeiro, para aparecer em O que fazer hoje."""
    return f"{PREFIXO_DA_RESPOSTA} ({', '.join(sinais)}): não pague nada nem saia do e-mail ou do WhatsApp da empresa." + (f" {resumo}" if resumo else "")
