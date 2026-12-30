"""Treino de Active Directory e Microsoft 365: 12 situações inventadas de chamados de administração (conta bloqueada, funcionário novo, licença, link suspeito...) de uma clínica
fictícia, em 3 níveis. Em cada uma você escolhe o próximo passo entre 3 ou 4 opções e vê na hora o porquê; no fim vêm a nota, o procedimento correto, as ferramentas
relacionadas e a armadilha mais comum. A melhor nota de cada situação fica no banco do app (meta), só neste computador. Sem IA e sem internet; o conteúdo foi escrito de memória."""
import random

import modules.candidaturas as cand_db

PREFIXO = "treino_ad_m365:"
TITULO = "👥 Treino de Active Directory e Microsoft 365"  # O mesmo na janela e no celular; o emoji não pode ser o de outra função
NOTA_BOA = 80
MELHOR = 0  # Posição da certa em opcoes(); as telas embaralham com ordem_das_opcoes()
MAX_OPCOES = 4  # Nenhum passo tem mais opções que isso: a janela cria esse tanto de botões
MAX_SEMENTE = 10 ** 9
NIVEIS = {1: "Nível 1", 2: "Nível 2", 3: "Nível 3"}
AVISO = ("Situações inventadas para treino. Os nomes dos menus e dos módulos mudam com o tempo: confira na documentação oficial da Microsoft e nas regras da sua empresa.")  # Em toda tela
INTRO = ("Chamados de administração de uma clínica inventada, passo a passo: AD é o Active Directory, o cadastro central de contas, computadores e grupos de uma empresa com "
         "Windows Server, e Microsoft 365 é o e-mail e os aplicativos na nuvem. Em cada situação você escolhe o próximo passo entre 3 ou 4 opções e vê na hora por que está certo ou o que dá "
         "errado. No fim vêm a nota, o procedimento correto, as ferramentas relacionadas e a armadilha mais comum. O nível 1 é o dia a dia, o 2 pede mais cuidado e o 3 é o mais delicado. "
         f"A nota é o número de passos certos de primeira dividido pelo total de passos (de 0 a 100; boa a partir de {NOTA_BOA}), e só a melhor de cada situação fica guardada.")
LIMITES = ("É um treino com regra simples: não usa IA nem internet, não entra no seu ambiente e não conhece as regras da sua empresa. O conteúdo foi escrito de memória e "
           "simplificado, pode estar desatualizado ou ser diferente na sua empresa: não é manual nem preparação para prova.")


def _s(id_, nivel, titulo, pedido, passos, resumo, ferramentas, armadilha):
    """Uma situação. Cada passo: (pergunta, (certa, porquê), [(errada, porquê), ...]); a ordem da tela é sorteada, a daqui é a do conteúdo."""
    return {"id": id_, "nivel": nivel, "titulo": titulo, "pedido": pedido, "passos": passos, "resumo": resumo, "ferramentas": ferramentas, "armadilha": armadilha}


