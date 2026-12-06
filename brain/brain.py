"""The brain: listens for songs, picks the active mode, draws it and sends it to the board 30 times a second.

Run:  .venv\\Scripts\\python brain.py [board name, default ledmatrix.local]
  Ctrl+C stops it; the board then shows its own clock after 5 seconds.
"""
import sys
import threading
import time
import traceback
from datetime import datetime

import uvicorn

import listen
import modes
import renderer
import server
import settings
import sources
from board import Board
from now_playing import FPS
from state import State
from widgets import Context

BRIGHTNESS_EVERY = 5  # seconds; brightness is re-sent because UDP packets can get lost


def refresh_sources(state, board):
    """Once a minute: weather for the city, prices for every stock widget (sources.py caches),
    and the panels + city to the board, so it matches the settings even after it restarted."""
    while True:
        try:  # this thread must never die: weather and prices would freeze for good
            s = state.settings
            answer = board.configure(s["panels"], s["city"]["lat"], s["city"]["lon"], s["timezone"]["posix"])
            if answer != "ok":
                print("board setup:", answer)
            state.weather = sources.weather(s["city"]["lat"], s["city"]["lon"]) if settings.has_city(s) else None
            symbols = {w["options"].get("symbol", "").upper() for m in s["modes"] for w in m["widgets"] if w["type"] == "stock"}
            state.stocks = {sym: quote for sym in symbols if sym and (quote := sources.stock(sym)) is not None}
        except Exception:
            traceback.print_exc()
        time.sleep(60)


def frame(state):
    """One picture for this moment, and the mode it belongs to."""
    playing, now = state.playing, datetime.now()
    mode = modes.active_mode(state.settings, now, modes.song_key(playing), state.manual, state.manual_song)
    ctx = Context(now=now, song=playing["song"] if playing else None,
                  song_seconds=time.time() - playing["zero"] if playing else 0.0,
                  weather=state.weather, stocks=state.stocks, music=state.music)
    return renderer.render_frame(state.settings, mode, ctx), mode


def run(state, board):
    count, began = 0, time.monotonic()
    last_mode, brightness_at = None, 0.0
    while True:
        try:
            picture, mode = frame(state)
            board.send_frame(picture)
            state.last_frame, state.mode_id = picture, mode["id"]
            interrupting = state.manual is not None and mode["kind"] == "music" and mode["id"] != state.manual
            if modes.next_manual(state.settings["after_music"], state.manual, state.interrupting,
                                 interrupting, modes.song_key(state.playing)) is None and state.manual is not None:
                state.manual = None
            state.interrupting = interrupting
            if mode["id"] != last_mode or time.monotonic() - brightness_at > BRIGHTNESS_EVERY:
                board.brightness(mode["brightness"])
                if mode["id"] != last_mode:
                    print(f"mode: {mode.get('name', mode['id'])}")
                last_mode, brightness_at = mode["id"], time.monotonic()
            if board.ok != state.board_ok:
                print("board found" if board.ok else f"board not found ({board.host}), retrying every 30 s")
                state.board_ok = board.ok
        except Exception:  # a broken widget must not stop the panels for good
            traceback.print_exc()
            time.sleep(1)
        count += 1
        time.sleep(max(began + count / FPS - time.monotonic(), 0))


def main(host="ledmatrix.local"):
    state, board = State(), Board(host)
    threading.Thread(target=listen.listen_forever, args=(state,), daemon=True).start()
    threading.Thread(target=refresh_sources, args=(state, board), daemon=True).start()
    site = uvicorn.Server(uvicorn.Config(server.make_app(state, board), host="0.0.0.0", port=server.PORT, log_level="warning"))
    threading.Thread(target=site.run, daemon=True).start()
    print(f"brain running; pictures go to {host}. Ctrl+C to stop")
    print(f"site: http://{server.lan_ip()}:{server.PORT}")
    run(state, board)


if __name__ == "__main__":
    main(*sys.argv[1:2])
