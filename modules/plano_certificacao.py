"""Planejador de certificação de TI. Você escolhe uma certificação de entrada (ou um curso com certificado), diz a data da prova e quantas horas
por semana pode estudar; o app monta o plano semana a semana (as 2 últimas semanas ficam para revisão e simulados), diz se o tempo cabe e, conforme
você marca os tópicos, se está no ritmo. Sem IA e sem internet. Os exames mudam de versão: por isso o catálogo não traz código de exame, preço,
nota mínima, número de questões nem duração, e a tela manda conferir o guia de objetivos da versão atual no site oficial. No banco do app (só
neste computador) ficam a data da prova, as horas por semana, os tópicos marcados e o dia em que você marcou "passei"."""
from collections import namedtuple
from datetime import date, timedelta
from math import ceil
import re

import modules.candidaturas as cand_db

PREFIXO = "plano_certificacao:"
PARTES_RESERVADAS = ("prova", "horas", "inicio", "passei")  # Pedaços da chave que o app usa: nenhum tópico pode ter esse id
MIN_HORAS, MAX_HORAS, MAX_ANOS = 1, 40, 2
PREENCHA = "[preencha]"
FOLGA, APERTADO, NAO_CABE = "folga", "apertado", "nao_cabe"

AVISO_DA_PROVA = ("Os exames mudam de versão: confira o guia de objetivos da versão atual do exame no site oficial antes de pagar a prova. "
                  "As horas e os tópicos daqui são uma estimativa para quem começa do zero, não uma garantia de aprovação.")
AVISO_DO_CURSO = ("Os cursos mudam com o tempo: confira no site oficial do curso a lista atual de conteúdos e as condições antes de pagar. "
                  "As horas e os tópicos daqui são uma estimativa para quem começa do zero.")
DICA_CURRICULO = ("Ponha na parte de certificações e cursos do currículo, com o nome oficial, quem emitiu e o mês e o ano. Enquanto você não "
                  "passar, o modelo diz que está em preparação (troque o [preencha] pelo mês e o ano da prova): só escreva que tem a "
                  "certificação depois de passar.")

Certificacao = namedtuple("Certificacao", "id nome tem_prova para_quem topicos ordem gratis horas curriculo")
Topico = namedtuple("Topico", "id titulo")
Estado = namedtuple("Estado", "prova horas inicio passei feitos")
Semana = namedtuple("Semana", "numero inicio fim tipo topicos corpo texto")
Plano = namedtuple("Plano", "cert prova inicio horas_por_semana dias semanas semana_atual horas_disponiveis horas_min horas_max situacao aviso "
                            "sugestao_data semanas_do_plano prazos")
Ritmo = namedtuple("Ritmo", "previstos marcados atraso texto")
Visao = namedtuple("Visao", "cert estado plano ritmo prova_passou")


class ErroPlano(ValueError):
    """Entrada que a pessoa digitou e não dá para usar: a mensagem já vem explicada, em português, para ir direto para a tela."""


def _topicos(*pares):
    return tuple(Topico(*p) for p in pares)


