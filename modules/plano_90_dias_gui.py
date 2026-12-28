"""Janela "Primeiros 90 dias no emprego": escolha o cargo e, se já souber, a data em que o emprego começa; as três colunas (dias 1 a 30, 31 a 60 e
61 a 90) trazem as caixinhas do plano e um campo para acrescentar até 3 itens seus em cada fase. Embaixo, os botões copiam a resposta de entrevista
(com [preencha] onde falta dado da empresa), o plano em lista para o gestor e as perguntas da primeira semana. A lógica está em plano_90_dias;
tudo fica no banco do app, só neste computador."""
import customtkinter as ctk

from .utils import print_log
import modules.plano_90_dias as plano90
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 900  # Da janela de 940, menos as margens
LARGURA_DA_COLUNA = 270  # Dos títulos de cada coluna
LARGURA_DO_ITEM = 195  # Do texto de cada item: sobra lugar para a caixinha e o botão de tirar dentro da coluna
DICA_DO_ITEM = "Comece com um verbo (ex.: estudar o sistema de chamados), com até 140 letras."


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que o usuário só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _cor_do_item(feito):
    return tema.cor_par("texto_secundario" if feito else "texto")


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🌱 Primeiros 90 dias no emprego", 940, 700)
    dialogo.grid_columnconfigure(0, weight=1)
    dialogo.grid_rowconfigure(2, weight=1)
    cargos = {c.nome: c.id for c in plano90.CARGOS}
    caixas, etiquetas, botoes_tirar = {}, {}, {}  # id do item -> o que está na tela (refeitos a cada desenho, mas é sempre o mesmo dicionário)
    colunas = {}  # número da fase -> as peças da coluna

    # --- Cargo e data ---
    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
    ctk.CTkLabel(topo, text="Cargo:", font=tema.fonte(13, True)).pack(side="left")
    menu_cargo = ctk.CTkOptionMenu(topo, values=list(cargos), width=250, dynamic_resizing=False, command=lambda nome: escolher_cargo(nome))
    menu_cargo.pack(side="left", padx=(6, 18))
    ctk.CTkLabel(topo, text="O emprego começa em:", font=tema.fonte(13, True)).pack(side="left")
    campo_inicio = ctk.CTkEntry(topo, width=120, placeholder_text="dd/mm/aaaa")
    campo_inicio.pack(side="left", padx=6)
    botao_data = ctk.CTkButton(topo, text="💾 Guardar a data", width=140, command=lambda: salvar_data())
    botao_data.pack(side="left")
    ctk.CTkLabel(topo, text="(opcional)", text_color=tema.cor_par("texto_secundario"), font=tema.fonte(11)).pack(side="left", padx=6)
    situacao = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO, font=tema.fonte(13))
    situacao.grid(row=1, column=0, sticky="ew", padx=16, pady=(6, 2))

    # --- As três colunas ---
    quadro = ctk.CTkFrame(dialogo, fg_color="transparent")
    quadro.grid(row=2, column=0, sticky="nsew", padx=10, pady=(4, 0))
    quadro.grid_rowconfigure(0, weight=1)
    for fase in plano90.FASES:
        quadro.grid_columnconfigure(fase.numero - 1, weight=1, uniform="fase")
        cartao = ctk.CTkFrame(quadro, corner_radius=10, border_width=1, border_color=tema.cor_par("borda"))
        cartao.grid(row=0, column=fase.numero - 1, sticky="nsew", padx=4)
        cartao.grid_columnconfigure(0, weight=1)
        cartao.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(cartao, text=f"Dias {fase.primeiro} a {fase.ultimo}: {fase.nome.lower()}", font=tema.fonte(14, True), anchor="w", justify="left",
                     wraplength=LARGURA_DA_COLUNA).grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 0))
        andamento = ctk.CTkLabel(cartao, text="", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DA_COLUNA)
        andamento.grid(row=1, column=0, sticky="ew", padx=10)
        lista = ctk.CTkScrollableFrame(cartao, fg_color="transparent")
        lista.grid(row=2, column=0, sticky="nsew", padx=2, pady=2)
        lista.grid_columnconfigure(0, weight=1)
        novo = ctk.CTkFrame(cartao, fg_color="transparent")
        novo.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 6))
        novo.grid_columnconfigure(0, weight=1)
        entrada = ctk.CTkEntry(novo, placeholder_text="+ um item seu")
        entrada.grid(row=0, column=0, sticky="ew")
        botao = ctk.CTkButton(novo, text="➕", width=36, command=lambda n=fase.numero: acrescentar(n))
        botao.grid(row=0, column=1, padx=(6, 0))
        dica = tema.texto_ajuda(novo, DICA_DO_ITEM, LARGURA_DA_COLUNA)
        dica.grid(row=1, column=0, columnspan=2, sticky="ew")
        entrada.bind("<Return>", lambda e, n=fase.numero: acrescentar(n))
        colunas[fase.numero] = {"cartao": cartao, "andamento": andamento, "lista": lista, "entrada": entrada, "botao": botao, "dica": dica}

    # --- O texto montado e os botões de copiar ---
    tema.texto_ajuda(dialogo, "O texto que você copiou aparece aqui para ler e treinar. Troque cada [preencha] pelo que você sabe da empresa antes de usar.",
                     LARGURA_DO_TEXTO).grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 0))
    previa = ctk.CTkTextbox(dialogo, height=100, wrap="word", font=tema.fonte(12))
    previa.grid(row=4, column=0, sticky="ew", padx=14, pady=(2, 0))
    previa.configure(state="disabled")
    status = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO, font=tema.fonte(12))
    status.grid(row=5, column=0, sticky="ew", padx=16, pady=(2, 0))
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.grid(row=6, column=0, sticky="ew", padx=14, pady=(2, 10))
    botao_entrevista = ctk.CTkButton(barra, text="🎤 Copiar como resposta de entrevista", width=280, command=lambda: copiar_entrevista())
    botao_lista = ctk.CTkButton(barra, text="📋 Copiar o plano em lista", width=200, command=lambda: copiar_lista())
    botao_perguntas = ctk.CTkButton(barra, text="❓ Copiar as perguntas para o gestor", width=250, command=lambda: copiar_perguntas())
    botao_fechar = ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=lambda: fechar())
    for botao_da_barra in (botao_entrevista, botao_lista, botao_perguntas):
        botao_da_barra.pack(side="left", padx=(0, 8))
    botao_fechar.pack(side="right")

    def dizer(texto, cor="texto"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    # --- Desenho ---
    def atualizar_andamento():
        """Quantos itens estão feitos em cada fase e em que fase você está (pela data de início)."""
        sit = plano90.situacao(plano90.inicio())
        situacao.configure(text=sit["texto"], text_color=tema.cor_par("texto"))
        for fase, linhas, quando in zip(plano90.FASES, plano90.plano(), sit["fases"]):
            feitos, total = plano90.contagem(linhas)
            atual = sit["fase"] == fase.numero
            colunas[fase.numero]["andamento"].configure(text=f"{feitos} de {total} feitos" + (f" · {quando['texto']}" if quando["texto"] else ""),
                                                        text_color=tema.cor_par("selecao" if atual else "texto_secundario"))
            colunas[fase.numero]["cartao"].configure(border_width=2 if atual else 1, border_color=tema.cor_par("selecao" if atual else "borda"))
        return sit

    def criar_linha(lista, linha):
        quadro_do_item = ctk.CTkFrame(lista, fg_color="transparent")
        quadro_do_item.pack(fill="x", pady=(2, 3))
        quadro_do_item.grid_columnconfigure(1, weight=1)
        caixa = ctk.CTkCheckBox(quadro_do_item, text="", width=28, checkbox_width=20, checkbox_height=20, command=lambda i=linha.id: clicou(i))
        caixa.grid(row=0, column=0, sticky="n", padx=(2, 4), pady=(2, 0))
        if linha.feito:
            caixa.select()
        etiqueta = ctk.CTkLabel(quadro_do_item, text=linha.texto + ("  (seu)" if linha.proprio else ""), anchor="w", justify="left",
                                wraplength=LARGURA_DO_ITEM, font=tema.fonte(12), text_color=_cor_do_item(linha.feito))
        etiqueta.grid(row=0, column=1, sticky="ew")
        etiqueta.bind("<Button-1>", lambda e, c=caixa: c.toggle())  # Clicar no texto marca, como clicar na caixinha
        caixas[linha.id], etiquetas[linha.id] = caixa, etiqueta
        if linha.proprio:
            botoes_tirar[linha.id] = ctk.CTkButton(quadro_do_item, text="✕", width=26, height=26, fg_color="transparent", border_width=1,
                                                   text_color=tema.cor_par("texto"), command=lambda i=linha.id: tirar(i))
            botoes_tirar[linha.id].grid(row=0, column=2, sticky="n", padx=(4, 2))

    def desenhar():
        """Refaz as três colunas com o que está no banco (cargo, itens seus e marcas)."""
        cargo = plano90.cargo_atual()
        menu_cargo.set(cargo.nome)
        for dicionario in (caixas, etiquetas, botoes_tirar):
            dicionario.clear()
        for fase, linhas in zip(plano90.FASES, plano90.plano(cargo.id)):
            coluna = colunas[fase.numero]
            for filho in coluna["lista"].winfo_children():
                filho.destroy()
            for linha in linhas:
                criar_linha(coluna["lista"], linha)
            cheio = sum(l.proprio for l in linhas) >= plano90.MAX_PROPRIOS
            coluna["entrada"].configure(state="disabled" if cheio else "normal")
            coluna["botao"].configure(state="disabled" if cheio else "normal")
            dica_da_coluna(fase.numero, f"Você já tem {plano90.MAX_PROPRIOS} itens seus aqui: tire um (✕) para acrescentar outro." if cheio else DICA_DO_ITEM)
        atualizar_andamento()

    def dica_da_coluna(numero, texto, cor="texto_secundario"):
        colunas[numero]["dica"].configure(text=texto, text_color=tema.cor_par(cor))

    # --- O que cada botão faz ---
    def escolher_cargo(nome):
        """Troca o plano para o do cargo (os itens seus e as marcas de cada cargo ficam guardados)."""
        if nome not in cargos:
            return False
        try:
            plano90.escolher_cargo(cargos[nome])
        except Exception as erro:  # Banco travado: a tela volta ao cargo que está guardado
            print_log(f"Primeiros 90 dias: não guardei o cargo ({erro}).")
            menu_cargo.set(plano90.cargo_atual().nome)
            dizer("Não consegui guardar o cargo agora. Tente de novo em alguns segundos.", "erro")
            return False
        desenhar()
        dizer("")
        return True

    def salvar_data():
        """Devolve a data guardada, ou None (campo vazio tira a data; erro de digitação vai para o texto de cima, sem gravar nada)."""
        try:
            data = plano90.salvar_inicio(campo_inicio.get())
        except plano90.ErroPlano as erro:
            situacao.configure(text=f"✘ {erro}", text_color=tema.cor_par("erro"))
            return None
        atualizar_andamento()
        dizer("✔ Data guardada." if data else "Data tirada: o plano continua valendo, sem a conta dos dias.", "sucesso" if data else "texto_secundario")
        return data

    def clicou(id_do_item):
        caixa = caixas[id_do_item]
        feito = bool(caixa.get())
        try:
            plano90.marcar(id_do_item, feito)
        except Exception as erro:  # Banco travado: a caixinha volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"Primeiros 90 dias: não guardei a marca de {id_do_item} ({erro}).")
            (caixa.deselect if feito else caixa.select)()
            dizer("Não consegui guardar a marca agora. Tente de novo em alguns segundos.", "erro")
            return False
        etiquetas[id_do_item].configure(text_color=_cor_do_item(feito))
        atualizar_andamento()
        return True

    def acrescentar(numero):
        """Acrescenta o item escrito na coluna. Devolve o item, ou None (o motivo aparece embaixo do campo e o texto fica lá para corrigir)."""
        entrada = colunas[numero]["entrada"]
        try:
            linha = plano90.acrescentar(numero, entrada.get())
        except plano90.ErroPlano as erro:
            dica_da_coluna(numero, f"✘ {erro}", "erro")
            return None
        entrada.delete(0, "end")
        desenhar()
        return linha

    def tirar(id_do_item):
        try:
            linha = plano90.tirar(id_do_item)
        except ValueError:  # O item já tinha sido tirado
            return None
        desenhar()
        return linha

    def mostrar_e_copiar(montar, mensagem):
        """Monta o texto, mostra na caixa e leva para a área de transferência. `mensagem` recebe o texto e devolve o aviso."""
        try:
            texto = montar()
        except Exception as erro:  # Banco travado
            print_log(f"Primeiros 90 dias: não montei o texto ({erro}).")
            dizer("Não consegui montar o texto agora. Tente de novo em alguns segundos.", "erro")
            return None
        _escrever(previa, texto)
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        dizer(mensagem(texto), "sucesso")
        return texto

    def copiar_entrevista():
        return mostrar_e_copiar(plano90.texto_entrevista, lambda t: f"✔ Resposta copiada: uns {plano90.segundos_de_fala(t)} segundos falando. "
                                                                    f"Faltam {plano90.pendencias(t)} trechos [preencha] com o que só a empresa sabe.")

    def copiar_lista():
        return mostrar_e_copiar(plano90.texto_lista, lambda t: "✔ Plano em lista copiado. Cole no e-mail ou na conversa com o gestor.")

    def copiar_perguntas():
        return mostrar_e_copiar(plano90.texto_perguntas, lambda t: f"✔ {len(plano90.PERGUNTAS_AO_GESTOR)} perguntas copiadas. Leve para a primeira semana.")

    def fechar(_evento=None):
        dialogo.destroy()

    campo_inicio.bind("<Return>", lambda e: salvar_data())
    dialogo.bind("<Escape>", fechar)
    inicial = plano90.inicio()
    if inicial:
        campo_inicio.insert(0, f"{inicial:%d/%m/%Y}")
    desenhar()
    return {"dialogo": dialogo, "menu_cargo": menu_cargo, "escolher_cargo": escolher_cargo, "campo_inicio": campo_inicio, "botao_data": botao_data,
            "salvar_data": salvar_data, "situacao": situacao, "colunas": colunas, "caixas": caixas, "etiquetas": etiquetas, "botoes_tirar": botoes_tirar,
            "clicou": clicou, "acrescentar": acrescentar, "tirar": tirar, "previa": previa, "status": status, "botao_entrevista": botao_entrevista,
            "botao_lista": botao_lista, "botao_perguntas": botao_perguntas, "botao_fechar": botao_fechar, "copiar_entrevista": copiar_entrevista,
            "copiar_lista": copiar_lista, "copiar_perguntas": copiar_perguntas, "fechar": fechar}
