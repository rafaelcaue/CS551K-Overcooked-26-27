# CS551K · Overcooked AI

Build a team of two Jason agents that cook and serve dishes together. Each agent decides what its own chef does. Both agents receive the same kitchen state, and a shared Java environment sends their actions over one connection. See the assessment brief for more details.

The repository containing the source code is available at: [https://github.com/rafaelcaue/CS551K-Overcooked-26-27](https://github.com/rafaelcaue/CS551K-Overcooked-26-27)

## Run a practice match

### Method 1 (Docker Startup)

You need a browser, Docker with Compose, and JDK 17 or 21. The first build downloads the dependencies. Open two terminals in the extracted project folder.

**1. Start the game server** in the first terminal.

```sh
cd src/overcooked_demo
./up.sh
```

In Windows PowerShell, run `docker compose up --build` from the same folder.

### Method 2 (Python)

On a machine with Python 3.12, you can run the server directly.

**1. Start the game server** in the first terminal. From the project folder on Linux or macOS:

```sh
cd src/overcooked_demo/server
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

On Windows, create the environment with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` for the last two commands. When you finish, press Ctrl+C in the Python server terminal and in the Jason terminal. Running the server directly creates no Docker resources to clean up.

### Next Steps (both methods)

**2. Start the Jason team** in the second terminal.

```sh
cd src/SymbolicAIAgent
./gradlew run
```

On Windows, run `gradlew.bat run` in that folder. The wrapper starts both agents.

**3. Open the kitchen** at <http://localhost:5000>. Select a layout to preview its stations and the starting positions of both chefs. You can browse the kitchens before connecting Jason. When the team is connected, choose a duration in seconds and start the match. Both chefs move randomly in the starter.

All ten practice kitchens award points only for onion soup. Check the orders for the required number of onions. Counter Circuit also has a tomato dispenser, but its orders all require three onions.


### Method 1 (Docker Shutdown)

**4. Shut down after your last match.** Press Ctrl+C in the Jason terminal to stop both agents. In the Docker server terminal, press Ctrl+C to stop the foreground server. When the prompt returns, run the following command from `src/overcooked_demo` to remove the stopped container and the project network.

```sh
./down.sh
```

If you have already closed the server terminal, open a new one in the project folder and run `./src/overcooked_demo/down.sh`. In Windows PowerShell, run `docker compose down` from `src/overcooked_demo`. The script runs that same command, so either command completes the cleanup.

## Develop your team

- The [Jason interface reference](src/SymbolicAIAgent/README.md) describes Jason code structure as well as the action and belief vocabulary. The bridge reports positions and orientations, held objects, pots and their contents, outstanding orders, the clock and score.


## Adding custom layouts

To add a layout, use an existing JSON file under `src/overcooked_demo/server/overcooked_ai_py/data/layouts/` as a template. Mark exactly two starting squares, `1` and `2`. Add its filename without the extension to `layouts` in `src/overcooked_demo/server/config.json`. Rebuild the server to make it available in the selector.

## Credits

The cooking simulation and artwork come from the Center for Human-Compatible AI's *Overcooked-AI* benchmark. The practice kitchens and this project's Java integration draw on Margarita H. Radeva's Overcooked AI game and symbolic-agent work, maintained by Rafael C. Cardoso. The [engine licence](src/overcooked_demo/server/overcooked_ai_py/LICENSE) and [Socket.IO browser client licence](src/overcooked_demo/server/static/lib/socket.io-LICENSE.txt) accompany the distribution.
