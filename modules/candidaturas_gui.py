"""Página 'Candidaturas': indicadores, funil, follow-ups, entrevistas e linha do tempo de cada candidatura."""
import os
import tkinter as tk
import webbrowser
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, StringVar, BooleanVar, END, TclError
from urllib.parse import urlencode

import customtkinter as ctk

from .utils import print_log, executar_em_thread, na_ui, msg_info, converter_data
import modules.agenda as agenda
import modules.automacoes as automacoes
import modules.conversa_de_volta as conversa_de_volta
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.entrevistas as entrevistas
import modules.followup as followup
import modules.pacote_entrevista as pacote_entrevista
import modules.processo_gui as processo_gui
import modules.registro_envios as registro
import modules.relatorios as relatorios
import modules.notificacoes as notificacoes
import modules.respostas_rapidas as respostas
import modules.revisao_gui as revisao_gui
import modules.robo_respostas as robo
import modules.melhor_horario as melhor_horario
import modules.silencio as silencio
import modules.temperatura as temperatura
import modules.ui_tema as tema
import modules.whatsapp_automation as wpp

FILTRO_TODAS = "Todas"
FILTRO_QUENTES = "🔥 Quentes"  # Respostas que pedem entrevista, documento ou disponibilidade, ou perguntam de você
TEXTO_BOTAO_VERIFICAR = "🔄 Verificar respostas"
ETAPAS_FUNIL = [("entregues", "Enviadas", cand_db.ENVIADO), ("responderam", "Responderam", cand_db.RESPONDEU),
                ("entrevistas", "Entrevistas", cand_db.ENTREVISTA), ("ofertas", "Ofertas", cand_db.OFERTA),
                ("recusas", "Recusadas", cand_db.RECUSADO), ("nao_entregues", "Não entregues", cand_db.NAO_ENTREGUE),
                ("sem_retorno", "Sem retorno", cand_db.SEM_RETORNO)]
TIPOS_EVENTO = {"envio": "📤", "followup": "📨", "resposta": "📬", "status": "🔁", "nao_entregue": "⚠",
                "resposta_automatica": "🤖", "nota": "📝", "entrevista": "📅"}
DIAS_DA_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
COR_BARRA = ("#2563EB", "#3B82F6")  # Um tom só nos gráficos (contraste conferido com o fundo dos cartões nos dois modos)
FONTE_GRAFICO = ("Segoe UI", 10)
MODALIDADES = ("Presencial", "Online", "Telefone")

_refs = {}
_ids_na_tabela = {}  # item da tabela -> id da candidatura


def _data_br(texto, com_hora=False):
    data = converter_data(texto)
    if not data:
        return texto or ""
    return data.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")

