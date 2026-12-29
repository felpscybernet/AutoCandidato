"""Janela "Meu site de portfólio": à esquerda o que você escreve sobre você (nome, cargo, resumo, e-mail, LinkedIn, GitHub e foto), à direita os projetos de
"Meus projetos", cada um com uma caixinha para entrar ou sair do site. "Ver como fica" grava a página na pasta do app e abre no navegador; "Gerar numa
pasta" grava o index.html onde você escolher e, se a pasta já tem um index.html que o app não fez, só troca se você confirmar (o antigo fica guardado).
A lógica está em portfolio_site. O app não publica nada nem entra em site nenhum: quem coloca no ar é você."""
import os
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .utils import print_log
import modules.apagar_dados as apagar_dados
import modules.candidaturas as cand_db
import modules.portfolio_site as ps
import modules.ui_tema as tema

LARGURA_DO_FORMULARIO = 400
LARGURA_DA_DIREITA = 430
LARGURA_TOTAL = 980  # Do resultado no rodapé: cabe até na janela encolhida para a tela pequena
AJUDA_PROJETOS = ("Marque os projetos que aparecem no site; de 3 a 6 dos melhores costumam bastar. Cadastrou um projeto agora? Feche e abra esta janela.")
AJUDA_GUARDAR = ("O que você escreve fica guardado só neste computador quando você usa Salvar, Ver como fica ou Gerar numa pasta.")


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🌐 Meu site de portfólio", 1060, 740)
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)
    form = ctk.CTkScrollableFrame(dialogo, width=LARGURA_DO_FORMULARIO + 20)
    form.grid(row=0, column=0, sticky="ns", padx=(12, 8), pady=(8, 4))
    direita = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")  # Rola, para a tela pequena (1366 de largura com a escala em 150%) não cortar o passo a passo
    direita.grid(row=0, column=1, sticky="nsew", padx=(0, 12), pady=(8, 4))
    guardado, campos = ps.identidade(), {}
    for nome, rotulo, dica, maximo in ps.CAMPOS:
        ctk.CTkLabel(form, text=rotulo, anchor="w", font=tema.fonte(13, True)).pack(fill="x", pady=(10, 0))
        tema.texto_ajuda(form, f"{dica} (até {maximo} letras)", LARGURA_DO_FORMULARIO).pack(fill="x")
        if nome == "sobre":
            campos[nome] = ctk.CTkTextbox(form, height=120, wrap="word")
            campos[nome].insert("1.0", guardado[nome])
        else:
            campos[nome] = ctk.CTkEntry(form)
            campos[nome].insert(0, guardado[nome])
        campos[nome].pack(fill="x")
    ctk.CTkLabel(form, text="Foto (opcional)", anchor="w", font=tema.fonte(13, True)).pack(fill="x", pady=(10, 0))
    tema.texto_ajuda(form, "Arquivo .jpg, .png ou .webp de até 3 MB. Ela é copiada para a pasta do site na hora de gerar.", LARGURA_DO_FORMULARIO).pack(fill="x")
    foto_rotulo = ctk.CTkLabel(form, text="", anchor="w", font=tema.fonte(12), wraplength=LARGURA_DO_FORMULARIO)
    foto_rotulo.pack(fill="x")
    linha_da_foto = ctk.CTkFrame(form, fg_color="transparent")
    linha_da_foto.pack(fill="x", pady=(2, 8))
    botao_foto = ctk.CTkButton(linha_da_foto, text="🖼 Escolher a foto", width=150, command=lambda: escolher_foto())
    botao_tirar = ctk.CTkButton(linha_da_foto, text="Tirar a foto", width=100, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                command=lambda: tirar_foto())
    botao_foto.pack(side="left")
    botao_tirar.pack(side="left", padx=8)

    contagem = ctk.CTkLabel(direita, text="", anchor="w", font=tema.fonte(15, True))
    contagem.pack(fill="x")
    tema.texto_ajuda(direita, AJUDA_PROJETOS, LARGURA_DA_DIREITA).pack(fill="x")
    lista = ctk.CTkFrame(direita, fg_color="transparent")
    lista.pack(fill="x", pady=(6, 8))
    tema.titulo_secao(direita, "Como colocar no ar").pack(fill="x", pady=(4, 0))
    tema.texto_ajuda(direita, ps.COMO_PUBLICAR, LARGURA_DA_DIREITA).pack(fill="x")
    # O resultado fica no rodapé, sempre à vista, qualquer que seja o ponto em que a coluna da direita esteja rolada
    status = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=LARGURA_TOTAL, font=tema.fonte(12))
    status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(2, 0))

    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 10))
    botao_salvar = ctk.CTkButton(rodape, text="💾 Salvar", width=100, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                                 command=lambda: salvar())
    botao_previa = ctk.CTkButton(rodape, text="👁 Ver como fica", width=150, command=lambda: previa())
    botao_gerar = ctk.CTkButton(rodape, text="📁 Gerar numa pasta…", width=170, command=lambda: gerar_em_pasta())
    for botao in (botao_salvar, botao_previa, botao_gerar):
        botao.pack(side="left", padx=(0, 8))
    tema.texto_ajuda(rodape, AJUDA_GUARDAR, 430).pack(side="left", padx=(8, 0))
    ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())

    def dizer(texto, cor="texto"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def valores():
        return {nome: campo.get("1.0", "end-1c") if isinstance(campo, ctk.CTkTextbox) else campo.get() for nome, campo in campos.items()}

    def mostrar_foto():
        foto = ps.foto_escolhida()
        foto_rotulo.configure(text=f"Foto: {os.path.basename(foto)}" if foto else "Sem foto.")

    def atualizar_contagem():
        fora = ps.ocultos()
        n = sum(p["id"] not in fora for p in projetos)
        contagem.configure(text=f"Projetos no site: {n} de {len(projetos)}")

    def guardar():
        """Guarda o que está nos campos. Falso (com o motivo na janela) se algum texto passou do tamanho."""
        try:
            ps.salvar_identidade(**valores())
        except ValueError as erro:
            dizer(f"✘ {erro}", "erro")
            return False
        return True

    def salvar():
        if guardar():
            dizer("✔ Guardado neste computador.", "sucesso")
            return True
        return False

    def resultado(r, onde):
        linhas = [f"✔ Site gerado {onde} com {_plural(r['projetos'], 'projeto', 'projetos')}."]
        if r["antigo"]:
            linhas.append(f"O index.html que estava lá ficou guardado como {os.path.basename(r['antigo'])}.")
        if r["avisos"]:
            linhas += ["Para melhorar:", *[f"• {a}" for a in r["avisos"]]]
        dizer("\n".join(linhas), "aviso" if r["avisos"] else "sucesso")

    def previa():
        """Grava a página na pasta do app e abre no navegador. Devolve o resultado de gerar, ou None (a janela explica)."""
        if not guardar():
            return None
        try:
            r = ps.gerar(os.path.join(apagar_dados.pasta_de_dados(), ps.PASTA))
        except ValueError as erro:
            dizer(f"✘ {erro}", "erro")
            return None
        webbrowser.open(Path(r["pagina"]).as_uri())
        resultado(r, "na pasta do app (e aberto no navegador)")
        return r

    def gerar_em_pasta():
        if not guardar():
            return None
        pasta = filedialog.askdirectory(parent=dialogo, title="Escolha a pasta do site", mustexist=False)
        if not pasta:
            dizer("Nada foi gerado: você cancelou.", "texto_secundario")
            return None
        pasta = os.path.normpath(pasta)
        try:
            try:
                r = ps.gerar(pasta)
            except ps.PaginaDeOutraOrigem as erro:
                if not messagebox.askyesno("Trocar o index.html?", f"{erro}\n\nTrocar agora?", parent=dialogo):
                    dizer("Nada foi gerado: o index.html que já estava lá continua como estava.", "texto_secundario")
                    return None
                r = ps.gerar(pasta, substituir=True)
        except ValueError as erro:
            dizer(f"✘ {erro}", "erro")
            return None
        resultado(r, f"em {pasta}")
        return r

    def escolher_foto():
        caminho = filedialog.askopenfilename(parent=dialogo, title="Escolha a sua foto",
                                             filetypes=[("Imagens", "*.jpg *.jpeg *.png *.webp"), ("Todos os arquivos", "*.*")])
        if not caminho:
            dizer("Nenhuma foto escolhida.", "texto_secundario")
            return None
        try:
            ps.definir_foto(os.path.normpath(caminho))
        except ValueError as erro:
            dizer(f"✘ {erro}", "erro")
            return None
        mostrar_foto()
        dizer("✔ Foto guardada. Ela vai para a pasta do site quando você gera a página.", "sucesso")
        return caminho

    def tirar_foto():
        ps.definir_foto("")
        mostrar_foto()
        dizer("Foto retirada: a página sai sem foto.", "texto_secundario")

    projetos = cand_db.projetos_listar()
    caixas = {}  # id do projeto -> caixa de marcar

    def clicou(projeto_id):
        caixa = caixas[projeto_id]
        marcado = bool(caixa.get())
        try:
            ps.mostrar_projeto(projeto_id, marcado)
        except Exception as erro:  # Banco travado: a caixa volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"Meu site de portfólio: não guardei a escolha do projeto {projeto_id} ({erro}).")
            (caixa.deselect if marcado else caixa.select)()
            dizer("Não consegui guardar a escolha agora. Tente de novo em alguns segundos.", "erro")
            return
        atualizar_contagem()

    fora = ps.ocultos()
    if not projetos:
        tema.texto_ajuda(lista, "Você ainda não cadastrou projetos em “Meus projetos”. Cadastre ao menos um para gerar o site.", LARGURA_DA_DIREITA - 30).pack(fill="x")
    for p in projetos:
        texto = (p["nome"] or "(sem nome)") + (f"   ·   {p['tecnologias']}" if p.get("tecnologias") else "")
        caixas[p["id"]] = ctk.CTkCheckBox(lista, text=texto[:70], command=lambda i=p["id"]: clicou(i))
        caixas[p["id"]].pack(anchor="w", pady=3)
        if p["id"] not in fora:
            caixas[p["id"]].select()
    mostrar_foto()
    atualizar_contagem()
    return {"dialogo": dialogo, "campos": campos, **{f"campo_{nome}": campo for nome, campo in campos.items()}, "caixas": caixas, "clicou": clicou,
            "contagem": contagem, "status": status, "foto_rotulo": foto_rotulo, "botao_foto": botao_foto, "botao_tirar": botao_tirar,
            "botao_salvar": botao_salvar, "botao_previa": botao_previa, "botao_gerar": botao_gerar, "salvar": salvar, "previa": previa,
            "gerar": gerar_em_pasta, "escolher_foto": escolher_foto, "tirar_foto": tirar_foto}
