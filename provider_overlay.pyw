"""Hermes provider overlay: a small always-on-top box (top-right), refreshed every 2 seconds.

  ●/▶ [◈] model     age   newest call from any tool (◈ = not Hermes); green free, red paid
  H NV·S  $1 ✓5 ◈18      Hermes provider·tier; last hour: $ paid, ✓ free, ◈ anonymizer calls
  H model 41m             Hermes's own last call (else its side task and the last anonymized call)
Drag with the left button. Right-click: details / sent box / tray / quit."""
import os, queue, re, sqlite3, time, tkinter as tk
try:
    import wintray                      # dependency-free Win32 tray icon (same folder)
except Exception:
    wintray = None

# Paths: set HERMES_HOME or PRIVACY_FILTER_DIR to override the defaults.
HERMES_HOME = os.environ.get("HERMES_HOME") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hermes")
PF_DIR = os.environ.get("PRIVACY_FILTER_DIR") or next(
    (d for d in (os.path.expanduser("~/privacy-filter"), "E:/privacy-filter") if os.path.isdir(d)),
    os.path.expanduser("~/privacy-filter"))
DB = os.path.join(HERMES_HOME, "state.db")
REFRESH_MS = 2000
ACTIVE_S = 20          # "now" if the last call was this recent

def classify(provider, base_url, model):
    p, u = (provider or "").lower(), (base_url or "").lower()
    if p == "nvidia" or "nvidia.com" in u or "/p/nvidia" in u:
        return "NV", "#3fb950"
    if "127.0.0.1" in u or "localhost" in u:
        return "PC", "#3fb950"
    if p == "anthropic":
        return "$Claude", "#f85149"
    return (provider or "?").upper()[:6], "#d29922"

TIERS = {"simple": "S", "standard": "M", "complex": "L"}

def short(model, limit=22):
    m = (model or "?").split("/")[-1].replace("nemotron-", "nemo-").replace("-instruct", "").replace("-vl", "")
    m = re.sub(r"-a\d+b$", "", m)              # drop the mixture-of-experts suffix (-a12b)
    return m if len(m) <= limit else m[:limit - 1] + "\u2026"

def ago(ts):
    if not ts:
        return "-"
    s = int(time.time() - ts)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    return f"{s // 3600}h"

ROUTER = os.path.join(HERMES_HOME, "plugin-data", "auto-router")
PF_LAST = os.path.join(PF_DIR, "logs", "last_sent.json")
PF_AUDIT = os.path.join(PF_DIR, "logs", "audit.log")

def filter_usage():
    """Every call that went through the anonymizer (Hermes AND other tools), from its audit log."""
    import json, os
    with open(PF_AUDIT, "rb") as f:
        f.seek(max(0, os.path.getsize(PF_AUDIT) - 200_000))
        data = f.read().decode("utf-8", "replace")
    now, n, last = time.time(), 0, None
    for line in data.splitlines():
        try:
            e = json.loads(line)
            t = time.mktime(time.strptime(e["ts"], "%Y-%m-%d %H:%M:%S"))
        except Exception:
            continue
        if now - t < 3600:
            n += 1
        last = (t, e.get("model"))
    return n, last

def router_latest():
    try:
        import json
        with open(ROUTER + "/current.json", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def router_hour():
    import json, os
    p = ROUTER + "/decisions.jsonl"
    if not os.path.exists(p):
        return None
    since, out = time.time() - 3600, {}
    names = {"simple": "free", "standard": "Sonnet", "complex": "Opus"}
    with open(p, encoding="utf-8") as f:
        for line in f.readlines()[-400:]:
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("ts", 0) >= since:
                k = names.get(e.get("tier"), e.get("tier"))
                out[k] = out.get(k, 0) + 1
    return out or None

def query():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=1)
    try:
        q = ("select model, billing_provider, billing_base_url, last_seen from session_model_usage "
             "where coalesce(task,''){} order by last_seen desc limit 1")
        main = con.execute(q.format("=''")).fetchone()
        aux = con.execute("select model, billing_provider, billing_base_url, last_seen, task from session_model_usage "
                          "where coalesce(task,'')<>'' order by last_seen desc limit 1").fetchone()
        since = time.time() - 3600
        hour = con.execute("select billing_provider, billing_base_url, sum(api_call_count) from session_model_usage "
                           "where last_seen >= ? group by 1,2", (since,)).fetchall()
        return main, aux, hour
    finally:
        con.close()

