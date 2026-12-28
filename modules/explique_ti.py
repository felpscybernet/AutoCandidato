"""Explique em 20 segundos: o app dá um conceito de TI de entrevista (DNS, RAID, VPN, SLA, Git...), você escreve a sua explicação com palavras simples e ele
confere, sem IA e sem internet, o que dá para conferir num texto: as ideias-chave, o tamanho e o tempo de fala, se a primeira frase diz o que a coisa é, se
tem analogia ou exemplo, se toda sigla é explicada e as muletas de fala, com uma nota de 0 a 100 que mostra a conta. Depois da conferência vêm a explicação-modelo,
a analogia, a pergunta que o entrevistador costuma fazer em seguida e o erro mais comum. No banco do app (meta) ficam só a melhor nota, o número de tentativas e a
data da última de cada conceito, neste computador: o texto que você escreve nunca é guardado."""
import json
import random
import re
from collections import Counter, namedtuple
from datetime import date

from .utils import remover_acentos
import modules.candidaturas as cand_db

PREFIXO = "explique_ti:"  # Uma chave por conceito: explique_ti:<id> -> {"melhor", "tentativas", "ultima"}
AREAS = ("Redes", "Sistemas", "Nuvem e infraestrutura", "Segurança", "Atendimento e dados")
ICONES = {"ok": "✔", "aviso": "⚠", "erro": "✘"}
PALAVRAS_POR_SEGUNDO = 2.4  # Explicar em voz alta, com calma: 20 segundos dão uns 48 palavras
IDEAL_MIN, IDEAL_MAX = 30, 60  # A faixa de palavras que cabe em uns 20 segundos
AVISO_CURTO, AVISO_LONGO = 20, 80  # Entre o aviso e o ideal o tamanho vale metade dos pontos; fora do aviso, nada
NOTA_BOA = 70  # De 70 para cima o conceito já vai bem e desce na ordem da lista
# (chave, título, pontos): os pontos somam 100 e são a conta da nota
CONFERENCIAS = (("ideias", "Ideias-chave", 35), ("tamanho", "Tamanho e tempo", 20), ("abertura", "Começa dizendo o que é", 15),
                ("siglas", "Siglas explicadas", 10), ("analogia", "Analogia ou exemplo", 10), ("muletas", "Muletas de fala", 10))
_INFO = {chave: (titulo, maximo) for chave, titulo, maximo in CONFERENCIAS}
PONTOS_DA_ABERTURA_VAGA = 8  # A frase diz o que a coisa faz, mas com "negócio" ou "coisa" no lugar do nome do que ela é

Ideia = namedtuple("Ideia", "texto formas padroes")
Conceito = namedtuple("Conceito", "id nome area modelo analogia pergunta resposta erro ideias")
Conferencia = namedtuple("Conferencia", "chave titulo estado pontos maximo mensagem")  # estado: ok, aviso ou erro
Conferido = namedtuple("Conferido", "palavras segundos resumo conferencias nota conta ideias")  # nota: None com o texto vazio; ideias: ((texto, apareceu), ...)
Progresso = namedtuple("Progresso", "melhor tentativas ultima")


def _normalizar(texto):
    """Sem acento e em minúsculas: é assim que o texto é comparado com as formas das ideias."""
    return remover_acentos(texto or "").lower()


def _palavra(p):
    """Palavras de 4 letras ou mais valem pelo começo (nome vale nomes); as curtas, inteiras (em não vale empresa)."""
    return re.escape(p) + (r"\w*" if len(p) >= 4 else r"\b")


def _padrao(forma):
    """A forma como um padrão: as palavras na ordem, com até 2 palavras no meio (traduz nome acha “traduz os nomes”)."""
    palavras = re.findall(r"\w+", forma)
    return re.compile(r"(?<!\w)" + r"(?:\W+\w+){0,2}?\W+".join(_palavra(p) for p in palavras))


def _ideia(texto):
    """'o que dizer|forma|forma...': as formas são trechos que, no texto, mostram que a ideia foi dita."""
    rotulo, *formas = (p.strip() for p in texto.split("|"))
    formas = tuple(_normalizar(f) for f in formas if f)
    return Ideia(rotulo, formas, tuple(_padrao(f) for f in formas))


def _c(id, nome, area, modelo, analogia, pergunta, resposta, erro, *ideias):
    return Conceito(id, nome, area, modelo, analogia, pergunta, resposta, erro, tuple(_ideia(i) for i in ideias))


