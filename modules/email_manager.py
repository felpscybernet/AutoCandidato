"""Envio de e-mails: modelos, lista de bloqueio, histórico, conta reserva e registro da candidatura no funil."""
import csv
import os
import re
import smtplib
import time
from email.utils import make_msgid
from tkinter import messagebox, StringVar, END, filedialog

import customtkinter as ctk

import modules.registro_envios as registro
from .utils import (carregar_json, salvar_json_para_arquivo, salvar_log_envio, ler_log_envios, ultimo_envio_com_sucesso,
                    print_log, encontrar_placeholders, extrair_emails, REGEX_EMAIL, executar_em_thread, na_ui,
                    msg_info, msg_erro, msg_sim_nao, linha_unica, converter_data, dominio_do_email)
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.gmail_oauth as gmail_oauth
import modules.profile_manager as profile_mgr
import modules.ui_tema as tema

EMAIL_TEMPLATES_FILE = "email_templates.json"
BLOCKED_EMAILS_FILE = "blocked_emails.json"
MENSAGEM_PERSONALIZADA = "[Mensagem Personalizada Atual]"
MODELO_FOLLOWUP = "Follow-up"

MODELO_FOLLOWUP_PADRAO = (
    "Olá, tudo bem?\n\n"
    "No dia {data_envio}, enviei meu currículo para {descricao_vaga}. Gostaria de reforçar meu interesse na "
    "oportunidade e saber se há alguma novidade sobre o processo seletivo.\n\n"
    "Envio novamente meu currículo em anexo para facilitar e sigo à disposição para conversarmos.\n\n"
    "Atenciosamente,\n{seu_nome_completo}")

# Uma linha só com '...' (ou '…', '[...]', '(...)'): o lugar do texto que ninguém escreveu. Em 03/11 e 17/11/2026, 14 e-mails de candidatura
# saíram com o 'Modelo Padrão' que tinha só '...' entre a saudação e a assinatura
_LINHA_POR_FAZER = re.compile(r"^[ \t]*(?:\.{3,}|…+|\[\s*(?:\.{3,}|…)\s*\]|\(\s*(?:\.{3,}|…)\s*\))[ \t]*\r?$", re.M)
PARAGRAFO_PADRAO = ("Escrevo para expressar meu interesse na vaga divulgada.\nAcredito que minhas qualificações e experiências se alinham com os "
                    "requisitos da posição.\n\nSegue meu currículo em anexo para vossa apreciação.\nColoco-me à disposição para uma entrevista ou "
                    "para fornecer informações adicionais.")
TEXTO_INCOMPLETO = "O e-mail tem uma linha só com '...' no lugar da mensagem. Escreva a mensagem (ou escolha outro modelo) e envie de novo."
MOTIVO_INCOMPLETO = "a mensagem tem uma linha só com '...' no lugar do texto"
_PREFIXO_DO_CARGO = re.compile(r"^\s*(?:oportunidades?|vagas?)\s*(?:de|para|:|-|–)?\s+", re.I)  # 'Oportunidade De Representante Comercial'

DEFAULT_EMAIL_TEMPLATES = {
    "Modelo Padrão": "Prezados(as) recrutadores(as),\n\nEscrevo para expressar meu interesse na vaga divulgada.\nAcredito que minhas qualificações e experiências se alinham com os requisitos da posição.\n\nSegue meu currículo em anexo para vossa apreciação.\nColoco-me à disposição para uma entrevista ou para fornecer informações adicionais.\n\nAtenciosamente,\n{seu_nome_completo}",
    "Vaga Específica": "Olá, equipe de recrutamento da {nome_empresa},\n\nCom grande entusiasmo, apresento minha candidatura para a vaga de {nome_vaga}.\nAcredito que minha experiência se alinha bem com o que vocês procuram, especialmente em {principais_habilidades}.\n\nEnvio meu currículo em anexo e fico à disposição para uma conversa.\n\nCordialmente,\n{seu_nome_completo}",
    MODELO_FOLLOWUP: MODELO_FOLLOWUP_PADRAO,
    "Confirmar entrevista": "Olá, tudo bem?\n\nConfirmo a minha presença na entrevista para a vaga de {nome_vaga}. Obrigado pela oportunidade!\n\n"
                            "Atenciosamente,\n{seu_nome_completo}",
    "Agradecimento após entrevista": "Olá, tudo bem?\n\nAgradeço pela entrevista para a vaga de {nome_vaga} na {nome_empresa}. Gostei de conhecer "
                                     "melhor a empresa e sigo à disposição.\n\nAtenciosamente,\n{seu_nome_completo}",
    "Pedir retorno": "Olá, tudo bem?\n\nGostaria de saber se há novidades sobre o processo da vaga de {nome_vaga}. Sigo com interesse e à "
                     "disposição.\n\nAtenciosamente,\n{seu_nome_completo}",
    "Responder recrutador": "Olá, tudo bem?\n\nObrigado pelo retorno sobre a vaga de {nome_vaga}. Tenho disponibilidade e posso enviar o que "
                            "for preciso.\n\nAtenciosamente,\n{seu_nome_completo}",
    "Roteiro de áudio": "Olá! Meu nome é {seu_primeiro_nome}. Vi a vaga de {nome_vaga} e tenho interesse. Tenho disponibilidade e posso enviar o currículo "
                        "ou conversar quando for melhor para você. Obrigado pela atenção!",
    "Nota de conexão no LinkedIn": "Olá! Vi a vaga de {nome_vaga} na {nome_empresa} e me candidatei. Gostaria de me conectar para acompanhar as oportunidades da área.",
    "Pedir indicação": "Olá, tudo bem? Vi que você trabalha na {nome_empresa} e me candidatei à vaga de {nome_vaga}. Se puder me contar como é o processo ou indicar "
                       "meu currículo, eu agradeço muito.",
    "Informar pretensão salarial": "Olá, tudo bem?\n\nAgradeço pelo retorno sobre a vaga de {nome_vaga}. Minha pretensão salarial é de "
                                   "{minha_pretensao}, e podemos conversar sobre o pacote completo.\n\nAtenciosamente,\n{seu_nome_completo}",
    "Informar disponibilidade": "Olá, tudo bem?\n\nAgradeço pelo retorno sobre a vaga de {nome_vaga}. Minha disponibilidade é "
                                "{minha_disponibilidade}.\n\nAtenciosamente,\n{seu_nome_completo}",
    "Enviar documentos": "Olá, tudo bem?\n\nSegue o que foi pedido para a vaga de {nome_vaga}. Se faltar algo, é só me avisar.\n\n"
                         "Atenciosamente,\n{seu_nome_completo}",
    "Informar onde moro": "Olá, tudo bem?\n\nMoro em {minha_regiao} e consigo chegar ao local da vaga de {nome_vaga} sem problema.\n\n"
                          "Atenciosamente,\n{seu_nome_completo}",
}

