"""Relatórios do laboratório, todos só com o que está no seu PC:
- dependência da IA: quanto do trabalho foi feito por regras, pela IA e por você;
- erros conhecidos: as falhas que já apareceram no log, com a causa provável e o que fazer;
- simulação da fila: se as vagas da última semana chegassem agora, o que sairia sozinho, o que esperaria e o que viraria tarefa;
- comparação entre versões: envios, respostas e entrevistas em cada versão do app;
- recursos pouco usados: as ferramentas que você abriu (ou não) nos últimos 30 dias;
- o dia em linha do tempo (replay): o que o app fez num dia, sem contatos;
- recursos em ensaio: o que é experimental, se está ligado e se já foi usado de verdade."""
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta

from .utils import FORMATO_DATA_LOG, linha_unica
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

DIAS_DO_USO = 30
_CONTATO = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|\+?\(?\d{2}\)?[\s.-]?9?\d{4}[\s.-]?\d{4}")


def _data(texto):
    try:
        return datetime.strptime((texto or "")[:19], FORMATO_DATA_LOG)
    except ValueError:
        return None

def _pct(parte, todo):
    return f"{round(100 * parte / todo)}%" if todo else "—"


# --- Dependência da IA ---
def dependencia_da_ia(dias=30, momento=None):
    """Linhas: leitura das vagas (IA x regras), respostas do robô (sozinho x por você) e envios (automáticos x manuais)."""
    momento = momento or datetime.now()
    vagas = cand_db.vagas_recentes(dias, limite=5000)
    leituras = Counter("IA" if v.get("leitura") == "IA" else "regras" for v in vagas)
    candidaturas = cand_db.candidaturas_desde((momento - timedelta(days=dias)).strftime(FORMATO_DATA_LOG))
    manuais = sum(1 for c in candidaturas if "manual" in (c.get("origem") or "").lower() or c.get("modelo") in ("Inscrição pelo link", "Entrega pessoal"))
    try:
        respostas = Counter(r["situacao"] for r in cand_db.robo_listar(limite=2000) if (_data(r.get("criado_em")) or momento) >= momento - timedelta(days=dias))
    except Exception:
        respostas = Counter()
    sozinhas, por_voce = respostas.get("Enviada sozinha", 0), respostas.get("Enviada por você", 0)
    return [f"Leitura das {len(vagas)} vagas dos últimos {dias} dias: {_pct(leituras['IA'], len(vagas))} pela IA, {_pct(leituras['regras'], len(vagas))} pelas regras.",
            f"Respostas a recrutadores enviadas: {sozinhas} pelo robô sozinho, {por_voce} com o seu clique.",
            f"Candidaturas: {len(candidaturas) - manuais} pelo app, {manuais} feitas por você (link ou presencial)."]


# --- Erros conhecidos ---
ERROS_CONHECIDOS = (
    (r"chromedriver.*unexpectedly exited.*3221225794|0xC0000142", "O Chrome não conseguiu abrir (0xC0000142)",
     "O Windows ficou sem memória de área de trabalho ou a sessão estava fechando.", "Feche janelas que não usa e abra o monitor do WhatsApp de novo; se repetir, reinicie o PC."),
    (r"ZeroDivisionError: division by zero", "A janela leu escala zero do monitor",
     "A tela desligou, o monitor mudou ou a sessão do Windows foi bloqueada.", "Nada a fazer: a partir da 4.16.0 o app usa a última escala boa."),
    (r"Username and Password not accepted|535", "O Gmail recusou a senha",
     "A senha de app foi revogada ou digitada errada.", "Crie uma senha de app nova na sua conta Google e cole em Perfis."),
    (r"resposta 403", "Um site de vagas bloqueou a leitura (403)", "O site não deixa robôs lerem a lista.",
     "Nada a fazer: o app espera 24 horas antes de ler esse site de novo; se for sempre, tire o site da lista."),
    (r"a janela do Chrome foi fechada", "A janela do WhatsApp foi fechada",
     "Alguém fechou o Chrome do app (fechar todas as janelas do Chrome pela barra de tarefas fecha também a dele) ou ele travou.",
     "Ele abre de novo sozinho quando você ficar 10 minutos sem usar o PC. Para abrir agora, clique em Iniciar na página WhatsApp."),
    (r"WinError 4551|Controle Inteligente de Aplicativos\) bloqueou", "O Windows bloqueou o ChromeDriver por um tempo",
     "O Controle Inteligente de Aplicativos do Windows não deixou o ChromeDriver abrir (em 09/11/2026, das 12h27 às 14h49).",
     "Nada a fazer: o app tenta de novo depois de 2, 5, 10, 15 e 30 minutos. Quem decide sobre essa proteção do Windows é você."),
    (r"API Key do Gemini não configurada|sem chave configurada", "Sem chave do Gemini", "A chave grátis não está nas Configurações.", "Pegue a chave em aistudio.google.com e cole em Configurações > Inteligência Artificial."),
    (r"Não foi possível abrir o Chrome", "O Chrome do app não abriu", "Outro Chrome com o mesmo perfil ficou aberto, ou o Chrome está atualizando.", "Use Ferramentas > Reparo (fecha só o Chrome do app)."),
    (r"429|RESOURCE_EXHAUSTED|quota", "A cota da IA acabou", "O Gemini grátis tem limite de pedidos por dia.", "O app guarda a cota para os recrutadores; o resto volta amanhã."),
)

