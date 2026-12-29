"""A página do celular por dentro (estilo, HTML e JavaScript): só texto pronto, sem lógica do app. Ela imita o app do PC: barra lateral com as mesmas páginas (o menu ☰),
barra de baixo com as quatro mais usadas, as mesmas cores (claro, escuro ou do sistema) e um Início de cartões. As funções são telas desenhadas a partir do que o PC manda
(rota /f); tudo que vem do PC entra na página como texto, nunca como HTML. O menu e a lista de funções que abriram entram no lugar de %MENU% quando a página é pedida."""

CSS = """
:root{--fundo:#EBEBEB;--painel:#FFFFFF;--barra:#E9ECEF;--ativo:#D3E3F8;--borda:#D1D5DB;--texto:#1F2937;--suave:#6B7280;--azul:#3B8ED0;--azul2:#36719F;--realce:#2563EB;
--ok:#15803D;--erro:#B91C1C;--aviso:#B45309;--campo:#FFFFFF;--ok_fundo:#DCFCE7;--erro_fundo:#FEE2E2;color-scheme:light}
@media (prefers-color-scheme: dark){:root:not([data-tema="claro"]){--fundo:#242424;--painel:#2B2B2B;--barra:#1C1C1C;--ativo:#27384D;--borda:#3A3A3A;--texto:#E5E7EB;
--suave:#9CA3AF;--azul:#1F6AA5;--azul2:#144870;--realce:#60A5FA;--ok:#4ADE80;--erro:#F87171;--aviso:#FBBF24;--campo:#1F1F1F;--ok_fundo:#14301F;--erro_fundo:#3A1A1A;color-scheme:dark}}
:root[data-tema="escuro"]{--fundo:#242424;--painel:#2B2B2B;--barra:#1C1C1C;--ativo:#27384D;--borda:#3A3A3A;--texto:#E5E7EB;--suave:#9CA3AF;--azul:#1F6AA5;--azul2:#144870;
--realce:#60A5FA;--ok:#4ADE80;--erro:#F87171;--aviso:#FBBF24;--campo:#1F1F1F;--ok_fundo:#14301F;--erro_fundo:#3A1A1A;color-scheme:dark}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}[hidden]{display:none!important}button,a,input,textarea,select{touch-action:manipulation}
body{margin:0;background:var(--fundo);color:var(--texto);font:16px/1.4 system-ui,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%}
h1{font-size:22px;margin:0 0 10px}a{color:var(--realce)}button,input,textarea{font:inherit;color:inherit}
button{display:block;width:100%;margin:5px 0;padding:12px 14px;border:0;border-radius:8px;background:var(--azul);color:#fff;font-weight:600;cursor:pointer}
button:active{background:var(--azul2)}button:disabled{opacity:.5}
button.sec{background:transparent;color:var(--texto);border:1px solid var(--borda)}button.perigo{background:#B91C1C}button.bom{background:#15803D}
input,textarea{display:block;width:100%;margin:5px 0;padding:12px;background:var(--campo);border:1px solid var(--borda);border-radius:8px}textarea{resize:vertical}
input[type=checkbox]{width:22px;height:22px;margin:0 10px 0 0;padding:0;accent-color:var(--azul);flex:none}
#topo{position:fixed;top:0;left:0;right:0;height:52px;display:flex;align-items:center;gap:4px;padding:0 6px;background:var(--barra);border-bottom:1px solid var(--borda);z-index:20}
#topo button{width:44px;height:44px;margin:0;padding:0;background:transparent;color:var(--texto);font-size:22px}
#titulo_pg{flex:1;padding:0 4px;font-size:18px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#conteudo{max-width:720px;margin:0 auto;padding:62px 12px 80px}
#abas{position:fixed;left:0;right:0;bottom:0;display:flex;background:var(--barra);border-top:1px solid var(--borda);z-index:20;padding-bottom:env(safe-area-inset-bottom)}
#abas button{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;margin:0;padding:7px 2px;border-radius:0;background:transparent;color:var(--suave);font-size:11px}
body.digitando #abas{display:none}
#abas button.ativo{color:var(--realce)}.icone_aba{font-size:20px;line-height:1}
#vel{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:30}
#gaveta{position:fixed;top:0;bottom:0;left:0;width:min(82vw,300px);display:flex;flex-direction:column;background:var(--barra);border-right:1px solid var(--borda);z-index:40;
transform:translateX(-102%);transition:transform .18s}#gaveta.aberta{transform:none}
#gaveta .logo{padding:22px 20px 0;font-size:22px;font-weight:700}#gaveta .sub{padding:0 20px 14px;font-size:12px;color:var(--suave)}
#itens_menu{flex:1;overflow-y:auto}.item_menu{width:calc(100% - 20px);margin:1px 10px;padding:11px 12px;text-align:left;background:transparent;color:var(--texto);font-weight:500;font-size:15px}
.item_menu.ativo{background:var(--ativo)}.rodape_menu{padding:10px 16px 18px;border-top:1px solid var(--borda)}.rodape_menu .rotulo{font-size:12px;color:var(--suave);margin-bottom:4px}
.segmentos{display:flex;border:1px solid var(--borda);border-radius:8px;overflow:hidden}.segmentos button{flex:1;margin:0;padding:8px;border-radius:0;background:transparent;color:var(--texto);font-size:13px}
.segmentos button.ativo{background:var(--azul);color:#fff}
.cartao{margin:10px 0;padding:12px 14px;background:var(--painel);border:1px solid var(--borda);border-radius:12px}
.cartao h2{margin:0 0 8px;font-size:14px;font-weight:600;color:var(--suave)}.suave{color:var(--suave)}.pequeno{font-size:13px}.linha{padding:3px 0}
.numeros{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}
.numero{margin:0;padding:12px;text-align:left;background:var(--painel);color:var(--texto);border:1px solid var(--borda);border-radius:12px}
.numero b{display:block;font-size:28px;line-height:1.1}.numero span{font-size:13px;font-weight:500;color:var(--suave)}
.linha_estado{display:flex;align-items:center;padding:4px 0;font-size:14px}.ponto{flex:none;width:10px;height:10px;margin-right:10px;border-radius:50%;background:var(--suave)}
.ponto.p_ok{background:var(--ok)}.ponto.p_aviso{background:var(--aviso)}.ponto.p_erro{background:var(--erro)}
.duas,.grade{display:grid;grid-template-columns:1fr 1fr;gap:8px}.duas button,.grade button{margin:0;font-size:14px}
.barra_prog{height:8px;margin:6px 0 10px;border-radius:4px;background:var(--borda);overflow:hidden}.barra_prog div{height:100%;background:var(--ok)}
details{margin:6px 0}summary{padding:6px 0;font-weight:600}.tarefa{display:flex;align-items:center;margin:6px 0}
.texto{margin:8px 0;white-space:pre-wrap}.secao{margin:18px 0 6px;font-size:17px;white-space:pre-wrap}
.aviso{margin:8px 0;padding:10px 12px;border-left:4px solid;border-radius:10px;white-space:pre-wrap}.aviso.ok{background:var(--ok_fundo);border-color:var(--ok)}
.aviso.erro{background:var(--erro_fundo);border-color:var(--erro)}
.opcoes{margin:6px 0}.linha_opcao{position:relative;margin:6px 0;padding:12px 34px 12px 14px;text-align:left;background:var(--painel);color:var(--texto);border:1px solid var(--borda)}
.linha_opcao::after{content:"›";position:absolute;right:14px;top:50%;transform:translateY(-50%);font-size:22px;color:var(--suave)}
.linha_opcao small,.chip small{display:block;margin-top:3px;font-size:13px;font-weight:400;color:var(--suave)}
.indice .linha_opcao small{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.em_linha{display:flex;flex-wrap:wrap;gap:8px}.chip{flex:1 1 28%;width:auto;margin:0;padding:9px 10px;font-size:14px}
.rolagem{margin:8px 0;overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:6px;border:1px solid var(--borda);text-align:left;vertical-align:top}th{background:var(--barra)}
label.rotulo{display:block;margin-top:10px;font-size:14px;color:var(--suave)}label.marca{display:flex;align-items:center;margin:8px 0;padding:6px 0}
a.botao_link{display:block;margin:8px 0;padding:12px 14px;text-align:center;font-weight:600;text-decoration:none;color:var(--texto);border:1px solid var(--borda);border-radius:8px}
#toast{position:fixed;left:12px;right:12px;bottom:76px;padding:12px;background:var(--painel);border:1px solid var(--borda);border-left:4px solid var(--azul);border-radius:10px;
z-index:50;white-space:pre-wrap;box-shadow:0 4px 14px rgba(0,0,0,.3)}#saida{margin-top:10px;white-space:pre-wrap}
.entrar{max-width:420px;margin:10vh auto 0;padding:0 16px}.erro_texto{margin-top:8px;color:var(--erro)}
"""

