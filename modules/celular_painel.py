"""Celular: Painel do robô. Uma tela só para ver se está tudo funcionando e parar o app sem ir até o PC: a pausa geral (a mesma do /parar e do /retomar do
Telegram), o estado do robô (as linhas do ícone ao lado do relógio), os números de hoje e da semana e as últimas linhas do log, com telefones, e-mails,
chaves e caminhos escondidos. Só lê o banco; os únicos botões que mudam algo são Pausar e Retomar (este pede um segundo toque). Nada aqui manda mensagem."""
import math
import os
import re
from datetime import datetime, timedelta

import modules.apagar_dados as apagar_dados
import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.followup as followup
import modules.motor as motor
import modules.pausa_geral as pausa_geral
import modules.whatsapp_seguranca as seguranca

ID = "painel"
TITULO = "📊 Painel do robô"
RESUMO = ("Veja se está tudo funcionando (estado do robô, números de hoje e da semana, follow-ups e últimas linhas do log) e use Pausar e Retomar "
          "para parar o app sem ir até o PC.")
HORA_DE_VOLTAR = 8  # shortcut: "até amanhã" é sempre às 8h; fazer configurável se o dono pedir outra hora
# (código no botão, rótulo, o que o botão diz, horas; None = até as 8h de amanhã)
PAUSAS = (("1h", "⏸ Pausar 1 hora", "Volta sozinho daqui a 1 hora.", 1),
          ("4h", "⏸ Pausar 4 horas", "Volta sozinho daqui a 4 horas.", 4),
          ("amanha", "⏸ Pausar até amanhã", f"Volta sozinho às {HORA_DE_VOLTAR}h de amanhã.", None))
DIAS_DA_SEMANA, MAX_ENTREVISTAS, ENTREVISTAS_NA_TELA = 7, 100, 3
LINHAS_DO_LOG, MAX_LINHA = 15, 200  # shortcut: só as últimas linhas, sem filtro; a página Logs do app, no PC, tem os filtros
ARQUIVO_DO_LOG = "autocandidato.log"
AJUDA_DA_PAUSA = ("A pausa geral para tudo de uma vez: e-mail, WhatsApp, respostas do robô, post do dia e a verificação do Gmail e dos sites. O app "
                  "continua aberto e as vagas ficam guardadas. Passado o prazo, tudo volta sozinho.")
RODAPE = ("Só leitura: nada aqui manda mensagem (só Pausar e Retomar mudam algo). O log aparece com telefones, e-mails, chaves e caminhos escondidos; "
          "a lista completa e os filtros estão na página Logs do app, no PC.")
_EMAIL, _WHATSAPP = cand_db.canal_da_candidatura(""), cand_db.canal_da_candidatura(cand_db.PREFIXO_WHATSAPP)  # Os nomes dos canais em resumo_do_periodo
_CAMINHO = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]+[^\s'\"]*[^\s'\".,;:)\]]")  # 'C:\...' (a letra sozinha: o 's' de 'https://' não conta; a pontuação do fim fica)
_NUMERO_LONGO = re.compile(r"\d{8,}|\d{4,}[\s.-]\d{4}(?!\d)")  # Telefone sem DDD ou escrito de um jeito que o mascarar do diagnóstico não pega
_agora = datetime.now  # Os testes trocam por um relógio falso


# --- O que aparece na tela ---
def horas_ate_amanha(agora):
    """Horas inteiras até as 8h de amanhã, arredondadas para cima: a pausa nunca acaba antes das 8h."""
    volta = (agora + timedelta(days=1)).replace(hour=HORA_DE_VOLTAR, minute=0, second=0, microsecond=0)
    return math.ceil((volta - agora).total_seconds() / 3600)


def _limpa(linha):
    """Uma linha do log, do estado ou de um motivo como pode ir para o celular: sem chaves, e-mails, telefones, caminhos nem números longos, e curta."""
    texto = _CAMINHO.sub("[caminho]", diagnostico.mascarar(str(linha)))
    return _NUMERO_LONGO.sub("[número]", texto)[:MAX_LINHA]