SITUACOES = [
    _s("conta_bloqueada", 1, "🔒 Conta bloqueada de manhã",
       "Às 8h10, a recepcionista Marta liga dizendo que não consegue entrar no computador: a tela fala que a conta está bloqueada. "
       "Ela precisa abrir a agenda das consultas e já há pacientes chegando.",
       [("O pedido chegou por telefone. Qual é o primeiro passo?",
         ("Abrir o chamado e confirmar que é a Marta mesmo, por um canal já conhecido",
          "Antes de mexer numa conta, registre o pedido e confirme quem está pedindo: uma voz no telefone não prova nada. Um golpista também liga dizendo que é a Marta."),
         [("Desbloquear a conta na hora, para ela voltar ao trabalho",
           "Desbloquear sem confirmar quem pede abre a porta para quem não é a dona da conta. A pressa da fila de pacientes não dispensa a confirmação."),
          ("Trocar a senha dela por uma temporária, para garantir",
           "Ela não pediu troca de senha, e uma senha nova passa por você e por ela sem necessidade. A conta pode nem estar bloqueada: veja antes o que houve."),
          ("Pedir que ela reinicie o computador e tente de novo",
           "O bloqueio fica registrado no Active Directory, e não no computador dela. Reiniciar não desbloqueia nada e só atrasa o atendimento.")]),
        ("Você confirmou que é a Marta. A tela fala em bloqueio, mas ela pode ter confundido. O que você olha na conta?",
         ("Se está bloqueada, com a senha vencida ou desabilitada: são casos diferentes",
          "Os três casos parecem iguais para quem usa, mas têm soluções diferentes. No Get-ADUser dá para ver LockedOut, PasswordExpired e Enabled de uma vez."),
         [("Supor que é bloqueio e já mandar o desbloqueio",
           "Se a conta estiver desabilitada ou com a senha vencida, desbloquear não resolve e o chamado fica parado. Veja o estado antes de agir."),
          ("Pedir que ela tente entrar mais algumas vezes, para ver o que dá",
           "Cada tentativa errada pode bloquear a conta de novo e atrapalha a busca da causa. Observe a conta no AD, em vez de pedir mais tentativas.")]),
        ("A conta está mesmo bloqueada. A Marta jura que não errou a senha, mas trocou a senha ontem. O que você procura antes de desbloquear?",
         ("Algo que tenta entrar com a senha antiga, como o celular dela",
          "Um aparelho com a senha antiga (o e-mail da empresa no celular, por exemplo) tenta entrar sem parar e bloqueia a conta de novo. Se você só desbloquear, ele bloqueia outra vez."),
         [("Nada: desbloquear primeiro e ver a causa só se bloquear de novo",
           "Se a causa continua ativa, a conta bloqueia de novo em pouco tempo e a Marta volta a ligar, com razão. Achar a causa agora poupa o retrabalho."),
          ("Pedir que ela use uma senha mais simples, para errar menos",
           "Senha mais simples enfraquece a proteção da conta e não resolve a causa, que é um aparelho usando a senha antiga."),
          ("Desabilitar a conta dela até descobrir o que houve",
           "Desabilitar tira o acesso da Marta de vez, e ela fica sem trabalhar. O bloqueio é a consequência: o que se corrige é a causa, e não a pessoa.")]),
        ("Você achou o celular com a senha antiga e a Marta já o corrigiu. Como termina o atendimento?",
         ("Desbloquear, pedir que ela teste a entrada e registrar a causa no chamado",
          "O desbloqueio sai com o Unlock-ADAccount ou na conta, no Usuários e Computadores do Active Directory. Só encerre quando ela confirmar que entrou, e deixe a causa registrada."),
         [("Desbloquear e encerrar o chamado, sem avisar",
           "Sem a confirmação dela você não sabe se resolveu, e sem registro o próximo técnico começa do zero."),
          ("Explicar à Marta que ela errou e deve prestar mais atenção",
           "Culpar a pessoa piora o atendimento, e aqui o erro nem era dela. Explique com gentileza o que houve e como evitar.")])],
       ["Abrir o chamado e confirmar quem pede, por um canal já conhecido.",
        "Ver no AD se a conta está bloqueada, com a senha vencida ou desabilitada: cada caso tem a sua solução.",
        "Procurar a causa do bloqueio, como um aparelho que tenta entrar com a senha antiga.",
        "Desbloquear, pedir que a pessoa teste a entrada e registrar a causa no chamado."],
       ["Usuários e Computadores do Active Directory (a conta da pessoa)",
        "Get-ADUser -Identity marta.exemplo -Properties LockedOut, PasswordExpired | Select-Object Name, Enabled, LockedOut, PasswordExpired",
        "Search-ADAccount -LockedOut (lista as contas bloqueadas agora)",
        "Unlock-ADAccount -Identity marta.exemplo"],
       "Só desbloquear: sem achar a causa, a conta bloqueia de novo e o chamado volta."),

    _s("esqueci_senha", 1, "🔑 Esqueci a senha",
       "O enfermeiro Caio liga do plantão: esqueceu a senha e não consegue entrar. Ele pede que você 'só diga qual é a senha dele', porque está com pressa.",
       [("A ligação veio de um número que você não conhece. Qual é o primeiro passo?",
         ("Confirmar quem é por um canal já conhecido, e não pelo próprio pedido",
          "Quem pede a troca da senha pode não ser o dono da conta. Confirme ligando de volta para um ramal ou celular que já está no cadastro, ou com o gestor dele: os dados que a pessoa dá na própria ligação não bastam."),
         [("Pedir a data de nascimento e, se ele acertar, trocar a senha",
           "Data de nascimento e dados parecidos são fáceis de descobrir. Confirme por um canal que você já conhece, e não por perguntas que um golpista também responderia."),
          ("Trocar a senha logo, porque ele está com pressa e atende pacientes",
           "A pressa é o argumento mais usado em golpes. Trocar uma senha sem confirmar pode entregar a conta a quem não é o dono.")]),
        ("A identidade está confirmada. Que senha você define e como entrega?",
         ("Uma senha temporária só dele, passada pelo canal já confirmado",
          "A temporária (Set-ADAccountPassword -Reset, ou 'Redefinir senha' na conta) vale só para o primeiro acesso. Passe só à pessoa certa, e não deixe a senha escrita no chamado."),
         [("A senha antiga dele, que você vê no sistema",
           "O Active Directory não mostra a senha de uma conta: só dá para definir uma nova. Quem diz que mostra a senha guarda senhas em lugar inseguro."),
          ("A mesma senha temporária para todo o plantão, para facilitar",
           "Senha igual para várias contas apaga a responsabilidade de cada pessoa e, se vazar, expõe todas. Cada conta recebe a sua."),
          ("A senha temporária por mensagem, para o número que ligou",
           "Um número que você não confirmou pode ser de qualquer pessoa. A senha vai só pelo canal já confirmado.")]),
        ("Antes de passar a senha, o que você deixa marcado na conta dele?",
         ("Que ele troque a senha no próximo logon, e conferir que trocou",
          "A temporária passou por você e por um canal de conversa: ela não deve continuar valendo. Com Set-ADUser -ChangePasswordAtLogon $true, ele escolhe uma senha que só ele sabe."),
         [("Nada: a senha temporária já é boa o bastante",
           "Uma senha que o suporte conhece não deve continuar valendo: se algo acontecer na conta, a dúvida recai sobre quem sabia a senha."),
          ("Que a senha nunca expire, para ele não esquecer de novo",
           "Senha que nunca expira não cura o esquecimento e enfraquece a proteção da conta. O que ajuda é orientar a escolher uma senha que ele lembre, ou usar o gerenciador de senhas aprovado pela empresa.")])],
       ["Confirmar a identidade por um canal já conhecido, e não pelo próprio pedido.",
        "Definir uma senha temporária e passá-la só à pessoa certa.",
        "Marcar a conta para trocar a senha no próximo logon.",
        "Conferir que ele entrou e registrar no chamado."],
       ["Usuários e Computadores do Active Directory (Redefinir senha, na conta)",
        "Set-ADAccountPassword -Identity caio.exemplo -Reset -NewPassword (Read-Host -Prompt 'Senha temporária' -AsSecureString)",
        "Set-ADUser -Identity caio.exemplo -ChangePasswordAtLogon $true"],
       "Redefinir a senha por pressa, sem confirmar quem pede: é assim que um golpista toma uma conta."),

    _s("funcionario_novo", 1, "🆕 Funcionário novo",
       "O RH avisa que a enfermeira Paula começa na segunda-feira, no setor de Enfermagem, e manda um recado pedindo 'tudo pronto para ela'. O gestor da Enfermagem ainda não disse nada.",
       [("O que você exige antes de criar qualquer coisa?",
         ("Um chamado com o pedido e a aprovação do gestor do setor",
          "A aprovação do gestor deixa claro quem autorizou os acessos e quais. O registro no chamado ajuda se alguém perguntar depois por que ela tem aquele acesso."),
         [("Nada: criar a conta, e o gestor aprova depois se quiser",
           "Conta criada sem aprovação vira acesso que ninguém autorizou. Pedir antes é mais seguro e mais fácil de explicar."),
          ("Só o recado do RH: 'tudo pronto' basta",
           "O RH confirma a contratação, mas 'tudo pronto' não diz quais acessos o cargo precisa. Quem sabe disso e autoriza é o gestor do setor.")]),
        ("Aprovado. Onde você cria a conta dela no Active Directory?",
         ("Na unidade organizacional do setor dela (Enfermagem), com o nome padrão",
          "A unidade organizacional do setor é o que faz as políticas certas chegarem à conta. No Usuários e Computadores do Active Directory, criar ali já deixa tudo no lugar."),
         [("Na pasta padrão de usuários, que é mais rápido",
           "Na pasta padrão a conta não recebe as políticas ligadas à unidade do setor, e a bagunça cresce com o tempo."),
          ("Na unidade do RH, porque foi o RH que pediu",
           "A conta vai para a unidade do setor onde a pessoa trabalha, e não para a de quem fez o pedido. É o setor que define as regras que ela recebe.")]),
        ("Quais grupos ela recebe?",
         ("Os grupos que o cargo pede, conferidos com o gestor",
          "Grupos dão acesso a pastas e sistemas. Conferir com o gestor evita faltar acesso ou sobrar. Add-ADGroupMember inclui a conta no grupo, e Get-ADGroupMember confere."),
         [("Os mesmos de uma colega 'igual', copiados sem conferir",
           "A colega pode ter acessos antigos ou de outro projeto, que a Paula não deve ter. Ela serve de ponto de partida, e o gestor confirma o que fica."),
          ("O grupo de administradores, para ela não precisar pedir mais nada",
           "Acesso de administrador é o oposto do menor privilégio: cada pessoa recebe só o que o trabalho pede. Um erro dela, ou um golpe, teria efeito enorme."),
          ("Nenhum por enquanto: ela pede quando precisar",
           "Sem acesso ela não consegue trabalhar na segunda-feira, e o primeiro dia vira uma fila de pedidos urgentes. O certo é combinar os acessos do cargo antes.")]),
        ("Falta o e-mail e a proteção da conta. O que você faz antes de entregar?",
         ("Atribuir a licença, conferir a caixa e ativar a verificação em duas etapas",
          "No Microsoft 365, a caixa de e-mail depende da licença do usuário. A verificação em duas etapas protege a conta mesmo se a senha vazar. Entregue a conta pronta, e não quase pronta."),
         [("Entregar só a senha e deixar a licença para ela pedir depois",
           "Sem licença ela não tem e-mail na segunda-feira, e o suporte recebe um chamado urgente que dava para evitar."),
          ("Deixar a verificação em duas etapas para depois, para não atrapalhar",
           "A conta nova precisa de proteção desde o primeiro acesso. Configurar no primeiro dia, com orientação, quase não atrapalha.")])],
       ["Pedir o chamado com a aprovação do gestor do setor.",
        "Criar a conta na unidade organizacional do setor, com o nome padrão.",
        "Dar os grupos que o cargo pede, conferidos com o gestor, sem copiar um colega às cegas.",
        "Atribuir a licença, conferir a caixa de e-mail, ativar a verificação em duas etapas e deixar a senha temporária para trocar no primeiro acesso."],
       ["Usuários e Computadores do Active Directory (novo usuário, na unidade do setor)",
        "Add-ADGroupMember -Identity 'Enfermagem-Pasta-Edicao' -Members paula.exemplo",
        "Get-ADGroupMember -Identity 'Enfermagem-Pasta-Edicao'",
        "Move-ADObject (se a conta nasceu no lugar errado: o objeto em -Identity e a unidade de destino em -TargetPath)",
        "Centro de administração do Microsoft 365: usuários, licenças e métodos de verificação em duas etapas"],
       "Copiar os grupos de um colega 'igual' sem conferir: a conta nova já nasce com acessos que ela não deveria ter."),

    _s("funcionario_saiu", 2, "🚪 Funcionário desligado",
       "O RH avisa que o analista financeiro Rafael foi desligado e deve perder o acesso hoje, no fim do expediente. "
       "Ele tinha uma caixa de e-mail cheia de mensagens de fornecedores e arquivos do financeiro.",
       [("Chegou o aviso. O que você faz antes de mexer na conta?",
         ("Confirmar o pedido do RH e o horário do corte no chamado",
          "Desligamento é sensível: ninguém perde o acesso por um recado solto, e o horário certo importa (nem antes, nem horas depois). O pedido formal protege você e a empresa."),
         [("Esperar o Rafael sair e só então ver o que fazer",
           "Cada hora com o acesso ativo depois do desligamento é risco: ele ainda poderia copiar ou apagar dados. Combine o horário e deixe tudo preparado."),
          ("Pedir que o Rafael entregue a senha antes de sair",
           "Senha de usuário não se entrega: o certo é desabilitar a conta e, se a empresa precisar do conteúdo, acessar pelos meios aprovados.")]),
        ("No horário combinado, o que você faz na conta do Active Directory?",
         ("Desabilitar a conta (Disable-ADAccount), sem excluir",
          "Desabilitar corta o acesso e mantém o que a empresa pode precisar: arquivos, caixa e histórico. A exclusão fica para depois, no prazo da política da empresa."),
         [("Excluir a conta, que é o que o desligamento pede",
           "Excluir é definitivo na prática: se a empresa precisar do que era dele, recuperar dá muito trabalho. Primeiro se desabilita; a exclusão vem depois, com a política."),
          ("Só trocar a senha, que já impede a entrada",
           "Trocar a senha não desliga a conta: ela continua ativa, e quem tiver a senha nova ou uma sessão aberta ainda pode usá-la. Desabilite."),
          ("Mover a conta para outra unidade, sem desabilitar",
           "Mudar a conta de unidade não corta o acesso: ela continua ativa, com os mesmos grupos. Cortar o acesso é desabilitar.")]),
        ("E a caixa de e-mail e os arquivos dele?",
         ("Guardar a caixa e os arquivos conforme a política da empresa",
          "Os e-mails de fornecedores e os arquivos são trabalho da empresa e podem ser necessários depois. Quem decide o que guardar e por quanto tempo é a política, e não o suporte."),
         [("Apagar a caixa e os arquivos, para liberar espaço",
           "Apagar sem a política e sem aprovação pode causar perda sem volta. O que o Rafael deixou é da empresa."),
          ("Encaminhar todos os e-mails dele para a sua caixa",
           "Você não é o dono do conteúdo, e mensagens de fornecedores e do financeiro são sensíveis. O acesso à caixa vai para quem o gestor aprovar.")]),
        ("Conta desabilitada e conteúdo guardado. Qual é o último passo?",
         ("Passar ao gestor o acesso ao que for dele e registrar tudo no chamado",
          "O gestor decide quem continua o trabalho do Rafael, com o acesso aprovado. O registro mostra o que foi feito, e quando, se alguém perguntar depois."),
         [("Encerrar o chamado e esquecer o assunto",
           "Sem passar o conteúdo ao gestor, o trabalho do Rafael fica parado ou alguém pede acesso por fora. Sem registro, não há como provar o que foi feito."),
          ("Passar a senha da conta dele ao colega que assumiu o trabalho",
           "A conta está desabilitada, e senha não passa de uma pessoa para outra. O colega recebe acesso pelo meio aprovado, com o gestor autorizando.")])],
       ["Confirmar o pedido do RH e o horário do corte no chamado.",
        "Na hora combinada, desabilitar a conta no AD, sem excluir.",
        "Guardar a caixa de e-mail e os arquivos conforme a política da empresa.",
        "Passar ao gestor o acesso ao que for dele e registrar tudo no chamado."],
       ["Disable-ADAccount -Identity rafael.exemplo",
        "Get-ADUser -Identity rafael.exemplo | Select-Object Name, Enabled (confere se a conta ficou desabilitada)",
        "Usuários e Computadores do Active Directory (desabilitar a conta)",
        "Centro de administração do Microsoft 365: o que fazer com a caixa e a licença, conforme a política",
        "Set-Mailbox -Identity rafael.exemplo -Type Shared (só se a política mandar converter a caixa em compartilhada)"],
       "Excluir a conta no dia do desligamento: o que a empresa ainda precisava guardar pode se perder."),

    _s("acesso_pasta", 2, "📁 Acesso a uma pasta",
       "A recepcionista Marta pede acesso à pasta de contratos do Financeiro, no servidor de arquivos. Ela diz que a gerente do Financeiro 'já liberou de boca'.",
       [("Qual é o primeiro passo?",
         ("Pedir a aprovação por escrito do dono da pasta, no chamado",
          "Quem decide quem entra numa pasta é o dono dela, e a aprovação fica registrada. 'De boca' não prova nada, e você poderia ficar com a responsabilidade de um acesso sem autorização."),
         [("Liberar na hora, porque a gerente já concordou",
           "A palavra dita de passagem não é registro. Sem a aprovação no chamado, ninguém consegue provar quem autorizou."),
          ("Perguntar à Marta o que ela acha que precisa e dar esse acesso",
           "Quem pede costuma pedir o que acha melhor para si. Quem autoriza é o dono da pasta, que sabe quais informações são sensíveis.")]),
        ("A gerente aprovou. Como você dá o acesso?",
         ("Colocar a Marta no grupo da pasta, e não direto no nome dela",
          "Permissão por grupo é fácil de conferir e de tirar: se a Marta mudar de setor, basta retirá-la do grupo. Add-ADGroupMember inclui, e Get-ADGroupMember confere."),
         [("Dar a permissão direto no nome dela, na pasta",
           "Permissões soltas por pessoa se espalham pelas pastas, e depois ninguém sabe mais quem pode o quê. Com o tempo, vira bagunça e risco."),
          ("Dar 'controle total' na pasta, para ela não voltar a pedir",
           "Controle total deixa mudar e apagar tudo e até mexer nas permissões. O menor privilégio dá só o que o trabalho pede, e leitura costuma bastar para consultar contratos."),
          ("Copiar as permissões de um colega da recepção para ela",
           "Cada acesso nasce de um pedido aprovado, e não da cópia de outra pessoa: o colega pode ter permissões que a Marta não deve ter.")]),
        ("Acesso dado. O que fecha o chamado do jeito certo?",
         ("Avisar que ela deve sair e entrar de novo, e registrar o grupo e a aprovação",
          "O Windows lê os grupos da pessoa quando ela entra, então o acesso novo só vale depois de sair e entrar de novo (ou reiniciar). O registro mostra quem aprovou e por quê."),
         [("Encerrar o chamado e deixar a Marta descobrir se funcionou",
           "Sem a confirmação dela, você não sabe se deu certo. Por causa do grupo novo, ela provavelmente precisa sair e entrar de novo, e só você sabe disso."),
          ("Dar também as outras pastas do Financeiro, para ela não pedir de novo",
           "Acesso só ao que foi aprovado: pastas a mais são acesso que ninguém autorizou. Se ela precisar de outra, o pedido novo segue o mesmo caminho.")])],
       ["Pedir a aprovação por escrito do dono da pasta, no chamado.",
        "Dar o acesso por grupo, e nunca direto no nome da pessoa.",
        "Dar só o nível que o trabalho pede (menor privilégio), sem 'controle total'.",
        "Avisar que a pessoa deve sair e entrar de novo no Windows e registrar o grupo e a aprovação."],
       ["Add-ADGroupMember -Identity 'Pasta-Financeiro-Leitura' -Members marta.exemplo",
        "Get-ADGroupMember -Identity 'Pasta-Financeiro-Leitura'",
        "Usuários e Computadores do Active Directory (propriedades do grupo, aba Membros)",
        "Propriedades da pasta no servidor de arquivos (aba Segurança), para ver quais grupos têm acesso"],
       "Dar a permissão direto no nome da pessoa: depois ninguém sabe quem tem acesso a quê, e tirar o acesso vira caça ao tesouro."),

    _s("unidade_de_rede", 2, "🗄 A unidade de rede sumiu",
       "A enfermeira Paula conta que a unidade de rede com os arquivos da Enfermagem sumiu do computador dela hoje. Os colegas do setor continuam vendo a unidade normalmente. "
       "A unidade é ligada por uma política de grupo da empresa.",
       [("Os colegas veem a unidade e só a Paula não. O que você descobre primeiro?",
         ("Se o problema segue a pessoa ou o computador dela",
          "Se a unidade falta para a Paula em qualquer computador, olhe a conta e os grupos dela. Se falta só naquele computador, olhe a máquina e as políticas que chegam nela."),
         [("Nada: mapear a unidade à mão no computador dela e encerrar",
           "Mapear à mão faz a unidade aparecer, mas esconde o defeito: a política continua sem funcionar e o próximo problema vem igual."),
          ("Reiniciar o servidor de arquivos, que deve ter travado",
           "Os colegas acessam normalmente: o servidor está bem. Reiniciar um servidor que atende o setor inteiro pode derrubar quem está trabalhando.")]),
        ("A unidade falta só no computador dela. Qual é a primeira coisa a tentar nele?",
         ("Rodar gpupdate /force e pedir que ela saia e entre de novo no Windows",
          "O gpupdate /force manda o computador buscar as políticas de novo. Algumas configurações de usuário só valem quando a pessoa sai e entra outra vez."),
         [("Reinstalar o Windows, para as políticas virem limpas",
           "Reinstalar é exagero: derruba o computador por horas e, se a causa for a política ou o grupo, o problema volta."),
          ("Desligar o antivírus e o firewall, para testar",
           "Desligar a proteção expõe o computador sem motivo, e nada indica que seja a causa. Há testes seguros que mostram o que está acontecendo."),
          ("Apagar o perfil dela no computador, para recriar",
           "Apagar o perfil faz a pessoa perder arquivos e configurações que estão só ali, e não corrige uma política que não chegou. Atualize as políticas primeiro.")]),
        ("Continua sem a unidade. Como você vê quais políticas chegaram ao computador?",
         ("Rodar gpresult /r e ver se a política da unidade aparece como aplicada",
          "O gpresult /r lista as políticas aplicadas ao computador e ao usuário e as que foram deixadas de fora. Se a política não aparece, o problema é de aplicação; se aparece, olhe a própria política."),
         [("Mudar a política no servidor e ver se resolve",
           "Mexer numa política que atende o setor inteiro, sem saber a causa, pode afetar todo mundo. Primeiro descubra o que chega ao computador dela."),
          ("Dar 'controle total' no servidor de arquivos para a Paula",
           "Esse não era o problema: ela nem vê a unidade. E controle total deixaria mudar e apagar tudo. Nunca se dá controle total só para ver se resolve.")]),
        ("A política não aparece como aplicada para ela. O que você confere no AD?",
         ("Se o computador está na unidade certa e ela, no grupo da política",
          "A política só chega ao computador e ao usuário que estão onde ela está ligada ou no grupo que a filtra. Um computador movido de unidade perde as políticas do setor. O Gerenciamento de Política de Grupo mostra onde a política está ligada."),
         [("Pedir um computador novo para a Paula",
           "Trocar de computador não corrige uma política que não chega por causa da unidade ou do grupo. O problema volta na máquina nova."),
          ("Mudar a conta dela para a unidade de TI, onde as políticas funcionam",
           "Mudar a conta de lugar para fugir do problema tira as regras do setor dela e cria outro. Arrume a causa no lugar certo.")])],
       ["Descobrir se o problema segue a pessoa ou o computador.",
        "Rodar gpupdate /force e pedir que a pessoa saia e entre de novo no Windows.",
        "Rodar gpresult /r para ver as políticas aplicadas.",
        "Conferir se o computador está na unidade organizacional certa e se o usuário está no grupo da política.",
        "Nunca dar 'controle total' nem mexer na política de todos sem saber a causa."],
       ["gpupdate /force",
        "gpresult /r",
        "Gerenciamento de Política de Grupo (onde a política está ligada e a quem se aplica)",
        "Usuários e Computadores do Active Directory (em que unidade está o computador)",
        "Get-ADGroupMember -Identity 'Politica-Enfermagem' (se a política só vale para um grupo)",
        "Move-ADObject (para levar o computador de volta à unidade certa: -Identity e -TargetPath)"],
       "Mapear a unidade à mão e encerrar: o defeito da política continua e volta para o próximo usuário."),

    _s("confianca_dominio", 2, "🔗 Relação de confiança falhou",
       "O computador do consultório 3 mostra um erro dizendo que a relação de confiança entre ele e o domínio falhou, e o doutor não consegue entrar. Ele tem consulta daqui a pouco.",
       [("O que você confere primeiro?",
         ("Rede, DNS e hora do computador: ele enxerga o controlador de domínio?",
          "Sem rede, com o DNS errado ou com a hora muito diferente da do controlador de domínio, a conversa com o domínio falha. São testes baratos (ipconfig /all, nslookup, ping) e comuns."),
         [("Tirar o computador do domínio e colocar de novo, já de primeira",
           "Readicionar funciona às vezes, mas é um passo grande: mexe no computador no AD e pode mudar políticas e grupos. Antes, veja se é só rede ou DNS."),
          ("Reinstalar o Windows, que deve estar corrompido",
           "Nada indica corrupção. Reinstalar apaga o computador inteiro e demora, e o problema com o domínio pode voltar do mesmo jeito."),
          ("Desligar o firewall do computador, para o domínio responder",
           "Desligar o firewall expõe o computador e raramente é a causa. Os testes de rede e de DNS mostram o que está errado sem abrir mão da proteção.")]),
        ("Rede, DNS e hora estão certos e o computador enxerga o domínio. O que você tenta?",
         ("Reparar o canal seguro com Test-ComputerSecureChannel -Repair",
          "O computador e o domínio compartilham uma senha própria da máquina, e às vezes ela sai de sincronia. Rode como administrador: o comando tenta consertar sem tirar a máquina do domínio, e pode ser preciso informar as credenciais de uma conta autorizada."),
         [("Criar uma conta local para o doutor e deixar assim",
           "Conta local foge dos grupos, das políticas e do controle da empresa, e o problema real continua. Parece rápido, mas cria um acesso fora do controle."),
          ("Apagar o computador no AD e esperar que ele volte sozinho",
           "Um objeto apagado não volta sozinho: a máquina fica sem domínio e perde os grupos e as políticas ligados a ela.")]),
        ("O reparo não funcionou e a rede está certa. Qual é o próximo passo?",
         ("Readicionar o computador ao domínio, de forma planejada",
          "Sair do domínio e entrar de novo recria a ligação e costuma resolver quando o reparo não adianta. Faça com o conhecimento de quem cuida do AD e confira depois a unidade e as políticas do computador."),
         [("Reinstalar o Windows, que sempre resolve",
           "Reinstalar apaga o computador e nem sempre resolve: o objeto do computador no AD continua o mesmo. É a última saída, depois de reparar e readicionar."),
          ("Dar administrador local ao doutor, para ele mesmo resolver",
           "Um médico não deve virar administrador do computador para consertar o domínio: é risco sem necessidade e foge do papel dele.")])],
       ["Conferir rede, DNS e hora do computador.",
        "Tentar reparar o canal seguro (Test-ComputerSecureChannel -Repair).",
        "Se não resolver, readicionar o computador ao domínio de forma planejada.",
        "Nunca reinstalar o Windows de primeira."],
       ["ipconfig /all (mostra o DNS que o computador usa)",
        "nslookup (com o nome do domínio da empresa)",
        "ping (o controlador de domínio responde? Algumas redes bloqueiam o ping)",
        "Test-ComputerSecureChannel (diz se o canal seguro está bom)",
        "Test-ComputerSecureChannel -Repair (tenta consertar o canal)",
        "Propriedades do sistema do Windows (trocar o domínio, para readicionar)"],
       "Reinstalar o Windows ou criar uma conta local logo de cara: parece rápido, mas esconde a causa."),

    _s("troca_celular", 2, "📱 Perdeu o segundo fator",
       "O enfermeiro Caio trocou de celular, e o aplicativo da verificação em duas etapas ficou no aparelho antigo, que ele perdeu. "
       "Agora não consegue entrar no e-mail da empresa e pede que você 'tire essa verificação da conta dele'.",
       [("Como você começa?",
         ("Confirmar quem ele é por um canal já conhecido, como o gestor",
          "A verificação em duas etapas existe para barrar quem roubou a senha. Quem diz 'perdi o celular' pode ser justamente essa pessoa: confirme a identidade antes, por um canal que você já conhece."),
         [("Tirar a verificação da conta dele na hora, já que o celular sumiu",
           "Sem a verificação, a conta fica protegida só pela senha. Desligar por pressa cria uma exceção que ninguém lembra de religar."),
          ("Pedir que ele passe a senha, para você testar o acesso",
           "O suporte nunca pede a senha do usuário. Se algo precisa ser testado, ele mesmo digita, com você orientando.")]),
        ("A identidade está confirmada. O que você faz na conta dele?",
         ("Remover o método antigo (o aparelho perdido) e liberar o cadastro de um novo",
          "O aparelho perdido não pode continuar valendo como segundo fator. No centro de administração, o administrador remove o método antigo do usuário e deixa que ele registre o celular novo."),
         [("Desligar a verificação em duas etapas dele para ele entrar hoje",
           "Nunca é a solução: a conta fica só com a senha e quem a tiver entra. Troque o método, e não a proteção."),
          ("Cadastrar o seu celular como segundo fator dele, só por hoje",
           "Isso daria a você o poder de aprovar as entradas dele. O segundo fator tem de ser da pessoa que usa a conta."),
          ("Criar uma conta nova para ele, sem verificação",
           "Conta nova sem proteção é o caminho mais fácil para um golpe, e ainda divide o histórico dele em duas contas.")]),
        ("Ele quer entrar logo. Como termina o atendimento?",
         ("Orientar o cadastro do celular novo e conferir que a entrada funciona",
          "O chamado só fecha quando o segundo fator novo funciona. Aproveite para lembrar: ao trocar de celular, registre o novo método antes de se desfazer do antigo."),
         [("Mandar o link do cadastro para o número que ele deu, sem conferir",
           "Um link enviado a um número que você não confirmou pode cair na mão errada. Oriente por um canal que a empresa já conhece, como o ramal do cadastro."),
          ("Encerrar o chamado depois de remover o método antigo",
           "Sem a entrada funcionando, ele continua parado, e você não sabe se o método novo foi cadastrado. Só encerre com a confirmação dele.")])],
       ["Confirmar a identidade por um canal já conhecido.",
        "Remover o método antigo (o aparelho perdido) e liberar o cadastro de um novo.",
        "Orientar o cadastro do celular novo e conferir que a entrada funciona.",
        "Nunca desligar a verificação em duas etapas da conta. Registrar tudo no chamado."],
       ["Centro de administração do Microsoft 365: os métodos de verificação em duas etapas do usuário (remover o antigo e pedir novo cadastro)",
        "Um canal já conhecido para confirmar a identidade (o ramal do cadastro ou o gestor)"],
       "Desligar a verificação em duas etapas 'só por hoje': a exceção vira regra e a conta fica só com a senha."),

    _s("licenca_m365", 2, "🎟 Licença do Microsoft 365",
       "A recepcionista nova, Bia, diz que o Outlook não abre a caixa de e-mail e que os programas do pacote de escritório pedem para ativar. A conta dela foi criada na semana passada.",
       [("Qual é o primeiro passo?",
         ("Ver, no centro de administração, se existe licença atribuída a ela",
          "Sem licença, o e-mail e os aplicativos do Microsoft 365 não funcionam para o usuário. O estado da licença no cadastro do usuário responde de cara se o problema é esse."),
         [("Reinstalar o pacote de escritório no computador dela",
           "Reinstalar demora e não adianta se a conta não tem licença: o programa recém-instalado pediria a mesma coisa."),
          ("Criar outra conta de e-mail para ela, com outro nome",
           "Duas contas dividem o histórico, geram custo e confusão e escondem o problema real. Ache a causa da conta atual."),
          ("Pedir que ela use o e-mail pessoal enquanto isso",
           "E-mail pessoal para assuntos da clínica foge das regras e pode expor dados de pacientes. O certo é achar por que a conta não tem licença.")]),
        ("Ela não tem licença. Ao atribuir, o sistema recusa. O que costuma faltar na conta?",
         ("O local de uso (país) do usuário, que precisa estar definido",
          "Para atribuir uma licença, o usuário precisa ter o local de uso definido. Sem isso a atribuição é recusada. Defina e tente de novo."),
         [("Uma permissão extra no AD local, porque a licença vem de lá",
           "A licença é atribuída no serviço do Microsoft 365, e não no AD local. O que costuma faltar é um dado da conta."),
          ("Reiniciar o computador dela, para a atribuição aceitar",
           "A atribuição é feita no serviço, e não no computador dela. Reiniciar a máquina não muda nada.")]),
        ("O local de uso está definido. Qual licença você atribui?",
         ("A que o chamado e o cargo pedem, e só ela",
          "Cada licença tem custo e recursos próprios. Atribua a que o gestor pediu para o cargo. Se não houver licença livre, avise o responsável, em vez de tirar de outra pessoa."),
         [("A mais completa que houver, para não ter problema depois",
           "A licença maior custa mais e dá recursos que ela não precisa. Atribua o que o cargo pede."),
          ("A de um colega que quase não usa, tirando dele",
           "Tirar a licença de alguém sem aviso e sem aprovação pode deixá-lo sem e-mail no meio do trabalho. Se não houver licença livre, peça ao responsável.")]),
        ("A licença foi atribuída, mas a Bia ainda não vê a caixa. O que você faz?",
         ("Dar um tempo para a licença valer e conferir se ela entra com a conta certa",
          "A licença pode levar um tempo para valer. Enquanto isso, veja se ela entra com a conta da empresa, e não com outra, como uma conta pessoal, que também aparece nos aplicativos."),
         [("Atribuir a licença de novo, e de novo, até aparecer",
           "Repetir a atribuição não acelera nada e pode bagunçar o que já estava certo. Dê o tempo e confira a conta usada."),
          ("Recriar a conta dela do zero",
           "Recriar apaga o histórico e as ligações da conta, e não era preciso: a licença já está atribuída.")])],
       ["Ver o estado da licença do usuário no centro de administração.",
        "Definir o local de uso, se estiver faltando.",
        "Atribuir só a licença que o cargo pede (ou avisar o responsável se não houver licença livre).",
        "Esperar a licença valer e conferir se a pessoa entra com a conta da empresa."],
       ["Centro de administração do Microsoft 365: usuários e licenças (o estado da licença e o local de uso)",
        "Os aplicativos do Microsoft 365, para ver com qual conta a pessoa entrou",
        "Get-Mailbox -Identity bia.exemplo (mostra se a caixa dela já existe)"],
       "Reinstalar programas ou criar outra conta, quando só faltava a licença (ou o local de uso)."),

    _s("caixa_compartilhada", 3, "📮 Caixa compartilhada",
       "O setor de Agendamento quer um e-mail único para receber pedidos de consulta, que várias pessoas leiam e respondam. "
       "A gerente sugeriu criar um usuário 'agendamento' com uma senha que todo mundo saiba.",
       [("O que você propõe?",
         ("Uma caixa compartilhada, e não um usuário comum",
          "A caixa compartilhada foi feita para isso: várias pessoas leem e respondem, cada uma entrando com a própria conta. Num usuário comum com senha dividida, ninguém sabe quem fez o quê."),
         [("Um usuário comum, com a senha que o setor inteiro sabe",
           "Senha dividida: ninguém sabe quem fez o quê, cada saída de alguém do setor exige trocar a senha de todos, e a verificação em duas etapas vira confusão."),
          ("Encaminhar tudo para o e-mail de uma única pessoa do setor",
           "Tudo depende de uma pessoa: nas faltas e nas férias, os pedidos de consulta ficam parados, e os outros não veem as respostas."),
          ("Reenviar tudo para o e-mail pessoal de cada pessoa do setor",
           "Mensagens com dados de pacientes saem do controle da empresa, e ninguém vê quem respondeu o quê. Mantenha tudo dentro da caixa da empresa.")]),
        ("A caixa foi criada. Quem recebe acesso a ela?",
         ("Um grupo aprovado pela gerente, com as pessoas do setor",
          "O acesso por grupo facilita incluir e tirar pessoas, sempre com a aprovação da gerente. Cada pessoa usa a própria conta para ler e responder."),
         [("Todos os funcionários da clínica, para ninguém ficar de fora",
           "Pedidos de consulta podem ter dados de pacientes. O acesso é só de quem precisa, e a gerente do setor diz quem."),
          ("Só a gerente, que depois repassa os pedidos",
           "Vira gargalo e o setor fica sem ver a caixa. O acesso precisa chegar a quem atende de fato, com a aprovação da gerente.")]),
        ("O setor pergunta como entrar na caixa. O que você orienta?",
         ("Cada pessoa abre a caixa pela própria conta, e ninguém entra com senha nela",
          "A caixa compartilhada não deve ter entrada direta com senha: o acesso vem das permissões de cada pessoa. Assim se sabe quem fez o quê, e tirar alguém do grupo basta para cortar o acesso."),
         [("Criar uma senha para a caixa e entregar ao setor",
           "Isso traz de volta o problema do usuário comum: ninguém sabe quem fez o quê, e cada saída vira troca de senha para todos."),
          ("Pedir que cada um entre com a senha da gerente",
           "Usar a senha de outra pessoa quebra a regra do acesso individual, e o que a gerente fez deixa de se separar do que os outros fizeram.")])],
       ["Propor uma caixa compartilhada, e não um usuário comum.",
        "Dar a permissão a um grupo aprovado pela gerente do setor.",
        "Orientar que cada pessoa abra a caixa pela própria conta, e que ninguém entre com senha nela.",
        "Registrar a aprovação e o grupo no chamado."],
       ["Centro de administração do Microsoft 365: caixas compartilhadas e as pessoas com permissão",
        "Get-Mailbox -Identity agendamento.exemplo | Format-List RecipientTypeDetails (mostra se a caixa é compartilhada)",
        "O grupo com as pessoas do setor (confira com a sua empresa onde os grupos são mantidos)"],
       "Um usuário comum com senha dividida: ninguém sabe quem fez o quê, e cada saída vira troca de senha para todos."),

    _s("link_suspeito", 3, "🚨 Clicou em link suspeito",
       "A recepcionista Marta liga assustada: ela clicou num link de um e-mail dizendo que a conta seria encerrada e digitou o usuário e a senha numa página que parecia a da empresa. "
       "Depois disso, nada aconteceu na tela.",
       [("O que você faz primeiro?",
         ("Avisar a equipe de segurança e pedir que ela não apague o e-mail",
          "Pode ser um ataque que atinge mais gente, então a segurança precisa saber logo. O e-mail é a evidência (remetente, link, horário): não se apaga antes de ser guardado."),
         [("Dizer que não foi nada, porque nada aconteceu na tela",
           "Uma página falsa não mostra nada: o estrago é a senha entregue. Trate como incidente, mesmo sem sinal visível."),
          ("Pedir que ela apague o e-mail e esqueça o assunto",
           "Apagar destrói a evidência que a segurança usa para achar o remetente e outros alvos, e não desfaz o fato de a senha já ter sido digitada.")]),
        ("Agora, a conta dela. O que você faz?",
         ("Trocar a senha dela e encerrar todas as sessões ativas da conta",
          "A senha foi entregue, então vale como vazada: troque. Encerrar as sessões ativas derruba quem já tenha entrado com ela; só trocar a senha pode deixar acessos abertos."),
         [("Esperar um dia para ver se acontece algo estranho",
           "Cada hora com a senha vazada é uma hora em que o invasor pode ler e-mails e mandar mensagens em nome dela. Aja já."),
          ("Reinstalar o computador dela, que deve estar infectado",
           "Reinstalar não desfaz o que foi entregue na página falsa (a senha) e apaga pistas úteis. O foco agora é a conta."),
          ("Só avisar a Marta para não clicar mais em links assim",
           "Avisar é bom, mas a senha já foi entregue. Sem trocar a senha e encerrar as sessões, o invasor continua com acesso.")]),
        ("Com a senha trocada e as sessões encerradas, o que mais você procura?",
         ("Regras de caixa escondidas (encaminhamento) e métodos do segundo fator",
          "Quem invade costuma criar uma regra para encaminhar ou esconder e-mails, e pode cadastrar um método de verificação próprio para voltar depois. Trocar a senha não remove isso."),
         [("Nada: trocar a senha já resolve tudo",
           "A senha nova não remove regras de encaminhamento nem métodos de verificação que o invasor deixou. Eles continuam funcionando."),
          ("Apagar todas as regras e todos os métodos da conta, sem olhar",
           "Apagar tudo sem olhar destrói o que a segurança pode querer ver e tira regras legítimas dela. Procure, anote e tire só o que for estranho.")]),
        ("A conta está limpa. Como você fecha o atendimento?",
         ("Entregar o e-mail e o que achou à segurança e orientar a Marta, sem bronca",
          "A segurança pode bloquear o remetente e avisar os outros. A Marta aprende a reconhecer o golpe, e o chamado registra o que foi feito e quando."),
         [("Dar uma bronca na Marta e encerrar o chamado",
           "Bronca faz as pessoas esconderem o problema na próxima vez. Quanto mais cedo ela avisa, menor o estrago."),
          ("Apagar o e-mail da caixa de todo mundo por conta própria",
           "Apagar mensagens de outras pessoas, sem a segurança e sem aprovação, pode destruir evidência e atingir e-mails legítimos. Peça à segurança.")])],
       ["Avisar a segurança e guardar o e-mail como evidência, sem apagar.",
        "Trocar a senha e encerrar todas as sessões ativas.",
        "Procurar regras de caixa escondidas, como encaminhamento, e conferir os métodos do segundo fator.",
        "Entregar o que achou à segurança, orientar a pessoa sem bronca e registrar no chamado."],
       ["Centro de administração do Microsoft 365: o usuário (redefinir a senha, encerrar as sessões ativas, métodos de verificação em duas etapas)",
        "Set-ADAccountPassword -Identity marta.exemplo -Reset -NewPassword (Read-Host -Prompt 'Nova senha' -AsSecureString) (se a senha é gerida no AD)",
        "Get-Mailbox -Identity marta.exemplo | Format-List ForwardingAddress, ForwardingSmtpAddress (o encaminhamento da caixa)",
        "As regras da caixa de entrada, nas configurações do Outlook ou pelo administrador"],
       "Trocar a senha e achar que acabou: o encaminhamento e o segundo fator que o invasor deixou continuam lá."),

    _s("filial_sem_entrar", 3, "🏬 Filial sem conseguir entrar",
       "Às 9h, três pessoas da filial do bairro ligam: nenhuma consegue entrar no Windows com a conta da empresa, e o sistema diz que não encontra o domínio. Na matriz está tudo normal.",
       [("O que você verifica primeiro?",
         ("Se o problema é só da filial ou geral, e se a rede de lá funciona",
          "Várias pessoas do mesmo lugar apontam para um problema do lugar (rede, DNS, ligação com a matriz), e não para cada conta. Saber se é só a filial define onde procurar."),
         [("Reiniciar o controlador de domínio da matriz",
           "Reiniciar o controlador de domínio derruba a entrada de toda a empresa. Na matriz está tudo normal: o problema é só da filial."),
          ("Redefinir a senha das três pessoas, uma por uma",
           "O erro fala em não achar o domínio, e não em senha errada. Redefinir senhas em massa cria trabalho e confusão e não resolve."),
          ("Pedir que as três reiniciem os computadores e tentem de novo",
           "Três computadores com o mesmo erro no mesmo lugar apontam para a rede, e não para cada máquina. Reiniciar só atrasa a busca da causa.")]),
        ("É só a filial. O que você testa em um dos computadores dela?",
         ("O DNS que ele usa (ipconfig /all) e se o nslookup acha o domínio",
          "Para achar o domínio, o computador pergunta ao DNS. Se o DNS da filial está errado ou fora do ar, ele não encontra o domínio, mesmo com internet."),
         [("Pedir que usem a conta de um colega da matriz",
           "Usar a conta de outra pessoa quebra a regra do acesso individual e esconde o problema. Resolva a causa."),
          ("Trocar o DNS de todos os computadores da empresa pelo da matriz",
           "Mudar a configuração de todos para consertar uma filial pode derrubar o resto. Descubra a causa antes de mudar algo em massa.")]),
        ("O DNS usado pela filial não responde ao nslookup. E agora?",
         ("Testar a ligação com o controlador de domínio (ping) e escalar com as provas",
          "Se o controlador de domínio não responde (lembre que algumas redes bloqueiam o ping), a ligação da filial com a matriz é a suspeita. Quem cuida da rede precisa receber o que você testou, para não repetir os testes."),
         [("Tirar os três computadores do domínio e usar contas locais",
           "Contas locais tiram os computadores do controle da empresa (políticas, grupos, registros), e voltar atrás dá trabalho. O defeito é a ligação, e não as máquinas."),
          ("Esperar um pouco, porque costuma voltar sozinho",
           "Esperar sem avisar deixa a filial parada e quem cuida da rede sem saber. Avise e registre.")]),
        ("Enquanto a rede é investigada, como você atende a filial?",
         ("Avisar o gestor e as pessoas com o que se sabe e juntar tudo num chamado",
          "Quem espera sem notícia acha que foi esquecido. Um aviso curto, com o que se sabe, mantém a confiança, e um só chamado evita três atendimentos repetidos."),
         [("Abrir um chamado para cada pessoa e tratar um de cada vez",
           "Três chamados para a mesma causa geram retrabalho e podem levar a três respostas diferentes. Junte tudo num só."),
          ("Não avisar ninguém até ter a solução, para não alarmar",
           "Silêncio parece abandono. Mesmo sem solução, conte como está e o que falta.")])],
       ["Ver se é só a filial ou se é geral, e se a rede de lá funciona.",
        "Conferir o DNS que os computadores usam (ipconfig /all) e testar com o nslookup.",
        "Testar a ligação com o controlador de domínio e escalar para quem cuida da rede, com o que você testou.",
        "Avisar o gestor e as pessoas e juntar tudo num só chamado. Nunca sair redefinindo senhas."],
       ["ipconfig /all",
        "nslookup (com o nome do domínio da empresa)",
        "ping (o controlador de domínio responde? Algumas redes bloqueiam o ping)",
        "ipconfig /flushdns (limpa a memória de nomes do computador, depois que o DNS for corrigido)"],
       "Redefinir senhas em massa: o erro era de rede, e todo mundo ganha trabalho à toa."),
]
_POR_ID = {s["id"]: s for s in SITUACOES}
_TAMANHOS = [((s["id"], p), 1 + len(erradas)) for s in SITUACOES for p, (_, _, erradas) in enumerate(s["passos"])]  # Cada passo do conteúdo, na ordem, com o número de opções dele


