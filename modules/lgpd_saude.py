"""LGPD e dados de saúde para quem trabalha com TI: material de estudo em português simples, escrito de memória, sem IA e sem internet. Três partes:
(1) 20 noções em 4 grupos, cada uma com um exemplo numa clínica inventada e o que a TI faz com isso; (2) 24 casos do dia a dia em 3 níveis, em que você escolhe o que faria
e vê o porquê de cada opção e o que fazer na prática (a nota do caso é 100 se você acertou de primeira e 0 se não; a melhor nota de cada caso fica no banco do app, só neste
computador); (3) uma lista de verificação de 24 itens para a TI de uma clínica, com caixinhas guardadas no banco, a porcentagem pronta e o texto do plano de melhoria para copiar.
Não é aconselhamento jurídico: os artigos citados são da Lei 13.709/2018 e podem ter mudado, então a tela sempre manda conferir o texto atual."""
import random
from collections import namedtuple

from .utils import remover_acentos
import modules.candidaturas as cand_db

PREFIXO = "lgpd_saude:"  # No banco do app (meta): a melhor nota de cada caso (lgpd_saude:<id>) e as caixinhas da lista (lgpd_saude:marca:<id>)
PREFIXO_MARCA = PREFIXO + "marca:"
TITULO = "🔐 LGPD e dados de saúde para TI"  # O mesmo na janela e no celular; o emoji não pode ser o de outra função
NOTA_CERTA = 100  # Nota do caso em que você acertou de primeira; errar dá 0
MELHOR = 0  # Posição da melhor opção em opcoes(); as telas embaralham com ordem_das_opcoes()
MAX_OPCOES = 4  # Nenhum caso tem mais opções que isso: a janela cria esse tanto de linhas
MAX_SEMENTE = 10 ** 9
NIVEIS = {1: "Básico", 2: "Intermediário", 3: "Mais difícil"}
ROTULO_EXEMPLO = "Exemplo (numa clínica inventada)"
ROTULO_TI = "O que a TI faz com isso"
AVISO = ("Material de estudo, escrito de memória. Não é aconselhamento jurídico e não substitui o encarregado (DPO) nem o jurídico da sua empresa. "
         "A lei e as normas mudam: confira os textos oficiais.")  # Em toda tela

CONCEITOS, BASES, SEGURANCA, ROTINA = "Conceitos básicos", "Bases legais e direitos do titular", "Segurança e incidentes", "A rotina da TI em saúde"
GRUPOS_NOCOES = (CONCEITOS, BASES, SEGURANCA, ROTINA)
ACESSO, BACKUP, EQUIPAMENTOS, LOGS, FORNECEDORES, INCIDENTES = ("Acesso e senhas", "Backup", "Criptografia e equipamentos", "Logs e monitoramento", "Fornecedores e contratos",
                                                                 "Incidentes e descarte")
GRUPOS_LISTA = (ACESSO, BACKUP, EQUIPAMENTOS, LOGS, FORNECEDORES, INCIDENTES)

Nocao = namedtuple("Nocao", "id grupo termo explicacao exemplo ti_faz referencia")  # referencia: só o artigo da LGPD, ou "" quando não há um artigo certo para citar
Caso = namedtuple("Caso", "id nivel titulo contexto opcoes pratica")  # opcoes: ((texto, porquê), ...), a melhor primeiro; pratica: os passos do "o que fazer na prática"
Item = namedtuple("Item", "id grupo titulo por_que como_comecar")


