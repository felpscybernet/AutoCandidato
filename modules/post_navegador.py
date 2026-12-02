"""Robô que publica o post do LinkedIn pelo Chrome, do jeito que você faria: abre o feed, clica em Começar publicação, escreve o texto e clica
em Publicar. O Contrato do Usuário do LinkedIn (seção 8.2) proíbe robô que cria posts, e o LinkedIn pode restringir a conta: clicar em Publicar
sozinho só acontece com a chave do post_automatico, que vem desligada. Sem a chave, o robô só escreve, e quem clica em Publicar é você.
Usa o login que você fez na janela do Chrome (nunca digita senha), não esconde que o Chrome está sendo controlado e para de vez ao ver uma verificação."""
import re
import time

from .utils import print_log
import modules.bandeja as bandeja
import modules.fotografia_pagina as fotografia
import modules.linkedin_automacao as linkedin_automacao
import modules.whatsapp_automation as wpp

URL_FEED = "https://www.linkedin.com/feed/"
TEMPO_MAX_PAGINA_SEG = 20
TEMPO_MAX_CONFIRMAR_SEG = 20
TEMPO_MAX_AVISO_SEG = 8  # Depois que a caixa fecha, o aviso de publicação feita pode demorar um pouco
TEMPO_MAX_ESPERANDO_VOCE_SEG = 600  # Sem a chave, a janela espera você clicar em Publicar por até 10 minutos
TEMPO_MAX_CAIXA_SEG = 10  # Depois do clique em Começar publicação: sem a caixa, tenta pelo endereço que já abre a caixa
TEMPO_MAX_BOTAO_PUBLICAR_SEG = 10  # Depois de escrever, o LinkedIn libera o botão Publicar
TEMPO_FIRME_SEG = 1.5  # O LinkedIn remonta a página depois de carregar: o botão e o campo têm que ficar os mesmos esse tempo antes do uso
VEZES_SE_A_CAIXA_MUDAR = 3  # A caixa trocou o campo no meio da escrita: limpa e recomeça no campo novo, até esse número de vezes
PUBLICADO, TALVEZ, NAO = "publicado", "talvez", "não"
SEM_LOGIN = "o Chrome do robô não está conectado à sua conta. Clique em Entrar, em Configurações > LinkedIn"
VERIFICACAO = "o LinkedIn pediu uma verificação"
SEM_CAIXA = "não achei a caixa de publicação do LinkedIn"
_PUBLICACAO_FEITA = re.compile(r"(?i)publica[cç][aã]o (?:foi )?(?:feita|realizada|publicada|compartilhada|conclu[ií]da|enviada)|"
                               r"post (?:foi )?(?:publicado|compartilhado|enviado)|publicad[oa] com sucesso|"
                               r"post (?:was )?(?:successful|shared|published|sent)|(?:ver|visualizar) publica[cç][aã]o|view post")
# Erros de uma página que está mudando: 'elemento velho' (a página trocou o elemento depois que o robô o achou) e erro do JavaScript no meio
# de uma troca de página. Eles contam como 'ainda não' enquanto o robô espera, nunca no clique em Publicar.
_TRANSITORIOS = ("StaleElementReferenceException", "JavascriptException")

