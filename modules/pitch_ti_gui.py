"""Janela do Ensaio do pitch de 1 minuto: as 4 respostas à esquerda; à direita o texto montado (dá para mexer nele), a nota, as conferências e os
botões Montar, Copiar e Ensaiar. O Ensaiar abre a janela do relógio, com a contagem regressiva de 60 segundos em letras grandes e o texto para ler.
A lógica está em pitch_ti. No banco do app ficam só as 4 respostas e os últimos tempos do ensaio, com o melhor."""
import time

import customtkinter as ctk

from .utils import print_log
import modules.pitch_ti as pitch
import modules.ui_tema as tema

TITULO = "🎙 Ensaio do pitch de 1 minuto"
LARGURA_DA_ESQUERDA = 360  # Da coluna das respostas
LARGURA_DO_TEXTO = 490  # Da coluna da direita (a janela tem 940 de largura)
ALTURAS = {"quem": 56, "sabe": 56, "conquista": 84, "busco": 84}  # Altura da caixa de cada resposta
COR_DO_ESTADO = {"ok": "sucesso", "aviso": "aviso", "erro": "erro"}
COR_DO_RELOGIO = {"ok": "texto", "aviso": "aviso", "erro": "erro"}
RELOGIO = time.monotonic  # De onde vem o tempo do ensaio; os testes põem no lugar um relógio que anda quando eles mandam
AJUDA = (f"Escreva as 4 respostas à esquerda, em frases curtas, e aperte Montar: o app liga tudo com frases fixas e usa só o que você escreveu, sem inventar "
         f"nada (onde faltar resposta aparece {pitch.PREENCHA}). Para dar 1 minuto, o texto tem de 110 a 150 palavras: umas 30 em cada resposta. As respostas "
         "ficam guardadas só neste computador. Se você mudar o texto montado, copie antes de fechar: ele não é guardado.")
AJUDA_DO_ENSAIO = ("Aperte Começar, leia o texto em voz alta e aperte Parar quando terminar. O relógio conta 60 segundos para trás; se passar do tempo, "
                   "ele continua, com um sinal de menos, para você ver quanto passou.")


def _escrever(caixa, texto):
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _janela_do_ensaio(dialogo, texto, depois):
    """A janela do relógio. `depois` é chamada quando um tempo é guardado, para a janela principal atualizar a linha dos ensaios."""
    janela = tema.criar_dialogo(dialogo, "🎙 Ensaiando o pitch", 780, 640)
    estado = {"inicio": None, "tarefa": None}
    contagem = ctk.CTkLabel(janela, text=pitch.mmss(pitch.LIMITE_ENSAIO), font=ctk.CTkFont(size=96, weight="bold"))
    contagem.pack(pady=(10, 0))
    resultado = ctk.CTkLabel(janela, text=AJUDA_DO_ENSAIO, font=tema.fonte(14), wraplength=720, justify="center")
    resultado.pack(fill="x", padx=16, pady=(0, 6))
    botao = ctk.CTkButton(janela, text="▶ Começar", width=220, height=44, font=tema.fonte(16, True), command=lambda: alternar())
    botao.pack(pady=(0, 8))
    leitura = ctk.CTkTextbox(janela, wrap="word", font=tema.fonte(20))
    leitura.pack(fill="both", expand=True, padx=16, pady=(0, 12))
    _escrever(leitura, texto)

    def cancelar():
        if estado["tarefa"] is not None:
            try:
                janela.after_cancel(estado["tarefa"])
            except Exception:  # A janela já foi fechada: não tem mais o que cancelar
                pass
            estado["tarefa"] = None

    def agendar():
        cancelar()
        estado["tarefa"] = janela.after(1000, tique)

    def tique():
        estado["tarefa"] = None
        if estado["inicio"] is None:
            return
        relogio, nivel, acabou = pitch.painel_do_ensaio(RELOGIO() - estado["inicio"])  # O tempo vem do relógio do sistema: um tique atrasado não desanda a conta
        contagem.configure(text=relogio, text_color=tema.cor_par(COR_DO_RELOGIO[nivel]))
        if acabou:
            parar(guardar=False)
        else:
            agendar()

    def iniciar():
        estado["inicio"] = RELOGIO()
        contagem.configure(text=pitch.mmss(pitch.LIMITE_ENSAIO), text_color=tema.cor_par("texto"))
        resultado.configure(text="Falando... leia o texto em voz alta e aperte Parar quando terminar.", text_color=tema.cor_par("texto_secundario"))
        botao.configure(text="⏹ Parar")
        agendar()

    def parar(guardar=True):
        """Devolve como foi o ensaio (pitch.Ensaio), ou None se ele nem tinha começado."""
        if estado["inicio"] is None:
            return None
        decorrido = RELOGIO() - estado["inicio"]
        estado["inicio"] = None
        cancelar()
        try:
            ensaio = pitch.encerrar_ensaio(decorrido, guardar)
        except Exception as erro:  # Banco travado: o resultado aparece do mesmo jeito, só não fica guardado
            print_log(f"Ensaio do pitch: não guardei o tempo ({erro.__class__.__name__}).")
            ensaio = pitch.encerrar_ensaio(decorrido, guardar=False)
            ensaio = ensaio._replace(mensagem=ensaio.mensagem + " Não consegui guardar este tempo agora.")
        botao.configure(text="↻ Ensaiar de novo")
        resultado.configure(text=f"{pitch.ICONES[ensaio.estado]} {ensaio.mensagem}", text_color=tema.cor_par(COR_DO_ESTADO[ensaio.estado]))
        if ensaio.guardado:
            depois()
        return ensaio

    def alternar():
        return parar() if estado["inicio"] is not None else iniciar()

    def fechar(_evento=None):
        janela.destroy()

    janela.bind("<Escape>", fechar)
    janela.bind("<Destroy>", lambda e: cancelar() if e.widget is janela else None)  # Vale para o Esc, para o X da janela e para o Fechar da principal: nenhum tique fica solto
    return {"janela": janela, "contagem": contagem, "resultado": resultado, "botao": botao, "leitura": leitura, "estado": estado,
            "iniciar": iniciar, "parar": parar, "tique": tique, "alternar": alternar, "fechar": fechar}