# --- 1) Noções: os termos que a entrevista e o dia a dia da TI em saúde usam ---
NOCOES = [
    Nocao("dado_pessoal", CONCEITOS, "Dado pessoal",
          "É qualquer informação que identifica uma pessoa ou permite identificá-la. Nome, CPF, endereço, telefone, foto e número da carteirinha do convênio são exemplos. "
          "Um dado sozinho às vezes não basta, mas junto com outros ele aponta para a pessoa.",
          "Na agenda de uma clínica de bairro, o nome, o telefone e o horário da consulta de uma paciente mostram quem ela é e onde estará naquele dia.",
          "Sabe onde esses dados ficam (sistema, planilhas, e-mails, backups) e dá o mesmo cuidado a todos esses lugares.",
          "art. 5º, inciso I"),
    Nocao("dado_sensivel", CONCEITOS, "Dado pessoal sensível (saúde)",
          "É o dado pessoal que pode causar discriminação ou dano maior se vazar. A lei inclui aqui o dado sobre a saúde da pessoa, além de origem racial ou étnica, religião, "
          "opinião política, filiação a sindicato, vida sexual, dado genético e biométrico. Por isso ele tem regras mais rígidas de tratamento.",
          "Diagnóstico, resultado de exame, receita e histórico de consultas guardados no sistema da clínica são dados de saúde. Até o fato de alguém estar em tratamento de uma doença "
          "já é dado de saúde.",
          "Dá a esses dados o nível mais alto de proteção: acesso só de quem precisa, registro de quem abriu e cópias protegidas.",
          "art. 5º, inciso II, e art. 11"),
    Nocao("titular", CONCEITOS, "Titular dos dados",
          "É a pessoa a quem os dados se referem. Na clínica, o titular é principalmente o paciente, mas também são titulares os funcionários, os profissionais de saúde e os candidatos "
          "a uma vaga. A lei dá direitos ao titular, e a clínica precisa saber atendê-los.",
          "Uma paciente pede à clínica uma cópia do que está guardado sobre ela: ela é a titular, e o pedido deve seguir pelo canal que a clínica definiu.",
          "Ajuda a achar, em todos os sistemas, o que existe sobre a pessoa quando o encarregado pede, sem decidir por conta própria o que entregar.",
          "art. 5º, inciso V"),
    Nocao("tratamento", CONCEITOS, "Tratamento",
          "É qualquer coisa que se faz com um dado pessoal: coletar, guardar, consultar, copiar, enviar, compartilhar, alterar, apagar. Até consultar o dado na tela conta. "
          "Por isso quase tudo que a TI faz em sistemas de saúde envolve tratamento.",
          "Cadastrar um paciente, abrir um prontuário, fazer o backup da noite e descartar um computador antigo são, todos, tratamentos de dados.",
          "Lembra que fazer backup, mexer em banco de dados e dar suporte remoto também são tratamento e pedem motivo e cuidado.",
          "art. 5º, inciso X"),
    Nocao("controlador", CONCEITOS, "Controlador",
          "É quem decide para que e como os dados serão tratados. Numa clínica, normalmente é a própria clínica (a empresa), e não a pessoa da TI. "
          "O controlador responde pelo cumprimento da lei e define as regras.",
          "A clínica decide guardar o histórico dos pacientes no sistema de prontuário e define quem pode abrir cada parte dele: ela é a controladora.",
          "Segue as regras definidas pelo controlador e leva a ele os riscos que encontra, em vez de decidir tudo por conta própria.",
          "art. 5º, inciso VI"),
    Nocao("operador", CONCEITOS, "Operador",
          "É quem trata dados em nome do controlador e segundo as instruções dele. Costuma ser um fornecedor, como a empresa dona do sistema de prontuário ou a que guarda os backups "
          "na nuvem. O operador deve seguir o que o controlador instruir.",
          "A empresa que oferece o sistema de prontuário pela internet guarda os dados da clínica nos servidores dela: é a operadora e trata os dados só para prestar o serviço contratado.",
          "Sabe quais fornecedores são operadores, confere se existe contrato com regras de proteção de dados e acompanha o que cada um acessa.",
          "art. 5º, inciso VII, e art. 39"),
    Nocao("encarregado", CONCEITOS, "Encarregado (DPO)",
          "É a pessoa indicada pela clínica (a controladora) como canal de comunicação entre ela, os titulares e a autoridade nacional de proteção de dados, a ANPD. "
          "Também orienta os funcionários sobre as boas práticas. Em inglês, costuma ser chamado de DPO.",
          "Uma paciente quer saber que dados a clínica guarda sobre ela. Em vez de falar com a TI, escreve ao canal do encarregado, que cuida da resposta.",
          "Sabe quem é o encarregado, leva a ele os pedidos dos titulares e os incidentes, e entrega os dados técnicos que ele pedir, como os registros de acesso.",
          "art. 5º, inciso VIII, e art. 41"),
    Nocao("finalidade_necessidade", BASES, "Finalidade e necessidade",
          "Todo tratamento precisa de um motivo claro, informado ao titular (a finalidade), e deve usar só os dados realmente necessários para esse motivo. "
          "Coletar dado “para o caso de precisar um dia” foge dessa regra. Usar o dado para outra coisa, que não combina com o motivo original, exige uma nova análise com o encarregado.",
          "A clínica coleta o telefone para confirmar consultas. Usar essa mesma lista para mandar propaganda é outro motivo e precisa ser analisado antes.",
          "Questiona campos de cadastro e relatórios que pedem mais dados do que o uso exige, e não entrega listas completas quando o pedido não explica a finalidade.",
          "art. 6º, incisos I e III"),
    Nocao("bases_legais", BASES, "Bases legais: consentimento e outras",
          "A lei só permite tratar dados pessoais se houver uma base legal, ou seja, uma permissão que a lei reconhece. O consentimento do titular é só uma delas. "
          "Para dado de saúde, que é sensível, a lista é mais curta e inclui, por exemplo, o cumprimento de obrigação legal ou regulatória e a tutela da saúde, em procedimento feito "
          "por profissionais de saúde, serviços de saúde ou autoridade sanitária. Quem escolhe a base de cada tratamento é a clínica, com o jurídico e o encarregado.",
          "Registrar o atendimento no prontuário costuma se apoiar na tutela da saúde e em obrigações legais, sem depender do consentimento do paciente. "
          "Mandar promoções por mensagem é outro motivo e precisa de uma base própria, definida pelo jurídico.",
          "Não escolhe a base legal: pergunta ao encarregado ou ao jurídico antes de montar listas, exportações ou integrações para um uso novo.",
          "art. 7º e art. 11"),
    Nocao("direitos_titular", BASES, "Direitos do titular",
          "O titular pode pedir à clínica, por exemplo, a confirmação de que há tratamento, o acesso aos seus dados, a correção de dado errado e informações sobre com quem eles foram "
          "compartilhados. Em alguns casos pode pedir também a eliminação ou a portabilidade. Cada pedido tem regras e exceções, como a guarda obrigatória do prontuário, "
          "então quem analisa é o encarregado.",
          "Um paciente vê um telefone errado no cadastro e pede a correção: a clínica corrige e registra. Se ele pedisse para apagar o prontuário, ela precisaria avaliar a guarda "
          "obrigatória antes de responder.",
          "Prepara jeitos de localizar, corrigir e exportar os dados de uma pessoa nos sistemas quando o encarregado pedir, e guarda o registro do que foi feito.",
          "art. 18"),
    Nocao("minimizacao_retencao", BASES, "Minimização e retenção",
          "Minimização é coletar e guardar só o necessário. Retenção é por quanto tempo se guarda: há dados que a lei ou o conselho profissional mandam guardar por um tempo mínimo, "
          "como o prontuário, e os que não têm essa obrigação não devem ficar para sempre. Quem define os prazos é a clínica, com o jurídico: confira a norma vigente.",
          "A clínica guarda, em planilhas antigas, currículos de candidatos que nunca foram contratados. Sem motivo para continuar com eles, esses dados deveriam ser apagados conforme "
          "a regra de retenção da clínica.",
          "Ajuda a achar dados esquecidos (planilhas, pastas, backups antigos) e apaga só o que o responsável mandar apagar, nunca o que está sob guarda obrigatória.",
          "art. 6º, inciso III, e arts. 15 e 16"),
    Nocao("seguranca_prevencao", SEGURANCA, "Segurança e prevenção",
          "A lei manda proteger os dados com medidas técnicas e administrativas contra acessos não autorizados e contra perda, alteração ou destruição, acidental ou criminosa. "
          "Prevenção é agir antes do problema, e não só correr atrás depois do vazamento. É o princípio que mais pesa no dia a dia da TI.",
          "Senha forte, verificação em duas etapas, antivírus, atualizações em dia e backup testado são medidas de segurança. Treinar a recepção para não clicar em links estranhos também é.",
          "Escolhe e mantém as medidas técnicas, avisa o responsável quando falta verba ou regra para algo importante e deixa registrado o que foi feito.",
          "art. 6º, incisos VII e VIII, e art. 46"),
    Nocao("registro_operacoes", SEGURANCA, "Registro das operações de tratamento",
          "A clínica deve manter um registro de como trata os dados: quais dados, para quê, quem acessa, com quem compartilha e por quanto tempo guarda. "
          "Ele serve para a organização interna e para mostrar, se alguém perguntar, que a clínica sabe o que faz com os dados.",
          "Uma tabela simples diz: agenda de consultas, com nome e telefone, usada para confirmar horários, acessada pela recepção e guardada no sistema de agenda.",
          "Fornece a lista de sistemas, bancos e planilhas que têm dados de pacientes, quem acessa cada um e onde ficam as cópias, para o registro refletir a realidade.",
          "art. 37"),
    Nocao("incidente", SEGURANCA, "Incidente de segurança",
          "É qualquer evento que ponha os dados em risco: acesso indevido, perda ou roubo de equipamento, envio ao destinatário errado, sequestro de dados por vírus. "
          "Nem todo incidente é vazamento, mas todos precisam ser avisados logo ao responsável. A decisão de comunicar a autoridade e os titulares é do controlador, "
          "com o encarregado e o jurídico, seguindo as regras atuais.",
          "Um notebook com dados de pacientes some de dentro de um carro. A TI avisa na hora o responsável, que avalia o risco e decide as comunicações.",
          "Corta os acessos do equipamento ou da conta, guarda as provas (registros, horários), explica o que houve em linguagem simples e não apaga nada para “limpar” o caso.",
          "art. 48"),
    Nocao("anonimizacao_pseudonimizacao", SEGURANCA, "Anonimização e pseudonimização",
          "Anonimizar é tirar do dado qualquer ligação possível com uma pessoa, de modo que não se descubra mais quem é. Pseudonimizar é trocar a identificação por um código e guardar "
          "a tabela de códigos separada: dá para voltar à pessoa, então o cuidado continua. Tirar só o nome de uma planilha quase nunca anonimiza, porque telefone, data de nascimento "
          "e diagnóstico juntos ainda apontam para alguém.",
          "Para estudar os horários mais cheios, a clínica usa só o dia e a hora das consultas, sem nome nem telefone. Já uma lista com código, diagnóstico e data de nascimento "
          "continua apontando para pessoas.",
          "Prepara bases para estudo, teste ou treinamento sem os dados que identificam e confere se sobrou algo que ainda aponta para alguém, como data de nascimento ou diagnóstico raro.",
          "art. 12 e art. 13"),
    Nocao("sigilo_prontuario", ROTINA, "Sigilo profissional e prontuário",
          "Além da LGPD, na saúde vale o dever de sigilo: o que se sabe do paciente é confidencial, também para quem trabalha na TI, e os profissionais de saúde ainda seguem o código de ética da profissão. O prontuário reúne o histórico do atendimento e é um dos documentos "
          "mais sensíveis da clínica. A TI não é dona dele nem decide quem pode lê-lo: guarda, protege e libera o acesso conforme as regras da clínica.",
          "O técnico de TI precisa mexer no servidor do sistema de prontuário. Faz a manutenção sem abrir prontuários e, se precisar ver um registro para resolver um defeito, "
          "pede autorização e anota o motivo.",
          "Faz o trabalho técnico sem ler o conteúdo dos prontuários, pede autorização quando precisar abrir um e mantém a guarda e a proteção do sistema.",
          ""),
    Nocao("acesso_perfil_minimo", ROTINA, "Acesso por perfil e mínimo necessário",
          "Cada pessoa deve ver só o que precisa para fazer o seu trabalho. Para isso o sistema usa perfis (recepção, enfermagem, médico, financeiro, TI), e cada perfil tem permissões "
          "próprias. “Mínimo necessário” quer dizer: na dúvida, dê o menor acesso que resolve e amplie depois, com aprovação.",
          "A recepcionista agenda consultas e vê nome e telefone, mas não abre o histórico clínico. O financeiro vê o valor cobrado, mas não o diagnóstico.",
          "Cria e revisa os perfis com o gestor de cada área, evita contas de administrador no dia a dia e tira o acesso de quem mudou de função.",
          "art. 6º, inciso III, e art. 46"),
    Nocao("trilha_auditoria", ROTINA, "Trilha de auditoria (logs)",
          "É o registro automático de quem fez o quê e quando: quem entrou no sistema, quem abriu um prontuário, quem alterou ou apagou um dado. Sem ele não dá para entender o que "
          "houve num incidente nem responder a um paciente que pergunta sobre os acessos. O próprio registro também tem dados pessoais e precisa de proteção.",
          "Uma paciente desconfia que um conhecido leu o prontuário dela. Com a trilha ligada, a clínica consegue ver quem abriu aquele prontuário e quando.",
          "Mantém os registros ligados, guardados num lugar que usuários comuns não consigam alterar, e entrega relatórios ao encarregado ou ao responsável quando pedirem.",
          "art. 6º, inciso X, e art. 37"),
    Nocao("compartilhamento_fornecedor", ROTINA, "Compartilhamento com fornecedor",
          "Quando um fornecedor (sistema, nuvem, suporte, laboratório) recebe ou acessa dados de pacientes, a clínica não deixa de ser responsável por eles. Por isso o contrato deveria "
          "dizer para que o fornecedor pode usar os dados, que cuidados de segurança ele mantém, como avisa de um incidente e o que acontece com os dados quando o serviço acaba. "
          "Quem revisa o contrato é o jurídico.",
          "A clínica vai contratar um sistema de agendamento pela internet. Antes de assinar, a TI e o jurídico perguntam onde os dados ficam, se são criptografados e como o "
          "fornecedor avisa se algo der errado.",
          "Faz as perguntas técnicas antes da contratação, controla o acesso remoto do fornecedor (conta nominal, só quando necessário) e confere o que ele de fato acessa.",
          "art. 39 e art. 42"),
    Nocao("descarte_midia", ROTINA, "Descarte seguro de mídia",
          "Computador, disco, pendrive, celular e até multifuncional guardam dados mesmo depois de “apagados” ou de uma formatação rápida. Antes de vender, doar, devolver ou jogar fora, "
          "é preciso apagar de forma segura, com programa próprio, ou destruir a mídia, e registrar o que foi feito. Dado que não é mais necessário também deve ser eliminado.",
          "Ao trocar os computadores da recepção, a TI retira os discos, apaga ou destrói cada um e anota o número de série e a data antes de entregar as máquinas.",
          "Mantém o inventário dos equipamentos, define o jeito de apagar cada tipo de mídia e guarda o comprovante do que foi apagado ou destruído.",
          "art. 16 e art. 46"),
]


# --- 2) Casos do dia a dia: situações inventadas de uma clínica, em 3 níveis ---
def _c(id_, nivel, titulo, contexto, certa, erradas, pratica):
    """Um caso. `certa` e cada item de `erradas` são (texto da opção, porquê); a ordem da tela é sorteada, a daqui é a do conteúdo (a melhor primeiro)."""
    return Caso(id_, nivel, titulo, contexto, (certa, *erradas), tuple(pratica))


