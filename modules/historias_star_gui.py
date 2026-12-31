"""Janela "Minhas histórias para entrevista (STAR)": no alto o aviso fixo (escreva só o que aconteceu, sem nomes de terceiros); à esquerda as histórias guardadas (até 30) e a
cobertura das 10 competências; à direita, em abas, História (título, competência e as 4 partes com contador de letras; os botões Salvar, Revisar, Copiar roteiro e Excluir, a
revisão sem IA e o roteiro de 2 minutos), Ensaiar (uma pergunta típica e, só depois do botão, a sua história), Exemplo (uma história inventada, que não vai para o banco) e Como
funciona. As regras, a revisão e os textos estão em historias_star. As histórias ficam só no banco do app, neste computador; sem IA e sem internet."""
import random
from tkinter import TclError

import customtkinter as ctk

from .utils import print_log
import modules.historias_star as hs
import modules.ui_tema as tema

LARGURA_DA_LISTA = 290
LARGURA_DO_TEXTO = 540  # Da parte da direita (a janela tem 940 de largura), já descontadas as margens, as abas e a barra de rolagem
ABA_HISTORIA, ABA_ENSAIO, ABA_EXEMPLO, ABA_COMO = "História", "Ensaiar", "Exemplo", "Como funciona"
COR_DO_ESTADO = {"ok": "sucesso", "aviso": "aviso"}
SORTEIO = random.choice  # De onde vem o sorteio da pergunta; os testes põem no lugar um que escolhe o que eles mandam
EXCLUIR, EXCLUIR_DE_NOVO = "🗑 Excluir", "⚠ Confirmar: excluir"
AVISO_DO_BANCO = "Não consegui ler as histórias agora: o banco do app não respondeu. Feche e abra esta janela."
NAO_SALVO = "Você mexeu nesta história e não salvou. Faça a mesma coisa de novo para descartar o que escreveu (ou aperte Salvar)."
AJUDA_ENSAIO = ("Aperte Sortear: o app mostra uma pergunta típica de entrevista. Responda em voz alta, como na entrevista, e só depois abra a sua história para comparar. "
                "Quando terminar, aperte Ensaiei: o app conta quantas vezes você treinou cada história.")
SEM_PERGUNTA = "Ainda não sorteou nenhuma pergunta."


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _ao_topo(rolagem):
    try:
        rolagem._parent_canvas.yview_moveto(0)  # Não há método público para voltar ao topo; sem isso a história nova ficaria na altura da anterior
    except (AttributeError, TclError):
        pass


def _caber(texto, fonte):
    """O texto cortado com … para caber em uma linha do botão da lista (o título inteiro aparece no formulário)."""
    if fonte.measure(texto) <= LARGURA_DA_LISTA - 70:
        return texto
    while texto and fonte.measure(texto + "…") > LARGURA_DA_LISTA - 70:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def _caixa_de_leitura(pai, altura, texto=""):
    caixa = ctk.CTkTextbox(pai, wrap="word", height=altura, font=tema.fonte(13))
    _escrever(caixa, texto)
    return caixa


def _texto_do_exemplo():
    ex = hs.EXEMPLO
    partes = [f"{p.nome}\n{ex[p.chave]}" for p in hs.PARTES]
    return "\n\n".join([f"EXEMPLO INVENTADO: não é a sua história e não foi guardado.\n\n{ex['titulo']}\nCompetência: {hs.competencia(ex['competencia']).nome}", *partes,
                        "A revisão do app para este exemplo\n" + "\n".join(hs.linha_da_dica(d) for d in hs.revisar(ex)), "O roteiro de 2 minutos\n" + hs.roteiro(ex)])


def _texto_de_como_funciona():
    regras = "\n".join(f"• {nome}: {texto}" for nome, texto in hs.REGRAS)
    return "\n\n".join((hs.COMO_FUNCIONA, hs.JA_EXISTE, "Como a revisão decide (regras simples, sem IA):\n" + regras, hs.LIMITES))


