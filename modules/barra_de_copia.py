"""Barra de inscrição: uma janelinha sempre por cima, com os seus dados e respostas prontas. Nos sites de vagas quem preenche é você:
cada clique copia um campo para colar no formulário, ou o Ctrl+Alt+Shift+D cola o próximo dado no campo em que você clicou (a barra mostra
qual é). O app nunca envia nada nesses sites, nunca aperta Enter e nunca preenche sozinho: cada colagem é um aperto seu."""
import os
import time
from datetime import datetime
from tkinter import BooleanVar, END, TclError

import customtkinter as ctk

from .utils import executar_em_thread, na_ui
import modules.config_manager as config_mgr
import modules.modo_inscricao as modo_inscricao
import modules.ui_tema as tema

INTERVALO_MS = 400

LARGURA, ALTURA_MAXIMA = 290, 620
_janela = {}


def respostas_prontas(texto):
    """'Por que esta vaga? = Porque... | Tem experiência? = Sim...' -> [(pergunta, resposta)]."""
    pares = (parte.split("=", 1) for parte in (texto or "").split("|") if "=" in parte)
    return [(pergunta.strip(), resposta.strip()) for pergunta, resposta in pares if pergunta.strip() and resposta.strip()]

def campos(dados_perfil, apresentacao="", cfg=None):
    """[(rótulo, valor)] do que está preenchido: campo vazio não vira botão."""
    cfg = cfg or config_mgr.get_config()
    fixos = (("Nome", dados_perfil.get("seu_nome_completo")), ("E-mail", dados_perfil.get("email_usuario")), ("Telefone", cfg.get("meu_telefone")),
             ("Onde moro", cfg.get("minha_regiao")), ("LinkedIn", cfg.get("meu_linkedin")), ("GitHub", cfg.get("meu_github")),
             ("Pretensão salarial", cfg.get("minha_pretensao")), ("Disponibilidade", cfg.get("minha_disponibilidade")),
             ("Arquivo do currículo", dados_perfil.get("curriculo_path")), ("Apresentação", apresentacao))
    return [(rotulo, str(valor).strip()) for rotulo, valor in fixos if str(valor or "").strip()] + respostas_prontas(cfg.get("banco_de_respostas"))

def abrir(root, dados_perfil, apresentacao="", vaga=None):
    """Abre a barra, ou traz para a frente a que já está aberta. Retorna a janela. Com a vaga, o modo inscrição responde as perguntas
    do formulário com o anúncio dela."""
    aberta = _janela.get("atual")
    try:
        if aberta is not None and aberta.winfo_exists():
            aberta.destroy()
    except TclError:
        pass  # A janela principal que abriu esta já foi fechada
    janela = ctk.CTkToplevel(root)
    _janela["atual"] = janela
    janela.title("Barra de inscrição")
    janela.geometry(f"{LARGURA}x{ALTURA_MAXIMA}+{max(0, janela.winfo_screenwidth() - LARGURA - 24)}+60")
    janela.attributes("-topmost", True)
    aviso = ctk.CTkLabel(janela, text="Clique para copiar e cole no formulário.", font=tema.fonte(12), wraplength=LARGURA - 24)
    aviso.pack(fill="x", padx=10, pady=(10, 4))
    preenchidos = campos(dados_perfil, apresentacao)
    _janela.update(campos=preenchidos, vaga=dict(vaga or {}))
    refs_do_atalho = _atalho_do_formulario(janela, preenchidos)
    _refs_do_modo = _modo_inscricao(janela, vaga or {})  # Embaixo, antes da lista: com pouca altura, quem encolhe é a lista
    lista = ctk.CTkScrollableFrame(janela, fg_color="transparent")
    lista.pack(fill="both", expand=True, padx=4, pady=(0, 8))

    def copiar(rotulo, valor):
        janela.clipboard_clear()
        janela.clipboard_append(valor)
        aviso.configure(text=f"Copiado: {rotulo}")

    for rotulo, valor in preenchidos:
        ctk.CTkButton(lista, text=rotulo, anchor="w", height=30, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda r=rotulo, v=valor: copiar(r, v)).pack(fill="x", pady=2)
    pasta = config_mgr.get_config().get("pasta_documentos")
    if pasta and hasattr(os, "startfile"):
        ctk.CTkButton(lista, text="📁 Abrir a pasta de documentos", anchor="w", height=30, command=lambda: os.startfile(pasta)).pack(fill="x", pady=(8, 2))
    if len(preenchidos) < 4:
        tema.texto_ajuda(lista, "Preencha telefone, LinkedIn e respostas prontas em Configurações > Vagas.", wraplength=LARGURA - 40).pack(fill="x", pady=6)
    _janela["refs"] = {"copiar": copiar, **_refs_do_modo, **refs_do_atalho}
    return janela


