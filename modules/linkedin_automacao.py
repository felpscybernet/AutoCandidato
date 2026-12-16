"""Candidatura simplificada no LinkedIn. Vem desligada: o LinkedIn proíbe automação e pode restringir a conta, e ligar é decisão sua.
O app só usa o login que você fez na janela do Chrome (nunca digita senha), respeita um limite baixo por dia, só envia formulários
que já vêm preenchidos e para de vez ao ver qualquer verificação: não tenta passar por CAPTCHA nem se esconder.
Ligada, ela começa em Ensaio: faz tudo de verdade menos o clique em 'Enviar candidatura' (para no botão e descarta o formulário), até você
escolher Valendo nas Configurações. Depois de 3 ensaios seguidos sem erro do robô, o app avisa que dá para deixar valendo."""
import os
import random
import re
import shutil
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import unquote

from .utils import converter_data, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.fotografia_pagina as fotografia
import modules.notificacoes as notificacoes
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

PASTA_PERFIL = "linkedin-profile"  # Mantém o login que você fez na janela do Chrome
URL_INICIAL = "https://www.linkedin.com/feed/"
TEMPO_MAX_LOGIN_SEG = 300
TEMPO_MAX_ENTRAR_SEG = 600  # Entrar e Trocar de conta: num Chrome novo, o LinkedIn pode pedir um código mandado para o seu e-mail
URL_MEU_PERFIL = "https://www.linkedin.com/in/me/"  # O LinkedIn leva este endereço ao perfil de quem está conectado
META_CONTA = "linkedin_conta_conectada"  # O perfil ('in/<nome>') da conta que está na janela do LinkedIn do app, quando se sabe
META_ENTROU = "linkedin_entrou_pelo_app_em"  # Quando você entrou na janela do LinkedIn do app pelo Entrar ou pelo Trocar de conta
MOTIVO_CONTA_ERRADA = "a janela do LinkedIn do app está em outra conta"
MOTIVO_SEM_CONTA_CONFERIDA = "o app ainda não sabe em qual conta a janela do LinkedIn dele está"
ENSAIO, VALENDO = "Ensaio", "Valendo"  # Os modos da candidatura simplificada (Configurações > LinkedIn)
ENSAIOS_PARA_VALER = 3  # Ensaios seguidos até o botão 'Enviar candidatura', sem erro do robô, antes de o app sugerir deixar valendo
ENSAIO_OK = "chegou até o botão Enviar candidatura"  # O ensaio em que o formulário inteiro já vinha preenchido
META_ENSAIOS_SEGUIDOS = "linkedin_ensaios_seguidos"
_FALHAS_DO_ROBO = ("o formulário não abriu", "não reconheci o próximo passo do formulário", "o formulário tem passos demais")
PAUSA_ENTRE_VAGAS_SEG = (45, 120)
PAUSA_DEPOIS_DE_VERIFICACAO_HORAS = 48
MAX_PASSOS = 10
TEMPO_MAX_PAGINA_SEG = 15
_PEDE_LOGIN = re.compile(r"(?i)linkedin\.com/(?:login|uas/login|authwall|signup)|/login\b")
_BLOQUEIO_NO_ENDERECO = re.compile(r"(?i)/checkpoint/|captcha|/challenge")
_BLOQUEIO_NA_PAGINA = re.compile(r"(?i)verifica[cç][aã]o de seguran[cç]a|security (?:check|verification)|n[aã]o sou um rob[oô]|not a robot|"
                                 r"conta .{0,30}(?:restrita|bloqueada)|account .{0,30}restricted|limite .{0,30}candidaturas|"
                                 r"(?:limit|maximum) .{0,30}applications")
_CANDIDATURA_ENVIADA = re.compile(r"(?i)candidatura (?:foi )?enviada|application (?:was )?sent|sua candidatura foi")

