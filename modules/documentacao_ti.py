"""Documentação de TI: escrever um bom guia de operação (runbook), um procedimento operacional padrão (POP) e um post-mortem sem culpados. O app dá 6 situações
inventadas (2 de cada tipo) com os fatos "crus"; você escreve (ou cola) o documento e a conferência, local, sem IA e sem internet, procura no texto as seções
esperadas (pelo título, sem ligar para maiúsculas, acentos e plural), os passos numerados com verbo, os horários HH:MM, as ações com dono e prazo, a linguagem de
culpa, as palavras vagas e a senha, chave ou token colados. É uma régua simples: não entende o sentido nem sabe se o seu procedimento está tecnicamente certo.
Depois mostra o documento-modelo da situação (que tira nota alta na própria conferência) e um modelo em branco para copiar. No banco do app (meta) fica só a
melhor nota de cada situação: o que você escreve nunca é guardado."""
import re
import unicodedata
from collections import namedtuple

from .utils import remover_acentos
import modules.candidaturas as cand_db

PREFIXO = "documentacao_ti:"  # No banco do app (meta) fica só um número por situação: a melhor nota
PREENCHA = "[preencha]"
BOA = 80  # A partir daqui a situação conta como "boa" no resumo
LIMITE_TEXTO = 6000  # shortcut: só as primeiras 6000 letras são conferidas (é o que o celular consegue mandar); subir se alguém colar guias maiores
MIN_PALAVRAS = {"runbook": 80, "pop": 60, "postmortem": 100}
MAX_PALAVRAS = 800
TETO_COM_SEGREDO = 50  # Documento com senha, chave ou token escrito não passa de 50, não importa o resto
VAZIA_ATE = 2  # Seção com até 2 palavras no corpo conta como vazia (só o título)

Secao = namedtuple("Secao", "chave nome precisa apelidos")
Tipo = namedtuple("Tipo", "id nome curto secoes tambem")
Situacao = namedtuple("Situacao", "id titulo tipo pedido fatos modelo")
Item = namedtuple("Item", "chave nome pontos maximo ok mensagem")
Conferido = namedtuple("Conferido", "situacao itens nota conta segredo")


class ErroDocumento(ValueError):
    """Documento que não dá para conferir (nada escrito); a mensagem já vem em português simples."""


# --- Títulos de seção: sem acento, maiúscula nem plural simples ---
def _plano(texto):
    return remover_acentos(texto).lower()


def _raiz(palavra):
    return palavra[:-1] if len(palavra) > 3 and palavra.endswith("s") else palavra


def _chave(texto):
    """O título em palavras sem acento, maiúscula, plural simples nem artigo do começo: 'As Sintomas (como perceber)' -> ('sintoma', 'como', 'perceber')."""
    palavras = [_raiz(p) for p in re.findall(r"[a-z0-9]+", _plano(texto))]
    while palavras and palavras[0] in ("o", "a", "os", "as"):
        palavras.pop(0)
    return tuple(palavras)


def _secao(chave, nome, precisa, apelidos):
    return Secao(chave, nome, precisa, tuple(_chave(a) for a in apelidos.split("|")))


_RUNBOOK = (
    _secao("objetivo", "Objetivo e quando usar", "Uma frase com o que este guia resolve e em qual alerta ou sintoma usá-lo (e quando não usar).",
           "objetivo|quando usar|quando aplicar|finalidade|para que serve|escopo|visao geral"),
    _secao("pre", "Pré-requisitos e acessos", "O que a pessoa precisa ter antes de começar: acessos (qual grupo), ferramentas e onde está a senha (no cofre, nunca no texto).",
           "pre requisitos|prerequisitos|requisitos|acessos|antes de comecar|o que voce precisa|o que precisa ter|permissoes|ferramentas e acessos"),
    _secao("sintomas", "Sintomas (como perceber)", "Como o problema aparece: a mensagem do alerta e o que o usuário relata, com o texto exato.",
           "sintomas|como perceber|como identificar|como reconhecer|sinais|o que voce ve|o que acontece"),
    _secao("diagnostico", "Diagnóstico passo a passo", "As conferências em ordem, do mais simples e provável ao mais raro: cada passo com o comando ou a tela e o que esperar ver.",
           "diagnostico|diagnosticar|investigacao|investigar|o que verificar|verificacoes|checagens|triagem"),
    _secao("correcao", "Correção", "O que fazer para consertar, em passos numerados, com o comando ou a ação exata; avise antes do passo que apaga ou derruba algo.",
           "correcao|corrigir|como corrigir|solucao|resolucao|como resolver|contorno|mitigacao|remediacao"),
    _secao("resolveu", "Como confirmar que resolveu", "Um sinal claro e verificável de que acabou: o valor voltou ao normal, o alerta fechou, o teste passou.",
           "como confirmar|confirmar que|confirmacao|como saber se|como saber que|como validar|validacao|criterio de resolucao|criterio de sucesso|resolvido quando|"
           "verificacao final|teste final|apos a correcao|resolveu|resolvido|confirmar|confirmacao"),
    _secao("escalar", "Se não resolver", "Para quem passar (função, time e canal), depois de quanto tempo, e o que levar junto: o que já foi tentado e os registros.",
           "se nao resolver|nao resolveu|escalar|escalonamento|escalacao|quando escalar|para quem escalar|quem acionar|quando acionar|se nao funcionar|"
           "se o problema persistir|se persistir|contatos"),
    _secao("dono", "Dono e data da última revisão", "Quem cuida deste guia (função ou time, não só um nome) e a data da última revisão: guia sem revisão envelhece.",
           "dono|dona|responsavel pelo documento|responsavel pelo guia|ultima revisao|revisao|revisado em|data da revisao|atualizado em|ultima atualizacao|"
           "mantenedor|proprietario"),
)
_POP = (
    _secao("objetivo", "Objetivo", "Uma frase com o que este procedimento faz e para que serve.", "objetivo|finalidade|proposito|para que serve|escopo"),
    _secao("quem", "Quem pode executar e o que precisa ter", "Quem pode fazer (função, treinamento) e o que precisa ter à mão: acessos, ferramentas, o chamado ou a aprovação.",
           "quem pode executar|quem executa|quem pode fazer|quem faz|executor|executores|responsavel pela execucao|pre requisitos|prerequisitos|requisitos|"
           "o que precisa ter|o que voce precisa|materiais|acessos"),
    _secao("passos", "Passos", "Passos numerados, um verbo no imperativo por passo (Abra, Digite, Crie...), cada um com o resultado esperado.",
           "passos|passo a passo|etapas|como fazer|execucao|instrucoes|roteiro"),
    _secao("conferir", "Como conferir no fim", "O teste simples que mostra que deu certo, e quem confirma.",
           "como conferir|conferir no fim|conferencia|verificacao|como verificar|como validar|validacao|resultado final|checagem final|como saber que deu certo"),
    _secao("desfazer", "Como desfazer", "O que fazer para voltar ao que era antes, se algo deu errado.",
           "como desfazer|para desfazer|desfazendo|reversao|como reverter|rollback|se der errado|plano de reversao|plano de retorno"),
    _secao("historico", "Histórico de versões", "Versão, data e o que mudou em cada revisão do procedimento.",
           "historico de versoes|historico|versoes|controle de versao|controle de versoes|alteracoes|revisoes|registro de alteracoes|changelog"),
)
_POSTMORTEM = (
    _secao("resumo", "Resumo em 2 frases", "O que aconteceu e qual foi o impacto, em 2 frases que alguém sem contexto entenda.",
           "resumo|resumo executivo|sumario executivo|sintese|visao geral"),
    _secao("impacto", "Impacto", "Quem foi afetado, por quanto tempo e quanto (usuários, pedidos, dinheiro), com números.",
           "impacto|impacto no negocio|efeitos|efeito|consequencias|alcance"),
    _secao("tempo", "Linha do tempo", "Os fatos em ordem, cada um com o horário (HH:MM): quando começou, quando foi percebido, o que foi feito e quando acabou.",
           "linha do tempo|linha de tempo|cronologia|timeline|sequencia de eventos|sequencia dos eventos"),
    _secao("causa", "Causa raiz", "Por que aconteceu, de preferência com os 5 porquês, falando do processo e do sistema: nunca de uma pessoa.",
           "causa raiz|causa|5 porques|cinco porques|porques|analise de causa|por que aconteceu|porque aconteceu"),
    _secao("funcionou", "O que funcionou", "O que ajudou a achar e resolver mais rápido e deve ser mantido.",
           "o que funcionou|o que deu certo|o que foi bem|funcionou bem|funcionou|deu certo|pontos positivos|acertos|o que ajudou"),
    _secao("nao_funcionou", "O que não funcionou", "O que atrapalhou ou atrasou: falta de aviso, de acesso, de documentação, de alerta.",
           "o que nao funcionou|o que deu errado|o que foi mal|o que nao deu certo|o que falhou|o que atrapalhou|nao funcionou|deu errado|o que podemos melhorar|"
           "pontos de melhoria"),
    _secao("acoes", "Ações corretivas (dono e prazo)", "O que vai mudar para não se repetir: cada ação com um dono (a função, não o nome) e um prazo (data).",
           "acoes corretivas|acao corretiva|acoes preventivas|acoes de melhoria|plano de acao|proximos passos|itens de acao|action items|o que vamos fazer|"
           "o que vamos mudar|acoes"),
    _secao("licoes", "Lições aprendidas", "O que o time aprendeu e quer lembrar, em frases curtas.",
           "licoes aprendidas|licoes|licao|aprendizados|aprendizado|o que aprendemos|principais licoes"),
)
TIPOS = {t.id: t for t in (
    Tipo("runbook", "Runbook (guia de operação)", "runbook", _RUNBOOK,
         ("Comando ou ação exata: escreva o comando inteiro (entre crases) ou passos que começam com verbo (Reinicie, Abra, Digite).",
          "Um critério de “resolveu” que dá para conferir e, no “Se não resolver”, para quem passar e depois de quanto tempo.")),
    Tipo("pop", "Procedimento operacional padrão (POP)", "POP", _POP,
         ("Título na primeira linha, começando com um verbo (“Criar usuário novo”, “Restaurar arquivo do backup”).",
          "Avisos de risco ANTES do passo que apaga, para ou sobrescreve algo (uma linha “Atenção: ...” ou uma seção “Avisos de risco”).")),
    Tipo("postmortem", "Post-mortem sem culpados", "post-mortem", _POSTMORTEM,
         ("Horários no formato HH:MM na linha do tempo e pelo menos uma ação com dono (a função, não o nome) e prazo (data).",
          "Sem culpados: fale do processo e do sistema (“por que o processo deixou isso acontecer?”), nunca de uma pessoa.")),
)}

ITENS = {  # (chave, nome, pontos) de cada tipo: os pontos de cada tipo somam 100
    "runbook": (("secoes", "Seções", 35), ("concreto", "Comando ou ação concreta", 15), ("resolveu", "Critério de “resolveu”", 15), ("escalar", "Para quem e quando escalar", 10),
                ("dono", "Dono e data da revisão", 5), ("tamanho", "Tamanho", 5), ("vagas", "Palavras vagas", 5), ("segredos", "Segredos no texto", 10)),
    "pop": (("secoes", "Seções", 30), ("titulo", "Título com verbo", 8), ("passos", "Passos numerados", 10), ("verbos", "Verbo no imperativo", 12), ("resultado", "Resultado esperado", 10),
            ("aviso", "Aviso antes do passo perigoso", 10), ("tamanho", "Tamanho", 5), ("vagas", "Palavras vagas", 5), ("segredos", "Segredos no texto", 10)),
    "postmortem": (("secoes", "Seções", 30), ("resumo", "Resumo em 2 frases", 5), ("horarios", "Horários na linha do tempo", 10), ("causa", "Causa raiz", 10),
                   ("acoes", "Ações com dono e prazo", 15), ("culpa", "Sem linguagem de culpa", 10), ("tamanho", "Tamanho", 5), ("vagas", "Palavras vagas", 5),
                   ("segredos", "Segredos no texto", 10)),
}