root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.attributes("-alpha", 0.88)
root.configure(bg="#111418")
W = 212
root.geometry(f"{W}x60+{root.winfo_screenwidth() - W - 12}+40")

font_b = ("Segoe UI Semibold", 10); font = ("Segoe UI", 9)
row1 = tk.Frame(root, bg="#111418"); row1.pack(fill="x", padx=8, pady=(5, 0))
dot = tk.Label(row1, text="\u25cf", fg="#8b949e", bg="#111418", font=("Segoe UI", 10)); dot.pack(side="left")
head = tk.Label(row1, text="\u2026", fg="#e6edf3", bg="#111418", font=font_b, anchor="w"); head.pack(side="left", padx=(3, 0))
when = tk.Label(row1, text="", fg="#8b949e", bg="#111418", font=font); when.pack(side="right")
model_l = tk.Label(root, text="", fg="#c9d1d9", bg="#111418", font=font, anchor="w"); model_l.pack(fill="x", padx=8)
aux_l = tk.Label(root, text="", fg="#8b949e", bg="#111418", font=font, anchor="w"); aux_l.pack(fill="x", padx=8)

anon = {"on": False}
anon_t = tk.Text(root, height=12, wrap="word", bg="#0d1117", fg="#c9d1d9", relief="flat",
                 font=("Consolas", 8), state="disabled", padx=6, pady=4)
anon_bar = tk.Label(root, text="\u25b8 sent", fg="#3fb950", bg="#111418",
                     font=font, anchor="w", cursor="hand2")
anon_bar.pack(fill="x", padx=8, pady=(0, 4))
details = {"on": True}

def apply_geom():
    # fit the window to whatever is packed, instead of fixed heights that cut
    # the newest row off (25 Oct: the anonymized bar was below the fold)
    root.update_idletasks()
    root.geometry(f"{W}x{root.winfo_reqheight() + 2}")

def toggle_anon(e=None):
    anon["on"] = not anon["on"]
    if anon["on"]:
        anon_t.pack(fill="both", expand=True, padx=8, pady=(0, 2))
        anon_bar.config(text="\u25be sent")
        refresh_anon()          # fill the box at once, not on the next 2 s refresh tick
    else:
        anon_t.pack_forget()
        anon_bar.config(text="\u25b8 sent")
    apply_geom()
anon_bar.bind("<Button-1>", toggle_anon)

def refresh_anon():
    if not anon["on"]:
        return
    import json
    try:
        d = json.load(open(PF_LAST, encoding="utf-8"))
        hid = " ".join(f"{k}:{v}" for k, v in (d.get("hidden") or {}).items()) or "0"
        head = (f"{time.strftime('%H:%M', time.localtime(d.get('ts', 0)))} {short(d.get('model'), 18)}\n"
                f"\u2212 {hid}\n" + "-" * 24 + "\n")
        body = d.get("text", "")
    except Exception:
        head, body = "\u25c8 nothing sent yet\n", ""
    anon_t.config(state="normal")
    anon_t.delete("1.0", "end")
    anon_t.insert("1.0", head + body)
    anon_t.see("1.0")
    anon_t.config(state="disabled")

