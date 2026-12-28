"""Janela "Escrever um bom chamado": à esquerda as 10 situações de suporte (com a sua melhor nota) e, embaixo, o relato da situação escolhida (o que a pessoa
disse e o que a equipe técnica viu); à direita, em quatro abas, Escrever (os 5 campos, o tipo e a prioridade), Resultado (a nota, a conta dela e um ✔ ou ✘
com dica em cada item), Modelo (o seu chamado ao lado de um chamado-modelo, com os botões de copiar) e Como classificar (Incidente, Requisição e Problema e
a tabela impacto × urgência). A conferência e os textos estão em redacao_chamado. Nada do que você escreve vai para o banco: só a melhor nota."""
import customtkinter as ctk

from .utils import print_log
import modules.redacao_chamado as rc
import modules.ui_tema as tema

LARGURA_DA_LISTA = 340
LARGURA_DO_TEXTO = 560  # Da parte da direita da janela de 940, já descontadas as margens e a coluna dos nomes dos campos
ABA_ESCREVER, ABA_RESULTADO, ABA_MODELO, ABA_GUIA = "Escrever", "Resultado", "Modelo", "Como classificar"
ALTURAS = {"descricao": 92, "tentado": 76, "impacto": 66, "proximo": 66}  # Das caixas de texto de cada campo
DICAS = {"titulo": "o quê, onde ou quem e o que acontece (de 15 a 90 letras)"}
AJUDA = ("Escreva o chamado com as suas palavras, escolha o tipo e a prioridade e aperte Conferir (ou Ctrl+Enter). A conferência é feita aqui, sem IA e sem "
         "internet. O que você escreve não é guardado: só a sua melhor nota de cada situação.")


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _nota_na_lista(nota):
    return "—" if nota is None else (f"✔ {nota}" if nota >= rc.BOA else str(nota))


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🎫 Escrever um bom chamado", 940, 700)
    estado = {"id": None, "resultado": None}  # A situação aberta e o último resultado (só na memória: o texto que você escreve nunca vai para arquivo)
    botoes = {}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: as situações e o relato da escolhida ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    esquerda.pack_propagate(False)
    resumo = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w", justify="left")
    resumo.pack(fill="x", padx=6, pady=(0, 4))
    lista = ctk.CTkFrame(esquerda, fg_color="transparent")
    lista.pack(fill="x")
    tema.titulo_secao(esquerda, "Relato da situação").pack(fill="x", padx=6, pady=(8, 2))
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

    # Aba Escrever: o nome de cada campo à esquerda e a caixa dele à direita
    tema.texto_ajuda(aba_escrever, AJUDA, LARGURA_DO_TEXTO).pack(fill="x", padx=4, pady=(2, 4))
    grade = ctk.CTkFrame(aba_escrever, fg_color="transparent")
    grade.pack(fill="x")
    grade.grid_columnconfigure(1, weight=1)
    entrada_titulo = ctk.CTkEntry(grade, placeholder_text=DICAS["titulo"])
    caixas = {"descricao": None, "tentado": None, "impacto": None, "proximo": None}
    for linha, chave in enumerate(rc.CAMPOS):
        ctk.CTkLabel(grade, text=rc.ROTULOS[chave], anchor="nw", justify="left", wraplength=110).grid(row=linha, column=0, sticky="nw", padx=(4, 8), pady=(5, 0))
        if chave == "titulo":
            entrada_titulo.grid(row=linha, column=1, sticky="ew", pady=(3, 0))
        else:
            caixas[chave] = ctk.CTkTextbox(grade, height=ALTURAS[chave], wrap="word", font=tema.fonte(12))
            caixas[chave].grid(row=linha, column=1, sticky="ew", pady=(3, 0))
    classificar = ctk.CTkFrame(aba_escrever, fg_color="transparent")
    classificar.pack(fill="x", padx=4, pady=(8, 0))
    ctk.CTkLabel(classificar, text="Tipo:").pack(side="left")
    tipo = ctk.CTkSegmentedButton(classificar, values=list(rc.TIPOS))
    tipo.pack(side="left", padx=(6, 18))
    ctk.CTkLabel(classificar, text="Prioridade:").pack(side="left")
    prioridade = ctk.CTkSegmentedButton(classificar, values=list(rc.PRIORIDADES))
    prioridade.pack(side="left", padx=(6, 0))
    acoes = ctk.CTkFrame(aba_escrever, fg_color="transparent")
    acoes.pack(fill="x", padx=4, pady=(10, 0))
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
    nota = ctk.CTkLabel(aba_resultado, text="Confira o seu chamado para ver a nota.", font=tema.fonte(20, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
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

    # Aba Modelo: o seu chamado e o chamado-modelo lado a lado
    aba_modelo.grid_columnconfigure((0, 1), weight=1, uniform="lado")
    aba_modelo.grid_rowconfigure(1, weight=1)
    tema.titulo_secao(aba_modelo, "Seu chamado").grid(row=0, column=0, sticky="w", padx=4)
    tema.titulo_secao(aba_modelo, "Chamado-modelo").grid(row=0, column=1, sticky="w", padx=4)
    seu_chamado = ctk.CTkTextbox(aba_modelo, wrap="word", height=300, font=tema.fonte(12))
    seu_chamado.grid(row=1, column=0, sticky="nsew", padx=(2, 4), pady=(2, 4))
    modelo_certo = ctk.CTkTextbox(aba_modelo, wrap="word", height=300, font=tema.fonte(12))
    modelo_certo.grid(row=1, column=1, sticky="nsew", padx=(4, 2), pady=(2, 4))
    barra = ctk.CTkFrame(aba_modelo, fg_color="transparent")
    barra.grid(row=2, column=0, columnspan=2, sticky="w", padx=2)
    botao_copiar_modelo = ctk.CTkButton(barra, text="📋 Copiar o chamado-modelo", width=210, command=lambda: copiar_modelo())
    botao_copiar_modelo.pack(side="left")
    botao_copiar_branco2 = ctk.CTkButton(barra, text="📋 Copiar modelo em branco", width=200, command=lambda: copiar_branco())
    botao_copiar_branco2.pack(side="left", padx=8)
    for caixa in (seu_chamado, modelo_certo):
        caixa.configure(state="disabled")

    # Aba Como classificar
    guia = ctk.CTkTextbox(aba_guia, wrap="word", height=215, font=tema.fonte(12))
    guia.pack(fill="both", expand=True, padx=2, pady=(2, 4))
    _escrever(guia, "\n\n".join(f"{nome}\n{texto}" for nome, texto in rc.GUIA))
    tema.titulo_secao(aba_guia, "Tabela impacto × urgência = prioridade").pack(fill="x", padx=4)
    quadro, tabela = tema.criar_tabela(aba_guia, dict(zip(rc.CABECALHO_DA_MATRIZ, (150, 90, 90, 90))), altura=3)
    quadro.pack(fill="x", padx=2, pady=(2, 4))
    for linha in rc.linhas_da_matriz():
        tabela.insert("", "end", values=linha)
    tema.texto_ajuda(aba_guia, rc.AVISO, LARGURA_DO_TEXTO).pack(fill="x", padx=4, pady=(0, 2))

    # --- Rodapé ---
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 10))
    aviso_copia = ctk.CTkLabel(rodape, text="", anchor="w")
    aviso_copia.pack(side="left", fill="x", expand=True)

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(side="right")

    def campos():
        return {"titulo": entrada_titulo.get(), **{chave: caixa.get("1.0", "end") for chave, caixa in caixas.items()}}

    def atualizar_lista():
        for s in rc.SITUACOES:
            botoes[s.id].configure(text=f"{s.titulo}   {_nota_na_lista(rc.melhor_nota(s.id))}")
        p = rc.progresso()
        resumo.configure(text=f"Com nota: {p['feitas']} de {p['total']}    Boas ({rc.BOA}+): {p['boas']}")

    def zerar_resultado():
        estado["resultado"] = None
        nota.configure(text="Confira o seu chamado para ver a nota.", text_color=tema.cor_par("texto"))
        for rotulo in (conta, melhor):
            rotulo.configure(text="")
        for caixa in (resultado, seu_chamado, modelo_certo):
            _escrever(caixa, "")

    def limpar():
        """Apaga o que você escreveu e escolheu nesta situação, para tentar de novo."""
        entrada_titulo.delete(0, "end")
        for caixa in caixas.values():
            caixa.delete("1.0", "end")
        tipo.set("")
        prioridade.set("")
        zerar_resultado()
        for rotulo in (mensagem, aviso_copia):
            rotulo.configure(text="")
        abas.set(ABA_ESCREVER)
        entrada_titulo.focus_set()

    def selecionar(situacao_id):
        # shortcut: trocar de situação apaga o que estava escrito sem perguntar (nada é guardado), pedir confirmação só se alguém perder texto sem querer
        s = rc.situacao(situacao_id)
        if estado["id"] is not None:
            botoes[estado["id"]].configure(fg_color="transparent")
        estado["id"] = s.id
        botoes[s.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=s.titulo)
        _escrever(relato, rc.relato(s))
        limpar()
        return s

    def conferir():
        """O resultado da conferência, ou None se não havia nada escrito (a mensagem diz o que fazer). A nota é guardada se for a melhor até agora."""
        aviso_copia.configure(text="")
        try:
            r = rc.conferir(estado["id"], campos(), tipo.get(), prioridade.get())
        except rc.ErroChamado as erro:
            zerar_resultado()
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        _dizer(mensagem, "")
        try:
            melhor_nota = rc.registrar(estado["id"], r.nota)
        except Exception as erro:  # Banco travado: o resultado aparece mesmo assim, só a nota não fica guardada
            print_log(f"Escrever um bom chamado: não guardei a nota de {estado['id']} ({erro}).")
            melhor_nota = None
        estado["resultado"] = r
        nota.configure(text=f"Nota {r.nota} de 100", text_color=tema.cor_par("sucesso" if r.nota >= rc.BOA else "aviso" if r.nota >= 60 else "erro"))
        conta.configure(text=f"{rc.veredito(r.nota)}\n{r.conta}")
        _dizer(melhor, f"Sua melhor nota nesta situação: {melhor_nota} de 100." if melhor_nota is not None else "Não consegui guardar a nota agora (o banco está ocupado).",
               "texto_secundario" if melhor_nota is not None else "aviso")
        resultado.configure(state="normal")
        resultado.delete("1.0", "end")
        for i in r.itens:
            resultado.insert("end", rc.cabecalho_do_item(i) + "\n", "ok" if i.ok else "erro")
            resultado.insert("end", i.mensagem + "\n\n")
        resultado.configure(state="disabled")
        resultado.yview_moveto(0)
        _escrever(seu_chamado, rc.texto_do_chamado(campos(), tipo.get(), prioridade.get()))
        _escrever(modelo_certo, rc.texto_do_modelo(estado["id"]))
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
        return copiar(rc.MODELO_EM_BRANCO)

    def copiar_modelo():
        return copiar(rc.texto_do_modelo(estado["id"]) if estado["resultado"] else "", "Confira o seu chamado primeiro: o modelo aparece depois da conferência.")

    def conferir_com_atalho(_evento=None):
        conferir()
        return "break"  # Sem isso o Ctrl+Enter ainda quebraria a linha na caixa de texto

    for s in rc.SITUACOES:
        botoes[s.id] = ctk.CTkButton(lista, text="", anchor="w", height=26, font=tema.fonte(12), fg_color="transparent", text_color=tema.cor_par("texto"),
                                     hover_color=tema.cor_par("nav_ativo"), command=lambda i=s.id: selecionar(i))
        botoes[s.id].pack(fill="x", pady=1)
    for campo in (entrada_titulo, *caixas.values()):
        campo.bind("<Control-Return>", conferir_com_atalho)
    dialogo.bind("<Escape>", fechar)
    atualizar_lista()
    selecionar(next((s.id for s in rc.SITUACOES if rc.melhor_nota(s.id) is None), rc.SITUACOES[0].id))  # Continua de onde parou
    entrada_titulo.focus_set()
    return {"dialogo": dialogo, "abas": abas, "botoes": botoes, "selecionar": selecionar, "resumo": resumo, "titulo": titulo, "relato": relato,
            "entrada_titulo": entrada_titulo, "caixas": caixas, "tipo": tipo, "prioridade": prioridade, "botao_conferir": botao_conferir, "conferir": conferir,
            "atalho_conferir": conferir_com_atalho, "botao_limpar": botao_limpar, "limpar": limpar, "mensagem": mensagem, "nota": nota, "conta": conta,
            "melhor": melhor, "resultado": resultado, "seu_chamado": seu_chamado, "modelo_certo": modelo_certo, "botao_copiar_branco": botao_copiar_branco,
            "botao_copiar_branco2": botao_copiar_branco2, "copiar_branco": copiar_branco, "botao_copiar_modelo": botao_copiar_modelo, "copiar_modelo": copiar_modelo,
            "aviso_copia": aviso_copia, "guia": guia, "tabela": tabela, "fechar": fechar, "botao_fechar": botao_fechar, "estado": estado}
