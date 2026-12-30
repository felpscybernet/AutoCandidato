"""Perguntas para o recrutador e sinais de alerta, para o fim da entrevista de TI (“você tem alguma pergunta?”). Em 6 tipos de vaga (suporte, infraestrutura,
desenvolvimento, dados, segurança e nuvem) o app dá as boas perguntas em 5 grupos, cada uma com o porquê e como é uma boa resposta, e os sinais de alerta, cada
um com o que pode significar e como perguntar sem soar mal; mais 8 perguntas e 6 sinais que servem para qualquer vaga. Você marca “Quero perguntar” (o roteiro
tem no máximo 8 perguntas) e “Percebi isto” (a orientação depende de quantos sinais você marcou) e copia o roteiro e os sinais. Tudo local, sem IA e sem
internet: o conteúdo é um guia geral escrito aqui, que não consulta empresa nenhuma. No banco do app ficam só as caixinhas marcadas (o texto nunca é digitado
nem guardado). Sinal de alerta é motivo para perguntar mais, não prova de nada."""
from collections import namedtuple

import modules.candidaturas as cand_db

PREFIXO = "perguntas_recrutador:"  # Chaves no banco do app: perguntas_recrutador:<perfil>:p:<pergunta> e perguntas_recrutador:<perfil>:s:<sinal>, com "1" ou "0"
LIMITE_ROTEIRO = 8  # Ninguém faz 20 perguntas numa entrevista
Grupo = namedtuple("Grupo", "id nome")
Pergunta = namedtuple("Pergunta", "id grupo texto por_que boa_resposta")
Sinal = namedtuple("Sinal", "id observar significa como_perguntar")
Perfil = namedtuple("Perfil", "id emoji nome resumo perguntas sinais")
Orientacao = namedtuple("Orientacao", "nivel titulo texto")

GRUPOS = (Grupo("rotina", "A rotina e a equipe"), Grupo("ferramentas", "Ferramentas e tecnologias"), Grupo("crescimento", "Crescimento e treinamento"),
          Grupo("processo", "Processo seletivo e próximos passos"), Grupo("remuneracao", "Remuneração e condições"))
ROTULOS = {"por_que": "Por que perguntar:", "boa": "Uma boa resposta parece:", "significa": "O que pode significar:", "como": "Como perguntar sem soar mal:"}
AVISO_CURTO = "Sinal de alerta é motivo para perguntar mais, não prova de nada."
AVISO = (AVISO_CURTO + " Muita empresa boa tem um ou outro sinal por falta de organização. As perguntas e os sinais são um guia geral, escritos aqui sem consultar "
         "nenhuma empresa nem nenhuma lei; cada empresa e cada contrato é diferente. Dúvida sobre contrato ou direitos: converse com o sindicato da sua categoria ou "
         "com um profissional de direito do trabalho. A decisão de aceitar ou não uma vaga é sempre sua.")
AVISO_DECIFRADOR = ("Para ler o texto de um anúncio e achar os sinais que já aparecem nele, use também a função “Decifrar vaga de TI”. Esta é para a conversa "
                    "com a empresa: na entrevista, na troca de mensagens e na proposta.")
MENSAGEM_DO_LIMITE = (f"Você já marcou {LIMITE_ROTEIRO} perguntas, que é o máximo do roteiro: ninguém faz 20 perguntas numa entrevista. "
                      "Desmarque uma para escolher outra.")


class LimiteDoRoteiro(ValueError):
    """O roteiro já tem LIMITE_ROTEIRO perguntas marcadas; a mensagem já vem em português simples e gentil."""


# --- As perguntas e os sinais que servem para qualquer vaga ---
# Os textos são todos escritos aqui, em termos gerais: nenhum cita empresa, pessoa, produto, preço ou data. Cada sinal diz “pode” porque quase todo
# sinal tem uma explicação inocente; o que importa é perguntar com calma e pedir por escrito.
PERGUNTAS_GERAIS = (
    Pergunta("ger_dia", "rotina", "Como é um dia comum nessa vaga e o que se espera de mim nos primeiros 90 dias?",
             "Mostra que você pensa em entregar resultado e deixa claro o que a empresa espera de verdade, que às vezes é diferente do anúncio.",
             "Descreve tarefas concretas e metas realistas para o começo, como conhecer os sistemas e assumir as tarefas aos poucos."),
    Pergunta("ger_equipe", "rotina", "Quantas pessoas tem a equipe e para quem eu vou responder?",
             "Você descobre se será a única pessoa da área, quem define as prioridades e a quem pode pedir ajuda.",
             "Fala do tamanho da equipe e do cargo de quem lidera e explica como as tarefas são distribuídas."),
    Pergunta("ger_porque", "rotina", "Por que essa vaga está aberta: a equipe está crescendo ou alguém saiu?",
             "É a forma mais simples de entender se há crescimento ou troca frequente de pessoas, e por quê.",
             "A resposta é direta e tranquila, como “a equipe cresceu” ou “a pessoa foi promovida”, sem evasivas."),
    Pergunta("ger_ferramentas", "ferramentas", "Quais ferramentas e sistemas eu vou usar no dia a dia?",
             "Mostra o que você vai aprender e se precisa estudar alguma coisa antes de começar.",
             "Cita as ferramentas pelo nome e diz para que servem; se você não conhece alguma, dizem que dão treinamento."),
    Pergunta("ger_treino", "crescimento", "Que cursos, treinamentos ou certificações a empresa costuma apoiar?",
             "Mostra o seu interesse em crescer e revela se a empresa investe nas pessoas ou só cobra resultado.",
             "Dá exemplos reais, como tempo para estudar ou ajuda de custo, em vez de uma promessa vaga."),
    Pergunta("ger_etapas", "processo", "Quais são as próximas etapas e em quanto tempo eu recebo uma resposta?",
             "Evita a ansiedade da espera e deixa claro o que vem a seguir.",
             "Diz quantas etapas faltam, quem participa e um prazo aproximado, e avisa mesmo quando a resposta é não."),
    Pergunta("ger_conhecer", "processo", "Posso conversar com quem vai ser meu gestor ou com alguém da equipe antes de decidir?",
             "Falar com quem vai trabalhar com você ajuda a decidir com mais segurança.",
             "Topam marcar essa conversa sem resistência e respondem com franqueza."),
    Pergunta("ger_condicoes", "remuneracao", "Qual é o tipo de contrato, a faixa salarial e quais são os benefícios?",
             "São as condições básicas da proposta: saber cedo evita perder tempo e ajuda a comparar vagas.",
             "Responde com clareza (CLT, PJ ou outro), diz a faixa e lista os benefícios, e aceita passar tudo por escrito."),
)
SINAIS_GERAIS = (
    Sinal("ger_reabre", "A vaga reabre toda hora ou você já viu o mesmo anúncio várias vezes nos últimos meses.",
          "Pode ser que a empresa esteja crescendo, mas também pode indicar troca frequente de pessoas, expectativas pouco realistas ou dificuldade de manter quem entra.",
          "Notei que essa vaga já apareceu outras vezes. Ela é nova ou houve troca de pessoas? Como a equipe mudou no último ano?"),
    Sinal("ger_evasiva", "Você pergunta por que a vaga abriu ou quanto tempo as pessoas ficam, e a resposta é vaga ou muda de assunto.",
          "Troca frequente de pessoas costuma ter motivo, como carga de trabalho, salário ou gestão, e uma resposta que foge pode esconder isso. Também pode ser só falta de preparo de quem conversa com você.",
          "Quanto tempo, em média, as pessoas ficam na equipe? Posso conversar com alguém que trabalha lá?"),
    Sinal("ger_a_combinar", "O salário fica “a combinar” até o fim do processo, sem faixa e sem tipo de contrato.",
          "Sem uma faixa, você pode gastar semanas no processo e descobrir no fim que a proposta não cabe para você. Algumas empresas só definem o valor depois de conhecer a pessoa, o que é possível, mas vale ter uma faixa antes.",
          "Para eu me organizar, qual é a faixa salarial prevista para essa vaga? Pode ser aproximada."),
    Sinal("ger_pj_horario", "A vaga é PJ, mas pede horário fixo, chefe direto e exclusividade.",
          "O contrato PJ costuma ter liberdade de horário e de atender outros clientes. Com horário fixo, ordens diretas e exclusividade, a relação pode lembrar um emprego sem os direitos da CLT; vale entender o que você ganha e o que perde.",
          "O contrato é PJ mesmo? Posso definir o meu horário e atender outros clientes? Como ficam férias, 13º e impostos no valor combinado?"),
    Sinal("ger_teste_longo", "O teste de trabalho leva vários dias, sem critérios claros, ou parece um serviço real da empresa.",
          "Um teste longo toma muito do seu tempo e, se o resultado vira trabalho real da empresa, você pode estar produzindo de graça. Testes razoáveis costumam ser curtos, com tema fictício e com retorno depois.",
          "Quanto tempo é esperado para o teste e como ele será avaliado? O tema e os dados são fictícios? Eu recebo um retorno depois?"),
    Sinal("ger_pressa", "Pedem decisão na hora: “a proposta vale só hoje” ou “não precisa pensar”.",
          "Pressão para aceitar sem tempo de ler pode esconder pontos que não resistem a uma leitura calma. Propostas sérias costumam dar um prazo razoável para você pensar e ler o contrato.",
          "Agradeço a proposta. Posso receber por escrito e responder em alguns dias, depois de ler com calma?"),
)