def situacao(situacao_id):
    """A situação pelo id; id que não existe (ou que nem é texto): ValueError."""
    try:
        return _POR_ID[situacao_id]
    except (KeyError, TypeError):  # TypeError: uma lista ou um dicionário não servem de chave
        raise ValueError(f"situação desconhecida: {str(situacao_id)[:40]}") from None


def _posicao(valor, tamanho, nome):
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor < tamanho:
        raise ValueError(f"{nome} inexistente: {str(valor)[:20]}")
    return valor


def opcoes(situacao_id, passo):
    """As opções do passo, [(texto, porquê)], na ordem do conteúdo: a certa fica na posição MELHOR."""
    passos = situacao(situacao_id)["passos"]
    _, certa, erradas = passos[_posicao(passo, len(passos), "passo")]
    return [certa] + erradas


def _lugar_da_certa(situacao_id, passo, semente):
    """Em que posição da tela a certa fica neste passo. É sorteado pela semente, mas de um 'saco' em que cada posição aparece quase o mesmo número de vezes
    em todos os passos: assim nenhuma posição domina, seja qual for a semente."""
    sorteio, sacos = random.Random(f"lugares:{semente}"), {}
    for chave, tamanho in _TAMANHOS:
        if not sacos.get(tamanho):
            sacos[tamanho] = list(range(tamanho))
            sorteio.shuffle(sacos[tamanho])
        lugar = sacos[tamanho].pop()
        if chave == (situacao_id, passo):
            return lugar


