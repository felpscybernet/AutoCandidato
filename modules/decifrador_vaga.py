"""Decifrador de vaga de TI: você cola o texto de um anúncio e o app explica, em português simples, o que ele quer dizer e onde prestar atenção:
o nível provável e os anos de experiência pedidos; as siglas e tecnologias que aparecem (o que é e uma dica de estudo ou de laboratório para mostrar
que conhece); o que é obrigatório e o que é desejável; contrato, salário, benefícios, jornada e local; os sinais de alerta (cada um com a frase do
anúncio, o motivo e o que perguntar); as perguntas para fazer ao recrutador; e, se você colar o currículo, as tecnologias do anúncio que ele não cita.
Tudo local, sem IA e sem internet. O texto colado (anúncio e currículo) só existe na memória durante a conta: nunca vai para o banco nem para arquivo.
Sinal de alerta é motivo para perguntar, não prova de que a vaga é ruim."""
import re
import unicodedata
from bisect import bisect_right
from collections import namedtuple

import modules.condicoes_vaga as condicoes_vaga
import modules.filtro_golpe as filtro_golpe
from .utils import remover_acentos

MAX_TEXTO = 8000  # Letras do anúncio que o app lê; o que passar disso fica de fora
MAX_CURRICULO = 20000
MINIMO_TEXTO = 40
MINIMO_CURRICULO = 30
MAX_FRASE = 200  # Letras de uma frase do anúncio mostrada na tela
MAX_TERMOS = 40  # shortcut: a tela explica os 40 primeiros termos (um anúncio de TI raramente passa de 25); subir se alguém pedir
MAX_ITENS = 12  # Itens de cada lista de requisitos na tela
MAX_PERGUNTAS = 8
NAO_INFORMADO = condicoes_vaga.NAO_INFORMADO
AVISO_NEUTRO = "É um sinal para perguntar, não uma prova."
GRAVE, ATENCAO, DUVIDA = "🚨", "⚠", "❓"  # O ícone abre o texto de cada alerta (a janela pinta pela cor dele)

Termo = namedtuple("Termo", "nome o_que_e como_mostrar")
Nivel = namedtuple("Nivel", "chave nome descricao frase outros inferido")
Anos = namedtuple("Anos", "valor frase so_desejavel")
Requisitos = namedtuple("Requisitos", "obrigatorio desejavel sem_marcacao")
Alerta = namedtuple("Alerta", "id gravidade titulo frase motivo pergunta")
Resultado = namedtuple("Resultado", "total lidas nivel anos aviso_anos termos requisitos condicoes ausentes alertas perguntas faltam curriculo_curto")


class ErroDecifrador(ValueError):
    """Texto que não dá para decifrar (vazio ou curto demais); a mensagem já vem em português simples."""


