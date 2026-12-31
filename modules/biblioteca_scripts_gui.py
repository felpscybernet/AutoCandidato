"""Janela da Biblioteca de scripts de TI: à esquerda a busca, os filtros de linguagem e de categoria e a lista (com a marca de quais você já estudou); à direita o script
escolhido (para que serve, quando usar, o código numa caixa de só leitura com fonte monoespaçada, a conferência automática, como funciona, como testar com segurança,
cuidados e como explicar na entrevista), a caixa 'Já estudei' e os botões que copiam o script ou a explicação. Embaixo, em toda tela, o aviso de que os scripts foram
escritos de memória e de que o app nunca executa nenhum. O conteúdo e as regras estão em biblioteca_scripts; só as marcas 'Já estudei' ficam no banco. Sem IA e sem internet."""
from tkinter import TclError

import customtkinter as ctk

import modules.biblioteca_scripts as bs
import modules.ui_tema as tema

LARGURA_DA_LISTA = 370
LARGURA_DO_TEXTO = 500  # O que sobra dos 940 da janela depois da lista, das margens e da barra de rolagem


def _marcados():
    """(os ids marcados, se o banco respondeu). Com o banco ocupado a janela abre mesmo assim, só sem as marcas."""
    try:
        return bs.estudados(), True
    except Exception:
        return set(), False


def _ao_topo(rolagem):
    try:
        rolagem._parent_canvas.yview_moveto(0)  # Não há método público para voltar ao topo; sem isso o script novo ficaria na altura do anterior
    except (AttributeError, TclError):
        pass


def _preencher(caixa, texto):
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")  # Só leitura, mas dá para selecionar e copiar um pedaço


