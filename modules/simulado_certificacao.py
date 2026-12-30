"""Simulado de certificação: prova de treino para certificações de entrada em TI (CompTIA A+, Network+, Security+, LPI Linux Essentials, ITIL 4 e Microsoft AZ-900).
As questões são próprias, escritas para este app (não são as da prova de verdade) e ficam em módulos `cert_<id>.py`, um por certificação, só com dados. Aqui ficam a
montagem da prova (a mesma semente dá sempre a mesma prova), a correção com a nota por domínio, o "Revise isto" e o histórico das últimas provas de cada certificação,
guardado só neste computador. Sem tela, sem IA e sem internet: a janela e o celular só chamam as funções daqui. A nota é só uma referência de estudo."""
import importlib
import json
import random
from datetime import datetime
from typing import NamedTuple

import modules.candidaturas as cand_db
import modules.simulado_tecnico as base  # shortcut: usa também três ajudantes "privados" dele (arredondamento e validação do histórico) para as duas notas saírem iguais; copiar para cá se o simulado técnico mudar

TITULO = "🏅 Simulado de certificação"  # O mesmo na janela e no celular
ORDEM = ("a_plus", "network_plus", "security_plus", "linux_essentials", "itil4", "az900")  # A ordem da lista; o banco que não existir na pasta é pulado
QUANTIDADES, SEGUNDOS_POR_QUESTAO, ALTERNATIVAS, LETRAS, NOTA_BOA, MAX_PROVAS = (base.QUANTIDADES, base.SEGUNDOS_POR_QUESTAO, base.ALTERNATIVAS, base.LETRAS,
                                                                                base.NOTA_BOA, base.MAX_PROVAS)
MAX_REVISAR = 3  # No "Revise isto" só entram os domínios mais fracos: uma lista com todos não diz por onde começar
TODOS = "Todos os domínios"
AVISO = ("Questões de treino escritas para este app: não são as da prova de verdade e não medem o seu desempenho nela. A nota é só uma referência para você ver "
         "o que estudar. A prova oficial muda de versão com o tempo: prepare-se pelo guia de objetivos oficial, no site de quem aplica a prova.")
AVISO_CURTO = "Questões de treino: a nota é só uma referência e não mede a prova de verdade, que muda de versão. Estude pelo guia de objetivos oficial."
DICA_DE_ESTUDO = "Estude esses domínios pelo guia de objetivos oficial da certificação."

limite_segundos, relogio, duracao, texto_da_alternativa, texto_da_errada = (base.limite_segundos, base.relogio, base.duracao, base.texto_da_alternativa,
                                                                            base.texto_da_errada)
media_ultimas, texto_da_evolucao, linhas_do_historico = base.media_ultimas, base.texto_da_evolucao, base.linhas_do_historico
_percentual, _nota_valida, _prova_valida = base._percentual, base._nota_valida, base._prova_valida


class Questao(NamedTuple):
    id: str  # "<certificação>:NN"
    dominio: str
    enunciado: str
    alternativas: tuple
    certa: int  # Índice da alternativa certa, em `alternativas`
    porque: str


class Certificacao(NamedTuple):
    id: str
    nome: str
    para_quem: str
    dominios: tuple
    questoes: tuple


class Prova(NamedTuple):
    cert: Certificacao
    semente: int
    dominio: str  # None = todos os domínios
    itens: tuple  # De `base.Item`: a questão e a ordem em que as alternativas aparecem

    @property
    def limite(self):
        return limite_segundos(len(self.itens))


class Errada(NamedTuple):
    numero: int  # Posição da questão na prova, a partir de 1
    dominio: str
    enunciado: str
    alternativas: tuple  # Na ordem em que apareceram
    escolhida: int  # Posição que o usuário marcou; None = em branco
    certa: int
    porque: str


class Revisar(NamedTuple):
    dominio: str
    erros: int
    total: int  # Questões desse domínio que caíram na prova
    nota: int  # A nota do domínio, de 0 a 100


class Resultado(NamedTuple):
    cert: str  # O id da certificação
    nome: str
    total: int
    acertos: int
    em_branco: int
    nota: int  # De 0 a 100
    por_dominio: tuple  # (domínio, acertos, total, nota), na ordem do banco; só os domínios que caíram na prova
    segundos: int
    limite: int
    erradas: tuple
    revisar: tuple  # Do domínio mais fraco para o menos fraco, no máximo MAX_REVISAR


# --- Os bancos de questões ---
def _texto(valor):
    return isinstance(valor, str) and bool(valor.strip())

def _indice(valor, limite):
    return isinstance(valor, int) and not isinstance(valor, bool) and 0 <= valor < limite

