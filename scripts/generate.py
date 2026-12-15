"""Main entrypoint for the codex-image skill.

Composes auth.py + api_client.py + codex_route.py + naming.py + sidecar.py.
Requests go to the Images API (`images/generations`, `images/edits`) on the
route Codex itself uses, the same way Codex's built-in image tool calls it.
"""
from __future__ import annotations

import argparse
import base64
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import api_client
import auth as auth_mod
import codex_route
import naming
import redact
import retry as retry_mod
import sidecar

VERSION = "0.4.0"


class CodexCliError(RuntimeError):
    """Raised when the installed Codex CLI version cannot be detected."""


def _codex_image_home() -> Path:
    return Path(os.environ.get("CODEX_IMAGE_HOME") or (Path.home() / ".codex-image"))


def _sidecar_safe_ref(ref: str) -> str:
    """Compress data: URLs for sidecar storage; pass through paths and http(s) URLs."""
    if ref.startswith("data:") and ";base64," in ref:
        prefix, b64 = ref.split(",", 1)
        return f"{prefix},<redacted, len={len(b64)}>"
    return ref


def _maybe_show_banner(summary: dict) -> None:
    """Show first-use account banner once per session (or on workspace change).

    Marker file: $CODEX_IMAGE_HOME/session-banner-shown
    Reset conditions: account_id changed, or marker is older than 6 hours.
    """
    marker = _codex_image_home() / "session-banner-shown"
    now = time.time()
    if marker.exists():
        try:
            data = json.loads(marker.read_text())
            if data.get("account_id") == summary["account_id"]:
                ts = data.get("ts", 0)
                if now - ts < 6 * 3600:
                    return
        except Exception:
            pass
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"account_id": summary["account_id"], "ts": now}))
    print(f"⌘ Codex • {summary['email']} • {summary['plan']}", file=sys.stderr)
    print("  → switch workspace: codex logout && codex login", file=sys.stderr)


def _detect_codex_cli_version() -> str:
    """Run `codex --version` and return its version string.

    Backend gates model access by the `version:` header, so detection failures
    must stop rather than fabricating a possibly stale version.
    """
    import re
    import subprocess
    try:
        out = subprocess.run(
            ["codex", "--version"], capture_output=True, text=True, timeout=5, check=True,
        ).stdout
    except Exception as e:
        raise CodexCliError(
            "Codex CLI is required, but 'codex --version' failed. Install or update "
            "Codex, ensure 'codex' is on PATH, then verify with: codex --version"
        ) from e
    m = re.search(r"\b(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.\-]+)?)\b", out)
    if not m:
        raise CodexCliError(
            "Codex CLI is required, but 'codex --version' returned an unrecognized "
            "version. Update Codex, then verify with: codex --version"
        )
    return m.group(1)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """These API calls never redirect. Refusing keeps the sign-in or provider key
    from following a redirect to another host; the 3xx surfaces as HTTPError."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def post_images(
    *,
    body: dict,
    headers: dict[str, str],
    endpoint: str,
    timeout: int = 300,
) -> dict:
    """POST to the Images API and return the decoded JSON response.

    Uses urllib (stdlib only) to keep dependencies minimal. The ImageGen
    request ID header, when present, is added to the result as `_request_id`.
    """
    data = json.dumps(body).encode()
    req = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            request_id = resp.headers.get("x-codex-imagegen-request-id")
    except urllib.error.HTTPError as e:
        body_text = e.read().decode("utf-8", errors="replace")
        e.body_text = body_text  # type: ignore[attr-defined]
        raise
    try:
        parsed = json.loads(raw)
    except ValueError as e:
        raise api_client.ParseError(f"response was not JSON: {raw[:200]}") from e
    if isinstance(parsed, dict) and request_id:
        parsed["_request_id"] = request_id
    return parsed


def _same_model(requested: str, reported: str) -> bool:
    """True for the same model, or a dated snapshot of it
    (gpt-image-2 -> gpt-image-2-2026-04-21). gpt-image-2-codex is a different model."""
    return reported == requested or re.fullmatch(
        re.escape(requested) + r"-\d{4}-\d{2}-\d{2}", reported) is not None


def _whole_version(version: str) -> str:
    """`0.144.0-alpha.4` -> `0.144.0`, as Codex's `client_version_to_whole` does for catalog lookups."""
    return ".".join(version.split("-")[0].split("+")[0].split(".")[:3])


