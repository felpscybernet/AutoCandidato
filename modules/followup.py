"""Follow-up: lembra (ou envia sozinho) uma mensagem para candidaturas sem resposta após X dias."""
import threading
import time
from datetime import datetime

from .utils import print_log, converter_data, linha_unica
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.ia_cliente as ia

_na_fila_whatsapp = set()  # Candidaturas com o follow-up pelo WhatsApp esperando na fila (não entra duas vezes)
_trava_envio = threading.Lock()
_enviando = set()  # Follow-ups por e-mail saindo agora: dois cliques (ou o clique e o envio automático) não mandam o mesmo duas vezes


def candidaturas_para_followup(candidaturas, agora, dias, maximo, idade_maxima, canal="email"):
    """Regra do follow-up (função pura): ainda 'Enviado', pelo canal pedido ('email' ou 'whatsapp'), não desativado,
    abaixo do máximo, último contato há pelo menos `dias` e candidatura com no máximo `idade_maxima` dias. Um só por endereço (o mais
    antigo), e nenhum para o endereço que teve contato nos últimos `dias` dias: em 22/11/2026 três follow-ups foram juntos para o mesmo
    recrutador, e de 20/11 a 25/11 o mesmo e-mail recebeu sete, um por vaga."""
    def _endereco(c):
        return (c.get("destinatario") or "").strip().lower()
    recentes = {_endereco(c) for c in candidaturas
                if (data := converter_data(c.get("ultimo_contato_em")) or converter_data(c.get("criado_em"))) and (agora - data).days < dias}
    pendentes = []
    for c in candidaturas:
        if (c.get("status") != cand_db.ENVIADO or c.get("followup_desativado") or c.get("contato_suspenso")
                or (c.get("followups_enviados") or 0) >= maximo):
            continue
        destino = c.get("destinatario") or ""
        if canal == "email" and not cand_db.canal_por_email(destino):  # WhatsApp, link ou presencial: não há e-mail
            continue
        if canal == "whatsapp" and not destino.startswith(cand_db.PREFIXO_WHATSAPP):
            continue
        envio = converter_data(c.get("criado_em"))
        ultimo_contato = converter_data(c.get("ultimo_contato_em")) or envio
        if envio and (agora - ultimo_contato).days >= dias and (agora - envio).days <= idade_maxima:
            pendentes.append(c)
    pendentes.sort(key=lambda c: converter_data(c.get("criado_em")))
    vistos = set(recentes)
    unicos = []
    for c in pendentes:
        if _endereco(c) not in vistos:
            vistos.add(_endereco(c))
            unicos.append(c)
    return unicos

def pendentes():
    """Follow-ups que já podem ser enviados, segundo as configurações."""
    cfg = config_mgr.get_config()
    if not cfg.get("followup_ativo", True):
        return []
    return candidaturas_para_followup(cand_db.listar(status=cand_db.ENVIADO), datetime.now(), cfg.get("followup_dias", 7),
                                      cfg.get("followup_max", 1), cfg.get("followup_idade_max_dias", 30))

def descricao_vaga(c):
    vaga, empresa = (c.get("vaga") or "").strip(), (c.get("empresa") or "").strip()
    if vaga and empresa:
        return f"a vaga de {vaga} na {empresa}"
    if vaga:
        return f"a vaga de {vaga}"
    if empresa:
        return f"a vaga divulgada pela {empresa}"
    return "a vaga divulgada"

def _valores(c):
    data_envio = converter_data(c.get("criado_em"))
    return {"data_envio": f"{data_envio:%d/%m/%Y}" if data_envio else "", "descricao_vaga": descricao_vaga(c),
            "nome_vaga": c.get("vaga") or "", "nome_empresa": c.get("empresa") or ""}

