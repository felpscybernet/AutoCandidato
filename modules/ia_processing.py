"""Análise de vagas por imagem, OCR ou texto colado, e o diálogo de revisão antes do envio manual."""
import base64
import io
import json
import mimetypes
import os
import re
from tkinter import filedialog, messagebox, StringVar, END, TclError

import customtkinter as ctk
import requests

from .utils import (print_log, encontrar_placeholders, extrair_emails, extrair_telefone, normalizar_telefone, contem_palavra,
                    extrair_assunto_pedido, REGEX_EMAIL, executar_em_thread, na_ui, msg_aviso, msg_erro, preencher_assunto_pedido)
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.filtro_golpe as filtro_golpe
import modules.email_manager as email_mgr
import modules.ia_cliente as ia
import modules.lote_gui as lote_gui
import modules.profile_manager as profile_mgr
import modules.ui_tema as tema
import modules.vagas_whatsapp as vagas_whatsapp

ORIGEM_IMAGEM_IA = "Imagem Analisada (IA)"
PLACEHOLDERS_FALLBACK = ["nome_empresa", "nome_vaga", "local_vaga", "email_contato", "telefone_contato", "principais_habilidades"]
TAMANHO_MAX_IMAGEM_IA = 2000  # px; imagens maiores são reduzidas antes do envio (mais rápido e barato)
TAMANHO_MAX_BYTES_IMAGEM_IA = 3_500_000  # O Claude recusa imagens acima de 5 MB (o base64 aumenta o tamanho em 1/3)

# Referências da GUI (definidas pelo main_app)
_refs = {}


def set_gui_refs(**refs):
    """Define as referências para os widgets da GUI usados neste módulo."""
    _refs.update(refs)

def _ref(nome):
    return _refs.get(nome)

def _placeholders_configurados():
    texto = config_mgr.get_config().get("placeholders_para_ia_extrair", config_mgr.DEFAULT_CONFIG["placeholders_para_ia_extrair"])
    return [ph.strip() for ph in texto.split(",") if ph.strip()] or list(PLACEHOLDERS_FALLBACK)

def _resumir_vaga():
    return bool(config_mgr.get_config().get("resumir_vaga_com_ia", True))


# --- Chamadas à IA (podem rodar em qualquer thread) ---
def extrair_info_vaga_com_ia(texto_vaga, placeholders_desejados, imagem_base64=None, mime_type="image/jpeg", solicitar_resumo=False):
    """Usa a IA (Gemini ou Claude) para extrair os dados da vaga. Retorna um dicionário (com strings vazias se falhar)."""
    campos = list(dict.fromkeys(list(placeholders_desejados) + ["email_contato", "telefone_contato"]))
    resultado = {ph: "" for ph in campos}
    if solicitar_resumo:
        resultado["_resumo_vaga_ia_"] = ""
    if imagem_base64:
        resultado["_texto_completo_ia_"] = texto_vaga or ""

    if not ia.ia_configurada():
        print_log(f"API Key do {ia.provedor()} não configurada. Pulando extração com IA.")
        return resultado
    if not (texto_vaga or imagem_base64):
        return resultado

    print_log(f"{ia.provedor()}: extraindo {', '.join(campos)}{' e resumo' if solicitar_resumo else ''}...")
    schema_dados = {"type": "OBJECT", "properties": {ph: {"type": "STRING", "description": f"Valor para {ph.replace('_', ' ')}"} for ph in campos}}
    pedido_resumo = " Gere também um resumo conciso da vaga em 2-3 frases." if solicitar_resumo else ""

    if imagem_base64:
        prompt = ("Esta é uma imagem de uma vaga de emprego. Primeiro, extraia todo o texto visível da imagem. "
                  f"Depois, com base nesse texto, preencha os campos: {', '.join(campos)}.{pedido_resumo} "
                  "Se um campo não for encontrado, retorne uma string vazia.")
        parts = [{"text": prompt}, {"inline_data": {"mime_type": mime_type, "data": imagem_base64}}]
        propriedades = {"texto_completo_extraido_img": {"type": "STRING", "description": "Todo o texto reconhecido na imagem."},
                        "dados_estruturados_vaga_img": schema_dados}
    else:
        prompt = (f"Analise a descrição de vaga abaixo e extraia os campos: {', '.join(campos)}.{pedido_resumo} "
                  f"Se algo não for encontrado, retorne string vazia.\n\nVaga:\n```\n{texto_vaga}\n```")
        parts = [{"text": prompt}]
        propriedades = dict(schema_dados["properties"])
    if solicitar_resumo:
        propriedades["resumo_vaga"] = {"type": "STRING", "description": "Resumo conciso da vaga."}

    try:
        dados = ia.gerar_json(parts, {"type": "OBJECT", "properties": propriedades}, prioridade=ia.P1)  # Você está esperando na tela
    except ia.IAErro as e:
        print_log(f"Erro na extração com IA: {e}")
        msg_aviso(f"API {ia.provedor()}", f"Não foi possível extrair os dados com IA:\n{e}")
        return resultado

    print_log(f"IA (bruto): {json.dumps(dados, ensure_ascii=False)[:1000]}")
    dados_vaga = dados.get("dados_estruturados_vaga_img", {}) if imagem_base64 else dados
    for ph in campos:
        resultado[ph] = str(dados_vaga.get(ph) or "").strip()
    if imagem_base64:
        resultado["_texto_completo_ia_"] = dados.get("texto_completo_extraido_img") or texto_vaga or ""
    if solicitar_resumo:
        resultado["_resumo_vaga_ia_"] = dados.get("resumo_vaga", "")
    return resultado

