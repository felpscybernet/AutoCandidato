"""Simulado de prova técnica de suporte (N1 e N2 e infraestrutura básica): 80 questões de múltipla escolha, 8 áreas de 10, montadas com uma semente
(a mesma semente dá a mesma prova), 1 min 30 s por questão, correção com a nota, a nota por área, o porquê de cada erro e a lista "Revise isto".
As últimas 10 provas ficam no banco do app (meta), só neste computador. Sem IA e sem internet; o conteúdo não cita versão, preço nem data."""
import json
import random
from datetime import datetime
from typing import NamedTuple

import modules.candidaturas as cand_db

QUANTIDADES = (10, 20, 40)
SEGUNDOS_POR_QUESTAO = 90
ALTERNATIVAS = 4
LETRAS = "ABCD"
NIVEIS = ("fácil", "médio", "difícil")
NOTA_BOA = 70  # Só pinta a nota de verde; não reprova ninguém
MAX_PROVAS = 10  # Quantas provas o histórico guarda (a melhor nota fica guardada à parte)
CHAVE = "simulado_tecnico:historico"

# Cada área: (prefixo do id, onde treinar no app, questões). Cada questão: (nível, enunciado, 4 alternativas, índice da certa, o porquê, o assunto para revisar).
# O índice da certa está espalhado de propósito; na prova, montar() embaralha as alternativas de novo.
_BANCO = {
    "Hardware e periféricos": ("hw", ("Treino técnico", "Cenários de suporte"), (
        ("fácil", "O computador de um usuário não liga: nenhuma luz acende e nenhum ventilador gira. O que você confere primeiro?",
         ("Se o sistema operacional precisa ser reinstalado por causa de algum erro de software",
          "Se o cabo de energia, a tomada e o filtro de linha estão funcionando",
          "Se a memória RAM instalada é suficiente para os programas que o usuário abre",
          "Se o disco rígido ainda tem espaço livre para o sistema iniciar"), 1,
         "Sem nenhuma luz nem ventilador, provavelmente a energia não está chegando ao equipamento: cabo, tomada e filtro de linha são o teste mais simples. "
         "Sistema, memória e disco só importam depois que o computador consegue ligar.", "Computador que não liga (energia)"),
        ("fácil", "Para que serve a memória RAM do computador?",
         ("Guardar temporariamente os programas e os dados que estão em uso pelo computador",
          "Guardar de forma permanente os arquivos, as fotos e os documentos do usuário",
          "Conectar o computador à rede e à internet",
          "Fornecer energia elétrica para a placa-mãe"), 0,
         "A RAM é a memória de trabalho: guarda o que está aberto no momento e perde o conteúdo quando o computador desliga. "
         "Guardar arquivos é função do HD ou do SSD, a rede é da placa de rede e a energia vem da fonte.", "Memória RAM e armazenamento"),
        ("fácil", "Qual é uma vantagem típica do SSD em relação ao HD mecânico?",
         ("Guardar os dados com tanta segurança que o backup deixa de ser necessário",
          "Só funcionar quando o computador está conectado à internet",
          "Não ter partes móveis e ser mais rápido",
          "Ler os dados com um disco giratório mais preciso, o que garante maior vida útil"), 2,
         "O SSD usa memória flash, sem disco girando, e por isso é mais rápido e resiste melhor a pancadas. "
         "Nenhum armazenamento dispensa backup, o SSD não depende da internet e o disco giratório é justamente o do HD.", "HD e SSD"),
        ("médio", "O computador está ligado, com os ventiladores girando, mas o monitor mostra 'Sem sinal'. Qual é o primeiro passo?",
         ("Reinstalar o sistema operacional, pois o problema deve estar nos arquivos do Windows",
          "Trocar a fonte de energia do computador por uma nova, para garantir energia à placa de vídeo",
          "Conferir o cabo de vídeo nos dois lados e a entrada escolhida no monitor",
          "Limpar o histórico e o cache do navegador"), 2,
         "'Sem sinal' costuma ser cabo solto ou entrada de vídeo errada no monitor: testes rápidos e sem risco. "
         "Reinstalar o sistema ou trocar a fonte só entram depois de descartar o simples, e o navegador não tem relação com a imagem.", "Monitor sem sinal e cabos de vídeo"),
        ("médio", "Ao ligar, o computador emite uma sequência de bipes e o sistema não carrega. O que isso indica?",
         ("Que o antivírus encontrou um vírus e bloqueou a inicialização do sistema por segurança",
          "Um aviso de falha de hardware no teste inicial (POST)",
          "Que o computador está sem acesso à internet e tenta se reconectar",
          "Que o sistema operacional está pedindo uma atualização antes de iniciar"), 1,
         "Sem imagem ainda, a placa-mãe avisa falhas de hardware, como memória ou vídeo, por meio de bipes. "
         "O significado de cada padrão varia conforme o fabricante e está no manual da placa-mãe.", "Bipes e teste inicial (POST)"),
        ("médio", "Ao abrir um notebook, você vê que a bateria está estufada e levantando a tampa. O que fazer?",
         ("Apertar a bateria com cuidado para que ela volte ao formato normal",
          "Deixar o carregador ligado durante a noite toda, para a bateria se estabilizar sozinha",
          "Furar a bateria para liberar o gás acumulado",
          "Parar de usar o notebook, desconectar o carregador e encaminhar a bateria para troca segura"), 3,
         "Bateria estufada é risco de incêndio: apertar, furar ou continuar carregando pode causar vazamento ou fogo. "
         "O certo é parar de usar, tirar da tomada e trocar a bateria, descartando a velha em local apropriado.", "Bateria de notebook estufada"),
        ("fácil", "Um pendrive não aparece no computador de um usuário. Qual é um primeiro teste simples e seguro?",
         ("Formatar o pendrive logo, para ver se ele volta a funcionar normalmente",
          "Testar o pendrive em outra porta USB e em outro computador",
          "Reinstalar o sistema operacional do computador do usuário, para testar o pendrive",
          "Trocar a placa-mãe do computador do usuário"), 1,
         "Trocar de porta e de computador mostra se o defeito está na porta, no pendrive ou no sistema, sem arriscar os dados. "
         "Formatar apaga o conteúdo, e reinstalar o sistema ou trocar a placa-mãe é exagero para um primeiro teste.", "Dispositivos USB não reconhecidos"),
        ("médio", "Um computador desliga sozinho após alguns minutos de uso pesado, e o ventilador fica muito barulhento. Qual é a causa mais provável?",
         ("Falta de espaço livre no disco, que força o computador a desligar para se proteger",
          "Resolução de tela configurada alta demais",
          "Superaquecimento por poeira, cooler com defeito ou pasta térmica ressecada",
          "Programas demais abrindo junto com o sistema, que acabam fechando o computador"), 2,
         "Ventilador no máximo e desligamento sob esforço indicam superaquecimento: o processador desliga para não queimar. "
         "Disco cheio, resolução de tela e programas na inicialização deixam o computador lento, mas não o desligam.", "Superaquecimento"),
        ("difícil", "Qual é a principal vantagem do RAID 1 (espelhamento)?",
         ("Somar a capacidade dos dois discos para ter mais espaço",
          "Dispensar o backup, pois os dados ficam sempre protegidos contra qualquer tipo de perda",
          "Dobrar a velocidade de gravação, mesmo que se perca tudo se um disco falhar",
          "Continuar funcionando se um disco falhar"), 3,
         "No RAID 1 os dados são gravados em dois discos iguais, e um deles pode falhar sem perda. Somar espaço e ganhar velocidade é o RAID 0, que perde tudo se um disco falhar. "
         "RAID não substitui backup: um arquivo apagado ou um vírus atinge os dois discos.", "RAID e espelhamento"),
        ("difícil", "Sempre que o computador fica desligado da tomada, a data e a hora voltam para uma data antiga. Qual é a causa mais provável?",
         ("A bateria da placa-mãe (CMOS) está descarregada",
          "A fonte de energia está falhando e entrega pouca tensão à placa-mãe",
          "A memória RAM está com defeito",
          "O disco rígido está com setores defeituosos e não grava mais os arquivos"), 0,
         "A pequena bateria da placa-mãe mantém o relógio e as configurações da BIOS quando o computador está sem energia; descarregada, a data volta ao padrão. "
         "Fonte com defeito causa desligamentos ou impede de ligar, e memória ou disco com defeito causam travamentos ou perda de arquivos, não o reset do relógio.", "Bateria da placa-mãe (CMOS)"),
    )),
    "Windows": ("win", ("Cola de comandos", "Treino técnico"), (
        ("fácil", "Um programa travou e não responde ao clique. Qual ferramenta do Windows permite encerrá-lo?",
         ("Editor de Registro, apagando as chaves do programa",
          "Painel de Controle, na opção de fontes",
          "Prompt de comando, com o comando ipconfig",
          "Gerenciador de Tarefas, aberto com Ctrl+Shift+Esc, finalizando o programa"), 3,
         "O Gerenciador de Tarefas lista os programas e processos e permite finalizar o que travou. "
         "O Editor de Registro mexe nas configurações do sistema, as fontes são tipos de letra e o ipconfig só mostra dados da rede.", "Gerenciador de Tarefas"),
        ("fácil", "Que tipo de conta um usuário comum deve usar no dia a dia de trabalho?",
         ("Conta de administrador, para o Windows não pedir permissões",
          "Conta padrão, sem privilégios de administrador",
          "A conta Convidado, compartilhada por toda a equipe",
          "Qualquer conta, desde que a senha esteja anotada em um papel"), 1,
         "Pelo privilégio mínimo, o usuário comum usa conta padrão: se um vírus for executado, ele não ganha controle total da máquina. "
         "A conta de administrador fica para tarefas específicas do suporte, e conta compartilhada ou senha em papel enfraquecem a segurança.", "Contas padrão e de administrador"),
        ("fácil", "Antes de formatar e reinstalar o Windows no computador de um usuário, o que você deve fazer?",
         ("Formatar logo para ganhar tempo e perguntar depois ao usuário se ele perdeu algum arquivo",
          "Fazer o backup dos arquivos do usuário e confirmar com ele o que deve ser guardado",
          "Desligar o computador da tomada durante a instalação, para evitar erros",
          "Apagar a partição de recuperação para ganhar espaço"), 1,
         "Formatar apaga o que está no disco, e o usuário pode ter arquivos importantes só nesse computador: faça o backup e confirme antes. "
         "Tirar da tomada no meio da instalação pode corromper o sistema, e a partição de recuperação é uma ferramenta de reparo, que não deve ser apagada à toa.", "Backup antes de reinstalar"),
        ("médio", "No Gerenciador de Dispositivos, um item aparece com um ponto de exclamação amarelo. O que isso costuma indicar?",
         ("Um problema com o dispositivo, em geral de driver",
          "Que o dispositivo está funcionando melhor do que o normal, com o driver mais novo",
          "Que o computador precisa ser reinstalado por completo",
          "Que o dispositivo é falsificado e deve ser descartado"), 0,
         "O ponto de exclamação amarelo é o aviso de problema com o dispositivo, quase sempre driver ausente ou com falha. "
         "A solução costuma ser instalar ou atualizar o driver do fabricante, sem reinstalar o sistema.", "Drivers e Gerenciador de Dispositivos"),
        ("médio", "O computador demora para ficar pronto depois que o usuário entra, e vários programas abrem junto com o Windows. O que ajuda?",
         ("Instalar um segundo antivírus para dividir o trabalho de proteção",
          "Apagar arquivos da pasta Windows para liberar espaço no disco do computador",
          "Desativar na inicialização os programas desnecessários",
          "Trocar o mouse por um modelo sem fio"), 2,
         "Cada programa que abre com o sistema consome tempo e memória; desativar os desnecessários na inicialização (no Gerenciador de Tarefas) acelera. "
         "Dois antivírus atrapalham um ao outro, e apagar arquivos do Windows pode danificar o sistema.", "Programas na inicialização"),
        ("fácil", "Um usuário nunca reinicia o computador, e uma atualização do Windows está pendente há semanas. Qual é o principal risco?",
         ("Continuar exposto a falhas de segurança",
          "O Windows apagar os arquivos do usuário depois de certo tempo sem reiniciar",
          "O sistema deixar de reconhecer o teclado e o mouse",
          "A licença do Windows ser cancelada automaticamente"), 0,
         "Muitas atualizações corrigem falhas de segurança e só terminam de ser aplicadas na reinicialização; adiar deixa o computador vulnerável. "
         "O Windows não apaga arquivos nem cancela a licença por isso, e o teclado e o mouse não são afetados.", "Atualizações do Windows"),
        ("médio", "Depois da instalação de um driver, o Windows não abre normalmente. Para que serve iniciar em Modo de Segurança?",
         ("Para ativar o antivírus no nível máximo de proteção durante a limpeza do computador",
          "Para impedir que outros usuários entrem no computador",
          "Para criptografar o disco inteiro antes de reinstalar",
          "Para iniciar só com o essencial do sistema"), 3,
         "O Modo de Segurança carrega só o mínimo, então um driver ou programa que causa o problema fica de fora e pode ser removido. "
         "Ele não aumenta a proteção, não bloqueia usuários e não criptografa o disco.", "Modo de Segurança"),
        ("médio", "Arquivos do sistema do Windows parecem corrompidos. Qual comando, executado como administrador no Prompt de Comando, verifica e repara esses arquivos?",
         ("ipconfig /flushdns", "sfc /scannow", "tasklist", "shutdown /r"), 1,
         "O sfc /scannow compara os arquivos protegidos do Windows com cópias originais e repara os que estão danificados. "
         "O ipconfig /flushdns limpa o cache de nomes da rede, o tasklist lista os processos e o shutdown /r reinicia o computador.", "Reparo do sistema (sfc /scannow)"),
        ("difícil", "Um computador reinicia sozinho de tempos em tempos. Onde você procura o registro de erros do sistema para entender o que aconteceu antes do reinício?",
         ("Na aba Desempenho do Gerenciador de Tarefas, que guarda todo o histórico de erros",
          "Nas configurações do mouse e do teclado",
          "No Visualizador de Eventos",
          "Na Lixeira, onde ficam os relatórios apagados"), 2,
         "O Visualizador de Eventos guarda o registro de erros, avisos e reinícios do Windows e dos programas, com data e hora. "
         "O Gerenciador de Tarefas mostra o uso atual, não um histórico de erros, e as configurações do mouse e a Lixeira não têm relação com isso.", "Visualizador de Eventos"),
        ("difícil", "Um usuário consegue abrir uma pasta de rede, mas não consegue salvar nada nela. O que você verifica primeiro?",
         ("Se o usuário ou o grupo dele tem permissão de gravação nessa pasta",
          "A velocidade do processador e a quantidade de memória do computador do usuário",
          "Se o teclado do usuário está com o Num Lock ligado",
          "Dar ao usuário acesso de administrador do domínio, para ver se resolve"), 0,
         "Abrir a pasta sem conseguir gravar é sinal clássico de permissão só de leitura: confira, e ajuste com autorização, a permissão de gravação do usuário ou do grupo. "
         "Dar acesso de administrador viola o privilégio mínimo, e processador ou Num Lock não têm relação com isso.", "Permissões de pastas compartilhadas"),
    )),
    "Linux básico": ("lin", ("Cola de comandos", "Treino técnico"), (
        ("fácil", "No terminal do Linux, qual comando mostra em qual pasta você está no momento?",
         ("whoami", "pwd", "cd ..", "ls"), 1,
         "O pwd (print working directory) escreve o caminho da pasta atual. O whoami mostra o nome do usuário, o cd .. sobe para a pasta de cima e o ls lista o que há na pasta.",
         "Navegação no terminal (pwd e cd)"),
        ("fácil", "Qual comando lista os arquivos de uma pasta com detalhes, como permissões, dono e tamanho?",
         ("ls -l", "ls -a", "cd ~", "pwd"), 0,
         "A opção -l (long) do ls mostra uma linha por arquivo, com permissões, dono, grupo, tamanho e data. "
         "O ls -a só inclui os arquivos ocultos, o cd ~ vai para a pasta pessoal e o pwd mostra a pasta atual.", "Listar arquivos (ls)"),
        ("fácil", "O que faz o comando sudo escrito antes de outro comando?",
         ("Apaga o comando do histórico depois de executá-lo",
          "Executa o comando em outro computador da rede",
          "Executa o comando como administrador (root), se o usuário tiver autorização",
          "Faz o comando rodar mais rápido, reservando mais memória"), 2,
         "O sudo permite que um usuário autorizado (listado no arquivo sudoers) rode comandos como root, sem trocar de conta. "
         "Ele não apaga histórico, não age em outra máquina e não muda o desempenho.", "sudo e o usuário root"),
        ("médio", "No resultado do ls -l, um arquivo aparece com as permissões -rwxr-xr--. O que isso significa?",
         ("O dono lê, escreve e executa; o grupo lê e executa; os demais só leem",
          "Todos os usuários, inclusive os de fora do grupo, podem ler, escrever e executar",
          "O dono só lê; o grupo lê e escreve; os demais, de fora do grupo, só executam",
          "Só o grupo tem acesso ao arquivo"), 0,
         "A leitura é feita em três trios, depois do primeiro caractere (tipo do arquivo): dono (rwx = ler, escrever e executar), grupo (r-x = ler e executar) e outros (r-- = só ler). "
         "As outras alternativas misturam ou trocam esses trios.", "Permissões de arquivos (rwx e chmod)"),
        ("médio", "Um script mostra 'Permission denied' ao ser executado, e as permissões dele são -rw-r--r--. Qual comando dá ao dono a permissão de executá-lo?",
         ("chmod -x script.sh", "chmod 444 script.sh", "chown +x script.sh", "chmod u+x script.sh"), 3,
         "O chmod u+x acrescenta a permissão de execução (x) para o dono (u). O chmod -x a retira, o 444 deixa o arquivo só para leitura "
         "e o chown muda o dono do arquivo, não as permissões.", "Permissões de arquivos (rwx e chmod)"),
        ("médio", "Qual comando mostra o espaço usado e livre das partições do sistema, em formato fácil de ler (MB e GB)?",
         ("free -h", "df -h", "du -sh pasta", "top"), 1,
         "O df -h mostra cada partição com tamanho, espaço usado e livre. O free -h mostra a memória RAM, o du -sh mostra o tamanho de uma pasta e o top mostra os processos em execução.",
         "Espaço em disco (df e du)"),
        ("médio", "Os logs dos serviços ficam em /var/log. Como acompanhar, em tempo real, as novas linhas gravadas em um deles?",
         ("cat /var/log/servico.log | more", "ls -l /var/log/servico.log", "tail -f /var/log/servico.log", "wc -l /var/log/servico.log"), 2,
         "O tail -f mostra o final do arquivo e continua exibindo as linhas novas conforme chegam, ótimo para investigar um problema enquanto ele acontece. "
         "O cat (mesmo com more) mostra o arquivo como está e sai, o ls -l mostra dados do arquivo e o wc -l conta as linhas.", "Logs (/var/log e tail)"),
        ("médio", "Um programa travou no Linux e não fecha. Qual é a forma mais adequada de encerrá-lo?",
         ("Usar kill -9 sempre, como primeira opção, porque é o mais rápido",
          "Apagar a pasta do programa com rm -rf",
          "Reiniciar o servidor inteiro, mesmo com outras pessoas trabalhando nele naquele momento",
          "Achar o PID com ps ou top e usar kill PID; só usar kill -9 se ele não encerrar"), 3,
         "O kill PID pede ao programa que encerre, e ele pode fechar os arquivos com segurança; o kill -9 força o fim sem essa limpeza e fica como último recurso. "
         "Apagar a pasta ou reiniciar o servidor é exagero e pode derrubar o trabalho de outras pessoas.", "Processos (ps, top e kill)"),
        ("difícil", "Em um Linux que usa systemd, qual comando mostra se o serviço meuservico está ativo?",
         ("systemctl enable meuservico", "systemctl status meuservico", "systemctl restart meuservico", "systemctl disable meuservico"), 1,
         "O systemctl status mostra se o serviço está ativo, desde quando e as últimas linhas do seu log. "
         "O restart reinicia o serviço, o enable o configura para iniciar com o sistema e o disable tira essa configuração: nenhum deles serve só para consultar.", "Serviços (systemctl)"),
        ("difícil", "O que faz o comando ls /etc | grep ssh?",
         ("Apaga da pasta /etc os arquivos cujo nome contém ssh",
          "Cria um arquivo chamado ssh dentro da pasta /etc, com a lista dos arquivos",
          "Lista o conteúdo de /etc e mostra só as linhas que contêm ssh",
          "Copia toda a pasta /etc para dentro de uma nova pasta chamada ssh, como backup"), 2,
         "O símbolo | (pipe) envia a saída do comando da esquerda para a entrada do da direita, e o grep filtra as linhas que contêm o texto procurado. "
         "Nada é apagado, criado ou copiado.", "Pipe e grep"),
    )),
    "Redes básicas": ("red", ("Calculadora de redes", "Cola de comandos", "Treino técnico"), (
        ("fácil", "O que é um endereço IP?",
         ("O número que identifica um dispositivo em uma rede",
          "O código gravado de fábrica na placa de rede, que identifica o aparelho",
          "O nome digitado no navegador para abrir um site, como o de uma loja",
          "A velocidade da conexão contratada"), 0,
         "O IP é o endereço lógico do dispositivo na rede e pode mudar. "
         "O código de fábrica da placa de rede é o endereço MAC, o nome do site é o domínio (traduzido pelo DNS) e a velocidade é a largura de banda.", "Endereço IP e endereço MAC"),
        ("fácil", "Qual é a função do DHCP em uma rede?",
         ("Traduzir nomes de sites em endereços IP",
          "Entregar automaticamente IP, máscara, gateway e DNS aos aparelhos",
          "Bloquear acessos não autorizados vindos da internet",
          "Criptografar a conexão entre dois computadores"), 1,
         "O servidor DHCP distribui as configurações de rede, o que evita configurar cada dispositivo à mão e IPs repetidos. "
         "Traduzir nomes é o DNS, bloquear acessos é função do firewall e criptografar a conexão é função da VPN ou do HTTPS.", "DHCP"),
        ("fácil", "Um usuário consegue abrir um site digitando o endereço IP dele, mas não digitando o nome. O que isso indica?",
         ("A internet do provedor está fora do ar e nenhum acesso funciona",
          "O cabo de rede está desconectado",
          "A conexão funciona; o problema está na tradução de nomes, que é feita pelo DNS",
          "A placa de rede do computador está queimada"), 2,
         "Se o acesso pelo IP funciona, a rede e a internet estão ok. A falha só com o nome aponta para o DNS, que traduz nomes em IPs: confira o servidor DNS configurado ou limpe o cache de DNS. "
         "Cabo ou placa com defeito derrubariam os dois acessos.", "DNS"),
        ("médio", "Qual é a função do gateway padrão nas configurações de rede de um computador?",
         ("Traduzir os nomes dos computadores da rede em endereços IP, a cada acesso",
          "Definir a velocidade máxima do Wi-Fi e a senha da rede sem fio usada pelos aparelhos",
          "O endereço do roteador de saída da rede local",
          "Identificar o computador pelo nome nos compartilhamentos"), 2,
         "Quando o destino não está na rede local, o computador manda o pacote ao gateway padrão, em geral o roteador. "
         "Sem um gateway correto, o usuário acessa a rede interna, mas não a internet; a tradução de nomes é o DNS.", "Gateway padrão"),
        ("médio", "Qual é a porta padrão usada por sites seguros (HTTPS)?",
         ("Porta 22", "Porta 53", "Porta 80", "Porta 443"), 3,
         "O HTTPS usa a porta 443. A 80 é a do HTTP sem criptografia, a 22 é a do SSH (acesso remoto seguro) e a 53 é a do DNS.", "Portas comuns (22, 53, 80 e 443)"),
        ("médio", "No Windows, qual comando mostra por quais roteadores (saltos) os pacotes passam até um destino e onde a conexão para?",
         ("tracert", "ipconfig", "nslookup", "ping"), 0,
         "O tracert lista cada salto até o destino com o tempo de resposta, e o ponto em que aparece * ou um erro ajuda a localizar a falha. "
         "O ping só diz se o destino responde e em quanto tempo, o ipconfig mostra a configuração de rede do próprio computador e o nslookup consulta o DNS. No Linux, o equivalente é o traceroute.",
         "ping e tracert"),
        ("médio", "Os usuários da sala de reuniões reclamam de Wi-Fi lento e quedas, mas na recepção, perto do ponto de acesso, tudo funciona. Qual é a causa mais provável?",
         ("O provedor de internet está fora do ar para todos os aparelhos do prédio",
          "Sinal fraco na sala, por distância, paredes ou interferência",
          "O servidor DHCP parou de funcionar e não entrega mais IPs a ninguém",
          "A senha do Wi-Fi foi trocada"), 1,
         "Funcionar bem perto do ponto de acesso e mal longe dele aponta para sinal fraco: distância, paredes ou interferência de outras redes. "
         "Se o provedor, o DHCP ou a senha fossem o problema, a recepção também seria afetada. A solução é reposicionar ou acrescentar um ponto de acesso.", "Wi-Fi lento (sinal e interferência)"),
        ("difícil", "Um computador mostra o IP 169.254.37.10 e não acessa a rede nem a internet. O que isso indica?",
         ("Que ele está ligado diretamente à internet, por isso recebeu um IP público",
          "Que o administrador configurou para ele um IP fixo correto",
          "Que o servidor DNS configurado está errado",
          "Que não conseguiu IP do servidor DHCP e se deu um endereço automático"), 3,
         "Os endereços 169.254.x.x são atribuídos pelo próprio computador (link-local, o APIPA do Windows) quando ele não recebe resposta de um servidor DHCP. "
         "Verifique o cabo ou o Wi-Fi e o servidor DHCP: não é um IP público nem fixo, e um DNS errado não muda o IP.", "IP 169.254 (sem DHCP)"),
        ("difícil", "Quantos dispositivos podem receber um IP em uma rede com a máscara 255.255.255.0 (/24)?",
         ("24", "255", "254", "256"), 2,
         "Numa rede /24 existem 256 endereços (de 0 a 255), mas o primeiro é o endereço da rede e o último é o de broadcast, e nenhum dos dois vai para um dispositivo. "
         "Sobram 254 endereços para dispositivos, incluindo o roteador.", "Sub-redes e máscara"),
        ("difícil", "Dois computadores têm a máscara 255.255.255.0: um com o IP 192.168.1.10 e o outro com o 192.168.1.200. Eles estão na mesma rede?",
         ("Não, porque os últimos números são muito diferentes",
          "Sim, porque os três primeiros números (192.168.1) são iguais e identificam a rede",
          "Não, porque os IPs de uma mesma rede precisam ser números consecutivos, um depois do outro",
          "Só estarão se os computadores tiverem nomes parecidos"), 1,
         "Com a máscara 255.255.255.0, os três primeiros números identificam a rede e o último identifica o dispositivo. "
         "Como 192.168.1 é igual nos dois, eles estão na mesma rede e conversam sem roteador; os IPs não precisam ser consecutivos nem ter nomes parecidos.", "Sub-redes e máscara"),
    )),
    "Segurança básica": ("seg", ("Treino técnico", "Cenários de suporte"), (
        ("fácil", "Qual destas é a melhor senha para uma conta de trabalho?",
         ("12345678",
          "O nome do filho e o ano de nascimento",
          "Uma frase longa de palavras sem relação entre si, usada só nessa conta",
          "Uma senha forte reaproveitada em todos os serviços"), 2,
         "O tamanho e a imprevisibilidade pesam mais que símbolos, e cada serviço deve ter a sua senha, pois se uma vazar as outras ficam expostas. "
         "Sequências e dados pessoais são fáceis de adivinhar, e reaproveitar a senha espalha o risco.", "Senhas fortes e únicas"),
        ("fácil", "Qual destes é um sinal típico de e-mail de phishing?",
         ("Exige pressa para clicar em um link e informar a senha, de um remetente estranho",
          "Chega no horário comercial, com assunto curto e sem anexo",
          "É enviado ao mesmo tempo para várias pessoas do mesmo setor da empresa",
          "Traz no rodapé o nome e o logotipo da empresa, como as mensagens normais"), 0,
         "Phishing tenta apressar a vítima para clicar e entregar dados, e o remetente ou o link quase nunca batem com os da empresa. "
         "Horário comercial, envio a várias pessoas e logotipo não provam nada: os golpistas copiam esses detalhes.", "Phishing"),
        ("fácil", "O computador de um usuário tem antivírus atualizado. Isso garante que ele está protegido de qualquer ameaça?",
         ("Sim, por isso ele pode abrir qualquer anexo ou link",
          "Sim, desde que o antivírus seja um programa pago",
          "Não, porque o antivírus só protege contra vírus que chegam por pendrive ou por disco",
          "Não: ele reduz o risco, mas não impede tudo"), 3,
         "O antivírus ajuda, mas ameaças novas e golpes que enganam a pessoa (como o phishing) podem passar; por isso atualizações, backup e atenção do usuário continuam necessários. "
         "Ser pago não garante proteção total, e o antivírus não se limita a pendrives.", "Antivírus e seus limites"),
        ("médio", "O que significa a regra de backup 3-2-1?",
         ("3 backups por dia, 2 por semana e 1 por mês",
          "3 cópias dos dados, em 2 tipos de mídia diferentes, com 1 cópia fora do local",
          "3 discos no servidor, 2 senhas de acesso para o backup e 1 administrador para restaurar",
          "3 usuários que restauram, 2 que apagam e 1 que configura"), 1,
         "A regra 3-2-1 pede 3 cópias dos dados (a original e 2 backups), em 2 tipos de mídia diferentes, como disco e nuvem, com 1 cópia fora do local, para sobreviver a incêndio, roubo ou ransomware. "
         "As outras alternativas misturam números sem relação com isso.", "Backup 3-2-1"),
        ("médio", "O que é o princípio do privilégio mínimo?",
         ("Todos começam como administradores e perdem o acesso aos poucos, conforme o tempo de casa",
          "Cada usuário recebe só as permissões de que precisa para fazer o seu trabalho",
          "Só a diretoria acessa tudo, e os demais não acessam nada",
          "Os usuários não precisam de senha, para facilitar o trabalho"), 1,
         "Dar apenas o acesso necessário reduz o estrago se uma conta for invadida ou usada por engano. "
         "Começar como administrador, bloquear todo mundo ou tirar as senhas não segue esse princípio.", "Privilégio mínimo"),
        ("médio", "Qual é a principal vantagem da verificação em duas etapas (MFA)?",
         ("Dispensar o uso de senha em todos os serviços, já que o segundo fator a substitui",
          "Deixar o login mais rápido, porque o código chega por mensagem em poucos segundos",
          "Impedir a entrada de qualquer vírus no computador",
          "Mesmo que a senha vaze, o invasor ainda precisa do segundo fator"), 3,
         "O MFA soma à senha algo que só o usuário tem ou é (código do aplicativo, chave de segurança, biometria), e por isso a conta continua protegida se a senha vazar. "
         "Ele não elimina a senha, não acelera o login e não protege contra vírus.", "MFA (verificação em duas etapas)"),
        ("médio", "Um funcionário encontrou um pendrive no estacionamento e quer ver o conteúdo no computador do trabalho. O que você orienta?",
         ("Conectar e passar o antivírus antes de abrir os arquivos",
          "Abrir só as fotos, porque imagens não têm vírus",
          "Não conectar e entregar o pendrive à TI",
          "Conectar em um computador antigo da empresa, que não tem nada importante"), 2,
         "Pendrives deixados de propósito são um golpe comum: só de ser conectado, o aparelho pode executar código malicioso, sem que se abra arquivo algum. "
         "Nem o antivírus nem um computador antigo (que continua na rede) tornam isso seguro; entregue o pendrive à segurança.", "Pendrive desconhecido"),
        ("médio", "Por que os notebooks corporativos devem ter o disco criptografado?",
         ("Para o notebook ficar mais rápido ao iniciar",
          "Para que a senha do Windows proteja os dados com o disco retirado",
          "Para que, em caso de perda ou roubo, os dados não possam ser lidos sem a chave",
          "Para substituir o backup dos arquivos"), 2,
         "Com o disco criptografado, quem roubar o notebook, ou tirar o disco e ligá-lo em outro computador, não consegue ler o conteúdo sem a chave. "
         "A senha do Windows sozinha não protege um disco removido, e a criptografia não acelera o notebook nem substitui o backup.", "Criptografia de disco"),
        ("difícil", "Um usuário liga para o suporte e pede para redefinir a senha de um colega que 'está de férias e precisa de acesso urgente'. O que você faz?",
         ("Só redefinir com a identidade do dono confirmada ou a autorização formal do gestor",
          "Redefinir a senha na hora, pois o colega é da mesma equipe e o pedido parece urgente",
          "Redefinir e enviar a nova senha por e-mail para quem ligou, para resolver o mais rápido possível",
          "Pedir a senha antiga do colega para conferir se o pedido é verdadeiro"), 0,
         "Pedidos urgentes em nome de outra pessoa são o jeito clássico da engenharia social. "
         "O suporte só redefine uma senha depois de confirmar a identidade do dono, ou com autorização formal, e nunca pede nem envia senhas por canais inseguros.", "Engenharia social"),
        ("difícil", "Um usuário avisa que os arquivos do computador ganharam outra extensão e aparece uma mensagem pedindo pagamento. O que você faz primeiro?",
         ("Pagar o resgate rapidamente para recuperar os arquivos",
          "Desconectar o computador da rede (cabo e Wi-Fi) e avisar a equipe de segurança",
          "Conectar o pendrive de backup ao computador para copiar os arquivos antes que sumam",
          "Reiniciar o computador várias vezes para ver se o problema some"), 1,
         "O primeiro passo é conter: tirar o computador da rede impede que o ransomware se espalhe para outros equipamentos, e a equipe de segurança conduz o resto. "
         "Conectar o pendrive de backup pode infectá-lo, e pagar o resgate não garante a recuperação nem é decisão do suporte.", "Ransomware"),
    )),
    "Atendimento e processos": ("atd", ("Cenários de suporte", "Treino técnico"), (
        ("fácil", "O que deve constar no registro de um chamado ao encerrá-lo?",
         ("Só a palavra 'resolvido', já que o chamado fechado não precisa de detalhes",
          "A senha do usuário, para facilitar um novo atendimento do mesmo problema",
          "O problema relatado, o que foi feito e o resultado, sem senhas",
          "Apenas o nome do técnico que atendeu"), 2,
         "Um bom registro permite que outra pessoa entenda o caso e reaproveite a solução: o que foi relatado, o que foi feito e o resultado. "
         "Senhas nunca entram no chamado, e 'resolvido' ou só o nome do técnico não informam nada.", "Registro do chamado"),
        ("fácil", "Qual destes é uma requisição de serviço, e não um incidente?",
         ("A impressora do setor parou de funcionar e ninguém consegue imprimir",
          "O e-mail está fora do ar para todo o setor, desde a manhã de hoje",
          "O computador de um usuário desliga sozinho",
          "Um pedido para instalar um programa aprovado pela empresa"), 3,
         "Incidente é algo que parou ou piorou e precisa ser restabelecido. Requisição é um pedido comum e previsto, como instalar um programa autorizado ou criar um acesso. "
         "As outras três alternativas são falhas.", "Incidente e requisição"),
        ("fácil", "O que significa escalonar um chamado?",
         ("Encerrar o chamado para não perder o prazo do SLA, mesmo sem a solução",
          "Apagar o chamado e abrir outro igual",
          "Pedir ao usuário que tente resolver sozinho e que não ligue mais para o suporte por isso",
          "Passar o chamado a quem pode resolver (nível superior ou especialista), avisando o usuário"), 3,
         "Escalonar é encaminhar o chamado, com tudo o que já foi testado, a quem tem mais conhecimento ou autoridade (N2, N3, outra equipe), quando o N1 não resolve ou o prazo corre risco. "
         "O usuário continua sendo informado.", "Escalonamento"),
        ("médio", "Quatro chamados chegaram ao mesmo tempo. Qual deve ser atendido primeiro, considerando impacto e urgência?",
         ("O sistema de vendas parou para a loja inteira, em pleno horário de movimento",
          "A impressora de uma pessoa parou, mas há outra funcionando ao lado",
          "Um usuário pede a instalação de um programa de edição de fotos",
          "Um usuário pede um mouse novo, porque o atual funciona, mas está feio"), 0,
         "A prioridade vem do impacto (quantas pessoas ou quanto do negócio é afetado) e da urgência (quanto tempo se pode esperar). "
         "Uma loja inteira parada gera prejuízo imediato; os outros chamados afetam uma pessoa ou podem esperar.", "Prioridade: impacto e urgência"),
        ("médio", "O que é um SLA (acordo de nível de serviço)?",
         ("Um programa que atende os chamados sozinho",
          "O compromisso de prazos de atendimento e de solução, conforme a prioridade",
          "A lista de usuários e de setores autorizados a abrir chamados no sistema do suporte",
          "A licença de uso de um software"), 1,
         "O SLA combina com o cliente quanto tempo o suporte leva para responder e para resolver cada tipo de chamado, em geral conforme a prioridade. "
         "Ele não é um programa, uma lista de usuários nem uma licença.", "SLA"),
        ("médio", "O usuário está nervoso porque o problema dura horas. Qual é a melhor postura?",
         ("Explicar que, provavelmente, o erro foi dele",
          "Ouvir sem interromper, reconhecer o problema e explicar o próximo passo e o prazo",
          "Usar termos técnicos para mostrar que você domina o assunto",
          "Pedir que ele abra outro chamado, pois este já está muito longo e difícil de acompanhar"), 1,
         "Quem se sente ouvido se acalma: escute, reconheça o transtorno e diga o que vai acontecer e quando. "
         "Culpar o usuário, usar jargão ou empurrá-lo para um novo chamado só piora a situação.", "Atendimento a usuário nervoso"),
        ("médio", "Para que serve uma base de conhecimento no suporte?",
         ("Reunir soluções documentadas para resolver mais rápido problemas que se repetem",
          "Guardar as senhas dos usuários e dos administradores para consultas rápidas da equipe",
          "Armazenar as cópias de segurança dos computadores e dos servidores da empresa",
          "Registrar o salário, as férias e as horas extras dos técnicos e dos demais funcionários"), 0,
         "A base de conhecimento reúne artigos com problemas conhecidos e como resolvê-los, o que acelera o atendimento e padroniza as respostas. "
         "Senhas, backups e dados de RH ficam em outros sistemas, com outro controle de acesso.", "Base de conhecimento"),
        ("médio", "Quando o técnico deve encerrar um chamado?",
         ("Quando o prazo do SLA estiver terminando, para não estourar",
          "Assim que enviar a solução por e-mail, mesmo que o usuário ainda não tenha respondido nada",
          "Depois de resolver, confirmar com o usuário que está tudo certo e registrar a solução",
          "Assim que o usuário demorar uma hora para responder a uma mensagem"), 2,
         "O chamado só se encerra quando o problema foi resolvido e o usuário confirmou, com a solução registrada. "
         "Encerrar para fugir do prazo ou sem confirmação esconde problemas e gera reabertura.", "Encerramento do chamado"),
        ("difícil", "No ITIL, o que é um 'problema'?",
         ("Qualquer chamado aberto por um usuário",
          "Um incidente que o técnico não conseguiu resolver e precisou escalonar a outro nível",
          "A causa raiz de um ou mais incidentes, investigada para que não se repitam",
          "Uma reclamação sobre o atendimento de um técnico"), 2,
         "No ITIL, o incidente é a falha e o problema é a causa por trás dela: resolver o incidente restabelece o serviço, e tratar o problema evita que ele volte. "
         "Um incidente que o técnico não resolve é apenas escalonado, não vira 'problema' por isso.", "Problema e causa raiz (ITIL)"),
        ("difícil", "Antes de fazer uma mudança grande em um servidor de produção, o que o processo de gestão de mudanças pede?",
         ("Aplicar na hora, fora do expediente, e avisar depois",
          "Registrar a mudança, avaliar riscos, obter aprovação e ter um plano para desfazer",
          "Aplicar primeiro direto em produção, para ver se dá algum erro",
          "Deixar o usuário mais antigo da equipe decidir sozinho"), 1,
         "Mudanças sem controle são uma causa comum de quedas. O processo pede registro, análise de risco, aprovação e plano de retorno (para desfazer), de preferência com teste prévio e aviso aos afetados; "
         "aplicar sem aprovação ou testar em produção é arriscado.", "Gestão de mudanças"),
    )),
    "Nuvem e Microsoft 365/Google Workspace": ("nuv", ("Treino técnico", "Cenários de suporte"), (
        ("fácil", "O e-mail corporativo acessado pelo navegador, sem que a empresa mantenha servidor próprio, é um exemplo de qual modelo?",
         ("IaaS (infraestrutura como serviço)",
          "PaaS (plataforma como serviço)",
          "SaaS (software como serviço)",
          "Servidor local (on-premises)"), 2,
         "No SaaS o provedor entrega o software pronto, como o e-mail ou os editores de documentos, e cuida de servidores e atualizações. "
         "No IaaS a empresa aluga máquinas, no PaaS uma plataforma para o seu código, e no servidor local ela mantém tudo sozinha.", "IaaS, PaaS e SaaS"),
        ("fácil", "Um funcionário novo tem a conta criada no serviço de e-mail corporativo, mas não consegue abrir a caixa de entrada. Qual é uma causa comum?",
         ("A conta ainda não recebeu uma licença do serviço",
          "O usuário precisa ser administrador global para abrir a própria caixa",
          "A caixa de entrada dele está cheia, por causa de e-mails antigos",
          "O usuário nunca enviou nenhum e-mail"), 0,
         "Em suítes como Microsoft 365 e Google Workspace, ter a conta não basta: o e-mail e os demais serviços só funcionam depois que uma licença é atribuída ao usuário. "
         "Ser administrador não é necessário, e uma conta nova não pode ter a caixa cheia.", "Licenças de usuário"),
        ("médio", "Um usuário trocou de celular e perdeu o acesso ao aplicativo de verificação em duas etapas. O que o suporte faz?",
         ("Desativar o MFA da conta de forma definitiva",
          "Confirmar a identidade do usuário e ajudá-lo a cadastrar o novo celular",
          "Pedir a senha do usuário para fazer o login por ele",
          "Criar uma conta nova, com outro nome, para o usuário"), 1,
         "O suporte confirma a identidade pelo procedimento da empresa, para não entregar a conta a um golpista, e então redefine o método de verificação para o usuário cadastrar o aparelho novo. "
         "Desligar o MFA para sempre enfraquece a conta, e o suporte nunca usa a senha do usuário.", "MFA: celular novo ou perdido"),
        ("médio", "O setor de atendimento quer um endereço, como atendimento@empresa, que várias pessoas leiam e respondam. O que é mais adequado?",
         ("Uma conta de usuário comum, com a senha passada para todos os que atendem o setor",
          "Redirecionar tudo para o celular pessoal de um funcionário",
          "Uma caixa compartilhada ou um grupo de e-mail, com os membros autorizados",
          "Uma pasta de rede com o mesmo nome do endereço"), 2,
         "Caixas compartilhadas e grupos permitem vários membros, cada um com seu login, seu MFA e o registro de quem fez o quê, e quem sai da equipe é só retirado do grupo. "
         "Senha compartilhada perde esse controle, e celular pessoal ou pasta de rede não atendem à necessidade.", "Caixa compartilhada e grupos de e-mail"),
        ("fácil", "Um colega só precisa ler um documento que está na nuvem. Qual permissão você dá a ele?",
         ("Editor, para ele conseguir fazer qualquer coisa",
          "Proprietário, para ele não precisar pedir de novo",
          "Link público na internet, para facilitar o acesso",
          "Visualizador (somente leitura)"), 3,
         "Pelo privilégio mínimo, dê só o acesso necessário: quem só precisa ler recebe a permissão de visualização. "
         "Dar edição, propriedade ou link público sem restrição amplia o risco de alteração, exclusão ou vazamento.", "Permissões de compartilhamento"),
        ("médio", "Um usuário apagou por engano uma pasta sincronizada com a nuvem, e ela sumiu também dos outros aparelhos dele. Por quê?",
         ("A sincronização espelha até as exclusões; não é backup, mas a lixeira da nuvem pode restaurar",
          "A nuvem tem defeito e apaga arquivos sozinha",
          "Foi um vírus, com certeza",
          "A sincronização guarda cópias antigas para sempre, só visíveis ao administrador"), 0,
         "Sincronizar mantém os aparelhos iguais, inclusive no que é apagado, e por isso não substitui o backup. "
         "Em geral a lixeira da nuvem guarda os itens por um tempo, e é por ela que se tenta restaurar. Não é defeito da nuvem nem, necessariamente, vírus.", "Sincronização não é backup"),
        ("médio", "Um funcionário foi desligado da empresa. O que fazer com a conta dele na nuvem, no primeiro momento?",
         ("Excluir a conta na hora, com todos os e-mails e arquivos",
          "Deixar a conta ativa por tempo indeterminado, por precaução",
          "Passar a senha dele ao gestor, para que ele leia os e-mails e os arquivos dele",
          "Bloquear o acesso e preservar os dados, conforme a política, antes de excluir"), 3,
         "Bloquear o acesso corta o risco imediato, e preservar e-mails e arquivos permite repassá-los ao gestor ou atender exigências legais antes de excluir. "
         "Excluir de imediato pode perder dados importantes, e conta ativa ou senha repassada são brechas de segurança.", "Desligamento de usuário"),
        ("médio", "Um fornecedor diz que enviou um e-mail, mas ele não aparece na caixa de entrada do usuário. O que você verifica primeiro?",
         ("Reinstalar o programa de e-mail no computador do usuário",
          "A pasta de spam e a quarentena do filtro",
          "Trocar o endereço de e-mail do usuário por outro",
          "Aumentar o espaço de armazenamento do computador do usuário, para a caixa não encher"), 1,
         "Mensagens legítimas caem no spam ou ficam na quarentena do filtro com frequência, e olhar ali é o teste mais rápido e sem risco. "
         "Reinstalar o programa de e-mail ou trocar o endereço só se justificam depois, e o espaço do computador não influencia o recebimento.", "E-mail que não chegou (spam e quarentena)"),
        ("difícil", "E-mails enviados pela empresa estão caindo no spam dos clientes. Qual registro de DNS ajuda a provar que o servidor está autorizado a enviar e-mails em nome do domínio?",
         ("O registro MX, que define para onde vão os e-mails recebidos pelo domínio da empresa",
          "O registro A, que aponta o nome do site para um IP",
          "O registro SPF, que lista quem pode enviar e-mails em nome do domínio",
          "O registro CNAME, que cria um apelido para outro nome"), 2,
         "O SPF, junto com o DKIM e o DMARC, é o que os servidores de destino consultam para saber se o remetente está autorizado, e a falta dele aumenta a chance de cair no spam. "
         "O MX só diz onde receber, o A aponta nomes para IPs e o CNAME cria apelidos.", "SPF, DKIM e DMARC"),
        ("difícil", "O que significa responsabilidade compartilhada na nuvem?",
         ("O provedor é responsável por tudo, até pelas senhas fracas que os usuários escolhem",
          "O provedor cuida da infraestrutura; o cliente, dos próprios dados, contas e acessos",
          "O cliente cuida dos prédios e dos servidores físicos do provedor",
          "Ninguém é responsável pelos dados guardados na nuvem"), 1,
         "O provedor garante a base (prédios, hardware, rede e a plataforma), mas configurações, contas, senhas, MFA e permissões ficam com o cliente. "
         "Por isso o suporte ainda precisa cuidar de acessos e de cópias de segurança, mesmo com os serviços na nuvem.", "Responsabilidade compartilhada na nuvem"),
    )),
    "Banco de dados e scripts básicos": ("bd", ("Praticar SQL", "Cola de comandos"), (
        ("fácil", "Qual comando SQL é usado para consultar (ler) dados de uma tabela?",
         ("INSERT", "UPDATE", "SELECT", "DELETE"), 2,
         "O SELECT lê dados sem alterá-los. O INSERT inclui novas linhas, o UPDATE altera linhas existentes e o DELETE apaga linhas.", "SELECT, INSERT, UPDATE e DELETE"),
        ("fácil", "Qual consulta traz só os clientes da cidade de Goiânia?",
         ("SELECT * FROM clientes WHERE cidade = 'Goiânia';",
          "SELECT * FROM clientes ORDER BY cidade;",
          "SELECT cidade FROM clientes;",
          "DELETE FROM clientes WHERE NOT cidade = 'Goiânia';"), 0,
         "O WHERE filtra as linhas pela condição. O ORDER BY só ordena todas as linhas, o segundo SELECT lista a coluna cidade de todos os clientes, "
         "e o DELETE apagaria os clientes de outras cidades em vez de consultar.", "Filtrar com WHERE"),
        ("fácil", "Para que serve a chave primária de uma tabela?",
         ("Criptografar os dados da tabela",
          "Identificar cada linha da tabela de forma única",
          "Impedir que a tabela receba novos dados",
          "Guardar a senha de acesso ao banco"), 1,
         "A chave primária tem valor único e não nulo em cada linha, o que permite localizá-la sem confusão e ligá-la a outras tabelas. "
         "Ela não criptografa, não bloqueia inserções e não guarda senha.", "Chave primária"),
        ("médio", "A consulta SELECT COUNT(*) FROM chamados WHERE status = 'aberto'; devolve o quê?",
         ("Todos os chamados abertos, com todas as colunas",
          "Uma mudança: todos os chamados passam a ficar com o status aberto",
          "Um apagamento: todos os chamados abertos são removidos",
          "Um número: a quantidade de chamados com status aberto"), 3,
         "O COUNT(*) devolve um número: a quantidade de linhas que passam pelo filtro do WHERE. "
         "Listar o conteúdo exigiria SELECT *, apagar é com o DELETE e mudar o status é com o UPDATE.", "COUNT"),
        ("médio", "Qual consulta mostra quantos chamados cada técnico atendeu?",
         ("SELECT tecnico, COUNT(*) FROM chamados GROUP BY tecnico;",
          "SELECT tecnico, SUM(chamados) FROM chamados GROUP BY tecnico;",
          "SELECT COUNT(*) FROM chamados;",
          "SELECT tecnico FROM chamados WHERE COUNT(*) > 1;"), 0,
         "O GROUP BY agrupa as linhas por técnico, e o COUNT(*) conta as linhas de cada grupo. "
         "O SELECT COUNT(*) sozinho dá só o total geral, o SUM(chamados) não existe e o COUNT não pode ser usado direto no WHERE.", "GROUP BY"),
        ("médio", "O que acontece ao executar DELETE FROM clientes; sem nenhuma condição WHERE?",
         ("Nada, porque falta a condição e o comando é ignorado",
          "Apenas a primeira linha da tabela é apagada",
          "Todas as linhas da tabela são apagadas",
          "A tabela clientes é removida do banco, junto com a estrutura"), 2,
         "Sem WHERE, o DELETE atinge todas as linhas da tabela, mas a tabela continua existindo, vazia. "
         "Remover a tabela inteira é o comando DROP TABLE. Por isso, o ideal é testar o filtro com um SELECT antes de apagar.", "DELETE sem WHERE"),
        ("médio", "Antes de rodar um UPDATE ou DELETE que altera muitas linhas em um banco de produção, qual é o cuidado mais importante?",
         ("Executar de imediato; se der errado, o banco se corrige sozinho e restaura as linhas",
          "Remover o WHERE para garantir que nenhuma linha fique de fora",
          "Executar o comando duas vezes, só para ter certeza",
          "Fazer um backup recente e testar o filtro com um SELECT antes de executar"), 3,
         "Alterações em massa são difíceis de desfazer. Com um backup recente dá para restaurar, e o SELECT com o mesmo WHERE mostra exatamente quais linhas serão afetadas. "
         "O banco não se corrige sozinho, e tirar o WHERE só amplia o estrago.", "Backup e cuidado ao alterar dados"),
        ("difícil", "O que faz um INNER JOIN entre as tabelas chamados e usuarios, ligando-as pela coluna usuario_id?",
         ("Devolve só as linhas que têm correspondência nas duas tabelas",
          "Devolve todas as linhas de chamados, mesmo as sem usuário correspondente",
          "Junta as duas tabelas em uma só, apagando as originais",
          "Devolve cada chamado combinado com todos os usuários, sem condição"), 0,
         "O INNER JOIN traz só o que casa dos dois lados (os chamados que têm usuário). Trazer também os chamados sem usuário é o LEFT JOIN, combinar tudo com tudo é o CROSS JOIN, "
         "e o JOIN nunca apaga nem funde as tabelas.", "JOIN"),
        ("difícil", "Um script deve testar a conexão com um servidor, repetindo o teste até 5 vezes e parando assim que ele responder. Qual estrutura é a mais adequada?",
         ("Uma variável, porque ela repete o teste sozinha",
          "Um laço (loop) com contador e condição para sair quando o servidor responder",
          "Apenas um comentário no código explicando o que deve acontecer em cada tentativa",
          "Um único if, sem repetição"), 1,
         "Repetir com limite pede um laço (for ou while) com contador, e uma condição (if) para sair quando der certo. "
         "Variável só guarda valores, comentário não executa nada e um if sozinho testa uma única vez.", "Lógica de script: laços e condições"),
        ("difícil", "Um colega quer escrever, direto no texto de um script, a senha do banco de dados. Qual é o problema?",
         ("Nenhum: scripts são sempre privados e ficam guardados só no computador de quem os escreveu",
          "A senha ocupa muito espaço no arquivo e deixa o script mais lento a cada execução",
          "Scripts não aceitam senhas com letras e números juntos, e dão erro ao serem executados",
          "Quem abrir ou copiar o arquivo vê a senha; o ideal é usar um cofre de senhas ou uma variável de ambiente"), 3,
         "Scripts são copiados, guardados em pastas compartilhadas e enviados a outras pessoas, e a senha vai junto, exposta a quem os vir. "
         "O correto é pedir a senha na hora de executar ou buscá-la em um cofre ou variável de ambiente, com acesso controlado.", "Senhas dentro de scripts"),
    )),
}


