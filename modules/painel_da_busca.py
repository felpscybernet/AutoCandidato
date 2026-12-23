"""Minha busca: como está a semana, a saúde do funil e o que o mercado do DF está pedindo, com base nas vagas que o app já leu. Só conta o
que está no banco: com poucas respostas, o painel diz que ainda é cedo em vez de tirar conclusão."""
import re
from collections import Counter
from datetime import datetime, timedelta
from statistics import median

import os
import webbrowser
from tkinter import filedialog

import customtkinter as ctk

from .utils import converter_data
import modules.analise_da_busca as analise
import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.documentos as documentos
import modules.processo_seletivo as processo
import modules.ui_tema as tema
import modules.vagas_whatsapp as vagas
import modules.versao_nova as versao_nova

# O link público de apoio ao projeto: a página do Apoia.se ou uma chave Pix aleatória. Nunca telefone, e-mail ou CPF (a faxina confere).
# Vazio, o botão "💚 Apoiar o projeto" não aparece.
LINK_APOIO = ""
DIAS_DO_MERCADO = 30
MINIMO_DE_RESPOSTAS = 5  # Menos que isso não mostra padrão nenhum
VAGAS_PARA_AS_PALAVRAS = 40
MINIMO_PARA_O_RAIO_X = 30  # Com menos vagas lidas, as porcentagens do Raio-X não querem dizer nada
TEXTO_PARA_INDICAR = ("Estou usando o AutoCandidato, um programa grátis para Windows que ajuda na busca de emprego: organiza as vagas, manda o "
                      "currículo por e-mail com uma mensagem para cada vaga, acompanha as candidaturas e lembra das entrevistas. Baixe aqui: "
                      + versao_nova.PAGINA)  # O link no fim fica clicável nas conversas; nada dos robôs, que os termos do WhatsApp e do LinkedIn proíbem
_VALOR = re.compile(r"\d[\d.]*(?:,\d{2})?")