def abrir(root):
    dialogo = tema.criar_dialogo(root, hs.TITULO, 940, 700)
    estado = {"id": None, "base": {}, "armado": None, "historias": [], "leu": True, "pergunta": None, "ensaio": None, "contado": False}  # armado: o que pede o segundo toque
    botoes, detalhes, contadores, linhas, servem_botoes = {}, {}, {}, {}, []
    refs = {"dialogo": dialogo, "estado": estado, "botoes": botoes, "detalhes": detalhes, "contadores": contadores, "linhas": linhas, "servem_botoes": servem_botoes}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(1, weight=1)

    aviso_fixo = ctk.CTkLabel(dialogo, text=hs.AVISO, font=tema.fonte(12, True), text_color=tema.cor_par("aviso"), anchor="w", justify="left", wraplength=900)
    aviso_fixo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=14, pady=(8, 0))

    # --- Esquerda: as histórias e a cobertura ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=1, column=0, sticky="ns", padx=(10, 4), pady=(6, 0))
    esquerda.pack_propagate(False)
    barra = ctk.CTkFrame(esquerda, fg_color="transparent")
    barra.pack(fill="x")
    botao_nova = ctk.CTkButton(barra, text="➕ Nova história", width=150, command=lambda: nova())
    botao_nova.pack(side="left")
    botao_exemplo = ctk.CTkButton(barra, text="👀 Exemplo", width=110, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=lambda: ver_exemplo())
    botao_exemplo.pack(side="left", padx=(8, 0))
    resumo_da_lista = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w")
    resumo_da_lista.pack(fill="x", padx=6, pady=(6, 2))
    cobertura = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 24)
    cobertura.pack(side="bottom", fill="x", padx=6, pady=(4, 0))  # Antes da lista (que cresce): a cobertura nunca fica cortada
    lista = ctk.CTkScrollableFrame(esquerda, fg_color="transparent")
    lista.pack(fill="both", expand=True)

    # --- Direita: as abas ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=1, column=1, sticky="nsew", padx=(4, 10), pady=(6, 0))
    abas = ctk.CTkTabview(direita)
    abas.pack(fill="both", expand=True)
    aba_historia, aba_ensaio, aba_exemplo, aba_como = (abas.add(nome) for nome in (ABA_HISTORIA, ABA_ENSAIO, ABA_EXEMPLO, ABA_COMO))

    # Aba História: o formulário que rola e, embaixo, os botões (que não somem se a janela ficar baixa)
    acoes = ctk.CTkFrame(aba_historia, fg_color="transparent")
    acoes.pack(side="bottom", fill="x", pady=(4, 0))
    botao_salvar = ctk.CTkButton(acoes, text="💾 Salvar", width=100, command=lambda: salvar())
    botao_revisar = ctk.CTkButton(acoes, text="✔ Revisar", width=100, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=lambda: revisar())
    botao_copiar = ctk.CTkButton(acoes, text="📋 Copiar roteiro", width=140, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=lambda: copiar())
    botao_excluir = ctk.CTkButton(acoes, text=EXCLUIR, width=150, fg_color="transparent", border_width=1, text_color=tema.cor_par("erro"), command=lambda: excluir())
    for b in (botao_salvar, botao_revisar, botao_copiar, botao_excluir):
        b.pack(side="left", padx=(0, 8))
    corpo = ctk.CTkScrollableFrame(aba_historia, fg_color="transparent")
    corpo.pack(fill="both", expand=True)
    ctk.CTkLabel(corpo, text=f"Título (até {hs.MAX_TITULO} letras)", font=tema.fonte(13, True), anchor="w").pack(fill="x", pady=(2, 0))
    titulo = ctk.CTkEntry(corpo)
    titulo.pack(fill="x")
    contador_titulo = tema.texto_ajuda(corpo, "", LARGURA_DO_TEXTO)
    contador_titulo.pack(fill="x")
    ctk.CTkLabel(corpo, text="Competência (o que o entrevistador quer testar)", font=tema.fonte(13, True), anchor="w").pack(fill="x", pady=(6, 0))
    competencia = ctk.CTkOptionMenu(corpo, values=[hs.SEM_COMPETENCIA, *[c.nome for c in hs.COMPETENCIAS]], width=430, command=lambda _valor: contar())
    competencia.pack(anchor="w")
    quer = tema.texto_ajuda(corpo, "", LARGURA_DO_TEXTO)
    quer.pack(fill="x")
    caixas = {}
    for p in hs.PARTES:
        ctk.CTkLabel(corpo, text=p.nome, font=tema.fonte(13, True), anchor="w").pack(fill="x", pady=(8, 0))
        tema.texto_ajuda(corpo, p.dica, LARGURA_DO_TEXTO).pack(fill="x")
        caixas[p.chave] = ctk.CTkTextbox(corpo, height=76, wrap="word", font=tema.fonte(13))
        caixas[p.chave].pack(fill="x")
        contadores[p.chave] = tema.texto_ajuda(corpo, "", LARGURA_DO_TEXTO)
        contadores[p.chave].pack(fill="x")
    tema.titulo_secao(corpo, "Revisão (regras simples, sem IA)").pack(fill="x", pady=(10, 0))
    resumo_revisao = ctk.CTkLabel(corpo, text="", font=tema.fonte(13, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    resumo_revisao.pack(fill="x")
    for chave in hs.CHAVES_DA_REVISAO:
        linhas[chave] = ctk.CTkLabel(corpo, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 20, font=tema.fonte(12))
        linhas[chave].pack(fill="x", pady=3)
    tema.titulo_secao(corpo, "Roteiro de 2 minutos").pack(fill="x", pady=(10, 0))
    contagem_roteiro = tema.texto_ajuda(corpo, "", LARGURA_DO_TEXTO)
    contagem_roteiro.pack(fill="x")
    caixa_roteiro = _caixa_de_leitura(corpo, 170)
    caixa_roteiro.pack(fill="x", pady=(2, 8))

    # Aba Ensaiar: a pergunta, as histórias que servem e, só depois do botão, a história
    tema.texto_ajuda(aba_ensaio, AJUDA_ENSAIO, LARGURA_DO_TEXTO).pack(fill="x", padx=4, pady=(2, 0))
    ja_existe = tema.texto_ajuda(aba_ensaio, hs.JA_EXISTE, LARGURA_DO_TEXTO)
    ja_existe.pack(fill="x", padx=4, pady=(0, 4))
    botao_sortear = ctk.CTkButton(aba_ensaio, text="🎲 Sortear uma pergunta", width=210, height=34, font=tema.fonte(14, True), command=lambda: sortear())
    botao_sortear.pack(anchor="w", padx=4)
    pergunta_lbl = ctk.CTkLabel(aba_ensaio, text=SEM_PERGUNTA, font=tema.fonte(16, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    pergunta_lbl.pack(fill="x", padx=4, pady=(8, 0))
    competencia_lbl = ctk.CTkLabel(aba_ensaio, text="", font=tema.fonte(12, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    competencia_lbl.pack(fill="x", padx=4)
    quer_lbl = tema.texto_ajuda(aba_ensaio, "", LARGURA_DO_TEXTO)
    quer_lbl.pack(fill="x", padx=4)
    servem_lbl = ctk.CTkLabel(aba_ensaio, text="", font=tema.fonte(13), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    servem_lbl.pack(fill="x", padx=4, pady=(8, 2))
    servem = ctk.CTkFrame(aba_ensaio, fg_color="transparent")
    servem.pack(fill="x", padx=4)
    barra_ensaio = ctk.CTkFrame(aba_ensaio, fg_color="transparent")
    barra_ensaio.pack(side="bottom", fill="x", padx=4)  # Antes da caixa (que cresce): se a janela ficar baixa, o botão Ensaiei não some
    botao_ensaiei = ctk.CTkButton(barra_ensaio, text="✔ Ensaiei", width=120, state="disabled", command=lambda: ensaiei())
    botao_ensaiei.pack(side="left")
    caixa_ensaio = _caixa_de_leitura(aba_ensaio, 160)
    caixa_ensaio.pack(fill="both", expand=True, padx=4, pady=(8, 4))

    # Abas Exemplo e Como funciona: só leitura
    caixa_exemplo = _caixa_de_leitura(aba_exemplo, 400, _texto_do_exemplo())
    caixa_exemplo.pack(fill="both", expand=True, padx=2, pady=2)
    caixa_como = _caixa_de_leitura(aba_como, 400, _texto_de_como_funciona())
    caixa_como.pack(fill="both", expand=True, padx=2, pady=2)

    # --- Rodapé ---
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 10))
    status = ctk.CTkLabel(rodape, text="", anchor="w", justify="left", wraplength=760, font=tema.fonte(12))
    status.pack(side="left", fill="x", expand=True)
    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=lambda: fechar())
    botao_fechar.pack(side="right")

    def dizer(texto, cor="texto_secundario"):
        estado["armado"] = None  # Qualquer outra coisa que você faça desfaz o pedido de segundo toque
        botao_excluir.configure(text=EXCLUIR)
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def confirmar(motivo, mensagem):
        """Dois toques: o primeiro só avisa e o segundo, igual, vale. Ficar no meio com outra ação (que chama dizer) desfaz o aviso."""
        if estado["armado"] == motivo:
            estado["armado"] = None
            return True
        dizer(mensagem, "aviso")
        estado["armado"] = motivo
        return False

    def ler_campos():
        nome = competencia.get()
        return {"titulo": titulo.get(), "competencia": next((c.id for c in hs.COMPETENCIAS if c.nome == nome), ""),
                **{chave: caixa.get("1.0", "end-1c") for chave, caixa in caixas.items()}}

    def sujo():
        """Tem algo escrito que ainda não foi salvo?"""
        return ler_campos() != estado["base"]

    def contar(_evento=None):
        n = hs.tamanho(titulo.get(), uma_linha=True)
        contador_titulo.configure(text=f"{n}/{hs.MAX_TITULO} letras", text_color=tema.cor_par("erro" if n > hs.MAX_TITULO else "texto_secundario"))
        for chave, caixa in caixas.items():
            n = hs.tamanho(caixa.get("1.0", "end-1c"))
            contadores[chave].configure(text=f"{n}/{hs.MAX_PARTE} letras", text_color=tema.cor_par("erro" if n > hs.MAX_PARTE else "texto_secundario"))
        escolhida = ler_campos()["competencia"]
        quer.configure(text="O que o entrevistador quer saber: " + hs.competencia(escolhida).quer if escolhida else "Escolha a competência: é com ela que o ensaio acha a história certa.")

    def preencher(h):
        titulo.delete(0, "end")
        titulo.insert(0, h["titulo"] if h else "")
        competencia.set(hs.competencia(h["competencia"]).nome if h else hs.SEM_COMPETENCIA)
        for chave, caixa in caixas.items():
            caixa.delete("1.0", "end")
            caixa.insert("1.0", h[chave] if h else "")
        estado["base"] = ler_campos()
        contar()

    def limpar_revisao():
        for rotulo in (resumo_revisao, contagem_roteiro, *linhas.values()):
            rotulo.configure(text="")
        _escrever(caixa_roteiro, "")

    def marcar():
        for id_da_historia, botao in botoes.items():
            botao.configure(fg_color=tema.cor_par("nav_ativo") if id_da_historia == estado["id"] else "transparent")

    def atualizar_lista():
        """Lê as histórias do banco e refaz a lista e a cobertura. Banco travado: a janela abre do mesmo jeito, com a lista vazia e um aviso."""
        try:
            historias, estado["leu"] = hs.listar(), True
        except Exception as erro:
            print_log(f"Histórias STAR: não li as histórias ({erro.__class__.__name__}).")
            historias, estado["leu"] = [], False
            dizer(AVISO_DO_BANCO, "aviso")
        estado["historias"] = historias
        for filho in lista.winfo_children():
            filho.destroy()
        botoes.clear()
        detalhes.clear()
        fonte = tema.fonte(13)
        for h in historias:
            botoes[h["id"]] = ctk.CTkButton(lista, text=_caber(h["titulo"] or "(sem título)", fonte), anchor="w", height=28, font=fonte, fg_color="transparent",
                                            text_color=tema.cor_par("texto"), hover_color=tema.cor_par("nav_ativo"), command=lambda i=h["id"]: selecionar(i))
            botoes[h["id"]].pack(fill="x", pady=(6, 0))
            detalhes[h["id"]] = tema.texto_ajuda(lista, hs.detalhe_da_historia(h), LARGURA_DA_LISTA - 50)
            detalhes[h["id"]].pack(fill="x", padx=(14, 0))
        resumo_da_lista.configure(text=f"Minhas histórias: {len(historias)} de {hs.MAX_HISTORIAS}")
        cobertura.configure(text=hs.texto_da_cobertura(historias) if estado["leu"] else "")
        marcar()
        return historias

    def revisar(avisar=True):
        """Confere o que está nas caixas (sem salvar), mostra as 5 conferências e o roteiro. Devolve as conferências."""
        campos = ler_campos()
        dicas = hs.revisar(campos)
        resumo_revisao.configure(text=hs.resumo_da_revisao(dicas))
        for d in dicas:
            linhas[d.chave].configure(text=hs.linha_da_dica(d), text_color=tema.cor_par(COR_DO_ESTADO[d.estado]))
        palavras = hs.palavras_do_roteiro(campos)
        contagem_roteiro.configure(text=f"{palavras} palavras · uns {hs.tempo_do_roteiro(palavras)} de fala")
        _escrever(caixa_roteiro, hs.roteiro(campos))
        if avisar:
            avisos = sum(1 for d in dicas if d.estado != "ok")
            dizer("A revisão não achou nada a corrigir." if not avisos else f"A revisão tem {avisos} {'aviso' if avisos == 1 else 'avisos'}: veja abaixo. Nada disso impede de salvar.",
                  "aviso" if avisos else "sucesso")
        return dicas

    def selecionar(id_da_historia):
        h = next((x for x in estado["historias"] if x["id"] == id_da_historia), None)
        if h is None:
            dizer("Essa história não existe mais: ela foi excluída?", "aviso")
            return None
        if sujo() and not confirmar(("abrir", id_da_historia), NAO_SALVO):
            return None
        estado["id"] = id_da_historia
        preencher(h)
        revisar(avisar=False)
        marcar()
        abas.set(ABA_HISTORIA)
        _ao_topo(corpo)
        dizer("Mude o que quiser e aperte Salvar. Revisar confere o texto sem salvar.", "texto_secundario")
        return h

    def nova():
        if sujo() and not confirmar(("nova",), NAO_SALVO):
            return False
        estado["id"] = None
        preencher(None)
        limpar_revisao()
        marcar()
        abas.set(ABA_HISTORIA)
        _ao_topo(corpo)
        titulo.focus_set()
        dizer("Escolha a competência, escreva as 4 partes e aperte Salvar.", "texto_secundario")
        return True

    def salvar():
        """Guarda o que está nas caixas (cria ou edita) e mostra a revisão. Devolve a história, ou None se algo impediu."""
        try:
            h = hs.salvar(ler_campos(), estado["id"])
        except hs.ErroHistoria as erro:  # Texto grande demais, sem título ou sem competência: nada foi gravado e o texto continua na tela
            dizer(str(erro), "erro")
            return None
        except Exception as erro:  # Banco travado
            print_log(f"Histórias STAR: não guardei a história ({erro.__class__.__name__}).")
            dizer("Não consegui guardar agora: o banco do app não respondeu. O seu texto continua aqui: aperte Salvar de novo em alguns segundos.", "erro")
            return None
        estado["id"] = h["id"]
        estado["base"] = ler_campos()
        atualizar_lista()
        dicas = revisar(avisar=False)
        avisos = sum(1 for d in dicas if d.estado != "ok")
        dizer("✔ História guardada. " + ("A revisão não achou nada a corrigir." if not avisos else f"A revisão tem {avisos} {'aviso' if avisos == 1 else 'avisos'}: veja abaixo (nada disso impede de salvar)."),
              "aviso" if avisos else "sucesso")
        return h

    def excluir():
        if estado["id"] is None:
            dizer("Escolha uma história na lista para excluir.", "aviso")
            return False
        nome = next((h["titulo"] for h in estado["historias"] if h["id"] == estado["id"]), "esta história")
        if not confirmar(("excluir", estado["id"]), f"Excluir “{nome}”? Isso não tem volta. Aperte Excluir de novo para confirmar, ou qualquer outro botão para desistir."):
            botao_excluir.configure(text=EXCLUIR_DE_NOVO)
            return False
        try:
            existia = hs.excluir(estado["id"])
        except Exception as erro:  # Banco travado
            print_log(f"Histórias STAR: não excluí a história ({erro.__class__.__name__}).")
            dizer("Não consegui excluir agora: o banco do app não respondeu. Tente de novo em alguns segundos.", "erro")
            return False
        estado["id"] = None
        preencher(None)
        limpar_revisao()
        atualizar_lista()
        dizer(f"✔ “{nome}” foi excluída." if existia else "Essa história já tinha sido excluída (no celular?).", "sucesso" if existia else "aviso")
        return existia

    def copiar():
        campos = ler_campos()
        if not any(campos[chave].strip() for chave in hs.CAMPOS):
            dizer("Escreva a história primeiro: o roteiro vem do que está nas 4 caixas.", "aviso")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(hs.roteiro(campos))
        faltam = hs.pendencias(campos)
        dizer("✔ Roteiro copiado." + (f" Atenção: {faltam} {'parte está' if faltam == 1 else 'partes estão'} em {hs.PREENCHA}: escreva e copie de novo." if faltam else " Cole onde quiser."),
              "aviso" if faltam else "sucesso")
        return True

    def ver_exemplo():
        abas.set(ABA_EXEMPLO)
        dizer("Este é um exemplo inventado: não foi guardado e não é a sua história.", "texto_secundario")

    def sortear():
        """Mostra uma pergunta (nunca a mesma de antes) e, abaixo, os botões das suas histórias prontas para a competência dela, ou o convite para criar uma."""
        q = hs.sortear_pergunta(estado["pergunta"], sorteio=SORTEIO)
        comp, texto = hs.pergunta(q)
        estado.update(pergunta=q, ensaio=None, contado=False)
        pergunta_lbl.configure(text=texto)
        competencia_lbl.configure(text=f"Competência: {comp.nome}")
        quer_lbl.configure(text="O que o entrevistador quer saber: " + comp.quer)
        _escrever(caixa_ensaio, "")
        botao_ensaiei.configure(state="disabled")
        for b in servem_botoes:
            b.destroy()
        servem_botoes.clear()
        try:
            prontas, leu = hs.historias_da_competencia(comp.id), True
        except Exception as erro:  # Banco travado: a pergunta aparece do mesmo jeito
            print_log(f"Histórias STAR: não li as histórias do ensaio ({erro.__class__.__name__}).")
            prontas, leu = [], False
        if prontas:
            servem_lbl.configure(text="Histórias suas que servem para esta pergunta. Responda em voz alta antes de abrir:")
            for h in prontas:
                b = ctk.CTkButton(servem, text=f"👁 Mostrar minha história: {h['titulo']}", anchor="w", command=lambda i=h["id"]: mostrar(i))
                b.pack(fill="x", pady=2)
                servem_botoes.append(b)
        else:
            servem_lbl.configure(text="Você ainda não tem uma história pronta para esta competência. Crie uma na aba História (botão Nova história) ou termine um rascunho: "
                                      "quando ela tiver as 4 partes escritas, aparece aqui.")
        if not leu:
            dizer(AVISO_DO_BANCO, "aviso")
        else:
            dizer("Responda em voz alta e só depois abra a sua história." if prontas else "Sem história para esta competência ainda: crie uma e volte.", "texto_secundario")
        return q

    def mostrar(id_da_historia):
        try:
            h = hs.obter(id_da_historia)
        except Exception as erro:  # Banco travado
            print_log(f"Histórias STAR: não li a história do ensaio ({erro.__class__.__name__}).")
            h = None
        if h is None:
            dizer("Não achei essa história: ela foi excluída ou o banco não respondeu.", "aviso")
            return None
        _escrever(caixa_ensaio, hs.roteiro(h))
        estado.update(ensaio=id_da_historia, contado=False)
        botao_ensaiei.configure(state="normal")
        dizer("Compare com o que você disse em voz alta: a Ação ficou clara? O Resultado tem número? Quando terminar, aperte Ensaiei.", "texto_secundario")
        return h

    def ensaiei():
        if estado["ensaio"] is None or estado["contado"]:
            dizer("Abra uma das suas histórias antes de contar o ensaio.", "aviso")
            return None
        try:
            n = hs.contar_ensaio(estado["ensaio"])
        except Exception as erro:  # Banco travado
            print_log(f"Histórias STAR: não contei o ensaio ({erro.__class__.__name__}).")
            dizer("Não consegui anotar o ensaio agora: o banco do app não respondeu.", "erro")
            return None
        if n is None:
            dizer("Essa história não existe mais: ela foi excluída?", "aviso")
            return None
        estado["contado"] = True
        botao_ensaiei.configure(state="disabled")
        atualizar_lista()
        dizer(f"✔ Ensaio anotado: a história está {hs.texto_dos_ensaios(n)}. Aperte Sortear para outra pergunta.", "sucesso")
        return n

    def fechar(_evento=None):
        if sujo() and not confirmar(("fechar",), NAO_SALVO):
            return False
        dialogo.destroy()
        return True

    # shortcut: os contadores de letras só se atualizam ao soltar uma tecla (colar com o mouse só aparece na próxima tecla, em Revisar ou em Salvar); melhorar se alguém reclamar
    titulo.bind("<KeyRelease>", contar)
    for caixa in caixas.values():
        caixa.bind("<KeyRelease>", contar)
    dialogo.bind("<Escape>", fechar)
    dialogo.protocol("WM_DELETE_WINDOW", fechar)  # O X da janela passa pelo mesmo aviso de texto não salvo
    historias = atualizar_lista()
    preencher(None)
    limpar_revisao()
    if estado["leu"]:
        dizer("Escolha uma história na lista ou escreva a primeira ao lado." if historias else "Você ainda não guardou nenhuma história: escolha a competência, escreva as 4 partes e aperte Salvar.",
              "texto_secundario")
    refs.update(aviso=aviso_fixo, ja_existe=ja_existe, abas=abas, titulo=titulo, contador_titulo=contador_titulo, competencia=competencia, quer=quer, caixas=caixas, lista=lista, cobertura=cobertura,
                resumo_da_lista=resumo_da_lista, status=status, resumo_revisao=resumo_revisao, contagem_roteiro=contagem_roteiro, caixa_roteiro=caixa_roteiro,
                pergunta=pergunta_lbl, competencia_da_pergunta=competencia_lbl, quer_da_pergunta=quer_lbl, servem=servem_lbl, caixa_ensaio=caixa_ensaio, caixa_exemplo=caixa_exemplo,
                caixa_como=caixa_como, botao_nova=botao_nova, botao_exemplo=botao_exemplo, botao_salvar=botao_salvar, botao_revisar=botao_revisar, botao_copiar=botao_copiar,
                botao_excluir=botao_excluir, botao_sortear=botao_sortear, botao_ensaiei=botao_ensaiei, botao_fechar=botao_fechar, nova=nova, selecionar=selecionar, salvar=salvar,
                excluir=excluir, revisar=revisar, copiar=copiar, ver_exemplo=ver_exemplo, sortear=sortear, mostrar=mostrar, ensaiei=ensaiei, fechar=fechar, contar=contar, ler_campos=ler_campos)
    return refs
