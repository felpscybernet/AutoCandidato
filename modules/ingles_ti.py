"""Inglês para TI: cartões de vocabulário técnico (dia a dia, suporte, desenvolvimento, redes e nuvem, reuniões e e-mail) e perguntas de
entrevista em inglês, cada uma com um esqueleto de resposta para você completar com a sua história (o app nunca inventa experiência).
Repetição espaçada: errou, volta hoje; acertou, volta em 1, 3, 7 e 14 dias. Sem IA e sem internet; o progresso fica no banco (meta),
só neste computador."""
import json
from datetime import date, datetime, timedelta

import modules.candidaturas as cand_db

CHAVE = "ingles_ti:cartoes"  # Um JSON só com o estado de todos os cartões: {termo: {caixa, volta, ultima, primeira}}
DIAS_ENTRE_REVISOES = (0, 1, 3, 7, 14)  # Pela caixa em que o cartão está (errou = caixa 0, volta hoje)
CAIXA_APRENDIDO = 3  # Acertou 3 vezes seguidas: o cartão só volta daqui a 7 dias ou mais
LIMITE_POR_DIA = 10  # Cartões diferentes por dia
NOVOS_POR_DIA = 5

# categoria -> [(termo em inglês, significado em português, exemplo em inglês simples)]. O id do cartão é o próprio termo.
# shortcut: corrigir a grafia de um termo faz o cartão voltar como novo; trocar por ids fixos se o conteúdo passar a ser revisado com frequência.
_VOCABULARIO = {
    "Dia a dia no trabalho": [
        ("deadline", "prazo final para entregar algo", "The deadline for this project is Friday."),
        ("workload", "quantidade de trabalho que você tem para fazer", "My workload is heavy this week."),
        ("shift", "turno de trabalho", "I work the night shift on weekends."),
        ("on call", "de plantão (disponível para ser chamado fora do horário)", "I am on call this weekend."),
        ("overtime", "hora extra", "I worked two hours of overtime yesterday."),
        ("full-time", "período integral", "This is a full-time job."),
        ("part-time", "meio período", "She has a part-time job at a school."),
        ("freelance", "trabalho autônomo, feito por projeto", "I do freelance work on weekends."),
        ("remote work", "trabalho remoto, feito a distância", "I like remote work because I save travel time."),
        ("onboarding", "integração de quem acabou de entrar na empresa", "My onboarding takes two weeks."),
        ("coworker", "colega de trabalho", "My coworker helped me with the report."),
        ("manager", "gerente, gestor ou chefe", "My manager reviews my work every Friday."),
        ("benefits", "benefícios da vaga (plano de saúde, vale-refeição...)", "The job offers health insurance and other benefits."),
        ("requirements", "requisitos da vaga", "Please read the job requirements before you apply."),
        ("apply for", "candidatar-se a (uma vaga)", "I want to apply for this position."),
        ("hire", "contratar", "The company wants to hire two analysts."),
        ("notice period", "aviso prévio", "My notice period is thirty days."),
        ("feedback", "retorno sobre o seu trabalho", "My manager gave me good feedback."),
    ],
    "Suporte e atendimento": [
        ("help desk", "central de suporte técnico para os usuários", "The help desk answers calls from all users."),
        ("ticket", "chamado (registro de um pedido de ajuda)", "I opened a ticket for the printer problem."),
        ("issue", "problema", "Can you describe the issue?"),
        ("troubleshooting", "investigar e resolver problemas", "Network troubleshooting needs patience."),
        ("workaround", "solução provisória, um jeito de contornar o problema", "There is a workaround until we fix it."),
        ("escalate", "passar o chamado para um nível acima", "I escalated the ticket to level 2."),
        ("root cause", "causa raiz, a origem do problema", "We found the root cause of the failure."),
        ("outage", "queda do serviço, que fica fora do ar", "The outage lasted two hours."),
        ("reset", "redefinir (senha ou configuração)", "I will reset your password now."),
        ("update", "atualizar; atualização", "Please restart your computer after the update."),
        ("upgrade", "trocar por uma versão melhor ou mais nova", "We will upgrade all the computers next month."),
        ("log in", "entrar no sistema (fazer login)", "I can't log in to my account."),
        ("freeze", "travar (a tela ou o programa)", "My computer freezes when I open many tabs."),
        ("crash", "fechar sozinho ou falhar de repente", "The app crashes when I click Save."),
        ("permission", "permissão de acesso", "You don't have permission to open this folder."),
        ("error message", "mensagem de erro", "What does the error message say?"),
        ("customer service", "atendimento ao cliente", "She works in customer service."),
        ("SLA", "acordo de nível de serviço (prazos de atendimento)", "The SLA says we must reply in four hours."),
        ("incident", "incidente, algo que interrompe ou piora um serviço", "We opened an incident for the email failure."),
    ],
    "Desenvolvimento": [
        ("bug", "erro no código", "I found a bug in the login page."),
        ("fix", "corrigir; correção", "I fixed the bug yesterday."),
        ("feature", "funcionalidade do sistema", "We are adding a new feature."),
        ("release", "lançamento de uma versão", "The release is planned for Monday."),
        ("deploy", "publicar o sistema no ambiente real", "We deploy the new version at night."),
        ("commit", "registrar uma mudança no Git", "I made a commit with the fix."),
        ("branch", "ramificação do código no Git", "I created a new branch for this task."),
        ("merge", "juntar mudanças de código", "I will merge my branch after the review."),
        ("pull request", "pedido para revisar e juntar o seu código", "I opened a pull request for the new feature."),
        ("code review", "revisão do código por colegas", "She did a code review of my changes."),
        ("repository", "repositório, onde o código fica guardado", "The code is in the company repository."),
        ("library", "biblioteca de código pronto (falso cognato: não é livraria)", "This library helps us read PDF files."),
        ("framework", "estrutura pronta para criar sistemas", "Django is a Python framework."),
        ("database", "banco de dados", "The data is stored in a database."),
        ("query", "consulta feita ao banco de dados", "This query returns all active users."),
        ("API", "interface que deixa um sistema falar com outro", "Our app uses an API to get the data."),
        ("front end", "parte do sistema que o usuário vê", "She works on the front end of the site."),
        ("back end", "parte do sistema que roda no servidor", "He works on the back end of the app."),
        ("debug", "procurar e corrigir erros no código", "I need to debug this function."),
        ("documentation", "documentação", "The documentation explains how to install it."),
        ("production", "ambiente real, usado pelos clientes", "The error only happens in production."),
        ("unit test", "teste automático de um pedaço pequeno do código", "I wrote a unit test for this function."),
    ],
    "Redes e nuvem": [
        ("router", "roteador", "Please restart the router."),
        ("switch", "equipamento que liga os computadores de uma rede", "The switch connects all the computers on this floor."),
        ("firewall", "proteção que controla o que entra e sai da rede", "The firewall blocks this port."),
        ("VPN", "conexão segura e privada pela internet", "Please connect to the VPN first."),
        ("bandwidth", "largura de banda, a capacidade da conexão", "We need more bandwidth for video calls."),
        ("latency", "latência, o atraso na resposta da rede", "High latency makes video calls slow."),
        ("server", "servidor", "The server is down."),
        ("cloud", "nuvem (serviços e dados na internet)", "We moved our files to the cloud."),
        ("storage", "armazenamento de dados", "We have one terabyte of storage in the cloud."),
        ("virtual machine", "máquina virtual, um computador dentro de outro", "I created a virtual machine to test the system."),
        ("container", "contêiner, pacote com o app e tudo o que ele precisa", "The app runs in a container."),
        ("load balancer", "balanceador de carga, divide os acessos entre servidores", "The load balancer shares the traffic between two servers."),
        ("DNS", "sistema que traduz nomes de sites em endereços IP", "The site does not open because of a DNS problem."),
        ("IP address", "endereço IP, o número de um dispositivo na rede", "What is your IP address?"),
        ("port", "porta de rede, por onde um serviço recebe conexões", "The service uses port 443."),
        ("uptime", "tempo em que o sistema fica no ar", "Our uptime is 99.9 percent."),
        ("monitoring", "monitoramento", "We use monitoring to see problems early."),
        ("scale", "aumentar ou diminuir a capacidade do sistema", "In the cloud, we can scale up in minutes."),
        ("backup", "cópia de segurança", "Always make a backup before the update."),
    ],
    "Reuniões e e-mail": [
        ("meeting", "reunião", "The meeting starts at ten."),
        ("agenda", "pauta da reunião (falso cognato: não é a agenda de compromissos)", "Please send the agenda before the meeting."),
        ("schedule", "marcar um horário; cronograma", "Can we schedule a call for tomorrow?"),
        ("attend", "participar, comparecer (falso cognato: não é atender)", "Will you attend the meeting?"),
        ("follow up", "dar seguimento, cobrar um retorno", "I am writing to follow up on our last meeting."),
        ("attachment", "anexo de um e-mail", "I sent the report as an attachment."),
        ("reply", "responder", "I will reply to your email today."),
        ("forward", "encaminhar um e-mail", "Can you forward me that email?"),
        ("CC", "cópia do e-mail para outra pessoa", "Please CC me on that email."),
        ("regards", "cumprimentos, usado para terminar um e-mail", "I end my emails with Best regards."),
        ("ASAP", "o mais rápido possível", "Please send the file ASAP."),
        ("FYI", "para sua informação", "FYI, the server will restart tonight."),
        ("ETA", "previsão de quando algo fica pronto", "What is the ETA for this task?"),
        ("heads-up", "aviso antecipado", "Just a heads-up: the system will be down at 8 p.m."),
        ("actually", "na verdade (falso cognato: não é atualmente)", "Actually, the server is working now."),
        ("currently", "atualmente", "The team is currently working on a new project."),
        ("eventually", "por fim, depois de um tempo (falso cognato: não é eventualmente)", "We eventually fixed the problem after three hours."),
        ("pretend", "fingir (falso cognato: não é pretender)", "Do not pretend you understand if you don't."),
        ("intend", "pretender, ter a intenção de", "We intend to finish the project in June."),
        ("realize", "perceber, dar-se conta (falso cognato: não é realizar)", "I realized the file was missing."),
        ("resume", "retomar (falso cognato: não é resumir)", "Let's resume the meeting after lunch."),
        ("minutes", "ata da reunião", "Who will write the minutes of the meeting?"),
        ("on the same page", "alinhados, de acordo", "Let's make sure we are on the same page."),
    ],
}
CATEGORIAS = tuple(_VOCABULARIO)
TERMOS = [(termo, significado, exemplo, categoria) for categoria, itens in _VOCABULARIO.items() for termo, significado, exemplo in itens]
_POR_ID = {t[0]: t for t in TERMOS}

