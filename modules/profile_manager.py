"""Perfis de envio: remetente, nome e currículo, com a senha guardada no cofre do Windows."""
import os
import re
import webbrowser
from tkinter import messagebox, StringVar, END, filedialog

import customtkinter as ctk

from .utils import carregar_json, salvar_json_para_arquivo, print_log, REGEX_EMAIL, executar_em_thread, msg_info, msg_erro
import modules.config_manager as config_mgr
import modules.ui_tema as tema

try:  # Opcional: guarda as senhas no Gerenciador de Credenciais do Windows em vez do profiles.json
    import keyring
except ImportError:
    keyring = None

PROFILES_FILE = "profiles.json"
KEYRING_SERVICE = "AutoCandidato"
GERENCIAR_PERFIS = "[Gerenciar Perfis...]"

DEFAULT_PROFILES_INITIAL_SETUP = {
    "Principal": {
        "email_usuario": "seu_email@gmail.com",
        "email_senha": "",
        "seu_nome_completo": "Seu Nome Completo",
        "seu_primeiro_nome": "Seu Nome",
        "curriculo_path": "meu_curriculo.pdf"
    }
}

PROFILE_FIELDS = {
    "email_usuario": "E-mail do remetente (Gmail)",
    "email_senha": "Senha de app (não precisa se entrar com o Google)",
    "curriculo_path": "Currículo (PDF ou DOCX)",
    "seu_nome_completo": "Seu nome completo (assinatura)",
    "seu_primeiro_nome": "Seu primeiro nome",
}

_current_profiles = {}
_active_profile_name = ""

# Referências da GUI
_profiles_lb_ref = None
_profile_details_entries_vars_ref = {}
_current_editing_profile_name_var_ref = None
_combo_profile_selector_ref = None
_ir_para_perfis_ref = None
_current_curriculo_path_var_ref = None
_on_profile_changed_callbacks = []


def set_gui_refs(combo_profile_selector, ir_para_perfis, current_curriculo_path_var):
    """Define as referências para os widgets da janela principal usados neste módulo."""
    global _combo_profile_selector_ref, _ir_para_perfis_ref, _current_curriculo_path_var_ref
    _combo_profile_selector_ref = combo_profile_selector
    _ir_para_perfis_ref = ir_para_perfis
    _current_curriculo_path_var_ref = current_curriculo_path_var

def adicionar_callback_troca_perfil(callback):
    """Registra uma função chamada sempre que o perfil ativo mudar."""
    _on_profile_changed_callbacks.append(callback)

def get_profiles_data():
    return _current_profiles

def get_active_profile_name():
    return _active_profile_name

def set_active_profile_name(name):
    global _active_profile_name
    _active_profile_name = name

def get_active_profile_data(key, default_value_fallback=""):
    """Obtém um dado do perfil ativo (sem cair em dados de exemplo, que acabariam no e-mail)."""
    valor = _current_profiles.get(_active_profile_name, {}).get(key)
    return valor if valor not in (None, "") else default_value_fallback


# --- Senhas ---
def obter_senha_perfil(nome_perfil, dados_perfil=None):
    """Ordem: Gerenciador de Credenciais (keyring) → profiles.json → variável de ambiente EMAIL_APP_PASSWORD."""
    dados_perfil = dados_perfil if dados_perfil is not None else _current_profiles.get(nome_perfil, {})
    email = dados_perfil.get("email_usuario", "")
    if keyring and email:
        try:
            senha = keyring.get_password(KEYRING_SERVICE, email)
            if senha:
                return senha
        except Exception as e:
            print_log(f"AVISO: não foi possível ler a senha do Gerenciador de Credenciais: {e}")
    return dados_perfil.get("email_senha") or os.getenv("EMAIL_APP_PASSWORD", "")

def _guardar_senha_com_seguranca(dados_perfil):
    """Move a senha para o keyring (se disponível), deixando o profiles.json sem a senha."""
    senha, email = dados_perfil.get("email_senha", ""), dados_perfil.get("email_usuario", "")
    if not (keyring and senha and email):
        return dados_perfil
    try:
        keyring.set_password(KEYRING_SERVICE, email, senha)
        dados_perfil["email_senha"] = ""
        print_log(f"Senha de '{email}' guardada no Gerenciador de Credenciais do Windows.")
    except Exception as e:
        print_log(f"AVISO: keyring indisponível ({e}). A senha ficará no profiles.json.")
    return dados_perfil


