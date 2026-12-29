"""Celular: Logs do sistema. As últimas linhas do log do app (autocandidato.log), a mais nova embaixo, com filtros por botão e busca por texto, como a página Logs do PC.
Só leitura: nada é apagado nem editado. Cada linha aparece sem e-mails, telefones, chaves nem caminhos de pasta (a mesma limpeza do Painel do robô)."""
import os
import re

import modules.apagar_dados as apagar_dados
import modules.celular_painel as painel
import modules.celular_telas as t
import modules.diagnostico as diagnostico
from modules.utils import remover_acentos

ID = "logs"
TITULO = "📜 Logs do sistema"
RESUMO = ("As últimas linhas do log do app, a mais nova embaixo (a página Logs do PC): filtre por erros e avisos, WhatsApp, e-mail ou Gmail, procure por texto e "
          "atualize, com contatos, chaves e caminhos escondidos. Só leitura.")
LINHAS = 60
MAX_BUSCA = 60
LINHAS_POR_BLOCO = 20  # 20 linhas de até 200 letras cabem nas 6000 de um bloco de texto; maior que isso o motor cortaria o fim, que é a parte mais nova
MAX_LEITURA = 50_000  # shortcut: os filtros olham até as últimas 50 mil linhas do fim do arquivo (o que diagnostico.ler_log lê, uns 2 MB); o mais antigo só no arquivo, no PC
MAX_ANTES_DE_LIMPAR = 1000  # A máscara de e-mail demora (e cresce ao quadrado) numa linha gigante: só o começo dela passa pela limpeza
_PC = diagnostico.FILTROS_DE_LOG  # Os filtros da página Logs do PC: aqui "Erros" e "Avisos" viram um botão só e há um para o Gmail
# (código no botão, rótulo, o que a linha tem de ter: sem acento e em minúsculas, como no PC; '' = tudo)
FILTROS = (("tudo", "Tudo", ""), ("problemas", "⚠ Só erros e avisos", f"{_PC['Erros']}|{_PC['Avisos']}"), ("whatsapp", "WhatsApp", _PC["WhatsApp"]),
           ("email", "E-mail", _PC["E-mail"]), ("gmail", "Gmail / Caixa de entrada", r"gmail|caixa de entrada|imap"))
RODAPE = ("Só leitura: nada aqui apaga nem muda o log. Telefones, e-mails, chaves e caminhos aparecem escondidos; o log inteiro e o botão de copiar estão "
          "na página Logs do app, no PC.")


def _linhas(padrao, busca):
    """As últimas LINHAS linhas do log que têm o texto buscado e passam pelo filtro, da mais antiga para a mais nova. Só o fim do arquivo é lido."""
    caminho = os.path.join(apagar_dados.pasta_de_dados(), painel.ARQUIVO_DO_LOG)
    lidas = diagnostico.ler_log(caminho, MAX_LEITURA, busca=busca)
    if padrao:
        procurado = re.compile(padrao)
        lidas = [linha for linha in lidas if procurado.search(remover_acentos(linha).lower())]
    return lidas[-LINHAS:]


def _limpa(linha):
    """A linha como vai para a tela: sem contato, chave nem caminho e curta. Linha gigante é cortada antes, sem a última palavra (pode ser um e-mail partido ao meio)."""
    if len(linha) > MAX_ANTES_DE_LIMPAR:
        linha = (linha[:MAX_ANTES_DE_LIMPAR].rsplit(None, 1) or [""])[0]
    return painel._limpa(linha)


def _tela(filtro, busca, manter=True):
    padrao = next(p for codigo, _, p in FILTROS if codigo == filtro)

    def log():
        linhas = [_limpa(linha) for linha in _linhas(padrao, busca)]
        if not linhas:
            return [t.texto("Nada encontrado com esse filtro e essa busca." if padrao or busca else "O log está vazio ou ainda não existe.")]
        return [t.texto(f"Mostrando as últimas {len(linhas)} linha(s); a de baixo é a mais nova."),
                *[t.texto("\n".join(linhas[i:i + LINHAS_POR_BLOCO])) for i in range(0, len(linhas), LINHAS_POR_BLOCO)]]
    seletor = t.opcoes(*[t.opcao(("✔ " if codigo == filtro else "") + rotulo, "ver", f=codigo) for codigo, rotulo, _ in FILTROS], em_linha=True)
    return t.tela(TITULO, t.botao("🔄 Atualizar", "ver", f=filtro), seletor, t.campo("busca", "Procurar no log", busca), t.botao("🔎 Procurar", "ver", f=filtro),
                  *painel._seguro("o log", log), t.botao("🔄 Atualizar", "ver", f=filtro), t.texto(RODAPE), manter=manter)


def abrir():
    return _tela("tudo", "", manter=False)


def agir(acao, dados, campos):
    filtro = dados.get("f", "tudo")
    if filtro not in [codigo for codigo, _, _ in FILTROS]:
        raise ValueError("esse filtro não existe")
    if acao != "ver":
        raise ValueError("essa ação não existe")
    return _tela(filtro, campos.get("busca", "")[:MAX_BUSCA].strip())  # Atualizar, filtro e busca: a mesma tela, na mesma altura
