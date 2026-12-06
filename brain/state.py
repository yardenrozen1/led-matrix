"""Everything the brain's threads share: settings, the song playing, the manual mode, the last frame."""
import copy
import threading
from pathlib import Path

import beat
import settings


class State:
    """Fields are replaced whole (never edited in place), so readers can take a value without the lock."""

    def __init__(self, path=settings.PATH):
        self.path = path
        self.lock = threading.Lock()
        self.settings = settings.load(path)
        self.playing = None      # {"song": fetch_song dict, "zero": time.time() at second 0 of the song}
        self.manual = None       # mode id chosen on the site, None = automatic
        self.revision = 0        # goes up with every saved change: a save based on an older one is refused
        self.interrupting = False  # a song is showing over the manual mode right now
        self.manual_song = None  # song_key of what played when manual was picked: that song does not interrupt it
        self.last_frame = None   # the last picture sent to the board
        self.mode_id = None
        self.board_ok = False
        self.weather = None
        self.stocks = {}
        self.music = beat.CALM     # what the microphone hears now (beat.Music), for the party effects

    def update_settings(self, new):
        """Validates and saves; returns Hebrew errors (empty = done)."""
        new = copy.deepcopy(new)
        errors = settings.validate(new)
        if errors:
            return errors
        with self.lock:
            if not Path(self.path).exists():  # first change: write the current settings so it gets an undo copy
                settings.save(self.settings, self.path)
            settings.save(new, self.path)
            self.settings = new
            self.revision += 1
            if self.manual is not None and self.manual not in {m["id"] for m in new["modes"]}:
                self.manual, self.interrupting = None, False  # the picked mode was deleted: back to automatic
        return []


def self_check():
    import copy
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "settings.json"
        state = State(path)
        bad = copy.deepcopy(state.settings)
        bad["modes"][0]["widgets"][0]["w"] = 999
        assert state.update_settings(bad) and state.settings["modes"][0]["widgets"][0]["w"] == 128
        assert not path.exists()  # nothing saved
        assert state.update_settings(state.settings) == [] and path.with_name("settings.prev.json").exists()  # first save leaves an undo copy
        good = copy.deepcopy(state.settings)
        good["city"]["name"] = "חיפה"
        assert state.update_settings(good) == [] and state.settings["city"]["name"] == "חיפה"
        assert settings.load(path)["city"]["name"] == "חיפה"
        good["city"]["name"] = "אילת"  # the caller's dict changing later does not leak in
        assert state.settings["city"]["name"] == "חיפה"
