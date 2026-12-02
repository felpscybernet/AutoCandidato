"""Janela do processo seletivo de uma candidatura (etapas, diário da entrevista e proposta) e a comparação das propostas."""
from tkinter import END, StringVar, TclError

import customtkinter as ctk

from .utils import executar_em_thread, na_ui, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.ia_cliente as ia
import modules.processo_seletivo as processo
import modules.ui_tema as tema

BOTAO_SECUNDARIO = dict(height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))


def _data_br(texto):
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]}" if texto else ""

def _campo(pai, linha, rotulo, valor="", dica=""):
    ctk.CTkLabel(pai, text=rotulo, anchor="w").grid(row=linha, column=0, sticky="w", padx=(4, 8), pady=3)
    variavel = StringVar(pai, value=valor or "")
    ctk.CTkEntry(pai, textvariable=variavel, placeholder_text=dica).grid(row=linha, column=1, sticky="ew", padx=(0, 4), pady=3)
    return variavel

def _caixa(pai, linha, rotulo, valor="", altura=64):
    ctk.CTkLabel(pai, text=rotulo, anchor="nw").grid(row=linha, column=0, sticky="nw", padx=(4, 8), pady=3)
    caixa = ctk.CTkTextbox(pai, height=altura, wrap="word")
    caixa.insert("1.0", valor or "")
    caixa.grid(row=linha, column=1, sticky="ew", padx=(0, 4), pady=3)
    return caixa


# --- Etapas ---
def _aba_etapas(aba, candidatura_id):
    aba.grid_columnconfigure(0, weight=1)
    aba.grid_rowconfigure(1, weight=1)
    linhas = {}
    aviso = ctk.CTkLabel(aba, text="", anchor="w", text_color=tema.cor_par("erro"))

    topo = ctk.CTkFrame(aba, fg_color="transparent")
    topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    modelo = StringVar(aba, value="Simples")
    ctk.CTkOptionMenu(topo, variable=modelo, values=list(processo.MODELOS), width=120).pack(side="left")
    ctk.CTkButton(topo, text="Usar este modelo", width=140, command=lambda: usar_modelo(), **BOTAO_SECUNDARIO).pack(side="left", padx=6)
    nova = StringVar(aba)
    ctk.CTkButton(topo, text="➕ Adicionar", width=110, command=lambda: adicionar(), **BOTAO_SECUNDARIO).pack(side="right")
    ctk.CTkEntry(topo, textvariable=nova, placeholder_text="Nova etapa (ex.: Prova de Excel)").pack(side="right", fill="x", expand=True, padx=6)

    quadro, tabela = tema.criar_tabela(aba, {"Etapa": 260, "Situação": 110, "Data": 100, "Observações": 300}, altura=8)
    quadro.grid(row=1, column=0, sticky="nsew")

    detalhes = ctk.CTkFrame(aba, fg_color="transparent")
    detalhes.grid(row=2, column=0, sticky="ew", pady=(6, 0))
    data, observacao = StringVar(aba), StringVar(aba)
    ctk.CTkEntry(detalhes, textvariable=data, width=130, placeholder_text="Data (05/11/2026)").pack(side="left")
    ctk.CTkEntry(detalhes, textvariable=observacao, placeholder_text="Observações, responsável, documentos").pack(side="left", fill="x", expand=True, padx=6)
    ctk.CTkButton(detalhes, text="💾 Salvar", width=100, command=lambda: salvar(), **BOTAO_SECUNDARIO).pack(side="right")

    acoes = ctk.CTkFrame(aba, fg_color="transparent")
    acoes.grid(row=3, column=0, sticky="ew", pady=(6, 0))
    for texto, largura, comando in (("✔ Concluída", 110, lambda: mudar(processo.CONCLUIDA)), ("▶ Em andamento", 130, lambda: mudar(processo.ANDAMENTO)),
                                    ("✖ Cancelada", 110, lambda: mudar(processo.CANCELADA)), ("↑", 44, lambda: mover(-1)), ("↓", 44, lambda: mover(1))):
        ctk.CTkButton(acoes, text=texto, width=largura, command=comando, **BOTAO_SECUNDARIO).pack(side="left", padx=(0, 6))
    ctk.CTkButton(acoes, text="Excluir etapa", width=110, command=lambda: excluir(), **BOTAO_SECUNDARIO).pack(side="right")
    aviso.grid(row=4, column=0, sticky="ew")

    def selecionada():
        selecao = tabela.selection()
        return linhas.get(selecao[0]) if selecao else None

    def recarregar(manter=None):
        tabela.delete(*tabela.get_children())
        linhas.clear()
        for etapa in processo.etapas(candidatura_id):
            item = tabela.insert("", END, values=(etapa["nome"], etapa["situacao"], _data_br(etapa["data_prevista"]), etapa["observacoes"]))
            linhas[item] = etapa
            if etapa["id"] == manter:
                tabela.selection_set(item)

    def mostrar(*_):
        etapa = selecionada()
        data.set(_data_br(etapa["data_prevista"]) if etapa else "")
        observacao.set(etapa["observacoes"] if etapa else "")

    def usar_modelo():
        aviso.configure(text="" if processo.iniciar(candidatura_id, modelo.get()) else "Este processo já tem etapas. Use Adicionar.")
        recarregar()

    def adicionar():
        try:
            processo.adicionar(candidatura_id, nova.get())
        except ValueError as e:
            aviso.configure(text=str(e))
            return
        nova.set("")
        aviso.configure(text="")
        recarregar()

    def salvar():
        etapa = selecionada()
        if not etapa:
            aviso.configure(text="Selecione uma etapa.")
            return
        try:
            cand_db.etapa_salvar(etapa["id"], data_prevista=processo.data_da_etapa(data.get()), observacoes=observacao.get().strip())
        except ValueError as e:
            aviso.configure(text=str(e))
            return
        aviso.configure(text="")
        recarregar(etapa["id"])

    def mudar(situacao):
        etapa = selecionada()
        if etapa:
            processo.mudar_situacao(etapa["id"], situacao)
            recarregar(etapa["id"])

    def mover(direcao):
        etapa = selecionada()
        if etapa:
            processo.mover(etapa["id"], candidatura_id, direcao)
            recarregar(etapa["id"])

    def excluir():
        etapa = selecionada()
        if etapa:
            cand_db.etapa_excluir(etapa["id"])
            recarregar()

    tabela.bind("<<TreeviewSelect>>", mostrar)
    recarregar()
    return {"tabela_etapas": tabela, "etapas_por_item": linhas, "modelo": modelo, "usar_modelo": usar_modelo, "nova_etapa": nova, "adicionar_etapa": adicionar,
            "mudar_etapa": mudar, "aviso_etapas": aviso}