CASOS = [
    # --- Nível 1: básico ---
    _c("senha_recepcao", 1, "A recepção pede a sua senha",
       "O sistema de agenda está lento e a recepcionista, com a sala de espera cheia, pede o seu login e a sua senha de técnico: “só até o sistema voltar, prometo”. "
       "Você sabe que a sua conta tem mais permissões do que a dela.",
       ("Recusar a senha e abrir um chamado urgente",
        "A senha é pessoal: quem a empresta responde pelo que for feito com ela, e a recepção passaria a ver dados que o perfil dela não permite. A pressa se resolve atacando a causa da lentidão."),
       [("Passar a senha só desta vez e trocá-la depois",
         "Trocar depois não desfaz o que foi aberto nesse meio-tempo, e o registro de acessos mostraria o seu nome em tudo que ela fizesse."),
        ("Deixar ela usar a sua conta, com você ao lado vendo a tela",
         "Ela ainda teria acesso a dados que o perfil dela não permite, e tudo ficaria registrado como feito por você."),
        ("Pedir que uma colega da recepção empreste a conta dela",
         "Emprestar conta é outro jeito de compartilhar senha: depois ninguém sabe quem fez o quê, e o problema da lentidão segue sem solução.")],
       ["Explique com educação que a senha é pessoal e que a conta de técnico tem acessos que a recepção não deve ter.",
        "Abra um chamado urgente para a lentidão e avise o gestor da recepção do que está sendo feito.",
        "Combine com o gestor um jeito provisório de seguir o atendimento, como o plano de contingência da clínica, até o sistema voltar."]),

    _c("login_plantao", 1, "Login único para o plantão",
       "No posto de enfermagem, todos entram com o mesmo usuário e a mesma senha para não perder tempo trocando de login. "
       "O gestor diz que sempre foi assim e que o mais importante é a rapidez do atendimento.",
       ("Propor uma conta para cada pessoa, com um jeito rápido de entrar",
        "Com conta individual, o registro mostra quem abriu ou alterou cada prontuário. A rapidez se resolve com um login ágil, sem abrir mão de saber quem fez o quê."),
       [("Manter o login único e trocar a senha de tempos em tempos",
         "Trocar a senha de vez em quando não resolve: continua sem dar para saber quem abriu cada prontuário, e todos do plantão a conhecem."),
        ("Aceitar o pedido do gestor, porque o atendimento é o mais importante",
         "A agilidade importa, mas um login dividido apaga a responsabilidade de cada pessoa e dificulta apurar qualquer incidente. Dá para ter as duas coisas.")],
       ["Mostre ao gestor um jeito rápido de entrar com conta individual, como cartão de acesso ou troca rápida de usuário.",
        "Crie as contas e dê a cada pessoa só o perfil da função dela.",
        "Desative o login único quando todos estiverem com conta e registre a mudança."]),

    _c("tela_a_vista", 1, "Tela virada para a fila",
       "O computador da recepção fica de frente para a sala de espera. Quem está na fila consegue ler o nome e o horário dos pacientes na agenda. "
       "A tela só bloqueia quando alguém aperta o botão.",
       ("Virar a tela, pôr filtro de privacidade e bloqueio automático",
        "São três medidas baratas que se completam: a tela deixa de ser vista de longe, o filtro reduz o ângulo de leitura e o bloqueio automático protege quando a pessoa se afasta."),
       [("Pedir que a recepção lembre de bloquear a tela sempre que se levantar",
         "Depender só da memória falha nos dias corridos. O bloqueio automático protege mesmo quando alguém esquece, e a posição da tela continua exposta."),
        ("Não mexer: são só nomes e horários, não há dado de saúde",
         "Quem aparece numa agenda de clínica já revela que a pessoa é paciente ali, e em alguns casos a especialidade conta mais ainda. O cuidado é pequeno e barato.")],
       ["Gire a tela ou o balcão para que a fila não enxergue, e teste olhando da sala de espera.",
        "Compre filtros de privacidade para as telas da recepção, se girar não bastar.",
        "Configure o bloqueio por inatividade e ensine o atalho para bloquear rápido (tecla Windows e L)."]),

    _c("usuario_desligado", 1, "Ex-funcionário ainda com acesso",
       "Ao revisar as contas, você vê que uma auxiliar que saiu da clínica há semanas ainda tem usuário ativo no sistema de prontuário e no e-mail da empresa. "
       "O RH nunca avisou a TI da saída.",
       ("Desativar os acessos agora, olhar os registros e avisar o responsável",
        "Desativar, e não apagar, corta o risco já e preserva os registros para conferir se houve uso depois da saída. Avisar o responsável permite apurar e acertar o processo."),
       [("Apagar a conta para não deixar rastro",
         "Apagar destrói registros que podem ser necessários para apurar uso indevido. Desativar corta o acesso sem perder isso."),
        ("Deixar como está, porque ela provavelmente não vai voltar",
         "Conta esquecida é porta aberta: qualquer pessoa que souber a senha entra, e um acesso indevido ficaria registrado em nome da ex-funcionária."),
        ("Esperar o RH mandar o aviso oficial da saída para só então desativar a conta",
         "A saída já aconteceu e o risco fica aberto a cada hora. Desative já e peça ao RH o aviso formal depois, para a próxima vez não depender de sorte.")],
       ["Desative a conta no sistema, no e-mail, na rede e em qualquer acesso remoto, sem apagar.",
        "Consulte os registros de acesso desde a saída; se houver uso, avise o responsável e o encarregado como possível incidente.",
        "Combine com o RH um aviso a cada saída ou mudança de função e anote o ajuste."]),

    _c("parente_exame", 1, "Parente de colega pede exame",
       "Um colega da clínica diz que o pai fez um exame ontem e pede que você “dê uma olhada rápida” no sistema para ver o resultado e evitar a espera do laudo. "
       "O seu perfil de TI tem acesso técnico a esses dados.",
       ("Não olhar e orientar o colega a pedir pelo caminho normal da clínica",
        "Ter acesso técnico não autoriza consultar dado de paciente por favor ou curiosidade. O exame é de uma pessoa que não permitiu isso, e o pedido deve seguir o caminho oficial da clínica."),
       [("Olhar rapidamente e só contar ao colega que está tudo bem com o exame",
         "Mesmo uma frase solta revela dado de saúde, e a consulta fica registrada em seu nome sem motivo de trabalho. Até “só olhar” já é acesso indevido."),
        ("Olhar o exame se o colega garantir que o pai concordou com isso",
         "A autorização precisa vir do próprio paciente ou do responsável legal pelo canal da clínica, e não por um terceiro dizendo que ele concordou.")],
       ["Explique ao colega, com gentileza, que o resultado é entregue ao paciente ou a quem ele autorizar pelo canal da clínica.",
        "Se ele insistir, avise o seu gestor ou o encarregado. Não abra o exame."]),

    _c("acesso_copiado", 1, "Acesso novo igual ao do colega",
       "Chega uma pessoa nova no financeiro, e o gestor pede: “dê o mesmo acesso do colega mais antigo”. "
       "Esse colega está lá há anos e tem acesso a muita coisa, inclusive a áreas clínicas.",
       ("Dar o perfil padrão do financeiro e liberar mais só com justificativa",
        "O acesso nasce do que a função precisa, e não do que o colega acumulou com os anos. Se faltar algo, o gestor pede e justifica, e a TI registra."),
       [("Copiar as permissões do colega, que é o jeito mais rápido",
         "Quem está há anos costuma ter acessos que sobraram de funções antigas. Copiar leva tudo isso para a pessoa nova, inclusive dados clínicos que o financeiro não precisa."),
        ("Dar acesso total por enquanto e reduzir depois que ela aprender o trabalho",
         "Acesso dado de sobra quase nunca é retirado depois, e nesse meio-tempo a pessoa vê o que não deveria. O caminho seguro é começar pequeno e ampliar.")],
       ["Use o perfil padrão do setor financeiro, ou crie um, se não houver.",
        "Peça ao gestor que escreva no chamado qualquer acesso extra e o motivo.",
        "Aproveite para pedir uma revisão dos acessos do colega mais antigo, que pode ter permissões a mais."]),

    _c("wifi_visitantes", 1, "Wi-Fi da sala de espera",
       "A clínica quer oferecer Wi-Fi aos pacientes na sala de espera. O gestor sugere usar a mesma rede e a mesma senha dos computadores da recepção, porque “já está tudo configurado”.",
       ("Criar uma rede separada para visitantes, sem acesso à rede interna da clínica",
        "Com a rede de visitantes isolada, um celular infectado ou curioso na sala de espera não alcança o sistema de prontuário nem os computadores da clínica."),
       [("Usar a mesma rede da clínica e só trocar a senha por uma bem mais simples",
         "Quem entra na rede dos computadores pode tentar alcançar os sistemas internos. Uma senha mais simples só facilita a entrada."),
        ("Dar a senha do Wi-Fi da clínica só a quem pedir, sem anotar quem recebeu",
         "A senha passa de mão em mão e continua valendo. Quem a tiver entra na rede interna, e não há como controlar quem a repassou.")],
       ["Configure no roteador uma rede de visitantes, separada da rede interna e com os aparelhos isolados entre si.",
        "Use uma senha própria para visitantes e troque quando for preciso.",
        "Teste com um celular na rede de visitantes: ele não deve conseguir abrir o sistema da clínica."]),

    _c("print_mensagem", 1, "Prontuário por app de mensagem",
       "Um médico pede que você ajude a mandar, pelo aplicativo de mensagens pessoal dele, uma foto do prontuário de um paciente para outro médico dar uma segunda opinião. "
       "Ele diz que é urgente.",
       ("Oferecer o canal aprovado da clínica e registrar o envio",
        "Mesmo com urgência, o caminho deve ser um canal que a clínica controla, onde fica o registro. Aplicativo pessoal sai do controle da clínica."),
       [("Mandar a foto por lá, mas só desta vez, porque o caso é urgente",
         "O dado sai da clínica para um aparelho e uma conta que ela não controla, e a imagem pode ficar nas cópias automáticas do celular. A urgência não muda o canal."),
        ("Recusar o pedido e dizer ao médico que não existe outro jeito",
         "Recusar sem oferecer saída leva o médico a usar o aplicativo por conta própria, e o risco continua sem controle. Mostrar o canal certo resolve a urgência com segurança."),
        ("Mandar a foto e pedir que ele apague a conversa logo depois",
         "Apagar depois não desfaz o envio: o outro lado pode ter salvo a imagem, e as cópias do aplicativo não estão sob controle da clínica.")],
       ["Mostre o canal aprovado, como o e-mail da clínica ou o compartilhamento do próprio sistema, e ajude a enviar.",
        "Lembre que a decisão de compartilhar é do médico e que só deve ir o necessário para a segunda opinião.",
        "Se a clínica ainda não tem canal aprovado, avise o encarregado: esse pedido vai se repetir."]),

    # --- Nível 2: intermediário ---
    _c("notebook_roubado", 2, "Notebook roubado do carro",
       "Uma enfermeira avisa que o notebook de trabalho foi levado do carro dela. Nele havia planilhas de pacientes e o acesso ao sistema da clínica. "
       "Ela está constrangida e pergunta se precisa mesmo contar.",
       ("Avisar já o responsável e o encarregado e cortar os acessos do notebook",
        "Quanto mais cedo se corta o acesso e se avalia o risco, menor o estrago. A decisão de comunicar a autoridade e os pacientes é do controlador, com a ajuda do encarregado."),
       [("Esperar uns dias para ver se o notebook é encontrado antes de avisar",
         "Cada dia parado deixa a conta e os dados expostos. Se o notebook aparecer, o aviso já feito não atrapalha em nada."),
        ("Só trocar a senha dela e não comentar com mais ninguém",
         "Trocar a senha ajuda, mas não basta: pode haver sessões abertas, dados gravados no disco e pacientes afetados. O responsável precisa saber para decidir o que fazer."),
        ("Dizer a ela que não precisa contar, para evitar pânico",
         "Esconder um incidente atrasa a defesa e deixa a clínica sem preparo se os dados aparecerem. Quem avisa de boa-fé deve ser ouvido, e não repreendido.")],
       ["Desative a conta e as sessões abertas da enfermeira e, se houver como, bloqueie ou apague o notebook à distância.",
        "Descubra o que havia no aparelho (quais planilhas, se o disco era criptografado) e entregue ao encarregado.",
        "Registre o horário, o que foi feito e quem foi avisado; deixe a decisão sobre comunicações com o controlador e o jurídico."]),

    _c("hd_sem_criptografia", 2, "Backup em HD sem criptografia",
       "O backup semanal da clínica vai para um HD externo comum, que o responsável leva para casa toda sexta-feira. "
       "O disco não tem senha nem criptografia, e a mochila já foi esquecida no ônibus uma vez.",
       ("Criptografar o HD e definir um local seguro e aprovado para guardá-lo",
        "Com o disco criptografado, quem o encontrar não lê os dados. Um local seguro e aprovado, como um armário trancado, reduz também o risco de perda no caminho."),
       [("Seguir levando e pedir ao responsável que tome cuidado",
         "Cuidado não substitui proteção: um esquecimento ou um roubo expõe todos os pacientes de uma vez. A criptografia faz do disco perdido só um disco perdido."),
        ("Pôr uma senha no Windows do computador de onde o backup sai",
         "A senha do computador não protege o HD: qualquer outro computador lê o disco sem pedir senha nenhuma. O que protege é a criptografia do próprio disco.")],
       ["Ative a criptografia do disco externo, com o recurso do sistema operacional, e guarde a chave de recuperação em outro lugar seguro.",
        "Defina com o responsável onde o HD fica guardado e quem pode retirá-lo.",
        "Teste a restauração de um arquivo do backup, para ter certeza de que a criptografia não impediu a leitura."]),

    _c("descarte_computadores", 2, "Descarte de computadores antigos",
       "A clínica vai trocar os computadores da recepção e dos consultórios. Um gestor quer doar as máquinas antigas a uma escola depois de “formatar rapidinho”. "
       "Os discos tiveram prontuários e exames.",
       ("Apagar os discos com segurança, ou destruí-los, e registrar antes de doar",
        "A formatação rápida não apaga os dados de verdade, e quem tiver o programa certo os recupera. O apagamento seguro, ou a destruição do disco, resolve, e o registro prova o que foi feito."),
       [("Fazer a formatação rápida e doar, como o gestor sugeriu",
         "A formatação rápida só apaga o “índice” do disco: os arquivos de prontuários e exames continuam lá e podem ser recuperados por quem receber a máquina."),
        ("Entregar as máquinas a uma empresa de coleta, sem apagar nada antes",
         "Sem apagar antes, os discos seguem com todos os dados para as mãos de terceiros. A responsabilidade pelo apagamento é da clínica, mesmo que a empresa de coleta seja boa."),
        ("Guardar as máquinas num armário, sem mexer nos discos",
         "Guardar não resolve: os dados continuam lá, sem controle, e o armário pode ser aberto por qualquer um. Se a máquina não será mais usada, o disco deve ser apagado ou destruído.")],
       ["Faça a lista das máquinas (com o número de série) e identifique ou retire cada disco.",
        "Apague cada disco com um programa de apagamento seguro, ou destrua-o fisicamente, se não for reaproveitar.",
        "Guarde o registro do que foi feito (data, máquina, método e quem fez) antes de doar ou descartar."]),

    _c("multifuncional_devolucao", 2, "Multifuncional a devolver",
       "A clínica vai devolver à locadora uma multifuncional que digitalizava exames e documentos de pacientes. "
       "O técnico da locadora diz que vem buscá-la hoje e que “não precisa se preocupar, a gente cuida”.",
       ("Pedir o apagamento do disco e um comprovante antes de entregar",
        "Muitas multifuncionais guardam no disco interno cópias do que foi digitalizado. Sem apagar, essas imagens vão para a locadora, e o comprovante deixa claro quem ficou responsável."),
       [("Confiar na locadora, que certamente apaga tudo quando recebe a máquina",
         "Sem combinar e sem comprovante, ninguém garante isso. A clínica é quem responde pelos dados dos pacientes que passaram pela máquina."),
        ("Digitalizar uma folha em branco algumas vezes, para sobrescrever",
         "Isso não limpa nada: as imagens antigas continuam guardadas no disco. É preciso usar a função de apagamento da máquina ou retirar o disco.")],
       ["Veja no manual ou nas configurações da máquina a função de apagar os dados do disco e use-a.",
        "Peça à locadora, por escrito, a confirmação de que o disco foi apagado ou será destruído, e guarde o comprovante.",
        "Se não for possível apagar, negocie com a locadora a retirada e a destruição do disco antes da devolução."]),

    _c("pendrive_medico", 2, "Pendrive pessoal com exames",
       "Um médico quer levar para casa, num pendrive pessoal, os exames de alguns pacientes para estudar os casos no fim de semana. "
       "O pendrive não tem senha, e o computador de casa é usado também pela família.",
       ("Oferecer um jeito seguro de ver os exames fora da clínica, sem cópia solta",
        "Assim os dados continuam sob o controle da clínica, com registro de quem acessou, e nada fica solto em aparelho de casa. A cópia em pendrive é o que se evita."),
       [("Copiar os exames no pendrive e pedir que ele tome cuidado",
         "Pendrive sem senha, perdido ou emprestado, expõe todos os exames, e um computador de uso familiar pode copiar, infectar ou apagar os arquivos."),
        ("Copiar os exames sem o nome do paciente",
         "Tirar só o nome nem sempre basta: data, tipo de exame e outros detalhes ainda podem apontar para a pessoa, e o médico perderia a ligação com o prontuário."),
        ("Negar o pedido sem explicar nem oferecer outra saída",
         "O médico vai achar um jeito por conta própria, e pior. Cabe à TI propor uma saída segura, e não só dizer não.")],
       ["Ofereça o acesso remoto aprovado pela clínica, como uma VPN com verificação em duas etapas, se existir.",
        "Se não existir, empreste um notebook da clínica com disco criptografado, anotando a retirada e a devolução.",
        "Registre o pedido e avise o encarregado: se a clínica não tem regra para pendrives, ela precisa de uma."]),

    _c("email_errado", 2, "E-mail com exame para o errado",
       "A recepção mandou por e-mail o resultado do exame de um paciente para outra pessoa com nome parecido. "
       "Percebeu o erro minutos depois e pediu a sua ajuda para “sumir com isso antes que alguém descubra”.",
       ("Avisar o responsável e o encarregado e tentar recolher o e-mail",
        "É um incidente, mesmo pequeno: quem decide se há risco e quem precisa ser avisado é o controlador, com o encarregado. Recolher a mensagem e pedir que o destinatário apague reduz o dano."),
       [("Apagar o e-mail enviado dos registros e não comentar com ninguém",
         "Apagar na clínica não apaga o que já chegou ao outro lado, e esconder o fato impede que se avalie o risco e que se tome providência. Se ele aparecer depois, a situação piora."),
        ("Pedir que o destinatário apague e dar o caso por encerrado",
         "Pedir a exclusão é um bom passo, mas não encerra: falta registrar o que houve, avisar o encarregado e avaliar o risco para o paciente."),
        ("Culpar a recepcionista e pedir mais atenção da próxima vez",
         "Culpar faz as pessoas esconderem os erros seguintes. O caso se corrige com registro e com um jeito de evitar a repetição, como conferir o endereço antes do envio.")],
       ["Peça ao destinatário, por escrito, que apague a mensagem e o anexo sem abrir nem repassar, e guarde a resposta.",
        "Anote o que foi enviado, quando e para quem, e leve ao encarregado para ele avaliar o risco.",
        "Sugira uma conferência extra antes de enviar exames, como conferir o nome e o endereço de e-mail do paciente."]),

    _c("logs_desligados", 2, "Desligar registros por lentidão",
       "O sistema de prontuário ficou lento, e o fornecedor sugere desligar o registro detalhado de acessos para “ganhar desempenho”. "
       "O gestor pergunta se pode desligar, já que ninguém olha esses registros mesmo.",
       ("Manter o registro ligado e buscar outra causa com o fornecedor",
        "Sem o registro, não se sabe quem abriu um prontuário num incidente nem se atende o paciente que pergunta. A lentidão tem outras causas possíveis, como disco cheio ou falta de memória."),
       [("Desligar o registro, já que ninguém o olha",
         "O registro só mostra o seu valor quando algo dá errado, e aí já é tarde para criá-lo. Ninguém olhar hoje é motivo para começar a olhar, e não para apagar a prova."),
        ("Desligar o registro só nos horários de movimento e ligar de novo à noite",
         "Os horários de movimento são justamente quando mais se abrem prontuários. Um registro com buracos deixa de provar quem fez o quê.")],
       ["Peça ao fornecedor que investigue a lentidão sem desligar o registro (espaço em disco, memória, banco de dados).",
        "Veja se o próprio registro está pesando e, se estiver, leve-o para um local com mais espaço, sem apagar o que a clínica precisa guardar.",
        "Combine com o encarregado quem vai olhar os registros e de quanto em quanto tempo; uma conferência simples já ajuda."]),

    _c("camera_sala", 2, "Câmeras na sala de espera",
       "A clínica tem câmeras na recepção e na sala de espera, por segurança. "
       "As gravações ficam num computador da recepção, sem senha, e qualquer funcionário pode assistir ou copiar para o celular.",
       ("Restringir o acesso, registrar quem vê e definir o tempo de guarda",
        "Imagem de pessoas também é dado pessoal e, na clínica, pode revelar quem é paciente. Acesso com conta própria, registro de quem assiste e um tempo de guarda definido reduzem o risco."),
       [("Manter como está, porque as câmeras são para a segurança de todos",
         "A finalidade de segurança é legítima, mas ela não dá a qualquer funcionário o direito de assistir ou copiar as imagens. O acesso deve ser só de quem precisa."),
        ("Desligar as câmeras, porque filmar pacientes é proibido",
         "O problema aqui é o acesso solto às gravações, e não só a existência das câmeras. As regras sobre filmar e avisar devem ser confirmadas com o jurídico."),
        ("Pôr uma senha nas gravações, mas deixar todos os funcionários saberem",
         "Uma senha que todos conhecem protege pouco e não mostra quem assistiu. O acesso deve ser de poucas pessoas, cada uma com a sua conta.")],
       ["Passe o acesso às gravações para poucas pessoas autorizadas, cada uma com conta própria, e desligue a cópia para celulares.",
        "Peça ao responsável que defina por quanto tempo as imagens são guardadas e programe a exclusão automática.",
        "Confira com o jurídico o aviso de câmeras na entrada e a finalidade, e deixe o encarregado informado."]),

    # --- Nível 3: mais difícil ---
    _c("fornecedor_remoto", 3, "Fornecedor quer acesso fixo",
       "O fornecedor do sistema de prontuário pede acesso remoto permanente ao servidor da clínica, com uma conta de administrador usada por toda a equipe dele, "
       "“para agilizar os chamados”. O contrato atual não fala sobre isso.",
       ("Liberar só por chamado, com conta nominal, e ajustar o contrato",
        "O fornecedor é operador e deve ter acesso só ao que precisa e pelo tempo do atendimento. Conta nominal mostra quem entrou, e o contrato deve dizer o que ele pode fazer com os dados."),
       [("Aceitar o acesso permanente, porque o fornecedor é de confiança",
         "Confiar não substitui controlar: acesso permanente, com conta dividida, não mostra quem entrou nem quando, e um erro ou uma invasão do lado do fornecedor chega direto à clínica."),
        ("Entregar a senha de administrador atual, para ele se virar",
         "A senha de administrador dá acesso a tudo, inclusive a dados que o atendimento não precisa. Pior, ela passaria a existir fora do controle da clínica."),
        ("Recusar qualquer acesso remoto e exigir que ele venha à clínica",
         "Pode ser seguro, mas é caro e lento, e leva o fornecedor a buscar atalhos. O acesso remoto controlado dá o mesmo resultado com segurança.")],
       ["Crie uma conta nominal, com o menor perfil possível, que só é ativada quando há um chamado aberto.",
        "Exija verificação em duas etapas no acesso e registre quem entrou, quando e o que fez.",
        "Leve ao jurídico a revisão do contrato: finalidade, confidencialidade, aviso de incidente e o destino dos dados quando o contrato acabar."]),

    _c("planilha_marketing", 3, "Planilha para a campanha",
       "O marketing pede a exportação completa da base de pacientes, com nome, telefone, e-mail e diagnóstico, para uma campanha de “cuide da sua saúde” feita por uma agência externa. "
       "O prazo é curto.",
       ("Não exportar e levar ao encarregado e ao jurídico",
        "O dado foi coletado para o atendimento, e usá-lo numa campanha é outro motivo, que precisa de base legal própria. Diagnóstico é dado de saúde e dificilmente se justifica numa agência."),
       [("Exportar tudo e mandar para a agência com um aviso de confidencialidade",
         "Um aviso de confidencialidade não cria a base legal que falta, e a agência passaria a ter dados de saúde sem necessidade. A clínica continua responsável pelo uso."),
        ("Exportar sem o nome, só com o telefone e o diagnóstico dos pacientes",
         "Telefone mais diagnóstico ainda identifica a pessoa e é uma combinação sensível. Tirar o nome não anonimiza, e o uso continua sendo novo para aquele dado."),
        ("Exportar só quem consultou mais de uma vez, que “já é cliente”",
         "Ser cliente não autoriza qualquer uso. A pergunta é se existe base legal para esta finalidade, e quem responde é o encarregado com o jurídico, e não a frequência das consultas.")],
       ["Responda ao marketing que o pedido foi para análise e pergunte a finalidade exata da campanha.",
        "Leve ao encarregado e ao jurídico o que será enviado, para quem e por quê. Dados de saúde dificilmente se justificam numa campanha.",
        "Se for aprovada, exporte só os campos aprovados, entregue por canal seguro e registre o que saiu."]),

    _c("sequestro_dados", 3, "Sequestro de dados na tela",
       "De manhã, a recepção chama: a tela mostra uma mensagem dizendo que os arquivos foram bloqueados e que é preciso pagar para recuperá-los. "
       "Alguns arquivos já aparecem com nomes estranhos, e o computador está ligado na rede da clínica.",
       ("Isolar o computador da rede e avisar já o responsável e o encarregado",
        "Tirar da rede (cabo e Wi-Fi) é o que mais ajuda a impedir que o vírus chegue a outros computadores e aos backups. O aviso rápido permite decidir o que fazer, e a decisão é do responsável."),
       [("Pagar o resgate rápido para recuperar o acesso",
         "Pagar não garante a devolução dos dados, financia o crime e pode marcar a clínica como alvo fácil. Uma decisão assim cabe à direção, com orientação, e não à pressa de uma manhã."),
        ("Reiniciar e formatar o computador logo, para limpar o vírus",
         "Formatar apaga as provas de como o ataque entrou e pode destruir dados que ainda dariam para recuperar. Antes é preciso isolar, avaliar e guardar as evidências."),
        ("Esperar o fim do expediente para não parar o atendimento",
         "Cada minuto ligado à rede pode espalhar o bloqueio para outros computadores e para os backups. O atendimento se reorganiza com o plano de contingência.")],
       ["Tire o cabo de rede e desligue o Wi-Fi do computador. Se não conseguir isolá-lo, desligue-o. Não apague nada, não responda à mensagem e não pague: o resgate não é decisão da TI.",
        "Avise o responsável e o encarregado e anote o horário, a mensagem exibida e os computadores que parecem afetados.",
        "Confira se os backups estão fora da rede e intactos, e só restaure depois que a causa for tratada, seguindo o plano de resposta da clínica."]),

    _c("quem_viu_prontuario", 3, "Quem viu o meu prontuário?",
       "Uma paciente escreve à clínica perguntando quem acessou o prontuário dela e quando. "
       "A recepção encaminha a mensagem para você, porque “a TI é que tem esses registros”.",
       ("Levar o pedido ao encarregado e entregar o relatório de acessos",
        "É um pedido do titular sobre os seus dados, e a resposta deve seguir o caminho oficial da clínica. A TI fornece os dados técnicos, e quem confere o que pode ser informado e responde ao paciente é o encarregado."),
       [("Responder à paciente direto, com a lista de quem acessou o prontuário",
         "A resposta tem regras e pode envolver dados de outras pessoas. Ela deve ser conferida e enviada por quem responde pela clínica."),
        ("Dizer que a clínica não guarda esse tipo de registro",
         "Se a clínica mantém o registro, dizer que não existe é falso e a resposta pode ser contestada. Se não mantém, isso é uma falha que deve ser levada ao responsável.")],
       ["Encaminhe a mensagem ao encarregado, sem responder o conteúdo à paciente.",
        "Extraia dos registros os acessos ao prontuário daquela pessoa no período pedido e entregue ao encarregado.",
        "Anote que o pedido chegou e o que foi entregue; se o sistema não guarda esses registros, avise também o encarregado."]),

    _c("pedido_por_telefone", 3, "Pedido de dados por telefone",
       "Alguém liga para a clínica dizendo ser da polícia e pede, com urgência, o endereço e o histórico de atendimento de um paciente. "
       "A recepção transfere a ligação para você, porque “a TI mexe no sistema”.",
       ("Não passar nada pelo telefone e encaminhar ao jurídico e ao encarregado",
        "Quem liga pode não ser quem diz ser, e dados de saúde só devem sair para uma autoridade por pedido formal, conferido pelo jurídico. Pedir o contato oficial protege o paciente e a clínica."),
       [("Passar o endereço, que é só um dado cadastral",
         "O endereço de um paciente já mostra que ele é paciente, e a ligação pode ser um golpe para achar alguém. Nenhum dado sai sem conferir quem pede e com que base."),
        ("Pedir o número do documento da pessoa e, se estiver certo, passar",
         "Número de documento ou de matrícula se consegue de muitas formas, e por telefone não dá para confirmar quem fala. A conferência é feita por canal oficial e pelo jurídico."),
        ("Pedir que a pessoa mande o pedido por um e-mail comum e responder por lá",
         "Um e-mail qualquer também não prova quem é o autor. O pedido de uma autoridade deve chegar por canal oficial e ser avaliado pelo jurídico, que decide o que cabe responder.")],
       ["Diga que a clínica só responde a pedidos formais e peça o nome, o órgão e um contato oficial, sem confirmar se a pessoa é paciente.",
        "Anote o horário, o número de onde ligaram e o que foi pedido, e leve ao jurídico e ao encarregado.",
        "Avise a recepção para não confirmar nem negar por telefone que alguém é paciente."]),

    _c("ia_publica", 3, "Prontuário num assistente de IA",
       "Um médico mostra que copiou o texto de um prontuário, com o nome do paciente, para um assistente de inteligência artificial gratuito da internet, para resumir o caso. "
       "Ele gostou do resultado e pede que você libere o uso para todos.",
       ("Explicar o risco, parar o uso com dados reais e avisar o encarregado",
        "Ao colar o prontuário, o dado de saúde sai para um serviço que a clínica não contratou nem avaliou, e não se sabe o que ele faz com os dados. É preciso avaliar uma ferramenta aprovada, com contrato, antes."),
       [("Liberar o uso para todos, já que o resultado ficou bom e economiza tempo",
         "O resultado ser bom não diz nada sobre para onde vão os dados. Liberar sem avaliar espalharia o problema para toda a clínica."),
        ("Liberar, mas pedir que tirem só o nome do paciente antes de colar",
         "Sem o nome, o texto ainda traz idade, doença, datas e outros detalhes que podem apontar para a pessoa. Tirar o nome não anonimiza, e a ferramenta continua sem avaliação."),
        ("Proibir qualquer uso de IA na clínica, para nunca ter problema",
         "Proibir tudo costuma fazer as pessoas usarem escondido. O melhor é oferecer uma ferramenta avaliada e aprovada, com regras claras do que pode ser colocado nela.")],
       ["Peça ao médico que não use mais dados de pacientes nesse serviço e explique o motivo, sem bronca.",
        "Leve ao encarregado: dado de saúde foi enviado a um serviço sem contrato, e ele avalia se é um incidente.",
        "Proponha avaliar uma ferramenta aprovada pela clínica e uma regra simples sobre o que pode ou não ser colocado em ferramentas de IA."]),

    _c("copia_para_teste", 3, "Base real para testes",
       "A empresa que atualiza o sistema da clínica pede uma cópia da base real, com todos os pacientes, para testar a nova versão no notebook do desenvolvedor. "
       "Ela diz que dados de mentira não reproduzem os problemas.",
       ("Entregar uma base de testes com dados fictícios ou anonimizados",
        "Para quase todo teste não é preciso saber quem é cada pessoa. Dados fictícios ou de fato anonimizados evitam que uma base real de pacientes viaje para um notebook fora do controle da clínica."),
       [("Entregar a cópia real, com um termo de confidencialidade assinado",
         "O termo ajuda no contrato, mas não protege um notebook perdido ou invadido. Quem recebe dados reais precisa de necessidade clara e de proteção equivalente à da clínica."),
        ("Entregar a cópia real, mas só dos pacientes mais antigos",
         "Pacientes antigos continuam sendo pessoas com dados de saúde. Diminuir a quantidade reduz o tamanho do problema, e não a necessidade de justificar e proteger.")],
       ["Gere uma base de teste com dados inventados ou com dados reais de fato anonimizados.",
        "Se o fornecedor provar que precisa de dados reais, leve ao encarregado e ao jurídico, e prefira que o teste seja feito dentro do ambiente da clínica.",
        "Registre o que foi entregue e a quem, e combine por escrito que tudo será apagado depois do teste."]),

    _c("acesso_curioso", 3, "Suspeita de acesso curioso",
       "Ao olhar os registros, você nota que uma funcionária do administrativo abriu várias vezes o prontuário de uma pessoa conhecida na cidade, que não é atendida por ela, e o de uma vizinha. "
       "Ninguém pediu essa checagem.",
       ("Guardar os registros como prova e avisar o responsável e o encarregado",
        "Acesso sem motivo de trabalho é uso indevido. A apuração (RH, jurídico, encarregado) deve seguir um caminho formal, com os registros preservados e sem expor a pessoa antes da hora."),
       [("Ligar para ela e cobrar uma explicação por conta própria",
         "Confrontar sozinho pode alertar a pessoa antes da apuração, estragar provas e expor a TI a problemas. A conversa deve vir do RH ou do responsável, depois da análise."),
        ("Bloquear a conta dela e comentar o caso com os colegas",
         "Comentar o caso expõe a funcionária e os pacientes antes de qualquer apuração. Bloquear, se for necessário, é decisão do responsável, junto com a investigação e sem alarde."),
        ("Apagar os registros para o caso não virar escândalo",
         "Apagar os registros é destruir a prova e pode fazer da TI parte do problema. Os registros existem justamente para casos assim.")],
       ["Exporte e guarde os registros relevantes num local protegido, com data e hora, sem alterar nada.",
        "Entregue o relatório só ao responsável e ao encarregado, e não comente com colegas.",
        "Siga o que o responsável decidir, como suspender o acesso ou apurar com o RH, e registre as ações da TI."]),
]