class Questao(NamedTuple):
    id: str
    area: str
    nivel: str
    enunciado: str
    alternativas: tuple
    certa: int  # Índice da alternativa certa, em `alternativas`
    porque: str
    revise: str  # O assunto para estudar


QUESTOES = tuple(Questao(f"{prefixo}{n:02d}", area, *dados) for area, (prefixo, _, lista) in _BANCO.items() for n, dados in enumerate(lista, 1))
AREAS = tuple(_BANCO)
ONDE_TREINAR = {area: onde for area, (_, onde, _) in _BANCO.items()}
_POR_AREA = {area: tuple(q for q in QUESTOES if q.area == area) for area in AREAS}


class Item(NamedTuple):
    """Uma questão dentro de uma prova, com as alternativas na ordem em que aparecem."""
    questao: Questao
    ordem: tuple  # ordem[p] = índice (em questao.alternativas) do texto mostrado na posição p

    @property
    def textos(self):
        return tuple(self.questao.alternativas[i] for i in self.ordem)

    @property
    def certa(self):
        """A posição (na tela) da alternativa certa."""
        return self.ordem.index(self.questao.certa)


class Prova(NamedTuple):
    semente: int
    area: str  # None = todas as áreas
    itens: tuple

    @property
    def limite(self):
        return limite_segundos(len(self.itens))


