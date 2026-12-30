"""Fila de chamados: quem atender primeiro? Simulador de plantão de suporte para a pergunta de entrevista de help desk “chegaram cinco chamados ao mesmo tempo, por qual você
começa?”. São 12 rodadas, cada uma com uma fila inventada de 5 chamados de uma clínica fictícia. Você escolhe a ordem de atendimento e o app compara com a ordem de
referência, que sempre sai das regras mostradas na tela aplicadas aos dados de cada chamado (nunca de uma ordem escrita à mão): a prioridade vem da tabela impacto × urgência
(estilo ITIL), suspeita de invasão ou vazamento sobe um nível, pessoa importante (VIP) não muda a prioridade, e entre chamados da mesma prioridade o incidente vai antes da
requisição, depois o prazo mais perto de estourar e, por último, quem chegou primeiro. A nota é a parte dos pares de chamados que ficou na ordem relativa certa. É um treino
local, sem IA e sem internet; no banco do app fica só a melhor nota de cada rodada."""
import itertools
import random
from collections import namedtuple

import modules.candidaturas as cand_db

TITULO = "🎯 Fila de chamados: quem atender primeiro?"  # O mesmo na janela e no celular
PREFIXO = "fila_chamados:"  # No banco do app (meta) fica só um número por rodada: a melhor nota
NOTA_BOA = 80  # A partir daqui a rodada conta como "boa" no resumo
MAX_SEMENTE = 10 ** 9
INCIDENTE, REQUISICAO = "incidente", "requisicao"
NOMES_DO_TIPO = {INCIDENTE: "Incidente", REQUISICAO: "Requisição"}
NOMES_DA_PRIORIDADE = {1: "crítica", 2: "alta", 3: "média", 4: "baixa"}
NOMES_DO_IMPACTO = {1: "uma pessoa", 2: "um setor ou equipe", 3: "a empresa toda, ou pacientes afetados"}
NOMES_DA_URGENCIA = {1: "pode esperar", 2: "atrapalha, mas há contorno", 3: "trabalho parado ou risco imediato"}
# A tabela 3x3 do treino, escrita à vista: (impacto, urgência) -> prioridade (1 = P1 crítica ... 4 = P4 baixa). É uma forma comum de organizar; cada empresa tem a sua tabela.
MATRIZ = {(3, 3): 1, (3, 2): 2, (3, 1): 3,
          (2, 3): 2, (2, 2): 3, (2, 1): 4,
          (1, 3): 3, (1, 2): 4, (1, 1): 4}
PRAZOS = {1: 15, 2: 60, 3: 240, 4: 480}  # Minutos para responder, só do treino: inventados; o prazo da sua empresa pode ser outro
CRITERIOS = ("prioridade", "tipo", "prazo", "chegada")  # Na ordem em que desempatam
NOMES_DOS_NIVEIS = {1: "Nível 1 · sem armadilha", 2: "Nível 2 · barulho não é urgência", 3: "Nível 3 · segurança, prazos e pedidos"}
CABECALHO_DA_MATRIZ = ("Impacto \\ Urgência", "1 · pode esperar", "2 · há contorno", "3 · parado ou risco")

AVISO = ("Os chamados, as pessoas e os números são inventados (uma clínica que não existe). É um treino com regras simples, escritas de memória no estilo do ITIL, sem IA e "
         "sem internet: a sua empresa pode ter outra tabela e outros prazos. A nota só mede se a sua ordem bate com a que essas regras dão; numa entrevista, o que conta é "
         "explicar o seu raciocínio em voz alta.")
LEGENDA = ("Impacto: 1 uma pessoa · 2 um setor ou equipe · 3 a empresa toda, ou pacientes afetados. Urgência: 1 pode esperar · 2 atrapalha, mas há contorno · 3 trabalho "
           "parado ou risco imediato.")
REGRAS = (
    ("1. A prioridade vem da tabela", "Cada chamado tem um impacto (quantos são afetados) e uma urgência (até quando pode esperar). A tabela cruza os dois e dá a prioridade, "
                                      "de P1 (crítica) a P4 (baixa). " + LEGENDA),
    ("2. Segurança sobe um nível", "Suspeita de invasão ou de vazamento de dados sobe a prioridade em um nível (P3 vira P2) e nunca passa de P1."),
    ("3. Pessoa importante (VIP) não muda a prioridade", "Quem pede e quanto insiste não mudam o impacto nem a urgência. O que muda é só a comunicação: avise a pessoa e informe "
                                                          "o prazo."),
    ("4. Na mesma prioridade, desempata assim", "Primeiro o incidente (algo que funcionava e parou) antes da requisição (algo novo que alguém quer). Depois, o chamado mais "
                                                 "perto de estourar o prazo de resposta. Por último, o que chegou primeiro (o número menor)."),
    ("5. Os prazos do treino", "P1 15 minutos, P2 60, P3 240 e P4 480. Esses prazos são inventados, só para o treino: o da sua empresa pode ser outro."),
)

Chamado = namedtuple("Chamado", "id titulo quem relato impacto urgencia tipo seguranca vip barulho minutos dica")  # barulho: 1 pede com calma, 2 normal, 3 insiste muito
Rodada = namedtuple("Rodada", "id numero nivel titulo cenario chamados armadilha")
Explicacao = namedtuple("Explicacao", "posicao chamado prioridade cabecalho texto")
Resultado = namedtuple("Resultado", "rodada ordem referencia certos total nota estrelas explicacoes")


