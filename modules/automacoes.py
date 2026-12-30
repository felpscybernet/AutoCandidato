"""Tarefas periódicas em segundo plano: verificar respostas na caixa de entrada e follow-ups pendentes."""
import threading
from datetime import datetime, timedelta

from .utils import print_log, executar_em_thread, na_ui
import modules.candidaturas as cand_db
import modules.agencias_trabalhador as agencias
import modules.alertas_palavras as alertas_palavras
import modules.config_manager as config_mgr
import modules.conversa_de_volta as conversa_de_volta
import modules.followup as followup
import modules.fontes_de_vagas as fontes
import modules.inbox_monitor as inbox
import modules.linkedin_alertas as linkedin
import modules.linkedin_automacao as linkedin_automacao
import modules.manutencao as manutencao
import modules.melhor_horario as melhor_horario
import modules.newsletters_vagas as newsletters
import modules.post_automatico as post_automatico
import modules.post_linkedin as post_linkedin
import modules.energia as energia
import modules.envio_seguro as envio_seguro
import modules.revisita_links as revisita_links
import modules.supervisor as supervisor
import modules.robo_respostas as robo
import modules.silencio as silencio
import modules.vagas_whatsapp as vagas

ATRASO_INICIAL_MS = 8000  # Espera a janela abrir antes da primeira verificação

_lock = threading.Lock()
_root = None
_ao_terminar = []
_horarios = {"ultima": None, "proxima": None}  # Para o menu do ícone ao lado do relógio: quando foi a última verificação e quando vem a próxima


def iniciar(root, ao_terminar):
    """Agenda a primeira verificação e as seguintes (a cada N minutos, conforme as configurações)."""
    global _root
    _root = root
    _ao_terminar.append(ao_terminar)
    _horarios["proxima"] = datetime.now() + timedelta(milliseconds=ATRASO_INICIAL_MS)
    root.after(ATRASO_INICIAL_MS, _ciclo)

def iniciar_aviso(ao_terminar):
    _ao_terminar.append(ao_terminar)

def _ciclo():
    executar_agora(manual=False)
    minutos = max(5, int(config_mgr.get_config().get("intervalo_verificacao_inbox_min", 30) or 30))
    _horarios["proxima"] = datetime.now() + timedelta(minutes=minutos)
    try:
        _root.after(minutos * 60_000, _ciclo)
    except Exception:
        pass  # Janela fechada

def em_execucao():
    return _lock.locked()

def ultima_verificacao():
    """Quando a última verificação terminou (datetime), ou None se ainda não houve uma desde que o app abriu."""
    return _horarios["ultima"]

def proxima_verificacao():
    """Quando vem a próxima verificação automática (datetime), ou None."""
    return _horarios["proxima"]

def executar_agora(manual=True):
    """Dispara uma verificação em segundo plano. Retorna False se já houver uma em andamento."""
    if _lock.locked():
        if manual:
            print_log("Uma verificação já está em andamento.")
        return False
    executar_em_thread(_executar, manual)
    return True

def bloco_caixa(manual, economico):
    """Primeiro bloco do motor: a caixa de entrada. Devolve o que entra no resultado do ciclo. Roda aqui ou no motor em processo próprio."""
    try:
        inbox.consertar_textos_crus()  # Uma vez: os e-mails guardados crus antes da 4.18.0
        inbox.consertar_notificacoes_sociais()  # Uma vez: as notificações do LinkedIn que viraram candidaturas falsas
        inbox.consertar_golpes_nas_respostas()  # Uma vez: a resposta com cara de golpe que tinha virado entrevista
    except Exception as e:
        print_log(f"Erro ao consertar os textos de e-mail antigos: {e}")
    novidades = []
    try:
        novidades = inbox.verificar_respostas()
    except Exception as e:
        print_log(f"Erro ao verificar a caixa de entrada: {e}")
    return {"novidades": novidades}

