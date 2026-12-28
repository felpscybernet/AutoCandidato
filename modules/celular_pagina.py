"""A parte da página do celular que desenha as telas das funções (estilo, HTML e JavaScript): só texto pronto, sem lógica do app. A página manda o
toque para o PC (rota /f) e desenha a tela que voltar; tudo que vem do PC entra na página como texto, nunca como HTML."""

CSS = """
#funcoes{position:fixed;top:0;left:0;right:0;bottom:0;overflow:auto;background:#f4f5f7;padding:16px;z-index:5}
#funcoes .barra{display:flex;gap:8px}#funcoes .barra button{background:#475569}
#funcoes h1{font-size:20px;margin:14px 0 8px}#funcoes table{border-collapse:collapse;width:100%;font-size:14px}
#funcoes th,#funcoes td{border:1px solid #c9ccd1;padding:6px;text-align:left;vertical-align:top}#funcoes small{display:block}
@media (prefers-color-scheme: dark){#funcoes{background:#15171a;color:#e8e9eb}#funcoes th,#funcoes td{border-color:#3a3e44}}
"""

HTML = """<div id="funcoes" hidden><div class="barra"><button id="f_indice">☰ Funções</button><button id="f_fechar">✕ Fechar</button></div><div id="tela"></div></div>"""

BOTAO = """<button id="abrir_funcoes">🧰 Mais funções de TI</button>"""

JS = r"""
function el(tag, texto, estilo) {
  const e = document.createElement(tag);
  if (texto !== undefined) { e.textContent = texto; }
  if (estilo) { e.style.cssText = estilo; }
  return e;
}
async function copiarTexto(texto) {
  try { await navigator.clipboard.writeText(texto); return true; } catch (e) { /* sem HTTPS: cai no jeito antigo */ }
  const area = el("textarea", texto, "position:fixed;opacity:0");
  document.body.appendChild(area); area.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  area.remove();
  return ok;
}
function avisoDaTela(texto, ok) {
  const velho = document.getElementById("f_aviso");
  if (velho) { velho.remove(); }
  const a = el("div", texto, "padding:10px;border-radius:10px;margin:8px 0;background:" + (ok ? "#dcfce7;color:#14532d" : "#fee2e2;color:#7f1d1d"));
  a.id = "f_aviso";
  document.getElementById("tela").prepend(a);
}
async function irPara(funcao, acao, dados) {
  const campos = {}, area = document.getElementById("tela"), altura = document.getElementById("funcoes").scrollTop;
  for (const c of document.querySelectorAll("#tela [data-campo]")) { campos[c.dataset.campo] = c.value; }
  area.style.opacity = "0.5";
  try {
    const [status, t] = await chamar("/f", {funcao: funcao, acao: acao, dados: dados || {}, campos: campos});
    area.style.opacity = "1";
    if (status !== 200) { avisoDaTela(t.erro || "Não deu certo.", false); return; }
    desenharTela(funcao, t);
    document.getElementById("funcoes").scrollTop = t.manter ? altura : 0;  // Marcar uma caixinha ou ver um resultado não joga você para o topo
  } catch (e) { area.style.opacity = "1"; avisoDaTela("Sem resposta do PC.", false); }
}
function botaoDeAcao(rotulo, funcao, acao, dados) {
  const b = el("button", rotulo);
  b.onclick = () => irPara(funcao, acao, dados);
  return b;
}
function desenharBloco(funcao, b) {
  if (b.t === "texto") { return el("p", b.texto, "white-space:pre-wrap;margin:6px 0"); }
  if (b.t === "secao") { return el("h2", b.texto, "font-size:17px;margin:14px 0 4px;white-space:pre-wrap"); }
  if (b.t === "aviso") { return el("div", b.texto, "padding:10px;border-radius:10px;margin:8px 0;background:" + (b.ok ? "#dcfce7;color:#14532d" : "#fee2e2;color:#7f1d1d")); }
  if (b.t === "botao") { return botaoDeAcao(b.rotulo, b.funcao || funcao, b.acao, b.dados); }
  if (b.t === "opcoes") {
    const caixa = el("div", undefined, b.em_linha ? "display:flex;gap:8px;flex-wrap:wrap" : "");
    for (const i of b.itens) {
      const x = botaoDeAcao(i.rotulo, i.funcao || funcao, i.acao, i.dados);
      if (b.em_linha) { x.style.cssText = "flex:1 1 28%;width:auto"; }
      if (i.detalhe) { x.appendChild(el("small", i.detalhe, "font-weight:400;opacity:.9;margin-top:4px")); }
      caixa.appendChild(x);
    }
    return caixa;
  }
  if (b.t === "campo") {
    const caixa = el("div"), entrada = b.linhas > 1 ? el("textarea") : el("input");
    if (b.linhas > 1) { entrada.rows = b.linhas; }
    entrada.value = b.valor; entrada.dataset.campo = b.nome;
    caixa.appendChild(el("label", b.rotulo, "display:block;margin-top:8px;font-size:14px"));
    caixa.appendChild(entrada);
    return caixa;
  }
  if (b.t === "tabela") {
    const rolagem = el("div", undefined, "overflow-x:auto"), tabela = el("table"), cabeca = el("tr");
    for (const c of b.colunas) { cabeca.appendChild(el("th", c)); }
    tabela.appendChild(cabeca);
    for (const linha of b.linhas) {
      const tr = el("tr");
      for (const c of linha) { tr.appendChild(el("td", c)); }
      tabela.appendChild(tr);
    }
    rolagem.appendChild(tabela);
    return rolagem;
  }
  if (b.t === "marca") {
    const linha = el("label", undefined, "display:block;margin:8px 0"), caixa = el("input");
    caixa.type = "checkbox"; caixa.checked = b.marcado; caixa.style.cssText = "width:auto;margin:0 8px 0 0;padding:0";
    caixa.onchange = () => irPara(funcao, b.acao, Object.assign({}, b.dados, {marcada: caixa.checked}));
    linha.appendChild(caixa); linha.appendChild(document.createTextNode(b.rotulo));
    return linha;
  }
  if (b.t === "link") {
    const a = el("a", b.rotulo, "display:block;margin:8px 0");
    a.href = b.url; a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  }
  const copia = el("button", b.rotulo);  // copiar
  copia.onclick = async () => {
    const campo = b.campo ? document.querySelector('#tela [data-campo="' + b.campo + '"]') : null;
    avisoDaTela(await copiarTexto(campo ? campo.value : b.texto) ? "✔ Copiado" : "Não deu para copiar: segure o texto e escolha Copiar.", true);
  };
  return copia;
}
function desenharTela(funcao, t) {
  const area = document.getElementById("tela");
  area.textContent = "";
  area.appendChild(el("h1", t.titulo));
  for (const b of t.blocos) { area.appendChild(desenharBloco(funcao, b)); }
}
function fecharFuncoes() { document.getElementById("funcoes").hidden = true; }
document.getElementById("abrir_funcoes").onclick = () => {
  document.getElementById("funcoes").hidden = false;
  history.pushState({funcoes: 1}, "");  // O botão Voltar do celular fecha as funções em vez de sair do app
  irPara("", "abrir", {});
};
document.getElementById("f_indice").onclick = () => irPara("", "abrir", {});
document.getElementById("f_fechar").onclick = () => { fecharFuncoes(); if (history.state && history.state.funcoes) { history.back(); } };
window.addEventListener("popstate", fecharFuncoes);
"""
