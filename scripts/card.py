"""Model cards: what the server says about a model, public Hugging Face metadata, and its benchmark history.

Read-only, except --save, which writes Markdown cards to <reports_dir>/model-cards/.
Usage (venv python, -I):
  card.py [--json] [--no-hub] [--save] <model> [target]   one card
  card.py [--json] [--no-hub] [--save] --all [target]     a card for every model the endpoint serves
                                                           (and every configured model), all targets if none given
"""
import contextlib, datetime, io, json, os, pathlib, re, statistics, sys, textwrap
import urllib.error, urllib.parse, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cfg as C  # noqa: E402

ARGS = sys.argv[1:]
AS_JSON, NO_HUB, SAVE, ALL = ("--json" in ARGS, "--no-hub" in ARGS, "--save" in ARGS, "--all" in ARGS)
POS = [a for a in ARGS if not a.startswith("--") and a]
HUB_NOTE = "metadata of the tokenizer repo, usually the original model, not the exact build being served"


def reject(msg):
    print(json.dumps({"outcome": "rejected", "reason": msg}))
    sys.exit(0)


def get(url, key=None, body=None, timeout=8):
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                               method="POST" if body else "GET", headers={"Content-Type": "application/json"})
    if key:
        r.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return None, None


buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        CFG = C.load()
except SystemExit:
    print(buf.getvalue().strip()); sys.exit(0)
BENCH = C.path(CFG, "data_dir", "./benchmarks")
L = CFG["policy"]["ttft_p95_limit_ms"]


# ---------------------------------------------------------------- endpoint access (cached per target)
class Endpoint:
    def __init__(self, tn):
        t = CFG["targets"][tn]
        self.name, self.url = tn, t["url"].rstrip("/")
        kenv = t.get("api_key_env")
        self.key = os.environ.get(kenv) if kenv else None
        self.models = t.get("models") or {}
        st, data = get(self.url + "/v1/models", self.key)
        self.reachable = st == 200 and isinstance(data, dict)
        self.error = None if self.reachable else ("endpoint not reachable" if st is None else f"HTTP {st}")
        self.v1 = {m.get("id"): m for m in (data or {}).get("data", [])} if self.reachable else {}
        vst, ver = get(self.url + "/api/version", self.key, timeout=4)
        self.ollama = vst == 200 and isinstance(ver, dict) and "version" in ver
        self.server = f"Ollama {ver['version']}" if self.ollama else ("OpenAI-compatible" if self.reachable else None)
        self.tags, self.ps = {}, {}
        if self.ollama:
            _, tags = get(self.url + "/api/tags", self.key)
            self.tags = {m["name"]: m for m in (tags or {}).get("models", [])}
            _, ps = get(self.url + "/api/ps", self.key)
            self.ps = {m["name"]: m for m in (ps or {}).get("models", [])}

    def all_models(self):
        return sorted(set(self.v1) | set(self.tags) | set(self.models), key=lambda m: (m not in self.models, m))


ENDPOINTS = {}


def endpoint(tn):
    if tn not in ENDPOINTS:
        ENDPOINTS[tn] = Endpoint(tn)
    return ENDPOINTS[tn]


