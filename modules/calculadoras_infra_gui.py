"""Janela "Calculadoras de infraestrutura": à esquerda as 6 calculadoras (tempo de transferência, RAID, janela de backup, disponibilidade e SLA, nobreak e
conversor de unidades); à direita os campos da escolhida, o botão Calcular e o resultado, com a conta passo a passo, a frase para dizer na entrevista e as
premissas, e botões para copiar. As contas estão em calculadoras_infra. Nada do que você escreve aqui vai para o banco nem fica guardado."""
import customtkinter as ctk

import modules.calculadoras_infra as infra
import modules.ui_tema as tema

TITULO = "💽 Calculadoras de infraestrutura"
LARGURA_DO_TEXTO = 660  # Da coluna da direita (janela de 940, menos a lista e as margens)
LARGURA_DO_ROTULO = 230
AJUDA = ("Os números que já vêm nos campos são um exemplo: troque pelos seus. Pode escrever 1.500,5 ou 1500.5. As contas são aproximadas: "
         "leia as premissas no fim de cada resultado.")
SEM_RESULTADO = "Aperte Calcular (ou Enter num campo): o resultado aparece aqui, com a conta passo a passo e uma frase para dizer na entrevista."


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _definir(campo, valor):
    """Põe um valor num campo de texto ou num menu."""
    if isinstance(campo, ctk.CTkEntry):
        campo.delete(0, "end")
        campo.insert(0, valor)
    else:
        campo.set(valor)


def _largura_do_menu(opcoes):
    return min(270, max(100, 9 * max(len(o) for o in opcoes) + 40))


