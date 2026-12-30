import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import StringVar, BooleanVar, Text, Entry, filedialog, messagebox, simpledialog

# Os arquivos de dados (config.json, profiles.json, candidaturas.db...) ficam ao lado do script/executável,
# independentemente da pasta de onde o programa foi iniciado.
BASE_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
# No modo demonstração (--demo), tudo roda numa pasta temporária, com dados fictícios e sem internet
MODO_DEMO = "--demo" in sys.argv
PASTA_DE_DADOS = tempfile.mkdtemp(prefix="autocandidato_demo_") if MODO_DEMO else BASE_DIR
os.chdir(PASTA_DE_DADOS)
ICONE = os.path.join(BASE_DIR, "assets", "autocandidato.ico")
ARQUIVO_LOG_EXECUCAO = os.path.join(PASTA_DE_DADOS, "autocandidato.log")


def _redirecionar_saida_sem_console():
    """Aberto pelo atalho (pythonw.exe) não há console: mensagens e erros vão para autocandidato.log. Quando ele passa de 1 MB, o da vez
    anterior fica em autocandidato.log.1. Antes ele era apagado, e em 06/11/2026 isso levou junto o motivo da falha do post de 05/11."""
    from modules.utils import girar_log, sem_destino  # Import local: os outros módulos só vêm depois que a saída já vai para o log
    if sys.stdout is not None and sys.stderr is not None and not sem_destino(sys.stdout):  # Só o stdout no NUL conta: o motor tem o stdout no cano e o stderr no NUL
        return
    girar_log(ARQUIVO_LOG_EXECUCAO)
    grande = os.path.exists(ARQUIVO_LOG_EXECUCAO) and os.path.getsize(ARQUIVO_LOG_EXECUCAO) > 1_000_000  # Não deu para girar: começa um novo
    arquivo = open(ARQUIVO_LOG_EXECUCAO, "w" if grande else "a", encoding="utf-8", buffering=1)
    # O guardião e a conferência abrem o app com a saída no NUL: sem isto ele passava dias sem escrever no log (e sem guardar os erros)
    sys.stdout = arquivo if sem_destino(sys.stdout) else sys.stdout
    sys.stderr = arquivo if sem_destino(sys.stderr) else sys.stderr

if "--guardiao" in sys.argv:  # No executável gerado, o guardião é o mesmo .exe: ele só espera o app (ou confere se está aberto), sem
    # janela. Vem antes do log: com o autocandidato.log preso pelo guardião, o app que abre não consegue girar o log de mais de 1 MB
    from modules import guardiao
    sys.exit(guardiao.main(sys.argv[sys.argv.index("--guardiao") + 1:]))

_redirecionar_saida_sem_console()
if "--limpar-ao-desinstalar" in sys.argv:  # O desinstalador chama o .exe assim: tira o atalho e as tarefas do Windows que apontam para ele
    from modules import inicio_windows
    print(f"Desinstalação: tirei {', '.join(inicio_windows.limpar_ao_desinstalar()) or 'nada'}.")
    sys.exit(0)
if "--conferir-pacotes" in sys.argv:  # O gerador do instalador confere o executável assim, antes de montar o instalador
    from modules import diagnostico
    sys.exit(diagnostico.conferir_pacotes(sys.argv[sys.argv.index("--conferir-pacotes") + 1]))
if "--motor" in sys.argv:  # O motor em processo próprio (Configurações > Geral): sem janela, ele recebe os pedidos da janela pelo cano
    from modules import motor_separado as _motor_separado
    _motor_separado.principal()
if __name__ == "__main__" and not MODO_DEMO:  # Antes das bibliotecas grandes: se uma delas não abrir, a conferência abre o app de novo
    from modules import guardiao
    guardiao.marcar_pedido_de_abertura(BASE_DIR, sys.argv)

import customtkinter as ctk

import modules.apagar_dados as apagar_dados
import modules.automacoes as automacoes
import modules.atalho_global as atalho_global
import modules.bandeja as bandeja
import modules.busca_gui as busca_gui
import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.central_gui as central_gui
import modules.inicio_windows as inicio_windows
import modules.injetor_teclado as injetor_teclado
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.empresas_gui as empresas_gui
import modules.gmail_oauth as gmail_oauth
import modules.ia_processing as ia_proc
import modules.laboratorio_ia as laboratorio_ia
import modules.linkedin_automacao as linkedin_automacao
import modules.logs_gui as logs_gui
import modules.motor as motor
import modules.motor_separado as motor_separado
import modules.novas_funcoes_gui as novas_funcoes_gui
import modules.modo_demo as modo_demo
import modules.painel_da_busca as painel_da_busca
import modules.versao_nova as versao_nova
import modules.profile_manager as profile_mgr
import modules.relatorios as relatorios
import modules.robo_gui as robo_gui
import modules.telegram_bot as telegram_bot
import modules.ui_tema as tema
import modules.utils as utils
import modules.vagas_whatsapp as vagas_whatsapp
import modules.whatsapp_automation as whatsapp_auto
import modules.whatsapp_gui as whatsapp_gui
import modules.diagnostico as diagnostico

if MODO_DEMO:
    modo_demo.criar_arquivos(PASTA_DE_DADOS)
    modo_demo.bloquear()

APP_NOME = "AutoCandidato"
APP_VERSAO = "5.0.69"
utils.APP_VERSAO = APP_VERSAO

# (chave, texto no menu, título da página)
PAGINAS = [
    ("inicio", "🏠  Início", "Início"),
    ("novas", "✨  Novas funções", "Novas funções"),
    ("candidaturas", "📊  Candidaturas", "Candidaturas"),
    ("vaga", "🔎  Analisar vaga", "Analisar vaga"),
    ("manual", "📧  Envio manual", "Envio manual"),
    ("whatsapp", "💬  WhatsApp", "WhatsApp: vagas automáticas"),
    ("empresas", "🏢  Empresas", "Empresas"),
    ("modelos", "📝  Modelos de e-mail", "Modelos de e-mail"),
    ("bloqueados", "🚫  Bloqueados", "E-mails bloqueados"),
    ("historico", "🕑  Histórico", "Histórico de envios"),
    ("perfis", "👤  Perfis", "Perfis de envio"),
    ("logs", "📜  Logs", "Logs do sistema"),
    ("config", "🔧  Configurações", "Configurações"),
]
TITULOS = {chave: titulo for chave, _, titulo in PAGINAS}
TEXTOS_MENU = {chave: texto for chave, texto, _ in PAGINAS}

_paginas = {}
_botoes_menu = {}
_ui = {}


# --- Navegação ---
def mostrar_pagina(chave):
    for frame in _paginas.values():
        frame.grid_remove()
    _paginas[chave].grid()
    _paginas[chave].focus_set()  # Tira o foco de campos da página anterior (agora escondidos)
    _ui["pagina_atual"] = chave
    for nome, botao in _botoes_menu.items():
        botao.configure(fg_color=tema.cor_par("nav_ativo") if nome == chave else "transparent")
    _ui["titulo"].configure(text=TITULOS[chave])
    if chave == "candidaturas":
        cand_gui.atualizar()
    elif chave == "inicio":
        central_gui.atualizar(em_segundo_plano=True)
    elif chave == "empresas":
        empresas_gui.atualizar()
    elif chave == "logs":
        logs_gui.atualizar()
    elif chave == "historico":
        email_mgr.popular_historico_envios()
    elif chave == "whatsapp":
        whatsapp_gui.atualizar()
    elif chave == "config":
        _ui["montar_aba"](_ui["abas_config"].get())  # Se a aba ainda não foi montada (o app acabou de abrir), monta agora
    elif chave == "novas":
        novas_funcoes_gui.preparar_aos_poucos()  # Se o app ainda não terminou de montar a lista, ela aparece aos poucos, sem travar
        novas_funcoes_gui.marcar_como_vista(APP_VERSAO)
        _botoes_menu["novas"].configure(text=TEXTOS_MENU["novas"])  # Tira o "• novo"

def procurar_funcao(evento=None):
    """A lupa do topo, em todas as páginas: ao escrever, a aba Novas funções abre só com o que combina (Enter abre a primeira)."""
    texto = _ui["busca"].get()
    if texto == _ui.get("busca_anterior", ""):  # Tab, setas e Shift soltam teclas sem mudar o texto
        return
    _ui["busca_anterior"] = texto
    if _ui.get("pagina_atual") != "novas":
        if not texto.strip():
            return
        mostrar_pagina("novas")
        _ui["busca"].focus_set()  # Trocar de página tira o foco do campo
    novas_funcoes_gui.preparar()  # A lupa mostra o resultado já: termina a montagem agora, se faltar (quase sempre já está pronta)
    novas_funcoes_gui.filtrar(texto)

def _procurar_depois_da_pausa(evento=None):
    """A lupa espera uma pausa de 150 ms na digitação antes de filtrar: cada tecla refaz o desenho de uma lista grande."""
    busca = _ui["busca"]
    if _ui.get("busca_espera"):
        busca.after_cancel(_ui["busca_espera"])
    _ui["busca_espera"] = busca.after(150, procurar_funcao)

def _abrir_a_primeira_da_busca(evento=None):
    procurar_funcao()  # Sem esperar a pausa: o Enter vale para o que está escrito agora
    novas_funcoes_gui.abrir_primeira()

def limpar_busca(evento=None):
    _ui["busca"].delete(0, "end")
    procurar_funcao()

def abrir_configuracao(aba):
    """Vai para as Configurações já na aba pedida (usado pela aba Novas funções)."""
    mostrar_pagina("config")
    _ui["montar_aba"](aba)
    _ui["abas_config"].set(aba)

def atualizar_badge_candidaturas(followups_pendentes):
    texto = TEXTOS_MENU["candidaturas"] + (f"   •  {followups_pendentes}" if followups_pendentes else "")
    _botoes_menu["candidaturas"].configure(text=texto)

def mudar_tema(nome_modo):
    tema.aplicar_modo(nome_modo)
    config_mgr.definir_valor("tema", nome_modo)
    if _ui.get("seletor_tema") and _ui["seletor_tema"].get() != nome_modo:
        _ui["seletor_tema"].set(nome_modo)


