"""Janela "Revisar meu perfil do LinkedIn": cole o título e o Sobre, veja o ✔ ou ✘ de cada verificação, a nota, as tecnologias que o mercado
pede e o seu texto não cita e, se quiser, as sugestões da IA. Nada é guardado, postado nem aberto no navegador."""
from tkinter import TclError

import customtkinter as ctk

from .utils import executar_em_thread, na_ui, print_log
import modules.ia_cliente as ia
import modules.radar_ti as radar_ti
import modules.revisor_perfil as revisor
import modules.ui_tema as tema

AJUDA = ("Cole o título (headline) e o texto Sobre do seu perfil. A conferência é feita neste computador: nada é guardado, postado nem "
         "aberto no navegador. Só se você pedir sugestões, a IA que você escolheu nas Configurações recebe estes dois textos "
         "(e-mails, telefones e o seu nome vão escondidos).")


def _linhas(resultado, ia_saida):
    """[(texto, marca)] do que aparece na caixa: as verificações, o mercado e as sugestões da IA."""
    linhas = []
    for nome, _peso, ok, dica in resultado["itens"]:
        linhas += [(f"{'✔' if ok else '✘'} {nome}", "ok" if ok else "ruim"), (f"      {dica}", None)]
    faltam = resultado["faltam"]
    linhas += [("", None), ("O que o mercado pede", "secao")]
    if faltam is None:
        linhas.append((f"      Ainda não dá para comparar: o app precisa ter lido {radar_ti.MINIMO_DE_VAGAS} vagas de TI nos últimos {radar_ti.DIAS} dias.", None))
    elif not faltam:
        linhas.append((f"      O seu texto cita as tecnologias que mais aparecem nas {resultado['vagas']} vagas de TI lidas pelo app.", None))
    else:
        linhas.append((f"      Nas {resultado['vagas']} vagas de TI lidas pelo app, estas aparecem muito e o seu texto não cita. Talvez valha citar, "
                       "se você tem experiência com elas (o app nunca decide isso por você):", None))
        linhas += [(f"      • {nome} ({porcentagem}% das vagas)", None) for nome, porcentagem in faltam]
    if ia_saida:
        aceitas, recusadas = ia_saida
        linhas += [("", None), ("Sugestões da IA (leia cada uma: só use o que for verdade na sua história)" if aceitas else
                                "A IA só trouxe sugestões que inventavam algo, e não usei nenhuma. Tente de novo.", "secao" if aceitas else "ruim")]
        linhas += [(f"      • {sugestao}", None) for sugestao in aceitas]
        if recusadas and aceitas:
            linhas.append((f"      Tirei {len(recusadas)} sugestão(ões) que citava(m) algo que o seu texto não tem:", None))
        linhas += [(f"      - {motivo}", None) for _sugestao, motivo in recusadas]
    return linhas


def abrir(root):
    dialogo = tema.criar_dialogo(root, "🔍 Revisar meu perfil do LinkedIn", 820, 800)
    estado = {"resultado": None, "ia": None}
    tema.texto_ajuda(dialogo, AJUDA, 770).pack(fill="x", padx=16, pady=(14, 8))
    ctk.CTkLabel(dialogo, text="Título (headline)", anchor="w", font=tema.fonte(13, True)).pack(fill="x", padx=16)
    titulo = ctk.CTkEntry(dialogo, placeholder_text="Ex.: Analista de Suporte | Windows | Linux | Redes")
    titulo.pack(fill="x", padx=16, pady=(0, 8))
    ctk.CTkLabel(dialogo, text="Sobre", anchor="w", font=tema.fonte(13, True)).pack(fill="x", padx=16)
    sobre = ctk.CTkTextbox(dialogo, wrap="word", height=150)
    sobre.pack(fill="x", padx=16, pady=(0, 8))
    barra = ctk.CTkFrame(dialogo, fg_color="transparent")
    barra.pack(fill="x", padx=16)
    nota = ctk.CTkLabel(barra, text="", font=tema.fonte(18, True))
    nota.pack(side="right")
    status = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=770, font=tema.fonte(12))
    status.pack(fill="x", padx=16, pady=(4, 0))
    caixa = ctk.CTkTextbox(dialogo, wrap="word", font=tema.fonte(13))
    caixa.pack(fill="both", expand=True, padx=16, pady=(4, 8))
    caixa.tag_config("ok", foreground=tema.cor("sucesso"))
    caixa.tag_config("ruim", foreground=tema.cor("erro"))
    caixa.tag_config("secao", underline=True)

    def textos_colados():
        return titulo.get().strip(), sobre.get("1.0", "end").strip()

    def desenhar():
        caixa.configure(state="normal")
        caixa.delete("1.0", "end")
        for texto, marca in _linhas(estado["resultado"], estado["ia"]):
            caixa.insert("end", texto + "\n", marca)
        caixa.configure(state="disabled")

    def analisar():
        t, s = textos_colados()
        if not (t or s):
            status.configure(text="Cole o título e o texto Sobre do seu perfil para analisar.")
            return False
        estado.update(resultado=revisor.revisar(t, s), ia=None)
        pontos = estado["resultado"]["nota"]
        nota.configure(text=f"Nota: {pontos} de 100", text_color=tema.cor_par("sucesso" if pontos >= 70 else "aviso" if pontos >= 40 else "erro"))
        status.configure(text="")
        desenhar()
        return True

    def pedir_ia():
        if not analisar():
            return
        t, s = textos_colados()
        faltam = [nome for nome, _porcentagem in estado["resultado"]["faltam"] or []]
        botao_ia.configure(state="disabled")
        status.configure(text="A IA está lendo o seu texto... (alguns segundos)")

        def concluir(saida, erro=""):
            try:
                botao_ia.configure(state="normal")
                status.configure(text=erro)
                if saida:
                    estado["ia"] = saida
                    desenhar()
            except TclError:  # A janela foi fechada enquanto a IA trabalhava
                pass

        def trabalhar():
            try:
                na_ui(concluir, revisor.sugestoes_da_ia(t, s, faltam))
            except ia.IAErro as erro:
                na_ui(concluir, None, f"Não deu para usar a IA agora: {erro}")
            except Exception as erro:  # Sem isto, a tela ficaria em "lendo o seu texto" para sempre
                print_log(f"Revisor do perfil: {erro}")
                na_ui(concluir, None, "A IA não respondeu agora. Tente de novo em alguns minutos.")
        executar_em_thread(trabalhar)

    ctk.CTkButton(barra, text="🔍 Analisar", width=130, command=analisar).pack(side="left")
    botao_ia = ctk.CTkButton(barra, text="🤖 Pedir sugestões à IA", width=200, fg_color="transparent", border_width=1,
                             text_color=tema.cor_par("texto"), command=pedir_ia)
    botao_ia.pack(side="left", padx=(8, 0))
    ctk.CTkButton(dialogo, text="Fechar", width=100, command=dialogo.destroy).pack(side="right", padx=16, pady=(0, 12))
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    return {"dialogo": dialogo, "titulo": titulo, "sobre": sobre, "nota": nota, "status": status, "caixa": caixa,
            "botao_ia": botao_ia, "analisar": analisar, "pedir_ia": pedir_ia}
