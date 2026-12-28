"""Celular: Salários e benefícios. As vagas abertas com salário escrito no anúncio, do maior para o menor, com o líquido estimado de uma oferta CLT e os benefícios
que o anúncio cita. Sem salário no anúncio fica no fim: 'a combinar' não é zero. Mesmos números e avisos da janela do PC."""
import modules.celular_telas as t
import modules.condicoes_vaga as condicoes_vaga
import modules.inteligencia_salarial as salarial
import modules.candidaturas as cand_db
import modules.salario_liquido as liquido
import modules.vagas_whatsapp as vagas

ID = "beneficios"
TITULO = "💰 Salários e benefícios"
RESUMO = "As vagas abertas com o salário escrito no anúncio, do maior para o menor, com o líquido estimado e os benefícios."
MAX_LINHAS = 40


def _linha(vaga, condicoes):
    valor, modalidade = salarial.valor_mensal(condicoes.get("salario"))
    estimativa = liquido.estimar(valor, liquido.tipo_de_contrato(condicoes.get("contrato")) or liquido.CLT) if modalidade == salarial.MENSAL else {"incompleto": ""}
    return (vaga["cargo"] or "—", vaga["empresa"] or "—", condicoes.get("salario") or condicoes_vaga.NAO_INFORMADO,
            "—" if "incompleto" in estimativa else f"~{liquido.reais(estimativa['liquido'])}", condicoes.get("contrato") or "—",
            ", ".join(condicoes.get("beneficios") or []) or "—")


def _tela():
    estatisticas = salarial.estatisticas(cand_db.vagas_recentes(salarial.DIAS, limite=5000))
    achadas = vagas.vagas_por_salario()
    blocos = [t.texto(salarial.texto_das_estatisticas(estatisticas))]
    if achadas:
        nota = f"{len(achadas)} vaga(s) aberta(s)" + (f" (mostro as {MAX_LINHAS} primeiras)." if len(achadas) > MAX_LINHAS else ".")
        blocos += [t.texto(nota), t.tabela(("Vaga", "Empresa", "Salário", "Líquido (estimado)", "Contrato", "Benefícios"), [_linha(*par) for par in achadas[:MAX_LINHAS]])]
    else:
        blocos.append(t.texto("Nenhuma vaga aberta agora."))
    blocos.append(t.texto("Só o que está escrito nos anúncios. O valor dos vales quase nunca aparece, então o app não soma um total. "
                          f"O líquido supõe CLT quando o anúncio não diz. {liquido.AVISO}"))
    return t.tela(TITULO, *blocos, t.botao("🔄 Atualizar", "abrir"))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    return _tela()
