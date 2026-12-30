# Pedido de sugestões: AutoCandidato (app de candidaturas automáticas)

Você vai me ajudar como consultor de produto e de engenharia. Abaixo está o contexto completo de um aplicativo que eu
uso todos os dias na minha busca de emprego. Em três rodadas, você e outras IAs me mandaram listas de sugestões (mais de 150). O
Claude Code implementou as duas primeiras nas versões 3.0.0 a 4.6.0, e a terceira está entrando aos poucos desde a 4.7.0 (o que já
existe está na seção 2).

Agora quero **sugestões novas**. Não repita o que já existe: se for mexer em algo pronto, diga o que falta e por quê.
Depois eu vou mandar as que eu escolher para o Claude Code, que programa direto no meu computador.

---

## 1. Quem sou eu e qual é o objetivo

- Sou desenvolvedor júnior, estou no último ano de Sistemas de Informação e **procuro emprego no Distrito Federal e
  no Entorno** (aceito vagas de TI e também administrativas, de estoque e de atendimento, porque preciso trabalhar logo).
- Minha mãe vê vagas o dia inteiro (grupos, Instagram, sites) e me manda tudo pelo **WhatsApp** (o contato dela se chama
  "Rainha"). As mensagens chegam como texto, como várias vagas numa mensagem só ou como **imagem/cartaz**.
- Eu quero me candidatar a **tudo** sem perder tempo: só recuso depois, na entrevista, se a vaga for ruim.
- O projeto também é **portfólio** (vai para o GitHub e para o currículo), então código limpo e testes importam.

## 2. O que o app já faz (versão 4.21.3)

**Implementado nas rodadas anteriores (não sugira de novo)**
- Padrões de sucesso, aprendizado com recusas, vagas repetidas, agências, mapa de oportunidades, metas com histórico, impacto do projeto, relatório em PDF, distância por região, teste do PDF do currículo, qualidade da mensagem,
  currículo rápido, cofre de documentos, revisão pelo teclado, duplicatas lado a lado, perdidas por prazo, feirões, conta de e-mail reserva, verificação semanal, reparo de um clique, importar pacote, ícone na bandeja,
  modo demonstração, reler vaga, comparar Gemini e Claude, versões de prompt, medir a leitura da IA, casos reais nos testes e cobertura.
- Rascunho diário de post no LinkedIn a partir de notícias de TI, com conferência do texto; por padrão quem publica é a pessoa, porque o LinkedIn proíbe automatizar postagens: o robô do Chrome escreve o post na caixa de publicação e a pessoa clica em Publicar. Há uma chave desligada para publicar sozinho, pelo robô ou pela API oficial. Etapas do processo seletivo,
  diário das entrevistas e comparação de propostas.
- Barra de inscrição com meus dados e respostas prontas para colar nos formulários dos sites, habilidades que faltam no currículo, aprovação em lote, busca em tudo, trajeto,
  assinatura, exportar tudo num .zip, painel com meta da semana, saúde do funil, mercado do DF e texto para o LinkedIn, feirão numa linha só e abrir junto com o Windows.
- Busca nos sites: de 3 em 3 horas lê as listas públicas de vagas do DF na Gupy, Vagas.com, Catho, BNE, Empregos.com e InfoJobs, as do Entorno na Gupy (por cidade) e no BNE e o feed do blog Hora do Emprego DF, sem login e respeitando o robots.txt. 'Tipos de vaga que você procura' (vazio = todos) vale para os sites e para 'Enviar todas as pendentes'. A vaga do feed com e-mail ou WhatsApp no anúncio espera o "Enviar agora".
  As vagas do dia das Agências do Trabalhador do DF (tabela por ocupação das notícias do SouBrasília) viram tarefa de comparecimento com as ocupações que combinam comigo.
  Depois de um aviso de risco do WhatsApp, o modo recuperação deixa metade do limite por 48 horas.
  A vaga boa vira tarefa com o link. Também aceita feeds RSS, mas os sites brasileiros testados não têm feed. Indeed, Jooble e Solides bloquearam a leitura.
