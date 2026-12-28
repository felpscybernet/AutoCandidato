"""Escrever um bom chamado de suporte, para quem trabalha (ou quer trabalhar) com help desk: o app dá 10 situações inventadas (impressora, VPN, e-mail,
backup, acesso a pasta, link suspeito...) com os fatos "crus" que quem atende recebe; você escreve o chamado (título, descrição, o que já foi tentado,
impacto e urgência, próximo passo) e escolhe o tipo (Incidente ou Requisição) e a prioridade (P1 a P4). A conferência é local, sem IA e sem internet: ela
procura palavras e números no texto (é uma régua simples, não entende o sentido), dá ✔ ou ✘ com uma dica em cada item, avisa das palavras que enfraquecem
o chamado (“não funciona”, “urgente!!!”, “como sempre”, acusações ao usuário) e dá uma nota de 0 a 100 mostrando a conta. Depois mostra um chamado-modelo.
No banco do app (meta) fica só a melhor nota de cada situação: o que você escreve nunca é guardado."""
import re
from collections import namedtuple

from .utils import linha_unica, remover_acentos
import modules.candidaturas as cand_db

PREFIXO = "redacao_chamado:"  # No banco do app (meta) fica só um número por situação: a melhor nota
TIPOS = ("Incidente", "Requisição")
PRIORIDADES = ("P1", "P2", "P3", "P4")
IMPACTOS = ("Alto", "Médio", "Baixo")
URGENCIAS = ("Alta", "Média", "Baixa")
# Uma forma comum de organizar (cada empresa tem a sua tabela e os seus prazos): o cruzamento do impacto com a urgência
MATRIZ = {("Alto", "Alta"): "P1", ("Alto", "Média"): "P2", ("Alto", "Baixa"): "P3",
          ("Médio", "Alta"): "P2", ("Médio", "Média"): "P3", ("Médio", "Baixa"): "P4",
          ("Baixo", "Alta"): "P3", ("Baixo", "Média"): "P4", ("Baixo", "Baixa"): "P4"}
CAMPOS = ("titulo", "descricao", "tentado", "impacto", "proximo")
ROTULOS = {"titulo": "Título", "descricao": "Descrição do problema", "tentado": "O que já foi tentado", "impacto": "Impacto e urgência",
           "proximo": "Próximo passo"}
LIMITE_CAMPO = 2000  # shortcut: só as primeiras 2000 letras de cada campo são conferidas; subir se alguém colar registros grandes
TITULO_MIN, TITULO_MAX = 15, 90
MIN_PALAVRAS_DO_TOM = 20  # Abaixo disso a conferência do tom não dá pontos (só avisa o que achar)
PREENCHA = "[preencha]"
BOA = 80  # A partir daqui a situação conta como "boa" no resumo
# (chave, nome, pontos): os pontos somam 100 e são a conta da nota
ITENS = (("titulo", "Título", 20), ("descricao", "Descrição", 20), ("tentado", "O que já foi tentado", 15), ("impacto", "Impacto e urgência", 15),
         ("proximo", "Próximo passo", 10), ("tipo", "Tipo", 5), ("prioridade", "Prioridade", 10), ("tom", "Tom e palavras", 5))
_INFO = {chave: (nome, maximo) for chave, nome, maximo in ITENS}

Chamado = namedtuple("Chamado", "titulo descricao tentado impacto proximo")
Situacao = namedtuple("Situacao", "id titulo usuario viu tipo tipo_porque impacto impacto_porque urgencia urgencia_porque prioridade modelo")
Item = namedtuple("Item", "chave nome pontos maximo ok mensagem")
Conferido = namedtuple("Conferido", "situacao itens nota conta")


class ErroChamado(ValueError):
    """Chamado que não dá para conferir (nada escrito); a mensagem já vem em português simples."""


def _situacao(id, titulo, usuario, viu, tipo, tipo_porque, impacto, impacto_porque, urgencia, urgencia_porque, modelo):
    return Situacao(id, titulo, usuario, tuple(viu), tipo, tipo_porque, impacto, impacto_porque, urgencia, urgencia_porque, MATRIZ[(impacto, urgencia)], Chamado(*modelo))


