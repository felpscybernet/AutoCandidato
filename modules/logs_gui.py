"""Logs do sistema dentro do app: filtros, busca e botões para copiar, sem precisar procurar o arquivo."""
import os
from tkinter import END, StringVar, TclError

import customtkinter as ctk

import modules.diagnostico as diagnostico
import modules.ui_tema as tema

INTERVALO_MS = 5000
LIMITE_DE_LINHAS = 500

_refs = {}


def criar_pagina(pagina, root, caminho_log, copiar_relatorio):
    _refs.update(root=root, pagina=pagina, caminho_log=caminho_log, filtro=StringVar(pagina, value="Tudo"), busca=StringVar(pagina), texto="")
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(1, weight=1)
    barra = ctk.CTkFrame(pagina, fg_color="transparent")
    barra.grid(row=0, column=0, sticky="ew", pady=(0, 8))
    ctk.CTkSegmentedButton(barra, values=list(diagnostico.FILTROS_DE_LOG), variable=_refs["filtro"], command=lambda _: atualizar()).pack(side="left")
    entrada = ctk.CTkEntry(barra, textvariable=_refs["busca"], width=180, placeholder_text="Procurar no log")
    entrada.pack(side="left", padx=8)
    entrada.bind("<KeyRelease>", lambda _: atualizar())
    ctk.CTkButton(barra, text="📂 Abrir pasta", width=110, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=abrir_pasta).pack(side="right")
    ctk.CTkButton(barra, text="📋 Copiar relatório", width=140, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=copiar_relatorio).pack(side="right", padx=6)
    ctk.CTkButton(barra, text="Copiar o que está aqui", width=160, command=copiar_tela).pack(side="right")
    caixa = ctk.CTkTextbox(pagina, wrap="word", font=ctk.CTkFont(family="Consolas", size=12))
    caixa.grid(row=1, column=0, sticky="nsew")
    caixa.tag_config("erro", foreground=tema.cor("erro"))
    caixa.tag_config("aviso", foreground=tema.cor("aviso"))
    caixa.configure(state="disabled")
    _refs["caixa"] = caixa
    atualizar()
    root.after(INTERVALO_MS, _ciclo)

def _ciclo():
    try:
        if _refs["pagina"].winfo_ismapped():
            atualizar()
        _refs["root"].after(INTERVALO_MS, _ciclo)
    except (TclError, KeyError):
        pass  # A janela foi fechada

def atualizar():
    linhas = diagnostico.ler_log(_refs["caminho_log"], LIMITE_DE_LINHAS, _refs["filtro"].get(), _refs["busca"].get())
    texto = "\n".join(linhas)
    if texto == _refs["texto"]:  # Sem novidade: não mexe na caixa, para não atrapalhar quem está lendo
        return
    _refs["texto"] = texto
    caixa = _refs["caixa"]
    caixa.configure(state="normal")
    caixa.delete("1.0", END)
    for linha in linhas:
        caixa.insert(END, linha + "\n", diagnostico.nivel_da_linha(linha))
    caixa.see(END)
    caixa.configure(state="disabled")

def copiar_tela():
    root = _refs["root"]
    root.clipboard_clear()
    root.clipboard_append(diagnostico.mascarar(_refs["texto"]))
    tema.mostrar_toast(root, "📋 Log copiado", "E-mails, telefones e chaves ficam escondidos.", tipo="sucesso")

def abrir_pasta():
    if hasattr(os, "startfile"):
        os.startfile(os.path.dirname(_refs["caminho_log"]))
