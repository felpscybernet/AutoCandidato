"""Radar de tecnologias: conta, nas vagas de TI que o app leu, quais tecnologias mais aparecem e quais delas o seu currículo não cita.
Tudo local (sem IA e sem internet). A trilha de estudo são links de busca, não promessa de curso."""
import re
from urllib.parse import quote_plus

from .utils import remover_acentos
import modules.candidaturas as cand_db

DIAS = 60
MINIMO_DE_VAGAS = 5  # Com menos vagas de TI que isto, o ranking não diz nada
# nome -> padrão sobre o texto sem acento e em minúsculas
TECNOLOGIAS = {
    "Python": r"\bpython\b", "Java": r"\bjava\b", "JavaScript": r"\bjavascript\b|\bjs\b", "TypeScript": r"\btypescript\b",
    "React": r"\breact(?:js| js|\.js)?\b", "Angular": r"\bangular\b", "Vue": r"\bvue(?:js|\.js)?\b", "Node.js": r"\bnode(?:js|\.js| js)?\b",
    "PHP": r"\bphp\b", "Laravel": r"\blaravel\b", "C#": r"c#|\bcsharp\b", ".NET": r"\.net\b|\bdotnet\b", "Flutter": r"\bflutter\b",
    "Kotlin": r"\bkotlin\b", "Swift": r"\bswift\b", "Go": r"\bgolang\b", "SQL": r"\bsql\b", "MySQL": r"\bmysql\b",
    "PostgreSQL": r"\bpostgres(?:ql)?\b", "SQL Server": r"\bsql server\b", "Oracle": r"\boracle\b", "MongoDB": r"\bmongo(?:db)?\b",
    "Docker": r"\bdocker\b", "Kubernetes": r"\bkubernetes\b|\bk8s\b", "AWS": r"\baws\b|amazon web services", "Azure": r"\bazure\b",
    "Google Cloud": r"\bgcp\b|google cloud", "Linux": r"\blinux\b", "Windows Server": r"\bwindows server\b",
    "Active Directory": r"\bactive directory\b|\bad ds\b", "Git": r"\bgit(?:hub|lab)?\b", "Redes": r"\bredes?\b|\btcp/?ip\b|\bcisco\b|\bccna\b",
    "Firewall e VPN": r"\bfirewall\b|\bvpn\b", "Zabbix": r"\bzabbix\b", "ITIL": r"\bitil\b", "Help desk": r"\bhelp ?desk\b|service ?desk",
    "Suporte técnico": r"\bsuporte (?:tecnico|ao usuario|de ti|n[1-3])\b", "Microsoft 365": r"\bmicrosoft 365\b|\boffice 365\b|\bm365\b",
    "Power BI": r"\bpower ?bi\b", "Excel": r"\bexcel\b", "Scrum": r"\bscrum\b|\bagil\b|\bkanban\b", "Jira": r"\bjira\b",
    "Testes (QA)": r"\bqa\b|\bselenium\b|\bcypress\b|testes? automatizados?", "Figma": r"\bfigma\b", "DevOps": r"\bdevops\b|\bci/?cd\b",
    "Segurança da informação": r"seguranca da informacao|\bseginfo\b|\bciberseguranca\b|\bcybersecurity\b", "LGPD": r"\blgpd\b",
    "Virtualização": r"\bvmware\b|\bhyper-?v\b|virtualizacao", "Backup": r"\bbackup\b", "Inglês": r"\bingles\b|\benglish\b",
    "Hardware": r"\bhardware\b|manutencao de computadores", "ERP": r"\berp\b|\bprotheus\b|\bsap\b|\btotvs\b",
}
_PADROES = {nome: re.compile(padrao) for nome, padrao in TECNOLOGIAS.items()}
_BUSCAS = {"cursos": "curso gratuito {} para iniciantes", "projetos": "{} projeto prático para portfólio", "certificacao": "{} certificação"}


def tecnologias_no_texto(texto):
    base = remover_acentos(texto or "").lower()
    return {nome for nome, padrao in _PADROES.items() if padrao.search(base)}

def radar(dias=DIAS, texto_do_curriculo=""):
    """{'vagas': n, 'itens': [{'nome', 'quantas', 'porcentagem', 'tenho'}], 'cedo': bool}. Só as vagas de TI (se houver poucas, o app avisa)."""
    vagas = [v for v in cand_db.vagas_recentes(dias, limite=1000) if v.get("categoria") == "TI"]
    contagem = {}
    for v in vagas:
        for nome in tecnologias_no_texto(f"{v.get('cargo') or ''} {v.get('texto') or ''}"):
            contagem[nome] = contagem.get(nome, 0) + 1
    meu = tecnologias_no_texto(texto_do_curriculo)
    itens = [{"nome": nome, "quantas": q, "porcentagem": round(100 * q / len(vagas)), "tenho": nome in meu}
             for nome, q in sorted(contagem.items(), key=lambda par: (-par[1], par[0]))]
    return {"vagas": len(vagas), "itens": itens, "cedo": len(vagas) < MINIMO_DE_VAGAS}

def texto_do_radar(dados, limite=20):
    if dados["cedo"]:
        return (f"Só {dados['vagas']} vaga(s) de TI lida(s) nos últimos {DIAS} dias: ainda é cedo para o radar "
                f"(ele precisa de {MINIMO_DE_VAGAS}). Deixe o app ler mais vagas.")
    linhas = [f"Nas {dados['vagas']} vagas de TI dos últimos {DIAS} dias, estas tecnologias mais apareceram:", ""]
    for i in dados["itens"][:limite]:
        linhas.append(f"{'✔' if i['tenho'] else '✘'} {i['nome']}: {i['quantas']} vagas ({i['porcentagem']}%)")
    faltam = [i["nome"] for i in dados["itens"][:limite] if not i["tenho"]][:5]
    if faltam:
        linhas += ["", "✘ = o seu currículo não cita. Se você sabe, ponha no currículo; se não sabe, estude as primeiras: " + ", ".join(faltam) + "."]
    elif dados["itens"]:
        linhas += ["", "O seu currículo cita as tecnologias que mais aparecem."]
    return "\n".join(linhas)

def trilha(nome):
    """Links de busca para estudar a tecnologia (cursos gratuitos, projeto para o portfólio, certificação) e o roadmap.sh geral."""
    busca = lambda texto: "https://www.google.com/search?q=" + quote_plus(texto.format(nome))
    return [("Cursos gratuitos", busca(_BUSCAS["cursos"])), ("Projeto para o portfólio", busca(_BUSCAS["projetos"])),
            ("Certificação", busca(_BUSCAS["certificacao"])), ("Mapas de estudo (roadmap.sh)", "https://roadmap.sh")]