HTML = """<header id="topo"><button id="b_menu" aria-label="Abrir o menu">☰</button><button id="b_voltar" aria-label="Voltar" hidden>←</button>
<div id="titulo_pg">🏠 Início</div><button id="b_busca" aria-label="Procurar função">🔎</button></header>
<div id="vel" hidden></div>
<nav id="gaveta" aria-label="Menu"><div class="logo">AutoCandidato</div><div class="sub" id="versao_app">no celular, como no PC</div><div id="itens_menu"></div>
<div class="rodape_menu"><div class="rotulo">Tema</div><div id="seletor_tema" class="segmentos"></div></div></nav>
<main id="conteudo">
<section id="pg_inicio">%APP%
<div class="cartao"><h2>⚙️ Estado do app</h2><div id="estado" style="white-space:pre-wrap">...</div>
<div class="duas"><button id="botao_parar" class="perigo">⛔ Parar tudo por 12 horas</button><button id="botao_retomar" class="bom">▶️ Retomar tudo</button></div></div>
<div id="resumo">...</div>
<div class="cartao"><h2>📅 Estudo da semana</h2><div id="estudo_hoje" class="linha"></div><div id="estudo">...</div></div>
<div class="cartao"><h2>⚡ Atalhos</h2><div id="atalhos" class="grade"></div></div>
<p id="baixar_app" class="suave pequeno"><a href="/AutoCandidato.apk">📥 Baixar o app Android</a> (um ícone só para esta página)</p></section>
<section id="pg_vaga" hidden><div class="cartao"><h2>🔎 Analisar vaga</h2>
<p>Cole o texto da vaga ou escolha a foto do cartaz. A vaga segue as mesmas regras das vagas da Rainha.</p>
<textarea id="texto" rows="7" placeholder="Texto da vaga (opcional se tiver foto)"></textarea>
<input id="foto" type="file" accept="image/*"><button id="botao_mandar">Mandar para o PC</button><div id="saida"></div></div></section>
<section id="pg_funcao" hidden><div id="tela"></div></section></main>
<footer id="abas"></footer>"""

