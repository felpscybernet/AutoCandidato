"""Aba "Novas funções" e a lupa do topo: todas as funções do app (as novas e as que já existiam) numa lista só, com um botão para abrir
cada uma. O alvo de cada função é uma função do app ("modulo:funcao"), uma aba das Configurações ("config:Aba") ou outra página do menu
("pagina:chave"). A lupa, que fica em todas as páginas, deixa só o que combina com o começo das palavras digitadas. Quando uma versão nova
abre pela primeira vez, o item do menu mostra "• novo" até você abrir a aba."""
import re
import sys
import time
from tkinter import TclError

import customtkinter as ctk

from .utils import remover_acentos
import modules.barra_de_copia as barra_de_copia
import modules.calculadora_de_redes_gui as calculadora_de_redes_gui
import modules.candidaturas as cand_db
import modules.candidaturas_gui as candidaturas_gui
import modules.cenarios_suporte_gui as cenarios_suporte_gui
import modules.central_gui as central_gui
import modules.cola_de_comandos_gui as cola_de_comandos_gui
import modules.config_manager as config_mgr
import modules.faixa_salarial_gui as faixa_salarial_gui
import modules.importar_github_gui as importar_github_gui
import modules.ingles_ti_gui as ingles_ti_gui
import modules.painel_da_busca as painel_da_busca
import modules.plano_de_estudos_gui as plano_de_estudos_gui
import modules.portfolio_github_gui as portfolio_github_gui
import modules.portfolio_site_gui as portfolio_site_gui
import modules.post_gui as post_gui
import modules.pratica_sql_gui as pratica_sql_gui
import modules.revisor_perfil_gui as revisor_perfil_gui
import modules.rede_gui as rede_gui
import modules.revisao_gui as revisao_gui
import modules.robo_gui as robo_gui
import modules.clt_pj_gui as clt_pj_gui
import modules.pitch_ti_gui as pitch_ti_gui
import modules.laboratorios_ti_gui as laboratorios_ti_gui
import modules.simulado_tecnico_gui as simulado_tecnico_gui
import modules.plano_90_dias_gui as plano_90_dias_gui
import modules.plano_certificacao_gui as plano_certificacao_gui
import modules.decifrador_vaga_gui as decifrador_vaga_gui
import modules.pretensao_salarial_gui as pretensao_salarial_gui
import modules.redacao_chamado_gui as redacao_chamado_gui
import modules.explique_ti_gui as explique_ti_gui
import modules.calculadoras_infra_gui as calculadoras_infra_gui
import modules.alertas_palavras_gui as alertas_palavras_gui
import modules.analise_phishing_gui as analise_phishing_gui
import modules.diagnostico_guiado_gui as diagnostico_guiado_gui
import modules.perguntas_recrutador_gui as perguntas_recrutador_gui
import modules.documentacao_ti_gui as documentacao_ti_gui
import modules.simulado_certificacao_gui as simulado_certificacao_gui
import modules.treino_ad_m365_gui as treino_ad_m365_gui
import modules.fila_chamados_gui as fila_chamados_gui
import modules.terminal_linux_gui as terminal_linux_gui
import modules.historias_star_gui as historias_star_gui
import modules.lgpd_saude_gui as lgpd_saude_gui
import modules.biblioteca_scripts_gui as biblioteca_scripts_gui
import modules.ui_tema as tema

CHAVE_DA_VISTA = "novas_funcoes_vistas"  # Guarda (no banco) a versão em que você já abriu a aba
SELO = "   •  novo"
AJUDA = ("Todas as funções do app, as novas e as que já existiam. Use a lupa 🔎 no canto de cima (ela fica em todas as páginas): escreva o "
         "começo do nome, como trei, radar ou celular, e só o que combina aparece; Enter abre a primeira. Escreva novo para ver só o que "
         "chegou nas últimas versões.")