- Alertas de vagas por e-mail, só dos domínios da minha lista. Nota das vagas dos sites só com o Gemini grátis, com limite diário e sem cair no provedor pago.
- Registro do que foi enviado (mensagem, cópia do currículo e anúncio com imagem), que o banco não deixa alterar, e pacote da entrevista em PDF com dossiê da empresa.
- Fila de próximas ações na página Início: entrevistas, respostas, agradecimentos, tarefas, vagas perto do prazo e erros, com abrir, feito e adiar.
- Prazo e urgência lidos do anúncio: vaga urgente não espera a janela da fila, vaga vencida espera minha conferência.
- Condições da vaga lidas do texto, sem IA: salário, contrato, jornada, benefícios, modalidade e exigências.
- Conferência antes de cada envio: currículo, destino, assunto pedido e campos sem preencher.
- Respostas sugeridas ao recrutador, com agradecimento depois da entrevista, enviadas pelo app com um clique.
- Robô de respostas: a IA escreve a resposta de cada recrutador com os meus dados. Com a chave ligada, o simples sai sozinho (cumprimento, pergunta que os meus dados respondem, pedido de currículo, recusa, resposta de espera de um convite) e o resto espera o meu clique, com aviso no celular. Antes de mandar, confere se eu já respondi pelo celular (na conversa do WhatsApp e na pasta de enviados do Gmail); mensagem de mais de 12 horas, número ou link que não está nos meus dados e palavras de quem confirma ou aceita esperam por mim.
- Roteiro do áudio de 1 minuto para quando o recrutador pede "um áudio se apresentando", nota do convite de conexão do LinkedIn (até 280 caracteres) e diário da busca (tudo numa linha do tempo, com busca e anotações).
- Recrutador de outro número: os celulares do anúncio e da assinatura dos e-mails viram contatos da candidatura; conversa ou e-mail de quem não recebeu currículo, com cara de recrutador, vira sugestão de vínculo para eu confirmar (só a prévia da lista é lida). Autoria de cada mensagem por votação de sinais, com "incerto" quando eles discordam (a mensagem espera a minha decisão). Áudio e ligação perdida de recrutador viram "Retornar contato". Fotografia da página sem textos quando um robô não acha uma parte dela, e um canário ao abrir o WhatsApp.
- Aprovar pelo celular (bot do Telegram): respostas do robô que esperam por mim e vagas duvidosas chegam com botões (Enviar, Editar, Depois 2h, Descartar), com os comandos /fila, /hoje, /pausar e /retomar; botões assinados com HMAC, só o meu chat é atendido e o app confere tudo de novo antes de enviar. Faxina antes do GitHub (`faxina.py`): chaves, meus dados, contatos reais do banco, CPF e arquivos proibidos, com gancho de pre-commit e passo no GitHub Actions; os testes usam números de exemplo.
- Conferência do contato antes de enviar (MX por DNS sobre HTTPS, erros de digitação e de leitura do cartaz, DDD, PDF cortado): contato com dúvida espera o meu clique. Entrevista confirmada vira link do Google Agenda e .ics; promessa de retorno lida na resposta do recrutador (dias úteis e feriados do DF) vira "Cobrar retorno" com o acompanhamento pronto. Conversa de volta com a Rainha (faltou o contato, resumo de domingo, boa notícia), sempre como rascunho.
- Horários livres da minha agenda da semana para o robô propor (sempre esperando o meu clique), conflito entre entrevistas e rascunho de confirmação no dia. E-mails da Gupy e dos sites atualizam as inscrições. Rede de contatos (Connections.csv do LinkedIn) e pedidos de indicação, sem IA. Vaga encaminhada para o bot do Telegram (texto ou foto) entra como as da Rainha.
- Camada de proteção da IA no ponto único: máscara de e-mails, telefones, CPF e nome (voltam na resposta; contato inventado sai), prioridade na cota do dia (recrutador e vagas da Rainha primeiro) e sinal de instrução escondida em anúncio ou mensagem. Respeito a "somente por e-mail/WhatsApp" e a "não me envie mais mensagens" (contato suspenso). Disponibilidade, pretensão e horários com validade.
- "Sem retorno" depois de 30 dias (volta se responderem), aviso de canal em silêncio, reengajamento depois de 30 dias, link das inscrições revisitado (encerrado ou mudou), provas com prazo lidas das mensagens, protocolo da inscrição e origem de cada contato (texto da vaga, fim da mensagem, imagem, página).
- Salário líquido estimado (tabelas de 2026) e mediana do salário dos anúncios por tipo; conferência anúncio x entrevista x proposta; notas da entrevista e aba Objeções; temperatura da resposta (as quentes primeiro); portfólio de projetos por vaga; melhor horário de cada recrutador; chance de resposta dos envios parecidos; mudança no mercado e empresas que contratam sempre.
- Modo inscrição (pergunta copiada do formulário vira resposta, com banco de respostas aprovadas) e maratona de inscrições; treino falado (áudio transcrito, vícios e ritmo); ritmo da busca reversível; envio à prova de queda (e-mail conferido pelo Message-ID na pasta Enviados; WhatsApp que começou vira "resultado incerto"); CNPJ do anúncio conferido; busca com FTS5; lote presencial com rota; modo bateria.
- Vitrine de engenharia: mapa dos módulos gerado do código, registros de decisão, regras de arquitetura e testes de propriedade; teste A/B das legendas; supervisor de tarefas; auditor do ambiente; "Por que esta decisão?"; relatórios do laboratório (dependência da IA, erros conhecidos, simulação da fila, versões, uso, o dia, recursos em ensaio). Proteção contra a escala zero do monitor.
- Vagas diferentes do mesmo contato não são tratadas como repetidas: saem um dia depois do último envio.
- Recrutador salvo nos contatos é reconhecido pelo nome da conversa.
- Fila do dia por prioridade: nota + tipo de vaga + região + taxa real de resposta; os últimos envios do dia ficam reservados
  para as vagas melhores.
