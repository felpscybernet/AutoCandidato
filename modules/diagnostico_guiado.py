"""Diagnóstico passo a passo: treino de atendimento e de entrevista de suporte (N1 e N2) com 10 casos do dia a dia, cada um uma árvore curta de passos do mais
simples ao mais profundo. No modo Explorar você escolhe o resultado de cada passo até um fim (causa provável, o que fazer, o que dizer ao usuário, o que registrar no
chamado e quando escalar para o N2). No modo Treinar o app dá o sintoma e 3 opções do que fazer primeiro, e na hora diz se estava certo e por quê. Os casos são
inventados e escritos de memória, sem IA e sem internet; no banco do app fica só a melhor nota das rodadas."""
import random

import modules.candidaturas as cand_db

PREFIXO = "diagnostico_guiado:"
TITULO = "🌳 Diagnóstico passo a passo"  # O mesmo na janela e no celular; o emoji não pode ser o de outra função
RODADA = 5  # Casos de cada rodada de treino
OPCOES = 3  # Opções do "o que fazer primeiro": 1 certa e 2 erradas
MELHOR = 0  # Posição da certa em opcoes(); as telas embaralham com ordem_das_opcoes()
NOTA_BOA = 80
PRIMEIRO_PASSO = "p1"  # Todo caso começa por ele; os passos se chamam p1, p2... e os fins f_alguma_coisa
NIVEIS = {1: "🔎 Olhar e perguntar", 2: "🧪 Teste simples", 3: "🔧 Mexer com cuidado"}  # Do mais simples ao mais profundo: o nível nunca desce ao longo de um caminho
PARTES_DO_FIM = (("causa", "Causa provável"), ("fazer", "O que fazer"), ("dizer", "O que dizer ao usuário"),
                 ("registrar", "O que registrar no chamado"), ("escalar", "Quando escalar para o N2"))
INTRO = ("Na entrevista de suporte (N1 e N2) é comum ouvir: “o usuário diz que a internet caiu: o que você faz?”. A boa resposta segue uma ordem: do mais simples e barato "
         "ao mais profundo, sem apagar nada do usuário, perguntando antes de mexer, registrando o que foi feito no chamado e escalando com o que já foi testado. Explore a "
         "árvore de cada caso passo a passo ou treine uma rodada, escolhendo o que fazer primeiro.")
AVISO = ("Os casos são exemplos inventados, escritos de memória e simplificados: cada empresa tem o seu procedimento. Use isto para treinar o raciocínio, não como manual. "
         "O app só mostra os passos: nunca executa nada.")
LEMBRETE = "Exemplo inventado, escrito de memória e simplificado: na sua empresa o procedimento pode ser outro."  # No fim de cada caminho, junto da resposta


def _caso(id_, titulo, sintoma, passos, fins, erradas):
    """Monta o caso a partir das tuplas escritas abaixo. passos: id -> (nível, o passo, por que agora, ((o que você viu, para onde vai), ...));
    fins: id -> (causa, o que fazer, o que dizer ao usuário, o que registrar, quando escalar); erradas: 2 x (o que NÃO fazer primeiro, por quê)."""
    return {"id": id_, "titulo": titulo, "sintoma": sintoma, "erradas": list(erradas),
            "passos": {i: {"id": i, "nivel": nivel, "texto": texto, "porque": porque, "saidas": [{"texto": s, "vai": vai} for s, vai in saidas]}
                       for i, (nivel, texto, porque, saidas) in passos.items()},
            "fins": {i: {"id": i, **dict(zip((chave for chave, _ in PARTES_DO_FIM), partes))} for i, partes in fins.items()}}


