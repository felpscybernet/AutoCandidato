"""Celular: Meus documentos. A lista dos arquivos que as empresas costumam pedir (certificado, comprovante, identificação...) com a situação de cada um: Em dia, Arquivo mudou
ou Arquivo não encontrado. Dá para confirmar a versão nova de um arquivo e tirar da lista. O app guarda só o endereço do arquivo: nunca manda o arquivo (nem o endereço) para o
celular e nunca anexa nada sozinho. Para cadastrar um arquivo novo, use o PC, que abre a janela de escolher o arquivo."""
import re

import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.cofre_documentos as cofre

ID = "documentos"
TITULO = "📁 Meus documentos"
RESUMO = "Os certificados e comprovantes que as empresas pedem, com a situação de cada arquivo (em dia, mudou ou sumiu). Confirme a versão nova ou tire da lista."
MAX_NA_TELA = 40
_ICONES = {cofre.CERTO: "✔", cofre.MUDOU: "⚠", cofre.SEM_ARQUIVO: "✘"}
_EXPLICACAO = {cofre.CERTO: "O arquivo é o mesmo que você cadastrou.",
               cofre.MUDOU: "O arquivo mudou depois de cadastrado. Se a versão nova está certa, toque em Confirmar versão nova.",
               cofre.SEM_ARQUIVO: "O arquivo não está mais no lugar cadastrado (foi movido ou apagado). Arrume no PC ou tire da lista."}


def _data(valor):
    """'2026-12-30 14:05:00' -> '30/12/2026'; um formato estranho volta como veio (cortado)."""
    texto = str(valor or "")
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]}" if re.match(r"^\d{4}-\d{2}-\d{2}", texto) else texto[:10]


def _lista(aviso=None, ok=True):
    documentos = cand_db.documentos_listar()
    if not documentos:
        return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                      t.texto("Nenhum documento cadastrado. Cadastre no PC (Novas funções > Meus documentos): o app guarda só o endereço do arquivo e nunca anexa nada sozinho."),
                      t.botao("🔄 Atualizar", "abrir"))
    mostrados = documentos[:MAX_NA_TELA]
    situacoes = {d["id"]: cofre.situacao(d) for d in mostrados}  # Confere cada arquivo de verdade (a impressão digital)
    atencao = sum(1 for s in situacoes.values() if s != cofre.CERTO)
    nota = f"{len(documentos)} documento(s) · " + (f"{atencao} pedindo atenção" if atencao else "tudo em dia") + (f" · mostro os {MAX_NA_TELA} primeiros" if len(documentos) > MAX_NA_TELA else "")
    itens = [t.opcao(f"{_ICONES[situacoes[d['id']]]} {d['nome']}", "ver", f"{d['categoria']} · atualizado em {_data(d['atualizado_em'])} · {situacoes[d['id']]}", id=d["id"])
             for d in mostrados]
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.texto(nota), t.opcoes(*itens),
                  t.texto("Para cadastrar um arquivo novo, use o PC (a janela escolhe o arquivo). Aqui o app só confere e organiza a lista; ele nunca anexa nada sozinho."),
                  t.botao("🔄 Atualizar", "abrir"))


def _detalhe(documento, aviso=None, ok=True):
    situacao = cofre.situacao(documento)
    confirmar = [t.botao("✔ Confirmar versão nova", "atualizar", id=documento["id"])] if situacao == cofre.MUDOU else []
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.botao("← Documentos", "abrir"), t.secao(documento["nome"]),
                  t.texto(f"Categoria: {documento['categoria']}\nAtualizado em: {_data(documento['atualizado_em'])}\nSituação: {_ICONES[situacao]} {situacao}"),
                  t.texto(_EXPLICACAO[situacao]), *confirmar, t.botao("🗑 Tirar da lista", "pergunta", id=documento["id"]),
                  t.texto("Tirar da lista não apaga o arquivo: ele continua no computador."))


def _confirmar_remocao(documento):
    return t.tela(TITULO, t.aviso(f"Tirar “{documento['nome']}” da lista? O arquivo continua no computador.", False),
                  t.opcoes(t.opcao("🗑 Sim, tirar da lista", "remover", id=documento["id"]), t.opcao("← Não, voltar", "ver", id=documento["id"]), em_linha=True))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao not in ("ver", "atualizar", "pergunta", "remover"):
        return _lista()
    documento = cand_db.documento_obter(t.inteiro(dados.get("id"), 1, 10 ** 9, "documento"))
    if documento is None:  # Já saiu da lista (toque repetido ou tirado pelo PC)
        return _lista("Esse documento não está mais na lista.", False)
    if acao == "ver":
        return _detalhe(documento)
    if acao == "pergunta":
        return _confirmar_remocao(documento)
    if acao == "remover":
        cofre.remover(documento["id"])
        return _lista(f"✔ “{documento['nome']}” saiu da lista. O arquivo continua no computador.")
    try:
        cofre.atualizar(documento["id"])
    except ValueError as erro:  # O arquivo sumiu entre a lista e o toque
        return _detalhe(documento, str(erro), False)
    return _detalhe(cand_db.documento_obter(documento["id"]), "✔ Versão nova confirmada.")