def abrir(root):
    dialogo = tema.criar_dialogo(root, bs.TITULO, 940, 700)
    mono = ctk.CTkFont(family="Consolas", size=12)
    estado = {"id": None}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: busca, filtros e a lista ---
    esquerda = ctk.CTkFrame(dialogo, width=LARGURA_DA_LISTA, fg_color="transparent")
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    tema.titulo_secao(esquerda, "Scripts").pack(fill="x", padx=2)
    contador = ctk.CTkLabel(esquerda, text="", anchor="w", font=tema.fonte(13, True))
    contador.pack(fill="x", padx=2)
    linha_busca = ctk.CTkFrame(esquerda, fg_color="transparent")
    linha_busca.pack(fill="x", pady=(4, 4))
    ctk.CTkLabel(linha_busca, text="🔎 Buscar:").pack(side="left")
    texto_busca = ctk.StringVar(master=dialogo)
    busca = ctk.CTkEntry(linha_busca, textvariable=texto_busca)
    busca.pack(side="left", fill="x", expand=True, padx=(6, 0))
    filtros = ctk.CTkFrame(esquerda, fg_color="transparent")
    filtros.pack(fill="x")
    linguagem = ctk.CTkOptionMenu(filtros, values=[bs.TODAS, *bs.LINGUAGENS], width=112, command=lambda _valor: atualizar())
    linguagem.pack(side="left")
    categoria = ctk.CTkOptionMenu(filtros, values=[bs.TODAS, *bs.CATEGORIAS], width=240, command=lambda _valor: atualizar())
    categoria.pack(side="left", padx=(6, 0))
    quadro, tabela = tema.criar_tabela(esquerda, {"Estudei": 62, "Linguagem": 84, "Script": 205}, altura=19)
    quadro.pack(fill="both", expand=True, pady=(8, 0))
    quantos = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 10)
    quantos.pack(fill="x", padx=2, pady=(2, 0))

    # --- Direita: a barra de baixo primeiro (os botões não somem se a janela ficar baixa) e, acima dela, o conteúdo que rola ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    rodape = ctk.CTkFrame(direita, fg_color="transparent")
    rodape.pack(side="bottom", fill="x", pady=(6, 0))
    linha_marca = ctk.CTkFrame(rodape, fg_color="transparent")
    linha_marca.pack(fill="x")
    estudei = ctk.CTkCheckBox(linha_marca, text="Já estudei este script", state="disabled", command=lambda: ao_marcar())
    estudei.pack(side="left")
    retorno = ctk.CTkLabel(linha_marca, text="", anchor="w")
    retorno.pack(side="left", padx=12)
    linha_botoes = ctk.CTkFrame(rodape, fg_color="transparent")
    linha_botoes.pack(fill="x", pady=(6, 0))
    copiar_script = ctk.CTkButton(linha_botoes, text="📋 Copiar script", width=140, state="disabled", command=lambda: copiar("script"))
    copiar_script.pack(side="left")
    copiar_entrevista = ctk.CTkButton(linha_botoes, text="📋 Copiar explicação da entrevista", width=250, state="disabled", command=lambda: copiar("entrevista"))
    copiar_entrevista.pack(side="left", padx=(8, 0))
    rolagem = ctk.CTkScrollableFrame(direita, fg_color="transparent")
    rolagem.pack(fill="both", expand=True)
    quadros = {nome: ctk.CTkFrame(rolagem, fg_color="transparent") for nome in ("intro", "detalhe")}

    def mostrar(nome):
        for quadro_do_painel in quadros.values():
            quadro_do_painel.pack_forget()
        quadros[nome].pack(fill="x", expand=True)
        _ao_topo(rolagem)

    def rotulo(pai, tamanho=13, negrito=False, cor=None):
        return ctk.CTkLabel(pai, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w", font=tema.fonte(tamanho, negrito),
                            **({"text_color": tema.cor_par(cor)} if cor else {}))

    # Painel 1: como funciona (a janela abre aqui; volta quando a busca não deixa nenhum script escolhido)
    tema.titulo_secao(quadros["intro"], bs.TITULO).pack(fill="x", padx=8, pady=(4, 6))
    vazio = rotulo(quadros["intro"], 13, True, "erro")
    vazio.pack(fill="x", padx=8, pady=(0, 6))
    for texto in (bs.introducao(), bs.LIMITES):
        r = rotulo(quadros["intro"])
        r.configure(text=texto)
        r.pack(fill="x", padx=8, pady=(0, 10))

    # Painel 2: um script
    q = quadros["detalhe"]
    titulo = rotulo(q, 17, True)
    titulo.pack(fill="x", padx=8, pady=(4, 0))
    meta = tema.texto_ajuda(q, "", LARGURA_DO_TEXTO)
    meta.pack(fill="x", padx=8)
    modo = rotulo(q, 12, True)
    modo.pack(fill="x", padx=8, pady=(4, 0))
    corpo = {}

    def secao(nome, chave, cor=None):
        tema.titulo_secao(q, nome).pack(fill="x", padx=8, pady=(12, 2))
        corpo[chave] = rotulo(q, cor=cor)
        corpo[chave].pack(fill="x", padx=8)

    secao("Para que serve", "serve")
    secao("Quando usar", "quando")
    tema.titulo_secao(q, "Script").pack(fill="x", padx=8, pady=(12, 2))
    codigo = ctk.CTkTextbox(q, height=270, wrap="none", font=mono, state="disabled")
    codigo.pack(fill="x", padx=8)
    conferencia = rotulo(q, 12, cor="texto_secundario")
    conferencia.pack(fill="x", padx=8, pady=(4, 0))
    secao("Como funciona", "funciona")
    secao("Como testar com segurança", "testar")
    secao("Cuidados", "cuidados", "aviso")
    secao("Na entrevista", "entrevista")

    # Embaixo, em toda tela: o aviso de que os scripts foram escritos de memória, o que já existe em outro lugar, e o botão de fechar
    def fechar(evento=None):  # O botão e a tecla Esc chamam esta
        dialogo.destroy()

    aviso = ctk.CTkLabel(dialogo, text=bs.AVISO, wraplength=900, justify="left", anchor="w", font=tema.fonte(12, True), text_color=tema.cor_par("aviso"))
    aviso.grid(row=1, column=0, columnspan=2, sticky="we", padx=14, pady=(6, 0))
    outras = tema.texto_ajuda(dialogo, bs.OUTRAS_FUNCOES, 900)
    outras.grid(row=2, column=0, columnspan=2, sticky="we", padx=14, pady=(2, 0))
    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=100, command=fechar)
    botao_fechar.grid(row=3, column=1, sticky="e", padx=10, pady=8)
    dialogo.bind("<Escape>", fechar)

    def contar(achados, marcados, respondeu):
        contador.configure(text=bs.texto_do_progresso(marcados) if respondeu else f"{len(bs.SCRIPTS)} scripts (as marcas não estão disponíveis agora)")
        quantos.configure(text=f"{len(achados)} de {len(bs.SCRIPTS)} scripts na lista")

    def atualizar_marcas():
        """Refaz a coluna 'Estudei' e o contador sem mexer na lista nem no script aberto."""
        marcados, respondeu = _marcados()
        for iid in tabela.get_children():
            tabela.set(iid, "Estudei", "✔" if iid in marcados else "")
        contar([bs.script(iid) for iid in tabela.get_children()], marcados, respondeu)
        return marcados

    def mostrar_script(s):
        estado["id"] = s.id
        marcados, _ = _marcados()
        titulo.configure(text=s.titulo)
        meta.configure(text=f"{s.linguagem} · {bs.NIVEIS[s.nivel]} · {s.categoria}")
        modo.configure(text=bs.MODOS[s.modo], text_color=tema.cor_par("sucesso" if s.modo == bs.MODO_LEITURA else "aviso"))
        corpo["serve"].configure(text=s.serve)
        corpo["quando"].configure(text=s.quando)
        _preencher(codigo, bs.texto_do_script(s))
        conferencia.configure(text=bs.linha_da_conferencia(s))
        corpo["funciona"].configure(text=bs.topicos(s.funciona))
        corpo["testar"].configure(text=bs.topicos(s.testar))
        corpo["cuidados"].configure(text=bs.topicos(s.cuidados))
        corpo["entrevista"].configure(text=bs.entrevista(s))
        (estudei.select if s.id in marcados else estudei.deselect)()
        for controle in (estudei, copiar_script, copiar_entrevista):
            controle.configure(state="normal")
        retorno.configure(text="")
        mostrar("detalhe")

    def mostrar_intro(mensagem=""):
        estado["id"] = None
        vazio.configure(text=mensagem)
        estudei.deselect()
        for controle in (estudei, copiar_script, copiar_entrevista):
            controle.configure(state="disabled")
        retorno.configure(text="")
        mostrar("intro")

    def selecionar(id_do_script):
        tabela.selection_set(id_do_script)
        tabela.focus(id_do_script)
        tabela.see(id_do_script)
        mostrar_script(bs.script(id_do_script))

    def ao_selecionar(_evento=None):
        marcado = tabela.selection()
        if marcado and marcado[0] != estado["id"]:
            mostrar_script(bs.script(marcado[0]))

    def atualizar():
        """Refaz a lista com o que está digitado e nos filtros. O script aberto continua aberto se ainda estiver na lista; senão volta a explicação."""
        digitado = texto_busca.get().strip()
        achados = bs.buscar(digitado, linguagem.get(), categoria.get())
        marcados, respondeu = _marcados()
        tabela.delete(*tabela.get_children())
        for s in achados:
            tabela.insert("", "end", iid=s.id, values=("✔" if s.id in marcados else "", s.linguagem, s.titulo))
        contar(achados, marcados, respondeu)
        if estado["id"] in {s.id for s in achados}:
            tabela.selection_set(estado["id"])
        else:
            mostrar_intro("" if achados else f"Nenhum script combina com “{digitado}”. Tente outra palavra ou mude os filtros.")
        return achados

    def escolher_linguagem(nome):
        linguagem.set(nome)
        atualizar()

    def escolher_categoria(nome):
        categoria.set(nome)
        atualizar()

    def ao_marcar():
        if estado["id"] is None:
            return
        quer = bool(estudei.get())
        try:
            bs.marcar(estado["id"], quer)
        except Exception:  # Banco ocupado: a caixa volta ao que estava, para não mentir
            (estudei.deselect if quer else estudei.select)()
            retorno.configure(text="Não consegui guardar a marca agora. Tente de novo.", text_color=tema.cor_par("erro"))
            return
        atualizar_marcas()
        retorno.configure(text="✔ Marcado como estudado" if quer else "Marca tirada", text_color=tema.cor_par("sucesso"))

    def copiar(campo):
        if estado["id"] is None:
            return None
        s = bs.script(estado["id"])
        texto = bs.texto_do_script(s) if campo == "script" else bs.texto_da_entrevista(s)
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        retorno.configure(text="✔ Script copiado" if campo == "script" else "✔ Explicação copiada", text_color=tema.cor_par("sucesso"))
        return texto

    texto_busca.trace_add("write", lambda *_: atualizar())
    tabela.bind("<<TreeviewSelect>>", ao_selecionar)
    atualizar()  # Também mostra a explicação, porque ainda não há script escolhido
    busca.focus_set()
    return {"dialogo": dialogo, "tabela": tabela, "busca": busca, "texto_busca": texto_busca, "linguagem": linguagem, "categoria": categoria, "contador": contador,
            "quantos": quantos, "quadros": quadros, "vazio": vazio, "titulo": titulo, "meta": meta, "modo": modo, "serve": corpo["serve"], "quando": corpo["quando"],
            "codigo": codigo, "conferencia": conferencia, "funciona": corpo["funciona"], "testar": corpo["testar"], "cuidados": corpo["cuidados"],
            "entrevista": corpo["entrevista"], "estudei": estudei, "retorno": retorno, "copiar_script": copiar_script, "copiar_entrevista": copiar_entrevista,
            "aviso": aviso, "outras": outras, "botao_fechar": botao_fechar, "estado": estado, "atualizar": atualizar, "selecionar": selecionar,
            "ao_selecionar": ao_selecionar, "escolher_linguagem": escolher_linguagem, "escolher_categoria": escolher_categoria, "ao_marcar": ao_marcar,
            "copiar": copiar, "fechar": fechar}