# --- Carregar / salvar ---
def carregar_perfis(config_manager_get_config_func=config_mgr.get_config):
    """Carrega os perfis do arquivo JSON e define o perfil ativo."""
    global _current_profiles, _active_profile_name
    _current_profiles = carregar_json(PROFILES_FILE, {k: v.copy() for k, v in DEFAULT_PROFILES_INITIAL_SETUP.items()}) or {}

    # Compatibilidade: versões antigas usavam {"curriculos": {"Geral": "arquivo.pdf"}}
    for dados in _current_profiles.values():
        if not dados.get("curriculo_path") and isinstance(dados.get("curriculos"), dict) and dados["curriculos"]:
            dados["curriculo_path"] = next(iter(dados["curriculos"].values()))

    if not _current_profiles:
        print_log(f"Nenhum perfil encontrado em {PROFILES_FILE}, recriando 'Principal'.")
        _current_profiles = {k: v.copy() for k, v in DEFAULT_PROFILES_INITIAL_SETUP.items()}
        salvar_perfis_internamente()

    nome_padrao = config_manager_get_config_func().get("default_profile_name", "Principal")
    if nome_padrao not in _current_profiles:
        nome_padrao = sorted(_current_profiles)[0]
        config_mgr.definir_perfil_padrao(nome_padrao)
    _active_profile_name = nome_padrao
    print_log(f"Perfis carregados de {PROFILES_FILE}. Perfil ativo: {_active_profile_name}")
    return _current_profiles

def salvar_perfis_internamente():
    salvar_json_para_arquivo(_current_profiles, PROFILES_FILE, "Perfis salvos.")


# --- Perfil ativo ---
def atualizar_gui_com_perfil_ativo():
    """Atualiza os elementos da GUI com os dados do perfil ativo."""
    curr_path = get_active_profile_data("curriculo_path", "(nenhum currículo definido)")
    if _current_curriculo_path_var_ref:
        existe = os.path.exists(curr_path)
        _current_curriculo_path_var_ref.set(f"📄 {curr_path}" if existe else f"⚠ Currículo não encontrado: {curr_path}")
    for callback in _on_profile_changed_callbacks:
        callback()
    print_log(f"Perfil ativo: {_active_profile_name} | Currículo: {curr_path}")

def ativar_perfil(nome):
    """Torna o perfil ativo, lembra a escolha e atualiza a interface."""
    if nome not in _current_profiles:
        return
    set_active_profile_name(nome)
    config_mgr.definir_perfil_padrao(nome)
    if _combo_profile_selector_ref:
        _combo_profile_selector_ref.set(nome)
    atualizar_gui_com_perfil_ativo()

def on_profile_selected_gui(event=None, new_profile_name=None):
    """Lida com a escolha de um perfil no menu (ou com a troca vinda das Configurações)."""
    selected = new_profile_name or (_combo_profile_selector_ref.get() if _combo_profile_selector_ref else "")

    if selected == GERENCIAR_PERFIS:
        if _combo_profile_selector_ref:
            _combo_profile_selector_ref.set(_active_profile_name)
        if _ir_para_perfis_ref:
            _ir_para_perfis_ref()
        return

    if selected in _current_profiles:
        if selected != _active_profile_name:
            ativar_perfil(selected)
    elif _combo_profile_selector_ref:
        _combo_profile_selector_ref.set(_active_profile_name)

def atualizar_combobox_perfis_gui():
    """Atualiza os itens do menu de seleção de perfis."""
    if not _combo_profile_selector_ref:
        return
    nomes = sorted(_current_profiles)
    _combo_profile_selector_ref.configure(values=nomes + [GERENCIAR_PERFIS])
    if _active_profile_name not in _current_profiles and nomes:
        ativar_perfil(nomes[0])
    _combo_profile_selector_ref.set(_active_profile_name or GERENCIAR_PERFIS)


# --- Página "Perfis" ---
def popular_lista_perfis_gui():
    if not _profiles_lb_ref:
        return
    selecionado = _current_editing_profile_name_var_ref.get() if _current_editing_profile_name_var_ref else ""
    _profiles_lb_ref.delete(0, END)
    nomes = sorted(_current_profiles)
    for name in nomes:
        _profiles_lb_ref.insert(END, name)
    atualizar_combobox_perfis_gui()
    alvo = selecionado if selecionado in _current_profiles else _active_profile_name
    if alvo in nomes:  # Abre o formulário já com o perfil (ativo ou em edição) carregado
        _profiles_lb_ref.selection_set(nomes.index(alvo))
        carregar_perfil_para_edicao_gui()

def limpar_formulario_perfil_gui():
    """Limpa o formulário para criar um novo perfil."""
    if _current_editing_profile_name_var_ref:
        _current_editing_profile_name_var_ref.set("")
    for var in _profile_details_entries_vars_ref.values():
        var.set("")
    if _profiles_lb_ref:
        _profiles_lb_ref.selection_clear(0, END)

