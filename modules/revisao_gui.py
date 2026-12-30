"""Telas para decidir rápido: revisar várias vagas no teclado, comparar duas vagas parecidas, comparar salários e benefícios e cuidar dos documentos."""
import os
from datetime import datetime
from tkinter import END, StringVar, TclError, filedialog, messagebox

import customtkinter as ctk

from .utils import formatar_telefone, executar_em_thread, na_ui, converter_data
import modules.candidaturas as cand_db
import modules.diario_busca as diario
import modules.checklist_envio as checklist
import modules.cofre_documentos as cofre
import modules.condicoes_vaga as condicoes_vaga
import modules.logistica_vaga as logistica
import modules.prazos_vaga as prazos
import modules.textos_prontos as textos_prontos
import modules.ui_tema as tema
import modules.vagas_whatsapp as vagas

BOTAO_SECUNDARIO = dict(height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))


def _resumo_da_vaga(v):
    condicoes = condicoes_vaga.de_json(v["condicoes"])
    dados_perfil = vagas._perfil_da_vaga(vagas._perfil_envio(), v)
    canal = "email" if v["email"] else "whatsapp"
    achados = checklist.conferir(canal, v, dados_perfil, v["assunto_pedido"] or "", "Conferência da fila")
    alertas = [texto for _, texto in achados if "a mensagem" not in texto]
    return "\n".join(l for l in (
        f"Empresa: {v['empresa'] or 'não informada'}   •   Tipo: {v['categoria'] or 'não identificado'}   •   Nota: {v['compatibilidade'] if v['compatibilidade'] is not None else '—'}",
        f"Contato: {v['email'] or formatar_telefone(v['whatsapp'])}", f"Prazo: {prazos.rotulo(v['prazo'], v['urgente'])}", f"Salário: {condicoes.get('salario') or condicoes_vaga.NAO_INFORMADO}",
        f"Deslocamento: {logistica.rotulo(v)}", f"Por que está aqui: {v['duvida'] or v['motivo']}", ("Conferência: " + "; ".join(alertas)) if alertas else "") if l)

def abrir_lote(root, ao_terminar=None, modal=True):
    """Uma vaga por vez: E envia (vai para a agenda), D fica para depois, X descarta, Espaço mostra o anúncio e Esc sai. O limite por dia e o horário continuam valendo."""
    fila = vagas.vagas_para_revisar()
    dialogo = tema.criar_dialogo(root, "Revisar vagas", 760, 560)
    estado = {"posicao": 0, "aprovadas": 0, "adiadas": 0, "descartadas": 0}
    progresso = ctk.CTkLabel(dialogo, text="", anchor="w", text_color=tema.cor_par("texto_secundario"))
    progresso.pack(fill="x", padx=16, pady=(14, 0))
    titulo = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=720, font=tema.fonte(18, True))
    titulo.pack(fill="x", padx=16, pady=(2, 6))
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.pack(fill="both", expand=True, padx=16)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=12)

    def atual():
        return fila[estado["posicao"]] if estado["posicao"] < len(fila) else None

    def mostrar(anuncio=False):
        vaga = atual()
        caixa.configure(state="normal")
        caixa.delete("1.0", END)
        if vaga:
            progresso.configure(text=f"Vaga {estado['posicao'] + 1} de {len(fila)}")
            titulo.configure(text=vaga["cargo"] or "Vaga sem título")
            caixa.insert("1.0", vaga["texto"] if anuncio else _resumo_da_vaga(vaga))
        else:
            progresso.configure(text="Fim da fila")
            titulo.configure(text=f"{estado['aprovadas']} aprovada(s), {estado['adiadas']} para depois, {estado['descartadas']} descartada(s)" if fila else "Nenhuma vaga esperando você")
        caixa.configure(state="disabled")

    def proxima(contador):
        estado[contador] += 1
        estado["posicao"] += 1
        mostrar()

    def aprovar(_=None):
        vaga = atual()
        if vaga:
            vagas.aprovar_em_lote([vaga["id"]])
            proxima("aprovadas")

    def adiar(_=None):
        vaga = atual()
        if vaga:
            vagas.adiar_revisao(vaga["id"])
            proxima("adiadas")

    def descartar(_=None):
        vaga = atual()
        if vaga:
            vagas.cancelar_envio(vaga["id"])
            proxima("descartadas")

    def sair(_=None):
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()

    for texto, largura, comando in (("E  Enviar", 110, aprovar), ("D  Depois", 110, adiar), ("X  Descartar", 120, descartar)):
        ctk.CTkButton(barra, text=texto, width=largura, height=34, command=comando).pack(side="left", padx=(0, 6))
    ctk.CTkButton(barra, text="Espaço  Ver anúncio", width=160, command=lambda: mostrar(True), **BOTAO_SECUNDARIO).pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=sair).pack(side="right")
    for tecla, comando in (("e", aprovar), ("d", adiar), ("x", descartar), ("<space>", lambda e: mostrar(True)), ("<Escape>", sair)):
        dialogo.bind(tecla, comando)
    mostrar()
    refs = {"dialogo": dialogo, "titulo": titulo, "caixa": caixa, "aprovar": aprovar, "adiar": adiar, "descartar": descartar, "estado": estado, "fila": fila}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