def criar_pagina(pagina, root, ao_atualizar_badge=None, ir_para_pagina=None):
    """Monta a página do funil de candidaturas."""
    _refs.update(root=root, ao_atualizar_badge=ao_atualizar_badge, ir_para_pagina=ir_para_pagina)
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(3, weight=1)

    # Indicadores
    kpis = ctk.CTkFrame(pagina, fg_color="transparent")
    kpis.grid(row=0, column=0, sticky="ew")
    definicoes = [("total", "Candidaturas"), ("taxa_resposta", "Taxa de resposta"), ("entrevistas", "Entrevistas"),
                  ("ofertas", "Ofertas"), ("followups", "Follow-ups pendentes")]
    _refs["kpis"] = {}
    for i, (chave, titulo) in enumerate(definicoes):
        kpis.grid_columnconfigure(i, weight=1, uniform="kpi")
        card, valor, sub = tema.criar_card_kpi(kpis, titulo)
        card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
        _refs["kpis"][chave] = (valor, sub)

    # Funil + ações
    funil = ctk.CTkFrame(pagina, corner_radius=12)
    funil.grid(row=1, column=0, sticky="ew", pady=10)
    funil.grid_columnconfigure(1, weight=1)
    cabecalho = ctk.CTkFrame(funil, fg_color="transparent")
    cabecalho.grid(row=0, column=0, columnspan=6, sticky="ew", padx=14, pady=(10, 4))
    tema.titulo_secao(cabecalho, "Funil de candidaturas").pack(side="left")
    _refs["btn_followups"] = ctk.CTkButton(cabecalho, text="📨 Follow-ups (0)", width=150, command=abrir_followups)
    _refs["btn_followups"].pack(side="right")
    _refs["btn_verificar"] = ctk.CTkButton(cabecalho, text=TEXTO_BOTAO_VERIFICAR, width=170, fg_color="transparent",
                                           border_width=1, text_color=tema.cor_par("texto"), command=verificar_agora)
    _refs["btn_verificar"].pack(side="right", padx=8)
    ctk.CTkButton(cabecalho, text="📈 Resumo da semana", width=160, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=abrir_resumo).pack(side="right")
    ctk.CTkButton(cabecalho, text="⚖ Comparar propostas", width=170, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: processo_gui.abrir_comparacao(root)).pack(side="right", padx=(0, 8))
    ctk.CTkButton(cabecalho, text="📊 Desempenho", width=130, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=abrir_desempenho).pack(side="right", padx=8)

    _refs["barras"] = {}
    funil.grid_columnconfigure(4, weight=1)
    for indice, (chave, rotulo, status) in enumerate(ETAPAS_FUNIL):
        linha, coluna = 1 + indice % 4, (indice // 4) * 3  # Duas colunas de quatro etapas
        ctk.CTkLabel(funil, text=rotulo, width=105, anchor="w").grid(row=linha, column=coluna, sticky="w", padx=(14, 6), pady=2)
        barra = ctk.CTkProgressBar(funil, height=12, progress_color=tema.cor_par(status))
        barra.set(0)
        barra.grid(row=linha, column=coluna + 1, sticky="ew", pady=2)
        valor = ctk.CTkLabel(funil, text="0", width=80, anchor="e")
        valor.grid(row=linha, column=coluna + 2, sticky="e", padx=(6, 14), pady=2)
        _refs["barras"][chave] = (barra, valor)
    ctk.CTkFrame(funil, height=8, fg_color="transparent").grid(row=5, column=0)
    # Próximas entrevistas (some quando não há nenhuma marcada)
    _refs["linha_entrevistas"] = linha = ctk.CTkFrame(funil, fg_color="transparent")
    linha.grid(row=6, column=0, columnspan=6, sticky="ew", padx=14, pady=(0, 10))
    _refs["texto_entrevistas"] = ctk.CTkLabel(linha, text="", anchor="w", justify="left", font=tema.fonte(13, True))
    _refs["texto_entrevistas"].pack(side="left", fill="x", expand=True)
    _refs["btn_entrevista"] = ctk.CTkButton(linha, text="📅 Abrir", width=90, height=28, command=abrir_proxima_entrevista)
    _refs["btn_entrevista"].pack(side="right")
    root.after(5000, _verificar_lembretes)

    # Filtros
    filtros = ctk.CTkFrame(pagina, fg_color="transparent")
    filtros.grid(row=2, column=0, sticky="ew", pady=(0, 6))
    _refs["filtro"] = ctk.CTkSegmentedButton(filtros, values=[FILTRO_TODAS, FILTRO_QUENTES] + cand_db.STATUS, command=lambda _valor: atualizar())
    _refs["filtro"].set(FILTRO_TODAS)
    _refs["filtro"].pack(side="left")
    _refs["busca"] = ctk.CTkEntry(filtros, placeholder_text="🔎 Buscar empresa, vaga ou e-mail...")
    _refs["busca"].pack(side="left", fill="x", expand=True, padx=(10, 0))
    _refs["busca"].bind("<KeyRelease>", lambda e: atualizar())

    # Tabela
    colunas = {"Data": 90, "Empresa": 140, "Vaga": 170, "E-mail": 200, "Status": 100, "Compat.": 70, "Follow-ups": 85, "Última resposta": 230}
    frame_tabela, tree = tema.criar_tabela(pagina, colunas, altura=10)
    frame_tabela.grid(row=3, column=0, sticky="nsew")
    tree.bind("<Double-1>", lambda e: abrir_detalhes_selecionada())
    _refs["tree"] = tree

    rodape = ctk.CTkFrame(pagina, fg_color="transparent")
    rodape.grid(row=4, column=0, sticky="ew", pady=(8, 0))
    _refs["menu_status"] = ctk.CTkOptionMenu(rodape, values=cand_db.STATUS, width=170, dynamic_resizing=False,
                                              variable=StringVar(master=rodape, value="Alterar status..."), command=marcar_status_selecionada)
    _refs["menu_status"].pack(side="left")
    ctk.CTkButton(rodape, text="Detalhes", width=100, command=abrir_detalhes_selecionada).pack(side="left", padx=8)
    ctk.CTkButton(rodape, text="Excluir", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("erro"),
                  border_color=tema.cor_par("erro"), command=excluir_selecionada).pack(side="right")
    ctk.CTkButton(rodape, text="💾 Cópia de segurança", width=160, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=fazer_backup_agora).pack(side="right", padx=8)
    ctk.CTkButton(rodape, text="📊 Exportar planilha", width=150, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=exportar_planilha).pack(side="right")
    tema.texto_ajuda(rodape, "Dois cliques numa candidatura: linha do tempo e edição.", wraplength=260).pack(side="left", padx=12)

def candidaturas_do_filtro(filtro, busca=""):
    """As candidaturas da tabela: todas, as quentes (ainda abertas) ou as de um status."""
    lista = cand_db.listar(None if filtro in (FILTRO_TODAS, FILTRO_QUENTES) else filtro, busca)
    if filtro == FILTRO_QUENTES:
        lista = [c for c in lista if (c.get("temperatura") or 0) >= 4 and c["status"] in cand_db.STATUS_ABERTOS]
    return lista

def atualizar():
    """Recarrega os indicadores, o funil e a tabela."""
    tree = _refs.get("tree")
    if not tree:
        return
    resumo = cand_db.resumo_funil()
    pendentes = followup.pendentes()

    kpis = _refs["kpis"]
    kpis["total"][0].configure(text=str(resumo["total"]))
    kpis["total"][1].configure(text=f"{resumo['aguardando']} aguardando resposta")
    kpis["taxa_resposta"][0].configure(text=f"{resumo['taxa_resposta']:.0f}%")
    kpis["taxa_resposta"][1].configure(text=f"{resumo['responderam']} de {resumo['entregues']} responderam")
    kpis["entrevistas"][0].configure(text=str(resumo["entrevistas"]))
    kpis["entrevistas"][1].configure(text=f"{resumo['taxa_entrevista']:.0f}% das enviadas")
    kpis["ofertas"][0].configure(text=str(resumo["ofertas"]))
    kpis["ofertas"][1].configure(text=f"{resumo['recusas']} recusa(s)")
    kpis["followups"][0].configure(text=str(len(pendentes)))
    kpis["followups"][1].configure(text="prontos para enviar" if pendentes else "nenhum pendente")

    for chave, (barra, valor) in _refs["barras"].items():
        quantidade = resumo[chave]
        base = resumo["total"] if chave in ("entregues", "nao_entregues") else resumo["entregues"]
        barra.set(1.0 if chave == "entregues" and quantidade else (quantidade / base if base else 0))
        valor.configure(text=str(quantidade) if chave == "entregues" or not base else f"{quantidade}  ·  {round(100 * quantidade / base)}%")

    filtro = _refs["filtro"].get()
    tree.delete(*tree.get_children())
    _ids_na_tabela.clear()
    for c in candidaturas_do_filtro(filtro, _refs["busca"].get()):
        compat = f"{c['compatibilidade']}%" if c["compatibilidade"] is not None else "—"
        resposta = (f"🔥 {c['resposta_resumo']}" if (c.get("temperatura") or 0) >= 4 else c["resposta_resumo"]) if c["resposta_resumo"] else ""
        item = tree.insert("", END, values=(_data_br(c["criado_em"]), c["empresa"] or "—", c["vaga"] or "—",
                                            cand_db.descrever_destinatario(c["destinatario"]),
                                            c["status"], compat, c["followups_enviados"], resposta), tags=(c["status"],))
        _ids_na_tabela[item] = c["id"]

    _refs["btn_followups"].configure(text=f"📨 Follow-ups ({len(pendentes)})")
    if _refs.get("ao_atualizar_badge"):
        _refs["ao_atualizar_badge"](len(pendentes))
    _atualizar_proximas_entrevistas()

def _descrever_entrevista(e, com_empresa=True):
    data = datetime.strptime(e["data_hora"], "%Y-%m-%d %H:%M")
    quando = f"{DIAS_DA_SEMANA[data.weekday()]} {data:%d/%m} às {data:%H:%M}"
    empresa = (e.get("empresa") or e.get("vaga") or cand_db.descrever_destinatario(e.get("destinatario"))) if com_empresa else ""
    detalhes = " · ".join(p for p in (e.get("modalidade"), e.get("local")) if p)
    confirmar = " (a confirmar)" if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else ""
    choque = " ⚠" if agenda.avisos_de_choque(e) else ""
    return f"{quando}{confirmar}{choque}" + (f" — {empresa}" if empresa else "") + (f" ({detalhes})" if detalhes else "")

def _atualizar_proximas_entrevistas():
    linha = _refs.get("linha_entrevistas")
    if not linha:
        return
    proximas = cand_db.proximas_entrevistas(limite=3)
    _refs["proxima_entrevista"] = proximas[0] if proximas else None
    if not proximas:
        linha.grid_remove()
        return
    linha.grid()
    _refs["texto_entrevistas"].configure(text="📅 Próximas entrevistas:  " + "   •   ".join(_descrever_entrevista(e) for e in proximas))

def abrir_proxima_entrevista():
    proxima = _refs.get("proxima_entrevista")
    if proxima:
        abrir_entrevista(proxima["candidatura_id"])

def _verificar_lembretes():
    """A cada minuto: avisa na tela sobre as entrevistas das próximas horas (uma vez por entrevista)."""
    root = _refs.get("root")
    try:
        horas = max(1, int(config_mgr.get_config().get("lembrete_entrevista_horas", 2) or 2))
        for e in cand_db.entrevistas_para_lembrar(datetime.now(), horas):
            cand_db.marcar_lembrete_enviado(e["id"])
            tema.mostrar_toast(root, "⏰ Entrevista chegando", _descrever_entrevista(e), tipo="aviso", duracao_ms=60000,
                               acao=lambda c=e["candidatura_id"]: abrir_entrevista(c), texto_acao="Ver")
            notificacoes.notificar("⏰ Entrevista chegando", _descrever_entrevista(e), chave=f"lembrete:{e['id']}")
        agenda.avisar_entrevistas_de_hoje()  # Às 7h do dia: o resumo e o rascunho de confirmação
    except Exception as erro:
        print_log(f"Não foi possível verificar os lembretes de entrevista: {erro}")
    if root:
        try:
            root.after(60000, _verificar_lembretes)
        except TclError:
            pass  # A janela foi fechada

def _id_selecionado():
    selecao = _refs["tree"].selection()
    if not selecao:
        messagebox.showinfo("Candidaturas", "Selecione uma candidatura na tabela.")
        return None
    return _ids_na_tabela.get(selecao[0])

def marcar_status_selecionada(novo_status):
    _refs["menu_status"].set("Alterar status...")
    candidatura_id = _id_selecionado()
    if candidatura_id and cand_db.alterar_status(candidatura_id, novo_status):
        print_log(f"Candidatura #{candidatura_id} marcada como '{novo_status}'.")
        atualizar()

def excluir_selecionada():
    candidatura_id = _id_selecionado()
    if candidatura_id and messagebox.askyesno("Excluir", "Excluir esta candidatura do funil?\n(O histórico de envios não é alterado.)"):
        cand_db.excluir(candidatura_id)
        atualizar()

def abrir_detalhes_selecionada():
    candidatura_id = _id_selecionado()
    if candidatura_id:
        abrir_detalhes(candidatura_id)


# --- Detalhes da candidatura ---
def abrir_detalhes(candidatura_id):
    c = cand_db.obter(candidatura_id)
    if not c:
        return
    destino = cand_db.descrever_destinatario(c["destinatario"])
    por_email = cand_db.canal_por_email(c["destinatario"])
    dialogo = tema.criar_dialogo(_refs["root"], f"Candidatura — {c['empresa'] or destino}", 780, 700)
    dialogo.grid_columnconfigure(0, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)
    conteudo = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
    conteudo.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 0))
    conteudo.grid_columnconfigure(1, weight=1)

    topo = ctk.CTkFrame(conteudo, fg_color="transparent")
    topo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=(8, 10))
    ctk.CTkLabel(topo, text=c["empresa"] or destino, font=tema.fonte(18, True)).pack(side="left")
    tema.criar_badge(topo, c["status"], c["status"]).pack(side="left", padx=10)
    if c["status"] in (cand_db.RESPONDEU, cand_db.ENTREVISTA, cand_db.OFERTA):
        ctk.CTkButton(topo, text="💬 Responder", width=120, height=32, command=lambda: entrevista_e_fechar(abrir_respostas)).pack(side="right")
    ctk.CTkButton(topo, text="📎 O que foi enviado", width=160, height=32, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: entrevista_e_fechar(abrir_registro)).pack(side="right", padx=(0, 8))
    ctk.CTkButton(topo, text="🧭 Processo seletivo", width=160, height=32, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: entrevista_e_fechar(lambda i: processo_gui.abrir(_refs["root"], i))).pack(side="right", padx=(0, 8))

    empresa_var, vaga_var = StringVar(dialogo, value=c["empresa"]), StringVar(dialogo, value=c["vaga"])
    contato_var = StringVar(dialogo, value=c["contato_whatsapp"])
    motivo_var = StringVar(dialogo, value=c["motivo_recusa"])
    status_var = StringVar(dialogo, value=c["status"])
    sem_followup_var = BooleanVar(dialogo, value=bool(c["followup_desativado"]))
    compat = f"{c['compatibilidade']}/100" if c["compatibilidade"] is not None else "não calculada"
    marcadas = [e for e in cand_db.entrevistas_da_candidatura(candidatura_id)
                if e["status"] in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR)]
    entrevista = _descrever_entrevista(marcadas[0], com_empresa=False) if marcadas else "nenhuma marcada"
    na_empresa = cand_db.candidaturas_da_empresa(c["empresa"], excluir_id=candidatura_id)
    historico = ("; ".join(f"{_data_br(o['criado_em'])} {o['vaga'] or 'vaga'} ({o['status']})" for o in na_empresa[:4])
                 + (f" e mais {len(na_empresa) - 4}" if len(na_empresa) > 4 else "")) if na_empresa else "primeira candidatura nesta empresa"
    linhas = [("Empresa", ctk.CTkEntry(conteudo, textvariable=empresa_var)),
              ("Vaga", ctk.CTkEntry(conteudo, textvariable=vaga_var)),
              ("Status", ctk.CTkOptionMenu(conteudo, variable=status_var, values=cand_db.STATUS, width=180)),
              ("Tipo da vaga", ctk.CTkLabel(conteudo, text=c["categoria"] or "não identificado", anchor="w")),
              ("Entrevista", ctk.CTkLabel(conteudo, text=entrevista, anchor="w")),
              ("Na mesma empresa", ctk.CTkLabel(conteudo, text=historico, anchor="w", justify="left", wraplength=560)),
              ("Contato", ctk.CTkLabel(conteudo, text=destino + (f"  •  {melhor_horario.texto(c['destinatario'])}" if melhor_horario.texto(c["destinatario"]) else ""), anchor="w")),
              ("Resposta", ctk.CTkLabel(conteudo, text=temperatura.rotulo(c.get("temperatura")) or "sem resposta ainda", anchor="w")),
              ("Enviado em", ctk.CTkLabel(conteudo, text=f"{_data_br(c['criado_em'], True)}  •  perfil: {c['perfil'] or '—'}  •  origem: {c['origem'] or '—'}", anchor="w")),
              ("Compatibilidade", ctk.CTkLabel(conteudo, text=compat, anchor="w")),
              ("Follow-ups", ctk.CTkSwitch(conteudo, text=f"{c['followups_enviados']} enviado(s) — não fazer follow-up", variable=sem_followup_var,
                                           onvalue=True, offvalue=False))]
    if c["status"] == cand_db.RECUSADO:  # O app sugere pelo texto da resposta, e você corrige aqui
        linhas.insert(3, ("Motivo da recusa", ctk.CTkEntry(conteudo, textvariable=motivo_var)))
    if c["destinatario"].startswith(cand_db.PREFIXO_WHATSAPP):  # Quem está salvo nos seus contatos aparece com este nome, não com o número
        linhas.insert(7, ("Nome no WhatsApp", ctk.CTkEntry(conteudo, textvariable=contato_var)))
    for i, (rotulo, widget) in enumerate(linhas, start=1):
        ctk.CTkLabel(conteudo, text=rotulo, font=tema.fonte(13, True), anchor="w").grid(row=i, column=0, sticky="w", padx=10, pady=4)
        widget.grid(row=i, column=1, sticky="w" if isinstance(widget, (ctk.CTkOptionMenu, ctk.CTkSwitch)) else "ew", padx=10, pady=4)

    proxima = len(linhas) + 1
    ctk.CTkLabel(conteudo, text="Notas", font=tema.fonte(13, True), anchor="w").grid(row=proxima, column=0, sticky="nw", padx=10, pady=4)
    notas = ctk.CTkTextbox(conteudo, height=80, wrap="word")
    notas.insert("1.0", c["notas"])
    notas.grid(row=proxima, column=1, sticky="ew", padx=10, pady=4)

    ctk.CTkLabel(conteudo, text="Linha do tempo", font=tema.fonte(13, True), anchor="w").grid(row=proxima + 1, column=0, sticky="nw", padx=10, pady=4)
    linha_tempo = ctk.CTkTextbox(conteudo, height=150, wrap="word")
    for evento in reversed(cand_db.eventos(candidatura_id)):
        linha_tempo.insert(END, f"{_data_br(evento['data'], True)}   {TIPOS_EVENTO.get(evento['tipo'], '•')}  {evento['descricao']}\n")
    linha_tempo.configure(state="disabled")
    linha_tempo.grid(row=proxima + 1, column=1, sticky="ew", padx=10, pady=4)

    if c["texto_vaga"]:
        ctk.CTkLabel(conteudo, text="Texto da vaga", font=tema.fonte(13, True), anchor="w").grid(row=proxima + 2, column=0, sticky="nw", padx=10, pady=4)
        texto_vaga = ctk.CTkTextbox(conteudo, height=140, wrap="word")
        texto_vaga.insert("1.0", c["texto_vaga"])
        texto_vaga.configure(state="disabled")
        texto_vaga.grid(row=proxima + 2, column=1, sticky="ew", padx=10, pady=4)

    def salvar():
        cand_db.atualizar(candidatura_id, empresa=empresa_var.get().strip(), vaga=vaga_var.get().strip(), contato_whatsapp=contato_var.get().strip(),
                          notas=notas.get("1.0", END).strip(), followup_desativado=int(sem_followup_var.get()), motivo_recusa=motivo_var.get().strip())
        cand_db.alterar_status(candidatura_id, status_var.get())
        atualizar()
        dialogo.destroy()

    def enviar_followup_agora():
        if not messagebox.askyesno("Follow-up", f"Enviar agora um follow-up para {c['destinatario']}?", parent=dialogo):
            return
        dialogo.destroy()
        def _enviar():
            ok, detalhe = followup.enviar_followup(cand_db.obter(candidatura_id))
            msg_info("Follow-up", "Follow-up enviado!" if ok else f"Falha ao enviar o follow-up:\n{detalhe}")
            na_ui(atualizar)
        executar_em_thread(_enviar)

    def bloquear():
        if email_mgr.bloquear_email(c["destinatario"]):
            messagebox.showinfo("Bloqueado", f"{c['destinatario']} não receberá mais currículos.", parent=dialogo)

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.grid(row=1, column=0, sticky="ew", padx=16, pady=12)
    ctk.CTkButton(barra, text="💾 Salvar", width=120, height=36, command=salvar).pack(side="right")
    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right", padx=8)
    def entrevista_e_fechar(abrir):
        dialogo.destroy()
        abrir(candidatura_id)

    def followup_pelo_whatsapp():
        if not messagebox.askyesno("Follow-up pelo WhatsApp", f"Mandar agora uma mensagem de follow-up para {destino}?\n\n"
                                   f"{followup.mensagem_followup_whatsapp(c, email_mgr._dados_perfil_ativo())}", parent=dialogo):
            return
        dialogo.destroy()
        followup.enviar_followup_whatsapp(c, manual=True)
        tema.mostrar_toast(_refs["root"], "💬 Follow-up na fila do WhatsApp", destino, tipo="info")

    if por_email:  # O follow-up é por e-mail
        ctk.CTkButton(barra, text="📨 Follow-up", width=120, height=36, fg_color="transparent", border_width=1,
                      text_color=tema.cor_par("texto"), command=enviar_followup_agora).pack(side="left")
    elif c["destinatario"].startswith(cand_db.PREFIXO_WHATSAPP):
        ctk.CTkButton(barra, text="💬 Follow-up", width=120, height=36, fg_color="transparent", border_width=1,
                      text_color=tema.cor_par("texto"), command=followup_pelo_whatsapp).pack(side="left")
    ctk.CTkButton(barra, text="📅 Entrevista", width=120, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: entrevista_e_fechar(abrir_entrevista)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="🎯 Preparar entrevista", width=170, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: entrevista_e_fechar(abrir_preparacao)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="🎤 Treinar", width=100, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: entrevista_e_fechar(abrir_treino)).pack(side="left", padx=(8, 0))
    if c["status"] == cand_db.NAO_ENTREGUE:
        ctk.CTkButton(barra, text="⛔ Bloquear e-mail", width=150, height=36, fg_color="transparent", border_width=1,
                      text_color=tema.cor_par("erro"), border_color=tema.cor_par("erro"), command=bloquear).pack(side="left", padx=8)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    tema.exibir_modal(dialogo)