# --- Diário ---
def _aba_diario(aba, c):
    existente = (cand_db.diarios_da_candidatura(c["id"]) or [{}])[0]
    aba.grid_columnconfigure(0, weight=1)
    aba.grid_rowconfigure(0, weight=1)
    tema.texto_ajuda(aba, "Anote logo depois da entrevista: as anotações ficam só com você. O que você escrever em Perguntas e Dificuldades vira treino em Treinar.", wraplength=780).grid(
        row=1, column=0, sticky="ew", pady=(4, 0))
    formulario = ctk.CTkScrollableFrame(aba, fg_color="transparent")
    formulario.grid(row=0, column=0, sticky="nsew")
    formulario.grid_columnconfigure(1, weight=1)
    entrevistador = _campo(formulario, 0, "Entrevistador", existente.get("entrevistador"))
    perguntas = _caixa(formulario, 1, "Perguntas feitas", existente.get("perguntas"))
    dificuldades = _caixa(formulario, 2, "Onde teve dificuldade", existente.get("dificuldades"))
    salario = _campo(formulario, 3, "Salário informado", existente.get("salario"))
    jornada = _campo(formulario, 4, "Jornada", existente.get("jornada"))
    beneficios = _campo(formulario, 5, "Benefícios", existente.get("beneficios"))
    atividades = _campo(formulario, 6, "Atividades do cargo", existente.get("atividades"))
    retorno = _campo(formulario, 7, "Retorno prometido até", _data_br(existente.get("retorno_ate") or ""), "05/11/2026")
    notas = _caixa(formulario, 8, "Notas", existente.get("notas"))
    resumo = _caixa(formulario, 9, "Resumo", existente.get("resumo"), altura=110)
    criterios = {}
    for indice, (campo, rotulo) in enumerate(cand_db.CRITERIOS_DA_ENTREVISTA):  # Notas de 1 a 5, para ver padrão nas entrevistas
        variavel = StringVar(formulario, value=str(existente.get(campo) or "—"))
        ctk.CTkLabel(formulario, text=f"Nota: {rotulo}", anchor="w").grid(row=10 + indice, column=0, sticky="w", padx=(0, 8), pady=2)
        ctk.CTkSegmentedButton(formulario, values=["—", "1", "2", "3", "4", "5"], variable=variavel).grid(row=10 + indice, column=1, sticky="w", pady=2)
        criterios[campo] = variavel
    estado = {"id": existente.get("id")}
    aviso = ctk.CTkLabel(aba, text="", anchor="w", justify="left", wraplength=780)
    aviso.grid(row=2, column=0, sticky="ew")

    def salvar():
        marcadas = cand_db.entrevistas_da_candidatura(c["id"])
        try:
            estado["id"] = processo.registrar_entrevista(c["id"], entrevista_id=marcadas[0]["id"] if marcadas else None, diario_id=estado["id"], entrevistador=entrevistador.get(),
                                                         perguntas=perguntas.get("1.0", END), dificuldades=dificuldades.get("1.0", END), salario=salario.get(), jornada=jornada.get(),
                                                         beneficios=beneficios.get(), atividades=atividades.get(), retorno_ate=retorno.get(), notas=notas.get("1.0", END),
                                                         **{campo: ("" if v.get() == "—" else v.get()) for campo, v in criterios.items()})
        except ValueError as e:
            aviso.configure(text=str(e), text_color=tema.cor_par("erro"))
            return False
        aviso.configure(text="Diário salvo.", text_color=tema.cor_par("sucesso"))
        return True

    def organizar():
        if not (ia.ia_configurada() and salvar()):
            return
        aviso.configure(text="Organizando com a IA...", text_color=tema.cor_par("texto"))
        diario = cand_db.diario_obter(estado["id"])

        def concluir(texto, erro):
            try:
                if texto:
                    resumo.delete("1.0", END)
                    resumo.insert("1.0", texto)
                aviso.configure(text=erro or "Resumo pronto. O que você anotou e o que a IA sugere ficam separados.")
            except TclError:
                pass  # A janela foi fechada enquanto a IA trabalhava

        def trabalhar():
            try:
                na_ui(concluir, processo.organizar_notas(c, diario), "")
            except ia.IAErro as e:
                print_log(f"Diário da entrevista: {e}")
                na_ui(concluir, "", "A IA não respondeu agora. Suas anotações estão salvas.")
        executar_em_thread(trabalhar)

    barra = ctk.CTkFrame(aba, fg_color="transparent")
    barra.grid(row=3, column=0, sticky="ew", pady=(4, 0))
    ctk.CTkButton(barra, text="💾 Salvar diário", width=140, height=34, command=salvar).pack(side="left")
    ctk.CTkButton(barra, text="🧠 Organizar com IA", width=160, command=organizar, **BOTAO_SECUNDARIO).pack(side="left", padx=6)
    return {"diario_entrevistador": entrevistador, "diario_dificuldades": dificuldades, "diario_retorno": retorno, "salvar_diario": salvar, "aviso_diario": aviso,
            "diario_criterios": criterios}


