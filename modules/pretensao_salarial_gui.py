"""Janela "Pretensão e contraproposta": à esquerda o cargo, o regime, a faixa que você viu (com o botão "Usar a faixa do app"), o piso, a proposta e
as caixinhas dos benefícios; à direita a faixa para dizer, a comparação, a contraproposta, a conta passo a passo e os textos prontos com botões
Copiar (dá para completar o [preencha: ...] na própria caixa antes de copiar). A conta está em pretensao_salarial. No banco do app ficam só os
últimos campos digitados; o salário atual nunca é guardado."""
import customtkinter as ctk

import modules.pretensao_salarial as ps
import modules.ui_tema as tema

TITULO = "🏷 Pretensão e contraproposta"
ESCOLHA = "Escolha o cargo…"
LARGURA_DO_TEXTO = 480  # Da coluna da direita (janela de 940, menos os campos e as margens)
DICA = ("Escolha o cargo, escreva o seu piso (o menos que você aceita) ou a mediana da faixa que você viu e aperte Calcular. O app só usa os números "
        "que você escrever ou os da Faixa salarial dele: sem eles, não inventa nada.")
SEM_TEXTOS = "Aperte Calcular para ver os textos prontos."
SEM_LISTA = "Aperte Calcular: a lista mostra só o que a proposta ainda não tem, pelas caixinhas marcadas na hora do Calcular."
LINHAS_DA_CAIXA = 62  # Letras por linha de uma caixa de texto de 480 de largura, para calcular a altura


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _preencher(entrada, texto):
    entrada.delete(0, "end")
    entrada.insert(0, texto)


