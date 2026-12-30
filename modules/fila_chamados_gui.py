"""Janela "Fila de chamados: quem atender primeiro?": à esquerda as 12 rodadas (cada uma com a sua melhor nota) e os avisos; à direita, em três abas, Fila (os 5 chamados em ordem
sorteada, cada um com o botão “Atender em seguida”: você monta a sua ordem, pode desfazer o último toque e confere no fim), Resultado (a nota por pares, a sua ordem ao lado da
ordem de referência e o “por que” de cada chamado, com a armadilha da rodada) e Como o app decide (a tabela impacto × urgência e as regras). As regras, a nota e os textos estão
em fila_chamados. Só a melhor nota de cada rodada fica no banco do app: a ordem que você escolhe nunca é guardada."""
from tkinter import TclError

import customtkinter as ctk

from .utils import print_log
import modules.fila_chamados as fc
import modules.ui_tema as tema

LARGURA_DA_LISTA = 340
LARGURA_DA_DIREITA = 540  # Do que sobra dos 940 da janela depois da lista e das margens, com folga
LARGURA_DO_CARTAO = 400  # Do texto de cada chamado: o que sobra da direita depois do botão e das margens do cartão
ABA_FILA, ABA_RESULTADO, ABA_REGRAS = "Fila", "Resultado", "Como o app decide"
AJUDA = ("Toque em “Atender em seguida” nos chamados, na ordem em que você os atenderia: 1º, 2º... Dá para desfazer o último toque. Com os cinco escolhidos, toque em Conferir. "
         "A ordem na tela é sorteada: a primeira da fila não é a primeira a atender.")
SEM_RESULTADO = "Escolha a ordem dos 5 chamados e toque em Conferir para ver a nota."


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _nota_na_lista(nota):
    return "—" if nota is None else (f"✔ {nota}" if nota >= fc.NOTA_BOA else str(nota)) + f" {fc.estrelas_em_texto(fc.estrelas(nota))}"


def _ao_topo(lista):
    try:
        lista._parent_canvas.yview_moveto(0)  # Não há método público para voltar ao topo da lista; sem isso ela ficaria na altura da fila anterior
    except (AttributeError, TclError):
        pass