# Os nomes, as máquinas, os números e as datas das situações são todos inventados. Cada situação: o pedido, os fatos "crus" (fora de ordem, com um ou outro que
# não serve) e o documento-modelo, que a própria conferência aprova.
SITUACOES = (
    Situacao(
        "fila_impressao", "🖨 Runbook: fila de impressão", "runbook",
        "O gestor da Infraestrutura pediu um runbook para o plantão: quando o alerta de fila de impressão parada disparar, qualquer analista de suporte N2 deve "
        "conseguir resolver sozinho, até de madrugada, sem ligar para ninguém.",
        ("O servidor de impressão se chama SRV-IMPRESSAO, roda Windows Server e atende 14 impressoras da empresa.",
         "O monitoramento manda o alerta “Fila de impressão: mais de 20 trabalhos parados há 10 minutos”. Os usuários dizem: “mando imprimir e nada sai” ou “o documento fica "
         "em Imprimindo para sempre”.",
         "Quase sempre o serviço Fila de impressão (nome técnico: Spooler) travou por causa de um trabalho com defeito. Reiniciar o serviço e limpar a fila resolveu 9 das "
         "últimas 11 ocorrências.",
         "Os arquivos temporários da fila ficam na pasta spool\\PRINTERS, dentro da pasta System32 do Windows (extensões SPL e SHD). Só se apagam os arquivos de dentro, com o "
         "serviço parado: a pasta em si nunca se apaga.",
         "No PowerShell aberto como administrador funcionam: Get-Service Spooler, Get-PrintJob -PrinterName seguido do nome da impressora, Stop-Service Spooler -Force e "
         "Start-Service Spooler.",
         "Só os analistas do grupo GRP-SUPORTE-N2 têm acesso de administrador no SRV-IMPRESSAO. A senha de administrador fica no cofre de senhas da empresa.",
         "Para testar: nas propriedades da impressora, “Imprimir página de teste”. Quando a fila esvazia, o alerta fecha sozinho em até 5 minutos.",
         "Se a fila travar de novo em menos de 15 minutos, o problema costuma ser o driver de uma impressora específica. Isso é com o Time de Infraestrutura (N3), que atende "
         "pelo chat do plantão de TI.",
         "Passou de 20 minutos sem resolver, ou o serviço parou sozinho mais de 2 vezes na mesma hora: acionar o N3.",
         "A impressora da Recepção está com a tampa de papel quebrada e já tem chamado aberto.",
         "O documento é do Time de Infraestrutura. A última revisão foi em 12/10/2026."),
        r"""Runbook: fila de impressão travada no SRV-IMPRESSAO

Objetivo e quando usar
Destravar a fila de impressão do servidor SRV-IMPRESSAO. Use este guia quando o alerta “Fila de impressão: mais de 20 trabalhos parados há 10 minutos” disparar ou quando vários usuários disserem que nada sai nas impressoras. Não use para uma impressora só sem papel ou sem toner.

Pré-requisitos e acessos
- Fazer parte do grupo GRP-SUPORTE-N2, que tem acesso de administrador no SRV-IMPRESSAO.
- PowerShell aberto como administrador.
- A senha de administrador está no cofre de senhas da empresa. Nunca escreva a senha neste guia.

Sintomas (como perceber)
- Alerta do monitoramento: “Fila de impressão: mais de 20 trabalhos parados há 10 minutos”.
- Usuários dizem “mando imprimir e nada sai” ou “o documento fica em Imprimindo para sempre”.

Diagnóstico passo a passo
1. Conecte no SRV-IMPRESSAO e abra o PowerShell como administrador.
2. Veja se o serviço está rodando: Get-Service Spooler. O esperado é Status Running; se estiver Stopped, vá direto para a Correção.
3. Veja os trabalhos parados: Get-PrintJob -PrinterName "nome da impressora". Se uma só impressora concentra os trabalhos, anote o nome dela para o chamado.

Correção
Atenção: este passo apaga os trabalhos que estão na fila. Avise o setor para imprimir de novo depois.
1. Pare o serviço: Stop-Service Spooler -Force.
2. Apague só os arquivos de dentro da pasta spool\PRINTERS, que fica dentro de System32. Não apague a pasta.
3. Inicie o serviço: Start-Service Spooler.
4. Imprima uma página de teste na impressora do setor afetado (Propriedades, Imprimir página de teste).

Como confirmar que resolveu
O problema está resolvido quando Get-PrintJob não mostra trabalhos parados, a página de teste sai na impressora e o alerta fecha sozinho em até 5 minutos.

Se não resolver
Passou de 20 minutos sem resolver, ou o serviço parou sozinho mais de 2 vezes na mesma hora: acione o Time de Infraestrutura (N3) pelo chat do plantão de TI. Leve o que já foi tentado, o nome da impressora com mais trabalhos e os registros do sistema do horário da queda. Se a fila travar de novo em menos de 15 minutos, suspeite do driver de uma impressora específica e diga isso ao N3.

Dono e data da última revisão
Dono: Time de Infraestrutura.
Última revisão: 12/10/2026.
"""),
    Situacao(
        "disco_cheio", "💽 Runbook: disco acima de 90%", "runbook",
        "O gestor da Infraestrutura pediu um runbook para o alerta “Disco D: do servidor de arquivos acima de 90%”, para o plantão agir antes de o disco encher e os usuários "
        "não conseguirem mais salvar arquivos.",
        ("O servidor de arquivos é o SRV-ARQUIVOS, com Windows Server. O volume D: tem 2 TB e guarda a pasta Setores, com as pastas de cada setor.",
         "O monitoramento alerta com o volume D: acima de 90% de uso (aviso) e acima de 95% (crítico). Acima de 98% os usuários passam a ver “Não há espaço suficiente no "
         "disco” ao salvar.",
         "O crescimento normal é de uns 0,5% ao mês. Se o uso sobe mais de 2% em um dia, algo anormal está acontecendo (cópia grande, pasta duplicada, log crescendo).",
         "Causas já vistas: pasta de vídeos de um setor, cópias de segurança feitas à mão dentro do servidor e o espaço das Versões anteriores (cópias de sombra) cheio.",
         "No PowerShell como administrador funcionam: Get-Volume -DriveLetter D (mostra o espaço livre e o total), Get-ChildItem com Sort-Object Length para listar os "
         "maiores arquivos (pode levar vários minutos) e vssadmin list shadowstorage para ver o espaço das Versões anteriores.",
         "Regra da empresa: o plantão nunca apaga arquivo de usuário. Quem decide o que apagar ou arquivar é o dono da pasta, que é o gestor do setor.",
         "Existe o volume E: (arquivo morto, 4 TB), onde se copia pasta antiga com o robocopy. A origem só se apaga depois de conferir a cópia e com o OK do dono da pasta.",
         "Aumentar o disco é com o Time de Infraestrutura (N3) e leva de 1 a 2 horas, porque depende da virtualização.",
         "Meta: voltar para menos de 80% de uso. O alerta fecha sozinho em até 15 minutos depois disso.",
         "Se o disco passar de 95% e não houver como liberar espaço em 1 hora, ou se crescer mais de 2% em uma hora: acionar o N3 pelo chat do plantão e avisar o gestor de TI. "
         "Acima de 98%: ligar para o N3 na hora.",
         "O monitor do servidor de testes também está com uma luz amarela, mas isso é outro assunto.",
         "O documento é do Time de Infraestrutura. A última revisão foi em 03/11/2026."),
        r"""Runbook: disco D: do SRV-ARQUIVOS acima de 90%

Objetivo e quando usar
Liberar espaço no disco D: do servidor SRV-ARQUIVOS antes que ele encha e os usuários não consigam salvar arquivos. Use este guia quando o alerta “Disco D: acima de 90%” disparar. A meta é voltar para menos de 80% de uso.

Pré-requisitos e acessos
- Acesso de administrador no SRV-ARQUIVOS (grupo GRP-SUPORTE-N2) e PowerShell aberto como administrador.
- Regra da empresa: o plantão nunca apaga arquivo de usuário. Quem decide o que apagar ou arquivar é o dono da pasta, que é o gestor do setor.

Sintomas (como perceber)
- Alerta do monitoramento: disco D: acima de 90% (aviso) ou acima de 95% (crítico).
- Acima de 98% os usuários veem “Não há espaço suficiente no disco” ao salvar arquivos.

Diagnóstico passo a passo
1. Veja o espaço livre: Get-Volume -DriveLetter D. Compare com o dia anterior: o crescimento normal é de uns 0,5% ao mês, e mais de 2% em um dia é anormal.
2. Liste os 20 maiores arquivos: Get-ChildItem D:\Setores -Recurse -File | Sort-Object Length -Descending | Select-Object -First 20 FullName, Length. Pode levar vários minutos.
3. Veja o espaço das Versões anteriores: vssadmin list shadowstorage. Se o espaço usado estiver perto do máximo, anote para o N3.
4. Anote as pastas que mais cresceram e o setor dono de cada uma.

Correção
Atenção: não apague arquivo de usuário. Quem decide é o dono da pasta.
1. Ligue ou escreva para o gestor do setor dono da pasta e mostre os maiores arquivos. Peça o OK por escrito, no chamado, para arquivar ou apagar.
2. Com o OK, copie a pasta antiga para o volume E: (arquivo morto): robocopy D:\Setores\pasta E:\Arquivo\pasta /E /COPY:DAT
3. Confira se a cópia tem o mesmo número de arquivos e o mesmo tamanho da origem.
4. Só depois da conferência, apague a origem, com o OK do dono da pasta.
5. Se nada puder ser arquivado hoje, peça ao N3 para aumentar o disco. Isso leva de 1 a 2 horas.

Como confirmar que resolveu
O problema está resolvido quando Get-Volume mostra o uso abaixo de 80% e o alerta fecha sozinho em até 15 minutos. Registre no chamado o uso antes e depois.

Se não resolver
Acione o Time de Infraestrutura (N3) pelo chat do plantão de TI se o disco passar de 95% e não houver como liberar espaço em 1 hora, ou se o uso crescer mais de 2% em uma hora. Avise também o gestor de TI. Acima de 98%, ligue para o N3 na hora. Leve a lista das pastas que mais cresceram e o que já foi feito.

Dono e data da última revisão
Dono: Time de Infraestrutura.
Última revisão: 03/11/2026.
"""),
    Situacao(
        "usuario_novo", "👤 POP: criar usuário novo", "pop",
        "O Time de Suporte pediu um POP para criar a conta de rede, o e-mail e o acesso à pasta do setor de quem entra na empresa, para que qualquer analista faça sempre do "
        "mesmo jeito quando o RH mandar o formulário de admissão.",
        ("O RH manda o formulário de admissão pelo sistema de chamados, com nome completo, cargo, setor, gestor e data de início. Sem a aprovação do gestor dentro do "
         "chamado, não se cria nada.",
         "As contas de rede ficam no Active Directory (console “Usuários e Computadores do Active Directory”). Cada setor tem a sua unidade organizacional (OU).",
         "O nome de usuário segue o padrão nome.sobrenome, em minúsculas e sem acento. Se já existir, usa-se nome.inicial.sobrenome.",
         "A senha inicial é temporária e vem do cofre de senhas. A conta deve exigir a troca no primeiro acesso. A senha nunca vai por e-mail nem por chat: passa-se por "
         "telefone ou pessoalmente para o gestor.",
         "As permissões não são dadas pessoa a pessoa, e sim por grupos: cada setor tem um grupo de pasta (GRP-<SETOR>-PASTA) e um grupo de e-mail do setor "
         "(GRP-<SETOR>-EMAIL).",
         "A caixa de e-mail é criada no painel de administração de e-mail, a partir da conta de rede, e leva uns 15 minutos para ficar ativa.",
         "Quem pode fazer: analistas de suporte N1 (com treinamento) e N2, com a permissão de operador de contas no Active Directory.",
         "Erros comuns: criar a conta na OU errada, copiar as permissões de outro funcionário (a pessoa nova leva acessos que não deveria ter) e escrever o nome de "
         "usuário com acento.",
         "Para conferir: entrar com a conta nova num computador de teste, abrir a pasta do setor e mandar um e-mail de teste ao gestor.",
         "Se a conta foi criada por engano: desativar (não excluir) e mover para a OU Desativados. A exclusão definitiva só depois de 90 dias e com a aprovação do gestor de TI.",
         "O café do 2º andar acabou de novo.",
         "Versão 1.0 de 05/10/2026 (Time de Suporte). A versão 1.1, de 02/11/2026, acrescentou o grupo de e-mail do setor."),
        r"""Criar usuário novo: conta de rede, e-mail e pasta do setor

Objetivo
Criar a conta de rede, a caixa de e-mail e o acesso à pasta do setor de uma pessoa que entra na empresa, sempre do mesmo jeito e só com a aprovação do gestor.

Quem pode executar e o que precisa ter
- Analista de suporte N1 (com treinamento) ou N2, com a permissão de operador de contas no Active Directory.
- O chamado do RH com nome completo, cargo, setor, gestor e data de início, e a aprovação do gestor dentro do chamado.
- Acesso ao cofre de senhas da empresa e ao painel de administração de e-mail.

Avisos de risco
- Não crie nada sem a aprovação do gestor no chamado.
- Não copie as permissões de outro funcionário: ele pode ter acessos que a pessoa nova não deve ter. Use só os grupos do setor.
- Nunca mande a senha temporária por e-mail ou chat. Passe por telefone ou pessoalmente ao gestor.

Passos
1. Confira no chamado a aprovação do gestor e os dados do formulário. Resultado esperado: nome completo, cargo, setor, gestor e data de início preenchidos.
2. Abra o console “Usuários e Computadores do Active Directory” e entre na OU do setor. Resultado esperado: você vê os usuários atuais do setor.
3. Crie o usuário no padrão nome.sobrenome, em minúsculas e sem acento (se já existir, use nome.inicial.sobrenome). Resultado esperado: a conta aparece na OU do setor, ativa.
4. Gere a senha temporária no cofre de senhas e marque “O usuário deve alterar a senha no próximo logon”. Resultado esperado: a conta mostra a exigência de troca de senha.
5. Libere a pasta e o e-mail do setor, adicionando o usuário aos grupos GRP-<SETOR>-PASTA e GRP-<SETOR>-EMAIL. Resultado esperado: os dois grupos aparecem na aba “Membro de” da conta.
6. No painel de administração de e-mail, crie a caixa de e-mail a partir da conta de rede e aguarde uns 15 minutos. Resultado esperado: a caixa aparece como ativa.
7. Passe o usuário e a senha temporária ao gestor, por telefone ou pessoalmente, e registre no chamado. Resultado esperado: o gestor confirmou que recebeu.

Como conferir no fim
Entre com a conta nova num computador de teste: o Windows deve pedir a troca da senha. Depois abra a pasta do setor e envie um e-mail de teste ao gestor. Se os dois funcionaram, feche o chamado com o nome de usuário criado (nunca com a senha).

Como desfazer
Se a conta foi criada por engano, desative a conta (não exclua) e mova para a OU Desativados, registrando o motivo no chamado. A exclusão definitiva só depois de 90 dias e com a aprovação do gestor de TI.

Histórico de versões
1.0 - 05/10/2026 - criação do documento (Time de Suporte).
1.1 - 02/11/2026 - inclusão do grupo de e-mail do setor.
"""),
    Situacao(
        "restaurar_backup", "🗄 POP: restaurar do backup", "pop",
        "O Time de Suporte pediu um POP para restaurar um arquivo ou pasta apagado por engano, sempre pelo mesmo caminho e sem sobrescrever o que o usuário tem hoje.",
        ("O pedido chega pelo sistema de chamados e traz o caminho da pasta, o nome do arquivo, a data em que ele existia e quem pediu.",
         "A primeira tentativa é sempre as Versões anteriores do Windows (botão direito na pasta, Propriedades, aba Versões anteriores): elas guardam os últimos 14 dias "
         "no SRV-ARQUIVOS e restauram em segundos.",
         "Se o arquivo é mais antigo, usa-se o backup noturno, pelo console do programa de backup (que grava no NAS-BACKUP). Ele guarda 90 dias de cópias diárias.",
         "Restaurar por cima do arquivo atual apaga as alterações mais novas. Por isso a restauração é feita primeiro numa pasta temporária (a pasta Restaurados, no "
         "SRV-ARQUIVOS), nunca no mesmo lugar.",
         "Se a pasta não é do solicitante, só o dono da pasta (o gestor do setor) pode autorizar a restauração, dentro do chamado.",
         "Quem pode fazer: analistas N2, com acesso de operador de backup.",
         "Um arquivo pequeno leva uns 10 minutos para restaurar; uma pasta com mais de 20 GB pode levar até 2 horas.",
         "No fim, o usuário confirma que o arquivo abre e está certo. O chamado só fecha com esse OK.",
         "Para desfazer: se o arquivo atual foi renomeado antes (com a data no nome), basta apagar a cópia restaurada e devolver o nome original.",
         "A impressora do 3º andar está sem toner.",
         "Versão 1.0 de 19/10/2026 (Time de Suporte)."),
        r"""Restaurar um arquivo ou pasta do backup

Objetivo
Recuperar um arquivo ou pasta apagado ou estragado por engano, sem perder as alterações mais novas que o usuário tenha feito.

Quem pode executar e o que precisa ter
- Analista de suporte N2 com acesso de operador de backup.
- O chamado com o caminho da pasta, o nome do arquivo, a data em que ele existia e quem pediu. Se a pasta não é do solicitante, a autorização do dono da pasta (o gestor do setor) dentro do chamado.
- Acesso ao SRV-ARQUIVOS e ao console do programa de backup.

Avisos de risco
- Restaurar por cima do arquivo atual apaga as alterações mais novas. Restaure sempre numa pasta temporária, nunca no mesmo lugar.
- Não restaure arquivo de outro setor sem a autorização do dono da pasta.

Passos
1. Confira no chamado o caminho, o nome do arquivo e a data. Resultado esperado: você sabe qual arquivo e de qual dia restaurar.
2. Tente primeiro as Versões anteriores: clique com o botão direito na pasta, escolha Propriedades e abra a aba Versões anteriores. Resultado esperado: uma lista de datas dos últimos 14 dias; se a data certa estiver nela, restaure dali e siga para o passo 5.
3. Abra o console do programa de backup e procure a pasta pela data anterior ao problema. Resultado esperado: o arquivo aparece na lista daquele dia.
4. Restaure para a pasta temporária Restaurados, no SRV-ARQUIVOS, e não para o lugar original. Resultado esperado: o arquivo aparece na pasta Restaurados (uns 10 minutos para um arquivo pequeno).
5. Abra o arquivo restaurado e confira se está certo. Resultado esperado: o conteúdo é o da data pedida.
6. Renomeie o arquivo atual, se existir um com o mesmo nome no lugar original, acrescentando a data ao nome. Resultado esperado: os dois arquivos ficam guardados, sem sobrescrever nada.
7. Copie o arquivo restaurado para o lugar original e avise o usuário. Resultado esperado: o usuário vê o arquivo na pasta de sempre.

Como conferir no fim
Peça ao usuário que abra o arquivo e confirme que está certo. Só feche o chamado com esse OK, anotando a data da cópia usada e o caminho onde o arquivo foi colocado.

Como desfazer
Se o arquivo errado foi colocado no lugar, apague a cópia restaurada e volte o nome original do arquivo que você renomeou no passo 6. Registre o que aconteceu no chamado.

Histórico de versões
1.0 - 19/10/2026 - criação do documento (Time de Suporte).
"""),
    Situacao(
        "sistema_fora", "🔥 Post-mortem: sistema fora do ar", "postmortem",
        "A Infraestrutura e o Desenvolvimento vão se reunir amanhã sobre o incidente do SisPedidos (o sistema de pedidos). Você foi escolhido para escrever o post-mortem, "
        "sem culpados, e mandar antes da reunião.",
        ("Terça-feira, 03/11/2026. A atualização do SisPedidos (a versão nova, com a tela de descontos) foi publicada às 14:05, em horário comercial, por uma pessoa só: o "
         "Rogério, do Desenvolvimento.",
         "Às 14:05 o sistema passou a mostrar “Erro 500” para todo mundo. O monitoramento só alertou às 14:09: ele espera 3 verificações seguidas com falha, uma por minuto.",
         "A Vanessa, da Infraestrutura, estava de plantão, reconheceu o alerta às 14:11 e começou olhando o banco de dados, porque o erro parecia de banco. Ficou nisso "
         "até 14:27.",
         "Às 14:27 o Rogério avisou que tinha publicado uma atualização às 14:05. Às 14:34 acharam a causa nos registros do servidor: faltava a configuração PRECO_MAXIMO no "
         "servidor de produção. No servidor de testes ela existia.",
         "As configurações de produção ficam num arquivo editado à mão no servidor, fora do repositório do código. Ninguém compara esse arquivo com o de testes antes de "
         "publicar. O checklist de publicação tem 6 itens e nenhum fala de configuração.",
         "A publicação não tem plano de volta escrito nem teste automático depois de subir (o sistema não confere se subiu certo).",
         "A coordenação do Desenvolvimento decidiu voltar para a versão anterior às 14:38. O sistema voltou a responder às 14:52, ou seja, 47 minutos fora do ar.",
         "120 usuários do Comercial e da Expedição ficaram sem lançar pedidos. 38 pedidos foram anotados em papel e digitados depois, sem perda de dados. Nenhum cliente "
         "reclamou formalmente; o Comercial avisou os clientes por telefone.",
         "O que ajudou: o alerta funcionou, a Vanessa respondeu em 2 minutos e voltar para a versão anterior é simples (levou 14 minutos).",
         "O que atrapalhou: a publicação foi em horário de pico, ninguém avisou o plantão antes e o alerta demorou 4 minutos.",
         "O Rogério diz que “foi culpa dele porque esqueceu de conferir”. A gerência de TI não quer culpados: quer saber o que mudar.",
         "Ideias da reunião: guardar as configurações de produção junto do código, com revisão; publicar só fora do horário de pico e avisando o plantão; o sistema "
         "conferir a própria saúde depois de subir e voltar sozinho se falhar; baixar o alerta de 4 para 1 minuto; incluir a comparação das configurações no checklist."),
        r"""Post-mortem: SisPedidos fora do ar por 47 minutos após a atualização de 03/11/2026

Resumo
Em 03/11/2026, uma atualização do SisPedidos publicada às 14:05 deixou o sistema fora do ar por 47 minutos, porque faltava uma configuração no servidor de produção. O sistema voltou às 14:52, depois de a versão anterior ser restaurada, sem perda de dados.

Impacto
- 120 usuários do Comercial e da Expedição ficaram sem lançar pedidos por 47 minutos (das 14:05 às 14:52).
- 38 pedidos foram anotados em papel e digitados depois; nenhum dado foi perdido.
- Nenhum cliente fez reclamação formal; o Comercial avisou os clientes por telefone.

Linha do tempo
14:05 - A nova versão é publicada e o sistema passa a mostrar “Erro 500” para todos.
14:09 - O monitoramento alerta (ele espera 3 verificações com falha seguidas).
14:11 - O plantão reconhece o alerta e começa pelo banco de dados, porque o erro parecia de banco.
14:27 - O Desenvolvimento informa que houve uma atualização às 14:05; o plantão deixa o banco de lado.
14:34 - Os registros do servidor mostram a causa: falta a configuração PRECO_MAXIMO em produção (ela existe em testes).
14:38 - A coordenação do Desenvolvimento decide voltar para a versão anterior.
14:52 - A versão anterior está no ar e o sistema volta a responder.

Causa raiz (5 porquês)
1. Por que o sistema caiu? A nova versão não subiu: faltava a configuração PRECO_MAXIMO no servidor de produção.
2. Por que ela faltava? As configurações de produção ficam num arquivo editado à mão no servidor, fora do repositório do código, e a mudança não foi feita nele.
3. Por que ninguém notou antes? Não há comparação entre as configurações de testes e de produção, e o checklist de publicação (6 itens) não fala de configuração.
4. Por que a falha durou 47 minutos? A publicação não tem teste automático nem plano de volta escrito, o plantão não sabia da atualização e o alerta leva 4 minutos para disparar.
5. Por que o processo é assim? Ele foi montado quando o sistema era pequeno e não foi revisado desde então; ninguém é dono do processo de publicação.

O que funcionou
- O alerta disparou e o plantão respondeu em 2 minutos.
- A volta para a versão anterior é simples e levou 14 minutos (das 14:38 às 14:52).
- O Comercial avisou os clientes por telefone e manteve os pedidos em papel.

O que não funcionou
- A publicação foi feita em horário de pico, sem aviso ao plantão.
- Por 16 minutos o plantão investigou o banco de dados sem saber que havia uma atualização.
- O alerta demorou 4 minutos para disparar.

Ações corretivas
1. Colocar as configurações de produção no repositório do código, com revisão obrigatória. Dono: Líder do Desenvolvimento. Prazo: 20/11/2026.
2. Incluir no checklist de publicação a comparação das configurações entre testes e produção. Dono: Coordenação do Desenvolvimento. Prazo: 13/11/2026.
3. Publicar só fora do horário de pico e avisar o plantão antes. Dono: Gerência de TI. Prazo: 10/11/2026.
4. Fazer o sistema conferir a própria saúde depois de subir e voltar sozinho à versão anterior se falhar. Dono: Time de Infraestrutura. Prazo: 18/12/2026.
5. Reduzir o tempo do alerta de 4 para 1 minuto. Dono: Time de Monitoramento. Prazo: 13/11/2026.

Lições
- Publicar em produção exige um plano de volta escrito e um teste depois de subir.
- Configuração faz parte do código: se não está no repositório, ninguém consegue revisar.
- O plantão precisa saber antes quando vai haver uma mudança.
"""),
    Situacao(
        "backup_falhou", "🌙 Post-mortem: backup falhou", "postmortem",
        "O gestor de TI quer um post-mortem sem culpados sobre o backup do SRV-ARQUIVOS, que falhou 3 noites seguidas sem ninguém perceber, para mostrar à diretoria o que "
        "vai mudar daqui para frente.",
        ("O backup noturno do SRV-ARQUIVOS (o job SRV-ARQUIVOS-NOITE) roda todo dia às 22:00 e grava no NAS-BACKUP. Falhou na segunda (09/11/2026), na terça e na quarta-feira.",
         "Motivo das falhas: o NAS-BACKUP encheu. Na quinta-feira anterior, 05/11, o disco do NAS foi trocado por um maior, mas a retenção ficou no padrão do programa, "
         "180 dias, em vez dos 90 dias de antes. Quem trocou o disco foi o Fábio, que seguiu o procedimento de troca, e esse procedimento não tem item para conferir a retenção.",
         "Os alertas de falha iam por e-mail para a caixa de uma pessoa que saiu da empresa em setembro. Ninguém mais recebia.",
         "Não existe alerta para a idade do último backup bom. A conferência manual do backup é feita toda sexta-feira pela Larissa, que estava de férias de 09/11 a 20/11. "
         "Mais ninguém faz essa conferência.",
         "Quinta-feira, 12/11, às 08:40, o Comercial pediu para restaurar uma planilha apagada na terça. Às 08:55 o analista N2 abriu o console do backup e viu que o "
         "último backup bom era de domingo, 08/11, às 23:40.",
         "Às 09:10 o gestor de TI foi avisado. A planilha foi recuperada às 09:20 pelas Versões anteriores do Windows, sem usar o backup.",
         "Às 09:30 começou a limpeza do NAS-BACKUP: cópias mensais com mais de 2 anos foram apagadas, com a aprovação do gestor de TI. Às 10:20 o NAS chegou a 35% de "
         "espaço livre.",
         "Às 10:30 um backup manual foi iniciado e terminou com sucesso às 13:05. Desde então os backups noturnos voltaram a funcionar.",
         "Impacto: as pastas de 40 pessoas ficaram sem backup novo por quase 4 dias, do domingo às 23:40 até quinta às 13:05. Nenhum dado foi perdido. A diretoria foi avisada "
         "no mesmo dia.",
         "O que ajudou: as Versões anteriores recuperaram a planilha e o NAS tinha cópias antigas que podiam ser apagadas.",
         "O que atrapalhou: ninguém lia os e-mails de falha, o procedimento de troca de disco não conferia a retenção e o backup só é conferido uma vez por semana, por "
         "uma pessoa.",
         "Ideias: mandar o alerta para o chat do plantão e para 2 pessoas; criar o alerta “nenhum backup bom nas últimas 26 horas”; incluir a retenção no procedimento de "
         "troca de disco; fazer um teste de restauração por mês; treinar uma segunda pessoa para a conferência semanal."),
        r"""Post-mortem: backup do SRV-ARQUIVOS falhou por 3 noites sem alerta

Resumo
O backup noturno do SRV-ARQUIVOS falhou nas noites de 09/11, 10/11 e 11/11/2026 porque o NAS-BACKUP encheu, e ninguém percebeu até 12/11, quando um pedido de restauração mostrou que o último backup bom era de domingo. Nenhum dado foi perdido e o backup voltou a funcionar às 13:05 do dia 12/11.

Impacto
- As pastas de 40 pessoas ficaram sem backup novo por quase 4 dias: do último backup bom (08/11, 23:40) até 12/11 às 13:05.
- Nenhum dado foi perdido e nenhum cliente foi afetado.
- A diretoria foi avisada no mesmo dia.

Linha do tempo
05/11 - O disco do NAS-BACKUP é trocado por um maior, com a retenção no padrão do programa (180 dias; antes eram 90).
08/11 23:40 - Último backup bom.
09/11 22:00 - Primeira falha por falta de espaço; o alerta vai para uma caixa de e-mail sem leitor.
10/11 22:00 - Segunda falha, sem ninguém ler o alerta.
11/11 22:00 - Terceira falha, sem ninguém ler o alerta.
12/11 08:40 - O Comercial pede a restauração de uma planilha apagada na terça.
12/11 08:55 - O analista N2 abre o console do backup e vê que o último backup bom é de domingo.
12/11 09:10 - O gestor de TI é avisado.
12/11 09:20 - A planilha é recuperada pelas Versões anteriores do Windows.
12/11 09:30 - Começa a limpeza do NAS-BACKUP: as cópias mensais com mais de 2 anos são apagadas, com a aprovação do gestor de TI.
12/11 10:20 - O NAS-BACKUP chega a 35% de espaço livre.
12/11 10:30 - Um backup manual é iniciado.
12/11 13:05 - O backup manual termina com sucesso.

Causa raiz (5 porquês)
1. Por que faltou backup por 3 noites? O NAS-BACKUP encheu e o job SRV-ARQUIVOS-NOITE falhou por falta de espaço.
2. Por que o NAS encheu, se o disco era maior? A retenção ficou no padrão do programa (180 dias) em vez dos 90 dias de antes, e o procedimento de troca de disco não tem item para conferir a retenção.
3. Por que ninguém percebeu as falhas? Os alertas iam por e-mail para a caixa de uma pessoa que saiu da empresa em setembro, sem leitor.
4. Por que nenhum outro controle pegou? Não existe alerta para a idade do último backup bom, e a conferência manual de sexta-feira depende de uma só pessoa, que estava de férias.
5. Por que o processo depende disso? A rotina de backup foi montada com alerta por e-mail e conferência manual e nunca foi revisada; ninguém tem a tarefa de revisar os destinatários dos alertas quando alguém sai da empresa.

O que funcionou
- As Versões anteriores do Windows recuperaram a planilha sem precisar do backup.
- O NAS tinha cópias antigas que puderam ser apagadas para liberar espaço, com a aprovação do gestor.
- A diretoria foi avisada no mesmo dia.

O que não funcionou
- O alerta de falha ia para uma caixa sem leitor.
- O procedimento de troca de disco não conferia a retenção.
- Não havia alerta de “nenhum backup bom nas últimas horas”, e a conferência semanal dependia de uma pessoa só.

Ações corretivas
1. Mandar os alertas de backup para o chat do plantão e para 2 funções, e revisar os destinatários sempre que alguém sair da empresa. Dono: Time de Infraestrutura. Prazo: 20/11/2026.
2. Criar o alerta “nenhum backup bom nas últimas 26 horas”. Dono: Time de Monitoramento. Prazo: 27/11/2026.
3. Incluir no procedimento de troca de disco o item “conferir a retenção”. Dono: Coordenação de Infraestrutura. Prazo: 20/11/2026.
4. Fazer um teste de restauração por mês e registrar o resultado. Dono: Time de Suporte N2. Prazo: primeiro teste até 30/11/2026.
5. Treinar uma segunda pessoa para a conferência semanal. Dono: Gerência de TI. Prazo: 30/11/2026.

Lições
- Alerta que ninguém lê é o mesmo que alerta que não existe.
- Backup só está bom quando alguém já conseguiu restaurar com ele.
- Quando uma pessoa sai ou troca de função, os alertas dela precisam de um novo destino.
"""),
)
_POR_ID = {s.id: s for s in SITUACOES}

