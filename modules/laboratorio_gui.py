"""Telas do laboratório da IA e da manutenção do app."""
import json
import os
from tkinter import END, StringVar, TclError, messagebox

import customtkinter as ctk

from .utils import executar_em_thread, na_ui, print_log
import modules.candidaturas as cand_db
import modules.ia_cliente as ia
import modules.laboratorio_ia as laboratorio
import modules.manutencao as manutencao
import modules.ui_tema as tema

BOTAO_SECUNDARIO = dict(height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))
ARQUIVO_DE_COBERTURA = os.path.join(laboratorio.RAIZ, "docs", "cobertura.json")


def _em_segundo_plano(tarefa, mostrar, status):
    """Roda a tarefa sem travar a tela. Se a janela fechar no meio, o resultado é descartado."""
    status.configure(text="Trabalhando...")

    def concluir(resultado, erro=""):
        try:
            status.configure(text=erro)
            if resultado is not None:
                mostrar(resultado)
        except TclError:
            pass

    def trabalhar():
        try:
            na_ui(concluir, tarefa())
        except Exception as e:
            print_log(f"Laboratório: {e}")
            na_ui(concluir, None, f"Não deu certo: {str(e)[:160]}")
    executar_em_thread(trabalhar)

def _janela_de_texto(root, titulo, largura=720, altura=520):
    dialogo = tema.criar_dialogo(root, titulo, largura, altura)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 6))
    status = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=largura - 40)
    status.pack(fill="x", padx=16)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=10)
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())

    def escrever(texto):
        caixa.configure(state="normal")
        caixa.delete("1.0", END)
        caixa.insert("1.0", texto)
        caixa.configure(state="disabled")
    return dialogo, escrever, status, barra


def abrir_vaga(root, vaga):
    """Reler a vaga, comparar os provedores e guardar como caso de teste."""
    dialogo, escrever, status, barra = _janela_de_texto(root, f"Laboratório — {vaga['cargo'] or 'vaga'}")
    estado = {}
    escrever("Reler: lê o anúncio de novo com a IA de hoje e mostra o que mudou. Nada muda na vaga até você aplicar.\n\n"
             "Gemini × Claude: lê com os dois e mostra as diferenças. O Claude é pago: cada comparação gasta um pouco dos seus créditos.\n\n"
             "Caso de teste: guarda este anúncio, sem e-mail e sem telefone, para os testes automáticos do projeto.")

    def mostrar_releitura(resultado):
        estado["depois"] = resultado["depois"]
        if not resultado["depois"]:
            escrever("A IA não achou vaga neste texto.")
        elif not resultado["diferencas"]:
            escrever("A leitura de hoje é igual à que está na tabela.")
        else:
            escrever("\n".join(f"{rotulo}: '{antes or '—'}' passaria a ser '{depois or '—'}'" for rotulo, antes, depois in resultado["diferencas"]))
            botao_aplicar.pack(side="left", padx=6)

    def aplicar():
        laboratorio.aplicar(vaga["id"], estado["depois"])
        botao_aplicar.pack_forget()
        status.configure(text="Leitura aplicada. A anterior continua guardada no histórico.")

    def comparar():
        if messagebox.askyesno("Gemini × Claude", "A comparação usa o Claude, que é pago por uso. Continuar?", parent=dialogo):
            _em_segundo_plano(lambda: laboratorio.texto_da_comparacao(laboratorio.comparar_provedores(vaga)), escrever, status)

    def caso_de_teste():
        status.configure(text=f"Guardado em tests/fixtures/casos_reais/{os.path.basename(laboratorio.salvar_caso(vaga))}.")

    ctk.CTkButton(barra, text="🔁 Reler com a IA", width=150, height=34, command=lambda: _em_segundo_plano(lambda: laboratorio.reler(vaga), mostrar_releitura, status)).pack(side="left")
    botao_aplicar = ctk.CTkButton(barra, text="Aplicar a leitura nova", width=170, height=34, command=aplicar)
    ctk.CTkButton(barra, text="⚖ Gemini × Claude", width=150, command=comparar, **BOTAO_SECUNDARIO).pack(side="left", padx=6)
    ctk.CTkButton(barra, text="🧪 Caso de teste", width=140, command=caso_de_teste, **BOTAO_SECUNDARIO).pack(side="left")
    return {"dialogo": dialogo, "status": status, "caso_de_teste": caso_de_teste, "mostrar_releitura": mostrar_releitura, "aplicar": aplicar, "botao_aplicar": botao_aplicar}