class Errada(NamedTuple):
    numero: int  # Posição da questão na prova, a partir de 1
    area: str
    enunciado: str
    alternativas: tuple  # Na ordem em que apareceram
    escolhida: int  # Posição que o usuário marcou; None = em branco
    certa: int
    porque: str
    revise: str


class Revisar(NamedTuple):
    assunto: str
    erros: int
    area: str
    onde: tuple  # Nomes das funções do app para treinar


class Resultado(NamedTuple):
    total: int
    acertos: int
    em_branco: int
    nota: int  # De 0 a 100
    por_area: tuple  # (área, acertos, total, nota), na ordem de AREAS; só as áreas que caíram na prova
    segundos: int
    limite: int
    erradas: tuple
    revisar: tuple  # Do assunto em que mais errou para o que menos errou


# --- Montagem, tempo e correção ---
def limite_segundos(quantidade):
    return quantidade * SEGUNDOS_POR_QUESTAO

def tamanho_da_prova(quantidade, area=None):
    """Quantas questões a prova terá: uma área só tem 10, então a prova dela nunca passa disso."""
    if not isinstance(quantidade, int) or isinstance(quantidade, bool) or quantidade not in QUANTIDADES:
        raise ValueError(f"A prova tem {', '.join(map(str, QUANTIDADES))} questões.")
    if area is not None and area not in AREAS:
        raise ValueError("Área que não existe.")
    return min(quantidade, len(_POR_AREA[area])) if area else quantidade

