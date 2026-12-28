"""Primeiros 30-60-90 dias num emprego de TI, sem IA e sem internet. "O que você faria nos primeiros 90 dias?" aparece em muita entrevista, e quem
entra num emprego novo precisa de um roteiro: o app traz um plano por cargo (suporte, infraestrutura e redes, desenvolvimento, dados e BI, segurança
júnior), com 3 fases (dias 1 a 30: aprender e observar; 31 a 60: entregar o primeiro resultado; 61 a 90: melhorar e propor) e de 5 a 7 itens
concretos em cada uma, escritos para quem é novo na empresa e age com cuidado: nada de mexer em produção nem de pedir acesso especial sem combinar.
Você escolhe o cargo, escreve a data de início (opcional) para o app dizer em que fase está e quantos dias faltam, marca o que já fez e acrescenta
até 3 itens seus por fase. Também monta, só com os itens do plano, uma resposta de entrevista de 60 a 90 segundos (com [preencha] onde falta dado da
empresa), o plano em lista para o gestor e 6 perguntas para a primeira semana. Tudo fica no banco do app, só neste computador, sem dado de empresa."""
import re
from collections import namedtuple
from datetime import date, timedelta

from .utils import linha_unica
import modules.candidaturas as cand_db

PREFIXO = "plano_90_dias:"  # Chaves: cargo, inicio, feito:<item>, proprio:<cargo>:<fase>:<posição>
MAX_TEXTO = 140
MAX_PROPRIOS = 3  # Itens seus por fase (e por cargo)
PREENCHA = "[preencha]"
PALAVRAS_POR_SEGUNDO = 2.4  # Uns 145 por minuto, o ritmo de uma resposta calma de entrevista
PALAVRAS_POR_FASE = 36  # Teto de palavras dos itens de cada fase na resposta: com o resto, ela fica entre 60 e 90 segundos
SEM_DATA, ANTES, DURANTE, DEPOIS = "sem_data", "antes", "durante", "depois"

Fase = namedtuple("Fase", "numero primeiro ultimo nome abertura")
FASES = (Fase(1, 1, 30, "Aprender e observar", "Nos primeiros 30 dias, o meu foco é aprender e observar como funciona " + PREENCHA + " (a área da vaga)."),
         Fase(2, 31, 60, "Entregar o primeiro resultado", "Do dia 31 ao dia 60, o foco é entregar o primeiro resultado."),
         Fase(3, 61, 90, "Melhorar e propor", "Do dia 61 ao dia 90, o foco é melhorar e propor."))

Item = namedtuple("Item", "id texto")  # Item do cargo: o id é <cargo>_<fase>_<apelido>
Linha = namedtuple("Linha", "id fase texto proprio feito")  # Item do plano de quem usa (do cargo ou seu), com a marca do banco
Cargo = namedtuple("Cargo", "id nome resumo da_empresa fases")  # da_empresa: o que só a empresa sabe, para o [preencha] da resposta


def _cargo(id_do_cargo, nome, resumo, da_empresa, *fases):
    """Monta o cargo: cada fase é uma lista de (apelido, texto); o apelido só precisa ser único dentro da fase."""
    return Cargo(id_do_cargo, nome, resumo, da_empresa,
                 tuple(tuple(Item(f"{id_do_cargo}_{numero}_{apelido}", texto) for apelido, texto in fase) for numero, fase in enumerate(fases, 1)))


