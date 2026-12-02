"""Publicação do post do dia sem clique: opcional e desligada por padrão. O LinkedIn proíbe automatizar postagens (Termos da API, seção 3.1, item 26, e Contrato do Usuário,
seção 8.2), e quem liga a chave assume o risco na própria conta: o LinkedIn pode bloquear o app ou restringir o perfil. O post sai pelo robô no Chrome, com o seu login
(post_navegador), ou pela API oficial, no máximo um por dia, em horário fixo, e só o texto que passou em todas as conferências. O texto chega antes no celular, e dá para
descartar até a hora marcada."""
import json
from datetime import datetime, timedelta

from .utils import converter_data, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.ia_cliente as ia
import modules.linkedin_api as linkedin_api
import modules.notificacoes as notificacoes
import modules.post_linkedin as post_linkedin
import modules.post_navegador as post_navegador

NAVEGADOR, API = "Navegador", "API oficial"
ESPERA_DEPOIS_DO_RASCUNHO = timedelta(hours=1)  # Sempre sobra tempo para ler e descartar, mesmo se o app abrir depois do horário
HORA_LIMITE = 21  # Depois disso o post fica como rascunho
HORA_PADRAO = 12
TENTATIVAS_POR_DIA = 3  # Pelo Chrome, quando o robô nem chegou a clicar em Publicar, ele tenta de novo nas verificações seguintes (a cada 30 min)


def ligado(cfg=None):
    return bool((cfg or config_mgr.get_config()).get("post_publicar_sozinho"))

def hora(cfg=None):
    return int((cfg or config_mgr.get_config()).get("post_hora_publicar") or HORA_PADRAO)

def rota(cfg=None):
    """Por onde o post sai sem clique: pelo robô no Chrome, com o seu login, ou pela API oficial, que precisa do app de desenvolvedor."""
    return API if (cfg or config_mgr.get_config()).get("post_publicar_por") == API else NAVEGADOR

def marcar_copiado(dia):
    """Você copiou o texto para publicar à mão: o app não publica o mesmo post de novo nesse dia."""
    cand_db.meta_salvar(f"post_copiado:{dia}", cand_db.agora())

def motivos_para_segurar(post):
    """O que impede o texto de sair sem ninguém ler: invenção, cópia, número sem fonte ou fato contestado pela checagem. Frase feita não segura."""
    corpo = post["texto"].split("\n\nFonte: ")[0]
    graves = [texto for nivel, texto in post_linkedin.conferir(corpo, post) if nivel == post_linkedin.GRAVE]
    return graves + [a for a in json.loads(post["avisos"] or "[]") if a.startswith(post_linkedin.PREFIXO_DO_FATO)]

def _avisar_uma_vez(dia, motivo, titulo, texto):
    chave = f"post_aviso:{motivo}:{dia}"
    if not cand_db.meta_obter(chave):
        cand_db.meta_salvar(chave, cand_db.agora())
        print_log(f"Post do LinkedIn: {texto}")
        notificacoes.notificar(titulo, texto, chave=chave)

def _tentar_outra_noticia(post):
    """Um texto segurado troca de notícia uma vez, para o dia não ficar sem post. Se a nova passar, ela sai na próxima verificação."""
    chave = f"post_trocado:{post['dia']}"
    if cand_db.meta_obter(chave):
        return False
    cand_db.meta_salvar(chave, cand_db.agora())
    try:
        return post_linkedin.trocar_noticia(post["id"])
    except ia.IAErro as e:
        print_log(f"Post do LinkedIn: a IA não respondeu ao trocar a notícia ({str(e)[:100]}).")
        return False

def _pela_api(post, dia):
    try:
        return linkedin_api.publicar(post["texto"])
    except linkedin_api.ErroLinkedIn as e:
        _avisar_uma_vez(dia, "erro", "⚠ Post de hoje não saiu", str(e))
        return None

def _pelo_navegador(post, dia):
    """O robô abre o LinkedIn no Chrome e clica em Publicar. Se outro robô do LinkedIn estiver usando o Chrome, tenta na próxima verificação."""
    resultado = post_navegador.publicar(post["texto"], clicar=True)
    if resultado is None:
        cand_db.meta_salvar(f"post_tentado:{dia}", "")
        return None
    situacao, motivo = resultado
    if situacao == post_navegador.PUBLICADO:
        return ""
    if situacao == post_navegador.TALVEZ:
        _avisar_uma_vez(dia, "erro", "⚠ Confira o post de hoje", f"{motivo[0].upper()}{motivo[1:]}. Veja no seu perfil se saiu antes de publicar de novo.")
        return None
    tentativas = int(cand_db.meta_obter(f"post_tentativas_robo:{dia}", 0) or 0) + 1
    cand_db.meta_salvar(f"post_tentativas_robo:{dia}", tentativas)
    if tentativas < TENTATIVAS_POR_DIA and not post_navegador.precisa_de_voce(motivo):
        cand_db.meta_salvar(f"post_tentado:{dia}", "")  # Nada foi clicado: a próxima verificação tenta de novo
        print_log(f"Post do LinkedIn: não saiu ({motivo}). Tento de novo na próxima verificação ({tentativas} de {TENTATIVAS_POR_DIA}).")
        return None
    _avisar_uma_vez(dia, "erro", "⚠ Post de hoje não saiu", f"{motivo[0].upper()}{motivo[1:]}. O texto ficou como rascunho no app.")
    return None

def publicar_o_do_dia(momento=None):
    """Roda nas verificações periódicas. Retorna o id do post publicado, ou None. Uma tentativa por dia: um erro de rede pode ter publicado mesmo assim, e post repetido é pior que post nenhum."""
    momento = momento or datetime.now()
    cfg = config_mgr.get_config()
    post = post_linkedin.rascunho_de_hoje(momento)
    if not (ligado(cfg) and post and hora(cfg) <= momento.hour < HORA_LIMITE):
        return None
    dia = post["dia"]
    if cand_db.meta_obter(f"post_copiado:{dia}") or cand_db.meta_obter(f"post_tentado:{dia}"):
        return None
    if momento - converter_data(post["criado_em"]) < ESPERA_DEPOIS_DO_RASCUNHO:
        return None
    pela_api = rota(cfg) == API
    if pela_api and not linkedin_api.conectado(momento):
        _avisar_uma_vez(dia, "sem_login", "⚠ Post de hoje não saiu", "A API do LinkedIn não está conectada. Abra Post do dia > API oficial e conecte.")
        return None
    if motivos_para_segurar(post):
        if not _tentar_outra_noticia(post):
            _avisar_uma_vez(dia, "segurado", "⚠ Post de hoje precisa de você", "O texto não passou nas conferências e ficou como rascunho. Abra o Post do dia para ver o motivo.")
        return None
    cand_db.meta_salvar(f"post_tentado:{dia}", cand_db.agora())
    urn = _pela_api(post, dia) if pela_api else _pelo_navegador(post, dia)
    if urn is None:
        return None
    post_linkedin.marcar(post["id"], post_linkedin.PUBLICADO, urn)
    print_log(f"Post do LinkedIn: publicado sozinho {'pela API oficial' if pela_api else 'pelo robô no Chrome'} ({post['noticia_titulo'][:70]}).")
    notificacoes.notificar("✅ Post publicado no LinkedIn", post["texto"][:300], chave=f"post_publicado:{dia}")
    return post["id"]