def sugerir_melhoria_email_com_ia(corpo_email_atual, texto_vaga, placeholders_preenchidos):
    """Pede à IA uma versão melhorada do e-mail. Retorna o texto sugerido ou None."""
    if not ia.ia_configurada():
        msg_aviso(f"API Key {ia.provedor()}", f"API Key do {ia.provedor()} não configurada. Verifique as Configurações.")
        return None
    print_log(f"{ia.provedor()}: solicitando sugestão de melhoria para o e-mail...")
    prompt = (f"Contexto da vaga:\n```\n{texto_vaga or 'N/A'}\n```\n"
              f"Informações preenchidas:\n{json.dumps(placeholders_preenchidos, indent=2, ensure_ascii=False)}\n\n"
              f"E-mail atual:\n```\n{corpo_email_atual}\n```\n\n"
              "Instrução: revise o e-mail atual para torná-lo mais impactante, objetivo e alinhado com a vaga. "
              "Mantenha o tom profissional, em português do Brasil, e a menção ao currículo em anexo. "
              "Mantenha exatamente os placeholders entre chaves (como {seu_nome_completo}). "
              "Não invente experiências que não estejam no texto. "
              "Retorne APENAS o corpo do e-mail revisado, sem comentários.")
    try:
        sugestao = ia.limpar_bloco_codigo(ia.gerar_conteudo([{"text": prompt}], {"temperature": 0.7}, prioridade=ia.P1))
        print_log("A IA sugeriu uma nova versão do e-mail.")
        return sugestao
    except ia.IAErro as e:
        print_log(f"Erro ao obter sugestão da IA: {e}")
        msg_erro(f"API {ia.provedor()}", f"Não foi possível obter a sugestão:\n{e}")
        return None


# --- Filtros ---
def _lista_config(chave):
    return [p.strip() for p in config_mgr.get_config().get(chave, "").split(",") if p.strip()]

def verifica_palavras_chave(texto_vaga, mostrar_aviso=True):
    """Verifica palavras obrigatórias/proibidas (palavra inteira, sem diferenciar acentos/maiúsculas)."""
    obrigatorias = _lista_config("palavras_chave_obrigatorias")
    faltando = [p for p in obrigatorias if not contem_palavra(texto_vaga, p)]
    if faltando:
        print_log(f"Vaga REJEITADA: faltam palavras obrigatórias ({', '.join(faltando)}).")
        if mostrar_aviso:
            messagebox.showwarning("Filtro Palavras-Chave", f"A vaga não contém as palavras obrigatórias: {', '.join(faltando)}")
        return False

    proibida = next((p for p in _lista_config("palavras_chave_proibidas") if contem_palavra(texto_vaga, p)), None)
    if proibida:
        print_log(f"Vaga REJEITADA: contém a palavra proibida '{proibida}'.")
        if mostrar_aviso:
            messagebox.showwarning("Filtro Palavras-Chave", f"A vaga contém a palavra proibida: {proibida}")
        return False
    return True


# --- Imagens / OCR ---
def _imagem_pil_para_base64(img):
    """Imagem já aberta (ex.: colada com Ctrl+V) -> (base64 JPEG, mime), reduzida se for muito grande."""
    img = img.convert("RGB")
    img.thumbnail((TAMANHO_MAX_IMAGEM_IA, TAMANHO_MAX_IMAGEM_IA))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=90)
    return base64.b64encode(buffer.getvalue()).decode("utf-8"), "image/jpeg"

def _imagem_para_base64(caminho):
    """Lê a imagem (reduzindo se for muito grande) e retorna (base64, mime_type)."""
    try:
        from PIL import Image
        formato_aceito = mimetypes.guess_type(caminho)[0] in ("image/png", "image/jpeg", "image/webp")
        grande_demais = os.path.getsize(caminho) > TAMANHO_MAX_BYTES_IMAGEM_IA
        with Image.open(caminho) as img:
            if max(img.size) > TAMANHO_MAX_IMAGEM_IA or img.mode not in ("RGB", "L") or not formato_aceito or grande_demais:
                return _imagem_pil_para_base64(img)
    except Exception as e:
        print_log(f"AVISO: não foi possível otimizar a imagem ({e}). Enviando o arquivo original.")
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8"), mimetypes.guess_type(caminho)[0] or "image/jpeg"

def preprocessar_imagem_para_ocr(caminho_arquivo):
    """Pré-processa uma imagem para melhorar a precisão do OCR."""
    try:
        from PIL import Image, ImageOps, ImageFilter
        imagem = ImageOps.grayscale(Image.open(caminho_arquivo))
        imagem = ImageOps.autocontrast(imagem)
        return imagem.filter(ImageFilter.MedianFilter(size=3))
    except ImportError:
        msg_erro("Dependência Faltando", "A biblioteca 'Pillow' não foi encontrada. Instale-a com: pip install Pillow")
    except Exception as e:
        print_log(f"Erro ao pré-processar imagem para OCR: {e}")
    return None

def _ocr_space(caminho, api_key):
    nome = os.path.basename(caminho)
    print_log(f"Tentando OCR ({nome}) com OCR.space...")
    with open(caminho, "rb") as img_file:
        resposta = requests.post("https://api.ocr.space/parse/image", files={nome: img_file},
                                 data={"apikey": api_key, "language": "por", "detectOrientation": True}, timeout=45)
    resposta.raise_for_status()
    dados = resposta.json()
    if dados.get("IsErroredOnProcessing"):
        raise RuntimeError(f"OCR.space: {(dados.get('ErrorMessage') or ['erro desconhecido'])[0]}")
    resultados = dados.get("ParsedResults") or [{}]
    return resultados[0].get("ParsedText", "")