def abrir_parecidas(root, vaga, ao_terminar=None, modal=True):
    """As duas vagas lado a lado. O app não junta nada sozinho: unir sem querer esconderia uma vaga boa."""
    outra = vagas.vaga_parecida_registrada(vaga)
    if not outra:
        return None
    dialogo = tema.criar_dialogo(root, "Vagas parecidas", 940, 600)
    dialogo.grid_columnconfigure((0, 1), weight=1, uniform="lado")
    dialogo.grid_rowconfigure(1, weight=1)
    for coluna, (rotulo, v) in enumerate((("Esta vaga", vaga), (f"Recebida em {outra['recebida_em'][:10]}", outra))):
        ctk.CTkLabel(dialogo, text=f"{rotulo}: {v['cargo'] or 'sem título'} ({v['decisao']})", anchor="w", font=tema.fonte(13, True), wraplength=430, justify="left").grid(row=0, column=coluna, sticky="ew", padx=12, pady=(12, 4))
        caixa = ctk.CTkTextbox(dialogo, wrap="word")
        caixa.insert("1.0", v["texto"])
        caixa.configure(state="disabled")
        caixa.grid(row=1, column=coluna, sticky="nsew", padx=12)

    def concluir(acao):
        acao()
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=12)
    ctk.CTkButton(barra, text="🔗 É a mesma vaga", width=160, height=34, command=lambda: concluir(lambda: vagas.unir_vagas(vaga["id"], outra["id"]))).pack(side="left")
    ctk.CTkButton(barra, text="São vagas diferentes", width=170, command=lambda: concluir(lambda: vagas.manter_separada(vaga["id"])), **BOTAO_SECUNDARIO).pack(side="left", padx=6)
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "outra": outra}


def abrir_beneficios(root, modal=True):
    """As vagas abertas com salário escrito no anúncio, do maior para o menor. Sem salário fica no fim: 'a combinar' não é zero."""
    dialogo = tema.criar_dialogo(root, "Salários e benefícios", 980, 560)
    import modules.inteligencia_salarial as salarial  # Imports locais: só esta tela usa
    import modules.salario_liquido as liquido
    estatisticas = salarial.estatisticas(cand_db.vagas_recentes(salarial.DIAS, limite=5000))
    tema.texto_ajuda(dialogo, salarial.texto_das_estatisticas(estatisticas), wraplength=940).pack(fill="x", padx=14, pady=(14, 0))
    colunas = {"Vaga": 220, "Empresa": 140, "Salário": 110, "Líquido (estimado)": 120, "Benefícios": 220, "Contrato": 80, "Deslocamento": 120}
    quadro, tabela = tema.criar_tabela(dialogo, colunas, altura=15)
    quadro.pack(fill="both", expand=True, padx=14, pady=(6, 14))
    linhas = vagas.vagas_por_salario()
    for v, condicoes in linhas:
        valor, modalidade = salarial.valor_mensal(condicoes.get("salario"))
        estimativa = liquido.estimar(valor, liquido.tipo_de_contrato(condicoes.get("contrato")) or liquido.CLT) if modalidade == salarial.MENSAL else {"incompleto": ""}
        tabela.insert("", END, values=(v["cargo"] or "—", v["empresa"] or "—", condicoes.get("salario") or condicoes_vaga.NAO_INFORMADO,
                                       "—" if "incompleto" in estimativa else f"~{liquido.reais(estimativa['liquido'])}",
                                       ", ".join(condicoes.get("beneficios") or []) or "—", condicoes.get("contrato") or "—", logistica.rotulo(v)))
    tema.texto_ajuda(dialogo, "Só o que está escrito nos anúncios. O valor dos vales quase nunca aparece, então o app não soma um total. "
                              f"O líquido supõe CLT quando o anúncio não diz. {liquido.AVISO}", wraplength=940).pack(fill="x", padx=14)
    ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(anchor="e", padx=14, pady=10)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "tabela": tabela}


