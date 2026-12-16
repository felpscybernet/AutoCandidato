"""Próximas ações: a resposta para 'o que eu preciso fazer agora?', juntando o que estava espalhado pelas telas."""
from datetime import datetime, timedelta

from .utils import FORMATO_DATA_LOG, converter_data
import modules.agenda as agenda
import modules.conversa_de_volta as conversa_de_volta
import modules.dados_com_validade as validade
import modules.diagnostico as diagnostico
import modules.rede_contatos as rede
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.followup as followup
import modules.linkedin_api as linkedin_api
import modules.manutencao as manutencao
import modules.notificacoes as notificacoes
import modules.post_automatico as post_automatico
import modules.post_linkedin as post_linkedin
import modules.provas as provas
import modules.temperatura as temperatura
import modules.silencio as silencio
import modules.inscricoes_por_email as inscricoes
import modules.prazos_vaga as prazos
import modules.processo_seletivo as processo
import modules.vagas_whatsapp as vagas

VENCENDO, ENTREVISTA, CONFIRMAR, RESPONDER, AGRADECER = "Vaga vencendo", "Entrevista", "Confirmar entrevista", "Responder recrutador", "Agradecer"
COMPARECER, INSCREVER, CONFERIR, CORRIGIR, FOLLOWUP = "Comparecer", "Inscrever-se", "Conferir vaga", "Corrigir envio", "Fazer follow-up"
POSTAR, RECONECTAR = "Postar no LinkedIn", "Reconectar o LinkedIn"
RETORNAR, VINCULAR, QUEM_ESCREVEU = "Retornar contato", "Recrutador novo?", "Quem escreveu?"
MENSAGEM_DE_VOLTA = "Mensagem de volta"
CONFLITO = "Conflito de entrevistas"
INDICACAO = "Pedir indicação"
CONFIRMAR_DADOS = "Confirmar seus dados"
PREENCHER_DADOS = "Preencher seus dados"
PRIMEIROS_PASSOS = "Primeiros passos"
# Os seus dados que mais fazem falta: sem eles o robô segura a resposta, o Ctrl+Alt+Shift+D não tem o que colar e a distância não é calculada
DADOS_QUE_FAZEM_FALTA = (("meu_telefone", "telefone"), ("minha_regiao", "onde você mora"), ("minha_pretensao", "pretensão salarial"),
                         ("minha_disponibilidade", "disponibilidade"), ("minha_data_nascimento", "data de nascimento"),
                         ("meu_linkedin", "endereço do seu LinkedIn"))
PROVA, REENGAJAR, SILENCIO, CONFERIR_INSCRICAO = "Fazer a atividade", "Reengajar", "Silêncio no canal", "Conferir inscrição"
ETAPA, PROPOSTA, ANOTAR, COBRAR, MANUTENCAO = "Etapa do processo", "Responder proposta", "Anotar a entrevista", "Cobrar retorno", "Conferir o app"
COMO_FOI = "Como foi a entrevista?"
# Mais urgente primeiro. O post vem antes das inscrições: elas passam de dez, e a tabela mostra cinco linhas
ORDEM = (RETORNAR, CONFLITO, MANUTENCAO, PRIMEIROS_PASSOS, SILENCIO, VENCENDO, ENTREVISTA, PROVA, PROPOSTA, ETAPA, CONFIRMAR, COMO_FOI, VINCULAR, QUEM_ESCREVEU, RESPONDER, PREENCHER_DADOS, CONFIRMAR_DADOS, AGRADECER, CONFERIR_INSCRICAO, INDICACAO, MENSAGEM_DE_VOLTA, ANOTAR, COBRAR, POSTAR, RECONECTAR, COMPARECER, INSCREVER, CONFERIR, CORRIGIR, FOLLOWUP, REENGAJAR)
DIAS_PARA_RESPONDER = 7
MAX_INSCRICOES = 10  # As vagas dos sites podem ser muitas: aqui ficam as melhores, e o resto está na página WhatsApp
HORAS_ATE_AGRADECER, DIAS_PARA_AGRADECER = 18, 7
HORAS_ATE_PERGUNTAR_COMO_FOI = 2  # A entrevista 'a confirmar' que já passou: a pergunta vem depois que ela acabou
# 'Pelo WhatsApp' (modo assistido) e 'Limite do dia' também esperam o seu clique: até 25/11/2026 não apareciam aqui
_TIPO_DA_DECISAO = {vagas.INSCRICAO_LINK: INSCREVER, vagas.PRESENCIAL: COMPARECER, vagas.AGUARDANDO: CONFERIR, vagas.VIA_WHATSAPP: CONFERIR,
                    vagas.LIMITE: CONFERIR, vagas.ERRO: CORRIGIR}


