package br.autocandidato.celular;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ConnectException;
import java.net.HttpURLConnection;
import java.net.NoRouteToHostException;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.net.UnknownHostException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Fala com a página do PC (servidor_mobile.py): testa se o endereço responde e manda os pedidos (/entrar, /vaga, /parar, /retomar) do mesmo jeito
 * que a página faz. Sem nada do Android, para o teste rodar no computador. Nunca guarda nem mostra o código nem o cookie.
 */
final class ClientePc {
    static final int LIMITE_TESTE_MS = 2500;       // Cada endereço tem 2,5 segundos para responder
    static final int LIMITE_PEDIDO_MS = 120_000;   // Ler uma vaga com foto no PC pode levar uns segundos
    static final int MAX_TEXTO = 20_000;           // O mesmo limite do PC (MAX_TEXTO do servidor_mobile.py)
    static final String CABECALHO = "X-AutoCandidato";  // Só a página do app põe esse cabeçalho: o PC recusa pedido sem ele

    private ClientePc() {
    }

    /** O que deu errado, em português simples, com a dica do que fazer. */
    enum Falha {
        RECUSOU("o PC recusou a conexão (a página do celular está desligada, ou a porta está errada)",
                "No PC, abra o AutoCandidato e ligue a Página do celular (Ferramentas > Página do celular)."),
        TEMPO("o PC não respondeu a tempo (o celular não está na mesma rede do PC, ou o PC está desligado)",
                "Em casa, o celular precisa estar no mesmo Wi-Fi do PC. Fora de casa, instale o Tailscale no PC e no celular, ligue os dois "
                        + "e use o endereço que começa com 100."),
        SEM_CAMINHO("não existe caminho até o PC (o celular está em outra rede)",
                "Em casa, ligue o Wi-Fi da casa. Fora de casa, ligue o Tailscale no celular e no PC e use o endereço que começa com 100."),
        ENDERECO("não achei esse endereço", "Confira o endereço que a janela Página do celular mostra no PC, por exemplo 192.168.0.10:8765."),
        BLOQUEADO("o PC não aceita este celular (o acesso de fora de casa está desligado no PC)",
                "No PC, em Ferramentas > Página do celular, ligue o acesso de fora de casa (Tailscale)."),
        OUTRO_APARELHO("nesse endereço não é o AutoCandidato",
                "Use o endereço que a janela Página do celular do AutoCandidato mostra: pode ser que outro aparelho esteja com esse número."),
        OUTRO("deu um erro de conexão", "Confira a internet e a rede do celular e tente de novo.");

        final String motivo, dica;

        Falha(String motivo, String dica) {
            this.motivo = motivo;
            this.dica = dica;
        }
    }

    /** O resultado de testar um endereço (rotulo = "Em casa" ou "Fora de casa"). */
    static final class Teste {
        final String rotulo, url;
        final Falha falha;  // null = respondeu

        Teste(String rotulo, String url, Falha falha) {
            this.rotulo = rotulo;
            this.url = url;
            this.falha = falha;
        }

        boolean ok() {
            return falha == null;
        }

        String linha() {
            return (ok() ? "✔ " : "✘ ") + rotulo + " (" + Enderecos.semProtocolo(url) + "): " + (ok() ? "o PC respondeu" : falha.motivo);
        }
    }

    /** A resposta do PC a um pedido. Se não deu nem para falar com o PC, status = -1 e 'falha' diz por quê. */
    static final class Resposta {
        final int status;
        final String corpo, setCookie;
        final Falha falha;

        Resposta(int status, String corpo, String setCookie, Falha falha) {
            this.status = status;
            this.corpo = corpo == null ? "" : corpo;
            this.setCookie = setCookie;
            this.falha = falha;
        }
    }

    // --- Testar os endereços ---

    /** Testa os endereços na ordem dada. Com 'paraNoPrimeiro', para no primeiro que responder (os outros nem são tentados). */
    static Teste[] testarEmOrdem(String[] rotulos, String[] urls, int limiteMs, boolean paraNoPrimeiro) {
        List<Teste> feitos = new ArrayList<>();
        for (int i = 0; i < urls.length; i++) {
            Teste t = testar(rotulos[i], urls[i], limiteMs);
            feitos.add(t);
            if (t.ok() && paraNoPrimeiro) break;
        }
        return feitos.toArray(new Teste[0]);
    }