AVISO = ("As situações, os nomes, as máquinas e os números são inventados. A conferência é uma régua simples: procura títulos, números, horários e palavras no texto, "
         "não entende o sentido, não sabe se o seu procedimento está tecnicamente certo e pode errar para mais ou para menos (por exemplo, só reconhece algumas formas de "
         "culpa e de segredo). As seções e os pesos seguem uma forma comum de organizar; se a sua empresa tem outro modelo, siga o dela.")
GUIA = (
    ("Runbook (guia de operação)", "Responde “o que eu faço quando este alerta ou este serviço der problema?”. Serve para quem está de plantão e precisa agir rápido, às "
                                   "vezes de madrugada: o que perceber, como diagnosticar, como corrigir, como confirmar que resolveu e para quem passar se não resolver. "
                                   "Costuma ser um por alerta ou por serviço e precisa de revisão de tempos em tempos."),
    ("Procedimento operacional padrão (POP)", "Responde “como se faz esta tarefa, sempre do mesmo jeito?”. Serve para tarefas repetidas e planejadas (criar usuário, restaurar "
                                         "um arquivo, trocar um toner): quem pode fazer, os passos numerados com o resultado de cada um, os avisos de risco, como conferir "
                                         "no fim e como desfazer."),
    ("Post-mortem sem culpados", "Responde “o que aconteceu, por que aconteceu e o que vamos mudar?”. Escreve-se depois de um incidente (uma queda, uma falha de backup) "
                                 "para aprender com ele: resumo, impacto, linha do tempo, causa raiz, o que funcionou e o que não, ações com dono e prazo, lições. “Sem "
                                 "culpados” quer dizer que o foco é o processo e o sistema: a pergunta é “por que o processo deixou isso acontecer?”, e não “quem errou?”."),
    ("Como escolher", "Vai se repetir muitas vezes e é planejado: POP. Vai acontecer de surpresa e alguém precisa agir rápido: runbook. Já aconteceu e você quer que não "
                      "se repita: post-mortem. Um post-mortem costuma gerar runbooks e POPs novos ou mais corretos. As seções de cada tipo seguem uma forma comum de organizar: "
                      "a sua empresa pode ter outro modelo."),
    ("Escreva para quem vai ler com pressa", "Frases curtas, um verbo por passo, comandos em destaque, nomes exatos (de servidor, de tela, de grupo) e um jeito de saber "
                                             "que deu certo. Nunca escreva senha, chave ou token no documento: ele circula por e-mail, chat e wiki. Diga onde o segredo fica "
                                             "(o cofre de senhas da empresa)."),
)
_COM_CAMPO = "[preencha]"
EM_BRANCO = {
    "runbook": f"""Runbook: {_COM_CAMPO} (nome do alerta ou do serviço)

Objetivo e quando usar
{_COM_CAMPO} (o que este guia resolve e em qual alerta ou sintoma usá-lo; quando não usar)

Pré-requisitos e acessos
{_COM_CAMPO} (grupo de acesso e ferramentas; a senha fica no cofre de senhas, nunca aqui)

Sintomas (como perceber)
{_COM_CAMPO} (a mensagem do alerta e o que o usuário relata, com o texto exato)

Diagnóstico passo a passo
1. {_COM_CAMPO} (o comando ou a tela, e o que você deve ver)
2. {_COM_CAMPO}
3. {_COM_CAMPO}

Correção
1. {_COM_CAMPO} (o comando ou a ação exata; avise antes do passo que apaga ou derruba algo)
2. {_COM_CAMPO}
3. {_COM_CAMPO}

Como confirmar que resolveu
{_COM_CAMPO} (o sinal claro de que acabou: um valor, uma mensagem, um teste)

Se não resolver
{_COM_CAMPO} (para quem passar: função, time e canal; e depois de quanto tempo)

Dono e data da última revisão
Dono: {_COM_CAMPO} (função ou time)
Última revisão: {_COM_CAMPO} (dd/mm/aaaa)""",
    "pop": f"""{_COM_CAMPO} (título começando com um verbo: Criar..., Restaurar..., Trocar...)

Objetivo
{_COM_CAMPO} (o que este procedimento faz e para que serve)

Quem pode executar e o que precisa ter
{_COM_CAMPO} (quem pode fazer; acessos, ferramentas e aprovações)

Avisos de risco
{_COM_CAMPO} (o que pode dar errado e qual passo é perigoso)

Passos
1. {_COM_CAMPO} (um verbo no imperativo: Abra, Digite, Crie...) Resultado esperado: {_COM_CAMPO}
2. {_COM_CAMPO} Resultado esperado: {_COM_CAMPO}
3. {_COM_CAMPO} Resultado esperado: {_COM_CAMPO}

Como conferir no fim
{_COM_CAMPO} (o teste simples que mostra que deu certo)

Como desfazer
{_COM_CAMPO} (como voltar ao que era antes)

Histórico de versões
1.0 - {_COM_CAMPO} (dd/mm/aaaa) - criação do documento""",
    "postmortem": f"""Post-mortem: {_COM_CAMPO} (o que aconteceu, em poucas palavras)

Resumo em 2 frases
{_COM_CAMPO} (1ª frase: o que aconteceu. 2ª frase: qual foi o impacto)

Impacto
{_COM_CAMPO} (quem foi afetado, por quanto tempo, com números)

Linha do tempo
HH:MM - {_COM_CAMPO} (quando começou)
HH:MM - {_COM_CAMPO} (quando foi percebido)
HH:MM - {_COM_CAMPO} (o que foi feito)
HH:MM - {_COM_CAMPO} (quando acabou)

Causa raiz (5 porquês)
1. Por que {_COM_CAMPO}?
2. Por que {_COM_CAMPO}?
3. Por que {_COM_CAMPO}? (fale do processo e do sistema, nunca de uma pessoa)
4. Por que {_COM_CAMPO}?
5. Por que {_COM_CAMPO}?

O que funcionou
{_COM_CAMPO}

O que não funcionou
{_COM_CAMPO}

Ações corretivas
1. {_COM_CAMPO} (o que mudar) Dono: {_COM_CAMPO} (a função, não o nome) Prazo: {_COM_CAMPO} (dd/mm/aaaa)

Lições aprendidas
{_COM_CAMPO}""",
}