def _acao(chave, tipo, titulo, detalhe="", quando=None, candidatura_id=None, vaga_id=None, link="", tarefa=False, prioridade=0, pagina="candidaturas", post_id=None,
          registro_id=None):
    return {"chave": chave, "tipo": tipo, "titulo": titulo, "detalhe": detalhe, "quando": quando, "candidatura_id": candidatura_id,
            "vaga_id": vaga_id, "link": link, "tarefa": tarefa, "prioridade": prioridade, "pagina": pagina, "post_id": post_id, "registro_id": registro_id}

HORAS_DO_CONTATO_URGENTE = 72

def _dos_contatos_urgentes(momento):
    """Áudio e ligação perdida de recrutador: vêm antes de tudo."""
    return [_acao(f"urgente:{e['id']}", RETORNAR, _nome(e), e["descricao"], converter_data(e["data"]), e["candidatura_id"])
            for e in cand_db.contatos_urgentes_desde(momento - timedelta(hours=HORAS_DO_CONTATO_URGENTE))]

def _recente(criado_em, momento):
    """Dos últimos DIAS_PARA_RESPONDER dias: depois disso a conversa esfriou (25/11/2026: a lista tinha um 'Recrutador novo?' de 05/11)."""
    data = converter_data(criado_em)
    return data is None or momento - data <= timedelta(days=DIAS_PARA_RESPONDER)

def _dos_vinculos(momento):
    """Conversas e e-mails de quem não recebeu currículo, mas parece recrutador: você diz de qual vaga são."""
    return [_acao(f"vinculo:{p['id']}", VINCULAR, p["contato"], f"“{p['previa'][:90]}”" + (f" · {p['motivo']}" if p["motivo"] else ""),
                  converter_data(p["criado_em"]), p["candidatura_id"], pagina="vinculo", registro_id=p["id"])
            for p in cand_db.possiveis_recrutadores_pendentes() if _recente(p["criado_em"], momento)]

def _das_incertas(momento):
    """Mensagens em que o app não soube dizer quem escreveu. Aviso do próprio WhatsApp que ficou aqui (antes da 4.11.0) sai sozinho."""
    acoes = []
    for m in cand_db.mensagens_incertas_pendentes():
        if vagas.wpp.e_aviso_do_whatsapp(m["texto"]):
            cand_db.mensagem_incerta_decidir(m["id"], "aviso do WhatsApp")
            continue
        if not _recente(m["criado_em"], momento):
            continue
        acoes.append(_acao(f"autoria:{m['id']}", QUEM_ESCREVEU, _nome(m), f"“{m['texto'][:90] or '[sem texto]'}”", converter_data(m["criado_em"]),
                           m["candidatura_id"], pagina="autoria", registro_id=m["id"]))
    return acoes

def _nome(registro):
    return " – ".join(p for p in (registro.get("cargo") or registro.get("vaga"), registro.get("empresa")) if p) or "Vaga sem título"

def _das_entrevistas(momento):
    acoes = []
    for e in cand_db.proximas_entrevistas(a_partir_de=momento, limite=20):
        data = datetime.strptime(e["data_hora"], "%Y-%m-%d %H:%M")
        if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR:
            acoes.append(_acao(f"confirmar:{e['id']}", CONFIRMAR, _nome(e), e["local"] or "Confira a data e o horário", data, e["candidatura_id"]))
        elif data - momento <= timedelta(hours=48):
            acoes.append(_acao(f"entrevista:{e['id']}", ENTREVISTA, _nome(e), e["local"], data, e["candidatura_id"]))
    for e in cand_db.entrevistas_desde(momento - timedelta(days=DIAS_PARA_AGRADECER)):
        data = datetime.strptime(e["data_hora"], "%Y-%m-%d %H:%M")
        if e["status"] in (cand_db.ENTREVISTA_REALIZADA, cand_db.ENTREVISTA_AGENDADA) and momento - data >= timedelta(hours=HORAS_ATE_AGRADECER):
            acoes.append(_acao(f"agradecer:{e['id']}", AGRADECER, _nome(e), "Uma mensagem curta depois da entrevista ajuda", data, e["candidatura_id"]))
        elif e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and momento - data >= timedelta(hours=HORAS_ATE_PERGUNTAR_COMO_FOI):
            acoes.append(_acao(f"como_foi:{e['id']}", COMO_FOI, _nome(e), f"Era {data:%d/%m às %H:%M} e continua 'a confirmar': abra e clique em "
                               "'Já fiz' (o agradecimento vem depois) ou em 'Cancelada'", data, e["candidatura_id"]))
    return acoes

