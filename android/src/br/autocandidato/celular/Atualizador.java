package br.autocandidato.celular;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.pm.ApplicationInfo;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

/**
 * Atualiza o próprio app: olha a última versão publicada no GitHub e, se o APK de lá for diferente do instalado, baixa, confere o SHA-256 e entrega
 * ao instalador do Android (que ainda pede o seu OK). O Android só aceita a troca se o APK novo vier assinado com a mesma chave deste.
 */
public class Atualizador {
    static final String SITE = "https://api.github.com/repos/felpscybernet/AutoCandidato/releases/latest";
    private static final long INTERVALO = 6L * 60 * 60 * 1000;  // a busca sozinha, no máximo a cada 6 horas

    /** Na abertura do app: procura de tempos em tempos e só fala se houver versão nova. */
    static void aoAbrir(Activity a) {
        SharedPreferences p = a.getSharedPreferences("autocandidato", Activity.MODE_PRIVATE);
        long agora = System.currentTimeMillis();
        if (agora - p.getLong("ultima_busca", 0) < INTERVALO) return;
        p.edit().putLong("ultima_busca", agora).apply();
        procurar(a, false);
    }

    /** Procura a versão nova. 'avisar' = pedido no menu: responde também quando não há nada novo ou quando dá erro. */
    static void procurar(Activity a, boolean avisar) {
        new Thread(() -> {
            try {
                JSONObject versao = new JSONObject(baixarTexto(enderecoDaBusca(a)));
                JSONObject apk = acharApk(versao.optJSONArray("assets"));
                if (apk == null) {
                    dizer(a, avisar, "A versão mais nova não traz o app do celular.");
                    return;
                }
                File instalado = new File(a.getApplicationInfo().sourceDir);
                String digest = apk.optString("digest", "");  // "sha256:..." (o GitHub põe em cada arquivo da versão)
                boolean igual = digest.startsWith("sha256:") ? digest.substring(7).equalsIgnoreCase(sha256(instalado))
                        : apk.optLong("size", -1) == instalado.length();
                if (igual) {
                    dizer(a, avisar, "O app do celular já está na versão mais nova.");
                    return;
                }
                String nome = versao.optString("tag_name", "nova");
                a.runOnUiThread(() -> new AlertDialog.Builder(a)
                        .setTitle("Tem app novo")
                        .setMessage("Tem uma versão nova do app do celular (" + nome + "). Atualizar agora? O Android vai pedir a sua confirmação.")
                        .setPositiveButton("Atualizar agora", (d, w) -> atualizar(a, apk))
                        .setNegativeButton("Depois", null)
                        .show());
            } catch (Exception e) {
                dizer(a, avisar, "Não deu para procurar atualização (" + e.getClass().getSimpleName() + "). Confira a internet do celular.");
            }
        }).start();
    }

    private static void atualizar(Activity a, JSONObject apk) {
        if (!a.getPackageManager().canRequestPackageInstalls()) {  // A primeira vez: o Android pede para liberar "instalar apps" para este app
            Toast.makeText(a, "Permita que o AutoCandidato instale apps e depois toque em Procurar atualização do app de novo.", Toast.LENGTH_LONG).show();
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName())));
            return;
        }
        Toast.makeText(a, "Baixando o app novo...", Toast.LENGTH_LONG).show();
        new Thread(() -> {
            PackageInstaller instalador = a.getPackageManager().getPackageInstaller();
            PackageInstaller.Session sessao = null;
            try {
                String digest = apk.optString("digest", "");
                long tamanho = apk.optLong("size", -1);
                PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
                p.setAppPackageName(a.getPackageName());
                if (Build.VERSION.SDK_INT >= 31) p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
                int id = instalador.createSession(p);
                sessao = instalador.openSession(id);
                MessageDigest soma = MessageDigest.getInstance("SHA-256");
                HttpURLConnection c = abrir(apk.getString("browser_download_url"), false);
                try (InputStream in = c.getInputStream(); OutputStream out = sessao.openWrite("AutoCandidato.apk", 0, tamanho)) {
                    byte[] b = new byte[65536];
                    int n;
                    while ((n = in.read(b)) > 0) {
                        out.write(b, 0, n);
                        soma.update(b, 0, n);
                    }
                    sessao.fsync(out);
                } finally {
                    c.disconnect();
                }
                if (digest.startsWith("sha256:") && !hex(soma.digest()).equalsIgnoreCase(digest.substring(7))) {
                    throw new SecurityException("o arquivo baixado não bate com o do GitHub");
                }
                PendingIntent volta = PendingIntent.getBroadcast(a, id, new Intent(a, InstalacaoReceiver.class),
                        PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0));
                sessao.commit(volta.getIntentSender());
            } catch (Exception e) {
                if (sessao != null) sessao.abandon();
                dizer(a, true, "Não deu para atualizar (" + e.getMessage() + ").");
            } finally {
                if (sessao != null) sessao.close();
            }
        }).start();
    }

    /** O endereço da busca. Só o app de teste (depurável) aceita trocá-lo, para ensaiar com um servidor local. */
    private static String enderecoDaBusca(Activity a) {
        boolean teste = (a.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        return teste ? a.getSharedPreferences("autocandidato", Activity.MODE_PRIVATE).getString("url_de_atualizacao", SITE) : SITE;
    }

    private static JSONObject acharApk(JSONArray arquivos) {
        if (arquivos == null) return null;
        for (int i = 0; i < arquivos.length(); i++) {
            JSONObject f = arquivos.optJSONObject(i);
            if (f != null && "AutoCandidato.apk".equals(f.optString("name"))) return f;
        }
        return null;
    }

    private static HttpURLConnection abrir(String endereco, boolean json) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(endereco).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(30000);
        c.setRequestProperty("User-Agent", "AutoCandidato-App");
        if (json) c.setRequestProperty("Accept", "application/vnd.github+json");
        if (c.getResponseCode() != 200) throw new IOException("resposta " + c.getResponseCode());
        return c;
    }

    private static String baixarTexto(String endereco) throws IOException {
        HttpURLConnection c = abrir(endereco, true);
        try (InputStream in = c.getInputStream()) {
            ByteArrayOutputStream saida = new ByteArrayOutputStream();
            byte[] b = new byte[8192];
            int n;
            while ((n = in.read(b)) > 0) saida.write(b, 0, n);
            return saida.toString("UTF-8");
        } finally {
            c.disconnect();
        }
    }

    private static String sha256(File arquivo) throws Exception {
        MessageDigest soma = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new FileInputStream(arquivo)) {
            byte[] b = new byte[65536];
            int n;
            while ((n = in.read(b)) > 0) soma.update(b, 0, n);
        }
        return hex(soma.digest());
    }

    private static String hex(byte[] bytes) {
        StringBuilder s = new StringBuilder();
        for (byte x : bytes) s.append(String.format("%02x", x));
        return s.toString();
    }

    private static void dizer(Activity a, boolean avisar, String texto) {
        if (avisar) a.runOnUiThread(() -> Toast.makeText(a, texto, Toast.LENGTH_LONG).show());
    }
}