def montar(semente, quantidade, area=None):
    """A prova da `semente`: sem questão repetida, com as áreas bem divididas (sorteadas pela semente) ou só a `area`. A mesma semente dá sempre a mesma prova.
    A certa cai nas 4 posições em partes iguais (mais ou menos uma): nenhuma posição passa de 30% das questões."""
    if isinstance(semente, bool) or not isinstance(semente, int) or semente < 0:
        raise ValueError("A semente é um número inteiro, de 0 para cima.")
    n = tamanho_da_prova(quantidade, area)
    sorteio = random.Random(semente)
    if area:
        escolhidas = sorteio.sample(_POR_AREA[area], n)
    else:
        cotas = [n // len(AREAS)] * len(AREAS)
        for i in sorteio.sample(range(len(AREAS)), n % len(AREAS)):
            cotas[i] += 1
        escolhidas = [q for a, cota in zip(AREAS, cotas) for q in sorteio.sample(_POR_AREA[a], cota)]
        sorteio.shuffle(escolhidas)
    lugares = [i % ALTERNATIVAS for i in range(n)]
    sorteio.shuffle(lugares)
    itens = []
    for q, lugar in zip(escolhidas, lugares):
        ordem = [i for i in range(ALTERNATIVAS) if i != q.certa]
        sorteio.shuffle(ordem)
        ordem.insert(lugar, q.certa)
        itens.append(Item(q, tuple(ordem)))
    return Prova(semente, area, tuple(itens))

def _percentual(acertos, total):
    return (200 * acertos + total) // (2 * total)  # Arredonda para cima na metade, sem depender do arredondamento do float

def corrigir(prova, respostas, segundos=0):
    """Confere as `respostas` (uma por questão: a posição marcada, de 0 a 3, ou None se ficou em branco). Em branco conta como erro."""
    if len(respostas) != len(prova.itens) or any(r is not None and (isinstance(r, bool) or not isinstance(r, int) or not 0 <= r < ALTERNATIVAS) for r in respostas):
        raise ValueError("As respostas não combinam com a prova.")
    por_area, erradas = {}, []
    for numero, (item, resposta) in enumerate(zip(prova.itens, respostas), 1):
        q = item.questao
        acertos, total = por_area.get(q.area, (0, 0))
        certo = resposta == item.certa
        por_area[q.area] = (acertos + certo, total + 1)
        if not certo:
            erradas.append(Errada(numero, q.area, q.enunciado, item.textos, resposta, item.certa, q.porque, q.revise))
    assuntos = {}
    for e in erradas:
        assuntos.setdefault(e.revise, []).append(e.area)
    revisar = sorted((Revisar(assunto, len(areas), areas[0], ONDE_TREINAR[areas[0]]) for assunto, areas in assuntos.items()), key=lambda r: -r.erros)  # Empate: o que errou primeiro
    acertos = sum(a for a, _ in por_area.values())
    return Resultado(len(prova.itens), acertos, sum(r is None for r in respostas), _percentual(acertos, len(prova.itens)),
                     tuple((a, *por_area[a], _percentual(*por_area[a])) for a in AREAS if a in por_area), max(0, int(segundos)), prova.limite, tuple(erradas), tuple(revisar))


# --- Textos (os mesmos na janela e no celular) ---
def relogio(segundos):
    """O relógio da contagem regressiva: 29:59."""
    return f"{max(0, segundos) // 60:02d}:{max(0, segundos) % 60:02d}"

def duracao(segundos):
    horas, resto = divmod(max(0, int(segundos)), 3600)
    minutos, segundos = divmod(resto, 60)
    return f"{horas} h {minutos:02d} min" if horas else f"{minutos} min {segundos:02d} s" if minutos else f"{segundos} s"

def _lista(nomes):
    return nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}"

