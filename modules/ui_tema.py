"""Tema visual (CustomTkinter, modo claro/escuro) e componentes reutilizáveis da interface."""
import tkinter as tk
from datetime import datetime
from tkinter import ttk, font as tkfont

import customtkinter as ctk


def proteger_escala_da_janela():
    """O Windows às vezes informa escala 0 para o monitor (tela desligando, sessão bloqueada, monitor trocado). A customtkinter guardava esse
    zero e dividia por ele a cada movimento da janela: no uso real de 05/11, às 22h35, foram 6446 erros no log. Escala zero (ou erro na
    consulta) passa a valer a última escala boa daquela janela, ou 1. Idempotente."""
    rastreador = ctk.ScalingTracker
    if getattr(rastreador, "_escala_protegida", False):
        return
    original = rastreador.get_window_dpi_scaling.__func__
    ultimas = {}

    def protegida(cls, janela):
        try:
            valor = original(cls, janela)
        except Exception:
            valor = 0
        if not valor or valor <= 0:
            return ultimas.get(janela) or cls.window_dpi_scaling_dict.get(janela) or 1.0
        ultimas[janela] = valor
        return valor
    rastreador.get_window_dpi_scaling = classmethod(protegida)
    rastreador._escala_protegida = True

proteger_escala_da_janela()


def proteger_variaveis_fora_da_janela():
    """O coletor de lixo do Python pode liberar uma variável do Tkinter (StringVar, BooleanVar...) numa linha de execução que não é a da
    janela; aí o Tkinter tentava falar com o Tcl e dava 'RuntimeError: main thread is not in main loop' no log (visto no teste da janela da
    4.16.0). Fora da linha principal a variável não chama o Tcl: ele mesmo a libera quando o app fecha. Idempotente."""
    import threading
    if getattr(tk.Variable, "_protegida_fora_da_janela", False):
        return
    original = tk.Variable.__del__

    def liberar(self):
        if threading.current_thread() is threading.main_thread():
            original(self)
    tk.Variable.__del__ = liberar
    tk.Variable._protegida_fora_da_janela = True

proteger_variaveis_fora_da_janela()

MODOS = {"Sistema": "system", "Claro": "light", "Escuro": "dark"}

# Cores no formato (modo claro, modo escuro), como o CustomTkinter espera
PALETA = {
    "fundo_lista": ("#FFFFFF", "#232323"),
    "texto": ("#1F2937", "#E5E7EB"),
    "texto_secundario": ("#6B7280", "#9CA3AF"),
    "selecao": ("#3B8ED0", "#1F6AA5"),
    "cabecalho": ("#E5E7EB", "#2F2F2F"),
    "borda": ("#D1D5DB", "#3A3A3A"),
    "card": ("#FFFFFF", "#2B2B2B"),
    "sidebar": ("#E9ECEF", "#1C1C1C"),
    "nav_ativo": ("#D3E3F8", "#27384D"),
    "sucesso": ("#15803D", "#4ADE80"),
    "erro": ("#B91C1C", "#F87171"),
    "aviso": ("#B45309", "#FBBF24"),
}
CORES_STATUS = {
    "Enviado": ("#2563EB", "#60A5FA"),
    "Respondeu": ("#0F766E", "#2DD4BF"),
    "Entrevista": ("#B45309", "#FBBF24"),
    "Oferta": ("#15803D", "#4ADE80"),
    "Recusado": ("#B91C1C", "#F87171"),
    "Não entregue": ("#4B5563", "#9CA3AF"),
    "Sem retorno": ("#6B7280", "#D1D5DB"),
}
TEXTO_SOBRE_COR = ("#FFFFFF", "#111827")  # Texto legível sobre as cores de status nos dois modos
FONTE_TABELA = ("Segoe UI", 10)

_listboxes = []
_treeviews = []
_toasts = []
_icone = None


def definir_icone(caminho):
    """Ícone usado também nas janelas de diálogo."""
    global _icone
    _icone = caminho


