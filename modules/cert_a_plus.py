"""Banco de treino da CompTIA A+ (suporte técnico de entrada): 40 questões PRÓPRIAS, escritas para estudar neste app, cada uma com uma só
resposta certa e o porquê. Não são questões reais de prova nem foram copiadas de material de prova ou de 'dumps', e não cobrem tudo o que o
exame cobre: os exames mudam de versão, então confira o guia de objetivos atual no site oficial da CompTIA. Módulo só de dados (sem lógica):
quem monta o simulado lê CERTIFICACAO.

Formato de cada questão: (índice do domínio, enunciado, quatro alternativas, índice da certa de 0 a 3, o porquê)."""

CERTIFICACAO = {
    "id": "a_plus",
    "nome": "CompTIA A+",
    "para_quem": "Quem quer começar em suporte técnico: help desk, técnico de informática e manutenção de computadores.",
    "dominios": ("Hardware", "Dispositivos móveis e impressoras", "Redes básicas", "Sistemas operacionais e ferramentas", "Segurança",
                 "Solução de problemas e prática profissional"),
    "questoes": (
        # --- 0. Hardware ---
        (0, "Qual destas memórias perde todo o conteúdo quando o computador é desligado?",
         ("Memória RAM", "SSD", "Disco rígido (HD)", "Pen drive"), 0,
         "A RAM é a memória de trabalho: só guarda os dados enquanto recebe energia, ao contrário de SSD, HD e pen drive, que guardam os arquivos "
         "mesmo desligados. Erro comum: chamar de 'memória' o lugar onde os arquivos ficam."),
        (0, "Para que serve a pasta térmica entre o processador e o cooler?",
         ("Colar o cooler no processador para ele não soltar", "Isolar o processador contra descargas elétricas",
          "Aumentar a velocidade do processador", "Ajudar o calor a passar do processador para o cooler"), 3,
         "A pasta preenche as pequenas falhas entre as duas superfícies e melhora a passagem do calor; ela não cola, não protege contra descargas "
         "e não acelera nada. Erro comum: passar pasta demais, quando basta uma camada fina."),
        (0, "Qual nível de RAID faz o espelhamento, gravando os mesmos dados em dois discos?",
         ("RAID 0", "RAID 5", "RAID 1", "RAID 6"), 2,
         "No RAID 1 cada disco guarda uma cópia igual, então os dados continuam disponíveis se um deles falhar. O RAID 0 divide os dados para "
         "ganhar velocidade e não protege nada; o erro comum é achar que 'dois discos' significa mais segurança."),
        (0, "Você vai trocar o processador de um computador. O que precisa conferir antes de comprar o novo?",
         ("Se o novo processador tem o mesmo número de núcleos do antigo", "Se o monitor está ligado na saída de vídeo da placa-mãe",
          "Se a memória RAM é do mesmo fabricante do processador", "Se a placa-mãe aceita esse processador (soquete e chipset)"), 3,
         "O processador só encaixa e funciona se o soquete for o mesmo e se a placa-mãe o suportar, o que o fabricante da placa informa na lista de "
         "processadores compatíveis. Erro comum: comprar só pelo desempenho, sem olhar essa lista."),
        (0, "Qual item protege as peças contra descarga eletrostática enquanto você trabalha dentro do computador?",
         ("Óculos de proteção para os olhos", "Pulseira antiestática presa ao gabinete", "Luvas de couro para segurar as peças",
          "Fita isolante nos cabos de energia"), 1,
         "A pulseira liga você ao metal do gabinete e descarrega a estática aos poucos, antes que ela queime uma peça; óculos protegem os olhos, "
         "não os componentes. Erro comum: mexer nas peças logo depois de andar sobre carpete, sem se descarregar antes."),
        (0, "Sempre que o computador fica desligado da tomada, o relógio volta para uma data antiga. Qual peça trocar?",
         ("A pilha da placa-mãe (bateria CMOS)", "A fonte de alimentação do computador", "O módulo de memória RAM instalado",
          "O cooler do processador (ventoinha)"), 0,
         "Uma pilha pequena na placa-mãe mantém o relógio e as configurações do BIOS/UEFI quando o computador está sem energia; ao acabar, a data se "
         "perde. Erro comum: culpar a fonte de alimentação ou o sistema operacional."),
        (0, "Você quer iniciar o computador por um pen drive de instalação. Onde se escolhe o dispositivo de boot?",
         ("No Gerenciador de Tarefas, na aba de inicialização", "No BIOS/UEFI, ou no menu de boot da placa-mãe",
          "No Gerenciador de Dispositivos, na aba do pen drive", "No antivírus, na opção de proteção da inicialização"), 1,
         "O BIOS/UEFI controla a ordem de boot e é aberto logo ao ligar, por uma tecla que varia conforme o fabricante (como Del, F2 ou F12). "
         "Erro comum: perder o momento de apertar a tecla e deixar o sistema atual iniciar."),
        (0, "O que faz a fonte de alimentação de um computador de mesa?",
         ("Guarda energia para manter o computador ligado numa queda de luz", "Controla a temperatura das peças dentro do gabinete",
          "Converte a energia da tomada em corrente contínua para as peças", "Aumenta a tensão da tomada para as peças trabalharem mais rápido"), 2,
         "A fonte transforma a corrente alternada da tomada em corrente contínua de baixa tensão (como 12 V, 5 V e 3,3 V) para a placa-mãe e as outras "
         "peças. Quem mantém o computador ligado numa queda de luz é o nobreak, outro equipamento; o erro comum é confundir os dois."),
        # --- 1. Dispositivos móveis e impressoras ---
        (1, "A bateria de lítio de um celular está inchada. O que fazer?",
         ("Apertar a bateria com cuidado até ela voltar ao tamanho normal", "Furar a bateria bem devagar para soltar o gás que se acumulou",
          "Continuar usando normalmente, mas carregar só durante o dia", "Parar de usar e de carregar, e levar a um ponto de descarte"), 3,
         "Bateria inchada pode vazar, pegar fogo ou explodir: não se carrega, não se aperta, não se fura, e ela vai para um ponto de descarte ou para "
         "a assistência, nunca para o lixo comum. Erro comum: achar que dá para 'consertar' a bateria e seguir usando."),
        (1, "Qual tecnologia permite pagar encostando o celular na máquina de cartão, a poucos centímetros?",
         ("NFC", "Bluetooth", "GPS", "Wi-Fi"), 0,
         "O NFC só funciona a poucos centímetros, o que ajuda na segurança dos pagamentos por aproximação. O Bluetooth alcança alguns metros e serve "
         "para fones e teclados; o erro comum é confundir os dois."),
        (1, "Qual ferramenta permite à empresa apagar à distância um celular de trabalho perdido?",
         ("VPN (rede privada virtual)", "MDM (gestão de dispositivos móveis)", "Servidor DHCP (entrega endereços IP)",
          "Firewall de rede (filtra o tráfego)"), 1,
         "O MDM aplica regras de senha e criptografia nos aparelhos da empresa, localiza o celular e permite apagá-lo se for perdido. A VPN só protege "
         "a conexão e o DHCP entrega endereços IP; o erro comum é achar que a VPN controla o aparelho."),
        (1, "Qual peça da impressora laser fixa o toner no papel com calor e pressão?",
         ("Tambor de imagem", "Rolo de coleta de papel", "Cabeçote de impressão", "Fusor"), 3,
         "O fusor aquece e prensa o papel para derreter o toner e fixá-lo; se ele falha, o toner sai borrando ao toque. O tambor forma a imagem com "
         "carga elétrica e o rolo de coleta só puxa o papel; o erro comum é confundir tambor com fusor."),
        (1, "A fila de impressão trava e a impressora não imprime nada. Qual serviço do Windows costuma ser reiniciado?",
         ("Windows Update", "Agendador de Tarefas", "Spooler de impressão", "Cliente DNS"), 2,
         "O spooler guarda os trabalhos de impressão na fila; reiniciá-lo (e limpar a fila, se preciso) resolve a maioria dos travamentos. "
         "Erro comum: reinstalar o driver ou trocar a impressora sem olhar a fila antes."),
        (1, "Uma impressora de jato de tinta imprime com listras e cores faltando. O que costuma resolver?",
         ("Limpar os bicos e imprimir uma página de teste", "Trocar o cabo USB por um cabo novo e mais curto",
          "Reinstalar o sistema operacional do computador", "Trocar o rolo de coleta de papel da impressora"), 0,
         "Tinta seca nos bicos do cabeçote é a causa mais comum de listras e falhas de cor, e a limpeza pelo software ou pelo painel da impressora "
         "costuma resolver. Erro comum: culpar o cabo, o driver ou o computador antes de limpar os bicos."),
        # --- 2. Redes básicas ---
        (2, "Qual equipamento liga a rede local a outra rede, como a internet?",
         ("Switch", "Hub", "Roteador", "Patch panel"), 2,
         "O roteador encaminha o tráfego entre redes diferentes; o switch e o hub só ligam equipamentos da mesma rede, e o patch panel apenas "
         "organiza os cabos. Erro comum: achar que o switch leva a rede até a internet."),
        (2, "Qual endereço identifica a placa de rede e normalmente vem gravado de fábrica?",
         ("Endereço IP", "Máscara de sub-rede", "Gateway padrão", "Endereço MAC"), 3,
         "O endereço MAC é o identificador físico da placa de rede, formado por 6 pares de números e letras (hexadecimal). O IP, ao contrário, é "
         "configurado e muda conforme a rede; o erro comum é confundir os dois."),
        (2, "Qual comando do Windows pede um novo endereço IP ao servidor DHCP?",
         ("ipconfig /renew", "ipconfig /flushdns", "ipconfig /all", "nslookup"), 0,
         "O '/renew' renova o endereço com o servidor DHCP (muita gente usa antes o '/release', que devolve o endereço atual). O '/flushdns' só limpa "
         "a memória de nomes e o '/all' apenas mostra os dados; o erro comum é usar '/flushdns' para problema de endereço."),
        (2, "Um computador está com o endereço 169.254.20.7 e não acessa a internet. O que isso indica?",
         ("Que ele recebeu um endereço fixo escolhido pelo administrador", "Que ele não achou o servidor DHCP e se deu um endereço automático",
          "Que ele está ligado direto ao provedor, com endereço público", "Que ele está conectado à rede da empresa por VPN"), 1,
         "Endereços 169.254.x.x são criados pelo próprio Windows (APIPA) quando o DHCP não responde, e só servem na rede local. Confira o cabo, o Wi-Fi "
         "e o roteador ou servidor DHCP; o erro comum é tratá-lo como endereço válido e procurar o defeito no navegador."),
        (2, "Qual ferramenta confere se os fios de um cabo de rede recém-crimpado estão na ordem certa?",
         ("Alicate de crimpagem", "Chave de fenda", "Testador de cabos", "Pulseira antiestática"), 2,
         "O testador de cabos mostra, fio a fio, se cada pino de uma ponta liga ao pino certo da outra. O alicate só prende o conector ao cabo; o erro "
         "comum é achar que, se o conector encaixou, o cabo está bom."),
        (2, "Por que uma impressora de rede compartilhada deve ter IP fixo, ou uma reserva no DHCP?",
         ("Para a impressora imprimir mais rápido que as outras", "Para o endereço não mudar e os computadores a acharem",
          "Para não precisar de driver instalado nos computadores", "Para poder usar o Wi-Fi sem precisar de senha"), 1,
         "Se o endereço da impressora mudar, os computadores configurados com o endereço antigo deixam de achá-la. O IP fixo não acelera a impressão "
         "nem dispensa o driver; o erro comum é deixar a impressora pegar qualquer endereço do DHCP e depois estranhar quando ela 'some'."),
        # --- 3. Sistemas operacionais e ferramentas ---
        (3, "Qual ferramenta do Windows marca com um alerta amarelo o dispositivo com problema de driver?",
         ("Gerenciador de Tarefas", "Visualizador de Eventos", "Gerenciamento de Disco", "Gerenciador de Dispositivos"), 3,
         "O Gerenciador de Dispositivos lista o hardware e destaca o que está sem driver ou com erro; por ali você atualiza, desfaz ou reinstala o "
         "driver. O Gerenciador de Tarefas mostra só os programas em uso; o erro comum é procurar o driver nele."),
        (3, "Qual comando do Windows verifica os arquivos do sistema e troca os que estão corrompidos?",
         ("sfc /scannow", "chkdsk", "ipconfig /all", "tasklist"), 0,
         "O 'sfc /scannow' confere os arquivos protegidos do Windows e substitui os danificados por cópias boas (rode como administrador). O chkdsk "
         "confere o disco e o sistema de arquivos, não os arquivos do Windows; o erro comum é trocar um pelo outro."),
        (3, "Um vídeo de 6 GB não copia para um pen drive formatado em FAT32. Por quê?",
         ("O pen drive precisa estar em FAT32 para guardar arquivos grandes", "O Windows só copia vídeos por cabo, nunca por pen drive",
          "O FAT32 não aceita arquivos maiores que 4 GB", "O arquivo de vídeo está infectado por vírus"), 2,
         "No FAT32 cada arquivo pode ter no máximo 4 GB; formatar o pen drive em exFAT ou NTFS resolve (a formatação apaga tudo, então copie o que há "
         "nele antes). Erro comum: achar que o pen drive está com defeito."),
        (3, "Qual comando do Linux muda as permissões de um arquivo (ler, escrever, executar)?",
         ("chown", "chmod", "grep", "mkdir"), 1,
         "O chmod define quem pode ler, escrever e executar um arquivo, enquanto o chown troca o dono dele. Erro comum: confundir os dois, porque os "
         "nomes são parecidos."),
        (3, "Depois de instalar um driver novo, o Windows trava ao iniciar. Qual modo de inicialização ajuda a consertar?",
         ("Modo de segurança", "Modo de suspensão", "Modo de hibernação", "Modo de economia de bateria"), 0,
         "O modo de segurança inicia o Windows só com os drivers e serviços básicos, o que permite remover ou desfazer o driver problemático. "
         "Suspensão e hibernação servem para poupar energia, não para diagnosticar; o erro comum é reinstalar o Windows antes de tentar isso."),
        (3, "Onde ver os erros e avisos que o Windows registrou, para descobrir por que um programa falhou?",
         ("Gerenciador de Tarefas", "Visualizador de Eventos", "Editor do Registro", "Opções de Energia"), 1,
         "O Visualizador de Eventos guarda o histórico de erros, avisos e informações do sistema e dos programas, com data e hora. O Gerenciador de "
         "Tarefas só mostra o que está acontecendo agora; o erro comum é procurar o histórico de falhas nele."),
        (3, "Um Windows de 32 bits em um computador com 8 GB de RAM usa só cerca de 3 GB. Por quê?",
         ("Metade da memória fica reservada para o disco", "Os módulos de memória estão com defeito",
          "A memória virtual no disco substitui parte da RAM", "Sistemas de 32 bits enxergam no máximo cerca de 4 GB"), 3,
         "Um sistema de 32 bits só consegue endereçar cerca de 4 GB, e parte disso fica reservada ao hardware; para usar os 8 GB é preciso a versão de "
         "64 bits. Erro comum: achar que a memória está com defeito."),
        # --- 4. Segurança ---
        (4, "Um e-mail avisa que sua conta será bloqueada e manda clicar em um link para 'confirmar a senha'. O que é isso?",
         ("Adware", "Rootkit", "Phishing", "Ataque de força bruta"), 2,
         "Phishing é a fraude que imita uma empresa conhecida para a pessoa entregar senha ou dados; o certo é não clicar e abrir o serviço digitando "
         "o endereço no navegador. Erro comum: clicar no link só para 'conferir' se é verdade."),
        (4, "Qual tipo de malware cifra os arquivos do usuário e cobra pagamento para devolvê-los?",
         ("Spyware", "Ransomware", "Adware", "Worm (verme)"), 1,
         "O ransomware 'sequestra' os arquivos com criptografia e exige um resgate; uma defesa essencial é ter backup guardado fora do computador. "
         "Erro comum: confundir com o spyware, que só espiona o que a pessoa faz."),
        (4, "O que torna a autenticação em dois fatores (MFA) mais segura que só a senha?",
         ("Exige senhas com mais de 20 caracteres", "Troca a senha sozinha a cada acesso", "Pede uma segunda prova, como um código no celular",
          "Guarda a senha criptografada dentro do roteador"), 2,
         "Mesmo que roubem a senha, falta o segundo fator: algo que você tem (o celular) ou algo que você é (a digital). Duas senhas não formam dois "
         "fatores, porque as duas são 'algo que você sabe'; esse é o erro comum."),
        (4, "Qual é a forma mais segura de descartar um HD que guardou dados da empresa?",
         ("Destruir o disco fisicamente, como triturando-o", "Formatar o disco pelo Windows e jogá-lo fora",
          "Apagar os arquivos e esvaziar a lixeira", "Doar o disco depois de reiniciar o computador"), 0,
         "Formatar ou apagar arquivos só marca o espaço como livre, e programas de recuperação conseguem trazer os dados de volta; destruir o disco "
         "(ou fazer um apagamento seguro e certificado) impede isso. Erro comum: achar que a formatação rápida apaga tudo."),
        (4, "Qual tipo de conta é mais seguro usar no dia a dia?",
         ("Conta de administrador, para não ver pedidos de senha", "Conta de administrador sem senha, para entrar mais rápido",
          "Conta única compartilhada por toda a equipe", "Conta de usuário padrão, sem poderes de administrador"), 3,
         "Com a conta padrão, um malware que roda junto com você não consegue mudar o sistema nem instalar programas sem a senha de um administrador "
         "(princípio do menor privilégio). Erro comum: usar sempre o administrador 'para facilitar'."),
        (4, "Um computador do escritório parece infectado e o vírus pode se espalhar pela rede. Qual é a primeira ação segura?",
         ("Copiar todos os arquivos para o servidor da empresa", "Desconectar o computador da rede (cabo e Wi-Fi)",
          "Continuar usando, para ver se o problema reaparece", "Instalar outro antivírus por cima do atual"), 1,
         "Isolar da rede impede que o vírus se espalhe e que o invasor continue mandando comandos; a limpeza e a restauração vêm depois. "
         "Erro comum: copiar arquivos para o servidor, o que pode levar o malware junto."),
        # --- 5. Solução de problemas e prática profissional ---
        (5, "Qual é a ordem correta do método de solução de problemas?",
         ("Teoria da causa, identificar o problema, testar, aplicar a solução, documentar, verificar",
          "Identificar o problema, teoria da causa, testar, plano e solução, verificar, documentar",
          "Identificar o problema, aplicar a solução, teoria da causa, testar, documentar, verificar",
          "Documentar, identificar o problema, teoria da causa, testar, aplicar a solução, verificar"), 1,
         "Primeiro se entende o problema (perguntando ao usuário e vendo o que mudou); depois vêm a teoria da causa provável, o teste, o plano de ação "
         "com a correção, a verificação de que tudo funciona e, por fim, o registro do que foi feito. Erro comum: trocar peças antes de testar uma teoria."),
        (5, "Você testou a sua teoria e ela não se confirmou. O que fazer?",
         ("Criar outra teoria ou passar o chamado a quem sabe mais", "Aplicar a mesma solução mesmo assim, para ver se funciona",
          "Fechar o chamado sem avisar o usuário", "Trocar todas as peças do equipamento de uma vez"), 0,
         "Teoria não confirmada volta ao passo da teoria: pense em outra causa provável ou escale o chamado se o problema passa do seu nível. "
         "Erro comum: insistir na primeira ideia e aplicar a correção assim mesmo, o que pode piorar a situação."),
        (5, "Antes de trocar uma peça dentro de um computador de mesa, o que fazer?",
         ("Deixá-lo ligado, para testar a peça nova na hora", "Colocá-lo em modo de suspensão", "Tirar apenas o cabo do monitor",
          "Desligá-lo e tirar o cabo de energia da tomada"), 3,
         "Com o cabo na tomada, parte da placa-mãe continua com energia mesmo 'desligada', o que pode danificar a peça; em notebooks de bateria "
         "removível, tire também a bateria. Erro comum: achar que desligar pelo botão ou suspender o computador basta."),
        (5, "Um usuário pede que você reinstale o sistema do computador dele. O que fazer antes?",
         ("Formatar o disco logo, para ganhar tempo na instalação", "Atualizar o BIOS da placa-mãe antes de qualquer coisa",
          "Garantir que os arquivos dele têm cópia de segurança", "Trocar a senha do Wi-Fi para evitar acessos indevidos"), 2,
         "A reinstalação pode apagar tudo: confirme com o usuário o que precisa ser guardado e faça ou confira o backup antes de começar. "
         "Erro comum: começar pelo trabalho técnico e descobrir tarde que não havia cópia dos arquivos."),
        (5, "O usuário está irritado porque o computador parou antes de uma reunião. Qual é a melhor atitude?",
         ("Pedir que ele fale mais baixo e espere a sua vez", "Usar termos técnicos para mostrar que você domina o assunto",
          "Dizer que o problema foi causado por algo que ele fez", "Manter a calma, ouvir sem interromper e dizer como vai ajudar"), 3,
         "Ouvir com calma e mostrar que o caso é importante reduz a tensão e traz informações úteis para o diagnóstico; culpar o usuário ou usar "
         "jargão piora o clima. Erro comum: levar a irritação para o lado pessoal."),
        (5, "Ao consertar o computador de um colega, você vê uma pasta de documentos pessoais dele. O que fazer?",
         ("Abrir os arquivos rapidamente, para ter certeza de que são seguros", "Copiar a pasta para o seu pen drive, por precaução",
          "Respeitar a privacidade e não abrir nem copiar o que o chamado não exige", "Contar aos outros colegas o que viu, para que fiquem atentos"), 2,
         "Você tem acesso porque o trabalho exige, e só deve usar o que o chamado pede; abrir, copiar ou comentar o conteúdo quebra a confiança e "
         "pode violar a política da empresa. Erro comum: achar que ter acesso dá o direito de olhar."),
        (5, "O conserto vai demorar mais do que o prazo combinado com o usuário. O que fazer?",
         ("Avisar o usuário o quanto antes e combinar um novo prazo", "Esperar que o usuário pergunte para só então explicar",
          "Dizer que já está pronto e terminar depois", "Fechar o chamado e abrir outro, para zerar o prazo"), 0,
         "O usuário precisa se organizar, e avisar cedo com um novo prazo realista mantém a confiança. Erro comum: ficar em silêncio na esperança "
         "de resolver logo."),
    ),
}
