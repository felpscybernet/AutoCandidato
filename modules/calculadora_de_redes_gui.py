"""Janela da Calculadora de redes, com 3 abas: Calcular (rede, broadcast, hosts, máscara e binário de um endereço), Dividir em sub-redes
(em partes iguais ou uma para cada setor, o VLSM) e Treinar (exercícios sorteados com a conta passo a passo e um placar). A lógica está
em calculadora_de_redes. Nada do que você escreve aqui vai para o banco: só o placar do treino."""
import customtkinter as ctk

import modules.calculadora_de_redes as redes
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 880  # Da janela de 940, menos as margens
MODO_IGUAIS, MODO_VLSM = "Sub-redes iguais", "Por setor (VLSM)"
LARGURAS = (120, 55, 125, 110, 105, 105, 105, 75)  # Das colunas da tabela, na ordem de redes.CABECALHO


def _escrever(caixa, texto, cor=None):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    if cor:
        caixa.configure(text_color=tema.cor_par(cor))
    caixa.configure(state="disabled")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _copiar(dialogo, texto, aviso, vazio):
    """Leva o texto para a área de transferência e avisa; sem nada para copiar, diz o que fazer."""
    if not texto:
        _dizer(aviso, vazio)
        return False
    dialogo.clipboard_clear()
    dialogo.clipboard_append(texto)
    _dizer(aviso, "✔ Copiado", "sucesso")
    return True


