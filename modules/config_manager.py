"""Configurações do app: valores padrão, seções da página de Configurações e leitura e gravação do config.json."""
import os
from tkinter import filedialog
from urllib.parse import quote

from .utils import carregar_json, salvar_json_para_arquivo, print_log, msg_info, msg_aviso, msg_erro, executar_em_thread

CONFIG_FILE = "config.json"
SENT_LOG_FILE_KEY = "log_path"
MODELOS_CLAUDE = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]  # Do mais capaz ao mais barato

# Blog de vagas do DF: o anúncio inteiro vem no feed, quase sempre com o e-mail ou o WhatsApp da empresa (11/12/2026: 20 vagas numa tarde)
FEED_DO_DF = "https://www.horadoempregodf.com.br/feed/"
# Entorno do DF (13/12/2026): a Gupy filtra pela cidade e já traz o anúncio; o BNE, só nas cidades maiores. A Catho e a InfoJobs completam
# a lista das cidades pequenas com vagas de outros estados, e a Vagas.com quase não tem vagas delas.
FONTES_DO_ENTORNO = (*("https://portal.gupy.io/job-search/state=Goi%C3%A1s&city=" + quote(cidade)
                       for cidade in ("Valparaíso de Goiás", "Luziânia", "Cidade Ocidental", "Novo Gama", "Águas Lindas de Goiás",
                                      "Santo Antônio do Descoberto", "Formosa")),
                     *(f"https://www.bne.com.br/vagas-de-emprego-em-{cidade}-go" for cidade in ("valparaiso-de-goias", "luziania", "cidade-ocidental")))
FONTES_PADRAO = " ".join(("https://portal.gupy.io/job-search/state=Distrito%20Federal",
                          *(f"https://portal.gupy.io/job-search/term={termo}&state=Distrito%20Federal" for termo in ("auxiliar", "assistente", "suporte", "desenvolvedor", "estagio")),
                          "https://www.vagas.com.br/vagas-de-brasilia", "https://www.catho.com.br/vagas/brasilia-df/",
                          "https://www.bne.com.br/vagas-de-emprego-em-brasilia-df", "https://www.empregos.com.br/vagas/brasilia-df",
                          "https://www.infojobs.com.br/empregos-em-brasilia,-df.aspx", FEED_DO_DF, *FONTES_DO_ENTORNO))

FONTES_NOTICIAS = " ".join(("https://convergenciadigital.com.br/feed/", "https://itforum.com.br/feed/", "https://www.tiinside.com.br/feed/", "https://tecnoblog.net/feed/",
                             "https://olhardigital.com.br/rss", "https://feeds.folha.uol.com.br/tec/rss091.xml",
                             "https://www.infomoney.com.br/tudo-sobre/inteligencia-artificial/feed/"))
PALAVRAS_FORA_DO_POST = ("promoção, promoções, oferta, ofertas, desconto, descontos, cupom, black friday, shopee, aliexpress, review, guia de compras, melhores, jogo, jogos, game, games, playstation, xbox, "
                         "nintendo, filme, filmes, série, séries, netflix, streaming, cinema, anime, novela, futebol, loteria, horóscopo, morte, morreu, morre, assassinato, suicídio, estupro, pedofilia, abuso, "
                         "guerra, eleição, eleições, partido, lula, bolsonaro, trump, religião, igreja, aposta, apostas, bet, bets, bitcoin, celular barato")

