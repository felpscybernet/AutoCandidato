"""Banco de questões de treino de CompTIA Security+: 40 questões de múltipla escolha, de nível de entrada, em 5 domínios. São questões PRÓPRIAS, escritas só para
treinar os conceitos: não são questões da prova oficial nem copiadas de material de prova ou de "dumps". Módulo só de dados, sem lógica. Os exames mudam de
versão: por isso o banco não traz número de objetivo, código de exame, preço, nota mínima nem o número de questões da prova real. Confira o guia de objetivos
da versão atual no site oficial."""

CERTIFICACAO = {
    "id": "security_plus",
    "nome": "CompTIA Security+",
    "para_quem": "Quem quer começar em segurança da informação: suporte, infraestrutura e analista júnior que precisam entender as ameaças e os "
                 "controles básicos.",
    "dominios": ("Ameaças e ataques", "Criptografia e dados", "Identidade e acesso", "Segurança de rede e sistemas", "Risco, resposta a incidentes e boas práticas"),
    # (índice do domínio, enunciado, (alternativa A, B, C e D), índice da certa de 0 a 3, o porquê)
    "questoes": (
        # 0: Ameaças e ataques
        (0, "Um desconhecido liga para o suporte, diz ser diretor da empresa e, com muita pressa, pede que uma senha seja redefinida 'só dessa "
            "vez'. Que tipo de ataque é esse?",
         ("Força bruta", "Engenharia social", "Negação de serviço", "Injeção de SQL"), 1,
         "O atacante engana uma pessoa usando autoridade e pressa, em vez de explorar uma falha técnica. A defesa é seguir sempre o procedimento "
         "de confirmar a identidade, mesmo sob pressão. O erro mais comum é achar que todo ataque vem de um programa."),
        (0, "No e-mail do trabalho chega uma mensagem do 'setor de TI' com um link urgente para 'validar sua senha', enviada por um remetente "
            "estranho. O que fazer?",
         ("Clicar no link só para ver para onde ele leva",
          "Responder ao remetente perguntando se a mensagem é verdadeira",
          "Encaminhar a mensagem aos colegas, para todos ficarem atentos",
          "Não clicar em nada e avisar a equipe de segurança"), 3,
         "Clicar ou responder pode entregar a senha, instalar malware ou confirmar ao golpista que o e-mail existe. Avisar a equipe permite "
         "bloquear a mensagem para todos. Encaminhar aos colegas parece ajudar, mas espalha o risco."),
        (0, "Qual tipo de malware consegue se copiar sozinho de um computador para outro pela rede, sem que ninguém abra um arquivo?",
         ("Worm (verme)", "Vírus", "Cavalo de troia", "Spyware"), 0,
         "O worm explora uma falha e se espalha sozinho pela rede, por isso atinge muitos computadores rapidamente. O vírus precisa de um arquivo "
         "hospedeiro que alguém execute, e o cavalo de troia precisa enganar o usuário para ser instalado."),
        (0, "Um usuário baixa um 'otimizador gratuito' que realmente limpa o computador, mas também instala um acesso escondido para o atacante. "
            "Que tipo de malware é esse?",
         ("Worm", "Ransomware", "Cavalo de troia", "Adware"), 2,
         "O cavalo de troia parece um programa útil para que a própria pessoa o instale, e esconde uma função maliciosa. Ele não se espalha "
         "sozinho, como o worm, nem sequestra arquivos, como o ransomware."),
        (0, "Na segunda-feira, os arquivos de um servidor aparecem ilegíveis e surge uma mensagem exigindo pagamento para devolvê-los. O que "
            "aconteceu?",
         ("Um ataque de negação de serviço", "Uma infecção por ransomware", "Um ataque man-in-the-middle", "Uma injeção de SQL"), 1,
         "O ransomware criptografa os dados da vítima e cobra um resgate pela chave. Na negação de serviço o sistema fica fora do ar, mas os "
         "arquivos não são tocados. O melhor preparo é ter backups testados e guardados fora da rede."),
        (0, "Milhares de computadores infectados acessam ao mesmo tempo o site de uma loja, que fica lento e sai do ar. Que ataque é esse?",
         ("Negação de serviço distribuída (DDoS)",
          "Phishing, com mensagens falsas em massa",
          "Injeção de SQL em um formulário do site",
          "Man-in-the-middle em uma rede aberta"), 0,
         "O DDoS esgota a capacidade do serviço para que os usuários de verdade não consigam usá-lo: é um ataque à disponibilidade. Como vem de "
         "muitas origens, bloquear um único endereço não resolve."),
        (0, "Um atacante digita comandos SQL em um campo de login e consegue entrar sem saber a senha. Qual é a principal defesa no código do site?",
         ("Fazer backup do banco de dados toda noite",
          "Pedir que os usuários troquem a senha todo mês",
          "Instalar um certificado e usar HTTPS no site",
          "Usar consultas parametrizadas e validar as entradas"), 3,
         "Na injeção de SQL, o texto digitado vira parte do comando do banco. Consultas parametrizadas mantêm o comando separado dos dados. O "
         "HTTPS só protege o caminho da mensagem e não impede o ataque, e achar que impede é o erro mais comum."),
        (0, "Em um Wi-Fi aberto de um café, um atacante se coloca entre o seu celular e o site que você acessa e passa a ler e alterar o que "
            "trafega. Que ataque é esse?",
         ("Ransomware, que sequestra arquivos",
          "Ataque de dicionário",
          "Man-in-the-middle (homem no meio)",
          "Negação de serviço, que derruba o site"), 2,
         "No man-in-the-middle o atacante intercepta a conversa entre duas partes e pode ler ou alterar os dados. Sites com HTTPS válido e uma VPN "
         "reduzem o risco em redes abertas. O modo anônimo do navegador não protege contra isso."),
        # 1: Criptografia e dados
        (1, "Qual característica descreve a criptografia simétrica?",
         ("Usa a mesma chave para cifrar e para decifrar",
          "Usa um par de chaves: uma pública e uma privada",
          "Gera um resultado de tamanho fixo que não pode ser revertido",
          "Dispensa chaves, porque o algoritmo é mantido em segredo"), 0,
         "Na simétrica as duas pontas compartilham a mesma chave secreta: ela é rápida e boa para muitos dados, mas pede um jeito seguro de "
         "combinar a chave. O par público e privado é a assimétrica, e o resultado fixo e irreversível é o hash."),
        (1, "Bruno quer enviar uma mensagem confidencial a Ana usando criptografia assimétrica. Com qual chave ele deve cifrar a mensagem?",
         ("A chave privada de Ana", "A chave privada de Bruno", "A chave pública de Ana", "A chave pública de Bruno"), 2,
         "Só Ana tem a chave privada que decifra o que foi cifrado com a pública dela. Cifrar com uma chave privada não dá sigilo, porque a "
         "pública correspondente é conhecida por todos."),
        (1, "Você baixa um programa e compara o hash do arquivo com o valor publicado pelo fabricante. O que essa comparação confere?",
         ("Se o arquivo foi cifrado com uma chave forte",
          "Se o seu computador está livre de malware",
          "Se o programa tem licença de uso regular",
          "Se o arquivo está íntegro, igual ao original"), 3,
         "Se o arquivo mudar em um único bit, o hash muda por completo. Hashes iguais indicam que o arquivo não foi alterado nem corrompido no "
         "caminho. O hash não cifra nada e não diz se o programa em si é seguro."),
        (1, "Qual chave Ana usa para criar a assinatura digital de um documento, de modo que todos possam confirmar que foi ela quem assinou?",
         ("A chave pública de Ana",
          "A chave privada de Ana",
          "Uma chave simétrica que só Ana e o destinatário conhecem",
          "O hash do documento, calculado sem usar chave"), 1,
         "A assinatura é feita com a chave privada, que só Ana possui, e qualquer pessoa confere com a chave pública dela. Assim se prova quem "
         "assinou e que o documento não mudou depois. Confundir a assinatura com a cifragem é o erro mais comum."),
        (1, "Para que serve uma autoridade certificadora (CA)?",
         ("Guardar em um cofre central as senhas de todos os usuários da empresa",
          "Bloquear as conexões suspeitas que chegam da internet à rede da empresa",
          "Copiar os dados dos servidores para outro prédio, longe do original",
          "Emitir certificados que ligam uma chave pública a uma identidade"), 3,
         "Se o certificado de um site foi assinado por uma CA em que o navegador confia, ele aceita que a chave pública pertence mesmo àquele "
         "site. Guardar senhas, filtrar conexões e fazer cópias de segurança são outras funções."),
        (1, "Um site de golpe mostra o cadeado de HTTPS no navegador. O que o cadeado garante?",
         ("Que o site é confiável e foi aprovado por uma autoridade do governo",
          "Que a conexão com o site está criptografada",
          "Que o computador do usuário está livre de vírus",
          "Que o site protege os dados do usuário depois de recebê-los"), 1,
         "O cadeado mostra que os dados viajam cifrados entre o navegador e o servidor e que o certificado foi aceito. Não diz nada sobre a "
         "honestidade do site nem sobre o que ele faz com os dados depois, e golpistas também conseguem certificados. Tratar o cadeado como selo "
         "de confiança é o erro mais comum."),
        (1, "Um notebook da empresa com dados de clientes foi roubado. Qual medida, aplicada antes do roubo, mais reduz o risco de vazamento?",
         ("Backup diário dos arquivos na nuvem",
          "Antivírus com as definições em dia",
          "Criptografia do disco inteiro",
          "Firewall ligado no sistema"), 2,
         "Com o disco criptografado, quem leva o aparelho não consegue ler os dados sem a chave. O backup ajuda a recuperar os arquivos, mas não "
         "impede que o ladrão os leia, e confundir as duas coisas é o erro mais comum."),
        (1, "Na regra de backup 3-2-1, o que cada número representa?",
         ("3 cópias dos dados, em 2 tipos de mídia, sendo 1 fora do local",
          "3 backups por dia, 2 por semana e 1 por mês",
          "2 cópias dos dados, em 3 tipos de mídia, sendo 1 fora do local",
          "3 cópias dos dados, na mesma mídia, sendo 2 fora do local"), 0,
         "A regra pede 3 cópias (o original e 2 backups), em 2 tipos diferentes de mídia, com 1 cópia fora do local, para que um incêndio, um "
         "roubo ou um ransomware não destrua tudo. Os números não são a frequência dos backups, que é um erro comum."),
        # 2: Identidade e acesso
        (2, "Qual exemplo descreve AUTORIZAÇÃO, e não autenticação?",
         ("Digitar o nome de usuário e a senha para entrar no sistema",
          "Usar a impressão digital para desbloquear o celular",
          "Receber um código por mensagem para confirmar o login",
          "Liberar para o usuário só a leitura da pasta de vendas"), 3,
         "Autenticação confirma quem você é (senha, digital, código). Autorização define o que você pode fazer depois de entrar, como só ler uma "
         "pasta. Entrar no sistema não significa poder fazer tudo, e misturar os dois termos é o erro mais comum."),
        (2, "Qual opção é um exemplo real de autenticação de dois fatores?",
         ("Senha e uma pergunta secreta, como o nome do primeiro pet",
          "Senha e um código gerado em um aplicativo do celular",
          "Duas senhas diferentes, digitadas uma depois da outra",
          "Nome de usuário e senha, digitados juntos na mesma tela"), 1,
         "Os fatores têm de ser de tipos diferentes: algo que você sabe (senha), algo que você tem (celular, chave) ou algo que você é (digital, "
         "rosto). Senha e pergunta secreta são os dois 'algo que você sabe', então valem como um fator só, e esse é o erro mais comum."),
        (2, "Um estagiário só precisa consultar relatórios, mas recebeu acesso de administrador 'para não ter de pedir nada'. Qual princípio de "
            "segurança foi violado?",
         ("Separação de funções", "Não repúdio", "Menor privilégio", "Redundância"), 2,
         "No menor privilégio, cada pessoa recebe só o acesso de que precisa para o trabalho. Se a conta do estagiário for invadida, o estrago "
         "fica limitado. A separação de funções é outra ideia: dividir uma tarefa crítica entre pessoas diferentes."),
        (2, "A empresa cria perfis como 'Financeiro' e 'Suporte', cada um com as permissões do cargo, e coloca cada funcionário no seu perfil. Que "
            "modelo é esse?",
         ("Controle de acesso baseado em função (RBAC)",
          "Login único (SSO)",
          "Autenticação biométrica",
          "Controle em que o dono de cada arquivo decide quem acessa"), 0,
         "No RBAC as permissões ficam ligadas à função, não à pessoa: quem muda de cargo muda de perfil, e fica fácil conferir e revogar acessos. "
         "SSO e biometria tratam de como se entra, não do que cada pessoa pode fazer."),
        (2, "Qual é o principal risco do login único (SSO), que a empresa precisa compensar?",
         ("O SSO impede o uso de autenticação de dois fatores",
          "O SSO exige uma senha diferente em cada sistema",
          "Uma conta roubada abre todos os sistemas ligados a ela",
          "O SSO deixa de registrar quem acessou cada sistema"), 2,
         "O SSO reduz o número de senhas, mas concentra o acesso: uma conta roubada abre vários sistemas de uma vez. Por isso essa conta deve ter "
         "MFA e monitoramento. O SSO não impede o MFA e não desliga os registros de acesso."),
        (2, "No ataque de 'preenchimento de credenciais', criminosos usam e-mails e senhas vazados de um site para tentar entrar em contas de "
            "outros serviços. Qual hábito do usuário mais reduz o dano?",
         ("Usar uma senha diferente em cada serviço",
          "Usar uma senha muito longa, mas igual em todos os serviços",
          "Trocar de endereço de e-mail todo ano",
          "Guardar as senhas em um arquivo de texto no computador"), 0,
         "Quando a mesma senha se repete, um vazamento abre todas as outras contas. Uma senha longa ajuda, mas não resolve se for reaproveitada. "
         "Um gerenciador de senhas facilita ter uma senha diferente em cada lugar."),
        (2, "Como um sistema deve guardar as senhas dos usuários?",
         ("Em texto puro, numa tabela protegida por senha",
          "Só o hash de cada senha, com um valor aleatório (sal)",
          "Codificadas em Base64, que embaralha o texto",
          "Criptografadas com uma chave guardada no mesmo servidor"), 1,
         "O hash não pode ser revertido, e o sal faz com que senhas iguais gerem hashes diferentes, o que atrapalha tabelas prontas de hashes. Se "
         "o banco vazar, as senhas não aparecem em texto. Base64 é só uma codificação e não protege nada."),
        (2, "Um funcionário foi desligado da empresa hoje. O que fazer com as contas e os acessos dele?",
         ("Manter tudo ativo por 90 dias, caso ele volte",
          "Deixar as contas ativas até ele devolver o computador",
          "Trocar só o nome da conta e passar o acesso para quem for contratado",
          "Desativar os acessos dele no mesmo dia e registrar o que foi feito"), 3,
         "Contas de quem saiu são um risco: o ex-funcionário, ou quem roubar a senha, pode usá-las. O certo é desativar no mesmo dia e recolher "
         "equipamentos e crachás. Reaproveitar a conta para outra pessoa mistura os registros de quem fez o quê."),
        # 3: Segurança de rede e sistemas
        (3, "Qual é a função principal de um firewall?",
         ("Remover vírus de arquivos que já estão no computador",
          "Permitir ou bloquear conexões de rede conforme regras",
          "Guardar cópias de segurança dos servidores",
          "Criptografar os arquivos do disco"), 1,
         "O firewall fica entre redes, ou no próprio computador, e decide pelas regras o que pode entrar e sair. Remover vírus é tarefa do "
         "antivírus, e achar que o firewall faz tudo é o erro mais comum."),
        (3, "Por que é boa prática ligar o Wi-Fi dos visitantes em uma rede separada da rede interna?",
         ("Para deixar a internet dos funcionários mais rápida",
          "Para os visitantes poderem usar as impressoras da empresa",
          "Para dispensar a senha do Wi-Fi interno",
          "Para um aparelho infectado não alcançar os servidores"), 3,
         "Separar redes (segmentação) limita o estrago: o que acontece em uma não chega direto à outra, a não ser pelas regras que a empresa "
         "permitir. Velocidade não é o motivo principal."),
        (3, "Uma funcionária em casa precisa acessar um sistema interno da empresa pela internet, sem que o tráfego possa ser lido no caminho. O "
            "que ela deve usar?",
         ("VPN (rede privada virtual)", "DHCP (entrega de endereços IP)", "DNS (tradução de nomes)", "NAT (tradução de endereços)"), 0,
         "A VPN cria um túnel criptografado entre o aparelho dela e a rede da empresa. O DNS traduz nomes, o DHCP entrega endereços e o NAT traduz "
         "endereços: nenhum deles cifra o tráfego."),
        (3, "Um sistema que analisa o tráfego e só avisa a equipe quando vê algo suspeito, sem bloquear nada, é um...",
         ("IPS, sistema de prevenção de intrusão", "Balanceador de carga", "IDS, sistema de detecção de intrusão", "Servidor proxy"), 2,
         "O IDS detecta e alerta. O IPS fica no caminho do tráfego e, além de detectar, pode bloquear o que for suspeito. Trocar um pelo outro é o "
         "erro mais comum."),
        (3, "Qual é a ideia central do modelo de 'confiança zero' (zero trust)?",
         ("Cada acesso é verificado, mesmo vindo de dentro da rede",
          "Quem está dentro da rede da empresa é confiável por padrão",
          "Os usuários ficam sem acesso à internet",
          "Um firewall na borda da rede basta para proteger tudo"), 0,
         "Confiança zero é 'nunca confie, sempre verifique': identidade, dispositivo e permissão são conferidos a cada acesso, com o mínimo de "
         "privilégio. Confiar em quem já está dentro da rede é o modelo antigo, que falha quando um aparelho interno é invadido."),
        (3, "Uma falha de um programa já tinha correção publicada havia meses, mas o servidor não foi atualizado e foi invadido por ela. Qual "
            "prática teria evitado o problema?",
         ("Comprar mais largura de banda e memória para o servidor",
          "Pedir que os usuários troquem de senha com mais frequência",
          "Aplicar as correções de segurança (patches) com regularidade",
          "Fazer o backup do servidor com mais frequência"), 2,
         "Muitos ataques usam falhas já conhecidas, para as quais existe correção. Gerenciar patches é testar e aplicar as atualizações logo, "
         "começando pelas mais críticas. Backup ajuda a recuperar, mas não impede a invasão."),
        (3, "Qual é a diferença entre um scan de vulnerabilidades e um teste de intrusão (pentest)?",
         ("O scan invade os sistemas; o pentest só lista as falhas encontradas",
          "Os dois são a mesma coisa, só mudam de nome nos relatórios",
          "O scan só serve para redes sem fio; o pentest, para sites",
          "O scan lista falhas; o pentest tenta explorá-las, com autorização"), 3,
         "O scan é automático e lista possíveis falhas. O pentest é feito por um profissional autorizado por escrito, que tenta explorar as falhas "
         "para ver até onde um atacante chegaria. Nunca teste sistemas sem autorização."),
        # 4: Risco, resposta a incidentes e boas práticas
        (4, "Um funcionário altera, sem autorização, o valor de uma nota fiscal já registrada no sistema. Qual pilar da tríade CIA foi violado?",
         ("Integridade", "Confidencialidade", "Disponibilidade", "Autenticação"), 0,
         "Integridade é a garantia de que os dados são confiáveis e não foram alterados sem autorização. Se a lista de notas vazasse, o pilar "
         "atingido seria a confidencialidade, e se o sistema saísse do ar, a disponibilidade."),
        (4, "Qual conceito impede que alguém negue, depois, ter enviado uma mensagem ou feito uma operação?",
         ("Confidencialidade", "Disponibilidade", "Não repúdio", "Redundância"), 2,
         "Não repúdio é a prova de quem fez o quê, obtida com assinaturas digitais e registros (logs) confiáveis. A confidencialidade só impede "
         "que outras pessoas leiam e não prova a autoria."),
        (4, "Qual alternativa distingue corretamente ameaça de vulnerabilidade?",
         ("Ameaça é uma falha no sistema; vulnerabilidade é quem tenta explorá-la",
          "Ameaça é o que pode causar dano; vulnerabilidade é uma fraqueza explorável",
          "Os dois termos significam exatamente a mesma coisa, com nomes diferentes",
          "Ameaça é um controle de segurança; vulnerabilidade é um tipo de backup"), 1,
         "Um servidor sem atualização tem uma vulnerabilidade, e o criminoso que pode explorá-la é a ameaça. O risco é a chance de isso acontecer, "
         "junto com o dano que causaria. Trocar os dois conceitos é o erro mais comum."),
        (4, "Uma empresa contrata um seguro contra prejuízos de ataques cibernéticos. Qual resposta ao risco é essa?",
         ("Aceitar", "Evitar", "Mitigar", "Transferir"), 3,
         "Transferir é passar parte do prejuízo para outra parte, como uma seguradora. O seguro não reduz a chance de o ataque acontecer: isso "
         "seria mitigar, com controles como patches e MFA."),
        (4, "Um computador infectado por malware é isolado da rede para o ataque não se espalhar. Em qual fase do tratamento do incidente isso "
            "acontece?",
         ("Erradicação", "Contenção", "Recuperação", "Preparação"), 1,
         "Contenção é limitar o estrago: isolar o aparelho, bloquear contas ou fechar portas. A erradicação vem depois e remove a causa, que é o "
         "malware e a falha usada, e a recuperação volta tudo a funcionar. Antes de apagar ou reinstalar, registre o que foi feito."),
        (4, "Qual sequência apresenta as fases da resposta a incidentes na ordem correta?",
         ("Preparação, contenção, detecção, erradicação, recuperação, lições aprendidas",
          "Preparação, detecção, erradicação, contenção, recuperação, lições aprendidas",
          "Preparação, detecção, contenção, recuperação, erradicação, lições aprendidas",
          "Preparação, detecção, contenção, erradicação, recuperação, lições aprendidas"), 3,
         "Primeiro se prepara (plano, equipe, ferramentas), depois se detecta o incidente, contém o estrago, erradica a causa, recupera os "
         "sistemas e, no fim, aprende com o caso. Não dá para conter o que ainda não foi detectado, nem recuperar antes de remover a causa."),
        (4, "Uma empresa usa firewall, antivírus, MFA, backups e treinamento dos funcionários, em vez de depender de um único controle. Que "
            "princípio isso representa?",
         ("Defesa em profundidade", "Menor privilégio", "Não repúdio", "Separação de funções"), 0,
         "Defesa em profundidade são várias camadas de proteção: se uma falhar, as outras ainda seguram o ataque. Nenhum controle sozinho é "
         "perfeito, e depender de um só é o erro mais comum."),
        (4, "Qual é o objetivo de uma auditoria de conformidade?",
         ("Invadir os sistemas para mostrar que eles têm falhas",
          "Instalar as atualizações de segurança dos servidores",
          "Conferir se a empresa cumpre as leis, normas e políticas",
          "Descobrir quem causou um incidente de segurança"), 2,
         "A auditoria compara o que a empresa faz com o que as leis, as normas e as políticas exigem, usando evidências como registros e "
         "configurações. Invadir para provar falhas é o teste de intrusão, que é outra coisa."),
        (4, "Qual medida mais reduz o risco de funcionários caírem em golpes de engenharia social?",
         ("Comprar um segundo firewall para a entrada da rede",
          "Treinar as pessoas, com exemplos e simulações de golpes",
          "Proibir o uso de e-mail no trabalho",
          "Trocar a senha do Wi-Fi da empresa todo mês"), 1,
         "Esses golpes miram pessoas, não máquinas: ajuda ensinar a reconhecer sinais como urgência, pedido estranho e remetente falso, mostrar "
         "como reportar e testar com simulações. Um firewall não impede alguém de entregar a própria senha."),
    ),
}