# Cada conceito: id, nome, área, explicação-modelo (de 38 a 55 palavras, ela mesma tira nota 100 na conferência), analogia, pergunta de acompanhamento,
# resposta curta, erro mais comum e de 3 a 5 ideias-chave (o rótulo e de 2 a 5 formas de a ideia aparecer no texto).
CONCEITOS = (
    # --- Redes ---
    _c("dns", "DNS", "Redes",
       "O DNS é o sistema que traduz o nome de um site, como google.com, no endereço numérico (o IP) onde ele fica. Ao abrir um site, o computador pergunta esse endereço a um servidor DNS. É como consultar a agenda do celular: sem ela, teríamos de decorar os números.",
       "É a agenda de contatos da internet: você procura pelo nome e ela devolve o número do telefone.",
       "O que acontece se o servidor de DNS ficar fora do ar?",
       "Os sites continuam no ar, mas o computador não consegue achar o endereço pelo nome. Só abre digitando o número do site ou trocando para outro servidor de DNS.",
       "Confundir o DNS com o DHCP. O DHCP entrega ao computador o endereço dele na rede; o DNS só descobre o endereço de um site a partir do nome.",
       "traduz o nome do site em endereço numérico|traduz nome|converte nome|transforma nome|nome em endereço|nome em número",
       "o computador pergunta o endereço a um servidor de DNS|pergunta|consulta|servidor dns|servidor de dns|resolve",
       "sem ele teríamos de decorar os números|decorar|decore|decorando|sem o dns|sem dns"),
    _c("dhcp", "DHCP", "Redes",
       "O DHCP é o serviço que entrega a cada aparelho que entra na rede um endereço (o IP) livre, de forma automática, sem ninguém configurar à mão. Também informa o gateway, a porta de saída para a internet. É como a recepção de um hotel, que entrega a chave de um quarto vago.",
       "É a recepção de um hotel: cada hóspede que chega recebe a chave de um quarto vago, sem escolher o número.",
       "Quando vale a pena usar IP fixo em vez de DHCP?",
       "Em servidores, impressoras e câmeras, que precisam ser achados sempre no mesmo endereço. Os computadores e celulares dos usuários podem receber o endereço do DHCP.",
       "Achar que o DHCP traduz nomes de sites. Isso é o DNS; o DHCP só entrega o endereço e as outras configurações da rede.",
       "entrega um endereço ao aparelho que entra na rede|entrega|atribui|distribui|fornece|dá um endereço",
       "de forma automática, sem configurar à mão|automática|à mão|manual|sem configurar",
       "também informa o gateway, a porta de saída|gateway|porta de saída|máscara"),
    _c("vpn", "VPN", "Redes",
       "A VPN é um túnel protegido, criado pela internet, que liga o seu computador à rede da empresa como se você estivesse lá dentro. Os dados viajam criptografados, ou seja, embaralhados, e ninguém no meio do caminho consegue ler. É parecido com um corredor fechado dentro de uma rua movimentada.",
       "É um corredor fechado e vigiado no meio de uma rua cheia: quem passa por ele não é visto pelos outros.",
       "Qual a diferença entre uma VPN de empresa e uma VPN comercial de privacidade?",
       "A de empresa leva você à rede interna da empresa, para acessar sistemas e arquivos. A comercial só esconde o seu tráfego atrás do servidor de quem a vende e não dá acesso a rede nenhuma.",
       "Dizer que a VPN deixa tudo anônimo e seguro. Ela protege o caminho dos dados, mas não protege contra vírus, golpes ou um site malicioso.",
       "cria um túnel protegido pela internet|túnel|conexão protegida|conexão segura|canal seguro",
       "liga o computador à rede da empresa|rede da empresa|rede interna|acesso remoto|como se estivesse lá|dentro da rede",
       "os dados viajam criptografados|criptograf|embaralh|cifrad|protegid"),
    _c("nat", "NAT", "Redes",
       "O NAT é o recurso do roteador que permite a vários aparelhos usarem um único endereço público, o que economiza endereços, que são poucos. Na saída, ele troca o endereço interno pelo público e, na volta, faz o inverso. É como a portaria de um prédio, que entrega a carta ao morador certo.",
       "É a portaria de um prédio: todos os moradores usam o mesmo endereço da rua, e a portaria entrega cada carta ao morador certo.",
       "O NAT atrapalha acessar um computador de casa pela internet? Como resolver?",
       "Atrapalha, porque de fora só se vê o endereço público. Resolve-se com o redirecionamento de portas no roteador, com uma VPN ou com um serviço de acesso remoto.",
       "Confundir o NAT com firewall. O NAT economiza endereços públicos; esconder os aparelhos de dentro é só um efeito colateral, não uma proteção de verdade.",
       "vários aparelhos dividem um único endereço público|único endereço|um endereço público|um só endereço|compartilham|dividem",
       "troca o endereço interno pelo público|troca o endereço|traduz o endereço|converte o endereço|endereço interno|endereço privado",
       "economiza endereços públicos, que são poucos|economiza|poucos endereços|falta de endereço|escassez"),
    _c("vlan", "VLAN", "Redes",
       "A VLAN é uma divisão lógica de uma rede física em redes separadas, feita no switch, sem precisar de cabos novos. Cada setor, como o financeiro e o atendimento, fica na sua rede e só conversa com os outros se for permitido. É como dividir um salão em salas com divisórias.",
       "É dividir um salão grande em salas com divisórias: o espaço é o mesmo, mas cada grupo trabalha no seu canto.",
       "Para dois setores em VLANs diferentes conversarem, o que é preciso?",
       "Um roteador, ou um switch com função de roteamento, que faça a ligação entre as duas redes. É nele também que se define o que pode passar de uma para a outra.",
       "Achar que a VLAN é uma rede física nova. Os cabos e o switch são os mesmos; a separação é feita por configuração.",
       "divide uma rede física em redes separadas|divisão lógica|redes separadas|dividir a rede|separa a rede|segmenta",
       "feita no switch, sem cabos novos|switch|sem cabos|sem novos cabos|mesmo cabo|sem precisar de cabos",
       "separa os setores e controla quem conversa com quem|setor|conversa com os outros|isola|isolamento|segurança"),
    _c("tcp_udp", "TCP x UDP", "Redes",
       "O TCP e o UDP são duas formas de enviar dados pela rede. O TCP confirma que cada pedaço chegou, na ordem certa, e reenvia o que se perdeu, por isso é confiável, como numa carta com aviso de recebimento. O UDP envia sem confirmar, é mais rápido e serve para vídeo e chamadas.",
       "O TCP é a carta registrada, com aviso de recebimento; o UDP é o cartão-postal, que sai rápido, mas ninguém garante que chegou.",
       "Pode citar um exemplo de uso de cada um?",
       "TCP: navegação em sites, e-mail e transferência de arquivos. UDP: chamadas de voz e vídeo, jogos online e consultas de DNS, onde perder um pedaço é menos grave do que atrasar.",
       "Dizer que o UDP é pior. Ele não é pior, é diferente: abre mão da confirmação para ganhar velocidade, o que é ótimo para voz, vídeo e jogos.",
       "o TCP confirma a entrega|confirma|confirmação|garante a entrega|aviso de recebimento",
       "o TCP mantém a ordem e reenvia o que se perdeu|ordem|reenvia|reenvio|retransmite",
       "o UDP é mais rápido, sem confirmação|mais rápido|rápido|sem confirmar|sem confirmação|não confirma",
       "o UDP serve para voz, vídeo e jogos|vídeo|voz|chamada|jogo|streaming"),
    _c("ip_publico_privado", "IP público x privado", "Redes",
       "O IP público é o endereço que identifica a sua rede na internet, único no mundo e dado pelo provedor. O IP privado vale só dentro de casa ou da empresa, e o mesmo número pode se repetir em redes diferentes. É como o endereço da rua e o número do apartamento.",
       "O público é o endereço do prédio na rua; o privado é o número do apartamento, que só faz sentido dentro do prédio.",
       "Como o seu computador de casa, com endereço privado, consegue abrir um site?",
       "O roteador usa o NAT: troca o endereço privado pelo público da casa na saída e, na volta, entrega a resposta ao aparelho certo.",
       "Achar que o endereço privado é só do seu computador no mundo todo. Ele se repete em milhões de casas; quem identifica a rede na internet é o endereço público.",
       "o público identifica a rede na internet|identifica a rede|único no mundo|na internet|visível de fora",
       "é dado pelo provedor|provedor|operadora",
       "o privado vale só dentro da rede local|dentro de casa|dentro da empresa|rede local|só dentro|rede interna",
       "o número privado pode se repetir em outras redes|repetir|se repete|repetem|mesmo número|reutiliz"),
    _c("mascara", "Máscara de sub-rede", "Redes",
       "A máscara de sub-rede é um número que mostra, num endereço IP (o número do aparelho na rede), qual parte é da rede e qual é do aparelho. Por exemplo, em 255.255.255.0, os três primeiros blocos são a rede e o último, o aparelho. Assim ele sabe se o destino está na mesma rede.",
       "É como o CEP: uma parte diz o bairro (a rede) e a outra, a casa (o aparelho).",
       "O que significa /24 em 192.168.0.0/24?",
       "Que os 24 primeiros bits são da rede: é a máscara 255.255.255.0. Sobram 8 bits para os aparelhos, ou seja, 254 endereços úteis.",
       "Achar que a máscara é o endereço de um aparelho. Ela não identifica ninguém: só marca onde termina a rede e começa o aparelho.",
       "mostra qual parte do endereço é da rede e qual é do aparelho|parte da rede|parte do aparelho|parte do host|rede e aparelho|separa a rede",
       "por exemplo, 255.255.255.0 ou /24|255|barra 24|24 bits",
       "serve para saber se o destino está na mesma rede|mesma rede|outra rede|precisa do roteador|precisa do gateway|fora da rede"),
    _c("latencia", "Latência x largura de banda", "Redes",
       "Largura de banda é quanto dado a conexão carrega por segundo, como a largura de uma estrada. Latência é o tempo que um dado leva para ir e voltar. Você pode ter muita banda e latência alta: baixar um arquivo é rápido, mas a chamada de vídeo atrasa.",
       "A banda é a largura da estrada, quantos carros passam ao mesmo tempo; a latência é o tempo que um carro leva de uma cidade à outra.",
       "Qual dos dois pesa mais numa chamada de vídeo e qual pesa mais para baixar um arquivo grande?",
       "Na chamada de vídeo, a latência (e a estabilidade da conexão). No arquivo grande, a largura de banda.",
       "Achar que contratar mais megas resolve qualquer lentidão. Se o problema é atraso (latência), mais banda não ajuda.",
       "a banda é quanto dado passa por segundo|por segundo|quanto dado|quantidade de dados|capacidade|mbps",
       "a latência é o tempo de ida e volta|ida e volta|tempo que um dado leva|atraso|demora|ping",
       "são coisas diferentes: muita banda e latência alta|muita banda|banda alta|coisas diferentes|não é a mesma|uma coisa e outra"),
    _c("http_https", "HTTP x HTTPS", "Redes",
       "O HTTP é o conjunto de regras que o navegador e o site usam para conversar. O HTTPS é o mesmo, mas com criptografia: os dados viajam embaralhados, como numa carta lacrada, e o site prova que é quem diz ser. Por isso é obrigatório em bancos, lojas e logins.",
       "O HTTP é um cartão-postal, que qualquer um pode ler no caminho; o HTTPS é uma carta lacrada.",
       "O cadeado do navegador garante que o site é confiável?",
       "Não. Ele só garante que a conexão é criptografada e que o site tem certificado. Um site de golpe também pode ter cadeado.",
       "Dizer que HTTPS é sinônimo de site seguro. Ele protege o caminho dos dados, mas não diz nada sobre a honestidade de quem está do outro lado.",
       "o HTTP são as regras de conversa entre o navegador e o site|regras|protocolo|navegador e o site|navegador e site|navegador e servidor",
       "o HTTPS é o mesmo, com criptografia|criptograf|embaralh|cifrad|cifra",
       "o site prova quem é, com certificado|prova que|certificado|autentic|identidade|site verdadeiro",
       "é obrigatório onde há dados sensíveis|banco|loja|senha|dados sensíveis|cadeado"),
    # --- Sistemas ---
    _c("raid", "RAID", "Sistemas",
       "O RAID junta vários discos para funcionarem como um só, com mais velocidade, mais segurança ou os dois. No RAID 1, por exemplo, dois discos guardam a mesma cópia: se um quebra, o outro segue funcionando. É como duas cópias da mesma chave. Mas RAID não substitui o backup.",
       "É como ter duas cópias da mesma chave de casa: se perder uma, a outra ainda abre a porta.",
       "Qual a diferença entre RAID 0, 1 e 5?",
       "O RAID 0 divide os dados entre os discos: mais velocidade, mas se um falha, perde tudo. O RAID 1 espelha: a cópia fica igual em dois discos. O RAID 5 usa paridade e aguenta a falha de um disco.",
       "Achar que o RAID é backup. Se um arquivo for apagado ou pego por um vírus, ele some dos dois discos ao mesmo tempo.",
       "junta vários discos para funcionarem como um só|junta|une|combina|agrupa|vários discos",
       "ganha velocidade, segurança ou os dois|velocidade|desempenho|segurança|redundância|tolerância a falhas",
       "RAID 1: dois discos com a mesma cópia|raid 1|espelh|mesma cópia|cópia idêntica|duplica",
       "não substitui o backup|não substitui|backup|não é backup"),
    _c("backup321", "Backup 3-2-1", "Sistemas",
       "A regra 3-2-1 diz para ter três cópias dos dados, em dois tipos diferentes de armazenamento, com uma cópia guardada fora do local. É como não deixar todos os ovos na mesma cesta: se o computador quebrar, pegar fogo ou sofrer um ataque, ainda existe uma cópia segura em outro lugar.",
       "É não guardar todos os ovos na mesma cesta: se uma cai, as outras seguram o que importa.",
       "Por que testar a restauração do backup?",
       "Porque um backup que nunca foi restaurado pode estar corrompido ou incompleto, e você só descobriria na hora da emergência. Testar de tempos em tempos mostra que ele funciona.",
       "Fazer as cópias no mesmo disco ou na mesma sala e achar que está protegido. Um incêndio ou um vírus leva tudo junto.",
       "três cópias dos dados|3 cópias|três cópias|três backups",
       "em dois tipos diferentes de armazenamento|2 tipos|dois tipos|duas mídias|mídias diferentes|tipos diferentes",
       "uma cópia fora do local|fora do local|outro lugar|outro local|nuvem|offsite",
       "protege de falha, incêndio ou ataque|incêndio|roubo|ataque|ransomware|desastre"),
    _c("virtualizacao", "Virtualização", "Sistemas",
       "Virtualização é criar, por software, vários computadores de mentira dentro de um computador real, as máquinas virtuais. Cada uma tem o seu próprio sistema e fica isolada das outras. É como dividir uma casa grande em apartamentos. Assim se aproveita melhor o equipamento e se testam sistemas sem risco.",
       "É dividir uma casa grande em apartamentos: cada morador tem a sua porta e a sua cozinha, mas o prédio é um só.",
       "Quais programas de virtualização você conhece?",
       "VirtualBox e VMware Workstation para o computador do dia a dia, Hyper-V no Windows e Proxmox ou VMware ESXi para servidores.",
       "Confundir máquina virtual com contêiner. A máquina virtual leva um sistema operacional inteiro; o contêiner divide o sistema do computador e é bem mais leve.",
       "cria vários computadores virtuais dentro de um real|máquina virtual|máquinas virtuais|vários computadores|vm",
       "cada um tem o seu sistema e fica isolado|isolad|separad|independente|próprio sistema",
       "aproveita melhor o equipamento|aproveita|equipamento|hardware|economiza|menos servidores",
       "dá para testar sem risco|testar|testam|teste|sem risco|laboratório"),
    _c("active_directory", "Active Directory", "Sistemas",
       "O Active Directory é o serviço da Microsoft que guarda, num lugar central, os usuários, os computadores e as permissões de uma empresa. Com ele, uma pessoa entra com a mesma senha em qualquer computador da rede, e o administrador controla tudo de um ponto só. É como o cadastro de uma portaria.",
       "É o cadastro da portaria de um prédio: sabe quem é morador, em qual andar e a quais áreas pode entrar.",
       "O que é um domínio e o que é um controlador de domínio?",
       "O domínio é o grupo de usuários e computadores gerenciado em conjunto. O controlador de domínio é o servidor que guarda o Active Directory e confere o login de todos.",
       "Achar que o Active Directory é só uma lista de senhas. Ele também organiza computadores, grupos e permissões, e aplica regras a todos de uma vez.",
       "guarda num lugar central usuários e computadores|lugar central|central|diretório|cadastro|usuários e computadores",
       "a mesma senha vale em qualquer computador da rede|mesma senha|login único|qualquer computador|um só login",
       "o administrador controla tudo de um ponto só|administrador|controla|gerencia|centraliz|ponto só",
       "define as permissões de cada um|permiss|acesso|quem pode|grupos"),
    _c("gpo", "GPO (diretiva de grupo)", "Sistemas",
       "A GPO, ou diretiva de grupo, é um conjunto de regras que o administrador aplica de uma vez a vários usuários e computadores do Active Directory. Por exemplo, ela pode bloquear pen drive, definir o papel de parede ou exigir senha forte. Assim ninguém configura máquina por máquina.",
       "É o regulamento do prédio: o síndico escreve a regra uma vez e ela vale para todos os moradores.",
       "Como forçar uma GPO a valer agora, sem esperar?",
       "No computador do usuário, com o comando gpupdate /force. Para ver o que foi aplicado, serve o comando gpresult.",
       "Achar que a GPO só vale para usuários. Ela também se aplica a computadores: a regra pode ser ligada a uma unidade organizacional, que é um grupo de máquinas ou de usuários.",
       "é um conjunto de regras de configuração|conjunto de regras|regras|configurações|políticas|diretiva",
       "aplicada de uma vez a vários usuários e computadores|de uma vez|vários usuários|vários computadores|todos os computadores|em massa",
       "exemplos: bloquear pen drive, exigir senha forte|pen drive|senha forte|papel de parede|bloquear|bloqueia",
       "evita configurar máquina por máquina|máquina por máquina|um por um|centralizad|economiza tempo"),
    _c("perm_linux", "Permissões de arquivo no Linux", "Sistemas",
       "No Linux, cada arquivo tem permissões de ler, escrever e executar para três grupos: o dono, o grupo e os outros. Por exemplo, rwx libera tudo. O comando chmod muda as permissões, e o chown troca o dono. É como as chaves de uma casa: cada um abre só as portas que pode.",
       "São as chaves de uma casa: o dono abre tudo, a família abre algumas portas e a visita só entra na sala.",
       "O que significa chmod 755?",
       "O dono pode ler, escrever e executar (7). O grupo e os outros só podem ler e executar (5). É comum em programas e pastas.",
       "Resolver qualquer erro de acesso com chmod 777, que libera tudo para todos. É um risco de segurança: dê só a permissão de que a pessoa precisa.",
       "permissões de ler, escrever e executar|ler escrever|leitura|escrita|rwx|executar",
       "para o dono, o grupo e os outros|dono|grupo|outros|usuário, grupo e outros",
       "chmod muda as permissões|chmod|muda permiss|altera permiss",
       "chown troca o dono|chown|troca o dono|muda o dono|mudar o dono"),
    _c("processo_thread", "Processo x thread", "Sistemas",
       "Um processo é um programa em execução, com a sua própria memória, isolada dos outros. Uma thread é uma linha de execução dentro do processo, que divide a memória com as outras threads dele. É como uma cozinha, o processo, com vários cozinheiros, as threads, usando a mesma despensa.",
       "O processo é uma cozinha inteira; as threads são os cozinheiros que trabalham juntos usando a mesma despensa.",
       "Por que usar várias threads pode causar erros?",
       "Porque elas dividem a mesma memória: se duas mudam o mesmo dado ao mesmo tempo, o resultado fica errado. Por isso se usam travas para organizar o acesso.",
       "Achar que mais threads sempre deixam o programa mais rápido. Elas custam memória e coordenação, e em um computador com poucos núcleos podem até atrasar.",
       "o processo é um programa em execução|programa em execução|em execução|rodando",
       "o processo tem memória própria e isolada|memória própria|isolad|separad|própria memória",
       "a thread é uma linha de execução dentro do processo|linha de execução|dentro do processo|parte do processo",
       "as threads dividem a memória do processo|divide a memória|dividem a memória|compartilh|mesma memória|memória compartilhada"),
    _c("ram_disco", "RAM x disco", "Sistemas",
       "A memória RAM é onde o computador guarda, por pouco tempo, o que está usando agora; é muito rápida, mas apaga quando desliga. O disco guarda arquivos e programas para sempre, só que é mais lento. É como a mesa de trabalho, a RAM, e o armário de arquivos, o disco.",
       "A RAM é a mesa de trabalho, rápida mas pequena e limpa todo dia; o disco é o armário, grande e lento, mas guarda tudo.",
       "O computador está lento: é melhor mais memória ou um disco mais rápido?",
       "Depende. Se a memória enche e o computador usa o disco como apoio, mais memória ajuda. Se demora para ligar e abrir programas, trocar o HD por um SSD costuma ajudar mais.",
       "Confundir a memória RAM com o espaço de armazenamento. Os gigas da memória e os teras do disco são coisas diferentes, e uma não substitui a outra.",
       "a RAM guarda o que está em uso agora|usando agora|em uso|uso agora|temporari|momento",
       "é muito rápida, mas apaga ao desligar|apaga|perde|volátil|desliga",
       "o disco guarda arquivos e programas de forma permanente|para sempre|permanente|arquivos e programas|guarda arquivos",
       "o disco é mais lento|mais lento|lento|devagar"),
    _c("ssd_hd", "SSD x HD", "Sistemas",
       "O HD guarda dados em discos que giram, lidos por uma cabeça mecânica; por isso é mais lento, mais barato e sensível a quedas. O SSD guarda em chips, sem peças móveis, e é mais rápido e resistente. Trocar o HD por um SSD é como trocar uma carroça por um carro.",
       "O HD é um toca-discos, com uma agulha lendo um disco que gira; o SSD é um cartão de memória, que lê tudo na hora.",
       "Se você pudesse trocar só uma peça de um computador lento, qual trocaria?",
       "Se ainda usa HD, o SSD, que costuma dar a maior melhora: o sistema liga e abre os programas bem mais rápido. Depois, mais memória, se ela estiver sempre cheia.",
       "Dizer que o SSD dura pouco e por isso não serve. Hoje ele é confiável para o dia a dia; a vantagem do HD é só o preço por espaço.",
       "o HD tem discos que giram e peça mecânica|giram|gira|mecânic|cabeça",
       "o SSD usa chips, sem peças móveis|chips|memória flash|sem peças|sem parte mecânica",
       "o SSD é bem mais rápido|mais rápido|rápido|velocidade",
       "o HD é mais barato e o SSD mais resistente|barato|custo|resistente|queda"),
    _c("logs", "Logs", "Sistemas",
       "Logs são o registro automático do que acontece em um sistema, com data e hora: quem entrou, o que falhou e que erro apareceu. Servem para descobrir a causa de um problema e para investigar acessos suspeitos. É como a caixa-preta de um avião, que guarda o que aconteceu antes da falha.",
       "É a caixa-preta de um avião: anota o que aconteceu para entender, depois, o motivo da falha.",
       "Onde ficam os logs no Windows e no Linux?",
       "No Windows, no Visualizador de Eventos. No Linux, em arquivos na pasta /var/log e, nos sistemas modernos, também pelo comando journalctl.",
       "Ler o log inteiro sem filtro. O certo é filtrar pela hora do problema e pelo nível (erro ou aviso), começando pelo que aconteceu um pouco antes da falha.",
       "é o registro automático do que acontece no sistema|registro|registra|histórico|anota|eventos",
       "com data e hora, quem fez o quê|data e hora|horário|quem entrou|quem fez",
       "ajuda a achar a causa de um problema|causa|descobrir|diagnóstic|erro|falha",
       "serve para segurança e auditoria|suspeit|segurança|auditoria|invasão|investigar"),
    # --- Nuvem e infraestrutura ---
    _c("iaas_paas_saas", "IaaS, PaaS e SaaS", "Nuvem e infraestrutura",
       "São três formas de usar a nuvem. No IaaS, você aluga a infraestrutura, como um servidor virtual, e cuida do resto. No PaaS, aluga uma plataforma pronta para rodar o seu programa. No SaaS, usa o programa pronto, como e-mail ou planilha online. É como morar de aluguel: terreno, casa ou hotel.",
       "É morar de aluguel: no IaaS você aluga o terreno e constrói, no PaaS a casa vem pronta para decorar e no SaaS você só se hospeda no hotel.",
       "Pode dar um exemplo de cada um?",
       "IaaS: uma máquina virtual na AWS ou no Azure. PaaS: Heroku ou o App Service do Azure. SaaS: Gmail, Microsoft 365 ou Google Drive.",
       "Achar que a nuvem é só um lugar para guardar arquivos. Ela também aluga servidores, plataformas e programas prontos, e você paga pelo que usa.",
       "são formas de usar a nuvem|nuvem|cloud|provedor",
       "o IaaS aluga a infraestrutura, o servidor virtual|infraestrutura|servidor virtual|máquina virtual|servidores",
       "o PaaS dá uma plataforma pronta para rodar o seu programa|plataforma|rodar o programa|rodar o código|ambiente pronto",
       "o SaaS é o programa pronto, só usar|programa pronto|software pronto|aplicativo pronto|só usar|e-mail"),
    _c("container_docker", "Contêiner e Docker", "Nuvem e infraestrutura",
       "O contêiner é um pacote que leva um programa com tudo de que ele precisa para rodar, e o Docker é a ferramenta mais usada para criá-lo. Ele roda igual em qualquer computador, usa o sistema da máquina e por isso é mais leve que uma máquina virtual. É como uma marmita pronta.",
       "É uma marmita pronta: a comida e os talheres vêm juntos, e dá para comer em qualquer lugar.",
       "Qual a diferença entre imagem e contêiner?",
       "A imagem é o modelo pronto, só para leitura. O contêiner é uma cópia dessa imagem em funcionamento. De uma imagem saem vários contêineres.",
       "Dizer que contêiner é uma máquina virtual pequena. Ele não tem sistema operacional próprio: divide o do computador, por isso é mais leve, porém menos isolado.",
       "é um pacote com o programa e tudo de que ele precisa|pacote|empacota|tudo de que precisa|tudo que precisa|dependências",
       "roda igual em qualquer computador|igual em qualquer|qualquer computador|em qualquer lugar|funciona igual|portável",
       "é mais leve que uma máquina virtual|leve|usa o sistema da máquina|compartilha o sistema|divide o sistema|kernel",
       "o Docker é a ferramenta para criar e rodar|docker|ferramenta"),
    _c("load_balancer", "Load balancer", "Nuvem e infraestrutura",
       "O load balancer, ou balanceador de carga, é o equipamento ou serviço que recebe os acessos de um site e os distribui entre vários servidores. Assim nenhum fica sobrecarregado, o site aguenta mais gente e, se um servidor cair, os outros continuam atendendo. É como o fiscal da fila dos caixas.",
       "É o fiscal da fila dos caixas de um mercado: manda cada cliente para o caixa que estiver mais livre.",
       "Como ele decide para qual servidor mandar cada acesso?",
       "O rodízio (round robin) manda um para cada servidor, em sequência. O de menos conexões manda para o servidor que está menos ocupado naquele momento.",
       "Achar que o balanceador resolve tudo sozinho. Se ele for um só e cair, o site cai junto; por isso também se usa mais de um.",
       "recebe os acessos e distribui entre vários servidores|distribui|reparte|divide|encaminha|vários servidores",
       "evita sobrecarregar um servidor|sobrecarreg|nenhum fica|equilibr",
       "se um servidor cair, os outros atendem|cair|caia|falha|continuam|continua funcionando",
       "o site aguenta mais acessos|aguenta|mais gente|mais acessos|mais usuários|escala"),
    _c("cache", "Cache", "Nuvem e infraestrutura",
       "Cache é uma cópia guardada num lugar mais rápido ou mais perto, para não buscar de novo, na origem, o que é muito usado. Deixa tudo mais veloz e alivia o servidor. É como deixar o celular sobre a mesa, em vez de pegá-lo na gaveta. O risco é a cópia ficar desatualizada.",
       "É deixar sobre a mesa o que você usa toda hora, em vez de buscar no armário a cada vez.",
       "Como o cache evita mostrar um dado velho?",
       "Com um prazo de validade, o TTL: passado o prazo, a cópia é descartada e buscada de novo. Também dá para limpar o cache à mão quando o dado muda.",
       "Esquecer que o cache existe. Quando uma mudança não aparece, muitas vezes é o cache mostrando a cópia antiga; limpar o cache é o primeiro teste.",
       "é uma cópia guardada de um dado|cópia|guarda|armazena|guardado|memória temporária",
       "fica num lugar mais rápido ou mais perto|mais rápido|mais perto|mais próximo|perto",
       "evita buscar de novo e deixa tudo mais veloz|evita|veloz|acelera|desempenho|velocidade",
       "o risco é a cópia ficar desatualizada|desatualiz|velha|antiga|expira|invalid"),
    _c("monitoramento", "Monitoramento", "Nuvem e infraestrutura",
       "Monitoramento é acompanhar, o tempo todo e de forma automática, a saúde de servidores, redes e sistemas, como uso de processador, memória, disco e se o serviço responde. Quando algo foge do normal, ele manda um alerta, e a equipe age antes que o usuário perceba. É como o painel de um carro.",
       "É o painel do carro: mostra a temperatura e o combustível e acende uma luz antes de o motor parar.",
       "Que ferramenta de monitoramento você conhece e que alerta seria útil?",
       "Zabbix, Nagios ou Grafana com Prometheus. Um alerta útil é o disco com mais de 90% de uso, porque avisa antes de o serviço parar.",
       "Criar alertas para tudo. Alerta demais vira ruído e a equipe passa a ignorar; alerte só o que exige uma ação.",
       "acompanha a saúde de servidores e redes|saúde|acompanha|vigia|observa|mede",
       "mede processador, memória, disco e se o serviço responde|processador|memória|disco|cpu|responde",
       "manda alerta quando algo foge do normal|alerta|aviso|notifica|alarme|foge do normal",
       "age antes de o usuário perceber|antes que o usuário|antes do usuário|preventiv|proativ|antecip"),
    _c("alta_disponibilidade", "Alta disponibilidade", "Nuvem e infraestrutura",
       "Alta disponibilidade é projetar um sistema para continuar funcionando mesmo quando uma peça falha. Para isso, usa-se redundância: mais de um servidor, disco e conexão fazendo o mesmo trabalho, de modo que o reserva assume sozinho. É como um avião com dois motores: se um para, o outro leva você ao destino.",
       "É um avião com dois motores: se um para, o outro continua levando todos ao destino.",
       "O que significa um serviço ter 99,9% de disponibilidade?",
       "Que ele fica fora do ar, no máximo, uns 43 minutos por mês, ou cerca de 9 horas por ano. Cada 9 a mais reduz muito esse tempo e custa mais caro.",
       "Achar que um servidor muito bom basta. Qualquer peça pode falhar; sem uma segunda peça pronta para entrar, o sistema para.",
       "continua funcionando mesmo quando uma peça falha|continua funcionando|mesmo quando|mesmo se|mesmo com falha|sem parar",
       "usa redundância: mais de uma peça fazendo o mesmo trabalho|redundân|duplic|mais de um|reserva|peça extra",
       "o reserva assume sozinho|assume|automátic|failover|entra no lugar|sozinho"),
    # --- Segurança ---
    _c("firewall", "Firewall", "Segurança",
       "O firewall é um filtro que fica entre a rede e a internet e decide o que pode passar, seguindo regras como quem pode entrar, por qual porta e para onde. Bloqueia o que não foi autorizado e registra tentativas suspeitas. É como o porteiro de um prédio, que confere quem entra.",
       "É o porteiro do prédio: confere quem chega e só deixa entrar quem tem autorização.",
       "Qual a diferença entre um firewall de rede e um antivírus?",
       "O firewall controla o tráfego da rede: quem entra e sai, e por qual porta. O antivírus olha os arquivos e programas dentro do computador e procura códigos maliciosos.",
       "Achar que o firewall protege de tudo. Ele não impede o usuário de cair num golpe ou de abrir um anexo infectado, que já entrou por uma porta liberada.",
       "é um filtro entre a rede e a internet|filtro|entre a rede|fica entre|barreira|separa",
       "decide o que passa, por regras|regras|decide|permite|autoriza|libera",
       "bloqueia o que não é autorizado|bloqueia|barra|impede|não autorizado|nega",
       "registra tentativas suspeitas|registra|log|suspeit|alerta"),
    _c("mfa", "MFA (dois fatores)", "Segurança",
       "A MFA, ou autenticação em mais de um fator, pede duas provas de que é você: algo que você sabe, como a senha, e algo que você tem, como o celular. Assim, se a senha vazar, o invasor ainda não entra. É como um cofre que pede chave e senha.",
       "É um cofre que só abre com a chave e a senha juntas: perder uma delas não basta para o ladrão.",
       "Qual é mais seguro: código por SMS ou aplicativo autenticador?",
       "O aplicativo autenticador, ou uma chave física: o SMS pode ser desviado com a troca fraudulenta do chip. Qualquer segundo fator, porém, é bem melhor que só a senha.",
       "Achar que MFA é pedir duas senhas. Os dois fatores precisam ser de tipos diferentes: algo que você sabe, algo que você tem ou algo que você é.",
       "pede duas provas de que é você|duas provas|dois fatores|mais de um fator|duas etapas|dupla verificação",
       "algo que você sabe e algo que você tem|algo que você sabe|algo que você tem|senha e celular|senha e código|código no celular",
       "se a senha vazar, o invasor não entra|vazar|vazou|roubada|mesmo com a senha|só a senha"),
    _c("phishing", "Phishing", "Segurança",
       "Phishing é um golpe em que o criminoso finge ser uma empresa ou pessoa de confiança, por e-mail, mensagem ou site falso, para roubar senhas, dados ou dinheiro. Ele cria urgência para você clicar sem pensar. É como um pescador que joga uma isca. A defesa é desconfiar de links e pedidos urgentes.",
       "É um pescador jogando uma isca: o e-mail parece um presente, mas quem morde entrega a senha.",
       "Chegou um e-mail do banco pedindo para confirmar a senha. O que fazer?",
       "Não clicar nem responder. Conferir o remetente e o endereço do link e abrir o site do banco digitando o endereço. Avisar o setor de TI e apagar a mensagem.",
       "Achar que só cai em phishing quem é distraído. Os golpes de hoje usam o nome do chefe e dados reais, e enganam qualquer pessoa com pressa.",
       "golpe em que finge ser alguém de confiança|finge|falso|se passa por|disfarç|engana",
       "para roubar senhas, dados ou dinheiro|roubar|rouba|senhas|dinheiro",
       "cria urgência para você clicar sem pensar|urgência|pressa|pressão|sem pensar",
       "a defesa é desconfiar de links e pedidos urgentes|desconfiar|desconfie|conferir|não clicar|remetente"),
    _c("criptografia", "Criptografia", "Segurança",
       "Criptografia é transformar uma informação em um código embaralhado, que só quem tem a chave certa consegue ler de volta. Protege os dados guardados e os dados que viajam pela rede, mesmo que alguém os intercepte. É como uma carta trancada em um cofre, que só abre com a chave certa.",
       "É trancar a carta num cofre: quem pegar o cofre no caminho não consegue ler sem a chave.",
       "Qual a diferença entre criptografia simétrica e assimétrica?",
       "Na simétrica, a mesma chave tranca e destranca: é rápida, mas é preciso combinar a chave. Na assimétrica há duas chaves: a pública tranca e a privada destranca.",
       "Confundir criptografia com hash. A criptografia tem volta: com a chave, o dado original reaparece. O hash não tem volta.",
       "transforma a informação em código embaralhado|embaralh|código|cifra|transforma|codifica",
       "só abre com a chave certa|chave certa|chave",
       "protege dados guardados e dados que viajam pela rede|viajam|em trânsito|guardados|armazenados|intercept"),
    _c("hash", "Hash", "Segurança",
       "Hash é uma conta que transforma qualquer dado em um código curto e de tamanho fixo, como uma impressão digital. O mesmo dado dá sempre o mesmo código, e não dá para voltar do código ao dado. Serve para guardar senhas e conferir se um arquivo foi alterado.",
       "É a impressão digital de um dado: dá para reconhecer o dono pela marca, mas não dá para reconstruir a pessoa a partir dela.",
       "Por que se guarda o hash da senha em vez da própria senha?",
       "Se o banco de dados vazar, quem o roubar vê só os códigos, e não as senhas. No login, o sistema calcula o hash do que você digitou e compara com o guardado.",
       "Dizer que o hash é uma criptografia. A criptografia tem volta, com a chave; o hash foi feito para não ter volta.",
       "transforma qualquer dado em código curto de tamanho fixo|tamanho fixo|código curto|resumo|impressão digital|transforma",
       "o mesmo dado dá sempre o mesmo código|mesmo dado|sempre o mesmo|mesmo código|mesmo resultado",
       "não dá para voltar ao dado|não dá para voltar|não tem volta|irreversível|mão única|não se desfaz",
       "serve para guardar senhas e conferir arquivos|senhas|integridade|arquivo foi alterado|conferir|verificar"),
    _c("privilegio_minimo", "Privilégio mínimo", "Segurança",
       "Privilégio mínimo é a regra de dar a cada pessoa, programa ou conta só o acesso de que precisa para fazer o seu trabalho, e nada além. Assim, se uma conta for roubada ou der erro, o estrago fica pequeno. É como dar à faxineira só a chave da sala dela.",
       "É dar à faxineira só a chave da sala dela, e não a chave mestra do prédio.",
       "Como aplicar isso no dia a dia de TI?",
       "Dar a cada pessoa uma conta comum e deixar a conta de administrador só para as tarefas que precisam dela, rever o acesso de quem mudou de função e tirar o de quem saiu da empresa.",
       "Dar acesso de administrador para todos para facilitar. Um clique errado numa conta com poder total pode derrubar a empresa inteira.",
       "dar só o acesso de que a pessoa precisa|só o acesso|apenas o acesso|somente o acesso|o necessário|só o que precisa",
       "nada além do necessário para o trabalho|nada além|além do necessário|para fazer o trabalho|trabalho dela|função",
       "reduz o estrago se a conta for roubada|estrago|dano|roubada|invadida|limita"),
    # --- Atendimento e dados ---
    _c("sla", "SLA", "Atendimento e dados",
       "O SLA é o acordo que diz, por escrito, o serviço que será entregue e o prazo para atender e resolver cada tipo de chamado. Por exemplo, um problema crítico pode ter uma hora para o primeiro atendimento. Serve para o cliente saber o que esperar e para a equipe saber o que cumprir.",
       "É o prazo de entrega combinado com uma loja: você sabe quando esperar e pode cobrar se atrasar.",
       "O que acontece quando o prazo do SLA está para estourar?",
       "O chamado sobe de prioridade ou é escalado a um nível mais experiente, e o gestor é avisado. Em contratos com cliente, o descumprimento pode gerar multa ou desconto.",
       "Achar que o SLA é só o tempo para resolver. Também há o tempo do primeiro atendimento, e o relógio costuma parar enquanto se espera a resposta do usuário.",
       "é um acordo por escrito sobre o serviço e os prazos|acordo|contrato|combinado|por escrito|nível de serviço",
       "define o prazo para atender e resolver|prazo|tempo de resposta|tempo de solução|atender e resolver|atendimento",
       "os prazos mudam conforme a prioridade|prioridade|crítico|urgente|gravidade|impacto",
       "serve para o cliente saber o que esperar|esperar|expectativa|cobrar|cumprir|medir"),
    _c("incidente_problema_requisicao", "Incidente x problema x requisição", "Atendimento e dados",
       "Incidente é uma falha que interrompe um serviço agora, como a impressora parada, e a meta é restabelecer rápido. Problema é a causa por trás de vários incidentes, que se investiga para eliminar. Requisição é um pedido comum, sem falha, como criar um acesso ou instalar um programa.",
       "Incidente é apagar o incêndio, problema é descobrir por que a fiação pega fogo, e requisição é pedir uma tomada nova.",
       "Se a mesma impressora trava toda semana, o que você abre?",
       "Cada travamento é um incidente, resolvido na hora. Como se repete, abre-se também um problema para achar e corrigir a causa, como um driver errado ou uma peça com defeito.",
       "Tratar tudo como incidente. Pedir uma senha nova ou um programa não é falha: é requisição, e tem fluxo e prazo próprios.",
       "incidente é a falha que interrompe o serviço agora|interrompe|falha|parou|fora do ar|restabelec",
       "problema é a causa de vários incidentes|causa|raiz|vários incidentes|se repete|recorrente",
       "requisição é um pedido comum, sem falha|pedido|solicitação|sem falha|rotina|instalar"),
    _c("itil", "ITIL em uma frase", "Atendimento e dados",
       "O ITIL é um conjunto de boas práticas para a área de TI cuidar dos serviços como um negócio, com foco no valor que entregam ao cliente. Ele organiza processos como incidentes, problemas e mudanças. É como o livro de receitas de uma cozinha profissional: o jeito testado de fazer cada prato.",
       "É o livro de receitas de uma cozinha profissional: ninguém inventa o prato toda vez, todos seguem o jeito testado.",
       "Quais são três processos do ITIL?",
       "Gerenciamento de incidentes, de problemas e de mudanças. Também há o de requisições, o de nível de serviço e o de ativos e configuração.",
       "Achar que o ITIL é uma norma obrigatória ou um programa. É um conjunto de boas práticas: cada empresa adota a parte que faz sentido.",
       "é um conjunto de boas práticas|práticas|guia|referência|biblioteca|framework",
       "serve para gerenciar os serviços de TI|serviços|gestão|gerenciar|gerenciamento|cuidar",
       "o foco é o valor para o cliente|valor|cliente|negócio|usuário",
       "organiza processos como incidente, problema e mudança|incidente|problema|mudança|processos"),
    _c("api_rest", "API REST", "Atendimento e dados",
       "Uma API é um canal que deixa um programa pedir dados ou ações a outro. Na API REST, isso acontece pela web: o programa envia um pedido a um endereço e recebe a resposta num formato de texto chamado JSON. É como o garçom, que leva o pedido à cozinha.",
       "É o garçom do restaurante: leva o seu pedido à cozinha e traz o prato, sem você precisar entrar lá.",
       "Para que servem os métodos GET, POST, PUT e DELETE?",
       "O GET busca dados, o POST cria algo novo, o PUT atualiza e o DELETE apaga. É o jeito de dizer à API qual ação você quer fazer naquele endereço.",
       "Achar que a API é um programa ou um site. Ela é só o combinado de como pedir e receber; o programa que atende o pedido fica por trás dela.",
       "a API é um canal para um programa pedir dados a outro|canal|programa|pedir dados|conversa|comunica",
       "o REST funciona pela web, com um pedido a um endereço|web|endereço|url|pedido|http",
       "a resposta vem em JSON|json|formato de texto|formato"),
    _c("git", "Git: commit, branch e merge", "Atendimento e dados",
       "O Git é um sistema que guarda o histórico de um projeto. O commit é uma foto do código, com uma mensagem. A branch é uma linha paralela de trabalho, sem afetar a principal. O merge junta de volta o que foi feito. É como o histórico de versões de um documento.",
       "É o histórico de versões de um documento: dá para voltar a qualquer ponto, e cada colega edita a sua cópia antes de juntar.",
       "O que é um conflito de merge e como resolver?",
       "É quando duas pessoas mudaram o mesmo trecho e o Git não sabe qual vale. Você abre o arquivo, escolhe ou combina as duas versões, remove as marcas e faz um novo commit.",
       "Fazer commit direto na branch principal, com mensagem vaga como ajustes. O melhor é trabalhar numa branch e escrever mensagens que digam o que mudou e por quê.",
       "o Git guarda o histórico do projeto|histórico|versões|versionamento|controle de versão",
       "o commit é uma foto do código com uma mensagem|commit|foto|registro|snapshot",
       "a branch é uma linha paralela, sem afetar a principal|branch|paralela|ramo|sem afetar|separada",
       "o merge junta de volta o que foi feito|merge|junta|une|mescla|integra"),
    _c("ci_cd", "CI/CD", "Atendimento e dados",
       "O CI/CD é um processo automático que, a cada mudança no código, compila, roda os testes e, se tudo passar, publica a nova versão. A integração contínua é a parte que testa e junta o código; a entrega contínua leva ao ar. É como uma linha de montagem com inspeção em cada etapa.",
       "É uma linha de montagem com inspeção: cada peça nova passa por testes antes de seguir para o cliente.",
       "O que acontece se um teste falhar no pipeline?",
       "O pipeline para, a mudança não vai para produção e o autor é avisado para corrigir. É justamente para isso que ele existe: pegar o erro antes do usuário.",
       "Achar que CI/CD é uma ferramenta. É uma prática; ferramentas como GitHub Actions, GitLab CI ou Jenkins só a automatizam.",
       "é um processo automático a cada mudança no código|automátic|a cada mudança|a cada commit|sem fazer à mão",
       "roda os testes|testes|testa|compila|build",
       "se passar, publica a nova versão|publica|entrega|deploy|coloca no ar|implanta",
       "integração contínua e entrega contínua|integração contínua|entrega contínua|implantação contínua|contínu"),
    _c("sql_join", "SQL JOIN", "Atendimento e dados",
       "O JOIN é o comando do SQL que junta linhas de duas tabelas a partir de uma coluna em comum, como o código do cliente que aparece nos pedidos. No INNER JOIN vêm só as linhas que combinam; no LEFT JOIN, todas as da tabela da esquerda.",
       "É como cruzar duas listas pelo número do cliente: de um lado os pedidos, do outro os nomes, e você junta cada pedido ao seu dono.",
       "Qual a diferença entre INNER JOIN e LEFT JOIN, com um exemplo?",
       "Com clientes e pedidos: o INNER JOIN mostra só quem tem pedido. O LEFT JOIN mostra todos os clientes, e quem nunca comprou aparece com o pedido vazio, o NULL.",
       "Esquecer a condição de ligação, o ON. Sem ela, o banco combina cada linha de uma tabela com todas as da outra e devolve uma lista gigante e errada.",
       "junta linhas de duas tabelas|junta|une|combina|relaciona|cruza",
       "usa uma coluna em comum|coluna em comum|campo em comum|mesma coluna|chave",
       "o INNER JOIN traz só as linhas que combinam|inner|só as que combinam|somente as que combinam|correspondência|combinam",
       "o LEFT JOIN traz todas as da tabela da esquerda|left|todas da esquerda|tabela da esquerda|mesmo sem"),
    _c("indice_banco", "Índice de banco de dados", "Atendimento e dados",
       "O índice é uma estrutura do banco de dados que guarda, de forma ordenada, os valores de uma coluna e onde cada linha está, para achar registros sem ler a tabela inteira. Deixa a consulta mais rápida, mas ocupa espaço e atrasa as gravações. É como o índice remissivo de um livro.",
       "É o índice remissivo de um livro: em vez de folhear tudo, você procura a palavra e vai direto à página.",
       "Então por que não criar índice em todas as colunas?",
       "Porque cada índice ocupa espaço e precisa ser atualizado a cada inclusão, alteração ou exclusão, o que atrasa as gravações. O ideal é indexar as colunas mais usadas em filtros e ligações.",
       "Achar que o índice sempre acelera. Em tabelas pequenas ou em colunas com poucos valores diferentes, ele ajuda pouco e só gasta espaço.",
       "é uma estrutura com os valores de uma coluna em ordem|ordenad|ordem|valores de uma coluna|valores da coluna|onde cada linha",
       "evita ler a tabela inteira|tabela inteira|sem ler|não precisa ler|busca direta|achar registros",
       "deixa a consulta mais rápida|consulta mais rápida|consulta rápida|acelera|deixa mais rápid|busca mais rápida",
       "custa espaço e atrasa as gravações|ocupa espaço|gasta espaço|gravaç|escrita|atrasa"),
)
_POR_ID = {c.id: c for c in CONCEITOS}