# Em cada fase os três primeiros itens (curtos) são os que entram na resposta de entrevista. Todos começam com um verbo no infinitivo ("eu vou ..."),
# têm até 140 letras e não pedem nada perigoso: quem é novo observa, combina antes e só mexe com autorização.
CARGOS = (
    _cargo("suporte", "Suporte técnico (N1/N2)", "Atender os chamados dos usuários, resolver o que é do nível 1 e 2 e passar o resto adiante com cuidado.",
           "o sistema de chamados",
           (("sistemas", "mapear os sistemas e quem é o dono de cada um"),
            ("repetidos", "ler os chamados dos últimos 3 meses e achar os 5 que mais se repetem"),
            ("medida", "pedir ao gestor como será medido o meu trabalho"),
            ("acompanhar", "acompanhar um atendente experiente para ver como cada chamado é aberto, classificado e fechado"),
            ("escalar", "aprender a regra de escalonamento: quando passar o chamado para o nível 2 e quem o recebe"),
            ("prazos", "conhecer os prazos combinados com os usuários (SLA) e como o tempo de cada chamado é contado"),
            ("procedimentos", "ler os procedimentos que já existem e anotar o que está desatualizado ou faltando")),
           (("sozinho", "atender chamados de nível 1 sozinho, seguindo o procedimento"),
            ("documentar", "documentar um procedimento que ainda não está escrito"),
            ("recorrentes", "resolver sem ajuda os 5 problemas que mais se repetem"),
            ("registro", "registrar em cada chamado o que foi feito, para o próximo atendente não precisar perguntar de novo"),
            ("passar", "passar ao nível 2 chamados bem descritos: o que testei, o que vi e o que o usuário precisa"),
            ("conferir", "conferir com 3 usuários atendidos se o problema realmente foi resolvido"),
            ("feedback", "pedir ao nível 2 e ao gestor retorno sobre os meus primeiros atendimentos e anotar o que melhorar")),
           (("causa", "propor ao gestor uma solução para o chamado que mais se repete"),
            ("melhoria", "sugerir uma melhoria no atendimento, com o ganho esperado"),
            ("tempos", "medir o meu tempo médio de resposta e comparar com a meta"),
            ("modelos", "transformar as respostas que mais repito em modelos ou perguntas frequentes (FAQ), para o gestor revisar"),
            ("nivel2", "começar a atender chamados do nível 2, acompanhado e com a autorização do gestor"),
            ("ensinar", "ensinar a um colega novo o que aprendi sobre o problema mais comum"),
            ("proximos", "combinar com o gestor as metas e o que estudar nos próximos 90 dias"))),
    _cargo("infra", "Infraestrutura e redes", "Cuidar de servidores, rede, backup e monitoramento, sempre com plano para voltar atrás.",
           "os sistemas e equipamentos",
           (("mapa", "mapear a rede e os servidores e quem cuida de cada um"),
            ("rotinas", "entender como funcionam o backup, o monitoramento e os alertas"),
            ("medida", "pedir ao gestor como será medido o meu trabalho"),
            ("inventario", "pedir a lista de servidores e equipamentos de rede (inventário) e saber quem é o dono de cada um"),
            ("observar", "acompanhar plantões e mudanças como observador, sem executar nada sozinho, e saber as janelas de manutenção"),
            ("leitura", "pedir acesso só de leitura aos painéis de monitoramento e combinar os demais acessos com o gestor"),
            ("incidentes", "ler os últimos incidentes e anotar as causas que se repetem")),
           (("backup", "assumir uma rotina simples com um colega revisando, como conferir os backups"),
            ("documentar", "documentar um procedimento que ainda não está escrito"),
            ("registro", "registrar cada mudança que eu fizer, com o plano para voltar atrás"),
            ("chamado", "resolver um chamado de rede ou servidor de baixo risco, seguindo o procedimento e o processo de mudança"),
            ("restauracao", "testar a restauração de um backup em ambiente de teste, com a autorização do gestor"),
            ("inventario", "corrigir o inventário ou o diagrama da rede com o que descobri que estava errado"),
            ("alertas", "aprender a ler os alertas do monitoramento e separar o que é urgente do que pode esperar")),
           (("melhoria", "propor uma melhoria de baixo risco, com o ganho esperado"),
            ("riscos", "listar os riscos que vi e levar ao gestor"),
            ("mudanca", "ajudar a planejar uma mudança com plano para voltar atrás"),
            ("painel", "propor um alerta ou painel para um problema que hoje só aparece quando o usuário reclama"),
            ("atualizacoes", "conferir se as atualizações de segurança estão em dia nos equipamentos e levar a lista ao gestor"),
            ("simulado", "participar de um teste de recuperação ou de um simulado de falha, se a empresa fizer"),
            ("proximos", "combinar com o gestor o que estudar nos próximos 90 dias (certificação, laboratório ou ferramenta da empresa)"))),
    _cargo("dev", "Desenvolvimento", "Entregar código com testes e revisão do time, começando por tarefas pequenas.",
           "a tecnologia do time",
           (("ambiente", "montar o ambiente e rodar o projeto, anotando o que faltava no README"),
            ("fluxo", "entender o fluxo do time: revisão de código, testes e publicação"),
            ("medida", "pedir ao gestor como será medido o meu trabalho"),
            ("mapa", "ler o código das partes principais e desenhar um mapa simples de como elas se conversam"),
            ("primeira", "entregar uma primeira alteração pequena e bem definida, com revisão do time"),
            ("padroes", "perguntar quais são os padrões do time: estilo de código, nomes, mensagens de commit e quando pedir ajuda"),
            ("donos", "saber quem é o dono de cada parte do sistema e quem decide sobre ela")),
           (("tarefa", "entregar uma tarefa de tamanho médio, passando pelos testes e pela revisão"),
            ("bug", "corrigir um bug achando a causa, e não só o sintoma"),
            ("documentar", "documentar uma parte do sistema que ainda não está escrita"),
            ("testes", "escrever um teste para cada bug que eu corrigir e rodar todos os testes antes de pedir revisão"),
            ("revisao", "pedir revisão de código aos colegas e anotar os pontos que se repetem, para não repeti-los"),
            ("publicacao", "acompanhar uma publicação (deploy) com o time, como observador, sem mexer na produção"),
            ("feedback", "pedir ao gestor retorno sobre o ritmo e a qualidade do que entreguei e combinar o que melhorar")),
           (("funcionalidade", "assumir uma funcionalidade pequena do começo ao fim"),
            ("melhoria", "propor uma melhoria técnica de baixo risco, com o ganho esperado"),
            ("apresentar", "apresentar ao time o que aprendi do sistema"),
            ("revisar", "revisar o código de um colega, dando o retorno com respeito e com exemplos"),
            ("incidente", "acompanhar um incidente ou plantão com um colega mais experiente, quando o time permitir"),
            ("ritmo", "medir o meu ritmo (tarefas entregues e bugs que voltaram) e conversar com o gestor sobre a meta"),
            ("proximos", "combinar com o gestor o que estudar nos próximos 90 dias, nas tecnologias do time"))),
    _cargo("dados", "Dados e BI", "Entregar relatórios, painéis e análises em que os números batem com a fonte.",
           "as fontes de dados",
           (("fontes", "mapear as fontes de dados e quem é o dono de cada uma"),
            ("relatorios", "conhecer os relatórios e painéis que já existem e quem usa cada um"),
            ("medida", "pedir ao gestor como será medido o meu trabalho"),
            ("indicadores", "entender os principais indicadores do negócio: como cada um é calculado e quem decide com base nele"),
            ("acesso", "pedir acesso só de leitura aos dados e combinar os demais acessos com o gestor"),
            ("lgpd", "ler a política da empresa sobre dados pessoais (LGPD) e o que pode ou não ser compartilhado"),
            ("usuarios", "conversar com 3 pessoas que usam os relatórios e anotar o que falta, o que confunde e o que parece errado")),
           (("primeiro", "entregar o primeiro relatório ou painel pequeno, conferindo os números"),
            ("documentar", "documentar uma consulta SQL ou uma regra de cálculo ainda não escrita"),
            ("conferir", "conferir os números de um relatório importante com a fonte"),
            ("indicador", "escrever em poucas linhas como cada indicador do meu painel é calculado (fonte, filtro e fórmula)"),
            ("qualidade", "combinar com o dono dos dados o que fazer ao achar dado faltando ou repetido, sem corrigir por conta própria"),
            ("feedback", "pedir retorno a quem usa o painel e ajustar o que atrapalha a leitura"),
            ("pedidos", "organizar os pedidos de dados da área numa lista com prioridade combinada com o gestor")),
           (("analise", "propor uma análise que responda uma pergunta do negócio, com os números"),
            ("automatizar", "propor automatizar um relatório feito à mão e mostrar o tempo economizado"),
            ("checagem", "criar uma checagem simples da qualidade dos dados e avisar o dono"),
            ("apresentar", "apresentar um resultado à área em 10 minutos, dizendo o que os dados mostram e o que não provam"),
            ("paineis", "revisar quais painéis quase ninguém abre e propor ao gestor o que manter e o que aposentar"),
            ("ritmo", "medir quantos pedidos entreguei e quanto demoraram e conversar com o gestor sobre a meta"),
            ("proximos", "combinar com o gestor o que estudar nos próximos 90 dias (ferramenta de BI ou banco usado pela empresa)"))),
    _cargo("seguranca", "Segurança da informação (júnior)", "Ajudar a proteger a empresa: triar alertas, revisar acessos e orientar os usuários, sempre com autorização.",
           "as ferramentas de segurança",
           (("politica", "ler a política de segurança e o plano de resposta a incidentes"),
            ("medida", "pedir ao gestor como será medido o meu trabalho"),
            ("sistemas", "mapear os sistemas mais importantes e quem é o dono de cada um"),
            ("limites", "perguntar ao gestor o que eu não devo fazer sem autorização por escrito"),
            ("incidente", "acompanhar um analista experiente na triagem de alertas ou num incidente, só como observador"),
            ("ferramentas", "conhecer as ferramentas de segurança em uso (antivírus, e-mail, firewall e registros) e quem cuida de cada uma"),
            ("historico", "ler os últimos incidentes e relatórios de auditoria e anotar o que se repete")),
           (("triagem", "triar alertas simples, como um e-mail suspeito, seguindo o procedimento"),
            ("documentar", "documentar um procedimento de segurança que ainda não está escrito"),
            ("lista", "conferir só com leitura uma lista de verificação de segurança"),
            ("acessos", "ajudar a revisar quem tem acesso a um sistema e levar a lista ao dono, que decide"),
            ("atualizacao", "acompanhar uma atualização de segurança ou um teste de vulnerabilidades já planejado, como observador"),
            ("conscientizacao", "participar de um treinamento de conscientização dos usuários e anotar as dúvidas mais comuns"),
            ("feedback", "pedir ao gestor retorno sobre os meus registros e o jeito como passo um alerta adiante")),
           (("melhoria", "propor uma melhoria de baixo risco, com o problema e o ganho"),
            ("riscos", "listar os riscos que vi e levar ao gestor para ele priorizar"),
            ("phishing", "ajudar a preparar um simulado autorizado de e-mail falso (phishing)"),
            ("plano", "revisar se o plano de resposta a incidentes está claro e propor ajustes a quem é o dono dele"),
            ("resumo", "montar um resumo mensal de alertas e incidentes (quantos, de que tipo e quanto tempo levaram) para o gestor"),
            ("certificacao", "combinar com o gestor uma certificação de entrada para estudar (como Security+ ou similar) e marcar uma data"),
            ("proximos", "combinar com o gestor o que estudar e praticar nos próximos 90 dias"))),
)
_CARGOS = {c.id: c for c in CARGOS}
_ITENS = {i.id: (c, numero, i) for c in CARGOS for numero, itens in enumerate(c.fases, 1) for i in itens}
_PROPRIO = re.compile(r"^([a-z0-9]+)_([1-3])_p([1-3])$")

