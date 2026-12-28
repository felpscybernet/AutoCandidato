"""Janela do Comparador CLT × PJ: de um lado os campos (oferta CLT, oferta PJ e as premissas, que você pode mudar), do outro o resultado em
português simples, as contas do CLT e do PJ no ano e o botão Copiar. A conta está em clt_pj. Nada do que você escreve vai para o banco: só as
premissas genéricas (imposto, contador e meses pagos)."""
import itertools

import customtkinter as ctk

import modules.clt_pj as cp
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 500  # Da coluna do resultado (janela de 940, menos os campos e as margens)
DICA = "Escreva o salário bruto do CLT, a nota do PJ ou os dois e aperte Calcular (ou Enter). A conta usa as premissas ao lado, que você pode mudar."
PREMISSAS = ("imposto", "contador", "meses", "gastos")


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


def abrir(root):
    dialogo = tema.criar_dialogo(root, "⚖ Comparador CLT × PJ", 940, 700)
    estado = {"texto": ""}  # O resultado que está na tela: é o que o Copiar leva
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(10, 4))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(0, weight=1)
    esquerda = ctk.CTkFrame(corpo, fg_color="transparent")
    esquerda.grid(row=0, column=0, sticky="nw", padx=(0, 14))
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew")

    # --- Os campos, em uma coluna ---
    linhas, campos = itertools.count(), {}

    def secao(texto):
        tema.titulo_secao(esquerda, texto).grid(row=next(linhas), column=0, columnspan=2, sticky="w", pady=(0, 2) if not campos else (10, 2))

    def campo(nome, rotulo, valor=""):
        linha = next(linhas)
        ctk.CTkLabel(esquerda, text=rotulo, anchor="w", justify="left", wraplength=250).grid(row=linha, column=0, sticky="w", padx=(0, 8), pady=2)
        entrada = ctk.CTkEntry(esquerda, width=120)
        entrada.grid(row=linha, column=1, sticky="e", pady=2)
        entrada.insert(0, valor)
        entrada.bind("<Return>", lambda e: calcular())
        campos[nome] = entrada

    premissas = cp.premissas_salvas()
    secao("Oferta CLT")
    campo("bruto", "Salário bruto por mês (R$)")
    campo("beneficios", "Benefícios por mês: VR/VA, plano de saúde, outros (R$)")
    campo("plr", "PLR ou bônus por ano (R$)")
    secao("Oferta PJ")
    campo("nota", "Nota por mês (R$)")
    secao("Premissas (pode mudar)")
    campo("imposto", "Imposto do PJ, % das notas (Simples Nacional: confirme com um contador)", cp.formatar_campo(premissas.imposto))
    campo("contador", "Contador por mês (R$)", cp.formatar_campo(premissas.contador))
    campo("meses", "Meses pagos por ano (o PJ não recebe nas férias: o padrão é 11)", cp.formatar_campo(premissas.meses))
    campo("gastos", "Benefícios do seu bolso no PJ, por mês (R$)", cp.formatar_campo(premissas.gastos))
    tema.texto_ajuda(esquerda, "Os benefícios do CLT que a empresa paga já entram na conta do CLT: neste último campo vai só o que você gastaria a mais no PJ. "
                               "O que você escreve aqui não é guardado, só o imposto, o contador e os meses.",
                     wraplength=380).grid(row=next(linhas), column=0, columnspan=2, sticky="w", pady=(2, 0))
    botoes = ctk.CTkFrame(esquerda, fg_color="transparent")
    botoes.grid(row=next(linhas), column=0, columnspan=2, sticky="w", pady=(10, 0))
    botao_calcular = ctk.CTkButton(botoes, text="🧮 Calcular", width=110, command=lambda: calcular())
    botao_calcular.pack(side="left")
    botao_padrao = ctk.CTkButton(botoes, text="Premissas padrão", width=140, fg_color="transparent", border_width=1,
                                 text_color=tema.cor_par("texto"), command=lambda: padrao())
    botao_padrao.pack(side="left", padx=8)
    mensagem = ctk.CTkLabel(esquerda, text="", wraplength=380, justify="left", anchor="w")
    mensagem.grid(row=next(linhas), column=0, columnspan=2, sticky="w", pady=(6, 0))

    # --- O resultado ---
    frase = ctk.CTkLabel(direita, text="", font=tema.fonte(15, True), wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    frase.pack(fill="x", pady=(0, 6))
    resultado = ctk.CTkTextbox(direita, font=ctk.CTkFont(family="Consolas", size=13), wrap="word", height=300)  # Pede pouco e cresce junto com a janela
    resultado.pack(fill="both", expand=True)
    _escrever(resultado, DICA)
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x", pady=(6, 0))
    botao_copiar = ctk.CTkButton(barra, text="📋 Copiar o resultado", width=170, command=lambda: copiar())
    botao_copiar.pack(side="left")
    aviso_copia = ctk.CTkLabel(barra, text="", anchor="w")
    aviso_copia.pack(side="left", padx=10)
    aviso = ctk.CTkLabel(direita, text=cp.AVISO, text_color=tema.cor_par("aviso"), font=tema.fonte(12, True), wraplength=LARGURA_DO_TEXTO,
                         justify="left", anchor="w")
    aviso.pack(fill="x", pady=(6, 0))

    def calcular():
        aviso_copia.configure(text="")
        try:
            resultados = cp.comparar(**{nome: entrada.get() for nome, entrada in campos.items()})
        except cp.ErroComparador as erro:
            estado["texto"] = ""  # Nada de resultado velho ao lado de um valor novo com erro
            frase.configure(text="")
            _escrever(resultado, DICA)
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        cp.salvar_premissas(resultados[0].premissas)
        for nome, valor in zip(PREMISSAS, resultados[0].premissas):  # Campo vazio mostra o padrão que foi usado
            _preencher(campos[nome], cp.formatar_campo(valor))
        estado["texto"] = cp.texto_do_resultado(resultados)
        frase.configure(text=cp.frases(resultados))
        _escrever(resultado, cp.texto_do_resultado(resultados, com_frases=False))
        _dizer(mensagem, "")
        return resultados

    def padrao():
        for nome, valor in zip(PREMISSAS, cp.PADRAO):
            _preencher(campos[nome], cp.formatar_campo(valor))
        cp.salvar_premissas(cp.PADRAO)
        _dizer(mensagem, "As premissas voltaram ao padrão. Aperte Calcular para refazer a conta.")

    def copiar():
        if not estado["texto"]:
            _dizer(aviso_copia, "Calcule primeiro.")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(estado["texto"])
        _dizer(aviso_copia, "✔ Copiado", "sucesso")
        return True

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)
    campos["bruto"].focus_set()
    return {"dialogo": dialogo, "corpo": corpo, "esquerda": esquerda, "direita": direita, **campos, "calcular": calcular, "botao_calcular": botao_calcular,
            "padrao": padrao, "botao_padrao": botao_padrao, "mensagem": mensagem, "frase": frase, "resultado": resultado, "copiar": copiar,
            "botao_copiar": botao_copiar, "aviso_copia": aviso_copia, "aviso": aviso, "estado": estado, "fechar": fechar, "botao_fechar": botao_fechar}