# --- O dicionário: (nome, padrão sobre o texto SEM acento e em minúsculas, o que é, como mostrar que conhece) ---
# Cada dica é um estudo ou um laboratório que a pessoa faz: nunca "diga que sabe". A explicação é própria deste módulo.
# shortcut: conteúdo fixo no código (uns 160 termos); revisar quando uma ferramenta mudar de nome ou de oferta gratuita
_DICIONARIO = (
    # Atendimento e suporte
    ("ITIL", r"\bitil\b",
     "Conjunto de boas práticas para organizar o atendimento de TI: chamado, incidente, problema e mudança.",
     "Estude o resumo do ITIL 4 e explique, com um exemplo seu, a diferença entre incidente e problema."),
    ("ITSM", r"\bitsm\b|gerenciamento de servicos de ti|gestao de servicos de ti",
     "Jeito de tratar a TI como um serviço para o resto da empresa: atender pedidos, resolver incidentes e controlar mudanças.",
     "Desenhe o caminho de um pedido (abrir, classificar, resolver, fechar) e explique o que muda quando o prazo é de 4 horas ou de 3 dias."),
    ("SLA", r"\bslas?\b|acordos? de nivel de servico",
     "Prazo combinado para responder e resolver um chamado, de acordo com a prioridade dele.",
     "Monte uma tabela com 3 prioridades e os prazos de resposta e de solução, e treine explicar qual chamado você atende primeiro."),
    ("Help desk", r"\bhelp ?desk\b",
     "Central que recebe os pedidos de ajuda dos usuários (chamados) e resolve os problemas do dia a dia.",
     "Abra um chamado de mentira, registre o passo a passo da solução e feche com uma explicação clara para o usuário."),
    ("Service desk", r"\bservice ?desk\b",
     "Parecido com o help desk, mas com visão de serviço: atende pedidos e problemas seguindo processos como o do ITIL.",
     "Leia a diferença entre help desk e service desk e prepare uma frase curta para explicar na entrevista."),
    ("Suporte técnico", r"\bsuporte (?:tecnico|ao usuario|aos usuarios|a usuarios|de ti|de informatica|presencial|remoto)\b|\banalista de suporte\b|\btecnico de suporte\b",
     "Ajudar os funcionários com computador, sistema, impressora, rede e senha, no dia a dia.",
     "Liste os 10 problemas mais comuns do usuário (senha, impressora, lentidão, e-mail...) e escreva a solução de cada um em 3 passos."),
    ("Suporte N1, N2 e N3", r"\bn[123]\b|\bnivel (?:[123]|i{1,3})\b|\b[123][ºo°]? ?nivel\b",
     "Divisão do suporte em níveis: o N1 atende e resolve o básico, o N2 resolve o que é mais técnico e o N3 cuida dos problemas difíceis e da infraestrutura.",
     "Treine os Cenários de suporte do app e prepare 3 exemplos de chamado, um por nível, explicando quando você resolve e quando escala."),
    ("Chamados (tickets)", r"\bchamados?\b|\btickets?\b",
     "Cada pedido ou problema de um usuário registrado no sistema, com prazo, responsável e histórico.",
     "Num sistema de testes, abra e resolva 5 chamados e escreva em cada um o que você fez, para outra pessoa entender depois."),
    ("GLPI", r"\bglpi\b",
     "Programa gratuito, muito usado no Brasil, para controlar chamados e o inventário de equipamentos.",
     "Instale o GLPI numa máquina virtual, cadastre 5 computadores e abra, atribua e feche um chamado."),
    ("Zendesk", r"\bzendesk\b",
     "Plataforma paga de atendimento que reúne e-mail, chat e telefone em chamados.",
     "Abra a conta de teste, configure um e-mail de suporte e responda a 3 chamados de mentira."),
    ("Jira", r"\bjira\b|\bconfluence\b",
     "Sistema para controlar as tarefas e os chamados de uma equipe; o Confluence, da mesma empresa, guarda a documentação.",
     "Crie um projeto gratuito no Jira com um quadro e 5 tarefas e escreva uma página de documentação no Confluence."),
    ("Acesso remoto (AnyDesk, TeamViewer)", r"\banydesk\b|\bteamviewer\b|acesso remoto|\bvnc\b",
     "Programas que deixam o técnico ver e controlar o computador do usuário à distância, com a permissão dele.",
     "Instale um deles em duas máquinas suas e treine pedir a autorização, resolver o problema e encerrar a sessão avisando o usuário."),
    ("RDP (Área de Trabalho Remota)", r"\brdp\b|area de trabalho remota|remote desktop|\bmstsc\b",
     "Recurso do Windows para entrar em outro computador ou servidor pela rede e usá-lo como se estivesse na frente dele.",
     "Habilite o RDP numa máquina virtual, conecte de outra e limite no firewall quem pode entrar."),
    ("Windows", r"\bwindows\b(?! server)",
     "Sistema operacional da Microsoft, usado na maioria dos computadores das empresas.",
     "Instale o Windows 10 ou 11 numa máquina virtual, crie usuários, instale impressora e programas e resolva 5 problemas comuns."),
    ("Windows Server", r"\bwindows server\b|\bwin ?server\b",
     "Versão do Windows para servidores: oferece domínio, arquivos, impressão e outros serviços para toda a empresa.",
     "Instale a versão de avaliação do Windows Server numa máquina virtual e configure o AD, o DNS e uma pasta compartilhada com permissões."),
    ("Linux (Ubuntu, Debian, Red Hat)", r"\blinux\b|\bubuntu\b|\bdebian\b|\bcentos\b|\bred ?hat\b|\brhel\b",
     "Sistema operacional livre, muito usado em servidores e na nuvem, no qual se trabalha bastante pelo terminal.",
     "Instale o Ubuntu Server numa máquina virtual e pratique 20 comandos (arquivos, permissões, usuários, serviços e logs); a Cola de comandos do app ajuda."),
    ("macOS", r"\bmacos\b|\bmac os\b|\bmacbooks?\b|\bimacs?\b",
     "Sistema dos computadores da Apple; aparece em vagas de suporte que atendem designers e desenvolvedores.",
     "Leia o guia de suporte da Apple e pratique num Mac emprestado as tarefas básicas: contas, backup (Time Machine) e Wi-Fi."),
    ("Pacote Office", r"\bpacote office\b|\bmicrosoft office\b|\bms ?office\b",
     "Conjunto de programas de escritório da Microsoft: Word (texto), Excel (planilha), PowerPoint (apresentação) e Outlook (e-mail).",
     "Resolva 5 problemas típicos: macro bloqueada, arquivo que não abre, assinatura do e-mail, impressão cortada e licença expirada."),
    ("Excel", r"\bexcel\b",
     "Programa de planilhas da Microsoft; em TI serve para relatórios, controle de equipamentos e análise de dados.",
     "Monte uma planilha de inventário de equipamentos e use filtro, tabela dinâmica e PROCV para responder a 5 perguntas."),
    ("Microsoft 365 (Office 365)", r"\bmicrosoft 365\b|\boffice 365\b|\bm365\b|\bo365\b|\bms 365\b",
     "Pacote em nuvem da Microsoft: e-mail (Exchange), Teams, OneDrive, SharePoint e os programas do Office, com administração central.",
     "Use o teste gratuito do Microsoft 365 e pratique criar usuários, licenças, caixas de e-mail e grupos no painel de administração."),
    ("Outlook e Exchange", r"\boutlook\b|\bexchange\b",
     "O Exchange é o servidor de e-mail e agenda da Microsoft; o Outlook é o programa para ler e enviar os e-mails.",
     "Pratique configurar uma conta no Outlook, criar regras e assinatura e resolver o erro de caixa de e-mail cheia."),
    ("Microsoft Teams", r"\bmicrosoft teams\b|\bms teams\b|\bteams\b",
     "Programa da Microsoft para reuniões, conversas e arquivos em equipe.",
     "Crie um time com canais e uma reunião de teste e resolva problemas de áudio, câmera e compartilhamento de tela."),
    ("Google Workspace", r"\bgoogle workspace\b|\bg ?suite\b",
     "Pacote de e-mail, agenda, documentos e reuniões do Google para empresas, administrado por um painel central.",
     "Use o período de teste para criar usuários e grupos e definir regras de compartilhamento de arquivos."),
    ("SharePoint e OneDrive", r"\bsharepoint\b|\bonedrive\b",
     "Serviços da Microsoft para guardar e compartilhar arquivos da empresa na nuvem, com permissões por pessoa e por grupo.",
     "No teste do Microsoft 365, crie um site, uma biblioteca de documentos e dê permissão só de leitura a um usuário."),
    ("Impressoras", r"\bimpressoras?\b|\bplotters?\b|\bmultifuncionais?\b",
     "Instalar, configurar e consertar impressoras, scanners e outros equipamentos ligados ao computador.",
     "Instale uma impressora de rede por IP, resolva fila travada e driver errado e anote o passo a passo."),
    ("Hardware e manutenção de computadores", r"\bhardware\b|manutencao de (?:computadores|micros|notebooks|equipamentos)|montagem de (?:computadores|micros)",
     "Trocar peças, montar e consertar computadores e notebooks (memória, disco, fonte, placa).",
     "Monte e desmonte um computador, teste memória e disco e anote como você descobre qual peça está com defeito."),
    ("Formatação e instalação de sistema", r"\bformatacao\b|\bformatar\b|instalacao de (?:sistemas? operacionais?|windows|softwares?|programas)|\breinstalacao\b",
     "Apagar o computador e instalar o sistema do zero, com drivers e programas, deixando-o pronto para o usuário.",
     "Crie um pendrive de instalação, instale o Windows numa máquina virtual e prepare a sua lista de programas e drivers."),
    ("Backup", r"\bbackups?\b",
     "Cópia de segurança dos dados, para recuperar arquivos perdidos, apagados ou sequestrados.",
     "Monte um backup automático de uma pasta, teste a restauração em outra máquina e explique a regra 3-2-1."),
    ("Cabeamento estruturado", r"\bcabeamento\b|\bcrimpag\w+|\bcrimpar\b|\bpatch ?panel\b|\brj-?45\b|\bfibra optica\b",
     "Passar e organizar os cabos de rede do prédio, com tomadas, patch panel e conectores RJ-45.",
     "Aprenda o padrão T568B, faça 2 cabos de rede e teste com um testador de cabos."),
    ("Inglês", r"\bingles\b|\benglish\b",
     "Inglês técnico: ler documentação e mensagens de erro e, em algumas vagas, falar em reuniões.",
     "Leia a documentação de uma ferramenta em inglês e treine as frases de entrevista na função Inglês para TI do app."),
    # Redes
    ("TCP/IP", r"\btcp ?/? ?ip\b|\btcp\b|\budp\b",
     "Conjunto de regras que os computadores usam para conversar pela rede e pela internet, com endereço IP, máscara e portas.",
     "Use o Wireshark para ver uma conexão TCP abrir e explique o que é IP, máscara e porta com um exemplo."),
    ("IP e sub-redes", r"\bsub-?redes?\b|\bsubnet\w*|\bcidr\b|\bipv[46]\b|enderecamento ip|mascara de (?:sub-?)?rede|\bvlsm\b",
     "Como os endereços da rede são numerados e divididos: IPv4, IPv6, máscara e sub-rede.",
     "Treine as contas de sub-rede na Calculadora de redes do app até acertar 10 seguidas."),
    ("DNS", r"\bdns\b",
     "Serviço que traduz nomes (como o de um site) em endereços IP; sem ele, quase nada abre pelo nome.",
     "No laboratório, instale o DNS no Windows Server, crie um registro e teste com o nslookup."),
    ("DHCP", r"\bdhcp\b",
     "Serviço que entrega endereço IP automaticamente aos computadores que entram na rede.",
     "Configure um escopo DHCP numa máquina virtual, conecte um cliente e veja o IP chegar; depois crie uma reserva."),
    ("VPN", r"\bvpns?\b",
     "Conexão protegida pela internet que liga o usuário (ou uma filial) à rede da empresa.",
     "Monte uma VPN simples (WireGuard ou OpenVPN) entre duas máquinas virtuais e teste o acesso a uma pasta."),
    ("VLAN", r"\bvlans?\b",
     "Divisão de uma mesma rede física em redes separadas (por setor, por exemplo), para organizar e proteger.",
     "No Packet Tracer, simule duas VLANs num switch e confira que só se falam por um roteador."),
    ("Cisco", r"\bcisco\b",
     "Fabricante de roteadores e switches muito usados em empresas; aparece em vagas de redes.",
     "Faça um curso inicial de redes da Cisco Networking Academy e use o Packet Tracer nos exercícios."),
    ("CCNA", r"\bccna\b|\bccnp\b|\bccent\b",
     "Certificação de redes da Cisco, de nível inicial, muito pedida em vagas de redes.",
     "Estude o roteiro do CCNA (endereçamento, switching, roteamento) com laboratórios no Packet Tracer; eles já servem de prova prática."),
    ("Switches e roteadores", r"\bswitch(?:es)?\b|\broteadores?\b|\brouters?\b",
     "Equipamentos que ligam e direcionam o tráfego da rede: o switch liga os computadores e o roteador liga redes diferentes.",
     "Monte no Packet Tracer uma rede com 1 roteador, 2 switches e 4 computadores e faça todos se comunicarem."),
    ("Wi-Fi", r"\bwi-?fi\b|\bwireless\b|\bredes? sem fio\b|\baccess point\b|\bpontos? de acesso\b",
     "Rede sem fio: o técnico instala os pontos de acesso, escolhe canais e resolve sinal fraco e quedas.",
     "Faça o mapa de sinal de uma casa com um aplicativo de análise de Wi-Fi e proponha onde ficam os pontos de acesso."),
    ("Firewall", r"\bfirewalls?\b",
     "Barreira que decide o que pode entrar e sair da rede, com regras por endereço, porta e serviço.",
     "Instale o pfSense numa máquina virtual e crie 3 regras: liberar a web, bloquear um site e permitir um único computador no RDP."),
    ("Fortinet (FortiGate)", r"\bfortinet\b|\bfortigate\b|\bfortios\b",
     "Marca de firewall muito usada em empresas brasileiras.",
     "Faça os cursos iniciais gratuitos da Fortinet (série NSE) e estude os conceitos de firewall e VPN."),
    ("pfSense", r"\bpfsense\b|\bopnsense\b",
     "Programa livre que transforma um computador em firewall e roteador, com VPN e controle de acesso.",
     "Instale numa máquina virtual com 2 placas de rede e configure LAN, WAN, DHCP e uma regra de bloqueio."),
    ("Proxy", r"\bproxy\b|\bsquid\b",
     "Servidor que fica no meio do caminho entre os usuários e a internet para filtrar sites e guardar o histórico.",
     "Instale o Squid numa máquina virtual e bloqueie um site de teste para um computador cliente."),
    ("VoIP e PABX", r"\bvoip\b|telefonia ip|\bpabx\b|\bpbx\b|\basterisk\b|\bfreepbx\b|\bramais?\b",
     "Telefonia pela rede de dados: ramais, centrais telefônicas (PABX) e ligações pela internet.",
     "Instale o Asterisk (ou o FreePBX) numa máquina virtual, crie 2 ramais com um softphone e faça uma ligação entre eles."),
    ("CFTV", r"\bcftv\b|circuito fechado|\bcameras? de seguranca\b|\bdvr\b|\bnvr\b",
     "Sistema de câmeras de segurança: câmeras, gravador (DVR ou NVR), cabeamento e acesso remoto às imagens.",
     "Aprenda a diferença entre câmera analógica e IP, configure um gravador (ou um simulador) e acesse as imagens pelo celular."),
    ("SNMP", r"\bsnmp\b",
     "Protocolo que deixa o sistema de monitoramento perguntar aos equipamentos (switches, impressoras) como eles estão.",
     "Ative o SNMP num Linux de teste e consulte com o snmpwalk; depois veja os mesmos dados no Zabbix."),
    ("Roteamento (OSPF, BGP)", r"\bospf\b|\bbgp\b|\beigrp\b|\broteamento\b",
     "Protocolos que fazem os roteadores aprenderem sozinhos o melhor caminho entre as redes.",
     "Simule OSPF no Packet Tracer com 3 roteadores e explique o caminho que um pacote faz."),
    ("Redes LAN e WAN", r"\bredes? de computadores\b|\blan\b|\bwan\b|\bredes? corporativas?\b|\bredes? locais\b",
     "Redes locais (LAN, dentro do prédio) e redes amplas (WAN, ligando prédios ou cidades).",
     "Desenhe a rede de uma empresa pequena com 2 filiais e mostre, no desenho, o que é LAN, o que é WAN e onde passa a VPN."),
    ("Wireshark", r"\bwireshark\b|\btcpdump\b",
     "Programa que “escuta” o tráfego da rede e mostra cada pacote, para entender e achar problemas.",
     "Capture a sua própria navegação, filtre por dns e http e explique o que cada linha mostra."),
    # Infraestrutura, servidores e nuvem
    ("Active Directory (AD)", r"\bactive directory\b|(?<!azure )\bad\b(?! hoc)|\bad ds\b",
     "Serviço da Microsoft que guarda os usuários, computadores e permissões da empresa e controla quem entra onde.",
     "Instale o AD no Windows Server de teste, crie usuários, grupos e unidades organizacionais e coloque um cliente no domínio."),
    ("GPO (diretivas de grupo)", r"\bgpos?\b|diretivas? de grupo|group policy",
     "Regras que o Active Directory aplica de uma vez a muitos computadores (papel de parede, bloqueios, programas, senhas).",
     "No seu AD de teste, crie uma GPO que bloqueia o painel de controle para um grupo e confira com o gpresult."),
    ("LDAP", r"\bldaps?\b",
     "Protocolo para consultar o “catálogo” de usuários e computadores de uma rede; o Active Directory usa LDAP.",
     "Consulte o seu AD de teste com uma ferramenta de LDAP e liste os usuários de um grupo."),
    ("PowerShell", r"\bpowershell\b",
     "Linha de comando e linguagem de automação do Windows, para fazer em segundos o que levaria horas no mouse.",
     "Escreva 3 scripts: listar usuários do AD, achar arquivos grandes e reiniciar um serviço; guarde-os no GitHub."),
    ("Shell script (Bash)", r"\bbash\b|\bshell ?scripts?\b|\bshell\b",
     "Programas simples escritos no terminal do Linux para automatizar tarefas repetidas.",
     "Crie um script que faz o backup de uma pasta com a data no nome e rode todo dia pelo cron."),
    ("Virtualização (VMware, Hyper-V)", r"\bvirtualizacao\b|\bvmware\b|\bhyper-?v\b|\bvirtualbox\b|\bproxmox\b|\bkvm\b|\besxi\b|\bvsphere\b|\bvcenter\b|\bmaquinas? virtuais?\b",
     "Rodar vários “computadores de mentira” (máquinas virtuais) dentro de um servidor físico.",
     "Instale o VirtualBox, crie 2 máquinas virtuais ligadas entre si e faça um snapshot antes de mexer em algo."),
    ("VDI (desktop virtual)", r"\bvdi\b|desktops? virtuais?|\bcitrix\b|\bavd\b|\bwindows virtual desktop\b",
     "Computador do usuário que roda dentro de um servidor e é acessado de qualquer lugar, sem guardar dados no equipamento.",
     "Entenda a diferença entre VDI e RDP e monte um servidor de área de trabalho remota no laboratório."),
    ("Docker", r"\bdocker\b|\bcont[ae]ineres?\b",
     "Programa que empacota um sistema e tudo de que ele precisa em “contêineres”, para rodar igual em qualquer máquina.",
     "Suba um site e um banco em contêineres com o docker compose e publique a imagem no Docker Hub."),
    ("Kubernetes", r"\bkubernetes\b|\bk8s\b|\bopenshift\b",
     "Sistema que organiza e mantém muitos contêineres no ar, repondo os que caem.",
     "Use o minikube ou o kind no seu PC, publique uma aplicação com 3 réplicas, derrube uma e veja ela voltar."),
    ("Veeam (backup corporativo)", r"\bveeam\b|\bbacula\b|\bacronis\b",
     "Programas de backup para servidores e máquinas virtuais, com agendamento e teste de restauração.",
     "Instale a versão gratuita do Veeam num laboratório, faça o backup de uma máquina virtual e restaure em outra."),
    ("RAID", r"\braid\b",
     "Junção de vários discos para ganhar velocidade ou segurança: se um disco quebra, os dados podem continuar.",
     "Monte um RAID 1 e um RAID 5 por software no Linux (mdadm) numa máquina virtual e simule a falha de um disco."),
    ("Storage (NAS, SAN)", r"\bstorages?\b|\bsynology\b|\bqnap\b|\bsan\b|\bnetapp\b",
     "Equipamento ou rede dedicada a guardar os arquivos e os discos dos servidores da empresa.",
     "Monte um servidor de arquivos simples com o TrueNAS ou o OpenMediaVault numa máquina virtual e compartilhe uma pasta."),
    ("Zabbix", r"\bzabbix\b",
     "Sistema gratuito que vigia servidores, redes e serviços e dá alerta quando algo cai ou fica lento.",
     "Instale o Zabbix numa máquina virtual, monitore 2 máquinas e crie um alerta de disco cheio."),
    ("Grafana", r"\bgrafana\b",
     "Programa que desenha gráficos e painéis com dados de monitoramento ou de bancos de dados.",
     "Conecte o Grafana a um Prometheus (ou a um banco de teste) e monte um painel com 3 gráficos."),
    ("Prometheus", r"\bprometheus\b",
     "Sistema que coleta números (métricas) de servidores e aplicações para acompanhar o desempenho e disparar alertas.",
     "Rode o Prometheus com o node_exporter e acompanhe o uso de CPU e memória do seu computador."),
    ("Nagios", r"\bnagios\b",
     "Programa clássico de monitoramento de servidores e serviços, com alertas por e-mail.",
     "Instale o Nagios Core numa máquina virtual e monitore o ping e a porta de um serviço."),
    ("PRTG", r"\bprtg\b",
     "Programa de monitoramento fácil de usar, que mostra o estado da rede em painéis; tem versão gratuita limitada.",
     "Instale a versão gratuita e monitore 5 sensores: ping, disco, CPU, impressora e site."),
    ("NOC (central de operações de rede)", r"\bnoc\b",
     "Sala (ou equipe) que vigia a rede e os serviços 24 horas e abre o chamado quando algo cai.",
     "Monte um painel simples de monitoramento e treine descrever um alarme: o que caiu, desde quando e quem é afetado."),
    ("Nuvem (cloud)", r"\bcloud\b|\bnuvem\b|computacao em nuvem",
     "Usar servidores e serviços de empresas como Amazon, Microsoft e Google pela internet, pagando pelo uso.",
     "Crie uma conta gratuita num provedor, suba uma máquina pequena, abra a porta do site e desligue tudo no fim para não gerar custo."),
    ("AWS", r"\baws\b|amazon web services|\bec2\b|\bs3\b",
     "Serviços de nuvem da Amazon: servidores (EC2), arquivos (S3), bancos de dados e muito mais.",
     "Use a camada gratuita: suba uma máquina EC2, crie um bucket S3 e configure um alerta de custo."),
    ("Azure", r"\bazure\b",
     "Nuvem da Microsoft, muito usada por empresas que já têm Windows, Active Directory e Microsoft 365.",
     "Faça o roteiro gratuito de fundamentos do Azure no Microsoft Learn e crie uma máquina virtual na conta de teste."),
    ("Google Cloud (GCP)", r"\bgcp\b|google cloud",
     "Nuvem do Google, forte em dados, contêineres e inteligência artificial.",
     "Use os créditos gratuitos para criar uma máquina virtual e um bucket e estude o roteiro de fundamentos do Google Cloud Skills Boost."),
    ("Terraform", r"\bterraform\b",
     "Ferramenta que cria servidores e redes na nuvem a partir de arquivos de texto (infraestrutura como código).",
     "Escreva um arquivo que cria uma máquina numa conta de teste e destrua tudo com um comando (terraform destroy)."),
    ("Ansible", r"\bansible\b",
     "Ferramenta que configura vários servidores de uma vez, a partir de uma receita escrita em YAML.",
     "Escreva um playbook que instala o Nginx em 2 máquinas virtuais e rode duas vezes para entender o que é idempotente."),
    ("Nginx e Apache", r"\bnginx\b|\bapache\b",
     "Programas que servem sites e aplicações pela internet (servidores web).",
     "Instale o Nginx numa máquina virtual, publique uma página simples e leia o arquivo de log de acessos."),
    ("IIS", r"\biis\b",
     "Servidor web da Microsoft, que vem no Windows Server.",
     "Ative o IIS no Windows Server de teste e publique uma página com HTTPS e um certificado de teste."),
    ("SSH", r"\bssh\b|\bsftp\b",
     "Forma segura de entrar em outro computador ou servidor Linux pelo terminal.",
     "Gere um par de chaves, entre numa máquina virtual por chave (sem senha) e desative o login por senha."),
    ("WSUS", r"\bwsus\b",
     "Servidor da Microsoft que baixa as atualizações do Windows uma vez e as distribui para os computadores da empresa.",
     "Entenda como o WSUS organiza grupos de computadores e aprovações de atualização e pratique no Windows Server do laboratório."),
    ("SCCM (Configuration Manager)", r"\bsccm\b|\bmecm\b|configuration manager",
     "Programa da Microsoft para instalar programas, atualizações e sistemas em centenas de computadores de uma vez.",
     "Estude os conceitos (coleção, aplicativo, implantação) nos tutoriais da Microsoft e, se tiver laboratório, distribua um programa de teste."),
    ("Intune", r"\bintune\b|\bendpoint manager\b",
     "Serviço da Microsoft, na nuvem, para gerenciar e proteger notebooks e celulares da empresa à distância.",
     "Se o teste do Microsoft 365 trouxer o Intune, cadastre um Windows de teste e aplique uma política de senha e de bloqueio de tela."),
    ("MDM (gerenciamento de celulares)", r"\bmdm\b|gerenciamento de dispositivos|\bairwatch\b|\bworkspace one\b",
     "Sistema que controla celulares e notebooks da empresa: instala apps, aplica regras e bloqueia ou apaga o aparelho perdido.",
     "Estude o que um MDM faz (política de senha, apps, bloqueio à distância) e teste o recurso de localizar e bloquear do seu celular."),
    ("Antivírus", r"\bantivirus\b|\bkaspersky\b|\bsophos\b|\bmcafee\b|\bsymantec\b|\btrend micro\b",
     "Programa que procura e remove vírus e outros códigos maliciosos dos computadores.",
     "Use o arquivo de teste EICAR (inofensivo) para ver o antivírus reagir e escreva o passo a passo do que fazer quando ele achar algo."),
    ("EDR e XDR", r"\bedr\b|\bxdr\b|\bcrowdstrike\b|\bsentinelone\b",
     "Antivírus avançado que vigia o comportamento dos computadores e ajuda a investigar e conter ataques.",
     "Leia o que um EDR registra (processos, conexões) e treine descrever, com as suas palavras, como investigar um alerta."),
    ("Infraestrutura de TI", r"\binfraestrutura\b|\binfra\b",
     "Os servidores, a rede e os equipamentos que fazem a TI da empresa funcionar.",
     "Desenhe a infraestrutura de uma empresa de 30 pessoas (rede, servidor, backup, Wi-Fi) e explique cada peça."),
    # Segurança
    ("Segurança da informação", r"seguranca da informacao|\bseginfo\b|\binfosec\b|\bciberseguranca\b|\bcyber ?security\b|seguranca cibernetica",
     "Proteger os dados e os sistemas da empresa contra vazamento, ataque e erro: senhas, acessos, backup e conscientização.",
     "Estude os 3 pilares (confidencialidade, integridade e disponibilidade) e dê um exemplo real de cada um."),
    ("SOC (centro de operações de segurança)", r"\bsoc\b",
     "Equipe e sala que vigiam os alertas de segurança da empresa 24 horas e investigam ataques.",
     "Monte um laboratório com Wazuh ou Security Onion e treine analisar 5 alertas, separando o falso alarme do incidente."),
    ("SIEM (Splunk, Wazuh)", r"\bsiem\b|\bsplunk\b|\bwazuh\b|\bqradar\b",
     "Sistema que junta os registros (logs) de vários equipamentos e gera alertas de segurança.",
     "Instale o Wazuh numa máquina virtual, conecte um agente e veja o alerta de uma tentativa de login errada."),
    ("ISO 27001", r"\biso ?/?(?:iec )?27001\b|\biso ?27002\b",
     "Norma internacional de gestão da segurança da informação: lista os controles que a empresa deve ter.",
     "Leia um resumo da norma, escolha 5 controles (como controle de acesso e backup) e dê um exemplo prático de cada."),
    ("LGPD", r"\blgpd\b|lei geral de protecao de dados",
     "Lei brasileira que protege os dados pessoais: diz quando a empresa pode coletar, usar e guardar.",
     "Leia os guias da ANPD e explique, com um exemplo de suporte, o que é dado pessoal e o que fazer se um dado vazar."),
    ("Pentest (teste de invasão)", r"\bpentest\w*|teste de invasao|\bethical hacking\b|\bhacker etico\b|\bred team\b",
     "Ataque autorizado e controlado para achar falhas antes dos criminosos.",
     "Pratique só em ambientes feitos para isso (TryHackMe, Hack The Box ou DVWA no seu PC) e escreva um relatório de 1 página."),
    ("OWASP", r"\bowasp\b",
     "Organização que mantém a lista das falhas mais comuns em sites e sistemas (o OWASP Top 10).",
     "Leia o OWASP Top 10 e mostre num site de teste (DVWA) um exemplo de falha, como a injeção de SQL, e como corrigir."),
    ("Vulnerabilidades (CVE)", r"\bvulnerabilidades?\b|\bcve\b|\bnessus\b|\bopenvas\b|\bgreenbone\b",
     "Falhas conhecidas nos programas; cada uma tem um código (CVE) e deve ser corrigida com atualizações.",
     "Rode o OpenVAS (Greenbone) num laboratório, leia o relatório e priorize 3 correções explicando o porquê."),
    ("MFA (autenticação em dois fatores)", r"\bmfa\b|\b2fa\b|dois fatores|autenticacao multifator|duplo fator",
     "Pedir mais de uma prova de que você é você (senha e código no celular), para o login não depender só da senha.",
     "Ative em todas as suas contas e configure o MFA numa conta de teste do Microsoft 365 ou do Google Workspace."),
    ("Criptografia (BitLocker, TLS)", r"\bcriptografia\b|\bcriptografad\w+|\bbitlocker\b|\bssl\b|\btls\b|\bpki\b|\bcertificados? digitais?\b",
     "Embaralhar os dados para que só quem tem a chave consiga ler: no disco (BitLocker) e na rede (HTTPS e TLS).",
     "Ative o BitLocker num Windows de teste (ou o VeraCrypt num pendrive vazio) e pratique guardar a chave de recuperação."),
    ("IAM e SSO", r"\biam\b|\bsso\b|gestao de identidades?|single sign-?on|\bentra id\b|\bazure ad\b|\bokta\b",
     "Gerenciar quem a pessoa é e o que ela pode acessar, com um login único para vários sistemas.",
     "Crie usuários e grupos numa conta de teste do Microsoft Entra ID e configure o login único num aplicativo de exemplo."),
    ("Phishing e engenharia social", r"\bphishing\b|engenharia social",
     "Golpes que enganam as pessoas (e-mail ou mensagem falsa) para roubar senha ou dados.",
     "Aprenda a ler o cabeçalho de um e-mail suspeito e monte um mini-treinamento de 5 dicas para usuários."),
    ("COBIT (governança de TI)", r"\bcobit\b|governanca de ti",
     "Modelo de governança de TI: define processos e controles para a TI apoiar o negócio e prestar contas.",
     "Leia um resumo do COBIT e explique, com um exemplo, como se mede se a TI está entregando o que a empresa precisa."),
    # Desenvolvimento
    ("Python", r"\bpython\b",
     "Linguagem de programação fácil de ler, usada em automação, sites, dados e inteligência artificial.",
     "Faça 3 pequenos projetos (um script que organiza arquivos, uma API e uma análise de dados) e publique no GitHub com README."),
    ("Java", r"\bjava\b(?! ?script)",
     "Linguagem de programação muito usada em sistemas grandes de bancos e empresas.",
     "Faça um projeto de cadastro com Spring Boot e banco de dados, com testes, e publique no GitHub."),
    ("JavaScript", r"\bjava ?script\b|(?<![.\w])js\b|\becmascript\b",
     "Linguagem que faz os sites funcionarem no navegador (e também roda em servidores com Node.js).",
     "Monte uma página com formulário e lista que usa uma API pública (CEP ou filmes), só com JavaScript puro."),
    ("TypeScript", r"\btypescript\b",
     "JavaScript com tipos de dados declarados, o que pega muitos erros antes de o programa rodar.",
     "Converta um projeto seu de JavaScript para TypeScript e explique 3 erros que os tipos pegaram."),
    ("C#", r"(?<!\w)c#|\bcsharp\b|\bc sharp\b",
     "Linguagem da Microsoft para sistemas Windows, sites com .NET e jogos com Unity.",
     "Faça uma API de cadastro em .NET com C#, com testes, e publique no GitHub."),
    (".NET", r"(?<!\w)\.net\b|\basp\.net\b|\bdotnet\b",
     "Plataforma da Microsoft para criar sites, APIs e programas, geralmente com C#.",
     "Siga o tutorial oficial de uma API web em .NET e acrescente um banco de dados e testes."),
    ("PHP", r"\bphp\b",
     "Linguagem muito usada em sites e sistemas web, como o WordPress e o Laravel.",
     "Crie um CRUD (cadastrar, listar, editar, apagar) em PHP com MySQL e publique no GitHub."),
    ("Laravel", r"\blaravel\b",
     "Conjunto de ferramentas (framework) em PHP para criar sistemas web com menos trabalho.",
     "Siga o tutorial oficial e monte um sistema de tarefas com login, banco de dados e testes."),
    ("Node.js", r"\bnode\.?js\b|\bnode js\b|\bexpress\.?js\b",
     "Permite rodar JavaScript no servidor, para criar APIs e sistemas.",
     "Crie uma API REST simples com o Express, com rotas de cadastro e consulta, e publique."),
    ("React", r"\breact(?:\.?js| js| native)?\b",
     "Biblioteca JavaScript para montar as telas de sites e apps com peças reutilizáveis (componentes).",
     "Faça uma lista de tarefas com componentes e estado, ligada a uma API pública, e publique no GitHub Pages ou no Vercel."),
    ("Angular", r"\bangular(?:js)?\b",
     "Framework do Google para criar sites grandes em TypeScript, com tudo organizado.",
     "Siga o tutorial oficial do Angular e monte um projeto pequeno com rotas e formulário."),
    ("Vue", r"\bvue(?:\.?js| js)?\b",
     "Framework JavaScript simples de aprender, para montar as telas de sites.",
     "Faça uma lista de produtos com busca e carrinho e publique."),
    ("Flutter", r"\bflutter\b|\bdart\b",
     "Ferramenta do Google para criar apps de Android e de iPhone com um código só.",
     "Faça um app de lista de tarefas que guarda os dados no celular e gere o APK."),
    ("Kotlin", r"\bkotlin\b",
     "Linguagem moderna usada para criar apps Android.",
     "Faça um app simples no Android Studio que consome uma API pública e mostra uma lista."),
    ("Swift", r"\bswift(?:ui)?\b",
     "Linguagem da Apple para criar apps de iPhone e de Mac.",
     "Siga os tutoriais gratuitos da Apple para desenvolvedores e faça um app de uma tela."),
    ("Go (Golang)", r"\bgolang\b|\blinguagem go\b",
     "Linguagem do Google, rápida e simples, muito usada em ferramentas de nuvem e serviços de rede.",
     "Faça um servidor web pequeno em Go, com 3 rotas e testes."),
    ("C e C++", r"\bc\+\+|\blinguagem c\b",
     "Linguagens de baixo nível, rápidas, usadas em sistemas embarcados, jogos e programas que mexem direto no computador.",
     "Resolva 10 exercícios de lógica em C e faça um programa que lê um arquivo e conta as palavras."),
    ("HTML e CSS", r"\bhtml5?\b|\bcss3?\b",
     "O HTML monta a estrutura da página e o CSS cuida da aparência (cores, tamanhos, posição).",
     "Reproduza a página inicial de um site de que você gosta, sem copiar o código, e deixe-a boa no celular."),
    ("WordPress", r"\bwordpress\b",
     "Sistema muito usado para criar sites e lojas sem programar tudo do zero, com temas e plugins.",
     "Instale o WordPress no seu PC, troque o tema, instale um plugin e crie uma página."),
    ("Spring Boot", r"\bspring(?: boot)?\b",
     "Ferramenta em Java para criar APIs e sistemas web com rapidez, muito pedida em empresas grandes.",
     "Siga o guia oficial para criar um serviço web REST e acrescente um banco de dados e testes."),
    ("Django e Flask", r"\bdjango\b|\bflask\b|\bfastapi\b",
     "Ferramentas em Python para criar sites e APIs.",
     "Crie uma API de tarefas com o Flask ou o FastAPI, com testes, e publique."),
    ("SQL", r"(?<!pl/)(?<!t-)\bsql\b(?! server)",
     "Linguagem para perguntar e alterar dados em bancos de dados (SELECT, INSERT, UPDATE...).",
     "Resolva os exercícios da função Praticar SQL do app e escreva 5 consultas com JOIN e GROUP BY."),
    ("MySQL", r"\bmysql\b|\bmariadb\b",
     "Banco de dados gratuito, muito usado em sites e sistemas web.",
     "Instale o MySQL (ou o MariaDB), crie 3 tabelas ligadas entre si e faça um backup e uma restauração."),
    ("PostgreSQL", r"\bpostgres(?:ql)?\b|\bpostgre\b",
     "Banco de dados gratuito e poderoso, usado em sistemas sérios e de grande porte.",
     "Instale o PostgreSQL, crie 3 tabelas e compare o tempo de uma consulta com e sem índice."),
    ("SQL Server", r"\bsql server\b|\bmssql\b|\bt-?sql\b|\bssms\b",
     "Banco de dados da Microsoft, comum em empresas que usam Windows e sistemas de gestão.",
     "Instale a versão Express (gratuita), crie um banco, faça backup e restauração e escreva 5 consultas."),
    ("Oracle (PL/SQL)", r"\boracle\b|\bpl/?sql\b",
     "Banco de dados da Oracle, comum em empresas grandes e bancos; o PL/SQL é a linguagem de programação dele.",
     "Instale o Oracle XE (gratuito), faça 10 consultas e crie um procedimento (procedure) simples."),
    ("MongoDB (NoSQL)", r"\bmongo(?:db)?\b|\bnosql\b",
     "Banco de dados que guarda documentos parecidos com JSON, em vez de tabelas.",
     "Crie coleções de produtos e pedidos e compare como você faria o mesmo com tabelas no SQL."),
    ("Redis", r"\bredis\b",
     "Banco de dados em memória, muito rápido, usado para guardar sessões e acelerar sistemas (cache).",
     "Rode o Redis num contêiner e use como cache de uma consulta lenta, medindo o tempo antes e depois."),
    ("Banco de dados", r"\bbancos? de dados\b|\bdba\b|\bsgbd\b",
     "Programa que guarda os dados da empresa de forma organizada (em tabelas) e permite consultar e alterar.",
     "Modele no papel um banco para uma loja (clientes, produtos, pedidos) e crie as tabelas num banco gratuito."),
    ("API", r"\bapis?\b",
     "Forma de um programa pedir dados ou ações a outro, seguindo regras combinadas.",
     "Chame uma API pública (CEP ou clima) pelo Postman e depois por código, e explique o que há no JSON da resposta."),
    ("REST (RESTful)", r"\brest(?:ful)?\b",
     "Jeito comum de montar APIs: cada coisa tem um endereço e usa os verbos GET, POST, PUT e DELETE.",
     "Construa uma API com as 4 operações para uma lista de tarefas e teste cada rota no Postman."),
    ("JSON", r"\bjson\b",
     "Formato de texto simples para trocar dados entre programas, em pares nome e valor.",
     "Escreva à mão um JSON de uma vaga (cargo, empresa, tecnologias) e leia-o num script."),
    ("GraphQL", r"\bgraphql\b",
     "Forma de consultar uma API em que quem pede escolhe exatamente os campos de que precisa.",
     "Faça uma consulta numa API pública de GraphQL e compare com o mesmo pedido em REST."),
    ("Microsserviços", r"\bmicro-?servic\w+|\bmicrosservic\w+",
     "Dividir um sistema grande em vários serviços pequenos, que conversam entre si e podem ser atualizados separadamente.",
     "Quebre um projeto seu em 2 serviços que conversam por API e rode os dois com o docker compose."),
    ("Git (GitHub, GitLab)", r"\bgit\b|\bgithub\b|\bgitlab\b|\bbitbucket\b",
     "Programa que guarda o histórico do código e permite trabalhar em equipe sem perder versões; GitHub e GitLab são sites que o usam.",
     "Siga o checklist Preparar meu GitHub do app: crie um repositório, faça commits, uma branch e um pull request, e resolva um conflito de propósito."),
    ("CI/CD", r"\bci ?/ ?cd\b|\bintegracao continua\b|\bpipelines?\b|\bjenkins\b|\bgithub actions\b|\bgitlab ci\b|\bentrega continua\b",
     "Esteira automática que testa e publica o sistema a cada mudança no código.",
     "Crie um fluxo no GitHub Actions que roda os testes do seu projeto a cada commit."),
    ("DevOps", r"\bdevops\b|\bsre\b|\bdevsecops\b",
     "Jeito de trabalhar que junta quem programa e quem cuida dos servidores, automatizando testes e publicação.",
     "Monte o ciclo de um projeto pequeno: código no Git, testes automáticos, contêiner e publicação."),
    ("Scrum", r"\bscrum\b",
     "Método ágil em que a equipe trabalha em ciclos curtos (sprints), com reuniões diárias e entregas frequentes.",
     "Leia o Guia do Scrum (gratuito, em português) e explique os papéis, os eventos e os artefatos com um exemplo."),
    ("Kanban", r"\bkanban\b",
     "Quadro com colunas (a fazer, fazendo, feito) para ver o andamento do trabalho e limitar o que fica em andamento.",
     "Monte um quadro no Trello ou no GitHub Projects para os seus estudos, com limite de 3 itens em andamento."),
    ("Metodologias ágeis", r"\bagil\b|\bageis\b|\bagile\b",
     "Jeito de trabalhar em passos curtos, com entregas frequentes e adaptação às mudanças.",
     "Conte um projeto seu usando as ideias: dividir em partes pequenas, entregar e ajustar."),
    ("TDD e testes automatizados", r"\btdd\b|testes? automatizados?|testes? unitarios?|\bjunit\b|\bpytest\b|\bunittest\b|\bjest\b",
     "Escrever programas que testam o seu código sozinhos, para achar erro rápido.",
     "Escreva 5 testes para uma função sua (um caso normal, os limites e um erro) e rode a cada mudança."),
    ("QA (testes de software)", r"\bqa\b|\bquality assurance\b|garantia da qualidade|testes? de software|\banalista de testes\b",
     "Quem testa o sistema antes de ir ao ar: escreve casos de teste, procura falhas e relata com clareza.",
     "Escreva 10 casos de teste para o login de um site e registre 2 falhas em um relatório com passo a passo, resultado esperado e obtido."),
    ("Selenium e Cypress", r"\bselenium\b|\bcypress\b|\bplaywright\b|\bappium\b",
     "Ferramentas que controlam o navegador sozinhas para testar sites automaticamente.",
     "Automatize um login e uma busca num site feito para treinar testes e gere um relatório."),
    ("POO (orientação a objetos)", r"\bpoo\b|orientacao a objetos?|orientado a objetos?",
     "Jeito de organizar o programa em “objetos” que juntam dados e ações, como Cliente e Pedido.",
     "Modele um sistema de biblioteca com classes (Livro, Usuário, Empréstimo) e explique herança e encapsulamento."),
    ("Figma", r"\bfigma\b|\badobe xd\b",
     "Programa para desenhar telas de sites e apps e trabalhar junto com a equipe.",
     "Desenhe 3 telas de um app (login, lista e detalhe) no Figma e deixe o link para ver."),
    ("UX e UI", r"\bux\b|\bui\b",
     "UX é pensar na experiência de quem usa o sistema; UI é o desenho das telas.",
     "Refaça a tela de login de um app que você usa, explicando 3 decisões, e mostre o antes e o depois."),
    # Dados, BI e gestão
    ("ETL", r"\betl\b|\belt\b",
     "Passos para levar dados de vários lugares a um destino: extrair, transformar (limpar e ajustar) e carregar.",
     "Pegue um CSV público, limpe com Python ou Power Query, carregue num banco e descreva cada passo."),
    ("BI (inteligência de negócios)", r"(?<!power )\bbi\b|business intelligence",
     "Reunir os dados da empresa em painéis e relatórios para ajudar a decidir.",
     "Monte um painel com dados abertos do governo e explique 3 conclusões que ele mostra."),
    ("Power BI", r"\bpower ?bi\b",
     "Programa da Microsoft para montar painéis e relatórios com dados de planilhas e bancos; a versão para desktop é gratuita.",
     "Baixe o Power BI Desktop, importe uma planilha, crie 3 gráficos e 1 filtro e salve o arquivo para mostrar."),
    ("Tableau", r"\btableau\b",
     "Programa de painéis e gráficos, muito usado em análise de dados.",
     "Use o Tableau Public (gratuito) para publicar um painel com dados abertos."),
    ("Data Warehouse", r"\bdata warehouse\b|\bdw\b|\bdwh\b|\bdata lake\b|\bdatalake\b",
     "Grande banco organizado para análises, que junta dados de vários sistemas da empresa.",
     "Desenhe um modelo estrela (uma tabela de fatos e 3 dimensões) para as vendas de uma loja fictícia."),
    ("ERP", r"\berp\b|sistemas? de gestao integrad\w+",
     "Sistema de gestão que junta finanças, estoque, compras, vendas e outros setores num só lugar.",
     "Instale o Odoo (versão gratuita) e cadastre um produto, um pedido de compra e uma venda de mentira."),
    ("TOTVS e Protheus", r"\btotvs\b|\bprotheus\b|\badvpl\b",
     "Empresa brasileira de sistemas de gestão; o Protheus é um dos ERPs mais usados no Brasil.",
     "Procure os cursos abertos da TOTVS, leia sobre os módulos do Protheus e treine explicar o que muda de um módulo para outro."),
    ("SAP", r"\bsap\b",
     "ERP alemão usado por empresas grandes; as vagas costumam pedir um módulo específico (financeiro, compras...).",
     "Veja os cursos abertos do openSAP sobre o módulo da vaga."),
    ("CRM (Salesforce, HubSpot)", r"\bcrm\b|\bsalesforce\b|\bhubspot\b|\bpipedrive\b",
     "Sistema que guarda os dados e o histórico dos clientes e acompanha as vendas.",
     "Crie a conta gratuita do HubSpot CRM e cadastre 5 clientes, 3 negócios e um fluxo de acompanhamento."),
    ("Pandas e análise de dados em Python", r"\bpandas\b|\bnumpy\b|\bjupyter\b",
     "Bibliotecas do Python para ler, limpar e analisar tabelas de dados.",
     "Abra um CSV público no Jupyter com o Pandas, limpe os dados e faça 3 gráficos que respondam a 3 perguntas."),
    ("Big Data (Spark, Kafka)", r"\bbig data\b|\bspark\b|\bhadoop\b|\bairflow\b|\bkafka\b|\bdatabricks\b",
     "Ferramentas para tratar volumes enormes de dados, que não cabem num computador só.",
     "Rode o Spark no seu PC (modo local) sobre um arquivo grande e meça o tempo; leia o que fazem o Kafka e o Airflow."),
    ("Machine learning e IA", r"\bmachine learning\b|aprendizado de maquina|\binteligencia artificial\b|\bllms?\b|\bdeep learning\b|\bia generativa\b",
     "Ensinar programas a achar padrões nos dados para prever ou classificar coisas, como recomendar um produto ou achar uma fraude.",
     "Faça um curso gratuito de introdução ao machine learning (como o do Kaggle) e treine um modelo simples com dados abertos."),
    ("RPA (automação de processos)", r"\brpa\b|\buipath\b|\bautomation anywhere\b|\bblue prism\b",
     "Robôs de software que repetem tarefas de escritório (copiar dados, preencher telas) no lugar de uma pessoa.",
     "Instale o UiPath Community (gratuito) e automatize a leitura de uma planilha e o preenchimento de um formulário de teste."),
    ("Power Platform (Power Apps, Power Automate)", r"\bpower platform\b|\bpower apps\b|\bpower automate\b",
     "Ferramentas da Microsoft para criar aplicativos e automações com pouco código.",
     "Crie um fluxo no Power Automate que avisa por e-mail quando uma linha nova entra numa planilha de teste."),
)
TERMOS = tuple(Termo(nome, o_que_e, como) for nome, _padrao, o_que_e, como in _DICIONARIO)
_PADROES = {nome: re.compile(padrao) for nome, padrao, _o_que_e, _como in _DICIONARIO}


