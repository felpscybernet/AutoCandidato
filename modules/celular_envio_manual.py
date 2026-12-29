"""Celular: Envio manual. Manda o currículo para o e-mail de um recrutador em três passos: escrever, conferir (não manda nada) e enviar. Só o toque em “Sim, enviar agora”
manda, e só se nada mudou desde a conferência (um selo guarda o que foi conferido). Quem envia é a mesma função do PC, em segundo plano e com as mesmas regras: e-mail
bloqueado e quem já recebeu o currículo ficam de fora, campo sem valor ou texto incompleto barram e a pausa geral vale. É a única função do celular que manda e-mail de
verdade, por isso é mais rígida que o PC: no máximo 5 destinatários por vez, sem “enviar mesmo assim” e sem repetir quem já recebeu."""
import hashlib
import json
import os
import threading
import time

import modules.celular_telas as t
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.email_manager as email_mgr
import modules.pausa_geral as pausa_geral
import modules.profile_manager as profile_mgr
from modules.utils import executar_em_thread, extrair_emails, linha_unica, na_ui, print_log, remover_acentos

ID = "envio_manual"
TITULO = "📧 Envio manual"
RESUMO = "Mande o currículo para o e-mail de um recrutador, com conferência antes."
MAX_DESTINATARIOS = 5  # shortcut: 5 por vez no celular, o PC manda mais. Subir só se isso incomodar
MAX_MODELOS = 40  # shortcut: só 40 modelos na lista (a tela do celular cabe 80 blocos). Trocar por uma busca se alguém tiver mais
LIMITES = {"emails": 1000, "assunto": 200, "corpo": 5000}  # Em letras. O corpo cabe inteiro num bloco de texto da tela (6000): o que a tela mostra é o que sai
ROTULOS = {"emails": "E-mails dos recrutadores (separe por vírgula, espaço ou ponto e vírgula)", "assunto": "Assunto (aceita {seu_nome_completo} e {seu_primeiro_nome})",
           "corpo": "Corpo do e-mail (preenchido pelo modelo; edite à vontade)"}
ASSUNTO_PADRAO = "Candidatura para Vaga - {seu_nome_completo}"  # O mesmo do PC
ORIGEM = "Envio manual (celular)"
ESPERE = "Espere o envio terminar."
RECUSA = "Você mudou o texto depois de conferir: confira de novo."
# (trecho do que o app diz, sem acento e em minúsculas, motivo curto). O que não está aqui vira o motivo genérico: texto de exceção pode ter caminho ou endereço
MOTIVOS = (("pausa geral", "a pausa geral está ligada"), ("linha so com", "o texto está incompleto (uma linha só com '...')"),
           ("sem confirmacao", "um envio igual ficou sem confirmação: veja no PC"), ("bloqueio", "o e-mail está na lista de bloqueio"),
           ("destino invalido", "o endereço não é válido"), ("senha", "o perfil está sem uma senha de e-mail que o servidor aceite"),
           ("curriculo", "o currículo do perfil não foi encontrado"), ("nao aceitou", "o servidor não aceitou a mensagem"))
_trava = threading.Lock()  # Um envio de cada vez, e dois toques seguidos em “Sim, enviar agora” não passam juntos pela conferência
_andamento = {"rodando": False, "total": 0, "feitos": 0, "resultados": []}  # resultados: (e-mail, deu certo, motivo curto)


# --- Peças ---
def _limpa(texto):
    """Sem chave, e-mail nem telefone: para avisos, histórico e tudo que não é o endereço que a própria pessoa digitou."""
    return diagnostico.mascarar(str(texto))


def _campo(campos, nome):
    valor = campos.get(nome)
    return valor if isinstance(valor, str) else ""


def _cortar(texto, limite):
    """O texto até `limite` letras, sem deixar uma palavra (ou um endereço) pela metade no fim: um endereço cortado ainda pode ser um endereço válido, mas outro."""
    if len(texto) <= limite:
        return texto
    i = limite  # Anda para trás até um separador (espaço, quebra de linha, vírgula ou ponto e vírgula): o que vem depois dele é a palavra pela metade
    while i > 0 and not (texto[i].isspace() or texto[i] in ",;"):
        i -= 1
    return texto[:i].rstrip()


