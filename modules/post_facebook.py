"""Robô que escreve o post do dia no Facebook e deixa o clique em Publicar com você. A API do Facebook só publica em Páginas, nunca no
perfil pessoal, e o robô nunca clica em Publicar: ele abre o Facebook numa janela própria do Chrome (perfil facebook-profile, com o login
que você fizer nela; o app nunca digita nem guarda a sua senha), clica em 'No que você está pensando?', escreve o texto e espera você
publicar. Não esconde que o Chrome está sendo controlado e para ao ver uma verificação. Se ele não conseguir, a tela do post copia o texto
e abre o Facebook no seu navegador."""
import re
import threading
import time

from .utils import print_log
import modules.fotografia_pagina as fotografia
import modules.whatsapp_automation as wpp

URL_DO_FACEBOOK = "https://www.facebook.com/"
PASTA_PERFIL = "facebook-profile"  # O login que você faz na janela do robô fica nesta pasta, que não vai para o GitHub
TEMPO_MAX_LOGIN_SEG = 300
TEMPO_MAX_PAGINA_SEG = 25
TEMPO_MAX_CAIXA_SEG = 10
TEMPO_MAX_ESPERANDO_VOCE_SEG = 900  # A janela espera você publicar (ou fechar a caixa) por até 15 minutos
TEMPO_DEPOIS_DE_FECHAR_SEG = 3  # Depois do seu Publicar, o Facebook termina de enviar o post antes de a janela fechar
VEZES_SE_A_CAIXA_MUDAR = 3
SEM_LOGIN = "você não entrou no Facebook na janela do Chrome a tempo"
VERIFICACAO = "o Facebook pediu uma verificação: resolva no próprio Facebook"
SEM_CAIXA = "não achei a caixa de publicação do Facebook"
SEM_TEXTO = "o texto não ficou na caixa de publicação do Facebook"
FECHADA = "a janela do Facebook foi fechada antes de o texto ser escrito"
OCUPADO = "o robô do Facebook já está com uma janela aberta"
_JANELA_FECHADA = ("InvalidSessionIdException", "NoSuchWindowException")
_VERIFICACAO_NO_ENDERECO = re.compile(r"(?i)/checkpoint|two_step_verification|captcha")
_AVISO_DE_VERIFICACAO = re.compile(r"(?i)verifica[cç][aã]o de seguran[cç]a|security check|n[aã]o sou um rob[oô]|not a robot|"
                                   r"confirme (?:que [eé] voc[eê]|sua identidade)|confirm (?:it'?s you|your identity)|"
                                   r"conta .{0,30}(?:restrita|bloqueada|suspensa)|account .{0,30}(?:restricted|locked|suspended)")
_rodando = threading.Lock()