# --- Os 6 tipos de vaga ---
# shortcut: o conteúdo é fixo no código (a pessoa não cria nem edita perguntas) e geral, sem consultar empresa nem lei; melhorar se pedirem perguntas próprias ou uma revisão por profissionais de cada área
PERFIS = (
    Perfil("suporte", "🖥", "Suporte e help desk (N1 e N2)", "Atender usuários, resolver chamados e cuidar de computadores, impressoras, acessos e senhas.", (
        Pergunta("sup_volume", "rotina", "Quantos chamados a equipe atende por dia e quais são os pedidos mais comuns?",
                 "Dá uma ideia do ritmo de trabalho e do tipo de problema que você vai resolver.",
                 "Dá uma ordem de grandeza e exemplos reais, como senha, impressora, acesso e lentidão, sem esconder os dias mais cheios."),
        Pergunta("sup_niveis", "rotina", "Como o atendimento é dividido em N1, N2 e N3 e o que cada nível resolve?",
                 "Mostra até onde vai a sua responsabilidade e para quem você passa o que não consegue resolver.",
                 "Explica o que o N1 resolve sozinho, quando passa para o N2 e quem recebe o que o N2 não resolve."),
        Pergunta("sup_local", "rotina", "O atendimento é remoto, presencial ou misto, e em quantos locais eu atenderia?",
                 "Define se haverá deslocamento, quanto tempo você passa na estrada e que tipo de problema vai encontrar.",
                 "Diz como o trabalho se divide entre remoto e presencial, quais são os locais e como o deslocamento é organizado."),
        Pergunta("sup_sistema", "ferramentas", "Qual sistema de chamados vocês usam e como os pedidos chegam: portal, e-mail, telefone ou mensagem?",
                 "Chamado registrado deixa o trabalho organizado e possível de medir; sem sistema, tudo vira recado.",
                 "Existe uma ferramenta de fila e todo pedido vira chamado com prazo e responsável, mesmo os que chegam por telefone."),
        Pergunta("sup_remoto", "ferramentas", "Quais ferramentas de acesso remoto e de gestão dos computadores vocês usam?",
                 "Você vê o que vai aprender e se dá para resolver muita coisa sem sair do lugar.",
                 "Cita as ferramentas e explica as regras de uso, como pedir a permissão do usuário antes de entrar na máquina."),
        Pergunta("sup_parque", "ferramentas", "Quais sistemas e equipamentos eu vou atender: Windows, Linux, Mac, impressoras, celulares?",
                 "Mostra o que estudar antes e se o ambiente é padronizado ou cheio de exceções.",
                 "Lista os principais sistemas e diz se existe um padrão de máquinas e programas e um inventário atualizado."),
        Pergunta("sup_base", "crescimento", "Existe uma base de conhecimento com o passo a passo dos problemas mais comuns?",
                 "Ajuda a aprender rápido e mostra se a equipe tem o hábito de registrar as soluções.",
                 "Existe uma base viva, usada no dia a dia, e as pessoas são incentivadas a atualizá-la."),
        Pergunta("sup_carreira", "crescimento", "Como é o caminho do N1 para o N2 e o que conta para a promoção?",
                 "Mostra se há plano de crescimento e o que você precisa aprender para subir de nível.",
                 "Descreve critérios claros, como treinamentos e tarefas, e dá exemplos de quem já subiu de nível."),
        Pergunta("sup_treino", "crescimento", "A empresa apoia cursos e certificações de suporte e de infraestrutura?",
                 "Cursos e certificações ajudam a crescer, e saber se há apoio pode mudar a sua decisão.",
                 "Cita um apoio real, como tempo para estudar ou ajuda de custo, e dá um exemplo recente."),
        Pergunta("sup_avaliacao", "processo", "Como será a avaliação técnica: perguntas, prática no computador ou simulação de atendimento?",
                 "Assim você treina o formato certo antes da etapa.",
                 "Explica o formato e a duração e diz o que será avaliado, como o raciocínio e a comunicação, e não só a memória."),
        Pergunta("sup_quem", "processo", "Quem vai me entrevistar nas próximas etapas: o gestor, a equipe técnica ou o RH?",
                 "Você sabe com quem falar de assuntos técnicos e com quem falar das condições de trabalho.",
                 "Diz quem participa de cada etapa, com o cargo, e como se preparar para cada conversa."),
        Pergunta("sup_integracao", "processo", "Se eu entrar na equipe, como é a integração: treinamento, acompanhamento e data de início?",
                 "O começo mostra como a empresa trata quem chega.",
                 "Descreve um plano de entrada, com alguém mais experiente acompanhando nas primeiras semanas."),
        Pergunta("sup_escala", "remuneracao", "Existe plantão ou atendimento fora do horário? Como é a escala e como é pago ou compensado?",
                 "O plantão muda a sua rotina e o seu descanso, então precisa estar claro e combinado desde o início.",
                 "Existe escala em rodízio, regra escrita e adicional ou folga combinados antes da contratação."),
        Pergunta("sup_equipamento", "remuneracao", "Quais equipamentos a empresa fornece e há ajuda de custo para transporte ou internet?",
                 "Evita pagar do próprio bolso para poder trabalhar.",
                 "A empresa fornece o necessário e explica os auxílios, como transporte, alimentação e internet, se o trabalho for remoto."),
        Pergunta("sup_jornada", "remuneracao", "Qual é o horário e a escala de trabalho, e como funcionam a hora extra e o banco de horas?",
                 "Mostra se a jornada combina com a sua vida e como o tempo extra é tratado.",
                 "Diz o horário e a escala com clareza e explica que a hora extra é paga ou compensada, conforme o contrato."),
    ), (
        Sinal("sup_plantao", "Plantão ou sobreaviso sem adicional e sem regra clara de escala.",
              "O tempo em que você fica à disposição pode não ser pago nem compensado, e a escala pode cair sempre nas mesmas pessoas. Cada empresa tem as suas regras; o importante é estar escrito.",
              "Como funciona a escala de plantão ou sobreaviso? Há adicional ou folga para compensar, e isso está no contrato?"),
        Sinal("sup_sem_fila", "Os pedidos chegam por recado, mensagem ou “pessoalmente”, sem sistema de chamados nem fila.",
              "Sem registro, é difícil saber o que é mais urgente, o que já foi feito e quanto trabalho existe de verdade. Pode ser só uma empresa pequena que ainda não organizou isso.",
              "Como os pedidos chegam e ficam registrados? Existe um sistema de chamados ou uma fila de prioridades?"),
        Sinal("sup_faz_tudo", "A vaga junta suporte, rede, servidores, câmeras, telefonia e até compras, sem escopo definido.",
              "Pode ser uma vaga que reúne várias funções numa pessoa só, com o salário de uma só. Em empresas pequenas isso é comum, mas vale saber o que é principal e o que é eventual.",
              "Qual é a atividade principal da vaga e o que é eventual? Existe alguém que cuida de rede, servidores e telefonia, ou isso fica comigo?"),
        Sinal("sup_tudo_urgente", "Tudo é “urgente” e não há prioridades nem prazos combinados para os chamados.",
              "Sem prioridades e prazos, o atendimento vira apagar incêndio e a cobrança tende a cair sobre quem atende. Pode ser que a empresa ainda esteja definindo isso.",
              "Existe uma tabela de prioridades e de prazos de atendimento? Quem decide o que vem primeiro quando há vários pedidos?"),
        Sinal("sup_sozinho", "Você seria a única pessoa de TI, sem ninguém para escalar e sem nada documentado.",
              "Ser a única pessoa de TI aumenta a pressão e o risco de ser cobrado por problemas que você não tem como resolver. Às vezes é a chance de aprender rápido, desde que haja apoio.",
              "Quando surge um problema que eu não resolvo, a quem eu recorro? Há um fornecedor, uma consultoria ou uma pessoa de apoio?"),
        Sinal("sup_admin_todos", "Todo mundo na empresa usa o computador como administrador, sem regras de acesso.",
              "Isso facilita instalar qualquer coisa e também facilita vírus e erros, o que gera mais chamados. Pode indicar que a empresa ainda não tem uma política de segurança.",
              "Os usuários têm permissão de administrador nos computadores? Há regras sobre o que pode ser instalado?"),
        Sinal("sup_sem_escalonamento", "Ninguém sabe dizer o que o N1 pode resolver e para quem passar o que ele não resolve.",
              "Sem esse limite, o N1 pode virar um “faz tudo” e ser cobrado por problemas que não são do nível dele. Vale entender onde acaba a sua responsabilidade.",
              "O que o N1 resolve sozinho e para quem eu escalo o resto? Isso está documentado?"),
        Sinal("sup_sem_documentacao", "Não há inventário dos equipamentos nem documentação: o conhecimento está na cabeça de uma pessoa.",
              "Quem entra precisa descobrir tudo sozinho e, se a pessoa que sabe sair, o conhecimento vai junto. Pode ser uma boa oportunidade de organizar, mas pede paciência.",
              "Existe um inventário dos computadores e uma base de conhecimento? Posso contar com alguém para me apresentar o ambiente?"),
        Sinal("sup_meta_so_numero", "A meta é só o número de chamados fechados por hora, sem olhar a qualidade nem a satisfação.",
              "Meta só de volume pode levar a fechar chamado sem resolver e a atender com pressa. Também pode ser só o começo de uma medição que ainda vai ser ajustada.",
              "Como o desempenho é medido: só pela quantidade de chamados ou também pela qualidade e pela satisfação do usuário?"),
        Sinal("sup_deslocamento", "O trabalho exige ir a várias unidades, mas ninguém fala em transporte ou em tempo de deslocamento.",
              "O tempo na estrada e o custo do transporte podem pesar no seu dia e no seu bolso se não estiverem combinados.",
              "Como funciona o deslocamento entre unidades? O tempo conta como trabalho e há vale-transporte, ajuda de custo ou veículo da empresa?"),
        Sinal("sup_equipamento_proprio", "Esperam que você use o seu próprio computador, celular ou carro sem ajuda de custo.",
              "Usar equipamento pessoal sem compensação pode passar o custo do trabalho para você e deixar dados da empresa em aparelhos seus. Em alguns casos há ajuda, que deve estar combinada.",
              "A empresa fornece computador e celular de trabalho? Se eu usar os meus, existe ajuda de custo?"),
    )),
    Perfil("infra", "🔌", "Infraestrutura, redes e servidores", "Cuidar da rede, dos servidores, do backup e dos acessos para a empresa funcionar todo dia.", (
        Pergunta("inf_escopo", "rotina", "Quais áreas eu cuidaria: rede, servidores, telefonia, câmeras? Há equipe para cada uma?",
                 "Evita descobrir depois que a vaga junta várias funções.",
                 "Delimita as áreas da vaga e diz quem cuida do que é de outra área ou de fornecedor."),
        Pergunta("inf_tamanho", "rotina", "Qual é o tamanho do ambiente: quantos servidores, locais e usuários?",
                 "Dá a dimensão da responsabilidade e da complexidade do trabalho.",
                 "Responde com números aproximados e consegue descrever o ambiente de forma simples."),
        Pergunta("inf_mudancas", "rotina", "Como são tratados os incidentes e as mudanças? Existe um processo e uma janela de manutenção?",
                 "Mostra se as mudanças são planejadas ou feitas no susto.",
                 "As mudanças são registradas e avisadas, com horário combinado e um plano para voltar atrás."),
        Pergunta("inf_tecnologias", "ferramentas", "Quais sistemas operacionais, equipamentos de rede e fabricantes vocês usam?",
                 "Você vê o que estudar e se o ambiente é moderno ou antigo.",
                 "Cita o que usam e diz se há planos de atualizar as partes mais antigas."),
        Pergunta("inf_monitoramento", "ferramentas", "Como vocês monitoram o ambiente e quem recebe os alertas?",
                 "Monitoramento é sinal de maturidade; sem ele, o problema aparece quando o usuário reclama.",
                 "Existe uma ferramenta de monitoramento, com alertas por e-mail ou mensagem e uma regra de quem atende."),
        Pergunta("inf_backup", "ferramentas", "Como funciona o backup e quando foi feito o último teste de restauração?",
                 "Um backup só vale se alguém já conseguiu restaurar; perguntar isso mostra experiência.",
                 "Fala da frequência, de onde ficam as cópias e de testes de restauração que acontecem e ficam registrados."),
        Pergunta("inf_documentacao", "crescimento", "Existe documentação da rede e dos servidores, como diagramas, inventário e procedimentos?",
                 "Documentar evita que o conhecimento fique na cabeça de uma pessoa só.",
                 "A documentação é atualizada e quem chega aprende com ela."),
        Pergunta("inf_laboratorio", "crescimento", "Existe um ambiente de laboratório onde eu possa aprender e testar mudanças antes de aplicar?",
                 "Testar fora do ambiente real é mais seguro e ajuda a aprender.",
                 "Têm um laboratório ou máquinas virtuais e incentivam testar antes de mudar."),
        Pergunta("inf_certificacoes", "crescimento", "A empresa apoia certificações e cursos de redes, servidores ou nuvem?",
                 "Mostra se há investimento na carreira de infraestrutura e plano de crescimento.",
                 "Apoia com tempo, ajuda de custo ou pagamento e cita exemplos recentes."),
        Pergunta("inf_avaliacao", "processo", "A avaliação técnica terá prática, como configurar algo ou resolver um cenário de rede?",
                 "Você treina o formato certo antes da etapa.",
                 "Explica o formato e o tempo e deixa claro que não é preciso decorar comandos."),
        Pergunta("inf_conversa", "processo", "Posso conversar com quem cuida da infraestrutura hoje e fazer perguntas técnicas?",
                 "Quem faz o trabalho responde melhor sobre o dia a dia.",
                 "Topam essa conversa e a pessoa responde sem rodeios, inclusive sobre os pontos difíceis."),
        Pergunta("inf_acessos", "processo", "Como é a integração: quando eu recebo os acessos e quem me acompanha nas primeiras semanas?",
                 "Acesso a servidores exige confiança e organização, e a entrada mostra como a empresa trabalha.",
                 "Os acessos são liberados por etapas, com regras claras e o acompanhamento de alguém experiente."),
        Pergunta("inf_sobreaviso", "remuneracao", "Existe sobreaviso ou plantão? Com que frequência e como é pago ou compensado?",
                 "Em infraestrutura é comum ser chamado fora do horário; isso precisa estar combinado desde o início.",
                 "Há rodízio, regra escrita e adicional ou folga combinados antes da contratação."),
        Pergunta("inf_madrugada", "remuneracao", "As manutenções acontecem fora do horário, à noite ou no fim de semana? Como isso é compensado?",
                 "Muitas mudanças em infraestrutura são feitas fora do horário comercial, e você precisa saber como isso afeta a sua rotina.",
                 "Dizem com que frequência acontece e dão folga ou pagamento combinados."),
        Pergunta("inf_regime", "remuneracao", "Qual é o regime de trabalho, presencial, híbrido ou remoto, e como é o acesso remoto aos servidores?",
                 "Define onde você vai trabalhar e como resolve problemas fora do escritório.",
                 "Explica o regime e as regras de acesso remoto, com segurança e equipamentos fornecidos."),
    ), (
        Sinal("inf_plantao", "Sobreaviso para servidores ou rede sem regra clara de escala e sem adicional.",
              "Quem cuida da infraestrutura costuma ser chamado quando algo cai; sem regra, você pode ficar disponível o tempo todo, sem pagamento nem folga.",
              "Como é a escala de sobreaviso, com que frequência acontece e como é paga ou compensada? Isso está no contrato?"),
        Sinal("inf_admin_todos", "Muita gente tem acesso de administrador aos servidores ou à rede, e as senhas são compartilhadas.",
              "Acesso demais dificulta saber quem mudou o quê e aumenta o risco de erro e de incidente. Em caso de problema, você pode ser cobrado por algo que outra pessoa fez.",
              "Quem tem acesso de administrador e como as mudanças são registradas? As senhas são individuais?"),
        Sinal("inf_backup_sem_teste", "Existe backup, mas ninguém lembra quando a restauração foi testada pela última vez.",
              "Um backup que nunca foi restaurado pode não funcionar na hora em que for preciso, e a responsabilidade costuma cair em quem cuida da infraestrutura.",
              "Com que frequência o backup é testado e onde ficam as cópias? Existe um registro dos testes de restauração?"),
        Sinal("inf_sem_janela", "As mudanças são feitas direto no ambiente real, no horário comercial, sem aviso nem janela de manutenção.",
              "Mudar sem planejar aumenta o risco de queda e de cobrança em cima de quem fez a mudança. Pode ser também um ambiente pequeno que ainda não formalizou isso.",
              "Como as mudanças são planejadas e avisadas? Existe uma janela de manutenção e um plano para voltar atrás?"),
        Sinal("inf_sem_doc", "Não existe diagrama da rede nem inventário, e só uma pessoa sabe como tudo funciona.",
              "Se essa pessoa sai, o conhecimento vai junto, e quem entra gasta semanas descobrindo o ambiente, sem apoio. Pode ser uma boa chance de organizar, se houver tempo para isso.",
              "Existe documentação da rede e dos servidores? Quem vai me ensinar o ambiente nas primeiras semanas?"),
        Sinal("inf_obsoleto", "Servidores e equipamentos antigos, sem atualização nem suporte, e sem orçamento para trocar.",
              "Equipamento fora de suporte quebra mais, é mais difícil de proteger e tende a gerar sobreaviso e cobrança. Pode haver um plano de troca que ainda não foi dito.",
              "Existe um plano de atualização ou de troca dos equipamentos e sistemas mais antigos? Há orçamento previsto?"),
        Sinal("inf_sem_monitoramento", "Não há monitoramento: a equipe só descobre que algo caiu quando um usuário reclama.",
              "Sem monitoramento, os problemas aparecem tarde e o atendimento vira correria. Pode ser uma lacuna que você ajudaria a resolver, desde que haja apoio e ferramentas.",
              "Como vocês sabem que um serviço caiu? Existe alguma ferramenta de monitoramento e de alertas?"),
        Sinal("inf_sem_teste", "Não existe ambiente de teste nem plano de volta: toda mudança vai direto para o ambiente real.",
              "Sem um lugar para testar, qualquer erro pode afetar todo mundo ao mesmo tempo, e a pressão tende a recair sobre quem fez a mudança.",
              "Existe um ambiente de teste ou de laboratório? Como vocês validam uma mudança antes de aplicar?"),
        Sinal("inf_faz_tudo", "A vaga mistura rede, servidores, telefonia, câmeras, suporte e compras, sem escopo definido.",
              "Pode ser uma vaga que reúne várias funções numa só, com o salário de uma só. Em empresas pequenas é comum, mas vale saber o que é prioridade.",
              "Quais áreas eu assumiria de verdade e quais são de outras pessoas ou de fornecedores? Qual é a prioridade entre elas?"),
        Sinal("inf_unico", "Você seria a única pessoa da infraestrutura, sem substituto para férias, folgas e doenças.",
              "Ser o ponto único de conhecimento significa estar sempre disponível. Se algo cair nas suas folgas, a cobrança pode vir; vale combinar quem cobre as ausências.",
              "Se eu estiver de férias ou doente, quem cuida da infraestrutura? Existe um fornecedor de apoio?"),
        Sinal("inf_sem_autonomia", "Cobram você por tudo, mas as compras e as decisões dependem de outras pessoas e demoram.",
              "Responsabilidade sem poder de decisão gera frustração: você pode ser cobrado por problemas cujas soluções não pode aprovar nem comprar.",
              "Como funcionam as aprovações de compra e de mudança? Quem decide e em quanto tempo costuma sair uma resposta?"),
    )),
    Perfil("dev", "💻", "Desenvolvimento de software", "Programar, testar e manter sistemas, sites e aplicativos, em equipe.", (
        Pergunta("dev_organizacao", "rotina", "Como a equipe de desenvolvimento é organizada e quem define as prioridades?",
                 "Mostra se alguém decide o que vem primeiro ou se tudo é urgente.",
                 "Há um responsável pelo produto ou pelas prioridades e um jeito claro de organizar as tarefas."),
        Pergunta("dev_metodo", "rotina", "Como vocês trabalham: ciclos curtos, quadro de tarefas, reuniões diárias? Quanto tempo vai para reuniões?",
                 "Mostra o ritmo da equipe e quanto tempo sobra para programar.",
                 "Descrevem um jeito simples de trabalhar, com reuniões curtas e tempo protegido para o trabalho de foco."),
        Pergunta("dev_produto", "rotina", "Em qual produto ou sistema eu vou trabalhar e quem usa?",
                 "Entender o produto ajuda a ver se o trabalho tem propósito e em que fase ele está.",
                 "Explica o produto, os usuários e a fase em que ele está, sem rodeios."),
        Pergunta("dev_tecnologias", "ferramentas", "Quais linguagens, frameworks e bancos de dados vocês usam e como cuidam das atualizações?",
                 "Você vê se o que a empresa usa combina com o que você sabe e se a tecnologia é mantida em dia.",
                 "Lista as tecnologias e explica como lidam com atualizações e com as partes antigas."),
        Pergunta("dev_revisao", "ferramentas", "Vocês usam controle de versão e revisão de código antes de publicar uma mudança?",
                 "A revisão de código é um bom sinal de qualidade e uma ótima forma de aprender.",
                 "Toda mudança passa pela revisão de outra pessoa e o histórico fica registrado."),
        Pergunta("dev_publicacao", "ferramentas", "Existem testes automáticos? Como uma mudança chega à produção?",
                 "Mostra se publicar é uma rotina tranquila ou um momento de risco.",
                 "Explicam um caminho repetível, com testes e um jeito de voltar atrás se der errado."),
        Pergunta("dev_mentoria", "crescimento", "Quem me acompanha nas primeiras semanas e como é o contato com pessoas mais experientes?",
                 "Quem entra sem apoio demora mais para render e erra mais.",
                 "Há uma pessoa de referência e momentos marcados para tirar dúvidas."),
        Pergunta("dev_divida", "crescimento", "Como a equipe lida com código antigo? Existe tempo reservado para melhorar o que já existe?",
                 "Mostra se há equilíbrio entre entregar rápido e manter o código saudável.",
                 "Reservam tempo regular para melhorias e conversam abertamente sobre o que precisa ser refeito."),
        Pergunta("dev_estudo", "crescimento", "A empresa apoia cursos, eventos ou tempo de estudo para quem desenvolve?",
                 "Mostra se há espaço para evoluir e se a empresa valoriza o aprendizado.",
                 "Cita um apoio real, como horas para estudar ou ajuda de custo, com exemplos recentes."),
        Pergunta("dev_teste", "processo", "O teste técnico é feito na hora ou para casa? Quanto tempo leva e como será avaliado?",
                 "Ajuda a se preparar e evita um teste longo que vira trabalho de graça.",
                 "Dizem o tempo esperado e os critérios de avaliação e dão um retorno sobre o resultado."),
        Pergunta("dev_entrevistadores", "processo", "Vou conversar com quem desenvolve no dia a dia ou só com o gestor e o RH?",
                 "Quem programa na equipe responde melhor sobre a rotina real do trabalho.",
                 "Incluem pelo menos uma pessoa do time técnico na conversa."),
        Pergunta("dev_codigo", "processo", "Posso conversar sobre a arquitetura do sistema e sobre como o código está organizado?",
                 "Conhecer o código mostra a qualidade do trabalho que você vai herdar.",
                 "Aceitam falar da arquitetura e dos desafios do sistema, mesmo sem mostrar detalhes sigilosos."),
        Pergunta("dev_regime", "remuneracao", "O trabalho é presencial, híbrido ou remoto? Há horários em que a equipe precisa estar junta?",
                 "Define como será a sua rotina e a convivência com a equipe.",
                 "Explicam o regime com clareza e o horário em que a equipe se encontra, sem exigências vagas."),
        Pergunta("dev_horas", "remuneracao", "Quando o prazo aperta, como são tratadas as horas extras e o plantão de produção?",
                 "Mostra se a pressão é uma exceção ou uma rotina.",
                 "A hora extra é rara, combinada com antecedência e paga ou compensada."),
        Pergunta("dev_contrato", "remuneracao", "O contrato tem regra sobre projetos pessoais, trabalhos extras e propriedade do código?",
                 "Evita surpresas, principalmente para quem mantém um portfólio ou um projeto próprio.",
                 "A regra é simples e clara, e você pode ler o texto antes de assinar."),
    ), (
        Sinal("dev_sem_versao", "Não usam controle de versão, ou cada pessoa altera o código direto no servidor.",
              "Sem histórico e sem revisão, um erro pode derrubar o sistema e é difícil voltar atrás; o trabalho em equipe também fica arriscado. Pode ser um time pequeno que ainda não adotou essas práticas.",
              "Como o código é versionado e como as mudanças são revisadas antes de ir para o ar?"),
        Sinal("dev_sem_teste", "Não há testes nem ambiente de homologação: o sistema é testado direto pelos usuários.",
              "Sem testes, cada mudança é um risco e os erros aparecem para o cliente. Isso costuma gerar correria e cobrança em quem publicou.",
              "Existem testes automáticos e um ambiente de homologação? Como uma mudança chega à produção?"),
        Sinal("dev_prazo_ontem", "Todo prazo é “para ontem” e fazer hora extra é a regra, não a exceção.",
              "Se a pressão é constante, o projeto pode estar mal planejado ou com gente de menos. Pode ser uma fase específica, como um lançamento, e vale perguntar até quando.",
              "Como os prazos são definidos e com que frequência a equipe faz hora extra? Como ela é paga ou compensada?"),
        Sinal("dev_sem_prioridade", "Os requisitos mudam toda hora e ninguém decide o que vem primeiro.",
              "Sem um responsável pelas prioridades, o trabalho é refeito várias vezes e o prazo nunca fecha. Pode indicar um produto ainda em descoberta.",
              "Quem define as prioridades e como as mudanças de requisito são tratadas durante um ciclo de trabalho?"),
        Sinal("dev_faz_tudo", "A vaga mistura programação, suporte, redes, design e atendimento ao cliente.",
              "Pode ser uma vaga que reúne várias funções numa só pessoa. Em empresas pequenas isso acontece, mas vale combinar o que é prioridade e o que é eventual.",
              "Qual é a parte principal do trabalho e quanto do meu tempo iria para suporte e outras tarefas?"),
        Sinal("dev_sozinho", "Você seria a única pessoa a programar, sem revisão de código e sem ninguém para tirar dúvidas.",
              "Trabalhar sem revisão nem troca de ideias desacelera o aprendizado e concentra toda a responsabilidade em você. Pode funcionar para quem já tem experiência.",
              "Quem revisa o meu código e com quem eu posso discutir as decisões técnicas?"),
        Sinal("dev_legado", "É um sistema antigo, sem documentação, que ninguém da equipe conhece bem.",
              "Você pode herdar um sistema difícil de entender e de mudar, e ser cobrado por problemas que já existiam antes. Também pode ser uma boa oportunidade de aprender, com tempo e apoio.",
              "Como está a documentação do sistema? Quem conhece o código e posso contar com essa pessoa no começo?"),
        Sinal("dev_propriedade", "O contrato reivindica tudo o que você cria, inclusive projetos pessoais fora do horário.",
              "Algumas cláusulas dão à empresa direitos amplos demais sobre o que você faz por conta própria, o que pode atrapalhar o seu portfólio. Um texto assim merece leitura calma e, se houver dúvida, a orientação de um profissional de direito.",
              "Posso ler o trecho do contrato sobre propriedade do código e sobre projetos pessoais? O que fica fora do alcance da empresa?"),
        Sinal("dev_segredos", "Senhas e chaves aparecem dentro do código ou circulam em grupos de mensagem.",
              "Isso é um risco de segurança e pode mostrar que a equipe ainda não tem boas práticas; se algo vazar, a cobrança pode cair em quem estava mexendo.",
              "Como as senhas e as chaves de acesso são guardadas? Existe alguma regra ou ferramenta para isso?"),
        Sinal("dev_metrica", "A produtividade é medida por linhas de código, horas na tela ou número de tarefas fechadas.",
              "Medidas assim incentivam fazer rápido em vez de fazer bem e podem punir quem investe em testes ou em revisão. Pode ser só o começo de um acompanhamento.",
              "Como o trabalho de desenvolvimento é acompanhado e avaliado? Quais resultados contam mais?"),
        Sinal("dev_produto_vago", "Ninguém consegue explicar com clareza o que o produto faz, quem o usa ou qual é o objetivo.",
              "Se a equipe não sabe explicar o produto, pode haver falta de direção, e o trabalho tende a mudar de rumo toda hora. Também pode ser só falta de preparo de quem conversou com você.",
              "Posso conversar com alguém do time para entender o produto, o objetivo dele e o que vem pela frente?"),
    )),
    Perfil("dados", "📊", "Dados, BI e SQL", "Organizar, consultar e analisar dados e montar relatórios e painéis que ajudam a empresa a decidir.", (
        Pergunta("dad_equipe", "rotina", "Como a área de dados é organizada e para quem eu entregaria as análises?",
                 "Mostra se existe uma equipe, quem usa o seu trabalho e a quem você responde.",
                 "Explica a estrutura da área e quem são as pessoas ou áreas que usam as análises."),
        Pergunta("dad_pedidos", "rotina", "Como chegam os pedidos de análise e quem define o que é prioridade?",
                 "Pedidos sem organização viram retrabalho e correria.",
                 "Existe um jeito claro de pedir e priorizar, com o objetivo de cada pedido explicado."),
        Pergunta("dad_tempo", "rotina", "Quanto do trabalho é análise e quanto é limpeza e preparo dos dados?",
                 "Preparar dados costuma tomar boa parte do tempo, e é bom saber disso antes de aceitar.",
                 "Respondem com honestidade que o preparo toma tempo e explicam como organizam isso."),
        Pergunta("dad_fontes", "ferramentas", "De onde vêm os dados e em quais bancos e sistemas eles ficam guardados?",
                 "Mostra a complexidade do trabalho e se os dados são confiáveis e fáceis de acessar.",
                 "Descrevem as fontes principais e quem cuida de cada uma."),
        Pergunta("dad_ferramentas", "ferramentas", "Quais ferramentas de consulta, de painéis e de automação vocês usam?",
                 "Você vê o que vai usar e o que precisa estudar antes de começar.",
                 "Citam as ferramentas e dizem se há licenças e apoio para aprender."),
        Pergunta("dad_qualidade", "ferramentas", "Existe um dono para cada base e uma documentação do que cada campo significa?",
                 "Sem isso os números mudam conforme quem calcula, e o trabalho depende de adivinhação.",
                 "Há responsáveis definidos e um dicionário de dados, mesmo que ainda em construção."),
        Pergunta("dad_decisao", "crescimento", "Pode dar um exemplo de uma análise que mudou uma decisão na empresa?",
                 "Mostra se o seu trabalho vai ser usado de verdade ou vai ficar na gaveta.",
                 "Conta um exemplo concreto, com o que foi analisado e o que mudou."),
        Pergunta("dad_revisao", "crescimento", "Quem revisa as análises e posso aprender com pessoas mais experientes da área?",
                 "A revisão evita erros e acelera o seu aprendizado.",
                 "Existe revisão por outra pessoa e espaço para trocar ideias sobre métodos."),
        Pergunta("dad_cursos", "crescimento", "A empresa apoia cursos de SQL, estatística, BI ou engenharia de dados?",
                 "Mostra se a empresa investe no crescimento de quem trabalha com dados.",
                 "Cita um apoio real, como tempo para estudar ou ajuda de custo, e dá exemplos recentes."),
        Pergunta("dad_avaliacao", "processo", "A avaliação terá um estudo de caso ou exercícios de SQL? Com que dados e em quanto tempo?",
                 "Ajuda a se preparar e evita um teste que usa dados reais da empresa como trabalho de graça.",
                 "Usa dados fictícios, tem tempo definido e critérios claros, e dá um retorno depois."),
        Pergunta("dad_negocio", "processo", "Posso conversar com quem usa os resultados das análises, na área de negócio?",
                 "Quem usa o resultado mostra se o trabalho tem valor e como é a relação com a equipe de dados.",
                 "Topam, e a pessoa fala com franqueza do que funciona e do que precisa melhorar."),
        Pergunta("dad_lgpd", "processo", "Como é controlado o acesso aos dados e como a empresa cuida da proteção de dados pessoais?",
                 "Mostra o cuidado da empresa com os dados das pessoas e as regras que você vai seguir.",
                 "Existe regra de acesso por necessidade e orientação sobre proteção de dados."),
        Pergunta("dad_sobreaviso", "remuneracao", "Existe sobreaviso para rotinas de dados que falham durante a noite?",
                 "Cargas de dados rodam de madrugada e podem falhar, então vale saber se alguém precisa atender.",
                 "Dizem se há escala e como é paga ou compensada, ou explicam que as falhas esperam o dia seguinte."),
        Pergunta("dad_regime", "remuneracao", "O trabalho é presencial, híbrido ou remoto, e quais equipamentos e licenças a empresa fornece?",
                 "Define onde e com o que você vai trabalhar.",
                 "Explicam o regime e dizem que o equipamento e as licenças necessárias são fornecidos."),
        Pergunta("dad_variavel", "remuneracao", "Existe bônus ou participação nos resultados? Como é calculado e foi pago nos últimos anos?",
                 "A parte variável pode mudar bastante o que você ganha, e entender o cálculo evita surpresas.",
                 "Explicam a regra por escrito e dizem como foi o pagamento recente."),
    ), (
        Sinal("dad_sem_dono", "Cada área tem a sua planilha e os números não batem entre os relatórios.",
              "Sem uma fonte única e sem dono dos dados, boa parte do trabalho é explicar diferenças em vez de analisar. Pode ser justamente o problema que a vaga quer resolver.",
              "Existe uma fonte única de dados e alguém responsável por ela? Como são resolvidas as diferenças entre os relatórios?"),
        Sinal("dad_manual", "Os dados são juntados à mão em planilhas, todo mês, sem processo nem automação.",
              "A vaga pode virar um trabalho repetitivo de copiar e colar, com pouco espaço para análise. Pode ser também o ponto de partida para automatizar, se a empresa permitir.",
              "Que parte do trabalho é manual hoje e existe apoio para automatizar os processos?"),
        Sinal("dad_pessoais_abertos", "Dados de clientes ou de funcionários ficam abertos a qualquer pessoa, sem regra de acesso.",
              "Dados pessoais exigem cuidado, e a lei de proteção de dados cobra responsabilidade da empresa. A falta de regras pode trazer riscos para você e para quem tem os dados guardados.",
              "Como o acesso aos dados pessoais é controlado e existe treinamento sobre proteção de dados?"),
        Sinal("dad_producao", "Os relatórios rodam direto no banco do sistema e consultas pesadas já derrubaram o sistema.",
              "Sem uma cópia para análise, uma consulta pesada pode travar a operação e a culpa recair sobre quem a rodou. Pode haver um plano de criar um ambiente separado.",
              "As análises são feitas no banco do sistema ou numa cópia? Existe um ambiente próprio para dados?"),
        Sinal("dad_pedido_vago", "Os pedidos de relatório são vagos, como “faça um painel com tudo”, sem objetivo claro.",
              "Sem objetivo, o painel não responde a nenhuma pergunta e o trabalho é refeito. Pode ser falta de costume com dados, e você pode ajudar a organizar os pedidos.",
              "Como os pedidos de análise chegam? Existe alguém da área de negócio para esclarecer o objetivo antes de eu começar?"),
        Sinal("dad_conclusao_pronta", "Pedem para os números “confirmarem” uma decisão que já foi tomada.",
              "Se o resultado esperado é decidido antes da análise, a pressão para ajustar números pode aparecer. Vale entender como a empresa trata resultados que contrariam a expectativa.",
              "O que acontece quando uma análise mostra algo diferente do esperado? Pode dar um exemplo?"),
        Sinal("dad_sem_dicionario", "Ninguém sabe dizer o que cada campo ou indicador significa, e não há documentação.",
              "Sem definição, o mesmo indicador pode ser calculado de formas diferentes, e o trabalho depende de adivinhação. Pode ser uma oportunidade de organizar, com apoio.",
              "Existe um dicionário de dados ou uma documentação dos indicadores? Quem explica o significado de cada campo?"),
        Sinal("dad_sozinho", "Você seria a única pessoa de dados, sem revisão e sem alguém para tirar dúvidas.",
              "Ser a única pessoa de dados concentra toda a responsabilidade pelos números e não dá a quem conferir. Pode funcionar bem para quem já tem experiência.",
              "Quem revisa as minhas análises e com quem eu posso discutir métodos e dúvidas?"),
        Sinal("dad_titulo_enganoso", "O cargo é de “analista de dados”, mas as tarefas descritas são de digitação e de cadastro.",
              "O nome da vaga pode não combinar com o trabalho, e isso pode frustrar quem espera fazer análise. Pode ser uma porta de entrada, se houver caminho de crescimento.",
              "Quais são as principais entregas dessa função no primeiro ano? Quanto é análise e quanto é cadastro e digitação?"),
        Sinal("dad_faz_tudo", "A vaga junta dados, suporte, site e planilhas de várias áreas, sem escopo definido.",
              "Pode ser uma função que reúne papéis diferentes numa só, com o salário de uma só. Em empresas pequenas isso é comum; vale ter clareza do que é prioridade.",
              "Qual é a prioridade da vaga entre dados e outras tarefas? Há outras pessoas para essas outras tarefas?"),
        Sinal("dad_contas_pessoais", "Dados da empresa circulam por e-mail pessoal, nuvem pessoal ou ferramentas grátis sem aprovação.",
              "Dados da empresa fora de ferramentas controladas são um risco de vazamento e podem sobrar para você. Pode indicar falta de ferramentas adequadas.",
              "Onde os dados da empresa ficam guardados e quais ferramentas são aprovadas para trabalhar com eles?"),
    )),
    Perfil("seguranca", "🛡", "Segurança da informação", "Proteger sistemas, dados e contas da empresa: prevenir riscos, acompanhar alertas e responder a incidentes.", (
        Pergunta("seg_estrutura", "rotina", "A segurança fica em uma equipe própria ou dentro da TI, e para quem eu responderia?",
                 "Mostra o peso da segurança na empresa e se a área tem voz nas decisões.",
                 "Explica a estrutura e diz como a segurança conversa com a diretoria e com as outras áreas."),
        Pergunta("seg_atividades", "rotina", "Quanto do trabalho é prevenção, como políticas e treinamentos, e quanto é resposta a incidentes?",
                 "Define se o dia a dia é planejar ou apagar incêndio.",
                 "Descreve uma divisão realista, com tempo para prevenir e um processo para quando algo acontece."),
        Pergunta("seg_incidente", "rotina", "Como foi tratado o último incidente de segurança e o que mudou depois dele?",
                 "Mostra se a empresa aprende com os erros ou prefere esconder.",
                 "Conta o que aprenderam e mudaram, sem dar detalhes sigilosos e sem culpar pessoas."),
        Pergunta("seg_ferramentas", "ferramentas", "Quais ferramentas de segurança vocês usam, como antivírus avançado, firewall e monitoramento?",
                 "Você vê o que vai operar e o que precisa estudar.",
                 "Citam as ferramentas e dizem quem cuida de cada uma e como ela é acompanhada."),
        Pergunta("seg_alertas", "ferramentas", "Quem acompanha os alertas e os registros dos sistemas, e em quais horários?",
                 "Alerta sem ninguém olhando não protege; saber quem acompanha mostra como a defesa funciona.",
                 "Há responsáveis e horários definidos, com um processo para investigar o que aparece."),
        Pergunta("seg_inventario", "ferramentas", "Vocês têm um inventário dos equipamentos e das contas com acesso privilegiado?",
                 "Não dá para proteger o que não se sabe que existe.",
                 "Existe um inventário, mesmo que ainda em construção, e um plano para mantê-lo atualizado."),
        Pergunta("seg_certificacoes", "crescimento", "A empresa apoia certificações e treinamentos de segurança?",
                 "A área muda rápido e o aprendizado constante faz parte do trabalho.",
                 "Apoia com tempo e ajuda de custo e dá exemplos de quem já fez."),
        Pergunta("seg_apoio", "crescimento", "A diretoria apoia as decisões de segurança, mesmo quando elas atrapalham a rotina?",
                 "Sem apoio de cima, segurança vira sugestão, e você fica cobrado sem poder agir.",
                 "Dá exemplos de decisões de segurança que foram apoiadas pela diretoria."),
        Pergunta("seg_politicas", "crescimento", "Existem políticas de segurança escritas e treinamentos para quem trabalha na empresa?",
                 "Pessoas bem orientadas evitam muitos incidentes, e regras escritas ajudam a trabalhar com segurança.",
                 "Existem políticas simples e atualizadas e treinamentos que as pessoas realmente fazem."),
        Pergunta("seg_avaliacao", "processo", "A avaliação terá perguntas de conceitos, análise de casos ou prática em laboratório?",
                 "Você treina o formato certo antes da etapa.",
                 "Explica o formato e o que será avaliado, como o raciocínio e a comunicação."),
        Pergunta("seg_autorizacao", "processo", "Para testes de segurança, como é a autorização: existem escopo e permissão por escrito?",
                 "Testar sem autorização pode trazer problemas legais para você, e perguntar isso mostra profissionalismo.",
                 "Existe um processo formal de autorização, com escopo e regras definidos por escrito."),
        Pergunta("seg_sigilo", "processo", "Existe contrato de confidencialidade? Há alguma checagem de antecedentes no processo?",
                 "Quem trabalha com segurança acessa informações sensíveis, então esses passos são comuns e vale conhecê-los.",
                 "Explicam o que será pedido e por quê, e tratam isso com transparência."),
        Pergunta("seg_sobreaviso", "remuneracao", "A vaga tem sobreaviso para incidentes? Como é a escala e a compensação?",
                 "Incidentes não têm hora marcada, então isso precisa estar combinado.",
                 "Há rodízio e regra escrita, com adicional ou folga combinados."),
        Pergunta("seg_remoto", "remuneracao", "Quais são as regras de trabalho remoto e de acesso aos sistemas fora do escritório?",
                 "Mostra o nível de cuidado com os acessos e como será o seu dia a dia.",
                 "Explicam as regras, como acesso por conta individual e equipamento fornecido."),
        Pergunta("seg_orcamento", "remuneracao", "Existe orçamento para ferramentas, treinamentos e testes de segurança?",
                 "Sem recursos, a expectativa de proteção vira cobrança sem meios para atender.",
                 "Existe uma verba prevista e as prioridades são combinadas com a diretoria."),
    ), (
        Sinal("seg_sem_autoridade", "A segurança é “um extra” da TI, sem responsável nem autoridade para barrar um risco.",
              "Sem apoio e sem poder de decisão, quem cuida de segurança vira alguém que só avisa e é cobrado pelos incidentes. Pode ser uma área que a empresa quer criar e ainda está montando.",
              "Quem decide quando existe um risco de segurança e a minha área tem autoridade para pedir mudanças?"),
        Sinal("seg_plantao", "Sobreaviso para incidentes de segurança, sem escala nem adicional combinados.",
              "Incidentes não têm hora marcada; sem regra, você pode ficar à disposição sem compensação. Cada empresa define as suas regras; o importante é estar claro.",
              "Como é a escala de sobreaviso para incidentes e como ela é paga ou compensada?"),
        Sinal("seg_sem_autorizacao", "Pedem para “testar” sistemas ou contas de outras pessoas sem autorização por escrito.",
              "Testar sistemas sem autorização e sem escopo definido pode trazer problemas legais para você. Testes de segurança sérios costumam ter permissão formal e limites claros.",
              "Para testes de segurança, existe autorização por escrito e escopo definido? Quem aprova?"),
        Sinal("seg_admin_todos", "Muita gente tem acesso de administrador, e as senhas privilegiadas são compartilhadas.",
              "Acesso demais e senhas compartilhadas dificultam saber quem fez o quê e aumentam o risco de incidente. Pode ser uma falha que a vaga quer corrigir.",
              "Como são controladas as contas com acesso privilegiado e como as senhas são guardadas?"),
        Sinal("seg_backup", "Existe backup, mas a restauração nunca foi testada.",
              "Um backup que não foi testado pode não funcionar justamente no incidente, quando mais se precisa, e a responsabilidade costuma cair sobre a área de segurança.",
              "Com que frequência a restauração do backup é testada e quem acompanha o resultado?"),
        Sinal("seg_sem_logs", "Não há registros (logs) centralizados nem monitoramento: se algo acontecer, ninguém vê.",
              "Sem registros fica difícil investigar um incidente e saber o que aconteceu. Pode ser uma lacuna que você ajudaria a resolver, se houver ferramentas e apoio.",
              "Os registros dos sistemas são guardados e acompanhados? Por quanto tempo e por quem?"),
        Sinal("seg_culpa", "Incidentes são escondidos ou viram caça aos culpados, em vez de aprendizado.",
              "Em ambientes de medo, as pessoas escondem erros e o problema demora a ser tratado. Pode ser um momento da empresa; vale entender como ela lida com falhas.",
              "Como foi tratado o último incidente? A equipe faz uma análise do que aconteceu para aprender com ele?"),
        Sinal("seg_sem_apoio", "Esperam “segurança total” sem orçamento, sem ferramentas e sem apoio da diretoria.",
              "Segurança total não existe, e uma expectativa assim pode virar cobrança por qualquer falha. Pode ser falta de conhecimento da diretoria, algo que você pode ajudar a explicar.",
              "Qual é o orçamento para segurança e como a diretoria acompanha os riscos?"),
        Sinal("seg_faz_tudo", "A vaga mistura segurança, suporte, infraestrutura e conformidade, sem escopo definido.",
              "Pode ser uma vaga que junta várias funções numa só, com o salário de uma só. Em empresas pequenas é comum; vale saber qual é a prioridade.",
              "Quanto do meu tempo seria dedicado à segurança e quanto às outras atividades?"),
        Sinal("seg_conformidade_sozinho", "Você seria o responsável por toda a conformidade com a lei de proteção de dados, sem apoio jurídico.",
              "Ser o único responsável pela conformidade, sem apoio jurídico e sem orientação da diretoria, pode concentrar uma responsabilidade grande numa pessoa só.",
              "Existe apoio jurídico ou de uma consultoria para as questões de proteção de dados? Quem decide em caso de dúvida?"),
        Sinal("seg_alertas_ignorados", "Compraram ferramentas de segurança, mas elas não foram configuradas ou os alertas são ignorados.",
              "Ferramenta sem configuração dá falsa sensação de segurança, e quem entra pode ser cobrado pelo que ela não pegou. Pode ser um trabalho de organização, que leva tempo.",
              "Quem acompanha os alertas hoje e o que acontece com eles? Existe tempo reservado para configurar as ferramentas?"),
    )),
    Perfil("cloud", "☁", "Cloud, DevOps e SRE", "Cuidar da nuvem, da automação e da publicação de sistemas, para eles ficarem no ar e evoluírem com segurança.", (
        Pergunta("cld_equipe", "rotina", "A equipe de plataforma atende quais times e como chegam os pedidos?",
                 "Mostra a quem você presta serviço e se há uma fila de pedidos organizada.",
                 "Explica quais times atende e tem um jeito claro de receber e priorizar os pedidos."),
        Pergunta("cld_ambientes", "rotina", "Quais ambientes existem, como desenvolvimento, teste e produção, e quem pode alterar cada um?",
                 "Ambientes separados e com permissões claras são sinal de maturidade.",
                 "Os ambientes são separados e as permissões de cada um estão definidas."),
        Pergunta("cld_incidentes", "rotina", "Como um incidente em produção é tratado e como é a análise depois dele?",
                 "Mostra se a empresa aprende com as falhas ou procura culpados.",
                 "Descrevem um processo claro e uma análise sem culpar pessoas, com exemplos do que mudou."),
        Pergunta("cld_provedores", "ferramentas", "Em quais provedores de nuvem vocês trabalham e como acompanham os custos?",
                 "Você vê o que precisa estudar e se a empresa cuida do gasto.",
                 "Citam os provedores e dizem quem acompanha os custos e como."),
        Pergunta("cld_codigo", "ferramentas", "A infraestrutura é descrita em código e versionada, ou é criada manualmente?",
                 "Infraestrutura em código é mais fácil de repetir, revisar e recuperar.",
                 "Boa parte já está em código, e o que não está tem um plano de migração."),
        Pergunta("cld_pipeline", "ferramentas", "Como funciona o pipeline de publicação e quanto tempo leva uma mudança para chegar à produção?",
                 "Mostra o nível de automação e se publicar é uma rotina tranquila.",
                 "Descrevem um fluxo automático, com testes, e um jeito de voltar atrás quando algo dá errado."),
        Pergunta("cld_estudo", "crescimento", "A empresa apoia certificações e tempo de estudo para nuvem e DevOps?",
                 "A área muda rápido e estudar faz parte do trabalho.",
                 "Apoia com tempo e ajuda de custo e dá exemplos recentes."),
        Pergunta("cld_automacao", "crescimento", "Quanto do trabalho é construir automação e quanto é apagar incêndio?",
                 "Mostra se a equipe tem tempo para melhorar ou só reage a problemas.",
                 "Reservam tempo para melhorias e sabem medir quanto vai para o trabalho reativo."),
        Pergunta("cld_procedimentos", "crescimento", "Existem procedimentos escritos para os incidentes mais comuns?",
                 "Procedimentos escritos ajudam quem entra e reduzem o susto do sobreaviso.",
                 "Existem guias atualizados, usados nos incidentes, e a equipe os melhora depois deles."),
        Pergunta("cld_avaliacao", "processo", "A avaliação terá prática, como montar um pipeline ou analisar um cenário de falha?",
                 "Você treina o formato certo antes da etapa.",
                 "Explica o formato, o tempo e os critérios, sem exigir que você decore comandos."),
        Pergunta("cld_plantonista", "processo", "Posso conversar com quem já fez o sobreaviso da equipe para entender a rotina de incidentes?",
                 "Quem vive o sobreaviso conta como ele realmente é.",
                 "Topam, e a pessoa fala com franqueza dos pontos bons e dos ruins."),
        Pergunta("cld_acessos", "processo", "Como é a integração? Os acessos são individuais e com as permissões mínimas?",
                 "Acessos bem controlados mostram o cuidado da empresa e protegem você também.",
                 "Cada pessoa tem a sua conta e recebe só as permissões de que precisa, por etapas."),
        Pergunta("cld_sobreaviso", "remuneracao", "Existe sobreaviso? Como é o rodízio, a frequência e como é pago ou compensado?",
                 "Em operação de sistemas é comum ficar de sobreaviso, e isso precisa estar combinado desde o início.",
                 "Há rodízio, regra escrita e adicional ou folga combinados antes da contratação."),
        Pergunta("cld_fora_do_horario", "remuneracao", "Mudanças e migrações acontecem fora do horário? Como isso é combinado e compensado?",
                 "Muitas mudanças são feitas à noite ou no fim de semana, e isso afeta a sua rotina.",
                 "Dizem com que frequência acontece, avisam com antecedência e dão folga ou pagamento."),
        Pergunta("cld_regime", "remuneracao", "Quais são as regras de trabalho remoto e que equipamentos a empresa fornece?",
                 "Define onde e com o que você vai trabalhar.",
                 "Explicam o regime e dizem que os equipamentos e os acessos necessários são fornecidos."),
    ), (
        Sinal("cld_plantao", "Sobreaviso sem rodízio, sem adicional e sem folga depois de uma noite de incidente.",
              "Sem rodízio e sem compensação, o cansaço se acumula e a vida pessoal pode ser prejudicada. Cada empresa tem as suas regras; o importante é combinar antes.",
              "Como é o rodízio do sobreaviso, com que frequência acontece e como é pago ou compensado?"),
        Sinal("cld_no_clique", "A infraestrutura foi criada “no clique”, no painel do provedor, sem código nem registro do que existe.",
              "Sem uma descrição em código, é difícil repetir um ambiente, recuperar depois de um erro ou saber o que está ligado. Pode ser a próxima etapa que a empresa quer construir.",
              "A infraestrutura é descrita em código e versionada? Como um ambiente é refeito se algo quebra?"),
        Sinal("cld_chaves", "Chaves de acesso e senhas aparecem no código ou são compartilhadas entre várias pessoas.",
              "Uma chave vazada pode gerar acesso indevido e custo inesperado, e quem mexia na hora costuma ser cobrado. Pode indicar que as práticas ainda estão começando.",
              "Como as chaves e as senhas são guardadas e trocadas? Cada pessoa tem a sua conta, com as permissões mínimas?"),
        Sinal("cld_custos", "Ninguém acompanha o custo da nuvem, e o valor da fatura surpreende no fim do mês.",
              "Sem controle de custos, a conta pode crescer sem ninguém perceber, e a cobrança tende a cair sobre quem administra os recursos. Pode ser um ponto que você ajudaria a organizar.",
              "Quem acompanha os custos e existem alertas de orçamento? Como são decididos o tamanho e a quantidade dos recursos?"),
        Sinal("cld_backup_sem_teste", "Backup e recuperação de desastre existem no papel, mas nunca foram testados.",
              "Uma recuperação que nunca foi testada pode falhar no pior momento, e a responsabilidade costuma recair sobre a equipe de plataforma.",
              "Quando foi o último teste de recuperação e o que ele mostrou? Existe um plano para desastres?"),
        Sinal("cld_deploy_com_medo", "Publicar é um evento arriscado: feito à mão, de madrugada ou com a regra “sexta-feira ninguém publica”.",
              "Publicações difíceis indicam falta de automação e de testes, e geram sobreaviso e tensão. Pode ser justamente o que a vaga quer melhorar.",
              "Como é uma publicação típica e quanto tempo leva? Quando algo dá errado, como a equipe volta atrás?"),
        Sinal("cld_sem_monitoramento", "Não há monitoramento útil: ou nenhum alerta, ou tantos que ninguém olha.",
              "Sem bons alertas, os problemas só são descobertos pelo cliente, e alertas demais cansam a equipe. Costuma ser algo que se melhora com o tempo, se houver apoio.",
              "Quais alertas vocês têm hoje e quem os recebe? Quantos viram incidentes de verdade?"),
        Sinal("cld_faz_tudo", "Chamam de DevOps o que ninguém quer fazer: suporte, redes, compra de notebook e planilhas.",
              "O nome da função pode não combinar com o trabalho real. Em empresas pequenas as funções se misturam, mas vale combinar o que é prioridade.",
              "Quais são as principais responsabilidades da vaga e que parte delas é suporte a outras áreas?"),
        Sinal("cld_unico", "Você seria a única pessoa que entende a infraestrutura na nuvem, sem substituto.",
              "Ser o ponto único de conhecimento significa estar sempre disponível e sem cobertura em férias e doenças. Pode ser uma oportunidade de crescer, com apoio e combinados claros.",
              "Quem cobre quando eu estiver ausente? Existe um fornecedor ou outra pessoa com acesso e conhecimento?"),
        Sinal("cld_culpado", "Depois de um incidente, o foco é achar o culpado, e não entender o que falhou.",
              "Uma cultura de culpa faz as pessoas esconderem erros e dificulta a melhoria. Equipes maduras costumam analisar o que aconteceu sem apontar o dedo.",
              "Como a equipe analisa um incidente depois que ele acontece? Pode dar um exemplo do que mudou por causa de uma análise?"),
        Sinal("cld_ambientes_misturados", "Teste e produção usam a mesma conta ou o mesmo banco, e qualquer pessoa pode mexer em tudo.",
              "Misturar os ambientes aumenta o risco de um teste afetar os clientes. Pode ser uma estrutura que a empresa ainda quer separar.",
              "Os ambientes de teste e de produção são separados? Quem pode alterar cada um?"),
    )),
)
_PERFIS = {p.id: p for p in PERFIS}
_GRUPOS = {g.id: g for g in GRUPOS}


