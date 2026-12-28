"""Janela do Diagnóstico passo a passo: a lista dos 10 casos e o botão de treinar; o modo Explorar (você escolhe o resultado de cada passo de um caso de suporte até um fim,
com a causa provável, o que fazer, o que dizer ao usuário, o que registrar no chamado e quando escalar) e o modo Treinar (uma rodada de 5 sintomas, 3 opções do que fazer
primeiro, ✔ ou ✘ na hora com o porquê, botão Próxima e a nota no fim com o que revisar). A lógica está em diagnostico_guiado. Sem IA e sem internet; no banco do app
fica só a melhor nota das rodadas."""
import random

import customtkinter as ctk

from .utils import print_log
import modules.diagnostico_guiado as diag
import modules.ui_tema as tema

TITULO = diag.TITULO
LARGURA_DO_TEXTO = 800  # Cabe na janela de 880 de largura, com as margens
MAX_SAIDAS = 3  # Resultados possíveis de um passo (o teste confere que nenhum caso tem mais)
SEM_PASSOS = "Você ainda não fez nenhum passo: comece pelo que está abaixo."
# shortcut: as opções e os resultados só respondem ao clique (sem as teclas 1 a 3) e o texto de cada um tem de caber em uma linha (o teste confere);
# acrescentar as teclas e a quebra de linha do botão se um dia o conteúdo pedir textos maiores


def _melhor_nota():
    try:
        return diag.melhor_nota()
    except Exception as erro:  # Banco ocupado: a janela abre do mesmo jeito, só sem a nota
        print_log(f"Diagnóstico passo a passo: não li a melhor nota ({erro.__class__.__name__}).")
        return None


