"""Página do celular no Wi-Fi de casa (a sugestão 3 da IA-3, de 05/11/2026). Com o PC e o celular na mesma rede, abra no navegador do
celular o endereço que o app mostra (por exemplo http://192.168.0.10:8765) e mande o texto ou a foto de uma vaga: ela entra na mesma
leitura das vagas da Rainha, com as mesmas regras de envio. Longe de casa, o Tailscale (rede privada entre o PC e o celular) leva a mesma página até o celular, e o bot do Telegram faz o mesmo.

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
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .utils import linha_unica, print_log
import modules.candidaturas as cand_db
import modules.celular_pagina as celular_pagina
import modules.celular_telas as celular_telas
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
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")  # A faixa que o Tailscale usa: só entra com a opção ligada
_NOMES_DE_VPN = ("vpn", "tunnel", "tap-", "wintun", "wireguard", "tailscale", "zerotier", "virtual", "vmware", "hyper-v", "loopback", "pseudo")

def _ip_da_rota(destino):
    """O endereço da placa que o Windows usa para falar com o destino (nada é enviado). Com uma VPN ligada, é o da VPN."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexao:
            conexao.connect(destino)
            return conexao.getsockname()[0]
    except OSError:
        return None

def _placas():
    """[(ip, máscara, saída, nome)] de cada endereço IPv4 das placas de rede do Windows ('saída' é o roteador). [] fora do Windows ou se a leitura falhar."""
    if os.name != "nt":
        return []
    try:
        import ctypes  # Import local: só aqui, e só no Windows
        from ctypes import wintypes

        class Endereco(ctypes.Structure):  # IP_ADDR_STRING
            pass
        Endereco._fields_ = [("proximo", ctypes.POINTER(Endereco)), ("ip", ctypes.c_char * 16), ("mascara", ctypes.c_char * 16),
                             ("contexto", wintypes.DWORD)]

        class Placa(ctypes.Structure):  # IP_ADAPTER_INFO, só até o que é lido (a lista anda pelos ponteiros, o resto da estrutura não importa)
            pass
        Placa._fields_ = [("proxima", ctypes.POINTER(Placa)), ("indice_combinado", wintypes.DWORD), ("nome", ctypes.c_char * 260),
                          ("descricao", ctypes.c_char * 132), ("tamanho_fisico", wintypes.UINT), ("fisico", ctypes.c_ubyte * 8),
                          ("indice", wintypes.DWORD), ("tipo", wintypes.UINT), ("dhcp", wintypes.UINT), ("atual", ctypes.POINTER(Endereco)),
                          ("ips", Endereco), ("saidas", Endereco)]
        tamanho = wintypes.ULONG(0)
        ler = ctypes.windll.iphlpapi.GetAdaptersInfo
        ler(None, ctypes.byref(tamanho))  # Na primeira chamada o Windows só diz de quantos bytes precisa
        memoria = ctypes.create_string_buffer(tamanho.value)
        if ler(memoria, ctypes.byref(tamanho)) != 0:
            return []
        achadas, placa = [], ctypes.cast(memoria, ctypes.POINTER(Placa))
        while placa:
            atual = placa.contents
            saida, item = atual.saidas.ip.decode("ascii", "ignore"), atual.ips
            while True:
                ip = item.ip.decode("ascii", "ignore")
                if ip and ip != "0.0.0.0":
                    achadas.append((ip, item.mascara.decode("ascii", "ignore"), saida, atual.descricao.decode("latin-1", "ignore")))
                if not item.proximo:
                    break
                item = item.proximo.contents
            placa = atual.proxima
        return achadas
    except Exception:  # shortcut: qualquer falha na leitura cai no jeito antigo (a placa da rota da internet); troque se aparecer um caso real
        return []

def _de_casa(ip):
    """Endereço de rede privada (192.168.x.x, 10.x.x.x, 172.16 a 31.x.x) que não é do próprio PC nem do Tailscale."""
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return endereco.is_private and not endereco.is_loopback and not endereco.is_link_local and endereco not in TAILSCALE