def abrir_comparecimentos(root, modal=True):
    """Feirões e vagas para ir pessoalmente: num lugar só, com o que levar."""
    dialogo = tema.criar_dialogo(root, "Feirões e comparecimentos", 980, 520)
    quadro, tabela = tema.criar_tabela(dialogo, {"Quando": 100, "Empresa": 170, "Cargos": 300, "Onde": 240, "Horário": 120, "Currículo": 180}, altura=13)
    quadro.pack(fill="both", expand=True, padx=14, pady=14)
    perfil = vagas._perfil_envio()
    grupos = vagas.comparecimentos()
    for grupo in grupos:
        curriculo = vagas._perfil_da_vaga(perfil, {"categoria": grupo["categoria"]}).get("curriculo_path") or "—"
        quando = f"{grupo['dia'][8:10]}/{grupo['dia'][5:7]}" if grupo["dia"] else "Sem data"
        tabela.insert("", END, values=(quando, grupo["empresa"], ", ".join(grupo["cargos"]), grupo["onde"] or "—", grupo["horario"] or "—", os.path.basename(curriculo)))
    tema.texto_ajuda(dialogo, "Na véspera, o app avisa no celular. Leve currículo impresso e documento com foto. Depois de ir, marque a vaga como feita em O que fazer hoje. "
                              "Selecione as vagas do dia (ou nenhuma, para todas) e clique em Lote e rota: um PDF só com o roteiro e uma cópia do currículo por vaga.", wraplength=940).pack(fill="x", padx=14)
    linhas = dict(zip(tabela.get_children(), grupos))
    aviso = ctk.CTkLabel(dialogo, text="", anchor="w")
    aviso.pack(fill="x", padx=14)

    def lote(caminho=None):
        import webbrowser
        from tkinter import filedialog as dialogo_de_arquivo
        import modules.config_manager as config_mgr  # Imports locais: só o lote usa
        import modules.lote_presencial as lote_presencial
        escolhidos = [linhas[i] for i in tabela.selection()] or grupos
        lista = [{"empresa": g["empresa"], "cargo": ", ".join(g["cargos"]), "endereco": g["onde"], "horario": g["horario"]} for g in escolhidos]
        curriculo = vagas._perfil_da_vaga(perfil, {"categoria": escolhidos[0]["categoria"] if escolhidos else ""}).get("curriculo_path") if escolhidos else ""
        caminho = caminho or dialogo_de_arquivo.asksaveasfilename(parent=dialogo, title="Salvar o lote para imprimir", defaultextension=".pdf",
                                                                  initialfile=f"Lote presencial {datetime.now():%d-%m}.pdf", filetypes=[("PDF", "*.pdf")])
        if not caminho:
            return None
        try:
            lote_presencial.gerar(caminho, lista, curriculo)
        except ValueError as e:
            aviso.configure(text=str(e), text_color=tema.cor_par("erro"))
            return None
        rota = lote_presencial.rota(config_mgr.get_config().get("minha_regiao"), lista)
        aviso.configure(text=f"Lote salvo: {os.path.basename(caminho)}. " + ("A rota abriu no navegador." if rota else "Sem endereço para a rota."), text_color=tema.cor_par("sucesso"))
        if hasattr(os, "startfile"):
            os.startfile(caminho)
        if rota:
            webbrowser.open(rota)
        return caminho

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=14, pady=10)
    ctk.CTkButton(barra, text="🖨 Lote e rota", width=130, height=34, command=lote).pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "tabela": tabela, "lote": lote, "aviso": aviso}


