"""Celular: Minha busca. O resumo da semana e do mês (metas, saúde do funil, o que o mercado do DF está pedindo) e três botões de copiar: o texto do post da
semana, o Raio-X das vagas (só números, sem empresa, recrutador ou contato) e a mensagem para indicar o app a um amigo. É o mesmo texto da janela do PC."""
import modules.celular_telas as t
import modules.painel_da_busca as painel

ID = "minha_busca"
TITULO = "📈 Minha busca"
RESUMO = "O resumo da sua semana e do mercado, e botões para copiar o texto do post, o Raio-X das vagas e a mensagem para indicar o app."


def _tela():
    blocos = [t.copiar("📋 Copiar o texto do post da semana", painel.texto_do_post()), t.copiar("📊 Copiar o Raio-X das vagas", painel.texto_do_raio_x()),
              t.copiar("📣 Copiar a mensagem para indicar o app", painel.TEXTO_PARA_INDICAR)]
    for trecho in painel.resumo().split("\n\n"):
        titulo, _, corpo = trecho.partition("\n")
        blocos.append(t.secao(titulo.capitalize()))
        if corpo.strip():
            blocos.append(t.texto(corpo))
    blocos.append(t.botao("🔄 Atualizar", "abrir"))
    return t.tela(TITULO, *blocos)


def abrir():
    return _tela()


def agir(acao, dados, campos):
    return _tela()