CASOS = [
    _caso("sem_internet", "🌐 Computador sem internet",
          "Uma usuária liga: “a internet caiu no meu computador”. Ela não abre o sistema da empresa nem os sites e precisa enviar um relatório ainda hoje.",
          {"p1": (1, "Pergunte se só o computador dela está sem internet ou se os colegas ao lado também",
                  "Saber se o defeito é de um computador só ou da rede toda decide por onde começar, e perguntar não custa nada nem mexe em nada.",
                  (("Só o computador dela está sem internet", "p2"), ("Os colegas ao lado também estão sem internet", "f_rede_toda"),
                   ("A internet funciona; só um site ou sistema não abre", "f_um_site"))),
           "p2": (1, "Peça para ela ver se o cabo de rede está bem encaixado ou se o Wi-Fi está ligado e conectado à rede da empresa",
                  "Cabo solto e Wi-Fi desligado ou em outra rede são as causas mais comuns. Conferir é rápido e não muda nada no computador.",
                  (("O cabo estava solto, ou o Wi-Fi estava desligado ou em outra rede", "f_cabo"), ("Tudo estava conectado e mesmo assim continua sem internet", "p3"))),
           "p3": (2, "Peça para ela salvar o trabalho, reiniciar o computador e testar de novo",
                  "Reiniciar é simples, não apaga nada e desfaz muita travada de conexão. Só avise para salvar antes, para ela não perder o que está aberto.",
                  (("Voltou depois de reiniciar", "f_reinicio"), ("Continua sem internet", "p4"))),
           "p4": (2, "Veja se o computador recebeu um endereço de rede (IP) e se consegue falar com o roteador (comandos ipconfig e ping)",
                  "Sem endereço ou sem resposta do roteador, o defeito está na ligação com a rede local. Com endereço e com o roteador respondendo, ele está mais adiante: nos nomes dos sites ou na saída para a internet.",
                  (("Sem endereço de rede, ou o roteador não responde", "f_rede_do_pc"), ("Tem endereço e o roteador responde", "p5"))),
           "p5": (2, "Teste um site pelo nome e um endereço de internet pelo número (ping): quem responde e quem não?",
                  "Se o número responde e o nome não, a internet chega, mas falta traduzir os nomes dos sites (DNS). Se nem o número responde, a saída para a internet está cortada.",
                  (("Pelo número responde, pelo nome não", "f_dns"), ("Nem pelo número responde", "f_rede_do_pc")))},
          {"f_rede_toda": ("Problema geral: a rede, o roteador ou a saída para a internet do setor (ou da empresa) está com defeito.",
                           "Não mexa no computador dela nem reinicie equipamento de rede por conta própria. Veja se já existe aviso ou chamado aberto sobre isso e junte os colegas afetados no mesmo chamado.",
                           "O problema é de todo o setor, não só do seu computador. Já estou avisando a equipe de rede e volto a falar com você assim que tiver uma previsão.",
                           "Quantas pessoas e quais setores estão sem internet, desde que horas, o que aparece na tela e que o problema parece geral (chamado ligado aos outros).",
                           "Escale já para o N2 (rede), com prioridade alta: uma rede parada afeta muita gente e quanto antes ele souber, melhor."),
           "f_um_site": ("A internet está boa; o defeito é só daquele site ou sistema (fora do ar, endereço que mudou, login ou bloqueio).",
                         "Teste o mesmo site em outro computador e em outro navegador e veja se há aviso de que o sistema está fora do ar. Não mexa na rede.",
                         "A sua internet está funcionando. O problema parece ser só desse site ou sistema; vou confirmar com quem cuida dele.",
                         "Qual site ou sistema, a mensagem exata, desde quando e se abre em outro computador ou navegador.",
                         "Se outras pessoas também não abrem, ou se for um sistema da empresa, escale para o N2 (ou para o responsável pelo sistema). Se for um site de fora, só avise a usuária."),
           "f_cabo": ("Cabo de rede solto, ou Wi-Fi desligado ou ligado numa rede que não é a da empresa.",
                      "Encaixe o cabo até ouvir o clique (ou ligue o Wi-Fi e escolha a rede da empresa) e peça para ela abrir o sistema e um site, para provar que voltou.",
                      "Era só o cabo que estava solto (ou o Wi-Fi desligado). Já arrumei: abra o sistema para a gente confirmar que voltou.",
                      "Causa (cabo solto ou Wi-Fi desligado), o que foi feito e que a usuária confirmou que a internet voltou.",
                      "Não precisa escalar. Se o cabo estiver danificado ou a tomada da parede não der sinal, peça outro cabo ou escale para o N2 trocar o ponto de rede."),
           "f_reinicio": ("Conexão de rede travada no computador, o que acontece depois de muito tempo ligado ou de uma queda rápida da rede.",
                          "Confirme com ela que o sistema e os sites abrem. Se for a segunda vez na semana, anote: pode ser um defeito que vai voltar.",
                          "A conexão do seu computador tinha travado e, ao reiniciar, voltou. Se acontecer de novo, me avise para eu investigar mais a fundo.",
                          "Sintoma, que só o computador dela estava afetado, cabo e Wi-Fi conferidos, reinício feito e confirmação de que voltou.",
                          "Escale só se voltar a cair com frequência: pode ser a placa de rede, o cabo ou a porta do switch, e o N2 precisa investigar."),
           "f_rede_do_pc": ("A ligação deste computador com a rede tem um defeito além do cabo e do Wi-Fi: a porta da parede ou do switch, o endereço de rede ou a saída para a internet.",
                            "Tente outra tomada de rede ou outro cabo que você sabe que funciona. Não mude a configuração de rede por conta própria: reúna o que testou e escale.",
                            "Já conferi o básico e o problema está na ligação do seu computador com a rede. Vou passar para a equipe de rede com tudo o que testei, para você não precisar repetir.",
                            "Que só ela está afetada, desde quando, cabo e Wi-Fi conferidos, reinício feito e o resultado dos testes de endereço de rede e de ping (roteador, número e nome).",
                            "Escale para o N2 agora, com esses dados: depois dos testes básicos, o que resta é mexer na rede. Se ela tem um prazo, diga isso a ele."),
           "f_dns": ("Falha na tradução de nomes (DNS): o computador chega à internet, mas não consegue achar os sites pelo nome.",
                     "Limpe o cache de nomes do computador (ipconfig /flushdns), teste de novo e veja se ele pega as configurações de rede automáticas da empresa. Não troque o DNS da empresa por um público.",
                     "Achei: o seu computador está com dificuldade de encontrar os endereços dos sites. Vou limpar uma informação guardada nele e testar com você.",
                     "Ping pelo número respondeu e pelo nome não; cache de DNS limpo e o resultado do novo teste. Anote qual servidor de nomes o computador usa.",
                     "Escale para o N2 se continuar falhando depois de limpar o cache ou se outros computadores tiverem o mesmo defeito: o servidor de nomes da empresa pode estar com problema.")},
          (("Reinicie o roteador do setor agora mesmo",
            "Se o defeito é só do computador dela, reiniciar o roteador derruba quem está trabalhando. Primeiro descubra se é só dela ou de todos."),
           ("Reinstale o sistema ou o programa da placa de rede (driver)",
            "Reinstalar é o último recurso: demora, pode apagar arquivos dela e não adianta se o problema for o cabo ou a rede toda. Comece pelo mais simples."))),

    _caso("pc_lento", "🐢 Computador lento",
          "Um usuário reclama que o computador está muito lento: demora para abrir os programas e até para digitar. Ele diz que começou nesta semana.",
          {"p1": (1, "Pergunte desde quando está lento, se é em tudo ou em um programa só, e o que mudou",
                  "Quando começou e o que mudou (programa novo, atualização, queda de energia) apontam a causa. Saber se é tudo ou um programa só separa um defeito do computador de um defeito do programa.",
                  (("Só um programa está lento", "f_um_programa"), ("O computador inteiro está lento", "p2"))),
           "p2": (1, "Abra o gerenciador de tarefas e veja o que está usando mais processador, memória e disco",
                  "Mostra, com números, quem está pesando no computador, sem apagar nem instalar nada.",
                  (("Um programa ou processo usa quase tudo", "f_processo"), ("A memória está quase toda ocupada por muita coisa aberta", "p3"), ("Nada chama a atenção", "p4"))),
           "p3": (2, "Com o OK dele, peça para salvar o trabalho, fechar o que não usa e reiniciar o computador",
                  "Fechar o que sobra e reiniciar libera memória e é reversível. Pedir o OK e mandar salvar evita que ele perca o que está aberto.",
                  (("Ficou rápido de novo", "f_poucos_recursos"), ("Melhorou pouco ou nada", "p4"))),
           "p4": (2, "Veja quanto espaço livre tem no disco e mostre a ele o que mais ocupa, para ele decidir o que sai",
                  "Disco quase cheio deixa tudo lento. Os arquivos são dele: quem decide o que apagar é ele, e o suporte só mostra e ajuda.",
                  (("Pouco espaço livre", "f_disco_cheio"), ("Há bastante espaço livre", "p5"))),
           "p5": (2, "Peça a verificação de vírus ao antivírus da empresa, sem desligá-lo",
                  "Programa malicioso é uma causa comum de lentidão. O antivírus fica sempre ligado: você só pede a verificação.",
                  (("O antivírus achou uma ameaça", "f_virus"), ("Nada encontrado", "f_sem_causa")))},
          {"f_um_programa": ("O defeito é daquele programa (versão com problema, dados pesados ou serviço a que ele se liga), e não do computador.",
                             "Feche o programa por completo e abra de novo; teste em outro computador. Veja se há atualização liberada pela empresa. Não reinstale sem avisar.",
                             "O seu computador está bem; o problema parece ser só desse programa. Vou testar mais e, se precisar, falo com quem cuida dele.",
                             "Qual programa, desde quando, o que ele faz quando fica lento, se acontece em outro computador e o que foi testado.",
                             "Escale para o N2 (ou para o responsável pelo programa) se outros usuários têm o mesmo problema ou se continuar depois de fechar e abrir de novo."),
           "f_processo": ("Um programa ou processo está consumindo quase todo o processador, a memória ou o disco do computador.",
                          "Veja o nome. Se é uma verificação ou uma atualização em andamento, deixe terminar. Se é um programa dele, combine antes de fechá-lo, para ele salvar o trabalho. Se você não conhece, não finalize nem desinstale: anote o nome.",
                          "Achei o que está pesando no seu computador. Posso fechar esse programa? Salve o que estiver aberto antes.",
                          "Nome do processo e quanto ele usa (processador, memória e disco), o que foi feito e como o computador ficou depois.",
                          "Escale para o N2, e avise a segurança se o nome for desconhecido ou suspeito, quando você não souber o que é aquele processo."),
           "f_poucos_recursos": ("Muita coisa aberta ao mesmo tempo e o computador ligado há dias, até acabar a memória.",
                                 "Confirme com ele que a velocidade voltou e mostre como ver o que está aberto e como fechar o que não usa. Veja o que abre sozinho ao ligar e converse com ele antes de tirar algum.",
                                 "Havia muita coisa aberta e o computador estava há muito tempo sem reiniciar. Agora está leve: reinicie de vez em quando e feche o que não está usando.",
                                 "Sintoma, uso de memória antes, o que foi fechado, reinício e a confirmação dele de que melhorou.",
                                 "Não precisa escalar. Se voltar a ficar lento com poucos programas abertos, pode faltar memória na máquina: peça uma avaliação ao N2."),
           "f_disco_cheio": ("Disco quase cheio: o computador precisa de espaço livre para trabalhar e fica lento quando ele acaba.",
                             "Mostre a ele o que mais ocupa espaço e deixe que ele decida o que sai. Arquivos temporários do sistema podem ser limpos. Sugira guardar arquivos grandes no armazenamento da empresa. Nunca apague arquivos dele por conta própria.",
                             "O disco do seu computador está quase cheio e isso deixa tudo lento. Vamos ver juntos o que ocupa mais espaço, e você decide o que pode sair.",
                             "Espaço livre antes e depois, o que foi liberado (só com a autorização dele) e a orientação dada.",
                             "Escale para o N2 se, mesmo liberando o que ele aceitou, ainda faltar espaço: pode ser preciso um disco maior."),
           "f_virus": ("Programa malicioso no computador, que consome recursos e pode roubar dados.",
                       "Siga o procedimento de segurança da empresa: isole o computador (tire da rede) se ele mandar, não apague nada por conta própria e não desligue o antivírus.",
                       "O antivírus encontrou um problema no seu computador. Vamos deixá-lo parado por enquanto e a equipe de segurança vai cuidar. Não use para trabalho até eu avisar.",
                       "O nome da ameaça que o antivírus mostrou, a hora, o que o usuário estava fazendo, o que foi isolado e quem foi avisado.",
                       "Escale já para a segurança ou para o N2: vírus é incidente de segurança, não é conserto de lentidão."),
           "f_sem_causa": ("Nenhuma causa simples apareceu: o computador pode ser antigo, ter pouca memória ou estar com o disco desgastado.",
                           "Junte os números que você viu (memória, disco, processador e espaço livre) e peça ao N2 para avaliar a saúde do disco e a troca de peça. Não troque peça nem formate por conta própria.",
                           "Fiz os testes básicos e não achei uma causa simples. Vou passar o seu caso, com tudo o que testei, para a equipe avaliar se o computador precisa de uma melhoria.",
                           "Tudo o que foi testado (reinício, programas fechados, disco e vírus) e os números do gerenciador de tarefas, para o N2 não repetir.",
                           "Escale para o N2 com esses dados. Em computador muito antigo, a recomendação costuma ser trocar o disco, aumentar a memória ou trocar o equipamento.")},
          (("Formate o computador para ele ficar como novo",
            "Formatar apaga o que o usuário tem e leva horas. É o último recurso, só com cópia dos arquivos e com o usuário ciente."),
           ("Instale um programa de limpeza que promete acelerar",
            "Esses programas prometem muito, podem apagar coisas importantes e trazer riscos. Descubra a causa antes e só instale o que a empresa aprova."))),

    _caso("impressora", "🖨 Impressora não imprime",
          "Uma colega do comercial manda um documento para a impressora do setor e nada sai. Ela já tentou três vezes e precisa do papel para uma reunião.",
          {"p1": (1, "Pergunte se a impressora mostra algum erro ou luz de alerta e se os colegas conseguem imprimir",
                  "Saber se o defeito é da impressora (sem papel, papel preso, toner), do computador dela ou da rede decide todo o atendimento, e é só uma pergunta.",
                  (("A impressora mostra um erro ou luz de alerta", "f_fisico"), ("Sem erro, e os colegas imprimem; só ela não", "p2"),
                   ("Sem erro, mas ninguém consegue imprimir", "p3"))),
           "p2": (1, "Olhe no computador dela qual impressora está escolhida e se há documentos parados na fila",
                  "Impressora errada, pausada ou offline e fila travada são as causas mais comuns quando só um computador falha. Olhar não muda nada.",
                  (("Impressora errada, pausada ou offline", "f_escolha"), ("Há documentos parados na fila", "p4"), ("Impressora certa e fila vazia", "p5"))),
           "p3": (2, "Desligue a impressora, espere uns 30 segundos, ligue de novo e imprima a página de teste pelo painel dela",
                  "Desligar e ligar resolve muita trava e é seguro. A página de teste pelo painel mostra se a impressora em si funciona, sem depender do computador nem da rede.",
                  (("Voltou a imprimir", "f_reinicio_impressora"), ("Continua sem imprimir, ou só a página de teste sai", "f_escalar_impressora"))),
           "p4": (2, "Avise a colega e, com o OK dela, cancele os documentos parados e mande uma página de teste",
                  "Fila travada é uma causa comum. Pedir o OK evita apagar um documento que ela ainda quer, e a página de teste mostra se destravou.",
                  (("A página de teste saiu", "f_fila"), ("A fila trava de novo ou não limpa", "p5"))),
           "p5": (3, "Com o aviso a ela, reinicie o serviço de impressão do computador e, se precisar, reinstale o driver pelo canal da empresa",
                  "Só aqui se mexe no software do computador, depois de descartar o que é mais simples. O aviso evita surpresa se algo parar por um instante.",
                  (("Voltou a imprimir", "f_driver"), ("Continua sem imprimir", "f_escalar_impressora")))},
          {"f_fisico": ("A impressora está com um problema físico simples: sem papel, papel preso, toner ou cartucho no fim, tampa aberta.",
                        "Siga o aviso do visor: ponha papel, tire o papel preso com cuidado (sem puxar com força) ou avise quem cuida dos suprimentos. Depois mande uma página de teste.",
                        "A impressora está avisando que falta papel ou toner, ou que o papel prendeu. Vou resolver ou avisar quem cuida disso, e depois imprimimos uma página de teste.",
                        "Mensagem ou luz que a impressora mostrava, o que foi feito (papel, toner, tampa) e a página de teste impressa.",
                        "Escale para o N2 (ou para o fornecedor da impressora) se o papel prender sempre ou se o erro continuar depois de seguir o aviso do visor."),
           "f_escolha": ("O computador dela está mandando para a impressora errada, ou a impressora aparece pausada ou offline.",
                         "Escolha a impressora certa do setor (e deixe como padrão, com o OK dela). Se estiver offline, reconecte pelo menu da impressora. Mande uma página de teste.",
                         "O seu computador estava mandando para a impressora errada (ou ela aparecia desligada na tela). Já ajustei; vamos imprimir um teste.",
                         "Impressora que estava escolhida, o estado dela (pausada ou offline), o ajuste feito e a página de teste.",
                         "Não precisa escalar. Se a impressora do setor sumir da lista ou voltar a ficar offline com frequência, escale para o N2 olhar o servidor de impressão."),
           "f_reinicio_impressora": ("A impressora tinha travado e voltou ao ligar de novo, o que é comum depois de muitos dias ligada.",
                                     "Imprima o documento dela para confirmar. Se acontecer de novo, anote a frequência: pode ser falta de atualização ou defeito da impressora.",
                                     "A impressora tinha travado. Ao desligar e ligar de novo, voltou a funcionar. Pode mandar o documento.",
                                     "Que ninguém conseguia imprimir, sem erro no visor, o desliga e liga feito, a página de teste e a confirmação do documento.",
                                     "Escale só se voltar a travar com frequência: o N2 ou o fornecedor pode atualizar ou trocar a impressora."),
           "f_fila": ("Fila de impressão travada por um documento com problema.",
                      "Peça para ela mandar o documento de novo, uma vez só, e confira se saiu. Se um arquivo específico trava a fila, tente salvá-lo em outro formato (PDF) e imprimir.",
                      "Tinha um documento travado na fila e isso parava os outros. Já limpei, com o seu OK. Mande de novo, uma vez só.",
                      "Quantos documentos estavam na fila e que a usuária autorizou cancelar; a página de teste e a confirmação de que o documento saiu.",
                      "Não precisa escalar. Se a fila voltar a travar sempre com o mesmo tipo de arquivo, escale para o N2 olhar o driver."),
           "f_driver": ("O serviço de impressão do computador ou o driver (o programa da impressora) estava com defeito.",
                        "Confirme que o documento saiu e que as outras impressões funcionam. Se reinstalou o driver, use só o da empresa ou do fabricante, pelo canal aprovado, e anote qual.",
                        "O programa que conversa com a impressora estava com defeito. Reiniciei e agora está funcionando. Vamos imprimir o seu documento.",
                        "O que foi feito (serviço reiniciado ou driver reinstalado, e qual), a página de teste e a confirmação dela.",
                        "Escale para o N2 se o defeito voltar depois de alguns dias: o driver da empresa pode precisar ser trocado em todos os computadores."),
           "f_escalar_impressora": ("A impressora, a ligação dela com a rede ou o servidor de impressão está com defeito, algo que o N1 não resolve só com testes simples.",
                                    "Junte o que você testou e não mexa em mais nada. Se a impressora está com erro estranho, deixe um aviso de fora de uso nela.",
                                    "Fiz os testes básicos e o problema é maior do que consigo resolver aqui. Vou passar para a equipe com tudo o que testei. Enquanto isso, posso indicar outra impressora para você usar hoje.",
                                    "Quem não consegue imprimir (só ela ou todos), erro do visor, o desliga e liga feito, a página de teste pelo painel (saiu ou não), serviço reiniciado e a hora.",
                                    "Escale para o N2 agora: ele cuida da rede, do servidor de impressão ou do chamado ao fornecedor. Se ela tem um prazo, diga isso a ele.")},
          (("Reinstale o driver da impressora no computador dela",
            "Pode ser preciso mais tarde, mas só depois de saber que o defeito é só do computador dela. Antes, veja se a impressora mostra erro e se os colegas imprimem."),
           ("Mande o documento de novo, várias vezes",
            "Cada tentativa vai para a fila e, quando ela destravar, tudo imprime de uma vez. Entenda por que parou antes de mandar de novo."))),

    _caso("senha", "🔑 Senha esquecida ou conta bloqueada",
          "Um usuário liga com pressa: não consegue entrar no computador. Diz que esqueceu a senha ou que a conta bloqueou, e pede que você “coloque qualquer senha, só para eu entrar”.",
          {"p1": (1, "Confirme quem é a pessoa pelo procedimento da empresa, antes de mexer na conta",
                  "Quem liga pode não ser o dono da conta. Confirmar a identidade pelo procedimento oficial protege a pessoa e a empresa e vem antes de qualquer ação. Nunca peça a senha.",
                  (("Identidade confirmada", "p2"), ("Não consegui confirmar quem é", "f_sem_identidade"))),
           "p2": (1, "Pergunte a mensagem exata que aparece na tela e o que ele tentou, sem pedir a senha",
                  "A mensagem diz se é senha incorreta, conta bloqueada ou senha vencida, e cada uma tem um caminho. Pedir o que ele viu é seguro; pedir a senha nunca é.",
                  (("Diz que a senha está incorreta", "p3"), ("Diz que a conta está bloqueada", "p4"), ("Diz que a senha venceu e precisa ser trocada", "f_senha_vencida"))),
           "p3": (2, "Peça para ele tentar de novo, devagar, conferindo o Caps Lock e o idioma do teclado",
                  "Tecla de maiúsculas ligada ou teclado em outro idioma é a causa mais comum. Ele digita; você não vê nem anota a senha.",
                  (("Entrou", "f_digitacao"), ("Continua dizendo que a senha está incorreta", "p4"))),
           "p4": (2, "Veja no cadastro de usuários da empresa se a conta está bloqueada e por quê",
                  "O cadastro mostra se o bloqueio veio de muitas tentativas erradas e de onde elas vieram. Isso separa um simples esquecimento de uma tentativa de invasão.",
                  (("Bloqueada por tentativas erradas dele mesmo", "p5"), ("Tentativas de um lugar ou aparelho que ele não reconhece", "f_suspeita"))),
           "p5": (3, "Com a identidade confirmada, desbloqueie a conta e defina uma senha temporária, pelo meio que a empresa define, para ele trocar no primeiro acesso",
                  "Assim ninguém do suporte conhece a senha definitiva. A temporária vale uma vez e chega só a ele, pelo meio que o procedimento permite.",
                  (("Ele entrou e criou a senha dele", "f_resolvido_senha"), ("Continua sem conseguir entrar", "f_nao_entra")))},
          {"f_sem_identidade": ("Não foi possível confirmar quem é a pessoa: pode ser alguém tentando entrar na conta de outra pessoa.",
                                "Não desbloqueie nem troque nada. Explique com educação o caminho oficial (por exemplo, pedir pelo gestor ou ir ao suporte com documento) e não abra exceção por pressa.",
                                "Entendo a pressa, mas preciso confirmar a sua identidade para proteger a sua conta. Posso te orientar a fazer isso pelo caminho oficial.",
                                "Que alguém pediu acesso à conta, que a identidade não foi confirmada, a hora e o que foi orientado. Nenhuma senha.",
                                "Avise a segurança ou o N2 se o pedido parecer golpe (muita pressa, pressão, dados que não batem). Se for só falta de documento, oriente e encerre."),
           "f_senha_vencida": ("A senha venceu, o que é regra da empresa e acontece de tempos em tempos.",
                               "Oriente a trocar pela tela ou pelo portal que a empresa indica, com uma senha nova e forte. Você não escolhe nem anota a senha dele.",
                               "A sua senha venceu, o que é uma regra de segurança normal. Vou te guiar para criar uma nova, que só você vai saber.",
                               "Que a senha estava vencida, que ele criou uma nova pelo caminho oficial e que conseguiu entrar. Sem a senha.",
                               "Não precisa escalar. Escale só se ele não conseguir trocar pelo portal ou se a conta continuar sem acesso."),
           "f_digitacao": ("Digitação errada: Caps Lock ligado ou teclado em outro idioma.",
                           "Confirme que ele entrou e mostre como ver se o Caps Lock está ligado. Se a empresa tem portal de troca de senha, ofereça.",
                           "Era só a tecla de maiúsculas ligada (ou o teclado em outro idioma). Agora você já entrou.",
                           "A causa (digitação), que ele entrou e que nada foi alterado na conta.",
                           "Não precisa escalar."),
           "f_suspeita": ("Pode haver alguém tentando invadir a conta: as tentativas erradas não vieram dele.",
                          "Não desbloqueie ainda. Avise a segurança e siga o procedimento de incidente. A troca de senha segura vem junto com a segurança.",
                          "O bloqueio pode ter sido causado por alguém que não é você, tentando entrar na sua conta. Vou avisar a equipe de segurança, e eles vão te orientar a trocar a senha com segurança.",
                          "As tentativas que não são dele (horário e de onde vieram, segundo o cadastro), que a conta ficou bloqueada e quem foi avisado.",
                          "Escale agora para a segurança ou para o N2: bloqueio que o dono não explica é suspeita de ataque."),
           "f_resolvido_senha": ("Esquecimento da senha, com a conta bloqueada por tentativas erradas.",
                                 "Confirme que ele abre o computador e os sistemas. Explique que a senha temporária vale só no primeiro acesso e dê a dica de uma frase longa, fácil de lembrar e difícil de adivinhar.",
                                 "Já desbloqueei. Entre com a senha temporária e o sistema vai pedir a sua senha nova: escolha uma que só você saiba e não repita em outros lugares.",
                                 "Conta desbloqueada com a identidade confirmada, senha temporária enviada pelo meio da empresa, troca no primeiro acesso e a confirmação dele. Nunca a senha.",
                                 "Não precisa escalar. Se o bloqueio se repetir sem motivo, avise a segurança."),
           "f_nao_entra": ("Algo além da senha impede o acesso: a conta pode estar desativada, o computador sem ligação com o servidor de contas ou um problema no cadastro.",
                           "Não repita o desbloqueio várias vezes. Anote a mensagem exata e o que já foi feito e passe adiante.",
                           "Já fiz o que estava ao meu alcance e você ainda não conseguiu entrar. Vou passar o seu caso para a equipe com tudo o que fiz, para você não precisar repetir.",
                           "A mensagem exata que ele vê, que o desbloqueio e a senha temporária foram feitos (nunca a senha em si), o que ele tentou e a hora.",
                           "Escale para o N2 (acesso e contas): pode ser conta desativada, falha de ligação com o servidor de contas ou outra regra.")},
          (("Troque a senha na hora, porque pela voz parece ser ele mesmo",
            "Reconhecer a voz não prova nada: golpistas se passam por funcionários para ganhar acesso. Sempre confirme a identidade pelo procedimento da empresa."),
           ("Peça a senha antiga para conferir se ele é o dono da conta",
            "O suporte nunca pede a senha de ninguém. Pedir acostuma o usuário a entregá-la e ajuda quem aplica golpe."))),

    _caso("email", "✉ E-mail não envia ou não chega",
          "Um vendedor diz que o e-mail dele não funciona: uma proposta não sai, ou o cliente garante que nunca recebeu. Ele precisa enviar ainda hoje.",
          {"p1": (1, "Pergunte o que acontece: se aparece erro, se a mensagem fica parada e se o cliente não recebeu",
                  "O erro exato e o que ainda funciona (receber, por exemplo) mostram se o problema é de conexão, de conta, de anexo ou do destinatário. Pergunte, não chute.",
                  (("A mensagem não sai (erro ou parada na caixa de saída)", "p2"), ("A mensagem sai sem erro, mas o cliente não recebeu", "p3"))),
           "p2": (1, "Leia o erro com ele e veja o tamanho do anexo e se o endereço do cliente está escrito certo",
                  "Anexo grande demais e endereço errado são as causas mais comuns de mensagem que não sai, e dá para ver sem mudar nada.",
                  (("O anexo é grande demais", "f_anexo"), ("O aviso fala de endereço errado ou inexistente", "f_devolvida"), ("O erro fala de conexão, conta ou senha", "p4"))),
           "p3": (1, "Veja se a mensagem está em Enviados e peça que o cliente procure no lixo eletrônico (spam)",
                  "Mensagem em Enviados saiu do computador, e o filtro de spam do cliente é uma causa comum. A conferência é rápida e não muda nada.",
                  (("Está em Enviados e o cliente achou no spam", "f_spam"), ("Está em Enviados e o cliente não achou em lugar nenhum", "p5"), ("Não está em Enviados", "p2"))),
           "p4": (2, "Peça para ele entrar no webmail pelo navegador (ele digita a senha; você não vê) e testar o envio de lá",
                  "Se o webmail funciona, a conta está boa e o defeito é do programa de e-mail do computador. Se não, o problema é de conta, de senha ou de rede.",
                  (("Entra no webmail e envia normalmente", "f_programa"), ("Não entra no webmail, ou pede senha de novo", "f_conta_ou_rede"))),
           "p5": (2, "Procure na caixa de entrada dele um aviso de mensagem devolvida e leia o motivo",
                  "Quando o servidor do cliente recusa a mensagem, costuma voltar um aviso dizendo por quê (caixa cheia, endereço inexistente, bloqueio).",
                  (("Voltou um aviso de mensagem devolvida", "f_devolvida"), ("Não voltou aviso nenhum", "f_escalar_entrega")))},
          {"f_anexo": ("O anexo passa do tamanho que o servidor de e-mail aceita.",
                       "Sugira compactar o arquivo ou enviá-lo por link do armazenamento aprovado pela empresa. Não aumente o limite do servidor nem mande por e-mail pessoal.",
                       "O arquivo é grande demais para o e-mail. Vamos compactar ou mandar por um link seguro da empresa; eu te mostro como.",
                       "O erro exato, o tamanho do anexo, o que foi sugerido e a confirmação de que a mensagem saiu.",
                       "Não precisa escalar. Se ele precisa mandar arquivos grandes sempre, peça ao N2 que avalie uma ferramenta da empresa para isso."),
           "f_devolvida": ("A mensagem foi recusada ou devolvida: endereço escrito errado ou que não existe mais, caixa do cliente cheia ou bloqueio do lado dele.",
                           "Leia o motivo no aviso. Se for erro de digitação, corrija e reenvie. Se for caixa cheia ou bloqueio do cliente, peça que o vendedor fale com ele por outro meio, como o telefone. Não tente contornar o bloqueio.",
                           "A mensagem voltou com um aviso que explica o motivo: endereço errado, caixa cheia ou bloqueio do lado do cliente. Vamos corrigir o que for do nosso lado e, se não for, avise o cliente por outro meio.",
                           "O motivo que o aviso deu, a hora do envio, o que foi corrigido e o que foi orientado ao vendedor.",
                           "Escale para o N2 se o aviso falar de bloqueio da empresa (por exemplo, o nosso domínio na lista de bloqueio do cliente) ou de erro de configuração."),
           "f_programa": ("O defeito é do programa de e-mail do computador (perfil ou configuração), já que o webmail funciona.",
                          "Use o webmail por enquanto, para ele enviar a proposta. Reiniciar o programa e o computador pode resolver. Só mexa na configuração com o OK dele, sem apagar a conta nem as mensagens guardadas só no computador.",
                          "A sua conta está boa; o problema é no programa de e-mail do seu computador. Por agora, envie a proposta pelo webmail. Vou ver como arrumar o programa.",
                          "Webmail funciona e o programa não envia, a mensagem de erro, a solução temporária usada e o que foi tentado no programa.",
                          "Escale para o N2 se reiniciar o programa e o computador não resolver: pode ser preciso recriar o perfil, com cópia das mensagens antes."),
           "f_conta_ou_rede": ("Problema de acesso à conta (senha vencida ou conta bloqueada) ou de conexão com a internet.",
                               "Se aparece senha incorreta ou conta bloqueada, siga o caso de senha esquecida ou conta bloqueada. Se nem abre a página, siga o caso de computador sem internet.",
                               "O e-mail não sai porque o acesso à sua conta ou à internet está com problema. Vou resolver esse primeiro; depois o e-mail volta.",
                               "Que o webmail não abre ou pede o acesso de novo, o que foi observado e para qual caso (conta bloqueada ou internet) o atendimento seguiu. Nunca a senha.",
                               "Escale conforme o outro caso: o N2 só entra se a conta ou a rede não forem resolvidas pelos passos de senha e de internet."),
           "f_spam": ("O filtro de spam do cliente recebeu a mensagem e a mandou para o lixo eletrônico.",
                      "Peça ao cliente que marque a mensagem como “não é spam” e adicione o endereço do vendedor aos contatos. Oriente o vendedor sobre assuntos e anexos que parecem spam.",
                      "Boa notícia: o e-mail chegou, só caiu no lixo eletrônico do cliente. Peça a ele que marque como “não é spam”.",
                      "Mensagem em Enviados, o cliente achou no spam e a orientação dada ao vendedor.",
                      "Não precisa escalar. Se acontecer com muitos clientes, escale para o N2 ver se os e-mails da empresa estão sendo marcados como spam."),
           "f_escalar_entrega": ("A mensagem saiu e não chegou, sem nenhum aviso: pode ter sido bloqueada no caminho ou no destino.",
                                 "Anote a hora, o endereço e o assunto exatos e peça ao N2 para rastrear a mensagem. Evite reenviar muitas vezes.",
                                 "A mensagem saiu do seu computador, mas não consigo ver o que aconteceu depois. Vou pedir para a equipe rastrear. Se for urgente, avise o cliente por telefone.",
                                 "Data, hora, assunto e destinatário da mensagem, que ela está em Enviados, que o cliente não achou no spam e que não voltou aviso.",
                                 "Escale para o N2 (e-mail): só ele consegue rastrear a mensagem nos servidores.")},
          (("Apague a conta de e-mail e crie de novo",
            "Recriar a conta pode apagar mensagens guardadas só no computador e demora. Descubra o motivo antes: costuma ser algo simples."),
           ("Avise que o servidor de e-mail caiu e peça para esperar",
            "Dizer que o servidor caiu sem conferir é chute. Se o defeito for só dele, ele fica esperando à toa."))),

    _caso("wifi", "📶 Wi-Fi cai toda hora",
          "Uma usuária de notebook diz que o Wi-Fi cai toda hora: a conexão some por alguns segundos e volta, principalmente nas reuniões por vídeo.",
          {"p1": (1, "Pergunte onde e quando cai: em qualquer lugar ou só num canto, e se os colegas também sofrem",
                  "Quem cai sozinho, em qualquer lugar, aponta o notebook; vários na mesma sala apontam o sinal ou o ponto de acesso. A pergunta não custa nada.",
                  (("Cai só num canto, longe do ponto de acesso", "f_sinal_fraco"), ("Vários colegas caem no mesmo lugar e na mesma hora", "f_escalar_rede_wifi"),
                   ("Só com ela, em vários lugares", "p2"))),
           "p2": (1, "Veja a qual rede o notebook está conectado e quanto sinal ele tem",
                  "Rede errada (de outro andar, de visitantes ou do celular) ou sinal fraco derrubam a conexão. Ver não muda nada.",
                  (("Está numa rede errada ou com sinal fraco", "f_rede_errada"), ("Rede certa e sinal bom", "p3"))),
           "p3": (2, "Peça para desligar e ligar o Wi-Fi e reiniciar o notebook",
                  "É simples, reversível e resolve muita conexão instável. Mande salvar o trabalho antes de reiniciar.",
                  (("Estabilizou", "f_reinicio_wifi"), ("Continua caindo", "p4"))),
           "p4": (2, "Teste outro aparelho da empresa, como um celular, no mesmo lugar onde ela perde a conexão",
                  "Se o outro aparelho também cai ali, o problema é o lugar ou o ponto de acesso. Se ele fica bem, o problema é o notebook dela.",
                  (("O outro aparelho também cai ali", "f_escalar_rede_wifi"), ("O outro aparelho fica bem", "p5"))),
           "p5": (3, "Com o OK dela, atualize o driver da placa de Wi-Fi pelo canal da empresa e tire a economia de energia do adaptador",
                  "Driver antigo e economia de energia do adaptador são causas comuns de queda só no notebook. É uma mudança no sistema, por isso o OK e o canal oficial.",
                  (("Parou de cair", "f_driver_wifi"), ("Continua caindo", "f_escalar_notebook")))},
          {"f_sinal_fraco": ("Sinal fraco naquele canto: ele fica longe do ponto de acesso, ou há parede e equipamentos no caminho.",
                             "Sugira trabalhar mais perto do ponto de acesso ou usar cabo de rede, se houver. Não compre nem instale repetidor de sinal por conta própria.",
                             "O sinal do Wi-Fi é fraco nesse canto, por isso cai. Se puder, sente mais perto de um ponto de acesso ou use o cabo. Vou avisar a equipe de rede.",
                             "O lugar onde cai, que fora dele funciona e que o sinal é fraco, e a orientação dada.",
                             "Avise o N2 (rede) se mais pessoas trabalham nesse canto: pode ser preciso reforçar o sinal."),
           "f_escalar_rede_wifi": ("O ponto de acesso, o canal ou a quantidade de aparelhos naquele lugar está com problema, e não o notebook dela.",
                                   "Não mude nada no notebook. Junte onde, quando e quem sofre, e peça ao N2 (rede) para olhar o ponto de acesso.",
                                   "O problema parece estar no Wi-Fi daquele lugar e não só no seu notebook. Vou passar para a equipe de rede com os detalhes.",
                                   "Os lugares e horários das quedas, quantas pessoas e aparelhos foram afetados e o teste com outro aparelho, se foi feito.",
                                   "Escale para o N2 (rede): só ele cuida do ponto de acesso."),
           "f_rede_errada": ("O notebook está conectado a uma rede errada ou fraca (de outro andar, de visitantes ou do celular).",
                             "Conecte na rede certa da empresa (e esqueça a errada, se o notebook se conectar a ela sozinho). Se o sinal for fraco, peça que ela chegue mais perto do ponto de acesso.",
                             "O seu notebook estava numa rede errada ou fraca. Conectei na certa; a conexão deve ficar estável agora.",
                             "A rede em que estava, a rede certa, o sinal antes e depois e o que foi ajustado.",
                             "Não precisa escalar. Se o notebook voltar a trocar de rede sozinho, o N2 pode ajustar a prioridade das redes."),
           "f_reinicio_wifi": ("Adaptador de Wi-Fi ou conexão travados no notebook, o que é comum depois de dias ligado ou de suspender muitas vezes.",
                               "Acompanhe por um tempo (peça que ela avise se cair de novo) e oriente a reiniciar o notebook de vez em quando.",
                               "A conexão do notebook tinha travado. Reiniciei e ficou estável. Se cair de novo hoje, me avise para eu investigar mais.",
                               "Queda só com o notebook dela, rede e sinal normais, Wi-Fi e notebook reiniciados e que estabilizou.",
                               "Escale só se voltar a cair: o N2 pode olhar o driver e a placa."),
           "f_driver_wifi": ("Driver da placa de Wi-Fi antigo, ou economia de energia do adaptador desligando a conexão.",
                             "Confirme que ela fica uns 30 minutos sem queda, ou numa reunião. Avise que a bateria pode durar um pouco menos. Anote a versão do driver.",
                             "Atualizei o programa da placa de Wi-Fi e tirei a economia de energia dela. A bateria pode durar um pouco menos, mas a conexão não deve cair.",
                             "A versão do driver antes e depois, a economia de energia desligada e a confirmação de que parou de cair.",
                             "Não precisa escalar. Se outros notebooks do mesmo modelo caírem, avise o N2: o driver da empresa pode precisar ser trocado para todos."),
           "f_escalar_notebook": ("Defeito no notebook (placa de Wi-Fi, antena ou sistema), já que outros aparelhos ficam bem no mesmo lugar.",
                                  "Junte tudo o que testou e não troque peça nem reinstale o sistema. Se ela está parada, ofereça um notebook de reserva, se a empresa tiver.",
                                  "Fiz os testes básicos e o problema parece ser do seu notebook. Vou passar para a equipe técnica avaliar e, se precisar, trocar uma peça.",
                                  "O que foi testado (rede, reinício, outro aparelho no mesmo lugar, driver atualizado) e que continua caindo.",
                                  "Escale para o N2 (hardware): a placa de Wi-Fi ou a antena podem precisar de troca.")},
          (("Troque a placa de Wi-Fi do notebook por uma nova",
            "Trocar peça sem diagnóstico gasta dinheiro e tempo. A queda costuma ser do lugar, da rede escolhida ou de uma configuração, e dá para testar antes."),
           ("Reinstale o sistema do notebook",
            "Reinstalar apaga arquivos dela e leva horas. É o último recurso, e só depois de testar o lugar, a rede e outro aparelho."))),

    _caso("tela_azul", "🟦 Tela azul e reinício sozinho",
          "O computador de um usuário da contabilidade mostrou uma tela azul com um erro e reiniciou sozinho. Já aconteceu mais de uma vez hoje, e ele perdeu parte do que não tinha salvo.",
          {"p1": (1, "Anote o código da tela azul e pergunte o que mudou antes: programa novo, atualização ou peça",
                  "O código e o que mudou são as melhores pistas. Sem eles, qualquer conserto é adivinhação.",
                  (("Começou depois de uma mudança (programa, driver ou atualização)", "p4"), ("Ele não sabe de nenhuma mudança", "p2"))),
           "p2": (2, "Reinicie e olhe o calor: ventilador barulhento, ar quente, poeira ou computador num lugar abafado",
                  "Calor demais derruba o computador e dá para ver sem abrir nada. Reiniciar mostra se ele volta ao normal.",
                  (("Esquenta muito, faz barulho ou tem muita poeira", "f_calor"), ("Temperatura e barulho normais", "p3"))),
           "p3": (2, "Rode o teste de memória e do disco do sistema (ele vai reiniciar: avise e peça para salvar tudo antes)",
                  "Memória e disco com defeito são causas comuns de tela azul, e o próprio sistema oferece testes seguros, que não apagam nada.",
                  (("O teste aponta erro de memória ou de disco", "f_hardware"), ("O teste não aponta erro", "p4"))),
           "p4": (3, "Com o OK dele, desfaça só a mudança mais recente (programa novo, driver ou atualização) e teste",
                  "Desfazer uma mudança por vez mostra qual foi a causa. Por isso vem depois dos testes simples, quando não há pista forte, e pede o OK. Os arquivos dele não são apagados.",
                  (("Parou de dar tela azul", "f_mudanca"), ("Continua dando tela azul", "f_escalar_tela_azul")))},
          {"f_calor": ("Superaquecimento: ventilador com problema, poeira acumulada ou computador em lugar sem ventilação.",
                       "Mude o computador para um lugar arejado, sem tapar as entradas de ar. Limpar por dentro ou trocar a pasta térmica só se for do seu procedimento; senão, peça ao N2.",
                       "O computador está esquentando demais e desliga para se proteger. Vamos deixá-lo num lugar mais arejado e, se precisar, a equipe técnica faz a limpeza.",
                       "O código da tela azul, os sinais de calor (barulho, ar quente, poeira), onde o computador fica e o que foi feito.",
                       "Escale para o N2 (hardware) quando for preciso abrir o computador para limpar ou trocar o ventilador."),
           "f_hardware": ("Peça com defeito, provavelmente a memória ou o disco, segundo o teste do sistema.",
                          "Peça ao usuário para guardar o que puder na rede da empresa, se o computador ainda ligar, e não reinstale nada. Não troque peça por conta própria: peça ao N2 para confirmar o defeito.",
                          "O teste mostrou um problema numa peça do computador. Vou passar para a equipe técnica trocar. Enquanto isso, salve o que for importante e evite usar muito o computador.",
                          "O resultado do teste (memória ou disco), o código da tela azul, quantas vezes aconteceu e a orientação de salvar os arquivos.",
                          "Escale para o N2 (hardware) com o resultado do teste: ele troca a peça e, se o disco estiver falhando, cuida da cópia dos dados."),
           "f_mudanca": ("A última mudança (programa novo, driver ou atualização) não combina com este computador e causava a tela azul.",
                         "Deixe o usuário trabalhar uma parte do dia e confirme que a tela azul não voltou. Anote qual mudança foi desfeita e peça ao N2 uma versão estável.",
                         "A causa parece ter sido a mudança mais recente no computador. Desfiz e ele ficou estável. Salve com frequência e me avise se voltar.",
                         "O código do erro, o que foi desfeito (programa, driver ou atualização) e que a tela azul parou, com data e hora.",
                         "Avise o N2 se a mudança for algo de que a empresa precisa (como um driver de segurança): ele procura uma versão compatível."),
           "f_escalar_tela_azul": ("A causa ainda não apareceu: pode ser peça, driver ou sistema com defeito mais fundo.",
                                   "Se ainda não fez, olhe o calor e rode o teste de memória e de disco antes de passar adiante. Não reinstale o sistema nem troque peça por conta própria. Junte o código, o que foi testado e as datas.",
                                   "Fiz os testes básicos e a causa ainda não apareceu. Vou passar para a equipe técnica com tudo o que testei. Salve o seu trabalho com frequência até lá.",
                                   "Os códigos de erro, quando acontece, o que foi testado (calor, memória, disco), a mudança desfeita sem efeito e que a tela azul continuou.",
                                   "Escale para o N2 agora: tela azul que continua depois dos testes simples pede análise do arquivo de erro e das peças.")},
          (("Reinstale o sistema operacional logo",
            "Tela azul tem várias causas (driver, memória, disco, calor). Reinstalar sem achar a causa pode repetir o problema e ainda apagar o trabalho dele."),
           ("Ignore: se reiniciou sozinho, o problema já passou",
            "Se aconteceu mais de uma vez, vai acontecer de novo e ele pode perder mais trabalho. Investigue e oriente a salvar com frequência."))),

    _caso("programa", "🧩 Programa não abre",
          "Uma usuária do financeiro clica no programa que usa todo dia e ele não abre: fica carregando um instante e fecha, ou aparece uma mensagem de erro. Ela precisa dele ainda hoje.",
          {"p1": (1, "Pergunte qual é o programa, a mensagem exata e se ele abre no computador de um colega",
                  "Se os colegas também não abrem, o defeito é do programa ou do servidor dele, e não do computador dela. A mensagem exata ajuda a achar a causa.",
                  (("Os colegas também não conseguem abrir", "f_servico"), ("Só no computador dela", "p2"))),
           "p2": (1, "Leia a mensagem com ela: fala de acesso, licença ou permissão? Ou o programa já estava aberto, escondido?",
                  "Se o erro diz que falta acesso ou licença, o computador está bom e o que falta é permissão. Um programa travado em segundo plano também impede de abrir de novo.",
                  (("A mensagem fala de licença, acesso ou permissão", "f_acesso"), ("Sem mensagem clara, ou o programa travou aberto", "p3"))),
           "p3": (2, "Com o aviso a ela, feche o programa de vez e reinicie o computador; depois tente abrir de novo",
                  "Programa travado em segundo plano impede abrir de novo, e reiniciar resolve sem apagar nada. Avise para ela salvar o que tem aberto.",
                  (("Abriu normalmente", "f_travado"), ("Continua sem abrir", "p4"))),
           "p4": (2, "Veja se há espaço livre no disco e se existem atualizações do sistema ou do programa pendentes",
                  "Disco cheio e atualização pela metade impedem muitos programas de abrir, e são fáceis de ver.",
                  (("Falta espaço ou há atualização pendente", "f_espaco_ou_atualizacao"), ("Espaço e atualizações em dia", "p5"))),
           "p5": (3, "Com o OK dela, use a opção de reparar o programa; se não houver, reinstale pelo canal da empresa",
                  "Reparar ou reinstalar é uma mudança maior e vem por último. Antes, confirme que os arquivos dela ficam fora do programa e que ela autoriza.",
                  (("Abriu depois de reparar", "f_reparado"), ("Continua sem abrir", "f_escalar_programa")))},
          {"f_servico": ("O programa ou o serviço dele (servidor, banco de dados, licença da empresa) está com problema, e não o computador dela.",
                         "Não mexa no computador dela. Veja se há aviso de manutenção ou chamados parecidos e junte os colegas afetados no mesmo chamado.",
                         "O problema não é só do seu computador: o programa está com defeito para mais gente. Já estou avisando a equipe responsável e te aviso quando tiver uma previsão.",
                         "O programa, a mensagem de erro, quantas pessoas foram afetadas, desde que horas e se abre ou não em outro computador.",
                         "Escale já para o N2 (ou para o responsável pelo sistema), com prioridade: sistema da empresa parado afeta muita gente."),
           "f_acesso": ("Falta de licença, de permissão ou de acesso da usuária ao programa, e não defeito no computador.",
                        "Não dê acesso por conta própria. Oriente o pedido pelo caminho oficial (o gestor pede o acesso pelo sistema de chamados) e abra o pedido com ela.",
                        "O seu computador está bem; o programa não abre porque falta uma permissão. Vou abrir o pedido de acesso, e o seu gestor precisa aprovar. Sai mais rápido se ele aprovar hoje.",
                        "A mensagem de acesso ou de licença, o programa, o pedido aberto e quem precisa aprovar.",
                        "Escale para quem concede o acesso (N2 ou o dono do sistema) depois da aprovação do gestor. O N1 não pode dar permissão."),
           "f_travado": ("O programa tinha ficado travado em segundo plano e impedia de abrir de novo.",
                         "Confirme que ela consegue trabalhar e oriente a fechar o programa pelo botão de sair, e não só pelo X, se ele tiver essa opção. Se travar de novo, anote quando.",
                         "O programa estava travado, escondido, e por isso não abria. Fechei e agora abre. Se acontecer de novo, me avise.",
                         "O programa travado em segundo plano, fechado, computador reiniciado, abriu e a confirmação dela.",
                         "Escale só se o travamento se repetir: o N2 pode ver se há um erro no programa."),
           "f_espaco_ou_atualizacao": ("Falta de espaço no disco ou atualização pendente impedindo o programa de abrir.",
                                       "Se for espaço: mostre a ela o que ocupa e deixe que ela decida o que sai. Se for atualização: deixe terminar e reinicie o computador. Teste abrir o programa.",
                                       "O programa não abria porque faltava espaço no disco (ou uma atualização estava pela metade). Já arrumei e deve abrir normalmente.",
                                       "O espaço livre ou a atualização pendente, o que foi liberado ou instalado (só com a autorização dela) e a confirmação de que abriu.",
                                       "Escale para o N2 se a atualização falhar ou se faltar espaço mesmo depois de liberar o que ela aceitou."),
           "f_reparado": ("Arquivos do programa danificados, resolvidos pelo reparo ou pela reinstalação.",
                          "Confirme que ela consegue trabalhar e que os arquivos e as configurações dela continuam lá. Anote que o programa foi reparado e de qual fonte (da empresa).",
                          "O programa estava com arquivos danificados. Reparei e agora abre. Confira se está tudo no lugar.",
                          "O reparo ou a reinstalação feitos com o OK dela, de onde foi instalado, e a confirmação de que abre e de que os dados estão certos.",
                          "Não precisa escalar. Se o problema voltar logo, avise o N2: uma atualização do programa pode estar com defeito."),
           "f_escalar_programa": ("O defeito é mais fundo do que o N1 resolve: conflito com outro programa, bloqueio de segurança, perfil do usuário ou sistema.",
                                  "Não desative o antivírus nem apague a pasta do programa para testar. Junte a mensagem exata, o que foi feito e a hora, e encaminhe.",
                                  "Fiz o que estava ao meu alcance e o problema é mais profundo. Vou passar para a equipe técnica com tudo o que fiz. Se for urgente, diga o prazo e eu aviso a equipe.",
                                  "O programa, a mensagem exata, que só ela é afetada, reinício, espaço e atualizações conferidos, reparo feito e que continua sem abrir.",
                                  "Escale para o N2 agora, com esses dados. Se o antivírus parecer bloquear o programa, é o N2 ou a segurança que decide a exceção, nunca o N1.")},
          (("Desative o antivírus para ver se o programa abre",
            "Nunca desligue a proteção para testar: expõe o computador e a rede. Se o antivírus parecer bloquear, é o N2 ou a segurança que avalia."),
           ("Desinstale o programa e instale de novo",
            "Pode apagar configurações dela e nem resolver, se o defeito for do servidor ou de acesso. Descubra a causa antes e reinstale só no fim, com o OK dela."))),

    _caso("pasta_de_rede", "📁 Pasta de rede sumiu",
          "Um usuário do financeiro diz que a pasta compartilhada do setor, que aparecia como a unidade S:, sumiu do computador dele. Ontem ainda estava lá, e ele precisa de uma planilha que fica nela.",
          {"p1": (1, "Pergunte se a pasta sumiu só para ele ou também para os colegas do setor",
                  "Se todos perderam a pasta, o defeito está no servidor ou no caminho até ele, e não no computador dele. É só uma pergunta.",
                  (("Os colegas também perderam a pasta", "f_servidor"), ("Só ele", "p2"))),
           "p2": (1, "Veja se o computador está na rede da empresa, e não fora dela (em casa) sem a VPN",
                  "As pastas da rede só aparecem dentro da rede da empresa ou com a VPN ligada. Fora dela, a unidade some, e isso não é defeito.",
                  (("Está fora da empresa e sem a VPN", "f_sem_vpn"), ("Está na rede da empresa", "p3"))),
           "p3": (2, "Peça para sair da conta e entrar de novo, ou reiniciar o computador, depois de salvar o trabalho",
                  "A unidade de rede é ligada quando ele entra no computador. Se a ligação falhou naquela hora, sair e entrar costuma refazer. É simples e reversível.",
                  (("A pasta voltou", "f_reconectou"), ("Continua sem aparecer", "p4"))),
           "p4": (2, "Tente abrir a pasta pelo endereço de rede que a empresa usa, em vez de pela letra da unidade",
                  "Se o endereço abre, o caminho e o acesso existem e só a ligação da letra falhou. Se der erro, a mensagem diz se é acesso ou servidor.",
                  (("Abre pelo endereço", "f_remapear"), ("Diz que não tem permissão (acesso negado)", "f_permissao"), ("Diz que o caminho não foi encontrado", "f_servidor")))},
          {"f_servidor": ("O servidor de arquivos, o endereço da pasta ou a rede até ele está com problema, e não o computador dele.",
                          "Não mexa no computador dele. Veja se há aviso de manutenção, junte os colegas afetados no mesmo chamado e passe adiante.",
                          "O problema não é só do seu computador: a pasta do setor está indisponível para mais gente. Já estou avisando a equipe responsável. Se precisar da planilha agora, me diga qual é e vemos juntos o que dá para fazer.",
                          "A pasta ou unidade, a mensagem de erro, quantas pessoas foram afetadas, desde quando e que o computador está na rede da empresa.",
                          "Escale já para o N2 (servidores): pasta do setor fora do ar para várias pessoas é incidente que pede prioridade."),
           "f_sem_vpn": ("O computador está fora da rede da empresa e sem a VPN, então a pasta de rede não aparece.",
                         "Ligue a VPN com ele (ele digita a senha dele) e espere a unidade reaparecer. Se a VPN não conectar, siga o caso da VPN.",
                         "A pasta só aparece dentro da rede da empresa ou com a VPN ligada. Vamos ligar a VPN e ela volta.",
                         "Que o computador estava fora da rede da empresa, a VPN ligada, a unidade que reapareceu e que o usuário abriu a planilha.",
                         "Não precisa escalar. Se a VPN não conectar, siga o caso da VPN."),
           "f_reconectou": ("A ligação da unidade de rede falhou na hora em que ele entrou no computador e voltou ao entrar de novo.",
                            "Confirme que ele abre a planilha e anote a hora. Se acontecer de novo, a rede pode estar demorando para conectar no início.",
                            "A pasta não tinha conectado na hora em que você entrou. Agora voltou. Se sumir de novo, me avise para eu investigar.",
                            "Que a unidade sumiu só para ele, que ele estava na rede da empresa, que sair e entrar resolveu e que ele abriu a planilha.",
                            "Escale só se a unidade sumir com frequência: o N2 pode olhar o script ou a regra que liga a unidade."),
           "f_remapear": ("A letra da unidade se desligou, mas o caminho e o acesso existem.",
                          "Reconecte a unidade usando o caminho da empresa e a conta do próprio usuário (ele digita a senha, se pedir). Marque para reconectar ao entrar e confirme que abre.",
                          "A pasta continua lá, só tinha perdido a ligação com o seu computador. Reconectei e você já pode abrir a planilha.",
                          "O caminho usado para reconectar (o da empresa), a letra da unidade e que a pasta abriu. Nunca a senha.",
                          "Escale só se a empresa liga a unidade por um script e ele falhar para mais gente."),
           "f_permissao": ("O usuário perdeu a permissão de acesso à pasta (mudança de setor, de grupo ou de regra).",
                           "Não dê acesso por conta própria nem peça a senha de outra pessoa. Oriente o pedido pelo gestor, pelo caminho oficial, e abra o chamado de acesso com ele.",
                           "A pasta existe, mas o seu acesso a ela não está liberado. Vou abrir o pedido, e o seu gestor precisa aprovar. Assim que liberarem, ela volta.",
                           "A mensagem de acesso negado, a pasta (o caminho), o pedido de permissão e quem precisa aprovar.",
                           "Escale para quem concede acesso (N2 ou o dono da pasta) depois da aprovação do gestor. O N1 não muda permissão.")},
          (("Dê a ele acesso total à pasta para ver se ela volta",
            "Mudar permissão não é decisão do suporte e pode expor dados do setor. A pasta pode sumir por outros motivos além de permissão."),
           ("Copie os arquivos do setor para o computador dele",
            "Cria cópias soltas, sem controle de acesso nem backup, e espalha dados da empresa. Descubra por que a pasta sumiu primeiro."))),

    _caso("vpn", "🔒 VPN não conecta",
          "Um analista trabalha de casa e liga: a VPN da empresa não conecta e ele não abre os sistemas internos. Tem uma reunião com clientes daqui a pouco.",
          {"p1": (1, "Pergunte a mensagem exata da VPN e se a internet de casa abre outros sites",
                  "Sem internet em casa, a VPN não tem como conectar. A mensagem de erro mostra se o problema é de rede, de usuário e senha ou do programa da VPN.",
                  (("A internet de casa também não funciona", "f_internet_casa"), ("A internet funciona e a mensagem fala de usuário ou senha", "p2"),
                   ("A internet funciona e a VPN só trava ou dá tempo esgotado", "p3"))),
           "p2": (1, "Peça para ele digitar de novo com calma (Caps Lock, teclado) e veja se a conta está bloqueada ou com a senha vencida",
                  "Erro de digitação, conta bloqueada e senha vencida são causas simples e comuns. Ele digita a senha; você nunca pede nem vê.",
                  (("Ele digitou de novo e conectou", "f_voltou"), ("A conta está bloqueada ou a senha venceu", "f_conta"), ("A conta está normal e continua recusando", "p3"))),
           "p3": (2, "Peça para fechar o programa da VPN, reiniciar o computador e tentar de novo",
                  "Programa da VPN travado e conexão presa são comuns. Reiniciar é reversível: peça para salvar o trabalho aberto antes.",
                  (("Conectou", "f_voltou"), ("Continua sem conectar", "p4"))),
           "p4": (2, "Se ele puder, teste a VPN em outra rede (como o celular compartilhando a internet), uma de cada vez",
                  "Alguns roteadores e provedores de casa bloqueiam VPN. Se conecta em outra rede, o problema é a rede de casa, e não a conta nem o programa.",
                  (("Conecta em outra rede", "f_rede_de_casa"), ("Também não conecta em outra rede", "p5"))),
           "p5": (3, "Com o OK dele, repare ou reinstale o programa da VPN pelo canal aprovado pela empresa",
                  "Só aqui se mexe no programa, depois de descartar conta, reinício e rede. O canal oficial evita baixar versão errada ou falsa.",
                  (("Conectou", "f_programa_vpn"), ("Continua sem conectar", "f_escalar_vpn")))},
          {"f_internet_casa": ("A internet de casa dele está com defeito, e a VPN depende dela.",
                               "Oriente a conferir o modem e o roteador de casa (luzes e cabos) e a reiniciá-los, se ele souber. Se a internet não voltar, o caso é do provedor dele, fora da empresa. Se for urgente, combine com o gestor.",
                               "A VPN não conecta porque a sua internet de casa está fora. Veja o modem e o roteador; se não voltar, ligue para o seu provedor. Posso avisar o seu gestor que você está sem conexão.",
                               "Que a internet de casa não funcionava, a orientação sobre o modem e que o problema é do provedor dele.",
                               "Não precisa escalar para o N2: não é problema da empresa. Avise o gestor se ele ficar parado."),
           "f_voltou": ("Digitação da senha ou conexão presa, resolvido sem mexer em nada do sistema.",
                        "Confirme que ele abre os sistemas internos (a VPN conectada não basta). Anote o que funcionou.",
                        "A VPN conectou. Abra o sistema para a gente confirmar que está tudo certo.",
                        "A mensagem que apareceu, o que resolveu (digitar de novo ou reiniciar) e que ele abre os sistemas.",
                        "Não precisa escalar. Se a VPN cair e não voltar com frequência, o N2 pode olhar o servidor da VPN."),
           "f_conta": ("Conta bloqueada ou senha vencida: a VPN confere a conta antes de deixar entrar.",
                       "Siga o caso de senha esquecida ou conta bloqueada: confirme a identidade e dê uma senha temporária pelo caminho oficial. Nunca peça a senha dele.",
                       "A sua conta está bloqueada (ou a senha venceu). Vou confirmar a sua identidade e te ajudar a criar uma senha nova.",
                       "A mensagem da VPN, a conta bloqueada ou vencida, o procedimento seguido e a confirmação de que conectou.",
                       "Escale como no caso de senha: para o N2 ou a segurança, se o bloqueio parecer suspeito."),
           "f_rede_de_casa": ("A rede de casa dele (roteador ou provedor) está bloqueando a VPN.",
                              "Oriente a reiniciar o roteador de casa e testar de novo. Se continuar, ele pode usar a internet do celular, se a empresa permitir e ele aceitar gastar dados. Não mude nada no roteador de casa pelo suporte.",
                              "A VPN conecta em outra rede, então o bloqueio vem da sua rede de casa. Reinicie o roteador de casa; se não resolver, use o celular como internet por hoje, se puder.",
                              "Que conectou em outra rede e não na de casa, a orientação sobre o roteador e a solução temporária.",
                              "Escale para o N2 se o bloqueio se repetir: ele pode oferecer outro tipo de conexão da VPN."),
           "f_programa_vpn": ("O programa da VPN estava danificado ou desatualizado.",
                              "Confirme que ele abre os sistemas internos e anote a versão instalada e de onde veio. Peça que atualize quando a empresa mandar.",
                              "Reparei o programa da VPN e conectou. Abra o sistema para confirmar.",
                              "O reparo ou a reinstalação feitos com o OK dele, a versão, e que conectou e abre os sistemas.",
                              "Não precisa escalar. Se acontecer com outros usuários, avise o N2: pode ser uma atualização com defeito."),
           "f_escalar_vpn": ("A causa não apareceu com os testes simples: pode ser o servidor da VPN, uma regra de segurança ou o computador dele.",
                             "Junte a mensagem, a hora e o que já foi testado, e não abra exceção de acesso sem a VPN. Se a reunião é hoje, avise o gestor e ofereça um plano B autorizado, como o celular.",
                             "Fiz os testes básicos e o problema é mais profundo. Vou passar para a equipe com tudo o que testei e te aviso. Para a reunião, avise o seu gestor da situação.",
                             "A mensagem exata, internet de casa e conta conferidas, reinício feito, outra rede testada, programa reparado e que continua sem conectar.",
                             "Escale para o N2 agora, com prioridade por causa da reunião: só ele pode olhar o servidor da VPN e as regras de acesso.")},
          (("Libere o acesso aos sistemas sem VPN só por hoje",
            "A VPN existe para proteger o acesso. Abrir exceção por pressa expõe a empresa, e mudar regra de acesso não é decisão do suporte."),
           ("Peça a senha dele para testar a conexão no seu computador",
            "O suporte nunca pede nem usa a senha do usuário. Se precisar testar, ele mesmo digita, com você orientando."))),
]
_POR_ID = {c["id"]: c for c in CASOS}