def _altura(texto):
    """Altura da caixa para mostrar o texto inteiro sem rolar (até 260)."""
    linhas = sum(max(1, -(-len(linha) // LINHAS_DA_CAIXA)) for linha in texto.split("\n"))
    return min(260, 20 * linhas + 14)


def abrir(root):
    dialogo = tema.criar_dialogo(root, TITULO, 940, 700)
    nomes = {c.nome: c.id for c in ps.CARGOS}
    estado = {"resultado": None}
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(10, 4))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(0, weight=1)
    esquerda = ctk.CTkFrame(corpo, fg_color="transparent")
    esquerda.grid(row=0, column=0, sticky="nw", padx=(0, 14))
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew")

    # --- Os campos ---
    def linha(pai=esquerda, **pack):
        quadro = ctk.CTkFrame(pai, fg_color="transparent")
        quadro.pack(fill="x", **({"pady": 2} | pack))
        return quadro

    entradas = {}

    def trio(*campos):
        """Três entradas lado a lado, cada uma com o nome em cima."""
        quadro = linha()
        for nome, rotulo in campos:
            coluna = ctk.CTkFrame(quadro, fg_color="transparent")
            coluna.pack(side="left", padx=(0, 8))
            ctk.CTkLabel(coluna, text=rotulo, anchor="w", font=tema.fonte(11)).pack(fill="x")
            entradas[nome] = ctk.CTkEntry(coluna, width=112)
            entradas[nome].pack()
            entradas[nome].bind("<Return>", lambda e: calcular())

    topo = linha()
    ctk.CTkLabel(topo, text="Cargo", width=60, anchor="w").pack(side="left")
    cargo = ctk.CTkOptionMenu(topo, values=[ESCOLHA, *nomes], width=250, dynamic_resizing=False)
    cargo.pack(side="left")
    cargo.set(ESCOLHA)
    topo = linha()
    ctk.CTkLabel(topo, text="Regime", width=60, anchor="w").pack(side="left")
    regime = ctk.CTkSegmentedButton(topo, values=list(ps.REGIMES))
    regime.pack(side="left")
    regime.set(ps.CLT)
    tema.titulo_secao(esquerda, "A faixa que você viu (R$ por mês)").pack(fill="x", pady=(8, 0))
    trio(("minimo", "Mínimo"), ("mediana", "Mediana"), ("maximo", "Máximo"))
    barra_faixa = linha()
    botao_faixa = ctk.CTkButton(barra_faixa, text="📊 Usar a faixa do app", width=170, command=lambda: usar_faixa())
    botao_faixa.pack(side="left")
    aviso_faixa = tema.texto_ajuda(esquerda, "", wraplength=380)
    aviso_faixa.pack(fill="x")
    tema.titulo_secao(esquerda, "Seus números (R$ por mês)").pack(fill="x", pady=(8, 0))
    trio(("piso", "Piso"), ("atual", "Salário atual"), ("proposta", "Proposta"))
    tema.texto_ajuda(esquerda, "Piso é o menos que você aceita. Ele e o salário atual não vão para nenhum texto pronto, e o salário atual nem fica guardado.",
                     wraplength=380).pack(fill="x")
    tema.titulo_secao(esquerda, "O que a proposta já tem").pack(fill="x", pady=(8, 0))
    grade = linha()
    variaveis, caixinhas = {}, {}
    for i, b in enumerate(ps.BENEFICIOS):
        variaveis[b.id] = ctk.BooleanVar(value=False)
        caixinhas[b.id] = ctk.CTkCheckBox(grade, text=b.nome, variable=variaveis[b.id], width=190, checkbox_width=18, checkbox_height=18)
        caixinhas[b.id].grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 6), pady=2)
    botoes = linha(pady=(8, 0))
    botao_calcular = ctk.CTkButton(botoes, text="🧮 Calcular", width=110, command=lambda: calcular())
    botao_calcular.pack(side="left")
    botao_limpar = ctk.CTkButton(botoes, text="Limpar", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                 command=lambda: limpar())
    botao_limpar.pack(side="left", padx=8)
    mensagem = ctk.CTkLabel(esquerda, text="", wraplength=380, justify="left", anchor="w")
    mensagem.pack(fill="x", pady=(4, 0))

    # --- O resultado ---
    frase = ctk.CTkLabel(direita, text=DICA, font=tema.fonte(14, True), wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", height=64)
    frase.pack(fill="x", pady=(0, 6))
    abas = ctk.CTkTabview(direita, width=LARGURA_DO_TEXTO, height=440)
    abas.pack(fill="both", expand=True)
    aba_conta, aba_textos, aba_lista = abas.add("Conta"), abas.add("Textos prontos"), abas.add("Além do salário")
    conta = ctk.CTkTextbox(aba_conta, wrap="word", font=tema.fonte(13))
    conta.pack(fill="both", expand=True)
    _escrever(conta, "")
    rolagem = ctk.CTkScrollableFrame(aba_textos, fg_color="transparent")
    rolagem.pack(fill="both", expand=True)
    aviso_textos = tema.texto_ajuda(rolagem, SEM_TEXTOS, wraplength=LARGURA_DO_TEXTO - 40)
    aviso_textos.pack(fill="x")
    lista = ctk.CTkTextbox(aba_lista, wrap="word", font=tema.fonte(13))
    lista.pack(fill="both", expand=True)
    _escrever(lista, SEM_LISTA)
    textos = {}  # id do texto -> os pedaços do quadro dele (criados na primeira vez que o texto aparece)

    def quadro_do_texto(texto):
        if texto.id not in textos:
            quadro = ctk.CTkFrame(rolagem, corner_radius=8, border_width=1, border_color=tema.cor_par("borda"))
            titulo = ctk.CTkLabel(quadro, text="", font=tema.fonte(13, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 60)
            titulo.pack(fill="x", padx=8, pady=(6, 0))
            quando = tema.texto_ajuda(quadro, "", wraplength=LARGURA_DO_TEXTO - 60)
            quando.pack(fill="x", padx=8)
            caixa = ctk.CTkTextbox(quadro, wrap="word", font=tema.fonte(13), height=60)
            caixa.pack(fill="x", padx=8, pady=4)
            barra = ctk.CTkFrame(quadro, fg_color="transparent")
            barra.pack(fill="x", padx=8, pady=(0, 6))
            botao = ctk.CTkButton(barra, text="📋 Copiar", width=100, command=lambda i=texto.id: copiar(i))
            botao.pack(side="left")
            aviso = ctk.CTkLabel(barra, text="", anchor="w")
            aviso.pack(side="left", padx=8)
            textos[texto.id] = {"quadro": quadro, "titulo": titulo, "quando": quando, "caixa": caixa, "botao": botao, "aviso": aviso}
        return textos[texto.id]

    def mostrar(r):
        estado["resultado"] = r
        frase.configure(text=ps.frase_da_faixa(r), text_color=tema.cor_par("texto" if r.faixa else "aviso"))
        _escrever(conta, ps.texto_da_conta(r, com_faixa=False))
        _escrever(lista, ps.texto_do_que_negociar(r))
        aviso_textos.pack_forget()
        for q in textos.values():
            q["quadro"].pack_forget()
        for t in r.textos:
            q = quadro_do_texto(t)
            q["titulo"].configure(text=t.titulo)
            q["quando"].configure(text=t.quando)
            q["caixa"].configure(height=_altura(t.corpo))
            q["caixa"].delete("1.0", "end")
            q["caixa"].insert("1.0", t.corpo)
            q["aviso"].configure(text="")
            q["quadro"].pack(fill="x", pady=4)

    def esconder_resultado():
        estado["resultado"] = None  # Nada de resultado velho ao lado de um valor novo com erro
        frase.configure(text=DICA, text_color=tema.cor_par("texto"))
        _escrever(conta, "")
        _escrever(lista, SEM_LISTA)
        for q in textos.values():
            q["quadro"].pack_forget()
        aviso_textos.pack(fill="x")

    # --- O que os botões fazem ---
    def digitado():
        return {"cargo": nomes.get(cargo.get(), ""), "regime": regime.get(), **{nome: e.get() for nome, e in entradas.items()},
                "beneficios": [b.id for b in ps.BENEFICIOS if variaveis[b.id].get()]}

    def calcular():
        campos = digitado()
        try:
            r = ps.calcular(**campos)
        except ps.ErroPretensao as erro:
            esconder_resultado()
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        ps.salvar_campos(campos)  # Só o que foi lido sem erro (e nunca o salário atual) fica para a próxima vez
        mostrar(r)
        _dizer(mensagem, "")
        return r

    def usar_faixa():
        try:
            valores, aviso = ps.faixa_do_app(nomes.get(cargo.get(), ""))
        except ps.ErroPretensao as erro:
            _dizer(aviso_faixa, f"✘ {erro}", "erro")
            return None
        if valores is None:
            _dizer(aviso_faixa, aviso, "aviso")  # Sem anúncios suficientes: os campos ficam como estavam
            return None
        for nome, valor in valores.items():
            _preencher(entradas[nome], str(valor))
        _dizer(aviso_faixa, aviso)
        return valores

    def limpar():
        cargo.set(ESCOLHA)
        regime.set(ps.CLT)
        for entrada in entradas.values():
            entrada.delete(0, "end")
        for variavel in variaveis.values():
            variavel.set(False)
        ps.apagar_campos()
        esconder_resultado()
        _dizer(aviso_faixa, "")
        _dizer(mensagem, "Campos limpos. O que estava guardado no app também foi apagado.")

    def copiar(id_do_texto):
        """Leva para a área de transferência o que está na caixa (já com o que você completou do [preencha: ...])."""
        q = textos.get(id_do_texto)
        corpo_do_texto = q["caixa"].get("1.0", "end").strip() if q else ""
        if not corpo_do_texto:
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(corpo_do_texto)
        _dizer(q["aviso"], "✔ Copiado", "sucesso")
        return True

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)

    # --- O que ficou da última vez ---
    salvos = ps.campos_salvos()
    if salvos["cargo"]:
        cargo.set(next(c.nome for c in ps.CARGOS if c.id == salvos["cargo"]))
    regime.set(salvos["regime"])
    for nome, entrada in entradas.items():
        _preencher(entrada, salvos.get(nome, ""))  # O salário atual nunca foi guardado: volta vazio
    for id_do_beneficio in salvos["beneficios"]:
        variaveis[id_do_beneficio].set(True)
    entradas["piso"].focus_set()
    return {"dialogo": dialogo, "corpo": corpo, "esquerda": esquerda, "direita": direita, "cargo": cargo, "regime": regime, **entradas,
            "caixinhas": caixinhas, "variaveis": variaveis, "calcular": calcular, "botao_calcular": botao_calcular, "limpar": limpar,
            "botao_limpar": botao_limpar, "usar_faixa": usar_faixa, "botao_faixa": botao_faixa, "aviso_faixa": aviso_faixa, "mensagem": mensagem,
            "frase": frase, "abas": abas, "conta": conta, "lista": lista, "textos": textos, "aviso_textos": aviso_textos, "copiar": copiar,
            "estado": estado, "fechar": fechar, "botao_fechar": botao_fechar}
