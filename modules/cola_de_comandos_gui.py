"""Janela da Cola de comandos de TI, com duas abas: Consultar (a busca filtra na hora, a lista mostra o comando e o que ele faz, o painel mostra o
exemplo e o cuidado e dois botões copiam o comando ou o exemplo) e Treinar (o que o comando faz, 4 opções, a explicação na hora e o placar).
O app só mostra e copia texto: nada aqui executa comando. A lógica está em cola_de_comandos."""
import customtkinter as ctk

import modules.cola_de_comandos as cola
import modules.ui_tema as tema

VERDE, VERMELHO = "#15803d", "#b91c1c"  # Fixas, com texto branco: servem nos dois modos (claro e escuro)
AJUDA_CONSULTAR = ("Digite o nome do comando ou o que você quer fazer (ex.: ip, porta, apagar, pasta). O que está entre <sinais> é o valor que você troca. "
                   "Os exemplos usam nomes de mentira (/tmp/teste, C:\\teste, projeto-teste) para nada ser apagado se você copiar sem ler. "
                   "O app só mostra e copia o texto: nunca executa nada.")
AJUDA_TREINAR = ("Leia o que o comando faz e escolha qual é ele. O que você errar volta daqui a poucas perguntas. O placar desta sessão zera quando você fecha a "
                 "janela; o total de sempre fica guardado neste computador.")