def abrir_ritmo(root, modal=True):
    """Ritmo da busca: Urgente, Equilibrado ou Seletivo, com um clique, e 'Voltar ao que era'. A proteção da conta nunca muda. E Contratado,
    para quando você consegue o emprego."""
    import modules.modo_urgente as modo_urgente  # Import local: só esta tela usa
    dialogo = tema.criar_dialogo(root, "Ritmo da busca", 620, 420)
    atual = ctk.CTkLabel(dialogo, text="", font=tema.fonte(14, True), anchor="w")
    atual.pack(fill="x", padx=16, pady=(16, 4))
    tema.texto_ajuda(dialogo, "Cada ritmo muda de uma vez a nota mínima, o limite do dia e os follow-ups. A proteção da conta do WhatsApp e as travas "
                              "de segurança (vaga duvidosa, golpe) nunca mudam.", wraplength=580).pack(fill="x", padx=16)

    def mostrar():
        atual.configure(text=f"Ritmo atual: {modo_urgente.atual() or 'o seu (personalizado)'}")

    def escolher(ritmo):
        if ritmo == modo_urgente.CONTRATADO:
            return contratado()
        modo_urgente.aplicar(ritmo)
        mostrar()

    def contratado():
        """Pergunta antes (um clique errado pararia a sua busca) e depois sugere indicar o app: é quando quem usou mais quer ajudar."""
        if not messagebox.askyesno("🎉 Fui contratado", "Parar tudo o que o app faz sozinho (currículos, follow-ups, respostas do robô) e a busca de "
                                   "vagas novas? As respostas que chegam por e-mail continuam entrando no funil, e 'Voltar ao que era' liga tudo "
                                   "de novo.", parent=dialogo):
            return False
        canceladas = modo_urgente.fui_contratado()
        mostrar()
        agendadas = f" {canceladas} envio(s) agendado(s) foram cancelados." if canceladas else ""
        if messagebox.askyesno("🎉 Parabéns pelo emprego novo!", f"A busca parou.{agendadas}\n\nSe o AutoCandidato ajudou, quer copiar uma mensagem "
                               "para indicar o app a quem ainda está procurando emprego?", parent=dialogo):
            import modules.painel_da_busca as painel_da_busca  # Import local: a mensagem de indicar mora em Minha busca
            painel_da_busca.indicar(root)
        import modules.painel_da_busca as painel_da_busca
        if painel_da_busca.LINK_APOIO and messagebox.askyesno("💚 Apoiar o projeto", "O AutoCandidato é grátis e feito por uma pessoa só. "
                                                              "Se ele ajudou, quer apoiar o projeto?", parent=dialogo):
            painel_da_busca.apoiar(root)
        return True

    def voltar():
        modo_urgente.desfazer()
        mostrar()

    for ritmo in (modo_urgente.URGENTE, modo_urgente.EQUILIBRADO, modo_urgente.SELETIVO, modo_urgente.CONTRATADO):
        linha = ctk.CTkFrame(dialogo, fg_color="transparent")
        linha.pack(fill="x", padx=16, pady=4)
        ctk.CTkButton(linha, text=ritmo, width=120, height=32, command=lambda r=ritmo: escolher(r)).pack(side="left")
        ctk.CTkLabel(linha, text=modo_urgente.DESCRICOES[ritmo], anchor="w", wraplength=440, justify="left").pack(side="left", padx=8)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=12)
    ctk.CTkButton(barra, text="↩ Voltar ao que era", width=160, height=34, command=voltar, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto")).pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    mostrar()
    refs = {"dialogo": dialogo, "escolher": escolher, "voltar": voltar, "atual": atual, "contratado": contratado}
    if modal:
        tema.exibir_modal(dialogo)
    return refs


def abrir_cofre(root, modal=True):
    """Meus documentos: o que você tem pronto para quando uma empresa pedir."""
    dialogo = tema.criar_dialogo(root, "Meus documentos", 860, 520)
    quadro, tabela = tema.criar_tabela(dialogo, {"Documento": 300, "Categoria": 120, "Atualizado": 120, "Situação": 170}, altura=11)
    quadro.pack(fill="both", expand=True, padx=14, pady=(14, 6))
    tema.texto_ajuda(dialogo, "O app guarda só o endereço do arquivo e nunca anexa documento sozinho. Identificação fica fora dos backups: só o endereço vai junto.", wraplength=820).pack(fill="x", padx=14)
    aviso = ctk.CTkLabel(dialogo, text="", anchor="w", text_color=tema.cor_par("erro"))
    aviso.pack(fill="x", padx=14)
    linhas = {}

    def recarregar():
        tabela.delete(*tabela.get_children())
        linhas.clear()
        for documento in cand_db.documentos_listar():
            item = tabela.insert("", END, values=(documento["nome"], documento["categoria"], documento["atualizado_em"][:10], cofre.situacao(documento)))
            linhas[item] = documento

    def selecionado():
        selecao = tabela.selection()
        return linhas.get(selecao[0]) if selecao else None

    categoria = StringVar(dialogo, value=cofre.CATEGORIAS[0])

    def adicionar(caminho=None):
        caminho = caminho or filedialog.askopenfilename(parent=dialogo, title="Escolha o documento", filetypes=[("Documentos", " ".join(f"*{e}" for e in cofre.EXTENSOES))])
        if not caminho:
            return
        try:
            cofre.adicionar(caminho, categoria.get())
        except ValueError as e:
            aviso.configure(text=str(e))
            return
        aviso.configure(text="")
        recarregar()

    def abrir_arquivo():
        documento = selecionado()
        if documento and hasattr(os, "startfile") and cofre.situacao(documento) != cofre.SEM_ARQUIVO:
            os.startfile(documento["caminho"])

    def confirmar_versao():
        documento = selecionado()
        if documento:
            try:
                cofre.atualizar(documento["id"])
            except ValueError as e:
                aviso.configure(text=str(e))
            recarregar()

    def remover():
        documento = selecionado()
        if documento:
            cofre.remover(documento["id"])
            recarregar()

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=14, pady=12)
    ctk.CTkOptionMenu(barra, variable=categoria, values=list(cofre.CATEGORIAS), width=140).pack(side="left")
    ctk.CTkButton(barra, text="➕ Adicionar arquivo", width=160, height=34, command=adicionar).pack(side="left", padx=6)
    for texto, largura, comando in (("Abrir", 80, abrir_arquivo), ("Confirmar versão nova", 170, confirmar_versao), ("Tirar da lista", 120, remover)):
        ctk.CTkButton(barra, text=texto, width=largura, command=comando, **BOTAO_SECUNDARIO).pack(side="left", padx=(0, 6))
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    recarregar()
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "tabela": tabela, "adicionar": adicionar, "categoria": categoria, "aviso": aviso}


