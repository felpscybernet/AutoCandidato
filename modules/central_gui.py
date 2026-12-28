"""Início: o estado de cada serviço, o que fazer hoje, o resumo do dia e as últimas atividades, tudo num lugar só."""
import threading
import webbrowser
from datetime import datetime
from tkinter import END, TclError

import customtkinter as ctk

from .utils import converter_data, na_ui, print_log
import modules.automacoes as automacoes
import modules.barra_de_copia as barra_de_copia
import modules.candidaturas as cand_db
import modules.candidaturas_gui as candidaturas_gui
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.fontes_de_vagas as fontes
import modules.ia_cliente as ia
import modules.painel_da_busca as painel_da_busca
import modules.plano_de_estudos as plano_de_estudos
import modules.plano_de_estudos_gui as plano_de_estudos_gui
import modules.inbox_monitor as inbox
import modules.laboratorio_gui as laboratorio_gui
import modules.post_automatico as post_automatico
import modules.post_gui as post_gui
import modules.processo_gui as processo_gui
import modules.proximas_acoes as proximas_acoes
import modules.rede_gui as rede_gui
import modules.energia as energia
import modules.revisao_gui as revisao_gui
import modules.robo_gui as robo_gui
import modules.ui_tema as tema
import modules.whatsapp_automation as wpp
import modules.whatsapp_gui as whatsapp_gui
import modules.whatsapp_seguranca as seguranca

INTERVALO_MS = 15_000
COR_DA_SITUACAO = {diagnostico.OK: "sucesso", diagnostico.AVISO: "aviso", diagnostico.ERRO: "erro"}
ABA_DA_ACAO = {proximas_acoes.ANOTAR: "Diário da entrevista", proximas_acoes.PROPOSTA: "Proposta"}

_refs = {}


def _quando(texto):
    data = converter_data(texto)
    return f"{data:%d/%m às %H:%M}" if data else "ainda não"

def estado_dos_servicos():
    """[(serviço, situação, detalhe)] para os cartões do Início. Só lê: nada aqui envia ou muda alguma coisa."""
    pausa = seguranca.pausa_ativa()
    if pausa:
        whatsapp = (diagnostico.AVISO, f"Pausado até {pausa['pausa_ate']:%d/%m %H:%M}")
    elif wpp.monitoramento_ativo():
        whatsapp = (diagnostico.OK, (wpp.ultimo_status() or "Monitorando")[:70])
    else:
        whatsapp = (diagnostico.ERRO, "Parado: nada é lido nem enviado")
    usuario = inbox._dados_perfil_ativo_email()
    gmail = cand_db.meta_obter(f"inbox_ultima_verificacao:{usuario}")
    linkedin = cand_db.meta_obter(f"linkedin_ultima_verificacao:{usuario}")
    backup = cand_db.meta_obter("ultimo_backup")
    sites = cand_db.meta_obter(fontes.META_ULTIMA_LEITURA)
    return [("WhatsApp", *whatsapp),
            ("Gmail", diagnostico.OK if gmail else diagnostico.AVISO, f"Conferido em {_quando(gmail)}"),
            ("Inteligência artificial", diagnostico.OK if ia.ia_configurada() else diagnostico.ERRO,
             f"{ia.provedor()}. " + ia.camada.texto_da_cota(ia.chamadas_hoje(), config_mgr.get_config()) if ia.ia_configurada() else "Sem chave configurada"),
            ("Banco de dados", diagnostico.OK if backup else diagnostico.AVISO, f"Última cópia: {_quando(backup)}"),
            ("LinkedIn", diagnostico.OK if linkedin else diagnostico.AVISO, f"Alertas lidos em {_quando(linkedin)}"),
            ("Sites de vagas", diagnostico.OK if sites else diagnostico.AVISO, f"Lidos em {_quando(sites)}" + (f". {energia.texto()}" if energia.texto() else ""))]

def resumo_de_hoje(momento=None):
    """Números de hoje, da meia-noite até agora."""
    momento = momento or datetime.now()
    meia_noite = momento.replace(hour=0, minute=0, second=0, microsecond=0)
    return cand_db.resumo_do_periodo(dias=(momento - meia_noite).total_seconds() / 86400, fim=momento)

