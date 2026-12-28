"""Laboratórios guiados (homelab), para quem procura vaga de TI e ainda não tem experiência de trabalho para mostrar: 12 roteiros práticos, do mais
fácil ao mais difícil, que você faz no seu computador (em máquinas virtuais) e que viram prova no GitHub e história para a entrevista. Cada um tem
passos para marcar, a prova que vale guardar, o que subir no GitHub e um jeito de contar na entrevista. O app só mostra e copia: nunca baixa, instala
nem executa nada. As marcas e o dia da conclusão ficam no banco do app, só neste computador. Os textos de README e de entrevista usam só o que você
marcou como feito e deixam [preencha] no que só você sabe."""
from collections import namedtuple
from datetime import date

import modules.candidaturas as cand_db

PREFIXO = "laboratorios_ti:"
CONCLUIDO = "concluido"  # Fim da chave do dia da conclusão (laboratorios_ti:<lab>:concluido); os passos são p1, p2...
PREENCHA = "[preencha]"
INICIANTE, INTERMEDIARIO = "iniciante", "intermediário"
AVISO_VM = ("⚠ Faça só na máquina virtual, nunca no computador de trabalho ou da empresa. Use só máquinas e redes que são suas: "
            "nada aqui deve ser testado em sistema de outra pessoa.")
AVISO_PESSOAL = ("⚠ Faça só no seu computador pessoal e na sua conta do GitHub, nunca no computador de trabalho ou da empresa. O que você publica "
                 "fica aberto a todos: nada de telefone, endereço, documentos ou dados de empresa.")
DICA_COLAR = ("Dica para colar comandos: cole um bloco por vez. Se o primeiro comando começa com sudo e vai pedir a senha, rode antes só sudo -v, "
              "digite a senha e depois cole o bloco (senão a linha seguinte é lida como se fosse a senha). Os comandos que fazem perguntas "
              "(passwd, smbpasswd, ssh pedindo senha) rode um de cada vez. Os nomes de menus e as versões mudam: na dúvida, confira o site oficial.")

Passo = namedtuple("Passo", "id titulo detalhe comando acao")  # acao: o que você fez, em 1ª pessoa (entra no README e na entrevista só se o passo estiver marcado)
Laboratorio = namedtuple("Laboratorio", "id titulo curto nivel tempo area aviso objetivo aprender precisa passos provar repositorio commitar "
                                        "ferramentas situacao resultado aprendi")  # curto: o nome que cabe na lista da janela
Estado = namedtuple("Estado", "feitos total concluido data marcados")  # data: AAAA-MM-DD, só quando está concluído


def _lab(id, titulo, curto, nivel, tempo, area, objetivo, aprender, precisa, passos, provar, repositorio, commitar, ferramentas, situacao,
         resultado, aprendi, aviso=AVISO_VM):
    """Monta um laboratório; os passos (título, detalhe, comando, ação) ganham os ids p1, p2... na ordem em que foram escritos."""
    return Laboratorio(id, titulo, curto, nivel, tempo, area, aviso, objetivo, tuple(aprender), tuple(precisa),
                       tuple(Passo(f"p{n}", t, d, c.strip(), a) for n, (t, d, c, a) in enumerate(passos, 1)), tuple(provar), repositorio,
                       tuple(commitar), tuple(ferramentas), situacao, resultado, aprendi)