def _c(numero, titulo, quem, relato, impacto, urgencia, tipo, minutos, barulho=2, seguranca=False, vip=False, dica=""):
    return Chamado(numero, titulo, quem, relato, impacto, urgencia, tipo, seguranca, vip, barulho, minutos, dica)


def _r(numero, nivel, titulo, cenario, armadilha, *chamados):
    return Rodada(f"r{numero:02d}", numero, nivel, titulo, cenario, tuple(chamados), armadilha)


# Pessoas, cargos e números são todos inventados. O número do chamado cresce com a chegada (quem tem o número menor chegou antes e espera há mais minutos). A ordem certa
# nunca está escrita aqui: ela sai das regras, a partir do impacto, da urgência, do tipo, da segurança e dos minutos de cada chamado. A "dica" é a frase escrita à mão sobre a
# armadilha do chamado; a "armadilha" da rodada fica vazia no nível 1.
INC, REQ = INCIDENTE, REQUISICAO
RODADAS = (
    _r(1, 1, "Segunda de manhã", "Segunda-feira, 8h30: cinco chamados chegaram ao plantão de TI da clínica.", "",
       _c(3101, "Impressora de receitas parou no consultório 4", "Médico · Consultório 4",
          "A impressora de receitas não imprime desde cedo. O médico usa a impressora do corredor, a poucos passos.", 1, 2, INC, 190, 1),
       _c(3102, "Sistema de convênios lento no Faturamento", "Auxiliar de faturamento · Faturamento",
          "Desde ontem os cinco computadores do setor demoram para abrir o sistema de convênios. Dá para trabalhar, só que mais devagar.", 2, 2, INC, 130),
       _c(3104, "Mouse novo para a Recepção", "Recepcionista · Recepção",
          "O mouse está velho e ela pediu um novo quando for possível. Ela continua trabalhando normalmente.", 1, 1, REQ, 40, 1),
       _c(3105, "Rede do laboratório fora do ar", "Biomédica · Laboratório",
          "A rede do laboratório caiu e as oito pessoas do setor não conseguem registrar amostras nem liberar resultados.", 2, 3, INC, 22),
       _c(3107, "Prontuário eletrônico fora do ar", "Enfermeira · Pronto atendimento",
          "O prontuário não abre em nenhum computador da clínica e os atendimentos estão parados.", 3, 3, INC, 9)),
    _r(2, 1, "Tarde de pedidos", "Terça-feira, 14h: a tarde começou com mais pedidos do que defeitos.", "",
       _c(3201, "Programa de agenda no notebook novo", "Técnica de enfermagem · Enfermagem",
          "A técnica recebeu um notebook novo e pede a instalação do programa de agenda de procedimentos. Ela só vai usá-lo na semana que vem.", 1, 1, REQ, 150, 1),
       _c(3203, "Segundo computador para a sala de coleta", "Biomédica · Laboratório",
          "A sala de coleta, com três pessoas, pede um segundo computador para o cadastro. Hoje elas dividem um só e a fila de cadastro anda mais devagar.", 2, 2, REQ, 120),
       _c(3204, "Acesso ao sistema do laboratório para pessoa nova", "Coordenadora · Laboratório",
          "A biomédica nova começou hoje e ainda não tem acesso ao sistema do laboratório. Sem ele, ela não consegue trabalhar.", 1, 3, REQ, 70, 1),
       _c(3206, "Telefones da Recepção sem linha", "Recepcionista · Recepção",
          "Os telefones estão mudos e as quatro pessoas do setor não conseguem atender as ligações.", 2, 3, INC, 30),
       _c(3208, "Internet e sistemas fora do ar na clínica toda", "Gerente administrativa · Administração",
          "A internet e os sistemas caíram em todos os setores e ninguém consegue registrar atendimentos.", 3, 3, INC, 5)),
    _r(3, 1, "Impacto e urgência", "Quarta-feira, 10h: há problemas grandes que podem esperar e pequenos que não podem.", "",
       _c(3301, "Ponto eletrônico não registra a entrada", "Assistente de RH · RH",
          "O relógio de ponto da clínica não registra as entradas. O RH anota os horários à mão e ajusta tudo no fim do dia, então não há pressa.", 3, 1, INC, 200, 1),
       _c(3303, "Tela piscando no consultório 1", "Médico · Consultório 1",
          "A tela do computador pisca de vez em quando. Ele continua atendendo e pode usar o computador da sala ao lado se piorar.", 1, 2, INC, 140, 1),
       _c(3305, "Conta bloqueada de médica do Pronto atendimento", "Médica · Pronto atendimento",
          "A conta dela bloqueou depois de três senhas erradas e ela não consegue abrir o prontuário. O atendimento dela está parado.", 1, 3, INC, 60),
       _c(3306, "Leitor de código de barras da Farmácia parado", "Farmacêutico · Farmácia",
          "O leitor parou e os dois farmacêuticos digitam cada código à mão. Isso atrasa a entrega dos remédios, mas dá para continuar.", 2, 2, INC, 35),
       _c(3308, "No-break da sala dos servidores apitando", "Técnico de TI · TI",
          "O no-break da sala dos servidores apita e mostra a bateria quase no fim. Se a energia cair, os servidores desligam e a clínica para.", 3, 3, INC, 6)),
    _r(4, 1, "Dia cheio", "Quinta-feira, 16h: fim de tarde corrido, com pedidos e defeitos misturados.", "",
       _c(3401, "Wi-Fi lento na sala de reuniões", "Gerente · Administração",
          "O Wi-Fi da sala de reuniões está lento. As seis pessoas da equipe podem esperar, porque a próxima reunião só será na semana que vem.", 2, 1, INC, 150, 1),
       _c(3402, "Agenda da Pediatria lenta", "Recepcionista · Pediatria",
          "O sistema de agenda da Pediatria demora para abrir e as quatro pessoas do setor esperam alguns minutos a cada marcação.", 2, 2, INC, 100),
       _c(3404, "Usuário novo para o caixa", "Supervisora · Recepção",
          "O funcionário novo do caixa começou hoje e ainda não tem usuário no sistema de pagamentos. Sem ele, não consegue receber nada.", 1, 3, REQ, 75, 1),
       _c(3405, "Painel de senhas apagado", "Recepcionista · Recepção",
          "O painel que chama os pacientes está apagado na sala de espera. A recepção chama pelo nome, mas a fila anda mais devagar.", 3, 2, INC, 50),
       _c(3407, "Lote de convênios não envia", "Auxiliar de faturamento · Faturamento",
          "O sistema não envia o lote de convênios do dia e o prazo da operadora termina às 18h. As seis pessoas do setor ficam paradas até resolver.", 2, 3, INC, 25)),
    _r(5, 2, "O diretor com pressa", "Sexta-feira, 9h: o diretor clínico já ligou duas vezes, e um chamado chegou em silêncio.",
       "O diretor ligou duas vezes por causa de uma segunda tela, e o chamado mais grave veio de quem pediu em voz baixa. Atender quem faz mais barulho deixaria o Pronto "
       "atendimento sem prontuário.",
       _c(3501, "Impressora nova para instalar no Faturamento", "Auxiliar de faturamento · Faturamento",
          "O Faturamento recebeu uma impressora nova e pede a instalação nos seis computadores do setor. Pode ser feita em qualquer dia desta semana.", 2, 1, REQ, 170, 1),
       _c(3503, "Segunda tela para a sala do diretor clínico", "Diretor clínico · Diretoria",
          "Ele pediu uma segunda tela para a mesa e já ligou duas vezes perguntando quando será instalada. A sala dele funciona normalmente com uma tela só.", 1, 1, REQ, 95, 3,
          vip=True, dica="O diretor tem pressa, mas é só uma segunda tela: o cargo muda o aviso que você dá, não a ordem."),
       _c(3504, "Pasta de laudos da Radiologia não abre", "Técnico de radiologia · Radiologia",
          "A pasta compartilhada de laudos não abre nos três computadores da Radiologia. Por enquanto, cada técnico salva os laudos no próprio computador.", 2, 2, INC, 60),
       _c(3506, "Rede do Pronto atendimento oscilando", "Enfermeira · Pronto atendimento",
          "A rede do Pronto atendimento oscila e os seis computadores ficam sem conexão por vários minutos. Os registros travam na hora de salvar.", 2, 3, INC, 35),
       _c(3508, "Prontuário não salva o que é digitado", "Técnico de enfermagem · Pronto atendimento",
          "Quando puder, dê uma olhada: o prontuário do Pronto atendimento não está salvando o que a gente digita. Sem pressa.", 3, 3, INC, 8, 1,
          dica="Foi o que menos fez barulho e é o mais grave da fila: se o prontuário não salva, o atendimento de todos fica em risco.")),
    _r(6, 2, "O notebook da diretora", "Segunda-feira, 11h: a diretora ligou três vezes por causa do notebook, e algo parou nos consultórios.",
       "A diretora insistiu e pediu prioridade total, mas só ela está sem notebook. Enquanto isso, nenhum consultório emite receitas digitais: quem pede desculpa por "
       "incomodar pode ter o problema mais grave.",
       _c(3601, "Teclado novo para o Almoxarifado", "Almoxarife · Almoxarifado",
          "O teclado está com duas teclas falhando e ele pediu um novo quando houver um disponível. Dá para trabalhar assim.", 1, 1, REQ, 220, 1),
       _c(3602, "Impressora de receitas da Pediatria atolando", "Pediatra · Pediatria",
          "A impressora das duas salas da Pediatria atola o papel a cada receita. Os dois médicos imprimem na sala ao lado enquanto isso.", 2, 2, INC, 150),
       _c(3604, "Notebook da diretora administrativa não liga", "Diretora administrativa · Diretoria",
          "O notebook dela não liga e ela já ligou três vezes pedindo prioridade total. Ela precisa dele para preparar a reunião de hoje.", 1, 3, INC, 80, 3,
          vip=True, dica="Só uma pessoa está afetada: as ligações repetidas não aumentam o impacto, mas avise a diretora e informe o prazo."),
       _c(3606, "Servidor de arquivos do Financeiro fora do ar", "Contador · Financeiro",
          "O servidor não responde e as seis pessoas do Financeiro não conseguem abrir as planilhas do fechamento do dia.", 2, 3, INC, 40),
       _c(3608, "Receitas digitais não saem em nenhum consultório", "Médica · Consultórios",
          "Desculpe incomodar: o sistema de receitas não gera nenhuma receita nos consultórios. Os pacientes estão esperando a receita impressa.", 3, 3, INC, 7, 1,
          dica="Sem receitas digitais, nenhum consultório termina as consultas: o problema atinge todos os pacientes.")),
    _r(7, 2, "O projetor da reunião", "Terça-feira, 15h: o médico sócio quer o projetor funcionando, e a Radiologia mandou uma mensagem tímida.",
       "O pedido do médico sócio é um incômodo para amanhã, enquanto a mensagem que dizia “não quero atrapalhar” era de exames que não chegam ao sistema. Educação não é "
       "sinal de problema pequeno.",
       _c(3701, "Projetor da sala de reuniões não liga", "Médico sócio · Diretoria",
          "O projetor da sala de reuniões não liga e ele já cobrou a TI duas vezes. A reunião é amanhã e a sala de treinamento tem outro projetor.", 1, 2, INC, 150, 3,
          vip=True, dica="É um incômodo para amanhã, com outra sala disponível: a insistência dele muda o aviso que você dá, não a ordem."),
       _c(3702, "Computadores da Radiologia lentos", "Técnica de radiologia · Radiologia",
          "Os quatro computadores da Radiologia demoram para abrir as imagens desde ontem. A equipe consegue trabalhar, só que mais devagar.", 2, 2, INC, 110),
       _c(3704, "Segundo monitor para o Faturamento", "Auxiliar de faturamento · Faturamento",
          "Ele pediu um segundo monitor para conferir os lotes. Hoje confere em um monitor só e pode esperar.", 1, 1, REQ, 90, 1),
       _c(3705, "Almoxarifado sem rede", "Almoxarife · Almoxarifado",
          "As quatro pessoas do Almoxarifado não conseguem registrar a saída de materiais e os setores estão esperando.", 2, 3, INC, 40),
       _c(3707, "Imagens da Radiologia não aparecem no sistema", "Técnico de radiologia · Radiologia",
          "Não quero atrapalhar, mas as imagens dos exames não estão aparecendo no sistema. Os exames de hoje não chegam aos médicos.", 3, 3, INC, 6, 1,
          dica="“Não quero atrapalhar” é um sinal para ouvir com atenção: exames que não chegam ao sistema afetam os pacientes.")),
    _r(8, 2, "O acesso do diretor financeiro", "Quarta-feira, 9h: o diretor financeiro quer um acesso hoje, e uma colega nova da Recepção tem receio de incomodar.",
       "O diretor financeiro tem pressa, mas pede um acesso. A colega nova, com receio de incomodar, avisou que ninguém consegue marcar consulta em nenhum balcão.",
       _c(3801, "Cabo de rede solto no guichê 2", "Recepcionista · Recepção",
          "O cabo de rede do guichê 2 está solto e o computador perde a conexão de vez em quando. Ela atende no guichê 1 por enquanto.", 1, 1, INC, 260, 1),
       _c(3802, "Câmera da consulta por vídeo sem imagem", "Médica · Consultório 3",
          "A câmera do consultório 3 está sem imagem e a médica não consegue fazer a consulta por vídeo marcada para daqui a pouco.", 1, 3, INC, 160),
       _c(3804, "Acesso à planilha de custos para o diretor financeiro", "Diretor financeiro · Diretoria",
          "Ele pediu acesso à planilha de custos e já ligou três vezes. Precisa dela para preparar o relatório de hoje.", 1, 3, REQ, 140, 3,
          vip=True, dica="O pedido é de um diretor, mas a prioridade é a da tabela: o cargo muda só a comunicação."),
       _c(3805, "Prontuário da Pediatria não abre", "Pediatra · Pediatria",
          "O prontuário não abre nos computadores da Pediatria e a equipe de cinco pessoas não consegue registrar as consultas.", 2, 3, INC, 45),
       _c(3807, "Sistema de agendamento não abre em nenhum balcão", "Recepcionista nova · Recepção",
          "Sou nova e não sei se o problema é meu: o sistema de agendamento não abre em nenhum balcão e ninguém consegue marcar consulta.", 3, 3, INC, 5, 1,
          dica="Quem é novo costuma ter receio de incomodar: avalie o tamanho do problema, não o tom da mensagem.")),
    _r(9, 3, "Mensagem suspeita", "Quinta-feira, 15h: avisos de segurança chegaram no meio de pedidos antigos.",
       "O diretor ligou quatro vezes por causa do Wi-Fi, e o aviso mais sério veio de quem nem sabia se era importante: arquivos com nomes estranhos podem ser sinal de invasão. "
       "Segurança sobe um nível, e incidente vai antes de requisição, mesmo com o prazo do pedido quase acabando.",
       _c(3901, "Leitor de cartão para a Farmácia", "Farmacêutica · Farmácia",
          "A Farmácia pede um leitor de cartão para o balcão. As três pessoas do setor usam a máquina do caixa e formam fila nos horários de pico.", 2, 2, REQ, 230,
          dica="Avise quem pediu que o pedido vai atrasar um pouco e diga o novo prazo."),
       _c(3902, "Wi-Fi cai na sala do diretor", "Diretor clínico · Diretoria",
          "O Wi-Fi da sala do diretor cai de vez em quando e ele ligou quatro vezes pedindo uma visita agora. O celular dele serve de internet enquanto isso.", 1, 2, INC, 140, 3,
          vip=True, dica="Quatro ligações não aumentam o impacto: avise o diretor e informe o prazo."),
       _c(3904, "Acesso de madrugada na conta de uma funcionária", "Auxiliar administrativa · Administração",
          "O sistema mostrou um acesso à conta dela às 3h, quando ela estava em casa. Ela já trocou a senha, mas quer que a TI confira.", 1, 2, INC, 80, 2, seguranca=True,
          dica="Um acesso que a dona da conta não fez pode ser invasão: por isso a prioridade sobe um nível, mesmo sendo uma pessoa só."),
       _c(3905, "Rede da Radiologia fora do ar", "Técnico de radiologia · Radiologia",
          "A rede da Radiologia caiu e os cinco técnicos não conseguem enviar as imagens dos exames.", 2, 3, INC, 30),
       _c(3907, "Arquivos do Financeiro com nomes estranhos", "Auxiliar financeira · Financeiro",
          "Não sei se é importante, mas vários arquivos do Financeiro ganharam nomes estranhos e não abrem mais. A equipe de seis pessoas não consegue fechar o dia.", 2, 3, INC,
          6, 1, seguranca=True,
          dica="Arquivos que mudam de nome e não abrem podem ser sinal de sequestro de dados: a prioridade sobe um nível e o chamado não espera.")),
    _r(10, 3, "Prazos no limite", "Sexta-feira, 17h: vários chamados antigos estão quase estourando o prazo.",
       "Dois chamados são P1 e o prazo decide qual vai primeiro. O diretor pede um programa que pode esperar e fica depois do outro pedido, que tem o prazo mais perto de acabar.",
       _c(4001, "Monitor do Almoxarifado com a imagem escura", "Almoxarife · Almoxarifado",
          "O monitor do almoxarife está com a imagem escura. Ele consegue ler, mas pede a troca quando for possível.", 1, 1, REQ, 460),
       _c(4002, "Impressora de laudos da Radiologia falhando", "Técnico de radiologia · Radiologia",
          "A impressora de laudos falha e os quatro técnicos imprimem na impressora da sala ao lado, que fica mais longe.", 2, 2, INC, 235),
       _c(4003, "Programa de edição de vídeo para o diretor", "Diretor administrativo · Diretoria",
          "Ele quer um programa de edição de vídeo e ligou três vezes. O vídeo só será feito daqui a um mês.", 1, 1, REQ, 120, 3, vip=True,
          dica="O programa pode esperar até o vídeo existir: avise o diretor e informe o prazo, sem passar na frente de ninguém."),
       _c(4006, "Notebook do Financeiro esquecido num táxi", "Auxiliar financeira · Financeiro",
          "Não quero causar problema, mas deixei o notebook de trabalho num táxi. Ele tem as planilhas de pagamento e a senha do sistema salva.", 2, 3, INC, 14, 1,
          seguranca=True, dica="Notebook perdido com senha salva é risco de vazamento: a prioridade sobe um nível e o prazo é de minutos."),
       _c(4008, "Servidor de prontuários desligou", "Técnico de TI · TI",
          "O servidor de prontuários desligou e nenhum computador da clínica consegue abrir os prontuários.", 3, 3, INC, 4)),
    _r(11, 3, "Pedidos misturados", "Sábado, 13h: a fila tem mais pedidos do que defeitos, e um aviso de segurança chegou no meio.",
       "Entre dois chamados P2, o incidente de segurança vai antes do pedido de acesso, mesmo com o prazo do pedido mais curto. O mouse do dono da clínica fica por último.",
       _c(4101, "Programa de laudos para a sala nova de ultrassom", "Médico · Ultrassom",
          "A sala nova de ultrassom, com três pessoas, precisa do programa de laudos nos dois computadores. Sem ele, os laudos são escritos à mão e digitados depois.", 2, 2, REQ,
          250),
       _c(4102, "Mouse sem fio do dono da clínica falhando", "Dono da clínica · Diretoria",
          "O mouse sem fio da mesa dele falha de vez em quando. Ele ligou duas vezes, mas continua trabalhando com o mouse da mesa de reunião.", 1, 2, INC, 200, 3, vip=True,
          dica="O mouse de quem manda é só um mouse: o aviso é para ele, a ordem é da tabela."),
       _c(4104, "Acesso ao prontuário para plantonistas extras", "Coordenadora · Enfermagem",
          "Três plantonistas extras começam agora e ainda não têm acesso ao prontuário. Sem ele, não podem atender.", 2, 3, REQ, 55),
       _c(4105, "Senha digitada em página falsa", "Recepcionista · Recepção",
          "Ela clicou num link de uma mensagem que parecia do banco e digitou a senha do sistema da clínica. A página fechou sozinha logo depois.", 1, 3, INC, 50, 2,
          seguranca=True, dica="Senha digitada em página falsa pode dar a um estranho acesso ao sistema: por isso a segurança sobe um nível."),
       _c(4107, "Resultados de exames não são liberados", "Biomédico · Laboratório",
          "Nada urgente, mas acho que os resultados dos exames não estão sendo liberados nem para os médicos.", 3, 3, INC, 5, 1,
          dica="“Nada urgente” é só o tom: resultados parados atingem os pacientes de toda a clínica.")),
    _r(12, 3, "Plantão completo", "Domingo, 8h: plantão de fim de semana com tudo ao mesmo tempo.",
       "Dois chamados P1 disputam o primeiro lugar e o prazo decide. A diretoria só passa na frente dos pedidos porque o chamado dela é um incidente, e dois pedidos iguais "
       "se desempatam por quem chegou primeiro.",
       _c(4201, "Leitor de cartão no caixa 1", "Recepcionista · Recepção",
          "O caixa 1 pede um leitor de cartão novo para trocar o antigo, que ainda funciona. Pode ser feito quando houver tempo.", 1, 1, REQ, 180, 1),
       _c(4202, "Leitor de cartão no caixa 2", "Recepcionista · Recepção",
          "O caixa 2 pede um leitor de cartão novo para trocar o antigo, que ainda funciona. Pode ser feito quando houver tempo.", 1, 1, REQ, 180, 1),
       _c(4204, "Impressora da diretoria imprime em branco", "Diretora geral · Diretoria",
          "A impressora da diretoria imprime as folhas em branco e a diretora já ligou várias vezes. Ela imprime na sala da secretária.", 1, 2, INC, 90, 3, vip=True,
          dica="Ela só passa na frente dos pedidos porque o chamado é um incidente, e não por ser da diretoria."),
       _c(4205, "Planilha de pacientes aparece na internet", "Recepcionista · Recepção",
          "Um paciente avisou que achou na internet uma planilha com nomes e exames de pacientes da clínica. A planilha ainda está acessível.", 3, 3, INC, 12, 2,
          seguranca=True, dica="Vazamento de dados de pacientes: a segurança sobe um nível, mas o chamado já era o mais alto e a prioridade não pode subir mais."),
       _c(4207, "Impressoras de pulseira dos pacientes pararam", "Técnica de enfermagem · Pronto atendimento",
          "Quando der, olhem as impressoras de pulseira do Pronto atendimento: pararam e os pacientes em observação estão sem identificação.", 3, 3, INC, 6, 1,
          dica="Paciente sem pulseira de identificação corre risco imediato, por mais educado que seja o pedido.")),
)
_POR_ID = {r.id: r for r in RODADAS}


