"""Janela do Inglês para TI, com duas abas: o vocabulário do dia (um cartão por vez: você vê o termo, clica em Mostrar e diz se acertou) e as
perguntas de entrevista em inglês, com a tradução, um esqueleto de resposta para completar com a sua história e uma dica. Sem IA e sem internet."""
import customtkinter as ctk

import modules.ingles_ti as ingles
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 440  # Das frases: a janela de 780 de largura menos a lista de perguntas


def _aba_vocabulario(aba):
    estado = {"cartao": None, "ultimo": None}
    faltam = ctk.CTkLabel(aba, text="", font=tema.fonte(15, True), anchor="w")
    faltam.pack(fill="x", padx=8, pady=(6, 0))
    tema.texto_ajuda(aba, "Veja o termo em inglês, tente lembrar o que ele significa e clique em Mostrar. O que você erra volta hoje; o que acerta "
                          "volta em 1, 3, 7 e 14 dias. São até 10 cartões por dia, com no máximo 5 novos.", wraplength=700).pack(fill="x", padx=8)
    cartao = ctk.CTkFrame(aba, corner_radius=12, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao.pack(fill="x", padx=8, pady=10)
    categoria = ctk.CTkLabel(cartao, text="", text_color=tema.cor_par("texto_secundario"), font=tema.fonte(12), anchor="w")
    categoria.pack(fill="x", padx=16, pady=(12, 0))
    termo = ctk.CTkLabel(cartao, text="", font=tema.fonte(28, True), wraplength=680, justify="left", anchor="w")
    termo.pack(fill="x", padx=16, pady=(2, 6))
    significado = ctk.CTkLabel(cartao, text="", font=tema.fonte(16), wraplength=680, justify="left", anchor="w")
    significado.pack(fill="x", padx=16)
    exemplo = ctk.CTkLabel(cartao, text="", font=tema.fonte(14), text_color=tema.cor_par("texto_secundario"), wraplength=680, justify="left", anchor="w")
    exemplo.pack(fill="x", padx=16, pady=(4, 14))
    barra = ctk.CTkFrame(aba, fg_color="transparent")
    barra.pack(fill="x", padx=8)
    mostrar = ctk.CTkButton(barra, text="👁 Mostrar o significado", width=190)
    acertei = ctk.CTkButton(barra, text="✔ Acertei", width=110, fg_color="#15803d", hover_color="#166534")
    errei = ctk.CTkButton(barra, text="✘ Errei", width=110, fg_color="#b91c1c", hover_color="#991b1b")
    mostrar.pack(side="left")
    tema.titulo_secao(aba, "Aprendidos por categoria (acertou 3 vezes seguidas)").pack(fill="x", padx=8, pady=(16, 2))
    aprendidos = ctk.CTkLabel(aba, text="", justify="left", anchor="w")
    aprendidos.pack(fill="x", padx=8)

    def proximo():
        acertei.pack_forget()
        errei.pack_forget()
        significado.configure(text="")
        exemplo.configure(text="")
        fila = ingles.sessao()
        faltam.configure(text=f"{'falta' if len(fila) == 1 else 'faltam'} {len(fila)} hoje")
        aprendidos.configure(text="\n".join(f"{c}: {a} de {t}" for c, (a, t) in ingles.aprendidos_por_categoria().items()))
        # O que acabou de sair não volta na hora, a não ser que não tenha mais nada na fila
        c = next((t for t in fila if t[0] != estado["ultimo"]), fila[0] if fila else None)
        estado["cartao"] = c
        categoria.configure(text=c[3] if c else "")
        termo.configure(text=c[0] if c else "🎉 Por hoje é só!")
        if c is None:
            significado.configure(text="Volte amanhã: os cartões que você acertou voltam nos dias certos e entram cartões novos.")
        mostrar.configure(state="normal" if c else "disabled")

    def ver_significado():
        c = estado["cartao"]
        if not c:
            return
        significado.configure(text=c[1])
        exemplo.configure(text=f"Exemplo: {c[2]}")
        mostrar.configure(state="disabled")
        acertei.pack(side="left", padx=(8, 0))
        errei.pack(side="left", padx=(8, 0))

    def responder(acertou):
        c = estado["cartao"]
        if c:
            ingles.responder(c[0], acertou)
            estado["ultimo"] = c[0]
        proximo()

    mostrar.configure(command=ver_significado)
    acertei.configure(command=lambda: responder(True))
    errei.configure(command=lambda: responder(False))
    proximo()
    return {"faltam": faltam, "categoria": categoria, "termo": termo, "significado": significado, "exemplo": exemplo, "mostrar": mostrar,
            "acertei": acertei, "errei": errei, "aprendidos": aprendidos, "estado": estado, "proximo": proximo}


def _aba_frases(aba, dialogo):
    estado = {"posicao": None}
    rascunhos = {}  # O que você digitou em cada pergunta, só enquanto a janela está aberta: o app não guarda o texto
    aba.grid_columnconfigure(1, weight=1)
    aba.grid_rowconfigure(0, weight=1)
    lista = tema.criar_listbox(aba, altura=16, width=34)
    lista.grid(row=0, column=0, sticky="ns", padx=(8, 6), pady=8)
    for frase in ingles.FRASES:
        lista.insert("end", frase[0])
    painel = ctk.CTkFrame(aba, fg_color="transparent")
    painel.grid(row=0, column=1, sticky="nsew", padx=(6, 8), pady=8)
    pergunta = ctk.CTkLabel(painel, text="", font=tema.fonte(16, True), wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    pergunta.pack(fill="x")
    traducao = ctk.CTkLabel(painel, text="", text_color=tema.cor_par("texto_secundario"), wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    traducao.pack(fill="x", pady=(2, 8))
    tema.texto_ajuda(painel, "Troque o que está entre [colchetes] pelo que é verdade na sua história: o app não inventa experiência. "
                             "O que você escrever aqui não é guardado; copie antes de fechar.", wraplength=LARGURA_DO_TEXTO).pack(fill="x")
    esqueleto = ctk.CTkTextbox(painel, height=190, wrap="word", font=tema.fonte(13))
    esqueleto.pack(fill="x", pady=6)
    dica = ctk.CTkLabel(painel, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    dica.pack(fill="x")
    barra = ctk.CTkFrame(painel, fg_color="transparent")
    barra.pack(fill="x", pady=(8, 0))
    botao = ctk.CTkButton(barra, text="📋 Copiar o esqueleto", width=170, command=lambda: copiar())
    botao.pack(side="left")
    aviso = ctk.CTkLabel(barra, text="", text_color=tema.cor_par("sucesso"), anchor="w")
    aviso.pack(side="left", padx=10)

    def escolher(posicao=None):
        """Mostra a pergunta marcada na lista (ou a de `posicao`, quando dada)."""
        if posicao is not None:
            lista.selection_clear(0, "end")
            lista.selection_set(posicao)
        marcado = lista.curselection()
        if not marcado or marcado[0] == estado["posicao"]:
            return
        if estado["posicao"] is not None:
            rascunhos[estado["posicao"]] = esqueleto.get("1.0", "end").strip()
        estado["posicao"] = marcado[0]
        frase = ingles.FRASES[marcado[0]]
        pergunta.configure(text=frase[0])
        traducao.configure(text=frase[1])
        esqueleto.delete("1.0", "end")
        esqueleto.insert("1.0", rascunhos.get(marcado[0], frase[2]))
        dica.configure(text=f"💡 {frase[3]}")
        aviso.configure(text="")

    def copiar():
        texto = esqueleto.get("1.0", "end").strip()
        if not texto:
            return
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        aviso.configure(text="✔ Copiado")

    lista.bind("<<ListboxSelect>>", lambda e: escolher())
    escolher(0)
    return {"lista": lista, "pergunta": pergunta, "traducao": traducao, "esqueleto": esqueleto, "dica": dica, "botao_copiar": botao,
            "aviso_copia": aviso, "escolher": escolher, "copiar": copiar}


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🌐 Inglês para TI", 780, 680)
    abas = ctk.CTkTabview(dialogo)
    abas.pack(fill="both", expand=True, padx=12, pady=(6, 4))
    refs = {"dialogo": dialogo, "abas": abas}
    refs.update(_aba_vocabulario(abas.add("Vocabulário")))
    refs.update(_aba_frases(abas.add("Frases de entrevista"), dialogo))
    ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return refs