# --- Perfis, grupos, perguntas e sinais (na ordem da tela) ---
def perfil(perfil_id):
    try:
        return _PERFIS[perfil_id]
    except (KeyError, TypeError):
        raise ValueError(f"tipo de vaga desconhecido: {str(perfil_id)[:40]}") from None


def grupo(grupo_id):
    try:
        return _GRUPOS[grupo_id]
    except (KeyError, TypeError):
        raise ValueError(f"grupo desconhecido: {str(grupo_id)[:40]}") from None


def titulo(perfil_id):
    p = perfil(perfil_id)
    return f"{p.emoji} {p.nome}"


def perguntas(perfil_id, grupo_id=None):
    """As perguntas do tipo de vaga e as gerais, na ordem da tela: por grupo, as do tipo de vaga primeiro. Com `grupo_id`, só as desse grupo."""
    p = perfil(perfil_id)
    if grupo_id is not None:
        grupo(grupo_id)
    return [q for g in GRUPOS if grupo_id in (None, g.id) for q in (*p.perguntas, *PERGUNTAS_GERAIS) if q.grupo == g.id]


def sinais(perfil_id):
    """Os sinais de alerta do tipo de vaga e, depois, os gerais."""
    return [*perfil(perfil_id).sinais, *SINAIS_GERAIS]