# As horas são uma faixa honesta para quem começa do zero (varia muito de pessoa para pessoa). Nenhum texto daqui cita código de exame, preço,
# nota mínima, número de questões, duração ou endereço de site: a pessoa procura pelo nome oficial e confere a versão atual lá.
# shortcut: uma faixa de horas só por certificação e tópicos com o mesmo peso no plano; separar por nível de experiência se pedirem
CATALOGO = (
    Certificacao(
        "a_plus", "CompTIA A+", True,
        "Suporte técnico N1 (help desk), técnico de informática e manutenção de computadores. É uma das certificações mais conhecidas para "
        "quem está começando em suporte.",
        _topicos(("hardware", "Hardware: placa-mãe, memória, discos e fonte"), ("moveis", "Notebooks, celulares e tablets"),
                 ("rede_basica", "Redes básicas: cabos, Wi-Fi e endereços IP"), ("impressoras", "Impressoras e outros periféricos"),
                 ("virtualizacao", "Virtualização e nuvem (conceitos)"), ("sistemas", "Sistemas operacionais: Windows, Linux e macOS"),
                 ("seguranca", "Segurança: ameaças, proteção e boas práticas"), ("problemas", "Solução de problemas, passo a passo"),
                 ("procedimentos", "Atendimento, documentação e conduta profissional")),
        "Não pede nenhuma certificação antes. Depois dela, o caminho mais comum é a Network+ (redes) e, em seguida, a Security+ (segurança) ou a "
        "Linux Essentials. A A+ é feita em duas provas: use no plano a data da última.",
        "O guia de objetivos do exame é um arquivo gratuito que a própria CompTIA publica (procure pelo nome da certificação junto com exam "
        "objectives). Para estudar sem gastar: videoaulas completas de canais de TI, em português e em inglês; anotações suas a partir do guia; e "
        "prática no seu computador (se tiver um computador velho, abra e reconheça as peças; explore o gerenciador de dispositivos e as "
        "configurações do Windows que você já usa; instale uma distribuição Linux numa máquina virtual). Simulados gratuitos servem para testar "
        "o que você aprendeu, não para decorar respostas.",
        (120, 200), "CompTIA A+"),
    Certificacao(
        "network_plus", "CompTIA Network+", True,
        "Suporte técnico N2, técnico de redes e analista de infraestrutura júnior. Mostra que você entende como a rede funciona, e não só "
        "como usá-la.",
        _topicos(("osi", "Modelo OSI e conceitos de redes"), ("ip", "Endereços IP e sub-redes"), ("protocolos", "Portas e protocolos (DNS, DHCP, HTTP...)"),
                 ("equipamentos", "Equipamentos: switch, roteador e firewall"), ("wifi_cabos", "Wi-Fi e cabeamento"),
                 ("implantacao", "Implantação: VLANs, rotas e configuração"), ("operacoes", "Operação: monitoramento, documentação e continuidade"),
                 ("seguranca", "Segurança de redes: ataques comuns e proteção"), ("diagnostico", "Diagnóstico de problemas de rede")),
        "Nada é obrigatório, mas ajuda ter a base da A+ (computadores e o básico de rede). Depois dela, a Security+ é o passo seguinte mais "
        "comum; para seguir em redes, muita gente vai depois para certificações de roteadores e switches, como a CCNA.",
        "O guia de objetivos gratuito da CompTIA e videoaulas completas de redes (há muitas em português). Para praticar: use os comandos de rede "
        "do seu computador (ping, ipconfig e tracert no Windows) e um simulador de redes gratuito, como o Cisco Packet Tracer (pede um cadastro "
        "gratuito). Desenhe à mão o caminho de um pacote até um site: se você consegue explicar, aprendeu.",
        (100, 170), "CompTIA Network+"),
    Certificacao(
        "security_plus", "CompTIA Security+", True,
        "Analista de segurança júnior, suporte e infraestrutura com foco em segurança e quem quer entrar na área. Aparece em muitas vagas de "
        "segurança como diferencial.",
        _topicos(("conceitos", "Conceitos gerais de segurança e tipos de controle"), ("ameacas", "Ameaças, ataques e vulnerabilidades"),
                 ("criptografia", "Criptografia e certificados digitais"), ("identidade", "Identidade e acesso: senhas, MFA e permissões"),
                 ("arquitetura", "Arquitetura segura: redes, nuvem e dispositivos"), ("dados", "Proteção de dados e das aplicações"),
                 ("operacoes", "Operações de segurança e resposta a incidentes"), ("riscos", "Riscos, políticas, auditoria e conformidade")),
        "Funciona melhor depois de uma base de redes e de suporte (a Network+ ou o mesmo conhecimento): sem ela, os tópicos de rede e de "
        "sistemas ficam bem mais difíceis. Não é obrigatório. Depois dela, escolha a especialização pela vaga que você quer (por exemplo, "
        "nuvem ou análise de incidentes).",
        "O guia de objetivos gratuito da CompTIA, videoaulas completas e resumos por tópico. Pratique em máquinas virtuais suas e nunca teste "
        "ataques em sistemas de terceiros. Para cada tópico, crie um exemplo do dia a dia: como um golpe de phishing acontece e quais controles "
        "o impediriam.",
        (130, 220), "CompTIA Security+"),
    Certificacao(
        "lpi_linux_essentials", "LPI Linux Essentials", True,
        "Suporte técnico, estágio e júnior em infraestrutura, quem vai lidar com servidores ou nuvem e quem quer perder o medo do terminal. É a "
        "porta de entrada do mundo Linux.",
        _topicos(("comunidade", "O mundo Linux: distribuições, software livre e licenças"),
                 ("terminal", "Primeiros passos no terminal: comandos, ajuda e pastas"), ("arquivos", "Criar, copiar, mover e apagar arquivos"),
                 ("texto", "Compactar arquivos, buscar texto e fazer scripts simples"),
                 ("sistema", "Hardware, onde ficam os dados e o Linux na rede"), ("permissoes", "Usuários, grupos e permissões de arquivos")),
        "Não pede nada antes. É um bom primeiro passo antes de certificações de Linux mais avançadas (a LPIC-1, do mesmo instituto, é o "
        "caminho natural) e ajuda nas de nuvem e de segurança.",
        "O LPI publica o guia de objetivos gratuito e existe material de estudo aberto, em português e em inglês. O melhor treino é usar: instale "
        "uma distribuição Linux numa máquina virtual (ou o Linux dentro do Windows, o WSL) e repita os comandos todo dia, em vez de só ler.",
        (40, 80), "LPI Linux Essentials"),
    Certificacao(
        "itil4_foundation", "ITIL 4 Foundation", True,
        "Help desk, central de serviços, analista de suporte e gestão de serviços de TI. Aparece com frequência em vagas de atendimento de "
        "empresas maiores.",
        _topicos(("conceitos", "Conceitos-chave: serviço, valor, cliente e usuário"), ("dimensoes", "As quatro dimensões da gestão de serviços"),
                 ("sistema_valor", "Sistema de valor do serviço e cadeia de valor"), ("principios", "Os princípios orientadores"),
                 ("melhoria", "Melhoria contínua"), ("atendimento", "Atendimento: central de serviços, incidentes e requisições"),
                 ("gestao", "Gestão: problemas, mudanças e níveis de serviço")),
        "Não pede nada antes e quase não tem parte técnica: é a teoria de como organizar o atendimento de TI. Combina com a A+ ou com o curso do "
        "Google: uma mostra que você sabe consertar, a outra que você sabe organizar o atendimento. Confira qual versão do ITIL está valendo.",
        "O material oficial costuma ser pago. Para estudar sem gastar: resumos e videoaulas gratuitos em português, conferindo sempre se são da "
        "versão atual. Treine ligando cada prática a um chamado real que você já viu: o que seria o incidente, o problema e a mudança?",
        (20, 40), "ITIL 4 Foundation"),
    Certificacao(
        "az900", "Microsoft Azure Fundamentals (AZ-900)", True,
        "Suporte e infraestrutura que vão lidar com nuvem, quem quer entrar na área de nuvem e qualquer pessoa de TI que precisa entender o "
        "vocabulário. Não exige programar.",
        _topicos(("conceitos", "Conceitos de nuvem: IaaS, PaaS e SaaS"), ("beneficios", "Benefícios da nuvem: escala, disponibilidade e pagar pelo uso"),
                 ("arquitetura", "Arquitetura do Azure: regiões, zonas e grupos de recursos"),
                 ("servicos", "Serviços de computação, rede e armazenamento"), ("identidade", "Identidade, acesso e segurança"),
                 ("custos", "Custos, preços e acordos de nível de serviço"),
                 ("governanca", "Gerenciamento e governança: portal, políticas e monitoramento")),
        "Não exige certificação antes. É a mais leve das certificações de nuvem; a AWS Cloud Practitioner é a parecida do outro lado. Escolha a "
        "nuvem que mais aparece nas vagas da sua região e, depois dela, avance para uma certificação de nível seguinte da mesma empresa.",
        "A Microsoft oferece um caminho de estudo gratuito na plataforma Microsoft Learn (procure pelo nome oficial do exame) e costuma ter uma "
        "conta de teste gratuita do Azure para praticar: leia as condições e desligue tudo o que criar, para não ser cobrado. Faça as práticas "
        "guiadas do próprio caminho de estudo.",
        (30, 60), "Microsoft Certified: Azure Fundamentals"),
    Certificacao(
        "aws_ccp", "AWS Certified Cloud Practitioner", True,
        "Quem quer entrar em nuvem, suporte e infraestrutura que vão lidar com a AWS e profissionais de áreas não técnicas (vendas, gestão) "
        "que precisam entender o básico.",
        _topicos(("conceitos", "Conceitos de nuvem e vantagens da AWS"),
                 ("arquitetura", "Regiões, zonas de disponibilidade e boas práticas de arquitetura"),
                 ("responsabilidade", "Segurança e o modelo de responsabilidade compartilhada"), ("acesso", "Identidade e acesso (IAM) e conformidade"),
                 ("computacao", "Computação: máquinas virtuais, contêineres e funções"), ("dados", "Armazenamento e bancos de dados"),
                 ("redes", "Redes e entrega de conteúdo"), ("custos", "Preços, faturamento e suporte")),
        "Não exige nada antes. Fica melhor depois de uma base de redes e de sistemas. Depois dela, o caminho comum é uma certificação de nível "
        "seguinte da AWS (administrador, arquiteto ou desenvolvedor), conforme a vaga que você quer.",
        "A AWS oferece cursos digitais gratuitos de fundamentos na plataforma AWS Skill Builder (procure pelo nome oficial da certificação) e "
        "uma camada gratuita de contas para praticar: leia as condições e desligue tudo o que criar, para não ser cobrado. O guia do exame é "
        "público no site oficial.",
        (40, 70), "AWS Certified Cloud Practitioner"),
    Certificacao(
        "google_suporte", "Certificado Profissional de Suporte de TI do Google", False,
        "Quem está começando do zero em suporte de TI: o curso não pede experiência e ensina do atendimento ao usuário até redes, sistemas e "
        "segurança.",
        _topicos(("fundamentos", "Fundamentos do suporte técnico"), ("computador", "Computador por dentro: hardware, sistemas e programas"),
                 ("atendimento", "Atendimento ao usuário e solução de problemas"), ("redes", "Redes: camadas, endereços IP e DNS"),
                 ("sistemas", "Sistemas operacionais: Windows e Linux"), ("administracao", "Administração de sistemas e serviços de infraestrutura"),
                 ("seguranca", "Segurança: criptografia, autenticação e defesa")),
        "É um bom primeiro passo antes da A+ ou da Network+, porque cobre muita coisa em comum, de forma guiada e com atividades. Depois dele, "
        "monte projetos para o portfólio e escolha uma certificação de prova (A+, Linux Essentials ou de nuvem) conforme as vagas que você quer.",
        "O curso é feito numa plataforma de cursos online e não tem uma prova de certificação à parte: o certificado vem ao concluir os cursos, "
        "com os testes e as atividades de cada um. A plataforma pode ter período de teste e ajuda financeira, e as condições mudam: veja na "
        "página oficial do curso o que vale hoje. Estude pelas aulas, mas pare para praticar no seu computador o que elas ensinam.",
        (180, 260), "Certificado Profissional de Suporte de TI do Google"),
)
_POR_ID = {c.id: c for c in CATALOGO}