# --- Registro do que foi enviado ---
def _abrir_arquivo(caminho):
    if os.path.isfile(caminho) and hasattr(os, "startfile"):
        os.startfile(caminho)

def abrir_registro(candidatura_id, modal=True):
    """O que saiu nesta candidatura, como estava na hora: a mensagem, o currículo e o anúncio."""
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    nome = c["empresa"] or c["vaga"] or cand_db.descrever_destinatario(c["destinatario"])
    dialogo = tema.criar_dialogo(_refs["root"], f"O que foi enviado — {nome}", 720, 620)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.insert("1.0", registro.descrever(c))
    caixa.configure(state="disabled")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(0, 14))
    envios = cand_db.envios_da_candidatura(candidatura_id)
    ultimo = envios[-1] if envios else {}
    if ultimo.get("curriculo"):
        ctk.CTkButton(botoes, text="📄 Abrir o currículo enviado", width=210, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: _abrir_arquivo(registro.caminho(ultimo["curriculo"]))).pack(side="left", padx=(0, 8))
    if ultimo.get("anuncio_imagem"):
        ctk.CTkButton(botoes, text="🖼 Ver o anúncio original", width=190, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: _abrir_arquivo(registro.caminho(ultimo["anuncio_imagem"]))).pack(side="left")
    ctk.CTkButton(botoes, text="Fechar", width=90, height=36, command=dialogo.destroy).pack(side="right")
    refs = {"dialogo": dialogo, "caixa": caixa, "botoes": botoes}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


# --- Respostas ao recrutador ---
ROTULO_REENGAJAMENTO = "Reengajamento (continuo com interesse)"