# --- Peças comuns de texto ---
_ENFEITES = "•*-–—·▪●✔✓►>■□◦➢➔→+#_=~ \t"  # Marcas de lista e de título que ficam no começo da linha
_ENFEITE_NO_FIM = "*_~ \t"  # Só o negrito do markdown: um '#' ou '+' no fim é de C# e C++


def _base(texto):
    """O mesmo texto sem acento e em minúsculas, com o MESMO tamanho: a posição de uma palavra é igual nos dois (o texto original é o que se mostra)."""
    saida = []
    for letra in texto:
        sem = remover_acentos(letra).lower()
        saida.append(sem if len(sem) == 1 else letra)
    return "".join(saida)


def _limpar(texto):
    """Sem enfeite de lista, numeração (1. ou 1)) e espaço repetido."""
    return re.sub(r"\s+", " ", re.sub(r"^\s*\d{1,2}[.)]\s+", "", texto.lstrip(_ENFEITES))).strip(_ENFEITE_NO_FIM)


def _mostrar(texto, inicio=0):
    """A frase para a tela: limpa e com no máximo MAX_FRASE letras (se for maior, a janela começa um pouco antes de `inicio`, o trecho que importa)."""
    limpo = _limpar(texto)
    if len(limpo) <= MAX_FRASE:
        return limpo
    comeca = max(0, min(inicio - 60, len(limpo) - MAX_FRASE))
    return ("…" if comeca else "") + limpo[comeca:comeca + MAX_FRASE].strip() + ("…" if comeca + MAX_FRASE < len(limpo) else "")