def abrir(root):
    dialogo = tema.criar_dialogo(root, TITULO, 880, 700)
    estado = {"caso": None, "caminho": [], "semente": 0, "ids": [], "q": 0, "escolhas": [], "ordem": [], "respondida": False}
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True)
    telas = {nome: ctk.CTkFrame(corpo, fg_color="transparent") for nome in ("inicio", "caso", "treino", "nota")}

    def mostrar(nome):
        for tela in telas.values():
            tela.pack_forget()
        telas[nome].pack(fill="both", expand=True)

    def claro(master, texto, comando, largura=140, **extras):
        return ctk.CTkButton(master, text=texto, width=largura, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=comando, **extras)

    def pintar(botao, nome_da_cor):
        botao.configure(fg_color=tema.cor_par(nome_da_cor), text_color=tema.TEXTO_SOBRE_COR)

    def rotulo(master, tamanho=13, negrito=False, cor=None, **extras):
        return ctk.CTkLabel(master, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", font=tema.fonte(tamanho, negrito),
                            **({"text_color": tema.cor_par(cor)} if cor else {}), **extras)

    def rolavel(tela):
        """A área que rola, depois de o rodapé da tela já estar posto: numa janela baixa (notebook com a escala do Windows aumentada) nada fica escondido."""
        quadro = ctk.CTkScrollableFrame(tela, fg_color="transparent")
        quadro.pack(fill="both", expand=True, padx=8)
        return quadro

    def ao_topo(quadro):
        try:
            quadro._parent_canvas.yview_moveto(0)  # Cada tela nova começa a ser lida de cima
        except Exception:  # Versão da biblioteca sem esse detalhe: fica onde estava
            pass

    # --- Tela 1: o começo, com a lista de casos ---
    inicio = telas["inicio"]
    ctk.CTkButton(inicio, text="Fechar", width=100, command=dialogo.destroy).pack(side="bottom", anchor="e", padx=16, pady=(0, 12))
    tema.texto_ajuda(inicio, diag.INTRO, LARGURA_DO_TEXTO).pack(fill="x", padx=16, pady=(14, 4))
    aviso = rotulo(inicio, 12, cor="aviso")
    aviso.configure(text=diag.AVISO)
    aviso.pack(fill="x", padx=16)
    linha = ctk.CTkFrame(inicio, fg_color="transparent")
    linha.pack(fill="x", padx=16, pady=(12, 2))
    botao_treinar = ctk.CTkButton(linha, text=f"🎯 Treinar uma rodada de {diag.RODADA} casos", width=290, command=lambda: iniciar_treino())
    botao_treinar.pack(side="left")
    melhor = ctk.CTkLabel(linha, text="", anchor="w", font=tema.fonte(13, True))
    melhor.pack(side="left", padx=14)
    tema.titulo_secao(inicio, "🌳 Explorar um caso passo a passo").pack(fill="x", padx=16, pady=(10, 0))
    rolagem = ctk.CTkScrollableFrame(inicio, fg_color="transparent")
    rolagem.pack(fill="both", expand=True, padx=12, pady=6)
    botoes = {}
    for c in diag.CASOS:
        botoes[c["id"]] = claro(rolagem, c["titulo"], lambda i=c["id"]: abrir_caso(i), 100, anchor="w", height=36)
        botoes[c["id"]].pack(fill="x", pady=2)

    def atualizar_melhor():
        nota = _melhor_nota()
        melhor.configure(text="Você ainda não fez nenhuma rodada." if nota is None else f"Melhor nota: {nota} de 100")

    # --- Tela 2: Explorar um caso ---
    caso_tela = telas["caso"]
    rodape = ctk.CTkFrame(caso_tela, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", padx=16, pady=(0, 12))  # Embaixo primeiro: os botões não somem se a janela ficar baixa
    botao_lista = claro(rodape, "← Lista de casos", lambda: voltar_ao_inicio(), 160)
    botao_lista.pack(side="left")
    botao_recomecar = claro(rodape, "🔁 Recomeçar", lambda: recomecar(), 130)
    botao_recomecar.pack(side="right")
    botao_voltar_passo = claro(rodape, "↩ Voltar um passo", lambda: voltar_um_passo(), 160)
    botao_voltar_passo.pack(side="right", padx=8)
    area = rolavel(caso_tela)
    titulo = rotulo(area, 17, True)
    titulo.pack(fill="x", padx=8, pady=(8, 4))
    cartao = ctk.CTkFrame(area, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao.pack(fill="x", padx=8)
    situacao = ctk.CTkLabel(cartao, text="", wraplength=LARGURA_DO_TEXTO - 40, justify="left", anchor="w")
    situacao.pack(fill="x", padx=14, pady=10)
    feitos = rotulo(area, 12, cor="texto_secundario")
    feitos.pack(fill="x", padx=8, pady=(10, 0))
    bloco_passo = ctk.CTkFrame(area, fg_color="transparent")
    nivel = rotulo(bloco_passo, 12, True, "selecao")
    nivel.pack(fill="x", padx=8, pady=(12, 0))
    passo = rotulo(bloco_passo, 15, True)
    passo.pack(fill="x", padx=8, pady=(2, 2))
    porque = rotulo(bloco_passo, cor="texto_secundario")
    porque.pack(fill="x", padx=8)
    tema.titulo_secao(bloco_passo, "O que você viu?").pack(fill="x", padx=8, pady=(12, 4))
    saidas = [ctk.CTkButton(bloco_passo, text="", anchor="w", height=38, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                            command=lambda i=i: escolher_saida(i)) for i in range(MAX_SAIDAS)]
    bloco_fim = ctk.CTkFrame(area, fg_color="transparent")
    chegada = rotulo(bloco_fim, 16, True, "sucesso")
    chegada.configure(text="✔ Chegamos a um fim deste caminho")
    chegada.pack(fill="x", padx=8, pady=(12, 0))
    fim_partes = {}
    for chave, cabecalho in diag.PARTES_DO_FIM:
        tema.titulo_secao(bloco_fim, cabecalho).pack(fill="x", padx=8, pady=(10, 0))
        fim_partes[chave] = rotulo(bloco_fim)
        fim_partes[chave].pack(fill="x", padx=8)
    lembrete = rotulo(bloco_fim, 11, cor="aviso")
    lembrete.configure(text=diag.LEMBRETE)
    lembrete.pack(fill="x", padx=8, pady=(14, 8))

    def mostrar_posicao():
        pos = diag.seguir(estado["caso"], estado["caminho"])
        c = pos["caso"]
        titulo.configure(text=c["titulo"])
        situacao.configure(text=c["sintoma"])
        linhas = diag.resumo_do_caminho(pos["feitos"])
        feitos.configure(text="Até aqui:\n" + "\n".join(linhas) if linhas else SEM_PASSOS)
        botao_voltar_passo.configure(state="normal" if estado["caminho"] else "disabled")
        botao_recomecar.configure(state="normal" if estado["caminho"] else "disabled")
        if pos["passo"]:
            p = pos["passo"]
            bloco_fim.pack_forget()
            bloco_passo.pack(fill="x")
            nivel.configure(text=f"Passo {len(estado['caminho']) + 1} • {diag.NIVEIS[p['nivel']]}")
            passo.configure(text=p["texto"])
            porque.configure(text=f"Por quê: {p['porque']}")
            for botao, saida in zip(saidas, p["saidas"]):
                botao.configure(text=saida["texto"])
                botao.pack(fill="x", padx=8, pady=3)
            for botao in saidas[len(p["saidas"]):]:
                botao.pack_forget()
        else:
            bloco_passo.pack_forget()
            bloco_fim.pack(fill="x")
            for chave, _ in diag.PARTES_DO_FIM:
                fim_partes[chave].configure(text=pos["fim"][chave])
        ao_topo(area)
        return pos

    def abrir_caso(caso_id):
        diag.caso(caso_id)
        estado.update(caso=caso_id, caminho=[])
        mostrar_posicao()
        mostrar("caso")

    def escolher_saida(posicao):
        """Escolhe o resultado `posicao` do passo de agora. No fim de um caminho (não há mais o que escolher), não faz nada."""
        pos = diag.seguir(estado["caso"], estado["caminho"])
        if pos["passo"] is None or not 0 <= posicao < len(pos["passo"]["saidas"]):
            return None
        estado["caminho"].append(posicao)
        return mostrar_posicao()

    def voltar_um_passo():
        if estado["caminho"]:
            estado["caminho"].pop()
            mostrar_posicao()

    def recomecar():
        estado["caminho"] = []
        mostrar_posicao()

    def voltar_ao_inicio():
        estado.update(caso=None, caminho=[], ids=[], q=0, escolhas=[], respondida=False)
        atualizar_melhor()
        mostrar("inicio")

    # --- Tela 3: Treinar, uma pergunta por vez ---
    treino = telas["treino"]
    rodape_t = ctk.CTkFrame(treino, fg_color="transparent")
    rodape_t.pack(side="bottom", fill="x", padx=16, pady=(0, 12))
    botao_sair = claro(rodape_t, "← Sair da rodada", lambda: voltar_ao_inicio(), 160)
    botao_sair.pack(side="left")
    botao_proxima = ctk.CTkButton(rodape_t, text="Próxima →", width=160, state="disabled", command=lambda: avancar())
    botao_proxima.pack(side="right")
    area_t = rolavel(treino)
    contador = rotulo(area_t, 12, cor="texto_secundario")
    contador.pack(fill="x", padx=8, pady=(10, 0))
    treino_titulo = rotulo(area_t, 17, True)
    treino_titulo.pack(fill="x", padx=8, pady=(2, 4))
    cartao_t = ctk.CTkFrame(area_t, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao_t.pack(fill="x", padx=8)
    treino_situacao = ctk.CTkLabel(cartao_t, text="", wraplength=LARGURA_DO_TEXTO - 40, justify="left", anchor="w")
    treino_situacao.pack(fill="x", padx=14, pady=10)
    pergunta = rotulo(area_t, 15, True)
    pergunta.configure(text="O que você faz PRIMEIRO?")
    pergunta.pack(fill="x", padx=8, pady=(12, 6))
    opcoes = []
    for posicao in range(diag.OPCOES):
        botao = ctk.CTkButton(area_t, text="", anchor="w", height=40, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                              command=lambda p=posicao: escolher(p))
        botao.pack(fill="x", padx=8, pady=3)
        opcoes.append(botao)
    feedback = rotulo(area_t)
    feedback.pack(fill="x", padx=8, pady=(10, 0))
    dica = rotulo(area_t, cor="sucesso")  # Só aparece quando você erra: qual era a melhor e por quê

    def montar_pergunta():
        caso_id = estado["ids"][estado["q"]]
        c, lista = diag.caso(caso_id), diag.opcoes(caso_id)
        estado["ordem"] = diag.ordem_das_opcoes(caso_id, estado["semente"])
        estado["respondida"] = False
        contador.configure(text=f"Pergunta {estado['q'] + 1} de {diag.RODADA}")
        treino_titulo.configure(text=c["titulo"])
        treino_situacao.configure(text=c["sintoma"])
        for botao, indice in zip(opcoes, estado["ordem"]):
            botao.configure(text=lista[indice][0], fg_color="transparent", text_color=tema.cor_par("texto"), hover=True)
        feedback.configure(text="")
        dica.pack_forget()
        botao_proxima.configure(state="disabled", text="Próxima →" if estado["q"] < diag.RODADA - 1 else "Ver a nota →")
        ao_topo(area_t)

    def iniciar_treino(semente=None):
        semente = random.randrange(1_000_000) if semente is None else semente
        estado.update(caso=None, semente=semente, ids=diag.sortear_rodada(semente), q=0, escolhas=[])
        montar_pergunta()
        mostrar("treino")

    def escolher(posicao):
        if estado["respondida"] or not estado["ids"]:  # Uma resposta por pergunta: depois de responder, o clique não faz nada
            return None
        caso_id, indice = estado["ids"][estado["q"]], estado["ordem"][posicao]
        acertou, motivo = diag.responder(caso_id, indice)
        estado["respondida"] = True
        estado["escolhas"].append(indice)
        for botao in opcoes:
            botao.configure(hover=False)
        pintar(opcoes[posicao], "sucesso" if acertou else "erro")
        if acertou:
            feedback.configure(text=f"✔ Certo! {motivo}", text_color=tema.cor_par("sucesso"))
        else:
            melhor_texto, melhor_motivo = diag.opcoes(caso_id)[diag.MELHOR]
            pintar(opcoes[estado["ordem"].index(diag.MELHOR)], "sucesso")
            feedback.configure(text=f"✘ Não é o melhor agora. {motivo}", text_color=tema.cor_par("erro"))
            dica.configure(text=f"✔ O melhor primeiro passo era: {melhor_texto}\n{melhor_motivo}")
            dica.pack(fill="x", padx=8, pady=(8, 0), after=feedback)
        botao_proxima.configure(state="normal")
        return acertou

    def avancar():
        if not estado["respondida"]:
            return
        if estado["q"] < diag.RODADA - 1:
            estado["q"] += 1
            montar_pergunta()
        else:
            concluir()

    # --- Tela 4: a nota da rodada e o que revisar ---
    nota_tela = telas["nota"]
    rodape_n = ctk.CTkFrame(nota_tela, fg_color="transparent")
    rodape_n.pack(side="bottom", fill="x", padx=16, pady=(0, 12))
    botao_outra = ctk.CTkButton(rodape_n, text="🔁 Outra rodada", width=150, command=lambda: iniciar_treino())
    botao_outra.pack(side="left")
    botao_nota_inicio = claro(rodape_n, "← Início", lambda: voltar_ao_inicio(), 130)
    botao_nota_inicio.pack(side="right")
    area_n = rolavel(nota_tela)
    nota_titulo = rotulo(area_n, 24, True)
    nota_titulo.pack(fill="x", padx=8, pady=(12, 2))
    nota_detalhe = rotulo(area_n, cor="texto_secundario")
    nota_detalhe.pack(fill="x", padx=8)
    tema.titulo_secao(area_n, "O que revisar").pack(fill="x", padx=8, pady=(16, 2))
    revisar_quadro = ctk.CTkFrame(area_n, fg_color="transparent")
    revisar_quadro.pack(fill="x", padx=8)
    revisar = []  # Os botões do que revisar: (botão do caso, o rótulo do melhor primeiro passo)

    def concluir():
        r = diag.resultado(estado["ids"], estado["escolhas"])
        antes = _melhor_nota()
        try:
            _, melhor_guardada = diag.registrar_rodada(r["nota"])
            recorde = diag.frase_do_recorde(antes, r["nota"], melhor_guardada)
        except Exception as erro:  # Banco ocupado: a nota aparece do mesmo jeito, só que sem guardar
            print_log(f"Diagnóstico passo a passo: não guardei a nota ({erro.__class__.__name__}).")
            recorde = "Não consegui guardar a nota agora: o banco do app não respondeu."
        nota_titulo.configure(text=f"Nota da rodada: {r['nota']} de 100",
                              text_color=tema.cor_par("sucesso" if r["nota"] >= diag.NOTA_BOA else "aviso" if r["nota"] >= 60 else "erro"))
        nota_detalhe.configure(text=f"{r['certas']} de {r['total']} certas   {diag.texto_das_marcas(r['acertos'])}\n{recorde}")
        for item in revisar_quadro.winfo_children():
            item.destroy()
        revisar.clear()
        if not r["revisar"]:
            ctk.CTkLabel(revisar_quadro, text="Nenhum erro: nada para revisar nesta rodada. 🎉", anchor="w").pack(fill="x")
        for caso_id in r["revisar"]:
            botao = claro(revisar_quadro, diag.caso(caso_id)["titulo"], lambda i=caso_id: abrir_caso(i), 100, anchor="w", height=34)
            botao.pack(fill="x", pady=(6, 0))
            texto = rotulo(revisar_quadro, 12, cor="texto_secundario")
            texto.configure(text=f"O melhor primeiro passo era: {diag.opcoes(caso_id)[diag.MELHOR][0]}")
            texto.pack(fill="x", padx=4)
            revisar.append((botao, texto))
        mostrar("nota")
        ao_topo(area_n)
        atualizar_melhor()
        return r

    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    atualizar_melhor()
    mostrar("inicio")
    return {"dialogo": dialogo, "telas": telas, "estado": estado, "aviso": aviso, "botoes": botoes, "botao_treinar": botao_treinar, "melhor": melhor,
            "abrir_caso": abrir_caso, "titulo": titulo, "situacao": situacao, "feitos": feitos, "bloco_passo": bloco_passo, "bloco_fim": bloco_fim, "lembrete": lembrete, "nivel": nivel,
            "passo": passo, "porque": porque, "saidas": saidas, "escolher_saida": escolher_saida, "fim_partes": fim_partes, "voltar_um_passo": voltar_um_passo,
            "recomecar": recomecar, "botao_voltar_passo": botao_voltar_passo, "botao_recomecar": botao_recomecar, "botao_lista": botao_lista,
            "iniciar_treino": iniciar_treino, "contador": contador, "treino_titulo": treino_titulo, "treino_situacao": treino_situacao, "pergunta": pergunta,
            "opcoes": opcoes, "escolher": escolher, "feedback": feedback, "dica": dica, "proxima": botao_proxima, "avancar": avancar, "sair": botao_sair,
            "nota_titulo": nota_titulo, "nota_detalhe": nota_detalhe, "revisar": revisar, "quadro_revisar": revisar_quadro, "outra_rodada": botao_outra,
            "nota_inicio": botao_nota_inicio}