# --- Proposta ---
def _depois_de_salvar_a_proposta(c, proposta):
    """'Proposta salva.' mais o líquido estimado e as diferenças do anúncio e da entrevista, para perguntar antes de aceitar."""
    import modules.divergencias_oferta as divergencias  # Imports locais: só esta mensagem usa
    import modules.salario_liquido as liquido
    linhas = ["Proposta salva. Compare em Candidaturas > Comparar propostas."]
    if proposta and proposta.get("salario_bruto"):
        linhas.append(liquido.resumo(processo.estimativa_da_proposta(proposta)) + f". {liquido.AVISO}")
    diferencas = divergencias.diferencas(c, (cand_db.diarios_da_candidatura(c["id"]) or [None])[0], proposta)
    if diferencas:
        linhas.append("Mudou desde o anúncio ou a entrevista (pergunte antes de aceitar): " + "; ".join(diferencas) + ".")
    return "\n".join(linhas)

def _aba_objecoes(aba, c):
    """As objeções que o recrutador pode fazer nesta vaga, com uma resposta honesta montada dos seus dados, para treinar."""
    import modules.objecoes as objecoes  # Imports locais: só esta aba usa
    import modules.logistica_vaga as logistica
    tema.texto_ajuda(aba, "Perguntas difíceis que combinam com esta vaga e com o seu perfil, e uma resposta para você ajustar com as suas palavras. "
                          "Sem IA, só com o que você escreveu no currículo e em Configurações.", wraplength=780).pack(fill="x", pady=(4, 6))
    caixa = ctk.CTkTextbox(aba, wrap="word")
    caixa.pack(fill="both", expand=True)

    def mostrar():
        cfg = config_mgr.get_config()
        dados = email_mgr._dados_perfil_ativo()
        try:
            fatos = curriculo_ia.obter_texto_curriculo(dados.get("curriculo_path")) if dados.get("curriculo_path") else ""
        except Exception:
            fatos = ""
        vaga = {"categoria": c.get("categoria"), "cargo": c.get("vaga"), "texto": c.get("texto_vaga"), "local": ""}
        distancia = logistica.estimar(vaga)
        lista = objecoes.objecoes(vaga, f"{fatos}\n{cfg.get('robo_sobre_mim') or ''}", cfg, distancia["rotulo"] if distancia else None)
        caixa.delete("1.0", END)
        caixa.insert("1.0", objecoes.texto_para_treinar(lista) or "Nenhuma objeção típica para esta vaga com os seus dados.")
        return lista

    ctk.CTkButton(aba, text="🛡 Mostrar as objeções", width=180, height=34, command=mostrar).pack(anchor="w", pady=(6, 0))
    return {"objecoes_caixa": caixa, "mostrar_objecoes": mostrar}

