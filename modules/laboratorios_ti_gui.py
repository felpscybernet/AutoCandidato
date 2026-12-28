"""Janela "Laboratórios guiados (homelab)": à esquerda os 12 laboratórios com o progresso de cada um; à direita o laboratório escolhido, em quatro
abas (Passos para marcar, Como provar, GitHub e Entrevista), com os botões que copiam cada comando, o esqueleto do README e o jeito de contar na
entrevista. A lógica e os textos estão em laboratorios_ti. O app só mostra e copia: nunca baixa, instala nem executa nada, e o que você marca
fica só neste computador."""
import customtkinter as ctk

from .utils import print_log
import modules.laboratorios_ti as lab
import modules.ui_tema as tema

LARGURA_DA_LISTA = 300
LARGURA_DO_TEXTO = 560  # Cabe na parte da direita da janela de 940 de largura, já descontada a barra de rolagem
ABA_PASSOS, ABA_PROVAR, ABA_GITHUB, ABA_ENTREVISTA = "Passos", "Como provar", "GitHub", "Entrevista"
AJUDA_PASSOS = ("Marque cada passo quando fizer de verdade, na sua máquina virtual. As marcas ficam só neste computador, e os textos de GitHub e "
                "de entrevista usam só o que você marcou.")
AJUDA_PROVAR = ("Guarde estas provas enquanto faz: um print ou a saída de um comando vale mais que uma frase. Antes de publicar, cubra o que for "
                "seu (nome, endereço da sua casa, dados da sua rede de verdade).")
AJUDA_GITHUB = ("O esqueleto do README só afirma o que você marcou como feito. Onde estiver [preencha], escreva você: o app não inventa número, "
                "ferramenta nem resultado.")
AJUDA_ENTREVISTA = ("Conte em quatro frases: a situação, o que você fez, o resultado e o que aprendeu. Troque cada [preencha] pelo que é verdade para "
                    "você e treine em voz alta.")


def _escrever(caixa, texto):
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _texto(master, texto, tamanho=12, cor="texto", largura=LARGURA_DO_TEXTO, recuo=6):
    rotulo = ctk.CTkLabel(master, text=texto, font=tema.fonte(tamanho), text_color=tema.cor_par(cor), anchor="w", justify="left", wraplength=largura)
    rotulo.pack(fill="x", padx=recuo)
    return rotulo