PERGUNTAS_AO_GESTOR = (
    "O que você espera que eu tenha entregue ao fim dos primeiros 30, 60 e 90 dias?",
    "Como o meu trabalho vai ser medido (prazos, qualidade, chamados ou entregas, outro indicador)?",
    "Com quem eu tiro dúvidas sobre cada sistema ou área, e qual é o melhor jeito de pedir ajuda?",
    "De quais acessos eu vou precisar, quem aprova cada um e o que eu só posso fazer com autorização?",
    "Que mudanças precisam de aviso ou de aprovação antes, e em quais horários elas podem acontecer?",
    "Como e com que frequência você prefere receber o meu retorno (conversa semanal, e-mail, relatório curto)?",
)
FECHO_DA_RESPOSTA = ("Antes de mexer em qualquer sistema, eu combino com o gestor o que posso fazer e de quais acessos preciso. "
                     "E ajusto o plano ao que a empresa mais precisa: " + PREENCHA + " (a prioridade da vaga) e " + PREENCHA + " ({da_empresa}).")


class ErroPlano(ValueError):
    """Erro de quem digitou (data que não existe, item grande demais, limite de itens): a janela e o celular mostram a explicação e deixam tentar de novo."""


def dia_de_hoje():
    return date.today()


# --- O que está no banco ---
def _estado():
    """Tudo que o plano guarda, numa leitura só: {chave sem o prefixo: valor}. Valor vazio (item tirado, data apagada) não aparece."""
    return {chave[len(PREFIXO):]: valor for chave, valor in cand_db.meta_com_prefixo(PREFIXO)}

