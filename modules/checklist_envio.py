"""Conferência antes de cada candidatura, em todos os canais. Um problema crítico impede o envio automático. Um alerta só avisa."""
import os
import re

from .utils import REGEX_EMAIL, extrair_telefones, marcas_que_sobraram, normalizar_telefone, preencher_assunto_pedido, remover_acentos
import modules.conferencia_contato as conferencia_contato
import modules.email_manager as email_mgr

CRITICO, ALERTA = "crítico", "alerta"
TAMANHO_MAXIMO_DO_ANEXO = 20 * 1024 * 1024
_COLCHETES = re.compile(r"\[[^\]\n]{2,40}\]")  # A carta da IA pode trazer '[Nome da empresa]' sem preencher


def _comparavel(texto):
    return " ".join(remover_acentos(texto or "").lower().split())

# Palavras do título que a carta não precisa repetir ('Recepção Masculino', 'Almoxarife Júnior', 'Oportunidade De Representante Comercial')
_FORA_DO_CARGO = ("vaga", "vagas", "para", "area", "oportunidade", "oportunidades", "junior", "senior", "pleno", "masculino", "masculina",
                  "feminino", "feminina")
_SEPARA_CARGOS = re.compile(r"\s+[–—-]\s+|[|,;]|\s+c/\s+", re.I)  # 'SDR – Sales Development Representative', 'Balconista, Repositor', 'Atendente c/ comissão'

def _cita_o_cargo(cargo, corpo):
    """O cargo aparece na mensagem, inteiro ou com as palavras dele em outra ordem ('Recepção/atendimento' em 'recepção e atendimento').
    O que está entre parênteses não precisa aparecer, e uma palavra com erro de digitação no anúncio ('Almoxorifado') vale pela parecida.
    Título com partes ('SDR – Sales Development Representative', 'Balconista, Repositor'): basta citar uma delas."""
    corpo_c = _comparavel(corpo)
    return any(_cita_a_parte(parte, corpo_c) for parte in _SEPARA_CARGOS.split(cargo or "") if parte.strip())

def _cita_a_parte(cargo, corpo_c):
    import difflib  # Import local: só a conferência do cargo usa
    cargo_c = _comparavel(cargo)
    if re.search(rf"(?<![a-z0-9]){re.escape(cargo_c)}(?![a-z0-9])", corpo_c):
        return True
    palavras = [p for p in re.findall(r"[a-z0-9]{4,}", re.sub(r"\([^)]*\)", " ", cargo_c)) if p not in _FORA_DO_CARGO]
    do_corpo = set(re.findall(r"[a-z0-9]{4,}", corpo_c))
    return bool(palavras) and all(re.search(rf"\b{re.escape(p)}", corpo_c) or difflib.get_close_matches(p, do_corpo, n=1, cutoff=0.85)
                                  for p in palavras)

def _curriculo(caminho):
    if not caminho or not os.path.isfile(caminho):
        return "o currículo não foi encontrado"
    tamanho = os.path.getsize(caminho)
    if not tamanho:
        return "o arquivo do currículo está vazio"
    if tamanho > TAMANHO_MAXIMO_DO_ANEXO:
        return "o currículo passa de 20 MB"
    if caminho.lower().endswith(".pdf"):
        with open(caminho, "rb") as arquivo:
            if not arquivo.read(5).startswith(b"%PDF"):
                return "o arquivo do currículo não é um PDF válido"
    return ""

def conferir(canal, vaga, dados_perfil, assunto="", corpo=""):
    """[(nível, o que achou)]. Lista vazia: tudo certo. canal: 'email' ou 'whatsapp'."""
    achados = []
    caminho = dados_perfil.get("curriculo_path")
    problema = _curriculo(caminho)
    if problema:
        achados.append((CRITICO, problema))
    elif caminho.lower().endswith(".pdf"):
        pdf = conferencia_contato.problema_do_pdf(caminho)  # Cortado não vai; com senha, avisa
        if pdf:
            achados.append((CRITICO if pdf[0] == "crítico" else ALERTA, pdf[1]))
    if not (corpo or "").strip():
        achados.append((CRITICO, "a mensagem está vazia"))
    elif email_mgr.modelo_incompleto(corpo):  # Em 17/11/2026 a carta da IA falhou e o e-mail saiu com o modelo que só tinha '...'
        achados.append((CRITICO, email_mgr.MOTIVO_INCOMPLETO))
    texto = f"{assunto}\n{corpo}"
    sobra = [f"{{{campo}}}" for campo in email_mgr.placeholders_restantes(texto)] + _COLCHETES.findall(texto)
    if sobra:
        achados.append((CRITICO, f"sobrou campo sem preencher na mensagem: {', '.join(sorted(set(sobra)))}"))
    if canal == "email":
        email = (vaga.get("email") or "").strip().lower()
        if not re.fullmatch(REGEX_EMAIL, email):
            achados.append((CRITICO, f"e-mail de destino inválido: '{email}'"))
        elif email_mgr.esta_bloqueado(email):
            achados.append((CRITICO, f"{email} está na lista de bloqueio"))
        else:
            for aviso in (conferencia_contato.duvida_do_email(email), conferencia_contato.alerta_do_email(email)):
                if aviso:
                    achados.append((ALERTA, aviso))  # Quem decide é você: a vaga com dúvida já ficou esperando o seu clique
        pedido = preencher_assunto_pedido(vaga.get("assunto_pedido"), (dados_perfil or {}).get("seu_nome_completo", ""), vaga.get("cargo"))
        sobras = marcas_que_sobraram(pedido)
        if sobras:  # 'ESTÁGIO MARKETING + seu curso': só você sabe o que vai no lugar (revisando, você escreve e envia)
            if any(_comparavel(sobra) in _comparavel(assunto) for sobra in sobras):
                achados.append((CRITICO, f"o anúncio pede '{sobras[0]}' no assunto, e isso só você sabe: abra a vaga, revise o e-mail e escreva"))
        elif pedido and _comparavel(pedido) != _comparavel(assunto):
            achados.append((CRITICO, f"o anúncio pede o assunto '{pedido}', mas o e-mail está com '{assunto}'"))
    else:
        numero = normalizar_telefone(vaga.get("whatsapp"))
        if not numero:
            achados.append((CRITICO, f"número de WhatsApp inválido: '{vaga.get('whatsapp')}'"))
        elif vaga.get("texto") and numero not in extrair_telefones(vaga["texto"]):
            achados.append((ALERTA, "o número não aparece no texto do anúncio"))
    cargo = vaga.get("cargo")
    if cargo and corpo and not _cita_o_cargo(cargo, corpo):
        achados.append((ALERTA, f"a mensagem não cita o cargo ({cargo})"))
    return achados

def criticos(achados):
    return [texto for nivel, texto in achados if nivel == CRITICO]