def linhas_da_pergunta(q):
    """[(rótulo, texto)] do que aparece abaixo da pergunta: o porquê e como é uma boa resposta."""
    return [(ROTULOS["por_que"], q.por_que), (ROTULOS["boa"], q.boa_resposta)]


def linhas_do_sinal(s):
    """[(rótulo, texto)] do que aparece abaixo do sinal: o que pode significar e como perguntar sem soar mal."""
    return [(ROTULOS["significa"], s.significa), (ROTULOS["como"], s.como_perguntar)]


# --- As caixinhas (único dado guardado no banco do app) ---
def _guardadas(perfil_id, tipo, validos):
    prefixo = f"{PREFIXO}{perfil_id}:{tipo}:"
    return {chave[len(prefixo):] for chave, valor in cand_db.meta_com_prefixo(prefixo) if chave.startswith(prefixo) and valor == "1"} & validos


def marcadas(perfil_id):
    """Os ids das perguntas marcadas em “Quero perguntar”. Valor estranho no banco, ou pergunta que não existe mais, não conta."""
    return _guardadas(perfil_id, "p", {q.id for q in perguntas(perfil_id)})


def percebidos(perfil_id):
    """Os ids dos sinais marcados em “Percebi isto”."""
    return _guardadas(perfil_id, "s", {s.id for s in sinais(perfil_id)})