_JS_BOTAO_CANDIDATURA = r"""
return Array.from(document.querySelectorAll('button, [role="button"]'))
  .find(b => b.getClientRects().length > 0 && !b.disabled &&
             /candidatura simplificada|easy apply/i.test((b.getAttribute('aria-label') || '') + ' ' + (b.innerText || ''))) || null;
"""
# O passo atual do formulário: os botões, quantos campos obrigatórios estão vazios e um resumo para saber se a tela mudou
_JS_PASSO = r"""
const dialogo = Array.from(document.querySelectorAll('[role="dialog"]')).filter(d => d.getClientRects().length > 0).pop();
if (!dialogo) return null;
const rotulo = b => ((b.getAttribute('aria-label') || '') + ' ' + (b.innerText || '')).trim();
const botoes = Array.from(dialogo.querySelectorAll('button, [role="button"]')).filter(b => b.getClientRects().length > 0 && !b.disabled);
const achar = padrao => botoes.find(b => padrao.test(rotulo(b))) || null;
const obrigatorios = Array.from(dialogo.querySelectorAll('input, select, textarea'))
    .filter(c => c.type !== 'hidden' && (c.required || c.getAttribute('aria-required') === 'true'));
const vazio = c => {
  if (c.type === 'radio') return !dialogo.querySelector(`input[type="radio"][name="${CSS.escape(c.name)}"]:checked`);
  if (c.type === 'checkbox') return !c.checked;
  if (c.type === 'file') return !c.files.length;
  return !(c.value || '').trim() || /^selecion|^select an/i.test(c.tagName === 'SELECT' ? c.options[c.selectedIndex].text : '');
};
return {enviar: achar(/^(enviar candidatura|submit application)/i), revisar: achar(/^(revis|review)/i),
        avancar: achar(/^(avan[cç]ar|pr[oó]xim|next|continu)/i), vazios: obrigatorios.filter(vazio).length,
        erro: !!dialogo.querySelector('[role="alert"], .artdeco-inline-feedback--error'), resumo: (dialogo.innerText || '').slice(0, 400)};
"""
_JS_FECHAR = r"""
const dialogo = Array.from(document.querySelectorAll('[role="dialog"]')).filter(d => d.getClientRects().length > 0).pop();
const fechar = dialogo && Array.from(dialogo.querySelectorAll('button, [role="button"]'))
    .find(b => /fechar|dismiss|cancelar|cancel/i.test(b.getAttribute('aria-label') || b.innerText || ''));
if (fechar) fechar.click();
return !!fechar;
"""
_JS_DESCARTAR = r"""
const botao = Array.from(document.querySelectorAll('[role="dialog"] button, [role="alertdialog"] button'))
    .find(b => /^(descartar|discard)/i.test((b.getAttribute('aria-label') || b.innerText || '').trim()));
if (botao) botao.click();
return !!botao;
"""

_rodando = threading.Lock()


# --- Limites ---
def _hoje():
    return f"linkedin_candidaturas:{datetime.now():%Y-%m-%d}"

def candidaturas_hoje():
    return int(cand_db.meta_obter(_hoje(), 0) or 0)

def pausado_ate():
    """Até quando os robôs do LinkedIn (candidatura e post) ficam parados depois de uma verificação, ou None."""
    ate = converter_data(cand_db.meta_obter("linkedin_pausado_ate"))
    return ate if ate and ate > datetime.now() else None

def em_ensaio(cfg=None):
    """A candidatura simplificada está em ensaio (vai até o botão 'Enviar candidatura' e para). Fica assim até você escolher Valendo."""
    return ((cfg or config_mgr.get_config()).get("linkedin_auto_modo") or ENSAIO) != VALENDO

def ensaios_seguidos():
    return int(cand_db.meta_obter(META_ENSAIOS_SEGUIDOS, 0) or 0)

def _cabe_no_modo(vaga, ensaio):
    """Em ensaio, só a vaga que nunca foi ensaiada. Valendo, também a que o ensaio levou até o botão de enviar (não a que ficou para você)."""
    feito = cand_db.meta_obter(f"linkedin_ensaio:{vaga['id']}")
    return feito is None if ensaio else feito in (None, ENSAIO_OK)

def vagas_elegiveis(ensaio=None):
    """Tarefas do LinkedIn ainda não tentadas, com nota suficiente, das melhores para as piores."""
    ensaio = em_ensaio() if ensaio is None else ensaio
    minimo = int(config_mgr.get_config().get("linkedin_nota_minima", 0) or 0)
    candidatas = [v for v in cand_db.vagas_com_decisao(vagas.INSCRICAO_LINK) if "linkedin.com/jobs/view/" in (v["link"] or "")
                  and not v["tentativas_envio"] and not v["candidatura_id"] and (not minimo or (v["compatibilidade"] or 0) >= minimo)
                  and _cabe_no_modo(v, ensaio)]
    return sorted(candidatas, key=lambda v: (v["compatibilidade"] or 0), reverse=True)

def _quantas_cabem():
    return max(0, int(config_mgr.get_config().get("linkedin_limite_dia", 5) or 0) - candidaturas_hoje())


