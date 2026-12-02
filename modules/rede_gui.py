"""Telas da sua rede: importar as conexões do LinkedIn, cadastrar quem você conhece, apelidos de empresa e o pedido de indicação."""
import webbrowser
from tkinter import filedialog, messagebox, END

import customtkinter as ctk

import modules.candidaturas as cand_db
import modules.profile_manager as profile_mgr
import modules.rede_contatos as rede
import modules.ui_tema as tema

COMO_EXPORTAR = ("No LinkedIn: Eu > Configurações e privacidade > Privacidade de dados > Obter uma cópia dos seus dados > Conexões. O LinkedIn manda "
                 "um link por e-mail; o arquivo é o Connections.csv. A sua rede fica só neste PC e nunca vai para a IA.")


def abrir(root, modal=True):
    dialogo = tema.criar_dialogo(root, "🤝 Minha rede e indicações", 860, 620)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, COMO_EXPORTAR, wraplength=820).pack(fill="x", padx=16, pady=(14, 6))
    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.pack(fill="x", padx=16)
    situacao = ctk.CTkLabel(topo, text="", anchor="w")
    situacao.pack(side="left")
    quadro, tabela = tema.criar_tabela(dialogo, {"Nome": 220, "Empresa": 220, "Cargo": 220, "Origem": 90}, altura=12)
    quadro.pack(fill="both", expand=True, padx=16, pady=8)
    novo = ctk.CTkFrame(dialogo, fg_color="transparent")
    novo.pack(fill="x", padx=16)
    campos = {}
    for chave, dica, largura in (("nome", "Nome", 200), ("empresa", "Empresa onde trabalha", 220), ("cargo", "Cargo (opcional)", 180)):
        campos[chave] = ctk.CTkEntry(novo, placeholder_text=dica, width=largura)
        campos[chave].pack(side="left", padx=(0, 6))
    apelidos = ctk.CTkTextbox(dialogo, height=70, wrap="word")
    apelidos.pack(fill="x", padx=16, pady=(8, 0))

    def recarregar():
        tabela.delete(*tabela.get_children())
        contatos = cand_db.rede_listar()
        for c in contatos:
            tabela.insert("", END, values=(c["nome"], c["empresa"], c["cargo"], c["origem"]))
        situacao.configure(text=f"{len(contatos)} contato(s) na sua rede")
        apelidos.delete("1.0", END)
        apelidos.insert("1.0", "\n".join(f"{a['apelido']} = {a['empresa']}" for a in cand_db.rede_apelidos())
                        or "# Apelidos de empresa, um por linha (ex.: atacadao = carrefour)")

    def importar(caminho=None):
        caminho = caminho or filedialog.askopenfilename(parent=dialogo, title="Connections.csv do LinkedIn", filetypes=[("CSV", "*.csv")])
        if not caminho:
            return None
        with open(caminho, "rb") as arquivo:
            lidas, novas = rede.importar_do_linkedin(arquivo.read())
        recarregar()
        if not lidas:
            messagebox.showinfo("Minha rede", "Não achei as conexões nesse arquivo. Ele precisa ser o Connections.csv do LinkedIn.", parent=dialogo)
        return lidas, novas

    def adicionar():
        if rede.adicionar(campos["nome"].get(), campos["empresa"].get(), campos["cargo"].get()):
            for campo in campos.values():
                campo.delete(0, END)
            recarregar()
            return True
        messagebox.showinfo("Minha rede", "Preencha o nome e a empresa (ou essa pessoa já está na lista).", parent=dialogo)
        return False

    def guardar_apelidos():
        for linha in apelidos.get("1.0", END).splitlines():
            if "=" in linha and not linha.strip().startswith("#"):
                apelido, empresa = linha.split("=", 1)
                if rede.chave_da_empresa(apelido) and rede.chave_da_empresa(empresa):
                    cand_db.rede_apelido_salvar(rede.chave_da_empresa(apelido), rede.chave_da_empresa(empresa))
        recarregar()

    ctk.CTkButton(topo, text="📥 Importar do LinkedIn", width=190, command=importar).pack(side="right")
    ctk.CTkButton(novo, text="➕ Adicionar", width=110, command=adicionar).pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, height=36, command=dialogo.destroy).pack(side="right")
    ctk.CTkButton(barra, text="Guardar apelidos", width=150, height=36, command=guardar_apelidos).pack(side="right", padx=8)
    recarregar()
    refs = {"dialogo": dialogo, "tabela": tabela, "campos": campos, "apelidos": apelidos, "importar": importar, "adicionar": adicionar,
            "guardar_apelidos": guardar_apelidos}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def abrir_pedido(root, acao, ao_terminar=None, modal=True):
    """O pedido de indicação de uma linha de O que fazer hoje: a mensagem pronta (você edita), copiar e abrir o LinkedIn, e o que aconteceu."""
    contato = cand_db.rede_obter(acao["registro_id"])
    if not contato:
        return None
    primeiro = (profile_mgr.get_active_profile_data("seu_primeiro_nome") or "").strip()
    dialogo = tema.criar_dialogo(root, f"Pedir indicação a {contato['nome']}", 640, 430)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, f"{contato['nome']} ({contato['cargo'] or 'cargo não informado'}) trabalha na {contato['empresa']}. " + rede.DICA_DA_GUPY,
                     wraplength=600).pack(fill="x", padx=16, pady=(14, 6))
    caixa = ctk.CTkTextbox(dialogo, height=170, wrap="word")
    caixa.insert("1.0", rede.mensagem_de_pedido(contato, acao.get("empresa") or contato["empresa"], acao.get("cargo"), primeiro))
    caixa.pack(fill="both", expand=True, padx=16, pady=6)

    def terminar():
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()

    def copiar_e_abrir():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(caixa.get("1.0", END).strip())
        webbrowser.open(contato["url"] or "https://www.linkedin.com/messaging/")

    def ja_pedi():
        rede.registrar_pedido(contato["id"], acao.get("empresa") or contato["empresa"], acao.get("cargo") or "", acao.get("ref_tipo") or "", acao.get("ref_id"))
        cand_db.marcar_acao(acao["chave"])
        terminar()

    def nao_quero():
        cand_db.marcar_acao(acao["chave"])
        terminar()

    ctk.CTkButton(barra, text="✔ Já pedi", width=110, height=36, command=ja_pedi).pack(side="right")
    ctk.CTkButton(barra, text="📋 Copiar e abrir o LinkedIn", width=220, height=36, command=copiar_e_abrir).pack(side="right", padx=8)
    ctk.CTkButton(barra, text="Não quero pedir", width=140, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=nao_quero).pack(side="left")
    refs = {"dialogo": dialogo, "caixa": caixa, "copiar_e_abrir": copiar_e_abrir, "ja_pedi": ja_pedi, "nao_quero": nao_quero}
    if modal:
        tema.exibir_modal(dialogo)
    return refs
