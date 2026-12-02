"""Várias vagas coladas de uma vez: o app lê cada uma, mostra a lista com o que vai acontecer e manda o currículo para as marcadas."""
from tkinter import TclError

import customtkinter as ctk

from .utils import executar_em_thread, formatar_telefone, na_ui
import modules.ui_tema as tema
import modules.vagas_whatsapp as vagas

MARCADA, DESMARCADA, FORA = "☑", "☐", "—"
COLUNAS = {"": 34, "Cargo": 200, "Empresa": 150, "Contato": 210, "Nota": 50, "Situação": 380}
MARCADAS_DE_INICIO = (vagas.SIMULACAO, vagas.AGENDADA, vagas.INSCRICAO_LINK, vagas.PRESENCIAL, vagas.VIA_WHATSAPP)


def contato(resultado):
    if resultado.get("email"):
        return resultado["email"]
    if resultado.get("whatsapp"):
        return f"WhatsApp {formatar_telefone(resultado['whatsapp'])}"
    return resultado.get("link") or resultado.get("endereco") or "sem contato"

def situacao(resultado):
    """O que vai acontecer (na lista) ou o que aconteceu (depois do envio), em poucas palavras."""
    decisao, motivo = resultado["decisao"], resultado.get("motivo") or ""
    if decisao == vagas.SIMULACAO:
        texto = "Pronta: vai por e-mail" if resultado.get("email") else "Pronta: vai pelo WhatsApp"
    elif decisao == vagas.INSCRICAO_LINK:
        texto = "Vira tarefa: inscrição pelo link"
    elif decisao == vagas.PRESENCIAL:
        texto = "Vira tarefa: entregar o currículo"
    else:
        texto = f"{decisao}: {motivo}"
    return texto + (f" · Atenção: {resultado['duvida']}" if resultado.get("duvida") and decisao == vagas.SIMULACAO else "")

def resumo(feitos):
    contagem = {}
    for feito in feitos:
        contagem[feito["decisao"]] = contagem.get(feito["decisao"], 0) + 1
    return ", ".join(f"{n} {decisao.lower()}" for decisao, n in sorted(contagem.items(), key=lambda par: -par[1]))