def carregar_perfil_para_edicao_gui(event=None):
    """Carrega os dados do perfil selecionado na lista para o formulário."""
    if not _profiles_lb_ref:
        return
    selection = _profiles_lb_ref.curselection()
    if not selection:
        return
    nome = _profiles_lb_ref.get(selection[0])
    _current_editing_profile_name_var_ref.set(nome)
    dados = _current_profiles.get(nome, {})
    for key, var in _profile_details_entries_vars_ref.items():
        var.set(dados.get(key, ""))  # Se a senha estiver no keyring o campo fica vazio (vazio = manter a atual)

def _dados_do_formulario():
    return {key: var.get().strip() for key, var in _profile_details_entries_vars_ref.items()}

def _validar_dados_perfil(dados):
    if not re.fullmatch(REGEX_EMAIL, dados.get("email_usuario", "")):
        messagebox.showerror("Perfil", "Informe um e-mail de remetente válido.")
        return False
    curriculo = dados.get("curriculo_path", "")
    if not curriculo or not os.path.exists(curriculo):
        return messagebox.askyesno("Currículo não encontrado", f"O arquivo de currículo '{curriculo}' não existe.\nSalvar mesmo assim?")
    return True

def salvar_perfil_gui():
    """Salva as alterações de um perfil ou cria um novo."""
    nome_novo = _current_editing_profile_name_var_ref.get().strip()
    if not nome_novo or nome_novo == GERENCIAR_PERFIS:
        messagebox.showerror("Erro", "Informe um nome de perfil válido.")
        return

    dados = _dados_do_formulario()
    if not _validar_dados_perfil(dados):
        return

    selecao = _profiles_lb_ref.curselection() if _profiles_lb_ref else ()
    nome_antigo = _profiles_lb_ref.get(selecao[0]) if selecao else None

    if nome_novo in _current_profiles and nome_novo != nome_antigo:
        if not messagebox.askyesno("Perfil Existente", f"O perfil '{nome_novo}' já existe. Sobrescrever?"):
            return

    # Campo de senha vazio em um perfil existente = manter a senha atual
    dados_anteriores = _current_profiles.get(nome_antigo or nome_novo, {})
    if not dados["email_senha"] and dados_anteriores.get("email_senha"):
        dados["email_senha"] = dados_anteriores["email_senha"]

    renomeando = nome_antigo and nome_antigo != nome_novo and nome_antigo in _current_profiles
    if renomeando and messagebox.askyesno("Renomear Perfil?", f"Renomear '{nome_antigo}' para '{nome_novo}'?\n(Não = criar um novo perfil e manter o antigo)"):
        del _current_profiles[nome_antigo]
        if _active_profile_name == nome_antigo:
            set_active_profile_name(nome_novo)

    _current_profiles[nome_novo] = _guardar_senha_com_seguranca(dados)
    salvar_perfis_internamente()
    popular_lista_perfis_gui()
    if _active_profile_name == nome_novo:
        ativar_perfil(nome_novo)

    print_log(f"Perfil '{nome_novo}' salvo.")
    messagebox.showinfo("Sucesso", f"Perfil '{nome_novo}' salvo!")

def excluir_perfil_gui():
    """Exclui o perfil selecionado."""
    selection = _profiles_lb_ref.curselection() if _profiles_lb_ref else ()
    if not selection:
        messagebox.showwarning("Nenhum Perfil", "Selecione um perfil para excluir.")
        return
    nome = _profiles_lb_ref.get(selection[0])
    if len(_current_profiles) <= 1:
        messagebox.showerror("Erro", "Não é possível excluir o único perfil existente.")
        return
    if not messagebox.askyesno("Confirmar Exclusão", f"Tem certeza que deseja excluir o perfil '{nome}'?"):
        return

    del _current_profiles[nome]
    salvar_perfis_internamente()
    if _active_profile_name == nome:
        ativar_perfil(sorted(_current_profiles)[0])
    popular_lista_perfis_gui()
    limpar_formulario_perfil_gui()
    print_log(f"Perfil '{nome}' excluído.")

AVISO_DO_GOOGLE = ("O navegador vai abrir a página do Google. Escolha a sua conta do Gmail.\n\n"
                   "Se aparecer 'O Google não verificou este app', é normal enquanto o AutoCandidato é novo: clique em 'Avançado' e depois em "
                   "'Acessar AutoCandidato'.\n\n"
                   "Marque a permissão de acesso ao Gmail e clique em Continuar. A sua senha fica só com o Google: o app não vê.")
