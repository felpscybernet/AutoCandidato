package br.autocandidato.celular;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;

/**
 * Janela do celular para o AutoCandidato do PC. Guarda dois endereços (em casa e fora de casa), abre o primeiro que responder, mostra a página de
 * controle (parar tudo, mandar foto de vaga) e recebe vagas compartilhadas de outros apps e os atalhos do ícone (parar e retomar).
 */
public class MainActivity extends Activity {
    static final String ACAO_PARAR = "br.autocandidato.celular.PARAR_TUDO", ACAO_RETOMAR = "br.autocandidato.celular.RETOMAR_TUDO";
    private static final int PEDIDO_ARQUIVO = 7, MAX_FOTOS = 5;
    private static final String CASA = "Em casa", FORA = "Fora de casa";
    private static final String VAGA = "vaga", PARAR = "parar", RETOMAR = "retomar";
    private static final Map<String, String> SESSOES = new HashMap<>();  // O cookie de cada endereço, só na memória (o que fica guardado é o do WebView)

    /** O que a pessoa pediu e ainda não foi feito: mandar a vaga compartilhada, parar tudo ou retomar. */
    private static final class Pedido {
        final String acao;
        String texto = "";
        final List<Uri> fotos = new ArrayList<>();
        boolean cortado, jaPediuCodigo;

        Pedido(String acao) {
            this.acao = acao;
        }
    }

    /** O aviso que sai na tela depois de falar com o PC. */
    private static final class Resultado {
        final String texto;
        final boolean ok, semSessao;

        Resultado(String texto, boolean ok, boolean semSessao) {
            this.texto = texto;
            this.ok = ok;
            this.semSessao = semSessao;
        }
    }