def followup_pela_ia(c, nome):
    """Follow-up curto escrito pela IA a partir do anúncio (None se a IA não estiver disponível)."""
    if not ia.ia_configurada():
        return None
    valores = _valores(c)
    prompt = ("Escreva um follow-up curto (40 a 80 palavras), educado e direto, em português do Brasil, para um recrutador que "
              "ainda não respondeu a uma candidatura. Retome o interesse na vaga, diga que está disponível para entrevista e "
              "termine com o nome. Não invente informações nem repita o currículo. Responda só com o corpo do e-mail.\n\n"
              f"Vaga: {valores['nome_vaga'] or 'não informada'}\nEmpresa: {valores['nome_empresa'] or 'não informada'}\n"
              f"Currículo enviado em: {valores['data_envio']}\nNome: {nome}\n"
              f"Trecho do anúncio:\n```\n{(c.get('texto_vaga') or '')[:1500]}\n```")
    try:
        texto = ia.limpar_bloco_codigo(ia.gerar_conteudo([{"text": prompt}], {"temperature": 0.5})).strip()
    except ia.IAErro as e:
        print_log(f"Follow-up pela IA indisponível ({e}). Usando o modelo 'Follow-up'.")
        return None
    return texto if 20 <= len(texto) <= 1500 else None

def montar_followup(c, dados_perfil, modelo_texto=None):
    """Monta (assunto, corpo) do follow-up. O assunto vira 'Re: ...' para ficar na mesma conversa. Com a opção ligada,
    o corpo é escrito pela IA a partir do anúncio (senão, o modelo 'Follow-up')."""
    corpo = None
    if not modelo_texto and config_mgr.get_config().get("followup_com_ia", False):
        corpo = followup_pela_ia(c, dados_perfil.get("seu_nome_completo") or "")
    if not corpo:
        modelo = modelo_texto or email_mgr.get_email_models().get(email_mgr.MODELO_FOLLOWUP) or email_mgr.MODELO_FOLLOWUP_PADRAO
        corpo = email_mgr.formatar_corpo_email_com_placeholders(modelo, _valores(c), dados_perfil)
    assunto = linha_unica(c.get("assunto")) or "Candidatura"
    if not assunto.lower().startswith("re:"):
        assunto = f"Re: {assunto}"
    return assunto, corpo

def _cabecalhos_resposta(c):
    """In-Reply-To/References fazem o follow-up aparecer na mesma conversa do e-mail original."""
    ids = cand_db.message_ids_enviados([c["id"]]).get(c["id"], [])
    if not ids:
        return None
    return {"In-Reply-To": ids[-1], "References": " ".join(ids)}

def enviar_followup(c, smtp=None, dados_perfil=None):
    """Envia o follow-up de uma candidatura. Retorna (sucesso, detalhe). `c` é a candidatura como estava na lista: se outro follow-up saiu
    depois que a lista foi montada (ou está saindo agora), este não sai."""
    import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
    if pausa_geral.ativa():
        return False, pausa_geral.motivo()
    with _trava_envio:
        if c["id"] in _enviando:
            return False, "esse follow-up já está sendo enviado"
        atual = cand_db.obter(c["id"])
        if atual and (atual.get("followups_enviados") or 0) > (c.get("followups_enviados") or 0):
            return False, "esse follow-up já foi enviado (por outro clique ou pelo envio automático)"
        _enviando.add(c["id"])
    try:
        dados_perfil = dados_perfil or email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil"))
        if not dados_perfil:
            return False, "Perfil remetente não encontrado (ele foi excluído ou o e-mail mudou)."
        assunto, corpo = montar_followup(c, dados_perfil)
        ok, detalhe, message_id = email_mgr.enviar_mensagem(dados_perfil, c["destinatario"], assunto, corpo, "Follow-up",
                                                             smtp=smtp, headers=_cabecalhos_resposta(c))
        if ok:
            cand_db.registrar_followup(c["id"], message_id)
            print_log(f"Follow-up enviado para {c['destinatario']}.")
        return ok, detalhe
    finally:
        with _trava_envio:
            _enviando.discard(c["id"])

