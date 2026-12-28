package br.autocandidato.celular;

import java.io.IOException;
import java.net.ConnectException;
import java.net.InetAddress;
import java.net.NoRouteToHostException;
import java.net.ServerSocket;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import java.util.Objects;

/**
 * Teste da lógica do app que não depende do Android (endereços, JSON, limite de texto e a conversa com a página do PC).
 * Quem roda é o tests/test_app_android_5054.py, com o JDK da pasta de ferramentas. Fica fora de src: não entra no APK.
 * Uso: TesteLogica [endereço-do-PC código endereço-de-porta-fechada]
 */
public class TesteLogica {
    private static int feitos = 0;

    private static void confere(boolean ok, String oQue) {
        feitos++;
        if (!ok) {
            System.out.println("FALHOU: " + oQue);
            System.exit(1);
        }
    }

    private static void igual(Object esperado, Object veio, String oQue) {
        confere(Objects.equals(esperado, veio), oQue + " (esperado=" + esperado + ", veio=" + veio + ")");
    }

    public static void main(String[] a) throws Exception {
        enderecos();
        links();
        json();
        limiteDeTexto();
        falhas();
        if (a.length >= 3) comOPc(a[0], a[1], a[2]);
        System.out.println("OK " + feitos);
    }

    private static void enderecos() {
        for (String h : new String[]{"192.168.0.10", "10.1.2.3", "172.16.0.1", "172.31.255.254", "100.64.0.5", "100.127.255.254", "127.0.0.1", "localhost"}) {
            confere(Enderecos.redeLocal(h), "deveria ser rede local: " + h);
        }
        for (String h : new String[]{"8.8.8.8", "172.32.0.1", "172.15.0.1", "100.63.0.1", "100.128.0.1", "10.0.site.com", "192.168.0.256", "192.168.0",
                "192.168.0.1.5", "example.com", "", "192.168.x.1", null}) {
            confere(!Enderecos.redeLocal(h), "NÃO deveria ser rede local: " + h);
        }
        confere(Enderecos.foraDeCasa("100.64.0.5") && Enderecos.foraDeCasa("100.127.255.254"), "100.64/10 é fora de casa (Tailscale)");
        confere(!Enderecos.foraDeCasa("192.168.0.10") && !Enderecos.foraDeCasa("10.1.2.3") && !Enderecos.foraDeCasa("100.128.0.1")
                && !Enderecos.foraDeCasa("100.63.0.1") && !Enderecos.foraDeCasa(null), "o resto é em casa");
        igual("http://192.168.0.10:8765", Enderecos.normalizar("192.168.0.10:8765"), "endereço com porta");
        igual("http://192.168.0.10:8765", Enderecos.normalizar(" 192.168.0.10 "), "sem porta usa a de sempre");
        igual("http://100.64.0.5:8766", Enderecos.normalizar("http://100.64.0.5:8766/"), "tira o http e a barra");
        igual("", Enderecos.normalizar("   "), "campo vazio");
        igual("", Enderecos.normalizar(null), "campo nulo");
        for (String ruim : new String[]{"https://192.168.0.10:8765", "8.8.8.8:8765", "10.0.site.com", "192.168.0.10:99999", "192.168.0.10:0",
                "192.168.0.10/abc", "javascript:alert(1)", "http://evil.com@192.168.0.10", "exemplo.com:8765"}) {
            confere(Enderecos.normalizar(ruim) == null, "endereço ruim aceito: " + ruim);
        }
        confere(Enderecos.linkValido("http://192.168.0.10:8765", "123456"), "link bom do QR");
        confere(Enderecos.linkValido("http://100.64.0.5:8765", "000001"), "link bom do QR (Tailscale)");
        confere(!Enderecos.linkValido("http://192.168.0.10:8765", "12ab"), "código com letra");
        confere(!Enderecos.linkValido("http://192.168.0.10:8765", "1234567890123"), "código grande demais");
        confere(!Enderecos.linkValido("http://10.0.site.com", "123456"), "nome que parece IP");
        confere(!Enderecos.linkValido("http://exemplo.com:8765", "123456"), "site de fora");
        confere(!Enderecos.linkValido(null, "123456") && !Enderecos.linkValido("http://192.168.0.10", null), "nulos");
        igual("192.168.0.10:8765", Enderecos.semProtocolo("http://192.168.0.10:8765"), "sem protocolo");
        igual("100.64.0.5", Enderecos.hostDe("http://100.64.0.5:8765"), "o IP do endereço");
    }

