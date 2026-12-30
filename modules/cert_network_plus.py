"""Banco de treino da CompTIA Network+ (redes, nível de entrada): 40 questões PRÓPRIAS, escritas para estudar neste app, cada uma com uma só
resposta certa e o porquê. Não são questões reais de prova nem foram copiadas de material de prova ou de 'dumps', e não cobrem tudo o que o
exame cobre: os exames mudam de versão, então confira o guia de objetivos atual no site oficial da CompTIA. Módulo só de dados (sem lógica):
quem monta o simulado lê CERTIFICACAO.

Formato de cada questão: (índice do domínio, enunciado, quatro alternativas, índice da certa de 0 a 3, o porquê)."""

CERTIFICACAO = {
    "id": "network_plus",
    "nome": "CompTIA Network+",
    "para_quem": "Quem quer trabalhar com redes, como suporte de nível 2, técnico de redes ou analista de infraestrutura júnior, de preferência com a "
                 "base de computadores da A+.",
    "dominios": ("Conceitos de rede", "Endereçamento e serviços", "Infraestrutura e redes sem fio", "Segurança de rede",
                 "Diagnóstico e solução de problemas"),
    "questoes": (
        # --- 0. Conceitos de rede ---
        (0, "Em qual camada do modelo OSI trabalha o roteador, que escolhe o caminho dos pacotes pelo endereço IP?",
         ("Camada 2 (Enlace)", "Camada 3 (Rede)", "Camada 4 (Transporte)", "Camada 1 (Física)"), 1,
         "Endereço IP e roteamento pertencem à camada 3, a de rede. A camada 2 usa o endereço MAC (é onde o switch comum trabalha) e a camada 4 cuida "
         "das portas e conexões, com TCP e UDP; o erro comum é pôr o roteador e o switch na mesma camada."),
        (0, "Como se chama a unidade de dados da camada de enlace, que leva o endereço MAC de origem e o de destino?",
         ("Pacote (packet)", "Segmento (segment)", "Quadro (frame)", "Bit (unidade da camada física)"), 2,
         "Na camada 2 os dados viajam em quadros; na camada 3, em pacotes; na camada 4, em segmentos (TCP) ou datagramas (UDP). "
         "Erro comum: chamar tudo de 'pacote'."),
        (0, "Qual protocolo de transporte confirma a entrega dos dados e reenvia o que se perdeu?",
         ("UDP", "ICMP", "ARP", "TCP"), 3,
         "O TCP abre uma conexão, confirma o que chegou e reenvia o que falhou, por isso é usado em páginas e e-mails. O UDP envia sem confirmar, o que "
         "é mais leve e serve para voz e vídeo ao vivo; o erro comum é achar que o UDP também confirma a entrega."),
        (0, "Qual é a sequência de abertura de uma conexão TCP, o 'aperto de mãos' em três etapas?",
         ("SYN, ACK, FIN", "SYN, SYN-ACK, ACK", "ACK, SYN, RST", "SYN, FIN, ACK"), 1,
         "O cliente envia SYN, o servidor responde SYN-ACK e o cliente fecha com ACK; só então os dados passam. FIN e RST servem para encerrar ou "
         "recusar a conexão; o erro comum é misturar as flags de abertura com as de encerramento."),
        (0, "O que o protocolo ARP faz em uma rede local?",
         ("Traduz nomes de sites em endereços IP", "Entrega endereços IP aos computadores automaticamente", "Cifra o tráfego entre dois equipamentos",
          "Descobre o MAC que corresponde a um endereço IP"), 3,
         "Antes de mandar um quadro, o computador precisa do MAC do destino (ou do roteador): o ARP pergunta a todos 'quem tem este IP?' e guarda a "
         "resposta numa tabela. Traduzir nomes é do DNS e entregar endereços é do DHCP; o erro comum é confundir ARP com DNS."),
        (0, "No modelo OSI, de baixo para cima, qual camada vem logo acima da camada de Rede?",
         ("Transporte", "Enlace", "Sessão", "Aplicação"), 0,
         "A ordem de baixo para cima é Física, Enlace, Rede, Transporte, Sessão, Apresentação e Aplicação, e o Transporte (TCP e UDP) fica entre a "
         "rede, onde está o IP, e a sessão. Erro comum: contar de cima para baixo e escolher a camada de Enlace."),
        # --- 1. Endereçamento e serviços ---
        (1, "Qual destes endereços IPv4 é privado, ou seja, não é roteado na internet?",
         ("172.32.1.1", "172.20.4.9", "192.169.1.5", "11.0.0.1"), 1,
         "As faixas privadas são 10.x.x.x, de 172.16.x.x até 172.31.x.x e 192.168.x.x; os outros três endereços ficam fora delas, mesmo parecendo "
         "quase iguais. Erro comum: achar que qualquer 172.x.x.x ou 192.x.x.x é privado."),
        (1, "Quantos endereços de equipamentos podem ser usados em uma rede /24?",
         ("256", "255", "254", "252"), 2,
         "Uma rede /24 tem 256 endereços, mas o primeiro identifica a rede e o último é o de broadcast, e sobram 254 para os equipamentos. "
         "Erro comum: responder 256."),
        (1, "Você precisa dividir uma rede /24 em duas redes do mesmo tamanho. Qual máscara usar?",
         ("255.255.255.128", "255.255.255.192", "255.255.254.0", "255.255.255.240"), 0,
         "Pegar 1 bit emprestado dos bits de host cria 2 sub-redes: a máscara passa de /24 para /25 (255.255.255.128), com 126 endereços úteis em "
         "cada uma. Erro comum: escolher a máscara 255.255.255.192 (/26), que cria 4 sub-redes, ou uma máscara menor, como /23, que junta redes."),
        (1, "Qual é a primeira mensagem que um computador envia, em broadcast, ao procurar um servidor DHCP?",
         ("DHCP Offer", "DHCP Request", "DHCP Discover", "DHCP Acknowledge"), 2,
         "A sequência é Discover (o cliente procura), Offer (o servidor oferece), Request (o cliente pede o endereço oferecido) e Acknowledge (o "
         "servidor confirma); o servidor escuta na porta UDP 67 e o cliente usa a 68. Erro comum: achar que o servidor começa a conversa."),
        (1, "Qual registro de DNS liga um nome a um endereço IPv4?",
         ("Registro A", "Registro AAAA", "Registro MX", "Registro PTR"), 0,
         "O registro A aponta um nome para um endereço IPv4; o AAAA faz o mesmo para IPv6, o MX indica o servidor de e-mail do domínio e o PTR faz o "
         "caminho inverso, do endereço para o nome. Erro comum: confundir o A com o AAAA."),
        (1, "Para que serve o NAT em um roteador de casa ou de empresa?",
         ("Entregar endereços IP aos computadores da rede local", "Traduzir nomes de sites em endereços IP para os usuários",
          "Cifrar todo o tráfego que sai da rede local para a internet", "Trocar IPs privados por um público ao sair para a internet"), 3,
         "Com o NAT, vários equipamentos de IP privado compartilham um endereço público, e o roteador anota quem pediu o quê para devolver cada "
         "resposta. Dar endereços é papel do DHCP, traduzir nomes é do DNS e cifrar é da VPN ou do HTTPS; o erro comum é confundir NAT com DHCP."),
        (1, "O que é o gateway padrão configurado em um computador?",
         ("O roteador que leva o tráfego para fora da rede local", "O endereço do servidor que traduz nomes em IP",
          "A máscara que separa a parte da rede e a do equipamento", "O endereço físico da placa de rede"), 0,
         "Quando o destino está fora da rede local, o computador entrega os pacotes ao gateway padrão, que os encaminha. O DNS traduz nomes, a "
         "máscara delimita a rede e o MAC identifica a placa; o erro comum é confundir o gateway com o servidor DNS."),
        (1, "Qual descrição combina com um endereço IPv6?",
         ("32 bits, escritos em decimal e separados por pontos", "48 bits, escritos em hexadecimal e separados por hífens",
          "128 bits, escritos em hexadecimal e separados por dois-pontos", "64 bits, escritos em decimal e separados por barras"), 2,
         "O IPv6 tem 128 bits, escritos em hexadecimal e em grupos separados por dois-pontos (como 2001:db8::1), o que acaba com a falta de endereços "
         "do IPv4, que tem 32 bits. Erro comum: confundir com o tamanho do MAC (48 bits) ou com o formato do IPv4."),
        (1, "Qual par de serviço e porta padrão está correto?",
         ("SSH e porta 23", "DNS e porta 53", "HTTPS e porta 80", "RDP e porta 22"), 1,
         "O DNS usa a porta 53. O SSH usa a 22 (a 23 é do Telnet), o HTTP usa a 80 e o HTTPS a 443, e o RDP usa a 3389; o erro comum é trocar portas "
         "de serviços parecidos, como HTTP e HTTPS."),
        (1, "Qual protocolo mantém as mensagens no servidor e deixa as pastas iguais em vários aparelhos?",
         ("POP3", "SMTP", "FTP", "IMAP"), 3,
         "No IMAP (porta 143) as mensagens ficam no servidor e todos os aparelhos veem as mesmas pastas. O POP3 (porta 110) em geral baixa as "
         "mensagens para um aparelho só e o SMTP (porta 25) serve para enviar; o erro comum é confundir o protocolo de envio com os de leitura."),
        # --- 2. Infraestrutura e redes sem fio ---
        (2, "Como um switch comum decide para qual porta enviar um quadro?",
         ("Pela tabela de rotas, usando o endereço IP de destino", "Pela tabela de endereços MAC que ele aprendeu",
          "Pelo nome do computador de destino", "Enviando sempre para todas as portas ao mesmo tempo"), 1,
         "O switch aprende em qual porta cada endereço MAC apareceu e encaminha o quadro só para a porta do destino. A tabela de rotas é do roteador "
         "e mandar para todas as portas é o jeito do hub; o erro comum é confundir o switch com o hub."),
        (2, "Para que serve uma VLAN?",
         ("Aumentar a velocidade do cabo entre dois switches", "Cifrar o tráfego entre dois escritórios",
          "Dividir um switch em redes lógicas separadas", "Ligar computadores à rede por Wi-Fi"), 2,
         "A VLAN separa os equipamentos em redes lógicas independentes, mesmo ligados ao mesmo switch; cada uma é um domínio de broadcast próprio, e "
         "para falar com outra VLAN o tráfego passa por um roteador (ou por um switch de camada 3). Erro comum: achar que a VLAN cifra ou acelera a rede."),
        (2, "Para que serve a rota padrão de um roteador?",
         ("Guardar a lista de endereços MAC dos aparelhos conectados", "Entregar endereços IP automaticamente aos computadores",
          "Bloquear todo o tráfego que vem de fora, da internet", "Mandar ao próximo roteador o tráfego sem rota específica"), 3,
         "Quando o destino não está na tabela de rotas, o roteador usa a rota padrão, em geral rumo ao provedor de internet; sem ela, esse tráfego é "
         "descartado. Erro comum: achar que o roteador conhece o caminho para todos os endereços da internet."),
        (2, "O que o PoE permite em um switch?",
         ("Dobrar a velocidade das portas sem trocar o cabo", "Ligar o switch à internet sem precisar de roteador",
          "Alimentar câmeras e telefones IP pelo cabo de rede", "Cifrar todo o tráfego que passa pelas portas"), 2,
         "O PoE (Power over Ethernet) manda energia junto com os dados pelo cabo de rede, o que dispensa uma tomada perto de câmeras, telefones IP e "
         "pontos de acesso. Erro comum: achar que o PoE muda a velocidade ou a segurança da rede."),
        (2, "Qual cabo usa pulsos de luz e não sofre interferência elétrica?",
         ("Fibra óptica", "Par trançado (UTP)", "Cabo coaxial", "Cabo serial"), 0,
         "A fibra óptica leva os dados como luz dentro de um fio de vidro ou plástico, alcança longas distâncias e não sofre interferência elétrica. "
         "O UTP e o coaxial usam sinais elétricos em cobre; o erro comum é achar que todo cabo de rede funciona com eletricidade."),
        (2, "Qual é o comprimento máximo de um trecho de cabo de par trançado Ethernet, do switch até o computador?",
         ("10 metros", "100 metros", "500 metros", "1 quilômetro"), 1,
         "Para Ethernet em par trançado o limite é de 100 metros por trecho; acima disso o sinal enfraquece e a conexão falha, e para distâncias "
         "maiores se usa fibra ou um equipamento no meio do caminho. Erro comum: achar que o cabo de cobre alcança centenas de metros."),
        (2, "Qual banda do Wi-Fi costuma ter mais alcance e atravessar melhor as paredes, mas é a mais congestionada?",
         ("5 GHz", "6 GHz", "60 GHz", "2,4 GHz"), 3,
         "Frequências mais baixas atravessam melhor as paredes e chegam mais longe: é o caso dos 2,4 GHz, que em troca costumam ser mais lentos e "
         "dividem o espaço com micro-ondas, Bluetooth e redes vizinhas. Erro comum: achar que mais GHz significa mais alcance."),
        (2, "Quais canais de 2,4 GHz não se sobrepõem entre si?",
         ("1, 6 e 11", "1, 2 e 3", "2, 4 e 6", "3, 5 e 7"), 0,
         "Cada canal de 2,4 GHz ocupa uma faixa larga e invade os vizinhos; os canais 1, 6 e 11 ficam distantes o bastante para não se sobrepor, por "
         "isso são os mais usados contra interferência. Erro comum: escolher canais vizinhos, que se atrapalham."),
        # --- 3. Segurança de rede ---
        (3, "O que faz um firewall?",
         ("Aumenta a velocidade da conexão com a internet da empresa", "Guarda cópias dos arquivos da rede em outro local seguro",
          "Entrega endereços IP aos equipamentos ligados na rede", "Libera ou bloqueia o tráfego por regras de endereço e porta"), 3,
         "O firewall filtra o tráfego da rede com regras (origem, destino, porta e protocolo) e barra o que não está permitido. Ele não substitui o "
         "antivírus nem o backup; o erro comum é achar que o firewall sozinho protege contra tudo."),
        (3, "Para que serve uma VPN?",
         ("Acelerar a internet de quem trabalha por Wi-Fi em casa", "Criar um túnel cifrado pela internet até a rede da empresa",
          "Distribuir endereços IP automaticamente aos computadores", "Remover vírus dos arquivos que passam pela rede"), 1,
         "A VPN cria um túnel cifrado dentro da internet, para que quem trabalha fora acesse a rede da empresa (ou duas filiais se liguem) com "
         "segurança. Ela não acelera a conexão nem remove vírus; o erro comum é achar que a VPN deixa o computador livre de malware."),
        (3, "Por que o Wi-Fi para visitantes deve ficar em uma rede separada da rede interna?",
         ("Para dar aos visitantes uma conexão bem mais rápida", "Para o roteador da empresa gastar menos energia elétrica",
          "Para os visitantes não alcançarem os equipamentos da empresa", "Para a rede interna deixar de precisar de senha de acesso"), 2,
         "Separar (segmentar) a rede dos visitantes limita o estrago: quem está nela chega à internet, mas não aos equipamentos internos. Segmentar "
         "não deixa a rede mais rápida nem tira a necessidade de senha; o erro comum é dar aos visitantes a mesma rede dos funcionários."),
        (3, "Por que o SSH é melhor que o Telnet para administrar equipamentos à distância?",
         ("Cifra a conexão; o Telnet manda a senha em texto aberto", "Usa menos banda que o Telnet, mesmo cifrando os dados",
          "Funciona só dentro da rede local, ao contrário do Telnet", "Exige menos senhas do que o Telnet em equipamentos de rede"), 0,
         "O Telnet manda tudo em texto aberto: quem estiver no caminho consegue ler a senha e os comandos, enquanto o SSH cifra a sessão inteira. "
         "Erro comum: achar que os dois são iguais e só mudam o número da porta (23 e 22)."),
        (3, "Qual é a diferença entre um IDS e um IPS?",
         ("O IDS bloqueia o ataque e o IPS só avisa", "O IDS só vê o tráfego da internet e o IPS só o da rede interna",
          "O IDS detecta e avisa, e o IPS detecta e também bloqueia", "O IDS é sempre de hardware e o IPS é sempre de software"), 2,
         "O IDS (detecção de intrusão) observa o tráfego e dispara alertas; o IPS (prevenção de intrusão) fica no caminho do tráfego e consegue barrar "
         "o que for suspeito. Erro comum: inverter os papéis dos dois."),
        (3, "Qual destes padrões de segurança do Wi-Fi é obsoleto e não deve mais ser usado?",
         ("WEP", "WPA2 com AES", "WPA3", "WPA2-Enterprise (802.1X)"), 0,
         "O WEP é o mais antigo e tem falhas que permitem descobrir a senha em poucos minutos; as outras opções ainda são usadas quando bem "
         "configuradas, com senhas fortes. Erro comum: achar que esconder o nome da rede deixa o WEP seguro."),
        (3, "Você acabou de instalar um roteador novo. Qual é uma das primeiras coisas a fazer por segurança?",
         ("Manter a senha de administração de fábrica, para o suporte entrar", "Trocar a senha de administração padrão por uma senha forte",
          "Desligar o firewall do roteador, para evitar bloqueios", "Liberar a administração pela internet, para facilitar o acesso"), 1,
         "As senhas de fábrica são conhecidas e publicadas, e quem encontra o equipamento na rede entra com elas; trocar por uma senha forte (e "
         "manter o firmware atualizado) é o primeiro passo. Erro comum: deixar a configuração de fábrica 'porque funciona'."),
        # --- 4. Diagnóstico e solução de problemas ---
        (4, "Um usuário diz que 'a rede está lenta'. Qual é o melhor primeiro passo?",
         ("Trocar o switch da sala dele por um equipamento novo", "Perguntar quem é afetado, desde quando e o que mudou",
          "Reiniciar o roteador principal de toda a empresa", "Reinstalar o sistema operacional do computador dele"), 1,
         "O primeiro passo do método é identificar o problema: perguntar quem é afetado, o que ficou lento, desde quando e o que mudou, e tentar "
         "reproduzi-lo. Trocar peças ou reiniciar equipamentos antes disso pode esconder a causa e atingir outras pessoas; esse é o erro comum."),
        (4, "O que se testa ao dar ping no endereço 127.0.0.1?",
         ("A conexão com o provedor de internet", "O funcionamento do servidor DNS", "A comunicação com o roteador da rede",
          "A pilha TCP/IP do próprio computador"), 3,
         "O 127.0.0.1 é o endereço de loopback: o ping não sai do computador e mostra se o TCP/IP está funcionando nele. "
         "Erro comum: achar que esse teste verifica a rede ou a internet."),
        (4, "Qual comando mostra, salto a salto, o caminho que os pacotes fazem até um destino?",
         ("tracert / traceroute", "ipconfig / ifconfig", "nslookup / dig", "netstat / ss"), 0,
         "O tracert (Windows) ou traceroute (Linux) lista cada roteador do caminho, com o tempo de resposta, e ajuda a achar onde o tráfego para ou "
         "fica lento. O ping só diz se o destino responde; o erro comum é usá-lo para descobrir em que ponto do caminho está a falha."),
        (4, "Um site abre digitando o endereço IP dele, mas não abre pelo nome. Qual é a causa mais provável?",
         ("O cabo de rede está rompido", "A placa de rede está sem driver", "O DNS não está traduzindo os nomes", "O gateway padrão está desligado"), 2,
         "Se o endereço IP funciona, a rede e o gateway estão bem; o que falha é a tradução do nome em IP, isto é, o DNS. O comando nslookup mostra "
         "qual servidor DNS responde e o que ele devolve; o erro comum é procurar defeito no cabo ou na placa."),
        (4, "No Windows, qual comando mostra o endereço IP, a máscara e o gateway padrão das placas de rede?",
         ("ifconfig", "nslookup", "netstat", "ipconfig"), 3,
         "O ipconfig (com /all mostra também o MAC e o DNS) exibe a configuração de rede de cada placa. O ifconfig é o comando parecido do Linux e do "
         "macOS, e em versões mais novas do Linux o 'ip addr' o substitui; o erro comum é usar o ifconfig no Windows."),
        (4, "Qual comando lista as conexões abertas e as portas em escuta no computador?",
         ("ping", "netstat", "tracert", "ipconfig"), 1,
         "O netstat mostra as conexões de rede e as portas em escuta, útil para ver se um serviço está ativo ou com quem o computador está conectado. "
         "O ping só testa se um destino responde; o erro comum é usá-lo para saber se uma porta está aberta."),
        (4, "Um computador ligado é conectado ao switch, mas a luz da porta continua apagada. Qual é a causa mais provável?",
         ("O servidor DHCP está fora do ar", "O servidor DNS está lento", "O cabo, o conector ou a porta têm defeito",
          "O endereço IP do computador está duplicado"), 2,
         "Sem a luz de conexão, o enlace físico (camada 1) não foi estabelecido: teste outro cabo e outra porta e confira os conectores. DHCP, DNS e "
         "IP duplicado só aparecem depois que a conexão física existe; o erro comum é mexer na configuração de IP antes de olhar o cabo."),
        (4, "Dois computadores da rede acusam conflito de endereço IP. O que fazer?",
         ("Trocar os cabos de rede entre os dois computadores", "Mudar a máscara dos dois para 255.255.0.0",
          "Instalar outro driver de placa de rede nos dois", "Dar a um dos dois outro endereço, fixo ou pelo DHCP"), 3,
         "Cada equipamento precisa de um endereço próprio: troque o IP de um deles (ou deixe o DHCP escolher) e, para endereços fixos, use números "
         "fora da faixa que o DHCP distribui. Erro comum: trocar cabos ou drivers, que não mudam o endereço."),
        (4, "O ping para o gateway padrão funciona, mas o ping para vários endereços IP na internet não responde. Onde procurar?",
         ("No link do roteador com o provedor de internet", "No cabo entre o computador e o switch da sala",
          "No servidor DNS que atende a rede local", "Na placa de rede do computador que fez o teste"), 0,
         "Se o gateway responde, o cabo, a placa e a rede local estão bem, e como o teste é por endereço IP o DNS nem entra. O defeito está depois do "
         "roteador, na ligação com o provedor; o erro comum é continuar mexendo no computador quando o problema está fora dele."),
    ),
}