    /** GET /manifest.json (não pede código): tem que responder 200 e ser o AutoCandidato, não outro aparelho com o mesmo número. */
    static Teste testar(String rotulo, String url, int limiteMs) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url + "/manifest.json").openConnection();
            c.setConnectTimeout(limiteMs);
            c.setReadTimeout(limiteMs);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            int status = c.getResponseCode();
            if (status == 403) return new Teste(rotulo, url, Falha.BLOQUEADO);
            if (status != 200) return new Teste(rotulo, url, Falha.OUTRO_APARELHO);
            String corpo = ler(c.getInputStream(), 4096);
            return new Teste(rotulo, url, corpo.contains("AutoCandidato") ? null : Falha.OUTRO_APARELHO);
        } catch (IOException e) {
            return new Teste(rotulo, url, falhaDe(e));
        } finally {
            if (c != null) c.disconnect();
        }
    }

    static Falha falhaDe(Exception e) {
        if (e instanceof UnknownHostException) return Falha.ENDERECO;
        if (e instanceof SocketTimeoutException) return Falha.TEMPO;
        if (e instanceof NoRouteToHostException) return Falha.SEM_CAMINHO;
        String m = String.valueOf(e.getMessage()).toLowerCase();
        if (e instanceof ConnectException) {
            if (m.contains("refused")) return Falha.RECUSOU;
            if (m.contains("unreachable") || m.contains("no route")) return Falha.SEM_CAMINHO;
            return Falha.TEMPO;
        }
        return Falha.OUTRO;
    }

    // --- Os pedidos ---

    /** POST em JSON, com o cabeçalho que só o app põe e (se tiver) o cookie da sessão. */
    static Resposta postar(String base, String caminho, String json, String cookie) {
        HttpURLConnection c = null;
        try {
            byte[] corpo = json.getBytes(StandardCharsets.UTF_8);
            c = (HttpURLConnection) new URL(base + caminho).openConnection();
            c.setConnectTimeout(5000);
            c.setReadTimeout(LIMITE_PEDIDO_MS);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setRequestMethod("POST");
            c.setDoOutput(true);  // Sem "modo contínuo" de propósito: nele um 401 do PC perde a mensagem de erro
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            c.setRequestProperty(CABECALHO, "1");
            if (cookie != null && !cookie.isEmpty()) c.setRequestProperty("Cookie", cookie);
            try (OutputStream saida = c.getOutputStream()) {
                saida.write(corpo);
            }
            int status = c.getResponseCode();
            InputStream entrada = status >= 400 ? c.getErrorStream() : c.getInputStream();
            String texto = entrada == null ? "" : ler(entrada, 1_000_000);
            String setCookie = null;
            for (Map.Entry<String, List<String>> h : c.getHeaderFields().entrySet()) {
                if (h.getKey() != null && h.getKey().equalsIgnoreCase("Set-Cookie") && !h.getValue().isEmpty()) setCookie = h.getValue().get(0);
            }
            return new Resposta(status, texto, setCookie, null);
        } catch (IOException e) {
            return new Resposta(-1, "", null, falhaDe(e));
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** "autocandidato=VALOR; HttpOnly; ..." (o Set-Cookie do PC) -> "autocandidato=VALOR" (o que vai no cabeçalho Cookie). */
    static String cookieParaEnviar(String setCookie) {
        return setCookie == null ? "" : setCookie.split(";", 2)[0].trim();
    }

    static String corpoDaVaga(String texto, String foto) {
        return "{\"texto\": " + json(texto) + ", \"foto\": " + json(foto) + "}";
    }

    /** O texto da vaga no limite do PC (20 mil letras): o que passa é cortado, nunca quebra o envio. */
    static String cortar(String texto) {
        String t = texto == null ? "" : texto.trim();
        if (t.length() <= MAX_TEXTO) return t;
        int fim = Character.isHighSurrogate(t.charAt(MAX_TEXTO - 1)) ? MAX_TEXTO - 1 : MAX_TEXTO;  // Não corta no meio de um emoji
        return t.substring(0, fim);
    }

    // --- JSON pequeno (o PC só troca textos simples com o app) ---

    static String json(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
                    else b.append(c);
            }
        }
        return b.append('"').toString();
    }

    /** O texto do campo {"chave": "texto"} da resposta do PC, ou null se não tiver. */
    static String campo(String json, String chave) {
        if (json == null) return null;
        String alvo = "\"" + chave + "\"";
        int i = json.indexOf(alvo);
        while (i >= 0) {
            int j = pular(json, i + alvo.length());
            if (j < json.length() && json.charAt(j) == ':') {
                j = pular(json, j + 1);
                if (j < json.length() && json.charAt(j) == '"') return lerTexto(json, j + 1);
            }
            i = json.indexOf(alvo, i + 1);
        }
        return null;
    }

    private static int pular(String s, int de) {
        while (de < s.length() && Character.isWhitespace(s.charAt(de))) de++;
        return de;
    }

    private static String lerTexto(String s, int de) {
        StringBuilder b = new StringBuilder();
        for (int i = de; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"') break;
            if (c != '\\') {
                b.append(c);
                continue;
            }
            if (++i >= s.length()) break;
            char e = s.charAt(i);
            switch (e) {
                case 'n': b.append('\n'); break;
                case 't': b.append('\t'); break;
                case 'r': b.append('\r'); break;
                case 'b': b.append('\b'); break;
                case 'f': b.append('\f'); break;
                case 'u':
                    if (i + 4 < s.length()) {
                        try {
                            b.append((char) Integer.parseInt(s.substring(i + 1, i + 5), 16));
                        } catch (NumberFormatException x) {
                            // texto estranho do PC: ignora esse pedaço
                        }
                        i += 4;
                    }
                    break;
                default: b.append(e);
            }
        }
        return b.toString();
    }

    private static String ler(InputStream entrada, int max) throws IOException {
        try (InputStream in = entrada) {
            ByteArrayOutputStream saida = new ByteArrayOutputStream();
            byte[] b = new byte[4096];
            int n;
            while ((n = in.read(b)) > 0 && saida.size() < max) saida.write(b, 0, n);
            return saida.toString("UTF-8");
        }
    }
}
