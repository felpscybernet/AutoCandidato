"""Janela do Decifrador de vaga de TI: você cola o texto do anúncio (e, se quiser, o seu currículo) à esquerda e aperta Decifrar; à direita aparecem o nível
e a experiência pedida, as siglas explicadas, o que é obrigatório e desejável, contrato e salário, os sinais de alerta e as perguntas para o recrutador, com
botões para copiar tudo ou só as perguntas. A leitura é do módulo decifrador_vaga. Nada do que você cola vai para o banco nem para arquivo."""
import tkinter

import customtkinter as ctk

import modules.decifrador_vaga as decifrador
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 360  # Da coluna da esquerda
ICONES = {decifrador.GRAVE: "grave", decifrador.ATENCAO: "atencao", decifrador.DUVIDA: "duvida", "✔": "ok"}  # Cada alerta abre com o ícone: ele escolhe a cor


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _desenhar(caixa, secoes):
    """Troca o conteúdo da caixa (que o usuário só lê) pelas seções do resultado; a primeira linha de cada bloco ganha a cor do ícone dela."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    for _id, titulo, blocos in secoes:
        caixa.insert("end", titulo + "\n", "secao")
        for bloco in blocos:
            primeira, _, resto = bloco.partition("\n")
            marca = ICONES.get(primeira[:1])
            caixa.insert("end", primeira + "\n", *((marca,) if marca else ()))
            if resto:
                caixa.insert("end", resto + "\n")
            caixa.insert("end", "\n")
    caixa.configure(state="disabled")
    caixa.yview_moveto(0)


def _copiar(dialogo, texto, aviso, vazio):
    """Leva o texto para a área de transferência e avisa; sem nada para copiar, diz o que fazer."""
    if not texto:
        _dizer(aviso, vazio)
        return False
    dialogo.clipboard_clear()
    dialogo.clipboard_append(texto)
    _dizer(aviso, "✔ Copiado", "sucesso")
    return True


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🕵 Decifrar vaga de TI", 940, 700)
    estado = {"resultado": None}  # O resultado que está na tela: é o que os botões de copiar levam. Só na memória, nunca em arquivo
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(10, 4))

    # --- Esquerda: o anúncio, o currículo e o botão de decifrar ---
    esquerda = ctk.CTkFrame(corpo, fg_color="transparent")
    esquerda.pack(side="left", fill="y")
    tema.texto_ajuda(esquerda, f"Cole o texto do anúncio (o app lê até {decifrador.MAX_TEXTO} letras). Tudo é feito aqui no seu computador, sem internet e sem IA, "
                               "e o que você cola não é guardado.", wraplength=LARGURA_DO_TEXTO).pack(fill="x", pady=(0, 4))
    ctk.CTkLabel(esquerda, text="Texto do anúncio", anchor="w").pack(fill="x")
    anuncio = ctk.CTkTextbox(esquerda, width=LARGURA_DO_TEXTO, height=150, wrap="word")  # Pede pouco e cresce com a janela (fill + expand)
    anuncio.pack(fill="both", expand=True, pady=(0, 4))
    linha = ctk.CTkFrame(esquerda, fg_color="transparent")
    linha.pack(fill="x")
    botao_colar = ctk.CTkButton(linha, text="📋 Colar", width=110, command=lambda: colar())
    botao_colar.pack(side="left")
    botao_limpar = ctk.CTkButton(linha, text="🗑 Limpar", width=110, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"), command=lambda: limpar())
    botao_limpar.pack(side="left", padx=8)
    ctk.CTkLabel(esquerda, text="Seu currículo (opcional): o app só compara palavras com o anúncio", anchor="w", wraplength=LARGURA_DO_TEXTO,
                 justify="left").pack(fill="x", pady=(8, 0))
    curriculo = ctk.CTkTextbox(esquerda, width=LARGURA_DO_TEXTO, height=70, wrap="word")
    curriculo.pack(fill="x", pady=(0, 6))
    botao_decifrar = ctk.CTkButton(esquerda, text="🕵 Decifrar", height=38, font=tema.fonte(14, True), command=lambda: decifrar())
    botao_decifrar.pack(fill="x")
    mensagem = ctk.CTkLabel(esquerda, text="", wraplength=LARGURA_DO_TEXTO, justify="left", anchor="w")
    mensagem.pack(fill="x", pady=(6, 0))

    # --- Direita: o resultado ---
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.pack(side="left", fill="both", expand=True, padx=(12, 0))
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x")
    botao_copiar = ctk.CTkButton(barra, text="📋 Copiar tudo", width=130, command=lambda: copiar())
    botao_copiar.pack(side="left")
    botao_copiar_perguntas = ctk.CTkButton(barra, text="📋 Copiar as perguntas", width=170, command=lambda: copiar_perguntas())
    botao_copiar_perguntas.pack(side="left", padx=8)
    aviso_copia = ctk.CTkLabel(barra, text="", anchor="w")
    aviso_copia.pack(side="left")
    status = ctk.CTkLabel(direita, text="", anchor="w")
    status.pack(fill="x", pady=(4, 2))
    resultado = ctk.CTkTextbox(direita, wrap="word", height=300)
    resultado.pack(fill="both", expand=True)
    resultado.tag_config("secao", underline=True)  # O CTkTextbox não deixa trocar a fonte de uma marca: sublinhado e cor resolvem
    for marca, cor in (("grave", "erro"), ("atencao", "aviso"), ("duvida", "texto_secundario"), ("ok", "sucesso")):
        resultado.tag_config(marca, foreground=tema.cor(cor))
    _desenhar(resultado, [])

    def decifrar():
        aviso_copia.configure(text="")
        try:
            r = decifrador.decifrar(anuncio.get("1.0", "end"), curriculo.get("1.0", "end"))
        except decifrador.ErroDecifrador as erro:
            estado["resultado"] = None  # Nada de resultado velho ao lado de um texto novo com erro
            _desenhar(resultado, [])
            _dizer(status, "")
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        estado["resultado"] = r
        _desenhar(resultado, decifrador.secoes(r))
        _dizer(mensagem, "")
        if r.total > r.lidas:
            _dizer(status, f"Li só as primeiras {r.lidas} de {r.total} letras: o resto ficou de fora.", "aviso")
        else:
            _dizer(status, f"Li as {r.lidas} letras do anúncio.")
        return r

    def colar():
        try:
            texto = dialogo.clipboard_get()
        except tkinter.TclError:  # Área de transferência vazia ou com uma imagem
            texto = ""
        if not texto.strip():
            _dizer(mensagem, "A área de transferência está vazia ou não tem texto. Copie o anúncio e tente de novo.", "aviso")
            return False
        anuncio.delete("1.0", "end")
        anuncio.insert("1.0", texto)
        _dizer(mensagem, "")
        return True

    def limpar():
        anuncio.delete("1.0", "end")
        curriculo.delete("1.0", "end")
        estado["resultado"] = None
        _desenhar(resultado, [])
        for rotulo in (mensagem, status, aviso_copia):
            rotulo.configure(text="")
        anuncio.focus_set()

    def copiar():
        r = estado["resultado"]
        return _copiar(dialogo, decifrador.texto_do_resultado(r) if r else "", aviso_copia, "Decifre uma vaga primeiro.")

    def copiar_perguntas():
        r = estado["resultado"]
        return _copiar(dialogo, decifrador.texto_das_perguntas(r) if r else "", aviso_copia, "Decifre uma vaga primeiro.")

    def decifrar_com_atalho(_evento=None):
        decifrar()
        return "break"  # Sem isso o Ctrl+Enter ainda quebraria a linha no texto do anúncio

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", fechar)
    anuncio.bind("<Control-Return>", decifrar_com_atalho)
    anuncio.focus_set()
    return {"dialogo": dialogo, "anuncio": anuncio, "curriculo": curriculo, "resultado": resultado, "mensagem": mensagem, "status": status, "aviso_copia": aviso_copia,
            "botao_decifrar": botao_decifrar, "decifrar": decifrar, "botao_colar": botao_colar, "colar": colar, "botao_limpar": botao_limpar, "limpar": limpar,
            "botao_copiar": botao_copiar, "copiar": copiar, "botao_copiar_perguntas": botao_copiar_perguntas, "copiar_perguntas": copiar_perguntas,
            "atalho": decifrar_com_atalho, "fechar": fechar, "botao_fechar": botao_fechar, "estado": estado, "esquerda": esquerda}
