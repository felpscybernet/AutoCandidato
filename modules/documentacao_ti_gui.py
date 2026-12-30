"""Janela "Documentação de TI": à esquerda as 6 situações inventadas (2 runbooks, 2 POPs e 2 post-mortems, cada uma com a sua melhor nota) e, embaixo, o pedido e
os fatos da situação escolhida; à direita, em quatro abas, Escrever (o quadro onde você escreve ou cola o documento), Resultado (a nota, a conta dela e um ✔ ou ✘
com dica em cada item), Modelo (o seu documento ao lado de um documento-modelo, com os botões de copiar) e Tipos de documento (a diferença entre runbook, POP e
post-mortem e o que cada um precisa ter). A conferência e os textos estão em documentacao_ti. Nada do que você escreve vai para o banco: só a melhor nota."""
import customtkinter as ctk

from .utils import print_log
import modules.documentacao_ti as dt
import modules.ui_tema as tema

LARGURA_DA_LISTA = 340
LARGURA_DO_TEXTO = 540  # Da parte da direita da janela de 940, já descontadas as margens; texto que quebra linha ocupa quase toda a largura pedida
ABA_ESCREVER, ABA_RESULTADO, ABA_MODELO, ABA_GUIA = "Escrever", "Resultado", "Modelo", "Tipos de documento"
AJUDA = ("Leia o pedido e os fatos ao lado, escreva (ou cole) o documento no quadro e aperte Conferir (ou Ctrl+Enter). A conferência é feita aqui, sem IA e sem "
         "internet: ela procura as seções, os passos, os horários e as palavras vagas, mas não sabe se o seu procedimento está tecnicamente certo. O que você escreve "
         "não é guardado: só a sua melhor nota de cada situação.")


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _nota_na_lista(nota):
    return "—" if nota is None else (f"✔ {nota}" if nota >= dt.BOA else str(nota))


def _secoes_esperadas(situacao_id):
    tipo = dt.tipo_da(situacao_id)
    return f"Seções esperadas ({tipo.curto}): " + " · ".join(s.nome for s in tipo.secoes)


def _texto_do_guia():
    tipos = "\n\n".join(f"{tipo.nome}\n{dt.texto_das_secoes(tipo.id)}" for tipo in dt.TIPOS.values())
    return "\n\n".join(f"{nome}\n{texto}" for nome, texto in dt.GUIA) + "\n\nO que cada tipo precisa ter\n\n" + tipos