# --- Qual conta está na janela do app ---
def perfil_do_endereco(endereco):
    """'fulano-123' de 'https://www.linkedin.com/in/fulano-123/?x=1' ou de 'fulano-123' sozinho (o atalho 'me' não conta); '' se não é perfil."""
    texto = str(endereco or "").strip()
    achado = re.search(r"linkedin\.com/in/([^/?#\s]+)", texto, re.I)
    if achado:
        perfil = unquote(achado.group(1)).strip().lower()
    else:
        perfil = texto.lower() if re.fullmatch(r"[\w%-]{3,100}", texto) else ""
    return "" if perfil == "me" else perfil

def conta_conectada():
    """O perfil da conta que está na janela do LinkedIn do app (anotado no último Entrar ou Trocar de conta), ou ''."""
    return cand_db.meta_obter(META_CONTA) or ""

def conta_errada(cfg=None):
    """O perfil da janela do app quando ele não é o do Endereço do seu LinkedIn das Configurações; '' se é o mesmo ou se não dá para saber."""
    conectada = conta_conectada()
    minha = perfil_do_endereco((cfg or config_mgr.get_config()).get("meu_linkedin"))
    return conectada if conectada and minha and conectada != minha else ""

def conta_conferida():
    """Você já entrou na janela do LinkedIn do app pelo Entrar ou pelo Trocar de conta (desde a 4.22.1), ou o app já viu a conta dela."""
    return bool(conta_conectada() or cand_db.meta_obter(META_ENTROU))

def texto_sem_conta_conferida():
    return (f"{MOTIVO_SEM_CONTA_CONFERIDA}: clique em Entrar (ou em Trocar de conta), em Configurações > LinkedIn, e entre na conta certa. "
            "Até lá, o post não sai sozinho")

def texto_conta_errada(perfil):
    return (f"{MOTIVO_CONTA_ERRADA} (linkedin.com/in/{perfil}), e não na do Endereço do seu LinkedIn das Configurações. "
            "Clique em Trocar de conta, em Configurações > LinkedIn")