def _numero_da_fase(fase):
    if not isinstance(fase, int) or isinstance(fase, bool) or not 1 <= fase <= len(FASES):
        raise ValueError(f"fase inválida: {str(fase)[:20]}")
    return fase

def cargo(id_do_cargo):
    if not isinstance(id_do_cargo, str) or id_do_cargo not in _CARGOS:  # Do celular pode vir qualquer coisa (até uma lista, que nem dá para procurar no dicionário)
        raise ValueError(f"cargo desconhecido: {str(id_do_cargo)[:30]}")
    return _CARGOS[id_do_cargo]

def cargo_atual():
    """O cargo escolhido; sem escolha (ou com um valor estranho no banco) vale o primeiro da lista."""
    return _CARGOS.get(_estado().get("cargo"), CARGOS[0])

def escolher_cargo(id_do_cargo):
    cand_db.meta_salvar(PREFIXO + "cargo", cargo(id_do_cargo).id)

def inicio():
    """A data de início guardada, ou None (sem data, ou valor ilegível no banco)."""
    try:
        return date.fromisoformat(_estado().get("inicio", ""))
    except ValueError:
        return None

def ler_data(texto, hoje=None):
    """A data escrita como 29/12/2026 (também 29/12/26, 29-12-2026, 29.12.2026 ou 2026-12-29). ErroPlano, com a explicação, se não der."""
    texto = linha_unica(texto)
    achou = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto)
    if achou:
        ano, mes, dia = map(int, achou.groups())
    else:
        achou = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})", texto)
        if not achou:
            raise ErroPlano(f"Não entendi a data “{texto}”. Escreva dia, mês e ano, como 29/12/2026." if texto else "Escreva a data de início, como 29/12/2026.")
        dia, mes, ano = map(int, achou.groups())
        ano += 2000 if ano < 100 else 0
    try:
        data = date(ano, mes, dia)
    except ValueError:
        raise ErroPlano(f"O dia {dia:02d}/{mes:02d}/{ano} não existe no calendário. Confira o dia e o mês.") from None
    hoje = hoje or dia_de_hoje()
    if abs((data - hoje).days) > 366:  # Quase sempre é o ano digitado errado
        raise ErroPlano(f"{data:%d/%m/%Y} está a mais de 1 ano de hoje ({hoje:%d/%m/%Y}). Confira o ano.")
    return data

