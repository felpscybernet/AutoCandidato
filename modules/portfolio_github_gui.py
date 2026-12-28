"""Janela "Preparar meu GitHub", com duas abas: o checklist para o recrutador (você marca o que já é verdade e vê a nota, o que falta e por onde
começar) e o gerador de README.md (escolha um projeto de "Meus projetos" ou digite; o texto sai numa caixa para copiar ou salvar). A lógica
está em portfolio_github. O app não acessa o GitHub nem a internet, e o texto digitado aqui não é guardado."""
from tkinter import filedialog

import customtkinter as ctk

from .utils import print_log
import modules.portfolio_github as pg
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 780  # Dos textos do checklist: cabe até na janela de 884 de largura (tela de 1366 com a escala do Windows em 150%)
LARGURA_DO_FORMULARIO = 330
LARGURA_DA_SAIDA = 440
SEM_PROJETO = "(digitar tudo à mão)"
AJUDA_CHECKLIST = ("Abra o seu perfil no GitHub e marque só o que já é verdade hoje. O app não entra no GitHub nem na internet: a conferência é "
                   "sua, e a nota é um guia, não uma prova. As marcas ficam só neste computador.")
AJUDA_PROJETO = ("Escolha um projeto de “Meus projetos” para vir com nome, frase e tecnologias, ou digite tudo à mão. "
                 "Cadastrou um projeto agora? Feche e abra esta janela.")
AJUDA_SAIDA = ("O texto abaixo está em Markdown, o formato dos README do GitHub (# é título, - é item de lista). Você pode editar aqui antes de "
               "copiar ou salvar; montar de novo apaga o que você mudou nesta caixa. O que você digita não é guardado: copie ou salve antes de fechar.")
AJUDA_LICENCA = ("Com MIT, o README só cita a licença: crie também o arquivo LICENSE no projeto (no GitHub: “Add file” > “Create new file”, "
                 "nome LICENSE, modelo MIT License).")


def _trechos(n):
    return f"{'falta' if n == 1 else 'faltam'} {n} trecho{'' if n == 1 else 's'}"