def abrir(root):
    dialogo = tema.criar_dialogo(root, "📚 Documentação de TI", 940, 700)
    estado = {"id": None, "resultado": None}  # A situação aberta e o último resultado (só na memória: o texto que você escreve nunca vai para arquivo)
    rascunhos = {}  # O que você já escreveu em cada situação, só enquanto esta janela estiver aberta (trocar de situação sem querer não perde o texto)
    botoes = {}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: as situações e o pedido da escolhida ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    esquerda.pack_propagate(False)
    resumo = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w", justify="left")
    resumo.pack(fill="x", padx=6, pady=(0, 4))
    lista = ctk.CTkFrame(esquerda, fg_color="transparent")
    lista.pack(fill="x")
    tema.titulo_secao(esquerda, "Pedido e fatos").pack(fill="x", padx=6, pady=(8, 2))
    relato = ctk.CTkTextbox(esquerda, wrap="word", font=tema.fonte(12))
    relato.pack(fill="both", expand=True)
    relato.configure(state="disabled")

    # --- Direita: o título da situação e as quatro abas ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    titulo = ctk.CTkLabel(direita, text="", font=tema.fonte(16, True), anchor="w")
    titulo.pack(fill="x", padx=6)
    abas = ctk.CTkTabview(direita)
    abas.pack(fill="both", expand=True, pady=(2, 0))
    aba_escrever, aba_resultado, aba_modelo, aba_guia = (abas.add(nome) for nome in (ABA_ESCREVER, ABA_RESULTADO, ABA_MODELO, ABA_GUIA))

    # Aba Escrever: o quadro do documento, as seções esperadas do tipo e os botões
    tema.texto_ajuda(aba_escrever, AJUDA, LARGURA_DO_TEXTO).pack(fill="x", padx=4, pady=(2, 4))
    documento = ctk.CTkTextbox(aba_escrever, height=250, wrap="word", font=tema.fonte(12))
    documento.pack(fill="x", padx=2)
    secoes = tema.texto_ajuda(aba_escrever, "", LARGURA_DO_TEXTO)
    secoes.pack(fill="x", padx=4, pady=(4, 0))
    acoes = ctk.CTkFrame(aba_escrever, fg_color="transparent")
    acoes.pack(fill="x", padx=4, pady=(8, 0))
    botao_conferir = ctk.CTkButton(acoes, text="✔ Conferir", width=110, height=34, font=tema.fonte(14, True), command=lambda: conferir())
    botao_conferir.pack(side="left")
    botao_copiar_branco = ctk.CTkButton(acoes, text="📋 Copiar modelo em branco", width=200, height=34, command=lambda: copiar_branco())
    botao_copiar_branco.pack(side="left", padx=8)
    botao_limpar = ctk.CTkButton(acoes, text="🗑 Limpar", width=90, height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                 command=lambda: limpar())
    botao_limpar.pack(side="left")
    mensagem = ctk.CTkLabel(aba_escrever, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    mensagem.pack(fill="x", padx=4, pady=(8, 0))

    # Aba Resultado
    nota = ctk.CTkLabel(aba_resultado, text="Confira o seu documento para ver a nota.", font=tema.fonte(20, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    nota.pack(fill="x", padx=4, pady=(2, 0))
    conta = ctk.CTkLabel(aba_resultado, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    conta.pack(fill="x", padx=4)
    melhor = ctk.CTkLabel(aba_resultado, text="", anchor="w", justify="left", font=tema.fonte(12, True), wraplength=LARGURA_DO_TEXTO)
    melhor.pack(fill="x", padx=4, pady=(2, 4))
    resultado = ctk.CTkTextbox(aba_resultado, wrap="word", height=300)
    resultado.pack(fill="both", expand=True, padx=2, pady=(0, 2))
    resultado.tag_config("ok", foreground=tema.cor("sucesso"))
    resultado.tag_config("erro", foreground=tema.cor("erro"))
    resultado.configure(state="disabled")

    # Aba Modelo: o seu documento e o documento-modelo lado a lado
    aba_modelo.grid_columnconfigure((0, 1), weight=1, uniform="lado")
    aba_modelo.grid_rowconfigure(1, weight=1)
    tema.titulo_secao(aba_modelo, "Seu documento").grid(row=0, column=0, sticky="w", padx=4)
    tema.titulo_secao(aba_modelo, "Documento-modelo").grid(row=0, column=1, sticky="w", padx=4)
    seu_documento = ctk.CTkTextbox(aba_modelo, wrap="word", height=300, font=tema.fonte(12))
    seu_documento.grid(row=1, column=0, sticky="nsew", padx=(2, 4), pady=(2, 4))
    modelo_certo = ctk.CTkTextbox(aba_modelo, wrap="word", height=300, font=tema.fonte(12))
    modelo_certo.grid(row=1, column=1, sticky="nsew", padx=(4, 2), pady=(2, 4))
    barra = ctk.CTkFrame(aba_modelo, fg_color="transparent")
    barra.grid(row=2, column=0, columnspan=2, sticky="w", padx=2)
    botao_copiar_modelo = ctk.CTkButton(barra, text="📋 Copiar o documento-modelo", width=220, command=lambda: copiar_modelo())
    botao_copiar_modelo.pack(side="left")
    botao_copiar_branco2 = ctk.CTkButton(barra, text="📋 Copiar modelo em branco", width=200, command=lambda: copiar_branco())
    botao_copiar_branco2.pack(side="left", padx=8)
    for caixa in (seu_documento, modelo_certo):
        caixa.configure(state="disabled")

    # Aba Tipos de documento
    guia = ctk.CTkTextbox(aba_guia, wrap="word", height=300, font=tema.fonte(12))
    guia.pack(fill="both", expand=True, padx=2, pady=(2, 4))
    _escrever(guia, _texto_do_guia())
    tema.texto_ajuda(aba_guia, dt.AVISO, LARGURA_DO_TEXTO).pack(fill="x", padx=4, pady=(0, 2))

    # --- Rodapé ---
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 10))
    aviso_copia = ctk.CTkLabel(rodape, text="", anchor="w")
    aviso_copia.pack(side="left", fill="x", expand=True)

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(side="right")

    def atualizar_lista():
        for s in dt.SITUACOES:
            botoes[s.id].configure(text=f"{s.titulo}   {_nota_na_lista(dt.melhor_nota(s.id))}")
        p = dt.progresso()
        resumo.configure(text=f"Com nota: {p['feitas']} de {p['total']}    Boas ({dt.BOA}+): {p['boas']}")

    def zerar_resultado():
        estado["resultado"] = None
        nota.configure(text="Confira o seu documento para ver a nota.", text_color=tema.cor_par("texto"))
        for rotulo in (conta, melhor):
            rotulo.configure(text="")
        for caixa in (resultado, seu_documento, modelo_certo):
            _escrever(caixa, "")

    def limpar():
        """Apaga o que você escreveu nesta situação, para tentar de novo."""
        documento.delete("1.0", "end")
        rascunhos.pop(estado["id"], None)
        zerar_resultado()
        for rotulo in (mensagem, aviso_copia):
            rotulo.configure(text="")
        abas.set(ABA_ESCREVER)
        documento.focus_set()

    def selecionar(situacao_id):
        s = dt.situacao(situacao_id)
        if estado["id"] is not None:
            botoes[estado["id"]].configure(fg_color="transparent")
            rascunhos[estado["id"]] = documento.get("1.0", "end").strip()
        estado["id"] = s.id
        botoes[s.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=s.titulo)
        _escrever(relato, dt.relato(s))
        secoes.configure(text=_secoes_esperadas(s.id))
        rascunho = rascunhos.get(s.id, "")
        limpar()  # Zera o resultado e as mensagens (e esquece o rascunho, que volta para o quadro logo abaixo e é guardado de novo ao sair da situação)
        documento.insert("1.0", rascunho)
        return s

    def conferir():
        """O resultado da conferência, ou None se não havia nada escrito (a mensagem diz o que fazer). A nota é guardada se for a melhor até agora."""
        aviso_copia.configure(text="")
        texto = documento.get("1.0", "end")
        try:
            r = dt.conferir(estado["id"], texto)
        except dt.ErroDocumento as erro:
            zerar_resultado()
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        _dizer(mensagem, "")
        try:
            melhor_nota = dt.registrar(estado["id"], r.nota)
        except Exception as erro:  # Banco travado: o resultado aparece mesmo assim, só a nota não fica guardada
            print_log(f"Documentação de TI: não guardei a nota de {estado['id']} ({erro}).")
            melhor_nota = None
        estado["resultado"] = r
        nota.configure(text=f"Nota {r.nota} de 100", text_color=tema.cor_par("erro" if r.segredo else "sucesso" if r.nota >= dt.BOA else "aviso" if r.nota >= 60 else "erro"))
        conta.configure(text=f"{dt.veredito(r.nota, r.segredo)}\n{r.conta}")
        _dizer(melhor, f"Sua melhor nota nesta situação: {melhor_nota} de 100." if melhor_nota is not None else "Não consegui guardar a nota agora (o banco está ocupado).",
               "texto_secundario" if melhor_nota is not None else "aviso")
        resultado.configure(state="normal")
        resultado.delete("1.0", "end")
        for i in r.itens:
            resultado.insert("end", dt.cabecalho_do_item(i) + "\n", "ok" if i.ok else "erro")
            resultado.insert("end", i.mensagem + "\n\n")
        resultado.configure(state="disabled")
        resultado.yview_moveto(0)
        _escrever(seu_documento, dt.limpar_texto(texto))
        _escrever(modelo_certo, dt.texto_do_modelo(estado["id"]))
        atualizar_lista()
        abas.set(ABA_RESULTADO)
        return r

    def copiar(texto, vazio=None):
        if not texto:
            _dizer(aviso_copia, vazio or "Não há nada para copiar.", "aviso")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        _dizer(aviso_copia, "✔ Copiado", "sucesso")
        return True

    def copiar_branco():
        return copiar(dt.modelo_em_branco(dt.situacao(estado["id"]).tipo))

    def copiar_modelo():
        return copiar(dt.texto_do_modelo(estado["id"]) if estado["resultado"] else "", "Confira o seu documento primeiro: o modelo aparece depois da conferência.")

    def conferir_com_atalho(_evento=None):
        conferir()
        return "break"  # Sem isso o Ctrl+Enter ainda quebraria a linha na caixa de texto

    for s in dt.SITUACOES:
        botoes[s.id] = ctk.CTkButton(lista, text="", anchor="w", height=26, font=tema.fonte(12), fg_color="transparent", text_color=tema.cor_par("texto"),
                                     hover_color=tema.cor_par("nav_ativo"), command=lambda i=s.id: selecionar(i))
        botoes[s.id].pack(fill="x", pady=1)
    documento.bind("<Control-Return>", conferir_com_atalho)
    dialogo.bind("<Escape>", fechar)
    atualizar_lista()
    selecionar(next((s.id for s in dt.SITUACOES if dt.melhor_nota(s.id) is None), dt.SITUACOES[0].id))  # Continua de onde parou
    documento.focus_set()
    return {"dialogo": dialogo, "abas": abas, "botoes": botoes, "selecionar": selecionar, "resumo": resumo, "titulo": titulo, "relato": relato, "documento": documento,
            "secoes": secoes, "botao_conferir": botao_conferir, "conferir": conferir, "atalho_conferir": conferir_com_atalho, "botao_limpar": botao_limpar, "limpar": limpar,
            "mensagem": mensagem, "nota": nota, "conta": conta, "melhor": melhor, "resultado": resultado, "seu_documento": seu_documento, "modelo_certo": modelo_certo,
            "botao_copiar_branco": botao_copiar_branco, "botao_copiar_branco2": botao_copiar_branco2, "copiar_branco": copiar_branco, "botao_copiar_modelo": botao_copiar_modelo,
            "copiar_modelo": copiar_modelo, "aviso_copia": aviso_copia, "guia": guia, "fechar": fechar, "botao_fechar": botao_fechar, "estado": estado, "rascunhos": rascunhos}