    /** Links da página do PC (plano de estudos, cursos): do PC ficam no app, o resto vai para o navegador do celular. */
    private static void links() {
        String casa = "http://192.168.0.10:8765", fora = "http://100.64.0.5:8765";
        for (String doPc : new String[]{"http://192.168.0.10:8765/", "http://192.168.0.10:8765/estudo?semana=1#hoje", "http://192.168.0.10:8765",
                "HTTP://192.168.0.10:8765/x", "http://100.64.0.5:8765/parear?c=123456"}) {
            confere(Enderecos.doMesmoPc(doPc, casa, fora), "é página do PC e deve ficar no app: " + doPc);
        }
        for (String deFora : new String[]{"https://www.udemy.com/course/python", "http://exemplo.com/vaga", "http://192.168.0.10:9999/", "http://192.168.0.11:8765/",
                "https://192.168.0.10:8765/", "http://192.168.0.10:8765@exemplo.com/", "http://192.168.0.10:8765.exemplo.com/", "http://192.168.0.10/", "javascript:alert(1)",
                "intent://x#Intent;scheme=http;end", "autocandidato://parear?u=http://192.168.0.10:8765&c=1", "file:///sdcard/x", "", null}) {
            confere(!Enderecos.doMesmoPc(deFora, casa, fora), "NÃO é página do PC: " + deFora);
        }
        confere(Enderecos.doMesmoPc("http://192.168.0.10:80/x", "http://192.168.0.10"), "sem porta é a 80");
        confere(!Enderecos.doMesmoPc("http://192.168.0.10:8765/", "", null), "sem endereço salvo nada é do PC");
        for (String navegador : new String[]{"https://www.udemy.com/course/python", "http://exemplo.com", "HTTPS://A.com?q=1", "https://www.coursera.org/learn/x#aula"}) {
            confere(Enderecos.abreNoNavegador(navegador), "deve abrir no navegador: " + navegador);
        }
        for (String nunca : new String[]{"javascript:alert(1)", "intent://x#Intent;scheme=http;end", "file:///sdcard/x", "autocandidato://parear?u=a&c=1", "tel:123",
                "mailto:a@b.com", "http://", "https:///x", "", null}) {
            confere(!Enderecos.abreNoNavegador(nunca), "NUNCA deve abrir: " + nunca);
        }
    }

    private static void json() {
        igual("\"a\\\"b\\\\c\\nd\\te\"", ClientePc.json("a\"b\\c\nd\te"), "json escapa aspas, barra e quebras");
        igual("\"\\u0001\"", ClientePc.json("\u0001"), "json escapa caractere de controle");
        igual("{\"texto\": \"oi\", \"foto\": \"\"}", ClientePc.corpoDaVaga("oi", ""), "corpo da vaga");
        String resposta = "{\"ok\": true, \"resumo\": \"✅ 1 vaga(s) lida(s):\\n• Cargo \\\"X\\\" — Empresa: ok\\u00e9 \\\\ fim\"}";
        igual("✅ 1 vaga(s) lida(s):\n• Cargo \"X\" — Empresa: oké \\ fim", ClientePc.campo(resposta, "resumo"), "campo com escapes");
        igual(null, ClientePc.campo(resposta, "erro"), "campo que não existe");
        igual("código errado", ClientePc.campo("{\"erro\":\"código errado\"}", "erro"), "sem espaços");
        igual("x", ClientePc.campo("{\"a\": 1, \"erro\" : \"x\"}", "erro"), "com espaços antes dos dois pontos");
        igual(null, ClientePc.campo(null, "erro"), "json nulo");
        igual("autocandidato=abc_DEF-1", ClientePc.cookieParaEnviar("autocandidato=abc_DEF-1; HttpOnly; SameSite=Strict; Path=/"), "cookie para enviar");
        igual("", ClientePc.cookieParaEnviar(null), "cookie nulo");
    }

