"""Janela do Treino de Active Directory e Microsoft 365: à esquerda as 12 situações (com o nível e a melhor nota), à direita o pedido do chamado, as opções de cada passo,
a explicação na hora e, no fim, a nota com o procedimento correto, as ferramentas relacionadas e a armadilha mais comum. O aviso de que as situações são inventadas fica
embaixo, em toda tela. O conteúdo e as regras estão em treino_ad_m365; só a melhor nota de cada situação fica no banco. Sem IA e sem internet."""
import random
from tkinter import TclError

import customtkinter as ctk

import modules.treino_ad_m365 as ad
import modules.ui_tema as tema

LARGURA_DA_LISTA = 290
LARGURA_DO_TEXTO = 560  # O que sobra dos 940 da janela depois da lista, das margens e da barra de rolagem
# shortcut: cada opção responde só ao clique (sem as teclas 1 a 4) e o texto dela tem de caber em uma linha do botão (o teste mede);
# acrescentar as teclas e a quebra de linha do botão se um dia o conteúdo pedir textos maiores


def _nota_guardada(situacao_id):
    try:
        return ad.melhor_nota(situacao_id)
    except Exception:  # Banco ocupado: a janela abre mesmo assim, só sem a nota
        return None


def _ao_topo(rolagem):
    try:
        rolagem._parent_canvas.yview_moveto(0)  # Não há método público para voltar ao topo; sem isso a tela nova ficaria na altura da anterior
    except (AttributeError, TclError):
        pass


def _pintar(botao, nome_da_cor):
    botao.configure(fg_color=tema.cor_par(nome_da_cor), text_color=tema.TEXTO_SOBRE_COR)