_JS_BUSCA = r"""
const visivel = e => e.getClientRects().length > 0;
const rotulo = e => ((e.getAttribute('aria-label') || '') + ' ' + (e.innerText || '')).replace(/\s+/g, ' ').trim();
"""
# Sem login, o Facebook mostra a tela de entrar no próprio endereço facebook.com/: o sinal é o campo de senha à vista
_JS_PEDE_LOGIN = _JS_BUSCA + r"""
return /\/login/.test(location.pathname) || Array.from(document.querySelectorAll('input[type="password"]')).some(visivel);
"""
# Só os títulos, os alertas e as janelas por cima contam como aviso: os posts do feed podem falar em verificação
_JS_AVISOS = _JS_BUSCA + r"""
return Array.from(document.querySelectorAll('h1, h2, [role="alert"], [role="alertdialog"], [role="dialog"]')).filter(visivel)
  .map(e => e.innerText || '').join('\n').slice(0, 5000);
"""
# 'No que você está pensando?': o menor elemento clicável com esse texto, fora das janelas por cima. Acha e clica numa chamada só
_JS_CLICAR_PENSANDO = _JS_BUSCA + r"""
const PENSANDO = /no que voc[eê] est[aá] pensando|what'?s on your mind|criar (uma )?publica[cç][aã]o|create (a )?post/i;
const achados = Array.from(document.querySelectorAll('[role="button"], button')).filter(visivel)
  .filter(b => !b.closest('[role="dialog"]') && PENSANDO.test(rotulo(b).slice(0, 120)));
achados.sort((a, b) => rotulo(a).length - rotulo(b).length);
if (!achados.length) return false;
achados[0].click();
return true;
"""
# O campo do post: na última janela aberta com campo editável, o primeiro que não é de comentário, mensagem ou pesquisa
_JS_CAIXA = _JS_BUSCA + r"""
const OUTRA_COISA = /coment|comment|mensagem|message|pesquis|search|respond|reply/i;
const campos = d => Array.from(d.querySelectorAll('[contenteditable="true"]')).filter(visivel)
  .filter(c => !OUTRA_COISA.test((c.getAttribute('aria-label') || '') + ' ' + (c.getAttribute('aria-placeholder') || '')));
const janelas = Array.from(document.querySelectorAll('[role="dialog"]')).filter(visivel).filter(d => campos(d).length);
const campo = janelas.length ? campos(janelas[janelas.length - 1])[0] : null;
"""
_JS_CAMPO = _JS_CAIXA + "return campo;"
_JS_TEXTO_DO_CAMPO = _JS_CAIXA + "return campo ? (campo.innerText || '') : '';"
_JS_LIMPAR = _JS_CAIXA + r"""
if (campo) { campo.focus(); document.execCommand('selectAll', false, null); document.execCommand('delete', false, null); }
"""
# A caixa continua aberta enquanto houver o campo do post ou uma janela com Publicar ou Avançar (o Avançar leva a uma segunda tela, sem
# o campo, onde fica o Publicar): a janela do robô só fecha depois disso
_JS_CAIXA_ABERTA = _JS_CAIXA + r"""
const BOTOES = /^(publicar|postar|post|avan[cç]ar|next)$/i;
return !!campo || Array.from(document.querySelectorAll('[role="dialog"]')).filter(visivel)
  .some(d => Array.from(d.querySelectorAll('[role="button"], button')).some(b => BOTOES.test((b.getAttribute('aria-label') || b.innerText || '').trim())));
"""
# Para o log, quando o robô não acha a caixa: o endereço, as janelas, os campos e os botões da área de publicação, sem nomes (o rótulo
# 'No que você está pensando, <nome>?' é cortado na vírgula)
_JS_DIAGNOSTICO = _JS_BUSCA + r"""
const COMECO = /^(no que|what|criar|create|publicar|post|entrar|log in|foto|v[ií]deo|fechar|close|avan[cç]ar|next)/i;
const botoes = Array.from(new Set(Array.from(document.querySelectorAll('[role="button"], button')).filter(visivel)
  .map(b => rotulo(b).split(',')[0].slice(0, 40)).filter(t => COMECO.test(t)))).slice(0, 12);
return {endereco: location.pathname, titulo: (document.title || '').slice(0, 60), botoes: botoes,
        janelas: Array.from(document.querySelectorAll('[role="dialog"]')).filter(visivel).length,
        campos: Array.from(document.querySelectorAll('[contenteditable="true"]')).filter(visivel).length};
"""