# Como o LinkedIn de verdade estava em 06/11/2026, pela fotografia limpa do robô: 'Começar publicação' leva ao endereço /sharing/compose, e a
# caixa é um <dialog> nativo do navegador (sem role="dialog") com um editor TipTap (div contenteditable, sem rótulo nem placeholder no campo).
# Em 05/11 a página se remontou no meio e o elemento guardado virou 'elemento velho' nas 3 tentativas do dia. Por isso a busca vai também
# dentro das áreas isoladas da página (shadow DOM), aceita <dialog> e vários editores, e o robô acha e clica numa chamada só, depois que a
# página para de mudar.
_JS_BUSCA = r"""
const todos = (raiz, seletor) => {
  const achados = Array.from(raiz.querySelectorAll(seletor));
  for (const el of raiz.querySelectorAll('*')) if (el.shadowRoot) achados.push(...todos(el.shadowRoot, seletor));
  return achados;
};
const visivel = e => e.getClientRects().length > 0;
const rotulo = e => ((e.getAttribute('aria-label') || '') + ' ' + (e.innerText || '')).replace(/\s+/g, ' ').trim();
const JANELAS = '[role="dialog"], [aria-modal="true"], .artdeco-modal, dialog, [data-testid="dialog"]';
"""
# O menor elemento clicável com o texto do botão (um bloco grande que contém o botão também teria o texto)
_JS_BOTAO_COMECAR = _JS_BUSCA + r"""
const COMECAR = /come[cç](ar|e) (uma )?publica[cç][aã]o|iniciar (uma )?publica[cç][aã]o|criar (uma )?publica[cç][aã]o|start a post|create a post/i;
const pela_classe = todos(document, 'button.share-box-feed-entry__trigger').find(visivel);
if (pela_classe) return pela_classe;
const achados = todos(document, 'button, [role="button"], a, [tabindex="0"]').filter(visivel).filter(b => COMECAR.test(rotulo(b).slice(0, 120)));
achados.sort((a, b) => rotulo(a).length - rotulo(b).length);
return achados[0] || null;
"""
# Acha e clica numa chamada só: entre achar e clicar, a página não tem como trocar o botão
_JS_CLICAR_COMECAR = "const achar = () => {\n" + _JS_BOTAO_COMECAR + "\n};\nconst botao = achar();\nif (!botao) return false;\nbotao.click();\nreturn true;\n"
# A caixa de publicação aberta e o campo do post dentro dela: a janela por cima (de preferência a que tem o botão Publicar) com um campo de
# texto que não seja de mensagem, comentário ou pesquisa; sem janela, o campo do editor de posts; e, na página de compor do LinkedIn, o campo dela
_JS_CAIXA = _JS_BUSCA + r"""
const CAMPOS = '[contenteditable="true"], [contenteditable="plaintext-only"], textarea, [role="textbox"], .ql-editor, .ProseMirror';
const campos = d => todos(d, CAMPOS).filter(visivel);
const DO_POST = /criar|publica|escrev|sobre o que|compartilh|what do you want|text editor|editor de texto|start a post/i, DE_OUTRA_COISA = /coment|comment|mensagem|message|pesquis|search/i;
const dica = c => ['aria-label', 'data-placeholder', 'placeholder', 'aria-placeholder'].map(a => c.getAttribute(a) || '').join(' ');
const camposDoPost = d => campos(d).filter(c => !DE_OUTRA_COISA.test(dica(c)));
const temPublicar = d => todos(d, 'button, [role="button"]').some(b => /^(publicar|post)$/i.test(((b.innerText || '').trim()) || (b.getAttribute('aria-label') || '').trim()));
const janelas = todos(document, JANELAS).filter(visivel).filter(d => camposDoPost(d).length).reverse();
let caixa = janelas.find(temPublicar) || janelas[0] || null, campo = caixa ? camposDoPost(caixa)[0] : null;
if (!caixa) {
  const solto = campos(document).find(c => DO_POST.test(dica(c)) && !DE_OUTRA_COISA.test(dica(c)));
  if (solto) [campo, caixa] = [solto, solto.closest('form, [role="dialog"], dialog, main, section') || solto.parentElement];
}
if (!caixa && /\/sharing\/compose/.test(location.pathname)) {
  const achado = camposDoPost(document.querySelector('main') || document.body)[0];
  if (achado) [campo, caixa] = [achado, achado.closest('form, dialog, main, section') || achado.parentElement];
}
"""
_JS_EDITOR = _JS_CAIXA + "return campo || null;"
_JS_TEXTO_DO_EDITOR = _JS_CAIXA + "return campo ? (campo.innerText || campo.value || '') : '';"
_JS_LIMPAR_EDITOR = _JS_CAIXA + r"""
if (!campo) return false;
campo.focus();
document.execCommand('selectAll', false, null);
document.execCommand('delete', false, null);
return true;
"""
# O botão Publicar da caixa (o de agendar fica de fora), só depois que o LinkedIn o libera
_JS_ACHAR_PUBLICAR = _JS_CAIXA + r"""
const publicar = () => {
  if (!caixa) return null;
  const botao = todos(caixa, 'button, [role="button"]')
    .find(b => visivel(b) && /^(publicar|post)$/i.test(((b.innerText || '').trim()) || (b.getAttribute('aria-label') || '').trim()));
  return botao && !botao.disabled && botao.getAttribute('aria-disabled') !== 'true' ? botao : null;
};
"""
_JS_BOTAO_PUBLICAR = _JS_ACHAR_PUBLICAR + "return publicar();"
_JS_CLICAR_PUBLICAR = _JS_ACHAR_PUBLICAR + "const botao = publicar();\nif (!botao) return false;\nbotao.click();\nreturn true;\n"
# Para o log, quando o robô não acha o que procura: o endereço, quantas janelas e campos há e os botões da área de publicação.
# Nada dos posts nem nomes de pessoas (rótulos com "perfil" ficam de fora)
_JS_DIAGNOSTICO = _JS_BUSCA + r"""
const COMECO = /^(come[cç]|criar|iniciar|publicar|post|start|create|escrever|foto|m[ií]dia|v[ií]deo|evento|artigo|entrar|sign in|aceitar|accept|fechar|dismiss)/i;
const botoes = Array.from(new Set(todos(document, 'button, [role="button"]').filter(visivel).map(b => rotulo(b).slice(0, 40))
  .filter(t => COMECO.test(t) && !/perfil|profile/i.test(t)))).slice(0, 12);
let sombras = 0;
for (const el of document.querySelectorAll('*')) if (el.shadowRoot) sombras += 1;
return {endereco: location.pathname, titulo: (document.title || '').slice(0, 60), largura: window.innerWidth, altura: window.innerHeight,
        pronto: document.readyState, janelas: todos(document, JANELAS).filter(visivel).length, molduras: document.querySelectorAll('iframe').length,
        campos: todos(document, '[contenteditable="true"], textarea, [role="textbox"]').filter(visivel).length, sombras: sombras, botoes: botoes};
"""
# O que conta como aviso do LinkedIn para o robô: as janelas por cima, os alertas e os títulos da página (nunca os posts do feed)
_JS_TEXTO_DE_AVISO = r"""
const visivel = e => e.getClientRects().length > 0;
return Array.from(document.querySelectorAll('[role="dialog"], [role="alertdialog"], [role="alert"], dialog, h1, h2')).filter(visivel)
  .map(e => e.innerText || '').join('\n').slice(0, 5000);
"""
# Os avisos que o LinkedIn mostra no canto da tela, como "Publicação realizada" (em 11/2026, numa seção com o título data-testid="toasts-title")
_JS_AVISOS = r"""
const lugares = Array.from(document.querySelectorAll('[role="alert"], [role="status"], [aria-live], .artdeco-toast-item, [data-testid*="toast"]'));
const titulo = document.querySelector('[data-testid="toasts-title"]');
if (titulo && titulo.parentElement) lugares.push(titulo.parentElement);
return lugares.map(e => e.innerText || '').join(' ');
"""


