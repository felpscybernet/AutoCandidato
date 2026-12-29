"""Celular: WhatsApp. O estado das vagas automáticas do WhatsApp, só para ler: se o monitoramento e o envio automático estão ligados, se há pausa (e até quando), quantos
envios saíram hoje contra o limite do dia, as vagas que esperam horário na agenda, as últimas vagas lidas e as últimas linhas do log que falam de WhatsApp. Nada aqui abre
o Chrome nem o WhatsApp e nada manda mensagem: para pausar ou retomar, o botão leva ao Painel do robô. Contatos, chaves e caminhos aparecem escondidos."""
import os
from datetime import datetime

import modules.apagar_dados as apagar_dados
import modules.candidaturas as cand_db
import modules.celular_painel as celular_painel
import modules.celular_telas as t
import modules.celular_vagas as celular_vagas
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.pausa_geral as pausa_geral
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca
from modules.utils import converter_data

ID = "whatsapp"
TITULO = "💬 WhatsApp"
RESUMO = ("O que o WhatsApp está fazendo, só para ler: monitoramento e envio automático, pausa, envios de hoje contra o limite, vagas esperando horário na agenda, "
          "as últimas vagas lidas e o log do WhatsApp, com contatos escondidos.")
MAX_AGENDADAS, MAX_VAGAS, LINHAS_DO_LOG = 8, 10, 12  # shortcut: só as primeiras de cada lista (a tela do celular cabe 80 blocos); o resto está na página WhatsApp do PC
PAUSAR = ("A pausa geral e a do WhatsApp se ligam e se desligam no Painel do robô; lá o Retomar pede um segundo toque. Esta tela só mostra como está.")
RODAPE = ("Só leitura: nada aqui abre o WhatsApp nem o Chrome e nada manda mensagem. Para ligar o monitoramento ou mudar o envio automático e os limites, use a página "
          "WhatsApp no PC. Telefones, e-mails, chaves e caminhos aparecem escondidos.")
_agora = datetime.now  # Os testes trocam por um relógio falso
_seguro, _limpa = celular_painel._seguro, celular_painel._limpa  # Cada parte se vira sozinha e o log sai sem contato, como no Painel do robô


def _data(texto):
    momento = converter_data(texto)
    return f"{momento:%d/%m %H:%M}" if momento else "sem data"


def _para_quem(v):
    """O contato da vaga escondido; a vaga sem e-mail nem WhatsApp tem link ou é para entregar o currículo pessoalmente."""
    if v["email"] or v["whatsapp"]:
        return celular_vagas._para_quem(v)
    if v["link"]:
        return _limpa(f"Link ({cand_db.dominio_do_link(v['link'])})")
    return "Presencial" if v["decisao"] == vagas.PRESENCIAL else "sem contato"


# --- As partes da tela (cada uma devolve uma lista de blocos) ---
def _pausas(agora):
    geral, whatsapp = pausa_geral.ate(agora), seguranca.pausa_ativa(agora)
    avisos = [t.aviso(f"⛔ PAUSA GERAL ligada até {geral:%d/%m às %H:%M}: o app não manda nada pelo WhatsApp.", False)] if geral else []
    if whatsapp:
        avisos.append(t.aviso(f"⏸ Envios pelo WhatsApp pausados até {whatsapp['pausa_ate']:%d/%m às %H:%M}. " + _limpa(f"{whatsapp['tipo']}: {whatsapp['motivo']}"), False))
    return avisos or [t.aviso("✔ Nenhuma pausa ligada.")]


def _monitoramento():
    cfg = config_mgr.get_config()
    conversa = (cfg.get("nome_grupo_vagas") or "").strip()
    rodando = wpp.monitoramento_ativo()
    liga = lambda chave, padrao: "ligado" if cfg.get(chave, padrao) else "desligado"
    linhas = [f"Iniciar o monitoramento ao abrir o app: {liga('whatsapp_iniciar_ao_abrir', False)}",
              f"{'●' if rodando else '○'} Monitor das vagas agora: {'rodando' if rodando else 'parado'}",
              "Conversa das vagas: " + ("escolhida" if conversa and conversa != wpp.NOME_PADRAO_SEM_CONFIGURAR else "ainda não escolhida (sem ela o monitor não começa)"),
              "Envio automático das vagas: " + ("ligado: a vaga nova sai sozinha, sem clique (no horário e dentro dos limites)" if vagas.envio_automatico_ligado()
                                                else "desligado: a vaga nova espera você clicar em “Enviar agora” no PC"),
              f"Acompanhar as respostas dos recrutadores pelo WhatsApp: {liga('whatsapp_monitorar_respostas', True)}"]
    return [t.secao("⚙ Monitoramento"), t.texto("\n".join(linhas))]


