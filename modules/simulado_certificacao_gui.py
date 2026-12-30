"""Janela do Simulado de certificação: escolhe a certificação, quantas questões, o domínio e (se quiser) a semente; faz a prova com a contagem regressiva (uma questão
por vez, com o painel das questões respondidas) e mostra a correção com a nota, a nota por domínio, o "Revise isto" e as questões erradas com o porquê. Sem IA e sem
internet. As questões são de treino, escritas para este app: a própria tela avisa que a nota não mede a prova de verdade."""
import random
import textwrap
import time
import tkinter

import customtkinter as ctk

import modules.simulado_certificacao as simulado
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 640  # A coluna da questão, ao lado do painel das respondidas
QUEBRA = 70  # Letras por linha nas alternativas: o botão de opção não quebra o texto sozinho
ESPERA_DO_ESC = 3.0  # Segundos para apertar Esc de novo e sair no meio da prova
SEM_BANCO = "(nenhuma certificação encontrada)"
# shortcut: só o mouse (sem as teclas A a D nem as setas) e o relógio é conferido a cada segundo; acrescentar as teclas se o uso pedir
_relogio = time.monotonic  # Os testes trocam por um relógio falso


def _cor_da_nota(nota):
    return tema.cor_par("sucesso" if nota >= simulado.NOTA_BOA else "aviso" if nota >= 50 else "erro")


