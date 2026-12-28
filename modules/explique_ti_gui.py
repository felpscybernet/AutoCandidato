"""Janela "Explique em 20 segundos": à esquerda os conceitos de TI que mais caem em entrevista (filtro por área, a melhor nota de cada um, os de nota baixa e os
ainda não treinados primeiro); à direita o conceito escolhido, a caixa para a sua explicação com a contagem de palavras e de segundos ao vivo e o botão Conferir.
Depois da conferência aparecem a nota (com a conta à mostra), o que cada item achou e, só então, a explicação-modelo, a analogia, a pergunta que o entrevistador
faz em seguida e o erro mais comum. A lógica está em explique_ti: a conferência é local, sem IA e sem internet. No banco do app ficam só a melhor nota, as
tentativas e a data de cada conceito: o texto que você escreve nunca é guardado."""
import customtkinter as ctk

from .utils import print_log
import modules.explique_ti as explique
import modules.ui_tema as tema

TITULO = "🗣 Explique em 20 segundos"
LARGURA_DA_LISTA = 330
LARGURA_DO_TEXTO = 550  # Cabe na parte da direita da janela de 940 de largura, já descontada a barra de rolagem
TODAS = "Todas as áreas"
COR_DO_ESTADO = {"ok": "sucesso", "aviso": "aviso", "erro": "erro"}
AVISO_DO_BANCO = "Não consegui ler as suas notas agora: o banco do app não respondeu. A lista aparece sem notas."
AJUDA = ("Escolha um conceito, escreva como você o explicaria numa entrevista, em uns 20 segundos (de 30 a 60 palavras), e aperte Conferir. A conferência é feita aqui, "
         "sem IA e sem internet: ela procura as ideias-chave e olha tamanho, siglas, analogia e muletas de fala (tipo, né...). Ela confere palavras, não entende o sentido: "
         "compare com o modelo, que só aparece depois. Os modelos são resumos de conhecimento geral de TI, escritos sem consultar fontes oficiais: confira os detalhes na "
         "documentação antes de repetir numa entrevista. O texto que você escreve não é guardado; ficam só a melhor nota, as tentativas e a data.")
DICA = ("Aqui vão a sua nota, o que cada conferência achou e, só depois de conferir, a explicação-modelo, a analogia, a pergunta que o entrevistador faz em seguida e "
        "o erro mais comum. Escreva a sua explicação e aperte Conferir.")


def _rotulo(c, p):
    """“✔ 85  DNS” ou “○ --  DNS”: a marca, a melhor nota e o nome."""
    return f"{explique.marca(p)} {p.melhor if p else '--':>3}  {c.nome}"


def _cor_do_contador(palavras):
    if palavras < explique.IDEAL_MIN:
        return "texto_secundario"  # Quem ainda está escrevendo não leva bronca por estar curto
    return "sucesso" if palavras <= explique.IDEAL_MAX else "aviso" if palavras <= explique.AVISO_LONGO else "erro"


