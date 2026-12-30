"""Janela "Perguntas para o recrutador": à esquerda os 6 tipos de vaga (cada um com o que já está marcado) e os avisos; à direita, em duas abas, Perguntas (as boas
perguntas por grupo, cada uma com a caixinha “Quero perguntar”, o porquê e como é uma boa resposta; o roteiro tem no máximo 8 e o botão copia as marcadas) e Sinais de
alerta (cada sinal com a caixinha “Percebi isto”, o que pode significar e como perguntar sem soar mal; a orientação muda conforme quantos você marcou e o botão copia
os marcados). O conteúdo e as regras estão em perguntas_recrutador. Só as caixinhas marcadas ficam no banco do app: não há o que digitar."""
from tkinter import TclError

import customtkinter as ctk

from .utils import print_log
import modules.perguntas_recrutador as pr
import modules.ui_tema as tema

LARGURA_DA_LISTA = 290
LARGURA_DO_TEXTO = 380  # Do texto de cada pergunta e de cada sinal: o que sobra dos 940 da janela depois da lista, das margens, da caixinha e da barra de rolagem
LARGURA_DA_CAIXINHA = 150
LARGURA_DA_DIREITA = 560
ABA_PERGUNTAS, ABA_SINAIS = "Perguntas", "Sinais de alerta"
COR_DA_ORIENTACAO = {"nada": "sucesso", "perguntar": "aviso", "pesar": "erro"}
AJUDA_PERGUNTAS = ("Marque “Quero perguntar” nas perguntas que você vai levar: o roteiro tem no máximo 8, porque ninguém faz 20 perguntas numa entrevista. "
                   "Cada pergunta diz por que perguntar e como é uma boa resposta.")
AJUDA_SINAIS = ("Marque “Percebi isto” nos sinais que você notou na conversa, na troca de mensagens ou no anúncio. Sinal de alerta é motivo para perguntar mais, "
                "não prova de nada: cada um diz o que pode significar e como perguntar sem soar mal.")