    private static void limiteDeTexto() {
        StringBuilder grande = new StringBuilder();
        for (int i = 0; i < 25_000; i++) grande.append('a');
        igual(20_000, ClientePc.cortar(grande.toString()).length(), "corta no limite do PC");
        igual(20_000, ClientePc.MAX_TEXTO, "o limite é o do PC");
        igual("abc", ClientePc.cortar("  abc \n"), "tira os espaços das pontas");
        igual("", ClientePc.cortar(null), "texto nulo");
        StringBuilder emoji = new StringBuilder();
        for (int i = 0; i < 19_999; i++) emoji.append('a');
        emoji.append("😀😀");  // O primeiro emoji começa na última letra que cabe
        String cortado = ClientePc.cortar(emoji.toString());
        confere(cortado.length() == 19_999 && !Character.isHighSurrogate(cortado.charAt(cortado.length() - 1)), "não corta um emoji no meio");
    }

    private static void falhas() {
        igual(ClientePc.Falha.TEMPO, ClientePc.falhaDe(new SocketTimeoutException("x")), "tempo esgotado");
        igual(ClientePc.Falha.ENDERECO, ClientePc.falhaDe(new UnknownHostException("x")), "endereço que não existe");
        igual(ClientePc.Falha.RECUSOU, ClientePc.falhaDe(new ConnectException("failed to connect: ECONNREFUSED (Connection refused)")), "conexão recusada");
        igual(ClientePc.Falha.SEM_CAMINHO, ClientePc.falhaDe(new ConnectException("ENETUNREACH (Network is unreachable)")), "rede sem caminho");
        igual(ClientePc.Falha.SEM_CAMINHO, ClientePc.falhaDe(new NoRouteToHostException("x")), "sem rota");
        igual(ClientePc.Falha.OUTRO, ClientePc.falhaDe(new IOException("x")), "outro erro");
        for (ClientePc.Falha f : ClientePc.Falha.values()) confere(!f.motivo.isEmpty() && !f.dica.isEmpty(), "toda falha tem motivo e dica: " + f);
    }