# --- As rodadas e os chamados ---
def rodada(rodada_id):
    try:
        return _POR_ID[rodada_id]
    except (KeyError, TypeError):
        raise ValueError(f"rodada desconhecida: {str(rodada_id)[:40]}") from None


def chamado(rodada_id, chamado_id):
    achado = next((c for c in rodada(rodada_id).chamados if c.id == chamado_id and not isinstance(chamado_id, bool)), None)
    if achado is None:
        raise ValueError(f"chamado desconhecido: {str(chamado_id)[:40]}")
    return achado


def proxima_rodada(rodada_id):
    """A rodada seguinte (a primeira depois da última)."""
    return RODADAS[rodada(rodada_id).numero % len(RODADAS)].id


# --- As regras: prioridade, prazo e ordem ---
def _inteiro(valor, minimo, maximo, nome):
    if not isinstance(valor, int) or isinstance(valor, bool) or not minimo <= valor <= maximo:
        raise ValueError(f"{nome} inválido")
    return valor


def prioridade_pela_tabela(impacto, urgencia):
    """A prioridade (1 a 4) que a tabela dá para o impacto e a urgência (1 a 3), antes de qualquer ajuste."""
    return MATRIZ[(_inteiro(impacto, 1, 3, "impacto"), _inteiro(urgencia, 1, 3, "urgência"))]


