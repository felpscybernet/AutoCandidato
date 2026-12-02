"""Textos que você manda do seu jeito, escritos pela IA só com os seus dados e o currículo: o roteiro do áudio de 1 minuto que o recrutador
pede no WhatsApp ("manda um áudio se apresentando") e a nota do convite de conexão do LinkedIn (no máximo 280 caracteres). O app só escreve:
quem grava o áudio e manda o convite é você. Sem IA, sai um texto simples montado com os seus dados."""
import re

from .utils import print_log, linha_unica
import modules.config_manager as config_mgr
import modules.ia_cliente as ia
import modules.robo_respostas as robo

PALAVRAS_DO_AUDIO = (120, 150)  # Cerca de 1 minuto falando com calma
LIMITE_DA_NOTA = 280  # O LinkedIn aceita 300 caracteres no convite: sobra folga
MARCAS_DO_AUDIO = ("[Cumprimento]", "[Formação]", "[Experiência]", "[Por que esta vaga]", "[Disponibilidade]")


def _vaga(registro):
    """Cargo, empresa e anúncio, venha o registro da tabela de vagas ou de uma candidatura."""
    return ((registro.get("cargo") or registro.get("vaga") or "").strip(), (registro.get("empresa") or "").strip(),
            (registro.get("texto") or registro.get("texto_vaga") or "")[:1500])

def _nomes(dados_perfil):
    nome = linha_unica(dados_perfil.get("seu_nome_completo")) or "Candidato"
    return nome, linha_unica(dados_perfil.get("seu_primeiro_nome")) or nome.split()[0]

def contar_palavras(texto):
    return len(re.findall(r"[\wÀ-ÿ]+", re.sub(r"\[[^\]]*\]", " ", texto or "")))

def cortar(texto, limite):
    """O texto até `limite` caracteres, terminando numa frase (ou, se não der, numa palavra) inteira."""
    texto = linha_unica(texto)
    if len(texto) <= limite:
        return texto
    trecho = texto[:limite]
    fim_de_frase = max(trecho.rfind(". "), trecho.rfind("! "), trecho.rfind("? "))
    if fim_de_frase >= limite // 2:
        return trecho[:fim_de_frase + 1]
    return trecho[:trecho.rfind(" ")].rstrip(",;:") + "…" if " " in trecho else trecho

def _escrever(pedido):
    try:
        return ia.limpar_bloco_codigo(ia.gerar_conteudo([{"text": pedido}], {"temperature": 0.5}, tarefa="carta", prioridade=ia.P1)).strip()
    except ia.IAErro as e:
        print_log(f"Textos prontos: a IA não respondeu ({linha_unica(e)[:150]}). Vai o texto simples com os seus dados.")
        return ""


# --- Roteiro do áudio ---
def roteiro_simples(registro, dados_perfil, cfg=None):
    """Sem IA: o roteiro montado só com os campos que você preencheu (o que está vazio fica de fora)."""
    cfg = cfg or config_mgr.get_config()
    nome, _ = _nomes(dados_perfil)
    cargo, empresa, _ = _vaga(registro)
    sobre = linha_unica(cfg.get("post_sobre_mim")) or linha_unica(cfg.get("robo_sobre_mim"))
    regiao, disponibilidade = linha_unica(cfg.get("minha_regiao")), linha_unica(cfg.get("minha_disponibilidade"))
    partes = [f"[Cumprimento] Olá! Tudo bem? Meu nome é {nome}" + (f" e moro em {regiao}." if regiao else "."),
              f"[Formação] {sobre.rstrip('.')}." if sobre else "",
              "[Experiência] (Conte aqui, com as suas palavras, a experiência do seu currículo que mais combina com a vaga.)",
              f"[Por que esta vaga] Vi a vaga de {cargo or 'emprego'}{' na ' + empresa if empresa else ''} e me interessei muito.",
              f"[Disponibilidade] Tenho disponibilidade {disponibilidade}." if disponibilidade else "[Disponibilidade] Fico à disposição para conversar.",
              "Agradeço a atenção!"]
    return "\n".join(parte for parte in partes if parte)