    private SharedPreferences prefs;
    private FrameLayout raiz;
    private WebView web;
    private ScrollView configuracao;
    private LinearLayout carregando, listaResultados;
    private TextView textoCarregando, aviso;
    private EditText campoCasa, campoFora;
    private Button botaoPrincipal, botaoTestar;
    private ValueCallback<Uri[]> retorno;
    private Uri fotoDaCamera;
    private int geracao;     // Cada busca nova faz a anterior deixar de valer
    private Pedido pendente;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("autocandidato", MODE_PRIVATE);
        migrarEnderecoAntigo();
        raiz = new FrameLayout(this);
        raiz.setBackgroundColor(getColor(R.color.fundo));
        raiz.addView(montarWeb(), new FrameLayout.LayoutParams(-1, -1));
        raiz.addView(montarConfiguracao(), new FrameLayout.LayoutParams(-1, -1));
        raiz.addView(montarCarregando(), new FrameLayout.LayoutParams(-1, -1));
        setContentView(raiz);
        if (getActionBar() != null) getActionBar().setBackgroundDrawable(new ColorDrawable(getColor(R.color.barra)));
        // Na recriação (tema escuro, por exemplo) o pedido de fora já foi tratado: não manda a vaga de novo
        boolean pedidoDeFora = b == null && tratar(getIntent());
        if (!pedidoDeFora) procurar(null);
        avisarSeAtualizou();
        if (!pedidoDeFora) Atualizador.aoAbrir(this);
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        tratar(i);
    }

    @Override
    protected void onDestroy() {
        geracao++;
        raiz.removeAllViews();
        web.destroy();
        super.onDestroy();
    }

    // --- O que chega de fora: link do QR, "Compartilhar" e atalhos do ícone ---

    /** true se o intent trouxe um pedido (e ele já foi encaminhado); false se foi só abrir o app. */
    private boolean tratar(Intent i) {
        if (i == null) return false;
        String acao = i.getAction();
        if (Intent.ACTION_VIEW.equals(acao)) return parear(i);
        if (ACAO_PARAR.equals(acao)) {
            procurar(new Pedido(PARAR));
            return true;
        }
        if (ACAO_RETOMAR.equals(acao)) {
            procurar(new Pedido(RETOMAR));
            return true;
        }
        if (Intent.ACTION_SEND.equals(acao) || Intent.ACTION_SEND_MULTIPLE.equals(acao)) {
            procurar(vagaCompartilhada(i));
            return true;
        }
        return false;
    }

    /** O texto e as fotos que outro app mandou ("Compartilhar" > AutoCandidato). Texto grande é cortado no limite do PC, com aviso. */
    private Pedido vagaCompartilhada(Intent i) {
        Pedido p = new Pedido(VAGA);
        String texto = "";
        try {
            CharSequence t = i.getCharSequenceExtra(Intent.EXTRA_TEXT), assunto = i.getCharSequenceExtra(Intent.EXTRA_SUBJECT);
            texto = t == null ? "" : t.toString().trim();
            String a = assunto == null ? "" : assunto.toString().trim();
            if (!a.isEmpty() && !texto.contains(a)) texto = a + "\n\n" + texto;
            if (Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) {
                ArrayList<Uri> lista = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
                if (lista != null) {
                    for (Uri u : lista) {
                        if (u != null && p.fotos.size() < MAX_FOTOS) p.fotos.add(u);
                    }
                }
            } else if (String.valueOf(i.getType()).startsWith("image/")) {
                Uri u = i.getParcelableExtra(Intent.EXTRA_STREAM);
                if (u != null) p.fotos.add(u);
            }
        } catch (Exception e) {
            // Um app que mandou algo estranho: segue só com o que deu para ler
        }
        String completo = texto.trim(), cortado = ClientePc.cortar(completo);
        p.cortado = cortado.length() < completo.length();
        p.texto = cortado;
        return p;
    }

    /** Link do QR (autocandidato://parear?u=http://IP:PORTA&c=CODIGO): guarda o endereço no campo certo e abre a página já com o código. */
    private boolean parear(Intent i) {
        Uri d = i == null ? null : i.getData();
        if (d == null || !"autocandidato".equals(d.getScheme())) return false;
        String u = d.getQueryParameter("u"), c = d.getQueryParameter("c");
        if (!Enderecos.linkValido(u, c)) {
            mostrarConfiguracao("Esse link de pareamento não parece do seu PC. Digite o endereço à mão.", true);
            return true;
        }
        String chave = Enderecos.foraDeCasa(Enderecos.hostDe(u)) ? "url_fora" : "url_casa";  // O outro endereço continua como estava
        prefs.edit().putString(chave, u).apply();
        (chave.equals("url_fora") ? campoFora : campoCasa).setText(Enderecos.semProtocolo(u));
        abrir(u + "/parear?c=" + c);
        return true;
    }

    /** Antes da 5.0.54 o app guardava um endereço só: ele vai para o campo certo. */
    private void migrarEnderecoAntigo() {
        String antigo = prefs.getString("url", "");
        if (antigo.isEmpty()) return;
        String url = Enderecos.normalizar(antigo);  // null se não era um endereço de rede de casa
        SharedPreferences.Editor e = prefs.edit().remove("url");
        if (url != null && !url.isEmpty() && prefs.getString("url_casa", "").isEmpty() && prefs.getString("url_fora", "").isEmpty()) {
            e.putString(Enderecos.foraDeCasa(Enderecos.hostDe(url)) ? "url_fora" : "url_casa", url);
        }
        e.apply();
    }

    // --- Achar o PC ---

    /** Testa o endereço de casa e depois o de fora (2,5 s cada, em segundo plano) e abre o primeiro que responder. 'p' é o pedido que espera o PC. */
    private void procurar(Pedido p) {
        if (p != null) pendente = p;
        List<String> rotulos = new ArrayList<>(), urls = new ArrayList<>();
        adicionar(rotulos, urls, CASA, prefs.getString("url_casa", ""));
        adicionar(rotulos, urls, FORA, prefs.getString("url_fora", ""));
        if (urls.isEmpty()) {
            mostrarConfiguracao((pendente == null ? "" : "Antes de mandar a vaga, é preciso dizer onde está o seu PC. Depois de conectar, ela vai junto.\n\n")
                    + "Digite o endereço que o AutoCandidato mostra no PC (Ferramentas > Página do celular). Em casa, use o primeiro campo, por exemplo "
                    + "192.168.0.10:8765. Fora de casa, instale o Tailscale no PC e no celular e use, no segundo campo, o endereço que começa com 100.", false);
            return;
        }
        esconderTeclado();
        int minha = ++geracao;
        textoCarregando.setText(urls.size() > 1 ? "Procurando o seu PC (em casa e fora de casa)..." : "Procurando o seu PC...");
        mostrar(carregando);
        String[] r = rotulos.toArray(new String[0]), u = urls.toArray(new String[0]);
        new Thread(() -> {
            ClientePc.Teste[] testes = ClientePc.testarEmOrdem(r, u, ClientePc.LIMITE_TESTE_MS, true);
            runOnUiThread(() -> {
                if (minha == geracao && !isFinishing() && !isDestroyed()) buscaTerminou(testes);
            });
        }).start();
    }

    private static void adicionar(List<String> rotulos, List<String> urls, String rotulo, String url) {
        if (url != null && !url.isEmpty()) {
            rotulos.add(rotulo);
            urls.add(url);
        }
    }

    private void buscaTerminou(ClientePc.Teste[] testes) {
        ClientePc.Teste achou = testes.length > 0 && testes[testes.length - 1].ok() ? testes[testes.length - 1] : null;
        if (achou == null) {
            mostrarConfiguracao("Não achei o seu PC." + (pendente == null ? "" : "\n\nO que você pediu continua guardado: toque em Tentar de novo quando o PC estiver ligado e na rede."), true);
            mostrarTestes(testes);
            return;
        }
        Pedido p = pendente;
        pendente = null;
        abrir(achou.url + "/");
        if (p != null) executar(p, achou.url);
    }

    private void abrir(String destino) {
        mostrar(web);
        web.loadUrl(destino);
    }

    private void abrirNoNavegador(String alvo) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(alvo)).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (Exception e) {
            Toast.makeText(this, "Não achei um navegador para abrir esse link.", Toast.LENGTH_LONG).show();
        }
    }

    private void mostrar(View qual) {
        web.setVisibility(qual == web ? View.VISIBLE : View.GONE);
        configuracao.setVisibility(qual == configuracao ? View.VISIBLE : View.GONE);
        carregando.setVisibility(qual == carregando ? View.VISIBLE : View.GONE);
    }

    private void esconderTeclado() {
        View f = getCurrentFocus();
        if (f != null) ((InputMethodManager) getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(f.getWindowToken(), 0);
    }

    // --- Mandar o pedido para o PC (vaga compartilhada, parar, retomar) ---

    private void executar(Pedido p, String url) {
        Toast.makeText(this, VAGA.equals(p.acao) ? "Mandando a vaga para o PC..." : "Falando com o PC...", Toast.LENGTH_SHORT).show();
        String cookie = cookieDe(url);
        new Thread(() -> {
            Resultado r = fazer(p, url, cookie);
            runOnUiThread(() -> terminou(p, url, r));
        }).start();
    }

    /** A sessão deste celular no PC: a do WebView (onde a página guardou o cookie) ou, se o Android não a entregar, a que o app acabou de pegar. */
    private static String cookieDe(String url) {
        String c = CookieManager.getInstance().getCookie(url + "/");
        return c != null && !c.isEmpty() ? c : SESSOES.get(url);
    }

    private Resultado fazer(Pedido p, String url, String cookie) {
        if (VAGA.equals(p.acao)) return enviarVaga(p, url, cookie);
        boolean parar = PARAR.equals(p.acao);
        return resultadoDe(ClientePc.postar(url, parar ? "/parar" : "/retomar", parar ? "{\"horas\": 12}" : "{}", cookie), "mensagem", "Pronto.");
    }

    private Resultado enviarVaga(Pedido p, String url, String cookie) {
        if (p.texto.isEmpty() && p.fotos.isEmpty()) {
            return new Resultado("Não veio texto nem foto para enviar. Compartilhe de novo o texto ou a foto da vaga.", false, false);
        }
        List<String> linhas = new ArrayList<>();
        int certas = 0, total = Math.max(1, p.fotos.size());
        for (int n = 0; n < total; n++) {
            String foto = "";
            if (!p.fotos.isEmpty()) {
                try {
                    foto = Fotos.comoJpegBase64(getContentResolver(), p.fotos.get(n));
                } catch (Exception | OutOfMemoryError e) {
                    linhas.add("Não consegui abrir a foto " + (n + 1) + ".");
                }
            }
            String texto = n == 0 ? p.texto : "";
            if (texto.isEmpty() && foto.isEmpty()) continue;
            ClientePc.Resposta r = ClientePc.postar(url, "/vaga", ClientePc.corpoDaVaga(texto, foto), cookie);
            Resultado um = resultadoDe(r, "resumo", "Vaga enviada.");
            if (um.semSessao || r.falha != null) return um;  // Sem sessão ou sem rede: as outras fotos também não iriam
            if (um.ok) certas++;
            linhas.add(um.texto);
        }
        String cabeca = certas == total ? (total == 1 ? "Vaga enviada ao PC ✔" : "As " + total + " fotos foram para o PC ✔")
                : certas > 0 ? "Mandei " + certas + " de " + total + " para o PC." : "Não consegui mandar a vaga:";
        String fim = p.cortado ? "\n\n(O texto era grande demais: mandei só as primeiras 20 mil letras.)" : "";
        return new Resultado(cabeca + "\n\n" + String.join("\n\n", linhas) + fim, certas > 0, false);
    }

    /** A resposta do PC vira o aviso da tela: o texto que o PC mandou, ou o erro em português. */
    private static Resultado resultadoDe(ClientePc.Resposta r, String campo, String padrao) {
        if (r.falha != null) return new Resultado("Não consegui falar com o PC: " + r.falha.motivo + ".\n\n" + r.falha.dica, false, false);
        if (r.status == 401) return new Resultado("", false, true);  // O PC não conhece este celular: pede o código
        if (r.status == 200) {
            String t = ClientePc.campo(r.corpo, campo);
            return new Resultado(t == null || t.isEmpty() ? padrao : t, true, false);
        }
        String erro = ClientePc.campo(r.corpo, "erro");
        return new Resultado(erro == null || erro.isEmpty() ? "O PC respondeu com erro (código " + r.status + ")." : erro, false, false);
    }

    private void terminou(Pedido p, String url, Resultado r) {
        if (isFinishing() || isDestroyed()) return;
        if (!r.semSessao) {
            dizer(r.ok ? "Pronto" : "Não deu certo", r.texto);
        } else if (p.jaPediuCodigo) {
            dizer("Não deu certo", "O PC não aceitou a entrada deste celular. Confira o código no PC (Ferramentas > Página do celular) e tente de novo.");
        } else {
            pedirCodigo(p, url, null);
        }
    }

    /** Sem sessão ainda: pede o código de 6 números que o PC mostra, entra e então manda o pedido. O código não fica guardado. */
    private void pedirCodigo(Pedido p, String url, String motivo) {
        EditText codigo = new EditText(this);
        codigo.setInputType(InputType.TYPE_CLASS_NUMBER);
        codigo.setHint("000000");
        codigo.setFilters(new InputFilter[]{new InputFilter.LengthFilter(6)});
        LinearLayout caixa = new LinearLayout(this);
        caixa.setPadding(dp(24), dp(8), dp(24), 0);
        caixa.addView(codigo, new LinearLayout.LayoutParams(-1, -2));
        AlertDialog janela = new AlertDialog.Builder(this)
                .setTitle("Código do PC")
                .setMessage((motivo == null ? "" : motivo + "\n\n") + "Digite o código de 6 números que o AutoCandidato mostra no PC (Ferramentas > Página do celular).")
                .setView(caixa)
                .setPositiveButton("Entrar", (d, w) -> entrar(p, url, codigo.getText().toString().trim()))
                .setNegativeButton("Cancelar", null)
                .create();
        janela.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);  // O teclado de números já abre
        janela.show();
        codigo.requestFocus();
    }

    private void entrar(Pedido p, String url, String codigo) {
        Toast.makeText(this, "Entrando no PC...", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            ClientePc.Resposta r = ClientePc.postar(url, "/entrar", "{\"codigo\": " + ClientePc.json(codigo) + "}", null);
            runOnUiThread(() -> entrou(p, url, r));
        }).start();
    }

    private void entrou(Pedido p, String url, ClientePc.Resposta r) {
        if (isFinishing() || isDestroyed()) return;
        if (r.falha != null) {
            dizer("Não deu certo", "Não consegui falar com o PC: " + r.falha.motivo + ".\n\n" + r.falha.dica);
        } else if (r.status == 200 && r.setCookie != null) {
            SESSOES.put(url, ClientePc.cookieParaEnviar(r.setCookie));
            CookieManager.getInstance().setCookie(url + "/", r.setCookie);  // O WebView também fica logado: a página abre já pronta
            CookieManager.getInstance().flush();
            p.jaPediuCodigo = true;
            web.loadUrl(url + "/");
            executar(p, url);
        } else {
            String erro = ClientePc.campo(r.corpo, "erro");
            if (erro == null || erro.isEmpty()) erro = "O PC respondeu com erro (código " + r.status + ").";
            if (erro.contains("muitas tentativas")) dizer("Não deu certo", erro);
            else pedirCodigo(p, url, erro);
        }
    }

    private void dizer(String titulo, String texto) {
        if (isFinishing() || isDestroyed()) return;
        new AlertDialog.Builder(this).setTitle(titulo).setMessage(texto).setPositiveButton("OK", null).show();
    }

    // --- As telas ---

    private View montarWeb() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.fundo));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " AutoCandidatoApp");  // A página sabe que já está dentro do app
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String alvo = String.valueOf(r.getUrl());
                // As páginas do próprio PC (casa ou fora de casa) ficam dentro do app: a sessão e a página de controle continuam
                if (Enderecos.doMesmoPc(alvo, prefs.getString("url_casa", ""), prefs.getString("url_fora", ""))) return false;
                // Link de fora (curso, vaga, site): abre no navegador do celular. Só http e https; nada de fora carrega dentro do app
                if (r.isForMainFrame() && Enderecos.abreNoNavegador(alvo)) abrirNoNavegador(alvo);
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) {
                    ClientePc.Falha f = falhaDoWebView(e.getErrorCode());
                    mostrarConfiguracao("Não consegui abrir a página do PC: " + motivo(e.getErrorCode(), e.getDescription()) + ".\n\n" + f.dica, true);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                return escolherArquivo(cb);
            }
        });
        web.setVisibility(View.GONE);
        return web;
    }

    private View montarCarregando() {
        carregando = new LinearLayout(this);
        carregando.setOrientation(LinearLayout.VERTICAL);
        carregando.setGravity(Gravity.CENTER);
        carregando.setBackgroundColor(getColor(R.color.fundo));
        carregando.setPadding(dp(24), dp(24), dp(24), dp(24));
        carregando.addView(new ProgressBar(this));
        textoCarregando = texto("", 16, R.color.texto);
        textoCarregando.setGravity(Gravity.CENTER);
        carregando.addView(textoCarregando, linha(16));
        carregando.setVisibility(View.GONE);
        return carregando;
    }

    private View montarConfiguracao() {
        configuracao = new ScrollView(this);
        configuracao.setFillViewport(true);
        configuracao.setBackgroundColor(getColor(R.color.fundo));
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setPadding(dp(20), dp(20), dp(20), dp(24));
        TextView titulo = texto("AutoCandidato no celular", 22, R.color.texto);
        titulo.setTypeface(Typeface.DEFAULT_BOLD);
        aviso = texto("", 16, R.color.texto);
        aviso.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);  // O leitor de tela (TalkBack) fala o erro quando ele muda
        listaResultados = new LinearLayout(this);
        listaResultados.setOrientation(LinearLayout.VERTICAL);
        campoCasa = campo("192.168.0.10:8765");
        campoCasa.setText(Enderecos.semProtocolo(prefs.getString("url_casa", "")));
        campoFora = campo("100.64.0.5:8765");
        campoFora.setText(Enderecos.semProtocolo(prefs.getString("url_fora", "")));
        campoFora.setImeOptions(EditorInfo.IME_ACTION_GO);
        campoFora.setOnEditorActionListener((v, a, e) -> {
            salvarEConectar();
            return true;
        });
        botaoPrincipal = botao("Conectar", true);
        botaoPrincipal.setOnClickListener(v -> salvarEConectar());
        botaoTestar = botao("Testar conexão", false);
        botaoTestar.setOnClickListener(v -> testarConexao());
        c.addView(titulo);
        c.addView(aviso, linha(8));
        c.addView(listaResultados, linha(4));
        c.addView(rotulo("Em casa (o celular no mesmo Wi-Fi do PC)", campoCasa), linha(16));
        c.addView(campoCasa, linha(4));
        c.addView(rotulo("Fora de casa (pelo Tailscale: o endereço começa com 100)", campoFora), linha(12));
        c.addView(campoFora, linha(4));
        c.addView(botaoPrincipal, linha(20));
        c.addView(botaoTestar, linha(10));
        c.addView(texto("O app tenta primeiro o endereço de casa e depois o de fora, e abre o primeiro que responder. "
                + "Os dois endereços aparecem no PC, em Ferramentas > Página do celular.", 13, R.color.texto_fraco), linha(16));
        c.addView(texto(nomeEVersao(), 13, R.color.texto_fraco), linha(20));
        configuracao.addView(c, new ViewGroup.LayoutParams(-1, -2));
        return configuracao;
    }

    private String nomeEVersao() {
        try {
            PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            return "AutoCandidato " + pi.versionName + " (versão " + pi.getLongVersionCode() + ")";
        } catch (Exception e) {
            return "AutoCandidato";
        }
    }

    /** A tela de configuração e de erro: 'erro' deixa o texto vermelho e põe o botão grande "Tentar de novo". */
    private void mostrarConfiguracao(String texto, boolean erro) {
        geracao++;  // Uma busca que ainda estava rodando deixa de valer
        aviso.setText(texto);
        aviso.setTextColor(getColor(erro ? R.color.erro : R.color.texto));
        listaResultados.removeAllViews();
        botaoPrincipal.setText(erro ? "Tentar de novo" : "Conectar");
        mostrar(configuracao);
    }

    /** Uma linha por endereço testado (✔ ou ✘ e o motivo) e, embaixo, a dica de cada tipo de erro. */
    private void mostrarTestes(ClientePc.Teste[] testes) {
        listaResultados.removeAllViews();
        LinkedHashSet<ClientePc.Falha> dicas = new LinkedHashSet<>();
        for (ClientePc.Teste t : testes) {
            listaResultados.addView(texto(t.linha(), 15, t.ok() ? R.color.ok : R.color.erro), linha(4));
            if (!t.ok()) dicas.add(t.falha);
        }
        for (ClientePc.Falha f : dicas) listaResultados.addView(texto("Dica: " + f.dica, 14, R.color.texto_fraco), linha(6));
    }

    private void salvarEConectar() {
        String casa = Enderecos.normalizar(campoCasa.getText().toString()), fora = Enderecos.normalizar(campoFora.getText().toString());
        if (casa == null || fora == null || (casa.isEmpty() && fora.isEmpty())) {
            avisoDeCampo(casa == null || fora == null);
            return;
        }
        prefs.edit().putString("url_casa", casa).putString("url_fora", fora).apply();
        campoCasa.setText(Enderecos.semProtocolo(casa));
        campoFora.setText(Enderecos.semProtocolo(fora));
        procurar(null);
    }

    private void testarConexao() {
        String casa = Enderecos.normalizar(campoCasa.getText().toString()), fora = Enderecos.normalizar(campoFora.getText().toString());
        if (casa == null || fora == null || (casa.isEmpty() && fora.isEmpty())) {
            avisoDeCampo(casa == null || fora == null);
            return;
        }
        List<String> rotulos = new ArrayList<>(), urls = new ArrayList<>();
        adicionar(rotulos, urls, CASA, casa);
        adicionar(rotulos, urls, FORA, fora);
        esconderTeclado();
        int minha = ++geracao;
        listaResultados.removeAllViews();
        listaResultados.addView(texto("Testando...", 15, R.color.texto_fraco), linha(4));
        botaoTestar.setEnabled(false);
        String[] r = rotulos.toArray(new String[0]), u = urls.toArray(new String[0]);
        new Thread(() -> {
            ClientePc.Teste[] testes = ClientePc.testarEmOrdem(r, u, ClientePc.LIMITE_TESTE_MS, false);  // Aqui mostra os dois, mesmo que o primeiro responda
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                botaoTestar.setEnabled(true);
                if (minha == geracao) mostrarTestes(testes);
            });
        }).start();
    }

    private void avisoDeCampo(boolean invalido) {
        aviso.setText(invalido ? "Esse endereço não vale. Use só o número do PC na rede de casa (começa com 192.168, 10 ou 172) ou no Tailscale (começa com 100), "
                + "como 192.168.0.10:8765." : "Digite pelo menos um endereço do PC.");
        aviso.setTextColor(getColor(R.color.erro));
    }

    // --- Pedaços de tela ---

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    private TextView texto(String t, int sp, int cor) {
        TextView v = new TextView(this);
        v.setText(t);
        v.setTextSize(sp);
        v.setTextColor(getColor(cor));
        return v;
    }

    /** O nome de um campo, ligado a ele para o leitor de tela dizer qual campo é. */
    private TextView rotulo(String t, EditText para) {
        TextView v = texto(t, 14, R.color.texto_fraco);
        para.setId(View.generateViewId());
        v.setLabelFor(para.getId());
        return v;
    }

    private LinearLayout.LayoutParams linha(int margemDeCima) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(margemDeCima);
        return p;
    }

    private Button botao(String t, boolean principal) {
        Button b = new Button(this);
        b.setText(t);
        b.setAllCaps(false);
        b.setTextSize(18);
        b.setTextColor(getColor(principal ? R.color.branco : R.color.destaque));
        GradientDrawable fundo = new GradientDrawable();
        fundo.setCornerRadius(dp(12));
        fundo.setColor(getColor(principal ? R.color.azul : R.color.cartao));
        if (!principal) fundo.setStroke(dp(2), getColor(R.color.destaque));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(getColor(R.color.borda)), fundo, null));
        b.setMinHeight(dp(56));
        b.setMinimumHeight(dp(56));
        return b;
    }

    private EditText campo(String dica) {
        EditText e = new EditText(this);
        e.setHint(dica);
        e.setSingleLine(true);
        e.setTextSize(17);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        e.setTextColor(getColor(R.color.texto));
        e.setHintTextColor(getColor(R.color.texto_fraco));
        GradientDrawable fundo = new GradientDrawable();
        fundo.setColor(getColor(R.color.cartao));
        fundo.setStroke(dp(1), getColor(R.color.borda));
        fundo.setCornerRadius(dp(10));
        e.setBackground(fundo);
        e.setPadding(dp(12), dp(12), dp(12), dp(12));
        return e;
    }

    // --- Erros do WebView ---

    /** O erro do navegador em português simples. */
    private static String motivo(int codigo, CharSequence descricao) {
        ClientePc.Falha f = falhaDoWebView(codigo);
        return f == ClientePc.Falha.OUTRO ? String.valueOf(descricao) : f.motivo;
    }

    private static ClientePc.Falha falhaDoWebView(int codigo) {
        switch (codigo) {
            case WebViewClient.ERROR_CONNECT:
                return ClientePc.Falha.RECUSOU;
            case WebViewClient.ERROR_TIMEOUT:
                return ClientePc.Falha.TEMPO;
            case WebViewClient.ERROR_HOST_LOOKUP:
                return ClientePc.Falha.ENDERECO;
            default:
                return ClientePc.Falha.OUTRO;
        }
    }

    /** Na primeira abertura depois de uma atualização, diz a versão nova. */
    private void avisarSeAtualizou() {
        try {
            PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            long versao = pi.getLongVersionCode(), vista = prefs.getLong("versao_vista", 0);
            if (vista != 0 && vista != versao) Toast.makeText(this, "App atualizado para a versão " + pi.versionName + ".", Toast.LENGTH_LONG).show();
            prefs.edit().putLong("versao_vista", versao).apply();
        } catch (Exception e) {
            // O aviso não é essencial: sem ele o app funciona igual
        }
    }

    // --- Foto da vaga na página (câmera e galeria) ---

    /** Câmera + galeria para o campo de foto da página (a foto da vaga vai para o PC). */
    private boolean escolherArquivo(ValueCallback<Uri[]> cb) {
        if (retorno != null) retorno.onReceiveValue(null);
        retorno = cb;
        Intent galeria = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
        Intent escolha = Intent.createChooser(galeria, "Foto da vaga");
        try {
            ContentValues v = new ContentValues();
            v.put(MediaStore.Images.Media.DISPLAY_NAME, "vaga_" + System.currentTimeMillis() + ".jpg");
            v.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
            fotoDaCamera = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v);
            Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, fotoDaCamera);
            escolha.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{camera});
        } catch (Exception e) {
            fotoDaCamera = null;
        }
        try {
            startActivityForResult(escolha, PEDIDO_ARQUIVO);
        } catch (Exception e) {
            retorno = null;
            return false;
        }
        return true;
    }

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent dados) {
        if (pedido != PEDIDO_ARQUIVO || retorno == null) return;
        Uri[] saida = null;
        if (resultado == RESULT_OK) {
            if (dados != null && dados.getData() != null) saida = new Uri[]{dados.getData()};
            else if (fotoDaCamera != null) saida = new Uri[]{fotoDaCamera};
        }
        retorno.onReceiveValue(saida);
        retorno = null;
    }

    // --- Menu ---

    @Override
    public boolean onCreateOptionsMenu(Menu m) {
        m.add(0, 1, 0, "Endereços do PC");
        m.add(0, 2, 1, "Recarregar");
        m.add(0, 3, 2, "Procurar atualização do app");
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(MenuItem i) {
        if (i.getItemId() == 1) mostrarConfiguracao("Os dois endereços do seu PC. O app tenta primeiro o de casa e depois o de fora, e abre o primeiro que responder.", false);
        else if (i.getItemId() == 2) procurar(null);
        else if (i.getItemId() == 3) Atualizador.procurar(this, true);
        return true;
    }

    @Override
    public void onBackPressed() {
        if (web.getVisibility() == View.VISIBLE && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