# --- As situações, os tipos e os textos prontos ---
def situacao(situacao_id):
    try:
        return _POR_ID[situacao_id]
    except (KeyError, TypeError):
        raise ValueError(f"situação desconhecida: {str(situacao_id)[:40]}") from None


def tipo_da(situacao_id):
    return TIPOS[situacao(situacao_id).tipo]


def relato(s):
    """O pedido e os fatos crus da situação, em texto corrido (a janela e o celular mostram assim)."""
    return f"O pedido:\n{s.pedido}\n\nOs fatos (fora de ordem; nem todos servem):\n" + "\n".join("• " + fato for fato in s.fatos)


def texto_das_secoes(tipo_id):
    """O que o documento do tipo precisa ter, seção por seção, mais o que a conferência olha além das seções."""
    tipo = TIPOS[tipo_id]
    secoes = "\n\n".join(f"{i}. {s.nome}\n{s.precisa}" for i, s in enumerate(tipo.secoes, 1))
    return secoes + "\n\nA conferência também olha:\n" + "\n".join("• " + t for t in tipo.tambem)


def modelo_em_branco(tipo_id):
    return EM_BRANCO[tipo_id]


def texto_do_modelo(situacao_id):
    return situacao(situacao_id).modelo.strip()


# --- Palavras e padrões (a conferência olha o texto sem acento e em minúsculas, menos onde está dito) ---
_ENFEITE = re.compile(r"^(?:[\s#>*_=~•·|\-–—]+|\d{1,2}\s*[.)]\s+|\d{1,2}\s*[-–—]\s+)+")
_PASSO = re.compile(r"^\s{0,4}(?:passo\s+)?(\d{1,2})\s*[.):\-–—]\s+(\S.*)$", re.I)
_ITEM = re.compile(r"^\s{0,6}(?:\d{1,2}\s*[.):]|[-•*–])\s+(\S.*)$")
_ROTULO_DO_TITULO = re.compile(r"^(?:t[íi]tulo|pop|procedimento(?:\s+operacional\s+padr[ãa]o)?)\b[^:\n]{0,15}:\s*", re.I)
_HORARIO = re.compile(r"\b(?:[01]?\d|2[0-3])[:h][0-5]\d\b")
_MESES = "janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_DATA = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{1,2}/\d{4}\b|\b\d{4}-\d{2}-\d{2}\b|\b(?:" + _MESES + r")\s+(?:de\s+)?\d{4}\b|"
                   r"\b(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[/.]\s?\d{2,4}\b")