def _aba_calcular(aba, dialogo, mono):
    estado = {"texto": ""}  # O resultado que está na tela: é o que o Copiar leva
    tema.texto_ajuda(aba, "Escreva o endereço com a máscara, de um destes jeitos: 192.168.10.37/26 ou 192.168.10.37 255.255.255.192. "
                          "O que você escreve aqui não é guardado.", wraplength=LARGURA_DO_TEXTO).pack(fill="x", padx=8, pady=(6, 4))
    linha = ctk.CTkFrame(aba, fg_color="transparent")
    linha.pack(fill="x", padx=8)
    entrada = ctk.CTkEntry(linha, width=340, placeholder_text="ex.: 192.168.10.37/26")
    entrada.pack(side="left")
    botao_calcular = ctk.CTkButton(linha, text="🧮 Calcular", width=110, command=lambda: calcular())
    botao_calcular.pack(side="left", padx=8)
    botao_copiar = ctk.CTkButton(linha, text="📋 Copiar o resultado", width=170, command=lambda: copiar())
    botao_copiar.pack(side="left")
    aviso = ctk.CTkLabel(linha, text="", anchor="w")
    aviso.pack(side="left", padx=10)
    mensagem = ctk.CTkLabel(aba, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    mensagem.pack(fill="x", padx=8, pady=(6, 2))
    resultado = ctk.CTkTextbox(aba, font=mono, wrap="word", height=280)  # Pede pouco e cresce junto com a janela (fill + expand)
    resultado.pack(fill="both", expand=True, padx=8, pady=(0, 8))
    resultado.configure(state="disabled")

    def calcular():
        aviso.configure(text="")
        try:
            c = redes.calcular(entrada.get())
        except redes.ErroRede as erro:
            estado["texto"] = ""  # Nada de resultado velho ao lado de um endereço novo com erro
            _escrever(resultado, "")
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        estado["texto"] = redes.texto_do_calculo(c)
        _escrever(resultado, estado["texto"])
        _dizer(mensagem, "")
        return c

    def copiar():
        return _copiar(dialogo, estado["texto"], aviso, "Calcule um endereço primeiro.")

    entrada.bind("<Return>", lambda e: calcular())
    return {"entrada": entrada, "calcular": calcular, "botao_calcular": botao_calcular, "resultado": resultado, "mensagem": mensagem,
            "copiar": copiar, "botao_copiar": botao_copiar, "aviso_copia": aviso, "estado_calcular": estado}


def _aba_dividir(aba, dialogo, mono):
    estado = {"texto": "", "modo": MODO_IGUAIS}  # texto: a tabela que está na tela (é o que o Copiar leva)
    aba.grid_columnconfigure(1, weight=1)
    aba.grid_rowconfigure(2, weight=1)
    tema.texto_ajuda(aba, "Escreva o bloco (192.168.0.0/24 ou 192.168.0.0 255.255.255.0) e escolha: sub-redes do mesmo tamanho, ou uma para cada "
                          "setor, do maior para o menor (VLSM). O que você escreve aqui não é guardado.",
                     wraplength=LARGURA_DO_TEXTO).grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 4))
    esquerda = ctk.CTkFrame(aba, fg_color="transparent")
    esquerda.grid(row=1, column=0, sticky="nw", padx=(8, 6))
    linha = ctk.CTkFrame(esquerda, fg_color="transparent")
    linha.pack(fill="x")
    ctk.CTkLabel(linha, text="Bloco:").pack(side="left")
    bloco = ctk.CTkEntry(linha, width=260, placeholder_text="ex.: 192.168.0.0/24")
    bloco.pack(side="left", padx=8)
    modo = ctk.CTkSegmentedButton(esquerda, values=[MODO_IGUAIS, MODO_VLSM], command=lambda nome: escolher_modo(nome))
    modo.pack(fill="x", pady=6)
    entrada_do_modo = ctk.CTkFrame(esquerda, fg_color="transparent", height=106)  # Altura fixa: a tabela não pula ao trocar de modo
    entrada_do_modo.pack(fill="x")
    entrada_do_modo.pack_propagate(False)
    iguais = ctk.CTkFrame(entrada_do_modo, fg_color="transparent")
    ctk.CTkLabel(iguais, text="Quantas sub-redes iguais?").pack(side="left")
    quantidade = ctk.CTkEntry(iguais, width=80, placeholder_text="ex.: 4")
    quantidade.pack(side="left", padx=8)
    vlsm = ctk.CTkFrame(entrada_do_modo, fg_color="transparent")
    ctk.CTkLabel(vlsm, text="Um setor por linha, com o nome e quantos hosts ele precisa (ex.: Vendas 100):", anchor="w", justify="left",
                 wraplength=400).pack(fill="x")
    setores = ctk.CTkTextbox(vlsm, height=72, font=mono, wrap="none")
    setores.pack(fill="x", pady=(2, 0))
    botoes = ctk.CTkFrame(esquerda, fg_color="transparent")
    botoes.pack(fill="x", pady=(6, 0))
    botao_dividir = ctk.CTkButton(botoes, text="➗ Dividir", width=100, command=lambda: dividir())
    botao_dividir.pack(side="left")
    botao_copiar = ctk.CTkButton(botoes, text="📋 Copiar a tabela", width=150, command=lambda: copiar())
    botao_copiar.pack(side="left", padx=8)
    aviso = ctk.CTkLabel(botoes, text="", anchor="w")
    aviso.pack(side="left")
    avisos = ctk.CTkTextbox(aba, height=200, width=420, wrap="word", font=tema.fonte(13))  # Fixa e com rolagem: muitos setores sem lugar não empurram a tabela
    avisos.grid(row=1, column=1, sticky="nsew", padx=(6, 8))
    avisos.configure(state="disabled")
    quadro, tabela = tema.criar_tabela(aba, dict(zip(redes.CABECALHO, LARGURAS)), altura=5)
    quadro.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=8, pady=(6, 8))

    def escolher_modo(nome):
        estado["modo"] = nome
        modo.set(nome)
        (vlsm if nome == MODO_VLSM else iguais).pack(fill="x")
        (iguais if nome == MODO_VLSM else vlsm).pack_forget()

    def limpar():
        tabela.delete(*tabela.get_children())
        estado["texto"] = ""
        aviso.configure(text="")

    def dividir():
        try:
            if estado["modo"] == MODO_VLSM:
                divisao = redes.dividir_vlsm(bloco.get(), setores.get("1.0", "end"))
            else:
                divisao = redes.dividir_igual(bloco.get(), quantidade.get())
        except redes.ErroRede as erro:
            limpar()
            _escrever(avisos, f"✘ {erro}", "erro")
            return None
        limpar()
        for linha_da_tabela in redes.linhas_da_divisao(divisao):
            tabela.insert("", "end", values=linha_da_tabela)
        estado["texto"] = redes.texto_da_divisao(divisao)
        _escrever(avisos, "\n\n".join(divisao.avisos), "aviso" if divisao.sem_lugar else "texto")
        return divisao

    def copiar():
        return _copiar(dialogo, estado["texto"], aviso, "Divida um bloco primeiro.")

    def atalho_dividir(_evento=None):
        dividir()
        return "break"  # Sem isso o Ctrl+Enter também quebraria a linha na caixa dos setores

    for campo in (bloco, quantidade):
        campo.bind("<Return>", lambda e: dividir())
    setores.bind("<Control-Return>", atalho_dividir)
    escolher_modo(MODO_IGUAIS)
    return {"bloco": bloco, "modo": modo, "escolher_modo": escolher_modo, "quantidade": quantidade, "setores": setores, "dividir": dividir,
            "botao_dividir": botao_dividir, "atalho_dividir": atalho_dividir, "tabela": tabela, "avisos": avisos, "copiar_tabela": copiar,
            "botao_copiar_tabela": botao_copiar, "aviso_tabela": aviso, "estado_dividir": estado}