# ---------------------------------------------------------------- build one card
def build(model, tn, hub=True):
    ep = endpoint(tn)
    mcfg = ep.models.get(model)
    card = {"model": model, "target": tn, "url": ep.url, "configured": bool(mcfg),
            "tokenizer": mcfg["tokenizer"] if mcfg else None}
    srv = {"served": (model in ep.v1 or model in ep.tags) if ep.reachable else None}
    if not ep.reachable:
        srv["error"] = ep.error
    if ep.server:
        srv["server"] = ep.server
    for k in ("owned_by", "max_model_len", "root"):
        v = (ep.v1.get(model) or {}).get(k)
        if v not in (None, "", model):
            srv[k] = v
    if ep.ollama and srv["served"]:
        sst, show = get(ep.url + "/api/show", ep.key, {"model": model})
        if sst == 200 and isinstance(show, dict):
            d, mi = show.get("details") or {}, show.get("model_info") or {}
            arch = mi.get("general.architecture") or d.get("family")
            pick = lambda suffix: mi.get(f"{arch}.{suffix}") if arch else None  # noqa: E731
            lic = (show.get("license") or "").strip()
            srv.update({k: v for k, v in {
                "architecture": arch, "family": d.get("family"), "parameters": d.get("parameter_size"),
                "parameter_count": mi.get("general.parameter_count"), "quantization": d.get("quantization_level"),
                "format": d.get("format"), "context_length": pick("context_length"), "layers": pick("block_count"),
                "embedding_size": pick("embedding_length"), "attention_heads": pick("attention.head_count"),
                "vocab_size": pick("vocab_size"), "capabilities": show.get("capabilities"),
                "modified": (show.get("modified_at") or "")[:10] or None,
                "license": lic.splitlines()[0][:90] if lic else None,
            }.items() if v not in (None, "", [])})
        if model in ep.tags:
            srv["size_gb"] = round(ep.tags[model].get("size", 0) / 1e9, 2)
        srv["loaded"] = model in ep.ps
        if model in ep.ps:
            srv["memory_gb"] = round(ep.ps[model].get("size", 0) / 1e9, 2)
    card["server"] = srv

    if card["tokenizer"] and hub:
        rid = card["tokenizer"]
        hst, h = get("https://huggingface.co/api/models/" + urllib.parse.quote(rid, safe="/"), timeout=8)
        if hst == 200 and isinstance(h, dict):
            cd = h.get("cardData") or {}
            card["hub"] = {k: v for k, v in {
                "repo": rid, "url": f"https://huggingface.co/{rid}", "license": cd.get("license"),
                "task": h.get("pipeline_tag"), "base_model": cd.get("base_model"), "languages": cd.get("language"),
                "downloads": h.get("downloads"), "likes": h.get("likes"), "gated": h.get("gated") or None,
                "updated": (h.get("lastModified") or "")[:10] or None, "note": HUB_NOTE,
            }.items() if v not in (None, "", [])}
        else:
            card["hub"] = {"repo": rid, "error": "not reachable" if hst is None else f"HTTP {hst}"}

    ctx = srv.get("context_length") or srv.get("max_model_len")
    card["profiles"] = [{"profile": pn, "isl": p["isl"], "osl": p["osl"],
                         "fits_context": None if not ctx else p["isl"] + p["osl"] <= ctx}
                        for pn, p in CFG["profiles"].items()]
    card["benchmarks"] = history(model, tn)
    if not mcfg:
        card["note"] = "Not in harness.yaml, so it can't be benchmarked yet. Add it with a tokenizer to enable runs."
    elif srv["served"] is False:
        card["note"] = "Configured but not served by the endpoint" + (f": ollama pull {model}" if ep.ollama else ".")
    return card


def history(model, tn):
    runs, excluded = [], {"not completed": 0, "output length ignored": 0, "older profile settings": 0}
    for rj in sorted(BENCH.glob("*/run.json")):
        try:
            r = json.loads(rj.read_text())
        except ValueError:
            continue
        if r.get("model") != model or (r.get("target_alias") or tn) != tn:
            continue
        d = rj.parent
        if not (d / "COMPLETED").exists():
            excluded["not completed"] += 1; continue
        cur = CFG["profiles"].get(r.get("profile"))
        if cur is not None and r.get("profile_settings") and r["profile_settings"] != cur:
            excluded["older profile settings"] += 1; continue
        try:
            a = json.loads((d / "profile_export_aiperf.json").read_text())
        except (OSError, ValueError):
            excluded["not completed"] += 1; continue
        g = lambda k, s="avg": (a.get(k) or {}).get(s)  # noqa: E731
        osl_avg, osl_want = g("output_sequence_length"), (r.get("profile_settings") or {}).get("osl")
        if osl_avg and osl_want and osl_avg > 1.5 * osl_want:
            excluded["output length ignored"] += 1; continue
        runs.append({"run_id": r["run_id"], "profile": r.get("profile"), "concurrency": r.get("concurrency"),
                     "started": r.get("started"), "ttft_p95_ms": g("time_to_first_token", "p95"),
                     "itl_p95_ms": g("inter_token_latency", "p95"), "tok_s": g("output_token_throughput"),
                     "error_pct": g("request_error_rate") or 0})
    groups = {}
    for r in runs:
        groups.setdefault((r["profile"], r["concurrency"]), []).append(r)
    med = lambda xs: round(statistics.median(xs), 1) if xs else None  # noqa: E731
    points = []
    for (pn, c), rs in sorted(groups.items()):
        tt = [x["ttft_p95_ms"] for x in rs if x["ttft_p95_ms"] is not None]
        tp = [x["tok_s"] for x in rs if x["tok_s"] is not None]
        mt = med(tt)
        points.append({"profile": pn, "concurrency": c, "runs": len(rs), "ttft_p95_ms_median": mt,
                       "ttft_p95_ms_range": [round(min(tt)), round(max(tt))] if len(tt) > 1 else None,
                       "tok_s_median": med(tp), "itl_p95_ms_median": med([x["itl_p95_ms"] for x in rs if x["itl_p95_ms"]]),
                       "passed": sum(1 for x in rs if x["error_pct"] == 0 and (x["ttft_p95_ms"] or L) < L),
                       "pass": mt is not None and mt < L and all(x["error_pct"] == 0 for x in rs),
                       "latest_run": max(rs, key=lambda x: x["started"] or "")["run_id"]})
    best = {}
    for p in points:
        if p["pass"] and (p["profile"] not in best or (p["tok_s_median"] or 0) > (best[p["profile"]]["tok_s_median"] or 0)):
            best[p["profile"]] = p
    return {"pass_rule": f"0% errors and median TTFT p95 < {L} ms", "runs_used": len(runs),
            "excluded": {k: v for k, v in excluded.items() if v},
            "last_run": max((r["started"] for r in runs if r["started"]), default=None), "points": points,
            "best": {pn: {"concurrency": p["concurrency"], "tok_s_median": p["tok_s_median"],
                          "ttft_p95_ms_median": p["ttft_p95_ms_median"], "runs": p["runs"],
                          "evidence_run": p["latest_run"]} for pn, p in best.items()},
            "evidence_dir": str(BENCH)}