PASSOS_DA_SENHA_DE_APP = ("Senha de app do Gmail, em 3 passos:\n\n"
                          "1. Na página que vai abrir, escreva AutoCandidato e clique em Criar.\n"
                          "2. Copie a senha de 16 letras que aparecer.\n"
                          "3. Cole no campo 'Senha de app' e clique em Salvar perfil.\n\n"
                          "Se a página disser que a opção não está disponível, ligue antes a verificação em duas etapas da sua conta Google "
                          "(myaccount.google.com/signinoptions/twosv) e volte aqui.\n\nAbrir a página do Google agora?")
URL_SENHAS_DE_APP = "https://myaccount.google.com/apppasswords"


def entrar_com_o_google_gui():
    """Gmail sem senha de app: o login é na página do Google, e o app só recebe a autorização (guardada no cofre do Windows)."""
    import modules.gmail_oauth as gmail_oauth  # Import local: o gmail_oauth usa este módulo
    email = (_profile_details_entries_vars_ref["email_usuario"].get() or "").strip().lower()
    if not re.fullmatch(REGEX_EMAIL, email):
        messagebox.showerror("Entrar com o Google", "Escreva primeiro o seu e-mail do Gmail no campo de e-mail.")
        return
    if not messagebox.askokcancel("Entrar com o Google", AVISO_DO_GOOGLE):
        return

    def _conectar():
        try:
            gmail_oauth.conectar(email)
            msg_info("Entrar com o Google", f"Pronto: {email} está conectado. Agora clique em Salvar perfil e depois em 'E-mail de teste para mim'.")
        except gmail_oauth.ErroOAuth as e:
            msg_erro("Entrar com o Google", str(e))
    executar_em_thread(_conectar)

def mostrar_passos_da_senha_de_app():
    if messagebox.askyesno("Senha de app", PASSOS_DA_SENHA_DE_APP):
        webbrowser.open(URL_SENHAS_DE_APP)

def criar_pagina_perfis(pagina):
    """Monta a página de gerenciamento de perfis."""
    global _profiles_lb_ref, _profile_details_entries_vars_ref, _current_editing_profile_name_var_ref
    pagina.grid_columnconfigure(1, weight=1)
    pagina.grid_rowconfigure(0, weight=1)

    lista = ctk.CTkFrame(pagina, corner_radius=12)
    lista.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
    tema.titulo_secao(lista, "Perfis salvos").pack(fill="x", padx=14, pady=(12, 6))
    _profiles_lb_ref = tema.criar_listbox(lista, altura=14, width=26)
    _profiles_lb_ref.pack(fill="both", expand=True, padx=14)
    _profiles_lb_ref.bind("<<ListboxSelect>>", carregar_perfil_para_edicao_gui)
    botoes_lista = ctk.CTkFrame(lista, fg_color="transparent")
    botoes_lista.pack(fill="x", padx=14, pady=12)
    ctk.CTkButton(botoes_lista, text="Novo", width=90, command=limpar_formulario_perfil_gui).pack(side="left")
    ctk.CTkButton(botoes_lista, text="Excluir", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("erro"),
                  border_color=tema.cor_par("erro"), command=excluir_perfil_gui).pack(side="right")

    detalhes = ctk.CTkFrame(pagina, corner_radius=12)
    detalhes.grid(row=0, column=1, sticky="nsew")
    detalhes.grid_columnconfigure(1, weight=1)
    tema.titulo_secao(detalhes, "Detalhes do perfil").grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 10))

    _current_editing_profile_name_var_ref = StringVar(detalhes)
    ctk.CTkLabel(detalhes, text="Nome do perfil", anchor="w").grid(row=1, column=0, sticky="w", padx=16, pady=6)
    ctk.CTkEntry(detalhes, textvariable=_current_editing_profile_name_var_ref).grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=6)

    _profile_details_entries_vars_ref = {}
    for linha, (key, rotulo) in enumerate(PROFILE_FIELDS.items(), start=2):
        ctk.CTkLabel(detalhes, text=rotulo, anchor="w").grid(row=linha, column=0, sticky="w", padx=16, pady=6)
        var = StringVar(detalhes)
        ctk.CTkEntry(detalhes, textvariable=var, show="•" if key == "email_senha" else "").grid(row=linha, column=1, sticky="ew", padx=(0, 8), pady=6)
        _profile_details_entries_vars_ref[key] = var
        if key == "curriculo_path":
            ctk.CTkButton(detalhes, text="Procurar...", width=100, command=lambda v=var: selecionar_caminho_para_entry(
                v, [("Currículo", "*.pdf *.docx"), ("Todos", "*.*")])).grid(row=linha, column=2, padx=(0, 16), pady=6)

    import modules.gmail_oauth as gmail_oauth  # Import local: o gmail_oauth usa este módulo
    com_google = gmail_oauth.disponivel()
    acesso = ctk.CTkFrame(detalhes, fg_color="transparent")
    acesso.grid(row=7, column=0, columnspan=3, sticky="w", padx=16, pady=(6, 0))
    if com_google:
        ctk.CTkButton(acesso, text="🔑 Entrar com o Google", width=200, height=36, command=entrar_com_o_google_gui).pack(side="left", padx=(0, 8))
    ctk.CTkButton(acesso, text="❓ Como criar a senha de app", width=220, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=mostrar_passos_da_senha_de_app).pack(side="left")
    dica = (("Gmail: clique em 'Entrar com o Google' e permita o acesso, sem senha nenhuma aqui. Ou use uma senha de app (não a senha normal). "
             if com_google else "Use uma senha de app do Gmail, não a senha normal (o botão acima mostra os passos). ")
            + "A mesma autorização serve para enviar e para ler as respostas na caixa de entrada."
            + (" Tudo fica guardado no Gerenciador de Credenciais do Windows." if keyring else
               " Instale 'keyring' (pip install keyring) para não guardar a senha em texto puro."))
    tema.texto_ajuda(detalhes, dica, wraplength=560).grid(row=8, column=0, columnspan=3, sticky="w", padx=16, pady=(8, 4))

    botoes = ctk.CTkFrame(detalhes, fg_color="transparent")
    botoes.grid(row=9, column=0, columnspan=3, sticky="w", padx=16, pady=(10, 16))
    ctk.CTkButton(botoes, text="💾 Salvar perfil", width=150, height=36, command=salvar_perfil_gui).pack(side="left", padx=(0, 8))
    ctk.CTkButton(botoes, text="🧪 E-mail de teste para mim", width=200, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=testar_envio_email_gui).pack(side="left", padx=(0, 8))
    ctk.CTkButton(botoes, text="📥 Testar caixa de entrada", width=190, height=36, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=testar_caixa_entrada_gui).pack(side="left")