_PRAZO = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b|\bate\s+(?:o\s+)?dia\s+\d{1,2}\b|\bate\s+(?:o\s+)?(?:fim|final|inicio)\s+d[oae]s?\s+\w+|"
                    r"\bem\s+(?:ate\s+)?\d+\s+(?:dias?|semanas?|meses|mes|horas?)\b|\bate\s+(?:segunda|terca|quarta|quinta|sexta|amanha|hoje)\b|"
                    r"\b(?:esta|nesta|proxima)\s+semana\b|\bsprint\b|\b(?:" + _MESES + r")\b")
_FUNCOES = ("time|equipe|gerente|gerencia|gestor|gestao|coordenador\\w*|coordenacao|lider|analista|suporte|plantao|infra\\w*|redes|seguranca|dba|devops|desenvolvimento|"
            "qualidade|monitoramento|ti|rh|financeiro|diretoria|diretor\\w*|administrador\\w*|arquiteto|sre|n[123]|fornecedor|operacao|operacoes|service\\s*desk|central")
_DONO = re.compile(r"\b(?:dono|dona|donos|responsavel|responsaveis|owner|resp)\b[^.;:=\n]{0,20}[:=\-–]\s*\w")
_FUNCAO = re.compile(r"\b(?:" + _FUNCOES + r")\b")
_NOME_NO_DONO = re.compile(r"\b(?:Dono|Responsavel|Owner)\s*[:=\-]\s*([A-Z][a-z]{2,})\s*(?:[.,;|]|$)", re.M)
_QUEM_ESCALAR = re.compile(r"\b(?:" + _FUNCOES + r"|nivel\s+[123]|plantonista|responsavel|chat|ramal|telefone|canal|especialista|fornecedor)\b")
_QUANDO_ESCALAR = re.compile(r"\b(?:apos|depois\s+de|em\s+ate|passou\s+de|passar\s+de|mais\s+de\s+\d+|se\s+em|imediatamente|na\s+hora|de\s+imediato|fora\s+do\s+horario|"
                             r"se\s+persistir|se\s+voltar|se\s+travar\s+de\s+novo|\d+\s*(?:min\w*|horas?|h|dias?)|\d{1,2}:\d{2})\b")
_CRITERIO = re.compile(r"\bresolvid[oa]\s+(?:quando|se)\b|\bconsidere\s+resolvid|\b(?:esta|estara|fica)\s+resolvid|\b(?:problema|alerta|incidente)\s+(?:esta|foi)\s+resolvid|"
                       r"\bvolta(?:r|m)?\s+ao\s+normal|\b(?:alerta|alarme)\s+(?:some|fecha|fechou|sai|normaliza)|\bconfirme\s+que|\bconfirmar\s+que|\bresultado\s+esperado")
_CRITERIO_NA_SECAO = re.compile(r"\b(?:deve|devem|devera)\s+(?:voltar|aparecer|mostrar|exibir|ficar|estar|responder|retornar|sumir|fechar|ser|imprimir|sair|cair|passar)|"
                                r"\b(?:abaixo|acima)\s+de\s+\d|\bmenos\s+de\s+\d|\b(?:igual|inferior|superior)\s+a\s+\d|\bcriterio|\bquando\b|\bsem\s+(?:alertas?|erros?|trabalhos|itens)\b|\d")
_CMDLET = re.compile(r"\b(?:Get|Set|Start|Stop|Restart|Remove|New|Test|Invoke|Enable|Disable|Add|Clear|Copy|Move|Rename|Import|Export|Install|Uninstall|Update|Select|Sort|"
                     r"Format|Out|Write|Read|Resolve|Unlock|Lock)-[A-Z]\w+")
_CODIGO = re.compile(r"`[^`\n]{2,}`|^\s*(?:\$|PS[^>\n]{0,20}>)\s*\S", re.M)
_COMANDO = re.compile(r"\b(?:systemctl|journalctl|nslookup|tracert|traceroute|ipconfig|netstat|ping|chkdsk|sfc|dism|robocopy|xcopy|diskpart|vssadmin|gpupdate|gpresult|"
                      r"kubectl|docker|rsync|tcpdump|iptables|sudo|grep|chmod|chown|df|du|ssh|scp|curl|wget|nltest|wevtutil)\s+[-/\w\\.:%$]+")
_RESULTADO = re.compile(r"resultado\s+esperado|esperado\s*:|resultado\s*:|\bdeve\s+(?:aparecer|mostrar|exibir|abrir|listar|retornar|responder|ficar|estar|ser|sair|pedir)|"
                        r"\b(?:aparece|aparecera|aparecem|mostra|mostrara|exibe|retorna)\b|\bvoce\s+(?:vera|ve)\b|\bvera\b|\bfica\s+(?:em|como|com)\b|=>|->|→|✔")
_RISCO = re.compile(r"^(?:apag|exclu|remov|format|limp|reinici|deslig|encerr|desativ|desabilit|sobrescrev|substitu|restaur|redefin|reset|reinstal|liber|conced|forc|bloque|derrub|"
                    r"pare$|parar$)")
_TITULOS_DE_AVISO = frozenset(_chave(t) for t in ("avisos de risco", "avisos", "riscos", "cuidados", "avisos e riscos", "riscos e cuidados", "pontos de atencao"))
_AVISO_LINHA = re.compile(r"^(?:atencao|cuidado|aviso|avisos|risco|riscos|perigo|importante|alerta)\b")
_CONECTOR = re.compile(r"^(?:entao|depois|agora|em seguida|a seguir|por fim|finalmente|primeiro|tambem|ainda)\b,?\s*")
_POR_QUE = re.compile(r"^(?:por\s*que|porque)\b")
_CAUSA_FRASE = re.compile(r"\b(?:porque|devido|causad[oa]|causa|motivo|faltou|falta\s+de|por\s+conta|resultou|decorrente)\b")
_PROCESSO = re.compile(r"\b(?:process\w+|procediment\w+|sistema\w*|configurac\w+|monitorament\w+|alert\w+|checklist|automa\w+|politic\w+|revis\w+|teste\w*|validac\w+|permiss\w+|"
                       r"document\w+|rotina|regra\w*|ferramenta\w*|publicac\w+|backup|servidor|servico|plano|retencao|destinatario\w*|controle\w*)\b")
_IMPERATIVOS = set("""abra acesse acione adicione ajuste altere anexe anote apague aperte aplique aprove arraste armazene atribua atualize ative autorize avise baixe bloqueie
busque cadastre carregue clique cole compare complete compartilhe conceda conecte configure confira confirme consulte copie corrija crie defina deixe desative desbloqueie
desconecte descompacte desfaca desinstale desligue digite diga documente edite encaminhe encerre entre envie escolha escreva espere execute exclua exiba exporte extraia
faca feche force formate gere grave habilite identifique imprima inclua indique informe insira instale libere limpe liste localize mapeie marque monte mova navegue
notifique observe oriente ordene organize pare passe peca pesquise preencha pressione prossiga reative reconecte reinicie reinstale registre remova renomeie repita
reponha responda restaure retire revise rode salve selecione solicite substitua suba teste tente troque use valide verifique va veja volte aguarde cancele chame ligue
mantenha nomeie renove reabra redefina resete reduza aumente amplie expanda limite proteja repare reenvie reverta rotacione sincronize tire transfira unifique vincule
visualize zere siga leia olhe calcule meca monitore acompanhe analise colete capture importe inicie desabilite retorne continue finalize conclua assine emita atenda
classifique priorize ouca compile publique implante migre agende estenda repasse reconfigure recrie redirecione autentique retome suspenda habilite renove
reabilite inspecione consulte execute cheque diagnostique isole separe filtre ordene contate telefone mande leve traga comunique oficie eleve escale registre
descreva explique lembre guarde ative estabeleca restabeleca instrua treine agradeca finalize valide homologue aprove rejeite reprove cadastre exclua""".split())
# Quem escreve "abre", "clica" (o jeito de falar) também conta: troca a última vogal (garante a, e) de cada forma acima
_IMPERATIVOS |= {p[:-1] + ("a" if p.endswith("e") else "e") for p in _IMPERATIVOS if p.endswith(("a", "e"))}