# --- O banco de conceitos ---
def conceito(id_do_conceito):
    """O conceito com esse id; id que não existe: ValueError (o que vem do celular não é de confiança)."""
    try:
        return _POR_ID[id_do_conceito]
    except (KeyError, TypeError):
        raise ValueError("conceito inexistente") from None


def conceitos(area=None):
    """Os conceitos do banco, na ordem em que foram escritos; com `area`, só os dela (área que não existe: ValueError)."""
    if area is not None and area not in AREAS:
        raise ValueError("área inexistente")
    return tuple(c for c in CONCEITOS if area is None or c.area == area)


def _como_conceito(valor):
    return valor if isinstance(valor, Conceito) else conceito(valor)


# --- Conferir o texto ---
def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def contar_palavras(texto):
    """Pedaços separados por espaço que têm letra ou número (um traço solto não é palavra)."""
    return sum(1 for p in (texto or "").split() if any(c.isalnum() for c in p))


def tempo_estimado(palavras):
    """Segundos de fala para essas palavras, a 2,4 por segundo."""
    return round(palavras / PALAVRAS_POR_SEGUNDO)


def frases(texto):
    """As frases do texto (separadas por . ! ? … ou quebra de linha), sem as vazias. Ponto no meio de um endereço ou número (google.com, 2.5) não separa."""
    return [f.strip() for f in re.split(r"(?<=[.!?…])\s+|\n+", texto or "") if contar_palavras(f)]


