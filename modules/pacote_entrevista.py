"""Pacote da entrevista: num PDF só, quando e onde é, o anúncio, o que você enviou, o que se sabe da empresa e o roteiro para treinar.
Sobre a empresa, entra só o que está no site dela e no seu histórico, sem nada inventado."""
import os
import re
from datetime import datetime

from .utils import DOMINIOS_GENERICOS, converter_data, print_log
import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes_vaga
import modules.documentos as documentos
import modules.entrevistas as entrevistas
import modules.leitor_de_links as leitor

PASTA = "pacotes_entrevista"
LIMITE_DO_ANUNCIO = 3500
LIMITE_DO_SITE = 700
PARA_LEVAR = ("Documento com foto e CPF", "Currículo impresso", "Carteira de trabalho (pode ser a digital)", "Caneta e um bloco para anotar")
LEMBRETE_FINAL = "Depois da entrevista, o app lembra você de mandar um agradecimento: veja a tabela O que fazer hoje, na página Início."


def _entrevista_da_candidatura(candidatura_id):
    """A entrevista marcada; sem nenhuma, a última que houve."""
    todas = cand_db.entrevistas_da_candidatura(candidatura_id)
    marcadas = [e for e in todas if e["status"] in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR)]
    return (marcadas or todas or [None])[0]

def site_da_empresa(candidatura):
    """O site pelo e-mail do recrutador. E-mail de Gmail, Hotmail e parecidos não dizem qual é a empresa."""
    destino = candidatura.get("destinatario") or ""
    dominio = destino.split("@")[-1].lower() if cand_db.canal_por_email(destino) else ""
    return f"https://{dominio}" if dominio and dominio not in DOMINIOS_GENERICOS else ""

def dossie(candidatura, ler_site=leitor.ler_link):
    """{site, sobre, historico, pesquisar}: o que dá para saber da empresa sem inventar nada."""
    empresa = candidatura.get("empresa") or ""
    com_nome = cand_db._comparavel(empresa) not in cand_db._EMPRESAS_SEM_NOME
    site = site_da_empresa(candidatura)
    pagina = ler_site(site) if site else None
    historico = [f"{(c['criado_em'] or '')[:10]}: {c['vaga'] or 'vaga'} ({c['status']})" for c in cand_db.candidaturas_da_empresa(empresa, excluir_id=candidatura["id"])]
    return {"site": site, "sobre": (pagina["descricao"][:LIMITE_DO_SITE] if pagina else ""), "historico": historico[:6],
            "pesquisar": [f"No Google: {empresa} Brasília", f"No Reclame Aqui e no Glassdoor: {empresa}"] if com_nome else []}

def _quando(entrevista):
    if not entrevista:
        return "A data ainda não foi marcada."
    data = datetime.strptime(entrevista["data_hora"], "%Y-%m-%d %H:%M")
    return f"{data:%d/%m/%Y às %H:%M}  ({entrevista['modalidade']}, {entrevista['status'].lower()})"

def _data_br(texto):
    data = converter_data(texto)
    return f"{data:%d/%m/%Y às %H:%M}" if data else (texto or "")[:16]

def _sem_simbolos(texto):
    """A fonte padrão do PDF não tem esses símbolos."""
    return (texto or "").replace("➜", "->")

