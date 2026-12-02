"""Página 'WhatsApp': envio automático das vagas que chegam numa conversa e a lista das vagas recebidas."""
import os
import re
import time
import webbrowser
from datetime import datetime, timedelta
from urllib.parse import urlencode
from tkinter import messagebox, StringVar, BooleanVar, END, TclError

import customtkinter as ctk

from .utils import print_log, executar_em_thread, na_ui, converter_data, formatar_telefone, normalizar_telefone
import modules.analise_curriculo as analise_curriculo
import modules.analise_da_busca as analise
import modules.barra_de_copia as barra_de_copia
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.checklist_envio as checklist
import modules.cofre_documentos as cofre
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.curriculo_por_vaga as curriculo_por_vaga
import modules.email_manager as email_mgr
import modules.laboratorio_gui as laboratorio_gui
import modules.logistica_vaga as logistica
import modules.prazos_vaga as prazos
import modules.profile_manager as profile_mgr
import modules.registro_envios as registro
import modules.revisao_gui as revisao_gui
import modules.ui_tema as tema
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

PERFIL_ATIVO = "(perfil ativo)"
# Reaproveita as cores de status das tabelas: verde = enviada, âmbar = precisa de você, cinza = deixada de lado...
COR_DA_DECISAO = {vagas.ENVIADA: "Oferta", vagas.AGUARDANDO: "Entrevista", vagas.LIMITE: "Entrevista",
                  vagas.VIA_WHATSAPP: "Respondeu", vagas.ENVIANDO_WHATSAPP: "Respondeu", vagas.ERRO: "Recusado", vagas.BLOQUEADA: "Recusado",
                  vagas.INSCRICAO_LINK: "Entrevista", vagas.PRESENCIAL: "Entrevista", vagas.AGENDADA: "Respondeu",
                  vagas.IGNORADA: "Não entregue", vagas.DUPLICADA: "Não entregue", vagas.SEM_CONTATO: "Não entregue",
                  vagas.CANCELADA: "Não entregue", vagas.SUSPEITA: "Recusado"}
INTERVALO_AGENDA_MS = 60_000  # A cada minuto: vagas agendadas cuja hora chegou vão para a fila do WhatsApp
DIAS_DA_LEITURA_ANTIGA = 30  # Data que já vem preenchida em 'Ler mensagens antigas'
PADROES = {"whatsapp_modo": vagas.MODO_CONFIRMAR, "nota_minima_envio_automatico": 50, "limite_envios_automaticos_dia": 20,
           "carta_sob_medida_automatica": True, "whatsapp_iniciar_ao_abrir": False, "whatsapp_minimizar": False,
           "whatsapp_perfil": "", "whatsapp_horas_retroativas": 48, "whatsapp_enviar_pelo_whatsapp": False,
           "limite_envios_whatsapp_dia": 10}

_refs = {}
_ids_na_tabela = {}


def _cfg(chave):
    return config_mgr.get_config().get(chave, PADROES.get(chave, ""))

def _inteiro(texto, padrao):
    try:
        return max(0, int(str(texto).strip()))
    except (TypeError, ValueError):
        return padrao