def abrir_respostas(candidatura_id, agradecer=False, modal=True, reengajar=False):
    """Respostas para o recrutador: a que o robô (IA) escreveu, quando há, e as dos seus modelos. Você escolhe, edita e manda pelo app,
    pelo WhatsApp Web ou pelo Gmail. Daqui, nada sai sem o seu clique. Com reengajar=True, a mensagem curta de quem ficou sem retorno."""
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    dados_perfil = email_mgr._dados_perfil_ativo()
    sugestao = None if agradecer or reengajar else robo.sugestao_aberta(candidatura_id)
    # A última mensagem que o robô leu (mesmo já respondida) diz o nome de quem escreveu e o que pediram, como o currículo impresso
    ultima = (cand_db.robo_da_candidatura(candidatura_id) or [None])[-1] if not (agradecer or reengajar) else None
    if reengajar:
        opcoes = {ROTULO_REENGAJAMENTO: silencio.texto_de_reengajamento(c, (dados_perfil or {}).get("seu_primeiro_nome") or "")}
    else:
        opcoes = dict([(respostas.AGRADECIMENTO, respostas.preencher(respostas.AGRADECIMENTO, c, dados_perfil))] if agradecer
                      else respostas.sugerir(c["resposta_resumo"], c, dados_perfil, texto_da_ia=(ultima or {}).get("resposta") or "",
                                             recebida=(ultima or {}).get("mensagem") or ""))
    if sugestao and sugestao["resposta"]:  # A do robô vem primeiro; num convite de entrevista, logo depois de 'Confirmar presença' ou de 'Remarcar'
        primeiras = (respostas.CONFIRMAR_PRESENCA, respostas.REMARCAR)
        opcoes = {**{k: v for k, v in opcoes.items() if k in primeiras}, robo.ROTULO_DA_IA: sugestao["resposta"], **opcoes}
    entrevista = None if agradecer or reengajar else respostas.entrevista_a_responder(c)
    if not any(opcoes.values()):
        messagebox.showinfo("Responder", "Os modelos de resposta foram apagados. Crie um em Modelos de e-mail.")
        return None
    nome = c["empresa"] or c["vaga"] or cand_db.descrever_destinatario(c["destinatario"])
    pelo_whatsapp, por_email = c["destinatario"].startswith(cand_db.PREFIXO_WHATSAPP), cand_db.canal_por_email(c["destinatario"])
    dialogo = tema.criar_dialogo(_refs["root"], f"Responder — {nome}", 760, 560)
    cabecalho = c["resposta_resumo"] or "Escolha uma resposta e ajuste o texto."
    if entrevista:
        cabecalho += f"\n📅 Entrevista {respostas.quando(respostas.momento_da(entrevista))} ({entrevista['status'].lower()})"
    if sugestao:
        cabecalho += f"\n🤖 {sugestao['motivo']}" + (f"\nFalta você: {sugestao['precisa_de_voce']}" if sugestao["precisa_de_voce"] else "")
    ctk.CTkLabel(dialogo, text=cabecalho, anchor="w", justify="left", wraplength=720, font=tema.fonte(13, True)).pack(fill="x", padx=16, pady=(16, 6))
    escolha = StringVar(dialogo, value=next(iter(opcoes)))
    # Os botões entram antes da caixa de texto: com pouca altura, quem encolhe é a caixa
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=12)
    aviso = ctk.CTkLabel(dialogo, text="", text_color=tema.cor_par("aviso"), anchor="w", justify="left", wraplength=720)
    aviso.pack(side="bottom", fill="x", padx=16, pady=(4, 0))
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))

    def mostrar(*_):
        texto = opcoes[escolha.get()]
        caixa.delete("1.0", END)
        caixa.insert("1.0", texto)
        faltam = email_mgr.placeholders_restantes(texto)
        aviso.configure(text=f"Falta preencher: {', '.join(faltam)}. Edite aqui. Os seus dados ficam em Configurações > Vagas." if faltam else "")

    def texto_final():
        return caixa.get("1.0", END).strip()

    def copiar():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto_final())
        tema.mostrar_toast(_refs["root"], "📋 Resposta copiada", "Cole na conversa com o recrutador.", tipo="info")

    def abrir_conversa():
        wpp.abrir_whatsapp_com_mensagem(c["destinatario"][len(cand_db.PREFIXO_WHATSAPP):], mensagem=texto_final())

    def abrir_email():
        campos = {"to": c["destinatario"], "su": f"Re: {c['assunto']}" if c["assunto"] else "", "body": texto_final()}
        webbrowser.open("https://mail.google.com/mail/?view=cm&fs=1&" + urlencode(campos))

    def enviado(ok, detalhe):
        if ok:
            tema.mostrar_toast(_refs["root"], "📤 Resposta enviada" if por_email else "📤 Resposta na fila do WhatsApp", f"{nome}: {detalhe}", tipo="sucesso")
            try:
                dialogo.destroy()
            except TclError:
                pass
            return
        try:
            botao_app.configure(state="normal")
            messagebox.showerror("Responder", f"A resposta não foi enviada: {detalhe}", parent=dialogo)
        except TclError:  # A janela foi fechada durante o envio
            messagebox.showerror("Responder", f"A resposta para {nome} não foi enviada: {detalhe}")

    def enviar_pelo_app():
        texto = texto_final()
        faltam = email_mgr.placeholders_restantes(texto)
        if not texto or faltam:
            messagebox.showwarning("Responder", f"Preencha a resposta antes de enviar{': falta ' + ', '.join(faltam) if faltam else ''}.", parent=dialogo)
            return
        if not messagebox.askyesno("Responder", f"Enviar esta resposta para {nome} pelo {'WhatsApp' if pelo_whatsapp else 'e-mail'}?", parent=dialogo):
            return
        botao_app.configure(state="disabled")

        def trabalhar():
            ok, detalhe = robo.enviar_pelo_app(candidatura_id, texto, resposta_id=sugestao["id"] if sugestao else None)
            if ok and reengajar:
                silencio.marcar_reengajado(candidatura_id)  # Uma vez por candidatura
            if ok and entrevista and entrevista["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and respostas.confirmou_presenca(texto):
                cand_db.alterar_status_entrevista(entrevista["id"], cand_db.ENTREVISTA_AGENDADA)  # Você confirmou: a entrevista fica marcada
            elif ok and entrevista and respostas.recusou(texto):
                cand_db.alterar_status_entrevista(entrevista["id"], cand_db.ENTREVISTA_CANCELADA)  # Você recusou: os lembretes dela param
            na_ui(enviado, ok, detalhe)
        executar_em_thread(trabalhar)

    def descartar_sugestao():
        robo.descartar(sugestao["id"])
        tema.mostrar_toast(_refs["root"], "🤖 Resposta do robô descartada", f"{nome}: ela não aparece mais aqui.", tipo="info")
        dialogo.destroy()

    linha_escolha = ctk.CTkFrame(dialogo, fg_color="transparent")
    linha_escolha.pack(fill="x", padx=16, pady=(0, 6))
    ctk.CTkButton(linha_escolha, text="🎙 Roteiro de áudio", width=160, height=30, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: revisao_gui.abrir_roteiro_de_audio(_refs["root"], c, dados_perfil)).pack(side="right", anchor="n")
    lista_de_opcoes = ctk.CTkFrame(linha_escolha, fg_color="transparent")  # Todas as respostas à vista: um clique troca o texto da caixa
    lista_de_opcoes.pack(side="left", fill="x", expand=True)
    for indice, rotulo in enumerate(opcoes):
        ctk.CTkRadioButton(lista_de_opcoes, text=rotulo, variable=escolha, value=rotulo, command=mostrar).grid(
            row=indice // 2, column=indice % 2, sticky="w", padx=(0, 18), pady=3)
    caixa.pack(fill="both", expand=True, padx=16)
    secundario = dict(height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))
    ctk.CTkButton(barra, text="Fechar", width=90, command=dialogo.destroy, **secundario).pack(side="right")
    botao_app = ctk.CTkButton(barra, text="📤 Enviar pelo app", width=160, height=36, command=enviar_pelo_app)
    if pelo_whatsapp or por_email:
        botao_app.pack(side="right", padx=8)
    if pelo_whatsapp:
        ctk.CTkButton(barra, text="💬 Abrir no WhatsApp", width=170, command=abrir_conversa, **secundario).pack(side="right")
    elif por_email:
        ctk.CTkButton(barra, text="✉ Abrir no Gmail", width=150, command=abrir_email, **secundario).pack(side="right")
    ctk.CTkButton(barra, text="📋 Copiar", width=100, command=copiar, **secundario).pack(side="left")
    if sugestao:
        ctk.CTkButton(barra, text="🗑 Descartar a do robô", width=170, command=descartar_sugestao, **secundario).pack(side="left", padx=8)
    mostrar()
    refs = {"dialogo": dialogo, "caixa": caixa, "aviso": aviso, "escolha": escolha, "mostrar": mostrar, "copiar": copiar,
            "abrir_conversa": abrir_conversa, "abrir_email": abrir_email, "enviar_pelo_app": enviar_pelo_app, "botao_app": botao_app,
            "sugestao": sugestao, "descartar_sugestao": descartar_sugestao, "opcoes": opcoes, "entrevista": entrevista}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


# --- Entrevistas ---
def ler_data_hora(texto_data, texto_hora):
    """'31/10/2026' (ou '31/10', 'amanhã', 'quinta') e '14:30' (ou '14h', '14') -> datetime; None se faltar algo."""
    dia, _ = entrevistas.sugerir_data(texto_data)
    _, hora = entrevistas.sugerir_data(f"às {texto_hora.strip()}")
    return datetime.combine(dia, hora) if dia and hora else None

def abrir_entrevista(candidatura_id, modal=True):
    """Marca, confirma ou altera a entrevista da candidatura (data, hora, modalidade, local e observações)."""
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    existente = next((e for e in cand_db.entrevistas_da_candidatura(candidatura_id)
                      if e["status"] in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR)), None)
    nome = c["empresa"] or c["vaga"] or cand_db.descrever_destinatario(c["destinatario"])
    dialogo = tema.criar_dialogo(_refs["root"], f"Entrevista — {nome}", 560, 520)
    dialogo.grid_columnconfigure(1, weight=1)
    data_atual = datetime.strptime(existente["data_hora"], "%Y-%m-%d %H:%M") if existente else None
    # A que já passou não vem preenchida nem pede confirmação: em 03/12/2026 a 'A confirmar' de 26/11 abria no lugar da nova, de 04/12
    passou = bool(data_atual and data_atual < datetime.now())
    atual = None if passou else existente
    campos = {"data": StringVar(dialogo, value=f"{data_atual:%d/%m/%Y}" if atual else ""),
              "hora": StringVar(dialogo, value=f"{data_atual:%H:%M}" if atual else ""),
              "modalidade": StringVar(dialogo, value=atual["modalidade"] if atual else MODALIDADES[0]),
              "local": StringVar(dialogo, value=atual["local"] if atual else "")}
    aviso = (f"A entrevista de {data_atual:%d/%m às %H:%M} já passou: marque Já fiz ou Cancelada, lá embaixo. Se marcaram outra, "
             "preencha a data e a hora da nova e salve." if passou else
             "Sugerida a partir da resposta do recrutador: confira e salve para confirmar."
             if existente and existente["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else
             "Você recebe um aviso na tela antes da entrevista (Configurações > Tipos de vaga).")
    aviso += "".join(f"\n{a}" for a in (agenda.avisos_de_choque(atual) if atual else []))
    tema.texto_ajuda(dialogo, f"{c['vaga'] or 'Vaga'}" + (f" — {c['empresa']}" if c["empresa"] else "") + f"\n{aviso}",
                     wraplength=500).grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 8))
    for linha, (rotulo, chave, dica) in enumerate((("Data", "data", "ex.: 31/10/2026"), ("Hora", "hora", "ex.: 14:30"),
                                                   ("Local ou link", "local", "Endereço ou link da reunião")), start=1):
        ctk.CTkLabel(dialogo, text=rotulo, anchor="w").grid(row=linha, column=0, sticky="w", padx=(16, 8), pady=5)
        ctk.CTkEntry(dialogo, textvariable=campos[chave], placeholder_text=dica).grid(row=linha, column=1, sticky="ew", padx=(0, 16), pady=5)
    ctk.CTkLabel(dialogo, text="Modalidade", anchor="w").grid(row=4, column=0, sticky="w", padx=(16, 8), pady=5)
    ctk.CTkSegmentedButton(dialogo, values=list(MODALIDADES), variable=campos["modalidade"]).grid(row=4, column=1, sticky="w", pady=5)
    ctk.CTkLabel(dialogo, text="Observações", anchor="nw").grid(row=5, column=0, sticky="nw", padx=(16, 8), pady=5)
    observacoes = ctk.CTkTextbox(dialogo, height=90, wrap="word")
    observacoes.insert("1.0", atual["observacoes"] if atual else "")
    observacoes.grid(row=5, column=1, sticky="ew", padx=(0, 16), pady=5)

    def salvar():
        data_hora = ler_data_hora(campos["data"].get(), campos["hora"].get())
        if not data_hora:
            messagebox.showwarning("Entrevista", "Informe a data (ex.: 31/10/2026) e a hora (ex.: 14:30).", parent=dialogo)
            return False
        # A sugestão que passou vira a nova; a entrevista marcada que passou fica no histórico, e a nova é outra
        reaproveitar = existente and not (passou and existente["status"] == cand_db.ENTREVISTA_AGENDADA)
        entrevista_id = cand_db.agendar_entrevista(candidatura_id, data_hora, campos["local"].get().strip(), campos["modalidade"].get(),
                                                   observacoes.get("1.0", END).strip(), cand_db.ENTREVISTA_AGENDADA,
                                                   existente["id"] if reaproveitar else None)
        link = agenda.entrevista_confirmada(entrevista_id, cand_db.obter(candidatura_id))  # Link do Google Agenda e .ics para o celular
        # Avança o funil para "Entrevista" sem voltar atrás (uma proposta já recebida continua proposta)
        cand_db.alterar_status(candidatura_id, cand_db.ENTREVISTA, automatico=True, descricao="entrevista marcada")
        conversa_de_volta.boa_noticia(candidatura_id, cand_db.ENTREVISTA)  # Vaga da Rainha: a boa notícia fica pronta para ela
        atualizar()
        dialogo.destroy()
        tema.mostrar_toast(_refs["root"], "📅 Entrevista marcada", f"{nome}: {data_hora:%d/%m/%Y às %H:%M}", tipo="sucesso",
                           acao=(lambda: webbrowser.open(link)) if link else None, texto_acao="Pôr na agenda")
        return True

    def mudar_status(status):
        cand_db.alterar_status_entrevista(existente["id"], status)
        atualizar()
        dialogo.destroy()

    responder = None
    if atual and atual["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and (
            c["destinatario"].startswith(cand_db.PREFIXO_WHATSAPP) or cand_db.canal_por_email(c["destinatario"])):
        def responder():
            """'Confirmar presença' já vem escolhida, com o dia e a hora: enviada, a entrevista fica marcada; 'Não vou participar' a cancela."""
            dialogo.destroy()
            abrir_respostas(candidatura_id)
        ctk.CTkButton(dialogo, text="✉ Responder ao recrutador: confirmar, pedir outro horário ou não ir", height=36, command=responder).grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=16, pady=(6, 0))
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.grid(row=7, column=0, columnspan=2, sticky="ew", padx=16, pady=14)
    ctk.CTkButton(botoes, text="✅ Salvar entrevista", width=170, height=36, command=salvar).pack(side="right")

    def gerar_pacote():
        botao_pacote.configure(state="disabled", text="Montando...")

        def _concluir(caminho, erro=""):
            try:
                botao_pacote.configure(state="normal", text="📦 Pacote da entrevista")
            except TclError:
                pass  # O diálogo foi fechado enquanto o pacote era montado
            if caminho:
                _abrir_arquivo(caminho)
                tema.mostrar_toast(_refs["root"], "📦 Pacote pronto", os.path.basename(caminho), tipo="sucesso")
            else:
                tema.mostrar_toast(_refs["root"], "Pacote da entrevista", f"Não foi possível montar: {erro}", tipo="erro")

        def _worker():
            try:
                na_ui(_concluir, pacote_entrevista.gerar(candidatura_id, _curriculo_da_candidatura(c)))
            except Exception as e:
                print_log(f"Falha ao montar o pacote da entrevista: {e}")
                na_ui(_concluir, "", str(e))
        executar_em_thread(_worker)

    botao_pacote = ctk.CTkButton(botoes, text="📦 Pacote da entrevista", width=180, height=36, fg_color="transparent", border_width=1,
                                 text_color=tema.cor_par("texto"), command=gerar_pacote)
    botao_pacote.pack(side="left")
    ctk.CTkButton(botoes, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right", padx=8)
    if existente:
        ctk.CTkButton(botoes, text="Já fiz", width=90, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: mudar_status(cand_db.ENTREVISTA_REALIZADA)).pack(side="left")
        ctk.CTkButton(botoes, text="Cancelada", width=100, height=36, fg_color="transparent", border_width=1,
                      text_color=tema.cor_par("erro"), border_color=tema.cor_par("erro"),
                      command=lambda: mudar_status(cand_db.ENTREVISTA_CANCELADA)).pack(side="left", padx=8)
    refs = {"dialogo": dialogo, "campos": campos, "observacoes": observacoes, "salvar": salvar, "mudar_status": mudar_status, "gerar_pacote": gerar_pacote,
            "responder": responder}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def _curriculo_da_candidatura(c):
    dados = email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil")) or email_mgr._dados_perfil_ativo()
    caminho = categorias.curriculo(c.get("categoria"), config_mgr.get_config(), dados.get("curriculo_path"))
    try:
        return curriculo_ia.obter_texto_curriculo(caminho)
    except Exception as e:
        print_log(f"Não foi possível ler o currículo para a preparação: {e}")
        return ""

def abrir_preparacao(candidatura_id, modal=True):
    """Roteiro para treinar a entrevista (perguntas com sugestão de resposta baseada no seu currículo). Fica salvo."""
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    dialogo = tema.criar_dialogo(_refs["root"], f"Preparar entrevista — {c['vaga'] or c['empresa'] or 'vaga'}", 760, 640)
    texto = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    texto.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    status = ctk.CTkLabel(dialogo, text="", text_color=tema.cor_par("texto_secundario"))
    status.pack(fill="x", padx=16)
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(4, 14))

    def mostrar(conteudo, rodape=""):
        try:
            texto.configure(state="normal")
            texto.delete("1.0", END)
            texto.insert("1.0", conteudo)
            texto.configure(state="disabled")
            status.configure(text=rodape)
            botao_gerar.configure(state="normal")
        except TclError:
            pass  # O diálogo foi fechado enquanto a IA trabalhava

    def gerar():
        botao_gerar.configure(state="disabled")
        mostrar("Preparando o roteiro... (com IA pode levar alguns segundos)")
        botao_gerar.configure(state="disabled")

        def _worker():
            roteiro, fonte = entrevistas.preparar_entrevista(c, _curriculo_da_candidatura(c))
            cand_db.atualizar(candidatura_id, preparacao=roteiro)
            na_ui(mostrar, roteiro, "Feito com IA a partir do anúncio e do seu currículo." if fonte == "ia"
                  else "Roteiro geral do tipo da vaga (configure a IA para um roteiro sob medida).")
        executar_em_thread(_worker)

    def copiar():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto.get("1.0", END).strip())
        status.configure(text="Copiado!")

    botao_gerar = ctk.CTkButton(botoes, text="🔄 Gerar de novo", width=150, height=36, fg_color="transparent", border_width=1,
                                text_color=tema.cor_par("texto"), command=gerar)
    botao_gerar.pack(side="left")
    ctk.CTkButton(botoes, text="📋 Copiar", width=110, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=copiar).pack(side="left", padx=8)
    ctk.CTkButton(botoes, text="Fechar", width=90, height=36, command=dialogo.destroy).pack(side="right")
    if c["preparacao"]:
        mostrar(c["preparacao"], "Roteiro salvo. Use 'Gerar de novo' para fazer outro.")
    else:
        gerar()
    refs = {"dialogo": dialogo, "texto": texto, "gerar": gerar}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


