"""Monitoramento do WhatsApp Web: abre a conversa escolhida (ex.: quem te manda vagas), lê cada mensagem nova
(inclusive as longas, com "Ler mais", e as imagens de divulgação) e entrega ao envio automático de vagas.
Também envia o currículo (mensagem + PDF anexado) para os recrutadores que pedem o currículo pelo WhatsApp."""
import json
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import unicodedata
import webbrowser
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from tkinter import messagebox, TclError
from typing import Callable
from urllib.parse import quote

from .utils import print_log, normalizar_telefone, formatar_telefone, na_ui, remover_acentos, converter_data
import modules.autoria_mensagem as autoria
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.fotografia_pagina as fotografia
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_seguranca as seguranca

URL_WHATSAPP = "https://web.whatsapp.com"
URL_ENVIO = "https://web.whatsapp.com/send"  # ?phone=55...&text=...: abre a conversa mesmo com quem não está nos contatos
PASTA_PERFIL = "whatsapp-profile"  # Mantém o login (QR code) entre execuções
TEMPO_MAX_LOGIN_SEG = 300
INTERVALO_TODAS_AS_CONVERSAS_SEG = 60
MARCA_DA_JANELA = "AutoCandidato (não feche) – "  # No título da janela: até 25/11/2026 ela era fechada como um Chrome qualquer
MAX_CONVERSAS_POR_VARREDURA = 5  # O resto fica para a próxima olhada na lista
MAX_SUBIDAS_HISTORICO = 150  # Cada subida até o topo da conversa traz as mensagens anteriores, umas dezenas por vez
SUBIDAS_SEM_NOVIDADE = 4  # Subiu e nada novo apareceu algumas vezes: é o começo da conversa (ou do que o WhatsApp Web guarda)
ESPERA_HISTORICO_SEG = 2.5
TEMPO_MAX_FOTO_ANTIGA_SEG = 8
SEGUNDOS_PARA_A_FOTO_BAIXAR = 6  # Com a página ativa por um instante, a foto chega na hora (e a conversa ganha os tiques azuis)
MINUTOS_ENTRE_ATIVACOES = 10  # Uma foto presa só ativa a página uma vez a cada tanto
MINUTOS_FOTO_PRESA = 15  # Foto da conversa principal ainda borrada depois disso: uma linha de diagnóstico no log (uma vez por foto)
MAX_ANTIGAS_POR_CICLO = 3  # As mensagens antigas vão para a análise aos poucos, e o resto do monitor continua rodando
TEMPO_MAX_ABRIR_CONVERSA_SEG = 60
TEMPO_MAX_CARREGAR_CONVERSA_SEG = 8  # Logo depois de abrir o Chrome, as mensagens antigas demoram a aparecer
TEMPO_MAX_CONFIRMAR_SEG = 30
TEMPO_MAX_UPLOAD_SEG = 120
PAUSA_ENTRE_ENVIOS_SEG = (30, 90)  # Intervalo aleatório entre um recrutador e outro, como uma pessoa faria
FALHA_NUMERO, FALHA_ARQUIVO, FALHA_ENVIO, FALHA_RISCO = "número", "arquivo", "envio", "risco"
MOTIVO_NAO_CARREGOU = "o WhatsApp Web não carregou em 5 minutos (internet fora ou muito lenta)"
FALHA_JA_RESPONDIDA = "já respondida"  # Não conta para a pausa: nada deu errado
JA_RESPONDIDA = "você já tinha respondido no celular: a resposta do robô não foi"
SEM_CONFERIR = "a conversa não carregou para conferir se você já tinha respondido"
AUTOR_INCERTO = "não deu para saber quem escreveu a última mensagem da conversa: a resposta do robô espera você"
MENSAGEM_SO_PDF = "Segue o meu currículo em PDF, como mencionei na mensagem anterior. Obrigado!"
NOTA_CURRICULO_NA_CONVERSA = "O meu currículo já está aqui na conversa, nas mensagens acima."
MOTIVO_SEM_WHATSAPP = "o WhatsApp Web fechou (ou não conectou) antes do envio. Use 'Enviar agora' para tentar de novo."
FALHAS_ATE_RECARREGAR = 5  # Ciclos seguidos com erro até recarregar o WhatsApp Web
RECARREGAR_A_CADA_SEG = 60 * 60  # A página aberta há horas pode parar de receber mensagens sem erro nenhum (11/12/2026)
ESPERA_AO_RECARREGAR_SEG = 120  # Quanto a página recarregada tem para mostrar a lista de conversas
INTERVALO_RESPOSTAS_SEG = 30  # De quanto em quanto tempo a lista de conversas é conferida (respostas de recrutadores)
MAX_TENTATIVAS_DE_ABRIR = 3  # Conversa que não abre sai da lista: sem isso o app deixaria a conversa monitorada a cada verificação
_ROTULOS_SEM_NOME = {"conta comercial", "conta empresarial", "business account"}  # O WhatsApp mostra no cabeçalho, mas não é o nome de ninguém
JANELA_RESPOSTAS_DIAS = 60  # Candidaturas mais antigas que isso não são mais acompanhadas
NOME_PADRAO_SEM_CONFIGURAR = "NOME DO GRUPO WHATSAPP"
SELETORES_BUSCA = ("#side div[contenteditable='true']", "#side input[type='text']", "#side input",
                   "div[contenteditable='true'][data-tab='3']", "input[aria-label*='esquis']", "[role='textbox'][aria-label*='esquis']",
                   "[aria-placeholder*='esquis']", "[aria-label*='Search']")

# Lê todas as mensagens da conversa aberta de uma vez (bem mais rápido e estável que vários find_element)
_JS_LER_MENSAGENS = r"""
const resultado = [], vistos = new Set();
const SINAL_DE_ENTREGA = /(^|[-_])(check|dblcheck|tick|done|ack|time|clock|pending)([-_]|$)/i;
// O painel da conversa: as suas mensagens ficam à direita dele, as do contato à esquerda
const painel = (document.querySelector('#main [role="application"]') || document.querySelector('#main') || document.body).getBoundingClientRect();
const ladoDa = el => {
  const bolha = Array.from(el.querySelectorAll('*')).find(f => { const r = f.getBoundingClientRect(); return r.width > 20 && r.width < painel.width * 0.85; });
  if (!bolha || !painel.width) return '';
  const r = bolha.getBoundingClientRect(), proporcao = ((r.left + r.right) / 2 - painel.left) / painel.width;
  return proporcao > 0.55 ? 'direita' : proporcao < 0.45 ? 'esquerda' : '';
};
// 'Ler mais' da mensagem longa: o botão do WhatsApp de verdade pode não ter role="button" (em 03 e 13/11/2026 duas vagas da Rainha chegaram
// cortadas em '…'). Vale qualquer elemento sem filhos com esse texto
const LER_MAIS = /^(ler mais|leia mais|read more|mostrar mais|ver mais|leer más)\s*…?$/i;
const lerMais = el => Array.from(el.querySelectorAll('[role="button"], span, div, a, button'))
    .some(b => (b.children.length === 0 || b.getAttribute('role') === 'button') && LER_MAIS.test((b.innerText || b.textContent || '').trim()));
// Os separadores de dia da conversa ('HOJE', 'ONTEM', 'QUARTA-FEIRA', '04/12/2026'), fora das bolhas e do cabeçalho, na ordem da página
const DIA = /^(hoje|ontem|today|yesterday|(segunda|terça|terca|quarta|quinta|sexta)(-feira)?|sábado|sabado|domingo|(mon|tues|wednes|thurs|fri|satur|sun)day|\d{1,2}\/\d{1,2}\/\d{2,4})$/i;
const separadores = Array.from(document.querySelectorAll('#main div, #main span')).filter(e => e.children.length <= 1 &&
    !e.closest('[data-id]') && !e.closest('header') && DIA.test((e.textContent || '').trim()) && e.getClientRects().length > 0);
const diaAcima = el => {  // O texto do último separador antes da mensagem
  let dia = '';
  for (const s of separadores) {
    if (!(s.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) break;
    dia = s.textContent.trim();
  }
  return dia;
};
for (const el of document.querySelectorAll('#main [data-id]')) {
  if (el.parentElement && el.parentElement.closest('[data-id]')) continue;  // Mensagem citada dentro de outra
  const id = el.getAttribute('data-id');
  if (!id || vistos.has(id)) continue;
  vistos.add(id);
  const copia = el.querySelector('[data-pre-plain-text]');
  const corpo = el.querySelector('span.selectable-text') || (copia && copia.querySelector('span[dir]')) || copia;
  const texto = corpo ? corpo.innerText : '';
  const imagens = Array.from(el.querySelectorAll('img'));
  const completa = imagens.find(i => (i.src || '').startsWith('blob:') && i.naturalWidth >= 200);
  // "Enviada por mim": o prefixo antigo do id, a classe antiga ou os "tiques" de entrega (só as suas mensagens têm)
  const tiques = Array.from(el.querySelectorAll('[data-icon]')).some(e => SINAL_DE_ENTREGA.test(e.getAttribute('data-icon') || '')) ||
      !!el.querySelector('[data-icon="tail-out"]') || Array.from(el.querySelectorAll('[aria-label]'))
          .some(e => /^(lida|entregue|enviada|pendente|read|delivered|sent|pending)$/i.test(e.getAttribute('aria-label').trim()));
  const textoTodo = (el.innerText || '').trim();
  // Mensagem de voz: o player (barra, <audio>, ícones e rótulos) ou, sem texto de verdade (o span.selectable-text das mensagens escritas),
  // só a duração na bolha: em 10/11/2026 um áudio de 2 segundos da Rainha chegou como a mensagem '0:02'
  const temTexto = !!el.querySelector('span.selectable-text');
  const soDuracao = !temTexto && !completa && /^\s*\d{1,2}:\d{2}\s*$/.test(texto);
  const audio = soDuracao || !!el.querySelector('[role="slider"], audio, [data-icon*="audio"], [data-icon*="ptt"], [aria-label*="mensagem de voz" i], [aria-label*="voice message" i]');
  const tocador = el.querySelector('audio');  // Só se a página já tiver o arquivo: o app nunca aperta o play
  // A bolha do áudio mostra a duração ('0:10': minutos com um dígito) e, por último, a hora em que chegou ('13:57'). Em 11/11/2026, antes
  // de a duração aparecer, só a hora estava lá e virou a 'duração' ('um áudio de 13:57'): um horário sozinho só é duração se tiver cara de duração
  // A foto sem legenda também não traz a data, só a hora na bolha (05/12/2026: quatro fotos de vaga da Rainha ficaram com a data da mensagem
  // de texto de cima, de 30 horas antes)
  const fotoSemData = !copia && imagens.length > 0;
  const horarios = (audio && !soDuracao) || fotoSemData ? (textoTodo.match(/\b\d{1,2}:\d{2}\b(?:\s?[AaPp]\.?\s?[Mm]\b\.?)?/g) || []) : [];
  const ultimoHorario = horarios[horarios.length - 1] || '';
  const horaDaBolha = horarios.length >= 2 || (ultimoHorario && !/^\d:\d{2}$/.test(ultimoHorario)) ? ultimoHorario : '';
  const antesDaHora = horaDaBolha ? horarios.slice(0, -1) : horarios;
  // 05/12/2026: antes de a duração carregar, a bolha mostrou a hora duas vezes ('18:37' e '18:37') e saiu 'um áudio de 18:37 às 18:37'
  const duracaoLida = antesDaHora.filter(h => h !== horaDaBolha).pop() || '';
  const arquivoDoAudio = tocador ? (tocador.currentSrc || tocador.src || '') : '';
  resultado.push({
    id: id,
    meta: copia ? copia.getAttribute('data-pre-plain-text') : '',
    texto: texto,
    entrega: !!tiques || !!el.querySelector('.message-out') || !!el.closest('.message-out'),
    lado: ladoDa(el),
    audio: audio,
    duracao: soDuracao ? texto.trim() : audio ? duracaoLida : '',
    hora: horaDaBolha,  // O áudio e a foto sem legenda não trazem a data (nem o data-pre-plain-text): só esta hora
    dia: diaAcima(el),  // E o dia vem do separador da conversa acima deles
    so_duracao: soDuracao,
    audio_src: arquivoDoAudio.startsWith('blob:') ? arquivoDoAudio : '',
    chamada: /chamada de (voz|v[ií]deo) perdida|missed (voice|video) call/i.test(textoTodo),
    previa_link: /https?:\/\/|www\.|lnkd\.in/i.test(texto) ? (el.innerText || '').replace(texto, '') : '',  // Título da página do link
    ler_mais: lerMais(el) || /…\s*$/.test(texto),
    imagem: completa ? completa.src : '',
    imagem_carregando: !completa && imagens.some(i => (i.src || '').startsWith('data:image') && i.naturalWidth >= 30),
    enviada_por_mim: id.startsWith('true_') || !!el.querySelector('.message-out') || !!el.closest('.message-out') || !!tiques,
  });
}
return resultado;
"""
# Para o diagnóstico da foto presa: a página está visível e com foco? (minimizada, ela fica 'hidden' e o WhatsApp Web não baixa as fotos)
_JS_ESTADO_DA_PAGINA = "return document.visibilityState + (document.hasFocus() ? ', com foco' : ', sem foco');"
# Canário: ao abrir o WhatsApp Web, as partes da página que o app usa estão lá? Só lê, nada clica
_JS_CANARIO = r"""
const visivel = e => !!e && e.getClientRects().length > 0;
return {lista: visivel(document.querySelector('#pane-side')), conversa: visivel(document.querySelector('#main')),
        mensagens: document.querySelectorAll('#main [data-id]').length, caixa: visivel(document.querySelector("footer [contenteditable='true']")),
        anexar: visivel(document.querySelector('footer [aria-label="Anexar"], footer [aria-label="Attach"], footer [data-icon*="attach"], footer [data-icon*="plus"]'))};
"""
_JS_EXPANDIR = r"""
const el = document.querySelector('#main [data-id="' + CSS.escape(arguments[0]) + '"]');
const LER_MAIS = /^(ler mais|leia mais|read more|mostrar mais|ver mais|leer más)\s*…?$/i;
const botao = el && Array.from(el.querySelectorAll('[role="button"], span, div, a, button'))
    .find(b => (b.children.length === 0 || b.getAttribute('role') === 'button') && LER_MAIS.test((b.innerText || b.textContent || '').trim()));
if (!botao) return false;
botao.click();
return true;
"""
# Mensagem que continua cortada em '…' depois de tentar o 'Ler mais': como é o fim da bolha (marcas e rótulos; do texto, só palavras soltas
# curtas sem número, como 'Ler mais'), para o app aprender o botão de verdade pelo log
_JS_FIM_DA_BOLHA = r"""
const el = document.querySelector('#main [data-id="' + CSS.escape(arguments[0]) + '"]');
if (!el) return '';
const folhas = Array.from(el.querySelectorAll('*')).filter(f => f.children.length === 0);
return folhas.slice(-8).map(f => {
  const t = (f.textContent || '').trim();
  const curto = t.length <= 12 && /^[A-Za-zÀ-ú ]+$/.test(t) ? t : t.length + ' letras';
  const papel = f.getAttribute('role') ? '[role=' + f.getAttribute('role') + ']' : '';
  const rotulo = f.getAttribute('aria-label') ? '[aria-label=' + f.getAttribute('aria-label').slice(0, 30) + ']' : '';
  return f.tagName.toLowerCase() + papel + rotulo + ' "' + curto + '"';
}).join(' | ');
"""
# Sobe a conversa até o começo do que já carregou: o WhatsApp Web busca as mensagens anteriores. Se ele oferecer buscar as
# mais antigas no celular, aceita.
# A parte da página que rola as mensagens: o primeiro elemento acima delas com barra de rolagem
_JS_ROLAGEM_DA_CONVERSA = r"""
const primeira = document.querySelector('#main [data-id]');
let caixa = primeira && primeira.parentElement;
while (caixa && caixa !== document.body && !(caixa.scrollHeight > caixa.clientHeight + 5 && /auto|scroll/.test(getComputedStyle(caixa).overflowY))) {
  caixa = caixa.parentElement;
}
if (!caixa || caixa === document.body) return false;
"""
_JS_SUBIR_CONVERSA = _JS_ROLAGEM_DA_CONVERSA + r"""
caixa.scrollTop = 0;
const botao = Array.from(document.querySelectorAll('#main [role="button"], #main button')).find(b => /mensagens (mais )?antigas|older messages/i.test(b.innerText || ''));
if (botao) botao.click();
return true;
"""
_JS_DESCER_CONVERSA = _JS_ROLAGEM_DA_CONVERSA + r"""
caixa.scrollTop = caixa.scrollHeight;
return true;
"""
_JS_ULTIMA_MENSAGEM = r"""
const ultima = Array.from(document.querySelectorAll('#main [data-id]')).pop();
return ultima ? ultima.getAttribute('data-id') : '';
"""
# Foto antiga só baixa quando aparece na tela: rola até a mensagem e devolve a imagem, se já baixou. Rola só o necessário e só se
# ela ainda não está na tela: rolar de novo a cada olhada chega na ponta da conversa, e o WhatsApp troca as mensagens da página
_JS_MOSTRAR_MENSAGEM = r"""
const el = document.querySelector('#main [data-id="' + CSS.escape(arguments[0]) + '"]');
if (!el) return '';
el.scrollIntoView({block: 'nearest'});
const foto = Array.from(el.querySelectorAll('img')).find(i => (i.src || '').startsWith('blob:') && i.naturalWidth >= 200);
return foto ? foto.src : '';
"""
# Como é a bolha de um áudio na página (para o log, uma vez por abertura): só os ícones, os papéis e se há o arquivo, sem texto nem nomes
_JS_DIAGNOSTICO_AUDIO = r"""
const el = document.querySelector('#main [data-id="' + CSS.escape(arguments[0]) + '"]');
if (!el) return '';
const partes = new Set();
for (const f of el.querySelectorAll('*')) {
  const icone = f.getAttribute('data-icon');
  if (icone) partes.add('ícone ' + icone);
  const papel = f.getAttribute('role');
  if (papel) partes.add('papel ' + papel);
  if (f.tagName === 'AUDIO') partes.add('audio ' + (((f.currentSrc || f.src || '').split(':')[0]) || 'sem arquivo'));
  const rotulo = f.getAttribute('aria-label') || '';
  if (/voz|[aá]udio|reproduzir|pausar|velocidade|voice|play|pause|speed/i.test(rotulo) && rotulo.length < 40 && !/\d|@/.test(rotulo)) {
    partes.add('rótulo ' + rotulo);  // Só os rótulos do player (sem número nem e-mail): nada de nomes
  }
}
partes.add('horários ' + ((((el.innerText || '').match(/\b\d{1,2}:\d{2}\b/g)) || []).join(' e ') || 'nenhum'));  // A duração e a hora da bolha
partes.add('texto selecionável ' + (el.querySelector('span.selectable-text') ? 'sim' : 'não'));
partes.add('data-pre-plain-text ' + (el.querySelector('[data-pre-plain-text]') ? 'sim' : 'não'));
return Array.from(partes).slice(0, 30).join(', ');
"""
_JS_TEXTO = r"""
const el = document.querySelector('#main [data-id="' + CSS.escape(arguments[0]) + '"]');
const copia = el && el.querySelector('[data-pre-plain-text]');
const corpo = el && (el.querySelector('span.selectable-text') || (copia && copia.querySelector('span[dir]')) || copia);
return corpo ? corpo.innerText : '';
"""
# Clique pelo JavaScript (quando um aviso do WhatsApp cobre a lista): o evento sobe até quem abre a conversa
_JS_CLICAR = r"""
const alvo = arguments[0];
for (const tipo of ['mousedown', 'mouseup', 'click']) {
  alvo.dispatchEvent(new MouseEvent(tipo, {bubbles: true, cancelable: true, view: window}));
}
"""
_JS_TITULO = r"""
const cabecalho = document.querySelector('#main header');
// Em conta comercial o nome vem sem title, e o único span com title é o rótulo logo abaixo dele: vale o primeiro da tela
const nome = cabecalho && cabecalho.querySelector('span[title], span[dir="auto"]');
return nome ? (nome.getAttribute('title') || nome.innerText || '') : '';
"""
_JS_BAIXAR_IMAGEM = r"""
const url = arguments[0], concluir = arguments[arguments.length - 1];
fetch(url).then(r => r.blob()).then(b => {
  const leitor = new FileReader();
  leitor.onload = () => concluir(leitor.result);
  leitor.onerror = () => concluir('');
  leitor.readAsDataURL(b);
}).catch(() => concluir(''));
"""
# --- Envio pela URL de envio ---
# Estado da conversa aberta: "pronto" (caixa de mensagem), "invalido" (número sem WhatsApp), "login" (QR Code) ou "carregando"
_JS_ESTADO_ENVIO = r"""
const corpo = document.body ? document.body.innerText : '';
if (/url (é|e) inv[aá]lido|url is invalid|n[uú]mero de telefone[^.]{0,60}inv[aá]lido/i.test(corpo)) return 'invalido';
if (document.querySelector('footer [contenteditable="true"]')) return 'pronto';
if (!document.querySelector('#pane-side') && document.querySelector('canvas')) return 'login';
return 'carregando';
"""
_JS_BOTAO_ANEXAR = r"""
const alvo = document.querySelector('footer [aria-label="Anexar"], footer [title="Anexar"], footer [aria-label="Attach"], footer [title="Attach"], ' +
    'footer [data-icon="plus"], footer [data-icon="plus-rounded"], footer [data-icon="clip"], footer [data-icon*="attach"]');
return alvo ? (alvo.closest('button, [role="button"]') || alvo) : null;
"""
# Item "Documento" do menu de anexar (botão com role="menuitem" e o rótulo no aria-label)
_JS_ITEM_DOCUMENTO = r"""
return Array.from(document.querySelectorAll('[role="menuitem"], [role="menu"] button, li[role="button"], li button'))
    .find(e => e.getClientRects().length > 0 && /^documentos?$|^documents?$/i.test((e.getAttribute('aria-label') || e.innerText || '').trim())) || null;
"""
# O WhatsApp Web cria o campo de arquivo na hora e chama .click(), que abriria a janela do Windows. Enquanto o app
# escolhe o arquivo, esse .click() só guarda o campo (o restante da página continua igual)
_JS_SEGURAR_ARQUIVO = r"""
window.__autocandidatoArquivo = null;
HTMLInputElement.prototype.click = function () {
  if (this.type === 'file') { window.__autocandidatoArquivo = this; return; }
  return HTMLElement.prototype.click.apply(this, arguments);
};
"""
_JS_SOLTAR_ARQUIVO = r"""
delete HTMLInputElement.prototype.click;
window.__autocandidatoArquivo = null;
"""
_JS_ARQUIVO_SEGURADO = "return window.__autocandidatoArquivo || null;"
# Plano B: o arquivo entra como se fosse colado na caixa de mensagem (o WhatsApp abre a mesma prévia)
_JS_COLAR_ARQUIVO = r"""
const [caixa, nome, base64, tipo] = arguments;
const dados = new DataTransfer();
dados.items.add(new File([Uint8Array.from(atob(base64), c => c.charCodeAt(0))], nome, {type: tipo}));
caixa.focus();
caixa.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dados, bubbles: true, cancelable: true}));
"""
# O menu de anexar tem uma entrada de arquivo para fotos/vídeos e outra para documentos (accept="*")
_JS_ENTRADA_DOCUMENTO = r"""
const entradas = Array.from(document.querySelectorAll('input[type="file"]'));
return entradas.find(e => (e.getAttribute('accept') || '') === '*') ||
       entradas.find(e => !/image|video/.test(e.getAttribute('accept') || '')) || null;
"""
# Confere se a página está desenhando: true no próximo quadro da tela, false se ele não vier
_JS_TEM_QUADRO = r"""
const fim = arguments[arguments.length - 1];
requestAnimationFrame(() => fim(true));
setTimeout(() => fim(false), 3000);
"""
# Botão de enviar da prévia do anexo ("Enviar 1 item selecionado" ou "Enviar mídia"), já habilitado: o WhatsApp só libera
# depois de processar o arquivo. O botão da caixa de mensagem (marcada pelo app), a lista e as mensagens ficam de fora.
_JS_BOTAO_ENVIAR_ANEXO = r"""
const visiveis = Array.from(document.querySelectorAll('[aria-label], [data-icon*="send"]'))
    .filter(e => /^(enviar|send)\b/i.test((e.getAttribute('aria-label') || '').trim()) || /send/.test(e.getAttribute('data-icon') || ''))
    .filter(e => e.getClientRects().length > 0 && !e.closest('#side, [data-id], [aria-disabled="true"]'))
    .filter(e => { const rodape = e.closest('footer'); return !(rodape && rodape.querySelector('[data-autocandidato="caixa"]')); });
const alvo = visiveis[visiveis.length - 1];
return alvo ? (alvo.closest('button, [role="button"]') || alvo) : null;
"""
# Botão de enviar ao lado da caixa de mensagem (quando o Enter não envia)
_JS_BOTAO_ENVIAR_TEXTO = r"""
const caixa = document.querySelector('footer [contenteditable="true"]');
const rodape = caixa && caixa.closest('footer');
const botao = rodape && Array.from(rodape.querySelectorAll('[data-icon*="send"], [aria-label="Enviar"], [aria-label="Send"]'))
    .find(e => e.getClientRects().length > 0);
return botao ? (botao.closest('button, [role="button"]') || botao) : null;
"""
# Campo de legenda da prévia do anexo: o que fala em legenda ou, senão, a última caixa de texto visível que não é a da conversa
_JS_CAMPO_LEGENDA = r"""
const visiveis = Array.from(document.querySelectorAll('[contenteditable="true"]'))
    .filter(e => e.getClientRects().length > 0 && !e.closest('#side') && e.getAttribute('data-autocandidato') !== 'caixa');
const rotulo = e => [e.getAttribute('aria-label'), e.getAttribute('aria-placeholder'), e.getAttribute('data-placeholder'),
                     e.getAttribute('title'), e.parentElement ? e.parentElement.innerText : ''].join(' ');
return visiveis.find(e => /legenda|caption/i.test(rotulo(e))) || visiveis[visiveis.length - 1] || null;
"""
# Só o campo que se apresenta como legenda: é onde dá para apertar Enter sem risco de sair texto sem o anexo
_JS_LEGENDA_DA_PREVIA = r"""
const rotulo = e => [e.getAttribute('aria-label'), e.getAttribute('aria-placeholder'), e.getAttribute('data-placeholder'),
                     e.getAttribute('title'), e.parentElement ? e.parentElement.innerText : ''].join(' ');
return Array.from(document.querySelectorAll('[contenteditable="true"]'))
    .find(e => e.getClientRects().length > 0 && !e.closest('#side') && e.getAttribute('data-autocandidato') !== 'caixa' &&
               /legenda|caption/i.test(rotulo(e))) || null;
"""
# Escreve o texto no fim da caixa como se fosse colado (o editor do WhatsApp aceita assim, inclusive emojis)
_JS_INSERIR_TEXTO = r"""
const caixa = arguments[0];
caixa.focus();
const selecao = window.getSelection();
selecao.selectAllChildren(caixa);
selecao.collapseToEnd();
document.execCommand('insertText', false, arguments[1]);
"""
_JS_LIMPAR = r"""
const caixa = arguments[0];
caixa.focus();
document.execCommand('selectAll', false, null);
document.execCommand('delete', false, null);
"""
_JS_IDS = r"""
return Array.from(document.querySelectorAll('#main [data-id]')).map(el => el.getAttribute('data-id'));
"""
# Mensagens que apareceram na conversa depois de `antes` (os ids de antes do envio), com os sinais de entrega
_JS_MENSAGENS_NOVAS = r"""
const antes = new Set(arguments[0]);
return Array.from(document.querySelectorAll('#main [data-id]'))
  .filter(el => !(el.parentElement && el.parentElement.closest('[data-id]')) && !antes.has(el.getAttribute('data-id')))
  .map(el => ({
    id: el.getAttribute('data-id'),
    texto: el.innerText || '',
    titulos: Array.from(el.querySelectorAll('[title]')).map(e => e.getAttribute('title') || ''),
    icones: Array.from(el.querySelectorAll('[data-icon]')).map(e => e.getAttribute('data-icon') || ''),
    rotulos: Array.from(el.querySelectorAll('[aria-label]')).map(e => (e.getAttribute('aria-label') || '').trim()).filter(r => r.length <= 40),
    progresso: !!el.querySelector('[role="progressbar"], progress'),
  }));
"""
# Textos da interface que podem trazer um aviso sobre a conta: janelas, faixas e o rodapé sem caixa de mensagem
# (o conteúdo das conversas e a lista de conversas ficam de fora)
_JS_AVISOS = r"""
const textos = [];
const pegar = el => {
  if (!el || el.closest('#pane-side') || el.closest('[data-id]')) return;
  const t = (el.innerText || '').trim();
  if (t && t.length <= 800) textos.push(t);
};
document.querySelectorAll('[role="dialog"], [role="alertdialog"], [role="alert"], [data-animate-modal-popup]').forEach(pegar);
const rodape = document.querySelector('#main footer');
if (rodape && !rodape.querySelector('[contenteditable="true"]')) pegar(rodape);
const lateral = document.querySelector('#side');
if (lateral) Array.from(lateral.children).forEach(filho => { if (filho.id !== 'pane-side' && !filho.querySelector('#pane-side')) pegar(filho); });
return textos;
"""
# Estrutura da tela quando um envio falha (sem o texto das mensagens e com os números trocados por 9)
_JS_DIAGNOSTICO = r"""
const forma = id => (id || '').replace(/[0-9]/g, '9').replace(/[A-F]{4,}/g, 'X').slice(0, 48);
const unicos = lista => Array.from(new Set(lista)).slice(0, 10);
const mensagens = Array.from(document.querySelectorAll('#main [data-id]')).slice(-3).map(el => ({
  id: forma(el.getAttribute('data-id')),
  icones: unicos(Array.from(el.querySelectorAll('[data-icon]')).map(e => e.getAttribute('data-icon'))),
  rotulos: unicos(Array.from(el.querySelectorAll('[aria-label]')).map(e => e.getAttribute('aria-label').trim()).filter(r => r.length <= 30)),
  classe: (/message-(in|out)/.exec(el.outerHTML) || [''])[0],
}));
const caixa = document.querySelector('footer [contenteditable="true"]');
return {
  mensagens: mensagens,
  caixa: caixa ? ((caixa.innerText || '').trim() ? 'com texto' : 'vazia') : 'não encontrada',
  rodape: unicos(Array.from(document.querySelectorAll('footer [data-icon], footer [aria-label]')).map(e => e.getAttribute('data-icon') || e.getAttribute('aria-label'))),
  janelas: Array.from(document.querySelectorAll('[role="dialog"], [data-animate-modal-popup]')).map(d => (d.innerText || '').slice(0, 100)),
  entradas_de_arquivo: Array.from(document.querySelectorAll('input[type="file"]')).map(e => e.getAttribute('accept')),
  menu: unicos(Array.from(document.querySelectorAll('[role="menuitem"]')).filter(e => e.getClientRects().length > 0).map(e => e.getAttribute('aria-label') || (e.innerText || '').slice(0, 30))),
  botoes_enviar: unicos(Array.from(document.querySelectorAll('[aria-label]')).filter(e => e.getClientRects().length > 0).map(e => e.getAttribute('aria-label')).filter(r => /^(enviar|send)/i.test(r))),
  caixas: unicos(Array.from(document.querySelectorAll('[contenteditable="true"]')).map(e => e.getAttribute('aria-placeholder') || e.getAttribute('aria-label') || 'sem rótulo')),
};
"""