def texto_das_entrevistas(proximas):
    if not proximas:
        return "Nenhuma entrevista marcada."
    return "\n".join(f"{(e['data_hora'] or '')[:16]}  {e['empresa'] or e['vaga'] or 'Entrevista'}"
                     + (" (a confirmar)" if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else "") for e in proximas[:4])


def criar_pagina(pagina, root, caminho_log, copiar_relatorio, verificar_sistema, gerar_relatorio, mostrar_pagina=None):
    _refs.update(root=root, pagina=pagina, caminho_log=caminho_log, cartoes={}, numeros={}, mostrar_pagina=mostrar_pagina, acoes={}, acoes_na_tela=None)
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(4, weight=1)

    servicos = ctk.CTkFrame(pagina, fg_color="transparent")
    servicos.grid(row=0, column=0, sticky="ew")
    for coluna, (nome, _, _) in enumerate(estado_dos_servicos()):
        servicos.grid_columnconfigure(coluna, weight=1, uniform="servico")
        card = ctk.CTkFrame(servicos, corner_radius=12, fg_color=tema.cor_par("card"), border_width=1, border_color=tema.cor_par("borda"))
        card.grid(row=0, column=coluna, sticky="nsew", padx=(0 if coluna == 0 else 8, 0))
        ctk.CTkLabel(card, text=nome, font=tema.fonte(12), text_color=tema.cor_par("texto_secundario"), anchor="w").pack(fill="x", padx=12, pady=(10, 0))
        situacao = ctk.CTkLabel(card, text="", font=tema.fonte(14, True), anchor="w")
        situacao.pack(fill="x", padx=12)
        detalhe = ctk.CTkLabel(card, text="", font=tema.fonte(11), text_color=tema.cor_par("texto_secundario"), anchor="w",
                               justify="left", wraplength=150)
        detalhe.pack(fill="x", padx=12, pady=(0, 10))
        _refs["cartoes"][nome] = (situacao, detalhe)

    numeros = ctk.CTkFrame(pagina, fg_color="transparent")
    numeros.grid(row=1, column=0, sticky="ew", pady=(12, 0))
    for coluna, (chave, titulo, sub) in enumerate((("recebidas", "Vagas hoje", "recebidas"), ("enviadas", "Currículos hoje", "enviados"),
                                                   ("respostas", "Respostas hoje", "de recrutadores"), ("agendadas", "Na fila", "esperando a vez"),
                                                   ("tarefas_pendentes", "Tarefas", "link ou presencial"))):
        numeros.grid_columnconfigure(coluna, weight=1, uniform="numero")
        card, valor, _ = tema.criar_card_kpi(numeros, titulo, "0", sub)
        card.grid(row=0, column=coluna, sticky="nsew", padx=(0 if coluna == 0 else 8, 0))
        _refs["numeros"][chave] = valor

    barra_acoes = ctk.CTkFrame(pagina, fg_color="transparent")
    barra_acoes.grid(row=2, column=0, sticky="ew", pady=(12, 0))
    barra_acoes.grid_columnconfigure(0, weight=1)
    topo_acoes = ctk.CTkFrame(barra_acoes, fg_color="transparent")
    topo_acoes.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    _refs["titulo_acoes"] = tema.titulo_secao(topo_acoes, "O que fazer hoje")
    _refs["titulo_acoes"].pack(side="left")
    for texto, comando in (("⏰ Amanhã", adiar_acao), ("✖ Não vou fazer", dispensar_acao), ("✔ Feito", concluir_acao), ("↗ Abrir", abrir_acao)):
        ctk.CTkButton(topo_acoes, text=texto, width=120, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=comando).pack(side="right", padx=(6, 0))
    quadro_acoes, _refs["tree_acoes"] = tema.criar_tabela(barra_acoes, {"O quê": 150, "Vaga": 320, "Detalhe": 420, "Quando": 100}, altura=5)
    quadro_acoes.grid(row=1, column=0, sticky="ew")
    _refs["tree_acoes"].bind("<Double-1>", lambda e: abrir_acao())

    barra = ctk.CTkFrame(pagina, fg_color="transparent")
    barra.grid(row=3, column=0, sticky="ew", pady=(12, 6))
    tema.titulo_secao(barra, "Últimas atividades").pack(side="left")
    ferramentas = {"📄 Relatório do projeto": gerar_relatorio, "📋 Copiar relatório": copiar_relatorio, "🩺 Verificar o sistema": verificar_sistema}
    _refs["ferramentas"] = ferramentas  # A aba Novas funções abre a lista completa com os mesmos comandos
    for texto, comando in (("✍ Post do dia", lambda: post_gui.abrir(root)), ("📈 Minha busca", lambda: painel_da_busca.abrir(root)), ("🧰 Ferramentas", lambda: abrir_ferramentas(root, ferramentas)),
                           ("🔄 Verificar agora", lambda: automacoes.executar_agora(manual=True))):
        ctk.CTkButton(barra, text=texto, width=150, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=comando).pack(side="right", padx=(6, 0))

    area = ctk.CTkFrame(pagina, fg_color="transparent")
    area.grid(row=4, column=0, sticky="nsew")
    area.grid_columnconfigure(0, weight=3)
    area.grid_columnconfigure(1, weight=1)
    area.grid_rowconfigure(0, weight=1)
    _refs["atividades"] = ctk.CTkTextbox(area, wrap="word", state="disabled", font=tema.fonte(12))
    _refs["atividades"].grid(row=0, column=0, sticky="nsew")
    lateral = ctk.CTkFrame(area, corner_radius=12)
    lateral.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
    tema.titulo_secao(lateral, "Próximas entrevistas").pack(fill="x", padx=12, pady=(10, 4))
    # O que fica embaixo é empacotado primeiro: a lista de entrevistas usa o resto do espaço
    _refs["abrir_estudo"] = ctk.CTkButton(lateral, text="📅 Abrir o plano de estudos", fg_color="transparent", border_width=1,
                                          text_color=tema.cor_par("texto"), command=lambda: plano_de_estudos_gui.abrir(root))
    _refs["abrir_estudo"].pack(side="bottom", fill="x", padx=12, pady=(0, 10))
    _refs["estudo"] = ctk.CTkLabel(lateral, text="", anchor="nw", justify="left", wraplength=240)
    _refs["estudo"].pack(side="bottom", fill="x", padx=12, pady=(0, 6))
    tema.titulo_secao(lateral, "Estudo de hoje").pack(side="bottom", fill="x", padx=12, pady=(0, 4))
    _refs["entrevistas"] = ctk.CTkLabel(lateral, text="", anchor="nw", justify="left", wraplength=240)
    _refs["entrevistas"].pack(fill="both", expand=True, padx=12, pady=(0, 10))

    atualizar()
    root.after(INTERVALO_MS, _ciclo)