# Conteúdo escrito à mão para o Ubuntu Server LTS e o VirtualBox. Os comandos são exemplos de aprendizado com dados inventados (192.168.56.x, usuário aluno).
# shortcut: nomes de menu e versões mudam com o tempo e o texto manda conferir o site oficial; revisar o roteiro quando sair uma versão LTS nova
LABORATORIOS = (
    _lab(
        id="vm", curto="Máquina virtual", titulo="Montar uma máquina virtual e tirar um instantâneo", nivel=INICIANTE, tempo="cerca de 1h30", area="Suporte e virtualização",
        objetivo="Criar um servidor Linux de teste dentro do meu computador, com uma máquina virtual, e usar o instantâneo para desfazer um erro.",
        aprender=("O que é uma máquina virtual e por que ela deixa você errar sem risco.",
                  "Instalar o Ubuntu Server, um Linux sem janelas, que é o que a maioria dos servidores usa.",
                  "Tirar um instantâneo (snapshot) e voltar a ele quando algo dá errado."),
        precisa=("Um computador com a virtualização ligada na BIOS/UEFI, uns 4 GB de memória livres e 25 GB de disco livres.",
                 "VirtualBox (gratuito; baixe só do site oficial e confira a licença para uso pessoal).",
                 "A imagem ISO do Ubuntu Server LTS (gratuita, no site oficial do Ubuntu; confira a versão atual)."),
        passos=[
            ("Conferir se a virtualização está ligada",
             "Abra o Gerenciador de Tarefas (Ctrl+Shift+Esc), aba Desempenho, CPU. Em “Virtualização” deve estar “Habilitado”. Se estiver “Desabilitado”, "
             "ela se liga na BIOS/UEFI do computador (procure por Intel VT-x, AMD-V ou SVM Mode). Mexa só nessa opção e, se não tiver segurança, "
             "peça ajuda antes.", "", ""),
            ("Instalar o VirtualBox e baixar o Ubuntu Server",
             "Instale o VirtualBox com as opções padrão e baixe a ISO do Ubuntu Server LTS (arquivo .iso). Se o Windows estiver com Hyper-V ou WSL2 "
             "ligados, o VirtualBox fica mais lento, mas funciona.", "", ""),
            ("Criar a máquina virtual srv-lab",
             "No VirtualBox, clique em Novo. Nome: srv-lab. Escolha a ISO, tipo Linux e versão Ubuntu (64-bit). Se aparecer “Skip Unattended "
             "Installation” (pular instalação desatendida), marque, para fazer a instalação você mesmo. Memória: 2048 MB, 2 processadores, disco "
             "virtual de 20 GB (alocado dinamicamente).", "", "criei uma máquina virtual no VirtualBox"),
            ("Instalar o Ubuntu Server",
             "Ligue a máquina e siga o instalador com as opções padrão: idioma, teclado, rede automática e “usar o disco inteiro” (é o disco virtual "
             "da máquina, não o do seu PC). Nome do servidor: srv-lab. Usuário: aluno, com uma senha de laboratório que você não usa em nenhum outro "
             "lugar. NÃO marque “Install OpenSSH server” (você instala no laboratório 2) e não escolha nenhum pacote extra. Ao terminar, reinicie e, "
             "se pedir para tirar o disco de instalação, aperte Enter.", "", "instalei o Ubuntu Server"),
            ("Entrar e conferir o sistema",
             "Entre com o usuário aluno e rode os comandos abaixo: eles mostram o nome e o sistema da máquina, os endereços de rede, o espaço em "
             "disco e a memória. Guarde a saída para o GitHub. " + DICA_COLAR, r"""
hostnamectl
ip -br a
df -h /
free -h
""", ""),
            ("Atualizar o sistema",
             "A máquina sai para a internet pela rede do seu PC (NAT, que já vem pronta). Rode e espere terminar; a senha do aluno é pedida na "
             "primeira vez.", r"""
sudo apt update
sudo apt upgrade -y
""", "atualizei o sistema com o apt"),
            ("Desligar e tirar o instantâneo",
             "Desligue direito. No VirtualBox, abra os Instantâneos (Snapshots) da máquina e clique em Tirar (Take). Nome: instalacao-limpa. "
             "O instantâneo guarda o estado exato da máquina nesse momento.", "sudo poweroff", "tirei um instantâneo da máquina recém-instalada"),
            ("Fazer uma bagunça de propósito",
             "Ligue a máquina e faça duas mudanças: crie um arquivo e instale um programa. Depois desligue de novo.", r"""
echo "oi" > teste.txt
sudo apt install -y tree
sudo poweroff
""", ""),
            ("Voltar ao instantâneo e conferir",
             "No VirtualBox, nos Instantâneos, escolha instalacao-limpa e clique em Restaurar (Restore); se ele perguntar se quer guardar o estado "
             "atual, diga que não, porque você quer descartar a bagunça. Ligue a máquina e rode os dois comandos: os dois devem dar erro, porque o "
             "arquivo e o programa deixaram de existir. Esse é o poder do instantâneo.", r"""
ls teste.txt
tree --version
""", "voltei ao instantâneo e desfiz as mudanças"),
        ],
        provar=("Print da lista de Instantâneos do VirtualBox mostrando instalacao-limpa.", "A saída de hostnamectl e de ip -br a na srv-lab.",
                "O erro do ls (No such file or directory) e do tree (command not found) depois de restaurar."),
        repositorio="lab-01-maquina-virtual",
        commitar=("README.md com o objetivo, a configuração da máquina (memória, processadores e disco) e o que deu errado.",
                  "conferencia.txt com a saída dos comandos do passo 5.", "A pasta prints/ com os prints, sem dados pessoais.",
                  "Um .gitignore com *.vdi, *.iso e *.vmdk, para nunca enviar disco virtual nem ISO."),
        ferramentas=("VirtualBox [preencha: versão]", "Ubuntu Server [preencha: versão]"),
        situacao="Eu queria aprender a mexer em servidores sem arriscar nenhum computador de verdade, então montei um laboratório com máquinas "
                 "virtuais no meu computador.",
        resultado="Consigo criar um servidor Linux de teste em [preencha: quantos minutos você levou] e voltar ao estado limpo em segundos com o "
                  "instantâneo. [preencha: o que você mostrou funcionando]",
        aprendi="Aprendi que o instantâneo me deixa testar sem medo e que a virtualização precisa estar ligada na BIOS. [preencha: um erro que "
                "apareceu e como você resolveu]"),
    _lab(
        id="ssh", curto="Acesso por SSH", titulo="Servidor Linux com acesso por SSH e chave", nivel=INICIANTE, tempo="cerca de 1h", area="Linux e segurança",
        objetivo="Acessar um servidor Linux de teste por SSH, com chave em vez de senha, e desligar o login por senha.",
        aprender=("Instalar e conferir o servidor SSH (OpenSSH).", "Criar um par de chaves e entender que a chave privada nunca sai do seu computador.",
                  "Desligar o login por senha e testar sem ficar trancado do lado de fora."),
        precisa=("A máquina srv-lab do laboratório 1 (Ubuntu Server) funcionando.",
                 "O cliente SSH do seu computador: o Windows 10 e o 11 já trazem o comando ssh (confira no PowerShell com ssh -V).",
                 "Só ferramentas gratuitas que já vêm com o sistema."),
        passos=[
            ("Tirar um instantâneo de segurança",
             "Antes de mexer no SSH, tire na srv-lab o instantâneo antes-do-ssh (como no laboratório 1). Se algo trancar o acesso, você volta a ele.",
             "", ""),
            ("Instalar o servidor SSH",
             "Na srv-lab, instale o OpenSSH, veja se está rodando (aperte q para sair da tela de status) e se escuta na porta 22.", r"""
sudo apt update
sudo apt install -y openssh-server
systemctl status ssh
ss -tln | grep :22
""", "instalei o servidor SSH numa máquina virtual Linux"),
            ("Abrir a porta para o seu PC",
             "O VirtualBox deixa a máquina atrás do NAT, então crie uma regra: com a srv-lab selecionada, Configurações > Rede > Adaptador 1 > "
             "Avançado > Redirecionamento de Portas. Nova regra: Nome ssh, Protocolo TCP, IP do anfitrião 127.0.0.1, Porta do anfitrião 2222, "
             "IP do convidado vazio, Porta do convidado 22. Com 127.0.0.1, só o seu PC chega nessa porta, ninguém da sua rede.", "", ""),
            ("Entrar pela primeira vez, com senha",
             "No PowerShell do seu computador, rode o comando abaixo. Na primeira vez ele pergunta se você confia no servidor: digite yes. Depois "
             "digite a senha do aluno, rode whoami e hostname (um de cada vez) e saia com exit.", "ssh -p 2222 -l aluno 127.0.0.1",
             "entrei no servidor por SSH, pelo meu computador"),
            ("Criar o par de chaves no seu PC",
             "No PowerShell do seu computador. Aperte Enter para aceitar o local sugerido e crie uma frase-senha curta que você lembre. Saem dois "
             "arquivos na pasta .ssh do seu usuário: id_ed25519 (a chave PRIVADA: nunca sai do seu computador, nunca vai para o GitHub nem para "
             "e-mail) e id_ed25519.pub (a chave pública, que pode ir para o servidor).", 'ssh-keygen -t ed25519 -C "lab-aluno"',
             "gerei um par de chaves ed25519"),
            ("Mostrar a chave pública",
             "Mostre a chave pública e copie a linha inteira (começa com ssh-ed25519; é uma linha só). No Linux ou no Mac o comando é "
             "cat ~/.ssh/id_ed25519.pub.", r"Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub", ""),
            ("Colocar a chave no servidor",
             "Entre no servidor com senha (passo 4) e, lá dentro, rode o bloco abaixo. No nano, cole a linha da chave pública (botão direito do "
             "mouse), salve com Ctrl+O e Enter e saia com Ctrl+X.", r"""
mkdir -p ~/.ssh
chmod 700 ~/.ssh
nano ~/.ssh/authorized_keys
""", "coloquei a chave pública no servidor"),
            ("Fechar as permissões e sair",
             "Ainda dentro do servidor: só o dono pode ler o arquivo de chaves (o SSH recusa a chave se as permissões estiverem abertas demais). "
             "Depois saia.", r"""
chmod 600 ~/.ssh/authorized_keys
exit
""", ""),
            ("Entrar só com a chave",
             "No PowerShell do seu computador, entre de novo (mesmo comando do passo 4). Agora ele não pede a senha do aluno, só a frase-senha da "
             "chave, se você criou uma.", "ssh -p 2222 -l aluno 127.0.0.1", "entrei no servidor só com a chave"),
            ("Desligar o login por senha e testar",
             "No servidor, com a janela do passo 9 ainda aberta (assim você não se tranca), rode o bloco. Depois, em OUTRA janela do PowerShell, "
             "force a senha: ssh -p 2222 -l aluno -o PubkeyAuthentication=no 127.0.0.1 deve responder Permission denied (publickey). E o comando "
             "normal, com a chave, tem que continuar entrando. Se ainda pedir senha, veja o que vale no servidor: sudo sshd -T | grep -i -E "
             "'passwordauthentication|kbdinteractiveauthentication'.", r"""
echo "PasswordAuthentication no" | sudo tee /etc/ssh/sshd_config.d/10-lab.conf
sudo sshd -t
sudo systemctl reload ssh
""", "desliguei o login por senha e testei que ele foi recusado"),
        ],
        provar=("Print do PowerShell entrando só com a chave (sem pedir a senha do aluno), com whoami e hostname.",
                "A saída de systemctl status ssh mostrando active (running).", "A mensagem Permission denied (publickey). quando você força a senha."),
        repositorio="lab-02-ssh-com-chave",
        commitar=("README.md com os passos e o que deu errado.", "10-lab.conf: o arquivo de uma linha que desliga o login por senha.",
                  "evidencias.md com os prints, sem mostrar chaves.",
                  "NUNCA envie id_ed25519 (a chave privada), a pasta .ssh, o known_hosts nem senhas."),
        ferramentas=("OpenSSH [preencha: versão do servidor e do cliente, ssh -V]", "Ubuntu Server [preencha: versão]"),
        situacao="Eu queria entender como se acessa um servidor Linux à distância de forma segura, sem depender de senha.",
        resultado="O servidor passou a aceitar só chave e o login por senha foi recusado com Permission denied (publickey). [preencha: em quanto "
                  "tempo você fez e o que testou]",
        aprendi="Aprendi que a chave privada nunca sai do meu computador e que se testa a mudança numa segunda janela antes de fechar a primeira, "
                "para não ficar trancado. [preencha: um erro que apareceu e como você resolveu]"),
    _lab(
        id="rede", curto="Rede com IP fixo", titulo="Rede de dois computadores com IP fixo", nivel=INICIANTE, tempo="cerca de 1h30", area="Redes",
        objetivo="Montar uma rede de laboratório com duas máquinas virtuais com IP fixo, testar com ping, ler rotas e rastrear o caminho.",
        aprender=("Dar IP fixo a uma placa de rede no Ubuntu Server (netplan).", "Ler os comandos ip, ping e traceroute (tracert no Windows).",
                  "Provocar uma falha de rede de propósito e achar a causa."),
        precisa=("A máquina srv-lab do laboratório 1.", "VirtualBox com uma rede “somente hospedeiro” (host-only): o endereço do seu PC nela costuma "
                 "ser 192.168.56.1.", "Dica: se você fez o laboratório 2, entre pelo SSH (porta 2222 na srv-lab, 2223 na cliente-lab): lá dá para colar "
                 "os blocos; no console da máquina virtual, não."),
        passos=[
            ("Clonar a srv-lab",
             "No VirtualBox, com a srv-lab desligada: botão direito > Clonar. Nome: cliente-lab. Escolha clone completo e gerar novos endereços MAC "
             "para todas as placas de rede.", "", "criei a segunda máquina virtual por clonagem"),
            ("Dar a segunda placa de rede às duas máquinas",
             "Em cada máquina (desligada): Configurações > Rede > Adaptador 2 > Habilitar > Conectado a: Placa de rede exclusiva de hospedeiro "
             "(Host-only). Se a lista estiver vazia, crie uma rede host-only nas ferramentas de rede do VirtualBox (em versões antigas, Arquivo > "
             "Gerenciador de Rede de Hospedeiro) com o endereço 192.168.56.1 e a máscara 255.255.255.0; os menus mudam entre versões. Na "
             "cliente-lab, mude também a regra de SSH do Adaptador 1 (se criou no laboratório 2): porta do anfitrião 2223, para as duas máquinas "
             "não disputarem a 2222.", "", ""),
            ("Ligar as duas e dar nome à cliente-lab",
             "Ligue as duas. Só na cliente-lab (a cópia ainda se chama srv-lab), rode o bloco.", r"""
sudo hostnamectl set-hostname cliente-lab
sudo sed -i 's/srv-lab/cliente-lab/g' /etc/hosts
hostname
""", ""),
            ("Descobrir o nome da segunda placa",
             "A placa nova aparece DOWN e sem endereço; no VirtualBox costuma ser enp0s8. Se o nome da sua for outro, use o seu nas próximas etapas.",
             r"""
ip -br link
ip -br a
""", ""),
            ("IP fixo na srv-lab (192.168.56.10)",
             "Na srv-lab: o arquivo abaixo guarda a configuração da segunda placa (no YAML, só espaços, nunca Tab). Depois do apply, a placa deve "
             "mostrar 192.168.56.10/24.", r"""
sudo tee /etc/netplan/60-lab-rede.yaml > /dev/null <<'EOF'
network:
  version: 2
  ethernets:
    enp0s8:
      dhcp4: false
      addresses:
        - 192.168.56.10/24
EOF
sudo chmod 600 /etc/netplan/60-lab-rede.yaml
sudo netplan apply
ip -br a
""", "dei IP fixo a uma placa de rede com o netplan"),
            ("IP fixo na cliente-lab (192.168.56.20)",
             "Na cliente-lab, o mesmo arquivo, com o endereço .20.", r"""
sudo tee /etc/netplan/60-lab-rede.yaml > /dev/null <<'EOF'
network:
  version: 2
  ethernets:
    enp0s8:
      dhcp4: false
      addresses:
        - 192.168.56.20/24
EOF
sudo chmod 600 /etc/netplan/60-lab-rede.yaml
sudo netplan apply
ip -br a
""", "configurei o segundo computador com outro IP fixo na mesma rede"),
            ("Testar com ping",
             "Na cliente-lab rode o bloco; na srv-lab, o mesmo para 192.168.56.20. Esperado: 4 respostas e 0% de perda. No PowerShell do seu PC, "
             "ping 192.168.56.10 também deve responder. O contrário (as máquinas pingarem o PC) pode falhar porque o Windows bloqueia: não é erro, "
             "e não mexa no firewall do seu PC por isso.", "ping -c 4 192.168.56.10", "testei a comunicação entre as duas máquinas com ping"),
            ("Ler endereços, rotas e vizinhos",
             "Na cliente-lab, leia a saída: ip -br a (endereços), ip route (por onde sai cada destino: a rede 192.168.56.0/24 pela enp0s8 e o "
             "“default” pela rede NAT) e ip neigh (os vizinhos que já responderam, com o MAC). Anote o que cada linha quer dizer.", r"""
ip -br a
ip route
ip neigh
""", "li a tabela de rotas e a tabela de vizinhos (ARP)"),
            ("Rastrear o caminho",
             "Na cliente-lab, instale o traceroute e rastreie a outra máquina (1 salto) e a internet (na rede NAT do VirtualBox é comum aparecerem "
             "poucos saltos e asteriscos). No PowerShell do seu PC: tracert -d 192.168.56.10 e ipconfig.", r"""
sudo apt install -y traceroute
traceroute -n 192.168.56.10
traceroute -n -m 8 8.8.8.8
""", "rastreei o caminho dos pacotes com traceroute e tracert"),
            ("Quebrar e consertar de propósito",
             "Na cliente-lab o bloco muda o IP para outra sub-rede (192.168.57.20), mostra o ping falhando, volta ao IP certo e mostra o ping "
             "funcionando. O -I enp0s8 obriga o ping a sair pela placa do laboratório: sem ele, o ping ainda poderia sair pela rede NAT do "
             "VirtualBox e esconder o problema. Esperado no erro: Network is unreachable ou 100% de perda. Anote sintoma, causa e solução: é o "
             "texto que mais rende na entrevista.", r"""
sudo sed -i 's#192.168.56.20/24#192.168.57.20/24#' /etc/netplan/60-lab-rede.yaml
sudo netplan apply
ping -c 3 -W 2 -I enp0s8 192.168.56.10
sudo sed -i 's#192.168.57.20/24#192.168.56.20/24#' /etc/netplan/60-lab-rede.yaml
sudo netplan apply
sleep 3
ping -c 3 -I enp0s8 192.168.56.10
""", "provoquei um erro de rede de propósito e consertei"),
        ],
        provar=("ip -br a das duas máquinas mostrando 192.168.56.10/24 e 192.168.56.20/24.", "O ping com 4 respostas e 0% de perda.",
                "O traceroute (1 salto) e o ping falhando no erro de propósito (Network is unreachable ou 100% de perda), seguido do ping funcionando."),
        repositorio="lab-03-rede-ip-fixo",
        commitar=("README.md com um desenho da rede (pode ser em texto) e uma tabela com máquina, placa e endereço.",
                  "srv-lab.yaml e cliente-lab.yaml: os arquivos do netplan (não têm senha).", "evidencias.txt com as saídas dos comandos.",
                  "O registro curto do erro de propósito: sintoma, causa e solução."),
        ferramentas=("VirtualBox [preencha: versão]", "Ubuntu Server [preencha: versão]", "netplan e iproute2 (comando ip)"),
        situacao="Eu queria entender como duas máquinas se falam numa rede, então montei duas máquinas virtuais com IP fixo e testei a comunicação "
                 "entre elas.",
        resultado="As duas máquinas se comunicaram (ping com [preencha: perda de pacotes e tempo médio]) e eu consegui provocar e consertar uma "
                  "falha de rede. [preencha: o que você aprendeu lendo as rotas]",
        aprendi="Aprendi a ler ip addr, ip route e ip neigh e que um IP em outra sub-rede quebra a comunicação mesmo com o cabo certo. [preencha: "
                "um erro que apareceu e como você resolveu]"),
    _lab(
        id="wireshark", curto="Wireshark", titulo="Wireshark: capturar e ler um ping, um DNS e uma página HTTP", nivel=INICIANTE, tempo="cerca de 1h", area="Redes",
        objetivo="Capturar e ler no Wireshark um ping (ICMP), uma consulta de DNS e uma página HTTP, só na minha própria rede e nas minhas máquinas.",
        aprender=("Escolher a interface certa e usar filtros (icmp, dns, http).", "Ler um pacote: quem fala com quem, em qual porta e com qual protocolo.",
                  "Ver o aperto de mão do TCP e por que o HTTP sem proteção deixa o conteúdo à vista."),
        precisa=("A srv-lab com IP 192.168.56.10 e a rede host-only do laboratório 3.",
                 "Wireshark (gratuito; baixe do site oficial). O instalador traz o Npcap, que captura os pacotes: confira a licença para uso pessoal.",
                 "PowerShell do Windows (já vem pronto) e o comando curl.exe (vem no Windows 10 e 11)."),
        passos=[
            ("Instalar o Wireshark",
             "Baixe do site oficial e instale com as opções padrão (aceite o Npcap). Capture só o tráfego do seu próprio computador e das suas "
             "máquinas virtuais: nunca a rede de outras pessoas.", "", ""),
            ("Achar a placa do laboratório",
             "No PowerShell, rode ipconfig e procure o adaptador que tem o endereço 192.168.56.1 (é a placa host-only do VirtualBox). No Wireshark, é "
             "essa a interface que você escolhe para o ping e para a página.", "ipconfig", ""),
            ("Ligar a srv-lab e conferir o ping",
             "Ligue a srv-lab (laboratório 3) e rode o comando no PowerShell. Se não responder, volte ao laboratório 3 antes de continuar.",
             "ping -n 2 192.168.56.10", ""),
            ("Capturar e ler o ping",
             "No Wireshark, dê dois cliques na interface do laboratório para começar. Rode o ping abaixo, pare a captura (quadrado vermelho) e "
             "digite icmp no filtro de cima. Clique num pacote e abra “Internet Control Message Protocol”: tipo 8 é o pedido (Echo request) e "
             "tipo 0 é a resposta (Echo reply). Anote os IPs, o TTL e o tempo. Se aparecer um ARP antes (“quem tem 192.168.56.10?”), use o filtro "
             "arp or icmp.", "ping -n 4 192.168.56.10", "capturei e li um ping no Wireshark"),
            ("Capturar e ler o DNS",
             "Troque para a interface que o seu PC usa para a internet (a que mostra o gráfico de atividade), comece a captura, feche navegador e "
             "programas que usam a internet e rode o comando. Pare e filtre por dns: você vê a pergunta (Standard query, tipo A) e a resposta, com "
             "o IP. O nslookup faz também uma pergunta PTR, só para mostrar o nome do servidor de DNS. Esta captura mostra a sua rede de verdade: "
             "não publique.", "nslookup example.com", "capturei e li uma consulta de DNS"),
            ("Subir uma página web na srv-lab",
             "Na srv-lab, rode o bloco: ele cria uma página de uma linha e a serve na porta 8080 só para a rede do laboratório. Deixe rodando; para "
             "parar, Ctrl+C.", r"""
mkdir -p ~/site-lab
echo "Ola do laboratorio" > ~/site-lab/index.html
cd ~/site-lab
python3 -m http.server 8080 --bind 192.168.56.10
""", ""),
            ("Capturar e ler a página HTTP",
             "Volte para a interface do laboratório e comece a captura. No PowerShell, rode o comando; pare a captura e filtre por http: você vê o "
             "GET e a resposta 200 OK. Clique com o botão direito num pacote > Seguir > Fluxo TCP: o texto passa aberto, sem proteção. É por isso "
             "que se usa HTTPS.", "curl.exe http://192.168.56.10:8080/", "capturei uma página HTTP e li o conteúdo que passa sem proteção"),
            ("Ler o aperto de mão do TCP",
             "Com a captura da página aberta, filtre por tcp.port == 8080. Os três primeiros pacotes são SYN, SYN/ACK e ACK (o aperto de mão) e, no "
             "fim, FIN/ACK. Escreva com as suas palavras o que cada um faz.", "", "identifiquei o aperto de mão de três vias do TCP"),
            ("Guardar as provas com cuidado",
             "Pare o servidor da srv-lab (Ctrl+C). Salve só as capturas da rede do laboratório (Arquivo > Exportar pacotes especificados) e tire os "
             "prints com o filtro à mostra. Não guarde nem publique a captura do DNS da sua rede de verdade.", "", ""),
        ],
        provar=("Print do filtro icmp com 4 pedidos e 4 respostas.", "Print do filtro dns com a pergunta e a resposta (cubra o que for dado da sua rede).",
                "Print do fluxo TCP mostrando o GET e a resposta 200 OK."),
        repositorio="lab-04-wireshark-ping-dns-http",
        commitar=("README.md explicando o que cada captura mostra.", "ping-lab.pcapng e http-lab.pcapng: só as capturas da rede do laboratório (192.168.56.x).",
                  "A pasta prints/ com os prints. NUNCA envie a captura do DNS da sua rede real nem prints com dados pessoais.",
                  "leitura.md com 3 ou 4 linhas sobre cada protocolo, nas suas palavras."),
        ferramentas=("Wireshark [preencha: versão]", "VirtualBox [preencha: versão]", "Python 3 (http.server) na máquina virtual"),
        situacao="Quando uma rede dá problema, eu queria ver os pacotes de verdade em vez de adivinhar, então usei o Wireshark na minha rede de "
                 "laboratório.",
        resultado="Capturei e li um ping (ICMP), uma consulta de DNS e uma página HTTP e identifiquei [preencha: o que você achou em cada um, por "
                  "exemplo portas, flags e tempo].",
        aprendi="Aprendi que o HTTP passa em texto aberto, como o TCP abre a conexão (SYN, SYN/ACK, ACK) e como filtrar o que importa. [preencha: "
                "um erro que apareceu e como você resolveu]"),
    _lab(
        id="usuarios", curto="Usuários e permissões", titulo="Usuários, grupos e permissões no Linux", nivel=INICIANTE, tempo="cerca de 1h30", area="Linux e suporte",
        objetivo="Criar usuários e grupos num servidor Linux, dar a cada grupo a sua pasta e delegar um único comando ao suporte.",
        aprender=("Criar grupos e usuários e conferir com id e groups.", "Ler e mudar permissões (dono, grupo e outros) com chown e chmod.",
                  "Delegar um comando com sudoers e desligar um usuário sem apagar a conta."),
        precisa=("A srv-lab do laboratório 1 funcionando.", "Só os comandos que já vêm no Ubuntu Server.",
                 "É a versão gratuita e simples do que o Active Directory faz no Windows: contas, grupos e acesso por pasta."),
        passos=[
            ("Tirar um instantâneo", "Na srv-lab, tire o instantâneo antes-usuarios. Um erro no sudoers pode travar o sudo, e o instantâneo conserta.", "", ""),
            ("Criar os grupos e os usuários",
             "Dois grupos (suporte e financeiro) e três usuários: sup01 no suporte; fin01 e fin02 no financeiro. -m cria a pasta pessoal, -s escolhe "
             "o shell e -G põe o usuário no grupo.", r"""
sudo groupadd suporte
sudo groupadd financeiro
sudo useradd -m -s /bin/bash -G suporte sup01
sudo useradd -m -s /bin/bash -G financeiro fin01
sudo useradd -m -s /bin/bash -G financeiro fin02
""", "criei grupos e usuários no Linux"),
            ("Definir a senha de cada usuário",
             "Rode um comando de cada vez: cada um pergunta a senha duas vezes. Use senhas de laboratório, que você não usa em outro lugar.",
             r"""
sudo passwd sup01
sudo passwd fin01
sudo passwd fin02
""", ""),
            ("Conferir quem está em qual grupo", "id mostra o número e os grupos do usuário; getent group mostra os membros do grupo.", r"""
id fin01
groups sup01
getent group financeiro
""", ""),
            ("Criar uma pasta por departamento",
             "Cada pasta é do root, pertence ao grupo do departamento e só o grupo entra. O 2 do 2770 (setgid) faz os arquivos novos nascerem com o "
             "grupo da pasta. No ls, a pasta deve aparecer como drwxrws---.", r"""
sudo mkdir -p /srv/depto/financeiro /srv/depto/suporte
sudo chown root:financeiro /srv/depto/financeiro
sudo chown root:suporte /srv/depto/suporte
sudo chmod 2770 /srv/depto/financeiro /srv/depto/suporte
ls -ld /srv/depto/*
""", "montei pastas por departamento com dono, grupo e permissão"),
            ("Testar o acesso de cada um",
             "Os comandos rodam como cada usuário. O fin01 cria um arquivo, o fin02 (do mesmo grupo) lista, e o sup01 (de outro grupo) leva "
             "Permission denied. Guarde esse erro: é a prova de que a regra funciona.", r"""
sudo -u fin01 touch /srv/depto/financeiro/planilha.txt
sudo -u fin02 ls -l /srv/depto/financeiro
sudo -u sup01 ls /srv/depto/financeiro
""", "testei que cada grupo só entra na sua pasta"),
            ("Entender a permissão do arquivo (umask)",
             "O arquivo do fin01 nasceu rw-r--r--: o fin02 lê, mas não escreve. A primeira escrita falha; depois o fin01 dá escrita ao grupo "
             "(chmod g+w) e a segunda funciona.", r"""
sudo -u fin02 sh -c 'echo "linha do fin02" >> /srv/depto/financeiro/planilha.txt'
sudo -u fin01 chmod g+w /srv/depto/financeiro/planilha.txt
sudo -u fin02 sh -c 'echo "linha do fin02" >> /srv/depto/financeiro/planilha.txt'
sudo cat /srv/depto/financeiro/planilha.txt
""", ""),
            ("Delegar um comando só ao suporte (sudoers)",
             "O grupo suporte pode reiniciar o serviço cron como root, e mais nada. O arquivo é conferido com visudo antes de valer (um erro de "
             "sintaxe no sudoers trava o sudo). O último comando, do fin01, deve pedir senha e falhar.", r"""
echo '%suporte ALL=(root) NOPASSWD: /usr/bin/systemctl restart cron' | sudo tee /tmp/suporte-lab
sudo visudo -cf /tmp/suporte-lab
sudo install -m 440 /tmp/suporte-lab /etc/sudoers.d/suporte-lab
sudo visudo -c
sudo -l -U sup01
sudo -u sup01 sudo systemctl restart cron
sudo -u fin01 sudo -n systemctl restart cron
""", "deleguei um único comando ao grupo de suporte com o sudoers"),
            ("Desligar um usuário sem apagar a conta",
             "Quando alguém sai da empresa, bloqueia-se a conta e preservam-se os arquivos. O chage mostra a conta ainda válida (Account expires: "
             "never) e, depois do usermod, vencida em 1970.", r"""
sudo useradd -m -s /bin/bash temp01
sudo chage -l temp01
sudo usermod -L -e 1 temp01
sudo chage -l temp01
""", "bloqueei um usuário sem apagar a conta"),
        ],
        provar=("ls -ld /srv/depto/* mostrando drwxrws--- e o grupo certo em cada pasta.", "O Permission denied quando o sup01 tenta abrir a pasta do financeiro.",
                "A saída de sudo -l -U sup01 mostrando só o comando permitido e o chage com a conta vencida."),
        repositorio="lab-05-usuarios-grupos-permissoes",
        commitar=("README.md com a matriz de acesso (quem entra em qual pasta).", "comandos.md com os comandos usados e o que cada um faz.",
                  "evidencias.txt com ls -ld, id e os testes de acesso.", "Nunca envie senhas, nem as de laboratório."),
        ferramentas=("Ubuntu Server [preencha: versão]", "useradd, chmod, chown e sudoers"),
        situacao="Eu queria entender como se controla quem acessa o quê num servidor, o que no Windows se faz com contas e grupos do Active "
                 "Directory, então montei isso no Linux.",
        resultado="Cada grupo entra só na sua pasta (o outro leva Permission denied), o suporte reinicia um serviço sem ser root e consegui "
                  "bloquear um usuário sem apagar nada. [preencha: o que você testou além disso]",
        aprendi="Aprendi a ler permissões (rwx e o setgid), a conferir o sudoers antes de valer e que se bloqueia a conta em vez de apagar. "
                "[preencha: um erro que apareceu e como você resolveu]"),
    _lab(
        id="pages", curto="Site no GitHub Pages", titulo="Site no GitHub Pages com README profissional", nivel=INICIANTE, tempo="cerca de 1h30", area="GitHub e portfólio",
        objetivo="Publicar um site simples no GitHub Pages que lista os meus laboratórios, com um README claro e sem dados pessoais.",
        aprender=("Publicar um site estático de graça com o GitHub Pages.", "Escrever um README que o recrutador entende em 30 segundos.",
                  "Conferir o que fica público (o histórico do Git guarda tudo)."),
        precisa=("Uma conta no GitHub (gratuita) com o e-mail confirmado.", "Um navegador. Para os dois últimos passos, o Git instalado (gratuito, "
                 "no site oficial; confira a versão atual).", "Nenhuma máquina virtual: este laboratório é só no GitHub e no seu computador pessoal."),
        passos=[
            ("Criar o repositório",
             "No GitHub, clique em New repository. Nome: meu-portfolio-ti. Marque Public e “Add a README file”. O GitHub Pages grátis funciona em "
             "repositório público (confira a regra atual no site oficial).", "", "criei um repositório público no GitHub"),
            ("Criar a página index.html",
             "No repositório: Add file > Create new file. Nome: index.html. Cole o modelo, troque os textos e o endereço de exemplo pelos seus e "
             "clique em Commit changes. Sem telefone, endereço nem documentos.", r"""
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Meu portfólio de TI</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 42rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.5; }
    .sub { color: #555; }
  </style>
</head>
<body>
  <h1>Meu portfólio de TI</h1>
  <p class="sub">Laboratórios práticos feitos em máquinas virtuais, cada um com README e provas.</p>
  <h2>Laboratórios</h2>
  <ul>
    <li><a href="https://github.com/seu-usuario/lab-01-maquina-virtual">Laboratório 1: máquina virtual e instantâneo</a></li>
  </ul>
  <h2>Contato</h2>
  <p>Escreva aqui como prefere ser contatado.</p>
</body>
</html>
""", "criei uma página HTML simples"),
            ("Ligar o GitHub Pages",
             "No repositório: Settings > Pages. Em Build and deployment, Source: Deploy from a branch; Branch: main e a pasta / (root); Save. "
             "Espere 1 a 2 minutos e atualize a página: aparece o endereço do site.", "", "publiquei o site no GitHub Pages"),
            ("Abrir o site e testar",
             "O endereço é https://SEU-USUARIO.github.io/meu-portfolio-ti/. Abra no computador e no celular. Se aparecer a página antiga, aperte "
             "Ctrl+F5.", "", ""),
            ("Montar o README profissional",
             "Use o botão “Copiar esqueleto do README” (na aba GitHub deste laboratório, ou na tela “Como mostrar” do celular) e complete os "
             "trechos entre colchetes. Um bom README diz o que é, o status, o que foi usado, o que foi feito, as provas, os problemas e o que você "
             "aprendeu. Frases curtas, sem exagero e sem inventar nada.",
             "", "escrevi um README com objetivo, o que usei, o que fiz e o que aprendi"),
            ("Caprichar na vitrine do repositório",
             "Na página do repositório, clique na engrenagem ao lado de About: escreva uma frase de descrição, ponha o endereço do site em Website e "
             "3 a 6 tópicos (topics) em minúsculas, como homelab, linux e redes.", "", ""),
            ("Listar os laboratórios no site",
             "Edite o index.html (lápis na página do arquivo) e, para cada laboratório que você concluiu, ponha um link para o repositório dele, "
             "seguindo o modelo da lista. Só liste o que você fez de verdade.", "", "listei no site só os laboratórios que concluí"),
            ("Conferir o que está público",
             "O Git guarda o histórico: se algo foi publicado por engano, apagar o arquivo não basta. Abra a aba Commits e o código com os olhos de um "
             "recrutador e procure telefone, e-mail pessoal, endereço, senha ou chave. Se achar, troque a senha ou a chave e peça ajuda para limpar "
             "o histórico.", "", ""),
            ("Baixar o repositório com o Git",
             "No terminal do seu computador (troque seu-usuario pelo seu usuário do GitHub). Na primeira vez, o Git pede o login no GitHub pela "
             "janela do navegador.", r"""
git clone https://github.com/seu-usuario/meu-portfolio-ti.git
cd meu-portfolio-ti
git status
""", "baixei o repositório com o Git"),
            ("Enviar uma mudança pelo Git",
             "Edite o index.html no seu editor (por exemplo, acrescente o link de mais um laboratório), salve e rode o bloco, com uma mensagem de "
             "commit que diga o que mudou. Depois de 1 a 2 minutos o site mostra a mudança. Se o Git disser “Please tell me who you are”, "
             "configure uma vez o nome e o e-mail dos commits (git config --global user.name e git config --global user.email); para não expor "
             "o seu e-mail pessoal, use o endereço privado que o GitHub oferece em Settings > Emails.", r"""
git add index.html
git commit -m "Adiciona mais um laboratorio ao portfolio"
git push
""", "atualizei o site usando o Git no terminal"),
        ],
        provar=("O endereço do site no ar (https://...github.io/...).", "Print do site aberto no celular.",
                "Print da página Settings > Pages mostrando que o site está publicado."),
        repositorio="meu-portfolio-ti",
        commitar=("index.html: a página do portfólio.", "README.md: o texto do repositório.", "Nada com dado pessoal: confira o histórico antes de divulgar."),
        ferramentas=("GitHub Pages", "HTML [preencha: o que você usou além do básico, se usou]", "Git [preencha: versão]"),
        situacao="Eu queria um lugar único onde o recrutador visse o que eu sei fazer, com provas, então publiquei um site simples no GitHub Pages.",
        resultado="O site está no ar em [preencha: o endereço] e lista [preencha: quantos] laboratórios, cada um com README e prints.",
        aprendi="Aprendi a publicar um site estático, a escrever um README claro e a conferir o que fica público no histórico do Git. [preencha: um "
                "erro que apareceu e como você resolveu]",
        aviso=AVISO_PESSOAL),
    _lab(
        id="dhcp_dns", curto="DHCP e DNS", titulo="DHCP e DNS num servidor de laboratório", nivel=INTERMEDIARIO, tempo="cerca de 2h", area="Redes e servidores",
        objetivo="Montar um servidor de DHCP e DNS (dnsmasq) numa rede de laboratório: o cliente recebe IP sozinho e resolve nomes do laboratório.",
        aprender=("O que o DHCP entrega (IP, máscara, DNS) e a conversa em 4 mensagens (Discover, Offer, Request, Ack).",
                  "Criar nomes de DNS do laboratório e reservar um IP para uma máquina pelo MAC.",
                  "Ver o que quebra quando o serviço cai."),
        precisa=("As duas máquinas do laboratório 3 (srv-lab com 192.168.56.10 e cliente-lab com 192.168.56.20), com internet pela rede NAT.",
                 "dnsmasq e dnsutils, pacotes gratuitos do Ubuntu, instalados com o apt.",
                 "Dica: entre pelo SSH, se fez o laboratório 2, para colar os blocos."),
        passos=[
            ("Tirar um instantâneo nas duas máquinas",
             "Instantâneo antes-dhcp-dns na srv-lab e na cliente-lab. No fim, restaurar esses instantâneos devolve as duas ao laboratório 3 "
             "(placa host-only e IP fixo).", "", ""),
            ("Isolar a rede do laboratório",
             "Com as duas desligadas: Configurações > Rede > Adaptador 2 > Conectado a: Rede interna (Internal Network), nome labnet. Assim só as "
             "suas duas máquinas estão nessa rede e o servidor DHCP do próprio VirtualBox não responde no lugar do seu: dois servidores DHCP na "
             "mesma rede dão problema de verdade. Ligue as duas.", "", "isolei a rede do laboratório numa rede interna"),
            ("Instalar o dnsmasq na srv-lab",
             "O Ubuntu já usa a porta 53 (serviço systemd-resolved), então o dnsmasq pode reclamar na instalação (“Address already in use”). Sem "
             "pânico: o próximo passo configura o dnsmasq para usar só a placa do laboratório e termina a instalação.", r"""
sudo apt update
sudo apt install -y dnsmasq
""", ""),
            ("Configurar o DHCP e o DNS",
             "O arquivo diz: use só a placa enp0s8; o domínio é lab.test (.test é reservado para testes); o que não for do laboratório vai para o "
             "DNS 8.8.8.8; o DHCP dá de .100 a .150 por 12 horas e não anuncia roteador (essa rede não tem). O dpkg --configure -a termina a "
             "instalação do passo anterior, se ela ficou pela metade. Esperado: syntax check OK, active e as portas 53 e 67 escutando.", r"""
sudo tee /etc/dnsmasq.d/lab.conf > /dev/null <<'EOF'
interface=enp0s8
bind-interfaces
domain=lab.test
local=/lab.test/
no-resolv
server=8.8.8.8
host-record=srv-lab.lab.test,192.168.56.10
dhcp-range=192.168.56.100,192.168.56.150,255.255.255.0,12h
dhcp-option=3
EOF
sudo dnsmasq --test --conf-file=/etc/dnsmasq.d/lab.conf
sudo dpkg --configure -a
sudo systemctl restart dnsmasq
systemctl is-active dnsmasq
sudo ss -lunp | grep -E ':(53|67) '
""", "configurei um servidor de DHCP e DNS com o dnsmasq"),
            ("Pegar IP pelo DHCP na cliente-lab",
             "Na cliente-lab, o mesmo arquivo do laboratório 3, trocado de IP fixo para DHCP (e com lab.test como domínio de pesquisa). Em poucos "
             "segundos a placa deve receber um endereço entre .100 e .150.", r"""
sudo tee /etc/netplan/60-lab-rede.yaml > /dev/null <<'EOF'
network:
  version: 2
  ethernets:
    enp0s8:
      dhcp4: true
      nameservers:
        search: [lab.test]
EOF
sudo chmod 600 /etc/netplan/60-lab-rede.yaml
sudo netplan apply
sleep 5
ip -br a
""", "fiz o cliente receber IP automático pelo DHCP"),
            ("Ver o aluguel e a conversa do DHCP",
             "Na srv-lab: o arquivo de aluguéis (leases) mostra quem recebeu qual IP. O log mostra a conversa em 4 mensagens: DISCOVER (o cliente "
             "procura), OFFER (o servidor oferece), REQUEST (o cliente pede) e ACK (o servidor confirma).", r"""
cat /var/lib/misc/dnsmasq.leases
sudo journalctl -u dnsmasq -n 20 --no-pager
""", ""),
            ("Testar o DNS do laboratório",
             "Na cliente-lab: o terceiro comando mostra que o que não é do laboratório é repassado para a internet; o último usa o nome curto "
             "(srv-lab) graças ao domínio de pesquisa. Perguntar direto ao servidor (o IP no fim) deixa o teste sem dúvida.", r"""
sudo apt install -y dnsutils
nslookup srv-lab.lab.test 192.168.56.10
nslookup cliente-lab.lab.test 192.168.56.10
nslookup example.com 192.168.56.10
ping -c 2 srv-lab
""", "testei nomes de DNS do laboratório e a resolução de nomes da internet"),
            ("Reservar um IP para o cliente (pelo MAC)",
             "Na cliente-lab, rode ip -br link show enp0s8 e anote o MAC (08:00:27:...). No bloco abaixo, na srv-lab, troque o MAC de exemplo "
             "pelo seu. Depois, na cliente-lab, rode sudo networkctl renew enp0s8 e ip -br a: o IP deve virar 192.168.56.120 (se não mudar em 30 "
             "segundos, rode sudo reboot; se ainda assim não mudar, confira o MAC no arquivo e o log: sudo journalctl -u dnsmasq -n 20 --no-pager).", r"""
echo 'dhcp-host=08:00:27:12:34:56,cliente-lab,192.168.56.120' | sudo tee -a /etc/dnsmasq.d/lab.conf
sudo dnsmasq --test --conf-file=/etc/dnsmasq.d/lab.conf
sudo systemctl restart dnsmasq
""", "reservei um IP fixo para o cliente pelo endereço MAC"),
            ("Derrubar o serviço e ver o que quebra",
             "Na srv-lab, pare o dnsmasq. Na cliente-lab, nslookup srv-lab.lab.test 192.168.56.10 deve falhar (timed out): sem o servidor, não há "
             "nome nem IP novo. Na srv-lab, religue com sudo systemctl start dnsmasq e repita o teste. Para voltar ao laboratório 3, restaure os "
             "instantâneos do passo 1 (guarde antes as saídas e o lab.conf).", "sudo systemctl stop dnsmasq", "derrubei o serviço de propósito e vi o que deixou de funcionar"),
        ],
        provar=("A saída do nslookup para srv-lab.lab.test e cliente-lab.lab.test.",
                "O conteúdo de dnsmasq.leases e as linhas DHCPDISCOVER, DHCPOFFER, DHCPREQUEST e DHCPACK do journalctl.",
                "O timeout com o dnsmasq parado e a resposta de volta quando ele religa."),
        repositorio="lab-07-dhcp-dns-dnsmasq",
        commitar=("lab.conf: a configuração do dnsmasq (não tem senha).", "cliente-dhcp.yaml: o netplan do cliente.",
                  "README.md com o desenho da rede e a explicação de DHCP (DORA) e DNS.", "evidencias.txt com as saídas dos comandos."),
        ferramentas=("dnsmasq [preencha: versão]", "Ubuntu Server [preencha: versão]", "VirtualBox: rede interna [preencha: o nome que você deu]"),
        situacao="Eu queria entender o que acontece quando um computador liga, recebe IP e resolve nomes, então montei um servidor de DHCP e DNS "
                 "na minha rede de laboratório.",
        resultado="O cliente recebeu IP sozinho (faixa [preencha: a faixa]) e resolveu os nomes do laboratório; reservei um IP pelo MAC e vi o que "
                  "quebra quando o serviço cai. [preencha: o que você mediu ou observou]",
        aprendi="Aprendi a sequência do DHCP (Discover, Offer, Request, Ack), a diferença entre DHCP e DNS e por que só pode haver um servidor "
                "DHCP por rede. [preencha: um erro que apareceu e como você resolveu]"),
    _lab(
        id="samba", curto="Pastas com Samba", titulo="Compartilhamento de arquivos com Samba e permissões por grupo", nivel=INTERMEDIARIO, tempo="cerca de 2h",
        area="Servidores e Windows",
        objetivo="Criar no Linux dois compartilhamentos de arquivos (financeiro e suporte), cada um só para o seu grupo, e testar o acesso de outra máquina.",
        aprender=("Instalar e configurar o Samba, o jeito de o Linux compartilhar pastas no padrão do Windows (SMB).",
                  "Combinar as permissões do Linux com as do Samba e as senhas do Samba.", "Testar acesso permitido e negado com o smbclient."),
        precisa=("A srv-lab com os usuários, grupos e pastas do laboratório 5, e a cliente-lab do laboratório 3 na mesma rede (192.168.56.10 e .20).",
                 "samba e smbclient, pacotes gratuitos do Ubuntu.", "Dica: entre pelo SSH, se fez o laboratório 2, para colar os blocos."),
        passos=[
            ("Tirar um instantâneo", "Na srv-lab, tire o instantâneo antes-samba.", "", ""),
            ("Instalar o Samba na srv-lab", "O serviço do Samba se chama smbd; ele deve aparecer como active.", r"""
sudo apt update
sudo apt install -y samba
systemctl is-active smbd
""", "instalei o Samba"),
            ("Criar os dois compartilhamentos",
             "Guarda uma cópia do arquivo original e acrescenta no fim os dois blocos. Cada um aponta para a pasta do laboratório 5 e só deixa "
             "entrar quem é do grupo (valid users = @grupo).", r"""
sudo cp /etc/samba/smb.conf /etc/samba/smb.conf.original
sudo tee -a /etc/samba/smb.conf > /dev/null <<'EOF'

[financeiro]
   path = /srv/depto/financeiro
   valid users = @financeiro
   read only = no
   create mask = 0660
   directory mask = 0770
   force group = financeiro

[suporte]
   path = /srv/depto/suporte
   valid users = @suporte
   read only = no
   create mask = 0660
   directory mask = 0770
   force group = suporte
EOF
""", "criei dois compartilhamentos com acesso por grupo"),
            ("Conferir a sintaxe",
             "O testparm lê o arquivo e avisa de erros. Esperado: “Loaded services file OK.” (sem erros).", "sudo testparm -s > /dev/null", ""),
            ("Cadastrar as senhas do Samba",
             "O Samba tem a sua própria senha, separada da senha do Linux, e o usuário precisa existir no Linux. Rode um comando de cada vez: "
             "cada um pergunta a senha duas vezes.", r"""
sudo smbpasswd -a fin01
sudo smbpasswd -a sup01
""", "cadastrei usuários no Samba"),
            ("Reiniciar o Samba e conferir a porta",
             "A porta 445 é a do SMB. Se você já ligou o ufw (laboratório 10), libere-a só para a cliente-lab: sudo ufw allow from "
             "192.168.56.20 to any port 445 proto tcp.", r"""
sudo systemctl restart smbd
systemctl is-active smbd
ss -tln | grep :445
""", ""),
            ("Listar os compartilhamentos pela cliente-lab",
             "Na cliente-lab, instale o smbclient e liste o que o servidor oferece, entrando como fin01 (a senha é a do Samba). Esperado: financeiro, "
             "suporte e os compartilhamentos padrão.", r"""
sudo apt install -y smbclient
smbclient -L //192.168.56.10 -U fin01
""", ""),
            ("Enviar um arquivo ao compartilhamento certo",
             "Na cliente-lab, como fin01: envia o arquivo /etc/hostname com o nome teste.txt para o compartilhamento financeiro e lista a pasta. "
             "O comando pede a senha do Samba do fin01 e o teste.txt tem que aparecer na lista.", "smbclient //192.168.56.10/financeiro -U fin01 -c 'put /etc/hostname teste.txt; ls'",
             "acessei o compartilhamento por outra máquina e enviei um arquivo"),
            ("Tentar a pasta do outro grupo",
             "Na cliente-lab, ainda como fin01, tente o compartilhamento do suporte. Esperado: NT_STATUS_ACCESS_DENIED. Guarde essa mensagem: é a "
             "prova da regra por grupo.", "smbclient //192.168.56.10/suporte -U fin01 -c 'ls'", "confirmei que o outro grupo é barrado"),
            ("Conferir no servidor",
             "Na srv-lab: o arquivo enviado pertence a fin01 e ao grupo financeiro (permissão rw-rw----), e o smbstatus mostra quem está "
             "conectado e em quais compartilhamentos.", r"""
sudo ls -l /srv/depto/financeiro
sudo smbstatus
""", ""),
        ],
        provar=("O testparm sem erros.", "A lista do smbclient -L com os compartilhamentos.",
                "O envio do teste.txt funcionando e o NT_STATUS_ACCESS_DENIED no compartilhamento do outro grupo."),
        repositorio="lab-08-compartilhamento-samba",
        commitar=("smb.conf-trecho.txt: só os blocos [financeiro] e [suporte] (confira se não há senha antes de enviar).",
                  "README.md com a matriz de acesso (grupo x pasta) e o desenho da rede.", "evidencias.txt com as saídas dos comandos."),
        ferramentas=("Samba [preencha: versão]", "Ubuntu Server [preencha: versão]", "smbclient [preencha: versão]"),
        situacao="Eu queria reproduzir o compartilhamento de arquivos por departamento que as empresas usam, com cada grupo vendo só a sua pasta.",
        resultado="Dois compartilhamentos com acesso por grupo funcionando: o financeiro entrou na sua pasta e foi barrado na do suporte "
                  "(NT_STATUS_ACCESS_DENIED). [preencha: o que você testou além disso]",
        aprendi="Aprendi que as permissões do Linux e as do Samba trabalham juntas e que o Samba tem a sua própria senha. [preencha: um erro que "
                "apareceu e como você resolveu]"),
    _lab(
        id="backup", curto="Backup com cron", titulo="Backup automático com script e cron, e teste de restauração", nivel=INTERMEDIARIO, tempo="cerca de 1h30",
        area="Linux e continuidade",
        objetivo="Fazer um backup automático de uma pasta com um script agendado no cron e provar que ele restaura.",
        aprender=("Escrever um script de backup em Bash que registra o que fez e guarda só as cópias recentes.", "Agendar com o cron e conferir o que ele rodou.",
                  "Testar a restauração, que é a parte que muita gente esquece."),
        precisa=("A srv-lab do laboratório 1.", "Só ferramentas que já vêm no Ubuntu Server: bash, tar, cron, find e diff.", "Tudo acontece na pasta ~/lab_backup, "
                 "dentro da máquina virtual."),
        passos=[
            ("Tirar um instantâneo", "Na srv-lab, tire o instantâneo antes-backup.", "", ""),
            ("Criar os dados de teste", "Uma pasta de dados com dois arquivos e uma pasta para as cópias.", r"""
mkdir -p ~/lab_backup/dados ~/lab_backup/copias
echo "relatorio de teste" > ~/lab_backup/dados/relatorio.txt
echo "planilha de teste" > ~/lab_backup/dados/planilha.txt
ls -l ~/lab_backup/dados
""", ""),
            ("Fazer um backup à mão",
             "O tar -czf junta e comprime; o tar -tzf lista o que está dentro, sem extrair. Assim você entende o que o script vai automatizar.", r"""
tar -czf ~/lab_backup/copias/manual.tar.gz -C ~/lab_backup dados
tar -tzf ~/lab_backup/copias/manual.tar.gz
""", "fiz um backup manual com o tar"),
            ("Escrever o script de backup",
             "O script cria uma cópia com data e hora no nome, anota OK ou ERRO no backup.log e apaga só as cópias com mais de 7 dias da pasta "
             "copias (find -delete).", r"""
cat > ~/lab_backup/backup.sh <<'EOF'
#!/bin/bash
# Backup do laboratorio: guarda a pasta "dados" num .tar.gz com data e hora
BASE="$HOME/lab_backup"
DESTINO="$BASE/copias"
LOG="$BASE/backup.log"
ARQUIVO="$DESTINO/dados_$(date +%Y-%m-%d_%H%M%S).tar.gz"

mkdir -p "$DESTINO"
if tar -czf "$ARQUIVO" -C "$BASE" dados; then
  echo "$(date '+%F %T') OK   $ARQUIVO" >> "$LOG"
else
  echo "$(date '+%F %T') ERRO ao criar $ARQUIVO" >> "$LOG"
  exit 1
fi

# Guarda so os ultimos 7 dias (mexe so nas copias desta pasta)
find "$DESTINO" -name 'dados_*.tar.gz' -mtime +7 -delete
EOF
chmod +x ~/lab_backup/backup.sh
""", "escrevi um script de backup em Bash que registra o que fez"),
            ("Rodar o script e testar a retenção",
             "Roda duas vezes, cria uma cópia falsa “de 10 dias atrás” e roda de novo: ela tem que sumir, e as outras ficam. Os sleep evitam duas "
             "cópias com o mesmo horário.", r"""
~/lab_backup/backup.sh
sleep 2
~/lab_backup/backup.sh
touch -d '10 days ago' ~/lab_backup/copias/dados_antigo.tar.gz
sleep 2
~/lab_backup/backup.sh
ls -l ~/lab_backup/copias
cat ~/lab_backup/backup.log
""", ""),
            ("Agendar no cron",
             "No laboratório o backup roda a cada 2 minutos, para você ver funcionando; numa empresa seria uma vez por dia (por exemplo, "
             "0 2 * * *). O bloco acrescenta a linha ao crontab do aluno (não rode duas vezes: duplicaria).", r"""
(crontab -l 2>/dev/null; echo '*/2 * * * * /home/aluno/lab_backup/backup.sh >> /home/aluno/lab_backup/cron.log 2>&1') | crontab -
crontab -l
""", "agendei o backup no cron"),
            ("Esperar e conferir o que o cron fez",
             "Espere uns 6 minutos. Devem aparecer cópias novas, linhas OK no backup.log e as execuções do cron no log do sistema.", r"""
ls -l ~/lab_backup/copias
tail -n 5 ~/lab_backup/backup.log
journalctl -u cron -n 8 --no-pager
""", ""),
            ("Testar a restauração",
             "Restaura a cópia mais nova numa pasta separada e compara com os dados com o diff. Se não aparecer diferença, a mensagem final "
             "aparece: o backup serve de verdade.", r"""
mkdir -p ~/lab_backup/restauracao
ULTIMA=$(ls -1t ~/lab_backup/copias/dados_20*.tar.gz | head -n 1)
tar -xzf "$ULTIMA" -C ~/lab_backup/restauracao
diff -r ~/lab_backup/dados ~/lab_backup/restauracao/dados && echo "RESTAURACAO OK: os arquivos sao identicos"
""", "testei a restauração do backup e comparei com o original"),
            ("Recuperar um arquivo estragado",
             "Estraga o relatório de propósito, o diff mostra a diferença e você recupera o arquivo bom a partir da restauração.", r"""
echo "linha errada" >> ~/lab_backup/dados/relatorio.txt
diff -r ~/lab_backup/dados ~/lab_backup/restauracao/dados
cp ~/lab_backup/restauracao/dados/relatorio.txt ~/lab_backup/dados/relatorio.txt
diff -r ~/lab_backup/dados ~/lab_backup/restauracao/dados && echo "RECUPERADO: voltou ao que era"
""", "recuperei um arquivo estragado a partir do backup"),
            ("Desligar o agendamento",
             "Tira só a linha do laboratório do crontab (senão ele continua gerando cópias a cada 2 minutos) e mostra o que sobrou.", r"""
crontab -l | grep -v 'lab_backup/backup.sh' | crontab -
crontab -l
""", ""),
        ],
        provar=("O ls -l da pasta copias com várias cópias de horários diferentes.", "O backup.log com linhas OK feitas pelo cron.",
                "A mensagem RESTAURACAO OK do diff."),
        repositorio="lab-09-backup-cron",
        commitar=("backup.sh: o script (não tem senha).", "crontab.txt: só a linha do agendamento.",
                  "README.md explicando a regra 3-2-1 e o limite deste laboratório: a cópia fica na mesma máquina.", "Poucas linhas de exemplo do backup.log."),
        ferramentas=("Bash, tar e find", "cron", "Ubuntu Server [preencha: versão]"),
        situacao="Eu queria garantir que dados importantes não se perdessem, então fiz um backup automático e, principalmente, testei se ele restaura.",
        resultado="O cron gera uma cópia a cada [preencha: intervalo], guarda as dos últimos 7 dias e o teste de restauração com diff mostrou "
                  "arquivos idênticos. [preencha: o que você mudaria numa empresa de verdade]",
        aprendi="Aprendi que backup só vale se a restauração foi testada, o que é a regra 3-2-1 e que cópia na mesma máquina não protege se a máquina "
                "morrer. [preencha: um erro que apareceu e como você resolveu]"),
    _lab(
        id="firewall", curto="Firewall e fail2ban", titulo="Firewall (ufw) e fail2ban: fechar portas e barrar logins errados", nivel=INTERMEDIARIO, tempo="cerca de 2h",
        area="Segurança defensiva",
        objetivo="Proteger o servidor de laboratório: negar tudo que entra, liberar uma porta só para uma máquina e bloquear quem erra o login várias vezes.",
        aprender=("A regra padrão do firewall (negar o que entra) e como abrir só o necessário, só para quem precisa.",
                  "Ler as portas abertas do servidor e ver no log o que o firewall barrou.",
                  "Usar o fail2ban, que bloqueia por um tempo quem erra o login várias vezes."),
        precisa=("A srv-lab com IP fixo 192.168.56.10 e a cliente-lab com 192.168.56.20 (laboratório 3). O SSH do laboratório 2 ajuda a colar os blocos.",
                 "ufw (já vem no Ubuntu Server) e fail2ban (pacote gratuito, instalado com o apt).",
                 "Se você deixou o Samba ou o dnsmasq ligados (laboratórios 7 e 8), o firewall vai barrá-los: é o comportamento certo. Para usar de "
                 "novo, libere a porta do serviço."),
        passos=[
            ("Tirar um instantâneo",
             "Na srv-lab, tire o instantâneo antes-firewall. Um erro de firewall pode trancar você fora do servidor, e o instantâneo desfaz.", "", ""),
            ("Ver como está antes",
             "Na srv-lab. O ufw vem desligado (Status: inactive). O ss lista o que escuta na rede: a porta 22 (ssh) e o que mais estiver ligado. "
             "Guarde a saída para comparar no fim.", r"""
sudo ufw status verbose
sudo ss -tulpn
""", ""),
            ("Definir as regras e ligar o firewall",
             "Na srv-lab. Regra padrão: negar o que entra e deixar sair o que sai. A porta 22 (SSH) é liberada ANTES de ligar, senão você derruba a "
             "sua própria sessão. O --force evita a pergunta “Proceed (y|n)?”, que engoliria a próxima linha do bloco colado. Não restrinja a 22 à "
             "rede 192.168.56.0/24: o seu PC entra pelo NAT do VirtualBox e aparece como 10.0.2.2, e você se trancaria. Se fez o laboratório 2, abra "
             "OUTRA janela do PowerShell e entre de novo (ssh -p 2222 -l aluno 127.0.0.1): tem que entrar. Se não entrar, use a janela antiga, ou o "
             "console da máquina virtual, e rode sudo ufw allow 22/tcp.", r"""
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw --force enable
sudo ufw status verbose
""", "liguei o firewall do Ubuntu (ufw) negando o que entra e liberando só o SSH"),
            ("Subir uma página de teste na porta 8080",
             "Na srv-lab. A página fica rodando em segundo plano (o & no fim). O ss deve mostrar a porta 8080 escutando: o serviço está no ar, mas o "
             "firewall ainda não deixa ninguém de fora chegar nele.", r"""
mkdir -p ~/site-lab
echo "Ola do laboratorio" > ~/site-lab/index.html
python3 -m http.server 8080 --directory ~/site-lab > /dev/null 2>&1 &
sleep 1
ss -tln | grep :8080
""", ""),
            ("Testar da cliente-lab: tem que ficar bloqueado",
             "Na cliente-lab (se não tiver o curl, instale com sudo apt install -y curl). Sem regra para a porta 8080, o firewall descarta o pacote "
             "e o curl desiste em 3 segundos: o resultado é 000 (sem resposta). Na srv-lab, rode sudo journalctl -k --no-pager | grep 'UFW BLOCK' | "
             "tail -n 3: aparece o pacote barrado (SRC=192.168.56.20 e DPT=8080).",
             'curl -m 3 -s -o /dev/null -w "%{http_code}\\n" http://192.168.56.10:8080/', "testei que a porta 8080 ficou barrada para a outra máquina"),
            ("Liberar a 8080 só para a cliente-lab",
             "Na srv-lab. A regra vale só para o endereço 192.168.56.20 e só para a porta 8080 (TCP). Na cliente-lab, repita o curl do passo anterior: "
             "agora o resultado é 200 (OK). Do seu PC (192.168.56.1), curl.exe -m 3 http://192.168.56.10:8080/ continua sem resposta: a regra vale só "
             "para quem você escolheu.", r"""
sudo ufw allow from 192.168.56.20 to any port 8080 proto tcp
sudo ufw status numbered
""", "liberei a porta 8080 só para uma máquina e testei o acesso"),
            ("Instalar e configurar o fail2ban",
             "Na srv-lab. A regra do laboratório: quem errar o login 3 vezes em 10 minutos fica bloqueado por 10 minutos. O jail.local vale no lugar "
             "do padrão sem mexer no arquivo do pacote. O status deve mostrar “Currently banned: 0”. Se a jail sshd não existir ou o contador não "
             "subir depois, leia sudo journalctl -u fail2ban -n 20 --no-pager. Se o sistema não tiver o arquivo /var/log/auth.log, acrescente a linha "
             "backend = systemd na seção [sshd].", r"""
sudo apt install -y fail2ban
sudo tee /etc/fail2ban/jail.local > /dev/null <<'EOF'
[DEFAULT]
bantime = 10m
findtime = 10m
maxretry = 3

[sshd]
enabled = true
EOF
sudo systemctl restart fail2ban
sudo fail2ban-client status sshd
""", "instalei e configurei o fail2ban para o SSH"),
            ("Provocar o bloqueio (só entre as suas máquinas)",
             "Na cliente-lab: 4 tentativas de login com um usuário que não existe, no SEU servidor de teste. Cada uma termina em Permission denied e, "
             "depois da terceira, o servidor passa a recusar a conexão. Nunca faça isso contra um servidor que não é seu. Se não bloquear, repita o "
             "comando e olhe o log no passo seguinte.",
             "for i in 1 2 3 4; do ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 -l naoexiste 192.168.56.10 true; done", ""),
            ("Ver o bloqueio e desbloquear",
             "Na srv-lab: o status mostra o endereço da cliente-lab em “Banned IP list” e o log mostra a linha Ban 192.168.56.20. Na cliente-lab, até "
             "o login certo (ssh -l aluno 192.168.56.10) é recusado enquanto o bloqueio vale. O terceiro comando desbloqueia, e o status volta a "
             "mostrar 0 bloqueados.", r"""
sudo fail2ban-client status sshd
sudo journalctl -u fail2ban -n 10 --no-pager
sudo fail2ban-client set sshd unbanip 192.168.56.20
sudo fail2ban-client status sshd
""", "vi o fail2ban bloquear um endereço depois de logins errados e depois o desbloqueei"),
            ("Conferir tudo no fim",
             "Na srv-lab. Compare o ss com o do passo 2: só devem escutar as portas que você quer (22 e a 8080 do teste). O sshd -T mostra a "
             "configuração que vale: o login do root deve ser prohibit-password (ou no) e, se fez o laboratório 2, passwordauthentication no. O "
             "apt list lista as atualizações pendentes. Escreva no README uma lista de verificação com o que você conferiu e o que ainda falta. "
             "Para parar a página de teste, na janela em que a iniciou, rode jobs e depois kill %1.", r"""
sudo ss -tulpn
sudo ufw status numbered
sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication|pubkeyauthentication) '
apt list --upgradable
""", "conferi as portas abertas, o firewall e a configuração do SSH"),
        ],
        provar=("O ufw status verbose mostrando deny (incoming) e as regras.", "O curl dando 000 antes da regra e 200 depois, e a linha UFW BLOCK do log.",
                "O fail2ban-client status sshd com o endereço bloqueado e a linha Ban no log."),
        repositorio="lab-10-firewall-fail2ban",
        commitar=("README.md com as regras do firewall, o que cada uma faz e a lista de verificação final.", "jail.local: a configuração do fail2ban (não tem senha).",
                  "regras-ufw.txt com a saída do ufw status numbered.", "evidencias.txt com o curl antes e depois e o bloqueio do fail2ban."),
        ferramentas=("ufw [preencha: versão]", "fail2ban [preencha: versão]", "Ubuntu Server [preencha: versão]"),
        situacao="Eu queria proteger um servidor de teste, fechando o que não precisa estar aberto e barrando tentativas repetidas de login.",
        resultado="O servidor passou a negar tudo que entra, exceto o SSH e uma porta liberada só para uma máquina, e o fail2ban bloqueou um endereço "
                  "depois de 3 logins errados. [preencha: o que você testou ou mediu]",
        aprendi="Aprendi a liberar o SSH antes de ligar o firewall, a regra de negar por padrão e a testar de fora para provar que está fechado. "
                "[preencha: um erro que apareceu e como você resolveu]"),
    _lab(
        id="script", curto="Scripts em Python", titulo="Dois scripts em Python: inventário da máquina e limpeza segura", nivel=INTERMEDIARIO, tempo="cerca de 2h",
        area="Automação com Python",
        objetivo="Escrever em Python um script que só lê (inventário da máquina) e um que apaga arquivos antigos, com simulação e recusa de pastas perigosas.",
        aprender=("Ler informações do Linux com Python puro (/proc, shutil, socket e platform).", "Fazer um script que apaga arquivos ter modo de "
                  "simulação por padrão e se recusar a mexer fora da pasta pessoal.", "Testar com arquivos de mentira antes de usar de verdade."),
        precisa=("A srv-lab do laboratório 1 (o Ubuntu Server já traz o Python 3).", "Só o Python 3 e as bibliotecas que vêm com ele: nada para instalar.",
                 "Dica: o SSH do laboratório 2 ajuda a colar os blocos."),
        passos=[
            ("Tirar um instantâneo", "Na srv-lab, tire o instantâneo antes-script.", "", ""),
            ("Conferir o Python e criar as pastas", "O Ubuntu Server já vem com o Python 3. A pasta lixo é onde você vai testar a limpeza, "
             "só com arquivos de mentira.", r"""
python3 --version
mkdir -p ~/lab_script/lixo
""", ""),
            ("Escrever e rodar o inventário",
             "O script só lê informações: não altera nada. O bloco o cria e roda. Esperado: nome da máquina, sistema, processadores, memória, "
             "disco, tempo ligada e as placas de rede.", r"""
cat > ~/lab_script/inventario.py <<'EOF'
# Mostra um resumo da maquina. So le informacoes: nao altera nada.
import os
import platform
import shutil
import socket


def memoria_mb():
    dados = {}
    with open("/proc/meminfo") as arq:
        for linha in arq:
            nome, _, resto = linha.partition(":")
            dados[nome] = int(resto.split()[0])  # o Linux informa em kB
    return dados["MemTotal"] // 1024, dados["MemAvailable"] // 1024


def ligada_ha():
    with open("/proc/uptime") as arq:
        segundos = int(float(arq.read().split()[0]))
    return f"{segundos // 3600}h {segundos % 3600 // 60}min"


def main():
    total, livre = memoria_mb()
    disco = shutil.disk_usage("/")
    gb = 1024 ** 3
    print("Nome da maquina :", socket.gethostname())
    print("Sistema         :", platform.platform())
    print("Processadores   :", os.cpu_count())
    print(f"Memoria (MB)    : {total} no total, {livre} disponiveis")
    print(f"Disco / (GB)    : {disco.total // gb} no total, {disco.free // gb} livres")
    print("Ligada ha       :", ligada_ha())
    print("Placas de rede  :", ", ".join(nome for _, nome in socket.if_nameindex()))


if __name__ == "__main__":
    main()
EOF
python3 ~/lab_script/inventario.py
""", "escrevi em Python um script que mostra o inventário da máquina, só de leitura"),
            ("Conferir se o script diz a verdade",
             "Compare cada linha do inventário com o que o próprio Linux mostra: a memória do /proc/meminfo, o tempo ligada do /proc/uptime e o disco "
             "do df. Se os números batem (a menos de arredondamento), o script lê certo.", r"""
head -n 3 /proc/meminfo
cat /proc/uptime
df -h /
""", ""),
            ("Criar arquivos de mentira para testar",
             "Quatro arquivos: dois antigos que a limpeza deve pegar (velho1.tmp e velho2.log), um antigo de outro tipo que deve ficar (antigo.txt) e "
             "um novo (novo.tmp). O touch -d muda a data para 10 dias atrás.", r"""
cd ~/lab_script/lixo
touch velho1.tmp velho2.log antigo.txt novo.tmp
touch -d '10 days ago' velho1.tmp velho2.log antigo.txt
ls -l --time-style=long-iso
cd ~
""", ""),
            ("Escrever o script de limpeza",
             "Por padrão ele só mostra o que apagaria. Só apaga com --apagar, só em UMA pasta (sem entrar nas subpastas), só arquivos .tmp e .log mais "
             "velhos que o número de dias (padrão 7), e recusa qualquer pasta que não esteja dentro da sua pasta pessoal.", r"""
cat > ~/lab_script/limpa_antigos.py <<'EOF'
# Lista (ou apaga) arquivos .tmp e .log antigos de UMA pasta dentro da pasta pessoal.
import argparse
import time
from pathlib import Path

EXTENSOES = (".tmp", ".log")


def achar_antigos(pasta, dias):
    limite = time.time() - dias * 86400
    return [p for p in sorted(pasta.iterdir())
            if p.is_file() and p.suffix in EXTENSOES and p.stat().st_mtime < limite]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lista (ou apaga) arquivos .tmp e .log antigos de uma pasta")
    ap.add_argument("pasta")
    ap.add_argument("--dias", type=int, default=7)
    ap.add_argument("--apagar", action="store_true", help="sem isso, so mostra o que seria apagado")
    args = ap.parse_args(argv)

    pasta = Path(args.pasta).expanduser().resolve()
    casa = Path.home().resolve()
    if pasta == casa or casa not in pasta.parents or not pasta.is_dir():
        print("RECUSADO: use uma pasta de verdade dentro de", casa, "(nunca a propria pasta pessoal nem pastas do sistema)")
        return 2
    if args.dias < 1:
        print("RECUSADO: --dias tem que ser 1 ou mais")
        return 2

    antigos = achar_antigos(pasta, args.dias)
    for arq in antigos:
        if args.apagar:
            arq.unlink()
            print("apagado :", arq.name)
        else:
            print("apagaria:", arq.name)
    print(len(antigos), "arquivo(s)", "apagado(s)." if args.apagar else "(simulacao: nada foi apagado; use --apagar para valer).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
EOF
""", "escrevi em Python um script de limpeza que simula por padrão"),
            ("Rodar só em simulação",
             "Esperado: “apagaria: velho1.tmp”, “apagaria: velho2.log” e a frase de simulação. O ls mostra que os 4 arquivos continuam lá. Os dois "
             "arquivos que ficam de fora são o novo.tmp (é novo) e o antigo.txt (a extensão não está na lista).", r"""
python3 ~/lab_script/limpa_antigos.py ~/lab_script/lixo
ls ~/lab_script/lixo
""", "rodei a limpeza em modo de simulação e conferi o que ela apagaria"),
            ("Apagar de verdade e conferir",
             "Agora com --apagar. Esperado: só o velho1.tmp e o velho2.log somem, e o antigo.txt e o novo.tmp ficam.", r"""
python3 ~/lab_script/limpa_antigos.py ~/lab_script/lixo --apagar
ls ~/lab_script/lixo
""", "rodei a limpeza de verdade e conferi que só os arquivos certos sumiram"),
            ("Testar as recusas",
             "O script tem que se recusar a mexer na pasta do sistema (/etc), na própria pasta pessoal e com --dias 0, e terminar com código de "
             "saída 2. Sem --apagar: a recusa vem antes de qualquer outra coisa. Guarde essas mensagens: mostram que você pensou no que pode dar errado.",
             r"""
python3 ~/lab_script/limpa_antigos.py /etc; echo "codigo de saida: $?"
python3 ~/lab_script/limpa_antigos.py ~; echo "codigo de saida: $?"
python3 ~/lab_script/limpa_antigos.py ~/lab_script/lixo --dias 0; echo "codigo de saida: $?"
""", "testei que o script se recusa a mexer em pastas fora da área de teste"),
            ("Guardar os scripts para o GitHub",
             "Abra cada script na máquina virtual com cat ~/lab_script/inventario.py (e o outro) e copie o texto do terminal para um arquivo no "
             "seu computador; se fez o laboratório 2, o scp do PowerShell também serve. Escreva no README para que serve cada script, como rodar "
             "e o que ele NÃO faz (não entra em subpastas, não aceita pastas fora da pasta pessoal).", "", ""),
        ],
        provar=("A saída do inventario.py, com nome, sistema, memória e disco.",
                "A simulação listando só os arquivos antigos .tmp e .log e, depois do --apagar, o ls mostrando o que ficou.",
                "As mensagens RECUSADO para /etc e para a pasta pessoal."),
        repositorio="lab-11-scripts-python",
        commitar=("inventario.py e limpa_antigos.py.", "README.md com exemplos de uso e o que cada script NÃO faz.",
                  "saidas.txt com as saídas dos testes, só com arquivos de mentira."),
        ferramentas=("Python 3 [preencha: versão, python3 --version]", "Bash e Ubuntu Server [preencha: versão]"),
        situacao="Eu queria automatizar tarefas repetitivas de suporte com scripts que não fazem estrago, então escrevi dois em Python e testei "
                 "numa máquina virtual.",
        resultado="Um script mostra o inventário da máquina (só leitura) e o outro apaga arquivos .tmp e .log antigos, com simulação por padrão e "
                  "recusa de pastas fora da pasta pessoal. [preencha: o que você mediu ou o que melhoraria]",
        aprendi="Aprendi a deixar a simulação como padrão, a limitar a pasta onde o script mexe e a testar com arquivos de mentira antes. "
                "[preencha: um erro que apareceu e como você resolveu]"),
    _lab(
        id="monitoramento", curto="Monitoramento", titulo="Monitoramento com Prometheus: métricas, alerta e runbook", nivel=INTERMEDIARIO, tempo="cerca de 2h30",
        area="Monitoramento e operação",
        objetivo="Medir CPU, memória e disco do servidor com Prometheus e node exporter, criar alertas e escrever o que fazer quando eles disparam.",
        aprender=("Instalar o Prometheus e o node exporter e conferir se os dois alvos estão no ar.",
                  "Fazer consultas em PromQL e criar regras de alerta.", "Provocar um alerta de propósito e escrever um runbook (o que fazer em cada alerta)."),
        precisa=("A srv-lab do laboratório 1 com internet pela rede NAT (para instalar os pacotes).",
                 "prometheus e prometheus-node-exporter, pacotes gratuitos do Ubuntu, instalados com o apt.",
                 "Um navegador no seu PC. O endereço da página é http://192.168.56.10:9090 (rede host-only do laboratório 3); se não abrir, crie a "
                 "regra de redirecionamento 9090 como no laboratório 2 e use http://127.0.0.1:9090."),
        passos=[
            ("Tirar um instantâneo", "Na srv-lab, tire o instantâneo antes-monitoramento.", "", ""),
            ("Instalar e conferir os serviços",
             "O Prometheus (porta 9090) coleta e guarda as métricas; o node exporter (porta 9100) é quem mede a própria máquina. Esperado: dois "
             "active e as duas portas escutando.", r"""
sudo apt update
sudo apt install -y prometheus prometheus-node-exporter curl
systemctl is-active prometheus prometheus-node-exporter
ss -tln | grep -E ':(9090|9100)'
""", "instalei o Prometheus e o node exporter"),
            ("Abrir a página e ver os alvos",
             "No navegador do seu PC, abra a página (veja o endereço em “O que você precisa”). Se você ligou o ufw no laboratório 10, libere a "
             "porta para o seu PC: sudo ufw allow from 192.168.56.1 to any port 9090 proto tcp (pelo redirecionamento NAT, o endereço de origem "
             "seria 10.0.2.2). Em Status > Targets, os dois alvos (prometheus e node) devem estar UP.", "",
             "abri a página do Prometheus e conferi que os alvos estão no ar"),
            ("Fazer consultas em PromQL",
             "Cole uma consulta por vez na caixa de busca da página (não no terminal) e clique em Execute (a aba Graph desenha o gráfico). "
             "São, na ordem: os alvos no ar (1 = no ar), o uso de CPU em %, a memória usada em % e a fração livre do disco. Anote o que cada uma mostra.",
             r"""
up
100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[2m])) * 100)
100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)
node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"}
""", "fiz consultas em PromQL de CPU, memória e disco"),
            ("Escrever as regras de alerta",
             "Na srv-lab. Duas regras: ServidorForaDoAr dispara se o node exporter ficar 30 segundos sem responder; DiscoQuaseCheio dispara se "
             "sobrar menos de 20% no disco por 1 minuto.", r"""
sudo tee /etc/prometheus/alertas_lab.yml > /dev/null <<'EOF'
groups:
  - name: lab
    rules:
      - alert: ServidorForaDoAr
        expr: up{job="node"} == 0
        for: 30s
        labels:
          severity: critical
        annotations:
          summary: "O node exporter parou de responder"
      - alert: DiscoQuaseCheio
        expr: node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"} < 0.20
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "Menos de 20% livres no disco"
EOF
""", ""),
            ("Carregar as regras no Prometheus",
             "Na srv-lab. Guarda uma cópia da configuração original, escreve uma configuração simples que aponta para o arquivo de regras e confere a "
             "sintaxe com o promtool antes de reiniciar. Esperado: SUCCESS (1 rule files found, 2 rules found) e, no fim, active e a lista de alertas "
             "vazia. Na página, a aba Alerts mostra as duas regras em verde.", r"""
sudo cp /etc/prometheus/prometheus.yml /etc/prometheus/prometheus.yml.original
sudo tee /etc/prometheus/prometheus.yml > /dev/null <<'EOF'
global:
  scrape_interval: 15s
  evaluation_interval: 15s

rule_files:
  - /etc/prometheus/alertas_lab.yml

scrape_configs:
  - job_name: prometheus
    static_configs:
      - targets: ['localhost:9090']
  - job_name: node
    static_configs:
      - targets: ['localhost:9100']
EOF
promtool check config /etc/prometheus/prometheus.yml
sudo systemctl restart prometheus
sleep 3
systemctl is-active prometheus
curl -s http://localhost:9090/api/v1/alerts
""", "escrevi regras de alerta e carreguei no Prometheus"),
            ("Provocar um alerta de propósito",
             "Na srv-lab, pare o node exporter e espere um minuto e meio. O alerta passa por Pending e vira Firing (na aba Alerts da página, ou no "
             "JSON que o curl mostra: state firing). Guarde o print.", r"""
sudo systemctl stop prometheus-node-exporter
sleep 80
curl -s http://localhost:9090/api/v1/alerts
""", "provoquei um alerta parando o node exporter e vi o alerta disparar"),
            ("Resolver e conferir que voltou ao normal",
             "Religue o node exporter. Em cerca de 40 segundos o alerta some (a lista fica vazia) e o alvo node volta a UP.", r"""
sudo systemctl start prometheus-node-exporter
sleep 40
curl -s http://localhost:9090/api/v1/alerts
systemctl is-active prometheus-node-exporter
""", ""),
            ("Escrever o runbook",
             "Um runbook diz, para cada alerta, o que ele significa e o que fazer primeiro. Crie runbook.md no seu computador com uma tabela de 3 "
             "colunas: Alerta, O que significa, Primeira ação. Exemplo da primeira linha: ServidorForaDoAr, o node exporter não responde (serviço "
             "parado, máquina ou rede fora), conferir com systemctl status prometheus-node-exporter e, se estiver parado, iniciar com sudo systemctl "
             "start prometheus-node-exporter. Escreva a linha do DiscoQuaseCheio com as suas palavras (dica: du -sh * mostra o que ocupa espaço).",
             "", "escrevi um runbook com o que fazer em cada alerta"),
        ],
        provar=("Print de Status > Targets com os dois alvos UP.", "Print do alerta ServidorForaDoAr em Firing (ou o JSON do curl com state firing).",
                "O runbook.md com as duas linhas."),
        repositorio="lab-12-monitoramento-prometheus",
        commitar=("prometheus.yml e alertas_lab.yml (não têm senha).", "runbook.md: o que fazer em cada alerta.",
                  "README.md com as consultas PromQL que você usou, os prints e a seção Próximos passos, dizendo o que você NÃO fez: Alertmanager para "
                  "avisar por e-mail ou chat e Grafana para os gráficos.", "evidencias.md com os prints."),
        ferramentas=("Prometheus [preencha: versão]", "Node exporter [preencha: versão]", "Ubuntu Server [preencha: versão]"),
        situacao="Eu queria saber de um problema no servidor antes de alguém reclamar, então montei um monitoramento com alertas numa máquina "
                 "virtual.",
        resultado="O Prometheus passou a medir CPU, memória e disco do servidor e disparou o alerta ServidorForaDoAr em [preencha: quanto tempo "
                  "levou] depois de eu parar o serviço de propósito. Também escrevi um runbook com o que fazer em cada alerta.",
        aprendi="Aprendi a diferença entre métrica e alerta, que o alerta tem um tempo de espera (for) para não disparar à toa e que um alerta "
                "sem runbook de pouco ajuda. [preencha: um erro que apareceu e como você resolveu]"),
)
_POR_ID = {lab.id: lab for lab in LABORATORIOS}