def ideias_achadas(conceito_ou_id, texto):
    """Uma resposta (True ou False) para cada ideia-chave do conceito: alguma das formas aparece no texto, sem diferença de acento ou maiúscula."""
    c = _como_conceito(conceito_ou_id)
    normal = _normalizar(texto if isinstance(texto, str) else "")
    return tuple(any(p.search(normal) for p in ideia.padroes) for ideia in c.ideias)


# shortcut: sigla é uma palavra em maiúsculas de 2 a 7 letras (ou IaaS, IPv4); quem escreve tudo em minúsculas (dns, vpn) não é cobrado, e uma palavra gritada
# em maiúsculas (MUITO) conta como sigla. Melhorar se alguém reclamar.
_SIGLA = re.compile(r"(?<![\w/])(?:[A-Z]{2,7}(?:/[A-Z]{2,7})?|[A-Z]aaS|IPv[46])s?(?![\w/])")
DISPENSADAS = frozenset({"TI", "PC", "OK", "TV", "PDF", "RH", "USB", "SMS", "ID"})  # Todo mundo conhece: não precisam de explicação
NAO_SIGLAS = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH", "SELECT", "FROM", "WHERE", "JOIN", "INNER", "LEFT", "RIGHT", "OUTER", "FULL", "ON", "AND", "OR", "NOT",
                        "NULL", "GROUP", "ORDER", "BY", "INSERT", "UPDATE", "INTO", "VALUES", "HAVING", "UNION", "LIKE", "LIMIT", "DISTINCT", "COUNT", "SUM", "AVG",
                        "MIN", "MAX", "AS", "IN", "CREATE", "DROP", "ALTER", "TABLE", "INDEX"})  # Verbos de HTTP e comandos de SQL: palavras do código, não siglas