def _abrir_ficha(root):
    import modules.ficha_gui as ficha_gui  # Import local: só esta tela usa o leitor de PDF
    ficha_gui.abrir(root)

def opcoes_das_ferramentas(root, comandos):
    """Nome -> o que abre, de tudo o que a lista de Ferramentas oferece. A aba Novas funções usa a mesma lista, para a busca achar tudo."""
    opcoes = {"🤖 Robô de respostas": lambda: robo_gui.abrir_historico(root, candidaturas_gui.abrir_respostas),
              "🧾 Revisar vagas pelo teclado": lambda: revisao_gui.abrir_lote(root, whatsapp_gui.atualizar), "💰 Salários e benefícios": lambda: revisao_gui.abrir_beneficios(root),
              "📍 Feirões e comparecimentos": lambda: revisao_gui.abrir_comparecimentos(root), "📁 Meus documentos": lambda: revisao_gui.abrir_cofre(root),
              "📓 Diário da busca": lambda: revisao_gui.abrir_diario(root), "🤝 Minha rede e indicações": lambda: rede_gui.abrir(root),
              "🧩 Meus projetos": lambda: revisao_gui.abrir_projetos(root),
              "📝 Preencher ficha de cadastro (PDF)": lambda: _abrir_ficha(root),
              "⚡ Ritmo da busca": lambda: revisao_gui.abrir_ritmo(root), "🎉 Fui contratado": lambda: revisao_gui.abrir_ritmo(root), "🏃 Maratona de inscrições": lambda: barra_de_copia.abrir_maratona(root, atualizar_acoes), **comandos,
              "🗓 Verificação da semana": lambda: laboratorio_gui.abrir_verificacao(root),
              "✅ Prontidão dos robôs": lambda: laboratorio_gui.abrir_prontidao(root), "🛠 Reparar o app": lambda: laboratorio_gui.abrir_reparo(root), "🎯 Medir a leitura da IA": lambda: laboratorio_gui.abrir_medicao(root),
              "🧬 Versões dos prompts": lambda: laboratorio_gui.abrir_versoes(root), "🧪 Cobertura dos testes": lambda: laboratorio_gui.abrir_cobertura(root),
              "🔀 Experimentos A/B": lambda: laboratorio_gui.abrir_experimentos(root), "🩺 Supervisor de tarefas": lambda: laboratorio_gui.abrir_supervisor(root),
              "🧰 Auditor do ambiente": lambda: laboratorio_gui.abrir_auditor(root),
              "📱 Página do celular (Wi-Fi de casa)": lambda: abrir_pagina_do_celular(root),
              "🔒 O que a IA vê": lambda: laboratorio_gui.abrir_o_que_a_ia_ve(root),
              "📸 Fotografar o WhatsApp agora": lambda: laboratorio_gui.fotografar_whatsapp(root),
              "📊 Relatórios do laboratório": lambda: laboratorio_gui.abrir_relatorios(root, [nome for nome in opcoes if nome != "📊 Relatórios do laboratório"])}
    return opcoes

