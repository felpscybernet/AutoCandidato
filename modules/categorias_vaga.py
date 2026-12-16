"""Tipos de vaga: TI, Administrativo, Atendimento e Operacional. Cada tipo tem nota mínima e currículo próprios, e a
compatibilidade e a carta são avaliadas com a régua certa (uma vaga de estoque não é julgada como vaga de programador)."""
import os
import re

from .utils import remover_acentos

TI, ADMINISTRATIVO, ATENDIMENTO, OPERACIONAL = "TI", "Administrativo", "Atendimento", "Operacional"
CATEGORIAS = (TI, ADMINISTRATIVO, ATENDIMENTO, OPERACIONAL)
CHAVES = {TI: "ti", ADMINISTRATIVO: "administrativo", ATENDIMENTO: "atendimento", OPERACIONAL: "operacional"}

# Termos (sem acento, minúsculos) que indicam cada tipo. No cargo valem bem mais do que no resto do anúncio.
TERMOS = {
    TI: ("desenvolvedor", "desenvolvedora", "programador", "programadora", "dev", "software", "ti", "t.i", "help desk",
         "helpdesk", "suporte tecnico", "suporte de ti", "suporte ti", "tecnico de informatica", "informatica", "sistemas",
         "analista de sistemas", "infraestrutura de ti", "redes de computadores", "python", "java", "javascript", "c#", ".net",
         "php", "front-end", "frontend", "back-end", "backend", "full stack", "fullstack", "qa", "testes de software",
         "banco de dados", "sql", "tecnologia da informacao", "power bi", "analista de dados", "ciencia de dados", "engenharia de dados", "cloud", "devops",
         "seguranca da informacao", "mobile"),
    ADMINISTRATIVO: ("administrativo", "administrativa", "auxiliar de escritorio", "escritorio", "assistente", "secretaria",
                     "secretario", "departamento pessoal", "dp", "rh", "recursos humanos", "financeiro", "contas a pagar",
                     "contas a receber", "faturamento", "compras", "fiscal", "contabil", "contabilidade", "arquivo",
                     "documentos", "planilhas", "pacote office", "excel", "jovem aprendiz", "aprendiz"),
    ATENDIMENTO: ("atendente", "atendimento", "recepcionista", "recepcao", "operador de caixa", "operadora de caixa", "caixa",
                  "vendedor", "vendedora", "vendas", "consultor de vendas", "consultora de vendas", "telemarketing",
                  "call center", "sac", "promotor", "promotora", "balconista", "garcom", "garconete", "comercial",
                  "representante", "sdr", "atendimento ao cliente"),
    OPERACIONAL: ("estoque", "estoquista", "almoxarife", "almoxarifado", "repositor", "repositora", "reposicao", "expedicao",
                  "logistica", "logistico", "operador logistico", "conferente", "separador", "separadora", "carga e descarga",
                  "ajudante", "servicos gerais", "auxiliar de servicos gerais", "limpeza", "producao", "operador de maquina",
                  "motorista", "entregador", "motoboy", "porteiro", "vigia", "vigilante", "manutencao", "deposito",
                  "acougueiro", "padeiro", "confeiteiro", "cozinha", "auxiliar de cozinha", "cozinheiro", "jardineiro",
                  "pedreiro", "eletricista", "galley", "zelador", "copeiro", "camareira", "lavador", "frentista",
                  "mercadorias", "conferencia de mercadorias", "empilhadeira"),
}
PESO_NO_CARGO = 5
# Fiscal de loja, de caixa ou de prevenção de perdas é vaga de mercado, não de escritório: em 16/12/2026 uma delas entrou como Administrativo
_FISCAL_DE_LOJA = re.compile(r"\bfiscal (?:de |da |do )?(?:loja|caixa|prevencao de perdas|prevencao)\b|\bprevencao de perdas\b")
CURRICULO_AUTOMATICO, CURRICULO_RAPIDO, CURRICULO_COMPLETO = "Automático", "Rápido", "Completo"