def prioridade(c):
    """A prioridade final do chamado (1 = P1 ... 4 = P4): a da tabela e, com suspeita de invasão ou vazamento, um nível acima (nunca passa de P1). Pessoa importante (VIP)
    não entra na conta: ela muda só a comunicação."""
    base = prioridade_pela_tabela(c.impacto, c.urgencia)
    return max(1, base - 1) if c.seguranca else base


def rotulo(p):
    return f"P{p}"


def rotulo_com_nome(p):
    return f"{rotulo(p)} ({NOMES_DA_PRIORIDADE[p]})"


def prazo(c):
    """O prazo de resposta de treino do chamado, em minutos."""
    return PRAZOS[prioridade(c)]


def folga(c):
    """Quantos minutos faltam para estourar o prazo de resposta (zero ou menos: já estourou)."""
    return prazo(c) - c.minutos


def chave(c):
    """A chave da ordem de atendimento, na ordem dos CRITERIOS: prioridade, incidente antes de requisição, menos folga e, por último, o número menor (chegou antes)."""
    return (prioridade(c), 0 if c.tipo == INCIDENTE else 1, folga(c), c.id)


def ordenar(chamados):
    """Os chamados na ordem em que as regras mandam atender."""
    return sorted(chamados, key=chave)


def criterio_entre(a, b):
    """O primeiro critério (um dos CRITERIOS) em que os dois chamados diferem, ou seja, o que decide quem vai antes."""
    for nome, x, y in zip(CRITERIOS, chave(a), chave(b)):
        if x != y:
            return nome
    raise ValueError("é o mesmo chamado")