def _das_respostas(momento):
    desde = (momento - timedelta(days=DIAS_PARA_RESPONDER)).strftime(FORMATO_DATA_LOG)
    prontas = cand_db.robo_abertas()  # O robô de respostas já escreveu: é só conferir e enviar
    acoes = []
    for c in cand_db.com_resposta_desde(desde):
        calor = temperatura.rotulo(c.get("temperatura"))
        acao = _acao(f"responder:{c['id']}:{c['ultima_resposta']}", RESPONDER, _nome(c),
                     (f"{calor} · " if calor else "") + ("🤖 Resposta pronta · " if c["id"] in prontas else "") + (c["resposta_resumo"] or c["status"]),
                     converter_data(c["ultima_resposta"]), c["id"])
        acao["calor"] = c.get("temperatura") or 0  # As quentes primeiro: é onde a sua energia rende mais
        acoes.append(acao)
    return acoes

def _das_vagas(momento):
    acoes = []
    hoje = momento.date()
    for decisao, tipo in _TIPO_DA_DECISAO.items():
        for v in cand_db.vagas_com_decisao(decisao):
            dias = prazos.dias_restantes(v["prazo"], hoje)
            if v["candidatura_id"] or (dias is not None and dias < 0):
                continue
            vence = dias is not None and dias <= prazos.DIAS_DE_PRAZO_CURTO
            detalhe = prazos.rotulo(v["prazo"], v["urgente"], hoje) if v["prazo"] or v["urgente"] else (v["motivo"] or "")[:90]
            quando = datetime.strptime(v["prazo"], "%Y-%m-%d") if v["prazo"] else None
            acoes.append(_acao(f"vaga:{v['id']}", VENCENDO if vence else tipo, _nome(v), detalhe, quando, vaga_id=v["id"], link=v["link"],
                               tarefa=decisao in (vagas.INSCRICAO_LINK, vagas.PRESENCIAL), prioridade=v["prioridade"] or 0))
    return _sem_transbordar(_feiroes_numa_linha(acoes))

def _feiroes_numa_linha(acoes):
    """Várias vagas da mesma empresa para o mesmo dia são um feirão: você vai uma vez só, então fica uma linha, com os cargos juntos."""
    grupos = {}
    for acao in acoes:
        if acao["tipo"] in (COMPARECER, VENCENDO) and acao["tarefa"] and not acao["link"] and acao["quando"]:
            grupos.setdefault((acao["titulo"].rpartition(" – ")[2], acao["quando"]), []).append(acao)
    for (empresa, _), iguais in grupos.items():
        if len(iguais) > 1:
            primeira = iguais[0]
            cargos = ", ".join(a["titulo"].rpartition(" – ")[0] or a["titulo"] for a in iguais)
            for repetida in iguais[1:]:
                acoes.remove(repetida)
            primeira.update(titulo=f"Feirão: {empresa} ({len(iguais)} vagas)", detalhe=cargos[:120])
    return acoes

def _sem_transbordar(acoes):
    """Só as melhores inscrições ficam na lista, e uma linha avisa quantas estão na página WhatsApp."""
    inscricoes = sorted((a for a in acoes if a["tipo"] == INSCREVER), key=lambda a: -a["prioridade"])
    sobra = {a["chave"] for a in inscricoes[MAX_INSCRICOES:]}
    if not sobra:
        return acoes
    return [a for a in acoes if a["chave"] not in sobra] + [_acao(f"inscricoes:{len(sobra)}", INSCREVER, f"Mais {len(sobra)} vaga(s) para se inscrever",
                                                                  "Veja a página WhatsApp", prioridade=-1, pagina="whatsapp")]

