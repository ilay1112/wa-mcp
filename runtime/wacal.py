#!/usr/bin/env python3
"""wacal - helper CLI for the WA -> Google Calendar Claude skills.

Stdlib only. Installed to ~/.claude/wa-calendar/wacal.py by install.ps1.
Every command prints JSON on stdout so the skills can parse it.

Reads the bridge's SQLite stores read-only and talks to the local bridge REST
API (bearer token from <bridge_dir>/store/.bridge-token). It never sends
WhatsApp messages: no command here calls /api/send, /api/react or /api/typing.

Commands:
  status                        connection + config + state summary
  bridge-start | bridge-stop | bridge-restart
  connect [--timeout S]         start/restart bridge, write live QR (qr.png/qr.html) until paired
  config [--set k=v ...]        show / change settings
  find <query>                  resolve a name or phone to chats/contacts
  block <query> [--jid J]       add to block list (exit 2 + candidates if ambiguous)
  unblock <query>               remove from block list
  blocklist
  collect [--full] [--since-hours N]   build scan_input.json for the scan skill
  transcribe --chat J --id M    transcribe a voice note with local Whisper (optional)
  event-save --file F           upsert tracked calendar events (object or list)
  events [--all]                list tracked events (upcoming by default)
  pending-add --file F | pending-list | pending-remove --id ID [--id ID ...]
  scan-done                     commit last_scan = start time of the last collect
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")  # Hebrew/emoji safe on Windows consoles
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

def _default_home() -> Path:
    new = Path.home() / ".claude" / "wa-calendar"
    old = Path.home() / ".claude" / "whatsapp-calendar"  # name before the rename; install.ps1 migrates it
    return old if old.exists() and not new.exists() else new


HOME = Path(os.environ.get("WACAL_HOME") or _default_home())
CONFIG_PATH = HOME / "config.json"
STATE_PATH = HOME / "state.json"
SCAN_INPUT = HOME / "scan_input.json"
BRIDGE_LOG = HOME / "bridge.log"
QR_PNG = HOME / "qr.png"
QR_HTML = HOME / "qr.html"
# Current binary name first; the old name keeps installs built before the rename working.
BRIDGE_EXES = ("wa-bridge.exe", "whatsapp-bridge.exe") if os.name == "nt" else ("wa-bridge", "whatsapp-bridge")
STARTUP_LNK_NAMES = ("WA Bridge.lnk", "WhatsApp Bridge.lnk")


def bridge_exe(cfg) -> Path:
    d = bridge_dir(cfg)
    for name in BRIDGE_EXES:
        if (d / name).exists():
            return d / name
    return d / BRIDGE_EXES[0]

DEFAULT_CONFIG = {
    "bridge_dir": "",
    "bridge_port": 8080,
    "lookback_days": 7,
    "max_group_size": 50,
    "scan_interval_minutes": 180,
    "default_country_code": "972",
    "permission_mode": "auto-create",  # auto | ask | auto-create
    "calendar_id": "primary",
    "default_duration_minutes": 60,
    "context_messages": 15,
    "max_new_messages_per_chat": 150,
    "include_my_messages": True,
    "transcribe_audio": False,
    "whisper_model": "small",
    "scheduled_task_id": None,
    "setup_complete": False,
    "blocked": [],
}
PERMISSION_MODES = ("auto", "ask", "auto-create")
SKIP_JID_SUFFIXES = ("@broadcast", "@newsletter")
OVERLAP = timedelta(minutes=30)


# ---------------------------------------------------------------- utilities
def out(obj, code: int = 0):
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    sys.exit(code)


def now_local() -> datetime:
    return datetime.now().astimezone()


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        out({"ok": False, "error": f"{path} is not valid JSON: {e}"}, 1)


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(load_json(CONFIG_PATH, {}))
    return cfg


def load_state() -> dict:
    st = load_json(STATE_PATH, {})
    st.setdefault("last_scan", None)
    st.setdefault("pending_scan_started", None)
    st.setdefault("events", {})
    st.setdefault("pending", [])
    st.setdefault("group_sizes", {})
    st.setdefault("transcripts", {})
    return st


def parse_ts(s) -> datetime | None:
    if not s:
        return None
    if isinstance(s, datetime):
        dt = s
    else:
        try:
            dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def bridge_dir(cfg) -> Path:
    d = cfg.get("bridge_dir")
    if not d:
        out({"ok": False, "error": "bridge_dir not set in config - run install.ps1 first"}, 1)
    return Path(d)


def store_dir(cfg) -> Path:
    return bridge_dir(cfg) / "store"


def db_connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        out({"ok": False, "error": f"database not found: {path} (has the bridge ever been paired?)"}, 1)
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def token(cfg) -> str | None:
    env = os.environ.get("WHATSAPP_BRIDGE_TOKEN")
    if env:
        return env.strip()
    p = store_dir(cfg) / ".bridge-token"
    try:
        return p.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None


def api(cfg, path: str, method="GET", body=None, timeout=10, raw=False):
    """Call the bridge. Returns (status_code, parsed_json_or_bytes) or (None, error)."""
    url = f"http://127.0.0.1:{cfg['bridge_port']}/api{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    tok = token(cfg)
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read()
            return r.status, payload if raw else _maybe_json(payload)
    except urllib.error.HTTPError as e:
        return e.code, _maybe_json(e.read())
    except Exception as e:  # connection refused, timeout ...
        return None, str(e)


def _maybe_json(b: bytes):
    try:
        return json.loads(b.decode("utf-8"))
    except Exception:
        return b.decode("utf-8", "replace")[:500]


# ---------------------------------------------------------------- bridge process
def bridge_pids() -> list[int]:
    if os.name == "nt":
        pids = []
        for name in BRIDGE_EXES:
            try:
                r = subprocess.run(
                    ["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                    capture_output=True, text=True, timeout=15,
                )
            except Exception:
                continue
            for line in r.stdout.splitlines():
                parts = [p.strip('"') for p in line.split('","')]
                if len(parts) > 1 and parts[0].lower() == name.lower():
                    try:
                        pids.append(int(parts[1]))
                    except ValueError:
                        pass
        return pids
    pids = []
    for name in BRIDGE_EXES:
        r = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True)
        pids += [int(x) for x in r.stdout.split()]
    return pids


def bridge_start(cfg, wait=20) -> dict:
    if bridge_pids():
        return {"started": False, "already_running": True}
    exe = bridge_exe(cfg)
    if not exe.exists():
        out({"ok": False, "error": f"bridge binary missing: {exe}. Run install.ps1 to build it."}, 1)
    HOME.mkdir(parents=True, exist_ok=True)
    log = open(BRIDGE_LOG, "ab")
    env = dict(os.environ, WHATSAPP_BRIDGE_PORT=str(cfg["bridge_port"]), WEBHOOK_URL="")
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000 | 0x00000008 | 0x00000200  # NO_WINDOW|DETACHED|NEW_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen([str(exe)], cwd=str(bridge_dir(cfg)), stdout=log, stderr=subprocess.STDOUT,
                     stdin=subprocess.DEVNULL, env=env, **kwargs)
    deadline = time.time() + wait
    while time.time() < deadline:
        code, _ = api(cfg, "/pairing/status", timeout=2)
        if code == 200:
            return {"started": True}
        time.sleep(1)
    return {"started": True, "warning": f"bridge did not answer within {wait}s - see {BRIDGE_LOG}"}


def bridge_stop() -> dict:
    pids = bridge_pids()
    for pid in pids:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        else:
            subprocess.run(["kill", str(pid)])
    if pids:
        time.sleep(2)
    return {"stopped": pids}


def connection_info(cfg) -> dict:
    info = {"bridge_running": bool(bridge_pids()), "api_reachable": False,
            "connected": False, "pairing_phase": None}
    code, body = api(cfg, "/pairing/status", timeout=4)
    if code == 200 and isinstance(body, dict):
        info["api_reachable"] = True
        info["pairing_phase"] = body.get("status")
        if body.get("message"):
            info["pairing_message"] = body["message"]
    elif code == 401:
        info["api_reachable"] = True
        info["error"] = "bridge rejected the token (401) - token file mismatch"
    code, body = api(cfg, "/health", timeout=4)
    if code in (200, 503) and isinstance(body, dict):
        info["api_reachable"] = True
        # /api/health's "connected" is the websocket state, which is also true while a QR is
        # waiting to be scanned. Only count it as linked when pairing reports connected too.
        socket_up = bool(body.get("connected"))
        phase = info["pairing_phase"]
        info["connected"] = socket_up and (phase is None or phase == "connected")
    return info


# ---------------------------------------------------------------- contacts / names
class Directory:
    def __init__(self, cfg):
        self.cfg = cfg
        self.mdb = db_connect(store_dir(cfg) / "messages.db")
        wpath = store_dir(cfg) / "whatsapp.db"
        self.wdb = db_connect(wpath) if wpath.exists() else None
        self._names: dict[str, str | None] = {}
        self.lid2pn: dict[str, str] = {}
        self.pn2lid: dict[str, str] = {}
        if self.wdb:
            try:
                for r in self.wdb.execute("SELECT lid, pn FROM whatsmeow_lid_map"):
                    self.lid2pn[r["lid"]] = r["pn"]
                    self.pn2lid[r["pn"]] = r["lid"]
            except sqlite3.Error:
                pass

    @staticmethod
    def bare(jid: str) -> str:
        return (jid or "").split("@")[0].split(":")[0]

    def phone_of(self, jid_or_bare: str) -> str | None:
        b = self.bare(jid_or_bare)
        if "@lid" in (jid_or_bare or "") or b in self.lid2pn:
            return self.lid2pn.get(b)
        return b if b.isdigit() else None

    def contact_name(self, phone: str | None) -> str | None:
        if not phone:
            return None
        if phone in self._names:
            return self._names[phone]
        name = None
        if self.wdb:
            try:
                r = self.wdb.execute(
                    "SELECT full_name, first_name, push_name, business_name FROM whatsmeow_contacts "
                    "WHERE their_jid = ? LIMIT 1", (f"{phone}@s.whatsapp.net",)).fetchone()
                if r:
                    name = r["full_name"] or r["first_name"] or r["push_name"] or r["business_name"]
            except sqlite3.Error:
                pass
        if not name:
            r = self.mdb.execute("SELECT name FROM chats WHERE jid = ?", (f"{phone}@s.whatsapp.net",)).fetchone()
            if r and r["name"] and r["name"] != phone:
                name = r["name"]
        self._names[phone] = name
        return name

    def person(self, sender: str) -> dict:
        phone = self.phone_of(sender)
        return {"name": self.contact_name(phone), "phone": f"+{phone}" if phone else None}

    def all_forms(self, jid: str) -> set[str]:
        """jid plus its phone/lid counterpart, so blocks match both identity forms."""
        forms = {jid}
        b = self.bare(jid)
        if jid.endswith("@s.whatsapp.net") and b in self.pn2lid:
            forms.add(f"{self.pn2lid[b]}@lid")
        if jid.endswith("@lid") and b in self.lid2pn:
            forms.add(f"{self.lid2pn[b]}@s.whatsapp.net")
        return forms


def normalize_phone(q: str, cc: str) -> str | None:
    s = re.sub(r"[\s\-().]", "", q)
    if s.startswith("+"):
        s = s[1:]
    elif s.startswith("00"):
        s = s[2:]
    elif s.startswith("0") and cc:
        s = cc + s[1:]
    return s if s.isdigit() and len(s) >= 7 else None


def find_candidates(d: Directory, query: str) -> list[dict]:
    cfg = d.cfg
    q = query.strip()
    if not q:
        return []
    found: dict[str, dict] = {}
    phone = normalize_phone(q, cfg.get("default_country_code", ""))
    if phone:
        jid = f"{phone}@s.whatsapp.net"
        found[jid] = {"jid": jid, "type": "contact", "phone": f"+{phone}",
                      "name": d.contact_name(phone)}
        return list(found.values())
    like = f"%{q}%"
    for r in d.mdb.execute("SELECT jid, name FROM chats WHERE name LIKE ? COLLATE NOCASE LIMIT 25", (like,)):
        jid = r["jid"]
        if jid.endswith(SKIP_JID_SUFFIXES):
            continue
        is_group = jid.endswith("@g.us")
        ph = None if is_group else d.phone_of(jid)
        found[jid] = {"jid": jid, "type": "group" if is_group else "contact", "name": r["name"],
                      "phone": f"+{ph}" if ph else None}
    if d.wdb:
        try:
            rows = d.wdb.execute(
                "SELECT DISTINCT their_jid, full_name, first_name, push_name FROM whatsmeow_contacts "
                "WHERE full_name LIKE ? COLLATE NOCASE OR first_name LIKE ? COLLATE NOCASE "
                "OR push_name LIKE ? COLLATE NOCASE LIMIT 25", (like, like, like))
            for r in rows:
                jid = r["their_jid"]
                if jid.endswith("@lid"):
                    pn = d.lid2pn.get(d.bare(jid))
                    if not pn:
                        continue
                    jid = f"{pn}@s.whatsapp.net"
                if jid in found:
                    continue
                ph = d.bare(jid)
                found[jid] = {"jid": jid, "type": "contact", "phone": f"+{ph}",
                              "name": r["full_name"] or r["first_name"] or r["push_name"]}
        except sqlite3.Error:
            pass
    return list(found.values())


# ---------------------------------------------------------------- group sizes
def group_size(cfg, st, d: "Directory", jid: str) -> tuple[int | None, str]:
    """(count, source). source: bridge | cache | db_lower_bound | unknown."""
    cache = st["group_sizes"].get(jid)
    if cache and time.time() - cache.get("ts", 0) < 3 * 86400 and cache.get("count"):
        return cache["count"], "cache"
    code, body = api(cfg, f"/group/participant-count?jid={urllib.parse.quote(jid)}", timeout=15)
    if code == 200 and isinstance(body, dict) and body.get("count"):
        st["group_sizes"][jid] = {"count": body["count"], "ts": time.time()}
        return body["count"], "bridge"
    if cache and cache.get("count"):
        return cache["count"], "cache"
    # Bridge unavailable: distinct senders seen in the DB is a lower bound of the real size,
    # so "lower bound > limit" is still a safe reason to skip.
    r = d.mdb.execute("SELECT COUNT(DISTINCT sender) AS n FROM messages WHERE chat_jid = ? AND is_from_me = 0",
                      (jid,)).fetchone()
    n = r["n"] if r else 0
    return (n, "db_lower_bound") if n else (None, "unknown")


# ---------------------------------------------------------------- commands
def cmd_status(args):
    cfg = load_config()
    st = load_state()
    conn = connection_info(cfg)
    last_msg = None
    try:
        d = db_connect(store_dir(cfg) / "messages.db")
        r = d.execute("SELECT MAX(timestamp) AS t FROM messages").fetchone()
        last_msg = r["t"] if r else None
    except SystemExit:
        last_msg = "messages.db missing"
    upcoming = [e for e in st["events"].values() if (parse_ts(e.get("start")) or now_local()) >= now_local()]
    startup_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    out({
        "ok": True,
        "connection": conn,
        "bridge_dir": cfg.get("bridge_dir"),
        "bridge_binary_present": bridge_exe(cfg).exists(),
        "token_present": token(cfg) is not None,
        "autostart_installed": any((startup_dir / n).exists() for n in STARTUP_LNK_NAMES) if os.name == "nt" else None,
        "last_message_in_db": last_msg,
        "last_scan": st["last_scan"],
        "tracked_upcoming_events": len(upcoming),
        "pending_approvals": len(st["pending"]),
        "settings": {k: cfg[k] for k in ("lookback_days", "max_group_size", "scan_interval_minutes",
                                         "permission_mode", "calendar_id", "transcribe_audio",
                                         "scheduled_task_id", "setup_complete")},
        "blocked_count": len(cfg["blocked"]),
    })


def cmd_bridge(args):
    cfg = load_config()
    if args.cmd == "bridge-start":
        out({"ok": True, **bridge_start(cfg)})
    if args.cmd == "bridge-stop":
        out({"ok": True, **bridge_stop()})
    stopped = bridge_stop()
    out({"ok": True, **stopped, **bridge_start(cfg)})


def write_qr_html(state: str, png: bytes | None, note: str = ""):
    img = (f'<img alt="WhatsApp QR" src="data:image/png;base64,{base64.b64encode(png).decode()}">'
           if png else "")
    refresh = '<meta http-equiv="refresh" content="3">' if state != "connected" else ""
    color = {"connected": "#1a7f37", "qr": "#111"}.get(state, "#9a6700")
    msg = {"connected": "Connected to WhatsApp ✓ — you can close this tab.",
           "qr": "Scan with WhatsApp → Settings → Linked devices → Link a device",
           }.get(state, "Waiting for the bridge…")
    QR_HTML.write_text(f"""<!doctype html><html><head><meta charset="utf-8">{refresh}