def ordem_de_referencia(rodada_id):
    """Os números dos chamados na ordem certa, calculada pelas regras (nunca escrita à mão)."""
    return tuple(c.id for c in ordenar(rodada(rodada_id).chamados))


def nova_semente():
    return random.randrange(MAX_SEMENTE)


def ordem_na_tela(rodada_id, semente):
    """Os números dos chamados na ordem em que aparecem na tela: sorteada pela semente (a mesma semente dá sempre a mesma ordem) e nunca igual à de referência."""
    r = rodada(rodada_id)
    _inteiro(semente, 0, MAX_SEMENTE, "semente")
    ids = [c.id for c in r.chamados]
    random.Random(f"{r.id}:{semente}").shuffle(ids)
    if tuple(ids) == ordem_de_referencia(r.id):  # 1 chance em 120: gira a lista em uma posição para a resposta não aparecer pronta
        ids = ids[1:] + ids[:1]
    return ids


def ordem_valida(rodada_id, ordem, completa=False):
    """A ordem como tupla de números de chamados da rodada, sem repetir (e, com `completa`, com todos os chamados); qualquer outra coisa é ValueError."""
    r = rodada(rodada_id)
    if not isinstance(ordem, (list, tuple)) or len(ordem) > len(r.chamados):
        raise ValueError("ordem inválida")
    conhecidos = {c.id for c in r.chamados}
    if any(not isinstance(i, int) or isinstance(i, bool) or i not in conhecidos for i in ordem) or len(set(ordem)) != len(ordem):
        raise ValueError("ordem inválida")
    if completa and len(ordem) != len(r.chamados):
        raise ValueError("a ordem precisa ter todos os chamados da rodada")
    return tuple(ordem)