# --- 3) Lista de verificação da TI de uma clínica: coisas práticas e baratas primeiro ---
ITENS = [
    Item("contas_individuais", ACESSO, "Cada pessoa usa a sua própria conta (nada de login dividido)",
         "Só com conta individual o registro mostra quem abriu ou alterou um prontuário. Login compartilhado apaga a responsabilidade de cada um.",
         "Liste hoje os logins que várias pessoas usam e crie uma conta para cada pessoa, começando pelos setores que mexem em prontuário."),
    Item("perfis_minimos", ACESSO, "Perfis de acesso por função, com o mínimo necessário",
         "Quanto menos gente vê os dados, menor o risco de vazamento, de erro e de curiosidade. Na saúde, o acesso vem da função, e não do cargo mais alto.",
         "Escreva numa folha o que cada setor precisa ver (recepção, enfermagem, médicos, financeiro) e ajuste os acessos do sistema a isso. Revise de vez em quando."),
    Item("segundo_fator", ACESSO, "Verificação em duas etapas nos acessos mais importantes",
         "Senha roubada é uma das portas de entrada mais comuns. A segunda etapa faz a senha, sozinha, deixar de bastar.",
         "Comece pelo e-mail da clínica, pelo acesso remoto e pelas contas de administrador. Muitos serviços já oferecem essa opção nas configurações."),
    Item("desligamento", ACESSO, "Roteiro para tirar o acesso de quem sai ou muda de função",
         "Conta esquecida de ex-funcionário é uma porta aberta, e o uso dela fica registrado em nome de quem já saiu.",
         "Combine com o RH um aviso a cada saída ou mudança de função. Na TI, mantenha uma lista simples (e-mail, sistema, rede, acesso remoto) para desativar a conta sem apagá-la logo."),

    Item("backup_automatico", BACKUP, "Backup automático dos sistemas e dos dados dos pacientes",
         "Falha de disco, vírus e erro humano acontecem. Sem cópia, a clínica pode perder o histórico dos pacientes, e isso também é um problema de segurança dos dados.",
         "Comece pelo que mais importa (sistema de prontuário e agenda) e programe a cópia automática. Backup que depende de alguém lembrar não dura."),
    Item("copia_fora", BACKUP, "Pelo menos uma cópia guardada fora do local e fora da rede",
         "Vírus que bloqueiam arquivos também atingem as cópias que ficam ligadas à mesma rede. Uma cópia separada salva a clínica.",
         "Escolha um lugar seguro e aprovado (um serviço contratado, com contrato, ou um disco criptografado guardado em outro local) e mantenha uma cópia que não fica sempre ligada ao computador."),
    Item("backup_criptografado", BACKUP, "Cópias criptografadas e com acesso restrito",
         "O backup tem os mesmos dados dos pacientes que o sistema. Um disco perdido sem criptografia expõe tudo de uma vez.",
         "Ative a criptografia nos discos de backup e no serviço de cópias, guarde a chave de recuperação em outro lugar e defina quem pode retirar os discos."),
    Item("teste_restauracao", BACKUP, "Teste de restauração feito de tempos em tempos",
         "Backup que nunca foi restaurado é só uma esperança. Muita gente descobre que a cópia não funciona justamente na hora do desastre.",
         "Escolha um arquivo ou uma pasta de teste, restaure para outro lugar e confira se abre. Anote a data e repita de tempos em tempos."),

    Item("disco_criptografado", EQUIPAMENTOS, "Notebooks e celulares da clínica com o disco criptografado",
         "Aparelho perdido ou roubado é um dos jeitos mais comuns de expor dados. Com o disco criptografado, quem leva o aparelho não consegue ler o que há nele.",
         "Comece pelos notebooks que saem da clínica: ative o recurso de criptografia do próprio sistema e guarde a chave de recuperação em local seguro."),
    Item("bloqueio_tela", EQUIPAMENTOS, "Bloqueio automático de tela e telas fora da vista do público",
         "Telas abertas em recepções e consultórios mostram dados a quem passa. O bloqueio automático protege mesmo quando alguém esquece.",
         "Configure o bloqueio por inatividade em todos os computadores (por política do sistema, se possível) e reposicione as telas que ficam voltadas para a sala de espera."),
    Item("atualizacoes", EQUIPAMENTOS, "Sistema, programas e antivírus atualizados",
         "Muitos ataques usam falhas que as atualizações já corrigiram. Quem atualiza fecha essas portas.",
         "Ligue as atualizações automáticas dos computadores e do antivírus e faça uma lista dos sistemas antigos que não recebem mais correções, para planejar a troca."),
    Item("midias_removiveis", EQUIPAMENTOS, "Regra para pendrives e discos externos",
         "Mídia solta se perde e pode trazer vírus. É um dos jeitos mais fáceis de levar dado de paciente para fora da clínica.",
         "Defina que só pendrives da clínica, criptografados, podem ter dados de pacientes, e que o resto das cópias vai por um canal aprovado. Comece explicando a regra à equipe."),

    Item("trilha_prontuario", LOGS, "Registro de quem abre, altera e imprime prontuários",
         "Sem o registro, não dá para investigar um acesso indevido nem responder ao paciente que pergunta quem viu o prontuário dele.",
         "Pergunte ao fornecedor do sistema se a trilha de auditoria existe e está ligada. Se não estiver, peça para ativar e anote a resposta."),
    Item("logs_protegidos", LOGS, "Registros guardados em lugar protegido, que usuários comuns não apagam",
         "Um registro que qualquer um pode alterar não serve como prova, e quem faz algo errado costuma tentar apagar o rastro.",
         "Guarde cópias dos registros em outro local, com acesso só da TI e do responsável, e defina com o encarregado por quanto tempo serão mantidos."),
    Item("revisao_logs", LOGS, "Alguém olha os registros de vez em quando",
         "O registro sozinho só ajuda depois do problema. Uma olhada regular pode achar o acesso estranho antes que vire incidente.",
         "Marque um dia para uma conferência simples: acessos de madrugada, muitos prontuários abertos em pouco tempo e contas de quem já saiu."),
    Item("alertas_basicos", LOGS, "Alertas simples para o que é grave",
         "Quem descobre o problema semanas depois já perdeu a chance de agir rápido.",
         "Comece com avisos por e-mail para o que o sistema já sabe detectar: muitas senhas erradas seguidas, nova conta de administrador e entrada fora do horário."),

    Item("lista_fornecedores", FORNECEDORES, "Lista dos fornecedores que tocam em dados de pacientes",
         "Não se protege o que não se conhece. Sistema, nuvem, suporte técnico e laboratório podem ter acesso a dados de pacientes.",
         "Faça uma tabela simples: fornecedor, que dado acessa, como acessa e quem na clínica é o contato."),
    Item("contrato_dados", FORNECEDORES, "Contrato com cláusulas de proteção de dados",
         "O fornecedor que trata dados em nome da clínica deve seguir as instruções dela, e o contrato é onde isso fica escrito.",
         "Peça ao jurídico para conferir se os contratos dizem para que os dados podem ser usados, que cuidados de segurança são mantidos, como e quando se avisa de um incidente "
         "e o que acontece com os dados quando o serviço acaba."),
    Item("acesso_remoto_nominal", FORNECEDORES, "Acesso remoto de fornecedor por conta nominal, só quando necessário",
         "Acesso permanente com conta dividida não mostra quem entrou e deixa a porta aberta o tempo todo.",
         "Crie uma conta para cada pessoa do fornecedor, ative só quando houver chamado aberto e registre cada acesso."),
    Item("avaliar_fornecedor", FORNECEDORES, "Perguntas de segurança antes de contratar",
         "É mais barato perguntar antes de assinar do que descobrir depois que os dados ficam em lugar inseguro.",
         "Prepare algumas perguntas fixas: onde os dados ficam, se são criptografados, quem acessa, como avisam de um incidente e como devolvem ou apagam os dados no fim."),

    Item("plano_incidente", INCIDENTES, "Plano de resposta a incidentes numa folha",
         "Na hora do susto ninguém pensa direito. Um roteiro curto diz quem avisar e o que fazer primeiro.",
         "Escreva numa página: quem é o responsável e o encarregado, como contatá-los, o que a TI faz primeiro (isolar, guardar provas, não apagar) e quem decide as comunicações."),
    Item("canal_de_aviso", INCIDENTES, "Um jeito fácil de qualquer pessoa avisar de um problema",
         "Os incidentes que mais pesam são os escondidos por medo de bronca. Quanto mais cedo se avisa, menor o estrago.",
         "Divulgue um e-mail ou ramal para avisos e deixe claro que quem avisa de boa-fé é bem-vindo. Agradeça os avisos, mesmo os que não deram em nada."),
    Item("descarte_seguro", INCIDENTES, "Apagar com segurança ou destruir discos antes do descarte",
         "Formatar rápido não apaga de verdade. Computadores, multifuncionais e celulares doados ou devolvidos podem levar dados de pacientes.",
         "Antes de doar, vender, devolver ou descartar, apague o disco com programa de apagamento seguro ou destrua-o, e guarde um comprovante simples (data, equipamento e método)."),
    Item("inventario", INCIDENTES, "Inventário dos equipamentos e de onde ficam os dados de pacientes",
         "Quando um notebook some ou um sistema é invadido, a primeira pergunta é: o que havia lá? Sem inventário, ninguém sabe responder.",
         "Comece com uma planilha de equipamentos (quem usa, onde fica) e uma lista de sistemas e pastas com dados de pacientes. Atualize quando algo entrar ou sair."),
]