def fetch_models(
    *, route: codex_route.Route, headers: dict[str, str], cli_version: str, timeout: int = 20,
) -> list[dict]:
    """GET the model list from wherever Codex routes requests."""
    url = (route.url("models", {"client_version": _whole_version(cli_version)})
           if route.kind == "chatgpt" else route.models_url)
    req = urllib.request.Request(url, headers={**headers, "Accept": "application/json"},
                                 method="GET")
    with _OPENER.open(req, timeout=timeout) as resp:
        return api_client.model_ids(json.loads(resp.read().decode("utf-8")))


def resolve_image_model(
    explicit: str | None, *, route: codex_route.Route, headers: dict[str, str],
    cli_version: str,
) -> tuple[str | None, str]:
    """Return (model, source) for the request's `model` field.

    An explicit choice wins. On the ChatGPT route the field is left out, as the
    backend picks the image model itself. A proxy route needs a model to send
    the request to its Images API path, so take the newest `gpt-image-*` model
    the proxy lists. No model is pinned here: models retire.
    """
    if explicit:
        return explicit, "--image-model"
    if route.kind == "chatgpt":
        return None, "chosen by the backend"
    try:
        models = fetch_models(route=route, headers=headers, cli_version=cli_version)
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except (OSError, http.client.HTTPException, ValueError) as e:
        reason = getattr(e, "reason", None) or e
        return None, f"{type(e).__name__}: {redact.redact_text(str(reason))}"
    if model := api_client.newest_image_model(models):
        return model, "newest gpt-image model in the model list"
    return None, "the model list has no gpt-image model"


def _post_with_error_handling(
    *, body: dict, headers: dict[str, str], route: codex_route.Route,
) -> tuple[dict | None, int | None]:
    """POST + retry. Returns (response, None) on success, or (None, exit_code) on terminal error.

    Centralises error reporting so all POST sites (initial call + empty-image
    retry) surface 401/4xx/5xx with a clean redacted message instead of a raw
    traceback.
    """
    endpoint = route.url(api_client.endpoint_path(body))
    try:
        resp = retry_mod.call_with_retries(
            lambda: post_images(body=body, headers=headers, endpoint=endpoint)
        )
        return resp, None
    except api_client.ParseError as e:
        print(f"✗ {redact.redact_text(str(e))}", file=sys.stderr)
        return None, 1
    except urllib.error.HTTPError as e:
        msg = redact.redact_text(getattr(e, "body_text", str(e)))
        print(f"✗ HTTP {e.code}: {msg}", file=sys.stderr)
        if e.code == 401:
            print("→ Run: codex login" if route.kind == "chatgpt" else
                  f"→ Check the key for model_provider '{route.name}' in Codex's config.toml",
                  file=sys.stderr)
        return None, 1
    except urllib.error.URLError as e:
        msg = redact.redact_text(str(e))
        print(f"✗ Network error: {msg}", file=sys.stderr)
        return None, 1
    except TimeoutError as e:
        msg = redact.redact_text(str(e))
        print(f"✗ Request timed out: {msg}", file=sys.stderr)
        return None, 1


# Flags that configured the removed Responses transport. They are still parsed
# so existing invocations keep working, but have no effect.
_DEPRECATED_NOOP_FLAGS = ("orchestrator", "effort")