def _motivo(detalhe):
    """O motivo de uma falha em poucas palavras, só dos casos que o app conhece."""
    texto = remover_acentos(str(detalhe)).lower()
    return next((motivo for trecho, motivo in MOTIVOS if trecho in texto), "o envio não deu certo (veja o histórico de envios no PC)")


def _intervalo():
    """A pausa entre os e-mails de um lote: a mesma configuração do PC (de 0 a 120 segundos)."""
    try:
        return min(max(float(config_mgr.get_config().get("intervalo_entre_envios_seg", 5)), 0), 120)
    except (TypeError, ValueError):
        return 5


def _nomes_dos_modelos():
    modelos = email_mgr.get_email_models()
    return [n for n in email_mgr.nomes_modelos_envio() if isinstance(modelos.get(n), str)]


def _modelo_do(corpo):
    """O modelo cujo texto é exatamente este corpo (o PC grava esse nome no histórico), ou None se o texto foi editado."""
    modelos = email_mgr.get_email_models()
    return next((n for n in _nomes_dos_modelos() if modelos[n].strip() == corpo), None)


def _erro_do_perfil(dados):
    """O que impede o perfil de enviar, na regra do PC, mas sem a pasta do currículo (só o nome do arquivo)."""
    erro = email_mgr._validar_perfil(dados)
    if not erro:
        return ""
    caminho = dados.get("curriculo_path") or ""
    return _limpa((erro.replace(caminho, os.path.basename(caminho)) if caminho else erro).replace("\n", " ")) + " Resolva isso no PC."


# --- A conta: a conferência e o envio usam esta mesma ---
def _conta(p):
    erros, texto = p["erros"], p["texto"]
    fim = pausa_geral.ate()
    if fim:
        erros.append(f"A pausa geral está ligada até {fim:%d/%m às %H:%M}: nada é enviado até lá.")
    dados = email_mgr._dados_perfil_ativo()
    if (erro := _erro_do_perfil(dados)):
        erros.append(erro)
    p["validos"] = validos = extrair_emails(texto["emails"])
    if not validos:
        erros.append("Nenhum e-mail válido foi informado.")
    elif len(validos) > MAX_DESTINATARIOS:
        erros.append(f"No celular são no máximo {MAX_DESTINATARIOS} e-mails por vez (você digitou {len(validos)}). Tire alguns ou use o PC para mandar para mais.")
    else:
        p["bloqueados"] = [e for e in validos if email_mgr.esta_bloqueado(e)]
        antes = {e: email_mgr.descrever_envio_anterior(e) for e in validos if e not in p["bloqueados"]}
        p["ja_enviados"] = [(e, quando) for e, quando in antes.items() if quando]
        p["emails"] = [e for e, quando in antes.items() if not quando]
        if not p["emails"]:
            erros.append("Nada a enviar: todos os e-mails estão bloqueados ou já receberam o currículo.")
    if not texto["corpo"]:
        erros.append("O corpo do e-mail está vazio.")
    p["assunto"] = email_mgr.formatar_corpo_email_com_placeholders(texto["assunto"] or "Candidatura - {seu_primeiro_nome}", dados_perfil=dados)
    p["corpo"] = email_mgr.formatar_corpo_email_com_placeholders(texto["corpo"], dados_perfil=dados)
    if email_mgr.modelo_incompleto(p["corpo"]) or email_mgr.modelo_incompleto(p["assunto"]):
        erros.append(email_mgr.TEXTO_INCOMPLETO)
    if (faltam := email_mgr.placeholders_restantes(p["corpo"] + " " + p["assunto"])):
        erros.append(f"Falta preencher: {', '.join('{' + f + '}' for f in faltam)}. Troque pelo que é certo e confira de novo.")
    if len(p["corpo"]) > LIMITES["corpo"]:
        erros.append("O texto ficou grande demais depois de preencher os campos: encurte.")
    p["perfil"], p["curriculo"] = dados.get("_nome_perfil", ""), os.path.basename(dados.get("curriculo_path") or "") or "currículo do perfil"
    p["modelo"], p["perfil_dados"] = _modelo_do(texto["corpo"]) or "Personalizado (celular)", dados
    resumo = json.dumps([p["perfil"], p["curriculo"], p["emails"], p["assunto"], p["corpo"]], ensure_ascii=False)
    p["selo"] = hashlib.sha256(resumo.encode("utf-8")).hexdigest()[:16]