# --- Estrutura da janela ---
def criar_menu_lateral(root):
    menu = ctk.CTkFrame(root, width=230, corner_radius=0, fg_color=tema.cor_par("sidebar"))
    menu.grid(row=0, column=0, sticky="nsw")
    menu.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(menu, text=APP_NOME, font=tema.fonte(22, True), anchor="w").grid(row=0, column=0, sticky="ew", padx=20, pady=(22, 0))
    rotulo_versao = ctk.CTkLabel(menu, text=f"v{APP_VERSAO}  •  🔄 procurar atualização", font=tema.fonte(11),
                                 text_color=tema.cor_par("texto_secundario"), anchor="w")
    rotulo_versao.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 16))
    rotulo_versao.bind("<Button-1>", lambda _evento: _procurar_atualizacao(root))

    for linha, (chave, texto, _) in enumerate(PAGINAS, start=2):  # Mais baixos que antes: com a aba nova, o menu ainda cabe numa tela de 768 px
        botao = ctk.CTkButton(menu, text=texto + novas_funcoes_gui.selo(chave, APP_VERSAO), anchor="w", height=34, corner_radius=8, fg_color="transparent",
                              text_color=tema.cor_par("texto"), hover_color=tema.cor_par("nav_ativo"), font=tema.fonte(14),
                              command=lambda c=chave: mostrar_pagina(c))
        botao.grid(row=linha, column=0, sticky="ew", padx=12, pady=1)
        _botoes_menu[chave] = botao

    proxima = len(PAGINAS) + 2
    menu.grid_rowconfigure(proxima, weight=1)
    ctk.CTkLabel(menu, text="Perfil ativo", font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"), anchor="w").grid(
        row=proxima + 1, column=0, sticky="ew", padx=20)
    combo_perfil = ctk.CTkOptionMenu(menu, values=[""], dynamic_resizing=False,
                                     command=lambda valor: profile_mgr.on_profile_selected_gui(new_profile_name=valor))
    combo_perfil.grid(row=proxima + 2, column=0, sticky="ew", padx=16, pady=(2, 12))
    ctk.CTkLabel(menu, text="Tema", font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"), anchor="w").grid(
        row=proxima + 3, column=0, sticky="ew", padx=20)
    seletor = ctk.CTkSegmentedButton(menu, values=list(tema.MODOS), command=mudar_tema)
    seletor.set(config_mgr.get_config().get("tema", "Sistema"))
    seletor.grid(row=proxima + 4, column=0, sticky="ew", padx=16, pady=(2, 20))
    _ui["seletor_tema"] = seletor
    return combo_perfil

def criar_area_conteudo(root):
    area = ctk.CTkFrame(root, fg_color="transparent")
    area.grid(row=0, column=1, sticky="nsew", padx=20, pady=(14, 10))
    area.grid_columnconfigure(0, weight=1)
    area.grid_rowconfigure(1, weight=1)

    cabecalho = ctk.CTkFrame(area, fg_color="transparent")
    cabecalho.grid(row=0, column=0, sticky="ew", pady=(0, 10))
    _ui["titulo"] = ctk.CTkLabel(cabecalho, text="", font=tema.fonte(24, True))
    _ui["titulo"].pack(side="left")
    curriculo_var = StringVar(master=root)
    ctk.CTkLabel(cabecalho, textvariable=curriculo_var, text_color=tema.cor_par("texto_secundario"), font=tema.fonte(12)).pack(side="right")
    busca = _ui["busca"] = ctk.CTkEntry(cabecalho, placeholder_text="🔎  Procurar função...", width=220)
    busca.pack(side="right", padx=(0, 14))
    busca.bind("<KeyRelease>", _procurar_depois_da_pausa)
    busca.bind("<Return>", _abrir_a_primeira_da_busca)
    busca.bind("<Escape>", limpar_busca)

    container = ctk.CTkFrame(area, fg_color="transparent")
    container.grid(row=1, column=0, sticky="nsew")
    container.grid_columnconfigure(0, weight=1)
    container.grid_rowconfigure(0, weight=1)

    # Painel de log recolhível
    painel_log = ctk.CTkFrame(area, corner_radius=10)
    painel_log.grid(row=2, column=0, sticky="ew", pady=(10, 0))
    painel_log.grid_columnconfigure(0, weight=1)
    topo_log = ctk.CTkFrame(painel_log, fg_color="transparent")
    topo_log.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 2))
    ctk.CTkLabel(topo_log, text="Log de atividades", font=tema.fonte(12, True)).pack(side="left")
    log_widget = ctk.CTkTextbox(painel_log, height=80, wrap="word", state="disabled", font=ctk.CTkFont(family="Consolas", size=12))
    log_widget.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 10))

    def alternar_log():
        if log_widget.winfo_ismapped():
            log_widget.grid_remove()
            botao_log.configure(text="▸ Mostrar")
        else:
            log_widget.grid()
            botao_log.configure(text="▾ Ocultar")
    botao_log = ctk.CTkButton(topo_log, text="▾ Ocultar", width=80, height=24, fg_color="transparent",
                              text_color=tema.cor_par("texto_secundario"), hover_color=tema.cor_par("nav_ativo"), command=alternar_log)
    botao_log.pack(side="right")
    utils.configurar_log_widget(log_widget)
    return container, curriculo_var

def _nova_pagina(container, chave):
    pagina = ctk.CTkFrame(container, fg_color="transparent")
    pagina.grid(row=0, column=0, sticky="nsew")
    pagina.grid_remove()
    _paginas[chave] = pagina
    return pagina


# --- Páginas ---
def criar_pagina_vaga(pagina, root):
    abas = ctk.CTkTabview(pagina, corner_radius=12)
    abas.pack(fill="both", expand=True)

    aba_img = abas.add("Imagem (IA)")
    tema.texto_ajuda(aba_img, "Carregue o print ou cartaz da vaga: a IA lê o texto, resume a vaga e encontra e-mail e telefone. "
                              "Depois é só revisar a mensagem (com nota de compatibilidade e carta sob medida) e enviar.").pack(fill="x", padx=8, pady=(4, 8))
    linha = ctk.CTkFrame(aba_img, fg_color="transparent")
    linha.pack(fill="x", padx=8)
    btn_processar = ctk.CTkButton(linha, text="🖼  Carregar imagem da vaga", height=40, width=240, command=ia_proc.analisar_imagem_vaga_gui)
    btn_processar.pack(side="left")
    btn_colar = ctk.CTkButton(linha, text="📋  Colar imagem (Ctrl+V)", height=40, width=210, fg_color="transparent", border_width=1,
                              text_color=tema.cor_par("texto"), command=ia_proc.colar_vaga_gui)
    btn_colar.pack(side="left", padx=(8, 0))
    label_status = ctk.CTkLabel(linha, text="Aguardando imagem... (copie a imagem no WhatsApp e aperte Ctrl+V aqui)",
                                text_color=tema.cor_par("texto_secundario"))
    label_status.pack(side="left", padx=12)
    text_area = ctk.CTkTextbox(aba_img, wrap="word", state="disabled", font=ctk.CTkFont(family="Consolas", size=12))
    text_area.pack(fill="both", expand=True, padx=8, pady=8)
    botoes = ctk.CTkFrame(aba_img, fg_color="transparent")
    botoes.pack(fill="x", padx=8, pady=(0, 6))
    btn_copiar = ctk.CTkButton(botoes, text="Copiar texto", width=130, state="disabled", fg_color="transparent", border_width=1,
                               text_color=tema.cor_par("texto"), command=ia_proc.copiar_texto_analise_imagem)
    btn_copiar.pack(side="left")
    btn_whatsapp = ctk.CTkButton(botoes, text="📱 Enviar pelo WhatsApp", width=190, state="disabled", fg_color="transparent",
                                 border_width=1, text_color=tema.cor_par("texto"))
    btn_whatsapp.pack(side="right", padx=(8, 0))
    btn_email = ctk.CTkButton(botoes, text="📧 Revisar e enviar e-mail", width=200, state="disabled")
    btn_email.pack(side="right")

    aba_ocr = abas.add("Arquivo / OCR")
    tema.texto_ajuda(aba_ocr, "Selecione uma imagem ou um arquivo .txt com a descrição da vaga. Sem a API Key da IA (Gemini ou Claude), a imagem "
                              "é lida com OCR (Tesseract) e os contatos são encontrados automaticamente.").pack(fill="x", padx=8, pady=(4, 12))
    ctk.CTkButton(aba_ocr, text="📁  Selecionar e processar arquivo", height=40, width=260,
                  command=ia_proc.processar_arquivo_ocr_gui_agora).pack(anchor="w", padx=8)
    tema.texto_ajuda(aba_ocr, "Vaga mandada por áudio? Escolha o arquivo (.ogg, .opus, .mp3, .m4a ou .wav): a IA transcreve e o texto vai para "
                              "a aba 'Texto colado', para você conferir e-mail e telefone antes de processar.").pack(fill="x", padx=8, pady=(16, 6))
    ctk.CTkButton(aba_ocr, text="🎤  Transcrever áudio da vaga", height=40, width=260,
                  command=ia_proc.transcrever_audio_vaga_gui).pack(anchor="w", padx=8)

    aba_texto = abas.add("Texto colado")
    tema.texto_ajuda(aba_texto, "Cole o texto da vaga (LinkedIn, site da empresa, e-mail...).").pack(fill="x", padx=8, pady=(4, 8))
    text_area_colar = ctk.CTkTextbox(aba_texto, wrap="word")
    text_area_colar.pack(fill="both", expand=True, padx=8)
    btn_processar_texto = ctk.CTkButton(aba_texto, text="📋  Processar texto colado", height=40, width=240,
                                        command=ia_proc.processar_texto_colado_gui)
    btn_processar_texto.pack(anchor="e", padx=8, pady=8)

    ia_proc.set_gui_refs(root=root, abas_vaga=abas, text_area_analise_img=text_area, label_status_analise_img=label_status,
                         btn_processar_analise_img=btn_processar, btn_colar_analise_img=btn_colar, btn_copiar_texto_analise_img=btn_copiar,
                         btn_enviar_email_analise_img=btn_email, btn_abrir_whatsapp_analise_img=btn_whatsapp,
                         text_area_colar=text_area_colar, btn_processar_texto=btn_processar_texto)
    root.bind_all("<Control-f>", lambda e: busca_gui.abrir(root))
    root.bind_all("<Control-v>", _ao_apertar_ctrl_v)
    root.bind_all("<Control-V>", _ao_apertar_ctrl_v)  # Com o Caps Lock ligado