def _marcar(perfil_id, tipo, item_id, marcado, validos, atuais):
    if not isinstance(marcado, bool):
        raise ValueError("marcado precisa ser verdadeiro ou falso")
    if not isinstance(item_id, str) or item_id not in validos:
        raise ValueError(f"item desconhecido neste tipo de vaga: {str(item_id)[:40]}")
    if tipo == "p" and marcado and item_id not in atuais and len(atuais) >= LIMITE_ROTEIRO:  # Só uma pergunta nova estoura o roteiro: desmarcar e remarcar sempre passam
        raise LimiteDoRoteiro(MENSAGEM_DO_LIMITE)
    cand_db.meta_salvar(f"{PREFIXO}{perfil_id}:{tipo}:{item_id}", "1" if marcado else "0")
    return len(atuais | {item_id} if marcado else atuais - {item_id})


def marcar_pergunta(perfil_id, pergunta_id, marcada):
    """Marca ou desmarca uma pergunta e devolve quantas estão marcadas. A nona levanta LimiteDoRoteiro sem gravar nada; pergunta que não é deste tipo de vaga, ValueError."""
    return _marcar(perfil_id, "p", pergunta_id, marcada, {q.id for q in perguntas(perfil_id)}, marcadas(perfil_id))


def marcar_sinal(perfil_id, sinal_id, marcado):
    """Marca ou desmarca um sinal percebido e devolve quantos estão marcados."""
    return _marcar(perfil_id, "s", sinal_id, marcado, {s.id for s in sinais(perfil_id)}, percebidos(perfil_id))


