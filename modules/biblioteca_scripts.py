"""Biblioteca de scripts de TI: 36 scripts curtos de PowerShell, Bash e Python para quem trabalha com suporte e infraestrutura, cada um com para que serve, quando usar, o
código (até 40 linhas, com comentários), como funciona, como testar com segurança, os cuidados e como explicar na entrevista. Todo script só consulta ou nasce em modo
ensaio (mostra o que faria e só age se você pedir de propósito). O app NUNCA executa nenhum deles: só mostra e copia texto. conferir_script procura padrões perigosos
(baixar e executar, desligar proteção, esconder comando, mexer em senha, varrer rede, apagar sem ensaio...) por regras simples, e os testes a aplicam a todos os scripts.
No banco do app ficam só as marcas 'Já estudei'. Sem IA e sem internet."""
import re
from collections import namedtuple

import modules.candidaturas as cand_db
from .utils import remover_acentos

PREFIXO = "biblioteca_scripts:"
POWERSHELL, BASH, PYTHON = "PowerShell", "Bash", "Python"
LINGUAGENS = (POWERSHELL, BASH, PYTHON)
TODAS = "Todas"  # Valor dos filtros que não filtra nada
CATEGORIAS = ("Arquivos e disco", "Usuários e contas", "Rede", "Logs e eventos", "Inventário", "Backup e rotina", "Limpeza em modo seguro")
NIVEIS = {1: "Nível 1 (básico)", 2: "Nível 2 (intermediário)"}
MODO_LEITURA, MODO_ENSAIO = "leitura", "ensaio"
MODOS = {MODO_LEITURA: "🔒 Só consulta: não altera arquivos nem configurações.",
         MODO_ENSAIO: "🛡 Ensaio ligado por padrão: só age de verdade se você pedir de propósito (um parâmetro ou uma mudança no script)."}
TITULO = "📃 Biblioteca de scripts de TI"
AVISO = ("Scripts escritos de memória e conferidos só quanto à sintaxe. Teste num computador de laboratório antes de usar em máquina de verdade. "
         "Este app nunca executa nenhum script.")
OUTRAS_FUNCOES = ("Já existem a Cola de comandos de TI (comandos soltos, de uma linha) e o Praticar SQL (consultas): aqui são scripts inteiros, com explicação.")
LIMITES = ("Os nomes de comandos, opções e eventos foram escritos de memória e mudam com a versão do Windows, do PowerShell e da distribuição Linux: confira na documentação "
           "oficial. Nos scripts de PowerShell os textos que aparecem na tela estão sem acento de propósito, porque o Windows PowerShell mais antigo pode embaralhar acentos "
           "de arquivos salvos em UTF-8 sem BOM. Se o Windows bloquear arquivos .ps1, não mexa na política de segurança do computador de trabalho: teste no laboratório.")

Script = namedtuple("Script", "id titulo linguagem nivel categoria modo serve quando codigo funciona testar cuidados pergunta explicacao")


def _s(id_do_script, titulo, linguagem, nivel, categoria, modo, serve, quando, codigo, funciona, testar, cuidados, pergunta, explicacao):
    return Script(id_do_script, titulo, linguagem, nivel, categoria, modo, serve, quando, codigo.strip("\n"), tuple(funciona), tuple(testar), tuple(cuidados), pergunta, explicacao)


# --- Conferência de segurança: regras simples, uma por motivo, que olham o texto do script (comentários também: o que aparece escrito conta) ---
ARROBA = chr(64)  # Escrito assim para este arquivo nunca ter o sinal (a faxina de privacidade o confunde com e-mail)
_EXEMPLO_DE_IP = ("192.0.2.", "198.51.100.", "203.0.113.")  # Os endereços que a norma reserva para exemplos
Regra = namedtuple("Regra", "id linguagens motivo teste")  # teste(codigo, linguagem) é verdadeiro quando o problema existe