def _transitorio(erro):
    return erro.__class__.__name__ in _TRANSITORIOS


class RoboDoPost(linkedin_automacao.RoboLinkedIn):
    """Abre o LinkedIn com o seu login e escreve o post. Só clica em Publicar quando mandam (clicar=True)."""

    def __init__(self, criar_driver=None, parar=None, url_inicial=URL_FEED):
        super().__init__(criar_driver=criar_driver, parar=parar, url_inicial=url_inicial)
        self.url_compor = url_inicial + ("&" if "?" in url_inicial else "?") + "shareActive=true"  # Endereço que já abre a caixa de publicação
        self.clicou = False
        self.ultimo_erro = ""  # O último erro de página que mudava, para o diagnóstico

    def _verificar_bloqueio(self, ler_pagina=False):
        """No feed, os posts dos outros podem falar em 'verificação' ou 'conta restrita': o texto da página só é lido quando o robô não acha o que procura."""
        if ler_pagina or linkedin_automacao._BLOQUEIO_NO_ENDERECO.search(self._endereco()):
            return super()._verificar_bloqueio()
        return self.bloqueado

    def _texto(self):
        """No feed, os posts dos outros podem falar em 'verificação de segurança' ou 'conta restrita', e isso pararia os robôs do LinkedIn por
        48 horas sem motivo: só contam as janelas por cima, os alertas e os títulos da página."""
        return self.driver.execute_script(_JS_TEXTO_DE_AVISO) or ""

    def _confirmado(self):
        return bool(_PUBLICACAO_FEITA.search(self.driver.execute_script(_JS_AVISOS) or ""))

    def _anotar(self, erro):
        self.ultimo_erro = f"{erro.__class__.__name__}: {(str(erro).splitlines() or [''])[0][:100]}"

    def _esperar(self, condicao, segundos):
        """Como na classe base, mas 'elemento velho' e erro do JavaScript numa troca de página contam como 'ainda não': em 05/11/2026 o
        LinkedIn remontou a página no meio e as 3 tentativas do dia caíram com StaleElementReferenceException."""
        def tolerante():
            try:
                return condicao()
            except Exception as e:
                if not _transitorio(e):
                    raise
                self._anotar(e)
                return None
        return super()._esperar(tolerante, segundos)

    def _esperar_firme(self, js, segundos):
        """O elemento que o JavaScript acha, quando ele fica o mesmo por TEMPO_FIRME_SEG (a página parou de se remontar). Se ele nunca para de
        mudar, o último que apareceu; None se nada aparecer ou se o LinkedIn pedir uma verificação."""
        limite = time.monotonic() + segundos
        visto, desde = None, 0.0
        while time.monotonic() < limite and not self.parar.is_set():
            try:
                if self._verificar_bloqueio():
                    return None
                achado = self.driver.execute_script(js)
            except Exception as e:
                if not _transitorio(e):
                    raise
                self._anotar(e)
                achado = None
            if not achado:
                visto = None
            elif achado != visto:
                visto, desde = achado, time.monotonic()
            elif time.monotonic() - desde >= TEMPO_FIRME_SEG:
                return achado
            time.sleep(0.3)
        return visto

    def _abrir_caixa(self):
        """A caixa de publicação, pelo botão Começar publicação: o robô espera a página parar de se remontar e acha e clica no botão numa
        chamada só. Se o botão não aparecer ou a caixa não abrir, pelo endereço que já abre a caixa. Retorna o campo do post, ou None."""
        achou = self._esperar_firme(_JS_BOTAO_COMECAR, TEMPO_MAX_PAGINA_SEG)
        if self.bloqueado:
            return None
        if achou and self._esperar(lambda: self.driver.execute_script(_JS_CLICAR_COMECAR), 2):
            editor = self._esperar(lambda: self._verificar_bloqueio() or self.driver.execute_script(_JS_EDITOR), TEMPO_MAX_CAIXA_SEG)
            if editor or self.bloqueado:
                return None if self.bloqueado else editor
            print_log("LinkedIn: cliquei em Começar publicação, mas a caixa não abriu. Tentando pelo endereço que já abre a caixa.")
        self.driver.get(self.url_compor)
        editor = self._esperar(lambda: self._verificar_bloqueio() or self.driver.execute_script(_JS_EDITOR), TEMPO_MAX_PAGINA_SEG)
        return None if self.bloqueado else editor

    def _registrar_diagnostico(self, motivo):
        """Uma linha no log com o que havia na página quando o robô não achou o que procurava. É ela que mostra como o LinkedIn de verdade
        está montado, para o robô se ajustar."""
        try:
            d = self.driver.execute_script(_JS_DIAGNOSTICO) or {}
        except Exception as e:
            print_log(f"LinkedIn (diagnóstico): {motivo}; não deu para ler a página ({e.__class__.__name__}).")
            return
        erro = f"; último erro da página: {self.ultimo_erro}" if self.ultimo_erro else ""
        print_log(f"LinkedIn (diagnóstico): {motivo}. Página {d.get('endereco')} ('{d.get('titulo')}', {d.get('largura')}x{d.get('altura')}, "
                  f"{d.get('pronto')}), {d.get('janelas')} janela(s) aberta(s), {d.get('campos')} campo(s) de texto, {d.get('sombras')} área(s) "
                  f"isolada(s), {d.get('molduras')} moldura(s); botões: {', '.join(d.get('botoes') or []) or 'nenhum dos esperados'}{erro}.")
        fotografia.fotografar(self.driver, "linkedin", motivo)

    def _confere(self, linhas):
        escrito = wpp._normalizar(self.driver.execute_script(_JS_TEXTO_DO_EDITOR) or "")
        preenchidas = [linha for linha in linhas if linha.strip()]
        return all(wpp._normalizar(trecho) in escrito for trecho in (preenchidas[0][:25], preenchidas[-1][-25:]))

    def _limpar(self):
        try:
            self.driver.execute_script(_JS_LIMPAR_EDITOR)
        except Exception as e:
            if not _transitorio(e):
                raise
            self._anotar(e)

    def _escrever(self, texto):
        """Escreve como se fosse colado (aceita acentos e emojis); se o LinkedIn ignorar, digita tecla por tecla. True se o texto ficou na caixa.
        O campo é procurado de novo a cada vez, depois que para de mudar: o LinkedIn remonta a caixa quando ela abre, e um campo guardado de
        antes vira 'elemento velho'. Se isso acontecer no meio da escrita, a caixa é limpa e o texto recomeça no campo novo."""
        from selenium.webdriver.common.keys import Keys
        linhas = texto.split("\n")
        for tentativa in ("colar", "digitar"):
            for _ in range(VEZES_SE_A_CAIXA_MUDAR):
                editor = self._esperar_firme(_JS_EDITOR, TEMPO_MAX_CAIXA_SEG)
                if not editor:
                    return False
                try:
                    for i, linha in enumerate(linhas):
                        if i:
                            editor.send_keys(Keys.ENTER)
                        if linha:
                            if tentativa == "colar":
                                self.driver.execute_script(wpp._JS_INSERIR_TEXTO, editor, linha)
                            else:
                                editor.send_keys(linha)
                except Exception as e:
                    if _transitorio(e):
                        self._anotar(e)
                        self._limpar()
                        continue  # A caixa foi remontada no meio: recomeça no campo novo
                    print_log(f"LinkedIn: não consegui {tentativa} o texto ({e.__class__.__name__}).")  # Tecla por tecla, o Chrome não aceita emoji
                if self._esperar(lambda: self._confere(linhas), 2):
                    return True
                self._limpar()
                break
        return False

    def _clicar_em_publicar(self):
        """Acha e clica em Publicar numa chamada só, e só com o botão liberado. Se essa chamada der erro, não dá para saber se o clique
        aconteceu: o erro sobe e o resultado fica para você conferir (o robô nunca clica de novo)."""
        limite = time.monotonic() + TEMPO_MAX_BOTAO_PUBLICAR_SEG
        while True:
            self.clicou = True
            if self.driver.execute_script(_JS_CLICAR_PUBLICAR):
                break
            self.clicou = False  # O JavaScript não achou o botão liberado: nada foi clicado
            if time.monotonic() > limite or self.parar.is_set():
                self._registrar_diagnostico("o botão Publicar não ficou disponível")
                return NAO, "o botão Publicar do LinkedIn não ficou disponível"
            time.sleep(0.3)
        fechou = self._esperar(lambda: not self.driver.execute_script(_JS_EDITOR), TEMPO_MAX_CONFIRMAR_SEG)
        if self._esperar(self._confirmado, TEMPO_MAX_AVISO_SEG if fechou else 1):
            return PUBLICADO, ""
        return TALVEZ, "o robô clicou em Publicar, mas o LinkedIn não confirmou" if fechou else "o robô clicou em Publicar, mas a caixa de publicação continuou aberta"

    def _esperar_voce(self):
        """Sem a chave, quem publica é você: a janela fica aberta até você publicar ou fechar a caixa, por no máximo 10 minutos."""
        print_log("LinkedIn: o post está escrito na janela do Chrome. Confira e clique em Publicar.")
        limite = time.monotonic() + TEMPO_MAX_ESPERANDO_VOCE_SEG
        while time.monotonic() < limite and not self.parar.is_set():
            try:
                if self._confirmado():
                    return PUBLICADO, ""
                if not self.driver.execute_script(_JS_EDITOR):
                    return (PUBLICADO, "") if self._esperar(self._confirmado, 5) else (NAO, "a caixa de publicação foi fechada sem a confirmação do LinkedIn")
            except Exception as e:
                if not _transitorio(e):
                    return NAO, "a janela do LinkedIn foi fechada"  # Você fechou a janela do Chrome
                self._anotar(e)  # A página está mudando (por exemplo, depois do seu clique em Publicar): olha de novo
            self.parar.wait(1)
        return NAO, "o tempo para publicar acabou"

    def publicar(self, texto, clicar=False):
        """Retorna (situação, motivo): PUBLICADO, TALVEZ (clicou, mas o LinkedIn não confirmou) ou NAO (o robô não publicou)."""
        self.driver = self.criar_driver()
        try:
            self.driver.get(self.url_inicial)
            if linkedin_automacao._PEDE_LOGIN.search(self._endereco()) and (clicar or not self._aguardar_login()):
                return NAO, SEM_LOGIN
            if self._verificar_bloqueio():
                return NAO, VERIFICACAO
            # A janela fica à vista, como se fosse você (a opção de minimizar é só do WhatsApp). Se você minimizar, a página continua funcionando
            self.driver.execute_cdp_cmd("Emulation.setFocusEmulationEnabled", {"enabled": True})
            if bandeja.escondido():  # Com o app em segundo plano (no ícone ao lado do relógio), a janela do robô também não aparece
                try:
                    self.driver.minimize_window()
                except Exception:
                    pass  # Sem minimizar, o robô segue com a janela à vista
            if not self._abrir_caixa():
                if self.bloqueado or self._verificar_bloqueio(ler_pagina=True):
                    return NAO, VERIFICACAO
                self._registrar_diagnostico(SEM_CAIXA)
                return NAO, SEM_CAIXA
            if not self._escrever(texto):
                if self.bloqueado:
                    return NAO, VERIFICACAO
                self._registrar_diagnostico("o texto não ficou na caixa")
                return NAO, "não consegui escrever o texto na caixa de publicação"
            return self._clicar_em_publicar() if clicar else self._esperar_voce()
        except Exception as e:
            self._registrar_diagnostico(f"erro no robô ({e.__class__.__name__})")  # Em 05/11/2026 só sobrou o nome do erro: agora fica a página também
            raise
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass


