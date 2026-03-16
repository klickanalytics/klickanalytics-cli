#!/usr/bin/env python3
"""
KlickAnalytics CLI

Examples:
  ka help
  ka commands
  ka profile -s TSLA
  ka quote -s TSLA
  ka prices -s TSLA -sd 2025-01-01 -ed 2025-12-31

Environment:
  KLICKANALYTICS_CLI_API_KEY   API key for CLI access
  KA_DEV_ENDPOINT              Optional override endpoint for local/dev
  KA_PROTO                     Optional protocol version override (v1 or v2)
"""

from __future__ import annotations

import json
import os
import sys
from typing import Optional, Dict, Any, List, Tuple

import requests

DEFAULT_ENDPOINT = "https://api.klickanalytics.com/cli"
CLI_VERSION = "0.1.0"


def endpoint() -> str:
    val = (os.environ.get("KA_DEV_ENDPOINT") or DEFAULT_ENDPOINT).strip()
    return val.rstrip("/")


def detect_proto_default() -> str:
    proto = (os.environ.get("KA_PROTO") or "v1").strip().lower()
    if proto in ("v1", "1"):
        return "v1"
    if proto in ("v2", "2"):
        return "v2"
    return "v1"


def get_api_key() -> str:
    return (
        os.environ.get("KLICKANALYTICS_CLI_API_KEY")
        or os.environ.get("KA_API_KEY")
        or ""
    ).strip()


def read_stdin_if_piped() -> Optional[str]:
    if sys.stdin is None or sys.stdin.isatty():
        return None
    try:
        return sys.stdin.read()
    except Exception:
        return None


def strip_local_flags(argv: List[str]) -> Tuple[List[str], bool, Optional[str]]:
    """
    Client-side flags handled locally:
      --json
      --version <v1|v2>

    Everything else is forwarded to server unchanged.
    """
    want_json = False
    proto = None
    out: List[str] = []

    i = 0
    while i < len(argv):
        a = argv[i]

        if a == "--json":
            want_json = True
            i += 1
            continue

        if a == "--version":
            if i + 1 >= len(argv):
                sys.stderr.write("Error: --version requires a value (v1 or v2)\n")
                sys.exit(2)

            proto = argv[i + 1].strip().lower()
            if proto == "1":
                proto = "v1"
            elif proto == "2":
                proto = "v2"
            elif proto not in ("v1", "v2"):
                sys.stderr.write("Error: --version must be v1 or v2\n")
                sys.exit(2)

            i += 2
            continue

        out.append(a)
        i += 1

    return out, want_json, proto


def call_server(
    argv_forward: List[str],
    stdin: Optional[str],
    want_json: bool,
    proto: Optional[str],
) -> Dict[str, Any]:
    api_key = get_api_key()

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": f"klickanalytics-cli/{CLI_VERSION}",
    }

    if api_key:
        headers["KLICKANALYTICS-CLI-API-KEY"] = api_key

    if not argv_forward:
        argv_forward = ["help"]

    payload = {
        "argv": argv_forward,
        "raw": " ".join(argv_forward),
        "stdin": stdin,
        "proto": proto or detect_proto_default(),
        "want": "json" if want_json else "text",
        "client": {
            "cli": "klickanalytics-cli",
            "cli_version": CLI_VERSION,
            "platform": sys.platform,
            "python": sys.version.split()[0],
        },
    }

    r = requests.post(endpoint(), json=payload, headers=headers, timeout=60)
    r.raise_for_status()
    return r.json()


def print_response(resp: Dict[str, Any], want_json: bool) -> None:
    if resp.get("stderr"):
        sys.stderr.write(str(resp["stderr"]))

    exit_code = int(resp.get("exit_code", 0))

    if want_json:
        if resp.get("data") is not None:
            sys.stdout.write(json.dumps(resp["data"], indent=2) + "\n")
        else:
            sys.stdout.write(json.dumps(resp, indent=2) + "\n")
        sys.exit(exit_code)

    if resp.get("stdout"):
        sys.stdout.write(str(resp["stdout"]))
    elif resp.get("data") is not None:
        sys.stdout.write(json.dumps(resp["data"], indent=2) + "\n")
    else:
        sys.stdout.write(json.dumps(resp, indent=2) + "\n")

    sys.exit(exit_code)


def main() -> None:
    argv_forward, want_json, proto = strip_local_flags(sys.argv[1:])
    stdin_data = read_stdin_if_piped()

    try:
        resp = call_server(
            argv_forward=argv_forward,
            stdin=stdin_data,
            want_json=want_json,
            proto=proto,
        )
    except requests.exceptions.ConnectionError:
        sys.stderr.write(
            "ConnectionError: cannot reach KlickAnalytics endpoint.\n"
            f"Endpoint: {endpoint()}\n\n"
        )
        sys.exit(1)
    except requests.exceptions.Timeout:
        sys.stderr.write("Timeout: server took too long to respond.\n")
        sys.exit(1)
    except requests.HTTPError as e:
        body = ""
        try:
            body = e.response.text if e.response is not None else ""
        except Exception:
            pass

        sys.stderr.write(f"HTTPError: {e}\n")
        if body:
            sys.stderr.write(body + "\n")
        sys.stderr.write(f"Endpoint: {endpoint()}\n")
        sys.exit(1)
    except Exception as e:
        sys.stderr.write(f"Unexpected error: {e}\n")
        sys.exit(1)

    print_response(resp, want_json)


if __name__ == "__main__":
    main()