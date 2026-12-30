"""Janela do Praticar terminal Linux: lista de missões (com estrelas), história e objetivo, um terminal SIMULADO (área só de leitura e linha de comando com
histórico pelas setas), dicas, solução e recomeço. A lógica (sistema de arquivos de mentira, comandos, missões e correção) está em terminal_linux; nada aqui
roda no computador."""
import customtkinter as ctk

import modules.terminal_linux as tl
import modules.ui_tema as tema

COR_DO_NIVEL = {1: "sucesso", 2: "selecao", 3: "aviso", 4: "erro"}
SOLUCAO = "👁 Ver uma solução"
SOLUCAO_CONFIRMAR = "👁 Clique de novo para ver"
ORIENTACAO = "Digite um comando na linha de baixo e aperte Enter. Setas para cima e para baixo repetem comandos antigos. Se travar, use 💡 Dica."


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🐧 Praticar terminal Linux", 940, 700)
    mono = ctk.CTkFont(family="Consolas", size=13)
    estado = {"id": None, "armado": False, "cursor": None, "ajuda": None}
    sessoes, botoes = {}, {}  # Uma sessão por missão enquanto a janela está aberta (trocar de missão não perde o que foi feito) e o botão de cada uma

    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.pack(fill="x", padx=16, pady=(12, 4))
    contador = ctk.CTkLabel(topo, text="", font=tema.fonte(13, True))
    contador.pack(side="right")
    ctk.CTkButton(topo, text="Fechar", width=80, command=dialogo.destroy).pack(side="right", padx=(0, 14))
    tema.texto_ajuda(topo, tl.AVISO, wraplength=620).pack(side="left")

    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(0, weight=1)
    lista = ctk.CTkScrollableFrame(corpo, width=250)
    lista.grid(row=0, column=0, sticky="ns", padx=(0, 12))
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew")

    cabecalho = ctk.CTkFrame(direita, fg_color="transparent")
    cabecalho.pack(fill="x")
    titulo = ctk.CTkLabel(cabecalho, text="", font=tema.fonte(16, True), anchor="w")
    titulo.pack(side="left")
    nivel = tema.criar_badge(cabecalho, "", "selecao")
    nivel.pack(side="left", padx=10)
    ctk.CTkButton(cabecalho, text="❓ Comandos aceitos", width=150, command=lambda: ver_comandos()).pack(side="right")
    historia = ctk.CTkLabel(direita, text="", wraplength=640, justify="left", anchor="w", font=tema.fonte(13))
    historia.pack(fill="x", pady=(6, 2))
    objetivo = ctk.CTkLabel(direita, text="", wraplength=640, justify="left", anchor="w", font=tema.fonte(13, True))
    objetivo.pack(fill="x", pady=(0, 6))
    terminal = ctk.CTkTextbox(direita, height=150, font=mono, wrap="word", fg_color=("#1E1E1E", "#101010"), text_color="#D4D4D4", state="disabled")
    terminal.pack(fill="both", expand=True)
    barra_comando = ctk.CTkFrame(direita, fg_color="transparent")
    barra_comando.pack(fill="x", pady=(6, 0))
    rotulo_prompt = ctk.CTkLabel(barra_comando, text="", font=mono, anchor="w")
    rotulo_prompt.pack(side="left", padx=(0, 6))
    linha = ctk.CTkEntry(barra_comando, font=mono, placeholder_text="digite o comando aqui")
    linha.pack(side="left", fill="x", expand=True)
    ctk.CTkButton(barra_comando, text="Executar", width=90, command=lambda: executar()).pack(side="left", padx=(8, 0))
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x", pady=6)
    ctk.CTkButton(barra, text="💡 Dica", width=120, command=lambda: dica()).pack(side="left", padx=(0, 8))
    botao_solucao = ctk.CTkButton(barra, text=SOLUCAO, width=190, command=lambda: ver_solucao())
    botao_solucao.pack(side="left", padx=(0, 8))
    ctk.CTkButton(barra, text="🔄 Recomeçar", width=130, command=lambda: recomecar()).pack(side="left", padx=(0, 8))
    mensagem = ctk.CTkLabel(direita, text="", wraplength=640, justify="left", anchor="w")
    mensagem.pack(fill="x")
    banner = ctk.CTkFrame(direita, corner_radius=10, fg_color=tema.cor_par("sucesso"))
    texto_banner = ctk.CTkLabel(banner, text="", text_color=tema.TEXTO_SOBRE_COR, font=tema.fonte(14, True), anchor="w")
    texto_banner.pack(side="left", padx=12, pady=8)
    botao_proxima = ctk.CTkButton(banner, text="", width=220, command=lambda: escolher(tl.proxima(estado["id"]).id))

    def sessao():
        return sessoes[estado["id"]]

    def dizer(texto, cor="texto"):
        mensagem.configure(text=texto, text_color=tema.cor_par(cor))

    def escrever(texto):
        terminal.configure(state="normal")
        terminal.insert("end", texto)
        terminal.see("end")
        terminal.configure(state="disabled")

    def redesenhar_terminal():
        terminal.configure(state="normal")
        terminal.delete("1.0", "end")
        terminal.configure(state="disabled")
        escrever("".join(l + "\n" for l in sessao().terminal))

    def desarmar():
        estado["armado"] = False
        botao_solucao.configure(text=SOLUCAO)

    def esconder_banner():
        banner.pack_forget()

    def mostrar_banner(estrelas):
        proxima = tl.proxima(estado["id"])
        texto_banner.configure(text=f"🎉 Missão cumprida! {tl.texto_de_estrelas(estrelas)}" + ("" if proxima else "  Foi a última missão!"))
        botao_proxima.pack_forget()
        if proxima:
            botao_proxima.configure(text=f"Próxima: {proxima.titulo} ▶")
            botao_proxima.pack(side="right", padx=12, pady=6)
        banner.pack(fill="x", pady=(0, 6), before=terminal)

    def atualizar_lista():
        for numero, m in enumerate(tl.MISSOES, 1):
            botoes[m.id].configure(text=f"{tl.texto_de_estrelas(tl.estrelas_de(m.id))} {numero}. {m.titulo}")
        contador.configure(text=f"{tl.resolvidas()} de {len(tl.MISSOES)} missões · {tl.total_de_estrelas()} de {3 * len(tl.MISSOES)} ★")

    def executar():
        """Roda a linha digitada (já com a conferência da missão) e devolve o que apareceu no terminal."""
        s, texto = sessao(), linha.get()
        linha.delete(0, "end")
        estado["cursor"] = None
        desarmar()
        novas = s.executar(texto)
        if novas:
            escrever(novas + "\n")
            rotulo_prompt.configure(text=s.prompt())
            estrelas = s.verificar()
            if estrelas:
                mostrar_banner(estrelas)
                atualizar_lista()
        return novas

    def historico(passo):
        """Seta para cima (-1) e para baixo (+1): troca o texto da linha pelo comando anterior ou seguinte."""
        comandos, posicao = sessao().historico, estado["cursor"]
        if not comandos or (posicao is None and passo > 0):
            return "break"
        posicao = len(comandos) - 1 if posicao is None else posicao + passo
        estado["cursor"] = None if posicao >= len(comandos) else max(posicao, 0)
        linha.delete(0, "end")
        if estado["cursor"] is not None:
            linha.insert(0, comandos[estado["cursor"]])
        return "break"

    def dica():
        desarmar()
        n, texto = sessao().dica()
        dizer(f"💡 Dica {n} de {tl.MAX_DICAS}: {texto}" + ("\n(É a última dica. Se quiser, veja uma solução.)" if n == tl.MAX_DICAS else ""))
        return n

    def ver_solucao():
        if not estado["armado"]:  # Primeiro clique só avisa: a solução entrega a resposta e deixa a missão com 1 estrela
            estado["armado"] = True
            botao_solucao.configure(text=SOLUCAO_CONFIRMAR)
            dizer("Ver a solução entrega a resposta e a missão passa a valer 1 estrela. Clique de novo em “Ver uma solução” para confirmar, ou continue tentando.", "aviso")
            return None
        desarmar()
        linhas = sessao().solucao()
        dizer("Uma solução (digite no terminal, uma linha por vez):\n" + "\n".join(f"   {l}" for l in linhas))
        return linhas

    def recomecar():
        desarmar()
        s = sessao()
        s.recomecar()
        redesenhar_terminal()
        rotulo_prompt.configure(text=s.prompt())
        esconder_banner()
        dizer("Recomeçou do sistema de arquivos limpo. As dicas que você já viu continuam contando nas estrelas.", "texto_secundario")
        linha.focus_set()

    def ver_comandos():
        janela = estado["ajuda"]
        if janela is not None and janela.winfo_exists():  # Um clique a mais traz a mesma janela para a frente
            janela.lift()
            return janela
        janela = estado["ajuda"] = tema.criar_dialogo(dialogo, "❓ Comandos aceitos neste treino", 760, 640)
        texto = ctk.CTkTextbox(janela, font=mono, wrap="word")
        texto.pack(fill="both", expand=True, padx=12, pady=12)
        texto.insert("1.0", tl.texto_de_ajuda())
        texto.configure(state="disabled")
        janela.bind("<Escape>", lambda e: janela.destroy())
        return janela

    def escolher(missao_id):
        desarmar()
        m = tl.missao(missao_id)
        if estado["id"] is not None:
            botoes[estado["id"]].configure(fg_color="transparent")
        estado["id"], estado["cursor"] = m.id, None
        if m.id not in sessoes:
            sessoes[m.id] = tl.Sessao(m.id)
        s = sessoes[m.id]
        botoes[m.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=m.titulo)
        nivel.configure(text=f"  {tl.NOMES_DOS_NIVEIS[m.nivel]}  ", fg_color=tema.cor_par(COR_DO_NIVEL[m.nivel]))
        historia.configure(text=m.historia)
        objetivo.configure(text="🎯 Objetivo: " + m.objetivo)
        redesenhar_terminal()
        rotulo_prompt.configure(text=s.prompt())
        linha.delete(0, "end")
        if s.resolvida:
            mostrar_banner(s.estrelas())
        else:
            esconder_banner()
        dizer(ORIENTACAO, "texto_secundario")
        linha.focus_set()

    for numero_do_nivel, nome in tl.NOMES_DOS_NIVEIS.items():
        ctk.CTkLabel(lista, text=nome, font=tema.fonte(12, True), text_color=tema.cor_par("texto_secundario"), anchor="w").pack(fill="x", padx=6, pady=(8, 2))
        for m in (m for m in tl.MISSOES if m.nivel == numero_do_nivel):
            botoes[m.id] = ctk.CTkButton(lista, text="", anchor="w", height=30, fg_color="transparent", text_color=tema.cor_par("texto"),
                                         hover_color=tema.cor_par("nav_ativo"), command=lambda i=m.id: escolher(i))
            botoes[m.id].pack(fill="x", pady=1)
    linha.bind("<Return>", lambda e: executar())
    linha.bind("<Up>", lambda e: historico(-1))
    linha.bind("<Down>", lambda e: historico(1))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    atualizar_lista()
    escolher(next((m.id for m in tl.MISSOES if tl.estrelas_de(m.id) == 0), tl.MISSOES[0].id))  # Continua de onde parou
    return {"dialogo": dialogo, "botoes": botoes, "escolher": escolher, "linha": linha, "executar": executar, "historico": historico, "dica": dica,
            "ver_solucao": ver_solucao, "botao_solucao": botao_solucao, "recomecar": recomecar, "ver_comandos": ver_comandos, "terminal": terminal,
            "mensagem": mensagem, "banner": banner, "texto_banner": texto_banner, "botao_proxima": botao_proxima, "contador": contador, "titulo": titulo,
            "nivel": nivel, "historia": historia, "objetivo": objetivo, "rotulo_prompt": rotulo_prompt, "sessoes": sessoes}
