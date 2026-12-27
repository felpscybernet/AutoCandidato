"""Janela da Faixa salarial por cargo de TI: o menor, a mediana e o maior salário dos anúncios lidos em cada grupo, e a pretensão sugerida para copiar."""
import customtkinter as ctk

import modules.faixa_salarial as faixa_salarial
import modules.ui_tema as tema

COLUNAS = {"Cargo": 220, "Anúncios": 80, "Mínimo": 100, "Mediana": 100, "Máximo": 100, "Confiança": 180}


def abrir(root):
    dialogo = tema.criar_dialogo(root, "💵 Faixa salarial por cargo (TI)", 840, 560)
    lista = faixa_salarial.faixas_recentes()
    por_grupo = {f["grupo"]: f for f in lista}
    tema.texto_ajuda(dialogo, faixa_salarial.AVISO, wraplength=770).pack(fill="x", padx=16, pady=(14, 4))
    quadro, tabela = tema.criar_tabela(dialogo, COLUNAS, altura=8)
    quadro.pack(fill="both", expand=True, padx=14, pady=6)
    for f in lista:
        tabela.insert("", "end", iid=f["grupo"], values=(f["grupo"], f["n"], *(faixa_salarial.reais(f[k]) for k in ("minimo", "mediana", "maximo")),
                                                         "⚠ Fraca: poucos anúncios" if f["fraco"] else "Boa"))
    sugestao = ctk.CTkLabel(dialogo, text="", wraplength=770, justify="left", anchor="w", font=tema.fonte(14, True))
    sugestao.pack(fill="x", padx=16, pady=(6, 0))
    aviso = ctk.CTkLabel(dialogo, text="", anchor="w", text_color=tema.cor_par("sucesso"))
    aviso.pack(fill="x", padx=16)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=(4, 14))

    def escolhida():
        marcado = tabela.selection()
        return por_grupo.get(marcado[0]) if marcado else None

    def escolher(grupo=None):
        """Marca o grupo (ou fica com a linha que você clicou) e mostra a pretensão sugerida dele."""
        if grupo:
            tabela.selection_set(grupo)
        faixa = escolhida()
        sugestao.configure(text=faixa_salarial.frase_da_pretensao(faixa) if faixa else ("Escolha um cargo na tabela." if lista else faixa_salarial.SEM_ANUNCIOS))
        botao.configure(state="normal" if faixa else "disabled")
        aviso.configure(text="")

    def copiar():
        faixa = escolhida()
        if not faixa:
            return
        texto = faixa_salarial.pretensao(faixa)
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        aviso.configure(text=f"✔ Copiado: {texto}")

    botao = ctk.CTkButton(barra, text="Copiar pretensão sugerida", width=220, height=34, command=copiar)
    botao.pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    tabela.bind("<<TreeviewSelect>>", lambda e: escolher())
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    escolher(max(lista, key=lambda f: f["n"])["grupo"] if lista else None)  # Começa no grupo com mais anúncios
    return {"dialogo": dialogo, "tabela": tabela, "sugestao": sugestao, "aviso": aviso, "botao": botao, "escolher": escolher, "copiar": copiar}