def _escolher_ip(placas, ip_da_rota):
    """O endereço da placa de casa entre as placas lidas. Uma VPN toma a rota da internet e também tem endereço privado (a Proton usa 10.2.0.2), mas é
    um túnel de um ponto só (máscara /32) e não tem roteador; a placa de casa tem roteador e uma rede de verdade. Entre as boas, vale a que o Windows
    já usa para a internet, depois 192.168, 172.16 e 10. Nome de VPN ou de rede virtual só desempata (vai para o fim da fila)."""
    boas = []
    for ip, mascara, saida, nome in placas:
        if not _de_casa(ip) or saida in ("", "0.0.0.0"):
            continue
        try:
            if ipaddress.ip_network(f"{ip}/{mascara}", strict=False).prefixlen >= 32:
                continue
        except ValueError:
            continue
        faixa = 0 if ip.startswith("192.168.") else 1 if ipaddress.ip_address(ip) in ipaddress.ip_network("172.16.0.0/12") else 2
        boas.append((any(n in nome.lower() for n in _NOMES_DE_VPN), ip != ip_da_rota, faixa, ip))
    return min(boas)[3] if boas else None

def ip_da_rede(destino=("192.168.0.1", 9)):
    """O endereço do PC na rede de casa, com ou sem VPN ligada. None sem rede de casa."""
    rota, placas = _ip_da_rota(destino), _placas()
    if placas:
        return _escolher_ip(placas, rota)
    return rota if rota and _de_casa(rota) else None  # Sem como ler as placas: o jeito antigo (uma VPN ligada engana)

def ip_tailscale():
    """O endereço do PC no Tailscale (100.x.y.z). None se o Tailscale não estiver instalado e conectado neste PC."""
    ips = [placa[0] for placa in _placas()] or [_ip_da_rota(("100.100.100.100", 9))]
    return next((ip for ip in ips if ip and ipaddress.ip_address(ip) in TAILSCALE), None)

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
        ip = ip or ip_da_rede() or (ip_tailscale() if _tailscale_ligado() else None)
        if not ip:
            raise OSError("o PC não está numa rede de casa (Wi-Fi ou cabo): a página do celular precisa da mesma rede")
        servidor = _abrir_servidor("0.0.0.0" if _tailscale_ligado() else ip, porta)  # Com o Tailscale ligado, escuta em todas as placas (quem entra é filtrado por faixa)
        codigo, sessoes = _guardados()
        _estado.update(servidor=servidor, endereco=f"http://{ip}:{servidor.server_address[1]}", codigo=codigo, sessoes=sessoes, erros=0,
                       travado_ate=0.0, envios=[], processar=processar or _processar_de_verdade, controle=controle or _controle_de_verdade())
        _estado["thread"] = threading.Thread(target=servidor.serve_forever, name="pagina_do_celular", daemon=True)
        _estado["thread"].start()
    onde = "em casa e, pelo Tailscale, fora de casa" if _tailscale_ligado() else "só na rede de casa"
    print_log(f"Página do celular ligada em {_estado['endereco']} ({onde}, com o código que aparece no app).")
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

def acesso_de_fora():
    """(situação, endereço) do acesso de fora de casa pelo Tailscale. Situação: 'pronto', 'opcao_desligada' (o Tailscale está aqui, falta ligar o acesso de
    fora) ou 'sem_tailscale' (não está instalado e conectado neste PC). O endereço só existe com tudo pronto e a página ligada."""
    ip = ip_tailscale()
    if not ip:
        return "sem_tailscale", ""
    if not _tailscale_ligado():
        return "opcao_desligada", ""
    return "pronto", (f"http://{ip}:{_estado['servidor'].server_address[1]}" if ligada() else "")

def endereco_de_fora():
    """http://100.x.y.z:porta, para usar longe de casa (e em casa também). '' se não estiver pronto."""
    return acesso_de_fora()[1]

def link_de_pareamento(de_fora=False):
    """O que vai no QR Code: abre a página já com o código certo. 'de_fora' usa o endereço do Tailscale. '' se a página estiver desligada ou não houver o endereço."""
    base = endereco_de_fora() if de_fora else _estado["endereco"]
    return f"{base}/parear?c={_estado['codigo']}" if ligada() and base else ""