# (nome do grupo, ajuda do grupo, [(título, o que faz, alvo, palavras que ajudam a achar)]). As funções novas dizem "Novo na 5.0.x".
GRUPOS = [
    ("Crescer em TI", "", [
        ("📅 Plano de estudos da semana", "Monta um plano de estudos de 7 dias, com até 30 minutos por dia (cartões do treino técnico, passos da trilha de carreira e tecnologias que as vagas pedem e o seu currículo não cita); você marca o que fez e vê a barra da semana e os dias seguidos. A tarefa de hoje aparece também na página Início. Novo na 5.0.52. Também no celular desde a 5.0.62.", "plano_de_estudos_gui:abrir",
         "plano estudos estudo semana semanal rotina habito sequencia dias seguidos tarefas treino trilha radar cartoes"),
        ("🎓 Trilha de carreira em TI", "Degraus do suporte N1 até redes e segurança, cada um com habilidades, uma certificação e um projeto. "
         "Você marca o que já fez e o app mostra o próximo passo. Novo na 5.0.49.", "painel_da_busca:abrir_trilha_de_carreira",
         "carreira estudar certificado ccna comptia plano"),
        ("🧠 Treino técnico de TI", "Cartões de pergunta e resposta de suporte, redes, Linux, SQL, programação, Git, segurança, nuvem e Windows. "
         "O que você erra volta já; o que acerta volta em 1, 3 e 7 dias. Sem IA e sem internet. Novo na 5.0.44.",
         "painel_da_busca:abrir_treino_tecnico", "estudar flashcards prova perguntas"),
        ("🧭 Radar de tecnologias", "Conta quais tecnologias mais aparecem nas vagas de TI que o app leu e mostra se o seu currículo cita cada "
         "uma. Para a que falta, abre buscas de curso grátis e faz um rascunho de artigo. Novo na 5.0.43.", "painel_da_busca:abrir_radar",
         "mercado python docker sql linux"),
        ("🧩 Meus projetos", "Cadastre o que você fez, com as tecnologias e o link. Em cada vaga, o app sugere os projetos que combinam com o "
         "anúncio. Também no celular desde a 5.0.63.", "revisao_gui:abrir_projetos", "portfolio github"),
        ("🎤 Treinar entrevista", "Simulador de entrevista: o app lê a pergunta com a voz do Windows, você responde falando e recebe a "
         "avaliação. Na página Candidaturas, escolha uma vaga e clique em 🎤 Treinar. Novo na 5.0.39: o Modo entrevista, que faz tudo isso "
         "em sequência. Também no celular desde a 5.0.68 (por escrito ou falando pelo teclado do celular).", "pagina:candidaturas",
         "simulador microfone voz ouvir pergunta"),
        ("✍ Post do dia", "Prepara o texto do post do dia (LinkedIn, X e Facebook) para você revisar e publicar; a publicação automática só "
         "roda se você ligar.", "post_gui:abrir", "linkedin publicar artigo"),
        ("🔍 Revisar meu perfil do LinkedIn", "Você cola o título e o texto Sobre do seu perfil do LinkedIn e o app mostra, com ✔ ou ✘ e uma dica em cada, se tamanho, cargo, tecnologias, números, o que você procura e contato estão bons; dá uma nota de 0 a 100 e lista as tecnologias que as vagas de TI lidas pelo app pedem e o seu texto não cita. A IA só sugere se você pedir; nada é postado e o app não guarda o texto. Novo na 5.0.52. Também no celular desde a 5.0.63 (as sugestões da IA ficam só no PC).", "revisor_perfil_gui:abrir",
         "linkedin perfil titulo headline sobre revisar nota recrutador palavras tecnologias mercado sugestoes ia"),
        ("🗃 Praticar SQL", "15 exercícios de consulta (iniciante, intermediário e avançado) com correção na hora, para o teste técnico de vaga de TI: você escreve o SELECT, vê a tabela que ele devolve e o app diz se bate com a resposta certa, com dica e a solução se você travar. O banco dos exercícios é inventado e fica só na memória; a sua consulta só lê e para em 2 segundos. Sem IA e sem internet. Novo na 5.0.53.", "pratica_sql_gui:abrir",
         "sql select consulta banco dados query join group by where having exercicios treino teste tecnico analista dados suporte desenvolvedor tabelas correcao"),
        ("🎧 Cenários de suporte", "12 situações de help desk (suporte N1 e N2) para treinar a entrevista: em cada uma você escolhe o que faria em 3 passos, vê na hora o porquê de cada opção e, no fim, a sequência ideal e uma frase para contar na entrevista. A melhor nota de cada cenário fica guardada. Sem IA e sem internet. Novo na 5.0.53.", "cenarios_suporte_gui:abrir",
         "suporte help desk n1 n2 chamado atendimento cenarios situacoes entrevista usuario impressora rede senha incidente prioridade comportamental treino"),
        ("🌐 Inglês para TI", "Cartões de vocabulário técnico em inglês (101 termos de trabalho, suporte, desenvolvimento, redes e reuniões, com os falsos cognatos avisados) e 16 perguntas de entrevista com tradução, esqueleto de resposta para você completar com a sua história e dica. Até 10 cartões por dia (no máximo 5 novos): o que você erra volta hoje; o que acerta volta em 1, 3, 7 e 14 dias. Sem IA e sem internet. Novo na 5.0.53.", "ingles_ti_gui:abrir",
         "ingles english idioma vocabulario vocabulary flashcards cartoes termos palavras repeticao espacada entrevista frases perguntas traducao falar documentacao remoto remota internacional reuniao email suporte"),
        ("🧮 Calculadora de redes e sub-redes", "Digite um endereço com a máscara (192.168.10.37/26 ou 192.168.10.37 255.255.255.192) e veja a rede, o broadcast, o primeiro e o último host, quantos hosts úteis, a máscara curinga e a conta em binário. Divide um bloco em sub-redes iguais ou uma para cada setor (VLSM), com a tabela pronta para copiar, e tem um treino com exercícios sorteados e a conta passo a passo, para a prova técnica de suporte e infraestrutura. Só o placar do treino fica guardado; nada do que você digita é salvo. Sem IA e sem internet. Novo na 5.0.54.", "calculadora_de_redes_gui:abrir",
         "rede redes subrede subredes mascara cidr ip ipv4 wildcard curinga broadcast binario vlsm hosts endereco calculadora calcular dividir exercicios treino prova teste tecnico suporte infraestrutura infra ccna network"),
        ("📋 Cola de comandos de TI", "Consulta e treino de 124 comandos de TI (Windows, Linux, Git, redes e banco de dados): busque sem acento, copie o comando ou um exemplo pronto e treine com 4 opções por pergunta; o que você erra volta na mesma sessão. Os que apagam, reiniciam ou derrubam a rede trazem um aviso de cuidado, e os exemplos usam nomes de mentira. O app só mostra e copia: nunca executa nada. Sem IA e sem internet. Novo na 5.0.54.", "cola_de_comandos_gui:abrir",
         "comandos comando cola colinha terminal prompt cmd powershell windows linux bash git sql redes ipconfig ping ssh chmod sudo commit branch consulta copiar treino treinar memorizar suporte infraestrutura sysadmin devops entrevista teste tecnico"),
        ("🐙 Preparar meu GitHub", "Checklist de 14 itens para deixar o seu GitHub pronto para o recrutador (perfil, projetos, código e extras), cada um com o porquê e um jeito simples de fazer, nota de 0 a 100 e por qual começar; e um gerador de README.md em Markdown com o que você escrever ou já cadastrou em Meus projetos, que deixa [preencha] no que faltar e nunca inventa tecnologia. Sem IA e sem internet; o app não entra no seu GitHub e as marcas ficam só neste computador. Novo na 5.0.54.", "portfolio_github_gui:abrir",
         "github readme repositorio repositorios perfil recrutador portfolio projetos vitrine checklist commits commit testes demonstracao prints topicos topics licenca gitignore segredos senha chave token bio fixados documentacao markdown nota preparar mit"),
        ("📥 Importar do GitHub", "Traz os seus repositórios públicos do GitHub para o Meus projetos: você escreve o seu usuário, o app lista os repositórios (só lê o que qualquer pessoa vê, sem login e sem senha) e você marca os que viram projetos, com nome, linguagem e assuntos como tecnologias, descrição e link. Já vêm desmarcados as cópias de outros repositórios, os vazios, os arquivados, o repositório do seu perfil, os que já estão cadastrados e os de nome que pode assustar quem recruta (como programa espião); dos que sobram, só os 6 mais recentes vêm marcados (um portfólio mostra de 3 a 6). Repositório privado não aparece: cadastre à mão. Nada é publicado e nada é apagado. Novo na 5.0.67. Também no celular e no botão Importar do GitHub da janela Meus projetos.",
         "importar_github_gui:abrir",
         "github importar importacao repositorio repositorios repos projetos portfolio trazer cadastrar buscar usuario meus projetos vitrine recrutador topicos linguagem"),
        ("🌐 Meu site de portfólio", "Monta a página do seu portfólio (um arquivo index.html) com os projetos de Meus projetos e o que você escrever sobre você: nome, cargo, resumo, e-mail, LinkedIn, GitHub e foto. Você escolhe quais projetos entram, vê como fica no navegador e grava numa pasta; se a pasta já tem um index.html que o app não fez, ele só troca com a sua confirmação e guarda o antigo. Só entra o que está cadastrado (o que faltar vira aviso), a página não puxa nada da internet e vale no tema claro e no escuro. O app não publica nada: mostra o passo a passo para o GitHub Pages ou o Netlify Drop. Sem IA e sem internet; o que você escreve fica só neste computador. Novo na 5.0.66. Também no celular (gera a página no PC).",
         "portfolio_site_gui:abrir",
         "site portfolio portifolio pagina html projetos vitrine github pages netlify vercel publicar online link curriculo recrutador foto contato linkedin gerar gerador index meus projetos"),
        ("🎙 Ensaio do pitch de 1 minuto", "Escreva 4 respostas curtas (quem você é, o que sabe fazer, uma conquista com número e o que busca) e o app monta o seu “fale sobre você” de 1 minuto, sem inventar nada: confere o tamanho e o tempo estimado, se a conquista tem número, se diz o cargo que você busca, as muletas de fala (tipo, né, então) e as frases longas, e dá uma nota de 0 a 100 mostrando a conta. Depois você ensaia com uma contagem regressiva de 60 segundos e o app guarda os últimos 10 tempos e o melhor. Sem IA e sem internet; as respostas ficam só neste computador. No celular: montar, conferir e salvar. Novo na 5.0.55.",
         "pitch_ti_gui:abrir",
         "pitch ensaio ensaiar apresentacao entrevista fale sobre voce minuto cronometro contagem regressiva muletas oratoria conquista resultado"),
        ("🔬 Laboratórios guiados (homelab)", "12 laboratórios práticos de TI para fazer em máquinas virtuais no seu computador, do mais fácil ao mais difícil (máquina virtual, SSH, rede com IP fixo, Wireshark, usuários e permissões, site no GitHub Pages, DHCP e DNS, Samba, backup com cron, firewall e fail2ban, scripts em Python e monitoramento): cada um traz o aviso de segurança, os passos para marcar com o comando para copiar, o que mostrar no GitHub (nome do repositório, o que enviar e um esqueleto de README) e um jeito de contar na entrevista, sempre só com o que você marcou como feito e com [preencha] no que só você sabe. O app só mostra e copia: nunca baixa nem executa nada. Sem IA e sem internet; as marcas e o dia da conclusão ficam só neste computador. Novo na 5.0.56.",
         "laboratorios_ti_gui:abrir",
         "laboratorio laboratorios lab homelab maquina virtual virtualbox vm ubuntu linux servidor ssh chave rede redes ip fixo netplan wireshark ping dns dhcp dnsmasq usuarios grupos permissoes sudo samba compartilhamento backup cron firewall ufw fail2ban seguranca python script automacao monitoramento prometheus github pages readme portfolio projeto pratica experiencia suporte infraestrutura sysadmin devops entrevista iniciante"),
        ("🏁 Simulado de prova técnica", "Prova de verdade para suporte N1 e N2: 80 questões de 8 áreas (hardware, Windows, Linux, redes, segurança, atendimento, nuvem e SQL), 10, 20 ou 40 por vez com 1 min 30 s cada, nota de 0 a 100, nota por área, o porquê de cada erro, lista “Revise isto” e histórico das últimas 10 provas. Sem IA e sem internet; só a nota e o histórico ficam neste computador. No celular: uma questão por tela. Novo na 5.0.56.",
         "simulado_tecnico_gui:abrir",
         "simulado prova teste tecnico suporte n1 n2 helpdesk infraestrutura questoes multipla escolha nota tempo cronometro correcao hardware windows linux redes seguranca atendimento itil nuvem sql scripts treino entrevista revisar"),
        ("🌱 Primeiros 90 dias no emprego", "Plano de 30-60-90 dias para o seu cargo de TI (suporte, infraestrutura, desenvolvimento, dados ou segurança): caixinhas para marcar, até 3 itens seus por fase, data de início que mostra a fase de hoje e quantos dias faltam, resposta de entrevista de 60 a 90 segundos, plano em lista para o gestor e 6 perguntas para a primeira semana. O app só guarda suas marcas e copia os textos. Sem IA e sem internet. Novo na 5.0.57.",
         "plano_90_dias_gui:abrir",
         "90 dias 30 60 plano primeiros dias emprego recem contratado contratacao admissao integracao onboarding periodo experiencia gestor chefe lider entrevista pitch resposta perguntas primeira semana fase fases metas objetivos checklist caixinhas lista suporte helpdesk infraestrutura infra redes desenvolvimento dev programador dados bi analista seguranca junior cargo ti rotina aprender observar entregar propor melhorar"),
        ("🎖 Planejador de certificação", "Planejador de certificação de TI: escolha entre CompTIA A+, Network+, Security+, LPI Linux Essentials, ITIL 4 Foundation, Azure Fundamentals (AZ-900), AWS Cloud Practitioner e o Certificado de Suporte de TI do Google, diga a data da prova e as horas por semana, e o app monta o plano semana a semana (as 2 últimas semanas ficam para revisão e simulados), avisa com delicadeza se o tempo não cabe e sugere adiar, e acompanha os tópicos que você marca (no ritmo ou atrasado). Traz o modelo de «como contar no currículo», que só diz que você tem a certificação depois de marcar «passei». O app não traz código de exame, preço nem nota mínima: confira o guia de objetivos da versão atual no site oficial antes de pagar. Sem IA e sem internet. Novo na 5.0.57.",
         "plano_certificacao_gui:abrir",
         "certificacao certificacoes certificado certificados prova provas exame plano semanas cronograma estudo estudar horas progresso topicos curriculo iniciante entrada comptia plus network security linux lpi essentials itil azure az 900 aws cloud nuvem practitioner google suporte help desk ti"),
        ("🕵 Decifrar vaga de TI", "Cole o texto de um anúncio de vaga de TI e veja o nível provável, o que é obrigatório e o que é desejável, as siglas e tecnologias explicadas, os sinais de alerta e as perguntas para fazer ao recrutador. Tudo no seu PC, sem IA e sem internet; o texto colado não é guardado em lugar nenhum. Novo na 5.0.57.",
         "decifrador_vaga_gui:abrir",
         "decifrar decifrador vaga anuncio requisitos obrigatorio desejavel siglas tecnologias nivel junior pleno senior experiencia anos salario beneficios contrato clt pj golpe fraude alerta sinais recrutador perguntas entrevista curriculo comparar suporte ti"),
        ("🏷 Pretensão e contraproposta", "Monta a resposta para “qual a sua pretensão salarial?” (faixa, número único e textos para formulário, WhatsApp, triagem e entrevista) e a contraproposta quando a oferta vem abaixo, com a conta à vista; sem IA e sem internet. Também no celular. Novo na 5.0.58.",
         "pretensao_salarial_gui:abrir",
         "pretensao salarial salario contraproposta proposta oferta negociar negociacao entrevista triagem recrutador clt pj beneficios faixa piso"),
        ("🎫 Escrever um bom chamado", "10 situações de suporte inventadas (impressora, VPN, e-mail, acesso a pasta, link suspeito...): você escreve o chamado (título, descrição, o que já tentou, impacto e urgência, próximo passo), escolhe o tipo (Incidente ou Requisição) e a prioridade (P1 a P4), e o app confere na hora, sem IA e sem internet. Dá um ✔ ou ✘ com dica em cada item, avisa das palavras que enfraquecem o chamado (“não funciona”, “urgente!!!”, “como sempre”), mostra a nota de 0 a 100 com a conta e um chamado-modelo ao lado do seu, com botão para copiar o modelo em branco. É uma régua simples, que não entende o sentido do texto. Só a melhor nota de cada situação fica guardada; o que você escreve não. Novo na 5.0.58.",
         "redacao_chamado_gui:abrir",
         "chamado chamados ticket tickets helpdesk help desk suporte atendimento n1 n2 incidente requisicao problema prioridade p1 p2 p3 p4 impacto urgencia matriz titulo descricao escrever redigir redacao modelo template entrevista nota"),
        ("🗣 Explique em 20 segundos", "Pratique explicar em 20 segundos os conceitos de TI que mais caem em entrevista (DNS, RAID, VPN, SLA, Git...): o app confere o seu texto sem IA, dá nota de 0 a 100 e só depois mostra a explicação-modelo. Também no celular. Novo na 5.0.58.",
         "explique_ti_gui:abrir",
         "explicar explicacao entrevista conceito conceitos 20 segundos nota analogia siglas muletas dns dhcp vpn nat vlan tcp udp raid backup sla itil api rest git sql join firewall mfa phishing criptografia hash docker cache"),
        ("💽 Calculadoras de infraestrutura", "Seis calculadoras de infraestrutura para o dia a dia e a entrevista: tempo de cópia num link (bits × bytes), capacidade de RAID 0/1/5/6/10, janela e espaço de backup, disponibilidade e SLA (também peças em série e em paralelo), autonomia de nobreak e conversor de unidades (KB × KiB). Cada uma mostra a conta passo a passo, uma frase pronta para dizer na entrevista e as premissas; sem IA, sem internet e sem guardar nada. Também no celular. Novo na 5.0.59.",
         "calculadoras_infra_gui:abrir",
         "calculadora calculadoras calcular infra infraestrutura raid backup sla disponibilidade uptime noves nobreak ups bateria autonomia transferencia copia banda link mbps gbps bits bytes mb gb tb mib gib tib conversor unidades janela retencao incremental completo serie paralelo redundancia disco discos capacidade windows entrevista sysadmin suporte helpdesk ti conta"),
        ("🎣 Analisar e-mail suspeito", "Cole um e-mail suspeito (com o cabeçalho) e veja os sinais de golpe por gravidade: remetente, SPF/DKIM/DMARC, caminho do e-mail, links e anexos, com o que fazer agora. Tudo no seu PC, sem IA e sem internet; nenhum link é aberto e o texto colado não é guardado em lugar nenhum. Também no celular. Novo na 5.0.59.",
         "analise_phishing_gui:abrir",
         "phishing golpe fraude email suspeito falso cabecalho spf dkim dmarc remetente received link desarmado anexo seguranca denunciar suporte ti entrevista"),
        ("🌳 Diagnóstico passo a passo", "Pratique o diagnóstico de suporte (N1 e N2): siga a árvore de 10 casos do dia a dia, do mais simples ao mais profundo, ou faça uma rodada de 5 sintomas com ✔ ou ✘ na hora. Também no celular. Novo na 5.0.61.",
         "diagnostico_guiado_gui:abrir",
         "diagnostico arvore decisao passo triagem suporte helpdesk n1 n2 chamado escalar sintoma causa troubleshooting entrevista impressora vpn wifi senha bloqueada cabo reiniciar internet lento"),
        ("🙋 Perguntas para o recrutador", "Escolha o tipo de vaga de TI (suporte, infraestrutura, desenvolvimento, dados, segurança ou nuvem) e monte o seu roteiro de até 8 perguntas para o recrutador, cada uma com o porquê e como é uma boa resposta; marque os sinais de alerta que percebeu (o que podem significar e como perguntar sem soar mal) e veja a orientação. É um guia geral escrito no app, sem IA e sem internet: não consulta a empresa nem a lei, e sinal de alerta não é prova de nada. Só as caixinhas marcadas ficam guardadas. Também no celular. Novo na 5.0.69.",
         "perguntas_recrutador_gui:abrir",
         "perguntas perguntar recrutador recrutadora rh entrevista entrevistador roteiro sinais sinal alerta bandeira vermelha vaga empresa proposta contrato suporte helpdesk infraestrutura redes servidores desenvolvimento dev dados bi sql seguranca cloud devops sre equipe gestor treinamento certificacao beneficios remuneracao salario plantao sobreaviso jornada remoto copiar celular"),
        ("📚 Documentação de TI", "Escreva um runbook, um POP ou um post-mortem sem culpados para uma de 6 situações de TI inventadas e veja na hora, sem IA e sem internet, um ✔ ou ✘ com dica em cada item, a nota de 0 a 100 com a conta e um documento-modelo ao lado do seu, com botão para copiar o modelo em branco. É uma régua simples (seções, comandos, passos, horários, causa raiz, ações com dono e prazo, linguagem de culpa, senha escrita): não sabe se o seu procedimento está tecnicamente certo. Só a melhor nota de cada situação fica guardada; o que você escreve não. Também no celular. Novo na 5.0.69.",
         "documentacao_ti_gui:abrir",
         "documentacao documentar runbook runbooks pop procedimento operacional padrao post-mortem postmortem posmortem culpados culpa incidente causa raiz cinco porques linha do tempo acoes corretivas licoes escrever redigir modelo template nota checklist passo a passo wiki suporte infraestrutura sysadmin ti entrevista"),
        ("🏅 Simulado de certificação", "Prova de treino para certificações de entrada em TI (CompTIA A+, Network+, Security+, LPI Linux Essentials, ITIL 4 e Microsoft AZ-900): 10, 20 ou 40 questões escritas para este app, de uma certificação inteira ou de um domínio só, com 1 min 30 s cada, nota de 0 a 100, nota por domínio, o porquê de cada erro, lista “Revise isto” e histórico das últimas 10 provas de cada certificação. As questões não são as da prova de verdade e a nota é só uma referência de estudo: a prova oficial muda de versão, então estude pelo guia de objetivos oficial. Sem IA e sem internet; só a nota e o histórico ficam neste computador. No celular: uma questão por tela. Novo na 5.0.69.",
         "simulado_certificacao_gui:abrir",
         "simulado certificacao certificacoes prova provas teste questoes multipla escolha estudo treino nota dominio dominios gabarito revisar historico cronometro tempo comptia lpi linux essentials itil azure microsoft az900 security network fundamentos"),
        ("👥 Treino de Active Directory e Microsoft 365", "12 chamados inventados de administração (conta bloqueada, funcionário novo, licença, link suspeito) em 3 níveis: você escolhe o próximo passo, vê na hora o porquê de cada opção e, no fim, recebe a nota (a melhor de cada situação fica guardada), o procedimento correto, as ferramentas relacionadas e a armadilha mais comum. Também no celular. Sem IA e sem internet; conteúdo escrito de memória: confira na documentação oficial da Microsoft. Novo na 5.0.70.",
         "treino_ad_m365_gui:abrir",
         "active directory ad microsoft 365 m365 office usuario senha bloqueio conta grupo gpo politica licenca mfa dominio suporte chamado treino powershell exchange helpdesk"),
        ("🎯 Fila de chamados: quem atender primeiro?", "Cinco chamados de uma clínica inventada chegam ao mesmo tempo: você monta a ordem de atendimento e o app compara com a ordem que as regras dão (tabela impacto × urgência, segurança sobe um nível, VIP não muda a prioridade, incidente antes de requisição, prazo e chegada), dá nota de 0 a 100 pelos pares certos, explica cada chamado e mostra a armadilha da rodada. 12 rodadas em 3 níveis, sem IA e sem internet; só a melhor nota de cada rodada fica guardada. Também no celular. Novo na 5.0.70.",
         "fila_chamados_gui:abrir",
         "fila chamados prioridade sla helpdesk plantao atendimento impacto urgencia itil suporte treino triagem incidente requisicao vip nivel p1 p2 p3 p4 entrevista ordem seguranca prazo"),
        ("🐧 Praticar terminal Linux", "Terminal de treino 100% simulado, para a prova técnica de suporte e infraestrutura: você digita 19 comandos (ls, cd, cat, grep, chmod, find, sort e outros) num sistema de arquivos inventado, em 20 missões de 4 níveis (navegar, arquivos, texto e administração), com 3 dicas, solução e de 1 a 3 estrelas por missão (a melhor fica guardada). Nada roda no seu computador, sem IA e sem internet; são versões simples dos comandos do Linux de verdade (sem script, variável, sudo nem muitas opções): o comando ajuda mostra o que o treino aceita. Também no celular. Novo na 5.0.70.",
         "terminal_linux_gui:abrir",
         "terminal linux bash shell comando comandos grep chmod praticar treino ls cd find pipe permissoes arquivos pasta suporte infraestrutura sysadmin prova teste tecnico"),
        ("⭐ Minhas histórias para entrevista (STAR)", "Um caderno das suas histórias reais de trabalho no método STAR (Situação, Tarefa, Ação e Resultado), para a pergunta clássica de entrevista “conte uma vez em que…”: você guarda até 30 histórias, escolhe a competência de cada uma (10 competências, como pressão, conflito, prioridades e iniciativa) e o app faz uma revisão sem IA (as 4 partes, primeira pessoa, resultado concreto, tamanho e nomes de terceiros) e monta o roteiro falado de 2 minutos. Mostra quais das 40 perguntas de comportamento já têm história e deixa ensaiar com sorteio de pergunta. Tem uma história de exemplo, inventada e marcada como exemplo. Sem IA e sem internet; a revisão é por regras simples e pode errar. Também no celular. Novo na 5.0.71.",
         "historias_star_gui:abrir",
         "historias historia star situacao tarefa acao resultado entrevista comportamento comportamental competencias competencia perguntas ensaio ensaiar roteiro revisao exemplo experiencia pressao conflito prioridades iniciativa cobertura storytelling"),
        ("🔐 LGPD e dados de saúde para TI", "Estude LGPD e dados de saúde para trabalhar com TI em clínica, hospital ou laboratório: 20 cartões de noções (cada um com exemplo numa clínica inventada e o que a TI faz), 24 casos do dia a dia em 3 níveis em que você escolhe o que faria e vê o porquê de cada opção e o que fazer na prática (a melhor nota de cada caso fica guardada) e uma lista de verificação de 24 itens para a TI de uma clínica, com a porcentagem pronta e um botão que copia o plano de melhoria. Material de estudo escrito de memória, sem IA e sem internet; não é aconselhamento jurídico. Também no celular. Novo na 5.0.71.",
         "lgpd_saude_gui:abrir",
         "lgpd privacidade protecao dados saude prontuario sigilo paciente pacientes clinica hospital laboratorio dpo encarregado titular consentimento incidente vazamento seguranca backup criptografia logs auditoria fornecedor descarte checklist plano melhoria anpd compliance caso casos"),
        ("📃 Biblioteca de scripts de TI", "36 scripts curtos de PowerShell, Bash e Python para suporte e infraestrutura (disco, usuários, rede, logs, inventário, backup e limpeza em modo seguro), cada um com para que serve, o código para copiar, como testar com segurança, os cuidados e a resposta pronta para a entrevista. Os que alteram algo nascem em modo ensaio, e o app só mostra e copia: nunca executa nada. Tem uma conferência de segurança por regras simples (que não prova que um script é seguro), busca, filtros por linguagem e categoria e a marca “Já estudei”. Escritos de memória e conferidos só quanto à sintaxe: teste num computador de laboratório. Também no celular. Novo na 5.0.71.",
         "biblioteca_scripts_gui:abrir",
         "script scripts powershell bash python shell automacao disco usuarios logs backup limpeza rede servico inventario csv whatif suporte infraestrutura sysadmin windows linux"),
    ]),
    ("Achar e escolher vagas", "", [
        ("🔔 Aviso por palavra-chave", "Escreva ferramentas, cargos ou cidades (zabbix, active directory, suporte + brasília) e, quando uma vaga nova dos sites de vagas, das newsletters, das agências ou dos alertas do LinkedIn trouxer a palavra, o aviso vai para o celular na hora, sem esperar a prioridade da vaga: no máximo 10 por dia, por e-mail ou Telegram, conforme a aba de avisos. Dá para colar o texto de um anúncio e ver se avisaria, e há a lista dos últimos avisos. O app só avisa: nunca se inscreve por você. Também no celular. Novo na 5.0.69.",
         "alertas_palavras_gui:abrir",
         "aviso avisos alerta alertas palavra chave palavras chaves vaga vagas nova novas ferramenta ferramentas cargo cidade regra regras zabbix active directory suporte brasilia celular telegram email notificacao notificar sites newsletters agencias teste anuncio historico sino"),
        ("🧾 Revisar vagas pelo teclado", "Uma vaga por vez: E envia, D deixa para depois, X descarta e Espaço mostra o anúncio. O limite por "
         "dia continua valendo.", "revisao_gui:abrir_lote", "triagem atalhos"),
        ("💰 Salários e benefícios", "As vagas abertas com salário escrito no anúncio, do maior para o menor.", "revisao_gui:abrir_beneficios",
         "salario pagamento"),
        ("💵 Faixa salarial por cargo (TI)", "Mostra quanto os anúncios de TI que o app leu nos últimos 90 dias pagam em cada tipo de cargo (menor, mediana e maior salário escrito) e copia a pretensão sugerida: a mediana do cargo que você escolher. Novo na 5.0.52.",
         "faixa_salarial_gui:abrir", "faixa salarial salario pretensao cargo ti mediana minimo maximo anuncios quanto pagam suporte help desk infraestrutura redes desenvolvimento dados bi seguranca copiar"),
        ("⚖ Comparador CLT × PJ", "Compara uma oferta CLT com uma PJ: diz quanto cobrar como PJ para valer o mesmo que o CLT (ou o CLT equivalente a uma nota PJ), somando 13º, férias, FGTS, benefícios e PLR e descontando INSS, IR, imposto do PJ e contador. As premissas ficam à vista e podem ser mudadas; sem IA e sem internet. Também no celular. Novo na 5.0.55.",
         "clt_pj_gui:abrir",
         "clt pj cnpj comparar comparador oferta proposta salario nota fiscal mei simples nacional contador ferias decimo terceiro 13 fgts beneficios vr va plr bonus liquido imposto equivalente"),
        ("🏃 Maratona de inscrições", "As inscrições pelo link, uma a uma, das que vencem primeiro, com cronômetro. No fim, o resumo vai para "
         "o diário da busca. Também no celular desde a 5.0.68.", "barra_de_copia:abrir_maratona", "formulario inscricao"),
        ("📍 Feirões e comparecimentos", "As vagas em que você precisa ir (feirão, presencial) numa tela só, com aviso no celular na véspera.",
         "revisao_gui:abrir_comparecimentos", "presencial"),
        ("⚙ Salário mínimo e horário de trabalho", "Deixa de fora a vaga que diz pagar menos do que você aceita e avisa quando uma entrevista "
         "bate com o seu horário de trabalho. Novo na 5.0.39.", "config:Vagas", "salario minimo expediente choque agenda"),
        ("⚙ Aviso na hora de vaga de TI muito boa", "A vaga dos seus tipos com prioridade muito alta vai para o celular na hora (no máximo 5 "
         "por dia). Quem se inscreve é você. Novo na 5.0.39.", "config:Vagas", "notificacao celular prioridade"),
        ("⚙ Vagas remotas e concursos de TI", "Programathor (vagas remotas) e as notícias de concursos de TI do DF (PCI Concursos). Vêm "
         "desligados: ligue em Sites de vagas. Novo na 5.0.39.", "config:Vagas", "remoto home office concurso programathor"),
        ("⚙ Tipos de vaga e contratos que você não quer", "Escolha os tipos de vaga que procura (ex.: TI, Administrativo) e os contratos que "
         "não quer (estágio, PJ...): o app deixa o resto de fora.", "config:Vagas", "filtro estagio pj"),
    ]),
    ("No celular e longe do PC", "", [
        ("📱 Página do celular (Wi-Fi de casa)", "Mande o texto ou a foto de uma vaga pelo celular, veja o resumo do dia e o plano de estudos da "
         "semana, controle o app (parar tudo e retomar) e use funções de TI direto no celular com o botão Mais funções de TI: O que fazer hoje, "
         "treino técnico, inglês, SQL, cenários de suporte, calculadora de redes, cola de comandos e checklist do GitHub. A janela mostra o "
         "endereço, o código e o QR Code, e também o endereço de fora de casa pelo Tailscale. O app Android se atualiza sozinho. Novo na 5.0.55: "
         "candidaturas, salário líquido, faixa salarial, trilha de carreira, radar de tecnologias, diário da busca, resumo da busca, salários e benefícios, feirões, o post do dia (abre no X com o texto pronto) e uma lupa na lista de funções, além de mais funções de TI.",
         "central_gui:abrir_pagina_do_celular", "android apk qr tailscale wifi vpn proton fora de casa atualizar celular funcoes resumo hoje estudo plano compartilhar telegram estudo feito candidaturas funil salario liquido faixa trilha tecnologias diario anotacao resumo semana feirao comparecer beneficios mapa post postar tweet lupa procurar"),
        ("⚙ Telegram e controle de longe", "Avisos no Telegram e pausa geral pelo celular: /parar 6 (horas) e /retomar; também dá para parar "
         "por e-mail. Novo na 5.0.45.", "config:Avisos e aparência", "bot token parar retomar pausa email"),
    ]),
    ("Acompanhar a sua busca", "", [
        ("📈 Minha busca", "O resumo da semana e do mês, com PDF, imagem do resultado, Raio-X das vagas e as ferramentas de TI (Radar, Treino e "
         "Trilha).", "painel_da_busca:abrir", "resumo relatorio"),
        ("🖼 Imagem do meu resultado", "Gera uma imagem de 1080×1080 com os números da semana, sem empresa, recrutador ou contato, para você "
         "postar. Novo na 5.0.40.", "novas_funcoes_gui:_imagem_do_resultado", "compartilhar"),
        ("📊 Raio-X das vagas", "Copia só números das vagas (sem empresa, recrutador ou contato) para colar no LinkedIn ou num grupo.",
         "painel_da_busca:copiar_raio_x", "estatistica"),
        ("📣 Indicar a um amigo", "Copia uma mensagem pronta com o link para baixar o app.", "painel_da_busca:indicar", "convidar compartilhar"),
        ("⚡ Ritmo da busca", "Urgente, Equilibrado ou Seletivo com um clique (nota mínima, limite do dia e follow-ups), e a volta ao que era. Também no celular desde a 5.0.62.",
         "revisao_gui:abrir_ritmo", "intensidade"),
        ("📓 Diário da busca", "Uma linha do tempo de tudo: currículos enviados, respostas, entrevistas, follow-ups, posts e as suas anotações, "
         "com busca por palavra.", "revisao_gui:abrir_diario", "historico anotacoes"),
        ("🤝 Minha rede e indicações", "Importe as suas conexões do LinkedIn ou cadastre quem você conhece. Vaga de empresa onde você conhece "
         "alguém vira \"Pedir indicação\", com mensagem pronta. A parte de pedir indicação também está no celular, desde a 5.0.63.", "rede_gui:abrir", "linkedin contatos"),
        ("📁 Meus documentos", "Certificados e comprovantes com a impressão digital do arquivo. O app avisa quando o anúncio pede um deles e "
         "nunca anexa sozinho. Também no celular desde a 5.0.68 (a situação de cada arquivo, confirmar a versão nova e tirar da lista).", "revisao_gui:abrir_cofre", "cofre certificado"),
        ("🤖 Robô de respostas", "O que a IA respondeu aos recrutadores, por e-mail e WhatsApp, e o que espera por você. Só manda sozinho se "
         "você ligar Enviar sozinho.", "novas_funcoes_gui:_robo", "recrutador ia responder"),
        ("📝 Preencher ficha de cadastro (PDF)", "Escolha o PDF que o recrutador mandou: o app sugere as respostas com os seus dados e o "
         "currículo, você confere e ele grava a cópia preenchida.", "central_gui:_abrir_ficha", "formulario"),
    ]),
    ("Cuidar do app", "", [
        ("🧰 Todas as ferramentas", "A lista completa de Ferramentas: verificação da semana, reparar o app, prontidão dos robôs, o que a IA "
         "vê e outras.", "central_gui:abrir_todas_as_ferramentas", "laboratorio"),
        ("⚙ Motor em processo separado", "Opcional (vem desligado): a leitura do Gmail e dos sites roda num segundo processo, com prioridade "
         "baixa. Se ele cair, a janela continua. Novo na 5.0.50.", "config:Avisos e aparência", "jogo desempenho travar"),
        ("⚙ Apagar meus dados", "Em Configurações > Backups: gera antes o .zip do Exportar tudo e apaga só os dados do app (banco, "
         "configurações, perfis, currículos copiados, logs e senhas do app). Novo na 5.0.40.", "config:Backups", "privacidade lgpd excluir"),
    ]),
]