# (pergunta em inglês, tradução, esqueleto de resposta em inglês, dica em português). O que está entre [colchetes] é a pessoa quem completa,
# com o que é verdade na história dela: o app não inventa tempo de experiência, ferramenta, empresa nem resultado.
FRASES = [
    ("Tell me about yourself.", "Fale um pouco sobre você.",
     "My name is [your name]. I work with [your main area, for example IT support, networks or development]. I have [your real time of experience] "
     "and I have worked with [your main tools or systems]. Recently, I [something real you did]. Now I'm looking for a job where I can [what you want to do next].",
     "Responda em cerca de 1 minuto: quem é você, o que já fez e o que procura agora. Se você tem pouca experiência, fale de cursos, laboratórios e projetos que são seus de verdade."),
    ("What are your strengths?", "Quais são os seus pontos fortes?",
     "My main strengths are [strength 1] and [strength 2]. For example, [a real situation where you used one of them], and the result was [what happened].",
     "Escolha 2 pontos fortes que a vaga pede e dê um exemplo real de cada um. Evite uma lista longa de qualidades sem prova."),
    ("What is your biggest weakness?", "Qual é o seu maior ponto fraco?",
     "Sometimes I [a real weakness that does not block this job]. To improve, I [what you really do about it]. Now I [what changed].",
     "Seja honesto: escolha algo que não impeça o trabalho e mostre o que você faz para melhorar. Não diga que não tem pontos fracos."),
    ("Why do you want this job?", "Por que você quer esta vaga?",
     "I want this job because [your real reason about the role or the company]. I have experience with [a real skill that matches the job], and I would like to grow in [area].",
     "Leia a vaga antes e cite 1 ou 2 itens dela que combinam com o que você sabe de verdade. Pesquise a empresa e fale algo específico."),
    ("Why should we hire you?", "Por que devemos contratar você?",
     "You should hire me because [your strongest real skill for this job]. For example, [what you did with it], and the result was [result]. "
     "I also learn fast: [a real example of something new you learned].",
     "Mostre o que você entrega para a empresa, não só o que você quer. Se você é iniciante, mostre que aprende rápido, com provas (cursos, laboratórios, projetos)."),
    ("Tell me about a problem you solved.", "Conte sobre um problema que você resolveu.",
     "At [company, school or personal project], we had [the problem]. My task was to [your task]. First, I [step 1]. Then, I [step 2]. "
     "In the end, [the result, with numbers if you have them].",
     "Use o método STAR: Situação, Tarefa, Ação e Resultado. Conte um caso real, mesmo pequeno, e fale no 'eu' (o que você fez), não só no 'nós'."),
    ("How do you handle an angry or difficult user?", "Como você lida com um usuário irritado ou difícil?",
     "I stay calm and listen first. Then I [what you do, for example repeat the problem and explain the next step]. If I can't solve it, "
     "I [what you do, for example escalate the ticket and keep the user informed]. [A real example, if you have one].",
     "Mostre calma, escuta e organização: ouvir, explicar o próximo passo e dar retorno. Se nunca atendeu usuários, conte uma situação parecida e verdadeira (curso, voluntariado, família)."),
    ("What is your availability?", "Qual é a sua disponibilidade? (também perguntam: Quando você pode começar?)",
     "I can start [immediately, in a number of days, or on a date]. I'm available to work [your days and hours]. "
     "About weekends, nights and on-call shifts: [your real answer].",
     "Responda com datas e horários reais. Se você está empregado, cite o aviso prévio. Confira antes se o horário da vaga combina com o seu."),
    ("What are your salary expectations?", "Qual é a sua pretensão salarial?",
     "Based on my experience and the market, I'm looking for [amount and currency] per [month or year]. "
     "I'm open to talking about the full package, including [benefits that matter to you].",
     "Use a Faixa salarial por cargo (TI) do app como base e dê um número ou uma faixa. Diga se é bruto ou líquido e que há flexibilidade. Em vaga paga em dólar ou euro, confirme a moeda e a forma de pagamento."),
    ("Which tools and technologies do you use?", "Quais ferramentas e tecnologias você usa?",
     "I use [tool 1], [tool 2] and [tool 3]. The one I know best is [tool], which I used to [what you did with it]. I'm also learning [what you are studying now].",
     "Cite só o que você realmente usou. Dizer 'estou aprendendo' é honesto e aceito. Dê um exemplo do que você fez com a ferramenta que mais domina."),
    ("Why did you leave your last job?", "Por que você saiu do último emprego?",
     "I left my last job because [your honest reason, said in a positive way]. I'm looking for [what you want in the next job]. "
     "I'm thankful for [something real you learned there].",
     "Diga a verdade de forma positiva. Nunca fale mal da empresa ou do chefe anterior. Se foi demitido, seja breve e foque no que aprendeu e no que busca agora."),
    ("Do you prefer to work alone or in a team?", "Você prefere trabalhar sozinho ou em equipe?",
     "I enjoy both. I work well in a team because [your real reason]. For example, [a real situation where you worked with other people]. "
     "When I work alone, I [how you organize yourself].",
     "Mostre que você sabe fazer os dois. Use um exemplo real de trabalho em grupo (empresa, curso, projeto) e diga como você se comunica com o time."),
    ("How do you keep learning and stay up to date?", "Como você continua aprendendo e se mantém atualizado?",
     "I keep learning by [what you really do, for example courses, documentation, videos or labs at home]. Right now, I'm studying [topic]. "
     "Recently, I learned [something real you learned].",
     "Cite o que você realmente faz. Se for verdade, use como exemplo o que você estuda na Trilha de carreira e no Treino técnico do app."),
    ("How is your English?", "Como está o seu inglês?",
     "My English is [basic, intermediate or advanced]. I can [what you can really do, for example read technical documentation, write emails or join meetings] in English. "
     "I'm improving it by [what you do, for example reading documentation every day or taking a course].",
     "Diga o seu nível de verdade: é melhor do que prometer e ser testado na hora. Em vaga remota, mostre o que você já faz em inglês e como está melhorando."),
    ("Are you comfortable working remotely?", "Você se sente à vontade trabalhando de casa (remoto)?",
     "I'm comfortable with remote work because [your real reason]. At home, I have [your real setup, for example a quiet room, a good computer and stable internet]. "
     "To stay organized, I [what you do, for example make a daily plan and send updates to the team].",
     "Se você nunca trabalhou remoto, diga isso e explique como vai se organizar. Confira antes se você tem internet estável e um lugar tranquilo para as reuniões."),
    ("Do you have any questions for us?", "Você tem alguma pergunta para nós?",
     "Yes, I have a few questions. [A question about the team or the daily work, for example: What does a typical day look like in this role?] "
     "Also, [a question about the first months, for example: What would success look like in the first three months?]",
     "Sempre faça 1 ou 2 perguntas: mostra interesse. Pergunte sobre a equipe, a rotina e como o trabalho é medido. Deixe salário e benefícios para quando o recrutador abrir o assunto."),
]