# Entradas que começam com "@" bloqueiam o domínio inteiro (ex.: "@exemplo.com")
DEFAULT_BLOCKED_EMAILS = ["naoresponda@exemplo.com", "noreply@exemplo.com", "@exemplo.com", "@teste.com"]

_email_modelos = {}
_blocked_emails_list = []
_ultimo_modelo_escolhido = None

# Referências da GUI (definidas pelo main_app)
_refs = {}


def set_gui_refs(**refs):
    """Define as referências para os widgets da GUI usados neste módulo."""
    _refs.update(refs)

def _ref(nome):
    return _refs.get(nome)

def get_email_models():
    return _email_modelos

def nomes_modelos_envio():
    """Modelos usados para candidaturas (o de follow-up é usado só automaticamente)."""
    return sorted(n for n in _email_modelos if n != MODELO_FOLLOWUP)

def get_blocked_emails():
    return _blocked_emails_list

def _caminho_log():
    return config_mgr.get_config().get(config_mgr.SENT_LOG_FILE_KEY) or config_mgr.DEFAULT_CONFIG[config_mgr.SENT_LOG_FILE_KEY]


# --- Formatação ---
def formatar_corpo_email_com_placeholders(corpo_template, valores_placeholders_dinamicos=None, dados_perfil=None):
    """Substitui {seu_nome_completo}, {seu_primeiro_nome} e os placeholders da vaga."""
    if dados_perfil is None:
        dados_perfil = profile_mgr.get_profiles_data().get(profile_mgr.get_active_profile_name(), {})
    valores = {"seu_nome_completo": dados_perfil.get("seu_nome_completo", ""),
               "seu_primeiro_nome": dados_perfil.get("seu_primeiro_nome", "")}
    valores.update({k: str(v) for k, v in (valores_placeholders_dinamicos or {}).items() if v})
    texto = corpo_template or ""
    for nome, valor in valores.items():
        if valor:
            texto = texto.replace(f"{{{nome}}}", valor)
    return texto

def placeholders_restantes(texto):
    """Placeholders que continuam sem valor no texto final (ex.: '{nome_empresa}')."""
    return sorted(set(re.findall(r"\{([a-zA-Z0-9_]+)\}", texto or "")))

def modelo_incompleto(texto):
    """O texto tem uma linha só com '...' no lugar da mensagem (o modelo que veio sem o texto)."""
    return bool(_LINHA_POR_FAZER.search(texto or ""))

def completar_modelo(texto):
    """O modelo com o texto padrão do app no lugar da linha com '...' (a saudação e a despedida ficam como estavam)."""
    partes = _LINHA_POR_FAZER.split(texto or "")
    return partes[0] + PARAGRAFO_PADRAO + "".join(partes[1:]) if len(partes) > 1 else texto

def carta_de_reserva(cargo, nome):
    """A carta quando a IA não responde e o seu modelo não serve: o texto padrão do app, citando o cargo."""
    cargo = " ".join(_PREFIXO_DO_CARGO.sub("", cargo or "").split())
    vaga = f"à vaga de {cargo}" if cargo else "à vaga divulgada"
    return (f"Prezados(as) recrutadores(as),\n\nEscrevo para me candidatar {vaga}.\nAcredito que minhas qualificações e experiências se "
            "alinham com os requisitos da posição.\n\nSegue meu currículo em anexo para vossa apreciação.\nColoco-me à disposição para uma "
            f"entrevista ou para fornecer informações adicionais.\n\nAtenciosamente,\n{nome or ''}").rstrip()


# --- Bloqueio ---
def esta_bloqueado(email):
    """Verdadeiro se o e-mail estiver bloqueado diretamente ou pelo domínio (entrada '@dominio')."""
    email = (email or "").strip().lower()
    for item in _blocked_emails_list:
        item = item.strip().lower()
        if email == item or (item.startswith("@") and email.endswith(item)):
            return True
    return False


# --- Perfis ---
def _dados_perfil(nome):
    """Cópia dos dados do perfil (com a senha já resolvida) para uso fora da thread da GUI."""
    dados = dict(profile_mgr.get_profiles_data().get(nome, {}))
    dados["email_senha"] = profile_mgr.obter_senha_perfil(nome, dados)
    dados["_nome_perfil"] = nome
    return dados