# Conversas visíveis na lista: nome (ou número), mensagens não lidas e a última mensagem (e se foi você que mandou)
_JS_CONVERSAS = r"""
const SINAL_DE_ENTREGA = /(^|[-_])(check|dblcheck|tick|done|ack|time|clock|pending)([-_]|$)/i;
const seletor = '#pane-side [role="listitem"], #pane-side [role="row"]';
return Array.from(document.querySelectorAll(seletor))
  .filter(el => !(el.parentElement && el.parentElement.closest(seletor)))
  .map(el => {
    const titulos = Array.from(el.querySelectorAll('span[title]'));
    const rotulos = Array.from(el.querySelectorAll('[aria-label]')).map(e => e.getAttribute('aria-label') || '');
    const contagem = rotulos.map(r => r.match(/(\d+)\s+(?:mensage(?:m|ns)\s+n[aã]o\s+lidas?|unread\s+messages?)/i)).find(m => m);
    const marcada = rotulos.some(r => /marcada como n[aã]o lida|marked as unread/i.test(r));
    return {
      titulo: titulos.length ? titulos[0].getAttribute('title') || '' : '',
      nao_lidas: contagem ? Number(contagem[1]) : (marcada ? 1 : 0),
      ultima: titulos.length > 1 ? titulos[titulos.length - 1].getAttribute('title') || '' : '',
      ultima_minha: Array.from(el.querySelectorAll('[data-icon]')).some(e => SINAL_DE_ENTREGA.test(e.getAttribute('data-icon') || '')) ||
                    rotulos.some(r => /^\s*(você:|you:|lida|entregue|enviada|pendente|read|delivered|sent|pending)\s*$/i.test(r)),
    };
  })
  .filter(c => c.titulo);
"""
_JS_LINHA_DA_CONVERSA = r"""
const seletor = '#pane-side [role="listitem"], #pane-side [role="row"]';
return Array.from(document.querySelectorAll(seletor))
  .find(el => { const t = el.querySelector('span[title]'); return t && t.getAttribute('title') === arguments[0]; }) || null;
"""
_JS_ITEM_NAO_LIDA = r"""
return Array.from(document.querySelectorAll('[role="application"] li, [role="menu"] *, [role="menuitem"], li[role="button"], div[role="button"]'))
  .find(e => /^(marcar como n[aã]o lida|mark as unread)$/i.test((e.innerText || '').trim()) && e.getClientRects().length > 0) || null;
"""

# Metadados que o WhatsApp Web põe em cada mensagem: "[17:15, 27/10/2026] Rainha: "
_META = re.compile(r"\[(\d{1,2}):(\d{2})(?::\d{2})?\s*([AaPp][Mm])?,\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\]\s*(.*?):\s*$")


@dataclass
class Mensagem:
    id: str
    texto: str
    data: datetime | None
    remetente: str
    conversa: str
    imagem_b64: str | None = None
    mime_type: str = "image/jpeg"
    principal: bool = True  # False: veio de outra conversa (com 'Ler todas as conversas' ligado)
    audio_b64: str | None = None  # Áudio que a página já tinha baixado: vira texto antes da leitura da vaga
    audio_mime: str = "audio/ogg"
    audio_segundos: int | None = None


@dataclass
class EnvioWhatsApp:
    """Mensagem (e anexo) para a conversa de um número, ex.: o recrutador que pediu o currículo pelo WhatsApp."""
    numero: str  # DDD + número, só dígitos (ex.: 61900004333)
    texto: str
    anexo: str | None = None
    descricao: str = ""  # Ex.: o cargo, para os avisos na tela
    ao_concluir: Callable | None = None  # ao_concluir(ok, detalhe), chamado na thread do WhatsApp
    ao_adiar: Callable | None = None  # ao_adiar(motivo, quando): não pode sair agora (pausa, horário, limite)
    manual: bool = False  # Você mandou enviar: não espera horário nem limite
    titulo_conversa: str = ""  # O nome no topo da conversa, lido no envio (quem está salvo nos seus contatos aparece assim)
    resposta: bool = False  # Resposta do robô a quem escreveu para você: vale o horário e a pausa, não o limite de currículos
    conferir_antes: bool = False  # Você aprovou de longe (pelo celular): antes de enviar, confere se você já respondeu, como o robô sozinho
    ao_iniciar: Callable | None = None  # Chamado quando o envio começa de verdade (envio à prova de queda: não sai de novo sozinho)


# Sinais de entrega das suas mensagens. O WhatsApp Web troca os nomes dos ícones de tempos em tempos, então valem
# partes do nome (msg-check, wds-ic-check-double, msg-time, wds-ic-clock...) e os rótulos de acessibilidade.
_ICONE_PENDENTE = re.compile(r"(?:^|[-_])(?:time|clock|pending|schedule|upload|uploading|progress|cancel)(?:[-_]|$)", re.I)
_ICONE_ENTREGUE = re.compile(r"(?:^|[-_])(?:check|dblcheck|tick|done|ack|read|delivered|sent)(?:[-_]|$)", re.I)
_ROTULO_PENDENTE = re.compile(r"^(?:pendente|enviando|pending|sending)$", re.I)
_ROTULO_ENTREGUE = re.compile(r"^(?:enviada|entregue|lida|sent|delivered|read)$", re.I)


def situacao_da_mensagem(mensagem):
    """'pendente' (relógio ou carregando), 'enviada' (tique) ou 'sem_sinal' (nenhum sinal conhecido na tela)."""
    icones, rotulos = mensagem.get("icones") or [], mensagem.get("rotulos") or []
    if (mensagem.get("progresso") or any(_ICONE_PENDENTE.search(i) for i in icones)
            or any(_ROTULO_PENDENTE.match(r) for r in rotulos)):
        return "pendente"
    if any(_ICONE_ENTREGUE.search(i) for i in icones) or any(_ROTULO_ENTREGUE.match(r) for r in rotulos):
        return "enviada"
    return "sem_sinal"


def _normalizar(texto):
    return remover_acentos(texto or "").lower().strip()

def _nomes_do_dono():
    """Primeiro nome e nome completo do perfil usado no WhatsApp (é assim que as suas mensagens aparecem na conversa).
    Os outros perfis ficam de fora: podem ser de outras pessoas da conversa."""
    import modules.profile_manager as profile_mgr  # Import local para evitar importação circular
    perfis = profile_mgr.get_profiles_data()
    nome_perfil = (config_mgr.get_config().get("whatsapp_perfil") or "").strip()
    dados = perfis.get(nome_perfil) or perfis.get(profile_mgr.get_active_profile_name()) or {}
    return {_normalizar(dados[chave]) for chave in ("seu_primeiro_nome", "seu_nome_completo") if (dados.get(chave) or "").strip()}

def _tem_cara_de_vaga(texto):
    import modules.vagas_whatsapp as vagas  # Import local para evitar importação circular
    return vagas.tem_cara_de_vaga(texto)

def _previa_do_link(m, remetente):
    """O título que o WhatsApp mostra para um link, sem a hora nem o nome de quem mandou."""
    linhas = [l.strip() for l in (m.get("previa_link") or "").splitlines()]
    return "\n".join(l for l in linhas if l and l != remetente and not re.fullmatch(r"\d{1,2}:\d{2}(?:\s?[APap][Mm])?", l))

def _so_audio(m):
    """Mensagem de voz: o único texto da bolha é a duração (e o botão de tocar); sem legenda nem foto."""
    return bool(m.get("audio")) and not m.get("imagem") and not m.get("imagem_b64") and not re.search(r"[^\W\d_]{2,}", m.get("texto") or "")

def _pela_hora_da_bolha(hora, anterior, agora=None):
    """A data de um áudio, que não traz a data, só a hora na bolha: a primeira vez que essa hora aparece depois da mensagem de cima (as
    mensagens estão em ordem). Em 11/11/2026, o áudio das 13h57 herdava a hora da mensagem de cima (08h32). None sem mensagem de cima com
    data, sem hora que preste ou com uma hora que ainda não chegou: aí fica o jeito de sempre."""
    achado = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*(?:([AaPp])\.?\s*[Mm]\.?)?\s*", str(hora or ""))
    if not anterior or not achado:
        return None
    horas, minutos = int(achado.group(1)), int(achado.group(2))
    if achado.group(3):
        horas = horas % 12 + (12 if achado.group(3).lower() == "p" else 0)
    if horas > 23 or minutos > 59:
        return None
    data = anterior.replace(hour=horas, minute=minutos, second=0, microsecond=0)
    if data < anterior.replace(second=0, microsecond=0):
        data += timedelta(days=1)  # Passou da meia-noite
    return data if data <= (agora or datetime.now()) + timedelta(minutes=2) else None

_DIAS_DA_SEMANA = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

def _dia_do_separador(texto, hoje):
    """O dia de um separador da conversa: 'HOJE', 'ONTEM', o dia da semana (o WhatsApp usa para os últimos dias) ou '04/12/2026'. None se
    não for um separador."""
    t = _normalizar(texto).replace("-feira", "")
    if t in ("hoje", "today"):
        return hoje
    if t in ("ontem", "yesterday"):
        return hoje - timedelta(days=1)
    if t in _DIAS_DA_SEMANA or t in _WEEKDAYS:
        semana = _DIAS_DA_SEMANA.index(t) if t in _DIAS_DA_SEMANA else _WEEKDAYS.index(t)
        return hoje - timedelta(days=(hoje.weekday() - semana - 1) % 7 + 1)  # O mais recente antes de hoje
    achado = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})", t)
    if not achado:
        return None
    dia, mes, ano = (int(g) for g in achado.groups())
    try:
        return date(ano + 2000 if ano < 100 else ano, mes, dia)
    except ValueError:
        return None

def _data_sem_meta(m, anterior, agora=None):
    """A data da foto sem legenda ou do áudio, que não trazem a data, só a hora na bolha: o dia vem do separador da conversa acima deles e a
    hora, da bolha; sem o separador na página, vale a hora da bolha depois da mensagem de cima. Em 05/12/2026, quatro fotos de vaga da Rainha
    ficaram com a data da mensagem de texto de cima (04/12 08:59), 30 horas antes: com mais de 48 horas, elas seriam puladas como antigas, sem
    ninguém ver. None: fica a data da mensagem de cima, como antes."""
    agora = agora or datetime.now()
    dia = _dia_do_separador(m.get("dia"), agora.date())
    if dia and dia <= agora.date() and (anterior is None or dia >= anterior.date()):  # Em ordem: o separador nunca volta antes da de cima
        inicio = datetime.combine(dia, datetime.min.time())
        data = _pela_hora_da_bolha(m.get("hora"), inicio, agora)
        if data and (anterior is None or data >= anterior.replace(second=0, microsecond=0)):
            return data
        if anterior is None or anterior.date() < dia:
            return inicio  # Sem a hora na bolha: o começo do dia do separador, mais perto do certo que o dia da mensagem de cima
    return _pela_hora_da_bolha(m.get("hora"), anterior, agora)

def _chave_do_conteudo(texto, imagem_b64, audio_b64=None):
    """Identifica o conteúdo (texto, imagem ou áudio) para não analisar a mesma vaga duas vezes."""
    import hashlib
    texto = re.sub(r"\s+", " ", _normalizar(texto))
    if len(texto) >= 40:
        return "conteudo:" + hashlib.sha1(texto.encode("utf-8")).hexdigest()
    if imagem_b64 and not texto:
        return "imagem:" + hashlib.sha1(imagem_b64.encode("ascii", "ignore")).hexdigest()
    if audio_b64 and not texto:
        return "audio:" + hashlib.sha1(audio_b64.encode("ascii", "ignore")).hexdigest()
    return None

CHAVE_MEUS_NOMES = "whatsapp_meus_nomes"  # Como as suas mensagens aparecem no WhatsApp, aprendido pelo texto que o app mandou

def _nomes_aprendidos():
    try:
        return set(json.loads(cand_db.meta_obter(CHAVE_MEUS_NOMES) or "[]"))
    except Exception:  # Banco ainda não aberto ou valor estragado: começa sem nomes aprendidos
        return set()

def _texto_comparavel(texto):
    """Texto para reconhecer uma mensagem sua: sem acentos, sem os caracteres invisíveis de direção que o WhatsApp põe na legenda
    (em 03/11/2026 ela começava com U+202A) e só com letras e números."""
    texto = "".join(c for c in texto or "" if unicodedata.category(c) != "Cf")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", remover_acentos(texto).lower()).split())

def e_texto_enviado(texto, enviados):
    """True se a mensagem (ou a prévia dela na lista de conversas) é um texto que o app mandou: a legenda do currículo, o follow-up ou a
    resposta do robô. Em 03/11/2026 a legenda do currículo chegou sem nenhum sinal de 'enviada por mim' (nem tiques nem classe) e virou
    'resposta do recrutador' em 9 conversas: o texto é o sinal que não depende de como o WhatsApp Web desenha a página."""
    alvo = _texto_comparavel(texto)
    if len(alvo) < 8:
        return False
    for enviado in enviados:
        base = _texto_comparavel(enviado)
        if base and (alvo == base or (min(len(alvo), len(base)) >= 20 and (alvo in base or base in alvo))):
            return True
    return False

