"""Tela do post do dia: os rascunhos de cada dia, o texto para conferir e os caminhos para publicar no LinkedIn, no X e no Facebook. Os robôs
do Chrome chamados daqui (LinkedIn e Facebook) só escrevem: quem clica em Publicar é você. No X, a caixa de postar abre com o resumo, ou o
app posta pela API oficial do X, depois da sua confirmação."""
import webbrowser
from datetime import date
from tkinter import END, TclError, messagebox

import customtkinter as ctk

from .utils import executar_em_thread, na_ui, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.linkedin_api as linkedin_api
import modules.post_automatico as post_automatico
import modules.post_facebook as post_facebook
import modules.post_linkedin as post_linkedin
import modules.post_navegador as post_navegador
import modules.post_redes as post_redes
import modules.ui_tema as tema
import modules.x_api as x_api

AJUDA = ("O app escreve e você decide. Em 🤖 Escrever no LinkedIn, o Chrome abre com o texto já na caixa de publicação, e você só clica em Publicar. "
         "Para deixar a semana pronta: prepare os rascunhos, cole cada um no LinkedIn e clique no relógio ao lado de Publicar, que é o agendador do próprio LinkedIn. "
         "Em Abrir no X, um resumo de até 280 caracteres já vai na caixa de postar; com 🔗 Conectar o X, o app posta pela API oficial do X. "
         "Em 🤖 Escrever no Facebook, o Chrome do robô escreve o post, e quem clica em Publicar é você.")
AJUDA_AUTOMATICO = ("Publicação automática ligada: o post de hoje sai sozinho a partir das {hora}h, {rota}, se passar nas conferências. Para impedir, clique em Descartar. "
                    "Os termos do LinkedIn proíbem isso, e o risco de restrição é da sua conta.")
PELA_ROTA = {"Navegador": "pelo robô no Chrome", "API oficial": "pela API oficial"}
PASSOS_DA_API = ("Publicar pelo app, sem colar (opcional)\n\n"
                 "1. Entre em linkedin.com/developers/apps e crie um app. O LinkedIn pede uma página de empresa, que pode ser simples, com o nome do projeto, e um logo: use assets/autocandidato.png.\n"
                 "2. Na aba Products, adicione 'Share on LinkedIn' e 'Sign In with LinkedIn using OpenID Connect'.\n"
                 f"3. Na aba Auth, em Authorized redirect URLs, adicione: {linkedin_api.ENDERECO_DE_RETORNO}\n"
                 "4. Copie o Client ID e o Client Secret para Configurações > LinkedIn e salve.\n"
                 "5. Volte aqui e clique em Conectar. Você faz o login na página do LinkedIn; o app não vê a sua senha.\n"
                 "6. Para o post sair sem clique pela API, ligue 'Publicar sozinho' em Configurações > LinkedIn e escolha 'API oficial' em 'Publicar sozinho por'. "
                 "Os termos do LinkedIn proíbem isso: a decisão e o risco são seus.\n\n"
                 "O login vale 60 dias. Antes de vencer, o app avisa em O que fazer hoje.")
PASSOS_DO_X = ("Postar no X pelo app (opcional; o X cobra por post dos créditos que você comprar)\n\n"
               "1. Entre em console.x.com com a sua conta do X e crie um app.\n"
               "2. Em User authentication settings, escolha App permissions 'Read and write' e Type of App 'Native App'. "
               f"Em Callback URI, coloque {x_api.ENDERECO_DE_RETORNO}; em Website URL, qualquer site seu (pode ser o seu LinkedIn).\n"
               "3. Copie o Client ID (OAuth 2.0) e cole aqui embaixo. O Client Secret não é usado.\n"
               "4. Em Billing, compre créditos. Em 12/2026, cada post custava uns US$ 0,015, e US$ 0,20 com link: por isso o app posta sem o link, "
               "com o nome da fonte.\n"
               "5. Clique em Conectar e autorize na página do X. O app não vê a sua senha.\n"
               "6. Para o post de todo dia sair sozinho no X, marque a caixa abaixo. Sem ela, use 🚀 Postar no X, na tela do post.\n\n"
               "O login fica no Gerenciador de Credenciais do Windows e se renova sozinho por uns 6 meses.")


