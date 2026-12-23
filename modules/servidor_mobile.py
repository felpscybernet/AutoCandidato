"""Página do celular no Wi-Fi de casa (a sugestão 3 da IA-3, de 05/11/2026). Com o PC e o celular na mesma rede, abra no navegador do
celular o endereço que o app mostra (por exemplo http://192.168.0.10:8765) e mande o texto ou a foto de uma vaga: ela entra na mesma
leitura das vagas da Rainha, com as mesmas regras de envio. Longe de casa, o bot do Telegram faz o mesmo.

Segurança: vem desligada (Ferramentas > 📱 Página do celular liga e desliga). Ela só escuta no endereço da rede de casa e só atende
aparelhos dessa rede (192.168.x.x, 10.x.x.x, 172.16 a 31.x.x). Na primeira vez, a página pede o código de 6 números que aparece no app e
guarda um cookie nesse celular (o app guarda só uma impressão dele, nunca o cookie). 'Trocar o código' desconecta todos os celulares. Cinco códigos errados
travam as tentativas por 15 minutos; no máximo 30 vagas por hora; texto até 20 mil letras e foto até 8 MB (a página diminui a foto no
celular antes de mandar). Um site que você visitar no celular não consegue mandar nada por você (cookie SameSite e um cabeçalho que só a
página põe). O Windows pode perguntar se o Python pode usar a rede: a decisão é sua (o app não mexe no Firewall). Só a biblioteca padrão."""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .utils import linha_unica, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

APK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "android", "AutoCandidato.apk")
PORTA = 8765  # Se estiver ocupada, a página tenta as 5 seguintes
CHAVE_CODIGO, CHAVE_SESSOES, MAX_SESSOES = "celular_codigo", "celular_sessoes", 10
TENTATIVAS, MINUTOS_TRAVADO = 5, 15
VAGAS_POR_HORA = 30
MAX_TEXTO, MAX_FOTO, MAX_CORPO = 20_000, 8 * 1024 * 1024, 12 * 1024 * 1024
COOKIE = "autocandidato"
CABECALHO = "X-AutoCandidato"
ORIGEM = "Celular"
_estado = {"servidor": None, "thread": None, "endereco": "", "codigo": "", "sessoes": set(), "erros": 0, "travado_ate": 0.0, "envios": [],
           "processar": None}
_trava = threading.Lock()