# --- Desempenho (gráficos no próprio app, sem bibliotecas extras) ---
def _barra(canvas, x0, y0, x1, y1, horizontal=False, raio=4):
    """Barra presa na linha de base, com a ponta do dado arredondada."""
    raio = max(0.0, min(raio, (x1 - x0) / 2, (y1 - y0) / 2))
    if horizontal:  # Ponta à direita (pontos repetidos = cantos retos)
        pontos = [x0, y0, x0, y0, x1 - raio, y0, x1, y0, x1, y0 + raio, x1, y1 - raio, x1, y1, x1 - raio, y1, x0, y1, x0, y1]
    else:  # Ponta em cima
        pontos = [x0, y1, x0, y1, x0, y0 + raio, x0, y0, x0 + raio, y0, x1 - raio, y0, x1, y0, x1, y0 + raio, x1, y1, x1, y1]
    return canvas.create_polygon(pontos, smooth=True, fill=_cor_barra(), outline="",
                                 tags=("barra",))

def _cor_barra():
    return COR_BARRA[1] if tema.modo_escuro() else COR_BARRA[0]

def _dica(canvas, itens, texto):
    """Ao passar o mouse (numa área maior que a barra), mostra o número exato."""
    def mostrar(evento):
        canvas.delete("dica")
        item = canvas.create_text(evento.x + 14, evento.y - 14, text=texto, anchor="w", fill=tema.cor("texto"),
                                  font=FONTE_GRAFICO, tags=("dica",))
        x0, y0, x1, y1 = canvas.bbox(item)
        if x1 + 10 > int(canvas.cget("width")):  # Não sai da área do gráfico
            canvas.move(item, -(x1 - x0) - 28, 0)
            x0, y0, x1, y1 = canvas.bbox(item)
        fundo = canvas.create_rectangle(x0 - 6, y0 - 4, x1 + 6, y1 + 4, fill=tema.cor("cabecalho"), outline=tema.cor("borda"),
                                        tags=("dica",))
        canvas.tag_raise(item, fundo)
    for alvo in itens:
        canvas.tag_bind(alvo, "<Motion>", mostrar)
        canvas.tag_bind(alvo, "<Leave>", lambda e: canvas.delete("dica"))

def _grafico_semanas(canvas, x, y, largura, altura, semanas):
    """Colunas: candidaturas enviadas em cada semana (a mais recente à direita)."""
    texto, secundario, borda, fundo = tema.cor("texto"), tema.cor("texto_secundario"), tema.cor("borda"), tema.cor("card")
    canvas.create_text(x, y, text="Candidaturas enviadas por semana", anchor="w", fill=texto, font=("Segoe UI", 12, "bold"))
    topo, base = y + 34, y + altura - 26
    maximo = max([n for _, n in semanas] + [1])
    for fracao in (0.5, 1.0):  # Grade discreta
        linha_y = base - (base - topo) * fracao
        canvas.create_line(x + 28, linha_y, x + largura, linha_y, fill=borda, dash=(2, 4))
        canvas.create_text(x + 22, linha_y, text=str(round(maximo * fracao)), anchor="e", fill=secundario, font=FONTE_GRAFICO)
    canvas.create_line(x + 28, base, x + largura, base, fill=borda)
    fatia = (largura - 28) / max(1, len(semanas))
    destaque = {len(semanas) - 1, max(range(len(semanas)), key=lambda i: semanas[i][1])}  # Rótulo só na atual e na maior
    for i, (inicio, quantidade) in enumerate(semanas):
        centro = x + 28 + fatia * (i + 0.5)
        meia = min(18, fatia * 0.3)
        alvo = canvas.create_rectangle(centro - fatia / 2 + 1, topo, centro + fatia / 2 - 1, base, fill=fundo, outline="")
        itens = [alvo]
        if quantidade:
            altura_barra = max(2, (base - topo) * quantidade / maximo)
            itens.append(_barra(canvas, centro - meia, base - altura_barra, centro + meia, base))
            if i in destaque:
                canvas.create_text(centro, base - altura_barra - 9, text=str(quantidade), fill=texto, font=FONTE_GRAFICO)
        canvas.create_text(centro, base + 13, text=f"{inicio:%d/%m}", fill=secundario, font=FONTE_GRAFICO)
        _dica(canvas, itens, f"Semana de {inicio:%d/%m}: {quantidade} candidatura(s)")

def _grafico_taxas(canvas, x, y, largura, titulo, grupos):
    """Barras deitadas: quantas candidaturas de cada grupo tiveram resposta (de 0% a 100%)."""
    texto, secundario, borda, fundo = tema.cor("texto"), tema.cor("texto_secundario"), tema.cor("borda"), tema.cor("card")
    canvas.create_text(x, y, text=titulo, anchor="w", fill=texto, font=("Segoe UI", 12, "bold"))
    if not grupos:
        canvas.create_text(x, y + 30, text="Ainda sem candidaturas.", anchor="w", fill=secundario, font=FONTE_GRAFICO)
        return y + 50
    coluna, sobra_texto = 150, 130
    largura_barra = max(60, largura - coluna - sobra_texto)
    linha_y = y + 30
    for nome, total, respondidas in grupos:
        taxa = respondidas / total if total else 0
        alvo = canvas.create_rectangle(x, linha_y - 13, x + largura, linha_y + 13, fill=fundo, outline="")
        canvas.create_text(x, linha_y, text=nome, anchor="w", fill=texto, font=FONTE_GRAFICO)
        canvas.create_line(x + coluna, linha_y, x + coluna + largura_barra, linha_y, fill=borda)  # Trilho até 100%
        itens = [alvo]
        if respondidas:
            itens.append(_barra(canvas, x + coluna, linha_y - 7, x + coluna + max(2, largura_barra * taxa), linha_y + 7, horizontal=True))
        canvas.create_text(x + coluna + largura_barra + 10, linha_y, text=f"{taxa:.0%}  ({respondidas} de {total})", anchor="w",
                           fill=secundario, font=FONTE_GRAFICO)
        _dica(canvas, itens, f"{nome}: {respondidas} de {total} candidatura(s) com resposta")
        linha_y += 30
    return linha_y + 6