def montar_blocos(candidatura, entrevista, envio, sobre_a_empresa, roteiro):
    """Os blocos do PDF, na ordem em que você vai precisar deles."""
    cargo, empresa = candidatura.get("vaga") or "Vaga", candidatura.get("empresa") or ""
    blocos = [("titulo", f"Entrevista: {cargo}" + (f" - {empresa}" if empresa else "")), ("subtitulo", "Quando e onde"), ("texto", _quando(entrevista))]
    if entrevista and entrevista["local"]:
        blocos.append(("texto", f"Local: {entrevista['local']}"))
    if entrevista and entrevista["observacoes"]:
        blocos.append(("texto", f"Observações: {entrevista['observacoes']}"))
    blocos += [("texto", f"Contato: {cand_db.descrever_destinatario(candidatura.get('destinatario'))}"), ("subtitulo", "O que levar")]
    blocos += [("texto", f"- {item}") for item in PARA_LEVAR]

    anuncio = (envio or {}).get("anuncio") or candidatura.get("texto_vaga") or ""
    condicoes = condicoes_vaga.extrair(anuncio)
    blocos += [("subtitulo", "O que está escrito no anúncio"), ("texto", condicoes_vaga.texto(condicoes))]
    if anuncio:
        blocos.append(("pequeno", anuncio[:LIMITE_DO_ANUNCIO] + ("..." if len(anuncio) > LIMITE_DO_ANUNCIO else "")))

    blocos.append(("subtitulo", "O que você enviou"))
    if envio:
        blocos.append(("texto", f"Em {_data_br(envio['enviado_em'])}, por {envio['canal']}, para {envio['destino']}."))
        if envio["curriculo"]:
            blocos.append(("texto", f"Currículo: {envio['curriculo'][13:]}"))
        if envio["mensagem"]:
            blocos.append(("pequeno", envio["mensagem"]))
    else:
        blocos.append(("texto", f"Enviado em {_data_br(candidatura.get('criado_em'))}. Este envio é anterior ao registro, então a mensagem não foi guardada."))

    blocos.append(("subtitulo", "A empresa"))
    if sobre_a_empresa["site"]:
        blocos.append(("texto", f"Site: {sobre_a_empresa['site']}"))
    if sobre_a_empresa["sobre"]:
        blocos.append(("pequeno", sobre_a_empresa["sobre"]))
    if sobre_a_empresa["historico"]:
        blocos.append(("texto", "Suas outras candidaturas nesta empresa: " + "; ".join(sobre_a_empresa["historico"])))
    blocos += [("pequeno", f"Para pesquisar. {busca}") for busca in sobre_a_empresa["pesquisar"]]
    if not (sobre_a_empresa["site"] or sobre_a_empresa["pesquisar"]):
        blocos.append(("texto", "O anúncio não diz qual é a empresa. Pergunte na entrevista."))

    blocos += [("subtitulo", "Roteiro para treinar"), ("texto", _sem_simbolos(roteiro)), ("pequeno", LEMBRETE_FINAL)]
    return blocos

def _nome_do_arquivo(candidatura):
    base = re.sub(r"[^\w-]+", "_", f"{candidatura.get('empresa') or ''}_{candidatura.get('vaga') or 'vaga'}", flags=re.ASCII).strip("_")
    return f"entrevista_{candidatura['id']}_{base[:50]}.pdf"

def gerar(candidatura_id, texto_curriculo="", ler_site=leitor.ler_link):
    """Monta o PDF e retorna o caminho. O roteiro salvo em 'Preparar entrevista' é reaproveitado; sem ele, o app prepara um e guarda."""
    candidatura = cand_db.obter(candidatura_id)
    roteiro = candidatura.get("preparacao")
    if not roteiro:
        roteiro, _ = entrevistas.preparar_entrevista(candidatura, texto_curriculo)
        cand_db.atualizar(candidatura_id, preparacao=roteiro)
    envios = cand_db.envios_da_candidatura(candidatura_id)
    blocos = montar_blocos(candidatura, _entrevista_da_candidatura(candidatura_id), envios[-1] if envios else None, dossie(candidatura, ler_site), roteiro)
    pasta = os.path.join(os.path.dirname(os.path.abspath(cand_db._caminho_db)), PASTA)
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, _nome_do_arquivo(candidatura))
    documentos.escrever_pdf(caminho, blocos, f"Entrevista - {candidatura.get('vaga') or 'vaga'}")
    print_log(f"Pacote da entrevista gerado: {os.path.basename(caminho)}")
    return caminho