def _ao_apertar_ctrl_v(event):
    """Ctrl+V na página 'Analisar vaga' analisa a imagem (ou o texto) copiado, sem precisar salvar o arquivo.
    Dentro de um campo de texto o texto é colado normalmente; só a imagem é tratada à parte."""
    if _ui.get("pagina_atual") != "vaga":
        return None
    widget = event.widget
    em_campo_de_texto = isinstance(widget, (Text, Entry)) and str(widget.cget("state")) == "normal"
    return "break" if ia_proc.colar_vaga_gui(so_imagem=em_campo_de_texto) else None

def criar_pagina_manual(pagina):
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(4, weight=1)
    ctk.CTkLabel(pagina, text="E-mails dos recrutadores (separe por vírgula, espaço ou ponto e vírgula)", anchor="w").grid(row=0, column=0, sticky="ew")
    linha_emails = ctk.CTkFrame(pagina, fg_color="transparent")
    linha_emails.grid(row=1, column=0, sticky="ew", pady=(2, 10))
    entry_email = ctk.CTkEntry(linha_emails, placeholder_text="rh@empresa.com.br, vagas@outraempresa.com", height=34)
    entry_email.pack(side="left", fill="x", expand=True)
    entry_email.bind("<KeyRelease>", email_mgr.atualizar_contador_emails_gui_agora)
    label_contador = ctk.CTkLabel(linha_emails, text="E-mails válidos: 0", width=190, anchor="e", text_color=tema.cor_par("texto_secundario"))
    label_contador.pack(side="right")

    linha = ctk.CTkFrame(pagina, fg_color="transparent")
    linha.grid(row=2, column=0, sticky="ew")
    linha.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(linha, text="Assunto (aceita {seu_nome_completo} e {seu_primeiro_nome})", anchor="w").grid(row=0, column=0, sticky="ew")
    ctk.CTkLabel(linha, text="Modelo de e-mail", anchor="w").grid(row=0, column=1, sticky="ew", padx=(12, 0))
    entry_assunto = ctk.CTkEntry(linha, height=34)
    entry_assunto.insert(0, "Candidatura para Vaga - {seu_nome_completo}")
    entry_assunto.grid(row=1, column=0, sticky="ew")
    # Começa vazio para que o modelo padrão seja selecionado (e copiado para o corpo) ao carregar os modelos
    combo_modelo = ctk.CTkOptionMenu(linha, variable=StringVar(master=linha, value=""), values=[email_mgr.MENSAGEM_PERSONALIZADA],
                                     width=260, dynamic_resizing=False, command=email_mgr.on_modelo_manual_selected)
    combo_modelo.grid(row=1, column=1, padx=(12, 0))

    cabecalho_corpo = ctk.CTkFrame(pagina, fg_color="transparent")
    cabecalho_corpo.grid(row=3, column=0, sticky="ew", pady=(12, 2))
    ctk.CTkLabel(cabecalho_corpo, text="Corpo do e-mail (preenchido pelo modelo; edite à vontade)").pack(side="left")
    btn_sugerir = ctk.CTkButton(cabecalho_corpo, text="💡 Melhorar com IA", width=150, fg_color="transparent", border_width=1,
                                text_color=tema.cor_par("texto"), command=ia_proc.pedir_sugestao_ia_manual_gui)
    btn_sugerir.pack(side="right")
    text_mensagem = ctk.CTkTextbox(pagina, wrap="word")
    text_mensagem.grid(row=4, column=0, sticky="nsew")

    rodape = ctk.CTkFrame(pagina, fg_color="transparent")
    rodape.grid(row=5, column=0, sticky="ew", pady=(10, 0))
    entry_telefone = ctk.CTkEntry(rodape, placeholder_text="WhatsApp do recrutador (opcional)", width=240, height=36)
    entry_telefone.pack(side="left")
    ctk.CTkButton(rodape, text="📱 Enviar pelo WhatsApp", width=190, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"),
                  command=lambda: whatsapp_gui.confirmar_envio_pelo_whatsapp(entry_telefone.get(), origem="Envio manual")).pack(side="left", padx=8)
    btn_enviar = ctk.CTkButton(rodape, text="📧  Enviar currículo(s)", width=220, height=40, font=tema.fonte(14, True),
                               command=email_mgr.enviar_manual_gui_agora)
    btn_enviar.pack(side="right")

    email_mgr.set_gui_refs(entry_email_manual=entry_email, label_contador_emails=label_contador, entry_assunto_manual=entry_assunto,
                           combo_selecionar_modelo_manual=combo_modelo, text_mensagem_manual=text_mensagem, btn_enviar_manual=btn_enviar)
    ia_proc.set_gui_refs(text_mensagem_manual=text_mensagem, btn_sugerir_ia_manual=btn_sugerir)

def criar_pagina_modelos(pagina):
    pagina.grid_columnconfigure(1, weight=1)
    pagina.grid_rowconfigure(0, weight=1)
    lista = ctk.CTkFrame(pagina, corner_radius=12)
    lista.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
    tema.titulo_secao(lista, "Modelos salvos").pack(fill="x", padx=14, pady=(12, 6))
    lb_modelos = tema.criar_listbox(lista, altura=14, width=28)
    lb_modelos.pack(fill="both", expand=True, padx=14)
    lb_modelos.bind("<<ListboxSelect>>", email_mgr.carregar_modelo_selecionado_para_edicao)
    botoes = ctk.CTkFrame(lista, fg_color="transparent")
    botoes.pack(fill="x", padx=14, pady=12)
    ctk.CTkButton(botoes, text="Novo", width=90, command=email_mgr.limpar_formulario_modelo).pack(side="left")
    ctk.CTkButton(botoes, text="Excluir", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("erro"),
                  border_color=tema.cor_par("erro"), command=email_mgr.excluir_modelo_selecionado_gui).pack(side="right")
    ctk.CTkButton(lista, text="Duplicar", fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=email_mgr.duplicar_modelo_selecionado_gui).pack(fill="x", padx=14, pady=(0, 12))

    editor = ctk.CTkFrame(pagina, corner_radius=12)
    editor.grid(row=0, column=1, sticky="nsew")
    editor.grid_columnconfigure(0, weight=1)
    editor.grid_rowconfigure(4, weight=1)
    ctk.CTkLabel(editor, text="Nome do modelo", anchor="w").grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 2))
    entry_nome_var = StringVar(master=editor)
    entry_nome = ctk.CTkEntry(editor, textvariable=entry_nome_var)
    entry_nome.grid(row=1, column=0, sticky="ew", padx=16)
    ctk.CTkLabel(editor, text="Corpo do e-mail", anchor="w").grid(row=2, column=0, sticky="ew", padx=16, pady=(12, 0))
    tema.texto_ajuda(editor, "Placeholders: {seu_nome_completo}, {seu_primeiro_nome}, {nome_empresa}, {nome_vaga}, {principais_habilidades}... "
                             "No modelo 'Follow-up' use também {data_envio} e {descricao_vaga}.").grid(row=3, column=0, sticky="ew", padx=16)
    text_corpo = ctk.CTkTextbox(editor, wrap="word")
    text_corpo.grid(row=4, column=0, sticky="nsew", padx=16, pady=8)
    ctk.CTkButton(editor, text="💾  Salvar modelo", height=38, command=email_mgr.salvar_modelo_atual_gui).grid(row=5, column=0, sticky="e", padx=16, pady=(0, 14))
    email_mgr.set_gui_refs(lb_modelos=lb_modelos, entry_nome_modelo_var=entry_nome_var, text_corpo_modelo=text_corpo, entry_nome_modelo=entry_nome)

def criar_pagina_bloqueados(pagina):
    card = ctk.CTkFrame(pagina, corner_radius=12)
    card.pack(fill="both", expand=True)
    tema.texto_ajuda(card, "Endereços que nunca receberão currículos. Use '@dominio.com' para bloquear um domínio inteiro.").pack(fill="x", padx=16, pady=(14, 8))
    lb_bloqueados = tema.criar_listbox(card, altura=12)
    lb_bloqueados.pack(fill="both", expand=True, padx=16)
    linha = ctk.CTkFrame(card, fg_color="transparent")
    linha.pack(fill="x", padx=16, pady=14)
    entry_var = StringVar(master=linha)
    entrada = ctk.CTkEntry(linha, textvariable=entry_var, height=34)
    entrada.pack(side="left", fill="x", expand=True)
    entrada.bind("<Return>", lambda e: email_mgr.adicionar_email_bloqueado_gui())
    ctk.CTkButton(linha, text="Adicionar", width=110, height=34, command=email_mgr.adicionar_email_bloqueado_gui).pack(side="left", padx=8)
    ctk.CTkButton(linha, text="Remover selecionado", width=160, height=34, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=email_mgr.remover_email_bloqueado_gui).pack(side="left")
    email_mgr.set_gui_refs(lb_blocked_emails=lb_bloqueados, entry_add_blocked_email_var=entry_var)