def _dados_perfil_ativo():
    return _dados_perfil(profile_mgr.get_active_profile_name())

def dados_perfil_por_remetente(email_remetente, nome_perfil=""):
    """Perfil que enviou uma candidatura (procura pelo e-mail; usa o nome do perfil como alternativa)."""
    email_remetente = (email_remetente or "").strip().lower()
    perfis = profile_mgr.get_profiles_data()
    for nome, dados in perfis.items():
        if email_remetente and (dados.get("email_usuario") or "").strip().lower() == email_remetente:
            return _dados_perfil(nome)
    return _dados_perfil(nome_perfil) if nome_perfil in perfis else None

def tem_acesso(dados):
    """O perfil consegue entrar no e-mail: tem senha de app ou entrou com o Google."""
    return bool(dados.get("email_senha")) or gmail_oauth.conectado(dados.get("email_usuario"))

def _validar_perfil(dados, exigir_curriculo=True):
    """Retorna uma mensagem de erro, ou None se o perfil puder enviar e-mails."""
    nome = dados.get("_nome_perfil", "")
    if not re.fullmatch(REGEX_EMAIL, dados.get("email_usuario", "")):
        return f"E-mail do remetente inválido no perfil '{nome}'."
    if not tem_acesso(dados):
        return (f"Senha do e-mail não configurada para o perfil '{nome}'.\n"
                "Na página 'Perfis', clique em 'Entrar com o Google' ou cadastre a senha de app.")
    curriculo = dados.get("curriculo_path", "")
    if exigir_curriculo and not (curriculo and os.path.exists(curriculo)):
        return f"Currículo '{curriculo}' do perfil '{nome}' não encontrado."
    return None


# --- Envio ---
ESPERAS_REENVIO_SEG = (10, 30)  # Queda de conexão: tenta de novo depois desses intervalos, antes de desistir

def _falha_passageira(erro):
    """Queda de conexão ou servidor ocupado valem nova tentativa. Senha errada e destinatário recusado, não."""
    if isinstance(erro, (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused)):
        return False
    if isinstance(erro, smtplib.SMTPResponseException):
        return 400 <= erro.smtp_code < 500
    return isinstance(erro, OSError) or "conexão perdida" in str(erro)

def _ja_saiu(dados_perfil, message_id):
    """A pasta Enviados já tem o e-mail com esse Message-ID (a conexão caiu depois que o servidor aceitou): não manda de novo. False se não
    deu para conferir (aí vale tentar de novo, como antes)."""
    import modules.inbox_monitor as inbox  # Import local: o inbox usa este módulo
    try:
        return bool(inbox.email_nos_enviados(dados_perfil, message_id))
    except Exception:
        return False

def _abrir_smtp(dados):
    if gmail_oauth.conectado(dados["email_usuario"]):
        return gmail_oauth.SmtpOAuth(dados["email_usuario"])
    import yagmail  # Import local: permite usar o resto do app (e os testes) sem o yagmail instalado
    return yagmail.SMTP(dados["email_usuario"], dados["email_senha"])

def reserva_configurada(cfg=None):
    cfg = cfg or config_mgr.get_config()
    return bool((cfg.get("smtp_reserva_servidor") or "").strip() and (cfg.get("smtp_reserva_usuario") or "").strip() and cfg.get("smtp_reserva_senha"))

class SmtpReserva(gmail_oauth.SmtpOAuth):
    """Conta de outro provedor, por SMTP comum. Tem a mesma função send() das outras contas."""
    def __init__(self, cfg, conexao=smtplib.SMTP):
        super().__init__(cfg["smtp_reserva_usuario"].strip(), conexao)
        self.servidor, self.porta, self.senha = cfg["smtp_reserva_servidor"].strip(), int(cfg.get("smtp_reserva_porta") or 587), cfg["smtp_reserva_senha"]

    def send(self, to, subject, contents, attachments=None, headers=None, message_id=None):
        msg = self._mensagem(to, subject, contents, attachments, headers, message_id)
        with self.conexao(self.servidor, self.porta, timeout=60) as servidor:
            servidor.starttls()
            servidor.login(self.usuario, self.senha)
            servidor.send_message(msg)
        return {}

def _vale_tentar_na_reserva(erro):
    """Limite do Gmail, senha recusada ou conexão fora do ar. Destinatário inválido não: em outra conta daria o mesmo erro."""
    if isinstance(erro, smtplib.SMTPRecipientsRefused):
        return False
    return isinstance(erro, (smtplib.SMTPAuthenticationError, smtplib.SMTPSenderRefused, smtplib.SMTPResponseException, OSError))

def gerar_message_id(email_remetente):
    """Identificador único do e-mail. Permite reconhecer as respostas e encadear os follow-ups."""
    return make_msgid(idstring="autocandidato", domain=dominio_do_email(email_remetente) or "autocandidato.local")