# Os nomes, as máquinas e os números das situações são todos inventados. Cada situação: o que a pessoa disse, o que a equipe técnica viu e já fez,
# o gabarito (tipo, impacto, urgência) com o porquê e um chamado-modelo que a própria conferência aprova.
SITUACOES = (
    _situacao(
        "impressora", "🖨 Impressora do Financeiro parou",
        "Marta, do Financeiro, ligou nervosa: “A impressora não funciona! Desde as 8h não sai nada e eu preciso soltar os boletos até as 14h, senão "
        "perdemos o prazo do banco. Isso acontece sempre!” Ela ainda comentou que o ar-condicionado da sala está barulhento.",
        ("A impressora IMP-FIN-01 fica no corredor do Financeiro. Está ligada, o painel mostra “Pronta” e a página de teste do painel sai normalmente.",
         "O painel mostra o IP 192.168.5.88. O computador NOTE-FIN-03 envia para o IP 192.168.5.50 e a fila fica parada em “Offline”.",
         "Você deu ping nos dois IPs: o 192.168.5.88 responde e o 192.168.5.50 não.",
         "Ontem à noite houve uma queda de energia curta no prédio.",
         "Você reiniciou a impressora e limpou a fila do NOTE-FIN-03: nada mudou.",
         "São 6 pessoas no Financeiro. A impressora da Recepção, no andar de baixo, funciona."),
        "Incidente", "A impressora funcionava e parou: é um Incidente (algo que quebrou), e não um pedido de algo novo.",
        "Médio", "um setor inteiro, com 6 pessoas, sem imprimir, mas existe uma impressora no andar de baixo",
        "Alta", "os boletos precisam sair até as 14h de hoje",
        ("Impressora IMP-FIN-01 do Financeiro não imprime desde as 8h (fila “Offline”)",
         "Desde as 8h de hoje, os 6 computadores do setor Financeiro não conseguem imprimir na IMP-FIN-01: a fila fica parada em “Offline”. A impressora "
         "está ligada e imprime a página de teste do painel. Ontem à noite houve uma queda de energia curta no prédio. Hipótese: a impressora recebeu o IP "
         "novo 192.168.5.88 e o NOTE-FIN-03 ainda envia para o antigo, 192.168.5.50, que não responde ao ping.",
         "Reiniciei a impressora e limpei a fila do NOTE-FIN-03: nada mudou. Imprimi a página de teste pelo painel: funcionou. Dei ping nos dois IPs: o "
         "192.168.5.88 responde e o 192.168.5.50 não.",
         "6 pessoas do Financeiro sem imprimir. Os boletos precisam sair até as 14h de hoje, senão perdemos o prazo do banco: urgência alta. A impressora "
         "da Recepção, no andar de baixo, serve de contorno.",
         "Vou trocar o IP da porta de impressão do NOTE-FIN-03 para 192.168.5.88 em 15 minutos e repetir nos outros 5 computadores do setor até as 10h. "
         "Depois peço ao time de Redes que reserve esse IP para a impressora, para não voltar a acontecer.")),
    _situacao(
        "vpn", "🔐 VPN cai a cada 10 minutos",
        "Carlos, do time comercial, trabalha de casa e escreveu: “A VPN está horrível, cai toda hora e eu tenho que ficar conectando de novo. Perco a "
        "ligação com o sistema e a chamada de vídeo com cliente. Desde terça é assim. Não sei se é a minha internet ou a da empresa.”",
        ("O notebook do Carlos (NOTE-VND-07) perde a conexão da VPN a cada 10 minutos, mais ou menos, desde terça-feira.",
         "O registro do concentrador VPN-GW01 mostra “session timeout” para o Carlos e para mais 4 pessoas do time comercial, todas em home office.",
         "Quem trabalha no escritório não usa a VPN e não tem queda.",
         "Na terça de manhã o concentrador teve o firmware atualizado, em manutenção programada.",
         "Você testou o NOTE-VND-07 na internet do celular (4G): a VPN caiu do mesmo jeito, em 10 minutos.",
         "Você reinstalou o programa da VPN e reiniciou o notebook: nada mudou."),
        "Incidente", "O acesso remoto funcionava e passou a cair: é um Incidente. Como o defeito se repete, depois do contorno vale abrir também um "
                     "Problema, para descobrir a causa.",
        "Médio", "5 pessoas com quedas a cada 10 minutos, mas que ainda conseguem trabalhar reconectando",
        "Média", "atrapalha as reuniões e o sistema, mas não há prazo para hoje",
        ("VPN cai a cada 10 minutos para 5 pessoas do comercial desde terça-feira",
         "Desde terça-feira de manhã, a VPN desconecta a cada 10 minutos, em média, para 5 pessoas do time comercial em home office (por exemplo, o Carlos, "
         "no NOTE-VND-07). O registro do concentrador VPN-GW01 mostra “session timeout” para esses usuários. Quem trabalha no escritório não usa a VPN e "
         "não foi afetado. Na terça de manhã o concentrador teve o firmware atualizado.",
         "Testei o NOTE-VND-07 na internet do celular (4G): a VPN caiu do mesmo jeito em 10 minutos, então não é o Wi-Fi do usuário. Reinstalei o programa "
         "da VPN e reiniciei o notebook: nada mudou.",
         "5 pessoas do comercial perdem a conexão com o sistema e com as chamadas de vídeo a cada 10 minutos, mas conseguem trabalhar reconectando. Não há "
         "prazo crítico hoje: urgência média, o ideal é resolver até amanhã.",
         "Vou comparar o tempo limite de sessão do VPN-GW01 com o da versão anterior do firmware ainda hoje e, se for essa a causa, pedir ao time de Redes "
         "que ajuste até amanhã. Depois do contorno, vamos abrir um Problema para registrar a causa.")),
    _situacao(
        "email", "📱 E-mail não chega no celular",
        "Beatriz, diretora do Comercial, mandou mensagem: “Meu e-mail parou no celular! Não chega nada desde ontem. No computador está normal. Viajo "
        "amanhã às 7h e preciso dele no celular.”",
        ("A Beatriz trocou a senha do Windows ontem às 10h, porque a senha dela venceu.",
         "No celular Android dela, o aplicativo de e-mail mostra “Senha incorreta. Entre novamente”.",
         "O webmail e o computador dela funcionam normalmente.",
         "No servidor, a conta dela está ativa e sem bloqueio.",
         "Você testou o webmail com a senha nova: funcionou."),
        "Incidente", "O e-mail no celular funcionava e parou: é um Incidente.",
        "Baixo", "1 pessoa, que ainda lê os e-mails pelo computador e pelo webmail",
        "Média", "ela viaja amanhã às 7h e precisa do celular até lá",
        ("E-mail da Beatriz (Comercial) não sincroniza no celular desde ontem às 10h",
         "A Beatriz, diretora do Comercial, não recebe e-mails no celular Android desde ontem às 10h, logo depois de trocar a senha do Windows. O aplicativo "
         "de e-mail mostra “Senha incorreta. Entre novamente”. O webmail e o computador dela funcionam normalmente e a conta não está bloqueada no servidor.",
         "Conferi no servidor que a conta está ativa e sem bloqueio e testei o webmail com a senha nova: funcionou. No celular, o aplicativo continua "
         "pedindo a senha antiga.",
         "1 pessoa afetada: ela consegue ler os e-mails pelo webmail e pelo computador. Urgência média: ela viaja amanhã às 7h e precisa do e-mail no "
         "celular até o fim do dia de hoje.",
         "Vou ligar para a Beatriz hoje até as 15h e guiá-la para entrar de novo na conta do celular com a senha nova. Se não resolver, passo o chamado "
         "para o N2 ainda hoje.")),
    _situacao(
        "lento", "🐢 PC lento depois da atualização",
        "Renata, da Recepção, avisou: “O computador ficou lentíssimo depois que atualizou ontem. Demora uns 2 minutos para abrir o sistema de agendamento "
        "e tem gente esperando na fila! Resolve rápido, URGENTE!!!”",
        ("O PC-REC-01 é um computador com Windows 11 e 8 GB de memória. O Windows atualizou ontem às 19h e reiniciou sozinho.",
         "No Gerenciador de Tarefas: disco em 100% de uso e memória em 92%.",
         "O PC-REC-02, igual e atualizado no mesmo dia, está normal.",
         "O PC-REC-01 tem 14 programas abrindo junto com o Windows; o PC-REC-02 tem 8.",
         "Você reiniciou o PC-REC-01 duas vezes e fechou os programas abertos: o disco continuou em 100%.",
         "A Renata é a única que usa o PC-REC-01. Há 8 pacientes na fila do cadastro agora."),
        "Incidente", "O computador estava bom e piorou depois de uma atualização: é um Incidente (queda de qualidade), e não um pedido.",
        "Baixo", "1 computador e 1 pessoa, que ainda consegue trabalhar, só mais devagar",
        "Alta", "há 8 pacientes esperando na fila agora",
        ("PC-REC-01 da Recepção muito lento desde a atualização do Windows de ontem",
         "Desde ontem às 19h, quando o Windows foi atualizado e reiniciou sozinho, o PC-REC-01 da Recepção leva cerca de 2 minutos para abrir o sistema de "
         "agendamento. No Gerenciador de Tarefas, o disco está em 100% de uso e a memória em 92%. O PC-REC-02, igual e atualizado no mesmo dia, está normal. "
         "Só a Renata usa o PC-REC-01.",
         "Reiniciei o PC-REC-01 duas vezes e fechei os programas abertos: o disco continuou em 100%. Comparei com o PC-REC-02: o PC-REC-01 tem 14 programas "
         "abrindo com o Windows, 6 a mais.",
         "1 pessoa (a recepcionista) trabalha mais devagar e há 8 pacientes esperando na fila do cadastro agora: urgência alta, o ideal é resolver ainda "
         "nesta manhã.",
         "Vou desativar os programas extras da inicialização do PC-REC-01 e acompanhar o disco por 30 minutos, hoje até as 11h. Se o disco continuar em "
         "100%, troco o PC-REC-01 pelo computador reserva ainda hoje.")),
    _situacao(
        "pasta", "📁 Pedido de acesso a uma pasta",
        "Juliana, analista nova de Compras, escreveu: “Oi! Preciso de acesso na pasta de contratos do servidor. O Paulo, meu gerente, disse que está tudo "
        "certo. Preciso até sexta para começar a revisar os contratos do ano.” Hoje é terça-feira.",
        ("A pasta Contratos fica no servidor SRV-ARQUIVOS e só o grupo GRP-CONTRATOS-LEITURA consegue ler.",
         "A conta da Juliana foi criada no mês passado e não está nesse grupo.",
         "Ao abrir a pasta, ela vê a mensagem “Você não tem permissão para acessar esta pasta”.",
         "O Paulo, gerente de Compras, deu o OK para ela por mensagem, mas o procedimento pede a aprovação dele dentro do chamado.",
         "Você conferiu que a conta da Juliana está ativa e que a pasta existe."),
        "Requisição", "Nada quebrou: é um pedido de acesso novo, comum e previsto (Requisição). Ele precisa da aprovação do gestor.",
        "Baixo", "1 pessoa, que consegue fazer outras tarefas enquanto espera",
        "Baixa", "o prazo é sexta-feira e hoje é terça",
        ("Pedido de acesso de leitura da Juliana (Compras) à pasta Contratos no SRV-ARQUIVOS",
         "A Juliana, analista nova do setor de Compras, precisa de acesso de leitura à pasta Contratos do servidor SRV-ARQUIVOS para revisar os contratos "
         "do ano. Hoje, ao abrir a pasta, aparece “Você não tem permissão para acessar esta pasta”. A pasta só é lida por quem está no grupo "
         "GRP-CONTRATOS-LEITURA e a Juliana, cuja conta foi criada no mês passado, ainda não está nele.",
         "Confirmei que a conta da Juliana está ativa e que a pasta existe. Conferi as permissões: ela realmente não está no grupo "
         "GRP-CONTRATOS-LEITURA. O Paulo, gerente de Compras, deu o OK por mensagem, mas não aprovou dentro do chamado.",
         "1 pessoa, sem parar nada: urgência baixa. Ela precisa do acesso até sexta-feira para começar a revisão, e hoje é terça.",
         "Vou pedir ao Paulo, hoje, que aprove o acesso dentro do chamado. Com a aprovação, adiciono a Juliana ao grupo GRP-CONTRATOS-LEITURA em até 1 "
         "dia útil, antes de sexta.")),
    _situacao(
        "backup", "💾 Backup falhou na madrugada",
        "Sérgio, dono da empresa, encaminhou um alerta: “Chegou esse e-mail às 6h dizendo Failed. Isso é grave? A gente pode perder os arquivos? Quero "
        "isso resolvido hoje.”",
        ("O alerta chegou às 6h12: “SRV-ARQUIVOS-NOITE: Failed”. O backup roda todo dia às 22h.",
         "O destino NAS-BACKUP está com 98% do espaço usado: sobram 40 GB e o backup completo precisa de cerca de 600 GB.",
         "O último backup concluído foi anteontem às 23h40: ontem à noite não houve cópia.",
         "O SRV-ARQUIVOS funciona normalmente; ele guarda as pastas de 40 pessoas.",
         "Você rodou o job à mão às 7h: falhou de novo, com a mesma mensagem de falta de espaço.",
         "No NAS-BACKUP, as cópias mensais com mais de 2 anos ocupam cerca de 1 TB (apagar depende da aprovação do gestor de TI)."),
        "Incidente", "O backup funcionava e falhou: é um Incidente.",
        "Alto", "as pastas de 40 pessoas estão sem backup recente, e o risco de perder dados é grande",
        "Média", "nada parou hoje, mas precisa estar resolvido antes do backup das 22h",
        ("Backup noturno do SRV-ARQUIVOS falhou: NAS-BACKUP com 98% do espaço usado",
         "O job “SRV-ARQUIVOS-NOITE”, que roda todo dia às 22h, terminou com “Failed” hoje às 6h12 (alerta por e-mail). O destino NAS-BACKUP está com 98% do "
         "espaço usado: sobram 40 GB e o backup completo precisa de cerca de 600 GB. O último backup concluído foi anteontem às 23h40. O SRV-ARQUIVOS "
         "funciona normalmente.",
         "Rodei o job à mão às 7h: falhou de novo, com a mesma mensagem de falta de espaço. Conferi o SRV-ARQUIVOS: funciona normalmente. Listei o NAS-BACKUP "
         "e vi que as cópias mensais com mais de 2 anos ocupam cerca de 1 TB.",
         "As pastas de 40 pessoas estão sem backup recente: se o servidor falhar hoje, perdemos 2 dias de trabalho. Nada parou, mas o risco cresce a cada "
         "noite: urgência média, precisa estar resolvido antes do backup das 22h de hoje.",
         "Vou pedir ao gestor de TI, até as 10h, a aprovação para apagar as cópias com mais de 2 anos, liberar espaço no NAS-BACKUP e rodar o backup de "
         "novo hoje às 14h. Eu acompanho o resultado até as 22h.")),
    _situacao(
        "sistema", "🧾 Sistema não salva o pedido",
        "Diego, vendedor, gritou no corredor: “O sistema de pedidos não salva nada! Tento fechar o pedido e dá erro. Tem cliente na linha esperando, me "
        "ajuda!”",
        ("O SisPedidos mostra “Erro ao salvar: timeout de conexão com o banco” quando se clica em Salvar. Dá para consultar pedidos, mas não gravar.",
         "Começou hoje às 9h05. O time de Vendas tem 12 pessoas e todas contam o mesmo erro. Você reproduziu o erro em 3 computadores "
         "(NOTE-VND-01, NOTE-VND-04 e NOTE-VND-07).",
         "O servidor do banco, SRV-SQL01, está ligado e responde ao ping, mas o disco D: está com 0 GB livres (a pasta de registros cresceu durante a madrugada).",
         "Ontem à noite houve uma importação grande de produtos.",
         "Você reiniciou o serviço do SisPedidos: o erro continuou."),
        "Incidente", "O sistema funcionava e parou de gravar: é um Incidente.",
        "Alto", "12 vendedores e o processo de vendas parados",
        "Alta", "há clientes esperando agora e cada hora parada é venda perdida",
        ("SisPedidos não salva pedidos para o time de Vendas desde as 9h05 (timeout no banco)",
         "Desde as 9h05 de hoje, o SisPedidos mostra “Erro ao salvar: timeout de conexão com o banco” quando as 12 pessoas do time de Vendas clicam em "
         "Salvar. Dá para consultar pedidos, mas não gravar. O SRV-SQL01 está ligado e responde ao ping, mas o disco D: está com 0 GB livres (a pasta de "
         "registros cresceu durante a madrugada). Ontem à noite houve uma importação grande de produtos.",
         "Reproduzi o erro em 3 computadores do time de Vendas (NOTE-VND-01, NOTE-VND-04 e NOTE-VND-07): todos falham do mesmo jeito. Reiniciei o serviço do "
         "SisPedidos: o erro continuou. Conferi o SRV-SQL01: está ligado, com o disco D: cheio.",
         "12 vendedores não conseguem fechar pedidos e há clientes esperando agora: o processo de vendas está parado. Urgência alta: cada hora parada é "
         "venda perdida e atrasa o faturamento de hoje.",
         "Vou acionar agora o N2 de banco de dados para liberar espaço no disco D: do SRV-SQL01, com meta de voltar a salvar em 30 minutos. Eu aviso o time "
         "de Vendas por mensagem a cada 15 minutos até normalizar.")),
    _situacao(
        "novo_usuario", "🆕 Novo funcionário sem acesso",
        "Tânia, do RH, ligou: “O Lucas começou hoje e não tem usuário, nem e-mail, nem computador pronto! Pedimos tudo isso na semana passada. Ele está "
        "sentado sem fazer nada. Como sempre, o RH pede e a TI esquece!”",
        ("O formulário do RH só chegou à TI na sexta-feira às 17h40, depois do fim do expediente, e ninguém tratou.",
         "O formulário pede usuário de rede, e-mail e acesso ao sistema de chamados, para o cargo de analista de Suporte N1.",
         "Falta no formulário o nome do gestor que aprova os acessos.",
         "O notebook NOTE-TI-12 está livre, mas ainda sem o Windows configurado (leva uns 90 minutos).",
         "O Lucas começou hoje às 8h30 e fica na integração do RH até as 11h. Depois vai para o Suporte e precisa dos acessos.",
         "Você ainda não criou nenhuma conta."),
        "Requisição", "Nada quebrou: é um pedido padrão de contas e acessos para quem entra na empresa (Requisição).",
        "Baixo", "1 pessoa, que está na integração do RH até as 11h",
        "Alta", "é o primeiro dia dele e ele precisa dos acessos às 11h",
        ("Criar usuário, e-mail e acessos do novo analista Lucas (Suporte), que começou hoje",
         "O Lucas, analista de Suporte N1, começou hoje às 8h30 e ainda não tem usuário de rede, e-mail nem computador configurado. O formulário do RH "
         "chegou à TI na sexta às 17h40, depois do expediente, e ficou sem tratamento. Ele precisa de usuário de rede, e-mail e acesso ao sistema de "
         "chamados. O notebook NOTE-TI-12 está livre, mas sem o Windows configurado.",
         "Conferi o formulário: o cargo e o setor estão preenchidos, mas falta o nome do gestor que aprova os acessos. Confirmei que o NOTE-TI-12 está livre. "
         "Ainda não criei nenhuma conta.",
         "1 pessoa sem poder trabalhar no primeiro dia. A integração com o RH termina às 11h e, depois disso, ele precisa dos acessos: urgência alta.",
         "Vou pedir o nome do gestor à Tânia agora, criar o usuário e o e-mail até as 10h e configurar o NOTE-TI-12 até as 11h30.")),
    _situacao(
        "wifi", "📶 Wi-Fi fraco na sala de reunião",
        "Henrique, coordenador, mandou mensagem: “O Wi-Fi da sala de reunião 2 é uma porcaria, cai o tempo todo e a chamada de vídeo trava. Amanhã às 9h "
        "tenho reunião com um cliente importante lá. Dá para melhorar até lá?”",
        ("A sala de reunião 2 fica no 2º andar. O ponto de acesso mais próximo é o AP-2A-03, no corredor, a uns 15 metros e com 2 paredes no meio.",
         "Você mediu o sinal com um notebook dentro da sala: -78 dBm e 8 Mb/s. No corredor, perto do AP-2A-03, deu 120 Mb/s.",
         "Você repetiu a medição em 3 pontos da sala: o resultado foi parecido.",
         "O AP-2A-03 está ligado e com canal e potência normais.",
         "A sala 3, ao lado, tem sinal bom (-60 dBm) e está livre amanhã às 9h.",
         "Há um ponto de rede livre na parede da sala 2, onde dá para ligar um cabo.",
         "A reunião de amanhã terá 8 pessoas, com um cliente. O Henrique conta que a sala está assim desde a semana passada."),
        "Incidente", "O Wi-Fi existe, mas a qualidade na sala está ruim: é um Incidente (queda de qualidade do serviço).",
        "Baixo", "1 sala, e há contornos: cabo de rede ou a sala 3",
        "Média", "a reunião com o cliente é amanhã às 9h, então dá tempo de agir",
        ("Wi-Fi fraco na sala de reunião 2 (-78 dBm, 8 Mb/s): chamadas de vídeo travam",
         "Desde a semana passada, segundo o Henrique, o Wi-Fi da sala de reunião 2 (2º andar) cai e as chamadas de vídeo travam. Medi o sinal com um notebook: -78 dBm e 8 Mb/s dentro da sala, contra "
         "120 Mb/s no corredor. O ponto de acesso mais próximo é o AP-2A-03, a cerca de 15 metros e com 2 paredes no meio. A sala 3, ao lado, tem sinal bom "
         "(-60 dBm).",
         "Repeti a medição em 3 pontos da sala: o resultado foi parecido. Conferi o AP-2A-03: está ligado, com canal e potência normais. Há um ponto de "
         "rede livre na parede da sala 2.",
         "Atrapalha as reuniões da sala 2 (uns 8 participantes por vez), mas há contorno: cabo de rede na mesa ou a sala 3. Urgência média: há uma "
         "reunião com cliente amanhã às 9h.",
         "Vou deixar um cabo de rede e um adaptador na sala 2 hoje até as 17h, como contorno, e pedir ao time de Redes um orçamento de um novo ponto de "
         "acesso para a sala ainda esta semana.")),
    _situacao(
        "phishing", "🎣 Clicou em um link suspeito",
        "Ricardo, do Financeiro, falou baixinho: “Acho que fiz besteira. Recebi um e-mail do banco dizendo que a minha conta seria bloqueada, cliquei no "
        "link e digitei o meu usuário e a senha da empresa. A página ficou carregando e fechou. Não conta para ninguém, por favor.”",
        ("O e-mail chegou de um endereço de fora, com o assunto “Sua conta será bloqueada”. O link leva a um site que parece o do banco, mas o endereço "
         "tem letras trocadas.",
         "O Ricardo digitou o usuário e a senha da empresa nessa página às 10h20.",
         "Ele tem acesso ao sistema de pagamentos e aprova transferências do banco da empresa.",
         "O registro de login da conta dele mostra um acesso às 10h31, vindo do IP 203.0.113.45, que não é da empresa.",
         "O antivírus do NOTE-FIN-05 não mostrou nenhum alerta.",
         "Outras 3 pessoas do Financeiro receberam o mesmo e-mail.",
         "Você bloqueou a conta do Ricardo às 10h35 e pediu que ele desligasse o notebook da rede."),
        "Incidente", "É uma suspeita de invasão de conta: um Incidente de segurança, e não um pedido. Mesmo com o pedido de segredo, ele precisa ser "
                     "registrado e tratado.",
        "Alto", "a conta tem acesso ao sistema de pagamentos e já houve um acesso de fora: risco para o dinheiro da empresa e para outras contas",
        "Alta", "cada minuto conta: a senha já foi usada por outra pessoa",
        ("Phishing: Ricardo (Financeiro) digitou a senha em página falsa às 10h20",
         "Hoje às 10h20, o Ricardo, do Financeiro, clicou em um link do e-mail “Sua conta será bloqueada”, que imitava o banco, e digitou o usuário e a "
         "senha da empresa na página falsa. O registro de login da conta dele mostra um acesso às 10h31 vindo do IP 203.0.113.45, que não é da empresa. "
         "Outras 3 pessoas do Financeiro receberam o mesmo e-mail. O antivírus do NOTE-FIN-05 não mostrou alerta.",
         "Conferi o endereço do link: não é o do banco, tem letras trocadas. Bloqueei a conta do Ricardo às 10h35 e pedi que ele desligasse o notebook da "
         "rede. Comparei o IP do acesso das 10h31 com os da empresa: não bate com nenhum.",
         "A conta do Ricardo acessa o sistema de pagamentos e já houve um acesso de fora às 10h31: risco para o dinheiro da empresa e para outras contas. "
         "4 pessoas do Financeiro receberam o mesmo e-mail. Urgência alta: cada minuto conta.",
         "Vou trocar a senha do Ricardo com ele agora, revisar as regras de e-mail da conta e rodar o antivírus completo no NOTE-FIN-05 até as 12h. Aviso o "
         "time de Segurança agora e as outras 3 pessoas do Financeiro ainda hoje.")),
)
_POR_ID = {s.id: s for s in SITUACOES}