# --- O endereço da rede de casa ---
def ip_da_rede(destino=("192.168.0.1", 9)):
    """O endereço do PC na rede de casa (nada é enviado: o Windows só escolhe a placa de rede). None sem rede privada."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexao:
            conexao.connect(destino)
            ip = conexao.getsockname()[0]
    except OSError:
        return None
    return ip if _da_rede_de_casa(ip) and not ipaddress.ip_address(ip).is_loopback else None

TAILSCALE = ipaddress.ip_network("100.64.0.0/10")  # A faixa que o Tailscale usa: só entra com a opção ligada

def _tailscale_ligado():
    return bool(config_mgr.get_config().get("celular_pela_internet_tailscale"))

def _da_rede_de_casa(ip):
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if endereco in TAILSCALE:
        return _tailscale_ligado()
    return endereco.is_private and not endereco.is_link_local


# --- Ligar e desligar ---
def ligar(processar=None, ip=None, porta=PORTA, controle=None):
    """Liga a página. Devolve (endereço, código). `processar(texto, imagem_b64, mime_type)` -> lista de resultados (nos testes, falso)."""
    with _trava:
        if _estado["servidor"] is not None:
            return _estado["endereco"], _estado["codigo"]
        ip = ip or ip_da_rede()
        if not ip:
            raise OSError("o PC não está numa rede de casa (Wi-Fi ou cabo): a página do celular precisa da mesma rede")
        servidor = _abrir_servidor("0.0.0.0" if _tailscale_ligado() else ip, porta)  # Com o Tailscale ligado, escuta em todas as placas (quem entra é filtrado por faixa)
        codigo, sessoes = _guardados()
        _estado.update(servidor=servidor, endereco=f"http://{ip}:{servidor.server_address[1]}", codigo=codigo, sessoes=sessoes, erros=0,
                       travado_ate=0.0, envios=[], processar=processar or _processar_de_verdade, controle=controle or _controle_de_verdade())
        _estado["thread"] = threading.Thread(target=servidor.serve_forever, name="pagina_do_celular", daemon=True)
        _estado["thread"].start()
    print_log(f"Página do celular ligada em {_estado['endereco']} (só na rede de casa, com o código que aparece no app).")
    return _estado["endereco"], codigo

def _abrir_servidor(ip, porta):
    ultimo_erro = None
    for tentativa in range(6):
        try:
            servidor = ThreadingHTTPServer((ip, porta + tentativa if porta else 0), _Pedido)
            servidor.daemon_threads = True
            return servidor
        except OSError as e:  # Porta ocupada por outro programa: tenta a seguinte
            ultimo_erro = e
    raise ultimo_erro

def _guardados():
    """O código e as impressões dos cookies guardados (continuam valendo depois de reabrir o app)."""
    codigo = cand_db.meta_obter(CHAVE_CODIGO) or ""
    if not re.fullmatch(r"\d{6}", codigo):
        codigo = f"{secrets.randbelow(10 ** 6):06d}"
        cand_db.meta_salvar(CHAVE_CODIGO, codigo)
    try:
        sessoes = set(json.loads(cand_db.meta_obter(CHAVE_SESSOES) or "[]"))
    except ValueError:
        sessoes = set()
    return codigo, sessoes

def trocar_codigo():
    """Código novo, e os celulares que já tinham entrado precisam do código novo. Devolve o código."""
    codigo = f"{secrets.randbelow(10 ** 6):06d}"
    cand_db.meta_salvar(CHAVE_CODIGO, codigo)
    cand_db.meta_salvar(CHAVE_SESSOES, "[]")
    with _trava:
        if _estado["servidor"] is not None:
            _estado.update(codigo=codigo, sessoes=set())
    return codigo

def desligar():
    with _trava:
        servidor, thread = _estado["servidor"], _estado["thread"]
        _estado.update(servidor=None, thread=None, endereco="", codigo="", sessoes=set())
    if servidor is not None:
        servidor.shutdown()
        servidor.server_close()
        if thread is not None:
            thread.join(5)
        print_log("Página do celular desligada.")

def ligada():
    return _estado["servidor"] is not None

def endereco():
    return _estado["endereco"]

def codigo():
    return _estado["codigo"]

def link_de_pareamento():
    """O que vai no QR Code: abre a página já com o código certo (só funciona na rede de casa). '' se estiver desligada."""
    return f"{_estado['endereco']}/parear?c={_estado['codigo']}" if ligada() else ""

def qr_png(texto, escala=6):
    """Bytes de um PNG com o QR Code do texto."""
    import io
    import segno  # Import local: só a janela do celular usa
    saida = io.BytesIO()
    segno.make(texto, error="m").save(saida, kind="png", scale=escala, border=2)
    return saida.getvalue()


# --- As regras ---
def _conferir_codigo(tentativa, agora=None):
    """(ok, motivo). Cinco erros seguidos travam por 15 minutos."""
    agora = time.monotonic() if agora is None else agora
    with _trava:
        if agora < _estado["travado_ate"]:
            return False, f"muitas tentativas: espere {MINUTOS_TRAVADO} minutos"
        if _estado["codigo"] and hmac.compare_digest(str(tentativa or "").strip().encode("utf-8"), _estado["codigo"].encode("utf-8")):
            _estado["erros"] = 0
            return True, ""
        _estado["erros"] += 1
        if _estado["erros"] >= TENTATIVAS:
            _estado["erros"], _estado["travado_ate"] = 0, agora + MINUTOS_TRAVADO * 60
            return False, f"muitas tentativas: espere {MINUTOS_TRAVADO} minutos"
        return False, "código errado: confira o código que aparece no app"

def _impressao(sessao):
    return hashlib.sha256(sessao.encode("ascii")).hexdigest()

def _nova_sessao():
    sessao = secrets.token_urlsafe(24)
    with _trava:
        _estado["sessoes"] = set(list(_estado["sessoes"])[-(MAX_SESSOES - 1):]) | {_impressao(sessao)}
        guardar = sorted(_estado["sessoes"])
    cand_db.meta_salvar(CHAVE_SESSOES, json.dumps(guardar))
    return sessao

def _sessao_valida(cabecalho_cookie):
    achado = re.search(rf"(?:^|;\s*){COOKIE}=([A-Za-z0-9_-]+)", cabecalho_cookie or "")
    if not achado:
        return False
    impressao = _impressao(achado.group(1))
    with _trava:
        return any(hmac.compare_digest(impressao, guardada) for guardada in _estado["sessoes"])

def _pode_mandar(agora=None):
    agora = time.monotonic() if agora is None else agora
    with _trava:
        _estado["envios"] = [momento for momento in _estado["envios"] if agora - momento < 3600]
        if len(_estado["envios"]) >= VAGAS_POR_HORA:
            return False
        _estado["envios"].append(agora)
        return True

def ler_vaga(dados):
    """(texto, imagem_b64, mime_type) do que a página mandou, ou levanta ValueError com o motivo."""
    texto = (dados.get("texto") or "").strip() if isinstance(dados.get("texto"), str) else ""
    foto = dados.get("foto") if isinstance(dados.get("foto"), str) else ""
    imagem_b64 = mime_type = None
    if foto:
        achado = re.fullmatch(r"data:(image/(?:jpeg|png|webp));base64,([A-Za-z0-9+/=]+)", foto.strip())
        if not achado:
            raise ValueError("a foto não veio num formato de imagem")
        mime_type, imagem_b64 = achado.groups()
        if len(imagem_b64) * 3 // 4 > MAX_FOTO:
            raise ValueError("a foto passa de 8 MB")
        base64.b64decode(imagem_b64, validate=True)
    if len(texto) > MAX_TEXTO:
        raise ValueError("o texto passa de 20 mil letras: mande em partes")
    if not texto and not imagem_b64:
        raise ValueError("mande o texto ou a foto da vaga")
    return texto, imagem_b64, mime_type

def _controle_de_verdade():
    """O que o painel do celular faz de verdade: o estado do app e a pausa geral (nos testes, falso)."""
    import modules.motor as motor  # Import local: o estado junta um pouco de cada parte do app
    import modules.pausa_geral as pausa_geral
    return {"estado": motor.linhas, "parar": pausa_geral.parar, "retomar": pausa_geral.retomar, "pausada": pausa_geral.ativa}

def _processar_de_verdade(texto, imagem_b64, mime_type):
    import modules.vagas_whatsapp as vagas  # Import local: carrega as vagas só quando precisa
    return vagas.processar_mensagem(texto, origem=ORIGEM, message_id=f"celular:{secrets.token_hex(6)}", imagem_b64=imagem_b64,
                                    mime_type=mime_type or "image/jpeg", data_mensagem=datetime.now())

def resumo(resultados):
    """O que aconteceu com cada vaga, em linhas curtas para a tela do celular."""
    if not resultados:
        return "Não achei vaga de emprego nisso. Se for um cartaz, mande a foto inteira."
    linhas = [f"• {linha_unica(r.get('cargo')) or 'Vaga'}" + (f" — {linha_unica(r.get('empresa'))}" if r.get("empresa") else "")
              + f": {r.get('decisao')}. {linha_unica(r.get('motivo'))[:160]}" for r in resultados]
    return f"✅ {len(resultados)} vaga(s) lida(s):\n" + "\n".join(linhas)


# --- A página ---
PAGINA = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AutoCandidato</title><link rel="manifest" href="/manifest.json"><link rel="icon" href="/icone.svg"><meta name="theme-color" content="#2563eb"><style>
body{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#f4f5f7;color:#1d1f23}h1{font-size:20px;margin:0 0 12px}
textarea,input,button{width:100%;box-sizing:border-box;font-size:16px;border-radius:10px;border:1px solid #c9ccd1;padding:12px;margin:6px 0}
button{background:#2563eb;color:#fff;border:0;font-weight:600}button:disabled{opacity:.5}#saida{white-space:pre-wrap;margin-top:12px}
.caixa{background:#fff;border-radius:14px;padding:14px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
@media (prefers-color-scheme: dark){body{background:#15171a;color:#e8e9eb}.caixa{background:#1f2226}textarea,input{background:#15171a;color:#e8e9eb;border-color:#3a3e44}}
</style></head><body><div class="caixa"><h1>📱 Vaga para o AutoCandidato</h1>
<div id="entrar"%ENTRAR%><p>Digite o código que aparece no app, no PC (Ferramentas &gt; Página do celular).</p>
<input id="codigo" inputmode="numeric" maxlength="6" autocomplete="one-time-code" placeholder="000000"><button id="botao_entrar">Entrar</button></div>
<div id="vaga"%VAGA%><p>Cole o texto da vaga ou escolha a foto do cartaz. A vaga segue as mesmas regras das vagas da Rainha.</p>
<textarea id="texto" rows="7" placeholder="Texto da vaga (opcional se tiver foto)"></textarea>
<input id="foto" type="file" accept="image/*"><button id="botao_mandar">Mandar para o PC</button></div>
<div id="painel"%VAGA%><h2 style="font-size:16px;margin:16px 0 4px">⚙️ Controle do app</h2><div id="estado" style="white-space:pre-wrap">...</div>
<button id="botao_parar" style="background:#b91c1c">⛔ Parar tudo por 12 horas</button><button id="botao_retomar" style="background:#15803d">▶️ Retomar tudo</button></div>
<div id="saida"></div>%APP%<p id="baixar_app" style="font-size:13px;margin-top:16px"><a href="/AutoCandidato.apk">📥 Baixar o app Android</a> (um ícone só para esta página)</p></div><script>
const saida = document.getElementById("saida");
if (navigator.userAgent.indexOf("AutoCandidatoApp") >= 0) { for (const id of ["baixar_app", "abrir_app"]) { const e = document.getElementById(id); if (e) { e.hidden = true; } } }
async function chamar(caminho, corpo) {
  const resposta = await fetch(caminho, {method: "POST", headers: {"Content-Type": "application/json", "X-AutoCandidato": "1"},
                                         body: JSON.stringify(corpo), credentials: "same-origin"});
  return [resposta.status, await resposta.json()];
}
function diminuir(arquivo) {  // A foto vai menor (até 1600 px), para chegar rápido e caber no limite
  return new Promise((pronto, falhou) => {
    const leitor = new FileReader();
    leitor.onerror = falhou;
    leitor.onload = () => { const img = new Image(); img.onerror = falhou; img.onload = () => {
      const escala = Math.min(1, 1600 / Math.max(img.width, img.height)), tela = document.createElement("canvas");
      tela.width = Math.round(img.width * escala); tela.height = Math.round(img.height * escala);
      tela.getContext("2d").drawImage(img, 0, 0, tela.width, tela.height); pronto(tela.toDataURL("image/jpeg", 0.85)); };
      img.src = leitor.result; };
    leitor.readAsDataURL(arquivo);
  });
}
async function atualizarEstado() {
  const caixa = document.getElementById("estado");
  if (!caixa) { return; }
  try { const [status, dados] = await chamar("/estado", {}); caixa.textContent = status === 200 ? dados.linhas.join("\\n") : ""; } catch (e) { caixa.textContent = "Sem resposta do PC."; }
}
async function controlar(caminho, corpo) {
  const [status, dados] = await chamar(caminho, corpo);
  saida.textContent = status === 200 ? dados.mensagem : (dados.erro || "Não deu certo.");
  atualizarEstado();
}
document.getElementById("botao_parar").onclick = () => controlar("/parar", {horas: 12});
document.getElementById("botao_retomar").onclick = () => controlar("/retomar", {});
if (!document.getElementById("painel").hidden) { atualizarEstado(); setInterval(atualizarEstado, 30000); }
document.getElementById("botao_entrar").onclick = async () => {
  const [status, dados] = await chamar("/entrar", {codigo: document.getElementById("codigo").value});
  if (status === 200) { location.reload(); } else { saida.textContent = dados.erro || "Não deu para entrar."; }
};
document.getElementById("botao_mandar").onclick = async () => {
  const botao = document.getElementById("botao_mandar"), arquivo = document.getElementById("foto").files[0];
  botao.disabled = true; saida.textContent = "Mandando e lendo a vaga... (pode levar uns segundos)";
  try {
    const corpo = {texto: document.getElementById("texto").value, foto: arquivo ? await diminuir(arquivo) : ""};
    const [status, dados] = await chamar("/vaga", corpo);
    saida.textContent = status === 200 ? dados.resumo : (dados.erro || "Não deu certo.");
    if (status === 200) { document.getElementById("texto").value = ""; document.getElementById("foto").value = ""; }
  } catch (e) { saida.textContent = "Não deu para mandar: confira se o celular está no Wi-Fi de casa."; }
  botao.disabled = false;
};
</script></body></html>"""