_VAGAS = (
    (re.compile(r"\betc\b"), "“etc” esconde itens: liste os que importam ou escreva “por exemplo”."),
    (re.compile(r"\balguma(?:s)?\s+coisas?\b|\bqualquer\s+coisa\b"), "diga qual coisa: o nome do serviço, do arquivo ou da tela."),
    (re.compile(r"\be\s+outr[oa]s\b|\bentre\s+outr[oa]s\b|\be\s+demais\b"), "deixa quem lê sem saber o que mais: liste o que importa ou corte."),
    (re.compile(r"\b(?:so|apenas|basta)\s+reinici\w+|\breinici\w+\s+e\s+pronto\b"), "“só reiniciar” não é procedimento: diga o que reiniciar, em que ordem, o que olhar antes e como saber que deu certo."),
    (re.compile(r"\bda[r]?\s+uma\s+olhada\b|\bde\s+uma\s+olhada\b|\bolhar\s+o\s+que\b|\bver\s+o\s+que\s+(?:esta|ta)\s+acontecendo\b"), "diga o que olhar: qual tela, qual comando e qual valor é o normal."),
    (re.compile(r"\bse\s+(?:esta|ta|estiver)\s+tudo\s+(?:certo|ok|bem|normal)\b"), "“tudo certo” para quem? Diga o que conferir e qual resultado é o certo."),
    (re.compile(r"\b(?:arrume|arrumar|conserte|consertar|ajeite|ajeitar)\b"), "diga o que fazer, não só que é para consertar."),
    (re.compile(r"\b(?:alguem|alguma\s+pessoa)\s+d[aeo]\s+ti\b|\b(?:avise|fale\s+com|chame|ligue\s+para)\s+alguem\b"), "“alguém” não atende o telefone: diga a função ou o time e o canal."),
    (re.compile(r"\b(?:quando\s+possivel|o\s+quanto\s+antes|o\s+mais\s+rapido\s+possivel|em\s+breve|asap)\b"), "prazo sem data não é prazo: diga até quando (ex.: em até 30 minutos, até 20/11/2026)."),
)
_SEM_CULPA = re.compile(r"\bsem\s+(?:culpados?|culpar|apontar\s+culpados?|buscar\s+culpados?|procurar\s+culpados?)\b|"
                        r"\bnao\s+(?:ha|houve|existe|buscamos|procuramos|queremos|apontamos|se\s+busca|se\s+procura)\s+(?:um\s+|uma\s+|nenhum\s+)?culpad[oa]s?\b|"
                        r"\bninguem\s+(?:e|foi|sera)\s+culpad[oa]\b|\bnao\s+(?:e|foi)\s+(?:uma\s+)?questao\s+de\s+culpa\b|\bnao\s+(?:e|foi)\s+culpa\s+de\s+ninguem\b")
_CULPA_DURA = re.compile(r"\bculp(?:a|ado|ada|ados|adas|ar|ou)\b|\b(?:incompeten\w+|negligen\w+|desleix\w+|irresponsav\w+|descuido\w*|desatenc\w+|preguic\w+|burrice)\b|"
                         r"\bquem\s+(?:errou|causou|derrubou|esqueceu|apagou)\b")
_CULPA_NOME = re.compile(r"\b(?i:erro|falha|descuido|vacilo|responsabilidade)\s+(?i:d[eoa]s?)\s+([A-Z][a-z]{2,})\b|\b(?i:foi)\s+(?i:[oa])\s+([A-Z][a-z]{2,})\s+(?i:que|quem)\b")
_CULPA_CARGO = re.compile(r"\b(?:erro|falha|descuido|vacilo)\s+d[oa]s?\s+(?:usuari[oa]|tecnic[oa]|analista|estagiari[oa]|operador\w*|plantonista|colega|desenvolvedor\w*|"
                          r"administrador\w*|funcionari[oa]|gerente)\b")
_NAO_E_PESSOA = frozenset("sistema servidor backup script processo plantao time equipe setor fornecedor firewall switch roteador banco disco servico aplicativo antivirus agente "
                          "job deploy pipeline monitoramento provedor link cliente windows linux spooler zabbix exchange active directory dns dhcp vpn nas storage cluster rede "
                          "internet nuvem programa software hardware driver update patch codigo teste producao homologacao".split())
_SEGREDO_FORMATOS = (
    ("uma chave de API do Google", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("uma chave de API (começa com sk-)", re.compile(r"\bsk-[0-9A-Za-z_\-]{20,}")),
    ("um token do GitHub", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}")),
    ("um token do Slack", re.compile(r"\bxox[abprs]-[0-9A-Za-z\-]{10,}")),
    ("uma chave de acesso da AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("um token JWT", re.compile(r"\beyJ[0-9A-Za-z_\-]{8,}\.[0-9A-Za-z_\-]{8,}\.[0-9A-Za-z_\-]{8,}")),
    ("uma chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("um token “Bearer”", re.compile(r"\bBearer\s+[0-9A-Za-z._\-]{20,}")),
    ("usuário e senha dentro de um endereço", re.compile(r"://[^/\s:@]+:[^/\s@]{3,}@")),
)
_SENHA = re.compile(r"\b(?P<palavra>senha|password|passwd|pwd|token|segredo|secret|api[ _-]?key|chave\s+(?:de\s+api|secreta|privada|de\s+acesso|de\s+licenca|de\s+ativacao))\b"
                    r"(?:\s+[a-z]+){0,3}(?:\s*[:=]\s*|\s+e\s+)[\"'`“‘]?(?P<valor>[^\s\"'`”’,;]{4,})", re.I)
_SENHA_NO_COMANDO = re.compile(r"(?<!\w)--?(?P<palavra>password|passwd|pwd|pass|token|secret|senha)[\s=]+[\"'`]?(?P<valor>[^\s\"'`]{4,})", re.I)


def _lista(itens):
    """['a', 'b', 'c'] -> 'a, b e c'."""
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _curto(texto, limite=60):
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[:limite - 1].rstrip() + "…"


def limpar_texto(texto):
    """O documento pronto para conferir: só texto, com as quebras de linha iguais, sem espaços no fim das linhas e sem mais de uma linha em branco seguida.
    Não corta: o corte em LIMITE_TEXTO é de quem confere (e ele avisa). O que não é texto vira vazio: o que vem da janela e do celular não é de confiança."""
    if not isinstance(texto, str):
        return ""
    texto = unicodedata.normalize("NFC", texto).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linha.rstrip() for linha in texto.split("\n"))).strip()


# --- Achar as seções, os passos e as ações ---
def _cabecalho(linha):
    """(título, resto da linha) se a linha parece um título de seção ('Objetivo', '## 2. Sintomas', 'Dono: Time de Infra'); senão None. Título é curto (até 8
    palavras antes dos dois-pontos) e uma frase terminada em ponto não conta."""
    limpa = _ENFEITE.sub("", linha.strip())
    titulo, dois_pontos, resto = limpa.partition(":")
    if (not dois_pontos and limpa.endswith((".", ";", ",", "!", "?"))) or not titulo.strip() or len(re.findall(r"\w+", titulo)) > 8:
        return None
    return titulo, resto.strip(" *_#=~")


def _secao_do_titulo(tipo, titulo):
    """A chave da seção do tipo que o título nomeia (vale o apelido mais comprido que bate no começo do título), ou None."""
    chave, melhor = _chave(titulo), None
    for secao in tipo.secoes:
        for apelido in secao.apelidos:
            if chave[:len(apelido)] == apelido and (melhor is None or len(apelido) > melhor[0]):
                melhor = (len(apelido), secao.chave)
    return melhor[1] if melhor else None


def _dividir(tipo, linhas):
    """{chave da seção: (índice da linha do título, [(índice, linha) do corpo])}: o corpo vai até o próximo título de seção; um título repetido vira linha do corpo."""
    por_chave, atual = {}, None
    for i, linha in enumerate(linhas):
        achou = _cabecalho(linha)
        chave = _secao_do_titulo(tipo, achou[0]) if achou else None
        if not chave and achou and not achou[1] and tipo.id == "pop" and _chave(achou[0]) in _TITULOS_DE_AVISO:
            chave = "avisos"  # Não é seção esperada, mas encerra a anterior (senão o texto dos avisos iria para "Quem pode executar")
        if chave and chave not in por_chave:
            atual = chave
            por_chave[chave] = (i, [(i, achou[1])] if achou[1] else [])
        elif atual:
            por_chave[atual][1].append((i, linha))
    return por_chave


def _passos(corpo):
    """[(número, texto do passo com as linhas de continuação, índice da linha)] dos itens numerados ('1. Abra...', '2) Clique...', 'Passo 3: ...')."""
    achados = []
    for i, linha in corpo:
        m = _PASSO.match(linha)
        if m:
            achados.append([int(m.group(1)), m.group(2).strip(), i])
        elif achados and linha.strip():
            achados[-1][1] += " " + linha.strip()
    return [tuple(a) for a in achados]


def _verbo_do_passo(texto):
    """(primeira palavra do passo sem acento, 'imperativo' | 'infinitivo' | None). Vale um 'Depois,' no começo e uma frase curta com vírgula antes do verbo
    ('No painel de e-mail, crie...')."""
    plano = _CONECTOR.sub("", re.sub(r"^[\W_]+", "", _plano(texto)))
    inicio = re.match(r"[^,]{1,60},\s*(.*)", plano)
    for candidato in (plano, inicio.group(1) if inicio else ""):
        achou = re.match(r"[a-z]+", candidato)
        if achou and achou[0] in _IMPERATIVOS:
            return achou[0], "imperativo"
    achou = re.match(r"[a-z]+", plano)
    if achou and re.fullmatch(r"[a-z]{2,}(?:ar|er|ir)", achou[0]):
        return achou[0], "infinitivo"
    return (achou[0] if achou else ""), None


def _e_aviso(linha):
    """Linha que avisa de risco ('Atenção: este passo apaga a fila'); o título 'Avisos de risco' sozinho não é aviso."""
    sem = _ENFEITE.sub("", linha.strip())
    return (sem.startswith("⚠") or bool(_AVISO_LINHA.match(_plano(sem)))) and len(re.findall(r"\w+", sem)) >= 4


def _acoes(corpo):
    """As ações da seção de ações: cada item de lista (número ou traço) com as linhas que continuam nele; sem lista, cada linha é uma ação. Ignora a introdução
    antes do primeiro item e as linhas de tabela que só repetem o cabeçalho."""
    linhas = [t for _, t in corpo if t.strip() and not re.fullmatch(r"[\s|:\-–—]*", t)]
    linhas = [t for t in linhas if not set(re.findall(r"[a-z]+", _plano(t))) <= {"acao", "acoes", "dono", "donos", "responsavel", "prazo", "status", "item", "n"}]
    marca = re.compile(r"^\s*(?:\d{1,2}\s*[.)]|[-•*–|])\s*\S")
    if any(marca.match(t) for t in linhas):
        linhas = linhas[next(i for i, t in enumerate(linhas) if marca.match(t)):]
    acoes = []
    for t in linhas:
        if not acoes or marca.match(t) or not any(marca.match(x) for x in linhas):
            acoes.append(t.strip())
        else:
            acoes[-1] += " " + t.strip()
    return acoes


def _frases(texto):
    return [f for f in re.split(r"(?<=[.!?])\s+", " ".join(texto.split())) if re.search(r"\w", f)]


class _Doc:
    """O documento já lido: o texto limpo, as linhas, as seções achadas e os passos numerados (tudo calculado uma vez). Linha com “[preencha]” (modelo em branco
    que ninguém preencheu) conta como em branco."""
    def __init__(self, s, bruto):
        self.s, self.tipo = s, TIPOS[s.tipo]
        inteiro = limpar_texto(bruto)
        self.cortado = len(inteiro) > LIMITE_TEXTO
        linhas = inteiro[:LIMITE_TEXTO].split("\n")
        self.n_preencha = sum(linha.lower().count(PREENCHA) for linha in linhas)
        self.linhas = ["" if PREENCHA in linha.lower() else linha for linha in linhas]
        self.texto = "\n".join(self.linhas)
        self.plano = _plano(self.texto)
        self.sem_acento = remover_acentos(self.texto)
        self.alinhado = len(self.texto) == len(self.plano) == len(self.sem_acento)  # Sem acento e em minúsculas, cada letra continua na mesma posição do texto original
        self.secoes = _dividir(self.tipo, self.linhas)
        titulos = {i for i, _ in self.secoes.values()}
        restos = [corpo[0][1] for i, corpo in self.secoes.values() if corpo and corpo[0][0] == i]  # "Dono: Time de Infra": o que vem depois dos dois-pontos é texto
        sem_titulos = "\n".join([t for i, t in enumerate(self.linhas) if i not in titulos] + restos)  # O título "Objetivo" sozinho não é texto escrito
        self.palavras = len(re.findall(r"\w+", sem_titulos))
        self.plano_corpo = _plano(sem_titulos)
        self.achadas = [sec for sec in self.tipo.secoes if sec.chave in self.secoes]
        self.pouco = self.palavras < MIN_PALAVRAS[self.tipo.id] or 2 * len(self.achadas) < len(self.tipo.secoes)  # Texto solto, sem a cara do documento, não ganha pontos por "não ter erro"
        self.passos = _passos(self.corpo("passos") if "passos" in self.secoes else list(enumerate(self.linhas)))
        self.segredos = segredos_no_texto(self.texto)

    def corpo(self, chave):
        return self.secoes[chave][1] if chave in self.secoes else []

    def texto_do(self, chave):
        return "\n".join(t for _, t in self.corpo(chave))

    def trecho(self, achou, grupo=0):
        """O pedaço do texto original que o padrão achou no texto sem acento (com os acentos e as maiúsculas de quem escreveu)."""
        return self.texto[achou.start(grupo):achou.end(grupo)] if self.alinhado else achou.group(grupo)


# --- Cada item da conferência devolve (pontos, mensagem) ---
def _confere_secoes(d, maximo):
    todas, achadas = d.tipo.secoes, d.achadas
    vazias = [s for s in achadas if len(re.findall(r"\w+", d.texto_do(s.chave))) <= VAZIA_ATE]
    faltam = [s for s in todas if s.chave not in d.secoes]
    pontos = maximo * (len(achadas) - len(vazias)) // len(todas)
    partes = []
    if faltam:
        partes.append(f"Faltam {len(faltam)} de {len(todas)} seções: {_lista(['“' + s.nome + '”' for s in faltam])}. O que precisa ter “{faltam[0].nome}”: {faltam[0].precisa}")
    if vazias:
        partes.append(f"Só o título, sem texto: {_lista(['“' + s.nome + '”' for s in vazias])}.")
    if not faltam and not vazias:
        partes.append(f"Achei as {len(todas)} seções do {d.tipo.curto}, todas com texto.")
        posicoes = [d.secoes[s.chave][0] for s in todas]
        if posicoes != sorted(posicoes):
            partes.append("Elas estão fora da ordem mais usual (a da lista de seções): isso não tira pontos, mas ajuda quem lê com pressa a achar cada parte.")
    else:
        partes.append("O app reconhece cada seção pelo título (maiúsculas, acentos e plural não importam; veja os nomes na lista de seções). Se usou outro nome, troque por um destes.")
    if d.n_preencha:
        partes.append(f"Ainda há {_plural(d.n_preencha, 'trecho', 'trechos')} “{PREENCHA}” sem preencher: eles não contam como texto.")
    return pontos, " ".join(partes)


def _confere_tamanho(d, maximo):
    minimo = MIN_PALAVRAS[d.tipo.id]
    if d.cortado:
        return 0, (f"Longo demais: passa de {LIMITE_TEXTO} letras e só as primeiras {LIMITE_TEXTO} foram conferidas. Quem está de plantão às 3h da manhã não lê um romance: "
                   "corte o que é história e divida em dois documentos se precisar.")
    if d.palavras < minimo:
        return 0, f"Curto demais ({_plural(d.palavras, 'palavra', 'palavras')}): um {d.tipo.curto} útil costuma ter de {minimo} a {MAX_PALAVRAS} palavras. Falta dizer o como, o onde e o que esperar ver."
    if d.palavras > MAX_PALAVRAS:
        return 0, (f"Longo demais ({d.palavras} palavras): o ideal é de {minimo} a {MAX_PALAVRAS}. Quem lê com pressa não acha o que precisa num texto desse tamanho; "
                   "corte o que é história ou divida em dois documentos.")
    return maximo, f"{d.palavras} palavras: nem curto demais, nem um romance (de {minimo} a {MAX_PALAVRAS})."


def _pouco_texto(d):
    return (f"Ainda não há documento para avaliar ({_plural(d.palavras, 'palavra', 'palavras')} e {len(d.achadas)} de {len(d.tipo.secoes)} seções reconhecidas): este item só dá pontos "
            f"a partir de {MIN_PALAVRAS[d.tipo.id]} palavras e da metade das seções do {d.tipo.curto}, porque sem isso não há o que elogiar.")


def _confere_vagas(d, maximo):
    achadas = [(d.trecho(m), dica) for padrao, dica in _VAGAS for m in [padrao.search(d.plano)] if m]
    if not achadas:
        return (0, _pouco_texto(d)) if d.pouco else (maximo, "Nenhuma palavra vaga (etc, “alguma coisa”, “e outros”, “só reiniciar”, “o quanto antes”...).")
    detalhes = "\n".join(f"  • “{trecho}”: {dica}" for trecho, dica in achadas)
    return (0 if d.pouco else max(0, maximo - 2 * len(achadas))), f"Achei {_plural(len(achadas), 'palavra vaga', 'palavras vagas')} (cada uma tira 2 pontos):\n{detalhes}"


def segredos_no_texto(texto):
    """[(o que parece ser, número da linha)] de senha, chave ou token escritos no texto. Nunca devolve o valor achado."""
    achados, plano = [], _plano(texto)  # As quebras de linha são as mesmas nos dois textos: o número da linha vale para ambos
    for rotulo, padrao in _SEGREDO_FORMATOS:
        for m in padrao.finditer(texto):
            achados.append((rotulo, texto.count("\n", 0, m.start()) + 1))

    def parece(valor):  # Marcador de lugar ([preencha], <senha>, %SENHA%, ****) e valor sem número nem símbolo (uma palavra qualquer) não valem
        return valor[0] not in "[<{(%$*_.#-/\\" and len(set(valor)) > 2 and (any(c.isdigit() for c in valor) or any(c in "!@#$%&*+=?^~|" for c in valor))
    for padrao, rotulo in ((_SENHA, "uma senha ou token escrito depois de “{}”"), (_SENHA_NO_COMANDO, "uma senha ou token escrito num comando (“-{}”)")):
        for m in padrao.finditer(plano):
            if parece(m["valor"]):
                achados.append((rotulo.format(" ".join(m["palavra"].split())), plano.count("\n", 0, m.start()) + 1))  # O rótulo só diz a palavra, nunca o valor
    return sorted(set(achados), key=lambda a: a[1])


def _confere_segredos(d, maximo):
    achados = d.segredos
    if achados:
        onde = "; ".join(f"{rotulo} (linha {linha})" for rotulo, linha in achados[:4])
        return 0, (f"⚠ PERIGO: achei {_plural(len(achados), 'possível segredo escrito', 'possíveis segredos escritos')} no texto: {onde}. Nunca escreva senha, chave ou token em "
                   "documento: ele circula por e-mail, chat e wiki. Escreva só onde o segredo fica (o cofre de senhas da empresa) e, se este já foi para algum lugar, troque-o "
                   f"agora. A nota fica limitada a {TETO_COM_SEGREDO}.")
    if d.pouco:
        return 0, _pouco_texto(d)
    return maximo, ("Não achei senha, chave nem token escritos (o app só reconhece os formatos mais comuns: leia o texto uma vez, pensando nisso). "
                    "Segredo se guarda no cofre de senhas, nunca no documento.")


# Runbook
def _confere_concreto(d, maximo):
    comandos = [m.group(0) for m in _CODIGO.finditer(d.texto)] + [m.group(0) for m in _CMDLET.finditer(d.texto)] + [m.group(0) for m in _COMANDO.finditer(d.plano)]
    acoes = [m.group(1) for m in map(_ITEM.match, d.linhas) if m and _verbo_do_passo(m.group(1))[1] == "imperativo"]
    if comandos:
        return maximo, f"Achei {_plural(len(comandos), 'comando escrito', 'comandos escritos')} por inteiro (por exemplo, “{_curto(comandos[0], 40).strip()}”): quem está de plantão não precisa adivinhar o que digitar."
    if len(acoes) >= 2:
        return maximo * 2 // 3, (f"Achei {len(acoes)} passos de ação (como “{_curto(acoes[0], 40)}”), mas nenhum comando. Onde houver um comando, escreva-o inteiro, entre crases (`assim`), "
                                 "para a pessoa copiar e colar.")
    return 0, "Não achei comando nem passos de ação. Um runbook é para agir: escreva o comando exato (entre crases) ou passos numerados começando com verbo (Reinicie, Abra, Digite...)."