# --- Nota, estrelas e resultado ---
def pares_certos(rodada_id, ordem):
    """(pares na ordem relativa certa, todos os pares) de uma ordem completa: com 5 chamados são 10 pares."""
    ordem = ordem_valida(rodada_id, ordem, completa=True)
    posicao = {i: n for n, i in enumerate(ordem_de_referencia(rodada_id))}
    pares = list(itertools.combinations(ordem, 2))
    return sum(posicao[a] < posicao[b] for a, b in pares), len(pares)


def nota_da_ordem(rodada_id, ordem):
    """A nota da rodada, de 0 a 100: a parte dos pares de chamados que ficou na ordem relativa certa."""
    certos, total = pares_certos(rodada_id, ordem)
    return round(100 * certos / total)


def estrelas(nota):
    """3 estrelas com 100, 2 com 80 ou mais, 1 com 60 ou mais e nenhuma abaixo disso."""
    return 3 if nota >= 100 else 2 if nota >= NOTA_BOA else 1 if nota >= 60 else 0


def estrelas_em_texto(quantas):
    return "★" * quantas + "☆" * (3 - quantas)


def veredito(nota):
    if nota >= 100:
        return "Ordem perfeita: é a ordem que as regras dão."
    if nota >= NOTA_BOA:
        return "Boa ordem: poucos pares ficaram trocados."
    if nota >= 60:
        return "Dá para melhorar: veja a explicação dos chamados que ficaram fora do lugar."
    return "Ainda há muita coisa fora do lugar: leia “Como o app decide” e a explicação de cada chamado."