AVISO = ("As situações, os nomes e os números delas são inventados. A conferência é uma régua simples: procura palavras e números no texto, não entende "
         "o sentido e pode errar para mais ou para menos. Tipo e prioridade seguem uma forma comum de organizar; a sua empresa pode ter outra tabela.")
GUIA = (
    ("Incidente", "Algo que funcionava e parou, ou ficou bem pior: a impressora parou, a VPN cai, o sistema não salva. O objetivo é fazer o serviço voltar "
                  "o quanto antes, nem que seja com um contorno."),
    ("Requisição", "Um pedido de algo comum e previsto, que não está quebrado: acesso a uma pasta, conta para quem entrou na empresa, instalação de um "
                   "programa. Costuma ter a aprovação do gestor e um prazo combinado."),
    ("Problema", "A causa por trás de incidentes que se repetem. Cada queda da VPN é um incidente; descobrir por que ela cai toda semana é um problema. "
                 "Ele se registra à parte, ligado aos incidentes, para a causa ser investigada e o defeito não voltar. Neste exercício você escolhe só "
                 "entre Incidente e Requisição."),
    ("Impacto: quantos e o quê", "Alto: muita gente, um processo importante parado (vendas, pagamentos, atendimento) ou um risco grande (dinheiro, dados, "
                                 "segurança). Médio: um setor ou um grupo; o trabalho continua, mas pior ou com contorno. Baixo: uma pessoa, ou algo "
                                 "que não para o trabalho."),
    ("Urgência: até quando", "Alta: não pode esperar (prazo hoje, gente esperando, o prejuízo cresce a cada hora). Média: pode esperar algumas horas ou "
                             "até amanhã. Baixa: pode esperar dias."),
    ("Prioridade: os dois juntos", "Cruze o impacto com a urgência na tabela. Priorize pelo impacto e pela urgência, e não pelo cargo de quem pediu nem "
                                   "pela insistência. É uma forma comum de organizar: cada empresa tem a sua tabela e os seus prazos de atendimento."),
)
CABECALHO_DA_MATRIZ = ("Impacto \\ Urgência",) + URGENCIAS
MODELO_EM_BRANCO = (f"Título: {PREENCHA} (o quê, onde ou quem, e o que acontece)\n"
                    f"Tipo: {PREENCHA} (Incidente ou Requisição)   Prioridade: {PREENCHA} (P1 a P4)\n\n"
                    f"Descrição\n{PREENCHA} (quem sofre o problema, onde, o que acontece e desde quando; a mensagem de erro entre aspas, o nome da "
                    f"máquina e o horário)\n\n"
                    f"Passos para reproduzir\n1. {PREENCHA}\n2. {PREENCHA}\n3. {PREENCHA} (o que aparece na tela)\n\n"
                    f"O que já foi tentado\n{PREENCHA} (o que você fez e o que aconteceu depois de cada passo)\n\n"
                    f"Impacto\n{PREENCHA} (quantas pessoas ou qual processo)\n\n"
                    f"Urgência\n{PREENCHA} (até quando precisa estar resolvido e por quê)\n\n"
                    f"Próximo passo\n{PREENCHA} (a ação, quem faz e até quando)")


