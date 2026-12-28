"""Cenários de suporte: treino de entrevista de help desk (suporte N1 e N2) com 12 situações do dia a dia. Em cada uma você escolhe, em 3 passos,
o que faria e vê na hora o porquê. A melhor nota de cada cenário fica no banco (meta), só neste computador. Sem IA e sem internet."""
import random

import modules.candidaturas as cand_db

PREFIXO = "cenarios_suporte:"
RODADAS = 3  # Passos de cada cenário
OPCOES = 4  # Opções de cada passo: 1 melhor e 3 piores
MELHOR = 0  # Posição da melhor opção em opcoes(); a janela embaralha com ordem_das_opcoes()

# Cada cenário: id, título, situação (2 a 3 frases), 3 rodadas e a frase para contar na entrevista.
# Cada rodada: (pergunta, melhor opção, [3 opções piores]); cada opção: (texto de uma linha, porquê).
CENARIOS = [
    {"id": "nao_liga", "titulo": "🔌 O computador não liga",
     "situacao": "Uma colega do financeiro avisa que o computador dela não liga: ela aperta o botão e nada acontece. "
                 "Ela precisa entregar um relatório ainda hoje e deixou um arquivo aberto ontem, sem lembrar se salvou.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Perguntar o que aparece: luzes, barulho, ventilador, e se algo mudou desde ontem",
           "Entender o que acontece de verdade separa um computador sem energia de um monitor apagado ou de outro defeito, e evita trocar peça à toa."),
          [("Trocar a fonte de energia do computador por outra, para descartar logo essa peça",
            "Trocar peça sem diagnóstico gasta tempo e material. Primeiro entenda o que acontece e teste o que é simples."),
           ("Reinstalar o sistema operacional, para garantir que o problema não é de software",
            "Reinstalar é o último recurso: demora, arrisca os arquivos dela e não adianta se o computador nem chega a iniciar."),
           ("Dizer que o disco provavelmente queimou e que será preciso trocar",
            "Chutar a causa sem testar assusta o usuário e pode estar errado. Só fale em trocar peça depois de confirmar o defeito.")]),
         ("Ela conta que nenhuma luz acende e que não se ouve nenhum barulho. E agora?",
          ("Conferir o cabo de energia, a tomada e se o filtro de linha ou estabilizador está ligado",
           "Sem sinal nenhum, a falta de energia é uma causa comum e a mais barata de testar: cabo solto, filtro desligado ou tomada sem corrente."),
          [("Abrir o gabinete e reencaixar a memória e os cabos internos",
            "Mexer por dentro vem depois de confirmar que a energia chega. Abrir sem necessidade ainda traz risco para as peças."),
           ("Pedir para ela apertar o botão várias vezes, com mais força",
            "Insistir no botão não resolve se a energia não chega e ainda pode estragá-lo."),
           ("Levar o computador para a bancada e testar peça por peça",
            "A bancada pode ser necessária, mas só depois dos testes simples no local. Antes, confira cabo, tomada e filtro de linha.")]),
         ("Com o filtro de linha ligado, o computador liga normalmente. O que você faz antes de encerrar o chamado?",
          ("Confirmar com ela que tudo voltou, ver se o arquivo está salvo e registrar a causa",
           "O chamado só se encerra quando o usuário confirma, e o trabalho dela precisa estar seguro. O registro da causa ajuda se acontecer de novo."),
          [("Encerrar o chamado na hora, já que o problema sumiu",
            "Sem a confirmação dela, você não sabe se o trabalho está seguro. E sem registro, o próximo técnico começa do zero."),
           ("Avisar que foi descuido dela e que isso não pode se repetir",
            "Culpar o usuário piora o atendimento. Explique com gentileza como evitar, sem tom de bronca."),
           ("Trocar o filtro de linha de todas as mesas do setor, por precaução",
            "Trocar equipamento sem evidência é gasto sem motivo. Aqui o filtro estava apenas desligado.")]),
     ],
     "entrevista": "Quando um computador não liga, eu começo ouvindo o que o usuário vê, testo energia, cabo e tomada antes de abrir qualquer coisa "
                   "e, no fim, confirmo com ele e registro a causa no chamado."},

    {"id": "sem_internet", "titulo": "🌐 Sem internet",
     "situacao": "Um atendente do setor de vendas diz que a internet caiu. Ele não abre o sistema da empresa nem os sites, e há clientes esperando na fila.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Perguntar se só ele está sem internet ou se os colegas também, e desde quando",
           "Saber se é um computador só ou o setor inteiro mostra por onde procurar: o equipamento dele ou a rede."),
          [("Reiniciar o roteador da empresa agora mesmo",
            "Sem saber se o problema é geral, mexer num equipamento que atende todos pode derrubar quem está funcionando."),
           ("Reinstalar o navegador, que provavelmente está com defeito",
            "Se o sistema e os sites param juntos, olhar só o navegador é partir do ponto errado. Isole o problema primeiro."),
           ("Pedir que ele espere uma hora, porque costuma voltar sozinho",
            "Esperar sem investigar deixa o usuário parado e os clientes na fila. Teste o básico antes de apostar que vai passar.")]),
         ("Só o computador dele está sem internet; os colegas navegam normalmente. E agora?",
          ("Conferir o cabo ou o Wi-Fi e se o computador recebeu um endereço de rede",
           "Se só um computador falha, começa-se pela ligação física ou sem fio e pela configuração de rede dele, antes de olhar a rede toda."),
          [("Reiniciar o roteador e os switches do setor",
            "Os colegas estão navegando, então a rede está de pé. Reiniciar equipamentos compartilhados pode derrubar todo mundo à toa."),
           ("Reinstalar o sistema para zerar as configurações de rede",
            "Reinstalar é desproporcional e demora. O problema costuma estar numa conexão ou numa configuração simples."),
           ("Pedir que ele use o celular dele para trabalhar até resolver",
            "Isso só contorna o problema e pode ir contra as regras de segurança da empresa. O objetivo é resolver, ou escalar.")]),
         ("Você testou o cabo, outra tomada de rede e reiniciou o computador, mas continua sem internet. O que faz agora?",
          ("Escalar com o que já testou e o que aparece na tela, e avisar o usuário do próximo passo",
           "Escalar com informação poupa o tempo de quem recebe, e o usuário fica sabendo o que esperar."),
          [("Escalar só com a frase 'está sem internet' para o outro time descobrir",
            "Sem dados, o próximo nível refaz tudo o que você já fez. Leve o que testou e o que viu."),
           ("Continuar testando sozinho até resolver, mesmo que leve o dia todo",
            "Insistir sozinho deixa o usuário parado e sem notícia. Quando os testes básicos acabam, escalar faz parte do trabalho."),
           ("Fechar o chamado e pedir que ele abra outro se continuar",
            "Fechar sem solução esconde o problema e estraga o histórico. O chamado só fecha quando o problema está resolvido.")]),
     ],
     "entrevista": "Quando o usuário diz que a internet caiu, eu vejo primeiro se é só ele ou todos, depois testo cabo ou Wi-Fi e a configuração de rede, "
                   "e se precisar escalo levando tudo o que já testei."},

    {"id": "impressora", "titulo": "🖨 A impressora não imprime",
     "situacao": "Um colega do comercial manda um documento para a impressora do setor e nada sai. "
                 "Ele tentou imprimir três vezes e agora há vários documentos parados na fila.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Ver se a impressora está ligada, sem erro no visor, e se os colegas conseguem imprimir",
           "Descobrir se o defeito é da impressora (desligada, sem papel, papel preso) ou só do computador dele define todo o resto do atendimento."),
          [("Instalar de novo o programa da impressora (driver) no computador dele",
            "Reinstalar o driver pode ser um passo, mas só depois de confirmar que a impressora está bem e que o problema é do computador dele."),
           ("Mandar o documento de novo para ver se agora vai",
            "Mandar de novo só aumenta a fila. Entender por que parou vem antes."),
           ("Trocar o toner ou o cartucho por um novo",
            "Sem sinal de que o suprimento acabou, trocar é gasto à toa. Veja as mensagens da impressora e a fila antes.")]),
         ("A impressora está ligada, sem erro, e os colegas imprimem normalmente. No computador dele há três documentos parados na fila. E agora?",
          ("Confirmar com ele, limpar a fila de impressão e mandar uma página de teste",
           "Fila travada é uma causa comum. Confirmar antes evita apagar algo que ele ainda quer, e a página de teste mostra se tudo voltou a funcionar."),
          [("Reiniciar o servidor de impressão da empresa",
            "Os colegas imprimem, então o servidor está bem. Reiniciar o que atende todos pode atrapalhar quem está trabalhando."),
           ("Trocar a impressora do setor por outra",
            "A impressora funciona para os outros. Trocar equipamento sem necessidade só gera custo e novo trabalho."),
           ("Apagar a fila inteira sem avisar, para ganhar tempo",
            "Pode haver um documento que ele ainda precisa. Avise e confirme antes de apagar o que é dele.")]),
         ("Depois de limpar a fila, a página de teste sai. Só aquele documento continua sem imprimir, e os outros dele saem normalmente. O que você faz?",
          ("Testar o documento em outro computador ou salvo em PDF, e anotar o resultado no chamado",
           "Se só um arquivo falha, o problema costuma ser do arquivo ou do programa que o abre, e não da impressora. Anotar o teste ajuda quem continuar o atendimento."),
          [("Dizer que a impressora funciona e que o problema não é do suporte",
            "A impressora imprime outros arquivos, mas o usuário ainda não imprime o que precisa. O chamado só acaba quando ele consegue."),
           ("Reinstalar o programa da impressora em todos os computadores do setor",
            "Mexer em todos os computadores por causa de um documento é exagero e pode criar problema onde tudo funciona."),
           ("Pedir que ele digite o documento de novo do zero",
            "Refazer o trabalho deve ser o último caso. Antes, tente abrir o arquivo em outro computador ou salvá-lo em outro formato.")]),
     ],
     "entrevista": "Quando a impressora não imprime, eu vejo se o defeito é dela ou só do computador do usuário, limpo a fila com o aviso dele e, "
                   "se for um documento específico, testo em outro computador e anoto tudo no chamado."},

    {"id": "lento", "titulo": "🐢 O computador está lento",
     "situacao": "Um usuário reclama que o computador está muito lento desde a semana passada. "
                 "Ele demora para abrir programas e costuma deixar muita coisa aberta ao mesmo tempo.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Perguntar quando começou e o que mudou, e pedir para ele mostrar a lentidão acontecendo",
           "Saber quando começou e ver o problema de perto aponta a causa: um programa novo, pouco espaço no disco, uma atualização ou uma peça com defeito."),
          [("Formatar o computador, que é o jeito mais rápido de resolver",
            "Formatar apaga o que o usuário tem no computador e costuma levar horas para reinstalar tudo. É o último recurso, e só com backup."),
           ("Instalar um programa de limpeza que prometa acelerar o computador",
            "Esses programas prometem muito, podem apagar coisas importantes e trazer riscos. Descubra a causa antes e só instale o que a empresa aprova."),
           ("Comprar mais memória para o computador, que costuma resolver",
            "Comprar peça sem diagnóstico pode ser dinheiro jogado fora. Veja primeiro o que está usando os recursos do computador.")]),
         ("Você olha o uso do computador e vê a memória quase toda ocupada por vários programas abertos e o disco quase cheio. E agora?",
          ("Salvar e fechar o que ele não usa, tirar o que abre sozinho e combinar com ele o que liberar",
           "Ataca as causas comuns de lentidão (programas demais e disco cheio) com pouco risco, e você só apaga algo com a autorização do usuário."),
          [("Apagar as pastas dele que parecerem antigas, para liberar espaço",
            "Arquivo do usuário não se apaga sem autorização: pode ser trabalho importante. Combine com ele o que pode sair, ou guarde uma cópia antes."),
           ("Desligar o antivírus para o computador ficar mais rápido",
            "Desligar a proteção expõe o computador e a rede da empresa. Isso não é solução aceitável: a causa está em outro lugar."),
           ("Trocar o disco por outro maior de imediato",
            "Trocar o disco é uma obra com risco para os dados e nem sempre resolve. Teste as medidas simples primeiro.")]),
         ("Ele fechou os programas e você tirou o que abria sozinho, mas melhorou pouco. O que você faz agora?",
          ("Verificar vírus e a saúde do disco e, se a máquina for antiga, propor melhoria pelo chamado",
           "Vai do mais simples ao mais caro: primeiro descarta vírus e defeito no disco; só depois propõe trocar peça, com os dados registrados."),
          [("Dizer que é normal e que ele precisa se acostumar",
            "Ignorar a queixa deixa o usuário insatisfeito e pode esconder um problema real. Só encerre depois de verificar os próximos pontos."),
           ("Formatar e reinstalar tudo na hora, sem avisar sobre os arquivos",
            "Formatar sem backup e sem avisar pode apagar o trabalho dele. Só se formata com cópia dos dados e com o usuário ciente."),
           ("Pedir um computador novo ao gestor dele, sem verificar mais nada",
            "Pedir troca sem evidência gasta dinheiro da empresa e pode nem resolver. Reúna dados (vírus, disco, uso de memória) antes de propor.")]),
     ],
     "entrevista": "Para um computador lento, eu pergunto quando começou, vejo o que consome memória e disco e o que abre sozinho, "
                   "não apago arquivo do usuário sem autorização e só proponho trocar peça com dados no chamado."},

    {"id": "senha", "titulo": "🔑 Senha esquecida e conta bloqueada",
     "situacao": "Uma pessoa liga dizendo que esqueceu a senha e que a conta ficou bloqueada depois de várias tentativas. "
                 "Ela está com pressa e pede que você só coloque uma senha qualquer para ela entrar.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Confirmar quem é a pessoa pelo procedimento da empresa antes de mexer na conta",
           "Quem liga pode não ser o dono da conta. Conferir a identidade pelo procedimento oficial protege a pessoa e a empresa."),
          [("Trocar a senha na hora, porque pela voz parece mesmo ser ela",
            "Reconhecer pela voz não prova nada: golpistas se passam por funcionários para ganhar acesso. Siga sempre o procedimento de confirmação."),
           ("Pedir a senha antiga para conferir se ela é mesmo a dona da conta",
            "O suporte nunca deve pedir a senha de ninguém. Quem pede senha acostuma o usuário a entregá-la, e isso ajuda os golpistas."),
           ("Desbloquear a conta e não fazer mais nada, já que ela só errou a senha",
            "Se quem errou a senha foi outra pessoa, desbloquear sem conferir ajuda quem tentou invadir. Confirme a identidade e entenda o motivo do bloqueio.")]),
         ("A identidade foi confirmada pelo procedimento da empresa. Como você entrega o acesso a ela?",
          ("Definir uma senha temporária e exigir que ela crie a dela no primeiro acesso",
           "Assim ninguém do suporte conhece a senha definitiva. A temporária deve chegar pelo meio que a empresa define e valer só para a primeira entrada."),
          [("Escolher uma senha fácil para ela lembrar e avisar por telefone",
            "Senha fácil é adivinhada com facilidade, e falar a senha em voz alta ou por mensagem expõe o acesso. Use uma temporária e peça a troca."),
           ("Anotar a senha nova dela no chamado, para o próximo atendente conseguir ajudar",
            "Senha nunca se escreve em chamado, planilha ou mensagem. No registro entra o que foi feito, nunca a senha."),
           ("Usar a mesma senha temporária para todos os usuários, que é fácil de lembrar",
            "Senha igual para todos é um risco: quem descobrir uma entra em todas as contas. Cada pessoa precisa da dela.")]),
         ("Ela entrou, mas diz que não errou a senha tantas vezes e que nem estava no computador na hora do bloqueio. O que você faz?",
          ("Registrar no chamado e avisar a segurança: alguém pode estar tentando entrar na conta dela",
           "Um bloqueio que a dona não explica pode ser tentativa de invasão. Quem cuida da segurança precisa saber, e o registro deixa o histórico."),
          [("Dizer que ela deve ter esquecido e que isso acontece com todo mundo",
            "Descartar o que o usuário relata pode esconder um ataque. Leve a sério e registre."),
           ("Desativar o bloqueio automático da conta dela para não acontecer de novo",
            "O bloqueio protege contra quem tenta adivinhar senhas. Desligá-lo deixa a conta mais exposta, e mudar essa regra não é decisão do suporte."),
           ("Resolver e não registrar nada, para não causar alarme no setor",
            "Sem registro, ninguém liga um caso ao outro. Se houver um ataque, o histórico é a prova. Registrar não é causar alarme.")]),
     ],
     "entrevista": "Em senha esquecida, eu confirmo a identidade pelo procedimento, nunca peço nem anoto a senha, entrego uma temporária para ela trocar "
                   "no primeiro acesso e, se o bloqueio parecer suspeito, aviso a segurança."},

    {"id": "email", "titulo": "✉ O e-mail não envia",
     "situacao": "Um vendedor diz que o e-mail dele não envia: a mensagem fica parada na caixa de saída e o programa mostra um erro. "
                 "Ele precisa mandar uma proposta para um cliente ainda hoje.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Pedir que ele tente enviar de novo, anotar o erro exato e ver se receber e-mails funciona",
           "O erro exato e o que ainda funciona (receber, por exemplo) mostram se o problema é de conexão, de conta, de tamanho do anexo ou do destinatário."),
          [("Apagar a conta de e-mail dele no programa e criar de novo",
            "Recriar a conta pode atrapalhar o que está guardado no computador e demora. Antes, descubra o motivo do erro: muitas vezes é algo simples."),
           ("Pedir que ele mande a proposta por um e-mail pessoal, para não perder o prazo",
            "Misturar dados da empresa com e-mail pessoal pode ferir a política de segurança e não resolve o problema."),
           ("Avisar que o servidor de e-mail da empresa caiu e que ele espere",
            "Afirmar que o servidor caiu sem conferir é chute. Se for só com ele, o usuário fica esperando à toa.")]),
         ("O erro diz que a mensagem passa do tamanho permitido: ele anexou um arquivo muito grande. Receber e-mails funciona normalmente. E agora?",
          ("Sugerir compactar o arquivo ou enviá-lo por link do armazenamento aprovado pela empresa",
           "Os servidores de e-mail limitam o tamanho de cada mensagem. Compactar ou compartilhar por link resolve sem mexer na configuração de ninguém."),
          [("Aumentar o limite de tamanho do servidor de e-mail para todos",
            "Mudar o limite afeta a empresa toda e pode gerar custo e riscos. Não é decisão do suporte no meio de um chamado."),
           ("Pedir que ele quebre o arquivo e mande em várias mensagens seguidas",
            "Isso enche a caixa do cliente e deixa o arquivo difícil de juntar. Um arquivo compactado ou um link é mais limpo."),
           ("Desligar o antivírus do programa de e-mail para enviar mais rápido",
            "O erro é de tamanho, não do antivírus. Desligar a proteção não resolve e ainda deixa o computador exposto.")]),
         ("Ele compactou o arquivo e a proposta foi enviada. O que você faz antes de encerrar?",
          ("Confirmar que o envio saiu sem erro, orientar sobre o limite e registrar no chamado",
           "O problema só está resolvido quando o usuário confirma. A orientação evita um novo chamado, e o registro ajuda se outro usuário tiver o mesmo erro."),
          [("Encerrar na hora, sem confirmar nada, já que a proposta saiu",
            "Sem confirmar com ele, você não sabe se saiu mesmo. E sem registro, o próximo técnico começa do zero."),
           ("Mandar um aviso a toda a empresa contando o erro desse usuário",
            "Expor o problema de uma pessoa para todos é desnecessário e constrange. Oriente só quem precisa."),
           ("Pedir que ele sempre copie você nos e-mails com anexo, para conferir",
            "Isso cria trabalho extra sem necessidade e expõe os e-mails de negócio dele. Oriente o limite e deixe a decisão com ele.")]),
     ],
     "entrevista": "Quando o e-mail não envia, eu peço para repetir o envio e anotar o erro exato, vejo se receber funciona, resolvo pela causa "
                   "(anexo grande: compactar ou usar um link) e registro tudo no chamado."},

    {"id": "tela_azul", "titulo": "🟦 Tela azul",
     "situacao": "O computador de um usuário da contabilidade mostrou uma tela azul com uma mensagem de erro e reiniciou sozinho. "
                 "Já aconteceu duas vezes hoje, e ele perdeu parte do que não tinha salvo.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Anotar o código do erro (foto do celular, se voltar) e perguntar o que mudou antes",
           "O código e o que mudou (programa novo, atualização, peça nova) são as melhores pistas. Sem eles, qualquer conserto é adivinhação."),
          [("Reinstalar o sistema operacional logo, porque tela azul é sempre sistema corrompido",
            "Tela azul tem várias causas, como driver, memória, disco ou calor. Reinstalar sem descobrir a causa pode repetir o problema e ainda apagar dados."),
           ("Trocar a memória e o disco por peças novas, para descartar defeito de peça",
            "Trocar peças sem teste gasta dinheiro e tempo. Mesmo que memória ou disco sejam suspeitos, confirme com testes antes."),
           ("Ignorar: se reiniciou sozinho, o problema já passou",
            "Se aconteceu duas vezes hoje, pode acontecer de novo e causar mais perda de trabalho. Investigue.")]),
         ("Ele conta que os erros começaram depois que instalou um programa novo e atualizou o driver da placa de vídeo. E agora?",
          ("Desfazer uma mudança por vez, começando pela mais recente, e ver se o erro some",
           "Mudar uma coisa de cada vez mostra qual foi a causa. Se o erro some ao desfazer uma delas, você achou o provável motivo e pode buscar uma versão estável."),
          [("Desinstalar todos os programas dele de uma vez para descobrir qual era o culpado",
            "Mexer em tudo ao mesmo tempo atrapalha o trabalho dele e não mostra qual mudança foi a causa. Teste uma coisa por vez."),
           ("Atualizar tudo o que for possível para as versões mais novas, de uma vez",
            "Mudar muita coisa junto faz você perder a pista: se o erro continuar ou piorar, não dá para saber por quê."),
           ("Rodar um programa que limpa e conserta o sistema automaticamente",
            "Programas assim mexem em muita coisa sem explicar e podem piorar o problema. Conserte pela causa que você achou, de forma controlada.")]),
         ("O erro parou depois de você voltar o driver. O que faz para fechar bem o atendimento?",
          ("Registrar causa e solução, orientar a salvar com frequência e acompanhar se o erro volta",
           "O registro ajuda quem enfrentar o mesmo erro. Acompanhar mostra se resolveu de fato, e salvar com frequência evita perder trabalho de novo."),
          [("Encerrar o chamado logo, já que o erro sumiu uma vez",
            "Um erro que some pode voltar. Combine um acompanhamento antes de encerrar."),
           ("Dizer a ele que a perda dos arquivos foi culpa dele por não salvar",
            "Culpar o usuário não ajuda. Oriente com gentileza e, se existir, ative o salvamento automático dos programas."),
           ("Configurar o computador para não reiniciar sozinho no erro e dar por resolvido",
            "Isso só muda o que se vê quando o erro acontece, sem tratar a causa. O chamado só se encerra com a causa resolvida.")]),
     ],
     "entrevista": "Na tela azul, eu anoto o código do erro, pergunto o que mudou, desfaço uma mudança por vez, começando pela mais recente, "
                   "oriento o usuário a salvar com frequência e deixo tudo registrado no chamado."},

    {"id": "golpe", "titulo": "🎣 Suspeita de vírus ou golpe por e-mail",
     "situacao": "Uma funcionária do RH recebeu um e-mail dizendo que o pagamento dela seria cancelado, com um link para confirmar os dados. "
                 "Ela clicou no link, viu uma página pedindo usuário e senha e só depois ficou desconfiada. Agora ela avisa o suporte, assustada.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Agradecer o aviso e perguntar o que ela fez: só clicou, digitou a senha ou baixou algo?",
           "Agradecer faz as pessoas avisarem mais cedo da próxima vez. Saber exatamente o que ela fez define a resposta: senha digitada pede troca imediata."),
          [("Dar uma bronca por ter clicado, para ela aprender",
            "Punir quem avisa faz as pessoas esconderem o próximo incidente. Quem avisa rápido ajuda a limitar o estrago."),
           ("Pedir que ela apague o e-mail e esqueça o assunto",
            "O e-mail é uma prova e ajuda a achar quem mais recebeu. Apagar tira a pista, e o risco para a senha continua."),
           ("Formatar o computador dela na hora, para garantir que não ficou nada",
            "Formatar apaga as provas e o trabalho dela e não resolve o principal: uma senha digitada na página falsa já pode estar com o golpista.")]),
         ("Ela confirma que digitou o usuário e a senha da empresa na página. E agora?",
          ("Trocar a senha dela já, pelo procedimento, e encerrar as sessões abertas da conta",
           "Uma senha digitada numa página falsa deve ser tratada como vazada. Trocar rápido e derrubar as sessões abertas limita o que o golpista consegue fazer."),
          [("Esperar para ver se acontece algo estranho na conta antes de mexer",
            "Esperar dá tempo ao golpista para usar a conta, ler e-mails e enganar outras pessoas. Aja já."),
           ("Pedir que ela troque a senha quando tiver um tempinho, ainda esta semana",
            "Cada hora com a senha vazada é uma hora em que alguém pode usar a conta. A troca precisa ser imediata."),
           ("Passar o antivírus no computador dela e, se não achar nada, considerar tudo certo",
            "O problema aqui não é vírus: ela entregou a senha numa página falsa. Um computador limpo não desfaz isso, a senha precisa ser trocada.")]),
         ("A senha já foi trocada. O que você faz em seguida?",
          ("Passar o e-mail para a segurança, avisar o setor para não clicar e registrar tudo no chamado",
           "O mesmo e-mail pode ter chegado a outras pessoas. A segurança pode bloquear o remetente e o link; avisar o setor evita novas vítimas, e o registro documenta o incidente."),
          [("Considerar resolvido: a senha nova já corta o problema",
            "A conta foi protegida, mas o golpe continua circulando e outras pessoas podem cair. Avisar quem cuida da segurança faz parte do atendimento."),
           ("Responder ao golpista pedindo que ele pare",
            "Responder confirma que o endereço existe e pode atrair mais ataques. Não converse com o golpista: entregue o caso à segurança."),
           ("Postar no grupo da empresa o nome de quem caiu no golpe",
            "Expor a pessoa para todos é desnecessário e desencoraja novos avisos. Alerte sobre o golpe, sem dizer quem foi afetada.")]),
     ],
     "entrevista": "Se alguém cai num golpe por e-mail, eu agradeço o aviso, descubro o que foi feito, troco a senha na hora, passo o e-mail para a segurança "
                   "e alerto o setor, sem expor a pessoa, e registro tudo."},

    {"id": "vpn", "titulo": "🔒 A VPN não conecta",
     "situacao": "Um analista trabalha de casa e liga para o suporte: a VPN, que é o acesso seguro à rede da empresa, não conecta, e ele não abre os sistemas internos. "
                 "Ele tem uma reunião com clientes em 30 minutos.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Perguntar a mensagem de erro e se a internet de casa abre outros sites normalmente",
           "Sem internet em casa a VPN não tem como conectar. A mensagem de erro mostra se o problema é de rede, de usuário e senha ou do programa da VPN."),
          [("Mandar reinstalar o programa da VPN, que é o que costuma resolver",
            "Reinstalar sem ver o erro pode atrasar ainda mais e perder as configurações dele. Descubra a causa antes."),
           ("Pedir a senha dele para testar a conexão pelo seu computador",
            "O suporte nunca deve pedir nem usar a senha do usuário. Se precisar testar, peça que ele mesmo digite, com você orientando."),
           ("Liberar o acesso aos sistemas sem VPN só por esta reunião",
            "A VPN existe para proteger o acesso. Abrir exceção por pressa expõe a empresa, e mudar regra de acesso não é decisão do suporte.")]),
         ("A internet de casa funciona e o erro diz que o usuário ou a senha estão incorretos. E agora?",
          ("Pedir que digite de novo com calma e ver se a conta está bloqueada ou com senha vencida",
           "Erro de digitação, conta bloqueada e senha vencida são causas simples e comuns. Esse erro costuma indicar que o servidor respondeu, então a conexão em si funciona."),
          [("Desativar a exigência de senha da VPN para ele",
            "Tirar a senha derruba a proteção do acesso. Isso nunca é solução de suporte."),
           ("Criar uma conta nova para ele com as mesmas permissões",
            "Uma conta paralela só para contornar gera acesso sem controle e problemas depois. Resolva a conta que ele já tem."),
           ("Dizer que o servidor da VPN caiu e que ele aguarde",
            "Se o erro fala de usuário ou senha, o servidor costuma ter respondido: não é queda. Afirmar isso sem testar é chute e deixa ele esperando à toa.")]),
         ("A senha dele estava vencida. Ele trocou, e a VPN conectou. O que você faz antes de encerrar?",
          ("Confirmar que ele acessa os sistemas, explicar o prazo da senha e registrar o atendimento",
           "Conectar não basta: ele precisa conseguir trabalhar. Explicar o prazo evita um novo chamado, e o registro documenta a causa."),
          [("Encerrar assim que a VPN mostrar que está conectada",
            "Conectada não é o mesmo que funcionando: pode ainda faltar acesso a algum sistema. Confirme com o usuário."),
           ("Dizer que ele não precisa mais trocar a senha, para não acontecer de novo",
            "A validade da senha é regra da política de segurança. Seu papel é explicar o prazo, não ensinar a fugir dele."),
           ("Anotar a senha nova dele num papel colado no computador, para não esquecer",
            "Senha à vista pode ser lida por qualquer pessoa. Sugira o meio que a empresa aprova para guardar senhas.")]),
     ],
     "entrevista": "Quando a VPN não conecta, eu leio o erro, vejo se a internet de casa funciona, trato a causa (como senha vencida) "
                   "sem abrir exceção de segurança e confirmo com o usuário que ele consegue trabalhar."},

    {"id": "pendrive", "titulo": "💾 Pendrive ou disco não reconhecido",
     "situacao": "Um usuário diz que o pendrive com a única cópia de um trabalho importante não aparece mais no computador. "
                 "Quando ele o conectou, o sistema chegou a pedir para formatar.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Orientar que ele não formate nem grave nada no pendrive e perguntar o que aconteceu antes",
           "Formatar ou gravar no pendrive pode destruir os arquivos de vez. Como é a única cópia, o primeiro cuidado é não piorar a situação."),
          [("Aceitar a opção do sistema e formatar o pendrive para ver se volta a funcionar",
            "Formatar pode apagar os arquivos para sempre. Quando o sistema pede para formatar, é sinal de problema no pendrive, e não de que isso seja a solução."),
           ("Rodar um programa que conserta pendrives automaticamente",
            "Programas de conserto escrevem no pendrive e podem sobrescrever arquivos. Antes, tente ler os dados sem gravar nada. Programas desconhecidos também trazem risco."),
           ("Dizer que pendrive que não abre está perdido e que ele refaça o trabalho",
            "Nem todo pendrive que não abre está perdido. Há testes simples e, em último caso, serviços de recuperação de dados.")]),
         ("Ele não formatou nada. O que você testa primeiro?",
          ("Testar em outra porta USB e em outro computador, sem gravar nada no pendrive",
           "Uma porta ou um computador com problema pode causar isso. Se o pendrive aparece em outro lugar, os arquivos podem ser copiados com segurança."),
          [("Apagar a partição do pendrive no gerenciador de discos para criar outra",
            "Apagar a partição elimina o jeito de acessar os arquivos. Isso só se faz se os dados não importam ou já foram salvos."),
           ("Deixar o pendrive conectado por um tempo para o sistema acabar reconhecendo",
            "Esperar não faz o sistema ler um pendrive com falha e deixa o assunto parado. Teste outra porta e outro computador."),
           ("Instalar um programa de recuperação de arquivos dentro do próprio pendrive",
            "Gravar no pendrive pode sobrescrever o que se quer recuperar. Programas ficam no computador, e o que for recuperado vai para outro disco.")]),
         ("O pendrive aparece em outro computador e os arquivos abrem. O que você faz?",
          ("Copiar os arquivos para o computador dele e conferir se abrem; orientar a manter duas cópias",
           "Salve primeiro o que importa e só depois mexa no pendrive. Pendrive é frágil, e o ideal é o trabalho existir em dois lugares."),
          [("Formatar o pendrive agora para deixá-lo como novo e devolver",
            "Formatar antes de copiar pode apagar o único exemplar. Primeiro salve os arquivos, depois resolva o pendrive."),
           ("Devolver o pendrive e dizer que o problema era a porta do computador dele",
            "Falta salvar os dados e confirmar a causa. Se o pendrive voltar a falhar, ele perde tudo outra vez."),
           ("Mandar os arquivos dele para o seu e-mail pessoal, para garantir uma cópia",
            "Levar dados do usuário para fora, sem autorização, fere a privacidade e a política da empresa. Copie no computador dele ou no local aprovado.")]),
     ],
     "entrevista": "Se um pendrive não é reconhecido, eu peço para ele não formatar nem gravar nada, testo outra porta e outro computador sem escrever no pendrive, "
                   "copio os dados primeiro e oriento a manter duas cópias."},

    {"id": "nervoso", "titulo": "😤 Usuário nervoso",
     "situacao": "Um usuário liga pela terceira vez no dia: o sistema dele continua travando e ele está irritado. "
                 "Ele diz em voz alta que ninguém aqui resolve nada e que vai reclamar com o diretor.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Deixar ele falar sem interromper, reconhecer o problema e dizer que vai ajudar",
           "Quem está irritado precisa se sentir ouvido antes de ouvir qualquer explicação. Reconhecer o problema baixa a tensão sem discutir quem tem razão."),
          [("Explicar que os chamados anteriores foram atendidos dentro do prazo",
            "Defender o setor soa como desculpa e aumenta a irritação. Primeiro ouça, depois mostre que vai resolver."),
           ("Pedir calma e dizer que ele está exagerando",
            "Mandar a pessoa se acalmar ou dizer que ela exagera costuma irritar ainda mais. Reconheça o incômodo."),
           ("Passar a ligação para o supervisor sem entender o que está acontecendo",
            "Passar adiante sem entender faz o usuário repetir tudo e se sentir ignorado. Escale depois de ouvir, e leve o histórico.")]),
         ("Ele se acalmou um pouco e conta que o sistema trava sempre que gera um relatório grande. Há dois chamados antigos sobre isso. E agora?",
          ("Ler o histórico dos chamados, pedir só o que falta e dizer o que vai fazer e em quanto tempo",
           "Ler o histórico evita que ele conte tudo de novo. Dizer o próximo passo e o prazo dá segurança, e é melhor um prazo honesto do que uma promessa que não será cumprida."),
          [("Prometer que resolve ainda hoje, para ele ficar tranquilo",
            "Prometer sem saber se dá é arriscado: se não cumprir, a raiva volta maior. Combine um prazo que você consegue cumprir."),
           ("Pedir que ele repita tudo desde o começo, para o seu registro",
            "Fazer repetir o que já contou nos chamados anteriores irrita mais. Leia o histórico antes de perguntar."),
           ("Dizer que o sistema é assim mesmo e que não há o que fazer",
            "Se um erro se repete, há algo a investigar ou a escalar. Dizer que não tem jeito encerra a conversa sem ajudar.")]),
         ("Você não consegue resolver agora e precisa do time responsável pelo sistema. O que diz e faz?",
          ("Avisar que vai escalar com o histórico, combinar quando dará notícias e cumprir o combinado",
           "O usuário aceita esperar quando sabe o que está acontecendo. Dar retorno no horário combinado, mesmo sem solução, mantém a confiança."),
          [("Dizer que agora o problema é do outro time e que não é mais com você",
            "O usuário não quer saber de quem é o problema. Mesmo escalando, você continua sendo o contato dele até o fim."),
           ("Só avisar quando houver solução, para não incomodar",
            "Silêncio parece abandono. Mesmo sem solução, conte como está e o que falta."),
           ("Pedir ao outro time prioridade só porque ele ameaçou reclamar com o diretor",
            "A prioridade vem da urgência e do impacto no trabalho, não de quem reclama mais alto. Descreva o impacto e peça atendimento por esse critério.")]),
     ],
     "entrevista": "Com usuário nervoso, eu ouço sem interromper, reconheço o problema, leio o histórico para ele não repetir tudo, "
                   "combino um prazo que consigo cumprir e dou retorno mesmo quando ainda não há solução."},

    {"id": "prioridade", "titulo": "⏰ Dois chamados ao mesmo tempo",
     "situacao": "São 12h, você é o único técnico de plantão e chegam dois chamados quase juntos. "
                 "O primeiro é do diretor financeiro: ele não abre um programa que vai usar numa reunião às 15h. "
                 "O segundo vem de uma loja da empresa: o caixa não emite notas e há fila de clientes.",
     "rodadas": [
         ("Qual é a primeira coisa que você faz?",
          ("Comparar urgência e impacto: o caixa parado trava vendas agora, e a reunião só é às 15h",
           "Priorize pelo efeito e pelo prazo, não pelo cargo. A loja parada atinge vários clientes agora, e o outro chamado ainda tem algumas horas de folga."),
          [("Atender o diretor primeiro, porque é quem tem o cargo mais alto",
            "O cargo não define a prioridade: contam o impacto e o prazo. Com tempo até as 15h, o diretor pode esperar um pouco, desde que seja avisado."),
           ("Atender na ordem em que os chamados chegaram, sem avaliar mais nada",
            "A ordem de chegada serve quando o impacto é parecido. Aqui, um chamado para a operação de uma loja e outro com horas de folga pedem uma avaliação."),
           ("Ir resolvendo os dois um pouco de cada vez, para ninguém ficar parado",
            "Alternar entre dois problemas faz perder tempo a cada troca e atrasa os dois. Foque em um e organize o outro.")]),
         ("Você decidiu atender primeiro o caixa da loja. O que faz em relação ao diretor?",
          ("Avisar o diretor que viu o chamado, explicar o motivo da espera e dar uma previsão",
           "Quem espera sem notícia acha que foi esquecido. Um aviso curto, com previsão, mantém a confiança e deixa o usuário se planejar."),
          [("Deixar o chamado dele de lado até terminar o outro, sem dizer nada",
            "Sem aviso, ele pode achar que foi esquecido e procurar outro caminho. Avisar custa um minuto."),
           ("Pedir ao diretor que se vire sozinho até a reunião",
            "O usuário precisa de ajuda ou de uma alternativa. Se não puder atender a tempo, peça apoio a outro técnico ou combine uma solução temporária."),
           ("Dizer que o chamado dele já está resolvido, para ele parar de ligar",
            "Dizer algo que não é verdade quebra a confiança, e ele descobriria na hora da reunião. Seja claro sobre a situação.")]),
         ("O problema da loja é maior do que parecia e vai levar mais de uma hora, e a reunião do diretor se aproxima. O que você faz?",
          ("Pedir apoio a um colega ou ao responsável, explicando os dois casos e o impacto de cada um",
           "Quando não dá conta de tudo, o certo é pedir ajuda cedo e com informação, para o time redistribuir os chamados antes de o prazo estourar."),
          [("Continuar só na loja e deixar o diretor descobrir sozinho que não será atendido",
            "Deixar o prazo estourar sem avisar é o pior cenário. Se não der, avise cedo e peça ajuda."),
           ("Largar a loja pela metade para resolver o do diretor, que é mais importante",
            "A importância da pessoa não muda o impacto. Largar a loja no meio a deixa parada, sem solução e sem registro. Peça ajuda em vez de abandonar um chamado."),
           ("Improvisar uma solução para o diretor sem entender o erro, só para cumprir o prazo",
            "Uma solução improvisada sem entender o erro pode falhar na hora da reunião. Prefira uma alternativa segura e combinada com ele.")]),
     ],
     "entrevista": "Com dois chamados ao mesmo tempo, eu avalio urgência e impacto, e não o cargo de quem pede, aviso quem vai esperar e dou uma previsão, "
                   "e peço ajuda cedo se vejo que não vou dar conta de tudo."},
]
_POR_ID = {c["id"]: c for c in CENARIOS}