def enviar_mensagem(dados_perfil, destinatario, assunto, corpo, modelo_log, smtp=None, headers=None, anexar_curriculo=True,
                    registrar_no_historico=True, message_id=None):
    """Envia um e-mail sem usar a GUI (pode rodar em qualquer thread). Retorna (sucesso, detalhe, message_id).
    registrar_no_historico=False: avisos do app para você não aparecem no histórico de envios."""
    destinatario = (destinatario or "").strip().lower()
    if not re.fullmatch(REGEX_EMAIL, destinatario):
        return False, f"E-mail de destino inválido: '{destinatario}'", ""
    if esta_bloqueado(destinatario):
        print_log(f"Envio para '{destinatario}' abortado: e-mail bloqueado.")
        return False, f"'{destinatario}' está na lista de bloqueio.", ""
    erro = _validar_perfil(dados_perfil, exigir_curriculo=anexar_curriculo)
    if erro:
        return False, erro, ""

    assunto = linha_unica(assunto)  # Quebra de linha no assunto gera erro "folded header contains newline"
    message_id = message_id or gerar_message_id(dados_perfil["email_usuario"])  # Quem já gravou o envio passa o Message-ID que vai usar
    perfil = dados_perfil.get("_nome_perfil", "")
    for espera in (*ESPERAS_REENVIO_SEG, None):
        enviando = False  # A conexão já estava aberta e a mensagem começou a ir: a queda pode ter sido depois do aceite
        try:
            conexao = smtp or _abrir_smtp(dados_perfil)
            print_log(f"Enviando para {destinatario} (remetente: {dados_perfil['email_usuario']}) | Assunto: '{assunto}'")
            enviando = True
            resultado = conexao.send(to=destinatario, subject=assunto, contents=corpo,
                                     attachments=dados_perfil["curriculo_path"] if anexar_curriculo else None,
                                     headers=headers or None, message_id=message_id)
            if resultado is False or (isinstance(resultado, dict) and resultado):
                raise RuntimeError("o servidor não aceitou a mensagem (conexão perdida ou destinatário recusado)")
            if registrar_no_historico:
                salvar_log_envio(_caminho_log(), destinatario, assunto, modelo_log, "Sucesso", perfil=perfil)
            return True, "Enviado", message_id
        except Exception as e:
            detalhe = str(e)
            if "Username and Password not accepted" in detalhe or "535" in detalhe:
                detalhe = "Usuário/senha recusados pelo Gmail. Use uma 'Senha de app' (não a senha normal da conta)."
            if espera is not None and smtp is None and _falha_passageira(e):
                print_log(f"Falha passageira ao enviar para {destinatario} ({detalhe}). Tentando de novo em {espera} s.")
                time.sleep(espera)
                if enviando and not isinstance(e, smtplib.SMTPResponseException) and _ja_saiu(dados_perfil, message_id):
                    print_log(f"O e-mail para {destinatario} já tinha saído (está nos seus Enviados): não mando de novo.")
                    if registrar_no_historico:
                        salvar_log_envio(_caminho_log(), destinatario, assunto, modelo_log, "Sucesso", perfil=perfil)
                    return True, "Enviado", message_id
                continue
            print_log(f"Erro ao enviar para {destinatario}: {detalhe}")
            if smtp is None and reserva_configurada() and _vale_tentar_na_reserva(e):
                print_log(f"Tentando pela conta reserva ({config_mgr.get_config()['smtp_reserva_usuario']})...")
                cfg = config_mgr.get_config()
                return enviar_mensagem({**dados_perfil, "email_usuario": cfg["smtp_reserva_usuario"].strip(), "email_senha": cfg["smtp_reserva_senha"]}, destinatario, assunto, corpo, modelo_log,
                                       smtp=SmtpReserva(cfg), headers=headers, anexar_curriculo=anexar_curriculo, registrar_no_historico=registrar_no_historico,
                                       message_id=message_id)
            if registrar_no_historico:
                salvar_log_envio(_caminho_log(), destinatario, assunto, modelo_log, "Falha", detalhe, perfil)
            return False, detalhe, ""

def enviar_email_core(email_destino, assunto, corpo, modelo_usado_log, dados_perfil, smtp=None, info_vaga=None):
    """Envia o currículo e registra a candidatura no funil. Retorna (sucesso, detalhe). O envio fica gravado como 'em andamento' (com o
    Message-ID) até a candidatura estar registrada: se o app cair no meio, ele confere na pasta Enviados antes de mandar de novo."""
    import modules.envio_seguro as envio_seguro  # Import local: o envio seguro usa o banco
    import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
    if pausa_geral.ativa():
        return False, pausa_geral.motivo() + ": o currículo não foi enviado"
    if modelo_incompleto(corpo):  # A última barreira: nenhum caminho manda o currículo com '...' no lugar do texto
        print_log(f"Envio para {email_destino} barrado: {MOTIVO_INCOMPLETO}.")
        return False, f"{MOTIVO_INCOMPLETO}: o currículo não foi enviado"
    chave_do_envio = envio_seguro.chave("email", email_destino, assunto)
    if envio_seguro.pendente(chave_do_envio):
        return False, "um envio igual ficou sem confirmação quando o app fechou: o app confere a pasta Enviados antes de mandar de novo"
    message_id = gerar_message_id(dados_perfil.get("email_usuario") or "")
    info = info_vaga or {}
    envio_seguro.marcar_email(chave_do_envio, email_destino, assunto, message_id,
                              {chave: info.get(chave) for chave in ("empresa", "vaga", "origem", "compatibilidade", "texto_vaga", "categoria")} | {"modelo": modelo_usado_log})
    ok, detalhe, message_id = enviar_mensagem(dados_perfil, email_destino, assunto, corpo, modelo_usado_log, smtp=smtp, message_id=message_id)
    if not ok:  # Se o app cair antes daqui, o envio fica 'em andamento' para ser conferido na pasta Enviados
        envio_seguro.concluir_email(chave_do_envio)
    if ok:
        info = info_vaga or {}
        try:
            candidatura_id = cand_db.registrar_candidatura(
                email_destino, assunto=assunto, modelo=modelo_usado_log, perfil=dados_perfil.get("_nome_perfil", ""),
                remetente=dados_perfil.get("email_usuario", ""), message_id=message_id, empresa=info.get("empresa", ""),
                vaga=info.get("vaga", ""), origem=info.get("origem", ""), compatibilidade=info.get("compatibilidade"),
                texto_vaga=info.get("texto_vaga", ""), categoria=info.get("categoria", ""))
            registro.guardar_envio(candidatura_id, "E-mail", email_destino, assunto, corpo, dados_perfil.get("curriculo_path"), info.get("texto_vaga", ""),
                                   info.get("anuncio_imagem", ""), info.get("link", ""))
        except Exception as e:
            print_log(f"AVISO: o e-mail foi enviado, mas a candidatura não foi registrada no funil: {e}")
        envio_seguro.concluir_email(chave_do_envio)
    return ok, detalhe