def _dia(dia):
    """O dia dado (nos testes, uma data passada, para não esperar o relógio) ou hoje; um datetime vale como o dia dele."""
    return dia.date() if isinstance(dia, datetime) else (dia or date.today())

def _estados():
    """O estado guardado de cada cartão. Banco ilegível ou com termo que não existe mais: começa do zero, sem erro."""
    try:
        dados = json.loads(cand_db.meta_obter(CHAVE) or "{}")
    except ValueError:
        return {}
    return {t: e for t, e in dados.items() if t in _POR_ID and isinstance(e, dict)} if isinstance(dados, dict) else {}

def responder(termo, acertou, hoje=None):
    """Grava o resultado e devolve a caixa: errou volta hoje (caixa 0); acertou sobe uma caixa e volta em 1, 3, 7 e 14 dias.
    shortcut: depois dos 14 dias o cartão continua voltando a cada 14 dias, sem intervalo maior; melhorar se alguém pedir."""
    if termo not in _POR_ID:
        raise ValueError(f"termo desconhecido: {termo}")
    dia = _dia(hoje)
    dados = _estados()
    antes = dados.get(termo, {})
    caixa = min(len(DIAS_ENTRE_REVISOES) - 1, antes.get("caixa", 0) + 1) if acertou else 0
    dados[termo] = {"caixa": caixa, "volta": str(dia + timedelta(days=DIAS_ENTRE_REVISOES[caixa])), "ultima": str(dia),
                    "primeira": antes.get("primeira", str(dia))}
    cand_db.meta_salvar(CHAVE, json.dumps(dados))
    return caixa