# ---------------------------------------------------------------- facts shared by both renderers
def facts(card):
    s = card["server"]
    ctx = s.get("context_length") or s.get("max_model_len")
    return [(k, v) for k, v in [
        ("Architecture", s.get("architecture")),
        ("Parameters", f"{s['parameters']} ({s['parameter_count']:,})" if s.get("parameter_count") else s.get("parameters")),
        ("Quantization", " · ".join(x for x in [s.get("quantization"), s.get("format")] if x) or None),
        ("Context length", f"{ctx:,} tokens" if ctx else None),
        ("Layers · heads", f"{s['layers']} layers · {s.get('attention_heads', '?')} heads · {s.get('embedding_size', '?')} dims"
         if s.get("layers") else None),
        ("Vocabulary", f"{s['vocab_size']:,} tokens" if s.get("vocab_size") else None),
        ("Capabilities", ", ".join(s["capabilities"]) if s.get("capabilities") else None),
        ("Size on disk", f"{s['size_gb']} GB" if s.get("size_gb") else None),
        ("License", s.get("license")), ("Server", s.get("server")), ("Tokenizer", card["tokenizer"]),
    ] if v not in (None, "")]


def hub_facts(h):
    if "error" in h:
        return [("Repo", f"{h['repo']} ({h['error']})")]
    return [(k, v) for k, v in [
        ("Repo", h["url"]), ("License", h.get("license")), ("Task", h.get("task")),
        ("Base model", ", ".join(h["base_model"]) if isinstance(h.get("base_model"), list) else h.get("base_model")),
        ("Popularity", f"{h['downloads']:,} downloads · {h.get('likes', 0):,} likes" if h.get("downloads") is not None else None),
        ("Gated", h.get("gated")),
    ] if v not in (None, "")]


def status_bits(card):
    s = card["server"]
    bits = ["configured" if card["configured"] else "not configured",
            {True: "served", False: "not served", None: "endpoint unreachable"}[s["served"]]]
    if "loaded" in s:
        bits.append(f"loaded ({s['memory_gb']} GB)" if s.get("loaded") else "not loaded")
    return bits