# --- As situações e a matriz ---
def situacao(situacao_id):
    try:
        return _POR_ID[situacao_id]
    except (KeyError, TypeError):
        raise ValueError(f"situação desconhecida: {str(situacao_id)[:40]}") from None


def linhas_da_matriz():
    """As linhas da tabela impacto × urgência: ('Alto', 'P1', 'P2', 'P3'), ..."""
    return [(impacto,) + tuple(MATRIZ[(impacto, urgencia)] for urgencia in URGENCIAS) for impacto in IMPACTOS]


def relato(s):
    """O que a pessoa disse e o que a equipe técnica viu e já fez, em texto corrido (a janela mostra assim)."""
    return f"O que a pessoa disse:\n{s.usuario}\n\nO que a equipe técnica viu e já fez:\n" + "\n".join("• " + fato for fato in s.viu)


def texto_do_chamado(campos, tipo="", prioridade=""):
    """O chamado montado em texto, para ler ou copiar. Campo vazio aparece como (em branco)."""
    campos = campos if isinstance(campos, dict) else {}
    c = {chave: (campos.get(chave) if isinstance(campos.get(chave), str) else "").strip() or "(em branco)" for chave in CAMPOS}
    return (f"Título: {c['titulo']}\nTipo: {tipo or '(não escolhido)'}   Prioridade: {prioridade or '(não escolhida)'}\n\nDescrição\n{c['descricao']}\n\n"
            f"O que já foi tentado\n{c['tentado']}\n\nImpacto e urgência\n{c['impacto']}\n\nPróximo passo\n{c['proximo']}")


