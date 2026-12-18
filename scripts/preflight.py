"""Preflight: check the harness, endpoints and models before benchmarking.

Read-only, apart from one 1-token request per model (skipped with --quick).
Usage (venv python, -I):  preflight.py [--json] [--quick] [target]
Text mode exits 1 if any check fails; --json mode always exits 0 (for MCP).
"""
import contextlib, io, json, os, pathlib, shutil, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cfg as C  # noqa: E402

ARGS = [a for a in sys.argv[1:]]
AS_JSON = "--json" in ARGS
QUICK = "--quick" in ARGS
POS = [a for a in ARGS if not a.startswith("--")]
ONLY = POS[0] if POS else ""
checks = []


def add(check, status, detail, hint=None, **where):
    checks.append({"check": check, **where, "status": status, "detail": detail, **({"hint": hint} if hint else {})})


def http(url, key=None, body=None, timeout=10):
    """Return (status, json_or_None, elapsed_ms, error_text)."""
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method="POST" if body else "GET")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            ms = round((time.monotonic() - t0) * 1000)
            try:
                return r.status, json.loads(data), ms, None
            except ValueError:
                return r.status, None, ms, "response is not JSON"
    except urllib.error.HTTPError as e:
        return e.code, None, round((time.monotonic() - t0) * 1000), e.read()[:200].decode("utf-8", "replace")
    except Exception as e:  # connection refused, DNS, timeout
        return None, None, round((time.monotonic() - t0) * 1000), str(getattr(e, "reason", e))


# ---------- harness ----------
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        cfg = C.load()
    add("config", "pass", str(C.CONFIG))
except SystemExit:
    reason = (json.loads(buf.getvalue() or "{}") or {}).get("reason", buf.getvalue().strip())
    add("config", "fail", reason, "Fix harness.yaml (or re-run ./quickstart.sh), then check with scripts/cfg.py check.")
    cfg = None

aiperf = C.ROOT / ".venv" / "bin" / "aiperf"
if aiperf.exists():
    try:
        v = subprocess.run([str(aiperf), "--version"], capture_output=True, text=True, timeout=30).stdout.strip().splitlines()
        add("aiperf", "pass", f"AIPerf {v[-1] if v else '?'}")
    except Exception as e:
        add("aiperf", "fail", f"aiperf did not run: {e}", "Re-run ./quickstart.sh to reinstall AIPerf.")
else:
    add("aiperf", "fail", "AIPerf is not installed in .venv", "Run ./quickstart.sh.")

if cfg:
    for key, default in (("data_dir", "./benchmarks"), ("reports_dir", "./reports")):
        p = C.path(cfg, key, default)
        try:
            p.mkdir(parents=True, exist_ok=True)
            probe = p / ".preflight-write-test"
            probe.write_text("ok"); probe.unlink()
            add(key, "pass", f"{p} is writable")
        except Exception as e:
            add(key, "fail", f"{p} is not writable: {e}", f"Fix permissions or change {key} in harness.yaml.")
    bench = C.path(cfg, "data_dir", "./benchmarks")
    free_gb = shutil.disk_usage(bench).free / 1e9
    add("disk", "pass" if free_gb >= 1 else "warn", f"{free_gb:.1f} GB free",
        None if free_gb >= 1 else "Runs need little space, but per-request exports grow with long profiles.")
    lock = bench / ".lock"
    if lock.is_dir():
        pid = (lock / "pid").read_text().strip() if (lock / "pid").exists() else ""
        rid = (lock / "run_id").read_text().strip() if (lock / "run_id").exists() else "?"
        alive = False
        if pid.isdigit():
            try:
                os.kill(int(pid), 0); alive = True
            except OSError:
                alive = False
        if alive:
            add("lock", "warn", f"a benchmark is running now ({rid})", "Wait for it to finish; runs never overlap.")
        else:
            add("lock", "pass", "stale lock from a crashed run; it is cleared automatically on the next run")
    else:
        add("lock", "pass", "no benchmark running")