def lembrar_meu_nome(remetente):
    """Você disse que uma mensagem era sua: o nome com que ela aparece passa a contar como seu (no monitor aberto e nas próximas sessões)."""
    nome = _normalizar(remetente)
    if not nome or normalizar_telefone(remetente):
        return False
    nomes = _nomes_aprendidos() | {nome}
    cand_db.meta_salvar(CHAVE_MEUS_NOMES, json.dumps(sorted(nomes), ensure_ascii=False))
    if _monitor_atual is not None:
        _monitor_atual._nomes_proprios.add(nome)
    return True

# Avisos do próprio WhatsApp dentro da conversa: não são do recrutador nem seus (em 05/11/2026, o da conta comercial virou "Quem escreveu?")
_AVISO_DO_WHATSAPP = re.compile(
    r"esta empresa (?:agora )?(?:usa|trabalha com) (?:um servico seguro da meta|outras empresas)|this business (?:now )?uses a secure service"
    r"|(?:as )?mensagens e (?:as )?(?:ligacoes|chamadas) sao protegidas com a criptografia|messages and calls are end-to-end encrypted"
    r"|esta conversa e com uma conta comercial|this chat is with a business account|^(?:esta )?mensagem (?:foi )?apagada$|^this message was deleted$"
    r"|^voce apagou esta mensagem$|aguardando (?:esta )?mensagem|waiting for this message|mensagens temporarias (?:foram )?(?:ativadas|desativadas)"
    r"|(?:ativou|desativou|ligou|desligou) as mensagens temporarias|mudou (?:o numero|para um novo numero)|changed (?:their phone number|to a new number)"
    r"|^voce (?:bloqueou|desbloqueou) (?:este )?contato|^you (?:blocked|unblocked) this contact")

# Enquanto o contato escreve ou grava, a prévia da lista (e às vezes a conversa) mostra isso no lugar da última mensagem
_STATUS_DA_CONVERSA = re.compile(r"^(?:digitando|gravando(?: um)? audio|typing|recording audio|escribiendo)\W*$")

def e_status_da_conversa(texto):
    """'digitando…' e 'gravando áudio…' não são mensagem (em 09/11/2026 um 'digitando...' virou um 'Quem escreveu?')."""
    sem_marcas = "".join(c for c in texto or "" if unicodedata.category(c) != "Cf")  # As marcas invisíveis de direção do WhatsApp
    return bool(_STATUS_DA_CONVERSA.match(" ".join(remover_acentos(sem_marcas).lower().split())))

def e_aviso_do_whatsapp(texto):
    """True para os avisos que o WhatsApp mostra no meio da conversa (conta comercial, criptografia, mensagem apagada, número novo...)."""
    return bool(_AVISO_DO_WHATSAPP.search(_texto_comparavel(texto)))

_PONTUACAO_SOLTA = re.compile(r"^\s*[\]\)}>»]+\s*(?=\S)")

def limpar_texto_recebido(texto):
    """O texto do recrutador como ele escreveu: sem as marcas invisíveis de direção, sem pontuação solta no começo (em 05/11/2026 uma
    resposta automática chegou como ']' seguido do texto) e sem linhas em branco repetidas."""
    texto = "".join(c for c in texto or "" if unicodedata.category(c) != "Cf")
    texto = _PONTUACAO_SOLTA.sub("", texto)
    return re.sub(r"\n\s*\n(\s*\n)+", "\n\n", texto).strip()

def tem_marca_de_mensagem_sua(texto):
    """Dentro da conversa, em 03/11/2026, as suas mensagens (as 9 legendas do currículo e um 'Sim!') começavam com o caractere invisível
    de direção U+202A; as dos recrutadores, não. Só vale para o texto da mensagem aberta: na lista de conversas, a prévia de TODA mensagem
    vem entre U+202A e U+202C (as marcas guardadas em 03/11 mostram isso), e a 4.5.0, que olhava a prévia, deixou de ler todos os recrutadores."""
    return (texto or "").startswith("\u202a")

def textos_enviados(candidatura):
    """O que o app já mandou para esse contato: a mensagem com o currículo, o follow-up e as respostas do robô."""
    textos = [envio["mensagem"] for envio in cand_db.envios_da_candidatura(candidatura["id"]) if envio.get("mensagem")]
    textos += [linha["resposta"] for linha in cand_db.robo_da_candidatura(candidatura["id"]) if linha["resposta"]]
    if candidatura.get("followups_enviados"):
        try:
            import modules.email_manager as email_mgr  # Imports locais: o follow-up usa o e-mail, que importa o WhatsApp
            import modules.followup as followup
            textos.append(followup.mensagem_followup_whatsapp(candidatura, email_mgr._dados_perfil_ativo() or {}))
        except Exception:
            pass
    return textos

def mesmo_numero(a, b):
    """'61900004837' e '6100004837' (sem o 9 da frente) são o mesmo celular para o WhatsApp."""
    return bool(a and b) and (a == b or (a[:2] == b[:2] and a[-8:] == b[-8:]))

def _chave_da_previa(conversa):
    """A marca de 'a última mensagem desta conversa já foi lida' (o número ou o nome da conversa e a prévia)."""
    import hashlib
    titulo = conversa["titulo"]
    return f"previa:{normalizar_telefone(titulo) or _normalizar(titulo)}:" + hashlib.sha1(_normalizar(conversa["ultima"]).encode("utf-8")).hexdigest()[:16]

def candidatura_da_conversa(titulo, recrutadores):
    """A candidatura do dono da conversa: pelo número ou, se ele está salvo nos contatos, pelo nome guardado no envio."""
    numero, nome = normalizar_telefone(titulo), _normalizar(titulo)
    return next((c for c in recrutadores if mesmo_numero(numero, c["destinatario"][len(cand_db.PREFIXO_WHATSAPP):])
                 or (nome and nome == _normalizar(c.get("contato_whatsapp")))), None)

# Põe a marca no começo do título e a mantém lá quando o WhatsApp Web muda o título (o número de não lidas, por exemplo)
_JS_MARCAR_JANELA = r"""
const marca = arguments[0];
const aplicar = () => { if (!document.title.startsWith(marca)) document.title = marca + document.title; };
aplicar();
if (!window.__marcaDoApp) {
  window.__marcaDoApp = new MutationObserver(aplicar);
  window.__marcaDoApp.observe(document.head || document.documentElement, {childList: true, subtree: true, characterData: true});
}
"""

def _espera_voce_dizer_a_vaga(titulo):
    """A conversa virou '🔎 Recrutador novo?' e espera você dizer de qual vaga é (ou já foi ligada): é das respostas, não um anúncio. Depois
    de 'não é recrutador', ela volta a ser lida como as outras conversas."""
    sugerida = cand_db.possivel_recrutador_do_contato("WhatsApp", titulo)
    return bool(sugerida) and sugerida["decisao"] != vinculo.NAO_E

def interpretar_meta(meta):
    """'[17:15, 27/10/2026] Rainha: ' -> (datetime, 'Rainha'). Aceita também o formato americano (AM/PM, mês/dia)."""
    achado = _META.search(meta or "")
    if not achado:
        return None, ""
    hora, minuto, ampm, primeiro, segundo, ano, remetente = achado.groups()
    hora, ano = int(hora), int(ano) + (2000 if int(ano) < 100 else 0)
    if ampm:
        hora = hora % 12 + (12 if ampm.lower() == "pm" else 0)
        mes, dia = int(primeiro), int(segundo)
    else:
        dia, mes = int(primeiro), int(segundo)
    try:
        return datetime(ano, mes, dia, hora, int(minuto)), remetente.strip()
    except ValueError:
        return None, remetente.strip()

def criar_driver(pasta_perfil=None, headless=False, aviso_de_automacao=False):
    """Chrome controlado pelo Selenium. Sem ChromeDriver configurado, o Selenium Manager baixa a versão compatível.
    Com aviso_de_automacao, o Chrome mostra a faixa de navegador controlado e avisa os sites disso: é o que os robôs do LinkedIn usam."""
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service as ChromeService

    os.environ.setdefault("SE_AVOID_STATS", "true")  # O Selenium Manager não manda estatísticas de uso para fora (plausible.io)
    cfg = config_mgr.get_config()
    chromedriver_path, chrome_binary = cfg.get("chromedriver_path"), cfg.get("chrome_binary_path")
    options = webdriver.ChromeOptions()
    options.add_argument(f"--user-data-dir={os.path.abspath(pasta_perfil or PASTA_PERFIL)}")
    options.add_argument("--lang=pt-BR")
    # Continua lendo as mensagens mesmo com a janela minimizada ou atrás de outras
    for argumento in ("--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows",
                      "--disable-renderer-backgrounding"):
        options.add_argument(argumento)
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1280,900")
    else:
        options.add_argument("--start-maximized")
    options.add_experimental_option("excludeSwitches", ["enable-logging"] if aviso_de_automacao else ["enable-automation", "enable-logging"])
    if chrome_binary and os.path.exists(chrome_binary):
        options.binary_location = chrome_binary
    if chromedriver_path and os.path.exists(chromedriver_path):
        from selenium.common.exceptions import SessionNotCreatedException
        try:
            return webdriver.Chrome(service=ChromeService(executable_path=chromedriver_path), options=options)
        except SessionNotCreatedException as e:
            # O Chrome se atualiza sozinho e o ChromeDriver baixado manualmente fica velho
            print_log(f"WhatsApp: o ChromeDriver configurado ('{chromedriver_path}') não funciona com este Chrome "
                      f"({_primeira_linha(e)}). Usando o download automático do Selenium.")
    return webdriver.Chrome(service=ChromeService(), options=options)

def _primeira_linha(erro):
    texto = (getattr(erro, "msg", None) or str(erro) or erro.__class__.__name__).strip()
    return texto.splitlines()[0][:200] if texto else erro.__class__.__name__

# Minutos entre as tentativas de abrir o Chrome quando algo o bloqueia por um tempo (em 09/11/2026, o Controle Inteligente de Aplicativos
# do Windows bloqueou o ChromeDriver das 12h27 às 14h49, e o WhatsApp ficou parado até você reabrir o app)
ESPERAS_PARA_ABRIR_MIN = (2, 5, 10, 15, 30)

# Segundos entre as tentativas de abrir a página do WhatsApp Web sem internet (o DNS caiu em 06/11/2026 às 11h06)
ESPERAS_SEM_INTERNET_SEG = (15, 30, 60, 120, 300)
_SEM_INTERNET = ("err_name_not_resolved", "err_internet_disconnected", "err_network_changed", "err_connection_reset", "err_connection_refused",
                 "err_connection_timed_out", "err_connection_closed", "err_address_unreachable", "err_timed_out", "err_proxy_connection_failed")

def sem_internet(erro):
    """O Chrome não conseguiu carregar a página por falta de internet (e não por um defeito do app)."""
    texto = str(getattr(erro, "msg", None) or erro).lower()
    return any(codigo in texto for codigo in _SEM_INTERNET)

def chrome_bloqueado_pelo_windows(erro):
    texto = str(getattr(erro, "msg", None) or erro).lower()
    return getattr(erro, "winerror", None) == 4551 or "winerror 4551" in texto or "controle de aplicativo" in texto or "application control" in texto

def perfil_preso(erro):
    """O Chrome não abriu porque outro Chrome está com o perfil do WhatsApp do app ('Chrome instance exited', 'user data directory is
    already in use', 'DevToolsActivePort')."""
    texto = str(getattr(erro, "msg", None) or erro).lower()
    return any(sinal in texto for sinal in ("chrome instance exited", "user data directory is already in use", "devtoolsactiveport"))

def _fechar_chrome_esquecido():
    """Fecha o Chrome que ficou aberto com o perfil do WhatsApp do app (de uma sessão que já acabou: a janela 'fechada' que continuou viva,
    escondida). Só ele: é o Chrome que o Windows diz que segura o arquivo de trava desse perfil; o seu Chrome usa outro perfil e nunca é
    tocado. True se fechou algum."""
    if sys.platform != "win32":
        return False
    import modules.manutencao as manutencao  # Import local: a manutenção também importa este módulo
    try:
        presos = manutencao.chrome_preso((PASTA_PERFIL,))
    except Exception as e:  # Sem conseguir procurar, segue com as tentativas de sempre
        print_log(f"WhatsApp: não deu para procurar o Chrome do app que ficou aberto ({e.__class__.__name__}).")
        return False
    if not presos:
        return False
    manutencao._encerrar(presos)
    print_log(f"WhatsApp: fechei o Chrome do app que tinha ficado aberto, escondido, segurando o perfil do WhatsApp ({len(presos)} processo(s)).")
    time.sleep(2)  # O Windows solta o perfil logo depois
    return True

def vale_tentar_abrir_de_novo(erro):
    """O Chrome pode abrir numa próxima tentativa? Não, se ele nem está instalado; sim, para bloqueio, perfil preso ou versão trocada."""
    texto = str(getattr(erro, "msg", None) or erro).lower()
    return not ("cannot find chrome binary" in texto or "no chrome binary" in texto)

def explicar_erro_chrome(erro, perfil="do WhatsApp"):
    """Traduz os erros mais comuns ao abrir o Chrome pelo Selenium. perfil: de qual robô é o Chrome ('do WhatsApp' ou 'do LinkedIn')."""
    texto = str(getattr(erro, "msg", None) or erro).lower()
    if chrome_bloqueado_pelo_windows(erro):
        return "o Windows (Controle Inteligente de Aplicativos) bloqueou o ChromeDriver por um tempo."
    if "user data directory is already in use" in texto or "devtoolsactiveport" in texto:
        return f"o perfil {perfil} já está aberto em outra janela do Chrome. Feche essa janela e tente de novo."
    if "chrome instance exited" in texto:  # O erro de 13/11/2026: o Chrome de antes continuava aberto, escondido, com o perfil
        return (f"o Chrome fechou logo ao abrir. Quase sempre é outra janela do Chrome do app (às vezes escondida) usando o perfil {perfil}. "
                f"Se continuar, {'pare o WhatsApp e ' if perfil == 'do WhatsApp' else ''}use Ferramentas > Reparar o app.")
    if "only supports chrome version" in texto or "this version of chromedriver" in texto:
        return "o ChromeDriver não é compatível com o seu Chrome. Deixe 'Caminho do ChromeDriver' vazio nas Configurações."
    if "cannot find chrome binary" in texto or "no chrome binary" in texto:
        return "o Google Chrome não foi encontrado. Instale o Chrome ou confira o caminho nas Configurações."
    return f"{erro.__class__.__name__}: {_primeira_linha(erro)}"