# ---------------------------------------------------------------- text
def render_text(card):
    tty = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    col = (lambda c, s: f"\033[{c}m{s}\033[0m") if tty else (lambda c, s: s)
    W, s, out = 78, card["server"], []
    p = out.append

    def kv(label, value):
        lines = textwrap.wrap(str(value), W - 22) or [""]
        p(f"  {col('2', label.ljust(18))}{lines[0]}")
        for ln in lines[1:]:
            p(" " * 20 + ln)

    p(col("1", "━" * W))
    p(col("1", " " + "  ·  ".join(x for x in [card["model"], s.get("parameters"), s.get("quantization")] if x)))
    p(f" {'  ·  '.join(status_bits(card))}  ·  {card['target']} ({card['url']})")
    p(col("1", "━" * W))
    if facts(card):
        p("\n" + col("1", "Model"))
        for k, v in facts(card):
            kv(k, v)
    if card.get("hub"):
        p("\n" + col("1", "Hugging Face"))
        for k, v in hub_facts(card["hub"]):
            kv(k, v)
        if "note" in card["hub"]:
            p(f"  {col('2', '(' + HUB_NOTE + ')')}")
    p("\n" + col("1", "Workloads"))
    for w in card["profiles"]:
        fit = {True: col("32", "fits"), False: col("31", "exceeds context"), None: "context unknown"}[w["fits_context"]]
        p(f"  {w['profile']:<12} {w['isl']} in + {w['osl']} out  {fit}")
    b = card["benchmarks"]
    p("\n" + col("1", "Benchmarks") + "  " + col("2", f"(pass: {b['pass_rule']})"))
    if not b["points"]:
        p("  No completed runs yet." + (f"  Try: scripts/run.sh smoke 1 {card['model']}" if card["configured"] else ""))
    else:
        p(col("2", f"  {'PROFILE':<10} {'CONC':>4} {'RUNS':>4} {'TTFT P95':>10} {'ITL P95':>8} {'TOK/S':>7}  PASS"))
        for q in b["points"]:
            rng = f" ({q['ttft_p95_ms_range'][0]}–{q['ttft_p95_ms_range'][1]} ms)" if q["ttft_p95_ms_range"] else ""
            tt = f"{round(q['ttft_p95_ms_median'])} ms" if q["ttft_p95_ms_median"] is not None else "-"
            itl = f"{round(q['itl_p95_ms_median'])} ms" if q["itl_p95_ms_median"] else "-"
            mark = col("32", "✔") if q["pass"] else col("31", "✖")
            p(f"  {q['profile']:<10} {q['concurrency']:>4} {q['runs']:>4} {tt:>10} {itl:>8} {q['tok_s_median'] or '-':>7}"
              f"  {mark} {q['passed']}/{q['runs']}{col('2', rng)}")
        for pn, bp in b["best"].items():
            p(f"\n  {col('1', 'Best ' + pn + ':')} concurrency {bp['concurrency']} · {bp['tok_s_median']} tok/s · "
              f"TTFT p95 {round(bp['ttft_p95_ms_median'])} ms (median of {bp['runs']})")
        if not b["best"]:
            p(f"\n  {col('31', 'No setting meets the pass rule yet.')}")
        if b["excluded"]:
            p("  " + col("2", "Excluded: " + ", ".join(f"{v} {k}" for k, v in b["excluded"].items())))
        p("  " + col("2", f"Last run {b['last_run'] or '?'} · {b['runs_used']} runs used · evidence in {b['evidence_dir']}"))
    if card.get("note"):
        p(f"\n  {col('33', card['note'])}")
    p(col("1", "━" * W))
    return "\n".join(out)


