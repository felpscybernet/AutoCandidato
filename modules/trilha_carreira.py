"""Trilha de carreira em TI: degraus do suporte ao desenvolvimento, cada um com habilidades, uma certificação e um projeto para o portfólio.
Você marca o que já fez e o app mostra o próximo passo. As tecnologias ligam com o Radar (quantas vagas pedem). Sem IA e sem internet;
o progresso fica no banco (meta), só neste computador."""
from urllib.parse import quote_plus

import modules.candidaturas as cand_db

PREFIXO = "trilha_ti:"
HABILIDADE, CERTIFICACAO, PROJETO = "Habilidade", "Certificação", "Projeto"
# (id, nome, para quem é, [(id do item, tipo, texto, tecnologia do radar ou "")])
DEGRAUS = [
    ("n1", "1. Suporte N1 (começar na área)", "Atender usuários, resolver o básico e registrar chamados.", [
        ("n1a", HABILIDADE, "Instalar e formatar Windows, drivers e Office", "Microsoft 365"),
        ("n1b", HABILIDADE, "Atender chamados e registrar tudo (help desk)", "Help desk"),
        ("n1c", HABILIDADE, "Redes básicas: IP, DNS, DHCP, ping e ipconfig", "Redes"),
        ("n1d", CERTIFICACAO, "CompTIA A+ (ou um curso de manutenção de computadores com certificado)", "Suporte técnico"),
        ("n1e", PROJETO, "Escrever 5 soluções de problemas comuns em um passo a passo (Notion, Google Docs ou GitHub)", ""),
    ]),
    ("n2", "2. Suporte N2 e Infraestrutura", "Cuidar de servidores, usuários e da rede da empresa.", [
        ("n2a", HABILIDADE, "Active Directory: criar usuários, grupos e políticas", "Active Directory"),
        ("n2b", HABILIDADE, "Linux básico: comandos, permissões e serviços", "Linux"),
        ("n2c", HABILIDADE, "Virtualização com VirtualBox, VMware ou Hyper-V", "Virtualização"),
        ("n2d", CERTIFICACAO, "Linux Essentials (LPI) ou CompTIA Network+", "Linux"),
        ("n2e", PROJETO, "Montar um laboratório virtual com um servidor Windows (AD, DHCP e DNS) e dois computadores", "Windows Server"),
    ]),
    ("rs", "3. Redes e Segurança", "Projetar redes, proteger e monitorar.", [
        ("rsa", HABILIDADE, "Sub-redes, VLAN e roteamento", "Redes"),
        ("rsb", HABILIDADE, "Firewall e VPN", "Firewall e VPN"),
        ("rsc", HABILIDADE, "Monitoramento com Zabbix ou similar", "Zabbix"),
        ("rsd", CERTIFICACAO, "CCNA (Cisco) ou CompTIA Security+", "Redes"),
        ("rse", PROJETO, "Documentar um laboratório de rede com VLANs, firewall e uma VPN entre duas redes", ""),
    ]),
    ("cd", "4. Cloud e DevOps", "Automatizar e subir sistemas na nuvem.", [
        ("cda", HABILIDADE, "Git e GitHub no dia a dia", "Git"),
        ("cdb", HABILIDADE, "Docker: criar e rodar contêineres", "Docker"),
        ("cdc", HABILIDADE, "Uma nuvem: AWS, Azure ou Google Cloud", "AWS"),
        ("cdd", CERTIFICACAO, "AWS Cloud Practitioner ou Microsoft AZ-900", "AWS"),
        ("cde", PROJETO, "Publicar um site ou API em um contêiner na nuvem, com deploy automático pelo GitHub Actions", "Docker"),
    ]),
    ("dev", "5. Desenvolvimento", "Programar e entregar software.", [
        ("dva", HABILIDADE, "Lógica de programação e uma linguagem (Python ou JavaScript)", "Python"),
        ("dvb", HABILIDADE, "SQL: consultas, junções e modelagem básica", "SQL"),
        ("dvc", HABILIDADE, "Criar e consumir uma API", ""),
        ("dvd", CERTIFICACAO, "Um curso com certificado (por exemplo, da sua linguagem) ou a certificação da nuvem que você escolheu", ""),
        ("dve", PROJETO, "Um projeto completo no GitHub, com README, testes e o link no currículo e no LinkedIn", "Git"),
    ]),
]


def itens():
    return [(d[0], i) for d in DEGRAUS for i in d[3]]


def feito(item_id):
    return cand_db.meta_obter(PREFIXO + item_id) == "1"


def marcar(item_id, valor=True):
    if item_id not in {i[0] for _, i in itens()}:
        raise ValueError(f"item desconhecido: {item_id}")
    cand_db.meta_salvar(PREFIXO + item_id, "1" if valor else "0")


def progresso(degrau_id):
    """(feitos, total) do degrau."""
    lista = next(d[3] for d in DEGRAUS if d[0] == degrau_id)
    return sum(1 for i in lista if feito(i[0])), len(lista)


def proximo_passo():
    """(degrau, item) do primeiro item ainda não feito, ou None se a trilha toda estiver completa."""
    for d in DEGRAUS:
        for i in d[3]:
            if not feito(i[0]):
                return d, i
    return None


def link_de_estudo(item):
    """Busca por cursos gratuitos do item (o app não escolhe um site por você)."""
    termo = {HABILIDADE: "curso gratuito {}", CERTIFICACAO: "como estudar para {} grátis", PROJETO: "ideias de projeto portfólio {}"}[item[1]]
    return "https://www.google.com/search?q=" + quote_plus(termo.format(item[2]))


def texto_do_resumo():
    linhas = []
    for d in DEGRAUS:
        f, t = progresso(d[0])
        linhas.append(f"{d[1]}: {f}/{t}")
    p = proximo_passo()
    linhas.append("Trilha completa!" if p is None else f"Próximo passo: {p[1][1].lower()} — {p[1][2]}")
    return "\n".join(linhas)