def erros_conhecidos(texto_do_log):
    """[(título, quantas vezes, última linha com data, causa, o que fazer)] dos erros conhecidos que aparecem no log."""
    linhas = texto_do_log.splitlines()
    achados = []
    for padrao, titulo, causa, solucao in ERROS_CONHECIDOS:
        regex = re.compile(padrao, re.I)
        posicoes = [i for i, linha in enumerate(linhas) if regex.search(linha)]
        if not posicoes:
            continue
        com_data = next((linhas[i][:16] for i in reversed(range(0, posicoes[-1] + 1)) if linhas[i].startswith("[")), "")
        achados.append((titulo, len(posicoes), com_data.strip("[]"), causa, solucao))
    return sorted(achados, key=lambda a: -a[1])

def ler_log(caminho, maximo=3_000_000):
    """O fim do log (os últimos 3 MB): o começo de um log grande é antigo."""
    try:
        with open(caminho, "rb") as arquivo:
            arquivo.seek(0, 2)
            tamanho = arquivo.tell()
            arquivo.seek(max(0, tamanho - maximo))
            return arquivo.read().decode("utf-8", "replace")
    except OSError:
        return ""


# --- Simulação da fila ---
def simular_fila(dias=7, momento=None):
    """Se as vagas recebidas nos últimos dias chegassem agora: [(cargo, empresa, o que aconteceria)], da maior prioridade para a menor."""
    import modules.explicar_decisao as explicar  # Import local: a explicação usa as vagas
    linhas = []
    for v in cand_db.vagas_recentes(dias, limite=500):
        resultado = explicar.explicar(v["id"], momento, ignorar_limite=True)
        if resultado:
            linhas.append((v.get("prioridade") or 0, linha_unica(v.get("cargo")) or "Sem título", linha_unica(v.get("empresa")) or "—", resultado["agora"][0]))
    linhas.sort(key=lambda l: -l[0])
    limite, saem = int(config_mgr.get_config().get("limite_envios_automaticos_dia", 20) or 0), cand_db.envios_automaticos_hoje()  # O que já saiu hoje conta
    simuladas = []
    for _, cargo, empresa, decisao in linhas:
        if decisao == "Enviaria agora":
            saem += 1
            decisao = decisao if not limite or saem <= limite else f"esperaria amanhã (limite de {limite} por dia)"
        simuladas.append((cargo, empresa, decisao))
    return simuladas


# --- Comparação entre versões ---
def registrar_versao(versao, momento=None):
    """Guarda quando esta versão foi aberta pela primeira vez (uma vez por versão)."""
    chave = f"versao_desde:{versao}"
    if not cand_db.meta_obter(chave):
        cand_db.meta_salvar(chave, (momento or datetime.now()).strftime(FORMATO_DATA_LOG))

def _chave_da_versao(versao):
    return tuple(int(p) if p.isdigit() else 0 for p in versao.split("."))

def comparacao_entre_versoes(momento=None):
    """[(versão, desde, envios, respostas %, entrevistas)] de cada versão pelo período em que foi a mais nova."""
    momento = momento or datetime.now()
    versoes = sorted(((chave.split(":", 1)[1], valor) for chave, valor in cand_db.meta_com_prefixo("versao_desde:")), key=lambda v: _chave_da_versao(v[0]))
    linhas = []
    for indice, (versao, desde) in enumerate(versoes):
        ate = versoes[indice + 1][1] if indice + 1 < len(versoes) else momento.strftime(FORMATO_DATA_LOG)
        enviadas = [c for c in cand_db.candidaturas_desde(desde) if c["criado_em"] < ate]
        respostas = sum(1 for c in enviadas if c["status"] in cand_db.RESPONDIDAS)
        entrevistas = sum(1 for c in enviadas if c["status"] in (cand_db.ENTREVISTA, cand_db.OFERTA))
        linhas.append((versao, desde[:10], len(enviadas), _pct(respostas, len(enviadas)), entrevistas))
    return linhas


# --- Recursos pouco usados ---
def registrar_uso(nome, momento=None):
    """Conta que você abriu essa ferramenta (só no seu PC; nada sai daqui)."""
    chave = f"uso:{nome}"
    try:
        dados = json.loads(cand_db.meta_obter(chave) or "{}")
    except ValueError:
        dados = {}
    dados = {"vezes": int(dados.get("vezes", 0)) + 1, "ultima": (momento or datetime.now()).strftime(FORMATO_DATA_LOG)}
    cand_db.meta_salvar(chave, json.dumps(dados))