def _confere_resolveu(d, maximo):
    if _CRITERIO.search(d.plano_corpo) or _CRITERIO_NA_SECAO.search(_plano(d.texto_do("resolveu"))):
        return maximo, "Tem um critério para saber que resolveu (um valor, uma mensagem ou um teste): quem corrige sabe a hora de parar."
    return 0, ("Não achei como saber que resolveu. Diga o sinal que dá para conferir, como “resolvido quando o uso do disco ficar abaixo de 80% e o alerta fechar” ou "
               "“a página de teste sai na impressora”.")


def _confere_escalar(d, maximo):
    if "escalar" not in d.secoes:
        return 0, "Não achei a seção “Se não resolver”: diga para quem passar (função, time e canal) e depois de quanto tempo."
    plano = _plano(d.texto_do("escalar"))
    quem, quando = bool(_QUEM_ESCALAR.search(plano)), bool(_QUANDO_ESCALAR.search(plano))
    faltas = (["para quem (função, time e canal: o N3, o plantão, o fornecedor)"] if not quem else []) + (["quando (depois de quantos minutos, ou depois de qual tentativa)"] if not quando else [])
    pontos = (maximo // 2 if quem else 0) + (maximo - maximo // 2 if quando else 0)
    if not faltas:
        return pontos, "Diz para quem passar e depois de quanto tempo: ninguém fica horas insistindo no que já não funciona."
    return pontos, f"Falta dizer {_lista(faltas)}."


def _confere_dono(d, maximo):
    if "dono" not in d.secoes:
        return 0, "Não achei a seção “Dono e data da última revisão”: diga quem cuida do guia (função ou time) e quando foi revisado pela última vez."
    plano = _plano(d.texto_do("dono"))
    tem_data = bool(_DATA.search(plano))
    resto = [p for p in re.findall(r"[a-z]{3,}", _DATA.sub(" ", plano)) if p not in ("dono", "dona", "ultima", "revisao", "revisado", "data", "atualizado", "atualizacao", "responsavel")]
    pontos = (maximo * 3 // 5 if tem_data else 0) + (maximo - maximo * 3 // 5 if resto else 0)
    faltas = (["a data da última revisão (ex.: 12/10/2026)"] if not tem_data else []) + (["o dono (a função ou o time)"] if not resto else [])
    return pontos, ("Tem o dono e a data da última revisão: dá para saber se o guia ainda vale." if not faltas else f"Falta {_lista(faltas)}.")


# POP
def _titulo_do_documento(d):
    """O título do POP: a primeira linha com texto, sem o 'Título:' nem o 'POP:' do começo; vazio se a primeira linha já é o título de uma seção."""
    primeira = next((linha for linha in d.linhas if linha.strip()), "")
    achou = _cabecalho(primeira)
    if achou and _secao_do_titulo(d.tipo, achou[0]):
        return ""
    return _ROTULO_DO_TITULO.sub("", _ENFEITE.sub("", primeira.strip())).strip()


def _confere_titulo(d, maximo):
    titulo = _titulo_do_documento(d)
    palavra = re.match(r"[A-Za-zÀ-ÿ]+", titulo)
    plano = _plano(palavra[0]) if palavra else ""
    if not titulo:
        return 0, "Não achei o título: a primeira linha já é uma seção. Escreva o título na primeira linha, começando com um verbo (ex.: “Criar usuário novo”)."
    if plano in _IMPERATIVOS or plano in ("ler", "ver") or re.fullmatch(r"[a-z]{2,}(?:ar|er|ir)", plano):
        return maximo, f"O título “{_curto(titulo)}” começa com um verbo: quem lê sabe na hora o que o procedimento faz."
    return 0, f"O título começa com “{palavra[0] if palavra else titulo[:15]}”, que não parece um verbo. Comece pelo que se faz: “Criar usuário novo”, “Restaurar arquivo do backup”."


def _confere_passos(d, maximo):
    n, numeros = len(d.passos), [p[0] for p in d.passos]
    onde = "na seção “Passos”" if "passos" in d.secoes else "no texto (não achei a seção “Passos”)"
    if not n:
        return 0, f"Não achei passos numerados {onde}. Escreva cada passo numa linha que começa pelo número (1. Abra..., 2. Digite...)."
    certa = numeros == list(range(1, n + 1))
    if n >= 3 and certa:
        return maximo, f"Achei {n} passos numerados em ordem (de 1 a {n}) {onde}."
    problemas = ([f"só tem {_plural(n, 'passo', 'passos')} (um procedimento costuma ter pelo menos 3)"] if n < 3 else []) + (
        [f"a numeração não vai de 1 a {n} sem pular nem repetir ({', '.join(map(str, numeros[:8]))})"] if not certa else [])
    return (maximo * 6 // 10 if n >= 3 else maximo * 3 // 10), f"Achei {_plural(n, 'passo', 'passos')} {onde}, mas {' e '.join(problemas)}."


def _confere_verbos(d, maximo):
    if not d.passos:
        return 0, "Sem passos numerados não há verbos para conferir."
    jeitos = [(p, _verbo_do_passo(p[1])[1]) for p in d.passos]
    ok, infinitivo, sem = ([p for p, j in jeitos if j == chave] for chave in ("imperativo", "infinitivo", None))
    mensagem = f"{len(ok)} de {len(d.passos)} passos começam com verbo no imperativo (Abra, Digite, Crie...)."
    if infinitivo:
        mensagem += f" No infinitivo (troque “Abrir” por “Abra”): passo(s) {', '.join(str(p[0]) for p in infinitivo[:6])}."
    if sem:
        mensagem += " Sem verbo no começo: " + "; ".join(f"passo {p[0]} (“{_curto(p[1], 35)}”)" for p in sem[:3]) + "."
    return maximo * len(ok) // len(d.passos), mensagem


def _confere_resultado(d, maximo):
    if not d.passos:
        return 0, "Sem passos numerados não há resultado esperado para conferir."
    sem = [p[0] for p in d.passos if not _RESULTADO.search(_plano(p[1]))]
    mensagem = f"{len(d.passos) - len(sem)} de {len(d.passos)} passos dizem o resultado esperado (“Resultado esperado: ...”, “deve aparecer...”)."
    if sem:
        mensagem += f" Faltam no passo {_lista([str(n) for n in sem[:6]])}: diga o que a pessoa deve ver depois dele."
    return maximo * (len(d.passos) - len(sem)) // len(d.passos), mensagem


def _confere_aviso(d, maximo):
    if not d.passos:
        return 0, "Sem passos numerados não há como conferir os avisos de risco."
    perigoso = next((p for p in d.passos if _RISCO.match(_verbo_do_passo(p[1])[0])), None)
    if perigoso is None:
        return maximo, "Nenhum passo parece apagar, parar, reiniciar ou sobrescrever algo. Se algum puder, escreva antes dele um aviso (“Atenção: ...” ou uma seção “Avisos de risco”)."
    marcas = [i for i, linha in enumerate(d.linhas) if _e_aviso(linha)] + [i for i, t in d.corpo("avisos") if len(re.findall(r"\w+", t)) >= 3]
    antes = [i for i in marcas if i < perigoso[2]]
    passo = f"passo {perigoso[0]} (“{_curto(perigoso[1], 35)}”)"
    if antes:
        return maximo, f"Há um aviso (linha {max(antes) + 1}) antes do {passo}, que pode apagar, parar ou sobrescrever algo."
    if marcas:
        return 0, f"O aviso (linha {min(marcas) + 1}) vem depois do {passo}, que já é perigoso: o aviso tem que vir ANTES do passo."
    return 0, (f"O {passo} pode apagar, parar ou sobrescrever algo e não há aviso antes dele. Escreva antes: “Atenção: ...” ou uma seção “Avisos de risco”, "
               "dizendo o risco e como evitar.")


# Post-mortem
def _confere_resumo(d, maximo):
    if "resumo" not in d.secoes:
        return 0, "Não achei a seção “Resumo”: escreva em 2 frases o que aconteceu e qual foi o impacto."
    texto = d.texto_do("resumo")
    frases = _frases(texto)
    if 2 <= len(frases) <= 3 and len(texto.split()) <= 90:
        return maximo, f"O resumo tem {len(frases)} frases curtas: quem não participou do incidente entende o que houve."
    if not frases:
        return 0, "O resumo está vazio. Escreva 2 frases: o que aconteceu e qual foi o impacto."
    if len(frases) == 1:
        return 0, "O resumo tem só 1 frase. Escreva 2: o que aconteceu e qual foi o impacto."
    return 0, f"O resumo tem {_plural(len(frases), 'frase', 'frases')} e {len(texto.split())} palavras: resuma em 2 frases (o que aconteceu e o impacto) e deixe o resto para as outras seções."


def _confere_horarios(d, maximo):
    achados = {re.sub(r"^(\d):", r"0\1:", m.group(0).replace("h", ":")) for m in _HORARIO.finditer(_plano(d.texto_do("tempo")) if "tempo" in d.secoes else d.plano)}
    onde = "na linha do tempo" if "tempo" in d.secoes else "no texto (não achei a seção “Linha do tempo”)"
    n = len(achados)
    if n >= 4:
        return maximo, f"Achei {n} horários diferentes (HH:MM) {onde}: dá para ver quanto tempo cada etapa levou."
    pontos = maximo * 6 // 10 if n >= 2 else maximo * 3 // 10 if n == 1 else 0
    achei = f"Achei só {_plural(n, 'horário', 'horários')}" if n else "Não achei nenhum horário"
    return pontos, (f"{achei} (HH:MM) {onde}. A linha do tempo precisa de pelo menos 4: quando começou, quando foi percebido, "
                    "o que foi feito e quando acabou, cada um com o horário (ex.: 14:05).")


def _confere_causa(d, maximo):
    if "causa" not in d.secoes:
        return 0, "Não achei a seção “Causa raiz”: pergunte “por quê?” cinco vezes, falando do processo e do sistema."
    plano = _plano(d.texto_do("causa"))
    if len(plano.split()) <= VAZIA_ATE:
        return 0, "A seção “Causa raiz” está sem texto. Pergunte “por quê?” até chegar a algo que o processo ou o sistema permitiu."
    porques = sum(bool(_POR_QUE.match(_plano(_ENFEITE.sub("", t.strip())))) and len(re.findall(r"\w+", t)) >= 5 for _, t in d.corpo("causa"))  # Só “Por que?” sem resposta não conta
    pontos = maximo if porques >= 5 else maximo * 8 // 10 if porques >= 3 else maximo // 2 if porques else maximo * 3 // 10 if _CAUSA_FRASE.search(plano) else 0
    mensagem = (f"Achei {_plural(porques, 'pergunta', 'perguntas') if porques else 'nenhuma pergunta'} “por que” com resposta na causa raiz." + (" Isso é o ideal (5 porquês)." if porques >= 5 else
                " O ideal é chegar a 5 porquês: cada resposta vira a pergunta seguinte, até chegar ao processo ou ao sistema."))
    if re.search(r"\b(?:erro|falha)\s+humano\b", d.plano):
        pontos = max(0, pontos - maximo * 3 // 10)
        mensagem += " “Erro humano” não é causa raiz: pergunte por que o processo deixou o erro acontecer (faltou aviso, teste, revisão ou automação?)."
    if not _PROCESSO.search(plano):
        mensagem += " Fale do processo e do sistema (o alerta, o procedimento, a configuração), não de pessoas."
    return pontos, mensagem


def _confere_acoes(d, maximo):
    if "acoes" not in d.secoes:
        return 0, "Não achei a seção “Ações corretivas”: cada ação precisa de um dono (a função, não o nome) e de um prazo (data)."
    acoes = _acoes(d.corpo("acoes"))
    if not acoes:
        return 0, "A seção “Ações corretivas” está sem texto. Escreva o que vai mudar, com dono (a função) e prazo (data) em cada ação."
    plano = [_plano(a) for a in acoes]
    com_dono = [bool(_DONO.search(p) or ("|" in p and _FUNCAO.search(p))) for p in plano]  # Em tabela (| ação | função | data |) não há rótulo "Dono:"
    com_prazo = [bool(_PRAZO.search(p)) for p in plano]
    completas = sum(a and b for a, b in zip(com_dono, com_prazo))
    pontos = maximo if completas == len(acoes) else maximo * 8 // 10 if completas else maximo * 4 // 10 if any(com_dono) or any(com_prazo) else 0
    mensagem = f"{completas} de {_plural(len(acoes), 'ação', 'ações')} com dono e prazo."
    sem_dono, sem_prazo = [i for i, v in enumerate(com_dono, 1) if not v], [i for i, v in enumerate(com_prazo, 1) if not v]
    if sem_dono:
        mensagem += f" Sem dono na ação {_lista([str(i) for i in sem_dono[:6]])}: diga a função (ex.: Gerente de Redes)."
    if sem_prazo:
        mensagem += f" Sem prazo na ação {_lista([str(i) for i in sem_prazo[:6]])}: diga a data (ex.: 20/11/2026)."
    nomes = [d.trecho(m, 1) for m in _NOME_NO_DONO.finditer(d.sem_acento) if m[1].lower() not in _NAO_E_PESSOA and not _FUNCAO.fullmatch(m[1].lower())]
    if nomes:
        mensagem += f" “Dono: {nomes[0]}” parece o nome de uma pessoa: prefira a função, que não muda quando a pessoa sai."
    return pontos, mensagem


def _confere_culpa(d, maximo):
    mascarado = _SEM_CULPA.sub(lambda m: " " * len(m.group(0)), d.plano)  # “Sem culpados” é o que se quer: não conta
    achadas = [(d.trecho(m), "fale do fato e do processo, não de quem errou: pergunte o que o processo ou o sistema permitiu.", True) for m in _CULPA_DURA.finditer(mascarado)]
    for m in _CULPA_CARGO.finditer(mascarado):
        achadas.append((d.trecho(m), "aponta uma pessoa pelo cargo: descreva o que aconteceu e o que no processo deixou acontecer.", False))
    for m in _CULPA_NOME.finditer(d.sem_acento):
        nome = m.group(1) or m.group(2)
        if nome.lower() not in _NAO_E_PESSOA and not re.search(r"\b" + nome.lower() + r"\b", d.sem_acento):  # Palavra que também aparece em minúscula é coisa, não gente
            achadas.append((d.trecho(m),
                            "parece apontar uma pessoa. Se for o nome de um sistema, ignore; se for uma pessoa, conte o fato sem o nome e ache o que no processo deixou acontecer.", False))
    if not achadas and d.pouco:
        return 0, _pouco_texto(d)
    if not achadas:
        return maximo, ("Não achei linguagem de culpa. O app só reconhece algumas formas (“culpa”, “negligência”, “erro do <nome>”, “falha do técnico”...): leia o texto e "
                        "troque o “quem” pelo “o quê”.")
    duras = sum(1 for _, _, dura in achadas if dura)
    detalhes = "\n".join(f"  • “{_curto(trecho, 50)}”: {dica}" for trecho, dica, _ in achadas[:5])
    return max(0, maximo - maximo * duras - maximo // 2 * (len(achadas) - duras)), f"Achei {_plural(len(achadas), 'trecho', 'trechos')} com cara de culpa:\n{detalhes}"


_REGRAS = {"secoes": _confere_secoes, "tamanho": _confere_tamanho, "vagas": _confere_vagas, "segredos": _confere_segredos, "concreto": _confere_concreto,
           "resolveu": _confere_resolveu, "escalar": _confere_escalar, "dono": _confere_dono, "titulo": _confere_titulo, "passos": _confere_passos, "verbos": _confere_verbos,
           "resultado": _confere_resultado, "aviso": _confere_aviso, "resumo": _confere_resumo, "horarios": _confere_horarios, "causa": _confere_causa,
           "acoes": _confere_acoes, "culpa": _confere_culpa}


# --- Conferir e a nota ---
def conferir(situacao_id, texto):
    """Confere o documento da situação, sem IA e sem gravar nada: de 8 a 9 itens com ✔ ou ✘, a nota de 0 a 100 e a conta dela. Nada escrito (ou algo que não é texto):
    ErroDocumento. Situação que não existe: ValueError. Com senha, chave ou token escritos, a nota não passa de TETO_COM_SEGREDO."""
    s = situacao(situacao_id)
    if not limpar_texto(texto):
        raise ErroDocumento("Escreva (ou cole) o documento antes de conferir.")
    d = _Doc(s, texto)
    itens = []
    for chave, nome, maximo in ITENS[s.tipo]:
        pontos, mensagem = _REGRAS[chave](d, maximo)
        itens.append(Item(chave, nome, pontos, maximo, pontos == maximo, mensagem))
    soma = sum(i.pontos for i in itens)
    segredo = bool(d.segredos)
    nota = min(soma, TETO_COM_SEGREDO) if segredo else soma
    conta = "Conta da nota: " + " + ".join(f"{i.nome} {i.pontos}/{i.maximo}" for i in itens) + f" = {soma} de 100."
    if segredo and soma > nota:
        conta += f" Como há senha, chave ou token escritos, a nota fica limitada a {TETO_COM_SEGREDO}."
    return Conferido(s, tuple(itens), nota, conta, segredo)


def cabecalho_do_item(item):
    return f"{'✔' if item.ok else '✘'} {item.nome} ({item.pontos} de {item.maximo})"


def linha_do_item(item):
    return f"{cabecalho_do_item(item)}: {item.mensagem}"


def veredito(nota, segredo=False):
    if segredo:
        return "Tire a senha, a chave ou o token do texto antes de usar este documento: com segredo escrito a nota não passa de " + str(TETO_COM_SEGREDO) + "."
    if nota >= 90:
        return "Documento excelente: quem ler com pressa consegue agir."
    if nota >= BOA:
        return "Bom documento: falta pouco."
    if nota >= 60:
        return "Dá para melhorar: veja os itens com ✘."
    return "Ainda faltam coisas importantes: veja os itens com ✘ e compare com o modelo."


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
