package kitchen;

import io.socket.client.IO;
import io.socket.client.Socket;
import jason.asSyntax.Literal;
import jason.asSyntax.StringTerm;
import jason.asSyntax.Structure;
import jason.environment.Environment;
import org.json.JSONObject;

import java.net.URI;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;
import java.util.logging.Level;

import static jason.asSyntax.ASSyntax.*;

/** One Socket.IO client for the whole MAS. Each Jason name owns exactly one seat. */
public class Kitchen extends Environment {
    private static final Map<String, Integer> SEATS = Map.of("chef0", 0, "chef1", 1);
    private static final Set<String> ACTIONS = Set.of("north", "south", "east", "west", "interact", "stay");

    private Socket socket;
    private String match;
    private int tick = -1;
    private final boolean[] sent = new boolean[2];
    // Both queues reference the same immutable frames. Taking a frame advances only that chef.
    private final Map<String, ArrayDeque<Frame>> pending = Map.of(
            "chef0", new ArrayDeque<>(), "chef1", new ArrayDeque<>());
    private Set<Literal> layout = Set.of();
    private String status;
    private Frame latest;
    private Frame terminal;
    private String terminalId;
    private final Set<String> awaitingTerminal = new HashSet<>();

    private record Frame(Set<Literal> layout, Set<Literal> state, Literal connection) {
        List<Literal> forSeat(int seat) {
            List<Literal> beliefs = new ArrayList<>(layout.size() + state.size() + 2);
            beliefs.add(createLiteral("self", createNumber(seat)));
            beliefs.add(connection);
            beliefs.addAll(layout);
            beliefs.addAll(state);
            return beliefs;
        }
    }

    @Override
    public void init(String[] args) {
        String url = System.getenv().getOrDefault("OVERCOOKED_URL", "http://localhost:5000");
        socket = IO.socket(URI.create(url));
        connection("connecting");
        socket.on(Socket.EVENT_CONNECT, ignored -> socket.emit("register_team"));
        socket.on(Socket.EVENT_CONNECT_ERROR, ignored -> connection("disconnected"));
        socket.on(Socket.EVENT_DISCONNECT, ignored -> disconnected());
        socket.on("team_registered", ignored -> connection("registered"));
        listen("registration_failed", message -> {
            getLogger().warning(message.optString("error"));
            connection("rejected");
        });
        listen("start_game", this::start);
        listen("state_update", this::update);
        listen("end_game", this::finish);
        getLogger().info("Connecting both chefs to " + url);
        socket.connect();
    }

    private void listen(String event, Consumer<JSONObject> handler) {
        socket.on(event, args -> {
            try {
                if (args.length == 0 || !(args[0] instanceof JSONObject message)) {
                    throw new IllegalArgumentException("Expected a JSON object");
                }
                handler.accept(message);
            } catch (RuntimeException exception) {
                getLogger().log(Level.WARNING, "Invalid " + event + " message", exception);
            }
        });
    }

    private synchronized void connection(String status) {
        if (status.equals(this.status)) return;
        this.status = status;
        publish(latest == null ? Set.of() : latest.state());
    }

    private synchronized void disconnected() {
        // A fresh socket registration starts a new session, including its two observation queues.
        String interrupted = match;
        for (var queue : pending.values()) queue.clear();
        awaitingTerminal.clear();
        terminal = null;
        terminalId = null;
        match = null;
        tick = -1;
        layout = Set.of();
        status = "disconnected";
        publish(interrupted == null ? Set.of()
                : Set.of(createLiteral("ended", createString(interrupted), createAtom("disconnected"))));
    }

    private synchronized void start(JSONObject message) {
        String id = message.getString("match_id");
        JSONObject snapshot = message.getJSONObject("snapshot");
        var metadata = Percepts.kitchen(message);
        var initial = Percepts.snapshot(id, snapshot, null);
        layout = Set.copyOf(metadata);
        match = id;
        publishTick(initial, snapshot.getInt("tick"));
        getLogger().info("Started " + message.getString("layout") + " (" + id + ")");
    }

    private synchronized void update(JSONObject snapshot) {
        if (!snapshot.getString("match_id").equals(match) || snapshot.getInt("tick") <= tick) return;
        publishTick(Percepts.snapshot(match, snapshot, null), snapshot.getInt("tick"));
    }

    private synchronized void finish(JSONObject message) {
        if (!message.getString("match_id").equals(match)) return;
        String endStatus = message.getString("status");
        JSONObject snapshot = message.getJSONObject("snapshot");
        var finalState = Percepts.snapshot(match, snapshot, endStatus);
        terminalId = match;
        match = null;
        publishTick(finalState, snapshot.getInt("tick"));
        terminal = latest;
        awaitingTerminal.addAll(SEATS.keySet());
        getLogger().info("Match " + endStatus + " with score " + snapshot.getInt("score"));
    }

    private void publishTick(Set<Literal> state, int newTick) {
        tick = newTick;
        sent[0] = sent[1] = false;
        publish(state);
    }

    private void publish(Set<Literal> state) {
        latest = new Frame(layout, Set.copyOf(state), createLiteral("connection", createAtom(status)));
        for (var queue : pending.values()) queue.addLast(latest);
        informAgsEnvironmentChanged();
    }

    @Override
    public synchronized Collection<Literal> getPercepts(String agent) {
        var queue = pending.get(agent);
        if (queue == null) return null;
        Frame frame = queue.pollFirst();
        if (frame == null) return null;

        var beliefs = frame.forSeat(SEATS.get(agent));
        if (frame == terminal && awaitingTerminal.remove(agent) && awaitingTerminal.isEmpty()) {
            // A new match can start once both chefs have received the entire preceding match.
            if (socket.connected()) socket.emit("match_observed", new JSONObject().put("match_id", terminalId));
            terminal = null;
            terminalId = null;
        }
        return beliefs;
    }

    @Override
    public synchronized List<Literal> consultPercepts(String agent) {
        Integer seat = SEATS.get(agent);
        return latest == null || seat == null ? List.of() : latest.forSeat(seat);
    }

    @Override
    public synchronized boolean executeAction(String agent, Structure action) {
        Integer chef = SEATS.get(agent);
        if (chef == null || !action.getFunctor().equals("act") || action.getArity() != 3) return false;
        if (!(action.getTerm(0) instanceof StringTerm id) || !id.getString().equals(match)
                || !action.getTerm(1).equals(createNumber(tick)) || !socket.connected()) return false;
        String choice = action.getTerm(2).toString();
        if (!ACTIONS.contains(choice) || sent[chef]) return false;

        socket.emit("action", new JSONObject().put("match_id", match).put("tick", tick)
                .put("chef", chef).put("action", choice));
        sent[chef] = true;
        return true;
    }

    @Override
    public synchronized void stop() {
        if (socket != null) {
            socket.off();
            socket.disconnect();
        }
        super.stop();
    }
}