_NOCOES_POR_ID = {n.id: n for n in NOCOES}
_CASOS_POR_ID = {c.id: c for c in CASOS}
_ITENS_POR_ID = {i.id: i for i in ITENS}
_TAMANHOS = [(c.id, len(c.opcoes)) for c in CASOS]  # Cada caso, na ordem, com o número de opções dele

INTRO_NOCOES = (f"{len(NOCOES)} cartões em {len(GRUPOS_NOCOES)} grupos. Cada um tem a explicação em palavras simples, um exemplo numa clínica inventada e o que a TI faz com isso. "
                "Escreva uma palavra na busca para achar os cartões que falam dela.")
INTRO_CASOS = (f"{len(CASOS)} situações inventadas de uma clínica, em {len(NIVEIS)} níveis. Em cada uma você escolhe o que faria entre 3 ou 4 opções e vê na hora o porquê de cada uma "
               "e o que fazer na prática. A nota do caso é 100 se você acertou de primeira e 0 se não, e só a melhor nota de cada caso fica guardada. A ordem das opções muda a cada vez.")
INTRO_LISTA = (f"{len(ITENS)} itens em {len(GRUPOS_LISTA)} grupos para a TI de uma clínica, com as coisas práticas e baratas primeiro. Marque só o que já é verdade hoje: o app não confere "
               "nada no seu ambiente, e a porcentagem é um guia, não uma auditoria. As marcas ficam só neste computador. O botão copia o que falta, em ordem de grupo, para você levar ao responsável.")