DEFAULT_CONFIG = {
    "tema": "Sistema",
    "chromedriver_path": "",  # Vazio = o Selenium baixa o driver compatível automaticamente
    "tesseract_cmd_path": r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    "log_path": "log_envios.csv",
    "chrome_binary_path": "",  # Vazio = detecta o Chrome instalado automaticamente
    "nome_grupo_vagas": "NOME DO GRUPO WHATSAPP",
    "ocr_space_api_key": "helloworld",
    "ia_provedor": "Gemini",  # O Gemini é gratuito; o Claude é pago por uso
    "ia_trocar_provedor_se_falhar": True,
    "ia_mascarar_dados": True,               # E-mails, telefones, CPF, links do LinkedIn e o seu nome vão para a IA como marcas ([TEL_1]) e voltam
    "ia_limite_diario": 250,                 # Pedidos por dia que o app usa (0 = sem conta); a reserva abaixo fica para os recrutadores
    "ia_reserva_recrutadores": 30,           # % do limite guardada para responder recrutador e ler as vagas da Rainha
    "gemini_api_key": "",  # Prefira a variável de ambiente GEMINI_API_KEY
    "gemini_model": "gemini-3.1-flash-lite",  # O mais rápido e estável no plano gratuito
    "anthropic_api_key": "",  # Prefira a variável de ambiente ANTHROPIC_API_KEY
    "claude_model": MODELOS_CLAUDE[0],
    "placeholders_para_ia_extrair": "nome_empresa, nome_vaga, local_vaga, email_contato, telefone_contato, assunto_vaga, area_vaga, principais_habilidades, tipo_contrato, salario_beneficios",
    "palavras_chave_obrigatorias": "",
    "palavras_chave_proibidas": "",
    "resumir_vaga_com_ia": True,
    "calcular_compatibilidade": True,
    "nota_minima_compatibilidade": 40,
    "intervalo_entre_envios_seg": 5,
    "verificar_respostas_inbox": True,
    "imap_servidor": "imap.gmail.com",
    "intervalo_verificacao_inbox_min": 30,
    "classificar_respostas_com_ia": True,
    "robo_preparar_respostas": True,         # A IA escreve a resposta de cada recrutador que responder (por e-mail ou WhatsApp)
    "robo_responder_sozinho": False,         # ...e o simples sai sozinho; o que depende de você espera o seu clique
    "robo_responder_email": True,
    "robo_responder_whatsapp": True,
    "robo_max_por_dia": 15,
    "robo_sobre_mim": "",                    # Fatos que o robô pode usar além do currículo (ex.: tenho CNH B)
    "followup_ativo": True,
    "followup_dias": 7,
    "followup_max": 1,
    "followup_idade_max_dias": 30,
    "followup_envio_automatico": False,
    "followup_com_ia": False,                # O follow-up por e-mail é escrito pela IA a partir do anúncio
    "followup_whatsapp_ativo": False,        # Follow-up pelo WhatsApp (uma mensagem só, sem anexo)
    "arquivar_sem_resposta_dias": 30,        # Sem resposta por esse tempo: a candidatura vira 'Sem retorno' (0 = nunca)
    "revisitar_links": True,                 # Rele o link das inscrições a cada 2 dias (anúncio encerrado ou que mudou)
    "conferir_cnpj_online": True,            # CNPJ no anúncio: consulta o cadastro público (BrasilAPI); só o CNPJ vai na consulta
    "modo_bateria": True,                    # Notebook na bateria com 20% ou menos: menos verificações e sites para depois
    "minha_novidade": "",                    # Ex.: "concluí o 5º semestre de Sistemas de Informação": entra no reengajamento
    "followup_whatsapp_dias": 5,
    "mensagem_followup_whatsapp": "Olá! Enviei meu currículo para {descricao_vaga} em {data_envio}. Continuo com interesse "
                                  "e à disposição para uma entrevista. Obrigado! {seu_nome_completo}",
    "mensagem_whatsapp_padrao": "Olá, vi sua vaga para {nome_vaga} e enviei meu currículo por e-mail. Gostaria de saber mais sobre a oportunidade. Obrigado!",
    "whatsapp_modo": "Confirmar",            # "Automático" envia sozinho as vagas aprovadas
    "nota_minima_envio_automatico": 50,      # Compatibilidade mínima para o envio automático
    "limite_envios_automaticos_dia": 20,
    "carta_sob_medida_automatica": True,
    "whatsapp_perfil": "",                   # Vazio = perfil ativo
    "whatsapp_iniciar_ao_abrir": False,
    "whatsapp_minimizar": False,
    "whatsapp_horas_retroativas": 48,        # Ao iniciar, também lê as vagas recebidas nessas últimas horas
    "whatsapp_enviar_pelo_whatsapp": False,  # Vaga que pede o currículo pelo WhatsApp: envia mensagem + PDF sozinho
    "limite_envios_whatsapp_dia": 10,        # Poucos por dia: o WhatsApp pode bloquear contas que enviam demais
    "limite_envios_whatsapp_hora": 5,        # O que passar disso fica agendado para a hora seguinte
    "whatsapp_hora_inicio": 7,               # Envios automáticos pelo WhatsApp só no horário comercial
    "whatsapp_carregar_fotos_presas": False,  # Liga a página por instantes para a foto presa baixar: a conversa ganha tiques azuis
    "whatsapp_limite_adaptativo": True,       # O limite de envios baixa sozinho com sinais ruins e volta devagar (nunca passa do configurado)
    "whatsapp_hora_fim": 21,
    "whatsapp_pausa_horas": 24,              # Pausa dos envios quando o WhatsApp mostra um aviso de conta em risco
    "mensagem_whatsapp_ti": "",
    "modelo_email_ti": "",
    "carta_base_ti": "",
    "mensagem_whatsapp_administrativo": "",
    "modelo_email_administrativo": "",
    "carta_base_administrativo": "",
    "mensagem_whatsapp_atendimento": "",
    "modelo_email_atendimento": "",
    "carta_base_atendimento": "",
    "mensagem_whatsapp_operacional": "",
    "modelo_email_operacional": "",
    "carta_base_operacional": "",
    "modelo_triagem": "",                    # Modelo de IA para ler vagas e dar notas (vazio = o principal)
    "modelo_carta": "",                      # Modelo de IA para escrever as cartas (vazio = o principal)
    "modelo_post": "gemini-3.5-flash",       # O post vai com o seu nome: o modelo mais simples errou português nos testes reais
    "whatsapp_modo_assistido": False,        # O app não envia pelo WhatsApp: abre a conversa e copia o PDF para você enviar
    "fila_janela_min": 10,                   # A vaga pelo WhatsApp espera esses minutos: as que chegam juntas saem pela prioridade
    "whatsapp_reserva_dia": 2,               # Os últimos envios do dia ficam para as vagas de prioridade alta (até as 18h)
    "prioridade_alta": 70,
    "prioridade_ti": 15,                     # Pontos de prioridade por tipo de vaga
    "prioridade_administrativo": 5,
    "prioridade_atendimento": 0,
    "prioridade_operacional": 0,
    "bonus_regiao": 10,                      # Pontos para as vagas nas regiões abaixo
    "regioes_preferidas": "Brasília, Plano Piloto, Asa Norte, Asa Sul, Taguatinga, Ceilândia, Samambaia, Águas Claras, Guará, Gama, "
                          "Sobradinho, Planaltina, Recanto das Emas, Riacho Fundo, Núcleo Bandeirante, Sudoeste, SIA, Valparaíso, "
                          "Luziânia, Cidade Ocidental, Novo Gama, Águas Lindas, Santo Antônio do Descoberto, Formosa",
    "segurar_duvidosas": True,               # Vaga duvidosa não sai sozinha: espera você conferir
    "bonus_urgente": 15,                     # Pontos para a vaga com contratação imediata
    "bonus_prazo": 20,                       # Pontos para a vaga que vence em até 2 dias
    "fontes_ativo": True,                    # Lê as listas públicas de vagas dos sites, sem login
    "fontes_sites": FONTES_PADRAO,           # Listas de vagas e feeds RSS, separados por espaço
    "fontes_remotas_ativo": False,           # Vagas remotas de TI do Brasil todo (Programathor): desligado até você ligar
    "fontes_remotas_sites": "https://programathor.com.br/jobs-city/remoto",
    "fontes_concursos_ativo": False,         # Concursos e processos seletivos de TI no DF (notícias do PCI Concursos): desligado até você ligar
    "fontes_concursos_sites": "https://www.pciconcursos.com.br/noticias/",
    "fontes_intervalo_horas": 3,
    "fontes_max_por_ciclo": 12,              # Vagas lidas em cada passada: cada uma pode gastar uma chamada de IA
    "fontes_max_ia_dia": 60,                 # Chamadas do Gemini grátis por dia para as vagas dos sites
    "nota_minima_fontes": 40,                # Nos sites quem se inscreve é você: só entram na tabela as que valem o seu tempo
    "fontes_idade_max_dias": 30,
    "fontes_palavras_fora": "sênior, senior, sr, pleno, pl, coordenador, coordenadora, gerente, supervisor, supervisora, diretor, diretora, especialista",
    "contratos_fora": "",                    # Tipos de contrato que você não quer, separados por vírgula (ex.: estágio, aprendiz); vazio = todos entram
    "salario_minimo": "",                    # Vaga que diz um salário menor que isto fica de fora (vazio = desligado)
    "aviso_imediato_prioridade": 100,        # Vaga dos seus tipos com prioridade a partir daqui vai para o celular na hora (0 desliga)
    "tipos_de_vaga": "",                     # TI, Administrativo, Atendimento, Operacional: vazio = todos
    "newsletters_ativo": True,               # Lê os alertas de vagas que chegam no e-mail
    "newsletters_remetentes": "gupy.io, infojobs.com.br, catho.com.br, vagas.com.br, indeed.com, glassdoor.com, bne.com.br, empregos.com.br",
    "nao_tenho": "",                         # O que você não tem (ex.: CNH, carro próprio): a vaga que exige isso pede uma conferida
    "meta_candidaturas_semana": 20,
    "meta_entrevistas_semana": 2,
    "tempo_maximo_deslocamento_min": 90,     # Vaga mais longe que isso perde pontos na fila, mas continua na tabela
    "penalidade_distancia": -10,
    "sou_pcd": False,                        # Ligado: vaga só para PcD conta como qualquer outra
    "penalidade_so_pcd": -40,                # Desligado: vaga só para PcD (pelo título) perde estes pontos na fila
    "curriculo_rapido": "",                  # Currículo de uma página para os tipos abaixo
    "curriculo_rapido_tipos": "Operacional, Atendimento",
    "smtp_reserva_servidor": "",             # Conta reserva: usada quando o Gmail recusa por limite ou fica fora do ar
    "smtp_reserva_porta": 587,
    "smtp_reserva_usuario": "",
    "smtp_reserva_senha": "",
    "pasta_documentos": "",                  # Pasta com RG, comprovantes e certificados: a barra de inscrição abre ela
    "meu_telefone": "",                      # Telefone, LinkedIn, GitHub e respostas prontas: aparecem na barra de inscrição
    "meu_linkedin": "",
    "meu_github": "",
    "banco_de_respostas": "",                # 'Pergunta = resposta | Outra pergunta = outra resposta'
    "assinatura_email": "",                  # Vai no fim dos e-mails de candidatura
    "minha_pretensao": "",                   # Usados nas respostas sugeridas ao recrutador
    "minha_disponibilidade": "",
    "meu_horario_de_trabalho": "",           # Ex.: "seg a sex 7h às 17h": entrevista nesse horário ganha aviso e o robô não oferece
    "minha_agenda_semana": "",               # Ex.: "seg a sex 8h às 18h; sáb 8h às 12h": o robô propõe horários livres daqui
    "minha_regiao": "",
    "meu_endereco": "",                      # Rua e número, para as fichas de cadastro em PDF (só vai para a ficha que você gerar)
    "meu_cep": "",
    "minha_data_nascimento": "",             # Ex.: 15/03/2004. O robô diz a idade certa quando o recrutador pergunta
    "lembrar_seus_dados": True,              # O que fazer hoje lembra os seus dados que estão vazios (telefone, onde mora, pretensão...)
    "lembrar_primeiros_passos": True,        # Até sair o primeiro currículo, O que fazer hoje mostra o que falta para começar (IA e perfil)
    "custo_transporte_mensal": 0,            # Quanto você gasta de passagem por mês para ir trabalhar (entra no 'sobra depois do transporte')
    "dependentes_ir": 0,                     # Dependentes no Imposto de Renda (muda o desconto do IR na estimativa do líquido)
    "whatsapp_todas_as_conversas": False,    # Procura vagas nas outras conversas (só abre a que tem cara de vaga)
    "whatsapp_automatico_outras_conversas": False,  # Vaga de outras conversas sai sozinha (senão, espera o seu clique)
    "whatsapp_conversas_com_foto": "",       # Conversas, além da principal, cujas fotos também vão para a IA (separadas por vírgula)
    "linkedin_alertas_ativo": True,          # Lê no e-mail os alertas de vagas que o LinkedIn manda
    "ler_paginas_de_vagas": True,            # Abre a página pública dos links de vagas para pegar cargo, empresa e descrição
    "linkedin_auto_ativo": False,            # Faz a candidatura simplificada sozinho (o LinkedIn pode restringir a conta)
    "linkedin_auto_modo": "Ensaio",          # Ensaio: vai até o botão 'Enviar candidatura' e para. Valendo: envia
    "linkedin_limite_dia": 5,
    "linkedin_nota_minima": 50,
    "post_ativo": True,                      # Prepara um rascunho de post por dia, a partir de uma notícia de TI. Quem publica é você
    "post_fontes": FONTES_NOTICIAS,          # Feeds RSS de notícias, separados por espaço
    "post_palavras_fora": PALAVRAS_FORA_DO_POST,
    "post_sobre_mim": "",                    # Uma frase verdadeira sobre você: é só o que a IA pode dizer a seu respeito
    "post_tom": "direto, simples e profissional",
    "post_avisar_no_celular": True,          # O texto pronto chega pelos avisos do celular: dá para colar no LinkedIn de lá
    "post_publicar_sozinho": False,          # Publica pela API oficial, sem clique. O LinkedIn proíbe automatizar postagens: fica desligado até você decidir
    "post_hora_publicar": 12,
    "post_publicar_por": "Navegador",        # Navegador: robô no Chrome com o seu login. API oficial: precisa do app de desenvolvedor do LinkedIn
    "linkedin_client_id": "",                # Opcional: API oficial, para publicar com um clique dentro do app
    "linkedin_client_secret": "",
    "post_x_sozinho": False,                 # Publica o post do dia no X pela API oficial (o X permite), no mesmo horário do LinkedIn
    "x_client_id": "",                       # Client ID do seu app do X (console.x.com, tipo Native App)
    "curriculo_por_vaga_ativo": False,       # Reordena o currículo para cada vaga, sem criar nada (gera um PDF simples)
    "gmail_oauth_client_id": "",
    "gmail_oauth_client_secret": "",
    "whatsapp_monitorar_respostas": True,    # Respostas dos recrutadores pelo WhatsApp entram no funil
    "whatsapp_transcrever_audios": True,     # Áudio da conversa das vagas que a página já baixou vira texto (o app nunca aperta o play)
    "whatsapp_reabrir_sozinho": True,        # A janela do Chrome do WhatsApp foi fechada: abre de novo quando você está longe do PC
    "whatsapp_respostas_manter_nao_lidas": True,  # Depois de ler a resposta, a conversa volta a ficar "não lida"
    "whatsapp_sugerir_recrutadores": True,
    "agencias_trabalhador_ativo": True,      # As vagas do dia das Agências do Trabalhador do DF viram tarefa de comparecimento
    "agencias_trabalhador_feed": "https://soubrasilia.com/tag/agencias-do-trabalhador/feed/",
    "retorno_ativo": True,                   # Rascunhos de mensagem de volta para quem manda as vagas (você aprova cada uma)
    "retorno_tratamento": "Mãe",
    "retorno_whatsapp": "",                  # Número de quem manda as vagas, para o rascunho sair pelo app (sem ele, você copia)
    "retorno_resumo_sozinho": False,         # O resumo de domingo sai sozinho (precisa do número)  # Conversa ou e-mail de quem não recebeu currículo, com cara de recrutador, vira sugestão de vínculo
    "manter_pc_acordado": True,              # O Windows não entra em suspensão enquanto o WhatsApp estiver aberto pelo app
    "mensagem_whatsapp_curriculo": "Olá! Tenho interesse na vaga de {nome_vaga} que vocês divulgaram. Segue meu currículo "
                                   "em anexo. Fico à disposição para uma entrevista. Obrigado! {seu_nome_completo}",
    # Tipos de vaga: nota mínima e currículo de cada um (vaga sem tipo usa a nota mínima geral e o currículo do perfil)
    "nota_minima_ti": 50,
    "nota_minima_administrativo": 30,
    "nota_minima_atendimento": 30,
    "nota_minima_operacional": 20,
    "curriculo_ti": "",
    "curriculo_administrativo": "",
    "curriculo_atendimento": "",
    "curriculo_operacional": "",
    "lembrete_entrevista_horas": 2,          # Aviso na tela antes de cada entrevista marcada
    "filtro_golpe_ativo": True,              # Anúncio que pede dinheiro, senha ou promete ganho fácil não recebe currículo sozinho
    "resumo_da_manha": True,                 # Uma vez por dia, a partir da hora abaixo: o que fazer hoje no celular
    "resumo_da_manha_hora": 8,
    "notificar_por_email": True,             # Avisos importantes num e-mail para você mesmo (o Gmail do celular avisa)
    "telegram_token": "",                    # Opcional: bot do Telegram para os avisos (prefira a variável TELEGRAM_BOT_TOKEN)
    "telegram_chat_id": "",
    "telegram_aprovar": True,                # Com o bot configurado: respostas do robô e vagas duvidosas chegam com botões, e os comandos funcionam
    "modelo_email_padrao": "Modelo Padrão",
    "default_profile_name": "Principal",
    "minimizar_para_bandeja": True,          # Segundo plano: fechar a janela no X deixa o app trabalhando no ícone ao lado do relógio
    "atalho_captura_ativo": True,            # Ctrl+Alt+Shift+V em qualquer programa: o app abre na página Analisar vaga com o que foi copiado
    "injetor_teclado_ativo": True,           # Ctrl+Alt+Shift+D cola o próximo dado, Ctrl+Alt+Shift+R a resposta da pergunta copiada, no campo em que você clicou
    "injetor_em_sequencia": False,           # O Ctrl+Alt+Shift+D cola Nome, Tab, E-mail, Tab, Telefone de uma vez
    "reabrir_se_fechar_com_erro": True,      # O guardião (um processo pequeno, separado) abre o app de novo se ele fechar de repente
    "comando_por_email_codigo": "",          # Segredo (6+ letras) do comando AUTOCANDIDATO PARAR/RETOMAR <segredo> por e-mail; vazio = desligado
    "celular_pela_internet_tailscale": False,  # Deixa a página do celular responder também por uma rede privada Tailscale (de fora de casa)
    "celular_na_rede_ativo": False,          # Página do celular no Wi-Fi de casa (liga junto com o app); Ferramentas > Página do celular
    "motor_em_processo_proprio": False,      # A leitura do Gmail e dos sites roda num segundo processo (o WhatsApp e o Chrome ficam na janela)
    "migracoes_feitas": [],                  # Mudanças que valeram uma vez para o seu arquivo (não voltam a rodar)
}