def laboratorio(lab_id):
    if not isinstance(lab_id, str) or lab_id not in _POR_ID:
        raise ValueError(f"laboratório desconhecido: {str(lab_id)[:40]}")
    return _POR_ID[lab_id]


def passo(lab, passo_id):
    achado = next((p for p in lab.passos if p.id == passo_id), None) if isinstance(passo_id, str) else None
    if achado is None:
        raise ValueError(f"passo desconhecido: {str(passo_id)[:40]}")
    return achado


# --- Progresso (marcas e dia da conclusão no banco do app) ---
def _dia_valido(texto):
    try:
        return date.fromisoformat(texto).isoformat()
    except (TypeError, ValueError):
        return ""


def progresso(lab, marcados, data=""):
    """Função pura: o Estado do laboratório dados os ids marcados (id que não existe no laboratório não conta) e o dia guardado.
    Só um laboratório com todos os passos marcados está concluído, e só então a data vale."""
    marcas = frozenset(p.id for p in lab.passos if p.id in marcados)
    concluido = len(marcas) == len(lab.passos)
    return Estado(len(marcas), len(lab.passos), concluido, _dia_valido(data) if concluido else "", marcas)


def estados():
    """{id do laboratório: Estado}, lido do banco numa consulta só. Valor estranho no banco não conta como marca."""
    guardado = dict(cand_db.meta_com_prefixo(PREFIXO))
    saida = {}
    for lab in LABORATORIOS:
        chave = f"{PREFIXO}{lab.id}:"
        saida[lab.id] = progresso(lab, {p.id for p in lab.passos if guardado.get(chave + p.id) == "1"}, guardado.get(chave + CONCLUIDO, ""))
    return saida