def abrir(root):
    dialogo = tema.criar_dialogo(root, ad.TITULO, 940, 700)
    estado = {"id": None, "semente": 0, "passo": 0, "ordem": [], "escolhas": [], "respondida": False, "fim": False}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: as 12 situações ---
    esquerda = ctk.CTkScrollableFrame(dialogo, width=LARGURA_DA_LISTA, fg_color="transparent")
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    tema.titulo_secao(esquerda, "Situações").pack(fill="x", padx=6)
    progresso = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 30)
    progresso.pack(fill="x", padx=6, pady=(0, 4))
    botoes, notas = {}, {}
    for s in ad.SITUACOES:
        botoes[s["id"]] = ctk.CTkButton(esquerda, text=s["titulo"], anchor="w", height=28, font=tema.fonte(13), fg_color="transparent", text_color=tema.cor_par("texto"),
                                        hover_color=tema.cor_par("nav_ativo"), command=lambda i=s["id"]: iniciar(i))
        botoes[s["id"]].pack(fill="x", pady=(6, 0))
        notas[s["id"]] = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 30)
        notas[s["id"]].pack(fill="x", padx=(14, 0))

    # --- Direita: a barra de baixo primeiro (os botões não somem se a janela ficar baixa) e, acima dela, o conteúdo que rola ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    rodape = ctk.CTkFrame(direita, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", pady=(6, 0))
    botao_refazer = ctk.CTkButton(rodape, text="🔁 Refazer", width=130, state="disabled", command=lambda: iniciar(estado["id"]))
    botao_refazer.pack(side="left")
    botao_proximo = ctk.CTkButton(rodape, text="Escolha uma situação", width=190, state="disabled", command=lambda: avancar())
    botao_proximo.pack(side="right")
    rolagem = ctk.CTkScrollableFrame(direita, fg_color="transparent")
    rolagem.pack(fill="both", expand=True)
    quadros = {nome: ctk.CTkFrame(rolagem, fg_color="transparent") for nome in ("intro", "passo", "fim")}

    def mostrar(nome):
        for quadro in quadros.values():
            quadro.pack_forget()
        quadros[nome].pack(fill="x", expand=True)
        _ao_topo(rolagem)

    def rotulo(pai, tamanho=13, negrito=False, cor=None):
        return ctk.CTkLabel(pai, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", font=tema.fonte(tamanho, negrito),
                            **({"text_color": tema.cor_par(cor)} if cor else {}))

    # Tela 1: como funciona (a janela abre aqui)
    tema.titulo_secao(quadros["intro"], ad.TITULO).pack(fill="x", padx=8, pady=(4, 6))
    for texto in (ad.INTRO, ad.LIMITES):
        r = rotulo(quadros["intro"])
        r.configure(text=texto)
        r.pack(fill="x", padx=8, pady=(0, 10))

    # Tela 2: uma situação, um passo por vez
    q = quadros["passo"]
    titulo = rotulo(q, 17, True)
    titulo.pack(fill="x", padx=8, pady=(4, 0))
    nivel = tema.texto_ajuda(q, "", LARGURA_DO_TEXTO)
    nivel.pack(fill="x", padx=8)
    cartao = ctk.CTkFrame(q, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao.pack(fill="x", padx=8, pady=(6, 0))
    pedido = ctk.CTkLabel(cartao, text="", wraplength=LARGURA_DO_TEXTO - 30, justify="left", anchor="w")
    pedido.pack(fill="x", padx=14, pady=10)
    passo = rotulo(q, 12, cor="texto_secundario")
    passo.pack(fill="x", padx=8, pady=(10, 0))
    pergunta = rotulo(q, 15, True)
    pergunta.pack(fill="x", padx=8, pady=(2, 6))
    opcoes = []
    for posicao in range(ad.MAX_OPCOES):
        botao = ctk.CTkButton(q, text="", anchor="w", height=40, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                              command=lambda p=posicao: escolher(p))
        botao.pack(fill="x", padx=8, pady=3)
        opcoes.append(botao)
    feedback = rotulo(q)
    feedback.pack(fill="x", padx=8, pady=(10, 0))
    dica = rotulo(q, cor="sucesso")  # Só aparece quando você erra: qual era a certa e por quê

    # Tela 3: o resumo da situação
    fim = quadros["fim"]
    fim_titulo = rotulo(fim, 17, True)
    fim_titulo.pack(fill="x", padx=8, pady=(4, 2))
    fim_nota = ctk.CTkLabel(fim, text="", anchor="w", font=tema.fonte(24, True))
    fim_nota.pack(fill="x", padx=8)
    fim_detalhe = rotulo(fim, cor="texto_secundario")
    fim_detalhe.pack(fill="x", padx=8, pady=(2, 0))
    fim_partes = []  # (título, texto) de cada parte; o conteúdo vem de partes_do_fim()
    for _ in ad.partes_do_fim(ad.SITUACOES[0]["id"]):
        parte_titulo = tema.titulo_secao(fim, "")
        parte_titulo.pack(fill="x", padx=8, pady=(14, 2))
        parte_texto = rotulo(fim)
        parte_texto.pack(fill="x", padx=8)
        fim_partes.append((parte_titulo, parte_texto))

    # Embaixo, em toda tela: o aviso de que as situações são inventadas, e o botão de fechar
    def fechar(evento=None):  # O botão e a tecla Esc chamam esta
        dialogo.destroy()

    aviso = tema.texto_ajuda(dialogo, ad.AVISO, 800)
    aviso.grid(row=1, column=0, columnspan=2, sticky="we", padx=14, pady=(6, 0))
    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=100, command=fechar)
    botao_fechar.grid(row=2, column=1, sticky="e", padx=10, pady=8)

    def atualizar_lista():
        for s in ad.SITUACOES:
            notas[s["id"]].configure(text=f"{ad.NIVEIS[s['nivel']]} · {ad.rotulo_da_nota(_nota_guardada(s['id']))}")
            botoes[s["id"]].configure(fg_color=tema.cor_par("nav_ativo") if s["id"] == estado["id"] else "transparent")
        try:
            p = ad.progresso()
            progresso.configure(text=f"{p['feitas']} de {p['total']} situações feitas • {p['boas']} com nota boa")
        except Exception:  # Banco ocupado: sem a contagem, a lista continua funcionando
            progresso.configure(text=f"{len(ad.SITUACOES)} situações")

    def montar_passo():
        s, i = ad.situacao(estado["id"]), estado["passo"]
        lista = ad.opcoes(estado["id"], i)
        estado["ordem"] = ad.ordem_das_opcoes(estado["id"], i, estado["semente"])
        estado["respondida"] = False
        passo.configure(text=f"Passo {i + 1} de {len(s['passos'])}")
        pergunta.configure(text=s["passos"][i][0])
        for botao in opcoes:
            botao.pack_forget()
        for botao, indice in zip(opcoes, estado["ordem"]):  # Passo de 3 opções: o quarto botão fica escondido
            botao.configure(text=lista[indice][0], fg_color="transparent", text_color=tema.cor_par("texto"), hover=True)
            botao.pack(fill="x", padx=8, pady=3, before=feedback)
        feedback.configure(text="")
        dica.pack_forget()
        botao_proximo.configure(state="disabled", text="Próximo passo ➜" if i < len(s["passos"]) - 1 else "Ver o resumo ➜")
        _ao_topo(rolagem)

    def escolher(posicao):
        if estado["id"] is None or estado["fim"] or estado["respondida"] or not 0 <= posicao < len(estado["ordem"]):  # Uma resposta por passo
            return None
        i, indice = estado["passo"], estado["ordem"][posicao]
        acertou, porque = ad.responder(estado["id"], i, indice)
        estado["respondida"] = True
        estado["escolhas"].append(indice)
        for botao in opcoes:
            botao.configure(hover=False)
        _pintar(opcoes[posicao], "sucesso" if acertou else "erro")
        if acertou:
            feedback.configure(text=f"✔ Certo! {porque}", text_color=tema.cor_par("sucesso"))
        else:
            certa_texto, certa_porque = ad.opcoes(estado["id"], i)[ad.MELHOR]
            _pintar(opcoes[estado["ordem"].index(ad.MELHOR)], "sucesso")
            feedback.configure(text=f"✘ Não é o melhor passo agora. {porque}", text_color=tema.cor_par("erro"))
            dica.configure(text=f"✔ O certo era: {certa_texto}\n{certa_porque}")
            dica.pack(fill="x", padx=8, pady=(8, 0), after=feedback)
        botao_proximo.configure(state="normal")
        return acertou

    def concluir():
        antes = _nota_guardada(estado["id"])
        try:
            n, melhor = ad.registrar(estado["id"], estado["escolhas"])
        except Exception:  # Banco ocupado: o resumo aparece mesmo assim, só que sem guardar a nota
            n, melhor = ad.nota(estado["id"], estado["escolhas"]), None
        certos = ad.acertos(estado["id"], estado["escolhas"])
        estado["fim"] = True
        fim_titulo.configure(text=ad.situacao(estado["id"])["titulo"])
        fim_nota.configure(text=f"Nota {n} de 100", text_color=tema.cor_par("sucesso" if n >= ad.NOTA_BOA else "aviso" if n >= 50 else "erro"))
        treinar = "" if n >= ad.NOTA_BOA else f" A nota boa começa em {ad.NOTA_BOA}: refaça para treinar."
        fim_detalhe.configure(text=f"{sum(certos)} de {len(certos)} passos certos de primeira. {ad.texto_das_marcas(certos)}\n{ad.frase_do_recorde(antes, n, melhor)}{treinar}")
        for (parte_titulo, parte_texto), (nome, linhas) in zip(fim_partes, ad.partes_do_fim(estado["id"])):
            parte_titulo.configure(text=nome)
            parte_texto.configure(text="\n".join(linhas))
        botao_proximo.configure(state="normal", text="➡ Próxima situação")
        mostrar("fim")
        atualizar_lista()

    def avancar():
        if estado["fim"]:
            iniciar(ad.proxima(estado["id"]))
        elif estado["respondida"]:
            if estado["passo"] < len(ad.situacao(estado["id"])["passos"]) - 1:
                estado["passo"] += 1
                montar_passo()
            else:
                concluir()

    def iniciar(situacao_id, semente=None):
        s = ad.situacao(situacao_id)
        estado.update(id=situacao_id, semente=random.randrange(ad.MAX_SEMENTE) if semente is None else semente, passo=0, escolhas=[], fim=False)
        titulo.configure(text=s["titulo"])
        nivel.configure(text=ad.NIVEIS[s["nivel"]])
        pedido.configure(text=s["pedido"])
        botao_refazer.configure(state="normal")
        montar_passo()
        mostrar("passo")
        atualizar_lista()

    dialogo.bind("<Escape>", fechar)
    atualizar_lista()
    mostrar("intro")
    return {"dialogo": dialogo, "quadros": quadros, "estado": estado, "progresso": progresso, "botoes": botoes, "notas": notas, "aviso": aviso, "iniciar": iniciar,
            "titulo": titulo, "nivel": nivel, "pedido": pedido, "passo": passo, "pergunta": pergunta, "opcoes": opcoes, "feedback": feedback, "dica": dica,
            "proximo": botao_proximo, "refazer": botao_refazer, "escolher": escolher, "fim_titulo": fim_titulo, "fim_nota": fim_nota, "fim_detalhe": fim_detalhe,
            "fim_partes": fim_partes, "rolagem": rolagem, "fechar": fechar, "botao_fechar": botao_fechar}