# Como avaliar a compatibilidade e escrever a carta em cada tipo (sempre só com fatos do currículo)
ORIENTACAO = {
    TI: "É uma vaga de tecnologia: requisitos técnicos, linguagens, ferramentas, projetos e formação contam muito.",
    ADMINISTRATIVO: ("É uma vaga administrativa: valorize informática e Pacote Office, organização, comunicação, rotinas com "
                     "documentos e sistemas, atendimento e formação. Programação não é requisito, mas mostra facilidade com "
                     "sistemas e ferramentas digitais."),
    ATENDIMENTO: ("É uma vaga de atendimento/vendas: valorize comunicação, experiência com público (aulas, call center, "
                  "suporte a usuários), paciência, resolução de problemas e disponibilidade. Não exija experiência técnica."),
    OPERACIONAL: ("É uma vaga operacional (estoque, logística, serviços): os requisitos costumam ser ensino médio, "
                  "responsabilidade, organização, disponibilidade de horário e experiência geral de trabalho. Não penalize a "
                  "falta de experiência específica se o anúncio não exigir; considere CNH e horários quando forem pedidos."),
}


def _normalizar(texto):
    """Minúsculas, sem acento e só com palavras separadas por um espaço (' suporte de ti ')."""
    texto = remover_acentos(texto or "").lower().replace(".net", " dotnet ").replace("t.i.", " ti ").replace("t.i", " ti ")
    return " " + " ".join(re.findall(r"[a-z0-9#+]+", texto)) + " "

_TERMOS_NORMALIZADOS = {c: tuple({_normalizar(t).strip() for t in termos}) for c, termos in TERMOS.items()}

def _conta(categoria, texto_normalizado):
    return sum(1 for termo in _TERMOS_NORMALIZADOS[categoria] if f" {termo} " in texto_normalizado)

def classificar(cargo="", texto=""):
    """Tipo da vaga pelo cargo (peso maior) e pelo anúncio. '' quando nada indica o tipo."""
    cargo_n, texto_n = _normalizar(cargo), _normalizar(texto)
    if _FISCAL_DE_LOJA.search(cargo_n):
        return OPERACIONAL
    no_cargo = {c: _conta(c, cargo_n) for c in CATEGORIAS}
    pontos = {c: PESO_NO_CARGO * no_cargo[c] + _conta(c, texto_n) for c in CATEGORIAS}
    melhor = max(CATEGORIAS, key=lambda c: pontos[c])  # Empate: vale a ordem de CATEGORIAS
    if not no_cargo[melhor] and pontos[melhor] < 2:
        return ""  # Uma palavra solta no anúncio ("produção de conteúdo") não basta para decidir o tipo
    return melhor

def procurados(cfg):
    """Os tipos de vaga que você procura (Configurações > Sites de vagas), ou vazio: todos. 'ti, adm' vale TI e Administrativo."""
    escolhidos = [remover_acentos(t).strip().lower() for t in (cfg.get("tipos_de_vaga") or "").split(",")]
    return {c for c in CATEGORIAS for e in escolhidos if len(e) >= 2 and remover_acentos(c).lower().startswith(e)}

def validar(categoria, cargo="", texto=""):
    """A categoria sugerida pela IA, se for válida; senão, a classificação local."""
    for c in CATEGORIAS:
        if remover_acentos(categoria or "").strip().lower() == remover_acentos(c).lower():
            return c
    return classificar(cargo, texto)

def nota_minima(categoria, cfg):
    """Nota mínima do tipo (Configurações); sem tipo, vale a nota mínima geral."""
    chave = CHAVES.get(categoria)
    valor = cfg.get(f"nota_minima_{chave}") if chave else None
    if valor is None or valor == "":
        valor = cfg.get("nota_minima_envio_automatico", 0)
    try:
        return max(0, int(valor))
    except (TypeError, ValueError):
        return 0

def curriculo(categoria, cfg, padrao, escolhido=""):
    """Currículo do tipo, se configurado e existente; senão, o currículo do perfil. O rápido vale para os tipos marcados, a não ser que você escolha na vaga."""
    rapido = (cfg.get("curriculo_rapido") or "").strip()
    tipos_rapidos = [t.strip() for t in (cfg.get("curriculo_rapido_tipos") or "").split(",")]
    if rapido and os.path.exists(rapido) and (escolhido == CURRICULO_RAPIDO or (categoria in tipos_rapidos and escolhido != CURRICULO_COMPLETO)):
        return rapido
    chave = CHAVES.get(categoria)
    caminho = (cfg.get(f"curriculo_{chave}") or "").strip() if chave else ""
    return caminho if caminho and os.path.exists(caminho) else padrao