# --- Montagem da página ---
def criar_pagina(pagina, root, ir_para_pagina=None, ao_alterar_candidaturas=None):
    _refs.update(root=root, ir_para_pagina=ir_para_pagina, ao_alterar_candidaturas=ao_alterar_candidaturas)
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(2, weight=1)

    card = ctk.CTkFrame(pagina, corner_radius=12)
    card.grid(row=0, column=0, sticky="ew")
    for coluna in (1, 3):
        card.grid_columnconfigure(coluna, weight=1)
    topo = ctk.CTkFrame(card, fg_color="transparent")
    topo.grid(row=0, column=0, columnspan=4, sticky="ew", padx=16, pady=(12, 4))
    tema.titulo_secao(topo, "Envio automático das vagas do WhatsApp").pack(side="left")
    _refs["modo"] = StringVar(card, value=_cfg("whatsapp_modo"))
    _refs["botao_automatico"] = ctk.CTkSwitch(topo, text="", variable=_refs["modo"], onvalue=vagas.MODO_AUTOMATICO,
                                              offvalue=vagas.MODO_CONFIRMAR, command=alternar_envio_automatico)
    _refs["botao_automatico"].pack(side="left", padx=(14, 0))
    _refs["status"] = ctk.CTkLabel(topo, text="○ Parado", text_color=tema.cor_par("texto_secundario"))
    _refs["status"].pack(side="right")
    tema.texto_ajuda(card, "O app abre o WhatsApp Web no Chrome, entra sozinho na conversa escolhida e, a cada vaga nova, lê o "
                           "anúncio (inclusive imagens), calcula a compatibilidade com o seu currículo e envia o e-mail com o "
                           "assunto que o anúncio pede, ou o PDF pelo WhatsApp. Se um envio falhar, ele tenta de novo sozinho.",
                     wraplength=900).grid(row=1, column=0, columnspan=4, sticky="ew", padx=16)

    _refs["conversa"] = StringVar(card, value=_cfg("nome_grupo_vagas") if _cfg("nome_grupo_vagas") != wpp.NOME_PADRAO_SEM_CONFIGURAR else "")
    _refs["perfil"] = StringVar(card, value=_cfg("whatsapp_perfil") or PERFIL_ATIVO)
    _refs["nota"] = StringVar(card, value=str(_cfg("nota_minima_envio_automatico")))
    _refs["limite"] = StringVar(card, value=str(_cfg("limite_envios_automaticos_dia")))
    _refs["carta"] = BooleanVar(card, value=bool(_cfg("carta_sob_medida_automatica")))
    _refs["iniciar"] = BooleanVar(card, value=bool(_cfg("whatsapp_iniciar_ao_abrir")))
    _refs["minimizar"] = BooleanVar(card, value=bool(_cfg("whatsapp_minimizar")))
    _refs["pelo_whatsapp"] = BooleanVar(card, value=bool(_cfg("whatsapp_enviar_pelo_whatsapp")))
    _refs["todas"] = BooleanVar(card, value=bool(_cfg("whatsapp_todas_as_conversas")))
    _refs["auto_outras"] = BooleanVar(card, value=bool(_cfg("whatsapp_automatico_outras_conversas")))
    _refs["com_foto"] = StringVar(card, value=_cfg("whatsapp_conversas_com_foto"))

    def rotulo(texto, linha, coluna):
        ctk.CTkLabel(card, text=texto, anchor="w").grid(row=linha, column=coluna, sticky="w", padx=(16, 8), pady=5)

    rotulo("Conversa que envia as vagas", 2, 0)
    ctk.CTkEntry(card, textvariable=_refs["conversa"], placeholder_text="ex.: Rainha").grid(row=2, column=1, sticky="ew", pady=5)
    _refs["texto_automatico"] = ctk.CTkLabel(card, text="", anchor="w", text_color=tema.cor_par("texto_secundario"))
    _refs["texto_automatico"].grid(row=2, column=2, columnspan=2, sticky="w", padx=(16, 16), pady=5)
    rotulo("Enviar como (perfil)", 3, 0)
    _refs["menu_perfil"] = ctk.CTkOptionMenu(card, variable=_refs["perfil"], values=[PERFIL_ATIVO], dynamic_resizing=False)
    _refs["menu_perfil"].grid(row=3, column=1, sticky="ew", pady=5)
    rotulo("Limite de envios por dia", 3, 2)
    ctk.CTkEntry(card, textvariable=_refs["limite"], width=70).grid(row=3, column=3, sticky="w", padx=(0, 16), pady=5)
    rotulo("Nota mínima por tipo de vaga (0 = todas)", 4, 0)
    linha_notas = ctk.CTkFrame(card, fg_color="transparent")
    linha_notas.grid(row=4, column=1, columnspan=3, sticky="w", padx=(0, 16), pady=5)
    for categoria in categorias.CATEGORIAS:
        chave = f"nota_minima_{categorias.CHAVES[categoria]}"
        _refs[chave] = StringVar(card, value=str(_cfg(chave)))
        ctk.CTkLabel(linha_notas, text=categoria).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(linha_notas, textvariable=_refs[chave], width=46).pack(side="left", padx=(0, 14))
    ctk.CTkLabel(linha_notas, text="Sem tipo").pack(side="left", padx=(0, 4))
    ctk.CTkEntry(linha_notas, textvariable=_refs["nota"], width=46).pack(side="left")

    chaves = ctk.CTkFrame(card, fg_color="transparent")
    chaves.grid(row=5, column=0, columnspan=4, sticky="w", padx=16, pady=(4, 0))
    for texto, var in (("Vaga que pede pelo WhatsApp: enviar mensagem + PDF", "pelo_whatsapp"),
                       ("Carta sob medida (IA) em cada envio", "carta"), ("Iniciar ao abrir o app", "iniciar"),
                       ("Minimizar o Chrome depois de conectar", "minimizar")):
        ctk.CTkSwitch(chaves, text=texto, variable=_refs[var], onvalue=True, offvalue=False).pack(side="left", padx=(0, 18))

    # Outras conversas: valem na hora, sem 'Salvar ajustes'
    outras = _refs["outras"] = ctk.CTkFrame(card, fg_color="transparent")
    outras.grid(row=6, column=0, columnspan=4, sticky="ew", padx=16, pady=(8, 0))
    for texto, var in (("Ler todas as conversas", "todas"), ("Vaga de outras conversas: enviar sozinha", "auto_outras")):
        ctk.CTkSwitch(outras, text=texto, variable=_refs[var], onvalue=True, offvalue=False,
                      command=lambda: salvar_ajustes(silencioso=True)).pack(side="left", padx=(0, 18))
    ctk.CTkLabel(outras, text="Ler fotos também de").pack(side="left", padx=(0, 8))
    ctk.CTkEntry(outras, textvariable=_refs["com_foto"], placeholder_text="ex.: Josiel, Grupo de Vagas").pack(side="left", fill="x", expand=True)

    botoes = ctk.CTkFrame(card, fg_color="transparent")
    botoes.grid(row=7, column=0, columnspan=4, sticky="ew", padx=16, pady=12)
    _refs["btn_iniciar"] = ctk.CTkButton(botoes, text="▶  Iniciar monitoramento", width=200, height=36, command=iniciar)
    _refs["btn_iniciar"].pack(side="left")
    ctk.CTkButton(botoes, text="■  Parar", width=100, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: wpp.encerrar_monitoramento_whatsapp_agora()).pack(side="left", padx=8)
    ctk.CTkButton(botoes, text="💾  Salvar ajustes", width=150, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=salvar_ajustes).pack(side="left")
    ctk.CTkButton(botoes, text="📜  Ler mensagens antigas", width=200, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: perguntar_leitura_antiga(root)).pack(side="left", padx=8)
    ctk.CTkButton(botoes, text="🧪  Simular uma mensagem", width=200, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=abrir_simulador).pack(side="right")

    # Proteção da conta: horário, limites e pausas automáticas (com o botão para retomar)
    faixa = ctk.CTkFrame(card, fg_color="transparent")
    faixa.grid(row=8, column=0, columnspan=4, sticky="ew", padx=16, pady=(0, 12))
    _refs["faixa"] = ctk.CTkLabel(faixa, text="", anchor="w", justify="left", wraplength=760)
    _refs["faixa"].pack(side="left", fill="x", expand=True)
    ctk.CTkButton(faixa, text="Alertas", width=80, height=28, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=ver_alertas).pack(side="right")
    _refs["btn_retomar"] = ctk.CTkButton(faixa, text="▶ Retomar envios", width=140, height=28, command=retomar_envios)

    # Vagas recebidas
    barra = ctk.CTkFrame(pagina, fg_color="transparent")
    barra.grid(row=1, column=0, sticky="ew", pady=(12, 4))
    tema.titulo_secao(barra, "Vagas recebidas").pack(side="left")
    _refs["resumo"] = ctk.CTkLabel(barra, text="", text_color=tema.cor_par("texto_secundario"))
    _refs["resumo"].pack(side="right")
    _refs["melhores"] = BooleanVar(barra, value=False)
    _refs["duvidosas"] = BooleanVar(barra, value=False)
    for texto, var in (("Só duvidosas", "duvidosas"), ("Melhores primeiro", "melhores")):
        ctk.CTkSwitch(barra, text=texto, variable=_refs[var], onvalue=True, offvalue=False, command=atualizar).pack(side="right", padx=(0, 16))
    colunas = {"Recebida": 100, "Veio de": 90, "Cargo": 170, "Empresa": 110, "Tipo": 90, "Contato": 170, "Nota": 50, "Prior.": 50, "Prazo": 95,
               "Salário": 100, "Distância": 130, "Certeza": 60, "Decisão": 120, "Motivo": 220}
    frame_tabela, tree = tema.criar_tabela(pagina, colunas, altura=8)
    tree.configure(selectmode="extended")  # Ctrl ou Shift + clique: para aprovar várias de uma vez
    frame_tabela.grid(row=2, column=0, sticky="nsew")
    tree.bind("<Double-1>", lambda e: ver_vaga())
    _refs["tree"] = tree

    acoes = ctk.CTkFrame(pagina, fg_color="transparent")
    acoes.grid(row=3, column=0, sticky="ew", pady=(8, 0))
    ctk.CTkButton(acoes, text="📤  Enviar agora", width=150, command=enviar_agora).pack(side="left")
    ctk.CTkButton(acoes, text="📱  Abrir WhatsApp", width=150, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=abrir_whatsapp_da_vaga).pack(side="left", padx=8)
    ctk.CTkButton(acoes, text="🔎  Ver vaga", width=120, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=ver_vaga).pack(side="left")
    ctk.CTkButton(acoes, text="🚫  Não enviar", width=120, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=cancelar_envio_selecionada).pack(side="left", padx=8)
    ctk.CTkButton(acoes, text="📤  Enviar todas as pendentes", width=210, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=enviar_pendentes).pack(side="right")
    ctk.CTkButton(acoes, text="✅  Aprovar selecionadas", width=180, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=aprovar_selecionadas).pack(side="right", padx=8)

    wpp.set_gui_refs(btn_iniciar_whatsapp=_refs["btn_iniciar"], ao_status=mostrar_status, ao_resultados=ao_receber_resultados,
                     ao_envio=ao_concluir_envio_whatsapp, ao_adiar=ao_adiar_envio, ao_pausar=ao_pausar_envios)
    atualizar()
    if _cfg("whatsapp_iniciar_ao_abrir") and _refs["conversa"].get().strip():
        root.after(4000, lambda: iniciar(silencioso=True))
    root.after(20_000, _ciclo_da_agenda)


# --- Ajustes ---
def salvar_ajustes(silencioso=False):
    """Grava os ajustes da página. Retorna False se algo estiver inválido."""
    conversa = _refs["conversa"].get().strip()
    perfil = _refs["perfil"].get()
    valores = {"nome_grupo_vagas": conversa or wpp.NOME_PADRAO_SEM_CONFIGURAR,
               "whatsapp_modo": _refs["modo"].get() or vagas.MODO_CONFIRMAR,
               "whatsapp_perfil": "" if perfil == PERFIL_ATIVO else perfil,
               "nota_minima_envio_automatico": min(100, _inteiro(_refs["nota"].get(), 50)),
               "limite_envios_automaticos_dia": _inteiro(_refs["limite"].get(), 20),
               "carta_sob_medida_automatica": bool(_refs["carta"].get()),
               "whatsapp_iniciar_ao_abrir": bool(_refs["iniciar"].get()),
               "whatsapp_minimizar": bool(_refs["minimizar"].get()),
               "whatsapp_enviar_pelo_whatsapp": bool(_refs["pelo_whatsapp"].get()),
               "whatsapp_todas_as_conversas": bool(_refs["todas"].get()),
               "whatsapp_automatico_outras_conversas": bool(_refs["auto_outras"].get()),
               "whatsapp_conversas_com_foto": _refs["com_foto"].get().strip()}
    for categoria in categorias.CATEGORIAS:
        chave = f"nota_minima_{categorias.CHAVES[categoria]}"
        valores[chave] = min(100, _inteiro(_refs[chave].get(), _cfg(chave)))
    for chave, valor in valores.items():
        config_mgr.definir_valor(chave, valor)
    for chave in [c for c in valores if c.startswith("nota_minima")] + ["limite_envios_automaticos_dia"]:
        _refs[{"nota_minima_envio_automatico": "nota", "limite_envios_automaticos_dia": "limite"}.get(chave, chave)].set(str(valores[chave]))
    if not silencioso:
        aviso = ("\n\nEnvio automático ligado: as vagas aprovadas serão enviadas sem confirmação." if valores["whatsapp_modo"] == vagas.MODO_AUTOMATICO
                 else "\n\nEnvio automático desligado: as vagas ficarão esperando você clicar em 'Enviar agora'.")
        messagebox.showinfo("WhatsApp", "Ajustes salvos." + aviso)
    return True