JS = r"""
const MENU = %MENU%, PAGINAS = MENU.paginas, FUNCOES = MENU.funcoes;
const ABAS = [["inicio", "🏠", "Início"], ["novas", "✨", "Funções"], ["candidaturas", "📊", "Candidaturas"], ["vaga", "🔎", "Vaga"], ["menu", "☰", "Menu"]];
const ATALHOS = [["vagas", "📑 Vagas para revisar"], ["pendencias", "📬 Pendências"], ["agenda", "🕒 Agenda"], ["fazer_hoje", "✅ O que fazer hoje"],
                 ["minha_busca", "📈 Minha busca"], ["painel", "📊 Painel do robô"]];
const SECOES = ["pg_inicio", "pg_vaga", "pg_funcao"];
const botoesDoMenu = {}, botoesDasAbas = {};
let atual = {chave: "inicio", funcao: null};

function el(tag, texto, classe) {
  const e = document.createElement(tag);
  if (texto !== undefined) { e.textContent = texto; }
  if (classe) { e.className = classe; }
  return e;
}
function limpo(texto) { return String(texto).replace(/\s+/g, " ").trim(); }
async function chamar(caminho, corpo) {
  const resposta = await fetch(caminho, {method: "POST", headers: {"Content-Type": "application/json", "X-AutoCandidato": "1"},
                                         body: JSON.stringify(corpo), credentials: "same-origin"});
  return [resposta.status, await resposta.json()];
}
function dizer(texto) {  // Um aviso curto no pé da tela que some sozinho
  const caixa = document.getElementById("toast");
  caixa.textContent = texto; caixa.hidden = false;
  clearTimeout(dizer.espera);
  dizer.espera = setTimeout(() => { caixa.hidden = true; }, 6000);
}
async function copiarTexto(texto) {
  try { await navigator.clipboard.writeText(texto); return true; } catch (e) { /* sem HTTPS: cai no jeito antigo */ }
  const area = el("textarea", texto, "");
  area.style.cssText = "position:fixed;opacity:0";
  document.body.appendChild(area); area.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  area.remove();
  return ok;
}

// --- Tema (Sistema, Claro ou Escuro, como no PC) ---
function aplicarTema(valor, guardar) {
  const raiz = document.documentElement;
  if (valor) { raiz.dataset.tema = valor; } else { delete raiz.dataset.tema; }
  if (guardar) { try { localStorage.setItem("tema", valor); } catch (e) { /* sem armazenamento: vale até recarregar */ } }
  for (const b of document.getElementById("seletor_tema").children) { b.classList.toggle("ativo", b.dataset.tema === valor); }
}

// --- Menu, barra de baixo e navegação (o botão Voltar do celular volta de tela em tela) ---
function marcarAtivo(chave) {
  for (const c in botoesDoMenu) { botoesDoMenu[c].classList.toggle("ativo", c === chave); }
  for (const c in botoesDasAbas) { botoesDasAbas[c].classList.toggle("ativo", c === chave); }
}
function chaveDaFuncao(funcao) { const p = PAGINAS.find(x => x.funcao === funcao); return p ? p.chave : "novas"; }
function mostrarSecao(id) { for (const s of SECOES) { document.getElementById(s).hidden = s !== id; } }
function titular(texto, voltar) {
  document.getElementById("titulo_pg").textContent = texto;
  document.getElementById("b_voltar").hidden = !voltar;
  document.getElementById("b_menu").hidden = voltar;
}
function empurrar(estado) {
  const velho = history.state;
  if (!velho || velho.chave !== estado.chave || velho.funcao !== estado.funcao) { history.pushState(estado, ""); }
}
function abrirGaveta() { document.getElementById("gaveta").classList.add("aberta"); document.getElementById("vel").hidden = false; }
function fecharGaveta() { document.getElementById("gaveta").classList.remove("aberta"); document.getElementById("vel").hidden = true; }
function abrirPagina(chave, semHistorico) {
  const p = PAGINAS.find(x => x.chave === chave) || PAGINAS[0];
  fecharGaveta();
  atual = {chave: p.chave, funcao: p.funcao};
  if (!semHistorico) { empurrar(atual); }
  marcarAtivo(p.chave);
  window.scrollTo(0, 0);
  titular(limpo(p.rotulo), false);
  if (p.funcao === null) {  // Início e Analisar vaga são da própria página
    mostrarSecao(p.chave === "vaga" ? "pg_vaga" : "pg_inicio");
    if (p.chave === "inicio") { atualizarInicio(); }
  } else {
    mostrarSecao("pg_funcao");
    irPara(p.funcao, "abrir", {});
  }
}
function abrirFuncao(id) { mostrarSecao("pg_funcao"); fecharGaveta(); irPara(id, "abrir", {}); }
async function procurarFuncao() {  // A lupa do alto: a lista de funções com o cursor na busca
  fecharGaveta(); mostrarSecao("pg_funcao");
  await irPara("", "abrir", {});
  const campo = document.querySelector('#tela [data-campo="busca"]');
  if (campo) { campo.focus(); }
}
function montarMenu() {
  const caixa = document.getElementById("itens_menu");
  if (MENU.versao) { document.getElementById("versao_app").textContent = "versão " + MENU.versao + " • no celular, como no PC"; }
  for (const p of PAGINAS) {
    const b = el("button", limpo(p.rotulo), "item_menu");
    b.onclick = () => abrirPagina(p.chave);
    caixa.appendChild(b); botoesDoMenu[p.chave] = b;
  }
  const seletor = document.getElementById("seletor_tema");
  for (const [valor, rotulo] of [["", "Sistema"], ["claro", "Claro"], ["escuro", "Escuro"]]) {
    const b = el("button", rotulo); b.dataset.tema = valor; b.onclick = () => aplicarTema(valor, true); seletor.appendChild(b);
  }
  const barra = document.getElementById("abas");
  for (const [chave, icone, rotulo] of ABAS) {
    if (chave !== "menu" && !PAGINAS.some(p => p.chave === chave)) { continue; }
    const b = el("button");
    b.appendChild(el("span", icone, "icone_aba")); b.appendChild(el("span", rotulo));
    b.onclick = chave === "menu" ? abrirGaveta : () => abrirPagina(chave);
    barra.appendChild(b); botoesDasAbas[chave] = b;
  }
}

// --- As telas das funções ---
function avisoDaTela(texto, ok) {
  const velho = document.getElementById("f_aviso");
  if (velho) { velho.remove(); }
  const a = el("div", texto, "aviso " + (ok ? "ok" : "erro"));
  a.id = "f_aviso";
  document.getElementById("tela").prepend(a);
}
async function irPara(funcao, acao, dados) {
  const campos = {}, area = document.getElementById("tela"), altura = window.scrollY, outra = funcao !== atual.funcao;
  if (outra) {  // Outra função: vira um passo do histórico, e o Voltar do celular volta para a tela de antes; os campos da tela de antes não vão junto
    atual = {chave: chaveDaFuncao(funcao), funcao: funcao};
    empurrar(atual); marcarAtivo(atual.chave); mostrarSecao("pg_funcao");
  } else {
    for (const c of document.querySelectorAll("#tela [data-campo]")) { campos[c.dataset.campo] = c.value; }
  }
  area.style.opacity = "0.5";
  try {
    const [status, t] = await chamar("/f", {funcao: funcao, acao: acao, dados: dados || {}, campos: campos});
    area.style.opacity = "1";
    if (status === 401) { location.reload(); return; }
    if (status !== 200) { avisoDaTela(t.erro || "Não deu certo.", false); return; }
    desenharTela(funcao, t);
    window.scrollTo(0, t.manter ? altura : 0);  // Marcar uma caixinha ou ver um resultado não joga você para o topo
  } catch (e) { area.style.opacity = "1"; avisoDaTela("Sem resposta do PC.", false); }
}
function botaoDeAcao(rotulo, funcao, acao, dados, classe) {
  const b = el("button", rotulo, classe || (/^(←|✘|Não)/.test(rotulo) ? "sec" : ""));
  b.onclick = () => irPara(funcao, acao, dados);
  return b;
}
function desenharBloco(funcao, b) {
  if (b.t === "texto") { return el("p", b.texto, "texto"); }
  if (b.t === "secao") { return el("h2", b.texto, "secao"); }
  if (b.t === "aviso") { return el("div", b.texto, "aviso " + (b.ok ? "ok" : "erro")); }
  if (b.t === "botao") { return botaoDeAcao(b.rotulo, b.funcao || funcao, b.acao, b.dados); }
  if (b.t === "opcoes") {
    const caixa = el("div", undefined, b.em_linha ? "opcoes em_linha" : "opcoes");
    for (const i of b.itens) {
      const x = botaoDeAcao(i.rotulo, i.funcao || funcao, i.acao, i.dados, b.em_linha ? "sec chip" : "linha_opcao");
      if (i.detalhe) { x.appendChild(el("small", i.detalhe)); }
      caixa.appendChild(x);
    }
    return caixa;
  }
  if (b.t === "campo") {
    const caixa = el("div"), entrada = b.linhas > 1 ? el("textarea") : el("input");
    if (b.linhas > 1) { entrada.rows = b.linhas; }
    entrada.value = b.valor; entrada.dataset.campo = b.nome;
    caixa.appendChild(el("label", b.rotulo, "rotulo"));
    caixa.appendChild(entrada);
    return caixa;
  }
  if (b.t === "tabela") {
    const rolagem = el("div", undefined, "rolagem"), tabela = el("table"), cabeca = el("tr");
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
    const linha = el("label", undefined, "marca"), caixa = el("input");
    caixa.type = "checkbox"; caixa.checked = b.marcado;
    caixa.onchange = () => irPara(funcao, b.acao, Object.assign({}, b.dados, {marcada: caixa.checked}));
    linha.appendChild(caixa); linha.appendChild(document.createTextNode(b.rotulo));
    return linha;
  }
  if (b.t === "link") {
    const a = el("a", b.rotulo, "botao_link");
    a.href = b.url; a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  }
  const copia = el("button", b.rotulo, "sec");  // copiar
  copia.onclick = async () => {
    const campo = b.campo ? document.querySelector('#tela [data-campo="' + b.campo + '"]') : null;
    avisoDaTela(await copiarTexto(campo ? campo.value : b.texto) ? "✔ Copiado" : "Não deu para copiar: segure o texto e escolha Copiar.", true);
  };
  return copia;
}
function desenharTela(funcao, t) {
  const area = document.getElementById("tela");
  area.textContent = "";
  area.className = funcao === "" ? "indice" : "";  // Na lista de funções cada resumo é cortado em duas linhas
  titular(limpo(t.titulo), !PAGINAS.some(p => p.funcao === funcao));
  for (const b of t.blocos) { area.appendChild(desenharBloco(funcao, b)); }
}

// --- Início: o estado do app, os números de hoje, o estudo e os atalhos ---
function cartao(titulo) { const c = el("div", undefined, "cartao"); c.appendChild(el("h2", titulo)); return c; }
function irFuncao(rotulo, id) { const b = el("button", rotulo, "sec"); b.onclick = () => abrirFuncao(id); return b; }
function classeDaLinha(linha) {
  if (/^⛔|erro|falh|caiu/i.test(linha)) { return "erro"; }
  return /desligad|pausad|esperando|aguard/i.test(linha) ? "aviso" : "ok";
}
async function atualizarEstado() {
  const caixa = document.getElementById("estado");
  if (!caixa) { return; }
  try {
    const [status, dados] = await chamar("/estado", {});
    if (status !== 200) { caixa.textContent = ""; return; }
    caixa.textContent = "";
    for (const linha of dados.linhas) {
      const l = el("div", undefined, "linha_estado");
      l.appendChild(el("span", undefined, "ponto p_" + classeDaLinha(linha)));
      l.appendChild(document.createTextNode(linha.replace(/^(⛔|✔|✅|⚠️?|⏸️?)\s*/, "")));
      caixa.appendChild(l);
    }
  } catch (e) { caixa.textContent = "Sem resposta do PC."; }
}
async function atualizarResumo() {
  const caixa = document.getElementById("resumo");
  if (!caixa) { return; }
  try {
    const [status, d] = await chamar("/resumo", {});
    if (status !== 200) { caixa.textContent = ""; return; }
    caixa.textContent = "";
    const n = d.numeros, grade = el("div", undefined, "numeros");
    for (const [icone, valor, rotulo, funcao] of [["📥", n.recebidas, "vagas recebidas hoje", "vagas"], ["📨", n.enviadas, "enviadas hoje", "candidaturas"],
                                                 ["💬", n.respostas, "respostas hoje", "pendencias"], ["📝", n.tarefas || 0, "tarefas esperando você", "pendencias"]]) {
      const b = el("button", undefined, "numero");
      b.appendChild(el("b", String(valor))); b.appendChild(el("span", icone + " " + rotulo));
      b.onclick = () => abrirFuncao(funcao);
      grade.appendChild(b);
    }
    caixa.appendChild(grade);
    const entrevistas = cartao("🎤 Próximas entrevistas");
    for (const x of d.entrevistas) { entrevistas.appendChild(el("div", x, "linha")); }
    if (!d.entrevistas.length) { entrevistas.appendChild(el("div", "Nenhuma entrevista marcada.", "linha suave")); }
    if (FUNCOES.includes("agenda")) { entrevistas.appendChild(irFuncao("🕒 Abrir a agenda", "agenda")); }
    caixa.appendChild(entrevistas);
    if (d.fazer_hoje.length) {
      const hoje = cartao("✅ Fazer hoje");
      for (const x of d.fazer_hoje) { hoje.appendChild(el("div", "• " + x, "linha")); }
      if (d.mais_a_fazer) { hoje.appendChild(el("div", "e mais " + d.mais_a_fazer, "linha suave")); }
      if (FUNCOES.includes("fazer_hoje")) { hoje.appendChild(irFuncao("✅ Abrir o que fazer hoje", "fazer_hoje")); }
      caixa.appendChild(hoje);
    }
    document.getElementById("estudo_hoje").textContent = d.estudo ? "Hoje: " + d.estudo : "";
  } catch (e) { caixa.textContent = "Sem resposta do PC."; }
}
function desenharEstudo(d) {
  const caixa = document.getElementById("estudo");
  caixa.textContent = "";
  const resumo = el("div", `Semana: ${d.feitas} de ${d.total} tarefas feitas` + (d.sequencia ? ` · 🔥 ${d.sequencia} dia(s) seguido(s)` : ""), "linha");
  const barra = el("div", undefined, "barra_prog"), cheia = el("div");
  cheia.style.width = (d.total ? Math.round(100 * d.feitas / d.total) : 0) + "%";
  barra.appendChild(cheia);
  caixa.appendChild(resumo); caixa.appendChild(barra);
  for (const dia of d.dias) {
    if (!dia.tarefas.length) { continue; }
    const bloco = document.createElement("details"), titulo = document.createElement("summary");
    bloco.open = dia.hoje;
    titulo.textContent = `${dia.rotulo} (${dia.tarefas.filter(t => t.feita).length}/${dia.tarefas.length})`;
    bloco.appendChild(titulo);
    for (const t of dia.tarefas) {
      const linha = el("label", undefined, "tarefa"), marca = el("input");
      marca.type = "checkbox"; marca.checked = t.feita; marca.disabled = !dia.pode_marcar;
      marca.onchange = async () => {
        const [status, novo] = await chamar("/estudo/marcar", {dia: dia.dia, id: t.id, feita: marca.checked});
        if (status === 200) { desenharEstudo(novo); } else { dizer(novo.erro || "Não deu certo."); marca.checked = !marca.checked; }
      };
      linha.appendChild(marca);
      linha.appendChild(document.createTextNode(`${t.texto} (${t.min} min)`));
      if (t.link) {
        const ir = document.createElement("a");
        ir.href = t.link; ir.target = "_blank"; ir.rel = "noopener noreferrer"; ir.textContent = " 🔗";
        linha.appendChild(ir);
      }
      bloco.appendChild(linha);
    }
    caixa.appendChild(bloco);
  }
}
async function atualizarEstudo() {
  const caixa = document.getElementById("estudo");
  if (!caixa) { return; }
  try {
    const [status, d] = await chamar("/estudo", {});
    if (status === 200) { desenharEstudo(d); } else { caixa.textContent = ""; }
  } catch (e) { caixa.textContent = "Sem resposta do PC."; }
}
function atualizarInicio() { atualizarEstado(); atualizarResumo(); atualizarEstudo(); }
async function controlar(caminho, corpo) {
  const [status, dados] = await chamar(caminho, corpo);
  dizer(status === 200 ? dados.mensagem : (dados.erro || "Não deu certo."));
  atualizarEstado();
}

// --- Analisar vaga: o texto ou a foto vai para o PC ---
function diminuir(arquivo) {  // A foto vai menor (até 1600 px), para chegar rápido e caber no limite
  return new Promise((pronto, falhou) => {
    const leitor = new FileReader();
    leitor.onerror = falhou;
    leitor.onload = () => { const img = new Image(); img.onerror = falhou; img.onload = () => {
      const escala = Math.min(1, 1600 / Math.max(img.width, img.height)), tela = document.createElement("canvas");
      tela.width = Math.round(img.width * escala); tela.height = Math.round(img.height * escala);
      tela.getContext("2d").drawImage(img, 0, 0, tela.width, tela.height); pronto(tela.toDataURL("image/jpeg", 0.85)); };
      img.src = leitor.result; };
    leitor.readAsDataURL(arquivo);
  });
}
const saida = document.getElementById("saida");
document.getElementById("botao_mandar").onclick = async () => {
  const botao = document.getElementById("botao_mandar"), arquivo = document.getElementById("foto").files[0];
  botao.disabled = true; saida.textContent = "Mandando e lendo a vaga... (pode levar uns segundos)";
  try {
    const corpo = {texto: document.getElementById("texto").value, foto: arquivo ? await diminuir(arquivo) : ""};
    const [status, dados] = await chamar("/vaga", corpo);
    saida.textContent = status === 200 ? dados.resumo : (dados.erro || "Não deu certo.");
    if (status === 200) { document.getElementById("texto").value = ""; document.getElementById("foto").value = ""; }
  } catch (e) { saida.textContent = "Não deu para mandar: confira se o celular está no Wi-Fi de casa."; }
  botao.disabled = false;
};

// --- Entrar com o código e ligar tudo ---
document.getElementById("botao_entrar").onclick = async () => {
  const [status, dados] = await chamar("/entrar", {codigo: document.getElementById("codigo").value});
  if (status === 200) { location.reload(); } else { document.getElementById("saida_login").textContent = dados.erro || "Não deu para entrar."; }
};
document.getElementById("codigo").onkeydown = (e) => { if (e.key === "Enter") { document.getElementById("botao_entrar").onclick(); } };
if (navigator.userAgent.indexOf("AutoCandidatoApp") >= 0) { for (const id of ["baixar_app", "abrir_app"]) { const e = document.getElementById(id); if (e) { e.hidden = true; } } }
document.getElementById("botao_parar").onclick = () => controlar("/parar", {horas: 12});
document.getElementById("botao_retomar").onclick = () => controlar("/retomar", {});
document.getElementById("b_menu").onclick = abrirGaveta;
document.getElementById("b_voltar").onclick = () => history.back();
document.getElementById("b_busca").onclick = procurarFuncao;
document.getElementById("vel").onclick = fecharGaveta;
window.addEventListener("popstate", (e) => {
  const s = e.state || {chave: "inicio", funcao: null};
  fecharGaveta();
  if (s.funcao === null) { abrirPagina(s.chave, true); return; }
  atual = {chave: s.chave, funcao: s.funcao};
  marcarAtivo(s.chave); mostrarSecao("pg_funcao");
  irPara(s.funcao, "abrir", {});
});
// Com o teclado aberto a barra de baixo sai da frente (sobra mais tela para digitar)
document.addEventListener("focusin", e => { if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) { document.body.classList.add("digitando"); } });
document.addEventListener("focusout", () => document.body.classList.remove("digitando"));
document.addEventListener("visibilitychange", () => { if (!document.hidden && atual.chave === "inicio") { atualizarInicio(); } });  // Voltou para o app: o Início já se atualiza
montarMenu();
{ let guardado = ""; try { guardado = localStorage.getItem("tema") || ""; } catch (e) { guardado = ""; } aplicarTema(guardado, false); }
const atalhos = document.getElementById("atalhos");
for (const [id, rotulo] of ATALHOS) { if (FUNCOES.includes(id)) { atalhos.appendChild(irFuncao(rotulo, id)); } }
if (!document.getElementById("app").hidden) {
  history.replaceState(atual, "");
  marcarAtivo("inicio");
  atualizarInicio();
  setInterval(() => { if (atual.chave === "inicio" && !document.hidden) { atualizarEstado(); } }, 30000);
  setInterval(() => { if (atual.chave === "inicio" && !document.hidden) { atualizarResumo(); } }, 60000);
}
"""