def estado(lab_id):
    return estados()[laboratorio(lab_id).id]


def marcar(lab_id, passo_id, marcado=True, hoje=None):
    """Guarda a marca do passo e devolve o Estado novo. O dia da conclusão é guardado quando o último passo é marcado e apagado se alguém
    desmarca um passo depois. Laboratório ou passo desconhecido levanta ValueError sem gravar nada."""
    lab = laboratorio(lab_id)
    passo(lab, passo_id)
    cand_db.meta_salvar(f"{PREFIXO}{lab.id}:{passo_id}", "1" if marcado else "0")
    atual = estado(lab.id)
    chave = f"{PREFIXO}{lab.id}:{CONCLUIDO}"
    # shortcut: guarda só o dia em que o último passo foi marcado, não o de cada passo; guardar a data de cada um se alguém quiser uma linha do tempo
    if atual.concluido and not atual.data:
        cand_db.meta_salvar(chave, (hoje or date.today()).isoformat())
        atual = estado(lab.id)
    elif not atual.concluido and cand_db.meta_obter(chave):
        cand_db.meta_salvar(chave, "")
    return atual


def resumo():
    """(laboratórios concluídos, passos feitos, passos no total), somando os 12."""
    todos = estados().values()
    return sum(e.concluido for e in todos), sum(e.feitos for e in todos), sum(e.total for e in todos)