# ---------------------------------------------------------------- Markdown
def render_md(card):
    s, b, out = card["server"], card["benchmarks"], []
    p = out.append
    p(f"# {card['model']}\n")
    p(f"**{' · '.join(x for x in [s.get('parameters'), s.get('quantization'), s.get('architecture')] if x) or 'Model card'}**  ")
    p(f"{' · '.join(status_bits(card))} · target `{card['target']}` ({card['url']})\n")
    if card.get("note"):
        p(f"> {card['note']}\n")
    if b["best"]:
        for pn, bp in b["best"].items():
            p(f"> **Best `{pn}` setting:** concurrency {bp['concurrency']} · {bp['tok_s_median']} tok/s · "
              f"TTFT p95 {round(bp['ttft_p95_ms_median'])} ms (median of {bp['runs']} runs; evidence `{bp['evidence_run']}`)\n")
    elif b["points"]:
        p(f"> **No setting meets the pass rule** ({b['pass_rule']}).\n")
    if facts(card):
        p("## Model\n\n| | |\n|---|---|")
        for k, v in facts(card):
            p(f"| {k} | {v} |")
        p("")
    if card.get("hub"):
        p("## Hugging Face\n\n| | |\n|---|---|")
        for k, v in hub_facts(card["hub"]):
            p(f"| {k} | {v} |")
        p(f"\n*{HUB_NOTE[0].upper() + HUB_NOTE[1:]}.*\n" if "note" in card["hub"] else "")
    p("## Workloads\n\n| Profile | Input | Output | Fits context |\n|---|---|---|---|")
    for w in card["profiles"]:
        p(f"| `{w['profile']}` | {w['isl']} | {w['osl']} | {({True: 'yes', False: '**no**', None: 'unknown'})[w['fits_context']]} |")
    p(f"\n## Benchmarks\n\nPass rule: {b['pass_rule']}.\n")
    if not b["points"]:
        p("No completed runs yet.\n")
    else:
        p("| Profile | Concurrency | Runs | TTFT p95 (median) | Range | ITL p95 | Output tok/s | Pass | Latest run |")
        p("|---|---|---|---|---|---|---|---|---|")
        for q in b["points"]:
            rng = f"{q['ttft_p95_ms_range'][0]}–{q['ttft_p95_ms_range'][1]} ms" if q["ttft_p95_ms_range"] else "-"
            p(f"| `{q['profile']}` | {q['concurrency']} | {q['runs']} | "
              f"{round(q['ttft_p95_ms_median']) if q['ttft_p95_ms_median'] is not None else '-'} ms | {rng} | "
              f"{round(q['itl_p95_ms_median']) if q['itl_p95_ms_median'] else '-'} ms | {q['tok_s_median'] or '-'} | "
              f"{'✅' if q['pass'] else '❌'} {q['passed']}/{q['runs']} | `{q['latest_run']}` |")
        ex = ", ".join(f"{v} {k}" for k, v in b["excluded"].items())
        p(f"\n{b['runs_used']} runs used{'; excluded: ' + ex if ex else ''}. Last run {b['last_run']}. "
          f"Evidence: `{b['evidence_dir']}/<run_id>/profile_export_aiperf.json`.\n")
    p(f"---\n*Generated by aiperf-harness `model_card` on {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC. "
      "Server facts come from the endpoint, Hugging Face facts from the public Hub API, benchmark figures from completed runs only.*")
    return "\n".join(out) + "\n"


def slug(s):
    return re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-")


# ---------------------------------------------------------------- main
targets = CFG["targets"]
if ALL:
    tlist = POS[:1] or list(targets)
    for tn in tlist:
        if tn not in targets:
            reject(f"unknown target '{tn}'; use one of {sorted(targets)}")
    cards = []
    for tn in tlist:
        ep = endpoint(tn)
        cards += [build(m, tn, not NO_HUB) for m in ep.all_models()]
else:
    if not POS:
        reject("usage: card.py [--json] [--no-hub] [--save] <model> [target]   or   card.py --all [target]")
    model = POS[0]
    if len(POS) > 1:
        tn = POS[1]
        if tn not in targets:
            reject(f"unknown target '{tn}'; use one of {sorted(targets)}")
    else:
        having = [t for t, v in targets.items() if model in (v.get("models") or {})]
        tn = CFG["default_target"] if CFG["default_target"] in having else (having[0] if having else CFG["default_target"])
    cards = [build(model, tn, not NO_HUB)]

saved = []
if SAVE:
    outdir = C.path(CFG, "reports_dir", "./reports") / "model-cards"
    outdir.mkdir(parents=True, exist_ok=True)
    for c in cards:
        f = outdir / f"{slug(c['target'])}--{slug(c['model'])}.md"
        f.write_text(render_md(c))
        saved.append(str(f))
    if ALL or (outdir / "README.md").exists():
        rows = []
        for f in sorted(outdir.glob("*--*.md")):
            first = f.read_text().splitlines()
            rows.append(f"| [{first[0][2:]}]({f.name}) | {first[2].strip('* ') if len(first) > 2 else ''} |")
        (outdir / "README.md").write_text("# Model cards\n\n| Model | Summary |\n|---|---|\n" + "\n".join(rows) +
                                          f"\n\n*Updated {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC by aiperf-harness.*\n")
        saved.append(str(outdir / "README.md"))

if AS_JSON:
    out = {"cards": cards} if ALL else cards[0]
    if SAVE:
        out = {**out, "saved": saved} if not ALL else {**out, "saved": saved}
    print(json.dumps(out, indent=1))
    sys.exit(0)

for c in cards:
    print(render_text(c))
if ALL:
    served = sum(1 for c in cards if c["server"]["served"])
    print(f"\n{len(cards)} model card(s) · {served} served · {sum(c['configured'] for c in cards)} configured")
if saved:
    print("Saved:\n  " + "\n  ".join(saved))
