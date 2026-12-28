"""Decifrador de vaga de TI: nível e anos de experiência, dicionário de siglas e tecnologias, obrigatório x desejável, contrato e salário, sinais de
alerta (cada um com a frase, o motivo e o que perguntar), perguntas para o recrutador, comparação com o currículo, texto que nunca é guardado, a
janela escondida e a função no celular. Tudo local: anúncios inventados, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_decifrador as celular_decifrador
import modules.celular_telas as celular
import modules.decifrador_vaga as d
import modules.decifrador_vaga_gui as d_gui
import modules.radar_ti as radar_ti

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")

# --- Anúncios inventados (nenhum dado de gente ou de empresa de verdade) ---
AD_N1 = """Analista de Suporte Técnico N1 - Júnior
Empresa: Alfa Tecnologia Ltda (www.alfatecnologia.example)
Local: Brasília - DF (presencial)

Atividades:
- Atender chamados de usuários pelo GLPI, por telefone e acesso remoto.
- Instalar e configurar Windows 10, Pacote Office e impressoras.

Requisitos:
- Ensino médio completo.
- Experiência de 6 meses com suporte técnico.
- Conhecimento básico de redes (TCP/IP, DNS, DHCP) e Active Directory.

Desejável:
- Noções de ITIL e SLA.
- Inglês básico para leitura.

Benefícios: vale-refeição, vale-transporte, plano de saúde.
Salário: R$ 2.400,00. Contrato CLT, 44h semanais, segunda a sexta, das 8h às 17h.
"""
AD_FAZ_TUDO = """Técnico de TI - Vaga imediata
Procuramos profissional para cuidar de toda a TI da empresa: suporte aos usuários, redes e Wi-Fi, servidores Windows e Linux, desenvolvimento de sistemas em PHP, câmeras de segurança (CFTV), telefonia VoIP e manutenção de impressoras. Salário a combinar.
"""
AD_PJ_DISFARCADO = """Analista de Infraestrutura Pleno (PJ)
Contratação PJ com dedicação exclusiva e horário fixo das 9h às 18h, de segunda a sexta, no escritório do cliente. Remuneração de R$ 6.000 por mês. Necessário 4 anos de experiência com Windows Server, Active Directory e VMware.
"""
AD_GOLPE = """VAGA DE TI - HOME OFFICE - GANHOS DE ATÉ R$ 5.000!
Seja um analista de suporte remoto da nossa empresa. Para garantir a vaga você deve pagar uma taxa de inscrição de R$ 89,90 e comprar o kit de treinamento. Sem experiência. Entre em contato pelo Telegram e informe o seu código de seleção.
"""
AD_DEV = """Desenvolvedor Python Pleno
Sobre a vaga: atuar no desenvolvimento de APIs REST para o nosso produto.

Requisitos obrigatórios:
- 3 anos de experiência com Python e Django
- Conhecimento em PostgreSQL e Git
- Experiência com testes automatizados

Diferenciais:
- Docker e Kubernetes
- Experiência com AWS (será um plus)
- Inglês avançado

Oferecemos: salário de R$ 8.000 a R$ 10.000, VR, VA, plano de saúde, regime CLT, trabalho híbrido (2 dias no escritório em São Paulo - SP), 40 horas semanais.
"""
AD_JUNIOR_EXPERIENTE = """Analista de Suporte Júnior
Requisitos:
- 4 anos de experiência com suporte e redes
- Linux e Windows Server
Benefícios: VR, VT
Salário: R$ 2.500
"""
AD_SEM_MARCA = """Analista de Suporte
Buscamos pessoa com conhecimento em Windows e redes.
Experiência com atendimento ao usuário.
Curso técnico ou superior em TI.
Salário R$ 3.000.
"""
AD_LINKEDIN = """Analista de Suporte Técnico Pleno
Sobre a oportunidade 🚀
Somos uma empresa com 12 anos de mercado, referência em soluções de TI para o setor público. Buscamos pessoas que queiram crescer com a gente!

Responsabilidades e atribuições:
• Prestar suporte técnico N2 a usuários (presencial e remoto);
• Administrar o Active Directory, GPOs, DNS e DHCP;
• Gerenciar servidores Windows Server 2019/2022 e virtualização com VMware;
• Monitorar o ambiente com Zabbix e Grafana;
• Elaborar documentação técnica e participar de projetos de infraestrutura.

Requisitos e qualificações:
✔ Ensino superior completo ou cursando em TI, Redes ou áreas afins;
✔ Experiência mínima de 3 anos em suporte N2 ou infraestrutura;
✔ Conhecimento sólido em Windows Server, AD e Microsoft 365;
✔ Conhecimento em redes (TCP/IP, VLAN, VPN, Firewall);
✔ Inglês técnico para leitura.

Diferenciais:
• Certificações Microsoft (AZ-104, MS-102) ou ITIL;
• Experiência com Fortinet/FortiGate;
• Scripts em PowerShell.

