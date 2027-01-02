#!/usr/bin/env python3
"""Push Phase 1+ Ticker Tape files wirelessly to MatrixPortal S3 via CircuitPython Web Workflow.

Reads CIRCUITPY_WEB_API_PASSWORD (and optional CIRCUITPY_WEB_API_PORT) from
CIRCUITPY/settings.toml locally, then uploads project files via HTTP PUT to
http://circuitpython.local/fs/ without ever touching settings.toml on the board.

Usage:
  python3 tools/push_to_board.py --dry-run
  python3 tools/push_to_board.py
  python3 tools/push_to_board.py --host 192.168.1.42
"""

import argparse
import base64
import pathlib
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CIRCUITPY_DIR = REPO_ROOT / "CIRCUITPY"

# Explicit allowlist so we never accidentally overwrite settings.toml, fonts, or backups
SYNC_PATHS = [
    "lib/adafruit_ntp.mpy",
    "lib/adafruit_httpserver",
    "web_ui.html",
    "config_store.py",
    "display_mgr.py",
    "net_services.py",
    "weather_service.py",
    "scheduler.py",
    "screens",
    "web_server.py",
    "code.py",  # Always uploaded last to trigger clean final reload
]


def load_web_api_config(settings_path: pathlib.Path):
    password = ""
    port = 80
    if settings_path.exists():
        text = settings_path.read_text(encoding="utf-8", errors="ignore")
        m_pw = re.search(r'^\s*CIRCUITPY_WEB_API_PASSWORD\s*=\s*"([^"]*)"', text, re.M)
        if m_pw:
            password = m_pw.group(1)
        m_pt = re.search(r'^\s*CIRCUITPY_WEB_API_PORT\s*=\s*(\d+)', text, re.M)
        if m_pt:
            port = int(m_pt.group(1))
    return password, port


def collect_files(only=None):
    dirs = []
    files = []
    seen_dirs = set()

    def add_parent_dirs(rel: pathlib.PurePosixPath):
        parts = rel.parts[:-1]
        for i in range(1, len(parts) + 1):
            d = "/".join(parts[:i])
            if d not in seen_dirs:
                seen_dirs.add(d)
                dirs.append(d)

    entries = only if only else SYNC_PATHS
    for entry in entries:
        p = CIRCUITPY_DIR / entry
        if not p.exists():
            continue
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_dir() or child.name.startswith(".") or "__pycache__" in child.parts:
                    continue
                rel = pathlib.PurePosixPath(child.relative_to(CIRCUITPY_DIR).as_posix())
                add_parent_dirs(rel)
                files.append((rel.as_posix(), child))
        else:
            rel = pathlib.PurePosixPath(p.relative_to(CIRCUITPY_DIR).as_posix())
            add_parent_dirs(rel)
            files.append((rel.as_posix(), p))

    return dirs, files


def make_auth_header(password: str) -> str:
    token = base64.b64encode(f":{password}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_canonical_host(host: str, port: int):
    """Follow CircuitPython's 307 redirect on /cp/version.json and cache IPv4."""
    base = f"http://{host}" + ("" if port == 80 else f":{port}")
    opener = urllib.request.build_opener(_NoRedirect)
    canonical_host = host
    canonical_port = port
    try:
        opener.open(f"{base}/cp/version.json", timeout=10)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 307, 308):
            loc = e.headers.get("Location")
            if loc:
                parsed = urllib.parse.urlparse(loc)
                if parsed.hostname:
                    canonical_host = parsed.hostname
                    canonical_port = parsed.port or 80
    except Exception:
        pass

    # Resolve IPv4 once so 21 requests don't each pay macOS mDNS lookup latency
    try:
        ip = socket.gethostbyname(canonical_host)
    except OSError:
        ip = canonical_host
    return canonical_host, canonical_port, ip


def http_put(url: str, data: bytes, auth_header: str, host_header: str = None, timeout: int = 15):
    req = urllib.request.Request(url, data=data, method="PUT")
    req.add_header("Authorization", auth_header)
    if host_header:
        req.add_header("Host", host_header)
    if data:
        req.add_header("Content-Type", "application/octet-stream")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status


def main():
    parser = argparse.ArgumentParser(description="Push Ticker Tape files to MatrixPortal S3 via Web Workflow")
    parser.add_argument("--host", default="circuitpython.local", help="Board hostname or IP (default: circuitpython.local)")
    parser.add_argument("--port", type=int, default=None, help="Web Workflow port (default: from settings.toml or 80)")
    parser.add_argument("--dry-run", action="store_true", help="List files that would be uploaded without writing")
    parser.add_argument("--only", nargs="+", help="Upload only specific relative paths under CIRCUITPY/")
    args = parser.parse_args()

    password, cfg_port = load_web_api_config(CIRCUITPY_DIR / "settings.toml")
    port = args.port or cfg_port

    if not password and not args.dry_run:
        print("Error: CIRCUITPY_WEB_API_PASSWORD not found in CIRCUITPY/settings.toml", file=sys.stderr)
        sys.exit(1)

    dirs, files = collect_files(only=args.only)
    base = f"http://{args.host}" + ("" if port == 80 else f":{port}")

    if args.dry_run:
        print(f"Target: {base}/fs/ ({len(dirs)} dirs, {len(files)} files)")
        for d in dirs:
            print(f"  [MKDIR] {d}/")
        for rel, path in files:
            print(f"  [PUT]   {rel} ({path.stat().st_size} bytes)")
        return

    canonical_host, canonical_port, ip = resolve_canonical_host(args.host, port)
    target_base = f"http://{ip}" + ("" if canonical_port == 80 else f":{canonical_port}")
    host_header = canonical_host if canonical_port == 80 else f"{canonical_host}:{canonical_port}"
    print(f"Target: {host_header} ({ip}) -> {len(dirs)} dirs, {len(files)} files")

    auth = make_auth_header(password)

    for d in dirs:
        url = f"{target_base}/fs/{urllib.parse.quote(d)}/"
        try:
            status = http_put(url, b"", auth, host_header=host_header)
            print(f"  [MKDIR] {d}/ -> {status}")
        except urllib.error.HTTPError as e:
            if e.code in (200, 201, 204, 409):
                print(f"  [MKDIR] {d}/ (exists)")
            else:
                print(f"  [ERR]   {d}/ -> HTTP {e.code} {e.reason}", file=sys.stderr)
                sys.exit(1)

    for rel, path in files:
        url = f"{target_base}/fs/{urllib.parse.quote(rel)}"
        data = path.read_bytes()
        try:
            status = http_put(url, data, auth, host_header=host_header)
            print(f"  [PUT]   {rel} ({len(data)}B) -> {status}")
        except urllib.error.HTTPError as e:
            print(f"  [ERR]   {rel} -> HTTP {e.code} {e.reason}", file=sys.stderr)
            sys.exit(1)

    print("\nUpload complete! The MatrixPortal S3 will auto-reload code.py.")
    app_port = 8080 if canonical_port == 80 else 80
    suffix = "" if app_port == 80 else f":{app_port}"
    print(f"Open Ticker Tape Web App at:")
    print(f"  http://{args.host}{suffix}")
    print(f"  http://{ip}{suffix}")


if __name__ == "__main__":
    main()