def _ocr_tesseract(caminho, avisar=True):
    """OCR local. Com avisar=False (quando a IA já tentou ler a imagem) não abre janelas de erro."""
    erro = msg_erro if avisar else (lambda titulo, mensagem: print_log(f"{titulo}: {mensagem}"))
    try:
        import pytesseract
    except ImportError:
        erro("Dependência Faltando", "pytesseract não está instalado. Instale com: pip install pytesseract")
        return ""
    nome = os.path.basename(caminho)
    print_log(f"Usando Tesseract para OCR de '{nome}'...")
    imagem = preprocessar_imagem_para_ocr(caminho)
    if imagem is None:
        return ""
    try:
        return pytesseract.image_to_string(imagem, lang="por")
    except pytesseract.TesseractNotFoundError:
        erro("Tesseract não instalado", "Para ler imagens sem o Tesseract, configure a API Key do Gemini (grátis) nas Configurações: "
                                        "a IA lê a imagem diretamente.\nOu instale o Tesseract e informe o caminho em Configurações "
                                        f"(atual: '{config_mgr.get_config().get('tesseract_cmd_path')}').")
    except pytesseract.TesseractError as e:
        erro("Erro Tesseract", f"Erro no Tesseract (o idioma 'por' está instalado?):\n{e}")
    return ""