def _carregar(cert_id):
    """A certificação do módulo `cert_<id>`; None se o arquivo não existe ou está com defeito (o simulado segue sem ela)."""
    try:
        dados = importlib.import_module(f"modules.cert_{cert_id}").CERTIFICACAO
        dominios = tuple(dados["dominios"])
        questoes = []
        for n, (dominio, enunciado, alternativas, certa, porque) in enumerate(dados["questoes"], 1):
            alternativas = tuple(alternativas)
            if not (_indice(dominio, len(dominios)) and _indice(certa, ALTERNATIVAS) and len(alternativas) == ALTERNATIVAS
                    and all(map(_texto, (enunciado, porque, *alternativas)))):
                return None
            questoes.append(Questao(f"{cert_id}:{n:02d}", dominios[dominio], enunciado, alternativas, certa, porque))
        if (dados["id"] != cert_id or not questoes or not all(map(_texto, (dados["nome"], dados["para_quem"], *dominios))) or len(set(dominios)) != len(dominios)
                or {q.dominio for q in questoes} != set(dominios)):
            return None  # Domínio sem nenhuma questão não serviria para escolher uma prova só dele
        return Certificacao(cert_id, dados["nome"], dados["para_quem"], dominios, tuple(questoes))
    except Exception:  # shortcut: banco ausente ou com defeito some da lista sem aviso na tela (os testes pegam o defeito); avisar na tela se um dia faltar banco
        return None

def _validar_id(cert_id):
    if not isinstance(cert_id, str) or cert_id not in ORDEM:  # Só importa banco da lista: o id pode vir do celular
        raise ValueError("Certificação que não existe.")

def certificacoes():
    """As certificações que têm banco de questões na pasta, na ordem de ORDEM. Banco que falta ou está com defeito fica de fora."""
    return tuple(c for c in map(_carregar, ORDEM) if c)

def certificacao(cert_id):
    _validar_id(cert_id)
    c = _carregar(cert_id)
    if c is None:
        raise ValueError("Certificação que não existe.")
    return c


# --- Montagem, tempo e correção ---
def _do_dominio(c, dominio):
    return tuple(q for q in c.questoes if dominio is None or q.dominio == dominio)

def _tamanho(c, quantidade, dominio):
    if not isinstance(quantidade, int) or isinstance(quantidade, bool) or quantidade not in QUANTIDADES:
        raise ValueError(f"A prova tem {', '.join(map(str, QUANTIDADES))} questões.")
    if dominio is not None and dominio not in c.dominios:
        raise ValueError("Domínio que não existe.")
    return min(quantidade, len(_do_dominio(c, dominio)))

def tamanho_da_prova(cert_id, quantidade, dominio=None):
    """Quantas questões a prova terá: um domínio tem poucas, então a prova dele nunca passa disso."""
    return _tamanho(certificacao(cert_id), quantidade, dominio)

def montar(cert_id, semente, quantidade, dominio=None):
    """A prova da `semente`: questões sorteadas sem repetir (de todos os domínios ou só do `dominio`), com as alternativas embaralhadas. A mesma semente dá sempre
    a mesma prova. A certa cai nas 4 posições em partes iguais (mais ou menos uma): nas provas de 10 questões ou mais, nenhuma posição passa de 30%."""
    if isinstance(semente, bool) or not isinstance(semente, int) or semente < 0:
        raise ValueError("A semente é um número inteiro, de 0 para cima.")
    c = certificacao(cert_id)
    n = _tamanho(c, quantidade, dominio)
    sorteio = random.Random(semente)
    escolhidas = sorteio.sample(_do_dominio(c, dominio), n)
    lugares = [i % ALTERNATIVAS for i in range(n)]
    sorteio.shuffle(lugares)
    itens = []
    for q, lugar in zip(escolhidas, lugares):
        ordem = [i for i in range(ALTERNATIVAS) if i != q.certa]
        sorteio.shuffle(ordem)
        ordem.insert(lugar, q.certa)
        itens.append(base.Item(q, tuple(ordem)))
    return Prova(c, semente, dominio, tuple(itens))

