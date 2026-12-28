"""Janela "Planejador de certificação": à esquerda as certificações, cada uma com o seu progresso; à direita a escolhida, com para quem serve, a data da
prova e as horas por semana, o plano da semana, os tópicos com caixinhas, o plano completo e os botões de copiar o plano e a linha do currículo.
A lógica está em plano_certificacao. O app não acessa a internet; o que fica guardado (data, horas, tópicos marcados) vai só para o banco deste computador."""
import textwrap

import customtkinter as ctk

from .utils import print_log
import modules.plano_certificacao as pc
import modules.ui_tema as tema

LARGURA_DO_TEXTO = 600  # Da coluna da direita da janela de 940 (menos a lista, as margens e a barra de rolagem)
LARGURA_DO_BOTAO = 28  # Letras por linha nos botões da lista (o botão não quebra a linha sozinho)


def _escrever(caixa, texto):
    """Troca o texto de uma caixa que a pessoa só lê (dá para selecionar e copiar, mas não para digitar)."""
    caixa.configure(state="normal")
    caixa.delete("1.0", "end")
    caixa.insert("1.0", texto)
    caixa.configure(state="disabled")


def _texto(pai, tamanho=13, negrito=False):
    rotulo = ctk.CTkLabel(pai, text="", font=tema.fonte(tamanho, negrito), anchor="w", justify="left", wraplength=LARGURA_DO_TEXTO)
    rotulo.pack(fill="x")
    return rotulo


def _dizer(rotulo, texto, cor="texto"):
    rotulo.configure(text=texto, text_color=tema.cor_par(cor))