- Vagas duvidosas não saem sozinhas: dois contatos, baixa confiança da IA, nota no limite ou anúncio parecido com outro.
- Confiança da IA em cada leitura, motivos de recusa nos gráficos e resumo do dia ao abrir.
- Nova tentativa automática para e-mail e WhatsApp que falham, com desistência e aviso depois de 3 tentativas.
- Página Início (estado do WhatsApp, Gmail, IA, banco e LinkedIn), página de Logs com filtros, relatório de diagnóstico
  que esconde e-mails, telefones e chaves, página de Empresas e Configurações separadas em abas.
- Exportação em Excel e PDF, backup com restauração conferida e relatório do projeto para o GitHub.
- Modelos por tipo de vaga (mensagem do WhatsApp, modelo de e-mail e texto-base da carta) e modelo de IA por tarefa.
- Modo assistido do WhatsApp, leitura de todas as conversas e fechar o app concluindo a fila.
- Leitura da página pública dos links de vagas (Gupy, Indeed, LinkedIn e outros) e alertas do LinkedIn lidos do e-mail.
- Candidatura simplificada no LinkedIn: opcional, desligada por padrão, com limite diário, só com formulário já preenchido e
  parada em qualquer verificação. Ligada, começa em ensaio (vai até o botão Enviar candidatura e para, sem enviar); depois de 3 ensaios
  seguidos sem erro do robô, o app avisa que dá para escolher Valendo.