# Depois da sigla: “DNS é”, “TCP e UDP são”, “DNS, que é”, “VPN, ou seja,”, “DNS: um sistema”, “DNS - o sistema” ou “IP, o número da máquina”
_APOS_A_SIGLA = re.compile(r"\s*(?:(?:,|e|ou|x)\s+(?-i:[A-Z]{2,7}s?|[A-Z]aaS|IPv[46])\b\s*)*(?:(?:,\s*(?:que\s+)?)?(?:é|são|significa|quer\s+dizer|ou\s+seja|isto\s+é|serve\s+(?:para|pra)|vem\s+de|se\s+chama)\b"
                           r"|[:=]\s*\w+\s+\w+|[-–—]\s+\w+\s+\w+|,\s*(?:o|a|os|as|um|uma)\s+\w+\s+\w+)", re.I)
_ANTES_DA_SIGLA = re.compile(r"(?:chamad[oa]s?|chamamos|conhecid[oa]s?|conhecemos)\s+(?:de\s+|como\s+|por\s+)?$", re.I)  # “um sistema chamado de DNS”


def _chave_da_sigla(sigla):
    return sigla[:-1] if sigla.endswith("s") and sigla[:-1].isupper() else sigla  # APIs e API são a mesma sigla


def _explicada(frase, m):
    """A sigla (achada em m) tem explicação na própria frase? Vale: parênteses com 2 palavras ou mais depois dela, ela entre parênteses depois de 2 palavras ou mais,
    um “é”, “são”, “significa”, dois pontos ou uma vírgula com artigo logo depois, ou “chamado de” logo antes.
    shortcut: confere só a forma da frase, não se a explicação está certa; “(o IP)” depois de qualquer coisa vale. Melhorar se alguém reclamar."""
    antes, depois = frase[:m.start()], frase[m.end():]
    dentro = re.match(r"\s*\(([^()]*)\)", depois)
    if dentro and len(dentro.group(1).split()) >= 2:
        return True
    abre = antes.rfind("(")
    if abre > antes.rfind(")") and ")" in depois and len(antes[:abre].split()) >= 2:
        return True
    return bool(_APOS_A_SIGLA.match(depois) or _ANTES_DA_SIGLA.search(antes))