def sessao(hoje=None):
    """Os cartões (termo, significado, exemplo, categoria) que faltam hoje, em ordem: os vencidos (do mais atrasado), os novos e, no fim, os que
    você errou hoje. Até 10 cartões diferentes por dia e no máximo 5 novos por dia. É refeita a cada resposta: nada de fila guardada.
    shortcut: só 10 por dia, sem botão de 'estudar mais'; melhorar se a pessoa pedir."""
    dia = str(_dia(hoje))
    dados = _estados()
    vencidos, novos, erradas = [], [], []
    for t in TERMOS:
        e = dados.get(t[0])
        if e is None:
            novos.append(t)
        elif e.get("ultima") == dia:
            if e.get("volta", "") <= dia:  # Errou hoje: volta no fim da sessão
                erradas.append(t)
        elif e.get("volta", "") <= dia:
            vencidos.append(t)
    vencidos.sort(key=lambda t: dados[t[0]].get("volta", ""))  # A ordenação é estável: no mesmo dia vale a ordem da lista
    mexidos_hoje = sum(e.get("ultima") == dia for e in dados.values())
    novos_hoje = sum(e.get("primeira") == dia for e in dados.values())
    novos = novos[:max(0, NOVOS_POR_DIA - novos_hoje)]
    return (vencidos + novos)[:max(0, LIMITE_POR_DIA - mexidos_hoje)] + erradas

def faltam(hoje=None):
    """Quantos cartões ainda faltam na sessão de hoje."""
    return len(sessao(hoje))

def aprendidos_por_categoria():
    """{categoria: (aprendidos, total)}. Aprendido = acertou 3 vezes seguidas (o cartão só volta daqui a 7 dias ou mais)."""
    dados = _estados()
    contagem = {c: [0, 0] for c in CATEGORIAS}
    for termo, _, _, categoria in TERMOS:
        contagem[categoria][1] += 1
        contagem[categoria][0] += dados.get(termo, {}).get("caixa", 0) >= CAIXA_APRENDIDO
    return {c: tuple(n) for c, n in contagem.items()}