def descrever_envio_anterior(email):
    """Texto sobre a candidatura anterior para o mesmo e-mail (ou None se nunca foi enviado)."""
    anterior = cand_db.ultima_para_destinatario(email)
    return descrever_candidatura(anterior) if anterior else ultimo_envio_com_sucesso(_caminho_log(), email)

def descrever_candidatura(candidatura):
    data = converter_data(candidatura["criado_em"])
    detalhes = " – ".join(p for p in (candidatura.get("empresa"), candidatura.get("vaga")) if p)
    return (f"{data:%d/%m/%Y}" if data else candidatura["criado_em"]) + (f" ({detalhes})" if detalhes else "") + f" — status: {candidatura['status']}"

def _confirmar_reenvio(email):
    anterior = descrever_envio_anterior(email)
    if not anterior:
        return True
    return msg_sim_nao("Envio Duplicado", f"Você já enviou currículo para {email} em {anterior}.\n\nEnviar novamente?")

def enviar_curriculo_agora(email_destino, assunto, corpo, modelo_usado_log, ao_concluir=None, info_vaga=None):
    """Valida e envia em segundo plano, mostrando o resultado ao final. Deve ser chamada pela thread da GUI."""
    if not email_destino:
        messagebox.showerror("Erro de Envio", "Nenhum e-mail de destino foi fornecido.")
        return False
    if modelo_incompleto(corpo):
        messagebox.showerror("Texto incompleto", TEXTO_INCOMPLETO)
        return False
    if esta_bloqueado(email_destino):
        messagebox.showwarning("E-mail Bloqueado", f"O e-mail '{email_destino}' está na lista de bloqueio.")
        return False
    dados = _dados_perfil_ativo()
    if (info_vaga or {}).get("categoria"):  # Vai o currículo do tipo da vaga, se você configurou um
        dados["curriculo_path"] = categorias.curriculo(info_vaga["categoria"], config_mgr.get_config(), dados.get("curriculo_path"))
    erro = _validar_perfil(dados)
    if erro:
        messagebox.showerror("Erro Configuração Perfil", erro)
        return False
    if not _confirmar_reenvio(email_destino):
        return False

    def _enviar():
        ok, detalhe = enviar_email_core(email_destino, assunto, corpo, modelo_usado_log, dados, info_vaga=info_vaga)
        if ok:
            msg_info("Sucesso!", f"Currículo enviado para {email_destino}!\nA candidatura foi adicionada ao funil.")
        else:
            msg_erro("Erro Envio E-mail", f"Falha ao enviar para {email_destino}:\n{detalhe}")
        if ao_concluir:
            na_ui(ao_concluir, ok)
        na_ui(_notificar_alteracao)

    executar_em_thread(_enviar)
    return True

def enviar_email_teste(dados_perfil):
    """Envia um e-mail de teste para o próprio remetente. Retorna (sucesso, detalhe)."""
    dados = dict(dados_perfil, _nome_perfil=dados_perfil.get("_nome_perfil", "teste"))
    erro = _validar_perfil(dados)
    if erro:
        return False, erro
    corpo = ("Este é um e-mail de teste do AutoCandidato.\n\n"
             "Se você recebeu esta mensagem com o currículo em anexo, o perfil está configurado corretamente.")
    try:
        _abrir_smtp(dados).send(to=dados["email_usuario"], subject="AutoCandidato - E-mail de teste", contents=corpo,
                                attachments=dados["curriculo_path"], message_id=gerar_message_id(dados["email_usuario"]))
        return True, "Enviado"
    except Exception as e:
        return False, str(e)

def _notificar_alteracao():
    """Atualiza o histórico e o funil depois de um envio."""
    popular_historico_envios()
    callback = _ref("ao_alterar_candidaturas")
    if callback:
        callback()


# --- Modelos de e-mail ---
def carregar_modelos_email():
    global _email_modelos
    _email_modelos = carregar_json(EMAIL_TEMPLATES_FILE, DEFAULT_EMAIL_TEMPLATES.copy()) or {}
    novos = [nome for nome in DEFAULT_EMAIL_TEMPLATES if nome not in _email_modelos]
    if novos:  # Modelos que vieram com uma versão nova do app aparecem para edição
        _email_modelos.update({nome: DEFAULT_EMAIL_TEMPLATES[nome] for nome in novos})
    completados = sorted(nome for nome, texto in _email_modelos.items() if isinstance(texto, str) and modelo_incompleto(texto))
    for nome in completados:
        _email_modelos[nome] = completar_modelo(_email_modelos[nome])
    if novos or completados:
        salvar_modelos_internamente()
    if completados:
        print_log(f"Modelo(s) de e-mail com '...' no lugar do texto: {', '.join(completados)}. Coloquei o texto padrão do app no lugar do '...'; "
                  "confira na página Modelos de E-mail.")
    return _email_modelos

