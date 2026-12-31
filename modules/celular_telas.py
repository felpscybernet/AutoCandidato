"""Funções do app no celular: cada função monta 'telas' (texto, botões, campos, tabelas) e a página do celular só desenha e devolve o toque.
O trabalho todo fica no PC, então o app Android não pesa nem precisa ser atualizado a cada função nova. Para pôr uma função no celular:
um módulo `celular_<nome>.py` com ID, TITULO, RESUMO, abrir() e agir(acao, dados, campos), mais o nome dele em ADAPTADORES."""
import importlib
import re

from . import celular_menu
from .utils import print_log, remover_acentos

# Os módulos das funções, na ordem em que aparecem na lista do celular (quem não abrir é pulado: uma função com defeito não derruba as outras)
ADAPTADORES = ("celular_painel", "celular_ritmo", "celular_fazer_hoje", "celular_pendencias", "celular_vagas", "celular_agenda", "celular_indicacao", "celular_plano", "celular_treino", "celular_ingles", "celular_pratica_sql", "celular_cenarios", "celular_redes", "celular_comandos", "celular_github", "celular_projetos", "celular_importar_github", "celular_site_portfolio", "celular_perfil",
               "celular_candidaturas", "celular_salario", "celular_faixa_salarial", "celular_trilha", "celular_radar", "celular_diario",
               "celular_minha_busca", "celular_beneficios", "celular_comparecimentos", "celular_post_do_dia", "celular_clt_pj", "celular_pitch", "celular_laboratorios", "celular_simulado", "celular_plano90", "celular_certificacao", "celular_decifrador", "celular_pretensao", "celular_chamado", "celular_explique", "celular_infra", "celular_phishing", "celular_ajustes", "celular_diagnostico", "celular_empresas", "celular_whatsapp", "celular_historico", "celular_logs", "celular_bloqueados", "celular_perfis", "celular_modelos", "celular_envio_manual", "celular_maratona", "celular_documentos", "celular_entrevista", "celular_palavras", "celular_perguntas_recrutador", "celular_documentacao_ti", "celular_simulado_cert", "celular_treino_ad", "celular_fila_chamados", "celular_terminal_linux", "celular_historias_star", "celular_lgpd_saude", "celular_biblioteca_scripts")

MAX_BLOCOS, MAX_TEXTO, MAX_ROTULO, MAX_LINHAS, MAX_COLUNAS, MAX_CAMPOS, MAX_COPIA, MAX_LINK = 80, 6000, 120, 100, 12, 20, 20000, 2000
TIPOS = ("texto", "secao", "aviso", "botao", "opcoes", "campo", "tabela", "marca", "link", "copiar")
_ACAO = re.compile(r"^[a-z0-9_]{1,40}$")
_NOME = re.compile(r"^[a-z0-9_]{1,30}$")
_cache = {"modulos": None}


# --- Peças para montar uma tela ---
def tela(titulo, *blocos, manter=False):
    """Uma tela. Com `manter`, a página fica na mesma altura ao desenhar a tela nova (marcar uma caixinha, ver o resultado de uma conta)."""
    return {"titulo": titulo, "blocos": [b for b in blocos if b], **({"manter": True} if manter else {})}

def inteiro(valor, minimo, maximo, nome="valor"):
    """Um número inteiro (nem texto nem verdadeiro/falso) entre `minimo` e `maximo`; senão ValueError. Tudo que vem do celular passa por aqui."""
    if not isinstance(valor, int) or isinstance(valor, bool) or not minimo <= valor <= maximo:
        raise ValueError(f"{nome} inválido")
    return valor

def texto(conteudo):
    return {"t": "texto", "texto": str(conteudo)}

def secao(conteudo):
    return {"t": "secao", "texto": str(conteudo)}

def aviso(conteudo, ok=True):
    return {"t": "aviso", "texto": str(conteudo), "ok": bool(ok)}

def botao(rotulo, acao, funcao=None, **dados):
    """Um botão; ao tocar, o PC recebe `acao` com `dados` (e o que estiver nos campos da tela). `funcao` só vale na lista de funções."""
    return {"t": "botao", "rotulo": rotulo, "acao": acao, "dados": dados, **({"funcao": funcao} if funcao else {})}

def opcao(rotulo, acao, detalhe="", **dados):
    return {"rotulo": rotulo, "acao": acao, "detalhe": detalhe, "dados": dados}