Informações adicionais:
Regime de contratação: CLT
Jornada: segunda a sexta, das 8h às 17h48 (44h semanais)
Local: Brasília - DF (Asa Sul), 100% presencial
Salário: R$ 5.500,00 a R$ 6.800,00
Benefícios: VR R$ 38/dia, VT, plano de saúde e odontológico, seguro de vida, Gympass.
Candidate-se pelo site da empresa.
"""
AD_ESTAGIO = """ESTÁGIO EM TI - SUPORTE
Requisitos: Cursando Ciências da Computação, Sistemas de Informação ou áreas afins (a partir do 3º semestre). Conhecimentos básicos de Windows e Pacote Office. Desejável noções de redes.
Bolsa auxílio: R$ 1.300,00 + VT. 6 horas diárias. Local: Goiânia - GO. Presencial.
"""
AD_VENDAS = """Consultor de Soluções em TI (Vendas)
Venha trabalhar com tecnologia! Você fará prospecção de clientes, visitas técnicas, venda de planos de internet e de licenças de software, além de dar suporte aos clientes. Remuneração: salário fixo + comissão ilimitada. Metas de vendas mensais. Disponibilidade para viajar. Cliente confidencial.
"""
APOIO = "\nEste é um texto de apoio sem nada técnico para completar o mínimo."  # Frases curtas de teste precisam de 40 letras
CURRICULO = "Trabalhei dois anos no suporte. Sei Python, Git e Docker de projetos pessoais e SQL do dia a dia."


def ids(r):
    return [a.id for a in r.alertas]


def nomes(r):
    return [t.nome for t in r.termos]


def com_apoio(texto):
    return d.decifrar(texto + APOIO)


def foto_do_banco():
    """Todas as linhas de todas as tabelas do banco (de teste) do app: para provar que o decifrador não gravou nada."""
    with cand_db._conexao() as con:
        tabelas = [linha[0] for linha in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: [tuple(linha) for linha in con.execute(f"SELECT * FROM {t}")] for t in tabelas}


class TestNivelEAnos(unittest.TestCase):
    def test_suporte_n1_junior_com_seis_meses(self):
        r = d.decifrar(AD_N1)
        self.assertEqual((r.nivel.chave, r.nivel.nome, r.nivel.inferido), ("n1", "Suporte N1", False))
        self.assertEqual(r.nivel.outros, ["Júnior"])  # O anúncio cita os dois: o primeiro é o principal
        self.assertIn("N1", r.nivel.frase)
        self.assertEqual((r.anos.valor, r.anos.so_desejavel), (0.5, False))
        self.assertIn("6 meses", r.anos.frase)
        self.assertEqual(r.aviso_anos, "")

    def test_cada_nivel_e_reconhecido(self):
        casos = (("Desenvolvedor Júnior para a nossa equipe.", "junior"), ("Vaga para Analista Pleno de redes.", "pleno"), ("Analista de redes Sênior.", "senior"),
                 ("Analista Sr. de redes.", "senior"), ("Estágio em suporte de TI.", "estagio"), ("Jovem aprendiz de TI para o suporte.", "estagio"),
                 ("Suporte N2 para o atendimento.", "n2"), ("Técnico N3 de infraestrutura.", "n3"), ("Suporte técnico nível 1.", "n1"),
                 ("Vaga de Coordenador de TI.", "lideranca"), ("Líder técnico de suporte.", "lideranca"), ("Gerente de infraestrutura.", "lideranca"))
        for texto, chave in casos:
            self.assertEqual(com_apoio(texto).nivel.chave, chave, texto)

    def test_o_primeiro_nivel_do_texto_e_o_principal_e_os_outros_ficam_registrados(self):
        r = com_apoio("Técnico de suporte N2 / Pleno.")
        self.assertEqual((r.nivel.chave, r.nivel.outros), ("n2", ["Pleno"]))
        r = com_apoio("Programador junior ou pleno.")
        self.assertEqual((r.nivel.chave, r.nivel.outros), ("junior", ["Pleno"]))

    def test_negacao_e_chefe_nao_viram_nivel(self):
        self.assertEqual(com_apoio("Não buscamos sênior, e sim júnior.").nivel.chave, "junior")  # O 'não' vale só até a vírgula
        self.assertEqual(com_apoio("Você vai reportar ao gerente de TI. Analista de suporte.").nivel.chave, "")  # Quem manda não é o cargo
        self.assertEqual(com_apoio("O Sr. Carlos responde pelas inscrições da vaga.").nivel.chave, "")  # 'Sr.' de senhor
        self.assertEqual(com_apoio("Suporte L1 e L2 com switches L3.").nivel.chave, "")  # L1 a L3 são camadas de rede e de cache, não nível de suporte

    def test_sem_palavra_de_nivel_o_palpite_vem_dos_anos_e_diz_que_e_palpite(self):
        for texto, chave in (("Experiência de 2 anos com suporte.", "junior"), ("Experiência mínima de 3 anos com suporte.", "pleno"), ("Experiência de 8 anos com redes.", "senior")):
            r = com_apoio(texto)
            self.assertEqual((r.nivel.chave, r.nivel.inferido), (chave, True), texto)
            self.assertIn("só pela experiência pedida", d.secoes(r)[0][2][0])
        r = com_apoio("Atender os usuários e cuidar das impressoras.")
        self.assertEqual((r.nivel.chave, r.nivel.nome, r.nivel.inferido, r.anos), ("", "Não deu para saber", False, None))
        self.assertIn("não diz quantos anos", " ".join(d.secoes(r)[0][2]))

    def test_formas_de_pedir_anos(self):
        casos = (("Experiência mínima de 3 anos com suporte.", 3), ("Experiência de 2 a 3 anos em redes.", 2), ("6 meses de experiência com help desk.", 0.5),
                 ("Dois anos de experiência com Linux.", 2), ("Pede 5+ anos de experiência com Java.", 5), ("Atuação de 1 ano em suporte técnico e 2 anos com redes.", 2),
                 ("Experiência de 1 ano.", 1), ("Conhecimento de 3 anos em Python.", 3), ("Experiência de 18 meses com redes.", 1.5))
        for texto, anos in casos:
            self.assertEqual(com_apoio(texto).anos.valor, anos, texto)

    def test_idade_da_empresa_e_da_pessoa_nao_sao_experiencia(self):
        for texto in ("Há 20 anos no mercado, com experiência em TI.", "Empresa com 20 anos de experiência no mercado de TI.", "Maior de 18 anos e experiência com atendimento.",
                      "Sem experiência necessária.", "Somos uma empresa com 15 anos de história e experiência em tecnologia."):
            self.assertIsNone(com_apoio(texto).anos, texto)
        self.assertEqual(com_apoio("Experiência de 3 anos no mercado de TI.").anos.valor, 3)  # Sem falar da empresa, é o que a vaga pede

    def test_anos_so_como_desejavel_nao_contam_como_exigidos(self):
        r = d.decifrar("Desejável:\n- 5 anos de experiência com cloud\nBenefícios: VR e VT para todos.")
        self.assertEqual((r.anos.valor, r.anos.so_desejavel, r.nivel.chave), (5, True, ""))  # Nem vira palpite de nível
        self.assertIn("só como desejável", " ".join(d.secoes(r)[0][2]))
        r = d.decifrar("Requisitos:\n- 3 anos de experiência com redes\nDesejável:\n- 5 anos de experiência com cloud\n")
        self.assertEqual((r.anos.valor, r.anos.so_desejavel), (3, False))

    def test_anos_altos_para_o_nivel_avisam_e_geram_alerta(self):
        r = d.decifrar(AD_JUNIOR_EXPERIENTE)
        self.assertEqual((r.nivel.chave, r.anos.valor), ("junior", 4))
        self.assertIn("experiencia_alta", ids(r))
        self.assertIn("Júnior", r.aviso_anos)
        self.assertIn("3 anos", r.aviso_anos)
        self.assertIn("⚠", " ".join(d.secoes(r)[0][2]))
        self.assertIn("experiencia_alta", ids(com_apoio("Analista de suporte N1.\nExigimos 5 anos de experiência com help desk.")))
        self.assertIn("experiencia_alta", ids(com_apoio("Estágio em TI.\nExigimos 1 ano de experiência com redes.")))

    def test_o_limite_vale_para_o_menor_nivel_citado(self):
        self.assertIn("experiencia_alta", ids(com_apoio("Técnico N2 ou Júnior.\nExigimos 3 anos de experiência.")))  # N2 aguenta 5, mas Júnior só 3

    def test_anos_normais_ou_desejaveis_nao_geram_alerta(self):
        self.assertNotIn("experiencia_alta", ids(com_apoio("Analista Pleno.\nExigimos 4 anos de experiência com redes.")))
        self.assertNotIn("experiencia_alta", ids(com_apoio("Analista Júnior.\nDesejável:\n- 5 anos de experiência com cloud\n")))
        self.assertEqual(com_apoio("Analista Pleno.\nExigimos 4 anos de experiência com redes.").aviso_anos, "")


class TestDicionario(unittest.TestCase):
    def test_tem_mais_de_cento_e_quarenta_termos_sem_repeticao(self):
        self.assertGreaterEqual(len(d.TERMOS), 140)
        self.assertEqual(len({t.nome for t in d.TERMOS}), len(d.TERMOS))
        self.assertEqual(len({padrao for _n, padrao, _o, _c in d._DICIONARIO}), len(d._DICIONARIO))

    def test_nenhum_termo_fica_sem_explicacao_e_a_dica_nunca_manda_dizer_que_sabe(self):
        diga_que_sabe = re.compile(r"\b(?:diga|afirme|escreva|coloque|ponha|inclua|declare|finja|invente|minta)\b[^.]{0,40}\b(?:sabe|sei|domina|conhece|experiência|fluente)\b", re.I)
        for t in d.TERMOS:
            self.assertTrue(20 <= len(t.o_que_e) <= 260 and t.o_que_e.endswith("."), f"{t.nome}: o que é")
            self.assertTrue(20 <= len(t.como_mostrar) <= 300 and t.como_mostrar.endswith(".") and t.como_mostrar[0].isupper(), f"{t.nome}: como mostrar")
            self.assertIsNone(diga_que_sabe.search(t.como_mostrar), f"{t.nome}: a dica não pode mandar afirmar que sabe")

    def test_todo_termo_e_achado_pelo_proprio_nome(self):
        for nome, _padrao, _o, _c in d._DICIONARIO:
            dentro = [x.strip() for x in re.sub(r"^[^(]*\(|\)$", "", nome).split(",")] if "(" in nome else []
            candidatos = [nome, nome.split(" (")[0], *dentro]
            self.assertTrue(any(d._PADROES[nome].search(d._base(c)) for c in candidatos), f"o padrão de {nome} não acha o nome dele")

    def test_cobre_tudo_que_o_radar_de_tecnologias_reconhece(self):
        sondas = {"Python": "Python", "Java": "Java", "JavaScript": "JavaScript", "TypeScript": "TypeScript", "React": "React", "Angular": "Angular", "Vue": "Vue.js",
                  "Node.js": "Node.js", "PHP": "PHP", "Laravel": "Laravel", "C#": "C#", ".NET": ".NET", "Flutter": "Flutter", "Kotlin": "Kotlin", "Swift": "Swift",
                  "Go": "Golang", "SQL": "SQL", "MySQL": "MySQL", "PostgreSQL": "PostgreSQL", "SQL Server": "SQL Server", "Oracle": "Oracle", "MongoDB": "MongoDB",
                  "Docker": "Docker", "Kubernetes": "Kubernetes", "AWS": "AWS", "Azure": "Azure", "Google Cloud": "Google Cloud", "Linux": "Linux",
                  "Windows Server": "Windows Server", "Active Directory": "Active Directory", "Git": "GitHub", "Redes": "redes de computadores", "Firewall e VPN": "firewall",
                  "Zabbix": "Zabbix", "ITIL": "ITIL", "Help desk": "help desk", "Suporte técnico": "suporte técnico", "Microsoft 365": "Microsoft 365", "Power BI": "Power BI",
                  "Excel": "Excel", "Scrum": "Scrum", "Jira": "Jira", "Testes (QA)": "testes automatizados", "Figma": "Figma", "DevOps": "DevOps",
                  "Segurança da informação": "segurança da informação", "LGPD": "LGPD", "Virtualização": "virtualização", "Backup": "backup", "Inglês": "inglês",
                  "Hardware": "hardware", "ERP": "ERP"}
        self.assertEqual(set(sondas), set(radar_ti.TECNOLOGIAS), "o radar ganhou ou perdeu uma tecnologia: ajuste a lista de sondas")
        for tecnologia, frase in sondas.items():
            self.assertIn(tecnologia, radar_ti.tecnologias_no_texto(frase), f"a sonda de {tecnologia} nem é achada pelo radar")
            self.assertTrue(com_apoio(f"Exigimos {frase} no dia a dia da vaga.").termos, f"{tecnologia}: o decifrador não explica '{frase}'")


class TestTermos(unittest.TestCase):
    def test_so_o_que_aparece_na_ordem_em_que_aparece_e_sem_repetir(self):
        r = com_apoio("Docker no começo, depois Python, outra vez Docker e python de novo. Por último SQL e sql.")
        self.assertEqual(nomes(r), ["Docker", "Python", "SQL"])
        self.assertEqual(nomes(com_apoio("Nada técnico aqui, só atendimento ao público e vendas.")), [])

    def test_termo_traz_o_que_e_e_como_mostrar_na_tela(self):
        r = com_apoio("Conhecimento em Zabbix e SLA.")
        termos = d.secoes(r)[1][2]
        self.assertEqual(len(termos), 2)
        self.assertTrue(termos[0].startswith("Zabbix\nO que é: ") and "\nComo mostrar que conhece: " in termos[0])
        self.assertIn("SLA", termos[1])

    def test_nomes_parecidos_nao_se_misturam(self):
        casos = (("JavaScript e Node.js", ["JavaScript", "Node.js"]), ("Node.js", ["Node.js"]), ("Java", ["Java"]), ("JavaScript", ["JavaScript"]),
                 ("SQL Server", ["SQL Server"]), ("PL/SQL", ["Oracle (PL/SQL)"]), ("T-SQL", ["SQL Server"]), ("MySQL", ["MySQL"]), ("SQL e MySQL", ["SQL", "MySQL"]),
                 ("Power BI", ["Power BI"]), ("BI", ["BI (inteligência de negócios)"]), ("Windows Server", ["Windows Server"]), ("Windows 11", ["Windows"]),
                 ("Office 365", ["Microsoft 365 (Office 365)"]), ("C#", ["C#"]), ("ASP.NET", [".NET"]), ("Active Directory e AD", ["Active Directory (AD)"]))
        for texto, esperado in casos:
            self.assertEqual(nomes(com_apoio(f"Vaga que pede {texto}.")), esperado, texto)
        self.assertNotIn("Active Directory (AD)", nomes(com_apoio("Vaga que pede Azure AD.")))  # AD aqui é do Azure, não o servidor de domínio

    def test_palavra_comum_do_portugues_nao_vira_sigla(self):
        texto = ("Somos uma empresa em crescimento nas áreas de vendas e atendimento. A equipe ia crescer em 2026. Trabalho em home office duas vezes por semana, "
                 "no escritório da Avenida Paulista, perto da estação. Ótimo ambiente, vá para o próximo nível. Visite www.exemplo.net.")
        self.assertEqual(nomes(d.decifrar(texto)), [])

    def test_acento_e_maiuscula_nao_atrapalham(self):
        r = com_apoio("ADMINISTRAÇÃO DE BANCO DE DADOS, SEGURANÇA DA INFORMAÇÃO e Microsserviços em INGLÊS.")
        self.assertEqual(nomes(r), ["Banco de dados", "Segurança da informação", "Microsserviços", "Inglês"])

    def test_texto_com_muitos_termos_mostra_os_primeiros_e_diz_quantos_ficaram_de_fora(self):
        lista = ("python java javascript typescript php laravel react angular vue flutter kotlin swift golang wordpress django sql mysql postgresql mongodb redis docker kubernetes "
                 "aws azure terraform ansible nginx linux windows excel zabbix grafana prometheus jira git scrum kanban figma tableau sap crm pandas spark cisco vlan dns dhcp vpn firewall")
        r = com_apoio(lista)
        self.assertGreater(len(r.termos), d.MAX_TERMOS)
        blocos = d.secoes(r)[1][2]
        self.assertEqual(len(blocos), d.MAX_TERMOS + 1)
        self.assertIn(f"e mais {len(r.termos) - d.MAX_TERMOS} termos", blocos[-1])

    def test_so_ler_ate_o_limite_de_letras(self):
        enchimento = ("Atendemos clientes de todo o Brasil. " * 300)[:d.MAX_TEXTO - 20]
        longo = enchimento + "\nPython e SQL"  # Começa antes do limite e termina nele
        depois = enchimento + "x" * 100 + "\nKubernetes e Docker."  # Fica depois do limite
        r_dentro, r_fora = d.decifrar(longo), d.decifrar(depois)
        self.assertEqual(nomes(r_dentro), ["Python", "SQL"])
        self.assertEqual(nomes(r_fora), [])
        self.assertEqual((r_fora.lidas, r_fora.total > d.MAX_TEXTO), (d.MAX_TEXTO, True))
        self.assertIn(f"li {d.MAX_TEXTO} de {r_fora.total}", d.texto_do_resultado(r_fora))


class TestRequisitos(unittest.TestCase):
    def test_o_anuncio_marca_o_que_e_obrigatorio_e_o_que_e_desejavel(self):
        q = d.decifrar(AD_N1).requisitos
        self.assertEqual(q.obrigatorio, ["Ensino médio completo.", "Experiência de 6 meses com suporte técnico.", "Conhecimento básico de redes (TCP/IP, DNS, DHCP) e Active Directory."])
        self.assertEqual(q.desejavel, ["Noções de ITIL e SLA.", "Inglês básico para leitura."])
        self.assertEqual(q.sem_marcacao, [])  # As atividades e os benefícios não são requisito
        q = d.decifrar(AD_DEV).requisitos
        self.assertEqual(q.obrigatorio, ["3 anos de experiência com Python e Django", "Conhecimento em PostgreSQL e Git", "Experiência com testes automatizados"])
        self.assertEqual(q.desejavel, ["Docker e Kubernetes", "Experiência com AWS (será um plus)", "Inglês avançado"])

    def test_marca_no_meio_da_frase_vale_mais_que_o_titulo_da_lista(self):
        q = d.decifrar("Requisitos:\n- Python\n- SQL\n- Docker (desejável)\n- Inglês será um plus\nBenefícios:\n- VR e VA\n").requisitos
        self.assertEqual((q.obrigatorio, q.desejavel), (["Python", "SQL"], ["Docker (desejável)", "Inglês será um plus"]))
        q = d.decifrar("Pré-requisitos obrigatórios\n- Python\nDesejável conhecimento em Docker.\nBenefícios: VR e VA.\n").requisitos
        self.assertEqual((q.obrigatorio, q.desejavel), (["Python"], ["Desejável conhecimento em Docker."]))

    def test_item_curto_como_sql_ou_git_nao_se_perde(self):
        q = d.decifrar("Requisitos:\n- SQL\n- Git\n- C#\nDiferenciais:\n- Go\n- AWS\nBenefícios: VR\n").requisitos
        self.assertEqual((q.obrigatorio, q.desejavel), (["SQL", "Git", "C#"], ["Go", "AWS"]))

    def test_perfil_sem_marca_vai_para_sem_marcacao_e_a_tela_avisa(self):
        q = d.decifrar("Atividades:\n- Atender chamados\nPerfil:\n- Boa comunicação\n- Ensino médio completo\nBenefícios: VR e VA para todos.\n").requisitos
        self.assertEqual((q.obrigatorio, q.desejavel, q.sem_marcacao), ([], [], ["Boa comunicação", "Ensino médio completo"]))
        r = d.decifrar(AD_SEM_MARCA)
        self.assertEqual(r.requisitos.sem_marcacao, ["Buscamos pessoa com conhecimento em Windows e redes.", "Experiência com atendimento ao usuário.", "Curso técnico ou superior em TI."])
        texto = " ".join(d.secoes(r)[2][2])
        self.assertIn("tudo está em “Sem marcação”", texto)
        self.assertIn("Sem marcação (o anúncio não diz se é obrigatório ou desejável)", texto)

    def test_palavras_de_exigencia_marcam_como_obrigatorio(self):
        q = d.decifrar(AD_PJ_DISFARCADO).requisitos
        self.assertEqual(q.obrigatorio, ["Necessário 4 anos de experiência com Windows Server, Active Directory e VMware."])
        q = d.decifrar("Exigimos conhecimento em redes.\nNão é obrigatório ter curso superior.\nBuscamos pessoa organizada e atenta.\nBenefícios: VR.").requisitos
        self.assertEqual((q.obrigatorio, q.desejavel), (["Exigimos conhecimento em redes."], ["Não é obrigatório ter curso superior."]))

    def test_sem_lista_de_requisitos_a_tela_diz_que_nao_achou(self):
        r = d.decifrar(AD_FAZ_TUDO)
        self.assertEqual(r.requisitos, d.Requisitos([], [], []))
        self.assertEqual(d.secoes(r)[2][2], ["Não achei uma lista de requisitos no texto."])

    def test_repetido_sai_uma_vez_so_e_lista_grande_mostra_doze_e_o_resto(self):
        itens = "\n".join(f"- Conhecimento em ferramenta número {i}" for i in range(1, 16))
        r = d.decifrar(f"Requisitos:\n{itens}\n- Conhecimento em ferramenta número 3\nBenefícios: VR e VA para todos.\n")
        self.assertEqual(len(r.requisitos.obrigatorio), 15)  # O 3 repetido não entra duas vezes
        bloco = d.secoes(r)[2][2][0]
        self.assertEqual(len([linha for linha in bloco.splitlines() if linha.startswith("• ")]), d.MAX_ITENS + 1)
        self.assertIn("• … e mais 3", bloco)

    def test_texto_de_contato_e_de_empresa_nao_vira_requisito(self):
        q = d.decifrar("Requisitos:\n- Python\nEnvie o currículo para rh@empresa.example com o assunto da vaga.\nBenefícios: VR\n").requisitos
        self.assertEqual(q.obrigatorio, ["Python"])


class TestCondicoes(unittest.TestCase):
    def test_anuncio_completo_mostra_cada_campo(self):
        r = d.decifrar(AD_N1)
        self.assertEqual(dict(r.condicoes), {"Contrato": "CLT", "Salário": "R$ 2.400,00", "Benefícios": "Vale-transporte, Vale-refeição, Plano de saúde",
                                             "Jornada ou horário": "44h semanais", "Local e modalidade": "Presencial, Brasília - DF", "Outras exigências": "6 meses de experiência"})
        self.assertEqual(r.ausentes, [])
        r = d.decifrar(AD_DEV)
        self.assertEqual((dict(r.condicoes)["Local e modalidade"], dict(r.condicoes)["Salário"]), ("Híbrido, São Paulo - SP", "R$ 8.000 a R$ 10.000"))

    def test_o_que_falta_aparece_como_nao_informado_e_vira_pergunta(self):
        r = d.decifrar(AD_FAZ_TUDO)
        condicoes = dict(r.condicoes)
        self.assertEqual([condicoes[k] for k in ("Contrato", "Benefícios", "Jornada ou horário", "Local e modalidade")], [d.NAO_INFORMADO] * 4)
        self.assertEqual(d.NAO_INFORMADO, "Não informado")
        self.assertEqual(r.ausentes, ["contrato", "beneficios", "jornada", "local"])  # O salário 'a combinar' foi dito: a pergunta vem do alerta
        texto = "\n".join(r.perguntas)
        for parte in ("tipo de contrato", "horário e a escala", "presencial, híbrido ou remoto", "benefícios"):
            self.assertIn(parte, texto)

    def test_clt_ou_pj_nao_vira_so_pj(self):
        self.assertEqual(dict(com_apoio("Vaga CLT ou PJ, salário R$ 4.000.").condicoes)["Contrato"], "CLT ou PJ (o anúncio cita os dois)")
        self.assertEqual(dict(com_apoio("Contratação PJ para atuar com redes.").condicoes)["Contrato"], "PJ")

    def test_acesso_remoto_nao_e_trabalho_remoto(self):
        r = com_apoio("Suporte presencial. Atendimento por acesso remoto aos computadores dos usuários.")
        self.assertEqual(dict(r.condicoes)["Local e modalidade"], "Presencial")
        for texto, esperado in (("Contratação PJ. Home office. Acesso remoto aos servidores.", "Remoto"), ("Trabalho 100% remoto.", "Remoto"), ("Modelo híbrido (3 dias remoto).", "Híbrido"),
                                ("Vaga presencial ou remoto, a combinar.", "Presencial ou remoto (o anúncio cita os dois)"), ("Cuide do suporte remoto e do controle remoto.", d.NAO_INFORMADO)):
            self.assertEqual(dict(com_apoio(texto).condicoes)["Local e modalidade"], esperado, texto)

    def test_local_vem_de_local_dois_pontos_de_linha_so_com_cidade_ou_de_presencial_em(self):
        for texto, esperado in (("Local: Taguatinga - DF\nAnalista de suporte, vaga imediata.", "Taguatinga - DF"), ("Brasília - DF\nAnalista de suporte com vaga imediata.", "Brasília - DF"),
                                ("Presencial em Goiânia - GO. Vale-transporte e vale-refeição.", "Presencial, Goiânia - GO"), ("Cidade: Remoto\nAnalista de suporte com vaga imediata.", "Remoto"),
                                ("Analista de Suporte - SP\nAtender usuários e resolver chamados.", d.NAO_INFORMADO)):
            self.assertEqual(dict(d.decifrar(texto + APOIO).condicoes)["Local e modalidade"], esperado, texto)

    def test_valores_nao_trazem_ponto_final_solto(self):
        self.assertEqual(dict(com_apoio("Vaga CLT, salário R$ 4.000.").condicoes)["Salário"], "R$ 4.000")


class TestAnunciosNoFormatoDeRedeSocial(unittest.TestCase):
    """Anúncios longos e bagunçados, com emoji, marcadores e várias seções, como os que se copiam do LinkedIn."""

    def test_anuncio_longo_com_emoji_e_varias_secoes(self):
        r = d.decifrar(AD_LINKEDIN)
        self.assertEqual((r.nivel.chave, r.nivel.outros, r.anos.valor), ("pleno", ["Suporte N2"], 3))  # Os 12 anos de mercado da empresa não contam
        self.assertEqual((len(r.requisitos.obrigatorio), len(r.requisitos.desejavel), r.requisitos.sem_marcacao), (5, 3, []))
        self.assertEqual(r.requisitos.obrigatorio[1], "Experiência mínima de 3 anos em suporte N2 ou infraestrutura;")  # Sem o ✔ do começo
        condicoes = dict(r.condicoes)
        self.assertEqual(condicoes["Local e modalidade"], "Presencial, Brasília - DF (Asa Sul)")  # O '(presencial e remoto)' das tarefas é do suporte, não da vaga
        self.assertEqual((condicoes["Contrato"], condicoes["Salário"], condicoes["Jornada ou horário"]), ("CLT", "R$ 5.500,00 a R$ 6.800,00", "das 8h às 17h48"))
        self.assertEqual(ids(r), [])
        self.assertEqual(r.ausentes, [])

    def test_estagio_em_um_paragrafo_so_nao_mistura_bolsa_e_local_com_requisito(self):
        r = d.decifrar(AD_ESTAGIO)
        self.assertEqual(r.nivel.chave, "estagio")
        self.assertEqual(r.requisitos.obrigatorio, ["Cursando Ciências da Computação, Sistemas de Informação ou áreas afins (a partir do 3º semestre).",
                                                    "Conhecimentos básicos de Windows e Pacote Office."])
        self.assertEqual(r.requisitos.desejavel, ["Desejável noções de redes."])
        self.assertEqual(dict(r.condicoes), {"Contrato": "Estágio", "Salário": "R$ 1.300,00", "Benefícios": "Vale-transporte", "Jornada ou horário": "6 horas diárias",
                                             "Local e modalidade": "Presencial, Goiânia - GO"})

    def test_vaga_de_vendas_com_nome_de_ti(self):
        r = d.decifrar(AD_VENDAS)
        self.assertEqual(ids(r)[:2], ["comissao", "plantao"])
        self.assertEqual(set(ids(r)), {"comissao", "plantao", "empresa", "sem_beneficio"})
        self.assertEqual(dict(r.condicoes)["Benefícios"], d.NAO_INFORMADO)  # Comissão é pagamento, não benefício
        self.assertIn("metas ou de venda de produtos", r.alertas[0].motivo)
        self.assertIn("só por comissão", d.decifrar("Remuneração 100% comissionada, sem fixo, para vender planos." + APOIO).alertas[0].motivo)


class TestAlertas(unittest.TestCase):
    def existe(self, id_, texto):
        return id_ in ids(com_apoio(texto))

    def test_pagamento_do_candidato_e_o_alerta_mais_grave(self):
        for texto in ("Para participar, pague uma taxa de inscrição de R$ 50.", "A vaga exige um investimento mínimo de R$ 300 para começar.",
                      "Você deve comprar o kit de uniforme antes de começar, pagamento de curso obrigatório."):
            self.assertTrue(self.existe("pagamento", texto), texto)
        r = d.decifrar(AD_GOLPE)
        self.assertEqual(ids(r), ["pagamento", "telegram", "sem_beneficio"])  # Do mais grave para o menos
        pagamento = r.alertas[0]
        self.assertEqual(pagamento.gravidade, d.GRAVE)
        self.assertIn("taxa de inscrição", pagamento.frase)
        self.assertIn("golpe provável", pagamento.motivo)
        self.assertIn("ninguém sério cobra para contratar", pagamento.motivo)
        self.assertIn("CNPJ", pagamento.pergunta)

    def test_sem_taxa_ou_gratuito_nao_e_pedido_de_pagamento(self):
        for texto in ("Não cobramos nenhuma taxa de inscrição.", "O processo seletivo é gratuito.", "Sem taxa e sem custo para o candidato.",
                      "Nunca cobramos nada de quem se candidata. A seleção é isenta de qualquer pagamento."):
            self.assertFalse(self.existe("pagamento", texto), texto)

    def test_pedido_de_senha_ou_codigo_e_promessa_de_ganho_facil(self):
        for texto in ("Envie a senha do seu e-mail para validar o cadastro.", "Informe o código que chegou por SMS."):
            self.assertTrue(self.existe("dados", texto), texto)
        self.assertTrue(self.existe("ganho", "Ganhe R$ 500 por dia curtindo vídeos, sem sair de casa."))
        self.assertFalse(self.existe("dados", "Envie o currículo em PDF e o portfólio."))

    def test_selecao_pelo_telegram_e_so_atencao(self):
        r = com_apoio("A entrevista é feita pelo Telegram, com uma recrutadora que vai procurar você.")
        self.assertIn("telegram", ids(r))
        self.assertEqual(next(a for a in r.alertas if a.id == "telegram").gravidade, d.ATENCAO)

    def test_vaga_faz_tudo(self):
        r = d.decifrar(AD_FAZ_TUDO)
        faz_tudo = next(a for a in r.alertas if a.id == "faz_tudo")
        self.assertIn("7 áreas", faz_tudo.motivo)
        self.assertIn("redes", faz_tudo.motivo)
        self.assertIn("telefonia", faz_tudo.frase)  # A frase citada é a que junta as áreas
        self.assertFalse(self.existe("faz_tudo", "Suporte aos usuários, redes e servidores Windows. Cuidar das impressoras e do backup."))  # 3 ou 4 áreas é normal em TI pequena

    def test_salario_a_combinar_sem_faixa(self):
        for texto in ("Salário a combinar.", "Remuneração compatível com o mercado.", "Salário competitivo e benefícios."):
            self.assertTrue(self.existe("a_combinar", texto), texto)
        for texto in ("Salário: R$ 3.000 (a combinar conforme experiência).", "Salário de R$ 3.000 a R$ 4.000."):
            self.assertFalse(self.existe("a_combinar", texto), texto)

    def test_so_comissao_ou_meta_de_vendas_numa_vaga_de_ti(self):
        for texto in ("Remuneração 100% comissionada, sem fixo.", "Vaga de analista de TI. Ganhos ilimitados.", "Atuar com metas de vendas de planos de internet."):
            self.assertTrue(self.existe("comissao", texto), texto)
        self.assertFalse(self.existe("comissao", "Salário fixo de R$ 3.000 mais comissão por metas de qualidade."))

    def test_plantao_ou_viagem_sem_adicional(self):
        for texto in ("Disponibilidade para plantão aos finais de semana e feriados.", "Precisa viajar com frequência.", "Escala de sobreaviso quinzenal."):
            self.assertTrue(self.existe("plantao", texto), texto)
        for texto in ("Plantão com adicional noturno e banco de horas.", "Viagens com diárias e reembolso das despesas."):
            self.assertFalse(self.existe("plantao", texto), texto)

    def test_empresa_escondida_so_com_palavra_que_esconde_e_sem_site_nem_cnpj(self):
        for texto in ("Empresa de grande porte do ramo de tecnologia contrata.", "Cliente confidencial busca analista."):
            self.assertTrue(self.existe("empresa", texto), texto)
        self.assertFalse(self.existe("empresa", "Alfa Tech (www.alfa.example) contrata. Empresa de grande porte."))
        self.assertFalse(self.existe("empresa", "Analista de suporte para atender os usuários da matriz."))  # Falta o nome, mas o texto não esconde nada: o app não acusa

    def test_pj_com_horario_fixo_ou_exclusividade(self):
        r = d.decifrar(AD_PJ_DISFARCADO)
        self.assertEqual(ids(r), ["pj_horario", "sem_beneficio"])  # Pleno com 4 anos é normal
        self.assertIn("dedicação exclusiva", r.alertas[0].frase)
        self.assertTrue(self.existe("pj_horario", "Contratação PJ. Horário fixo das 9h às 18h."))
        for texto in ("Contratação PJ, com liberdade de horário.", "PJ ou CLT, horário comercial.", "Contratação CLT, horário fixo das 9h às 18h."):
            self.assertFalse(self.existe("pj_horario", texto), texto)

    def test_nenhum_beneficio_citado(self):
        self.assertIn("sem_beneficio", ids(d.decifrar(AD_FAZ_TUDO)))
        self.assertNotIn("sem_beneficio", ids(d.decifrar(AD_N1)))
        self.assertNotIn("sem_beneficio", ids(com_apoio("Oferecemos auxílio-creche e participação nos lucros.")))

    def test_anuncios_bons_nao_tem_alerta_nenhum(self):
        for ad in (AD_N1, AD_DEV):
            self.assertEqual(ids(d.decifrar(ad)), [], ad[:30])
        tela = d.secoes(d.decifrar(AD_N1))[4]
        self.assertTrue(tela[2][0].startswith("✔ Não achei sinais de alerta"))
        self.assertIn("pesquise a empresa", tela[2][0])

    def test_todo_alerta_traz_frase_motivo_pergunta_e_o_aviso_de_que_nao_e_prova(self):
        for ad in (AD_FAZ_TUDO, AD_PJ_DISFARCADO, AD_GOLPE, AD_JUNIOR_EXPERIENTE):
            for alerta in d.decifrar(ad).alertas:
                self.assertTrue(alerta.titulo and alerta.motivo and alerta.pergunta, alerta.id)
                self.assertIn(alerta.gravidade, (d.GRAVE, d.ATENCAO, d.DUVIDA))
                if alerta.gravidade != d.GRAVE:  # Os graves falam de golpe e dizem claramente o que fazer
                    self.assertIn("sinal para perguntar, não uma prova", alerta.motivo, alerta.id)
                texto = d.texto_do_alerta(alerta)
                self.assertTrue(texto.startswith(alerta.gravidade + " "))
                for parte in ("No anúncio: ", "Por que importa: ", "O que perguntar: "):
                    self.assertIn(parte, texto)
        sem_frase = next(a for a in d.decifrar(AD_FAZ_TUDO).alertas if a.id == "sem_beneficio")
        self.assertIn("não achei nenhuma frase sobre isso", d.texto_do_alerta(sem_frase))

    def test_frase_do_alerta_e_curta_e_vem_do_anuncio(self):
        longa = "Procuramos profissional para suporte, redes, servidores, desenvolvimento, CFTV, telefonia VoIP e impressoras " + "e muito mais " * 40 + "."
        r = d.decifrar(longa)
        for alerta in r.alertas:
            self.assertLessEqual(len(alerta.frase), d.MAX_FRASE + 2, alerta.id)  # O limite mais as reticências dos dois lados
        self.assertIn("faz_tudo", ids(r))


class TestPerguntas(unittest.TestCase):
    def test_sempre_de_quatro_a_oito_sem_repetir(self):
        for ad in (AD_N1, AD_FAZ_TUDO, AD_PJ_DISFARCADO, AD_GOLPE, AD_DEV, AD_JUNIOR_EXPERIENTE, AD_SEM_MARCA, "Vaga de TI para atendimento ao público, com bom salário e benefícios."):
            r = d.decifrar(ad)
            self.assertTrue(4 <= len(r.perguntas) <= d.MAX_PERGUNTAS, f"{len(r.perguntas)} perguntas em {ad[:30]!r}")
            self.assertEqual(len(set(r.perguntas)), len(r.perguntas))

    def test_o_que_preocupa_vem_primeiro_e_o_que_falta_depois(self):
        r = d.decifrar(AD_GOLPE)
        self.assertIn("pagamento", r.perguntas[0].lower())
        r = d.decifrar(AD_FAZ_TUDO)
        self.assertEqual(r.perguntas[0], r.alertas[0].pergunta)
        self.assertIn("faixa salarial", r.perguntas[1])  # Do alerta de salário a combinar: não repete a pergunta do que 'falta'
        self.assertEqual(sum("faixa salarial" in p for p in r.perguntas), 1)

    def test_pergunta_de_ferramentas_cita_tecnologia_de_verdade_e_nao_area(self):
        r = d.decifrar(AD_N1)
        ferramentas = next(p for p in r.perguntas if p.startswith("Das tecnologias do anúncio"))
        self.assertIn("GLPI", ferramentas)
        self.assertNotIn("Suporte técnico", ferramentas)
        r = com_apoio("Atendimento e suporte técnico aos usuários.")
        self.assertIn("Quais são as ferramentas, os sistemas e as tecnologias", " ".join(r.perguntas))

    def test_pergunta_do_ambiente_segue_a_modalidade(self):
        self.assertIn("No modelo híbrido", " ".join(d.decifrar(AD_DEV).perguntas))
        self.assertIn("No trabalho remoto", " ".join(com_apoio("Vaga 100% remota para suporte técnico e redes.").perguntas))
        self.assertIn("100% presencial", " ".join(com_apoio("Vaga presencial para suporte técnico e redes.").perguntas))

    def test_texto_para_copiar_tem_saudacao_e_lista_numerada(self):
        r = d.decifrar(AD_PJ_DISFARCADO)
        linhas = d.texto_das_perguntas(r).splitlines()
        self.assertEqual(linhas[0], "Olá! Tenho interesse na vaga e queria tirar algumas dúvidas:")
        self.assertEqual(linhas[1:], [f"{i}. {p}" for i, p in enumerate(r.perguntas, 1)])


class TestCurriculo(unittest.TestCase):
    def test_diz_o_que_o_anuncio_cita_e_o_curriculo_nao(self):
        r = d.decifrar(AD_DEV, CURRICULO)
        self.assertEqual(r.faltam, ["API", "REST (RESTful)", "Django e Flask", "PostgreSQL", "TDD e testes automatizados", "Kubernetes", "AWS", "Inglês"])
        bloco = d.secoes(r)[6]
        self.assertEqual(bloco[0], "curriculo")
        self.assertIn("O anúncio cita e o currículo não: API, REST (RESTful)", bloco[2][0])
        self.assertIn("quem decide se você sabe mesmo é você", bloco[2][1])

    def test_sem_curriculo_nao_ha_comparacao_nem_setima_secao(self):
        r = d.decifrar(AD_DEV)
        self.assertIsNone(r.faltam)
        self.assertEqual([s[0] for s in d.secoes(r)], ["nivel", "termos", "requisitos", "condicoes", "alertas", "perguntas"])
        self.assertIsNone(d.decifrar(AD_DEV, "   \n  ").faltam)  # Em branco é o mesmo que não ter

    def test_curriculo_curto_demais_nao_compara_e_avisa(self):
        r = d.decifrar(AD_DEV, "Sei Python.")
        self.assertEqual((r.faltam, r.curriculo_curto), (None, True))
        self.assertIn("curto demais para comparar", d.secoes(r)[6][2][0])

    def test_acento_e_maiuscula_do_curriculo_nao_atrapalham(self):
        r = d.decifrar(AD_DEV, "EXPERIÊNCIA COM KUBERNETES, aws, API REST, Django, PostgreSQL, testes automatizados, git, docker, python e Inglês.")
        self.assertEqual(r.faltam, [])
        self.assertIn("cita todas", d.secoes(r)[6][2][0])
        self.assertEqual(d.decifrar(AD_N1, "Sou técnico de informática, com curso de Windows e noções de Linux, redes e impressoras.").faltam[:3], ["Suporte técnico", "Suporte N1, N2 e N3", "Chamados (tickets)"])

    def test_curriculo_enorme_e_cortado(self):
        enorme = "texto qualquer sem nada técnico. " * 2000 + " Kubernetes"
        self.assertGreater(len(enorme), d.MAX_CURRICULO)
        self.assertIn("Kubernetes", d.decifrar(AD_DEV, enorme).faltam)  # O que passou do limite não conta


class TestTextoPronto(unittest.TestCase):
    def test_secoes_na_ordem_com_titulos_claros(self):
        secoes = d.secoes(d.decifrar(AD_N1, CURRICULO))
        self.assertEqual([s[0] for s in secoes], ["nivel", "termos", "requisitos", "condicoes", "alertas", "perguntas", "curriculo"])
        self.assertTrue(secoes[0][1].startswith("1. Nível provável"))
        self.assertEqual(secoes[1][1], "2. Siglas e tecnologias que aparecem (15)")
        self.assertIn("Obrigatório x desejável", secoes[2][1])
        self.assertIn("Contrato, salário, benefícios, jornada e local", secoes[3][1])
        self.assertEqual(secoes[4][1], "5. Sinais de alerta")
        self.assertIn("Perguntas para fazer ao recrutador", secoes[5][1])
        self.assertIn("(cada um é um sinal para perguntar, não uma prova)", d.secoes(d.decifrar(AD_GOLPE))[4][1])

    def test_texto_para_copiar_tem_todas_as_secoes_e_a_versao_curta_nao_explica_termo_por_termo(self):
        r = d.decifrar(AD_GOLPE, CURRICULO)
        completo, curto = d.texto_do_resultado(r), d.texto_do_resultado(r, detalhado=False)
        for titulo in [s[1] for s in d.secoes(r)]:
            self.assertIn(titulo, completo)
            self.assertIn(titulo, curto)
        r = d.decifrar(AD_N1)
        self.assertIn("Como mostrar que conhece:", d.texto_do_resultado(r))
        self.assertNotIn("Como mostrar que conhece:", d.texto_do_resultado(r, detalhado=False))
        self.assertLess(len(d.texto_do_resultado(r, detalhado=False)), len(d.texto_do_resultado(r)))
        self.assertTrue(d.texto_do_resultado(r).startswith(f"DECIFRADOR DE VAGA (li {len(AD_N1.strip())} de {len(AD_N1.strip())} letras do anúncio)"))


class TestErros(unittest.TestCase):
    def test_vazio_ou_nao_texto_pede_para_colar(self):
        for lixo in ("", "   \n\t ", None, 123, ["x"]):
            with self.assertRaises(d.ErroDecifrador) as e:
                d.decifrar(lixo)
            self.assertIn("Cole o texto do anúncio", str(e.exception), repr(lixo))

    def test_curto_demais_diz_quantas_letras_tem_e_quantas_precisa(self):
        with self.assertRaises(d.ErroDecifrador) as e:
            d.decifrar("  Vaga de TI em Brasília, ligue já!  ")
        self.assertIn("(33 letras)", str(e.exception))
        self.assertIn("pelo menos 40 letras", str(e.exception))
        self.assertIsInstance(e.exception, ValueError)
        self.assertEqual(d.decifrar("x" * (d.MINIMO_TEXTO - 1) + "y").lidas, d.MINIMO_TEXTO)  # Com 40 já lê
        with self.assertRaises(d.ErroDecifrador):
            d.decifrar("x" * (d.MINIMO_TEXTO - 1))

    def test_texto_estranho_nao_derruba(self):
        for texto in ("\x00\x01 " * 30, "ç" * 5000, "😀" * 100, "A\r\nB\r\n" * 40, "Requisitos:\n" * 50, ":" * 100, "(" * 200, "R$ " * 100):
            self.assertIsInstance(d.decifrar(texto).perguntas, list)


class TestNadaGuardado(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_anuncio_e_curriculo_nunca_vao_para_o_banco_nem_para_arquivo(self):
        antes = foto_do_banco()
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), \
                mock.patch("builtins.open", side_effect=AssertionError("abriu um arquivo")):
            for ad in (AD_N1, AD_FAZ_TUDO, AD_PJ_DISFARCADO, AD_GOLPE, AD_DEV):
                r = d.decifrar(ad, CURRICULO)
                d.secoes(r), d.texto_do_resultado(r), d.texto_do_resultado(r, detalhado=False), d.texto_das_perguntas(r)
        self.assertEqual(foto_do_banco(), antes)
        self.assertNotIn("taxa de inscrição", repr(foto_do_banco()))


class TestArquitetura(unittest.TestCase):
    def imports(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        nomes_ = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes_ |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes_.add(("modules." if no.level else "") + no.module)  # 'from .utils import x' vira modules.utils
        return nomes_, ast.get_docstring(arvore)

    def test_logica_sem_janela_sem_banco_sem_ia_e_so_com_os_dois_modulos_de_apoio(self):
        logica, doc = self.imports("decifrador_vaga")
        self.assertTrue(doc)
        self.assertEqual([i for i in logica if i.split(".")[0] in ("tkinter", "customtkinter", "selenium") or i.endswith("_gui")], [])
        self.assertEqual(logica & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente", "modules.candidaturas", "modules.config_manager"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.condicoes_vaga", "modules.filtro_golpe", "modules.utils"})
        self.assertNotIn("modules.radar_ti", logica)  # O radar só entra nos testes: a explicação de cada termo é do dicionário próprio

    def test_janela_e_celular_so_chamam_a_logica_sem_ia_sem_navegador_e_sem_banco(self):
        tela, doc_tela = self.imports("decifrador_vaga_gui")
        cel, doc_cel = self.imports("celular_decifrador")
        self.assertTrue(doc_tela and doc_cel)
        self.assertEqual([i for i in tela | cel if i.startswith("selenium")], [])
        self.assertEqual((tela | cel) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente", "modules.candidaturas"}, set())
        self.assertEqual({i for i in tela if i.startswith("modules")}, {"modules.decifrador_vaga", "modules.ui_tema"})
        self.assertEqual({i for i in cel if i.startswith("modules")}, {"modules.celular_telas", "modules.decifrador_vaga"})
        self.assertEqual([i for i in cel if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])  # O celular não tem janela

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(d_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(d_gui.abrir).bind(None, None)


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patch = mock.patch.object(ctk, "CTkToplevel", Escondida)
        self.addCleanup(patch.stop)
        patch.start()

    def abrir(self):
        refs = d_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def escrever(self, caixa, texto):
        caixa.delete("1.0", "end")
        caixa.insert("1.0", texto)

    def copiando(self):
        """Troca a área de transferência de verdade por peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def colando(self, texto=None, erro=None):
        patch = mock.patch.object(tkinter.Misc, "clipboard_get", return_value=texto, side_effect=erro)
        self.addCleanup(patch.stop)
        return patch.start()

    def trechos(self, refs, marca):
        """Os pedaços de texto que levam a cor `marca` na caixa do resultado."""
        caixa = refs["resultado"]
        faixas = caixa.tag_ranges(marca)
        return [caixa.get(faixas[i], faixas[i + 1]).strip() for i in range(0, len(faixas), 2)]

    def test_abre_escondida_com_o_titulo_o_esc_e_a_caixa_do_resultado_vazia(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🕵 Decifrar vaga de TI")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))
        self.assertTrue(refs["anuncio"]._textbox.bind("<Control-Return>"))  # Ctrl+Enter decifra (o CTkTextbox só devolve a marca pelo Text de dentro)
        self.assertEqual((self.texto(refs["anuncio"]), self.texto(refs["curriculo"]), self.texto(refs["resultado"]), refs["mensagem"].cget("text")), ("", "", "", ""))
        for nome, texto in (("botao_decifrar", "🕵 Decifrar"), ("botao_colar", "📋 Colar"), ("botao_limpar", "🗑 Limpar"), ("botao_copiar", "📋 Copiar tudo"),
                            ("botao_copiar_perguntas", "📋 Copiar as perguntas"), ("botao_fechar", "Fechar")):
            self.assertEqual(refs[nome].cget("text"), texto)

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_cabe_na_altura_da_janela_ate_com_resultado_e_erro(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada coluna pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_GOLPE)
        self.escrever(refs["curriculo"], CURRICULO)
        refs["botao_decifrar"].invoke()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        altura_pedida = refs["esquerda"].winfo_reqheight() / escala
        self.assertLessEqual(altura_pedida, 480, "a coluna da esquerda não cabe: numa tela de 768 com zoom de 125% a janela encolhe e sobram uns 470")
        self.escrever(refs["anuncio"], "curto")
        refs["botao_decifrar"].invoke()  # Com a mensagem de erro de duas linhas
        refs["dialogo"].update_idletasks()
        self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 480)
        self.assertLessEqual(refs["esquerda"].winfo_reqwidth() / escala, 420)  # Deixa o resto dos 940 para o resultado
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_decifrar_mostra_as_secoes_e_o_botao_chama_a_logica(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_N1)
        refs["botao_decifrar"].invoke()
        mostrado = self.texto(refs["resultado"])
        for _id, titulo, blocos in d.secoes(d.decifrar(AD_N1)):
            self.assertIn(titulo, mostrado)
            for bloco in blocos:
                self.assertIn(bloco.splitlines()[0], mostrado)
        for esperado in ("Suporte N1", "GLPI", "O que é: ", "Como mostrar que conhece: ", "Obrigatório (o anúncio marca):", "Contrato: CLT", "✔ Não achei sinais de alerta"):
            self.assertIn(esperado, mostrado)
        self.assertEqual(refs["status"].cget("text"), f"Li as {len(AD_N1.strip())} letras do anúncio.")
        self.assertEqual(refs["mensagem"].cget("text"), "")
        self.assertEqual(refs["estado"]["resultado"], d.decifrar(AD_N1))
        self.assertEqual(refs["resultado"].cget("state"), "disabled")  # Só leitura: dá para selecionar e copiar, mas não para digitar

    def test_cada_alerta_ganha_a_cor_do_icone_dele(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_GOLPE)
        refs["decifrar"]()
        self.assertEqual(self.trechos(refs, "grave"), ["🚨 Pedido de pagamento do candidato"])
        self.assertEqual(self.trechos(refs, "atencao"), ["⚠ Leva a seleção para o Telegram"])
        self.assertEqual(self.trechos(refs, "duvida"), ["❓ Nenhum benefício citado"])
        self.assertEqual(self.trechos(refs, "ok"), [])
        self.assertEqual(len(self.trechos(refs, "secao")), 6)
        self.escrever(refs["anuncio"], AD_N1)
        refs["decifrar"]()
        self.assertEqual(len(self.trechos(refs, "ok")), 1)
        self.assertTrue(self.trechos(refs, "ok")[0].startswith("✔ Não achei sinais de alerta"))
        self.assertEqual(self.trechos(refs, "grave"), [])  # O resultado velho some

    def test_com_curriculo_aparece_a_setima_secao(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_DEV)
        refs["decifrar"]()
        self.assertNotIn("7. Tecnologias do anúncio que o seu currículo não cita", self.texto(refs["resultado"]))
        self.escrever(refs["curriculo"], CURRICULO)
        refs["botao_decifrar"].invoke()
        mostrado = self.texto(refs["resultado"])
        self.assertIn("7. Tecnologias do anúncio que o seu currículo não cita", mostrado)
        self.assertIn("O anúncio cita e o currículo não: API, REST (RESTful)", mostrado)

    def test_texto_vazio_ou_curto_mostra_o_erro_e_apaga_o_resultado_velho(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_N1)
        refs["decifrar"]()
        self.assertTrue(self.texto(refs["resultado"]))
        self.escrever(refs["anuncio"], "   ")
        self.assertIsNone(refs["decifrar"]())
        self.assertEqual(refs["mensagem"].cget("text"), "✘ Cole o texto do anúncio da vaga na caixa e aperte Decifrar.")
        self.assertEqual((self.texto(refs["resultado"]), refs["status"].cget("text"), refs["estado"]["resultado"]), ("", "", None))
        self.escrever(refs["anuncio"], "Vaga de TI em Brasília, ligue já!")
        refs["botao_decifrar"].invoke()
        self.assertIn("curto demais (33 letras)", refs["mensagem"].cget("text"))
        refs["copiar"]()
        self.assertEqual(refs["aviso_copia"].cget("text"), "Decifre uma vaga primeiro.")  # Nada para copiar depois do erro

    def test_anuncio_maior_que_o_limite_diz_que_o_resto_ficou_de_fora(self):
        refs = self.abrir()
        longo = ("Atendemos clientes de todo o Brasil. " * 300)[:d.MAX_TEXTO + 500].strip()
        self.escrever(refs["anuncio"], longo)
        refs["decifrar"]()
        self.assertEqual(refs["status"].cget("text"), f"Li só as primeiras {d.MAX_TEXTO} de {len(longo)} letras: o resto ficou de fora.")

    def test_colar_traz_o_texto_e_avisa_quando_nao_ha_texto_para_colar(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], "texto antigo")
        self.colando(AD_PJ_DISFARCADO)
        refs["botao_colar"].invoke()
        self.assertEqual(self.texto(refs["anuncio"]), AD_PJ_DISFARCADO.strip())
        self.assertTrue(refs["colar"]())
        refs = self.abrir()
        self.escrever(refs["anuncio"], "texto que fica")
        with mock.patch.object(tkinter.Misc, "clipboard_get", side_effect=tkinter.TclError("CLIPBOARD selection doesn't exist")):
            self.assertFalse(refs["colar"]())
        self.assertEqual(self.texto(refs["anuncio"]), "texto que fica")  # Não apaga o que estava
        self.assertIn("A área de transferência está vazia", refs["mensagem"].cget("text"))
        with mock.patch.object(tkinter.Misc, "clipboard_get", return_value="  \n "):
            self.assertFalse(refs["colar"]())

    def test_limpar_apaga_anuncio_curriculo_resultado_e_mensagens(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_DEV)
        self.escrever(refs["curriculo"], CURRICULO)
        refs["decifrar"]()
        self.copiando()
        refs["copiar"]()
        refs["botao_limpar"].invoke()
        self.assertEqual((self.texto(refs["anuncio"]), self.texto(refs["curriculo"]), self.texto(refs["resultado"])), ("", "", ""))
        self.assertEqual((refs["mensagem"].cget("text"), refs["status"].cget("text"), refs["aviso_copia"].cget("text"), refs["estado"]["resultado"]), ("", "", "", None))

    def test_copiar_tudo_e_copiar_as_perguntas_levam_o_texto_certo(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        refs["botao_copiar"].invoke()
        self.assertEqual(refs["aviso_copia"].cget("text"), "Decifre uma vaga primeiro.")
        self.assertFalse(refs["copiar"]())
        self.assertFalse(refs["copiar_perguntas"]())
        anexar.assert_not_called()
        self.escrever(refs["anuncio"], AD_GOLPE)
        refs["decifrar"]()
        refs["botao_copiar"].invoke()
        self.assertEqual(anexar.call_args[0][0], d.texto_do_resultado(d.decifrar(AD_GOLPE)))
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        refs["botao_copiar_perguntas"].invoke()
        self.assertEqual(anexar.call_args[0][0], d.texto_das_perguntas(d.decifrar(AD_GOLPE)))
        self.assertEqual((limpar.call_count, anexar.call_count), (2, 2))  # Cada cópia troca o que estava na área de transferência

    def test_atalho_ctrl_enter_decifra_e_nao_quebra_a_linha(self):
        refs = self.abrir()
        self.escrever(refs["anuncio"], AD_FAZ_TUDO)
        self.assertEqual(refs["atalho"](None), "break")
        self.assertIn("Vaga faz-tudo", self.texto(refs["resultado"]))

    def test_a_janela_nunca_toca_no_banco_nem_em_arquivo(self):
        antes = foto_do_banco()
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch("builtins.open", side_effect=AssertionError("abriu um arquivo")):
            refs = self.abrir()
            self.copiando()
            self.escrever(refs["anuncio"], AD_GOLPE)
            self.escrever(refs["curriculo"], CURRICULO)
            refs["decifrar"]()
            refs["copiar"](), refs["copiar_perguntas"](), refs["limpar"]()
        self.assertEqual(foto_do_banco(), antes)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def agir(self, acao="decifrar", anuncio="", curriculo="", dados=None):
        return celular.validar(celular_decifrador.agir(acao, dados or {}, {"anuncio": anuncio, "curriculo": curriculo}))

    def blocos(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def texto(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)

    def toques(self, tela):
        return [(i["rotulo"], i["acao"], i["dados"]) for b in self.blocos(tela, "opcoes") for i in b["itens"]]

    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(celular_decifrador.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_decifrador.ID, "decifrador")
        self.assertEqual(celular_decifrador.TITULO, "🕵 Decifrar vaga de TI")
        self.assertGreaterEqual(len(celular_decifrador.RESUMO), 25)
        self.assertTrue(callable(celular_decifrador.abrir) and callable(celular_decifrador.agir))

    def test_a_tela_inicial_tem_os_dois_campos_e_os_dois_botoes(self):
        tela = celular.validar(celular_decifrador.abrir())
        self.assertEqual(tela["titulo"], "🕵 Decifrar vaga de TI")
        self.assertFalse(tela["manter"])
        self.assertEqual([(c["nome"], c["linhas"], c["valor"]) for c in self.blocos(tela, "campo")], [("anuncio", 8, ""), ("curriculo", 4, "")])
        self.assertEqual(self.toques(tela), [("🕵 Decifrar", "decifrar", {}), ("🗑 Limpar", "abrir", {})])
        self.assertIn("o texto não é guardado", self.texto(tela))

    def test_decifrar_mostra_o_resultado_na_mesma_tela_com_o_que_foi_escrito(self):
        tela = self.agir(anuncio=AD_N1, curriculo=CURRICULO)
        self.assertTrue(tela["manter"])  # A página fica na altura de onde você tocou
        self.assertEqual([c["valor"] for c in self.blocos(tela, "campo")], [AD_N1, CURRICULO])
        self.assertEqual([b["texto"] for b in self.blocos(tela, "secao")], [s[1] for s in d.secoes(d.decifrar(AD_N1, CURRICULO))])
        texto = self.texto(tela)
        for esperado in ("Suporte N1", "GLPI", "O que é: ", "Contrato: CLT", "Perguntas para fazer", "O anúncio cita e o currículo não"):
            self.assertIn(esperado, texto)
        copias = {b["rotulo"]: b["texto"] for b in self.blocos(tela, "copiar")}
        r = d.decifrar(AD_N1, CURRICULO)
        self.assertEqual(copias, {"📋 Copiar as perguntas": d.texto_das_perguntas(r), "📋 Copiar o resultado": d.texto_do_resultado(r, detalhado=False)})
        avisos = self.blocos(tela, "aviso")
        self.assertEqual([(a["ok"], a["texto"].startswith("✔ Não achei sinais")) for a in avisos], [(True, True)])

    def test_cada_alerta_vira_um_aviso_vermelho(self):
        tela = self.agir(anuncio=AD_GOLPE)
        avisos = self.blocos(tela, "aviso")
        self.assertEqual([a["texto"].splitlines()[0] for a in avisos], ["🚨 Pedido de pagamento do candidato", "⚠ Leva a seleção para o Telegram", "❓ Nenhum benefício citado"])
        self.assertTrue(all(a["ok"] is False for a in avisos))
        self.assertIn("ninguém sério cobra para contratar", avisos[0]["texto"])
        self.assertIn("No anúncio: “Para garantir a vaga você deve pagar uma taxa de inscrição", avisos[0]["texto"])

    def test_texto_vazio_ou_curto_volta_a_mesma_tela_com_o_aviso_e_o_que_foi_digitado(self):
        for anuncio, esperado in (("", "Cole o texto do anúncio"), ("Vaga curta", "curto demais (10 letras)")):
            tela = self.agir(anuncio=anuncio, curriculo="meu currículo")
            self.assertTrue(tela["manter"])
            self.assertEqual(tela["blocos"][0]["t"], "aviso")
            self.assertFalse(tela["blocos"][0]["ok"])
            self.assertIn(esperado, tela["blocos"][0]["texto"])
            self.assertEqual([c["valor"] for c in self.blocos(tela, "campo")], [anuncio, "meu currículo"])
            self.assertEqual(self.blocos(tela, "secao"), [])

    def test_abrir_ou_acao_desconhecida_volta_para_o_inicio_sem_o_que_foi_escrito(self):
        inicio = celular.validar(celular_decifrador.abrir())
        for acao in ("abrir", "qualquer_coisa", ""):
            self.assertEqual(self.agir(acao, anuncio=AD_N1, curriculo=CURRICULO), inicio, acao)

    def test_campos_de_tipo_estranho_nao_derrubam(self):
        for campos in ({}, {"anuncio": 123, "curriculo": None}, {"anuncio": ["a"], "curriculo": {"b": 1}}, {"anuncio": None}):
            tela = celular.validar(celular_decifrador.agir("decifrar", {}, campos))
            self.assertIn("Cole o texto do anúncio", self.texto(tela), campos)

    def test_anuncio_que_enche_o_campo_avisa_que_o_celular_so_manda_seis_mil_letras(self):
        enchimento = "Atendemos clientes de todo o Brasil. "
        cheio = (enchimento * 200)[:celular.MAX_TEXTO]
        tela = self.agir(anuncio=cheio)
        self.assertEqual(tela["blocos"][0]["t"], "aviso")
        self.assertIn(f"só as primeiras {celular.MAX_TEXTO} letras", tela["blocos"][0]["texto"])
        tela = self.agir(anuncio=cheio[:-1])
        self.assertNotIn("só as primeiras", self.texto(tela))

    def test_o_pior_caso_cabe_nos_oitenta_blocos_e_nenhum_texto_e_cortado(self):
        pior = (AD_GOLPE + AD_FAZ_TUDO + "Remuneração 100% comissionada, sem fixo. Plantão aos finais de semana e feriados. Cliente confidencial. Contratação PJ com horário fixo. "
                "Analista Júnior com 5 anos de experiência. Envie a senha do seu e-mail. Ganhe R$ 500 por dia. Salário competitivo. "
                "python java javascript typescript php laravel react angular vue flutter kotlin swift golang wordpress django sql mysql postgresql mongodb redis docker kubernetes "
                "aws azure terraform ansible nginx linux windows excel zabbix grafana prometheus jira git scrum kanban figma tableau sap crm pandas spark cisco vlan dns dhcp vpn firewall")[:celular.MAX_TEXTO]
        bruto = celular_decifrador.agir("decifrar", {}, {"anuncio": pior, "curriculo": CURRICULO})
        r = d.decifrar(pior, CURRICULO)
        self.assertGreaterEqual(len(r.alertas), 9)  # É o caso pesado de verdade
        self.assertGreater(len(r.termos), d.MAX_TERMOS)
        self.assertGreater(len(bruto["blocos"]), 25)
        self.assertLessEqual(len(bruto["blocos"]), celular.MAX_BLOCOS)
        for b in bruto["blocos"]:
            if b["t"] == "texto":
                self.assertLessEqual(len(b["texto"]), celular_decifrador.PEDACO)
        # O validar corta texto grande em silêncio: o que sai do adaptador tem de voltar igualzinho da conferência
        self.assertEqual([b.get("texto") for b in celular.validar(bruto)["blocos"]], [b.get("texto") for b in bruto["blocos"]])

    def test_pedacos_juntam_paragrafos_sem_passar_do_limite_nem_cortar_no_meio(self):
        paragrafos = [f"Parágrafo {i} " + "x" * 1200 for i in range(10)]
        pedacos = celular_decifrador._pedacos(paragrafos)
        self.assertTrue(all(len(p) <= celular_decifrador.PEDACO for p in pedacos))
        self.assertEqual("\n\n".join(pedacos), "\n\n".join(paragrafos))  # Nada se perde nem se parte
        self.assertEqual(celular_decifrador._pedacos([]), [])
        self.assertEqual(len(celular_decifrador._pedacos(["y" * 9000])[0]), celular_decifrador.PEDACO)  # Um parágrafo gigante é cortado, não derruba a tela

    def test_pela_rota_do_motor_com_a_funcao_na_lista(self):
        with mock.patch.object(celular, "ADAPTADORES", celular.ADAPTADORES + ("celular_decifrador",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertIn("decifrador", [f.ID for f in celular.funcoes()])
            inicio = celular.agir("decifrador")
            self.assertEqual(inicio["titulo"], "🕵 Decifrar vaga de TI")
            tela = celular.agir("decifrador", "decifrar", {}, {"anuncio": AD_DEV, "curriculo": CURRICULO, "estranho": "x", "nome inválido": "y"})
            self.assertIn("Desenvolvedor Python Pleno", self.texto(tela))
            self.assertTrue(tela["manter"])
            self.assertEqual(celular.agir("decifrador", "abrir", {}, {"anuncio": AD_DEV}), inicio)

    def test_a_funcao_nunca_toca_no_banco_nem_em_arquivo(self):
        antes = foto_do_banco()
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch("builtins.open", side_effect=AssertionError("abriu um arquivo")):
            celular_decifrador.abrir()
            for ad in (AD_N1, AD_GOLPE, AD_DEV, "curto"):
                celular_decifrador.agir("decifrar", {}, {"anuncio": ad, "curriculo": CURRICULO})
        self.assertEqual(foto_do_banco(), antes)