<title>WA Calendar pairing</title><style>body{{font-family:system-ui,sans-serif;display:flex;flex-direction:column;
align-items:center;justify-content:center;min-height:95vh;background:#fff;color:#111}}
img{{width:320px;height:320px;image-rendering:pixelated;border:12px solid #fff;box-shadow:0 0 0 1px #ddd}}
p{{color:{color};font-size:18px}} small{{color:#666}}</style></head><body>
<h2>Link your phone to WA Calendar</h2>{img}<p>{msg}</p><small>{note} · refreshes automatically</small>
</body></html>""", encoding="utf-8")


FATAL_LOG_PATTERNS = {
    "Client outdated": "WhatsApp rejected the bridge as outdated (405). Update whatsmeow and rebuild: "
                       "in wa-bridge run `go get go.mau.fi/whatsmeow@latest && go mod tidy`, "
                       "then install.ps1 -Rebuild -SkipDeps.",
}


def log_fatal(since_bytes: int) -> str | None:
    """Look for known fatal bridge errors written to bridge.log after offset since_bytes."""
    try:
        with open(BRIDGE_LOG, "rb") as f:
            f.seek(since_bytes)
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    for pat, msg in FATAL_LOG_PATTERNS.items():
        if pat in tail:
            return msg
    return None


def cmd_connect(args):
    cfg = load_config()
    HOME.mkdir(parents=True, exist_ok=True)
    log_start = BRIDGE_LOG.stat().st_size if BRIDGE_LOG.exists() else 0
    info = connection_info(cfg)
    if info["connected"]:
        write_qr_html("connected", None)
        out({"ok": True, "connected": True, "message": "Already connected to WhatsApp."})
    # Bridge is down, or stuck in a terminal phase (timeout/error/logged out) -> (re)start.
    if not info["bridge_running"] or info["pairing_phase"] in ("timeout", "error") or args.restart:
        bridge_stop()
        bridge_start(cfg)
    opened = False
    deadline = time.time() + args.timeout
    last_phase = None
    restarts = 0
    while time.time() < deadline:
        code, body = api(cfg, "/pairing/status", timeout=4)
        phase = body.get("status") if code == 200 and isinstance(body, dict) else None
        last_phase = phase
        fatal = log_fatal(log_start)
        if fatal:
            out({"ok": False, "connected": False, "error": fatal, "log": str(BRIDGE_LOG)}, 1)
        if phase == "connected":
            time.sleep(2)
            write_qr_html("connected", None)
            out({"ok": True, "connected": True, "message": "Paired and connected."})
        if phase == "qr_pending":
            c2, png = api(cfg, "/pairing/qr.png", raw=True, timeout=4)
            if c2 == 200 and isinstance(png, bytes):
                QR_PNG.write_bytes(png)
                write_qr_html("qr", png, time.strftime("updated %H:%M:%S"))
                if not opened and not args.no_open and os.name == "nt":
                    os.startfile(str(QR_HTML))  # noqa: S606 - opens local html in default browser
                    opened = True
                if args.once:
                    out({"ok": True, "connected": False, "qr_png": str(QR_PNG), "qr_html": str(QR_HTML)})
        elif phase in ("timeout", "error") or (phase is None and not bridge_pids()):
            if restarts >= 2:
                break
            restarts += 1
            bridge_stop()
            bridge_start(cfg)
        else:
            write_qr_html("waiting", None, f"phase: {phase}")
        time.sleep(3)
    out({"ok": False, "connected": False, "last_phase": last_phase, "qr_html": str(QR_HTML),
         "message": "Not paired before timeout. Run /wa-connect again.",
         "log": str(BRIDGE_LOG)}, 1)


def cmd_config(args):
    cfg = load_config()
    for kv in args.set or []:
        if "=" not in kv:
            out({"ok": False, "error": f"expected key=value, got {kv!r}"}, 1)
        k, v = kv.split("=", 1)
        if k not in DEFAULT_CONFIG or k == "blocked":
            out({"ok": False, "error": f"unknown setting {k!r}"}, 1)
        default = DEFAULT_CONFIG[k]
        if isinstance(default, bool):
            val = v.lower() in ("1", "true", "yes", "on")
        elif isinstance(default, int) and not isinstance(default, bool):
            try:
                val = int(v)
            except ValueError:
                out({"ok": False, "error": f"{k} must be an integer"}, 1)
        elif v.lower() in ("null", "none", ""):
            val = None
        else:
            val = v
        if k == "permission_mode" and val not in PERMISSION_MODES:
            out({"ok": False, "error": f"permission_mode must be one of {PERMISSION_MODES}"}, 1)
        cfg[k] = val
    if args.set:
        save_json(CONFIG_PATH, cfg)
    out({"ok": True, "config": {k: v for k, v in cfg.items() if k != "blocked"},
         "blocked_count": len(cfg["blocked"])})


def cmd_find(args):
    cfg = load_config()
    out({"ok": True, "candidates": find_candidates(Directory(cfg), args.query)})


def cmd_block(args):
    cfg = load_config()
    d = Directory(cfg)
    if args.jid:
        name = None
        r = d.mdb.execute("SELECT name FROM chats WHERE jid = ?", (args.jid,)).fetchone()
        if r:
            name = r["name"]
        ph = None if args.jid.endswith("@g.us") else d.phone_of(args.jid)
        cands = [{"jid": args.jid, "type": "group" if args.jid.endswith("@g.us") else "contact",
                  "name": name or d.contact_name(ph), "phone": f"+{ph}" if ph else None}]
    else:
        cands = find_candidates(d, args.query or "")
    if not cands:
        out({"ok": False, "error": f"no chat or contact matches {args.query!r}"}, 1)
    if len(cands) > 1:
        out({"ok": False, "ambiguous": True, "candidates": cands,
             "hint": "re-run with --jid <jid> for the one the user means"}, 2)
    c = cands[0]
    if any(b["jid"] == c["jid"] for b in cfg["blocked"]):
        out({"ok": True, "already_blocked": c})
    c["forms"] = sorted(d.all_forms(c["jid"]))
    c["blocked_at"] = now_local().isoformat(timespec="seconds")
    cfg["blocked"].append(c)
    save_json(CONFIG_PATH, cfg)
    out({"ok": True, "blocked": c, "blocked_count": len(cfg["blocked"])})


def cmd_unblock(args):
    cfg = load_config()
    q = (args.query or "").strip().lower()
    ph = normalize_phone(q, cfg.get("default_country_code", ""))
    keep, removed = [], []
    for b in cfg["blocked"]:
        hit = (args.jid and b["jid"] == args.jid) or (not args.jid and (
            (ph and ph in b["jid"]) or (q and q in (b.get("name") or "").lower()) or q == b["jid"].lower()))
        (removed if hit else keep).append(b)
    if not removed:
        out({"ok": False, "error": f"{args.query!r} is not in the block list", "blocked": cfg["blocked"]}, 1)
    if len(removed) > 1 and not args.all:
        out({"ok": False, "ambiguous": True, "candidates": removed,
             "hint": "re-run with --jid <jid> (or --all to unblock every match)"}, 2)
    cfg["blocked"] = keep
    save_json(CONFIG_PATH, cfg)
    out({"ok": True, "unblocked": removed, "blocked_count": len(keep)})


def cmd_blocklist(args):
    out({"ok": True, "blocked": load_config()["blocked"]})


def cmd_collect(args):
    cfg = load_config()
    st = load_state()
    d = Directory(cfg)
    started = now_local()
    floor = started - timedelta(days=cfg["lookback_days"])
    if args.since_hours:
        since = started - timedelta(hours=args.since_hours)
    elif args.full or not st["last_scan"]:
        since = floor
    else:
        since = max(floor, parse_ts(st["last_scan"]) - OVERLAP)
    blocked_forms: set[str] = set()
    for b in cfg["blocked"]:
        blocked_forms.update(b.get("forms") or [b["jid"]])
        blocked_forms.update(d.all_forms(b["jid"]))
    blocked_senders = {Directory.bare(j) for j in blocked_forms if not j.endswith("@g.us")}

    coarse = (since - timedelta(days=1)).strftime("%Y-%m-%d")
    rows = d.mdb.execute(
        "SELECT m.id, m.chat_jid, m.sender, m.content, m.timestamp, m.is_from_me, m.media_type, "
        "m.quoted_message_id, c.name AS chat_name FROM messages m LEFT JOIN chats c ON c.jid = m.chat_jid "
        "WHERE m.timestamp >= ? AND m.deleted_at IS NULL ORDER BY m.timestamp", (coarse,)).fetchall()

    by_chat: dict[str, list] = {}
    skipped = {"blocked_chats": set(), "large_groups": {}, "system": 0, "blocked_sender_msgs": 0}
    for r in rows:
        ts = parse_ts(r["timestamp"])
        if not ts or ts < since:
            continue
        jid = r["chat_jid"]
        if jid.endswith(SKIP_JID_SUFFIXES):
            skipped["system"] += 1
            continue
        if jid in blocked_forms:
            skipped["blocked_chats"].add(r["chat_name"] or jid)
            continue
        if not r["is_from_me"] and Directory.bare(r["sender"]) in blocked_senders:
            skipped["blocked_sender_msgs"] += 1
            continue
        if r["is_from_me"] and not cfg["include_my_messages"]:
            continue
        if r["media_type"] == "reaction":
            continue
        by_chat.setdefault(jid, []).append(r)

    chats_out = []
    unknown_sizes = []
    max_size = cfg["max_group_size"]
    for jid, msgs in by_chat.items():
        is_group = jid.endswith("@g.us")
        size, size_src = None, None
        if is_group:
            size, size_src = group_size(cfg, st, d, jid)
            if size_src in ("unknown", "db_lower_bound"):
                unknown_sizes.append(jid)
            if size and max_size and size > max_size:
                skipped["large_groups"][msgs[0]["chat_name"] or jid] = size
                continue
        # Nothing an event could be extracted from (only stickers/reactions etc.)
        if not any((m["content"] or "").strip() or m["media_type"] in ("audio", "image", "document")
                   for m in msgs):
            continue
        msgs = msgs[-cfg["max_new_messages_per_chat"]:]
        first_ts = msgs[0]["timestamp"]
        ctx_rows = d.mdb.execute(
            "SELECT id, chat_jid, sender, content, timestamp, is_from_me, media_type, quoted_message_id "
            "FROM messages WHERE chat_jid = ? AND timestamp < ? AND deleted_at IS NULL "
            "AND COALESCE(media_type, '') != 'reaction' "
            "ORDER BY timestamp DESC LIMIT ?", (jid, first_ts, cfg["context_messages"])).fetchall()
        chat_name = msgs[0]["chat_name"]
        if not is_group:
            ph = d.phone_of(jid)
            chat_name = d.contact_name(ph) or chat_name or (f"+{ph}" if ph else jid)
        chats_out.append({
            "chat_jid": jid,
            "chat_name": chat_name,
            "is_group": is_group,
            "group_size": size,
            "group_size_source": size_src,
            "context": [fmt_msg(d, st, m) for m in reversed(ctx_rows)],
            "new_messages": [fmt_msg(d, st, m) for m in msgs],
        })

    upcoming = {k: e for k, e in st["events"].items()
                if (parse_ts(e.get("end") or e.get("start")) or started) >= started - timedelta(days=1)}
    payload = {
        "generated_at": started.isoformat(timespec="seconds"),
        "timezone_offset": started.strftime("%z"),
        "weekday_today": started.strftime("%A"),
        "window": {"since": since.isoformat(timespec="seconds"), "until": started.isoformat(timespec="seconds")},
        "settings": {k: cfg[k] for k in ("permission_mode", "calendar_id", "default_duration_minutes",
                                         "transcribe_audio")},
        "tracked_events": upcoming,
        "pending_approvals": st["pending"],
        "chats": chats_out,
    }
    save_json(SCAN_INPUT, payload)
    st["pending_scan_started"] = started.isoformat(timespec="seconds")
    save_json(STATE_PATH, st)
    out({
        "ok": True,
        "scan_input": str(SCAN_INPUT),
        "window": payload["window"],
        "chats": len(chats_out),
        "messages": sum(len(c["new_messages"]) for c in chats_out),
        "audio_messages": sum(1 for c in chats_out for m in c["new_messages"]
                              if m["media_type"] == "audio" and not m.get("transcript")),
        "tracked_events": len(upcoming),
        "pending_approvals": len(st["pending"]),
        "skipped": {"blocked_chats": sorted(skipped["blocked_chats"]),
                    "large_groups": skipped["large_groups"],
                    "blocked_sender_messages": skipped["blocked_sender_msgs"],
                    "status_broadcast_messages": skipped["system"],
                    "groups_size_not_from_bridge": len(unknown_sizes)},
    })


def fmt_msg(d: Directory, st: dict, m) -> dict:
    who = {"name": "me", "phone": None} if m["is_from_me"] else d.person(m["sender"])
    text = (m["content"] or "").strip()
    msg = {"id": m["id"], "time": m["timestamp"], "from": who, "text": text[:1500]}
    if m["media_type"]:
        msg["media_type"] = m["media_type"]
    else:
        msg["media_type"] = None
    if m["quoted_message_id"]:
        msg["reply_to"] = m["quoted_message_id"]
    t = st["transcripts"].get(f"{m['chat_jid']}|{m['id']}")
    if t:
        msg["transcript"] = t
    return msg


def cmd_transcribe(args):
    cfg = load_config()
    st = load_state()
    key = f"{args.chat}|{args.id}"
    if key in st["transcripts"]:
        out({"ok": True, "cached": True, "transcript": st["transcripts"][key]})
    code, body = api(cfg, "/download", "POST", {"message_id": args.id, "chat_jid": args.chat}, timeout=60)
    if code != 200 or not isinstance(body, dict) or not body.get("success"):
        out({"ok": False, "error": f"download failed: {body}"}, 1)
    server_dir = bridge_dir(cfg).parent / "wa-mcp-server"
    if not server_dir.exists():
        server_dir = bridge_dir(cfg).parent / "whatsapp-mcp-server"  # layout before the rename
    uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv.exe")
    snippet = ("import json,sys;from transcribe import transcribe_audio_file as t;"
               "r=t(sys.argv[1], language=(sys.argv[2] or None), model_size=sys.argv[3]);"
               "sys.stdout.buffer.write(json.dumps(r,ensure_ascii=False).encode())")
    try:
        r = subprocess.run([uv, "run", "--directory", str(server_dir), "python", "-c", snippet,
                            body["path"], args.language or "", cfg["whisper_model"]],
                           capture_output=True, timeout=900)
    except FileNotFoundError:
        out({"ok": False, "error": "uv not found - run install.ps1 -WithTranscription"}, 1)
    if r.returncode != 0:
        out({"ok": False, "error": r.stderr.decode("utf-8", "replace")[-800:]}, 1)
    res = json.loads(r.stdout.decode("utf-8"))
    st["transcripts"][key] = res["text"].strip()
    save_json(STATE_PATH, st)
    out({"ok": True, "transcript": st["transcripts"][key], "language": res.get("language")})


def _read_items(path: str):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]


def cmd_event_save(args):
    st = load_state()
    saved = []
    for e in _read_items(args.file):
        if not e.get("key") or not e.get("calendar_event_id"):
            out({"ok": False, "error": "each event needs 'key' and 'calendar_event_id'", "item": e}, 1)
        prev = st["events"].get(e["key"], {})
        history = prev.get("history", [])
        if prev and (prev.get("start") != e.get("start") or prev.get("title") != e.get("title")):
            history.append({"at": now_local().isoformat(timespec="seconds"),
                            "from": {"title": prev.get("title"), "start": prev.get("start")}})
        merged = {**prev, **e, "history": history, "updated_at": now_local().isoformat(timespec="seconds")}
        merged.setdefault("created_at", merged["updated_at"])
        st["events"][e["key"]] = merged
        saved.append(e["key"])
    save_json(STATE_PATH, st)
    out({"ok": True, "saved": saved})


def cmd_events(args):
    st = load_state()
    n = now_local()
    evs = st["events"] if args.all else {
        k: e for k, e in st["events"].items() if (parse_ts(e.get("end") or e.get("start")) or n) >= n}
    out({"ok": True, "events": evs})


def cmd_pending_add(args):
    st = load_state()
    added = []
    for p in _read_items(args.file):
        p.setdefault("id", uuid.uuid4().hex[:8])
        p.setdefault("queued_at", now_local().isoformat(timespec="seconds"))
        # Replace an older proposal for the same event key/action rather than piling up duplicates
        st["pending"] = [x for x in st["pending"]
                         if not (x.get("key") == p.get("key") and x.get("action") == p.get("action"))]
        st["pending"].append(p)
        added.append(p["id"])
    save_json(STATE_PATH, st)
    out({"ok": True, "added": added, "pending_count": len(st["pending"])})


def cmd_pending_list(args):
    out({"ok": True, "pending": load_state()["pending"]})


def cmd_pending_remove(args):
    st = load_state()
    before = len(st["pending"])
    st["pending"] = [p for p in st["pending"] if p.get("id") not in set(args.id)]
    save_json(STATE_PATH, st)
    out({"ok": True, "removed": before - len(st["pending"]), "pending_count": len(st["pending"])})


def cmd_scan_done(args):
    st = load_state()
    if not st["pending_scan_started"]:
        out({"ok": False, "error": "no collect run to commit"}, 1)
    st["last_scan"] = st["pending_scan_started"]
    st["pending_scan_started"] = None
    save_json(STATE_PATH, st)
    out({"ok": True, "last_scan": st["last_scan"]})


def main():
    p = argparse.ArgumentParser(prog="wacal")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    for c in ("bridge-start", "bridge-stop", "bridge-restart"):
        sub.add_parser(c).set_defaults(fn=cmd_bridge)
    s = sub.add_parser("connect")
    s.add_argument("--timeout", type=int, default=180)
    s.add_argument("--restart", action="store_true")
    s.add_argument("--once", action="store_true", help="write the current QR and return immediately")
    s.add_argument("--no-open", action="store_true")
    s.set_defaults(fn=cmd_connect)
    s = sub.add_parser("config")
    s.add_argument("--set", nargs="*")
    s.set_defaults(fn=cmd_config)
    s = sub.add_parser("find")
    s.add_argument("query")
    s.set_defaults(fn=cmd_find)
    s = sub.add_parser("block")
    s.add_argument("query", nargs="?")
    s.add_argument("--jid")
    s.set_defaults(fn=cmd_block)
    s = sub.add_parser("unblock")
    s.add_argument("query", nargs="?")
    s.add_argument("--jid")
    s.add_argument("--all", action="store_true")
    s.set_defaults(fn=cmd_unblock)
    sub.add_parser("blocklist").set_defaults(fn=cmd_blocklist)
    s = sub.add_parser("collect")
    s.add_argument("--full", action="store_true")
    s.add_argument("--since-hours", type=float)
    s.set_defaults(fn=cmd_collect)
    s = sub.add_parser("transcribe")
    s.add_argument("--chat", required=True)
    s.add_argument("--id", required=True)
    s.add_argument("--language")
    s.set_defaults(fn=cmd_transcribe)
    s = sub.add_parser("event-save")
    s.add_argument("--file", required=True)
    s.set_defaults(fn=cmd_event_save)
    s = sub.add_parser("events")
    s.add_argument("--all", action="store_true")
    s.set_defaults(fn=cmd_events)
    s = sub.add_parser("pending-add")
    s.add_argument("--file", required=True)
    s.set_defaults(fn=cmd_pending_add)
    sub.add_parser("pending-list").set_defaults(fn=cmd_pending_list)
    s = sub.add_parser("pending-remove")
    s.add_argument("--id", action="append", required=True)
    s.set_defaults(fn=cmd_pending_remove)
    sub.add_parser("scan-done").set_defaults(fn=cmd_scan_done)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