def cenario(cenario_id):
    try:
        return _POR_ID[cenario_id]
    except KeyError:
        raise ValueError(f"cenário desconhecido: {cenario_id}") from None


def opcoes(cenario_id, rodada):
    """As 4 opções da rodada, [(texto, porquê)], na ordem do conteúdo: a melhor fica na posição MELHOR."""
    rodadas = cenario(cenario_id)["rodadas"]
    if not isinstance(rodada, int) or not 0 <= rodada < len(rodadas):
        raise ValueError(f"rodada inexistente: {rodada}")
    _, melhor, piores = rodadas[rodada]
    return [melhor] + piores


def melhor_opcao(cenario_id, rodada):
    """(texto, porquê) da melhor opção da rodada."""
    return opcoes(cenario_id, rodada)[MELHOR]


def ordem_das_opcoes(cenario_id, rodada, semente):
    """Ordem em que as 4 opções aparecem: as posições de opcoes() embaralhadas. A mesma semente dá sempre a mesma ordem."""
    opcoes(cenario_id, rodada)  # Só para validar o cenário e a rodada
    ordem = list(range(OPCOES))
    random.Random(f"{semente}:{cenario_id}:{rodada}").shuffle(ordem)
    return ordem


def responder(cenario_id, rodada, escolha):
    """(acertou, porquê) da opção escolhida. `escolha` é a posição em opcoes() (a janela traduz o botão pela ordem_das_opcoes)."""
    lista = opcoes(cenario_id, rodada)
    if not isinstance(escolha, int) or not 0 <= escolha < len(lista):
        raise ValueError(f"opção inexistente: {escolha}")
    return escolha == MELHOR, lista[escolha][1]