class MonitorWhatsApp:
    """Lê as mensagens novas de uma conversa do WhatsApp Web e chama `ao_receber(Mensagem)` para cada uma."""

    def __init__(self, nome_conversa, ao_receber, parar_evento=None, criar_driver=criar_driver, url=URL_WHATSAPP,
                 horas_retroativas=48, intervalo=10, minimizar=False, ao_mudar_status=None,
                 ja_processada=None, marcar_processada=None, url_envio=URL_ENVIO, fila_envios=None, so_enviar=False,
                 ao_responder=None, intervalo_respostas=INTERVALO_RESPOSTAS_SEG, manter_nao_lidas=True,
                 intervalo_varredura=INTERVALO_TODAS_AS_CONVERSAS_SEG, ao_contato_urgente=None, ao_autor_incerto=None,
                 ao_sugerir_vinculo=None):
        self.nome_conversa = (nome_conversa or "").strip()
        self.ao_receber = ao_receber
        self.parar = parar_evento or threading.Event()
        self.criar_driver = criar_driver
        self.url = url
        self.url_envio = url_envio
        self.fila_envios = _fila_envios if fila_envios is None else fila_envios
        self.so_enviar = so_enviar  # Sem conversa para monitorar: fecha quando a fila de envios esvaziar
        self.encerrando = False  # Fila vazia e sessão "só para enviar" fechando: um envio novo abre outra sessão
        self.horas_retroativas = horas_retroativas
        self.intervalo = intervalo
        self.minimizar = minimizar
        self.ao_mudar_status = ao_mudar_status
        self.ja_processada = ja_processada or cand_db.mensagem_whatsapp_processada
        self.marcar_processada = marcar_processada or cand_db.marcar_mensagem_whatsapp
        self.driver = None
        self._vistas = set()
        self._avisos = set()
        self._esperas_imagem = {}
        self._fotos_presas = {}  # Conversa principal: message_id -> quando a foto foi vista ainda borrada (time.monotonic)
        self._fotos_avisadas = set()  # Fotos presas que já foram para o log
        self._fotos_ativadas = {}  # message_id -> quando a página foi ativada por causa dela (time.monotonic)
        self._data_da_foto_avisada = False  # O diagnóstico da data da foto sem legenda vai para o log uma vez por abertura
        self._primeira_leitura = True
        self._nomes_proprios = _nomes_do_dono() | _nomes_aprendidos()  # "Tiago": o seu nome como aparece nas suas mensagens
        self.ao_responder = ao_responder  # ao_responder(candidatura, texto, data, message_id): resposta de recrutador
        self.intervalo_respostas = intervalo_respostas
        self.manter_nao_lidas = manter_nao_lidas
        self._proxima_conferencia = 0.0
        self.intervalo_varredura = intervalo_varredura
        self._proxima_varredura = 0.0
        self.ultima_falha = ""  # Tipo da última falha de envio (número sem WhatsApp não conta para a pausa)
        self.ultimo_titulo = ""  # Nome da conversa do último envio
        self._ultimo_risco = None  # Último aviso de conta em risco visto na tela (pausa uma vez por aviso)
        self._janela_mostrada = False  # O app mostrou a janela do Chrome só para terminar um anexo
        self._falhas_ao_abrir = {}  # Quantas vezes cada conversa não abriu
        self.leitura_antiga = None  # Data pedida na tela: no próximo ciclo, o monitor sobe a conversa até ela
        self._fila_antigas = deque()  # Mensagens antigas que nunca foram analisadas, esperando a vez
        self._na_fila_antiga = set()
        self.ao_contato_urgente = ao_contato_urgente  # ao_contato_urgente(candidatura, tipo, duração, data, message_id): áudio ou ligação perdida
        self.ao_autor_incerto = ao_autor_incerto  # ao_autor_incerto(candidatura, mensagem): mensagem sem autor certo
        self.pedido_de_fotografia = False  # Ferramentas > Fotografar o WhatsApp agora: sai na próxima volta do monitor
        self.ao_sugerir_vinculo = ao_sugerir_vinculo  # ao_sugerir_vinculo(sugestão): conversa de quem não recebeu currículo, com cara de recrutador
        self._fim_da_bolha_no_log = False  # O diagnóstico do 'Ler mais' vai para o log uma vez por sessão
        self._canario_feito = False
        self._autoteste_avisado = False

    def _e_mensagem_minha(self, m, remetente, nome_da_conversa=None):
        """Suas mensagens não são vagas. O WhatsApp atual não marca mais "enviada por mim" do jeito antigo, então
        também valem os tiques de entrega e o seu nome (o do perfil do app ou um já visto numa mensagem sua)."""
        nome = _normalizar(remetente)
        conversa = _normalizar(nome_da_conversa or self.nome_conversa)
        if m.get("enviada_por_mim"):
            if nome and nome != conversa:
                self._nomes_proprios.add(nome)  # Aprende como o seu nome aparece
            return True
        return bool(nome) and nome != conversa and conversa not in nome and nome in self._nomes_proprios

    def _aprender_meu_nome(self, remetente, titulo):
        """O nome numa mensagem que com certeza é sua (o texto é o que o app mandou) é o seu nome no WhatsApp: o que você escrever no
        celular para o recrutador também passa a ser reconhecido como seu."""
        nome = _normalizar(remetente)
        if (not nome or nome in self._nomes_proprios or normalizar_telefone(remetente) or nome == _normalizar(titulo)
                or nome == _normalizar(self.nome_conversa)):
            return
        self._nomes_proprios.add(nome)
        try:
            cand_db.meta_salvar(CHAVE_MEUS_NOMES, json.dumps(sorted(self._nomes_proprios - _nomes_do_dono()), ensure_ascii=False))
        except Exception as e:
            print_log(f"WhatsApp: não consegui guardar como as suas mensagens aparecem ({e}).")
        print_log(f"WhatsApp: as suas mensagens aparecem como '{remetente}' (aprendido pelo texto que o app mandou).")

    def _fotografar_se_pediram(self):
        """A fotografia limpa da página, pedida por você em Ferramentas: tirada aqui, na volta do monitor, para não disputar o Chrome."""
        if not self.pedido_de_fotografia:
            return
        self.pedido_de_fotografia = False
        if not fotografia.fotografar(self.driver, "whatsapp", "pedida por você"):
            print_log("WhatsApp: não deu para fotografar a página agora.")

    janela_fechada = False  # A janela do Chrome foi fechada com o WhatsApp ligado (e não pelo botão Parar)
    desistiu_de_abrir = ""  # O Chrome não abriu depois de todas as tentativas (o Windows bloqueando por um tempo): o porquê
    sem_login_desde = None  # Quando o WhatsApp Web passou a pedir o QR Code: o aviso e as linhas do log saem uma vez por saída da conta

    def _marcar_janela(self):
        """O título da janela (e da barra de tarefas) diz que ela é do app. A cada ciclo, porque um envio abre a página de novo."""
        try:
            self.driver.execute_script(_JS_MARCAR_JANELA, MARCA_DA_JANELA)
        except Exception:
            pass  # É só o título: nunca atrapalha o monitor

    def _status(self, texto):
        print_log(f"WhatsApp: {texto}")
        if self.ao_mudar_status:
            self.ao_mudar_status(texto)

    # --- Ciclo principal ---
    def executar(self):
        """Abre o Chrome e o WhatsApp Web e monitora até parar. O PC fica acordado desde já: em 10/12/2026 ele entrou em suspensão 12 s
        depois de 'abrindo o Chrome...' (o pedido só vinha com o Chrome aberto), e o WhatsApp só abriu 1 hora depois."""
        _manter_pc_acordado(True)
        try:
            self._abrir_e_monitorar()
        finally:
            _manter_pc_acordado(False)

    def _abrir_e_monitorar(self):
        from selenium.common.exceptions import WebDriverException
        self._status("abrindo o Chrome...")
        esperas = list(ESPERAS_PARA_ABRIR_MIN)
        liberou_o_perfil = False
        while True:
            try:
                self.driver = self.criar_driver()
                break
            except Exception as e:
                if not liberou_o_perfil and perfil_preso(e) and not self.parar.is_set():
                    liberou_o_perfil = True  # Uma vez por abertura: se não resolver, seguem as tentativas de sempre
                    if _fechar_chrome_esquecido():
                        self._status("o Chrome do WhatsApp de antes tinha ficado aberto, escondido: fechei e abro de novo.")
                        continue
                if not esperas or not vale_tentar_abrir_de_novo(e) or self.parar.is_set():
                    self._status(f"não foi possível abrir o Chrome: {explicar_erro_chrome(e)}")
                    if not esperas and vale_tentar_abrir_de_novo(e) and not self.parar.is_set():
                        self.desistiu_de_abrir = explicar_erro_chrome(e)  # Bloqueio que pode passar: o app tenta de novo mais tarde
                    self._cancelar_pendentes(MOTIVO_SEM_WHATSAPP)
                    return
                minutos = esperas.pop(0)  # A fila de envios espera junto: nada é cancelado enquanto há tentativa
                self._status(f"não foi possível abrir o Chrome agora ({explicar_erro_chrome(e)}). Tento de novo em {minutos} min.")
                if self.parar.wait(minutos * 60):  # Você parou o WhatsApp durante a espera: avisa o que ficou, como no Parar de sempre
                    self._cancelar_pendentes(MOTIVO_SEM_WHATSAPP)
                    self._status("parado.")
                    return
                self._status("abrindo o Chrome de novo...")
        try:
            self.driver.set_script_timeout(30)
            if not self._abrir_a_pagina() or not self._aguardar_login():
                return
            if self.minimizar:
                try:
                    self.driver.minimize_window()
                except WebDriverException:
                    pass
            falhas_seguidas = 0
            self._recarregar_em = time.monotonic() + RECARREGAR_A_CADA_SEG
            while not self.parar.is_set():
                try:
                    self._marcar_janela()
                    self._fotografar_se_pediram()
                    if self.nome_conversa:
                        self._recarregar_se_antiga()
                        self.verificar()
                        self._canario()
                        if self.leitura_antiga:
                            desde, self.leitura_antiga = self.leitura_antiga, None
                            self.ler_antigas(desde)
                        self._analisar_antigas()
                    self.enviar_pendentes()
                    if self.nome_conversa:
                        self.verificar_respostas()
                        self.verificar_outras_conversas()
                    falhas_seguidas = 0
                except WebDriverException as e:
                    if self._navegador_fechado(e):
                        print_log(f"WhatsApp (diagnóstico): o Chrome respondeu {e.__class__.__name__}: {_primeira_linha(e)}")
                        self._status("a janela do Chrome foi fechada. Monitoramento encerrado.")
                        self.janela_fechada = True
                        break
                    falhas_seguidas += 1
                    if falhas_seguidas == 1:
                        print_log(f"WhatsApp: erro temporário ({e.__class__.__name__}: {_primeira_linha(e)}); tentando de novo.")
                    if falhas_seguidas % FALHAS_ATE_RECARREGAR == 0:
                        self._recarregar(falhas_seguidas)
                except Exception as e:
                    print_log(f"Erro ao verificar o WhatsApp: {e}")
                with _trava_sessao:
                    if self.so_enviar and not self.nome_conversa and self.fila_envios.empty():
                        self.encerrando = True
                        break
                self._esperar_proximo_ciclo()
        except WebDriverException as e:
            if not self._navegador_fechado(e):
                raise
            print_log(f"WhatsApp (diagnóstico): o Chrome respondeu {e.__class__.__name__}: {_primeira_linha(e)}")
            self._status("a janela do Chrome foi fechada antes de o WhatsApp abrir. Monitoramento encerrado.")
            self.janela_fechada = True  # Fechada durante a abertura: o app abre de novo quando você estiver longe do PC
        finally:
            if not self.encerrando:  # Fechou antes de terminar (Parar, janela fechada, sem login): avisa o que ficou
                self._cancelar_pendentes(MOTIVO_SEM_WHATSAPP)
            try:
                self.driver.quit()
            except Exception:
                pass
            self._status("parado.")

    def _abrir_a_pagina(self):
        """Carrega o WhatsApp Web. Sem internet, tenta de novo algumas vezes antes de desistir. False se você parou no meio."""
        from selenium.common.exceptions import WebDriverException
        esperas = list(ESPERAS_SEM_INTERNET_SEG)
        while True:
            try:
                self.driver.get(self.url)
                return True
            except WebDriverException as e:
                if self._navegador_fechado(e) or not sem_internet(e) or not esperas:
                    raise
                espera = esperas.pop(0)
                self._status(f"sem internet para abrir o WhatsApp Web ({_primeira_linha(e)}). Tento de novo em {espera} s.")
                if self.parar.wait(espera):
                    return False

    def _recarregar(self, falhas):
        """O mesmo erro várias vezes seguidas: recarrega o WhatsApp Web (fecha avisos e telas presas) e entra de novo."""
        self._status(f"o WhatsApp Web travou ({falhas} erros seguidos). Recarregando a página...")
        try:
            self.driver.get(self.url)
            self._aguardar_login(continua_esperando=True)
        except Exception as e:
            print_log(f"WhatsApp: não foi possível recarregar a página ({e.__class__.__name__}).")

    def _recarregar_se_antiga(self):
        """Recarrega o WhatsApp Web de hora em hora, sem envio na fila: a página aberta há horas pode parar de receber mensagens sem erro
        nenhum. Em 11/12/2026 um convite de entrevista da manhã, para as 14h do mesmo dia, só apareceu para o app às 16:34, quando o
        WhatsApp dele foi reaberto (em 07/12, uma resposta das 07:39 só apareceu às 13:09). Sem internet, fica para a próxima hora: a página
        de agora se reconecta sozinha, e a nova seria a página de erro do Chrome."""
        from selenium.webdriver.common.by import By
        if time.monotonic() < self._recarregar_em or not self.fila_envios.empty():
            return
        self._recarregar_em = time.monotonic() + RECARREGAR_A_CADA_SEG
        if self.driver.execute_script("return navigator.onLine;") is False:
            return
        print_log("WhatsApp: recarregando a página, como a cada hora, para não perder mensagem nova.")
        self.driver.get(self.url)
        limite = time.monotonic() + ESPERA_AO_RECARREGAR_SEG
        while not self.driver.find_elements(By.CSS_SELECTOR, "#pane-side"):
            if self.driver.find_elements(By.CSS_SELECTOR, "canvas") or time.monotonic() > limite or self.parar.wait(1):
                return  # O QR Code e a página que não abriu ficam com o verificar(), que avisa e espera como sempre
        self.abrir_conversa()  # Sem outra linha 'monitorando a conversa' no log a cada hora

    def _esperar_proximo_ciclo(self):
        """Espera o intervalo entre as verificações, mas acorda na hora se chegar um envio para fazer."""
        import modules.supervisor as supervisor  # Import local: o supervisor só recebe o sinal de vida
        supervisor.batimento("Monitor do WhatsApp", self.intervalo * 4 + 120, f"conversa '{self.nome_conversa}'" if getattr(self, "nome_conversa", "") else "")
        import modules.energia as energia  # Import local: só a espera entre as verificações usa
        limite = time.monotonic() + self.intervalo * (energia.FATOR_DO_INTERVALO if energia.modo_economico() else 1)  # Na bateria fraca, confere menos
        while not self.parar.is_set() and self.fila_envios.empty() and time.monotonic() < limite:
            self.parar.wait(min(0.5, max(0.0, limite - time.monotonic())))

    @staticmethod
    def _navegador_fechado(erro):
        if sem_internet(erro):
            return False  # 'net::ERR_INTERNET_DISCONNECTED' é a internet que caiu, não a janela do Chrome fechada
        texto = f"{erro.__class__.__name__} {erro}".lower()
        return any(p in texto for p in ("nosuchwindow", "invalid session id", "not reachable", "disconnected", "no such window"))

    def _aguardar_login(self, continua_esperando=False):
        """Espera você escanear o QR Code. continua_esperando: o monitor segue ligado depois (ele chama de novo); senão, ele para."""
        from selenium.webdriver.common.by import By
        inicio, ja_esperava = time.monotonic(), self.sem_login_desde is not None  # Já avisou desta saída da conta: espera calado
        avisou_qr = ja_esperava
        while not self.parar.is_set() and time.monotonic() - inicio < TEMPO_MAX_LOGIN_SEG:
            if self.driver.find_elements(By.CSS_SELECTOR, "#pane-side"):
                self._status("conectado ao WhatsApp Web.")
                self.sem_login_desde = None
                return True
            if not avisou_qr and self.driver.find_elements(By.CSS_SELECTOR, "canvas"):
                self._status("escaneie o QR Code na janela do Chrome (no celular: WhatsApp > Aparelhos conectados).")
                avisou_qr, self.sem_login_desde = True, datetime.now()
            self.parar.wait(1)
        if not self.parar.is_set() and not ja_esperava:
            if avisou_qr:
                self._avisar_sem_login(continua_esperando)
            else:  # Sem QR Code na tela não era login: a página não carregou (24/11/2026: a internet caiu e o WhatsApp parou até o dia seguinte)
                self.desistiu_de_abrir = MOTIVO_NAO_CARREGOU
                self._status(f"{self.desistiu_de_abrir}. Ele tenta de novo mais tarde.")
        return False

    def _avisar_sem_login(self, continua_esperando):
        """O QR Code ficou TEMPO_MAX_LOGIN_SEG na tela sem ninguém escanear: avisa você (e-mail, Telegram e o canto da tela). Em 07/12/2026
        o WhatsApp Web saiu da conta às 03h43, e o app esperou até 13h07 sem avisar: as vagas da Rainha ficaram sem leitura."""
        import modules.notificacoes as notificacoes  # Import local, como no aviso do WhatsApp parado
        if continua_esperando:
            self._status(f"o QR Code está na tela desde {self.sem_login_desde:%H:%M} e ninguém escaneou. Avisei você; o app continua "
                         "esperando, sem repetir isto no log.")
            como = (f"abra a janela do Chrome '{MARCA_DA_JANELA.rstrip(' –')}' na barra de tarefas (o app continua esperando nela) e escaneie "
                    "o QR Code")
        else:
            self._status("tempo esgotado esperando o login no WhatsApp Web (ninguém escaneou o QR Code). Avisei você; para tentar de novo, "
                         "clique em Iniciar.")
            como = "clique em Iniciar na página do WhatsApp do app e escaneie o QR Code que aparecer na janela do Chrome"
        conversa = f"as vagas da conversa '{self.nome_conversa}' não estão sendo lidas, e " if self.nome_conversa else ""
        texto = (f"O WhatsApp Web do app saiu da sua conta e pede o QR Code desde {self.sem_login_desde:%d/%m às %H:%M}: {conversa}os envios "
                 f"pelo WhatsApp não saem. Para voltar, {como} com o celular (WhatsApp > Aparelhos conectados > Conectar um aparelho). "
                 "Se não foi você que saiu, confira o WhatsApp no celular.")
        notificacoes.notificar("📵 O WhatsApp do app pede o QR Code", texto, chave="whatsapp-qr")  # Um a cada 6 h: as aberturas só para enviar também param no QR

    # --- Conversa ---
    def conversa_aberta(self):
        return _normalizar(self.nome_conversa) in _normalizar(self.driver.execute_script(_JS_TITULO))

    def _clicar_na_lista(self):
        from selenium.common.exceptions import StaleElementReferenceException
        from selenium.webdriver.common.by import By
        alvo = _normalizar(self.nome_conversa)
        for _ in range(3):  # A lista do WhatsApp se redesenha o tempo todo: tenta de novo se o item "sumir"
            try:
                itens = [(e, _normalizar(e.get_attribute("title"))) for e in self.driver.find_elements(By.CSS_SELECTOR, "#pane-side span[title]")]
                escolhido = next((e for e, t in itens if t == alvo), None) or next((e for e, t in itens if alvo in t), None)
                if escolhido is None:
                    return False
                self._clicar(self._linha_de(escolhido))
                return True
            except StaleElementReferenceException:
                time.sleep(0.5)
        return False

    def _linha_de(self, elemento):
        """A linha inteira da conversa na lista: no WhatsApp atual, uma camada dela fica por cima do nome."""
        return self.driver.execute_script(
            "return arguments[0].closest('[data-testid=\"cell-frame-container\"], [role=\"listitem\"], [role=\"row\"]') || arguments[0];", elemento)

    def _clicar(self, elemento):
        """Clica como uma pessoa. Se algo estiver na frente (aviso do WhatsApp, menu aberto), fecha com Esc e tenta de
        novo; por último, clica pelo JavaScript (que não depende do que está por cima)."""
        from selenium.common.exceptions import ElementClickInterceptedException, ElementNotInteractableException
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys
        try:
            elemento.click()
            return
        except (ElementClickInterceptedException, ElementNotInteractableException) as e:
            na_frente = re.search(r"Other element would receive the click: (<[^>]{0,200}>?)", getattr(e, "msg", None) or str(e))
            self._avisar_uma_vez(f"WhatsApp: algo está na frente do que o app precisa clicar "
                                 f"({na_frente.group(1) if na_frente else _primeira_linha(e)}). Fechando com Esc e clicando de outro jeito.")
        ActionChains(self.driver).send_keys(Keys.ESCAPE).perform()
        time.sleep(0.4)
        try:
            elemento.click()
        except (ElementClickInterceptedException, ElementNotInteractableException):
            self.driver.execute_script(_JS_CLICAR, elemento)

    def _avisar_uma_vez(self, texto):
        if texto not in self._avisos:
            self._avisos.add(texto)
            print_log(texto)

    def _esperar_conversa(self, segundos=6):
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            if self.conversa_aberta():
                return True
            time.sleep(0.3)
        return False

    def abrir_conversa(self):
        """Abre a conversa pelo nome: direto da lista ou pela busca do WhatsApp."""
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        if self._clicar_na_lista() and self._esperar_conversa():
            return True
        for seletor in SELETORES_BUSCA:
            caixas = self.driver.find_elements(By.CSS_SELECTOR, seletor)
            if caixas:
                caixa = caixas[0]
                self._clicar(caixa)
                caixa.send_keys(Keys.CONTROL, "a")
                caixa.send_keys(Keys.DELETE)
                caixa.send_keys(self.nome_conversa)
                time.sleep(2)
                aberta = self._clicar_na_lista() and self._esperar_conversa()
                self._limpar_busca()  # Com a busca preenchida, a lista só mostraria essa conversa
                return aberta
        return self._abrir_pelo_atalho()

    def _abrir_pelo_atalho(self):
        """Plano alternativo: a caixa de busca mudou de jeito, mas o atalho de teclado do WhatsApp Web continua abrindo a busca."""
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys
        self._avisar_uma_vez("WhatsApp: não achei a caixa de busca (o WhatsApp Web pode ter mudado). Usando o atalho de teclado.")
        ActionChains(self.driver).key_down(Keys.CONTROL).key_down(Keys.ALT).send_keys("/").key_up(Keys.ALT).key_up(Keys.CONTROL).perform()
        time.sleep(0.5)
        ActionChains(self.driver).send_keys(self.nome_conversa).perform()
        time.sleep(2)
        return self._clicar_na_lista() and self._esperar_conversa()

    def _limpar_busca(self):
        """Apaga o texto da busca de conversas (a conversa aberta continua aberta e a lista volta a mostrar todas)."""
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        for seletor in SELETORES_BUSCA:
            for caixa in self.driver.find_elements(By.CSS_SELECTOR, seletor):
                try:
                    valor = caixa.get_attribute("value") if caixa.tag_name == "input" else caixa.text
                    if (valor or "").strip():
                        caixa.send_keys(Keys.CONTROL, "a")
                        caixa.send_keys(Keys.DELETE)
                except Exception:  # A busca se redesenhou: fica para a próxima verificação
                    pass
            if self.driver.find_elements(By.CSS_SELECTOR, seletor):
                return

    # --- Mensagens ---
    def _expandir(self, message_id):
        """Clica em "Ler mais" até a mensagem aparecer inteira (o e-mail costuma estar no final)."""
        for _ in range(6):
            if not self.driver.execute_script(_JS_EXPANDIR, message_id):
                break
            time.sleep(0.4)
        texto = self.driver.execute_script(_JS_TEXTO, message_id) or ""
        if texto.rstrip().endswith("…") and not self._fim_da_bolha_no_log:
            self._fim_da_bolha_no_log = True
            try:
                fim = self.driver.execute_script(_JS_FIM_DA_BOLHA, message_id) or ""
            except Exception:
                fim = ""
            print_log(f"WhatsApp (diagnóstico do Ler mais): uma mensagem continua cortada em '…'. Fim da bolha: {fim[:400] or '(vazio)'}.")
        return texto

    def _baixar_imagem(self, url):
        try:
            data_url = self.driver.execute_async_script(_JS_BAIXAR_IMAGEM, url)
        except Exception as e:
            print_log(f"WhatsApp: não foi possível baixar a imagem ({e.__class__.__name__}).")
            return None, None
        achado = re.match(r"data:([\w/+.-]+);base64,(.*)", data_url or "", re.S)
        return (achado.group(2), achado.group(1)) if achado else (None, None)

    def verificar(self):
        """Um ciclo: confere avisos sobre a conta, garante a conversa aberta, lê as mensagens e entrega as novas."""
        if self._desconectado():
            return
        self._checar_avisos()
        if not self.conversa_aberta():
            if not self.abrir_conversa():
                self._status(f"conversa '{self.nome_conversa}' não encontrada. Confira o nome nas Configurações.")
                return
            self._status(f"monitorando a conversa '{self.nome_conversa}'.")
            time.sleep(1.5)  # Tempo para as mensagens carregarem

        mensagens = self.driver.execute_script(_JS_LER_MENSAGENS) or []
        if not mensagens and not getattr(self, "_avisou_vazia", False):
            self._avisou_vazia = True
            print_log("WhatsApp: a conversa está aberta, mas nenhuma mensagem foi encontrada na página. Se a conversa tem "
                      "mensagens, o WhatsApp Web pode ter mudado de estrutura (os seletores do monitor precisariam de ajuste).")
        limite = datetime.now() - timedelta(hours=self.horas_retroativas)
        if mensagens and not self._conhecida(mensagens[0], limite):  # Chegou mais do que cabe na página: o resto está lá em cima
            mensagens = self._juntar_subindo(mensagens, lambda m, data: self._conhecida(m, limite, data))
        if not self.conversa_aberta():  # Você abriu outra conversa na janela do app enquanto ele lia (18/11/2026: um grupo virou 'a Rainha')
            print_log(f"WhatsApp: a janela saiu da conversa '{self.nome_conversa}' enquanto o app lia (outra conversa foi aberta?). "
                      "Nada foi lido desta vez; ele volta para a conversa no próximo ciclo.")
            return
        self._entregar_novas(mensagens, self.nome_conversa)
        self._primeira_leitura = False

    def _entregar_novas(self, mensagens, conversa, com_imagens=True, principal=True):
        """Entrega as mensagens novas da conversa aberta. Numa conversa que não é a principal, o que não tem cara de vaga é
        ignorado aqui mesmo: não vai para a IA nem para o log, e o recrutador falando com você (convite de entrevista) vai para as
        respostas, não para as vagas. Na conversa principal individual, mensagem com o nome de outra pessoa é de outra conversa: fica de fora."""
        limite = datetime.now() - timedelta(hours=self.horas_retroativas)
        ultima_data = None
        contato = _normalizar(conversa)
        # Conversa individual: as mensagens do contato vêm com o nome dele. Aparecendo outro nome, a janela estava em outra conversa (18/11/2026:
        # mensagens de um grupo de amigos foram lidas como da Rainha). Num grupo monitorado nenhuma mensagem tem o nome da conversa: nada muda
        individual = principal and bool(contato) and any(contato in _normalizar(interpretar_meta(m.get("meta"))[1]) for m in mensagens)
        de_outra_pessoa = 0
        for m in mensagens:
            if self.parar.is_set():
                break
            data, remetente = interpretar_meta(m.get("meta"))
            if not data:  # Foto sem legenda e áudio: o dia do separador da conversa e a hora da bolha
                data = _data_sem_meta(m, ultima_data)
                if (m.get("imagem") or m.get("imagem_carregando")) and not self._data_da_foto_avisada:  # Para conferir no WhatsApp de verdade
                    self._data_da_foto_avisada = True
                    print_log(f"WhatsApp (diagnóstico da data da foto): uma foto sem legenda de '{conversa}' mostrou a hora '{m.get('hora') or '-'}' e o "
                              f"separador de dia '{m.get('dia') or '-'}'" + (f": ficou com {data:%d/%m %H:%M}." if data else
                                                                            ": ficou com a data da mensagem de cima, como antes."))
            # Sem isso, a imagem herda a data da mensagem anterior (o WhatsApp exibe em ordem). Sem nenhuma data
            # por perto, a imagem conta como nova; numa outra conversa, só a última, para fotos antigas não irem para a IA
            nova = not self._primeira_leitura if principal else m is mensagens[-1]
            data = data or ultima_data or (datetime.now() if nova else None)
            ultima_data = data or ultima_data
            message_id = m.get("id")
            if message_id in self._vistas:
                continue
            if self._e_mensagem_minha(m, remetente, conversa):
                self._vistas.add(message_id)
                continue
            if individual and remetente and contato not in _normalizar(remetente):
                self._vistas.add(message_id)
                de_outra_pessoa += 1
                continue
            if self.ja_processada(message_id) or data is None or data < limite:
                self._vistas.add(message_id)  # Já processada ou antiga demais
                continue
            if com_imagens and m.get("imagem_carregando") and self._esperar_a_foto(message_id, principal, data, conversa):
                continue  # A imagem ainda está baixando; tenta no próximo ciclo
            so_com_voce = bool(remetente) and (_normalizar(remetente) == _normalizar(conversa) or bool(
                normalizar_telefone(remetente) and mesmo_numero(normalizar_telefone(remetente), normalizar_telefone(conversa))))
            if not principal and vinculo.fala_com_voce(m.get("texto"), self._primeiros_nomes(), so_com_voce=so_com_voce):
                self._vistas.add(message_id)
                self.marcar_processada(message_id)  # Nunca vira vaga: é resposta de recrutador
                self._convite_de_numero_novo(conversa, m.get("texto") or "")
                continue
            if not principal and not (com_imagens and m.get("imagem")) and not _tem_cara_de_vaga(m.get("texto")):
                self._vistas.add(message_id)
                continue
            if principal and _so_audio(m):
                self._vistas.add(message_id)
                self._entregar_audio(m, message_id, data, remetente or conversa, conversa)
                continue
            texto = (self._expandir(message_id) if m.get("ler_mais") else "") or m.get("texto") or ""
            if _tem_cara_de_vaga(texto) and _previa_do_link(m, remetente):
                texto = f"{texto}\n{_previa_do_link(m, remetente)}"
            if m.get("imagem_b64"):  # Guardada ao subir a conversa, enquanto a mensagem estava na página
                imagem_b64, mime_type = m["imagem_b64"], m.get("mime_type")
            else:
                imagem_b64, mime_type = self._baixar_imagem(m["imagem"]) if com_imagens and m.get("imagem") else (None, None)
            self._vistas.add(message_id)
            presa_desde = self._fotos_presas.pop(message_id, None)
            if imagem_b64 and presa_desde is not None and time.monotonic() - presa_desde >= MINUTOS_FOTO_PRESA * 60:
                print_log(f"WhatsApp: a foto de '{conversa}' ({data:%d/%m %H:%M}) baixou depois de {int((time.monotonic() - presa_desde) // 60)} minutos.")
            self._entregar(Mensagem(message_id, texto.strip(), data, remetente or conversa, conversa, imagem_b64, mime_type or "image/jpeg", principal))
        if de_outra_pessoa:
            print_log(f"WhatsApp: {de_outra_pessoa} mensagem(ns) com o nome de outra pessoa apareceram na conversa '{conversa}' e ficaram de fora "
                      "(a janela estava em outra conversa?). O texto delas não foi lido.")

    def _esperar_a_foto(self, message_id, principal, data, conversa):
        """A foto ainda é a miniatura borrada. True: a mensagem espera o próximo ciclo. Numa outra conversa, depois de 3 ciclos ela segue sem
        a foto, como sempre. Na conversa principal ela espera a foto o tempo que for: até a 5.0.2, depois de 3 ciclos ela era marcada como
        analisada sem a foto e a vaga nunca era lida (com a janela minimizada, o WhatsApp Web pode levar horas para baixar a foto). Passando
        de MINUTOS_FOTO_PRESA, uma linha de diagnóstico vai para o log, uma vez por foto."""
        esperas = self._esperas_imagem[message_id] = self._esperas_imagem.get(message_id, 0) + 1
        if not principal:
            return esperas <= 3
        desde = self._fotos_presas.setdefault(message_id, time.monotonic())
        self._carregar_a_foto_agora(message_id)
        if message_id not in self._fotos_avisadas and time.monotonic() - desde >= MINUTOS_FOTO_PRESA * 60:
            self._fotos_avisadas.add(message_id)
            print_log(f"WhatsApp (diagnóstico da foto): uma foto de '{conversa}'" + (f" ({data:%d/%m %H:%M})" if data else "")
                      + f" está há {MINUTOS_FOTO_PRESA} minutos sem baixar (página {self._estado_da_pagina()}" + (", janela minimizada" if self.minimizar else "")
                      + "). Ela não foi marcada como lida: o app lê a vaga quando a foto baixar.")
        return True

    def _carregar_a_foto_agora(self, message_id):
        """Opção em Configurações > WhatsApp (desligada): liga a página por alguns segundos para a foto presa baixar. Em troca, a conversa
        mostra os tiques azuis e você aparece online nesse instante. Só vale para a conversa principal."""
        if not config_mgr.get_config().get("whatsapp_carregar_fotos_presas"):
            return False
        ultima = self._fotos_ativadas.get(message_id)
        if ultima is not None and time.monotonic() - ultima < MINUTOS_ENTRE_ATIVACOES * 60:
            return False
        self._fotos_ativadas[message_id] = time.monotonic()
        self._pagina_ativa(True)
        try:
            time.sleep(SEGUNDOS_PARA_A_FOTO_BAIXAR)
        finally:
            self._pagina_ativa(False)
        print_log("WhatsApp: ativei a página por alguns segundos para a foto presa baixar (a conversa fica marcada como lida).")
        return True

    def _estado_da_pagina(self):
        try:
            return self.driver.execute_script(_JS_ESTADO_DA_PAGINA) or "?"
        except Exception:
            return "?"

    def _primeiros_nomes(self):
        return {nome.split()[0] for nome in self._nomes_proprios if nome}

    def _convite_de_numero_novo(self, titulo, texto):
        """Recrutador falando com você numa conversa que o app não liga a nenhuma candidatura (18/11/2026: o convite de entrevista da Sasse
        Uniformes virou a vaga 'Sem contato' e ninguém respondeu). Com a vaga clara, a conversa fica ligada à candidatura e o robô de
        respostas lê na conferência seguinte; sem ela, vira '🔎 Recrutador novo?' com aviso no celular."""
        abertas = cand_db.abertas(datetime.now() - timedelta(days=vinculo.JANELA_DIAS))
        try:
            candidatura, sugestao = vinculo.reconhecer_convite("WhatsApp", titulo, normalizar_telefone(titulo), texto, abertas, self._primeiros_nomes())
        except Exception as e:  # Nunca derruba o monitor
            print_log(f"WhatsApp: não deu para ligar a conversa '{titulo}' a uma candidatura ({e.__class__.__name__}).")
            return
        if candidatura:
            print_log(f"WhatsApp: '{titulo}' escreveu como recrutador da vaga '{candidatura.get('vaga') or 'candidatura'}' (convite ou resposta, não um "
                      "anúncio). A conversa ficou ligada à candidatura, e o robô de respostas lê em seguida.")
            self._proxima_conferencia = 0  # A conferência das respostas roda já no próximo ciclo
        elif sugestao:
            print_log(f"WhatsApp: '{titulo}' escreveu como recrutador (convite ou resposta, não um anúncio), mas não deu para saber de qual vaga. "
                      "Diga em O que fazer hoje > 🔎 Recrutador novo?.")
            if self.ao_sugerir_vinculo:
                self.ao_sugerir_vinculo(dict(sugestao, convite=True))

    def _entregar_audio(self, m, message_id, data, remetente, conversa):
        """Áudio na conversa que manda as vagas. Se a página já tem o arquivo, ele vai para a transcrição e para a leitura da vaga; senão
        (o normal: o WhatsApp Web só baixa o áudio quando alguém aperta o play), aparece um aviso no canto da tela. O app nunca
        aperta o play: quem mandou veria o áudio como ouvido, e o som sairia no seu PC."""
        segundos = None
        try:
            import modules.audio_vaga as audio_vaga  # Import local: só os áudios usam
            segundos = audio_vaga.duracao_em_segundos(m.get("duracao"))
        except Exception:
            pass
        if m.get("audio_src") and config_mgr.get_config().get("whatsapp_transcrever_audios", True):
            audio_b64, mime_type = self._baixar_imagem(m["audio_src"])  # O mesmo jeito de baixar o arquivo da página
            if audio_b64:
                self._entregar(Mensagem(message_id, "", data, remetente, conversa, audio_b64=audio_b64, audio_mime=mime_type or "audio/ogg",
                                        audio_segundos=segundos))
                return
        if not self.marcar_processada(message_id):
            return
        if not getattr(self, "_diagnosticou_audio", False):
            self._diagnosticou_audio = True
            try:
                print_log(f"WhatsApp (diagnóstico do áudio): {self.driver.execute_script(_JS_DIAGNOSTICO_AUDIO, message_id) or 'bolha não encontrada'}.")
            except Exception:
                pass
        avisar_audio_sem_arquivo(remetente, m.get("duracao"), data, message_id)

    def _entregar(self, mensagem, antiga=False):
        """Marca como analisada e entrega. A mesma vaga encaminhada de novo (mesmo texto, foto ou áudio) não é analisada duas vezes."""
        if not self.marcar_processada(mensagem.id) or not (mensagem.texto or mensagem.imagem_b64 or mensagem.audio_b64):
            return
        chave = _chave_do_conteudo(mensagem.texto, mensagem.imagem_b64, mensagem.audio_b64)
        if chave and not self.marcar_processada(chave):
            print_log(f"Mensagem repetida de {mensagem.remetente} ({mensagem.data:%d/%m %H:%M}): já analisada antes.")
            return
        if not mensagem.principal:
            print_log(f"WhatsApp: possível vaga na conversa '{mensagem.conversa}' ({mensagem.data:%d/%m %H:%M}).")
        else:  # Sem cara de vaga é conversa pessoal: o texto não vai para o log (até 25/11/2026 o log guardava as conversas da Rainha)
            texto = mensagem.texto[:150] if _tem_cara_de_vaga(mensagem.texto) else ("[conversa, sem cara de vaga]" if mensagem.texto else "")
            print_log(f"{'Mensagem antiga' if antiga else 'Nova mensagem'} de {mensagem.remetente} ({mensagem.data:%d/%m %H:%M}): "
                      f"{texto or ('[áudio]' if mensagem.audio_b64 else '[imagem]')}")
        self.ao_receber(mensagem)

    # --- Mensagens antigas ---
    def ler_antigas(self, desde):
        """Sobe a conversa principal até `desde` e põe numa fila as mensagens que nunca foram analisadas: sozinho, o monitor só olha as
        últimas horas. A fila vai para a análise aos poucos, nos próximos ciclos. Retorna quantas mensagens entraram nela."""
        if not self.conversa_aberta() and not self.abrir_conversa():
            self._status(f"conversa '{self.nome_conversa}' não encontrada para ler as mensagens antigas.")
            return 0
        self._status(f"lendo as mensagens da conversa '{self.nome_conversa}' desde {desde:%d/%m}...")
        mensagens = self._juntar_subindo(self.driver.execute_script(_JS_LER_MENSAGENS) or [], lambda m, data: data is not None and data < desde)
        fila, ja_analisadas, sem_foto, ultima_data = [], 0, 0, None
        for m in mensagens:
            if self.parar.is_set():
                break
            data, remetente = interpretar_meta(m.get("meta"))
            data = data or ultima_data  # Foto sem legenda não tem data: vale a da mensagem anterior
            ultima_data = data
            message_id = m.get("id")
            if data is None or data < desde or message_id in self._na_fila_antiga or self._e_mensagem_minha(m, remetente):
                continue
            if self.ja_processada(message_id):
                ja_analisadas += 1
                continue
            foto = "" if m.get("imagem_b64") else m.get("imagem") or (self._esperar_foto(message_id) if m.get("imagem_carregando") else "")
            if m.get("imagem_carregando") and not foto:
                sem_foto += 1  # Fica sem marcar: uma próxima leitura tenta de novo
                continue
            texto = (self._expandir(message_id) if m.get("ler_mais") else "") or m.get("texto") or ""
            if _tem_cara_de_vaga(texto) and _previa_do_link(m, remetente):
                texto = f"{texto}\n{_previa_do_link(m, remetente)}"
            imagem_b64, mime_type = (m["imagem_b64"], m.get("mime_type")) if m.get("imagem_b64") else self._baixar_imagem(foto) if foto else (None, None)
            if not (texto.strip() or imagem_b64):
                continue
            self._na_fila_antiga.add(message_id)
            fila.append(Mensagem(message_id, texto.strip(), data, remetente or self.nome_conversa, self.nome_conversa, imagem_b64, mime_type or "image/jpeg"))
        self._fila_antigas.extend(fila)
        self._status(f"{len(fila)} mensagem(ns) antiga(s) para analisar desde {desde:%d/%m}; {ja_analisadas} já tinham sido analisadas"
                     + (f"; {sem_foto} foto(s) não carregaram" if sem_foto else "") + ".")
        return len(fila)

    def _conhecida(self, m, limite, data=None):
        """Dali para cima não há mensagem nova: a do topo já foi vista ou analisada, ou é antiga demais."""
        if data is None:
            data = interpretar_meta(m.get("meta"))[0]
        return (m.get("id") in self._vistas or self.ja_processada(m.get("id")) or (data is not None and data < limite)
                or self._esperas_imagem.get(m.get("id"), 0) > 3)  # Foto presa que já foi vista: não precisa subir a conversa por ela

    def _juntar_subindo(self, mensagens, chegou):
        """Sobe a conversa juntando as mensagens de cada tela: o WhatsApp Web só deixa na página as que estão perto da tela, e as de baixo
        saem quando a conversa sobe (em 03/11/2026, o monitor leu 5 de 30 vagas encaminhadas de uma vez). Para quando chegou(mensagem do topo,
        data) diz que dali para cima já se sabe tudo, quando nada novo aparece ou no limite de subidas. As que só aparecem na subida guardam
        o texto inteiro e a foto enquanto estão na página. No fim, volta para as mais novas. Retorna tudo, da mais antiga para a mais nova."""
        juntas, ids = list(mensagens), {m.get("id") for m in mensagens}
        subidas = sem_novidade = 0
        while subidas < MAX_SUBIDAS_HISTORICO and sem_novidade < SUBIDAS_SEM_NOVIDADE and not self.parar.is_set():
            if juntas and chegou(juntas[0], interpretar_meta(juntas[0].get("meta"))[0]):
                break
            if not self.driver.execute_script(_JS_SUBIR_CONVERSA):
                break
            subidas += 1
            self.parar.wait(ESPERA_HISTORICO_SEG)
            if not self.conversa_aberta():
                break  # Outra conversa foi aberta na janela: o verificar descarta o que foi juntado
            acima = []
            for m in self.driver.execute_script(_JS_LER_MENSAGENS) or []:
                if m.get("id") in ids:
                    break  # Daqui para baixo já foi juntado
                acima.append(m)
            sem_novidade = 0 if acima else sem_novidade + 1
            for m in acima:
                self._guardar_conteudo(m)
            ids.update(m.get("id") for m in acima)
            juntas = acima + juntas
        if subidas:
            self._descer_ao_fim()
            primeira = next((d for d in (interpretar_meta(m.get("meta"))[0] for m in juntas) if d), None)
            print_log(f"WhatsApp: subi a conversa {subidas} vez(es) e juntei {len(juntas)} mensagem(ns)" + (f", desde {primeira:%d/%m %H:%M}" if primeira else "") + ".")
        return juntas

    def _guardar_conteudo(self, m):
        """Texto inteiro ('Ler mais') e foto de uma mensagem ainda não analisada, enquanto ela está na página."""
        if m.get("enviada_por_mim") or self.ja_processada(m.get("id")):
            return
        if m.get("ler_mais"):
            m["texto"], m["ler_mais"] = self._expandir(m["id"]) or m.get("texto") or "", False
        foto = m.get("imagem") or (self._esperar_foto(m["id"]) if m.get("imagem_carregando") else "")
        if foto:
            m["imagem_b64"], m["mime_type"] = self._baixar_imagem(foto)
            m["imagem_carregando"] = not m["imagem_b64"]

    def _descer_ao_fim(self):
        """Volta para as mensagens mais novas: lá embaixo, as mensagens novas aparecem e as fotos novas baixam."""
        ultima, iguais = None, 0
        for _ in range(MAX_SUBIDAS_HISTORICO):
            if self.parar.is_set():
                return
            self.driver.execute_script(_JS_DESCER_CONVERSA)
            self.parar.wait(ESPERA_HISTORICO_SEG)
            agora = self.driver.execute_script(_JS_ULTIMA_MENSAGEM)
            iguais = iguais + 1 if agora == ultima else 0
            if iguais >= 2:
                return
            ultima = agora

    def _esperar_foto(self, message_id):
        limite = time.monotonic() + TEMPO_MAX_FOTO_ANTIGA_SEG
        while time.monotonic() < limite and not self.parar.is_set():
            foto = self.driver.execute_script(_JS_MOSTRAR_MENSAGEM, message_id)
            if foto:
                return foto
            time.sleep(0.5)
        return ""

    def _analisar_antigas(self):
        """Algumas mensagens antigas por ciclo: a análise usa a IA e pode mandar currículos, com as mesmas regras das mensagens novas."""
        for _ in range(MAX_ANTIGAS_POR_CICLO):
            if not self._fila_antigas or self.parar.is_set():
                return
            self._entregar(self._fila_antigas.popleft(), antiga=True)
            if not self._fila_antigas:
                self._status("terminei de analisar as mensagens antigas.")

    # --- Outras conversas ---
    def verificar_outras_conversas(self):
        """Com 'Ler todas as conversas' ligado: olha a lista e abre só a conversa cuja última mensagem tem cara de vaga, ou
        a de quem você escolheu para ler as fotos. As outras nem são abertas. Quem recebeu o seu currículo fica com
        verificar_respostas. Na próxima verificação, o monitor volta sozinho para a conversa monitorada."""
        cfg = config_mgr.get_config()
        if not cfg.get("whatsapp_todas_as_conversas", False) or time.monotonic() < self._proxima_varredura:
            return
        self._proxima_varredura = time.monotonic() + self.intervalo_varredura
        import hashlib
        com_foto = {_normalizar(n) for n in (cfg.get("whatsapp_conversas_com_foto") or "").split(",") if n.strip()}
        desde = datetime.now() - timedelta(days=JANELA_RESPOSTAS_DIAS)
        recrutadores = cand_db.candidaturas_whatsapp(desde)
        # O recrutador que escreveu de outro número (ligado a uma candidatura) é das respostas: em 25/11/2026 a mensagem dele virou vaga 'Sem contato'
        contatos = vinculo.contatos_conhecidos(cand_db.abertas(desde), cand_db.contatos_guardados())
        self._limpar_busca()
        abertas = 0
        for conversa in self.driver.execute_script(_JS_CONVERSAS) or []:
            if self.parar.is_set() or not self.fila_envios.empty() or abertas >= MAX_CONVERSAS_POR_VARREDURA:
                return  # Um envio esperando vem primeiro; o resto fica para a próxima olhada
            titulo, ultima = conversa["titulo"], conversa["ultima"]
            foto = _normalizar(titulo) in com_foto
            if (_normalizar(titulo) == _normalizar(self.nome_conversa) or conversa["ultima_minha"] or not (foto or _tem_cara_de_vaga(ultima))
                    or candidatura_da_conversa(titulo, recrutadores) or self._candidatura_do_contato(titulo, contatos)
                    or _espera_voce_dizer_a_vaga(titulo)):
                continue
            chave = "previa:todas:" + hashlib.sha1(f"{titulo}\n{ultima}\n{conversa['nao_lidas'] if foto else ''}".encode("utf-8")).hexdigest()[:16]
            if self.ja_processada(chave):
                continue
            abertas += 1
            if self._ler_outra_conversa(conversa, foto):
                self.marcar_processada(chave)
            else:
                self._contar_falha_ao_abrir(chave, titulo)

    def _ler_outra_conversa(self, conversa, com_imagens):
        """Abre a conversa, entrega o que tem cara de vaga e a deixa como não lida de novo. True se conseguiu abrir."""
        titulo = conversa["titulo"]
        if not self._abrir_da_lista(titulo):
            return False
        self._esperar(self._ids_da_conversa, TEMPO_MAX_CARREGAR_CONVERSA_SEG)
        if com_imagens:  # Numa conversa aberta só agora, a foto ainda pode estar baixando
            self._esperar(lambda: not any(m.get("imagem_carregando") for m in self.driver.execute_script(_JS_LER_MENSAGENS) or []), 6)
        self._entregar_novas(self.driver.execute_script(_JS_LER_MENSAGENS) or [], titulo, com_imagens, principal=False)
        if conversa["nao_lidas"] and self.manter_nao_lidas:
            self._marcar_como_nao_lida(titulo)
        return True

    # --- Proteção da conta ---
    def _desconectado(self):
        """O WhatsApp Web voltou para a tela do QR Code (saiu da conta, ou a conta foi banida): avisa e espera o login."""
        from selenium.webdriver.common.by import By
        if self.driver.find_elements(By.CSS_SELECTOR, "#pane-side"):
            if self.sem_login_desde:  # Entrou de novo entre uma espera e outra
                self.sem_login_desde = None
                self._status("conectado ao WhatsApp Web.")
            return False
        if not self.driver.find_elements(By.CSS_SELECTOR, "canvas"):
            return False
        risco = seguranca.detectar_risco([self.driver.execute_script("return document.body ? document.body.innerText : '';") or ""])
        if risco:
            self._registrar_risco(risco)
        if self.sem_login_desde is None:
            self._status("o WhatsApp Web desconectou (pediu o QR Code de novo). Se não foi você, confira o WhatsApp no celular.")
        self._aguardar_login(continua_esperando=True)
        return True

    def _checar_avisos(self):
        """Procura na tela (janelas, faixas, rodapé) um aviso de conta em risco. True se achou."""
        try:
            risco = seguranca.detectar_risco(self.driver.execute_script(_JS_AVISOS) or [])
        except Exception:
            return False
        if risco:
            self._registrar_risco(risco)
        return bool(risco)

    def _registrar_risco(self, risco):
        """Na primeira vez que um aviso aparece, pausa os envios (as vagas ficam agendadas) e avisa na tela."""
        if risco == self._ultimo_risco:
            return
        self._ultimo_risco = risco
        print_log(f"⚠ WhatsApp: aviso sobre a sua conta na tela: \"{risco}\"")
        if not seguranca.pausa_ativa():
            self._avisar_pausa(seguranca.TIPO_AVISO, risco, seguranca.pausar(risco, seguranca.TIPO_AVISO))

    def _avisar_pausa(self, tipo, motivo, ate):
        self._status(f"envios pausados até {ate:%d/%m %H:%M} ({tipo.lower()}).")
        if _refs.get("ao_pausar"):
            na_ui(_refs["ao_pausar"], tipo, motivo, ate)

    # --- Respostas dos recrutadores ---
    def verificar_respostas(self):
        """Confere a lista de conversas: se um recrutador que recebeu o seu currículo pelo WhatsApp respondeu, abre a
        conversa dele, lê a resposta e entrega para o funil. Nenhuma outra conversa é aberta. Na próxima verificação,
        o monitor volta sozinho para a conversa monitorada."""
        if not self.ao_responder or time.monotonic() < self._proxima_conferencia:
            return
        self._proxima_conferencia = time.monotonic() + self.intervalo_respostas
        desde = datetime.now() - timedelta(days=JANELA_RESPOSTAS_DIAS)
        recrutadores, abertas = cand_db.candidaturas_whatsapp(desde), cand_db.abertas(desde)
        if self.ao_sugerir_vinculo:
            self._reavaliar_recrutadores_novos(abertas)  # Antes dos contatos: a conversa ligada agora já conta nesta leitura
        contatos = vinculo.contatos_conhecidos(abertas, cand_db.contatos_guardados())  # WhatsApp do anúncio, assinatura do e-mail, confirmados por você
        if not recrutadores and not contatos and not self.ao_sugerir_vinculo:
            return
        import hashlib
        self._limpar_busca()
        for conversa in self.driver.execute_script(_JS_CONVERSAS) or []:
            candidatura = candidatura_da_conversa(conversa["titulo"], recrutadores) or self._candidatura_do_contato(conversa["titulo"], contatos)
            if not candidatura:
                self._talvez_recrutador_novo(conversa, abertas)
                continue
            if conversa["ultima_minha"] or not (conversa["ultima"] or conversa["nao_lidas"]) or e_aviso_do_whatsapp(conversa["ultima"]):
                continue
            if e_texto_enviado(conversa["ultima"], textos_enviados(candidatura)):
                continue  # A última mensagem é sua: em 03/11/2026 a legenda do currículo aparecia na lista sem os tiques
            chave = _chave_da_previa(conversa)
            if self.ja_processada(chave):  # A última mensagem dessa conversa já foi lida pelo app
                continue
            if self._ler_resposta(conversa, candidatura):
                self.marcar_processada(chave)
            else:
                self._contar_falha_ao_abrir(chave, conversa["titulo"])

    def _contar_falha_ao_abrir(self, chave, titulo):
        self._falhas_ao_abrir[chave] = self._falhas_ao_abrir.get(chave, 0) + 1
        if self._falhas_ao_abrir[chave] >= MAX_TENTATIVAS_DE_ABRIR:
            print_log(f"WhatsApp: não consegui abrir a conversa '{titulo}'. Ela fica de fora até chegar outra mensagem.")
            self.marcar_processada(chave)

    @staticmethod
    def _candidatura_do_contato(titulo, contatos):
        """A candidatura de quem escreve de um número que estava no anúncio, na assinatura do e-mail ou que você confirmou (ou do contato salvo
        no seu celular, que a conversa mostra pelo nome)."""
        numero = normalizar_telefone(titulo)
        achada = next((c for n, c in contatos.items() if numero and not n.startswith("nome:") and mesmo_numero(numero, n)), None)
        if achada is None and not numero:
            achada = contatos.get("nome:" + _normalizar(titulo))
        return dict(achada, numero_da_conversa=numero) if achada else None

    def _reavaliar_recrutadores_novos(self, abertas):
        """'🔎 Recrutador novo?' sem vaga que as regras e as candidaturas de agora já resolvem: a conversa fica ligada à candidatura."""
        try:
            ligadas = vinculo.reavaliar_pendentes(abertas, self._primeiros_nomes())
        except Exception as e:  # Nunca derruba o monitor
            print_log(f"WhatsApp: não deu para reavaliar os recrutadores novos ({e.__class__.__name__}).")
            return
        for sugestao, candidatura in ligadas:
            print_log(f"{sugestao['canal']}: '{sugestao['contato']}' (🔎 Recrutador novo?) agora é reconhecido como recrutador da vaga "
                      f"'{candidatura.get('vaga') or 'candidatura'}'. A conversa ficou ligada à candidatura.")

    def _talvez_recrutador_novo(self, conversa, abertas):
        """Conversa de quem não recebeu currículo pelo app: se a prévia (só ela, a conversa não é aberta) tem cara de recrutador, vira sugestão."""
        titulo = conversa["titulo"]
        if not self.ao_sugerir_vinculo or conversa["ultima_minha"] or not conversa["ultima"] or _normalizar(titulo) == _normalizar(self.nome_conversa):
            return
        meus_nomes = self._primeiros_nomes()
        if vinculo.fala_com_voce(conversa["ultima"], meus_nomes):  # Convite de entrevista: com a vaga clara, liga sozinho e lê a conversa agora
            try:
                candidatura, sugestao = vinculo.reconhecer_convite("WhatsApp", titulo, normalizar_telefone(titulo), conversa["ultima"], abertas, meus_nomes)
            except Exception as e:
                print_log(f"WhatsApp: não deu para avaliar a conversa '{titulo}' ({e.__class__.__name__}).")
                return
            if candidatura:
                print_log(f"WhatsApp: '{titulo}' escreveu como recrutador da vaga '{candidatura.get('vaga') or 'candidatura'}': a conversa ficou ligada "
                          "à candidatura, e o robô de respostas lê agora.")
                if self._ler_resposta(conversa, dict(candidatura, numero_da_conversa=normalizar_telefone(titulo))):
                    self.marcar_processada(_chave_da_previa(conversa))
            elif sugestao:
                print_log(f"WhatsApp: a conversa '{titulo}' é de recrutador (convite ou resposta), mas não deu para saber de qual vaga. Diga em O que "
                          "fazer hoje > 🔎 Recrutador novo?.")
                self.ao_sugerir_vinculo(dict(sugestao, convite=True))
            return
        try:
            sugestao = vinculo.sugerir("WhatsApp", titulo, normalizar_telefone(titulo), conversa["ultima"], abertas, meus_nomes)
        except Exception as e:  # A sugestão nunca atrapalha o monitor
            print_log(f"WhatsApp: não deu para avaliar a conversa '{titulo}' ({e.__class__.__name__}).")
            return
        if sugestao:
            print_log(f"WhatsApp: a conversa '{titulo}' parece de recrutador ({sugestao['motivo']}). Diga de qual vaga é em O que fazer hoje.")
            self.ao_sugerir_vinculo(sugestao)

    @staticmethod
    def _numero_da_conversa(titulo, candidatura):
        destino = candidatura.get("destinatario") or ""
        return (candidatura.get("numero_da_conversa") or normalizar_telefone(titulo)
                or (destino[len(cand_db.PREFIXO_WHATSAPP):] if destino.startswith(cand_db.PREFIXO_WHATSAPP) else ""))

    def _sinais_de_autoria(self, m, remetente, titulo, numero, enviados):
        """Os sinais independentes de quem escreveu a mensagem (ver autoria_mensagem)."""
        nome, telefone = _normalizar(remetente), normalizar_telefone(remetente)
        do_contato = bool(nome) and (nome == _normalizar(titulo) or bool(telefone and numero and mesmo_numero(telefone, numero)))
        id_mensagem = m.get("id") or ""
        return {"texto_enviado": e_texto_enviado(m.get("texto"), enviados), "marca": tem_marca_de_mensagem_sua(m.get("texto")),
                "meu_nome": bool(nome) and not do_contato and nome in self._nomes_proprios, "id_meu": id_mensagem.startswith("true_"),
                "id_dele": id_mensagem.startswith("false_"), "entrega": bool(m.get("entrega")), "direita": m.get("lado") == "direita",
                "esquerda": m.get("lado") == "esquerda", "nome_do_contato": do_contato}

    def _autoteste_de_autoria(self, sinais):
        """Numa mensagem que com certeza é sua, os outros sinais disseram que era do contato? A página mudou: fica no log, uma vez por sessão."""
        contrarios = autoria.sinais_contraditorios(sinais)
        if contrarios and not self._autoteste_avisado:
            self._autoteste_avisado = True
            print_log(f"WhatsApp (autoria): uma mensagem sua parecia do contato pelos outros sinais ({'; '.join(contrarios)}). "
                      "O texto que o app mandou resolveu, mas o WhatsApp Web mudou: os sinais precisam de ajuste.")

    def _canario(self):
        """Uma vez por sessão, com a conversa aberta: as partes da página que o app usa estão lá? Só lê. O que faltar vai para o log, com a fotografia."""
        if self._canario_feito:
            return
        self._canario_feito = True
        try:
            achado = self.driver.execute_script(_JS_CANARIO) or {}
        except Exception:
            return
        partes = {"lista de conversas": achado.get("lista"), "conversa aberta": achado.get("conversa"), "mensagens": bool(achado.get("mensagens")),
                  "caixa de mensagem": achado.get("caixa"), "botão de anexar": achado.get("anexar")}
        faltam = [nome for nome, ok in partes.items() if not ok]
        texto = f"{len(partes) - len(faltam)} de {len(partes)} partes da página encontradas" + (f"; faltam: {', '.join(faltam)}" if faltam else "")
        print_log(f"WhatsApp (canário): {texto}.")
        try:
            cand_db.meta_salvar("whatsapp_canario", f"{cand_db.agora()} | {texto}")
        except Exception:
            pass
        if faltam:
            fotografia.fotografar(self.driver, "whatsapp", "canário: faltam " + ", ".join(faltam))

    def _ler_resposta(self, conversa, candidatura):
        """Abre a conversa do recrutador, separa as mensagens dele depois do currículo e entrega. As suas ficam de fora, as de autor incerto
        esperam você decidir, e áudio ou ligação perdida dele viram contato urgente. True se leu."""
        if not self._abrir_da_lista(conversa["titulo"]):
            return False
        self._esperar(self._ids_da_conversa, TEMPO_MAX_CARREGAR_CONVERSA_SEG)  # Logo depois de abrir o WhatsApp, as mensagens chegam bem depois do cabeçalho
        time.sleep(1)  # As últimas ainda podem estar entrando
        mensagens = self.driver.execute_script(_JS_LER_MENSAGENS) or []
        if not mensagens:
            return False  # Nada carregou: não dá para dizer que não há resposta
        enviada_em = (converter_data(candidatura["criado_em"]) or datetime.now()) - timedelta(minutes=5)
        enviados = textos_enviados(candidatura)
        numero = self._numero_da_conversa(conversa["titulo"], candidatura)
        candidatura = dict(candidatura, numero_da_conversa=numero)
        novas, incertas, urgentes, ultima_data, sem_data, autor_da_ultima, motivos_da_ultima = [], [], [], None, False, autoria.INCERTO, []
        conversou, respondidas = False, 0  # Você escreveu depois do currículo (pelo celular); quantas das novas vieram antes da sua última mensagem
        for m in mensagens:
            data, remetente = interpretar_meta(m.get("meta"))
            if not data:  # Foto sem legenda e áudio: o dia do separador da conversa e a hora da bolha
                data = _data_sem_meta(m, ultima_data)
            data = data or ultima_data
            ultima_data = data or ultima_data
            if e_aviso_do_whatsapp(m.get("texto")) or e_status_da_conversa(m.get("texto")):
                continue  # "Esta empresa agora usa um serviço seguro da Meta..." ou "digitando...": nem dele nem seu
            if m.get("chamada"):  # "Chamada de voz perdida": foi ele que ligou, e a ligação conta como resposta
                if not self.ja_processada("resposta:" + m["id"]) and (not data or data >= enviada_em):
                    urgentes.append((m, data or datetime.now(), "ligacao"))
                    novas.append((m["id"], data or datetime.now(), ""))
                continue
            sinais = self._sinais_de_autoria(m, remetente, conversa["titulo"], numero, enviados)
            autor, motivos = autoria.decidir(sinais)
            autor_da_ultima, motivos_da_ultima = autor, motivos
            if autor == autoria.EU:
                if sinais["texto_enviado"]:
                    self._aprender_meu_nome(remetente, conversa["titulo"])
                    self._autoteste_de_autoria(sinais)
                elif data and data >= enviada_em:
                    conversou = True
                # O que o recrutador escreveu antes da sua mensagem você já respondeu: entra no funil (status, entrevista marcada), mas o robô
                # não responde de novo (25/11/2026: ele respondeu uma pergunta que você tinha respondido no celular)
                respondidas = len(novas)
                continue
            sem_data = sem_data or not data
            if not data or data < enviada_em or self.ja_processada("resposta:" + m["id"]):
                continue
            if autor == autoria.INCERTO:
                incertas.append({"id": m["id"], "texto": limpar_texto_recebido(m.get("texto")), "data": data, "remetente": remetente, "motivos": motivos})
                continue
            if m.get("audio"):  # Num áudio, o único texto da bolha é a duração: conta como resposta, sem texto, e vira contato urgente
                urgentes.append((m, data, "audio"))
                novas.append((m["id"], data, ""))
                continue
            texto = (self._expandir(m["id"]) if m.get("ler_mais") else "") or m.get("texto") or ""
            novas.append((m["id"], data, limpar_texto_recebido(texto)))
        previa = "" if e_status_da_conversa(conversa["ultima"]) else conversa["ultima"]  # 'digitando...' na prévia não é mensagem
        if not novas and sem_data and not conversa["ultima_minha"] and previa:
            ultima = mensagens[-1]
            if autor_da_ultima == autoria.OUTRO:
                novas = [(ultima["id"], datetime.now(), previa)]  # Mensagem automática de conta comercial vem sem data: a prévia da lista é a resposta
            elif autor_da_ultima == autoria.INCERTO and not incertas and not self.ja_processada("resposta:" + ultima["id"]):
                incertas = [{"id": ultima["id"], "texto": ultima.get("texto") or previa, "data": datetime.now(), "remetente": "",
                             "motivos": motivos_da_ultima}]  # Sem data e sem autor certo: em vez de sumir, espera você
        if conversa["nao_lidas"] and self.manter_nao_lidas:
            self._marcar_como_nao_lida(conversa["titulo"])
        self._entregar_urgentes_e_incertas(candidatura, conversa["titulo"], urgentes, incertas)
        if not novas:
            print_log(f"WhatsApp: conversa '{conversa['titulo']}' aberta, sem mensagem nova do recrutador ({len(mensagens)} lida(s)).")
            return True
        for message_id, _, _ in novas:
            self.marcar_processada("resposta:" + message_id)
        texto = "\n".join(t for _, _, t in novas if t)
        print_log(f"WhatsApp: resposta de {formatar_telefone(numero) or conversa['titulo']} "
                  f"({candidatura.get('empresa') or candidatura.get('vaga') or 'candidatura'}): {texto[:150] or '[sem texto]'}")
        try:
            sem_resposta = "\n".join(t for _, _, t in novas[respondidas:] if t)
            self.ao_responder(dict(candidatura, voce_conversou=conversou, sem_resposta=sem_resposta), texto, novas[-1][1], "whatsapp:" + novas[-1][0])
        except Exception as e:
            print_log(f"Erro ao registrar a resposta pelo WhatsApp: {e}")
        return True

    def _entregar_urgentes_e_incertas(self, candidatura, titulo, urgentes, incertas):
        for m, data, tipo in urgentes:
            if self.ja_processada("urgente:" + m["id"]):
                continue
            self.marcar_processada("urgente:" + m["id"])
            if self.ao_contato_urgente:
                try:
                    self.ao_contato_urgente(candidatura, tipo, m.get("duracao") or "", data, "whatsapp:" + m["id"])
                except Exception as e:
                    print_log(f"Erro ao registrar o contato urgente do WhatsApp: {e}")
        for incerta in incertas:
            self.marcar_processada("resposta:" + incerta["id"])  # A decisão fica com você: a mensagem não é lida de novo
            if self.ao_autor_incerto:
                try:
                    self.ao_autor_incerto(candidatura, incerta)
                except Exception as e:
                    print_log(f"Erro ao registrar a mensagem sem autor certo: {e}")
        if incertas:
            print_log(f"WhatsApp: {len(incertas)} mensagem(ns) da conversa '{titulo}' sem autor certo. Ficam para você decidir em O que fazer hoje.")

    def _abrir_da_lista(self, titulo):
        linha = self.driver.execute_script(_JS_LINHA_DA_CONVERSA, titulo)
        if not linha:
            return False
        antes = self.driver.execute_script(_JS_TITULO)
        self._clicar(self._linha_de(next(iter(linha.find_elements("css selector", "span[title]")), linha)))
        limite = time.monotonic() + 6
        while time.monotonic() < limite:
            atual = self.driver.execute_script(_JS_TITULO)
            if _normalizar(titulo) in _normalizar(atual) or (atual and atual != antes):  # O cabeçalho mudou: a conversa abriu, com o nome escrito de outro jeito
                return True
            time.sleep(0.3)
        return False

    def _marcar_como_nao_lida(self, titulo):
        """Depois de ler a resposta, a conversa volta a ficar 'não lida' (no celular também), para você não perdê-la."""
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys
        try:
            linha = self.driver.execute_script(_JS_LINHA_DA_CONVERSA, titulo)
            if not linha:
                return False
            ActionChains(self.driver).context_click(linha).perform()
            item = self._esperar(lambda: self.driver.execute_script(_JS_ITEM_NAO_LIDA), 3)
            if item:
                self.driver.execute_script(_JS_CLICAR, item)
                return True
            self._avisar_uma_vez("WhatsApp: não achei 'Marcar como não lida' no menu da conversa (a resposta foi registrada).")
            ActionChains(self.driver).send_keys(Keys.ESCAPE).perform()
        except Exception as e:
            self._avisar_uma_vez(f"WhatsApp: não foi possível marcar a conversa como não lida ({e.__class__.__name__}).")
        return False

    # --- Envio (currículo para recrutadores) ---
    def enviar_pendentes(self):
        """Faz os envios da fila com uma pausa entre um recrutador e outro, respeitando a proteção da conta (pausa,
        horário e limite por hora: o que não pode sair agora volta a ficar agendado). Depois o monitor volta sozinho
        para a conversa monitorada (no próximo ciclo, pela busca)."""
        from selenium.common.exceptions import WebDriverException
        enviados = 0
        while not self.parar.is_set():
            try:
                envio = self.fila_envios.get_nowait()
            except queue.Empty:
                return
            espera = None if envio.manual else (seguranca.quando_pode_responder() if envio.resposta else seguranca.quando_pode_enviar(contar_fila=False))
            if espera:
                self._adiar(envio, *espera)
                continue
            if enviados and self.parar.wait(random.uniform(*PAUSA_ENTRE_ENVIOS_SEG)):
                self.fila_envios.put(envio)  # Parou durante a pausa: o envio é cancelado ao fechar
                return
            self._status(f"{'respondendo a' if envio.resposta else 'enviando o currículo para'} {formatar_telefone(envio.numero)}...")
            try:
                conferir = {"conferir_resposta": True} if envio.resposta and (not envio.manual or envio.conferir_antes) else {}  # Sozinho ou aprovado de longe: confere antes
                if envio.ao_iniciar:
                    try:
                        envio.ao_iniciar()
                    except Exception as e:
                        print_log(f"WhatsApp: não deu para marcar o início do envio ({e.__class__.__name__}).")
                ok, detalhe = self.enviar_mensagem(envio.numero, envio.texto, envio.anexo, **conferir)
                envio.titulo_conversa = self.ultimo_titulo
            except WebDriverException as e:
                if self._navegador_fechado(e):
                    self.fila_envios.put(envio)
                    raise
                ok, detalhe, self.ultima_falha = False, f"erro no WhatsApp Web ({e.__class__.__name__}).", FALHA_ENVIO
            enviados += 1
            print_log(f"WhatsApp: {'enviado' if ok else 'falha no envio'}: {detalhe}")
            pausa = seguranca.pausa_ativa()
            if not ok and self.ultima_falha == FALHA_RISCO and pausa:
                self._adiar(envio, "aviso do WhatsApp sobre a sua conta", pausa["pausa_ate"])  # Nada saiu: tenta depois
                continue
            self._concluir(envio, ok, detalhe)
            ate = seguranca.registrar_resultado(ok, conta=self.ultima_falha in (FALHA_ENVIO, FALHA_RISCO), detalhe=detalhe)
            if ate:
                self._avisar_pausa(seguranca.TIPO_FALHAS, detalhe, ate)

    def _adiar(self, envio, motivo, quando):
        """O envio não pode sair agora (pausa, horário ou limite): volta a ficar agendado, sem abrir a conversa."""
        try:
            if envio.ao_adiar:
                envio.ao_adiar(motivo, quando)
            elif envio.ao_concluir:
                envio.ao_concluir(False, f"envio adiado ({motivo}). Use 'Enviar agora' de novo depois.")
            if _refs.get("ao_adiar"):
                na_ui(_refs["ao_adiar"], envio, motivo, quando)
        except Exception as e:
            print_log(f"Erro ao agendar o envio pelo WhatsApp: {e}")

    def _concluir(self, envio, ok, detalhe):
        try:
            if envio.ao_concluir:
                envio.ao_concluir(ok, detalhe)  # Registra o resultado (banco de dados) aqui mesmo
            if _refs.get("ao_envio"):
                na_ui(_refs["ao_envio"], envio, ok, detalhe)  # Aviso na tela
        except Exception as e:
            print_log(f"Erro ao registrar o envio pelo WhatsApp: {e}")

    def _cancelar_pendentes(self, motivo):
        while True:
            try:
                self._concluir(self.fila_envios.get_nowait(), False, motivo)
            except queue.Empty:
                return

    def enviar_mensagem(self, numero, texto, anexo=None, conferir_resposta=False):
        """Abre a conversa com o número pela URL de envio do WhatsApp (funciona mesmo com quem não está nos seus
        contatos) e envia o currículo como documento, com a mensagem na legenda. Sem campo de legenda, a mensagem vai
        logo depois do PDF. O PDF vai primeiro: se ele falhar, o recrutador não recebe um texto falando de um anexo
        que não chegou. Retorna (ok, detalhe); numa falha, `self.ultima_falha` diz o tipo (número, arquivo, envio, risco)."""
        destino = formatar_telefone(numero)
        self.ultima_falha = self.ultimo_titulo = ""
        if anexo and not os.path.exists(anexo):
            self.ultima_falha = FALHA_ARQUIVO
            return False, f"o currículo '{anexo}' não foi encontrado. Confira o perfil."
        self.driver.get(f"{self.url_envio}{'&' if '?' in self.url_envio else '?'}phone=55{numero}")
        estado = self._esperar_estado(TEMPO_MAX_ABRIR_CONVERSA_SEG)
        if estado != "pronto":
            self.ultima_falha = {"invalido": FALHA_NUMERO, "risco": FALHA_RISCO}.get(estado, FALHA_ENVIO)
            return False, {"invalido": f"o número {destino} não tem WhatsApp (ou é inválido).",
                           "login": "o WhatsApp Web está desconectado: escaneie o QR Code na janela do Chrome.",
                           "risco": f"o WhatsApp mostrou um aviso sobre a sua conta: {self._ultimo_risco}"
                           }.get(estado, f"a conversa com {destino} não abriu a tempo.")
        self.ultimo_titulo = self._titulo_da_conversa()
        if conferir_resposta:
            motivo = self._motivo_para_nao_responder(numero)
            if motivo:
                self.ultima_falha = FALHA_JA_RESPONDIDA
                return False, motivo
        self._limpar_caixa()  # Um rascunho antigo nessa conversa não pode sair junto
        ja_na_conversa = self._conteudo_da_conversa() if anexo else ""
        texto_ja_foi = bool(anexo and texto) and _normalizar(texto.split("\n")[0][:60]) in ja_na_conversa
        so_mensagem = False
        if anexo and _normalizar(os.path.splitext(os.path.basename(anexo))[0][:15]) in ja_na_conversa:
            if texto_ja_foi or not texto:
                return True, f"o currículo já estava na conversa com {destino} (não foi enviado de novo)."
            # Outra vaga do mesmo contato: o PDF já está lá, vai só a mensagem desta vaga (25/11/2026: a vaga 'Vendedor' foi dada como
            # enviada e nada saiu, porque o currículo tinha ido antes para outra vaga do mesmo número)
            anexo, texto, so_mensagem = None, f"{texto}\n\n{NOTA_CURRICULO_NA_CONVERSA}", True
        elif texto_ja_foi:
            texto = MENSAGEM_SO_PDF  # A apresentação já chegou antes: vai só o PDF, com uma legenda curta
        legenda_enviada = False
        if anexo:
            ok, detalhe, legenda_enviada = self._anexar_documento(anexo, texto)
            if not ok:
                self.ultima_falha = FALHA_ENVIO
                self._registrar_diagnostico(detalhe)
                return False, detalhe
        if texto and not legenda_enviada:
            ok, detalhe = self._enviar_texto(texto)
            if not ok:
                self._registrar_diagnostico(detalhe)
                if anexo:  # O currículo chegou, que é o principal
                    return True, f"currículo enviado para {destino}, mas a mensagem de apresentação não ({detalhe})"
                self.ultima_falha = FALHA_ENVIO
                return False, detalhe
        if anexo:
            return True, f"currículo (PDF) e mensagem enviados para {destino}" + (" (mensagem na legenda)." if legenda_enviada else ".")
        return True, f"mensagem enviada para {destino}" + (" (o currículo já estava na conversa)." if so_mensagem else ".")

    def _motivo_para_nao_responder(self, numero):
        """Antes da resposta do robô sair sozinha: se a última mensagem da conversa já é sua (você respondeu no celular enquanto a IA
        escrevia), ele não manda nada. Sem conseguir ler a conversa, também não manda: a resposta fica esperando você."""
        self._esperar(self._ids_da_conversa, TEMPO_MAX_CARREGAR_CONVERSA_SEG)
        mensagens = self.driver.execute_script(_JS_LER_MENSAGENS) or []
        if not mensagens:
            return SEM_CONFERIR
        ultima = mensagens[-1]
        _, remetente = interpretar_meta(ultima.get("meta"))
        candidatura = next((c for c in cand_db.candidaturas_whatsapp() if mesmo_numero(numero, c["destinatario"][len(cand_db.PREFIXO_WHATSAPP):])), None)
        sinais = self._sinais_de_autoria(ultima, remetente, self.ultimo_titulo, numero, textos_enviados(candidatura) if candidatura else [])
        autor, _ = autoria.decidir(sinais)
        if autor == autoria.EU:
            return JA_RESPONDIDA
        return AUTOR_INCERTO if autor == autoria.INCERTO else ""

    # --- Partes do envio ---
    def _titulo_da_conversa(self):
        try:
            titulo = (self.driver.execute_script(_JS_TITULO) or "").strip()
        except Exception:  # O nome é um extra: nunca atrapalha o envio
            return ""
        return "" if _normalizar(titulo) in _ROTULOS_SEM_NOME else titulo

    def _caixa(self):
        """A caixa de mensagem da conversa (marcada, para não ser confundida com a legenda do anexo)."""
        from selenium.webdriver.common.by import By
        caixas = self.driver.find_elements(By.CSS_SELECTOR, "footer [contenteditable='true']")
        if not caixas:
            return None
        self.driver.execute_script("arguments[0].setAttribute('data-autocandidato', 'caixa');", caixas[0])
        return caixas[0]

    def _texto_de(self, elemento):
        try:
            return self.driver.execute_script("return arguments[0].innerText || '';", elemento) or ""
        except Exception:  # A página se redesenhou
            return ""

    def _limpar_caixa(self, caixa=None):
        from selenium.webdriver.common.keys import Keys
        caixa = caixa or self._caixa()
        if caixa is None or not self._texto_de(caixa).strip():
            return
        self.driver.execute_script(_JS_LIMPAR, caixa)
        if self._texto_de(caixa).strip():
            caixa.send_keys(Keys.CONTROL, "a")
            caixa.send_keys(Keys.DELETE)

    def _confere(self, elemento, linha):
        return _normalizar(linha[:25]) in _normalizar(self._texto_de(elemento))

    def _escrever(self, caixa, texto):
        """Escreve como se fosse colado (aceita acentos e emojis); se o WhatsApp ignorar, digita tecla por tecla.
        True se o texto ficou na caixa."""
        from selenium.webdriver.common.keys import Keys
        linhas = (texto or "").split("\n")
        for tentativa in ("colar", "digitar"):
            for i, linha in enumerate(linhas):
                if i:
                    caixa.send_keys(Keys.SHIFT, Keys.ENTER)  # Nova linha sem enviar
                if not linha:
                    continue
                if tentativa == "colar":
                    self.driver.execute_script(_JS_INSERIR_TEXTO, caixa, linha)
                else:
                    caixa.send_keys(linha)
            if self._esperar(lambda: self._confere(caixa, linhas[0]), 1.5):  # O editor do WhatsApp atualiza um instante depois
                return True
            self._limpar_caixa(caixa)
        return False

    def _ids_da_conversa(self):
        return self.driver.execute_script(_JS_IDS) or []

    def _conteudo_da_conversa(self):
        """O que já foi trocado nessa conversa (espera as mensagens carregarem; conversa nova não tem nenhuma)."""
        self._esperar(self._ids_da_conversa, TEMPO_MAX_CARREGAR_CONVERSA_SEG)
        mensagens = self.driver.execute_script(_JS_MENSAGENS_NOVAS, []) or []
        return _normalizar(" ".join(" ".join([m.get("texto") or ""] + (m.get("titulos") or [])) for m in mensagens))

    def _enviar_texto(self, texto):
        from selenium.webdriver.common.keys import Keys
        caixa = self._caixa()
        if caixa is None:
            return False, "não encontrei a caixa de mensagem do WhatsApp Web."
        self._limpar_caixa(caixa)
        antes = self._ids_da_conversa()
        if not self._escrever(caixa, texto):
            return False, "não consegui escrever a mensagem na conversa do WhatsApp Web."
        caixa.send_keys(Keys.ENTER)
        if not self._esperar(lambda: not self._texto_de(caixa).strip(), 3):  # O Enter não enviou: usa o botão
            botao = self.driver.execute_script(_JS_BOTAO_ENVIAR_TEXTO)
            if botao:
                self.driver.execute_script("arguments[0].click();", botao)
        situacao, _ = self._confirmar_envio(antes, texto.split("\n")[0][:25], TEMPO_MAX_CONFIRMAR_SEG)
        if situacao == "ausente":
            return False, "a mensagem não apareceu na conversa depois de enviar."
        if situacao == "pendente":
            return False, "a mensagem ficou no relógio (sem internet, ou o WhatsApp está segurando os envios)."
        return True, ""

    def _anexar_documento(self, caminho, legenda=""):
        """Anexa o arquivo como documento (não como foto) e, se a prévia tiver o campo de legenda, escreve a mensagem
        nele. Retorna (ok, detalhe, legenda_enviada)."""
        self._pagina_ativa(True)
        try:
            if not self._garantir_quadros():
                return False, "o Chrome não está desenhando a página do WhatsApp Web: deixe a janela dele aberta e tente de novo.", False
            return self._enviar_documento(caminho, legenda)
        finally:
            self._pagina_ativa(False)
            self._esconder_janela()

    def _pagina_ativa(self, ligar):
        """Ao enviar um anexo, a prévia fecha na hora, mas o WhatsApp só cria a mensagem depois do próximo quadro da tela,
        e o Chrome não desenha janela minimizada (o arquivo nunca sairia). Só durante o anexo a página age como se a janela
        estivesse aberta, sem mostrar nada na tela. Fora dele continua como estava: uma página ativa ficaria "online"
        o tempo todo e marcaria como lido o que o monitor abre."""
        try:
            self.driver.execute_cdp_cmd("Emulation.setFocusEmulationEnabled", {"enabled": ligar})
        except Exception:
            pass  # Sem esse recurso, _garantir_quadros mostra a janela

    def _garantir_quadros(self):
        """True se a página está desenhando. Se não estiver, mostra a janela do Chrome até o fim do anexo."""
        if self.driver.execute_async_script(_JS_TEM_QUADRO):
            return True
        self._avisar_uma_vez("WhatsApp: o Chrome não estava desenhando a página. Mostrando a janela durante o anexo.")
        self._janela_mostrada = True
        self.driver.maximize_window()
        return bool(self.driver.execute_async_script(_JS_TEM_QUADRO))

    def _esconder_janela(self):
        if self._janela_mostrada:
            self._janela_mostrada = False
            try:
                self.driver.minimize_window()
            except Exception:
                pass  # A janela foi fechada: o ciclo do monitor cuida disso

    def _enviar_documento(self, caminho, legenda):
        nome = os.path.basename(caminho)
        antes = self._ids_da_conversa()
        self._caixa()  # Marca a caixa de mensagem: a legenda é outra caixa
        problema = self._escolher_arquivo(caminho)
        botao = None if problema else self._esperar(lambda: self.driver.execute_script(_JS_BOTAO_ENVIAR_ANEXO), 20)
        if not botao:  # Plano B: o arquivo entra como se tivesse sido colado na caixa de mensagem (sem passar pelo menu)
            self._avisar_uma_vez(f"WhatsApp: o menu Anexar não funcionou ({problema or 'a prévia não abriu'}). Colando o arquivo na conversa.")
            self._colar_arquivo(caminho)
            botao = self._esperar(lambda: self.driver.execute_script(_JS_BOTAO_ENVIAR_ANEXO), 15)
        legenda_da_previa = None if botao else self.driver.execute_script(_JS_LEGENDA_DA_PREVIA)
        if not botao and not legenda_da_previa:
            return False, problema or "o WhatsApp Web não mostrou a prévia do currículo para enviar.", False
        com_legenda = False
        if legenda:
            campo = self._esperar(lambda: self.driver.execute_script(_JS_CAMPO_LEGENDA), 3)
            com_legenda = bool(campo) and self._escrever(campo, legenda)
        botao = self.driver.execute_script(_JS_BOTAO_ENVIAR_ANEXO) or botao  # A prévia pode ter se redesenhado
        antes = set(antes) | set(self._ids_da_conversa())  # Mensagem antiga que só apareceu agora não é o envio novo
        if botao:
            self._avisar_uma_vez(f"WhatsApp: prévia do anexo aberta (botão '{botao.get_attribute('aria-label') or botao.tag_name}', "
                                 f"legenda {'escrita' if com_legenda else 'não escrita'}).")
            self.driver.execute_script("arguments[0].click();", botao)
        else:  # Plano alternativo: o botão mudou de jeito, mas o Enter na legenda também envia
            from selenium.webdriver.common.keys import Keys
            self._avisar_uma_vez("WhatsApp: não achei o botão de enviar da prévia (o WhatsApp Web pode ter mudado). Enviando com Enter.")
            legenda_da_previa.send_keys(Keys.ENTER)
        # O nome do arquivo pode aparecer cortado ("Curriculo_Tiago_Lima_S…"): vale o começo dele ou a legenda
        trechos = [os.path.splitext(nome)[0][:15]] + ([legenda.split("\n")[0][:25]] if com_legenda else [])
        situacao, novas = self._confirmar_envio(antes, trechos, TEMPO_MAX_UPLOAD_SEG, arquivo=trechos[0])
        if situacao == "ausente":
            return False, f"o currículo ({nome}) não apareceu na conversa depois de enviar.", False
        if situacao == "pendente":
            return False, f"o currículo ({nome}) ficou carregando e não terminou a tempo: confira a conversa no celular.", False
        trecho = _normalizar(legenda.split("\n")[0][:25])
        return True, "", com_legenda and any(trecho in _normalizar(m.get("texto")) for m in novas)

    def _escolher_arquivo(self, caminho):
        """Escolhe o arquivo pelo menu Anexar > Documento. O WhatsApp Web cria o campo de arquivo só na hora do clique
        e abre a janela do Windows, então o app segura essa janela e entrega o arquivo direto ao campo.
        Retorna None se deu certo, ou o que faltou."""
        self._segurar_janela_de_arquivo(True)
        try:
            botao = self.driver.execute_script(_JS_BOTAO_ANEXAR)
            if not botao:
                return "não encontrei o botão de anexar do WhatsApp Web (a página pode ter mudado)."
            self._clicar(botao)
            item = self._esperar(lambda: self.driver.execute_script(_JS_ITEM_DOCUMENTO), 3)
            if not item and not self.driver.execute_script(_JS_ENTRADA_DOCUMENTO):
                if botao.get_attribute("aria-expanded") != "true":  # O menu não abriu: clica pelo JavaScript
                    self.driver.execute_script("arguments[0].click();", botao)
                item = self._esperar(lambda: self.driver.execute_script(_JS_ITEM_DOCUMENTO), 3)
            if item:
                self.driver.execute_script("arguments[0].click();", item)
            entrada = self._esperar(lambda: self.driver.execute_script(_JS_ARQUIVO_SEGURADO) or self.driver.execute_script(_JS_ENTRADA_DOCUMENTO), 6)
            if not entrada:
                self._fechar_menu()
                return "não encontrei o item 'Documento' no menu de anexar." if not item else "o WhatsApp Web não abriu a escolha do arquivo."
            entrada.send_keys(os.path.abspath(caminho))
            return None
        finally:
            self._segurar_janela_de_arquivo(False)

    def _segurar_janela_de_arquivo(self, ligar):
        """Enquanto o app escolhe o arquivo, a janela de arquivos do Windows não abre (nem por cima do que você está fazendo)."""
        self.driver.execute_script(_JS_SEGURAR_ARQUIVO if ligar else _JS_SOLTAR_ARQUIVO)
        try:
            self.driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": ligar})
        except Exception:
            pass  # Só uma proteção a mais: o JavaScript acima já segura a janela

    def _fechar_menu(self):
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys
        ActionChains(self.driver).send_keys(Keys.ESCAPE).perform()

    def _colar_arquivo(self, caminho):
        """O arquivo entra como se você tivesse colado na caixa de mensagem (o WhatsApp abre a mesma prévia)."""
        import base64
        import mimetypes
        with open(caminho, "rb") as arquivo:
            dados = base64.b64encode(arquivo.read()).decode("ascii")
        caixa = self._caixa()
        if caixa is not None:
            self.driver.execute_script(_JS_COLAR_ARQUIVO, caixa, os.path.basename(caminho), dados,
                                       mimetypes.guess_type(caminho)[0] or "application/octet-stream")

    def _confirmar_envio(self, antes, trechos, segundos, arquivo=""):
        """Espera aparecer na conversa uma mensagem NOVA com um dos trechos (começo do texto ou do nome do arquivo) e ela
        sair do relógio. Não depende do nome dos ícones de tique, que o WhatsApp Web troca de tempos em tempos.
        Com `arquivo` (começo do nome), só vale uma mensagem com documento: a legenda pode ser igual a uma apresentação
        enviada antes, e sair daqui cedo demais impediria o anexo de ir.
        Retorna (situação, mensagens novas): 'enviada', 'pendente' (no relógio quando o tempo acabou) ou 'ausente'."""
        alvos = [_normalizar(t) for t in ([trechos] if isinstance(trechos, str) else trechos) if t]
        nome = _normalizar(arquivo)

        def e_a_esperada(m):
            conteudo = _normalizar(" ".join([m.get("texto") or ""] + (m.get("titulos") or [])))
            documento = not nome or nome in conteudo or any("document" in i.lower() for i in m.get("icones") or [])
            return documento and any(alvo in conteudo for alvo in alvos)
        limite, sem_sinal_desde = time.monotonic() + segundos, None
        novas, minha = [], None
        while not self.parar.is_set():
            try:
                novas = self.driver.execute_script(_JS_MENSAGENS_NOVAS, list(antes)) or []
            except Exception:  # A conversa ainda está se redesenhando
                novas = []
            minha = next((m for m in reversed(novas) if e_a_esperada(m)), None)
            situacao = situacao_da_mensagem(minha) if minha else None
            if situacao == "enviada":
                self._avisar_uma_vez(f"WhatsApp: sinais de entrega reconhecidos na tela: ícones {sorted(set(minha['icones']))[:6]}, "
                                     f"rótulos {sorted(set(minha['rotulos']))[:6]}.")
                return "enviada", novas
            if situacao == "sem_sinal":  # Nenhum ícone conhecido: confirma se ela continuar lá, sem relógio
                sem_sinal_desde = sem_sinal_desde or time.monotonic()
                if time.monotonic() - sem_sinal_desde >= 2:
                    self._avisar_uma_vez(f"WhatsApp: mensagem enviada sem ícone de entrega conhecido (ícones na tela: "
                                         f"{sorted(set(minha['icones']))[:6]}).")
                    return "enviada", novas
            else:
                sem_sinal_desde = None
            if time.monotonic() >= limite:
                break
            time.sleep(0.5)
        return ("pendente" if minha else "ausente"), novas

    def _registrar_diagnostico(self, detalhe):
        """Descreve a tela no log (sem o conteúdo das mensagens), para ajustar o app se o WhatsApp Web mudou."""
        try:
            dados = self.driver.execute_script(_JS_DIAGNOSTICO)
            print_log(f"WhatsApp (diagnóstico: {detalhe[:80]}): {json.dumps(dados, ensure_ascii=False)[:1500]}")
        except Exception as e:
            print_log(f"WhatsApp: não foi possível registrar o diagnóstico ({e.__class__.__name__}).")
        fotografia.fotografar(self.driver, "whatsapp", detalhe)

    def _esperar_estado(self, segundos):
        estado = "carregando"
        limite = time.monotonic() + segundos
        while time.monotonic() < limite and not self.parar.is_set():
            estado = self.driver.execute_script(_JS_ESTADO_ENVIO)
            if estado in ("pronto", "invalido"):
                break
            if self._checar_avisos():  # Ex.: "Você não pode enviar mensagens para este número no momento"
                return "risco"
            time.sleep(0.5)
        return estado

    def _esperar(self, condicao, segundos, passo=0.4):
        """Repete condicao() até ela devolver algo verdadeiro (que é retornado) ou o tempo acabar (None)."""
        limite = time.monotonic() + segundos
        while not self.parar.is_set():
            try:
                resultado = condicao()
            except Exception:  # A página ainda está se redesenhando
                resultado = None
            if resultado or time.monotonic() >= limite:
                return resultado or None
            time.sleep(passo)
        return None