def salvar_inicio(texto, hoje=None):
    """Guarda a data de início e a devolve. Texto vazio tira a data (o plano continua valendo, sem os dias). Erro de digitação: ErroPlano, sem gravar nada."""
    if not linha_unica(texto):
        cand_db.meta_salvar(PREFIXO + "inicio", "")
        return None
    data = ler_data(texto, hoje)
    cand_db.meta_salvar(PREFIXO + "inicio", data.isoformat())
    return data


# --- Em que fase você está ---
def _dias(n):
    return f"{n} dia" + ("" if n == 1 else "s")

def situacao(inicio_do_emprego, hoje=None):
    """Onde a pessoa está: {'estado', 'dia', 'fase', 'texto', 'fases'}. O dia 1 é o da data de início; as fases têm 30 dias corridos cada.
    Em 'fases' vai, para cada fase, {'numero', 'de', 'ate', 'faltam' (dias até o último dia dela; negativo se já passou), 'texto'}."""
    # shortcut: conta dias corridos (com fim de semana e feriado), não dias úteis; contar só os úteis se quem usa pedir
    hoje = hoje or dia_de_hoje()
    if inicio_do_emprego is None:
        return {"estado": SEM_DATA, "dia": None, "fase": None, "fases": [{"numero": f.numero, "de": None, "ate": None, "faltam": None, "texto": ""} for f in FASES],
                "texto": "Sem data de início: escreva quando o emprego começa e o app diz em que fase você está. O plano vale do mesmo jeito."}
    dia = (hoje - inicio_do_emprego).days + 1  # 0 ou menos: o emprego ainda não começou
    fases = []
    for f in FASES:
        de, ate = inicio_do_emprego + timedelta(days=f.primeiro - 1), inicio_do_emprego + timedelta(days=f.ultimo - 1)
        faltam = (ate - hoje).days
        para_o_fim = "hoje é o último dia" if faltam == 0 else ("falta 1 dia" if faltam == 1 else f"faltam {faltam} dias") + " para o fim"
        texto = f"terminou em {ate:%d/%m/%Y}" if faltam < 0 else f"começa em {de:%d/%m/%Y}; {para_o_fim}" if hoje < de else f"{para_o_fim} (até {ate:%d/%m/%Y})"
        fases.append({"numero": f.numero, "de": de, "ate": ate, "faltam": faltam, "texto": texto})
    if dia < 1:
        quando = "amanhã" if dia == 0 else f"em {_dias(1 - dia)}"
        return {"estado": ANTES, "dia": dia, "fase": None, "fases": fases,
                "texto": f"O emprego começa {quando} ({inicio_do_emprego:%d/%m/%Y}). Use o plano para a entrevista e para a primeira semana."}
    if dia > FASES[-1].ultimo:
        return {"estado": DEPOIS, "dia": dia, "fase": None, "fases": fases,
                "texto": f"Os 90 dias terminaram em {fases[-1]['ate']:%d/%m/%Y}. Combine com o gestor as metas dos próximos 90 dias."}
    atual = (dia - 1) // 30 + 1
    return {"estado": DURANTE, "dia": dia, "fase": atual, "fases": fases,
            "texto": f"Hoje é o dia {dia} de 90: você está na fase {atual} ({FASES[atual - 1].nome.lower()}); {fases[atual - 1]['texto']}."}


