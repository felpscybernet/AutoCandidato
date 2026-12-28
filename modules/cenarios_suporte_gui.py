"""Janela dos Cenários de suporte: a lista com a melhor nota de cada cenário, o cenário passo a passo (4 opções e a resposta na hora, com o porquê)
e o resumo do fim, com a sequência ideal e a frase para contar na entrevista. Sem IA e sem internet."""
import random

import customtkinter as ctk

import modules.cenarios_suporte as cenarios
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 780  # Cabe na janela de 860 de largura, com as margens
# shortcut: as opções só respondem ao clique (sem teclas 1 a 4) e o texto de cada uma tem de caber em uma linha (o teste confere);
# acrescentar as teclas e a quebra de linha do botão se um dia o conteúdo pedir textos maiores


def _texto_da_nota(nota):
    if nota is None:
        return "ainda não feito"
    return f"{'⭐ ' if nota == cenarios.RODADAS else ''}{nota} de {cenarios.RODADAS}"


def _nota_guardada(cenario_id):
    try:
        return cenarios.melhor_nota(cenario_id)
    except Exception:  # Banco ocupado: a janela abre mesmo assim, só sem a nota
        return None


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🎧 Cenários de suporte", 860, 700)
    estado = {"id": None, "semente": 0, "rodada": 0, "ordem": [], "escolhas": [], "respondida": False}
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True)
    telas = {nome: ctk.CTkFrame(corpo, fg_color="transparent") for nome in ("lista", "cenario", "fim")}

    def mostrar(nome):
        for tela in telas.values():
            tela.pack_forget()
        telas[nome].pack(fill="both", expand=True)

    def botao_claro(master, texto, largura, comando):
        return ctk.CTkButton(master, text=texto, width=largura, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=comando)

    # --- Tela 1: a lista de cenários ---
    lista = telas["lista"]
    ctk.CTkButton(lista, text="Fechar", width=100, command=dialogo.destroy).pack(side="bottom", anchor="e", padx=16, pady=(0, 12))
    progresso = ctk.CTkLabel(lista, text="", anchor="w", font=tema.fonte(15, True))
    progresso.pack(fill="x", padx=16, pady=(14, 2))
    tema.texto_ajuda(lista, "Treino para entrevista de help desk e suporte N1 e N2. Escolha uma situação do dia a dia: em 3 passos você escolhe o que "
                     "faria e vê na hora o porquê. A sua melhor nota de cada cenário fica guardada neste computador.", LARGURA_DO_TEXTO).pack(fill="x", padx=16)
    rolagem = ctk.CTkScrollableFrame(lista, fg_color="transparent")
    rolagem.pack(fill="both", expand=True, padx=12, pady=8)
    botoes, notas = {}, {}
    for c in cenarios.CENARIOS:
        linha = ctk.CTkFrame(rolagem, fg_color="transparent")
        linha.pack(fill="x", pady=2)
        notas[c["id"]] = ctk.CTkLabel(linha, text="", width=120, anchor="e", text_color=tema.cor_par("texto_secundario"))
        notas[c["id"]].pack(side="right", padx=(8, 4))
        botoes[c["id"]] = ctk.CTkButton(linha, text=c["titulo"], anchor="w", height=36, fg_color="transparent", border_width=1,
                                        text_color=tema.cor_par("texto"), command=lambda i=c["id"]: iniciar(i))
        botoes[c["id"]].pack(side="left", fill="x", expand=True)

    def atualizar_lista():
        for c in cenarios.CENARIOS:
            notas[c["id"]].configure(text=_texto_da_nota(_nota_guardada(c["id"])))
        try:
            p = cenarios.progresso()
            progresso.configure(text=f"{p['feitos']} de {p['total']} cenários feitos • {p['perfeitos']} com a nota máxima")
        except Exception:  # Banco ocupado: sem a contagem, a lista continua funcionando
            progresso.configure(text=f"{len(cenarios.CENARIOS)} cenários")

    # --- Tela 2: o cenário, uma rodada por vez ---
    tela = telas["cenario"]
    rodape = ctk.CTkFrame(tela, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", padx=16, pady=(0, 12))  # Embaixo primeiro: os botões não somem se a janela ficar baixa
    botao_voltar = botao_claro(rodape, "← Lista de cenários", 160, lambda: voltar())
    botao_voltar.pack(side="left")
    botao_proxima = ctk.CTkButton(rodape, text="Próxima ➜", width=160, state="disabled", command=lambda: avancar())
    botao_proxima.pack(side="right")
    titulo = ctk.CTkLabel(tela, text="", anchor="w", font=tema.fonte(17, True))
    titulo.pack(fill="x", padx=16, pady=(14, 4))
    cartao = ctk.CTkFrame(tela, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao.pack(fill="x", padx=16)
    situacao = ctk.CTkLabel(cartao, text="", wraplength=LARGURA_DO_TEXTO - 30, justify="left", anchor="w")
    situacao.pack(fill="x", padx=14, pady=10)
    passo = ctk.CTkLabel(tela, text="", anchor="w", font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"))
    passo.pack(fill="x", padx=16, pady=(12, 0))
    pergunta = ctk.CTkLabel(tela, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", font=tema.fonte(15, True))
    pergunta.pack(fill="x", padx=16, pady=(2, 8))
    opcoes = []
    for posicao in range(cenarios.OPCOES):
        botao = ctk.CTkButton(tela, text="", anchor="w", height=40, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                              command=lambda p=posicao: escolher(p))
        botao.pack(fill="x", padx=16, pady=3)
        opcoes.append(botao)
    feedback = ctk.CTkLabel(tela, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", font=tema.fonte(13))
    feedback.pack(fill="x", padx=16, pady=(10, 0))
    dica = ctk.CTkLabel(tela, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", text_color=tema.cor_par("sucesso"), font=tema.fonte(13))

    def montar_rodada():
        r = estado["rodada"]
        textos = cenarios.opcoes(estado["id"], r)
        estado["ordem"] = cenarios.ordem_das_opcoes(estado["id"], r, estado["semente"])
        estado["respondida"] = False
        passo.configure(text=f"Passo {r + 1} de {cenarios.RODADAS}")
        pergunta.configure(text=cenarios.cenario(estado["id"])["rodadas"][r][0])
        for botao, indice in zip(opcoes, estado["ordem"]):
            botao.configure(text=textos[indice][0], fg_color="transparent", text_color=tema.cor_par("texto"), hover=True)
        feedback.configure(text="")
        dica.pack_forget()
        botao_proxima.configure(state="disabled", text="Próxima ➜" if r < cenarios.RODADAS - 1 else "Ver o resumo ➜")

    def pintar(botao, nome_da_cor):
        botao.configure(fg_color=tema.cor_par(nome_da_cor), text_color=tema.TEXTO_SOBRE_COR)

    def escolher(posicao):
        if estado["respondida"] or estado["id"] is None:  # Uma resposta por passo: depois de responder, o clique não faz nada
            return
        r, indice = estado["rodada"], estado["ordem"][posicao]
        acertou, porque = cenarios.responder(estado["id"], r, indice)
        estado["respondida"] = True
        estado["escolhas"].append(indice)
        for botao in opcoes:
            botao.configure(hover=False)
        pintar(opcoes[posicao], "sucesso" if acertou else "erro")
        if acertou:
            feedback.configure(text=f"✔ Boa escolha! {porque}", text_color=tema.cor_par("sucesso"))
        else:
            melhor_texto, melhor_porque = cenarios.melhor_opcao(estado["id"], r)
            pintar(opcoes[estado["ordem"].index(cenarios.MELHOR)], "sucesso")
            feedback.configure(text=f"✘ Não é a melhor opção. {porque}", text_color=tema.cor_par("erro"))
            dica.configure(text=f"✔ A melhor era: {melhor_texto}\n{melhor_porque}")
            dica.pack(fill="x", padx=16, pady=(8, 0), after=feedback)
        botao_proxima.configure(state="normal")

    def avancar():
        if not estado["respondida"]:
            return
        if estado["rodada"] < cenarios.RODADAS - 1:
            estado["rodada"] += 1
            montar_rodada()
        else:
            concluir()

    # --- Tela 3: o resumo do cenário ---
    fim = telas["fim"]
    rodape_fim = ctk.CTkFrame(fim, fg_color="transparent")
    rodape_fim.pack(side="bottom", fill="x", padx=16, pady=(0, 12))
    botao_refazer = ctk.CTkButton(rodape_fim, text="🔁 Refazer", width=130, command=lambda: iniciar(estado["id"]))
    botao_refazer.pack(side="left")
    botao_proximo = ctk.CTkButton(rodape_fim, text="➡ Próximo cenário", width=170, command=lambda: iniciar(cenarios.proximo(estado["id"])))
    botao_proximo.pack(side="left", padx=8)
    botao_lista = botao_claro(rodape_fim, "Lista de cenários", 160, lambda: voltar())
    botao_lista.pack(side="right")
    fim_titulo = ctk.CTkLabel(fim, text="", anchor="w", font=tema.fonte(17, True))
    fim_titulo.pack(fill="x", padx=16, pady=(14, 2))
    fim_nota = ctk.CTkLabel(fim, text="", anchor="w", font=tema.fonte(24, True))
    fim_nota.pack(fill="x", padx=16)
    fim_detalhe = ctk.CTkLabel(fim, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", text_color=tema.cor_par("texto_secundario"))
    fim_detalhe.pack(fill="x", padx=16, pady=(2, 0))
    tema.titulo_secao(fim, "A sequência ideal").pack(fill="x", padx=16, pady=(16, 2))
    fim_sequencia = ctk.CTkLabel(fim, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    fim_sequencia.pack(fill="x", padx=16)
    tema.titulo_secao(fim, "Como contar isso numa entrevista").pack(fill="x", padx=16, pady=(16, 2))
    fim_entrevista = ctk.CTkLabel(fim, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    fim_entrevista.pack(fill="x", padx=16)

    def concluir():
        antes = _nota_guardada(estado["id"])
        try:
            n, melhor = cenarios.registrar(estado["id"], estado["escolhas"])
        except Exception:  # Banco ocupado: o resumo aparece mesmo assim, só que sem guardar a nota
            n, melhor = cenarios.nota(estado["id"], estado["escolhas"]), None
        if melhor is None:
            extra = "Não consegui guardar a nota agora."
        elif antes is None:
            extra = "Primeira vez neste cenário: a nota ficou guardada."
        elif n > antes:
            extra = f"🏆 Nova melhor nota! (antes: {antes} de {cenarios.RODADAS})"
        else:
            extra = f"Sua melhor nota neste cenário: {melhor} de {cenarios.RODADAS}."
        marcas = "   ".join(f"Passo {r + 1} {'✔' if cenarios.responder(estado['id'], r, e)[0] else '✘'}" for r, e in enumerate(estado["escolhas"]))
        fim_titulo.configure(text=cenarios.cenario(estado["id"])["titulo"])
        fim_nota.configure(text=f"Você acertou {n} de {cenarios.RODADAS}",
                           text_color=tema.cor_par("sucesso" if n == cenarios.RODADAS else "aviso" if n >= 2 else "erro"))
        fim_detalhe.configure(text=f"{marcas}\n{extra}")
        fim_sequencia.configure(text="\n".join(f"{i}. {texto}" for i, texto in enumerate(cenarios.sequencia_ideal(estado["id"]), 1)))
        fim_entrevista.configure(text=f"“{cenarios.cenario(estado['id'])['entrevista']}”")
        mostrar("fim")
        atualizar_lista()

    def iniciar(cenario_id, semente=None):
        c = cenarios.cenario(cenario_id)
        estado.update(id=cenario_id, semente=random.randrange(1_000_000) if semente is None else semente, rodada=0, escolhas=[])
        titulo.configure(text=c["titulo"])
        situacao.configure(text=c["situacao"])
        montar_rodada()
        mostrar("cenario")

    def voltar():
        estado["id"] = None
        atualizar_lista()
        mostrar("lista")

    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    atualizar_lista()
    mostrar("lista")
    return {"dialogo": dialogo, "telas": telas, "estado": estado, "progresso": progresso, "botoes": botoes, "notas": notas, "iniciar": iniciar,
            "titulo": titulo, "situacao": situacao, "passo": passo, "pergunta": pergunta, "opcoes": opcoes, "feedback": feedback, "dica": dica,
            "proxima": botao_proxima, "voltar": botao_voltar, "escolher": escolher, "fim_titulo": fim_titulo, "fim_nota": fim_nota,
            "fim_detalhe": fim_detalhe, "fim_sequencia": fim_sequencia, "fim_entrevista": fim_entrevista, "refazer": botao_refazer,
            "proximo_cenario": botao_proximo, "lista_do_fim": botao_lista}
