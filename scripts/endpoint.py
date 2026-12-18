"""Inspect endpoints: every model the server offers, with details, and how it maps to harness.yaml.

Read-only (GET requests, plus Ollama's /api/show). Works with any OpenAI-compatible
server; Ollama servers also report version, loaded models and per-model details.
Usage (venv python, -I):  endpoint.py [--json] [target]
"""
import contextlib, io, json, os, pathlib, sys, time, urllib.error, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cfg as C  # noqa: E402

AS_JSON = "--json" in sys.argv[1:]
POS = [a for a in sys.argv[1:] if not a.startswith("--") and a]
ONLY = POS[0] if POS else ""


def req(url, key=None, body=None, timeout=8):
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                               method="POST" if body else "GET", headers={"Content-Type": "application/json"})
    if key:
        r.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b"null"), round((time.monotonic() - t0) * 1000), None
    except urllib.error.HTTPError as e:
        return e.code, None, None, f"HTTP {e.code}"
    except Exception as e:
        return None, None, None, str(getattr(e, "reason", e))


def gb(n):
    return round(n / 1e9, 2) if isinstance(n, (int, float)) else None


buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        cfg = C.load()
except SystemExit:
    print(buf.getvalue().strip() or json.dumps({"outcome": "rejected", "reason": "config error"}))
    sys.exit(0)

targets = cfg["targets"]
if ONLY:
    if ONLY not in targets:
        print(json.dumps({"outcome": "rejected", "reason": f"unknown target '{ONLY}'; use one of {sorted(targets)}"}))
        sys.exit(0)
    targets = {ONLY: targets[ONLY]}

result = []
for tn, t in targets.items():
    url = t["url"].rstrip("/")
    kenv = t.get("api_key_env")
    key = os.environ.get(kenv) if kenv else None
    configured = t.get("models") or {}
    entry = {"target": tn, "url": url, "endpoint_type": t.get("endpoint_type", "chat"),
             "default": tn == cfg["default_target"]}
    if kenv:
        entry["api_key_env"] = kenv
        entry["api_key_set"] = bool(key)
    st, data, ms, err = req(url + "/v1/models", key)
    if st != 200 or not isinstance(data, dict):
        entry.update(reachable=False, error=err or f"HTTP {st}",
                     configured_models=[{"model": m, "tokenizer": v["tokenizer"]} for m, v in configured.items()])
        result.append(entry)
        continue
    entry.update(reachable=True, latency_ms=ms)
    models = {}
    for m in data.get("data", []):
        mid = m.get("id")
        info = {"model": mid, "configured": mid in configured}
        if mid in configured:
            info["tokenizer"] = configured[mid]["tokenizer"]
        for k in ("owned_by", "max_model_len", "root"):
            if m.get(k) not in (None, "", mid):
                info[k] = m[k]
        models[mid] = info

    # Ollama extras
    vst, ver, _, _ = req(url + "/api/version", key, timeout=4)
    if vst == 200 and isinstance(ver, dict) and "version" in ver:
        entry["server"] = f"Ollama {ver['version']}"
        _, tags, _, _ = req(url + "/api/tags", key)
        for m in (tags or {}).get("models", []):
            i = models.setdefault(m["name"], {"model": m["name"], "configured": m["name"] in configured})
            d = m.get("details") or {}
            i.update(size_gb=gb(m.get("size")), parameters=d.get("parameter_size"),
                     quantization=d.get("quantization_level"), family=d.get("family"))
        _, ps, _, _ = req(url + "/api/ps", key)
        for m in (ps or {}).get("models", []):
            if m["name"] in models:
                models[m["name"]].update(loaded=True, memory_gb=gb(m.get("size")), vram_gb=gb(m.get("size_vram")),
                                         unloads_at=m.get("expires_at"))
        for mid, i in models.items():
            i.setdefault("loaded", False)
            sst, show, _, _ = req(url + "/api/show", key, {"model": mid})
            if sst == 200 and isinstance(show, dict):
                ctx = [v for k, v in (show.get("model_info") or {}).items() if k.endswith(".context_length")]
                if ctx:
                    i["context_length"] = ctx[0]
                if show.get("capabilities"):
                    i["capabilities"] = show["capabilities"]
    else:
        entry["server"] = "OpenAI-compatible"

    entry["models"] = sorted(models.values(), key=lambda i: (not i["configured"], i["model"]))
    missing = [m for m in configured if m not in models]
    entry["configured_not_served"] = missing
    entry["summary"] = (f"{len(models)} served, {sum(i['configured'] for i in models.values())} configured"
                        + (f", {len(missing)} configured but not served" if missing else "")
                        + (f", {sum(1 for i in models.values() if i.get('loaded'))} loaded in memory" if "Ollama" in entry["server"] else ""))
    result.append(entry)

if AS_JSON:
    print(json.dumps({"targets": result}, indent=1))
    sys.exit(0)

tty = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
col = (lambda c, s: f"\033[{c}m{s}\033[0m") if tty else (lambda c, s: s)
for e in result:
    head = f"{e['target']}{' (default)' if e['default'] else ''}  {e['url']}"
    print(col("1", head))
    if not e["reachable"]:
        print(f"  {col('31', '✖ not reachable:')} {e['error']}")
        for m in e["configured_models"]:
            print(f"    configured: {m['model']}  ({m['tokenizer']})")
        print()
        continue
    key_note = ""
    if "api_key_env" in e:
        key_note = f" · key ${e['api_key_env']} {'set' if e['api_key_set'] else col('31', 'NOT SET')}"
    print(f"  {e['server']} · {e['endpoint_type']} · answered in {e['latency_ms']} ms{key_note}")
    print(f"  {e['summary']}\n")
    rows = [(" ", "MODEL", "PARAMS", "QUANT", "SIZE", "CONTEXT", "LOADED", "TOKENIZER")]
    for i in e["models"]:
        rows.append((col("32", "●") if i["configured"] else "○", i["model"], i.get("parameters") or "-",
                     i.get("quantization") or "-", f"{i['size_gb']} GB" if i.get("size_gb") else "-",
                     str(i.get("context_length") or i.get("max_model_len") or "-"),
                     (f"yes, {i['memory_gb']} GB" if i.get("loaded") else "no") if "loaded" in i else "-",
                     i.get("tokenizer", "not configured")))
    widths = [max(len(r[k]) if k else 1 for r in rows) for k in range(len(rows[0]))]
    for n, r in enumerate(rows):
        line = "  " + "  ".join((r[k] if k == 0 else r[k].ljust(widths[k])) for k in range(len(r)))
        print(col("2", line.rstrip()) if n == 0 else line.rstrip())
    for m in e["configured_not_served"]:
        print(f"  {col('31', '✖')} {m} is in harness.yaml but not served")
    print(f"\n  {col('2', '● configured in harness.yaml (can be benchmarked)   ○ served but not configured')}\n")
