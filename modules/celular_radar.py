"""Celular: Radar de tecnologias. Conta quais tecnologias mais aparecem nas vagas de TI que o app leu e mostra se o seu currículo cita cada uma (✔ ou ✘). Ao
tocar numa que falta, vêm os links para estudar: cursos gratuitos, projeto para o portfólio e certificação."""
import modules.celular_telas as t
import modules.radar_ti as radar_ti

ID = "radar"
TITULO = "🧭 Radar de tecnologias"
RESUMO = "Quais tecnologias mais aparecem nas vagas de TI que o app leu, o que o seu currículo já cita e links para estudar o que falta."
MAX_LINHAS = 20
MAX_BOTOES = 6


def _texto_do_curriculo():
    """O texto do currículo do perfil ativo, para marcar o que você já tem; sem currículo (ou com qualquer problema) o radar mostra tudo como ✘."""
    try:
        import modules.curriculo_ia as curriculo_ia
        import modules.email_manager as email_mgr
        return curriculo_ia.obter_texto_curriculo(email_mgr._dados_perfil_ativo().get("curriculo_path")) or ""
    except Exception:
        return ""


def _tela():
    dados = radar_ti.radar(texto_do_curriculo=_texto_do_curriculo())
    if dados["cedo"]:
        return t.tela(TITULO, t.texto(radar_ti.texto_do_radar(dados)), t.botao("🔄 Atualizar", "abrir"))
    itens = dados["itens"][:MAX_LINHAS]
    tabela = t.tabela(("Tecnologia", "Vagas", "%", "Currículo"), [(i["nome"], i["quantas"], f"{i['porcentagem']}%", "✔" if i["tenho"] else "✘") for i in itens])
    faltam = [i["nome"] for i in itens if not i["tenho"]][:MAX_BOTOES]
    blocos = [t.texto(f"Nas {dados['vagas']} vagas de TI dos últimos {radar_ti.DIAS} dias, estas tecnologias mais apareceram."), tabela]
    if faltam:
        blocos += [t.texto("✘ = o seu currículo não cita. Se você sabe, ponha no currículo; se não sabe, estude as primeiras."), t.secao("Estudar uma que falta"),
                   t.opcoes(*[t.opcao(nome, "estudar", nome=nome) for nome in faltam], em_linha=True)]
    else:
        blocos.append(t.texto("O seu currículo cita as tecnologias que mais aparecem."))
    return t.tela(TITULO, *blocos, t.botao("🔄 Atualizar", "abrir"))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "estudar":
        nome = dados.get("nome")
        if nome not in radar_ti.TECNOLOGIAS:
            raise ValueError("essa tecnologia não está no radar")
        return t.tela(TITULO, t.botao("← Radar", "abrir"), t.secao(f"Estudar {nome}"), *[t.link(rotulo, url) for rotulo, url in radar_ti.trilha(nome)])
    return _tela()