- Currículo por vaga: reordena as minhas seções e acrescenta o objetivo com o cargo, conferindo linha por linha que nada foi inventado.
- Login do Gmail por OAuth 2.0 com PKCE, opcional, sem bibliotecas novas.
- Teste de ponta a ponta do funil e planos alternativos quando o WhatsApp Web muda (atalho de busca, Enter na legenda, colar o arquivo).
- Atalho do Windows (Ctrl+Alt+Shift+V) e item no ícone para analisar a vaga copiada de qualquer programa; treino de entrevista com voz (a voz
  do Windows lê a pergunta e o microfone grava a resposta, com o áudio apagado depois da transcrição); janela 'O que a IA vê' (o texto com as
  marcas no lugar dos meus dados); fotografia do WhatsApp sob pedido; assunto pedido pelo anúncio preenchido com o meu nome (o que só eu sei
  espera a minha revisão); idade pela data de nascimento (a IA não chuta); nova tentativa quando o Windows bloqueia o ChromeDriver por um
  tempo; site que recusa o app fica 24 horas sem ser lido; resposta do robô interrompida pelo fechamento do app volta para mim.
- Atalhos do formulário: Ctrl+Alt+Shift+D cola o próximo dado meu no campo em que cliquei (a barra de inscrição mostra qual vem) e
  Ctrl+Alt+Shift+R cola a resposta da pergunta que copiei; é um Ctrl+V comum, sem Enter e sem enviar nada. Vaga por áudio vira texto pelo
  Gemini (Telegram, arquivo no PC ou o áudio que a página do WhatsApp já baixou, sem apertar o play) e sempre espera a minha conferência.
  O menu do ícone mostra o estado do motor (e o /estado do Telegram), com pausar, retomar e verificar agora; um guardião separado reabre o
  app se ele fechar de repente (até 3 vezes por hora, nunca quando eu fecho pelo Sair).
- Página do celular no Wi-Fi de casa (opcional, http.server): o celular manda texto ou foto de vaga com um código de 6 números; só
  aparelhos da rede de casa, cookie SameSite e um cabeçalho próprio contra sites de fora, 5 erros travam por 15 minutos, 30 vagas por hora.

**Vagas do WhatsApp no automático**
- Opcional: lê todas as conversas, mas só abre a que fala de vaga ou traz link de site de vagas. Conversa comum não é aberta nem
  vai para a IA ou para o log; fotos só de quem eu escolher; vaga de outras pessoas espera meu clique, salvo se eu ligar o envio sozinho.
- LinkedIn: o app só entra na minha conta pelos robôs opcionais (candidatura simplificada e post), com o login que eu faço no Chrome. Lê no e-mail os alertas de vagas, dá nota pelo título e
  deixa na tabela para eu me candidatar no site. Link de vaga recebido no WhatsApp vira tarefa de inscrição.
- Abre o WhatsApp Web no Chrome (Selenium), entra sozinho na conversa da Rainha e lê cada mensagem nova, inclusive as
  longas ("Ler mais") e as imagens. Com 'Ler mensagens antigas', sobe a conversa até um dia escolhido e analisa o que ficou para trás. Leva de vagas
  maior que a tela também é lida inteira, subindo a conversa. No texto colado, várias vagas viram uma lista para enviar para todas.
- Ignora as minhas próprias mensagens e a conversa do dia a dia (nem chega à IA), e não analisa duas vezes a mesma vaga
  encaminhada de novo.
- Separa as vagas de cada mensagem, descobre o cargo, a empresa, o **assunto exigido pelo anúncio** e o contato
  (e-mail ou WhatsApp). A IA nunca pode inventar contato: só vale o que aparece no texto.
- **Envia o currículo sozinho**:
  - **por e-mail** (Gmail/SMTP), com o assunto pedido e uma **carta sob medida escrita pela IA**;
  - **pelo WhatsApp**, quando o anúncio pede: abre a conversa do recrutador pelo número e manda o **PDF do currículo
    com a mensagem de apresentação na legenda** (o PDF vai primeiro; a confirmação vê a mensagem nova aparecer na
    conversa e sair do relógio, sem depender do nome dos ícones de tique, que o WhatsApp muda).