def meta_da_semana(momento=None):
    """(enviadas nesta semana, meta). A semana começa na segunda."""
    momento = momento or datetime.now()
    segunda = (momento - timedelta(days=momento.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    enviadas = sum(1 for c in cand_db.listar() if (converter_data(c["criado_em"]) or datetime.min) >= segunda)
    return enviadas, int(config_mgr.get_config().get("meta_candidaturas_semana", 20) or 0)

def saude_do_funil():
    """Linhas de texto sobre as respostas. Com poucas, avisa que ainda não dá para concluir."""
    numeros = cand_db.desempenho(semanas=1)
    total, respondidas = sum(g[1] for g in numeros["por_canal"]), sum(g[2] for g in numeros["por_canal"])
    if not total:
        return ["Nenhuma candidatura para analisar ainda."]
    linhas = [f"{total} candidatura(s) acompanhada(s) e {respondidas} resposta(s): {100 * respondidas / total:.0f}% de resposta."]
    if respondidas < MINIMO_DE_RESPOSTAS:
        return linhas + [f"Com menos de {MINIMO_DE_RESPOSTAS} respostas, ainda é cedo para dizer o que funciona melhor."]
    for rotulo, grupos in (("canal", numeros["por_canal"]), ("tipo de vaga", numeros["por_tipo"])):
        contados = [g for g in grupos if g[1] >= MINIMO_DE_RESPOSTAS]
        if contados:
            melhor = max(contados, key=lambda g: g[2] / g[1])
            linhas.append(f"Melhor {rotulo}: {melhor[0]} ({100 * melhor[2] / melhor[1]:.0f}% de resposta em {melhor[1]} envios).")
    return linhas

_lugar = analise.lugar

def _valor_em_reais(salario):
    """'R$ 1.800,00' -> 1800.0. Faixa ou 'A combinar' ficam de fora: seria chute."""
    valores = _VALOR.findall(salario or "")
    return float(valores[0].replace(".", "").replace(",", ".")) if len(valores) == 1 else None

def _reais(valor):
    """1800.0 -> 'R$ 1.800,00'."""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def mercado(dias=DIAS_DO_MERCADO, palavras_que_faltam=None):
    """O que as vagas lidas nos últimos dias mostram: tipos, empresas, regiões, salários e exigências."""
    recentes = cand_db.vagas_recentes(dias, limite=1000)
    condicoes = [condicoes_vaga.de_json(v["condicoes"]) for v in recentes]
    salarios = [v for v in (_valor_em_reais(c.get("salario")) for c in condicoes) if v and v >= 500]
    contar = lambda valores, quantos=5: Counter(v for v in valores if v).most_common(quantos)
    faltam = palavras_que_faltam if palavras_que_faltam is not None else _palavras_que_mais_faltam(recentes)
    return {"vagas": len(recentes), "tipos": contar(v["categoria"] for v in recentes), "empresas": contar(v["empresa"] for v in recentes if v["empresa"].lower() != "confidencial"),
            "lugares": contar(_lugar(v["local"]) for v in recentes), "salario_mediano": median(salarios) if salarios else None, "salarios_contados": len(salarios),
            "exigencias": contar(e for c in condicoes for e in c.get("exigencias", [])), "faltam": faltam}

def _palavras_que_mais_faltam(recentes):
    """As habilidades que os anúncios mais citam e o seu currículo não: é o que os filtros automáticos procuram."""
    contagem = Counter()
    for vaga in [v for v in recentes if v["texto"]][:VAGAS_PARA_AS_PALAVRAS]:
        contagem.update(vagas.termos_que_faltam(vaga))
    return contagem.most_common(10)

def texto_do_post(momento=None):
    """Texto para publicar a semana no LinkedIn, sem dado de ninguém além de você."""
    numeros = cand_db.resumo_do_periodo(dias=7, fim=momento)
    return (f"Esta semana enviei {numeros['enviadas']} candidatura(s) com o AutoCandidato, o app em Python que criei para organizar a minha busca de emprego. "
            f"Ele leu {numeros['recebidas']} vaga(s) e cuidou da fila, dos prazos e das respostas. Sigo aberto a oportunidades em tecnologia no DF.")

def texto_do_raio_x(dados=None):
    """Texto para postar o que as vagas lidas mostram: conteúdo útil para quem procura emprego, que também divulga o app sem anúncio. Só
    números, áreas e regiões: nada de empresa, recrutador ou contato. Com poucas vagas, avisa que ainda é cedo."""
    dados = dados or mercado()
    total = dados["vagas"]
    if total < MINIMO_PARA_O_RAIO_X:
        return f"Com {total} vaga(s) lida(s) nos últimos {DIAS_DO_MERCADO} dias, ainda é cedo para o Raio-X (ele precisa de {MINIMO_PARA_O_RAIO_X})."
    com_porcentagem = lambda pares: ", ".join(f"{nome} ({100 * quantos / total:.0f}%)" for nome, quantos in pares[:3])
    linhas = [f"📊 Raio-X das vagas de emprego que chegaram até mim nos últimos {DIAS_DO_MERCADO} dias: {total} anúncios."]
    if dados["tipos"]:
        linhas.append(f"As áreas que mais apareceram: {com_porcentagem(dados['tipos'])}.")
    lugares = [nome for nome, _ in dados["lugares"] if nome != "Distrito Federal"][:3]  # Anúncio sem a cidade: não diz onde
    if lugares:
        linhas.append(f"Onde estavam: {', '.join(lugares)}.")
    mediana = f", com mediana de {_reais(dados['salario_mediano'])}" if dados["salario_mediano"] else ""
    linhas.append(f"{100 * dados['salarios_contados'] / total:.0f}% dos anúncios diziam o salário{mediana}.")
    if dados["exigencias"]:
        linhas.append(f"O que mais pediam: {com_porcentagem(dados['exigencias'])}.")
    linhas.append("Os números são do AutoCandidato, um app grátis e de código aberto que organiza a busca de emprego: " + versao_nova.PAGINA)
    return "\n".join(linhas)

def _lista(pares):
    return ", ".join(f"{nome} ({quantos})" for nome, quantos in pares) or "sem dados ainda"

def _metas(momento=None):
    feitas, meta = meta_da_semana(momento)
    semanas = analise.semanas(momento=momento)
    entrevistas_meta = int(config_mgr.get_config().get("meta_entrevistas_semana", 2) or 0)
    historico = ", ".join(f"{inicio:%d/%m}: {candidaturas}" for inicio, candidaturas, _ in semanas[-5:])
    return [f"{feitas} de {meta} candidaturas e {semanas[-1][2]} de {entrevistas_meta} entrevistas nesta semana.", f"Candidaturas por semana: {historico}."]

def _perdidas():
    quantas = sum(1 for v in cand_db.vagas_recentes(DIAS_DO_MERCADO, limite=2000) if v["decisao"] == vagas.PERDIDA)
    return f"{quantas} vaga(s) perdida(s) por prazo nos últimos {DIAS_DO_MERCADO} dias." if quantas else "Nenhuma vaga perdida por prazo."

def resumo(momento=None):
    """O painel inteiro em texto."""
    dados = mercado()
    salario = _reais(dados["salario_mediano"]) if dados["salario_mediano"] else "não informado"
    mapa = ", ".join(f"{nome}: {quantas} vaga(s), {feitas} candidatura(s)" + (f", {entrevistas} entrevista(s)" if entrevistas else "") for nome, quantas, feitas, entrevistas in analise.mapa()[:6])
    estudar = _lista(processo.temas_para_estudar())
    import modules.inteligencia_salarial as salarial  # Import local: só o painel usa as duas coisas juntas
    salarios_por_tipo = salarial.texto_das_estatisticas(salarial.estatisticas(cand_db.vagas_recentes(salarial.DIAS, limite=5000)))
    mudancas = analise.mudanca_de_mercado() or ["Nenhum tipo de vaga mudou 30% ou mais entre os últimos 30 dias e os 30 de antes."]
    contratam = "; ".join(f"{nome} ({cargos} cargos, {quantas} vagas)" for nome, cargos, quantas in analise.empresas_que_contratam()[:6]) or "nenhuma ainda"
    medias = cand_db.medias_das_entrevistas()
    notas = "; ".join(f"{criterio} {media:.1f} ({quantas})" for criterio, (media, quantas) in medias.items()) or "nenhuma entrevista com nota ainda"
    return "\n".join(("METAS", *_metas(momento), "", "SAÚDE DO FUNIL", *saude_do_funil(), _perdidas(), "", "O QUE ESTÁ DANDO RESULTADO", *analise.texto_dos_padroes(), "",
                      "RECUSAS", *analise.texto_das_recusas(), f"Para estudar, pelo seu diário de entrevistas: {estudar}", "",
                      f"O MERCADO NOS ÚLTIMOS {DIAS_DO_MERCADO} DIAS ({dados['vagas']} vagas lidas)", f"Tipos: {_lista(dados['tipos'])}", f"Empresas: {_lista(dados['empresas'])}",
                      f"Onde estão as vagas: {mapa or 'sem dados ainda'}", f"Salário mediano: {salario} ({dados['salarios_contados']} vaga(s) com salário escrito)",
                      f"Exigências mais comuns: {_lista(dados['exigencias'])}", salarios_por_tipo, "Mudança no mercado: " + "; ".join(mudancas),
                      f"Empresas que contratam sempre (3 cargos diferentes ou mais em 90 dias): {contratam}",
                      f"Notas das suas últimas entrevistas (1 a 5): {notas}", "", "O QUE OS ANÚNCIOS PEDEM E NÃO ESTÁ NO SEU CURRÍCULO",
                      f"{_lista(dados['faltam'])}", "Só acrescente ao currículo o que for verdade.", "", "O QUE O APP JÁ FEZ", *analise.texto_do_impacto(), "",
                      "TEXTO PARA POSTAR NO LINKEDIN", texto_do_post(momento), "", "RAIO-X DAS VAGAS, PARA POSTAR", texto_do_raio_x(dados)))

def gerar_pdf(caminho, momento=None):
    """O painel em PDF. Só números e nomes de empresas de anúncios públicos: nada de recrutadores, e-mails ou telefones."""
    blocos = [("titulo", "Minha busca de emprego"), ("texto", f"Gerado em {(momento or datetime.now()):%d/%m/%Y}.")]
    for trecho in resumo(momento).split("\n\n"):
        titulo, _, corpo = trecho.partition("\n")
        blocos.append(("subtitulo", titulo.capitalize()))
        blocos += [("texto", linha) for linha in corpo.splitlines()]
    documentos.escrever_pdf(caminho, blocos, "Minha busca de emprego")
    return caminho

def indicar(root, avisar=None):
    """Copia a mensagem pronta para indicar o app a quem também está procurando emprego. avisar(título, texto) mostra a confirmação: o ícone
    perto do relógio usa o aviso do Windows, porque a janela pode estar escondida; sem ele, aparece o aviso do canto da janela."""
    _copiar(root, TEXTO_PARA_INDICAR, "📣 Mensagem copiada", "Cole numa conversa com quem também está procurando emprego.", avisar)

def apoiar(root, avisar=None):
    """Abre a página de apoio; com uma chave Pix no lugar do link, copia a chave."""
    if not LINK_APOIO:
        return False
    if LINK_APOIO.lower().startswith("http"):
        webbrowser.open(LINK_APOIO)
    else:
        _copiar(root, LINK_APOIO, "💚 Chave Pix copiada", "Cole no app do seu banco. Obrigado por apoiar o projeto!", avisar)
    return True

def gerar_imagem(root, dias):
    """A imagem do resultado (PNG 1080x1080) e a pasta dela aberta. Só números: nada de empresa, recrutador ou contato."""
    import modules.imagem_do_resultado as imagem_do_resultado  # Import local: só esta tela usa o Pillow
    caminho = imagem_do_resultado.gerar(dias=dias)
    abrir_pasta = (lambda: os.startfile(os.path.dirname(caminho))) if hasattr(os, "startfile") else None
    tema.mostrar_toast(root, "🖼 Imagem pronta", os.path.basename(caminho), tipo="sucesso", acao=abrir_pasta, texto_acao="Abrir a pasta")
    if abrir_pasta:
        abrir_pasta()
    return caminho

def copiar_raio_x(root):
    _copiar(root, texto_do_raio_x(), "📊 Raio-X copiado", "Cole no LinkedIn ou num grupo de vagas. São só números: nada de empresa, recrutador ou contato.")

def _copiar(root, texto, titulo, detalhe, avisar=None):
    root.clipboard_clear()
    root.clipboard_append(texto)
    if avisar:
        avisar(titulo, detalhe)
    else:
        tema.mostrar_toast(root, titulo, detalhe, tipo="sucesso")

def abrir_trilha_de_carreira(root):
    import modules.trilha_carreira_gui as trilha_carreira_gui  # Import local: só esta janela usa
    return trilha_carreira_gui.abrir(root)

def abrir_treino_tecnico(root, tecnologia=None):
    import modules.treino_tecnico_gui as treino_tecnico_gui  # Import local: só esta janela usa
    return treino_tecnico_gui.abrir(root, tecnologia)

def abrir_radar(root):
    import modules.radar_gui as radar_gui  # Import local: só esta janela usa
    return radar_gui.abrir(root)

def abrir(root):
    dialogo = tema.criar_dialogo(root, "Minha busca", 1200, 620)
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.insert("1.0", resumo())
    caixa.configure(state="disabled")
    caixa.pack(fill="both", expand=True, padx=16, pady=(16, 8))

    def salvar_pdf():
        caminho = filedialog.asksaveasfilename(parent=dialogo, title="Salvar em PDF", defaultextension=".pdf", initialfile="minha_busca.pdf", filetypes=[("PDF", "*.pdf")])
        if caminho:
            gerar_pdf(caminho)
            tema.mostrar_toast(root, "📄 Relatório salvo", caminho.rsplit("/", 1)[-1], tipo="sucesso")

    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16, pady=(0, 12))
    ctk.CTkButton(barra, text="📄 Salvar em PDF", width=150, command=salvar_pdf).pack(side="left")
    ctk.CTkButton(barra, text="📣 Indicar a um amigo", width=170, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: indicar(root)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="📊 Copiar Raio-X das vagas", width=200, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: copiar_raio_x(root)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="🧭 Radar de tecnologias", width=190, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: abrir_radar(root)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="🧠 Treino técnico de TI", width=190, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: abrir_treino_tecnico(root)).pack(side="left", padx=(8, 0))
    barra_ti = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra_ti.pack(fill="x", padx=16, pady=(0, 12))
    ctk.CTkButton(barra_ti, text="🎓 Trilha de carreira em TI", width=210, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: abrir_trilha_de_carreira(root)).pack(side="left")
    periodo = ctk.CTkSegmentedButton(barra, values=["Semana", "Mês"])
    periodo.set("Semana")
    ctk.CTkButton(barra, text="🖼 Imagem do meu resultado", width=200, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=lambda: gerar_imagem(root, {"Semana": 7, "Mês": 30}[periodo.get()])).pack(side="left", padx=(8, 0))
    periodo.pack(side="left", padx=(6, 0))
    if LINK_APOIO:
        ctk.CTkButton(barra, text="💚 Apoiar o projeto", width=160, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                      command=lambda: apoiar(root)).pack(side="left", padx=(8, 0))
    ctk.CTkButton(barra, text="Fechar", width=90, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return {"dialogo": dialogo, "caixa": caixa, "salvar_pdf": salvar_pdf}