def siglas_do_texto(texto):
    """As siglas do texto, na ordem em que aparecem, sem repetir (plural e singular são a mesma)."""
    achadas = {}
    for m in _SIGLA.finditer(texto or ""):
        sigla = _chave_da_sigla(m.group(0))
        if sigla not in DISPENSADAS and sigla not in NAO_SIGLAS:
            achadas.setdefault(sigla, None)
    return list(achadas)


def siglas_sem_explicacao(texto, ignorar=()):
    """As siglas que aparecem sem explicação na frase em que aparecem pela primeira vez (depois de explicada, a sigla pode ser repetida à vontade).
    `ignorar` são as siglas do próprio conceito: dizer o que elas são é o trabalho da primeira frase."""
    vistas, sem = set(ignorar), []
    for frase in frases(texto):
        for m in _SIGLA.finditer(frase):
            sigla = _chave_da_sigla(m.group(0))
            if sigla in vistas or sigla in DISPENSADAS or sigla in NAO_SIGLAS:
                continue
            vistas.add(sigla)
            if not _explicada(frase, m):
                sem.append(sigla)
    return sem


# O “tipo” de “tipo de arquivo” é o substantivo, não a muleta; o aí e o né perdem o acento na comparação
_MULETAS = re.compile(r"\b(tipo(?!\s+(?:de|do|da|dos|das)\b)|ne|basicamente|meio\s+que|praticamente|sei\s+la|ai)\b")
_COM_ACENTO = {"ne": "né", "sei la": "sei lá", "ai": "aí"}


