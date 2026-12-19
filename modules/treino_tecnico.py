"""Treino técnico de TI: cartões de pergunta e resposta (suporte, redes, Linux, SQL, programação, Git, segurança, nuvem), sem IA e sem internet.
Repetição espaçada simples: errou, volta já; acertou, volta em 1, 3 e 7 dias. O progresso fica no banco (meta), só neste computador."""
import json
from datetime import datetime, timedelta

import modules.candidaturas as cand_db

DIAS_ENTRE_REVISOES = (0, 1, 3, 7)  # Pela caixa em que o cartão está (errou = caixa 0)
PREFIXO = "treino_ti:"
# (id, área, tecnologias do radar, pergunta, resposta)
CARTOES = [
    ("sup1", "Suporte", ("Suporte técnico", "Help desk"), "O computador do usuário não liga. Por onde você começa?", "Confira energia e cabos, a tomada/estabilizador, o botão e a fonte, e se há luzes ou bipes. Depois monitor, RAM (reencaixar) e HD. Pergunte se algo mudou ou caiu antes."),
    ("sup2", "Suporte", ("Suporte técnico", "Help desk"), "Usuário diz 'a internet caiu'. Como isolar o problema?", "Veja se é só ele ou todos, cabo/Wi-Fi, IP (ipconfig), ping no gateway, ping 8.8.8.8 e ping de um nome (testa o DNS). Cada passo mostra em que camada falha."),
    ("sup3", "Suporte", ("Suporte técnico", "Help desk", "ITIL"), "Diferença entre incidente e requisição (ITIL)?", "Incidente é uma interrupção ou queda de qualidade de um serviço (a impressora parou). Requisição é um pedido padrão (instalar um programa, criar acesso)."),
    ("sup4", "Suporte", ("Suporte técnico", "Active Directory"), "Usuário esqueceu a senha do Windows de domínio. O que faz?", "Confirma a identidade do usuário pelo procedimento da empresa e redefine a senha no Active Directory (Usuários e Computadores), marcando para trocar no próximo logon."),
    ("sup5", "Suporte", ("Suporte técnico", "Hardware"), "Para que serve a pasta térmica e quando trocar?", "Melhora a troca de calor entre processador e cooler. Troca-se quando o equipamento esquenta demais, ao limpar o cooler ou a cada 1 a 2 anos."),
    ("sup6", "Suporte", ("Suporte técnico", "Help desk"), "Como atender um usuário irritado?", "Escute sem interromper, reconheça o problema, explique o próximo passo e o prazo, registre tudo no chamado e dê retorno mesmo sem solução."),
    ("red1", "Redes", ("Redes",), "O que é um endereço IP e o que é máscara de sub-rede?", "IP identifica o dispositivo na rede. A máscara (ex.: 255.255.255.0 ou /24) separa a parte da rede da parte do dispositivo."),
    ("red2", "Redes", ("Redes",), "Qual a diferença entre TCP e UDP?", "TCP é orientado a conexão e confiável (confirma entrega e ordem: web, e-mail). UDP não confirma, é mais rápido e leve (voz, vídeo, DNS)."),
    ("red3", "Redes", ("Redes",), "Para que serve o DHCP? E o DNS?", "DHCP entrega IP, máscara, gateway e DNS automaticamente. DNS traduz nomes (site.com) em endereços IP."),
    ("red4", "Redes", ("Redes",), "Qual a diferença entre switch e roteador?", "Switch liga dispositivos na mesma rede (camada 2, usa MAC). Roteador liga redes diferentes e escolhe o caminho (camada 3, usa IP)."),
    ("red5", "Redes", ("Redes",), "Cite as camadas do modelo OSI.", "Física, Enlace, Rede, Transporte, Sessão, Apresentação e Aplicação (da 1 à 7)."),
    ("red6", "Redes", ("Redes", "Firewall e VPN"), "O que é uma VPN?", "Um túnel criptografado pela internet que liga o usuário ou uma filial à rede da empresa como se estivesse lá dentro."),
    ("red7", "Redes", ("Redes",), "O que é uma VLAN?", "Divisão lógica de uma rede física em redes separadas (por setor, por exemplo), melhorando segurança e organização."),
    ("lin1", "Linux", ("Linux",), "Como ver as permissões de um arquivo e o que significa rwxr-xr--?", "Com ls -l. Dono: ler, escrever, executar (rwx). Grupo: ler e executar (r-x). Outros: só ler (r--). Em número: 754."),
    ("lin2", "Linux", ("Linux",), "Qual comando muda permissões e qual muda o dono?", "chmod muda permissões (chmod 755 arquivo). chown muda o dono (chown usuario:grupo arquivo)."),
    ("lin3", "Linux", ("Linux",), "Como ver processos e encerrar um?", "ps aux ou top/htop para ver. kill PID encerra com educação; kill -9 PID força."),
    ("lin4", "Linux", ("Linux",), "Como ver o espaço em disco e o tamanho de uma pasta?", "df -h mostra o espaço dos discos. du -sh pasta mostra o tamanho da pasta."),
    ("lin5", "Linux", ("Linux",), "Como procurar um texto dentro de arquivos?", "grep -r \"texto\" pasta (-i ignora maiúsculas). Para achar arquivos pelo nome: find . -name \"*.log\"."),
    ("lin6", "Linux", ("Linux",), "O que faz o sudo?", "Executa um comando com privilégios de administrador (root), se o usuário estiver autorizado no sudoers."),
    ("sql1", "SQL", ("SQL", "MySQL", "PostgreSQL", "SQL Server"), "Diferença entre WHERE e HAVING?", "WHERE filtra linhas antes de agrupar. HAVING filtra grupos depois do GROUP BY (por exemplo, COUNT(*) > 5)."),
    ("sql2", "SQL", ("SQL", "MySQL", "PostgreSQL", "SQL Server"), "Diferença entre INNER JOIN e LEFT JOIN?", "INNER JOIN traz só as linhas com correspondência nas duas tabelas. LEFT JOIN traz todas da esquerda, com NULL onde não há correspondência."),
    ("sql3", "SQL", ("SQL", "MySQL", "PostgreSQL", "SQL Server"), "O que é chave primária e chave estrangeira?", "Primária identifica cada linha de forma única. Estrangeira aponta para a chave primária de outra tabela e garante a ligação entre elas."),
    ("sql4", "SQL", ("SQL", "MySQL", "PostgreSQL", "SQL Server"), "Para que serve um índice e qual o custo?", "Acelera buscas e ordenações. Custa espaço e deixa INSERT, UPDATE e DELETE mais lentos."),
    ("sql5", "SQL", ("SQL", "MySQL", "PostgreSQL", "SQL Server"), "Escreva uma consulta que conta pedidos por cliente.", "SELECT cliente_id, COUNT(*) FROM pedidos GROUP BY cliente_id;"),
    ("sql6", "SQL", ("SQL", "MySQL", "PostgreSQL", "SQL Server"), "Diferença entre DELETE, TRUNCATE e DROP?", "DELETE apaga linhas (com WHERE, dá para desfazer em transação). TRUNCATE esvazia a tabela rápido. DROP remove a tabela inteira."),
    ("prg1", "Programação", ("Python", "Java", "JavaScript", "C#"), "O que é uma variável, um laço e uma função?", "Variável guarda um valor. Laço repete um bloco (for, while). Função é um bloco com nome que recebe dados, faz algo e pode devolver um resultado."),
    ("prg2", "Programação", ("Python", "Java", "JavaScript", "C#"), "Diferença entre lista (array) e dicionário (mapa)?", "Lista guarda itens em ordem, acessados pela posição. Dicionário guarda pares chave-valor, acessados pela chave."),
    ("prg3", "Programação", ("Python", "Java", "JavaScript", "C#"), "O que é orientação a objetos?", "Organizar o código em classes (modelos) e objetos (instâncias) com dados e comportamentos. Pilares: encapsulamento, herança, polimorfismo e abstração."),
    ("prg4", "Programação", ("Python", "Java", "JavaScript", "C#"), "O que é recursão?", "Uma função que chama a si mesma, com um caso base que a faz parar. Exemplo: fatorial(n) = n * fatorial(n-1), com fatorial(0) = 1."),
    ("prg5", "Programação", ("Python", "Java", "JavaScript", "C#"), "Como você acha um erro (bug) no código?", "Reproduza o erro, leia a mensagem e o rastreio, isole o trecho, teste hipóteses (prints ou depurador) e confirme a correção com um teste."),
    ("prg6", "Programação", ("JavaScript",), "Diferença entre == e === no JavaScript?", "== compara convertendo tipos (1 == '1' é verdadeiro). === compara valor e tipo (1 === '1' é falso). Prefira ==="),
    ("prg7", "Programação", ("Python",), "Em Python, qual a diferença entre lista e tupla?", "Lista é mutável (pode mudar). Tupla é imutável e costuma ser usada para dados fixos."),
    ("git1", "Git", ("Git",), "Diferença entre git fetch e git pull?", "fetch baixa as novidades sem mexer no seu código. pull faz fetch e depois junta (merge) no seu branch."),
    ("git2", "Git", ("Git",), "O que é um branch e para que serve?", "Uma linha de trabalho separada. Permite desenvolver algo sem afetar a principal (main) até estar pronto."),
    ("git3", "Git", ("Git",), "Como resolver um conflito de merge?", "Abra os arquivos marcados (<<<<<<<), escolha ou combine o conteúdo, remova as marcas, git add e conclua com commit."),
    ("git4", "Git", ("Git",), "Como desfazer o último commit sem perder as mudanças?", "git reset --soft HEAD~1 (as mudanças continuam preparadas). Se o commit já foi enviado, prefira git revert."),
    ("seg1", "Segurança", ("Segurança da informação", "Firewall e VPN"), "O que é phishing e como se proteger?", "E-mail ou mensagem falsa que engana para roubar dados. Confira o remetente e o link, não abra anexos suspeitos e use autenticação em dois fatores."),
    ("seg2", "Segurança", ("Segurança da informação",), "O que significa CIA (tríade da segurança)?", "Confidencialidade, Integridade e Disponibilidade (em inglês: Confidentiality, Integrity, Availability)."),
    ("seg3", "Segurança", ("Segurança da informação",), "Por que usar autenticação em dois fatores?", "Porque só a senha pode vazar. O segundo fator (app, chave, código) exige algo que só o usuário tem."),
    ("seg4", "Segurança", ("Segurança da informação", "Backup"), "O que é a regra de backup 3-2-1?", "3 cópias dos dados, em 2 tipos de mídia diferentes, com 1 cópia fora do local (nuvem ou outra sede)."),
    ("seg5", "Segurança", ("LGPD", "Segurança da informação"), "O que é a LGPD em uma frase?", "A lei que define como empresas podem coletar, usar e guardar dados pessoais, com direitos para o titular e multas para quem descumpre."),
    ("cld1", "Nuvem", ("AWS", "Azure", "Google Cloud"), "O que é IaaS, PaaS e SaaS?", "IaaS: infraestrutura (máquinas virtuais). PaaS: plataforma para rodar seu código sem cuidar do servidor. SaaS: o software pronto (e-mail, Microsoft 365)."),
    ("cld2", "Nuvem", ("Docker", "Kubernetes", "DevOps"), "O que é um contêiner e como difere de uma máquina virtual?", "Contêiner empacota o app com suas dependências e divide o kernel do sistema, por isso é leve e sobe rápido. A VM leva um sistema operacional inteiro."),
    ("cld3", "Nuvem", ("Docker",), "Qual a diferença entre imagem e contêiner no Docker?", "Imagem é o modelo pronto (somente leitura). Contêiner é uma instância em execução dessa imagem."),
    ("cld4", "Nuvem", ("DevOps",), "O que é CI/CD?", "Integração contínua: testar e juntar o código a cada mudança. Entrega/implantação contínua: levar o que passou nos testes para produção de forma automática."),
    ("win1", "Windows", ("Windows Server", "Active Directory", "Suporte técnico"), "O que é o Active Directory e o que é uma GPO?", "AD é o diretório central de usuários, computadores e permissões do domínio. GPO (diretiva de grupo) aplica configurações e regras a muitos usuários e máquinas de uma vez."),
    ("win2", "Windows", ("Suporte técnico", "Windows Server"), "Como ver o IP e limpar o cache de DNS no Windows?", "ipconfig /all mostra o IP. ipconfig /flushdns limpa o cache de DNS."),
    ("win3", "Windows", ("Suporte técnico", "Windows Server"), "O que faz o comando sfc /scannow?", "Verifica e repara arquivos de sistema do Windows corrompidos (rodar como administrador)."),
]
_POR_ID = {c[0]: c for c in CARTOES}
AREAS = sorted({c[1] for c in CARTOES})