- **Proteção da conta do WhatsApp**: envios só das 7h às 21h, limite por hora (5) e por dia (10); o que não pode sair
  fica **agendado** e sai sozinho depois. Pausa automática quando aparece um aviso de conta restrita/banida ou quando
  dois envios seguidos falham (faixa na tela, histórico de alertas e botão "Retomar envios").
- **Respostas dos recrutadores pelo WhatsApp** entram no funil: o app abre só a conversa de quem recebeu o currículo,
  classifica a resposta, sugere a entrevista se houver data e deixa a conversa não lida de novo.
- **Filtro anti-golpe** (taxa, kit, Pix, senha/código, ganho fácil) e **mesma vaga por outro contato** não são enviados.
- **Resumo da semana**, **planilha para o Excel**, **cópia de segurança diária** do banco e **avisos no celular** por
  e-mail para mim mesmo (opcional: bot do Telegram). Memória das respostas da IA (a mesma pergunta não gasta cota).
- **Desempenho** (gráficos de candidaturas por semana e taxa de resposta por canal e por tipo), **revisar o e-mail
  antes de enviar**, follow-up pelo WhatsApp (opcional) e follow-up por e-mail escrito pela IA (opcional).
- **Treinar entrevista**: simulador com uma pergunta por vez e avaliação da minha resposta (nota, o que melhorar e uma
  versão melhor, sem inventar experiências).
- **Tipos de vaga** (TI, Administrativo, Atendimento, Operacional), classificados pela IA ou pelo cargo: cada tipo tem
  nota mínima e currículo próprios, e a nota e a carta usam a régua do tipo (vaga de estoque não é julgada como vaga de TI).
- **Vagas sem e-mail nem WhatsApp viram tarefas**: link de inscrição (Gupy, formulário) ou "comparecer com currículo"
  (inclusive feirões), com local e horário copiados do anúncio, botão para abrir o link e "Já fiz" (entra no funil).
- Proteções: não repete destinatário, lista de bloqueio, filtros de palavras obrigatórias/proibidas, nota mínima por
  tipo (hoje em 0 = envia todas), limite por dia (20 no total e 10 pelo WhatsApp), intervalo aleatório entre envios pelo
  WhatsApp, botão de envio automático (ligado envia sozinho; desligado espera eu aprovar). Falha passageira no WhatsApp
  tenta de novo sozinha, até 3 vezes de 30 em 30 minutos, e só então avisa. Se um aviso do WhatsApp Web travar a tela, o monitor
  fecha com Esc, clica pelo JavaScript e, com erros seguidos, recarrega a página.
- Tabela "Vagas recebidas" com o tipo, a decisão e o motivo de cada vaga, botões "Enviar agora", "Enviar todas as
  pendentes", "Abrir WhatsApp" (alternativa manual: deixa o currículo copiado para colar com Ctrl+V) e um simulador.

**Analisar vaga manualmente**
- Ctrl+V de uma imagem copiada do WhatsApp (sem salvar o arquivo) ou de um texto; também carrega arquivo de imagem.
- A IA lê a imagem, resume a vaga, acha e-mail e telefone e abre a revisão do e-mail (com nota de compatibilidade e
  botão para gerar a carta sob medida).

**Funil de candidaturas**
- Cada envio vira uma candidatura com status (Enviado → Respondeu → Entrevista → Oferta, ou Recusado/Não entregue),
  linha do tempo, notas, indicadores (taxa de resposta, entrevistas) e filtros.
- Lê a caixa de entrada do Gmail (IMAP, só leitura) e classifica as respostas (entrevista, recusa, proposta) com IA ou
  palavras-chave; detecta e-mail não entregue e resposta automática.
