"""Empresas: para quem você já se candidatou, quem respondeu e o histórico com cada uma."""
from datetime import datetime, timedelta
from tkinter import END, StringVar

import customtkinter as ctk

import modules.candidaturas as cand_db
import modules.ui_tema as tema

PERIODOS = {"Tudo": None, "Últimos 30 dias": 30, "Últimos 90 dias": 90}
_refs = {}


def criar_pagina(pagina):
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(1, weight=3)
    pagina.grid_rowconfigure(3, weight=2)
    barra = ctk.CTkFrame(pagina, fg_color="transparent")
    barra.grid(row=0, column=0, sticky="ew", pady=(0, 8))
    tema.titulo_secao(barra, "Empresas").pack(side="left")
    _refs["busca"] = StringVar(pagina)
    entrada = ctk.CTkEntry(barra, textvariable=_refs["busca"], width=240, placeholder_text="Procurar empresa")
    entrada.pack(side="right")
    entrada.bind("<KeyRelease>", lambda _: atualizar())
    _refs["periodo"] = StringVar(pagina, value="Tudo")
    ctk.CTkOptionMenu(barra, variable=_refs["periodo"], values=list(PERIODOS), width=150, command=lambda _: atualizar()).pack(side="right", padx=(0, 8))
    _refs["resumo"] = ctk.CTkLabel(barra, text="", text_color=tema.cor_par("texto_secundario"))
    _refs["resumo"].pack(side="right", padx=12)
    frame, tree = tema.criar_tabela(pagina, {"Empresa": 300, "Candidaturas": 100, "Respostas": 90, "Entrevistas": 90, "Última": 140}, altura=10)
    frame.grid(row=1, column=0, sticky="nsew")
    tree.bind("<<TreeviewSelect>>", lambda _: mostrar_historico())
    _refs["tree"] = tree
    tema.titulo_secao(pagina, "Histórico com a empresa").grid(row=2, column=0, sticky="w", pady=(12, 4))
    frame, historico = tema.criar_tabela(pagina, {"Data": 130, "Vaga": 300, "Status": 110, "Contato": 240, "Motivo da recusa": 160}, altura=6)
    frame.grid(row=3, column=0, sticky="nsew")
    _refs["historico"] = historico
    atualizar()

def atualizar():
    tree = _refs.get("tree")
    if not tree:
        return
    busca = _refs["busca"].get().strip().lower()
    dias = PERIODOS[_refs["periodo"].get()]
    desde = (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d") if dias else None
    empresas = [e for e in cand_db.empresas(desde) if busca in e["empresa"].lower()]
    tree.delete(*tree.get_children())
    for e in empresas:
        tree.insert("", END, values=(e["empresa"], e["candidaturas"], e["respostas"], e["entrevistas"], e["ultima"][:16]))
    candidaturas, respostas = sum(e["candidaturas"] for e in empresas), sum(e["respostas"] for e in empresas)
    _refs["resumo"].configure(text=f"{len(empresas)} empresa(s), {candidaturas} candidatura(s), {respostas} resposta(s)")
    _refs["historico"].delete(*_refs["historico"].get_children())

def mostrar_historico():
    tree, historico = _refs["tree"], _refs["historico"]
    selecao = tree.selection()
    historico.delete(*historico.get_children())
    if not selecao:
        return
    for c in cand_db.candidaturas_da_empresa(tree.item(selecao[0], "values")[0]):
        historico.insert("", END, values=(c["criado_em"][:16], c["vaga"] or "—", c["status"], cand_db.descrever_destinatario(c["destinatario"]),
                                          c.get("motivo_recusa") or "—"))