def _aba_proposta(aba, c):
    existente = next((p for p in cand_db.propostas_listar() if p["candidatura_id"] == c["id"]), None)
    do_anuncio = processo.dados_do_anuncio(c)
    valor = lambda campo: (existente.get(campo) if existente else do_anuncio.get(campo)) or ""
    aba.grid_columnconfigure(1, weight=1)
    salario_inicial = processo.formatar_valor(existente["salario_bruto"]) if existente and existente["salario_bruto"] else do_anuncio["salario"]
    campos = {"empresa": _campo(aba, 0, "Empresa", valor("empresa")), "cargo": _campo(aba, 1, "Cargo", valor("cargo")), "salario": _campo(aba, 2, "Salário bruto", salario_inicial, "2.500,00"),
              "beneficios": _campo(aba, 3, "Benefícios", valor("beneficios")), "jornada": _campo(aba, 4, "Jornada", valor("jornada")), "escala": _campo(aba, 5, "Escala", valor("escala")),
              "modalidade": _campo(aba, 6, "Modalidade", valor("modalidade")), "endereco": _campo(aba, 7, "Endereço", valor("endereco")), "contrato": _campo(aba, 8, "Contrato", valor("contrato")),
              "experiencia": _campo(aba, 9, "Experiência", valor("experiencia"), "ex.: 45 + 45 dias"), "responder_ate": _campo(aba, 10, "Responder até", _data_br(existente["responder_ate"]) if existente else "", "05/11/2026")}
    observacoes = _caixa(aba, 11, "Observações", existente.get("observacoes") if existente else "", altura=52)
    tema.texto_ajuda(aba, "Os campos vêm do anúncio: corrija com o que a empresa disse. Anote o salário bruto: ao salvar, o app estima o líquido (tabelas de 2026, "
                          "não é contabilidade) e mostra o que mudou desde o anúncio e a entrevista.", wraplength=780).grid(
        row=12, column=0, columnspan=2, sticky="ew", pady=(4, 0))
    aviso = ctk.CTkLabel(aba, text="", anchor="w", justify="left", wraplength=780)
    aviso.grid(row=13, column=0, columnspan=2, sticky="ew")
    estado = {"id": existente["id"] if existente else None}

    def salvar():
        try:
            estado["id"] = processo.registrar_proposta(estado["id"], c["id"], **{chave: variavel.get() for chave, variavel in campos.items()}, observacoes=observacoes.get("1.0", END))
        except ValueError as e:
            aviso.configure(text=str(e), text_color=tema.cor_par("erro"))
            return False
        cand_db.alterar_status(c["id"], cand_db.OFERTA, automatico=True, descricao="proposta registrada")
        aviso.configure(text=_depois_de_salvar_a_proposta(c, cand_db.proposta_obter(estado["id"])), text_color=tema.cor_par("sucesso"))
        return True

    ctk.CTkButton(aba, text="💾 Salvar proposta", width=150, height=34, command=salvar).grid(row=14, column=0, columnspan=2, sticky="w", pady=(4, 0))
    return {"proposta_campos": campos, "salvar_proposta": salvar, "aviso_proposta": aviso}