def _lista(itens):
    return "\n".join("• " + item for item in itens)


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🔬 Laboratórios guiados (homelab)", 940, 700)
    mono = ctk.CTkFont(family="Consolas", size=12)
    atual = {"lab": None, "quadro": None}  # O laboratório que está na direita e a lista de passos dele
    botoes, caixas, botoes_comando, caixas_comando = {}, {}, {}, {}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: os 12 laboratórios ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    esquerda.pack_propagate(False)
    resumo = ctk.CTkLabel(esquerda, text="", font=tema.fonte(12, True), anchor="w", justify="left", wraplength=LARGURA_DA_LISTA - 20)
    resumo.pack(fill="x", padx=6, pady=(0, 6))
    lista = ctk.CTkScrollableFrame(esquerda, fg_color="transparent")
    lista.pack(fill="both", expand=True)

    # --- Direita: o laboratório escolhido ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    titulo = ctk.CTkLabel(direita, text="", font=tema.fonte(17, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO + 20)
    titulo.pack(fill="x", padx=6)
    meta = ctk.CTkLabel(direita, text="", font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"), anchor="w")
    meta.pack(fill="x", padx=6)
    aviso = ctk.CTkLabel(direita, text="", font=tema.fonte(12, True), text_color=tema.cor_par("aviso"), anchor="w", justify="left",
                         wraplength=LARGURA_DO_TEXTO + 20)
    aviso.pack(fill="x", padx=6, pady=(4, 0))
    linha = ctk.CTkFrame(direita, fg_color="transparent")
    linha.pack(fill="x", padx=6, pady=(6, 0))
    progresso = ctk.CTkLabel(linha, text="", font=tema.fonte(13, True))
    progresso.pack(side="left")
    barra = ctk.CTkProgressBar(linha)
    barra.pack(side="left", fill="x", expand=True, padx=(14, 0))
    barra.set(0)
    abas = ctk.CTkTabview(direita)
    abas.pack(fill="both", expand=True, pady=(4, 0))
    aba_passos, aba_provar, aba_github, aba_entrevista = (abas.add(nome) for nome in (ABA_PASSOS, ABA_PROVAR, ABA_GITHUB, ABA_ENTREVISTA))
    passos_pai = ctk.CTkFrame(aba_passos, fg_color="transparent")
    passos_pai.pack(fill="both", expand=True)

    tema.texto_ajuda(aba_provar, AJUDA_PROVAR, LARGURA_DO_TEXTO).pack(fill="x", padx=8, pady=(6, 4))
    provar = ctk.CTkLabel(aba_provar, text="", font=tema.fonte(13), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    provar.pack(fill="x", padx=8, pady=(4, 0))

    tema.texto_ajuda(aba_github, AJUDA_GITHUB, LARGURA_DO_TEXTO).pack(fill="x", padx=8, pady=(6, 4))
    repositorio = ctk.CTkLabel(aba_github, text="", font=tema.fonte(13, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    repositorio.pack(fill="x", padx=8)
    commitar = ctk.CTkLabel(aba_github, text="", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    commitar.pack(fill="x", padx=8, pady=(2, 4))
    botao_readme = ctk.CTkButton(aba_github, text="📋 Copiar esqueleto do README", width=300, command=lambda: copiar_readme())
    botao_readme.pack(anchor="w", padx=8)
    texto_readme = ctk.CTkTextbox(aba_github, font=mono, wrap="word", height=150)
    texto_readme.pack(fill="both", expand=True, padx=8, pady=(6, 8))

    tema.texto_ajuda(aba_entrevista, AJUDA_ENTREVISTA, LARGURA_DO_TEXTO).pack(fill="x", padx=8, pady=(6, 4))
    botao_entrevista = ctk.CTkButton(aba_entrevista, text="📋 Copiar como contar na entrevista", width=300, command=lambda: copiar_entrevista())
    botao_entrevista.pack(anchor="w", padx=8)
    texto_entrevista = ctk.CTkTextbox(aba_entrevista, font=mono, wrap="word", height=150)
    texto_entrevista.pack(fill="both", expand=True, padx=8, pady=(6, 8))
    for caixa in (texto_readme, texto_entrevista):
        caixa.configure(state="disabled")

    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(2, 10))
    status = ctk.CTkLabel(rodape, text="", anchor="w", justify="left", font=tema.fonte(12))
    status.pack(side="left", fill="x", expand=True)

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(side="right")

    def dizer(texto, cor="texto_secundario"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def copiar(texto, mensagem):
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        dizer("✔ " + mensagem, "sucesso")
        return True

    def atualizar_lista():
        todos = lab.estados()
        for n, lb in enumerate(lab.LABORATORIOS, 1):
            est = todos[lb.id]
            botoes[lb.id].configure(text=f"{lab.marcador(est)} {n:02d}  {lb.curto}  ·  {est.feitos}/{est.total}")
        concluidos, feitos, total = lab.resumo()
        resumo.configure(text=f"Laboratórios concluídos: {concluidos} de {len(lab.LABORATORIOS)}\nPassos feitos: {feitos} de {total}")

    def mostrar_progresso(est):
        progresso.configure(text=lab.rotulo_progresso(est), text_color=tema.cor_par("sucesso" if est.concluido else "texto"))
        barra.set(est.feitos / est.total)

    def atualizar(est):
        lb = atual["lab"]
        mostrar_progresso(est)
        _escrever(texto_readme, lab.texto_readme(lb, est))
        _escrever(texto_entrevista, lab.texto_entrevista(lb, est))
        atualizar_lista()

    def clicou(passo_id):
        lb = atual["lab"]
        caixa = caixas[passo_id]
        marcado = bool(caixa.get())
        try:
            est = lab.marcar(lb.id, passo_id, marcado)
        except Exception as erro:  # Banco travado: a tela volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"Laboratórios guiados: não guardei a marca de {lb.id}/{passo_id} ({erro}).")
            if marcado:
                caixa.deselect()
            else:
                caixa.select()
            dizer("Não consegui guardar a marca agora. Tente de novo em alguns segundos.", "erro")
            return None
        dizer("")
        atualizar(est)
        return est

    def marcar(passo_id, marcado=True):
        """O mesmo que clicar na caixa do passo do laboratório que está na tela."""
        if marcado:
            caixas[passo_id].select()
        else:
            caixas[passo_id].deselect()
        return clicou(passo_id)

    def copiar_comando(passo_id):
        texto = lab.passo(atual["lab"], passo_id).comando
        if not texto:
            dizer("Este passo não tem comando para copiar.", "aviso")
            return False
        return copiar(texto, "Comando copiado. Cole na máquina virtual (ou no PowerShell, se o passo disser).")

    def copiar_readme():
        lb = atual["lab"]
        return copiar(lab.texto_readme(lb, lab.estado(lb.id)), f"Esqueleto do README copiado. Cole no README.md do repositório {lb.repositorio}.")

    def copiar_entrevista():
        lb = atual["lab"]
        return copiar(lab.texto_entrevista(lb, lab.estado(lb.id)), "Texto de entrevista copiado. Troque cada [preencha] pelo que é verdade para você.")

    def montar_passos(lb, est):
        if atual["quadro"] is not None:
            atual["quadro"].destroy()
        caixas.clear()
        botoes_comando.clear()
        caixas_comando.clear()
        quadro = atual["quadro"] = ctk.CTkScrollableFrame(passos_pai, fg_color="transparent")
        quadro.pack(fill="both", expand=True)
        _texto(quadro, AJUDA_PASSOS, 11, "texto_secundario")
        tema.titulo_secao(quadro, "O que você vai aprender").pack(fill="x", padx=6, pady=(10, 0))
        _texto(quadro, _lista(lb.aprender))
        tema.titulo_secao(quadro, "O que você precisa").pack(fill="x", padx=6, pady=(10, 0))
        _texto(quadro, _lista(lb.precisa))
        tema.titulo_secao(quadro, "Passo a passo").pack(fill="x", padx=6, pady=(10, 0))
        for n, p in enumerate(lb.passos, 1):
            bloco = ctk.CTkFrame(quadro, fg_color="transparent")
            bloco.pack(fill="x", padx=6, pady=(8, 2))
            caixas[p.id] = ctk.CTkCheckBox(bloco, text=f"{n}. {p.titulo}", font=tema.fonte(13, True), command=lambda i=p.id: clicou(i))
            caixas[p.id].pack(anchor="w")
            if p.id in est.marcados:
                caixas[p.id].select()
            _texto(bloco, p.detalhe, 12, "texto", LARGURA_DO_TEXTO - 40, (30, 0))
            if p.comando:
                linhas = p.comando.count("\n") + 1
                caixas_comando[p.id] = ctk.CTkTextbox(bloco, font=mono, wrap="none", height=min(260, 26 + 17 * linhas))
                caixas_comando[p.id].insert("1.0", p.comando)
                caixas_comando[p.id].configure(state="disabled")
                caixas_comando[p.id].pack(fill="x", padx=(30, 0), pady=(4, 0))
                botoes_comando[p.id] = ctk.CTkButton(bloco, text="📋 Copiar o comando", width=160, height=28, command=lambda i=p.id: copiar_comando(i))
                botoes_comando[p.id].pack(anchor="w", padx=(30, 0), pady=(4, 0))

    def selecionar(lab_id):
        lb = lab.laboratorio(lab_id)
        if atual["lab"] is not None:
            botoes[atual["lab"].id].configure(fg_color="transparent")
        atual["lab"] = lb
        botoes[lb.id].configure(fg_color=tema.cor_par("nav_ativo"))
        est = lab.estado(lb.id)
        titulo.configure(text=f"{lab.LABORATORIOS.index(lb) + 1}. {lb.titulo}")
        meta.configure(text=f"{lb.nivel.capitalize()}  ·  {lb.tempo}  ·  {lb.area}")
        aviso.configure(text=lb.aviso)
        provar.configure(text=_lista(lb.provar))
        repositorio.configure(text=f"Nome sugerido para o repositório: {lb.repositorio}")
        commitar.configure(text="O que enviar:\n" + _lista(lb.commitar))
        montar_passos(lb, est)
        atualizar(est)
        dizer("")

    for n, lb in enumerate(lab.LABORATORIOS, 1):
        botoes[lb.id] = ctk.CTkButton(lista, text="", anchor="w", height=36, fg_color="transparent", text_color=tema.cor_par("texto"),
                                      hover_color=tema.cor_par("nav_ativo"), command=lambda i=lb.id: selecionar(i))
        botoes[lb.id].pack(fill="x", pady=1)
    dialogo.bind("<Escape>", fechar)
    estados = lab.estados()
    selecionar(next((lb.id for lb in lab.LABORATORIOS if not estados[lb.id].concluido), lab.LABORATORIOS[0].id))  # Continua de onde parou
    return {"dialogo": dialogo, "botoes": botoes, "selecionar": selecionar, "caixas": caixas, "marcar": marcar, "clicou": clicou, "abas": abas,
            "titulo": titulo, "meta": meta, "aviso": aviso, "progresso": progresso, "barra": barra, "resumo": resumo, "provar": provar,
            "repositorio": repositorio, "commitar": commitar, "texto_readme": texto_readme, "texto_entrevista": texto_entrevista,
            "botao_readme": botao_readme, "botao_entrevista": botao_entrevista, "copiar_readme": copiar_readme,
            "copiar_entrevista": copiar_entrevista, "copiar_comando": copiar_comando, "botoes_comando": botoes_comando,
            "caixas_comando": caixas_comando, "status": status, "fechar": fechar, "botao_fechar": botao_fechar, "atual": lambda: atual["lab"].id}
