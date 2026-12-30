"""Janela "Aviso por palavra-chave": à esquerda as suas regras (cada uma com o botão de tirar) e o campo para pôr regras novas; à direita o teste "avisaria?"
(cole o texto de um anúncio e veja quais regras casam) e, embaixo, os últimos avisos. As regras e a conferência estão em alertas_palavras; quem avisa o celular é o
PC, quando lê os sites, as newsletters, as agências e os alertas do LinkedIn. O app só avisa: nunca se inscreve por você."""
import customtkinter as ctk

import modules.alertas_palavras as ap
import modules.ui_tema as tema

LARGURA_DA_ESQUERDA = 360
LARGURA_DO_TEXTO = 520
AJUDA = ("Escreva ferramentas, cargos ou cidades. Uma regra por linha ou por vírgula; “suporte + brasília” exige as duas palavras na mesma vaga. A palavra vale inteira: "
         "“sql” não pega “mysql” (escreva as duas). Maiúsculas e acentos não importam.")
LIMITE = (f"Vale para as vagas lidas nos sites, nas newsletters, nas agências e nos alertas do LinkedIn, no máximo {ap.MAX_AVISOS_POR_DIA} avisos por dia (o resto fica só "
          "na lista abaixo). O aviso sai pelos canais da aba Avisos (e-mail ou Telegram); com eles desligados, a vaga só aparece aqui.")