def abrir_ferramentas(root, comandos):
    """O que não precisa ficar na frente todo dia."""
    dialogo = tema.criar_dialogo(root, "Ferramentas", 420, 670)
    opcoes = opcoes_das_ferramentas(root, comandos)

    def executar(comando, nome=""):
        dialogo.destroy()
        try:
            import modules.relatorios_laboratorio as relatorios  # Import local: só conta o uso, no seu PC
            relatorios.registrar_uso(nome)
        except Exception:
            pass  # Contar o uso nunca atrapalha abrir a ferramenta
        comando()

    lista = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")  # São muitas: a lista rola
    lista.pack(fill="both", expand=True, padx=8, pady=(4, 8))
    for texto, comando in opcoes.items():
        ctk.CTkButton(lista, text=texto, anchor="w", height=38, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda c=comando, t=texto: executar(c, t)).pack(fill="x", padx=8, pady=(8, 0))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return {"dialogo": dialogo, "opcoes": opcoes}

def comandos_das_ferramentas():
    return _refs.get("ferramentas", {})

def abrir_todas_as_ferramentas(root):
    return abrir_ferramentas(root, comandos_das_ferramentas())

EM_CASA, DE_FORA = "Em casa", "Fora de casa"
SITE_DO_TAILSCALE = "https://tailscale.com/download"