def abrir_desempenho(modal=True):
    """Gráficos: candidaturas por semana e taxa de resposta por canal e por tipo de vaga."""
    dados = cand_db.desempenho()
    largura = 700
    motivos = cand_db.motivos_de_recusa()
    altura = 260 + 60 + 30 * len(dados["por_canal"]) + 60 + 30 * len(dados["por_tipo"]) + 40 + (60 + 30 * len(motivos) if motivos else 0)
    dialogo = tema.criar_dialogo(_refs["root"], "Desempenho das candidaturas", 760, min(760, altura + 120))
    area = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
    area.pack(fill="both", expand=True, padx=8, pady=(8, 0))
    canvas = tk.Canvas(area, width=largura, height=altura, bg=tema.cor("card"), highlightthickness=0)
    canvas.pack(padx=8, pady=8)
    _grafico_semanas(canvas, 16, 20, largura - 32, 230, dados["por_semana"])
    proximo = _grafico_taxas(canvas, 16, 280, largura - 32, "Taxa de resposta por canal", dados["por_canal"])
    proximo = _grafico_taxas(canvas, 16, proximo + 24, largura - 32, "Taxa de resposta por tipo de vaga", dados["por_tipo"])
    if motivos:
        total = sum(motivos.values())
        _grafico_taxas(canvas, 16, proximo + 24, largura - 32, "Motivos de recusa", [(m, total, n) for m, n in motivos.items()])
    tema.texto_ajuda(dialogo, "Resposta = qualquer retorno do recrutador (inclusive entrevista, proposta e recusa). As candidaturas "
                              "importadas do histórico antigo ficam fora das taxas. Passe o mouse nas barras para ver os números; "
                              "a planilha completa sai em 'Exportar planilha'.", wraplength=700).pack(fill="x", padx=16)
    ctk.CTkButton(dialogo, text="Fechar", width=100, command=dialogo.destroy).pack(pady=(6, 14))
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "canvas": canvas}


# --- Resumo, planilha e cópia de segurança ---
def abrir_resumo(dias=7, modal=True):
    """Resumo da semana: candidaturas por canal e por tipo, respostas, entrevistas e o que espera você."""
    texto = cand_db.texto_do_resumo(cand_db.resumo_do_periodo(dias))
    dialogo = tema.criar_dialogo(_refs["root"], "Resumo da semana", 640, 520)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=(0, 14))

    def copiar():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)

    ctk.CTkButton(botoes, text="📋 Copiar", width=110, height=34, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=copiar).pack(side="left")
    ctk.CTkButton(botoes, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "texto": texto}

def talvez_mostrar_resumo_semanal():
    """Uma vez por semana (ao abrir o app): o resumo aparece na tela e, com os avisos ligados, vai para o celular."""
    try:
        ultimo = converter_data(cand_db.meta_obter("resumo_semanal_em"))
        if ultimo and (datetime.now() - ultimo).days < 7:
            return
        resumo = cand_db.resumo_do_periodo(7)
        cand_db.meta_salvar("resumo_semanal_em", cand_db.agora())
        if not resumo["enviadas"] and not resumo["recebidas"]:
            return
        tema.mostrar_toast(_refs.get("root"), "📈 Resumo da semana", f"{resumo['enviadas']} candidatura(s), {resumo['respostas']} "
                           f"resposta(s) e {resumo['entrevistas']} entrevista(s) nos últimos 7 dias.", tipo="info",
                           acao=abrir_resumo, texto_acao="Ver", duracao_ms=20000)
        notificacoes.notificar("📈 Resumo da semana", cand_db.texto_do_resumo(resumo))
    except Exception as e:
        print_log(f"Não foi possível montar o resumo da semana: {e}")

def exportar_planilha(caminho=None):
    """Salva as candidaturas em Excel, PDF ou CSV (pela extensão escolhida) e oferece abrir o arquivo."""
    caminho = caminho or filedialog.asksaveasfilename(title="Exportar candidaturas", defaultextension=".xlsx",
                                                      initialfile=f"candidaturas_{datetime.now():%Y-%m-%d}.xlsx",
                                                      filetypes=[("Excel", "*.xlsx"), ("PDF", "*.pdf"), ("CSV", "*.csv")])
    if not caminho:
        return None
    try:
        linhas = relatorios.exportar(caminho)
    except OSError as e:
        messagebox.showerror("Exportar planilha", f"Não foi possível salvar a planilha:\n{e}\n\nSe ela estiver aberta no Excel, feche e tente de novo.")
        return None
    print_log(f"Planilha exportada: {caminho} ({linhas} candidatura(s)).")
    abrir = (lambda: os.startfile(caminho)) if hasattr(os, "startfile") else None
    tema.mostrar_toast(_refs.get("root"), "📊 Planilha exportada", f"{linhas} candidatura(s) em {os.path.basename(caminho)}", tipo="sucesso",
                       acao=abrir, texto_acao="Abrir")
    return caminho

def fazer_backup_agora():
    try:
        caminho = cand_db.fazer_backup()
    except Exception as e:
        messagebox.showerror("Cópia de segurança", f"Não foi possível copiar o banco de candidaturas:\n{e}")
        return None
    tema.mostrar_toast(_refs.get("root"), "💾 Cópia de segurança feita", f"{os.path.basename(caminho)} (pasta 'backups'). "
                       f"O app guarda as últimas {cand_db.BACKUPS_GUARDADOS} e faz uma por dia sozinho.", tipo="sucesso")
    return caminho


def abrir_treino(candidatura_id, modal=True):
    """Simulador de entrevista: uma pergunta por vez; você responde e recebe a avaliação (com IA: nota, o que melhorar
    e uma versão melhor, só com o que está no seu currículo)."""
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    perguntas = entrevistas.perguntas_para_treinar(c)
    dialogo = tema.criar_dialogo(_refs["root"], f"Treinar entrevista — {c['vaga'] or c['empresa'] or 'vaga'}", 760, 680)
    estado = {"indice": 0}
    contador = ctk.CTkLabel(dialogo, text="", text_color=tema.cor_par("texto_secundario"), anchor="w")
    contador.pack(fill="x", padx=16, pady=(14, 0))
    pergunta = ctk.CTkLabel(dialogo, text="", font=tema.fonte(16, True), anchor="w", justify="left", wraplength=720)
    pergunta.pack(fill="x", padx=16, pady=(2, 4))
    dica = ctk.CTkLabel(dialogo, text="", text_color=tema.cor_par("texto_secundario"), anchor="w", justify="left", wraplength=720)
    dica.pack(fill="x", padx=16)
    resposta = ctk.CTkTextbox(dialogo, height=150, wrap="word", font=tema.fonte(13))
    resposta.pack(fill="x", padx=16, pady=8)
    avaliacao = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    avaliacao.pack(fill="both", expand=True, padx=16)
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(fill="x", padx=16, pady=12)

    def escrever(texto):
        try:
            avaliacao.configure(state="normal")
            avaliacao.delete("1.0", END)
            avaliacao.insert("1.0", texto)
            avaliacao.configure(state="disabled")
            botao_avaliar.configure(state="normal")
        except TclError:
            pass  # A janela foi fechada enquanto a IA avaliava

    def mostrar_pergunta():
        texto_pergunta, _ = perguntas[estado["indice"]]
        contador.configure(text=f"Pergunta {estado['indice'] + 1} de {len(perguntas)}  •  responda como se estivesse na entrevista")
        pergunta.configure(text=texto_pergunta)
        dica.configure(text="")
        resposta.delete("1.0", END)
        escrever("Escreva a sua resposta e clique em 'Avaliar'. Dica: situação, o que você fez e o resultado.")

    def mostrar_dica():
        dica.configure(text=f"💡 {perguntas[estado['indice']][1]}")

    def avaliar():
        texto_resposta = resposta.get("1.0", END).strip()
        botao_avaliar.configure(state="disabled")
        escrever("Avaliando a sua resposta...")

        def _worker():
            texto, _ = entrevistas.avaliar_resposta(c, perguntas[estado["indice"]][0], texto_resposta, _curriculo_da_candidatura(c))
            na_ui(escrever, texto)
        executar_em_thread(_worker)

    def proxima():
        estado["indice"] = (estado["indice"] + 1) % len(perguntas)
        mostrar_pergunta()
        if estado.get("modo"):
            perguntar_e_gravar()

    def com_audio(caminho=None, apagar_depois=False):
        """Você gravou a resposta: o app transcreve, mostra os vícios de linguagem e o ritmo, e a transcrição vira a resposta para avaliar.
        Gravada pelo microfone do app (apagar_depois), o áudio é apagado assim que a transcrição termina."""
        import modules.treino_falado as treino_falado  # Import local: só o treino com áudio usa
        caminho = caminho or filedialog.askopenfilename(parent=dialogo, title="Arquivo da sua resposta gravada",
                                                        filetypes=[("Áudio", "*.wav *.mp3 *.m4a *.aac *.ogg *.opus *.flac *.webm")])
        if not caminho:
            return
        escrever("Transcrevendo o áudio (pelo Gemini grátis)...")

        def concluir(transcricao, segundos, erro):
            if erro:
                escrever(f"Não deu para transcrever: {erro}")
                return
            resposta.delete("1.0", END)
            resposta.insert("1.0", transcricao)
            escrever(treino_falado.analisar(transcricao, segundos) + "\n\nClique em 'Avaliar resposta' para a avaliação do conteúdo.")
            if estado.get("modo") and transcricao:
                avaliar()  # No modo entrevista a avaliação vem sozinha; 'Próxima' lê a pergunta seguinte

        def trabalhar():
            try:
                transcricao, segundos = treino_falado.transcrever(caminho)
                na_ui(concluir, transcricao, segundos, "")
            except Exception as e:  # Arquivo errado, sem IA ou sem internet: a mensagem diz o que fazer
                na_ui(concluir, "", None, str(e))
            finally:
                if apagar_depois:
                    try:
                        os.remove(caminho)  # O áudio não fica guardado: só o texto que você vê
                    except OSError:
                        pass
        executar_em_thread(trabalhar)

    gravacao = {"ligada": False}

    def ouvir_pergunta():
        """A voz do Windows lê a pergunta em voz alta, como numa entrevista."""
        import modules.microfone as microfone  # Import local: só o treino com voz usa
        if not microfone.falar(perguntas[estado["indice"]][0]):
            escrever("A leitura em voz alta só funciona no Windows.")

    def perguntar_e_gravar():
        """Modo entrevista: o app lê a pergunta e, quando a voz termina, liga o microfone. Você clica em 'Parar e transcrever' ao terminar."""
        escrever("🔊 Ouça a pergunta. Quando ela terminar, o microfone liga sozinho: responda em voz alta.")

        def falar_a_pergunta():
            import modules.microfone as microfone  # Import local: só o treino com voz usa
            na_ui(depois_de_falar, microfone.falar_e_esperar(perguntas[estado["indice"]][0]))
        executar_em_thread(falar_a_pergunta)

    def depois_de_falar(lida):
        if not estado.get("modo"):
            return
        if not lida:
            modo_entrevista()
            escrever("A leitura em voz alta só funciona no Windows.")
        elif not gravacao["ligada"]:
            gravar()

    def modo_entrevista():
        """Liga ou desliga: pergunta falada, resposta pelo microfone, avaliação e próxima pergunta, até você sair."""
        if estado.get("modo"):
            estado["modo"] = False
            botao_modo.configure(text="🎤 Modo entrevista")
            if gravacao["ligada"]:
                import modules.microfone as microfone  # Import local: só o treino com voz usa
                gravacao["ligada"] = False
                botao_gravar.configure(text="⏺ Gravar resposta")
                microfone.cancelar_gravacao()
            return
        estado["modo"] = True
        botao_modo.configure(text="⏹ Sair do modo entrevista")
        perguntar_e_gravar()

    def gravar():
        """Primeiro clique: liga o microfone. Segundo: para, transcreve e apaga o áudio."""
        import modules.microfone as microfone  # Import local: só o treino com voz usa
        if not gravacao["ligada"]:
            try:
                microfone.comecar_gravacao()
            except microfone.SemMicrofone as e:
                escrever(f"Não deu para gravar: {e}")
                return
            gravacao["ligada"] = True
            botao_gravar.configure(text="⏹ Parar e transcrever")
            escrever("🔴 Gravando. Responda em voz alta e clique em 'Parar e transcrever'.\n\n" + microfone.AVISO_DE_PRIVACIDADE)
            return
        gravacao["ligada"] = False
        botao_gravar.configure(text="⏺ Gravar resposta")
        try:
            caminho = microfone.parar_gravacao()
        except microfone.SemMicrofone as e:
            escrever(f"Não deu para salvar a gravação: {e}")
            return
        com_audio(caminho, apagar_depois=True)

    def ao_fechar_o_treino(evento):
        if evento.widget is dialogo:
            estado["modo"] = False
        if evento.widget is dialogo and gravacao["ligada"]:
            import modules.microfone as microfone  # Import local: só o treino com voz usa
            gravacao["ligada"] = False
            microfone.cancelar_gravacao()  # Fechou no meio: o microfone desliga e nada fica salvo
    dialogo.bind("<Destroy>", ao_fechar_o_treino, add="+")

    falado = ctk.CTkFrame(dialogo, fg_color="transparent")
    falado.pack(fill="x", padx=16, pady=(0, 2), before=botoes)
    ctk.CTkButton(falado, text="🔊 Ouvir a pergunta", width=150, height=32, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=ouvir_pergunta).pack(side="left")
    botao_gravar = ctk.CTkButton(falado, text="⏺ Gravar resposta", width=170, height=32, fg_color="transparent", border_width=1,
                                 text_color=tema.cor_par("texto"), command=gravar)
    botao_gravar.pack(side="left", padx=(8, 0))
    botao_modo = ctk.CTkButton(falado, text="🎤 Modo entrevista", width=170, height=32, fg_color="transparent", border_width=1,
                               text_color=tema.cor_par("texto"), command=modo_entrevista)
    botao_modo.pack(side="left", padx=(8, 0))

    ctk.CTkButton(botoes, text="💡 Dica", width=90, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=mostrar_dica).pack(side="left")
    ctk.CTkButton(botoes, text="🎙 Responder com áudio", width=170, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=com_audio).pack(side="left", padx=(8, 0))
    botao_avaliar = ctk.CTkButton(botoes, text="✅ Avaliar resposta", width=160, height=36, command=avaliar)
    botao_avaliar.pack(side="left", padx=8)
    ctk.CTkButton(botoes, text="Próxima ➜", width=110, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=proxima).pack(side="left")
    ctk.CTkButton(botoes, text="Fechar", width=90, height=36, command=dialogo.destroy).pack(side="right")
    mostrar_pergunta()
    refs = {"dialogo": dialogo, "pergunta": pergunta, "resposta": resposta, "avaliacao": avaliacao, "avaliar": avaliar,
            "proxima": proxima, "dica": mostrar_dica, "rotulo_dica": dica, "com_audio": com_audio, "ouvir_pergunta": ouvir_pergunta,
            "gravar": gravar, "botao_gravar": botao_gravar, "modo_entrevista": modo_entrevista, "botao_modo": botao_modo}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


