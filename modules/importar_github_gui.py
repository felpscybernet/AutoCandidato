"""Janela "Importar do GitHub": escreva o seu usuário e o app lista os seus repositórios públicos (só lê o que o GitHub mostra a qualquer pessoa, sem
login); você marca os que viram projetos em "Meus projetos". Vêm desmarcados as cópias de outros repositórios, os vazios, os arquivados, o repositório do
seu perfil, os que já estão cadastrados e os de nome que pode assustar quem recruta. A busca roda em segundo plano para a janela não travar (a janela
olha de tempos em tempos se terminou: o Tk só é mexido por quem o criou). A lógica está em importar_github. Nada é publicado e nada é apagado."""
import threading
from tkinter import TclError

import customtkinter as ctk

from .utils import print_log
import modules.importar_github as ig
import modules.ui_tema as tema

LARGURA = 860
MAX_NA_JANELA = 120  # shortcut: os 120 mais recentes (cada linha tem 3 peças e a janela fica lenta com centenas); o resto se cadastra à mão
AJUDA = ("Traz os seus repositórios públicos do GitHub para o “Meus projetos”: nome, linguagem e assuntos (como tecnologias), descrição e link. O app só lê o que "
         "qualquer pessoa vê, sem login e sem senha. Repositório privado não aparece: cadastre à mão. Nada é publicado e nada é apagado.")


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def abrir(root, ao_importar=None):
    """`ao_importar` (sem argumentos) é chamado depois que algum projeto foi cadastrado: a janela Meus projetos usa para atualizar a lista."""
    dialogo = tema.criar_dialogo(root, "📥 Importar do GitHub", LARGURA, 660)
    tema.texto_ajuda(dialogo, AJUDA, LARGURA - 40).pack(fill="x", padx=16, pady=(14, 6))
    linha = ctk.CTkFrame(dialogo, fg_color="transparent")
    linha.pack(fill="x", padx=16, pady=(0, 6))
    ctk.CTkLabel(linha, text="Seu usuário do GitHub", anchor="w", font=tema.fonte(13, True)).pack(side="left")
    usuario = ctk.CTkEntry(linha, width=280, placeholder_text="o que vem depois de github.com/")
    usuario.pack(side="left", padx=8)
    usuario.insert(0, ig.usuario_guardado())
    botao_buscar = ctk.CTkButton(linha, text="🔎 Buscar", width=110, command=lambda: buscar())
    botao_buscar.pack(side="left")
    contagem = ctk.CTkLabel(dialogo, text="", anchor="w", font=tema.fonte(14, True))
    contagem.pack(fill="x", padx=16)
    lista = ctk.CTkScrollableFrame(dialogo)
    lista.pack(fill="both", expand=True, padx=16, pady=(4, 6))
    status = ctk.CTkLabel(dialogo, text="", anchor="w", justify="left", wraplength=LARGURA - 40, font=tema.fonte(12))
    status.pack(fill="x", padx=16)
    rodape = ctk.CTkFrame(dialogo, fg_color="transparent")
    rodape.pack(fill="x", padx=16, pady=(4, 12))
    botao_importar = ctk.CTkButton(rodape, text="📥 Importar os marcados", width=210, command=lambda: importar_marcados())
    botao_importar.pack(side="left")
    ctk.CTkButton(rodape, text="Fechar", width=90, height=34, command=dialogo.destroy).pack(side="right")
    dialogo.bind("<Escape>", lambda e: dialogo.destroy())
    usuario.bind("<Return>", lambda e: buscar())

    estado = {"itens": [], "fio": None, "recebido": None}
    caixas = {}  # nome do repositório -> caixa de marcar (o mesmo dicionário o tempo todo)

    def dizer(texto, cor="texto"):
        status.configure(text=texto, text_color=tema.cor_par(cor))

    def atualizar_contagem():
        marcados = sum(bool(caixa.get()) for caixa in caixas.values())
        contagem.configure(text=f"Marcados: {marcados} de {len(estado['itens'])}" if estado["itens"] else "")

    def mostrar(itens):
        for filho in lista.winfo_children():
            filho.destroy()
        caixas.clear()
        estado["itens"] = itens
        if not itens:
            tema.texto_ajuda(lista, "Esse usuário não tem nenhum repositório público.", LARGURA - 90).pack(fill="x")
        for item in itens:
            titulo = item["nome"] + (f"   ·   {item['tecnologias']}" if item["tecnologias"] else "")
            caixas[item["nome"]] = ctk.CTkCheckBox(lista, text=titulo[:90], command=atualizar_contagem)
            caixas[item["nome"]].pack(anchor="w", pady=(8, 0))
            if item["marcado"]:
                caixas[item["nome"]].select()
            tema.texto_ajuda(lista, item["descricao"] or "(sem descrição)", LARGURA - 110).pack(fill="x", padx=(28, 0))
            if item["avisos"]:
                ctk.CTkLabel(lista, text="⚠ " + "; ".join(item["avisos"]), anchor="w", font=tema.fonte(11), text_color=tema.cor_par("aviso")).pack(fill="x", padx=(28, 0))

    def chegou():
        resultado, erro = estado["recebido"]
        botao_buscar.configure(state="normal")
        if erro:
            dizer(f"✘ {erro}", "erro")
            return
        itens = resultado["itens"][:MAX_NA_JANELA]
        mostrar(itens)
        atualizar_contagem()
        cortou = f" Mostrando os {MAX_NA_JANELA} mais recentes." if len(resultado["itens"]) > len(itens) else ""
        marcados = sum(i["marcado"] for i in itens)
        dizer(f"{_plural(len(resultado['itens']), 'repositório público', 'repositórios públicos')} de {resultado['usuario']}.{cortou} "
              f"Já {'vem marcado' if marcados == 1 else 'vêm marcados'} {marcados}: os mais recentes que não são cópia, nem vazios, nem arquivados, nem já cadastrados "
              f"(um portfólio mostra de 3 a {ig.MAX_MARCADOS_DE_INICIO} projetos). Marque ou desmarque o que quiser e clique em Importar os marcados.")

    def acompanhar():
        fio = estado["fio"]
        if fio is None:
            return
        if fio.is_alive():
            try:
                dialogo.after(120, acompanhar)
            except TclError:  # A janela foi fechada no meio da busca
                pass
            return
        estado["fio"] = None
        chegou()

    def buscar():
        if estado["fio"] is not None:  # Já tem uma busca andando
            return None
        texto = usuario.get()
        dizer("Buscando no GitHub…", "texto_secundario")
        botao_buscar.configure(state="disabled")

        def trabalhar():
            try:
                estado["recebido"] = (ig.listar(texto), "")
            except ValueError as erro:
                estado["recebido"] = (None, str(erro))
            except Exception as erro:  # Defeito inesperado: a janela avisa e o detalhe vai para o log
                print_log(f"Importar do GitHub: a busca falhou ({erro.__class__.__name__}: {erro}).")
                estado["recebido"] = (None, "Não consegui buscar agora. Tente de novo em alguns segundos.")
        estado["fio"] = threading.Thread(target=trabalhar, daemon=True)
        estado["fio"].start()
        acompanhar()
        return True

    def esperar(segundos=10):
        """Espera a busca acabar e mostra o resultado na hora (os testes usam; na janela, quem mostra é o acompanhar)."""
        if estado["fio"] is not None:
            estado["fio"].join(segundos)
            acompanhar()

    def importar_marcados():
        escolhidos = [item for item in estado["itens"] if item["nome"] in caixas and caixas[item["nome"]].get()]
        if not escolhidos:
            dizer("Nada marcado: marque ao menos um repositório.", "aviso")
            return None
        try:
            feito = ig.importar(escolhidos)
        except Exception as erro:  # Banco travado antes de começar
            print_log(f"Importar do GitHub: não consegui cadastrar ({erro.__class__.__name__}: {erro}).")
            dizer("Não consegui cadastrar agora. Tente de novo em alguns segundos.", "erro")
            return None
        texto, ok = ig.resumo(feito)
        mostrar(ig.atualizar(estado["itens"], marcar=False))  # Quem entrou agora aparece como "já está em Meus projetos"; nada vem marcado de novo
        atualizar_contagem()
        dizer(texto, "sucesso" if ok else "aviso")
        if feito["importados"] and ao_importar:
            ao_importar()
        return feito

    return {"dialogo": dialogo, "usuario": usuario, "buscar": buscar, "esperar": esperar, "caixas": caixas, "contagem": contagem, "status": status,
            "botao_buscar": botao_buscar, "botao_importar": botao_importar, "importar": importar_marcados}
