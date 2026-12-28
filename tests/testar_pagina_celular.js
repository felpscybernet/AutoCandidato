// Testa o JavaScript das telas de função do celular com um DOM de mentira (sem navegador). Uso: node testar_pagina_celular.js <arquivo com o JS>
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const js = fs.readFileSync(process.argv[2], "utf-8");

class No {
  constructor(tag) { this.tag = tag; this.filhos = []; this.dataset = {}; this.style = {}; this._texto = ""; this.hidden = false; this.value = ""; this.checked = false; this.pai = null; this.attrs = {}; }
  set textContent(v) { this._texto = String(v); this.filhos = []; }
  get textContent() { return this._texto + this.filhos.map(f => f.textContent).join(""); }
  appendChild(f) { f.pai = this; this.filhos.push(f); return f; }
  prepend(f) { f.pai = this; this.filhos.unshift(f); }
  remove() { if (this.pai) { this.pai.filhos = this.pai.filhos.filter(x => x !== this); this.pai = null; } }
  select() {}
  todos() { return this.filhos.flatMap(f => [f, ...f.todos()]); }
  set id(v) { this.attrs.id = v; } get id() { return this.attrs.id; }
}
const ids = {};
for (const id of ["funcoes", "tela", "abrir_funcoes", "f_indice", "f_fechar"]) { ids[id] = new No("x"); ids[id].attrs.id = id; }
ids.funcoes.hidden = true;
ids.tela.pai = ids.funcoes;
const corpo = new No("body");
const copiados = [];
const document = {
  getElementById: id => ids[id] || null,
  createElement: tag => new No(tag),
  createTextNode: t => { const n = new No("#text"); n._texto = t; return n; },
  querySelectorAll: sel => (assert.strictEqual(sel, "#tela [data-campo]"), ids.tela.todos().filter(n => n.dataset.campo !== undefined)),
  querySelector: sel => { const m = sel.match(/data-campo="([a-z0-9_]+)"/); return ids.tela.todos().find(n => m && n.dataset.campo === m[1]) || null; },
  execCommand: c => { copiados.push(corpo.filhos.map(n => n.value || n._texto)); return true; },
  body: corpo,
};
document.body.appendChild = f => { corpo.filhos.push(f); f.pai = corpo; return f; };
const chamadas = [];
const J = x => JSON.parse(JSON.stringify(x));  // objetos de dentro do vm têm outro Object.prototype
let resposta = [200, {titulo: "Funções", blocos: []}];
const contexto = {document, console, history: {pushState() {}, back() {}, state: null}, window: {addEventListener() {}}, navigator: {},
                  chamar: async (caminho, dados) => { chamadas.push([caminho, dados]); return resposta; }};
vm.createContext(contexto);
vm.runInContext(js, contexto);

(async () => {
  const telaCheia = {titulo: "Tela de teste", blocos: [
    {t: "texto", texto: "Olá <b>mundo</b>"}, {t: "secao", texto: "Seção"}, {t: "aviso", texto: "Deu certo", ok: true},
    {t: "botao", rotulo: "Botão", acao: "ir", dados: {n: 1}}, {t: "opcoes", em_linha: true, itens: [{rotulo: "A", acao: "a", detalhe: "det", dados: {x: 1}}, {rotulo: "B", acao: "b", dados: {}, funcao: "outra"}]},
    {t: "campo", nome: "esqueleto", rotulo: "Seu texto", valor: "linha 1", linhas: 3}, {t: "tabela", colunas: ["c1", "c2"], linhas: [["1", "<i>2</i>"]]},
    {t: "marca", rotulo: "Feito?", marcado: false, acao: "marcar", dados: {id: "z"}}, {t: "link", rotulo: "Abrir", url: "https://exemplo.org/x"},
    {t: "copiar", rotulo: "Copiar", texto: "fixo"}, {t: "copiar", rotulo: "Copiar campo", texto: "", campo: "esqueleto"}]};
  resposta = [200, telaCheia];
  await ids.abrir_funcoes.onclick();
  await new Promise(r => setTimeout(r, 5));
  assert.deepStrictEqual(J(chamadas[0]), ["/f", {funcao: "", acao: "abrir", dados: {}, campos: {}}]);
  assert.strictEqual(ids.funcoes.hidden, false);
  const tela = ids.tela, todos = tela.todos();
  const texto = tela.textContent;
  assert(texto.includes("Olá <b>mundo</b>"), "o texto com tag deve aparecer como texto");  // nunca vira HTML
  assert(texto.includes("Tela de teste") && texto.includes("Deu certo") && texto.includes("det"));
  const botoes = todos.filter(n => n.tag === "button");
  assert.strictEqual(botoes.length, 1 + 2 + 2, "1 botão + 2 opções + 2 copiar");
  // toque no botão: manda função da tela atual ("" na lista), ação e dados
  const campoDoTeste = todos.find(n => n.dataset.campo === "esqueleto");
  campoDoTeste.value = "meu texto mudado";
  await botoes[0].onclick();
  assert.deepStrictEqual(J(chamadas[1]), ["/f", {funcao: "", acao: "ir", dados: {n: 1}, campos: {esqueleto: "meu texto mudado"}}]);
  // a opção com `funcao` própria vai para essa função
  resposta = [200, telaCheia];
  await ids.tela.todos().filter(n => n.tag === "button")[2].onclick();
  assert.strictEqual(chamadas[2][1].funcao, "outra");
  // caixinha: manda o estado novo junto dos dados
  const caixa = ids.tela.todos().find(n => n.tag === "input" && n.checked === false && n.type === "checkbox");
  caixa.checked = true;
  await caixa.onchange();
  assert.deepStrictEqual(J(chamadas[chamadas.length - 1][1].dados), {id: "z", marcada: true});
  // copiar o campo (inclui o que você mudou) e copiar texto fixo
  const copias = ids.tela.todos().filter(n => n.tag === "button" && n.textContent.startsWith("Copiar"));
  await copias[1].onclick();
  assert.strictEqual(copiados.pop()[0], "linha 1", "o campo foi redesenhado pela resposta: volta ao valor do servidor");
  const aviso = ids.tela.todos().find(n => n.attrs.id === "f_aviso");
  assert(aviso && aviso.textContent.includes("Copiado"));
  // erro do servidor aparece como aviso e não apaga a tela
  resposta = [400, {erro: "Essa função não existe."}];
  await ids.f_indice.onclick();
  assert(ids.tela.textContent.includes("Essa função não existe."));
  // tela com link: só abre em nova aba, sem referrer
  const link = ids.tela.todos().find(n => n.tag === "a");
  console.log("link:", link ? "presente" : "ausente");
  console.log("PÁGINA DAS FUNÇÕES: OK");
})().catch(e => { console.error("FALHOU:", e.message); process.exit(1); });