def certificacao(cert_id):
    achou = _POR_ID.get(cert_id) if isinstance(cert_id, str) else None
    if achou is None:
        raise ValueError(f"certificação desconhecida: {str(cert_id)[:40]}")
    return achou


def dia_de_hoje():
    return date.today()  # Os testes trocam esta função para o plano não depender do dia em que rodam


def aviso_de(cert):
    return AVISO_DA_PROVA if cert.tem_prova else AVISO_DO_CURSO


# --- O que a pessoa digita ---
_DATA = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})")
_HORAS = re.compile(r"(\d{1,3})\s*(?:h|horas?)?", re.I)


def _mais_anos(dia, anos):
    try:
        return dia.replace(year=dia.year + anos)
    except ValueError:  # 29 de fevereiro cai em 28 num ano que não é bissexto
        return dia.replace(year=dia.year + anos, day=28)


def ler_data(texto, hoje=None):
    """A data digitada como dia/mês/ano (15/03/2027). Tem que ser depois de hoje e a no máximo 2 anos daqui; senão ErroPlano, com o motivo."""
    hoje = hoje or dia_de_hoje()
    achou = _DATA.fullmatch(str(texto or "").strip())
    try:
        dia = date(int(achou[3]), int(achou[2]), int(achou[1])) if achou else None
    except ValueError:  # 31/02 e parecidos
        dia = None
    if dia is None:
        raise ErroPlano("Escreva a data como dia/mês/ano, por exemplo 15/03/2027 (um dia que existe no calendário).")
    if dia <= hoje:
        raise ErroPlano("A data precisa ser depois de hoje: escolha o dia da prova (ou o prazo para terminar o curso).")
    limite = _mais_anos(hoje, MAX_ANOS)
    if dia > limite:
        raise ErroPlano(f"A data está longe demais: o plano vai até {limite:%d/%m/%Y} (no máximo {MAX_ANOS} anos). Escolha uma data mais perto.")
    return dia