def opcoes(*itens, em_linha=False):
    """Uma lista de botões (cada item vem de opcao()): empilhados ou, com `em_linha`, lado a lado."""
    return {"t": "opcoes", "itens": list(itens), "em_linha": bool(em_linha)}

def campo(nome, rotulo, valor="", linhas=1):
    return {"t": "campo", "nome": nome, "rotulo": rotulo, "valor": str(valor), "linhas": int(linhas)}

def tabela(colunas, linhas):
    return {"t": "tabela", "colunas": [str(c) for c in colunas], "linhas": [[str(c) for c in linha] for linha in linhas]}

def marca(rotulo, marcado, acao, **dados):
    """Uma caixinha: ao tocar, manda `acao` com `dados` e `marcada` (verdadeiro ou falso) dentro dos dados."""
    return {"t": "marca", "rotulo": rotulo, "marcado": bool(marcado), "acao": acao, "dados": dados}

def link(rotulo, url):
    return {"t": "link", "rotulo": rotulo, "url": url}

def copiar(rotulo, conteudo="", campo=None):
    """Um botão que copia `conteudo` ou, se vier `campo`, o que estiver escrito nesse campo da tela (inclusive o que você mudou)."""
    return {"t": "copiar", "rotulo": rotulo, "texto": str(conteudo), **({"campo": campo} if campo else {})}


# --- Conferência do que sai para o celular ---
def _curto(valor, limite):
    return str(valor if valor is not None else "")[:limite]

def _acao_valida(acao):
    if not isinstance(acao, str) or not _ACAO.match(acao):
        raise ValueError(f"ação inválida: {str(acao)[:40]!r}")
    return acao

def _dados_validos(dados):
    if not isinstance(dados, dict) or len(str(dados)) > 1500:
        raise ValueError("dados do botão inválidos ou grandes demais")
    return dados

def _bloco(b):
    """Confere e corta um bloco: o que não for do formato combinado derruba a tela (é defeito de quem montou)."""
    if not isinstance(b, dict) or b.get("t") not in TIPOS:
        raise ValueError(f"bloco desconhecido: {str(b)[:60]}")
    t = b["t"]
    if t in ("texto", "secao", "aviso"):
        saida = {"t": t, "texto": _curto(b.get("texto"), MAX_TEXTO)}
        return {**saida, "ok": bool(b.get("ok", True))} if t == "aviso" else saida
    if t == "botao":
        saida = {"t": t, "rotulo": _curto(b.get("rotulo"), MAX_ROTULO), "acao": _acao_valida(b.get("acao")), "dados": _dados_validos(b.get("dados") or {})}
        return {**saida, "funcao": _acao_valida(b["funcao"])} if b.get("funcao") else saida
    if t == "opcoes":
        itens = b.get("itens")
        if not isinstance(itens, list) or len(itens) > MAX_LINHAS:
            raise ValueError("lista de opções inválida")
        return {"t": t, "em_linha": bool(b.get("em_linha")),
                "itens": [{"rotulo": _curto(i.get("rotulo"), MAX_ROTULO), "detalhe": _curto(i.get("detalhe"), 300), "acao": _acao_valida(i.get("acao")),
                           "dados": _dados_validos(i.get("dados") or {}), **({"funcao": _acao_valida(i["funcao"])} if i.get("funcao") else {})} for i in itens]}
    if t == "campo":
        if not isinstance(b.get("nome"), str) or not _NOME.match(b["nome"]):
            raise ValueError("nome de campo inválido")
        return {"t": t, "nome": b["nome"], "rotulo": _curto(b.get("rotulo"), MAX_ROTULO), "valor": _curto(b.get("valor"), MAX_TEXTO),
                "linhas": max(1, min(int(b.get("linhas") or 1), 12))}
    if t == "tabela":
        colunas, linhas = b.get("colunas"), b.get("linhas")
        if not isinstance(colunas, list) or not isinstance(linhas, list) or len(colunas) > MAX_COLUNAS or len(linhas) > MAX_LINHAS:
            raise ValueError("tabela inválida ou grande demais")
        return {"t": t, "colunas": [_curto(c, 60) for c in colunas], "linhas": [[_curto(c, 200) for c in linha[:MAX_COLUNAS]] for linha in linhas]}
    if t == "marca":
        return {"t": t, "rotulo": _curto(b.get("rotulo"), MAX_ROTULO), "marcado": bool(b.get("marcado")), "acao": _acao_valida(b.get("acao")),
                "dados": _dados_validos(b.get("dados") or {})}
    if t == "link":
        url = b.get("url")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")) or len(url) > MAX_LINK:
            raise ValueError("link que não é de site ou grande demais")  # Cortar levaria para o lugar errado
        return {"t": t, "rotulo": _curto(b.get("rotulo"), MAX_ROTULO), "url": url}
    saida = {"t": "copiar", "rotulo": _curto(b.get("rotulo"), MAX_ROTULO), "texto": _curto(b.get("texto"), MAX_COPIA)}  # copiar
    if b.get("campo"):
        if not isinstance(b["campo"], str) or not _NOME.match(b["campo"]):
            raise ValueError("nome de campo inválido")
        saida["campo"] = b["campo"]
    return saida