def texto_do_modelo(situacao_id):
    """O chamado-modelo da situação, no mesmo formato do texto_do_chamado."""
    s = situacao(situacao_id)
    return texto_do_chamado(s.modelo._asdict(), s.tipo, s.prioridade)


def porque_da_prioridade(s):
    return (f"Impacto {s.impacto.lower()} ({s.impacto_porque}) × urgência {s.urgencia.lower()} ({s.urgencia_porque}) = {s.prioridade}.")


# --- Palavras e padrões (tudo sem acento e em minúsculas, menos onde está dito) ---
def _plano(texto):
    return remover_acentos(texto).lower()


def _palavras(texto):
    """As palavras do texto, sem acento; um nome com traço (imp-fin-01) conta como uma palavra só."""
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", _plano(texto))


_LIGACAO = frozenset("a o as os um uma uns umas de do da dos das no na nos nas em ao aos para por pra pro com sem e ou que se ja foi esta estao sao ser pelo pela "
                     "pelos pelas sobre entre ate desde apos mais muito meu minha seu sua isso esse essa este ele ela eles elas eu voce so tambem quando onde "
                     "como porque mas".split())
_VAGAS = frozenset("problema problemas erro erros falha falhas bug ajuda ajudar socorro urgente urgencia favor verificar verifiquem olhar preciso precisamos "
                   "necessito funciona funcionando funcionar nao dando deu coisa alguem algo qualquer duvida chamado solicitacao".split())
_QUANDO = re.compile(r"\b(?:desde|ontem|anteontem|hoje|madrugada|(?:esta|nesta|essa|nessa)\s+(?:manha|tarde|noite|semana)|semana\s+passada|"
                     r"(?:segunda|terca|quarta|quinta|sexta)(?:\s+feira|-feira)?|sabado|domingo|(?:depois|apos)\s+d?[aeo]s?\s+\w+|"
                     r"ha\s+(?:\d+|um|uma|dois|duas|tres|quatro|cinco)\s+(?:min\w*|hora\w*|dia\w*|semana\w*|mes\w*)|"
                     r"a\s+cada\s+\d+\s*(?:min\w*|hora\w*|dia\w*|seg\w*)|as\s+\d{1,2}(?:h\d{0,2}|:\d{2})?|\d{1,2}\s?h(?:oras?|s)?(?:\s?\d{2})?|"
                     r"\d{1,2}:\d{2}|\d{1,2}/\d{1,2})\b")
_ONDE = re.compile(r"\b(?:setor|sala|andar|filial|unidade|departamento|equipe|time|recepcao|loja|predio|bloco|sede|matriz|escritorio|almoxarifado|financeiro|"
                   r"rh|ti|comercial|vendas|compras|diretoria|contabilidade|logistica|juridico|marketing|atendimento|producao|laboratorio|usuario|usuaria|"
                   r"colaborador\w*|cliente|funcionari[oa]|gerente|diretor\w*|coordenador\w*|estagiari[oa]|colega|pessoas|home\s*office|casa|remoto)\b")