# --- Robô ---
class RoboLinkedIn:
    def __init__(self, criar_driver=None, parar=None, url_inicial=URL_INICIAL, pausa_entre_vagas=PAUSA_ENTRE_VAGAS_SEG, url_meu_perfil=URL_MEU_PERFIL,
                 ensaio=False):
        self.criar_driver = criar_driver or (lambda: wpp.criar_driver(PASTA_PERFIL, aviso_de_automacao=True))  # Não esconde que é um robô
        self.ensaio = ensaio  # Ensaio: tudo de verdade, menos o clique em 'Enviar candidatura'
        self.passos = 0
        self.parar = parar or threading.Event()
        self.url_inicial = url_inicial
        self.url_meu_perfil = url_meu_perfil
        self.pausa_entre_vagas = pausa_entre_vagas
        self.driver = None
        self.bloqueado = False

    def _endereco(self):
        return self.driver.current_url or ""

    def _texto(self):
        return self.driver.execute_script("return document.body ? document.body.innerText : '';") or ""

    def _verificar_bloqueio(self):
        """Qualquer verificação para tudo: quem resolve é você, na janela do LinkedIn."""
        if _BLOQUEIO_NO_ENDERECO.search(self._endereco()) or _BLOQUEIO_NA_PAGINA.search(self._texto()[:5000]):
            self.bloqueado = True
            ate = datetime.now() + timedelta(hours=PAUSA_DEPOIS_DE_VERIFICACAO_HORAS)
            cand_db.meta_salvar("linkedin_pausado_ate", ate.strftime("%Y-%m-%d %H:%M:%S"))
            print_log(f"⛔ LinkedIn: apareceu uma verificação ou um aviso. Robôs do LinkedIn parados até {ate:%d/%m %H:%M}. Resolva no próprio LinkedIn.")
            notificacoes.notificar("⛔ LinkedIn pediu verificação", f"O app parou as candidaturas e o post pelo Chrome até {ate:%d/%m às %H:%M}. Confira a sua conta no LinkedIn.")
        return self.bloqueado

    def _aguardar_login(self, tempo_max=TEMPO_MAX_LOGIN_SEG, esperar_codigo=False):
        """Espera você entrar na janela do Chrome. O app nunca digita nem guarda a senha do LinkedIn. Com esperar_codigo (Entrar e Trocar de
        conta), o código que o LinkedIn pede ao entrar num Chrome novo (/checkpoint/) é parte do login: o app espera você digitar."""
        limite = time.monotonic() + tempo_max
        avisou = False
        while time.monotonic() < limite and not self.parar.is_set():
            endereco = self._endereco()
            if not (_PEDE_LOGIN.search(endereco) or (esperar_codigo and _BLOQUEIO_NO_ENDERECO.search(endereco))):
                return True
            if not avisou:
                print_log(f"LinkedIn: entre na sua conta na janela do Chrome que abriu. O app espera {tempo_max // 60} minutos.")
                avisou = True
            self.parar.wait(2)
        return False

    def _anotar_conta(self):
        """Depois do Entrar: abre o seu perfil pelo atalho /in/me/ só para saber em qual conta a janela está (não clica em nada). Retorna o
        perfil ('' se não deu para saber)."""
        try:
            self.driver.get(self.url_meu_perfil)
            perfil = self._esperar(lambda: perfil_do_endereco(self._endereco()), TEMPO_MAX_PAGINA_SEG) or ""
        except Exception as e:  # Saber a conta nunca atrapalha o login (a janela fechada, sim, para tudo)
            if e.__class__.__name__ in ("InvalidSessionIdException", "NoSuchWindowException"):
                raise
            perfil = ""
        if not perfil:
            print_log("LinkedIn: não deu para saber em qual conta a janela do app está.")
            return ""
        cand_db.meta_salvar(META_CONTA, perfil)
        print_log(f"LinkedIn: a janela do app está na conta linkedin.com/in/{perfil}.")
        errada = conta_errada()
        if errada:
            print_log(f"⚠ LinkedIn: {texto_conta_errada(errada)}.")
            notificacoes.notificar("⚠ LinkedIn em outra conta", f"A janela do LinkedIn do app está na conta linkedin.com/in/{errada}, mas o Endereço do "
                                   "seu LinkedIn nas Configurações é outro. Enquanto isso, os robôs do LinkedIn não publicam nem se candidatam. "
                                   "Para trocar: Configurações > LinkedIn > Trocar de conta.", chave=f"linkedin_conta:{errada}")
        return perfil

    def _esperar(self, condicao, segundos):
        limite = time.monotonic() + segundos
        while time.monotonic() < limite and not self.parar.is_set():
            resultado = condicao()
            if resultado:
                return resultado
            time.sleep(0.3)
        return None

    def _desistir_do_formulario(self):
        self.driver.execute_script(_JS_FECHAR)
        self._esperar(lambda: self.driver.execute_script(_JS_DESCARTAR), 2)

    def _preencher_passos(self):
        """Segue o formulário só enquanto ele já vem preenchido. Retorna '' se enviou, ENSAIO_OK se o ensaio chegou ao botão de enviar,
        ou o que faltou."""
        for self.passos in range(1, MAX_PASSOS + 1):
            passo = self._esperar(lambda: self.driver.execute_script(_JS_PASSO), 5)
            if not passo:
                return "o formulário não abriu"
            if passo["vazios"] or passo["erro"]:
                return "o formulário pede informações que só você pode responder"
            botao = passo["enviar"] or passo["revisar"] or passo["avancar"]
            if not botao:
                return "não reconheci o próximo passo do formulário"
            enviou = bool(passo["enviar"])
            if enviou and self.ensaio:  # Para aqui: quem decide enviar de verdade é você (Configurações > LinkedIn > Valendo)
                return ENSAIO_OK
            self.driver.execute_script("arguments[0].click();", botao)
            if enviou:
                return "" if self._esperar(lambda: _CANDIDATURA_ENVIADA.search(self._texto()), TEMPO_MAX_PAGINA_SEG) else "o LinkedIn não confirmou o envio"
            mudou = self._esperar(lambda: (self.driver.execute_script(_JS_PASSO) or {}).get("resumo") != passo["resumo"], 4)
            if not mudou:
                return "o formulário pede informações que só você pode responder"
        return "o formulário tem passos demais"

    def candidatar(self, vaga):
        """Abre a vaga e faz a candidatura simplificada. Retorna '' se enviou, ou o motivo de ter ficado para você."""
        self.driver.get(vaga["link"])
        botao = self._esperar(lambda: self._verificar_bloqueio() or self.driver.execute_script(_JS_BOTAO_CANDIDATURA), TEMPO_MAX_PAGINA_SEG)
        if self.bloqueado:
            return "o LinkedIn pediu uma verificação"
        if not botao:
            return "esta vaga não tem candidatura simplificada"
        self.driver.execute_script("arguments[0].click();", botao)
        falta = self._preencher_passos()
        if falta in _FALHAS_DO_ROBO:  # A caixa-preta para ajustar o robô à página de verdade (sem textos nem números)
            fotografia.fotografar(self.driver, "linkedin", f"candidatura: {falta}")
        if falta and not self._verificar_bloqueio():
            self._desistir_do_formulario()  # No ensaio, o formulário que chegou ao botão de enviar também é descartado
        return falta

    def _registrar_ensaio(self, vaga, falta):
        cand_db.meta_salvar(f"linkedin_ensaio:{vaga['id']}", falta)  # A mesma vaga não é ensaiada de novo
        cand_db.meta_salvar(_hoje(), candidaturas_hoje() + 1)  # O ensaio conta no limite do dia: o LinkedIn vê o formulário aberto
        nome = vaga["cargo"] or "vaga"
        if falta == ENSAIO_OK:
            seguidos = ensaios_seguidos() + 1
            cand_db.meta_salvar(META_ENSAIOS_SEGUIDOS, seguidos)
            cand_db.atualizar_vaga_recebida(vaga["id"], motivo="Ensaio da candidatura simplificada: o app foi até o botão Enviar candidatura e "
                                                               "parou, sem enviar. Inscreva-se você pelo link.")
            print_log(f"LinkedIn (ensaio): '{nome}' chegou até o botão Enviar candidatura em {self.passos} passo(s), e o app parou sem enviar "
                      f"({min(seguidos, ENSAIOS_PARA_VALER)} de {ENSAIOS_PARA_VALER} ensaios seguidos sem erro).")
            if seguidos == ENSAIOS_PARA_VALER:
                notificacoes.notificar("✅ Candidatura do LinkedIn passou nos ensaios",
                                       f"O robô da candidatura simplificada foi até o botão Enviar candidatura em {seguidos} vagas seguidas, sem erro, "
                                       "e não enviou nenhuma. Para ele enviar de verdade: Configurações > LinkedIn > Candidatura simplificada: Valendo.",
                                       chave="linkedin_ensaios_ok")
            return
        if falta in _FALHAS_DO_ROBO:  # Erro do robô: a contagem recomeça
            cand_db.meta_salvar(META_ENSAIOS_SEGUIDOS, 0)
            print_log(f"LinkedIn (ensaio): '{nome}': {falta}. A contagem de ensaios sem erro recomeça.")
        else:  # Pergunta que só você responde, vaga sem candidatura simplificada: não é erro do robô
            print_log(f"LinkedIn (ensaio): '{nome}' ficou para você: {falta}.")
        cand_db.atualizar_vaga_recebida(vaga["id"], motivo=f"Candidatura pelo LinkedIn ficou para você: {falta}.")

    def _registrar(self, vaga, falta):
        if self.ensaio:
            self._registrar_ensaio(vaga, falta)
            return
        if falta:
            cand_db.somar_tentativa_de_envio(vaga["id"])
            cand_db.atualizar_vaga_recebida(vaga["id"], motivo=f"Candidatura pelo LinkedIn ficou para você: {falta}.")
            print_log(f"LinkedIn: '{vaga['cargo'] or 'vaga'}' ficou para você: {falta}.")
            return
        vagas.concluir_tarefa(vaga["id"])
        cand_db.atualizar_vaga_recebida(vaga["id"], motivo="Candidatura simplificada enviada pelo app no LinkedIn.")
        cand_db.meta_salvar(_hoje(), candidaturas_hoje() + 1)
        print_log(f"LinkedIn: candidatura enviada para '{vaga['cargo'] or 'vaga'}'.")

    def executar(self, fila, entrando=False):
        """Abre o Chrome, espera o seu login e faz as candidaturas da fila. entrando: veio do Entrar ou do Trocar de conta (espera o código que o
        LinkedIn pedir e anota em qual conta a janela ficou)."""
        self.driver = self.criar_driver()
        try:
            self.driver.get(self.url_inicial)
            if not self._aguardar_login(TEMPO_MAX_ENTRAR_SEG if entrando else TEMPO_MAX_LOGIN_SEG, esperar_codigo=entrando) or self._verificar_bloqueio():
                return
            print_log("LinkedIn: conta conectada.")
            if entrando:
                cand_db.meta_salvar(META_ENTROU, cand_db.agora())  # Você entrou (ou conferiu) pela janela do app: o post sozinho pode sair
                self._anotar_conta()
            self.driver.execute_cdp_cmd("Emulation.setFocusEmulationEnabled", {"enabled": True})  # Funciona com a janela minimizada
            if config_mgr.get_config().get("whatsapp_minimizar", False):
                self.driver.minimize_window()
            for indice, vaga in enumerate(fila):
                if self.parar.is_set() or self.bloqueado or not _quantas_cabem():
                    return
                if indice and self.parar.wait(random.uniform(*self.pausa_entre_vagas)):
                    return
                falta = self.candidatar(vaga)
                if not self.bloqueado:
                    self._registrar(vaga, falta)
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass


