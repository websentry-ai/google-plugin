#!/usr/bin/env python3
"""Signs this machine in to Unbound with the same browser login as Unbound's Antigravity setup script.

  python3 login.py [--domain gateway.getunbound.ai] [--backend-url URL] [--gateway-url URL] [--allow-custom-domain]

All three addresses must be https on getunbound.ai. --allow-custom-domain lifts that for a console on this machine
(localhost); it needs --backend-url and --gateway-url too, and a person typing "yes" in a terminal.
"""

import argparse
import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

VENDOR = Path(__file__).resolve().parent.parent.parent / "vendor"


def _load_setup():
    spec = importlib.util.spec_from_file_location("unbound_setup", VENDOR / "setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _can_write_unbound_dir() -> bool:
    # Antigravity's terminal sandbox hides the home folder, so the sign-in could never be saved there.
    folder = Path.home() / ".unbound"
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        fd, probe = tempfile.mkstemp(dir=folder)
        os.close(fd)
        os.unlink(probe)
        return True
    except OSError:
        return False


def _host(url: str) -> str:
    # Browsers and Python can read "@", "\\" or spaces in an address as different hosts, so those never match.
    if any(c in "@\\" or c.isspace() or not c.isprintable() for c in url):
        return ""
    return (urlparse(url).hostname or "").lower()


def _is_unbound_url(url: str) -> bool:
    host = _host(url)
    return urlparse(url).scheme == "https" and (host == "getunbound.ai" or host.endswith(".getunbound.ai"))


def _is_this_machine(url: str) -> bool:
    return _host(url) in ("localhost", "127.0.0.1", "::1")


def _confirm_custom_domain(args, frontend_url: str, backend_url: str, gateway_url: str) -> bool:
    # A custom domain sends every tool call to that gateway, so a person confirms it, not the agent.
    if not (args.backend_url and args.gateway_url):
        print("Not signing in: a custom console also needs --backend-url and --gateway-url for that deployment.")
        return False
    if not all(_is_this_machine(url) for url in (frontend_url, backend_url, gateway_url) if not _is_unbound_url(url)):
        print("Not signing in: --allow-custom-domain only allows addresses on this machine (localhost).")
        return False
    if not sys.stdin.isatty():
        print("Not signing in: run this yourself in a terminal to use addresses outside getunbound.ai.")
        return False
    print(f"Console: {frontend_url}\nBackend: {backend_url}\nGateway: {gateway_url}\n"
          "Every command, file edit and MCP call will be checked by this gateway.")
    if input('Type "yes" to sign in to these addresses: ').strip().lower() != "yes":
        print("Not signing in.")
        return False
    return True


def main() -> int:
    # The agent runs this in the background with stdout on a pipe; flush each line so the sign-in link shows at once.
    sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", default="gateway.getunbound.ai")
    parser.add_argument("--backend-url")
    parser.add_argument("--gateway-url")
    parser.add_argument("--allow-custom-domain", action="store_true",
                        help="Allow addresses on this machine (localhost), such as a local console")
    args = parser.parse_args()

    setup = _load_setup()
    frontend_url = setup.normalize_url(args.domain)
    backend_url = setup.normalize_url(args.backend_url or "https://backend.getunbound.ai")
    gateway_url = setup.normalize_url(args.gateway_url or "https://api.getunbound.ai")
    outside = [url for url in (frontend_url, backend_url, gateway_url) if not _is_unbound_url(url)]
    if outside and not args.allow_custom_domain:
        print(f"Not signing in: only https getunbound.ai addresses are allowed, not {', '.join(outside)}.")
        return 1
    if outside and not _confirm_custom_domain(args, frontend_url, backend_url, gateway_url):
        return 1

    if not _can_write_unbound_dir():
        print("Not signing in: this command can't write ~/.unbound, so the sign-in couldn't be saved. "
              "Run it again outside the terminal sandbox.")
        return 1

    response = setup.run_callback_server(frontend_url)
    query = (response or {}).get("query") or {}
    api_key = query.get("api_key")
    if not api_key:
        print(f"Sign-in failed: {query.get('error', 'no key came back')[:200]}")
        return 1

    urls = {"base_url": backend_url, "gateway_url": gateway_url, "frontend_url": frontend_url}
    if not setup.write_unbound_config(api_key, urls=urls):
        print("Could not write ~/.unbound/config.json")
        return 1
    setup.notify_setup_complete(api_key, "antigravity", backend_url=backend_url,
                                serial_number=setup.get_device_identifier(),
                                hook_hash=setup.hook_script_hash(VENDOR / "unbound.py"), install_mode="user")
    print("Signed in to Unbound. Unbound's checks start with the next tool call.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
