"""Distância até a vaga no DF e no Entorno. É uma estimativa por região, em transporte público, sem usar o seu endereço nem serviço externo: serve para avisar e
para mexer um pouco na prioridade, nunca para descartar vaga. Para ver o caminho de verdade, use o botão Ver trajeto."""
from .utils import contem_palavra
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr

PLANO, OESTE, SUL, ENTORNO_SUL, LESTE, NORTE, ENTORNO_OESTE = ("Plano Piloto e arredores", "Taguatinga e Ceilândia", "Gama e Santa Maria", "Luziânia e Entorno Sul", "Paranoá e São Sebastião",
                                                                "Sobradinho e Planaltina", "Águas Lindas e Descoberto")
# Do nome mais específico para o mais geral: 'Planaltina de Goiás' antes de 'Planaltina', e 'Novo Gama' antes de 'Gama'
ZONAS = {PLANO: ("Plano Piloto", "Asa Sul", "Asa Norte", "Sudoeste", "Noroeste", "Octogonal", "Cruzeiro", "Lago Sul", "Lago Norte", "Varjão", "SIA", "SCIA", "Estrutural", "Guará", "Núcleo Bandeirante",
                 "Candangolândia", "Park Way", "Setor Comercial", "Setor Bancário", "Esplanada", "W3", "L2", "Brasília"),
         OESTE: ("Taguatinga", "Ceilândia", "Samambaia", "Águas Claras", "Vicente Pires", "Riacho Fundo", "Recanto das Emas", "Sol Nascente", "Pôr do Sol", "Arniqueira"),
         ENTORNO_SUL: ("Novo Gama", "Cidade Ocidental", "Valparaíso", "Luziânia", "Céu Azul", "Jardim Ingá", "Pedregal"),
         SUL: ("Gama", "Santa Maria"),
         LESTE: ("Paranoá", "Itapoã", "São Sebastião", "Jardim Botânico"),
         NORTE: ("Planaltina de Goiás", "Sobradinho", "Planaltina", "Fercal", "Formosa"),
         ENTORNO_OESTE: ("Águas Lindas", "Santo Antônio do Descoberto", "Brazlândia", "Padre Bernardo")}
MESMA_ZONA = 40
TEMPOS = {frozenset(par): minutos for par, minutos in (((PLANO, OESTE), 60), ((PLANO, SUL), 75), ((PLANO, LESTE), 60), ((PLANO, NORTE), 70), ((PLANO, ENTORNO_OESTE), 100), ((OESTE, SUL), 90),
                                                       ((OESTE, LESTE), 100), ((OESTE, NORTE), 110), ((OESTE, ENTORNO_OESTE), 70), ((SUL, LESTE), 110), ((SUL, NORTE), 120), ((SUL, ENTORNO_OESTE), 130),
                                                       ((LESTE, NORTE), 90), ((LESTE, ENTORNO_OESTE), 140), ((NORTE, ENTORNO_OESTE), 130), ((ENTORNO_SUL, PLANO), 100), ((ENTORNO_SUL, OESTE), 110),
                                                       ((ENTORNO_SUL, SUL), 45), ((ENTORNO_SUL, LESTE), 130), ((ENTORNO_SUL, NORTE), 140), ((ENTORNO_SUL, ENTORNO_OESTE), 150))}
PERTO, MEDIO = 45, 75


def _zona_exata(texto):
    return next((nome for nome, cidades in ZONAS.items() if any(contem_palavra(texto or "", cidade) for cidade in cidades if cidade != "Brasília")), None)

def zona(texto):
    """A região do DF ou do Entorno citada no texto. Só 'Brasília' é o último recurso: quase todo anúncio diz Brasília, mesmo quando a vaga é em outra cidade."""
    return _zona_exata(texto) or (PLANO if contem_palavra(texto or "", "Brasília") else None)

def _zona_da_vaga(vaga):
    campos = [vaga.get(campo) for campo in ("endereco", "local", "texto")]
    return next(filter(None, map(_zona_exata, campos)), None) or (PLANO if any(zona(c) for c in campos) else None)

def _duracao(minutos):
    return f"{minutos} min" if minutos < 60 else f"{minutos // 60}h{minutos % 60:02d}" if minutos % 60 else f"{minutos // 60}h"

def estimar(vaga, cfg=None):
    """{minutos, rotulo, longe}, ou None se não der para saber: sem a sua região, sem o local da vaga ou trabalho remoto."""
    cfg = cfg or config_mgr.get_config()
    casa = zona(cfg.get("minha_regiao"))
    destino = _zona_da_vaga(vaga) if casa else None
    if not destino:
        return None
    condicoes = condicoes_vaga.de_json(vaga["condicoes"]) if vaga.get("condicoes") else condicoes_vaga.extrair(vaga.get("texto") or "")
    if condicoes.get("modalidade") == "Remoto":
        return None
    minutos = MESMA_ZONA if casa == destino else TEMPOS[frozenset((casa, destino))]
    faixa = "Perto" if minutos <= PERTO else "Médio" if minutos <= MEDIO else "Longe"
    return {"minutos": minutos, "rotulo": f"{faixa} (cerca de {_duracao(minutos)})", "longe": minutos > int(cfg.get("tempo_maximo_deslocamento_min") or 0)}

def rotulo(vaga, cfg=None):
    estimativa = estimar(vaga, cfg)
    return estimativa["rotulo"] if estimativa else "—"