# --- Cores e fontes ---
def modo_escuro():
    return ctk.get_appearance_mode() == "Dark"

def cor_par(nome):
    return PALETA.get(nome) or CORES_STATUS.get(nome) or PALETA["texto"]

def cor(nome):
    """Cor atual (já resolvida para o modo claro/escuro) — para widgets Tk comuns."""
    claro, escuro = cor_par(nome)
    return escuro if modo_escuro() else claro

def fonte(tamanho=13, negrito=False):
    return ctk.CTkFont(size=tamanho, weight="bold" if negrito else "normal")


# --- Modo claro/escuro ---
def configurar_tema_inicial(modo="Sistema"):
    """Deve ser chamado antes de criar a janela principal."""
    ctk.set_default_color_theme("blue")
    aplicar_modo(modo)

def aplicar_modo(nome_modo):
    ctk.set_appearance_mode(MODOS.get(nome_modo, "system"))
    _reaplicar_estilos()

def acompanhar_mudancas_de_modo(root):
    """Atualiza as listas/tabelas Tk quando o modo muda (inclusive quando o Windows troca de tema)."""
    ctk.AppearanceModeTracker.add(lambda _modo: _reaplicar_estilos(), root)

def _reaplicar_estilos():
    for lb in list(_listboxes):
        try:
            _estilizar_listbox(lb)
        except tk.TclError:
            _listboxes.remove(lb)
    if _treeviews:  # Só existe tabela depois que a janela principal foi criada
        _estilizar_treeviews()


# --- Lista (tk.Listbox estilizada) ---
def criar_listbox(master, altura=10, **kwargs):
    lb = tk.Listbox(master, height=altura, activestyle="none", borderwidth=0, highlightthickness=1, relief="flat",
                    exportselection=False, font=FONTE_TABELA, **kwargs)
    _listboxes.append(lb)
    _estilizar_listbox(lb)
    return lb

def _estilizar_listbox(lb):
    lb.configure(background=cor("fundo_lista"), foreground=cor("texto"), selectbackground=cor("selecao"),
                 selectforeground="#FFFFFF", highlightbackground=cor("borda"), highlightcolor=cor("selecao"))


# --- Tabela (ttk.Treeview estilizada) ---
def _estilizar_treeviews():
    estilo = ttk.Style()
    if estilo.theme_use() != "clam":
        estilo.theme_use("clam")
    altura_linha = int(tkfont.Font(font=FONTE_TABELA).metrics("linespace") * 1.8)
    estilo.configure("Treeview", background=cor("fundo_lista"), fieldbackground=cor("fundo_lista"), foreground=cor("texto"),
                     rowheight=altura_linha, borderwidth=0, relief="flat", font=FONTE_TABELA)
    estilo.map("Treeview", background=[("selected", cor("selecao"))], foreground=[("selected", "#FFFFFF")])
    estilo.configure("Treeview.Heading", background=cor("cabecalho"), foreground=cor("texto"), relief="flat",
                     borderwidth=0, font=(FONTE_TABELA[0], FONTE_TABELA[1], "bold"), padding=(8, 5))
    estilo.map("Treeview.Heading", background=[("active", cor("borda"))])
    estilo.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    for tree in list(_treeviews):
        try:
            for status in CORES_STATUS:
                tree.tag_configure(status, foreground=cor(status))
            tree.tag_configure("falha", foreground=cor("erro"))
        except tk.TclError:
            _treeviews.remove(tree)