def enviar_lote(candidaturas):
    """Envia vários follow-ups (uma conexão SMTP por remetente). Retorna (sucessos, lista de falhas)."""
    intervalo = config_mgr.get_config().get("intervalo_entre_envios_seg", 5)
    conexoes, sucessos, falhas = {}, 0, []
    for i, c in enumerate(candidaturas):
        dados = email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil"))
        smtp = None
        if dados and email_mgr.tem_acesso(dados):  # Senha de app ou login do Google
            chave = dados["email_usuario"]
            if chave not in conexoes:
                try:
                    conexoes[chave] = email_mgr._abrir_smtp(dados)
                except Exception as e:
                    print_log(f"Não foi possível conectar como {chave}: {e}")
                    conexoes[chave] = None
            smtp = conexoes[chave]
        ok, detalhe = enviar_followup(c, smtp=smtp, dados_perfil=dados)
        if ok:
            sucessos += 1
        else:
            falhas.append(f"{c['destinatario']}: {detalhe}")
        if i < len(candidaturas) - 1:
            time.sleep(intervalo)
    for conexao in conexoes.values():
        try:
            if conexao:
                conexao.close()
        except Exception:
            pass
    return sucessos, falhas


# --- Follow-up pelo WhatsApp (opcional) ---
def pendentes_whatsapp(agora=None):
    """Candidaturas pelo WhatsApp sem resposta há X dias (uma mensagem só, bem mais rara que o e-mail)."""
    cfg = config_mgr.get_config()
    if not cfg.get("followup_whatsapp_ativo", False):
        return []
    candidatas = [c for c in cand_db.listar(status=cand_db.ENVIADO) if c["id"] not in _na_fila_whatsapp]
    return candidaturas_para_followup(candidatas, agora or datetime.now(), cfg.get("followup_whatsapp_dias", 5), 1,
                                      cfg.get("followup_idade_max_dias", 30), canal="whatsapp")

def pendentes_whatsapp_para_enviar_sozinho(agora=None):
    """Os que o app pode mandar sem perguntar: só com "Enviar follow-ups sozinho" ligado (antes o WhatsApp ignorava essa chave). Desligado, ficam para você mandar pela candidatura."""
    if not config_mgr.get_config().get("followup_envio_automatico", False):
        return []
    return pendentes_whatsapp(agora)

def mensagem_followup_whatsapp(c, dados_perfil):
    modelo = config_mgr.get_config().get("mensagem_followup_whatsapp") or config_mgr.DEFAULT_CONFIG["mensagem_followup_whatsapp"]
    texto = email_mgr.formatar_corpo_email_com_placeholders(modelo, _valores(c), dados_perfil)
    return " ".join(texto.split())

def enviar_followup_whatsapp(c, manual=False):
    """Põe o follow-up na fila do WhatsApp (sem anexo; respeita o horário, os limites e as pausas da proteção da conta)."""
    import modules.whatsapp_automation as wpp  # Import local: o WhatsApp só é carregado quando precisa
    numero = c["destinatario"][len(cand_db.PREFIXO_WHATSAPP):]
    dados_perfil = email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil")) or email_mgr._dados_perfil_ativo()
    _na_fila_whatsapp.add(c["id"])

    def concluir(ok, detalhe):
        _na_fila_whatsapp.discard(c["id"])
        if ok:
            cand_db.registrar_followup(c["id"], "")
            print_log(f"Follow-up enviado pelo WhatsApp para {cand_db.descrever_destinatario(c['destinatario'])}.")
        else:
            print_log(f"Follow-up pelo WhatsApp não enviado ({detalhe}).")

    def adiar(motivo, quando):
        _na_fila_whatsapp.discard(c["id"])  # Fica pendente: vai na próxima verificação

    wpp.enfileirar_envio(wpp.EnvioWhatsApp(numero, mensagem_followup_whatsapp(c, dados_perfil), None,
                                           f"Follow-up: {c.get('vaga') or c.get('empresa') or 'candidatura'}", concluir,
                                           ao_adiar=adiar, manual=manual))