# ---------- endpoints and models ----------
if cfg:
    targets = cfg["targets"]
    if ONLY and ONLY not in targets:
        add("target", "fail", f"unknown target '{ONLY}'", f"Use one of: {', '.join(targets)}.")
        targets = {}
    elif ONLY:
        targets = {ONLY: targets[ONLY]}
    tok_cls = None
    for tn, t in targets.items():
        url = t["url"].rstrip("/")
        key = None
        kenv = t.get("api_key_env")
        if kenv:
            key = os.environ.get(kenv)
            if key:
                add("api_key", "pass", f"${kenv} is set", target=tn)
            else:
                add("api_key", "fail", f"${kenv} is not set", f"export {kenv}=... in the shell or agent config that starts the MCP server.", target=tn)
        st, data, ms, err = http(url + "/v1/models", key)
        served = None
        if st == 200 and isinstance(data, dict):
            served = {m.get("id") for m in data.get("data", [])}
            add("endpoint", "pass", f"{url}/v1/models answered in {ms} ms ({len(served)} models)", target=tn)
        elif st in (401, 403):
            add("endpoint", "fail", f"{url} refused the request (HTTP {st})", "Check the API key and its variable name (api_key_env).", target=tn)
        elif st:
            add("endpoint", "fail", f"{url}/v1/models returned HTTP {st}: {err}", "Is this an OpenAI-compatible server? The URL must not include /v1.", target=tn)
        else:
            hint = "Start Ollama: 'brew services start ollama' or 'ollama serve'." if ":11434" in url else "Check the URL, that the server is running, and network access."
            add("endpoint", "fail", f"cannot reach {url}: {err}", hint, target=tn)
        for mn, m in (t.get("models") or {}).items():
            where = {"target": tn, "model": mn}
            if served is None:
                add("model", "fail", "not checked: endpoint unreachable", None, **where)
                continue
            if mn in served:
                add("model", "pass", "served by the endpoint", **where)
            else:
                hint = f"ollama pull {mn}" if ":11434" in url else "Check the exact model id in GET /v1/models."
                add("model", "fail", "not in the endpoint's model list", hint, **where)
                continue
            if QUICK:
                continue
            tok = m["tokenizer"]
            try:
                if tok_cls is None:
                    with contextlib.redirect_stderr(io.StringIO()):
                        import transformers
                        transformers.logging.set_verbosity_error()
                        tok_cls = transformers.AutoTokenizer
                t0 = time.monotonic()
                with contextlib.redirect_stderr(io.StringIO()):
                    tok_cls.from_pretrained(tok)
                add("tokenizer", "pass", f"{tok} loads ({round((time.monotonic() - t0) * 1000)} ms)", **where)
            except Exception as e:
                add("tokenizer", "fail", f"{tok} did not load: {str(e).splitlines()[0][:140]}",
                    "Gated or misspelt? Set HF_TOKEN or use an open mirror.", **where)
            et = t.get("endpoint_type", "chat")
            if et == "completions":
                path, body = "/v1/completions", {"model": mn, "prompt": "ping", "max_tokens": 1}
            else:
                path, body = "/v1/chat/completions", {"model": mn, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1}
            if et not in ("chat", "completions"):
                add("request", "warn", f"endpoint_type '{et}' not probed", "Run a smoke benchmark to confirm.", **where)
                continue
            st, data, ms, err = http(url + path, key, body, timeout=120)
            if st == 200 and isinstance(data, dict) and data.get("choices"):
                note = " (likely includes model load time)" if ms > 2000 else ""
                add("request", "pass", f"1-token {et} request answered in {ms} ms{note}", **where)
            else:
                add("request", "fail", f"{path} failed: HTTP {st}: {(err or '')[:140]}",
                    "The model is listed but can't answer. Check server logs and memory.", **where)

# ---------- report ----------
fails = [c for c in checks if c["status"] == "fail"]
warns = [c for c in checks if c["status"] == "warn"]
summary = ("ready to benchmark" if not fails else f"{len(fails)} problem(s) to fix before benchmarking") + \
          (f", {len(warns)} warning(s)" if warns else "") + (" (quick: tokenizer and request checks skipped)" if QUICK else "")
if AS_JSON:
    print(json.dumps({"ok": not fails, "summary": summary, "checks": checks}, indent=1))
    sys.exit(0)

tty = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
col = (lambda c, s: f"\033[{c}m{s}\033[0m") if tty else (lambda c, s: s)
mark = {"pass": col("32", "✔"), "warn": col("33", "▲"), "fail": col("31", "✖")}
print(col("1", "AIPerf harness preflight"))
section = None
for c in checks:
    sec = "Harness" if "target" not in c else f"Target {c['target']}"
    if sec != section:
        print(f"\n{col('1', sec)}"); section = sec
    label = c["check"] + (f" · {c['model']}" if "model" in c else "")
    print(f"  {mark[c['status']]} {label:<28} {c['detail']}")
    if c.get("hint"):
        print(f"    {col('2', '→ ' + c['hint'])}")
print(f"\n{(col('32', '✔ ') if not fails else col('31', '✖ ')) + summary}")
sys.exit(1 if fails else 0)
