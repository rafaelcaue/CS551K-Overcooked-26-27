"""Local match server for the CS551K Jason team."""

import json
import os
from pathlib import Path
from threading import Lock

from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room, rooms

from game import Match
from overcooked_ai_py.mdp.overcooked_mdp import OvercookedGridworld


config_path = Path(os.environ.get("CONF_PATH", Path(__file__).with_name("config.json")))
with config_path.open(encoding="utf-8") as stream:
    config = json.load(stream)
layout_previews = {name: OvercookedGridworld.layout_preview(name) for name in config["layouts"]}

app = Flask(__name__, template_folder="static/templates")
socketio = SocketIO(app, async_mode="threading", async_handlers=False)
BROWSERS = "browsers"
lock = Lock()
team_sid = None
active_match = None
awaiting_match_id = None


@app.get("/")
def index():
    return render_template("index.html", layouts=config["layouts"], max_duration=config["max_duration"],
                           previews=layout_previews)


def lobby(to=BROWSERS):
    socketio.emit("lobby", {
        "team_connected": team_sid is not None,
        "busy": active_match is not None or awaiting_match_id is not None,
        "awaiting_team": awaiting_match_id is not None,
    }, to=to)


def notify(match, event, data):
    for sid in (match.owner, match.team):
        socketio.emit(event, data, to=sid)


def finish(match, status):
    # Called under lock, preserving the order of terminal and subsequent lobby events.
    global active_match, awaiting_match_id
    active_match = None
    awaiting_match_id = match.id if match.team == team_sid else None
    notify(match, "end_game", {"match_id": match.id, "status": status, "snapshot": match.snapshot()})
    lobby()


def play(match):
    # A duration of N seconds grants exactly N * ticks_per_second joint actions.
    # Wait one interval after each observation so both chefs can submit a decision.
    while True:
        socketio.sleep(1 / match.ticks_per_second)
        with lock:
            if match is not active_match:
                return
            try:
                match.step()
            except Exception:
                app.logger.exception("Match failed in layout %s", match.layout)
                finish(match, "error")
                return
            if match.finished:
                finish(match, "finished")
                return
            notify(match, "state_update", match.snapshot())


@socketio.on("watch")
def watch():
    with lock:
        if request.sid != team_sid:
            join_room(BROWSERS)
            lobby(request.sid)


@socketio.on("register_team")
def register_team():
    global team_sid
    with lock:
        if BROWSERS in rooms() or team_sid not in (None, request.sid):
            emit("registration_failed", {"error": "Only one Jason team can connect at a time."})
            return
        team_sid = request.sid
        emit("team_registered", {})
        lobby()


@socketio.on("match_observed")
def match_observed(data=None):
    """Release the lobby once both Jason agents have perceived the final state."""
    global awaiting_match_id
    with lock:
        if (request.sid != team_sid or awaiting_match_id is None or
                not isinstance(data, dict) or data.get("match_id") != awaiting_match_id):
            return False
        awaiting_match_id = None
        lobby()
        return True


@socketio.on("create")
def create(data=None):
    global active_match
    with lock:
        if BROWSERS not in rooms() or active_match is not None:
            emit("creation_failed", {"error": "A match can only start from an available browser lobby."})
            return
        if team_sid is None:
            emit("creation_failed", {"error": "Start the Jason team before starting a match."})
            return
        if awaiting_match_id is not None:
            emit("creation_failed", {"error": "Both Jason chefs must receive the previous final score first."})
            return
        params = data if isinstance(data, dict) else {}
        layout = params.get("layout")
        duration = params.get("duration")
        if layout not in config["layouts"]:
            emit("creation_failed", {"error": "Choose a layout from the list."})
            return
        if type(duration) is not int or not 1 <= duration <= config["max_duration"]:
            emit("creation_failed", {"error": f"Choose a duration from 1 to {config['max_duration']} seconds."})
            return
        try:
            match = Match(layout, duration, config["ticks_per_second"], request.sid, team_sid)
            start = match.start_info()
        except Exception:
            app.logger.exception("Could not load layout %s", layout)
            emit("creation_failed", {"error": f"Could not start layout {layout}. Check the server log."})
            return
        active_match = match
        notify(match, "start_game", start)
        lobby()
        socketio.start_background_task(play, match)


@socketio.on("action")
def action(data=None):
    with lock:
        match = active_match
        if (match is None or request.sid != match.team or
                not isinstance(data, dict) or data.get("match_id") != match.id):
            return False
        return match.queue_action(data.get("tick"), data.get("chef"), data.get("action"))


@socketio.on("leave")
def leave():
    with lock:
        if active_match and request.sid == active_match.owner:
            finish(active_match, "stopped")


@socketio.on("disconnect")
def disconnect(reason=None):
    global team_sid, awaiting_match_id
    with lock:
        was_team = request.sid == team_sid
        if was_team:
            team_sid = None
            awaiting_match_id = None
        if active_match and request.sid in (active_match.owner, active_match.team):
            finish(active_match, "disconnected")
        elif was_team:
            lobby()


if __name__ == "__main__":
    socketio.run(app, host=os.getenv("HOST", "127.0.0.1"),
                 port=int(os.getenv("PORT", 5000)), allow_unsafe_werkzeug=True)