# Mudanças que valem uma vez para quem já tinha o config.json: o nome vai para 'migracoes_feitas' e, se você mudar depois, fica o seu valor
def _acrescentar_fontes(*novas):
    """Quem ainda usa as listas que vêm com o app ganha as fontes novas no fim da lista; quem montou outra lista fica como está."""
    def migrar(cfg):
        lista = (cfg.get("fontes_sites") or "").split()
        faltam = [url for url in novas if url not in lista]
        if not faltam or not set(lista) & set(FONTES_PADRAO.split()):
            return {}
        return {"fontes_sites": " ".join(lista + faltam)}
    return migrar

MIGRACOES = (("segundo_plano_4170", {"minimizar_para_bandeja": True}),  # 06/11/2026: você pediu o app em segundo plano, como a Steam
             ("feed_do_df_5035", _acrescentar_fontes(FEED_DO_DF)),  # 11/12/2026: você pediu vagas do DF sem precisar mandar para si mesmo
             ("entorno_5037", _acrescentar_fontes(*FONTES_DO_ENTORNO)))  # 13/12/2026: você pediu as vagas do Entorno

# Estrutura da página de Configurações: (seção, [(chave, rótulo, tipo, opções)])
# Tipos: texto, segredo, bool, int, caminho, escolha
SECOES_CONFIG = [
    ("Aparência", [
        ("tema", "Tema da interface", "escolha", ["Sistema", "Claro", "Escuro"]),
    ]),
    ("Inteligência Artificial", [
        ("modelo_triagem", "Modelo para ler vagas e dar notas (vazio = o principal)", "texto", None),
        ("modelo_carta", "Modelo para escrever as cartas (vazio = o principal)", "texto", None),
        ("modelo_post", "Modelo para escrever o post do LinkedIn (vazio = o principal)", "texto", None),
        ("ia_provedor", "Provedor de IA (Gemini é grátis; Claude é pago)", "escolha", ["Gemini", "Claude"]),
        ("ia_trocar_provedor_se_falhar", "Se o provedor falhar (sobrecarga ou cota), usar o outro", "bool", None),
        ("ia_mascarar_dados", "Esconder da IA e-mails, telefones, CPF, links do LinkedIn e o seu nome (viram marcas e voltam na resposta)", "bool", None),
        ("ia_limite_diario", "Pedidos à IA por dia que o app pode usar (0 = sem limite do app)", "int", None),
        ("ia_reserva_recrutadores", "% desse limite guardada para responder recrutadores e ler as vagas da Rainha", "int", None),
        ("placeholders_para_ia_extrair", "Campos que a IA extrai da vaga", "texto", None),
        ("resumir_vaga_com_ia", "Resumir a vaga com IA", "bool", None),
        ("calcular_compatibilidade", "Calcular compatibilidade currículo × vaga antes de enviar", "bool", None),
        ("nota_minima_compatibilidade", "Avisar quando a compatibilidade for menor que (0-100)", "int", None),
    ]),
    ("Google Gemini (gratuito)", [
        ("gemini_api_key", "API Key do Gemini", "segredo", None),
        ("gemini_model", "Modelo do Gemini", "texto", None),
    ]),
    ("Claude, da Anthropic (pago por uso)", [
        ("anthropic_api_key", "API Key do Claude", "segredo", None),
        ("claude_model", "Modelo do Claude (Haiku é o mais barato)", "escolha", MODELOS_CLAUDE),
    ]),
    ("E-mail e respostas", [
        ("modelo_email_padrao", "Modelo de e-mail padrão", "texto", None),
        ("intervalo_entre_envios_seg", "Intervalo entre envios em lote (segundos)", "int", None),
        (SENT_LOG_FILE_KEY, "Arquivo de log de envios (CSV)", "caminho", None),
        ("verificar_respostas_inbox", "Verificar respostas na caixa de entrada (IMAP)", "bool", None),
        ("imap_servidor", "Servidor IMAP", "texto", None),
        ("intervalo_verificacao_inbox_min", "Verificar a cada (minutos)", "int", None),
        ("classificar_respostas_com_ia", "Classificar respostas com IA (entrevista, recusa...)", "bool", None),
    ]),
    ("Robô de respostas (IA)", [
        ("robo_preparar_respostas", "A IA escreve a resposta de cada recrutador que responder (por e-mail ou pelo WhatsApp)", "bool", None),
        ("robo_responder_sozinho", "Enviar sozinho o que é simples (o que depende de você espera o seu clique e vai para o celular)", "bool", None),
        ("robo_responder_email", "Responder sozinho por e-mail", "bool", None),
        ("robo_responder_whatsapp", "Responder sozinho pelo WhatsApp", "bool", None),
        ("robo_max_por_dia", "Máximo de respostas enviadas sozinho por dia", "int", None),
        ("robo_sobre_mim", "Mais sobre você para o robô (ex.: Tenho CNH B. Ensino médio completo.): ele só usa os seus dados e o currículo", "texto", None),
    ]),
    ("Follow-up", [
        ("followup_ativo", "Lembrar de enviar follow-up", "bool", None),
        ("followup_dias", "Dias sem resposta até o follow-up", "int", None),
        ("followup_max", "Máximo de follow-ups por candidatura", "int", None),
        ("followup_idade_max_dias", "Ignorar candidaturas com mais de (dias)", "int", None),
        ("followup_envio_automatico", "Enviar follow-ups sozinho, sem pedir confirmação", "bool", None),
        ("followup_com_ia", "Follow-up por e-mail escrito pela IA (a partir do anúncio)", "bool", None),
        ("followup_whatsapp_ativo", "Follow-up pelo WhatsApp para quem pediu o currículo por lá (uma vez; só vai sozinho se 'Enviar follow-ups sozinho' estiver ligado)", "bool", None),
        ("arquivar_sem_resposta_dias", "Dias sem resposta até a candidatura virar 'Sem retorno' (0 = nunca; se responderem, ela volta)", "int", None),
        ("followup_whatsapp_dias", "Dias sem resposta até o follow-up pelo WhatsApp", "int", None),
        ("mensagem_followup_whatsapp", "Mensagem do follow-up pelo WhatsApp ({descricao_vaga}, {data_envio}, {seu_nome_completo})", "texto", None),
    ]),
    ("Fila e prioridade das vagas", [
        ("fila_janela_min", "Minutos que a vaga pelo WhatsApp espera para sair pela prioridade (0 = sai na hora)", "int", None),
        ("whatsapp_reserva_dia", "Últimos envios do dia reservados para as vagas de prioridade alta (até as 18h)", "int", None),
        ("prioridade_alta", "O que conta como prioridade alta", "int", None),
        ("prioridade_ti", "Pontos de prioridade: TI", "int", None),
        ("prioridade_administrativo", "Pontos de prioridade: Administrativo", "int", None),
        ("prioridade_atendimento", "Pontos de prioridade: Atendimento/vendas", "int", None),
        ("prioridade_operacional", "Pontos de prioridade: Operacional", "int", None),
        ("bonus_urgente", "Pontos para vaga urgente ou com contratação imediata", "int", None),
        ("bonus_prazo", "Pontos para vaga que vence em até 2 dias", "int", None),
        ("bonus_regiao", "Pontos para vaga nas regiões preferidas", "int", None),
        ("penalidade_distancia", "Pontos para vaga longe de casa (negativo tira pontos)", "int", None),
        ("sou_pcd", "Sou pessoa com deficiência (PcD): vaga só para PcD conta como qualquer outra", "bool", None),
        ("penalidade_so_pcd", "Pontos para vaga só para PcD, se a opção acima estiver desligada (negativo tira pontos)", "int", None),
        ("regioes_preferidas", "Regiões preferidas (separadas por vírgula)", "texto", None),
        ("segurar_duvidosas", "Vaga duvidosa espera você conferir, mesmo com o envio automático ligado", "bool", None),
    ]),
    ("Sites de vagas e alertas por e-mail", [
        ("fontes_ativo", "Ler as listas públicas de vagas dos sites (sem login: quem se inscreve é você)", "bool", None),
        ("fontes_sites", "Listas de vagas e feeds RSS, separados por espaço", "texto", None),
        ("fontes_remotas_ativo", "Ler também vagas remotas de TI do Brasil todo (Programathor)", "bool", None),
        ("fontes_remotas_sites", "Listas das vagas remotas, separadas por espaço", "texto", None),
        ("fontes_concursos_ativo", "Ler também concursos e processos seletivos de TI no DF (PCI Concursos)", "bool", None),
        ("fontes_concursos_sites", "Listas dos concursos, separadas por espaço", "texto", None),
        ("fontes_intervalo_horas", "Ler de quantas em quantas horas", "int", None),
        ("fontes_max_por_ciclo", "Vagas lidas em cada passada", "int", None),
        ("fontes_max_ia_dia", "Limite de chamadas do Gemini grátis por dia para essas vagas", "int", None),
        ("nota_minima_fontes", "Nota mínima para a vaga entrar na tabela", "int", None),
        ("fontes_idade_max_dias", "Ignorar vagas publicadas há mais de (dias)", "int", None),
        ("fontes_palavras_fora", "Ignorar vagas com estas palavras no título (separadas por vírgula)", "texto", None),
        ("contratos_fora", "Contratos que você NÃO quer, separados por vírgula (ex.: estágio, aprendiz, temporário, PJ): vaga que cita um deles fica de fora", "texto", None),
        ("salario_minimo", "Salário mínimo que você aceita (ex.: 2500): vaga que diz um salário menor fica de fora; anúncio sem salário entra normal", "texto", None),
        ("aviso_imediato_prioridade", "Vaga dos seus tipos com prioridade a partir de (0 a 100) vai para o celular na hora, no máximo 5 por dia (0 desliga)", "int", None),
        ("tipos_de_vaga", "Tipos de vaga que você procura (TI, Administrativo, Atendimento, Operacional; vazio = todos): vale para os "
                          "sites e para 'Enviar todas as pendentes'", "texto", None),
        ("agencias_trabalhador_ativo", "Agências do Trabalhador do DF: as vagas do dia que combinam com você viram tarefa de comparecimento", "bool", None),
        ("agencias_trabalhador_feed", "Feed das notícias das Agências do Trabalhador", "texto", None),
        ("newsletters_ativo", "Ler os alertas de vagas que chegam no e-mail", "bool", None),
        ("newsletters_remetentes", "Domínios dos alertas (separados por vírgula): só esses e-mails são abertos", "texto", None),
    ]),
    ("Seus dados para as respostas", [
        ("nao_tenho", "O que você não tem, separado por vírgula (ex.: CNH, carro próprio): a vaga que exige isso espera você conferir", "texto", None),
        ("minha_pretensao", "Sua pretensão salarial (entra nas respostas sugeridas)", "texto", None),
        ("minha_disponibilidade", "Sua disponibilidade (ex.: imediata, de segunda a sábado)", "texto", None),
        ("meu_horario_de_trabalho", "Seu horário de trabalho (ex.: seg a sex 7h às 17h): entrevista nele ganha aviso ⚠ e o robô não oferece esses horários", "texto", None),
        ("minha_agenda_semana", "Horários livres para entrevista (ex.: seg a sex 8h às 18h; sáb 8h às 12h): o robô propõe dois", "texto", None),
        ("minha_novidade", "Sua novidade desde as últimas candidaturas (ex.: concluí o 5º semestre): entra na mensagem de reengajamento", "texto", None),
        ("minha_regiao", "Onde você mora (ex.: Ceilândia)", "texto", None),
        ("meu_endereco", "Seu endereço (rua e número): só vai para as fichas de cadastro em PDF que você preencher", "texto", None),
        ("meu_cep", "Seu CEP (para as fichas de cadastro em PDF)", "texto", None),
        ("minha_data_nascimento", "Sua data de nascimento (ex.: 15/03/2004): o robô diz a sua idade quando o recrutador perguntar", "texto", None),
        ("lembrar_seus_dados", "Lembrar em O que fazer hoje os seus dados que estão vazios", "bool", None),
        ("lembrar_primeiros_passos", "Mostrar em O que fazer hoje os primeiros passos, até sair o primeiro currículo", "bool", None),
        ("custo_transporte_mensal", "Gasto com passagem por mês para ir trabalhar, em reais (entra na estimativa do salário líquido)", "int", None),
        ("dependentes_ir", "Dependentes no Imposto de Renda (para a estimativa do salário líquido)", "int", None),
        ("meta_candidaturas_semana", "Meta de candidaturas por semana", "int", None),
        ("meta_entrevistas_semana", "Meta de entrevistas por semana", "int", None),
        ("tempo_maximo_deslocamento_min", "Tempo máximo de deslocamento, em minutos (vaga mais longe perde pontos, mas não some)", "int", None),
        ("pasta_documentos", "Pasta com os seus documentos (RG, comprovantes, certificados)", "texto", None),
        ("meu_telefone", "Seu telefone", "texto", None),
        ("meu_linkedin", "Endereço do seu LinkedIn", "texto", None),
        ("meu_github", "Endereço do seu GitHub ou portfólio", "texto", None),
        ("banco_de_respostas", "Respostas prontas: Pergunta = resposta | Outra pergunta = outra resposta", "texto", None),
        ("assinatura_email", "Assinatura no fim dos e-mails de candidatura", "texto", None),
    ]),
    ("Modelos por tipo de vaga", [
        ("mensagem_whatsapp_ti", "TI: mensagem no WhatsApp (vazio = a geral)", "texto", None),
        ("modelo_email_ti", "TI: nome do modelo de e-mail (vazio = o padrão)", "texto", None),
        ("carta_base_ti", "TI: texto-base da carta escrita pela IA (vazio = sem base)", "texto", None),
        ("mensagem_whatsapp_administrativo", "Administrativo: mensagem no WhatsApp (vazio = a geral)", "texto", None),
        ("modelo_email_administrativo", "Administrativo: nome do modelo de e-mail (vazio = o padrão)", "texto", None),
        ("carta_base_administrativo", "Administrativo: texto-base da carta escrita pela IA (vazio = sem base)", "texto", None),
        ("mensagem_whatsapp_atendimento", "Atendimento/vendas: mensagem no WhatsApp (vazio = a geral)", "texto", None),
        ("modelo_email_atendimento", "Atendimento/vendas: nome do modelo de e-mail (vazio = o padrão)", "texto", None),
        ("carta_base_atendimento", "Atendimento/vendas: texto-base da carta escrita pela IA (vazio = sem base)", "texto", None),
        ("mensagem_whatsapp_operacional", "Operacional: mensagem no WhatsApp (vazio = a geral)", "texto", None),
        ("modelo_email_operacional", "Operacional: nome do modelo de e-mail (vazio = o padrão)", "texto", None),
        ("carta_base_operacional", "Operacional: texto-base da carta escrita pela IA (vazio = sem base)", "texto", None),
    ]),
    ("LinkedIn", [
        ("linkedin_alertas_ativo", "Ler no e-mail os alertas de vagas do LinkedIn", "bool", None),
        ("ler_paginas_de_vagas", "Ler a página pública dos links de vagas (cargo, empresa e descrição)", "bool", None),
        ("revisitar_links", "Reler a cada 2 dias o link das suas inscrições (anúncio encerrado ou que mudou)", "bool", None),
        ("conferir_cnpj_online", "CNPJ no anúncio: consultar o cadastro público da empresa (só o CNPJ vai na consulta)", "bool", None),
        ("modo_bateria", "No notebook com 20% de bateria ou menos fora da tomada: modo econômico (sites e post ficam para depois)", "bool", None),
        ("linkedin_auto_ativo", "Fazer a candidatura simplificada sozinho (o LinkedIn proíbe e pode restringir a conta)", "bool", None),
        ("linkedin_auto_modo", "Candidatura simplificada: Ensaio (vai até o botão Enviar candidatura e para, sem enviar) ou Valendo (envia)",
         "escolha", ["Ensaio", "Valendo"]),
        ("linkedin_limite_dia", "Máximo de candidaturas pelo LinkedIn por dia", "int", None),
        ("linkedin_nota_minima", "Nota mínima para se candidatar sozinho pelo LinkedIn", "int", None),
    ]),
    ("Post do dia no LinkedIn", [
        ("post_ativo", "Preparar um rascunho de post por dia, a partir de uma notícia de TI", "bool", None),
        ("post_sobre_mim", "Uma frase sobre você (ex.: Estudante de Sistemas de Informação em Brasília): é só o que a IA pode dizer a seu respeito", "texto", None),
        ("post_avisar_no_celular", "Mandar o post pronto para o celular (pelos avisos por e-mail ou Telegram)", "bool", None),
        ("post_publicar_sozinho", "Publicar sozinho, sem o seu clique (os termos do LinkedIn proíbem e a conta pode ser restringida: a decisão é sua)", "bool", None),
        ("post_hora_publicar", "Publicar sozinho a partir de (hora, até as 20h)", "int", None),
        ("post_publicar_por", "Publicar sozinho por (Navegador: robô no Chrome com o seu login; API oficial: precisa do app de desenvolvedor)", "escolha", ["Navegador", "API oficial"]),
        ("post_tom", "Tom dos posts", "texto", None),
        ("post_fontes", "Feeds RSS de notícias, separados por espaço", "texto", None),
        ("post_palavras_fora", "Assuntos que não entram (separados por vírgula)", "texto", None),
        ("linkedin_client_id", "API oficial (opcional): Client ID do seu app no LinkedIn", "texto", None),
        ("linkedin_client_secret", "API oficial (opcional): Client Secret", "segredo", None),
        ("post_x_sozinho", "Publicar sozinho no X também, pela API oficial e no mesmo horário (o X permite; cada post usa uns US$ 0,015 dos seus créditos do X)", "bool", None),
        ("x_client_id", "X: Client ID do seu app no console.x.com (o passo a passo está em Post do dia > 🔗 Conectar o X)", "texto", None),
    ]),
    ("Currículo por vaga", [
        ("curriculo_por_vaga_ativo", "Gerar um currículo para cada vaga: reordena as suas seções, sem criar nada (PDF simples)", "bool", None),
        ("curriculo_rapido", "Currículo rápido, de uma página (vazio = não usar)", "caminho", None),
        ("curriculo_rapido_tipos", "Tipos de vaga que usam o currículo rápido (separados por vírgula)", "texto", None),
    ]),
    ("Conta de e-mail reserva (opcional)", [
        ("smtp_reserva_servidor", "Servidor SMTP (ex.: smtp.mail.yahoo.com). Use se o Gmail bater o limite: as respostas chegam nessa outra conta", "texto", None),
        ("smtp_reserva_porta", "Porta (587 é a mais comum)", "int", None),
        ("smtp_reserva_usuario", "Usuário (o e-mail da conta reserva)", "texto", None),
        ("smtp_reserva_senha", "Senha de app da conta reserva", "segredo", None),
    ]),
    ("Gmail pelo Google (opcional)", [
        ("gmail_oauth_client_id", "ID do cliente OAuth (avançado: o app instalado já traz o login do Google)", "texto", None),
        ("gmail_oauth_client_secret", "Chave secreta do cliente OAuth", "segredo", None),
    ]),
    ("Filtros de vagas", [
        ("palavras_chave_obrigatorias", "Palavras-chave OBRIGATÓRIAS (separadas por vírgula)", "texto", None),
        ("palavras_chave_proibidas", "Palavras-chave PROIBIDAS (separadas por vírgula)", "texto", None),
    ]),
    ("Tipos de vaga (cada tipo com nota mínima e currículo próprios)", [
        ("nota_minima_ti", "TI: nota mínima para enviar sozinho (0 = todas)", "int", None),
        ("nota_minima_administrativo", "Administrativo: nota mínima (0 = todas)", "int", None),
        ("nota_minima_atendimento", "Atendimento/vendas: nota mínima (0 = todas)", "int", None),
        ("nota_minima_operacional", "Operacional (estoque, logística, serviços): nota mínima (0 = todas)", "int", None),
        ("curriculo_ti", "TI: currículo (vazio = o do perfil)", "caminho", None),
        ("curriculo_administrativo", "Administrativo: currículo (vazio = o do perfil)", "caminho", None),
        ("curriculo_atendimento", "Atendimento/vendas: currículo (vazio = o do perfil)", "caminho", None),
        ("curriculo_operacional", "Operacional: currículo (vazio = o do perfil)", "caminho", None),
        ("lembrete_entrevista_horas", "Avisar sobre a entrevista com quantas horas de antecedência", "int", None),
    ]),
    ("WhatsApp", [
        ("nome_grupo_vagas", "Conversa que envia as vagas (contato ou grupo)", "texto", None),
        ("whatsapp_modo", "Modo (Automático envia sozinho; Confirmar espera você)", "escolha", ["Automático", "Confirmar"]),
        ("nota_minima_envio_automatico", "Compatibilidade mínima das vagas sem tipo definido (0 = envia todas)", "int", None),
        ("limite_envios_automaticos_dia", "Máximo de envios automáticos por dia", "int", None),
        ("carta_sob_medida_automatica", "Escrever carta sob medida (IA) em cada envio", "bool", None),
        ("whatsapp_perfil", "Perfil dos envios automáticos (vazio = perfil ativo)", "texto", None),
        ("whatsapp_iniciar_ao_abrir", "Iniciar o monitoramento ao abrir o app", "bool", None),
        ("whatsapp_minimizar", "Minimizar o Chrome depois de conectar", "bool", None),
        ("whatsapp_horas_retroativas", "Ao iniciar, ler também as vagas das últimas (horas)", "int", None),
        ("whatsapp_enviar_pelo_whatsapp", "Vaga que pede o currículo pelo WhatsApp: enviar sozinho (mensagem + PDF)", "bool", None),
        ("whatsapp_modo_assistido", "Modo assistido: o app não envia pelo WhatsApp; abre a conversa e copia o PDF para você enviar", "bool", None),
        ("limite_envios_whatsapp_dia", "Máximo de currículos enviados pelo WhatsApp por dia", "int", None),
        ("limite_envios_whatsapp_hora", "Máximo de currículos pelo WhatsApp por hora (o resto fica agendado)", "int", None),
        ("whatsapp_hora_inicio", "Enviar pelo WhatsApp a partir de (hora, 0-23)", "int", None),
        ("whatsapp_limite_adaptativo", "O limite de envios baixa sozinho com sinais ruins (mensagem não entregue, muitos envios sem resposta) e volta devagar", "bool", None),
        ("whatsapp_carregar_fotos_presas", "Carregar fotos presas na hora (marca como lida): liga a página por alguns segundos; a conversa ganha os tiques azuis e você aparece online", "bool", None),
        ("whatsapp_hora_fim", "Enviar pelo WhatsApp até (hora, 1-24; 0 e 24 = qualquer hora)", "int", None),
        ("whatsapp_pausa_horas", "Pausar os envios por quantas horas se o WhatsApp avisar que a conta está em risco", "int", None),
        ("whatsapp_todas_as_conversas", "Procurar vagas em todas as conversas (só abre a que tem cara de vaga)", "bool", None),
        ("whatsapp_automatico_outras_conversas", "Vaga de outras conversas: enviar sozinha (senão, espera o seu clique)", "bool", None),
        ("whatsapp_conversas_com_foto", "Ler fotos também destas conversas (nomes separados por vírgula)", "texto", None),
        ("whatsapp_transcrever_audios", "Áudio na conversa das vagas: virar texto quando a página do WhatsApp já tiver o arquivo (o app nunca aperta "
                                        "o play; sem o arquivo, aparece um aviso no canto da tela)", "bool", None),
        ("whatsapp_monitorar_respostas", "Acompanhar as respostas dos recrutadores pelo WhatsApp (entram no funil)", "bool", None),
        ("whatsapp_reabrir_sozinho", "Se a janela do Chrome do WhatsApp for fechada, abrir de novo quando eu ficar 10 minutos sem usar o PC "
                                     "(o botão Parar da página do WhatsApp cancela)", "bool", None),
        ("whatsapp_respostas_manter_nao_lidas", "Depois de ler a resposta, deixar a conversa como não lida no celular", "bool", None),
        ("whatsapp_sugerir_recrutadores", "Sugerir de qual vaga é a conversa (ou e-mail) de quem não recebeu currículo, mas parece recrutador (só a prévia é lida)", "bool", None),
        ("retorno_ativo", "Mensagens de volta para quem manda as vagas (faltou o contato, resumo de domingo, boa notícia), sempre como rascunho", "bool", None),
        ("retorno_tratamento", "Como chamar quem manda as vagas nessas mensagens (ex.: Mãe)", "texto", None),
        ("retorno_whatsapp", "Número de quem manda as vagas, para enviar pelo app (opcional; sem ele, você copia e cola)", "texto", None),
        ("retorno_resumo_sozinho", "O resumo de domingo à noite sai sozinho (precisa do número)", "bool", None),
        ("manter_pc_acordado", "Não deixar o PC entrar em suspensão com o WhatsApp aberto pelo app", "bool", None),
        ("mensagem_whatsapp_curriculo", "Mensagem que acompanha o currículo no WhatsApp ({nome_vaga}, {nome_empresa}, {seu_nome_completo})", "texto", None),
        ("mensagem_whatsapp_padrao", "Mensagem padrão (aceita {nome_vaga})", "texto", None),
        ("chromedriver_path", "Caminho do ChromeDriver (opcional)", "caminho", None),
        ("chrome_binary_path", "Caminho do Chrome (opcional)", "caminho", None),
    ]),
    ("Avisos no celular", [
        ("notificar_por_email", "Avisar por e-mail (para você mesmo): convite de entrevista, entrevista chegando, vaga para ir pessoalmente, WhatsApp pausado", "bool", None),
        ("resumo_da_manha", "Toda manhã, o que fazer hoje no celular (entrevistas, recrutadores esperando, vagas esperando o seu clique)", "bool", None),
        ("resumo_da_manha_hora", "A partir de que hora vai o resumo da manhã (0 a 23)", "int", None),
        ("telegram_token", "Telegram: token do bot (opcional; crie com o @BotFather)", "segredo", None),
        ("telegram_chat_id", "Telegram: seu chat_id (mande /start para o seu bot e clique em Descobrir)", "texto", None),
        ("telegram_aprovar", "Telegram: aprovar pelo celular (respostas do robô e vagas duvidosas com botões; /fila, /hoje, /pausar, /retomar)", "bool", None),
        ("filtro_golpe_ativo", "Não enviar sozinho para anúncios suspeitos de golpe (pedem dinheiro, senha ou prometem ganho fácil)", "bool", None),
    ]),
    ("OCR (leitura de imagens sem IA)", [
        ("tesseract_cmd_path", "Caminho do Tesseract OCR", "caminho", None),
        ("ocr_space_api_key", "API Key do OCR.space", "segredo", None),
    ]),
    ("Geral", [
        ("default_profile_name", "Perfil padrão ao iniciar", "texto", None),
        ("minimizar_para_bandeja", "Segundo plano: ao fechar a janela no X, o app continua trabalhando no ícone ao lado do relógio, como a Steam. "
                                   "Para fechar de vez: botão direito no ícone > Sair (vale ao abrir o app de novo)", "bool", None),
        ("atalho_captura_ativo", "Atalho Ctrl+Alt+Shift+V: copie um anúncio (texto ou imagem) em qualquer programa e aperte; o app abre na "
                                 "página Analisar vaga com ele (vale ao abrir o app de novo)", "bool", None),
        ("injetor_teclado_ativo", "Atalhos do formulário: clique no campo do site e aperte Ctrl+Alt+Shift+D para colar o próximo dado seu (nome, "
                                  "e-mail, telefone...) ou Ctrl+Alt+Shift+R para colar a resposta da pergunta que você copiou. O app nunca aperta "
                                  "Enter nem envia o formulário (vale ao abrir o app de novo)", "bool", None),
        ("injetor_em_sequencia", "O Ctrl+Alt+Shift+D cola Nome, Tab, E-mail, Tab, Telefone de uma vez (confira: cada site tem uma ordem)", "bool", None),
        ("reabrir_se_fechar_com_erro", "Se o app fechar de repente (erro, falta de memória, outro programa), abrir de novo sozinho, no "
                                       "ícone ao lado do relógio (até 3 vezes por hora; vale ao abrir o app de novo)", "bool", None),
        ("comando_por_email_codigo", "Parar tudo por e-mail: escreva um segredo (6+ letras) e mande para o seu e-mail um assunto 'AUTOCANDIDATO PARAR segredo 6' (ou 'AUTOCANDIDATO RETOMAR segredo'). Vazio = desligado", "texto", None),
        ("celular_pela_internet_tailscale", "Página do celular também de fora de casa, pelo Tailscale (instale o Tailscale no PC e no celular; o código continua valendo)", "bool", None),
        ("celular_na_rede_ativo", "Página do celular no Wi-Fi de casa: ligar junto com o app (o endereço e o código ficam em Ferramentas > "
                                  "Página do celular; o Windows pode perguntar se o Python pode usar a rede)", "bool", None),
        ("motor_em_processo_proprio", "Motor em processo separado (experimental): a leitura do Gmail e dos sites roda num segundo processo, com "
                                      "prioridade baixa (não atrapalha o jogo) e sem travar a janela se ele cair. O WhatsApp, o Chrome, o Telegram "
                                      "e a página do celular continuam na janela. Caindo duas vezes seguidas, o app volta ao jeito de sempre "
                                      "sozinho (vale no próximo ciclo)", "bool", None),
    ]),
]