def abrir_pagina_do_celular(root):
    """Liga e desliga a página do celular e mostra o que digitar no celular: o endereço de casa (mesmo Wi-Fi) e, com o Tailscale, o de fora de casa."""
    import modules.servidor_mobile as servidor_mobile  # Import local: só esta janela usa
    dialogo = tema.criar_dialogo(root, "Página do celular", 520, 840)
    tema.texto_ajuda(dialogo, "Em casa, com o PC e o celular no mesmo Wi-Fi, abra no navegador do celular o endereço abaixo e mande o texto ou a foto "
                              "de uma vaga: ela segue as mesmas regras das vagas da Rainha. Na primeira vez, a página pede o código. Fora de "
                              "casa, use o Tailscale (mais abaixo) ou o bot do Telegram.", wraplength=480).pack(fill="x", padx=16, pady=(14, 8))
    endereco = ctk.CTkLabel(dialogo, text="", font=tema.fonte(18, True), wraplength=480, justify="left", anchor="w")
    endereco.pack(fill="x", padx=16, pady=(4, 2))
    situacao = ctk.CTkLabel(dialogo, text="", wraplength=480, justify="left", anchor="w", text_color=tema.cor_par("texto_secundario"))
    situacao.pack(fill="x", padx=16, pady=(0, 8))
    fora_de_casa = ctk.CTkLabel(dialogo, text="", wraplength=480, justify="left", anchor="w")
    fora_de_casa.pack(fill="x", padx=16, pady=(0, 4))
    botoes_fora = ctk.CTkFrame(dialogo, fg_color="transparent", height=1)  # Sem botões, não ocupa espaço (o padrão do CTkFrame é 200 de altura)
    botoes_fora.pack(fill="x", padx=16, pady=(0, 8))
    ligar_fora = ctk.CTkButton(botoes_fora, text="Ligar o acesso de fora de casa", width=230, command=lambda: ligar_acesso_de_fora())
    baixar = ctk.CTkButton(botoes_fora, text="Baixar o Tailscale", width=150, command=lambda: webbrowser.open(SITE_DO_TAILSCALE))
    conferir = ctk.CTkButton(botoes_fora, text="Conferir de novo", width=140, fg_color="transparent", border_width=1,
                             text_color=tema.cor_par("texto"), command=lambda: mostrar())
    junto = ctk.CTkCheckBox(dialogo, text="Ligar junto com o app, para o celular achar a página sempre", command=lambda: guardar_junto())
    junto.pack(fill="x", padx=16, pady=(0, 8))
    if config_mgr.get_config().get("celular_na_rede_ativo"):
        junto.select()
    app_android = ctk.CTkLabel(dialogo, text="", wraplength=480, justify="left", anchor="w")
    app_android.pack(fill="x", padx=16, pady=(0, 8))
    escolha_qr = ctk.CTkSegmentedButton(dialogo, values=[EM_CASA, DE_FORA], command=lambda _valor: desenhar_qr())
    imagem_qr = ctk.CTkLabel(dialogo, text="")
    imagem_qr.pack(pady=(0, 4))
    legenda_qr = ctk.CTkLabel(dialogo, text="", wraplength=480, justify="center", text_color=tema.cor_par("texto_secundario"))
    legenda_qr.pack(fill="x", padx=16)
    botoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    botoes.pack(side="bottom", fill="x", padx=16, pady=14)

    def desenhar_qr():
        """QR Code com o endereço e o código: a câmera do celular abre a página já logada (a foto do QR nunca sai do PC)."""
        de_fora = bool(servidor_mobile.endereco_de_fora()) and escolha_qr.get() == DE_FORA
        link = servidor_mobile.link_de_pareamento(de_fora=de_fora)
        if not link:
            imagem_qr.configure(image=None, text="")
            legenda_qr.configure(text="")
            return
        try:
            import io
            from PIL import Image
            foto = Image.open(io.BytesIO(servidor_mobile.qr_png(link)))
            imagem = ctk.CTkImage(light_image=foto, dark_image=foto, size=(220, 220))
            imagem_qr.configure(image=imagem, text="")
            imagem_qr.imagem = imagem  # Sem guardar a referência, o Tk apaga a figura
            legenda_qr.configure(text=("📷 QR Code do endereço de fora de casa (o celular precisa estar com o Tailscale ligado): a página abre já com o código. "
                                       "Esse endereço funciona em casa também." if de_fora else
                                       "📷 Aponte a câmera do celular para este QR Code: a página abre já com o código. "
                                       "Com o app Android instalado, toque em \"Abrir no app\"."))
        except Exception as e:  # Sem o QR a janela continua útil: o endereço e o código aparecem em texto
            print_log(f"Página do celular: não deu para desenhar o QR Code ({e.__class__.__name__}).")
            legenda_qr.configure(text="Não deu para desenhar o QR Code: digite o endereço e o código no celular.")

    def mostrar():
        servidor_mobile.renovar()  # VPN ligada ou desligada, ou outro Wi-Fi, mudam o endereço: mostra o de agora
        estado_fora, fora = servidor_mobile.acesso_de_fora()
        for botao in (ligar_fora, baixar, conferir):
            botao.pack_forget()
        if estado_fora == "pronto":
            fora_de_casa.configure(text=(f"🌐 Fora de casa (Tailscale): {fora}\nO celular também precisa estar com o Tailscale ligado. Esse endereço funciona em casa também."
                                         if fora else "🌐 Tailscale pronto neste PC. Ligue a página para ver o endereço de fora de casa."))
        elif estado_fora == "opcao_desligada":
            fora_de_casa.configure(text="🌐 Tailscale encontrado neste PC. Falta ligar o acesso de fora de casa: a página passa a atender também o endereço "
                                        "do Tailscale (o código continua valendo).")
            ligar_fora.pack(side="left")
        else:
            fora_de_casa.configure(text="🌐 Fora de casa: instale o Tailscale (grátis) no PC e no celular e entre com a mesma conta nos dois. Depois clique em "
                                        "Conferir de novo: aparece um endereço que começa com 100 e funciona em qualquer lugar.")
            baixar.pack(side="left")
            conferir.pack(side="left", padx=(8, 0))
        if fora and not escolha_qr.winfo_manager():
            escolha_qr.set(DE_FORA)  # Na primeira vez que o endereço de fora aparece, o QR é o dele (vale em casa e na rua)
            escolha_qr.pack(before=imagem_qr, pady=(0, 6))
        elif not fora and escolha_qr.winfo_manager():
            escolha_qr.pack_forget()
            escolha_qr.set(EM_CASA)
        desenhar_qr()
        if servidor_mobile.ligada():
            endereco.configure(text=f"Em casa: {servidor_mobile.endereco()}\nCódigo: {servidor_mobile.codigo()}")
            app_android.configure(text=f"📱 App Android: no navegador do celular abra {servidor_mobile.endereco()}/AutoCandidato.apk, baixe e instale "
                                       "(o Android pede para permitir instalar de fora da loja: a decisão é sua). Depois abra o app e digite o endereço acima.")
            situacao.configure(text="Ligada. Se o Windows perguntar se o Python pode usar a rede, a decisão é sua: sem permitir, o celular "
                                    "não consegue abrir a página. Só aparelhos da rede de casa (ou do seu Tailscale) são atendidos.")
            alternar.configure(text="Desligar")
        else:
            endereco.configure(text="Desligada")
            app_android.configure(text="")
            situacao.configure(text="Clique em Ligar para ver o endereço e o código.")
            alternar.configure(text="Ligar")

    def ligar_ou_desligar():
        if servidor_mobile.ligada():
            servidor_mobile.desligar()
        else:
            try:
                servidor_mobile.ligar()
            except OSError as e:
                situacao.configure(text=f"Não deu para ligar: {e}")
                return
        mostrar()

    def guardar_junto():
        config_mgr.definir_valor("celular_na_rede_ativo", bool(junto.get()))

    def ligar_acesso_de_fora():
        config_mgr.definir_valor("celular_pela_internet_tailscale", True)
        if not junto.get():  # O acesso de fora só serve com a página de pé: ela passa a abrir junto com o app
            junto.select()
            guardar_junto()
        if servidor_mobile.ligada():  # A página só passa a escutar o Tailscale quando é ligada de novo
            servidor_mobile.desligar()
            try:
                servidor_mobile.ligar()
            except OSError as e:
                situacao.configure(text=f"Não deu para ligar: {e}")
        mostrar()

    def trocar():
        servidor_mobile.trocar_codigo()
        mostrar()
        situacao.configure(text="Código novo: os celulares que já tinham entrado vão pedir o código de novo.")

    alternar = ctk.CTkButton(botoes, text="Ligar", width=120, command=ligar_ou_desligar)
    alternar.pack(side="left")
    ctk.CTkButton(botoes, text="Trocar o código", width=140, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=trocar).pack(side="left", padx=(8, 0))
    ctk.CTkButton(botoes, text="Fechar", width=100, command=dialogo.destroy).pack(side="right")
    mostrar()
    return {"dialogo": dialogo, "endereco": endereco, "situacao": situacao, "alternar": ligar_ou_desligar, "trocar": trocar,
            "fora_de_casa": fora_de_casa, "ligar_fora": ligar_acesso_de_fora, "mostrar": mostrar, "escolha_qr": escolha_qr, "junto": junto}

