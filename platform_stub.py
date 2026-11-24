"""A local stand-in for the platform's side: it holds the approved sample page and takes the live link back.

Sample data. Nothing here talks to any real service. The stand-in records a live link once: the same link for the same
page again changes nothing. `breaks` makes one step fail once, so a failed event can be shown and resent.
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
RELEASE = HERE / "sample" / "release"


class Refused(RuntimeError):
    pass


class Platform:
    def __init__(self, store, release=RELEASE):
        self.store = pathlib.Path(store)          # where accepted links are kept (local only)
        self.release = pathlib.Path(release)
        self.break_file = self.store.parent / "platform-breaks.json"
        self.breaks = set(json.loads(self.break_file.read_text())) if self.break_file.exists() else set()
        self.link_calls = 0

    def set_break(self, step):
        """Make one step fail once, for every listener on this machine (kept in a local file until used)."""
        self.breaks.add(step)
        self.break_file.parent.mkdir(parents=True, exist_ok=True)
        self.break_file.write_text(json.dumps(sorted(self.breaks)))

    def _use_break(self, step):
        if self.break_file.exists():
            self.breaks |= set(json.loads(self.break_file.read_text()))
        if step not in self.breaks:
            return False
        self.breaks.discard(step)
        if self.break_file.exists():
            self.break_file.write_text(json.dumps(sorted(self.breaks)))
        return True

    def pull(self, fetch_path):
        if self._use_break("pull"):
            raise Refused("the platform stand-in refused the pull (set by --break pull)")
        page_id = fetch_path.rstrip("/").split("/")[-1]
        meta = json.loads((self.release / f"{page_id}.json").read_text())
        html = (self.release / meta["file"]).read_text()
        return meta, html

    def links(self):
        return json.loads(self.store.read_text()) if self.store.exists() else {}

    def accept_link(self, page_id, url):
        self.link_calls += 1
        if self._use_break("link"):
            raise Refused("the platform stand-in refused the live link (set by --break link)")
        links = self.links()
        if links.get(page_id) == url:
            return "unchanged"
        links[page_id] = url
        self.store.parent.mkdir(parents=True, exist_ok=True)
        self.store.write_text(json.dumps(links, indent=1))
        return "recorded"