def linha_de_revisao(r):
    return f"{r.assunto}: {r.erros} {'erro' if r.erros == 1 else 'erros'} ({r.area}). Treine em: {_lista(r.onde)}."

def texto_da_alternativa(textos, posicao):
    return "(em branco)" if posicao is None else f"{LETRAS[posicao]}) {textos[posicao]}"

def texto_da_errada(e):
    return (f"{e.numero}. {e.enunciado}\n   ✘ Sua resposta: {texto_da_alternativa(e.alternativas, e.escolhida)}\n   ✔ Certa: {texto_da_alternativa(e.alternativas, e.certa)}\n"
            f"   Por quê: {e.porque}")

def texto_do_resultado(resultado, agora=None, limite=None):
    """O resultado inteiro em texto, para copiar e colar nas suas anotações. Com `limite` de letras (o celular só copia 20 mil), as últimas erradas que não couberem ficam de fora."""
    r = resultado
    linhas = [f"Simulado de prova técnica — {(agora or datetime.now()).strftime('%d/%m/%Y %H:%M')}",
              f"Nota: {r.nota} de 100 ({r.acertos} de {r.total} questões certas" + (f", {r.em_branco} em branco)" if r.em_branco else ")"),
              f"Tempo: {duracao(r.segundos)} (limite da prova: {duracao(r.limite)})", "", "Nota por área:"]
    linhas += [f"- {area}: {acertos} de {total} ({nota})" for area, acertos, total, nota in r.por_area]
    if r.revisar:
        linhas += ["", "Revise isto:"] + [f"- {linha_de_revisao(x)}" for x in r.revisar] + ["", "Questões erradas:"]
    erradas = [texto_da_errada(e) for e in r.erradas]
    while limite and erradas and len("\n".join(linhas + erradas)) > limite - 100:  # 100 letras de folga para o aviso do fim
        erradas.pop()
    if len(erradas) < len(r.erradas):
        erradas.append(f"(Mais {len(r.erradas) - len(erradas)} questões erradas não couberam aqui.)")
    return "\n".join(linhas + erradas)