def _manter_pc_acordado(ligar):
    """Enquanto o app abre ou usa o WhatsApp Web, o Windows não entra em suspensão (vale para a thread atual)."""
    if sys.platform != "win32" or (ligar and not config_mgr.get_config().get("manter_pc_acordado", True)):
        return
    try:
        import ctypes
        continuo, sistema = 0x80000000, 0x00000001  # ES_CONTINUOUS, ES_SYSTEM_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(continuo | (sistema if ligar else 0))
    except Exception:
        pass


# --- Integração com a interface ---
_thread_monitor = None
_monitor_atual = None  # O MonitorWhatsApp em execução: monitorando a conversa ou aberto só para enviar
_fila_envios = queue.Queue()  # Envios esperando o WhatsApp Web (feitos na thread do monitor, um de cada vez)
_trava_sessao = threading.Lock()
_refs = {}  # btn_iniciar, ao_status(texto), ao_resultados(lista), ao_envio(envio, ok, detalhe), ao_adiar(envio, motivo, quando),
           # ao_pausar(tipo, motivo, até), ao_resposta(novidade)


def set_gui_refs(btn_iniciar_whatsapp=None, **refs):
    """Define widgets e callbacks da página do WhatsApp."""
    if btn_iniciar_whatsapp is not None:
        _refs["btn_iniciar"] = btn_iniciar_whatsapp
    _refs.update(refs)