def criar_pagina_historico(pagina):
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(2, weight=1)
    topo = ctk.CTkFrame(pagina, fg_color="transparent")
    topo.grid(row=0, column=0, sticky="ew")
    ctk.CTkButton(topo, text="Atualizar", width=100, command=email_mgr.popular_historico_envios).pack(side="left")
    ctk.CTkButton(topo, text="Exportar CSV (Excel)", width=170, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=email_mgr.exportar_historico_csv).pack(side="left", padx=8)
    filtro_var = StringVar(master=topo)
    entrada = ctk.CTkEntry(topo, textvariable=filtro_var, width=260)
    entrada.pack(side="right")
    entrada.bind("<KeyRelease>", email_mgr.popular_historico_envios)
    ctk.CTkLabel(topo, text="🔎 Filtrar:").pack(side="right", padx=6)
    label_resumo = ctk.CTkLabel(pagina, text="", anchor="w", text_color=tema.cor_par("texto_secundario"))
    label_resumo.grid(row=1, column=0, sticky="ew", pady=6)
    colunas = {"Data/Hora": 140, "Destinatário": 210, "Assunto": 260, "Modelo Usado": 150, "Status": 140, "Perfil": 110}
    frame_tabela, tree = tema.criar_tabela(pagina, colunas)
    frame_tabela.grid(row=2, column=0, sticky="nsew")
    email_mgr.set_gui_refs(tree_hist_envios=tree, filtro_hist_var=filtro_var, label_resumo_hist=label_resumo)

def criar_pagina_config(pagina):
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(0, weight=1)
    abas = _ui["abas_config"] = ctk.CTkTabview(pagina, corner_radius=12)
    abas.grid(row=0, column=0, sticky="nsew")
    rolagens = {}
    for nome, secoes in config_mgr.ABAS_CONFIG.items():
        aba = abas.add(nome)
        aba.grid_columnconfigure(0, weight=1)
        aba.grid_rowconfigure(0, weight=1)
        rolagem = ctk.CTkScrollableFrame(aba, fg_color="transparent")
        rolagem.grid(row=0, column=0, sticky="nsew")
        rolagem.grid_columnconfigure(0, weight=1)
        rolagens.update({secao: rolagem for secao in secoes})
    criar_aba_backups(abas.add("Backups"))
    criar_chave_abrir_com_windows(rolagens["Geral"])
    variaveis = {}
    testes_de_chave = {"gemini_api_key": ("Testar", config_mgr.testar_api_gemini_gui), "anthropic_api_key": ("Testar", config_mgr.testar_api_claude_gui),
                       "gmail_oauth_client_id": ("Desconectar", lambda: desconectar_gmail(pagina)),
                       "gmail_oauth_client_secret": ("Conectar", lambda: conectar_gmail(pagina, variaveis)),
                       "linkedin_auto_ativo": ("Entrar", abrir_login_do_linkedin), "post_publicar_por": ("Trocar de conta", trocar_conta_do_linkedin),
                       "assinatura_email": ("Ver como fica", lambda: ver_assinatura(variaveis)),
                       "robo_responder_sozinho": ("Ver o que fez", lambda: robo_gui.abrir_historico(pagina.winfo_toplevel(), cand_gui.abrir_respostas)),
                       "telegram_token": ("Testar", lambda: testar_telegram(variaveis)),
                       "telegram_chat_id": ("Descobrir", lambda: descobrir_chat_do_telegram(variaveis))}

    config_mgr.set_config_entries_ref(variaveis)  # É o mesmo dicionário: as abas montadas depois entram nele sozinhas

    def construir_aba(secoes_da_aba):
        """Os campos de uma aba, uma seção por passo. A abertura do app não espera por eles: cada lista de opções refaz o desenho da página inteira."""
        for indice, (secao, campos) in enumerate(config_mgr.SECOES_CONFIG):
            if secao not in secoes_da_aba:
                continue
            cfg = config_mgr.get_config()
            rolagem = rolagens[secao]
            tema.titulo_secao(rolagem, secao).grid(row=indice * 2, column=0, sticky="ew", pady=(14 if indice else 0, 6))
            card = ctk.CTkFrame(rolagem, corner_radius=12)
            card.grid(row=indice * 2 + 1, column=0, sticky="ew")
            card.grid_columnconfigure(0, minsize=380)  # Mesma largura de rótulo em todas as seções
            card.grid_columnconfigure(1, weight=1)
            for linha, (chave, rotulo, tipo, opcoes) in enumerate(campos):
                ctk.CTkLabel(card, text=rotulo, anchor="w").grid(row=linha, column=0, sticky="w", padx=16, pady=6)
                valor = cfg.get(chave, config_mgr.DEFAULT_CONFIG.get(chave, ""))
                if tipo == "bool":
                    var = BooleanVar(master=card, value=bool(valor))
                    ctk.CTkSwitch(card, text="", variable=var, onvalue=True, offvalue=False).grid(row=linha, column=1, sticky="w", padx=8, pady=6)
                elif tipo == "escolha":
                    var = StringVar(master=card, value=str(valor))
                    ctk.CTkOptionMenu(card, variable=var, values=opcoes, width=160).grid(row=linha, column=1, sticky="w", padx=8, pady=6)
                else:
                    var = StringVar(master=card, value=str(valor))
                    ctk.CTkEntry(card, textvariable=var, width=120 if tipo == "int" else 420, show="•" if tipo == "segredo" else "").grid(
                        row=linha, column=1, sticky="w" if tipo == "int" else "ew", padx=8, pady=6)
                variaveis[chave] = var
                if tipo == "caminho":
                    ctk.CTkButton(card, text="Procurar...", width=100, command=lambda k=chave, v=var: config_mgr.selecionar_caminho_config(k, v)).grid(
                        row=linha, column=2, padx=(0, 16), pady=6)
                elif chave in testes_de_chave:
                    ctk.CTkButton(card, text=testes_de_chave[chave][0], width=130 if len(testes_de_chave[chave][0]) > 10 else 100,  # 'Trocar de conta' cabe
                                  command=testes_de_chave[chave][1]).grid(row=linha, column=2, padx=(0, 16), pady=6)
            yield

    geradores = {nome: construir_aba(secoes) for nome, secoes in config_mgr.ABAS_CONFIG.items()}
    pendentes = list(geradores.values())

    def montar_aba(nome):
        """Termina agora de montar uma aba (quando ela é aberta, ou quando as Configurações são abertas nela). Já montada, não faz nada."""
        for _ in geradores.get(nome, ()):
            pass

    def passo():
        limite = time.perf_counter() + 0.03
        while pendentes and time.perf_counter() < limite:
            try:
                next(pendentes[0])
            except StopIteration:
                pendentes.pop(0)
        if pendentes:
            try:
                pagina.after(15, passo)
            except tk.TclError:
                pass  # A janela foi fechada

    abas.configure(command=lambda: montar_aba(abas.get()))
    _ui["montar_aba"] = montar_aba
    pagina.after(2500, passo)  # As abas que ninguém abriu são montadas aos poucos, logo depois que o app abre

    barra = ctk.CTkFrame(pagina, fg_color="transparent")
    barra.grid(row=1, column=0, sticky="ew", pady=(10, 0))
    tema.texto_ajuda(barra, "As chaves e senhas ficam no Gerenciador de Credenciais do Windows, não no config.json (as variáveis de ambiente "
                            "GEMINI_API_KEY e ANTHROPIC_API_KEY também valem).").pack(side="left")
    ctk.CTkButton(barra, text="💾  Salvar configurações", width=200, height=38,
                  command=lambda: config_mgr.salvar_configuracoes_gui(
                      on_profile_selected_callback=profile_mgr.on_profile_selected_gui,
                      popular_historico_callback=email_mgr.popular_historico_envios,
                      ao_mudar_tema=mudar_tema)).pack(side="right")
    ctk.CTkButton(barra, text="🩺  Verificar o sistema", width=180, height=38, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=lambda: mostrar_verificacao_do_sistema(pagina)).pack(side="right", padx=8)

def testar_telegram(variaveis):
    token, chat_id = variaveis["telegram_token"].get().strip(), variaveis["telegram_chat_id"].get().strip()
    if not token or not chat_id:
        messagebox.showinfo("Telegram", "Preencha o token do bot e o chat_id (o botão Descobrir acha o chat_id).")
        return

    def _testar():
        ok, texto = telegram_bot.testar(token, chat_id)
        utils.na_ui(messagebox.showinfo if ok else messagebox.showerror, "Telegram", texto)
    utils.executar_em_thread(_testar)

def descobrir_chat_do_telegram(variaveis):
    """Você manda qualquer mensagem (por exemplo, /start) para o seu bot; o app acha a conversa e preenche o chat_id."""
    token = variaveis["telegram_token"].get().strip()
    if not token:
        messagebox.showinfo("Telegram", "Primeiro crie o bot com o @BotFather no Telegram e cole o token no campo acima.")
        return

    def _descobrir():
        try:
            achado = telegram_bot.descobrir_chat(token)
        except telegram_bot.ErroTelegram as e:
            utils.na_ui(messagebox.showerror, "Telegram", f"Não deu certo: {e}.")
            return
        if not achado:
            utils.na_ui(messagebox.showinfo, "Telegram", "Nenhuma mensagem para o bot ainda. No celular, abra o seu bot, mande /start e clique em Descobrir de novo.")
            return
        utils.na_ui(_preencher, *achado)

    def _preencher(chat_id, nome):
        variaveis["telegram_chat_id"].set(chat_id)
        messagebox.showinfo("Telegram", f"Achei a conversa de {nome}. Clique em Salvar configurações e depois em Testar.")
    utils.executar_em_thread(_descobrir)

def _email_do_perfil():
    return (profile_mgr.get_active_profile_data("email_usuario") or "").strip().lower()

def conectar_gmail(pagina, variaveis):
    """O login acontece no navegador, na tela do Google. O app só recebe a autorização."""
    config_mgr.definir_valor("gmail_oauth_client_id", variaveis["gmail_oauth_client_id"].get().strip())
    config_mgr.definir_valor("gmail_oauth_client_secret", variaveis["gmail_oauth_client_secret"].get().strip())
    usuario = _email_do_perfil()

    def _conectar():
        try:
            gmail_oauth.conectar(usuario)
            utils.na_ui(tema.mostrar_toast, pagina.winfo_toplevel(), "✅ Gmail conectado", f"{usuario} agora usa o login do Google.", "sucesso")
        except gmail_oauth.ErroOAuth as e:
            utils.na_ui(messagebox.showerror, "Conectar o Gmail", str(e))
    utils.executar_em_thread(_conectar)