# --- Histórico (no banco do app) ---
def _nota_valida(nota):
    return isinstance(nota, int) and not isinstance(nota, bool) and 0 <= nota <= 100

def _prova_valida(p):
    return (isinstance(p, dict) and isinstance(p.get("data"), str) and isinstance(p.get("questoes"), int) and _nota_valida(p.get("nota"))
            and isinstance(p.get("areas"), dict) and all(isinstance(a, str) and _nota_valida(n) for a, n in p["areas"].items()))

def historico():
    """{'provas': as últimas 10, a mais antiga primeiro, 'melhor': a melhor nota de todas as provas (None se ainda não há)}. Registro estragado é ignorado."""
    try:
        guardado = json.loads(cand_db.meta_obter(CHAVE) or "")
    except ValueError:
        guardado = None
    guardado = guardado if isinstance(guardado, dict) else {}
    provas = [p for p in guardado["provas"] if _prova_valida(p)][-MAX_PROVAS:] if isinstance(guardado.get("provas"), list) else []
    notas = [p["nota"] for p in provas] + ([guardado["melhor"]] if _nota_valida(guardado.get("melhor")) else [])
    return {"provas": provas, "melhor": max(notas) if notas else None}

def registrar(resultado, chave=None, agora=None):
    """Guarda a prova no histórico e devolve o histórico novo. Prova toda em branco não conta (devolve None). Com `chave`, a mesma prova não entra duas vezes
    (o celular pode mandar o mesmo toque de novo)."""
    if resultado.em_branco == resultado.total:
        return None
    atual = historico()
    if chave and any(p.get("chave") == chave for p in atual["provas"]):
        return atual
    prova = {"data": (agora or datetime.now()).strftime("%Y-%m-%d %H:%M"), "questoes": resultado.total, "nota": resultado.nota,
             "areas": {area: nota for area, _, _, nota in resultado.por_area}, **({"chave": chave} if chave else {})}
    novo = {"provas": (atual["provas"] + [prova])[-MAX_PROVAS:], "melhor": max(resultado.nota, atual["melhor"] or 0)}
    cand_db.meta_salvar(CHAVE, json.dumps(novo, ensure_ascii=False))
    return novo