def _aba_checklist(aba):
    caixas = {}  # id do item -> caixa de marcar
    topo = ctk.CTkFrame(aba, fg_color="transparent")
    topo.pack(fill="x", padx=8, pady=(6, 0))
    nota = ctk.CTkLabel(topo, text="", font=tema.fonte(20, True))
    nota.pack(side="left")
    barra = ctk.CTkProgressBar(topo)
    barra.pack(side="left", fill="x", expand=True, padx=(16, 4))
    faltam = ctk.CTkLabel(aba, text="", font=tema.fonte(14), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    faltam.pack(fill="x", padx=8, pady=(6, 0))
    tema.texto_ajuda(aba, AJUDA_CHECKLIST, LARGURA_DO_TEXTO).pack(fill="x", padx=8)
    lista = ctk.CTkScrollableFrame(aba, fg_color="transparent")
    lista.pack(fill="both", expand=True, padx=2, pady=(6, 2))

    def atualizar(pontos=None):
        pontos = pg.nota() if pontos is None else pontos
        nota.configure(text=f"Nota: {pontos} de 100", text_color=tema.cor_par("sucesso" if pontos >= 70 else "aviso" if pontos >= 40 else "erro"))
        barra.set(pontos / 100)
        faltam.configure(text=pg.resumo(), text_color=tema.cor_par("texto"))

    def clicou(id_do_item):
        caixa = caixas[id_do_item]
        marcado = bool(caixa.get())
        try:
            pontos = pg.marcar(id_do_item, marcado)
        except Exception as erro:  # Banco travado: a tela volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"Preparar meu GitHub: não guardei a marca de {id_do_item} ({erro}).")
            if marcado:
                caixa.deselect()
            else:
                caixa.select()
            faltam.configure(text="Não consegui guardar a marca agora. Tente de novo em alguns segundos.", text_color=tema.cor_par("erro"))
            return
        atualizar(pontos)

    feitos = pg.marcados()
    for grupo in pg.GRUPOS:
        tema.titulo_secao(lista, grupo).pack(fill="x", padx=8, pady=(12, 2))
        for it in (i for i in pg.ITENS if i.grupo == grupo):
            quadro = ctk.CTkFrame(lista, fg_color="transparent")
            quadro.pack(fill="x", padx=8, pady=(4, 2))
            caixas[it.id] = ctk.CTkCheckBox(quadro, text=f"{it.titulo}   ({it.peso} pontos)", font=tema.fonte(13, True),
                                            command=lambda i=it.id: clicou(i))
            caixas[it.id].pack(anchor="w")
            tema.texto_ajuda(quadro, f"Por que importa: {it.por_que}", LARGURA_DO_TEXTO - 40).pack(fill="x", padx=(32, 0))
            ctk.CTkLabel(quadro, text=f"Como fazer: {it.como_fazer}", font=tema.fonte(12), anchor="w", justify="left",
                         wraplength=LARGURA_DO_TEXTO - 40).pack(fill="x", padx=(32, 0))
            if it.id in feitos:
                caixas[it.id].select()
    atualizar()
    return {"nota": nota, "barra": barra, "faltam": faltam, "caixas": caixas, "clicou": clicou}


def _aba_readme(aba, dialogo):
    projetos = {}  # O que o menu mostra -> projeto cadastrado
    for p in pg.projetos_cadastrados():
        base = p["nome"] or "(sem nome)"
        rotulo, n = base, 2
        while rotulo in projetos:  # Dois projetos com o mesmo nome continuam escolhíveis
            rotulo, n = f"{base} ({n})", n + 1
        projetos[rotulo] = p
    mono = ctk.CTkFont(family="Consolas", size=13)
    aba.grid_columnconfigure(1, weight=1)
    aba.grid_rowconfigure(0, weight=1)
    form = ctk.CTkScrollableFrame(aba, width=LARGURA_DO_FORMULARIO + 20)
    form.grid(row=0, column=0, sticky="ns", padx=(4, 8), pady=4)
    direita = ctk.CTkFrame(aba, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(0, 4), pady=4)

    def rotulo_do_campo(texto, ajuda=""):
        ctk.CTkLabel(form, text=texto, anchor="w", font=tema.fonte(13, True)).pack(fill="x", pady=(10, 0))
        if ajuda:
            tema.texto_ajuda(form, ajuda, LARGURA_DO_FORMULARIO).pack(fill="x")

    def entrada(texto_de_exemplo):
        campo = ctk.CTkEntry(form, placeholder_text=texto_de_exemplo)
        campo.pack(fill="x")
        return campo

    def caixa_de_texto(altura):
        caixa = ctk.CTkTextbox(form, height=altura, wrap="word")
        caixa.pack(fill="x")
        return caixa

    rotulo_do_campo("Projeto cadastrado", AJUDA_PROJETO if projetos else "Você ainda não cadastrou projetos em “Meus projetos”: digite tudo à mão.")
    menu_projeto = ctk.CTkOptionMenu(form, values=[SEM_PROJETO, *projetos], command=lambda r: escolher_projeto(r), dynamic_resizing=False,
                                     width=LARGURA_DO_FORMULARIO, state="normal" if projetos else "disabled")
    menu_projeto.pack(fill="x")
    rotulo_do_campo("Nome do projeto")
    nome = entrada("Ex.: Controle de chamados")
    rotulo_do_campo("O que ele resolve (uma frase)")
    resolve = entrada("Ex.: Registra os chamados de suporte e mostra os atrasados")
    rotulo_do_campo("Tecnologias", "Separe com vírgulas. O app só lista o que você escrever aqui.")
    techs = entrada("Ex.: Python, SQLite")
    rotulo_do_campo("Como instalar e rodar", "Escreva os passos do SEU projeto. O modelo entre <!-- e --> é só um exemplo: ele não vai para o README.")
    rodar = caixa_de_texto(150)
    rodar.insert("1.0", pg.MODELO_COMO_RODAR)
    rotulo_do_campo("O que eu aprendi")
    aprendi = caixa_de_texto(90)
    rotulo_do_campo("Próximos passos (opcional)", "Sem texto, a seção fica de fora.")
    proximos = caixa_de_texto(70)
    rotulo_do_campo("Link da demonstração (se tiver)", "Site no ar, vídeo ou página com prints. Sem link, a seção fica de fora.")
    demo = entrada("Ex.: meusite.github.io/projeto")
    rotulo_do_campo("Licença", AJUDA_LICENCA)
    licenca = ctk.CTkOptionMenu(form, values=list(pg.LICENCAS), width=140)
    licenca.pack(anchor="w", pady=(0, 8))

    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x")
    botao_montar = ctk.CTkButton(barra, text="📝 Montar o README", width=155, command=lambda: montar())
    botao_copiar = ctk.CTkButton(barra, text="📋 Copiar", width=85, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                 command=lambda: copiar())
    botao_salvar = ctk.CTkButton(barra, text="💾 Salvar como README.md", width=195, fg_color="transparent", border_width=1,
                                 text_color=tema.cor_par("texto"), command=lambda: salvar())
    botao_montar.pack(side="left")
    botao_copiar.pack(side="left", padx=8)
    botao_salvar.pack(side="left")
    tema.texto_ajuda(direita, AJUDA_SAIDA, LARGURA_DA_SAIDA).pack(fill="x", pady=(8, 0))
    status = ctk.CTkLabel(direita, text="", anchor="w", justify="left", wraplength=LARGURA_DA_SAIDA, font=tema.fonte(12))
    status.pack(fill="x", pady=(4, 0))
    saida = ctk.CTkTextbox(direita, wrap="word", font=mono)
    saida.pack(fill="both", expand=True, pady=(4, 0))

    def dizer(texto, cor="texto"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def ler(caixa):
        return caixa.get("1.0", "end-1c")

    def escolher_projeto(escolhido):
        """Põe nome, frase e tecnologias do projeto nos campos. '(digitar tudo à mão)' não apaga o que já foi digitado."""
        projeto = projetos.get(escolhido)
        if projeto is None:
            return False
        menu_projeto.set(escolhido)
        dados = pg.dados_do_projeto(projeto)
        for campo, chave in ((nome, "nome"), (resolve, "resolve"), (techs, "tecnologias")):
            campo.delete(0, "end")
            campo.insert(0, dados[chave])
        dizer("Nome, frase e tecnologias vieram de “Meus projetos”. Confira e complete o resto.", "texto_secundario")
        return True

    def montar():
        texto = pg.gerar_readme(nome.get(), resolve.get(), techs.get(), ler(rodar), ler(aprendi), ler(proximos), demo.get(), licenca.get())
        saida.delete("1.0", "end")
        saida.insert("1.0", texto)
        n = pg.pendencias(texto)
        if n:
            dizer(f"README montado, mas {_trechos(n)} com {pg.PREENCHA}. Preencha o formulário e monte de novo, ou escreva direto na caixa.", "aviso")
        else:
            dizer("✔ README montado. Leia, copie ou salve.", "sucesso")
        return texto

    def texto_pronto():
        texto = ler(saida).strip()
        if not texto:
            dizer("Monte o README primeiro (botão “Montar o README”).", "aviso")
        return texto

    def copiar():
        texto = texto_pronto()
        if not texto:
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        dizer("✔ README copiado. Cole no arquivo README.md do seu projeto.", "sucesso")
        return True

    def salvar():
        """Devolve o caminho gravado, ou None (nada para salvar, cancelou ou deu erro; a janela explica)."""
        texto = texto_pronto()
        if not texto:
            return None
        caminho = filedialog.asksaveasfilename(parent=dialogo, title="Salvar o README", initialfile="README.md", defaultextension=".md",
                                               filetypes=[("Markdown", "*.md"), ("Todos os arquivos", "*.*")])
        if not caminho:
            dizer("Nada foi salvo: você cancelou.", "texto_secundario")
            return None
        try:
            pg.salvar_readme(caminho, texto)
        except ValueError as erro:
            dizer(f"✘ {erro}", "erro")
            return None
        n = pg.pendencias(texto)
        dizer(f"✔ Salvo em {caminho}. Ponha o arquivo na pasta do projeto e envie para o GitHub."
              + (f" Atenção: ainda {_trechos(n)} com {pg.PREENCHA}." if n else ""), "aviso" if n else "sucesso")
        return caminho

    return {"menu_projeto": menu_projeto, "escolher_projeto": escolher_projeto, "campo_nome": nome, "campo_resolve": resolve,
            "campo_tecnologias": techs, "campo_demo": demo, "campo_como_rodar": rodar, "campo_aprendi": aprendi, "campo_proximos": proximos,
            "menu_licenca": licenca, "botao_montar": botao_montar, "botao_copiar": botao_copiar, "botao_salvar": botao_salvar,
            "montar": montar, "copiar": copiar, "salvar": salvar, "saida": saida, "status": status}


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🐙 Preparar meu GitHub", 980, 700)
    abas = ctk.CTkTabview(dialogo)
    abas.pack(fill="both", expand=True, padx=12, pady=(6, 4))
    refs = {"dialogo": dialogo, "abas": abas}
    refs.update(_aba_checklist(abas.add("Checklist")))
    refs.update(_aba_readme(abas.add("Gerar README"), dialogo))
    ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return refs