def _ciclo():
    root = _refs.get("root")
    try:
        if _refs["pagina"].winfo_ismapped():
            atualizar(em_segundo_plano=True)
        root.after(INTERVALO_MS, _ciclo)
    except (TclError, AttributeError):
        pass  # A janela foi fechada

def atualizar_acoes_em_segundo_plano():
    """A lista 'O que fazer hoje' consulta o banco muitas vezes: é montada fora da janela e a janela só desenha o que ficou pronto (sem travar)."""
    if _refs.get("montando_acoes"):
        return
    _refs["montando_acoes"] = True

    def montar():
        try:
            acoes = proximas_acoes.listar()
        except Exception as e:  # Esta lista nunca pode impedir o app de abrir
            print_log(f"Não foi possível montar 'O que fazer hoje': {e}")
            acoes = None
        na_ui(_desenhar_acoes_prontas, acoes)

    threading.Thread(target=montar, daemon=True).start()

def _desenhar_acoes_prontas(acoes):
    _refs["montando_acoes"] = False
    if acoes is None:
        return
    try:
        atualizar_acoes(acoes)
    except TclError:
        pass  # A janela foi fechada enquanto a lista era montada

def atualizar_acoes(acoes=None):
    """Só redesenha a tabela se algo mudou: assim a linha que você selecionou não se perde. Sem `acoes`, monta a lista agora."""
    acoes = proximas_acoes.listar() if acoes is None else acoes
    na_tela = [(a["chave"], a["tipo"], a["detalhe"]) for a in acoes]
    if na_tela == _refs["acoes_na_tela"]:
        return
    tree = _refs["tree_acoes"]
    tree.delete(*tree.get_children())
    _refs["acoes"].clear()
    for acao in acoes:
        quando = f"{acao['quando']:%d/%m %H:%M}" if acao["quando"] else "—"
        _refs["acoes"][tree.insert("", END, values=(acao["tipo"], acao["titulo"], acao["detalhe"], quando))] = acao
    _refs["acoes_na_tela"] = na_tela
    feitas, meta = painel_da_busca.meta_da_semana()
    titulo = f"O que fazer hoje ({len(acoes)})" if acoes else "O que fazer hoje: nada pendente"
    _refs["titulo_acoes"].configure(text=f"{titulo}   •   Semana: {feitas} de {meta} candidaturas" if meta else titulo)

