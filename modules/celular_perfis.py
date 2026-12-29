"""Celular: Perfis de envio. Os perfis da página Perfis do PC (remetente, nome da assinatura e currículo): veja cada um (e-mail escondido, só o nome do arquivo do
currículo, nunca a senha nem a pasta), qual está em uso, e troque o perfil em uso com o segundo toque. Criar, editar e apagar perfil só no PC. Nada é enviado."""
import hashlib
import os
import re

import modules.celular_candidaturas as celular_candidaturas
import modules.celular_telas as t
import modules.config_manager as config_mgr
import modules.profile_manager as profile_mgr
from modules.utils import linha_unica, na_ui_e_esperar, print_log

ID = "perfis"
TITULO = "👤 Perfis de envio"
RESUMO = ("Ver os seus perfis de envio (remetente, nome e currículo), qual está em uso, e trocar o perfil com confirmação. "
          "Criar, editar e apagar perfil, só no PC.")
MAX_NA_TELA = 30  # shortcut: só 30 perfis na tela; quem tiver mais troca os outros no PC
_CHAVE = re.compile(r"[0-9a-f]{12}")
SUMIU = "Esse perfil não existe mais: nada mudou."
SEM_CURRICULO = "O arquivo do currículo deste perfil não foi encontrado no PC: os envios com ele vão falhar até você corrigir na página Perfis, no PC."


# --- Peças ---
def _chave(nome):
    """Um código curto no lugar do nome nos botões: acha o mesmo perfil mesmo que a lista tenha mudado entre dois toques, e um nome enorme não derruba a tela."""
    return hashlib.sha256(nome.encode("utf-8")).hexdigest()[:12]


def _chave_de(dados):
    chave = dados.get("h")
    if not isinstance(chave, str) or not _CHAVE.fullmatch(chave):
        raise ValueError("perfil inválido")
    return chave


def _perfis():
    """Os perfis como a página do PC lista: por ordem de nome (só os que têm dados de verdade)."""
    return dict(sorted((n, d) for n, d in profile_mgr.get_profiles_data().items() if isinstance(n, str) and isinstance(d, dict)))


def _achar(dados):
    """(nome, dados) do perfil que o botão aponta; None se ele já saiu da lista."""
    chave = _chave_de(dados)
    return next(((n, p) for n, p in _perfis().items() if _chave(n) == chave), None)


def _curriculo(perfil):
    """(nome do arquivo, existe no PC?): só o nome, nunca a pasta."""
    caminho = str(perfil.get("curriculo_path") or "").strip()
    return re.split(r"[\\/]", caminho)[-1], bool(caminho) and os.path.exists(caminho)


def _remetente(perfil):
    email = str(perfil.get("email_usuario") or "").strip()
    return celular_candidaturas._contato(email) if email else "não informado"


def _linhas(perfil):
    arquivo, achou = _curriculo(perfil)
    return [f"Remetente: {_remetente(perfil)}", f"Assina como: {linha_unica(perfil.get('seu_nome_completo'))[:100] or 'não informado'}",
            f"Currículo: {arquivo or 'nenhum definido'}" + ("" if achou else " (⚠ arquivo não encontrado no PC)")]


def _perfil_dos_automaticos():
    """O perfil que as Configurações escolheram para os envios automáticos (vazio, ou que já não existe, quer dizer o perfil em uso), como a fila de envios decide."""
    nome = str(config_mgr.get_config().get("whatsapp_perfil") or "").strip()
    return nome if nome in profile_mgr.get_profiles_data() else ""


# --- Telas ---
def _lista(aviso=None, ok=True):
    ativo, perfis = profile_mgr.get_active_profile_name(), _perfis()
    itens = [t.opcao(("✔ " if n == ativo else "") + n + (" — em uso" if n == ativo else ""), "ver", f"{_remetente(p)} · currículo: {_curriculo(p)[0] or 'nenhum'}", h=_chave(n))
             for n, p in list(perfis.items())[:MAX_NA_TELA]]
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                  t.texto("Cada perfil tem um remetente, o nome da assinatura e um currículo. Os próximos envios saem com o perfil em uso. "
                          "Para criar, editar ou apagar um perfil, use a página Perfis do PC."),
                  t.opcoes(*itens) if itens else t.texto("Nenhum perfil cadastrado."),
                  t.texto(f"Mostrando {MAX_NA_TELA} de {len(perfis)}: troque os outros no PC.") if len(perfis) > MAX_NA_TELA else None, t.botao("🔄 Atualizar", "abrir"))