def abrir_texto_pronto(root, titulo, gerar, ajuda="", medida=None):
    """Janela com um texto escrito pela IA (o roteiro do áudio ou a nota do LinkedIn): dá para ajustar e copiar. gerar() -> (texto, veio_da_ia)
    roda em segundo plano. medida(texto) diz o tamanho (palavras ou caracteres) embaixo da caixa."""
    dialogo = tema.criar_dialogo(root, titulo, 680, 480)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=(0, 14))
    situacao = ctk.CTkLabel(dialogo, text="✍ Escrevendo com a IA...", anchor="w", text_color=tema.cor_par("texto_secundario"))
    situacao.pack(side="bottom", fill="x", padx=16, pady=(4, 6))
    if ajuda:
        tema.texto_ajuda(dialogo, ajuda, wraplength=640).pack(fill="x", padx=16, pady=(14, 4))
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.pack(fill="both", expand=True, padx=16, pady=(6, 0))

    def atualizar_medida(_evento=None):
        try:
            texto = caixa.get("1.0", END).strip()
            if medida and texto:
                situacao.configure(text=medida(texto))
        except TclError:
            pass

    def pronto(texto, veio_da_ia):
        try:
            caixa.delete("1.0", END)
            caixa.insert("1.0", texto)
            atualizar_medida()
            if not veio_da_ia:
                situacao.configure(text=(f"{medida(texto)} · " if medida else "") + "Sem a IA agora: este é um texto simples com os seus dados. Ajuste antes de usar.")
        except TclError:
            pass  # A janela foi fechada antes de o texto chegar

    def copiar():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(caixa.get("1.0", END).strip())
        tema.mostrar_toast(root, "📋 Texto copiado", "Cole onde precisar.", tipo="info")

    ctk.CTkButton(barra, text="Fechar", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="right")
    ctk.CTkButton(barra, text="📋 Copiar", width=120, command=copiar).pack(side="right", padx=8)
    caixa.bind("<KeyRelease>", atualizar_medida)
    executar_em_thread(lambda: na_ui(pronto, *gerar()))
    return {"dialogo": dialogo, "caixa": caixa, "situacao": situacao, "copiar": copiar, "pronto": pronto}

AJUDA_DO_AUDIO = ("Quando o recrutador pedir um áudio se apresentando: leia em voz alta, com calma, e grave no WhatsApp. As marcas entre colchetes "
                  "são só para você: não leia. O texto usa só os seus dados e o currículo; ajuste o que quiser.")
AJUDA_DA_NOTA = ("No LinkedIn, abra o perfil de quem recruta, clique em Conectar > Adicionar nota e cole. Confira o texto antes: a IA às vezes erra uma palavra. "
                 "O app só escreve: quem manda o convite é você.")

def _perfil(registro, dados_perfil):
    return dados_perfil or vagas._perfil_da_vaga(vagas._perfil_envio(), registro)

def abrir_roteiro_de_audio(root, registro, dados_perfil=None):
    """O roteiro do áudio de 1 minuto para a vaga (da tabela de vagas ou de uma candidatura)."""
    dados_perfil = _perfil(registro, dados_perfil)
    return abrir_texto_pronto(root, "🎙 Roteiro do áudio de 1 minuto", lambda: textos_prontos.roteiro_de_audio(registro, dados_perfil), AJUDA_DO_AUDIO,
                              lambda texto: f"{textos_prontos.contar_palavras(texto)} palavras (o ideal é de 120 a 150, cerca de 1 minuto)")