def _dos_followups():
    pendentes = followup.pendentes()
    if not pendentes:
        return []
    return [_acao(f"followups:{max(c['id'] for c in pendentes)}", FOLLOWUP, f"{len(pendentes)} candidatura(s) sem resposta", "Veja a página Candidaturas")]

def _do_processo(momento):
    acoes = []
    for e in processo.etapas_chegando(momento):
        if provas.e_atividade(e["nome"]):
            continue  # As provas e atividades com prazo têm a linha delas ('Fazer a atividade'), que aparece desde o primeiro dia
        acoes.append(_acao(f"etapa:{e['id']}:{e['data_prevista']}", ETAPA, _nome(e), e["nome"], datetime.strptime(e["data_prevista"], "%Y-%m-%d"), e["candidatura_id"], pagina="processo"))
    for p in processo.propostas_vencendo(momento):
        acoes.append(_acao(f"proposta:{p['id']}:{p['responder_ate']}", PROPOSTA, p["empresa"], "A empresa espera a sua resposta", datetime.strptime(p["responder_ate"], "%Y-%m-%d"),
                           p["candidatura_id"], pagina="processo"))
    for e in processo.entrevistas_sem_diario(momento):
        acoes.append(_acao(f"anotar:{e['id']}", ANOTAR, _nome(e), "Anote enquanto lembra: perguntas, salário e o que combinaram", candidatura_id=e["candidatura_id"], pagina="processo"))
    for d in processo.retornos_atrasados(momento):
        acoes.append(_acao(f"cobrar:{d['id']}", COBRAR, _nome(d), f"Prometeram retorno até {d['retorno_ate'][8:10]}/{d['retorno_ate'][5:7]}", candidatura_id=d["candidatura_id"], pagina="responder"))
    ja_tem = {a["candidatura_id"] for a in acoes if a["tipo"] == COBRAR}
    for c, prazo in agenda.promessas_vencidas(momento.date()):  # A promessa lida na resposta do recrutador (e-mail ou WhatsApp)
        if c["id"] not in ja_tem:
            acoes.append(_acao(f"cobrar_msg:{c['id']}:{prazo.isoformat()}", COBRAR, _nome(c), f"Prometeram retorno até {prazo:%d/%m} e não voltaram: mande um acompanhamento curto",
                               candidatura_id=c["id"], pagina="responder"))
    return acoes

def _dos_conflitos(momento):
    acoes = []
    for e in cand_db.entrevistas_desde(momento):  # Entrevista no horário do trabalho (Configurações > Seus dados)
        if e["status"] in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR) and agenda.avisos_de_choque({**e, "id": None}):
            acoes.append(_acao(f"choque_trabalho:{e['id']}:{e['data_hora']}", CONFLITO, _nome(e),
                               f"{e['data_hora'][8:10]}/{e['data_hora'][5:7]} às {e['data_hora'][11:16]} cai no seu horário de trabalho: combine outro horário ou a saída",
                               datetime.strptime(e["data_hora"][:16], "%Y-%m-%d %H:%M"), e["candidatura_id"]))
    for e, outra in agenda.conflitos(momento):
        acoes.append(_acao(f"conflito:{e['id']}:{outra['id']}:{e['data_hora']}:{outra['data_hora']}", CONFLITO, f"{_nome(e)} × {_nome(outra)}",
                           f"{e['data_hora'][8:10]}/{e['data_hora'][5:7]} às {e['data_hora'][11:16]} e às {outra['data_hora'][11:16]}: remarque uma delas",
                           datetime.strptime(e["data_hora"][:16], "%Y-%m-%d %H:%M"), e["candidatura_id"]))
    return acoes

def _das_indicacoes(momento):
    """Vaga ou candidatura de uma empresa onde você conhece alguém: pedir indicação (um pedido por pessoa a cada 30 dias)."""
    acoes = []
    for s in rede.sugestoes(momento):
        contato = s["contato"]
        acao = _acao(f"indicacao:{contato['id']}:{rede.chave_da_empresa(s['empresa'])}", INDICACAO, f"{contato['nome']} ({s['empresa']})",
                     f"{contato['cargo'] + ' lá; ' if contato['cargo'] else ''}vaga de {s['cargo'] or 'vaga'}: peça uma indicação",
                     candidatura_id=s["ref_id"] if s["tipo"] == "candidatura" else None, vaga_id=s["ref_id"] if s["tipo"] == "vaga" else None,
                     pagina="indicacao", registro_id=contato["id"])
        acao.update(empresa=s["empresa"], cargo=s["cargo"], ref_tipo=s["tipo"], ref_id=s["ref_id"])
        acoes.append(acao)
    return acoes