def _protecao(agora):
    cfg = config_mgr.get_config()
    texto, situacao = seguranca.resumo(agora, cfg)  # A mesma faixa "Proteção da conta" da página do PC
    _, por_dia = seguranca._limites(cfg, agora)  # O limite que vale agora: o configurado, já descontados os sinais ruins e o modo recuperação
    hoje = cand_db.envios_whatsapp_hoje()  # Os que saíram hoje e os que estão na fila: os mesmos que contam para o limite
    envios = f"{hoje} de {por_dia} (restam {max(0, por_dia - hoje)})" if por_dia else f"{hoje} (sem limite por dia)"
    return [t.secao("📤 Envios e limites"), t.texto(f"Envios pelo WhatsApp hoje: {envios}"), t.texto(texto) if situacao != "pausado" else None]  # Pausado: o aviso do alto já diz


def _agenda(agora):
    fila = cand_db.vagas_agendadas()
    titulo = t.secao(f"📅 Esperando horário na agenda ({len(fila)})")
    if not fila:
        return [titulo, t.texto("Nenhuma vaga esperando horário.")]

    def quando(v):
        sai = converter_data(v["enviar_depois_de"])
        return f"a partir de {sai:%d/%m às %H:%M}" if sai and sai > agora else "sai quando o horário e os limites deixarem"
    linhas = [f"• {celular_vagas._titulo(v)} · {_para_quem(v)} · {quando(v)}" for v in fila[:MAX_AGENDADAS]]
    return [titulo, t.texto("\n".join(linhas)), t.texto(f"E mais {len(fila) - MAX_AGENDADAS}: veja todas na página WhatsApp do PC.") if len(fila) > MAX_AGENDADAS else None]


def _vagas_lidas():
    registros = cand_db.listar_vagas_recebidas()  # As mesmas da tabela "Vagas recebidas" do PC, da mais nova para a mais antiga
    quantas = lambda *decisoes: sum(1 for r in registros if r["decisao"] in decisoes)
    resumo = (f"{len(registros)} vaga(s) · {quantas(vagas.ENVIADA)} enviada(s) · {quantas(vagas.AGUARDANDO, vagas.LIMITE)} esperando você · "
              f"{quantas(vagas.AGENDADA)} agendada(s)")
    linhas = [f"• {_data(r['recebida_em'])} · {celular_vagas._titulo(r)} · {_limpa(r['origem'] or '—')} · {r['decisao']} · {_para_quem(r)}" for r in registros[:MAX_VAGAS]]
    return [t.secao(f"📥 Últimas vagas lidas (as {MAX_VAGAS} mais novas)"), t.texto(resumo), t.texto("\n".join(linhas) or "Nenhuma vaga lida ainda.")]


def _log():
    linhas = diagnostico.ler_log(os.path.join(apagar_dados.pasta_de_dados(), celular_painel.ARQUIVO_DO_LOG), LINHAS_DO_LOG, busca="whatsapp")
    return [t.secao(f"🧾 O log fala de WhatsApp (últimas {LINHAS_DO_LOG} linhas; a de baixo é a mais nova)"),
            t.texto("\n".join(_limpa(linha) for linha in linhas) or "Nenhuma linha do log fala de WhatsApp ainda (ou o log está vazio).")]


def _tela(manter=False):
    agora = _agora()
    return t.tela(TITULO, *_seguro("as pausas", lambda: _pausas(agora)), t.botao("🔄 Atualizar", "atualizar"), *_seguro("o monitoramento", _monitoramento),
                  *_seguro("a proteção da conta", lambda: _protecao(agora)), *_seguro("a agenda", lambda: _agenda(agora)), *_seguro("as vagas lidas", _vagas_lidas),
                  *_seguro("o log", _log), t.secao("⏸ Pausar ou retomar"), t.texto(PAUSAR), t.botao("⏸ Pausar ou retomar no Painel do robô", "abrir", "painel"),
                  t.texto(RODAPE), manter=manter)


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao != "atualizar":
        raise ValueError("essa ação não existe")
    return _tela(manter=True)  # Atualizar não joga você para o topo