def _quantos(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _aba_consultar(aba, dialogo, mono):
    estado = {"atual": None}
    aba.grid_columnconfigure(0, weight=1)
    aba.grid_rowconfigure(2, weight=1)
    tema.texto_ajuda(aba, AJUDA_CONSULTAR, wraplength=900).grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 6))
    topo = ctk.CTkFrame(aba, fg_color="transparent")
    topo.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8)
    ctk.CTkLabel(topo, text="🔎 Buscar:").pack(side="left")
    texto_busca = ctk.StringVar(master=dialogo)
    busca = ctk.CTkEntry(topo, textvariable=texto_busca, width=320)
    busca.pack(side="left", padx=(6, 8))
    categoria = ctk.CTkOptionMenu(topo, values=[cola.TODAS, *cola.CATEGORIAS], width=150, command=lambda _valor: atualizar())
    categoria.pack(side="left")
    contagem = ctk.CTkLabel(topo, text="", anchor="w")
    contagem.pack(side="left", padx=12)
    quadro, tabela = tema.criar_tabela(aba, {"Categoria": 90, "Comando": 210, "O que faz": 250}, altura=11)  # Cresce junto com a janela: só o mínimo conta aqui
    quadro.grid(row=2, column=0, sticky="nsew", padx=(8, 6), pady=8)
    painel = ctk.CTkFrame(aba, fg_color="transparent")
    painel.grid(row=2, column=1, sticky="nsew", padx=(6, 8), pady=8)
    tema.titulo_secao(painel, "Comando").pack(fill="x")
    caixa_comando = ctk.CTkTextbox(painel, height=60, wrap="word", font=mono, state="disabled")
    caixa_comando.pack(fill="x")
    tema.titulo_secao(painel, "O que faz").pack(fill="x", pady=(8, 0))
    faz = ctk.CTkLabel(painel, text="", wraplength=320, justify="left", anchor="w")
    faz.pack(fill="x")
    tema.titulo_secao(painel, "Exemplo").pack(fill="x", pady=(8, 0))
    caixa_exemplo = ctk.CTkTextbox(painel, height=70, wrap="word", font=mono, state="disabled")
    caixa_exemplo.pack(fill="x")
    cuidado = ctk.CTkLabel(painel, text="", wraplength=320, justify="left", anchor="w", font=tema.fonte(13, True), text_color=tema.cor_par("aviso"))
    cuidado.pack(fill="x", pady=(8, 0))
    barra = ctk.CTkFrame(painel, fg_color="transparent")
    barra.pack(fill="x", pady=(10, 0))
    botao_comando = ctk.CTkButton(barra, text="📋 Copiar o comando", width=150, command=lambda: copiar("comando"))
    botao_comando.pack(side="left")
    botao_exemplo = ctk.CTkButton(barra, text="📋 Copiar o exemplo", width=150, command=lambda: copiar("exemplo"))
    botao_exemplo.pack(side="left", padx=(8, 0))
    aviso = ctk.CTkLabel(painel, text="", anchor="w", text_color=tema.cor_par("sucesso"))
    aviso.pack(fill="x", pady=(6, 0))

    def preencher(caixa, texto):
        caixa.configure(state="normal")
        caixa.delete("1.0", "end")
        caixa.insert("1.0", texto)
        caixa.configure(state="disabled")  # Só leitura, mas dá para selecionar e copiar um pedaço

    def mostrar(c):
        """O painel do comando `c` (ou vazio, com None)."""
        estado["atual"] = c
        preencher(caixa_comando, c.comando if c else "")
        preencher(caixa_exemplo, c.exemplo if c else "")
        faz.configure(text=c.faz if c else "")
        cuidado.configure(text=f"⚠ {c.cuidado}" if c and c.cuidado else "")
        aviso.configure(text="")
        for botao in (botao_comando, botao_exemplo):
            botao.configure(state="normal" if c else "disabled")

    def selecionar(id_do_comando):
        tabela.selection_set(id_do_comando)
        tabela.focus(id_do_comando)
        tabela.see(id_do_comando)
        mostrar(cola.comando(id_do_comando))

    def ao_selecionar(_evento=None):
        marcado = tabela.selection()
        if marcado:
            mostrar(cola.comando(marcado[0]))

    def atualizar():
        """Refaz a lista com o que está digitado e na categoria escolhida; o primeiro resultado já aparece no painel."""
        digitado = texto_busca.get().strip()
        achados = cola.buscar(digitado, categoria.get())
        tabela.delete(*tabela.get_children())
        for c in achados:
            tabela.insert("", "end", iid=c.id, values=(c.categoria, c.comando, c.faz))
        if achados:
            contagem.configure(text=f"{len(achados)} de {len(cola.COMANDOS)} comandos")
            selecionar(achados[0].id)
        else:
            contagem.configure(text=f"Nenhum comando combina com “{digitado}”. Tente outra palavra.")
            mostrar(None)

    def escolher_categoria(nome):
        categoria.set(nome)
        atualizar()

    def copiar(campo):
        c = estado["atual"]
        if c is None:
            return
        dialogo.clipboard_clear()
        dialogo.clipboard_append(getattr(c, campo))
        aviso.configure(text=f"✔ {'Comando' if campo == 'comando' else 'Exemplo'} copiado")

    texto_busca.trace_add("write", lambda *_: atualizar())
    tabela.bind("<<TreeviewSelect>>", ao_selecionar)
    atualizar()
    busca.focus_set()
    return {"busca": busca, "texto_busca": texto_busca, "categoria": categoria, "contagem": contagem, "tabela": tabela, "comando": caixa_comando,
            "faz": faz, "exemplo": caixa_exemplo, "cuidado": cuidado, "botao_comando": botao_comando, "botao_exemplo": botao_exemplo,
            "aviso_copia": aviso, "atualizar": atualizar, "escolher_categoria": escolher_categoria, "selecionar": selecionar, "copiar": copiar,
            "ao_selecionar": ao_selecionar}


