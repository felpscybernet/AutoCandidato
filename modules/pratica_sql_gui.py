"""Janela do Praticar SQL: lista de exercícios (✔ nos resolvidos), enunciado, caixa para escrever a consulta, resultado em tabela e correção
automática. A lógica (banco de exercícios, execução segura e correção) está em pratica_sql."""
from tkinter import messagebox

import customtkinter as ctk

import modules.pratica_sql as pratica
import modules.ui_tema as tema

COR_DO_NIVEL = {pratica.INICIANTE: "sucesso", pratica.INTERMEDIARIO: "aviso", pratica.AVANCADO: "erro"}
MARCA = {"resolvido": "✔", "visto": "👁", "": "  "}
AJUDA = ("Escreva a consulta e aperte Ctrl+Enter. “Conferir” compara o seu resultado com o esperado. Os dados são inventados e nada aqui "
         "mexe no banco do app.")


def _texto(valor):
    if valor is None:
        return "NULL"
    return f"{valor:.2f}" if isinstance(valor, float) else str(valor)


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🗃 Praticar SQL", 980, 700)
    mono = ctk.CTkFont(family="Consolas", size=13)
    atual = {"ex": None, "tabelas": None}
    rascunhos, botoes = {}, {}  # O que foi digitado em cada exercício (para não perder ao trocar) e o botão de cada um

    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.pack(fill="x", padx=16, pady=(12, 4))
    contador = ctk.CTkLabel(topo, text="", font=tema.fonte(14, True))
    contador.pack(side="right")
    ctk.CTkButton(topo, text="Fechar", width=80, command=dialogo.destroy).pack(side="right", padx=(0, 14))
    tema.texto_ajuda(topo, AJUDA, wraplength=640).pack(side="left")

    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(0, weight=1)
    lista = ctk.CTkScrollableFrame(corpo, width=250)
    lista.grid(row=0, column=0, sticky="ns", padx=(0, 12))
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew")

    cabecalho = ctk.CTkFrame(direita, fg_color="transparent")
    cabecalho.pack(fill="x")
    titulo = ctk.CTkLabel(cabecalho, text="", font=tema.fonte(16, True), anchor="w")
    titulo.pack(side="left")
    nivel = tema.criar_badge(cabecalho, "", "selecao")
    nivel.pack(side="left", padx=10)
    ctk.CTkButton(cabecalho, text="📋 Ver tabelas", width=120, command=lambda: ver_tabelas()).pack(side="right")
    enunciado = ctk.CTkLabel(direita, text="", wraplength=620, justify="left", anchor="w", font=tema.fonte(14))
    enunciado.pack(fill="x", pady=(8, 8))
    caixa = ctk.CTkTextbox(direita, height=110, font=mono, wrap="word", undo=True)
    caixa.pack(fill="x")
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x", pady=8)
    mensagem = ctk.CTkLabel(direita, text="", wraplength=620, justify="left", anchor="w")
    mensagem.pack(fill="x")
    quadro, tabela = tema.criar_tabela(direita, {"": 100}, altura=6)
    quadro.pack(fill="both", expand=True, pady=(6, 0))

    def dizer(texto, cor="texto"):
        mensagem.configure(text=texto, text_color=tema.cor_par(cor))

    def limpar_tabela():
        tabela.delete(*tabela.get_children())
        tabela["columns"] = ()

    def mostrar_linhas(resultado):
        limpar_tabela()
        ids = [f"c{i}" for i in range(len(resultado.colunas))]  # Nomes de coluna podem se repetir; o identificador não
        tabela["columns"] = ids
        for i, nome in zip(ids, resultado.colunas):
            tabela.heading(i, text=nome, anchor="w")
            tabela.column(i, width=max(90, 600 // len(ids)), minwidth=60, anchor="w", stretch=True)
        for linha in resultado.linhas[:pratica.LIMITE_LINHAS]:
            tabela.insert("", "end", values=[_texto(v) for v in linha])

    def atualizar_lista():
        for numero, ex in enumerate(pratica.EXERCICIOS, 1):
            botoes[ex.id].configure(text=f"{MARCA[pratica.estado(ex.id)]} {numero}. {ex.titulo}")
        contador.configure(text=f"{pratica.resolvidos()} de {len(pratica.EXERCICIOS)} resolvidos")

    def sql_digitado():
        return caixa.get("1.0", "end").strip()

    def rodar(limite):
        """O resultado da consulta digitada (já mostrado na tabela), ou None depois de explicar o erro."""
        try:
            resultado = pratica.executar(sql_digitado(), limite=limite)
        except pratica.ErroSql as erro:
            limpar_tabela()
            dizer(f"✘ {erro}", "erro")
            return None
        mostrar_linhas(resultado)
        return resultado

    def executar():
        resultado = rodar(pratica.LIMITE_LINHAS)
        if resultado is not None:
            n = len(resultado.linhas)
            dizer(f"Mostrando só as primeiras {n} linhas (a consulta tem mais)." if resultado.truncado
                  else f"{n} linha(s)." if n else "A consulta rodou, mas não devolveu nenhuma linha.", "texto_secundario")
        return resultado

    def atalho_executar(_evento=None):
        executar()
        return "break"  # Sem isso o Ctrl+Enter também quebraria a linha na caixa

    def conferir():
        resultado = rodar(pratica.LIMITE_CONFERIR)
        if resultado is None:
            return False
        certo, texto = pratica.conferir(atual["ex"], resultado)
        if certo:
            pratica.marcar_resolvido(atual["ex"].id)
            atualizar_lista()
        dizer(("✔ " if certo else "✘ ") + texto, "sucesso" if certo else "erro")
        return certo

    def dica():
        dizer("💡 Dica: " + atual["ex"].dica)

    def ver_solucao():
        ex = atual["ex"]
        if not messagebox.askyesno("Ver a solução", "Quer ver a solução? O exercício fica marcado como “visto” e não conta como resolvido.", parent=dialogo):
            return
        pratica.marcar_visto(ex.id)
        atualizar_lista()
        dizer("Solução:\n" + ex.solucao)

    def ver_tabelas():
        janela = atual["tabelas"]
        if janela is not None and janela.winfo_exists():  # Um clique a mais traz a mesma janela para a frente
            janela.lift()
            return janela
        janela = atual["tabelas"] = tema.criar_dialogo(dialogo, "📋 Tabelas do banco de exercícios", 560, 600)
        texto = ctk.CTkTextbox(janela, font=mono, wrap="none")
        texto.pack(fill="both", expand=True, padx=12, pady=12)
        texto.insert("1.0", pratica.texto_das_tabelas())
        texto.configure(state="disabled")
        janela.bind("<Escape>", lambda e: janela.destroy())
        return janela

    def escolher(id_do_exercicio):
        anterior = atual["ex"]
        if anterior is not None:
            rascunhos[anterior.id] = caixa.get("1.0", "end-1c")
            botoes[anterior.id].configure(fg_color="transparent")
        ex = atual["ex"] = pratica.exercicio(id_do_exercicio)
        botoes[ex.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=ex.titulo)
        nivel.configure(text=f"  {ex.nivel}  ", fg_color=tema.cor_par(COR_DO_NIVEL[ex.nivel]))
        enunciado.configure(text=ex.enunciado)
        caixa.delete("1.0", "end")
        caixa.insert("1.0", rascunhos.get(ex.id, ""))
        limpar_tabela()
        dizer("Escreva a consulta acima e aperte Ctrl+Enter.", "texto_secundario")
        caixa.focus_set()

    for nome in pratica.NIVEIS:
        ctk.CTkLabel(lista, text=nome, font=tema.fonte(12, True), text_color=tema.cor_par("texto_secundario"),
                     anchor="w").pack(fill="x", padx=6, pady=(8, 2))
        for ex in (e for e in pratica.EXERCICIOS if e.nivel == nome):
            botoes[ex.id] = ctk.CTkButton(lista, text="", anchor="w", height=30, fg_color="transparent", text_color=tema.cor_par("texto"),
                                          hover_color=tema.cor_par("nav_ativo"), command=lambda i=ex.id: escolher(i))
            botoes[ex.id].pack(fill="x", pady=1)
    for texto, comando in (("▶ Executar (Ctrl+Enter)", executar), ("✔ Conferir", conferir), ("💡 Dica", dica), ("👁 Ver solução", ver_solucao)):
        ctk.CTkButton(barra, text=texto, width=150 if "Executar" in texto else 110, command=comando).pack(side="left", padx=(0, 8))
    caixa.bind("<Control-Return>", atalho_executar)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    atualizar_lista()
    escolher(next((e.id for e in pratica.EXERCICIOS if pratica.estado(e.id) != "resolvido"), pratica.EXERCICIOS[0].id))  # Continua de onde parou
    return {"dialogo": dialogo, "botoes": botoes, "escolher": escolher, "caixa": caixa, "executar": executar, "atalho_executar": atalho_executar,
            "conferir": conferir, "dica": dica, "ver_solucao": ver_solucao, "ver_tabelas": ver_tabelas, "mensagem": mensagem, "tabela": tabela,
            "contador": contador, "titulo": titulo, "enunciado": enunciado, "nivel": nivel}
