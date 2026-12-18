"""QuizRush - TCP game server. All messages are newline-delimited JSON."""
import argparse
import itertools
import json
import socket
import threading

from questions import QUESTIONS

HOST, PORT = "0.0.0.0", 5055
MAX_PLAYERS, MIN_PLAYERS = 4, 2
CORRECT_POINTS, WRONG_POINTS = 100, -50

game_lock = threading.RLock()       # protects `players` and `game` (re-entrant: helpers call helpers)
players = {}                        # player_id -> connection dict (joined players only)
game = {}
player_ids = itertools.count(1)


def reset_game():
    game.update(phase="lobby", current=0, owner=None, attempted=set(),
                reveal=None, winners=[], message="Waiting for players...")


reset_game()


# ---------------------------------------------------------------- sending
def send_message(conn, message):
    """Send one JSON message (ending in \\n) to one client."""
    data = (json.dumps(message) + "\n").encode("utf-8")
    try:
        with conn["send_lock"]:             # two threads must not interleave bytes on one socket
            conn["socket"].sendall(data)
    except OSError:
        pass                                # the client's own thread will notice and clean up


def host_id():
    """The player on the server laptop is the host. If nobody plays on the server laptop,
    the earliest connected player hosts instead, so the game is never stuck."""
    if not players:
        return None
    local = [pid for pid, p in players.items() if p.get("local")]
    return min(local or players)


def is_local(client):
    """True when the client runs on the same computer as the server."""
    try:
        mine, theirs = client.getsockname()[0], client.getpeername()[0]
    except OSError:
        return False
    return theirs.startswith("127.") or theirs == mine


def get_game_state():
    """Everything a client needs to draw the screen. Never includes the correct answer
    while a question is open."""
    seats = [None] * MAX_PLAYERS
    for p in players.values():
        seats[p["seat"]] = {"id": p["id"], "name": p["name"], "score": p["score"],
                            "attempted": p["id"] in game["attempted"]}
    state = {"type": "STATE", "phase": game["phase"], "seats": seats, "host": host_id(),
             "owner": game["owner"], "message": game["message"],
             "number": game["current"] + 1,
             "total": len(QUESTIONS), "question": None, "reveal": game["reveal"],
             "winners": game["winners"]}
    if game["phase"] in ("question", "round_over"):
        q = QUESTIONS[game["current"]]
        state["question"] = {"text": q["question"], "options": q["options"]}
    return state


def broadcast_state():
    with game_lock:
        state = get_game_state()
        targets = list(players.values())
    for conn in targets:
        send_message(conn, state)


# ---------------------------------------------------------------- game logic
def add_player(conn, message):
    """Register a player. Returns False (after telling the client why) if they cannot join."""
    name = str(message.get("name", "")).strip()[:12] if message.get("type") == "JOIN" else ""
    with game_lock:
        reason = None
        if not name:
            reason = "Enter a name to join."
        elif game["phase"] != "lobby":
            reason = "A game is already in progress."
        elif len(players) >= MAX_PLAYERS:
            reason = f"Server full ({MAX_PLAYERS} players max)."
        elif any(p["name"].lower() == name.lower() for p in players.values()):
            reason = "That name is already taken."
        if reason:
            send_message(conn, {"type": "ERROR", "message": reason, "fatal": True})
            return False
        seat = min(set(range(MAX_PLAYERS)) - {p["seat"] for p in players.values()})
        conn.update(id=next(player_ids), name=name, seat=seat, score=0)
        players[conn["id"]] = conn
        send_message(conn, {"type": "WELCOME", "id": conn["id"], "seat": seat})
        game["message"] = f"{name} joined ({len(players)}/{MAX_PLAYERS} players)."
        broadcast_state()
    return True


def start_game(conn):
    with game_lock:
        if conn["id"] != host_id():
            return send_message(conn, {"type": "ERROR", "message": "Only the host can start."})
        if game["phase"] != "lobby":
            return send_message(conn, {"type": "ERROR", "message": "The game already started."})
        if len(players) < MIN_PLAYERS:
            return send_message(conn, {"type": "ERROR",
                                       "message": f"Need at least {MIN_PLAYERS} players."})
        game["current"] = 0
        begin_question()


def begin_question():
    with game_lock:
        game.update(phase="question", owner=None, attempted=set(), reveal=None,
                    message=f"Question {game['current'] + 1}: BUZZ IN!")
        broadcast_state()


def handle_buzzer(conn):
    """First request processed under the lock wins; everyone else is rejected."""
    with game_lock:
        if game["phase"] != "question":
            error = "No question is active."
        elif conn["id"] in game["attempted"]:
            error = "You already attempted this question."
        elif game["owner"] is not None:
            error = "Buzzer is locked."
        else:
            game["owner"] = conn["id"]
            game["message"] = f"{conn['name']} buzzed in! Choose an answer."
            return broadcast_state()
        send_message(conn, {"type": "ERROR", "message": error})