def ordem_das_opcoes(situacao_id, passo, semente):
    """A ordem em que as opções aparecem: as posições de opcoes() embaralhadas, com a certa no lugar sorteado. A mesma semente dá sempre a mesma ordem
    (o celular guarda só a semente). Semente que não é um inteiro de 0 para cima: ValueError."""
    tamanho = len(opcoes(situacao_id, passo))
    if isinstance(semente, bool) or not isinstance(semente, int) or semente < 0:
        raise ValueError("a semente é um número inteiro, de 0 para cima")
    ordem = [i for i in range(tamanho) if i != MELHOR]
    random.Random(f"ordem:{semente}:{situacao_id}:{passo}").shuffle(ordem)
    ordem.insert(_lugar_da_certa(situacao_id, passo, semente), MELHOR)
    return ordem


def responder(situacao_id, passo, escolha):
    """(acertou, porquê) da opção escolhida. `escolha` é a posição em opcoes() (as telas traduzem o botão pela ordem_das_opcoes)."""
    lista = opcoes(situacao_id, passo)
    return _posicao(escolha, len(lista), "opção") == MELHOR, lista[escolha][1]


def acertos(situacao_id, escolhas):
    """Certo ou errado de cada passo, em ordem. `escolhas` traz uma posição de opcoes() para cada passo da situação."""
    passos = situacao(situacao_id)["passos"]
    if not isinstance(escolhas, (list, tuple)) or len(escolhas) != len(passos):
        raise ValueError(f"a situação tem {len(passos)} passos")
    return [responder(situacao_id, p, e)[0] for p, e in enumerate(escolhas)]