def _ordenar_coluna(tree, coluna, decrescente):
    def chave(valor):
        texto = str(valor).replace("%", "").strip()
        try:
            return (0, float(texto))
        except ValueError:
            pass
        for formato in ("%d/%m/%Y", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                return (0, datetime.strptime(texto, formato).timestamp())
            except ValueError:
                continue
        return (1, texto.lower())
    itens = sorted(((tree.set(item, coluna), item) for item in tree.get_children("")), key=lambda par: chave(par[0]), reverse=decrescente)
    for posicao, (_, item) in enumerate(itens):
        tree.move(item, "", posicao)
    tree.heading(coluna, command=lambda: _ordenar_coluna(tree, coluna, not decrescente))

def criar_tabela(master, colunas, altura=10):
    """Cria uma tabela com barras de rolagem. colunas = {"Nome": largura}. Retorna (frame, treeview)."""
    frame = ctk.CTkFrame(master, fg_color="transparent")
    tree = ttk.Treeview(frame, columns=list(colunas), show="headings", selectmode="browse", height=altura)
    for nome, largura in colunas.items():
        tree.heading(nome, text=nome, anchor="w", command=lambda n=nome: _ordenar_coluna(tree, n, False))
        tree.column(nome, width=largura, minwidth=60, anchor="w", stretch=True)
    rolagem_y = ctk.CTkScrollbar(frame, orientation="vertical", command=tree.yview)
    rolagem_x = ctk.CTkScrollbar(frame, orientation="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=rolagem_y.set, xscrollcommand=rolagem_x.set)
    tree.grid(row=0, column=0, sticky="nsew")
    rolagem_y.grid(row=0, column=1, sticky="ns")
    rolagem_x.grid(row=1, column=0, sticky="ew")
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    _treeviews.append(tree)
    _estilizar_treeviews()
    return frame, tree


# --- Componentes ---
def criar_card_kpi(master, titulo, valor="0", subtitulo=""):
    """Cartão de indicador (ex.: 'Taxa de resposta 32%'). Retorna (frame, label_valor, label_subtitulo)."""
    card = ctk.CTkFrame(master, corner_radius=12, fg_color=cor_par("card"), border_width=1, border_color=cor_par("borda"))
    ctk.CTkLabel(card, text=titulo, text_color=cor_par("texto_secundario"), font=fonte(12), anchor="w").pack(fill="x", padx=14, pady=(10, 0))
    label_valor = ctk.CTkLabel(card, text=valor, font=fonte(26, True), anchor="w")
    label_valor.pack(fill="x", padx=14)
    label_sub = ctk.CTkLabel(card, text=subtitulo, text_color=cor_par("texto_secundario"), font=fonte(11), anchor="w")
    label_sub.pack(fill="x", padx=14, pady=(0, 10))
    return card, label_valor, label_sub

def criar_badge(master, texto, nome_cor):
    return ctk.CTkLabel(master, text=f"  {texto}  ", fg_color=cor_par(nome_cor), text_color=TEXTO_SOBRE_COR,
                        corner_radius=8, font=fonte(12, True))

def titulo_secao(master, texto):
    return ctk.CTkLabel(master, text=texto, font=fonte(15, True), anchor="w")

def texto_ajuda(master, texto, wraplength=700):
    return ctk.CTkLabel(master, text=texto, text_color=cor_par("texto_secundario"), font=fonte(11), anchor="w",
                        justify="left", wraplength=wraplength)


# --- Diálogos ---
MARGEM_DA_TELA = 90  # Barra de tarefas do Windows e barra de título da janela


def tamanho_que_cabe(largura, altura, tela_largura, tela_altura, escala=1.0):
    """Tamanho do diálogo (antes da escala do Windows) para ele caber inteiro na tela. Em 03/11/2026, num notebook com a escala do Windows
    aumentada, a lista das vagas coladas ficou mais alta que a tela e escondeu o botão Enviar."""
    return min(largura, int((tela_largura - 40) / escala)), min(altura, int((tela_altura - MARGEM_DA_TELA) / escala))

def _escala_da_janela(janela):
    try:
        return ctk.ScalingTracker.get_window_scaling(janela)
    except Exception:  # Janela que não é do customtkinter
        return 1.0

def criar_dialogo(master, titulo, largura=560, altura=420):
    janela_mae = master.winfo_toplevel()
    dialogo = ctk.CTkToplevel(janela_mae)
    dialogo.title(titulo)
    if _icone:
        try:
            dialogo.iconbitmap(_icone)
        except tk.TclError:
            pass
    dialogo.transient(janela_mae)
    janela_mae.update_idletasks()
    escala = _escala_da_janela(dialogo)  # O customtkinter multiplica a largura e a altura por ela; a posição fica em pixels da tela
    tela_largura, tela_altura = janela_mae.winfo_screenwidth(), janela_mae.winfo_screenheight()
    largura, altura = tamanho_que_cabe(largura, altura, tela_largura, tela_altura, escala)
    largura_na_tela, altura_na_tela = round(largura * escala), round(altura * escala)
    x = janela_mae.winfo_rootx() + max(0, (janela_mae.winfo_width() - largura_na_tela) // 2)
    y = janela_mae.winfo_rooty() + max(0, (janela_mae.winfo_height() - altura_na_tela) // 3)
    x, y = max(0, min(x, tela_largura - largura_na_tela)), max(0, min(y, tela_altura - MARGEM_DA_TELA - altura_na_tela))
    dialogo.geometry(f"{largura}x{altura}+{x}+{y}")
    dialogo.minsize(min(largura, 420), min(altura, 300))
    return dialogo

def exibir_modal(dialogo):
    """Mostra o diálogo como modal e espera ele ser fechado."""
    def segurar_foco(tentativas=10):
        try:
            dialogo.lift()
            dialogo.focus_force()
            dialogo.grab_set()
        except tk.TclError:  # Janela ainda não visível (o CustomTkinter a exibe com um pequeno atraso)
            if tentativas and dialogo.winfo_exists():
                dialogo.after(100, segurar_foco, tentativas - 1)
    dialogo.after(150, segurar_foco)
    dialogo.wait_window()


# --- Notificações (toast) ---
def mostrar_toast(root, titulo, mensagem, tipo="info", acao=None, texto_acao="Ver", duracao_ms=9000):
    """Notificação discreta no canto inferior direito, que some sozinha."""
    nome_cor = {"info": "selecao", "sucesso": "sucesso", "aviso": "aviso", "erro": "erro"}.get(tipo, "selecao")
    toast = ctk.CTkFrame(root, corner_radius=12, border_width=2, border_color=cor_par(nome_cor), fg_color=cor_par("card"))
    ctk.CTkLabel(toast, text=titulo, font=fonte(13, True), anchor="w").pack(fill="x", padx=14, pady=(10, 0))
    ctk.CTkLabel(toast, text=mensagem, wraplength=320, justify="left", anchor="w").pack(fill="x", padx=14, pady=(2, 6))
    botoes = ctk.CTkFrame(toast, fg_color="transparent")
    botoes.pack(fill="x", padx=10, pady=(0, 10))

    def fechar():
        if toast in _toasts:
            _toasts.remove(toast)
        try:
            toast.destroy()
        except tk.TclError:
            pass
        _reposicionar_toasts()

    if acao:
        ctk.CTkButton(botoes, text=texto_acao, width=90, height=28, command=lambda: (fechar(), acao())).pack(side="right", padx=(6, 0))
    ctk.CTkButton(botoes, text="Fechar", width=70, height=28, fg_color="transparent", border_width=1,
                  text_color=cor_par("texto"), command=fechar).pack(side="right")
    _toasts.append(toast)
    _reposicionar_toasts()
    toast.after(duracao_ms, fechar)

def _reposicionar_toasts():
    deslocamento = 20
    for toast in reversed(_toasts):
        try:
            toast.update_idletasks()
            escala = ctk.ScalingTracker.get_widget_scaling(toast)
            toast.place(relx=1.0, rely=1.0, x=-20, y=-deslocamento, anchor="se")
            toast.lift()
            deslocamento += toast.winfo_reqheight() / escala + 10
        except tk.TclError:
            continue