def nota(cenario_id, escolhas):
    """Rodadas certas (0 a 3). `escolhas` traz a escolha de cada rodada, em ordem."""
    if len(escolhas) != RODADAS:
        raise ValueError(f"o cenário tem {RODADAS} rodadas e vieram {len(escolhas)} respostas")
    return sum(responder(cenario_id, r, e)[0] for r, e in enumerate(escolhas))


def melhor_nota(cenario_id):
    """A melhor nota guardada do cenário (0 a 3), ou None se ainda não foi feito (ou se o valor guardado estiver estragado)."""
    cenario(cenario_id)
    try:
        valor = int(cand_db.meta_obter(PREFIXO + cenario_id) or "")
    except ValueError:
        return None
    return valor if 0 <= valor <= RODADAS else None


def registrar(cenario_id, escolhas):
    """Calcula a nota e só a guarda se for a melhor até agora. Devolve (nota desta vez, melhor nota)."""
    # shortcut: guarda só a melhor nota, sem o histórico das tentativas; guardar cada uma se a janela passar a mostrar a evolução
    n = nota(cenario_id, escolhas)
    melhor = max(n, melhor_nota(cenario_id) or 0)
    cand_db.meta_salvar(PREFIXO + cenario_id, melhor)
    return n, melhor


def progresso():
    """{'total', 'feitos', 'perfeitos'}: quantos cenários existem, quantos já têm nota e quantos têm a nota máxima."""
    notas = [melhor_nota(c["id"]) for c in CENARIOS]
    return {"total": len(CENARIOS), "feitos": sum(n is not None for n in notas), "perfeitos": sum(n == RODADAS for n in notas)}


def sequencia_ideal(cenario_id):
    """Os 3 passos certos do cenário, em ordem (o texto da melhor opção de cada rodada)."""
    return [melhor_opcao(cenario_id, r)[0] for r in range(RODADAS)]


def proximo(cenario_id):
    """O cenário que vem depois na lista (depois do último, volta ao primeiro)."""
    ids = [c["id"] for c in CENARIOS]
    return ids[(ids.index(cenario(cenario_id)["id"]) + 1) % len(ids)]