def uso_das_ferramentas(nomes, momento=None, dias=DIAS_DO_USO):
    """(usadas [(nome, vezes)], não usadas nos últimos `dias` [nome])."""
    momento = momento or datetime.now()
    limite = (momento - timedelta(days=dias)).strftime(FORMATO_DATA_LOG)
    usadas, paradas = [], []
    for nome in nomes:
        try:
            dados = json.loads(cand_db.meta_obter(f"uso:{nome}") or "{}")
        except ValueError:
            dados = {}
        (usadas.append((nome, dados["vezes"])) if dados.get("ultima", "") >= limite else paradas.append(nome))
    return sorted(usadas, key=lambda u: -u[1]), paradas


# --- O dia em linha do tempo ---
def linha_do_dia(dia=None):
    """[(hora, o que aconteceu)] do dia, sem e-mails nem telefones: vagas recebidas e decisões, envios, respostas e mudanças de status."""
    dia = dia or date.today()
    inicio, fim = f"{dia:%Y-%m-%d} 00:00:00", f"{dia:%Y-%m-%d} 23:59:59"
    itens = []
    for v in cand_db.vagas_recentes(max(1, (date.today() - dia).days + 1), limite=5000):
        if inicio <= (v.get("recebida_em") or "") <= fim:
            itens.append((v["recebida_em"][11:16], f"vaga recebida ({linha_unica(v.get('cargo')) or 'sem título'}, {v.get('origem') or '—'}): {v['decisao']}"))
    for evento in cand_db.eventos_entre(inicio, fim):
        descricao = _CONTATO.sub("[contato]", linha_unica(evento.get("descricao")))[:120]
        itens.append((evento["data"][11:16], f"{evento['tipo']}: {descricao}"))
    return sorted(itens)


# --- Recursos em ensaio ---
RECURSOS_EM_ENSAIO = (("Robô do LinkedIn (candidatura simplificada)", "linkedin_auto_ativo"), ("Post publicado sozinho no LinkedIn", "post_publicar_sozinho"),
                      ("Robô responde sozinho o simples", "robo_responder_sozinho"), ("Ler todas as conversas do WhatsApp", "whatsapp_todas_as_conversas"),
                      ("Follow-up sozinho pelo WhatsApp", "followup_whatsapp_ativo"), ("Gmail pelo login do Google (OAuth) configurado", "gmail_oauth_client_id"),
                      ("Consulta do CNPJ no cadastro público", "conferir_cnpj_online"), ("Releitura do link das inscrições", "revisitar_links"))

def recursos_em_ensaio(cfg=None):
    """[(recurso, ligado?)] dos recursos experimentais, para você saber o que está ligado."""
    cfg = cfg or config_mgr.get_config()
    return [(nome, bool(cfg.get(chave))) for nome, chave in RECURSOS_EM_ENSAIO if chave in config_mgr.DEFAULT_CONFIG]


def texto_completo(caminho_do_log, ferramentas=(), momento=None):
    """Todos os relatórios num texto só, para a tela do laboratório."""
    partes = ["DEPENDÊNCIA DA IA", *dependencia_da_ia(momento=momento), "", "ERROS CONHECIDOS NO LOG"]
    erros = erros_conhecidos(ler_log(caminho_do_log))
    partes += [f"• {titulo}: {vezes}x (última em {quando or '—'}). Causa provável: {causa} O que fazer: {solucao}" for titulo, vezes, quando, causa, solucao in erros] or ["Nenhum erro conhecido no log."]
    simuladas = simular_fila(momento=momento)
    partes += ["", f"SIMULAÇÃO: AS VAGAS DOS ÚLTIMOS 7 DIAS CHEGANDO AGORA ({len(simuladas)})"]
    partes += [f"• {cargo} — {empresa}: {decisao}" for cargo, empresa, decisao in simuladas[:15]] or ["Nenhuma vaga nos últimos 7 dias."]
    partes += ["", "COMPARAÇÃO ENTRE VERSÕES"]
    partes += [f"• v{versao} (desde {desde}): {envios} envio(s), {respostas} de resposta, {entrevistas} entrevista(s)" for versao, desde, envios, respostas, entrevistas in comparacao_entre_versoes(momento)] \
        or ["Os números por versão começam a contar a partir desta."]
    if ferramentas:
        usadas, paradas = uso_das_ferramentas(ferramentas, momento)
        partes += ["", f"FERRAMENTAS NOS ÚLTIMOS {DIAS_DO_USO} DIAS", "Usadas: " + (", ".join(f"{n} ({v}x)" for n, v in usadas) or "nenhuma"),
                   "Não usadas: " + (", ".join(paradas) or "nenhuma")]
    partes += ["", "RECURSOS EM ENSAIO"] + [f"• {nome}: {'ligado' if ligado else 'desligado'}" for nome, ligado in recursos_em_ensaio()]
    hoje = linha_do_dia()
    partes += ["", f"O DIA DE HOJE ({len(hoje)} acontecimentos)"] + [f"{hora} {texto}" for hora, texto in hoje[-25:]]
    return "\n".join(partes)