_MAQUINA = re.compile(r"\b[A-Z][A-Z0-9]+(?:-[A-Za-z0-9]+)+\b")  # No texto original: IMP-FIN-01, SRV-ARQUIVOS (Wi-Fi e e-mail não contam)
_MENSAGEM = re.compile(r"[“\"«][^”\"»\n]{3,100}[”\"»]|‘[^’\n]{3,100}’|(?<!\w)'[^'\n]{3,100}'(?!\w)")
_CODIGO = re.compile(r"\b(?:erro|error|codigo|code|status|http|evento)\s*[:#-]?\s*[^\s\d]{0,6}\d\S*")
_NUMERO_OU_QUANTOS = (r"(?:\d+|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|quinze|vinte|trinta|quarenta|cinquenta|cem|todos|todas|"
                      r"todo|toda|ninguem|metade|varios|varias|muitos|muitas)")
_QUANTOS = re.compile(rf"\b{_NUMERO_OU_QUANTOS}\s+(?:\w+\s+){{0,3}}?(?:pessoas?|usuari[oa]s?|colaborador\w*|clientes?|funcionari[oa]s?|atendentes?|"
                      r"vendedor\w*|maquinas?|computadores?|estacoes|notebooks?|setor|setores|lojas?|filiais|filial|unidades?|equipes?|analistas?|medicos?|"
                      r"recepcionistas?|salas?|andar|andares|pacientes?|alunos?)\b|"
                      r"\b(?:setor|equipe|time|empresa|escritorio|loja|filial|unidade|predio|andar|sala|departamento)\s+(?:todo|toda|inteiro|inteira)\b|"
                      r"\btod[oa]s?\s+(?:o|a|os|as)\s+\w+|\b(?:so|apenas|somente)\s+(?:eu|ele|ela|[oa]\s+\w+|uma?\s+\w+)\b")
_PROCESSO = re.compile(r"\b(?:faturamento|folha|fechamento|vendas?|atendimento|pedidos?|expedicao|pagamentos?|boletos?|notas?\s+fiscais?|emissao|entregas?|"
                       r"caixa|cobranca|operacao|producao|processo|backup|estoque|recebimento|cadastro|prontuarios?|agendamentos?|consultas?|exames?)\b")
_URGENCIA = re.compile(r"\burgen\w*|\bprazo\b|\bate\s+(?:as?\s+)?\d{1,2}(?:h\d{0,2}|:\d{2})?\b|\bate\s+(?:hoje|amanha|sexta|segunda|terca|quarta|quinta|o\s+fim|"
                       r"o\s+final|o\s+inicio|a\s+noite|a\s+tarde)\b|\b(?:hoje|amanha|agora|imediat\w+|critic\w+|esperando|nao\s+pode\s+esperar|pode\s+esperar|"
                       r"sem\s+pressa|sem\s+prazo|ainda\s+hoje|a\s+qualquer\s+momento)\b|\bem\s+\d+\s*(?:min\w*|h|horas?|dias?)\b|\bcada\s+(?:minuto|hora)\b")
# shortcut: verbos de suporte por começo de palavra (reinici, troc, acion...) e qualquer infinitivo de 5+ letras; um verbo fora disso não conta como ação,
# acrescentar o começo dele aqui
_ACAO = re.compile(r"\b(?:vou|vamos|irei|iremos|farei|faremos|vai|vao)\b|\b(?:reinici|reinstal|instal|atualiz|troc|substitu|liber|cri[ao]|conced|bloque|"
                   r"desbloque|reset|redefin|escal|encaminh|acion|agend|verific|confer|test|monitor|analis|colet|restaur|recuper|copi|abr[aeio]|fech|"
                   r"solicit|pedir|peco|cobr|contat|lig[ao]|avis|confirm|valid|configur|ajust|habilit|desabilit|isol|desconect|conect|revis|document|"
                   r"investig|diagnostic|envi|aguard|orient|apag|remov|adicion|aprov|autoriz|desativ|reativ|migr|compar)\w*|\b\w{5,}(?:ar|er|ir)\b")
_RESPONSAVEL = re.compile(r"\b(?:eu|vou|vamos|irei|iremos|farei|faremos|nos|meu|minha|nosso|nossa|n[123]|nivel\s+[123]|suporte|equipe|time|setor|redes?|"
                          r"infra\w*|seguranca|telecom|desenvolvimento|fornecedor|fabricante|operadora|provedor|assistencia|gestor|gerente|chefe|"
                          r"coordenador\w*|dba|devops|terceirizada|administrador\w*|tecnico|tecnica|analista|usuario|usuaria|cliente|rh|ti)\b")
_PRAZO = re.compile(r"\b(?:ate|hoje|amanha|agora|ainda\s+hoje|em\s+\d+\s*(?:min\w*|h|horas?|dias?)|dentro\s+d[eo]|na\s+(?:segunda|terca|quarta|quinta|sexta)|"
                    r"(?:segunda|terca|quarta|quinta|sexta)(?:-feira)?|\d{1,2}\s?h(?:oras?|s)?|\d{1,2}:\d{2}|prazo|(?:esta|nesta)\s+(?:manha|tarde|noite|semana)|"
                    r"proxima\s+(?:semana|hora)|a\s+cada\s+\d+\s*\w+|\d+\s*(?:min\w*|horas?|dias?))\b")
# Estas seis olham o texto como foi escrito (com acento e maiúsculas), por isso aceitam as duas grafias das letras acentuadas
_NAO_FUNCIONA = re.compile(r"\bn[ãa]o\s+(?:est[áa]\s+)?funcion(?:a|ando|am|ou)\b", re.I)
_DEU_ERRO = re.compile(r"\b(?:deu|dando|d[áa]|apareceu|aparece|gerou)\s+(?:um\s+)?erro\b", re.I)
_GRITO = re.compile(r"\bURGENTE\b|\bURGENT[ÍI]SSIMO\b|!{2,}")
_COMO_SEMPRE = re.compile(r"\bcomo\s+sempre\b|\bacontece\s+sempre\b|\bsempre\s+d[áa]\s+(?:problema|erro)\b", re.I)
_ACUSACAO = re.compile(r"\bculpa\s+d[oae]s?\s+(?:usu[áa]ri[oa]|funcion[áa]ri[oa]|colaborador\w*|ele|ela)\b|\bn[ãa]o\s+sabe\s+(?:usar|mexer)\b|"
                       r"\bmexeu\s+(?:onde|no\s+que)\s+n[ãa]o\s+devia\b|\b(?:burr[oa]|incompetente|desleixad[oa]|irrespons[áa]vel)\b", re.I)


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _lista(itens):
    """['a', 'b', 'c'] -> 'a, b e c'."""
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def limpar_campos(campos):
    """Os 5 textos prontos para conferir: cada um numa linha só (quebras e espaços repetidos viram um espaço) e com até LIMITE_CAMPO letras. Chave que
    falta ou valor que não é texto vira vazio: o que vem da janela e do celular não é de confiança."""
    campos = campos if isinstance(campos, dict) else {}
    return {chave: linha_unica(campos[chave])[:LIMITE_CAMPO] if isinstance(campos.get(chave), str) else "" for chave in CAMPOS}


