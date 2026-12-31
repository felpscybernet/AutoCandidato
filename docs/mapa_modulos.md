# Mapa dos módulos

Gerado por `python scripts/mapa_modulos.py` a partir dos imports do código (o GitHub Actions confere se está em dia).
São 276 módulos e 1019 imports do topo dos arquivos; as setas para `utils` ficam de fora para o desenho caber.

```mermaid
graph LR
  subgraph Interface
    alertas_palavras_gui
    analise_phishing_gui
    bandeja
    barra_de_copia
    biblioteca_scripts_gui
    busca_gui
    calculadora_de_redes_gui
    calculadoras_infra_gui
    candidaturas_gui
    cenarios_suporte_gui
    central_gui
    clt_pj_gui
    cola_de_comandos_gui
    decifrador_vaga_gui
    diagnostico_guiado_gui
    documentacao_ti_gui
    empresas_gui
    explique_ti_gui
    faixa_salarial_gui
    ficha_gui
    fila_chamados_gui
    historias_star_gui
    importar_github_gui
    ingles_ti_gui
    laboratorio_gui
    laboratorios_ti_gui
    lgpd_saude_gui
    logs_gui
    lote_gui
    novas_funcoes_gui
    perguntas_recrutador_gui
    pitch_ti_gui
    plano_90_dias_gui
    plano_certificacao_gui
    plano_de_estudos_gui
    portfolio_github_gui
    portfolio_site_gui
    post_gui
    pratica_sql_gui
    pretensao_salarial_gui
    processo_gui
    radar_gui
    redacao_chamado_gui
    rede_gui
    revisao_gui
    revisor_perfil_gui
    robo_gui
    simulado_certificacao_gui
    simulado_tecnico_gui
    terminal_linux_gui
    treino_ad_m365_gui
    treino_tecnico_gui
    trilha_carreira_gui
    ui_tema
    whatsapp_gui
  end
  subgraph Automação
    agencias_trabalhador
    automacoes
    energia
    fontes_de_vagas
    gmail_oauth
    inbox_monitor
    leitor_de_links
    linkedin_alertas
    linkedin_api
    linkedin_automacao
    newsletters_vagas
    notificacoes
    post_automatico
    post_navegador
    revisita_links
    telegram_bot
    whatsapp_automation
    whatsapp_seguranca
  end
  subgraph IA
    camada_ia
    claude_api
    curriculo_ia
    gemini_api
    ia_cliente
    ia_processing
    laboratorio_ia
    treino_falado
  end
  subgraph Regras
    agenda
    alertas_palavras
    analise_curriculo
    analise_da_busca
    analise_phishing
    apagar_dados
    artigo_ti
    atalho_global
    audio_vaga
    auditoria_ambiente
    autoria_mensagem
    biblioteca_scripts
    calculadora_de_redes
    calculadoras_infra
    categorias_vaga
    celular_agenda
    celular_ajustes
    celular_beneficios
    celular_biblioteca_scripts
    celular_bloqueados
    celular_candidaturas
    celular_cenarios
    celular_certificacao
    celular_chamado
    celular_clt_pj
    celular_comandos
    celular_comparecimentos
    celular_decifrador
    celular_diagnostico
    celular_diario
    celular_documentacao_ti
    celular_documentos
    celular_empresas
    celular_entrevista
    celular_envio_manual
    celular_explique
    celular_faixa_salarial
    celular_fazer_hoje
    celular_fila_chamados
    celular_github
    celular_historias_star
    celular_historico
    celular_importar_github
    celular_indicacao
    celular_infra
    celular_ingles
    celular_laboratorios
    celular_lgpd_saude
    celular_logs
    celular_maratona
    celular_menu
    celular_minha_busca
    celular_modelos
    celular_pagina
    celular_painel
    celular_palavras
    celular_pendencias
    celular_perfil
    celular_perfis
    celular_perguntas_recrutador
    celular_phishing
    celular_pitch
    celular_plano
    celular_plano90
    celular_post_do_dia
    celular_pratica_sql
    celular_pretensao
    celular_projetos
    celular_radar
    celular_redes
    celular_ritmo
    celular_salario
    celular_simulado
    celular_simulado_cert
    celular_site_portfolio
    celular_telas
    celular_terminal_linux
    celular_treino
    celular_treino_ad
    celular_trilha
    celular_vagas
    celular_whatsapp
    cenarios_suporte
    cert_a_plus
    cert_az900
    cert_itil4
    cert_linux_essentials
    cert_network_plus
    cert_security_plus
    checklist_envio
    clt_pj
    cola_de_comandos
    comando_por_email
    condicoes_vaga
    conferencia_contato
    conversa_de_volta
    curriculo_por_vaga
    dados_com_validade
    decifrador_vaga
    diagnostico
    diagnostico_guiado
    divergencias_oferta
    documentacao_ti
    email_manager
    entrevistas
    experimentos
    explicar_decisao
    explique_ti
    faixa_salarial
    ficha_pdf
    fila_chamados
    filtro_golpe
    followup
    fotografia_pagina
    guardiao
    historias_star
    imagem_do_resultado
    importar_github
    ingles_ti
    inicio_windows
    injetor_teclado
    inscricoes_por_email
    inteligencia_salarial
    laboratorios_ti
    lgpd_saude
    logistica_vaga
    lote_presencial
    manutencao
    melhor_horario
    microfone
    modo_demo
    modo_inscricao
    modo_urgente
    motor
    motor_separado
    noticias_ti
    objecoes
    pacote_entrevista
    painel_da_busca
    pausa_geral
    perguntas_recrutador
    pitch_ti
    plano_90_dias
    plano_certificacao
    plano_de_estudos
    portfolio
    portfolio_github
    portfolio_site
    post_facebook
    post_linkedin
    post_redes
    pratica_sql
    prazos_vaga
    pretensao_salarial
    prioridade_vagas
    processo_seletivo
    prontidao
    provas
    proximas_acoes
    qualidade_mensagem
    radar_ti
    redacao_chamado
    rede_contatos
    relatorios
    relatorios_laboratorio
    respostas_rapidas
    revisor_perfil
    robo_respostas
    salario_liquido
    servidor_mobile
    silencio
    simulado_certificacao
    simulado_tecnico
    supervisor
    temperatura
    terminal_linux
    textos_prontos
    treino_ad_m365
    treino_tecnico
    trilha_carreira
    vagas_whatsapp
    verificacao_empresa
    versao_nova
    vinculo_recrutador
    x_api
  end
  subgraph Dados
    busca_rapida
    candidaturas
    cofre_documentos
    config_manager
    diario_busca
    documentos
    envio_seguro
    profile_manager
    registro_envios
    utils
  end
  agencias_trabalhador --> candidaturas
  agencias_trabalhador --> categorias_vaga
  agencias_trabalhador --> condicoes_vaga
  agencias_trabalhador --> config_manager
  agencias_trabalhador --> notificacoes
  agenda --> candidaturas
  agenda --> notificacoes
  alertas_palavras --> candidaturas
  alertas_palavras --> notificacoes
  alertas_palavras_gui --> alertas_palavras
  alertas_palavras_gui --> ui_tema
  analise_da_busca --> candidaturas
  analise_da_busca --> logistica_vaga
  analise_da_busca --> vagas_whatsapp
  analise_phishing --> filtro_golpe
  analise_phishing_gui --> analise_phishing
  analise_phishing_gui --> ui_tema
  apagar_dados --> agenda
  apagar_dados --> candidaturas
  apagar_dados --> config_manager
  apagar_dados --> curriculo_por_vaga
  apagar_dados --> fotografia_pagina
  apagar_dados --> gmail_oauth
  apagar_dados --> linkedin_api
  apagar_dados --> pacote_entrevista
  apagar_dados --> portfolio_site
  apagar_dados --> profile_manager
  apagar_dados --> registro_envios
  apagar_dados --> x_api
  artigo_ti --> apagar_dados
  artigo_ti --> ia_cliente
  artigo_ti --> post_linkedin
  audio_vaga --> candidaturas
  automacoes --> agencias_trabalhador
  automacoes --> alertas_palavras
  automacoes --> candidaturas
  automacoes --> config_manager
  automacoes --> conversa_de_volta
  automacoes --> energia
  automacoes --> envio_seguro
  automacoes --> followup
  automacoes --> fontes_de_vagas
  automacoes --> inbox_monitor
  automacoes --> linkedin_alertas
  automacoes --> linkedin_automacao
  automacoes --> manutencao
  automacoes --> melhor_horario
  automacoes --> newsletters_vagas
  automacoes --> post_automatico
  automacoes --> post_linkedin
  automacoes --> revisita_links
  automacoes --> robo_respostas
  automacoes --> silencio
  automacoes --> supervisor
  automacoes --> vagas_whatsapp
  bandeja --> config_manager
  barra_de_copia --> config_manager
  barra_de_copia --> modo_inscricao
  barra_de_copia --> ui_tema
  biblioteca_scripts --> candidaturas
  biblioteca_scripts_gui --> biblioteca_scripts
  biblioteca_scripts_gui --> ui_tema
  busca_gui --> busca_rapida
  busca_gui --> candidaturas
  busca_gui --> candidaturas_gui
  busca_gui --> ui_tema
  busca_gui --> whatsapp_gui
  busca_rapida --> candidaturas
  calculadora_de_redes --> candidaturas
  calculadora_de_redes_gui --> calculadora_de_redes
  calculadora_de_redes_gui --> ui_tema
  calculadoras_infra_gui --> calculadoras_infra
  calculadoras_infra_gui --> ui_tema
  candidaturas_gui --> agenda
  candidaturas_gui --> automacoes
  candidaturas_gui --> candidaturas
  candidaturas_gui --> categorias_vaga
  candidaturas_gui --> config_manager
  candidaturas_gui --> conversa_de_volta
  candidaturas_gui --> curriculo_ia
  candidaturas_gui --> email_manager
  candidaturas_gui --> entrevistas
  candidaturas_gui --> followup
  candidaturas_gui --> melhor_horario
  candidaturas_gui --> notificacoes
  candidaturas_gui --> pacote_entrevista
  candidaturas_gui --> processo_gui
  candidaturas_gui --> registro_envios
  candidaturas_gui --> relatorios
  candidaturas_gui --> respostas_rapidas
  candidaturas_gui --> revisao_gui
  candidaturas_gui --> robo_respostas
  candidaturas_gui --> silencio
  candidaturas_gui --> temperatura
  candidaturas_gui --> ui_tema
  candidaturas_gui --> whatsapp_automation
  celular_agenda --> agenda
  celular_agenda --> candidaturas
  celular_agenda --> celular_candidaturas
  celular_agenda --> celular_telas
  celular_agenda --> diagnostico
  celular_agenda --> respostas_rapidas
  celular_ajustes --> categorias_vaga
  celular_ajustes --> celular_telas
  celular_ajustes --> condicoes_vaga
  celular_ajustes --> config_manager
  celular_beneficios --> candidaturas
  celular_beneficios --> celular_telas
  celular_beneficios --> condicoes_vaga
  celular_beneficios --> inteligencia_salarial
  celular_beneficios --> salario_liquido
  celular_beneficios --> vagas_whatsapp
  celular_biblioteca_scripts --> biblioteca_scripts
  celular_biblioteca_scripts --> celular_telas
  celular_bloqueados --> celular_candidaturas
  celular_bloqueados --> celular_telas
  celular_bloqueados --> email_manager
  celular_candidaturas --> candidaturas
  celular_candidaturas --> celular_telas
  celular_cenarios --> celular_telas
  celular_cenarios --> cenarios_suporte
  celular_certificacao --> celular_telas
  celular_certificacao --> plano_certificacao
  celular_chamado --> celular_telas
  celular_chamado --> redacao_chamado
  celular_clt_pj --> celular_telas
  celular_clt_pj --> clt_pj
  celular_comandos --> celular_telas
  celular_comandos --> cola_de_comandos
  celular_comparecimentos --> celular_telas
  celular_comparecimentos --> lote_presencial
  celular_comparecimentos --> vagas_whatsapp
  celular_decifrador --> celular_telas
  celular_decifrador --> decifrador_vaga
  celular_diagnostico --> celular_telas
  celular_diagnostico --> diagnostico_guiado
  celular_diario --> celular_telas
  celular_diario --> diario_busca
  celular_documentacao_ti --> celular_telas
  celular_documentacao_ti --> documentacao_ti
  celular_documentos --> candidaturas
  celular_documentos --> celular_telas
  celular_documentos --> cofre_documentos
  celular_empresas --> candidaturas
  celular_empresas --> celular_candidaturas
  celular_empresas --> celular_painel
  celular_empresas --> celular_telas
  celular_entrevista --> candidaturas
  celular_entrevista --> celular_telas
  celular_entrevista --> entrevistas
  celular_envio_manual --> celular_telas
  celular_envio_manual --> config_manager
  celular_envio_manual --> diagnostico
  celular_envio_manual --> email_manager
  celular_envio_manual --> pausa_geral
  celular_envio_manual --> profile_manager
  celular_explique --> celular_telas
  celular_explique --> explique_ti
  celular_faixa_salarial --> celular_telas
  celular_faixa_salarial --> faixa_salarial
  celular_fazer_hoje --> celular_telas
  celular_fazer_hoje --> proximas_acoes
  celular_fila_chamados --> celular_telas
  celular_fila_chamados --> fila_chamados
  celular_github --> celular_telas
  celular_github --> portfolio_github
  celular_historias_star --> celular_telas
  celular_historias_star --> historias_star
  celular_historico --> candidaturas
  celular_historico --> celular_candidaturas
  celular_historico --> celular_painel
  celular_historico --> celular_telas
  celular_historico --> email_manager
  celular_importar_github --> celular_telas
  celular_importar_github --> importar_github
  celular_indicacao --> candidaturas
  celular_indicacao --> celular_telas
  celular_indicacao --> profile_manager
  celular_indicacao --> rede_contatos
  celular_infra --> calculadoras_infra
  celular_infra --> celular_telas
  celular_ingles --> celular_telas
  celular_ingles --> ingles_ti
  celular_laboratorios --> celular_telas
  celular_laboratorios --> laboratorios_ti
  celular_lgpd_saude --> celular_telas
  celular_lgpd_saude --> lgpd_saude
  celular_logs --> apagar_dados
  celular_logs --> celular_painel
  celular_logs --> celular_telas
  celular_logs --> diagnostico
  celular_maratona --> candidaturas
  celular_maratona --> celular_telas
  celular_maratona --> diario_busca
  celular_maratona --> modo_inscricao
  celular_maratona --> vagas_whatsapp
  celular_minha_busca --> celular_telas
  celular_minha_busca --> painel_da_busca
  celular_modelos --> celular_telas
  celular_modelos --> email_manager
  celular_painel --> apagar_dados
  celular_painel --> candidaturas
  celular_painel --> celular_telas
  celular_painel --> config_manager
  celular_painel --> diagnostico
  celular_painel --> followup
  celular_painel --> motor
  celular_painel --> pausa_geral
  celular_painel --> whatsapp_seguranca
  celular_palavras --> alertas_palavras
  celular_palavras --> celular_telas
  celular_pendencias --> candidaturas
  celular_pendencias --> celular_candidaturas
  celular_pendencias --> celular_telas
  celular_pendencias --> config_manager
  celular_pendencias --> diagnostico
  celular_pendencias --> email_manager
  celular_pendencias --> followup
  celular_pendencias --> respostas_rapidas
  celular_pendencias --> robo_respostas
  celular_pendencias --> telegram_bot
  celular_perfil --> celular_telas
  celular_perfil --> radar_ti
  celular_perfil --> revisor_perfil
  celular_perfis --> celular_candidaturas
  celular_perfis --> celular_telas
  celular_perfis --> config_manager
  celular_perfis --> profile_manager
  celular_perguntas_recrutador --> celular_telas
  celular_perguntas_recrutador --> perguntas_recrutador
  celular_phishing --> analise_phishing
  celular_phishing --> celular_telas
  celular_pitch --> celular_telas
  celular_pitch --> pitch_ti
  celular_plano --> celular_telas
  celular_plano --> plano_de_estudos
  celular_plano90 --> celular_telas
  celular_plano90 --> plano_90_dias
  celular_post_do_dia --> candidaturas
  celular_post_do_dia --> celular_telas
  celular_post_do_dia --> post_linkedin
  celular_post_do_dia --> post_redes
  celular_pratica_sql --> celular_telas
  celular_pratica_sql --> pratica_sql
  celular_pretensao --> celular_telas
  celular_pretensao --> pretensao_salarial
  celular_projetos --> candidaturas
  celular_projetos --> celular_telas
  celular_projetos --> portfolio
  celular_radar --> celular_telas
  celular_radar --> radar_ti
  celular_redes --> calculadora_de_redes
  celular_redes --> celular_telas
  celular_ritmo --> celular_telas
  celular_ritmo --> modo_urgente
  celular_salario --> celular_telas
  celular_salario --> salario_liquido
  celular_simulado --> celular_telas
  celular_simulado --> simulado_tecnico
  celular_simulado_cert --> celular_telas
  celular_simulado_cert --> simulado_certificacao
  celular_site_portfolio --> apagar_dados
  celular_site_portfolio --> candidaturas
  celular_site_portfolio --> celular_telas
  celular_site_portfolio --> portfolio_site
  celular_terminal_linux --> celular_telas
  celular_terminal_linux --> terminal_linux
  celular_treino --> celular_telas
  celular_treino --> treino_tecnico
  celular_treino_ad --> celular_telas
  celular_treino_ad --> treino_ad_m365
  celular_trilha --> celular_telas
  celular_trilha --> trilha_carreira
  celular_vagas --> candidaturas
  celular_vagas --> celular_candidaturas
  celular_vagas --> celular_telas
  celular_vagas --> checklist_envio
  celular_vagas --> condicoes_vaga
  celular_vagas --> diagnostico
  celular_vagas --> logistica_vaga
  celular_vagas --> pausa_geral
  celular_vagas --> prazos_vaga
  celular_vagas --> vagas_whatsapp
  celular_whatsapp --> apagar_dados
  celular_whatsapp --> candidaturas
  celular_whatsapp --> celular_painel
  celular_whatsapp --> celular_telas
  celular_whatsapp --> celular_vagas
  celular_whatsapp --> config_manager
  celular_whatsapp --> diagnostico
  celular_whatsapp --> pausa_geral
  celular_whatsapp --> vagas_whatsapp
  celular_whatsapp --> whatsapp_automation
  celular_whatsapp --> whatsapp_seguranca
  cenarios_suporte --> candidaturas
  cenarios_suporte_gui --> cenarios_suporte
  cenarios_suporte_gui --> ui_tema
  central_gui --> automacoes
  central_gui --> barra_de_copia
  central_gui --> candidaturas
  central_gui --> candidaturas_gui
  central_gui --> config_manager
  central_gui --> diagnostico
  central_gui --> energia
  central_gui --> fontes_de_vagas
  central_gui --> ia_cliente
  central_gui --> inbox_monitor
  central_gui --> laboratorio_gui
  central_gui --> painel_da_busca
  central_gui --> plano_de_estudos
  central_gui --> plano_de_estudos_gui
  central_gui --> post_automatico
  central_gui --> post_gui
  central_gui --> processo_gui
  central_gui --> proximas_acoes
  central_gui --> rede_gui
  central_gui --> revisao_gui
  central_gui --> robo_gui
  central_gui --> ui_tema
  central_gui --> whatsapp_automation
  central_gui --> whatsapp_gui
  central_gui --> whatsapp_seguranca
  checklist_envio --> conferencia_contato
  checklist_envio --> email_manager
  claude_api --> config_manager
  clt_pj --> candidaturas
  clt_pj --> salario_liquido
  clt_pj_gui --> clt_pj
  clt_pj_gui --> ui_tema
  cofre_documentos --> candidaturas
  cola_de_comandos --> candidaturas
  cola_de_comandos_gui --> cola_de_comandos
  cola_de_comandos_gui --> ui_tema
  comando_por_email --> config_manager
  comando_por_email --> inbox_monitor
  comando_por_email --> notificacoes
  comando_por_email --> pausa_geral
  conferencia_contato --> candidaturas
  conversa_de_volta --> candidaturas
  conversa_de_volta --> config_manager
  curriculo_ia --> candidaturas
  curriculo_ia --> categorias_vaga
  curriculo_ia --> config_manager
  curriculo_ia --> ia_cliente
  curriculo_por_vaga --> analise_curriculo
  curriculo_por_vaga --> candidaturas
  curriculo_por_vaga --> config_manager
  curriculo_por_vaga --> documentos
  curriculo_por_vaga --> ia_cliente
  dados_com_validade --> candidaturas
  decifrador_vaga --> condicoes_vaga
  decifrador_vaga --> filtro_golpe
  decifrador_vaga_gui --> decifrador_vaga
  decifrador_vaga_gui --> ui_tema
  diagnostico_guiado --> candidaturas
  diagnostico_guiado_gui --> diagnostico_guiado
  diagnostico_guiado_gui --> ui_tema
  diario_busca --> candidaturas
  divergencias_oferta --> condicoes_vaga
  divergencias_oferta --> inteligencia_salarial
  documentacao_ti --> candidaturas
  documentacao_ti_gui --> documentacao_ti
  documentacao_ti_gui --> ui_tema
  email_manager --> candidaturas
  email_manager --> categorias_vaga
  email_manager --> config_manager
  email_manager --> gmail_oauth
  email_manager --> profile_manager
  email_manager --> registro_envios
  email_manager --> ui_tema
  empresas_gui --> candidaturas
  empresas_gui --> ui_tema
  energia --> config_manager
  entrevistas --> candidaturas
  entrevistas --> categorias_vaga
  entrevistas --> ia_cliente
  envio_seguro --> candidaturas
  experimentos --> candidaturas
  experimentos --> config_manager
  explicar_decisao --> candidaturas
  explicar_decisao --> categorias_vaga
  explicar_decisao --> condicoes_vaga
  explicar_decisao --> config_manager
  explicar_decisao --> email_manager
  explicar_decisao --> filtro_golpe
  explicar_decisao --> prazos_vaga
  explicar_decisao --> whatsapp_seguranca
  explique_ti --> candidaturas
  explique_ti_gui --> explique_ti
  explique_ti_gui --> ui_tema
  faixa_salarial --> candidaturas
  faixa_salarial --> categorias_vaga
  faixa_salarial --> inteligencia_salarial
  faixa_salarial_gui --> faixa_salarial
  faixa_salarial_gui --> ui_tema
  ficha_gui --> config_manager
  ficha_gui --> ficha_pdf
  ficha_gui --> ui_tema
  fila_chamados --> candidaturas
  fila_chamados_gui --> fila_chamados
  fila_chamados_gui --> ui_tema
  followup --> candidaturas
  followup --> config_manager
  followup --> email_manager
  followup --> ia_cliente
  fontes_de_vagas --> candidaturas
  fontes_de_vagas --> categorias_vaga
  fontes_de_vagas --> condicoes_vaga
  fontes_de_vagas --> config_manager
  fontes_de_vagas --> curriculo_ia
  fontes_de_vagas --> filtro_golpe
  fontes_de_vagas --> ia_cliente
  fontes_de_vagas --> leitor_de_links
  fontes_de_vagas --> notificacoes
  fontes_de_vagas --> prioridade_vagas
  fontes_de_vagas --> vagas_whatsapp
  gemini_api --> config_manager
  gmail_oauth --> config_manager
  gmail_oauth --> profile_manager
  historias_star --> candidaturas
  historias_star --> pitch_ti
  historias_star_gui --> historias_star
  historias_star_gui --> ui_tema
  ia_cliente --> camada_ia
  ia_cliente --> claude_api
  ia_cliente --> config_manager
  ia_cliente --> gemini_api
  ia_processing --> categorias_vaga
  ia_processing --> config_manager
  ia_processing --> curriculo_ia
  ia_processing --> email_manager
  ia_processing --> filtro_golpe
  ia_processing --> ia_cliente
  ia_processing --> lote_gui
  ia_processing --> profile_manager
  ia_processing --> ui_tema
  ia_processing --> vagas_whatsapp
  imagem_do_resultado --> candidaturas
  importar_github --> candidaturas
  importar_github --> portfolio
  importar_github --> portfolio_site
  importar_github_gui --> importar_github
  importar_github_gui --> ui_tema
  inbox_monitor --> agenda
  inbox_monitor --> candidaturas
  inbox_monitor --> config_manager
  inbox_monitor --> conversa_de_volta
  inbox_monitor --> entrevistas
  inbox_monitor --> gmail_oauth
  inbox_monitor --> ia_cliente
  inbox_monitor --> inscricoes_por_email
  inbox_monitor --> notificacoes
  inbox_monitor --> profile_manager
  inbox_monitor --> provas
  inbox_monitor --> temperatura
  inbox_monitor --> vinculo_recrutador
  ingles_ti --> candidaturas
  ingles_ti_gui --> ingles_ti
  ingles_ti_gui --> ui_tema
  injetor_teclado --> config_manager
  inteligencia_salarial --> condicoes_vaga
  laboratorio_gui --> candidaturas
  laboratorio_gui --> ia_cliente
  laboratorio_gui --> laboratorio_ia
  laboratorio_gui --> manutencao
  laboratorio_gui --> ui_tema
  laboratorio_ia --> candidaturas
  laboratorio_ia --> categorias_vaga
  laboratorio_ia --> condicoes_vaga
  laboratorio_ia --> curriculo_ia
  laboratorio_ia --> entrevistas
  laboratorio_ia --> ia_cliente
  laboratorio_ia --> post_linkedin
  laboratorio_ia --> prazos_vaga
  laboratorio_ia --> vagas_whatsapp
  laboratorios_ti --> candidaturas
  laboratorios_ti_gui --> laboratorios_ti
  laboratorios_ti_gui --> ui_tema
  lgpd_saude --> candidaturas
  lgpd_saude_gui --> lgpd_saude
  lgpd_saude_gui --> ui_tema
  linkedin_alertas --> candidaturas
  linkedin_alertas --> config_manager
  linkedin_alertas --> inbox_monitor
  linkedin_alertas --> notificacoes
  linkedin_alertas --> profile_manager
  linkedin_alertas --> vagas_whatsapp
  linkedin_api --> candidaturas
  linkedin_api --> config_manager
  linkedin_api --> gmail_oauth
  linkedin_api --> profile_manager
  linkedin_automacao --> candidaturas
  linkedin_automacao --> config_manager
  linkedin_automacao --> fotografia_pagina
  linkedin_automacao --> notificacoes
  linkedin_automacao --> vagas_whatsapp
  linkedin_automacao --> whatsapp_automation
  logistica_vaga --> condicoes_vaga
  logistica_vaga --> config_manager
  logs_gui --> diagnostico
  logs_gui --> ui_tema
  lote_gui --> ui_tema
  lote_gui --> vagas_whatsapp
  lote_presencial --> documentos
  manutencao --> candidaturas
  manutencao --> diagnostico
  manutencao --> documentos
  manutencao --> linkedin_automacao
  manutencao --> whatsapp_automation
  melhor_horario --> candidaturas
  modo_demo --> candidaturas
  modo_inscricao --> candidaturas
  modo_inscricao --> config_manager
  modo_urgente --> candidaturas
  modo_urgente --> config_manager
  motor --> config_manager
  motor_separado --> config_manager
  newsletters_vagas --> candidaturas
  newsletters_vagas --> categorias_vaga
  newsletters_vagas --> config_manager
  newsletters_vagas --> fontes_de_vagas
  newsletters_vagas --> leitor_de_links
  newsletters_vagas --> linkedin_alertas
  noticias_ti --> candidaturas
  noticias_ti --> config_manager
  noticias_ti --> fontes_de_vagas
  noticias_ti --> leitor_de_links
  notificacoes --> bandeja
  notificacoes --> config_manager
  novas_funcoes_gui --> alertas_palavras_gui
  novas_funcoes_gui --> analise_phishing_gui
  novas_funcoes_gui --> barra_de_copia
  novas_funcoes_gui --> biblioteca_scripts_gui
  novas_funcoes_gui --> calculadora_de_redes_gui
  novas_funcoes_gui --> calculadoras_infra_gui
  novas_funcoes_gui --> candidaturas
  novas_funcoes_gui --> candidaturas_gui
  novas_funcoes_gui --> cenarios_suporte_gui
  novas_funcoes_gui --> central_gui
  novas_funcoes_gui --> clt_pj_gui
  novas_funcoes_gui --> cola_de_comandos_gui
  novas_funcoes_gui --> config_manager
  novas_funcoes_gui --> decifrador_vaga_gui
  novas_funcoes_gui --> diagnostico_guiado_gui
  novas_funcoes_gui --> documentacao_ti_gui
  novas_funcoes_gui --> explique_ti_gui
  novas_funcoes_gui --> faixa_salarial_gui
  novas_funcoes_gui --> fila_chamados_gui
  novas_funcoes_gui --> historias_star_gui
  novas_funcoes_gui --> importar_github_gui
  novas_funcoes_gui --> ingles_ti_gui
  novas_funcoes_gui --> laboratorios_ti_gui
  novas_funcoes_gui --> lgpd_saude_gui
  novas_funcoes_gui --> painel_da_busca
  novas_funcoes_gui --> perguntas_recrutador_gui
  novas_funcoes_gui --> pitch_ti_gui
  novas_funcoes_gui --> plano_90_dias_gui
  novas_funcoes_gui --> plano_certificacao_gui
  novas_funcoes_gui --> plano_de_estudos_gui
  novas_funcoes_gui --> portfolio_github_gui
  novas_funcoes_gui --> portfolio_site_gui
  novas_funcoes_gui --> post_gui
  novas_funcoes_gui --> pratica_sql_gui
  novas_funcoes_gui --> pretensao_salarial_gui
  novas_funcoes_gui --> redacao_chamado_gui
  novas_funcoes_gui --> rede_gui
  novas_funcoes_gui --> revisao_gui
  novas_funcoes_gui --> revisor_perfil_gui
  novas_funcoes_gui --> robo_gui
  novas_funcoes_gui --> simulado_certificacao_gui
  novas_funcoes_gui --> simulado_tecnico_gui
  novas_funcoes_gui --> terminal_linux_gui
  novas_funcoes_gui --> treino_ad_m365_gui
  novas_funcoes_gui --> ui_tema
  objecoes --> config_manager
  pacote_entrevista --> candidaturas
  pacote_entrevista --> condicoes_vaga
  pacote_entrevista --> documentos
  pacote_entrevista --> entrevistas
  pacote_entrevista --> leitor_de_links
  painel_da_busca --> analise_da_busca
  painel_da_busca --> candidaturas
  painel_da_busca --> condicoes_vaga
  painel_da_busca --> config_manager
  painel_da_busca --> documentos
  painel_da_busca --> processo_seletivo
  painel_da_busca --> ui_tema
  painel_da_busca --> vagas_whatsapp
  painel_da_busca --> versao_nova
  pausa_geral --> candidaturas
  perguntas_recrutador --> candidaturas
  perguntas_recrutador_gui --> perguntas_recrutador
  perguntas_recrutador_gui --> ui_tema
  pitch_ti --> candidaturas
  pitch_ti_gui --> pitch_ti
  pitch_ti_gui --> ui_tema
  plano_90_dias --> candidaturas
  plano_90_dias_gui --> plano_90_dias
  plano_90_dias_gui --> ui_tema
  plano_certificacao --> candidaturas
  plano_certificacao_gui --> plano_certificacao
  plano_certificacao_gui --> ui_tema
  plano_de_estudos --> candidaturas
  plano_de_estudos --> curriculo_ia
  plano_de_estudos --> profile_manager
  plano_de_estudos --> radar_ti
  plano_de_estudos --> treino_tecnico
  plano_de_estudos --> trilha_carreira
  plano_de_estudos_gui --> plano_de_estudos
  plano_de_estudos_gui --> treino_tecnico_gui
  plano_de_estudos_gui --> ui_tema
  portfolio --> candidaturas
  portfolio_github --> candidaturas
  portfolio_github --> portfolio
  portfolio_github_gui --> portfolio_github
  portfolio_github_gui --> ui_tema
  portfolio_site --> candidaturas
  portfolio_site --> portfolio
  portfolio_site_gui --> apagar_dados
  portfolio_site_gui --> candidaturas
  portfolio_site_gui --> portfolio_site
  portfolio_site_gui --> ui_tema
  post_automatico --> candidaturas
  post_automatico --> config_manager
  post_automatico --> ia_cliente
  post_automatico --> linkedin_api
  post_automatico --> notificacoes
  post_automatico --> post_linkedin
  post_automatico --> post_navegador
  post_automatico --> post_redes
  post_automatico --> whatsapp_automation
  post_automatico --> x_api
  post_facebook --> fotografia_pagina
  post_facebook --> whatsapp_automation
  post_gui --> candidaturas
  post_gui --> config_manager
  post_gui --> linkedin_api
  post_gui --> post_automatico
  post_gui --> post_facebook
  post_gui --> post_linkedin
  post_gui --> post_navegador
  post_gui --> post_redes
  post_gui --> ui_tema
  post_gui --> x_api
  post_linkedin --> candidaturas
  post_linkedin --> config_manager
  post_linkedin --> ia_cliente
  post_linkedin --> noticias_ti
  post_linkedin --> notificacoes
  post_navegador --> bandeja
  post_navegador --> fotografia_pagina
  post_navegador --> linkedin_automacao
  post_navegador --> whatsapp_automation
  pratica_sql --> candidaturas
  pratica_sql_gui --> pratica_sql
  pratica_sql_gui --> ui_tema
  pretensao_salarial --> candidaturas
  pretensao_salarial --> clt_pj
  pretensao_salarial --> faixa_salarial
  pretensao_salarial --> inteligencia_salarial
  pretensao_salarial_gui --> pretensao_salarial
  pretensao_salarial_gui --> ui_tema
  prioridade_vagas --> candidaturas
  prioridade_vagas --> categorias_vaga
  prioridade_vagas --> config_manager
  prioridade_vagas --> logistica_vaga
  prioridade_vagas --> prazos_vaga
  processo_gui --> candidaturas
  processo_gui --> config_manager
  processo_gui --> curriculo_ia
  processo_gui --> email_manager
  processo_gui --> ia_cliente
  processo_gui --> processo_seletivo
  processo_gui --> ui_tema
  processo_seletivo --> candidaturas
  processo_seletivo --> condicoes_vaga
  processo_seletivo --> entrevistas
  processo_seletivo --> ia_cliente
  profile_manager --> config_manager
  profile_manager --> ui_tema
  prontidao --> candidaturas
  prontidao --> config_manager
  provas --> candidaturas
  provas --> prazos_vaga
  proximas_acoes --> agenda
  proximas_acoes --> candidaturas
  proximas_acoes --> config_manager
  proximas_acoes --> conversa_de_volta
  proximas_acoes --> dados_com_validade
  proximas_acoes --> diagnostico
  proximas_acoes --> followup
  proximas_acoes --> inscricoes_por_email
  proximas_acoes --> linkedin_api
  proximas_acoes --> manutencao
  proximas_acoes --> notificacoes
  proximas_acoes --> post_automatico
  proximas_acoes --> post_linkedin
  proximas_acoes --> prazos_vaga
  proximas_acoes --> processo_seletivo
  proximas_acoes --> provas
  proximas_acoes --> rede_contatos
  proximas_acoes --> silencio
  proximas_acoes --> temperatura
  proximas_acoes --> vagas_whatsapp
  radar_gui --> artigo_ti
  radar_gui --> curriculo_ia
  radar_gui --> email_manager
  radar_gui --> radar_ti
  radar_gui --> treino_tecnico_gui
  radar_gui --> ui_tema
  radar_ti --> candidaturas
  redacao_chamado --> candidaturas
  redacao_chamado_gui --> redacao_chamado
  redacao_chamado_gui --> ui_tema
  rede_contatos --> candidaturas
  rede_gui --> candidaturas
  rede_gui --> profile_manager
  rede_gui --> rede_contatos
  rede_gui --> ui_tema
  registro_envios --> candidaturas
  relatorios --> candidaturas
  relatorios --> documentos
  relatorios --> registro_envios
  relatorios_laboratorio --> candidaturas
  relatorios_laboratorio --> config_manager
  respostas_rapidas --> candidaturas
  respostas_rapidas --> config_manager
  respostas_rapidas --> email_manager
  revisao_gui --> candidaturas
  revisao_gui --> checklist_envio
  revisao_gui --> cofre_documentos
  revisao_gui --> condicoes_vaga
  revisao_gui --> diario_busca
  revisao_gui --> logistica_vaga
  revisao_gui --> prazos_vaga
  revisao_gui --> textos_prontos
  revisao_gui --> ui_tema
  revisao_gui --> vagas_whatsapp
  revisita_links --> candidaturas
  revisita_links --> condicoes_vaga
  revisita_links --> config_manager
  revisita_links --> leitor_de_links
  revisor_perfil --> ia_cliente
  revisor_perfil --> post_linkedin
  revisor_perfil --> radar_ti
  revisor_perfil_gui --> ia_cliente
  revisor_perfil_gui --> radar_ti
  revisor_perfil_gui --> revisor_perfil
  revisor_perfil_gui --> ui_tema
  robo_gui --> candidaturas
  robo_gui --> config_manager
  robo_gui --> ui_tema
  robo_respostas --> camada_ia
  robo_respostas --> candidaturas
  robo_respostas --> condicoes_vaga
  robo_respostas --> config_manager
  robo_respostas --> dados_com_validade
  robo_respostas --> email_manager
  robo_respostas --> ia_cliente
  robo_respostas --> inbox_monitor
  robo_respostas --> notificacoes
  servidor_mobile --> candidaturas
  servidor_mobile --> celular_menu
  servidor_mobile --> celular_pagina
  servidor_mobile --> celular_telas
  servidor_mobile --> config_manager
  silencio --> candidaturas
  silencio --> config_manager
  simulado_certificacao --> candidaturas
  simulado_certificacao --> simulado_tecnico
  simulado_certificacao_gui --> simulado_certificacao
  simulado_certificacao_gui --> ui_tema
  simulado_tecnico --> candidaturas
  simulado_tecnico_gui --> simulado_tecnico
  simulado_tecnico_gui --> ui_tema
  telegram_bot --> candidaturas
  telegram_bot --> config_manager
  telegram_bot --> notificacoes
  temperatura --> candidaturas
  terminal_linux --> candidaturas
  terminal_linux_gui --> terminal_linux
  terminal_linux_gui --> ui_tema
  textos_prontos --> config_manager
  textos_prontos --> ia_cliente
  textos_prontos --> robo_respostas
  treino_ad_m365 --> candidaturas
  treino_ad_m365_gui --> treino_ad_m365
  treino_ad_m365_gui --> ui_tema
  treino_tecnico --> candidaturas
  treino_tecnico_gui --> treino_tecnico
  treino_tecnico_gui --> ui_tema
  trilha_carreira --> candidaturas
  trilha_carreira_gui --> radar_ti
  trilha_carreira_gui --> trilha_carreira
  trilha_carreira_gui --> ui_tema
  vagas_whatsapp --> agenda
  vagas_whatsapp --> camada_ia
  vagas_whatsapp --> candidaturas
  vagas_whatsapp --> categorias_vaga
  vagas_whatsapp --> checklist_envio
  vagas_whatsapp --> condicoes_vaga
  vagas_whatsapp --> conferencia_contato
  vagas_whatsapp --> config_manager
  vagas_whatsapp --> conversa_de_volta
  vagas_whatsapp --> curriculo_ia
  vagas_whatsapp --> curriculo_por_vaga
  vagas_whatsapp --> email_manager
  vagas_whatsapp --> entrevistas
  vagas_whatsapp --> envio_seguro
  vagas_whatsapp --> experimentos
  vagas_whatsapp --> filtro_golpe
  vagas_whatsapp --> ia_cliente
  vagas_whatsapp --> inbox_monitor
  vagas_whatsapp --> leitor_de_links
  vagas_whatsapp --> notificacoes
  vagas_whatsapp --> prazos_vaga
  vagas_whatsapp --> prioridade_vagas
  vagas_whatsapp --> profile_manager
  vagas_whatsapp --> provas
  vagas_whatsapp --> qualidade_mensagem
  vagas_whatsapp --> registro_envios
  vagas_whatsapp --> temperatura
  vagas_whatsapp --> verificacao_empresa
  vagas_whatsapp --> whatsapp_automation
  vagas_whatsapp --> whatsapp_seguranca
  vinculo_recrutador --> candidaturas
  whatsapp_automation --> autoria_mensagem
  whatsapp_automation --> candidaturas
  whatsapp_automation --> config_manager
  whatsapp_automation --> fotografia_pagina
  whatsapp_automation --> vinculo_recrutador
  whatsapp_automation --> whatsapp_seguranca
  whatsapp_gui --> analise_curriculo
  whatsapp_gui --> analise_da_busca
  whatsapp_gui --> barra_de_copia
  whatsapp_gui --> candidaturas
  whatsapp_gui --> categorias_vaga
  whatsapp_gui --> checklist_envio
  whatsapp_gui --> cofre_documentos
  whatsapp_gui --> condicoes_vaga
  whatsapp_gui --> config_manager
  whatsapp_gui --> curriculo_por_vaga
  whatsapp_gui --> email_manager
  whatsapp_gui --> laboratorio_gui
  whatsapp_gui --> logistica_vaga
  whatsapp_gui --> prazos_vaga
  whatsapp_gui --> profile_manager
  whatsapp_gui --> registro_envios
  whatsapp_gui --> revisao_gui
  whatsapp_gui --> ui_tema
  whatsapp_gui --> vagas_whatsapp
  whatsapp_gui --> whatsapp_automation
  whatsapp_gui --> whatsapp_seguranca
  whatsapp_seguranca --> candidaturas
  whatsapp_seguranca --> config_manager
  whatsapp_seguranca --> notificacoes
  x_api --> config_manager
  x_api --> gmail_oauth
  x_api --> profile_manager
```

## Ciclos de import

Nenhum: os imports que formariam ciclo ficam dentro das funções.
