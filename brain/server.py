"""The site's server: serves brain/web/ and a small JSON API over the shared State.

Anyone on the home network can view; when a PIN is set on the site (Setup > Advanced), every change needs it
in the X-Pin header. Forgot it? Delete "pin_hash" from brain/settings.json and restart the brain.
"""
import json
import urllib.parse
import io
import socket
import time
from datetime import datetime
from pathlib import Path

import segno
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from PIL import Image

import modes
import now_playing
import pin
import recognize
import sources
import renderer
import settings
from widgets import Context

WEB = Path(__file__).parent / "web"
PORT = 8080


def lan_ip():
    """This computer's address on the home network (no packet is sent; connect only picks the route)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def png(picture, scale):
    out = io.BytesIO()
    now_playing.led_preview(picture, max(1, min(scale, 8))).save(out, "PNG")
    return Response(out.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


PIN_TRIES = 5   # wrong PINs in a row before a phone must wait
PIN_LOCK = 30   # seconds it waits

def make_app(state, board=None):
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=WEB, check_dir=False), name="static")

    def address():
        return f"http://{lan_ip()}:{PORT}"

    wrong = {}  # client address -> (wrong PINs in a row, locked until)

    @app.middleware("http")
    async def require_pin(request: Request, call_next):
        """With a PIN set, changes (PUT/POST) need it; looking (GET) never does, so the board view keeps working.
        After PIN_TRIES wrong PINs a phone waits PIN_LOCK seconds, so the 10,000 four-digit PINs cannot be tried quickly."""
        stored = state.settings.get("pin_hash")
        if stored and request.method in ("PUT", "POST", "DELETE") and request.url.path.startswith("/api/"):
            who = request.client.host if request.client else ""
            count, until = wrong.get(who, (0, 0.0))
            if time.monotonic() < until:
                return JSONResponse({"detail": {"errors": [{"code": "pin_locked", "seconds": int(until - time.monotonic()) + 1}]}}, status_code=429)
            given = request.headers.get("x-pin")
            if not given:
                return JSONResponse({"detail": {"errors": [{"code": "pin_required"}]}}, status_code=401)
            if not await run_in_threadpool(pin.check_pin, given, stored):  # the slow hash runs off the event loop
                count += 1
                wrong[who] = (0, time.monotonic() + PIN_LOCK) if count >= PIN_TRIES else (count, 0.0)
                return JSONResponse({"detail": {"errors": [{"code": "bad_pin"}]}}, status_code=401)
            wrong.pop(who, None)
        return await call_next(request)

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/api/settings")
    def get_settings():
        visible = {k: v for k, v in state.settings.items() if k != "pin_hash"}  # the hash never leaves the brain
        return {**visible, "revision": state.revision}

    def tell_board():
        """Sends the panels and city to the board: "ok", the board's reason, or "skipped" without a board."""
        if board is None:
            return "skipped"
        s = state.settings
        return board.configure(s["panels"], s["city"]["lat"], s["city"]["lon"], s["timezone"]["posix"])

    @app.put("/api/settings")
    def put_settings(new: dict = Body(...)):
        revision = new.pop("revision", None)
        new["pin_hash"] = state.settings.get("pin_hash")  # the PIN changes only through /api/pin
        if revision is not None and revision != state.revision:  # based on settings another phone has changed since
            raise HTTPException(409, {"errors": [{"code": "stale"}]})
        city_before = (state.settings["city"], state.settings["timezone"])
        errors = state.update_settings(new)
        if errors:
            raise HTTPException(400, {"errors": errors})
        if (state.settings["city"], state.settings["timezone"]) != city_before:
            tell_board()
        return {"ok": True, "revision": state.revision}

    @app.post("/api/manual")
    def manual(body: dict = Body(...)):
        mode = body.get("mode")
        if mode is not None and mode not in {m["id"] for m in state.settings["modes"]}:
            raise HTTPException(400, {"errors": [{"code": "no_such_mode"}]})
        state.manual, state.manual_song = mode, modes.song_key(state.playing)
        state.interrupting = False  # a fresh pick: an earlier song's interruption does not carry over
        return {"ok": True}

    @app.get("/api/status")
    def status():
        playing = state.playing
        song = playing and playing["song"]
        song = {"title": song["title"], "artist": song["artist"], "has_cover": song.get("cover") is not None} if song else None
        return {"mode": state.mode_id, "manual": state.manual, "auto": state.manual is None,
                "interrupting": state.interrupting, "song": song, "board": state.board_ok,
                "address": address(), "lan_ip": lan_ip(), "pin": bool(state.settings.get("pin_hash")),
                "audd_key": recognize.audd_key() is not None}

    @app.post("/api/pin")
    def set_pin(body: dict = Body(...)):
        """{"pin": "1234"} sets or changes it (the current one goes in X-Pin), {"pin": null} removes it."""
        new_pin = body.get("pin")
        if new_pin is not None and not pin.valid_pin(new_pin):
            raise HTTPException(400, {"errors": [{"code": "bad_pin_format"}]})
        errors = state.update_settings({**state.settings, "pin_hash": pin.hash_pin(new_pin) if new_pin else None})
        if errors:
            raise HTTPException(400, {"errors": errors})
        return {"ok": True, "revision": state.revision}

    @app.get("/api/geocode")
    def geocode(q: str = ""):
        """Cities matching a name, from Open-Meteo's free geocoding (no key): [{name, region, country, lat, lon}]."""
        if not q.strip():
            raise HTTPException(400, {"errors": [{"code": "missing_query"}]})
        query = urllib.parse.urlencode({"name": q.strip()[:100], "count": 5, "format": "json"})
        try:
            found = json.loads(sources.fetch_text(f"https://geocoding-api.open-meteo.com/v1/search?{query}")).get("results") or []
            return [{"name": r["name"], "region": r.get("admin1", ""), "country": r.get("country", ""),
                     "lat": float(r["latitude"]), "lon": float(r["longitude"])} for r in found]
        except Exception:  # no answer, or an answer in an unexpected shape
            raise HTTPException(502, {"errors": [{"code": "geocode_failed"}]})

    @app.get("/api/cover.png")
    def cover(size: int = 96):
        playing = state.playing
        picture = playing and playing["song"].get("cover")
        if picture is None:
            raise HTTPException(404, {"errors": [{"code": "no_cover"}]})
        side = max(16, min(size, 512))
        out = io.BytesIO()
        picture.resize((side, side), Image.NEAREST).save(out, "PNG")  # keeps the 32-pixel look of the board
        return Response(out.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/preview.png")
    def preview(scale: int = 4):
        picture = state.last_frame or Image.new("RGB", settings.board_size(state.settings))
        return png(picture, scale)

    @app.get("/api/sample.png")
    def sample(mode: str, scale: int = 4):
        found = next((m for m in state.settings["modes"] if m["id"] == mode), None)
        if found is None:
            raise HTTPException(404, {"errors": [{"code": "no_such_mode"}]})
        ctx = Context(now=datetime.now(), song=None, song_seconds=0.0, weather=state.weather, stocks=state.stocks, sample=True)
        return png(renderer.render_frame(state.settings, found, ctx), scale)

    @app.post("/api/panels")
    def panels(new: dict = Body(...)):
        try:
            scaled = settings.scale(state.settings, {k: int(new[k]) for k in ("panel_w", "panel_h", "cols", "rows")})
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            raise HTTPException(400, {"errors": [{"code": "missing_panels"}]})
        before = state.settings
        undo_copy = Path(state.path).with_name("settings.prev.json")
        undo_before = undo_copy.read_bytes() if undo_copy.exists() else None
        errors = state.update_settings(scaled)
        if errors:
            raise HTTPException(400, {"errors": errors})
        answer = tell_board()
        if answer not in ("ok", "skipped", "board not found", "no reply"):  # the board refused: keep the old setup
            state.update_settings(before)
            if undo_before is not None:  # "undo" keeps meaning what it meant before the refused try
                undo_copy.write_bytes(undo_before)
            raise HTTPException(400, {"errors": [{"code": "board_refused", "reason": answer}]})
        return {"ok": True, "board": answer}

    @app.post("/api/undo")
    def undo():
        previous = Path(state.path).with_name("settings.prev.json")
        if not previous.exists():
            raise HTTPException(404, {"errors": [{"code": "nothing_to_undo"}]})
        restored = settings.load(previous)
        restored["pin_hash"] = state.settings.get("pin_hash")  # undo is for panels and layouts, never the PIN
        errors = state.update_settings(restored)
        if errors:
            raise HTTPException(400, {"errors": errors})
        return {"ok": True, "board": tell_board()}

    @app.get("/api/qr.svg")
    def qr():
        out = io.BytesIO()
        segno.make(address()).save(out, kind="svg", scale=6, border=2)
        return Response(out.getvalue(), media_type="image/svg+xml")

    return app


def self_check():
    import tempfile
    from pathlib import Path

    from fastapi.testclient import TestClient

    from state import State

    with tempfile.TemporaryDirectory() as folder:
        c = TestClient(make_app(State(Path(folder) / "settings.json")))
        assert c.get("/api/settings").json()["panels"]["cols"] == 2
        bad = c.get("/api/settings").json()
        bad["modes"][0]["widgets"][0]["w"] = 999
        assert c.put("/api/settings", json=bad).status_code == 400
        assert c.post("/api/panels", json={"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 2}).status_code == 200
        assert c.get("/api/settings").json()["panels"]["rows"] == 2
        assert c.post("/api/undo").status_code == 200 and c.get("/api/settings").json()["panels"]["rows"] == 1
        assert c.get("/api/sample.png?mode=music").headers["content-type"] == "image/png"
        assert c.get("/api/preview.png").headers["content-type"] == "image/png"  # before the first frame too
        assert c.post("/api/manual", json={"mode": "music"}).status_code == 200
        assert c.get("/api/status").json()["manual"] == "music"
        assert c.post("/api/manual", json={"mode": "no-such-mode"}).json()["detail"]["errors"][0]["code"] == "no_such_mode"
        assert c.post("/api/manual", json={"mode": None}).status_code == 200
        st = c.get("/api/status").json()
        assert st["song"] is None and st["auto"] is True and st["interrupting"] is False and st["lan_ip"]
        assert c.get("/api/cover.png").status_code == 404
        assert c.post("/api/panels", json={}).json()["detail"]["errors"][0]["code"] == "missing_panels"
        assert c.post("/api/manual", json={"mode": None}).status_code == 200
        assert c.get("/api/qr.svg").headers["content-type"].startswith("image/svg")
        assert c.post("/api/panels", json={"panel_w": 63, "panel_h": 32, "cols": 2, "rows": 1}).status_code == 400

    class RefusingBoard:  # a board that says the panels do not fit
        def configure(self, panels, lat, lon, tz=""):
            return "not enough memory"

    with tempfile.TemporaryDirectory() as folder:
        st = State(Path(folder) / "settings.json")
        c = TestClient(make_app(st, RefusingBoard()))
        st.update_settings(st.settings)  # creates the undo copy
        undo_before = (Path(folder) / "settings.prev.json").read_bytes()
        r = c.post("/api/panels", json={"panel_w": 128, "panel_h": 128, "cols": 4, "rows": 4})
        assert r.status_code == 400 and r.json()["detail"]["errors"][0] == {"code": "board_refused", "reason": "not enough memory"}
        st.playing = {"song": {"artist": "A", "title": "T", "cover": Image.new("RGB", (32, 32), (200, 0, 0))}, "zero": 0}
        assert c.get("/api/status").json()["song"] == {"title": "T", "artist": "A", "has_cover": True}
        assert c.get("/api/cover.png?size=96").headers["content-type"] == "image/png"
        assert st.settings["panels"]["cols"] == 2 and st.settings["panels"]["panel_w"] == 64  # nothing changed
        assert (Path(folder) / "settings.prev.json").read_bytes() == undo_before  # undo still means the same thing
    with tempfile.TemporaryDirectory() as folder:
        c = TestClient(make_app(State(Path(folder) / "settings.json")))
        assert c.post("/api/undo").json()["detail"]["errors"][0]["code"] == "nothing_to_undo"
        # a second phone holding old settings must not overwrite newer ones
        s = c.get("/api/settings").json()
        rev = s["revision"]
        fresh = c.put("/api/settings", json=s).json()
        assert fresh["ok"] and fresh["revision"] == rev + 1
        r = c.put("/api/settings", json=s)  # still carries the old revision
        assert r.status_code == 409 and r.json()["detail"]["errors"][0]["code"] == "stale"
        # deleting the mode that is picked by hand goes back to automatic
        s = c.get("/api/settings").json()
        s["modes"].append({"id": "x", "name": "X", "kind": "extra", "brightness": 60, "music_interrupts": True, "widgets": []})
        assert c.put("/api/settings", json=s).status_code == 200
        assert c.post("/api/manual", json={"mode": "x"}).status_code == 200
        s = c.get("/api/settings").json()
        s["modes"] = [m for m in s["modes"] if m["id"] != "x"]
        assert c.put("/api/settings", json=s).status_code == 200
        assert c.get("/api/status").json()["manual"] is None
    # optional PIN: GET always works; changes need X-Pin once a PIN is set
    with tempfile.TemporaryDirectory() as folder:
        st = State(Path(folder) / "settings.json")
        c = TestClient(make_app(st))
        assert c.post("/api/pin", json={"pin": "12a"}).json()["detail"]["errors"][0]["code"] == "bad_pin_format"
        assert c.put("/api/settings", json=c.get("/api/settings").json()).status_code == 200  # a saved file without a PIN
        assert c.post("/api/pin", json={"pin": "2468"}).status_code == 200
        # undo goes back to that file, but keeps the PIN
        assert c.post("/api/undo", headers={"X-Pin": "2468"}).status_code == 200
        assert c.get("/api/status").json()["pin"] is True
        assert c.get("/api/status").json()["pin"] is True and c.get("/api/settings").status_code == 200
        status = c.get("/api/status").json()
        assert isinstance(status["audd_key"], bool)
        import recognize
        key = recognize.audd_key()
        assert not key or key not in c.get("/api/status").text + c.get("/api/settings").text  # the key never leaves the brain
        s = c.get("/api/settings").json()
        assert c.put("/api/settings", json=s).json()["detail"]["errors"][0]["code"] == "pin_required"
        assert c.put("/api/settings", json=s, headers={"X-Pin": "1111"}).json()["detail"]["errors"][0]["code"] == "bad_pin"
        assert c.put("/api/settings", json=s, headers={"X-Pin": "2468"}).status_code == 200
        assert "pin_hash" not in c.get("/api/settings").json() or c.get("/api/settings").json()["pin_hash"] is None
        assert c.post("/api/pin", json={"pin": None}, headers={"X-Pin": "2468"}).status_code == 200
        assert c.get("/api/status").json()["pin"] is False
        # too many wrong PINs: that phone waits, even with the right one
        assert c.post("/api/pin", json={"pin": "1357"}).status_code == 200
        for _ in range(PIN_TRIES):
            assert c.post("/api/manual", json={"mode": None}, headers={"X-Pin": "0000"}).status_code == 401
        locked = c.post("/api/manual", json={"mode": None}, headers={"X-Pin": "1357"})
        assert locked.status_code == 429 and locked.json()["detail"]["errors"][0]["code"] == "pin_locked"
    # city search, with the outside service stubbed
    import sources
    real = sources.fetch_text
    try:
        sources.fetch_text = lambda url: '{"results":[{"name":"London","country":"United Kingdom","latitude":51.5085,"longitude":-0.1257}]}'
        with tempfile.TemporaryDirectory() as folder:
            c = TestClient(make_app(State(Path(folder) / "settings.json")))
            assert c.get("/api/geocode?q=London").json() == [{"name": "London", "region": "", "country": "United Kingdom", "lat": 51.5085, "lon": -0.1257}]
            assert c.get("/api/geocode?q=").json()["detail"]["errors"][0]["code"] == "missing_query"
            def fail(url):
                raise OSError("offline")
            sources.fetch_text = fail
            assert c.get("/api/geocode?q=London").status_code == 502
    finally:
        sources.fetch_text = real
