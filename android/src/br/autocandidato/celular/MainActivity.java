package br.autocandidato.celular;

import android.app.Activity;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Janela do celular para o AutoCandidato do PC: guarda o endereço e mostra a página de controle (parar tudo, mandar foto de vaga). */
public class MainActivity extends Activity {
    private static final int PEDIDO_ARQUIVO = 7;
    private SharedPreferences prefs;
    private WebView web;
    private LinearLayout configuracao;
    private EditText campo;
    private TextView aviso;
    private ValueCallback<Uri[]> retorno;
    private Uri fotoDaCamera;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("autocandidato", MODE_PRIVATE);
        LinearLayout raiz = new LinearLayout(this);
        raiz.setOrientation(LinearLayout.VERTICAL);
        raiz.addView(montarConfiguracao(), new LinearLayout.LayoutParams(-1, -1));
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " AutoCandidatoApp");  // A página sabe que já está dentro do app
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) {
                    mostrarConfiguracao("Não consegui falar com o PC (" + e.getDescription()
                            + "). Confira se o AutoCandidato está aberto, a página do celular ligada e o endereço abaixo.");
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                return escolherArquivo(cb);
            }
        });
        raiz.addView(web, new LinearLayout.LayoutParams(-1, -1));
        setContentView(raiz);
        String url = prefs.getString("url", "");
        if (parear(getIntent())) {
            // já abriu a página com o código
        } else if (url.isEmpty()) {
            mostrarConfiguracao("Digite o endereço que o AutoCandidato mostra no PC (Ferramentas > Página do celular), por exemplo 192.168.0.10:8765.");
        } else {
            abrir(url);
        }
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        parear(i);
    }

    /** Link do QR (autocandidato://parear?u=http://IP:PORTA&c=CODIGO): guarda o endereço e abre a página já com o código. */
    private boolean parear(Intent i) {
        Uri d = i == null ? null : i.getData();
        if (d == null || !"autocandidato".equals(d.getScheme())) return false;
        String u = d.getQueryParameter("u"), c = d.getQueryParameter("c");
        if (u == null || c == null || !c.matches("\\d{1,12}") || !u.matches("http://[\\w.\\-]+(:\\d{1,5})?") || !redeLocal(Uri.parse(u).getHost())) {
            mostrarConfiguracao("Esse link de pareamento não parece do seu PC. Digite o endereço à mão.");
            return true;
        }
        prefs.edit().putString("url", u).apply();
        campo.setText(u.replace("http://", ""));
        configuracao.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
        web.loadUrl(u + "/parear?c=" + c);
        return true;
    }

    /** Só endereços de rede de casa ou Tailscale: um link de fora não leva o app para outro site. */
    private static boolean redeLocal(String h) {
        if (h == null) return false;
        if (h.equals("localhost")) return true;
        String[] p = h.split("\\.");
        if (p.length != 4) return false;
        try {
            int a = Integer.parseInt(p[0]), b = Integer.parseInt(p[1]);
            return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31) || (a == 100 && b >= 64 && b <= 127);
        } catch (NumberFormatException e) {
            return false;
        }
    }

    private View montarConfiguracao() {
        configuracao = new LinearLayout(this);
        configuracao.setOrientation(LinearLayout.VERTICAL);
        int m = (int) (20 * getResources().getDisplayMetrics().density);
        configuracao.setPadding(m, m, m, m);
        TextView titulo = new TextView(this);
        titulo.setText("AutoCandidato no celular");
        titulo.setTextSize(22);
        aviso = new TextView(this);
        aviso.setPadding(0, m / 2, 0, m / 2);
        campo = new EditText(this);
        campo.setHint("192.168.0.10:8765");
        campo.setSingleLine(true);
        campo.setImeOptions(EditorInfo.IME_ACTION_GO);
        campo.setText(prefs.getString("url", "").replace("http://", ""));
        Button ok = new Button(this);
        ok.setText("Conectar");
        ok.setOnClickListener(v -> conectar());
        campo.setOnEditorActionListener((v, a, e) -> { conectar(); return true; });
        configuracao.addView(titulo);
        configuracao.addView(aviso);
        configuracao.addView(campo);
        configuracao.addView(ok);
        return configuracao;
    }

    private void conectar() {
        String t = campo.getText().toString().trim();
        if (t.isEmpty()) return;
        if (!t.startsWith("http://") && !t.startsWith("https://")) t = "http://" + t;
        prefs.edit().putString("url", t).apply();
        abrir(t);
    }

    private void abrir(String url) {
        configuracao.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
        web.loadUrl(url);
    }

    private void mostrarConfiguracao(String texto) {
        aviso.setText(texto);
        web.setVisibility(View.GONE);
        configuracao.setVisibility(View.VISIBLE);
    }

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

    @Override
    public boolean onCreateOptionsMenu(Menu m) {
        m.add(0, 1, 0, "Trocar endereço do PC");
        m.add(0, 2, 1, "Recarregar");
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(MenuItem i) {
        if (i.getItemId() == 1) mostrarConfiguracao("Digite o novo endereço do PC.");
        else if (i.getItemId() == 2) web.reload();
        return true;
    }

    @Override
    public void onBackPressed() {
        if (web.getVisibility() == View.VISIBLE && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