def caso(caso_id):
    """O caso pelo id; id que não existe (ou que nem é texto): ValueError."""
    try:
        return _POR_ID[caso_id]
    except (KeyError, TypeError):  # TypeError: uma lista ou um dicionário não servem de chave
        raise ValueError(f"caso desconhecido: {str(caso_id)[:40]}") from None


def _posicao(valor, tamanho, nome):
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor < tamanho:
        raise ValueError(f"{nome} inexistente: {str(valor)[:20]}")
    return valor


def seguir(caso_id, caminho):
    """Onde você está depois de escolher, em ordem, os resultados de `caminho` (a posição 0, 1 ou 2 de cada resultado do passo, a partir do primeiro passo).
    Devolve {"caso", "feitos": [(passo, resultado escolhido)], "passo": o passo de agora ou None, "fim": o fim a que chegou ou None}.
    Caminho que não existe, que passa do fim ou que não é lista: ValueError (a página do celular manda o caminho nos botões, então ele não é de confiança)."""
    c = caso(caso_id)
    if not isinstance(caminho, (list, tuple)) or len(caminho) > len(c["passos"]):
        raise ValueError("caminho inválido")
    passo, fim, feitos = c["passos"][PRIMEIRO_PASSO], None, []
    for escolha in caminho:
        if passo is None:
            raise ValueError("o caminho continua depois do fim")
        saida = passo["saidas"][_posicao(escolha, len(passo["saidas"]), "resultado")]
        feitos.append((passo, saida))
        passo = c["passos"].get(saida["vai"])
        fim = None if passo else c["fins"][saida["vai"]]
    return {"caso": c, "feitos": feitos, "passo": passo, "fim": fim}


