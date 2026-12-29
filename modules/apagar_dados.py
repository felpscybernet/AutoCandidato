"""Apagar meus dados: tira do computador o que o app guardou de você (banco, configurações, perfis, modelos, currículos copiados, o site de portfólio gerado, perfis do
Chrome do app, diagnósticos, logs e as senhas e chaves do app no Gerenciador de Credenciais). O código do app nunca é apagado: só os nomes
desta lista, dentro da pasta de dados. Antes, a tela gera o .zip do 'Exportar tudo'. O que o Windows não deixa apagar com o app aberto
(o log, o perfil do Chrome) sai logo depois que o app fecha."""
import os
import shutil
import subprocess
import sys

from .utils import print_log
import modules.agenda as agenda
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.curriculo_por_vaga as curriculo_por_vaga
import modules.fotografia_pagina as fotografia_pagina
import modules.gmail_oauth as gmail_oauth
import modules.linkedin_api as linkedin_api
import modules.pacote_entrevista as pacote_entrevista
import modules.portfolio_site as portfolio_site
import modules.profile_manager as profile_mgr
import modules.registro_envios as registro_envios
import modules.x_api as x_api

PALAVRA_DE_CONFIRMACAO = "APAGAR"
ARQUIVOS = ("candidaturas.db", "candidaturas.db-wal", "candidaturas.db-shm", "config.json", "profiles.json", "email_templates.json",
            "blocked_emails.json", "log_envios.csv", "atualizacao.json", "autocandidato.log", "autocandidato.log.1")
PASTAS = ("imagens_do_resultado", cand_db.PASTA_BACKUPS, registro_envios.PASTA, curriculo_por_vaga.PASTA, agenda.PASTA, fotografia_pagina.PASTA, pacote_entrevista.PASTA, portfolio_site.PASTA,
          "whatsapp-profile", "linkedin-profile", "facebook-profile", "x-profile")


def pasta_de_dados():
    return os.path.dirname(os.path.abspath(cand_db._caminho_db))

def o_que_sera_apagado(pasta=None):
    """Os caminhos que existem hoje e serão apagados (só os nomes das listas acima, dentro da pasta de dados)."""
    pasta = pasta or pasta_de_dados()
    banco = os.path.basename(cand_db._caminho_db)  # candidaturas.db no app; o arquivo do teste nos testes
    nomes = dict.fromkeys([*ARQUIVOS, banco, banco + "-wal", banco + "-shm", *PASTAS])
    return [os.path.join(pasta, nome) for nome in nomes if os.path.lexists(os.path.join(pasta, nome))]

def credenciais():
    """[(serviço, chave)] das senhas e chaves do app no Gerenciador de Credenciais do Windows."""
    emails = {p.get("email_usuario") for p in profile_mgr._current_profiles.values() if isinstance(p, dict) and p.get("email_usuario")}
    return ([(profile_mgr.KEYRING_SERVICE, e) for e in emails] + [(gmail_oauth.SERVICO_NO_COFRE, e) for e in emails]
            + [(config_mgr.SERVICO_NO_COFRE, chave) for chave in config_mgr.SEGREDOS]
            + [(linkedin_api.SERVICO_NO_COFRE, "token"), (x_api.SERVICO_NO_COFRE, "renovacao")])

def _apagar_caminho(caminho):
    if os.path.isdir(caminho) and not os.path.islink(caminho):
        shutil.rmtree(caminho)
    else:
        os.remove(caminho)

def apagar(pasta=None, cofre=None, agendar=True):
    """Apaga os dados. Retorna {'apagados': n, 'credenciais': n, 'depois': [caminhos]}. Cada item é tentado sozinho: um arquivo preso
    não impede o resto. Com agendar, os mesmos caminhos são apagados de novo quando o app fechar (o log e o Chrome ficam presos até lá, e o
    app escreve mais uma linha ao fechar)."""
    pasta = pasta or pasta_de_dados()
    cofre = cofre if cofre is not None else profile_mgr.keyring
    caminhos, apagados = o_que_sera_apagado(pasta), 0
    for caminho in caminhos:
        try:
            _apagar_caminho(caminho)
            apagados += 1
        except OSError:
            pass
    tiradas = 0
    for servico, chave in credenciais() if cofre else ():
        try:
            cofre.delete_password(servico, chave)
            tiradas += 1
        except Exception:  # Não havia essa senha no cofre, ou ele não deixou: o resto continua
            pass
    if caminhos and agendar:
        _limpar_depois_que_o_app_fechar(caminhos)
    return {"apagados": apagados, "credenciais": tiradas, "depois": caminhos}

def _limpar_depois_que_o_app_fechar(caminhos):
    """Um comando separado espera uns segundos (o app já terá fechado) e apaga o que ficou. Só roda no Windows."""
    if sys.platform != "win32":
        return None
    comandos = ["ping -n 6 127.0.0.1 >nul"]
    for caminho in caminhos:
        comandos.append(f'rd /s /q "{caminho}" 2>nul' if os.path.basename(caminho) in PASTAS else f'del /f /q "{caminho}" 2>nul')
    return subprocess.Popen(["cmd", "/c", " & ".join(comandos)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

def gerar_copia_antes(caminho):
    """O mesmo .zip do 'Exportar tudo': a última chance de levar os seus dados."""
    import modules.relatorios as relatorios  # Import local: o relatório importa metade do app
    return relatorios.exportar_tudo(caminho)

def confirmou(digitado):
    return (digitado or "").strip().upper() == PALAVRA_DE_CONFIRMACAO
