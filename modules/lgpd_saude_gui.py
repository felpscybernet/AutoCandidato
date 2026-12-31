"""Janela "LGPD e dados de saúde para TI": o aviso de que é material de estudo fica no topo, e embaixo vêm três abas. Noções: os cartões em 4 grupos, com uma busca simples.
Casos: os casos do dia a dia, com a melhor nota de cada um à esquerda; à direita o contexto, as opções (de A a D, em ordem sorteada), o porquê na hora e o que fazer na prática.
Minha lista: a lista de verificação da TI de uma clínica, com as caixinhas guardadas, a porcentagem pronta e o botão que copia o plano de melhoria. O conteúdo e as regras estão
em lgpd_saude; só a melhor nota de cada caso e as caixinhas ficam no banco. Sem IA e sem internet."""
import random
from tkinter import TclError

import customtkinter as ctk

from .utils import print_log
import modules.lgpd_saude as lg
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 800  # Dos textos que ocupam a aba inteira (noções e lista): cabe na janela de 940
LARGURA_DA_LISTA = 300  # A lista dos casos, à esquerda
LARGURA_DO_CASO = 530  # O que sobra à direita da lista, depois das margens e da barra de rolagem
ABA_NOCOES, ABA_CASOS, ABA_LISTA = "Noções", "Casos", "Minha lista"
LETRAS = "ABCD"  # Uma letra por opção; lg.MAX_OPCOES não passa disso
# shortcut: a escolha é só pelo clique (na letra ou no texto da opção), sem as teclas A a D; acrescentar as teclas se o treino passar a ser feito sem mouse


def _nota_guardada(caso_id):
    try:
        return lg.melhor_nota(caso_id)
    except Exception:  # Banco ocupado: a janela abre mesmo assim, só sem a nota
        return None


def _ao_topo(rolagem):
    try:
        rolagem._parent_canvas.yview_moveto(0)  # Não há método público para voltar ao topo; sem isso a tela nova ficaria na altura da anterior
    except (AttributeError, TclError):
        pass