# --- Atalhos do formulário (injetor_teclado.py): a barra mostra qual dado o Ctrl+Alt+Shift+D cola agora ---
def _atalho_do_formulario(janela, preenchidos):
    import modules.injetor_teclado as injetor  # Import local: o injetor usa esta barra
    if not injetor.ligado() or not preenchidos:
        return {}
    injetor.recomecar()  # Barra nova: o primeiro aperto cola o primeiro dado (o Nome)
    quadro = ctk.CTkFrame(janela)
    quadro.pack(fill="x", padx=6, pady=(0, 4))
    linha = ctk.CTkFrame(quadro, fg_color="transparent")
    linha.pack(fill="x", padx=4, pady=(4, 0))
    proximo = ctk.CTkLabel(linha, text="", font=tema.fonte(12, True), anchor="w")
    situacao = ctk.CTkLabel(quadro, text=f"Clique no campo do site e aperte {injetor.DADOS}. {injetor.RESPOSTA} responde a pergunta que você copiou.",
                            font=tema.fonte(11), wraplength=LARGURA - 30, justify="left", anchor="w")

    def mostrar():
        atual = injetor.proximo(preenchidos)
        if atual:
            proximo.configure(text=f"⌨ Próximo: {atual[1]}")

    def mudar(passo):
        atual = injetor.proximo(preenchidos)
        injetor.apontar((atual[0] if atual else 0) + passo, len(preenchidos))
        mostrar()

    ctk.CTkButton(linha, text="◀", width=26, height=24, command=lambda: mudar(-1)).pack(side="right", padx=(2, 0))
    ctk.CTkButton(linha, text="▶", width=26, height=24, command=lambda: mudar(1)).pack(side="right", padx=(2, 0))
    proximo.pack(side="left", fill="x", expand=True)
    situacao.pack(fill="x", padx=4, pady=(0, 4))
    mostrar()
    return {"proximo_do_atalho": proximo, "situacao_do_atalho": situacao, "mostrar_proximo": mostrar, "mudar_proximo": mudar}

def _aberta():
    janela = _janela.get("atual")
    try:
        return janela if janela is not None and janela.winfo_exists() else None
    except TclError:
        return None

def campos_abertos():
    """Os dados da barra aberta (com a apresentação da vaga), ou None com ela fechada."""
    return list(_janela.get("campos") or []) if _aberta() is not None else None

def vaga_aberta():
    """A vaga da barra aberta (para o modo inscrição responder com o anúncio dela), ou None."""
    return dict(_janela.get("vaga") or {}) if _aberta() is not None else None

def mostrar_proximo_do_atalho(rotulo=None):
    """Atualiza o 'Próximo:' da barra depois de um Ctrl+Alt+Shift+D. Com ela fechada, nada acontece."""
    refs = _janela.get("refs") or {}
    if _aberta() is None or "mostrar_proximo" not in refs:
        return
    try:
        refs["mostrar_proximo"]()
        if rotulo:
            refs["situacao_do_atalho"].configure(text=f"Colado. O próximo aperto cola: {rotulo}.")
    except TclError:
        pass

def mostrar_aviso_do_atalho(texto):
    """A linha de situação do atalho, na barra aberta. Com ela fechada, nada acontece."""
    refs = _janela.get("refs") or {}
    if _aberta() is None or "situacao_do_atalho" not in refs:
        return
    try:
        refs["situacao_do_atalho"].configure(text=texto)
    except TclError:
        pass


