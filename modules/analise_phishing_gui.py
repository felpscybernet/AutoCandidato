"""Janela do Analisar e-mail suspeito: você cola o e-mail inteiro (com o cabeçalho) à esquerda e aperta Analisar; à direita aparecem o parecer, os sinais achados
(cada um com a gravidade escrita e a linha do e-mail que o causou), o caminho do e-mail, os links desarmados, o que fazer agora, um relatório para o time de
segurança e uma resposta de entrevista, com botões para copiar. Há seis e-mails de exemplo inventados, com gabarito. A leitura é do módulo analise_phishing: tudo
local, nenhum link é aberto e nada do que você cola vai para o banco nem para arquivo."""
import tkinter

import customtkinter as ctk

import modules.analise_phishing as phishing
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 340  # Da coluna da esquerda
LARGURA_DO_RESULTADO = 470  # Para quebrar as linhas do que aparece à direita (cabe ao lado da coluna da esquerda e da barra de rolagem)
VER_EXEMPLO = "▾ Ver um exemplo"
LARANJA = ("#C2410C", "#FB923C")
AMARELO = ("#A16207", "#FACC15")
COR_DA_GRAVIDADE = {phishing.FORTE: tema.cor_par("erro"), phishing.MEDIA: LARANJA, phishing.FRACA: AMARELO, phishing.NOTA: tema.cor_par("texto_secundario")}
COR_DO_PARECER = {phishing.GOLPE: tema.cor_par("erro"), phishing.DESCONFIE: LARANJA, phishing.POUCOS: tema.cor_par("texto")}  # Nunca verde: nada aqui prova que é seguro
ICONE_DO_PARECER = {phishing.GOLPE: "🚨", phishing.DESCONFIE: "⚠", phishing.POUCOS: "🔎"}
TITULO_DA_GRAVIDADE = {phishing.FORTE: "Sinais fortes", phishing.MEDIA: "Sinais médios", phishing.FRACA: "Sinais fracos", phishing.NOTA: "Notas"}
AJUDA_VAZIA = ("Cole o e-mail à esquerda e aperte Analisar (ou escolha um exemplo). Aqui aparecem o parecer, cada sinal achado com a gravidade e a linha do e-mail que o "
               "causou, o caminho do e-mail, os links desarmados, o que fazer agora e um relatório para o time de segurança.")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _copiar(dialogo, texto, aviso, vazio):
    """Leva o texto para a área de transferência e avisa; sem nada para copiar, diz o que fazer."""
    if not texto:
        _dizer(aviso, vazio)
        return False
    dialogo.clipboard_clear()
    dialogo.clipboard_append(texto)
    _dizer(aviso, "✔ Copiado", "sucesso")
    return True


def _rotulo(pai, texto, cor="texto", tamanho=12, negrito=False, topo=0, base=0, largura=LARGURA_DO_RESULTADO):
    rotulo = ctk.CTkLabel(pai, text=texto, anchor="w", justify="left", wraplength=largura, text_color=tema.cor_par(cor), font=tema.fonte(tamanho, negrito))
    rotulo.pack(fill="x", pady=(topo, base))
    return rotulo