    /** A conversa de verdade com a página do PC (o servidor_mobile.py ligado pelo teste em Python, no próprio computador). */
    private static void comOPc(String base, String codigo, String fechado) throws Exception {
        ClientePc.Teste teste = ClientePc.testar("Em casa", base, 3000);
        confere(teste.ok(), "a página do PC deveria responder: " + teste.linha());
        confere(teste.linha().startsWith("✔ Em casa (127.0.0.1:"), "a linha do teste mostra ✔ e o endereço: " + teste.linha());
        ClientePc.Teste recusado = ClientePc.testar("Fora de casa", fechado, 3000);
        igual(ClientePc.Falha.RECUSOU, recusado.falha, "porta fechada: o PC recusou");
        confere(recusado.linha().startsWith("✘ Fora de casa (") && recusado.linha().contains("recusou"), "a linha do erro mostra ✘ e o motivo: " + recusado.linha());

        // Um aparelho que aceita a conexão e nunca responde: tempo esgotado dentro do limite
        try (ServerSocket mudo = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"))) {
            long ini = System.currentTimeMillis();
            ClientePc.Teste sem = ClientePc.testar("Em casa", "http://127.0.0.1:" + mudo.getLocalPort(), 600);
            igual(ClientePc.Falha.TEMPO, sem.falha, "servidor mudo: tempo esgotado");
            confere(System.currentTimeMillis() - ini < 5000, "o teste respeita o limite de tempo");
        }

        // A ordem: casa primeiro, fora depois; no app para no primeiro que responde
        String[] rotulos = {"Em casa", "Fora de casa"};
        ClientePc.Teste[] casaFalha = ClientePc.testarEmOrdem(rotulos, new String[]{fechado, base}, 1000, true);
        confere(casaFalha.length == 2 && !casaFalha[0].ok() && casaFalha[1].ok() && casaFalha[0].rotulo.equals("Em casa"), "o de casa falha e o de fora responde");
        ClientePc.Teste[] casaOk = ClientePc.testarEmOrdem(rotulos, new String[]{base, fechado}, 1000, true);
        confere(casaOk.length == 1 && casaOk[0].ok(), "para no primeiro que responde");
        ClientePc.Teste[] os2 = ClientePc.testarEmOrdem(rotulos, new String[]{base, fechado}, 1000, false);
        confere(os2.length == 2 && os2[0].ok() && !os2[1].ok(), "o botão Testar conexão mostra os dois");

        // Sem sessão o PC pede o código
        ClientePc.Resposta sem = ClientePc.postar(base, "/vaga", ClientePc.corpoDaVaga("vaga de teste", ""), null);
        igual(401, sem.status, "sem sessão o PC responde 401");
        confere(ClientePc.campo(sem.corpo, "erro") != null, "o PC explica o erro");
        String errado = codigo.equals("000000") ? "111111" : "000000";
        ClientePc.Resposta recusa = ClientePc.postar(base, "/entrar", "{\"codigo\": " + ClientePc.json(errado) + "}", null);
        igual(401, recusa.status, "código errado");
        confere(ClientePc.campo(recusa.corpo, "erro").contains("código errado"), "o PC diz que o código está errado");
        ClientePc.Resposta dentro = ClientePc.postar(base, "/entrar", "{\"codigo\": " + ClientePc.json(codigo) + "}", null);
        igual(200, dentro.status, "código certo entra");
        confere(dentro.setCookie != null && dentro.setCookie.contains("HttpOnly"), "o PC dá o cookie da sessão");
        String cookie = ClientePc.cookieParaEnviar(dentro.setCookie);
        confere(cookie.startsWith("autocandidato="), "o cookie para enviar tem o nome certo");

        // Com a sessão: vaga de texto (com acento, aspas, quebra de linha e emoji), vaga com foto, e os dois controles
        String texto = "Vaga: Analista de TI \"júnior\"\nSalário: R$ 3.000 — 😀 \\ fim";
        ClientePc.Resposta vaga = ClientePc.postar(base, "/vaga", ClientePc.corpoDaVaga(texto, ""), cookie);
        igual(200, vaga.status, "vaga de texto: " + vaga.corpo);
        confere(ClientePc.campo(vaga.corpo, "resumo").contains("vaga(s) lida(s)"), "o resumo da vaga volta");
        ClientePc.Resposta foto = ClientePc.postar(base, "/vaga", ClientePc.corpoDaVaga("", "data:image/jpeg;base64,AQIDBAU="), cookie);
        igual(200, foto.status, "vaga só com foto: " + foto.corpo);
        ClientePc.Resposta vazia = ClientePc.postar(base, "/vaga", ClientePc.corpoDaVaga("", ""), cookie);
        igual(400, vazia.status, "vaga sem nada");
        confere(ClientePc.campo(vazia.corpo, "erro").contains("o texto ou a foto"), "o erro em português vem do PC");
        StringBuilder enorme = new StringBuilder();
        for (int i = 0; i < 30_000; i++) enorme.append('b');
        ClientePc.Resposta cortada = ClientePc.postar(base, "/vaga", ClientePc.corpoDaVaga(ClientePc.cortar(enorme.toString()), ""), cookie);
        igual(200, cortada.status, "texto grande cortado no limite passa: " + cortada.corpo);
        ClientePc.Resposta passou = ClientePc.postar(base, "/vaga", ClientePc.corpoDaVaga(enorme.toString(), ""), cookie);
        igual(400, passou.status, "texto grande sem cortar o PC recusa (por isso o app corta)");
        ClientePc.Resposta parou = ClientePc.postar(base, "/parar", "{\"horas\": 12}", cookie);
        igual(200, parou.status, "parar tudo");
        confere(ClientePc.campo(parou.corpo, "mensagem").contains("parado"), "a mensagem de parar vem do PC");
        ClientePc.Resposta voltou = ClientePc.postar(base, "/retomar", "{}", cookie);
        igual(200, voltou.status, "retomar tudo");
        confere(ClientePc.campo(voltou.corpo, "mensagem").contains("retomado"), "a mensagem de retomar vem do PC");

        // Sem rede: não levanta erro, devolve a falha
        ClientePc.Resposta semRede = ClientePc.postar(fechado, "/parar", "{}", cookie);
        igual(-1, semRede.status, "sem rede o status é -1");
        igual(ClientePc.Falha.RECUSOU, semRede.falha, "sem rede a falha é a de conexão recusada");
    }
}