def abrir_medicao(root):
    """Conferir as leituras da IA, uma vaga por vez. As porcentagens saem do que você marcar."""
    fila = laboratorio.amostra()
    dialogo = tema.criar_dialogo(root, "Medir a leitura da IA", 820, 640)
    estado = {"posicao": 0}
    metricas = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=780)
    metricas.pack(fill="x", padx=16, pady=(14, 4))
    anuncio = ctk.CTkTextbox(dialogo, height=220, wrap="word")
    anuncio.pack(fill="both", expand=True, padx=16)
    grade = ctk.CTkFrame(dialogo, fg_color="transparent")
    grade.pack(fill="x", padx=16, pady=6)
    grade.grid_columnconfigure(1, weight=1)
    respostas = {}
    rotulos = {}
    for linha, (campo, rotulo) in enumerate(laboratorio.CAMPOS):
        ctk.CTkLabel(grade, text=rotulo, anchor="w", width=90).grid(row=linha, column=0, sticky="w")
        rotulos[campo] = ctk.CTkLabel(grade, text="", anchor="w")
        rotulos[campo].grid(row=linha, column=1, sticky="ew")
        respostas[campo] = StringVar(dialogo, value="Certo")
        ctk.CTkSegmentedButton(grade, values=list(laboratorio.NOTAS), variable=respostas[campo]).grid(row=linha, column=2, sticky="e", pady=1)

    def mostrar():
        metricas.configure(text=laboratorio.texto_das_metricas())
        vaga = fila[estado["posicao"]] if estado["posicao"] < len(fila) else None
        anuncio.configure(state="normal")
        anuncio.delete("1.0", END)
        anuncio.insert("1.0", vaga["texto"] if vaga else "Nenhuma leitura para conferir agora.")
        anuncio.configure(state="disabled")
        for campo, _ in laboratorio.CAMPOS:
            rotulos[campo].configure(text=(vaga[campo] or "—") if vaga else "")

    def salvar(pular=False):
        if estado["posicao"] < len(fila):
            if not pular:
                laboratorio.avaliar(fila[estado["posicao"]]["id"], {campo: variavel.get() for campo, variavel in respostas.items()})
            estado["posicao"] += 1
            mostrar()

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=10)
    ctk.CTkButton(barra, text="Salvar e ir para a próxima", width=210, height=34, command=salvar).pack(side="left")
    ctk.CTkButton(barra, text="Pular", width=80, command=lambda: salvar(True), **BOTAO_SECUNDARIO).pack(side="left", padx=6)
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    mostrar()
    return {"dialogo": dialogo, "respostas": respostas, "salvar": salvar, "metricas": metricas, "fila": fila}


def abrir_versoes(root):
    dialogo = tema.criar_dialogo(root, "Versões dos prompts", 760, 460)
    quadro, tabela = tema.criar_tabela(dialogo, {"Tarefa": 240, "Versão": 110, "Desde": 150, "Vagas": 70, "Nota média": 90}, altura=12)
    quadro.pack(fill="both", expand=True, padx=14, pady=14)
    for v in laboratorio.versoes():
        tabela.insert("", END, values=(v["tarefa"], v["versao"], v["criado_em"][:16], v["vagas"] or "—", v["nota_media"] if v["nota_media"] is not None else "—"))
    tema.texto_ajuda(dialogo, "Os prompts ficam no código: uma versão nova aparece aqui quando o texto muda. Para voltar a uma versão, restaure o código do backup daquela data.", wraplength=720).pack(fill="x", padx=14)
    ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(anchor="e", padx=14, pady=10)
    return {"dialogo": dialogo, "tabela": tabela}


