#!/usr/bin/env python3
"""
Session ID Checker Tool
-----------------------
Reads session IDs from session.txt and tries them against a target URL.

Usage:
    python session_checker.py
    python session_checker.py --url "https://example.com/api/session/{session}"
    python session_checker.py --file my_sessions.txt --threads 20
"""

import argparse
import concurrent.futures
import sys
import time
from pathlib import Path

try:
    import requests
except ImportError:
    print("Installing requests...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests", "-q"])
    import requests


def load_sessions(filepath: str) -> list[str]:
    path = Path(filepath)
    if not path.exists():
        print(f"[!] File not found: {filepath}")
        sys.exit(1)

    sessions = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                sessions.append(line)
    return sessions


def check_session(session_id: str, url_template: str, timeout: float = 8.0) -> dict:
    """
    Try a single session ID against the URL.
    url_template should contain {session} placeholder.
    """
    url = url_template.replace("{session}", session_id)

    result = {
        "session": session_id,
        "url": url,
        "status": None,
        "ok": False,
        "error": None,
        "length": 0,
        "time": 0.0,
    }

    start = time.time()
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (SessionChecker/1.0)",
                "Accept": "application/json, text/html, */*",
            },
        )
        result["status"] = resp.status_code
        result["length"] = len(resp.content)
        result["ok"] = 200 <= resp.status_code < 400
        result["time"] = round(time.time() - start, 3)

        if result["ok"] and result["length"] > 0:
            text = resp.text[:200].replace("\n", " ")
            result["snippet"] = text

    except requests.exceptions.Timeout:
        result["error"] = "Timeout"
        result["time"] = timeout
    except requests.exceptions.ConnectionError:
        result["error"] = "ConnectionError"
    except Exception as e:
        result["error"] = str(e)[:80]

    return result


def main():
    parser = argparse.ArgumentParser(description="Try session IDs from a file against a URL")
    parser.add_argument(
        "--file", "-f",
        default="session.txt",
        help="File containing session IDs (one per line). Default: session.txt"
    )
    parser.add_argument(
        "--url", "-u",
        default="https://example.com/session/{session}",
        help='URL template. Use {session} as placeholder. Example: "https://game.example.com/join/{session}"'
    )
    parser.add_argument(
        "--threads", "-t",
        type=int,
        default=10,
        help="Number of concurrent threads (default: 10)"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=8.0,
        help="Request timeout in seconds (default: 8)"
    )
    parser.add_argument(
        "--only-ok",
        action="store_true",
        help="Only show successful (2xx/3xx) responses"
    )
    args = parser.parse_args()

    sessions = load_sessions(args.file)
    print(f"[*] Loaded {len(sessions)} session IDs from {args.file}")
    print(f"[*] Target URL template: {args.url}")
    print(f"[*] Threads: {args.threads} | Timeout: {args.timeout}s")
    print("-" * 60)

    if "{session}" not in args.url:
        print("[!] Warning: URL does not contain {session} placeholder.")
        print("    The same URL will be requested for every session.")
        print()

    found = []
    total = len(sessions)
    start_time = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.threads) as executor:
        futures = {
            executor.submit(check_session, sid, args.url, args.timeout): sid
            for sid in sessions
        }

        done = 0
        for future in concurrent.futures.as_completed(futures):
            done += 1
            res = future.result()

            status_str = str(res["status"]) if res["status"] else "ERR"
            err = f" ({res['error']})" if res["error"] else ""

            if res["ok"]:
                found.append(res)
                print(f"[+] {res['session']}  →  {status_str}  ({res['length']} bytes){err}")
                if "snippet" in res:
                    print(f"    snippet: {res['snippet'][:120]}...")
            elif not args.only_ok:
                if done % 20 == 0 or res["error"]:
                    print(f"[-] {res['session']}  →  {status_str}{err}   [{done}/{total}]")

    elapsed = round(time.time() - start_time, 1)
    print("-" * 60)
    print(f"[*] Finished in {elapsed}s")
    print(f"[*] Successful responses: {len(found)}")

    if found:
        print("\n=== Valid / Interesting Sessions ===")
        for r in found:
            print(f"  {r['session']}  →  HTTP {r['status']}  ({r['length']} bytes)")
            print(f"      {r['url']}")
    else:
        print("[*] No successful sessions found with current URL template.")
        print("    Tip: Change the --url parameter to the real endpoint.")


if __name__ == "__main__":
    main()