def contagem(perfil_id):
    """(perguntas no roteiro, sinais percebidos) do tipo de vaga."""
    return len(marcadas(perfil_id)), len(percebidos(perfil_id))


def resumo_em_texto(perfil_id):
    """A frase curta das listas: “3 de 8 perguntas no roteiro · 1 sinal percebido” (ou “Nada marcado ainda”)."""
    quantas, quantos = contagem(perfil_id)
    partes = ([f"{quantas} de {LIMITE_ROTEIRO} perguntas no roteiro"] if quantas else []) + ([f"{quantos} {'sinal percebido' if quantos == 1 else 'sinais percebidos'}"] if quantos else [])
    return " · ".join(partes) or "Nada marcado ainda"


# --- A orientação e os textos para copiar ---
def orientacao(quantos):
    """O que fazer conforme quantos sinais foram marcados: 0 nada, 1 a 2 perguntar e pedir por escrito, 3 ou mais pesar bem antes de aceitar."""
    if not isinstance(quantos, int) or isinstance(quantos, bool) or quantos < 0:
        raise ValueError("quantidade de sinais inválida")
    if quantos == 0:
        return Orientacao("nada", "Nada a fazer por enquanto",
                          "Você não marcou nenhum sinal. Se algo na conversa ou no anúncio te incomodar, marque aqui e veja como perguntar sem soar mal.")
    if quantos <= 2:
        return Orientacao("perguntar", "Pergunte e peça por escrito",
                          "Um ou dois sinais costumam ter uma explicação simples. Faça as perguntas sugeridas com calma e peça as respostas por escrito, por e-mail ou na própria "
                          "proposta. Se a resposta for clara, siga em frente.")
    return Orientacao("pesar", "Pese bem antes de aceitar",
                      "Vários sinais juntos pedem mais cuidado. Converse com alguém de confiança, pesquise a empresa em mais de um lugar e peça tudo por escrito antes de decidir. "
                      "A decisão é sua, e sinal de alerta não é prova de nada.")