def abrir_reparo(root):
    dialogo, escrever, status, barra = _janela_de_texto(root, "Reparar o app")
    escrever("Encerra janelas do Chrome presas no perfil do app (o seu Chrome não é tocado), confere e compacta o banco, apaga temporários antigos e testa as conexões.\n\nNenhuma candidatura é apagada.")
    ctk.CTkButton(barra, text="🛠 Reparar agora", width=150, height=34,
                  command=lambda: _em_segundo_plano(lambda: manutencao.texto(manutencao.reparar()), escrever, status)).pack(side="left")
    return {"dialogo": dialogo, "status": status}


def abrir_prontidao(root):
    """O que já funcionou de verdade e o que ainda não rodou, robô por robô. Só lê o banco; o Chrome do WhatsApp é conferido em segundo plano
    (o Windows leva uns segundos para responder)."""
    import modules.prontidao as prontidao  # Import local: só esta janela precisa
    dialogo, escrever, status, barra = _janela_de_texto(root, "Prontidão dos robôs", 860, 560)
    resultado = prontidao.itens()
    escrever(f"{prontidao.texto(resultado)}\n\n{prontidao.LEGENDA}")
    _em_segundo_plano(lambda: f"{prontidao.texto(resultado + [prontidao.chrome_do_whatsapp()])}\n\n{prontidao.LEGENDA}", escrever, status)
    return {"dialogo": dialogo, "status": status, "itens": resultado}

def abrir_verificacao(root):
    dialogo, escrever, status, barra = _janela_de_texto(root, "Verificação da semana")
    dados = manutencao.boletim()
    escrever(f"Última verificação: {dados['data'][:16].replace('T', ' ')}\n\n{manutencao.texto(map(tuple, dados['itens']))}" if dados else "Ainda não há verificação. Clique em Verificar agora.")
    ctk.CTkButton(barra, text="🗓 Verificar agora", width=150, height=34,
                  command=lambda: _em_segundo_plano(lambda: manutencao.texto(manutencao.verificacao_semanal(forcar=True)), escrever, status)).pack(side="left")
    return {"dialogo": dialogo, "status": status}


def texto_da_cobertura(caminho=ARQUIVO_DE_COBERTURA):
    """O relatório sai de 'python tests/cobertura.py'. Sem ele, explica como gerar."""
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError):
        return "Ainda não há relatório. Rode: python tests/cobertura.py"
    linhas = sorted(dados["modulos"].items(), key=lambda par: par[1])
    return (f"Cobertura total: {dados['total']}% das linhas ({dados['data']})\n\nMenos cobertos primeiro:\n"
            + "\n".join(f"{porcentagem:>3}%  {nome}" for nome, porcentagem in linhas))

def abrir_cobertura(root):
    dialogo, escrever, _, _ = _janela_de_texto(root, "Cobertura dos testes", 560, 560)
    escrever(texto_da_cobertura())
    return {"dialogo": dialogo}



# --- Por que esta decisão? ---
def abrir_por_que(root, vaga_id):
    import modules.explicar_decisao as explicar  # Imports locais: só estas telas usam
    dialogo, escrever, status, _ = _janela_de_texto(root, "Por que esta decisão?", 760, 560)
    escrever(explicar.texto(explicar.explicar(vaga_id)))
    return {"dialogo": dialogo}


# --- Supervisor de tarefas ---
def abrir_supervisor(root):
    import modules.supervisor as supervisor
    dialogo, escrever, status, barra = _janela_de_texto(root, "Supervisor de tarefas", 640, 420)
    escrever(supervisor.texto())
    ctk.CTkButton(barra, text="🔄 Atualizar", width=110, command=lambda: escrever(supervisor.texto()), **BOTAO_SECUNDARIO).pack(side="left")
    return {"dialogo": dialogo, "escrever": escrever}


# --- Auditor do ambiente ---
def abrir_auditor(root):
    import modules.auditoria_ambiente as auditoria
    dialogo, escrever, status, _ = _janela_de_texto(root, "Auditor do ambiente", 760, 560)
    escrever("Lendo os pacotes instalados...")
    _em_segundo_plano(auditoria.texto, escrever, status)
    return {"dialogo": dialogo, "escrever": escrever}