def muletas(texto):
    """As muletas de fala do texto e quantas vezes cada uma aparece, na ordem em que aparecem: {'tipo': 2, 'né': 1}.
    shortcut: lista fixa de 7 muletas; ampliar se o dono pedir."""
    achadas = Counter(re.sub(r"\s+", " ", m) for m in _MULETAS.findall(_normalizar(texto)))
    return {_COM_ACENTO.get(m, m): n for m, n in achadas.items()}


_ANALOGIA = re.compile(r"\b(?:como|por\s+exemplo|parecid[oa]s?\s+com|imagine|pense\s+em|pense\s+num|igual\s+a|semelhante\s+a|digamos)\b")


def tem_analogia(texto):
    """O texto tem uma comparação ou um exemplo (como, por exemplo, parecido com, imagine...)?
    shortcut: basta a palavra “como” em qualquer lugar; melhorar se alguém reclamar."""
    return bool(_ANALOGIA.search(_normalizar(texto)))


_DEFINE = re.compile(r"\b(?:é|são|significa|quer\s+dizer|serve\s+(?:para|pra)|se\s+chama|chama-se|consiste|funciona\s+como|permite|garante)\b")
_VAGA = re.compile(r"\b(?:é|são)\s+(?:(?:um|uma|uns|umas|o|a|os|as|tipo|meio)\s+){0,2}(?:coisa|coisas|negócio|negócios|treco|trecos|troço|troços|bagulho|lance|trem|isso|aquilo)\b")


def _conf(chave, pontos, mensagem):
    titulo, maximo = _INFO[chave]
    return Conferencia(chave, titulo, "ok" if pontos == maximo else "erro" if pontos == 0 else "aviso", pontos, maximo, mensagem)