def nota(situacao_id, escolhas):
    """De 0 a 100: os passos certos de primeira dividido pelo total de passos, arredondado."""
    certos = acertos(situacao_id, escolhas)
    return (200 * sum(certos) + len(certos)) // (2 * len(certos))


def texto_das_marcas(certos):
    """“Passo 1 ✔   Passo 2 ✘”: o resultado de cada passo."""
    return "   ".join(f"Passo {n} {'✔' if ok else '✘'}" for n, ok in enumerate(certos, 1))


def partes_do_fim(situacao_id):
    """[(título, [linhas])] do que aparece depois do último passo: o procedimento correto, as ferramentas e a armadilha."""
    s = situacao(situacao_id)
    return [("O procedimento correto", [f"{n}. {linha}" for n, linha in enumerate(s["resumo"], 1)]),
            ("Ferramentas e comandos relacionados", [f"• {f}" for f in s["ferramentas"]]),
            ("A armadilha mais comum", [s["armadilha"]])]


def proxima(situacao_id):
    """A situação que vem depois na lista (depois da última, volta à primeira)."""
    ids = [s["id"] for s in SITUACOES]
    return ids[(ids.index(situacao(situacao_id)["id"]) + 1) % len(ids)]


# --- A melhor nota de cada situação, a única coisa que fica no banco ---
def melhor_nota(situacao_id):
    """A melhor nota guardada da situação (0 a 100), ou None se ainda não foi feita (ou se o valor guardado estiver estragado)."""
    situacao(situacao_id)
    try:
        valor = int(cand_db.meta_obter(PREFIXO + situacao_id) or "")
    except ValueError:
        return None
    return valor if 0 <= valor <= 100 else None


