"""Cola de comandos de TI: cerca de 120 comandos de Windows (CMD e PowerShell), Linux, Git, redes e SQL, cada um com o que faz, um exemplo com
dados inventados e, quando o comando apaga, reinicia, derruba a rede ou muda permissão, um aviso de cuidado. Serve para consultar na hora do
chamado e para treinar (4 opções, as que você errou voltam na mesma sessão). O app só mostra e copia texto: nunca executa nenhum comando. Os
exemplos usam pastas e nomes de mentira (/tmp/teste, C:\\teste, projeto-teste, servico-teste) para nada de verdade ser apagado se alguém copiar
sem ler. No banco do app (meta) ficam só os totais de acertos e erros, neste computador. Sem IA e sem internet."""
import random
from collections import namedtuple

import modules.candidaturas as cand_db
from .utils import remover_acentos

PREFIXO = "cola_comandos:"
CHAVE_ACERTOS, CHAVE_ERROS = PREFIXO + "acertos", PREFIXO + "erros"
WINDOWS, LINUX, GIT, REDES, SQL = "Windows", "Linux", "Git", "Redes", "Banco de dados"
CATEGORIAS = (WINDOWS, LINUX, GIT, REDES, SQL)
TODAS = "Todas"  # Valor do filtro de categoria que não filtra nada
OPCOES = 4  # Na pergunta do treino: 1 certa e 3 da mesma categoria
REVISAO_APOS = 3  # O comando errado volta depois de tantas outras perguntas