def _tempo(anos):
    if anos < 1:
        meses = max(1, round(anos * 12))
        return f"{meses} {'mês' if meses == 1 else 'meses'}"
    if anos == 1:
        return "1 ano"
    return f"{int(anos)} anos" if anos == int(anos) else f"{anos:g}".replace(".", ",") + " anos"


def _lista(itens):
    """['a', 'b', 'c'] -> 'a, b e c'."""
    itens = list(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1] if len(itens) > 1 else "".join(itens)


# --- Os cabeçalhos do anúncio: "Requisitos:", "Desejável:", "Benefícios:"... ---
_PALAVRAS = (r"(?: (?:e|ou|do|da|de|dos|das|para|a|o|os|as|que|vaga|candidato|candidata|tecnicos?|tecnicas?|minimos?|minimas?|gerais|basicos?|basicas?|principais|adicionais|ideal|cargo|"
             r"requisitos|qualificacoes|conhecimentos|habilidades|competencias|atribuicoes|responsabilidades|atividades|funcoes|beneficios|obrigatorios?|desejaveis?|diferenciais?))*")
_CABECALHOS = (
    ("desejavel", re.compile(r"(?:(?:requisitos?|conhecimentos?|qualificacoes|itens|pontos?) )?(?:desejave(?:l|is)|diferenciais?|opcionais?|nice to have|pontos? positivos?|"
                             r"sera(?:o)? (?:um )?diferenciais?|e um diferencial)" + _PALAVRAS)),
    ("obrigatorio", re.compile(r"(?:pre-?)?requisitos?" + _PALAVRAS + r"|(?:obrigatori[oa]s?|exigid[oa]s?|exigencias?|indispensaveis?|imprescindiveis?|minimos?)" + _PALAVRAS +
                               r"|o que (?:e )?(?:exigimos|exigido|precisa(?:mos)?)")),
    ("perfil", re.compile(r"(?:perfil|qualificacoes?|conhecimentos?(?: tecnicos?)?|habilidades?|competencias?|formacao|escolaridade|o que (?:buscamos|procuramos|esperamos)|buscamos|"
                          r"procuramos|voce (?:tem|possui|e))" + _PALAVRAS)),
    ("ignorar", re.compile(r"(?:atividades?|responsabilidades?|atribuicoes|funcoes|o que voce (?:vai|ira) fazer|missao|rotina|dia a dia|beneficios?|oferecemos|o que oferecemos|"
                           r"remuneracao|salario|bolsa(?:[ -]auxilio)?|horario(?: de trabalho)?|jornada|local(?: de trabalho)?|localizacao|sobre (?:a )?(?:vaga|empresa|nos)|quem somos|a empresa|"
                           r"como se candidatar|processo seletivo|etapas|contato|informacoes|observacoes?|contratacao|regime|tipo de contrato|modalidade)" + _PALAVRAS)),
)
_INLINE_DESEJAVEL = re.compile(r"\b(?:desejave(?:l|is)|diferenciais?|nice to have|opcionais?|pontos? positivos?|ganha pontos?)\b|"
                               r"\b(?:sera|seria|serao|e) (?:considerad[oa]s? )?(?:um |o )?(?:plus|diferencial)\b|\bplus\b|"
                               r"\bnao (?:e |sera )?(?:obrigatori\w+|necessari\w+|exigid\w+|requerid\w+)|\bnao precisa\b|\bnao exig\w+|\bsem exigencia")