def renovar():
    """Confere se o endereço mostrado ainda é o da rede de casa (VPN ligada ou desligada, outro Wi-Fi) e liga a página de novo na mesma porta se mudou.
    True se mudou."""
    if not ligada():
        return False
    novo = ip_da_rede()
    if not novo or _estado["endereco"].split("//")[1].rsplit(":", 1)[0] == novo:
        return False
    processar, controle, porta = _estado["processar"], _estado["controle"], _estado["servidor"].server_address[1]
    desligar()
    try:
        ligar(processar=processar, ip=novo, porta=porta, controle=controle)
    except OSError as e:
        print_log(f"A página do celular não voltou a ligar depois da mudança de rede ({e}).")
        return False
    return True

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

def _quando(data_hora):
    """'2026-12-28 14:00' vira '28/12 14:00'; o que não tiver esse formato aparece como está."""
    try:
        return f"{datetime.strptime((data_hora or '')[:16], '%Y-%m-%d %H:%M'):%d/%m %H:%M}"
    except ValueError:
        return (data_hora or "")[:16]

def resumo_do_dia(agora=None):
    """O dia da busca em poucas linhas para a tela do celular: números de hoje, próximas entrevistas, o que fazer hoje e o estudo.
    Só cargo, empresa e títulos curtos: nenhum e-mail nem telefone sai daqui."""
    import modules.plano_de_estudos as plano_de_estudos  # Imports locais: a lista junta várias partes do app
    import modules.proximas_acoes as proximas_acoes
    agora = agora or datetime.now()
    r = cand_db.resumo_do_periodo(dias=(agora - agora.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds() / 86400, fim=agora)
    entrevistas = [linha_unica(f"{_quando(e['data_hora'])} · {e['empresa'] or e['vaga'] or 'Entrevista'}"
                               + (" (a confirmar)" if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else ""))[:90] for e in r["proximas"][:4]]
    acoes = proximas_acoes.listar(agora)
    return {"numeros": {"recebidas": r["recebidas"], "enviadas": r["enviadas"], "respostas": r["respostas"], "na_fila": r["agendadas"],
                        "tarefas": r["tarefas_pendentes"]},
            "entrevistas": entrevistas, "fazer_hoje": [linha_unica(f"{a['tipo']}: {a['titulo']}")[:90] for a in acoes[:5]],
            "mais_a_fazer": max(0, len(acoes) - 5), "estudo": linha_unica(plano_de_estudos.tarefa_de_hoje(agora.date()))[:120]}

NOMES_DOS_DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")

def _link_seguro(link):
    """Só endereço de site: o celular nunca recebe outro tipo de link."""
    return link if isinstance(link, str) and link.startswith(("https://", "http://")) else ""

def estudo_do_celular(hoje=None):
    """O plano de estudos da semana para a tela do celular: por dia, as tarefas com o que já foi feito, a barra da semana e a sequência.
    Se o plano guardado não cobre hoje, monta um novo (como a janela do plano no PC; pode levar alguns segundos)."""
    import modules.plano_de_estudos as plano_de_estudos  # Import local: o plano junta Treino técnico, Trilha e Radar
    hoje = hoje or date.today()
    plano = plano_de_estudos.plano_atual(hoje)
    dias = []
    for dia, tarefas in plano:
        feitas = plano_de_estudos.feitas(dia)
        rotulo = "Hoje" if dia == hoje else "Amanhã" if dia == hoje + timedelta(days=1) else f"{NOMES_DOS_DIAS[dia.weekday()]} {dia:%d/%m}"
        dias.append({"dia": dia.isoformat(), "rotulo": rotulo, "hoje": dia == hoje, "pode_marcar": dia <= hoje,
                     "tarefas": [{"id": t["id"], "texto": linha_unica(t["texto"])[:120], "min": t["min"], "link": _link_seguro(t.get("link")),
                                  "feita": t["id"] in feitas} for t in tarefas]})
    feitas_n, total = plano_de_estudos.progresso(plano)
    return {"dias": dias, "feitas": feitas_n, "total": total, "sequencia": plano_de_estudos.sequencia(hoje)}

def marcar_estudo(dia_iso, tarefa_id, feita, hoje=None):
    """Marca (ou desmarca) uma tarefa do plano e devolve o plano atualizado. Só vale dia (até hoje) e tarefa que existem no plano: o celular não
    grava mais nada no banco por aqui."""
    import modules.plano_de_estudos as plano_de_estudos
    hoje = hoje or date.today()
    try:
        dia = date.fromisoformat(dia_iso)
    except (TypeError, ValueError):
        raise ValueError("dia inválido") from None
    if dia > hoje:
        raise ValueError("só dá para marcar hoje ou os dias que já passaram")
    if isinstance(tarefa_id, str) and any(d == dia and any(t["id"] == tarefa_id for t in tarefas) for d, tarefas in plano_de_estudos.plano_atual(hoje)):
        plano_de_estudos.marcar(dia, tarefa_id, bool(feita))
        return estudo_do_celular(hoje)
    raise ValueError("essa tarefa não está no plano")

def _controle_de_verdade():
    """O que o painel do celular faz de verdade: o estado do app, o resumo do dia e a pausa geral (nos testes, falso)."""
    import modules.motor as motor  # Import local: o estado junta um pouco de cada parte do app
    import modules.pausa_geral as pausa_geral
    return {"estado": motor.linhas, "parar": pausa_geral.parar, "retomar": pausa_geral.retomar, "pausada": pausa_geral.ativa, "resumo": resumo_do_dia}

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
%FUNCOES_CSS%</style></head><body><div class="caixa"><h1>📱 Vaga para o AutoCandidato</h1>
<div id="entrar"%ENTRAR%><p>Digite o código que aparece no app, no PC (Ferramentas &gt; Página do celular).</p>
<input id="codigo" inputmode="numeric" maxlength="6" autocomplete="one-time-code" placeholder="000000"><button id="botao_entrar">Entrar</button></div>
<div id="vaga"%VAGA%><p>Cole o texto da vaga ou escolha a foto do cartaz. A vaga segue as mesmas regras das vagas da Rainha.</p>
<textarea id="texto" rows="7" placeholder="Texto da vaga (opcional se tiver foto)"></textarea>
<input id="foto" type="file" accept="image/*"><button id="botao_mandar">Mandar para o PC</button></div>
<div id="painel"%VAGA%>%FUNCOES_BOTAO%<h2 style="font-size:16px;margin:16px 0 4px">📊 Hoje</h2><div id="resumo" style="white-space:pre-wrap">...</div>
<h2 style="font-size:16px;margin:16px 0 4px">📅 Estudo da semana</h2><div id="estudo">...</div>
<h2 style="font-size:16px;margin:16px 0 4px">⚙️ Controle do app</h2><div id="estado" style="white-space:pre-wrap">...</div>
<button id="botao_parar" style="background:#b91c1c">⛔ Parar tudo por 12 horas</button><button id="botao_retomar" style="background:#15803d">▶️ Retomar tudo</button></div>
<div id="saida"></div>%APP%<p id="baixar_app" style="font-size:13px;margin-top:16px"><a href="/AutoCandidato.apk">📥 Baixar o app Android</a> (um ícone só para esta página)</p></div>%FUNCOES_HTML%<script>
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
async function atualizarResumo() {
  const caixa = document.getElementById("resumo");
  if (!caixa) { return; }
  try {
    const [status, d] = await chamar("/resumo", {});
    if (status !== 200) { caixa.textContent = ""; return; }
    const n = d.numeros, linhas = [`📥 ${n.recebidas} vaga(s) recebida(s) · 📨 ${n.enviadas} enviada(s) · 💬 ${n.respostas} resposta(s)`];
    if (n.tarefas) { linhas.push(`📝 ${n.tarefas} tarefa(s) esperando você`); }
    linhas.push(d.entrevistas.length ? "🎤 Próximas entrevistas:\\n" + d.entrevistas.map(x => "   " + x).join("\\n") : "🎤 Nenhuma entrevista marcada.");
    if (d.fazer_hoje.length) { linhas.push("✅ Fazer hoje:\\n" + d.fazer_hoje.map(x => "   • " + x).join("\\n") + (d.mais_a_fazer ? `\\n   e mais ${d.mais_a_fazer}` : "")); }
    if (d.estudo) { linhas.push("📅 Estudo de hoje: " + d.estudo); }
    caixa.textContent = linhas.join("\\n");
  } catch (e) { caixa.textContent = "Sem resposta do PC."; }
}
function desenharEstudo(d) {
  const caixa = document.getElementById("estudo");
  caixa.textContent = "";
  const resumo = document.createElement("div");
  resumo.textContent = `Semana: ${d.feitas} de ${d.total} tarefas feitas` + (d.sequencia ? ` · 🔥 ${d.sequencia} dia(s) seguido(s)` : "");
  caixa.appendChild(resumo);
  for (const dia of d.dias) {
    if (!dia.tarefas.length) { continue; }
    const bloco = document.createElement("details"), titulo = document.createElement("summary");
    bloco.open = dia.hoje;
    titulo.textContent = `${dia.rotulo} (${dia.tarefas.filter(t => t.feita).length}/${dia.tarefas.length})`;
    bloco.appendChild(titulo);
    for (const t of dia.tarefas) {
      const linha = document.createElement("label"), marca = document.createElement("input");
      linha.style.display = "block"; linha.style.margin = "6px 0";
      marca.type = "checkbox"; marca.checked = t.feita; marca.disabled = !dia.pode_marcar;
      marca.style.cssText = "width:auto;margin:0 8px 0 0;padding:0";
      marca.onchange = async () => {
        const [status, novo] = await chamar("/estudo/marcar", {dia: dia.dia, id: t.id, feita: marca.checked});
        if (status === 200) { desenharEstudo(novo); } else { saida.textContent = novo.erro || "Não deu certo."; marca.checked = !marca.checked; }
      };
      linha.appendChild(marca);
      linha.appendChild(document.createTextNode(`${t.texto} (${t.min} min)`));
      if (t.link) {
        const ir = document.createElement("a");
        ir.href = t.link; ir.target = "_blank"; ir.rel = "noopener noreferrer"; ir.textContent = " 🔗";
        linha.appendChild(ir);
      }
      bloco.appendChild(linha);
    }
    caixa.appendChild(bloco);
  }
}
async function atualizarEstudo() {
  const caixa = document.getElementById("estudo");
  if (!caixa) { return; }
  try {
    const [status, d] = await chamar("/estudo", {});
    if (status === 200) { desenharEstudo(d); } else { caixa.textContent = ""; }
  } catch (e) { caixa.textContent = "Sem resposta do PC."; }
}
async function controlar(caminho, corpo) {
  const [status, dados] = await chamar(caminho, corpo);
  saida.textContent = status === 200 ? dados.mensagem : (dados.erro || "Não deu certo.");
  atualizarEstado();
}
document.getElementById("botao_parar").onclick = () => controlar("/parar", {horas: 12});
document.getElementById("botao_retomar").onclick = () => controlar("/retomar", {});
if (!document.getElementById("painel").hidden) { atualizarEstado(); atualizarResumo(); atualizarEstudo(); setInterval(atualizarEstado, 30000); setInterval(atualizarResumo, 60000); }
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
%FUNCOES_JS%</script></body></html>"""
PAGINA = (PAGINA.replace("%FUNCOES_CSS%", celular_pagina.CSS).replace("%FUNCOES_BOTAO%", celular_pagina.BOTAO)
          .replace("%FUNCOES_HTML%", celular_pagina.HTML).replace("%FUNCOES_JS%", celular_pagina.JS))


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
            if caminho == "/resumo":
                return self._responder(200, controle["resumo"]())
            if caminho == "/estudo":
                return self._responder(200, estudo_do_celular())
            if caminho == "/estudo/marcar":
                try:
                    return self._responder(200, marcar_estudo(dados.get("dia"), dados.get("id"), dados.get("feita")))
                except ValueError as e:
                    return self._responder(400, {"erro": str(e)[:1].upper() + str(e)[1:] + "."})
            if caminho == "/f":  # As funções do app no celular: devolve a próxima tela da função
                try:
                    return self._responder(200, celular_telas.agir(dados.get("funcao"), dados.get("acao") or "abrir", dados.get("dados"), dados.get("campos")))
                except ValueError as e:
                    return self._responder(400, {"erro": str(e)[:1].upper() + str(e)[1:] + "."})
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
        if caminho not in ("/vaga", "/estado", "/resumo", "/estudo", "/estudo/marcar", "/f", "/parar", "/retomar"):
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