def desconectar_gmail(pagina):
    usuario = _email_do_perfil()
    if not gmail_oauth.conectado(usuario):
        messagebox.showinfo("Gmail", "Este e-mail não está conectado pelo Google: o app usa a senha de app.")
    elif messagebox.askyesno("Gmail", f"Desconectar {usuario}? O app volta a usar a senha de app."):
        gmail_oauth.desconectar(usuario)
        tema.mostrar_toast(pagina.winfo_toplevel(), "Gmail desconectado", "O app voltou a usar a senha de app.", tipo="info")

def ver_assinatura(variaveis):
    assinatura = variaveis["assinatura_email"].get().strip()
    corpo = "Olá! Tenho interesse na vaga divulgada. Segue o meu currículo em anexo."
    messagebox.showinfo("Assinatura", f"{corpo}\n\n{assinatura}" if assinatura else "A assinatura está vazia. Escreva nome, curso, LinkedIn e GitHub no campo ao lado.")

def abrir_login_do_linkedin():
    if linkedin_automacao.abrir_para_entrar():
        conectada = linkedin_automacao.conta_conectada()
        messagebox.showinfo("LinkedIn", "Entre na sua conta na janela do Chrome que vai abrir. O app não vê nem guarda a sua senha."
                            + (f"\n\nA última conta anotada na janela é linkedin.com/in/{conectada}. Para usar outra, clique em Trocar de conta."
                               if conectada else "\n\nSe a janela já estiver numa conta e fechar sozinha, e você quiser outra, clique em Trocar de conta."))
    else:
        messagebox.showinfo("LinkedIn", "O robô do LinkedIn está trabalhando agora. Tente de novo daqui a pouco.")

def trocar_conta_do_linkedin():
    """O app esquece a conta guardada na janela do LinkedIn dele e abre a janela para você entrar na conta certa."""
    conectada = linkedin_automacao.conta_conectada()
    agora = f"A janela do LinkedIn do app está na conta linkedin.com/in/{conectada}.\n\n" if conectada else ""
    if not messagebox.askyesno("Trocar de conta do LinkedIn", f"{agora}O app vai esquecer a conta que está na janela do LinkedIn dele e abrir a "
                               "janela para você entrar na conta certa. A sua conta no LinkedIn não muda nada.\n\nContinuar?"):
        return
    motivo = linkedin_automacao.trocar_de_conta()
    if motivo:
        messagebox.showwarning("Trocar de conta do LinkedIn", f"Não deu agora: {motivo}.")
        return
    messagebox.showinfo("Trocar de conta do LinkedIn", "Entre na conta certa na janela do Chrome que vai abrir. Se o LinkedIn mandar um código "
                        "para o seu e-mail, digite na janela: o app espera até 10 minutos. O app não vê nem guarda a sua senha. Depois do login a "
                        "janela fecha sozinha, e a página Logs mostra em qual conta ela ficou.")

def criar_chave_abrir_com_windows(rolagem):
    """A chave lê o atalho na pasta Inicializar e já aplica ao clicar: não depende do botão Salvar."""
    ligado = tk.BooleanVar(rolagem, value=inicio_windows.ligado())

    def alternar():
        try:
            inicio_windows.ligar(BASE_DIR) if ligado.get() else inicio_windows.desligar()
        except (OSError, subprocess.SubprocessError) as e:
            utils.print_log(f"Não foi possível mudar a abertura com o Windows: {e}")
            ligado.set(inicio_windows.ligado())
            messagebox.showerror("Abrir com o Windows", "O Windows não deixou criar o atalho. Veja a página Logs.")
            return
        if not MODO_DEMO:
            utils.executar_em_thread(motor.cuidar_da_tarefa_de_entrar, BASE_DIR)  # A tarefa de depois de entrar segue a chave

    ctk.CTkSwitch(rolagem, text="Abrir o app junto com o Windows (minimizado)", variable=ligado, onvalue=True, offvalue=False,
                  command=alternar).grid(row=1000, column=0, sticky="w", pady=(14, 6))

def criar_aba_backups(aba):
    """Cópias de segurança: criar agora, conferir e restaurar uma cópia."""
    aba.grid_columnconfigure(0, weight=1)
    aba.grid_rowconfigure(1, weight=1)
    tema.texto_ajuda(aba, "O app guarda uma cópia do banco por dia. Antes de restaurar, ele confere a cópia e guarda o estado atual, "
                          "então dá para desfazer. Senhas e chaves não ficam nessas cópias.", wraplength=800).grid(row=0, column=0, sticky="ew", padx=8, pady=8)
    lista = tema.criar_listbox(aba, altura=10)
    lista.grid(row=1, column=0, sticky="nsew", padx=8)
    copias = []

    def recarregar():
        copias[:] = cand_db.listar_backups()
        lista.delete(0, tk.END)
        for caminho in copias:
            lista.insert(tk.END, f"{os.path.basename(caminho)}   ({os.path.getsize(caminho) // 1024} KB)")

    def criar():
        cand_gui.fazer_backup_agora()
        recarregar()

    def exportar_tudo():
        caminho = filedialog.asksaveasfilename(defaultextension=".zip", filetypes=[("Arquivo zip", "*.zip")], initialfile="AutoCandidato_dados.zip")
        if caminho:
            relatorios.exportar_tudo(caminho)
            tema.mostrar_toast(aba.winfo_toplevel(), "📦 Dados exportados", f"{os.path.basename(caminho)}: banco, registro dos envios e modelos, sem senhas.", tipo="sucesso")

    def apagar_meus_dados():
        """Privacidade: gera o .zip, pede para digitar APAGAR, apaga só os dados (nunca o código) e fecha o app."""
        root = aba.winfo_toplevel()
        if not messagebox.askyesno("Apagar meus dados", "Isto apaga do computador tudo o que o app guardou de você: candidaturas, configurações, perfis, "
                                   "modelos, currículos copiados, o site de portfólio gerado, o login do WhatsApp e do LinkedIn no app, logs e as senhas e chaves do app no "
                                   "Gerenciador de Credenciais. O programa em si não é apagado.\n\nPrimeiro o app gera uma cópia dos seus dados "
                                   "(.zip) para você guardar. Continuar?", parent=root):
            return
        caminho = filedialog.asksaveasfilename(parent=root, title="Onde guardar a cópia dos seus dados", defaultextension=".zip",
                                               filetypes=[("Arquivo zip", "*.zip")], initialfile=f"AutoCandidato_dados_{time.strftime('%Y-%m-%d')}.zip")
        if not caminho:
            return
        try:
            apagar_dados.gerar_copia_antes(caminho)
        except Exception as e:  # Sem a cópia, nada é apagado
            messagebox.showerror("Apagar meus dados", f"Não deu para gerar a cópia, então nada foi apagado:\n{e}", parent=root)
            return
        messagebox.showinfo("Cópia dos seus dados", f"A cópia ficou em:\n{caminho}\n\nGuarde esse arquivo: depois de apagar, não há como voltar.", parent=root)
        if not apagar_dados.confirmou(simpledialog.askstring("Apagar meus dados", f"Para apagar de vez, digite {apagar_dados.PALAVRA_DE_CONFIRMACAO}:", parent=root)):
            messagebox.showinfo("Apagar meus dados", "Nada foi apagado.", parent=root)
            return
        resultado = apagar_dados.apagar()
        messagebox.showinfo("Dados apagados", f"{resultado['apagados']} item(ns) apagado(s) e {resultado['credenciais']} senha(s) tirada(s) do "
                                              "Gerenciador de Credenciais. O app vai fechar agora.", parent=root)
        _encerrar(root)

    def importar_tudo():
        caminho = filedialog.askopenfilename(filetypes=[("Arquivo zip", "*.zip")])
        if not caminho:
            return
        try:
            with tempfile.TemporaryDirectory() as temporaria:
                manifesto = relatorios.conferir_pacote(caminho, temporaria)
        except ValueError as e:
            messagebox.showerror("Importar", f"Este pacote não pode ser usado: {e}")
            return
        if not messagebox.askyesno("Importar", f"Trazer os dados deste pacote, gerado em {manifesto['gerado_em'][:10]}, com {manifesto['candidaturas']} candidatura(s)?\n\n"
                                               "O que está no app agora sai, mas fica guardado numa nova cópia."):
            return
        preventiva = relatorios.importar_tudo(caminho)
        recarregar()
        cand_gui.atualizar()
        whatsapp_gui.atualizar()
        tema.mostrar_toast(aba.winfo_toplevel(), "📥 Dados importados", f"Estado anterior guardado em {os.path.basename(preventiva)}.", tipo="sucesso")

    def restaurar():
        selecao = lista.curselection()
        if not selecao:
            messagebox.showinfo("Restaurar cópia", "Selecione uma cópia na lista.")
            return
        caminho = copias[selecao[0]]
        problema = cand_db.conferir_backup(caminho)
        if problema:
            messagebox.showerror("Restaurar cópia", f"Esta cópia não pode ser usada: {problema}")
            return
        if not messagebox.askyesno("Restaurar cópia", f"Voltar o banco para {os.path.basename(caminho)}?\n\nO que aconteceu depois dela sai do app, "
                                                      "mas o estado atual fica guardado numa nova cópia."):
            return
        preventiva = cand_db.restaurar_backup(caminho)
        recarregar()
        cand_gui.atualizar()
        whatsapp_gui.atualizar()
        tema.mostrar_toast(aba.winfo_toplevel(), "💾 Cópia restaurada", f"Estado anterior guardado em {os.path.basename(preventiva)}.", tipo="sucesso")

    botoes = ctk.CTkFrame(aba, fg_color="transparent")
    botoes.grid(row=2, column=0, sticky="ew", padx=8, pady=8)
    ctk.CTkButton(botoes, text="💾 Criar cópia agora", width=160, command=criar).pack(side="left")
    ctk.CTkButton(botoes, text="📦 Exportar tudo (.zip)", width=170, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=exportar_tudo).pack(side="left", padx=(8, 0))
    ctk.CTkButton(botoes, text="📥 Importar (.zip)", width=150, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=importar_tudo).pack(side="left", padx=(8, 0))
    ctk.CTkButton(botoes, text="↩ Restaurar a selecionada", width=190, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=restaurar).pack(side="left", padx=8)
    ctk.CTkButton(botoes, text="Atualizar lista", width=110, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=recarregar).pack(side="right")
    ctk.CTkButton(botoes, text="🗑 Apagar meus dados", width=170, fg_color="transparent", border_width=1, text_color=("#b91c1c", "#f87171"),
                  command=apagar_meus_dados).pack(side="right", padx=8)
    recarregar()