# Abas da página de Configurações: quais seções ficam em cada uma
ABAS_CONFIG = {"E-mail e follow-up": ("E-mail e respostas", "Robô de respostas (IA)", "Conta de e-mail reserva (opcional)", "Gmail pelo Google (opcional)", "Follow-up"),
               "LinkedIn": ("LinkedIn", "Post do dia no LinkedIn"),
               "WhatsApp": ("WhatsApp",),
               "Vagas": ("Fila e prioridade das vagas", "Sites de vagas e alertas por e-mail", "Seus dados para as respostas", "Tipos de vaga (cada tipo com nota mínima e currículo próprios)",
                         "Filtros de vagas"),
               "Modelos e currículo": ("Currículo por vaga", "Modelos por tipo de vaga"),
               "IA": ("Inteligência Artificial", "Google Gemini (gratuito)", "Claude, da Anthropic (pago por uso)", "OCR (leitura de imagens sem IA)"),
               "Avisos e aparência": ("Avisos no celular", "Aparência", "Geral")}
TIPOS_CONFIG = {chave: tipo for _, campos in SECOES_CONFIG for chave, _, tipo, _ in campos}
BOOL_KEYS = {k for k, t in TIPOS_CONFIG.items() if t == "bool"}
INT_KEYS = {k for k, t in TIPOS_CONFIG.items() if t == "int"}