def salvar_modelos_internamente():
    salvar_json_para_arquivo(_email_modelos, EMAIL_TEMPLATES_FILE, "Modelos de e-mail salvos.")

def popular_lista_modelos():
    lb = _ref("lb_modelos")
    if lb:
        lb.delete(0, END)
        for nome in sorted(_email_modelos):
            lb.insert(END, nome)
    atualizar_combobox_modelos_envio_manual()

def carregar_modelo_selecionado_para_edicao(event=None):
    lb = _ref("lb_modelos")
    sel = lb.curselection()
    if not sel:
        return
    nome = lb.get(sel[0])
    _ref("entry_nome_modelo_var").set(nome)
    _ref("text_corpo_modelo").delete("1.0", END)
    _ref("text_corpo_modelo").insert("1.0", _email_modelos.get(nome, ""))

def limpar_formulario_modelo():
    _ref("entry_nome_modelo_var").set("")
    _ref("text_corpo_modelo").delete("1.0", END)
    _ref("lb_modelos").selection_clear(0, END)
    _ref("entry_nome_modelo").focus()

def salvar_modelo_atual_gui():
    """Salva o modelo de e-mail atual ou cria um novo a partir do formulário."""
    nome = _ref("entry_nome_modelo_var").get().strip()
    corpo = _ref("text_corpo_modelo").get("1.0", END).strip()
    if not nome or nome == MENSAGEM_PERSONALIZADA:
        messagebox.showerror("Erro", "Informe um nome válido para o modelo.")
        return
    if not corpo:
        messagebox.showerror("Erro", "O corpo do modelo está vazio.")
        return
    if modelo_incompleto(corpo):
        messagebox.showerror("Texto incompleto", "O modelo tem uma linha só com '...' no lugar da mensagem. Escreva a mensagem no lugar do '...' "
                                                 "e salve de novo.")
        return

    lb = _ref("lb_modelos")
    sel = lb.curselection()
    nome_antigo = lb.get(sel[0]) if sel else None
    if nome in _email_modelos and nome != nome_antigo:
        if not messagebox.askyesno("Modelo Existente", f"Modelo '{nome}' já existe. Sobrescrever?"):
            return
    if nome_antigo and nome_antigo != nome and nome_antigo in _email_modelos:
        del _email_modelos[nome_antigo]

    _email_modelos[nome] = corpo
    salvar_modelos_internamente()
    popular_lista_modelos()
    limpar_formulario_modelo()
    print_log(f"Modelo '{nome}' salvo.")
    messagebox.showinfo("Sucesso", f"Modelo '{nome}' salvo!\nPlaceholders encontrados: {', '.join(encontrar_placeholders(corpo)) or 'nenhum'}")

def duplicar_modelo_selecionado_gui():
    """Cria uma cópia do modelo selecionado, para adaptar sem perder o original."""
    lb = _ref("lb_modelos")
    sel = lb.curselection()
    if not sel:
        messagebox.showwarning("Nenhum Modelo", "Selecione um modelo para duplicar.")
        return
    nome, numero = lb.get(sel[0]), 2
    while f"{nome} ({numero})" in _email_modelos:
        numero += 1
    _email_modelos[f"{nome} ({numero})"] = _email_modelos.get(nome, "")
    salvar_modelos_internamente()
    popular_lista_modelos()

def excluir_modelo_selecionado_gui():
    lb = _ref("lb_modelos")
    sel = lb.curselection()
    if not sel:
        messagebox.showwarning("Nenhum Modelo", "Selecione um modelo para excluir.")
        return
    nome = lb.get(sel[0])
    aviso = "\n\nSem ele, os follow-ups usarão o texto padrão." if nome == MODELO_FOLLOWUP else ""
    if messagebox.askyesno("Confirmar Exclusão", f"Excluir modelo '{nome}'?{aviso}") and nome in _email_modelos:
        del _email_modelos[nome]
        salvar_modelos_internamente()
        popular_lista_modelos()
        limpar_formulario_modelo()
        print_log(f"Modelo '{nome}' excluído.")

def atualizar_combobox_modelos_envio_manual():
    combo = _ref("combo_selecionar_modelo_manual")
    if not combo:
        return
    nomes = nomes_modelos_envio()
    valores = [MENSAGEM_PERSONALIZADA] + nomes
    combo.configure(values=valores)
    if combo.get() in valores:
        return  # Mantém a escolha do usuário
    padrao = config_mgr.get_config().get("modelo_email_padrao", "Modelo Padrão")
    combo.set(padrao if padrao in nomes else (nomes[0] if nomes else MENSAGEM_PERSONALIZADA))
    on_modelo_manual_selected()

def on_modelo_manual_selected(valor=None):
    """Ao escolher um modelo, copia o texto dele para o corpo (que continua editável)."""
    combo, texto = _ref("combo_selecionar_modelo_manual"), _ref("text_mensagem_manual")
    if not (combo and texto):
        return
    nome_sel = valor or combo.get()
    if nome_sel in _email_modelos:  # "Mensagem Personalizada" mantém o que o usuário digitou
        texto.delete("1.0", END)
        texto.insert("1.0", _email_modelos[nome_sel])

