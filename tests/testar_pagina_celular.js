// Testa o JavaScript da página do celular (menu, barra de baixo, Início e telas das funções) com um DOM de mentira, sem navegador.
// Uso: node testar_pagina_celular.js <arquivo com o JS da página, com %MENU% já trocado pelo menu de teste ou deixado como está>
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const MENU_DE_TESTE = {paginas: [{chave: "inicio", rotulo: "🏠  Início", funcao: null}, {chave: "novas", rotulo: "✨  Novas funções", funcao: ""},
                                 {chave: "candidaturas", rotulo: "📊  Candidaturas", funcao: "candidaturas"}, {chave: "vaga", rotulo: "🔎  Analisar vaga", funcao: null},
                                 {chave: "whatsapp", rotulo: "💬  WhatsApp", funcao: "whatsapp"}],
                       funcoes: ["candidaturas", "whatsapp", "plano", "agenda", "fazer_hoje"], versao: "9.9.9"};
const js = fs.readFileSync(process.argv[2], "utf-8").replace("%MENU%", JSON.stringify(MENU_DE_TESTE));

class No {
  constructor(tag) { this.tag = tag; this.filhos = []; this.dataset = {}; this.style = {}; this._texto = ""; this.hidden = false; this.value = ""; this.checked = false; this.pai = null;
                     this.attrs = {}; this.className = ""; this.focado = false; }
  set textContent(v) { this._texto = String(v); this.filhos = []; }
  get textContent() { return this._texto + this.filhos.map(f => f.textContent).join(""); }
  get children() { return this.filhos; }
  appendChild(f) { f.pai = this; this.filhos.push(f); return f; }
  prepend(f) { f.pai = this; this.filhos.unshift(f); }
  remove() { if (this.pai) { this.pai.filhos = this.pai.filhos.filter(x => x !== this); this.pai = null; } }
  select() {}
  focus() { this.focado = true; }
  todos() { return this.filhos.flatMap(f => [f, ...f.todos()]); }
  set id(v) { this.attrs.id = v; } get id() { return this.attrs.id; }
  get classList() {
    const no = this, lista = () => no.className.split(" ").filter(Boolean);
    return {add: c => { no.className = [...new Set([...lista(), c])].join(" "); }, remove: c => { no.className = lista().filter(x => x !== c).join(" "); },
            toggle: (c, forcar) => { const tem = lista().includes(c), quer = forcar === undefined ? !tem : forcar; return quer ? this.classList.add(c) : this.classList.remove(c); },
            contains: c => lista().includes(c)};
  }
}
const ids = {};
const ID_FIXOS = ["toast", "seletor_tema", "itens_menu", "abas", "gaveta", "vel", "titulo_pg", "b_voltar", "b_menu", "b_busca", "pg_inicio", "pg_vaga", "pg_funcao", "tela",
                  "estado", "resumo", "estudo", "estudo_hoje", "atalhos", "saida", "botao_mandar", "texto", "foto", "botao_entrar", "codigo", "saida_login", "botao_parar",
                  "botao_retomar", "app", "baixar_app", "versao_app"];