def _das_provas(momento):
    return [_acao(f"etapa:{e['id']}:{e['data_prevista']}", PROVA, _nome(e), f"{e['nome']}: {provas.rotulo_do_prazo(e['data_prevista'], momento.date())}",
                  datetime.strptime(e["data_prevista"], "%Y-%m-%d"), e["candidatura_id"], pagina="processo", prioridade=10) for e in provas.pendentes(momento)]

def _dos_reengajamentos(momento):
    return [_acao(f"reengajar:{c['id']}", REENGAJAR, _nome(c),
                  f"{c['status']} há {silencio.dias_desde(c.get('ultimo_contato_em') or c.get('resposta_em') or c['criado_em'], momento.date())} dias: "
                  "uma mensagem curta lembra do seu interesse", candidatura_id=c["id"], pagina="reengajar")
            for c in silencio.sugestoes_de_reengajamento(momento)]

def _do_silencio(momento):
    semana = momento.strftime("%G-%V")
    return [_acao(f"silencio:{canal}:{semana}", SILENCIO, f"Nenhuma resposta por {canal} em {silencio.DIAS_DO_SILENCIO} dias",
                  f"{envios} envios e nenhuma resposta. {silencio.conselho_do_silencio(canal)}", pagina="silencio")
            for canal, envios in silencio.silencio_por_canal(cand_db.listar(), momento)]

def _das_inscricoes_sem_confirmacao(momento):
    return [_acao(f"comprovante:{c['id']}", CONFERIR_INSCRICAO, _nome(c),
                  f"Não chegou a confirmação da {nome}: entre no site e veja se a inscrição foi até o fim", candidatura_id=c["id"], pagina="comprovante",
                  link=c["destinatario"][len(cand_db.PREFIXO_LINK):])
            for c, nome in inscricoes.sem_confirmacao(cand_db.candidaturas_desde((momento - timedelta(days=inscricoes.DIAS_ATE_DESISTIR)).strftime(FORMATO_DATA_LOG)), momento)]

def dados_que_faltam(cfg=None):
    """[(chave, rótulo)] dos seus dados importantes que estão vazios."""
    cfg = cfg or config_mgr.get_config()
    return [(chave, rotulo) for chave, rotulo in DADOS_QUE_FAZEM_FALTA if not str(cfg.get(chave) or "").strip()]

def _dos_dados_que_faltam():
    cfg = config_mgr.get_config()
    faltam = dados_que_faltam(cfg) if cfg.get("lembrar_seus_dados", True) else []
    if not faltam:
        return []
    nomes = [rotulo for _, rotulo in faltam]
    lista = ", ".join(nomes[:-1]) + f" e {nomes[-1]}" if len(nomes) > 1 else nomes[0]
    return [_acao("preencher_dados:" + "+".join(chave for chave, _ in faltam), PREENCHER_DADOS, "Seus dados para as respostas",
                  f"Falta {lista}: o robô de respostas, o Ctrl+Alt+Shift+D e a distância das vagas usam esses dados", pagina="preencher_dados")]