def _rotulo_do_dia(dia):
    return "Hoje" if dia == date.today().isoformat() else f"{dia[8:10]}/{dia[5:7]}"

def abrir(root, modal=False):
    dialogo = tema.criar_dialogo(root, "Post do dia: LinkedIn, X e Facebook", 1000, 720)
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(1, weight=1)
    estado = {"post": None, "linhas": {}}

    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 6))
    rotulo_sequencia = ctk.CTkLabel(topo, text="", font=tema.fonte(13, True), anchor="w")
    rotulo_sequencia.pack(side="left")

    quadro, tabela = tema.criar_tabela(dialogo, {"Dia": 60, "Tema": 150, "Situação": 120}, altura=14)
    quadro.grid(row=1, column=0, sticky="nsew", padx=(16, 8))

    direita = ctk.CTkFrame(dialogo, fg_color="transparent")
    direita.grid(row=1, column=1, sticky="nsew", padx=(0, 16))
    direita.grid_columnconfigure(0, weight=1)
    direita.grid_rowconfigure(1, weight=1)
    noticia = ctk.CTkLabel(direita, text="", anchor="w", justify="left", wraplength=620, font=tema.fonte(13, True))
    noticia.grid(row=0, column=0, sticky="ew", pady=(0, 4))
    caixa = ctk.CTkTextbox(direita, wrap="word", font=tema.fonte(13))
    caixa.grid(row=1, column=0, sticky="nsew")
    avisos = ctk.CTkLabel(direita, text="", anchor="w", justify="left", wraplength=620, text_color=tema.cor_par("aviso"))
    avisos.grid(row=2, column=0, sticky="ew", pady=(4, 0))

    def texto_atual():
        return caixa.get("1.0", END).strip()

    def mostrar_avisos(*_):
        post = estado["post"]
        if not post:
            avisos.configure(text="")
            return
        achados = post_linkedin.avisos_do_texto(post, texto_atual())
        contagem = f"{len(texto_atual())} de {post_linkedin.LIMITE_DO_LINKEDIN} caracteres."
        avisos.configure(text="\n".join([f"Confira: {a}" for a in achados] + [contagem]))

    def selecionar(*_):
        selecao = tabela.selection()
        post = cand_db.post_obter(estado["linhas"][selecao[0]]) if selecao else None
        estado["post"] = post
        caixa.delete("1.0", END)
        if post:
            caixa.insert("1.0", post["texto"])
            noticia.configure(text=f"{post['noticia_titulo']} ({post['fonte']})")
        else:
            noticia.configure(text="Clique em Preparar o post de hoje.")
        mostrar_avisos()

    def recarregar(selecionar_id=None):
        tabela.delete(*tabela.get_children())
        estado["linhas"].clear()
        posts = [p for p in cand_db.posts_recentes(limite=30) if p["status"] != post_linkedin.DESCARTADO or p["texto"]]
        for post in posts:
            item = tabela.insert("", END, values=(_rotulo_do_dia(post["dia"]), post["tema"] or "—", post["status"]))
            estado["linhas"][item] = post["id"]
        alvo = next((i for i, pid in estado["linhas"].items() if pid == selecionar_id), None) or next(
            (i for i, pid in estado["linhas"].items() if cand_db.post_obter(pid)["dia"] == date.today().isoformat()), None) or next(iter(estado["linhas"]), None)
        if alvo:
            tabela.selection_set(alvo)
        selecionar()
        dias = post_linkedin.sequencia()
        rotulo_sequencia.configure(text=f"{dias} dia(s) seguidos postando" if dias else "Post do dia")

    def guardar():
        if estado["post"]:
            post_linkedin.salvar_texto(estado["post"]["id"], texto_atual())

    def em_segundo_plano(tarefa, mensagem_de_erro):
        """Roda a tarefa da IA sem travar a tela e recarrega no fim."""
        status.configure(text="Trabalhando... pode levar alguns segundos.")

        def concluir(resultado, erro):
            try:
                status.configure(text=erro or "")
                recarregar(resultado if isinstance(resultado, int) and not isinstance(resultado, bool) else (estado["post"] or {}).get("id"))
            except TclError:
                pass  # O diálogo foi fechado enquanto a IA trabalhava

        def trabalhar():
            try:
                na_ui(concluir, tarefa(), "")
            except Exception as e:  # Sem isto, a tela ficaria em 'Trabalhando...' para sempre
                print_log(f"Post do LinkedIn: {e}")
                na_ui(concluir, None, mensagem_de_erro)
        executar_em_thread(trabalhar)

    def preparar_hoje():
        em_segundo_plano(lambda: post_linkedin.preparar(date.today()), "A IA não respondeu agora. Tente de novo em alguns minutos.")

    def preparar_semana():
        em_segundo_plano(lambda: post_linkedin.preparar_semana() and None, "A IA não respondeu agora. Os rascunhos que deram certo estão na lista.")

    def outra_noticia():
        if estado["post"]:
            post_id = estado["post"]["id"]
            em_segundo_plano(lambda: post_linkedin.trocar_noticia(post_id) and post_id, "A IA não respondeu agora. Tente de novo em alguns minutos.")

    def escrever_de_novo():
        if estado["post"]:
            post_id = estado["post"]["id"]
            em_segundo_plano(lambda: post_linkedin.escrever_de_novo(post_id) or post_id, "A IA não respondeu agora. Tente de novo em alguns minutos.")

    def copiar_e_abrir():
        if not estado["post"]:
            return
        guardar()
        post_automatico.marcar_copiado(estado["post"]["dia"])  # Publicando à mão, o automático não repete o post
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto_atual())
        webbrowser.open(post_linkedin.URL_DO_LINKEDIN)
        status.configure(text="Texto copiado. Cole no LinkedIn com Ctrl+V, publique ou agende, e volte aqui para marcar.")

    def abrir_no_x():
        """O X abre com o resumo na caixa de postar; quem clica em Postar é você."""
        if not estado["post"]:
            return
        guardar()
        resumo = post_redes.texto_para_x(texto_atual())
        webbrowser.open(post_redes.endereco_do_x(resumo))
        status.configure(text=f"O X abriu com um resumo de {post_redes.tamanho_no_x(resumo)} de {post_redes.LIMITE_DO_X} caracteres. "
                              "Confira e clique em Postar.")

    def copiar_e_abrir_facebook():
        """O Facebook não aceita texto pronto de outro app: o post vai copiado, e você cola com Ctrl+V."""
        if not estado["post"]:
            return
        guardar()
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto_atual())
        webbrowser.open(post_redes.URL_DO_FACEBOOK)
        status.configure(text="Texto copiado. No Facebook, clique em 'No que você está pensando?', cole com Ctrl+V e clique em Publicar.")

    def postar_no_x():
        """Pela API oficial do X, depois da sua confirmação: o resumo sem o link (com link, o X cobra 13 vezes mais por post)."""
        if not estado["post"]:
            return
        guardar()
        dia, resumo = estado["post"]["dia"], post_redes.texto_para_x(texto_atual(), com_link=False)
        if not messagebox.askyesno("Postar no X", f"Postar agora no seu X, para todos verem?\n\n{resumo}", parent=dialogo):
            return
        botao_postar_no_x.configure(state="disabled")  # Dois cliques seriam dois posts
        status.configure(text="Postando no X...")
        cand_db.meta_salvar(f"post_x:{dia}", cand_db.agora())  # O automático do X não repete o post do dia

        def concluir(erro):
            try:
                botao_postar_no_x.configure(state="normal")
                status.configure(text=erro or "Postado no seu X.")
            except TclError:
                pass  # A janela foi fechada

        def trabalhar():
            try:
                x_api.publicar(resumo)
                na_ui(concluir, "")
            except x_api.ErroX as e:
                na_ui(concluir, str(e))
        executar_em_thread(trabalhar)

    def escrever_no_facebook():
        """O robô abre o Facebook no Chrome dele e escreve o post; quem clica em Publicar é você. Se ele não conseguir, o texto vai copiado
        e o Facebook abre no seu navegador."""
        if not estado["post"]:
            return
        guardar()
        texto = texto_atual()
        botao_facebook.configure(state="disabled")
        status.configure(text="Abrindo o Facebook no Chrome do robô... Na primeira vez, entre na sua conta na janela que abrir.")

        def avisar(texto_do_status):
            try:
                status.configure(text=texto_do_status)
            except TclError:
                pass  # A janela do post foi fechada

        def concluir(resultado):
            escreveu, motivo = resultado
            try:
                botao_facebook.configure(state="normal")
            except TclError:
                return  # A janela do post foi fechada
            if escreveu:
                avisar("A janela do Facebook fechou. Se você clicou em Publicar, o post saiu.")
            else:
                copiar_e_abrir_facebook()
                avisar(f"O robô não escreveu ({motivo}). {status.cget('text')}")
        aviso = "Pronto: o post está escrito na janela do Chrome. Confira e clique em Publicar."
        executar_em_thread(lambda: na_ui(concluir, post_facebook.escrever(texto, pronto=lambda: na_ui(avisar, aviso))))

    def marcar(situacao):
        if estado["post"]:
            guardar()
            post_linkedin.marcar(estado["post"]["id"], situacao)
            recarregar(estado["post"]["id"])

    def publicar():
        if not estado["post"]:
            return
        guardar()
        if not messagebox.askyesno("Publicar no LinkedIn", "Publicar este texto agora no seu perfil, para todos verem?", parent=dialogo):
            return
        post_id, texto = estado["post"]["id"], texto_atual()
        botao_publicar.configure(state="disabled")  # Dois cliques seriam dois posts
        status.configure(text="Publicando...")

        def concluir(urn, erro):
            post_linkedin.marcar(post_id, post_linkedin.PUBLICADO, urn) if urn is not None else None
            try:
                botao_publicar.configure(state="normal")
                recarregar(post_id)
                status.configure(text=erro or "Publicado no seu perfil.")
            except TclError:
                pass  # A janela foi fechada: o post já foi marcado

        def trabalhar():
            try:
                na_ui(concluir, linkedin_api.publicar(texto), "")
            except linkedin_api.ErroLinkedIn as e:
                na_ui(concluir, None, str(e))
        executar_em_thread(trabalhar)

    def escrever_no_linkedin():
        """O robô abre o LinkedIn no Chrome e escreve o post. Quem clica em Publicar é você; a janela fecha sozinha depois."""
        if not estado["post"]:
            return
        guardar()
        post_id, texto = estado["post"]["id"], texto_atual()
        botao_robo.configure(state="disabled")
        status.configure(text="Abrindo o LinkedIn no Chrome... Confira o texto na caixa de publicação e clique em Publicar. A janela fecha sozinha depois.")

        def concluir(resultado):
            situacao, motivo = resultado or (post_navegador.NAO, "outro robô do LinkedIn está usando o Chrome agora. Tente daqui a pouco")
            if situacao == post_navegador.PUBLICADO:
                post_linkedin.marcar(post_id, post_linkedin.PUBLICADO)
            try:
                botao_robo.configure(state="normal")
                recarregar(post_id)
                status.configure(text="Publicado no seu perfil." if situacao == post_navegador.PUBLICADO
                                 else f"Não publicado: {motivo}. Se você publicou, clique em ✔ Já publiquei.")
            except TclError:
                pass  # A janela foi fechada: o post já foi marcado
        executar_em_thread(lambda: na_ui(concluir, post_navegador.publicar(texto)))

    def janela_da_api():
        janela = tema.criar_dialogo(dialogo, "API oficial do LinkedIn", 640, 400)
        tema.texto_ajuda(janela, PASSOS_DA_API, wraplength=600).pack(fill="both", expand=True, padx=16, pady=14)
        situacao = ctk.CTkLabel(janela, text="", anchor="w", justify="left", wraplength=600)
        situacao.pack(fill="x", padx=16)

        def conectar():
            situacao.configure(text="Autorize na página do LinkedIn que abriu no navegador...")

            def concluir(erro):
                try:
                    situacao.configure(text=erro or "Conectado.")
                    atualizar_botoes()
                except TclError:
                    pass

            def trabalhar():
                try:
                    linkedin_api.conectar()
                    na_ui(concluir, "")
                except linkedin_api.ErroLinkedIn as e:
                    na_ui(concluir, str(e))
            executar_em_thread(trabalhar)

        barra = ctk.CTkFrame(janela, fg_color="transparent")
        barra.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(barra, text="🔗 Conectar", width=130, height=36, command=conectar).pack(side="left")
        ctk.CTkButton(barra, text="Desconectar", width=120, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: (linkedin_api.desconectar(), atualizar_botoes(), situacao.configure(text="Desconectado deste computador."))).pack(side="left", padx=8)
        ctk.CTkButton(barra, text="Fechar", width=90, height=36, command=janela.destroy).pack(side="right")

    def janela_do_x():
        janela = tema.criar_dialogo(dialogo, "X (antigo Twitter): API oficial", 660, 560)
        tema.texto_ajuda(janela, PASSOS_DO_X, wraplength=620).pack(fill="both", expand=True, padx=16, pady=(14, 6))
        linha = ctk.CTkFrame(janela, fg_color="transparent")
        linha.pack(fill="x", padx=16)
        ctk.CTkLabel(linha, text="Client ID:").pack(side="left")
        campo = ctk.CTkEntry(linha, width=440)
        campo.insert(0, x_api.cliente())
        campo.pack(side="left", padx=8)
        sozinho = ctk.BooleanVar(value=post_automatico.x_ligado())
        caixa_sozinho = ctk.CTkCheckBox(janela, text=f"Postar sozinho no X todo dia, a partir das {post_automatico.hora()}h (o post do dia, sem o link)",
                                        variable=sozinho, command=lambda: config_mgr.definir_valor("post_x_sozinho", bool(sozinho.get())))
        caixa_sozinho.pack(anchor="w", padx=16, pady=8)
        situacao = ctk.CTkLabel(janela, text="Conectado." if x_api.conectado() else "", anchor="w", justify="left", wraplength=620)
        situacao.pack(fill="x", padx=16)

        def conectar():
            config_mgr.definir_valor("x_client_id", campo.get().strip())
            situacao.configure(text="Autorize na página do X que abriu no navegador...")

            def concluir(erro):
                try:
                    situacao.configure(text=erro or "Conectado. Use 🚀 Postar no X, na tela do post, ou marque a caixa acima.")
                    atualizar_botoes()
                except TclError:
                    pass

            def trabalhar():
                try:
                    x_api.conectar()
                    na_ui(concluir, "")
                except x_api.ErroX as e:
                    na_ui(concluir, str(e))
            executar_em_thread(trabalhar)

        def desconectar():
            x_api.desconectar()
            atualizar_botoes()
            situacao.configure(text="Desconectado deste computador.")

        barra = ctk.CTkFrame(janela, fg_color="transparent")
        barra.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(barra, text="🔗 Conectar", width=130, height=36, command=conectar).pack(side="left")
        ctk.CTkButton(barra, text="Desconectar", width=120, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=desconectar).pack(side="left", padx=8)
        ctk.CTkButton(barra, text="Fechar", width=90, height=36, command=janela.destroy).pack(side="right")
        return {"janela": janela, "campo": campo, "caixa_sozinho": caixa_sozinho, "situacao": situacao, "conectar": conectar, "desconectar": desconectar}

    secundario = dict(height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))
    for texto, largura, comando in (("🗓 Preparar a semana", 170, preparar_semana), ("✍ Preparar o post de hoje", 190, preparar_hoje)):
        ctk.CTkButton(topo, text=texto, width=largura, command=comando, **secundario).pack(side="right", padx=(6, 0))

    tabela.bind("<<TreeviewSelect>>", selecionar)
    caixa.bind("<KeyRelease>", mostrar_avisos)

    status = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=960, font=tema.fonte(13, True))
    status.grid(row=2, column=0, columnspan=2, sticky="ew", padx=16, pady=(6, 0))
    edicao = ctk.CTkFrame(dialogo, fg_color="transparent")
    edicao.grid(row=3, column=0, columnspan=2, sticky="ew", padx=16, pady=(6, 0))
    for texto, largura, comando in (("🔄 Outra notícia", 140, outra_noticia), ("✍ Escrever de novo", 150, escrever_de_novo),
                                    ("✖ Descartar", 110, lambda: marcar(post_linkedin.DESCARTADO))):
        ctk.CTkButton(edicao, text=texto, width=largura, command=comando, **secundario).pack(side="left", padx=(0, 6))
    ctk.CTkButton(edicao, text="🔗 API oficial", width=120, command=janela_da_api, **secundario).pack(side="right")

    acoes = ctk.CTkFrame(dialogo, fg_color="transparent")
    acoes.grid(row=4, column=0, columnspan=2, sticky="ew", padx=16, pady=(6, 4))
    ctk.CTkButton(acoes, text="📋 Copiar e abrir o LinkedIn", width=220, height=36, command=copiar_e_abrir).pack(side="left")
    botao_robo = ctk.CTkButton(acoes, text="🤖 Escrever no LinkedIn", width=190, height=36, command=escrever_no_linkedin)
    botao_robo.pack(side="left", padx=(6, 0))
    botao_publicar = ctk.CTkButton(acoes, text="🚀 Publicar agora", width=150, height=36, command=publicar)
    ctk.CTkButton(acoes, text="✔ Já publiquei", width=120, command=lambda: marcar(post_linkedin.PUBLICADO), **secundario).pack(side="left", padx=(6, 0))
    ctk.CTkButton(acoes, text="🗓 Agendei no LinkedIn", width=170, command=lambda: marcar(post_linkedin.AGENDADO), **secundario).pack(side="left", padx=(6, 0))
    ctk.CTkButton(acoes, text="Fechar", width=90, height=36, command=lambda: (guardar(), dialogo.destroy())).pack(side="right")

    redes = ctk.CTkFrame(dialogo, fg_color="transparent")
    redes.grid(row=5, column=0, columnspan=2, sticky="ew", padx=16, pady=(2, 4))
    ctk.CTkLabel(redes, text="Também no:", font=tema.fonte(13, True)).pack(side="left", padx=(0, 8))
    botao_abrir_no_x = ctk.CTkButton(redes, text="Abrir no X", width=110, command=abrir_no_x, **secundario)
    botao_abrir_no_x.pack(side="left")
    botao_postar_no_x = ctk.CTkButton(redes, text="🚀 Postar no X", width=130, command=postar_no_x, **secundario)
    ctk.CTkButton(redes, text="🔗 Conectar o X", width=140, command=janela_do_x, **secundario).pack(side="left", padx=(6, 0))
    botao_facebook = ctk.CTkButton(redes, text="🤖 Escrever no Facebook", width=200, command=escrever_no_facebook, **secundario)
    botao_facebook.pack(side="left", padx=(16, 0))

    def atualizar_botoes():
        if linkedin_api.conectado():
            botao_publicar.pack(side="left", padx=(6, 0))
        else:
            botao_publicar.pack_forget()
        if x_api.conectado():
            botao_postar_no_x.pack(side="left", padx=(6, 0), after=botao_abrir_no_x)
        else:
            botao_postar_no_x.pack_forget()

    ajuda = tema.texto_ajuda(dialogo, AJUDA_AUTOMATICO.format(hora=post_automatico.hora(), rota=PELA_ROTA[post_automatico.rota()]) if post_automatico.ligado() else AJUDA,
                             wraplength=960)
    ajuda.grid(row=6, column=0, columnspan=2, sticky="ew", padx=16, pady=(2, 12))
    dialogo.protocol("WM_DELETE_WINDOW", lambda: (guardar(), dialogo.destroy()))
    dialogo.bind("<Escape>", lambda e: (guardar(), dialogo.destroy()))
    atualizar_botoes()
    recarregar()
    refs = {"dialogo": dialogo, "tabela": tabela, "caixa": caixa, "avisos": avisos, "status": status, "ajuda": ajuda, "estado": estado, "botao_publicar": botao_publicar, "marcar": marcar,
            "copiar_e_abrir": copiar_e_abrir, "abrir_no_x": abrir_no_x, "copiar_e_abrir_facebook": copiar_e_abrir_facebook, "publicar": publicar,
            "postar_no_x": postar_no_x, "botao_postar_no_x": botao_postar_no_x, "janela_do_x": janela_do_x, "escrever_no_facebook": escrever_no_facebook,
            "botao_facebook": botao_facebook, "escrever_no_linkedin": escrever_no_linkedin, "botao_robo": botao_robo, "recarregar": recarregar, "guardar": guardar, "mostrar_avisos": mostrar_avisos}
    if modal:
        tema.exibir_modal(dialogo)
    return refs