def corrigir(prova, respostas, segundos=0):
    """Confere as `respostas` (uma por questão: a posição marcada, de 0 a 3, ou None se ficou em branco). Em branco conta como erro."""
    if len(respostas) != len(prova.itens) or any(r is not None and not _indice(r, ALTERNATIVAS) for r in respostas):
        raise ValueError("As respostas não combinam com a prova.")
    por_dominio, erradas = {}, []
    for numero, (item, resposta) in enumerate(zip(prova.itens, respostas), 1):
        q = item.questao
        acertos, total = por_dominio.get(q.dominio, (0, 0))
        certo = resposta == item.certa
        por_dominio[q.dominio] = (acertos + certo, total + 1)
        if not certo:
            erradas.append(Errada(numero, q.dominio, q.enunciado, item.textos, resposta, item.certa, q.porque))
    notas = {d: (a, t, _percentual(a, t)) for d, (a, t) in por_dominio.items()}
    erros = {d: t - a for d, (a, t, _) in notas.items() if t > a}
    posicao = {d: i for i, d in enumerate(prova.cert.dominios)}
    fracos = sorted(erros, key=lambda d: (notas[d][2], -erros[d], posicao[d]))[:MAX_REVISAR]  # Menor nota primeiro; empate: mais erros, depois a ordem do banco
    acertos = sum(a for a, _ in por_dominio.values())
    return Resultado(prova.cert.id, prova.cert.nome, len(prova.itens), acertos, sum(r is None for r in respostas), _percentual(acertos, len(prova.itens)),
                     tuple((d, *notas[d]) for d in prova.cert.dominios if d in notas), max(0, int(segundos)), prova.limite, tuple(erradas),
                     tuple(Revisar(d, erros[d], notas[d][1], notas[d][2]) for d in fracos))


# --- Textos (os mesmos na janela e no celular) ---
def linha_de_revisao(r):
    return f"{r.dominio}: {r.erros} {'erro' if r.erros == 1 else 'erros'} em {r.total} {'questão' if r.total == 1 else 'questões'} (nota {r.nota})"

def texto_do_resultado(resultado, agora=None, limite=None):
    """O resultado inteiro em texto, para copiar e colar nas suas anotações. Com `limite` de letras (o celular só copia 20 mil), as últimas erradas que não couberem ficam de fora."""
    r = resultado
    linhas = [f"Simulado de certificação — {r.nome} — {(agora or datetime.now()).strftime('%d/%m/%Y %H:%M')}",
              f"Nota: {r.nota} de 100 ({r.acertos} de {r.total} questões certas" + (f", {r.em_branco} em branco)" if r.em_branco else ")"),
              f"Tempo: {duracao(r.segundos)} (limite da prova: {duracao(r.limite)})", AVISO_CURTO, "", "Nota por domínio:"]
    linhas += [f"- {dominio}: {acertos} de {total} ({nota})" for dominio, acertos, total, nota in r.por_dominio]
    if r.revisar:
        linhas += ["", "Revise isto:"] + [f"- {linha_de_revisao(x)}" for x in r.revisar] + [DICA_DE_ESTUDO, "", "Questões erradas:"]
    erradas = [texto_da_errada(e) for e in r.erradas]
    while limite and erradas and len("\n".join(linhas + erradas)) > limite - 100:  # 100 letras de folga para o aviso do fim
        erradas.pop()
    if len(erradas) < len(r.erradas):
        erradas.append(f"(Mais {len(r.erradas) - len(erradas)} questões erradas não couberam aqui.)")
    return "\n".join(linhas + erradas)


# --- Histórico (no banco do app, um por certificação) ---
def _chave_do_banco(cert_id):
    return f"simulado_certificacao:{cert_id}:historico"

def historico(cert_id):
    """{'provas': as últimas 10 dessa certificação, a mais antiga primeiro, 'melhor': a melhor nota de todas as provas (None se ainda não há)}. Registro estragado é ignorado."""
    _validar_id(cert_id)
    try:
        guardado = json.loads(cand_db.meta_obter(_chave_do_banco(cert_id)) or "")
    except ValueError:
        guardado = None
    guardado = guardado if isinstance(guardado, dict) else {}
    provas = [p for p in guardado["provas"] if _prova_valida(p)][-MAX_PROVAS:] if isinstance(guardado.get("provas"), list) else []
    notas = [p["nota"] for p in provas] + ([guardado["melhor"]] if _nota_valida(guardado.get("melhor")) else [])
    return {"provas": provas, "melhor": max(notas) if notas else None}

def registrar(resultado, chave=None, agora=None):
    """Guarda a prova no histórico da certificação e devolve o histórico novo. Prova toda em branco não conta (devolve None). Com `chave`, a mesma prova não entra
    duas vezes (o celular pode mandar o mesmo toque de novo)."""
    if resultado.em_branco == resultado.total:
        return None
    atual = historico(resultado.cert)
    if chave and any(p.get("chave") == chave for p in atual["provas"]):
        return atual
    prova = {"data": (agora or datetime.now()).strftime("%Y-%m-%d %H:%M"), "questoes": resultado.total, "nota": resultado.nota,
             "areas": {dominio: nota for dominio, _, _, nota in resultado.por_dominio},  # "areas": o mesmo formato do simulado técnico, para usar as mesmas funções de evolução
             **({"chave": chave} if chave else {})}
    novo = {"provas": (atual["provas"] + [prova])[-MAX_PROVAS:], "melhor": max(resultado.nota, atual["melhor"] or 0)}
    cand_db.meta_salvar(_chave_do_banco(resultado.cert), json.dumps(novo, ensure_ascii=False))
    return novo