_refs = {}


def _robo(root):
    robo_gui.abrir_historico(root, candidaturas_gui.abrir_respostas)

def _imagem_do_resultado(root):
    painel_da_busca.gerar_imagem(root, 7)

MODULOS = {m.__name__.rsplit(".", 1)[-1]: m for m in (barra_de_copia, calculadora_de_redes_gui, cenarios_suporte_gui, central_gui, cola_de_comandos_gui, faixa_salarial_gui, importar_github_gui, ingles_ti_gui,
                                                      painel_da_busca, plano_de_estudos_gui, portfolio_github_gui, portfolio_site_gui, post_gui,
                                                      pratica_sql_gui, rede_gui, revisao_gui, revisor_perfil_gui,
                                                      robo_gui,
                                                      clt_pj_gui,
                                                      pitch_ti_gui,
                                                      laboratorios_ti_gui,
                                                      simulado_tecnico_gui,
                                                      plano_90_dias_gui,
                                                      plano_certificacao_gui,
                                                      decifrador_vaga_gui,
                                                      pretensao_salarial_gui,
                                                      redacao_chamado_gui,
                                                      explique_ti_gui,
                                                      calculadoras_infra_gui,
                                                      analise_phishing_gui,
                                                      diagnostico_guiado_gui,
                                                      alertas_palavras_gui,
                                                      perguntas_recrutador_gui,
                                                      documentacao_ti_gui,
                                                      simulado_certificacao_gui,
                                                      treino_ad_m365_gui,
                                                      fila_chamados_gui,
                                                      terminal_linux_gui,
                                                      historias_star_gui,
                                                      lgpd_saude_gui,
                                                      biblioteca_scripts_gui,
                                                      sys.modules[__name__])}