def mostrar_verificacao_do_sistema(master):
    """Mostra o resultado do diagnóstico (componentes, bloqueios do Windows, IA, Chrome, perfis...)."""
    def _verificar():
        resultados = diagnostico.verificar_sistema()
        utils.na_ui(_mostrar, resultados)

    def _mostrar(resultados):
        dialogo = tema.criar_dialogo(master, "Verificação do sistema", 720, 560)
        lista = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
        lista.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        simbolos = {diagnostico.OK: ("✔", "sucesso"), diagnostico.AVISO: ("⚠", "aviso"), diagnostico.ERRO: ("✖", "erro")}
        for nivel, item, detalhe in resultados:
            simbolo, cor = simbolos[nivel]
            linha = ctk.CTkFrame(lista, fg_color="transparent")
            linha.pack(fill="x", pady=3)
            ctk.CTkLabel(linha, text=simbolo, width=24, text_color=tema.cor_par(cor), font=tema.fonte(14, True)).pack(side="left", anchor="n")
            ctk.CTkLabel(linha, text=f"{item}: {detalhe}", anchor="w", justify="left", wraplength=620).pack(side="left", fill="x", expand=True)
        problemas = sum(1 for nivel, _, _ in resultados if nivel != diagnostico.OK)
        tema.texto_ajuda(dialogo, "Tudo certo!" if not problemas else f"{problemas} item(ns) precisam de atenção. "
                                  "Esta verificação só lê informações; não altera nada no computador.").pack(fill="x", padx=16)
        ctk.CTkButton(dialogo, text="Fechar", width=100, command=dialogo.destroy).pack(pady=12)
        tema.exibir_modal(dialogo)

    utils.executar_em_thread(_verificar)

def construir_interface(root):
    """Monta a janela principal: menu lateral, páginas e painel de log."""
    root.grid_columnconfigure(1, weight=1)
    root.grid_rowconfigure(0, weight=1)
    combo_perfil = criar_menu_lateral(root)
    container, curriculo_var = criar_area_conteudo(root)

    central_gui.criar_pagina(_nova_pagina(container, "inicio"), root, ARQUIVO_LOG_EXECUCAO, lambda: copiar_relatorio(root),
                             lambda: mostrar_verificacao_do_sistema(root), lambda: gerar_relatorio_do_projeto(root), mostrar_pagina)
    novas_funcoes_gui.criar_pagina(_nova_pagina(container, "novas"), root, mostrar_pagina, abrir_configuracao, PAGINAS)
    root.after(3000, novas_funcoes_gui.preparar_aos_poucos)  # Depois que o app abriu, monta a lista da aba aos poucos: quando você abrir, já está pronta
    cand_gui.criar_pagina(_nova_pagina(container, "candidaturas"), root, atualizar_badge_candidaturas, mostrar_pagina)
    criar_pagina_vaga(_nova_pagina(container, "vaga"), root)
    criar_pagina_manual(_nova_pagina(container, "manual"))
    whatsapp_gui.criar_pagina(_nova_pagina(container, "whatsapp"), root, mostrar_pagina, cand_gui.atualizar)
    empresas_gui.criar_pagina(_nova_pagina(container, "empresas"))
    criar_pagina_modelos(_nova_pagina(container, "modelos"))
    criar_pagina_bloqueados(_nova_pagina(container, "bloqueados"))
    criar_pagina_historico(_nova_pagina(container, "historico"))
    profile_mgr.criar_pagina_perfis(_nova_pagina(container, "perfis"))
    logs_gui.criar_pagina(_nova_pagina(container, "logs"), root, ARQUIVO_LOG_EXECUCAO, lambda: copiar_relatorio(root))
    criar_pagina_config(_nova_pagina(container, "config"))

    profile_mgr.set_gui_refs(combo_perfil, lambda: mostrar_pagina("perfis"), curriculo_var)
    email_mgr.set_gui_refs(root=root, ao_alterar_candidaturas=cand_gui.atualizar)
    whatsapp_auto.set_gui_refs(ao_resposta=cand_gui.ao_resposta_whatsapp)  # Respostas de recrutadores pelo WhatsApp
    ia_proc.set_gui_refs(root=root)