def _rodar(fila, entrando=False):
    try:
        RoboLinkedIn(ensaio=em_ensaio()).executar(fila, entrando=entrando)
    except Exception as e:
        if e.__class__.__name__ in ("InvalidSessionIdException", "NoSuchWindowException"):
            print_log("LinkedIn: a janela do Chrome foi fechada antes de terminar. Para entrar na conta, clique em Entrar e espere a janela fechar sozinha.")
        else:
            print_log(f"LinkedIn: erro no robô ({e.__class__.__name__}: {str(e).splitlines()[0][:150]}).")
    finally:
        _rodando.release()

def iniciar_se_ligado(momento=None):
    """Chamada nas verificações periódicas. Só age com a chave ligada, no horário comercial e dentro do limite do dia."""
    momento = momento or datetime.now()
    cfg = config_mgr.get_config()
    if not cfg.get("linkedin_auto_ativo", False) or pausado_ate() or not 7 <= momento.hour < 21 or not _quantas_cabem():
        return False
    if conta_errada(cfg) or not conta_conferida():  # Candidatura na conta errada (ou sem saber a conta), nunca
        return False
    if wpp.tela_ocupada():  # Jogo ou vídeo em tela cheia na frente: a janela do robô não abre por cima; tenta na próxima verificação
        return False
    fila = vagas_elegiveis()[:_quantas_cabem()]
    if not fila or not _rodando.acquire(blocking=False):
        return False
    threading.Thread(target=_rodar, args=(fila,), daemon=True).start()
    return True

