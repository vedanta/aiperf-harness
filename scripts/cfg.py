"""Read and validate harness.yaml for the shell scripts.

Usage (run with the venv python, -I):
  cfg.py path data_dir|reports_dir      print a resolved absolute path
  cfg.py run-env <profile> <conc> <model> [target]
                                        validate a run request; print shell assignments
  cfg.py models                         JSON: policy, then one line per approved model with availability
  cfg.py policy                         JSON policy
  cfg.py url [target]                   endpoint URL (default target if omitted)
  cfg.py check                          validate the whole file
"""
import json, os, pathlib, re, shlex, sys, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = pathlib.Path(os.environ.get("AIPERF_HARNESS_CONFIG") or ROOT / "harness.yaml").expanduser().resolve()
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")


def die(msg, code=2):
    print(json.dumps({"outcome": "rejected", "reason": msg}))
    sys.exit(code)


def load():
    import yaml
    try:
        cfg = yaml.safe_load(CONFIG.read_text()) or {}
    except FileNotFoundError:
        die(f"config not found: {CONFIG}", 1)
    except yaml.YAMLError as e:
        die(f"config is not valid YAML: {e}", 1)
    errs = []
    targets = cfg.get("targets") or {}
    if not targets: errs.append("targets: at least one target is required")
    for tn, t in targets.items():
        if not NAME.match(str(tn)): errs.append(f"targets.{tn}: bad name")
        if not str((t or {}).get("url", "")).startswith(("http://", "https://")): errs.append(f"targets.{tn}.url must be http(s)")
        for mn, m in ((t or {}).get("models") or {}).items():
            if not NAME.match(str(mn)): errs.append(f"targets.{tn}.models.{mn}: bad name")
            if not (m or {}).get("tokenizer"): errs.append(f"targets.{tn}.models.{mn}.tokenizer is required")
    if cfg.get("default_target") not in targets: errs.append("default_target must name a target")
    for pn, p in (cfg.get("profiles") or {}).items():
        for k in ("isl", "osl", "requests", "warmup_requests", "max_runtime_sec"):
            if not isinstance((p or {}).get(k), int) or p[k] < 0: errs.append(f"profiles.{pn}.{k} must be a non-negative integer")
    if not cfg.get("profiles"): errs.append("profiles: at least one profile is required")
    pol = cfg.get("policy") or {}
    lv = pol.get("concurrency_levels")
    if not (isinstance(lv, list) and lv and all(isinstance(c, int) and 1 <= c <= 1024 for c in lv)):
        errs.append("policy.concurrency_levels must be a list of integers 1-1024")
    for k in ("ttft_p95_limit_ms", "stop_ttft_p95_ms"):
        if not isinstance(pol.get(k), (int, float)): errs.append(f"policy.{k} must be a number")
    if errs: die("invalid config: " + "; ".join(errs), 1)
    return cfg


def path(cfg, key, default):
    env = {"data_dir": "AIPERF_HARNESS_DATA_DIR", "reports_dir": "AIPERF_HARNESS_REPORTS_DIR"}[key]
    p = pathlib.Path(os.path.expandvars(os.environ.get(env) or cfg.get(key) or default)).expanduser()
    return (p if p.is_absolute() else CONFIG.parent / p).resolve()


def available(url, key_env=None):
    req = urllib.request.Request(url.rstrip("/") + "/v1/models")
    if key_env and os.environ.get(key_env):
        req.add_header("Authorization", f"Bearer {os.environ[key_env]}")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return {m.get("id") for m in json.load(r).get("data", [])}
    except Exception:
        return None


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "check"
    cfg = load()
    if cmd == "check":
        print(json.dumps({"config": str(CONFIG), "data_dir": str(path(cfg, "data_dir", "./benchmarks")),
                          "reports_dir": str(path(cfg, "reports_dir", "./reports")), "ok": True}))
    elif cmd == "path":
        print(path(cfg, argv[2], {"data_dir": "./benchmarks", "reports_dir": "./reports"}[argv[2]]))
    elif cmd == "url":
        tn = argv[2] if len(argv) > 2 and argv[2] else cfg["default_target"]
        if tn not in cfg["targets"]: die(f"unknown target '{tn}'")
        print(cfg["targets"][tn]["url"])
    elif cmd == "policy":
        print(json.dumps({**cfg["policy"], "profiles": cfg["profiles"]}))
    elif cmd == "models":
        print(json.dumps({"policy": cfg["policy"], "profiles": sorted(cfg["profiles"]), "default_target": cfg["default_target"]}))
        for tn, t in cfg["targets"].items():
            ids = available(t["url"], t.get("api_key_env"))
            for mn in (t.get("models") or {}):
                print(json.dumps({"target": tn, "model": mn,
                                  "available": None if ids is None else mn in ids,
                                  **({"note": "endpoint not reachable"} if ids is None else {})}))
    elif cmd == "run-env":
        prof, conc, model = argv[2], argv[3], argv[4]
        tn = argv[5] if len(argv) > 5 and argv[5] else cfg["default_target"]
        if tn not in cfg["targets"]: die(f"unknown target '{tn}'")
        t = cfg["targets"][tn]
        if prof not in cfg["profiles"]: die(f"unknown profile '{prof}'")
        try: c = int(float(conc))
        except ValueError: die("concurrency must be a number")
        if c != float(conc) or c not in cfg["policy"]["concurrency_levels"]:
            die(f"concurrency not allowed; use one of {cfg['policy']['concurrency_levels']}")
        models = t.get("models") or {}
        if model not in models: die(f"model '{model}' is not approved for target '{tn}'")
        p = cfg["profiles"][prof]
        key_env = t.get("api_key_env")
        out = {
            "TARGET": tn, "URL": t["url"], "ENDPOINT_TYPE": t.get("endpoint_type", "chat"),
            "STREAMING": "1" if t.get("streaming", True) else "0",
            "SEND_MAX_TOKENS": "1" if t.get("send_max_tokens") else "0",
            "API_KEY_ENV": key_env or "",
            "MODEL": model, "TOKENIZER": models[model]["tokenizer"], "PROFILE": prof, "CONC": str(c),
            "ISL": p["isl"], "OSL": p["osl"], "REQUEST_COUNT": p["requests"],
            "WARMUP_REQUESTS": p["warmup_requests"], "MAX_RUNTIME_SEC": p["max_runtime_sec"],
            "PROFILE_JSON": json.dumps(p, sort_keys=True),
            "BENCH": str(path(cfg, "data_dir", "./benchmarks")), "CONFIG": str(CONFIG),
        }
        for k, v in out.items():
            print(f"{k}={shlex.quote(str(v))}")
    else:
        die(f"unknown command {cmd}", 1)


if __name__ == "__main__":
    main(sys.argv)