def monitoramento_ativo():
    return bool(_thread_monitor and _thread_monitor.is_alive())

def _definir_botao_iniciar(estado):
    botao = _refs.get("btn_iniciar")
    if botao:
        try:
            botao.configure(state=estado)
        except TclError:
            pass

def ultimo_status():
    return _refs.get("ultimo_status", "")

def _avisar_status(texto):
    _refs["ultimo_status"] = texto
    callback = _refs.get("ao_status")
    if callback:
        na_ui(callback, texto)

MINUTOS_ENTRE_AVISOS_DE_AUDIO = 30
_aviso_de_audio = {"em": None}

def avisar_audio_sem_arquivo(remetente, duracao, data, message_id):
    """O áudio que o app não pode ouvir sem apertar o play: uma linha no log e, no máximo a cada 30 minutos, um aviso no canto da tela. Nem
    e-mail nem Telegram: o celular já avisa de cada áudio, e os áudios do dia a dia de quem manda as vagas virariam uma enxurrada."""
    import modules.bandeja as bandeja  # Import local: o aviso do Windows no canto da tela
    quando = f" às {data:%H:%M}" if isinstance(data, datetime) else ""
    duracao = f" de {duracao}" if duracao else ""
    print_log(f"WhatsApp: {remetente} mandou um áudio{duracao}{quando}. O app não ouve sem apertar o play (o áudio ficaria como ouvido): "
              "ouça no celular.")
    agora = time.monotonic()
    if _aviso_de_audio["em"] is not None and agora - _aviso_de_audio["em"] < MINUTOS_ENTRE_AVISOS_DE_AUDIO * 60:
        return False
    _aviso_de_audio["em"] = agora
    return bandeja.avisar(f"🎤 Áudio de {remetente}", f"{remetente} mandou um áudio{duracao}{quando}. Se for vaga, encaminhe o áudio para o bot do "
                          "Telegram do app (vira texto) ou use 🎤 Transcrever áudio da vaga em Analisar vaga.")