def _chave(texto):
    """Sem emoji, acento, pontuação e maiúscula: serve para comparar títulos e para a busca."""
    return " ".join(re.findall(r"\w+", remover_acentos(texto).lower()))

def casa(consulta, indice):
    """Cada palavra digitada tem que ser o começo de alguma palavra da função: 'trei' acha 'Treino técnico'. Nada digitado acha tudo."""
    palavras = indice.split()
    return all(any(p.startswith(q) for p in palavras) for q in _chave(consulta).split())

def catalogo(root, paginas, comandos):
    """Os grupos da aba: os de GRUPOS (escritos à mão, com a explicação) e, no fim, o que o app já tinha e não está lá: as outras Ferramentas,
    as páginas do menu e as abas das Configurações. Assim a busca acha tudo, e uma ferramenta nova entra sozinha."""
    grupos = [(nome, ajuda, list(funcoes)) for nome, ajuda, funcoes in GRUPOS]
    ja_tem = {_chave(f[0]) for _, _, funcoes in grupos for f in funcoes}
    outras = [(titulo, "Ferramenta do app (também em Início > Ferramentas).", comando, "")
              for titulo, comando in central_gui.opcoes_das_ferramentas(root, comandos).items() if _chave(titulo) not in ja_tem]
    do_menu = [(" ".join(texto.split()), f"Abre a página {titulo} do menu.", f"pagina:{chave}", "") for chave, texto, titulo in paginas if chave != "novas"]
    abas = [(f"⚙ Configurações: {aba}", f"Abre a aba {aba} das Configurações.", f"config:{aba}", " ".join(secoes))
            for aba, secoes in config_mgr.ABAS_CONFIG.items()]
    abas.append(("⚙ Configurações: Backups", "Abre a aba Backups das Configurações: cópias de segurança, exportar tudo e apagar os seus dados.",
                 "config:Backups", ""))
    return grupos + [("Mais ferramentas", "", outras), ("Páginas do menu", "", do_menu), ("Configurações", "", abas)]

