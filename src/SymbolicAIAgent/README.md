# Programming your team in Jason

The multi-agent system starts two independent Jason agents, `chef0` and `chef1`, from [chef.asl](chef.asl). A single [Java environment](src/main/java/kitchen/Kitchen.java) connects the team to the game. Each agent has its own belief base and intentions. Each can observe the entire kitchen and act for its own chef.

## Code structure

- [chef.asl](src/SymbolicAIAgent/chef.asl) contains a starter random movement plan. Both agents load this file. You can have separate agent files in your solution, or you can use a single one. Use `self(0)` or `self(1)` when a plan needs to distinguish the chefs.
- [kitchen.mas2j](src/SymbolicAIAgent/kitchen.mas2j) declares the two agents and the environment. You can give the agents separate AgentSpeak files here. 
-[Kitchen.java](src/main/java/kitchen/Kitchen.java) is the Java environment bridging the Jason agent with the OvercookedAI server. There shouldn't be any reason for you to modify this file, unless you want to add some Java implementation such as creating your own internal actions.
- [Percepts.java](src/main/java/kitchen/Percepts.java) translates the kitchen layout and game state into Jason percepts so both agents can reason about chef positions, held items, soup readiness, orders and the team score. Do not modify this file.
- External actions admissable by the Overcooked AI server include: north, south, east or west (to move in one of these directions), stay (stay in place), or interact (interacts with the square the chef faces). To interact with an object, stand next to it and face it. If the chef is facing another direction, send a movement command towards the object. The chef will turn in place. Send the interact action on the next tick to interact with it. Interacting then takes an ingredient. The same interaction action adds ingredients to a pot, starts cooking, plates a ready soup, and serves it. 

## Run the starter

Start the game server as described in the [project instructions](../../README.md). Install a Java development kit (JDK 17 or 21). Run this command from this directory.

```sh
./gradlew run
```

On Windows use `gradlew.bat run`. The first run downloads Gradle and the required Java libraries. Once the browser shows the team is connected, choose a layout and duration, then start a match. Leave the Jason process running between matches. Stop it with Ctrl+C. The default server is `http://localhost:5000`. Set `OVERCOOKED_URL` before starting Jason to use another address.

## Decisions and cooperation

The starter chooses a random cardinal direction each time a new `turn(Match,Tick)` belief arrives. Replace its plan with your own. Both chefs can use the same source and select plans using `self(0)` or `self(1)`. To give them different AgentSpeak sources, edit [kitchen.mas2j](kitchen.mas2j). Keep the agent names so the environment can route their actions. Agents can communicate using normal Jason messages, for example `.send(chef1,tell,bringing(dish))`.

Call `act(Match,Tick,Action)` with the match and tick from the current turn. The deadline between ticks is 167 milliseconds. The server applies both decisions together. The first action received for each chef before the tick closes is used. A missing decision becomes `stay`. A successful Jason action means the bridge dispatched the decision. Check `last_action` and the next snapshot for the outcome. Be careful not to send more than one action per tick.

## Percepts

The environment supplies the following beliefs with Jason's `source(percept)` annotation. Both agents see the same game state apart from their own `self` belief. A fresh snapshot replaces facts that no longer hold. Coordinates start at `(0,0)` in the top-left corner. X increases to the right and Y increases downwards.

| Belief | Meaning |
| --- | --- |
| `self(Seat)` | Your seat, 0 for `chef0` and 1 for `chef1`. |
| `connection(Status)` | `connecting`, `registered`, `disconnected` or `rejected`. |
| `turn(Match,Tick)` | A decision is open. Match IDs are strings. Each match starts with a new ID. |
| `ended(Match,Status)` | The match ended. The status is `finished`, `stopped`, `disconnected` or `error`. The last snapshot on a connected client includes the final team score. |
| `layout(Name)`, `duration(Seconds)` | Layout name as a string and the selected match duration. |
| `tile(X,Y,Type)` | `floor`, `counter`, `pot`, `onion_dispenser`, `tomato_dispenser`, `dish_dispenser` or `serving`. Other terrain codes appear as `symbol(Code)` with the original string. |
| `max_ingredients(N)`, `auto_cook(Bool)` | Pot capacity and whether a full pot starts cooking automatically. |
| `recipe(Ingredients,CookTicks,Value)`, `order_bonus(Multiplier)` | Cooking time, base reward and multiplier for bonus orders. Ingredients are a list such as `[onion,onion,onion]`. Check `order(allowed,Index,Ingredients)` to see which recipes currently score. |
| `order(Kind,Index,Ingredients)` | Indexed entry in the current `allowed` or `bonus` order list. Indices start at 0 within each list. |
| `position(Seat,X,Y)`, `facing(Seat,Direction)`, `holding(Seat,Item)` | Each chef's position, heading and held item. Empty hands are `none`. |
| `object(X,Y,Item)` | A free object on the map, including soup in a pot. Item names include `onion`, `tomato`, `dish` and `soup`. |
| `soup(Location,Ingredients,Status,CookingTick,CookTime)` | Location is `at(X,Y)` or `hand(Seat)`. Status is `idle`, `cooking` or `ready`. The engine reports −1 for timing fields while a soup is idle. |
| `tick(Tick)`, `time_left(Seconds)`, `score(Points)` | Current simulation tick, remaining game time and cumulative team score. |
| `last_action(Seat,Action)`, `reward(Seat,Points)` | Applied action and delivery reward for each chef on the last transition. No previous action exists in the initial snapshot. |

The game sends terrain and recipe rules once per match and a complete dynamic snapshot at each tick. Each chef senses every complete snapshot in order, even when its reasoning cycles fall behind the game. A decision for an elapsed tick fails. Both chefs receive the final snapshot before the next match becomes available. A lost controller connection clears outstanding snapshots and a new connection starts a fresh session. Jason removes obsolete percepts through its normal belief-update cycle. Your own beliefs and messages persist according to your plans, so scope match-specific commitments to the match ID or clear them when a new match starts.