def texto_do_roteiro(perfil_id):
    """As perguntas marcadas, numeradas e prontas para levar à entrevista; vazio se nenhuma estiver marcada."""
    marcadas_agora = marcadas(perfil_id)
    escolhidas = [q for q in perguntas(perfil_id) if q.id in marcadas_agora]
    if not escolhidas:
        return ""
    return f"Perguntas para o recrutador — {perfil(perfil_id).nome}\n" + "\n".join(f"{i}. {q.texto}" for i, q in enumerate(escolhidas, 1))


def texto_dos_sinais(perfil_id):
    """Os sinais percebidos, cada um com o que pode significar e como perguntar, e a orientação; vazio se nenhum estiver marcado."""
    vistos = percebidos(perfil_id)
    achados = [s for s in sinais(perfil_id) if s.id in vistos]
    if not achados:
        return ""
    o = orientacao(len(achados))
    itens = [f"{i}. {s.observar}\n   {ROTULOS['significa']} {s.significa}\n   {ROTULOS['como']} {s.como_perguntar}" for i, s in enumerate(achados, 1)]
    return f"Sinais que percebi — {perfil(perfil_id).nome}\n{AVISO_CURTO}\n\n" + "\n\n".join(itens) + f"\n\nOrientação: {o.titulo}. {o.texto}"