def resumo_do_caminho(feitos):
    """As linhas "1. o passo → o que você viu", de seguir()["feitos"]."""
    return [f"{n}. {passo['texto']} → {saida['texto']}" for n, (passo, saida) in enumerate(feitos, 1)]


# --- Treinar: o sintoma, 3 opções do que fazer primeiro ---
def opcoes(caso_id):
    """As 3 opções de "o que fazer primeiro", [(texto, porquê)], na ordem do conteúdo: a certa (o primeiro passo da árvore) fica na posição MELHOR."""
    c = caso(caso_id)
    primeiro = c["passos"][PRIMEIRO_PASSO]
    return [(primeiro["texto"], primeiro["porque"])] + c["erradas"]


def ordem_das_opcoes(caso_id, semente):
    """Ordem em que as 3 opções aparecem: as posições de opcoes() embaralhadas. A mesma semente dá sempre a mesma ordem (o celular guarda só a semente)."""
    caso(caso_id)
    ordem = list(range(OPCOES))
    random.Random(f"{semente}:{caso_id}").shuffle(ordem)
    return ordem


def responder(caso_id, escolha):
    """(acertou, porquê) da opção escolhida. `escolha` é a posição em opcoes() (as telas traduzem o botão pela ordem_das_opcoes)."""
    lista = opcoes(caso_id)
    return _posicao(escolha, len(lista), "opção") == MELHOR, lista[escolha][1]


