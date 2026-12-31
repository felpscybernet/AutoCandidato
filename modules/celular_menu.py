"""O menu do celular, igual ao do PC: as mesmas páginas, na mesma ordem e com os mesmos nomes da barra lateral do app, e as funções nos mesmos grupos das
Novas funções. Só dados: quem desenha o menu é a página do celular (celular_pagina) e a lista de funções por grupo vem de celular_telas.indice."""

# (chave, nome como no PC, o que abre): None = página própria da página do celular (Início e Analisar vaga); "" = a lista de funções por grupo;
# o resto é o ID da função que abre. Uma página cuja função não abriu (defeito ou ainda não existe) some do menu.
PAGINAS = (
    ("inicio", "🏠  Início", None),
    ("novas", "✨  Novas funções", ""),
    ("candidaturas", "📊  Candidaturas", "candidaturas"),
    ("vaga", "🔎  Analisar vaga", None),
    ("manual", "📧  Envio manual", "envio_manual"),
    ("whatsapp", "💬  WhatsApp", "whatsapp"),
    ("empresas", "🏢  Empresas", "empresas"),
    ("modelos", "📝  Modelos de e-mail", "modelos"),
    ("bloqueados", "🚫  Bloqueados", "bloqueados"),
    ("historico", "🕑  Histórico", "historico"),
    ("perfis", "👤  Perfis", "perfis"),
    ("logs", "📜  Logs", "logs"),
    ("config", "🔧  Configurações", "ajustes"),
)

# Os grupos do PC (novas_funcoes_gui.GRUPOS); cada função do celular está em um só. O que não estiver em nenhum cai em "Outras funções".
GRUPOS = (
    ("Crescer em TI", ("plano", "trilha", "treino", "entrevista", "radar", "projetos", "post_do_dia", "perfil", "pratica_sql", "cenarios", "ingles", "redes", "comandos",
                       "github", "importar_github", "site_portfolio", "pitch", "laboratorios", "simulado", "plano90", "certificacao", "decifrador", "pretensao", "chamado", "explique", "infra",
                       "phishing", "diagnostico", "documentacao_ti", "perguntas_recrutador", "simulado_cert",
                       "terminal_linux", "treino_ad", "fila_chamados",
                       "historias_star", "biblioteca_scripts", "lgpd_saude")),
    ("Achar e escolher vagas", ("vagas", "palavras_chave", "fazer_hoje", "beneficios", "faixa_salarial", "salario", "clt_pj", "maratona", "comparecer", "empresas", "envio_manual")),
    ("No celular e longe do PC", ("painel", "whatsapp", "logs")),
    ("Acompanhar a sua busca", ("candidaturas", "historico", "minha_busca", "ritmo", "diario", "indicacao", "documentos", "agenda", "pendencias")),
    ("Cuidar do app", ("ajustes", "perfis", "modelos", "bloqueados")),
)
OUTRAS = "Outras funções"


def paginas(ids):
    """As páginas do menu que existem agora, prontas para a página do celular (JSON): `funcao` é None nas páginas próprias, "" na lista de funções."""
    ids = set(ids)
    return [{"chave": chave, "rotulo": nome, "funcao": funcao} for chave, nome, funcao in PAGINAS if not funcao or funcao in ids]


def grupos(ids):
    """[(nome do grupo, [IDs])] só com as funções que abriram, na ordem do PC e sem grupo vazio; as que não estão em nenhum grupo vão para 'Outras funções'."""
    ids = list(ids)
    com_grupo = {i for _, lista in GRUPOS for i in lista}
    saida = [(nome, [i for i in lista if i in ids]) for nome, lista in GRUPOS] + [(OUTRAS, [i for i in ids if i not in com_grupo])]
    return [(nome, lista) for nome, lista in saida if lista]