# --- O plano de quem usa ---
def plano(id_do_cargo=None):
    """O plano do cargo (o escolhido, sem outro pedido): uma lista de 3 fases, cada uma com os itens do cargo e depois os seus, como Linha."""
    estado = _estado()
    c = cargo(id_do_cargo) if id_do_cargo else _CARGOS.get(estado.get("cargo"), CARGOS[0])
    saida = []
    for numero, itens in enumerate(c.fases, 1):
        linhas = [Linha(i.id, numero, i.texto, False, estado.get("feito:" + i.id) == "1") for i in itens]
        for posicao in range(1, MAX_PROPRIOS + 1):
            texto = linha_unica(estado.get(f"proprio:{c.id}:{numero}:{posicao}"))[:MAX_TEXTO]
            if texto:
                id_do_item = f"{c.id}_{numero}_p{posicao}"
                linhas.append(Linha(id_do_item, numero, texto, True, estado.get("feito:" + id_do_item) == "1"))
        saida.append(linhas)
    return saida

def contagem(linhas):
    """(feitos, total) de uma lista de Linha."""
    return sum(1 for l in linhas if l.feito), len(linhas)

def item(id_do_item):
    """O item (do cargo ou seu) como Linha. Id que não existe, ou item seu que já foi tirado: ValueError."""
    if not isinstance(id_do_item, str):
        raise ValueError(f"item desconhecido: {str(id_do_item)[:40]}")
    if id_do_item in _ITENS:
        c, numero, i = _ITENS[id_do_item]
        return next(l for l in plano(c.id)[numero - 1] if l.id == i.id)
    achou = _PROPRIO.match(id_do_item)
    if achou and achou[1] in _CARGOS:
        for l in plano(achou[1])[int(achou[2]) - 1]:
            if l.id == id_do_item:
                return l
    raise ValueError(f"item desconhecido: {str(id_do_item)[:40]}")

def marcar(id_do_item, feito=True):
    """Guarda a marca de feito (ou desmarca) e devolve o item. Item que não existe: ValueError, sem gravar nada."""
    l = item(id_do_item)
    cand_db.meta_salvar(PREFIXO + "feito:" + l.id, "1" if feito else "0")
    return l._replace(feito=bool(feito))

def acrescentar(fase, texto, id_do_cargo=None):
    """Acrescenta um item seu na fase (até 3 por fase) do cargo escolhido e o devolve. Erro de digitação ou limite: ErroPlano, sem gravar nada."""
    numero = _numero_da_fase(fase)
    c = cargo(id_do_cargo) if id_do_cargo else cargo_atual()
    texto = linha_unica(texto)
    if not texto:
        raise ErroPlano("Escreva o item antes de acrescentar.")
    if len(texto) > MAX_TEXTO:
        raise ErroPlano(f"O item tem {len(texto)} letras e o máximo é {MAX_TEXTO}. Encurte {len(texto) - MAX_TEXTO}.")
    if any(l.texto.casefold() == texto.casefold() for l in plano(c.id)[numero - 1]):
        raise ErroPlano("Esse item já está nesta fase.")
    estado = _estado()
    livre = next((p for p in range(1, MAX_PROPRIOS + 1) if not estado.get(f"proprio:{c.id}:{numero}:{p}")), None)
    if livre is None:
        raise ErroPlano(f"Você já tem {MAX_PROPRIOS} itens seus na fase {numero}. Tire um para acrescentar outro.")
    id_do_item = f"{c.id}_{numero}_p{livre}"
    cand_db.meta_salvar(PREFIXO + "feito:" + id_do_item, "0")  # O lugar pode ter sido de um item tirado: o novo começa sem marca
    cand_db.meta_salvar(f"{PREFIXO}proprio:{c.id}:{numero}:{livre}", texto)
    return Linha(id_do_item, numero, texto, True, False)