def pedido_do_roteiro(registro, dados_perfil, curriculo, cfg=None):
    _, primeiro = _nomes(dados_perfil)
    cargo, empresa, anuncio = _vaga(registro)
    return (f"Escreva o roteiro de um áudio de 1 minuto (entre {PALAVRAS_DO_AUDIO[0]} e {PALAVRAS_DO_AUDIO[1]} palavras) em que {primeiro} se "
            "apresenta para quem recruta a vaga abaixo: primeira pessoa, português do Brasil falado e natural, frases curtas, sem listas. "
            f"Divida em partes, cada uma começando numa linha nova com a marca: {', '.join(MARCAS_DO_AUDIO)}.\n"
            "Regras: use só os fatos de 'Dados' e do currículo. Nunca invente experiência, curso, idade, valor, horário ou disponibilidade; "
            "o que não estiver nos fatos fica de fora (sem disponibilidade informada, diga que fica à disposição para conversar). "
            f"Escreva do jeito das mensagens de {primeiro} (por exemplo, 'Obrigado' ou 'Obrigada' como no currículo e nos dados), em português "
            "correto (revise antes de responder). Responda só com o roteiro.\n\n"
            f"Dados de {primeiro}:\n{robo.seus_dados(dados_perfil, cfg)}\n\n"
            f"Vaga: {cargo or 'não informada'}\nEmpresa: {empresa or 'não informada'}\nAnúncio (trecho):\n```\n{anuncio}\n```\n\n"
            f"Currículo:\n```\n{curriculo or '(não foi possível ler)'}\n```")

def roteiro_de_audio(registro, dados_perfil, cfg=None):
    """(roteiro, veio_da_ia). O roteiro tem as marcas de cada parte, para você saber o que falar em cada momento."""
    cfg = cfg or config_mgr.get_config()
    if ia.ia_configurada():
        texto = _escrever(pedido_do_roteiro(registro, dados_perfil, robo._texto_do_curriculo(dados_perfil), cfg))
        if contar_palavras(texto) >= 60:
            return texto, True
    return roteiro_simples(registro, dados_perfil, cfg), False


# --- Nota do convite de conexão do LinkedIn ---
def nota_simples(registro, dados_perfil):
    _, primeiro = _nomes(dados_perfil)
    cargo, empresa, _ = _vaga(registro)
    return cortar(f"Olá! Me candidatei à vaga de {cargo or 'emprego'}{' na ' + empresa if empresa else ''} e gostaria de me conectar para "
                  f"acompanhar o processo. Tenho muito interesse na oportunidade. Agradeço desde já! {primeiro}", LIMITE_DA_NOTA)

def pedido_da_nota(registro, dados_perfil, curriculo, cfg=None):
    _, primeiro = _nomes(dados_perfil)
    cargo, empresa, anuncio = _vaga(registro)
    return (f"Escreva a nota de um convite de conexão do LinkedIn, com no máximo {LIMITE_DA_NOTA} caracteres, de {primeiro} para quem recruta "
            f"a vaga abaixo: cumprimente, diga que se candidatou à vaga de {cargo or 'emprego'}, uma frase com o que {primeiro} tem de mais "
            "relevante para ela (só dos fatos) e agradeça. Português do Brasil correto (revise antes de responder), sem emojis, sem hashtags. "
            "Nunca invente experiência ou curso. Responda só com a nota.\n\n"
            f"Dados de {primeiro}:\n{robo.seus_dados(dados_perfil, cfg)}\n\n"
            f"Vaga: {cargo or 'não informada'}\nEmpresa: {empresa or 'não informada'}\nAnúncio (trecho):\n```\n{anuncio[:800]}\n```\n\n"
            f"Currículo:\n```\n{(curriculo or '')[:3000]}\n```")

def nota_de_conexao(registro, dados_perfil, cfg=None):
    """(nota, veio_da_ia), sempre com no máximo 280 caracteres."""
    if ia.ia_configurada():
        texto = cortar(_escrever(pedido_da_nota(registro, dados_perfil, robo._texto_do_curriculo(dados_perfil), cfg)), LIMITE_DA_NOTA)
        if len(texto) >= 60:
            return texto, True
    return nota_simples(registro, dados_perfil), False