def _seguro(nome, montar):
    """Cada parte da tela se vira sozinha: com o banco ocupado, só ela vira um aviso (como o histórico do simulado)."""
    try:
        return montar()
    except Exception as e:  # Banco ocupado ou parte com defeito: o resto do painel abre do mesmo jeito
        return [t.aviso(f"Não consegui ler {nome} agora ({e.__class__.__name__}). Toque em 🔄 Atualizar para tentar de novo.", False)]


def _situacao():
    geral, whatsapp = pausa_geral.ate(), seguranca.pausa_ativa()
    if geral:
        return [t.aviso(f"⛔ PAUSA GERAL ligada até {geral:%d/%m às %H:%M}. O app não manda e-mail nem WhatsApp, o robô não responde sozinho e o Gmail "
                        "e os sites não são verificados.", False)]
    if whatsapp:
        return [t.aviso(f"⏸ Envios pelo WhatsApp pausados até {whatsapp['pausa_ate']:%d/%m às %H:%M} ({whatsapp['tipo']}). O resto do app não está em pausa.", False)]
    return [t.aviso("✔ Nenhuma pausa ligada. Veja abaixo o estado de cada parte.")]


def _estado():
    # O endereço e o código da página do celular não saem daqui; a pausa geral já tem o aviso de cima
    linhas = [linha for linha in motor.linhas() if not linha.startswith(("Celular:", "⛔ Pausa geral"))]
    return [t.secao("⚙ Estado do robô"), t.texto("\n".join("• " + _limpa(linha) for linha in linhas) or "• App aberto.")]


def _numeros(agora):
    meia_noite = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    hoje = cand_db.resumo_do_periodo(dias=(agora - meia_noite).total_seconds() / 86400, fim=agora)["por_canal"]
    respostas = cand_db.resumo_do_periodo(dias=DIAS_DA_SEMANA, fim=agora)["respostas"]
    fim = (agora + timedelta(days=DIAS_DA_SEMANA)).strftime("%Y-%m-%d %H:%M")
    entrevistas = [e for e in cand_db.proximas_entrevistas(agora, limite=MAX_ENTREVISTAS) if e["data_hora"] < fim]
    cfg = config_mgr.get_config()
    por_email, por_whatsapp = len(followup.pendentes()), len(followup.pendentes_whatsapp())
    desligado = lambda chave, padrao: "" if cfg.get(chave, padrao) else " (desligado)"
    email, whatsapp = hoje.get(_EMAIL, 0), hoje.get(_WHATSAPP, 0)
    linhas = [f"📨 Currículos enviados hoje: {email + whatsapp} (e-mail {email}, WhatsApp {whatsapp})",
              f"💬 Respostas de recrutadores nos últimos {DIAS_DA_SEMANA} dias: {respostas}",
              f"🔁 Follow-ups esperando: {por_email} por e-mail{desligado('followup_ativo', True)}, {por_whatsapp} pelo WhatsApp{desligado('followup_whatsapp_ativo', False)}",
              "   O app manda follow-up sozinho: " + ("SIM (desligue em ⚙ Ajustes rápidos)" if cfg.get("followup_envio_automatico", False) else "não, ele só avisa"),
              f"📅 Entrevistas nos próximos {DIAS_DA_SEMANA} dias: {len(entrevistas)}"]
    for e in entrevistas[:ENTREVISTAS_NA_TELA]:
        dia = e["data_hora"]
        linhas.append(f"   • {dia[8:10]}/{dia[5:7]} {dia[11:16]} · {e['empresa'] or e['vaga'] or 'Entrevista'}" + (" (a confirmar)" if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else ""))
    linhas.append(f"🤖 Respostas do robô esperando você: {len(cand_db.robo_abertas())}")
    return [t.secao("📊 Números"), t.texto("\n".join(_limpa(linha) for linha in linhas))]


def _atividade():
    linhas = diagnostico.ler_log(os.path.join(apagar_dados.pasta_de_dados(), ARQUIVO_DO_LOG), LINHAS_DO_LOG)
    return [t.secao(f"🧾 Atividade recente (últimas {LINHAS_DO_LOG} linhas do log; a de baixo é a mais nova)"),
            t.texto("\n".join(_limpa(linha) for linha in linhas) or "O log está vazio ou ainda não existe.")]