for (const id of ID_FIXOS) { ids[id] = new No("x"); ids[id].attrs.id = id; }
for (const id of ["vel", "b_voltar", "pg_vaga", "pg_funcao", "toast"]) { ids[id].hidden = true; }
ids.tela.pai = ids.pg_funcao;
const corpo = new No("body"), copiados = [], armazenado = {};
const document = {
  getElementById: id => ids[id] || ids.tela.todos().find(n => n.attrs.id === id) || null,
  createElement: tag => new No(tag),
  createTextNode: t => { const n = new No("#text"); n._texto = t; return n; },
  querySelectorAll: sel => (assert.strictEqual(sel, "#tela [data-campo]"), ids.tela.todos().filter(n => n.dataset.campo !== undefined)),
  querySelector: sel => { const m = sel.match(/data-campo="([a-z0-9_]+)"/); return ids.tela.todos().find(n => m && n.dataset.campo === m[1]) || null; },
  execCommand: c => { copiados.push(corpo.filhos.map(n => n.value || n._texto)); return true; },
  body: corpo, documentElement: new No("html"), addEventListener(tipo, f) { ouvintes["doc_" + tipo] = f; },
};
document.body.appendChild = f => { corpo.filhos.push(f); f.pai = corpo; return f; };
const chamadas = [], empurrados = [], ouvintes = {};
let recarregou = 0, rolou = null;
const J = x => JSON.parse(JSON.stringify(x));  // objetos de dentro do vm têm outro Object.prototype
let resposta = [200, {titulo: "Funções", blocos: []}];
const ESTUDO = {feitas: 1, total: 2, sequencia: 3, dias: [{dia: "2026-01-05", rotulo: "Hoje", hoje: true, pode_marcar: true,
                tarefas: [{id: "a", texto: "Treino", min: 10, link: "https://exemplo.org/x", feita: true}, {id: "b", texto: "Trilha", min: 15, link: "", feita: false}]}]};
const RESUMO = {numeros: {recebidas: 4, enviadas: 3, respostas: 2, tarefas: 1}, entrevistas: ["30/12 10:00 · Loja Boa Ltda."], fazer_hoje: ["Entrevista: Suporte"], mais_a_fazer: 2, estudo: "Treino técnico"};
const fetchFalso = async (caminho, opcoes) => {
  const dados = JSON.parse(opcoes.body);
  chamadas.push([caminho, dados]);
  const corpoDaResposta = {"/estado": [200, {linhas: ["Gmail: conectado", "WhatsApp: desligado", "⛔ Pausa geral ligada"], pausada: false}], "/resumo": [200, RESUMO],
                           "/estudo": [200, ESTUDO], "/parar": [200, {mensagem: "⛔ Tudo parado."}], "/retomar": [200, {mensagem: "▶️ Tudo retomado."}],
                           "/vaga": [200, {resumo: "✅ 1 vaga lida"}], "/entrar": [401, {erro: "código errado"}]}[caminho] || resposta;
  return {status: corpoDaResposta[0], json: async () => corpoDaResposta[1]};
};
const contexto = {document, console, history: {state: null, pushState(s) { this.state = s; empurrados.push(J(s)); }, replaceState(s) { this.state = s; }, back() {}},
                  window: {scrollY: 0, scrollTo(x, y) { rolou = y; }, addEventListener(tipo, f) { ouvintes[tipo] = f; }}, navigator: {userAgent: "teste"},
                  location: {reload() { recarregou += 1; }}, localStorage: {setItem(k, v) { armazenado[k] = v; }, getItem(k) { return armazenado[k] || null; }},
                  fetch: fetchFalso, setInterval() { return 1; }, setTimeout, clearTimeout};
contexto.window.history = contexto.history;
vm.createContext(contexto);
const esperar = () => new Promise(r => setTimeout(r, 10));
const botoesDe = no => no.todos().filter(n => n.tag === "button");
const classes = no => no.className.split(" ").filter(Boolean);