def _modo_inscricao(janela, vaga):
    """O interruptor do modo inscrição e a resposta da última pergunta copiada."""
    quadro = ctk.CTkFrame(janela)
    quadro.pack(side="bottom", fill="x", padx=6, pady=(0, 8))
    ligado = BooleanVar(janela, value=False)
    estado = {"ultimo": "", "colocado": "", "pergunta": "", "ultima_pergunta_em": time.monotonic(), "agendado": None}
    situacao = ctk.CTkLabel(quadro, text="Modo inscrição desligado.", font=tema.fonte(11), wraplength=LARGURA - 30, justify="left", anchor="w")
    resposta = ctk.CTkTextbox(quadro, height=110, wrap="word", font=tema.fonte(12))
    botoes = ctk.CTkFrame(quadro, fg_color="transparent")

    def mostrar(resultado):
        try:
            texto = resultado.get("resposta") or ""
            resposta.delete("1.0", END)
            resposta.insert("1.0", texto)
            if texto:
                janela.clipboard_clear()
                janela.clipboard_append(texto)
                estado["colocado"] = texto
            situacao.configure(text=(f"Resposta pronta ({resultado['fonte']}): é só colar com Ctrl+V." if texto else "Escreva a resposta aqui e salve como padrão.")
                               + (f"\n{resultado['dica']}" if resultado.get("dica") else ""))
        except TclError:
            pass  # A barra foi fechada enquanto a resposta era montada

    def responder(**opcoes):
        pergunta = estado["pergunta"]
        if not pergunta:
            return
        situacao.configure(text="Montando a resposta...")
        executar_em_thread(lambda: na_ui(mostrar, modo_inscricao.responder(pergunta, vaga, **opcoes)))

    def verificar_area_de_transferencia():
        """Olha o que foi copiado. Só com o modo ligado; desliga sozinho depois de 30 minutos sem pergunta."""
        estado["agendado"] = None
        if not ligado.get():
            return
        if time.monotonic() - estado["ultima_pergunta_em"] > modo_inscricao.MINUTOS_ATE_DESLIGAR * 60:
            ligado.set(False)
            alternar()
            return
        try:
            texto = janela.clipboard_get()
        except TclError:
            texto = ""  # Área de transferência vazia ou com imagem
        if texto and texto != estado["ultimo"] and texto != estado["colocado"]:
            estado["ultimo"] = texto
            if modo_inscricao.parece_pergunta(texto):
                estado["pergunta"], estado["ultima_pergunta_em"] = texto.strip(), time.monotonic()
                responder()
        try:
            estado["agendado"] = janela.after(INTERVALO_MS, verificar_area_de_transferencia)
        except TclError:
            pass

    def alternar():
        if ligado.get():
            estado["ultima_pergunta_em"] = time.monotonic()
            situacao.configure(text="🎯 Lendo o que você copiar: copie a pergunta do formulário. Desliga sozinho em 30 minutos sem pergunta.")
            resposta.pack(fill="x", padx=6, pady=(4, 2))
            botoes.pack(fill="x", padx=6, pady=(0, 4))
            verificar_area_de_transferencia()
        else:
            if estado["agendado"]:
                try:
                    janela.after_cancel(estado["agendado"])
                except TclError:
                    pass
                estado["agendado"] = None
            situacao.configure(text="Modo inscrição desligado.")

    def salvar_padrao():
        try:
            modo_inscricao.salvar_como_padrao(estado["pergunta"], resposta.get("1.0", END), vaga.get("categoria") or "")
            situacao.configure(text="Salva: na próxima pergunta parecida, esta resposta vem pronta.")
        except ValueError as e:
            situacao.configure(text=str(e))

    ctk.CTkSwitch(quadro, text="🎯 Modo inscrição", variable=ligado, command=alternar, onvalue=True, offvalue=False).pack(anchor="w", padx=6, pady=(6, 0))
    situacao.pack(fill="x", padx=6, pady=(2, 2))
    for texto, comando in (("Outra", lambda: responder(outra_versao=True)), ("Mais curta", lambda: responder(mais_curta=True)), ("Salvar", salvar_padrao)):
        ctk.CTkButton(botoes, text=texto, width=78, height=26, command=comando).pack(side="left", padx=1)
    return {"modo_ligado": ligado, "alternar_modo": alternar, "verificar_area_de_transferencia": verificar_area_de_transferencia, "resposta_do_modo": resposta,
            "situacao_do_modo": situacao, "salvar_padrao": salvar_padrao, "estado_do_modo": estado}