def dia_br(iso, com_ano=False):
    return date.fromisoformat(iso).strftime("%d/%m/%Y" if com_ano else "%d/%m")


def marcador(est):
    return "✔" if est.concluido else "●" if est.feitos else "○"


def rotulo_progresso(est):
    """'3 de 9 passos' ou, com todos os passos marcados, '✔ Concluído em 28/12 · 9 de 9 passos'."""
    if est.concluido:
        return "✔ Concluído" + (f" em {dia_br(est.data)}" if est.data else "") + f" · {est.feitos} de {est.total} passos"
    return f"{est.feitos} de {est.total} passos"


# --- Textos para o GitHub e para a entrevista: só o que está marcado como feito ---


def _acoes(lab, est):
    return [p.acao for p in lab.passos if p.id in est.marcados and p.acao]


def texto_readme(lab, est):
    """Esqueleto de README.md. O que você fez vem só dos passos marcados; o que só você sabe fica com [preencha]."""
    if est.concluido:
        situacao = "Concluí este laboratório" + (f" em {dia_br(est.data, True)}." if est.data else ".")
    else:
        situacao = f"Em andamento: {est.feitos} de {est.total} passos feitos."
    feitas = "\n".join(f"- {a[0].upper()}{a[1:]}" for a in _acoes(lab, est))
    provas = "\n".join(f"- {PREENCHA} Cole aqui o print ou a saída: {p[0].lower()}{p[1:]}" for p in lab.provar)
    return "\n\n".join([f"# Laboratório: {lab.titulo}", lab.objetivo,
                        "> Projeto de estudo feito no meu computador pessoal, em ambiente de teste. Nada foi feito em equipamento de trabalho nem de empresa.",
                        "## Situação", situacao, "## O que eu usei", "\n".join(f"- {f}" for f in lab.ferramentas),
                        "## O que eu fiz", feitas or f"{PREENCHA} Escreva em poucas linhas o que você fez.", "## Como provar que funciona", provas,
                        "## Problemas que apareceram e como resolvi", f"{PREENCHA} Conte pelo menos um erro de verdade e como você resolveu.",
                        "## O que aprendi", f"{PREENCHA} Escreva com as suas palavras.", "## Próximos passos",
                        f"{PREENCHA} O que você quer melhorar ou estudar depois."]) + "\n"