def bloco_sites(manual, economico):
    """Segundo bloco do motor: alertas do LinkedIn, fotos de anúncio, sites de vagas, manutenção e o rascunho do post. Roda aqui ou no motor
    em processo próprio. Nada aqui abre o WhatsApp nem o Chrome."""
    resultado = {}
    try:
        resultado["vagas_linkedin"] = linkedin.verificar_alertas()
    except Exception as e:
        print_log(f"Erro ao ler os alertas do LinkedIn: {e}")
    try:
        vagas.reler_fotos_guardadas()  # Fotos de anúncio que a IA (sobrecarregada) não leu: mais uma tentativa
    except Exception as e:
        print_log(f"Erro ao reler as fotos de anúncio guardadas: {e}")
    try:
        if not economico or manual:  # Na bateria fraca, os sites ficam para quando voltar à tomada
            resultado["vagas_sites"] = fontes.verificar_fontes(forcar=manual) + newsletters.verificar_newsletters() + agencias.verificar(forcar=manual)
    except Exception as e:
        print_log(f"Erro ao ler os sites de vagas: {e}")
    try:
        alertas_palavras.avisar(resultado.get("vagas_linkedin", []) + resultado.get("vagas_sites", []))  # Quem escreveu palavras-chave é avisado das vagas novas que as trouxerem
    except Exception as e:
        print_log(f"Erro nos avisos por palavra-chave: {e}")
    try:
        agencias.dar_prazo_as_antigas()  # Uma vez: as vagas do dia das Agências de antes da 4.21.3 ganham prazo
        vagas.dar_prazo_as_entrevistas()  # Uma vez: 'Ir à entrevista' de antes da 4.22.0 ganha a data da entrevista como prazo
        vagas.rebaixar_as_so_pcd()  # Uma vez: as tarefas só para PcD de antes da 4.24.4 descem na fila
        vagas.marcar_perdidas_por_prazo()
        vagas.avisar_comparecimentos()
        manutencao.verificacao_semanal()
    except Exception as e:
        print_log(f"Erro na manutenção periódica: {e}")
    try:
        silencio.arquivar_parados()  # 30 dias sem resposta: 'Sem retorno'
        revisita_links.revisitar()  # O anúncio das suas inscrições foi encerrado ou mudou?
    except Exception as e:
        print_log(f"Erro ao rever as candidaturas paradas: {e}")
    try:
        if not economico or manual:  # O post fica para quando o notebook voltar à tomada
            resultado["post_id"] = post_linkedin.preparar_do_dia()
    except Exception as e:
        print_log(f"Erro ao preparar o post do LinkedIn: {e}")
    return resultado

BLOCOS = {"caixa": bloco_caixa, "sites": bloco_sites}  # O que o motor em processo próprio sabe fazer

def _bloco(nome, manual, economico):
    """Roda um bloco: no motor em processo próprio, se a opção está ligada e ele responde; senão aqui mesmo, como sempre foi. Se o motor caiu no
    meio do bloco, ele não se repete aqui (o que já foi feito não se faz duas vezes): o bloco fica para o ciclo seguinte."""
    import modules.motor_separado as motor_separado  # Import local: o cano só existe com a opção ligada
    if motor_separado.ligado():
        try:
            return motor_separado.pedir(nome, manual=manual, economico=economico)
        except motor_separado.MotorIndisponivel as erro:
            print_log(f"Motor em processo próprio: {erro}.")
            if erro.comecou:
                return {}
            print_log(f"O bloco '{nome}' roda na janela neste ciclo.")
    return BLOCOS[nome](manual, economico)