def tirar(id_do_item):
    """Tira um item SEU (os do cargo não saem) e devolve o que foi tirado. Outro id, ou item que não existe: ValueError."""
    l = item(id_do_item)
    if not l.proprio:
        raise ValueError("só os itens que você acrescentou podem ser tirados")
    c, numero, posicao = _PROPRIO.match(l.id).groups()
    cand_db.meta_salvar(f"{PREFIXO}proprio:{c}:{numero}:{posicao}", "")
    cand_db.meta_salvar(PREFIXO + "feito:" + l.id, "0")
    return l


# --- Os textos para copiar ---
def _na_fala(texto):
    """O item dentro de uma frase falada: sem ponto no fim e, se começa com maiúscula comum (Estudar), com minúscula; sigla (SQL) fica como está."""
    texto = texto.strip().rstrip(".;,:!")
    return texto[:1].lower() + texto[1:] if texto[1:2].islower() else texto

def _sequencia(itens):
    return f"Eu vou {'; '.join(itens[:-1])}; e {itens[-1]}." if len(itens) > 1 else f"Eu vou {itens[0]}."

def _para_a_fala(linhas):
    """Até 3 itens da fase para a resposta: os seus antes dos do cargo, sem passar do teto de palavras (o primeiro entra sempre)."""
    # shortcut: quem escolhe é a ordem (seus primeiro, depois a do plano); deixar a pessoa escolher quais falar se isso fizer falta
    escolhidos, palavras = [], 0
    for l in [l for l in linhas if l.proprio] + [l for l in linhas if not l.proprio]:
        n = len(l.texto.split())
        if len(escolhidos) < 3 and (not escolhidos or palavras + n <= PALAVRAS_POR_FASE):
            escolhidos.append(l)
            palavras += n
    return escolhidos

def texto_entrevista(id_do_cargo=None):
    """A resposta de entrevista para 'o que você faria nos primeiros 90 dias?', em primeira pessoa, só com itens do plano (os seus primeiro) e
    com [preencha] onde só a empresa sabe. É um rascunho para você ler em voz alta e ajustar."""
    c = cargo(id_do_cargo) if id_do_cargo else cargo_atual()
    paragrafos = [f"{f.abertura} {_sequencia([_na_fala(l.texto) for l in _para_a_fala(linhas)])}" for f, linhas in zip(FASES, plano(c.id))]
    return "\n\n".join(paragrafos + [FECHO_DA_RESPOSTA.format(da_empresa=c.da_empresa)]) + "\n"

def texto_lista(id_do_cargo=None):
    """O plano em lista de texto simples (com [x] no que já foi feito) para mandar ao gestor."""
    c = cargo(id_do_cargo) if id_do_cargo else cargo_atual()
    data = inicio()
    linhas = [f"Plano dos meus primeiros 90 dias: {c.nome}"] + ([f"Início do emprego: {data:%d/%m/%Y}"] if data else [])
    for f, itens in zip(FASES, plano(c.id)):
        linhas += ["", f"Dias {f.primeiro} a {f.ultimo}: {f.nome.lower()}"] + [f"- [{'x' if l.feito else ' '}] {l.texto}" for l in itens]
    return "\n".join(linhas + ["", "Posso ajustar o plano ao que for mais importante para a equipe."]) + "\n"

def texto_perguntas():
    return "Perguntas para o meu gestor na primeira semana\n\n" + "\n".join(f"{n}. {p}" for n, p in enumerate(PERGUNTAS_AO_GESTOR, 1)) + "\n"

def segundos_de_fala(texto):
    """Quanto o texto leva falado, num ritmo calmo (uns 145 palavras por minuto)."""
    return round(len((texto or "").split()) / PALAVRAS_POR_SEGUNDO)

def pendencias(texto):
    """Quantos trechos do texto ainda estão com [preencha]."""
    return (texto or "").count(PREENCHA)