INTRO = ("Para quem trabalha (ou quer trabalhar) com TI em clínica, hospital, laboratório ou empresa de saúde, onde se mexe todo dia em dado sensível (prontuário, exame, convênio) "
         "e a entrevista costuma perguntar o que você sabe de LGPD e de sigilo. São três partes: as noções, os casos do dia a dia e uma lista de verificação.")
LIMITES = ("O conteúdo foi escrito de memória, sem consultar a lei na hora, e simplificado: os artigos citados são da Lei 13.709/2018 (LGPD) e podem ter mudado, então confira o texto atual. "
           "As clínicas, as situações e as pessoas são inventadas. Não usa IA nem internet, não conhece as regras da sua empresa e não serve como parecer jurídico nem como preparação para prova. "
           "Só a melhor nota de cada caso e as caixinhas da lista ficam guardadas, neste computador.")
ACERTOU, ERROU = "Era a melhor opção!", "Não era a melhor opção."


# --- Achar as coisas pelo id ---
def _achar(tabela, id_, nome):
    try:
        return tabela[id_]
    except (KeyError, TypeError):  # TypeError: uma lista ou um dicionário não servem de chave
        raise ValueError(f"{nome} desconhecido: {str(id_)[:40]}") from None


def nocao(id_):
    """O cartão pelo id; id que não existe (ou que nem é texto): ValueError."""
    return _achar(_NOCOES_POR_ID, id_, "cartão")


