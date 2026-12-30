# AutoCandidato 📨

Aplicativo desktop em Python que **automatiza e acompanha candidaturas a vagas de emprego**. Ele lê a vaga (imagem, texto ou mensagem do WhatsApp), usa **IA (Google Gemini, gratuito, ou Claude, da Anthropic)** para extrair os dados, mede a **compatibilidade com o seu currículo**, escreve uma **carta sob medida** e envia o currículo por e-mail. Depois, **lê a caixa de entrada** para detectar respostas (entrevista, recusa, proposta) e lembra de fazer **follow-up** quando a empresa não responde.

> Projeto pessoal criado para organizar e agilizar minha própria busca de emprego.

**Para ver sem configurar nada:** `python main_app.py --demo` abre o app numa pasta temporária, com dados fictícios e sem acesso à internet. Nenhuma conta sua é usada e nada é enviado.

**Para só usar, sem programar:** baixe o `AutoCandidato-Setup-<versão>.exe` em [Releases](../../releases/latest), abra e clique em *Avançar* até *Concluir*. Ele instala só para você, sem pedir administrador, e cria o atalho no Menu Iniciar. Como o instalador ainda não tem assinatura digital, o Windows pode mostrar "O Windows protegeu o computador": clique em *Mais informações* e em *Executar assim mesmo*. Depois, siga a [Configuração](#configuração). As suas candidaturas, conversas e senhas ficam só no seu computador; o que vai para a IA está em **Privacidade**, mais abaixo. Quando sair uma versão nova, o app avisa e mostra o botão *Atualizar agora*: ele baixa o instalador novo do GitHub, confere, fecha, instala por cima e abre de novo, e os dados continuam (de uma versão anterior à 5.0.23, instale a nova uma vez pelo instalador, por cima).

## 🧭 O problema e o fluxo

Procurar emprego é repetir o mesmo trabalho centenas de vezes: ler o anúncio, achar o contato, adaptar a mensagem, anexar o currículo, lembrar de quem respondeu. As vagas chegam por WhatsApp, por sites e por e-mail, e a resposta do recrutador pode vir por qualquer canal. O AutoCandidato junta tudo num funil só, faz o trabalho repetitivo e deixa as decisões com você.

```mermaid
flowchart LR
    A[WhatsApp, sites e alertas por e-mail] --> B[Leitura: IA ou regras locais]
    B --> C[Prazo, condições, distância e nota]
    C --> D{Decisão}
    D -->|Tem contato| E[Fila com limites e conferência]
    D -->|Só link ou endereço| F[Tarefa para você]
    D -->|Duvidosa| G[Espera a sua revisão]
    E --> H[Envio por e-mail ou WhatsApp]
    F --> I[Funil de candidaturas]
    H --> I
    I --> J[Respostas, entrevistas e propostas]
```

![Funil de candidaturas (modo escuro)](docs/tela_candidaturas_escuro.png)

<details>
<summary>Modo claro</summary>

![Funil de candidaturas (modo claro)](docs/tela_candidaturas_claro.png)
</details>

## ✨ Funcionalidades

**O que fazer hoje**
- **Fila de próximas ações** na página Início: entrevistas para confirmar, respostas de recrutadores, agradecimentos depois da entrevista, inscrições, entregas de currículo, vagas perto do prazo, vagas para conferir e erros de envio, das mais urgentes para as outras. Cada linha abre o que precisa ser feito, e pode ser marcada como feita ou adiada para amanhã.
- **Primeiros passos**: até sair o primeiro currículo, a fila mostra o que falta para o app começar (a chave grátis da IA e o perfil com
  o Gmail e o currículo) e, com tudo pronto, "Mandar o primeiro currículo".
- **Respostas sugeridas ao recrutador**: o app escolhe até três respostas pelo que ele perguntou (entrevista, pretensão salarial, disponibilidade, documentos, endereço), usando os modelos que você edita. Num convite de entrevista, *Confirmar presença*, *Pedir outro horário* e *Não vou participar* (a recusa educada, que cancela a entrevista e os lembretes dela) já vêm com o dia e a hora. Você ajusta o texto e manda pelo app (na mesma conversa do e-mail ou pela fila do WhatsApp), ou copia e abre o WhatsApp ou o Gmail.
- **Robô de respostas (IA)**: quando um recrutador responde, por e-mail ou pelo WhatsApp, a IA escreve a resposta só com os seus dados e o currículo, e ela aparece primeiro no *Responder recrutador*. Com a chave **Enviar sozinho** ligada (vem desligada), o simples sai sem clique: cumprimento, pergunta que os seus dados respondem, pedido de currículo (vai com o PDF), recusa e a resposta de espera de um convite ("tenho interesse, vou confirmar o horário"). Horário, proposta, documentos e o que os seus dados não respondem esperam você, com a resposta pronta no celular. Número, link ou e-mail que não está nos seus dados e palavras de quem confirma ou aceita seguram a resposta. São no máximo 3 respostas sozinho por conversa e 15 por dia, mensagem de mais de 12 horas (o app estava fechado) espera você, e o robô só fala com quem recebeu um currículo seu pelo app.
- **Roteiro do áudio de 1 minuto e nota do convite do LinkedIn**: quando o recrutador pede "um áudio se apresentando", o botão 🎙 escreve o roteiro (120 a 150 palavras, com as partes marcadas) só com os seus dados e o currículo; o botão 💼 escreve a nota do convite de conexão (até 280 caracteres). Você grava e manda: o app só escreve.
- **Diário da busca** (Ferramentas): tudo numa linha do tempo, da mais nova para a mais antiga: currículos enviados, respostas, entrevistas, follow-ups, respostas mandadas, posts publicados e as suas anotações, com busca por palavra.
- **Recrutador de outro número**: o currículo foi por e-mail e a recrutadora chama no WhatsApp? O app guarda os celulares do anúncio e da assinatura dos e-mails do recrutador, e essas conversas contam como resposta. Conversa de número desconhecido cuja prévia cita o seu nome, a empresa ou o cargo vira **Recrutador novo?** em O que fazer hoje: o app lê só a prévia da lista, sem abrir a conversa, e você diz de qual vaga é. Vale também para e-mail de quem não recebeu o currículo, menos boletins e listas de e-mail.
- **Quem escreveu?**: cada mensagem do WhatsApp é julgada por vários sinais juntos (o texto que o app mandou, o seu nome, os tiques de entrega, o lado da tela e a marca invisível das suas mensagens). Quando eles não concordam, a mensagem não vira resposta e o robô não responde: você decide.
- **Áudio e ligação perdida**: recrutador que manda áudio ou liga vira **Retornar contato**, no topo de O que fazer hoje, com aviso no celular.
- **Golpe da vaga, também nas respostas**: anúncio que cobra taxa, pede senha ou código, promete ganho fácil ou leva a seleção para o Telegram não recebe o currículo sozinho; resposta de recrutador com esses sinais fica "Respondeu" com ⚠ Possível golpe, o robô não responde sozinho e chega um aviso.
- **Conferir o contato antes de enviar**: o domínio do e-mail recebe e-mail? (consulta de DNS guardada por 7 dias; sem internet, não bloqueia nada.) O e-mail parece ter erro de digitação ("gmial.com", ou "rn" lido como "m" no cartaz)? O DDD do WhatsApp existe? Contato com dúvida não sai sozinho: espera o seu clique e chega no Telegram. O app só sugere a correção; quem decide é você. PDF do currículo cortado não vai.
- **Agenda no celular e promessas de retorno**: a entrevista confirmada vira um link do Google Agenda já preenchido (no aviso do celular) e um arquivo .ics (pelo Telegram). Quando o recrutador promete retorno ("damos retorno até sexta", "em 5 dias úteis"), a data fica guardada, contando dias úteis e os feriados nacionais e do DF; se nada chegar até o dia útil seguinte, O que fazer hoje sugere um acompanhamento curto, que já vem pronto no Responder.
- **Conversa de volta com quem manda as vagas**: rascunhos que você aprova, em tom informal: "faltou o contato" quando a vaga vem sem e-mail, WhatsApp nem link; o resumo de domingo à noite (o que ela mandou, o que deu resposta) e a boa notícia quando uma vaga dela vira entrevista. Com o número dela nas configurações, sai pelo app com um clique; sem ele, você copia e cola.
- **Horários livres para entrevista**: em Configurações > Vagas > Seus dados, diga os seus horários ("seg a sex 8h às 18h; sáb 8h às 12h"). Quando o recrutador pergunta a disponibilidade, o robô oferece dois horários reais, em dias diferentes, sem feriado e sem bater com outra entrevista (com folga para o trajeto quando é presencial), e a resposta espera o seu clique. Duas entrevistas no mesmo horário viram "Conflito de entrevistas"; no dia, às 7h, vem o resumo com o rascunho de confirmação, que também é a primeira sugestão do Responder.
- **Inscrições pelos e-mails das plataformas**: os e-mails da Gupy, InfoJobs, Catho, Sólides, LinkedIn e outras atualizam a inscrição. "Recebemos sua candidatura" fica na linha do tempo, sem contar como resposta; etapa nova, entrevista ou recusa mudam o funil; inscrição feita direto no site é registrada. O robô nunca responde esses e-mails.
- **Quem eu conheço lá? (indicações)**: em Ferramentas > Minha rede, importe o arquivo de conexões do LinkedIn (Connections.csv) ou cadastre quem você conhece. Vaga de uma empresa onde você conhece alguém vira "Pedir indicação", com uma mensagem curta pronta (sem IA) e no máximo um pedido por pessoa a cada 30 dias. A sua rede nunca vai para a IA.
- **Vaga pelo celular**: encaminhe para o seu bot do Telegram o texto ou a foto do cartaz de uma vaga que você viu: ele lê e cuida do envio, com as mesmas regras das vagas da Rainha, e responde o que fez. Em casa, sem Telegram: Ferramentas > 📱 Página do celular liga uma página no Wi-Fi de casa (endereço e código de 6 números no app; só aparelhos da rede de casa, cookie SameSite, 5 erros travam por 15 minutos, 30 vagas por hora).
- **Laboratório**: teste A/B das legendas do WhatsApp (sorteio equilibrado, resultado bayesiano e "promover a vencedora"), supervisor de tarefas (quem está ativo, lento ou parado; ele só observa), auditor do ambiente (pacotes com partes compiladas, o que falta no requirements.txt), "Por que esta decisão?" em Ver vaga (a decisão da hora e a de agora, critério por critério, sem enviar nada nem chamar a IA) e relatórios: dependência da IA, erros conhecidos do log, simulação da fila, comparação entre versões, ferramentas pouco usadas, o dia em linha do tempo e os recursos em ensaio.
- **Colar no formulário pelo atalho**: no site da vaga (Gupy, Catho, Google Forms), clique no campo e aperte **Ctrl+Alt+Shift+D**: o app cola ali o próximo dado seu (Nome, depois E-mail, Telefone, Onde moro...), e a barra de inscrição mostra qual vem agora, com ◀ ▶ para escolher. **Ctrl+Alt+Shift+R** cola a resposta da pergunta que você copiou (do modo inscrição: resposta salva, os seus dados ou a IA), e só se a mesma janela continuar na frente quando ela ficar pronta. O site vê um Ctrl+V comum: o app nunca aperta Enter, nunca clica em Enviar e nunca preenche sozinho. Opcional: Nome, Tab, E-mail, Tab, Telefone de uma vez.
- **Vaga por áudio vira texto**: encaminhe o áudio para o bot do Telegram ou escolha o arquivo em Analisar vaga > Arquivo / OCR: o Gemini (grátis) transcreve, e o texto segue como as vagas escritas. Áudio na conversa das vagas do WhatsApp vira texto quando a página já tem o arquivo; o app nunca aperta o play (quem mandou veria como ouvido), então sem o arquivo aparece um aviso no canto da tela (no máximo um a cada 30 minutos). Vaga que veio de áudio sempre espera você conferir o contato, e há um teto de 20 transcrições por dia.
- **Motor e guardião**: o menu do ícone ao lado do relógio mostra o que o motor está fazendo (WhatsApp, pausa dos envios, a última e a próxima verificação, os atalhos ligados) e tem Verificar agora, Pausar os envios do WhatsApp por 2 horas e Retomar; no Telegram, /estado. O guardião, um processo pequeno e separado, abre o app de novo, no ícone, se ele fechar de repente: nunca quando você fechou pelo Sair, nem com o Windows desligando, nem mais de 3 vezes por hora. Se o app e o guardião forem fechados juntos (por outro programa ou pelo Gerenciador de Tarefas), uma tarefa do Windows confere de 30 em 30 minutos e abre o app de novo, mas nunca depois do seu Sair.
- **Motor em processo separado (opcional, desligado)**: em Configurações > Geral, a leitura do Gmail e dos sites de vagas passa a rodar num segundo processo do app, com prioridade baixa (não atrapalha o jogo) e ligado à janela por um cano. Se ele travar ou cair, a janela continua e abre outro no ciclo seguinte; caindo duas vezes seguidas, o app volta sozinho ao jeito de sempre. O WhatsApp, o Chrome, o Telegram e a página do celular continuam na janela: a vaga que o motor mandaria pelo WhatsApp fica agendada e a janela a libera no minuto seguinte. O menu do ícone passa a dizer "Gmail e sites (motor separado)".
- **Aba Novas funções e lupa de pesquisa**: o item *✨ Novas funções* do menu lista todas as funções do app (as novas, marcadas com "Novo na 5.0.x", e as que já existiam), cada uma com o que faz e um botão: *Abrir* abre a janela, *Configurar* leva direto à aba certa das Configurações e *Ir para a página* troca de página. A lupa 🔎 no topo de todas as páginas acha qualquer função pelo começo do nome ("trei", "radar", "celular"), sem acento e sem maiúscula, e Enter abre a primeira; escrever "novo" mostra só o que chegou nas últimas versões. As outras Ferramentas, as páginas do menu e as abas das Configurações entram sozinhas na lista. Em cada versão nova, o item do menu mostra "• novo" até você abrir a aba.
- **Plano de estudos da semana (TI)**: em *✨ Novas funções*, *📅 Plano de estudos da semana* monta 7 dias de tarefas curtas (até 30 minutos por dia): os cartões do Treino técnico que vencem hoje, os próximos passos da Trilha de carreira e as tecnologias do Radar que o seu currículo não cita, com o link de busca de curso grátis. Você marca o que fez e vê a barra da semana e os dias seguidos. Sem IA e sem internet; o plano e as marcas ficam só no banco deste computador.
- **Faixa salarial por cargo (TI)**: em *✨ Novas funções*, *💵 Faixa salarial por cargo (TI)* mostra, para cada tipo de cargo de TI (suporte, infraestrutura, desenvolvimento, dados, segurança), o menor, a mediana e o maior salário mensal escrito nos anúncios que o app leu nos últimos 90 dias, e copia a pretensão sugerida (a mediana do cargo escolhido). Estágio e jovem aprendiz ficam de fora; com menos de 5 anúncios o número aparece como fraco. Não é o mercado todo, só o que o app leu.
- **Revisor do perfil do LinkedIn (TI)**: em *✨ Novas funções*, *🔍 Revisar meu perfil do LinkedIn*: você cola o título e o texto Sobre e o app confere, neste computador, 8 pontos (tamanho do título, cargo, 2 ou 3 tecnologias, tamanho do Sobre, frases que não provam nada, números ou resultados, o que você procura e um jeito de contato), com ✔ ou ✘ e uma dica em cada, dá uma nota de 0 a 100 e lista as tecnologias que as vagas de TI lidas pelo app pedem e o seu texto não cita (só como ideia: o app nunca decide o que você sabe). A IA só sugere se você clicar em *Pedir sugestões à IA* (recebe só os dois textos, com e-mails e telefones escondidos), e a sugestão que inventa número, experiência ou tecnologia é descartada. Nada é postado nem guardado.
- **Praticar SQL (TI)**: em *✨ Novas funções*, *🗃 Praticar SQL* traz 15 exercícios de consulta (iniciante, intermediário e avançado) para o teste técnico de vaga de TI. Você escreve o SELECT, vê a tabela que ele devolve e o app confere com a resposta certa (o resultado é comparado, não o texto), com dica e a solução quando você pedir. O banco dos exercícios (setores, técnicos, equipamentos e chamados, tudo inventado) é criado na memória a cada uso e nunca é o banco do app; a consulta só lê (qualquer escrita é recusada), para em 2 segundos e mostra no máximo 200 linhas. O que você resolveu fica só neste computador. Sem IA e sem internet.
- **Cenários de suporte (TI)**: em *✨ Novas funções*, *🎧 Cenários de suporte* treina a entrevista de help desk (N1 e N2) com 12 situações do dia a dia. Em cada uma você escolhe, em 3 passos, o que faria, vê na hora o porquê de cada opção e, no fim, a sequência ideal e uma frase para contar na entrevista. A melhor nota de cada cenário fica só neste computador. Sem IA e sem internet.
- **Inglês para TI**: em *✨ Novas funções*, *🌐 Inglês para TI* tem cartões de vocabulário técnico (101 termos, com os falsos cognatos avisados) e 16 perguntas de entrevista em inglês, com a tradução, um esqueleto de resposta para você completar com a sua história (o app nunca inventa experiência) e uma dica. Até 10 cartões por dia: o que você erra volta hoje e o que acerta volta em 1, 3, 7 e 14 dias. O que você escreve no esqueleto não é guardado. Sem IA e sem internet.
- **Calculadora de redes (TI)**: em *✨ Novas funções*, *🧮 Calculadora de redes e sub-redes* calcula, a partir de um endereço com máscara (192.168.10.37/26), a rede, o broadcast, o primeiro e o último host, os hosts úteis, a máscara curinga e a conta em binário; divide um bloco em sub-redes iguais ou uma para cada setor (VLSM), com a tabela pronta para copiar; e treina com exercícios sorteados e a conta passo a passo, para a prova técnica de suporte e infraestrutura. Só o placar do treino fica guardado. Sem IA e sem internet.
- **Cola de comandos de TI**: em *✨ Novas funções*, *📋 Cola de comandos de TI* reúne 124 comandos de Windows, Linux, Git, redes e banco de dados, cada um com o que faz, um exemplo com dados inventados e, nos que apagam, reiniciam ou derrubam a rede, um aviso de cuidado. Busque sem acento, copie o comando ou o exemplo e treine com 4 opções por pergunta (o que você erra volta na mesma sessão). O app só mostra e copia: nunca executa nada. Sem IA e sem internet.
- **Preparar meu GitHub**: em *✨ Novas funções*, *🐙 Preparar meu GitHub* traz um checklist de 14 itens (perfil, projetos, código e extras) para deixar o seu GitHub pronto para o recrutador, cada um com o porquê e um jeito simples de fazer, e uma nota de 0 a 100. A aba *Gerar README* monta o README.md de um projeto com o que você escrever ou já cadastrou em *Meus projetos* e deixa [preencha] no que faltar: o app nunca inventa tecnologia. O app não entra no seu GitHub e as marcas ficam só neste computador.
- **Importar do GitHub**: em *✨ Novas funções*, *📥 Importar do GitHub* (e o botão *Importar do GitHub* dentro de *Meus projetos*) traz os seus repositórios **públicos** do GitHub para o *Meus projetos*: você escreve o seu usuário, o app lista os repositórios e você marca os que viram projetos (nome, linguagem e assuntos como tecnologias, descrição e link). O app só lê o que qualquer pessoa vê, sem login, sem senha e sem chave; repositório privado não aparece. Vêm desmarcados as cópias de outros repositórios, os vazios, os arquivados, o repositório do seu perfil, os que já estão cadastrados e os de nome que pode assustar quem recruta; dos que sobram, só os 6 mais recentes vêm marcados (um portfólio mostra de 3 a 6). O que vem do GitHub é tratado como texto de estranho (sem caracteres de controle, tamanho cortado) e o link do projeto é montado pelo app. Nada é publicado e nada é apagado. Também no celular.
- **Meu site de portfólio**: em *✨ Novas funções*, *🌐 Meu site de portfólio* monta a página do seu portfólio (um arquivo `index.html`) com os projetos de *Meus projetos* e o que você escrever sobre você (nome, cargo, resumo, e-mail, LinkedIn, GitHub e foto). Você escolhe quais projetos entram, vê como fica no navegador e grava numa pasta; se a pasta já tem um `index.html` que o app não fez, ele só troca com a sua confirmação e guarda o antigo como `index.antigo.html`. Só entra o que está cadastrado (o que faltar vira aviso), todo texto sai com escape de HTML, os links só abrem em http ou https e a página não puxa nada da internet (nem fonte, nem script), no tema claro ou escuro. O app não publica nada: mostra o passo a passo para o GitHub Pages ou o Netlify Drop. Sem IA e sem internet; o que você escreve fica só neste computador e some no *Apagar meus dados*. Também no celular (a página é gerada no PC).
- **Aviso por palavra-chave**: em *✨ Novas funções*, *🔔 Aviso por palavra-chave* guarda as suas regras (uma por linha ou por vírgula; “suporte + brasília” exige as duas palavras na mesma vaga) e, quando uma vaga nova lida pelos sites, pelas newsletters, pelas agências ou pelos alertas do LinkedIn trouxer alguma, o aviso vai para o celular na hora (e-mail ou Telegram, no máximo 10 por dia), sem esperar a prioridade da vaga. A palavra vale inteira (“sql” não pega “mysql”) e acento e maiúscula não importam. Dá para colar o texto de um anúncio e ver se avisaria, e há a lista dos últimos avisos. O app só avisa: nunca se inscreve por você. Também no celular.
- **Perguntas para o recrutador e sinais de alerta**: em *✨ Novas funções*, *🙋 Perguntas para o recrutador* ajuda no fim da entrevista (“você tem alguma pergunta?”). Escolha o tipo de vaga de TI (suporte, infraestrutura, desenvolvimento, dados, segurança ou nuvem) e marque, em *Quero perguntar*, até 8 perguntas em 5 grupos, cada uma com o porquê e como é uma boa resposta; na outra aba, marque em *Percebi isto* os sinais de alerta que notou (o que podem significar e como perguntar sem soar mal) e veja a orientação conforme a quantidade de sinais. Dá para copiar o roteiro e os sinais. É um guia geral escrito no app, sem IA e sem internet: não consulta a empresa nem a lei, e sinal de alerta não é prova de nada. Só as caixinhas marcadas ficam guardadas. Também no celular.
- **Documentação de TI**: em *✨ Novas funções*, *📚 Documentação de TI* treina a escrita de um runbook, de um POP (procedimento operacional padrão) e de um post-mortem sem culpados. Escolha uma de 6 situações inventadas (fila de impressão, disco quase cheio, usuário novo, restauração do backup, sistema fora do ar e backup que falhou), escreva o documento e veja na hora, sem IA e sem internet, um ✔ ou ✘ com dica em cada item, a nota de 0 a 100 com a conta e um documento-modelo ao lado do seu, com botão para copiar o modelo em branco. É uma régua simples (seções, comandos, passos, horários, causa raiz, ações com dono e prazo, linguagem de culpa, senha escrita): não sabe se o seu procedimento está tecnicamente certo. Só a melhor nota de cada situação fica guardada; o que você escreve não. Também no celular.
- **Simulado de certificação**: em *✨ Novas funções*, *🏅 Simulado de certificação* é uma prova de treino para as certificações de entrada em TI (CompTIA A+, Network+ e Security+, LPI Linux Essentials, ITIL 4 e Microsoft AZ-900), com 40 questões próprias do app em cada uma. Escolha 10, 20 ou 40 questões, de uma certificação inteira ou de um domínio só, com 1 min 30 s por questão; no fim vêm a nota de 0 a 100, a nota por domínio, o porquê de cada erro, a lista *Revise isto* e o histórico das últimas 10 provas de cada certificação. As questões não são as da prova de verdade e a nota é só uma referência de estudo: a prova oficial muda de versão, então estude pelo guia de objetivos oficial. Sem IA e sem internet; só a nota e o histórico ficam neste computador. No celular: uma questão por tela.
- **Treino de Active Directory e Microsoft 365**: em *✨ Novas funções*, *👥 Treino de Active Directory e Microsoft 365* traz 12 chamados de administração inventados de uma clínica, em 3 níveis (conta bloqueada, esqueci a senha, funcionário novo e desligado, acesso a pasta, unidade de rede, relação de confiança, segundo fator, licença, caixa compartilhada, link suspeito e filial sem entrar). Em cada um você escolhe o próximo passo entre 3 ou 4 opções e vê na hora o porquê; no fim vêm a nota (a melhor de cada situação fica guardada), o procedimento correto, as ferramentas relacionadas e a armadilha mais comum. É um treino sem IA e sem internet, escrito de memória: confira na documentação oficial da Microsoft e nas regras da sua empresa. Também no celular.
- **Fila de chamados: quem atender primeiro?**: em *✨ Novas funções*, *🎯 Fila de chamados: quem atender primeiro?* treina a pergunta de entrevista de help desk “chegaram cinco chamados ao mesmo tempo, por qual você começa?”. São 12 rodadas em 3 níveis, cada uma com 5 chamados inventados de uma clínica: você toca nos chamados na ordem em que os atenderia e o app compara com a ordem que as regras dão (tabela impacto × urgência no estilo do ITIL, segurança sobe um nível, VIP não muda a prioridade, incidente antes de requisição, depois prazo e chegada). Mostra a nota de 0 a 100 pelos pares na ordem certa, a sua ordem ao lado da de referência, o porquê de cada chamado e a armadilha da rodada. Os prazos são inventados para o treino. É um treino sem IA e sem internet; só a melhor nota de cada rodada fica guardada. Também no celular.
- **Praticar terminal Linux**: em *✨ Novas funções*, *🐧 Praticar terminal Linux* é um terminal de treino 100% simulado para quem vai ser testado em vaga de suporte ou infraestrutura (“ache as linhas de erro nesse log”, “deixe o script executável”). Você digita 19 comandos (ls, cd, cat, head, tail, grep, wc, sort, uniq, cut, find, mkdir, touch, cp, mv, rm, chmod, echo e pwd, com pipe e redirecionamento) num sistema de arquivos inventado que existe só na memória, em 20 missões de 4 níveis (navegar, arquivos, texto e administração), com 3 dicas, a solução e de 1 a 3 estrelas por missão (a melhor fica guardada). Nada roda no seu computador: o app nunca executa comando de verdade, e as versões dos comandos são simples, escritas de memória (o comando ajuda mostra o que o treino aceita). Sem IA e sem internet. Também no celular.
- **Mais três funções no celular**: a página do celular (e o app Android) ganhou *🏃 Maratona de inscrições* (as inscrições pelo link, uma a uma: abra o link, inscreva-se no site e toque em Já fiz, Pular ou Não deu; no fim o resumo vai para o diário da busca), *📁 Meus documentos* (a situação de cada arquivo, confirmar a versão nova e tirar da lista; o arquivo e o endereço dele nunca vão para o celular) e *🎤 Treinar entrevista* (escolha a candidatura, responda por escrito ou falando pelo teclado do celular e receba a avaliação; a voz do Windows e o microfone continuam só no PC). O trabalho é feito no PC.
- **Funções de TI no celular**: na página do celular (e no app Android), o botão *🧰 Mais funções de TI* abre as funções do app com o trabalho feito no PC: O que fazer hoje (Feito, Amanhã, Não vou fazer), Treino técnico, Inglês para TI, Praticar SQL, Cenários de suporte, Calculadora de redes, Cola de comandos e o checklist do GitHub. A página também mostra o resumo do dia e o plano de estudos da semana (com as caixinhas de feito), e o Telegram responde `/estudo` e `/feito 1`. O celular só desenha as telas: nada do que você digita sai do seu PC.
- **App Android 5.0.54**: guarda dois endereços do PC (em casa e fora de casa, pelo Tailscale) e abre o que responder; *Compartilhar* uma vaga de qualquer app (texto ou até 5 fotos) manda direto para o PC; segurar o ícone dá os atalhos *Parar tudo por 12 horas* e *Retomar tudo*; tema escuro automático; links de fora (cursos do plano de estudos) abrem no navegador do celular.
- **Laboratórios guiados (homelab)**: em *✨ Novas funções*, *🔬 Laboratórios guiados (homelab)* traz 12 roteiros práticos de TI para fazer em máquinas virtuais no seu computador, do mais fácil ao mais difícil: máquina virtual, SSH, rede com IP fixo, Wireshark, usuários e permissões, site no GitHub Pages, DHCP e DNS, Samba, backup com cron, firewall e fail2ban, scripts em Python e monitoramento. Cada um tem o aviso de segurança, os passos para marcar (com o comando para copiar), o que mostrar no GitHub (nome do repositório, o que enviar e um esqueleto de README) e um jeito de contar na entrevista, sempre só com o que você marcou como feito e com [preencha] no que só você sabe. O app só mostra e copia: nunca baixa nem executa nada; as marcas e o dia da conclusão ficam só no banco deste computador. Os roteiros foram escritos para Ubuntu Server LTS e VirtualBox e não foram testados numa máquina virtual de verdade: confira menus e versões no site oficial. Também no celular, em *🧰 Mais funções de TI*.
- **Simulado de prova técnica de suporte**: em *✨ Novas funções*, *🏁 Simulado de prova técnica* é uma prova de verdade para vagas de suporte N1 e N2: 80 questões de múltipla escolha em 8 áreas (hardware, Windows, Linux, redes, segurança, atendimento, nuvem e banco de dados e scripts), com provas de 10, 20 ou 40 questões, 1 min 30 s por questão e contagem regressiva. No fim mostra a nota de 0 a 100, a nota por área, o porquê de cada erro e uma lista “Revise isto” que aponta onde treinar no próprio app (Cola de comandos, Calculadora de redes, Treino técnico, Cenários de suporte, Praticar SQL). Guarda as últimas 10 provas e a melhor nota no banco deste computador; sem IA e sem internet. As questões foram escritas à mão e revisadas, mas sem uma segunda pessoa da área: se achar alguma errada ou ambígua, avise. No celular, em *🧰 Mais funções de TI*, uma questão por tela (o tempo é medido e mostrado no fim).
- **Primeiros 90 dias no emprego**: em *✨ Novas funções*, *🌱 Primeiros 90 dias no emprego* é um plano de 30-60-90 dias para o seu cargo de TI (suporte, infraestrutura, desenvolvimento, dados ou segurança): 7 itens por fase com caixinhas para marcar, até 3 itens seus por fase, data de início que mostra a fase de hoje e quantos dias faltam, uma resposta de entrevista de 60 a 90 segundos (“o que você faria nos primeiros 90 dias?”) com [preencha] no que só a empresa sabe, o plano em lista para levar ao gestor e 6 perguntas para a primeira semana. O app só guarda as suas marcas e copia os textos; sem IA e sem internet. Os itens são sugestões prudentes (nada de mexer em produção ou pedir acesso sem combinar), escritos sem a revisão de alguém da área: se achar algum estranho, avise. No celular, em *🧰 Mais funções de TI*: cargo, data, caixinhas por fase, itens seus e os textos para copiar.
- **Planejador de certificação**: em *✨ Novas funções*, *🎖 Planejador de certificação* ajuda a se preparar para uma certificação de entrada de TI: CompTIA A+, Network+ e Security+, LPI Linux Essentials, ITIL 4 Foundation, Azure Fundamentals (AZ-900), AWS Cloud Practitioner e o Certificado de Suporte de TI do Google. Você diz a data da prova e as horas por semana, e o app monta o plano semana a semana (as 2 últimas ficam para revisão e simulados), avisa com delicadeza se o tempo não cabe e sugere adiar, e acompanha os tópicos que você marca (no ritmo ou atrasado). Traz também o modelo de “como contar no currículo”, que só diz que você tem a certificação depois de marcar “passei”. O app não traz preço, nota mínima nem endereço de site, e as faixas de horas e os tópicos são estimativas escritas sem consulta ao site oficial: confira o guia de objetivos da versão atual antes de pagar a prova. Sem IA e sem internet. No celular, em *🧰 Mais funções de TI*: escolher, montar o plano, marcar tópicos e “passei”.
- **Decifrar vaga de TI**: em *✨ Novas funções*, *🕵 Decifrar vaga de TI* lê o texto de um anúncio colado (nada é guardado) e mostra o nível provável (júnior, pleno ou sênior) e os anos pedidos, explica em palavras simples as siglas e tecnologias que aparecem (157 no dicionário, de ITIL, SLA e NOC a Docker, Active Directory e Power BI), separa o que é obrigatório do que é desejável, lê contrato, salário, benefícios, jornada e local, aponta sinais de alerta (cobrança de pagamento, PJ disfarçado, vaga faz-tudo, plantão sem adicional, experiência alta para o nível e outros, sempre citando a frase do anúncio e lembrando que é um sinal para perguntar, não uma prova) e monta as perguntas para fazer ao recrutador. Pode comparar com o seu currículo, se você colar o texto dele. Sem IA e sem internet. O dicionário e as regras foram escritos sem a revisão de alguém da área: o nível deduzido só pelos anos é palpite, e uma vaga legítima de empresa pequena pode ser marcada como “faz-tudo”. No celular, em *🧰 Mais funções de TI*: cole o anúncio e veja o resultado em seções, com botões de copiar.
- **Pretensão e contraproposta**: em *✨ Novas funções*, *🏷 Pretensão e contraproposta* monta a resposta para “qual a sua pretensão salarial?” e a contraproposta quando a oferta vem abaixo. Você informa o cargo de TI, o regime (CLT ou PJ), o piso (o menos que aceita), a faixa que viu para o cargo (o botão *Usar a faixa do app* preenche com as vagas que o app leu, quando há pelo menos 5 anúncios) e, se já veio, a proposta e os benefícios dela. O app mostra a conta passo a passo (a faixa para dizer, o número único para formulários, a comparação da proposta com a faixa e a contraproposta) e entrega textos prontos com [preencha] no que só você sabe: formulário, WhatsApp ou e-mail do recrutador, triagem por telefone, entrevista com o gestor, contraproposta, resposta para “quanto você ganha hoje?” e pedido de 24 horas. O piso nunca aparece nos textos, e o salário atual nunca é guardado. Mostra também o que negociar além do salário (certificação paga, home office, sobreaviso, banco de horas e outros). Sem IA e sem internet; as faixas são estimativas do que o app leu, sem conselho jurídico. No celular, em *🧰 Mais funções de TI*: os campos, o resultado e os textos para copiar.
- **Escrever um bom chamado**: em *✨ Novas funções*, *🎫 Escrever um bom chamado* treina o que quem trabalha em suporte é avaliado por escrever. São 10 situações inventadas (impressora, VPN, e-mail no celular, PC lento, acesso a pasta, backup, sistema parado, novo funcionário, Wi-Fi e link suspeito): você escreve o chamado (título, descrição, o que já tentou, impacto e urgência, próximo passo), escolhe o tipo (Incidente ou Requisição) e a prioridade (P1 a P4) e o app confere na hora, com ✔ ou ✘ e uma dica em cada item, aviso das palavras que enfraquecem o chamado (“não funciona”, “urgente!!!”, “como sempre”), nota de 0 a 100 com a conta à vista e o chamado-modelo ao lado do seu. Tem o botão “Copiar modelo em branco” (com [preencha]) para usar em chamados de verdade e uma explicação curta de Incidente, Requisição e Problema e da matriz impacto × urgência, dita como “uma forma comum de organizar”, não como regra oficial. A conferência é uma régua simples que não entende o sentido do texto: pode errar com frases fora do comum. Só a melhor nota de cada situação fica guardada; o que você escreve não. No celular, em *🧰 Mais funções de TI*: a lista, o relato, os campos e o resultado na mesma tela.
- **Explique em 20 segundos**: em *✨ Novas funções*, *🗣 Explique em 20 segundos* treina o que mais trava em entrevista de TI: explicar um conceito com palavras simples. São 40 conceitos em 5 áreas (Redes, Sistemas, Nuvem e infraestrutura, Segurança, Atendimento e dados: DNS, RAID, VPN, SLA, Git...). Você escreve a sua explicação e o app confere sem IA e sem internet: ideias-chave, tamanho (de 30 a 60 palavras, uns 20 segundos de fala), se começa dizendo o que a coisa é, siglas explicadas, analogia e muletas de fala (“tipo”, “né”, “basicamente”), com a nota de 0 a 100 e a conta à vista. Só depois de conferir o app mostra a explicação-modelo, a analogia, a pergunta que o entrevistador costuma fazer em seguida (com a resposta) e o erro mais comum. A lista mostra primeiro o que tem nota baixa e o que você ainda não tentou. Só a melhor nota, as tentativas e a data ficam guardadas: o que você escreve não. A conferência olha palavras e não entende o sentido, e o conteúdo dos conceitos foi escrito de memória, sem fontes oficiais. No celular, em *🧰 Mais funções de TI*: a lista por área, o campo para escrever e o resultado na mesma tela.
- **Calculadoras de infraestrutura**: em *✨ Novas funções*, *💽 Calculadoras de infraestrutura* reúne seis contas do dia a dia de suporte e infraestrutura, cada uma com a conta passo a passo, uma frase pronta para a entrevista e as premissas: tempo para copiar um arquivo num link (bits × bytes, com a eficiência do link), capacidade de RAID 0, 1, 5, 6 e 10 (e quantos discos podem falhar), janela de backup (completo, incremental e o espaço para N dias), disponibilidade e SLA (porcentagem para minutos fora do ar, o contrário, e peças em série e em paralelo), autonomia de nobreak (ordem de grandeza) e conversor de unidades (KB × KiB: por que o disco de 1 TB aparece com 931 GiB no Windows). Aceita números como 1.500,5 ou 1500.5. Só aritmética exata: sem IA, sem internet e sem guardar nada; as premissas (80% de eficiência do link, mês de 30 dias, fator de potência 0,7 e outras) são palpites comuns, escritos sem consulta a fontes. No celular, em *🧰 Mais funções de TI*: a lista, os campos e o resultado com a conta.
- **Analisar e-mail suspeito**: em *✨ Novas funções*, *🎣 Analisar e-mail suspeito* lê o e-mail que você colar (com o cabeçalho) e mostra os sinais de golpe por gravidade, cada um com a linha que o causou: remetente (“Responder para” de outro domínio, nome de marca em endereço de outro site, domínio parecido), autenticação (SPF, DKIM e DMARC), caminho do e-mail (os saltos Received e o IP de origem), links (texto diferente do destino, encurtador, IP, subdomínio enganoso; mostrados desarmados, como hxxps://exemplo[.]com), anexos (.exe, dupla extensão, macro) e o texto (pressa, ameaça, pedido de senha ou de pagamento por uma vaga). Dá um parecer cauteloso em três níveis, que nunca diz que o e-mail é seguro, e mostra o que fazer agora (com caixinhas), um relatório para copiar para o time de segurança e uma resposta de entrevista de 3 frases para “o que você faz ao receber um phishing?”. Traz 6 e-mails de exemplo inventados, com gabarito. Só a biblioteca padrão, sem IA e sem internet: nenhum link é aberto, nenhum IP é consultado e o texto colado não é guardado. As regras são pistas simples, com listas pequenas de marcas e de encurtadores: podem dar alarme falso e deixar passar golpe bem feito. No celular, em *🧰 Mais funções de TI*: o mesmo fluxo (a tela aceita até 6 mil letras; o PC lê até 200 mil).
- **Diagnóstico passo a passo**: em *✨ Novas funções*, *🌳 Diagnóstico passo a passo* ensina e treina a ordem certa de um diagnóstico de suporte (N1 e N2), a pergunta clássica de entrevista (“o usuário diz que a internet caiu: o que você faz?”). Traz 10 casos do dia a dia (sem internet, computador lento, impressora, senha ou conta bloqueada, e-mail, Wi-Fi, tela azul, programa que não abre, pasta de rede e VPN), cada um uma árvore curta de passos do mais simples ao mais profundo (olhar e perguntar, teste simples, mexer com cuidado, sempre com o OK do usuário). **Explorar**: você escolhe o resultado de cada passo até o fim, que traz a causa provável, o que fazer, o que dizer ao usuário em linguagem simples, o que registrar no chamado e quando escalar para o N2. **Treinar**: uma rodada de 5 sintomas, com 3 opções do que fazer primeiro; aparece ✔ ou ✘ na hora, com o porquê, e um botão de próxima, e no fim a nota e o que revisar. Nenhum passo manda formatar, apagar dados, desligar o antivírus ou pedir a senha do usuário. Os casos são exemplos inventados, escritos de memória e simplificados: cada empresa tem o seu procedimento. Sem IA e sem internet; só a melhor nota fica no banco do app. No celular, em *🧰 Mais funções de TI*: o mesmo fluxo, com o estado nos botões (lá não dá para voltar a uma pergunta já respondida da rodada).
- **Celular com a cara do PC**: a página do celular (e o app Android) tem o menu lateral do PC (Início, Novas funções, Candidaturas, Analisar vaga, Envio manual, WhatsApp, Empresas, Modelos de e-mail, Bloqueados, Histórico, Perfis, Logs e Configurações, com os mesmos nomes e a mesma ordem), barra de baixo, tema Sistema, Claro ou Escuro com as cores do PC, a versão do app no menu, um Início de cartões (estado com as bolinhas, números do dia, entrevistas, o que fazer hoje, estudo) e a lista de funções em grupos como na janela do PC. As páginas que faltavam também existem no celular: WhatsApp e Empresas (só leitura), Histórico de envios, Logs, E-mails bloqueados (bloquear e desbloquear), Perfis de envio (trocar o perfil em uso), Modelos de e-mail (ver, copiar e editar o texto) e o Envio manual. Contatos aparecem escondidos e tudo que muda algo pede o segundo toque. O **Envio manual** é o único que manda e-mail: confere antes (quem está bloqueado ou já recebeu fica de fora), só manda se nada mudou depois da conferência, no máximo 5 e-mails por vez e um envio de cada vez.
- **Comparador CLT × PJ**: em *✨ Novas funções*, *⚖ Comparador CLT × PJ* mostra quanto cobrar como PJ para valer o mesmo que uma oferta CLT (ou o CLT que equivale a uma nota PJ). O CLT conta 12 salários, 13º e 1/3 de férias já sem INSS e IR (as tabelas do salário líquido do app), mais PLR, FGTS e benefícios; o PJ conta as notas do ano menos o imposto, o contador e os gastos que só o PJ tem. As premissas (imposto, contador, meses pagos, gastos) ficam à vista e podem ser mudadas; o app guarda só essas premissas genéricas, nunca o salário digitado. É uma estimativa: confirme com um contador. Também no celular, em *🧰 Mais funções de TI*.
- **Ensaio do pitch de 1 minuto**: em *✨ Novas funções*, *🎙 Ensaio do pitch de 1 minuto* ajuda a preparar o “fale sobre você” da entrevista. Você escreve 4 respostas curtas (quem você é, o que sabe fazer, uma conquista com número e o que busca) e o app monta o texto sem inventar nada (campo vazio vira [preencha]), confere o tamanho e o tempo (130 palavras por minuto), se a conquista tem número, se diz o cargo, as muletas de fala e as frases longas, e dá uma nota de 0 a 100 mostrando a conta. Depois você ensaia com uma contagem regressiva de 60 segundos; o app guarda os últimos 10 tempos e o melhor. Sem IA e sem internet; as 4 respostas e os tempos ficam só no banco deste computador, e o texto que você edita na caixa não é guardado. No celular, em *🧰 Mais funções de TI*, dá para montar, conferir, copiar e salvar (o ensaio com o relógio é no PC).
- **Mais funções no celular (5.0.55)**: o botão *🧰 Mais funções de TI* ganhou Candidaturas (o funil e a lista, com a situação de cada uma e a mudança para Respondeu, Entrevista, Oferta ou Recusado; o contato aparece escondido), Salário líquido, Faixa salarial de TI, Trilha de carreira (com as caixinhas), Radar de tecnologias, Diário da busca (com anotações), Minha busca (o resumo da semana, com botões para copiar o post, o Raio-X e a indicação do app), Salários e benefícios, Feirões e comparecimentos (com o link do mapa) e Post do dia (editar, copiar e abrir no X com o texto pronto; quem toca em Postar é você). São as mesmas regras e os mesmos dados da janela do PC. A lista de funções do celular ganhou uma lupa.
- **Modo inscrição e maratona**: na barra de inscrição, ligue o 🎯 Modo inscrição e copie a pergunta do formulário (Ctrl+C): a resposta fica pronta para colar, vinda de uma resposta sua salva, dos seus dados (pretensão, disponibilidade) ou da IA (só com o anúncio e os seus dados, sem inventar experiência), respeitando o limite de caracteres. Outra versão, Mais curta e Salvar como padrão. O modo avisa que está lendo a área de transferência e desliga sozinho em 30 minutos sem pergunta. A maratona (Ferramentas) passa pelas tarefas de inscrição uma a uma, com cronômetro, e anota o resumo no diário da busca. O clique de enviar o formulário é sempre seu.
- **Treino falado**: no Treinar, "Responder com áudio" transcreve a sua resposta gravada (pelo Gemini grátis), conta os vícios de linguagem ("tipo", "né", "aí") e mede o ritmo. "🔊 Ouvir a pergunta" lê a pergunta com a voz do Windows, e o "🎤 Modo entrevista" faz o ciclo inteiro: lê a pergunta, liga o microfone, transcreve a resposta, avalia e, no "Próxima", lê a seguinte.
- **Ritmo da busca**: Urgente, Equilibrado ou Seletivo com um clique (nota mínima, limite do dia, follow-ups), e "Voltar ao que era". A proteção da conta e as travas de segurança nunca mudam.
- **Fui contratado**: em Ferramentas (ou no Ritmo da busca, "Contratado"). Nada mais sai sozinho (currículo, follow-up, resposta do robô), os envios agendados são cancelados e o app para de procurar vagas novas; as respostas por e-mail continuam entrando no funil, e "Voltar ao que era" liga tudo de novo. No fim, ele sugere indicar o app a quem ainda procura emprego.
- **Envio à prova de queda**: o e-mail fica gravado como "em andamento" (com o Message-ID) até a candidatura ser registrada; se o app cair no meio, ele confere a pasta Enviados antes de mandar de novo. No WhatsApp, o envio que já tinha começado não sai de novo sozinho: fica como "resultado incerto" para você conferir na conversa.
- **Autenticidade da empresa**: CNPJ no anúncio tem os dígitos conferidos e, com a opção ligada, o cadastro público consultado (situação, nome e desde quando existe). CNPJ inválido ou empresa baixada deixa a vaga duvidosa. E-mail do Gmail nunca recusa vaga.
- **Busca rápida, lote presencial e modo bateria**: o Ctrl+F usa o índice de texto do SQLite; Feirões e comparecimentos gera um PDF com o roteiro e uma cópia do currículo por vaga, e abre a rota no Google Maps; no notebook com 20% de bateria ou menos fora da tomada, os sites e o post ficam para depois.
- **Salário líquido e salário dos anúncios**: na proposta e em Comparar propostas, o app estima o líquido com as tabelas de 2026 (INSS, IR com a redução da Lei 15.270/2025 e vale-transporte) e o que sobra depois da passagem. É estimativa, não contabilidade, e PJ fica como "não estimado". Salários e benefícios mostra a mediana do salário escrito nos anúncios por tipo de vaga, com o tamanho da amostra (menos de 5 anúncios: "pouco para comparar").
- **O que mudou desde o anúncio**: ao salvar a proposta, o app compara o anúncio, o que foi dito na entrevista (o seu diário) e a proposta (salário, jornada, contrato, benefícios) e mostra as diferenças para você perguntar antes de aceitar.
- **Entrevistas**: notas de 1 a 5 (comunicação, parte técnica, combinou com a vaga, seu interesse) no diário, com a média em Minha busca, e a aba Objeções com as perguntas difíceis que combinam com a vaga ("você estuda TI, por que esta vaga?") e uma resposta honesta montada dos seus dados.
- **Temperatura da resposta**: cada resposta ganha 🔥 quente, 🟡 média ou ❄️ fria. As quentes sobem em O que fazer hoje e têm o filtro "🔥 Quentes" em Candidaturas.
- **Meus projetos**: cadastre os seus projetos e, em Ver vaga, "Projetos para esta vaga" sugere os que têm o que o anúncio pede, com a apresentação pronta para copiar (só o que você cadastrou).
- **Melhor horário, chance e mercado**: com 3 respostas do mesmo recrutador, a candidatura mostra o horário em que ele costuma responder (e o follow-up pelo WhatsApp espera esse horário); Ver vaga mostra a chance de resposta dos envios parecidos; Minha busca mostra a mudança no mercado e as empresas que contratam sempre.
- **Sem retorno e reengajamento**: candidatura sem resposta há 30 dias passa a "Sem retorno" e sai do que está andando; se o recrutador responder depois, ela volta sozinha. Um canal inteiro em silêncio (8 envios ou mais em duas semanas, nenhuma resposta) vira aviso, porque pode ser e-mail caindo no spam ou WhatsApp desconectado. Depois de 30 dias sem retorno ou de uma recusa, O que fazer hoje sugere uma mensagem curta de reengajamento (até três por dia, uma vez por candidatura), escrita dos seus dados e enviada só com o seu clique.
- **Link da inscrição revisitado**: a cada 2 dias, o app relê a página pública das suas inscrições pelo link e das tarefas de inscrição. Anúncio encerrado entra na linha do tempo (e a tarefa sai da lista); anúncio que mudou depois da sua inscrição mostra o que mudou (salário, contrato, jornada, modalidade, cargo).
- **Provas com prazo**: "faça o teste online até sexta, às 18h" na mensagem do recrutador ou no e-mail da plataforma vira etapa do processo com a data e a linha "Fazer a atividade" em O que fazer hoje. O prazo é lido do texto: a etapa pede para conferir.
- **Inscrição com comprovante**: ao marcar a inscrição pelo link como feita, dá para anotar o protocolo. O e-mail de confirmação da plataforma também vale como comprovante. Sem nenhum dos dois em 2 dias, aparece "Conferir inscrição".
- **De onde veio o contato**: cada vaga guarda se o contato estava no texto dela, no fim da mensagem, na imagem ou na página do link. Numa mensagem com várias vagas, vaga que tem contato próprio mas recebeu o de outra espera você conferir.
- **Proteção da IA**: antes de cada pedido à IA, e-mails, telefones, CPF e o seu nome viram marcas ([EMAIL_1], [TEL_1], [MEU_NOME]) e voltam ao valor real na resposta; e-mail ou telefone que a IA inventar sai da resposta. Com a cota do dia apertando, param primeiro o post e a nota das vagas dos sites; responder recrutador e ler as vagas da Rainha vêm sempre primeiro (Configurações > Inteligência Artificial). Anúncio ou mensagem que tenta dar ordens para a IA ("ignore as instruções") deixa a vaga duvidosa e a resposta do robô esperando você.
- **O que o anúncio e o recrutador pedem**: "currículos somente por e-mail" ou "só pelo WhatsApp" faz o app usar só esse canal. Quando o
  anúncio aceita os dois (e-mail e celular), o currículo vai pelo WhatsApp, que costuma ter mais resposta, se o envio pelo WhatsApp estiver
  ligado; com telefone fixo ou e-mail bloqueado, fica no e-mail. "Não me envie mais mensagens" suspende o contato daquela candidatura: sem follow-up e sem robô.
- **Dados com validade**: a disponibilidade (30 dias), a pretensão salarial (60 dias) e os horários livres (21 dias) vencem. Vencido, o robô não usa o dado sozinho, e O que fazer hoje pergunta se ele continua valendo.
- **Aprovar pelo celular (Telegram)**: com um bot seu do Telegram, a resposta do robô que espera você chega no celular com as últimas mensagens da conversa e os botões **Enviar**, **Editar**, **Depois (2h)** e **Descartar**; a vaga duvidosa chega com **Enviar currículo** e **Recusar**. Para editar, você responde à mensagem do bot com o texto novo. Os comandos /fila, /hoje, /pausar e /retomar mandam no app. Só a sua conversa com o bot é atendida, cada botão leva uma assinatura feita com um segredo que fica no seu PC, e antes de enviar o app confere tudo de novo (a conversa mudou? você já respondeu pelo celular?). Resposta que confirma entrevista ou aceita proposta pede um segundo toque.

**Post do dia no LinkedIn, no X e no Facebook**
- Todo dia o app escolhe uma notícia de TI nos feeds RSS, escreve um rascunho na sua voz e confere o texto: número que não está na notícia, trecho copiado e vivência inventada viram aviso e a IA escreve de novo.
- **Por padrão, quem publica é você.** O robô pode abrir o LinkedIn no Chrome e escrever o post na caixa de publicação, e a pessoa só clica em Publicar. O Contrato do Usuário do LinkedIn (8.2) e os Termos da API (3.1, item 26) proíbem automatizar postagens. Para quem decidir correr esse risco na própria conta, há uma chave, desligada por padrão, que publica sozinha pelo robô no Chrome, com o login da própria pessoa, ou pela API oficial: um post por dia, em horário fixo, só com texto aprovado nas conferências.
- Três caminhos: copiar e colar, agendar a semana no agendador do próprio LinkedIn, ou publicar com um clique pela API oficial (`w_member_social`, opcional).
- **No X, de graça ou pela API oficial.** *Abrir no X* abre a caixa de postar com um resumo de até 280 caracteres (frases inteiras, as hashtags que couberem e o link da notícia), e quem clica em Postar é você. Com o X conectado pela API oficial (*🔗 Conectar o X*: OAuth 2.0 com PKCE, app do tipo *Native App*, sem segredo), *🚀 Postar no X* posta depois da sua confirmação, e uma chave opcional posta o post do dia sozinho, no mesmo horário e com as mesmas conferências do LinkedIn. O X permite publicar pela API e cobra por post dos créditos comprados no console.x.com: em 12/2026, US$ 0,015, ou US$ 0,20 com link. Por isso o texto da API vai sem o link, com o nome da fonte. O token de renovação fica no Gerenciador de Credenciais do Windows.
- **No Facebook, o robô escreve e você publica.** A API do Facebook só publica em Páginas, nunca no perfil pessoal. *🤖 Escrever no Facebook* abre o Facebook numa janela própria do Chrome (perfil `facebook-profile`, com o login que a pessoa faz nela), clica em *No que você está pensando?* e escreve o post. O robô nunca clica em Publicar, não se disfarça e para ao ver uma verificação; se ele não conseguir, o texto vai copiado e o Facebook abre no navegador.

**Depois da resposta**
- **Etapas do processo seletivo** por candidatura, com modelos, datas e funil sincronizado sem voltar atrás.
- **Diário da entrevista:** o que aconteceu, separado do que a IA sugere. As dificuldades anotadas viram perguntas no treino.
- **Comparar propostas** lado a lado, sem nota e sem recomendar: salário maior não quer dizer proposta melhor.

**Decidir melhor**
- **O que está dando resultado:** taxa de resposta por cargo, tipo, canal, região, horário e dia da semana. Grupo com menos de 5 envios fica de fora, porque não prova nada.
- **Aprendizado com as recusas:** motivos, e o que as vagas recusadas pediam que o currículo não tem.
- **Distância até a vaga:** estimativa por região do DF e do Entorno, sem usar o endereço da pessoa nem serviço externo. Vaga longe perde pontos na fila e nunca é descartada.
- **Vaga que volta sempre**, **agências de RH** e **vagas parecidas lado a lado**: o app avisa, e quem une ou separa é você.
- **Revisão pelo teclado:** E envia, D fica para depois, X descarta, Espaço mostra o anúncio.
- **Teste do currículo em PDF:** lê o arquivo como um sistema de recrutamento leria (texto selecionável, seções, contato, caracteres quebrados). Não existe nota universal de ATS, e o app não promete aprovação.
- **Qualidade da mensagem:** tamanho para o canal, saudação, frases feitas e o que a mensagem afirma sem o currículo confirmar. Só sugere: o texto aprovado nunca é trocado.
- **Meus documentos:** certificados e comprovantes com impressão digital do arquivo. O app avisa quando o anúncio pede um deles e nunca anexa sozinho.
- **Feirões e comparecimentos** numa tela só, com aviso no celular na véspera.

**Cuidar do app**
- **Verificação da semana:** banco, cópia de segurança restaurável, geração de PDF, Chrome, IA e perfis. O que estiver errado vira uma linha em O que fazer hoje.
- **Reparo de um clique:** encerra só as janelas do Chrome presas no perfil do app, confere e compacta o banco, apaga temporários antigos e testa as conexões.
- **Levar para outro computador:** o pacote .zip tem manifesto com o hash do banco, e a importação confere tudo antes de mexer em qualquer coisa. Senhas e chaves ficam de fora.
- **Conta de e-mail reserva:** se o Gmail bater o limite, o envio sai por outra conta SMTP.
- **Segundo plano, como a Steam**: fechar a janela no X deixa o app trabalhando no ícone ao lado do relógio (Abrir e Sair no ícone); abrir de
  novo pelo atalho traz a janela de volta, e com o app escondido a janela do robô do post abre minimizada.
- **Indicar a um amigo**: em Minha busca, ou no ícone perto do relógio, copia uma mensagem pronta com o link para baixar o app, para colar
  numa conversa com quem também está procurando emprego.
- **Raio-X das vagas**: em Minha busca, um texto pronto para postar no LinkedIn ou num grupo de vagas com o que as vagas lidas nos últimos
  30 dias mostram (áreas, regiões, quantas dizem o salário e a mediana, o que mais pedem). Só números: nada de empresa, recrutador ou contato.
- **Faxina antes do GitHub:** `python faxina.py --verificar` procura, no que iria para o repositório, chaves e senhas das configurações, o seu nome e e-mail, e-mails e telefones de recrutadores que estão no seu banco (em qualquer formato), CPF válido, arquivos proibidos e imagens não conferidas, e mostra tudo mascarado. `--anonimizar` troca os telefones dos testes por números de exemplo mantendo o formato, e `--historico` procura no histórico do git. Roda antes de cada commit (`.githooks`) e no GitHub Actions.
- **Fotografia da página:** quando o robô do WhatsApp ou do LinkedIn não acha uma parte da página, ele grava na pasta `diagnosticos/` a estrutura dela sem nenhum texto, número ou nome (ficam só as tags e os rótulos dos botões). Ao abrir o WhatsApp, um canário confere as 5 partes da página que o app usa.

**Laboratório da IA**
- **Reler uma vaga** com a IA de hoje e ver o que mudou, com histórico.
- **Gemini × Claude:** a mesma vaga nos dois, com as diferenças marcadas.
- **Versões dos prompts:** o app percebe quando um prompt muda no código e guarda a data, com o número de vagas lidas e a nota média de cada versão.
- **Medir a leitura da IA:** você confere uma amostra, campo por campo, e o app calcula os acertos por modelo.
- **Casos reais nos testes:** um anúncio de verdade, sem e-mail e sem telefone, vira um teste permanente com um clique.

**Inscrição nos sites**
- **Barra de inscrição**: ao abrir o link de uma vaga, uma janelinha fica por cima do navegador com seus dados e respostas prontas. Cada clique copia um campo para colar no formulário. O app não digita nem envia nada nesses sites.
- **O que falta no currículo**: em "Ver vaga", as habilidades que o anúncio cita e o seu currículo não. O painel **Minha busca** soma isso em todas as vagas.
- **Aprovar em lote**, **busca em tudo** (Ctrl+F), **trajeto** até a vaga, **assinatura** nos e-mails e **exportar tudo** num .zip, sem senhas.
- **Abrir junto com o Windows**, minimizado. Uma trava impede duas cópias do app abertas.

**Vagas dos sites e alertas por e-mail**
- **Busca nos sites de vagas**: de 3 em 3 horas, o app lê as listas públicas de vagas do DF na Gupy, Vagas.com, Catho, BNE, Empregos.com e InfoJobs, as do Entorno (Valparaíso, Luziânia, Cidade Ocidental, Novo Gama, Águas Lindas, Santo Antônio do Descoberto e Formosa) na Gupy e no BNE e o feed do blog Hora do Emprego DF, sem login. Ele respeita o `robots.txt` de cada site, faz pausa entre as páginas e deixa de fora o tipo de vaga que você não procura (em *Tipos de vaga que você procura*, nas Configurações, dá para ficar só com TI e Administrativo, por exemplo, e isso vale também para *Enviar todas as pendentes*), os níveis acima do seu, vagas velhas, vencidas, de outras regiões ou repetidas. A vaga boa vira uma tarefa com o link: quem se inscreve no site é você. Quando o anúncio traz o e-mail ou o WhatsApp da empresa (é o comum no Hora do Emprego DF), a vaga espera o seu *Enviar agora*. Para outra cidade, troque *Listas de vagas e feeds RSS* e *Regiões preferidas* em *Configurações* (a mensagem de boas-vindas avisa).
- **WhatsApp mais robusto**: o limite de envios (5 por hora, 10 por dia) agora se ajusta sozinho: cai com sinais ruins (envio não entregue, 15 envios seguidos sem nenhuma resposta) e volta 10 pontos por dia, sem nunca passar do que você configurou (Configurações > WhatsApp). A opção, desligada, *Carregar fotos presas na hora* liga a página por alguns segundos para a foto de uma vaga baixar (em troca, a conversa ganha os tiques azuis).
- **Privacidade e divulgação**: em Configurações > Backups, *🗑 Apagar meus dados* gera antes o .zip do *Exportar tudo*, pede para digitar APAGAR e apaga só os dados (banco, configurações, perfis, modelos, currículos copiados, perfis do Chrome do app, logs e as senhas do app no Gerenciador de Credenciais), nunca o código, e fecha o app. Em *Minha busca*, *🖼 Imagem do meu resultado* gera um PNG de 1080×1080 com os números da semana ou do mês, sem empresa, recrutador ou contato; e, quando o autor põe o link de apoio, aparece *💚 Apoiar o projeto* (também depois do *Fui contratado*). A pasta `site/` tem a página do projeto (GitHub Pages).
- **Parar tudo por e-mail**: em Configurações, escreva um segredo (6+ letras) em *Parar tudo por e-mail*. Aí, do seu e-mail para o seu e-mail, mande o assunto `AUTOCANDIDATO PARAR segredo 6` (para tudo por 6 horas; sem número, 12) ou `AUTOCANDIDATO RETOMAR segredo`. O app confere o remetente e o segredo, só lê o assunto e cada e-mail só vale uma vez. Ele olha a caixa junto com a verificação do Gmail (a cada 30 minutos, ajustável), então a pausa pode demorar alguns minutos.
- **Celular de fora de casa, com VPN e sempre atualizado (5.0.53)**: a janela *Página do celular* acha o endereço da rede de casa mesmo com VPN ligada (a VPN toma a rota da internet, mas é um túnel sem roteador; o app lê as placas de rede do Windows e fica com a que tem roteador) e, com o Tailscale instalado, mostra também o endereço de fora de casa com o QR Code dele e um botão que liga o acesso de fora. O app do celular procura sozinho o APK novo na última versão do GitHub, confere o SHA-256 e entrega ao instalador do Android (que ainda pede o seu OK), e explica em português o erro de conexão. Para a abertura do app ficar rápida, as Configurações e a lista da aba *Novas funções* são montadas aos poucos, depois que a janela abre.
- **Controle pelo celular, de dentro e de fora de casa**: a página do celular (Ferramentas > Página do celular) ganhou o *Controle do app*: o estado do app, *Parar tudo por 12 horas* e *Retomar tudo*. No Chrome do celular, *Adicionar à tela inicial* cria um ícone como o de um aplicativo (não é um APK). Para usar de fora de casa, instale o Tailscale (grátis) no PC e no celular e ligue *Página do celular também de fora de casa, pelo Tailscale*: o endereço é o IP do Tailscale do PC com a porta 8765, e o código do app continua valendo.
- **Pausa geral (parar tudo pelo celular)**: com o bot do Telegram ligado (Configurações > Telegram: crie o bot com o @BotFather e cole o token), `/parar 6` para tudo por 6 horas (sem número: 12): o app não manda e-mail nem WhatsApp, o robô não responde sozinho, o post do dia não sai e o Gmail e os sites não são verificados. `/retomar` volta tudo. O ícone perto do relógio e o `/estado` mostram "⛔ Pausa geral" enquanto ela vale. Só a sua conversa com o bot manda; o PC precisa estar ligado com o app aberto.
- **Treino técnico de TI**: em Minha busca, *🧠 Treino técnico de TI* (e *🧠 Treinar esta tecnologia* no Radar) mostra um cartão por vez, com pergunta e resposta de suporte, redes, Linux, SQL, programação, Git, segurança, nuvem e Windows. Você vê a resposta e marca *Acertei* ou *Errei*: o que errou volta já; o que acertou volta em 1, 3 e 7 dias. Sem IA e sem internet; o progresso fica só neste computador.
- **Radar de tecnologias (TI)**: em Minha busca, *🧭 Radar de tecnologias* conta, nas vagas de TI que o app leu nos últimos 60 dias, quais tecnologias mais aparecem (Python, Docker, SQL, Linux, redes, suporte...) e marca com ✔ ou ✘ se o seu currículo cita. Para a que falta, *📚 Trilha de estudo* abre buscas de cursos gratuitos, projeto para o portfólio e certificação, e *✍ Escrever artigo para o blog* faz um rascunho em Markdown (cabeçalho do dev.to e do Hashnode) na pasta `artigos_ti`. A IA só usa conhecimento geral e o app avisa se ela inventar vivência pessoal; quem publica é você.
- **Contratos que você não quer**: em Configurações > Vagas, *Contratos que você NÃO quer* (ex.: "estágio, aprendiz, temporário, PJ") deixa de fora, nos sites, no WhatsApp e nas Agências do Trabalhador, a vaga que cita um deles. Vazio = todos entram.
- **Salário mínimo, horário de trabalho e aviso na hora**: em Configurações, o *salário mínimo* deixa de fora (sites, WhatsApp, *Enviar todas as pendentes* e Agências) a vaga que diz um salário menor; anúncio sem salário entra normal. O *horário de trabalho* ("seg a sex 7h às 17h") põe um ⚠ nas entrevistas que caem nele ou batem com outra (em O que fazer hoje, na janela da entrevista e no aviso do celular) e tira esses horários do que o robô oferece. A vaga dos seus tipos com prioridade muito alta (padrão 100) vai para o celular na hora, no máximo 5 por dia; quem se inscreve é você.
- **Vagas remotas de TI e concursos de TI no DF** (desligados até você ligar, em *Sites de vagas*): o Programathor (lista das remotas, `robots.txt` permite) e as notícias do PCI Concursos que são de TI e do DF.
- **Agências do Trabalhador do DF**: quase todo dia a Sedet-DF divulga as vagas das agências (operador de caixa, repositor, atendente...). O app lê o feed público das notícias (o `robots.txt` deixa), pega a tabela por ocupação e por região e cria uma tarefa de comparecimento só com as ocupações que combinam com os seus tipos de vaga, com o lembrete de chegar cedo (algumas vagas são preenchidas no mesmo dia) e de que também dá para se candidatar pelo app Carteira de Trabalho Digital.
- **Feeds RSS**: qualquer feed RSS ou Atom pode entrar na mesma lista. Os grandes sites brasileiros de vagas testados não têm feed; o blog Hora do Emprego DF tem (vem na lista desde a 5.0.35), com o anúncio inteiro no feed. O app usa as linhas *Cargo:* e *Empresa:* do anúncio e o contato para o currículo, nunca o nome de quem escreveu o post.
- **Alertas por e-mail**: o app lê os alertas de vagas dos domínios da sua lista (Gupy, InfoJobs, Catho...), sem marcar nada como lido, e nenhum outro e-mail é aberto.
- **Nota sem custo**: as vagas dos sites só usam o Gemini grátis, com limite por dia e sem cair no provedor pago. Se a cota acabar, as vagas esperam a próxima leitura.

**Registro e entrevista**
- **Registro do que foi enviado**: cada candidatura guarda a mensagem, uma cópia do currículo daquele dia e o anúncio com a imagem original. O banco recusa alteração e exclusão dessas linhas. Quando o recrutador ligar, você sabe o que ele recebeu, mesmo que o anúncio tenha saído do ar.
- **Pacote da entrevista**: um PDF com data e local, o que levar, as condições da vaga, o que você enviou, o site e o histórico da empresa e o roteiro para treinar. Sobre a empresa, entra só o que está no site dela.

**Vagas do WhatsApp no automático**
- **Prazo e urgência**: o app lê no anúncio até quando a vaga aceita currículo e se a contratação é imediata. A vaga urgente não espera a janela da fila e ganha pontos de prioridade, e a vencida espera você conferir. Sem prazo escrito, não há prazo.
- **Condições da vaga**: salário, contrato, jornada, benefícios, modalidade e exigências aparecem na tabela e em "Ver vaga", sempre lidos do texto, sem IA, para nada ser inventado. O que não está escrito fica como "Não informado". Vaga que exige algo que você marcou que não tem espera a sua conferência, mas nunca é descartada.
- **Conferência antes de cada envio**: currículo existe e é um PDF válido, destino válido e fora da lista de bloqueio, assunto pedido pelo anúncio e nenhum campo sem preencher. Um problema crítico segura o envio automático e mostra o motivo na tabela.
- **Vagas diferentes do mesmo contato**: o app compara os cargos. A mesma vaga continua sendo recusada; outra vaga sai um dia depois do último envio, para não insistir com o recrutador.
- **Recrutador salvo nos contatos**: o app guarda o nome que aparece na conversa, e a resposta dele entra no funil mesmo sem o número à vista.
- **Fila do dia por prioridade**: quando o limite não dá para todas, saem primeiro as melhores vagas. A prioridade soma a nota, o tipo de vaga, a região e o que as respostas reais já mostraram. Vagas duvidosas (dois contatos, leitura incerta, nota no limite, anúncio parecido com outro) esperam você conferir.
- **Botão de envio automático**, no topo da página WhatsApp, que vale na hora. Ligado, a vaga nova sai sozinha, sem clique. Se um envio pelo WhatsApp falhar por algo passageiro, o app tenta de novo sozinho (até 3 vezes, de 30 em 30 minutos) e só depois avisa no celular. Desligado, nada sai sem o seu clique, nem o que estava agendado.
- **Ler todas as conversas** (opcional): além da conversa principal, o app olha a lista e abre só a conversa cuja última mensagem fala de vaga ou traz um link de site de vagas, e depois a deixa como não lida. Conversa comum nem é aberta, não vai para a IA nem para o log. Fotos só das conversas que você escolher. A vaga de outras pessoas espera o seu clique, a não ser que você ligue o envio sozinho para elas.
- **LinkedIn**: por padrão, o app não entra no LinkedIn. Ele lê no e-mail os **alertas de vagas** do próprio LinkedIn, dá uma nota para cada vaga e deixa na tabela para você se candidatar no site. Link de vaga mandado por alguém no WhatsApp, inclusive o link curto, também entra na tabela como tarefa. Existe uma opção separada, desligada por padrão, para a candidatura simplificada: as regras do LinkedIn proíbem automação e a conta pode ser restringida, e essa escolha é de quem usa. Ligada, ela começa em **ensaio**: vai até o botão Enviar candidatura e para sem enviar; depois de 3 ensaios seguidos sem erro, o app avisa que dá para escolher Valendo.
- Monitora a conversa que te manda vagas (um contato ou um grupo): o app abre o WhatsApp Web, entra sozinho na conversa e lê cada mensagem nova, inclusive as longas ("Ler mais") e as **imagens de divulgação**.
- **Ler mensagens antigas:** sozinho, o monitor só olha as últimas horas da conversa. Com um clique, ele sobe a conversa até o dia escolhido, rola até as fotos para elas baixarem e analisa, da mais antiga para a mais nova, só as mensagens que nunca foram analisadas. Os currículos saem com as mesmas regras: limite por dia, horário e vaga já enviada.
- **Leva maior que a tela:** o WhatsApp Web só deixa na página as mensagens perto da tela. Quando chegam mais vagas de uma vez do que cabem ali, o monitor sobe a conversa juntando cada tela, guarda o texto inteiro e as fotos enquanto elas estão na página e volta para as mais novas. Antes, de 30 vagas encaminhadas de uma vez, ele lia só as últimas.
- Separa as várias vagas de uma mesma mensagem, lê o **assunto exigido pelo anúncio** e o contato (e-mail ou WhatsApp), calcula a compatibilidade com o seu currículo e **envia o e-mail sozinho** quando a nota passa do mínimo (com mínimo 0, envia todas as vagas que têm e-mail, sem gastar IA com a nota).
- Proteções: nunca usa um contato que não esteja no texto (a IA não pode inventar e-mails), não repete vagas já enviadas (nem a mesma vaga encaminhada duas vezes), ignora as suas próprias mensagens e a conversa do dia a dia (que nem chega à IA), respeita a lista de bloqueio e um limite de envios por dia. Com o envio automático desligado, as vagas esperam você.
- **Currículo pelo WhatsApp**: quando o anúncio pede o currículo pelo WhatsApp, o app abre a conversa com o recrutador no WhatsApp Web e **envia o PDF com a mensagem de apresentação na legenda** (sem campo de legenda, a mensagem vai logo depois do PDF). O PDF vai primeiro, então uma falha nunca deixa o recrutador com um texto falando de um anexo que não chegou. A confirmação não depende dos ícones de tique (o WhatsApp troca os nomes deles): vale a mensagem nova aparecer na conversa e sair do relógio. Se algo falhar, o log ganha um diagnóstico da tela (sem o conteúdo das mensagens). As candidaturas por WhatsApp entram no funil.
- **Proteção da conta do WhatsApp**: envios automáticos só no **horário comercial** (padrão 7h às 21h), com **limite por hora e por dia**; o que não pode sair agora fica **agendado** e sai sozinho depois, sem se perder (inclusive se o app fechar no meio da fila). Os envios **pausam sozinhos** quando o WhatsApp Web mostra um aviso de conta restrita ou banida, quando ele desconecta mostrando que o número foi banido, ou quando dois envios seguidos falham; a página do WhatsApp mostra a situação, o histórico de alertas e o botão *Retomar envios*. Depois de um aviso de risco, vem o **modo recuperação**: por 48 horas, metade do limite por hora e por dia.
- **Respostas dos recrutadores pelo WhatsApp**: o app confere a lista de conversas e, quando um recrutador que recebeu o seu currículo responde, abre só a conversa dele, classifica a resposta (entrevista, recusa, proposta), registra no funil, **marca a entrevista para você confirmar** se a mensagem tiver dia e hora e depois deixa a conversa **não lida** de novo, para você ver no celular. Nenhuma outra conversa é aberta.
- **Tipos de vaga**: cada vaga é classificada como *TI*, *Administrativo*, *Atendimento* ou *Operacional* (pela IA ou, sem IA, pelo cargo e pelo anúncio). Cada tipo tem a sua **nota mínima** e pode ter o seu **currículo**; a compatibilidade e a carta usam a régua do tipo (uma vaga de estoque não é julgada como vaga de programador, e a carta destaca o que serve para a função, sem inventar nada).
- **Vagas sem e-mail nem WhatsApp viram tarefas**: anúncio com **link de inscrição** (Gupy, formulário, site) ou que pede para **comparecer pessoalmente** (inclusive feirões de emprego) entra na tabela com o local e o horário copiados do anúncio, e botões para abrir o link (mostrando o site antes), copiar o endereço e marcar como feita (a vaga entra no funil).
- **Revisar antes de enviar**: o *Enviar agora* de uma vaga com e-mail prepara o e-mail (com a carta sob medida) e abre para você editar o assunto e o texto antes de mandar.
- Tabela **Vagas recebidas** com o tipo, a decisão e o motivo de cada vaga, botões *Enviar agora* (e-mail, WhatsApp ou a tarefa), *Enviar todas as pendentes* (as que ficaram para trás, de uma vez) e *Abrir WhatsApp* (alternativa manual: abre a conversa e deixa o currículo copiado para colar com Ctrl+V), além de um **simulador** para testar mensagens sem enviar nada.
- Se um aviso do WhatsApp Web cobrir a tela, o monitor fecha com Esc ou clica pelo JavaScript; com erros seguidos, recarrega a página sozinho.
- **Filtro anti-golpe**: anúncio que pede pagamento (taxa de inscrição, kit, Pix), senha ou código, ou que promete ganho fácil ("R$ 500 por dia curtindo vídeos") é marcado como *Suspeita de golpe* e não recebe o currículo sozinho; a revisão do e-mail também avisa.
- **Mesma vaga por outro contato**: se o anúncio volta com outro e-mail ou número (mesmo cargo na mesma empresa, nas últimas 3 semanas), o app não manda de novo.

**Funil de candidaturas**
- Cada currículo enviado vira uma candidatura com status: *Enviado → Respondeu → Entrevista → Oferta* (ou *Recusado* / *Não entregue*).
- **Desempenho**: gráficos no próprio app (sem bibliotecas extras) com as candidaturas por semana e a taxa de resposta por canal (e-mail, WhatsApp, link, presencial) e por tipo de vaga, para ver o que dá mais retorno. Passe o mouse para ver os números.
- **Resumo da semana** (candidaturas por canal e por tipo, respostas, entrevistas e o que espera você), **planilha** para o Excel (CSV com `;`, acentos certos e proteção contra fórmulas vindas de anúncios) e o histórico de candidaturas na mesma empresa nos detalhes.
- **Cópia de segurança automática** do banco, uma por dia (pasta `backups`, guarda as últimas 14). Para restaurar: feche o app e copie a cópia escolhida por cima de `candidaturas.db`.
- **Avisos no celular**: convite para entrevista, entrevista chegando, vaga para ir pessoalmente e envios do WhatsApp pausados viram um e-mail para você mesmo (o Gmail do celular avisa) e, opcionalmente, uma mensagem de um bot do Telegram. Nunca mais de 12 por hora, sem repetir.
- Painel com indicadores (taxa de resposta, entrevistas, ofertas), barras do funil, filtros, busca e ordenação por coluna.
- Linha do tempo de cada candidatura (envio, follow-ups, respostas, mudanças de status, entrevistas) e notas pessoais.

**Entrevistas**
- Quando o recrutador responde com dia e hora ("quinta às 14h", "31/10 às 9:30"), a entrevista já fica marcada **para você confirmar**.
- Faixa *Próximas entrevistas* no funil e **aviso na tela** algumas horas antes (configurável).
- **Treinar entrevista** (simulador): uma pergunta por vez (as do roteiro da vaga ou as do tipo da vaga); você responde e recebe a avaliação: com IA, nota, o que ficou bom, o que melhorar e uma versão melhor da resposta usando só o que está no seu currículo; sem IA, um checklist (tamanho, exemplo concreto, números, "o que eu fiz").
- **Preparar entrevista**: perguntas para treinar com sugestões de resposta baseadas **só no seu currículo**, perguntas para fazer ao recrutador, o que estudar e dicas para o dia (sem IA, um roteiro do tipo da vaga). O roteiro fica salvo na candidatura.

**Leitura da caixa de entrada (IMAP)**
- Verifica periodicamente o Gmail de cada perfil, em **modo somente leitura** (nada é marcado como lido).
- Associa a resposta à candidatura pelos cabeçalhos `In-Reply-To`/`References` (Message-ID único por envio), pelo remetente ou pelo domínio da empresa.
- Classifica a resposta como **entrevista, recusa, proposta** ou resposta comum, usando IA ou palavras-chave quando não há IA. O texto citado do e-mail original é removido antes, para não confundir a classificação.
- Detecta **e-mails não entregues** (endereço inexistente) e ignora respostas automáticas ("estou de férias").
- Notificações discretas na tela (ex.: "🎉 Convite para a próxima etapa!").

**Follow-up automático**
- Depois de *X* dias sem resposta, sugere o follow-up (ou envia sozinho, se você ativar).
- O follow-up vai **na mesma conversa** do e-mail original (`Re:` + cabeçalhos de resposta) e reenvia o currículo.
- Texto editável no modelo "Follow-up", com `{data_envio}` e `{descricao_vaga}`.

**IA com o seu currículo**
- **Nota de compatibilidade (0–100)** entre currículo e vaga, com pontos fortes e lacunas, exibida antes do envio e com aviso quando está abaixo do mínimo configurado. Sem IA, o app usa uma estimativa local por palavras-chave.
- **Carta sob medida**: e-mail de candidatura específico para a vaga, usando **apenas fatos do currículo** (PDF, DOCX ou TXT, com cache).
- Análise de **imagem de vaga** (print/cartaz): texto completo, resumo e dados estruturados (empresa, cargo, e-mail, telefone...). Basta copiar a imagem no WhatsApp e apertar **Ctrl+V** na página *Analisar vaga*, sem salvar o arquivo (um texto copiado vai para a aba *Texto colado*).
- **Várias vagas coladas de uma vez:** cole as mensagens copiadas do WhatsApp e o app separa cada anúncio, mostra a lista com cargo, empresa, contato, nota e o que vai acontecer (vai por e-mail, já enviada, repetida no texto, vira tarefa) e manda o currículo para todas as marcadas, cada uma com o seu e-mail. Nada sai antes do clique em Enviar.
- **IA à sua escolha**: Google Gemini (gratuito) ou Claude (pago por uso). Se o escolhido estiver sobrecarregado ou sem cota, o app pode usar o outro.

**Envio e organização**
- Modelos de e-mail com placeholders (`{nome_empresa}`, `{nome_vaga}`, `{seu_nome_completo}`...).
- Múltiplos perfis (remetente, assinatura e currículo), com senha guardada no **Gerenciador de Credenciais do Windows** (`keyring`). As chaves de API e as senhas das Configurações (Gemini, Claude, OCR.space, Telegram...) também ficam lá: o `config.json` guarda essas vazias.
- Envio em lote em segundo plano, aviso de envio duplicado, lista de bloqueio (e-mails ou domínios `@empresa.com`), filtros de palavras-chave.
- Leitura de imagens pela IA (sem precisar de OCR) ou, sem IA, por OCR local (Tesseract) / OCR.space; atalho para mandar mensagem no WhatsApp.
- **Verificação do sistema** (Configurações): confere componentes, bloqueios do Windows (Controle Inteligente de Aplicativos), IA, Chrome, Tesseract e perfis.
- Interface moderna em **CustomTkinter**, com menu lateral e **modo claro/escuro** (segue o Windows ou escolha manual).

## 🏗️ Arquitetura

```
main_app.py                  # Janela principal (CustomTkinter): menu lateral, páginas e inicialização
faxina.py                    # Faxina antes do GitHub: nenhum dado pessoal nem segredo no repositório
modules/
├── candidaturas.py          # Funil em SQLite: candidaturas, entrevistas, linha do tempo, indicadores e migrações do banco
├── candidaturas_gui.py      # Página do funil, detalhes, entrevistas (agenda, lembrete, preparação) e follow-ups
├── categorias_vaga.py       # Tipos de vaga (TI, Administrativo, Atendimento, Operacional): nota, currículo e régua de cada um
├── entrevistas.py           # Data e hora sugeridas pela resposta do recrutador e roteiro de preparação com IA
├── treino_falado.py         # Resposta gravada: transcrição, vícios de linguagem e ritmo
├── apagar_dados.py         # Apagar meus dados (só os dados, nunca o código; com o .zip antes)
├── imagem_do_resultado.py  # PNG 1080x1080 com os números da semana ou do mês, para postar
├── radar_ti.py             # Radar de tecnologias: o que as vagas de TI pedem e o que o currículo não cita
├── radar_gui.py            # Janela do radar: trilha de estudo e rascunho de artigo
├── comando_por_email.py    # Parar e retomar tudo por e-mail, com segredo
├── trilha_carreira.py      # Trilha de carreira em TI: degraus, certificações e projetos para marcar
├── trilha_carreira_gui.py  # Janela da trilha, com o Radar e o atalho de estudo
├── pratica_sql.py          # Praticar SQL: 15 exercícios com correção automática num banco inventado na memória (a consulta só lê e tem prazo de 2 s)
├── pratica_sql_gui.py      # Janela do Praticar SQL: lista, enunciado, caixa da consulta, tabela do resultado e correção
├── cenarios_suporte.py     # Cenários de suporte: 12 situações de help desk em 3 passos, com o porquê e a melhor nota guardada
├── cenarios_suporte_gui.py # Janela dos Cenários de suporte: opções embaralhadas, resposta na hora e resumo do fim
├── ingles_ti.py            # Inglês para TI: 101 termos de vocabulário e 16 perguntas de entrevista com esqueleto de resposta, repetição espaçada de 1, 3, 7 e 14 dias
├── ingles_ti_gui.py        # Janela do Inglês para TI: cartões do dia (Mostrar, Acertei, Errei) e frases de entrevista com botão Copiar
├── calculadora_de_redes.py # Calculadora de redes: rede, broadcast, hosts úteis, máscara curinga e binário de um endereço IPv4, divisão em sub-redes iguais ou por setor (VLSM) e 5 tipos de exercício com a conta passo a passo (só a biblioteca padrão, sem IA)
├── calculadora_de_redes_gui.py # Janela da Calculadora de redes: abas Calcular, Dividir em sub-redes e Treinar, com botão Copiar e placar de acertos
├── cola_de_comandos.py       # Cola de comandos de TI: 124 comandos de Windows, Linux, Git, redes e SQL, cada um com o que faz, exemplo com dados inventados e aviso de cuidado; busca sem acento e treino de múltipla escolha com repetição dos erros (só mostra e copia: nunca executa nada)
├── cola_de_comandos_gui.py   # Janela da Cola de comandos: aba Consultar (busca, lista, detalhe e botões de copiar o comando e o exemplo) e aba Treinar (4 opções, placar da sessão e total de sempre)
├── portfolio_github.py      # Preparar meu GitHub: checklist de 14 itens com nota de 0 a 100 (marcas no banco do app) e gerador de README.md só com o que você escreveu
├── portfolio_github_gui.py  # Janela do Preparar meu GitHub: abas Checklist (✔, barra e o que falta) e Gerar README (caixa para copiar e Salvar como README.md)
├── importar_github.py       # Importar do GitHub: lê os repositórios públicos de um usuário (sem login), vira candidatos a projeto (texto de estranho limpo, link montado pelo app, sem repetir o que já está em Meus projetos) e cadastra só os marcados
├── importar_github_gui.py   # Janela do Importar do GitHub: usuário, busca em segundo plano, lista com caixinhas e avisos, Importar os marcados
├── portfolio_site.py        # Meu site de portfólio: monta o index.html (só com o que está cadastrado, texto com escape, links só http/https, sem recurso externo) com os projetos de Meus projetos e o que você escrever; grava numa pasta sem trocar um index.html que não é do app
├── portfolio_site_gui.py    # Janela do Meu site de portfólio: formulário, caixinhas dos projetos, foto, Ver como fica e Gerar numa pasta
├── celular_telas.py         # Funções no celular: o motor de telas (texto, botões, campos, tabelas), a conferência do que sai para a página e a lista de funções
├── celular_pagina.py        # Celular: o estilo, o HTML e o JavaScript da página (menu lateral e barra de baixo como no PC, Início de cartões, temas claro e escuro; tudo entra como texto, nunca como HTML)
├── celular_menu.py          # Celular: o menu igual ao do PC (as mesmas páginas e os mesmos grupos das Novas funções); só dados
├── celular_historico.py      # Celular: Histórico de envios (os envios por e-mail do log do PC, do mais novo ao mais antigo, com filtro por período e por texto, detalhe com a candidatura do contato e botão para abri-la em Candidaturas; só leitura, contato sempre escondido)
├── celular_logs.py           # Celular: Logs do sistema (as últimas 60 linhas do log com a mais nova embaixo, filtros por botão e busca por texto, e-mails, telefones, chaves e caminhos escondidos; só leitura)
├── celular_bloqueados.py     # Celular: E-mails bloqueados (a lista da página Bloqueados do PC com os endereços escondidos e a busca; bloquear mais um e-mail ou domínio inteiro e desbloquear, sempre com o segundo toque quando é o domínio ou o desbloqueio)
├── celular_perfis.py         # Celular: Perfis de envio (a lista da página Perfis do PC com o remetente escondido e só o nome do currículo, qual está em uso e a troca do perfil em uso com o segundo toque; criar, editar e apagar só no PC)
├── celular_modelos.py        # Celular: Modelos de e-mail (a lista da página Modelos de e-mail do PC, o texto de cada um com o botão de copiar e a edição do texto de um modelo que já existe, sem tirar os marcadores; criar e apagar só no PC)
├── celular_empresas.py       # Celular: Empresas (as empresas com os números da página do PC, busca por nome, filtro de período e o histórico de cada uma com o contato escondido; só leitura)
├── celular_whatsapp.py       # Celular: WhatsApp (só leitura: monitoramento e envio automático, pausa, envios de hoje contra o limite, vagas esperando horário, últimas vagas lidas e log do WhatsApp com contatos escondidos; o botão leva ao Painel do robô)
├── celular_envio_manual.py   # Celular: Envio manual (escrever, conferir sem mandar nada e enviar em segundo plano só com o selo da conferência; no máximo 5 e-mails por vez, bloqueados e quem já recebeu ficam de fora, a pausa geral vale e o resultado mostra o motivo curto de cada falha)
├── celular_fazer_hoje.py    # Celular: O que fazer hoje, com os botões Feito, Amanhã e Não vou fazer
├── celular_treino.py        # Celular: Treino técnico, um cartão por vez com a repetição espaçada
├── celular_ingles.py        # Celular: Inglês para TI, cartões do dia e perguntas de entrevista com esqueleto para copiar
├── celular_pratica_sql.py   # Celular: Praticar SQL, com os mesmos exercícios e a conferência do resultado
├── celular_cenarios.py      # Celular: Cenários de suporte em 3 passos, com o porquê de cada opção e a melhor nota
├── celular_redes.py         # Celular: Calculadora de redes (calcular, dividir e treinar)
├── celular_comandos.py      # Celular: Cola de comandos, busca e botões de copiar o comando e o exemplo
├── celular_github.py        # Celular: checklist do Preparar meu GitHub, com as caixinhas e a nota
├── celular_importar_github.py # Celular: Importar do GitHub (buscar, marcar e importar para o Meus projetos)
├── celular_site_portfolio.py # Celular: Meu site de portfólio (campos, caixinhas dos projetos, Salvar e Gerar o site no PC)
├── celular_candidaturas.py  # Celular: o funil e a lista de candidaturas, com a situação de cada uma e a mudança para Respondeu, Entrevista, Oferta ou Recusado
├── celular_salario.py       # Celular: salário líquido de uma oferta CLT (INSS, imposto de renda e vale-transporte)
├── celular_faixa_salarial.py # Celular: faixa salarial dos anúncios de TI por cargo e a pretensão sugerida
├── celular_trilha.py        # Celular: Trilha de carreira em TI com as caixinhas e o próximo passo
├── celular_radar.py         # Celular: Radar de tecnologias, o que o currículo cita e os links para estudar
├── celular_diario.py        # Celular: Diário da busca, linha do tempo com busca por palavra e anotações
├── celular_minha_busca.py   # Celular: Minha busca (o resumo da semana e do mercado) e os botões de copiar o post, o Raio-X e a indicação do app
├── celular_beneficios.py    # Celular: Salários e benefícios das vagas abertas, com o líquido estimado
├── celular_maratona.py # Celular: Maratona de inscrições (a fila pelo link, Já fiz, Pular, Não deu e o resumo no diário)
├── celular_documentos.py # Celular: Meus documentos (situação de cada arquivo, confirmar a versão nova e tirar da lista)
├── celular_entrevista.py # Celular: Treinar entrevista (a vaga, as perguntas, a resposta escrita e a avaliação)
├── celular_palavras.py # Celular: Aviso por palavra-chave (as regras, o teste de um anúncio e os últimos avisos com o link da vaga)
├── celular_comparecimentos.py # Celular: Feirões e comparecimentos, com onde, horário e o link do mapa
├── celular_post_do_dia.py   # Celular: Post do dia, para editar, copiar e abrir no X com o texto pronto (quem toca em Postar é você)
├── clt_pj.py                # Comparador CLT × PJ: quanto cobrar como PJ para valer o mesmo que uma oferta CLT (e o CLT equivalente a uma nota PJ), somando 13º, férias, FGTS, benefícios e PLR e descontando INSS, IR, imposto do PJ e contador; premissas editáveis à vista (só a biblioteca padrão, sem IA e sem internet)
├── clt_pj_gui.py            # Janela do Comparador CLT × PJ: campos de um lado, resultado e premissas do outro, com botão Copiar
├── celular_clt_pj.py        # Celular: Comparador CLT × PJ (as duas contas, com as premissas à vista)
├── pitch_ti.py              # Ensaio do pitch de 1 minuto (“fale sobre você”): monta o texto de 4 respostas curtas sem inventar nada (campo vazio vira [preencha]), confere tamanho e tempo (130 palavras por minuto), número na conquista, cargo, muletas de fala e frases longas, dá nota de 0 a 100 com a conta à mostra e guarda as 4 respostas e os últimos 10 tempos do ensaio (sem IA e sem internet)
├── pitch_ti_gui.py          # Janela do Ensaio do pitch: respostas à esquerda; texto montado, nota e conferências à direita; botões Montar, Copiar e Ensaiar (janela do relógio com contagem regressiva de 60 s em letras grandes)
├── celular_pitch.py         # Celular: Ensaio do pitch de 1 minuto (4 respostas, Montar e conferir com Copiar, e Salvar)
├── laboratorios_ti.py       # Laboratórios guiados (homelab): 12 roteiros práticos de TI para máquinas virtuais, do mais fácil ao mais difícil, com passos para marcar (progresso e dia da conclusão no banco do app), o que mostrar no GitHub e esqueletos de README e de resposta de entrevista só com o que você marcou (só mostra e copia; sem IA e sem internet)
├── laboratorios_ti_gui.py   # Janela dos Laboratórios guiados: lista com progresso, passos com caixa de marcar e comando para copiar, e abas Como provar, GitHub e Entrevista com botões de copiar
├── celular_laboratorios.py  # Celular: lista dos 12 laboratórios, passos com caixinhas de marcar e a tela "Como mostrar" com o README e a entrevista para copiar
├── simulado_tecnico.py      # Simulado de prova técnica: 80 questões de suporte em 8 áreas, prova montada por semente, correção, “Revise isto” e histórico das últimas 10 provas (sem IA e sem internet)
├── simulado_tecnico_gui.py  # Janela do Simulado: escolha da prova, contagem regressiva com painel das respondidas e correção com a nota por área
├── celular_simulado.py      # Celular: Simulado de prova técnica, uma questão por tela, com a nota, o porquê de cada erro e o que revisar
├── plano_90_dias.py         # Primeiros 90 dias no emprego (regra): plano de 30-60-90 dias para 5 cargos de TI (suporte, infraestrutura, desenvolvimento, dados e segurança júnior), fase de hoje pela data de início, até 3 itens seus por fase, marcas no banco do app, resposta de entrevista de 60 a 90 segundos, plano em lista e 6 perguntas para o gestor (sem IA, sem internet)
├── plano_90_dias_gui.py     # Janela dos Primeiros 90 dias: cargo e data de início no alto, três colunas com caixinhas e itens seus, botões para copiar a resposta de entrevista, o plano em lista e as perguntas para o gestor
├── celular_plano90.py       # Primeiros 90 dias no celular: cargo, data de início, caixinhas por fase, itens seus e os textos para copiar
├── plano_certificacao.py     # Planejador de certificação de TI: catálogo de 8 certificações de entrada (tópicos, como estudar de graça, faixa de horas e modelo para o currículo), plano semana a semana a partir da data da prova e das horas por semana, ritmo e marcas guardadas no banco do app (sem IA e sem internet)
├── plano_certificacao_gui.py # Janela do Planejador de certificação: lista com o progresso de cada uma à esquerda e, à direita, data, horas, plano, tópicos com caixinhas, «passei» e botões de copiar o plano e a linha do currículo
├── celular_certificacao.py   # Celular: Planejador de certificação (escolher, montar o plano, marcar tópicos e «passei»)
├── decifrador_vaga.py        # Decifrador de vaga de TI: lê o texto de um anúncio e diz o nível provável e os anos pedidos, explica 157 siglas e tecnologias, separa obrigatório e desejável, lê contrato, salário, benefícios, jornada e local, aponta sinais de alerta (golpe, PJ disfarçado, vaga faz-tudo e outros) e monta as perguntas para o recrutador (só a biblioteca padrão, sem IA, nada guardado)
├── decifrador_vaga_gui.py    # Janela do Decifrador de vaga de TI: caixa para colar o anúncio, botões Colar, Limpar e Decifrar, comparação opcional com o currículo e botões Copiar tudo e Copiar as perguntas
├── celular_decifrador.py     # Celular: Decifrador de vaga de TI (cole o anúncio e veja o resultado em seções, com botões de copiar)
├── pretensao_salarial.py     # Pretensão salarial: faixa para dizer, número único, comparação com a proposta, contraproposta e textos prontos para formulário, recrutador, triagem, gestor e contraproposta (só contas, sem IA, sem internet)
├── pretensao_salarial_gui.py # Janela da Pretensão e contraproposta: campos e benefícios à esquerda, conta passo a passo e textos com botão Copiar à direita
├── celular_pretensao.py      # Celular: Pretensão e contraproposta (campos, resultado e textos para copiar)
├── redacao_chamado.py        # Escrever um bom chamado (suporte): 10 situações inventadas; conferência local, sem IA, de título, descrição, o que já foi tentado, impacto, próximo passo, tipo e prioridade; nota de 0 a 100 com a conta, aviso de palavras que enfraquecem e chamado-modelo; só a melhor nota de cada situação vai para o banco
├── redacao_chamado_gui.py    # Janela do Escrever um bom chamado: situações com a melhor nota e o relato à esquerda; abas Escrever, Resultado (✔ ou ✘ com dica), Modelo (o seu ao lado do modelo, com Copiar) e Como classificar (Incidente, Requisição, Problema e a tabela impacto × urgência)
├── celular_chamado.py        # Celular: Escrever um bom chamado (lista das situações, relato com os 5 campos, tipo e prioridade nos botões, e nota com ✔/✘ e modelo na mesma tela)
├── explique_ti.py            # Explique em 20 segundos: 40 conceitos de TI de entrevista em 5 áreas (DNS, RAID, VPN, SLA, Git...); confere o texto sem IA (ideias-chave, tamanho e tempo de fala, primeira frase, siglas explicadas, analogia e muletas), dá nota de 0 a 100 com a conta à mostra e guarda no banco do app só a melhor nota, as tentativas e a data (nunca o texto)
├── explique_ti_gui.py        # Janela do Explique em 20 segundos: lista por área com a melhor nota à esquerda; à direita a caixa com contagem de palavras e segundos ao vivo, Conferir, Sortear e Copiar o modelo; o modelo, a analogia, a pergunta do entrevistador e o erro comum só aparecem depois de conferir
├── celular_explique.py       # Celular: Explique em 20 segundos (lista por área, campo para escrever, Conferir com nota, ✔/✘ e modelo, Sortear)
├── calculadoras_infra.py     # Calculadoras de infraestrutura: tempo de transferência, capacidade de RAID, janela de backup, disponibilidade e SLA, autonomia de nobreak e conversor de unidades, cada uma com a conta passo a passo, a frase para a entrevista e as premissas (aritmética exata, sem IA, sem internet, sem banco)
├── calculadoras_infra_gui.py # Janela das Calculadoras de infraestrutura: as 6 calculadoras à esquerda; campos, Calcular e resultado com botões Copiar à direita
├── celular_infra.py          # Celular: Calculadoras de infraestrutura (lista, campos com menus, resultado, conta e frase para copiar)
├── analise_phishing.py       # Analisar e-mail suspeito (lógica): lê o e-mail colado (cabeçalho e corpo) e acha sinais de golpe por gravidade (remetente, SPF/DKIM/DMARC, caminho Received, links, anexos e texto), dá um parecer cauteloso («pista, não prova»), desarma os links (hxxps://exemplo[.]com), monta o relatório para o time de segurança e traz 6 e-mails de exemplo inventados com gabarito (só a biblioteca padrão, sem IA e sem rede; nenhum link é aberto e nada é guardado)
├── analise_phishing_gui.py   # Janela do Analisar e-mail suspeito: caixa para colar, botões Colar, Limpar e Analisar, menu de 6 exemplos, parecer e sinais por gravidade (cor e palavra), caminho, links desarmados com botão Copiar, «O que fazer agora» com caixinhas e os textos do relatório e da resposta de entrevista para copiar
├── celular_phishing.py       # Celular: Analisar e-mail suspeito (cole o e-mail inteiro e veja na mesma tela o parecer, os sinais, o caminho, os links desarmados, as caixinhas do que fazer e os textos para copiar)
├── celular_ajustes.py        # Celular: Ajustes rápidos (liga e desliga os follow-ups, o robô de respostas e as fontes de vagas, escolhe os tipos de vaga e o salário mínimo; só mexe nas chaves das listas e ligar o que manda mensagem sozinho pede o segundo toque)
├── celular_painel.py         # Celular: Painel do robô (estado, pausa geral com Pausar e Retomar, números de hoje e da semana e últimas linhas do log com contatos escondidos)
├── celular_pendencias.py     # Celular: Pendências (respostas do robô para recrutadores e follow-ups de e-mail e WhatsApp que esperam você: editar, enviar com confirmação, descartar ou dispensar; nada sai sem o segundo toque e o contato aparece mascarado)
├── celular_vagas.py          # Celular: Vagas para revisar, a fila da janela "Revisar vagas" do PC com resumo, anúncio (sem contato) e currículo só no segundo toque, mais Depois, Descartar e Desfazer
├── celular_agenda.py         # Celular: Agenda de entrevistas (as próximas e as "A confirmar" que já passaram, o roteiro do que conferir e os botões Já fiz, Cancelada e Voltar para agendada com segundo toque; Preparar-me abre os treinos de TI)
├── celular_plano.py          # Celular: Plano de estudos da semana (os 7 dias de tarefas curtas de TI com caixinhas para marcar, a sequência de dias seguidos e o link para estudar; o mesmo plano do PC)
├── celular_ritmo.py          # Celular: Ritmo da busca (Urgente, Equilibrado ou Seletivo com um toque, Voltar ao que era e Fui contratado; o Urgente e o Fui contratado só valem no segundo toque)
├── celular_projetos.py       # Celular: Meus projetos (lista, ver, cadastrar, editar e excluir com segundo toque; o mesmo cadastro e as mesmas regras da janela do PC)
├── celular_perfil.py         # Celular: Revisar meu perfil do LinkedIn (cole o título e o Sobre e veja ✔ ou ✘, a nota de 0 a 100 e o que o mercado pede; nada é guardado)
├── celular_indicacao.py      # Celular: Pedir indicação (vagas de empresas onde você conhece alguém, com a mensagem pronta, Já pedi uma vez só e Não quero pedir, e a busca de quem você conhece numa empresa)
├── diagnostico_guiado.py     # Diagnóstico passo a passo: 10 casos de suporte (sem internet, computador lento, impressora, senha, e-mail, Wi-Fi, tela azul, programa, pasta de rede, VPN), cada um uma árvore curta de passos do mais simples ao mais profundo, com 5 partes em cada fim (causa provável, o que fazer, o que dizer ao usuário, o que registrar no chamado e quando escalar para o N2); modo Treinar com 3 opções do que fazer primeiro, ordem pela semente, nota de 0 a 100 e só a melhor nota no banco do app (sem IA, sem internet)
├── diagnostico_guiado_gui.py # Janela do Diagnóstico passo a passo: lista dos 10 casos e botão de treinar; Explorar (escolha o resultado de cada passo até o fim, com Voltar um passo e Recomeçar) e Treinar (rodada de 5 casos com ✔ ou ✘ na hora, botão Próxima, nota e o que revisar)
├── celular_diagnostico.py    # Celular: Diagnóstico passo a passo (lista de casos, árvore passo a passo, rodada de 5 sintomas com ✔/✘, Próxima e nota; o estado vai nos botões)
├── perguntas_recrutador.py   # Perguntas para o recrutador e sinais de alerta: 6 tipos de vaga de TI (suporte, infraestrutura, desenvolvimento, dados, segurança e nuvem), cada um com 15 perguntas em 5 grupos (com o porquê e como é uma boa resposta) e 11 sinais de alerta (o que pode significar e como perguntar), mais 8 perguntas e 6 sinais gerais; roteiro de no máximo 8 perguntas, orientação pela quantidade de sinais e textos para copiar; sem IA e sem internet; só as caixinhas marcadas vão para o banco
├── perguntas_recrutador_gui.py   # Janela do Perguntas para o recrutador: tipos de vaga à esquerda; abas Perguntas (caixinha "Quero perguntar", contador do roteiro e botão Copiar meu roteiro) e Sinais de alerta (caixinha "Percebi isto", orientação e botão Copiar sinais percebidos)
├── celular_perguntas_recrutador.py   # Celular: Perguntas para o recrutador (tipos de vaga, perguntas por grupo com caixinhas, sinais de alerta com a orientação e botões de copiar o roteiro e os sinais)
├── documentacao_ti.py        # Documentação de TI: 6 situações inventadas (2 de runbook, 2 de POP e 2 de post-mortem sem culpados); conferência local, sem IA e sem internet, de seções, comandos, passos, horários, causa raiz, ações com dono e prazo, linguagem de culpa e senha escrita; nota de 0 a 100 com a conta, documento-modelo e modelo em branco; só a melhor nota de cada situação vai para o banco (nunca o texto)
├── documentacao_ti_gui.py    # Janela da Documentação de TI: situações com a melhor nota e o pedido à esquerda; abas Escrever, Resultado (✔ ou ✘ com dica), Modelo (o seu ao lado do modelo, com Copiar) e Tipos de documento (a diferença entre runbook, POP e post-mortem)
├── celular_documentacao_ti.py # Celular: Documentação de TI (lista das situações, pedido e fatos, quadro para escrever e nota com ✔/✘ e modelo na mesma tela)
├── cert_linux_essentials.py      # Banco de 40 questões de treino de LPI Linux Essentials, em 6 domínios, com o porquê de cada resposta (só dados, escritas para o app)
├── cert_itil4.py                 # Banco de 40 questões de treino de ITIL 4 Foundation, em 5 domínios, com o porquê de cada resposta (só dados, escritas para o app)
├── cert_a_plus.py                # Banco de treino da CompTIA A+: 40 questões próprias de suporte técnico (hardware, móveis e impressoras, redes básicas, sistemas, segurança, solução de problemas e atendimento), cada uma com o porquê; só dados, lido pelo Simulado de certificação
├── cert_network_plus.py          # Banco de treino da CompTIA Network+: 40 questões próprias de redes (modelo OSI e TCP, IP e sub-redes, DHCP e DNS, switches, Wi-Fi, segurança de rede e diagnóstico), cada uma com o porquê; só dados, lido pelo Simulado de certificação
├── cert_security_plus.py         # Banco de 40 questões próprias de treino de CompTIA Security+ em 5 domínios, com o porquê de cada resposta (só dados, não é prova oficial)
├── cert_az900.py                 # Banco de 40 questões próprias de treino de Microsoft AZ-900 em 4 domínios, com o porquê de cada resposta (só dados, não é prova oficial)
├── simulado_certificacao.py      # Simulado de certificação: acha os bancos cert_*.py, monta a prova por semente (10, 20 ou 40 questões; de uma certificação ou de um domínio), corrige com nota por domínio e “Revise isto” e guarda as últimas 10 provas de cada certificação (sem IA e sem internet)
├── simulado_certificacao_gui.py  # Janela do Simulado de certificação: escolha da certificação, do tamanho e do domínio, contagem regressiva com painel das respondidas e correção com a nota por domínio
├── celular_simulado_cert.py      # Celular: Simulado de certificação, uma questão por tela, com a nota por domínio, o porquê de cada erro e o que revisar
├── treino_ad_m365.py   # Treino de Active Directory e Microsoft 365: 12 situações inventadas em 3 níveis, opções sorteadas por semente, nota e melhor nota guardada no banco
├── treino_ad_m365_gui.py   # Janela do Treino de Active Directory e Microsoft 365: lista com nível e melhor nota, passo a passo com o porquê na hora e resumo do fim
├── celular_treino_ad.py   # Celular: Treino de Active Directory e Microsoft 365, uma tela por passo, com o estado (passo, acertos e semente) dentro dos botões
├── fila_chamados.py   # Fila de chamados (simulador de plantão): 12 rodadas em 3 níveis, cada uma com 5 chamados inventados de uma clínica; a ordem de referência sai das regras aplicadas aos dados (tabela impacto × urgência, segurança sobe um nível até P1, VIP não muda a prioridade, incidente antes de requisição, prazo e chegada); nota de 0 a 100 pelos pares na ordem certa, o porquê de cada chamado e só a melhor nota de cada rodada no banco do app
├── fila_chamados_gui.py   # Janela do Fila de chamados: rodadas com a melhor nota à esquerda; abas Fila (toque nos chamados na ordem em que atenderia, desfazer e conferir), Resultado (nota com a conta, a sua ordem ao lado da de referência, o porquê de cada chamado e a armadilha) e Como o app decide (regras e tabela impacto × urgência)
├── celular_fila_chamados.py   # Celular: Fila de chamados (lista das 12 rodadas, um botão por chamado, desfazer e conferir; o resultado traz a nota, as duas ordens, o porquê e a armadilha; o estado da rodada vai nos botões)
├── terminal_linux.py   # Praticar terminal Linux: terminal 100% simulado (nada roda no PC) com sistema de arquivos inventado, 19 comandos e 20 missões com dicas e estrelas
├── terminal_linux_gui.py   # Janela do Praticar terminal Linux: lista de missões, terminal, linha de comando, dicas, solução e estrelas
├── celular_terminal_linux.py   # Celular: Praticar terminal Linux, com as mesmas 20 missões (campo de comando, dica, solução e estrelas)
├── plano_de_estudos.py     # Plano de estudos da semana: 7 dias de tarefas curtas (treino, trilha e radar), marcadas por dia, com os dias seguidos
├── plano_de_estudos_gui.py # Janela do plano de estudos: marcar tarefas, barra da semana e sequência
├── revisor_perfil.py       # Revisor do perfil do LinkedIn: confere título e Sobre, dá nota de 0 a 100 e compara com as tecnologias das vagas (a IA só sugere, se você pedir)
├── revisor_perfil_gui.py   # Janela do revisor: cole título e Sobre, veja ✔ ou ✘, a nota e as sugestões
├── pausa_geral.py          # Pausa geral: /parar e /retomar pelo Telegram
├── treino_tecnico.py       # Cartões de TI com repetição espaçada
├── treino_tecnico_gui.py   # Janela do treino técnico
├── artigo_ti.py            # Rascunho de artigo técnico em Markdown para o blog (a IA escreve, você publica)
├── microfone.py             # Treino com voz: grava a resposta pelo microfone (MCI do Windows) e lê a pergunta em voz alta
├── audio_vaga.py            # Vaga por áudio vira texto (Gemini), com teto por dia, e a vaga espera você conferir
├── agenda.py                # Entrevista no Google Agenda e em .ics, dias úteis e feriados, promessas de retorno
├── inbox_monitor.py         # IMAP: busca, associação e classificação das respostas
├── inscricoes_por_email.py  # E-mails da Gupy e dos sites: confirmação, etapa nova ou recusa de cada inscrição
├── linkedin_alertas.py      # Alertas de vagas do LinkedIn lidos do e-mail (o app não entra no LinkedIn)
├── linkedin_automacao.py    # Candidatura simplificada opcional, com limite diário e parada em qualquer verificação
├── leitor_de_links.py       # Lê a página pública dos links de vagas
├── revisita_links.py        # Relê o link das inscrições: anúncio encerrado ou que mudou
├── prioridade_vagas.py      # Prioridade da fila: nota, tipo, região, urgência e respostas reais
├── noticias_ti.py           # Lê os feeds de notícias de TI e separa o que serve para o post
├── post_linkedin.py         # Rascunho do post do dia e conferência do texto (nunca publica)
├── linkedin_api.py          # API oficial do LinkedIn: login e publicação
├── post_automatico.py       # Publicação sem clique: opcional, desligada por padrão, pelo robô no Chrome ou pela API oficial
├── post_navegador.py        # Robô que escreve o post no LinkedIn pelo Chrome (janela à vista, diagnóstico no log); clica em Publicar só com a chave ligada
├── post_redes.py            # Texto do X (resumo de até 280 caracteres, com ou sem o link) e o endereço que abre a caixa de postar
├── x_api.py                 # API oficial do X: login OAuth 2.0 com PKCE (Native App), renovação do token e publicação
├── post_facebook.py         # Robô que escreve o post no Facebook pelo Chrome (perfil próprio); nunca clica em Publicar
├── post_gui.py              # Tela do post: revisar, copiar, publicar e agendar
├── processo_seletivo.py     # Etapas, diário das entrevistas e propostas
├── divergencias_oferta.py   # Anúncio x entrevista x proposta: o que mudou
├── objecoes.py              # Perguntas difíceis do recrutador e respostas montadas dos seus dados
├── salario_liquido.py       # Líquido estimado com as tabelas de 2026 (INSS, IR e vale-transporte)
├── inteligencia_salarial.py # Mediana do salário escrito nos anúncios, por tipo de vaga
├── faixa_salarial.py        # Faixa salarial por cargo de TI (janela em faixa_salarial_gui.py): mínimo, mediana e máximo dos anúncios lidos e a pretensão sugerida
├── provas.py                # Provas e atividades com prazo lidas das mensagens
├── processo_gui.py          # Telas do processo seletivo e da comparação de propostas
├── analise_da_busca.py      # O que dá resposta, recusas, vagas repetidas, mapa, metas e impacto
├── analise_curriculo.py     # Lê o PDF do currículo como um sistema de recrutamento
├── logistica_vaga.py        # Distância estimada por região do DF e do Entorno
├── qualidade_mensagem.py    # Sugestões sobre a mensagem, sem trocar o texto
├── cofre_documentos.py      # Documentos com impressão digital, nunca anexados sozinhos
├── revisao_gui.py           # Revisão pelo teclado, vagas parecidas, salários, feirões, documentos, diário e textos prontos
├── manutencao.py            # Verificação da semana e reparo de um clique (acha o Chrome do app pelo arquivo de trava do perfil)
├── prontidao.py             # Prontidão dos robôs: o que já funcionou de verdade no seu uso e o que ainda não rodou (só lê o banco)
├── ficha_pdf.py             # Ficha de cadastro em PDF do recrutador: acha as perguntas e as bolinhas, sugere as respostas (sem inventar) e grava a cópia preenchida
├── ficha_gui.py             # Tela da ficha em PDF: você confere e completa as respostas antes de gerar a cópia
├── laboratorio_ia.py        # Reler vaga, comparar provedores, versões de prompt e medição
├── laboratorio_gui.py       # Telas do laboratório e da manutenção
├── experimentos.py          # Teste A/B das mensagens: sorteio em blocos e resultado Beta-Binomial
├── explicar_decisao.py      # Por que esta decisão? A da hora e a de agora, critério por critério
├── relatorios_laboratorio.py # Dependência da IA, erros conhecidos, simulação da fila, versões, uso e o dia
├── supervisor.py            # Batimentos das tarefas em segundo plano: ativo, lento ou parado
├── auditoria_ambiente.py    # Pacotes instalados, partes compiladas e o requirements.txt
├── bandeja.py               # Segundo plano: ícone ao lado do relógio e pedido de mostrar a janela
├── atalho_global.py         # Atalhos do Windows: Ctrl+Alt+Shift+V (vaga copiada) e os do formulário, numa thread só
├── injetor_teclado.py       # Ctrl+Alt+Shift+D e R: cola o próximo dado ou a resposta da pergunta copiada no campo em que você clicou
├── motor.py                 # O motor visto de fora da janela: estado e controle no menu do ícone, e a abertura do guardião
├── motor_separado.py        # Motor em processo próprio (opção): lê o Gmail e os sites num segundo processo, ligado à janela por um cano
├── guardiao.py              # Processo separado que abre o app de novo se ele fechar de repente (até 3 vezes por hora); confere de 30 em 30 min
├── servidor_mobile.py       # Página do celular no Wi-Fi de casa (http.server): texto ou foto da vaga, com código e só na rede de casa
├── modo_demo.py             # Modo demonstração: dados fictícios, sem internet e sem as suas contas
├── barra_de_copia.py        # Janelinha com seus dados para colar nos formulários dos sites, o modo inscrição e a maratona
├── modo_inscricao.py        # Pergunta copiada do formulário vira resposta pronta para colar
├── busca_gui.py             # Busca em vagas e candidaturas (Ctrl+F)
├── busca_rapida.py          # Índice de texto do SQLite (FTS5) para a busca
├── lote_presencial.py       # PDF com roteiro e currículos para as vagas presenciais, e a rota
├── painel_da_busca.py       # Meta da semana, saúde do funil e o que o mercado pede
├── novas_funcoes_gui.py     # Aba Novas funções e a lupa do topo: todas as funções do app numa lista, achadas pelo começo do nome
├── inicio_windows.py        # Atalho na pasta Inicializar do usuário
├── fontes_de_vagas.py       # Listas públicas dos sites de vagas, portal da Gupy e feeds RSS, respeitando o robots.txt
├── alertas_palavras.py      # Aviso por palavra-chave: as regras (palavra inteira, "a + b"), a conferência de um texto, o aviso no celular (no máximo 10 por dia, uma vez por vaga) e o histórico
├── alertas_palavras_gui.py  # Janela do Aviso por palavra-chave: as regras com o botão de tirar, o teste com o texto de um anúncio e os últimos avisos
├── agencias_trabalhador.py  # Vagas do dia das Agências do Trabalhador do DF: as ocupações que combinam viram tarefa de comparecimento
├── newsletters_vagas.py     # Alertas de vagas que chegam por e-mail
├── registro_envios.py       # Cópia do que foi enviado: mensagem, currículo e anúncio
├── pacote_entrevista.py     # PDF com tudo para rever antes da entrevista
├── prazos_vaga.py           # Prazo e urgência escritos no anúncio
├── condicoes_vaga.py        # Salário, contrato, jornada, benefícios e exigências escritos no anúncio
├── checklist_envio.py       # Conferência antes de cada envio
├── conferencia_contato.py   # Contato antes de enviar: domínio que recebe e-mail, erro de digitação, DDD e PDF inteiro
├── filtro_golpe.py          # Anúncio que pede dinheiro ou senha não recebe currículo sozinho
├── verificacao_empresa.py   # CNPJ do anúncio: dígitos e cadastro público; domínio do e-mail
├── notificacoes.py          # Avisos no celular, por e-mail ou Telegram
├── telegram_bot.py          # Celular como controle remoto (Telegram): botões para aprovar respostas e vagas, /fila, /hoje, /pausar
├── rede_contatos.py         # Quem eu conheço lá: conexões do LinkedIn, empresas escritas de jeitos diferentes e pedidos de indicação
├── rede_gui.py              # Telas da rede: importar, cadastrar, apelidos de empresa e o pedido de indicação
├── whatsapp_seguranca.py    # Limites de envio, horário e pausa quando a conta corre risco
├── envio_seguro.py          # Envio à prova de queda: no máximo uma vez, conferido depois de uma queda
├── energia.py               # Modo bateria: o que fica para depois no notebook fora da tomada
├── proximas_acoes.py        # O que fazer hoje: junta entrevistas, respostas, tarefas e erros
├── respostas_rapidas.py     # Respostas sugeridas ao recrutador, a partir dos seus modelos
├── textos_prontos.py        # Roteiro do áudio de 1 minuto e nota do convite do LinkedIn, só com os seus dados
├── diario_busca.py          # Diário da busca: tudo numa linha do tempo, com busca e as suas anotações
├── robo_respostas.py        # Robô de respostas: a IA escreve a resposta do recrutador; o simples sai sozinho, o resto espera você
├── robo_gui.py              # O que o robô de respostas fez (e o que espera você)
├── autoria_mensagem.py      # Quem escreveu cada mensagem do WhatsApp: votação de sinais, com "incerto" quando eles discordam
├── vinculo_recrutador.py    # Recrutador de outro número: contatos da candidatura e sugestão de vínculo pela prévia
├── fotografia_pagina.py     # Fotografia da página sem textos nem números, quando um robô não acha uma parte dela
├── curriculo_por_vaga.py    # Reordena o currículo para a vaga, sem criar nada
├── gmail_oauth.py           # Login do Gmail pelo Google (OAuth 2.0 com PKCE), opcional
├── documentos.py            # Planilhas .xlsx e PDFs só com a biblioteca padrão
├── relatorios.py            # Exportação em Excel e PDF e relatório do projeto
├── central_gui.py           # Início: estado dos serviços, números de hoje e atividades
├── logs_gui.py              # Logs do sistema com filtros e cópia sem dados pessoais
├── empresas_gui.py          # Empresas: candidaturas, respostas e histórico
├── followup.py              # Regras e envio de follow-ups (na mesma conversa)
├── silencio.py              # Sem retorno depois de 30 dias, silêncio de um canal e reengajamento
├── temperatura.py           # Resposta quente, média ou fria
├── melhor_horario.py        # Horário em que cada recrutador costuma responder
├── portfolio.py             # Seus projetos e os que combinam com cada vaga
├── automacoes.py            # Agendador em segundo plano (caixa de entrada + follow-ups)
├── curriculo_ia.py          # Texto do currículo (PDF/DOCX), compatibilidade e carta sob medida
├── ia_cliente.py            # Ponto único da IA: escolhe Gemini ou Claude e troca de provedor se um falhar
├── camada_ia.py             # Proteção da IA: máscara dos dados pessoais, prioridade na cota e instruções escondidas
├── dados_com_validade.py    # Disponibilidade, pretensão e horários com prazo para confirmar
├── gemini_api.py            # Cliente da API Gemini (respostas em JSON com schema, troca automática de modelo)
├── claude_api.py            # Cliente da API do Claude (SDK oficial) que traduz partes e schemas do formato do Gemini
├── ia_processing.py         # Análise de vagas (imagem/OCR/texto) e diálogo de revisão do envio
├── lote_gui.py              # Várias vagas coladas de uma vez: a lista e o envio para as marcadas
├── email_manager.py         # Envio SMTP (yagmail), modelos, bloqueios, histórico
├── profile_manager.py       # Perfis de envio + senhas via keyring
├── config_manager.py        # Configurações declarativas (seções, tipos e valores padrão)
├── modo_urgente.py          # Ritmo da busca: Urgente, Equilibrado, Seletivo e Contratado, reversível
├── ui_tema.py               # Tema claro/escuro, tabelas, notificações e diálogos reutilizáveis
├── utils.py                 # Fila thread-safe para a GUI, JSON atômico, log CSV, extração de contatos
├── whatsapp_automation.py   # WhatsApp Web (Selenium): monitora a conversa ("Ler mais", imagens) e envia mensagem + PDF
├── vagas_whatsapp.py        # Separa as vagas de cada mensagem, decide e envia o currículo sozinho
├── conversa_de_volta.py     # Mensagens de volta para quem manda as vagas: faltou o contato, resumo de domingo, boa notícia
├── whatsapp_gui.py          # Página do WhatsApp: ajustes, vagas recebidas e simulador
├── versao_nova.py           # Versão nova no programa instalado: o aviso e o Atualizar agora (baixa, confere o SHA-256, instala e reabre)
└── diagnostico.py           # Verificação do sistema (componentes, bloqueios do Windows, perfis)
tests/                       # 5064 testes automatizados (unittest) com SMTP, IMAP, API do Claude e WhatsApp Web falsos
android/                    # App Android (WebView, sem Gradle): compilar.sh gera o AutoCandidato.apk que a página do celular entrega
scripts/mapa_modulos.py      # Gera docs/mapa_modulos.md (diagrama Mermaid dos imports) e acusa ciclos
scripts/gerar_instalador.py  # Gera o instalador (PyInstaller + Inno Setup) e confere o programa antes de montar
instalador/                  # Script do Inno Setup: instala sem administrador e não apaga dados ao desinstalar
docs/decisoes/               # Registros de decisão (ADRs): contexto, decisão e consequências
```

### Vitrine de engenharia
- **[Mapa dos módulos](docs/mapa_modulos.md)** gerado do próprio código por `scripts/mapa_modulos.py` (com `ast`), agrupado em interface, automação, IA, regras e dados. O GitHub Actions falha se ele estiver desatualizado, e não há ciclo de import no topo dos arquivos.
- **[Registros de decisão](docs/decisoes)**: por que Selenium no WhatsApp Web, SQLite em WAL, a fila entre threads e o Tkinter, a IA atrás de um ponto único, só bibliotecas puras, registro de envios imutável, a IA propõe e o código decide, nada de disfarce, testes sem internet e envio no máximo uma vez.
- **Regras de arquitetura testadas** (`tests/test_arquitetura.py`): os módulos de regra não importam interface, as telas não pilotam o navegador e só o ponto único chama os clientes das IAs (com as exceções documentadas).
- **Testes de propriedade** (`tests/test_propriedades.py`, gerador próprio com semente fixa): o contato devolvido sempre está no anúncio; as datas de "quinta às 14h" e "dia 12" estão sempre certas em qualquer dia do ano; uma frase de golpe sempre marca o anúncio; nenhuma sequência de tentativas passa de 5 envios por hora e 10 por dia pelo WhatsApp, nem sai fora das 7h às 21h; a máscara da IA volta exatamente ao texto original; o líquido estimado nunca passa do bruto. O primeiro teste de golpe já achou um furo real ("compre o kit"), corrigido na 4.16.0.
- No GitHub Actions, além dos testes no Windows: o mapa dos módulos, o ruff e o pip-audit, num job de qualidade em Linux.

### Decisões técnicas
- **Tkinter não é thread-safe**: rede (IA, SMTP, IMAP, OCR, Selenium) roda em threads, e os resultados voltam para a interface por uma **fila processada na thread principal** (`utils.na_ui` / `utils.na_ui_e_esperar`).
- **SQLite com WAL**, uma conexão por operação e trava de escrita. Assim a GUI, o leitor da caixa de entrada e o envio de follow-ups gravam no banco sem conflito.
- **Message-ID próprio em cada envio**: o yagmail gera o mesmo ID para mensagens repetidas. Um ID único permite reconhecer respostas com segurança e encadear follow-ups na mesma conversa.
- **Detecções automáticas nunca regridem o funil** nem sobrescrevem um status final definido por você (regra testada em `candidaturas.pode_atualizar_automaticamente`).
- **IA com saída estruturada** (`responseSchema` no Gemini, `output_config.format` no Claude) e **alternativa local** (palavras-chave) para tudo que precisa funcionar sem chave de API.
- **Dois provedores atrás de uma camada única** (`ia_cliente`): os módulos montam o pedido no formato do Gemini e o `claude_api` traduz para o do Claude (imagens e PDFs em blocos base64, schema em JSON Schema). Sobrecarga, limite de uso e falta de créditos fazem o app tentar o outro provedor; chave inválida não, porque só o usuário resolve.
- Lógica de negócio separada da interface: envio, regras de follow-up, associação de respostas e indicadores são **funções puras testáveis**.
- **Automação com limite de propósito.** Se inscrever nos sites continua sendo um clique da pessoa, e publicar no LinkedIn também, a não ser que ela ligue uma chave que vem desligada: os termos dos serviços proíbem automatizar isso, e a conta vale mais que um post. Os robôs do LinkedIn usam o login feito à mão, não escondem que o Chrome está sendo controlado e param em qualquer verificação. Um teste percorre o código e falha se algo além dessa chave mandar o robô clicar em Publicar.
- **Regras antes da IA, IA antes da pessoa.** Prazo, salário e exigências são lidos por regras, para nada ser inventado. Depois de escrever um post, uma segunda chamada confere os fatos contra a notícia, e a pessoa revisa por último. Esse desenho nasceu de um erro real: um rascunho trocou "perda de R$ 34 bilhões" por "tentativa de invasão", e nenhuma regra pegaria isso.
- **Defeito visto no uso real vira teste.** A página falsa do WhatsApp (`tests/fixtures/whatsapp_falso.html`) imita o site, e o teste novo precisa falhar no código antigo antes de valer. Anúncios reais, sem contato, ficam em `tests/fixtures/casos_reais`.
- **Modo demonstração cortando a rede no processo**, em vez de depender de cada tela lembrar de não enviar.
- **Cobertura sem dependência nova**: `tests/cobertura.py` usa o `sys.monitoring` do Python.

## 🚀 Como executar

Requisitos: Python 3.10+ (testado no 3.14) e Google Chrome (só para o WhatsApp). O Tesseract OCR é opcional.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main_app.py
```

No Windows, rode `criar_atalho.ps1` (botão direito > *Executar com o PowerShell*) para criar um atalho na Área de Trabalho que abre o app sem a janela do terminal. Nesse modo, as mensagens e erros ficam em `autocandidato.log`.

Na primeira execução são criados `config.json`, `profiles.json`, `email_templates.json`, `blocked_emails.json` e `candidaturas.db` (veja os `*.example.json`). Se existir um `log_envios.csv` antigo, ele é convertido e os envios viram candidaturas no funil.

### Configuração
1. **Perfil** (página *Perfis*): seu nome, o seu Gmail e o currículo. Para o app entrar no e-mail, clique em **Entrar com o Google** e permita o acesso (nenhuma senha fica no app), ou use uma **[senha de app](https://myaccount.google.com/apppasswords)** (não a senha normal; o botão *Como criar a senha de app* mostra os passos). Depois, use *E-mail de teste para mim* e *Testar caixa de entrada*. A mesma autorização serve para enviar (SMTP) e para ler as respostas (IMAP). Na primeira vez que o app abre, ele vai sozinho para essa página e explica os passos.
2. **Gemini** (opcional, recomendado, gratuito): gere uma chave em <https://aistudio.google.com/apikey> e guarde como variável de ambiente:
   ```bash
   setx GEMINI_API_KEY "sua-chave"
   ```
3. **Claude** (opcional, pago): alternativa ao Gemini, útil quando os servidores do Google estão sobrecarregados.
   - Entre em <https://platform.claude.com> (crie a conta se precisar), abra a página [API keys](https://platform.claude.com/settings/keys) e clique em *Create key* (escolha um workspace, como o *Default*). A chave começa com `sk-ant-` e só aparece uma vez.
   - Contas novas costumam ganhar um pouco de crédito grátis para testar. Depois disso o uso é pago: compre créditos na página *Billing* do mesmo site.
   - Guarde a chave como variável de ambiente (ela tem prioridade sobre o campo em *Configurações*):
     ```bash
     setx ANTHROPIC_API_KEY "sua-chave"
     ```
   - Em *Configurações*, escolha **Claude** em *Provedor de IA*, escolha o modelo e clique em **Testar** ao lado da chave. Se funcionar, a chave, o modelo e o provedor são salvos.

   Preço por milhão de tokens, em dólares (outubro de 2026; confira a [tabela de preços](https://platform.claude.com/docs/en/about-claude/pricing)):

   | Modelo | Entrada | Saída | Indicado para |
   |---|---|---|---|
   | `claude-opus-5-5` (padrão) | 4,00 | 20,00 | Melhor qualidade |
   | `claude-sonnet-5-5` | 2,00 | 10,00 | Equilíbrio entre qualidade e preço |
   | `claude-haiku-5-5` | 0,10 | 0,50 | Menor custo (pedidos de até 100 mil tokens) |

   Para ter uma ideia: analisar uma vaga, calcular a compatibilidade e escrever a carta usa cerca de 17 mil tokens de entrada e 2 mil de saída, algo como US$ 0,11 com o Opus, US$ 0,05 com o Sonnet e menos de US$ 0,01 com o Haiku (estimativa; o consumo real aparece no site).

   A opção *Se o provedor falhar (sobrecarga ou cota), usar o outro* (ligada por padrão) faz o app tentar o outro provedor quando o escolhido está sobrecarregado ou sem cota, desde que ele também tenha chave. Com o Gemini como principal, isso pode gerar algum gasto no Claude.
4. **Follow-up e caixa de entrada**: ajuste dias, limite e frequência em *Configurações*. Por padrão, o app **pede confirmação** antes de enviar follow-ups.

### Testes

`tests/test_funil_completo.py` conta o caminho inteiro: a vaga chega, o currículo sai, o recrutador responde, a entrevista fica para confirmar e o follow-up não incomoda. Só o SMTP, o IMAP e a IA são falsos.
```bash
cd tests
python -m unittest discover -s . -p "test_*.py"
python cobertura.py
```
O segundo comando grava [docs/cobertura.md](docs/cobertura.md): hoje, 78% das linhas de `modules/`. A suíte leva cerca de 30 minutos, porque parte dela abre o Chrome numa página falsa do WhatsApp.

### Gerar o instalador
Precisa do PyInstaller (`pip install pyinstaller`) e do [Inno Setup 6](https://jrsoftware.org/isdl.php).
```bash
python scripts/gerar_instalador.py
```
O resultado é `instalador/saida/AutoCandidato-Setup-<versão>.exe`. Antes de montar o instalador, o script roda uma cópia do programa com `--conferir-pacotes` (cada parte carrega, o cofre de senhas é o do Windows, o Selenium Manager veio junto) e recusa arquivos de dados pessoais. O programa instalado guarda os dados na própria pasta (`%LOCALAPPDATA%\Programs\AutoCandidato`). Desinstalar tira o atalho de abrir com o Windows e as tarefas do Agendador que apontam para ele, mas não apaga os dados.

**Login do Google no instalador (opcional).** Para quem instala entrar no Gmail com um clique, sem senha de app, o instalador leva o cliente OAuth do app:
1. No [Google Cloud](https://console.cloud.google.com/), crie um projeto e configure a tela de consentimento: público *Externo*, escopo `https://mail.google.com/` e o app publicado (*Em produção*; em *Teste*, o login vence em 7 dias).
2. Em *Clientes*, crie um cliente do tipo *App para computador* e baixe o JSON.
3. Salve como `cliente_google.json` na pasta do código (ele fica fora do Git) ou passe `--cliente-google <arquivo>` ao `gerar_instalador.py`.

Enquanto o Google não verificar o app, até 100 pessoas podem entrar, e elas veem o aviso "O Google não verificou este app" (o app explica o que clicar). Para passar disso, o Google pede a verificação do app, com uma auditoria de segurança paga.

## 🔒 Privacidade
- **Fica só no seu computador:** candidaturas, conversas, vagas, configurações, senhas e chaves. O app não usa servidor na internet: nada vai
  para quem fez o app.
- **Vai para a IA que você escolheu (Gemini ou Claude):** o anúncio, o currículo e as mensagens dos recrutadores, quando o app precisa escrever
  ou entender um texto. Antes de sair, e-mails, telefones, CPF, links de perfil do LinkedIn e o seu nome viram marcas (`[TEL_1]`, `[MEU_NOME]`)
  e voltam ao valor real só no seu computador (Configurações > IA, ligado de fábrica). A imagem de um anúncio vai como é.
- **Na chave grátis do Gemini**, o Google pode usar o que recebe para melhorar os produtos dele, e revisores humanos podem ler: os
  [termos](https://ai.google.dev/gemini-api/terms) pedem para não mandar dado pessoal, e é por isso que existem as marcas. Com chave paga
  (Gemini num projeto com faturamento, ou Claude), o pedido não é usado para isso.
- **As contas são suas:** o app lê e envia pelo seu Gmail e, se você ligar, pelo seu WhatsApp Web, sempre no seu computador. Os termos desses
  serviços valem para quem usa, e o risco de bloqueio da conta também: por isso os envios automáticos vêm desligados. Avisos pelo Telegram e
  posts no X só saem se você ligar.
- **Para apagar tudo:** saia pelo ícone perto do relógio (Sair) e apague a pasta de dados (na página Logs, o botão 📂 Abrir pasta mostra qual
  é). As senhas e chaves ficam no Gerenciador de Credenciais do Windows: em Painel de Controle > Gerenciador de Credenciais > Credenciais do
  Windows, remova as que têm "AutoCandidato" no nome. Para guardar uma cópia antes, use Configurações > Backups > Exportar tudo (.zip), que
  não leva senhas nem chaves.
- `config.json`, `profiles.json`, `candidaturas.db`, currículos e logs estão no `.gitignore`. Nunca publique esses arquivos.
- A leitura da caixa de entrada é somente leitura e considera apenas e-mails relacionados às suas candidaturas. O conteúdo de uma resposta só é enviado à IA escolhida (Gemini ou Claude) se a classificação por IA estiver ativada.
- O relatório de diagnóstico mascara chaves, e-mails e telefones. O pacote exportado não leva senhas, e os documentos pessoais ficam só no seu computador.

## ⚠️ Limitações conhecidas
- O WhatsApp Web muda sem aviso. O app tem alternativas para os principais seletores e avisa no log, mas a automação depende de uma tela que não é uma API. Usar o número pessoal assim tem risco de bloqueio: por isso os limites, o horário comercial e a pausa automática.
- As notas de compatibilidade e a distância são estimativas, feitas para ordenar a fila, nunca para descartar vaga.
- Testado no Windows 11. O envio usa Gmail: contas pessoais da Microsoft não aceitam senha de app em SMTP.
- O app só trabalha com o computador ligado. O post agendado fica no próprio LinkedIn, então sai mesmo com ele desligado.
- Por padrão o motor e a janela continuam no mesmo processo (o guardião é que é separado): uma queda leva os dois, e o guardião reabre em uns 15 segundos. A opção "Motor em processo separado" (Configurações > Geral) tira desse processo a leitura do Gmail e dos sites; o WhatsApp e o Chrome seguem na janela.
- Áudio do WhatsApp só vira texto se a página já tiver o arquivo: o app não aperta o play. Os atalhos do formulário colam no campo da
  janela da frente; programa aberto como administrador não aceita a colagem.
- O robô de respostas escreve com a IA e pode errar o tom. Por isso só o simples sai sozinho, e nada que confirme, aceite ou traga um número fora dos seus dados sai sem você.
- O instalador não tem assinatura digital (o certificado é pago): na primeira vez o Windows mostra um aviso, e alguns antivírus estranham programas feitos com PyInstaller.

## 🗺️ Próximos passos
- Assinar o instalador com um certificado de código, para o Windows não avisar na primeira vez
- Levar a leitura de vagas para mais fontes do DF, conforme os sites abrirem feeds

## 📄 Licença
MIT: pode usar, copiar e modificar, mantendo o aviso do arquivo [LICENSE](LICENSE). O app automatiza contas suas (Gmail, WhatsApp, LinkedIn):
os termos desses serviços valem para quem usa, e o risco de bloqueio da conta também.