# --- Follow-ups ---
def abrir_followups(pendentes=None):
    """Lista os follow-ups pendentes para o usuário revisar e enviar."""
    pendentes = followup.pendentes() if pendentes is None else pendentes
    cfg = config_mgr.get_config()
    if not pendentes:
        messagebox.showinfo("Follow-ups", f"Nenhum follow-up pendente.\n\nRegra atual: candidaturas sem resposta há {cfg.get('followup_dias')} dia(s) "
                                          f"ou mais, enviadas nos últimos {cfg.get('followup_idade_max_dias')} dias (ajuste em Configurações).")
        return

    dialogo = tema.criar_dialogo(_refs["root"], "Follow-ups pendentes", 760, 600)
    dialogo.grid_columnconfigure(0, weight=1)
    dialogo.grid_rowconfigure(3, weight=1)
    ctk.CTkLabel(dialogo, text=f"{len(pendentes)} candidatura(s) sem resposta há {cfg.get('followup_dias')}+ dias",
                 font=tema.fonte(16, True), anchor="w").grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 4))
    tema.texto_ajuda(dialogo, "O follow-up é enviado como resposta ao e-mail original (mesma conversa), com o currículo anexo. "
                              "O texto vem do modelo 'Follow-up' da página Modelos de E-mail.").grid(row=1, column=0, sticky="ew", padx=18)

    lista = ctk.CTkScrollableFrame(dialogo, height=190)
    lista.grid(row=2, column=0, sticky="ew", padx=14, pady=10)
    previa = ctk.CTkTextbox(dialogo, wrap="word")
    previa.grid(row=3, column=0, sticky="nsew", padx=18)

    def mostrar_previa(c):
        dados = email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil")) or {}
        assunto, corpo = followup.montar_followup(c, dados)
        previa.configure(state="normal")
        previa.delete("1.0", END)
        previa.insert("1.0", f"Para: {c['destinatario']}\nAssunto: {assunto}\n\n{corpo}")
        previa.configure(state="disabled")

    selecionados = []
    for c in pendentes:
        var = BooleanVar(dialogo, value=True)
        descricao = f"{c['empresa'] or '—'}  •  {c['vaga'] or 'vaga não informada'}  •  {c['destinatario']}  •  enviado em {_data_br(c['criado_em'])}"
        ctk.CTkCheckBox(lista, text=descricao, variable=var, command=lambda c=c: mostrar_previa(c)).pack(anchor="w", pady=3)
        selecionados.append((c, var))
    mostrar_previa(pendentes[0])

    def escolhidos():
        return [c for c, var in selecionados if var.get()]

    def enviar():
        lote = escolhidos()
        if not lote or not messagebox.askyesno("Enviar follow-ups", f"Enviar {len(lote)} follow-up(s) agora?", parent=dialogo):
            return
        dialogo.destroy()
        def _enviar():
            sucessos, falhas = followup.enviar_lote(lote)
            resumo = f"Follow-ups enviados: {sucessos}\nFalhas: {len(falhas)}" + ("\n\n" + "\n".join(falhas[:5]) if falhas else "")
            msg_info("Follow-ups", resumo)
            na_ui(atualizar)
        print_log(f"Enviando {len(lote)} follow-up(s)...")
        executar_em_thread(_enviar)

    def ignorar():
        lote = escolhidos()
        if lote and messagebox.askyesno("Não lembrar", f"Não sugerir mais follow-up para {len(lote)} candidatura(s)?", parent=dialogo):
            for c in lote:
                cand_db.atualizar(c["id"], followup_desativado=1)
            atualizar()
            dialogo.destroy()

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.grid(row=4, column=0, sticky="ew", padx=18, pady=14)
    ctk.CTkButton(barra, text="📨 Enviar selecionados", width=180, height=36, command=enviar).pack(side="right")
    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right", padx=8)
    ctk.CTkButton(barra, text="🔕 Não lembrar dos selecionados", width=220, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=ignorar).pack(side="left")
    tema.exibir_modal(dialogo)


# --- Verificação da caixa de entrada ---
def verificar_agora():
    if not config_mgr.get_config().get("verificar_respostas_inbox", True):
        messagebox.showinfo("Caixa de entrada", "A verificação de respostas está desativada nas Configurações (seção 'E-mail e respostas').")
        return
    if automacoes.executar_agora(manual=True):
        _refs["btn_verificar"].configure(state="disabled", text="Verificando...")

def avisar_respostas(respostas):
    """Aviso na tela das respostas novas de recrutadores (por e-mail ou pelo WhatsApp), com destaque para a melhor."""
    if not respostas:
        return
    root = _refs.get("root")
    destaque = next((n for n in respostas if n["status"] in (cand_db.OFERTA, cand_db.ENTREVISTA)), respostas[0])
    titulos = {cand_db.OFERTA: "🏆 Proposta recebida!", cand_db.ENTREVISTA: "🎉 Convite para a próxima etapa!",
               cand_db.RECUSADO: "📬 Retorno recebido"}
    c = destaque["candidatura"]
    nome = c.get("empresa") or c.get("vaga") or cand_db.descrever_destinatario(c["destinatario"])
    canal = " (pelo WhatsApp)" if destaque.get("canal") == "WhatsApp" else ""
    extra = f"\n(+{len(respostas) - 1} outra(s) resposta(s))" if len(respostas) > 1 else ""
    if destaque.get("entrevista"):
        extra = f"\n📅 Entrevista sugerida: {destaque['entrevista']['data_hora']:%d/%m às %H:%M} (confirme no funil)" + extra
    tema.mostrar_toast(root, titulos.get(destaque["status"], "📬 Nova resposta de recrutador"),
                       f"{nome}{canal}: {destaque['status']}\n{destaque.get('resumo', '')}{extra}", tipo="sucesso",
                       acao=lambda: abrir_detalhes(c["id"]), texto_acao="Ver", duracao_ms=20000)

def ao_resposta_whatsapp(novidade):
    """Resposta de um recrutador pelo WhatsApp (chamada na thread da GUI)."""
    atualizar()
    avisar_respostas([novidade])