def abrir(root, texto):
    """Abre a lista e começa a leitura em segundo plano. Nada é enviado antes do clique em Enviar."""
    dialogo = tema.criar_dialogo(root, "Várias vagas do texto colado", 1080, 600)
    estado = {"resultados": [], "marcadas": set(), "enviando": False}
    status = ctk.CTkLabel(dialogo, text="Lendo as vagas...", anchor="w", font=tema.fonte(13, True))
    status.pack(fill="x", padx=16, pady=(14, 6))
    # Os botões entram antes da tabela: com pouca altura, quem encolhe é a tabela (em 03/11/2026, ela escondeu o botão Enviar)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=(0, 14))
    tema.texto_ajuda(dialogo, "Clique duas vezes numa linha (ou aperte Espaço) para marcar ou desmarcar. Vaga já enviada, sem contato ou "
                              "repetida no texto não pode ser marcada. Os e-mails saem um de cada vez, com o seu currículo.",
                     wraplength=1040).pack(side="bottom", fill="x", padx=16, pady=6)
    quadro, tabela = tema.criar_tabela(dialogo, COLUNAS, altura=12)
    quadro.pack(fill="both", expand=True, padx=16)

    def mostrar_status(texto_status):
        try:
            status.configure(text=texto_status)
        except TclError:
            pass

    def preencher():
        tabela.delete(*tabela.get_children())
        for indice, r in enumerate(estado["resultados"]):
            marca = MARCADA if indice in estado["marcadas"] else (DESMARCADA if r["decisao"] in vagas.DECISOES_DA_LISTA else FORA)
            nota = "" if r.get("compatibilidade") is None else str(r["compatibilidade"])
            tabela.insert("", "end", iid=str(indice), values=(marca, r.get("cargo") or "Vaga", r.get("empresa") or "", contato(r), nota, situacao(r)))
        botao_enviar.configure(text=f"📤 Enviar para as marcadas ({len(estado['marcadas'])})",
                               state="normal" if estado["marcadas"] and not estado["enviando"] else "disabled")

    def alternar(_evento=None):
        if estado["enviando"]:
            return
        for iid in tabela.selection():
            indice = int(iid)
            if estado["resultados"][indice]["decisao"] in vagas.DECISOES_DA_LISTA:
                estado["marcadas"] ^= {indice}
        preencher()

    def marcar_todas(marcar):
        estado["marcadas"] = {i for i, r in enumerate(estado["resultados"]) if r["decisao"] in vagas.DECISOES_DA_LISTA} if marcar else set()
        preencher()

    def lida(resultados, erro):
        if erro:
            mostrar_status(f"Não consegui ler as vagas: {erro}")
            return
        estado["resultados"] = resultados
        estado["marcadas"] = {i for i, r in enumerate(resultados) if r["decisao"] in MARCADAS_DE_INICIO}
        try:
            preencher()
        except TclError:
            return  # A janela foi fechada durante a leitura
        prontas = sum(1 for r in resultados if r["decisao"] == vagas.SIMULACAO)
        mostrar_status(f"{len(resultados)} vaga(s) no texto: {prontas} pronta(s) para enviar. Confira as marcadas e clique em Enviar." if resultados
                       else "Não achei vaga de emprego no texto.")

    def ler():
        try:
            resultados = vagas.analisar_coladas(texto, ao_avancar=lambda feitos, total: na_ui(mostrar_status, f"Lendo as vagas... {feitos} de {total}"))
            na_ui(lida, resultados, "")
        except Exception as e:  # A janela continua aberta e diz o que houve
            na_ui(lida, [], f"{e.__class__.__name__}: {e}")

    def enviar():
        escolhidas = [estado["resultados"][i] for i in sorted(estado["marcadas"])]
        if not escolhidas or estado["enviando"]:
            return
        estado["enviando"] = True
        preencher()
        mostrar_status(f"Enviando... 0 de {len(escolhidas)}")

        def concluir(feitos):
            for indice, feito in zip(sorted(estado["marcadas"]), feitos):
                estado["resultados"][indice] = feito
            estado["marcadas"] = set()
            try:
                preencher()
            except TclError:
                return
            mostrar_status(f"Pronto: {resumo(feitos)}. Tudo está na tabela da página do WhatsApp.")

        def trabalhar():
            feitos = vagas.enviar_coladas(escolhidas, ao_avancar=lambda feitos_ate_aqui, total: na_ui(mostrar_status, f"Enviando... {feitos_ate_aqui} de {total}"))
            na_ui(concluir, feitos)
        executar_em_thread(trabalhar)

    botao_enviar = ctk.CTkButton(barra, text="📤 Enviar para as marcadas (0)", width=240, height=38, state="disabled", command=enviar)
    botao_enviar.pack(side="right")
    secundario = dict(height=34, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"))
    ctk.CTkButton(barra, text="Fechar", width=90, command=dialogo.destroy, **secundario).pack(side="right", padx=8)
    ctk.CTkButton(barra, text=f"{MARCADA} Marcar todas", width=140, command=lambda: marcar_todas(True), **secundario).pack(side="left")
    ctk.CTkButton(barra, text=f"{DESMARCADA} Desmarcar todas", width=160, command=lambda: marcar_todas(False), **secundario).pack(side="left", padx=8)
    tabela.bind("<Double-1>", alternar)
    tabela.bind("<space>", alternar)
    executar_em_thread(ler)
    return {"dialogo": dialogo, "tabela": tabela, "status": status, "estado": estado, "botao_enviar": botao_enviar, "alternar": alternar,
            "marcar_todas": marcar_todas, "enviar": enviar}