def _sobre(cert):
    primeira, ultima = cert.horas
    return (f"Para quem serve: {cert.para_quem}\n\nHoras de estudo, para quem começa do zero: de {primeira} a {ultima} h (varia muito de pessoa para pessoa).\n\n"
            f"O que fazer antes e depois: {cert.ordem}\n\nComo estudar sem gastar: {cert.gratis}")


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🎖 Planejador de certificação", 940, 700)
    dialogo.grid_columnconfigure(1, weight=1)
    dialogo.grid_rowconfigure(0, weight=1)
    esquerda = ctk.CTkScrollableFrame(dialogo, width=240)
    esquerda.grid(row=0, column=0, sticky="ns", padx=(12, 4), pady=(10, 4))
    direita = ctk.CTkScrollableFrame(dialogo, fg_color="transparent")
    direita.grid(row=0, column=1, sticky="nsew", padx=(4, 12), pady=(10, 4))
    atual = {"cert": None}  # A certificação que está na tela
    botoes, caixas = {}, {}  # certificação -> botão da lista; tópico -> caixinha

    def texto_do_botao(cert_id):
        cert = pc.certificacao(cert_id)
        return textwrap.fill(cert.nome, LARGURA_DO_BOTAO) + "\n" + textwrap.fill(pc.resumo(cert_id), LARGURA_DO_BOTAO)

    tema.titulo_secao(esquerda, "Certificações").pack(fill="x", pady=(0, 4))
    for cert in pc.CATALOGO:
        botoes[cert.id] = ctk.CTkButton(esquerda, text=texto_do_botao(cert.id), anchor="w", height=62, border_width=1, fg_color="transparent",
                                        text_color=tema.cor_par("texto"), border_color=tema.cor_par("borda"), hover_color=tema.cor_par("cabecalho"),
                                        command=lambda c=cert.id: escolher(c))
        botoes[cert.id].pack(fill="x", pady=3)

    titulo = _texto(direita, 20, True)
    situacao = _texto(direita, 13, True)
    sobre = _texto(direita, 12)
    aviso_versao = tema.texto_ajuda(direita, "", LARGURA_DO_TEXTO)
    aviso_versao.pack(fill="x", pady=(4, 0))
    tema.titulo_secao(direita, "Data e horas").pack(fill="x", pady=(14, 2))
    linha = ctk.CTkFrame(direita, fg_color="transparent")
    linha.pack(fill="x")
    rotulo_data = ctk.CTkLabel(linha, text="Data da prova:")
    rotulo_data.pack(side="left")
    campo_data = ctk.CTkEntry(linha, width=110, placeholder_text="dd/mm/aaaa")
    campo_data.pack(side="left", padx=(6, 14))
    ctk.CTkLabel(linha, text="Horas por semana:").pack(side="left")
    campo_horas = ctk.CTkEntry(linha, width=60, placeholder_text="1 a 40")
    campo_horas.pack(side="left", padx=(6, 14))
    botao_montar = ctk.CTkButton(linha, text="📅 Montar plano", width=130, command=lambda: montar())
    botao_montar.pack(side="left")
    mensagem = _texto(direita, 13)
    mensagem.pack_configure(pady=(6, 0))
    tema.titulo_secao(direita, "Esta semana").pack(fill="x", pady=(14, 2))
    semana = _texto(direita, 13)
    ritmo = _texto(direita, 13, True)
    ritmo.pack_configure(pady=(4, 0))
    tema.titulo_secao(direita, "Tópicos: marque o que você já estudou").pack(fill="x", pady=(14, 2))
    topicos = ctk.CTkFrame(direita, fg_color="transparent")
    topicos.pack(fill="x")
    caixa_passei = ctk.CTkCheckBox(direita, text="🎉 Já passei (guarda o dia de hoje)", font=tema.fonte(13, True), command=lambda: passei_clicou())
    caixa_passei.pack(anchor="w", pady=(10, 0))
    tema.titulo_secao(direita, "O plano completo").pack(fill="x", pady=(14, 2))
    plano_completo = ctk.CTkTextbox(direita, height=170, wrap="word")
    plano_completo.pack(fill="x")
    plano_completo.configure(state="disabled")
    barra = ctk.CTkFrame(direita, fg_color="transparent")
    barra.pack(fill="x", pady=(8, 0))
    botao_copiar_plano = ctk.CTkButton(barra, text="📋 Copiar o plano", width=150, command=lambda: copiar_plano())
    botao_copiar_plano.pack(side="left")
    botao_copiar_curriculo = ctk.CTkButton(barra, text="📋 Copiar «como contar no currículo»", width=250, command=lambda: copiar_curriculo())
    botao_copiar_curriculo.pack(side="left", padx=8)
    status = _texto(direita, 12)
    status.pack_configure(pady=(4, 0))
    tema.texto_ajuda(direita, pc.DICA_CURRICULO, LARGURA_DO_TEXTO).pack(fill="x", pady=(2, 8))

    def atualizar():
        cert_id = atual["cert"]
        v = pc.visao(cert_id)
        for outro, botao in botoes.items():
            botao.configure(text=texto_do_botao(outro), fg_color=tema.cor_par("nav_ativo") if outro == cert_id else "transparent")
        _dizer(situacao, pc.resumo(cert_id), "texto_secundario")
        _dizer(semana, "")
        _dizer(ritmo, "")
        if v.estado.passei:
            _dizer(mensagem, f"🎉 Parabéns! Você marcou que passou em {v.estado.passei:%d/%m/%Y}. A linha do currículo já está pronta para copiar: confira a data.", "sucesso")
            _dizer(semana, "O plano foi encerrado. Desmarque «Já passei» para vê-lo de novo.", "texto_secundario")
        elif v.prova_passou:
            _dizer(mensagem, f"A data guardada ({v.estado.prova:%d/%m/%Y}) já passou. Se você fez a prova e passou, marque «Já passei»; se não, escreva "
                             "uma data nova e clique em Montar plano.", "aviso")
        elif v.plano is None:
            _dizer(mensagem, "Escreva a data e as horas por semana e clique em Montar plano: o app mostra se o tempo cabe e o que estudar em cada semana.",
                   "texto_secundario")
        else:
            _dizer(mensagem, v.plano.aviso, "sucesso" if v.plano.situacao == pc.FOLGA else "aviso")
            _dizer(semana, pc.texto_da_semana(v.plano))
            _dizer(ritmo, v.ritmo.texto, "aviso" if v.ritmo.atraso else "sucesso")
        _escrever(plano_completo, pc.texto_do_plano(v.plano) if v.plano else "")

    def escolher(cert_id):
        """Mostra a certificação: os campos com o que está guardado, as caixinhas dos tópicos e o plano."""
        cert, guardado = pc.certificacao(cert_id), pc.estado(cert_id)
        atual["cert"] = cert_id
        _dizer(titulo, cert.nome)
        _dizer(sobre, _sobre(cert))
        aviso_versao.configure(text=pc.aviso_de(cert))
        rotulo_data.configure(text="Data da prova:" if cert.tem_prova else "Terminar o curso até:")
        campo_data.delete(0, "end")
        campo_horas.delete(0, "end")
        if guardado.prova:
            campo_data.insert(0, f"{guardado.prova:%d/%m/%Y}")
        if guardado.horas:
            campo_horas.insert(0, str(guardado.horas))
        for caixa in topicos.winfo_children():
            caixa.destroy()
        caixas.clear()
        for t in cert.topicos:
            caixas[t.id] = ctk.CTkCheckBox(topicos, text=t.titulo, font=tema.fonte(13), command=lambda i=t.id: clicou(i))
            caixas[t.id].pack(anchor="w", pady=2)
            if t.id in guardado.feitos:
                caixas[t.id].select()
        (caixa_passei.select if guardado.passei else caixa_passei.deselect)()
        _dizer(status, "")
        atualizar()
        return cert

    def montar():
        """Guarda a data e as horas e mostra o plano. Devolve o plano, ou None se a data ou as horas não servem (a tela explica)."""
        try:
            pc.salvar_plano(atual["cert"], campo_data.get(), campo_horas.get())
        except pc.ErroPlano as erro:
            _dizer(mensagem, f"✘ {erro}", "erro")
            return None
        except Exception as erro:  # Banco travado: nada foi guardado, e a tela diz isso em vez de mostrar um plano que não existe
            print_log(f"Planejador de certificação: não guardei a data de {atual['cert']} ({erro}).")
            _dizer(mensagem, "Não consegui guardar a data agora. Tente de novo em alguns segundos.", "erro")
            return None
        atualizar()
        return pc.visao(atual["cert"]).plano

    def clicou(topico_id):
        caixa = caixas[topico_id]
        marcado = bool(caixa.get())
        try:
            pc.marcar_topico(atual["cert"], topico_id, marcado)
        except Exception as erro:  # A tela volta ao que está guardado, para não mostrar uma marca que não foi salva
            print_log(f"Planejador de certificação: não guardei a marca de {topico_id} ({erro}).")
            (caixa.deselect if marcado else caixa.select)()
            _dizer(status, "Não consegui guardar a marca agora. Tente de novo em alguns segundos.", "erro")
            return
        _dizer(status, "")
        atualizar()

    def passei_clicou():
        marcado = bool(caixa_passei.get())
        try:
            pc.marcar_passei(atual["cert"], marcado)
        except Exception as erro:
            print_log(f"Planejador de certificação: não guardei o 'passei' de {atual['cert']} ({erro}).")
            (caixa_passei.deselect if marcado else caixa_passei.select)()
            _dizer(status, "Não consegui guardar isso agora. Tente de novo em alguns segundos.", "erro")
            return
        _dizer(status, "")
        atualizar()

    def copiar(texto, pronto):
        dialogo.clipboard_clear()
        dialogo.clipboard_append(texto)
        _dizer(status, pronto, "sucesso")
        return True

    def copiar_plano():
        plano = pc.visao(atual["cert"]).plano
        if plano is None:
            _dizer(status, "Monte o plano primeiro: escreva a data e as horas por semana e clique em Montar plano.", "aviso")
            return False
        return copiar(pc.texto_do_plano(plano), "✔ Plano copiado.")

    def copiar_curriculo():
        texto = pc.modelo_curriculo(atual["cert"], pc.estado(atual["cert"]).passei)
        return copiar(texto, "✔ Linha do currículo copiada." + (f" Troque o {pc.PREENCHA} pelo mês e o ano da prova." if pc.PREENCHA in texto else ""))

    def fechar(_evento=None):
        dialogo.destroy()

    botao_fechar = ctk.CTkButton(dialogo, text="Fechar", width=90, height=34, command=fechar)
    botao_fechar.grid(row=1, column=0, columnspan=2, sticky="e", padx=14, pady=(0, 10))
    def enter(_evento=None):
        montar()

    dialogo.bind("<Escape>", fechar)
    for campo in (campo_data, campo_horas):
        campo.bind("<Return>", enter)
    escolher(pc.CATALOGO[0].id)
    return {"dialogo": dialogo, "botoes": botoes, "escolher": escolher, "atual": atual, "titulo": titulo, "situacao": situacao, "sobre": sobre,
            "aviso_versao": aviso_versao, "rotulo_data": rotulo_data, "campo_data": campo_data, "campo_horas": campo_horas, "botao_montar": botao_montar,
            "montar": montar, "mensagem": mensagem, "semana": semana, "ritmo": ritmo, "caixas": caixas, "clicou": clicou, "caixa_passei": caixa_passei,
            "passei_clicou": passei_clicou, "plano_completo": plano_completo, "botao_copiar_plano": botao_copiar_plano,
            "botao_copiar_curriculo": botao_copiar_curriculo, "copiar_plano": copiar_plano, "copiar_curriculo": copiar_curriculo, "status": status,
            "fechar": fechar, "botao_fechar": botao_fechar, "enter": enter}