- Follow-up automático por e-mail depois de X dias sem resposta, na mesma conversa (com o currículo de novo).
- **Entrevistas**: quando o recrutador responde "quinta às 14h", a entrevista fica marcada para eu confirmar; faixa de
  próximas entrevistas, aviso na tela algumas horas antes e **"Preparar entrevista"** (perguntas para treinar com
  sugestões de resposta baseadas só no meu currículo, perguntas para o recrutador, o que estudar e dicas para o dia).

**Outros**
- IA à escolha: Google Gemini (gratuito, com troca automática de modelo quando um está sem cota ou sobrecarregado) ou
  Claude (pago), com um caindo para o outro se falhar.
- Vários perfis (remetente, assinatura, currículo), senha no Gerenciador de Credenciais do Windows; as chaves de API das Configurações
  também (o config.json guarda vazias).
- Verificação do sistema (componentes, bloqueios do Windows, Chrome, IA), modo claro/escuro, atalho na área de trabalho.
- Currículo em PDF de uma página (convertido do Word).

## 3. Como é feito (tecnologia)

- **Python 3.14**, app de desktop com **CustomTkinter**, Windows 11.
- **SQLite** (modo WAL) para candidaturas, eventos, vagas recebidas e mensagens já processadas.
- **Selenium + Chrome** para o WhatsApp Web (perfil próprio do Chrome mantém o login do QR Code).
- **yagmail/SMTP** para enviar e **IMAP** para ler o Gmail (senha de app).
- **Gemini REST API** (respostas em JSON com schema) e **SDK oficial do Claude**, atrás de uma camada única.
- Threads para tudo que é rede; os resultados voltam para a interface por uma fila (Tkinter não é thread-safe).
- **5064 testes automatizados** (unittest, também no GitHub Actions) com SMTP, IMAP, API do Claude e uma **página falsa do WhatsApp Web**
  (Chrome invisível) para testar o monitor e o envio sem usar a minha conta. O banco tem versão e migração automática
  (com cópia de segurança antes de mudar a estrutura).

Módulos principais: `main_app.py` (janela), `whatsapp_automation.py` (WhatsApp Web), `whatsapp_seguranca.py`
(horário, limites e pausas), `vagas_whatsapp.py` (decisão, agenda e envio das vagas), `whatsapp_gui.py`, `categorias_vaga.py` (tipos de vaga), `entrevistas.py` (data sugerida e
preparação), `ia_processing.py` (análise manual), `curriculo_ia.py` (compatibilidade e carta),
`ia_cliente.py`/`gemini_api.py`/`claude_api.py`, `email_manager.py`, `inbox_monitor.py`, `linkedin_alertas.py`, `followup.py`,
`candidaturas.py` (banco), `candidaturas_gui.py`, `config_manager.py`, `diagnostico.py`.

## 4. Limitações e dores de hoje

- O WhatsApp Web muda o HTML de vez em quando e pode quebrar a leitura ou o envio (uso várias alternativas de seletor).
- O anexo depende de a página estar desenhando: o WhatsApp fecha a prévia e só cria a mensagem depois de um
  `requestAnimationFrame`, que não roda com a janela minimizada. O app liga `Emulation.setFocusEmulationEnabled` só
  durante o anexo e, se mesmo assim não houver quadros, mostra a janela até o fim do envio.
- O app só funciona com o **PC ligado e o app aberto** (o monitor inicia sozinho quando o app abre). O motor e a janela continuam no
  mesmo processo (a opção `motor_em_processo_proprio`, desligada, tira dele só a leitura do Gmail e dos sites: `modules/motor_separado.py`):
  o guardião reabre o app em uns 15 segundos se ele cair, mas uma queda ainda interrompe o que estava no meio.
- Áudio do WhatsApp só vira texto se a página já tiver o arquivo (o app não toca o áudio); sem prova ainda no WhatsApp de verdade, que
  provavelmente só baixa o áudio no play: o normal deve ser o aviso para eu ouvir no celular.