def abrir(root):
    dialogo = tema.criar_dialogo(root, fc.TITULO, 940, 700)
    estado = {"id": None, "semente": 0, "ordem": [], "resultado": None}  # A rodada aberta, a semente da ordem na tela, o que você já escolheu e o resultado (só na memória)
    botoes, cartoes = {}, {}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: as rodadas e os avisos ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    esquerda.pack_propagate(False)
    resumo = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w", justify="left")
    resumo.pack(fill="x", padx=6, pady=(0, 4))
    lista = ctk.CTkFrame(esquerda, fg_color="transparent")
    lista.pack(fill="x")
    tema.titulo_secao(esquerda, "Antes de usar").pack(fill="x", padx=6, pady=(8, 2))
    notas = ctk.CTkTextbox(esquerda, wrap="word", font=tema.fonte(12))
    notas.pack(fill="both", expand=True)
    _escrever(notas, fc.AVISO)

    # --- Direita: a rodada e as três abas ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    titulo = ctk.CTkLabel(direita, text="", font=tema.fonte(16, True), anchor="w")
    titulo.pack(fill="x", padx=6)
    cenario = tema.texto_ajuda(direita, "", LARGURA_DA_DIREITA)
    cenario.pack(fill="x", padx=6, pady=(0, 2))
    abas = ctk.CTkTabview(direita)
    abas.pack(fill="both", expand=True)
    aba_fila, aba_resultado, aba_regras = (abas.add(nome) for nome in (ABA_FILA, ABA_RESULTADO, ABA_REGRAS))

    # Aba Fila: a ajuda, os chamados, a sua ordem e os botões
    tema.texto_ajuda(aba_fila, AJUDA, LARGURA_DA_DIREITA).pack(fill="x", padx=4, pady=(2, 0))
    tema.texto_ajuda(aba_fila, fc.LEGENDA, LARGURA_DA_DIREITA).pack(fill="x", padx=4, pady=(2, 2))
    fila = ctk.CTkScrollableFrame(aba_fila, fg_color="transparent", height=230)
    fila.pack(fill="both", expand=True, pady=(2, 0))
    ordem_atual = ctk.CTkLabel(aba_fila, text="", anchor="w", justify="left", font=tema.fonte(12, True), wraplength=LARGURA_DA_DIREITA)
    ordem_atual.pack(fill="x", padx=4, pady=(4, 0))
    acoes = ctk.CTkFrame(aba_fila, fg_color="transparent")
    acoes.pack(fill="x", padx=4, pady=(6, 0))
    botao_conferir = ctk.CTkButton(acoes, text="✔ Conferir", width=110, height=34, font=tema.fonte(14, True), command=lambda: conferir())
    botao_conferir.pack(side="left")
    botao_desfazer = ctk.CTkButton(acoes, text="↩ Desfazer o último", width=160, height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                   command=lambda: desfazer())
    botao_desfazer.pack(side="left", padx=8)
    botao_recomecar = ctk.CTkButton(acoes, text="🔁 Recomeçar", width=120, height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                    command=lambda: recomecar())
    botao_recomecar.pack(side="left")

    # Aba Resultado: a nota, a conta, a sua ordem ao lado da de referência e o "por que" de cada chamado
    nota = ctk.CTkLabel(aba_resultado, text=SEM_RESULTADO, font=tema.fonte(18, True), anchor="w", justify="left", wraplength=LARGURA_DA_DIREITA)
    nota.pack(fill="x", padx=4, pady=(2, 0))
    conta = ctk.CTkLabel(aba_resultado, text="", anchor="w", justify="left", wraplength=LARGURA_DA_DIREITA)
    conta.pack(fill="x", padx=4)
    melhor = ctk.CTkLabel(aba_resultado, text="", anchor="w", justify="left", font=tema.fonte(12, True), wraplength=LARGURA_DA_DIREITA)
    melhor.pack(fill="x", padx=4, pady=(2, 4))
    quadro_comparacao, comparacao = tema.criar_tabela(aba_resultado, {"Posição": 60, "Sua ordem": 220, "Ordem de referência": 220}, altura=5)
    quadro_comparacao.pack(fill="x", padx=2, pady=(0, 4))
    explicacao = ctk.CTkTextbox(aba_resultado, wrap="word", height=140, font=tema.fonte(12))
    explicacao.pack(fill="both", expand=True, padx=2, pady=(0, 4))
    explicacao.configure(state="disabled")
    barra = ctk.CTkFrame(aba_resultado, fg_color="transparent")
    barra.pack(fill="x", padx=2)
    botao_de_novo = ctk.CTkButton(barra, text="🔁 Tentar de novo", width=150, command=lambda: tentar_de_novo())
    botao_de_novo.pack(side="left")
    botao_proxima = ctk.CTkButton(barra, text="➡ Próxima rodada", width=160, command=lambda: proxima())
    botao_proxima.pack(side="left", padx=8)

    # Aba Como o app decide: as regras e a tabela
    regras = ctk.CTkTextbox(aba_regras, wrap="word", height=220, font=tema.fonte(12))
    regras.pack(fill="both", expand=True, padx=2, pady=(2, 4))
    _escrever(regras, "\n\n".join(f"{nome}\n{texto}" for nome, texto in fc.REGRAS))
    tema.titulo_secao(aba_regras, "Tabela impacto × urgência = prioridade").pack(fill="x", padx=4)
    quadro_matriz, tabela_matriz = tema.criar_tabela(aba_regras, dict(zip(fc.CABECALHO_DA_MATRIZ, (200, 95, 95, 110))), altura=3)
    quadro_matriz.pack(fill="x", padx=2, pady=(2, 4))
    for linha in fc.linhas_da_matriz():
        tabela_matriz.insert("", "end", values=linha)

    # --- Rodapé ---
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 10))
    mensagem = ctk.CTkLabel(rodape, text="", anchor="w", justify="left", wraplength=720)
    mensagem.pack(side="left", fill="x", expand=True)

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(side="right")

    def atualizar_lista():
        for r in fc.RODADAS:
            botoes[r.id].configure(text=f"{r.numero}. {r.titulo}   {_nota_na_lista(fc.melhor_nota(r.id))}")
        p = fc.progresso()
        resumo.configure(text=f"Com nota: {p['feitas']} de {p['total']}    Boas ({fc.NOTA_BOA}+): {p['boas']}")

    def atualizar_fila():
        """Mostra o lugar de cada chamado já escolhido, a sua ordem e quais botões podem ser tocados (depois da conferência, a fila fica travada até recomeçar)."""
        travada = estado["resultado"] is not None
        for i, botao in cartoes.items():
            if i in estado["ordem"]:
                botao.configure(text=f"{estado['ordem'].index(i) + 1}º", state="disabled", fg_color=tema.cor_par("nav_ativo"), text_color_disabled=tema.cor_par("texto"))
            else:
                botao.configure(text="Atender em seguida", state="disabled" if travada else "normal", fg_color=tema.cor_par("selecao"))
        completa = len(estado["ordem"]) == len(cartoes)
        ordem_atual.configure(text="Sua ordem: " + (" → ".join(str(i) for i in estado["ordem"]) or "nenhum chamado escolhido ainda"))
        botao_conferir.configure(state="normal" if completa and not travada else "disabled")
        botao_desfazer.configure(state="normal" if estado["ordem"] and not travada else "disabled")

    def desenhar_fila():
        for filho in fila.winfo_children():
            filho.destroy()
        cartoes.clear()
        for i in fc.ordem_na_tela(estado["id"], estado["semente"]):
            c = fc.chamado(estado["id"], i)
            cartao = ctk.CTkFrame(fila, border_width=1, border_color=tema.cor_par("borda"), fg_color=tema.cor_par("card"))
            cartao.pack(fill="x", padx=2, pady=3)
            cartao.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(cartao, text=f"{c.id} · {c.titulo}", font=tema.fonte(13, True), anchor="w", justify="left", wraplength=LARGURA_DO_CARTAO).grid(
                row=0, column=0, sticky="w", padx=8, pady=(6, 0))
            ctk.CTkLabel(cartao, text=f"Quem pede: {c.quem}", font=tema.fonte(11), text_color=tema.cor_par("texto_secundario"), anchor="w", justify="left",
                         wraplength=LARGURA_DO_CARTAO).grid(row=1, column=0, sticky="w", padx=8)
            ctk.CTkLabel(cartao, text=c.relato, font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DO_CARTAO).grid(row=2, column=0, sticky="w", padx=8, pady=(2, 0))
            ctk.CTkLabel(cartao, text=fc.fatos(c), font=tema.fonte(11, True), anchor="w", justify="left", wraplength=LARGURA_DO_CARTAO).grid(row=3, column=0, sticky="w",
                                                                                                                                     padx=8, pady=(2, 6))
            cartoes[c.id] = ctk.CTkButton(cartao, text="", width=140, command=lambda i=c.id: escolher(i))
            cartoes[c.id].grid(row=0, column=1, rowspan=4, padx=8)
        atualizar_fila()
        _ao_topo(fila)

    def zerar_resultado():
        estado["resultado"] = None
        nota.configure(text=SEM_RESULTADO, text_color=tema.cor_par("texto"))
        for rotulo in (conta, melhor):
            rotulo.configure(text="")
        comparacao.delete(*comparacao.get_children())
        _escrever(explicacao, "")

    def recomecar():
        """Sorteia uma nova ordem dos chamados na tela e apaga a sua ordem e o resultado: dá para tentar a rodada de novo."""
        estado.update(semente=fc.nova_semente(), ordem=[], resultado=None)
        zerar_resultado()
        _dizer(mensagem, "")
        desenhar_fila()
        abas.set(ABA_FILA)

    def selecionar(rodada_id):
        r = fc.rodada(rodada_id)
        if estado["id"] is not None:
            botoes[estado["id"]].configure(fg_color="transparent")
        estado["id"] = r.id
        botoes[r.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=f"Rodada {r.numero} · {r.titulo}")
        cenario.configure(text=f"{fc.NOMES_DOS_NIVEIS[r.nivel]}. {r.cenario}")
        recomecar()
        return r

    def escolher(chamado_id):
        """Põe o chamado como o próximo a atender. Devolve False se ele já foi escolhido, se a ordem já está completa ou se a rodada já foi conferida."""
        if estado["resultado"] is not None or not isinstance(chamado_id, int) or chamado_id not in cartoes or chamado_id in estado["ordem"]:
            return False
        estado["ordem"].append(chamado_id)
        _dizer(mensagem, "")
        atualizar_fila()
        return True

    def desfazer():
        """Tira o último chamado da sua ordem (antes de conferir)."""
        if estado["resultado"] is not None or not estado["ordem"]:
            return False
        estado["ordem"].pop()
        atualizar_fila()
        return True

    def conferir():
        """O resultado da rodada, ou None se a ordem ainda não está completa (a mensagem diz o que fazer). A nota é guardada se for a melhor até agora."""
        if estado["resultado"] is not None:
            return estado["resultado"]
        if len(estado["ordem"]) != len(cartoes):
            _dizer(mensagem, f"✘ Escolha os {len(cartoes)} chamados antes de conferir: faltam {len(cartoes) - len(estado['ordem'])}.", "erro")
            return None
        r = fc.conferir(estado["id"], estado["ordem"])
        try:
            melhor_nota = fc.registrar(estado["id"], r.nota)
        except Exception as erro:  # Banco travado: o resultado aparece mesmo assim, só a nota não fica guardada
            print_log(f"Fila de chamados: não guardei a nota de {estado['id']} ({erro}).")
            melhor_nota = None
        estado["resultado"] = r
        _dizer(mensagem, "")
        nota.configure(text=f"Nota {r.nota} de 100  {fc.estrelas_em_texto(r.estrelas)}", text_color=tema.cor_par("sucesso" if r.nota >= fc.NOTA_BOA else "aviso" if r.nota >= 60 else "erro"))
        conta.configure(text=f"{fc.veredito(r.nota)}\n{fc.conta_da_nota(r)}")
        _dizer(melhor, f"Sua melhor nota nesta rodada: {melhor_nota} de 100." if melhor_nota is not None else "Não consegui guardar a nota agora (o banco está ocupado).",
               "texto_secundario" if melhor_nota is not None else "aviso")
        comparacao.delete(*comparacao.get_children())
        for linha in fc.linhas_da_comparacao(r.rodada.id, r.ordem):
            comparacao.insert("", "end", values=linha)
        _escrever(explicacao, "\n\n".join(f"{e.cabecalho}\n{e.texto}" for e in r.explicacoes) + "\n\nA armadilha da rodada\n"
                  + (r.rodada.armadilha or "Sem armadilha nesta rodada: é só aplicar a tabela e os desempates."))
        explicacao.yview_moveto(0)
        atualizar_fila()
        atualizar_lista()
        abas.set(ABA_RESULTADO)
        return r

    def tentar_de_novo():
        return selecionar(estado["id"])

    def proxima():
        return selecionar(fc.proxima_rodada(estado["id"]))

    for r in fc.RODADAS:
        botoes[r.id] = ctk.CTkButton(lista, text="", anchor="w", height=26, font=tema.fonte(12), fg_color="transparent", text_color=tema.cor_par("texto"),
                                     hover_color=tema.cor_par("nav_ativo"), command=lambda i=r.id: selecionar(i))
        botoes[r.id].pack(fill="x", pady=1)
    dialogo.bind("<Escape>", fechar)
    atualizar_lista()
    selecionar(next((r.id for r in fc.RODADAS if fc.melhor_nota(r.id) is None), fc.RODADAS[0].id))  # Continua de onde parou
    return {"dialogo": dialogo, "abas": abas, "botoes": botoes, "selecionar": selecionar, "resumo": resumo, "titulo": titulo, "cenario": cenario, "fila": fila, "cartoes": cartoes,
            "escolher": escolher, "desfazer": desfazer, "recomecar": recomecar, "conferir": conferir, "ordem_atual": ordem_atual, "botao_conferir": botao_conferir,
            "botao_desfazer": botao_desfazer, "botao_recomecar": botao_recomecar, "nota": nota, "conta": conta, "melhor": melhor, "comparacao": comparacao,
            "explicacao": explicacao, "botao_de_novo": botao_de_novo, "tentar_de_novo": tentar_de_novo, "botao_proxima": botao_proxima, "proxima": proxima, "regras": regras,
            "tabela_matriz": tabela_matriz, "mensagem": mensagem, "fechar": fechar, "botao_fechar": botao_fechar, "estado": estado}