def escolher_modelo_email_dialogo():
    """Abre um diálogo para o usuário escolher um modelo de e-mail. Retorna o nome ou None."""
    global _ultimo_modelo_escolhido
    nomes = nomes_modelos_envio()
    if not nomes:
        messagebox.showwarning("Modelos", "Nenhum modelo de e-mail cadastrado. Crie um na página 'Modelos de E-mail'.")
        return None

    dialogo = tema.criar_dialogo(_ref("root"), "Selecionar Modelo", 440, 210)
    ctk.CTkLabel(dialogo, text="Escolha o modelo de e-mail:", font=tema.fonte(14, True)).pack(padx=20, pady=(22, 10))
    padrao = _ultimo_modelo_escolhido or config_mgr.get_config().get("modelo_email_padrao")
    var = StringVar(dialogo, value=padrao if padrao in nomes else nomes[0])
    ctk.CTkOptionMenu(dialogo, variable=var, values=nomes, width=340, dynamic_resizing=False).pack(padx=20)

    escolha = {"nome": None}
    def ok(event=None):
        escolha["nome"] = var.get()
        dialogo.destroy()

    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(pady=22)
    ctk.CTkButton(botoes, text="OK", width=120, command=ok).pack(side="left", padx=6)
    ctk.CTkButton(botoes, text="Cancelar", width=120, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="left", padx=6)
    dialogo.bind("<Return>", ok)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    tema.exibir_modal(dialogo)

    if escolha["nome"]:
        _ultimo_modelo_escolhido = escolha["nome"]
    return escolha["nome"]


# --- E-mails bloqueados ---
def carregar_emails_bloqueados():
    global _blocked_emails_list
    _blocked_emails_list = carregar_json(BLOCKED_EMAILS_FILE, list(DEFAULT_BLOCKED_EMAILS)) or []
    popular_lista_emails_bloqueados_gui()
    return _blocked_emails_list

def salvar_emails_bloqueados_para_arquivo():
    salvar_json_para_arquivo(sorted(set(_blocked_emails_list)), BLOCKED_EMAILS_FILE, "E-mails bloqueados salvos.")

def bloquear_email(email):
    """Adiciona à lista de bloqueio (usado também pelo funil para endereços que não existem)."""
    email = (email or "").strip().lower()
    if email and email not in _blocked_emails_list:
        _blocked_emails_list.append(email)
        salvar_emails_bloqueados_para_arquivo()
        popular_lista_emails_bloqueados_gui()
        print_log(f"'{email}' adicionado ao bloqueio.")
        return True
    return False

def adicionar_email_bloqueado_gui():
    var = _ref("entry_add_blocked_email_var")
    email = var.get().strip().lower()
    if not email:
        messagebox.showwarning("E-mail Vazio", "Digite um e-mail ou um domínio (ex.: @empresa.com).")
        return
    if not (re.fullmatch(REGEX_EMAIL, email) or re.fullmatch(r"@[a-z0-9.-]+\.[a-z]{2,}", email)):
        messagebox.showerror("Formato Inválido", "Use um e-mail (nome@empresa.com) ou um domínio (@empresa.com).")
        return
    if not bloquear_email(email):
        messagebox.showinfo("Já Existe", f"'{email}' já está bloqueado.")
        return
    var.set("")

def remover_email_bloqueado_gui():
    lb = _ref("lb_blocked_emails")
    sel = lb.curselection()
    if not sel:
        messagebox.showwarning("Nenhum E-mail", "Selecione um e-mail para remover.")
        return
    email = lb.get(sel[0])
    if messagebox.askyesno("Confirmar Remoção", f"Remover '{email}' do bloqueio?") and email in _blocked_emails_list:
        _blocked_emails_list.remove(email)
        salvar_emails_bloqueados_para_arquivo()
        popular_lista_emails_bloqueados_gui()
        print_log(f"'{email}' removido do bloqueio.")

def popular_lista_emails_bloqueados_gui():
    lb = _ref("lb_blocked_emails")
    if lb:
        lb.delete(0, END)
        for email in sorted(_blocked_emails_list):
            lb.insert(END, email)


# --- Histórico de envios ---
def _registros_filtrados():
    filtro_var = _ref("filtro_hist_var")
    filtro = filtro_var.get().strip().lower() if filtro_var else ""
    registros = ler_log_envios(_caminho_log())
    if filtro:
        registros = [r for r in registros if any(filtro in str(v).lower() for v in r.values())]
    return registros

def popular_historico_envios(event=None):
    """Popula a tabela com o histórico de envios (mais recentes primeiro)."""
    tree = _ref("tree_hist_envios")
    if not tree:
        return
    tree.delete(*tree.get_children())
    try:
        registros = _registros_filtrados()
    except Exception as e:
        print_log(f"Erro ao ler log para histórico: {e}")
        return
    for r in reversed(registros):
        status = r.get("status", "")
        tree.insert("", END, values=(r.get("data_hora", ""), r.get("destinatario", ""), r.get("assunto", ""),
                                     r.get("modelo", ""), status + (f" ({r['detalhe']})" if r.get("detalhe") else ""),
                                     r.get("perfil", "")), tags=("falha",) if status != "Sucesso" else ())

    label = _ref("label_resumo_hist")
    if label:
        sucessos = sum(1 for r in registros if r.get("status") == "Sucesso")
        destinos = len({r.get("destinatario", "").lower() for r in registros if r.get("status") == "Sucesso"})
        label.configure(text=f"Registros: {len(registros)}   •   Sucessos: {sucessos}   •   Falhas: {len(registros) - sucessos}   •   Destinatários únicos: {destinos}")

