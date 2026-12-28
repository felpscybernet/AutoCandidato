"""Celular: Revisar meu perfil do LinkedIn. Cole o título (headline) e o texto Sobre e veja o ✔ ou ✘ de cada verificação, a nota de 0 a 100 e as tecnologias que o mercado pede e o seu
texto não cita, como na janela do PC. A conferência é feita no PC; nada é guardado, postado nem aberto no navegador. As sugestões da IA ficam só no PC."""
import modules.celular_telas as t
import modules.radar_ti as radar_ti
import modules.revisor_perfil as revisor

ID = "perfil"
TITULO = "🔍 Revisar meu perfil do LinkedIn"
RESUMO = "Cole o título e o Sobre do seu perfil do LinkedIn e veja ✔ ou ✘ em cada ponto, a nota de 0 a 100 e as tecnologias que o mercado pede e o seu texto não cita."
AJUDA = ("Cole o título (headline) e o texto Sobre do seu perfil do LinkedIn. A conferência é feita no PC: nada é guardado, postado nem aberto no navegador. "
         "As sugestões da IA ficam só no PC.")
NOTA_BOA = 70  # A mesma régua verde da janela do PC


def _mercado(resultado):
    faltam = resultado["faltam"]
    if faltam is None:
        return t.texto(f"Ainda não dá para comparar: o app precisa ter lido {radar_ti.MINIMO_DE_VAGAS} vagas de TI nos últimos {radar_ti.DIAS} dias.")
    if not faltam:
        return t.texto(f"O seu texto cita as tecnologias que mais aparecem nas {resultado['vagas']} vagas de TI lidas pelo app.")
    return t.texto(f"Nas {resultado['vagas']} vagas de TI lidas pelo app, estas aparecem muito e o seu texto não cita. Talvez valha citar, se você tem experiência com elas "
                   "(o app nunca decide isso por você):\n" + "\n".join(f"• {nome} ({porcentagem}% das vagas)" for nome, porcentagem in faltam))


def _tela(titulo="", sobre="", resultado=None, aviso=None):
    blocos = [t.texto(AJUDA), t.campo("titulo", "Título (headline)", titulo, 2), t.campo("sobre", "Sobre", sobre, 10), t.botao("🔍 Analisar", "analisar"),
              t.aviso(aviso, False) if aviso else None]
    if resultado:
        blocos.append(t.aviso(f"Nota: {resultado['nota']} de 100", resultado["nota"] >= NOTA_BOA))
        blocos += [t.texto(f"{'✔' if ok else '✘'} {nome}\n{dica}") for nome, _peso, ok, dica in resultado["itens"]]
        blocos += [t.secao("O que o mercado pede"), _mercado(resultado)]
    return t.tela(TITULO, *blocos, manter=bool(aviso or resultado))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao != "analisar":
        return _tela()
    titulo, sobre = (campos.get("titulo") or "").strip(), (campos.get("sobre") or "").strip()
    if not (titulo or sobre):
        return _tela(aviso="Cole o título e o texto Sobre do seu perfil para analisar.")
    return _tela(titulo, sobre, revisor.revisar(titulo, sobre))