def media_ultimas(quantas=3, hist=None):
    """(média, quantas provas entraram na conta) das últimas `quantas` provas; None se ainda não há prova."""
    notas = [p["nota"] for p in (hist or historico())["provas"][-quantas:]]
    return ((2 * sum(notas) + len(notas)) // (2 * len(notas)), len(notas)) if notas else None

def texto_da_evolucao(hist=None):
    """'Sua média nas últimas 3 provas: 72. A última foi 8 pontos acima da anterior. Melhor nota: 90.'"""
    hist = hist or historico()
    media = media_ultimas(3, hist)
    if not media:
        return "Você ainda não fez nenhuma prova."
    notas = [p["nota"] for p in hist["provas"]]
    frase = f"Sua média nas últimas {media[1]} provas: {media[0]}." if media[1] > 1 else f"Sua primeira prova: {notas[-1]}."
    if len(notas) > 1:
        dif = notas[-1] - notas[-2]
        frase += " A última foi " + (f"{dif} pontos acima da anterior." if dif > 0 else f"{-dif} pontos abaixo da anterior." if dif < 0 else "igual à anterior.")
    return f"{frase} Melhor nota: {hist['melhor']}."

def _data_curta(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M").strftime("%d/%m %H:%M")
    except ValueError:
        return texto[:16]

def linhas_do_historico(hist=None):
    """As provas guardadas, da mais nova para a mais antiga: (data, questões, nota, área em que foi pior)."""
    provas = (hist or historico())["provas"]
    return [(_data_curta(p["data"]), p["questoes"], p["nota"], min(p["areas"], key=p["areas"].get) if p["areas"] else "—") for p in reversed(provas)]