class RoboDoFacebook:
    """Abre o Facebook com o seu login, escreve o post e espera você publicar. Nunca clica em Publicar."""

    def __init__(self, criar_driver=None, url=URL_DO_FACEBOOK, parar=None):
        self.criar_driver = criar_driver or (lambda: wpp.criar_driver(PASTA_PERFIL, aviso_de_automacao=True))  # Não esconde que é um robô
        self.url = url
        self.parar = parar or threading.Event()
        self.driver = None
        self.escrito = False

    def _js(self, js, *args):
        return self.driver.execute_script(js, *args)

    def _esperar(self, condicao, segundos):
        """Espera a condição. Erro de página que está mudando conta como 'ainda não' (o robô nunca clica em Publicar, então olhar de novo
        não repete nada); a janela fechada para tudo."""
        limite = time.monotonic() + segundos
        while time.monotonic() < limite and not self.parar.is_set():
            try:
                resultado = condicao()
            except Exception as e:
                if e.__class__.__name__ in _JANELA_FECHADA:
                    raise
                resultado = None
            if resultado:
                return resultado
            time.sleep(0.3)
        return None

    def _verificacao(self):
        return bool(_VERIFICACAO_NO_ENDERECO.search(self.driver.current_url or "") or _AVISO_DE_VERIFICACAO.search(self._js(_JS_AVISOS) or ""))

    def _entrar(self):
        """Espera você entrar na janela do Chrome, com o código de confirmação se o Facebook pedir. O app nunca digita nem guarda a senha."""
        if not self._js(_JS_PEDE_LOGIN):
            return True
        print_log(f"Facebook: entre na sua conta na janela do Chrome que abriu. O app espera {TEMPO_MAX_LOGIN_SEG // 60} minutos e não vê a sua senha.")
        return bool(self._esperar(lambda: not self._js(_JS_PEDE_LOGIN) and not self._verificacao(), TEMPO_MAX_LOGIN_SEG))

    def _diagnostico(self, motivo):
        """Uma linha no log com o que havia na página, e a fotografia limpa (todo texto vira 'x'), para ajustar o robô ao Facebook de verdade."""
        try:
            d = self._js(_JS_DIAGNOSTICO) or {}
        except Exception as e:
            print_log(f"Facebook (diagnóstico): {motivo}; não deu para ler a página ({e.__class__.__name__}).")
            return
        print_log(f"Facebook (diagnóstico): {motivo}. Página {d.get('endereco')} ('{d.get('titulo')}'), {d.get('janelas')} janela(s) aberta(s), "
                  f"{d.get('campos')} campo(s) de texto; botões: {', '.join(d.get('botoes') or []) or 'nenhum dos esperados'}.")
        fotografia.fotografar(self.driver, "facebook", motivo)

    def _escrever(self, texto):
        """Escreve como se fosse colado (aceita acentos e emojis), linha por linha. True se o texto ficou na caixa. O campo é procurado de
        novo a cada tentativa: se o Facebook remontar a caixa no meio, ela é limpa e o texto recomeça no campo novo."""
        from selenium.webdriver.common.keys import Keys
        linhas = texto.split("\n")
        preenchidas = [linha for linha in linhas if linha.strip()]
        trechos = [wpp._normalizar(preenchidas[0][:25]), wpp._normalizar(preenchidas[-1][-25:])]
        for _ in range(VEZES_SE_A_CAIXA_MUDAR):
            campo = self._esperar(lambda: self._js(_JS_CAMPO), TEMPO_MAX_CAIXA_SEG)
            if not campo:
                return False
            try:
                for i, linha in enumerate(linhas):
                    if i:
                        campo.send_keys(Keys.ENTER)
                    if linha:
                        self._js(wpp._JS_INSERIR_TEXTO, campo, linha)
            except Exception as e:
                if e.__class__.__name__ in _JANELA_FECHADA:
                    raise
                self._esperar(lambda: self._js(_JS_LIMPAR) or True, 2)  # A caixa mudou no meio: recomeça no campo novo
                continue
            if self._esperar(lambda: all(t in wpp._normalizar(self._js(_JS_TEXTO_DO_CAMPO)) for t in trechos), 2):
                return True
            self._esperar(lambda: self._js(_JS_LIMPAR) or True, 2)
        return False

    def escrever(self, texto, pronto=None):
        """Retorna (escreveu, motivo). Com o texto na caixa, chama pronto() e espera você publicar ou fechar a caixa; só então a janela fecha."""
        self.driver = self.criar_driver()
        try:
            self.driver.execute_cdp_cmd("Emulation.setFocusEmulationEnabled", {"enabled": True})  # A página funciona com a janela atrás de outras
            self.driver.get(self.url)
            if self._verificacao():
                return False, VERIFICACAO
            if not self._entrar():
                return False, SEM_LOGIN
            if not (self._esperar(lambda: self._js(_JS_CLICAR_PENSANDO), TEMPO_MAX_PAGINA_SEG) and self._esperar(lambda: self._js(_JS_CAMPO), TEMPO_MAX_CAIXA_SEG)):
                if self._verificacao():
                    return False, VERIFICACAO
                self._diagnostico(SEM_CAIXA)
                return False, SEM_CAIXA
            if not self._escrever(texto):
                self._diagnostico(SEM_TEXTO)
                return False, SEM_TEXTO
            self.escrito = True
            print_log("Facebook: o post está escrito na janela do Chrome. Confira e clique em Publicar.")
            if pronto:
                pronto()
            if self._esperar(lambda: not self._js(_JS_CAIXA_ABERTA), TEMPO_MAX_ESPERANDO_VOCE_SEG):
                self.parar.wait(TEMPO_DEPOIS_DE_FECHAR_SEG)
            return True, ""
        except Exception as e:
            if e.__class__.__name__ in _JANELA_FECHADA:  # Você fechou a janela do Chrome
                return self.escrito, "" if self.escrito else FECHADA
            raise
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass


def escrever(texto, pronto=None, criar_robo=RoboDoFacebook):
    """Roda o robô se ele não estiver com outra janela aberta. Retorna (escreveu, motivo); escreveu=False é a deixa para copiar e abrir o site."""
    if not _rodando.acquire(blocking=False):
        return False, OCUPADO
    robo = criar_robo()
    try:
        escreveu, motivo = robo.escrever(texto, pronto)
    except Exception as e:
        if robo.driver is None:  # O Chrome nem abriu
            motivo = f"o Chrome do robô não abriu: {wpp.explicar_erro_chrome(e, perfil='do Facebook')}"
        else:
            motivo = f"erro no robô ({e.__class__.__name__}: {(str(e).splitlines() or [''])[0][:150]})"
        escreveu = robo.escrito
    finally:
        _rodando.release()
    print_log("Facebook: robô do post terminou." if escreveu else f"Facebook: robô do post: {motivo}.")
    return escreveu, motivo