Comando = namedtuple("Comando", "id categoria comando faz exemplo cuidado", defaults=("",))
# Dentro do texto do comando, <entre sinais> é o que você troca pelo seu valor; o exemplo nunca tem isso. O id completo é o prefixo da categoria + o
# da linha. Em cada linha: (id, comando, o que faz, exemplo, cuidado opcional). O texto do "o que faz" é a pergunta do treino: não pode citar o comando.
# shortcut: conteúdo fixo no código, revisar a cada versão grande do Windows, do Git ou das distribuições Linux
_DADOS = {
    WINDOWS: [
        ("ipconfig", "ipconfig", "Mostra o endereço IP, a máscara e o gateway de cada placa de rede.", "ipconfig | findstr IPv4"),
        ("ipconfig_all", "ipconfig /all", "Mostra todos os detalhes da rede: endereço MAC, DHCP, servidores DNS e nome do computador.", "ipconfig /all"),
        ("ipconfig_dns", "ipconfig /flushdns", "Limpa a memória de nomes (cache DNS) do Windows; resolve site que abre no lugar errado.", "ipconfig /flushdns"),
        ("ipconfig_release", "ipconfig /release", "Solta o endereço IP que a placa recebeu do roteador (DHCP); com /renew ela pede outro.",
         'ipconfig /release "Ethernet de teste"', "Cuidado: a conexão cai até você pedir outro IP com ipconfig /renew."),
        ("ping", "ping <destino>", "Testa se outro computador ou site responde e mede o tempo da resposta (4 tentativas).", "ping 192.168.1.1"),
        ("tracert", "tracert <destino>", "Mostra por quais roteadores (saltos) o pacote passa até chegar ao destino.", "tracert example.com"),
        ("nslookup", "nslookup <nome>", "Pergunta ao servidor DNS qual é o endereço IP de um nome de site.", "nslookup example.com"),
        ("netstat", "netstat -ano", "Lista as conexões e as portas abertas, com o número (PID) do programa que usa cada uma.", "netstat -ano | findstr :443"),
        ("whoami", "whoami", r"Mostra o usuário que está logado, no formato domínio\usuário.", "whoami /groups"),
        ("systeminfo", "systeminfo", "Mostra a versão do Windows, a memória, a data da instalação e as atualizações instaladas.", r"systeminfo > C:\teste\sistema.txt"),
        ("sfc", "sfc /scannow", "Verifica os arquivos do sistema e conserta os que estão corrompidos (abra como administrador).", "sfc /scannow"),
        ("chkdsk", "chkdsk <letra>: /f", "Verifica o disco e corrige erros do sistema de arquivos; sem o /f ele só mostra os problemas.", "chkdsk C:",
         "Cuidado: com /f no disco do Windows (C:) ele pede para agendar para o próximo reinício, e o computador demora para ligar."),
        ("dism", "DISM /Online /Cleanup-Image /RestoreHealth", "Repara a imagem do Windows baixando os arquivos bons; use quando o sfc não resolve.",
         "DISM /Online /Cleanup-Image /RestoreHealth"),
        ("gpupdate", "gpupdate /force", "Reaplica na hora as políticas de grupo (GPO) do domínio neste computador.", "gpupdate /force",
         "Cuidado: pode perguntar se você quer sair da conta ou reiniciar; responda N se tiver trabalho aberto."),
        ("gpresult", "gpresult /r", "Mostra quais políticas de grupo (GPO) estão valendo para o usuário e para o computador.", "gpresult /r"),
        ("tasklist", "tasklist", "No CMD: lista os programas (processos) em execução, com o PID de cada um.", "tasklist | findstr /i chrome"),
        ("taskkill", "taskkill /IM <programa.exe> /F", "Encerra um programa pelo nome; o /F força o fechamento.", "taskkill /IM programa-teste.exe /F",
         "Cuidado: o /F fecha na marra e o que não foi salvo nesse programa se perde."),
        ("net_user_dominio", "net user <usuario> /domain", "Mostra os dados de um usuário do domínio: grupos, último logon e se a senha expira.", "net user ana.teste /domain"),
        ("net_user_senha", "net user <usuario> *", "Troca a senha de uma conta local; o Windows pede a senha nova duas vezes, sem mostrar na tela.", "net user ana.teste *",
         "Cuidado: a pessoa só entra com a senha nova, e a senha antiga deixa de valer na hora."),
        ("net_use", r"net use <letra>: \\<servidor>\<pasta>", "Liga uma pasta compartilhada da rede a uma letra de unidade, como o Z:.", r"net use Z: \\servidor-teste\publico"),
        ("net_stop", "net stop <servico>", "Para um serviço do Windows pelo nome (ex.: spooler, a fila de impressão); com start no lugar de stop, ele liga.",
         "net stop servico-teste", "Cuidado: o que depende desse serviço para de funcionar até ele ser ligado de novo."),
        ("shutdown_r", r"shutdown /r /t <segundos> /m \\<computador>", "Reinicia um computador da rede depois de alguns segundos; o /m escolhe a máquina.",
         r"shutdown /r /t 60 /m \\pc-teste01",
         "Cuidado: reinicia a máquina sem pedir confirmação e quem estiver usando perde o que não salvou; cancele com shutdown /a."),
        ("shutdown_a", "shutdown /a", "Cancela um desligamento ou um reinício que estava agendado.", "shutdown /a"),
        ("get_process", "Get-Process", "No PowerShell: lista os processos em execução, com uso de CPU e de memória.",
         "Get-Process | Sort-Object CPU -Descending | Select-Object -First 5"),
        ("get_service", "Get-Service", "No PowerShell: lista os serviços do Windows e mostra quais estão rodando ou parados.", "Get-Service | Where-Object Status -eq 'Running'"),
        ("restart_service", "Restart-Service -Name <servico>", "No PowerShell: reinicia um serviço do Windows (abra como administrador).", "Restart-Service -Name servico-teste",
         "Cuidado: o serviço fica fora do ar por alguns instantes, junto com tudo que depende dele."),
        ("get_eventlog", "Get-EventLog -LogName <log> -Newest <quantos>", "No PowerShell 5.1: mostra os últimos eventos de um log do Windows (no 7, use o Get-WinEvent).",
         "Get-EventLog -LogName System -EntryType Error -Newest 10"),
        ("get_childitem", "Get-ChildItem <pasta> -Recurse -Filter <padrao>", "No PowerShell: procura arquivos pelo nome dentro de uma pasta e de todas as subpastas.",
         r"Get-ChildItem C:\teste -Recurse -Filter *.log"),
        ("test_netconnection", "Test-NetConnection <servidor> -Port <porta>", "No PowerShell: testa se uma porta de um servidor está aberta (o substituto do telnet).",
         "Test-NetConnection example.com -Port 443"),
        ("robocopy", "robocopy <origem> <destino> /E", "Copia uma pasta inteira, com as subpastas; é a ferramenta do Windows para cópias grandes e backups.",
         r"robocopy C:\teste\origem C:\teste\destino /E"),
        ("robocopy_mir", "robocopy <origem> <destino> /MIR", "Deixa o destino igual à origem: copia o que falta e apaga lá o que não existe na origem.",
         r"robocopy C:\teste\origem C:\teste\destino /MIR /L", "Cuidado: apaga arquivos no destino; rode antes com /L, que só lista o que seria feito."),
        ("del", "del <arquivo>", "No CMD: apaga um arquivo sem passar pela lixeira.", r"del C:\teste\antigo.tmp",
         "Cuidado: não tem lixeira nem desfazer; confira o nome antes de apertar Enter."),
        ("rmdir", "rmdir /s /q <pasta>", "No CMD: apaga uma pasta e tudo o que existe dentro dela, sem perguntar.", r"rmdir /s /q C:\teste\antiga",
         "Cuidado: apaga tudo sem confirmação e sem lixeira; um caminho errado apaga o que não devia."),
    ],
    LINUX: [
        ("pwd", "pwd", "Mostra em qual pasta você está agora.", "pwd"),
        ("ls", "ls -la <pasta>", "Lista arquivos e pastas, inclusive os ocultos, com permissões, dono, tamanho e data.", "ls -la /tmp/teste"),
        ("cd", "cd <pasta>", "Entra em outra pasta (.. sobe um nível; sem nada, volta para a sua pasta pessoal).", "cd /tmp/teste"),
        ("mkdir", "mkdir -p <pasta>", "Cria uma pasta e, se faltarem, as pastas de cima também.", "mkdir -p /tmp/teste/relatorios/2026"),
        ("cp", "cp -r <origem> <destino>", "Copia arquivos ou pastas; o -r serve para copiar uma pasta com tudo o que tem dentro.", "cp -r /tmp/teste/origem /tmp/teste/copia",
         "Cuidado: um arquivo que já exista no destino é sobrescrito sem avisar; o -i pergunta antes."),
        ("mv", "mv <origem> <destino>", "Move ou renomeia um arquivo ou uma pasta.", "mv /tmp/teste/antigo.txt /tmp/teste/novo.txt",
         "Cuidado: se o destino já existe, ele é sobrescrito sem avisar; o -i pergunta antes."),
        ("rm", "rm <arquivo>", "Apaga um arquivo; no terminal do Linux não existe lixeira.", "rm /tmp/teste/velho.txt",
         "Cuidado: não tem como desfazer; confira o nome antes de apertar Enter."),
        ("rm_r", "rm -r <pasta>", "Apaga uma pasta e tudo o que há dentro dela.", "rm -r /tmp/teste/antiga",
         "Cuidado: sem lixeira nem desfazer; nunca use rm -rf com / ou * sem ter certeza do caminho."),
        ("cat", "cat <arquivo>", "Mostra o conteúdo de um arquivo de texto na tela.", "cat /etc/hostname"),
        ("tail_f", "tail -f <arquivo>", "Mostra o final de um arquivo e acompanha as linhas novas em tempo real, bom para logs (Ctrl+C sai).", "tail -f /var/log/syslog"),
        ("grep", 'grep -rn "<texto>" <pasta>', "Procura um texto dentro dos arquivos de uma pasta e mostra o arquivo e a linha onde achou.", 'grep -rn "timeout" /var/log'),
        ("find", 'find <pasta> -name "<padrao>"', "Procura arquivos pelo nome dentro de uma pasta e de todas as subpastas.", 'find /tmp/teste -name "*.log"'),
        ("chmod_755", "chmod 755 <arquivo>", "Muda as permissões: o dono lê, escreve e executa; o grupo e os outros só leem e executam.", "chmod 755 /tmp/teste/script.sh",
         "Cuidado: permissão aberta demais é risco de segurança (evite 777), e o -R mexe em tudo dentro da pasta."),
        ("chmod_x", "chmod +x <arquivo>", "Dá permissão de execução a um arquivo, como um script.", "chmod +x /tmp/teste/script.sh",
         "Cuidado: só deixe executável o que você conhece e em que confia."),
        ("chown", "chown <usuario>:<grupo> <arquivo>", "Muda o dono e o grupo de um arquivo ou de uma pasta.", "sudo chown ana:equipe /tmp/teste/relatorio.txt",
         "Cuidado: com o -R vale para tudo dentro da pasta; um erro pode travar um serviço ou o sistema."),
        ("sudo", "sudo <comando>", "Executa um comando com poderes de administrador (root), se o seu usuário tiver permissão.", "sudo ls /root",
         "Cuidado: o comando depois do sudo roda sem as travas de segurança; leia antes de apertar Enter."),
        ("id", "id", "Mostra o seu usuário, o número dele (UID) e os grupos a que ele pertence.", "id"),
        ("ps", "ps aux", "Lista todos os processos em execução, com dono, uso de CPU e de memória.", "ps aux | grep ssh"),
        ("top", "top", "Mostra os processos em tempo real, do que mais usa CPU para o que menos usa (q sai).", "top"),
        ("kill", "kill <PID>", "Pede a um processo que encerre, usando o número dele (PID); com -9 ele é forçado.",
         "sleep 300 & kill $!   # $! é o PID do último comando em segundo plano", "Cuidado: confira o PID antes; matar o processo errado pode derrubar um serviço ou o sistema."),
        ("df", "df -h", "Mostra o espaço usado e livre de cada disco (o -h escreve em MB e GB).", "df -h"),
        ("du", "du -sh <pasta>", "Mostra o tamanho total de uma pasta.", "du -sh /var/log"),
        ("free", "free -h", "Mostra a memória RAM e a área de troca (swap), usadas e livres.", "free -h"),
        ("systemctl_status", "systemctl status <servico>", "Mostra se um serviço está rodando, desde quando e em que estado (ativo, parado ou com falha).", "systemctl status ssh"),
        ("systemctl_restart", "sudo systemctl restart <servico>", "Reinicia um serviço (por exemplo nginx ou ssh).", "sudo systemctl restart servico-teste",
         "Cuidado: o serviço fica fora do ar por instantes; reiniciar o ssh por engano pode cortar o seu acesso remoto."),
        ("systemctl_enable", "sudo systemctl enable --now <servico>", "Liga o serviço agora e faz com que ele inicie junto com o sistema.", "sudo systemctl enable --now servico-teste"),
        ("journalctl", "journalctl -u <servico> -n 50", "Mostra o log de um serviço: as últimas 50 linhas.", "journalctl -u ssh -n 50"),
        ("ssh", "ssh <usuario>@<servidor>", "Entra no terminal de outro computador de forma segura (porta 22 por padrão).", "ssh ana@192.168.1.50"),
        ("scp", "scp <arquivo> <usuario>@<servidor>:<pasta>", "Copia um arquivo para outro computador pelo SSH.", "scp /tmp/teste/relatorio.txt ana@192.168.1.50:/tmp/teste/"),
        ("tar_c", "tar -czvf <arquivo.tar.gz> <pasta>", "Compacta uma pasta inteira em um único arquivo comprimido (formato gzip).", "tar -czvf /tmp/teste/backup.tar.gz /tmp/teste/dados"),
        ("tar_x", "tar -xzvf <arquivo.tar.gz> -C <pasta>", "Extrai um arquivo compactado dentro de uma pasta (que precisa existir).", "tar -xzvf /tmp/teste/backup.tar.gz -C /tmp/teste/restaurado"),
        ("curl", "curl -o <arquivo> <url>", "Baixa o conteúdo de um endereço da internet e salva num arquivo.", "curl -o /tmp/teste/pagina.html https://example.com"),
        ("apt_update", "sudo apt update", "Atualiza a lista dos pacotes disponíveis (Debian e Ubuntu), sem instalar nada.", "sudo apt update"),
        ("apt_upgrade", "sudo apt upgrade", "Atualiza os programas instalados para as versões novas.", "apt upgrade --dry-run",
         "Cuidado: troca versões de programas e pode pedir reinício; em servidor, faça fora do horário de uso."),
        ("lsof", "sudo lsof -i :<porta>", "Mostra qual programa está usando uma porta de rede.", "sudo lsof -i :8080"),
        ("crontab", "crontab -l", "Lista as tarefas agendadas do seu usuário (para editar, use a opção -e).", "crontab -l"),
    ],
    GIT: [
        ("init", "git init", "Cria um repositório novo na pasta atual.", "git init projeto-teste"),
        ("clone", "git clone <url>", "Baixa uma cópia completa de um repositório, com todo o histórico.", "git clone https://git.example.com/equipe/projeto-teste.git"),
        ("status", "git status", "Mostra o que mudou: arquivos alterados, preparados para o commit e novos.", "git status"),
        ("add_arquivo", "git add <arquivo>", "Prepara as mudanças de um arquivo para entrarem no próximo commit.", "git add README.md"),
        ("add_tudo", "git add .", "Prepara todas as mudanças da pasta atual de uma vez.", "git add .",
         "Cuidado: pode incluir o que você não queria (senhas, arquivo .env, arquivos enormes); confira com git status."),
        ("commit", 'git commit -m "<mensagem>"', "Registra no histórico as mudanças preparadas, com uma mensagem que explica o porquê.", 'git commit -m "Corrige o erro de login"'),
        ("commit_amend", "git commit --amend", "Corrige o último commit: muda a mensagem ou inclui um arquivo esquecido.", 'git -C projeto-teste commit --amend -m "Corrige o login"',
         "Cuidado: reescreve o último commit; se ele já foi enviado ao servidor, evite (exigiria um push forçado)."),
        ("diff", "git diff", "Mostra, linha a linha, as mudanças que ainda não foram preparadas.", "git diff"),
        ("log", "git log", "Mostra o histórico de commits: autor, data e mensagem de cada um.", "git log -n 5"),
        ("log_graph", "git log --oneline --graph", "Mostra o histórico resumido, um commit por linha, com o desenho dos branches.", "git log --oneline --graph --all"),
        ("branch", "git branch", "Lista os branches (ramos) do repositório; o atual vem marcado com *.", "git branch"),
        ("switch_c", "git switch -c <nome>", "Cria um branch novo e já passa a trabalhar nele.", "git switch -c recurso-login"),
        ("switch", "git switch <branch>", "Muda para outro branch que já existe.", "git switch recurso-teste"),
        ("merge", "git merge <branch>", "Junta no branch atual as mudanças de outro branch.", "git merge recurso-teste"),
        ("rebase", "git rebase <branch>", "Reaplica os seus commits por cima de outro branch, deixando o histórico em linha reta.", "git rebase recurso-teste",
         "Cuidado: reescreve o histórico; nunca faça rebase de commits que outras pessoas já baixaram."),
        ("fetch", "git fetch", "Baixa as novidades do servidor sem mexer nos arquivos da sua pasta.", "git fetch origin"),
        ("pull", "git pull", "Baixa as novidades do servidor e já junta no seu branch atual.", "git pull origin main"),
        ("push", "git push", "Envia os seus commits para o servidor remoto.", "git push origin recurso-teste"),
        ("push_force", "git push --force-with-lease", "Envia mesmo depois de reescrever o histórico, mas só se ninguém tiver enviado nada antes de você.",
         "git -C projeto-teste push --force-with-lease origin recurso-teste",
         "Cuidado: sobrescreve o histórico no servidor e pode apagar o trabalho de outras pessoas; use só no seu branch."),
        ("stash", 'git stash push -m "<mensagem>"', "Guarda numa gaveta as mudanças ainda não commitadas e deixa a pasta limpa.", 'git -C projeto-teste stash push -m "login em andamento"'),
        ("stash_pop", "git stash pop", "Traz de volta as mudanças guardadas na gaveta e as tira de lá.", "git -C projeto-teste stash pop"),
        ("reset_soft", "git reset --soft HEAD~1", "Desfaz o último commit, mas mantém as mudanças preparadas: nada se perde.", "git -C projeto-teste reset --soft HEAD~1"),
        ("reset_hard", "git reset --hard <commit>", "Volta tudo para um commit e descarta as mudanças que ainda não foram commitadas.", "git -C projeto-teste reset --hard HEAD~1",
         "Cuidado: apaga o que você ainda não commitou, sem volta; confira antes com git status."),
        ("restore", "git restore <arquivo>", "Descarta as mudanças de um arquivo e volta ao que está no último commit.", "git -C projeto-teste restore README.md",
         "Cuidado: as mudanças descartadas não voltam; confira antes com git diff."),
        ("restore_staged", "git restore --staged <arquivo>", "Tira um arquivo da área de preparação sem perder as mudanças feitas nele.", "git restore --staged README.md"),
        ("clean", "git clean -fd", "Apaga os arquivos e as pastas novos que o repositório ainda não acompanha.", "git -C projeto-teste clean -fd",
         "Cuidado: apaga de verdade, sem lixeira; antes rode git clean -nd, que só mostra o que seria apagado."),
        ("revert", "git revert <commit>", "Cria um commit novo que desfaz um commit antigo, sem reescrever o histórico.", "git revert a1b2c3d"),
    ],
    REDES: [
        ("ping", "ping -c 4 <destino>", "No Linux: testa se um endereço responde, mandando 4 pacotes (no Windows a opção é -n).", "ping -c 4 192.168.1.1"),
        ("traceroute", "traceroute <destino>", "No Linux: mostra os roteadores (saltos) do caminho até o destino; no Windows o nome é outro.", "traceroute example.com"),
        ("dig", "dig <nome>", "Consulta o DNS e mostra a resposta completa: endereço, tempo e servidor que respondeu.", "dig example.com"),
        ("dig_short", "dig +short <nome>", "Consulta o DNS e mostra só a resposta, sem o resto das informações.", "dig +short example.com"),
        ("dig_mx", "dig <dominio> MX", "Mostra os servidores de e-mail (registros MX) de um domínio.", "dig example.com MX"),
        ("ip_a", "ip a", "Mostra as placas de rede do Linux e os endereços de cada uma.", "ip a"),
        ("ip_route", "ip route", "Mostra a tabela de rotas, inclusive o gateway padrão (a linha default via).", "ip route"),
        ("ss", "ss -tulpn", "Lista as portas TCP e UDP em que o computador está escutando, e o programa de cada uma.", "ss -tulpn"),
        ("arp", "arp -a", "Mostra os endereços IP e MAC dos equipamentos com que o seu computador já falou na rede.", "arp -a"),
        ("curl_i", "curl -I <url>", "Pede só o cabeçalho de uma página: mostra o código de resposta (200, 301, 404) sem baixar o resto.", "curl -I https://example.com"),
        ("nc", "nc -zv <servidor> <porta>", "Testa se uma porta específica de um servidor aceita conexão, sem enviar dados.", "nc -zv example.com 443"),
        ("nmap", "nmap -p <portas> <servidor>", "Varre várias portas de um equipamento e mostra quais estão abertas.", "nmap -p 22,80,443 localhost",
         "Cuidado: só use em equipamentos seus ou com autorização; escanear a rede dos outros pode ser crime."),
        ("ufw", "sudo ufw status", "Mostra se o firewall do Ubuntu está ligado e quais regras estão valendo.", "sudo ufw status"),
        ("ip_link_down", "sudo ip link set <placa> down", "Desliga uma placa de rede (com up no lugar de down, liga de novo).", "sudo ip link set eth-teste down",
         "Cuidado: derruba a conexão dessa placa; se você está conectado por ssh, perde o acesso."),
    ],
    SQL: [
        ("select_tudo", "SELECT * FROM <tabela>;", "Mostra todas as colunas e todas as linhas de uma tabela.", "SELECT * FROM clientes;"),
        ("select_where", "SELECT <colunas> FROM <tabela> WHERE <condicao>;", "Mostra só as linhas que atendem a uma condição.",
         "SELECT nome, email FROM clientes WHERE cidade = 'Curitiba';"),
        ("select_order", "SELECT * FROM <tabela> ORDER BY <coluna> DESC LIMIT <n>;", "Mostra as primeiras linhas já ordenadas, da maior para a menor (no SQL Server, o LIMIT vira TOP).",
         "SELECT * FROM vendas ORDER BY valor DESC LIMIT 5;"),
        ("count", "SELECT COUNT(*) FROM <tabela>;", "Conta quantas linhas a tabela tem.", "SELECT COUNT(*) FROM pedidos;"),
        ("group_by", "SELECT <coluna>, COUNT(*) FROM <tabela> GROUP BY <coluna>;", "Agrupa as linhas pelo valor de uma coluna e conta quantas há em cada grupo.",
         "SELECT cidade, COUNT(*) FROM clientes GROUP BY cidade;"),
        ("join", "SELECT <colunas> FROM <tabela1> JOIN <tabela2> ON <ligacao>;", "Junta duas tabelas pela coluna que elas têm em comum e mostra os dados lado a lado.",
         "SELECT p.numero, c.nome FROM pedidos p JOIN clientes c ON c.id = p.cliente_id;"),
        ("distinct", "SELECT DISTINCT <coluna> FROM <tabela>;", "Mostra cada valor de uma coluna uma única vez, sem repetir.", "SELECT DISTINCT cidade FROM clientes;"),
        ("insert", "INSERT INTO <tabela> (<colunas>) VALUES (<valores>);", "Acrescenta uma linha nova na tabela.",
         "INSERT INTO clientes_teste (nome, email) VALUES ('Ana Exemplo', 'ana@example.com');"),
        ("update", "UPDATE <tabela> SET <coluna> = <valor> WHERE <condicao>;", "Muda os dados das linhas que atendem à condição.",
         "UPDATE clientes_teste SET cidade = 'Curitiba' WHERE id = 7;",
         "Cuidado: sem o WHERE a mudança vale para TODAS as linhas; teste antes com um SELECT usando o mesmo WHERE."),
        ("delete", "DELETE FROM <tabela> WHERE <condicao>;", "Apaga as linhas que atendem à condição.", "DELETE FROM clientes_teste WHERE id = 7;",
         "Cuidado: sem o WHERE apaga todas as linhas; confira antes com um SELECT e, se puder, use uma transação."),
        ("drop", "DROP TABLE <tabela>;", "Apaga a tabela inteira, com a estrutura e todos os dados.", "DROP TABLE clientes_teste;",
         "Cuidado: não tem como desfazer sem backup; confira o nome da tabela e o banco em que você está."),
        ("create", "CREATE TABLE <tabela> (<colunas e tipos>);", "Cria uma tabela nova.",
         "CREATE TABLE clientes_teste (id INTEGER PRIMARY KEY, nome VARCHAR(100), cidade VARCHAR(50));"),
        ("alter", "ALTER TABLE <tabela> ADD <coluna> <tipo>;", "Acrescenta uma coluna numa tabela que já existe.", "ALTER TABLE clientes_teste ADD telefone VARCHAR(20);"),
        ("index", "CREATE INDEX <nome> ON <tabela> (<coluna>);", "Cria um índice que acelera as buscas pela coluna (mas deixa a gravação um pouco mais lenta).",
         "CREATE INDEX idx_clientes_teste_cidade ON clientes_teste (cidade);"),
    ],
}
_PREFIXO_DO_ID = {WINDOWS: "win", LINUX: "lin", GIT: "git", REDES: "rede", SQL: "sql"}
COMANDOS = tuple(Comando(f"{_PREFIXO_DO_ID[categoria]}_{linha[0]}", categoria, *linha[1:]) for categoria, linhas in _DADOS.items() for linha in linhas)
_POR_ID = {c.id: c for c in COMANDOS}


