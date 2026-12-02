"""Tela 'Preencher ficha de cadastro (PDF)': você escolhe o PDF que o recrutador mandou, confere as respostas que o app sugere (com os seus
dados e o currículo), completa o que faltou e gera a cópia preenchida ao lado do original. O que você digitar de nascimento, telefone,
cidade, endereço, CEP e pretensão pode ficar guardado em Seus dados para a próxima ficha."""
import os
import re
from tkinter import BooleanVar, StringVar, filedialog, messagebox

import customtkinter as ctk

from .utils import print_log
import modules.config_manager as config_mgr
import modules.ficha_pdf as ficha
import modules.ui_tema as tema

# O que você responder aqui pode ir para Configurações > Seus dados (só quando lá ainda está vazio)
GUARDAR = {"telefone": "meu_telefone", "cidade": "minha_regiao", "data_nascimento": "minha_data_nascimento", "pretensao": "minha_pretensao",
           "endereco": "meu_endereco", "cep": "meu_cep"}
EM_BRANCO = "(em branco)"


def texto_da_resposta(pergunta):
    """A resposta como aparece na tela: as linhas separadas por ' | ' e a cidade e a data como 'Cidade, 18 de novembro de 2026'."""
    if pergunta.tipo == "local_data":
        cidade, dia, mes, ano = ((pergunta.resposta or "").split("|") + ["", "", "", ""])[:4]
        return f"{cidade}, {dia} de {mes} de {ano}" if dia else cidade
    return (pergunta.resposta or "").replace("\n", " | ")

def resposta_do_texto(pergunta, texto):
    """O contrário de texto_da_resposta: o que você digitou volta para o formato da ficha."""
    texto = (texto or "").strip()
    if pergunta.tipo == "local_data":
        achado = re.match(r"^(.*?),\s*(\d{1,2})\s+de\s+([^\s,]+)\s+de\s+(\d{4})$", texto)
        return "|".join(achado.groups()) if achado else texto
    return texto.replace(" | ", "\n")

def guardar_meus_dados(perguntas, cfg=None):
    """Grava em Seus dados o que você respondeu na ficha e ainda não estava lá. Retorna as chaves gravadas."""
    cfg = config_mgr.get_config() if cfg is None else cfg
    gravadas = []
    for pergunta in perguntas:
        chave, valor = GUARDAR.get(pergunta.chave), (pergunta.resposta or "").strip()
        if chave and valor and not str(cfg.get(chave) or "").strip() and chave not in gravadas:
            config_mgr.definir_valor(chave, valor)
            gravadas.append(chave)
    return gravadas

def abrir(root, caminho=None, vaga=""):
    """Abre a tela da ficha. Retorna as referências da tela (para os testes) ou None se você não escolheu um PDF que dá para ler."""
    caminho = caminho or filedialog.askopenfilename(parent=root, title="Escolha a ficha em PDF que o recrutador mandou",
                                                    filetypes=[("PDF", "*.pdf"), ("Todos os arquivos", "*.*")])
    if not caminho:
        return None
    try:
        perguntas = ficha.preencher_ficha(caminho, vaga=vaga)
    except Exception as e:  # PDF protegido, quebrado ou que não é PDF
        messagebox.showerror("Ficha em PDF", f"Não deu para ler este PDF ({e.__class__.__name__}).", parent=root)
        return None
    if not perguntas:
        messagebox.showinfo("Ficha em PDF", "Não achei perguntas neste PDF. Se a ficha é uma foto (sem texto de verdade), o app não consegue "
                                            "ler: preencha à mão ou peça ao recrutador a ficha em Word ou PDF.", parent=root)
        return None

    dialogo = tema.criar_dialogo(root, "Preencher ficha de cadastro", 960, 680)
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")  # A barra vai primeiro: com a tela pequena, o botão nunca some
    barra.pack(side="bottom", fill="x", padx=16, pady=10)
    guardar = BooleanVar(dialogo, value=True)
    ctk.CTkCheckBox(barra, text="Guardar nascimento, telefone, cidade, endereço, CEP e pretensão em Seus dados (para a próxima ficha)",
                    variable=guardar).pack(side="left")
    em_branco = len(ficha.faltando(perguntas))
    ctk.CTkLabel(dialogo, text=(f"{os.path.basename(caminho)}: {len(perguntas)} pergunta(s), {em_branco} em branco. O app só põe o que está nos seus "
                                "dados e no currículo; complete o resto (o que ficar em branco você ainda preenche no navegador)."),
                 anchor="w", justify="left", wraplength=920).pack(fill="x", padx=16, pady=(14, 6))
    lista = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
    lista.pack(fill="both", expand=True, padx=12)
    campos = []
    for pergunta in perguntas:
        linha = ctk.CTkFrame(lista, fg_color="transparent")
        linha.pack(fill="x", pady=2)
        vazia = not (pergunta.resposta or "").replace("|", "").strip()
        ctk.CTkLabel(linha, text=pergunta.texto[:90], width=360, anchor="w", justify="left", wraplength=350,
                     text_color=tema.cor_par("aviso") if vazia else tema.cor_par("texto")).pack(side="left", padx=(4, 8))
        if pergunta.tipo == "escolha":
            variavel = StringVar(dialogo, value=pergunta.resposta or EM_BRANCO)
            ctk.CTkOptionMenu(linha, variable=variavel, values=[EM_BRANCO] + [o.nome for o in pergunta.opcoes], width=300,
                              dynamic_resizing=False).pack(side="left")
        else:
            variavel = StringVar(dialogo, value=texto_da_resposta(pergunta))
            dica = {"data": "dd/mm/aaaa", "local_data": "Cidade, 18 de novembro de 2026"}.get(pergunta.tipo, "")
            ctk.CTkEntry(linha, textvariable=variavel, placeholder_text=dica).pack(side="left", fill="x", expand=True, padx=(0, 6))
        campos.append((pergunta, variavel))

    def gerar():
        for pergunta, variavel in campos:
            valor = variavel.get()
            pergunta.resposta = "" if valor == EM_BRANCO else (valor if pergunta.tipo == "escolha" else resposta_do_texto(pergunta, valor))
        try:
            destino = ficha.gerar(caminho, perguntas)
        except Exception as e:
            messagebox.showerror("Ficha em PDF", f"Não deu para gravar a ficha preenchida ({e.__class__.__name__}: {str(e)[:150]}).", parent=dialogo)
            return None
        gravadas = guardar_meus_dados(perguntas) if guardar.get() else []
        print_log(f"Ficha preenchida: {destino}" + (f" (guardado em Seus dados: {', '.join(gravadas)})" if gravadas else ""))
        dialogo.destroy()
        if messagebox.askyesno("Ficha preenchida", f"Pronto: {destino}\n\nAbrir agora? No Edge ou no Chrome você ainda pode mudar qualquer resposta "
                                                    "antes de mandar de volta para o recrutador.", parent=root) and hasattr(os, "startfile"):
            os.startfile(destino)
        return destino

    ctk.CTkButton(barra, text="📄 Gerar PDF preenchido", width=200, height=36, command=gerar).pack(side="right")
    ctk.CTkButton(barra, text="Cancelar", width=100, height=36, fg_color="transparent", border_width=1, text_color=tema.cor_par("texto"),
                  command=dialogo.destroy).pack(side="right", padx=8)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return {"dialogo": dialogo, "perguntas": perguntas, "campos": campos, "guardar": guardar, "gerar": gerar}
