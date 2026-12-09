package kitchen;

import jason.asSyntax.Literal;
import jason.asSyntax.Term;
import org.json.JSONArray;
import org.json.JSONObject;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;

import static jason.asSyntax.ASSyntax.*;

/** Translates the engine's (column,row) coordinates and state into grounded AgentSpeak literals. */
final class Percepts {
    private static final Map<String, String> TILES = Map.of(
            " ", "floor", "X", "counter", "P", "pot", "O", "onion_dispenser",
            "T", "tomato_dispenser", "D", "dish_dispenser", "S", "serving");

    private Percepts() {}

    static Set<Literal> kitchen(JSONObject message) {
        Set<Literal> result = new HashSet<>();
        result.add(createLiteral("layout", createString(message.getString("layout"))));
        result.add(createLiteral("duration", createNumber(message.getDouble("duration"))));

        JSONArray terrain = message.getJSONArray("terrain");
        for (int y = 0; y < terrain.length(); y++) {
            JSONArray row = terrain.getJSONArray(y);
            for (int x = 0; x < row.length(); x++) {
                String code = row.getString(x);
                Term type = TILES.containsKey(code) ? createAtom(TILES.get(code)) : createStructure("symbol", createString(code));
                result.add(createLiteral("tile", createNumber(x), createNumber(y), type));
            }
        }

        JSONObject rules = message.getJSONObject("rules");
        result.add(createLiteral("max_ingredients", createNumber(rules.getInt("max_ingredients"))));
        result.add(createLiteral("order_bonus", createNumber(rules.getDouble("order_bonus"))));
        result.add(createLiteral("auto_cook", createAtom(Boolean.toString(rules.getBoolean("auto_cook")))));
        JSONArray recipes = rules.getJSONArray("recipes");
        for (int i = 0; i < recipes.length(); i++) {
            JSONObject recipe = recipes.getJSONObject(i);
            result.add(createLiteral("recipe", ingredients(recipe.getJSONArray("ingredients"), false),
                    createNumber(recipe.getInt("cook_ticks")), createNumber(recipe.getDouble("value"))));
        }
        return result;
    }

    static Set<Literal> snapshot(String match, JSONObject snap, String endStatus) {
        if (!match.equals(snap.getString("match_id"))) throw new IllegalArgumentException("Snapshot for a different match");
        Set<Literal> result = new HashSet<>();
        Term id = createString(match);
        Term tick = createNumber(snap.getInt("tick"));
        result.add(endStatus == null ? createLiteral("turn", id, tick)
                : createLiteral("ended", id, createAtom(endStatus)));
        result.add(createLiteral("tick", tick));
        result.add(createLiteral("score", createNumber(snap.getDouble("score"))));
        result.add(createLiteral("time_left", createNumber(snap.getDouble("time_left"))));

        JSONObject state = snap.getJSONObject("state");
        JSONArray players = state.getJSONArray("players");
        JSONArray rewards = snap.getJSONArray("reward_by_chef");
        JSONArray last = snap.getJSONArray("last_actions");
        for (int i = 0; i < players.length(); i++) {
            Term seat = createNumber(i);
            JSONObject player = players.getJSONObject(i);
            JSONArray pos = player.getJSONArray("position");
            result.add(createLiteral("position", seat, createNumber(pos.getInt(0)), createNumber(pos.getInt(1))));
            result.add(createLiteral("facing", seat, direction(player.getJSONArray("orientation"))));
            JSONObject held = player.optJSONObject("held_object");
            result.add(createLiteral("holding", seat, createAtom(held == null ? "none" : held.getString("name"))));
            if (held != null) soup(result, createStructure("hand", seat), held);
            result.add(createLiteral("reward", seat, createNumber(rewards.getDouble(i))));
            if (last.length() > 0) result.add(createLiteral("last_action", seat, createAtom(last.getString(i))));
        }

        JSONArray objects = state.getJSONArray("objects");
        for (int i = 0; i < objects.length(); i++) {
            JSONObject item = objects.getJSONObject(i);
            JSONArray pos = item.getJSONArray("position");
            Term x = createNumber(pos.getInt(0));
            Term y = createNumber(pos.getInt(1));
            result.add(createLiteral("object", x, y, createAtom(item.getString("name"))));
            soup(result, createStructure("at", x, y), item);
        }
        orders(result, state.getJSONArray("all_orders"), "allowed");
        orders(result, state.getJSONArray("bonus_orders"), "bonus");
        return result;
    }

    private static Term direction(JSONArray orientation) {
        int dx = orientation.getInt(0);
        int dy = orientation.getInt(1);
        if (dx == 0 && dy == -1) return createAtom("north");
        if (dx == 0 && dy == 1) return createAtom("south");
        if (dx == 1 && dy == 0) return createAtom("east");
        if (dx == -1 && dy == 0) return createAtom("west");
        throw new IllegalArgumentException("Invalid chef orientation " + orientation);
    }

    private static void orders(Set<Literal> result, JSONArray orders, String kind) {
        for (int i = 0; i < orders.length(); i++) {
            JSONArray items = orders.getJSONObject(i).getJSONArray("ingredients");
            result.add(createLiteral("order", createAtom(kind), createNumber(i), ingredients(items, false)));
        }
    }

    private static void soup(Set<Literal> result, Term location, JSONObject item) {
        if (!item.getString("name").equals("soup")) return;
        String status = item.getBoolean("is_ready") ? "ready" : item.getBoolean("is_cooking") ? "cooking" : "idle";
        result.add(createLiteral("soup", location, ingredients(item.getJSONArray("_ingredients"), true),
                createAtom(status), createNumber(item.getInt("cooking_tick")), createNumber(item.getInt("cook_time"))));
    }

    // Orders contain names; soup ingredients are objects with names and the soup's own position.
    private static Term ingredients(JSONArray items, boolean inSoup) {
        Term[] terms = new Term[items.length()];
        for (int i = 0; i < terms.length; i++) {
            String name = inSoup ? items.getJSONObject(i).getString("name") : items.getString(i);
            terms[i] = createAtom(name);
        }
        return createList(terms);
    }
}