def abrir(root, candidatura_id, aba="Etapas", modal=True):
    c = cand_db.obter(candidatura_id)
    if not c:
        return None
    nome = c["empresa"] or c["vaga"] or cand_db.descrever_destinatario(c["destinatario"])
    dialogo = tema.criar_dialogo(root, f"Processo seletivo — {nome}", 880, 680)
    abas = ctk.CTkTabview(dialogo)
    abas.pack(fill="both", expand=True, padx=12, pady=(6, 4))
    refs = {"dialogo": dialogo, "abas": abas}
    refs.update(_aba_etapas(abas.add("Etapas"), candidatura_id))
    refs.update(_aba_diario(abas.add("Diário da entrevista"), c))
    refs.update(_aba_proposta(abas.add("Proposta"), c))
    refs.update(_aba_objecoes(abas.add("Objeções"), c))
    abas.set(aba)
    ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(anchor="e", padx=14, pady=(0, 10))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    if modal:
        tema.exibir_modal(dialogo)
    return refs


# --- Comparação ---
def abrir_comparacao(root, modal=True):
    """Propostas lado a lado. O app não dá nota: a decisão depende do que é importante para você."""
    propostas = cand_db.propostas_listar()
    dialogo = tema.criar_dialogo(root, "Comparar propostas", 920, 620)
    if not propostas:
        ctk.CTkLabel(dialogo, text="Nenhuma proposta registrada.\nAbra uma candidatura e use Processo seletivo > Proposta.", justify="center").pack(expand=True)
        ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(pady=12)
        refs = {"dialogo": dialogo, "tabela": None}
    else:
        colunas = {"Condição": 240, **{f"{i + 1}. {p['empresa']}": 240 for i, p in enumerate(propostas)}}
        quadro, tabela = tema.criar_tabela(dialogo, colunas, altura=13)
        quadro.pack(fill="both", expand=True, padx=14, pady=(14, 6))
        for rotulo, valores in processo.comparar(propostas) + processo.linhas_extras(propostas):
            tabela.insert("", END, values=(rotulo, *valores))
        tema.texto_ajuda(dialogo, "Salário maior não quer dizer proposta melhor: pese deslocamento, benefícios e jornada. 'Não informado' é o que vale perguntar.", wraplength=880).pack(fill="x", padx=14)
        escolha = StringVar(dialogo, value=f"1. {propostas[0]['empresa']}")
        texto = ctk.CTkTextbox(dialogo, height=130, wrap="word")
        texto.pack(fill="x", padx=14, pady=6)

        def mostrar(*_):
            proposta = propostas[int(escolha.get().split(".")[0]) - 1]
            texto.delete("1.0", END)
            texto.insert("1.0", processo.rascunho_de_resposta(proposta, email_mgr._dados_perfil_ativo().get("seu_nome_completo", "")))

        def copiar():
            dialogo.clipboard_clear()
            dialogo.clipboard_append(texto.get("1.0", END).strip())

        barra = ctk.CTkFrame(dialogo, fg_color="transparent")
        barra.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkLabel(barra, text="Mensagem para pedir o que faltou:").pack(side="left")
        ctk.CTkOptionMenu(barra, variable=escolha, values=[f"{i + 1}. {p['empresa']}" for i, p in enumerate(propostas)], width=220, command=mostrar).pack(side="left", padx=6)
        ctk.CTkButton(barra, text="📋 Copiar", width=100, command=copiar, **BOTAO_SECUNDARIO).pack(side="left")
        ctk.CTkButton(barra, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
        mostrar()
        refs = {"dialogo": dialogo, "tabela": tabela, "texto": texto, "escolha": escolha}
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    if modal:
        tema.exibir_modal(dialogo)
    return refs