def check_answer(conn, choice):
    with game_lock:
        q = QUESTIONS[game["current"]]
        if game["phase"] != "question" or game["owner"] != conn["id"]:
            return send_message(conn, {"type": "ERROR", "message": "You do not hold the buzzer."})
        if choice not in q["options"]:
            return send_message(conn, {"type": "ERROR", "message": "Invalid option."})
        game["attempted"].add(conn["id"])
        game["owner"] = None
        if choice == q["answer"]:
            conn["score"] += CORRECT_POINTS
            end_round(f"{conn['name']} is correct! +{CORRECT_POINTS}")
        else:
            conn["score"] += WRONG_POINTS
            if all_attempted():
                end_round(f"{conn['name']} was wrong ({WRONG_POINTS}). Nobody got it.")
            else:
                game["message"] = f"{conn['name']} was wrong ({WRONG_POINTS}). Buzzers open!"
                broadcast_state()


def all_attempted():
    return all(pid in game["attempted"] for pid in players)


def end_round(text):
    with game_lock:
        game.update(phase="round_over", owner=None, message=text,
                    reveal=QUESTIONS[game["current"]]["answer"])
        broadcast_state()


def next_question(conn):
    with game_lock:
        if conn["id"] != host_id():
            return send_message(conn, {"type": "ERROR", "message": "Only the host can continue."})
        if game["phase"] != "round_over":
            return send_message(conn, {"type": "ERROR", "message": "Finish the round first."})
        if game["current"] + 1 >= len(QUESTIONS):
            return finish_game()
        game["current"] += 1
        begin_question()


def finish_game():
    with game_lock:
        top = max(p["score"] for p in players.values())
        winners = [p for p in players.values() if p["score"] == top]
        names = ", ".join(p["name"] for p in winners)
        game.update(phase="finished", winners=[p["id"] for p in winners],
                    message=(f"WINNER: {names} with {top} points!" if len(winners) == 1
                             else f"TIE between {names} with {top} points!"))
        broadcast_state()


def restart_game(conn):
    with game_lock:
        if conn["id"] == host_id() and game["phase"] == "finished":
            for p in players.values():
                p["score"] = 0
            reset_game()
            game["message"] = "New game. Waiting for the host to start."
            broadcast_state()


def remove_player(conn):
    """Handle a disconnect without ever leaving the game stuck."""
    with game_lock:
        if conn.get("id") is None or players.pop(conn["id"], None) is None:
            return
        game["attempted"].discard(conn["id"])
        if not players:
            return reset_game()
        game["message"] = f"{conn['name']} disconnected."
        if game["owner"] == conn["id"]:
            game["owner"] = None
        if game["phase"] == "question" and all_attempted():
            return end_round(f"{conn['name']} left. Round over.")
        broadcast_state()


# ---------------------------------------------------------------- networking
def handle_message(conn, message):
    kind = message.get("type")
    if kind == "START":
        start_game(conn)
    elif kind == "BUZZ":
        handle_buzzer(conn)
    elif kind == "ANSWER":
        check_answer(conn, message.get("choice"))
    elif kind == "NEXT":
        next_question(conn)
    elif kind == "RESTART":
        restart_game(conn)


def handle_client(client, address):
    """One thread per client: read newline-delimited JSON until the client leaves."""
    conn = {"socket": client, "send_lock": threading.Lock(), "id": None, "local": is_local(client)}
    buffer = b""
    print(f"[SERVER] Connection from {address[0]}:{address[1]}")
    try:
        while True:
            data = client.recv(4096)
            if not data:
                break
            buffer += data
            while b"\n" in buffer:            # one recv() may hold half a message or several
                line, buffer = buffer.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    message = json.loads(line.decode("utf-8"))
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                if conn["id"] is None:
                    if not add_player(conn, message):
                        return                # rejected: close the connection
                else:
                    handle_message(conn, message)
    except OSError:
        pass
    finally:
        remove_player(conn)
        client.close()
        print(f"[SERVER] {address[0]}:{address[1]} disconnected")


def lan_addresses():
    """IPv4 addresses other laptops can use to reach this computer."""
    found = set()
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))        # no packet is sent; just picks the LAN interface
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    try:
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return sorted(ip for ip in found if not ip.startswith("127."))


def start_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)       # IPv4 + TCP -> make socket
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)     # allow quick restarts
    server.bind((HOST, PORT))                                        # reserve address + port -> binding
    server.listen(MAX_PLAYERS)                                       # ready for connections -> start listening
    print("--------------------------------")
    print(" QUIZRUSH SERVER")
    print("--------------------------------")
    print("Server running on port:", PORT)
    for ip in lan_addresses():
        print(f"Other laptops connect to:  {ip}")
    print("Waiting for players...")
    try:
        while True:
            client, address = server.accept()                        # new socket per client
            threading.Thread(target=handle_client, args=(client, address), daemon=True).start()
    except KeyboardInterrupt:
        print("\nServer shutting down.")
    finally:
        server.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QuizRush TCP server")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    PORT = args.port
    start_server()