def _secao(pai, texto):
    titulo = tema.titulo_secao(pai, texto)
    titulo.pack(fill="x", pady=(14, 2))
    return titulo


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🎣 Analisar e-mail suspeito", 940, 700)
    estado = {"resultado": None}  # O resultado que está na tela. Só na memória, nunca em arquivo
    partes = {}  # Os pedaços do resultado que estão na tela (refeitos a cada análise): é por aqui que os testes e os botões os acham
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(10, 4))

    # --- Esquerda: o e-mail, os botões e como pegar o original ---
    esquerda = ctk.CTkFrame(corpo, fg_color="transparent")
    esquerda.pack(side="left", fill="y")
    tema.texto_ajuda(esquerda, "Cole o e-mail inteiro, com o cabeçalho. Tudo é lido aqui no seu computador, sem internet e sem IA: nenhum link é aberto e o que você cola "
                               "não é guardado.", wraplength=LARGURA_DO_TEXTO).pack(fill="x", pady=(0, 4))
    ctk.CTkLabel(esquerda, text="E-mail suspeito (com o cabeçalho)", anchor="w").pack(fill="x")
    caixa = ctk.CTkTextbox(esquerda, width=LARGURA_DO_TEXTO, height=130, wrap="word")  # Pede pouco e cresce com a janela (fill + expand)
    caixa.pack(fill="both", expand=True, pady=(0, 4))
    linha = ctk.CTkFrame(esquerda, fg_color="transparent")
    linha.pack(fill="x")
    botao_colar = ctk.CTkButton(linha, text="📋 Colar", width=110, command=lambda: colar())
    botao_colar.pack(side="left")
    botao_limpar = ctk.CTkButton(linha, text="🗑 Limpar", width=110, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=lambda: limpar())
    botao_limpar.pack(side="left", padx=8)
    menu_exemplos = ctk.CTkOptionMenu(esquerda, values=[VER_EXEMPLO] + [e.titulo for e in phishing.EXEMPLOS], command=lambda titulo: ver_exemplo_do_menu(titulo))
    menu_exemplos.set(VER_EXEMPLO)
    menu_exemplos.pack(fill="x", pady=(8, 0))
    tema.texto_ajuda(esquerda, phishing.INSTRUCOES_DO_ORIGINAL, wraplength=LARGURA_DO_TEXTO).pack(fill="x", pady=(6, 6))
    botao_analisar = ctk.CTkButton(esquerda, text="🎣 Analisar", height=38, font=tema.fonte(14, True), command=lambda: analisar())
    botao_analisar.pack(fill="x")
    mensagem = ctk.CTkLabel(esquerda, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    mensagem.pack(fill="x", pady=(6, 0))
    status = ctk.CTkLabel(esquerda, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    status.pack(fill="x")

    # --- Direita: o resultado ---
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.pack(side="left", fill="both", expand=True, padx=(12, 0))
    aviso_copia = ctk.CTkLabel(direita, text="", anchor="w")
    aviso_copia.pack(fill="x")
    painel = ctk.CTkScrollableFrame(direita)
    painel.pack(fill="both", expand=True)

    def relatorio_na_tela():
        caixa_do_relatorio = partes.get("relatorio")
        return caixa_do_relatorio.get("1.0", "end").strip() if caixa_do_relatorio else ""  # O que está na caixa, já com o que a pessoa preencheu

    def copiar_link(indice):
        r = estado["resultado"]
        return _copiar(dialogo, r.links[indice].desarmado if r and indice < len(r.links) else "", aviso_copia, "Analise um e-mail primeiro.")

    def copiar_links():
        r = estado["resultado"]
        return _copiar(dialogo, "\n".join(link.desarmado for link in r.links) if r else "", aviso_copia, "Não há links para copiar.")

    def copiar_relatorio():
        return _copiar(dialogo, relatorio_na_tela(), aviso_copia, "Analise um e-mail primeiro.")

    def copiar_resposta():
        return _copiar(dialogo, phishing.RESPOSTA_DE_ENTREVISTA, aviso_copia, "")

    def desenhar(r, texto=""):
        """Refaz o painel da direita com o resultado `r` (ou com a ajuda, se `r` for None)."""
        for filho in painel.winfo_children():
            filho.destroy()
        partes.clear()
        if r is None:
            _rotulo(painel, AJUDA_VAZIA, "texto_secundario", 12)
            _rotulo(painel, phishing.AVISO_PISTA, "texto_secundario", 11, topo=8)
            return
        partes["parecer"] = _rotulo(painel, f"{ICONE_DO_PARECER[r.veredito]} {r.parecer}", tamanho=17, negrito=True, base=2)
        partes["parecer"].configure(text_color=COR_DO_PARECER[r.veredito])
        partes["conta"] = _rotulo(painel, f"Sinais achados: {phishing.conta(r)}", tamanho=13, negrito=True)
        partes["pista"] = _rotulo(painel, phishing.AVISO_PISTA, "texto_secundario", 11, base=4)
        exemplo = phishing.exemplo_do_texto(texto)
        if exemplo:  # O gabarito só aparece nos exemplos inventados do app, nunca num e-mail seu
            partes["gabarito"] = _rotulo(painel, "🎓 " + phishing.texto_do_gabarito(exemplo, r), "texto_secundario", 12, base=4)
        if r.tem_cabecalho and r.remetente.endereco:
            dados = [f"De: {r.remetente.nome} <{r.remetente.endereco}>" if r.remetente.nome else f"De: {r.remetente.endereco}"]
            dados += [f"{nome}: {valor}" for nome, valor in (("Responder para", r.remetente.reply_to), ("Return-Path", r.remetente.return_path), ("Assunto", r.assunto), ("Data", r.data)) if valor]
            partes["remetente"] = _rotulo(painel, "\n".join(dados), "texto_secundario", 11, base=2)

        partes["achados"], partes["badges"] = [], []
        for gravidade in (phishing.FORTE, phishing.MEDIA, phishing.FRACA, phishing.NOTA):
            do_grupo = [a for a in r.achados if a.gravidade == gravidade]
            if not do_grupo:
                continue
            _secao(painel, f"{TITULO_DA_GRAVIDADE[gravidade]} ({len(do_grupo)})" if gravidade != phishing.NOTA else TITULO_DA_GRAVIDADE[gravidade])
            for achado in do_grupo:
                quadro = ctk.CTkFrame(painel, corner_radius=8, border_width=1, border_color=tema.cor_par("borda"))
                quadro.pack(fill="x", pady=3)
                topo = ctk.CTkFrame(quadro, fg_color="transparent")
                topo.pack(fill="x", padx=8, pady=(6, 0))
                selo = ctk.CTkLabel(topo, text=f" {phishing.rotulo(achado)} ", fg_color=COR_DA_GRAVIDADE[gravidade], text_color=tema.TEXTO_SOBRE_COR, corner_radius=8,
                                    font=tema.fonte(11, True))
                selo.pack(side="left")
                ctk.CTkLabel(topo, text=f"{phishing.GRUPOS[achado.grupo]}: {achado.titulo}", anchor="w", justify="left", font=tema.fonte(12, True),
                             wraplength=LARGURA_DO_RESULTADO - 110).pack(side="left", padx=(8, 0))
                _rotulo(quadro, achado.motivo, tamanho=12, largura=LARGURA_DO_RESULTADO - 20).pack_configure(padx=10, pady=(2, 0))
                if achado.linha:
                    _rotulo(quadro, f"No e-mail: “{achado.linha}”", "texto_secundario", 11, largura=LARGURA_DO_RESULTADO - 20).pack_configure(padx=10, pady=(2, 0))
                ctk.CTkLabel(quadro, text="", height=4).pack()
                partes["achados"].append(quadro)
                partes["badges"].append(selo)
        if not [a for a in r.achados if a.gravidade != phishing.NOTA]:
            _rotulo(painel, "Não achei nenhum sinal de golpe. Isso não prova que o e-mail é seguro: confirme por outro canal se ele pedir algo.", "texto_secundario", 12, topo=8)

        if r.tem_cabecalho:
            _secao(painel, "Caminho do e-mail")
            _rotulo(painel, phishing.frase_do_ip(r), "texto_secundario", 12)
            _rotulo(painel, f"Autenticação: {phishing.texto_da_autenticacao(r)}", "texto_secundario", 12, topo=2)
            if r.saltos:
                saltos = "\n".join(f"{n}. de {de} → por {por} · IP {ip} · {data}" for n, de, por, ip, data in phishing.linhas_do_caminho(r))
                partes["caminho"] = _rotulo(painel, saltos, "texto", 11, topo=4)

        _secao(painel, "Links (desarmados)")
        _rotulo(painel, phishing.AVISO_SEM_REDE, "texto_secundario", 11, base=4)
        partes["botoes_links"] = []
        for i, link in enumerate(r.links):
            linha_do_link = ctk.CTkFrame(painel, fg_color="transparent")
            linha_do_link.pack(fill="x", pady=1)
            botao = ctk.CTkButton(linha_do_link, text="Copiar", width=64, height=24, command=lambda indice=i: copiar_link(indice))
            botao.pack(side="right")
            texto_do_link = link.desarmado + (f"\n(o texto do link mostra {link.mostrado})" if link.mostrado else "")
            ctk.CTkLabel(linha_do_link, text=texto_do_link, anchor="w", justify="left", wraplength=LARGURA_DO_RESULTADO - 90, font=tema.fonte(11)).pack(side="left", fill="x")
            partes["botoes_links"].append(botao)
        if r.links:
            partes["botao_copiar_links"] = ctk.CTkButton(painel, text="📋 Copiar todos os links", width=190, command=copiar_links)
            partes["botao_copiar_links"].pack(anchor="w", pady=(6, 0))
        else:
            _rotulo(painel, "Não achei nenhum link no texto.", "texto_secundario", 12)
        if r.anexos:
            _secao(painel, "Anexos")
            partes["anexos"] = _rotulo(painel, "\n".join(f"• {nome}" for nome in r.anexos), "texto", 12)

        _secao(painel, "O que fazer agora")
        partes["caixinhas"] = []
        for item in phishing.O_QUE_FAZER:
            linha_do_item = ctk.CTkFrame(painel, fg_color="transparent")
            linha_do_item.pack(fill="x", pady=2)
            caixinha = ctk.CTkCheckBox(linha_do_item, text="", width=26, checkbox_width=20, checkbox_height=20)
            caixinha.pack(side="left", anchor="n")
            rotulo_do_item = ctk.CTkLabel(linha_do_item, text=item, anchor="w", justify="left", wraplength=LARGURA_DO_RESULTADO - 40)
            rotulo_do_item.pack(side="left", fill="x")
            rotulo_do_item.bind("<Button-1>", lambda _evento, c=caixinha: c.toggle())  # Clicar no texto marca a caixinha (o CTkCheckBox não quebra linha)
            partes["caixinhas"].append(caixinha)

        _secao(painel, "Relatório para o time de segurança")
        _rotulo(painel, "Preencha o que está entre [colchetes] e copie para o chamado ou para o e-mail da segurança.", "texto_secundario", 11, base=4)
        partes["relatorio"] = ctk.CTkTextbox(painel, height=230, wrap="word")
        partes["relatorio"].pack(fill="x")
        partes["relatorio"].insert("1.0", phishing.texto_do_relatorio(r))
        partes["botao_copiar_relatorio"] = ctk.CTkButton(painel, text="📋 Copiar o relatório", width=190, command=copiar_relatorio)
        partes["botao_copiar_relatorio"].pack(anchor="w", pady=(6, 0))

        _secao(painel, "Se perguntarem numa entrevista: “o que você faz ao receber um phishing?”")
        partes["resposta"] = _rotulo(painel, phishing.RESPOSTA_DE_ENTREVISTA, "texto", 12)
        partes["botao_copiar_resposta"] = ctk.CTkButton(painel, text="📋 Copiar a resposta", width=190, command=copiar_resposta)
        partes["botao_copiar_resposta"].pack(anchor="w", pady=(6, 10))

    def analisar():
        aviso_copia.configure(text="")
        texto = caixa.get("1.0", "end")
        try:
            r = phishing.analisar(texto)
        except phishing.ErroPhishing as erro:
            estado["resultado"] = None  # Nada de resultado velho ao lado de um texto novo com erro
            desenhar(None)
            _dizer(status, "")
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        estado["resultado"] = r
        desenhar(r, texto)
        if getattr(painel, "_parent_canvas", None):  # Volta ao topo do resultado novo (atributo interno do CustomTkinter: sem ele só não rola)
            painel._parent_canvas.yview_moveto(0)
        _dizer(mensagem, "")
        if r.total > r.lidas:
            _dizer(status, f"Li só as primeiras {r.lidas} de {r.total} letras: o resto ficou de fora.", "aviso")
        else:
            _dizer(status, f"Li as {r.lidas} letras do e-mail.")
        return r

    def ver_exemplo(indice):
        """Põe o e-mail de exemplo na caixa e já analisa: é aí que o gabarito aparece."""
        caixa.delete("1.0", "end")
        caixa.insert("1.0", phishing.EXEMPLOS[indice].texto)
        return analisar()

    def ver_exemplo_do_menu(titulo):
        menu_exemplos.set(VER_EXEMPLO)  # Volta para o aviso: o mesmo exemplo pode ser escolhido de novo
        indice = next((i for i, e in enumerate(phishing.EXEMPLOS) if e.titulo == titulo), None)
        return ver_exemplo(indice) if indice is not None else None

    def colar():
        try:
            texto = dialogo.clipboard_get()
        except tkinter.TclError:  # Área de transferência vazia ou com uma imagem
            texto = ""
        if not texto.strip():
            _dizer(mensagem, "A área de transferência está vazia ou não tem texto. Copie o e-mail e tente de novo.", "aviso")
            return False
        caixa.delete("1.0", "end")
        caixa.insert("1.0", texto)
        _dizer(mensagem, "")
        return True

    def limpar():
        caixa.delete("1.0", "end")
        estado["resultado"] = None
        desenhar(None)
        for rotulo in (mensagem, status, aviso_copia):
            rotulo.configure(text="")
        caixa.focus_set()

    def analisar_com_atalho(_evento=None):
        analisar()
        return "break"  # Sem isso o Ctrl+Enter ainda quebraria a linha no texto do e-mail

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)
    caixa.bind("<Control-Return>", analisar_com_atalho)
    desenhar(None)
    caixa.focus_set()
    return {"dialogo": dialogo, "texto": caixa, "painel": painel, "partes": partes, "mensagem": mensagem, "status": status, "aviso_copia": aviso_copia,
            "botao_analisar": botao_analisar, "analisar": analisar, "botao_colar": botao_colar, "colar": colar, "botao_limpar": botao_limpar, "limpar": limpar,
            "menu_exemplos": menu_exemplos, "ver_exemplo": ver_exemplo, "ver_exemplo_do_menu": ver_exemplo_do_menu, "copiar_link": copiar_link, "copiar_links": copiar_links,
            "copiar_relatorio": copiar_relatorio, "copiar_resposta": copiar_resposta, "atalho": analisar_com_atalho, "fechar": fechar, "botao_fechar": botao_fechar,
            "estado": estado, "esquerda": esquerda}