def abrir_para_entrar():
    """Abre a janela do LinkedIn para você entrar na conta. Fecha sozinha depois do login (e de anotar em qual conta ela ficou)."""
    if not _rodando.acquire(blocking=False):
        return False
    threading.Thread(target=_rodar, args=([],), kwargs={"entrando": True}, daemon=True).start()
    return True

def esquecer_a_conta():
    """Apaga o login do LinkedIn guardado na janela do app: a pasta do perfil do Chrome do app (a sua conta no LinkedIn não muda nada).
    Chame com a trava dos robôs do LinkedIn na mão. '' se esqueceu; senão, o motivo."""
    import modules.manutencao as manutencao  # Import local: a manutenção importa este módulo
    pasta = os.path.abspath(PASTA_PERFIL)
    try:
        presos = manutencao.chrome_preso((PASTA_PERFIL,))  # Só o Chrome com o perfil do LinkedIn do app; o seu Chrome usa outro perfil
    except Exception:
        presos = []
    if presos:
        manutencao._encerrar(presos)
        time.sleep(2)  # O Windows solta a pasta logo depois
    if os.path.isdir(pasta):
        lixo = f"{pasta}.apagar-{datetime.now():%Y%m%d%H%M%S}"
        try:
            os.replace(pasta, lixo)  # Primeiro tira do lugar (de uma vez); depois apaga com calma
        except OSError:
            return "uma janela do Chrome do LinkedIn do app ainda está aberta. Feche-a e tente de novo"
        shutil.rmtree(lixo, ignore_errors=True)
    cand_db.meta_salvar(META_CONTA, "")
    cand_db.meta_salvar(META_ENTROU, "")
    print_log("LinkedIn: o app esqueceu a conta que estava na janela do LinkedIn dele (a sua conta no LinkedIn não mudou).")
    return ""

def trocar_de_conta():
    """Esquece a conta da janela do LinkedIn do app e abre a janela para você entrar na conta certa. '' se abriu; senão, o motivo."""
    if not _rodando.acquire(blocking=False):
        return "o robô do LinkedIn está trabalhando agora. Tente de novo daqui a pouco"
    try:
        motivo = esquecer_a_conta()
    except Exception as e:
        motivo = f"não deu para esquecer a conta ({e.__class__.__name__})"
    if motivo:
        _rodando.release()
        return motivo
    threading.Thread(target=_rodar, args=([],), kwargs={"entrando": True}, daemon=True).start()
    return ""
