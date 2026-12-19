"""Janela do Treino técnico de TI: um cartão por vez, mostra a resposta e você diz se acertou. Sem IA, sem internet."""
import customtkinter as ctk

import modules.treino_tecnico as treino
import modules.ui_tema as tema

TODAS = "Todas as áreas"


def abrir(root, tecnologia=None):
    dialogo = tema.criar_dialogo(root, "🧠 Treino técnico de TI", 720, 520)
    estado = {"cartao": None, "visto": []}
    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.pack(fill="x", padx=16, pady=(16, 4))
    ctk.CTkLabel(topo, text="Área:").pack(side="left")
    area = ctk.CTkOptionMenu(topo, values=[TODAS] + treino.AREAS, width=170)
    area.pack(side="left", padx=(8, 0))
    progresso = ctk.CTkLabel(topo, text="", font=tema.fonte(12))
    progresso.pack(side="right")
    pergunta = ctk.CTkLabel(dialogo, text="", wraplength=660, justify="left", anchor="w", font=tema.fonte(16, "bold"))
    pergunta.pack(fill="x", padx=16, pady=(14, 8))
    resposta = ctk.CTkLabel(dialogo, text="", wraplength=660, justify="left", anchor="w", font=tema.fonte(14))
    resposta.pack(fill="x", padx=16, pady=(0, 8))
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=8)
    mostrar = ctk.CTkButton(barra, text="👁 Mostrar a resposta", width=170)
    acertei = ctk.CTkButton(barra, text="✔ Acertei", width=110, fg_color="#15803d", hover_color="#166534")
    errei = ctk.CTkButton(barra, text="✘ Errei", width=110, fg_color="#b91c1c", hover_color="#991b1b")
    mostrar.pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, command=dialogo.destroy).pack(side="right")

    def filtro():
        return None if area.get() == TODAS else area.get()

    def atualizar_progresso():
        r = treino.resumo(filtro())
        progresso.configure(text=f"{r['vistos']}/{r['total']} vistos • {r['dominados']} dominados • {r['para_hoje']} para hoje")

    def proximo(*_):
        acertei.pack_forget()
        errei.pack_forget()
        resposta.configure(text="")
        c = treino.proximo(area=filtro(), tecnologia=tecnologia if not filtro() else None, fora=estado["visto"][-1:])
        estado["cartao"] = c
        if c is None:
            pergunta.configure(text="Por hoje é só! Todos os cartões estão em dia. Volte amanhã para revisar o que errou." )
            mostrar.configure(state="disabled")
        else:
            pergunta.configure(text=f"[{c[1]}] {c[3]}")
            mostrar.configure(state="normal")
        atualizar_progresso()

    def ver_resposta():
        c = estado["cartao"]
        if not c:
            return
        resposta.configure(text=c[4])
        mostrar.configure(state="disabled")
        acertei.pack(side="left", padx=(8, 0))
        errei.pack(side="left", padx=(8, 0))

    def marcar(acertou):
        c = estado["cartao"]
        if c:
            treino.responder(c[0], acertou)
            estado["visto"].append(c[0])
        proximo()

    mostrar.configure(command=ver_resposta)
    acertei.configure(command=lambda: marcar(True))
    errei.configure(command=lambda: marcar(False))
    area.configure(command=proximo)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    proximo()
    return {"dialogo": dialogo, "pergunta": pergunta, "resposta": resposta, "area": area, "mostrar": mostrar, "ver_resposta": ver_resposta,
            "acertei": lambda: marcar(True), "errei": lambda: marcar(False), "progresso": progresso, "estado": estado}
