import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

public class TicketServer {
    private static final List<String> TICKETS = new ArrayList<>();

    public static void main(String[] args) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress(8081), 0);
        server.createContext("/tickets", TicketServer::handleTickets);
        server.setExecutor(null);
        System.out.println("Java TicketServer running on http://localhost:8081/tickets");
        server.start();
    }

    private static void handleTickets(HttpExchange exchange) throws IOException {
        String response;
        if ("POST".equalsIgnoreCase(exchange.getRequestMethod())) {
            String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            int id = TICKETS.size() + 1;
            TICKETS.add("Ticket #" + id + ": " + body);
            response = "{\"status\":\"created\",\"ticket_id\":" + id + "}";
        } else {
            response = "{\"count\":" + TICKETS.size() + ",\"tickets\":" + TICKETS.toString() + "}";
        }
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        byte[] bytes = response.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(200, bytes.length);
        try (OutputStream os = exchange.getResponseBody()) {
            os.write(bytes);
        }
    }
}