def iniciar(silencioso=False):
    if not _refs["conversa"].get().strip():
        if not silencioso:
            messagebox.showwarning("WhatsApp", "Informe o nome da conversa que envia as vagas (como aparece no WhatsApp).")
        return
    salvar_ajustes(silencioso=True)
    wpp.iniciar_monitoramento_whatsapp_gerenciador_agora(silencioso=silencioso)

def data_da_leitura_antiga(texto, hoje=None):
    """'18/10' ou '18/10/2026' -> datetime do começo do dia. Sem o ano, vale o deste ano (ou do anterior, se a data ainda não chegou).
    None se o texto não for uma data que já passou."""
    hoje = hoje or datetime.now()
    achado = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\s*", texto or "")
    if not achado:
        return None
    dia, mes, ano = int(achado[1]), int(achado[2]), int(achado[3]) if achado[3] else hoje.year
    ano += 2000 if ano < 100 else 0
    try:
        data = datetime(ano, mes, dia)
    except ValueError:
        return None
    if not achado[3] and data > hoje:
        data = data.replace(year=ano - 1)
    return data if data <= hoje else None

def perguntar_leitura_antiga(root):
    """Sozinho, o monitor só analisa as últimas horas da conversa. Aqui ele sobe a conversa até o dia escolhido e analisa o que nunca foi analisado."""
    dialogo = tema.criar_dialogo(root, "Ler mensagens antigas", 520, 270)
    tema.texto_ajuda(dialogo, "O app sobe a conversa até esse dia e analisa as vagas que ainda não analisou. As já analisadas ficam de fora. "
                              "Os currículos saem com as regras de sempre: limite por dia, horário e vagas já enviadas.", wraplength=480).pack(fill="x", padx=16, pady=(14, 8))
    linha = ctk.CTkFrame(dialogo, fg_color="transparent")
    linha.pack(fill="x", padx=16)
    ctk.CTkLabel(linha, text="Desde o dia (dd/mm/aaaa):").pack(side="left")
    data = StringVar(master=dialogo, value=(datetime.now() - timedelta(days=DIAS_DA_LEITURA_ANTIGA)).strftime("%d/%m/%Y"))
    ctk.CTkEntry(linha, textvariable=data, width=130).pack(side="left", padx=8)
    aviso = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=480)
    aviso.pack(fill="x", padx=16, pady=8)

    def ler():
        desde = data_da_leitura_antiga(data.get())
        if not desde:
            aviso.configure(text="Escreva uma data que já passou, como 18/10/2026.")
            return
        if not wpp.ler_mensagens_antigas(desde):
            aviso.configure(text="Inicie o monitoramento primeiro: o app lê a conversa pelo WhatsApp Web.")
            return
        dialogo.destroy()
        tema.mostrar_toast(root, "Lendo as mensagens antigas", f"O app sobe a conversa até {desde:%d/%m} e analisa as vagas aos poucos. Acompanhe pelos Logs.", tipo="info")

    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(4, 14))
    ctk.CTkButton(botoes, text="📜 Ler", width=110, height=36, command=ler).pack(side="right")
    ctk.CTkButton(botoes, text="Cancelar", width=100, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="right", padx=8)
    return {"dialogo": dialogo, "data": data, "aviso": aviso, "ler": ler}

def alternar_envio_automatico():
    """O botão vale na hora, sem 'Salvar ajustes'. Ligar também começa a monitorar, se ainda não estiver monitorando."""
    ligado = _refs["modo"].get() == vagas.MODO_AUTOMATICO
    fora_da_agenda = vagas.definir_envio_automatico(ligado)
    atualizar()
    if ligado:
        tema.mostrar_toast(_refs["root"], "⚡ Envio automático ligado", "As vagas novas saem sozinhas, respeitando o horário e os limites.",
                           tipo="sucesso")
        if not wpp.monitoramento_ativo():
            iniciar(silencioso=True)
    else:
        tema.mostrar_toast(_refs["root"], "Envio automático desligado", "As vagas novas esperam você clicar em 'Enviar agora'." + (
            f" {fora_da_agenda} vaga(s) agendada(s) também voltaram a esperar você." if fora_da_agenda else ""), tipo="info")

def _mostrar_envio_automatico():
    """O botão mostra o que vale de verdade (o modo também pode ser trocado em Configurações)."""
    ligado = vagas.envio_automatico_ligado()
    _refs["modo"].set(vagas.MODO_AUTOMATICO if ligado else vagas.MODO_CONFIRMAR)
    _refs["botao_automatico"].configure(text="Ligado" if ligado else "Desligado")
    _refs["texto_automatico"].configure(text="A vaga nova sai sozinha, sem clique." if ligado else
                                        "A vaga nova espera você clicar em 'Enviar agora'.")

def mostrar_status(texto):
    label = _refs.get("status")
    if not label:
        return
    ativo = wpp.monitoramento_ativo() and "parado" not in texto
    try:
        label.configure(text=("● " if ativo else "○ ") + texto[:1].upper() + texto[1:],
                        text_color=tema.cor_par("sucesso" if ativo else "texto_secundario"))
    except TclError:
        pass


# --- Tabela ---
def _viva(widget):
    """O widget ainda existe? (os testes e o fechamento da janela destroem a página)"""
    try:
        return bool(widget) and bool(widget.winfo_exists())
    except TclError:
        return False

def atualizar():
    tree = _refs.get("tree")
    if not _viva(tree):
        return
    nomes = sorted(profile_mgr.get_profiles_data())
    _refs["menu_perfil"].configure(values=[PERFIL_ATIVO] + nomes)
    if _refs["perfil"].get() not in [PERFIL_ATIVO] + nomes:
        _refs["perfil"].set(PERFIL_ATIVO)

    tree.delete(*tree.get_children())
    _ids_na_tabela.clear()
    registros = cand_db.listar_vagas_recebidas()
    if _refs["duvidosas"].get():
        registros = [r for r in registros if r["duvida"]]
    if _refs["melhores"].get():
        registros.sort(key=lambda r: -1 if r["prioridade"] is None else r["prioridade"], reverse=True)
    for r in registros:
        data = converter_data(r["recebida_em"])
        nota = f"{r['compatibilidade']}" if r["compatibilidade"] is not None else "—"
        item = tree.insert("", END, values=(f"{data:%d/%m %H:%M}" if data else r["recebida_em"], r["origem"] or "—", r["cargo"] or "—",
                                            r["empresa"] or "—", r["categoria"] or "—", _contato(r), nota,
                                            "—" if r["prioridade"] is None else r["prioridade"], prazos.rotulo(r["prazo"], r["urgente"]),
                                            condicoes_vaga.de_json(r["condicoes"]).get("salario") or "—", logistica.rotulo(r), r["confianca"] or "—", r["decisao"], r["motivo"]),
                           tags=(COR_DA_DECISAO.get(r["decisao"], "Enviado"),))
        _ids_na_tabela[item] = r["id"]
    enviadas = sum(1 for r in registros if r["decisao"] == vagas.ENVIADA)
    aguardando = sum(1 for r in registros if r["decisao"] in (vagas.AGUARDANDO, vagas.LIMITE))
    agendadas = sum(1 for r in registros if r["decisao"] == vagas.AGENDADA)
    _refs["resumo"].configure(text=f"{len(registros)} vaga(s)   •   {enviadas} enviada(s)   •   {aguardando} esperando você   •   "
                                   + (f"{agendadas} agendada(s)   •   " if agendadas else "") +
                                   f"{cand_db.envios_automaticos_hoje()} envio(s) hoje ({cand_db.envios_whatsapp_hoje()} pelo WhatsApp)")
    atualizar_faixa()