def _ver(dados):
    achado = _achar(dados)
    if achado is None:
        return _lista(SUMIU, False)
    nome, perfil = achado
    em_uso = nome == profile_mgr.get_active_profile_name()
    return t.tela(TITULO, t.botao("← Perfis", "abrir"), t.secao(nome + (" — em uso agora" if em_uso else "")), t.texto("\n".join(_linhas(perfil))),
                  t.aviso(SEM_CURRICULO, False) if not _curriculo(perfil)[1] else None,
                  t.aviso("Este é o perfil em uso: os próximos envios saem com ele.") if em_uso else t.botao("✔ Usar este perfil", "usar", h=_chave(nome)))


def _confirmar(dados):
    """1º toque em Usar este perfil: mostra o que muda. Nada é trocado aqui."""
    achado = _achar(dados)
    if achado is None:
        return _lista(SUMIU, False)
    nome, perfil = achado
    if nome == profile_mgr.get_active_profile_name():
        return _lista(f"“{nome}” já é o perfil em uso: nada mudou.")
    automatico = _perfil_dos_automaticos()
    return t.tela(TITULO, t.secao(f"Usar o perfil “{nome}”?"), t.texto("Nada foi mudado ainda: só o toque em “Sim, usar este perfil” troca."),
                  t.texto("O que muda: os próximos envios passam a sair com o remetente, o nome da assinatura e o currículo deste perfil.\n" + "\n".join(_linhas(perfil))
                          + "\nO que já foi enviado não muda e nada é enviado agora."),
                  t.aviso(SEM_CURRICULO, False) if not _curriculo(perfil)[1] else None,
                  t.aviso(f"Os envios automáticos continuam com o perfil “{automatico}”, que as Configurações do PC escolheram para eles.", False) if automatico and automatico != nome else None,
                  t.botao("✔ Sim, usar este perfil", "usar_sim", h=_chave(nome)), t.botao("✘ Não, voltar", "abrir"))


# --- Ações ---
def _trocar(chave):
    """Na thread da janela do PC (a troca mexe no menu e no texto do currículo da janela): confere e troca de uma vez só. Devolve ('ok' | 'ja' | 'sumiu', nome)."""
    nome = next((n for n in _perfis() if _chave(n) == chave), None)
    if nome is None:
        return "sumiu", ""
    if nome == profile_mgr.get_active_profile_name():
        return "ja", nome
    profile_mgr.ativar_perfil(nome)  # A mesma que o menu Perfil ativo do PC chama: guarda a escolha para a próxima vez e atualiza a janela
    return "ok", nome


def _usar(dados):
    """2º toque, em “Sim, usar este perfil”."""
    chave = _chave_de(dados)
    try:
        estado, nome = na_ui_e_esperar(_trocar, chave)  # shortcut: com uma janela de aviso aberta no PC o toque espera ela fechar (a espera não tem limite); pôr limite se isso incomodar
    except Exception as e:  # A janela do PC pode falhar ao se atualizar: a lista mostra qual perfil ficou em uso
        print_log(f"Celular: não consegui trocar o perfil ({e.__class__.__name__}).")
        return _lista("Algo deu errado agora. Veja abaixo qual perfil está em uso e tente de novo.", False)
    if estado == "sumiu":
        return _lista(SUMIU, False)
    if estado == "ja":
        return _lista(f"“{nome}” já é o perfil em uso: nada mudou.")
    return _lista(f"✔ Perfil em uso agora: “{nome}”. Os próximos envios saem com o remetente, o nome da assinatura e o currículo dele.")


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "ver":
        return _ver(dados)
    if acao == "usar":
        return _confirmar(dados)
    if acao == "usar_sim":
        return _usar(dados)
    raise ValueError("essa ação não existe")