def parse_args(argv: list[str]) -> argparse.Namespace:
    import validation

    p = argparse.ArgumentParser(
        prog="codex-image",
        description="Generate or edit images through the Images API on the route "
                    "Codex uses (ChatGPT sign-in, a relay, or a proxy).",
    )
    p.add_argument("prompt", help="Text prompt")

    # Request fields
    def _size_type(v: str) -> str:
        try:
            return validation.validate_size(v)
        except validation.SizeError as e:
            raise argparse.ArgumentTypeError(str(e)) from e
    p.add_argument("--size", type=_size_type, default=os.environ.get("CODEX_IMAGE_SIZE"),
                   help="Requested size, sent as `size`. The ChatGPT backend currently picks "
                        "the size from the prompt and ignores this; describe the aspect ratio "
                        "in the prompt instead (for example 'square 1:1').")
    p.add_argument("--quality", default=os.environ.get("CODEX_IMAGE_QUALITY"),
                   choices=["low", "medium", "high", "auto", "xhigh", "max"],
                   help="Requested quality, sent as `quality`. xhigh and max exist only on "
                        "GPT Image 2.5 and 2.6. The ChatGPT backend currently picks quality "
                        "itself and ignores this.")
    p.add_argument("--complexity", default=os.environ.get("CODEX_IMAGE_COMPLEXITY"),
                   choices=["low", "medium", "high"],
                   help="Planning effort before rendering, sent as `complexity` (GPT Image "
                        "2.6). The ChatGPT backend currently ignores it; a proxy in front of "
                        "the public API may apply it.")
    p.add_argument("--image-model", default=os.environ.get("CODEX_IMAGE_MODEL"),
                   help="Image model sent as `model`. Omit it: on ChatGPT the backend picks "
                        "the model; on a proxy the newest gpt-image model it lists is used.")
    p.add_argument("--format", dest="output_format",
                   default=os.environ.get("CODEX_IMAGE_FORMAT", "png"),
                   choices=["png", "jpeg", "webp"],
                   help="File format to save. The backend returns PNG; jpeg and webp are "
                        "converted locally and need Pillow.")

    def _comp(name):
        def _t(v: str) -> int:
            try:
                return validation.validate_compression(int(v), name)
            except (ValueError, TypeError) as e:
                raise argparse.ArgumentTypeError(str(e)) from e
        return _t
    p.add_argument("--quality-jpeg", type=_comp("--quality-jpeg"), default=90)
    p.add_argument("--quality-webp", type=_comp("--quality-webp"), default=80)
    p.add_argument("--moderation", default="auto", choices=["auto", "low"])
    p.add_argument("--background", default="opaque",
                   choices=["opaque", "auto", "transparent"],
                   help="Sent as `background`. 'transparent' equals --transparent.")
    p.add_argument("--transparent", action="store_true",
                   help="Produce a real alpha channel (native by default)")
    p.add_argument("--transparent-mode", default=None, choices=["native", "chroma"],
                   help="native (default): background=transparent plus one prompt sentence; no Pillow needed. "
                        "chroma: flat key plate + local removal (needs Pillow).")
    p.add_argument("--key-color", default="auto",
                   help="auto or hex like #00ff00 (chroma mode only)")
    p.add_argument("--bg-tool", default=None,
                   choices=["auto", "chroma", "adobe", "none"],
                   help="Chroma-mode post-process strategy; passing it implies "
                        "--transparent-mode chroma (the calling agent orchestrates "
                        "adobe/auto via SKILL.md)")
    p.add_argument("--edge-contract", type=int, default=None, metavar="PX",
                   help="Chroma removal: shrink the alpha edge by N px to kill key-color fringe (0-16)")
    p.add_argument("--edge-feather", type=float, default=None, metavar="RADIUS",
                   help="Chroma removal: soften the alpha edge; for stair-stepped edges on matte subjects (0-64)")

    # Deprecated: the Responses transport is gone, so there is no chat model.
    p.add_argument("--orchestrator", default=None, help=argparse.SUPPRESS)
    p.add_argument("--effort", default=None, help=argparse.SUPPRESS)

    # I/O
    p.add_argument("--out", default=None)
    p.add_argument("--out-dir", default=os.environ.get("CODEX_IMAGE_OUT_DIR", "./generated_images"))
    p.add_argument("--input", action="append", default=[],
                   help="Reference image (path/URL/data: URL). Repeatable, max 16 (skill reference cap).")
    p.add_argument("--from-last", action="store_true",
                   help="Prepend ~/.codex-image/last.json image as a reference")
    p.add_argument("--no-meta", action="store_true")

    # Diagnostics
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--whoami", action="store_true",
                   help="Print account info and exit (no generation)")

    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])

    for flag in _DEPRECATED_NOOP_FLAGS:
        if getattr(args, flag) is not None:
            print(f"⚠ --{flag} is deprecated and ignored: images are generated through the "
                  "Images API, which has no chat model.", file=sys.stderr)

    # --background transparent is the same request as --transparent (native).
    if args.background == "transparent" and not args.transparent_mode:
        args.transparent = True

    # --transparent-mode and --bg-tool are only meaningful alongside --transparent.
    # Treat either as opting in, so they can never be silently inert (which used
    # to spend a generation and return an opaque image with no warning).
    is_transparent = bool(args.transparent or args.transparent_mode or args.bg_tool)

    # Resolve the transparency path. Explicit --transparent-mode wins; an
    # explicit --bg-tool opts into the chroma path (back-compat for invocations
    # written before native transparency existed); else native.
    if args.transparent_mode:
        transparent_mode = args.transparent_mode
    elif args.bg_tool is not None:
        transparent_mode = "chroma"
    else:
        transparent_mode = "native"
    bg_tool = args.bg_tool or "auto"

    # Reject impossible combos BEFORE auth/POST so users don't burn credits.
    if is_transparent and args.output_format == "jpeg":
        print("✗ --transparent + --format jpeg: JPEG does not support alpha. "
              "Use --format png or --format webp.", file=sys.stderr)
        return 1

    if args.background == "transparent" and transparent_mode == "chroma":
        print("✗ --background transparent asks for native alpha, but --transparent-mode "
              "chroma asks for a key plate. Pick one.", file=sys.stderr)
        return 1

    if is_transparent and transparent_mode == "chroma" and bg_tool == "adobe":
        print("✗ --bg-tool=adobe must be resolved by the calling agent via MCP before "
              "invoking this script. Use --bg-tool=none here (to keep the key plate) "
              "or --bg-tool=chroma, then apply the Adobe removal yourself. "
              "See SKILL.md's fallback ladder.", file=sys.stderr)
        return 2

    # 1. Route and auth: go wherever Codex's config sends Codex.
    try:
        codex_config = codex_route.effective_config()
        route = codex_route.resolve_route(codex_config)
    except codex_route.RouteError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 2

    if route.kind == "provider":
        if args.whoami:
            print("⌘ Codex route")
            print(f"  model_provider: {route.name}")
            print(f"  base_url:       {route.base_url}")
            return 0
        af = None
    else:
        auth_path = auth_mod.discover_auth_file()
        if auth_path is None:
            print("✗ Codex CLI not signed in. Run: codex login", file=sys.stderr)
            return 2
        try:
            af = auth_mod.load_auth(auth_path)
        except auth_mod.AuthError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 2

    summary = auth_mod.summarize_account(af) if af else None

    if args.whoami:
        print("⌘ ChatGPT account info")
        print(f"  email:        {summary['email']}")
        print(f"  plan:         {summary['plan']}")
        print(f"  organization: {summary['organization_id'] or '(personal)'}")
        print(f"  account_id:   {summary['account_id']}")
        print(f"  auth file:    {summary['auth_file']}")
        if exp := summary.get("exp"):
            ts = datetime.fromtimestamp(exp, tz=timezone.utc)
            print(f"  token expiry: {ts.strftime('%Y-%m-%d %H:%M UTC')}")
        return 0

    if summary:
        _maybe_show_banner(summary)

    # 2. Build request
    import input_refs

    refs: list[str] = []
    if args.from_last:
        last_path = _codex_image_home() / "last.json"
        last = sidecar.load_last(last_path)
        if last is None:
            print("✗ --from-last: no last image (run a generation first, "
                  "or the saved pointer references a missing file)", file=sys.stderr)
            return 1
        refs.append(last["image_path"])

    for raw in args.input:
        refs.append(raw)

    # De-duplicate by canonical absolute path (or as-is for data: / http:)
    seen: set[str] = set()
    unique_refs: list[str] = []
    unique_originals: list[str] = []  # parallel list of user-supplied refs for sidecar
    for r in refs:
        key = str(Path(r).resolve()) if not r.startswith(("data:", "http")) else r
        if key in seen:
            continue
        seen.add(key)
        unique_refs.append(r)
        unique_originals.append(r)

    if len(unique_refs) > 16:
        print(f"✗ --input/--from-last combined would send {len(unique_refs)} references; "
              f"max is 16 (skill reference cap). Drop some references.", file=sys.stderr)
        return 1

    resolved: list[str] = []
    for raw in unique_refs:
        try:
            resolved.append(input_refs.resolve_to_data_url(raw))
        except input_refs.InputRefError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 1

    import subprocess

    import transparency

    effective_prompt = args.prompt
    effective_background = "auto" if args.background == "auto" else "opaque"

    if is_transparent and transparent_mode == "chroma" and bg_tool in ("auto", "chroma"):
        try:
            transparency.require_pillow_or_die("--transparent-mode chroma")
        except transparency.ChromaKeyError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 2

    if args.output_format in ("webp", "jpeg"):
        try:
            transparency.require_pillow_or_die(f"--format {args.output_format}")
        except transparency.ChromaKeyError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 2

    if is_transparent and transparent_mode == "native":
        # Both halves are needed: the parameter alone returns an almost uniform
        # alpha channel; the prompt sentence is what clears the background.
        effective_background = "transparent"
        effective_prompt = transparency.apply_native_transparency_suffix(args.prompt)
    elif is_transparent:
        key = (args.key_color if args.key_color != "auto"
               else transparency.pick_key_color(args.prompt))
        if msg := transparency.warn_subject_key_conflict(args.prompt, key):
            print(f"⚠ {msg}", file=sys.stderr)
        print("⚠ transparent-mode chroma: key plate + local removal, "
              "not the model's own alpha", file=sys.stderr)
        effective_prompt = transparency.apply_chroma_key_suffix(args.prompt, key)
        effective_background = "opaque"

    if route.kind == "chatgpt":
        try:
            cli_version = _detect_codex_cli_version()
        except CodexCliError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 2
        headers = api_client.build_headers(
            access_token=af.access_token,
            account_id=af.account_id,
            codex_cli_version=cli_version,
        )
    else:
        cli_version = ""
        headers = codex_route.provider_headers(route)
    image_model, model_source = resolve_image_model(
        args.image_model, route=route, headers=headers, cli_version=cli_version)
    if image_model is None and route.kind == "provider":
        print(f"✗ Could not pick an image model for model_provider '{route.name}': the model "
              f"list request to {route.base_url} failed or listed none ({model_source}).",
              file=sys.stderr)
        if model_source == "HTTP 401":
            print(f"→ Check the key for model_provider '{route.name}' in Codex's config.toml",
                  file=sys.stderr)
        else:
            print("→ Pass --image-model <model>, for example one your proxy lists under "
                  "/models.", file=sys.stderr)
        return 1
    if args.verbose:
        print(f"  route            = {route.name} ({route.base_url})", file=sys.stderr)
        print(f"  image_model      = {image_model or '(not sent)'} ({model_source})",
              file=sys.stderr)

    body = api_client.build_body(
        prompt=effective_prompt,
        background=effective_background,
        size=args.size,
        quality=args.quality,
        complexity=args.complexity,
        moderation=args.moderation,
        model=image_model,
        input_images=resolved or None,
    )

    # 3. POST + parse
    started = time.monotonic()
    resp, exit_code = _post_with_error_handling(body=body, headers=headers, route=route)
    if resp is None:
        return exit_code or 1

    try:
        b64, meta = api_client.extract_image(resp)
    except api_client.ParseError as first_err:
        if "no image" not in str(first_err):
            print(f"✗ {redact.redact_text(str(first_err))}", file=sys.stderr)
            return 1
        if resolved:
            print("✗ Edit produced no image; re-run the edit to try again.", file=sys.stderr)
            return 1
        print("⚠ first call returned no image; retrying once…", file=sys.stderr)
        resp, exit_code = _post_with_error_handling(body=body, headers=headers, route=route)
        if resp is None:
            return exit_code or 1
        try:
            b64, meta = api_client.extract_image(resp)
        except api_client.ParseError as e:
            print(f"✗ {redact.redact_text(str(e))}", file=sys.stderr)
            return 1
    request_id = resp.get("_request_id")

    for asked, got, label in ((args.size, meta.get("resolved_size"), "size"),
                              (args.quality, meta.get("resolved_quality"), "quality")):
        if asked and asked != "auto" and got and asked != got:
            print(f"⚠ Requested {label} {asked}; the backend returned {got}. "
                  f"It picks the {label} from the prompt.", file=sys.stderr)
    used_model = meta.get("image_model")
    if args.image_model and used_model and not _same_model(args.image_model, used_model):
        print(f"⚠ Requested image model {args.image_model}; the backend used {used_model}.",
              file=sys.stderr)

    if args.verbose:
        # meta values are server-derived; redact before printing (spec: token-safe diagnostics)
        print(f"  generation_id    = {meta.get('generation_id')}", file=sys.stderr)
        print(f"  image_model      = {meta.get('image_model') or '(not reported)'}", file=sys.stderr)
        print(f"  request_id       = {request_id}", file=sys.stderr)
        print(f"  resolved_size    = {meta.get('resolved_size')}", file=sys.stderr)
        print(f"  resolved_quality = {meta.get('resolved_quality')}", file=sys.stderr)
        if rp := meta.get("revised_prompt"):
            rp = redact.redact_text(rp)
            print(f"  revised_prompt   = {rp[:120]}{'…' if len(rp) > 120 else ''}", file=sys.stderr)
        if usage := meta.get("usage"):
            print(f"  usage            = {redact.redact_text(str(usage))}", file=sys.stderr)

    # 4. Save
    fname = naming.output_filename(args.prompt, args.output_format)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = naming.resolve_collision(out_dir / fname)
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
    import postprocess
    raw = base64.b64decode(b64)

    if is_transparent and transparent_mode == "chroma":
        # Resolve --bg-tool. The calling agent normally resolves auto/adobe upstream;
        # if we see auto here, fall through to chroma. adobe direct = error.
        # adobe is rejected in preflight, before the paid POST.
        effective_bg = "chroma" if bg_tool == "auto" else bg_tool

        # Stage to a temporary PNG so the chroma script gets PNG input.
        stage_path = target.with_suffix(".stage.png")
        stage_path.write_bytes(raw)

        if effective_bg == "chroma":
            script = Path(__file__).parent / "remove_chroma_key.py"
            cmd = [
                sys.executable, str(script),
                "--input", str(stage_path),
                "--out", str(stage_path),
                "--auto-key", "border",
                "--soft-matte",
                "--transparent-threshold", "12",
                "--opaque-threshold", "220",
                "--despill",
                "--force",
            ]
            if args.edge_contract is not None:
                cmd += ["--edge-contract", str(args.edge_contract)]
            if args.edge_feather is not None:
                cmd += ["--edge-feather", str(args.edge_feather)]
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as e:
                print(f"⚠ chroma-key removal failed: {e.stderr}", file=sys.stderr)
                stage_path.unlink(missing_ok=True)
                return 1
        # effective_bg == "none": leave the chroma-keyed PNG as-is.

        # Convert (or move) to the final format/path.
        if args.output_format == "png":
            stage_path.replace(target)
        elif args.output_format == "webp":
            try:
                postprocess.save_image(
                    raw_bytes=stage_path.read_bytes(),
                    target_path=target,
                    format="webp",
                    webp_quality=args.quality_webp,
                )
            except postprocess.PostprocessError as e:
                print(f"✗ {e}", file=sys.stderr)
                stage_path.unlink(missing_ok=True)
                return 1
            stage_path.unlink(missing_ok=True)
    else:
        # Native transparency and ordinary generation both save the returned
        # bytes; postprocess converts the PNG for jpeg and webp.
        try:
            postprocess.save_image(
                raw_bytes=raw,
                target_path=target,
                format=args.output_format,
                webp_quality=args.quality_webp,
                jpeg_quality=args.quality_jpeg,
            )
        except postprocess.PostprocessError as e:
            print(f"✗ {e}", file=sys.stderr)
            return 1

    if is_transparent and transparent_mode == "native":
        # The model can ignore the request, usually because the prompt describes
        # a backdrop. Warn and keep the image — it is already paid for.
        #
        # Primary signal is the backend's own resolved background, which is free
        # and needs no imaging library; the Pillow check refines it when present.
        resolved_bg = meta.get("resolved_background")
        summary = transparency.alpha_summary(raw)  # refinement; None without Pillow
        if resolved_bg == "opaque" or (summary is not None and not summary["has_alpha"]):
            print(f"⚠ transparent requested but the backend resolved background="
                  f"{resolved_bg or 'unknown'} and the result carries no usable alpha. "
                  "The prompt may describe a background. Re-run with one targeted "
                  "change, or use --transparent-mode chroma.", file=sys.stderr)
        elif summary is not None and summary["transparent_pct"] == 0.0:
            print("⚠ transparent requested but 0.00% of the result is fully "
                  "transparent; the alpha channel may be unused.", file=sys.stderr)
        elif resolved_bg is None and summary is None:
            print("⚠ could not confirm the result has alpha: the backend reported no "
                  "background mode and Pillow is unavailable for a local check.",
                  file=sys.stderr)

    elapsed = time.monotonic() - started

    # 5. Sidecar
    record = sidecar.GenerationRecord(
        image_path=str(target.absolute()),
        prompt=args.prompt,
        revised_prompt=meta.get("revised_prompt") or "",
        size=args.size or "auto",
        quality=args.quality or "auto",
        format=args.output_format,
        is_transparent=is_transparent,
        input_image=_sidecar_safe_ref(unique_originals[0]) if unique_originals else None,
        response_id=meta.get("generation_id") or request_id or "",
        ts=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        account_id=af.account_id if af else f"provider:{route.name}",
        image_model=meta.get("image_model"),
        requested_image_model=image_model,
        resolved_quality=meta.get("resolved_quality"),
        resolved_background=meta.get("resolved_background"),
        resolved_size=meta.get("resolved_size"),
        usage=meta.get("usage"),
        transparency_mode=transparent_mode if is_transparent else None,
    )
    last_path = _codex_image_home() / "last.json"
    sidecar.write_record(record, last_path,
                         per_image=not args.no_meta, update_last=not args.no_meta)

    print(f"✓ {target}  ({target.stat().st_size} bytes, {elapsed:.1f}s, "
          f"size={meta.get('resolved_size') or 'unknown'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