def _preparar(campos):
    """Tudo o que o envio precisa, calculado do zero a partir do que está nos campos: o envio nunca confia na tela anterior. Não manda nada.
    Qualquer problema vira um texto em `erros` (e com erro não há botão de enviar). `perfil_dados` leva a senha: só o envio pode usar, a tela nunca."""
    bruto = {"emails": _campo(campos, "emails"), "assunto": linha_unica(_campo(campos, "assunto")), "corpo": _campo(campos, "corpo").strip()}
    p = {"texto": {nome: _cortar(valor, LIMITES[nome]) for nome, valor in bruto.items()}, "erros": [], "validos": [], "bloqueados": [], "ja_enviados": [],
         "emails": [], "assunto": "", "corpo": "", "perfil": "", "curriculo": "", "modelo": "", "selo": "", "perfil_dados": None,
         "avisos": [f"O campo “{ROTULOS[nome].split(' (')[0]}” passou de {LIMITES[nome]} letras e foi cortado: confira o que ficou." for nome, valor in bruto.items() if len(valor) > LIMITES[nome]]}
    try:
        _conta(p)
    except Exception as e:  # Sem conferir tudo não há o que mandar: o envio fica barrado
        print_log(f"Celular: não consegui conferir o envio manual ({e.__class__.__name__}).")
        p["erros"].append(f"Não consegui conferir tudo agora ({e.__class__.__name__}). Nada foi enviado: tente de novo.")
    return p


# --- Telas ---
def _situacao():
    """Os avisos de cima da tela: o perfil que vai mandar (só o nome) e a pausa geral."""
    try:
        fim = pausa_geral.ate()
        return [t.aviso(f"Perfil ativo: {_limpa(profile_mgr.get_active_profile_name()) or 'nenhum'} (o currículo desse perfil vai em anexo)."),
                t.aviso(f"Pausa geral ligada até {fim:%d/%m às %H:%M}: nada é enviado até lá.", False) if fim else None]
    except Exception as e:  # Banco ocupado: a tela abre do mesmo jeito
        return [t.aviso(f"Não consegui ler a pausa geral agora ({e.__class__.__name__}).", False)]


def _escrever(texto, manter=False):
    """Passo 1: os campos (com o que a pessoa já digitou), a lista de modelos e o botão de conferir."""
    atual = _modelo_do(texto["corpo"].strip())
    itens = [t.opcao(("✔ " if nome == atual else "") + nome, "modelo", i=i) for i, nome in enumerate(_nomes_dos_modelos()[:MAX_MODELOS])]
    with _trava:
        ultimo = bool(_andamento["resultados"])
    return t.tela(TITULO, *_situacao(),
                  t.texto("Escreva para quem vai o currículo. Nada é enviado nesta tela: primeiro vem a conferência, e só o toque em “Sim, enviar agora” manda."),
                  t.campo("emails", ROTULOS["emails"], texto["emails"], 2), t.campo("assunto", ROTULOS["assunto"], texto["assunto"]),
                  t.secao("Modelo de e-mail"), t.texto("Tocar num modelo troca só o texto do e-mail: os e-mails e o assunto ficam como estão."),
                  t.opcoes(*itens, em_linha=True) if itens else t.texto("Nenhum modelo cadastrado: escreva o texto abaixo."),
                  t.campo("corpo", ROTULOS["corpo"], texto["corpo"], 10), t.botao("🔎 Conferir antes de enviar", "conferir"),
                  t.botao("📋 Ver o último envio", "estado") if ultimo else None, manter=manter)