MANIFESTO = json.dumps({"name": "AutoCandidato", "short_name": "AutoCandidato", "start_url": "/", "display": "standalone", "background_color": "#f4f5f7",
                        "theme_color": "#2563eb", "icons": [{"src": "/icone.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]})
ICONE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="22" fill="#2563eb"/>'
         '<text x="50" y="68" font-size="52" font-family="sans-serif" font-weight="700" text-anchor="middle" fill="#fff">AC</text></svg>')


class _Pedido(BaseHTTPRequestHandler):
    server_version = "AutoCandidato"
    sys_version = ""
    timeout = 30  # Um aparelho que conecta e não manda nada não segura a página

    def log_message(self, *args):
        pass  # Nada de endereços e caminhos no log

    def _da_casa(self):
        return _da_rede_de_casa(self.client_address[0])

    def _responder(self, status, corpo, tipo="application/json; charset=utf-8", cookie=None):
        if isinstance(corpo, bytes):
            dados = corpo
        else:
            dados = corpo.encode("utf-8") if isinstance(corpo, str) else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' data: blob:; "
                                                    "connect-src 'self'; manifest-src 'self'; form-action 'none'; frame-ancestors 'none'")
        if cookie:
            self.send_header("Set-Cookie", f"{COOKIE}={cookie}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(dados)

    def _painel(self, caminho, dados):
        """O controle do app pelo celular: o estado, parar tudo e retomar (a mesma pausa geral do /parar do Telegram)."""
        controle = _estado["controle"]
        try:
            if caminho == "/estado":
                return self._responder(200, {"linhas": [linha_unica(x) for x in controle["estado"]()] or ["App aberto."], "pausada": bool(controle["pausada"]())})
            if caminho == "/parar":
                horas = dados.get("horas") if isinstance(dados.get("horas"), int) and 0 < dados.get("horas") <= 72 else 12
                fim = controle["parar"](horas)
                return self._responder(200, {"ok": True, "mensagem": f"⛔ Tudo parado até {fim:%d/%m às %H:%M}."})
            controle["retomar"]()
            return self._responder(200, {"ok": True, "mensagem": "▶️ Tudo retomado."})
        except Exception as e:  # Um erro aqui nunca derruba a página
            print_log(f"Página do celular: o controle falhou ({e.__class__.__name__}).")
            return self._responder(500, {"erro": "Não deu para fazer isso agora."})

    def do_GET(self):
        if not self._da_casa():
            return self._responder(403, {"erro": "só para a rede de casa"})
        if self.path.split("?")[0] == "/manifest.json":  # Para "Adicionar à tela inicial": vira um ícone, como um aplicativo
            return self._responder(200, MANIFESTO, tipo="application/manifest+json; charset=utf-8")
        if self.path.split("?")[0] == "/icone.svg":
            return self._responder(200, ICONE, tipo="image/svg+xml")
        if self.path.split("?")[0] == "/parear":  # O QR Code do PC: entra com o código do link e oferece abrir no app
            tentativa = re.search(r"[?&]c=(\d{1,12})(?:&|$)", self.path)
            ok, _motivo = _conferir_codigo(tentativa.group(1) if tentativa else "")
            if not ok:
                return self._responder(401, self._pagina(False), tipo="text/html; charset=utf-8")
            host = self.headers.get("Host") or ""
            link = ""
            if re.fullmatch(r"[\w.\-]+(:\d{1,5})?", host):
                link = (f'<p id="abrir_app"><a href="autocandidato://parear?u=http://{host}&c={tentativa.group(1)}" style="font-size:18px">'
                        '📲 Abrir no app do AutoCandidato</a></p>')
            return self._responder(200, self._pagina(True, link), tipo="text/html; charset=utf-8", cookie=_nova_sessao())
        if self.path.split("?")[0] == "/AutoCandidato.apk":  # O app Android: o celular baixa direto do PC, sem loja
            try:
                with open(APK, "rb") as f:
                    return self._responder(200, f.read(), tipo="application/vnd.android.package-archive")
            except OSError:
                return self._responder(404, {"erro": "o app Android não veio nesta instalação"})
        if self.path.split("?")[0] != "/":
            return self._responder(404, {"erro": "não existe"})
        self._responder(200, self._pagina(_sessao_valida(self.headers.get("Cookie"))), tipo="text/html; charset=utf-8")

    @staticmethod
    def _pagina(dentro, extra=""):
        return PAGINA.replace("%ENTRAR%", ' hidden' if dentro else "").replace("%VAGA%", "" if dentro else ' hidden').replace("%APP%", extra)

    def do_POST(self):
        if not self._da_casa():
            return self._responder(403, {"erro": "só para a rede de casa"})
        if self.headers.get(CABECALHO) != "1":  # Só a página do app põe esse cabeçalho: um site de fora não consegue mandar
            return self._responder(403, {"erro": "pedido de fora da página do app"})
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho <= 0 or tamanho > MAX_CORPO:
            return self._responder(413, {"erro": "grande demais"})
        try:
            dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            if not isinstance(dados, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            return self._responder(400, {"erro": "pedido inválido"})
        caminho = self.path.split("?")[0]
        if caminho == "/entrar":
            ok, motivo = _conferir_codigo(dados.get("codigo"))
            return self._responder(200, {"ok": True}, cookie=_nova_sessao()) if ok else self._responder(401, {"erro": motivo})
        if caminho not in ("/vaga", "/estado", "/parar", "/retomar"):
            return self._responder(404, {"erro": "não existe"})
        if not _sessao_valida(self.headers.get("Cookie")):
            return self._responder(401, {"erro": "entre de novo com o código do app"})
        if caminho != "/vaga":
            return self._painel(caminho, dados)
        try:
            texto, imagem_b64, mime_type = ler_vaga(dados)
        except ValueError as e:
            return self._responder(400, {"erro": str(e)[:1].upper() + str(e)[1:] + "."})
        if not _pode_mandar():
            return self._responder(429, {"erro": f"Já chegaram {VAGAS_POR_HORA} vagas nesta hora: espere um pouco."})
        try:
            resultados = _estado["processar"](texto, imagem_b64, mime_type)
        except Exception as e:  # Um erro na leitura nunca derruba a página
            print_log(f"Página do celular: não deu para ler a vaga ({e.__class__.__name__}).")
            return self._responder(500, {"erro": "Não deu para ler a vaga agora. Tente de novo."})
        print_log(f"Página do celular: vaga recebida ({'foto' if imagem_b64 else 'texto'}), {len(resultados or [])} lida(s).")
        self._responder(200, {"ok": True, "resumo": resumo(resultados)})