def conta_da_nota(r):
    return f"{r.certos} de {r.total} pares de chamados ficaram na ordem relativa certa = {r.nota} de 100."


def conferir(rodada_id, ordem):
    """Confere a ordem completa dos 5 chamados, sem gravar nada: a nota por pares, as estrelas, a ordem de referência e a explicação de cada chamado. Ordem que não é
    completa, repete ou tem chamado de outra rodada: ValueError."""
    r = rodada(rodada_id)
    certos, total = pares_certos(r.id, ordem)
    nota = round(100 * certos / total)
    return Resultado(r, ordem_valida(r.id, ordem, completa=True), ordem_de_referencia(r.id), certos, total, nota, estrelas(nota), explicar(r.id))


# --- Os textos: fatos, "por que" e comparação ---
def fatos(c):
    """Os fatos do chamado numa linha, como aparecem na fila (impacto e urgência de 1 a 3, tipo, espera e os avisos de segurança e de pessoa importante)."""
    partes = [f"Impacto {c.impacto}", f"Urgência {c.urgencia}", NOMES_DO_TIPO[c.tipo], f"espera há {c.minutos} min"]
    if c.seguranca:
        partes.append("⚠ suspeita de invasão ou vazamento")
    if c.vip:
        partes.append("⭐ pessoa importante (VIP)")
    return " · ".join(partes)


def porque_da_prioridade(c):
    base = prioridade_pela_tabela(c.impacto, c.urgencia)
    texto = f"Impacto {c.impacto} ({NOMES_DO_IMPACTO[c.impacto]}) × urgência {c.urgencia} ({NOMES_DA_URGENCIA[c.urgencia]}) = {rotulo_com_nome(base)}."
    if c.seguranca:
        final = prioridade(c)
        texto += (f" Suspeita de invasão ou vazamento sobe um nível: {rotulo_com_nome(final)}." if final != base
                  else f" Suspeita de invasão ou vazamento sobe um nível, mas já era {rotulo(base)} e a prioridade nunca passa disso.")
    return texto


def _folga_em_texto(c):
    f = folga(c)
    return f"faltam {f} min" if f > 0 else "o prazo acaba agora" if f == 0 else f"o prazo estourou há {-f} min"