_INLINE_OBRIGATORIO = re.compile(r"\b(?:obrigatori[oa]s?|exigid[oa]s?|exigimos|exige-se|indispensaveis?|imprescindiveis?|necessari[oa]s?|precisa(?:m)? ter|deve(?:m)? ter)\b")
_RUIDO = re.compile(r"@|https?:|www\.|\bcandidate-?se\b|\benvie\b|\bcurriculos? (?:para|no|por)\b")
_CUE = re.compile(r"\b(?:conhecimentos?|experiencia|dominio|formacao|ensino|graduac\w+|superior|tecnico em|curso|certificac\w+|habilidades?|capacidade|vivencia|familiaridade|"
                  r"nocoes|disponibilidade|cnh|ingles|desenvoltura|possuir|boa comunicacao|raciocinio|proatividade|trabalho em equipe)\b")


def _cabecalho(esquerda):
    """O tipo de seção que um título descreve ('requisitos' -> 'obrigatorio'), ou '' quando a frase não é um título."""
    texto = re.sub(r"^\W+|\W+$", "", _limpar(esquerda))
    if not texto or len(texto) > 45:
        return ""
    if "obrigatori" in texto and "desejave" in texto:
        return "perfil"  # 'Requisitos obrigatórios e desejáveis' não separa nada
    return next((tipo for tipo, padrao in _CABECALHOS if padrao.fullmatch(texto)), "")


class _Anuncio:
    """O texto do anúncio dividido em frases (cada linha ou frase), com a seção em que cada uma está e o que ela é (obrigatório, desejável...)."""

    def __init__(self, texto):
        self.original = texto
        self.base = _base(texto)
        cortes, inicio = [], 0
        for m in re.finditer(r"[\r\n]+|(?<=[.!?;])[ \t]+(?=\S)", texto):
            cortes.append((inicio, m.start()))
            inicio = m.end()
        cortes.append((inicio, len(texto)))
        self.frases = [(i, f) for i, f in cortes if texto[i:f].strip(_ENFEITES)]
        self._inicios = [i for i, _ in self.frases]
        self.tags, self.itens = self._classificar()

    def indice(self, posicao):
        return max(0, bisect_right(self._inicios, posicao) - 1)

    def frase_em(self, posicao):
        """A frase (para mostrar na tela) que contém a posição."""
        inicio, fim = self.frases[self.indice(posicao)]
        return _mostrar(self.original[inicio:fim], posicao - inicio)

    def achar(self, padrao):
        """(frase para mostrar, achado) da primeira frase em que o padrão aparece (no texto sem acento), ou ('', None)."""
        for inicio, fim in self.frases:
            achado = padrao.search(self.base[inicio:fim])
            if achado:
                return _mostrar(self.original[inicio:fim], achado.start()), achado
        return "", None

    def _classificar(self):
        """(tag de cada frase, [(tag, texto)] dos itens). Tag: obrigatorio, desejavel, perfil (título de exigências sem marca), livre (sem título), ignorar, cabecalho."""
        estado, tags, itens = "livre", [], []
        for inicio, fim in self.frases:
            base = self.base[inicio:fim]
            esquerda, _, direita = base.partition(":")
            tipo = _cabecalho(esquerda)
            if tipo:
                estado = tipo
                conteudo = direita.strip()
                tags.append(tipo if conteudo else "cabecalho")
                if conteudo and tipo != "ignorar":
                    itens.append((tipo, self.original[inicio:fim].partition(":")[2]))
                continue
            marca = "ignorar" if estado == "ignorar" else ("desejavel" if _INLINE_DESEJAVEL.search(base) else "obrigatorio" if _INLINE_OBRIGATORIO.search(base) else estado)
            tags.append(marca)
            itens.append((marca, self.original[inicio:fim]))
        return tags, itens

    def requisitos(self):
        baldes, vistos = {"obrigatorio": [], "desejavel": [], "sem_marcacao": []}, set()
        for tag, texto in self.itens:
            base = _base(_limpar(texto))
            if tag in ("cabecalho", "ignorar") or len(base) < 2 or _RUIDO.search(base) or base in vistos:
                continue
            if tag == "livre" and (len(base) > 220 or not _CUE.search(base)):
                continue  # Sem título nem marca: só entra o que parece exigência (e não um parágrafo sobre a empresa)
            vistos.add(base)
            baldes["sem_marcacao" if tag in ("livre", "perfil") else tag].append(_mostrar(texto))
        return Requisitos(**baldes)


# --- 1) Nível provável e anos de experiência ---
NIVEIS = {  # chave -> (nome na tela, o que costuma significar)
    "estagio": ("Estágio ou aprendiz", "vaga para quem ainda estuda ou está começando. Pede pouca ou nenhuma experiência e costuma pagar bolsa."),
    "n1": ("Suporte N1", "primeiro atendimento. Recebe o chamado, resolve o que é básico e passa o resto para o nível seguinte."),
    "n2": ("Suporte N2", "segundo nível. Resolve o que o N1 não conseguiu (computadores, servidores, redes e sistemas), com mais autonomia."),
    "n3": ("Suporte N3", "terceiro nível. Especialista que investiga a causa dos problemas difíceis e mexe na infraestrutura."),
    "junior": ("Júnior", "início de carreira. Ainda precisa de acompanhamento e costuma pedir até 2 anos de experiência."),
    "pleno": ("Pleno", "já trabalha com autonomia no dia a dia. Costuma pedir de 3 a 5 anos de experiência."),
    "senior": ("Sênior", "resolve sozinho os problemas difíceis e ajuda os outros. Costuma pedir 5 anos ou mais."),
    "lideranca": ("Coordenação ou liderança", "cuida de pessoas, prazos e resultados. Organiza a equipe e, muitas vezes, ainda resolve problemas técnicos."),
}
ANOS_ALTOS = {"estagio": 1, "n1": 3, "junior": 3, "n2": 5, "pleno": 6, "n3": 8, "senior": 10}  # A partir de tantos anos o pedido parece alto para o nível
_PADROES_NIVEL = tuple((chave, re.compile(padrao)) for chave, padrao in (
    ("estagio", r"\bestagi\w+|\bjovem aprendiz\b|\baprendiz\b"),
    ("n1", r"\bn1\b|\bnivel (?:1|i)\b|\b1[ºo°]? ?nivel\b|\bprimeiro nivel\b"),
    ("n2", r"\bn2\b|\bnivel (?:2|ii)\b|\b2[ºo°]? ?nivel\b|\bsegundo nivel\b"),
    ("n3", r"\bn3\b|\bnivel (?:3|iii)\b|\b3[ºo°]? ?nivel\b|\bterceiro nivel\b"),
    ("junior", r"\bjunior\b|\bjr\b|\bjuniores\b"),
    ("pleno", r"\bpleno\b|\bplena\b"),
    ("senior", r"\bsenior\b|\bsr\b(?!\s*\(a\))(?!\. [a-z]{3,})"),  # 'Sr. Carlos' (senhor) não vale
    ("lideranca", r"\bcoordenador\w*|\bgerente\b|\bsupervisor\w*|\blider (?:tecnico|de (?:equipe|time|projeto|suporte|ti))\b|\btech lead\b|\bteam lead\b|\bhead of\b|"
                  r"\bliderar (?:a |uma )?(?:equipe|time)\b|\bgestor de\b")))
