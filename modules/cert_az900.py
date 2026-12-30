"""Banco de questões de treino de Microsoft Azure Fundamentals (AZ-900): 40 questões de múltipla escolha, de nível de entrada, em 4 domínios. São questões PRÓPRIAS,
escritas só para treinar os conceitos: não são questões da prova oficial nem copiadas de material de prova ou de "dumps". Módulo só de dados, sem lógica. Os exames e os
nomes comerciais dos serviços mudam com o tempo: por isso as questões trazem o conceito, e o banco não traz número de objetivo, preço, nota mínima nem o número de
questões da prova real. Confira o guia de objetivos da versão atual no site oficial."""

CERTIFICACAO = {
    "id": "az900",
    "nome": "Microsoft Azure Fundamentals (AZ-900)",
    "para_quem": "Quem vai lidar com nuvem ou quer entrar na área: suporte, infraestrutura e iniciantes que precisam entender o vocabulário da "
                 "nuvem, sem precisar programar.",
    "dominios": ("Conceitos de nuvem", "Arquitetura e serviços", "Identidade e segurança", "Governança, custos e conformidade"),
    # (índice do domínio, enunciado, (alternativa A, B, C e D), índice da certa de 0 a 3, o porquê)
    "questoes": (
        # 0: Conceitos de nuvem
        (0, "Uma empresa mantém no próprio datacenter os sistemas com dados sensíveis e usa a nuvem de um provedor para aguentar picos de demanda. "
            "Que modelo de nuvem é esse?",
         ("Nuvem pública", "Nuvem privada", "Nuvem híbrida", "Computação de borda"), 2,
         "A nuvem híbrida combina recursos próprios, ou uma nuvem privada, com a nuvem pública, e os dois trabalham juntos. Usar só o provedor "
         "seria nuvem pública, e usar só recursos de uso exclusivo da empresa seria nuvem privada."),
        (0, "Qual afirmação descreve melhor uma nuvem pública?",
         ("O provedor é dono dos recursos e os divide entre vários clientes",
          "Os recursos são de uso exclusivo de uma única organização cliente",
          "Os recursos ficam dentro do datacenter do próprio cliente",
          "Os dados de todos os clientes ficam visíveis para qualquer pessoa"), 0,
         "Pública quer dizer que o provedor atende o público em geral: o hardware é dele e os clientes dividem a infraestrutura, com os dados "
         "isolados uns dos outros e pagamento pelo que usam. Os dados de cada cliente não ficam abertos ao público. O uso exclusivo por uma "
         "organização é a nuvem privada."),
        (0, "Uma equipe quer escolher o sistema operacional e instalar os próprios programas, mas sem comprar nem manter servidores físicos. Qual "
            "modelo de serviço se encaixa melhor?",
         ("PaaS (plataforma como serviço)",
          "SaaS (software como serviço)",
          "Computação sem servidor (serverless)",
          "IaaS (infraestrutura como serviço)"), 3,
         "No IaaS o provedor entrega a infraestrutura (servidores virtuais, rede e armazenamento) e o cliente cuida do sistema operacional e de "
         "tudo o que roda nele. No PaaS e no SaaS o cliente não escolhe nem administra o sistema operacional."),
        (0, "Desenvolvedores querem publicar um aplicativo que eles mesmos criaram, sem cuidar de servidores, do sistema operacional nem das "
            "atualizações da plataforma. Qual modelo de serviço se encaixa melhor?",
         ("IaaS (infraestrutura como serviço)",
          "PaaS (plataforma como serviço)",
          "SaaS (software como serviço)",
          "Datacenter próprio, mantido pela empresa"), 1,
         "No PaaS o provedor cuida da infraestrutura, do sistema operacional e do ambiente de execução, e o cliente cuida do código e dos dados do "
         "aplicativo. O SaaS entregaria um aplicativo pronto, não um ambiente para publicar o seu."),
        (0, "Entre IaaS, PaaS e SaaS, qual modelo deixa menos tarefas de administração para o cliente?",
         ("IaaS, a infraestrutura básica",
          "PaaS, a plataforma para o código",
          "Os três deixam exatamente as mesmas tarefas",
          "SaaS, o software já pronto"), 3,
         "No SaaS o provedor cuida de quase tudo, do hardware ao aplicativo, e o cliente só usa o software e administra os seus usuários e dados. "
         "No IaaS sobra mais trabalho para o cliente, que cuida do sistema operacional e dos programas."),
        (0, "Em qualquer modelo de nuvem (IaaS, PaaS ou SaaS), o que fica sempre sob responsabilidade do provedor?",
         ("As contas e as senhas dos usuários da empresa",
          "A segurança física dos datacenters",
          "Os dados que a empresa guarda no serviço",
          "Os celulares e notebooks dos funcionários"), 1,
         "O provedor sempre cuida da parte física: prédios, energia, refrigeração e equipamentos. Dados, contas e dispositivos continuam sendo do "
         "cliente, até no SaaS, e achar que 'está na nuvem, então o provedor protege tudo' é o erro mais comum."),
        (0, "Em uma máquina virtual (IaaS), quem é responsável por instalar as atualizações do sistema operacional dela?",
         ("O cliente, que cuida do sistema operacional da máquina",
          "O provedor, em qualquer tipo de serviço de nuvem",
          "Os dois, dividindo igualmente a manutenção",
          "Ninguém, porque a nuvem não precisa de atualizações"), 0,
         "No IaaS o provedor cuida do hardware e da virtualização, mas o sistema operacional da máquina virtual é do cliente, inclusive as "
         "atualizações de segurança. Esperar que o provedor atualize tudo é o erro mais comum."),
        (0, "Uma loja virtual aumenta os recursos automaticamente em uma promoção de fim de ano e os reduz quando o movimento volta ao normal. Que "
            "característica da nuvem permite isso?",
         ("Tolerância a falhas", "Governança", "Elasticidade", "Previsibilidade de custos"), 2,
         "Elasticidade é aumentar e diminuir os recursos de forma automática conforme a demanda, pagando só pelo que está em uso. Tolerância a "
         "falhas é continuar funcionando quando algo quebra, que é outro assunto."),
        (0, "Para atender mais usuários, uma equipe cria várias cópias iguais do aplicativo, em vez de dar mais potência a uma única máquina. Como "
            "se chama esse tipo de escala?",
         ("Escala vertical (scale up)", "Escala horizontal (scale out)", "Balanceamento de carga", "Replicação geográfica"), 1,
         "Na escala horizontal se acrescentam mais cópias (instâncias) do aplicativo. Na escala vertical se aumenta a potência de uma única "
         "máquina, com mais processador ou memória, e confundir as duas é um erro comum."),
        (0, "Uma empresa exige que o serviço fique no ar quase o tempo todo e mede isso em percentual de tempo disponível. Qual característica ela "
            "busca?",
         ("Elasticidade", "Governança", "Agilidade", "Alta disponibilidade"), 3,
         "Alta disponibilidade é manter o serviço funcionando com o mínimo de interrupções, e costuma ser medida pelo percentual de tempo no ar, "
         "como no SLA. Para alcançá-la se usam cópias e redundância, como mais de uma zona."),
        (0, "Um servidor de um grupo quebra e, sem ninguém notar, outro assume o trabalho dele. Que característica isso demonstra?",
         ("Elasticidade", "Escala vertical", "Tolerância a falhas", "Pague pelo uso"), 2,
         "Tolerância a falhas é continuar funcionando quando um componente quebra, porque há outro pronto para assumir. Elasticidade trata de "
         "ajustar o tamanho conforme a demanda, não de falhas."),
        (0, "Ao trocar a compra de servidores por pagar só o que usa na nuvem, a empresa muda o tipo de gasto principal. Qual é a mudança?",
         ("De CapEx (investimento inicial) para OpEx (gasto conforme o uso)",
          "De OpEx (gasto conforme o uso) para CapEx (investimento inicial)",
          "De CapEx para um gasto fixo, que não depende do uso",
          "Os gastos de TI deixam de existir"), 0,
         "CapEx é o gasto grande e adiantado, como comprar servidores. OpEx é o gasto contínuo, conforme o uso. A nuvem tende a trocar o primeiro "
         "pelo segundo, sem precisar comprar capacidade para o pior caso."),
        # 1: Arquitetura e serviços
        (1, "O que é uma região (region) em uma nuvem pública?",
         ("Um único servidor físico, instalado dentro de um datacenter",
          "Datacenters próximos entre si, ligados por uma rede rápida",
          "Um grupo de assinaturas que pertencem à mesma empresa",
          "Uma divisão dos custos da nuvem por departamento"), 1,
         "Uma região é uma área geográfica com datacenters próximos entre si, ligados por uma rede de baixa latência. Você escolhe a região "
         "pensando na distância dos usuários, nas regras sobre onde os dados podem ficar e nos serviços disponíveis."),
        (1, "Um aplicativo precisa continuar no ar mesmo se um datacenter inteiro da região tiver um problema. O que usar?",
         ("Etiquetas (tags)", "Mais um grupo de recursos", "Uma assinatura extra", "Zonas de disponibilidade"), 3,
         "Zonas de disponibilidade são locais fisicamente separados dentro da mesma região, cada um com energia, refrigeração e rede próprias. "
         "Espalhar o aplicativo por mais de uma zona o protege da falha de uma delas. Grupos, etiquetas e assinaturas organizam recursos, mas não "
         "protegem de falhas físicas."),
        (1, "Um desastre pode atingir uma região inteira. Qual medida mantém o serviço funcionando nesse caso?",
         ("Replicar o ambiente e os dados em outra região, bem distante",
          "Usar mais de uma zona de disponibilidade na mesma região",
          "Criar mais grupos de recursos na mesma região",
          "Aumentar o tamanho das máquinas virtuais"), 0,
         "As zonas ficam todas na mesma região, então não protegem da perda da região inteira. Para sobreviver a isso é preciso replicar em outra "
         "região, distante da primeira. Achar que várias zonas bastam é o erro mais comum."),
        (1, "O que acontece com os recursos que estão dentro de um grupo de recursos quando esse grupo é excluído?",
         ("Passam automaticamente para outro grupo",
          "Continuam existindo, só que sem grupo",
          "Também são excluídos junto com o grupo",
          "Ficam guardados para sempre, em modo só leitura"), 2,
         "O grupo de recursos é um contêiner lógico: todo recurso pertence a um e só um grupo, e excluir o grupo exclui tudo o que há dentro. Por "
         "isso agrupar por projeto facilita limpar um ambiente de testes, mas pede cuidado."),
        (1, "Qual é a ordem da hierarquia de organização, do nível mais amplo ao mais específico?",
         ("Grupo de gerenciamento, assinatura, grupo de recursos, recurso",
          "Assinatura, grupo de gerenciamento, grupo de recursos, recurso",
          "Grupo de recursos, assinatura, grupo de gerenciamento, recurso",
          "Recurso, grupo de recursos, assinatura, grupo de gerenciamento"), 0,
         "Grupos de gerenciamento reúnem assinaturas, cada assinatura tem grupos de recursos e cada grupo guarda os recursos, como máquinas "
         "virtuais e bancos de dados. Regras e permissões aplicadas em um nível são herdadas pelos níveis de baixo."),
        (1, "Uma empresa quer levar para a nuvem um programa antigo, que exige um sistema operacional específico e acesso total a ele. Qual "
            "serviço atende melhor?",
         ("Funções sem servidor", "Banco de dados gerenciado", "Máquinas virtuais", "Armazenamento de objetos"), 2,
         "A máquina virtual dá controle total do sistema operacional, então é a forma mais simples de levar um programa antigo sem reescrevê-lo. "
         "Em troca, o cliente cuida das atualizações do sistema. Funções sem servidor e bancos gerenciados escondem o sistema operacional."),
        (1, "Qual é a principal diferença entre um contêiner e uma máquina virtual?",
         ("O contêiner leva um sistema operacional completo, e por isso é mais pesado",
          "O contêiner só funciona em computadores que não têm acesso à internet",
          "Não há diferença: contêiner e máquina virtual são a mesma tecnologia",
          "O contêiner divide o núcleo do sistema do host e leva só o aplicativo"), 3,
         "Cada máquina virtual traz o seu sistema operacional inteiro. Contêineres dividem o núcleo do sistema do host e isolam só o aplicativo e "
         "suas dependências, então sobem em segundos e usam menos recursos."),
        (1, "Um pequeno código deve rodar só quando um arquivo novo chega, e a empresa quer pagar apenas pelo tempo de execução. Qual tipo de "
            "serviço usar?",
         ("Uma máquina virtual ligada o dia todo",
          "Funções sem servidor (serverless)",
          "Um servidor físico alugado por mês",
          "Um banco de dados dedicado"), 1,
         "Em funções sem servidor o código roda quando um evento acontece, e a cobrança é pelo uso, sem administrar servidores. Uma máquina "
         "virtual ligada o dia todo custaria o dia todo, mesmo ociosa. 'Sem servidor' não quer dizer que não há servidores, e sim que você não os "
         "administra."),
        (1, "Qual tipo de armazenamento é o mais indicado para guardar muitas fotos, vídeos e cópias de segurança, sem estrutura de tabelas?",
         ("Banco de dados relacional, com tabelas",
          "Rede virtual com sub-redes",
          "Armazenamento de objetos (blobs)",
          "Fila de mensagens entre programas"), 2,
         "O armazenamento de objetos guarda arquivos de qualquer tipo como itens soltos, acessados por um endereço, e cresce conforme a "
         "necessidade. O banco relacional é para dados organizados em tabelas, e a fila guarda mensagens para outros programas processarem."),
        (1, "Qual é a principal vantagem de um banco de dados gerenciado em relação a instalar o banco em uma máquina virtual?",
         ("O provedor cuida de atualizações, backups e da infraestrutura",
          "A equipe passa a controlar o sistema operacional do servidor",
          "O banco fica imune a falhas, e os backups deixam de ser necessários",
          "O banco deixa de gerar qualquer custo"), 0,
         "Em um serviço gerenciado, tarefas de rotina como atualizar o software do banco, fazer backups e cuidar da infraestrutura ficam com o "
         "provedor. A equipe ainda cuida dos dados, dos acessos e do projeto das tabelas. Nenhum serviço elimina falhas."),
        (1, "Para que serve uma rede virtual na nuvem?",
         ("Guardar e organizar fotos, vídeos e documentos em grande escala",
          "Calcular quanto cada departamento da empresa gasta por mês",
          "Criar as contas de usuário e as senhas de cada pessoa",
          "Conectar recursos em uma rede privada, com regras de tráfego"), 3,
         "A rede virtual é a sua rede privada na nuvem: máquinas virtuais e outros recursos conversam por ela, e regras de filtragem controlam o "
         "tráfego permitido. Ela também pode ser ligada à rede da empresa por uma VPN."),
        # 2: Identidade e segurança
        (2, "O que faz um serviço de diretório e identidade na nuvem?",
         ("Entrega endereços IP automaticamente às máquinas virtuais",
          "Mede o tempo de resposta e o consumo dos aplicativos",
          "Guarda as identidades e controla o acesso aos recursos",
          "Faz as cópias de segurança dos bancos de dados da empresa"), 2,
         "Ele é o cadastro central de quem pode entrar: guarda usuários e grupos, confere as credenciais (senha e MFA) e libera o acesso aos "
         "aplicativos e recursos. Entregar endereços IP é função do DHCP, não de um serviço de identidade."),
        (2, "Qual é a principal vantagem da autenticação multifator (MFA)?",
         ("Uma senha roubada, sozinha, não dá acesso à conta",
          "Permite usar senhas curtas e simples sem risco",
          "Substitui o firewall e o antivírus da rede",
          "Faz o login ficar mais rápido e mais simples"), 0,
         "O MFA pede mais de um tipo de prova (algo que você sabe, tem ou é), então uma senha roubada, sozinha, não basta. Senhas fortes continuam "
         "importantes, e achar que o MFA permite senhas fracas é o erro mais comum."),
        (2, "A empresa quer exigir MFA só quando o login vier de um país incomum ou de um aparelho desconhecido. Que recurso permite criar regras "
            "desse tipo?",
         ("Bloqueio de recurso", "Acesso condicional", "Etiquetas (tags)", "Zonas de disponibilidade"), 1,
         "O acesso condicional avalia condições como local, aparelho e risco do login, e decide permitir, bloquear ou exigir um passo extra, como "
         "o MFA. Bloqueios e etiquetas não olham para quem está entrando."),
        (2, "Uma pessoa precisa apenas ver os recursos de um grupo de recursos, sem poder alterá-los. O que dá exatamente essa permissão?",
         ("Um bloqueio contra exclusão aplicado ao grupo de recursos",
          "Uma etiqueta que marca o grupo como 'somente leitura'",
          "Uma política que limita as regiões permitidas para o grupo",
          "Uma função de leitura, atribuída pelo controle de acesso (RBAC)"), 3,
         "O RBAC liga uma função (leitor, colaborador, proprietário) a uma pessoa ou grupo em um escopo, como o grupo de recursos, e o princípio é "
         "dar só o necessário. Etiquetas e políticas não definem o que cada pessoa pode fazer, e o bloqueio contra exclusão não impede alterações."),
        (2, "O que significa 'defesa em profundidade' na segurança da nuvem?",
         ("Guardar os dados na camada mais profunda do datacenter",
          "Usar várias camadas de proteção, para uma falha não expor tudo",
          "Confiar em um único firewall, muito bem configurado, na borda da rede",
          "Criptografar tudo com a chave mais longa possível"), 1,
         "As camadas vão da segurança física e da identidade até a rede, a computação, o aplicativo e os dados. Se um atacante vence uma delas, "
         "ainda encontra a próxima. Depender de um só controle é o erro mais comum."),
        (2, "Qual é a função de uma ferramenta de gerenciamento de postura de segurança na nuvem?",
         ("Aumentar sozinha o tamanho das máquinas virtuais quando precisarem",
          "Criar as contas de usuário e definir as senhas da empresa",
          "Calcular o custo de recursos novos antes de criá-los",
          "Avaliar a configuração dos recursos e recomendar correções"), 3,
         "Ela compara os recursos com boas práticas de segurança, mostra o que está fora do ideal, como uma porta aberta sem necessidade, e sugere "
         "o que corrigir. Ela não cria usuários nem calcula custos."),
        (2, "Onde é mais seguro guardar a senha do banco de dados e as chaves que um aplicativo na nuvem usa?",
         ("Em um cofre gerenciado de segredos e chaves",
          "Direto no código do aplicativo",
          "Em uma etiqueta (tag) do recurso",
          "Em um arquivo de texto do repositório do projeto"), 0,
         "Um cofre guarda os segredos de forma criptografada, controla quem pode lê-los e registra os acessos. No código, em etiquetas, que "
         "qualquer leitor da conta vê, ou em arquivos do repositório, os segredos acabam vazando."),
        (2, "Qual alternativa descreve corretamente autenticação e autorização?",
         ("A autenticação define o que a pessoa pode fazer; a autorização confirma quem ela é",
          "As duas confirmam o endereço do computador usado",
          "A autenticação confirma quem é a pessoa; a autorização define o que ela pode fazer",
          "As duas são feitas pelo firewall da rede"), 2,
         "Primeiro o serviço de identidade confere quem você é (autenticação, com senha e MFA), depois as funções e permissões decidem o que você "
         "pode fazer (autorização). Inverter os dois conceitos é o erro mais comum."),
        # 3: Governança, custos e conformidade
        (3, "A empresa quer impedir que alguém crie recursos fora de duas regiões aprovadas. Qual recurso aplica esse tipo de regra?",
         ("O controle de acesso baseado em função (RBAC)",
          "Um bloqueio de recurso contra exclusão",
          "Etiquetas (tags) nos recursos criados",
          "Uma política sobre as regiões permitidas"), 3,
         "A política define regras sobre os recursos, como regiões, tipos e tamanhos permitidos, e confere se elas são cumpridas. O RBAC diz o que "
         "cada pessoa pode fazer, mas não limita onde ela cria os recursos, e esse é o erro mais comum."),
        (3, "Um banco de dados de produção não pode ser excluído por engano, nem por quem tem permissão para editar o grupo. O que usar?",
         ("Uma etiqueta com o nome 'produção'",
          "Um bloqueio de recurso contra exclusão",
          "Uma política que limita as regiões permitidas",
          "Mais uma zona de disponibilidade"), 1,
         "O bloqueio de recurso vale para todos, até para proprietários, e só deixa excluir depois que alguém com permissão remover o bloqueio. A "
         "etiqueta é só um rótulo e não impede nada."),
        (3, "A empresa quer somar quanto cada departamento gasta na nuvem, mesmo com recursos espalhados em vários grupos. O que ajuda?",
         ("Criar uma máquina virtual separada para cada departamento",
          "Bloquear a exclusão dos recursos da empresa",
          "Colocar nos recursos uma etiqueta com o nome do departamento",
          "Mudar os recursos de cada departamento para outra região"), 2,
         "Etiquetas são pares de nome e valor, como departamento e vendas, colocados nos recursos. Os relatórios de custo permitem filtrar e somar "
         "por etiqueta. Elas não protegem nada: são só rótulos."),
        (3, "Antes de criar um ambiente, a equipe quer estimar quanto ele deve custar por mês. Qual ferramenta usar?",
         ("Calculadora de preços",
          "Análise de custos dos recursos já em uso",
          "Bloqueio de recurso",
          "Controle de acesso baseado em função (RBAC)"), 0,
         "A calculadora de preços estima o custo de uma configuração antes de criá-la. A análise de custos mostra o que os recursos que já existem "
         "estão gastando, e misturar as duas é o erro mais comum."),
        (3, "Como a equipe pode ser avisada quando os gastos de uma assinatura estiverem chegando perto de um limite?",
         ("Aplicando um bloqueio de recurso",
          "Adicionando zonas de disponibilidade",
          "Criando um orçamento com alertas de gasto",
          "Trocando o tamanho das máquinas virtuais"), 2,
         "O orçamento define um valor limite e dispara alertas quando o gasto, real ou previsto, se aproxima dele, o que evita surpresas na "
         "fatura. Por padrão o alerta só avisa e não desliga nada."),
        (3, "O que é um SLA (acordo de nível de serviço) de um provedor de nuvem?",
         ("Um compromisso formal de disponibilidade mínima do serviço",
          "Uma lista com os preços de todos os recursos do provedor",
          "Um manual que ensina a usar o portal do provedor",
          "Um certificado que prova a segurança física do datacenter"), 0,
         "O SLA diz qual disponibilidade o provedor garante para um serviço e o que acontece se ele não cumprir, em geral com créditos para o "
         "cliente. Não garante que o serviço nunca vai falhar."),
        (3, "Um aplicativo só funciona se dois serviços, cada um com seu SLA, estiverem no ar ao mesmo tempo. Como fica o SLA do conjunto?",
         ("Maior que o SLA de cada um, porque um ajuda o outro",
          "Igual ao SLA do serviço mais forte",
          "Igual à média dos dois SLAs",
          "Menor que o SLA de cada um dos dois serviços"), 3,
         "Quando um depende do outro, as chances de os dois estarem no ar juntos se multiplicam, e o resultado é menor que o de cada serviço. Dois "
         "serviços muito bons, mas não perfeitos, juntos têm uma chance menor de ficar no ar."),
        (3, "Uma clínica guarda dados de pacientes na nuvem. Quem é responsável por usar os serviços de modo que a clínica cumpra as leis de "
            "proteção de dados?",
         ("Só o provedor, porque os dados ficam nos datacenters dele",
          "A própria clínica, que configura e usa os serviços",
          "Ninguém, porque leis de proteção de dados não valem na nuvem",
          "O fabricante dos computadores que os funcionários usam"), 1,
         "O provedor oferece infraestrutura com certificações e relatórios de conformidade, mas a responsabilidade pelos dados e pelo uso correto "
         "continua com o cliente. Usar um provedor certificado não torna o uso do cliente automaticamente conforme."),
        (3, "A equipe precisa criar o mesmo ambiente várias vezes, sempre igual. Qual abordagem ajuda mais?",
         ("Clicar nas mesmas opções do portal, de memória, a cada vez",
          "Guardar capturas de tela de cada passo e refazer olhando para elas",
          "Descrever o ambiente em um modelo (infraestrutura como código)",
          "Criar tudo à mão da primeira vez e anotar os passos depois"), 2,
         "Na infraestrutura como código o ambiente fica descrito em um arquivo, o modelo, que o provedor lê e cria sempre do mesmo jeito, com "
         "histórico de versões e menos erro humano. Clicar no portal serve para aprender, mas é difícil repetir sem diferenças."),
    ),
}