def ler_horas(texto):
    """As horas por semana, um número inteiro de 1 a 40 (aceita '10' ou '10 h'); senão ErroPlano."""
    achou = _HORAS.fullmatch(str(texto or "").strip())
    if not achou or not MIN_HORAS <= int(achou[1]) <= MAX_HORAS:
        raise ErroPlano(f"Escreva quantas horas por semana você consegue estudar: um número inteiro de {MIN_HORAS} a {MAX_HORAS}.")
    return int(achou[1])


# --- O plano (função pura: não mexe no banco) ---
_REVISAR = ("revisar tudo e refazer as atividades em que você foi pior", "revisar os tópicos em que você mais erra e fazer simulados completos")
_SEMANA_FINAL = ("terminar o que falta, revisar e conferir se todos os cursos estão concluídos",
                 "fazer os últimos simulados e uma revisão leve; descansar e conferir o local, o horário e os documentos da prova")
_DIA_FINAL = ("O prazo que você escolheu é {:%d/%m/%Y}", "A prova é em {:%d/%m/%Y}")
_USAR_O_QUE_SOBRA = ("revisar e refazer as atividades", "revisar e fazer simulados")


def _lista(titulos):
    """«A», «B» e «C»: os títulos entre aspas, para não confundir com o 'e' que já existe dentro de alguns."""
    itens = [f"«{t}»" for t in titulos]
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def _sugestoes(maximo, dias, horas, hoje, alvo):
    """Quando o tempo não cabe: estudar mais horas por semana e/ou adiar a data, só dentro dos limites do app. Devolve (frases, data nova ou None)."""
    frases, nova = [], hoje + timedelta(weeks=ceil(maximo / horas))
    por_semana = ceil(maximo * 7 / max(dias, 1))
    if horas < por_semana <= MAX_HORAS:
        frases.append(f"estudar {por_semana} h por semana")
    if nova <= _mais_anos(hoje, MAX_ANOS):
        frases.append(f"adiar {alvo} para {nova:%d/%m/%Y}, mantendo {horas} h por semana")
    else:
        nova = None
    return frases, nova