_FIM_DO_ASSUNTO = re.compile(r"[.!?;,\n]|\be sim\b|\bmas\b|\bporem\b")  # 'Não buscamos sênior, e sim júnior': o 'não' vale só até aqui
_NAO_E_O_CARGO = re.compile(r"\b(?:nao|sem|nem|exceto)\b[^.\n]{0,25}$")
_NAO_E_QUEM_MANDA = re.compile(r"(?:report|subordin|respond|ligad|auxili|apoi|orienta|\bsob\b)\w*[^.\n]{0,40}$")  # 'reportar ao gerente' não faz a vaga ser de gerente
_NUMEROS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10}
_N = r"(\d{1,2}|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez)"
_TEMPO = re.compile(rf"\b(?:{_N}\s*(?:a|-|–|ate|ou|e)\s*)?{_N}\s*\+?\s*(anos?|meses|mes)\b")
_DE_EXPERIENCIA = re.compile(r"experienc|vivenc|atuac|atuand|atuad|pratic|trabalhad|trabalhand|background|bagagem|conhecimento")
_IDADE_DEPOIS = re.compile(r"^\s*(?:de )?(?:historia|existencia|tradicao|fundacao|vida|idade|completos)|^\s*de idade")
_NO_MERCADO = re.compile(r"^\s*(?:de )?(?:experiencia |atuacao )?(?:de |no |na )?(?:mercado|ramo|segmento|setor)\b")  # só é idade da empresa se a frase falar da empresa
_FALA_DA_EMPRESA = re.compile(r"\b(?:somos|nossa|nosso|nossas|nossos|empresa|atuamos|temos|possuimos|contamos|fundada|grupo)\b")
_IDADE_ANTES = re.compile(r"(?:\bha|desde|fundada|completa|comemora|temos|maior(?:es)? de|idade)\s*(?:mais de |cerca de )?$")


def _excluido(base, chave, inicio):
    antes = _FIM_DO_ASSUNTO.split(base[max(0, inicio - 45):inicio])[-1]
    return bool(_NAO_E_O_CARGO.search(antes) or (chave == "lideranca" and _NAO_E_QUEM_MANDA.search(antes)))


def _valor(texto):
    return int(texto) if texto.isdigit() else _NUMEROS[texto]


def _anos(a):
    """Quantos anos de experiência o anúncio pede (o maior valor obrigatório; só o desejável fica marcado como tal), ou None."""
    achados = []
    for m in _TEMPO.finditer(a.base):
        i = a.indice(m.start())
        inicio, fim = a.frases[i]
        if a.tags[i] == "ignorar" or not _DE_EXPERIENCIA.search(a.base[inicio:fim]):
            continue
        depois = a.base[m.end():m.end() + 40]
        if _IDADE_DEPOIS.search(depois) or _IDADE_ANTES.search(a.base[max(0, m.start() - 25):m.start()]) or (_NO_MERCADO.search(depois) and _FALA_DA_EMPRESA.search(a.base[inicio:fim])):
            continue  # '20 anos de mercado' é a idade da empresa; 'maior de 18 anos' é idade
        numero = _valor(m.group(1) or m.group(2))
        valor = numero / 12 if m.group(3).startswith("mes") else numero
        if 0 < valor <= 30:
            achados.append((valor, a.tags[i] == "desejavel", a.frase_em(m.start())))
    if not achados:
        return None
    exigidos = [x for x in achados if not x[1]]
    valor, _, frase = max(exigidos or achados, key=lambda x: x[0])
    return Anos(valor, frase, not exigidos)


def _nivel(a, anos):
    """(Nivel, chaves dos níveis citados). Sem nenhuma palavra de nível, o palpite vem dos anos pedidos (inferido); sem os dois, 'não deu para saber'."""
    achados = []
    for chave, padrao in _PADROES_NIVEL:
        achado = next((m for m in padrao.finditer(a.base) if not _excluido(a.base, chave, m.start())), None)
        if achado:
            achados.append((achado.start(), chave))
    achados.sort()
    if achados:
        posicao, chave = achados[0]
        return Nivel(chave, NIVEIS[chave][0], NIVEIS[chave][1], a.frase_em(posicao), [NIVEIS[c][0] for _, c in achados[1:]], False), [c for _, c in achados]
    if anos and not anos.so_desejavel:
        chave = "junior" if anos.valor <= 2 else "pleno" if anos.valor <= 5 else "senior"
        return Nivel(chave, NIVEIS[chave][0], NIVEIS[chave][1], anos.frase, [], True), []
    return Nivel("", "Não deu para saber", "o anúncio não usa estágio, júnior, pleno, sênior, N1, N2, N3 nem cargo de liderança, e não diz quantos anos de experiência pede.", "", [], False), []


def _limite_de_anos(chaves):
    """A partir de quantos anos o pedido parece alto: o menor limite entre os níveis que o anúncio cita (None quando nenhum tem limite)."""
    return min((ANOS_ALTOS[c] for c in chaves if c in ANOS_ALTOS), default=None)


# --- 4) Contrato, salário, benefícios, jornada e local ---
_UFS = "AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO"
_CIDADE = (r"(?!(?:Analista|T[eé]cnico|Desenvolvedor|Assistente|Auxiliar|Engenheiro|Coordenador|Gerente|Estagi\w+|Suporte|Vaga|Programador|Administrador)\b)"
           r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ'’]+(?: (?:d[aeo]s?|[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ'’]+)){0,3}")
# O local sai de 'Local: ...', de uma linha só com 'Cidade - UF' ou de 'presencial em Cidade/UF' (o texto ainda tem acento aqui)
_LOCAL = (re.compile(r"(?i)\b(?:local(?:iza[cç][aã]o)?(?: de trabalho| da vaga)?|cidade|endere[cç]o)\s*:\s*([^\n;|]{3,70})"),
          re.compile(rf"(?m)^[^\w\n]*({_CIDADE}\s*[-–/,]\s*(?:{_UFS}))\s*\.?\s*$"),
          re.compile(rf"(?i:\b(?:presencial|h[ií]brid[oa]|vaga|escrit[oó]rio|sede|unidade|filial))\s+(?:em|na|no|de)\s+({_CIDADE}\s*[-–/,]\s*(?:{_UFS})\b)"))
_BENEFICIO_GERAL = re.compile(r"beneficios?|auxilio|\bplr\b|\bppr\b|gympass|wellhub|totalpass|seguro de vida|day off|\bvale\b|plano (?:de saude|odontologico)|bonus|bonificacao|"
                              r"participacao nos lucros|convenio")
# 'Acesso remoto' é o programa do suporte, não o jeito de trabalhar (o condicoes_vaga.extrair confunde os dois): por isso a modalidade é lida aqui
_MODALIDADES = (("Remoto", re.compile(r"(?<!acesso )(?<!suporte )(?<!atendimento )(?<!assistencia )(?<!controle )(?<!conexao )(?<!desktop )(?<!area de trabalho )\bremot[oa]s?\b|"
                                      r"\bhome[ -]?office\b|\bteletrabalho\b|\btrabalho a distancia\b")),
                ("Híbrido", re.compile(r"\bhibrid")),
                ("Presencial", re.compile(r"\bpresencia\w*")))
# O que o anúncio diz direto ('100% presencial', 'Modalidade: remoto') vale mais que 'suporte presencial e remoto' numa lista de tarefas
_MODALIDADE_DIRETA = re.compile(r"\b100% ?(presencial|remot[oa]|home ?office)\b|\b(?:modalidade|regime|formato|modelo)(?: de trabalho)?\s*:?\s*(?:e |sera )?(?:100% ?)?(presencial|hibrid[oa]|remot[oa]|home ?office)\b")
_PALAVRA_DE_MODALIDADE = r"(?:100% ?)?\b(?:presencial|h[ií]brid[oa]|remot[oa]|home[ -]?office)\b"
_MODALIDADE_NO_COMECO = re.compile(r"(?i)^\s*" + _PALAVRA_DE_MODALIDADE + r"\s*[-–,:/(]*\s*")
_MODALIDADE_NO_FIM = re.compile(r"(?i)\s*(?:[,;.–-]\s*)?(?:\(\s*)?" + _PALAVRA_DE_MODALIDADE + r".*$")
_FIM_DO_LOCAL = re.compile(rf"(?:(?<=\b(?:{_UFS}))|(?<=[A-Za-zÀ-ÿ0-9]{{4}}))\.\s+(?=[A-ZÁÉÍÓÚÀ-Ý])")  # 'Goiânia - GO. Salário: ...' acaba no GO
_JORNADA_EXTRA = re.compile(r"\b\d{1,2} ?(?:h|horas)(?: ?(?:diarias|semanais)| por (?:dia|semana)| ?/ ?(?:dia|semana))\b|\bescala (?:de )?\d{1,2} ?x ?\d{1,2}\b")


def _local(original):
    """A cidade ou o endereço que o anúncio cita ('' se não achar), sem a modalidade ('presencial', 'remoto') que às vezes vem junto."""
    for padrao in _LOCAL:
        achado = padrao.search(original)
        if achado:
            local = _FIM_DO_LOCAL.split(achado.group(1))[0]
            local = _MODALIDADE_NO_FIM.sub("", _MODALIDADE_NO_COMECO.sub("", local))
            return re.sub(r"\s+", " ", local).strip(" .,-–")
    return ""


def _modalidade(base):
    """'Presencial', 'Híbrido', 'Remoto', os dois (o anúncio cita presencial e remoto sem dizer qual é a vaga) ou ''."""
    nome = lambda palavra: "Presencial" if palavra.startswith("presenc") else "Híbrido" if palavra.startswith("hibrid") else "Remoto"
    achadas = {nome(next(g for g in m.groups() if g)) for m in _MODALIDADE_DIRETA.finditer(base)} or {n for n, padrao in _MODALIDADES if padrao.search(base)}
    if "Híbrido" in achadas:
        return "Híbrido"  # 'híbrido, 2 dias remoto' não é remoto
    return "Presencial ou remoto (o anúncio cita os dois)" if len(achadas) > 1 else "".join(achadas)


def _condicoes(a):
    """([(rótulo, valor)], o que falta no anúncio, contrato, modalidade, salário, benefícios). Contrato, salário, benefícios e jornada são lidos pelo condicoes_vaga;
    aqui entram os ajustes: 'CLT ou PJ', a modalidade, o local e a jornada em 'horas diárias'."""
    c = condicoes_vaga.extrair(a.original)
    tem_clt = bool(re.search(r"\bclt\b|carteira assinada", a.base))
    tem_pj = bool(re.search(r"\bpj\b|pessoa juridica|prestador de servicos?|prestacao de servicos?|\bmei\b", a.base))
    contrato = c["contrato"]
    if tem_clt and tem_pj and contrato in ("", "PJ", "CLT"):
        contrato = "CLT ou PJ (o anúncio cita os dois)"
    elif tem_pj and not contrato:
        contrato = "PJ"
    modalidade, local = _modalidade(a.base), _local(a.original)
    beneficios = [b for b in c["beneficios"] if not b.lower().startswith("comiss")]  # Comissão é pagamento, não benefício
    achada = _JORNADA_EXTRA.search(a.base)
    jornada = c["jornada"] or (a.original[achada.start():achada.end()] if achada else "")
    linhas = [("Contrato", contrato), ("Salário", c["salario"]), ("Benefícios", ", ".join(beneficios)), ("Jornada ou horário", jornada),
              ("Local e modalidade", ", ".join(x for x in (modalidade, local) if x))]
    if c["exigencias"]:
        linhas.append(("Outras exigências", ", ".join(c["exigencias"])))
    ausentes = [chave for chave, (_rotulo, valor) in zip(("contrato", "salario", "beneficios", "jornada", "local"), linhas) if not valor]
    if modalidade.startswith("Presencial ou") and "local" not in ausentes:
        ausentes.append("local")  # Cita os dois sem dizer qual: vale perguntar
    return [(rotulo, valor.strip(" .,;") or NAO_INFORMADO) for rotulo, valor in linhas], ausentes, contrato, modalidade, c["salario"], beneficios