def caso(id_):
    """O caso pelo id; id que não existe (ou que nem é texto): ValueError."""
    return _achar(_CASOS_POR_ID, id_, "caso")


def item(id_):
    """O item da lista de verificação pelo id; id que não existe (ou que nem é texto): ValueError."""
    return _achar(_ITENS_POR_ID, id_, "item")


# --- 1) Noções ---
def nocoes_do_grupo(grupo):
    if grupo not in GRUPOS_NOCOES:
        raise ValueError(f"grupo desconhecido: {str(grupo)[:40]}")
    return [n for n in NOCOES if n.grupo == grupo]


def _norm(texto):
    return remover_acentos(texto).lower()


# O termo, e o texto todo do cartão, já sem acento e em minúsculas
_INDICE = {n.id: (_norm(n.termo), _norm(f"{n.termo} {n.explicacao} {n.exemplo} {n.ti_faz}")) for n in NOCOES}


def buscar_nocoes(texto=""):
    """Os cartões que têm todas as palavras escritas (até 5), sem diferença de acento ou maiúscula; os que têm as palavras no próprio termo vêm antes. Sem texto, todos."""
    # shortcut: acha pedaço de texto, não corrige erro de digitação; trocar por busca aproximada se os cartões passarem de umas 100
    palavras = _norm(texto).split()[:5]
    achados = [n for n in NOCOES if all(p in _INDICE[n.id][1] for p in palavras)]
    return sorted(achados, key=lambda n: not all(p in _INDICE[n.id][0] for p in palavras))