_current_config = {}
_config_entries_ref = {}  # Variáveis (StringVar/BooleanVar) da página de Configurações

# As chaves e senhas das Configurações ficam no cofre do Windows (5.0.25), como as senhas dos perfis: o config.json grava essas vazias
SERVICO_NO_COFRE = "AutoCandidato Configuracoes"  # O mesmo de faxina.COFRE_DAS_CONFIGURACOES
SEGREDOS = tuple(chave for chave, tipo in TIPOS_CONFIG.items() if tipo == "segredo")
_no_cofre = {}  # chave -> o valor guardado no cofre agora


def get_config():
    """Retorna o dicionário de configurações atual."""
    return _current_config

def set_config_entries_ref(entries_dict):
    """Define a referência para as variáveis Tk da página de Configurações."""
    global _config_entries_ref
    _config_entries_ref = entries_dict

def get_config_label_map():
    """Mapeamento chave -> rótulo (derivado de SECOES_CONFIG)."""
    return {chave: rotulo for _, campos in SECOES_CONFIG for chave, rotulo, _, _ in campos}

def _para_bool(valor):
    if isinstance(valor, bool):
        return valor
    return str(valor).strip().lower() in ("1", "true", "sim", "yes", "s")

def _para_int(valor, padrao):
    try:
        return max(0, int(str(valor).strip()))
    except (TypeError, ValueError):
        return padrao