def _aba_treinar(aba, mono):
    estado = {"ex": None, "respondido": False}
    topo = ctk.CTkFrame(aba, fg_color="transparent")
    topo.pack(fill="x", padx=8, pady=(6, 0))
    tema.titulo_secao(topo, "Treino de sub-rede").pack(side="left")
    placar = ctk.CTkLabel(topo, text="", font=tema.fonte(14, True), anchor="e")
    placar.pack(side="right")
    tema.texto_ajuda(aba, "Escreva a resposta e aperte Enter (ou Conferir): a conta aparece passo a passo. O app guarda só o total de acertos e erros.",
                     wraplength=LARGURA_DO_TEXTO).pack(fill="x", padx=8)
    pergunta = ctk.CTkLabel(aba, text="", font=tema.fonte(18, True), wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    pergunta.pack(fill="x", padx=8, pady=(10, 6))
    linha = ctk.CTkFrame(aba, fg_color="transparent")
    linha.pack(fill="x", padx=8)
    resposta = ctk.CTkEntry(linha, width=280)
    resposta.pack(side="left")
    botao_conferir = ctk.CTkButton(linha, text="✔ Conferir", width=100, command=lambda: conferir())
    botao_desistir = ctk.CTkButton(linha, text="👁 Não sei (conta como erro)", width=200, command=lambda: desistir())
    botao_proximo = ctk.CTkButton(linha, text="▶ Próximo exercício", width=150, command=lambda: proximo())
    for botao in (botao_conferir, botao_desistir, botao_proximo):
        botao.pack(side="left", padx=(8, 0))
    veredito = ctk.CTkLabel(aba, text="", font=tema.fonte(14, True), wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    veredito.pack(fill="x", padx=8, pady=(8, 4))
    passos = ctk.CTkTextbox(aba, font=mono, wrap="word", height=230)  # Pede pouco e cresce junto com a janela (fill + expand)
    passos.pack(fill="both", expand=True, padx=8, pady=(0, 8))
    passos.configure(state="disabled")

    def atualizar_placar():
        acertos, erros = redes.placar()
        total = acertos + erros
        placar.configure(text=f"Acertos: {acertos}   Erros: {erros}" + (f"   ({acertos * 100 // total}% de acerto)" if total else ""))

    def mostrar_exercicio(exercicio):
        estado.update(ex=exercicio, respondido=False)
        pergunta.configure(text=exercicio.pergunta)
        resposta.delete(0, "end")
        resposta.configure(placeholder_text=exercicio.formato)
        botao_conferir.configure(state="normal")
        botao_desistir.configure(state="normal")
        _dizer(veredito, "")
        _escrever(passos, "")
        resposta.focus_set()

    def encerrar():
        """Fecha o exercício: ele vale uma vez só no placar. Mostra a conta e deixa só o Próximo."""
        estado["respondido"] = True
        _escrever(passos, estado["ex"].passos)
        atualizar_placar()
        botao_conferir.configure(state="disabled")
        botao_desistir.configure(state="disabled")
        botao_proximo.focus_set()

    def conferir():
        """True ou False (valeu no placar), ou None se não deu para ler a resposta (não conta nada)."""
        exercicio = estado["ex"]
        if exercicio is None or estado["respondido"]:
            return None
        try:
            certo, texto = redes.conferir(exercicio, resposta.get())
        except redes.ErroRede as erro:
            _dizer(veredito, f"✘ {erro}", "aviso")
            return None
        redes.registrar(certo)
        encerrar()
        _dizer(veredito, ("✔ " if certo else "✘ ") + texto, "sucesso" if certo else "erro")
        return certo

    def desistir():
        exercicio = estado["ex"]
        if exercicio is None or estado["respondido"]:
            return False
        redes.registrar(False)
        encerrar()
        _dizer(veredito, f"👁 A resposta é {exercicio.resposta}. Isso conta como erro: veja a conta abaixo.", "aviso")
        return True

    def proximo():
        mostrar_exercicio(redes.gerar_exercicio())

    def enter(_evento=None):
        if estado["respondido"]:
            proximo()
        else:
            conferir()

    resposta.bind("<Return>", enter)
    atualizar_placar()
    proximo()
    return {"pergunta": pergunta, "resposta": resposta, "conferir": conferir, "desistir": desistir, "proximo": proximo, "enter": enter,
            "veredito": veredito, "passos": passos, "placar": placar, "mostrar_exercicio": mostrar_exercicio, "estado_treino": estado,
            "botao_conferir": botao_conferir, "botao_desistir": botao_desistir, "botao_proximo": botao_proximo}


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🧮 Calculadora de redes e sub-redes", 940, 700)
    mono = ctk.CTkFont(family="Consolas", size=13)
    abas = ctk.CTkTabview(dialogo)
    abas.pack(fill="both", expand=True, padx=12, pady=(6, 4))
    refs = {"dialogo": dialogo, "abas": abas}
    refs.update(_aba_calcular(abas.add("Calcular"), dialogo, mono))
    refs.update(_aba_dividir(abas.add("Dividir em sub-redes"), dialogo, mono))
    refs.update(_aba_treinar(abas.add("Treinar"), mono))
    def fechar(_evento=None):
        dialogo.destroy()

    refs["fechar"] = fechar
    refs["botao_fechar"] = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    refs["botao_fechar"].pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)
    refs["entrada"].focus_set()
    return refs