def ao_terminar_automacao(resultado):
    """Recebe o resultado da verificação periódica (na thread da GUI) e avisa o usuário."""
    try:
        _refs["btn_verificar"].configure(state="normal", text=TEXTO_BOTAO_VERIFICAR)
    except (KeyError, TclError):
        pass
    atualizar()
    root = _refs.get("root")
    ir_para_funil = (lambda: _refs["ir_para_pagina"]("candidaturas")) if _refs.get("ir_para_pagina") else None

    respostas = [n for n in resultado["novidades"] if n["tipo"] == "resposta"]
    nao_entregues = [n for n in resultado["novidades"] if n["tipo"] == "nao_entregue"]
    avisar_respostas(respostas)
    if nao_entregues:
        enderecos = ", ".join(n["candidatura"]["destinatario"] for n in nao_entregues[:3])
        tema.mostrar_toast(root, "⚠ E-mail não entregue", f"O endereço não existe ou recusou a mensagem: {enderecos}",
                           tipo="erro", acao=ir_para_funil, texto_acao="Ver funil", duracao_ms=15000)
    if resultado.get("vagas_sites"):
        tema.mostrar_toast(root, "🌐 Vagas novas nos sites", f"{len(resultado['vagas_sites'])} vaga(s) nova(s) na página WhatsApp.", tipo="info")
    if resultado.get("vagas_linkedin"):
        tema.mostrar_toast(root, "🔗 Vagas novas do LinkedIn", f"{len(resultado['vagas_linkedin'])} vaga(s) nova(s) na página WhatsApp.", tipo="info")
    if resultado["followups_enviados"]:
        tema.mostrar_toast(root, "📨 Follow-ups enviados", f"{resultado['followups_enviados']} follow-up(s) enviado(s) automaticamente.", tipo="sucesso")

    pendentes = resultado["followups_pendentes"]
    if pendentes and not resultado["manual"] and not _refs.get("followups_avisados"):
        _refs["followups_avisados"] = True  # Lembra uma vez por sessão; depois fica o contador no menu
        tema.mostrar_toast(root, "⏰ Follow-ups pendentes", f"{len(pendentes)} candidatura(s) sem resposta há "
                           f"{config_mgr.get_config().get('followup_dias')}+ dias.", tipo="aviso",
                           acao=lambda: abrir_followups(), texto_acao="Revisar", duracao_ms=20000)
    if resultado["manual"] and not respostas and not nao_entregues:
        tema.mostrar_toast(root, "Caixa de entrada verificada", "Nenhuma resposta nova encontrada." +
                           (f"\n{len(pendentes)} follow-up(s) pendente(s)." if pendentes else ""), tipo="info", duracao_ms=6000)


# --- Recrutador novo e mensagem sem autor certo ---
ESCOLHA_A_VAGA = "— Escolha a vaga —"

def abrir_vinculo(registro_id, modal=True):
    """Conversa (ou e-mail) de quem não recebeu currículo, mas parece recrutador: você diz de qual vaga é, ou que não é recrutador."""
    import modules.vinculo_recrutador as vinculo  # Import local: só quando há sugestão
    sugestao = cand_db.possivel_recrutador_obter(registro_id)
    if not sugestao:
        return None
    candidaturas = cand_db.abertas(datetime.now() - timedelta(days=vinculo.JANELA_DIAS))
    rotulos = {f"{c['vaga'] or 'Vaga'} – {c['empresa'] or cand_db.descrever_destinatario(c['destinatario'])} ({c['criado_em'][8:10]}/{c['criado_em'][5:7]})": c["id"]
               for c in candidaturas}
    sugerida = next((rotulo for rotulo, cid in rotulos.items() if cid == sugestao["candidatura_id"]), None)
    dialogo = tema.criar_dialogo(_refs["root"], "Recrutador novo?", 680, 420)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, f"{sugestao['canal']}: {sugestao['contato']} não recebeu currículo seu pelo app, mas a mensagem parece de recrutador "
                              f"({sugestao['motivo'] or 'sem motivo'}). A conversa não foi aberta nem foi para a IA.", wraplength=640).pack(fill="x", padx=16, pady=(14, 6))
    ctk.CTkLabel(dialogo, text=f"“{sugestao['previa']}”", anchor="w", justify="left", wraplength=640, font=tema.fonte(13, True)).pack(fill="x", padx=16, pady=6)
    escolha = StringVar(dialogo, value=sugerida or ESCOLHA_A_VAGA)  # Sem vaga sugerida, nenhuma vem escolhida: a primeira da lista virava clique errado
    ctk.CTkLabel(dialogo, text="De qual vaga é?", anchor="w").pack(fill="x", padx=16, pady=(8, 2))
    ctk.CTkOptionMenu(dialogo, variable=escolha, values=list(rotulos) or ["Nenhuma candidatura aberta"], width=560).pack(anchor="w", padx=16)

    def confirmar():
        if escolha.get() not in rotulos:
            tema.mostrar_toast(_refs["root"], "Escolha a vaga", "Escolha na lista de qual vaga é a conversa.", tipo="aviso")
            return
        if vinculo.confirmar(registro_id, rotulos[escolha.get()]):
            tema.mostrar_toast(_refs["root"], "✔ Contato ligado à vaga", f"{sugestao['contato']}: a próxima verificação lê a conversa como resposta.", tipo="sucesso")
            dialogo.destroy()

    def recusar():
        vinculo.recusar(registro_id)
        dialogo.destroy()

    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="right")
    ctk.CTkButton(barra, text="✔ É desta vaga", width=150, height=36, command=confirmar, state="normal" if rotulos else "disabled").pack(side="right", padx=8)
    ctk.CTkButton(barra, text="Não é recrutador", width=150, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=recusar).pack(side="left")
    refs = {"dialogo": dialogo, "escolha": escolha, "rotulos": rotulos, "confirmar": confirmar, "recusar": recusar}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def abrir_autoria(registro_id, modal=True):
    """Mensagem em que o app não soube dizer quem escreveu: você decide. Do recrutador, ela vira resposta; sua, fica de fora."""
    import modules.vagas_whatsapp as vagas  # Import local para evitar importação circular
    mensagem = cand_db.mensagem_incerta_obter(registro_id)
    if not mensagem:
        return None
    nome = mensagem["empresa"] or mensagem["vaga"] or cand_db.descrever_destinatario(mensagem["destinatario"])
    dialogo = tema.criar_dialogo(_refs["root"], "Quem escreveu?", 640, 380)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, f"Na conversa com {nome}, o app não soube dizer se esta mensagem é sua ou do recrutador ({mensagem['sinais'] or 'sem sinais'}). "
                              "Enquanto você não decidir, ela não conta como resposta e o robô não responde.", wraplength=600).pack(fill="x", padx=16, pady=(14, 6))
    ctk.CTkLabel(dialogo, text=f"“{mensagem['texto'] or '[sem texto]'}”", anchor="w", justify="left", wraplength=600, font=tema.fonte(13, True)).pack(fill="x", padx=16, pady=6)

    def decidir(foi_o_recrutador):
        vagas.resolver_autoria(registro_id, foi_o_recrutador)
        dialogo.destroy()

    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="right")
    ctk.CTkButton(barra, text="Foi o recrutador", width=150, height=36, command=lambda: decidir(True)).pack(side="right", padx=8)
    ctk.CTkButton(barra, text="Fui eu", width=110, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: decidir(False)).pack(side="left")
    refs = {"dialogo": dialogo, "decidir": decidir}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def abrir_mensagem_de_volta(registro_id, modal=True):
    """O rascunho para quem manda as vagas: você edita e envia pelo app (com o número dela nas configurações), copia ou descarta."""
    registro = cand_db.retorno_obter(registro_id)
    if not registro:
        return None
    nome = conversa_de_volta.fonte() or "quem manda as vagas"
    dialogo = tema.criar_dialogo(_refs["root"], f"Mensagem para {nome}", 640, 420)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, "Confira e mude o que quiser. Nada sai sem o seu clique." + ("" if conversa_de_volta.numero() else
                              f" Para enviar pelo app, preencha o número de {nome} em Configurações > WhatsApp; até lá, use Copiar."),
                     wraplength=600).pack(fill="x", padx=16, pady=(14, 6))
    caixa = ctk.CTkTextbox(dialogo, height=200, wrap="word")
    caixa.insert("1.0", registro["texto"])
    caixa.pack(fill="both", expand=True, padx=16, pady=6)

    def texto():
        return caixa.get("1.0", END).strip()

    def enviar():
        ok, detalhe = conversa_de_volta.enviar(registro_id, texto())
        if ok:
            dialogo.destroy()
            tema.mostrar_toast(_refs["root"], "📤 Mensagem na fila", detalhe, tipo="sucesso")
        else:
            messagebox.showinfo(f"Mensagem para {nome}", detalhe, parent=dialogo)
        return ok

    def copiar():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto())
        cand_db.retorno_atualizar(registro_id, texto=texto())
        conversa_de_volta.marcar_como_copiada(registro_id)
        dialogo.destroy()
        tema.mostrar_toast(_refs["root"], "📋 Copiada", f"Cole na conversa com {nome} no celular.", tipo="sucesso")

    def descartar():
        conversa_de_volta.descartar(registro_id)
        dialogo.destroy()

    ctk.CTkButton(barra, text="📤 Enviar pelo app", width=160, height=36, command=enviar,
                  state="normal" if conversa_de_volta.numero() else "disabled").pack(side="right")
    ctk.CTkButton(barra, text="📋 Copiar", width=110, height=36, command=copiar).pack(side="right", padx=8)
    ctk.CTkButton(barra, text="Descartar", width=100, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=descartar).pack(side="left")
    refs = {"dialogo": dialogo, "caixa": caixa, "enviar": enviar, "copiar": copiar, "descartar": descartar}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


def abrir_comprovante(candidatura_id, ao_terminar=None, modal=True):
    """A inscrição pelo link foi até o fim? Abra o site para conferir e anote o protocolo (ou só confirme). Sem comprovante, a candidatura
    continua valendo: isso só tira a dúvida."""
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    link = c["destinatario"][len(cand_db.PREFIXO_LINK):] if c["destinatario"].startswith(cand_db.PREFIXO_LINK) else ""
    nome = c["empresa"] or c["vaga"] or cand_db.descrever_destinatario(c["destinatario"])
    dialogo = tema.criar_dialogo(_refs["root"], f"Conferir inscrição — {nome}", 620, 300)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, "Muitos sites só registram a candidatura depois da última página do formulário, e mandam um e-mail de "
                              "confirmação. Esse e-mail não chegou: entre no site, veja em 'Minhas candidaturas' e anote o protocolo, se houver.",
                     wraplength=580).pack(fill="x", padx=16, pady=(14, 6))
    ctk.CTkLabel(dialogo, text=link or "(sem link)", anchor="w", wraplength=580).pack(fill="x", padx=16)
    protocolo = ctk.CTkEntry(dialogo, placeholder_text="Protocolo ou número da inscrição (opcional)")
    protocolo.pack(fill="x", padx=16, pady=10)

    def abrir_site():
        if link:
            webbrowser.open(link if link.lower().startswith(("http://", "https://")) else "https://" + link)

    def confirmar():
        texto = protocolo.get().strip()
        cand_db.atualizar(candidatura_id, comprovante=f"Protocolo {texto}" if texto else f"Conferida no site em {datetime.now():%d/%m/%Y}")
        cand_db.adicionar_nota_evento(candidatura_id, "🧾 Inscrição conferida no site" + (f" (protocolo {texto})" if texto else ""))
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()

    secundario = dict(height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))
    ctk.CTkButton(barra, text="✔ Está feita", width=130, height=36, command=confirmar).pack(side="right")
    ctk.CTkButton(barra, text="🔗 Abrir o site", width=130, command=abrir_site, **secundario).pack(side="right", padx=8)
    ctk.CTkButton(barra, text="Fechar", width=90, command=dialogo.destroy, **secundario).pack(side="left")
    refs = {"dialogo": dialogo, "protocolo": protocolo, "confirmar": confirmar, "abrir_site": abrir_site}
    if modal:
        tema.exibir_modal(dialogo)
    return refs