COLUNAS = {"Quando": 90, "Vaga": 250, "Casou com": 150, "Avisou": 60}


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _escrever(caixa, texto):
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🔔 Aviso por palavra-chave", 940, 700)
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)
    linhas_das_regras = {}  # regra -> botão de tirar (para os testes)

    # --- Esquerda: as regras e o campo para pôr novas ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_ESQUERDA)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    esquerda.pack_propagate(False)
    resumo = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w", justify="left", wraplength=LARGURA_DA_ESQUERDA - 20)
    resumo.pack(fill="x", padx=6, pady=(0, 2))
    tema.texto_ajuda(esquerda, AJUDA, LARGURA_DA_ESQUERDA - 20).pack(fill="x", padx=6, pady=(0, 6))
    lista = ctk.CTkScrollableFrame(esquerda, height=250)
    lista.pack(fill="x")
    tema.titulo_secao(esquerda, "Regras novas").pack(fill="x", padx=6, pady=(8, 2))
    caixa_nova = ctk.CTkTextbox(esquerda, height=70, wrap="word", font=tema.fonte(12))
    caixa_nova.pack(fill="x")
    barra = ctk.CTkFrame(esquerda, fg_color="transparent")
    barra.pack(fill="x", pady=(6, 0))
    botao_adicionar = ctk.CTkButton(barra, text="➕ Pôr na lista", width=130, height=34, font=tema.fonte(14, True), command=lambda: adicionar())
    botao_adicionar.pack(side="left")
    mensagem = ctk.CTkLabel(esquerda, text="", anchor="w", justify="left", wraplength=LARGURA_DA_ESQUERDA - 20)
    mensagem.pack(fill="x", padx=6, pady=(6, 0))

    # --- Direita: o teste e os últimos avisos ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    tema.titulo_secao(direita, "Será que avisaria?").pack(fill="x", padx=6)
    tema.texto_ajuda(direita, "Cole o texto de um anúncio (nada é guardado) e veja quais regras casam.", LARGURA_DO_TEXTO).pack(fill="x", padx=6, pady=(0, 2))
    caixa_anuncio = ctk.CTkTextbox(direita, height=140, wrap="word", font=tema.fonte(12))
    caixa_anuncio.pack(fill="x", padx=2)
    barra_teste = ctk.CTkFrame(direita, fg_color="transparent")
    barra_teste.pack(fill="x", pady=(6, 0))
    botao_testar = ctk.CTkButton(barra_teste, text="🔍 Ver se avisaria", width=160, height=34, command=lambda: testar())
    botao_testar.pack(side="left")
    resultado_teste = ctk.CTkLabel(direita, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    resultado_teste.pack(fill="x", padx=6, pady=(6, 0))
    tema.titulo_secao(direita, "Últimos avisos").pack(fill="x", padx=6, pady=(10, 2))
    quadro, tabela = tema.criar_tabela(direita, COLUNAS, altura=9)
    quadro.pack(fill="both", expand=True, padx=2)
    tema.texto_ajuda(direita, LIMITE, LARGURA_DO_TEXTO).pack(fill="x", padx=6, pady=(6, 0))

    # --- Rodapé ---
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 10))

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(side="right")

    def atualizar():
        for filho in lista.winfo_children():
            filho.destroy()
        linhas_das_regras.clear()
        regras = ap.regras()
        if not regras:
            ctk.CTkLabel(lista, text="Nenhuma regra ainda. Escreva a primeira ao lado.", anchor="w", text_color=tema.cor_par("texto_secundario")).pack(fill="x", padx=4, pady=4)
        for regra in regras:
            linha = ctk.CTkFrame(lista, fg_color="transparent")
            linha.pack(fill="x", pady=1)
            ctk.CTkLabel(linha, text=regra, anchor="w", justify="left", wraplength=LARGURA_DA_ESQUERDA - 120).pack(side="left", fill="x", expand=True, padx=(4, 2))
            botao = ctk.CTkButton(linha, text="🗑 Tirar", width=72, height=26, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                  command=lambda r=regra: tirar(r))
            botao.pack(side="right", padx=2)
            linhas_das_regras[regra] = botao
        resumo.configure(text=f"{ap.resumo()} (máximo {ap.MAX_REGRAS})")
        tabela.delete(*tabela.get_children())
        for h in ap.historico():
            tabela.insert("", "end", values=(ap.quando_na_tela(h) or "—", f"{h.get('cargo') or 'Vaga'}" + (f" — {h['empresa']}" if h.get("empresa") else ""),
                                             ", ".join(h.get("palavras") or []), "sim" if h.get("avisada") else "não"))

    def adicionar():
        """Põe na lista o que está escrito (some do campo só se alguma regra entrou). Devolve quantas entraram."""
        entraram, frase = ap.adicionar(caixa_nova.get("1.0", "end"))
        _dizer(mensagem, frase, "sucesso" if entraram else "aviso")
        if entraram:
            caixa_nova.delete("1.0", "end")
        atualizar()
        return entraram

    def tirar(regra):
        _dizer(mensagem, f"✔ “{regra[:60]}” saiu da lista." if ap.remover(regra) else "Essa regra já não estava na lista.", "texto_secundario")
        atualizar()

    def testar():
        """Diz quais regras casam com o anúncio colado. Devolve a lista (vazia se nenhuma ou se não há o que conferir)."""
        anuncio = caixa_anuncio.get("1.0", "end").strip()
        if not ap.regras():
            _dizer(resultado_teste, "Ponha uma regra na lista primeiro: sem regras nada avisa.", "aviso")
            return []
        if not anuncio:
            _dizer(resultado_teste, "Cole o texto de um anúncio no campo acima.", "aviso")
            return []
        quais = ap.regras_que_casam(anuncio)
        _dizer(resultado_teste, f"✔ Avisaria: casou com {', '.join(quais)}." if quais else "✘ Não avisaria: nenhuma regra apareceu nesse texto.", "sucesso" if quais else "erro")
        return quais

    dialogo.bind("<Escape>", fechar)
    atualizar()
    caixa_nova.focus_set()
    return {"dialogo": dialogo, "resumo": resumo, "lista": lista, "linhas_das_regras": linhas_das_regras, "caixa_nova": caixa_nova, "botao_adicionar": botao_adicionar,
            "adicionar": adicionar, "tirar": tirar, "mensagem": mensagem, "caixa_anuncio": caixa_anuncio, "botao_testar": botao_testar, "testar": testar,
            "resultado_teste": resultado_teste, "tabela": tabela, "atualizar": atualizar, "fechar": fechar, "botao_fechar": botao_fechar}