def _texto_do_audio(mensagem):
    """A transcrição do áudio que a página já tinha baixado, no formato da leitura das vagas; None (com o aviso) se não deu."""
    import modules.audio_vaga as audio_vaga  # Imports locais: só os áudios usam
    import modules.ia_cliente as ia
    try:
        transcricao = audio_vaga.transcrever(mensagem.audio_b64, mensagem.audio_mime, mensagem.audio_segundos, origem=mensagem.remetente)
    except (audio_vaga.AudioRecusado, ia.IAErro) as e:
        print_log(f"WhatsApp: o áudio de {mensagem.remetente} não virou texto ({str(e).splitlines()[0][:160]}).")
        avisar_audio_sem_arquivo(mensagem.remetente, "", mensagem.data, mensagem.id)
        return None
    return audio_vaga.texto_para_vaga(transcricao, mensagem.remetente)

def _ao_receber_mensagem(mensagem):
    import modules.vagas_whatsapp as vagas  # Import local para evitar importação circular
    if mensagem.audio_b64 and not mensagem.texto:
        mensagem.texto = _texto_do_audio(mensagem) or ""
        if not mensagem.texto:
            return
    resultados = vagas.processar_mensagem(
        mensagem.texto, origem=mensagem.conversa, message_id=mensagem.id,
        data_mensagem=mensagem.data.strftime("%Y-%m-%d %H:%M:%S") if mensagem.data else None,
        imagem_b64=mensagem.imagem_b64, mime_type=mensagem.mime_type, de_outra_conversa=not mensagem.principal)
    callback = _refs.get("ao_resultados")
    if resultados and callback:
        na_ui(callback, resultados)