def texto_da_referencia(n):
    """A referência do cartão como aparece na tela, ou "" quando o cartão não tem um artigo certo para citar."""
    return f"Lei 13.709/2018 (LGPD), {n.referencia}. Confira o texto atual." if n.referencia else ""


# --- 2) Casos ---
def casos_do_nivel(nivel):
    if nivel not in NIVEIS:
        raise ValueError(f"nível desconhecido: {str(nivel)[:40]}")
    return [c for c in CASOS if c.nivel == nivel]


def _posicao(valor, tamanho, nome):
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor < tamanho:
        raise ValueError(f"{nome} inexistente: {str(valor)[:20]}")
    return valor


def opcoes(caso_id):
    """As opções do caso, [(texto, porquê)], na ordem do conteúdo: a melhor fica na posição MELHOR."""
    return list(caso(caso_id).opcoes)


def _lugar_da_melhor(caso_id, semente):
    """Em que posição da tela a melhor fica neste caso. É sorteado pela semente, mas de um “saco” em que cada posição aparece quase o mesmo número de vezes
    em todos os casos: assim nenhuma posição domina, seja qual for a semente."""
    sorteio, sacos = random.Random(f"lugares:{semente}"), {}
    for id_, tamanho in _TAMANHOS:
        if not sacos.get(tamanho):
            sacos[tamanho] = list(range(tamanho))
            sorteio.shuffle(sacos[tamanho])
        lugar = sacos[tamanho].pop()
        if id_ == caso_id:
            return lugar


def ordem_das_opcoes(caso_id, semente):
    """A ordem em que as opções aparecem: as posições de opcoes() embaralhadas, com a melhor no lugar sorteado. A mesma semente dá sempre a mesma ordem
    (o celular guarda só a semente). Semente que não é um inteiro de 0 para cima: ValueError."""
    tamanho = len(opcoes(caso_id))
    if isinstance(semente, bool) or not isinstance(semente, int) or semente < 0:
        raise ValueError("a semente é um número inteiro, de 0 para cima")
    ordem = [i for i in range(tamanho) if i != MELHOR]
    random.Random(f"ordem:{semente}:{caso_id}").shuffle(ordem)
    ordem.insert(_lugar_da_melhor(caso_id, semente), MELHOR)
    return ordem


def responder(caso_id, escolha):
    """(acertou, porquê) da opção escolhida. `escolha` é a posição em opcoes() (as telas traduzem o botão pela ordem_das_opcoes)."""
    lista = opcoes(caso_id)
    return _posicao(escolha, len(lista), "opção") == MELHOR, lista[escolha][1]


def nota(caso_id, escolha):
    """100 se a escolha foi a melhor opção, 0 se não: o caso tem uma decisão só."""
    return NOTA_CERTA if responder(caso_id, escolha)[0] else 0


def pratica_em_texto(caso_id):
    """“O que fazer na prática”: os passos numerados."""
    return "\n".join(f"{n}. {passo}" for n, passo in enumerate(caso(caso_id).pratica, 1))


def proximo(caso_id):
    """O caso que vem depois na lista (depois do último, volta ao primeiro)."""
    ids = [c.id for c in CASOS]
    return ids[(ids.index(caso(caso_id).id) + 1) % len(ids)]


# --- A melhor nota de cada caso e as caixinhas da lista: a única coisa que fica no banco (nunca texto digitado) ---
def notas_guardadas():
    """{caso_id: melhor nota} do que está guardado. Valor estragado, fora de 0 a 100 ou de um caso que não existe não conta."""
    notas = {}
    for chave, valor in cand_db.meta_com_prefixo(PREFIXO):
        id_ = chave[len(PREFIXO):]
        if chave.startswith(PREFIXO) and id_ in _CASOS_POR_ID:
            try:
                guardada = int(valor)
            except ValueError:
                continue
            if 0 <= guardada <= 100:
                notas[id_] = guardada
    return notas


def melhor_nota(caso_id):
    """A melhor nota guardada do caso (0 a 100), ou None se ainda não foi feito (ou se o valor guardado estiver estragado)."""
    caso(caso_id)
    return notas_guardadas().get(caso_id)


def registrar(caso_id, escolha):
    """Calcula a nota e só a guarda se for a melhor até agora. Devolve (nota desta vez, melhor nota). Repetir a mesma chamada não muda nada."""
    # shortcut: guarda só a melhor nota, sem o histórico das tentativas; guardar cada uma se a janela passar a mostrar a evolução
    n = nota(caso_id, escolha)
    melhor = max(n, melhor_nota(caso_id) or 0)
    cand_db.meta_salvar(PREFIXO + caso_id, melhor)
    return n, melhor


def progresso():
    """{'total', 'feitos', 'certos'}: quantos casos existem, quantos já têm nota e quantos têm nota 100."""
    notas = notas_guardadas()
    return {"total": len(CASOS), "feitos": len(notas), "certos": sum(n >= NOTA_CERTA for n in notas.values())}


def rotulo_da_nota(guardada):
    """O que a lista mostra ao lado de cada caso."""
    if guardada is None:
        return "ainda não feito"
    return f"{'⭐ ' if guardada >= NOTA_CERTA else ''}melhor nota: {guardada}"


def frase_do_recorde(antes, nota_agora, melhor):
    """O que dizer da nota de agora: `antes` é a melhor nota de antes (None se era a primeira vez) e `melhor` a que ficou guardada (None se não deu para guardar)."""
    if melhor is None:
        return "Não consegui guardar a nota agora."
    if antes is None:
        return "Primeira vez neste caso: a nota ficou guardada."
    if nota_agora > antes:
        return f"🏆 Nova melhor nota! (antes: {antes})"
    return f"Sua melhor nota neste caso: {melhor}."


# --- 3) Lista de verificação ---
def marcados():
    """Os ids dos itens marcados. Valor estranho no banco, ou item que não existe mais, não conta."""
    guardado = {chave[len(PREFIXO_MARCA):]: valor for chave, valor in cand_db.meta_com_prefixo(PREFIXO_MARCA) if chave.startswith(PREFIXO_MARCA)}
    return {i.id for i in ITENS if guardado.get(i.id) == "1"}


def _feitos(ids):
    return marcados() if ids is None else {i for i in ids if i in _ITENS_POR_ID}


def marcar(id_do_item, marcado=True):
    """Guarda a caixinha e devolve a porcentagem nova. Item desconhecido levanta ValueError sem gravar nada."""
    item(id_do_item)
    cand_db.meta_salvar(PREFIXO_MARCA + id_do_item, "1" if marcado else "0")
    return porcentagem()


def porcentagem(ids=None):
    """De 0 a 100: quantos itens estão marcados (os de `ids`, ou os do banco), arredondado."""
    return (200 * len(_feitos(ids)) + len(ITENS)) // (2 * len(ITENS))


def pendentes(ids=None):
    """Os itens que faltam, na ordem da lista (que é a ordem dos grupos)."""
    feitos = _feitos(ids)
    return [i for i in ITENS if i.id not in feitos]


def resumo_da_lista(ids=None):
    """A frase que diz quantos itens faltam e por qual começar."""
    faltam = pendentes(ids)
    if not faltam:
        return "✔ Tudo marcado. Revise a lista de tempos em tempos, porque sistemas, equipamentos e pessoas mudam."
    quantos = "Falta 1 item" if len(faltam) == 1 else f"Faltam {len(faltam)} itens"
    return f"{quantos} de {len(ITENS)}. Comece pelo primeiro da lista que falta: {faltam[0].titulo}."


def plano_de_melhoria(ids=None):
    """O texto do plano de melhoria: o que ainda falta na lista, em ordem de grupo, cada item com o “como começar”. É o que o botão de copiar leva."""
    faltam = pendentes(ids)
    linhas = ["Plano de melhoria da segurança dos dados de pacientes na TI da clínica", resumo_da_lista(ids), ""]
    for grupo in GRUPOS_LISTA:
        do_grupo = [i for i in faltam if i.grupo == grupo]
        if do_grupo:
            linhas.append(grupo)
            for i in do_grupo:
                linhas += [f"- {i.titulo}", f"  Como começar: {i.como_comecar}"]
            linhas.append("")
    linhas.append("Material de estudo, escrito de memória: confirme o plano com o encarregado e o jurídico da sua empresa.")
    return "\n".join(linhas)
