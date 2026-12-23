"""Janela da Trilha de carreira em TI: degraus, itens para marcar, quantas vagas pedem cada tecnologia (Radar) e atalho de estudo."""
import webbrowser

import customtkinter as ctk

import modules.radar_ti as radar_ti
import modules.trilha_carreira as trilha
import modules.ui_tema as tema


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🎓 Trilha de carreira em TI", 820, 700)
    try:
        pedidas = {i["nome"]: i["quantas"] for i in radar_ti.radar()["itens"]}
    except Exception:  # Sem o radar a trilha continua: só some o "pedido em N vagas"
        pedidas = {}
    proximo = ctk.CTkLabel(dialogo, text="", wraplength=770, justify="left", anchor="w", font=tema.fonte(14, "bold"))
    proximo.pack(fill="x", padx=16, pady=(14, 4))
    ctk.CTkLabel(dialogo, text="Marque o que você já fez. Cada degrau tem habilidades, uma certificação e um projeto para o portfólio.",
                 wraplength=770, justify="left", anchor="w", text_color=tema.cor_par("texto_secundario")).pack(fill="x", padx=16)
    lista = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
    lista.pack(fill="both", expand=True, padx=12, pady=8)
    rotulos, caixas = {}, {}

    def atualizar():
        p = trilha.proximo_passo()
        proximo.configure(text="🎉 Você completou toda a trilha!" if p is None else f"👉 Próximo passo ({p[0][1]}): {p[1][1].lower()} — {p[1][2]}")
        for d in trilha.DEGRAUS:
            f, t = trilha.progresso(d[0])
            rotulos[d[0]].configure(text=f"{d[1]}   ({f}/{t})")

    def clicou(item_id):
        trilha.marcar(item_id, bool(caixas[item_id].get()))
        atualizar()

    for d in trilha.DEGRAUS:
        quadro = ctk.CTkFrame(lista)
        quadro.pack(fill="x", padx=4, pady=6)
        rotulos[d[0]] = ctk.CTkLabel(quadro, text="", font=tema.fonte(15, "bold"), anchor="w")
        rotulos[d[0]].pack(fill="x", padx=12, pady=(8, 0))
        ctk.CTkLabel(quadro, text=d[2], anchor="w", text_color=tema.cor_par("texto_secundario")).pack(fill="x", padx=12)
        for item in d[3]:
            linha = ctk.CTkFrame(quadro, fg_color="transparent")
            linha.pack(fill="x", padx=12, pady=2)
            extra = f"  • pedido em {pedidas[item[3]]} vagas suas" if pedidas.get(item[3]) else ""
            caixa = ctk.CTkCheckBox(linha, text=f"{item[1]}: {item[2]}{extra}", command=lambda i=item[0]: clicou(i))
            if trilha.feito(item[0]):
                caixa.select()
            caixa.pack(side="left")
            caixas[item[0]] = caixa
            ctk.CTkButton(linha, text="📚 Estudar", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                          command=lambda it=item: webbrowser.open(trilha.link_de_estudo(it))).pack(side="right")
    ctk.CTkButton(dialogo, text="Fechar", width=100, command=dialogo.destroy).pack(side="right", padx=16, pady=(0, 12))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    atualizar()
    return {"dialogo": dialogo, "proximo": proximo, "caixas": caixas, "atualizar": atualizar, "clicou": clicou}
