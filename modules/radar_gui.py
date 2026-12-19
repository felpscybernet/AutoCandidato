"""Janela do Radar de tecnologias (Minha busca): ranking, trilha de estudo e rascunho de artigo para o blog."""
import os
import threading
import webbrowser
from tkinter import TclError

import customtkinter as ctk

import modules.artigo_ti as artigo_ti
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.radar_ti as radar_ti
import modules.treino_tecnico_gui as treino_tecnico_gui
import modules.ui_tema as tema


def _texto_do_meu_curriculo():
    try:
        return curriculo_ia.obter_texto_curriculo(email_mgr._dados_perfil_ativo().get("curriculo_path")) or ""
    except Exception:
        return ""

def abrir(root):
    dados = radar_ti.radar(texto_do_curriculo=_texto_do_meu_curriculo())
    dialogo = tema.criar_dialogo(root, "🧭 Radar de tecnologias (TI)", 760, 640)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13), height=300)
    caixa.insert("1.0", radar_ti.texto_do_radar(dados))
    caixa.configure(state="disabled")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))
    nomes = [i["nome"] for i in dados["itens"] if not i["tenho"]] or [i["nome"] for i in dados["itens"]] or ["Python"]
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=(0, 6))
    escolha = ctk.CTkOptionMenu(barra, values=nomes, width=200)
    escolha.pack(side="left")
    status = ctk.CTkLabel(dialogo, text="", anchor="w", font=tema.fonte(12), wraplength=700, justify="left")
    status.pack(fill="x", padx=16, pady=(0, 4))

    def trilha():
        for rotulo, link in radar_ti.trilha(escolha.get()):
            if "google.com" in link or link.endswith("roadmap.sh"):
                webbrowser.open(link)
        status.configure(text=f"Abri no navegador a busca de cursos, projetos e certificação de {escolha.get()}.")

    def artigo():
        tema_do_artigo = escolha.get()
        status.configure(text=f"A IA está escrevendo o rascunho sobre {tema_do_artigo}... (até 2 minutos)")

        def trabalhar():
            try:
                titulo, texto, tags, avisos = artigo_ti.escrever(tema_do_artigo)
                caminho = artigo_ti.salvar(titulo, texto, tags)
                resposta = f"Rascunho salvo: {caminho}" + (f"\n⚠ {avisos[0]}" if avisos else "") + "\nLeia, ajuste e publique você mesmo no seu blog."
            except Exception as erro:
                caminho, resposta = "", f"Não deu para escrever agora: {erro}"
            try:
                dialogo.after(0, lambda: (status.configure(text=resposta), caminho and os.startfile(os.path.dirname(caminho)) if hasattr(os, "startfile") else None))
            except (TclError, RuntimeError):
                pass
        threading.Thread(target=trabalhar, daemon=True).start()

    ctk.CTkButton(barra, text="📚 Trilha de estudo", width=150, command=trilha).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="🧠 Treinar esta tecnologia", width=180, command=lambda: treino_tecnico_gui.abrir(root, escolha.get())).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="✍ Escrever artigo para o blog", width=210, command=artigo).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="Fechar", width=90, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return {"dialogo": dialogo, "caixa": caixa, "escolha": escolha, "status": status, "trilha": trilha, "artigo": artigo}