def abrir(root):
    dialogo = tema.criar_dialogo(root, TITULO, 940, 700)
    mono = ctk.CTkFont(family="Consolas", size=13)
    estado = {"id": None, "resultado": None}  # resultado: o que está na tela (é o que os botões Copiar levam)
    memoria = {}  # id da calculadora -> o que foi escrito nela, só enquanto a janela está aberta (nada vai para o disco)
    campos, linhas = {}, []  # nome do campo -> o campo na tela; (quadro da linha, nome do campo que manda nela) na ordem da tela

    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(10, 4))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(0, weight=1)
    esquerda = ctk.CTkFrame(corpo, fg_color="transparent")
    esquerda.grid(row=0, column=0, sticky="nsw", padx=(0, 14))
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew")
    direita.grid_columnconfigure(0, weight=1)
    direita.grid_rowconfigure(4, weight=1)

    # --- A lista das calculadoras ---
    tema.titulo_secao(esquerda, "Calculadoras").pack(fill="x", pady=(0, 4))
    botoes = {}
    for c in infra.CALCULADORAS:
        botoes[c.id] = ctk.CTkButton(esquerda, text=c.titulo, anchor="w", width=200, height=36, fg_color="transparent", text_color=tema.cor_par("texto"),
                                     hover_color=tema.cor_par("nav_ativo"), command=lambda i=c.id: escolher(i))
        botoes[c.id].pack(fill="x", pady=1)
    tema.texto_ajuda(esquerda, AJUDA, wraplength=190).pack(fill="x", pady=(10, 0))

    # --- A calculadora escolhida: título, campos, botões e resultado ---
    titulo = ctk.CTkLabel(direita, text="", font=tema.fonte(17, True), anchor="w")
    titulo.grid(row=0, column=0, sticky="ew")
    resumo = tema.texto_ajuda(direita, "", wraplength=LARGURA_DO_TEXTO)
    resumo.grid(row=1, column=0, sticky="ew", pady=(0, 6))
    meio = ctk.CTkFrame(direita, fg_color="transparent")
    meio.grid(row=2, column=0, sticky="ew")
    meio.grid_columnconfigure(0, weight=1)
    formulario = ctk.CTkFrame(meio, fg_color="transparent")
    formulario.grid(row=0, column=0, sticky="nw")
    lateral = ctk.CTkFrame(meio, fg_color="transparent")
    lateral.grid(row=0, column=1, sticky="ne", padx=(10, 0))
    botao_calcular = ctk.CTkButton(lateral, text="🧮 Calcular", width=170, height=34, command=lambda: calcular())
    botao_calcular.pack(pady=(0, 6))
    botao_copiar = ctk.CTkButton(lateral, text="📋 Copiar o resultado", width=170, command=lambda: copiar())
    botao_copiar.pack(pady=(0, 6))
    botao_copiar_frase = ctk.CTkButton(lateral, text="📋 Copiar a frase", width=170, command=lambda: copiar(frase=True))
    botao_copiar_frase.pack()
    aviso_copia = ctk.CTkLabel(lateral, text="", anchor="w", wraplength=170)
    aviso_copia.pack(fill="x", pady=(4, 0))
    mensagem = ctk.CTkLabel(direita, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    mensagem.grid(row=3, column=0, sticky="ew", pady=(4, 2))
    resultado = ctk.CTkTextbox(direita, font=mono, wrap="word", height=140)  # Pede pouco e cresce junto com a janela
    resultado.grid(row=4, column=0, sticky="nsew")
    _escrever(resultado, SEM_RESULTADO)

    def lidos():
        return {nome: campo.get() for nome, campo in campos.items()}

    def atualizar(*_):
        """Mostra só os campos que a escolha de agora usa (o fator de potência, por exemplo, só aparece quando a carga é em VA)."""
        usados = {c.nome for c in infra.visiveis(infra.calculadora(estado["id"]), lidos())}
        for quadro, nome in linhas:
            (quadro.grid if nome in usados else quadro.grid_remove)()

    def definir(nome, valor):
        _definir(campos[nome], valor)
        atualizar()

    def escolher(id_da_calculadora):
        calc = infra.calculadora(id_da_calculadora)
        if id_da_calculadora == estado["id"]:
            return
        if estado["id"]:
            memoria[estado["id"]] = lidos()  # Voltar para uma calculadora traz de volta o que estava escrito nela
        estado.update(id=id_da_calculadora, resultado=None)
        for i, botao in botoes.items():
            botao.configure(fg_color=tema.cor_par("nav_ativo") if i == id_da_calculadora else "transparent")
        titulo.configure(text=calc.titulo)
        resumo.configure(text=calc.resumo)
        for quadro, _ in linhas:
            quadro.destroy()
        campos.clear()
        linhas.clear()
        antes = memoria.get(id_da_calculadora, {})
        for c in calc.campos:
            if c.opcoes and not c.rotulo and linhas:  # Menu sem rótulo: a unidade do campo de cima, na mesma linha
                campos[c.nome] = ctk.CTkOptionMenu(linhas[-1][0], values=list(c.opcoes), width=_largura_do_menu(c.opcoes), dynamic_resizing=False,
                                                   command=atualizar)
                campos[c.nome].pack(side="left", padx=(8, 0))
            else:
                quadro = ctk.CTkFrame(formulario, fg_color="transparent")
                quadro.grid(row=len(linhas), column=0, sticky="w", pady=1)
                ctk.CTkLabel(quadro, text=c.rotulo, width=LARGURA_DO_ROTULO, anchor="w").pack(side="left")
                if c.opcoes:
                    campo = ctk.CTkOptionMenu(quadro, values=list(c.opcoes), width=_largura_do_menu(c.opcoes), dynamic_resizing=False, command=atualizar)
                elif c.sugestoes:
                    campo = ctk.CTkComboBox(quadro, values=list(c.sugestoes), width=150)
                else:
                    campo = ctk.CTkEntry(quadro, width=150)
                campo.pack(side="left")
                if not c.opcoes:
                    campo.bind("<Return>", calcular)
                campos[c.nome] = campo
                linhas.append((quadro, c.nome))
            _definir(campos[c.nome], antes.get(c.nome, c.padrao))
        atualizar()
        _dizer(mensagem, "")
        _dizer(aviso_copia, "")
        _escrever(resultado, SEM_RESULTADO)
        primeiro = campos[calc.campos[0].nome]
        if isinstance(primeiro, ctk.CTkEntry):
            primeiro.focus_set()

    def calcular(_evento=None):
        _dizer(aviso_copia, "")
        try:
            r = infra.calcular(estado["id"], lidos())
        except infra.ErroInfra as erro:
            estado["resultado"] = None  # Nada de resultado velho ao lado de um número novo com erro
            _escrever(resultado, SEM_RESULTADO)
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        estado["resultado"] = r
        _escrever(resultado, infra.texto_do_resultado(r))
        _dizer(mensagem, "")
        return r

    def copiar(frase=False):
        r = estado["resultado"]
        if r is None:
            _dizer(aviso_copia, "Calcule primeiro.")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(r.entrevista if frase else infra.texto_do_resultado(r))
        _dizer(aviso_copia, "✔ Copiado", "sucesso")
        return True

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)
    escolher(infra.CALCULADORAS[0].id)
    return {"dialogo": dialogo, "corpo": corpo, "esquerda": esquerda, "direita": direita, "botoes": botoes, "escolher": escolher, "campos": campos, "linhas": linhas,
            "definir": definir, "formulario": formulario, "titulo_calculadora": titulo, "resumo": resumo, "calcular": calcular, "botao_calcular": botao_calcular,
            "copiar": copiar, "copiar_frase": lambda: copiar(frase=True), "botao_copiar": botao_copiar, "botao_copiar_frase": botao_copiar_frase,
            "aviso_copia": aviso_copia, "mensagem": mensagem, "resultado": resultado, "estado": estado, "fechar": fechar, "botao_fechar": botao_fechar}