def exportar_historico_csv():
    """Exporta o histórico (com o filtro atual) para um CSV que abre corretamente no Excel."""
    registros = _registros_filtrados()
    if not registros:
        messagebox.showwarning("Histórico Vazio", "Não há registros para exportar.")
        return
    save_path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("Arquivo CSV", "*.csv")],
                                             title="Salvar Histórico de Envios como CSV")
    if not save_path:
        return
    try:
        # utf-8-sig + ";" = acentos e colunas corretos no Excel em português
        with open(save_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["Data/Hora", "Destinatário", "Assunto", "Modelo", "Status", "Detalhe", "Perfil"])
            for r in registros:
                writer.writerow([r.get("data_hora"), r.get("destinatario"), r.get("assunto"), r.get("modelo"),
                                 r.get("status"), r.get("detalhe"), r.get("perfil")])
        messagebox.showinfo("Exportado", f"Histórico exportado para\n{save_path}")
        print_log(f"Histórico exportado para {save_path}")
    except Exception as e:
        messagebox.showerror("Erro ao Exportar", f"Não foi possível exportar o histórico: {e}")


# --- Envio manual ---
def atualizar_contador_emails_gui_agora(event=None):
    emails = extrair_emails(_ref("entry_email_manual").get())
    bloqueados = sum(1 for e in emails if esta_bloqueado(e))
    _ref("label_contador_emails").configure(text=f"E-mails válidos: {len(emails)}" + (f" ({bloqueados} bloqueado(s))" if bloqueados else ""))

def enviar_manual_gui_agora():
    """Envia o currículo para todos os e-mails digitados, em segundo plano."""
    emails = [e for e in extrair_emails(_ref("entry_email_manual").get()) if not esta_bloqueado(e)]
    if not emails:
        messagebox.showwarning("Nenhum E-mail", "Nenhum e-mail válido (e não bloqueado) foi informado.")
        return

    dados = _dados_perfil_ativo()
    erro = _validar_perfil(dados)
    if erro:
        messagebox.showerror("Erro Configuração Perfil", erro)
        return

    # O texto da caixa é sempre o que vai no e-mail (o modelo apenas preenche a caixa)
    modelo_sel = _ref("combo_selecionar_modelo_manual").get()
    corpo_digitado = _ref("text_mensagem_manual").get("1.0", END).strip()
    if not corpo_digitado:
        messagebox.showerror("Erro", "O corpo do e-mail está vazio.")
        return
    modelo_log = modelo_sel if _email_modelos.get(modelo_sel, "").strip() == corpo_digitado else f"Personalizado (base: {modelo_sel})"

    assunto = formatar_corpo_email_com_placeholders(_ref("entry_assunto_manual").get().strip() or "Candidatura - {seu_primeiro_nome}")
    corpo_final = formatar_corpo_email_com_placeholders(corpo_digitado)
    if modelo_incompleto(corpo_final):
        messagebox.showerror("Texto incompleto", TEXTO_INCOMPLETO)
        return

    faltando = placeholders_restantes(corpo_final + " " + assunto)
    if faltando and not messagebox.askyesno("Placeholders sem valor", f"O e-mail ainda contém: {', '.join('{' + p + '}' for p in faltando)}\n\nEnviar mesmo assim?"):
        return

    ja_enviados = [e for e in emails if descrever_envio_anterior(e)]
    if ja_enviados:
        lista = "\n".join(f"- {e}" for e in ja_enviados[:5]) + ("\n- ..." if len(ja_enviados) > 5 else "")
        if messagebox.askyesno("Envios Duplicados", f"{len(ja_enviados)} destinatário(s) já receberam seu currículo:\n{lista}\n\nPular esses destinatários?"):
            emails = [e for e in emails if e not in ja_enviados]
            if not emails:
                messagebox.showinfo("Nada a Enviar", "Todos os destinatários já receberam o currículo.")
                return

    preview = "\n".join(f"- {e}" for e in emails[:3]) + (f"\n- ...e mais {len(emails) - 3}." if len(emails) > 3 else "")
    if not messagebox.askyesno("Confirmar", f"Enviar para {len(emails)} e-mail(s) usando o perfil '{dados['_nome_perfil']}'?\n\nAssunto: {assunto}\n\nDestinatários:\n{preview}"):
        return

    botao = _ref("btn_enviar_manual")
    texto_botao = botao.cget("text") if botao else ""
    if botao:
        botao.configure(state="disabled", text="Enviando...")
    intervalo = config_mgr.get_config().get("intervalo_entre_envios_seg", 5)

    def _enviar_lote():
        sucessos, falhas = 0, []
        smtp = None
        try:
            smtp = _abrir_smtp(dados)  # Uma única conexão para o lote inteiro
        except Exception as e:
            print_log(f"Não foi possível conectar ao servidor de e-mail: {e}")
        for i, email in enumerate(emails, start=1):
            na_ui(lambda i=i: botao and botao.configure(text=f"Enviando {i}/{len(emails)}..."))
            ok, detalhe = enviar_email_core(email, assunto, corpo_final, modelo_log, dados, smtp=smtp, info_vaga={"origem": "Envio manual"})
            if ok:
                sucessos += 1
            else:
                falhas.append(f"{email}: {detalhe}")
                smtp = None  # Se a conexão caiu, o próximo envio abre uma nova
            if i < len(emails):
                time.sleep(intervalo)  # Evita que o Gmail marque o envio em massa como spam

        def _finalizar():
            if botao:
                botao.configure(state="normal", text=texto_botao)
            _notificar_alteracao()
        na_ui(_finalizar)
        resumo = f"Concluído.\nSucessos: {sucessos}\nFalhas: {len(falhas)}"
        if falhas:
            resumo += "\n\n" + "\n".join(falhas[:5])
        msg_info("Resultado do Envio", resumo)

    executar_em_thread(_enviar_lote)