# --- Cada item da conferência devolve (pontos, mensagem) ---
def _confere_titulo(texto):
    letras = len(texto)
    if not letras:
        return 0, ("O título está vazio. Escreva numa linha o quê, onde ou quem, e o que acontece, como em “Impressora da Recepção sem imprimir desde as "
                   "9h”.")
    palavras = [p for p in _palavras(texto) if len(p) > 1 and p not in _LIGACAO]
    vagas = [p for p in palavras if p in _VAGAS]
    uteis = [p for p in palavras if p not in _VAGAS]
    pontos, falhas = 0, []
    if TITULO_MIN <= letras <= TITULO_MAX:
        pontos += 10
    elif letras < TITULO_MIN:
        falhas.append(f"Curto demais ({_plural(letras, 'letra', 'letras')}): o ideal é de {TITULO_MIN} a {TITULO_MAX}.")
    else:
        falhas.append(f"Longo demais ({letras} letras): o título é um resumo de uma linha, de {TITULO_MIN} a {TITULO_MAX} letras. Passe os detalhes para a descrição.")
    if len(uteis) >= 3:
        pontos += 10
    else:
        extra = f" A palavra “{vagas[0]}” não diz nada: troque pelo que acontece de verdade." if vagas else ""
        quantas = "nenhuma palavra diz" if not uteis else f"só {_plural(len(uteis), 'palavra diz', 'palavras dizem')}"
        falhas.append(f"Falta detalhe: {quantas} algo. Diga o quê (o equipamento ou o sistema), onde ou quem (o setor, a máquina) e o que acontece "
                      f"(o sintoma).{extra}")
    if not falhas:
        return pontos, f"Título de {letras} letras, com {len(uteis)} palavras que dizem o quê e onde: dá para entender sem abrir o chamado."
    return pontos, " ".join(falhas)


def _sinais_da_descricao(texto):
    plano = _plano(texto)
    # Cada pedaço conta uma vez só: a hora é o "desde quando" e a mensagem ou o código de erro é a mensagem, o número tem que ser outro
    sem_aspas = _CODIGO.sub(" ", _MENSAGEM.sub(" ", plano))
    return {"quando": bool(_QUANDO.search(plano)), "onde": bool(_ONDE.search(plano)),
            "numero": bool(re.search(r"\d", _QUANDO.sub(" ", sem_aspas)) or _MAQUINA.search(_MENSAGEM.sub(" ", texto))),
            "mensagem": bool(_MENSAGEM.search(texto) or _CODIGO.search(plano))}


_FALTA_NA_DESCRICAO = {"quando": "desde quando (ex.: desde ontem às 14h)", "onde": "quem e onde (o setor, a sala, quem sofre o problema)",
                       "numero": "um número ou o nome da máquina (ex.: NOTE-FIN-03, 6 pessoas)",
                       "mensagem": "a mensagem de erro entre aspas (ex.: “Acesso negado”), se houver"}
_ACHOU_NA_DESCRICAO = {"quando": "quando", "onde": "onde/quem", "numero": "número/máquina", "mensagem": "mensagem de erro"}


def _confere_descricao(texto):
    if not texto:
        return 0, "A descrição está vazia. Conte quem sofre o problema, onde, o que acontece e desde quando."
    sinais = _sinais_da_descricao(texto)
    achados = [nome for nome, achou in sinais.items() if achou]
    faltam = [nome for nome, achou in sinais.items() if not achou]
    pontos = {0: 0, 1: 6, 2: 12}.get(len(achados), 20)
    visto = f"Achei {len(achados)} de 4 sinais de contexto ({_lista([_ACHOU_NA_DESCRICAO[n] for n in achados])})" if achados else "Não achei nenhum dos 4 sinais de contexto"
    if len(achados) >= 3:
        return pontos, visto + ("." if len(faltam) == 0 else f". Se tiver, acrescente também {_FALTA_NA_DESCRICAO[faltam[0]]}.")
    return pontos, f"{visto}. Pelo menos 3 ajudam quem vai atender. Falta: {_lista([_FALTA_NA_DESCRICAO[n] for n in faltam])}."


_NADA = re.compile(r"^(?:ainda\s+)?(?:nada|nenhum[a]?|nao|n\s*a|nao\s+(?:fiz|tentei|testei|fizemos|tentamos)(?:\s+nada)?|nada\s+(?:ainda|foi\s+(?:feito|tentado))|"
                   r"sem\s+tentativas?)(?:\s+ainda)?$")


def _confere_tentado(texto):
    simples = " ".join(re.findall(r"[a-z0-9]+", _plano(texto)))
    if not simples:
        return 0, "Está vazio. Conte o que você já fez e o que aconteceu depois de cada passo, como “Reiniciei o roteador e a internet continuou fora”."
    if _NADA.match(simples):
        return 0, ("“Nada” não ajuda quem vai atender: ele repetiria tudo do começo. Se ainda não tentou nada, tente o básico (reiniciar, testar em outro "
                   "lugar, ver se acontece com outras pessoas) e conte o que aconteceu.")
    if len(simples.split()) < 3:
        return 0, "Curto demais. Diga o que você fez e o que aconteceu depois, como “Reiniciei o roteador e a internet continuou fora”."
    return 15, "Conta o que já foi feito: quem recebe o chamado não repete os mesmos passos."


def _confere_impacto(texto):
    if not texto:
        return 0, "Está vazio. Diga quantas pessoas ou qual processo são afetados, e até quando precisa estar resolvido."
    plano = _plano(texto)
    quantos, urgencia = bool(_QUANTOS.search(plano) or _PROCESSO.search(plano)), bool(_URGENCIA.search(plano))
    faltas = []
    if not quantos:
        faltas.append("quantas pessoas ou qual processo são afetados (ex.: “6 pessoas do Financeiro” ou “o fechamento do mês”)")
    if not urgencia:
        faltas.append("a urgência: até quando precisa estar resolvido e por quê (ex.: “até as 14h, por causa do prazo do banco”)")
    pontos = (8 if quantos else 0) + (7 if urgencia else 0)
    if not faltas:
        return pontos, "Diz quantas pessoas ou qual processo são afetados e a urgência: quem atende sabe o que vem primeiro."
    return pontos, f"Falta dizer {_lista(faltas)}."


def _confere_proximo(texto):
    if not texto:
        return 0, "Está vazio. Escreva a próxima ação, quem faz e até quando, como “Vou trocar o cabo hoje até as 15h”."
    plano = _plano(texto)
    acao, quem_ou_quando = bool(_ACAO.search(plano)), bool(_RESPONSAVEL.search(plano) or _PRAZO.search(plano))
    faltas = []
    if not acao:
        faltas.append("a ação (o que será feito: reiniciar, trocar, acionar o N2...)")
    if not quem_ou_quando:
        faltas.append("quem faz ou até quando (ex.: “Vou ... hoje até as 15h” ou “O N2 vai ... amanhã”)")
    pontos = (5 if acao else 0) + (5 if quem_ou_quando else 0)
    if not faltas:
        return pontos, "É uma ação com quem faz ou até quando: o chamado não fica parado esperando alguém adivinhar."
    return pontos, f"Falta {_lista(faltas)}."


def _confere_tipo(s, tipo):
    if tipo == s.tipo:
        return 5, f"{tipo} é o tipo certo. {s.tipo_porque}"
    return 0, f"{f'Você escolheu {tipo}' if tipo else 'Você não escolheu o tipo'}; o certo é {s.tipo}. {s.tipo_porque}"