def precisa_de_voce(motivo):
    """Falhas que tentar de novo sozinho não resolve: falta o seu login, o LinkedIn pediu verificação, os robôs estão parados ou a janela
    está em outra conta."""
    return motivo in (SEM_LOGIN, VERIFICACAO) or motivo.startswith(("o robô do LinkedIn está parado", linkedin_automacao.MOTIVO_CONTA_ERRADA,
                                                                      linkedin_automacao.MOTIVO_SEM_CONTA_CONFERIDA))

def publicar(texto, clicar=False, criar_robo=RoboDoPost):
    """Roda o robô se nenhum outro robô do LinkedIn estiver usando o Chrome dele. Retorna None se estiver ocupado ou, no automático, se o
    Chrome nem abriu (o LinkedIn não foi tocado: a próxima verificação tenta de novo sem gastar uma das tentativas do dia); senão,
    (situação, motivo). Quem passa clicar=True é só o post_automatico, com a chave ligada."""
    pausa = linkedin_automacao.pausado_ate()
    if pausa:
        return NAO, f"o robô do LinkedIn está parado até {pausa:%d/%m às %H:%M} por causa de uma verificação"
    errada = linkedin_automacao.conta_errada()
    if errada:  # O post na conta errada, nunca
        return NAO, linkedin_automacao.texto_conta_errada(errada)
    if clicar and not linkedin_automacao.conta_conferida():  # Sozinho, só depois de você conferir a conta (de 11 a 16/11/2026 foi para a outra)
        return NAO, linkedin_automacao.texto_sem_conta_conferida()
    if not linkedin_automacao._rodando.acquire(blocking=False):
        return None
    robo = criar_robo()
    try:
        situacao, motivo = robo.publicar(texto, clicar)
    except Exception as e:
        if getattr(robo, "driver", "") is None:  # O Chrome nem abriu (em 09/11/2026, o Windows bloqueou o ChromeDriver por duas horas)
            explicacao = wpp.explicar_erro_chrome(e, perfil="do LinkedIn")
            print_log(f"LinkedIn: o Chrome do robô não abriu ({explicacao})" + (" Tento de novo na próxima verificação." if clicar else ""))
            return None if clicar else (NAO, f"o Chrome não abriu: {explicacao}")
        if e.__class__.__name__ in ("InvalidSessionIdException", "NoSuchWindowException"):
            motivo = "a janela do LinkedIn foi fechada antes de terminar"
        else:
            motivo = f"erro no robô ({e.__class__.__name__}: {str(e).splitlines()[0][:150] if str(e) else ''})"
        situacao = TALVEZ if robo.clicou else NAO
    finally:
        linkedin_automacao._rodando.release()
    print_log("LinkedIn: post publicado pelo robô no Chrome." if situacao == PUBLICADO else f"LinkedIn: robô do post: {motivo}.")
    return situacao, motivo