def _ao_receber_resposta(candidatura, texto, data, message_id):
    import modules.vagas_whatsapp as vagas  # Import local para evitar importação circular
    novidade = vagas.registrar_resposta_do_recrutador(candidatura, texto, data, message_id)
    callback = _refs.get("ao_resposta")
    if novidade and callback:
        na_ui(callback, novidade)
    texto_do_robo = candidatura.get("sem_resposta", texto)  # Só o que você ainda não respondeu: o resto já foi para o funil
    if novidade and texto_do_robo.strip():  # O robô de respostas escreve fora da thread do WhatsApp: a IA pode demorar
        para_o_robo = dict(novidade["candidatura"], numero_da_conversa=candidatura.get("numero_da_conversa", ""),
                           voce_conversou=candidatura.get("voce_conversou", False))
        threading.Thread(target=_responder_com_o_robo, args=(para_o_robo, texto_do_robo, message_id, data), daemon=True).start()

def _ao_receber_contato_urgente(candidatura, tipo, duracao, data, message_id):
    import modules.vagas_whatsapp as vagas  # Import local para evitar importação circular
    vagas.registrar_contato_urgente(candidatura, tipo, duracao, data, message_id)

def _ao_receber_autor_incerto(candidatura, mensagem):
    import modules.vagas_whatsapp as vagas
    vagas.registrar_autor_incerto(candidatura, mensagem)

def _ao_sugerir_vinculo(sugestao):
    import modules.vagas_whatsapp as vagas
    vagas.avisar_vinculo_sugerido(sugestao)

def _responder_com_o_robo(candidatura, texto, message_id, data):
    import modules.robo_respostas as robo  # Import local para evitar importação circular
    try:
        robo.responder_whatsapp(candidatura, texto, message_id, data)
    except Exception as e:
        print_log(f"Erro no robô de respostas (WhatsApp): {e}")

def _rodar_sessao(monitor):
    """A thread do WhatsApp: roda o monitor e, se ele parou sem você pedir (a janela fechada, um erro inesperado ou o Chrome que o Windows
    não deixou abrir), programa a volta para quando você estiver longe do PC."""
    erro = ""
    try:
        monitor.executar()
    except Exception as e:
        erro = _primeira_linha(e)
        print_log(f"Erro inesperado no monitoramento do WhatsApp: {e}")
    finally:
        na_ui(_definir_botao_iniciar, "normal")
        if monitor.nome_conversa and not monitor.parar.is_set():
            if monitor.janela_fechada:
                _reabrir_depois(monitor.nome_conversa)
            elif erro or monitor.desistiu_de_abrir:
                _reabrir_depois(monitor.nome_conversa, motivo=erro or monitor.desistiu_de_abrir)

def _iniciar_sessao(nome_conversa=""):
    """Abre o WhatsApp Web em segundo plano: monitorando a conversa ou, sem conversa, só para fazer os envios da fila."""
    global _thread_monitor, _monitor_atual
    cfg = config_mgr.get_config()
    monitor = MonitorWhatsApp(nome_conversa, _ao_receber_mensagem, threading.Event(),
                              horas_retroativas=cfg.get("whatsapp_horas_retroativas", 48),
                              minimizar=cfg.get("whatsapp_minimizar", False) or _reabertura.pop("minimizar", False), ao_mudar_status=_avisar_status,
                              so_enviar=not nome_conversa,
                              ao_responder=_ao_receber_resposta if cfg.get("whatsapp_monitorar_respostas", True) else None,
                              manter_nao_lidas=cfg.get("whatsapp_respostas_manter_nao_lidas", True),
                              ao_contato_urgente=_ao_receber_contato_urgente if cfg.get("whatsapp_monitorar_respostas", True) else None,
                              ao_autor_incerto=_ao_receber_autor_incerto if cfg.get("whatsapp_monitorar_respostas", True) else None,
                              ao_sugerir_vinculo=_ao_sugerir_vinculo if cfg.get("whatsapp_sugerir_recrutadores", True) else None)

    _monitor_atual = monitor
    if nome_conversa:
        _definir_botao_iniciar("disabled")
    _thread_monitor = threading.Thread(target=_rodar_sessao, args=(monitor,), daemon=True)
    _thread_monitor.start()

def iniciar_monitoramento_whatsapp_gerenciador_agora(silencioso=False):
    """Inicia o monitoramento em segundo plano (a janela do app continua livre)."""
    so_enviando = monitoramento_ativo() and _monitor_atual is not None and not _monitor_atual.nome_conversa
    if monitoramento_ativo() and not so_enviando:
        if not silencioso:
            messagebox.showinfo("Monitoramento WhatsApp", "O monitoramento já está em execução.")
        return
    cfg = config_mgr.get_config()
    nome = (cfg.get("nome_grupo_vagas") or "").strip()
    if not nome or nome == NOME_PADRAO_SEM_CONFIGURAR:
        messagebox.showwarning("Monitoramento WhatsApp", "Informe o nome da conversa que envia as vagas "
                                                         "(ex.: o nome do contato da sua mãe) na página do WhatsApp.")
        return
    if so_enviando:  # O WhatsApp Web já está aberto para um envio: passa a monitorar também
        _monitor_atual.nome_conversa, _monitor_atual.so_enviar = nome, False
        _definir_botao_iniciar("disabled")
        return
    _iniciar_sessao(nome)

def ler_mensagens_antigas(desde):
    """Pede ao monitor ligado para subir a conversa principal até `desde` e analisar o que ficou para trás. False se o monitoramento
    da conversa não está ligado."""
    monitor = _monitor_atual
    if not (monitoramento_ativo() and monitor and monitor.nome_conversa):
        return False
    monitor.leitura_antiga = desde
    print_log(f"WhatsApp: pedido para ler a conversa '{monitor.nome_conversa}' desde {desde:%d/%m/%Y}.")
    return True

def encerrar_monitoramento_whatsapp_agora(silencioso=False):
    """Sinaliza para a thread de monitoramento encerrar. Cancela também a reabertura que esperava você sair do PC."""
    cancelou = _reabertura["conversa"] is not None
    _reabertura["conversa"] = None
    if monitoramento_ativo():
        _monitor_atual.parar.set()
        print_log("Encerrando o monitoramento do WhatsApp...")
        if not silencioso:
            messagebox.showinfo("Monitoramento WhatsApp", "Encerrando o monitoramento (pode levar alguns segundos).")
    elif cancelou and not silencioso:  # Ao fechar o app (silencioso), a reabertura acaba junto, e abrir o app liga o WhatsApp como sempre
        print_log("WhatsApp: ele não abre mais sozinho. Fica desligado até você clicar em Iniciar.")
        messagebox.showinfo("Monitoramento WhatsApp", "Certo: o WhatsApp do app fica desligado até você clicar em Iniciar.")
    elif not silencioso:
        messagebox.showinfo("Monitoramento WhatsApp", "O monitoramento não está ativo.")


# --- A janela do Chrome foi fechada: abre de novo quando você está longe do PC ---
MINUTOS_LONGE_PARA_REABRIR = 10
MINUTOS_FECHADA_PARA_REABRIR = 60  # Com você usando o PC: até 25/11/2026 ela ficava 3 a 6 horas fechada
_reabertura = {"conversa": None}  # A conversa a monitorar de novo quando você não estiver usando o PC

def minutos_sem_uso():
    """Há quantos minutos ninguém mexe no teclado nem no mouse (pelo Windows). None fora do Windows ou se não der para saber."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class UltimoUso(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    ultimo = UltimoUso(ctypes.sizeof(UltimoUso), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(ultimo)):
        return None
    agora = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
    return ((agora - ultimo.dwTime) & 0xFFFFFFFF) / 60000  # O contador do Windows dá a volta a cada 49 dias

# SHQueryUserNotificationState: 2 = programa em tela cheia, 3 = jogo em tela cheia (Direct3D), 4 = apresentação, 7 = app em tela cheia
_TELA_OCUPADA = (2, 3, 4, 7)

def _estado_da_tela():
    """O estado que o Windows usa para segurar os avisos (SHQueryUserNotificationState), ou None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        estado = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(estado)) != 0:
            return None
        return estado.value
    except Exception:
        return None

# Janelas do próprio Windows que cobrem a tela toda sem ser tela cheia: a área de trabalho, a tela de bloqueio (e o Iniciar) e a proteção de tela
_JANELAS_DO_WINDOWS = ("Progman", "WorkerW", "Windows.UI.Core.CoreWindow", "WindowsScreenSaverClass")

def _cobre_o_monitor(janela, monitor):
    """O retângulo (esquerda, topo, direita, base) da janela cobre o do monitor inteiro."""
    return janela[0] <= monitor[0] and janela[1] <= monitor[1] and janela[2] >= monitor[2] and janela[3] >= monitor[3]

def _janela_da_frente_cobre_a_tela():
    """A janela da frente ocupa o monitor inteiro sem estar maximizada: jogo em 'tela cheia sem borda' ou vídeo em tela cheia, que o
    Windows nem sempre conta como tela cheia (09/12/2026, 01h42: o WhatsApp abriu no meio de um jogo). Só lê a classe e o tamanho da
    janela, nunca o título. False fora do Windows ou se não der para saber."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class InfoDoMonitor(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        user32 = ctypes.WinDLL("user32")  # Cópia própria: os tipos abaixo não mudam o ctypes.windll.user32 do resto do app
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.IsZoomed.argtypes = [wintypes.HWND]
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(InfoDoMonitor)]
        janela = user32.GetForegroundWindow()
        if not janela or user32.IsZoomed(janela):  # Maximizada não é tela cheia: a barra de tarefas continua à vista
            return False
        classe = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(janela, classe, 256)
        if classe.value in _JANELAS_DO_WINDOWS:
            return False
        retangulo, info = wintypes.RECT(), InfoDoMonitor(ctypes.sizeof(InfoDoMonitor))
        monitor = user32.MonitorFromWindow(janela, 2)  # MONITOR_DEFAULTTONEAREST: o monitor onde a janela está
        if not user32.GetWindowRect(janela, ctypes.byref(retangulo)) or not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return False
        tela = info.rcMonitor
        return _cobre_o_monitor((retangulo.left, retangulo.top, retangulo.right, retangulo.bottom), (tela.left, tela.top, tela.right, tela.bottom))
    except Exception:
        return False

def tela_ocupada():
    """Um jogo ou programa em tela cheia (ou uma apresentação) está na frente: o mesmo 'não perturbe' que o Windows usa para segurar os
    avisos, ou uma janela do tamanho do monitor (jogo em 'tela cheia sem borda'), que o Windows nem sempre conta. Num jogo com controle,
    o Windows não conta os botões do controle como uso do PC, e sem isto o WhatsApp abriria no meio da partida. False fora do Windows ou
    se não der para saber."""
    return _estado_da_tela() in _TELA_OCUPADA or _janela_da_frente_cobre_a_tela()

QUEDAS_POR_HORA = 3  # Paradas por erro que o app reabre sozinho numa hora; depois disso, fica parado até você clicar em Iniciar
_quedas = []  # Quando (time.monotonic) o WhatsApp parou por erro

def _reabrir_depois(conversa, motivo=""):
    """O WhatsApp do app parou sem você pedir: a janela do Chrome foi fechada (no X ou em 'Fechar todas as janelas' do Chrome na barra de
    tarefas) ou, com `motivo`, um erro o parou. Sem isto, as vagas deixavam de ser lidas até você religar. O app avisa e abre de novo quando
    você estiver longe do PC: a janela não aparece no meio de um jogo. O botão Parar da página do WhatsApp cancela."""
    if not config_mgr.get_config().get("whatsapp_reabrir_sozinho", True):
        return False
    import modules.notificacoes as notificacoes  # Import local: só o aviso do WhatsApp parado usa
    sem_rede = bool(motivo) and (motivo == MOTIVO_NAO_CARREGOU or sem_internet(motivo))  # Não é erro do app: continua tentando
    if motivo and not sem_rede:
        agora = time.monotonic()
        _quedas[:] = [momento for momento in _quedas if agora - momento < 3600] + [agora]
        if len(_quedas) > QUEDAS_POR_HORA:
            texto = (f"O WhatsApp do app parou por erro {len(_quedas)} vezes na última hora ({motivo}). Ele fica parado até você clicar em "
                     "Iniciar na página do WhatsApp; se continuar, mande o relatório (Início > Ferramentas > Copiar relatório).")
            print_log(f"WhatsApp: {texto}")
            notificacoes.notificar("⚠️ O WhatsApp do app parou", texto, chave=f"whatsapp-parou:{datetime.now():%Y%m%d%H}")
            return False
    _reabertura.update(conversa=conversa, desde=time.monotonic())
    causa = (("A internet caiu (ou ficou lenta demais) e o WhatsApp do app parou" if sem_rede else f"O WhatsApp do app parou por um erro ({motivo})")
             if motivo else "A janela do Chrome do WhatsApp foi fechada")
    texto = (f"{causa}, e as vagas da conversa '{conversa}' não estão sendo lidas. Ele abre de novo sozinho quando você ficar "
             f"{MINUTOS_LONGE_PARA_REABRIR} minutos sem usar o PC, ou depois de {MINUTOS_FECHADA_PARA_REABRIR // 60} hora mesmo com você usando "
             "(minimizado, e nunca na frente de um jogo em tela cheia). Para deixar desligado, clique em Parar na página do WhatsApp do app.")
    print_log(f"WhatsApp: {texto}")
    chave = f"whatsapp-sem-internet:{datetime.now():%Y%m%d%H}" if sem_rede else f"whatsapp-fechado:{datetime.now():%Y%m%d%H%M}"  # Sem internet: um por hora
    notificacoes.notificar("⚠️ O WhatsApp do app parou" if motivo else "📴 O WhatsApp do app foi fechado", texto, chave=chave)
    return True

def reabrir_se_der(sem_uso=None, ocupada=None):
    """Chamada a cada minuto pela página do WhatsApp, na thread da interface. Abre o WhatsApp de novo se a janela do Chrome tinha sido
    fechada e você está longe do PC (e nada em tela cheia na frente, como um jogo). Retorna True se abriu."""
    conversa = _reabertura["conversa"]
    if not conversa:
        return False
    if monitoramento_ativo() and _monitor_atual is not None and _monitor_atual.nome_conversa:
        _reabertura["conversa"] = None  # Você mesmo ligou de novo
        return False
    longe = minutos_sem_uso() if sem_uso is None else sem_uso
    fechada_ha = (time.monotonic() - _reabertura.get("desde", time.monotonic())) / 60
    voce_longe = longe is not None and longe >= MINUTOS_LONGE_PARA_REABRIR
    if not voce_longe and fechada_ha < MINUTOS_FECHADA_PARA_REABRIR:
        return False
    if tela_ocupada() if ocupada is None else ocupada:
        return False  # Jogo ou apresentação em tela cheia: tenta de novo no próximo minuto
    _reabertura["conversa"] = None
    if not (config_mgr.get_config().get("nome_grupo_vagas") or "").strip():
        return False
    if voce_longe:
        print_log(f"WhatsApp: você está há {longe:.0f} minutos sem usar o PC. Abrindo o WhatsApp de novo (a janela do Chrome tinha sido fechada).")
    else:
        _reabertura["minimizar"] = True  # Você está usando o PC: a janela abre e vai para a barra de tarefas
        print_log(f"WhatsApp: o WhatsApp do app está fechado há {fechada_ha:.0f} minutos. Abrindo de novo, minimizado.")
    iniciar_monitoramento_whatsapp_gerenciador_agora(silencioso=True)
    return True

def pedir_fotografia():
    """Pede a fotografia limpa da página do WhatsApp (sem mensagens, nomes nem números). False se o WhatsApp do app não estiver aberto."""
    monitor = _monitor_atual
    if monitor is None or getattr(monitor, "driver", None) is None:
        return False
    monitor.pedido_de_fotografia = True
    return True

def envios_na_fila():
    """Envios pelo WhatsApp que ainda não terminaram."""
    return _fila_envios.qsize() + cand_db.whatsapp_em_andamento() if monitoramento_ativo() else 0

def enfileirar_envio(envio):
    """Põe um envio na fila do WhatsApp Web. Com o monitoramento ligado, ele é feito entre uma verificação e outra;
    senão, o app abre o WhatsApp Web só para enviar (e fecha quando a fila acabar)."""
    with _trava_sessao:
        _fila_envios.put(envio)
        if not monitoramento_ativo():
            _iniciar_sessao("")
            return
        if not _monitor_atual.encerrando:
            return
    # A sessão aberta só para enviar estava fechando (a fila tinha acabado): espera ela liberar o perfil e abre outra
    sessao_anterior = _thread_monitor

    def _abrir():
        if sessao_anterior and sessao_anterior.is_alive():
            sessao_anterior.join(60)  # Uma sessão que estava fechando libera o perfil do Chrome antes
        with _trava_sessao:
            if not monitoramento_ativo() and not _fila_envios.empty():
                _iniciar_sessao("")
    threading.Thread(target=_abrir, daemon=True).start()


# --- WhatsApp aberto pelo navegador (sem automação) ---
def mensagem_com_curriculo(dados_vaga=None, dados_perfil=None):
    """Mensagem para o recrutador que pediu o currículo pelo WhatsApp (modelo das Configurações)."""
    dados_vaga, dados_perfil = dados_vaga or {}, dados_perfil or {}
    cfg = config_mgr.get_config()
    chave = {"TI": "ti", "Administrativo": "administrativo", "Atendimento": "atendimento", "Operacional": "operacional"}.get(dados_vaga.get("categoria"))
    modelo = (cfg.get(f"mensagem_whatsapp_{chave}") if chave else "") or cfg.get("mensagem_whatsapp_curriculo") or config_mgr.DEFAULT_CONFIG["mensagem_whatsapp_curriculo"]
    return preencher_modelo(modelo, dados_vaga, dados_perfil)

def preencher_modelo(modelo, dados_vaga=None, dados_perfil=None):
    """O modelo de legenda com o cargo, a empresa e o seu nome (o que faltar fica em branco)."""
    dados_vaga, dados_perfil = dados_vaga or {}, dados_perfil or {}
    valores = {"nome_vaga": dados_vaga.get("nome_vaga") or "emprego", "nome_empresa": dados_vaga.get("nome_empresa") or "",
               "seu_nome_completo": dados_perfil.get("seu_nome_completo") or "", "seu_primeiro_nome": dados_perfil.get("seu_primeiro_nome") or ""}
    for chave, valor in valores.items():
        modelo = modelo.replace("{" + chave + "}", valor)
    return re.sub(r"[ \t]{2,}", " ", modelo).strip()

def copiar_arquivo_para_area_de_transferencia(caminho):
    """Copia o arquivo como no Explorer: na conversa do WhatsApp, Ctrl+V anexa o arquivo. True se conseguiu."""
    if sys.platform != "win32" or not caminho or not os.path.exists(caminho):
        return False
    literal = os.path.abspath(caminho).replace("'", "''")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"Set-Clipboard -LiteralPath '{literal}'"],
                       check=True, timeout=20, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except Exception as e:
        print_log(f"Não foi possível copiar o currículo para a área de transferência: {e}")
        return False

def abrir_whatsapp_com_mensagem(numero_telefone, dados_vaga=None, anexo=None, mensagem=None):
    """Abre o WhatsApp (app ou web) com uma mensagem pronta para o número. Com `anexo`, o arquivo fica copiado:
    na conversa, Ctrl+V anexa o currículo. Retorna True se abriu (e se o anexo foi copiado, quando pedido)."""
    if not numero_telefone:
        messagebox.showwarning("WhatsApp", "Nenhum número de telefone fornecido.")
        return False
    numero = normalizar_telefone(numero_telefone)
    if not numero:
        messagebox.showerror("WhatsApp", f"O número '{numero_telefone}' parece inválido. Use DDD + número, ex.: (11) 90000-2856.")
        return False
    if mensagem is None:
        template = config_mgr.get_config().get("mensagem_whatsapp_padrao", config_mgr.DEFAULT_CONFIG["mensagem_whatsapp_padrao"])
        mensagem = template.replace("{nome_vaga}", (dados_vaga or {}).get("nome_vaga") or "a vaga anunciada")
    copiado = copiar_arquivo_para_area_de_transferencia(anexo) if anexo else False
    print_log(f"Abrindo WhatsApp para +55{numero}{' (currículo copiado: Ctrl+V na conversa anexa o arquivo)' if copiado else ''}...")
    try:
        webbrowser.open(f"https://wa.me/55{numero}?text={quote(mensagem)}")
    except Exception as e:
        messagebox.showerror("Erro WhatsApp", f"Não foi possível abrir o WhatsApp: {e}")
        return False
    return copiado or not anexo