def refresh():
    tag, paid, free, side = "", 0, 0, ""
    hermes = None                          # (time, model, colour) of Hermes's own last call
    try:
        main, aux, hour = query()
        if main:
            label, color = classify(main[1], main[2], main[0])
            mts, mname, tier = main[3], main[0], ""
            rt = router_latest()
            if rt and rt.get("ts", 0) >= (mts or 0) - 5:      # the router's pick is what really answered
                label, color = classify(rt.get("provider"), "", rt.get("model"))
                mts, mname = max(rt["ts"], mts or 0), rt.get("model")
                tier = TIERS.get(rt.get("tier"), rt.get("tier") or "")
            hermes = (mts, mname, color)
            tag = label + (f"\u00b7{tier}" if tier else "")
        rs = router_hour()
        if rs:
            free = rs.get("free", 0)
            paid = sum(v for k, v in rs.items() if k != "free")
        else:
            paid = sum(n or 0 for p, u, n in hour if (p or "").lower() == "anthropic")
            free = sum(n or 0 for p, u, n in hour if (p or "").lower() != "anthropic")
        if aux:
            alabel, _ = classify(aux[1], aux[2], aux[0])
            side = f"\u21b3 {alabel} {ago(aux[3])}"
    except Exception as e:
        tag = type(e).__name__
    n, last = 0, None
    try:
        n, last = filter_usage()
    except Exception:
        pass
    # top line: the newest call from ANY tool. Another tool's call (via the anonymizer) carries a diamond.
    other = last is not None and (hermes is None or last[0] > (hermes[0] or 0) + 60)
    newest = (last[0], last[1], "#3fb950") if other else hermes
    if newest:
        ts, model, color = newest
        live = ts and time.time() - ts < ACTIVE_S
        dot.config(fg=color, text="\u25b6" if live else "\u25cf")
        head.config(text=("\u25c8 " if other else "") + short(model, 18 if other else 20))
        when.config(text=ago(ts))
    else:
        head.config(text="\u2026")
    model_l.config(text=f"H {tag}   ${paid}  \u2713{free}  \u25c8{n}")
    if details["on"]:
        if other and hermes:
            aux_l.config(text=f"H {short(hermes[1], 20)} {ago(hermes[0])}")
        else:
            seen = f"\u25c8 {short(last[1], 13)} {ago(last[0])}" if last else ""
            aux_l.config(text="   ".join(x for x in (side, seen) if x))
    refresh_anon()
    root.after(REFRESH_MS, refresh)

def start_move(e): root._x, root._y = e.x, e.y
def do_move(e): root.geometry(f"+{root.winfo_x() + e.x - root._x}+{root.winfo_y() + e.y - root._y}")
def toggle():
    details["on"] = not details["on"]
    if details["on"]:
        aux_l.pack(fill="x", padx=8, before=anon_bar); apply_geom()
    else:
        aux_l.pack_forget(); apply_geom()
# --- tray: hiding the overlay keeps it running; the tray icon brings it back ---
# The box is borderless (no title bar), so "minimise/close" is the right-click
# menu's "Hide to tray". A real Exit lives on the tray icon's own menu.
tray_q: "queue.Queue[str]" = queue.Queue()

def hide_to_tray(e=None):
    try:
        root.withdraw()
    except Exception:
        pass

def show_from_tray():
    try:
        root.deiconify()
        root.overrideredirect(True)          # deiconify can drop these; set them again
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.88)
        root.lift()
        apply_geom()
    except Exception:
        pass

def real_quit():
    try:
        if tray is not None:
            tray.stop()
    except Exception:
        pass
    root.destroy()

menu = tk.Menu(root, tearoff=0)
menu.add_command(label="Show/hide details", command=toggle)
menu.add_command(label="Show/hide anonymized box", command=toggle_anon)
menu.add_separator()
menu.add_command(label="Hide to tray (keeps running)", command=hide_to_tray)
menu.add_command(label="Quit overlay", command=real_quit)
for w in (root, row1, dot, head, when, model_l, aux_l, anon_t):
    w.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
for w in (root, row1, dot, head, when, model_l, aux_l):
    w.bind("<Button-1>", start_move); w.bind("<B1-Motion>", do_move)
    w.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

tray = None
if wintray is not None:
    try:
        tray = wintray.TrayIcon("Hermes provider overlay",
                                lambda cmd: tray_q.put(cmd),
                                show_label="Show overlay", exit_label="Exit")
        tray.start()
    except Exception:
        tray = None

def pump_tray():
    try:
        while True:
            cmd = tray_q.get_nowait()
            if cmd == "show":
                show_from_tray()
            elif cmd == "exit":
                real_quit()
                return
    except queue.Empty:
        pass
    root.after(150, pump_tray)

refresh()
apply_geom()
if tray is not None:
    pump_tray()
root.mainloop()