def _confere_ideias(c, achadas):
    total, certas = len(achadas), sum(achadas)
    faltam = "; ".join(i.texto for i, apareceu in zip(c.ideias, achadas) if not apareceu)
    if certas == total:
        mensagem = f"Você citou as {total} ideias-chave."
    elif certas:
        mensagem = f"Você citou {certas} de {total} ideias-chave. Faltou dizer: {faltam}."
    else:
        mensagem = f"Nenhuma das {total} ideias-chave apareceu. Uma boa explicação de {c.nome} diz: {faltam}."
    return _conf("ideias", _INFO["ideias"][1] * certas // total, mensagem)


def _confere_tamanho(palavras, segundos):
    quanto = f"{_plural(palavras, 'palavra', 'palavras')}, uns {segundos} s de fala"
    if palavras < AVISO_CURTO:
        return _conf("tamanho", 0, f"Curta demais: {quanto}. Diga o que é, para que serve e dê um exemplo: de {IDEAL_MIN} a {IDEAL_MAX} palavras cabe em uns 20 segundos.")
    if palavras < IDEAL_MIN:
        falta = IDEAL_MIN - palavras
        return _conf("tamanho", 10, f"Um pouco curta: {quanto}. {'Falta' if falta == 1 else 'Faltam'} {_plural(falta, 'palavra', 'palavras')} para chegar a {IDEAL_MIN}: acrescente um exemplo ou o para quê.")
    if palavras <= IDEAL_MAX:
        return _conf("tamanho", 20, f"No tamanho certo: {quanto} (a meta é de {IDEAL_MIN} a {IDEAL_MAX} palavras, uns 20 s).")
    sobra = palavras - IDEAL_MAX
    if palavras <= AVISO_LONGO:
        return _conf("tamanho", 10, f"Um pouco longa: {quanto}. Corte {_plural(sobra, 'palavra', 'palavras')} para chegar a {IDEAL_MAX}: tire o detalhe menos importante.")
    return _conf("tamanho", 0, f"Longa demais: {quanto}. Passa de 30 s e quem ouve perde o fio. Corte {_plural(sobra, 'palavra', 'palavras')} e fique só com o essencial.")


def _confere_abertura(c, texto):
    lista = frases(texto)
    if not lista:
        return _conf("abertura", 0, f"O texto está vazio. Comece dizendo o que {c.nome} é.")
    primeira = lista[0]
    baixa = primeira.lower()
    diz = bool(_DEFINE.search(baixa)) or any(ideias_achadas(c, primeira))
    if contar_palavras(primeira) < 4:
        return _conf("abertura", 0, f"A primeira frase é curta demais para dizer o que {c.nome} é. Comece com “{c.nome} é ...” e diga o que ele faz.")
    if _VAGA.search(baixa):
        if any(ideias_achadas(c, primeira)):
            return _conf("abertura", PONTOS_DA_ABERTURA_VAGA, "A primeira frase diz o que ele faz, mas usa uma palavra vaga (“coisa”, “negócio”). Troque por o que ele é de verdade: um sistema, um serviço, uma regra, um programa...")
        return _conf("abertura", 0, f"A primeira frase não diz o que {c.nome} é: “é um negócio que” (ou “coisa”) não explica nada. Comece com “{c.nome} é um sistema (ou serviço, ou regra) que ...”.")
    if diz:
        return _conf("abertura", _INFO["abertura"][1], "A primeira frase diz o que é: quem ouve já sabe do que você está falando.")
    return _conf("abertura", 0, f"A primeira frase não diz o que {c.nome} é. Comece com “{c.nome} é ...” e deixe a analogia e o exemplo para depois.")


def _confere_siglas(c, texto):
    sem = siglas_sem_explicacao(texto, siglas_do_texto(c.nome))
    if not sem:
        return _conf("siglas", 10, "Nenhuma sigla ficou sem explicação.")
    dica = " Explique na mesma frase, com “é” ou entre parênteses: quem ouve pode não conhecer a sigla."
    if len(sem) == 1:
        return _conf("siglas", 5, f"A sigla {sem[0]} aparece sem explicação.{dica}")
    return _conf("siglas", 0, f"As siglas {', '.join(sem)} aparecem sem explicação.{dica}")


def _confere_analogia(texto):
    if tem_analogia(texto):
        return _conf("analogia", 10, "Tem uma analogia ou um exemplo: isso ajuda quem ouve a lembrar.")
    return _conf("analogia", 0, "Sem analogia nem exemplo. Acrescente uma comparação do dia a dia (“é como...”, “imagine...”) ou um exemplo (“por exemplo...”).")


def _confere_muletas(texto):
    achadas = muletas(texto)
    total = sum(achadas.values())
    if not total:
        return _conf("muletas", 10, "Nenhuma muleta de fala (tipo, né, basicamente...): falando, o texto fica firme.")
    lista = ", ".join(f"“{nome}” ({n}x)" for nome, n in achadas.items())
    return _conf("muletas", max(0, 10 - 5 * total), f"Achei {_plural(total, 'muleta', 'muletas')} de fala: {lista}. Tire do texto: ditas em voz alta, passam insegurança. No lugar, respire e faça uma pausa.")


def conferir(conceito_ou_id, texto):
    """Confere a explicação do conceito, sem IA: ideias-chave, tamanho e tempo, abertura, siglas, analogia e muletas. A nota (soma dos pontos, 0 a 100) só vem com o
    texto escrito; a conta mostra cada parcela. Conceito que não existe: ValueError. Nada é guardado aqui: quem chama decide se registra a nota."""
    c = _como_conceito(conceito_ou_id)
    texto = texto if isinstance(texto, str) else ""
    palavras = contar_palavras(texto)
    segundos = tempo_estimado(palavras)
    achadas = ideias_achadas(c, texto)
    lista = (_confere_ideias(c, achadas), _confere_tamanho(palavras, segundos), _confere_abertura(c, texto), _confere_siglas(c, texto), _confere_analogia(texto),
             _confere_muletas(texto))
    nota = sum(x.pontos for x in lista) if palavras else None
    if nota is not None:
        conta = "Conta da nota: " + " + ".join(f"{x.titulo} {x.pontos}/{x.maximo}" for x in lista) + f" = {nota} de 100."
    else:
        conta = "Sem nota ainda: o texto está vazio. A nota soma os pontos de cada conferência: " + ", ".join(f"{titulo} (até {maximo})" for _, titulo, maximo in CONFERENCIAS) + "."
    return Conferido(palavras, segundos, f"{_plural(palavras, 'palavra', 'palavras')} · uns {segundos} s de fala", lista, nota, conta,
                     tuple((i.texto, apareceu) for i, apareceu in zip(c.ideias, achadas)))


# --- O que fica no banco: melhor nota, tentativas e data da última ---
def _inteiro(valor, minimo, maximo):
    return isinstance(valor, int) and not isinstance(valor, bool) and minimo <= valor <= maximo


def _ler(valor):
    """O Progresso guardado, ou None se o valor do banco não serve (o que vem do banco também não é de confiança)."""
    try:
        dados = json.loads(valor or "")
    except ValueError:
        return None
    if not isinstance(dados, dict) or not _inteiro(dados.get("melhor"), 0, 100) or not _inteiro(dados.get("tentativas"), 1, 10 ** 6):
        return None
    ultima = dados.get("ultima")
    return Progresso(dados["melhor"], dados["tentativas"], ultima if isinstance(ultima, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", ultima) else "")


def progresso(id_do_conceito):
    """O Progresso do conceito, ou None se ainda não tem tentativa."""
    return _ler(cand_db.meta_obter(PREFIXO + conceito(id_do_conceito).id))


def progressos():
    """{id: Progresso} de todos os conceitos que já têm tentativa, numa leitura só do banco. Valor estragado é ignorado."""
    achados = {}
    for chave, valor in cand_db.meta_com_prefixo(PREFIXO):
        id_do_conceito = chave[len(PREFIXO):]
        p = _ler(valor) if chave.startswith(PREFIXO) and id_do_conceito in _POR_ID else None
        if p:
            achados[id_do_conceito] = p
    return achados


def registrar(id_do_conceito, nota, hoje=None):
    """Soma uma tentativa ao conceito e guarda a melhor nota e a data. Devolve (Progresso novo, melhor nota de antes ou None se era a primeira vez).
    Nota que não é um inteiro de 0 a 100, ou conceito que não existe: ValueError, sem gravar nada."""
    c = conceito(id_do_conceito)
    if not _inteiro(nota, 0, 100):
        raise ValueError("nota inválida")
    antes = progresso(c.id)
    novo = Progresso(max(nota, antes.melhor) if antes else nota, (antes.tentativas if antes else 0) + 1, (hoje or date.today()).isoformat())
    cand_db.meta_salvar(PREFIXO + c.id, json.dumps(novo._asdict()))
    return novo, antes.melhor if antes else None


def marca(p):
    """✔ nota boa (a partir de NOTA_BOA), ⚠ nota baixa, ○ ainda sem tentativa."""
    return "○" if p is None else "✔" if p.melhor >= NOTA_BOA else "⚠"


def texto_do_progresso(p):
    """“melhor nota 85 · 3 tentativas · última em 28/12” ou “ainda não treinado”."""
    if p is None:
        return "ainda não treinado"
    quando = f" · última em {p.ultima[8:10]}/{p.ultima[5:7]}" if p.ultima else ""
    return f"melhor nota {p.melhor} · {_plural(p.tentativas, 'tentativa', 'tentativas')}{quando}"


def resumo_da_lista(conceitos, feitos):
    """Uma linha para o alto da lista: quantos conceitos já foram treinados e quantos têm nota baixa (ou, sem nenhum treino, o convite para começar)."""
    treinados = [c for c in conceitos if c.id in feitos]
    if not treinados:
        return f"Nenhum dos {len(conceitos)} conceitos foi treinado ainda. Comece pelo primeiro da lista."
    fracos = sum(1 for c in treinados if feitos[c.id].melhor < NOTA_BOA)
    return f"{len(treinados)} de {len(conceitos)} treinados · {fracos} para melhorar. A lista começa pelo que mais precisa de treino."


def ordem(area=None, feitos=None):
    """Os conceitos (da área, se dada) na ordem de treinar: primeiro os de nota baixa (do pior para o melhor), depois os que ainda não têm tentativa (na ordem do banco)
    e por último os que já vão bem (do pior para o melhor). `feitos` é o resultado de progressos(); sem ele, lê do banco."""
    feitos = progressos() if feitos is None else feitos

    def chave(par):
        posicao, c = par
        p = feitos.get(c.id)
        return (1, 0, posicao) if p is None else (0 if p.melhor < NOTA_BOA else 2, p.melhor, posicao)
    return [c for _, c in sorted(enumerate(conceitos(area)), key=chave)]


def sortear(area=None, ultimo=None, rng=None):
    """Um conceito ao acaso (da área, se dada), sem repetir o último que saiu, a não ser que ele seja o único."""
    todos = conceitos(area)
    return (rng or random).choice([c for c in todos if c.id != ultimo] or list(todos))