def selecionar_caminho_para_entry(entry_var, file_types):
    """Permite ao usuário selecionar um arquivo para preencher um campo."""
    curr_val = entry_var.get()
    init_dir = os.path.dirname(curr_val) if curr_val and os.path.isdir(os.path.dirname(curr_val)) else os.getcwd()
    filepath = filedialog.askopenfilename(title="Selecione o Arquivo", filetypes=file_types, initialdir=init_dir)
    if filepath:
        entry_var.set(filepath)

def _dados_para_teste():
    """Dados do formulário, com a senha atual caso o campo esteja vazio."""
    nome = _current_editing_profile_name_var_ref.get().strip() or "(perfil em edição)"
    dados = _dados_do_formulario()
    if not dados["email_senha"]:
        dados["email_senha"] = obter_senha_perfil(nome, _current_profiles.get(nome, dados))
    dados["_nome_perfil"] = nome
    if not re.fullmatch(REGEX_EMAIL, dados["email_usuario"]):
        messagebox.showerror("Perfil", "Informe um e-mail de remetente válido.")
        return None
    return dados

def testar_envio_email_gui():
    """Envia um e-mail de teste (com o currículo anexo) do perfil em edição para ele mesmo."""
    import modules.email_manager as email_mgr  # Import local para evitar importação circular
    dados = _dados_para_teste()
    if not dados:
        return

    def _testar():
        ok, detalhe = email_mgr.enviar_email_teste(dados)
        if ok:
            msg_info("Teste de E-mail", f"E-mail de teste enviado para {dados['email_usuario']}. Confira sua caixa de entrada!")
        else:
            msg_erro("Teste de E-mail", f"Falha no teste:\n{detalhe}")

    print_log(f"Enviando e-mail de teste do perfil '{dados['_nome_perfil']}'...")
    executar_em_thread(_testar)

def testar_caixa_entrada_gui():
    """Confere se o app consegue ler a caixa de entrada (IMAP) com a senha do perfil."""
    import modules.inbox_monitor as inbox  # Import local para evitar importação circular
    dados = _dados_para_teste()
    if not dados:
        return

    def _testar():
        ok, detalhe = inbox.testar_conexao(dados)
        (msg_info if ok else msg_erro)("Caixa de Entrada", detalhe)

    print_log(f"Testando acesso IMAP de {dados['email_usuario']}...")
    executar_em_thread(_testar)