def _acao_selecionada():
    selecao = _refs["tree_acoes"].selection()
    if not selecao:
        tema.mostrar_toast(_refs["root"], "O que fazer hoje", "Selecione uma linha da tabela.", tipo="info")
        return None
    return _refs["acoes"].get(selecao[0])

def abrir_acao():
    """Leva direto ao que a ação pede: a resposta pronta, a entrevista, o link ou a vaga."""
    acao = _acao_selecionada()
    if not acao:
        return
    if acao["pagina"] == "manutencao":
        laboratorio_gui.abrir_verificacao(_refs["root"])
    elif acao["pagina"] == "reengajar":
        candidaturas_gui.abrir_respostas(acao["candidatura_id"], reengajar=True)
    elif acao["pagina"] == "comprovante":
        candidaturas_gui.abrir_comprovante(acao["candidatura_id"], ao_terminar=atualizar_acoes)
    elif acao["pagina"] == "silencio":
        tema.mostrar_toast(_refs["root"], acao["titulo"], acao["detalhe"], tipo="info", duracao_ms=30000)
    elif acao["pagina"] == "dados":
        revisao_gui.abrir_confirmar_dados(_refs["root"], ao_terminar=atualizar_acoes)
    elif acao["pagina"] == "preencher_dados":
        revisao_gui.abrir_preencher_dados(_refs["root"], ao_terminar=atualizar_acoes)
    elif acao["pagina"] == "indicacao":
        rede_gui.abrir_pedido(_refs["root"], acao, ao_terminar=atualizar_acoes)
    elif acao["pagina"] == "retorno":
        candidaturas_gui.abrir_mensagem_de_volta(acao["registro_id"])
        atualizar_acoes()
    elif acao["pagina"] in ("vinculo", "autoria"):
        (candidaturas_gui.abrir_vinculo if acao["pagina"] == "vinculo" else candidaturas_gui.abrir_autoria)(acao["registro_id"])
        atualizar_acoes()
    elif acao["tipo"] == proximas_acoes.RETORNAR:
        candidaturas_gui.abrir_detalhes(acao["candidatura_id"])
    elif acao["post_id"] or acao["pagina"] == "post":
        post_gui.abrir(_refs["root"])
    elif acao["pagina"] == "processo":
        processo_gui.abrir(_refs["root"], acao["candidatura_id"], aba=ABA_DA_ACAO.get(acao["tipo"], "Etapas"))
    elif acao["tipo"] in (proximas_acoes.RESPONDER, proximas_acoes.AGRADECER) or acao["pagina"] == "responder":
        candidaturas_gui.abrir_respostas(acao["candidatura_id"], agradecer=acao["tipo"] == proximas_acoes.AGRADECER)
    elif acao["candidatura_id"]:
        candidaturas_gui.abrir_entrevista(acao["candidatura_id"])
    elif acao["link"]:
        webbrowser.open(acao["link"] if "://" in acao["link"] else "https://" + acao["link"])
        barra_de_copia.abrir(_refs["root"], proximas_acoes.vagas._perfil_envio())
    elif acao["vaga_id"]:
        whatsapp_gui.ver_vaga(cand_db.obter_vaga_recebida(acao["vaga_id"]))
    elif _refs["mostrar_pagina"]:
        _refs["mostrar_pagina"](acao["pagina"])