def _aba_treinar(aba, mono):
    sessao = cola.Sessao()
    estado = {"pergunta": None, "resultado": None}
    tema.texto_ajuda(aba, AJUDA_TREINAR, wraplength=900).pack(fill="x", padx=8, pady=(4, 6))
    cartao = ctk.CTkFrame(aba, corner_radius=12, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao.pack(fill="x", padx=8, pady=(0, 8))
    categoria = ctk.CTkLabel(cartao, text="", text_color=tema.cor_par("texto_secundario"), font=tema.fonte(12), anchor="w")
    categoria.pack(fill="x", padx=16, pady=(12, 0))
    pergunta = ctk.CTkLabel(cartao, text="", font=tema.fonte(18, True), wraplength=860, justify="left", anchor="w")
    pergunta.pack(fill="x", padx=16, pady=(2, 14))
    # Embaixo antes do resto: com pouca altura, quem encolhe é a explicação, e o botão Próxima não sai da tela
    rodape = ctk.CTkFrame(aba, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", padx=8, pady=(0, 4))
    seguinte = ctk.CTkButton(rodape, text="Próxima ▶", width=130, state="disabled", command=lambda: proxima())
    seguinte.pack(side="left")
    placar = ctk.CTkLabel(rodape, text="", anchor="w", font=tema.fonte(13, True))
    placar.pack(side="left", padx=16)
    total = ctk.CTkLabel(rodape, text="", anchor="e", text_color=tema.cor_par("texto_secundario"))
    total.pack(side="right")
    opcoes = []
    for posicao in range(cola.OPCOES):
        botao = ctk.CTkButton(aba, text="", anchor="w", height=40, font=mono, command=lambda p=posicao: escolher(p))
        botao.pack(fill="x", padx=8, pady=3)
        opcoes.append(botao)
    cores_padrao = (opcoes[0].cget("fg_color"), opcoes[0].cget("hover_color"))
    veredito = ctk.CTkLabel(aba, text="", wraplength=860, justify="left", anchor="w", font=tema.fonte(16, True))
    veredito.pack(fill="x", padx=8, pady=(8, 0))
    explicacao = ctk.CTkLabel(aba, text="", wraplength=860, justify="left", anchor="nw", font=tema.fonte(13))
    explicacao.pack(fill="both", expand=True, padx=8, pady=(2, 0))

    def atualizar_placares():
        placar.configure(text=f"Nesta sessão: {_quantos(sessao.acertos, 'acerto', 'acertos')} e {_quantos(sessao.erros, 'erro', 'erros')}")
        total.configure(text=cola.texto_total())

    def proxima():
        p = estado["pergunta"] = sessao.proxima()
        estado["resultado"] = None
        categoria.configure(text=f"{p.comando.categoria}  •  Qual comando faz isto?")
        pergunta.configure(text=p.comando.faz)
        for botao, c in zip(opcoes, p.opcoes):
            botao.configure(text=c.comando, fg_color=cores_padrao[0], hover_color=cores_padrao[1])
        veredito.configure(text="Escolha uma das opções.", text_color=tema.cor_par("texto_secundario"))
        explicacao.configure(text="")
        seguinte.configure(state="disabled")

    def escolher(posicao):
        """Confere a opção escolhida e mostra certo ou errado com a explicação. Depois da resposta, outro clique não conta de novo."""
        p = estado["pergunta"]
        if p is None or estado["resultado"] is not None:
            return None
        r = estado["resultado"] = sessao.responder(posicao)
        for i, botao in enumerate(opcoes):
            if i == p.certa or i == posicao:
                cor = VERDE if i == p.certa else VERMELHO
                botao.configure(fg_color=cor, hover_color=cor)  # Sem mudar de cor ao passar o mouse
        linhas = [f"Exemplo: {r.certo.exemplo}"]
        if r.certo.cuidado:
            linhas.append(f"⚠ {r.certo.cuidado}")
        if not r.acertou:
            linhas.append(f"O que você escolheu ({r.escolhido.comando}): {r.escolhido.faz}")
            linhas.append("Este comando volta daqui a pouco para você tentar de novo.")
        veredito.configure(text="✔ Certo!" if r.acertou else f"✘ Não foi esse. O certo é: {r.certo.comando}",
                           text_color=tema.cor_par("sucesso" if r.acertou else "erro"))
        explicacao.configure(text="\n".join(linhas))
        seguinte.configure(state="normal")
        atualizar_placares()
        return r

    atualizar_placares()
    proxima()
    return {"sessao": sessao, "estado": estado, "categoria_da_pergunta": categoria, "pergunta": pergunta, "opcoes": opcoes, "veredito": veredito,
            "explicacao": explicacao, "seguinte": seguinte, "placar": placar, "total": total, "proxima": proxima, "escolher": escolher}


def abrir(root):
    dialogo = tema.criar_dialogo(root, "📋 Cola de comandos de TI", 980, 680)
    mono = ctk.CTkFont(family="Consolas", size=13)
    abas = ctk.CTkTabview(dialogo)
    abas.pack(fill="both", expand=True, padx=12, pady=(6, 4))
    refs = {"dialogo": dialogo, "abas": abas}
    refs.update(_aba_consultar(abas.add("Consultar"), dialogo, mono))
    refs.update(_aba_treinar(abas.add("Treinar"), mono))
    ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return refs