def texto_entrevista(lab, est):
    """Resposta de entrevista em 4 frases (situação, o que fiz, resultado, o que aprendi). Resultado e aprendizado só vêm prontos com o laboratório
    concluído; antes disso ficam com [preencha], e o que você fez cita só os passos marcados."""
    if est.concluido:
        status = f"Concluí em {dia_br(est.data)}." if est.data else "Concluí."
    else:
        status = f"Em andamento ({est.feitos} de {est.total} passos): conte só o que você já fez."
    acoes = _acoes(lab, est)
    fiz = ("Eu " + (acoes[0] if len(acoes) == 1 else ", ".join(acoes[:-1]) + " e " + acoes[-1]) + ".") if acoes else f"{PREENCHA} Diga o que você fez, com os seus verbos."
    resultado = lab.resultado if est.concluido else f"{PREENCHA} Escreva o resultado só depois de terminar o laboratório."
    aprendi = lab.aprendi if est.concluido else f"{PREENCHA} Escreva o que você já aprendeu até aqui."
    return (f"Laboratório: {lab.titulo}. {status}\n\nSituação: {lab.situacao}\nO que fiz: {fiz}\nResultado: {resultado}\nO que aprendi: {aprendi}\n")


def readme_do(lab_id):
    return texto_readme(laboratorio(lab_id), estado(lab_id))


def entrevista_do(lab_id):
    return texto_entrevista(laboratorio(lab_id), estado(lab_id))