def _confere_prioridade(s, prioridade):
    conta = porque_da_prioridade(s)
    if prioridade == s.prioridade:
        return 10, f"{prioridade} é a prioridade certa. {conta}"
    perto = bool(prioridade) and abs(PRIORIDADES.index(prioridade) - PRIORIDADES.index(s.prioridade)) == 1
    escolha = f"Você escolheu {prioridade}" if prioridade else "Você não escolheu a prioridade"
    return (5 if perto else 0), f"{escolha}; o certo é {s.prioridade}{' (quase: um nível de diferença vale metade dos pontos)' if perto else ''}. {conta}"


def _gritando(texto):
    letras = [c for c in texto if c.isalpha()]
    return len(letras) >= 12 and sum(c.isupper() for c in letras) >= 0.6 * len(letras)


def fracas(c):
    """O que enfraquece o chamado, [(trecho, dica)] com no máximo um de cada tipo. `c` são os 5 textos já limpos (limpar_campos)."""
    todo = " ".join(c.values())
    achadas = []

    def procurar(padrao, dica):
        achou = padrao.search(todo)
        if achou:
            achadas.append((achou.group(0), dica))

    procurar(_NAO_FUNCIONA, "isso não diz o que acontece de verdade. Troque pelo sintoma: não liga, não imprime, trava na tela tal, mostra a mensagem tal.")
    if not (_MENSAGEM.search(todo) or _CODIGO.search(_plano(todo))):  # Com a mensagem escrita em algum lugar, "deu erro" já está explicado
        procurar(_DEU_ERRO, "sem a mensagem não ajuda. Copie o texto do erro entre aspas ou o código (ex.: “Acesso negado”, erro 0x80070005).")
    procurar(_GRITO, "gritar (URGENTE ou muitos “!”) não faz o chamado andar mais rápido. Diga o motivo da urgência: o prazo e quem está esperando.")
    for chave in CAMPOS:
        if _gritando(c[chave]):
            achadas.append((c[chave][:30] + ("…" if len(c[chave]) > 30 else ""), f"o campo “{ROTULOS[chave]}” está todo em maiúsculas: parece gritaria e "
                                                                               "é mais difícil de ler. Use letras normais."))
            break
    procurar(_COMO_SEMPRE, "soa como reclamação e não informa. Se já aconteceu antes, diga quando e quantas vezes (ex.: “terceira vez este mês”).")
    procurar(_ACUSACAO, "evite acusar o usuário. Conte o fato (o que foi feito e o que aconteceu), sem culpa: o chamado pode ser lido por ele e pelo gestor.")
    return achadas


def _confere_tom(c):
    achadas = fracas(c)
    pouco = sum(len(c[chave].split()) for chave in CAMPOS) < MIN_PALAVRAS_DO_TOM  # Sem texto não há tom para elogiar: estes pontos não saem de graça
    if not achadas:
        if pouco:
            return 0, f"Ainda há pouco texto para avaliar o tom: escreva o chamado inteiro (estes pontos só valem com {MIN_PALAVRAS_DO_TOM} palavras ou mais)."
        return 5, "Nenhuma palavra que enfraquece o chamado (não funciona, deu erro sem a mensagem, urgente!!!, como sempre, acusações ao usuário)."
    detalhes = "\n".join(f"  • “{trecho}”: {dica}" for trecho, dica in achadas)
    return (0 if pouco else max(0, 5 - 2 * len(achadas))), (f"Achei {_plural(len(achadas), 'coisa que enfraquece', 'coisas que enfraquecem')} o chamado "
                                                          f"(cada uma tira 2 pontos):\n{detalhes}")


# --- Conferir, nota e texto do resultado ---
def conferir(situacao_id, campos, tipo="", prioridade=""):
    """Confere o chamado da situação, sem IA e sem gravar nada: 8 itens com ✔ ou ✘, a nota de 0 a 100 e a conta dela. `tipo` e `prioridade` vazios
    valem como não escolhidos. Nada escrito: ErroChamado. Situação, tipo ou prioridade que não existem: ValueError."""
    s = situacao(situacao_id)
    tipo, prioridade = tipo or "", prioridade or ""
    if tipo not in ("",) + TIPOS or prioridade not in ("",) + PRIORIDADES:
        raise ValueError("tipo ou prioridade desconhecidos")
    c = limpar_campos(campos)
    if not any(c.values()):
        raise ErroChamado("Escreva o chamado antes de conferir: preencha pelo menos um dos campos.")
    resultados = {"titulo": _confere_titulo(c["titulo"]), "descricao": _confere_descricao(c["descricao"]), "tentado": _confere_tentado(c["tentado"]),
                  "impacto": _confere_impacto(c["impacto"]), "proximo": _confere_proximo(c["proximo"]), "tipo": _confere_tipo(s, tipo),
                  "prioridade": _confere_prioridade(s, prioridade), "tom": _confere_tom(c)}
    itens = tuple(Item(chave, nome, resultados[chave][0], maximo, resultados[chave][0] == maximo, resultados[chave][1]) for chave, nome, maximo in ITENS)
    nota = sum(i.pontos for i in itens)
    conta = "Conta da nota: " + " + ".join(f"{i.nome} {i.pontos}/{i.maximo}" for i in itens) + f" = {nota} de 100."
    return Conferido(s, itens, nota, conta)


def cabecalho_do_item(item):
    return f"{'✔' if item.ok else '✘'} {item.nome} ({item.pontos} de {item.maximo})"


def linha_do_item(item):
    return f"{cabecalho_do_item(item)}: {item.mensagem}"


def veredito(nota):
    if nota >= 90:
        return "Chamado excelente: quem atende entende e já pode agir."
    if nota >= BOA:
        return "Bom chamado: falta pouco."
    if nota >= 60:
        return "Dá para melhorar: veja os itens com ✘."
    return "Ainda faltam coisas importantes: veja os itens com ✘ e compare com o modelo."


def texto_do_resultado(r):
    """O resultado completo em texto: nota, veredito, conta e os 8 itens."""
    return f"Nota: {r.nota} de 100. {veredito(r.nota)}\n{r.conta}\n\n" + "\n".join(linha_do_item(i) for i in r.itens)


# --- A melhor nota de cada situação (único dado guardado no banco do app) ---
def melhor_nota(situacao_id):
    """A melhor nota guardada da situação (0 a 100), ou None se ainda não foi feita (ou se o valor guardado estiver estragado)."""
    situacao(situacao_id)
    try:
        valor = int(cand_db.meta_obter(PREFIXO + situacao_id) or "")
    except ValueError:
        return None
    return valor if 0 <= valor <= 100 else None


def registrar(situacao_id, nota):
    """Guarda a nota se for a melhor até agora (só o número vai para o banco) e devolve a melhor nota."""
    # shortcut: guarda só a melhor nota, sem o histórico das tentativas; guardar cada uma se a janela passar a mostrar a evolução
    situacao(situacao_id)
    if not isinstance(nota, int) or isinstance(nota, bool) or not 0 <= nota <= 100:
        raise ValueError("nota inválida")
    melhor = max(nota, melhor_nota(situacao_id) or 0)
    cand_db.meta_salvar(PREFIXO + situacao_id, melhor)
    return melhor


def progresso():
    """{'total', 'feitas', 'boas'}: quantas situações existem, quantas já têm nota e quantas têm nota BOA ou mais."""
    notas = [melhor_nota(s.id) for s in SITUACOES]
    return {"total": len(SITUACOES), "feitas": sum(n is not None for n in notas), "boas": sum(n is not None and n >= BOA for n in notas)}