def abrir_maratona(root, ao_terminar=None, modal=False):
    """Maratona de inscrições: as tarefas de inscrição pelo link uma a uma, das que vencem primeiro, com cronômetro. No fim, o resumo vai
    para o diário da busca ('6 inscrições em 52 minutos')."""
    import modules.diario_busca as diario  # Imports locais: só a maratona usa
    import modules.vagas_whatsapp as vagas
    import webbrowser
    fila = modo_inscricao.fila_da_maratona()
    dialogo = tema.criar_dialogo(root, "Maratona de inscrições", 560, 330)
    estado = {"indice": 0, "feitas": 0, "puladas": 0, "nao_deu": 0, "inicio": datetime.now()}
    titulo = ctk.CTkLabel(dialogo, text="", font=tema.fonte(16, True), anchor="w", wraplength=520, justify="left")
    titulo.pack(fill="x", padx=16, pady=(16, 2))
    detalhe = ctk.CTkLabel(dialogo, text="", anchor="w", wraplength=520, justify="left")
    detalhe.pack(fill="x", padx=16)
    relogio = ctk.CTkLabel(dialogo, text="", text_color=tema.cor_par("texto_secundario"), anchor="w")
    relogio.pack(fill="x", padx=16, pady=6)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)

    def atual():
        return fila[estado["indice"]] if estado["indice"] < len(fila) else None

    def mostrar():
        vaga = atual()
        if not vaga:
            resumo = modo_inscricao.resumo_da_maratona(estado["feitas"], estado["puladas"], estado["nao_deu"], estado["inicio"])
            titulo.configure(text="Maratona concluída" if fila else "Nenhuma tarefa de inscrição pelo link agora")
            detalhe.configure(text=resumo if fila else "As vagas com link aparecem aqui quando chegam.")
            if fila and (estado["feitas"] or estado["puladas"] or estado["nao_deu"]) and not estado.get("anotado"):
                diario.anotar(resumo)
                estado["anotado"] = True
            for botao in botoes_da_vaga:
                botao.configure(state="disabled")
            return
        titulo.configure(text=f"{estado['indice'] + 1} de {len(fila)}: {vaga['cargo'] or 'Vaga'}" + (f" — {vaga['empresa']}" if vaga["empresa"] else ""))
        detalhe.configure(text=f"{vaga['link']}" + (f"\nPrazo: {vaga['prazo_texto']}" if vaga["prazo_texto"] else ""))

    def abrir_link():
        vaga = atual()
        if vaga:
            webbrowser.open(vaga["link"] if vaga["link"].lower().startswith(("http://", "https://")) else "https://" + vaga["link"])
            abrir(root, vagas._perfil_envio(), vaga=vaga)

    def proxima(campo):
        estado[campo] += 1
        estado["indice"] += 1
        mostrar()

    def ja_fiz():
        vaga = atual()
        if vaga:
            vagas.concluir_tarefa(vaga["id"])
            proxima("feitas")

    def tique():
        try:
            segundos = int((datetime.now() - estado["inicio"]).total_seconds())
            relogio.configure(text=f"⏱ {segundos // 60:02d}:{segundos % 60:02d}  •  {estado['feitas']} feita(s)")
            dialogo.after(1000, tique)
        except TclError:
            pass

    def encerrar():
        estado["indice"] = len(fila)
        mostrar()
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()

    botoes_da_vaga = [ctk.CTkButton(barra, text="🔗 Abrir", width=90, height=34, command=abrir_link),
                      ctk.CTkButton(barra, text="✅ Já fiz", width=90, height=34, command=ja_fiz),
                      ctk.CTkButton(barra, text="⏭ Pular", width=80, height=34, command=lambda: proxima("puladas")),
                      ctk.CTkButton(barra, text="✖ Não deu", width=90, height=34, command=lambda: proxima("nao_deu"))]
    for botao in botoes_da_vaga:
        botao.pack(side="left", padx=(0, 6))
    ctk.CTkButton(barra, text="Encerrar", width=90, height=34, command=encerrar).pack(side="right")
    mostrar()
    tique()
    refs = {"dialogo": dialogo, "fila": fila, "estado": estado, "ja_fiz": ja_fiz, "pular": lambda: proxima("puladas"), "nao_deu": lambda: proxima("nao_deu"),
            "encerrar": encerrar, "titulo": titulo, "detalhe": detalhe}
    if modal:
        tema.exibir_modal(dialogo)
    return refs
