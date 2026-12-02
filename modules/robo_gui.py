"""O que o robô de respostas fez: cada mensagem de recrutador, a resposta escrita pela IA e se ela saiu sozinha ou espera você."""
from tkinter import END, TclError

import customtkinter as ctk

from .utils import linha_unica, converter_data
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.ui_tema as tema

COLUNAS = {"Quando": 110, "Canal": 80, "Com quem": 190, "Mensagem": 260, "Resposta": 260, "Situação": 140}
LIMITE_LINHAS = 300


def estado_da_chave(cfg=None):
    """Uma frase sobre o que o robô faz agora, com as chaves das Configurações."""
    cfg = cfg or config_mgr.get_config()
    if not cfg.get("robo_preparar_respostas", True):
        return "O robô está desligado: ligue em Configurações > E-mail e follow-up > Robô de respostas."
    if not cfg.get("robo_responder_sozinho"):
        return ("A IA escreve a resposta de cada recrutador e ela espera o seu clique em Início > O que fazer hoje > Responder recrutador. "
                "Para o simples sair sozinho, ligue 'Enviar sozinho' nas Configurações.")
    return ("O simples sai sozinho (cumprimento, pergunta que os seus dados respondem, pedido de currículo, recusa e a resposta de espera de um "
            "convite). Horário, proposta, documentos e o que os seus dados não respondem esperam você, com aviso no celular.")

def _quando(texto):
    data = converter_data(texto)
    return f"{data:%d/%m %H:%M}" if data else ""

def abrir_historico(root, abrir_resposta=None):
    """A lista do que o robô fez. abrir_resposta(candidatura_id) abre o Responder da candidatura escolhida."""
    dialogo = tema.criar_dialogo(root, "🤖 Robô de respostas", 1060, 600)
    estado = {"linhas": {}}
    # Os botões e o detalhe entram antes da tabela: com pouca altura, quem encolhe é a tabela
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(side="bottom", fill="x", padx=16, pady=(0, 14))
    detalhe = ctk.CTkTextbox(dialogo, height=130, wrap="word", font=tema.fonte(12))
    detalhe.pack(side="bottom", fill="x", padx=16, pady=(6, 8))
    tema.texto_ajuda(dialogo, estado_da_chave(), wraplength=1020).pack(fill="x", padx=16, pady=(14, 6))
    quadro, tabela = tema.criar_tabela(dialogo, COLUNAS, altura=10)
    quadro.pack(fill="both", expand=True, padx=16)

    def selecionada():
        selecao = tabela.selection()
        return estado["linhas"].get(selecao[0]) if selecao else None

    def mostrar(_evento=None):
        linha = selecionada()
        detalhe.configure(state="normal")
        detalhe.delete("1.0", END)
        if linha:
            partes = [f"Mensagem de {linha['de'] or linha['nome']} ({linha['canal']}, {_quando(linha['recebida_em'])}):\n{linha['mensagem'] or '(escrita por você)'}",
                      f"Resposta ({linha['situacao']}):\n{linha['resposta'] or '(nenhuma)'}"]
            if linha["precisa_de_voce"]:
                partes.append(f"Falta você: {linha['precisa_de_voce']}")
            if linha["motivo"]:
                partes.append(f"Por quê: {linha['motivo']}")
            detalhe.insert("1.0", "\n\n".join(partes))
        detalhe.configure(state="disabled")
        botao_responder.configure(state="normal" if linha and abrir_resposta else "disabled")

    def preencher():
        tabela.delete(*tabela.get_children())
        estado["linhas"].clear()
        for linha in cand_db.robo_listar(LIMITE_LINHAS):
            linha["nome"] = linha.get("empresa") or linha.get("vaga") or cand_db.descrever_destinatario(linha.get("destinatario") or "")
            iid = str(linha["id"])
            estado["linhas"][iid] = linha
            tabela.insert("", "end", iid=iid, values=(_quando(linha["criado_em"]), linha["canal"], linha["nome"],
                                                      linha_unica(linha["mensagem"])[:90], linha_unica(linha["resposta"])[:90], linha["situacao"]))
        if not estado["linhas"]:
            detalhe.configure(state="normal")
            detalhe.insert("1.0", "Nenhuma resposta ainda: o robô entra em ação quando um recrutador responder a uma candidatura sua.")
            detalhe.configure(state="disabled")

    def responder():
        linha = selecionada()
        if linha and abrir_resposta:
            abrir_resposta(linha["candidatura_id"])
            try:
                preencher()
            except TclError:
                pass  # A janela foi fechada enquanto o Responder estava aberto

    botao_responder = ctk.CTkButton(barra, text="💬 Abrir para responder", width=200, height=36, state="disabled", command=responder)
    botao_responder.pack(side="right")
    ctk.CTkButton(barra, text="Fechar", width=90, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="right", padx=8)
    ctk.CTkButton(barra, text="↻ Atualizar", width=110, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=preencher).pack(side="left")
    tabela.bind("<<TreeviewSelect>>", mostrar)
    tabela.bind("<Double-1>", lambda _e: responder())
    preencher()
    mostrar()
    return {"dialogo": dialogo, "tabela": tabela, "detalhe": detalhe, "estado": estado, "preencher": preencher, "botao_responder": botao_responder,
            "responder": responder}