def validar(t):
    """A tela como a página do celular pode receber: textos cortados, só blocos conhecidos, ações e links no formato certo."""
    if not isinstance(t, dict) or not isinstance(t.get("blocos"), list) or len(t["blocos"]) > MAX_BLOCOS:
        raise ValueError("tela inválida")
    return {"titulo": _curto(t.get("titulo"), 80), "blocos": [_bloco(b) for b in t["blocos"]], "manter": bool(t.get("manter"))}

def campos_validos(campos):
    """O que o celular manda dos campos da tela: só nomes simples e textos de tamanho razoável."""
    if not isinstance(campos, dict) or len(campos) > MAX_CAMPOS:
        return {}
    return {k: _curto(v, MAX_TEXTO) for k, v in campos.items() if isinstance(k, str) and _NOME.match(k) and isinstance(v, str)}


# --- A lista de funções e o despacho ---
def funcoes():
    """Os módulos das funções que abriram (carrega uma vez só)."""
    if _cache["modulos"] is None:
        achados = []
        for nome in ADAPTADORES:
            try:
                modulo = importlib.import_module(f"modules.{nome}")
                if all(hasattr(modulo, x) for x in ("ID", "TITULO", "RESUMO", "abrir", "agir")):
                    achados.append(modulo)
                else:
                    print_log(f"Celular: a função {nome} não tem tudo que precisa e foi pulada.")
            except Exception as e:  # Uma função com defeito não derruba as outras
                print_log(f"Celular: a função {nome} não abriu ({e.__class__.__name__}).")
        _cache["modulos"] = achados
    return _cache["modulos"]

def indice(busca=""):
    """As Novas funções, por grupo como no PC; com `busca`, a lista só das que têm todas as palavras no título, no resumo ou no nome (sem diferença de acento ou maiúscula)."""
    palavras = remover_acentos(busca).lower().split()[:5]
    todas = funcoes()
    por_id = {f.ID: f for f in todas}
    item = lambda f: {**opcao(f.TITULO, "abrir", f.RESUMO), "funcao": f.ID}
    if palavras:
        achadas = [f for f in todas if all(p in remover_acentos(f"{f.TITULO} {f.RESUMO} {f.ID}").lower() for p in palavras)]
        lista = ([secao(f"{len(achadas)} encontrada(s)"), opcoes(*[item(f) for f in achadas])] if achadas
                 else [texto("Nenhuma função com essa palavra. Procure de novo com o campo vazio para ver todas.")])
    else:
        lista = [b for nome, ids in celular_menu.grupos(por_id) for b in (secao(nome), opcoes(*[item(por_id[i]) for i in ids]))]
    return validar(tela("✨ Novas funções", campo("busca", f"Procurar entre as {len(todas)} funções", busca[:60]), botao("🔎 Procurar", "buscar"), *lista,
                        texto("O trabalho é feito no PC; o celular só mostra e manda o toque. O PC precisa estar ligado com o app aberto."), manter=bool(palavras)))

def agir(funcao_id, acao="abrir", dados=None, campos=None):
    """Devolve a próxima tela. Sem função: a lista de funções. Função desconhecida ou tela com defeito: ValueError."""
    if not funcao_id:
        return indice(campos_validos(campos or {}).get("busca", "") if acao == "buscar" else "")
    modulo = next((f for f in funcoes() if f.ID == funcao_id), None)
    if modulo is None:
        raise ValueError("essa função não existe")
    acao = _acao_valida(acao)
    if acao == "abrir":
        return validar(modulo.abrir())
    return validar(modulo.agir(acao, _dados_validos(dados or {}), campos_validos(campos or {})))