# --- 5) Sinais de alerta ---
_AREAS = (
    ("suporte ao usuário", r"\bsuporte\b|\bhelp ?desk\b|\bservice ?desk\b|atendimento (?:ao|a) (?:usuarios?|clientes?)|\bchamados?\b"),
    ("redes", r"\bredes?\b(?! sociais)|\bswitch\w*|\broteadores?\b|\bwi-?fi\b|\bvlans?\b|\bfirewall\b|\bvpn\b|cabeamento"),
    ("servidores", r"\bservidores?\b|\bwindows server\b|\blinux\b|\bactive directory\b|virtualizacao|\bvmware\b|\bhyper-?v\b|\bbackups?\b"),
    ("desenvolvimento", r"\bdesenvolv\w+|\bprogramac\w+|\bprogramador\w*|\bpython\b|\bjava\b|\bphp\b|\bnode\.?js\b|\breact\b|\bc#|\bsistemas web\b|\bapis?\b"),
    ("CFTV e segurança eletrônica", r"\bcftv\b|\bcameras?\b|\balarmes?\b|controle de acesso|cerca eletrica|\binterfone\w*"),
    ("telefonia", r"\bvoip\b|\bpabx\b|\bpbx\b|\btelefonia\b|\bramais?\b|central telefonica"),
    ("banco de dados e BI", r"\bsql\b|\bbancos? de dados\b|\bdba\b|power ?bi|\betl\b"),
    ("segurança da informação", r"seguranca da informacao|\bpentest\b|\bsiem\b|\bantiviru\w*|\blgpd\b"),
    ("hardware e impressoras", r"\bhardware\b|\bimpressoras?\b|manutencao de (?:computadores|micros|notebooks|equipamentos)|montagem de (?:computadores|micros)"),
    ("design e marketing", r"\bdesign(?:er)?\b|\bphotoshop\b|\bcorel\b|\bsocial media\b|redes sociais|\bmarketing\b|\bseo\b|edicao de video|\bcanva\b"),
    ("administrativo e vendas", r"\bfinanceiro\b|\bcontas a (?:pagar|receber)\b|\bcompras\b|\bvendas\b|\bcobranca\b|\brecepcao\b|rotinas administrativas"))
_PADROES_AREAS = tuple((nome, re.compile(padrao)) for nome, padrao in _AREAS)
AREAS_DE_FAZ_TUDO = 5
_NAO_COBRA = re.compile(r"\bnao (?:cobramos|cobra|cobrar|ha|existe|tem|pedimos|exigimos|e cobrad\w+)\b|\bsem (?:nenhuma? )?(?:taxa|custo|cobranca|pagamento|investimento)s?\b|"
                        r"\bnenhuma? (?:taxa|custo|cobranca|pagamento)\b|\bgratuit\w+|\bisent\w+|\bnunca (?:cobramos|pedimos)\b|\bnao (?:e |sera )?(?:necessario|preciso) (?:pagar|investir)\b")
_PAGAMENTO_A_MAIS = re.compile(r"\btaxas? (?:de |do |da )?(?:material|ativacao|participacao|selecao|admissao|contratacao|credenciamento|entrada)\b|"
                               r"\binvestimento (?:minimo|do candidato|para (?:comecar|iniciar|trabalhar|participar))\b|"
                               r"\b(?:pague|pagar|pagamento (?:de|do|da)) (?:o |a |um |uma |seu |sua )?(?:curso|material|kit|treinamento|cadastro|inscricao|licenca)\b|"
                               r"\bmediante (?:pagamento|investimento|taxa)\b|\bvoce (?:paga|deve pagar|precisa pagar)\b|\bpagamento antecipado\b")
_HORARIO_FIXO = re.compile(r"horario (?:fixo|comercial)|segunda a sexta|\bcarga horaria\b|cumprir (?:horario|jornada)|\bjornada de \d|\bdas \d{1,2}h?(?::\d{2})? (?:as|a|ate) \d{1,2}|\b\d{2} ?h(?:oras)? semanais")
_EXCLUSIVIDADE = re.compile(r"exclusividade|dedicacao (?:exclusiva|integral)|tempo integral|nao (?:pode|podera) (?:ter|atender|prestar) outr")
_A_COMBINAR = re.compile(r"(?:salario|remuneracao|valor|ganhos|pagamento)[^.\n]{0,40}?(?:a combinar|a negociar|compativel com o mercado|competitiv[oa]|(?:conforme|de acordo com) (?:a )?experiencia|combinar na entrevista)")
_COMISSAO_FORTE = re.compile(r"(?:somente|apenas|so|100%|exclusivamente) (?:de |por |em )?comiss|\bsem (?:salario )?fixo\b|ganhos? ilimitados?|renda ilimitada|remuneracao (?:100% )?variavel")
_META_DE_VENDAS = re.compile(r"\bmetas? de vendas?\b|\bbater (?:as )?metas\b|\bvendas? de (?:planos|produtos|servicos|seguros|licencas)\b|\bprospeccao de clientes\b")
_PLANTAO = re.compile(r"\bplantao\b|\bplantoes\b|\bsobreaviso\b|\bon-?call\b|(?:fins?|finais) de semana e feriados|disponibilidade (?:para|de) (?:viajar|viagens?)|"
                      r"(?:necessidade|necessario|precisa) (?:de )?viajar|\bviagens? (?:frequentes|constantes|a servico|regulares)\b|\bviajar\b")
_ADICIONAL = re.compile(r"adicional|horas? extras?|banco de horas|compensacao|\bfolgas?\b|\bdiarias?\b|ajuda de custo|reembolso|periculosidade|sobreaviso remunerado")
_ANONIMA = re.compile(r"\b(?:empresa|cliente|consultoria|multinacional)\s+(?:confidencial|anonim\w+|sigilos\w+)|\bconfidencial\b|\b(?:nome da )?empresa nao (?:sera )?divulgad\w+|"
                      r"\bempresa (?:de (?:grande|medio|pequeno) porte|do (?:ramo|segmento|setor)|multinacional|lider|renomada|solida|reconhecida)\b|\bgrande empresa\b|"
                      r"\bcliente (?:de grande porte|do ramo|do segmento)\b")
_IDENTIFICA = re.compile(r"https?:|www\.|\bcnpj\b|@(?!gmail|hotmail|outlook|yahoo|bol\.|uol\.|live\.|icloud)")  # shortcut: só site, CNPJ ou e-mail da empresa contam como nome; o nome costuma ficar fora do texto colado
_TELEGRAM = re.compile(r"telegram|t\.me/")
_ORDEM_DA_GRAVIDADE = {GRAVE: 0, ATENCAO: 1, DUVIDA: 2}


def _pagamento(a):
    """A frase em que o anúncio pede dinheiro do candidato (sem 'não cobramos taxa' por perto), as que pedem dados ou prometem ganho fácil e a do Telegram."""
    achados = {}
    for inicio, fim in a.frases:
        base = a.base[inicio:fim]
        if _NAO_COBRA.search(base):
            continue
        sinais = " | ".join(filtro_golpe.sinais_de_golpe(base))
        for chave, existe in (("pagamento", "pagamento" in sinais or _PAGAMENTO_A_MAIS.search(base)), ("dados", "senha" in sinais), ("ganho", "ganho" in sinais)):
            if existe and chave not in achados:
                achados[chave] = _mostrar(a.original[inicio:fim])
    if "Telegram" in " | ".join(filtro_golpe.sinais_de_golpe(a.base)):  # O roteiro do golpe passa de uma frase para outra, então este confere o texto todo
        achados["telegram"] = a.achar(_TELEGRAM)[0]
    return achados


def _faz_tudo(a):
    """(áreas na ordem em que aparecem, a frase com mais áreas juntas) quando o anúncio mistura AREAS_DE_FAZ_TUDO ou mais; senão None."""
    primeiras = sorted((achado.start(), nome) for nome, padrao in _PADROES_AREAS for achado in [padrao.search(a.base)] if achado)
    if len(primeiras) < AREAS_DE_FAZ_TUDO:
        return None
    por_frase = [sum(1 for _, padrao in _PADROES_AREAS if padrao.search(a.base[inicio:fim])) for inicio, fim in a.frases]
    melhor = max(range(len(por_frase)), key=lambda i: (por_frase[i], -i))
    inicio, fim = a.frases[melhor]
    return [nome for _, nome in primeiras], _mostrar(a.original[inicio:fim])


def _alertas(a, salario, beneficios, contrato, nivel, anos, chaves_de_nivel):
    alertas = []
    golpes = _pagamento(a)
    if "pagamento" in golpes:
        alertas.append(Alerta("pagamento", GRAVE, "Pedido de pagamento do candidato", golpes["pagamento"],
                               "O anúncio parece pedir dinheiro de quem quer a vaga (taxa, curso, material ou “investimento” para começar). É golpe provável: ninguém sério cobra "
                               "para contratar. Não pague nem passe dados do cartão ou do banco.",
                               "Por que existe esse pagamento? Posso ver o contrato e o CNPJ da empresa antes de qualquer valor? (Sem uma resposta clara, não siga: pesquise a "
                               "empresa e denuncie a vaga no site onde ela foi publicada.)"))
    if "dados" in golpes:
        alertas.append(Alerta("dados", GRAVE, "Pede senha, código ou dados do cartão", golpes["dados"],
                               "Empresa de verdade não pede a sua senha, um código de verificação nem os dados do cartão para contratar. Esse é um padrão conhecido de golpe de falsa vaga.",
                               "Por que preciso informar isso agora? (Senha e código você não informa a ninguém.)"))
    if "ganho" in golpes:
        alertas.append(Alerta("ganho", GRAVE, "Promete ganho fácil", golpes["ganho"],
                               "Ganho alto por tarefa simples (curtir, avaliar, seguir) ou “renda extra garantida” é um padrão conhecido de golpe de falsa vaga.",
                               "Qual é o salário fixo, o tipo de contrato e o CNPJ da empresa?"))
    if "telegram" in golpes:
        alertas.append(Alerta("telegram", ATENCAO, "Leva a seleção para o Telegram", golpes["telegram"],
                               "Seleção por Telegram, com “código de seleção” ou uma recrutadora para procurar, é o roteiro de um golpe conhecido. " + AVISO_NEUTRO,
                               "Posso fazer a seleção pelo e-mail ou pelo site da empresa? Qual é o CNPJ e o site oficial?"))
    faz_tudo = _faz_tudo(a)
    if faz_tudo:
        areas, frase = faz_tudo
        alertas.append(Alerta("faz_tudo", ATENCAO, "Vaga faz-tudo (muitas áreas numa vaga só)", frase,
                               f"O anúncio mistura {len(areas)} áreas: {_lista(areas)}. Pode ser uma vaga que junta várias funções numa pessoa só, com salário de uma função só. " + AVISO_NEUTRO,
                               "Qual é a área principal da vaga e como o tempo se divide entre as outras? Existe uma equipe para cada área ou eu faria tudo sozinho?"))
    limite = _limite_de_anos(chaves_de_nivel)
    if anos and not anos.so_desejavel and limite and anos.valor >= limite:
        alertas.append(Alerta("experiencia_alta", ATENCAO, f"Experiência alta para o nível ({nivel.nome})", anos.frase,
                               f"Vagas desse nível costumam pedir menos de {_tempo(limite)} de experiência e o anúncio pede {_tempo(anos.valor)}. Pode ser uma vaga de nível mais alto "
                               "com nome de nível mais baixo (e salário do nível mais baixo). " + AVISO_NEUTRO,
                               "O nível da vaga é esse mesmo? Qual é a faixa salarial para essa experiência?"))
    if contrato == "PJ":
        frase, achado = a.achar(_EXCLUSIVIDADE)
        if not achado:
            frase, achado = a.achar(_HORARIO_FIXO)
        if achado:
            alertas.append(Alerta("pj_horario", ATENCAO, "PJ com horário fixo ou exclusividade", frase,
                                   "No contrato PJ a pessoa costuma ter liberdade de horário e de atender outros clientes. Horário fixo ou exclusividade lembram um emprego sem os "
                                   "direitos da CLT. " + AVISO_NEUTRO,
                                   "O contrato é PJ mesmo, sem carteira assinada? Posso atender outros clientes e definir o meu horário? Como ficam férias, 13º e impostos no valor combinado?"))
    if not salario.lower().startswith("r$"):
        frase, achado = a.achar(_A_COMBINAR)
        if achado:
            alertas.append(Alerta("a_combinar", DUVIDA, "Salário “a combinar”, sem faixa", frase,
                                   "O anúncio não diz quanto paga. Sem faixa, fica difícil saber se vale a pena antes da entrevista. " + AVISO_NEUTRO,
                                   "Qual é a faixa salarial da vaga (mínimo e máximo)?"))
    frase, forte = a.achar(_COMISSAO_FORTE)
    if not forte:
        frase, achado = a.achar(_META_DE_VENDAS)
    if forte or achado:
        alertas.append(Alerta("comissao", ATENCAO, "Comissão ou meta de vendas numa vaga de TI", frase,
                              ("O anúncio fala de ganho só por comissão ou de ganhos “ilimitados”: o valor no fim do mês fica incerto. " if forte else
                               "O anúncio fala de metas ou de venda de produtos e serviços. Numa vaga técnica, isso pode indicar uma vaga de vendas com nome de TI. ") + AVISO_NEUTRO,
                              "Existe salário fixo? Quanto? A parte variável vem de quê e qual é a meta? A função é técnica ou de vendas?"))
    frase, achado = a.achar(_PLANTAO)
    if achado and not _ADICIONAL.search(a.base):
        alertas.append(Alerta("plantao", ATENCAO, "Plantão ou viagem sem adicional citado", frase,
                               "O anúncio fala de plantão, sobreaviso ou viagem e não cita adicional, hora extra, folga, banco de horas nem diária. " + AVISO_NEUTRO,
                               "Como é a escala de plantão (frequência e sobreaviso) e como é paga: adicional, hora extra, folga ou banco de horas? E as viagens: há diárias e reembolso?"))
    frase, achado = a.achar(_ANONIMA)
    if achado and not _IDENTIFICA.search(a.base):
        alertas.append(Alerta("empresa", DUVIDA, "Empresa não identificada", frase,
                               "O anúncio esconde ou não diz o nome da empresa. Isso é comum em consultorias de RH, mas também em vagas falsas. O nome costuma ficar fora do texto colado: "
                               "confira no site da vaga. " + AVISO_NEUTRO,
                               "Qual é o nome da empresa (ou do cliente final) e o CNPJ? Posso pesquisar antes da entrevista?"))
    if not beneficios and not _BENEFICIO_GERAL.search(a.base):
        alertas.append(Alerta("sem_beneficio", DUVIDA, "Nenhum benefício citado", "",
                               "O anúncio não cita benefício nenhum (vale-refeição, vale-transporte, plano de saúde...). " + AVISO_NEUTRO,
                               "Quais benefícios a empresa oferece (vale-refeição, vale-transporte, plano de saúde)?"))
    return sorted(alertas, key=lambda x: _ORDEM_DA_GRAVIDADE[x.gravidade])


