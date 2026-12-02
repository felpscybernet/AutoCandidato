"""Por que esta decisão? Para uma vaga recebida, mostra o que o app decidiu na hora e o que decidiria agora, com as regras e as
configurações de hoje, critério por critério (canal, golpe, bloqueio, palavras, nota, modo, limite do dia, horário do WhatsApp, dúvidas).
Só lê: não envia, não muda o funil, não chama a IA (usa a nota guardada) e não vai à internet (a conferência do domínio do e-mail aparece
como foi registrada na hora)."""
from datetime import datetime

import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.filtro_golpe as filtro_golpe
import modules.prazos_vaga as prazos
import modules.whatsapp_seguranca as seguranca

OK, ATENCAO, BARRA = "✔", "⚠", "✖"


def _vaga_da_linha(linha):
    """A vaga como o processamento a vê, a partir da linha guardada no banco."""
    chaves = ("cargo", "empresa", "local", "email", "whatsapp", "link", "endereco", "horario", "texto", "categoria", "assunto_pedido", "prazo", "prazo_texto",
              "urgente", "condicoes", "confianca", "contato_origem")
    return {chave: linha.get(chave) or "" for chave in chaves}

def explicar(vaga_id, momento=None, cfg=None, ignorar_limite=False):
    """{'vaga', 'original': (decisão, motivo), 'agora': (decisão, motivo), 'criterios': [(sinal, critério, resultado)]} ou None. Com
    ignorar_limite, o limite do dia fica de fora da decisão (a simulação da fila conta o limite ela mesma)."""
    import modules.camada_ia as camada_ia  # Imports locais: as vagas usam este módulo só na tela
    import modules.vagas_whatsapp as vagas
    linha = cand_db.obter_vaga_recebida(vaga_id)
    if not linha:
        return None
    cfg = cfg or config_mgr.get_config()
    momento = momento or datetime.now()
    vaga, nota = _vaga_da_linha(linha), linha.get("compatibilidade")
    canal = vagas.canal_da_vaga(vaga)
    criterios = [(OK if canal else BARRA, "Canal", {"email": f"e-mail ({vaga['email']})", "whatsapp": f"WhatsApp ({vaga['whatsapp']})", "link": "link de inscrição",
                                                   "presencial": "entregar pessoalmente"}.get(canal, "sem contato no anúncio"))]
    golpe = filtro_golpe.sinais_de_golpe(vaga["texto"]) if cfg.get("filtro_golpe_ativo", True) else []
    criterios.append((BARRA if golpe else OK, "Golpe", ", ".join(golpe) or "nenhum sinal"))
    bloqueado = canal == "email" and email_mgr.esta_bloqueado(vaga["email"])
    if canal == "email":
        criterios.append((BARRA if bloqueado else OK, "Lista de bloqueio", "o e-mail está bloqueado" if bloqueado else "o e-mail não está bloqueado"))
    passou, motivo_filtro = vagas.filtro_palavras(vaga["texto"])
    criterios.append((OK if passou else BARRA, "Palavras que você pediu para evitar", "nenhuma" if passou else motivo_filtro))
    minimo = categorias.nota_minima(vaga.get("categoria"), cfg)
    if nota is None:
        criterios.append((ATENCAO, "Compatibilidade", f"sem nota guardada (mínimo para {vaga['categoria'] or 'este tipo'}: {minimo})"))
    else:
        criterios.append((OK if nota >= minimo else BARRA, "Compatibilidade", f"{nota}/100 (mínimo para {vaga['categoria'] or 'este tipo'}: {minimo})"))
    modo = cfg.get("whatsapp_modo")
    criterios.append((OK if modo == vagas.MODO_AUTOMATICO else ATENCAO, "Modo de envio", "automático" if modo == vagas.MODO_AUTOMATICO else "confirmação (você revisa antes)"))
    limite, enviadas = cfg.get("limite_envios_automaticos_dia", 20), cand_db.envios_automaticos_hoje()
    criterios.append((OK if not limite or enviadas < limite else ATENCAO, "Limite do dia", f"{enviadas} de {limite} envios automáticos hoje" if limite else "sem limite"))
    espera_whatsapp = seguranca.quando_pode_enviar(momento, cfg) if canal == "whatsapp" else None
    if canal == "whatsapp":
        criterios.append((ATENCAO if espera_whatsapp else OK, "WhatsApp agora", espera_whatsapp[0] if espera_whatsapp else "pode enviar (horário, limites e pausa)"))
    duvidas = [texto for texto in (
        f"instrução para a IA no anúncio (“{camada_ia.ordens_para_a_ia(vaga['texto'])}”)" if camada_ia.ordens_para_a_ia(vaga["texto"]) else "",
        "o contato parece ser de outra vaga da mesma mensagem" if vaga["contato_origem"] == vagas.DE_OUTRA_VAGA else "",
        "a IA não teve certeza da leitura" if vaga["confianca"] == "baixa" else "",
        f"o prazo do anúncio passou ({vaga['prazo_texto']})" if (prazos.dias_restantes(vaga["prazo"], momento.date()) or 0) < 0 else "",
        "o anúncio pede o que você marcou que não tem: " + ", ".join(condicoes_vaga.conflitos(condicoes_vaga.de_json(vaga["condicoes"]), cfg.get("nao_tenho")))
        if condicoes_vaga.conflitos(condicoes_vaga.de_json(vaga["condicoes"]), cfg.get("nao_tenho")) else "",
        f"a nota {nota} ficou perto do mínimo {minimo}" if nota is not None and minimo and minimo <= nota < minimo + vagas.FAIXA_DA_NOTA_DUVIDOSA else "") if texto]
    if linha.get("duvida") and linha["duvida"] not in duvidas:
        duvidas.append(f"{linha['duvida']} (registrado na hora)")
    criterios.append((ATENCAO if duvidas else OK, "Dúvidas", "; ".join(duvidas) or "nenhuma"))
    contexto = {"modo": modo, "nota_minima": minimo, "limite_dia": 0 if ignorar_limite else limite, "enviadas_hoje": enviadas, "bloqueado": bloqueado, "golpe": golpe,
                "enviar_pelo_whatsapp": cfg.get("whatsapp_enviar_pelo_whatsapp", False) and not cfg.get("whatsapp_modo_assistido", False),
                "espera_whatsapp": espera_whatsapp, "espera_contato": None, "filtro": (passou, motivo_filtro), "ja_enviado": ""}
    decisao, motivo = vagas.decidir(vaga, nota, contexto)
    if decisao == vagas._ENVIAR:
        decisao, motivo = (vagas.AGUARDANDO, "duvidosa: espera você conferir") if duvidas and cfg.get("segurar_duvidosas", True) else ("Enviaria agora", "passou em tudo")
    return {"vaga": linha, "original": (linha["decisao"], linha["motivo"]), "agora": (decisao, motivo), "criterios": criterios}

def texto(explicacao):
    if not explicacao:
        return "Vaga não encontrada."
    linhas = [f"Na hora: {explicacao['original'][0]} — {explicacao['original'][1]}",
              f"Com as regras de agora: {explicacao['agora'][0]}" + (f" — {explicacao['agora'][1]}" if explicacao["agora"][1] else ""), "", "CRITÉRIOS"]
    linhas += [f"{sinal} {criterio}: {resultado}" for sinal, criterio, resultado in explicacao["criterios"]]
    linhas += ["", "Só leitura: nada foi enviado nem mudado, e a IA não foi chamada."]
    return "\n".join(linhas)