def _executar(manual):
    import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
    try:
        import modules.comando_por_email as comando_por_email  # Import local: só quem escreveu o segredo usa
        comando_por_email.conferir()  # Antes da pausa: assim o RETOMAR por e-mail também funciona
    except Exception as erro:
        print_log(f"Comando por e-mail: não deu para conferir ({erro.__class__.__name__}).")
    if pausa_geral.ativa():
        print_log(f"{pausa_geral.motivo()}: a verificação do Gmail e dos sites ficou para depois.")
        return
    if not _lock.acquire(blocking=False):
        return
    minutos = max(5, int(config_mgr.get_config().get("intervalo_verificacao_inbox_min", 30) or 30))
    supervisor.batimento("Automações (Gmail, sites, follow-ups)", minutos * 60 + 600, "verificação manual" if manual else "ciclo automático")
    resultado = {"manual": manual, "novidades": [], "followups_pendentes": [], "followups_enviados": 0, "falhas_followup": [],
                 "vagas_linkedin": [], "vagas_sites": []}
    try:
        try:
            cand_db.backup_do_dia()  # Uma cópia de segurança por dia, mesmo com o app aberto direto
        except Exception as e:
            print_log(f"Não foi possível fazer a cópia de segurança do banco: {e}")
        try:
            import modules.email_manager as email_mgr  # Import local: só a conferência dos envios interrompidos precisa do perfil aqui
            if envio_seguro.emails_interrompidos():
                envio_seguro.conferir_emails(email_mgr._dados_perfil_ativo(), inbox.email_nos_enviados)
        except Exception as e:
            print_log(f"Erro ao conferir os envios interrompidos: {e}")
        economico = energia.modo_economico()
        if economico:
            print_log(energia.texto())
        resultado.update(_bloco("caixa", manual, economico))  # Motor: a caixa de entrada
        try:
            robo.responder_novidades(resultado["novidades"])  # A IA escreve a resposta de cada recrutador (e envia o simples, se você ligou)
            robo.retomar_interrompidas()  # O app fechou no meio de um envio: a resposta volta para você, em vez de sumir
            robo.retomar_agendadas()
            robo.aposentar_superadas()  # A pendente que a resposta seguinte da mesma conversa já cobriu sai da lista
        except Exception as e:
            print_log(f"Erro no robô de respostas: {e}")
        resultado.update(_bloco("sites", manual, economico))  # Motor: alertas, sites, manutenção e o rascunho do post
        try:
            conversa_de_volta.talvez_resumo()  # Domingo à noite: o resumo da semana para quem manda as vagas
            import modules.proximas_acoes as proximas_acoes  # Import local: a lista do que fazer usa muitos módulos
            proximas_acoes.talvez_mandar_resumo()  # De manhã: o que fazer hoje, no celular
        except Exception as e:
            print_log(f"Erro na manutenção periódica: {e}")
        try:
            if not economico or manual:
                resultado["post_publicado"] = post_automatico.publicar_o_do_dia()  # Só faz algo se você ligou a chave
                resultado["post_no_x"] = post_automatico.publicar_no_x_o_do_dia()  # Só com o X conectado e a chave do X ligada
        except Exception as e:
            print_log(f"Erro ao publicar o post: {e}")
        linkedin_automacao.iniciar_se_ligado()

        pendentes = followup.pendentes()
        if pendentes and config_mgr.get_config().get("followup_envio_automatico", False):
            print_log(f"Enviando {len(pendentes)} follow-up(s) automaticamente...")
            resultado["followups_enviados"], resultado["falhas_followup"] = followup.enviar_lote(pendentes)
            pendentes = followup.pendentes()
        resultado["followups_pendentes"] = pendentes
        for c in [c for c in followup.pendentes_whatsapp_para_enviar_sozinho() if melhor_horario.agora_e_bom(c["destinatario"])]:  # Só com "Enviar follow-ups sozinho" ligado (com a proteção da conta)
            followup.enviar_followup_whatsapp(c)
            resultado["followups_whatsapp"] = resultado.get("followups_whatsapp", 0) + 1
        if manual:
            print_log(f"Verificação concluída: {len(resultado['novidades'])} novidade(s), {len(pendentes)} follow-up(s) pendente(s).")
    finally:
        _horarios["ultima"] = datetime.now()
        _lock.release()
    for callback in _ao_terminar:
        na_ui(callback, resultado)