def _conferir_tela(p, aviso=None):
    """Passo 2: o que vai sair, com os endereços inteiros (é o que a pessoa precisa conferir). Só há botão de enviar se não houve nenhum erro."""
    pode, texto = not p["erros"], p["texto"]
    fora = []
    if p["bloqueados"]:
        fora.append("Ficam de fora (estão na lista de bloqueio do app):\n" + "\n".join(f"• {e}" for e in p["bloqueados"]))
    if p["ja_enviados"]:
        fora.append("Ficam de fora (já receberam o currículo antes; para mandar de novo, use o PC):\n" + "\n".join(f"• {e} — {_limpa(quando)}" for e, quando in p["ja_enviados"]))
    return t.tela(TITULO, aviso, *[t.aviso(e, False) for e in p["erros"] + p["avisos"]], t.secao("Confira antes de enviar"),
                  t.texto("Nada foi enviado ainda: só o toque em “Sim, enviar agora” manda." if pode else "Nada foi enviado. Corrija o que está em vermelho e confira de novo."),
                  t.texto(f"Perfil: {_limpa(p['perfil']) or 'nenhum'} · Currículo em anexo: {p['curriculo']}\nE-mails válidos: {len(p['validos'])}"),
                  t.secao(f"Para quem vai ({len(p['emails'])})"), t.texto("\n".join(p["emails"]) or "—"), *[t.texto(f) for f in fora],
                  t.secao("Assunto"), t.texto(p["assunto"] or "—"), t.secao("Texto do e-mail"), t.texto(p["corpo"] or "—"),
                  t.botao("✅ Sim, enviar agora", "enviar", selo=p["selo"]) if pode else None, t.botao("← Voltar e editar", "escrever"),
                  t.secao("O que você escreveu"), t.texto("Se mudar algo aqui, o envio é recusado: toque em Conferir de novo."),
                  t.campo("emails", ROTULOS["emails"], texto["emails"], 2), t.campo("assunto", ROTULOS["assunto"], texto["assunto"]),
                  t.campo("corpo", ROTULOS["corpo"], texto["corpo"], 4), t.botao("🔎 Conferir de novo", "conferir"))


def _estado_tela(aviso=None):
    """Passo 3: o andamento ("Enviando 1 de 3...") ou o resultado ("Enviados: N. Não enviados: M"), com o motivo curto de cada falha."""
    with _trava:
        a = {**_andamento, "resultados": list(_andamento["resultados"])}
    falhas = sum(1 for _, ok, _ in a["resultados"] if not ok)
    if a["rodando"]:
        topo, botao = t.aviso(f"Enviando {min(a['feitos'] + 1, a['total'])} de {a['total']}..."), t.botao("🔄 Atualizar", "estado")
    elif a["resultados"]:
        topo, botao = t.aviso(f"Enviados: {len(a['resultados']) - falhas}. Não enviados: {falhas}.", not falhas), t.botao("✏ Novo e-mail", "abrir")
    else:
        topo, botao = t.aviso("Ainda não mandei nenhum e-mail por aqui."), t.botao("✏ Novo e-mail", "abrir")
    linhas = [("✔ " if ok else "✘ ") + e + ("" if ok else f" — {motivo}") for e, ok, motivo in a["resultados"]]
    return t.tela(TITULO, aviso, topo, t.texto("\n".join(linhas)) if linhas else None, botao, manter=a["rodando"])