def abrir_alvo(alvo, root, mostrar_pagina, abrir_config):
    if callable(alvo):
        return alvo()
    tipo, _, nome = alvo.partition(":")
    if tipo == "config":
        return abrir_config(nome)
    if tipo == "pagina":
        return mostrar_pagina(nome)
    return getattr(MODULOS[tipo], nome)(root)

def _texto_do_botao(alvo):
    return {"config": "Configurar", "pagina": "Ir para a página"}.get("" if callable(alvo) else alvo.partition(":")[0], "Abrir")


# --- Janela ---
def criar_pagina(pagina, root, mostrar_pagina, abrir_config, paginas):
    """Só a moldura: a lista (uns 250 widgets) é montada na primeira vez que a aba ou a lupa é usada, para a abertura do app não ficar mais lenta."""
    _refs.clear()
    _refs.update(pagina=pagina, root=root, mostrar_pagina=mostrar_pagina, abrir_config=abrir_config, paginas=paginas, consulta="", linhas=[])
    pagina.grid_columnconfigure(0, weight=1)
    pagina.grid_rowconfigure(2, weight=1)
    tema.texto_ajuda(pagina, AJUDA, wraplength=820).grid(row=0, column=0, sticky="ew")
    _refs["resumo"] = tema.texto_ajuda(pagina, "", wraplength=820)
    _refs["resumo"].grid(row=1, column=0, sticky="ew", pady=(2, 0))
    return _refs

