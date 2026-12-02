"""Busca em tudo: vagas, candidaturas, empresas, notas e textos dos anúncios, sem ligar para acento nem maiúscula."""
from tkinter import END, StringVar

import customtkinter as ctk

import modules.busca_rapida as busca_rapida
import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.ui_tema as tema
import modules.whatsapp_gui as whatsapp_gui


def abrir(root):
    """Abre a busca (Ctrl+F). Dois cliques num resultado abrem a vaga ou a candidatura."""
    dialogo = tema.criar_dialogo(root, "Buscar em tudo", 760, 520)
    termo = StringVar(dialogo)
    entrada = ctk.CTkEntry(dialogo, textvariable=termo, placeholder_text="Cargo, empresa, telefone, palavra do anúncio...")
    entrada.pack(fill="x", padx=16, pady=(16, 6))
    resumo = ctk.CTkLabel(dialogo, text="", anchor="w", text_color=tema.cor_par("texto_secundario"))
    resumo.pack(fill="x", padx=16)
    quadro, tabela = tema.criar_tabela(dialogo, {"Tipo": 100, "O quê": 340, "Situação": 170, "Data": 90}, altura=14)
    quadro.pack(fill="both", expand=True, padx=16, pady=(4, 14))
    encontrados = {}

    def procurar(*_):
        tabela.delete(*tabela.get_children())
        encontrados.clear()
        achados = busca_rapida.buscar(termo.get())
        for achado in achados:
            encontrados[tabela.insert("", END, values=(achado["tipo"], achado["titulo"], achado["situacao"], achado["data"]))] = achado
        resumo.configure(text=f"{len(achados)} resultado(s)" if termo.get().strip() else "")

    def abrir_resultado(*_):
        selecao = tabela.selection()
        achado = encontrados.get(selecao[0]) if selecao else None
        if achado and achado["tipo"] == cand_db.BUSCA_CANDIDATURA:
            cand_gui.abrir_detalhes(achado["id"])
        elif achado:
            whatsapp_gui.ver_vaga(cand_db.obter_vaga_recebida(achado["id"]))

    entrada.bind("<Return>", procurar)
    entrada.bind("<KeyRelease>", procurar)
    tabela.bind("<Double-1>", abrir_resultado)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    entrada.focus_set()
    return {"dialogo": dialogo, "termo": termo, "procurar": procurar, "tabela": tabela, "resumo": resumo, "abrir_resultado": abrir_resultado}