def abrir(root):
    dialogo = tema.criar_dialogo(root, TITULO, 940, 700)
    estado = {"conceito": None, "area": None, "conferido": False, "feitos": {}, "leu": True}  # leu: False se o banco falhou na última leitura das notas
    botoes = {}
    refs = {"dialogo": dialogo, "estado": estado, "botoes": botoes}

    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", padx=14, pady=(0, 10))  # O rodapé primeiro: com a janela baixa, é o corpo que encolhe
    status = ctk.CTkLabel(rodape, text="", anchor="w", justify="left", font=tema.fonte(12), wraplength=LARGURA_DO_TEXTO + 150)
    status.pack(side="left", fill="x", expand=True)
    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=lambda: fechar())
    botao_fechar.pack(side="right")
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(8, 4))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(1, weight=1)
    tema.texto_ajuda(corpo, AJUDA, wraplength=LARGURA_DA_LISTA + LARGURA_DO_TEXTO + 20).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))

    # --- Esquerda: o filtro por área e os conceitos ---
    esquerda = ctk.CTkFrame(corpo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=1, column=0, sticky="ns", padx=(0, 8))
    esquerda.pack_propagate(False)
    filtro = ctk.CTkOptionMenu(esquerda, values=[TODAS, *explique.AREAS], command=lambda valor: filtrar(valor))
    filtro.pack(fill="x", padx=4, pady=(0, 4))
    resumo_da_lista = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w", justify="left", wraplength=LARGURA_DA_LISTA - 20)
    resumo_da_lista.pack(fill="x", padx=6, pady=(0, 4))
    lista = ctk.CTkScrollableFrame(esquerda, fg_color="transparent")
    lista.pack(fill="both", expand=True)
    for c in explique.CONCEITOS:
        botoes[c.id] = ctk.CTkButton(lista, text="", anchor="w", height=30, font=tema.fonte(12), fg_color="transparent", text_color=tema.cor_par("texto"),
                                     command=lambda i=c.id: selecionar(i))

    # --- Direita: o conceito, a caixa de texto, os botões e o resultado ---
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=1, column=1, sticky="nsew")
    titulo = ctk.CTkLabel(direita, text="", font=tema.fonte(17, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    titulo.pack(fill="x", padx=6)
    meta = ctk.CTkLabel(direita, text="", font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    meta.pack(fill="x", padx=6)
    pergunta = ctk.CTkLabel(direita, text="", font=tema.fonte(13), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    pergunta.pack(fill="x", padx=6, pady=(6, 2))
    caixa = ctk.CTkTextbox(direita, height=110, wrap="word", font=tema.fonte(14))
    caixa.pack(fill="x", padx=6)
    contador = ctk.CTkLabel(direita, text="", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    contador.pack(fill="x", padx=6, pady=(2, 0))
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x", padx=6, pady=(6, 4))
    botao_conferir = ctk.CTkButton(barra, text="✔ Conferir", width=110, command=lambda: conferir())
    botao_sortear = ctk.CTkButton(barra, text="🎲 Sortear um conceito", width=170, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                  command=lambda: sortear())
    botao_copiar = ctk.CTkButton(barra, text="📋 Copiar a explicação-modelo", width=230, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                 command=lambda: copiar_modelo())
    botao_conferir.pack(side="left")
    botao_sortear.pack(side="left", padx=8)
    botao_copiar.pack(side="left")
    resultado = ctk.CTkScrollableFrame(direita, fg_color="transparent", height=120)
    resultado.pack(fill="both", expand=True)
    dica = tema.texto_ajuda(resultado, DICA, wraplength=LARGURA_DO_TEXTO - 30)
    dica.pack(fill="x", padx=6, pady=6)
    conteudo = ctk.CTkFrame(resultado, fg_color="transparent")  # Só aparece depois de conferir: antes, nada do resultado nem do modelo está na tela
    nota = ctk.CTkLabel(conteudo, text="", font=tema.fonte(18, True), anchor="w")
    nota.pack(fill="x")
    resumo = ctk.CTkLabel(conteudo, text="", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 30)
    resumo.pack(fill="x")
    linhas = {}  # chave da conferência -> o rótulo dela
    for chave, _, _ in explique.CONFERENCIAS:
        linhas[chave] = ctk.CTkLabel(conteudo, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 30, font=tema.fonte(12))
        linhas[chave].pack(fill="x", pady=3)
    conta = tema.texto_ajuda(conteudo, "", wraplength=LARGURA_DO_TEXTO - 30)
    conta.pack(fill="x", pady=(2, 8))
    textos_do_modelo = {}  # modelo, analogia, acompanhamento, erro -> o rótulo de cada um
    for chave, cabecalho in (("modelo", "Explicação-modelo (uns 20 segundos de fala)"), ("analogia", "Analogia do dia a dia"),
                             ("acompanhamento", "A pergunta que o entrevistador faz em seguida"), ("erro", "O erro mais comum")):
        tema.titulo_secao(conteudo, cabecalho).pack(fill="x", pady=(6, 0))
        textos_do_modelo[chave] = ctk.CTkLabel(conteudo, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 30, font=tema.fonte(13))
        textos_do_modelo[chave].pack(fill="x")

    def lido(texto_da_caixa):
        return texto_da_caixa.get("1.0", "end-1c")

    def dizer(texto, cor="texto_secundario"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def contar(_evento=None):
        """Palavras e segundos de fala do que está na caixa, ao vivo."""
        n = explique.contar_palavras(lido(caixa))
        s = explique.tempo_estimado(n)
        contador.configure(text=f"{n} {'palavra' if n == 1 else 'palavras'} · uns {s} s de fala · meta: de {explique.IDEAL_MIN} a {explique.IDEAL_MAX} palavras (uns 20 s)",
                           text_color=tema.cor_par(_cor_do_contador(n)))
        return n

    def limpar_resultado():
        for rotulo in (nota, resumo, conta, *linhas.values(), *textos_do_modelo.values()):
            rotulo.configure(text="")
        conteudo.pack_forget()
        dica.pack(fill="x", padx=6, pady=6)
        estado["conferido"] = False

    def atualizar_meta():
        c = estado["conceito"]
        meta.configure(text=f"{c.area} · {explique.texto_do_progresso(estado['feitos'].get(c.id))}")

    def atualizar_lista():
        """Lê as notas uma vez, põe a lista na ordem de treinar e devolve os conceitos que estão nela. Banco travado: a lista aparece sem notas."""
        estado["leu"] = True
        try:
            estado["feitos"] = explique.progressos()
        except Exception as erro:
            print_log(f"Explique em 20 segundos: não li as notas ({erro.__class__.__name__}).")
            estado["feitos"], estado["leu"] = {}, False
            dizer(AVISO_DO_BANCO, "aviso")
        conceitos = explique.ordem(estado["area"], estado["feitos"])
        for botao in botoes.values():
            botao.pack_forget()
        for c in conceitos:
            botoes[c.id].configure(text=_rotulo(c, estado["feitos"].get(c.id)))
            botoes[c.id].pack(fill="x", padx=2, pady=1)
        resumo_da_lista.configure(text=explique.resumo_da_lista(conceitos, estado["feitos"]))
        return conceitos

    def selecionar(id_do_conceito):
        c = explique.conceito(id_do_conceito)
        anterior = estado["conceito"]
        if anterior is not None:
            botoes[anterior.id].configure(fg_color="transparent")
        estado["conceito"] = c
        botoes[c.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=c.nome)
        atualizar_meta()
        pergunta.configure(text=f"Como você explicaria “{c.nome}” numa entrevista, em uns 20 segundos e com palavras simples?")
        caixa.delete("1.0", "end")
        limpar_resultado()
        contar()
        dizer("" if estado["leu"] else AVISO_DO_BANCO, "aviso")
        caixa.focus_set()
        return c

    def filtrar(valor):
        area = valor if valor in explique.AREAS else None
        estado["area"] = area
        filtro.set(area or TODAS)
        conceitos = atualizar_lista()
        atual = estado["conceito"]
        if conceitos and (atual is None or atual.id not in {c.id for c in conceitos}):
            selecionar(conceitos[0].id)
        return conceitos

    def conferir():
        """Confere o texto da caixa, mostra nota, conferências e modelo e guarda a nota (só a nota). Devolve o resultado, ou None se a caixa não tem texto."""
        c = estado["conceito"]
        r = explique.conferir(c, lido(caixa))
        if r.nota is None:
            dizer("Escreva a sua explicação antes de conferir: o modelo aparece depois.", "aviso")
            return None
        nota.configure(text=f"Nota: {r.nota} de 100", text_color=tema.cor_par("sucesso" if r.nota >= 80 else "aviso" if r.nota >= 50 else "erro"))
        resumo.configure(text=r.resumo)
        for x in r.conferencias:
            linhas[x.chave].configure(text=f"{explique.ICONES[x.estado]} {x.titulo} ({x.pontos}/{x.maximo}): {x.mensagem}", text_color=tema.cor_par(COR_DO_ESTADO[x.estado]))
        conta.configure(text=r.conta)
        for chave, texto in (("modelo", c.modelo), ("analogia", c.analogia), ("acompanhamento", f"{c.pergunta}\nResposta curta: {c.resposta}"), ("erro", c.erro)):
            textos_do_modelo[chave].configure(text=texto)
        dica.pack_forget()
        conteudo.pack(fill="x", padx=6)
        estado["conferido"] = True
        try:
            novo, antes = explique.registrar(c.id, r.nota)
        except Exception as erro:  # Banco travado: o resultado aparece do mesmo jeito, só não fica guardado
            print_log(f"Explique em 20 segundos: não guardei a nota ({erro.__class__.__name__}).")
            mensagem, cor = "Veja o resultado abaixo. Não consegui guardar a nota agora: o banco do app não respondeu.", "aviso"
        else:
            if antes is None:
                mensagem, cor = f"✔ Primeira nota deste conceito guardada: {r.nota}." + ("" if r.nota == 100 else " Leia o modelo abaixo e tente de novo para subir."), "sucesso"
            elif r.nota > antes:
                mensagem, cor = f"✔ Nova melhor nota: {r.nota} (antes era {antes}).", "sucesso"
            else:
                mensagem, cor = f"A sua melhor nota continua {novo.melhor} (esta foi {r.nota}). A tentativa {novo.tentativas} ficou guardada.", "texto_secundario"
        atualizar_lista()  # De novo na ordem: o que acabou de ir bem desce, e o próximo que precisa de treino sobe
        atualizar_meta()
        dizer(mensagem, cor)
        return r

    def copiar_modelo():
        if not estado["conferido"]:
            dizer("Confira a sua explicação primeiro: o modelo aparece depois.", "aviso")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(estado["conceito"].modelo)
        dizer("✔ Explicação-modelo copiada.", "sucesso")
        return True

    def sortear():
        atual = estado["conceito"]
        c = explique.sortear(estado["area"], ultimo=atual.id if atual else None)
        selecionar(c.id)
        dizer(f"Sorteado: {c.nome}. Escreva a sua explicação e aperte Conferir.", "texto_secundario")
        return c

    def fechar(_evento=None):
        dialogo.destroy()

    # shortcut: o contador só se atualiza ao soltar uma tecla; colar com o botão do meio do mouse só aparece na próxima tecla ou ao conferir. Melhorar se alguém reclamar.
    caixa.bind("<KeyRelease>", contar)
    dialogo.bind("<Escape>", fechar)
    conceitos_na_lista = atualizar_lista()
    selecionar(conceitos_na_lista[0].id)
    refs.update(filtro=filtro, resumo_da_lista=resumo_da_lista, lista=lista, titulo=titulo, meta=meta, pergunta=pergunta, caixa=caixa, contador=contador,
                botao_conferir=botao_conferir, botao_sortear=botao_sortear, botao_copiar=botao_copiar, botao_fechar=botao_fechar, status=status, resultado=resultado,
                dica=dica, conteudo=conteudo, nota=nota, resumo=resumo, linhas=linhas, conta=conta, modelo=textos_do_modelo["modelo"],
                analogia=textos_do_modelo["analogia"], acompanhamento=textos_do_modelo["acompanhamento"], erro=textos_do_modelo["erro"], direita=direita,
                esquerda=esquerda, selecionar=selecionar, filtrar=filtrar, conferir=conferir, sortear=sortear, copiar_modelo=copiar_modelo, contar=contar, fechar=fechar)
    return refs