def _tem_ip_que_nao_e_de_exemplo(codigo):
    return any(not ip.startswith(_EXEMPLO_DE_IP) for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", codigo))


def _linha_sem(comando, trava, codigo):
    """Alguma linha tem o `comando` (expressão regular) e não tem a `trava` na mesma linha."""
    return any(re.search(comando, linha, re.I) and not re.search(trava, linha, re.I) for linha in codigo.splitlines())


# O que muda arquivos ou o sistema, por linguagem: quem tem isso precisa da chave de ensaio (a trava)
_ALTERA = {
    POWERSHELL: (r"\b(?:Remove-Item|Out-File|Set-Content|Add-Content|New-Item|Copy-Item|Move-Item|Rename-Item|Export-Csv|Export-Clixml|Clear-Content)\b|\brobocopy\b", re.I),
    BASH: (r"\b(?:rm|mv|cp|mkdir|ln|touch|truncate|tee)\b|\btar\s+-?\w*[cxru]", 0),
    PYTHON: (r"\bos\.(?:rename|replace|remove|unlink|rmdir|removedirs|makedirs|mkdir|chmod|chown|truncate|symlink|link|utime)\s*\("
             r"|\bshutil\.(?:move|copy|copy2|copyfile|copytree|make_archive|chown)\s*\("
             r"|\.(?:rename|unlink|rmdir|mkdir|touch|write_text|write_bytes|symlink_to|hardlink_to|chmod)\s*\("
             r"""|\bopen\s*\((?:[^()]*,\s*|\s*)(?:mode\s*=\s*)?["'](?:[wax][bt+]?|r\+)["']"""
             r"""|\bZipFile\s*\([^)]*["'][wax]["']""", 0),
}


def altera_algo(codigo, linguagem):
    """O script tem comandos que gravam, movem, apagam ou mudam alguma coisa (e por isso precisa da trava de ensaio)."""
    padrao, flags = _ALTERA[linguagem]
    return re.search(padrao, codigo, flags) is not None


def tem_trava(codigo, linguagem):
    """O script traz a chave de ensaio ligada por padrão: -Apagar, -Executar ou -Salvar desligados (PowerShell), APAGAR ou EXECUTAR igual a nao (Bash), APLICAR = False (Python)."""
    if linguagem == POWERSHELL:
        return re.search(r"\[switch\]\s*\$(?:Apagar|Executar|Salvar)\b", codigo, re.I) is not None
    if linguagem == BASH:
        return (re.search(r'^(?:APAGAR|EXECUTAR)="nao"', codigo, re.M) is not None
                and re.search(r'"\$(?:APAGAR|EXECUTAR)"\s*=\s*"sim"', codigo) is not None)
    return re.search(r"^APLICAR = False\b", codigo, re.M) is not None


def _regra(id_da_regra, linguagens, motivo, padrao=None, flags=0, teste=None):
    return Regra(id_da_regra, linguagens, motivo, teste or (lambda codigo, linguagem: re.search(padrao, codigo, flags) is not None))


_I = re.I
REGRAS = (
    # Dados que não podem ficar escritos num arquivo que vai para o GitHub
    _regra("arroba", LINGUAGENS, "tem o sinal de arroba: pode ser um e-mail de verdade", teste=lambda c, l: ARROBA in c),
    _regra("ip", LINGUAGENS, "tem um endereço IP que não é dos reservados para exemplo (192.0.2.x, 198.51.100.x e 203.0.113.x)", teste=lambda c, l: _tem_ip_que_nao_e_de_exemplo(c)),
    _regra("caminho_pessoal", LINGUAGENS, "tem um caminho de pasta de usuário do Windows (a pasta Users)", r"[a-z]:[\\/]+users[\\/]", _I),
    _regra("numero_longo", LINGUAGENS, "tem um número de 9 ou mais dígitos (parece telefone ou documento)", r"\d{9,}"),
    # Baixar e executar, esconder o que o script faz
    _regra("baixar", LINGUAGENS, "baixa coisas da internet (nenhum script desta biblioteca precisa disso)",
           r"\b(?:DownloadString|DownloadFile|DownloadData|Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|Net\.WebClient|iwr|irm|curl|wget|urlopen|urlretrieve)\b", _I),
    _regra("baixar_e_executar", LINGUAGENS, "baixa um texto e já o executa (como curl ... | bash)",
           r"(?:curl|wget|Invoke-WebRequest|iwr|DownloadString)[^\n]*\|\s*(?:sudo\s+)?(?:iex|Invoke-Expression|(?:ba|z|da|k)?sh|python\d?|perl)\b", _I),
    _regra("ofuscacao", LINGUAGENS, "esconde o que faz: decodifica texto em base64 ou parecido",
           r"FromBase64String|b64decode|base64\s+(?:-d|--decode)|\bxxd\s+-r|\bopenssl\s+enc\b", _I),
    _regra("comando_codificado_ps", (POWERSHELL,), "usa um comando codificado (-EncodedCommand), que esconde o que vai rodar", r"(?<![\w-])-(?:EncodedCommand|enc|ec)\b", _I),
    _regra("executa_texto_ps", (POWERSHELL,), "executa texto como se fosse código (Invoke-Expression ou iex)", r"\b(?:Invoke-Expression|iex)\b", _I),
    _regra("executa_texto_sh", (BASH,), "executa texto como se fosse código (eval, exec, bash -c ou executar o resultado de outro comando)",
           r"(?<![-\w])(?:eval|exec)\b|\b(?:ba|z|da|k)?sh\s+-c\b|(?:source|\.)\s+<\(|\bbash\s+<\("),
    _regra("executa_texto_py", (PYTHON,), "executa texto como se fosse código (eval, exec, compile, __import__)",
           r"(?<![\w.])(?:eval|exec|compile)\s*\(|\bbuiltins\.(?:eval|exec|compile)\b|__import__|\bpickle\.loads?\b|\bmarshal\.loads?\b"),
    _regra("executa_programa_ps", (POWERSHELL,), "roda outro programa ou comandos em outra máquina (Start-Process, Invoke-Command, Add-Type...)",
           r"\b(?:Invoke-Command|Enter-PSSession|New-PSSession|Start-Process|Invoke-WmiMethod|Invoke-CimMethod|Add-Type|Invoke-Item)\b|\bcmd(?:\.exe)?\s+/c\b|Reflection\.Assembly", _I),
    _regra("executa_programa_py", (PYTHON,), "chama outro programa (os.system, subprocess)", r"\bos\.(?:system|popen|exec\w*|spawn\w*|startfile)\s*\(|\bsubprocess\b"),
    _regra("shell_true", (PYTHON,), "usa shell=True, que entrega o texto inteiro ao interpretador de comandos", r"shell\s*=\s*True"),
    # Desligar proteção, mexer em senha, varrer rede, levar dados para fora, ficar rodando sozinho
    _regra("politica_de_execucao", (POWERSHELL,), "mexe na política de execução de scripts, que é uma proteção do Windows", r"ExecutionPolicy", _I),
    _regra("disable_ps", (POWERSHELL,), "usa um comando Disable-, que desliga alguma coisa", r"\bDisable-[A-Za-z]+", _I),
    _regra("desliga_protecao", LINGUAGENS, "desliga ou enfraquece uma proteção (Defender, firewall, UAC, SELinux, auditoria)",
           r"Set-MpPreference|Add-MpPreference|DisableRealtimeMonitoring|DisableAntiSpyware|\bWinDefend\b|EnableLUA|netsh\s+advfirewall|NetFirewall(?:Profile|Rule)|firewall-cmd"
           r"|\bufw\s+(?:disable|allow|delete)\b|\biptables\s+-[FXP]\b|setenforce\s+0|systemctl\s+(?:stop|disable|mask)\s+(?:firewalld|ufw|apparmor|auditd)|auditctl\s+-e\s*0", _I),
    _regra("apaga_registros", LINGUAGENS, "apaga ou esconde registros (logs, histórico, auditoria)",
           r"Clear-EventLog|Remove-EventLog|wevtutil\s+(?:cl|clear-log)\b|\bauditpol\b|\bhistory\s+-[cw]\b|\bshred\b|journalctl\s+--vacuum|>\s*/var/log|\bunset\s+HISTFILE|\bHISTFILE=", _I),
    _regra("credencial", LINGUAGENS, "mexe com senhas, chaves ou credenciais",
           r"Get-Credential|ConvertTo-SecureString|\bcmdkey\b|mimikatz|lsass|sekurlsa|ntds\.dit|/etc/shadow|id_rsa|id_ed25519|authorized_keys|\bsshpass\b|vaultcmd|Get-StoredCredential"
           r"|\b(?:hydra|medusa|hashcat|ncrack|kerbrute|crackmapexec|secretsdump)\b", _I),
    _regra("senha_no_codigo", LINGUAGENS, "parece ter uma senha ou chave escrita dentro do código", r"\b(?:password|passwd|senha|secret|token|api[_-]?key)\w*\s*=\s*\S", _I),
    _regra("varredura", LINGUAGENS, "conta de 1 até algumas centenas ou usa um scanner: parece varredura de uma faixa de endereços ou de portas",
           r"\b(?:nmap|masscan|zmap|portqry|unicornscan)\b|\b1\.\.\d{3,}|\{1\.\.\d{3,}\}|\bseq\s+1\s+\d{3,}|range\(\s*[01]\s*,\s*\d{3,}\s*\)", _I),
    _regra("enviar_para_fora", LINGUAGENS, "envia dados para fora (e-mail, FTP, conexão de rede aberta à mão)",
           r"Send-MailMessage|\bsmtplib\b|\b(?:scp|sftp|ftp|nc|ncat|netcat|socat|telnet)\b|/dev/(?:tcp|udp)/|\bhttp\.client\b|\brequests\.(?:get|post|put)\b|\bftplib\b|\bparamiko\b"
           r"|\.send(?:all|to)?\(|Net\.Sockets|\.Upload(?:String|File|Data)", _I),
    _regra("persistencia", LINGUAGENS, "instala algo que volta a rodar sozinho depois (tarefa agendada, serviço, inicialização, cron)",
           r"\bschtasks\b|Register-ScheduledTask|New-ScheduledTask|New-Service|\bsc(?:\.exe)?\s+create\b|CurrentVersion[\\/]+Run|\bcrontab\b|\bsystemctl\s+(?:--now\s+)?enable\b|/etc/cron"
           r"|rc\.local|\.bashrc|\.bash_profile|\.zshrc|\blaunchctl\b|__EventFilter", _I),
    # Mudar o sistema ou apagar
    _regra("muda_sistema_ps", (POWERSHELL,), "muda o sistema (serviços, programas, registro, disco, reinício ou desligamento)",
           r"\b(?:Stop|Restart|Start|Suspend|Resume)-(?:Service|Process|Computer)\b|\b(?:New|Remove|Set|Clear)-ItemProperty\b|\bSet-Item\b|\bSet-Service\b|\bshutdown\b|\btaskkill\b"
           r"|\breg\s+(?:add|delete|import)\b|\bsc(?:\.exe)?\s+(?:stop|config|delete)\b|\bnet\s+(?:user|localgroup|stop|start)\b|\bFormat-Volume\b|\bClear-Disk\b|\bRemove-Partition\b|\bdiskpart\b", _I),
    _regra("muda_contas_ps", (POWERSHELL,), "muda contas ou grupos (esta biblioteca só consulta contas)",
           r"\b(?:Remove|Set|Add|New|Move|Unlock|Enable|Reset|Rename)-(?:(?-i:AD[A-Z])|Local(?:User|Group))\w*", _I),
    _regra("muda_sistema_sh", (BASH,), "muda o sistema (encerra programas, mexe em permissões, contas, serviços, pacotes ou discos, reinicia ou desliga)",
           r"\b(?:kill|pkill|killall|reboot|shutdown|poweroff|halt|useradd|userdel|usermod|chpasswd|visudo|chmod|chown|chgrp|umount|mkfs\w*|fdisk|parted|modprobe|insmod|rmmod|dd)\b"
           r"|\bsystemctl\s+(?:start|stop|restart|reload|enable|disable|mask)\b|\b(?:apt|apt-get|yum|dnf|zypper)\s+(?:install|remove|purge|erase|upgrade|update)\b|\bpip3?\s+install\b"
           r"|\bmount\s+-|\bsysctl\s+-w\b|\binit\s+[06]\b"),
    _regra("remove_recurse_ps", (POWERSHELL,), "apaga pastas inteiras (Remove-Item -Recurse)", r"\b(?:Remove-Item|rm|del|erase|rmdir|rd|ri)\b[^\n]*-Recurse\b", _I),
    _regra("rm_recursivo", (BASH,), "apaga pastas inteiras (rm -r ou rm -rf)", r"\brm\s+(?:-\w*[rR]\w*|--recursive)\b"),
    _regra("find_muda", (BASH,), "usa o find para apagar ou mudar arquivos (-delete, -exec com rm, mv, cp...)",
           r"\s-(?:delete|fprint0?|fprintf|fls)\b|\s-exec(?:dir)?\s+(?:rm|mv|cp|chmod|chown|chgrp|shred|dd|ln|truncate|tee|sh|bash)\b|\bxargs\b[^\n]*\b(?:rm|mv|cp|chmod|chown|kill)\b"),
    _regra("rmtree", (PYTHON,), "apaga pastas inteiras (shutil.rmtree)", r"\bshutil\.rmtree\b"),
    _regra("robocopy_apaga", (POWERSHELL,), "usa o robocopy com /MIR, /PURGE ou /MOVE, que apagam arquivos", r"\brobocopy\b[^\n]*/(?:MIR|PURGE|MOVE|MOV)\b", _I),
    _regra("apaga_sem_whatif_ps", (POWERSHELL,), "tem um comando de apagar sem -WhatIf na mesma linha (o ensaio)",
           teste=lambda c, l: _linha_sem(r"\b(?:Remove-Item|Remove-ItemProperty|Clear-Content|Clear-Item|Clear-RecycleBin|rm|del|erase|rmdir|rd|ri)\b", r"-WhatIf", c)),
    _regra("escreve_sem_whatif_ps", (POWERSHELL,), "grava ou move arquivos sem -WhatIf na mesma linha (no Export-Csv basta o -NoClobber, que nunca sobrescreve)",
           teste=lambda c, l: (_linha_sem(r"\b(?:Out-File|Set-Content|Add-Content|New-Item|Copy-Item|Move-Item|Rename-Item|Export-Clixml|Tee-Object)\b", r"-WhatIf", c)
                               or _linha_sem(r"\bExport-Csv\b", r"-WhatIf|-NoClobber", c))),
    _regra("sem_trava", LINGUAGENS, "muda arquivos ou o sistema sem a chave de ensaio ligada por padrão (-Apagar, -Executar ou -Salvar no PowerShell; APAGAR ou EXECUTAR igual a nao no Bash; APLICAR = False no Python)",
           teste=lambda c, l: altera_algo(c, l) and not tem_trava(c, l)),
)


def conferir_script(codigo, linguagem):
    """Os problemas que as regras simples acham no script, em frases (lista vazia: nada foi achado). Não prova que o script é seguro: só pega o que está escrito de forma
    parecida com as regras. Linguagem que não existe ou código que não é texto levantam ValueError."""
    if linguagem not in LINGUAGENS:
        raise ValueError(f"linguagem desconhecida: {linguagem}")
    if not isinstance(codigo, str):
        raise ValueError("o script precisa ser um texto")
    return [r.motivo for r in REGRAS if linguagem in r.linguagens and r.teste(codigo, linguagem)]


def linha_da_conferencia(s):
    """A frase que a tela mostra com o resultado da conferência automática do script."""
    problemas = conferir_script(s.codigo, s.linguagem)
    if problemas:
        return "⚠ A conferência automática achou: " + "; ".join(problemas) + "."
    return "✔ Conferência automática: nenhum padrão perigoso conhecido. Isso não prova que o script é seguro: leia antes de usar."


# --- Consulta ---
def _norm(texto):
    return remover_acentos(texto or "").lower()


def script(id_do_script):
    if not isinstance(id_do_script, str) or id_do_script not in _POR_ID:
        raise ValueError(f"script desconhecido: {id_do_script}")
    return _POR_ID[id_do_script]


def buscar(texto="", linguagem=TODAS, categoria=TODAS):
    """Os scripts que combinam, na ordem da lista: cada palavra digitada tem que aparecer no título, na categoria ou em 'para que serve' (sem acento e sem diferenciar
    maiúscula); quem tem as palavras no próprio título vem antes. Os filtros de linguagem e de categoria valem junto; um valor que não existe levanta ValueError."""
    if linguagem != TODAS and linguagem not in LINGUAGENS:
        raise ValueError(f"linguagem desconhecida: {linguagem}")
    if categoria != TODAS and categoria not in CATEGORIAS:
        raise ValueError(f"categoria desconhecida: {categoria}")
    # shortcut: acha pedaço de texto, não corrige erro de digitação; trocar por busca aproximada se a lista passar de uns 150 scripts
    palavras = _norm(texto).split()
    achados = [s for s in SCRIPTS if linguagem in (TODAS, s.linguagem) and categoria in (TODAS, s.categoria) and all(p in _INDICE[s.id][1] for p in palavras)]
    return sorted(achados, key=lambda s: not all(p in _INDICE[s.id][0] for p in palavras))


def contagem_por_linguagem():
    return {linguagem: sum(s.linguagem == linguagem for s in SCRIPTS) for linguagem in LINGUAGENS}


def introducao():
    n = contagem_por_linguagem()
    return (f"São {len(SCRIPTS)} scripts curtos: {n[POWERSHELL]} de PowerShell (Windows), {n[BASH]} de Bash (Linux) e {n[PYTHON]} de Python. Cada um diz para que serve, quando usar, "
            "como funciona, como testar com segurança, os cuidados e como contar na entrevista. Todos só consultam ou começam em modo ensaio. O app nunca executa nenhum deles: só "
            "mostra e copia. Leia o script inteiro antes de usar.")


def topicos(itens):
    """Uma lista de frases como texto, uma por linha, com o marcador na frente."""
    return "\n".join("• " + item for item in itens)


# --- O que a pessoa copia ---
def texto_do_script(s):
    return s.codigo


def entrevista(s):
    """O que a tela mostra em 'Na entrevista': a pergunta típica e o que dizer em voz alta."""
    return f"Pergunta típica: {s.pergunta}\n\nComo explicar em voz alta: {s.explicacao}"


def texto_da_entrevista(s):
    return f"{s.titulo}\n\n{entrevista(s)}"


# --- Marcas 'Já estudei' (no banco do app, só neste computador) ---
def estudados():
    """Os ids dos scripts marcados. Valor estranho no banco, ou id que não existe mais, não conta."""
    guardado = {chave[len(PREFIXO):]: valor for chave, valor in cand_db.meta_com_prefixo(PREFIXO) if chave.startswith(PREFIXO)}
    return {s.id for s in SCRIPTS if guardado.get(s.id) == "1"}


def marcar(id_do_script, estudei=True):
    """Guarda a marca e devolve quantos scripts estão marcados. Id que não existe levanta ValueError sem gravar nada."""
    s = script(id_do_script)
    cand_db.meta_salvar(PREFIXO + s.id, "1" if estudei else "0")
    return len(estudados())


def progresso():
    return {"total": len(SCRIPTS), "estudados": len(estudados())}


def texto_do_progresso(marcados=None):
    """'Estudei X de N'; com `marcados` (um conjunto de ids, que a tela já leu do banco) não lê o banco de novo."""
    marcados = estudados() if marcados is None else marcados
    return f"Estudei {sum(s.id in marcados for s in SCRIPTS)} de {len(SCRIPTS)}"


# --- Os scripts ---
# O código de cada um fica entre três aspas e sem recuo (o texto é copiado como está). PowerShell sem acento nos textos que aparecem na tela; comentários podem ter acento.
# shortcut: conteúdo fixo no código, escrito de memória e só conferido quanto à sintaxe; revisar a cada versão grande do Windows, do PowerShell e das distribuições Linux
_POWERSHELL = (
    _s("ps_espaco_disco", "Espaço livre em cada disco", POWERSHELL, 1, "Arquivos e disco", MODO_LEITURA,
       serve="Mostra, para cada disco local, o espaço livre, o total e a porcentagem, e marca com ATENCAO os que estão abaixo do limite.",
       quando="Chamado de 'o computador está lento' ou 'não consigo salvar': disco cheio é uma das primeiras coisas a conferir.",
       codigo=r"""
# Espaço livre de cada disco local. Só lê: não altera nada.
$limite = 15    # avisa quando o espaço livre fica abaixo de 15%

Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DriveType = 3" | ForEach-Object {
    $livreGB = $_.FreeSpace / 1GB
    $totalGB = $_.Size / 1GB
    $percentual = ($_.FreeSpace / $_.Size) * 100
    $situacao = if ($percentual -lt $limite) { "ATENCAO" } else { "ok" }
    "{0}  livre {1:N1} GB de {2:N1} GB ({3:N0}%)  {4}" -f $_.DeviceID, $livreGB, $totalGB, $percentual, $situacao
}
""",
       funciona=("Get-CimInstance lê a classe Win32_LogicalDisk, que descreve cada unidade lógica (C:, D:...).",
                 "O filtro DriveType = 3 deixa só os discos fixos; CD, pen drive e unidade de rede ficam de fora.",
                 "ForEach-Object repete o bloco para cada disco; 1GB é um atalho do PowerShell que vale um gigabyte.",
                 "O operador -f monta o texto: {0}, {1}... são os valores na ordem em que aparecem depois do -f, e N1 quer dizer um número com uma casa decimal.",
                 "Se o percentual livre for menor que o limite, a linha termina com ATENCAO."),
       testar=("Rode primeiro num computador de laboratório ou na sua máquina de estudo: o script só lê.",
               "Compare com o Explorador de Arquivos (Este Computador): os números devem bater.",
               "Mude o limite para 90 e rode de novo: todos os discos devem aparecer com ATENCAO, e assim você vê que o aviso funciona."),
       cuidados=("Não precisa de administrador, mas num computador de empresa a política pode bloquear arquivos .ps1.",
                 "Discos de rede e removíveis não aparecem; para vê-los, mude o número do DriveType (a documentação da classe Win32_LogicalDisk lista os códigos).",
                 "Pouco espaço em porcentagem pode ser muito em GB, e o contrário também: olhe os dois números."),
       pergunta="O usuário diz que o computador não salva mais arquivos. Como você descobre, pelo PowerShell, se o disco está cheio?",
       explicacao="Consulto a classe Win32_LogicalDisk com Get-CimInstance, filtro só os discos locais e calculo o percentual livre a partir de FreeSpace e Size. O script imprime uma linha por disco "
                  "e marca os que estão abaixo do limite. Ele só lê, então posso rodar sem risco e depois investigar quais pastas ocupam mais espaço."),

    _s("ps_maiores_arquivos", "Maiores arquivos de uma pasta", POWERSHELL, 1, "Arquivos e disco", MODO_LEITURA,
       serve="Lista os arquivos que mais ocupam espaço dentro de uma pasta e das subpastas, com o tamanho em MB.",
       quando="Disco cheio e você precisa achar o que está ocupando espaço: vídeos, backups esquecidos, instaladores.",
       codigo=r"""
# Lista os maiores arquivos de uma pasta (e das subpastas). Só lê: não apaga nem move nada.
param(
    [string]$Pasta = ".",    # pasta a examinar; "." é a pasta atual
    [int]$Quantos = 10       # quantos arquivos mostrar
)

if (-not (Test-Path -Path $Pasta -PathType Container)) {
    Write-Output "Pasta nao encontrada: $Pasta"
    exit 1
}

Get-ChildItem -Path $Pasta -Recurse -File -ErrorAction SilentlyContinue |
    Sort-Object -Property Length -Descending |
    Select-Object -First $Quantos |
    ForEach-Object { "{0,10:N1} MB  {1}" -f ($_.Length / 1MB), $_.FullName }
""",
       funciona=("param(...) define as opções do script, com valores padrão: sem escrever nada, ele examina a pasta atual e mostra 10 arquivos.",
                 "Test-Path confere se a pasta existe antes de começar; se não existir, o script avisa e sai com o código 1 (erro).",
                 "Get-ChildItem -Recurse -File percorre as subpastas e devolve só arquivos; -ErrorAction SilentlyContinue pula pastas sem permissão em vez de parar.",
                 "Sort-Object ordena do maior para o menor pelo tamanho (Length, em bytes) e Select-Object -First pega os primeiros.",
                 "A última linha mostra cada arquivo com o tamanho em MB e o caminho completo."),
       testar=("Crie uma pasta de teste com alguns arquivos de tamanhos diferentes e rode o script apontando para ela, pedindo 3 arquivos.",
               "Ordene a mesma pasta por tamanho no Explorador de Arquivos: a ordem deve ser a mesma."),
       cuidados=("Em pastas enormes (um disco inteiro) a busca demora e usa bastante o disco: comece por uma subpasta.",
                 "Arquivos de pastas sem permissão não aparecem (o erro é ignorado de propósito), então a lista pode estar incompleta.",
                 "O script só lista: decidir o que apagar é do dono dos arquivos."),
       pergunta="A pasta compartilhada do setor está cheia. Como você descobre o que está ocupando o espaço?",
       explicacao="Uso Get-ChildItem com -Recurse e -File para listar todos os arquivos, ordeno pelo tamanho e fico com os maiores. Assim vejo em segundos o que pesa mais, sem apagar nada. "
                  "Depois converso com o dono dos arquivos antes de decidir o que fazer."),

    _s("ps_permissoes_pasta", "Quem tem acesso a uma pasta (permissões)", POWERSHELL, 2, "Arquivos e disco", MODO_LEITURA,
       serve="Mostra o dono da pasta e a lista de permissões (ACL): quem tem acesso, que tipo de acesso e se a permissão veio da pasta de cima.",
       quando="Chamado de 'não consigo abrir a pasta' ou 'alguém mexeu nas permissões'.",
       codigo=r"""
# Mostra o dono e as permissões (ACL) de uma pasta. Só lê: não muda nenhuma permissão.
param([string]$Pasta = ".")

if (-not (Test-Path -Path $Pasta)) {
    Write-Output "Caminho nao encontrado: $Pasta"
    exit 1
}

$acl = Get-Acl -Path $Pasta
"Dono: $($acl.Owner)"
# AreAccessRulesProtected verdadeiro quer dizer "herança desligada": por isso o -not
"Permissoes herdadas da pasta de cima: $(-not $acl.AreAccessRulesProtected)"
""
# Uma linha por regra: quem, o que pode fazer, se permite ou nega, e se veio da pasta de cima
$acl.Access |
    Select-Object IdentityReference, FileSystemRights, AccessControlType, IsInherited |
    Format-Table -AutoSize
""",
       funciona=("Get-Acl lê o descritor de segurança da pasta: o dono e a lista de regras de acesso.",
                 "AreAccessRulesProtected é verdadeiro quando a herança está desligada; por isso o script mostra o contrário (-not) como 'herdadas da pasta de cima'.",
                 "Cada regra mostra quem (IdentityReference), o que pode fazer (FileSystemRights), se permite ou nega (AccessControlType) e se veio de cima (IsInherited).",
                 "Format-Table -AutoSize ajusta a largura das colunas ao conteúdo."),
       testar=("Teste numa pasta que você criou no laboratório e compare com a aba Segurança, nas propriedades da pasta, no Explorador de Arquivos.",
               "Este script só lê: não acrescente comandos que mudem permissões."),
       cuidados=("Permissão de compartilhamento de rede e permissão NTFS são coisas diferentes: este script mostra só a NTFS, e o acesso pela rede vale a mais restritiva das duas.",
                 "Uma regra de negar costuma pesar mais que uma de permitir: uma regra de negar esquecida explica muito 'não consigo abrir'.",
                 "Ler as permissões de pastas do sistema pode exigir administrador."),
       pergunta="Um usuário diz que perdeu o acesso a uma pasta da rede. Como você investiga as permissões?",
       explicacao="Primeiro vejo as permissões NTFS da pasta com Get-Acl: quem é o dono, quais grupos têm acesso e se existe alguma regra de negar. Depois comparo com as permissões do compartilhamento "
                  "e com os grupos em que o usuário está. Esse script só lê, então não corro o risco de piorar o problema."),

    _s("ps_usuarios_admins", "Usuários locais e administradores", POWERSHELL, 1, "Usuários e contas", MODO_LEITURA,
       serve="Lista as contas locais do computador (ativa ou desativada, último login) e quem faz parte do grupo de administradores.",
       quando="Auditoria básica de um computador: quem tem conta aqui e quem pode instalar e mudar tudo.",
       codigo=r"""
# Lista as contas locais e quem é administrador deste computador. Só lê.
"== Contas locais =="
Get-LocalUser | Select-Object Name, Enabled, LastLogon, PasswordLastSet | Format-Table -AutoSize

"== Administradores =="
# O grupo é achado pelo SID fixo S-1-5-32-544, que não muda com o idioma do Windows
$grupo = Get-LocalGroup -SID "S-1-5-32-544"
Get-LocalGroupMember -Group $grupo | Select-Object Name, ObjectClass | Format-Table -AutoSize
""",
       funciona=("Get-LocalUser lista as contas criadas neste computador (não as do domínio); Enabled diz se a conta está ativa.",
                 "LastLogon e PasswordLastSet mostram o último login e a última troca de senha: conta ativa, antiga e sem uso merece atenção.",
                 "O grupo de administradores se chama Administrators ou Administradores conforme o idioma; o SID S-1-5-32-544 é o mesmo em qualquer Windows, por isso o script usa ele.",
                 "Get-LocalGroupMember mostra os membros: usuários e também grupos (ObjectClass)."),
       testar=("Rode no laboratório, numa janela do PowerShell comum (sem administrador): só leitura deve funcionar.",
               "Compare com 'Gerenciamento do Computador' > Usuários e Grupos Locais."),
       cuidados=("Os comandos de contas locais vêm no Windows PowerShell 5.1; em outras versões ou edições o comando pode não existir.",
                 "Em computador de domínio, os administradores do domínio entram no grupo local e aparecem com o nome do domínio na frente.",
                 "Não desative nem remova contas por causa do que viu aqui sem autorização: o script serve para olhar, não para agir."),
       pergunta="Como você confere quem é administrador local de um computador?",
       explicacao="Listo os membros do grupo local de administradores com Get-LocalGroupMember. Eu acho o grupo pelo identificador fixo dele, o SID S-1-5-32-544, porque o nome muda com o idioma do Windows. "
                  "Também listo as contas locais para ver quais estão ativas e quando foi o último login."),

    _s("ps_ad_contas_inativas", "Contas do Active Directory sem login há muito tempo", POWERSHELL, 2, "Usuários e contas", MODO_LEITURA,
       serve="Procura no Active Directory contas de usuário que não fazem login há mais de N dias e mostra nome, conta e último login. Só lista: não desativa nada.",
       quando="Limpeza periódica de contas (quem saiu da empresa, contas esquecidas) e revisão de segurança.",
       codigo=r"""
# Lista contas de usuário do Active Directory sem login há muito tempo. Só lê: não desativa nada.
# Precisa do módulo ActiveDirectory (ferramentas RSAT) e de um computador no domínio.
param([int]$Dias = 90)   # exemplo: troque pela regra da sua empresa

Import-Module ActiveDirectory -ErrorAction Stop

$limite = New-TimeSpan -Days $Dias
Search-ADAccount -AccountInactive -TimeSpan $limite -UsersOnly |
    Where-Object { $_.Enabled } |
    Sort-Object -Property LastLogonDate |
    Select-Object Name, SamAccountName, LastLogonDate |
    Format-Table -AutoSize

# Agir sobre as contas é com um procedimento aprovado pela empresa; este script só lista.
""",
       funciona=("Import-Module ActiveDirectory carrega os comandos de AD; sem as ferramentas RSAT instaladas, o script para aqui com uma mensagem clara (-ErrorAction Stop).",
                 "New-TimeSpan -Days cria o período e Search-ADAccount -AccountInactive procura as contas sem login nesse período; -UsersOnly deixa as contas de computador de fora.",
                 "Where-Object { $_.Enabled } ignora as contas que já estão desativadas, que não são o problema agora.",
                 "Sort-Object LastLogonDate põe as mais antigas primeiro; quem nunca fez login pode aparecer sem data."),
       testar=("Teste primeiro num domínio de laboratório (um Windows Server de teste com AD): nunca no domínio da empresa sem autorização.",
               "Compare dois ou três nomes da lista com as propriedades das contas no console 'Usuários e Computadores do Active Directory'."),
       cuidados=("Mostre a lista ao RH ou ao gestor antes de qualquer ação: conta de serviço, pessoa de licença e conta de uso raro também aparecem.",
                 "O último login do AD pode atrasar alguns dias (o campo só é atualizado de tempos em tempos, por padrão cerca de duas semanas; confira na documentação da Microsoft), então 'sem login há 90 dias' não é exato ao dia.",
                 "Este script não desativa nem apaga nada, e só deve ser mudado para isso com aprovação e um teste com -WhatIf antes."),
       pergunta="Como você encontra contas de usuário abandonadas no Active Directory?",
       explicacao="Uso Search-ADAccount com -AccountInactive e um período em dias, só para usuários e só para contas ativas. O script lista nome, conta e último login, sem desativar nada. "
                  "Depois valido a lista com o gestor ou o RH, porque conta de serviço e pessoa em licença também aparecem."),

    _s("ps_teste_conexao_lista", "Testar a conexão de vários equipamentos de uma lista", POWERSHELL, 2, "Rede", MODO_LEITURA,
       serve="Lê uma lista de nomes de equipamentos (um por linha) e testa com ping se cada um responde, mostrando RESPONDE ou SEM RESPOSTA.",
       quando="Queda de rede ou de energia num setor: você quer saber rápido quais equipamentos (impressoras, servidores, PCs) voltaram.",
       codigo=r"""
# Testa com ping cada equipamento de uma lista (um nome por linha). Só lê a lista.
# Use só equipamentos seus ou da sua empresa, com autorização.
param([string]$Lista = ".\equipamentos.txt")

if (-not (Test-Path -Path $Lista)) {
    Write-Output "Crie o arquivo $Lista com um nome por linha."
    exit 1
}

Get-Content -Path $Lista |
    Where-Object { $_.Trim() -ne "" -and -not $_.StartsWith("#") } |
    ForEach-Object {
        $nome = $_.Trim()
        $responde = Test-Connection -ComputerName $nome -Count 1 -Quiet -ErrorAction SilentlyContinue
        $texto = if ($responde) { "RESPONDE" } else { "SEM RESPOSTA" }
        "{0,-25} {1}" -f $nome, $texto
    }
""",
       funciona=("Get-Content lê o arquivo linha por linha; o Where-Object ignora as linhas vazias e as que começam com # (comentários da lista).",
                 "Test-Connection -Count 1 -Quiet manda um ping só e devolve apenas verdadeiro ou falso, o que facilita escolher o texto.",
                 "O formato {0,-25} alinha o nome à esquerda em 25 posições, para as respostas ficarem em coluna.",
                 "O script usa só o nome: o DNS descobre o endereço, e se o nome não for resolvido o resultado também é SEM RESPOSTA."),
       testar=("Monte a lista de teste com localhost e com um nome que não existe, como equipamento-que-nao-existe: a primeira linha deve responder e a segunda não.",
               "Só depois use a lista de um laboratório seu, com equipamentos que você administra."),
       cuidados=("SEM RESPOSTA não quer dizer desligado: o firewall do equipamento pode bloquear o ping, ou o nome pode não ser resolvido pelo DNS.",
                 "A lista é lida em sequência: equipamentos fora do ar atrasam o resultado. Nunca monte a lista com faixas de endereços de redes que não são suas.",
                 "O Test-Connection mudou um pouco entre as versões do PowerShell; este script foi pensado para o Windows PowerShell 5.1."),
       pergunta="Faltou energia no andar e você precisa saber quais equipamentos voltaram. Como faz isso rápido?",
       explicacao="Tenho uma lista com o nome de cada equipamento e um script que dá um ping em cada um com Test-Connection e mostra se respondeu. Em poucos segundos vejo quem voltou e quem não, e vou direto "
                  "aos que faltam. Sei que o ping pode ser bloqueado pelo firewall, então 'sem resposta' é uma pista, não uma prova."),

    _s("ps_config_rede", "IP, gateway e DNS de cada placa de rede", POWERSHELL, 1, "Rede", MODO_LEITURA,
       serve="Mostra, para cada placa de rede com saída para fora, o IP, o gateway e os servidores DNS, e testa se o gateway responde ao ping.",
       quando="Chamado de 'sem internet': antes de qualquer coisa, veja se o PC tem IP, gateway e DNS e se o gateway responde.",
       codigo=r"""
# IP, gateway e DNS de cada placa de rede ativa, e teste do gateway. Só lê.
# Só entram as placas que têm gateway, ou seja, as que levam para fora da rede local
Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | ForEach-Object {
    $gateway = $_.IPv4DefaultGateway.NextHop | Select-Object -First 1
    # Um ping só: o -Quiet devolve apenas verdadeiro ou falso
    $responde = Test-Connection -ComputerName $gateway -Count 1 -Quiet -ErrorAction SilentlyContinue
    "Placa:   $($_.InterfaceAlias)"
    "IP:      $($_.IPv4Address.IPAddress -join ', ')"
    "Gateway: $gateway (responde ao ping: $responde)"
    "DNS:     $($_.DNSServer.ServerAddresses -join ', ')"
    ""
}
""",
       funciona=("Get-NetIPConfiguration junta num objeto só a placa, o IP, o gateway e o DNS; o Where-Object fica só com as placas que têm gateway, ou seja, que levam para fora da rede local.",
                 "NextHop é o endereço do gateway; Select-Object -First 1 pega só um, caso a placa tenha mais de um.",
                 "Test-Connection -Quiet faz um ping e devolve verdadeiro ou falso.",
                 "A saída é escrita linha a linha, um bloco por placa, para ser lida ou colada num chamado."),
       testar=("Rode no seu PC de laboratório: os números devem ser os mesmos do comando ipconfig /all.",
               "Desligue o Wi-Fi ou tire o cabo do PC de laboratório e rode de novo: a placa some da lista."),
       cuidados=("Se o gateway não responder ao ping, pode ser só o firewall do roteador: teste também abrir um site.",
                 "Placa sem gateway (rede só local) não aparece de propósito.",
                 "Os endereços mostrados são do seu computador: ao colar a saída num chamado ou num fórum, cubra o que for sensível."),
       pergunta="O usuário está sem internet. Quais são as primeiras checagens de rede que você faz?",
       explicacao="Primeiro confiro se a placa tem IP, gateway e DNS, e se o gateway responde ao ping. Esse script mostra tudo isso de uma vez e eu só leio o resultado. "
                  "Se o gateway responde mas os sites não abrem, suspeito de DNS; se o gateway não responde, olho cabo, Wi-Fi e a rede local."),

    _s("ps_ultimos_erros", "Últimos erros do log de eventos", POWERSHELL, 1, "Logs e eventos", MODO_LEITURA,
       serve="Mostra os últimos erros e eventos críticos de um log do Windows (por padrão, o System) nas últimas horas.",
       quando="Computador travando, reiniciando sozinho ou serviço que não sobe: o Visualizador de Eventos costuma ter a pista.",
       codigo=r"""
# Últimos erros de um log do Windows (padrão: System). Só lê.
param(
    [string]$Log = "System",   # outro log útil: Application
    [int]$Horas = 24,          # quantas horas para trás
    [int]$Quantos = 15         # quantos eventos mostrar
)

$inicio = (Get-Date).AddHours(-$Horas)

Get-WinEvent -LogName $Log -MaxEvents 2000 -ErrorAction SilentlyContinue |
    Where-Object { ($_.Level -eq 1 -or $_.Level -eq 2) -and $_.TimeCreated -ge $inicio } |
    Select-Object -First $Quantos TimeCreated, Id, ProviderName, Message |
    Format-List
""",
       funciona=("Get-WinEvent lê o log pedido; -MaxEvents 2000 limita a leitura aos 2000 eventos mais recentes, para não varrer um log enorme.",
                 "O nível do evento é um número: 1 é crítico e 2 é erro (3 é aviso e 4 é informação).",
                 "O filtro mantém só críticos e erros que aconteceram depois do início do período (agora menos as horas escolhidas).",
                 "Select-Object -First limita a quantidade e Format-List mostra um evento por bloco, com a mensagem inteira."),
       testar=("Rode no laboratório com o log Application e depois com o System e compare com o Visualizador de Eventos.",
               "Se não aparecer nada, aumente as horas: um computador saudável pode mesmo não ter erros no dia."),
       cuidados=("O log Security (logins e falhas de login) exige administrador e outro tipo de filtro; este script foca nos logs System e Application.",
                 "Muitos erros são repetidos ou inofensivos: procure o que aparece perto do horário do problema, não todos.",
                 "Os 2000 eventos mais recentes podem cobrir poucas horas num log movimentado, e então o script não alcança o período pedido."),
       pergunta="O computador reiniciou sozinho de manhã. Onde você olha?",
       explicacao="Olho o log System do Windows no horário do problema. Com Get-WinEvent eu filtro só erros e eventos críticos das últimas horas e procuro IDs conhecidos, como 41, de desligamento sem aviso, "
                  "e 6008. Isso me dá uma pista antes de investigar driver, energia ou atualização."),

    _s("ps_tempo_ligado", "Tempo ligado e reinício pendente", POWERSHELL, 1, "Inventário", MODO_LEITURA,
       serve="Mostra desde quando o computador está ligado e procura sinais comuns de que o Windows está esperando um reinício.",
       quando="Atualização que 'não pegou', programa que se comporta mal ou computador que ninguém reinicia há semanas.",
       codigo=r"""
# Há quanto tempo o computador está ligado e se há reinício pendente. Só lê.
$inicio = (Get-CimInstance -ClassName Win32_OperatingSystem).LastBootUpTime
$tempo = (Get-Date) - $inicio
"Ligado desde {0:dd/MM/yyyy HH:mm} ({1} dias e {2} horas)" -f $inicio, $tempo.Days, $tempo.Hours

# Sinais comuns de reinício pendente (Windows Update e atualização de componentes)
$sinais = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
          "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending"
$pendente = $false
foreach ($caminho in $sinais) {
    if (Test-Path -Path $caminho) { $pendente = $true }
}
if ($pendente) { "Reinicio pendente: SIM" } else { "Reinicio pendente: nao encontrado" }
""",
       funciona=("LastBootUpTime, da classe Win32_OperatingSystem, é o momento em que o Windows iniciou; a subtração da hora atual dá o tempo ligado.",
                 "O operador -f formata a data (dd/MM/yyyy HH:mm) e mostra dias e horas separados.",
                 "Duas chaves do registro, criadas pelo Windows Update e pela atualização de componentes, indicam reinício pendente; Test-Path só pergunta se a chave existe, sem ler nem mudar nada.",
                 "A variável $pendente começa falsa e vira verdadeira se qualquer uma das chaves existir."),
       testar=("Rode e compare com o Gerenciador de Tarefas (aba Desempenho, CPU, campo Tempo de atividade).",
               "Instale uma atualização no laboratório que peça reinício e rode de novo: o resultado pode mudar para SIM, conforme o tipo de pendência."),
       cuidados=("A lista de sinais é parcial: existem outras formas de reinício pendente, então 'nao encontrado' não garante que não há.",
                 "Com a inicialização rápida do Windows, desligar e ligar nem sempre zera o tempo ligado: só reiniciar de verdade zera.",
                 "O script só lê; não reinicie o computador de ninguém sem avisar a pessoa."),
       pergunta="Como você sabe há quanto tempo um computador está ligado e se ele precisa reiniciar?",
       explicacao="Leio o horário do último boot na classe Win32_OperatingSystem e calculo a diferença até agora. Também verifico se existem as chaves do registro que o Windows cria quando há reinício pendente. "
                  "Assim recomendo o reinício com um motivo, em vez de pedir por rotina."),

    _s("ps_servicos_parados", "Serviços automáticos que estão parados", POWERSHELL, 1, "Inventário", MODO_LEITURA,
       serve="Lista os serviços do Windows que deveriam iniciar sozinhos (tipo Automático) mas estão parados.",
       quando="Algo 'parou de funcionar' (impressão, backup, banco de dados) e você quer ver se um serviço caiu.",
       codigo=r"""
# Serviços que deveriam iniciar sozinhos (Automático) e estão parados. Só lê.
# StartType é como o serviço inicia; Status é como ele está agora
$parados = Get-Service | Where-Object { $_.StartType -eq "Automatic" -and $_.Status -ne "Running" }

$parados | Sort-Object -Property DisplayName | Format-Table Status, Name, DisplayName -AutoSize

# Parado nem sempre é problema: alguns serviços só rodam quando precisam
"Total de servicos automaticos parados: $($parados.Count)"
""",
       funciona=("Get-Service lista todos os serviços; StartType diz como ele inicia (Automatic, Manual ou Disabled) e Status diz se está rodando.",
                 "O filtro fica com os que são Automatic e não estão Running.",
                 "Name é o nome curto usado nos comandos; DisplayName é o nome que aparece no painel de serviços.",
                 "$parados.Count conta quantos foram achados."),
       testar=("Rode no laboratório e compare com o painel Serviços (services.msc), ordenando por Tipo de Inicialização.",
               "Rode duas vezes, com alguns minutos de intervalo: a lista não deve mudar sozinha sem motivo."),
       cuidados=("Parado nem sempre é problema: alguns serviços automáticos só rodam quando precisam, ou terminam depois de fazer o trabalho.",
                 "Este script não inicia nem reinicia nada. Antes de iniciar um serviço, entenda por que ele parou (olhe o log de eventos).",
                 "A propriedade StartType precisa do Windows PowerShell 5.1 ou mais novo."),
       pergunta="A impressão parou de funcionar para todo mundo. Como você verifica os serviços?",
       explicacao="Listo os serviços configurados como automáticos que não estão em execução, com Get-Service e um filtro. Se o serviço de impressão aparece na lista, vejo no log de eventos por que parou "
                  "antes de iniciar de novo. Evito reiniciar às cegas, porque sem entender a causa o problema volta."),

    _s("ps_programas_instalados", "Programas instalados", POWERSHELL, 1, "Inventário", MODO_LEITURA,
       serve="Lista os programas instalados no computador, com versão, fabricante e data de instalação, lendo as chaves de desinstalação do registro.",
       quando="Inventário de software, caçar um programa que causa problema ou conferir se algo que não devia está instalado.",
       codigo=r"""
# Lista os programas instalados lendo o registro. Só lê.
# (Evita Win32_Product, que é lento e pode disparar o reparo dos programas.)
$chaves = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
          "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
          "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*"

Get-ItemProperty -Path $chaves -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName } |
    Sort-Object -Property DisplayName -Unique |
    Select-Object DisplayName, DisplayVersion, Publisher, InstallDate |
    Format-Table -AutoSize
""",
       funciona=("O Windows guarda cada programa instalado numa chave 'Uninstall' do registro; o script lê três: programas de 64 bits, de 32 bits (WOW6432Node) e os instalados só para o usuário atual (HKCU).",
                 "O asterisco no fim do caminho faz o Get-ItemProperty ler todas as chaves de dentro.",
                 "Where-Object { $_.DisplayName } descarta as entradas sem nome (atualizações e componentes).",
                 "Sort-Object -Unique ordena por nome e tira os repetidos; Select-Object escolhe as colunas."),
       testar=("Compare com 'Aplicativos instalados', nas Configurações do Windows: a lista deve ser parecida.",
               "Instale um programa pequeno no laboratório e rode de novo para vê-lo aparecer."),
       cuidados=("Programas instalados só para outros usuários não aparecem: o HKCU é só o do usuário que rodou o script.",
                 "Aplicativos da Microsoft Store não ficam nessas chaves; para eles existe o Get-AppxPackage.",
                 "Não troque por Win32_Product: além de lento, pode disparar a verificação ou o reparo dos programas."),
       pergunta="Como você faz um inventário dos programas instalados num computador?",
       explicacao="Leio as chaves Uninstall do registro, a de 64 bits e a de 32 bits, e mostro nome, versão e fabricante. Evito a classe Win32_Product porque ela é lenta e pode disparar reparos dos programas. "
                  "Para vários computadores, eu adaptaria o script para gravar o resultado num CSV."),

    _s("ps_inventario_csv", "Inventário rápido do computador em CSV", POWERSHELL, 2, "Inventário", MODO_ENSAIO,
       serve="Reúne nome, fabricante, modelo, número de série, Windows e memória do computador num relatório. Mostra na tela e só grava o CSV se você pedir (-Salvar).",
       quando="Montar a lista de computadores da empresa ou o inventário de uma sala: um CSV por máquina que depois vira planilha.",
       codigo=r"""
# Inventário rápido deste computador. Mostra na tela; só grava o CSV se você pedir (-Salvar).
param([switch]$Salvar, [string]$Pasta = ".")

$sistema = Get-CimInstance -ClassName Win32_OperatingSystem
$maquina = Get-CimInstance -ClassName Win32_ComputerSystem
$bios = Get-CimInstance -ClassName Win32_BIOS

# Cada Add-Member acrescenta uma coluna ao relatório (um objeto vazio, preenchido aos poucos)
$linha = New-Object -TypeName PSObject
$linha | Add-Member -MemberType NoteProperty -Name Computador -Value $maquina.Name
$linha | Add-Member -MemberType NoteProperty -Name Fabricante -Value $maquina.Manufacturer
$linha | Add-Member -MemberType NoteProperty -Name Modelo -Value $maquina.Model
$linha | Add-Member -MemberType NoteProperty -Name Serie -Value $bios.SerialNumber
$linha | Add-Member -MemberType NoteProperty -Name Windows -Value $sistema.Caption
$memoria = [math]::Round($maquina.TotalPhysicalMemory / 1GB, 1)
$linha | Add-Member -MemberType NoteProperty -Name MemoriaGB -Value $memoria
$linha | Format-List

# Sem -Salvar nada é gravado; o -NoClobber recusa sobrescrever um arquivo que já existe
if ($Salvar) {
    $arquivo = Join-Path $Pasta ("inventario_{0}_{1:yyyy-MM-dd}.csv" -f $maquina.Name, (Get-Date))
    $linha | Export-Csv -Path $arquivo -NoTypeInformation -NoClobber -Encoding UTF8
    "Gravado em: $arquivo"
} else {
    "Nada foi gravado. Para gerar o CSV, rode de novo com -Salvar."
}
""",
       funciona=("Três consultas CIM leem os dados: o sistema operacional, o computador e a BIOS.",
                 "New-Object PSObject cria um objeto vazio e Add-Member acrescenta uma propriedade por vez (nome e valor): é assim que se monta uma linha de relatório.",
                 "[math]::Round(... / 1GB, 1) converte a memória de bytes para GB, com uma casa decimal.",
                 "Sem -Salvar o script só mostra a tela e avisa que nada foi gravado; com -Salvar grava o CSV, com a data no nome.",
                 "Export-Csv -NoClobber recusa gravar se o arquivo já existir, então nunca sobrescreve um relatório antigo."),
       testar=("Rode sem -Salvar primeiro e leia a saída; depois rode com -Salvar numa pasta de teste e abra o CSV no Bloco de Notas ou no Excel.",
               "Rode duas vezes com -Salvar no mesmo dia: a segunda deve recusar com um erro (NoClobber), e esse é o comportamento certo."),
       cuidados=("O número de série e o nome do computador identificam o equipamento: guarde o CSV num lugar controlado, não num chat público.",
                 "No Windows PowerShell 5.1, -Encoding UTF8 grava com BOM, que o Excel entende; em versões novas o padrão muda, então confira os acentos.",
                 "Em algumas máquinas virtuais o número de série vem vazio ou genérico."),
       pergunta="Pediram o inventário das máquinas de uma sala. Como você automatiza isso?",
       explicacao="Faço um script que consulta o computador com Get-CimInstance, coloca nome, modelo, série, Windows e memória num objeto e exporta para CSV. Por padrão ele só mostra na tela; para gravar eu preciso "
                  "pedir com um parâmetro, e ele nunca sobrescreve um arquivo existente. Depois junto os CSVs numa planilha."),

    _s("ps_limpar_antigos", "Limpar arquivos antigos de uma pasta (com -WhatIf)", POWERSHELL, 2, "Limpeza em modo seguro", MODO_ENSAIO,
       serve="Procura arquivos sem alteração há mais de N dias numa pasta de teste e MOSTRA o que seria apagado. Só apaga se você usar o parâmetro -Apagar.",
       quando="Pasta temporária ou de exportação que enche sozinha e precisa de limpeza periódica.",
       codigo=r"""
# Apaga arquivos antigos de uma pasta de TESTE. Por padrão só MOSTRA o que seria apagado (ensaio).
param(
    [string]$Pasta = ".\lab_temporarios",   # use uma pasta de teste, nunca a raiz de um disco
    [int]$Dias = 30,                        # só entram arquivos sem alteração há mais de N dias
    [switch]$Apagar                         # sem esta chave, nada é apagado
)

if (-not (Test-Path -Path $Pasta -PathType Container)) {
    Write-Output "Pasta nao encontrada: $Pasta"
    exit 1
}

$limite = (Get-Date).AddDays(-$Dias)
$arquivos = Get-ChildItem -Path $Pasta -File -Recurse | Where-Object { $_.LastWriteTime -lt $limite }
"Arquivos candidatos: $($arquivos.Count)"

# -WhatIf:(-not $Apagar) liga o ensaio sempre que a chave -Apagar não foi usada
if ($arquivos) { $arquivos | Remove-Item -WhatIf:(-not $Apagar) }
""",
       funciona=("param declara as opções: pasta, dias e a chave -Apagar; [switch] é uma opção que vale falso se você não escrever nada.",
                 "O script confere se a pasta existe e calcula a data limite (agora menos N dias).",
                 "Get-ChildItem -File -Recurse com Where-Object escolhe os arquivos mais antigos que o limite.",
                 "Remove-Item -WhatIf:(-not $Apagar): sem -Apagar o valor é verdadeiro e o PowerShell só descreve o que faria; com -Apagar o -WhatIf desliga e o arquivo é apagado.",
                 "Não há -Force nem -Recurse no Remove-Item: ele não apaga pastas inteiras nem arquivos protegidos."),
       testar=("Crie uma pasta lab_temporarios com arquivos de teste e dê a alguns uma data antiga (a propriedade LastWriteTime do arquivo pode ser mudada pelo PowerShell).",
               "Rode sem -Apagar: o PowerShell escreve uma linha 'What if' para cada arquivo e nada some. Confira a lista com atenção.",
               "Só quando a lista estiver certa, rode com -Apagar na pasta de teste e confira que só os arquivos listados sumiram."),
       cuidados=("O Remove-Item apaga direto, sem passar pela Lixeira: não existe 'desfazer'. Faça backup antes de usar numa pasta de verdade.",
                 "Nunca aponte para a raiz de um disco, para as pastas do Windows ou para os documentos de alguém.",
                 "LastWriteTime mostra a última alteração, não o último uso: um arquivo importante pode estar parado e ainda ser necessário."),
       pergunta="Como você automatiza a limpeza de uma pasta temporária sem correr o risco de apagar o que não devia?",
       explicacao="Meu script começa em modo ensaio: usa o -WhatIf, que só mostra o que seria apagado. Só rodo de verdade depois de conferir a lista, com um parâmetro explícito, e sem -Force nem -Recurse no comando de apagar. "
                  "Antes de usar numa pasta de verdade eu faço backup e testo num laboratório."),

    _s("ps_backup_robocopy", "Backup de uma pasta com robocopy (com ensaio)", POWERSHELL, 2, "Backup e rotina", MODO_ENSAIO,
       serve="Copia uma pasta para um destino com a data e a hora no nome. Por padrão só LISTA o que copiaria (robocopy /L); copia de verdade só com -Executar.",
       quando="Antes de uma mudança importante (atualização, troca de computador) ou como rotina simples de cópia de uma pasta de trabalho.",
       codigo=r"""
# Copia uma pasta para um backup com data no nome. Por padrão é ENSAIO: o robocopy só lista (/L).
param(
    [string]$Origem = ".\dados_lab",
    [string]$DestinoBase = ".\backup_lab",
    [switch]$Executar          # sem esta chave nada é copiado
)

if (-not (Test-Path -Path $Origem -PathType Container)) {
    Write-Output "Origem nao encontrada: $Origem"
    exit 1
}

$destino = Join-Path $DestinoBase (Get-Date -Format "yyyy-MM-dd_HHmmss")
if ($Executar) {
    "COPIANDO: $Origem -> $destino"
    robocopy $Origem $destino /E /R:1 /W:1
} else {
    "ENSAIO (nada sera copiado): $Origem -> $destino"
    robocopy $Origem $destino /E /R:1 /W:1 /L
}

# Codigos do robocopy: de 0 a 7 e sucesso (soma de bits); 8 ou mais e erro
"Codigo de saida do robocopy: $LASTEXITCODE"
""",
       funciona=("Join-Path e Get-Date -Format montam um destino novo a cada execução (ano-mês-dia_horaminutosegundo), então um backup não substitui o outro.",
                 "O robocopy é o programa do Windows para copiar pastas com confiança; /E copia as subpastas, e /R:1 /W:1 tentam uma vez e esperam um segundo em caso de erro.",
                 "/L faz o robocopy só listar, sem copiar nada: é o modo ensaio. O script só deixa de usar o /L quando você usa -Executar.",
                 "O robocopy devolve um código em $LASTEXITCODE: de 0 a 7 é sucesso (a soma de bits diz o que aconteceu) e 8 ou mais é erro.",
                 "Não usa /MIR nem /PURGE, que apagam no destino o que não existe mais na origem."),
       testar=("Crie dados_lab com alguns arquivos e rode sem -Executar: o robocopy lista os arquivos e a pasta de destino NÃO é criada.",
               "Rode com -Executar e compare as duas pastas; rode de novo e veja que o destino novo tem outro nome."),
       cuidados=("O destino deve ter espaço e ficar em outro disco ou outra máquina: backup no mesmo disco não protege de falha do disco.",
                 "Arquivos abertos ou bloqueados podem não ser copiados: leia o relatório do robocopy.",
                 "Teste a restauração: um backup que nunca foi restaurado é só uma esperança."),
       pergunta="Como você faz uma cópia de segurança simples de uma pasta e como evita errar?",
       explicacao="Uso o robocopy para copiar a pasta para um destino com data no nome, de modo que nenhum backup antigo é substituído. O script começa em ensaio, só listando com /L, e só copia quando eu peço de forma explícita. "
                  "Depois confiro o código de saída e testo a restauração de um arquivo."),
)

_BASH = (
    _s("sh_uso_disco", "Uso de disco com aviso de limite", BASH, 1, "Arquivos e disco", MODO_LEITURA,
       serve="Mostra o uso de cada sistema de arquivos (tamanho, usado, livre e porcentagem) e marca com ATENCAO os que passaram do limite escolhido.",
       quando="Servidor lento ou serviço que parou de gravar: disco cheio é uma das primeiras suspeitas.",
       codigo=r"""
#!/usr/bin/env bash
# Mostra o uso de cada sistema de arquivos e avisa os que passaram do limite. Só lê.
LIMITE=85    # avisa quando o uso é de 85% ou mais

echo "Sistema | tamanho | usado | livre | uso | ponto de montagem"
df -h --output=source,size,used,avail,pcent,target -x tmpfs -x devtmpfs -x squashfs | tail -n +2 |
while read -r origem tamanho usado livre percentual ponto; do
    numero="${percentual%\%}"                         # tira o sinal de % do final
    case "$numero" in ''|*[!0-9]*) continue ;; esac   # ignora o que não for número
    aviso=""
    if [ "$numero" -ge "$LIMITE" ]; then
        aviso="  <-- ATENCAO"
    fi
    echo "$origem | $tamanho | $usado | $livre | $percentual | $ponto$aviso"
done
""",
       funciona=("O df mostra o uso dos sistemas de arquivos; --output escolhe as colunas e -x deixa de fora os tipos que não são discos de verdade (tmpfs, devtmpfs, squashfs).",
                 "O tail -n +2 pula a primeira linha, que é o cabeçalho (assim o script não depende do idioma do sistema).",
                 "O laço while read lê a saída linha a linha e separa as colunas em variáveis; a última variável fica com o resto da linha.",
                 "Um trecho do script tira o sinal de % do final do percentual, e o case ignora o que não for número.",
                 "O teste [ ... -ge ... ] compara números: se o uso for igual ou maior que o limite, a linha ganha o aviso."),
       testar=("Rode num Linux de laboratório: o script só lê.",
               "Compare com o resultado de df -h: os números têm que ser os mesmos.",
               "Mude LIMITE para 1 e rode de novo: todas as linhas devem ganhar o aviso."),
       cuidados=("A opção --output é do df do GNU (as distribuições Linux comuns); no macOS e nos BSD o df é diferente.",
                 "Espaço livre não é tudo: o disco pode estar sem inodes (veja df -i) e não deixar criar arquivos mesmo com espaço sobrando.",
                 "O script só mostra: liberar espaço é uma decisão com o dono do sistema, e com backup."),
       pergunta="Um servidor Linux parou de gravar arquivos. Qual é a primeira coisa que você confere sobre o disco?",
       explicacao="Confiro o uso com df -h e vejo se algum sistema de arquivos está perto de 100%. Também olho os inodes com df -i, porque o disco pode ter espaço e mesmo assim não deixar criar arquivos. "
                  "Esse script faz a primeira checagem e avisa quando o uso passa do limite."),

    _s("sh_maiores_pastas", "Pastas que mais ocupam espaço", BASH, 1, "Arquivos e disco", MODO_LEITURA,
       serve="Mostra, do maior para o menor, o tamanho de cada item dentro de uma pasta (só o primeiro nível).",
       quando="Disco cheio: você quer saber em qual pasta está o peso (logs, cache, backups esquecidos) antes de decidir o que fazer.",
       codigo=r"""
#!/usr/bin/env bash
# Mostra as pastas que mais ocupam espaço dentro de uma pasta. Só lê: não apaga nem move nada.
PASTA="${1:-.}"       # pasta a examinar (padrão: a pasta atual)
QUANTAS="${2:-10}"    # quantas linhas mostrar

if [ ! -d "$PASTA" ]; then
    echo "Pasta não encontrada: $PASTA"
    exit 1
fi

echo "Maiores itens dentro de: $PASTA (a primeira linha é o total da própria pasta)"
du -x -h --max-depth=1 "$PASTA" 2>/dev/null | sort -rh | head -n "$QUANTAS"
""",
       funciona=("A pasta vem do primeiro argumento e a quantidade de linhas do segundo; a forma ${1:-.} quer dizer 'o valor, ou este padrão se estiver vazio'.",
                 "O teste [ ! -d ... ] confere se a pasta existe antes de continuar; se não existir, o script avisa e sai com o código 1 (erro).",
                 "O du -x -h --max-depth=1 mede cada item do primeiro nível em formato legível (-h) sem atravessar para outros discos (-x).",
                 "O sort -rh ordena do maior para o menor entendendo unidades como K, M e G; o head fica só com as primeiras linhas.",
                 "O 2>/dev/null joga fora as mensagens de 'permissão negada', para a lista ficar limpa."),
       testar=("Rode primeiro numa pasta de teste que você criou, com algumas subpastas de tamanhos diferentes.",
               "Compare com o tamanho que o gerenciador de arquivos mostra para as mesmas pastas: tem que ser parecido.",
               "Rode com um nome de pasta que não existe e veja a mensagem de erro."),
       cuidados=("Subpastas sem permissão não entram na soma (o erro é escondido de propósito), então o total pode sair menor que o real.",
                 "O du mede o espaço que os arquivos ocupam no disco, que pode ser diferente do tamanho que o gerenciador de arquivos mostra para cada arquivo.",
                 "O script só lista: apagar é decisão do dono do sistema, e com backup."),
       pergunta="O disco de um servidor encheu. Como você encontra o que está ocupando o espaço?",
       explicacao="Uso o du com profundidade 1 na pasta suspeita e ordeno do maior para o menor. Repito entrando na pasta que mais pesa até achar o culpado, que costuma ser log, cache ou backup antigo. "
                  "Só depois, com o dono do sistema, decido o que limpar."),

    _s("sh_arquivos_grandes", "Arquivos maiores que um tamanho", BASH, 1, "Arquivos e disco", MODO_LEITURA,
       serve="Lista os arquivos acima de um tamanho (em MB) dentro de uma pasta, no mesmo disco, do maior para o menor, mostrando os 20 primeiros.",
       quando="Achar vídeos, imagens de disco, dumps de banco e backups esquecidos que enchem o disco.",
       codigo=r"""
#!/usr/bin/env bash
# Lista os arquivos maiores que um tamanho (em MB) dentro de uma pasta. Só lê.
PASTA="${1:-.}"       # pasta a examinar (padrão: a pasta atual)
MB="${2:-100}"        # tamanho mínimo, em MB

if [ ! -d "$PASTA" ]; then
    echo "Pasta não encontrada: $PASTA"
    exit 1
fi

# -xdev fica no mesmo disco; -type f só arquivos; -size +100M é "maior que 100 MB"
find "$PASTA" -xdev -type f -size +"${MB}"M -exec du -h {} + 2>/dev/null | sort -rh | head -n 20
""",
       funciona=("O find percorre a pasta; -xdev não sai para outros discos, -type f pega só arquivos e -size +100M escolhe os maiores que 100 MB (o número vem do segundo argumento).",
                 "O -exec du -h {} + roda o du, que só mede, nos arquivos achados, em grupos; as chaves {} são o lugar onde entram os nomes.",
                 "O sort -rh ordena do maior para o menor e o head -n 20 mostra os 20 primeiros.",
                 "O erro de permissão é escondido com 2>/dev/null, para não poluir a lista."),
       testar=("Crie numa pasta de teste um arquivo grande (com fallocate -l 200M teste.bin, ou copiando um arquivo grande que você já tenha) e rode o script apontando para ela.",
               "Rode com um tamanho maior que o do arquivo de teste e veja a lista ficar vazia."),
       cuidados=("A letra M do find é mebibyte (1024 vezes 1024 bytes), então o corte fica um pouco acima de 100 MB decimais.",
                 "Arquivo grande pode ser banco de dados, máquina virtual ou backup em uso: não apague sem saber o que é.",
                 "Em pastas enormes a busca demora e carrega o disco: comece por uma subpasta."),
       pergunta="Como você acha os arquivos gigantes que estão enchendo um servidor?",
       explicacao="Uso o find com -size para filtrar arquivos acima de um tamanho, sem sair do disco com -xdev, e ordeno pelo tamanho. O script só lista: antes de apagar qualquer coisa eu descubro de quem é o arquivo, "
                  "se está em uso e se existe backup."),

    _s("sh_servicos", "Serviços que falharam e estado dos principais", BASH, 1, "Inventário", MODO_LEITURA,
       serve="Mostra os serviços do systemd que falharam e o estado (ativo ou não) de uma lista de serviços que você escolhe.",
       quando="Aplicação fora do ar ou lenta: confirmar se algum serviço caiu, antes de investigar a fundo.",
       codigo=r"""
#!/usr/bin/env bash
# Mostra os serviços (systemd) que falharam e o estado de alguns serviços à sua escolha. Só lê.
SERVICOS="ssh cron rsyslog"    # exemplo: troque pelos serviços do seu servidor

echo "== Serviços com falha =="
systemctl --failed --no-pager

echo
echo "== Estado dos serviços escolhidos =="
for servico in $SERVICOS; do
    estado=$(systemctl is-active "$servico" 2>/dev/null)
    echo "$servico: ${estado:-desconhecido}"
done
""",
       funciona=("O systemctl --failed lista as unidades que terminaram com falha; --no-pager imprime tudo direto, sem abrir a paginação.",
                 "A variável SERVICOS guarda os nomes separados por espaço; o laço for passa por um de cada vez.",
                 "O systemctl is-active responde com uma palavra (active, inactive, failed...), que o script guarda na variável estado.",
                 "A forma ${estado:-desconhecido} usa a palavra 'desconhecido' se a variável vier vazia."),
       testar=("Rode numa máquina virtual de laboratório com systemd: o script só lê.",
               "Compare o resultado de um dos serviços com systemctl status nome-do-servico.",
               "Ponha na lista um nome que não existe e veja que o script continua sem quebrar."),
       cuidados=("Só serve em sistemas com systemd, e os nomes dos serviços mudam conforme a distribuição (por exemplo, ssh ou sshd).",
                 "Para um nome que não existe o systemctl costuma responder inactive: confirme com systemctl status.",
                 "O script não inicia nem reinicia nada: antes de reiniciar um serviço, leia o log dele para entender por que caiu."),
       pergunta="Um sistema web ficou fora do ar. Como você verifica se algum serviço caiu no Linux?",
       explicacao="Uso o systemctl para ver os serviços que falharam e o estado do serviço que me interessa. Se algum caiu, leio o log dele com o journalctl antes de reiniciar, "
                  "porque reiniciar sem entender a causa só adia o problema."),

    _s("sh_portas_escuta", "Portas que este computador está escutando", BASH, 1, "Rede", MODO_LEITURA,
       serve="Lista os protocolos e as portas em que ESTE computador aceita conexões (TCP e UDP), para você conferir o que ele está oferecendo à rede.",
       quando="Revisão básica de segurança de um servidor seu: tem algum serviço escutando que não deveria?",
       codigo=r"""
#!/usr/bin/env bash
# Lista as portas que ESTE computador está escutando (quem aceita conexões). Só lê.
# Não testa outros computadores: serve para conferir o que o seu servidor está oferecendo.

echo "Protocolo  Endereço local:porta"
ss -tuln | awk 'NR > 1 { print $1 "  " $5 }' | sort -u
""",
       funciona=("O ss mostra os soquetes de rede; -t é TCP, -u é UDP, -l só os que estão escutando e -n mostra números em vez de nomes.",
                 "O awk pega a coluna do protocolo (1) e a do endereço local com a porta (5), e o NR > 1 ignora o cabeçalho.",
                 "O sort -u ordena e tira as linhas repetidas.",
                 "Um endereço local de loopback só aceita conexões de dentro da própria máquina; um asterisco quer dizer todos os endereços, ou seja, o serviço aceita conexões de fora."),
       testar=("Rode num servidor de laboratório e compare com o que você sabe que está instalado (SSH, servidor web...).",
               "Inicie um serviço de teste no laboratório e veja a porta nova aparecer; pare o serviço e veja a porta sumir."),
       cuidados=("Mostra só o que escuta localmente: não prova que a porta é alcançável de fora, porque firewall e roteador também contam.",
                 "Para saber qual programa usa cada porta é preciso a opção -p e, em geral, ser administrador: isso não está neste script.",
                 "Use só no seu computador ou nos equipamentos da sua empresa, com autorização."),
       pergunta="Como você descobre quais portas um servidor Linux está deixando abertas?",
       explicacao="Rodo o ss com as opções de escuta e vejo quais protocolos e portas estão ativos neste servidor. Confiro se cada porta tem um motivo, como o SSH ou o serviço web. "
                  "Se aparece algo que não reconheço, descubro qual programa é antes de mexer e só depois decido com o responsável."),

    _s("sh_ips_no_log", "Endereços IP mais frequentes num log", BASH, 2, "Logs e eventos", MODO_LEITURA,
       serve="Conta quantas vezes cada endereço IP aparece num arquivo de log e mostra os mais frequentes.",
       quando="Servidor web ou de aplicação com muito acesso: quem está acessando mais? Também ajuda a achar origens repetitivas.",
       codigo=r"""
#!/usr/bin/env bash
# Conta quantas vezes cada endereço IP aparece num arquivo de log. Só lê.
ARQUIVO="${1:-}"      # arquivo de log a examinar
QUANTOS="${2:-10}"    # quantas linhas mostrar

if [ -z "$ARQUIVO" ] || [ ! -r "$ARQUIVO" ]; then
    echo "Uso: $0 arquivo_de_log [quantos]"
    exit 1
fi

# -E: expressão regular estendida; -o: mostra só o trecho que combinou
grep -Eo '([0-9]{1,3}\.){3}[0-9]{1,3}' "$ARQUIVO" | sort | uniq -c | sort -rn | head -n "$QUANTOS"
""",
       funciona=("O arquivo e a quantidade de linhas vêm da linha de comando; se o arquivo não for informado ou não puder ser lido, o script mostra como usar e sai.",
                 "O grep -Eo usa expressão regular estendida (-E) e mostra só o trecho que combinou (-o): quatro grupos de um a três dígitos separados por ponto.",
                 "O sort junta os iguais, o uniq -c conta quantas vezes cada um aparece e o sort -rn ordena do maior número para o menor.",
                 "O head limita o resultado às primeiras linhas."),
       testar=("Crie um arquivo de teste com algumas linhas usando só endereços de exemplo (192.0.2.10, 203.0.113.7 e 198.51.100.4), uns repetidos, e rode o script: as contagens têm que bater com as suas.",
               "Rode com um arquivo que não existe e veja a mensagem de uso."),
       cuidados=("A expressão acha o formato, não valida o endereço: quatro números separados por ponto entram na contagem mesmo que algum passe de 255.",
                 "Logs têm dados de pessoas (endereços, nomes): não cole o resultado em chat público e siga as regras de privacidade da empresa.",
                 "Muito acesso de um endereço não é, sozinho, sinal de ataque: pode ser um proxy, um monitoramento ou um sistema legítimo."),
       pergunta="Como você descobre qual endereço mais acessa um servidor web olhando o log?",
       explicacao="Extraio os endereços IP do log com o grep, conto com sort e uniq -c e ordeno pelo maior número. Isso mostra quem mais acessa. Antes de concluir que é um problema, confiro se não é um proxy, "
                  "um monitoramento ou um usuário legítimo, e trato o log como dado sensível."),

    _s("sh_falhas_login", "Tentativas de login SSH que falharam, por origem", BASH, 2, "Logs e eventos", MODO_LEITURA,
       serve="Conta, por endereço de origem, as tentativas de login por SSH que falharam e mostra as 10 origens mais frequentes. Só lê o log.",
       quando="Revisar a segurança de um servidor exposto à internet: há muita tentativa vinda do mesmo lugar?",
       codigo=r"""
#!/usr/bin/env bash
# Conta as tentativas de login por SSH que falharam, por origem. Só lê o log.
# O arquivo muda conforme a distribuição: auth.log (Debian e Ubuntu) ou secure (família Red Hat).
LOG="${1:-/var/log/auth.log}"

if [ ! -r "$LOG" ]; then
    echo "Não consegui ler $LOG (talvez precise de permissão de administrador, ou o arquivo tem outro nome)."
    exit 1
fi

echo "Tentativas que falharam, por origem (as mais frequentes primeiro):"
grep 'Failed password' "$LOG" | sed -E 's/.* from ([^ ]+).*/\1/' | sort | uniq -c | sort -rn | head -n 10
""",
       funciona=("O arquivo do log é o primeiro argumento; sem argumento o script usa o auth.log, e sai com uma mensagem se não puder lê-lo.",
                 "O grep pega só as linhas em que o SSH registrou uma tentativa recusada. O script não lê nem mostra senha nenhuma: o log só diz que a tentativa falhou.",
                 "O sed -E fica só com a palavra que vem depois de ' from ', que é a origem da tentativa.",
                 "Então sort | uniq -c | sort -rn conta e ordena da origem mais frequente para a menos frequente, e o head mostra as 10 primeiras."),
       testar=("Crie um log de teste com algumas linhas de exemplo no mesmo formato e rode o script apontando para ele.",
               "Num servidor de laboratório com SSH, erre a senha de propósito algumas vezes a partir de outro computador seu e rode o script: a origem deve aparecer com a contagem."),
       cuidados=("Ler esse log costuma exigir permissão de administrador.",
                 "O texto da mensagem pode mudar com a versão do SSH e com o idioma do sistema: se nada aparecer, olhe uma linha do log e ajuste o trecho procurado.",
                 "O log tem nomes de usuários e endereços: é dado sensível. Contar tentativas não bloqueia ninguém; bloquear é outro passo, com ferramentas próprias e aprovação."),
       pergunta="O servidor SSH está recebendo muitas tentativas de acesso. Como você mede isso?",
       explicacao="Leio o log de autenticação, filtro as linhas de falha de login e conto por endereço de origem. Isso mostra se a maioria vem de poucos endereços. O passo seguinte, como limitar tentativas "
                  "ou usar chave em vez de senha, eu proponho para aprovação e testo antes de aplicar."),

    _s("sh_backup_tar", "Backup compactado de uma pasta (tar.gz) com ensaio", BASH, 2, "Backup e rotina", MODO_ENSAIO,
       serve="Cria um arquivo .tar.gz com o conteúdo de uma pasta, com a data e a hora no nome. Por padrão só mostra o que faria; cria de verdade quando você muda a variável EXECUTAR para sim.",
       quando="Antes de mexer num servidor ou numa pasta importante, ou como rotina simples de cópia de uma pasta de trabalho.",
       codigo=r"""
#!/usr/bin/env bash
# Cria um backup compactado (tar.gz) de uma pasta. Por padrão é ENSAIO: só mostra o que faria.
ORIGEM="${1:-./dados_lab}"          # pasta que será copiada
DESTINO="${2:-./backup_lab}"        # pasta onde o backup será guardado
EXECUTAR="nao"                      # mude para "sim", de propósito, para criar o backup de verdade

if [ ! -d "$ORIGEM" ]; then
    echo "Origem não encontrada: $ORIGEM"
    exit 1
fi

ARQUIVO="$DESTINO/backup_$(date +%Y-%m-%d_%H%M%S).tar.gz"

if [ "$EXECUTAR" = "sim" ]; then
    mkdir -p "$DESTINO"
    tar -czf "$ARQUIVO" -C "$ORIGEM" .
    echo "Backup criado: $ARQUIVO"
    tar -tzf "$ARQUIVO" | head -n 5     # confere que o arquivo pode ser lido
else
    echo "ENSAIO: criaria $ARQUIVO com o conteúdo de $ORIGEM"
    echo "Para criar de verdade, mude a variável EXECUTAR para sim no começo do script."
fi
""",
       funciona=("A variável EXECUTAR começa valendo nao: é a trava. Para criar o backup de verdade é preciso editar o script e mudar para sim.",
                 "O date +%Y-%m-%d_%H%M%S monta a data e a hora no nome (ano-mês-dia_horaminutosegundo), então um backup não substitui o outro.",
                 "No modo ensaio o script só escreve na tela o nome do arquivo que seria criado.",
                 "No modo de verdade, o mkdir -p cria a pasta de destino se faltar e o tar -czf cria o arquivo (c cria, z compacta com gzip, f dá o nome); o -C entra na pasta de origem para os caminhos ficarem relativos.",
                 "O tar -tzf lista o começo do conteúdo do arquivo criado: é a conferência de que ele pode ser lido."),
       testar=("Crie dados_lab com alguns arquivos e rode: o ensaio não cria nada (confirme com ls).",
               "Mude EXECUTAR para sim, rode, e restaure o backup numa pasta de teste para conferir (tar -xzf arquivo -C pasta_de_teste).",
               "Compare a pasta restaurada com a original."),
       cuidados=("Backup no mesmo disco da origem não protege de falha do disco: guarde uma cópia em outro lugar.",
                 "Arquivos que você não tem permissão de ler ficam de fora (o tar avisa): leia a saída.",
                 "Backup que nunca foi restaurado é só uma esperança: teste a restauração de tempos em tempos.",
                 "Aqui não há senha nem criptografia: se há dados sensíveis, proteja o arquivo."),
       pergunta="Como você faz um backup simples de uma pasta no Linux e como garante que ele serve?",
       explicacao="Uso o tar com gzip para compactar a pasta num arquivo com a data no nome e depois listo o conteúdo para ver que ele abre. Meu script começa em modo ensaio e só cria o arquivo quando eu mudo "
                  "a variável de propósito. O teste de verdade é restaurar numa pasta à parte."),

    _s("sh_limpar_antigos", "Limpar arquivos antigos de uma pasta (com ensaio)", BASH, 2, "Limpeza em modo seguro", MODO_ENSAIO,
       serve="Procura arquivos sem alteração há mais de N dias numa pasta de teste e MOSTRA o que seria apagado. Só apaga se você mudar a variável APAGAR para sim.",
       quando="Pasta temporária ou de exportação que enche sozinha e precisa de limpeza periódica.",
       codigo=r"""
#!/usr/bin/env bash
# Apaga arquivos antigos de uma pasta de TESTE. Por padrão é ENSAIO: só mostra o que seria apagado.
PASTA="${1:-./lab_temporarios}"     # use uma pasta de teste, nunca a raiz do disco
DIAS="${2:-30}"                     # só entram arquivos sem alteração há mais de N dias
APAGAR="nao"                        # mude para "sim", de propósito, para apagar de verdade

# Recusa pasta vazia, a raiz do sistema e a sua pasta pessoal
case "$PASTA" in
    ""|/|"$HOME") echo "Pasta não permitida: '$PASTA'"; exit 1 ;;
esac
if [ ! -d "$PASTA" ]; then
    echo "Pasta não encontrada: $PASTA"
    exit 1
fi

find "$PASTA" -type f -mtime +"$DIAS" | while IFS= read -r arquivo; do
    if [ "$APAGAR" = "sim" ]; then
        rm -- "$arquivo"
        echo "apagado: $arquivo"
    else
        echo "ENSAIO, seria apagado: $arquivo"
    fi
done
""",
       funciona=("A variável APAGAR começa valendo nao: o ensaio é o padrão, e só uma edição consciente do script liga a exclusão.",
                 "O case recusa pasta vazia, a raiz do sistema e a sua pasta pessoal (HOME) antes de qualquer coisa.",
                 "O find -type f -mtime +30 lista só arquivos (nunca pastas) que não mudam há mais de 30 dias; o laço while read recebe um nome por vez.",
                 "Para cada arquivo, se APAGAR for sim ele roda rm -- (os dois traços evitam que um nome começando com hífen seja lido como opção); senão só escreve ENSAIO na tela.",
                 "Não existe -r nem -f no comando de apagar: o script não apaga pastas e não força nada."),
       testar=("Crie lab_temporarios com arquivos de teste e dê data antiga a alguns (touch -d '40 days ago' arquivo, no Linux com GNU).",
               "Rode em ensaio e confira a lista com atenção: tem que ter só os arquivos antigos.",
               "Só então mude APAGAR para sim, numa pasta de teste, e confira que só os listados sumiram."),
       cuidados=("O rm não usa lixeira: apagado é apagado. Faça backup antes de usar numa pasta de verdade.",
                 "O -mtime conta dias inteiros: +30 pega arquivos com mais de 30 dias completos (na prática, 31 ou mais).",
                 "Nomes de arquivo com quebra de linha confundem o laço while read: não use o script em pastas assim.",
                 "A trava só protege quem lê o script antes: nunca mude a variável sem conferir a lista do ensaio."),
       pergunta="Como você limpa arquivos antigos de uma pasta sem arriscar apagar o que não devia?",
       explicacao="Meu script começa em ensaio: só mostra o que apagaria. Ele recusa pastas perigosas como a raiz, só considera arquivos, nunca pastas, e não usa -r nem -f. "
                  "Só mudo a variável para apagar de verdade depois de conferir a lista, em pasta de teste e com backup."),

    _s("sh_usuarios_locais", "Contas de pessoas, logins ativos e últimos acessos", BASH, 1, "Usuários e contas", MODO_LEITURA,
       serve="Mostra as contas de usuário comuns que podem entrar no sistema, quem está logado agora e os 5 últimos logins.",
       quando="Auditoria básica de um servidor: quem tem conta aqui, quem está usando e quem entrou por último.",
       codigo=r"""
#!/usr/bin/env bash
# Lista as contas de pessoas deste computador, quem está logado agora e os últimos logins. Só lê.
echo "== Contas com shell de login (UID de pessoa comum) =="
# $3 é o número da conta (UID) e $7 é o shell; contas de sistema ficam de fora
getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 && $7 !~ /(nologin|false)$/ { print $1 "  (UID " $3 ")  shell: " $7 }'

echo
echo "== Quem está logado agora =="
who

echo
echo "== Últimos 5 logins (do histórico do sistema) =="
last -n 5
""",
       funciona=("O getent passwd lista as contas que o sistema conhece (do arquivo local e, se estiver configurado, também as do domínio); a lista não mostra senhas.",
                 "O awk -F: separa cada linha pelos dois-pontos: $3 é o número da conta (UID) e $7 é o shell.",
                 "Contas de pessoas comuns costumam ter UID a partir de 1000 em boa parte das distribuições; o script mostra de 1000 a 59999 e descarta quem tem shell nologin ou false, que são contas que não entram no sistema.",
                 "O who mostra quem está logado agora e o last -n 5 mostra os 5 últimos logins registrados."),
       testar=("Rode num Linux de laboratório e compare com o arquivo de contas do sistema (cat /etc/passwd).",
               "Crie uma conta de teste no laboratório, com a ferramenta do seu sistema, e rode de novo: ela deve aparecer (e as contas de sistema não)."),
       cuidados=("O limite de 1000 é o padrão de muitas distribuições, não uma lei: confira o valor de UID_MIN no arquivo /etc/login.defs da sua.",
                 "Contas de domínio só aparecem se o getent estiver configurado para elas.",
                 "O last depende do histórico de logins, que pode estar vazio em alguns sistemas (containers, por exemplo).",
                 "Conta desconhecida não é para apagar na hora: pergunte ao responsável."),
       pergunta="Como você lista quem tem acesso a um servidor Linux e quem está conectado agora?",
       explicacao="Listo as contas com getent passwd, filtrando as de pessoas comuns pelo número de UID e pelo shell. Depois uso o who para ver quem está conectado e o last para ver os últimos acessos. "
                  "Uma conta que eu não reconheço eu não apago: pergunto ao responsável."),

    _s("sh_inventario", "Inventário rápido do computador Linux", BASH, 1, "Inventário", MODO_LEITURA,
       serve="Mostra nome, sistema, kernel, processador, núcleos, memória e tempo ligado do computador, para colar num chamado ou numa planilha.",
       quando="Documentar um servidor ou uma máquina nova; abrir um chamado com as informações do equipamento.",
       codigo=r"""
#!/usr/bin/env bash
# Inventário rápido deste computador Linux. Só lê.
# O $(...) roda o comando de dentro e põe a saída no texto
echo "Nome:        $(hostname)"
# O nome da distribuição vem de uma linha do /etc/os-release (o arquivo é lido, não executado)
echo "Sistema:     $(grep '^PRETTY_NAME=' /etc/os-release | cut -d= -f2 | tr -d '"')"
echo "Kernel:      $(uname -r)"
echo "Processador: $(grep -m 1 'model name' /proc/cpuinfo | cut -d: -f2 | sed 's/^ *//')"
echo "Núcleos:     $(nproc)"
echo "Memória:     $(free -h | awk '/^Mem:/ { print $2 }')"
echo "Ligado há:   $(uptime -p)"
""",
       funciona=("O hostname devolve o nome da máquina, o uname -r a versão do kernel e o nproc o número de núcleos.",
                 "O arquivo /etc/os-release tem o nome da distribuição; o script lê só a linha PRETTY_NAME com grep e cut, sem executar o arquivo.",
                 "O /proc/cpuinfo é um arquivo virtual do kernel; o script pega a primeira linha 'model name'.",
                 "O free -h mostra a memória e o awk escolhe a segunda coluna da linha Mem:, que é o total.",
                 "O uptime -p escreve em palavras há quanto tempo o sistema está ligado, e o $(...) coloca a saída de cada comando dentro do texto."),
       testar=("Rode e compare com o que as configurações do sistema mostram sobre o seu computador (ou com o comando lscpu).",
               "O script só lê: pode rodar sem medo no laboratório."),
       cuidados=("Em processadores ARM a linha 'model name' pode não existir, e o campo sai vazio.",
                 "O uptime -p não existe em sistemas muito antigos.",
                 "O nome da máquina e outros dados identificam o equipamento: cuidado ao colar em fórum ou chat público."),
       pergunta="Pediram um resumo da máquina para um chamado. Quais informações você levanta no Linux e como?",
       explicacao="Pego o nome, a distribuição, a versão do kernel, o processador, a memória e o tempo ligado com comandos simples, como hostname, uname, nproc, free e uptime. "
                  "Junto tudo num script que só lê e colo o resultado no chamado, sem expor dados que não são necessários."),

    _s("sh_ping_lista", "Testar com ping uma lista de equipamentos", BASH, 2, "Rede", MODO_LEITURA,
       serve="Lê uma lista de nomes de equipamentos (um por linha) e testa com ping se cada um responde.",
       quando="Depois de uma queda de rede ou de energia, para ver quais equipamentos voltaram.",
       codigo=r"""
#!/usr/bin/env bash
# Testa com ping cada equipamento de uma lista (um nome por linha). Só lê a lista.
# Use só equipamentos seus ou da sua empresa, com autorização.
LISTA="${1:-./equipamentos.txt}"

if [ ! -r "$LISTA" ]; then
    echo "Crie o arquivo $LISTA com um nome por linha."
    exit 1
fi

while read -r nome; do
    case "$nome" in ""|"#"*) continue ;; esac     # pula linhas vazias e comentários
    if ping -c 1 -W 2 "$nome" > /dev/null 2>&1; then
        echo "$nome: RESPONDE"
    else
        echo "$nome: SEM RESPOSTA"
    fi
done < "$LISTA"
""",
       funciona=("O arquivo da lista vem do primeiro argumento; o script confere se ele existe e pode ser lido.",
                 "O laço while read lê um nome por linha, e o case pula as linhas vazias e as que começam com # (comentários).",
                 "O ping -c 1 manda um pacote só, e o -W 2 espera no máximo 2 segundos pela resposta.",
                 "A saída do ping vai para /dev/null (some da tela): o que importa é o código de saída, que o if usa. Zero quer dizer que respondeu; outro valor, que falhou."),
       testar=("Monte uma lista de teste com localhost e com um nome que não existe, como equipamento-que-nao-existe: o primeiro deve responder e o segundo não.",
               "Só depois use a lista de um laboratório seu, com equipamentos que você administra."),
       cuidados=("SEM RESPOSTA não prova que o equipamento está desligado: ele pode bloquear o ping, ou o nome pode não ser resolvido pelo DNS.",
                 "A opção -W é da versão Linux do ping; em outros sistemas ela tem outro significado.",
                 "Use só equipamentos seus ou da sua empresa, com autorização. Nunca monte listas com faixas de endereços de redes que não são suas."),
       pergunta="Faltou energia e você precisa saber quais equipamentos voltaram. Como faz isso no Linux?",
       explicacao="Mantenho uma lista dos equipamentos e um script que dá um ping em cada um e mostra quem responde. Em segundos tenho o panorama. Sei que o firewall pode bloquear o ping, "
                  "então 'sem resposta' é uma pista, e confirmo de outra forma."),
)

_PYTHON = (
    _s("py_renomear_lote", "Renomear vários arquivos de uma pasta (com ensaio)", PYTHON, 2, "Arquivos e disco", MODO_ENSAIO,
       serve="Troca um trecho do nome de todos os arquivos de uma pasta por outro texto. Por padrão só mostra o que faria; renomeia quando você muda APLICAR para True.",
       quando="Padronizar nomes de arquivos exportados ou digitalizados, que chegam com nomes bagunçados.",
       codigo=r"""
# Renomeia arquivos de uma pasta trocando um trecho do nome por outro.
# Por padrão é ENSAIO: só mostra o que faria. Mude APLICAR para True, de propósito, para renomear.
from pathlib import Path

PASTA = Path("lab_arquivos")     # use uma pasta de teste com CÓPIAS dos arquivos
TROCAR = "rascunho"              # trecho do nome que será trocado
POR = "versao_final"             # texto novo
APLICAR = False

if not PASTA.is_dir():
    raise SystemExit(f"Pasta não encontrada: {PASTA}")

for arquivo in sorted(PASTA.iterdir()):
    if not arquivo.is_file() or TROCAR not in arquivo.name:
        continue
    novo = arquivo.with_name(arquivo.name.replace(TROCAR, POR))
    if novo.exists():
        print(f"PULADO (o nome novo já existe): {novo.name}")
        continue
    if APLICAR:
        arquivo.rename(novo)
        print(f"renomeado: {arquivo.name} -> {novo.name}")
    else:
        print(f"ENSAIO: {arquivo.name} -> {novo.name}")
""",
       funciona=("O iterdir lista o que há na pasta; o script pula tudo o que não é arquivo ou que não tem o trecho procurado no nome.",
                 "O with_name monta o novo caminho na mesma pasta com o nome trocado (o replace troca o trecho dentro do nome).",
                 "Antes de renomear ele confere se o nome novo já existe e, se existir, pula o arquivo: nada é sobrescrito.",
                 "A constante APLICAR começa False. O if APLICAR só chama o rename quando você muda a constante, de propósito; com False o script apenas escreve ENSAIO na tela."),
       testar=("Crie lab_arquivos com cópias de arquivos de teste cujos nomes tenham o trecho (por exemplo, relatorio_rascunho.txt).",
               "Rode em ensaio, confira a lista e só depois mude APLICAR para True.",
               "Rode de novo: nada deve ser renomeado, porque o trecho antigo já não existe nos nomes."),
       cuidados=("Renomear não tem 'desfazer' automático: faça o ensaio e guarde a lista que ele mostrou.",
                 "O trecho a trocar vale para qualquer parte do nome, inclusive a extensão: escolha com cuidado.",
                 "Se outros sistemas usam esses arquivos (links, planilhas, programas), mudar o nome quebra as referências."),
       pergunta="Chegaram 300 arquivos com nomes fora do padrão. Como você renomeia sem estragar nada?",
       explicacao="Escrevo um script em Python que mostra primeiro o que seria renomeado e só renomeia se eu mudar uma constante de propósito. Ele também pula nomes que já existem, para não sobrescrever nada. "
                  "Testo numa cópia da pasta antes de usar na de verdade."),

    _s("py_juntar_csv", "Juntar vários CSVs num só (com ensaio)", PYTHON, 2, "Inventário", MODO_ENSAIO,
       serve="Lê todos os arquivos .csv de uma pasta (com as mesmas colunas) e junta as linhas num arquivo novo. Por padrão só mostra quantas linhas juntaria.",
       quando="Reunir os inventários de vários computadores (um CSV por máquina) numa tabela só, ou juntar relatórios mensais.",
       codigo=r"""
# Junta vários CSVs (com as mesmas colunas) num só. Por padrão é ENSAIO: só conta as linhas.
# Mude APLICAR para True, de propósito, para gravar o arquivo de saída.
import csv
from pathlib import Path

PASTA = Path("lab_csv")          # pasta com os CSVs de entrada
SAIDA = Path("juntado.csv")      # arquivo novo (se já existir, o script recusa e não sobrescreve)
APLICAR = False

linhas, cabecalho = [], None
for arquivo in sorted(PASTA.glob("*.csv")):
    if arquivo.name == SAIDA.name:
        continue
    with open(arquivo, newline="", encoding="utf-8-sig") as f:
        leitor = csv.reader(f)
        topo = next(leitor, None)
        if topo is None:
            continue
        if cabecalho is None:
            cabecalho = topo
        elif topo != cabecalho:
            print(f"PULADO (colunas diferentes): {arquivo.name}")
            continue
        linhas.extend(leitor)
        print(f"lido: {arquivo.name}")

print(f"Total de linhas de dados: {len(linhas)}")
if APLICAR and cabecalho:
    with open(SAIDA, "x", newline="", encoding="utf-8-sig") as f:    # "x" recusa se o arquivo já existe
        escritor = csv.writer(f)
        escritor.writerow(cabecalho)
        escritor.writerows(linhas)
    print(f"Gravado: {SAIDA}")
else:
    print("ENSAIO: nada foi gravado.")
""",
       funciona=("O glob('*.csv') acha os arquivos da pasta, e o módulo csv lê cada um do jeito certo, inclusive vírgulas dentro de aspas.",
                 "A primeira linha de cada arquivo é o cabeçalho: o do primeiro arquivo vale para todos, e quem tiver colunas diferentes é pulado com um aviso.",
                 "No fim o script mostra o total de linhas de dados que juntou.",
                 "Só com APLICAR em True ele grava; a abertura com o modo 'x' recusa gravar se o arquivo de saída já existir, então nada é sobrescrito.",
                 "O encoding utf-8-sig lê arquivos do Excel com BOM e grava de um jeito que o Excel abre com os acentos certos."),
       testar=("Crie dois ou três CSVs pequenos de teste com as mesmas colunas, e um com colunas diferentes. Rode em ensaio: o diferente é pulado.",
               "Mude APLICAR para True e confira o arquivo de saída; rode de novo e veja o erro de arquivo já existente (esse é o comportamento certo)."),
       cuidados=("O script espera vírgula como separador; o Excel em português costuma gravar com ponto e vírgula. Se for o seu caso, passe delimiter=';' ao csv.reader e ao csv.writer.",
                 "Se os CSVs têm dados identificáveis (nomes de máquinas, números de série), o arquivo juntado também terá: guarde num lugar controlado.",
                 "As linhas ficam todas na memória: para arquivos muito grandes, grave linha a linha."),
       pergunta="Você tem 40 arquivos CSV de inventário, um por computador. Como junta tudo?",
       explicacao="Uso o módulo csv do Python para ler cada arquivo, confiro se o cabeçalho é igual e junto as linhas. O script mostra o total antes e só grava o arquivo final se eu pedir, "
                  "e nunca sobrescreve um arquivo existente. Depois abro numa planilha para analisar."),

    _s("py_contar_log", "Contar os níveis (INFO, ERROR...) de um log", PYTHON, 1, "Logs e eventos", MODO_LEITURA,
       serve="Conta quantas linhas de cada nível (INFO, WARNING, ERROR...) existem num arquivo de log de texto.",
       quando="Ter uma ideia rápida da saúde de um log grande: tem muito ERROR? De repente apareceram muitos WARNING?",
       codigo=r"""
# Conta quantas linhas de cada nível (INFO, WARNING, ERROR...) existem num arquivo de log. Só lê.
import re
import sys
from collections import Counter

arquivo = sys.argv[1] if len(sys.argv) > 1 else "exemplo.log"
niveis = re.compile(r"\b(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL)\b")   # uma palavra de nível, inteira

contagem = Counter()
try:    # lê linha a linha: um log enorme não enche a memória
    with open(arquivo, encoding="utf-8", errors="replace") as f:
        for linha in f:
            achado = niveis.search(linha)
            if achado:
                contagem[achado.group(1)] += 1
except OSError as erro:
    sys.exit(f"Não consegui abrir {arquivo}: {erro}")

for nivel, quantidade in contagem.most_common():
    print(f"{nivel:10} {quantidade}")
print(f"Total de linhas com nível: {sum(contagem.values())}")
""",
       funciona=("O nome do arquivo vem da linha de comando (sys.argv); sem argumento, o script usa exemplo.log.",
                 "O re.compile prepara uma expressão regular que procura uma das palavras de nível como palavra inteira.",
                 "O Counter conta as ocorrências e o most_common as devolve da maior para a menor.",
                 "O errors='replace' evita que um caractere estranho no log pare o script.",
                 "O arquivo é aberto só para leitura e lido linha a linha, sem carregar tudo na memória: o script não altera o log."),
       testar=("Crie um log de teste com algumas linhas de cada nível e rode: as contagens têm que bater com a contagem manual.",
               "Rode com um arquivo que não existe e veja a mensagem de erro."),
       cuidados=("Só conta linhas que têm uma dessas palavras de nível: logs em outro formato (ou em outro idioma) não entram.",
                 "Uma linha com duas palavras de nível é contada só pela primeira que aparece.",
                 "Em logs enormes a leitura demora, mas não enche a memória."),
       pergunta="Como você faz um resumo rápido de um arquivo de log com milhares de linhas?",
       explicacao="Escrevo um script curto que lê o log linha a linha e conta quantas têm cada nível, com o Counter. Em segundos vejo se há muitos erros e depois filtro as linhas de ERROR para investigar. "
                  "O script só lê, não altera o log."),

    _s("py_espaco_disco", "Espaço livre de discos e pastas em Python", PYTHON, 1, "Arquivos e disco", MODO_LEITURA,
       serve="Mostra o total, o usado e o livre de cada caminho que você passar (ou da pasta atual), com aviso quando o espaço livre está baixo.",
       quando="Checar disco num computador onde você só tem o Python, ou dentro de um script maior que precisa saber se há espaço antes de continuar.",
       codigo=r"""
# Mostra o espaço total, usado e livre do disco de cada caminho informado. Só lê.
import shutil
import sys

LIMITE = 15                      # avisa quando o espaço livre é menor que 15%
GB = 1024 ** 3                   # um gigabyte, em bytes
caminhos = sys.argv[1:] or ["."]

for caminho in caminhos:
    try:
        uso = shutil.disk_usage(caminho)
    except OSError as erro:
        print(f"{caminho}: não consegui ler ({erro})")
        continue
    if uso.total == 0:
        print(f"{caminho}: o disco informa tamanho zero")
        continue
    livre_pct = uso.free / uso.total * 100
    aviso = "   <-- ATENCAO" if livre_pct < LIMITE else ""
    print(f"{caminho}: total {uso.total / GB:.1f} GB, usado {uso.used / GB:.1f} GB, "
          f"livre {uso.free / GB:.1f} GB ({livre_pct:.0f}%){aviso}")
""",
       funciona=("O shutil.disk_usage devolve total, usado e livre, em bytes, do disco onde está o caminho.",
                 "1024 ** 3 é um gigabyte (1024 elevado a 3); a divisão converte bytes para GB.",
                 "O percentual livre é livre dividido por total, vezes 100; abaixo do limite aparece o aviso.",
                 "O try/except OSError evita que um caminho que não existe derrube o script.",
                 "Funciona igual no Windows, no Linux e no macOS; sem argumentos, examina a pasta atual."),
       testar=("Rode sem argumentos e depois passando um caminho que existe (por exemplo, a raiz do seu disco); compare com o espaço mostrado pelo sistema.",
               "Rode com um caminho que não existe e veja a mensagem em vez de um erro feio.",
               "Mude LIMITE para 100 e veja o aviso aparecer."),
       cuidados=("Mostra o disco inteiro onde o caminho está, e não o tamanho da pasta.",
                 "Cotas por usuário não aparecem aqui: o espaço que você pode usar pode ser menor que o do disco.",
                 "Só lê: não apaga nem move nada."),
       pergunta="Como você verifica o espaço em disco com Python, e por que isso pode ser útil?",
       explicacao="Uso o shutil.disk_usage, que devolve total, usado e livre. Isso é útil dentro de scripts, por exemplo para checar o espaço antes de um backup. "
                  "Converto para GB para ficar legível e aviso quando o espaço livre fica abaixo de um limite."),

    _s("py_duplicados", "Achar possíveis arquivos duplicados", PYTHON, 2, "Arquivos e disco", MODO_LEITURA,
       serve="Procura, numa pasta e nas subpastas, arquivos com o mesmo nome e o mesmo tamanho e mostra onde estão. Só lista: não apaga nada.",
       quando="Limpeza de uma pasta de documentos ou de um compartilhamento que cresceu com cópias repetidas.",
       codigo=r"""
# Procura possíveis duplicados: arquivos com o mesmo nome e o mesmo tamanho. Só lê: não apaga nada.
import sys
from collections import defaultdict
from pathlib import Path

pasta = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
grupos = defaultdict(list)

for arquivo in pasta.rglob("*"):
    try:
        if arquivo.is_file():
            grupos[(arquivo.name, arquivo.stat().st_size)].append(arquivo)
    except OSError:
        continue    # o arquivo sumiu ou está sem permissão: pula

achou = False
for (nome, tamanho), lista in sorted(grupos.items()):
    if len(lista) > 1:
        achou = True
        print(f"{nome} ({tamanho} bytes) aparece {len(lista)} vezes:")
        for caminho in lista:
            print(f"    {caminho}")

print("Confira com cuidado antes de decidir qualquer coisa." if achou else "Nenhum possível duplicado.")
""",
       funciona=("O rglob('*') percorre a pasta e todas as subpastas.",
                 "Cada arquivo vira uma entrada num dicionário cuja chave é o par (nome, tamanho); o defaultdict(list) cria a lista na primeira vez que a chave aparece.",
                 "Os grupos com mais de um arquivo são os possíveis duplicados, e o script mostra o caminho de cada um.",
                 "O try/except OSError pula arquivos que sumiram ou que não podem ser lidos."),
       testar=("Crie uma pasta de teste com duas cópias de um mesmo arquivo em subpastas diferentes, e outro arquivo com o mesmo nome mas conteúdo e tamanho diferentes.",
               "Rode: só o par de cópias deve aparecer."),
       cuidados=("Mesmo nome e mesmo tamanho NÃO provam que o conteúdo é igual: é só uma pista. Para ter certeza, compare um resumo do conteúdo (hash) antes de decidir.",
                 "Arquivos iguais com nomes diferentes não aparecem.",
                 "O script só lista: quem decide o que apagar é o dono dos arquivos, e com backup."),
       pergunta="Como você encontra arquivos repetidos que ocupam espaço numa pasta compartilhada?",
       explicacao="Percorro a pasta e agrupo os arquivos por nome e tamanho; os grupos com mais de um são suspeitos. Como isso é só uma pista, confirmaria comparando o hash do conteúdo e só depois falaria "
                  "com o dono dos arquivos. Nunca apago por conta própria."),

    _s("py_json_config", "Conferir um arquivo de configuração JSON", PYTHON, 1, "Backup e rotina", MODO_LEITURA,
       serve="Abre um arquivo JSON, avisa em que linha está o erro se ele estiver malformado e confere se as chaves esperadas existem e têm o tipo certo.",
       quando="Antes de subir uma aplicação ou de aplicar uma configuração: uma vírgula esquecida já derrubou muito sistema.",
       codigo=r"""
# Confere se um arquivo de configuração JSON abre e se tem as chaves esperadas, com o tipo certo. Só lê.
import json
import sys

arquivo = sys.argv[1] if len(sys.argv) > 1 else "config_exemplo.json"
ESPERADO = {"servidor": str, "porta": int, "ativo": bool}    # chave: tipo esperado

try:
    with open(arquivo, encoding="utf-8") as f:
        dados = json.load(f)
except FileNotFoundError:
    sys.exit(f"Arquivo não encontrado: {arquivo}")
except json.JSONDecodeError as erro:
    sys.exit(f"JSON inválido na linha {erro.lineno}, coluna {erro.colno}: {erro.msg}")

if not isinstance(dados, dict):
    sys.exit("O JSON precisa ser um objeto (chaves e valores).")

problemas = []
for chave, tipo in ESPERADO.items():
    if chave not in dados:
        problemas.append(f"falta a chave '{chave}'")
    elif type(dados[chave]) is not tipo:
        problemas.append(f"'{chave}' deveria ser {tipo.__name__}")

print("Tudo certo." if not problemas else "Problemas:\n- " + "\n- ".join(problemas))
""",
       funciona=("O json.load lê o arquivo; se o JSON estiver malformado, o erro JSONDecodeError traz a linha, a coluna e a mensagem.",
                 "O dicionário ESPERADO diz quais chaves devem existir e de que tipo cada uma deve ser.",
                 "O script confere se o JSON é um objeto (chaves e valores) e se cada chave esperada existe.",
                 "O type(valor) is not tipo é, de propósito, mais rígido que isinstance: em Python um True também é um número inteiro, e assim ele não passa por int.",
                 "O arquivo só é lido: o script nunca grava de volta."),
       testar=("Crie um config_exemplo.json correto (com servidor, porta e ativo) e rode: Tudo certo.",
               "Estrague o arquivo de propósito, tirando uma vírgula, e veja a linha e a coluna do erro.",
               "Troque o tipo de um valor (a porta como texto) e veja o aviso."),
       cuidados=("Só confere a forma (chaves e tipos): não sabe se o servidor ou a porta fazem sentido.",
                 "Arquivos de configuração costumam ter senhas e chaves: não cole o conteúdo em chat nem em repositório público.",
                 "JSON não aceita comentários nem vírgula sobrando no final: são erros comuns de quem edita à mão."),
       pergunta="Uma aplicação não sobe depois de editarem o arquivo de configuração JSON. Como você investiga?",
       explicacao="Primeiro valido o JSON com um script que usa json.load e mostra a linha e a coluna do erro, porque o problema costuma ser uma vírgula ou aspas. "
                  "Depois confiro se as chaves esperadas existem e têm o tipo certo. Não colo o arquivo em lugar público, porque pode ter senha."),

    _s("py_testar_portas", "Testar portas TCP de um equipamento seu", PYTHON, 2, "Rede", MODO_LEITURA,
       serve="Tenta abrir a conexão com uma lista curta de portas de UM equipamento seu, fecha em seguida e diz se cada porta respondeu.",
       quando="Confirmar que um serviço que você instalou está acessível (SSH, web, área de trabalho remota) ou que o firewall está bloqueando o que deveria.",
       codigo=r"""
# Testa se algumas portas TCP respondem num equipamento SEU (ou da sua empresa, com autorização).
# Só tenta abrir a conexão e fecha em seguida: não envia dados. Não serve para testar redes de terceiros.
import socket

EQUIPAMENTO = "localhost"        # o próprio computador; troque por um equipamento seu
PORTAS = [22, 80, 443, 3389]     # lista curta, escrita à mão (no máximo 20 portas)
TEMPO = 2                        # segundos de espera por porta

if len(PORTAS) > 20:
    raise SystemExit("Teste no máximo 20 portas por vez.")

for porta in PORTAS:
    try:
        with socket.create_connection((EQUIPAMENTO, porta), timeout=TEMPO):
            print(f"{EQUIPAMENTO}:{porta}  ABERTA")
    except OSError:
        print(f"{EQUIPAMENTO}:{porta}  fechada ou bloqueada")
""",
       funciona=("O socket.create_connection tenta abrir uma conexão TCP com o equipamento e a porta; se a conexão abre, a porta está aceitando.",
                 "O with fecha a conexão logo depois: o script não envia nem recebe nenhum dado.",
                 "O timeout=2 evita esperar muito por uma porta que não responde.",
                 "A lista de portas é escrita à mão, com no máximo 20: o script não gera faixas de portas nem de endereços, de propósito.",
                 "Uma porta que não abre devolve um erro (OSError), que o script transforma em texto."),
       testar=("Rode com localhost, o próprio computador: as portas de serviços que estão rodando respondem.",
               "Instale um serviço de teste num computador do seu laboratório, troque EQUIPAMENTO pelo nome dele e veja a porta mudar de fechada para aberta."),
       cuidados=("Use só em equipamentos seus ou da sua empresa, com autorização: testar portas de equipamentos de outras pessoas pode ser tratado como tentativa de invasão.",
                 "'Fechada ou bloqueada' não diz qual das duas: pode ser o serviço parado ou o firewall barrando.",
                 "Este script não é um scanner: não varre faixas de portas nem de endereços, e ninguém deve alterá-lo para isso."),
       pergunta="Você instalou um serviço e o usuário não consegue acessar. Como testa se a porta está acessível?",
       explicacao="Testo a conexão TCP com a porta do serviço, a partir do computador do usuário ou de outro da mesma rede. Se abre, o serviço e o firewall estão liberando; se não abre, comparo com o que está escutando "
                  "no servidor e com as regras do firewall. Faço isso só nos equipamentos que administro."),

    _s("py_conferir_path", "Conferir a variável PATH", PYTHON, 1, "Inventário", MODO_LEITURA,
       serve="Lista as pastas da variável de ambiente PATH e marca as que não existem ou que estão repetidas.",
       quando="Comando 'não reconhecido' ou programa errado sendo chamado por causa de pastas velhas no PATH.",
       codigo=r"""
# Confere a variável de ambiente PATH: pastas que não existem e pastas repetidas. Só lê.
import os

pastas = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
vistas = set()

for posicao, pasta in enumerate(pastas, start=1):
    problemas = []
    if not os.path.isdir(pasta):
        problemas.append("a pasta não existe")
    chave = os.path.normcase(os.path.normpath(pasta))    # no Windows, maiúscula e minúscula são iguais
    if chave in vistas:
        problemas.append("repetida")
    vistas.add(chave)
    marca = "   <-- " + ", ".join(problemas) if problemas else ""
    print(f"{posicao:2}. {pasta}{marca}")
""",
       funciona=("O os.environ lê as variáveis de ambiente, e o os.pathsep é o separador do sistema (ponto e vírgula no Windows e dois-pontos no Linux).",
                 "O os.path.isdir confere se cada pasta existe.",
                 "O normpath e o normcase deixam os caminhos comparáveis (o Windows ignora maiúsculas e minúsculas), e o conjunto 'vistas' acusa as repetidas.",
                 "O script só lê e mostra: não altera o PATH."),
       testar=("Rode e compare com a lista do PATH nas configurações do sistema.",
               "No laboratório, acrescente ao PATH da janela atual (só dela) uma pasta que não existe e rode de novo: ela deve ser marcada."),
       cuidados=("O PATH que o script vê é o do programa que o iniciou: pode ser diferente do PATH do sistema e do usuário nas configurações.",
                 "Mexer no PATH do sistema pode quebrar programas: este script só olha. Antes de alterar, anote o valor atual.",
                 "A ordem importa: o sistema usa o primeiro programa que encontrar com aquele nome."),
       pergunta="Um programa abre a versão errada de uma ferramenta. Como você investiga o PATH?",
       explicacao="Olho a ordem das pastas do PATH, porque o sistema usa o primeiro programa que encontra. Um script simples lista as pastas e marca as inexistentes e as repetidas. "
                  "Antes de alterar o PATH, anoto o valor atual para poder voltar."),

    _s("py_backup_zip", "Backup de uma pasta em .zip (com ensaio)", PYTHON, 2, "Backup e rotina", MODO_ENSAIO,
       serve="Compacta os arquivos de uma pasta num .zip com a data e a hora no nome. Por padrão só lista o que entraria; cria o arquivo quando você muda APLICAR para True.",
       quando="Cópia simples e portátil de uma pasta de trabalho ou de configurações, antes de uma mudança.",
       codigo=r"""
# Compacta uma pasta num .zip com a data no nome. Por padrão é ENSAIO: só mostra o que entraria.
# Mude APLICAR para True, de propósito, para criar o .zip.
import zipfile
from datetime import datetime
from pathlib import Path

ORIGEM = Path("dados_lab")       # pasta a copiar (use uma pasta de teste)
DESTINO = Path("backup_lab")     # pasta onde o .zip será guardado
APLICAR = False

if not ORIGEM.is_dir():
    raise SystemExit(f"Origem não encontrada: {ORIGEM}")

arquivos = [p for p in sorted(ORIGEM.rglob("*")) if p.is_file()]
nome_zip = DESTINO / f"backup_{datetime.now():%Y-%m-%d_%H%M%S}.zip"
print(f"{len(arquivos)} arquivo(s) entrariam em {nome_zip}")

if APLICAR:
    DESTINO.mkdir(exist_ok=True)
    with zipfile.ZipFile(nome_zip, "x", zipfile.ZIP_DEFLATED) as zf:    # "x" recusa se já existir
        for p in arquivos:
            zf.write(p, p.relative_to(ORIGEM))
    print(f"Backup criado: {nome_zip}")
else:
    print("ENSAIO: nada foi gravado.")
""",
       funciona=("O rglob('*') lista tudo dentro da pasta; só os arquivos entram na contagem e no .zip.",
                 "O datetime.now() com o formato %Y-%m-%d_%H%M%S dá a data e a hora para o nome, e assim nenhum backup substitui outro.",
                 "No ensaio o script só mostra quantos arquivos entrariam e o nome do .zip.",
                 "Com APLICAR em True, o mkdir cria a pasta de destino e o ZipFile cria o .zip compactado; o modo 'x' recusa gravar se o arquivo já existir.",
                 "O relative_to guarda os caminhos dentro do .zip a partir da pasta de origem, sem o caminho completo do seu computador."),
       testar=("Crie dados_lab com alguns arquivos e subpastas e rode em ensaio: a contagem deve bater e a pasta de destino não deve ser criada.",
               "Mude APLICAR para True, rode, abra o .zip com o programa de compactação e extraia numa pasta de teste para comparar com a original."),
       cuidados=("O .zip não é criptografado: se a pasta tem dados sensíveis, proteja o arquivo.",
                 "Arquivos abertos por outros programas podem dar erro ou entrar incompletos.",
                 "Guarde uma cópia fora do computador: backup no mesmo disco não protege de falha do disco. E teste a restauração."),
       pergunta="Como você automatiza um backup simples de uma pasta com Python?",
       explicacao="Uso o módulo zipfile para compactar a pasta num arquivo com a data no nome. O script começa em ensaio e só cria o .zip quando eu mudo uma constante de propósito. "
                  "Depois extraio numa pasta de teste para garantir que o backup funciona."),

    _s("py_quarentena_antigos", "Mover arquivos antigos para uma quarentena (sem apagar)", PYTHON, 2, "Limpeza em modo seguro", MODO_ENSAIO,
       serve="Procura arquivos sem alteração há mais de N dias e os move para uma pasta de quarentena ao lado, em vez de apagar. Por padrão só mostra o que moveria.",
       quando="Limpar uma pasta que enche sozinha sem o risco de perder algo: se alguém reclamar, o arquivo está na quarentena.",
       codigo=r"""
# Move arquivos antigos para uma pasta de quarentena (não apaga nada).
# Por padrão é ENSAIO: só mostra o que seria movido. Mude APLICAR para True, de propósito, para mover.
import shutil
import time
from pathlib import Path

PASTA = Path("lab_temporarios")                    # use uma pasta de teste
QUARENTENA = Path("lab_temporarios_quarentena")    # pasta ao lado, fora da examinada
DIAS = 30                                          # só arquivos sem alteração há mais de N dias
APLICAR = False

if not PASTA.is_dir():
    raise SystemExit(f"Pasta não encontrada: {PASTA}")

limite = time.time() - DIAS * 24 * 3600
for arquivo in sorted(PASTA.rglob("*")):
    if not arquivo.is_file() or arquivo.stat().st_mtime >= limite:
        continue
    destino = QUARENTENA / arquivo.relative_to(PASTA)
    if destino.exists():
        print(f"PULADO (já existe na quarentena): {arquivo}")
        continue
    if APLICAR:
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(arquivo), str(destino))
        print(f"movido: {arquivo} -> {destino}")
    else:
        print(f"ENSAIO, seria movido: {arquivo} -> {destino}")
""",
       funciona=("O time.time() menos DIAS em segundos dá o limite; o st_mtime é a data da última alteração do arquivo.",
                 "Só arquivos mais antigos que o limite são considerados; pastas ficam onde estão.",
                 "O destino repete a estrutura de subpastas dentro da quarentena (relative_to), e se já existir um arquivo no destino o script pula.",
                 "Só com APLICAR em True: o mkdir cria as subpastas na quarentena e o shutil.move move o arquivo. Nada é apagado.",
                 "A quarentena é uma pasta irmã, fora da pasta examinada, para o script não olhar para ela de novo."),
       testar=("Crie lab_temporarios com arquivos de teste e dê data antiga a alguns (touch -d no Linux, ou o LastWriteTime no PowerShell).",
               "Rode em ensaio, confira a lista, mude APLICAR para True e veja os arquivos na quarentena.",
               "Devolva um arquivo à pasta original para provar que dá para desfazer."),
       cuidados=("A quarentena também ocupa espaço: depois de um prazo combinado, e com aprovação, alguém precisa decidir o que apagar de vez. Isso não está neste script.",
                 "Mover arquivos que estão em uso, ou que outros programas procuram naquele caminho, pode quebrar algo.",
                 "Se a quarentena fica em outro disco, mover vira copiar e apagar, e demora mais."),
       pergunta="Como você faz limpeza de arquivos antigos reduzindo o risco de apagar algo importante?",
       explicacao="Em vez de apagar, movo os arquivos antigos para uma pasta de quarentena e só depois de um tempo, com aprovação, apago de vez. O script começa em ensaio e mostra o que moveria. "
                  "Assim, se alguém precisar de um arquivo, eu devolvo."),
)

SCRIPTS = _POWERSHELL + _BASH + _PYTHON
_POR_ID = {s.id: s for s in SCRIPTS}
# O título e o texto todo (título, categoria e 'para que serve'), já sem acento e em minúsculas
_INDICE = {s.id: (_norm(s.titulo), _norm(f"{s.titulo} {s.categoria} {s.serve}")) for s in SCRIPTS}