def registrar(situacao_id, escolhas):
    """Calcula a nota e só a guarda se for a melhor até agora. Devolve (nota desta vez, melhor nota). Repetir a mesma chamada não muda nada."""
    # shortcut: guarda só a melhor nota, sem o histórico das tentativas; guardar cada uma se a janela passar a mostrar a evolução
    n = nota(situacao_id, escolhas)
    melhor = max(n, melhor_nota(situacao_id) or 0)
    cand_db.meta_salvar(PREFIXO + situacao_id, melhor)
    return n, melhor


def progresso():
    """{'total', 'feitas', 'boas'}: quantas situações existem, quantas já têm nota e quantas têm nota boa (NOTA_BOA ou mais)."""
    notas = [melhor_nota(s["id"]) for s in SITUACOES]
    return {"total": len(SITUACOES), "feitas": sum(n is not None for n in notas), "boas": sum(n is not None and n >= NOTA_BOA for n in notas)}


def rotulo_da_nota(nota_guardada):
    """O que a lista mostra ao lado de cada situação."""
    if nota_guardada is None:
        return "ainda não feita"
    return f"{'⭐ ' if nota_guardada >= NOTA_BOA else ''}melhor nota: {nota_guardada}"


def frase_do_recorde(antes, nota_agora, melhor):
    """O que dizer da nota de agora: `antes` é a melhor nota de antes (None se era a primeira vez) e `melhor` a que ficou guardada (None se não deu para guardar)."""
    if melhor is None:
        return "Não consegui guardar a nota agora."
    if antes is None:
        return "Primeira vez nesta situação: a nota ficou guardada."
    if nota_agora > antes:
        return f"🏆 Nova melhor nota! (antes: {antes})"
    return f"Sua melhor nota nesta situação: {melhor}."