def _normalizar_tipos(cfg):
    for key in BOOL_KEYS:
        cfg[key] = _para_bool(cfg.get(key, DEFAULT_CONFIG[key]))
    for key in INT_KEYS:
        cfg[key] = _para_int(cfg.get(key), DEFAULT_CONFIG[key])
    return cfg

def configurar_tesseract():
    """Aponta o pytesseract para o executável configurado (se existir)."""
    tess_path = _current_config.get("tesseract_cmd_path")
    if not (tess_path and os.path.exists(tess_path)):
        print_log(f"AVISO: Tesseract ('{tess_path}') não encontrado. O OCR local tentará usar o PATH.")
        return
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = tess_path
        if os.path.isdir(os.path.join(os.path.dirname(tess_path), "tessdata")):
            os.environ["TESSDATA_PREFIX"] = os.path.join(os.path.dirname(tess_path), "tessdata")
        print_log(f"Tesseract configurado: {tess_path}")
    except ImportError:
        print_log("AVISO: pytesseract não instalado (pip install pytesseract). OCR local indisponível.")

def _cofre():
    """O cofre do Windows das senhas dos perfis. None sem o keyring, nos testes e na demonstração."""
    import modules.profile_manager as profile_mgr  # Import local: o profile_manager importa este módulo
    return profile_mgr.keyring