def comando(id_do_comando):
    if id_do_comando not in _POR_ID:
        raise ValueError(f"comando desconhecido: {id_do_comando}")
    return _POR_ID[id_do_comando]


# --- Consulta ---
def _norm(texto):
    return remover_acentos(texto).lower()


# O comando e o texto todo (comando + o que faz), já sem acento e em minúsculas
_INDICE = {c.id: (_norm(c.comando), _norm(f"{c.comando} {c.faz}")) for c in COMANDOS}


def buscar(texto="", categoria=TODAS):
    """Comandos que combinam com o texto, na ordem da lista: cada palavra digitada tem que aparecer no comando ou no que ele faz, sem acento e sem
    diferenciar maiúscula. Quem tem as palavras no próprio comando vem antes de quem só as tem na descrição. Sem texto, devolve todos da categoria."""
    todas = categoria in (None, "", TODAS)
    if not todas and categoria not in CATEGORIAS:
        raise ValueError(f"categoria desconhecida: {categoria}")
    # shortcut: acha pedaço de texto, não corrige erro de digitação; trocar por busca aproximada se a lista passar de uns 300 comandos
    palavras = _norm(texto).split()
    achados = [c for c in COMANDOS if (todas or c.categoria == categoria) and all(p in _INDICE[c.id][1] for p in palavras)]
    return sorted(achados, key=lambda c: not all(p in _INDICE[c.id][0] for p in palavras))