# --- O envio, em segundo plano ---
def _trabalho(p, intervalo):
    """Uma conexão para o lote inteiro, a mesma função de envio do PC e a pausa entre um e outro (o Gmail não marca como spam). Um com defeito não derruba os outros."""
    dados, emails, smtp = p["perfil_dados"], p["emails"], None
    try:
        smtp = email_mgr._abrir_smtp(dados)
    except Exception as e:  # Sem a conexão única, cada envio abre a sua
        print_log(f"Celular: não consegui abrir a conexão do e-mail ({e.__class__.__name__}).")
    try:
        for i, email in enumerate(emails, 1):
            try:
                ok, detalhe = email_mgr.enviar_email_core(email, p["assunto"], p["corpo"], p["modelo"], dados, smtp=smtp, info_vaga={"origem": ORIGEM})
            except Exception as e:
                print_log(f"Celular: um envio manual falhou por defeito ({e.__class__.__name__}).")
                ok, detalhe = False, ""
            with _trava:
                _andamento["resultados"].append((email, bool(ok), "" if ok else _motivo(detalhe)))
                _andamento["feitos"] = i
            if not ok:
                smtp = None  # A conexão pode ter caído: o próximo abre outra
            if i < len(emails):
                time.sleep(intervalo)
    finally:
        try:
            with _trava:
                enviados = sum(1 for _, ok, _ in _andamento["resultados"] if ok)
            print_log(f"Celular: o envio manual terminou: {enviados} enviado(s) e {len(emails) - enviados} não enviado(s).")
            na_ui(email_mgr._notificar_alteracao)  # O histórico e o funil do PC se atualizam, como no envio manual de lá
        except Exception as e:
            print_log(f"Celular: o PC não atualizou o histórico ({e.__class__.__name__}).")
        finally:
            with _trava:
                _andamento["rodando"] = False  # Por último: quem vê "terminou" já encontra tudo anotado


def _enviar(dados, campos):
    """Passo 3: confere TUDO de novo (a tela anterior pode estar velha) e compara o selo; só então manda. Tudo dentro da trava: dois toques seguidos não passam juntos."""
    with _trava:
        ocupado = _andamento["rodando"]
        if not ocupado:
            p = _preparar(campos)
            vai = not p["erros"] and dados.get("selo") == p["selo"]
            if vai:
                _andamento.update(rodando=True, total=len(p["emails"]), feitos=0, resultados=[])
                print_log(f"Celular: o envio manual começou ({len(p['emails'])} e-mail(s), perfil “{_limpa(p['perfil'])}”).")
                try:
                    executar_em_thread(_trabalho, p, _intervalo())
                except Exception:
                    _andamento["rodando"] = False  # Sem fio para trabalhar nada saiu: a trava não pode ficar presa
                    raise
    if ocupado:
        return _estado_tela(t.aviso(ESPERE, False))
    return _estado_tela() if vai else _conferir_tela(p, None if p["erros"] else t.aviso(RECUSA, False))


def _conferir(campos):
    with _trava:
        ocupado = _andamento["rodando"]
    return _estado_tela(t.aviso(ESPERE, False)) if ocupado else _conferir_tela(_preparar(campos))


def _modelo(dados, campos):
    """Troca só o corpo pelo texto do modelo: o que foi digitado nos outros campos volta como estava."""
    nomes = _nomes_dos_modelos()
    i = t.inteiro(dados.get("i"), 0, MAX_MODELOS - 1, "modelo")
    if i >= len(nomes):
        raise ValueError("esse modelo não existe mais")
    return _escrever({"emails": _campo(campos, "emails"), "assunto": _campo(campos, "assunto"), "corpo": email_mgr.get_email_models()[nomes[i]]}, manter=True)


def abrir():
    with _trava:
        rodando = _andamento["rodando"]
    if rodando:
        return _estado_tela()
    nomes, padrao = _nomes_dos_modelos(), config_mgr.get_config().get("modelo_email_padrao", "Modelo Padrão")  # Começa com o modelo padrão, como o PC
    escolhido = padrao if padrao in nomes else (nomes[0] if nomes else None)
    return _escrever({"emails": "", "assunto": ASSUNTO_PADRAO, "corpo": email_mgr.get_email_models()[escolhido] if escolhido else ""})


def agir(acao, dados, campos):
    if acao == "escrever":
        return _escrever({nome: _campo(campos, nome) for nome in LIMITES})
    if acao == "modelo":
        return _modelo(dados, campos)
    if acao == "conferir":
        return _conferir(campos)
    if acao == "enviar":
        return _enviar(dados, campos)
    if acao == "estado":
        return _estado_tela()
    raise ValueError("essa ação não existe")