def abrir_nota_do_linkedin(root, registro, dados_perfil=None):
    dados_perfil = _perfil(registro, dados_perfil)
    return abrir_texto_pronto(root, "💼 Nota do convite do LinkedIn", lambda: textos_prontos.nota_de_conexao(registro, dados_perfil), AJUDA_DA_NOTA,
                              lambda texto: f"{len(texto)} de {textos_prontos.LIMITE_DA_NOTA} caracteres")

def abrir_diario(root, modal=True):
    """Diário da busca: tudo numa linha do tempo, com busca por palavra e as suas anotações."""
    dialogo = tema.criar_dialogo(root, "📓 Diário da busca", 1000, 620)
    linhas = {}
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=14, pady=(6, 14))
    nova, busca = StringVar(dialogo), StringVar(dialogo)
    topo = ctk.CTkFrame(dialogo, fg_color="transparent")
    topo.pack(fill="x", padx=14, pady=(14, 6))
    ctk.CTkLabel(topo, text="Procurar:").pack(side="left", padx=(0, 6))
    ctk.CTkEntry(topo, textvariable=busca, width=320, placeholder_text="ex.: entrevista, Cascol, recusa").pack(side="left")
    contagem = ctk.CTkLabel(topo, text="", text_color=tema.cor_par("texto_secundario"))
    contagem.pack(side="left", padx=12)
    quadro, tabela = tema.criar_tabela(dialogo, {"Quando": 120, "O quê": 190, "Vaga": 250, "Detalhe": 420}, altura=14)
    quadro.pack(fill="both", expand=True, padx=14)

    def recarregar(*_):
        try:
            tabela.delete(*tabela.get_children())
        except TclError:
            return
        linhas.clear()
        itens = diario.linha_do_tempo(busca.get())
        for item in itens:
            data = converter_data(item["quando"])
            iid = tabela.insert("", END, values=(f"{data:%d/%m/%Y %H:%M}" if data else item["quando"][:16], item["tipo"], item["vaga"], item["detalhe"][:160]))
            linhas[iid] = item
        contagem.configure(text=f"{len(itens)} acontecimento(s)")

    def anotar():
        if diario.anotar(nova.get()):
            nova.set("")
            recarregar()

    def apagar():
        selecao = tabela.selection()
        item = linhas.get(selecao[0]) if selecao else None
        if item and item["anotacao_id"]:
            diario.apagar_anotacao(item["anotacao_id"])
            recarregar()

    ctk.CTkEntry(barra, textvariable=nova, placeholder_text="Nova anotação (ex.: liguei para a Cascol, a entrevista foi boa)").pack(side="left", fill="x", expand=True)
    ctk.CTkButton(barra, text="➕ Anotar", width=110, command=anotar).pack(side="left", padx=8)
    ctk.CTkButton(barra, text="🗑 Apagar anotação", width=150, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=apagar).pack(side="left")
    ctk.CTkButton(barra, text="Fechar", width=90, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="left", padx=(8, 0))
    busca.trace_add("write", recarregar)
    recarregar()
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    if modal:
        tema.exibir_modal(dialogo)
    return {"dialogo": dialogo, "tabela": tabela, "busca": busca, "nova": nova, "anotar": anotar, "apagar": apagar, "linhas": linhas, "contagem": contagem}