PASSO_S, PAUSA_MS = 0.03, 15  # Cada pedaço da montagem dura uns 30 ms e a janela respira 15 ms entre um e outro

def _montar():
    """Monta a lista da aba, uma função por passo (cada passo cria uns 4 componentes): quem chama decide quando parar."""
    root, pagina = _refs["root"], _refs["pagina"]
    rolagem = _refs["rolagem"] = ctk.CTkScrollableFrame(pagina, fg_color="transparent")
    rolagem.grid(row=2, column=0, sticky="nsew")
    rolagem.grid_columnconfigure(0, weight=1)
    botoes = _refs["botoes"] = {}
    comandos = central_gui.comandos_das_ferramentas()
    for numero, (nome, ajuda, funcoes) in enumerate(catalogo(root, _refs["paginas"], comandos)):
        bloco = ctk.CTkFrame(rolagem, fg_color="transparent")
        bloco.grid(row=numero, column=0, sticky="ew")
        bloco.grid_columnconfigure(0, weight=1)
        tema.titulo_secao(bloco, nome).grid(row=0, column=0, sticky="ew", pady=(14, 4))
        card = ctk.CTkFrame(bloco, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        yield
        for linha, (titulo, descricao, alvo, palavras) in enumerate(funcoes):
            item = ctk.CTkFrame(card, fg_color="transparent")
            item.grid(row=linha, column=0, sticky="ew")
            item.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(item, text=titulo, font=tema.fonte(14, True), anchor="w").grid(row=0, column=0, sticky="ew", padx=(14, 8), pady=(8, 0))
            tema.texto_ajuda(item, descricao, wraplength=600).grid(row=1, column=0, sticky="ew", padx=(14, 8), pady=(0, 8))
            botao = ctk.CTkButton(item, text=_texto_do_botao(alvo), width=130,
                                  command=lambda a=alvo: abrir_alvo(a, root, _refs["mostrar_pagina"], _refs["abrir_config"]))
            botao.grid(row=0, column=1, rowspan=2, padx=(8, 14))
            botoes[titulo] = botao
            indice = _chave(" ".join((titulo, descricao, palavras)))
            _refs["linhas"].append({"bloco": bloco, "item": item, "alvo": alvo, "titulo": titulo, "indice": indice})
            if not casa(_refs["consulta"], indice):
                item.grid_remove()  # Quem chegou depois da busca já nasce escondido
            yield
    _refs["pronta"], _refs["montagem"] = True, None
    filtrar(_refs["consulta"])

def preparar():
    """Termina de montar a lista agora (a lupa e o Enter precisam dela inteira). Já pronta, não faz nada."""
    if "pagina" not in _refs or _refs.get("pronta"):
        return
    if _refs.get("montagem") is None:
        _refs["montagem"] = _montar()
    for _ in _refs["montagem"]:
        pass

def preparar_aos_poucos():
    """Monta a lista em pedaços pequenos, entre uma coisa e outra da janela: sem travar, e pronta quando a aba for aberta."""
    if "pagina" in _refs and not _refs.get("pronta") and not _refs.get("agendada"):
        _refs["agendada"] = True
        _passo()

def _passo():
    if _refs.get("pronta"):
        _refs["agendada"] = False
        return
    if _refs.get("montagem") is None:
        _refs["montagem"] = _montar()
    limite = time.perf_counter() + PASSO_S
    try:
        while time.perf_counter() < limite:
            next(_refs["montagem"])
        _refs["root"].after(PAUSA_MS, _passo)
    except StopIteration:
        _refs["agendada"] = False
    except TclError:
        _refs["agendada"] = False  # A janela foi fechada no meio da montagem

def filtrar(texto):
    """Deixa só as funções que combinam com o que foi digitado (vazio = todas) e esconde os grupos que ficaram sem nenhuma."""
    _refs["consulta"] = texto
    if _refs.get("rolagem") is None:
        return  # A montagem aplica a consulta em cada função que cria e, no fim, em tudo
    por_bloco = {}
    for linha in _refs["linhas"]:
        combina = casa(texto, linha["indice"])
        (linha["item"].grid if combina else linha["item"].grid_remove)()
        por_bloco[linha["bloco"]] = por_bloco.get(linha["bloco"], 0) + combina
    for bloco, quantas in por_bloco.items():
        (bloco.grid if quantas else bloco.grid_remove)()
    achadas, total = sum(por_bloco.values()), len(_refs["linhas"])
    if not _refs.get("pronta"):
        resumo = "Montando a lista..."
    elif not _chave(texto):
        resumo = f"{total} funções."
    elif achadas:
        resumo = f"{achadas} de {total} funções {'combina' if achadas == 1 else 'combinam'} com “{texto.strip()}”."
    else:
        resumo = f"Nenhuma função combina com “{texto.strip()}”. Tente só o começo do nome (trei, radar, celular...)."
    _refs["resumo"].configure(text=resumo)

def abrir_primeira():
    """Enter na lupa: abre a primeira função que combina com o que foi digitado. Quem combina pelo nome vem antes de quem só cita a palavra na
    descrição: 'radar' abre o Radar, e não o plano de estudos que fala dele."""
    consulta = _refs.get("consulta", "")
    if not _chave(consulta):
        return
    preparar()
    achadas = [linha for linha in _refs.get("linhas", []) if casa(consulta, linha["indice"])]
    pelo_nome = [linha for linha in achadas if casa(consulta, _chave(linha["titulo"]))]
    if achadas:
        return abrir_alvo((pelo_nome or achadas)[0]["alvo"], _refs["root"], _refs["mostrar_pagina"], _refs["abrir_config"])


# --- O "• novo" do menu ---
def tem_novidade(versao):
    """True até você abrir a aba nesta versão. Um erro no banco nunca atrapalha a abertura do app."""
    try:
        return cand_db.meta_obter(CHAVE_DA_VISTA) != versao
    except Exception:
        return False

def marcar_como_vista(versao):
    try:
        cand_db.meta_salvar(CHAVE_DA_VISTA, versao)
    except Exception:
        pass

def selo(chave, versao):
    return SELO if chave == "novas" and tem_novidade(versao) else ""