def _aplicar_na_acao(comando):
    acao = _acao_selecionada()
    if acao:
        comando(acao)
        atualizar_acoes()

def concluir_acao():
    _aplicar_na_acao(proximas_acoes.concluir)

def dispensar_acao():
    _aplicar_na_acao(proximas_acoes.dispensar)

def adiar_acao():
    _aplicar_na_acao(proximas_acoes.adiar)

def atualizar(em_segundo_plano=False):
    """Só lê o banco e o log, sem rede. Com `em_segundo_plano`, a parte mais pesada (a lista 'O que fazer hoje') é montada fora da janela."""
    for nome, situacao, detalhe in estado_dos_servicos():
        rotulo, texto = _refs["cartoes"][nome]
        rotulo.configure(text={diagnostico.OK: "● Funcionando", diagnostico.AVISO: "● Atenção", diagnostico.ERRO: "● Parado"}[situacao],
                         text_color=tema.cor_par(COR_DA_SITUACAO[situacao]))
        texto.configure(text=detalhe)
    resumo = resumo_de_hoje()
    for chave, valor in _refs["numeros"].items():
        valor.configure(text=str(resumo[chave]))
    _refs["entrevistas"].configure(text=texto_das_entrevistas(resumo["proximas"]))
    try:
        _refs["estudo"].configure(text=plano_de_estudos.tarefa_de_hoje() or "Nada pendente de estudo hoje.")
    except Exception as e:  # O plano nunca pode impedir o app de abrir
        print_log(f"Não foi possível ler o estudo de hoje: {e}")
    if em_segundo_plano:
        atualizar_acoes_em_segundo_plano()
    else:
        try:
            atualizar_acoes()
        except Exception as e:  # Esta lista nunca pode impedir o app de abrir
            print_log(f"Não foi possível montar 'O que fazer hoje': {e}")
    caixa = _refs["atividades"]
    caixa.configure(state="normal")
    caixa.delete("1.0", END)
    caixa.insert("1.0", "\n".join(reversed(diagnostico.ler_log(_refs["caminho_log"], limite=40))))
    caixa.configure(state="disabled")

def avisar_post_pronto(resultado):
    if resultado.get("post_publicado"):
        tema.mostrar_toast(_refs["root"], "✅ Post publicado no LinkedIn", "O post de hoje saiu no seu perfil.", tipo="sucesso", duracao_ms=30000)
    if resultado.get("post_id"):
        texto = f"Sai sozinho a partir das {post_automatico.hora()}h, se você não descartar." if post_automatico.ligado() else "Confira o texto e publique no LinkedIn: o app não publica sozinho."
        tema.mostrar_toast(_refs["root"], "✍ Post de hoje pronto", texto, tipo="info", acao=lambda: post_gui.abrir(_refs["root"]), texto_acao="Abrir", duracao_ms=30000)

def mostrar_resumo_do_dia():
    """Ao abrir o app: o que aconteceu nas últimas 24 horas."""
    resumo = cand_db.resumo_do_periodo(dias=1)
    if resumo["recebidas"] or resumo["enviadas"] or resumo["respostas"] or resumo["proximas"]:
        tema.mostrar_toast(_refs.get("root"), "☀ Últimas 24 horas", f"{resumo['recebidas']} vaga(s), {resumo['enviadas']} currículo(s) enviado(s), "
                           f"{resumo['respostas']} resposta(s), {resumo['agendadas']} na fila.", tipo="info", duracao_ms=12000)
    print_log(f"Últimas 24 horas: {resumo['recebidas']} vaga(s), {resumo['enviadas']} enviada(s), {resumo['respostas']} resposta(s).")
