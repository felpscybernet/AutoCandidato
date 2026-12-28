package br.autocandidato.celular;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Regras dos endereços do PC. Sem nada do Android, para o teste rodar no computador. */
final class Enderecos {
    static final int PORTA_PADRAO = 8765;  // A porta que a página do celular usa no PC (se estiver ocupada, ela tenta as 5 seguintes)
    private static final Pattern ENDERECO = Pattern.compile("http://([\\w.\\-]+)(?::(\\d{1,5}))?");
    private static final Pattern SO_O_PC = Pattern.compile("[\\w.\\-]+");
    private static final Pattern LINK = Pattern.compile("(?is)http://([\\w.\\-]+)(?::(\\d{1,5}))?(?:[/?#].*)?");

    private Enderecos() {
    }

    /** Os 4 números de um IPv4 (cada um de 0 a 255), ou null se não for um IPv4. Um nome como 10.0.site.com não passa. */
    private static int[] partes(String h) {
        if (h == null) return null;
        String[] p = h.split("\\.", -1);
        if (p.length != 4) return null;
        int[] n = new int[4];
        for (int i = 0; i < 4; i++) {
            if (!p[i].matches("\\d{1,3}")) return null;
            n[i] = Integer.parseInt(p[i]);
            if (n[i] > 255) return null;
        }
        return n;
    }

    /** Só endereços de rede de casa ou Tailscale: um link de fora não leva o app para outro site. */
    static boolean redeLocal(String h) {
        if ("localhost".equals(h)) return true;
        int[] p = partes(h);
        if (p == null) return false;
        int a = p[0], b = p[1];
        return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31) || (a == 100 && b >= 64 && b <= 127);
    }

    /** 100.64.0.0/10 é a faixa do Tailscale: é o endereço de "fora de casa". O resto da rede local é "em casa". */
    static boolean foraDeCasa(String h) {
        int[] p = partes(h);
        return p != null && p[0] == 100 && p[1] >= 64 && p[1] <= 127;
    }

    /** O IP de http://IP:PORTA, ou null se o texto não tiver esse formato. */
    static String hostDe(String url) {
        Matcher m = ENDERECO.matcher(url == null ? "" : url);
        return m.matches() ? m.group(1) : null;
    }

    /** http://IP[:PORTA] de uma rede de casa ou do Tailscale (porta de 1 a 65535). */
    static boolean enderecoValido(String url) {
        Matcher m = ENDERECO.matcher(url == null ? "" : url);
        if (!m.matches() || !redeLocal(m.group(1))) return false;
        if (m.group(2) == null) return true;
        int porta = Integer.parseInt(m.group(2));
        return porta >= 1 && porta <= 65535;
    }

    /** O que o link do QR traz (autocandidato://parear?u=ENDEREÇO&c=CÓDIGO): o endereço tem que ser do PC e o código só tem números. */
    static boolean linkValido(String u, String c) {
        return c != null && c.matches("\\d{1,12}") && enderecoValido(u);
    }

    /** O que a pessoa digitou vira http://IP:PORTA. "" se o campo está vazio; null se não vale (outro site, https, porta errada...). Sem porta, usa a de sempre. */
    static String normalizar(String digitado) {
        String t = digitado == null ? "" : digitado.trim();
        if (t.isEmpty()) return "";
        if (t.startsWith("http://")) t = t.substring(7);
        while (t.endsWith("/")) t = t.substring(0, t.length() - 1);
        if (SO_O_PC.matcher(t).matches()) t += ":" + PORTA_PADRAO;
        String url = "http://" + t;
        return enderecoValido(url) ? url : null;
    }

    /** "http://192.168.0.10:8765" -> "192.168.0.10:8765", como aparece nos campos. */
    static String semProtocolo(String url) {
        return url == null ? "" : url.replace("http://", "");
    }

    /** O link que a página do PC mostrou é de uma página do próprio PC (mesmo IP e mesma porta de um dos endereços salvos)? Então fica dentro do app. */
    static boolean doMesmoPc(String alvo, String... salvos) {
        String[] a = hostEPorta(alvo);
        if (a == null) return false;
        for (String s : salvos) {
            String[] b = hostEPorta(s);
            if (b != null && a[0].equalsIgnoreCase(b[0]) && a[1].equals(b[1])) return true;
        }
        return false;
    }

    private static String[] hostEPorta(String url) {
        Matcher m = LINK.matcher(url == null ? "" : url);  // "http://usuario@site" não passa: o endereço de verdade seria o do site
        return m.matches() ? new String[]{m.group(1), String.valueOf(m.group(2) == null ? 80 : Integer.parseInt(m.group(2)))} : null;
    }

    /** Link http ou https de qualquer site: abre no navegador do celular. Outros tipos (intent:, file:, javascript:...) nunca abrem. */
    static boolean abreNoNavegador(String alvo) {
        return alvo != null && alvo.matches("(?is)https?://[^/?#\\s]+(?:[/?#].*)?");
    }
}
