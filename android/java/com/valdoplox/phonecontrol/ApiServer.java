package com.valdoplox.phonecontrol;

import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** API HTTP mínima, solo en 127.0.0.1 y protegida con token. */
final class ApiServer extends Thread {
    static final int PORT = 8766;
    private static final String TAG = "PhoneControl";

    private final ControlService service;
    private final String token;
    private final ExecutorService pool = Executors.newFixedThreadPool(4);
    private volatile boolean running = true;
    private ServerSocket server;

    ApiServer(ControlService service) {
        super("phonecontrol-api");
        this.service = service;
        this.token = Prefs.token(service);
        setDaemon(true);
    }

    @Override
    public void run() {
        try {
            server = new ServerSocket();
            server.setReuseAddress(true);
            server.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), PORT));
            Log.i(TAG, "API local en 127.0.0.1:" + PORT);
            while (running) {
                Socket socket = server.accept();
                pool.execute(() -> handle(socket));
            }
        } catch (IOException exc) {
            if (running) {
                Log.e(TAG, "API detenida", exc);
            }
        }
    }

    void stopServer() {
        running = false;
        try {
            if (server != null) {
                server.close();
            }
        } catch (IOException ignored) {
            // cerrando
        }
        pool.shutdownNow();
    }

    private void handle(Socket socket) {
        try (Socket s = socket) {
            s.setSoTimeout(30000);
            BufferedReader in = new BufferedReader(
                    new InputStreamReader(s.getInputStream(), StandardCharsets.ISO_8859_1));
            String request = in.readLine();
            if (request == null) {
                return;
            }
            Map<String, String> headers = new HashMap<>();
            String line;
            while ((line = in.readLine()) != null && !line.isEmpty()) {
                int colon = line.indexOf(':');
                if (colon > 0) {
                    headers.put(line.substring(0, colon).trim().toLowerCase(),
                            line.substring(colon + 1).trim());
                }
            }
            String[] parts = request.split(" ");
            if (parts.length < 2) {
                sendJson(s, 400, error("petición inválida"));
                return;
            }
            String method = parts[0];
            if (!"GET".equals(method) && !"POST".equals(method)) {
                sendJson(s, 405, error("método no permitido"));
                return;
            }
            String target = parts[1];
            String path = target;
            String query = "";
            int mark = target.indexOf('?');
            if (mark >= 0) {
                path = target.substring(0, mark);
                query = target.substring(mark + 1);
            }
            Map<String, String> params = parseQuery(query);
            String given = headers.get("x-auth-token");
            if (given == null) {
                given = params.get("token");
            }
            if (!token.equals(given)) {
                sendJson(s, 401, error("token inválido o ausente"));
                return;
            }
            try {
                route(s, path, params);
            } catch (Exception exc) {
                Log.w(TAG, "acción falló", exc);
                sendJson(s, 500, error(exc.getMessage() == null
                        ? exc.getClass().getSimpleName() : exc.getMessage()));
            }
        } catch (Exception exc) {
            Log.w(TAG, "conexión falló", exc);
        }
    }

    private void route(Socket s, String path, Map<String, String> p) throws Exception {
        switch (path) {
            case "/health":
                sendJson(s, 200, new JSONObject().put("ok", true).put("backend", "accessibility"));
                break;
            case "/status":
                sendJson(s, 200, service.status());
                break;
            case "/screenshot":
                send(s, 200, "image/png", service.screenshot());
                break;
            case "/tap": {
                boolean ok = service.tap(intParam(p, "x"), intParam(p, "y"));
                sendJson(s, ok ? 200 : 500, new JSONObject().put("ok", ok));
                break;
            }
            case "/swipe": {
                boolean ok = service.swipe(
                        intParam(p, "x1"), intParam(p, "y1"),
                        intParam(p, "x2"), intParam(p, "y2"),
                        intParamDefault(p, "ms", 300));
                sendJson(s, ok ? 200 : 500, new JSONObject().put("ok", ok));
                break;
            }
            case "/text":
                service.typeText(param(p, "value"));
                sendJson(s, 200, new JSONObject().put("ok", true));
                break;
            case "/key":
                service.pressKey(param(p, "name"));
                sendJson(s, 200, new JSONObject().put("ok", true));
                break;
            case "/apps":
                sendJson(s, 200, service.apps());
                break;
            case "/launch":
                service.launch(param(p, "package"));
                sendJson(s, 200, new JSONObject().put("ok", true));
                break;
            default:
                sendJson(s, 404, error("ruta desconocida: " + path));
        }
    }

    private static Map<String, String> parseQuery(String query) throws Exception {
        Map<String, String> out = new HashMap<>();
        if (query == null || query.isEmpty()) {
            return out;
        }
        for (String pair : query.split("&")) {
            if (pair.isEmpty()) {
                continue;
            }
            int eq = pair.indexOf('=');
            String key = eq < 0 ? pair : pair.substring(0, eq);
            String value = eq < 0 ? "" : pair.substring(eq + 1);
            out.put(URLDecoder.decode(key, "UTF-8"), URLDecoder.decode(value, "UTF-8"));
        }
        return out;
    }

    private static String param(Map<String, String> params, String key) {
        String value = params.get(key);
        return value == null ? "" : value;
    }

    private static int intParam(Map<String, String> params, String key) throws IOException {
        String value = params.get(key);
        if (value == null) {
            throw new IOException("falta el parámetro " + key);
        }
        try {
            return Integer.parseInt(value);
        } catch (NumberFormatException exc) {
            throw new IOException("parámetro inválido " + key + ": " + value);
        }
    }

    private static int intParamDefault(Map<String, String> params, String key, int fallback)
            throws IOException {
        return params.containsKey(key) ? intParam(params, key) : fallback;
    }

    private static JSONObject error(String message) throws Exception {
        return new JSONObject().put("ok", false).put("error", message);
    }

    private static void sendJson(Socket socket, int code, JSONObject body) throws IOException {
        send(socket, code, "application/json; charset=utf-8",
                body.toString().getBytes(StandardCharsets.UTF_8));
    }

    private static void sendJson(Socket socket, int code, JSONArray body) throws IOException {
        send(socket, code, "application/json; charset=utf-8",
                body.toString().getBytes(StandardCharsets.UTF_8));
    }

    private static void send(Socket socket, int code, String type, byte[] body)
            throws IOException {
        String status;
        switch (code) {
            case 200:
                status = "200 OK";
                break;
            case 400:
                status = "400 Bad Request";
                break;
            case 401:
                status = "401 Unauthorized";
                break;
            case 404:
                status = "404 Not Found";
                break;
            case 405:
                status = "405 Method Not Allowed";
                break;
            default:
                status = "500 Internal Server Error";
                break;
        }
        OutputStream out = socket.getOutputStream();
        String head = "HTTP/1.1 " + status + "\r\n"
                + "Content-Type: " + type + "\r\n"
                + "Content-Length: " + body.length + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "Connection: close\r\n"
                + "\r\n";
        out.write(head.getBytes(StandardCharsets.ISO_8859_1));
        out.write(body);
        out.flush();
    }
}