# --- O que a IA vê ---
def abrir_o_que_a_ia_ve(root):
    """Cole uma mensagem ou um anúncio: a janela mostra o texto como ele vai para a IA, com os seus e-mails, telefones, CPF e nome trocados por
    marcas ([EMAIL_1], [MEU_NOME]...). As marcas só voltam a ser os valores reais na resposta, no seu computador. Nada é enviado daqui."""
    import modules.camada_ia as camada  # Import local: só esta janela usa
    dialogo = tema.criar_dialogo(root, "O que a IA vê", 760, 600)
    tema.texto_ajuda(dialogo, "Cole aqui uma mensagem, um anúncio ou uma resposta de recrutador. Embaixo aparece o texto exatamente como vai "
                     "para a IA: e-mails, telefones, CPF e o seu nome viram marcas. Nada é enviado daqui.", wraplength=720).pack(fill="x", padx=16, pady=(16, 6))
    entrada = ctk.CTkTextbox(dialogo, height=170, wrap="word")
    entrada.pack(fill="x", padx=16)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=10)
    saida = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    saida.pack(fill="both", expand=True, padx=16, pady=(8, 0))

    def mostrar():
        mascara = ia._mascara_do_perfil()
        mascarado = mascara.esconder(entrada.get("1.0", END).strip())
        trocas = "\n".join(f"  {marca} = {valor}" for marca, valor in mascara.mapa.items()) or "  (nada a esconder neste texto)"
        aviso = f"\n\nJunto, a IA recebe este aviso:\n{camada.AVISO_DAS_MARCAS}" if mascara.mapa else ""
        saida.configure(state="normal")
        saida.delete("1.0", END)
        saida.insert("1.0", f"{mascarado}\n\n— Trocas (só no seu computador) —\n{trocas}{aviso}")
        saida.configure(state="disabled")
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    ctk.CTkButton(barra, text="🔒 Ver o que vai para a IA", width=200, height=34, command=mostrar).pack(side="right", padx=8)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return {"dialogo": dialogo, "entrada": entrada, "saida": saida, "mostrar": mostrar}


# --- Fotografar o WhatsApp agora ---
def fotografar_whatsapp(root):
    """Pede ao monitor do WhatsApp a fotografia limpa da página como ela está agora (para ajustar o robô): sem mensagens, nomes nem números.
    Ela sai em alguns segundos, na pasta diagnosticos, e o log mostra o caminho."""
    import modules.whatsapp_automation as wpp  # Import local: só este botão usa
    if wpp.pedir_fotografia():
        tema.mostrar_toast(root, "📸 Fotografia pedida", "Sai em alguns segundos na pasta diagnosticos (o log mostra o caminho), sem mensagens, "
                                                         "nomes nem números.", tipo="info")
        return True
    messagebox.showinfo("Fotografar o WhatsApp", "O WhatsApp do app não está aberto. Abra a página WhatsApp e clique em Iniciar.", parent=root)
    return False


# --- Relatórios do laboratório ---
ARQUIVO_DO_LOG = os.path.join(laboratorio.RAIZ, "autocandidato.log")

def abrir_relatorios(root, ferramentas=()):
    import modules.relatorios_laboratorio as relatorios
    dialogo, escrever, status, barra = _janela_de_texto(root, "Relatórios do laboratório", 880, 640)
    escrever("Montando os relatórios...")
    _em_segundo_plano(lambda: relatorios.texto_completo(ARQUIVO_DO_LOG, list(ferramentas)), escrever, status)
    return {"dialogo": dialogo, "escrever": escrever}