def _encaixe(cert, dias, horas, hoje, feitos):
    """Cabe ou não: as horas que sobram até a data contra a faixa estimada para o que ainda falta (proporcional aos tópicos não marcados)."""
    faltam = sum(t.id not in feitos for t in cert.topicos)
    minimo, maximo = (ceil(h * faltam / len(cert.topicos)) for h in cert.horas)
    disponiveis = dias * horas // 7
    alvo = "a prova" if cert.tem_prova else "o prazo"
    if not faltam:
        return FOLGA, disponiveis, minimo, maximo, f"Você já marcou todos os tópicos: use o tempo que sobra para {_USAR_O_QUE_SOBRA[cert.tem_prova]}.", None
    faixa = f"{minimo} a {maximo} h"
    if disponiveis >= maximo:
        return FOLGA, disponiveis, minimo, maximo, f"Cabe com folga: são {disponiveis} h de estudo até {alvo} e o estimado para o que falta é de {faixa}.", None
    if disponiveis >= minimo:
        return (APERTADO, disponiveis, minimo, maximo, f"Cabe, mas apertado: são {disponiveis} h de estudo até {alvo} e o estimado para o que falta é "
                f"de {faixa}. Se você ainda não tem base, procure estudar um pouco mais por semana.", None)
    frases, nova = _sugestoes(maximo, dias, horas, hoje, alvo)
    caminho = ("o mais seguro, para ficar com folga, é " + " ou ".join(frases) + ".") if frases else (
        "o mais seguro é estudar mais horas por semana ou começar por uma certificação mais curta.")
    return (NAO_CABE, disponiveis, minimo, maximo, f"Com {disponiveis} h de estudo até {alvo}, o plano fica abaixo da faixa estimada ({faixa} para o que "
            f"falta). Se você já tem alguma base, ainda pode dar certo; se não, {caminho} Adiar não é desistir: é escolher o dia em que você chega bem.", nova)