def atualizar_faixa():
    """Mostra a proteção da conta: limites e horário, ou a pausa (com o botão para retomar)."""
    faixa = _refs.get("faixa")
    if not _viva(faixa):
        return
    _mostrar_envio_automatico()
    texto, situacao = seguranca.resumo()
    cor = {"pausado": "erro", "espera": "aviso"}.get(situacao, "texto_secundario")
    faixa.configure(text=texto, text_color=tema.cor_par(cor))
    if situacao == "pausado":
        _refs["btn_retomar"].pack(side="right", padx=8)
    else:
        _refs["btn_retomar"].pack_forget()

def _ciclo_da_agenda():
    """A cada minuto: as vagas agendadas cuja hora chegou vão para a fila do WhatsApp (sem passar dos limites). E, se a janela do Chrome
    do WhatsApp tinha sido fechada, ele abre de novo quando você está longe do PC."""
    root = _refs.get("root")
    try:
        wpp.reabrir_se_der()
    except Exception as e:
        print_log(f"Erro ao abrir o WhatsApp de novo: {e}")
    def _liberar():
        try:
            voltaram = vagas.reagendar_falhas()
            if vagas.liberar_agendadas() or voltaram:
                na_ui(atualizar)
            else:
                na_ui(atualizar_faixa)
        except Exception as e:
            print_log(f"Erro ao conferir a agenda do WhatsApp: {e}")
    executar_em_thread(_liberar)
    try:
        root.after(INTERVALO_AGENDA_MS, _ciclo_da_agenda)
    except (TclError, AttributeError):
        pass  # A janela foi fechada

def retomar_envios():
    pausa = seguranca.pausa_ativa()
    if pausa and not messagebox.askyesno("Retomar envios", f"Os envios pelo WhatsApp foram pausados por: {pausa['motivo']}\n\n"
                                                           "Se o WhatsApp mostrou um aviso de conta restrita, espere a restrição "
                                                           "acabar (veja no celular). Retomar os envios agora?"):
        return
    vagas.retomar_envios()
    atualizar()
    executar_em_thread(lambda: vagas.liberar_agendadas() and na_ui(atualizar))

def ver_alertas():
    """Histórico das pausas: aviso do WhatsApp, envios falhando seguidos e quando você retomou."""
    alertas = cand_db.listar_alertas_whatsapp(30)
    dialogo = tema.criar_dialogo(_refs["root"], "Proteção da conta do WhatsApp — alertas", 700, 480)
    caixa = ctk.CTkTextbox(dialogo, wrap="word")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    linhas = [f"{_data_curta(a['criado_em'])}  {a['tipo']}: {a['motivo']}\n    Pausado até {_data_curta(a['pausa_ate'])}"
              + (f" (retomado por você em {_data_curta(a['retomado_em'])})" if a["retomado_em"] else "") for a in alertas]
    caixa.insert("1.0", "\n\n".join(linhas) if linhas else
                 "Nenhum alerta até agora.\n\nO app pausa os envios pelo WhatsApp sozinho se o WhatsApp Web mostrar um aviso "
                 "de conta restrita ou banida, ou se dois envios seguidos falharem.")
    caixa.configure(state="disabled")
    ctk.CTkButton(dialogo, text="Fechar", width=100, command=dialogo.destroy).pack(pady=(0, 14))
    tema.exibir_modal(dialogo)

def _data_curta(texto):
    data = converter_data(texto)
    return f"{data:%d/%m %H:%M}" if data else (texto or "")

def _contato(vaga):
    if vaga["email"]:
        return vaga["email"]
    if vaga["whatsapp"]:
        return f"WhatsApp {formatar_telefone(vaga['whatsapp'])}"
    if vaga.get("link"):
        return f"Link ({cand_db.dominio_do_link(vaga['link'])})"
    if vaga["decisao"] == vagas.PRESENCIAL or vaga.get("endereco"):
        return "Presencial" + (f": {vaga['endereco']}" if vaga.get("endereco") else "")
    return "—"

def _selecionada():
    selecao = _refs["tree"].selection()
    if not selecao:
        messagebox.showinfo("Vagas recebidas", "Selecione uma vaga na tabela.")
        return None
    return cand_db.obter_vaga_recebida(_ids_na_tabela.get(selecao[0]))

def aprovar_selecionadas():
    """Selecione várias vagas com Ctrl ou Shift: as que têm e-mail ou WhatsApp vão para a agenda de uma vez."""
    selecao = [_ids_na_tabela[item] for item in _refs["tree"].selection() if item in _ids_na_tabela]
    if not selecao:
        messagebox.showinfo("Aprovar", "Selecione as vagas na tabela (Ctrl + clique ou Shift + clique).")
        return
    aprovadas = vagas.aprovar_em_lote(selecao)
    atualizar()
    tema.mostrar_toast(_refs["root"], "✅ Vagas aprovadas", f"{aprovadas} de {len(selecao)} foram para a agenda. Vagas de site você se inscreve pelo link.", tipo="info")

def enviar_agora(vaga=None):
    vaga = vaga or _selecionada()
    if not vaga:
        return
    if vaga["decisao"] == vagas.SUSPEITA and not messagebox.askyesno(
            "Anúncio suspeito", f"{vaga['motivo']}\n\nNunca pague nem passe senha ou código para se candidatar.\n\n"
                                "Conferiu e quer enviar o currículo mesmo assim?"):
        return
    if not vaga["email"]:
        if vaga["whatsapp"] and _cfg("whatsapp_modo_assistido"):
            abrir_whatsapp_da_vaga(vaga)
        elif vaga["whatsapp"] and vagas.mensagem_ja_saiu(vaga):
            enviar_so_o_pdf(vaga)
        elif vaga["whatsapp"]:
            confirmar_envio_pelo_whatsapp(vaga["whatsapp"], vaga["cargo"], vaga["empresa"], vaga["texto"], vaga["origem"], vaga["id"],
                                          vaga["compatibilidade"])
        elif vaga["link"] or vaga["decisao"] == vagas.PRESENCIAL:
            abrir_tarefa(vaga["id"])  # Inscrição pelo link ou entrega pessoal: você faz e marca como feita
        else:
            messagebox.showinfo("Enviar agora", "Esta vaga não tem e-mail, WhatsApp, link nem endereço para se candidatar.")
        return
    anterior = email_mgr.descrever_envio_anterior(vaga["email"])  # A mesma vaga pode ter chegado duas vezes
    if anterior and not messagebox.askyesno("Enviar de novo?", f"Você já enviou o currículo para {vaga['email']} em {anterior}.\n\n"
                                                               "Enviar novamente?"):
        return
    revisar_e_enviar(vaga)