# --- Experimentos A/B ---
def abrir_experimentos(root, modal=False):
    import modules.experimentos as experimentos
    dialogo = tema.criar_dialogo(root, "Experimentos A/B", 820, 600)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=14, pady=12)
    tema.texto_ajuda(dialogo, "Teste uma legenda nova do WhatsApp contra a de hoje: cada envio daquele tipo de vaga sorteia A ou B (uma de cada a cada dois "
                              "envios). A resposta conta se chegar em até 7 dias. Com 30 envios de cada, o app diz a chance de a B ser melhor.",
                     wraplength=780).pack(fill="x", padx=14, pady=(14, 6))
    quadro, tabela = tema.criar_tabela(dialogo, {"Tipo de vaga": 130, "Situação": 110, "Versão B": 300, "Resultado": 220}, altura=6)
    quadro.pack(fill="x", padx=14)
    formulario = ctk.CTkFrame(dialogo, fg_color="transparent")
    formulario.pack(fill="both", expand=True, padx=14, pady=8)
    categoria = StringVar(dialogo, value="Operacional")
    ctk.CTkOptionMenu(formulario, variable=categoria, values=["TI", "Administrativo", "Atendimento", "Operacional"], width=160).pack(anchor="w")
    texto_b = ctk.CTkTextbox(formulario, height=90, wrap="word")
    texto_b.pack(fill="x", pady=6)
    texto_b.insert("1.0", "Olá! Vi a vaga de {nome_vaga} e tenho disponibilidade imediata. Segue o meu currículo. {seu_primeiro_nome}")
    aviso = ctk.CTkLabel(formulario, text="", anchor="w", justify="left", wraplength=780)
    aviso.pack(fill="x")
    linhas = {}

    def recarregar():
        tabela.delete(*tabela.get_children())
        linhas.clear()
        for e in cand_db.experimentos_listar():
            resultado = experimentos.texto_do_resultado(experimentos.resultado(e["id"]))
            linhas[tabela.insert("", END, values=(e["categoria"] or "Todos", e["estado"] + (f" (venceu {e['vencedor']})" if e["vencedor"] else ""),
                                                  experimentos.resumo_curto(e["texto_b"]), resultado[:60]))] = (e, resultado)

    def selecionado():
        selecao = tabela.selection()
        return linhas.get(selecao[0]) if selecao else None

    def criar():
        try:
            experimentos.criar(categoria.get(), texto_b.get("1.0", END))
            aviso.configure(text="Experimento começado: os próximos envios pelo WhatsApp desse tipo de vaga sorteiam A ou B.", text_color=tema.cor_par("sucesso"))
        except ValueError as e:
            aviso.configure(text=str(e), text_color=tema.cor_par("erro"))
        recarregar()

    def mudar(estado):
        escolhido = selecionado()
        if escolhido:
            try:
                experimentos.mudar_estado(escolhido[0]["id"], estado)
            except ValueError as e:
                aviso.configure(text=str(e), text_color=tema.cor_par("erro"))
            recarregar()

    def promover():
        escolhido = selecionado()
        if escolhido and messagebox.askyesno("Experimentos", "A versão B vira a legenda desse tipo de vaga e o experimento acaba. Continuar?", parent=dialogo):
            experimentos.promover(escolhido[0]["id"])
            recarregar()

    def mostrar(*_):
        escolhido = selecionado()
        if escolhido:
            aviso.configure(text=escolhido[1], text_color=tema.cor_par("texto"))

    tabela.bind("<<TreeviewSelect>>", mostrar)
    ctk.CTkButton(barra, text="▶ Começar experimento", width=180, height=34, command=criar).pack(side="left")
    for texto, comando in (("⏸ Pausar", lambda: mudar(experimentos.PAUSADO)), ("▶ Retomar", lambda: mudar(experimentos.ATIVO)),
                           ("⏹ Encerrar", lambda: mudar(experimentos.ENCERRADO)), ("🏆 Promover a B", promover)):
        ctk.CTkButton(barra, text=texto, width=110, command=comando, **BOTAO_SECUNDARIO).pack(side="left", padx=(6, 0))
    ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    recarregar()
    refs = {"dialogo": dialogo, "categoria": categoria, "texto_b": texto_b, "criar": criar, "mudar": mudar, "tabela": tabela, "aviso": aviso, "recarregar": recarregar}
    if modal:
        tema.exibir_modal(dialogo)
    return refs