def montar_plano(cert_id, prova, horas_por_semana, hoje=None, inicio=None, feitos=()):
    """O plano até `prova` (um date): semanas, horas, se cabe e os tópicos de cada semana, em ordem. O plano começa em `inicio` (o dia em que a data
    foi guardada; sem ele, hoje). Os tópicos entram espalhados por igual nas semanas de estudo; as 2 últimas semanas são de revisão e simulados (só a
    última se faltam menos de 4 semanas, nenhuma se falta 1). `feitos` são os tópicos já marcados: o que falta estudar diminui a faixa de horas."""
    cert = certificacao(cert_id)
    hoje = hoje or dia_de_hoje()
    inicio = min(inicio or hoje, hoje)
    if isinstance(horas_por_semana, bool) or not isinstance(horas_por_semana, int) or not MIN_HORAS <= horas_por_semana <= MAX_HORAS:
        raise ErroPlano(f"As horas por semana vão de {MIN_HORAS} a {MAX_HORAS}.")
    if prova < hoje:
        raise ErroPlano("A data da prova já passou.")
    dias = (prova - hoje).days
    semanas = max(1, ceil((prova - inicio).days / 7))
    revisao = 0 if semanas == 1 else 1 if semanas <= 3 else 2
    estudo, n = semanas - revisao, len(cert.topicos)
    entra = [i * estudo // n for i in range(n)]  # A semana (de 0 em diante) em que cada tópico entra
    sai = [max(entra[i], entra[i + 1] - 1) if i + 1 < n else estudo - 1 for i in range(n)]  # E a última em que ele ainda é o assunto
    prazos = {t.id: sai[i] + 1 for i, t in enumerate(cert.topicos)}  # Número da semana em que cada tópico deve estar pronto
    semanas_do_plano, ultimo = [], None
    for k in range(semanas):
        ini = inicio + timedelta(days=7 * k)
        fim = prova if k == semanas - 1 else ini + timedelta(days=6)
        novos = tuple(t for i, t in enumerate(cert.topicos) if k < estudo and entra[i] == k)
        if novos:
            ultimo = novos[-1]
            corpo = "estudar " + _lista(t.titulo for t in novos)
        elif k < estudo:
            corpo = f"continuar «{ultimo.titulo}»: reler as anotações e fazer exercícios"
        else:
            corpo = _SEMANA_FINAL[cert.tem_prova] if k == semanas - 1 else _REVISAR[cert.tem_prova]
        if k == semanas - 1:
            corpo += ". " + _DIA_FINAL[cert.tem_prova].format(prova)
        semanas_do_plano.append(Semana(k + 1, ini, fim, "estudo" if k < estudo else "revisao", tuple(t.id for t in novos), corpo,
                                       f"Semana {k + 1} ({ini:%d/%m} a {fim:%d/%m}): {corpo}."))
    situacao, disponiveis, minimo, maximo, aviso, nova = _encaixe(cert, dias, horas_por_semana, hoje, set(feitos))
    return Plano(cert, prova, inicio, horas_por_semana, dias, semanas, min(semanas, (hoje - inicio).days // 7 + 1), disponiveis, minimo, maximo,
                 situacao, aviso, nova, tuple(semanas_do_plano), prazos)


def ritmo(plano, feitos):
    """Compara o que você marcou com o que o plano previa até agora (os tópicos cujo prazo, o fim da semana, já passou)."""
    previstos = sum(prazo < plano.semana_atual for prazo in plano.prazos.values())
    marcados = len(set(feitos) & set(plano.prazos))
    atraso = max(0, previstos - marcados)
    if marcados == len(plano.prazos):
        texto = f"✔ Todos os tópicos marcados: use o tempo que sobra para {_USAR_O_QUE_SOBRA[plano.cert.tem_prova]}."
    elif atraso:
        texto = (f"Atrasado em {atraso} tópico{'s' if atraso > 1 else ''}: o plano previa {previstos} até agora e você marcou {marcados}. Use as "
                 "horas desta semana para recuperar ou, se não der, adie a data.")
    else:
        texto = f"No ritmo: {marcados} de {len(plano.prazos)} tópicos marcados e o plano previa {previstos} até agora." + (
            " Você está adiantado." if marcados > previstos else "")
    return Ritmo(previstos, marcados, atraso, texto)


def texto_da_semana(plano):
    """A semana de hoje e, se houver, a seguinte."""
    atual = plano.semanas_do_plano[plano.semana_atual - 1]
    linhas = [f"Esta semana (semana {atual.numero} de {plano.semanas}, de {atual.inicio:%d/%m} a {atual.fim:%d/%m}): {atual.corpo}."]
    if atual.numero < plano.semanas:
        linhas.append(f"Na semana que vem: {plano.semanas_do_plano[atual.numero].corpo}.")
    return "\n".join(linhas)


def texto_do_plano(plano):
    """O plano inteiro, para ler ou copiar."""
    alvo = "prova" if plano.cert.tem_prova else "prazo"
    cabecalho = f"Plano para {plano.cert.nome}: {alvo} em {plano.prova:%d/%m/%Y}, {plano.horas_por_semana} h por semana, {plano.semanas} semana(s)."
    return "\n".join([cabecalho, "", *(s.texto for s in plano.semanas_do_plano), "", aviso_de(plano.cert)])


def linhas_do_plano(plano):
    """(semana, período, o que fazer) de cada semana, para uma tabela."""
    return [(str(s.numero), f"{s.inicio:%d/%m} a {s.fim:%d/%m}", s.corpo) for s in plano.semanas_do_plano]


# --- O que fica no banco do app ---
def _chave(cert_id, parte):
    return f"{PREFIXO}{cert_id}:{parte}"


def _data_guardada(valor):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):  # Valor estranho no banco: é como se nunca tivesse sido guardado
        return None


def _horas_guardadas(valor):
    try:
        horas = int(valor)
    except (TypeError, ValueError):
        return None
    return horas if MIN_HORAS <= horas <= MAX_HORAS else None


def estado(cert_id):
    """O que está guardado desta certificação: data da prova, horas, dia em que o plano começou, dia do 'passei' e os tópicos marcados."""
    cert = certificacao(cert_id)
    prefixo = _chave(cert.id, "")
    guardado = {c[len(prefixo):]: v for c, v in cand_db.meta_com_prefixo(prefixo) if c.startswith(prefixo)}  # O LIKE do banco trata o _ como curinga
    return Estado(_data_guardada(guardado.get("prova")), _horas_guardadas(guardado.get("horas")), _data_guardada(guardado.get("inicio")),
                  _data_guardada(guardado.get("passei")), frozenset(t.id for t in cert.topicos if guardado.get(t.id) == "1"))


def salvar_plano(cert_id, data_texto, horas_texto, hoje=None):
    """Confere a data e as horas digitadas (ErroPlano, sem gravar nada, se alguma não serve) e guarda as duas. O plano começa hoje; mudar só as
    horas não recomeça a contagem, mas mudar a data sim. Devolve o estado novo."""
    certificacao(cert_id)
    hoje = hoje or dia_de_hoje()
    prova, horas = ler_data(data_texto, hoje), ler_horas(horas_texto)
    antes = estado(cert_id)
    cand_db.meta_salvar(_chave(cert_id, "prova"), prova.isoformat())
    cand_db.meta_salvar(_chave(cert_id, "horas"), horas)
    if antes.prova != prova or antes.inicio is None:
        cand_db.meta_salvar(_chave(cert_id, "inicio"), hoje.isoformat())
    return estado(cert_id)


def marcar_topico(cert_id, topico_id, marcado=True):
    """Guarda a caixinha do tópico. Tópico que não existe levanta ValueError sem gravar nada."""
    cert = certificacao(cert_id)
    if not isinstance(topico_id, str) or topico_id not in {t.id for t in cert.topicos}:
        raise ValueError(f"tópico desconhecido: {str(topico_id)[:40]}")
    cand_db.meta_salvar(_chave(cert_id, topico_id), "1" if marcado else "0")


def marcar_passei(cert_id, passou=True, hoje=None):
    """Guarda o dia em que você marcou que passou (marcar de novo não muda o dia) ou, com passou=False, tira a marca."""
    certificacao(cert_id)
    if passou and estado(cert_id).passei:
        return
    cand_db.meta_salvar(_chave(cert_id, "passei"), (hoje or dia_de_hoje()).isoformat() if passou else "")


def modelo_curriculo(cert_id, passei=None):
    """A linha para o currículo. Antes do 'passei' ela diz que está em preparação e deixa [preencha] na data: nunca afirma que você tem a certificação.
    Com o dia do 'passei' (um date), diz que foi obtida, no mês e ano dele."""
    cert = certificacao(cert_id)
    if passei is None:
        quando = "prova prevista para" if cert.tem_prova else "conclusão prevista para"
        return f"{cert.curriculo} (em preparação; {quando} {PREENCHA})"
    return f"{cert.curriculo} ({'certificação obtida' if cert.tem_prova else 'curso concluído'} em {passei:%m/%Y})"


def resumo(cert_id, hoje=None):
    """Uma linha para a lista: onde você está nesta certificação."""
    cert, e, hoje = certificacao(cert_id), estado(cert_id), hoje or dia_de_hoje()
    if e.passei:
        return f"🎉 Passei em {e.passei:%d/%m/%Y}"
    partes = [f"{len(e.feitos)} de {len(cert.topicos)} tópicos"]
    if e.prova:
        partes.append(("prova em " if cert.tem_prova else "prazo em ") + f"{e.prova:%d/%m/%Y}" + (" (já passou)" if e.prova < hoje else ""))
    return " · ".join(partes)


def visao(cert_id, hoje=None):
    """Tudo que uma tela precisa desta certificação: o estado guardado e, se há data e horas e a prova ainda não passou, o plano e o ritmo."""
    cert, e, hoje = certificacao(cert_id), estado(cert_id), hoje or dia_de_hoje()
    if e.passei or not (e.prova and e.horas):
        return Visao(cert, e, None, None, False)
    if e.prova < hoje:
        return Visao(cert, e, None, None, True)
    plano = montar_plano(cert_id, e.prova, e.horas, hoje, e.inicio, e.feitos)
    return Visao(cert, e, plano, ritmo(plano, e.feitos), False)