def _ler_do_cofre(cfg):
    """Ao abrir: a chave guardada no cofre volta para a memória (o config.json tem ela vazia, ou o padrão, se ele sumiu). Se o arquivo tiver
    outra, vale a do arquivo."""
    cofre = _cofre()
    for chave in SEGREDOS if cofre else ():
        try:
            valor = cofre.get_password(SERVICO_NO_COFRE, chave) or ""
        except Exception:
            continue
        if valor:
            _no_cofre[chave] = valor
            if cfg.get(chave) in ("", None, DEFAULT_CONFIG.get(chave)):
                cfg[chave] = valor

def _guardar_no_cofre(cfg):
    """Deixa no cofre cada chave e senha que está na memória e tira dele a que você apagou. Devolve as que estão no cofre: o config.json
    grava essas vazias. Sem cofre, ou se ele falhar, a chave continua no config.json, como antes."""
    cofre = _cofre()
    if not cofre:
        return set()
    for chave in SEGREDOS:
        valor = cfg.get(chave) or ""
        if valor == DEFAULT_CONFIG.get(chave):  # A chave pública de demonstração do OCR.space não é segredo: fica no arquivo
            valor = ""
        try:
            if valor and _no_cofre.get(chave) != valor:
                cofre.set_password(SERVICO_NO_COFRE, chave, valor)
                if cofre.get_password(SERVICO_NO_COFRE, chave) == valor:  # Só sai do arquivo o que o cofre devolve igual
                    _no_cofre[chave] = valor
            elif not valor and chave in _no_cofre:
                del _no_cofre[chave]
                cofre.delete_password(SERVICO_NO_COFRE, chave)
        except Exception as e:
            print_log(f"AVISO: o cofre do Windows não guardou '{get_config_label_map().get(chave, chave)}' ({e.__class__.__name__}): "
                      "ela fica no config.json.")
    return {chave for chave in SEGREDOS if cfg.get(chave) and _no_cofre.get(chave) == cfg.get(chave)}