- Recrutador que escreve de outro número só é reconhecido se o número estava no anúncio ou na assinatura do e-mail, ou se eu confirmar a
  sugestão do app, feita só pela prévia da lista de conversas. Ainda sem prova no WhatsApp de verdade.
- O WhatsApp Web não marca mais as minhas mensagens como "enviadas por mim" de um jeito confiável: em 03/11 o app leu a legenda do meu
  currículo como resposta do recrutador. Hoje ele reconhece pelo texto que ele mesmo mandou, pelo meu nome e por um caractere invisível de
  direção que só as minhas mensagens têm dentro da conversa (na lista de conversas, todas têm). Desde a 4.7.0 ele decide por votação desses
  sinais e do lado da tela (este ainda sem prova no WhatsApp de verdade) e, quando eles discordam, pergunta para mim.
- O robô do post no LinkedIn não achou a caixa de publicação de verdade de 03 a 05/11 (a página dele foi escrita de memória). Com a
  fotografia limpa da página real (06/11), a 4.16.1 passou a achar a caixa nova, e em 08/11 ele publicou sozinho pela primeira vez. Essa
  fotografia virou teste de contrato: se o robô deixar de achar o campo nela, o teste quebra.
- Fora a candidatura simplificada do LinkedIn, inscrições por link são manuais: o app lê a página e dá a nota, e eu preencho o site.
- Ainda sem prova na vida real: robô da candidatura simplificada do LinkedIn, leitura dos alertas do LinkedIn, login OAuth, a sugestão de
  recrutador novo e a votação de quem escreveu. O robô de respostas já respondeu recrutadores de verdade em 05/11, e o robô do post
  publicou sozinho em 08/11.
  Esses recursos foram testados só com páginas e servidores falsos.
- Mandar muitas mensagens pelo WhatsApp para números desconhecidos pode fazer o WhatsApp bloquear a conta (o app
  limita, espalha e pausa os envios, mas o risco não some).
- O Gemini gratuito tem cota diária; o Windows tem o "Controle Inteligente de Aplicativos" ligado, que bloqueia
  bibliotecas Python novas que tenham partes compiladas não assinadas e, às vezes, o ChromeDriver por um tempo (em 09/11, por duas horas):
  o app tenta de novo depois de 2, 5, 10, 15 e 30 minutos.
- O OAuth do Gmail exige que eu crie um projeto no Google Cloud; sem isso, continua a senha de app.

## 5. Restrições para as sugestões

- Precisa rodar no meu Windows, de graça (no máximo o Gemini gratuito; o Claude é opcional).
- Nada de disparo em massa ou spam: só me candidatar a vagas que alguém divulgou.
- Nada de burlar CAPTCHA, verificações ou bloqueios de nenhum site.
- Prefira bibliotecas puras em Python (o Windows pode bloquear as que têm partes compiladas novas).
- Não quero perder o que já funciona: cada sugestão deve dar para fazer em etapas, com testes.

## 6. O que eu quero de você

Me dê **de 15 a 20 sugestões NOVAS**, das mais valiosas para conseguir emprego rápido até as que deixam o projeto mais bonito
para o portfólio. Pense em: mais candidaturas com menos esforço, mais respostas e entrevistas, acompanhamento das
entrevistas, menos erros, segurança da minha conta, experiência de uso e qualidade do código.

Para **cada sugestão**, responda neste formato:

1. **Título curto**
2. **Por que vale a pena** (qual problema resolve, com um exemplo do meu dia a dia)
3. **Como funcionaria** para mim, na tela
4. **Esforço**: pequeno / médio / grande, e os **riscos**
5. **Pedido pronto para o Claude Code**: um parágrafo que eu possa copiar e colar, em português, dizendo exatamente o
   que implementar, onde mexer (os módulos acima) e como testar

No final, monte um **plano de 3 etapas** (o que fazer primeiro, depois e por último) e diga quais 3 sugestões você faria
já esta semana.