# --- Inicialização ---
def _configurar_identidade_windows():
    """Faz a barra de tarefas mostrar o ícone do AutoCandidato (e não o do Python)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AutoCandidato.App")
        except Exception:
            pass

def _ja_esta_aberto(avisar=True):
    """Impede duas cópias abertas (as duas verificariam a caixa de entrada ao mesmo tempo).
    Se já estiver aberto, traz a janela existente para a frente. Sem avisar (reaberto pelo guardião), só fecha esta cópia."""
    global _mutex_instancia, _mutex_do_instalador
    if sys.platform != "win32" or MODO_DEMO:  # A demonstração pode abrir junto com o app de verdade
        return False
    import ctypes
    import zlib
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    if getattr(sys, "frozen", False):  # Enquanto este nome existir, o instalador e o desinstalador pedem para fechar o app antes
        _mutex_do_instalador = kernel32.CreateMutexW(None, False, MUTEX_DO_INSTALADOR)
    _mutex_instancia = kernel32.CreateMutexW(None, False, f"Local\\AutoCandidato_{zlib.crc32(BASE_DIR.lower().encode())}")
    if ctypes.get_last_error() != 183:  # 183 = ERROR_ALREADY_EXISTS
        return False
    if not avisar:
        return True
    if bandeja.pedir_para_mostrar(BASE_DIR):  # A cópia aberta mostra a janela, mesmo escondida no ícone ao lado do relógio
        return True
    user32 = ctypes.windll.user32
    janela = user32.FindWindowW(None, f"{APP_NOME} v{APP_VERSAO}")
    if janela:
        user32.ShowWindow(janela, 9)  # SW_RESTORE
        user32.SetForegroundWindow(janela)
    else:
        user32.MessageBoxW(None, "O AutoCandidato já está aberto.", APP_NOME, 0x40)
    return True

_mutex_instancia = None
_mutex_do_instalador = None
MUTEX_DO_INSTALADOR = "AutoCandidatoAberto"  # O mesmo AppMutex de instalador/AutoCandidato.iss


BOAS_VINDAS = ("Para o app trabalhar para você, falta o seu perfil. São 3 passos, na página Perfis, que abriu agora:\n\n"
               "1. Escreva o seu nome e o seu e-mail do Gmail.\n"
               "2. Clique em 'Entrar com o Google' (ou crie uma senha de app, com o passo a passo do botão ao lado).\n"
               "3. Escolha o seu currículo em PDF e clique em 'Salvar perfil'.\n\n"
               "Depois, em Configurações, dá para colocar a chave grátis da IA (Gemini) e ligar o WhatsApp.\n\n"
               "O app já procura vagas em sites públicos de Brasília e do Entorno do DF: as vagas que aparecem antes do seu currículo vêm de lá, "
               "e não de dados de outra pessoa. Mora em outra cidade? Em Configurações, troque 'Listas de vagas e feeds RSS' (em Sites de vagas "
               "e alertas por e-mail) e 'Regiões preferidas' (em Fila e prioridade das vagas), e desligue as Agências do Trabalhador do DF.\n\n"
               "Privacidade: candidaturas, conversas, senhas e configurações ficam só neste computador. Para escrever e entender os textos, o "
               "app manda à IA (Gemini ou Claude) o anúncio, o currículo e as mensagens, com e-mails, telefones, CPF, o link do LinkedIn e o seu "
               "nome trocados por marcas. Na chave grátis do Gemini, o Google pode usar o que recebe para melhorar os produtos dele; com chave "
               "paga, não.")


def _boas_vindas_se_novo(root):
    """Primeira vez (o perfil ainda tem o e-mail de exemplo): abre a página Perfis e diz os 3 passos. Volta a aparecer até o perfil ser salvo."""
    exemplo = profile_mgr.DEFAULT_PROFILES_INITIAL_SETUP["Principal"]["email_usuario"]
    if (profile_mgr.get_active_profile_data("email_usuario") or "").strip() != exemplo:
        return
    mostrar_pagina("perfis")
    messagebox.showinfo("Bem-vindo ao AutoCandidato", BOAS_VINDAS, parent=root)

_atualizando = False  # O Atualizar agora já foi clicado e o instalador está sendo baixado

def _procurar_atualizacao(root):
    """O botão do dono (rótulo da versão e menu do ícone): confere o GitHub agora, sem esperar o aviso do dia, e sempre diz o resultado."""
    def _dizer(titulo, texto, tipo):
        if root.winfo_viewable():
            tema.mostrar_toast(root, titulo, texto, tipo)
        else:  # Escondido no ícone: o aviso na janela ficaria invisível
            bandeja.avisar(titulo, texto)

    def _conferir():
        estado, nova = versao_nova.consultar(APP_VERSAO)
        if nova:
            utils.na_ui(_mostrar_versao_nova, root, nova)
        elif estado == "em_dia":
            utils.na_ui(_dizer, "✅ Você está na versão mais nova", f"A versão {APP_VERSAO} é a mais recente publicada no GitHub.", "sucesso")
        else:
            utils.na_ui(_dizer, "Não consegui procurar agora", "O GitHub não respondeu (sem internet ou fora do ar). Tente de novo em instantes.", "aviso")
    utils.executar_em_thread(_conferir)

def _avisar_versao_nova(root):
    """Ao abrir e depois uma vez por dia: se o GitHub tem uma versão mais nova, mostra o aviso com o botão Atualizar agora."""
    def _conferir():
        nova = versao_nova.conferir(APP_VERSAO)
        if nova:
            utils.na_ui(_mostrar_versao_nova, root, nova)
    utils.executar_em_thread(_conferir)
    root.after(24 * 3600 * 1000, _avisar_versao_nova, root)

def _mostrar_versao_nova(root, nova):
    """O aviso fica na janela até a conferência do dia seguinte. Com o app escondido no ícone, o Windows avisa para abrir."""
    versao = nova["versao"]
    if not root.winfo_viewable():
        bandeja.avisar(f"⬆ Versão {versao} do {APP_NOME}", "Abra o app pelo ícone ao lado do relógio para atualizar: os seus dados continuam.")
    if nova["instalador"]:
        tema.mostrar_toast(root, f"⬆ Versão {versao} disponível", "No Atualizar agora, o app baixa a versão nova, fecha, instala e abre de novo "
                           "sozinho. Os seus dados continuam.", "info", lambda: _atualizar_agora(root, nova), "Atualizar agora", 23 * 3600 * 1000)
    else:  # Publicada sem o instalador (ou sem a conferência do GitHub): baixa pela página
        tema.mostrar_toast(root, f"⬆ Versão {versao} disponível", "Baixe o instalador novo e instale por cima: os seus dados continuam.",
                           "info", versao_nova.abrir_pagina, "Baixar", 23 * 3600 * 1000)

def _atualizar_agora(root, nova):
    """Baixa o instalador da versão nova (conferindo o SHA-256 publicado no GitHub), fecha o app, instala por cima e abre de novo."""
    global _atualizando
    if _atualizando:  # Já está baixando
        return
    _atualizando = True
    versao = nova["versao"]
    utils.print_log(f"Atualização: baixando a versão {versao} do GitHub.")
    tema.mostrar_toast(root, f"⬇ Baixando a versão {versao}", "Quando terminar, o app fecha, instala a versão nova e abre de novo sozinho.",
                       "info", duracao_ms=120000)

    def _baixar():
        try:
            instalador = versao_nova.baixar(nova["instalador"])
        except Exception as erro:
            utils.na_ui(_atualizacao_falhou, root, versao, f"não deu para baixar a versão {versao} ({erro})")
            return
        utils.na_ui(_instalar_e_fechar, root, versao, instalador)
    utils.executar_em_thread(_baixar)

def _instalar_e_fechar(root, versao, instalador):
    try:
        versao_nova.anotar_pendente(BASE_DIR, versao, APP_VERSAO)
        versao_nova.instalar_e_reabrir(instalador)
    except Exception as erro:
        versao_nova.ler_pendente(BASE_DIR)  # Apaga a anotação: nada vai ser instalado
        _atualizacao_falhou(root, versao, f"não deu para começar a instalação ({erro})")
        return
    utils.print_log(f"Atualização: a versão {versao} foi baixada e conferida. O app fecha agora, instala e abre de novo.")
    root.withdraw()
    _fechar_quando_a_fila_acabar(root, time.monotonic() + ESPERA_MAXIMA_DA_FILA_SEG)  # Os envios do WhatsApp na fila terminam antes

def _atualizacao_falhou(root, versao, motivo):
    global _atualizando
    _atualizando = False
    utils.print_log(f"Atualização: {motivo}. O app continua na versão {APP_VERSAO}.")
    tema.mostrar_toast(root, "⚠ Não deu para atualizar agora", f"Baixe o instalador da versão {versao} pela página e instale por cima: os "
                       "seus dados continuam.", "aviso", versao_nova.abrir_pagina, "Baixar", 120000)

def _conferir_atualizacao(root):
    """Depois do Atualizar agora: a instalação roda com o app fechado, então é ao abrir de novo que o app diz se a versão nova entrou."""
    pendente = versao_nova.ler_pendente(BASE_DIR)
    if not pendente:
        return
    versao = pendente["versao"]
    if versao_nova.mais_nova(APP_VERSAO, versao):
        utils.print_log(f"Atualização: a versão {versao} não foi instalada (o app continua na {APP_VERSAO}).")
        tema.mostrar_toast(root, "⚠ A atualização não foi instalada", f"O app continua na versão {APP_VERSAO}. Baixe o instalador da {versao} "
                           "pela página e instale por cima: os seus dados continuam.", "aviso", versao_nova.abrir_pagina, "Baixar", 600000)
    else:
        utils.print_log(f"Atualização: o app foi da versão {pendente.get('de')} para a {APP_VERSAO}.")
        tema.mostrar_toast(root, f"✅ Atualizado para a versão {APP_VERSAO}", "Os seus dados continuam como estavam.", "sucesso",
                           versao_nova.abrir_pagina, "O que mudou", 60000)

def construir_app():
    """Cria a janela, carrega os dados e monta a interface (sem iniciar o loop — útil para testes)."""
    _configurar_identidade_windows()
    tema.configurar_tema_inicial()
    root = ctk.CTk()
    root.title(f"{APP_NOME} v{APP_VERSAO}" + (f"  |  {modo_demo.AVISO}" if MODO_DEMO else ""))
    if os.path.exists(ICONE):
        root.iconbitmap(ICONE)
        tema.definir_icone(ICONE)
    root.geometry("1240x780")
    root.minsize(1060, 660)
    utils.iniciar_fila_ui(root)

    # 1) Dados (antes da interface, que usa a configuração ao ser criada)
    config_mgr.carregar_configuracoes()
    tema.aplicar_modo(config_mgr.get_config().get("tema", "Sistema"))
    cand_db.inicializar(cand_db.DB_FILE)
    if MODO_DEMO:
        modo_demo.preencher()
    caminho_log = config_mgr.get_config().get(config_mgr.SENT_LOG_FILE_KEY)
    utils.migrar_log_legado(caminho_log)
    cand_db.importar_historico(utils.ler_log_envios(caminho_log))
    profile_mgr.carregar_perfis(config_mgr.get_config)
    email_mgr.carregar_modelos_email()
    try:
        vagas_whatsapp.reavaliar_sem_contato()  # Vagas antigas sem contato que têm link ou local viram tarefas
        vagas_whatsapp.completar_vagas_antigas()  # Uma vez só: prazo e condições das vagas gravadas antes da 3.1
        vagas_whatsapp.recuperar_envios_interrompidos()  # Envios pelo WhatsApp que o fechamento do app interrompeu
        vagas_whatsapp.limpar_incertas_que_eram_status()  # Uma vez: o 'digitando...' que tinha virado 'Quem escreveu?' (09/11/2026)
        laboratorio_ia.registrar_versoes()  # Prompt que mudou no código ganha uma versão nova
        cand_db.backup_do_dia()  # Uma cópia de segurança do banco por dia (pasta backups)
    except Exception as e:
        utils.print_log(f"Não foi possível reavaliar as vagas do WhatsApp: {e}")

    # 2) Interface
    construir_interface(root)

    # 3) Preenche os widgets com os dados carregados
    email_mgr.carregar_emails_bloqueados()
    email_mgr.popular_lista_modelos()
    email_mgr.popular_historico_envios()
    profile_mgr.popular_lista_perfis_gui()
    profile_mgr.atualizar_gui_com_perfil_ativo()
    mostrar_pagina("inicio")
    tema.acompanhar_mudancas_de_modo(root)
    utils.print_log(f"{APP_NOME} v{APP_VERSAO} pronto. Pasta de dados: {BASE_DIR}")
    try:
        import modules.relatorios_laboratorio as relatorios  # Para a comparação entre versões do laboratório
        relatorios.registrar_versao(APP_VERSAO)
    except Exception as e:
        utils.print_log(f"Não deu para registrar a versão aberta: {e}")
    utils.executar_em_thread(diagnostico.registrar_problemas_no_log)  # Avisa no log o que precisa de atenção

    if not MODO_DEMO:
        automacoes.iniciar(root, cand_gui.ao_terminar_automacao)
    automacoes.iniciar_aviso(lambda resultado: whatsapp_gui.atualizar())  # Vagas novas do LinkedIn entram na tabela do WhatsApp
    automacoes.iniciar_aviso(central_gui.avisar_post_pronto)
    if not MODO_DEMO:  # A demonstração não põe ícone ao lado do relógio nem atalho do Windows
        bandeja.iniciar(f"{APP_NOME} v{APP_VERSAO}", ICONE, lambda: _mostrar_janela(root), lambda: _sair_pela_bandeja(root),
                        extras=[("📋 Analisar a vaga copiada", lambda: _capturar_vaga_copiada(root)),
                                ("📣 Indicar a um amigo", lambda: painel_da_busca.indicar(root, avisar=bandeja.avisar)),
                                ("🔄 Procurar atualização", lambda: _procurar_atualizacao(root))], estado=motor.linhas,
                        motor={"pausado": motor.pausado, "pausar": motor.pausar, "retomar": motor.retomar, "verificar": motor.verificar_agora})
        root.after(INTERVALO_DO_MENU_MS, _atualizar_menu_do_icone, root)
        captura = (lambda: _capturar_vaga_copiada(root)) if config_mgr.get_config().get("atalho_captura_ativo", True) else None
        atalho_global.iniciar(captura, extras=injetor_teclado.atalhos(root))  # Mais os do formulário: Ctrl+Alt+Shift+D (dados) e R (resposta)
    if not MODO_DEMO and config_mgr.get_config().get("celular_na_rede_ativo"):
        _ligar_pagina_do_celular()
    if not MODO_DEMO:
        telegram_bot.iniciar()  # Botões e comandos pelo celular, se o bot estiver configurado
        config_mgr.ao_salvar(telegram_bot.iniciar)  # Configurou o bot agora: liga sem precisar reabrir o app
    root.after(15000, cand_gui.talvez_mostrar_resumo_semanal)  # Uma vez por semana
    root.after(6000, central_gui.mostrar_resumo_do_dia)
    root.protocol("WM_DELETE_WINDOW", lambda: ao_fechar(root))
    if root.winfo_screenheight() / ctk.ScalingTracker.get_window_scaling(root) < 860:
        root.after(0, _maximizar, root)  # Telas pequenas: abre maximizado
    return root

def _ligar_pagina_do_celular():
    """A página do celular no Wi-Fi de casa, ligada junto com o app (a opção fica em Configurações). Sem rede de casa, só o aviso no log."""
    import modules.servidor_mobile as servidor_mobile  # Import local: só quem ligou a opção carrega o servidor
    try:
        servidor_mobile.ligar()
    except OSError as e:
        utils.print_log(f"A página do celular não ligou ({e}).")

def _maximizar(root):
    try:
        root.state("zoomed")
    except Exception:
        pass

def copiar_relatorio(root):
    """Monta o relatório em segundo plano (a verificação demora) e copia para colar numa conversa."""
    def _montar():
        texto = diagnostico.relatorio_para_copiar(ARQUIVO_LOG_EXECUCAO, f"v{APP_VERSAO}")
        utils.na_ui(_copiar, texto)

    def _copiar(texto):
        root.clipboard_clear()
        root.clipboard_append(texto)
        tema.mostrar_toast(root, "📋 Relatório copiado", "Sem senhas, chaves, e-mails ou telefones.", tipo="sucesso")
    utils.executar_em_thread(_montar)

def gerar_relatorio_do_projeto(root):
    """Relatório em Markdown para o GitHub, só com números agregados."""
    caminho = filedialog.asksaveasfilename(title="Salvar relatório do projeto", defaultextension=".md", initialfile="relatorio_do_projeto.md",
                                           filetypes=[("Markdown", "*.md")])
    if not caminho:
        return
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(relatorios.relatorio_portfolio(f"v{APP_VERSAO}"))
    tema.mostrar_toast(root, "📄 Relatório salvo", os.path.basename(caminho), tipo="sucesso")

ESPERA_MAXIMA_DA_FILA_SEG = 15 * 60
INTERVALO_DO_MENU_MS = 30_000

def _atualizar_menu_do_icone(root):
    """O estado do motor no menu do ícone ao lado do relógio (WhatsApp, pausa, verificações), lido de novo a cada 30 segundos."""
    try:
        bandeja.atualizar_menu()
        root.after(INTERVALO_DO_MENU_MS, _atualizar_menu_do_icone, root)
    except tk.TclError:
        pass  # A janela foi fechada

def _mostrar_janela(root):
    bandeja.marcar_escondido(False)
    root.deiconify()
    root.lift()
    root.focus_force()

_avisou_do_segundo_plano = False

def _ir_para_segundo_plano(root, avisar=True):
    """Como na Steam: a janela sai da tela e da barra de tarefas, e o app continua trabalhando no ícone ao lado do relógio."""
    global _avisou_do_segundo_plano
    root.withdraw()
    bandeja.marcar_escondido(True)
    if avisar and not _avisou_do_segundo_plano:  # O aviso do Windows só na primeira vez em cada abertura do app
        _avisou_do_segundo_plano = True
        bandeja.avisar(APP_NOME, "Continuo trabalhando aqui, ao lado do relógio. Clique no ícone para abrir. Para fechar de vez: botão direito > Sair.")

def _capturar_vaga_copiada(root):
    """Ctrl+Alt+Shift+V em qualquer programa, ou 'Analisar a vaga copiada' no ícone: o app aparece na página Analisar vaga e lê o que foi
    copiado (texto ou imagem), pelo mesmo caminho do Ctrl+V na página. Nada sai sem você ver."""
    _mostrar_janela(root)
    mostrar_pagina("vaga")
    if not ia_proc.colar_vaga_gui(so_imagem=False):
        tema.mostrar_toast(root, "📋 Nada para analisar", f"Copie o texto ou a imagem do anúncio e aperte {atalho_global.DESCRICAO} de novo.", tipo="aviso")

def _olhar_pedidos_de_mostrar(root, sinal):
    """Você abriu o app de novo pelo atalho: a janela volta, mesmo escondida no ícone ao lado do relógio."""
    try:
        if bandeja.pediram_para_mostrar(sinal):
            _mostrar_janela(root)
        root.after(1000, _olhar_pedidos_de_mostrar, root, sinal)
    except tk.TclError:
        pass  # A janela foi fechada

def _sair_pela_bandeja(root):
    """O ícone só sai quando o app fecha de verdade: se você cancelar na pergunta da fila do WhatsApp, o app continua no ícone."""
    ao_fechar(root, pela_bandeja=True)

def ao_fechar(root, pela_bandeja=False):
    """Com envios na fila, você escolhe: concluir e fechar, fechar agora (eles voltam para a agenda) ou continuar."""
    if bandeja.ativa() and not pela_bandeja:
        _ir_para_segundo_plano(root)
        return
    pendentes = whatsapp_auto.envios_na_fila()
    if pendentes:
        resposta = messagebox.askyesnocancel(APP_NOME, f"Ainda há {pendentes} envio(s) na fila do WhatsApp.\n\nSim: concluir a fila e fechar depois.\n"
                                                       "Não: fechar agora (eles voltam para a agenda quando você abrir o app).\n"
                                                       "Cancelar: continuar com o app aberto.")
        if resposta is None:
            return
        if resposta:
            root.withdraw()
            _fechar_quando_a_fila_acabar(root, time.monotonic() + ESPERA_MAXIMA_DA_FILA_SEG)
            return
    _encerrar(root)

def _fechar_quando_a_fila_acabar(root, limite):
    if whatsapp_auto.envios_na_fila() and time.monotonic() < limite:
        root.after(3000, _fechar_quando_a_fila_acabar, root, limite)
    else:
        _encerrar(root)

def _desligar_pagina_do_celular():
    import modules.servidor_mobile as servidor_mobile  # Import local: o servidor só existe se foi ligado
    servidor_mobile.desligar()

def _encerrar(root):
    if _mutex_instancia:  # Só no app aberto de verdade (pelo main), nunca nos testes
        motor.marcar_saida_normal(BASE_DIR)  # Você fechou: o guardião não reabre
        utils.print_log("Fechando o app a seu pedido: o guardião não abre de novo.")
    bandeja.encerrar()
    atalho_global.encerrar()
    telegram_bot.encerrar()
    motor_separado.encerrar()  # O motor em processo próprio fecha junto (sem ele aberto, não faz nada)
    _desligar_pagina_do_celular()
    whatsapp_auto.encerrar_monitoramento_whatsapp_agora(silencioso=True)
    root.destroy()

def _avisar_que_foi_reaberto():
    utils.print_log("O app tinha fechado de repente (ou o Windows desistiu de desligar) e abriu de novo sozinho, no ícone ao lado do relógio.")
    bandeja.avisar(APP_NOME, motor.AVISO_DE_REABERTO)

def _avisar_que_abriu_depois_de_entrar():
    utils.print_log("O app não estava aberto 5 minutos depois de você entrar no Windows: a tarefa do Windows abriu (no ícone ao lado do relógio).")
    bandeja.avisar(APP_NOME, motor.AVISO_DEPOIS_DE_ENTRAR)

def main():
    reaberto = motor.foi_reaberto()
    if reaberto and motor.voce_tinha_saido(BASE_DIR):  # 08/12/2026: a tarefa do Windows (ele desistiu de reiniciar) desfazia o seu Sair
        utils.print_log("O Windows desistiu de desligar e o app ia abrir de novo sozinho, mas você tinha saído pelo ícone (Sair): ele continua "
                        "fechado até você abrir.")
        return
    depois_de_entrar = motor.foi_aberto_depois_de_entrar()
    if depois_de_entrar and not motor.deve_abrir_depois_de_entrar():
        return  # Você desligou a abertura com o Windows (ou a reabertura) depois que a tarefa foi criada
    minimizado = inicio_windows.ARGUMENTO_MINIMIZADO in sys.argv
    if _ja_esta_aberto(avisar=not (reaberto or depois_de_entrar or minimizado)):  # Aberto sozinho com o app já aberto: fecha calado
        return
    if _mutex_instancia:  # Só no app aberto de verdade (pelo main), nunca nos testes nem na demonstração
        motor.marcar_abertura(BASE_DIR)  # A conferência de 30 em 30 minutos só reabre o app que foi aberto depois do seu último Sair
    root = construir_app()
    if not MODO_DEMO:
        root.after(1500, _boas_vindas_se_novo, root)  # Primeira vez: diz por onde começar
    if getattr(sys, "frozen", False) and not MODO_DEMO:
        root.after(3000, _conferir_atualizacao, root)  # Aberto de novo depois do Atualizar agora: diz se a versão nova entrou
        root.after(20000, _avisar_versao_nova, root)  # Só no programa instalado: quem roda pelo código atualiza pelo código
    sinal = None if MODO_DEMO else bandeja.criar_sinal(BASE_DIR)
    if sinal:
        root.after(1000, _olhar_pedidos_de_mostrar, root, sinal)
    if not MODO_DEMO:
        motor.iniciar_guardiao(BASE_DIR)  # Se o app fechar de repente, o guardião abre de novo
        utils.executar_em_thread(motor.cuidar_da_tarefa_de_reabrir, BASE_DIR)  # E o Windows abre de novo se desistir de desligar
    if minimizado or reaberto or depois_de_entrar:  # Aberto junto com o Windows (ou pelo guardião, ou pela tarefa): direto para o segundo plano
        root.after(500, lambda: _ir_para_segundo_plano(root, avisar=False) if bandeja.ativa() else root.iconify())
    if reaberto:
        root.after(4000, _avisar_que_foi_reaberto)
    elif depois_de_entrar:
        root.after(4000, _avisar_que_abriu_depois_de_entrar)
    try:
        root.mainloop()
    finally:
        if _mutex_instancia:
            motor.marcar_saida_normal(BASE_DIR)  # A janela fechou sem queda: o guardião não reabre
        bandeja.encerrar()  # O ícone roda numa thread que seguraria o programa aberto depois da janela
        atalho_global.encerrar()


if __name__ == "__main__":
    main()