def texto_do_alerta(alerta):
    """Um alerta em linhas: o ícone e o título, a frase do anúncio, o motivo e o que perguntar."""
    citacao = f"“{alerta.frase}”" if alerta.frase else "não achei nenhuma frase sobre isso."
    return f"{alerta.gravidade} {alerta.titulo}\nNo anúncio: {citacao}\nPor que importa: {alerta.motivo}\nO que perguntar: {alerta.pergunta}"


# --- 6) Perguntas para o recrutador ---
_PERGUNTAS_QUE_FALTAM = {"salario": "Qual é a faixa salarial da vaga (mínimo e máximo)?", "contrato": "Qual é o tipo de contrato (CLT, PJ, temporário) e há período de experiência?",
                         "jornada": "Qual é o horário e a escala de trabalho (dias e horas por semana)?", "local": "Onde fica a vaga e o trabalho é presencial, híbrido ou remoto?",
                         "beneficios": "Quais benefícios a empresa oferece (vale-refeição, vale-transporte, plano de saúde)?"}
_TEMA_DO_ALERTA = {"a_combinar": "salario", "comissao": "salario", "sem_beneficio": "beneficios", "pj_horario": "contrato", "plantao": "jornada"}
_NAO_E_FERRAMENTA = frozenset({"Suporte técnico", "Suporte N1, N2 e N3", "Chamados (tickets)", "Help desk", "Service desk", "ITIL", "ITSM", "SLA", "Inglês", "Infraestrutura de TI", "Impressoras",
                               "Hardware e manutenção de computadores", "Formatação e instalação de sistema", "Segurança da informação", "Metodologias ágeis", "Backup", "Redes LAN e WAN",
                               "Banco de dados", "Nuvem (cloud)"})  # Área, processo ou idioma: a pergunta sobre ferramentas pula esses
_PERGUNTAS_DO_AMBIENTE = {"Remoto": "No trabalho remoto, a empresa fornece o computador e ajuda com a internet? Há horários de reunião fixos?",
                          "Híbrido": "No modelo híbrido, quantos dias por semana vou ao escritório e quais são eles?",
                          "Presencial": "O trabalho é 100% presencial ou há dias de trabalho remoto?"}


def _perguntas(alertas, ausentes, termos, modalidade):
    cobertos = {_TEMA_DO_ALERTA[x.id] for x in alertas if x.id in _TEMA_DO_ALERTA}
    perguntas = [x.pergunta for x in alertas]
    perguntas += [_PERGUNTAS_QUE_FALTAM[chave] for chave in ("salario", "contrato", "jornada", "local", "beneficios") if chave in ausentes and chave not in cobertos]
    ferramentas = [t.nome.split(" (")[0] for t in termos if t.nome not in _NAO_E_FERRAMENTA][:3]
    pergunta_de_ferramentas = ("Das tecnologias do anúncio (" + _lista(ferramentas) + "), quais são as mais usadas no dia a dia da vaga?") if ferramentas \
        else "Quais são as ferramentas, os sistemas e as tecnologias que vou usar no dia a dia?"
    perguntas += [pergunta_de_ferramentas, "Como é a equipe (quantas pessoas) e para quem eu respondo?"]
    if modalidade in _PERGUNTAS_DO_AMBIENTE:
        perguntas.append(_PERGUNTAS_DO_AMBIENTE[modalidade])
    perguntas += ["Como é um dia típico na vaga e o que se espera de mim nos primeiros 3 meses?", "Como é o processo seletivo: quantas etapas e em quanto tempo vem a resposta?",
                  "A empresa oferece treinamento, certificações ou plano de crescimento?"]
    return perguntas[:MAX_PERGUNTAS]


def texto_das_perguntas(resultado):
    """As perguntas prontas para colar numa mensagem ao recrutador."""
    return "Olá! Tenho interesse na vaga e queria tirar algumas dúvidas:\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(resultado.perguntas, 1))


# --- O resultado completo ---
def _termos(a):
    """Os termos do dicionário que aparecem no texto, na ordem em que aparecem, cada um uma vez só."""
    achados = [(achado.start(), i, termo) for i, termo in enumerate(TERMOS) for achado in [_PADROES[termo.nome].search(a.base)] if achado]
    return [termo for _, _, termo in sorted(achados, key=lambda x: x[:2])]


def decifrar(texto, curriculo=""):
    """Lê o anúncio (até MAX_TEXTO letras) e devolve o Resultado: nível, anos, termos, requisitos, condições, alertas, perguntas e, com o currículo, o que ele não cita.
    ErroDecifrador se o texto estiver vazio ou curto demais. Nada do que é colado é guardado."""
    if not isinstance(texto, str) or not texto.strip():
        raise ErroDecifrador("Cole o texto do anúncio da vaga na caixa e aperte Decifrar.")
    texto = unicodedata.normalize("NFC", texto).strip()
    if len(texto) < MINIMO_TEXTO:
        raise ErroDecifrador(f"O texto está curto demais ({len(texto)} letras) para eu ler. Cole o anúncio inteiro, com pelo menos {MINIMO_TEXTO} letras.")
    a = _Anuncio(texto[:MAX_TEXTO])
    anos = _anos(a)
    nivel, chaves_de_nivel = _nivel(a, anos)
    termos = _termos(a)
    linhas, ausentes, contrato, modalidade, salario, beneficios = _condicoes(a)
    alertas = _alertas(a, salario, beneficios, contrato, nivel, anos, chaves_de_nivel)
    limite = _limite_de_anos(chaves_de_nivel)
    aviso_anos = f"Parece alto para {nivel.nome}: vagas desse nível costumam pedir menos de {_tempo(limite)} de experiência." if anos and not anos.so_desejavel and limite and anos.valor >= limite else ""
    cv = unicodedata.normalize("NFC", curriculo)[:MAX_CURRICULO].strip() if isinstance(curriculo, str) else ""
    comparar = len(cv) >= MINIMO_CURRICULO
    cv_base = _base(cv)
    faltam = [t.nome for t in termos if not _PADROES[t.nome].search(cv_base)] if comparar else None
    return Resultado(len(texto), len(a.original), nivel, anos, aviso_anos, termos, a.requisitos(), linhas, ausentes, alertas,
                     _perguntas(alertas, ausentes, termos, modalidade), faltam, bool(cv) and not comparar)


# --- O texto do resultado (a janela do PC e o celular desenham os mesmos blocos) ---
def _mais(itens, limite):
    return [f"• {x}" for x in itens[:limite]] + ([f"• … e mais {len(itens) - limite}"] if len(itens) > limite else [])


def secoes(r, detalhado=True):
    """[(id, título, [blocos de texto])] na ordem da tela. Um bloco é um parágrafo (pode ter várias linhas); cada alerta é um bloco que começa pelo ícone.
    Com detalhado=False os termos saem só com o nome (para a cópia curta)."""
    n = r.nivel
    nivel = [f"Parece {n.nome} (só pela experiência pedida; o anúncio não diz o nível): {n.descricao}" if n.inferido else f"{n.nome}: {n.descricao}"]
    if n.frase:
        nivel.append(f"Frase do anúncio: “{n.frase}”")
    if n.outros:
        nivel.append("Também aparece no texto: " + _lista(n.outros) + ".")
    if r.anos:
        nivel.append(("Experiência pedida: " if not r.anos.so_desejavel else "Experiência só como desejável: ") + _tempo(r.anos.valor) + (f" (“{r.anos.frase}”)." if r.anos.frase != n.frase else "."))
    else:
        nivel.append("O anúncio não diz quantos anos de experiência pede.")
    if r.aviso_anos:
        nivel.append(f"{ATENCAO} {r.aviso_anos} Veja os sinais de alerta.")
    if not r.termos:
        termos = ["Nenhuma sigla ou tecnologia do dicionário do app apareceu no texto."]
    elif detalhado:
        termos = [f"{t.nome}\nO que é: {t.o_que_e}\nComo mostrar que conhece: {t.como_mostrar}" for t in r.termos[:MAX_TERMOS]]
        if len(r.termos) > MAX_TERMOS:
            termos.append(f"… e mais {len(r.termos) - MAX_TERMOS} termos que não cabem aqui.")
    else:
        termos = [", ".join(t.nome for t in r.termos)]
    q = r.requisitos
    marcado = bool(q.obrigatorio or q.desejavel)
    requisitos = []
    if not (marcado or q.sem_marcacao):
        requisitos.append("Não achei uma lista de requisitos no texto.")
    else:
        if not marcado:
            requisitos.append("O anúncio não separa o que é obrigatório do que é desejável: tudo está em “Sem marcação”. Pergunte ao recrutador o que é indispensável.")
        if q.obrigatorio:
            requisitos.append("Obrigatório (o anúncio marca):\n" + "\n".join(_mais(q.obrigatorio, MAX_ITENS)))
        if q.desejavel:
            requisitos.append("Desejável (o anúncio marca):\n" + "\n".join(_mais(q.desejavel, MAX_ITENS)))
        if q.sem_marcacao:
            requisitos.append("Sem marcação (o anúncio não diz se é obrigatório ou desejável):\n" + "\n".join(_mais(q.sem_marcacao, MAX_ITENS)))
    alertas = [texto_do_alerta(x) for x in r.alertas] or ["✔ Não achei sinais de alerta nos pontos que o app confere. Isso não garante que a vaga seja boa: pesquise a empresa."]
    saida = [("nivel", "1. Nível provável e experiência pedida", nivel),
             ("termos", f"2. Siglas e tecnologias que aparecem ({len(r.termos)})", termos),
             ("requisitos", "3. Obrigatório x desejável", requisitos),
             ("condicoes", "4. Contrato, salário, benefícios, jornada e local", ["\n".join(f"{rotulo}: {valor}" for rotulo, valor in r.condicoes)]),
             ("alertas", "5. Sinais de alerta (cada um é um sinal para perguntar, não uma prova)" if r.alertas else "5. Sinais de alerta", alertas),
             ("perguntas", "6. Perguntas para fazer ao recrutador", ["\n".join(f"{i}. {p}" for i, p in enumerate(r.perguntas, 1))])]
    if r.faltam is not None:
        aviso = "É só uma comparação de palavras: quem decide se você sabe mesmo é você. Ponha no currículo só o que é verdade."
        saida.append(("curriculo", "7. Tecnologias do anúncio que o seu currículo não cita",
                      [("O anúncio cita e o currículo não: " + _lista(r.faltam) + ".") if r.faltam else "O seu currículo cita todas as tecnologias do anúncio que o app reconhece.", aviso]))
    elif r.curriculo_curto:
        saida.append(("curriculo", "7. Tecnologias do anúncio que o seu currículo não cita", [f"O texto do currículo ficou curto demais para comparar (precisa de pelo menos {MINIMO_CURRICULO} letras)."]))
    return saida


def texto_do_resultado(r, detalhado=True):
    """O resultado todo em texto, para copiar."""
    blocos = [f"DECIFRADOR DE VAGA (li {r.lidas} de {r.total} letras do anúncio)"]
    for _id, titulo, paragrafos in secoes(r, detalhado):
        blocos.append(titulo + "\n\n" + "\n\n".join(paragrafos))
    return "\n\n".join(blocos)