def _dos_primeiros_passos():
    """Até sair o primeiro currículo: o que falta para o app começar (a chave da IA e o perfil, com o teste do 'Verificar o sistema') e, com
    tudo pronto, o primeiro envio. As boas-vindas só aparecem até o perfil ser salvo; daqui em diante, quem acabou de instalar vê o resto aqui."""
    if not config_mgr.get_config().get("lembrar_primeiros_passos", True) or cand_db.tem_candidatura():
        return []
    import modules.ia_cliente as ia  # Import local, como no diagnóstico
    import modules.profile_manager as profile_mgr
    acoes = []
    if not ia.ia_configurada():
        acoes.append(_acao("primeiros_passos:ia", PRIMEIROS_PASSOS, f"Colocar a chave da IA ({ia.provedor()})",
                           "Sem ela, o app não entende as vagas nem escreve as mensagens. A do Gemini é grátis: crie em aistudio.google.com/apikey e "
                           "cole em Configurações", pagina="config"))
    nome = profile_mgr.get_active_profile_name()
    problemas = "; ".join(diagnostico.problemas_do_perfil(nome, profile_mgr.get_profiles_data().get(nome) or {}))
    if problemas:
        acoes.append(_acao("primeiros_passos:perfil", PRIMEIROS_PASSOS, f"Arrumar o perfil '{nome}'",
                           problemas[0].upper() + problemas[1:] + ". É por ele que o currículo sai", pagina="perfis"))
    if not acoes:
        acoes.append(_acao("primeiros_passos:primeiro_envio", PRIMEIROS_PASSOS, "Mandar o primeiro currículo",
                           "Tudo pronto. Cole o texto ou a imagem de uma vaga em Analisar vaga; as vagas dos sites aparecem na página WhatsApp",
                           pagina="vaga"))
    return acoes

def _dos_dados_vencidos(momento):
    vencidos = validade.vencidos(config_mgr.get_config(), momento)
    if not vencidos:
        return []
    return [_acao(f"dados:{momento:%Y-%m-%d}", CONFIRMAR_DADOS, "Os seus dados para as respostas",
                  ", ".join(f"{rotulo} (há {dias} dias)" for _, rotulo, dias in vencidos) + ": continuam valendo?", pagina="dados")]

def _das_mensagens_de_volta():
    return [_acao(f"retorno:{r['id']}", MENSAGEM_DE_VOLTA, conversa_de_volta.fonte() or "Quem manda as vagas", r["texto"].splitlines()[0][:90],
                  datetime.strptime(r["criado_em"], FORMATO_DATA_LOG), pagina="retorno", registro_id=r["id"]) for r in cand_db.retornos_pendentes()]

def _da_manutencao():
    return [_acao(f"manutencao:{item}", MANUTENCAO, item, detalhe, pagina="manutencao") for item, detalhe in manutencao.problemas_do_boletim()]

def _do_post(momento):
    acoes = []
    post = post_linkedin.rascunho_de_hoje(momento)
    if post:
        detalhe = f"Sai sozinho a partir das {post_automatico.hora()}h: {post['noticia_titulo'][:70]}" if post_automatico.ligado() else post["noticia_titulo"][:100]
        acoes.append(_acao(f"post:{post['id']}", POSTAR, f"Post de hoje: {post['tema'] or 'notícia de TI'}", detalhe, post_id=post["id"]))
    dias = linkedin_api.dias_restantes(momento)
    if post_automatico.ligado() and post_automatico.rota() == post_automatico.API and dias is None:
        acoes.append(_acao(f"conectar:{momento:%Y-%m-%d}", RECONECTAR, "API oficial do LinkedIn", "Sem conectar, o post não sai sozinho", pagina="post"))
    if dias is not None and dias <= linkedin_api.DIAS_PARA_AVISAR:
        detalhe = f"O login da API vence em {dias} dia(s)" if dias >= 0 else "O login da API venceu"
        acoes.append(_acao(f"reconectar:{linkedin_api.validade():%Y-%m-%d}", RECONECTAR, "API oficial do LinkedIn", detalhe, pagina="post"))
    return acoes

def listar(momento=None):
    """As ações pendentes, das mais urgentes para as menos. As marcadas como feitas ou adiadas ficam de fora."""
    momento = momento or datetime.now()
    ocultas = cand_db.acoes_ocultas(momento)
    acoes = [a for a in _das_entrevistas(momento) + _das_respostas(momento) + _das_vagas(momento) + _dos_followups() + _do_processo(momento) + _do_post(momento) + _da_manutencao()
             + _dos_contatos_urgentes(momento) + _dos_vinculos(momento) + _das_incertas(momento) + _das_mensagens_de_volta() + _dos_conflitos(momento) + _das_indicacoes(momento) + _dos_dados_vencidos(momento) + _dos_dados_que_faltam() + _dos_primeiros_passos()
             + _das_provas(momento) + _dos_reengajamentos(momento) + _do_silencio(momento) + _das_inscricoes_sem_confirmacao(momento) if a["chave"] not in ocultas]
    return sorted(acoes, key=lambda a: (ORDEM.index(a["tipo"]), -a.get("calor", 0), a["quando"] or datetime.max, -a["prioridade"]))