def carregar_configuracoes():
    """Carrega as configurações do JSON, completando chaves ausentes com os valores padrão."""
    global _current_config
    carregado = carregar_json(CONFIG_FILE, DEFAULT_CONFIG.copy()) or {}
    if "nota_minima_ti" not in carregado and "nota_minima_envio_automatico" in carregado:
        # Versões antigas tinham uma nota mínima só: cada tipo de vaga começa com ela (nada muda até você ajustar)
        for chave in ("nota_minima_ti", "nota_minima_administrativo", "nota_minima_atendimento", "nota_minima_operacional"):
            carregado[chave] = carregado["nota_minima_envio_automatico"]
    feitas = list(carregado.get("migracoes_feitas") or [])
    novas = [(nome, valores) for nome, valores in MIGRACOES if nome not in feitas]
    for nome, valores in novas:
        carregado.update(valores(carregado) if callable(valores) else valores)
        feitas.append(nome)
    carregado["migracoes_feitas"] = feitas
    _current_config = _normalizar_tipos({**DEFAULT_CONFIG, **carregado})
    _ler_do_cofre(_current_config)
    no_cofre = _guardar_no_cofre(_current_config)
    movidas = [chave for chave in SEGREDOS if chave in no_cofre and carregado.get(chave)]
    if movidas:
        rotulos = get_config_label_map()
        print_log("Chaves e senhas das Configurações guardadas no Gerenciador de Credenciais do Windows ("
                  + ", ".join(rotulos.get(chave, chave) for chave in movidas) + "): o config.json não guarda mais.")
    if set(DEFAULT_CONFIG) - set(carregado) or novas or movidas:
        salvar_configuracoes_internamente()  # Grava as novas chaves e as mudanças de uma vez no arquivo

    if not os.getenv("GEMINI_API_KEY") and _current_config.get("gemini_api_key") and "gemini_api_key" not in no_cofre:
        print_log("DICA DE SEGURANÇA: prefira guardar a chave do Gemini na variável de ambiente GEMINI_API_KEY.")
    if not os.getenv("ANTHROPIC_API_KEY") and _current_config.get("anthropic_api_key") and "anthropic_api_key" not in no_cofre:
        print_log("DICA DE SEGURANÇA: prefira guardar a chave do Claude na variável de ambiente ANTHROPIC_API_KEY.")
    configurar_tesseract()
    atualizar_campos_gui()
    return _current_config

def atualizar_campos_gui():
    """Copia os valores da configuração atual para os campos da página de Configurações."""
    for key, var in _config_entries_ref.items():
        if key in _current_config:
            var.set(_current_config[key])

def salvar_configuracoes_internamente():
    no_cofre = _guardar_no_cofre(_current_config)  # O app continua com as chaves na memória; o arquivo grava vazias as que estão no cofre
    salvar_json_para_arquivo({**_current_config, **dict.fromkeys(no_cofre, "")}, CONFIG_FILE, "Configurações salvas.")

def definir_valor(chave, valor):
    """Altera e salva uma configuração individual (ex.: tema escolhido no menu lateral)."""
    if _current_config.get(chave) == valor:
        return
    _current_config[chave] = valor
    if chave in _config_entries_ref:
        _config_entries_ref[chave].set(valor)
    salvar_configuracoes_internamente()

def definir_perfil_padrao(nome_perfil):
    """Lembra o último perfil usado para abrir com ele na próxima vez."""
    definir_valor("default_profile_name", nome_perfil)

_ao_salvar = []  # Funções que rodam depois que você salva (ex.: ligar o Telegram que acabou de ser configurado)

def ao_salvar(funcao):
    if funcao not in _ao_salvar:
        _ao_salvar.append(funcao)

def salvar_configuracoes_gui(on_profile_selected_callback=None, popular_historico_callback=None, ao_mudar_tema=None):
    """Salva as configurações a partir da GUI e aplica as mudanças necessárias."""
    alteracoes = {}
    for key, var in _config_entries_ref.items():
        novo_valor = var.get()
        if key in BOOL_KEYS:
            novo_valor = _para_bool(novo_valor)
        elif key in INT_KEYS:
            novo_valor = _para_int(novo_valor, DEFAULT_CONFIG[key])
        elif isinstance(novo_valor, str):
            novo_valor = novo_valor.strip()
        if _current_config.get(key) != novo_valor:
            alteracoes[key] = novo_valor

    if not alteracoes:
        msg_info("Configurações", "Nenhuma alteração detectada para salvar.")
        return

    _current_config.update(alteracoes)
    salvar_configuracoes_internamente()
    try:
        import modules.dados_com_validade as validade  # Import local: a validade usa o banco
        validade.registrar_alteracoes(alteracoes)  # Disponibilidade, pretensão e horários mudados agora contam como confirmados
    except Exception as e:
        print_log(f"Não foi possível guardar quando os seus dados foram confirmados: {e}")
    print_log(f"Configurações alteradas: {', '.join(alteracoes)}")
    msg_info("Configurações", "Configurações salvas com sucesso!")

    if "tesseract_cmd_path" in alteracoes:
        configurar_tesseract()
    if "tema" in alteracoes and ao_mudar_tema:
        ao_mudar_tema(alteracoes["tema"])
    if "default_profile_name" in alteracoes and on_profile_selected_callback:
        on_profile_selected_callback(new_profile_name=_current_config["default_profile_name"])
    if SENT_LOG_FILE_KEY in alteracoes and popular_historico_callback:
        popular_historico_callback()
    for funcao in list(_ao_salvar):
        try:
            funcao()
        except Exception as e:
            print_log(f"Depois de salvar as configurações: {e.__class__.__name__}: {e}")

def selecionar_caminho_config(key, entry_var):
    """Permite ao usuário selecionar um arquivo para preencher um campo de configuração."""
    if key == SENT_LOG_FILE_KEY:
        filepath = filedialog.asksaveasfilename(title="Arquivo de Log de Envios", defaultextension=".csv",
                                                filetypes=[("CSV", "*.csv")], confirmoverwrite=False)
    else:
        filepath = filedialog.askopenfilename(title="Selecione o Arquivo", filetypes=[("Executável", "*.exe"), ("Todos os arquivos", "*.*")])
    if filepath:
        entry_var.set(filepath)

def _valor_do_campo(chave):
    var = _config_entries_ref.get(chave)
    return str(var.get()).strip() if var is not None else ""

def testar_api_gemini_gui():
    """Testa a chave e o modelo DIGITADOS na tela (mesmo antes de salvar). Se funcionar, salva os dois."""
    import modules.gemini_api as gemini
    from .utils import na_ui

    chave_campo = _valor_do_campo("gemini_api_key")
    chave = chave_campo or gemini.obter_api_key()
    modelo = _valor_do_campo("gemini_model") or None
    if not chave:
        msg_aviso("API Gemini", "Cole a chave da API do Gemini no campo e clique em Testar.\n"
                                "Crie uma chave grátis em https://aistudio.google.com/apikey")
        return

    def _salvar(modelo_usado):
        if chave_campo:  # Uma chave vinda da variável de ambiente não é copiada para o arquivo
            definir_valor("gemini_api_key", chave_campo)
        definir_valor("gemini_model", modelo_usado)

    def _testar():
        try:
            modelo_usado, resposta = gemini.testar(chave, modelo)
        except gemini.GeminiErro as e:
            msg_erro("Erro API Gemini", str(e))
            return
        na_ui(_salvar, modelo_usado)
        troca = f"\n\n'{modelo}' não respondeu, então o app passou a usar '{modelo_usado}'." if modelo and modelo_usado != modelo else ""
        msg_info("API Gemini", f"Conexão OK!\nModelo: {modelo_usado}\nResposta: {resposta}{troca}\n\nA chave e o modelo foram salvos.")

    print_log("Testando API Gemini...")
    executar_em_thread(_testar)

def testar_api_claude_gui():
    """Testa a chave e o modelo do Claude DIGITADOS na tela (mesmo antes de salvar). Se funcionar, salva os dois
    (e o provedor, se 'Claude' estiver escolhido no campo)."""
    import modules.claude_api as claude
    from .utils import na_ui

    chave_campo = _valor_do_campo("anthropic_api_key")
    chave = chave_campo or claude.obter_api_key()
    modelo = _valor_do_campo("claude_model") or None
    usar_claude = _valor_do_campo("ia_provedor") == "Claude"
    if not chave:
        msg_aviso("API do Claude", "Cole a chave da API do Claude no campo e clique em Testar.\n"
                                   f"Crie uma chave em {claude.URL_CHAVES} (o uso é pago).")
        return

    def _salvar(modelo_usado):
        if chave_campo:  # Uma chave vinda da variável de ambiente não é copiada para o arquivo
            definir_valor("anthropic_api_key", chave_campo)
        definir_valor("claude_model", modelo_usado)
        if usar_claude:
            definir_valor("ia_provedor", "Claude")

    def _testar():
        try:
            modelo_usado, resposta = claude.testar(chave, modelo)
        except claude.ClaudeErro as e:
            msg_erro("Erro API do Claude", str(e))
            return
        na_ui(_salvar, modelo_usado)
        salvos = ("A chave, o modelo e o provedor (Claude) foram salvos." if usar_claude else
                  "A chave e o modelo foram salvos. Para usar o Claude, escolha 'Claude' em 'Provedor de IA' "
                  "e clique em 'Salvar configurações'.")
        msg_info("API do Claude", f"Conexão OK!\nModelo: {modelo_usado}\nResposta: {resposta}\n\n{salvos}")

    print_log("Testando API do Claude...")
    executar_em_thread(_testar)