def abrir(root):
    dialogo = tema.criar_dialogo(root, TITULO, 940, 700)
    refs = {"dialogo": dialogo, "ensaio": None}
    leu = True  # Vira False se o banco falhar ao abrir: aí as caixas em branco não são resposta de ninguém
    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=lambda: fechar())
    botao_fechar.pack(side="bottom", anchor="e", padx=14, pady=(0, 10))  # O rodapé primeiro: com a janela baixa, é o corpo que encolhe
    corpo = ctk.CTkFrame(dialogo, fg_color="transparent")
    corpo.pack(fill="both", expand=True, padx=12, pady=(8, 4))
    corpo.grid_columnconfigure(1, weight=1)
    corpo.grid_rowconfigure(1, weight=1)
    tema.texto_ajuda(corpo, AJUDA, wraplength=LARGURA_DO_TEXTO + LARGURA_DA_ESQUERDA).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))

    # À esquerda, as 4 respostas
    esquerda = ctk.CTkScrollableFrame(corpo, width=LARGURA_DA_ESQUERDA)
    esquerda.grid(row=1, column=0, sticky="ns", padx=(0, 10))
    caixas = {}
    for p in pitch.PERGUNTAS:
        ctk.CTkLabel(esquerda, text=p.titulo, font=tema.fonte(13, True), anchor="w").pack(fill="x", pady=(8, 0))
        tema.texto_ajuda(esquerda, f"{p.ajuda} Exemplo: {p.exemplo}.", wraplength=LARGURA_DA_ESQUERDA - 20).pack(fill="x")
        caixas[p.chave] = ctk.CTkTextbox(esquerda, height=ALTURAS[p.chave], wrap="word")
        caixas[p.chave].pack(fill="x", pady=(2, 0))

    # À direita, os botões, o texto montado, a nota e as conferências
    direita = ctk.CTkFrame(corpo, fg_color="transparent")
    direita.grid(row=1, column=1, sticky="nsew")
    linha_ensaios = tema.texto_ajuda(direita, "", wraplength=LARGURA_DO_TEXTO)
    linha_ensaios.pack(side="bottom", fill="x", pady=(4, 0))  # Embaixo de tudo, antes da lista (que cresce) para nunca ficar cortada
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x")
    botao_montar = ctk.CTkButton(barra, text="📝 Montar", width=110, command=lambda: montar())
    botao_copiar = ctk.CTkButton(barra, text="📋 Copiar", width=100, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                 command=lambda: copiar())
    botao_ensaiar = ctk.CTkButton(barra, text="🎙 Ensaiar", width=110, command=lambda: ensaiar())
    botao_montar.pack(side="left")
    botao_copiar.pack(side="left", padx=8)
    botao_ensaiar.pack(side="left")
    status = ctk.CTkLabel(direita, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO, font=tema.fonte(12))
    status.pack(fill="x", pady=(6, 0))
    caixa_texto = ctk.CTkTextbox(direita, height=150, wrap="word", font=tema.fonte(14))
    caixa_texto.pack(fill="x", pady=(4, 0))
    resumo = ctk.CTkLabel(direita, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO, font=tema.fonte(12))
    resumo.pack(fill="x", pady=(4, 0))
    nota = ctk.CTkLabel(direita, text="", anchor="w", font=tema.fonte(18, True))
    nota.pack(fill="x")
    conta = tema.texto_ajuda(direita, "", wraplength=LARGURA_DO_TEXTO)
    conta.pack(fill="x")
    lista = ctk.CTkScrollableFrame(direita, fg_color="transparent", height=100)
    lista.pack(fill="both", expand=True, pady=(4, 0))
    linhas = {}  # chave da conferência -> o rótulo dela
    for chave, _, _ in pitch.CONFERENCIAS:
        linhas[chave] = ctk.CTkLabel(lista, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO - 30, font=tema.fonte(12))
        linhas[chave].pack(fill="x", pady=3)

    def lido(caixa):
        return caixa.get("1.0", "end-1c")

    def dizer(texto, cor="texto"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def atualizar_ensaios():
        try:
            linha_ensaios.configure(text=pitch.texto_dos_ensaios())
        except Exception as erro:  # Banco travado: a janela abre do mesmo jeito, sem a linha dos tempos
            print_log(f"Ensaio do pitch: não li os tempos do ensaio ({erro.__class__.__name__}).")
            linha_ensaios.configure(text="")

    def guardar():
        """True se as 4 respostas ficaram no banco do app."""
        if not leu and not any(lido(caixa).strip() for caixa in caixas.values()):
            return False  # O banco falhou ao abrir e nada foi escrito: gravar as caixas em branco apagaria as respostas que estão guardadas
        try:
            pitch.guardar_campos({chave: lido(caixa) for chave, caixa in caixas.items()})
            return True
        except Exception as erro:  # Banco travado: o texto continua na tela, só não fica guardado
            print_log(f"Ensaio do pitch: não guardei as respostas ({erro.__class__.__name__}).")
            return False

    def conferir_texto(_evento=None):
        """Refaz as conferências com o que está na caixa (inclusive o que você mudou à mão). Caixa vazia: limpa tudo."""
        texto = lido(caixa_texto)
        if not texto.strip():
            for rotulo in (resumo, nota, conta, *linhas.values()):
                rotulo.configure(text="")
            return None
        c = pitch.conferir(texto)
        resumo.configure(text=c.resumo)
        if c.nota is None:
            nota.configure(text="Nota: ainda não dá para calcular", text_color=tema.cor_par("texto_secundario"))
        else:
            nota.configure(text=f"Nota: {c.nota} de 100", text_color=tema.cor_par("sucesso" if c.nota >= 80 else "aviso" if c.nota >= 50 else "erro"))
        conta.configure(text=c.conta)
        for x in c.conferencias:
            linhas[x.chave].configure(text=f"{pitch.ICONES[x.estado]} {x.titulo}: {x.mensagem}", text_color=tema.cor_par(COR_DO_ESTADO[x.estado]))
        return c

    def construir():
        """Monta o texto das 4 respostas na caixa e confere. Devolve (texto, conferência)."""
        texto = pitch.montar({chave: lido(caixa) for chave, caixa in caixas.items()})
        caixa_texto.delete("1.0", "end")
        caixa_texto.insert("1.0", texto)
        return texto, conferir_texto()

    def montar():
        texto, c = construir()
        extra = "" if guardar() else " Não consegui guardar as respostas agora: o banco do app não respondeu."
        if c.pendencias:
            dizer(f"Montei, mas ficou {pitch.PREENCHA} onde falta resposta. Escreva o que falta e aperte Montar de novo.{extra}", "aviso")
        else:
            dizer("✔ Pitch montado. Leia em voz alta e veja as conferências ao lado." + extra, "aviso" if extra else "sucesso")
        return texto

    def copiar():
        texto = lido(caixa_texto).strip()
        if not texto:
            dizer("Monte o pitch primeiro (botão Montar).", "aviso")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        dizer("✔ Copiado. Cole onde precisar.", "sucesso")
        return True

    def ensaiar():
        """Abre a janela do relógio com o texto que está na caixa (ou traz para a frente a que já está aberta)."""
        texto = lido(caixa_texto).strip()
        if not texto:
            dizer("Monte o pitch primeiro: o ensaio usa o texto da caixa.", "aviso")
            return None
        if refs["ensaio"] is not None and refs["ensaio"]["janela"].winfo_exists():
            refs["ensaio"]["janela"].lift()
            return refs["ensaio"]
        refs["ensaio"] = _janela_do_ensaio(dialogo, texto, atualizar_ensaios)
        return refs["ensaio"]

    def fechar(_evento=None):
        guardar()  # Quem digitou e fechou sem apertar Montar não perde as respostas
        dialogo.destroy()

    caixa_texto.bind("<KeyRelease>", conferir_texto)
    dialogo.bind("<Escape>", fechar)
    try:
        guardadas = pitch.campos_guardados()
    except Exception as erro:  # Banco travado: a janela abre com as respostas em branco em vez de nem abrir
        print_log(f"Ensaio do pitch: não li as respostas guardadas ({erro.__class__.__name__}).")
        guardadas, leu = pitch.limpar_campos({}), False
    for chave, caixa in caixas.items():
        caixa.insert("1.0", guardadas[chave])
    if any(guardadas.values()):
        construir()
        dizer("Estas são as respostas da última vez. Mude o que quiser e aperte Montar.", "texto_secundario")
    else:
        dizer("Escreva as 4 respostas e aperte Montar.", "texto_secundario")
    atualizar_ensaios()
    refs.update(caixas=caixas, texto=caixa_texto, status=status, resumo=resumo, nota=nota, conta=conta, linhas=linhas, linha_ensaios=linha_ensaios,
                botao_montar=botao_montar, botao_copiar=botao_copiar, botao_ensaiar=botao_ensaiar, botao_fechar=botao_fechar, montar=montar, copiar=copiar,
                ensaiar=ensaiar, conferir_texto=conferir_texto, fechar=fechar, direita=direita, esquerda=esquerda)
    return refs