def _estado(id_do_cartao):
    try:
        return json.loads(cand_db.meta_obter(PREFIXO + id_do_cartao) or "")
    except ValueError:
        return {}

def responder(id_do_cartao, acertou, agora=None):
    """Grava o resultado: errou volta já (caixa 0); acertou sobe uma caixa e volta em 1, 3 e 7 dias."""
    agora = agora or datetime.now()
    caixa = min(len(DIAS_ENTRE_REVISOES) - 1, _estado(id_do_cartao).get("caixa", 0) + 1) if acertou else 0
    volta = agora + timedelta(days=DIAS_ENTRE_REVISOES[caixa])
    cand_db.meta_salvar(PREFIXO + id_do_cartao, json.dumps({"caixa": caixa, "volta": volta.strftime("%Y-%m-%d %H:%M"), "vezes": _estado(id_do_cartao).get("vezes", 0) + 1}))
    return caixa

def proximo(area=None, tecnologia=None, agora=None, fora=()):
    """O cartão para estudar agora: primeiro os que já venceram (do mais atrasado), depois os novos. None se não há nada para hoje.
    `fora` são os ids para pular (o que acabou de sair). Filtra pela área ou pela tecnologia do radar, se dadas."""
    agora = agora or datetime.now()
    vencidos, novos = [], []
    for c in CARTOES:
        if c[0] in fora or (area and c[1] != area) or (tecnologia and tecnologia not in c[2]):
            continue
        estado = _estado(c[0])
        if not estado:
            novos.append(c)
        elif estado.get("volta", "") <= agora.strftime("%Y-%m-%d %H:%M"):
            vencidos.append((estado["volta"], c))
    if vencidos:
        return min(vencidos, key=lambda par: par[0])[1]
    return novos[0] if novos else None

def resumo(area=None, agora=None):
    """{'total', 'vistos', 'dominados', 'para_hoje'} (dominado = na última caixa)."""
    agora = (agora or datetime.now()).strftime("%Y-%m-%d %H:%M")
    cartoes = [c for c in CARTOES if not area or c[1] == area]
    estados = [_estado(c[0]) for c in cartoes]
    vistos = [e for e in estados if e]
    return {"total": len(cartoes), "vistos": len(vistos), "dominados": sum(e.get("caixa", 0) == len(DIAS_ENTRE_REVISOES) - 1 for e in vistos),
            "para_hoje": sum(e.get("volta", "") <= agora for e in vistos) + (len(estados) - len(vistos))}
