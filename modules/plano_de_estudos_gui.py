"""Janela do Plano de estudos da semana: os 7 dias com as tarefas para marcar, a barra de progresso da semana e a sequência de dias seguidos."""
import webbrowser
from datetime import date

import customtkinter as ctk

import modules.plano_de_estudos as plano_de_estudos
import modules.treino_tecnico_gui as treino_tecnico_gui
import modules.ui_tema as tema

DIAS_DA_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")  # Escritos aqui para não depender do idioma do Windows


def abrir(root):
    dialogo = tema.criar_dialogo(root, "📅 Plano de estudos da semana", 780, 660)
    estado = {"plano": []}
    caixas = {}  # (posição do dia no plano, id da tarefa) -> caixa de marcar
    sequencia = ctk.CTkLabel(dialogo, text="", anchor="w", font=tema.fonte(15, "bold"))
    sequencia.pack(fill="x", padx=16, pady=(14, 4))
    barra = ctk.CTkProgressBar(dialogo)
    barra.pack(fill="x", padx=16, pady=(0, 2))
    progresso = ctk.CTkLabel(dialogo, text="", anchor="w", text_color=tema.cor_par("texto_secundario"))
    progresso.pack(fill="x", padx=16)
    tema.texto_ajuda(dialogo, "Tarefas curtas (até 30 minutos por dia) feitas com o que o app já sabe: o treino técnico, a trilha de carreira e o "
                     "radar de tecnologias. Marque o que fez; dias seguidos com ao menos uma tarefa feita formam a sua sequência.", 730).pack(fill="x", padx=16, pady=(6, 0))
    lista = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
    lista.pack(fill="both", expand=True, padx=12, pady=8)
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.pack(fill="x", padx=16, pady=(0, 12))
    status = ctk.CTkLabel(rodape, text="", anchor="w", text_color=tema.cor_par("texto_secundario"))

    def atualizar():
        n = plano_de_estudos.sequencia()
        sequencia.configure(text=f"🔥 {n} dia{'s' if n != 1 else ''} seguido{'s' if n != 1 else ''}" if n
                            else "🔥 Sem sequência ainda: marque uma tarefa de hoje para começar.")
        feitas, total = plano_de_estudos.progresso(estado["plano"])
        barra.set(feitas / total if total else 0)
        progresso.configure(text=f"{feitas} de {total} tarefas da semana feitas")

    def clicou(posicao, tarefa_id):
        plano_de_estudos.marcar(estado["plano"][posicao][0], tarefa_id, bool(caixas[(posicao, tarefa_id)].get()))
        atualizar()

    def montar():
        for filho in lista.winfo_children():
            filho.destroy()
        caixas.clear()
        hoje = date.today()
        estado["plano"] = plano_de_estudos.plano_atual(hoje)
        if not any(tarefas for _, tarefas in estado["plano"]):
            ctk.CTkLabel(lista, text="Nada para estudar agora: os cartões do treino estão em dia, a trilha está completa e o radar não achou "
                         "tecnologia que falte no currículo. Quando isso mudar, clique em Gerar de novo.", wraplength=680, justify="left",
                         anchor="w").pack(fill="x", padx=8, pady=8)
            return
        for posicao, (dia, tarefas) in enumerate(estado["plano"]):
            quadro = ctk.CTkFrame(lista)
            quadro.pack(fill="x", padx=4, pady=5)
            ctk.CTkLabel(quadro, text=f"{DIAS_DA_SEMANA[dia.weekday()]} {dia:%d/%m}" + ("   •   hoje" if dia == hoje else ""),
                         font=tema.fonte(14, "bold"), anchor="w").pack(fill="x", padx=12, pady=(8, 2))
            ja = plano_de_estudos.feitas(dia)
            for t in tarefas:
                linha = ctk.CTkFrame(quadro, fg_color="transparent")
                linha.pack(fill="x", padx=12, pady=2)
                caixa = ctk.CTkCheckBox(linha, text="", width=28, command=lambda p=posicao, i=t["id"]: clicou(p, i))
                if t["id"] in ja:
                    caixa.select()
                if dia > hoje:  # O que ainda não chegou não se marca
                    caixa.configure(state="disabled")
                caixa.pack(side="left")
                caixas[(posicao, t["id"])] = caixa
                if t["link"]:
                    ctk.CTkButton(linha, text="📚 Estudar", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                  command=lambda link=t["link"]: webbrowser.open(link)).pack(side="right")
                elif t["id"] == "treino":
                    ctk.CTkButton(linha, text="🧠 Treinar", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                  command=lambda: treino_tecnico_gui.abrir(root)).pack(side="right")
                rotulo = ctk.CTkLabel(linha, text=f"{t['texto']}  ({t['min']} min)", wraplength=560, justify="left", anchor="w")
                rotulo.bind("<Button-1>", lambda e, c=caixa: c.toggle())  # Clicar no texto também marca
                rotulo.pack(side="left", fill="x", expand=True, padx=(4, 8))

    def gerar():
        plano_de_estudos.gerar()
        montar()
        atualizar()
        status.configure(text="Plano refeito com o que o app sabe agora.")

    ctk.CTkButton(rodape, text="🔄 Gerar de novo", width=140, command=gerar).pack(side="left")
    status.pack(side="left", padx=12)
    ctk.CTkButton(rodape, text="Fechar", width=100, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    montar()
    atualizar()
    return {"dialogo": dialogo, "sequencia": sequencia, "barra": barra, "progresso": progresso, "status": status, "caixas": caixas,
            "clicou": clicou, "gerar": gerar, "atualizar": atualizar}