def abrir_preencher_dados(root, ao_terminar=None, modal=True):
    """Os seus dados que estão vazios (telefone, onde mora, pretensão, disponibilidade, data de nascimento, LinkedIn), com os mesmos textos
    das Configurações. O que você escrever vale na hora; o que ficar em branco continua faltando."""
    import modules.config_manager as config_mgr  # Imports locais: só esta tela precisa
    import modules.linkedin_automacao as linkedin
    import modules.proximas_acoes as proximas_acoes
    import modules.robo_respostas as robo
    rotulos = {chave: rotulo for _, campos in config_mgr.SECOES_CONFIG for chave, rotulo, _, _ in campos}
    faltam = proximas_acoes.dados_que_faltam()
    dialogo = tema.criar_dialogo(root, "Seus dados para as respostas", 680, 190 + 74 * max(1, len(faltam)))
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, "O robô de respostas, os atalhos do formulário e a distância até as vagas usam estes dados. Escreva só o que é "
                              "verdade: o que ficar em branco continua faltando (e o robô espera você nessas perguntas).", wraplength=640).pack(fill="x", padx=16, pady=(14, 6))
    entradas = {}
    for chave, _ in faltam:
        ctk.CTkLabel(dialogo, text=rotulos.get(chave, chave), anchor="w", wraplength=640, justify="left").pack(fill="x", padx=16, pady=(6, 0))
        entrada = ctk.CTkEntry(dialogo)
        entrada.pack(fill="x", padx=16, pady=(2, 0))
        entradas[chave] = entrada
    aviso = ctk.CTkLabel(dialogo, text="", anchor="w", wraplength=640, justify="left", text_color=tema.cor_par("texto_secundario"))
    aviso.pack(fill="x", padx=16, pady=(6, 0))

    def salvar():
        valores = {chave: " ".join(entrada.get().split()) for chave, entrada in entradas.items()}
        nascimento = valores.get("minha_data_nascimento")
        if nascimento and robo.idade_em_anos({"minha_data_nascimento": nascimento}) is None:
            aviso.configure(text="A data de nascimento precisa ser como 15/03/2004 (dia/mês/ano).")
            return False
        perfil = valores.get("meu_linkedin")
        if perfil and not ("linkedin.com/in/" in perfil.lower() and linkedin.perfil_do_endereco(perfil)):
            aviso.configure(text="O endereço do LinkedIn precisa ser o do seu perfil, como linkedin.com/in/seu-nome (abra o seu perfil e copie da barra).")
            return False
        for chave, valor in valores.items():
            if valor:
                config_mgr.definir_valor(chave, valor)
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()
        return True

    ctk.CTkButton(barra, text="💾 Salvar", width=140, height=36, command=salvar).pack(side="right")
    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="left")
    refs = {"dialogo": dialogo, "entradas": entradas, "salvar": salvar, "aviso": aviso}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def abrir_confirmar_dados(root, ao_terminar=None, modal=True):
    """Os seus dados vencidos (disponibilidade, pretensão, horários): 'Continua valendo' confirma; para mudar, vá em Configurações."""
    import modules.config_manager as config_mgr  # Import local: só esta tela precisa
    import modules.dados_com_validade as validade
    cfg = config_mgr.get_config()
    vencidos = validade.vencidos(cfg)
    dialogo = tema.criar_dialogo(root, "Os seus dados continuam valendo?", 640, 160 + 60 * max(1, len(vencidos)))
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=14)
    tema.texto_ajuda(dialogo, "O robô só usa estes dados sozinho enquanto eles estão confirmados. Para mudar, vá em Configurações > Vagas > "
                              "Seus dados para as respostas.", wraplength=600).pack(fill="x", padx=16, pady=(14, 6))
    for campo, rotulo, dias in vencidos:
        ctk.CTkLabel(dialogo, text=f"{rotulo} (confirmado há {dias} dias): {cfg.get(campo)}", anchor="w", wraplength=600, justify="left").pack(fill="x", padx=16, pady=4)

    def confirmar():
        validade.confirmar([campo for campo, _, _ in vencidos])
        dialogo.destroy()
        if ao_terminar:
            ao_terminar()

    ctk.CTkButton(barra, text="✔ Continuam valendo", width=180, height=36, command=confirmar).pack(side="right")
    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="left")
    refs = {"dialogo": dialogo, "confirmar": confirmar, "vencidos": vencidos}
    if modal:
        tema.exibir_modal(dialogo)
    return refs