# --- Treino ---
Pergunta = namedtuple("Pergunta", "comando opcoes certa")  # certa = posição (0 a 3) do comando certo dentro de opcoes
Resultado = namedtuple("Resultado", "acertou certo escolhido")


def montar_pergunta(comando_certo, rng=None):
    """A pergunta do treino: o que o comando faz e 4 opções, a certa e 3 da mesma categoria, em ordem sorteada. `rng` é um random.Random
    (com semente, o sorteio sai sempre igual; sem ele, é sorteio de verdade)."""
    rng = rng or random
    outros = [c for c in COMANDOS if c.categoria == comando_certo.categoria and c.comando != comando_certo.comando]
    opcoes = rng.sample(outros, OPCOES - 1) + [comando_certo]
    rng.shuffle(opcoes)
    return Pergunta(comando_certo, tuple(opcoes), opcoes.index(comando_certo))


class Sessao:
    """Uma rodada de treino, só na memória. As perguntas saem em ordem sorteada, sem repetir até acabarem todos os comandos; o que você errou volta
    depois de REVISAO_APOS perguntas e continua voltando até você acertar. Os totais de sempre vão para o banco a cada resposta."""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.acertos = self.erros = 0
        self.pergunta = None  # A pergunta aberta (ainda sem resposta)
        self._baralho = []  # Ids que ainda não saíram nesta volta
        self._revisar = []  # [id, quantas perguntas faltam para voltar] dos que você errou

    def proxima(self):
        devido = next((r for r in self._revisar if r[1] <= 0), None)
        if devido:
            self._revisar.remove(devido)
            id_do_comando = devido[0]
        else:
            if not self._baralho:
                self._baralho = [c.id for c in COMANDOS]
                self.rng.shuffle(self._baralho)
            id_do_comando = self._baralho.pop()
        for r in self._revisar:
            r[1] -= 1
        self.pergunta = montar_pergunta(comando(id_do_comando), self.rng)
        return self.pergunta

    def responder(self, posicao):
        """Confere a opção escolhida (0 a 3), soma no placar e no banco e devolve Resultado(acertou, certo, escolhido)."""
        p = self.pergunta
        if p is None:
            raise ValueError("Não há pergunta aberta: peça a próxima.")
        if not 0 <= posicao < len(p.opcoes):
            raise ValueError(f"opção inexistente: {posicao}")
        acertou = posicao == p.certa
        self.pergunta = None
        self._revisar = [r for r in self._revisar if r[0] != p.comando.id]
        if acertou:
            self.acertos += 1
        else:
            self.erros += 1
            self._revisar.append([p.comando.id, REVISAO_APOS])
        registrar(acertou)
        return Resultado(acertou, p.comando, p.opcoes[posicao])


# --- Totais de sempre (no banco do app) ---
def _numero(chave):
    try:
        return max(0, int(cand_db.meta_obter(chave, 0)))
    except (TypeError, ValueError):
        return 0  # Valor estragado no banco: recomeça do zero em vez de travar o treino


def totais():
    """(acertos, erros) de todas as sessões."""
    return _numero(CHAVE_ACERTOS), _numero(CHAVE_ERROS)


def registrar(acertou):
    chave = CHAVE_ACERTOS if acertou else CHAVE_ERROS
    cand_db.meta_salvar(chave, _numero(chave) + 1)


def texto_total():
    acertos, erros = totais()
    return f"Você já acertou {acertos} de {acertos + erros}"