def sortear_rodada(semente):
    """Os RODADA casos da rodada, em ordem e sem repetir. A mesma semente dá sempre a mesma rodada."""
    return random.Random(f"rodada:{semente}").sample([c["id"] for c in CASOS], RODADA)


def resultado(ids, escolhas):
    """{"certas", "total", "nota" (0 a 100), "acertos" (certo ou errado de cada caso), "revisar" (os casos errados, em ordem)} de uma rodada:
    `escolhas` traz a opção de cada caso de `ids`, em ordem."""
    if not ids or len(ids) != len(escolhas):
        raise ValueError("a rodada tem um caso para cada resposta")
    acertos = [responder(i, e)[0] for i, e in zip(ids, escolhas)]
    return {"certas": sum(acertos), "total": len(ids), "nota": sum(acertos) * 100 // len(ids), "acertos": acertos,
            "revisar": [i for i, ok in zip(ids, acertos) if not ok]}


def texto_das_marcas(acertos):
    """“1 ✔  2 ✘  3 ✔”: o resultado de cada caso da rodada."""
    return "  ".join(f"{n} {'✔' if ok else '✘'}" for n, ok in enumerate(acertos, 1))


# --- A melhor nota, a única coisa que fica no banco ---
def melhor_nota():
    """A melhor nota de rodada guardada (0 a 100), ou None se ainda não houve rodada (ou se o valor guardado estiver estragado)."""
    try:
        valor = int(cand_db.meta_obter(PREFIXO + "melhor") or "")
    except ValueError:
        return None
    return valor if 0 <= valor <= 100 else None


def registrar_rodada(nota):
    """Guarda a nota se for a melhor até agora. Devolve (nota desta vez, melhor nota). Repetir a mesma chamada não muda nada."""
    # shortcut: guarda só a melhor nota, sem o histórico das rodadas nem os casos que você errou; guardar se a janela passar a mostrar a evolução
    if isinstance(nota, bool) or not isinstance(nota, int) or not 0 <= nota <= 100:
        raise ValueError(f"nota inválida: {str(nota)[:20]}")
    melhor = max(nota, melhor_nota() or 0)
    cand_db.meta_salvar(PREFIXO + "melhor", melhor)
    return nota, melhor


def frase_do_recorde(antes, nota, melhor):
    """O que dizer da nota de agora: `antes` é a melhor nota de antes da rodada (None se era a primeira) e `melhor` a que ficou guardada."""
    if antes is None:
        return "Primeira rodada: a nota ficou guardada."
    if nota > antes:
        return f"🏆 Nova melhor nota! (antes: {antes} de 100)"
    return f"Sua melhor nota continua {melhor} de 100."