def _motivo(a, b):
    """Por que `a` vai antes de `b`, pelo critério que decide entre os dois."""
    criterio, pa, pb = criterio_entre(a, b), prioridade(a), prioridade(b)
    if criterio == "prioridade":
        return f"o chamado {a.id} tem prioridade maior ({rotulo(pa)} contra {rotulo(pb)})"
    if criterio == "tipo":
        mais_perto = ", mesmo com o prazo da requisição mais perto de acabar" if folga(b) < folga(a) else ""
        return f"os dois são {rotulo(pa)}, mas o chamado {a.id} é incidente (algo que parou) e o {b.id} é requisição (algo novo): incidente vai antes{mais_perto}"
    if criterio == "prazo":
        return f"os dois são {rotulo(pa)} do mesmo tipo e o prazo do chamado {a.id} acaba antes ({_folga_em_texto(a)}; no {b.id}, {_folga_em_texto(b)})"
    return f"os dois são iguais em prioridade, tipo e prazo, e o chamado {a.id} chegou primeiro (número menor)"


def explicar(rodada_id):
    """Uma explicação para cada chamado, na ordem de referência: a conta da prioridade, o prazo, o aviso sobre pessoa importante e sobre insistência, por que vai nessa
    posição e a frase escrita à mão sobre a armadilha, quando há."""
    ordenados = ordenar(rodada(rodada_id).chamados)
    explicacoes = []
    for n, c in enumerate(ordenados):
        p = prioridade(c)
        partes = [porque_da_prioridade(c)]
        if c.vip:
            partes.append(f"Pedido de pessoa importante (VIP): a prioridade não muda, só a comunicação: avise a pessoa e informe o prazo.")
        partes.append(f"Prazo de treino de {rotulo(p)}: {prazo(c)} min; espera há {c.minutos} min, então {_folga_em_texto(c)}.")
        if c.barulho == 3 and p >= 3:
            partes.append("Insistir não muda a prioridade.")
        elif c.barulho == 1 and p <= 2:
            partes.append("Pedir com calma não quer dizer que o problema é pequeno.")
        partes.append(f"Vai primeiro: {_motivo(c, ordenados[1])}." if n == 0 else f"Vem depois do chamado {ordenados[n - 1].id}: {_motivo(ordenados[n - 1], c)}.")
        if c.dica:
            partes.append(c.dica)
        explicacoes.append(Explicacao(n + 1, c, p, f"{n + 1}º · {c.id} · {c.titulo} — {rotulo_com_nome(p)}", " ".join(partes)))
    return explicacoes


def descricao_curta(rodada_id, chamado_id):
    c = chamado(rodada_id, chamado_id)
    return f"{c.id} · {rotulo(prioridade(c))} · {c.titulo}"


def linhas_da_comparacao(rodada_id, ordem):
    """As linhas da tabela 'sua ordem × ordem de referência': (posição, o seu chamado, o chamado de referência)."""
    ordem = ordem_valida(rodada_id, ordem, completa=True)
    return [(f"{n}º", descricao_curta(rodada_id, meu), descricao_curta(rodada_id, certo)) for n, (meu, certo) in enumerate(zip(ordem, ordem_de_referencia(rodada_id)), 1)]


def linhas_da_matriz():
    """As linhas da tabela impacto × urgência, do maior impacto para o menor: ('3 · a empresa toda, ou pacientes afetados', 'P3', 'P2', 'P1'), ..."""
    return [(f"{i} · {NOMES_DO_IMPACTO[i]}",) + tuple(rotulo(MATRIZ[(i, u)]) for u in (1, 2, 3)) for i in (3, 2, 1)]


# --- A melhor nota de cada rodada (único dado guardado no banco do app) ---
def melhor_nota(rodada_id):
    """A melhor nota guardada da rodada (0 a 100), ou None se ainda não foi feita (ou se o valor guardado estiver estragado)."""
    rodada(rodada_id)
    try:
        valor = int(cand_db.meta_obter(PREFIXO + rodada_id) or "")
    except ValueError:
        return None
    return valor if 0 <= valor <= 100 else None


def registrar(rodada_id, nota):
    """Guarda a nota se for a melhor até agora (só o número vai para o banco: nunca a ordem escolhida) e devolve a melhor nota."""
    # shortcut: guarda só a melhor nota, sem o histórico das tentativas; guardar cada uma se a janela passar a mostrar a evolução
    rodada(rodada_id)
    if not isinstance(nota, int) or isinstance(nota, bool) or not 0 <= nota <= 100:
        raise ValueError("nota inválida")
    melhor = max(nota, melhor_nota(rodada_id) or 0)
    cand_db.meta_salvar(PREFIXO + rodada_id, melhor)
    return melhor


def progresso():
    """{'total', 'feitas', 'boas'}: quantas rodadas existem, quantas já têm nota e quantas têm nota BOA ou mais."""
    notas = [melhor_nota(r.id) for r in RODADAS]
    return {"total": len(RODADAS), "feitas": sum(n is not None for n in notas), "boas": sum(n is not None and n >= NOTA_BOA for n in notas)}


def nota_em_texto(nota):
    """A melhor nota para a lista de rodadas: 'Ainda não feita' ou 'Melhor nota: 90 de 100 ★★☆'."""
    return "Ainda não feita" if nota is None else f"Melhor nota: {nota} de 100 {estrelas_em_texto(estrelas(nota))}"