def _tela(aviso=None, manter=False):
    agora = _agora()
    return t.tela(TITULO, aviso, *_seguro("a pausa", _situacao),
                  t.botao("🔄 Atualizar", "atualizar"),
                  t.secao("⏸ Pausar ou retomar"), t.texto(AJUDA_DA_PAUSA),
                  t.opcoes(*[t.opcao(rotulo, "pausar", detalhe, p=codigo) for codigo, rotulo, detalhe, _ in PAUSAS]),
                  t.botao("▶ Retomar", "confirmar_retomar"),
                  *_seguro("o estado do robô", _estado), *_seguro("os números", lambda: _numeros(agora)), *_seguro("o log", _atividade),
                  t.secao("Ir para"), t.botao("✅ O que fazer hoje", "abrir", "fazer_hoje"), t.botao("⚙ Ajustes rápidos (follow-ups)", "abrir", "ajustes"),
                  t.texto(RODAPE), manter=manter)


# --- Pausar e retomar ---
def _mudar(fazer, resultado, manter):
    """Faz o que muda o app (pausar ou retomar) e volta ao painel com o resultado; sem conseguir, o painel mostra como ficou."""
    try:
        aviso = t.aviso(resultado(fazer()))
    except Exception as e:  # Banco ocupado: o estado do painel é o que valeu
        aviso = t.aviso(f"Não consegui agora ({e.__class__.__name__}). Veja abaixo como ficou e tente de novo.", False)
    return _tela(aviso, manter=manter)


def _pausar(dados):
    pedida = next((p for p in PAUSAS if p[0] == dados.get("p")), None)  # Vem do celular: só vale o que está na lista
    if pedida is None:
        raise ValueError("essa pausa não existe")
    horas = pedida[3] or horas_ate_amanha(_agora())  # Conta na hora do toque: a tela pode estar velha
    return _mudar(lambda: pausa_geral.parar(horas), lambda fim: f"✔ Pausa geral ligada até {fim:%d/%m às %H:%M}.", manter=True)


def _confirmar_retomar():
    voltar = t.botao("← Voltar ao painel", "abrir")
    try:
        geral, whatsapp = pausa_geral.ate(), seguranca.pausa_ativa()
        if not (geral or whatsapp):
            return t.tela(TITULO, t.aviso("Nenhuma pausa ligada agora: não há o que retomar."), voltar)
        ligadas = ([f"• Pausa geral até {geral:%d/%m às %H:%M}."] if geral else [])
        ligadas += [_limpa(f"• Envios do WhatsApp pausados até {whatsapp['pausa_ate']:%d/%m às %H:%M}: {whatsapp['tipo']} ({whatsapp['motivo']}).")] if whatsapp else []
    except Exception as e:  # Sem ler a pausa não há o que confirmar
        return t.tela(TITULO, t.aviso(f"Não consegui ler a pausa agora ({e.__class__.__name__}). Tente de novo.", False), voltar)
    risco = [t.aviso("Esta pausa veio de um AVISO do próprio WhatsApp sobre a sua conta. Retomar agora pode arriscar a conta: só retome se tiver certeza.",
                     False)] if whatsapp and whatsapp["tipo"] == seguranca.TIPO_AVISO else []
    return t.tela(TITULO, t.secao("▶ Retomar o robô?"), t.texto("Hoje está assim:\n" + "\n".join(ligadas)), *risco,
                  t.texto("Retomar desliga as pausas: o app volta a mandar e-mail e WhatsApp e a responder recrutadores, e as vagas do WhatsApp que "
                          "esperavam voltam para a agenda (saem sozinhas, dentro dos horários e limites). Se você pausou de propósito, não toque em Sim."),
                  t.botao("✅ Sim, retomar tudo", "retomar"), t.botao("← Não, voltar", "abrir"))


def _retomado(voltaram):
    return "▶ Tudo retomado: a pausa geral e a do WhatsApp foram desligadas" + (f"; {voltaram} vaga(s) do WhatsApp voltaram para a agenda." if voltaram else ".")


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "pausar":
        return _pausar(dados)
    if acao == "confirmar_retomar":
        return _confirmar_retomar()
    if acao == "retomar":
        return _mudar(pausa_geral.retomar, _retomado, manter=False)
    return _tela(manter=True)  # atualizar (e qualquer outro toque): o mesmo painel, sem pular para o topo