def _extrair_texto_arquivo(caminho, avisar=True):
    """Lê .txt diretamente ou faz OCR (OCR.space se houver chave própria, senão Tesseract)."""
    if caminho.lower().endswith(".txt"):
        with open(caminho, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    texto = ""
    ocr_key = config_mgr.get_config().get("ocr_space_api_key", "")
    if ocr_key and ocr_key != "helloworld":  # 'helloworld' é a chave pública de demonstração
        try:
            texto = _ocr_space(caminho, ocr_key)
        except Exception as e:
            print_log(f"Falha no OCR.space: {e}. Tentando Tesseract...")
    return texto if texto.strip() else _ocr_tesseract(caminho, avisar)

def _ler_imagem_com_ia(caminho):
    """A IA lê a imagem diretamente (não precisa de OCR). Retorna (texto completo, dados da vaga)."""
    b64, mime = _imagem_para_base64(caminho)
    dados = extrair_info_vaga_com_ia(None, _placeholders_configurados(), imagem_base64=b64, mime_type=mime,
                                     solicitar_resumo=_resumir_vaga())
    return (dados.pop("_texto_completo_ia_", "") or ""), dados

def ler_arquivo_de_vaga(caminho):
    """Texto da vaga e dados extraídos de um .txt ou de uma imagem.
    Imagens: com IA configurada, a IA lê direto (o OCR fica só como reserva); sem IA, usa o OCR."""
    eh_texto = caminho.lower().endswith(".txt")
    com_ia = ia.ia_configurada()
    texto, dados_ia = "", None
    if not eh_texto and com_ia:
        print_log(f"Lendo '{os.path.basename(caminho)}' com a IA ({ia.provedor()})...")
        texto, dados_ia = _ler_imagem_com_ia(caminho)
    if not texto.strip():
        texto = _extrair_texto_arquivo(caminho, avisar=eh_texto or not com_ia)
        if texto.strip() and com_ia:
            dados_ia = extrair_info_vaga_com_ia(texto, _placeholders_configurados(), solicitar_resumo=_resumir_vaga())
    return texto, dados_ia

def processar_arquivo_ocr_gui_agora():
    """Seleciona um arquivo (imagem ou .txt) e processa em segundo plano."""
    caminho = filedialog.askopenfilename(title="Selecione imagem ou .txt",
                                         filetypes=[("Imagens e texto", "*.png *.jpg *.jpeg *.bmp *.webp *.txt"),
                                                    ("Imagens", "*.png *.jpg *.jpeg *.bmp *.webp"), ("Texto", "*.txt")])
    if not caminho:
        return
    nome = os.path.basename(caminho)

    def _worker():
        try:
            texto, dados_ia = ler_arquivo_de_vaga(caminho)
        except Exception as e:
            msg_erro("Erro Processamento", f"Erro ao processar '{nome}': {e}")
            return
        if not texto.strip():
            dica = "" if ia.ia_configurada() else ("\n\nDica: configure a API Key do Gemini (grátis) nas Configurações; "
                                                   "a IA lê imagens sem precisar do Tesseract.")
            msg_aviso("Texto Não Extraído", f"Nenhum texto extraído de '{nome}'.{dica}")
            return
        print_log(f"Texto extraído de '{nome}' ({len(texto)} caracteres).")
        na_ui(tratar_texto_extraido_com_origem, texto, f"Arquivo {nome}", dados_ia)

    print_log(f"Processando '{nome}'...")
    executar_em_thread(_worker)


# --- Diálogo de confirmação do envio ---
def _texto_compatibilidade(resultado):
    linhas = [resultado.get("resumo", "")]
    if resultado.get("pontos_fortes"):
        linhas.append("✔ Pontos fortes: " + "; ".join(resultado["pontos_fortes"]))
    if resultado.get("lacunas"):
        linhas.append("✘ Lacunas: " + "; ".join(resultado["lacunas"]))
    return "\n".join(l for l in linhas if l)

def _cor_da_nota(nota):
    if nota is None:
        return "texto_secundario"
    return "sucesso" if nota >= 70 else ("aviso" if nota >= 40 else "erro")

def dialogo_preencher_placeholders(placeholders_lista, texto_vaga_para_ia, valores_preenchidos_ia, resumo_vaga_ia,
                                   corpo_template="", emails_sugeridos=None, nome_modelo=""):
    """Diálogo para revisar destinatário, assunto, compatibilidade, placeholders e corpo antes do envio."""
    dialogo = tema.criar_dialogo(_ref("root"), "Revisar e Enviar Candidatura", 780, 760)
    dialogo.grid_columnconfigure(0, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)
    resultado = {"cancelado": True, "valores": {}, "assunto": "", "corpo": corpo_template, "email": "",
                 "compatibilidade": None, "modelo_log": nome_modelo}
    estado = {"nota": None, "modelo_log": nome_modelo}
    entries_ph_vars = {}
    cfg = config_mgr.get_config()
    # O tipo da vaga define a régua da nota, o tom da carta e o currículo (se você configurou um para o tipo)
    categoria = categorias.classificar(valores_preenchidos_ia.get("nome_vaga", ""), texto_vaga_para_ia)
    caminho_cv = categorias.curriculo(categoria, cfg, profile_mgr.get_active_profile_data("curriculo_path"))
    resultado["categoria"] = categoria

    conteudo = ctk.CTkScrollableFrame(dialogo, corner_radius=0, fg_color="transparent")
    conteudo.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 0))
    conteudo.grid_columnconfigure(1, weight=1)
    linha = 0

    def rotulo(texto):
        ctk.CTkLabel(conteudo, text=texto, font=tema.fonte(13, True), anchor="w").grid(row=linha, column=0, sticky="w", padx=10, pady=6)

    emails_sugeridos = emails_sugeridos or []
    rotulo("Destinatário")
    email_var = StringVar(dialogo, value=emails_sugeridos[0] if emails_sugeridos else "")
    ctk.CTkComboBox(conteudo, variable=email_var, values=emails_sugeridos or [""]).grid(row=linha, column=1, sticky="ew", padx=10, pady=6)
    linha += 1

    nome_vaga = valores_preenchidos_ia.get("nome_vaga", "")
    rotulo("Assunto")
    # O assunto exigido pelo anúncio vem primeiro: muitos recrutadores filtram os e-mails por ele
    assunto_pedido = preencher_assunto_pedido(extrair_assunto_pedido(texto_vaga_para_ia) or valores_preenchidos_ia.get("assunto_vaga"),
                                              "{seu_nome_completo}", nome_vaga)  # 'Vaga Recepção + seu nome': o nome entra na hora do envio
    assunto_var = StringVar(dialogo, value=assunto_pedido
                            or (f"Candidatura para a vaga de {nome_vaga} - {{seu_nome_completo}}" if nome_vaga else "Candidatura - {seu_nome_completo}"))
    ctk.CTkEntry(conteudo, textvariable=assunto_var).grid(row=linha, column=1, sticky="ew", padx=10, pady=6)
    linha += 1

    # Anúncio que pede dinheiro, senha ou promete ganho fácil: aviso bem visível antes de qualquer coisa
    sinais_golpe = filtro_golpe.sinais_de_golpe(texto_vaga_para_ia) if cfg.get("filtro_golpe_ativo", True) else []
    if sinais_golpe:
        ctk.CTkLabel(conteudo, text="⚠ " + filtro_golpe.descrever(sinais_golpe), text_color=tema.cor_par("erro"), anchor="w",
                     justify="left", wraplength=680, font=tema.fonte(13, True)).grid(row=linha, column=0, columnspan=2,
                                                                                      sticky="ew", padx=10, pady=(4, 2))
        linha += 1

    # Cartão de compatibilidade currículo × vaga
    card = ctk.CTkFrame(conteudo, corner_radius=10, border_width=1, border_color=tema.cor_par("borda"))
    card.grid(row=linha, column=0, columnspan=2, sticky="ew", padx=10, pady=8)
    card.grid_columnconfigure(1, weight=1)
    titulo_card = "Compatibilidade com seu currículo" + (f" (vaga de {categoria})" if categoria else "")
    ctk.CTkLabel(card, text=titulo_card, font=tema.fonte(13, True)).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))
    badge_nota = tema.criar_badge(card, "…", "texto_secundario")
    badge_nota.grid(row=0, column=1, sticky="w", padx=6, pady=(10, 4))
    texto_compat = ctk.CTkLabel(card, text="", justify="left", anchor="w", wraplength=680)
    texto_compat.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))
    linha += 1

    def mostrar_compatibilidade(res):
        try:
            if res.get("erro"):
                badge_nota.configure(text="  —  ", fg_color=tema.cor_par("texto_secundario"))
                texto_compat.configure(text=res["erro"])
                return
            nota = res.get("nota")
            estado["nota"] = nota
            origem = "IA" if res.get("fonte") == "ia" else "estimativa local"
            badge_nota.configure(text=f"  {nota}/100 ({origem})  " if nota is not None else "  —  ", fg_color=tema.cor_par(_cor_da_nota(nota)))
            texto_compat.configure(text=_texto_compatibilidade(res))
        except TclError:
            pass  # Diálogo fechado antes do resultado

    if not cfg.get("calcular_compatibilidade", True):
        mostrar_compatibilidade({"erro": "Cálculo de compatibilidade desativado nas Configurações."})
    elif not (texto_vaga_para_ia or "").strip():
        mostrar_compatibilidade({"erro": "Sem o texto da vaga não é possível calcular a compatibilidade."})
    else:
        texto_compat.configure(text="Calculando a compatibilidade do seu currículo com a vaga...")
        def _calcular():
            try:
                texto_cv = curriculo_ia.obter_texto_curriculo(caminho_cv)
                res = curriculo_ia.calcular_compatibilidade(texto_cv, texto_vaga_para_ia,
                                                            termos_ignorados=[valores_preenchidos_ia.get("nome_empresa", "")],
                                                            categoria=categoria)
            except FileNotFoundError as e:
                res = {"erro": f"{e}. Confira o currículo do perfil ativo."}
            except Exception as e:
                res = {"erro": f"Não foi possível calcular a compatibilidade: {e}"}
            na_ui(mostrar_compatibilidade, res)
        executar_em_thread(_calcular)

    if resumo_vaga_ia:
        rotulo("Resumo da vaga (IA)")
        ctk.CTkLabel(conteudo, text=resumo_vaga_ia, justify="left", anchor="w", wraplength=560).grid(row=linha, column=1, sticky="ew", padx=10, pady=6)
        linha += 1

    if placeholders_lista:
        ctk.CTkLabel(conteudo, text="Campos do modelo (editáveis)", font=tema.fonte(13, True), anchor="w").grid(
            row=linha, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 2))
        linha += 1
        for ph in placeholders_lista:
            ctk.CTkLabel(conteudo, text=ph.replace("_", " ").capitalize(), anchor="w").grid(row=linha, column=0, sticky="w", padx=(22, 10), pady=3)
            var = StringVar(dialogo, value=valores_preenchidos_ia.get(ph, ""))
            ctk.CTkEntry(conteudo, textvariable=var).grid(row=linha, column=1, sticky="ew", padx=10, pady=3)
            entries_ph_vars[ph] = var
            linha += 1

    cabecalho_corpo = ctk.CTkFrame(conteudo, fg_color="transparent")
    cabecalho_corpo.grid(row=linha, column=0, columnspan=2, sticky="ew", padx=10, pady=(12, 4))
    ctk.CTkLabel(cabecalho_corpo, text="Corpo do e-mail (editável)", font=tema.fonte(13, True)).pack(side="left")
    btn_carta = ctk.CTkButton(cabecalho_corpo, text="📝 Carta sob medida (IA)", width=190)
    btn_carta.pack(side="right")
    btn_melhorar = ctk.CTkButton(cabecalho_corpo, text="💡 Melhorar com IA", width=150, fg_color="transparent",
                                 border_width=1, text_color=tema.cor_par("texto"))
    btn_melhorar.pack(side="right", padx=8)
    linha += 1
    corpo_text = ctk.CTkTextbox(conteudo, height=260, wrap="word")
    corpo_text.insert("1.0", corpo_template)
    corpo_text.grid(row=linha, column=0, columnspan=2, sticky="nsew", padx=10, pady=(0, 10))

    def _valores_atuais():
        return {ph: v.get().strip() for ph, v in entries_ph_vars.items()}

    def pedir_sugestao():
        corpo_atual = corpo_text.get("1.0", END).strip()
        valores = _valores_atuais()
        btn_melhorar.configure(state="disabled", text="IA pensando...")

        def _worker():
            sugestao = sugerir_melhoria_email_com_ia(corpo_atual, texto_vaga_para_ia, valores)
            def _aplicar():
                try:
                    btn_melhorar.configure(state="normal", text="💡 Melhorar com IA")
                    if sugestao:
                        corpo_text.delete("1.0", END)
                        corpo_text.insert("1.0", sugestao)
                except TclError:
                    pass
            na_ui(_aplicar)
        executar_em_thread(_worker)

    def gerar_carta():
        if not ia.ia_configurada():
            messagebox.showinfo("Carta sob medida", f"Configure a API Key do {ia.provedor()} para gerar cartas personalizadas.", parent=dialogo)
            return
        dados_vaga = {**valores_preenchidos_ia, **_valores_atuais()}
        nome = profile_mgr.get_active_profile_data("seu_nome_completo")
        btn_carta.configure(state="disabled", text="Escrevendo a carta...")

        def _worker():
            carta, erro = None, None
            try:
                texto_cv = curriculo_ia.obter_texto_curriculo(caminho_cv)
                carta = curriculo_ia.gerar_carta_sob_medida(texto_cv, texto_vaga_para_ia, dados_vaga, nome, categoria=categoria)
            except (FileNotFoundError, ia.IAErro) as e:
                erro = str(e)
            def _aplicar():
                try:
                    btn_carta.configure(state="normal", text="📝 Carta sob medida (IA)")
                    if carta and carta["corpo"]:
                        corpo_text.delete("1.0", END)
                        corpo_text.insert("1.0", carta["corpo"])
                        if carta["assunto"]:
                            assunto_var.set(carta["assunto"])
                        estado["modelo_log"] = "Carta sob medida (IA)"
                        print_log("Carta sob medida gerada pela IA. Revise antes de enviar.")
                    else:
                        messagebox.showerror("Carta sob medida", f"Não foi possível gerar a carta:\n{erro}", parent=dialogo)
                except TclError:
                    pass
            na_ui(_aplicar)
        executar_em_thread(_worker)

    btn_melhorar.configure(command=pedir_sugestao)
    btn_carta.configure(command=gerar_carta)

    def on_ok():
        email = email_var.get().strip().lower()
        if not re.fullmatch(REGEX_EMAIL, email):
            messagebox.showerror("Destinatário", "Informe um e-mail de destino válido.", parent=dialogo)
            return
        if sinais_golpe and not messagebox.askyesno("Anúncio suspeito", filtro_golpe.descrever(sinais_golpe) +
                                                    "\n\nEnviar o currículo mesmo assim?", parent=dialogo):
            return
        nota, minimo = estado["nota"], cfg.get("nota_minima_compatibilidade", 40)
        if nota is not None and nota < minimo and not messagebox.askyesno(
                "Compatibilidade baixa", f"A compatibilidade estimada é {nota}/100 (abaixo de {minimo}).\n\nEnviar mesmo assim?", parent=dialogo):
            return
        resultado.update(cancelado=False, email=email, assunto=assunto_var.get().strip(), corpo=corpo_text.get("1.0", END).strip(),
                         valores=_valores_atuais(), compatibilidade=nota, modelo_log=estado["modelo_log"])
        dialogo.destroy()

    barra = ctk.CTkFrame(dialogo, corner_radius=0, fg_color="transparent")
    barra.grid(row=1, column=0, sticky="ew", padx=16, pady=12)
    ctk.CTkButton(barra, text="✅ Enviar e-mail agora", width=200, height=38, command=on_ok).pack(side="right")
    ctk.CTkButton(barra, text="Cancelar", width=110, height=38, fg_color="transparent", border_width=1,
                  text_color=tema.cor_par("texto"), command=dialogo.destroy).pack(side="right", padx=8)
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    tema.exibir_modal(dialogo)
    return resultado