def revisar_e_enviar(vaga, modal=True):
    """O app prepara o e-mail (com a carta sob medida, se estiver ligada) e você revisa e edita o assunto e o texto
    antes de enviar. O currículo do tipo da vaga vai anexado."""
    dialogo = tema.criar_dialogo(_refs["root"], f"Revisar e enviar — {vaga['cargo'] or 'vaga'}", 720, 640)
    ctk.CTkLabel(dialogo, text=f"Para: {vaga['email']}" + (f"   •   {vaga['empresa']}" if vaga["empresa"] else ""), anchor="w",
                 font=tema.fonte(14, True)).pack(fill="x", padx=16, pady=(16, 6))
    ctk.CTkLabel(dialogo, text="Assunto", anchor="w").pack(fill="x", padx=16)
    assunto = StringVar(dialogo, value="")
    ctk.CTkEntry(dialogo, textvariable=assunto).pack(fill="x", padx=16, pady=(0, 8))
    corpo = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    corpo.pack(fill="both", expand=True, padx=16)
    status = ctk.CTkLabel(dialogo, text="Preparando o e-mail... (a carta sob medida da IA pode levar alguns segundos)",
                          text_color=tema.cor_par("texto_secundario"), anchor="w")
    status.pack(fill="x", padx=16, pady=6)
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(0, 14))
    estado = {"modelo_log": "Revisado - WhatsApp"}

    def preencher(texto_assunto, texto_corpo, modelo_log):
        try:
            assunto.set(texto_assunto)
            corpo.delete("1.0", END)
            corpo.insert("1.0", texto_corpo)
            estado["modelo_log"] = modelo_log
            achados = "; ".join(texto for _, texto in vagas.conferir_email_revisado(vaga["id"], texto_assunto, texto_corpo))
            status.configure(text="Confira e edite o que quiser. O currículo vai anexado." + (f"\n⚠ {achados}." if achados else ""))
            botao_enviar.configure(state="normal")
        except TclError:
            pass  # A janela foi fechada antes

    def _preparar():
        try:
            na_ui(preencher, *vagas.preparar_email(vaga["id"]))
        except Exception as e:
            na_ui(lambda: status.configure(text=f"Não foi possível preparar o e-mail: {e}"))

    def enviar():
        texto_assunto, texto_corpo = assunto.get().strip(), corpo.get("1.0", END).strip()
        if not texto_assunto or not texto_corpo:
            messagebox.showwarning("Enviar", "O assunto e o texto não podem ficar vazios.", parent=dialogo)
            return
        problemas = checklist.criticos(vagas.conferir_email_revisado(vaga["id"], texto_assunto, texto_corpo))
        if problemas and not messagebox.askyesno("Conferência antes do envio", "\n".join(f"• {p}" for p in problemas) + "\n\nEnviar mesmo assim?", parent=dialogo):
            return
        botao_enviar.configure(state="disabled")
        status.configure(text="Enviando...")

        def _enviar():
            ok, detalhe = vagas.enviar_email_revisado(vaga["id"], texto_assunto, texto_corpo, estado["modelo_log"], vista=vaga)
            def _concluir():
                atualizar()
                if _refs.get("ao_alterar_candidaturas"):
                    _refs["ao_alterar_candidaturas"]()
                tema.mostrar_toast(_refs["root"], "📤 Currículo enviado" if ok else "Falha no envio", detalhe, tipo="sucesso" if ok else "erro")
                try:
                    if ok:
                        dialogo.destroy()
                    else:
                        status.configure(text=f"Falha: {detalhe}")
                        botao_enviar.configure(state="normal")
                except TclError:
                    pass
            na_ui(_concluir)
        executar_em_thread(_enviar)

    botao_enviar = ctk.CTkButton(botoes, text="📤 Enviar", width=130, height=36, state="disabled", command=enviar)
    botao_enviar.pack(side="right")
    ctk.CTkButton(botoes, text="Cancelar", width=100, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right", padx=8)
    executar_em_thread(_preparar)
    refs = {"dialogo": dialogo, "assunto": assunto, "corpo": corpo, "enviar": enviar, "status": status}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def enviar_pendentes():
    """Envia de uma vez o currículo para as vagas que ficaram para trás (ignoradas, esperando você, limite, erro ou
    que pediam o WhatsApp), sem repetir quem já recebeu. As do WhatsApp entram na agenda: saem no horário de envio,
    sem passar do limite por hora e por dia (proteção da conta)."""
    pendentes = vagas.vagas_pendentes()
    por_email = [v for v in pendentes if v["email"]]
    pelo_whatsapp = [v for v in pendentes if not v["email"]]
    if not por_email and not pelo_whatsapp:
        messagebox.showinfo("Enviar pendentes", "Nenhuma vaga pendente para enviar.")
        return
    resumo = "\n".join(f"• {v['cargo'] or 'Vaga'} — {v['email'] or 'WhatsApp ' + formatar_telefone(v['whatsapp'])}"
                       for v in (por_email + pelo_whatsapp)[:12])
    if len(por_email) + len(pelo_whatsapp) > 12:
        resumo += f"\n• ... e mais {len(por_email) + len(pelo_whatsapp) - 12}"
    regra = (f"\n\nPelo WhatsApp elas entram na agenda e saem {seguranca.descrever_horario()}, no máximo "
             f"{_cfg('limite_envios_whatsapp_hora')} por hora e {_cfg('limite_envios_whatsapp_dia')} por dia.") if pelo_whatsapp else ""
    if not messagebox.askyesno("Enviar pendentes", f"Enviar o currículo para {len(por_email)} vaga(s) por e-mail e "
                                                   f"{len(pelo_whatsapp)} pelo WhatsApp?\n\n{resumo}{regra}"):
        return

    def _enviar():
        enviados, falhas = 0, []
        intervalo = config_mgr.get_config().get("intervalo_entre_envios_seg", 5)
        for vaga in pelo_whatsapp:
            vagas.agendar_vaga(vaga["id"])
        for i, vaga in enumerate(por_email):
            if i:
                time.sleep(intervalo)  # Intervalo entre os e-mails, como no envio em lote
            ok, detalhe = vagas.enviar_vaga_registrada(vaga["id"])
            enviados += ok
            if not ok and detalhe != vagas.JA_SAINDO:  # Outro envio já mandou: não é falha
                falhas.append(f"{vaga['cargo'] or 'Vaga'}: {detalhe}")
        liberadas = vagas.liberar_agendadas() if pelo_whatsapp else 0
        def _concluir():
            atualizar()
            if _refs.get("ao_alterar_candidaturas"):
                _refs["ao_alterar_candidaturas"]()
            texto = f"{len(por_email) - len(falhas)} por e-mail" + (
                f" e {len(pelo_whatsapp)} na agenda do WhatsApp ({liberadas} já na fila)" if pelo_whatsapp else "")
            tema.mostrar_toast(_refs["root"], "📤 Pendentes enviadas" if not falhas else "Algumas vagas falharam",
                               texto + (f". Falhas: {'; '.join(falhas[:3])}" if falhas else "."), tipo="sucesso" if not falhas else "aviso")
        na_ui(_concluir)
    tema.mostrar_toast(_refs["root"], "📤 Enviando as pendentes", "O aviso chega quando terminar: a carta da IA pode levar um minuto por vaga.",
                       tipo="info")  # Sem sinal na tela, dá vontade de clicar de novo
    executar_em_thread(_enviar)

def confirmar_envio_pelo_whatsapp(numero, cargo="", empresa="", texto_vaga="", origem="Envio manual", vaga_id=None, nota=None):
    """Mostra a mensagem e o anexo, pede confirmação e põe o envio na fila do WhatsApp Web (mensagem + currículo)."""
    numero = normalizar_telefone(numero)
    if not numero:
        messagebox.showerror("Enviar pelo WhatsApp", "Número de WhatsApp inválido. Use DDD + número, ex.: (61) 90000-4333.")
        return False
    dados_perfil = vagas._perfil_envio()
    curriculo = dados_perfil.get("curriculo_path") or ""
    if not os.path.exists(curriculo):
        messagebox.showerror("Enviar pelo WhatsApp", f"O currículo do perfil '{dados_perfil.get('_nome_perfil', '')}' não foi encontrado "
                                                     f"('{curriculo or 'nenhum'}'). Escolha o arquivo na página Perfis.")
        return False
    texto = wpp.mensagem_com_curriculo({"nome_vaga": cargo, "nome_empresa": empresa}, dados_perfil)
    anterior = email_mgr.descrever_envio_anterior(cand_db.PREFIXO_WHATSAPP + numero)
    aviso = f"⚠ Você já enviou o currículo para este número em {anterior}.\n\n" if anterior else ""
    pergunta = (f"{aviso}Enviar pelo WhatsApp para {formatar_telefone(numero)}?\n\nMensagem:\n{texto}\n\n"
                f"Anexo: {os.path.basename(curriculo)}\n\nO app abre a conversa no WhatsApp Web (Chrome) e envia sozinho.")
    espera = seguranca.quando_pode_enviar(contar_fila=False)
    if espera:  # Pausa, horário ou limite: você decide se manda agora mesmo assim
        motivo, quando = espera
        resposta = messagebox.askyesnocancel("Enviar pelo WhatsApp", f"{pergunta}\n\n⚠ Agora: {motivo}.\n\nSim: enviar agora mesmo "
                                                                    f"assim.\nNão: agendar para {quando:%d/%m às %H:%M}.\nCancelar: não enviar.")
        if resposta is None:
            return False
        if resposta is False:
            if vaga_id:
                vagas.agendar_vaga(vaga_id, quando, motivo)
                atualizar()
                tema.mostrar_toast(_refs.get("root"), "🗓 Envio agendado", f"Sai sozinho em {quando:%d/%m às %H:%M}.", tipo="info")
            return False
    elif not messagebox.askyesno("Enviar pelo WhatsApp", pergunta):
        return False
    if vaga_id:
        cand_db.atualizar_vaga_recebida(vaga_id, decisao=vagas.ENVIANDO_WHATSAPP, motivo="Na fila: enviando pelo WhatsApp...")
    vaga = {"whatsapp": numero, "cargo": cargo or "", "empresa": empresa or "", "texto": texto_vaga or ""}
    problema = vagas.enviar_pelo_whatsapp(vaga, vaga_id, nota, origem or "Envio manual", dados_perfil, manual=True)
    atualizar()
    if problema:
        messagebox.showwarning("Enviar pelo WhatsApp", problema)
        return False
    tema.mostrar_toast(_refs.get("root"), "📱 Enviando pelo WhatsApp", f"Abrindo a conversa com {formatar_telefone(numero)}...", tipo="info")
    return True

def enviar_so_o_pdf(vaga):
    """Na tentativa anterior a mensagem chegou ao recrutador sem o currículo: manda só o PDF (com uma legenda curta),
    para ele não receber a mesma mensagem duas vezes."""
    numero = formatar_telefone(vaga["whatsapp"])
    resposta = messagebox.askyesnocancel(
        "Enviar pelo WhatsApp", f"Na tentativa anterior, a mensagem para {numero} provavelmente chegou SEM o currículo "
                                f"(falha da versão anterior do app).\n\nSim: mandar só o PDF, com a legenda:\n"
                                f"\"{vagas.MENSAGEM_SO_PDF}\"\nNão: mandar a mensagem completa + PDF de novo.\nCancelar: não enviar.")
    if resposta is None:
        return
    if resposta is False:
        confirmar_envio_pelo_whatsapp(vaga["whatsapp"], vaga["cargo"], vaga["empresa"], vaga["texto"], vaga["origem"], vaga["id"],
                                      vaga["compatibilidade"])
        return
    cand_db.atualizar_vaga_recebida(vaga["id"], decisao=vagas.ENVIANDO_WHATSAPP, motivo="Na fila: enviando só o PDF pelo WhatsApp...",
                                    enviar_depois_de="")
    problema = vagas.enviar_pelo_whatsapp(vaga, vaga["id"], vaga["compatibilidade"], vaga["origem"] or "WhatsApp", manual=True,
                                          texto=vagas.MENSAGEM_SO_PDF)
    atualizar()
    if problema:
        messagebox.showwarning("Enviar pelo WhatsApp", problema)
        return
    tema.mostrar_toast(_refs.get("root"), "📎 Enviando o currículo", f"Só o PDF para {numero}...", tipo="info")

def cancelar_envio_selecionada():
    """Você não quer mais mandar o currículo para a vaga selecionada (agendada, esperando você, ignorada...)."""
    vaga = _selecionada()
    if not vaga:
        return
    if vaga["decisao"] in (vagas.ENVIADA, vagas.ENVIANDO_WHATSAPP, vagas.CANCELADA):
        messagebox.showinfo("Não enviar", f"Esta vaga está como '{vaga['decisao']}': não há envio para cancelar.")
        return
    if messagebox.askyesno("Não enviar", f"Não enviar o currículo para '{vaga['cargo'] or 'esta vaga'}'?\n\n"
                                         "Ela sai das vagas pendentes e da agenda do WhatsApp."):
        vagas.cancelar_envio(vaga["id"])
        atualizar()

def abrir_whatsapp_da_vaga(vaga=None):
    """Alternativa manual: abre a conversa com a mensagem pronta e deixa o currículo copiado (Ctrl+V anexa)."""
    vaga = vaga or _selecionada()
    if not vaga:
        return
    if not vaga["whatsapp"]:
        messagebox.showinfo("Abrir WhatsApp", "Esta vaga não tem número de WhatsApp para contato.")
        return
    dados_perfil = vagas._perfil_envio()
    texto = wpp.mensagem_com_curriculo({"nome_vaga": vaga["cargo"], "nome_empresa": vaga["empresa"], "categoria": vaga["categoria"]}, dados_perfil)
    if wpp.abrir_whatsapp_com_mensagem(vaga["whatsapp"], anexo=dados_perfil.get("curriculo_path"), mensagem=texto):
        instrucao = "A conversa foi aberta com a mensagem pronta e o currículo já está COPIADO:\n\nna conversa, aperte Ctrl+V para anexar o PDF e depois envie."
    else:
        instrucao = "A conversa foi aberta com a mensagem pronta. Anexe o currículo antes de enviar."
    if vaga["decisao"] != vagas.ENVIADA and messagebox.askyesno("Abrir WhatsApp", f"{instrucao}\n\nDepois de enviar, clique em Sim para marcar como enviada."):
        vagas.marcar_enviada_por_voce(vaga["id"])
        atualizar()
        if _refs.get("ao_alterar_candidaturas"):
            _refs["ao_alterar_candidaturas"]()

def abrir_tarefa(vaga_id, modal=True):
    """Vaga sem e-mail nem WhatsApp: abrir o link de inscrição (mostrando o site antes) ou copiar o endereço e o
    horário para ir pessoalmente, e depois marcar como feita (a vaga entra no funil)."""
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    if not vaga:
        return None
    pelo_link = bool(vaga["link"])
    titulo = "Inscrição pelo link" if pelo_link else "Entregar o currículo pessoalmente"
    dialogo = tema.criar_dialogo(_refs["root"], f"{titulo} — {vaga['cargo'] or 'vaga'}", 640, 560)
    cabecalho = f"{vaga['cargo'] or 'Vaga'}" + (f" — {vaga['empresa']}" if vaga["empresa"] else "")
    if pelo_link:
        detalhes = f"Site: {cand_db.dominio_do_link(vaga['link'])}\nLink: {vaga['link']}"
    else:
        detalhes = "\n".join(f"{r}: {vaga[c] or 'não informado no anúncio'}" for r, c in (("Local", "endereco"), ("Quando", "horario")))
    ctk.CTkLabel(dialogo, text=cabecalho, font=tema.fonte(16, True), anchor="w").pack(fill="x", padx=16, pady=(16, 2))
    ctk.CTkLabel(dialogo, text=detalhes, anchor="w", justify="left", wraplength=600).pack(fill="x", padx=16)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", height=200)
    caixa.insert("1.0", vaga["texto"])
    caixa.configure(state="disabled")
    caixa.pack(fill="both", expand=True, padx=16, pady=10)
    aviso = ctk.CTkLabel(dialogo, text="", text_color=tema.cor_par("texto_secundario"), anchor="w")
    aviso.pack(fill="x", padx=16)
    protocolo = ctk.CTkEntry(dialogo, placeholder_text="Protocolo ou número da inscrição, se o site mostrar (opcional)")
    if pelo_link:
        protocolo.pack(fill="x", padx=16, pady=(4, 0))
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(4, 14))

    def copiar(texto, mensagem):
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        aviso.configure(text=mensagem)

    def abrir_link():
        dominio = cand_db.dominio_do_link(vaga["link"])
        if messagebox.askyesno("Abrir link", f"Abrir a página de inscrição em {dominio}?\n\n{vaga['link']}", parent=dialogo):
            webbrowser.open(vaga["link"] if re.match(r"(?i)https?://", vaga["link"]) else "https://" + vaga["link"])
            barra_de_copia.abrir(_refs["root"], vagas._perfil_envio(), apresentacao, vaga=vaga)
            aviso.configure(text="Depois de se inscrever, clique em 'Já fiz'.")

    def concluir():
        ok, detalhe = vagas.concluir_tarefa(vaga_id, comprovante=protocolo.get() if pelo_link else "")
        atualizar()
        if _refs.get("ao_alterar_candidaturas"):
            _refs["ao_alterar_candidaturas"]()
        dialogo.destroy()
        tema.mostrar_toast(_refs.get("root"), "✅ Candidatura registrada" if ok else "Tarefa", detalhe, tipo="sucesso" if ok else "info")

    if pelo_link:
        ctk.CTkButton(botoes, text="🔗 Abrir link", width=130, height=36, command=abrir_link).pack(side="left")
        apresentacao = wpp.mensagem_com_curriculo({"nome_vaga": vaga["cargo"], "nome_empresa": vaga["empresa"]}, vagas._perfil_envio())
        ctk.CTkButton(botoes, text="📋 Copiar apresentação", width=180, height=36, fg_color="transparent", border_width=1,
                      text_color=tema.cor_par("texto"),
                      command=lambda: copiar(apresentacao, "Apresentação copiada: cole no campo de mensagem do formulário.")
                      ).pack(side="left", padx=8)
    else:
        instrucoes = "\n".join(p for p in (cabecalho, vaga["endereco"], vaga["horario"]) if p)
        ctk.CTkButton(botoes, text="📋 Copiar endereço e horário", width=210, height=36,
                      command=lambda: copiar(instrucoes, "Copiado: cole no Maps ou nas suas anotações.")).pack(side="left")
    ctk.CTkButton(botoes, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right")
    ctk.CTkButton(botoes, text="✅ Já fiz", width=100, height=36, fg_color=tema.cor_par("sucesso"),
                  command=concluir).pack(side="right", padx=8)
    refs = {"dialogo": dialogo, "abrir_link": abrir_link, "concluir": concluir, "copiar": copiar, "aviso": aviso, "protocolo": protocolo}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def ver_vaga(vaga=None):
    vaga = vaga or _selecionada()
    if not vaga:
        return
    dialogo = tema.criar_dialogo(_refs["root"], f"Vaga — {vaga['cargo'] or 'sem título'}", 780, 620)
    caixa = ctk.CTkTextbox(dialogo, wrap="word")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    extras = "".join(f"{rotulo}: {vaga[chave]}\n" for rotulo, chave in (
        ("Link de inscrição", "link"), ("Local", "endereco"), ("Horário", "horario"), ("Prazo no anúncio", "prazo_texto"), ("Prioridade", "fatores_prioridade"),
        ("Certeza da leitura", "confianca"), ("Lida por", "leitura"), ("Por que é duvidosa", "duvida")) if vaga[chave])
    extras += "".join(f"{linha}\n" for linha in _avisos_da_vaga(vaga))
    caixa.insert("1.0", f"Decisão: {vaga['decisao']} — {vaga['motivo']}\nTipo da vaga: {vaga['categoria'] or 'não identificado'}\n"
                        f"Contato: {_contato(vaga)}\n{extras}"
                        f"Assunto pedido: {vaga['assunto_pedido'] or '—'}\nCompatibilidade: {vaga['compatibilidade'] if vaga['compatibilidade'] is not None else '—'}\n"
                        f"\nO que está escrito no anúncio\n{condicoes_vaga.texto(condicoes_vaga.de_json(vaga['condicoes']))}\n"
                        f"\nO anúncio cita e o seu currículo não: {', '.join(vagas.termos_que_faltam(vaga)) or 'nada da lista de habilidades'}\n"
                        f"\n{'-' * 60}\n\n{vaga['texto']}")
    caixa.configure(state="disabled")
    escolha = StringVar(dialogo, value=vaga["curriculo_escolhido"] or categorias.CURRICULO_AUTOMATICO)
    linha_curriculo = ctk.CTkFrame(dialogo, fg_color="transparent")
    linha_curriculo.pack(pady=(0, 6))
    ctk.CTkLabel(linha_curriculo, text="Currículo desta vaga:").pack(side="left", padx=(0, 6))
    ctk.CTkOptionMenu(linha_curriculo, variable=escolha, values=[categorias.CURRICULO_AUTOMATICO, categorias.CURRICULO_RAPIDO, categorias.CURRICULO_COMPLETO], width=130,
                      command=lambda valor: cand_db.atualizar_vaga_recebida(vaga["id"], curriculo_escolhido="" if valor == categorias.CURRICULO_AUTOMATICO else valor)).pack(side="left", padx=(0, 8))
    ctk.CTkButton(linha_curriculo, text="🧪 Testar o currículo", width=160, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: testar_curriculo(vaga)).pack(side="left", padx=(0, 8))
    ctk.CTkButton(linha_curriculo, text="🔬 Laboratório", width=120, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: laboratorio_gui.abrir_vaga(_refs["root"], vaga)).pack(side="left", padx=(0, 8))
    if vagas.vaga_parecida_registrada(vaga):
        ctk.CTkButton(linha_curriculo, text="🔍 Comparar com a parecida", width=190, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: (dialogo.destroy(), revisao_gui.abrir_parecidas(_refs["root"], vaga, atualizar))).pack(side="left")
    linha_textos = ctk.CTkFrame(dialogo, fg_color="transparent")
    linha_textos.pack(pady=(0, 6))
    ctk.CTkButton(linha_textos, text="🎙 Roteiro de áudio", width=170, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: revisao_gui.abrir_roteiro_de_audio(_refs["root"], vaga)).pack(side="left", padx=(0, 8))
    ctk.CTkButton(linha_textos, text="💼 Nota do LinkedIn", width=170, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: revisao_gui.abrir_nota_do_linkedin(_refs["root"], vaga)).pack(side="left")
    ctk.CTkButton(linha_textos, text="🧩 Projetos para esta vaga", width=190, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: revisao_gui.abrir_projetos_da_vaga(_refs["root"], vaga)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(linha_textos, text="🔎 Por que esta decisão?", width=180, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: laboratorio_gui.abrir_por_que(_refs["root"], vaga["id"])).pack(side="left", padx=(8, 0))
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(pady=(0, 14))
    ctk.CTkButton(botoes, text="📄 Ver currículo para esta vaga", width=220, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: ver_curriculo_da_vaga(vaga)).pack(side="left", padx=(0, 8))
    destino, origem = vaga["endereco"] or vaga["local"], config_mgr.get_config().get("minha_regiao")
    if destino and origem:
        rota = "https://www.google.com/maps/dir/?api=1&" + urlencode({"origin": origem, "destination": destino, "travelmode": "transit"})
        ctk.CTkButton(botoes, text="🗺 Ver trajeto", width=120, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: webbrowser.open(rota)).pack(side="left", padx=(0, 8))
    if vaga["anuncio_imagem"] and hasattr(os, "startfile"):
        ctk.CTkButton(botoes, text="🖼 Ver o anúncio original", width=190, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: os.startfile(registro.caminho(vaga["anuncio_imagem"]))).pack(side="left", padx=(0, 8))
    if vaga["decisao"] in vagas.DECISOES_PENDENTES and not vaga["candidatura_id"]:  # Aberta de O que fazer hoje: envia daqui mesmo
        ctk.CTkButton(botoes, text="📤 Enviar agora", width=140, command=lambda: (dialogo.destroy(), enviar_agora(vaga))).pack(side="left", padx=(0, 8))
    ctk.CTkButton(botoes, text="Fechar", width=100, command=dialogo.destroy).pack(side="left")
    tema.exibir_modal(dialogo)

def _avisos_da_vaga(vaga):
    """O que vale saber antes de se candidatar. Nada aqui tira a vaga da fila."""
    distancia = logistica.estimar(vaga)
    import modules.verificacao_empresa as verificacao_empresa  # Import local: só os avisos usam
    empresa = "; ".join(verificacao_empresa.verificar(vaga, consultar_online=False)["linhas"])  # Só o que já foi consultado: abrir a vaga não vai à internet
    return [linha for linha in (f"De onde veio o contato: {vaga['contato_origem']}" if vaga.get("contato_origem") else "", analise.chance_de_resposta(vaga),
                                f"Empresa: {empresa}" if empresa else "",
                                f"Deslocamento: {distancia['rotulo']}, estimativa por região" if distancia else "", analise.aviso_de_vaga_fantasma(vaga),
                                "Parece agência de RH: o app manda no máximo uma vaga por dia para o mesmo contato." if analise.parece_agencia(vaga) else "",
                                cofre.texto_das_sugestoes(vaga["texto"])) if linha]

def testar_curriculo(vaga):
    """Lê o PDF do jeito que um sistema de recrutamento leria e mostra o que achou."""
    dados_perfil = vagas._perfil_da_vaga(vagas._perfil_envio(), vaga)
    achados = analise_curriculo.analisar(dados_perfil.get("curriculo_path"), vagas.termos_que_faltam(vaga))
    dialogo = tema.criar_dialogo(_refs["root"], "Teste do currículo", 680, 420)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.insert("1.0", analise_curriculo.texto(achados))
    caixa.configure(state="disabled")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    ctk.CTkButton(dialogo, text="Fechar", width=90, command=dialogo.destroy).pack(pady=(0, 12))
    return achados

def ver_curriculo_da_vaga(vaga):
    """Gera o PDF adaptado e abre para você conferir. O currículo original não muda."""
    dados_perfil = vagas._perfil_da_vaga(vagas._perfil_envio(), vaga)
    caminho = curriculo_por_vaga.gerar_pdf(dados_perfil, vaga, vagas._texto_curriculo(dados_perfil))
    if not caminho:
        messagebox.showinfo("Currículo para a vaga", "Não reconheci as seções do seu currículo, então vale o original.")
    elif hasattr(os, "startfile"):
        os.startfile(caminho)


# --- Resultados do monitoramento ---
def ao_receber_resultados(resultados):
    """Chamado (na thread da GUI) depois que uma mensagem foi processada."""
    atualizar()
    if _refs.get("ao_alterar_candidaturas"):
        _refs["ao_alterar_candidaturas"]()
    root = _refs.get("root")
    ver = (lambda: _refs["ir_para_pagina"]("whatsapp")) if _refs.get("ir_para_pagina") else None
    for r in resultados:
        cargo = r.get("cargo") or "Vaga"
        if r["decisao"] == vagas.ENVIADA:
            tema.mostrar_toast(root, "📤 Currículo enviado sozinho", f"{cargo} — {r.get('email')}", tipo="sucesso", acao=ver, texto_acao="Ver")
        elif r["decisao"] in (vagas.AGUARDANDO, vagas.LIMITE):
            tema.mostrar_toast(root, "🔔 Vaga esperando você", f"{cargo}: {r['motivo']}", tipo="aviso", acao=ver, texto_acao="Ver")
        elif r["decisao"] == vagas.VIA_WHATSAPP:
            numero = r.get("whatsapp")
            enviar = lambda r=r: confirmar_envio_pelo_whatsapp(r["whatsapp"], r.get("cargo"), r.get("empresa"), r.get("texto"),
                                                                r.get("origem"), r.get("id"), r.get("compatibilidade"))
            tema.mostrar_toast(root, "📱 Vaga pede o currículo pelo WhatsApp", f"{cargo}: {formatar_telefone(numero)}", tipo="info",
                               acao=enviar, texto_acao="Enviar")
        elif r["decisao"] == vagas.ERRO:
            tema.mostrar_toast(root, "Falha no envio automático", f"{cargo}: {r['motivo']}", tipo="erro", acao=ver, texto_acao="Ver")
        elif r["decisao"] == vagas.SUSPEITA:
            tema.mostrar_toast(root, "⚠ Anúncio suspeito: currículo não enviado", f"{cargo}: {r['motivo']}", tipo="aviso", acao=ver,
                               texto_acao="Ver", duracao_ms=20000)
        elif r["decisao"] == vagas.AGENDADA:
            tema.mostrar_toast(root, "🗓 Vaga agendada para o WhatsApp", f"{cargo}: {r['motivo']}", tipo="info", acao=ver,
                               texto_acao="Ver")
        elif r["decisao"] in (vagas.INSCRICAO_LINK, vagas.PRESENCIAL) and r.get("id"):
            titulo = "🔗 Vaga com inscrição pelo link" if r["decisao"] == vagas.INSCRICAO_LINK else "📍 Vaga para entregar o currículo"
            tema.mostrar_toast(root, titulo, f"{cargo}: {r['motivo']}", tipo="aviso", acao=lambda i=r["id"]: abrir_tarefa(i),
                               texto_acao="Abrir", duracao_ms=20000)

def ao_adiar_envio(envio, motivo, quando):
    """Chamado (na thread da GUI) quando um envio da fila não pôde sair agora e voltou para a agenda."""
    atualizar()

def ao_pausar_envios(tipo, motivo, ate):
    """Chamado (na thread da GUI) quando a proteção da conta pausa os envios pelo WhatsApp."""
    atualizar()
    ver = (lambda: _refs["ir_para_pagina"]("whatsapp")) if _refs.get("ir_para_pagina") else None
    tema.mostrar_toast(_refs.get("root"), "⛔ Envios pelo WhatsApp pausados",
                       f"{tipo}: {motivo}\nAs vagas ficam agendadas e saem sozinhas depois de {ate:%d/%m às %H:%M}.",
                       tipo="erro", acao=ver, texto_acao="Ver", duracao_ms=60000)

def ao_concluir_envio_whatsapp(envio, ok, detalhe):
    """Chamado (na thread da GUI) quando um envio pelo WhatsApp Web termina."""
    atualizar()
    if _refs.get("ao_alterar_candidaturas"):
        _refs["ao_alterar_candidaturas"]()
    titulo = "📤 Currículo enviado pelo WhatsApp" if ok else "Falha no envio pelo WhatsApp"
    tema.mostrar_toast(_refs.get("root"), titulo, f"{envio.descricao or 'Vaga'} — {detalhe}", tipo="sucesso" if ok else "erro")


# --- Simulador ---
def abrir_simulador():
    """Cola uma mensagem (ou várias, copiadas do WhatsApp) e mostra o que o app faria com cada vaga."""
    dialogo = tema.criar_dialogo(_refs["root"], "Simular mensagem do WhatsApp", 760, 640)
    tema.texto_ajuda(dialogo, "Cole aqui uma mensagem com vagas (pode colar várias copiadas do WhatsApp). 'Simular' só mostra a decisão; "
                              "'Processar de verdade' faz o mesmo que o monitoramento faria (e pode enviar e-mails no modo Automático).",
                     wraplength=700).pack(fill="x", padx=16, pady=(16, 6))
    entrada = ctk.CTkTextbox(dialogo, height=220, wrap="word")
    entrada.pack(fill="both", expand=True, padx=16)
    saida = ctk.CTkTextbox(dialogo, height=180, wrap="word", state="disabled")
    saida.pack(fill="both", expand=True, padx=16, pady=8)
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(0, 14))

    def escrever(texto):
        try:
            saida.configure(state="normal")
            saida.delete("1.0", END)
            saida.insert("1.0", texto)
            saida.configure(state="disabled")
        except TclError:
            pass

    def processar(simular):
        texto = entrada.get("1.0", END).strip()
        if not texto:
            return
        if not simular:
            salvar_ajustes(silencioso=True)
            if _cfg("whatsapp_modo") == vagas.MODO_AUTOMATICO and not messagebox.askyesno(
                    "Processar de verdade", "O modo é AUTOMÁTICO: as vagas aprovadas terão o currículo enviado de verdade. Continuar?",
                    parent=dialogo):
                return
        escrever("Analisando... (com IA isso pode levar alguns segundos)")

        def _worker():
            linhas = []
            for mensagem in vagas.separar_mensagens_coladas(texto) or [texto]:
                for r in vagas.processar_mensagem(mensagem, origem="Simulação" if simular else "Colado manualmente", simular=simular):
                    contato = _contato({"decisao": r["decisao"], **r})
                    nota = r.get("compatibilidade")
                    linhas.append(f"• {r.get('cargo') or 'Vaga'} [{r.get('categoria') or 'tipo não identificado'}] ({contato}) — "
                                  f"nota {nota if nota is not None else '—'}\n    {r['decisao']}: {r['motivo']}")
            def _mostrar():
                escrever("\n".join(linhas) if linhas else "Nenhuma vaga de emprego encontrada nesse texto.")
                if not simular:
                    atualizar()
                    if _refs.get("ao_alterar_candidaturas"):
                        _refs["ao_alterar_candidaturas"]()
            na_ui(_mostrar)
        executar_em_thread(_worker)

    ctk.CTkButton(botoes, text="🧪  Simular (não envia)", width=190, command=lambda: processar(True)).pack(side="left")
    ctk.CTkButton(botoes, text="Processar de verdade", width=170, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: processar(False)).pack(side="left", padx=8)
    ctk.CTkButton(botoes, text="Fechar", width=100, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right")
    tema.exibir_modal(dialogo)