def abrir_projetos(root, modal=True):
    """Meus projetos: o que você fez, com as tecnologias e o link. É daqui que sai a apresentação dos projetos para cada vaga."""
    import modules.portfolio as portfolio  # Import local: só estas telas usam
    dialogo = tema.criar_dialogo(root, "Meus projetos", 900, 600)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=14, pady=12)
    tema.texto_ajuda(dialogo, "Cadastre só o que existe e você fez. Para cada vaga, o app sugere os projetos com as tecnologias que o anúncio pede "
                              "(em Ver vaga > Projetos para esta vaga). Nada é publicado.", wraplength=860).pack(fill="x", padx=14, pady=(14, 6))
    quadro, tabela = tema.criar_tabela(dialogo, {"Projeto": 200, "Tecnologias": 260, "Link": 360}, altura=8)
    quadro.pack(fill="both", expand=True, padx=14)
    formulario = ctk.CTkFrame(dialogo, fg_color="transparent")
    formulario.pack(fill="x", padx=14, pady=8)
    formulario.grid_columnconfigure(1, weight=1)
    campos = {}
    for linha, (chave, rotulo, dica) in enumerate((("nome", "Nome", "AutoCandidato"), ("tecnologias", "Tecnologias", "Python, SQLite, Selenium"),
                                                   ("descricao", "O que resolve", "envia currículos e acompanha as respostas"),
                                                   ("link", "Link", "github.com/voce/projeto"), ("evidencias", "Prova", "README, testes, prints"))):
        ctk.CTkLabel(formulario, text=rotulo, anchor="w").grid(row=linha, column=0, sticky="w", padx=(0, 8), pady=2)
        campos[chave] = ctk.CTkEntry(formulario, placeholder_text=dica)
        campos[chave].grid(row=linha, column=1, sticky="ew", pady=2)
    estado = {"id": None, "ids": {}}
    aviso = ctk.CTkLabel(dialogo, text="", anchor="w")
    aviso.pack(fill="x", padx=14)

    def recarregar():
        tabela.delete(*tabela.get_children())
        estado["ids"].clear()
        for p in cand_db.projetos_listar():
            estado["ids"][tabela.insert("", END, values=(p["nome"], p["tecnologias"] or "—", p["link"] or "—"))] = p

    def limpar():
        estado["id"] = None
        for entrada in campos.values():
            entrada.delete(0, END)

    def escolher(_evento=None):
        selecao = tabela.selection()
        if not selecao:
            return
        projeto = estado["ids"][selecao[0]]
        limpar()
        estado["id"] = projeto["id"]
        for chave, entrada in campos.items():
            entrada.insert(0, projeto.get(chave) or "")

    def salvar():
        try:
            portfolio.salvar(estado["id"], nome=campos["nome"].get(), tecnologias_texto=campos["tecnologias"].get(), descricao=campos["descricao"].get(),
                             link=campos["link"].get(), evidencias=campos["evidencias"].get())
        except ValueError as e:
            aviso.configure(text=str(e), text_color=tema.cor_par("erro"))
            return False
        aviso.configure(text="Projeto salvo.", text_color=tema.cor_par("sucesso"))
        limpar()
        recarregar()
        return True

    def excluir():
        if estado["id"]:
            cand_db.projeto_excluir(estado["id"])
            limpar()
            recarregar()

    tabela.bind("<<TreeviewSelect>>", escolher)
    ctk.CTkButton(barra, text="💾 Salvar projeto", width=150, height=34, command=salvar).pack(side="left")
    ctk.CTkButton(barra, text="Novo", width=80, height=34, command=limpar, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto")).pack(side="left", padx=6)
    ctk.CTkButton(barra, text="🗑 Excluir", width=100, height=34, command=excluir, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto")).pack(side="left")
    def importar_do_github():
        import modules.importar_github_gui as importar_github_gui  # Import local: só esta janela usa
        importar_github_gui.abrir(dialogo, ao_importar=recarregar)

    ctk.CTkButton(barra, text="📥 Importar do GitHub", width=170, height=34, command=importar_do_github, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto")).pack(side="left", padx=6)
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    recarregar()
    refs = {"dialogo": dialogo, "campos": campos, "salvar": salvar, "excluir": excluir, "tabela": tabela, "escolher": escolher, "aviso": aviso,
            "importar_github": importar_do_github}
    if modal:
        tema.exibir_modal(dialogo)
    return refs

def abrir_projetos_da_vaga(root, vaga, modal=True):
    """Os projetos que combinam com esta vaga e a apresentação pronta para copiar."""
    import modules.portfolio as portfolio  # Import local: só estas telas usam
    texto = portfolio.para_a_vaga(f"{vaga.get('cargo') or ''}\n{vaga.get('texto') or ''}", vaga.get("cargo"))
    dialogo = tema.criar_dialogo(root, f"Projetos para {vaga.get('cargo') or 'esta vaga'}", 720, 380)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=14, pady=12)
    caixa = ctk.CTkTextbox(dialogo, wrap="word")
    caixa.pack(fill="both", expand=True, padx=14, pady=(14, 0))
    caixa.insert("1.0", texto or "Nenhum projeto cadastrado combina com o que esta vaga pede. Cadastre em Ferramentas > Meus projetos.")

    def copiar():
        dialogo.clipboard_clear()
        dialogo.clipboard_append(caixa.get("1.0", END).strip())

    ctk.CTkButton(barra, text="📋 Copiar", width=100, height=34, command=copiar).pack(side="left")
    ctk.CTkButton(barra, text="🧩 Meus projetos", width=150, height=34, command=lambda: abrir_projetos(root), fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto")).pack(side="left", padx=6)
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    refs = {"dialogo": dialogo, "caixa": caixa, "copiar": copiar, "texto": texto}
    if modal:
        tema.exibir_modal(dialogo)
    return refs