# --- Fluxo principal após extrair o texto da vaga (deve rodar na thread da GUI) ---
def _enviar_curriculo_pelo_whatsapp(telefone, dados, texto_vaga, origem):
    """Mensagem + currículo (PDF) pelo WhatsApp Web, depois de mostrar o que vai ser enviado."""
    import modules.whatsapp_gui as whatsapp_gui  # Import local para evitar importação circular
    whatsapp_gui.confirmar_envio_pelo_whatsapp(telefone, dados.get("nome_vaga"), dados.get("nome_empresa"), texto_vaga, origem)

def tratar_texto_extraido_com_origem(texto_extraido, origem="desconhecida", dados_ia_preenchidos=None):
    """Aplica os filtros, encontra contatos e conduz o envio do currículo."""
    print_log(f"--- Texto extraído ({origem}) ---\n{texto_extraido[:1500]}\n---------------------------------")
    eh_analise_img = origem.startswith(ORIGEM_IMAGEM_IA)
    eh_whatsapp = origem == "WhatsApp"

    if not verifica_palavras_chave(texto_extraido, mostrar_aviso=not eh_whatsapp):
        if eh_analise_img:
            _ref("btn_enviar_email_analise_img").configure(state="disabled")
            _ref("btn_abrir_whatsapp_analise_img").configure(state="disabled")
        return

    dados = dict(dados_ia_preenchidos or {})
    emails = [e for e in extrair_emails(texto_extraido) if not email_mgr.esta_bloqueado(e)]
    email_ia = (dados.get("email_contato") or "").strip().lower()
    if re.fullmatch(REGEX_EMAIL, email_ia) and email_ia not in emails and not email_mgr.esta_bloqueado(email_ia):
        emails.append(email_ia)
    telefone = extrair_telefone(texto_extraido) or normalizar_telefone(dados.get("telefone_contato"))

    def iniciar_envio_processo():
        modelo = email_mgr.escolher_modelo_email_dialogo()
        if modelo is None:
            return
        corpo_template = email_mgr.get_email_models().get(modelo, "")
        res = dialogo_preencher_placeholders(encontrar_placeholders(corpo_template), texto_extraido, dados,
                                             dados.get("_resumo_vaga_ia_"), corpo_template, emails, modelo)
        if res["cancelado"]:
            print_log("Envio cancelado pelo usuário.")
            return
        corpo_final = email_mgr.formatar_corpo_email_com_placeholders(res["corpo"], res["valores"])
        assunto_final = email_mgr.formatar_corpo_email_com_placeholders(res["assunto"], res["valores"])
        faltando = email_mgr.placeholders_restantes(corpo_final + " " + assunto_final)
        if faltando and not messagebox.askyesno("Placeholders sem valor", f"O e-mail ainda contém: {', '.join('{' + p + '}' for p in faltando)}\n\nEnviar mesmo assim?"):
            return
        info_vaga = {"empresa": res["valores"].get("nome_empresa") or dados.get("nome_empresa", ""),
                     "vaga": res["valores"].get("nome_vaga") or dados.get("nome_vaga", ""),
                     "origem": origem, "texto_vaga": texto_extraido, "compatibilidade": res.get("compatibilidade"),
                     "categoria": res.get("categoria", "")}
        email_mgr.enviar_curriculo_agora(res["email"], assunto_final, corpo_final, res.get("modelo_log") or modelo, info_vaga=info_vaga)

    if eh_analise_img:
        # Na análise de imagem o usuário decide pelos botões (o e-mail pode ser digitado no diálogo)
        _ref("btn_enviar_email_analise_img").configure(state="normal", command=iniciar_envio_processo)
        _ref("btn_abrir_whatsapp_analise_img").configure(
            state="normal" if telefone else "disabled",
            command=lambda: _enviar_curriculo_pelo_whatsapp(telefone, dados, texto_extraido, origem))
        if not emails:
            print_log("Nenhum e-mail encontrado na imagem. Você pode digitá-lo no diálogo de envio.")
        return

    if emails:
        print_log(f"E-mail(s) para envio ({origem}): {', '.join(emails)}")
        iniciar_envio_processo()
    elif not eh_whatsapp:
        messagebox.showwarning("Nenhum E-mail", f"Nenhum e-mail válido encontrado ({origem}).")

    if telefone and not eh_whatsapp:
        print_log(f"Telefone para contato ({origem}): {telefone}")
        _enviar_curriculo_pelo_whatsapp(telefone, dados, texto_extraido, origem)  # Pergunta antes de enviar