# --- Resumo da manhã no celular ---
TIPOS_DO_RESUMO = (RETORNAR, CONFLITO, VENCENDO, ENTREVISTA, CONFIRMAR, PROVA, PROPOSTA, ETAPA, COMO_FOI, VINCULAR, RESPONDER, COBRAR, CONFERIR,
                   CORRIGIR, PREENCHER_DADOS)  # O que pede você; as inscrições pelo link entram só as três melhores
COM_HORARIO = (ENTREVISTA, CONFIRMAR, COMO_FOI, VENCENDO)
MAX_LINHAS_DO_RESUMO = 12
CHAVE_RESUMO_DA_MANHA = "resumo_da_manha_em"

def texto_do_resumo(acoes):
    """O resumo da manhã: o que pede você hoje e as melhores inscrições pelo link. '' se não há nada."""
    importantes = [a for a in acoes if a["tipo"] in TIPOS_DO_RESUMO]
    inscricoes = [a for a in acoes if a["tipo"] == INSCREVER and a.get("vaga_id")][:3]
    linhas = []
    for a in importantes[:MAX_LINHAS_DO_RESUMO]:
        quando = f" ({a['quando']:%d/%m %H:%M})" if a["tipo"] in COM_HORARIO and isinstance(a["quando"], datetime) else ""
        linhas.append(f"• {a['tipo']}: {a['titulo']}{quando}" + (f" — {a['detalhe']}" if a["detalhe"] else ""))
    if len(importantes) > MAX_LINHAS_DO_RESUMO:
        linhas.append(f"• ... e mais {len(importantes) - MAX_LINHAS_DO_RESUMO} em Início > O que fazer hoje")
    if inscricoes:
        linhas += ["", "Melhores vagas para se inscrever pelo link:"] + [f"• {a['titulo']}" + (f" — {a['link']}" if a["link"] else "") for a in inscricoes]
    return "\n".join(linhas).strip()

def talvez_mandar_resumo(momento=None):
    """Uma vez por dia, a partir da hora escolhida (8h): o que fazer hoje vai para o seu celular (o e-mail para você mesmo, ou o Telegram).
    Com o PC desligado de manhã, vai na primeira verificação depois que o app abrir. Retorna True se mandou."""
    momento = momento or datetime.now()
    cfg = config_mgr.get_config()
    if not cfg.get("resumo_da_manha", True) or momento.hour < int(cfg.get("resumo_da_manha_hora", 8) or 0):
        return False
    hoje = momento.strftime("%Y-%m-%d")
    if (cand_db.meta_obter(CHAVE_RESUMO_DA_MANHA) or "")[:10] == hoje:
        return False
    texto = texto_do_resumo(listar(momento))
    if texto and not notificacoes.notificar("☀ O que fazer hoje", texto, chave=f"resumo-da-manha:{hoje}"):
        return False  # Avisos desligados ou no limite da hora: tenta na próxima verificação
    cand_db.meta_salvar(CHAVE_RESUMO_DA_MANHA, momento.strftime(FORMATO_DATA_LOG))
    return bool(texto)

def concluir(acao):
    """Marca como feita. A inscrição pelo link e a entrega pessoal entram no funil, como no botão da página WhatsApp."""
    if acao["tarefa"]:
        vagas.concluir_tarefa(acao["vaga_id"])
    if acao["post_id"]:
        post_linkedin.marcar(acao["post_id"], post_linkedin.PUBLICADO)
    if acao["tipo"] in (ETAPA, PROVA):
        processo.mudar_situacao(int(acao["chave"].split(":")[1]), processo.CONCLUIDA)
    cand_db.marcar_acao(acao["chave"])

def dispensar(acao):
    """Você não vai fazer: a vaga é cancelada e não entra no funil."""
    if acao["vaga_id"]:
        vagas.cancelar_envio(acao["vaga_id"])
    if acao["post_id"]:
        post_linkedin.marcar(acao["post_id"], post_linkedin.DESCARTADO)
    cand_db.marcar_acao(acao["chave"])

def adiar(acao, dias=1, momento=None):
    cand_db.marcar_acao(acao["chave"], (momento or datetime.now()) + timedelta(days=dias))