def _cartao(pai, n):
    """O cartão de uma noção: o termo, a explicação, o exemplo, o que a TI faz e (se houver) a referência com o aviso de conferir o texto atual."""
    quadro = ctk.CTkFrame(pai, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    ctk.CTkLabel(quadro, text=n.termo, font=tema.fonte(15, True), anchor="w", justify="left").pack(fill="x", padx=14, pady=(10, 2))
    textos = [n.explicacao, f"{lg.ROTULO_EXEMPLO}: {n.exemplo}", f"{lg.ROTULO_TI}: {n.ti_faz}"]
    for texto in textos:
        ctk.CTkLabel(quadro, text=texto, font=tema.fonte(13), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 60).pack(fill="x", padx=14, pady=(0, 4))
    if n.referencia:
        tema.texto_ajuda(quadro, f"Referência: {lg.texto_da_referencia(n)}", LARGURA_DO_TEXTO - 60).pack(fill="x", padx=14, pady=(0, 4))
    ctk.CTkFrame(quadro, fg_color="transparent", height=6).pack()  # Um respiro embaixo do último texto
    return quadro


def _aba_nocoes(aba):
    topo = ctk.CTkFrame(aba, fg_color="transparent")
    topo.pack(fill="x", padx=8, pady=(6, 0))
    busca = ctk.CTkEntry(topo, placeholder_text="Procurar: senha, incidente, prontuário, fornecedor...")
    busca.pack(side="left", fill="x", expand=True)
    ctk.CTkButton(topo, text="Limpar", width=80, command=lambda: buscar("")).pack(side="left", padx=(8, 0))
    contagem = tema.texto_ajuda(aba, "", LARGURA_DO_TEXTO)
    contagem.pack(fill="x", padx=8, pady=(4, 0))
    rolagem = ctk.CTkScrollableFrame(aba, fg_color="transparent")
    rolagem.pack(fill="both", expand=True, padx=2, pady=(4, 2))
    intro = tema.texto_ajuda(rolagem, f"{lg.INTRO}\n\n{lg.INTRO_NOCOES}\n\n{lg.LIMITES}", LARGURA_DO_TEXTO - 30)
    titulos = {grupo: tema.titulo_secao(rolagem, grupo) for grupo in lg.GRUPOS_NOCOES}
    cartoes = {n.id: _cartao(rolagem, n) for n in lg.NOCOES}
    vazio = tema.texto_ajuda(rolagem, "Nenhum cartão tem todas essas palavras. Apague uma delas, ou use Limpar, para ver mais.", LARGURA_DO_TEXTO - 30)

    def filtrar(texto=None):
        """Mostra só os cartões que têm todas as palavras do campo (ou de `texto`), agrupados; devolve quantos são."""
        texto = busca.get() if texto is None else texto
        achados = lg.buscar_nocoes(texto)
        for widget in (intro, *titulos.values(), *cartoes.values(), vazio):
            widget.pack_forget()
        if not texto.strip():
            intro.pack(fill="x", padx=8, pady=(0, 6))
        for grupo in lg.GRUPOS_NOCOES:
            do_grupo = [n for n in achados if n.grupo == grupo]
            if do_grupo:
                titulos[grupo].pack(fill="x", padx=8, pady=(12, 2))
                for n in do_grupo:
                    cartoes[n.id].pack(fill="x", padx=8, pady=4)
        if not achados:
            vazio.pack(fill="x", padx=8, pady=8)
        contagem.configure(text=f"{len(achados)} de {len(lg.NOCOES)} cartões" + (f" com “{texto.strip()}”" if texto.strip() else ""))
        _ao_topo(rolagem)
        return len(achados)

    def buscar(texto):
        busca.delete(0, "end")
        busca.insert(0, texto)
        return filtrar(texto)

    busca.bind("<KeyRelease>", lambda evento: filtrar())
    filtrar("")
    return {"busca": busca, "buscar": buscar, "filtrar": filtrar, "contagem": contagem, "cartoes": cartoes, "titulos_dos_grupos": titulos, "intro_nocoes": intro,
            "sem_resultado": vazio, "rolagem_nocoes": rolagem}


def _aba_casos(aba):
    estado = {"id": None, "semente": 0, "ordem": [], "respondida": False}
    aba.grid_columnconfigure(1, weight=1)
    aba.grid_rowconfigure(0, weight=1)

    # --- Esquerda: os casos, por nível, cada um com a melhor nota ---
    esquerda = ctk.CTkScrollableFrame(aba, width=LARGURA_DA_LISTA, fg_color="transparent")
    esquerda.grid(row=0, column=0, sticky="ns", padx=(2, 4), pady=(4, 0))
    progresso = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 30)
    progresso.pack(fill="x", padx=6, pady=(0, 2))
    botoes, notas = {}, {}
    for nivel, nome in lg.NIVEIS.items():
        tema.titulo_secao(esquerda, nome).pack(fill="x", padx=6, pady=(10, 0))
        for c in lg.casos_do_nivel(nivel):
            botoes[c.id] = ctk.CTkButton(esquerda, text=c.titulo, anchor="w", height=28, font=tema.fonte(13), fg_color="transparent", text_color=tema.cor_par("texto"),
                                         hover_color=tema.cor_par("nav_ativo"), command=lambda i=c.id: iniciar(i))
            botoes[c.id].pack(fill="x", pady=(4, 0))
            notas[c.id] = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 30)
            notas[c.id].pack(fill="x", padx=(14, 0))

    # --- Direita: a barra de baixo primeiro (os botões não somem se a janela ficar baixa) e, acima dela, o conteúdo que rola ---
    direita = ctk.CTkFrame(aba, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 2), pady=(4, 0))
    rodape = ctk.CTkFrame(direita, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", pady=(6, 0))
    botao_refazer = ctk.CTkButton(rodape, text="🔁 Refazer", width=130, state="disabled", command=lambda: iniciar(estado["id"]))
    botao_refazer.pack(side="left")
    botao_proximo = ctk.CTkButton(rodape, text="Escolha um caso", width=190, state="disabled", command=lambda: avancar())
    botao_proximo.pack(side="right")
    rolagem = ctk.CTkScrollableFrame(direita, fg_color="transparent")
    rolagem.pack(fill="both", expand=True)
    quadros = {nome: ctk.CTkFrame(rolagem, fg_color="transparent") for nome in ("intro", "caso")}

    def mostrar(nome):
        for quadro in quadros.values():
            quadro.pack_forget()
        quadros[nome].pack(fill="x", expand=True)
        _ao_topo(rolagem)

    def rotulo(pai, tamanho=13, negrito=False, cor=None):
        return ctk.CTkLabel(pai, text="", wraplength=LARGURA_DO_CASO - 20, justify="left", anchor="w", font=tema.fonte(tamanho, negrito),
                            **({"text_color": tema.cor_par(cor)} if cor else {}))

    # Tela 1: como funciona (a aba abre aqui)
    tema.titulo_secao(quadros["intro"], lg.TITULO).pack(fill="x", padx=8, pady=(4, 6))
    for texto in (lg.INTRO_CASOS, lg.LIMITES):
        r = rotulo(quadros["intro"])
        r.configure(text=texto)
        r.pack(fill="x", padx=8, pady=(0, 10))

    # Tela 2: um caso
    q = quadros["caso"]
    titulo = rotulo(q, 17, True)
    titulo.pack(fill="x", padx=8, pady=(4, 0))
    nivel_do_caso = tema.texto_ajuda(q, "", LARGURA_DO_CASO)
    nivel_do_caso.pack(fill="x", padx=8)
    cartao = ctk.CTkFrame(q, corner_radius=10, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
    cartao.pack(fill="x", padx=8, pady=(6, 0))
    contexto = ctk.CTkLabel(cartao, text="", wraplength=LARGURA_DO_CASO - 50, justify="left", anchor="w")
    contexto.pack(fill="x", padx=14, pady=10)
    pergunta = rotulo(q, 15, True)
    pergunta.configure(text="O que você faz?")
    pergunta.pack(fill="x", padx=8, pady=(10, 6))
    resultado = ctk.CTkFrame(q, fg_color="transparent", height=1)  # Sem filhos ele fica com 1 de altura; as opções entram sempre antes dele
    resultado.pack(fill="x")
    linhas = []  # (quadro da opção, botão com a letra, texto da opção)
    for posicao in range(lg.MAX_OPCOES):
        linha = ctk.CTkFrame(q, corner_radius=8, fg_color="transparent", border_width=1, border_color=tema.cor_par("borda"))
        letra = ctk.CTkButton(linha, text=LETRAS[posicao], width=36, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                              command=lambda p=posicao: escolher(p))
        letra.pack(side="left", padx=8, pady=6)
        texto = ctk.CTkLabel(linha, text="", wraplength=LARGURA_DO_CASO - 100, justify="left", anchor="w", font=tema.fonte(13))
        texto.pack(side="left", fill="x", expand=True, padx=(0, 10), pady=6)
        texto.bind("<Button-1>", lambda evento, p=posicao: escolher(p))
        linhas.append((linha, letra, texto))
    feedback = rotulo(resultado)
    dica = rotulo(resultado, cor="sucesso")  # Só aparece quando você erra: qual era a melhor e por quê
    pratica_titulo = tema.titulo_secao(resultado, "O que fazer na prática")
    pratica_texto = rotulo(resultado)
    nota_texto = rotulo(resultado, 14, True)

    def mostrar_resultado(com_dica):
        for widget in (feedback, dica, pratica_titulo, pratica_texto, nota_texto):
            widget.pack_forget()
        feedback.pack(fill="x", padx=8, pady=(8, 0))
        if com_dica:
            dica.pack(fill="x", padx=8, pady=(8, 0))
        pratica_titulo.pack(fill="x", padx=8, pady=(12, 2))
        pratica_texto.pack(fill="x", padx=8)
        nota_texto.pack(fill="x", padx=8, pady=(12, 6))

    def pintar(posicao, nome_da_cor):
        linha, letra, _ = linhas[posicao]
        letra.configure(fg_color=tema.cor_par(nome_da_cor), text_color=tema.TEXTO_SOBRE_COR)
        linha.configure(border_color=tema.cor_par(nome_da_cor))

    def atualizar_lista():
        try:
            guardadas = lg.notas_guardadas()
        except Exception:  # Banco ocupado: sem as notas, a lista continua funcionando
            guardadas = None
        for c in lg.CASOS:
            notas[c.id].configure(text=f"{lg.NIVEIS[c.nivel]} · {lg.rotulo_da_nota(None if guardadas is None else guardadas.get(c.id))}")
            botoes[c.id].configure(fg_color=tema.cor_par("nav_ativo") if c.id == estado["id"] else "transparent")
        if guardadas is None:
            progresso.configure(text=f"{len(lg.CASOS)} casos")
        else:
            progresso.configure(text=f"{len(guardadas)} de {len(lg.CASOS)} casos feitos • {sum(n >= lg.NOTA_CERTA for n in guardadas.values())} com nota {lg.NOTA_CERTA}")

    def montar_caso():
        lista = lg.opcoes(estado["id"])
        estado["ordem"] = lg.ordem_das_opcoes(estado["id"], estado["semente"])
        estado["respondida"] = False
        for linha, _, _ in linhas:
            linha.pack_forget()
        for (linha, letra, texto), indice in zip(linhas, estado["ordem"]):  # Caso de 3 opções: a quarta linha fica escondida
            texto.configure(text=lista[indice][0])
            letra.configure(fg_color="transparent", text_color=tema.cor_par("texto"), hover=True)
            linha.configure(border_color=tema.cor_par("borda"))
            linha.pack(fill="x", padx=8, pady=3, before=resultado)
        for widget in (feedback, dica, pratica_titulo, pratica_texto, nota_texto):
            widget.pack_forget()
        botao_proximo.configure(state="disabled", text="Próximo caso ➜")
        _ao_topo(rolagem)

    def escolher(posicao):
        if estado["id"] is None or estado["respondida"] or not 0 <= posicao < len(estado["ordem"]):  # Uma resposta por tentativa
            return None
        indice = estado["ordem"][posicao]
        acertou, porque = lg.responder(estado["id"], indice)
        estado["respondida"] = True
        antes = _nota_guardada(estado["id"])
        try:
            n, melhor = lg.registrar(estado["id"], indice)
        except Exception:  # Banco ocupado: o resultado aparece mesmo assim, só que sem guardar a nota
            n, melhor = lg.nota(estado["id"], indice), None
        for _, letra, _ in linhas:
            letra.configure(hover=False)
        pintar(posicao, "sucesso" if acertou else "erro")
        if acertou:
            feedback.configure(text=f"✔ {lg.ACERTOU} {porque}", text_color=tema.cor_par("sucesso"))
        else:
            melhor_texto, melhor_porque = lg.opcoes(estado["id"])[lg.MELHOR]
            pintar(estado["ordem"].index(lg.MELHOR), "sucesso")
            feedback.configure(text=f"✘ {lg.ERROU} {porque}", text_color=tema.cor_par("erro"))
            dica.configure(text=f"✔ A melhor opção era: {melhor_texto}\n{melhor_porque}")
        pratica_texto.configure(text=lg.pratica_em_texto(estado["id"]))
        nota_texto.configure(text=f"Nota deste caso: {n} de 100. {lg.frase_do_recorde(antes, n, melhor)}", text_color=tema.cor_par("sucesso" if n >= lg.NOTA_CERTA else "erro"))
        mostrar_resultado(not acertou)
        botao_proximo.configure(state="normal")
        atualizar_lista()
        return acertou

    def avancar():
        if estado["respondida"]:
            iniciar(lg.proximo(estado["id"]))

    def iniciar(caso_id, semente=None):
        c = lg.caso(caso_id)
        estado.update(id=caso_id, semente=random.randrange(lg.MAX_SEMENTE) if semente is None else semente)
        titulo.configure(text=c.titulo)
        nivel_do_caso.configure(text=lg.NIVEIS[c.nivel])
        contexto.configure(text=c.contexto)
        botao_refazer.configure(state="normal")
        montar_caso()
        mostrar("caso")
        atualizar_lista()

    atualizar_lista()
    mostrar("intro")
    return {"quadros": quadros, "estado": estado, "progresso": progresso, "botoes": botoes, "notas": notas, "iniciar": iniciar, "titulo_do_caso": titulo, "nivel_do_caso": nivel_do_caso,
            "contexto": contexto, "linhas": linhas, "escolher": escolher, "resultado": resultado, "feedback": feedback, "dica": dica, "pratica_titulo": pratica_titulo,
            "pratica_texto": pratica_texto, "nota_texto": nota_texto, "proximo": botao_proximo, "refazer": botao_refazer, "rolagem_casos": rolagem}


def _aba_lista(aba, dialogo):
    caixas = {}  # id do item -> caixa de marcar
    topo = ctk.CTkFrame(aba, fg_color="transparent")
    topo.pack(fill="x", padx=8, pady=(6, 0))
    porcentagem = ctk.CTkLabel(topo, text="", font=tema.fonte(20, True))
    porcentagem.pack(side="left")
    barra = ctk.CTkProgressBar(topo)
    barra.pack(side="left", fill="x", expand=True, padx=(16, 4))
    resumo = ctk.CTkLabel(aba, text="", font=tema.fonte(14), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    resumo.pack(fill="x", padx=8, pady=(6, 0))
    tema.texto_ajuda(aba, lg.INTRO_LISTA, LARGURA_DO_TEXTO).pack(fill="x", padx=8)
    rodape = ctk.CTkFrame(aba, fg_color="transparent")  # Antes da lista, para o botão não sumir se a janela ficar baixa
    rodape.pack(side="bottom", fill="x", padx=8, pady=(4, 2))
    botao_copiar = ctk.CTkButton(rodape, text="📋 Copiar meu plano de melhoria", width=250, command=lambda: copiar_plano())
    botao_copiar.pack(side="left")
    status = ctk.CTkLabel(rodape, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 290, font=tema.fonte(12))
    status.pack(side="left", fill="x", expand=True, padx=(12, 0))
    lista = ctk.CTkScrollableFrame(aba, fg_color="transparent")
    lista.pack(fill="both", expand=True, padx=2, pady=(6, 2))

    def dizer(texto, cor="texto"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def atualizar(pontos=None):
        pontos = lg.porcentagem() if pontos is None else pontos
        porcentagem.configure(text=f"{pontos}% pronto", text_color=tema.cor_par("sucesso" if pontos >= 70 else "aviso" if pontos >= 40 else "erro"))
        barra.set(pontos / 100)
        resumo.configure(text=lg.resumo_da_lista(), text_color=tema.cor_par("texto"))

    def clicou(id_do_item):
        caixa = caixas[id_do_item]
        marcado = bool(caixa.get())
        try:
            pontos = lg.marcar(id_do_item, marcado)
        except Exception as erro:  # Banco travado: a tela volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"LGPD e dados de saúde: não guardei a marca de {id_do_item} ({erro}).")
            if marcado:
                caixa.deselect()
            else:
                caixa.select()
            dizer("Não consegui guardar a marca agora. Tente de novo em alguns segundos.", "erro")
            return
        atualizar(pontos)

    def copiar_plano():
        """Põe o plano de melhoria (o que falta, em ordem de grupo) na área de transferência e devolve o texto; None se o banco não deixar montar."""
        try:
            faltam = len(lg.pendentes())
            texto = lg.plano_de_melhoria()
        except Exception as erro:  # Banco ocupado: sem as marcas não dá para saber o que falta
            print_log(f"LGPD e dados de saúde: não montei o plano ({erro}).")
            dizer("Não consegui montar o plano agora. Tente de novo em alguns segundos.", "erro")
            return None
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        dizer("✔ Plano copiado. Cole num documento ou numa mensagem ao responsável." if faltam else "✔ Tudo está marcado, então copiei só o resumo. Cole onde quiser.", "sucesso")
        return texto

    try:
        feitos = lg.marcados()
    except Exception:  # Banco ocupado: a lista abre sem as marcas
        feitos = set()
    for grupo in lg.GRUPOS_LISTA:
        tema.titulo_secao(lista, grupo).pack(fill="x", padx=8, pady=(12, 2))
        for it in (i for i in lg.ITENS if i.grupo == grupo):
            quadro = ctk.CTkFrame(lista, fg_color="transparent")
            quadro.pack(fill="x", padx=8, pady=(4, 2))
            caixas[it.id] = ctk.CTkCheckBox(quadro, text=it.titulo, font=tema.fonte(13, True), command=lambda i=it.id: clicou(i))
            caixas[it.id].pack(anchor="w")
            tema.texto_ajuda(quadro, f"Por que importa: {it.por_que}", LARGURA_DO_TEXTO - 40).pack(fill="x", padx=(32, 0))
            ctk.CTkLabel(quadro, text=f"Como começar: {it.como_comecar}", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 40).pack(fill="x", padx=(32, 0))
            if it.id in feitos:
                caixas[it.id].select()
    try:
        atualizar()
    except Exception:  # Banco ocupado: sem a porcentagem, a lista continua funcionando
        porcentagem.configure(text="—")
    return {"porcentagem": porcentagem, "barra": barra, "resumo": resumo, "caixas": caixas, "clicou": clicou, "botao_copiar": botao_copiar, "copiar_plano": copiar_plano,
            "status_da_lista": status}


def abrir(root):
    dialogo = tema.criar_dialogo(root, lg.TITULO, 940, 700)
    aviso = tema.texto_ajuda(dialogo, lg.AVISO, 900)
    aviso.pack(fill="x", padx=14, pady=(10, 0))
    abas = ctk.CTkTabview(dialogo)
    abas.pack(fill="both", expand=True, padx=12, pady=(4, 4))
    refs = {"dialogo": dialogo, "aviso": aviso, "abas": abas}
    refs.update(_aba_nocoes(abas.add(ABA_NOCOES)))
    refs.update(_aba_casos(abas.add(ABA_CASOS)))
    refs.update(_aba_lista(abas.add(ABA_LISTA), dialogo))

    def fechar(evento=None):  # O botão e a tecla Esc chamam esta
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)
    refs.update(fechar=fechar, botao_fechar=botao_fechar)
    return refs