# --- Aba "Imagem (IA)" ---
def _definir_estado_botoes_analise(estado):
    for nome in ("btn_copiar_texto_analise_img", "btn_enviar_email_analise_img", "btn_abrir_whatsapp_analise_img"):
        if _ref(nome):
            _ref(nome).configure(state=estado)

EXTENSOES_IMAGEM = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".webp")

def _ia_pronta_para_imagens():
    if ia.ia_configurada():
        return True
    nome = ia.provedor()
    messagebox.showwarning(f"API Key {nome}", f"Configure a API Key do {nome} (variável {ia.VARIAVEL_DA_CHAVE[nome]} ou "
                                              "Configurações) para usar a análise por IA.")
    return False

def analisar_imagem_vaga_gui():
    """Seleciona a imagem (na thread da GUI) e envia para a IA em segundo plano."""
    if not _ia_pronta_para_imagens():
        return
    caminho = filedialog.askopenfilename(title="Selecione Imagem de Vaga para Análise IA",
                                         filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.tiff *.webp")])
    if caminho:
        _iniciar_analise_imagem(os.path.basename(caminho), lambda: _imagem_para_base64(caminho))

def ler_area_de_transferencia(com_texto=True):
    """O que foi copiado: ('imagem', PIL.Image) para uma imagem (Ctrl+C numa imagem do WhatsApp ou um arquivo de
    imagem copiado no Explorer), ('texto', str) para texto, ou (None, None)."""
    try:
        from PIL import Image, ImageGrab
        conteudo = ImageGrab.grabclipboard()
        if isinstance(conteudo, Image.Image):
            return "imagem", conteudo
        for caminho in conteudo if isinstance(conteudo, list) else []:
            if os.path.splitext(str(caminho))[1].lower() in EXTENSOES_IMAGEM:
                with Image.open(caminho) as imagem:
                    return "imagem", imagem.copy()
    except Exception as e:
        print_log(f"Não foi possível ler a imagem copiada: {e}")
    if not com_texto:
        return None, None
    try:
        texto = _ref("root").clipboard_get()
    except Exception:  # Área de transferência vazia ou com algo que não é texto
        texto = ""
    return ("texto", texto) if texto and texto.strip() else (None, None)

def _ocupado(nome_botao):
    """O botão fica desativado enquanto a IA trabalha: não começa outra análise por cima."""
    botao = _ref(nome_botao)
    return bool(botao) and str(botao.cget("state")) == "disabled"

def colar_vaga_gui(so_imagem=False):
    """Ctrl+V na página 'Analisar vaga': a imagem copiada (ex.: do WhatsApp, sem precisar salvar o arquivo) vai para a
    análise por IA e um texto copiado vai para a aba 'Texto colado' e é processado. Com so_imagem=True (o foco está num
    campo de texto, que já cola o texto sozinho) só a imagem é tratada. Retorna True se tratou o que foi colado."""
    tipo, conteudo = ler_area_de_transferencia(com_texto=not so_imagem)
    abas = _ref("abas_vaga")
    if tipo == "imagem":
        if abas:
            abas.set("Imagem (IA)")
        if _ocupado("btn_processar_analise_img"):
            print_log("Ainda analisando a imagem anterior. Aguarde terminar para colar outra.")
        elif _ia_pronta_para_imagens():
            largura, altura = conteudo.size
            print_log(f"Imagem colada da área de transferência ({largura}x{altura}).")
            _iniciar_analise_imagem(f"imagem colada ({largura}x{altura})", lambda: _imagem_pil_para_base64(conteudo))
        return True
    if so_imagem:
        return False
    if tipo == "texto":
        if abas:
            abas.set("Texto colado")
        if _ocupado("btn_processar_texto"):
            print_log("Ainda analisando o texto anterior. Aguarde terminar para colar outro.")
            return True
        caixa = _ref("text_area_colar")
        caixa.delete("1.0", END)
        caixa.insert("1.0", conteudo)
        processar_texto_colado_gui()
    else:
        messagebox.showinfo("Colar vaga", "Não há imagem nem texto copiado.\n\nNo WhatsApp, clique com o botão direito na "
                                          "imagem e escolha 'Copiar' (ou abra a imagem e aperte Ctrl+C). Depois volte aqui e aperte Ctrl+V.")
    return True

def _ativar_entrada_de_imagem(ativa):
    for nome in ("btn_processar_analise_img", "btn_colar_analise_img"):
        if _ref(nome):
            _ref(nome).configure(state="normal" if ativa else "disabled")

def _iniciar_analise_imagem(nome, obter_base64):
    """Prepara a tela e manda a imagem para a IA em segundo plano. obter_base64() -> (base64, mime)."""
    _ref("label_status_analise_img").configure(text=f"Analisando '{nome}' com IA... Aguarde.")
    _ativar_entrada_de_imagem(False)
    texto = _ref("text_area_analise_img")
    texto.configure(state="normal")
    texto.delete("1.0", END)
    texto.configure(state="disabled")
    _definir_estado_botoes_analise("disabled")

    def _worker():
        try:
            b64, mime = obter_base64()
            dados = extrair_info_vaga_com_ia(None, _placeholders_configurados(), imagem_base64=b64,
                                             mime_type=mime, solicitar_resumo=_resumir_vaga())
            na_ui(_exibir_resultado_analise, nome, dados)
        except Exception as e:
            print_log(f"Erro ao analisar imagem com IA: {e}")
            na_ui(_exibir_resultado_analise, nome, None, str(e))

    executar_em_thread(_worker)

def _exibir_resultado_analise(nome, dados, erro=None):
    _ativar_entrada_de_imagem(True)
    texto_widget = _ref("text_area_analise_img")
    if erro or dados is None:
        _ref("label_status_analise_img").configure(text="Erro na análise.")
        messagebox.showerror("Erro Análise Imagem", f"Ocorreu um erro: {erro}")
        return

    texto_completo = dados.pop("_texto_completo_ia_", "")
    resumo = dados.pop("_resumo_vaga_ia_", "")
    if not texto_completo and not any(dados.values()):
        _ref("label_status_analise_img").configure(text="A IA não conseguiu extrair informações da imagem.")
        return

    texto_widget.configure(state="normal")
    texto_widget.tag_config("titulo", foreground=tema.cor("selecao"))
    if resumo:
        texto_widget.insert(END, "RESUMO DA VAGA (IA)\n", "titulo")
        texto_widget.insert(END, resumo + "\n\n")
    texto_widget.insert(END, "TEXTO COMPLETO EXTRAÍDO\n", "titulo")
    texto_widget.insert(END, (texto_completo or "(não retornado)") + "\n\n")
    texto_widget.insert(END, "DADOS ESTRUTURADOS\n", "titulo")
    texto_widget.insert(END, json.dumps(dados, indent=2, ensure_ascii=False) + "\n")
    texto_widget.configure(state="disabled")
    _ref("label_status_analise_img").configure(text=f"Análise de '{nome}' concluída.")
    _ref("btn_copiar_texto_analise_img").configure(state="normal")

    dados["_resumo_vaga_ia_"] = resumo
    tratar_texto_extraido_com_origem(texto_completo, origem=ORIGEM_IMAGEM_IA, dados_ia_preenchidos=dados)

def copiar_texto_analise_imagem():
    """Copia o texto da área de análise de imagem para a área de transferência."""
    texto = _ref("text_area_analise_img").get("1.0", END).strip()
    if not texto:
        messagebox.showwarning("Vazio", "Não há texto para copiar.")
        return
    _ref("root").clipboard_clear()
    _ref("root").clipboard_append(texto)
    print_log("Texto da análise de imagem copiado.")
    messagebox.showinfo("Copiado", "Conteúdo copiado!")


# --- Aba "Texto" ---
def transcrever_audio_vaga_gui():
    """Escolha um áudio de vaga (.ogg, .opus, .mp3, .m4a, .wav): a IA transcreve, e o texto vai para a aba 'Texto colado' para você conferir
    e processar como qualquer vaga colada (com a revisão antes do envio)."""
    import modules.audio_vaga as audio_vaga  # Import local: só a transcrição usa
    tipos = " ".join(f"*{extensao}" for extensao in audio_vaga.TIPOS)
    caminho = filedialog.askopenfilename(title="Áudio da vaga", filetypes=[("Áudio", tipos), ("Todos os arquivos", "*.*")])
    if not caminho:
        return
    if not ia.ia_configurada():
        messagebox.showwarning("Sem IA", "A transcrição usa o Gemini: preencha a chave em Configurações > IA.")
        return
    status = _ref("label_status_analise_img")

    def _worker():
        try:
            texto = audio_vaga.texto_para_vaga(audio_vaga.transcrever_arquivo(caminho))
        except (audio_vaga.AudioRecusado, ia.IAErro) as e:
            na_ui(messagebox.showwarning, "Áudio não transcrito", str(e).splitlines()[0][:300])
            return
        na_ui(_mostrar_transcricao, texto)
    if status:
        status.configure(text="Transcrevendo o áudio com a IA...")
    executar_em_thread(_worker)

def _mostrar_transcricao(texto):
    caixa, abas, status = _ref("text_area_colar"), _ref("abas_vaga"), _ref("label_status_analise_img")
    if status:
        status.configure(text="Áudio transcrito: confira o texto na aba 'Texto colado'.")
    if caixa is None:
        return
    caixa.delete("1.0", END)
    caixa.insert("1.0", texto)
    if abas is not None:
        abas.set("Texto colado")
    tema.mostrar_toast(_ref("root"), "🎤 Áudio transcrito", "Confira e-mail e telefone no texto e clique em 'Processar texto colado'.", tipo="sucesso")

def processar_texto_colado_gui():
    """Processa o texto colado, usando IA (em segundo plano) se configurada. Com várias vagas no texto, oferece ler todas e
    mandar para cada uma de uma vez."""
    texto = _ref("text_area_colar").get("1.0", END).strip()
    if not texto:
        messagebox.showwarning("Texto Vazio", "Cole algum texto.")
        return
    quantas = max(len(vagas_whatsapp.trechos_colados(texto)), len(set(extrair_emails(texto))))
    if quantas > 1 and messagebox.askyesno("Várias vagas", f"O texto tem cerca de {quantas} vagas.\n\nLer todas e mostrar a lista para enviar para "
                                                           "cada uma de uma vez?\n\n(Não = só uma vaga, como antes.)"):
        lote_gui.abrir(_ref("root"), texto)
        return
    if not ia.ia_configurada():
        tratar_texto_extraido_com_origem(texto, origem="Texto Colado")
        return

    botao = _ref("btn_processar_texto")
    texto_botao = botao.cget("text") if botao else ""
    if botao:
        botao.configure(state="disabled", text="Analisando com IA...")

    def _worker():
        dados = extrair_info_vaga_com_ia(texto, _placeholders_configurados(), solicitar_resumo=_resumir_vaga())
        def _continuar():
            if botao:
                botao.configure(state="normal", text=texto_botao)
            tratar_texto_extraido_com_origem(texto, origem="Texto Colado", dados_ia_preenchidos=dados)
        na_ui(_continuar)
    executar_em_thread(_worker)


# --- Página "Envio Manual": sugestão da IA ---
def pedir_sugestao_ia_manual_gui():
    """Pede à IA uma versão melhorada do e-mail digitado na página de envio manual."""
    caixa = _ref("text_mensagem_manual")
    corpo_atual = caixa.get("1.0", END).strip()
    if not corpo_atual:
        messagebox.showwarning("Texto Vazio", "Digite um texto no corpo do e-mail antes de pedir sugestões da IA.")
        return
    if not ia.ia_configurada():
        messagebox.showinfo(f"API Key {ia.provedor()}", f"API Key do {ia.provedor()} não configurada. Verifique as Configurações.")
        return

    botao = _ref("btn_sugerir_ia_manual")
    texto_botao = botao.cget("text")
    botao.configure(state="disabled", text="IA pensando...")

    def _worker():
        sugestao = sugerir_melhoria_email_com_ia(corpo_atual, None, {})
        def _aplicar():
            botao.configure(state="normal", text=texto_botao)
            if not sugestao or sugestao.strip() == corpo_atual:
                messagebox.showinfo("Sugestão da IA", "A IA não sugeriu alterações.")
                return
            if messagebox.askyesno("Sugestão da IA", f"Sugestão da IA:\n\n{sugestao[:1500]}\n\nDeseja aplicar?"):
                caixa.delete("1.0", END)
                caixa.insert("1.0", sugestao)
                print_log("Sugestão da IA aplicada no envio manual.")
        na_ui(_aplicar)
    executar_em_thread(_worker)