(async () => {
  vm.runInContext(js, contexto);
  await esperar();
  // --- menu lateral, barra de baixo e tema ---
  assert.strictEqual(ids.versao_app.textContent, "versão 9.9.9 • no celular, como no PC");
  const itensMenu = ids.itens_menu.filhos;
  assert.deepStrictEqual(itensMenu.map(b => b.textContent), ["🏠 Início", "✨ Novas funções", "📊 Candidaturas", "🔎 Analisar vaga", "💬 WhatsApp"]);
  assert(classes(itensMenu[0]).includes("ativo"), "o Início começa marcado");
  assert.deepStrictEqual(ids.abas.filhos.map(b => b.filhos[1].textContent), ["Início", "Funções", "Candidaturas", "Vaga", "Menu"]);
  assert.deepStrictEqual(ids.seletor_tema.filhos.map(b => b.textContent), ["Sistema", "Claro", "Escuro"]);
  ids.seletor_tema.filhos[2].onclick();
  assert.strictEqual(document.documentElement.dataset.tema, "escuro"); assert.strictEqual(armazenado.tema, "escuro");
  ids.seletor_tema.filhos[0].onclick();
  assert.strictEqual(document.documentElement.dataset.tema, undefined);
  ids.abas.filhos[4].onclick();
  assert(classes(ids.gaveta).includes("aberta") && ids.vel.hidden === false, "o botão Menu abre a gaveta");
  ids.vel.onclick();
  assert(!classes(ids.gaveta).includes("aberta") && ids.vel.hidden === true, "tocar fora fecha");
  // --- Início: estado, números, entrevistas, fazer hoje, estudo e atalhos ---
  assert.deepStrictEqual(ids.estado.filhos.map(l => l.filhos[0].className), ["ponto p_ok", "ponto p_aviso", "ponto p_erro"]);
  assert(!ids.estado.textContent.includes("⛔") && ids.estado.textContent.includes("Pausa geral ligada"), "o símbolo vira a bolinha");
  const numeros = ids.resumo.filhos[0];
  assert.deepStrictEqual(numeros.filhos.map(b => b.filhos[0].textContent), ["4", "3", "2", "1"]);
  assert(ids.resumo.textContent.includes("Loja Boa Ltda.") && ids.resumo.textContent.includes("e mais 2") && ids.resumo.textContent.includes("Abrir a agenda"));
  assert.strictEqual(ids.estudo_hoje.textContent, "Hoje: Treino técnico");
  assert(ids.estudo.textContent.includes("1 de 2 tarefas") && ids.estudo.filhos[1].filhos[0].style.width === "50%");
  assert.deepStrictEqual(ids.atalhos.filhos.map(b => b.textContent), ["🕒 Agenda", "✅ O que fazer hoje"], "só os atalhos das funções que abriram");
  const link = ids.estudo.todos().find(n => n.tag === "a");
  assert.strictEqual(link.rel, "noopener noreferrer"); assert.strictEqual(link.target, "_blank");
  // voltar para o app com o Início aberto atualiza o que está na tela
  const antes = chamadas.length;
  ouvintes.doc_visibilitychange();
  await esperar();
  assert.deepStrictEqual(chamadas.slice(antes).map(c => c[0]).sort(), ["/estado", "/estudo", "/resumo"]);
  // digitando: a barra de baixo sai da frente do teclado
  ouvintes.doc_focusin({target: {tagName: "TEXTAREA"}});
  assert(corpo.classList.contains("digitando"));
  ouvintes.doc_focusout({});
  assert(!corpo.classList.contains("digitando"));
  ouvintes.doc_focusin({target: {tagName: "BUTTON"}});
  assert(!corpo.classList.contains("digitando"), "botão não conta");
  // --- ir para uma página do menu e para funções dentro dela ---
  const telaIndice = {titulo: "✨ Novas funções", blocos: [{t: "campo", nome: "busca", rotulo: "Procurar", valor: "", linhas: 1}, {t: "secao", texto: "Crescer em TI"},
                      {t: "opcoes", em_linha: false, itens: [{rotulo: "📅 Plano", acao: "abrir", detalhe: "resumo", dados: {}, funcao: "plano"}]}]};
  resposta = [200, telaIndice];
  itensMenu[1].onclick();
  await esperar();
  assert.deepStrictEqual(J(chamadas[chamadas.length - 1]), ["/f", {funcao: "", acao: "abrir", dados: {}, campos: {}}]);
  assert.strictEqual(ids.pg_funcao.hidden, false); assert.strictEqual(ids.pg_inicio.hidden, true); assert.strictEqual(ids.pg_vaga.hidden, true);
  assert.strictEqual(ids.titulo_pg.textContent, "✨ Novas funções");
  assert.deepStrictEqual(empurrados[empurrados.length - 1], {chave: "novas", funcao: ""});
  assert(classes(itensMenu[1]).includes("ativo") && !classes(itensMenu[0]).includes("ativo") && classes(ids.abas.filhos[1]).includes("ativo"));
  assert.strictEqual(ids.tela.className, "indice", "na lista de funções o resumo é cortado");
  assert.strictEqual(ids.b_voltar.hidden, true);
  resposta = [200, {titulo: "📅 Plano", blocos: [{t: "texto", texto: "oi"}]}];
  botoesDe(ids.tela)[0].onclick();
  await esperar();
  assert.strictEqual(chamadas[chamadas.length - 1][1].funcao, "plano");
  assert.deepStrictEqual(empurrados[empurrados.length - 1], {chave: "novas", funcao: "plano"});
  assert.strictEqual(ids.titulo_pg.textContent, "📅 Plano");
  assert.strictEqual(ids.b_voltar.hidden, false, "função que não é do menu mostra a seta de voltar"); assert.strictEqual(ids.b_menu.hidden, true);
  assert.strictEqual(ids.tela.className, "");
  // o Voltar do celular: volta para a lista, depois para o Início
  resposta = [200, telaIndice];
  ouvintes.popstate({state: {chave: "novas", funcao: ""}});
  await esperar();
  assert.strictEqual(ids.titulo_pg.textContent, "✨ Novas funções"); assert.strictEqual(ids.b_voltar.hidden, true);
  ouvintes.popstate({state: {chave: "inicio", funcao: null}});
  assert.strictEqual(ids.pg_inicio.hidden, false); assert.strictEqual(ids.pg_funcao.hidden, true);
  ouvintes.popstate({state: null});
  assert.strictEqual(ids.pg_inicio.hidden, false, "sem estado volta ao Início");
  // a lupa abre a lista com o cursor na busca
  resposta = [200, telaIndice];
  await ids.b_busca.onclick();
  assert.strictEqual(ids.tela.todos().find(n => n.dataset.campo === "busca").focado, true);
  // Analisar vaga: mostra a página e manda o texto
  itensMenu[3].onclick();
  assert.strictEqual(ids.pg_vaga.hidden, false); assert.strictEqual(ids.titulo_pg.textContent, "🔎 Analisar vaga");
  ids.texto.value = "Vaga de suporte"; ids.foto.files = [];
  await ids.botao_mandar.onclick();
  assert.deepStrictEqual(J(chamadas[chamadas.length - 1]), ["/vaga", {texto: "Vaga de suporte", foto: ""}]);
  assert.strictEqual(ids.saida.textContent, "✅ 1 vaga lida"); assert.strictEqual(ids.texto.value, "");
  // parar e retomar: um aviso curto e o estado de novo
  await ids.botao_parar.onclick();
  assert.deepStrictEqual(J(chamadas.filter(c => c[0] === "/parar")[0][1]), {horas: 12}); assert.strictEqual(ids.toast.textContent, "⛔ Tudo parado.");
  // entrar com o código errado mostra o erro, sem recarregar
  ids.codigo.value = "000000";
  await ids.botao_entrar.onclick();
  assert.strictEqual(ids.saida_login.textContent, "código errado"); assert.strictEqual(recarregou, 0);

  // --- as telas das funções: todos os tipos de bloco ---
  const telaCheia = {titulo: "Tela de teste", blocos: [
    {t: "texto", texto: "Olá <b>mundo</b>"}, {t: "secao", texto: "Seção"}, {t: "aviso", texto: "Deu certo", ok: true}, {t: "aviso", texto: "Deu errado", ok: false},
    {t: "botao", rotulo: "Botão", acao: "ir", dados: {n: 1}}, {t: "botao", rotulo: "← Voltar", acao: "voltar", dados: {}}, {t: "botao", rotulo: "✘ Não, voltar", acao: "voltar", dados: {}},
    {t: "opcoes", em_linha: true, itens: [{rotulo: "A", acao: "a", detalhe: "det", dados: {x: 1}}, {rotulo: "B", acao: "b", dados: {}, funcao: "outra"}]},
    {t: "campo", nome: "esqueleto", rotulo: "Seu texto", valor: "linha 1", linhas: 3}, {t: "tabela", colunas: ["c1", "c2"], linhas: [["1", "<i>2</i>"]]},
    {t: "marca", rotulo: "Feito?", marcado: false, acao: "marcar", dados: {id: "z"}}, {t: "link", rotulo: "Abrir", url: "https://exemplo.org/x"},
    {t: "copiar", rotulo: "Copiar", texto: "fixo"}, {t: "copiar", rotulo: "Copiar campo", texto: "", campo: "esqueleto"}]};
  resposta = [200, telaCheia];
  itensMenu[2].onclick();  // Candidaturas
  await esperar();
  const tela = ids.tela, todos = tela.todos(), texto = tela.textContent;
  assert(texto.includes("Olá <b>mundo</b>"), "o texto com tag deve aparecer como texto");  // nunca vira HTML
  assert(ids.titulo_pg.textContent === "Tela de teste" && texto.includes("Deu certo") && texto.includes("det"));
  assert.deepStrictEqual(todos.filter(n => n.className.startsWith("aviso")).map(n => n.className), ["aviso ok", "aviso erro"]);
  const botoes = botoesDe(tela);
  assert.strictEqual(botoes.length, 3 + 2 + 2, "3 botões + 2 opções + 2 copiar");
  assert(classes(botoes[1]).includes("sec") && classes(botoes[2]).includes("sec"), "← Voltar e ✘ Não são botões discretos");
  assert.deepStrictEqual(botoes.slice(3, 5).map(b => b.className), ["sec chip", "sec chip"]);
  // toque no botão: manda a função da tela atual, a ação e os dados, com o que está nos campos
  const campoDoTeste = todos.find(n => n.dataset.campo === "esqueleto");
  campoDoTeste.value = "meu texto mudado";
  await botoes[0].onclick();
  assert.deepStrictEqual(J(chamadas[chamadas.length - 1]), ["/f", {funcao: "candidaturas", acao: "ir", dados: {n: 1}, campos: {esqueleto: "meu texto mudado"}}]);
  // a opção com `funcao` própria vai para essa função
  resposta = [200, telaCheia];
  await botoesDe(ids.tela)[4].onclick();
  assert.strictEqual(chamadas[chamadas.length - 1][1].funcao, "outra");
  assert.deepStrictEqual(J(chamadas[chamadas.length - 1][1].campos), {}, "os campos da função de antes não vão para a outra");
  // caixinha: manda o estado novo junto dos dados
  const caixa = ids.tela.todos().find(n => n.tag === "input" && n.checked === false && n.type === "checkbox");
  caixa.checked = true;
  await caixa.onchange();
  assert.deepStrictEqual(J(chamadas[chamadas.length - 1][1].dados), {id: "z", marcada: true});
  // copiar o campo (inclui o que você mudou) e copiar texto fixo
  const copias = botoesDe(ids.tela).filter(n => n.textContent.startsWith("Copiar"));
  await copias[1].onclick();
  assert.strictEqual(copiados.pop()[0], "linha 1", "o campo foi redesenhado pela resposta: volta ao valor do servidor");
  assert(ids.tela.todos().find(n => n.attrs.id === "f_aviso").textContent.includes("Copiado"));
  // erro do servidor aparece como aviso e não apaga a tela; sessão vencida recarrega a página
  resposta = [400, {erro: "Essa função não existe."}];
  await botoesDe(ids.tela)[0].onclick();
  assert(ids.tela.textContent.includes("Essa função não existe.") && ids.tela.textContent.includes("Olá"));
  resposta = [401, {erro: "entre de novo"}];
  await botoesDe(ids.tela)[0].onclick();
  assert.strictEqual(recarregou, 1);
  // tela com link: só abre em nova aba, sem referrer
  const abrir = ids.tela.todos().find(n => n.tag === "a");
  assert(abrir.target === "_blank" && abrir.rel === "noopener noreferrer" && abrir.href === "https://exemplo.org/x");
  console.log("PÁGINA DAS FUNÇÕES: OK");
  process.exit(0);
})().catch(e => { console.error("FALHOU:", e.stack || e.message); process.exit(1); });