def _dizer(rotulo, texto, cor="texto_secundario"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _linha(pai, rotulo_da_caixinha, titulo, detalhes, marcado, comando):
    """Uma linha da lista: a caixinha à esquerda e, à direita, o texto em negrito com os detalhes (rótulo e texto) embaixo. Devolve a caixinha."""
    quadro = ctk.CTkFrame(pai, fg_color="transparent")
    quadro.pack(fill="x", padx=4, pady=(8, 0))
    quadro.grid_columnconfigure(1, weight=1)
    caixinha = ctk.CTkCheckBox(quadro, text=rotulo_da_caixinha, width=LARGURA_DA_CAIXINHA, command=comando)
    caixinha.grid(row=0, column=0, sticky="nw", padx=(0, 8))
    ctk.CTkLabel(quadro, text=titulo, font=tema.fonte(13, True), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO).grid(row=0, column=1, sticky="w")
    for numero, (rotulo, texto) in enumerate(detalhes, 1):
        ctk.CTkLabel(quadro, text=f"{rotulo} {texto}", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO).grid(row=numero, column=1, sticky="w",
                                                                                                                                             pady=(2, 0))
    if marcado:
        caixinha.select()
    return caixinha


def _ao_topo(lista):
    try:
        lista._parent_canvas.yview_moveto(0)  # Não há método público para voltar ao topo da lista; sem isso ela ficaria na altura da lista anterior
    except (AttributeError, TclError):
        pass


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🙋 Perguntas para o recrutador", 940, 700)
    estado = {"perfil": None}  # O tipo de vaga aberto
    botoes, resumos, caixas_perguntas, caixas_sinais = {}, {}, {}, {}
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)

    # --- Esquerda: os tipos de vaga e os avisos ---
    esquerda = ctk.CTkFrame(dialogo, fg_color="transparent", width=LARGURA_DA_LISTA)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(10, 4), pady=(10, 0))
    esquerda.pack_propagate(False)
    tema.titulo_secao(esquerda, "Tipo de vaga").pack(fill="x", padx=6, pady=(0, 2))
    for p in pr.PERFIS:
        botoes[p.id] = ctk.CTkButton(esquerda, text=pr.titulo(p.id), anchor="w", height=28, font=tema.fonte(13), fg_color="transparent", text_color=tema.cor_par("texto"),
                                     hover_color=tema.cor_par("nav_ativo"), command=lambda i=p.id: selecionar(i))
        botoes[p.id].pack(fill="x", pady=(4, 0))
        resumos[p.id] = tema.texto_ajuda(esquerda, "", LARGURA_DA_LISTA - 30)
        resumos[p.id].pack(fill="x", padx=(14, 0))
    tema.titulo_secao(esquerda, "Antes de usar").pack(fill="x", padx=6, pady=(10, 2))
    notas = ctk.CTkTextbox(esquerda, wrap="word", font=tema.fonte(12))
    notas.pack(fill="both", expand=True)
    notas.insert("1.0", pr.AVISO_DECIFRADOR + "\n\n" + pr.AVISO)
    notas.configure(state="disabled")  # Dá para selecionar e copiar, mas não para digitar; rola quando a janela fica baixa

    # --- Direita: o tipo de vaga escolhido e as duas abas ---
    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 10), pady=(10, 0))
    titulo = ctk.CTkLabel(direita, text="", font=tema.fonte(16, True), anchor="w")
    titulo.pack(fill="x", padx=6)
    descricao = tema.texto_ajuda(direita, "", LARGURA_DA_DIREITA)
    descricao.pack(fill="x", padx=6, pady=(0, 2))
    abas = ctk.CTkTabview(direita)
    abas.pack(fill="both", expand=True)
    aba_perguntas, aba_sinais = (abas.add(nome) for nome in (ABA_PERGUNTAS, ABA_SINAIS))

    # Aba Perguntas: o contador do roteiro, o botão de copiar e a lista por grupo
    topo = ctk.CTkFrame(aba_perguntas, fg_color="transparent")
    topo.pack(fill="x", padx=2)
    contador = ctk.CTkLabel(topo, text="", font=tema.fonte(14, True), anchor="w")
    contador.pack(side="left")
    barra = ctk.CTkProgressBar(topo, width=110)
    barra.pack(side="left", padx=10)
    botao_copiar_roteiro = ctk.CTkButton(topo, text="📋 Copiar meu roteiro", width=170, command=lambda: copiar_roteiro())
    botao_copiar_roteiro.pack(side="right")
    tema.texto_ajuda(aba_perguntas, AJUDA_PERGUNTAS, LARGURA_DA_DIREITA).pack(fill="x", padx=4, pady=(4, 0))
    lista_perguntas = ctk.CTkScrollableFrame(aba_perguntas, fg_color="transparent")
    lista_perguntas.pack(fill="both", expand=True, pady=(4, 0))

    # Aba Sinais de alerta: o contador, o botão de copiar, a orientação e a lista
    topo_sinais = ctk.CTkFrame(aba_sinais, fg_color="transparent")
    topo_sinais.pack(fill="x", padx=2)
    contador_sinais = ctk.CTkLabel(topo_sinais, text="", font=tema.fonte(14, True), anchor="w")
    contador_sinais.pack(side="left")
    botao_copiar_sinais = ctk.CTkButton(topo_sinais, text="📋 Copiar sinais percebidos", width=200, command=lambda: copiar_sinais())
    botao_copiar_sinais.pack(side="right")
    orientacao_titulo = ctk.CTkLabel(aba_sinais, text="", font=tema.fonte(14, True), anchor="w", justify="left", wraplength=LARGURA_DA_DIREITA)
    orientacao_titulo.pack(fill="x", padx=4, pady=(4, 0))
    orientacao_texto = ctk.CTkLabel(aba_sinais, text="", font=tema.fonte(12), anchor="w", justify="left", wraplength=LARGURA_DA_DIREITA)
    orientacao_texto.pack(fill="x", padx=4)
    tema.texto_ajuda(aba_sinais, AJUDA_SINAIS, LARGURA_DA_DIREITA).pack(fill="x", padx=4, pady=(4, 0))
    lista_sinais = ctk.CTkScrollableFrame(aba_sinais, fg_color="transparent")
    lista_sinais.pack(fill="both", expand=True, pady=(4, 0))

    # --- Rodapé ---
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 10))
    mensagem = ctk.CTkLabel(rodape, text="", anchor="w", justify="left", wraplength=720)
    mensagem.pack(side="left", fill="x", expand=True)

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.pack(side="right")

    def atualizar_contadores():
        quantas, quantos = pr.contagem(estado["perfil"])
        contador.configure(text=f"Meu roteiro: {quantas} de {pr.LIMITE_ROTEIRO} perguntas")
        barra.set(quantas / pr.LIMITE_ROTEIRO)
        contador_sinais.configure(text=f"Sinais percebidos: {quantos}")
        o = pr.orientacao(quantos)
        orientacao_titulo.configure(text=o.titulo, text_color=tema.cor_par(COR_DA_ORIENTACAO[o.nivel]))
        orientacao_texto.configure(text=o.texto)
        for p in pr.PERFIS:
            resumos[p.id].configure(text=pr.resumo_em_texto(p.id))

    def construir():
        """Refaz as duas listas para o tipo de vaga aberto, com as caixinhas como estão no banco."""
        p = pr.perfil(estado["perfil"])
        marcadas, vistos = pr.marcadas(p.id), pr.percebidos(p.id)
        for lista in (lista_perguntas, lista_sinais):
            for filho in lista.winfo_children():
                filho.destroy()
            _ao_topo(lista)
        caixas_perguntas.clear()
        caixas_sinais.clear()
        for g in pr.GRUPOS:
            tema.titulo_secao(lista_perguntas, g.nome).pack(fill="x", padx=4, pady=(14, 0))
            for q in pr.perguntas(p.id, g.id):
                caixas_perguntas[q.id] = _linha(lista_perguntas, "Quero perguntar", q.texto, pr.linhas_da_pergunta(q), q.id in marcadas, lambda i=q.id: clicou_pergunta(i))
        for nome, grupo_de_sinais in (("Neste tipo de vaga", p.sinais), ("Em qualquer vaga", pr.SINAIS_GERAIS)):
            tema.titulo_secao(lista_sinais, nome).pack(fill="x", padx=4, pady=(14, 0))
            for s in grupo_de_sinais:
                caixas_sinais[s.id] = _linha(lista_sinais, "Percebi isto", s.observar, pr.linhas_do_sinal(s), s.id in vistos, lambda i=s.id: clicou_sinal(i))

    def selecionar(perfil_id):
        p = pr.perfil(perfil_id)
        if estado["perfil"] is not None:
            botoes[estado["perfil"]].configure(fg_color="transparent")
        estado["perfil"] = p.id
        botoes[p.id].configure(fg_color=tema.cor_par("nav_ativo"))
        titulo.configure(text=pr.titulo(p.id))
        descricao.configure(text=p.resumo)
        construir()
        atualizar_contadores()
        _dizer(mensagem, "")
        return p

    def marcou(caixinha, guardar, item_id):
        """Guarda a marca da caixinha. Devolve verdadeiro se ficou guardada; senão a caixinha volta ao que está no banco e a mensagem explica."""
        marcado = bool(caixinha.get())
        try:
            guardar(estado["perfil"], item_id, marcado)
        except pr.LimiteDoRoteiro as erro:
            caixinha.deselect()
            _dizer(mensagem, str(erro), "aviso")
            return False
        except Exception as erro:  # Banco travado: a tela volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"Perguntas para o recrutador: não guardei a marca de {item_id} ({erro}).")
            (caixinha.deselect if marcado else caixinha.select)()
            _dizer(mensagem, "Não consegui guardar a marca agora. Tente de novo em alguns segundos.", "erro")
            return False
        _dizer(mensagem, "")
        atualizar_contadores()
        return True

    def clicou_pergunta(pergunta_id):
        return marcou(caixas_perguntas[pergunta_id], pr.marcar_pergunta, pergunta_id)

    def clicou_sinal(sinal_id):
        return marcou(caixas_sinais[sinal_id], pr.marcar_sinal, sinal_id)

    def copiar(texto, vazio, pronto):
        if not texto:
            _dizer(mensagem, vazio, "aviso")
            return False
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        _dizer(mensagem, pronto, "sucesso")
        return True

    def copiar_roteiro():
        return copiar(pr.texto_do_roteiro(estado["perfil"]), "Marque pelo menos uma pergunta em “Quero perguntar” para copiar o roteiro.",
                      "✔ Roteiro copiado. Cole no celular, num papel ou num e-mail para levar à entrevista.")

    def copiar_sinais():
        return copiar(pr.texto_dos_sinais(estado["perfil"]), "Marque pelo menos um sinal em “Percebi isto” para copiar.",
                      "✔ Sinais copiados. Cole numa anotação ou mande a alguém de confiança para conversar sobre a vaga.")

    dialogo.bind("<Escape>", fechar)
    selecionar(next((p.id for p in pr.PERFIS if any(pr.contagem(p.id))), pr.PERFIS[0].id))  # Continua de onde parou
    return {"dialogo": dialogo, "abas": abas, "botoes": botoes, "resumos": resumos, "selecionar": selecionar, "estado": estado, "titulo": titulo, "descricao": descricao,
            "notas": notas, "contador": contador, "barra": barra, "caixas_perguntas": caixas_perguntas, "clicou_pergunta": clicou_pergunta,
            "botao_copiar_roteiro": botao_copiar_roteiro, "copiar_roteiro": copiar_roteiro, "lista_perguntas": lista_perguntas, "contador_sinais": contador_sinais,
            "orientacao_titulo": orientacao_titulo, "orientacao_texto": orientacao_texto, "caixas_sinais": caixas_sinais, "clicou_sinal": clicou_sinal,
            "botao_copiar_sinais": botao_copiar_sinais, "copiar_sinais": copiar_sinais, "lista_sinais": lista_sinais, "mensagem": mensagem, "fechar": fechar,
            "botao_fechar": botao_fechar}
