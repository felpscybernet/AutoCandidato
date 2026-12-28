"""Celular: Primeiros 90 dias no emprego. Escolha o cargo e, se já souber, a data de início; veja em que fase você está, marque o que já fez em cada
fase (dias 1 a 30, 31 a 60 e 61 a 90), acrescente itens seus e copie a resposta de entrevista, o plano em lista para o gestor e as perguntas da
primeira semana. O trabalho é o mesmo da janela do PC (plano_90_dias): o celular só mostra e manda o toque."""
import modules.celular_telas as t
import modules.plano_90_dias as plano90

ID = "plano90"
TITULO = "🌱 Primeiros 90 dias no emprego"
RESUMO = "Plano de 30-60-90 dias para o seu cargo de TI: caixinhas, itens seus, a fase de hoje pela data de início e a resposta de entrevista pronta para copiar."


def _data_para_escrever():
    data = plano90.inicio()
    return f"{data:%d/%m/%Y}" if data else ""


def _inicio(aviso=None, digitado=None):
    cargo, sit = plano90.cargo_atual(), plano90.situacao(plano90.inicio())
    opcoes_das_fases = []
    for fase, linhas, quando in zip(plano90.FASES, plano90.plano(cargo.id), sit["fases"]):
        feitos, total = plano90.contagem(linhas)
        opcoes_das_fases.append(t.opcao(("▶ " if sit["fase"] == fase.numero else "") + f"Dias {fase.primeiro} a {fase.ultimo}: {fase.nome.lower()}", "fase",
                                        f"{feitos} de {total} feitos" + (f" · {quando['texto']}" if quando["texto"] else ""), f=fase.numero))
    return t.tela(TITULO, aviso, t.texto("Escolha o cargo, diga quando o emprego começa (se já souber) e marque o que for fazendo. Tudo fica no PC."),
                  t.secao("Cargo"), t.opcoes(*[t.opcao(("✔ " if c.id == cargo.id else "") + c.nome, "cargo", c.resumo, c=c.id) for c in plano90.CARGOS]),
                  t.secao("Quando o emprego começa (opcional)"), t.campo("inicio", "Data de início (dd/mm/aaaa)", _data_para_escrever() if digitado is None else digitado),
                  t.botao("💾 Guardar a data", "data"), t.texto(sit["texto"]),
                  t.secao("As três fases"), t.opcoes(*opcoes_das_fases),
                  t.secao("Para levar"), t.copiar("🎤 Copiar como resposta de entrevista", plano90.texto_entrevista(cargo.id)),
                  t.copiar("📋 Copiar o plano em lista", plano90.texto_lista(cargo.id)),
                  t.opcoes(t.opcao("❓ Perguntas para o gestor na primeira semana", "perguntas")), manter=bool(aviso))


def _fase(numero, aviso=None, digitado="", manter=False):
    cargo, sit = plano90.cargo_atual(), plano90.situacao(plano90.inicio())
    fase, linhas = plano90.FASES[numero - 1], plano90.plano(cargo.id)[numero - 1]
    feitos, total = plano90.contagem(linhas)
    quando = sit["fases"][numero - 1]["texto"]
    blocos = [t.botao("← Plano", "abrir"), t.secao(f"Dias {fase.primeiro} a {fase.ultimo}: {fase.nome.lower()}"),
              t.texto(f"{cargo.nome}: {feitos} de {total} feitos." + (f" Esta fase: {quando}." if quando else ""))]
    for l in linhas:
        sufixo = "  (seu)" if l.proprio else ""
        limite = t.MAX_ROTULO - len(sufixo)
        longo = len(l.texto) > limite
        blocos.append(t.marca((l.texto[:limite - 1] + "…" if longo else l.texto) + sufixo, l.feito, "marcar", id=l.id))
        if longo:
            blocos.append(t.texto(l.texto))
        if l.proprio:
            blocos.append(t.opcoes(t.opcao("✕ Tirar o item acima", "tirar", id=l.id)))
    if sum(l.proprio for l in linhas) >= plano90.MAX_PROPRIOS:
        blocos.append(t.texto(f"Você já tem {plano90.MAX_PROPRIOS} itens seus nesta fase. Tire um (✕) para acrescentar outro."))
    else:
        blocos += [t.campo("novo", "Um item seu: comece com um verbo, até 140 letras", digitado, linhas=2), t.botao("➕ Acrescentar", "novo", f=numero)]
    vizinhas = [t.opcao(f"{'←' if n < numero else ''} Dias {plano90.FASES[n - 1].primeiro} a {plano90.FASES[n - 1].ultimo} {'→' if n > numero else ''}".strip(), "fase", f=n)
                for n in (numero - 1, numero + 1) if 1 <= n <= len(plano90.FASES)]
    return t.tela(TITULO, aviso, *blocos, t.opcoes(*vizinhas, em_linha=True), manter=manter)


def _perguntas():
    return t.tela(TITULO, t.botao("← Plano", "abrir"), t.secao("Perguntas para o gestor na primeira semana"),
                  *[t.texto(f"{n}. {p}") for n, p in enumerate(plano90.PERGUNTAS_AO_GESTOR, 1)], t.copiar("📋 Copiar as perguntas", plano90.texto_perguntas()))


def abrir():
    return _inicio()


def agir(acao, dados, campos):
    try:
        if acao == "cargo":
            plano90.escolher_cargo(dados.get("c"))  # Cargo que não existe: ValueError
            return _inicio()
        if acao == "data":
            data = plano90.salvar_inicio(campos.get("inicio", ""))
            return _inicio(t.aviso("✔ Data guardada." if data else "Data tirada: o plano continua valendo, sem a conta dos dias."))
        if acao == "fase":
            return _fase(t.inteiro(dados.get("f"), 1, len(plano90.FASES), "fase"))
        if acao == "marcar":
            return _fase(plano90.marcar(dados.get("id"), dados.get("marcada") is True).fase, manter=True)  # Item que não existe: ValueError, nada é gravado
        if acao == "tirar":
            return _fase(plano90.tirar(dados.get("id")).fase, manter=True)
        if acao == "novo":
            numero, texto = t.inteiro(dados.get("f"), 1, len(plano90.FASES), "fase"), campos.get("novo", "")
            try:
                plano90.acrescentar(numero, texto)
            except plano90.ErroPlano as erro:  # Erro de digitação: a mesma fase, com o aviso em vermelho e o que você escreveu
                return _fase(numero, t.aviso(str(erro), False), texto, manter=True)
            return _fase(numero, manter=True)
        if acao == "perguntas":
            return _perguntas()
    except plano90.ErroPlano as erro:  # Só a data chega aqui
        return _inicio(t.aviso(str(erro), False), campos.get("inicio", ""))
    return _inicio()