def _preencher(caixa, texto):
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def abrir(root):
    dialogo = tema.criar_dialogo(root, simulado.TITULO, 940, 700)
    por_nome = {c.nome: c for c in simulado.certificacoes()}
    estado = {"tela": "escolha", "prova": None, "respostas": [], "atual": 0, "inicio": 0.0, "depois": None, "entregue": False, "confirmou": False,
              "esc": None, "resultado": None}
    marcada = tkinter.IntVar(master=dialogo, value=-1)  # A posição marcada na questão que está na tela (-1 = nenhuma)
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True)
    telas = {nome: ctk.CTkFrame(corpo, fg_color="transparent") for nome in ("escolha", "prova", "correcao")}

    def mostrar(nome):
        estado["tela"] = nome
        for tela in telas.values():
            tela.pack_forget()
        telas[nome].pack(fill="both", expand=True)

    def botao_claro(master, texto, largura, comando):
        return ctk.CTkButton(master, text=texto, width=largura, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=comando)

    # --- Tela 1: escolher a prova ---
    escolha = telas["escolha"]
    ctk.CTkLabel(escolha, text="Monte o seu simulado", anchor="w", font=tema.fonte(17, True)).pack(fill="x", padx=16, pady=(14, 2))
    tema.texto_ajuda(escolha, simulado.AVISO + " São questões de múltipla escolha, com 1 min 30 s cada, e os resultados ficam só neste computador.",
                     860).pack(fill="x", padx=16)
    linha = ctk.CTkFrame(escolha, fg_color="transparent")
    linha.pack(fill="x", padx=16, pady=(12, 2))
    ctk.CTkLabel(linha, text="Certificação:", width=150, anchor="w").pack(side="left")
    menu_cert = ctk.CTkOptionMenu(linha, values=list(por_nome) or [SEM_BANCO], width=380, dynamic_resizing=False, command=lambda _: trocar_certificacao())
    menu_cert.set(next(iter(por_nome), SEM_BANCO))
    menu_cert.pack(side="left")
    para_quem = ctk.CTkLabel(escolha, text="", anchor="w", justify="left", wraplength=860, font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"))
    para_quem.pack(fill="x", padx=16, pady=(0, 2))
    linha = ctk.CTkFrame(escolha, fg_color="transparent")
    linha.pack(fill="x", padx=16, pady=(8, 4))
    ctk.CTkLabel(linha, text="Quantas questões?", width=150, anchor="w").pack(side="left")
    quantidade = ctk.CTkSegmentedButton(linha, values=[str(q) for q in simulado.QUANTIDADES], command=lambda _: atualizar_resumo())
    quantidade.set("20")
    quantidade.pack(side="left")
    ctk.CTkLabel(linha, text="Semente (opcional):", anchor="e", width=150).pack(side="left", padx=(30, 6))
    campo_semente = ctk.CTkEntry(linha, width=110)
    campo_semente.pack(side="left")
    ctk.CTkLabel(linha, text="vazia = sorteada", text_color=tema.cor_par("texto_secundario"), font=tema.fonte(11)).pack(side="left", padx=8)
    linha = ctk.CTkFrame(escolha, fg_color="transparent")
    linha.pack(fill="x", padx=16, pady=4)
    ctk.CTkLabel(linha, text="Domínio da prova:", width=150, anchor="w").pack(side="left")
    menu_dominio = ctk.CTkOptionMenu(linha, values=[simulado.TODOS], width=380, dynamic_resizing=False, command=lambda _: atualizar_resumo())
    menu_dominio.set(simulado.TODOS)
    menu_dominio.pack(side="left")
    resumo = ctk.CTkLabel(escolha, text="", anchor="w", justify="left", wraplength=860, font=tema.fonte(13))
    resumo.pack(fill="x", padx=16, pady=(8, 0))
    aviso_escolha = ctk.CTkLabel(escolha, text="", anchor="w", justify="left", wraplength=860, text_color=tema.cor_par("aviso"), font=tema.fonte(13))
    aviso_escolha.pack(fill="x", padx=16, pady=(0, 4))
    botoes = ctk.CTkFrame(escolha, fg_color="transparent")
    botoes.pack(fill="x", padx=16)
    botao_comecar = ctk.CTkButton(botoes, text="▶ Começar a prova", width=200, height=38, command=lambda: comecar())
    botao_comecar.pack(side="left")
    ctk.CTkButton(botoes, text="Fechar", width=100, command=lambda: fechar()).pack(side="right")
    tema.titulo_secao(escolha, "Sua evolução nesta certificação").pack(fill="x", padx=16, pady=(14, 2))
    evolucao = ctk.CTkLabel(escolha, text="", anchor="w", justify="left", wraplength=860, text_color=tema.cor_par("texto_secundario"))
    evolucao.pack(fill="x", padx=16)
    quadro, tabela_historico = tema.criar_tabela(escolha, {"Data": 110, "Questões": 80, "Nota": 70, "Domínio mais fraco": 380}, altura=4)
    quadro.pack(fill="both", expand=True, padx=16, pady=(6, 8))

    def cert_escolhida():
        return por_nome.get(menu_cert.get())

    def dominio_escolhido():
        return None if menu_dominio.get() == simulado.TODOS else menu_dominio.get()

    def atualizar_resumo():
        c = cert_escolhida()
        botao_comecar.configure(state="normal" if c else "disabled")
        if c is None:
            resumo.configure(text="Nenhum banco de questões foi encontrado nesta instalação.")
            return
        n = simulado.tamanho_da_prova(c.id, int(quantidade.get()), dominio_escolhido())
        texto = f"{n} questões • tempo: {simulado.duracao(simulado.limite_segundos(n))}"
        if n < int(quantidade.get()):
            texto += f"\nEsse domínio tem só {n} questões, então a prova dele fica com {n}."
        resumo.configure(text=texto)

    def atualizar_historico():
        tabela_historico.delete(*tabela_historico.get_children())
        c = cert_escolhida()
        texto = ""
        if c is not None:
            try:
                historico = simulado.historico(c.id)
                texto = simulado.texto_da_evolucao(historico)
                for linha in simulado.linhas_do_historico(historico):
                    tabela_historico.insert("", "end", values=linha)
            except Exception:  # Banco ocupado: a janela abre mesmo assim, só sem o histórico
                texto = "Não consegui ler o histórico agora."
        evolucao.configure(text=texto)

    def trocar_certificacao():
        """Quando muda a certificação, mudam os domínios, o 'para quem é' e o histórico (que é um por certificação)."""
        c = cert_escolhida()
        menu_dominio.configure(values=[simulado.TODOS, *(c.dominios if c else ())])
        menu_dominio.set(simulado.TODOS)
        para_quem.configure(text=c.para_quem if c else "")
        aviso_escolha.configure(text="")
        atualizar_resumo()
        atualizar_historico()

    def escolher(quantas=None, nome_do_dominio=None, cert_id=None):
        if cert_id is not None:
            menu_cert.set(simulado.certificacao(cert_id).nome)
            trocar_certificacao()
        if quantas is not None:
            quantidade.set(str(quantas))
        if nome_do_dominio is not None:
            menu_dominio.set(nome_do_dominio or simulado.TODOS)
        atualizar_resumo()

    # --- Tela 2: a prova, uma questão por vez ---
    tela_prova = telas["prova"]
    barra = ctk.CTkFrame(tela_prova, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=(0, 12))  # Embaixo primeiro: os botões não somem se a janela ficar baixa
    botao_anterior = botao_claro(barra, "← Anterior", 120, lambda: ir_para(estado["atual"] - 1))
    botao_anterior.pack(side="left")
    botao_proxima = botao_claro(barra, "Próxima →", 120, lambda: ir_para(estado["atual"] + 1))
    botao_proxima.pack(side="left", padx=8)
    botao_entregar = ctk.CTkButton(barra, text="✔ Entregar a prova", width=170, command=lambda: entregar())
    botao_entregar.pack(side="right")
    aviso = ctk.CTkLabel(tela_prova, text="", anchor="w", justify="left", wraplength=860, text_color=tema.cor_par("aviso"), font=tema.fonte(13))
    aviso.pack(side="bottom", fill="x", padx=16, pady=(0, 6))
    topo = ctk.CTkFrame(tela_prova, fg_color="transparent")
    topo.pack(fill="x", padx=16, pady=(12, 4))
    relogio = ctk.CTkLabel(topo, text="00:00", font=tema.fonte(34, True))
    relogio.pack(side="right")
    cabecalho = ctk.CTkLabel(topo, text="", anchor="w", font=tema.fonte(13), text_color=tema.cor_par("texto_secundario"))
    cabecalho.pack(side="left", fill="x", expand=True)
    meio = ctk.CTkFrame(tela_prova, fg_color="transparent")
    meio.pack(fill="both", expand=True, padx=16)
    painel = ctk.CTkFrame(meio, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    painel.pack(side="right", fill="y", padx=(12, 0))
    coluna = ctk.CTkFrame(meio, fg_color="transparent")
    coluna.pack(side="left", fill="both", expand=True)
    enunciado = ctk.CTkLabel(coluna, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", font=tema.fonte(16, True))
    enunciado.pack(fill="x", pady=(8, 14))
    alternativas = []
    for posicao in range(simulado.ALTERNATIVAS):
        radio = ctk.CTkRadioButton(coluna, text="", variable=marcada, value=posicao, font=tema.fonte(14), command=lambda p=posicao: responder(p))
        radio.pack(anchor="w", pady=7)
        alternativas.append(radio)
    ctk.CTkLabel(painel, text="Respondidas", font=tema.fonte(13, True)).pack(padx=12, pady=(10, 0))
    contagem = ctk.CTkLabel(painel, text="", text_color=tema.cor_par("texto_secundario"))
    contagem.pack(padx=12)
    grade = ctk.CTkFrame(painel, fg_color="transparent")
    grade.pack(padx=8, pady=8)
    numeros = []  # Um botão por questão: pula direto para ela

    def construir_grade(total):
        for botao in numeros:
            botao.destroy()
        numeros.clear()
        for i in range(total):
            botao = ctk.CTkButton(grade, text=str(i + 1), width=34, height=30, corner_radius=6, command=lambda i=i: ir_para(i))
            botao.grid(row=i // 5, column=i % 5, padx=2, pady=2)
            numeros.append(botao)

    def atualizar_painel():
        respondidas = sum(r is not None for r in estado["respostas"])
        contagem.configure(text=f"{respondidas} de {len(estado['respostas'])}")
        for i, botao in enumerate(numeros):
            feita, atual = estado["respostas"][i] is not None, i == estado["atual"]
            botao.configure(fg_color=tema.cor_par("selecao") if feita else "transparent", text_color=tema.TEXTO_SOBRE_COR if feita else tema.cor_par("texto"),
                            border_width=3 if atual else 1, border_color=tema.cor_par("texto" if atual else "borda"))

    def ir_para(n):
        prova = estado["prova"]
        if prova is None or estado["entregue"] or not 0 <= n < len(prova.itens):
            return
        estado.update(atual=n, confirmou=False)
        aviso.configure(text="")
        item = prova.itens[n]
        cabecalho.configure(text=f"Questão {n + 1} de {len(prova.itens)}   •   {item.questao.dominio}")
        enunciado.configure(text=item.questao.enunciado)
        for posicao, (radio, texto) in enumerate(zip(alternativas, item.textos)):
            linhas = textwrap.wrap(f"{simulado.LETRAS[posicao]}) {texto}", QUEBRA)
            radio.configure(text="\n".join(linhas), height=24 + 19 * (len(linhas) - 1))
        marcada.set(-1 if estado["respostas"][n] is None else estado["respostas"][n])
        botao_anterior.configure(state="normal" if n else "disabled")
        botao_proxima.configure(state="normal" if n < len(prova.itens) - 1 else "disabled")
        atualizar_painel()

    def responder(posicao):
        if estado["prova"] is None or estado["entregue"]:
            return
        estado["respostas"][estado["atual"]] = posicao
        estado["confirmou"] = False
        marcada.set(posicao)
        aviso.configure(text="")
        atualizar_painel()

    # --- O relógio ---
    def cancelar_tempo():
        if estado["depois"] is not None:
            try:
                dialogo.after_cancel(estado["depois"])
            except tkinter.TclError:
                pass
            estado["depois"] = None

    def tique():
        """Mostra o tempo que falta (calculado pelo relógio, não somando 1 s por vez) e, no zero, entrega a prova."""
        estado["depois"] = None
        if estado["prova"] is None or estado["entregue"]:
            return
        restante = estado["prova"].limite - int(_relogio() - estado["inicio"])
        relogio.configure(text=simulado.relogio(restante), text_color=tema.cor_par("erro" if restante <= 60 else "aviso" if restante <= 300 else "texto"))
        if restante <= 0:
            entregar(por_tempo=True)
        else:
            estado["depois"] = dialogo.after(1000, tique)

    # --- Tela 3: a correção ---
    tela_fim = telas["correcao"]
    barra_fim = ctk.CTkFrame(tela_fim, fg_color="transparent")
    barra_fim.pack(side="bottom", fill="x", padx=16, pady=(0, 12))
    botao_copiar = ctk.CTkButton(barra_fim, text="📋 Copiar o resultado", width=180, command=lambda: copiar())
    botao_copiar.pack(side="left")
    botao_nova = ctk.CTkButton(barra_fim, text="🔁 Nova prova", width=140, command=lambda: nova_prova())
    botao_nova.pack(side="left", padx=8)
    copiado = ctk.CTkLabel(barra_fim, text="", text_color=tema.cor_par("sucesso"))
    copiado.pack(side="left", padx=8)
    ctk.CTkButton(barra_fim, text="Fechar", width=100, command=lambda: fechar()).pack(side="right")
    nota = ctk.CTkLabel(tela_fim, text="", anchor="w", font=tema.fonte(28, True))
    nota.pack(fill="x", padx=16, pady=(12, 0))
    detalhe = ctk.CTkLabel(tela_fim, text="", anchor="w", justify="left", wraplength=860)
    detalhe.pack(fill="x", padx=16)
    evolucao_fim = ctk.CTkLabel(tela_fim, text="", anchor="w", justify="left", wraplength=860, text_color=tema.cor_par("texto_secundario"))
    evolucao_fim.pack(fill="x", padx=16)
    aviso_fim = tema.texto_ajuda(tela_fim, simulado.AVISO_CURTO, 860)
    aviso_fim.pack(fill="x", padx=16, pady=(0, 6))
    faixa = ctk.CTkFrame(tela_fim, fg_color="transparent")
    faixa.pack(fill="x", padx=16)
    esquerda = ctk.CTkFrame(faixa, fg_color="transparent")
    esquerda.pack(side="left", fill="both", padx=(0, 10))
    tema.titulo_secao(esquerda, "Nota por domínio").pack(fill="x")
    quadro_dominios, tabela_dominios = tema.criar_tabela(esquerda, {"Domínio": 250, "Acertos": 70, "Nota": 60}, altura=6)
    quadro_dominios.pack(fill="x")
    direita = ctk.CTkFrame(faixa, fg_color="transparent")
    direita.pack(side="left", fill="both", expand=True)
    tema.titulo_secao(direita, "Revise isto").pack(fill="x")
    caixa_revisao = ctk.CTkTextbox(direita, height=150, wrap="word", font=tema.fonte(13))
    caixa_revisao.pack(fill="both", expand=True)
    tema.titulo_secao(tela_fim, "Questões erradas").pack(fill="x", padx=16, pady=(10, 0))
    caixa_erradas = ctk.CTkTextbox(tela_fim, height=140, wrap="word", font=tema.fonte(13))
    caixa_erradas.pack(fill="both", expand=True, padx=16, pady=(0, 8))

    def mostrar_correcao(resultado, por_tempo):
        try:
            registrada = simulado.registrar(resultado)
            guardada = True
        except Exception:  # Banco ocupado: a correção aparece mesmo assim, só não entra no histórico
            registrada, guardada = None, False
        nota.configure(text=f"Nota {resultado.nota} de 100", text_color=_cor_da_nota(resultado.nota))
        detalhe.configure(text=f"{resultado.nome}  •  {resultado.acertos} de {resultado.total} questões certas" + (f"  •  {resultado.em_branco} em branco" if resultado.em_branco else "")
                          + f"  •  tempo: {simulado.duracao(resultado.segundos)} de {simulado.duracao(resultado.limite)}" + ("  •  o tempo acabou" if por_tempo else "")
                          + f"  •  semente: {estado['prova'].semente}")
        if not guardada:
            texto = "Não consegui guardar esta prova no histórico agora."
        elif registrada is None:
            texto = "Prova toda em branco: ela não entra no histórico."
        else:
            texto = simulado.texto_da_evolucao(registrada)
        evolucao_fim.configure(text=texto)
        tabela_dominios.delete(*tabela_dominios.get_children())
        for nome, acertos, total, nota_do_dominio in resultado.por_dominio:
            tabela_dominios.insert("", "end", values=(nome, f"{acertos} de {total}", nota_do_dominio))
        revisao = "\n\n".join(f"• {simulado.linha_de_revisao(r)}" for r in resultado.revisar)
        _preencher(caixa_revisao, f"{revisao}\n\n{simulado.DICA_DE_ESTUDO}" if revisao else "Nenhum erro: nada para revisar nesta prova. 🎉")
        _preencher(caixa_erradas, "\n\n".join(simulado.texto_da_errada(e) for e in resultado.erradas) or "Você acertou todas as questões.")
        copiado.configure(text="")
        mostrar("correcao")

    def entregar(por_tempo=False):
        prova = estado["prova"]
        if prova is None or estado["entregue"]:
            return
        em_branco = estado["respostas"].count(None)
        if em_branco and not por_tempo and not estado["confirmou"]:  # Primeiro clique só avisa: entregar sem querer não tem volta
            estado["confirmou"] = True
            aviso.configure(text=f"Ainda há {em_branco} {'questão' if em_branco == 1 else 'questões'} sem resposta (elas contam como erro). "
                                 "Clique em Entregar de novo para entregar assim mesmo.")
            return
        estado["entregue"] = True
        cancelar_tempo()
        gasto = prova.limite if por_tempo else min(prova.limite, max(0, int(_relogio() - estado["inicio"])))
        estado["resultado"] = simulado.corrigir(prova, estado["respostas"], gasto)
        mostrar_correcao(estado["resultado"], por_tempo)

    def copiar():
        if estado["resultado"] is None:
            return
        dialogo.clipboard_clear()
        dialogo.clipboard_append(simulado.texto_do_resultado(estado["resultado"]))
        copiado.configure(text="✔ Resultado copiado.")

    def comecar(semente=None):
        c = cert_escolhida()
        if c is None:
            return
        if semente is None:  # Sem semente de fora: vale a que está no campo (vazio = sorteia)
            texto = campo_semente.get().strip()
            if texto and not (texto.isascii() and texto.isdigit() and len(texto) <= 9):
                aviso_escolha.configure(text="A semente só tem números (até 9). Deixe o campo vazio para sortear uma prova.")
                return
            semente = int(texto) if texto else random.randrange(10 ** 9)
        aviso_escolha.configure(text="")
        prova = simulado.montar(c.id, semente, int(quantidade.get()), dominio_escolhido())
        estado.update(prova=prova, respostas=[None] * len(prova.itens), atual=0, inicio=_relogio(), entregue=False, confirmou=False, esc=None, resultado=None)
        cancelar_tempo()
        construir_grade(len(prova.itens))
        mostrar("prova")
        ir_para(0)
        tique()

    def nova_prova():
        estado.update(prova=None, resultado=None)
        atualizar_historico()
        atualizar_resumo()
        mostrar("escolha")

    def fechar():
        cancelar_tempo()
        dialogo.destroy()

    def esc():
        """Fora da prova, fecha. No meio da prova pede para apertar de novo: um Esc sem querer não pode jogar a prova fora."""
        if estado["tela"] != "prova" or estado["entregue"]:
            return fechar()
        agora = _relogio()
        if estado["esc"] is not None and agora - estado["esc"] <= ESPERA_DO_ESC:
            return fechar()
        estado["esc"] = agora
        aviso.configure(text="Aperte Esc de novo em até 3 segundos para sair sem entregar a prova.")

    dialogo.bind("<Escape>", lambda e: esc())
    dialogo.protocol("WM_DELETE_WINDOW", fechar)
    trocar_certificacao()
    mostrar("escolha")
    return {"dialogo": dialogo, "telas": telas, "estado": estado, "marcada": marcada, "cert": menu_cert, "trocar": trocar_certificacao, "para_quem": para_quem,
            "quantidade": quantidade, "dominio": menu_dominio, "semente": campo_semente, "resumo": resumo, "aviso_escolha": aviso_escolha,
            "botao_comecar": botao_comecar, "evolucao": evolucao, "tabela_historico": tabela_historico, "escolher": escolher, "comecar": comecar,
            "cabecalho": cabecalho, "relogio": relogio, "enunciado": enunciado, "alternativas": alternativas, "numeros": numeros, "contagem": contagem,
            "aviso": aviso, "botao_anterior": botao_anterior, "botao_proxima": botao_proxima, "botao_entregar": botao_entregar, "ir_para": ir_para,
            "responder": responder, "tique": tique, "entregar": entregar, "esc": esc, "fechar": fechar, "nota": nota, "detalhe": detalhe,
            "evolucao_fim": evolucao_fim, "aviso_fim": aviso_fim, "tabela_dominios": tabela_dominios, "caixa_revisao": caixa_revisao,
            "caixa_erradas": caixa_erradas, "botao_copiar": botao_copiar, "botao_nova": botao_nova, "copiado": copiado, "copiar": copiar,
            "nova_prova": nova_prova}
