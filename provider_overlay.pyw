"""Hermes provider overlay: a small always-on-top box (top-right) showing which AI provider/model
Hermes used last, refreshed every 2 seconds from Hermes's own usage log (state.db, read-only).
Drag with the left mouse button. Right-click for a menu (hide details / quit)."""
import queue, sqlite3, time, tkinter as tk
try:
    import wintray                      # dependency-free Win32 tray icon (same folder)
except Exception:
    wintray = None

DB = r"C:/Users/USER/AppData/Local/hermes/state.db"
REFRESH_MS = 2000
ACTIVE_S = 20          # "now" if the last call was this recent

def classify(provider, base_url, model):
    p, u, m = (provider or "").lower(), (base_url or "").lower(), (model or "")
    if "127.0.0.1" in u or "localhost" in u:
        return "LOCAL (free)", "#3fb950"
    if p == "nvidia" or "nvidia.com" in u:
        return "NVIDIA (free tier)", "#3fb950"
    if p == "anthropic":
        return "CLAUDE (paid API)", "#f85149"
    return (provider or "?").upper(), "#d29922"

def short(model):
    m = (model or "?").split("/")[-1]
    return m if len(m) <= 30 else m[:29] + "…"

def ago(ts):
    if not ts: return "-"
    s = int(time.time() - ts)
    if s < 60: return f"{s}s ago"
    if s < 3600: return f"{s // 60}m ago"
    return f"{s // 3600}h ago"

ROUTER = r"C:/Users/USER/AppData/Local/hermes/plugin-data/auto-router"
PF_LAST = r"E:/privacy-filter/logs/last_sent.json"
PF_AUDIT = r"E:/privacy-filter/logs/audit.log"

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
W = 300
root.geometry(f"{W}x96+{root.winfo_screenwidth() - W - 12}+40")

font_b = ("Segoe UI Semibold", 10); font = ("Segoe UI", 9)
row1 = tk.Frame(root, bg="#111418"); row1.pack(fill="x", padx=10, pady=(8, 0))
dot = tk.Label(row1, text="●", fg="#8b949e", bg="#111418", font=("Segoe UI", 12)); dot.pack(side="left")
head = tk.Label(row1, text="Hermes", fg="#e6edf3", bg="#111418", font=font_b, anchor="w"); head.pack(side="left", padx=(4, 0))
when = tk.Label(row1, text="", fg="#8b949e", bg="#111418", font=font); when.pack(side="right")
model_l = tk.Label(root, text="", fg="#c9d1d9", bg="#111418", font=font, anchor="w"); model_l.pack(fill="x", padx=10)
aux_l = tk.Label(root, text="", fg="#8b949e", bg="#111418", font=font, anchor="w"); aux_l.pack(fill="x", padx=10)
hour_l = tk.Label(root, text="", fg="#8b949e", bg="#111418", font=font, anchor="w"); hour_l.pack(fill="x", padx=10)
pf_l = tk.Label(root, text="", fg="#58a6ff", bg="#111418", font=font, anchor="w"); pf_l.pack(fill="x", padx=10, pady=(0, 6))

anon = {"on": False}
anon_t = tk.Text(root, height=12, wrap="word", bg="#0d1117", fg="#c9d1d9", relief="flat",
                 font=("Consolas", 8), state="disabled", padx=6, pady=4)
anon_bar = tk.Label(root, text="\u25b8 anonymized (last sent)", fg="#3fb950", bg="#111418",
                     font=font, anchor="w", cursor="hand2")
anon_bar.pack(fill="x", padx=10, pady=(0, 6))
details = {"on": True}

def apply_geom():
    # fit the window to whatever is packed, instead of fixed heights that cut
    # the newest row off (25 Oct: the anonymized bar was below the fold)
    root.update_idletasks()
    root.geometry(f"{W}x{root.winfo_reqheight() + 6}")

def toggle_anon(e=None):
    anon["on"] = not anon["on"]
    if anon["on"]:
        anon_t.pack(fill="both", expand=True, padx=10, pady=(0, 2))
        anon_bar.config(text="\u25be anonymized (last sent)")
        refresh_anon()          # fill the box at once, not on the next 2 s refresh tick
    else:
        anon_t.pack_forget()
        anon_bar.config(text="\u25b8 anonymized (last sent)")
    apply_geom()
anon_bar.bind("<Button-1>", toggle_anon)

def refresh_anon():
    if not anon["on"]:
        return
    import json
    try:
        d = json.load(open(PF_LAST, encoding="utf-8"))
        hid = " ".join(f"{k} {v}" for k, v in (d.get("hidden") or {}).items()) or "nothing"
        head = (f"{time.strftime('%H:%M:%S', time.localtime(d.get('ts', 0)))}  "
                f"provider: {d.get('provider', '?')}  model: {short(d.get('model'))}\n"
                f"hidden: {hid}\n" + "-" * 34 + "\n")
        body = d.get("text", "")
    except Exception:
        head, body = "anonymizer: no capture yet\n", (
            "The privacy filter is not running, or nothing was sent through it yet.\n"
            "Start it with the Startup shortcut, or ask Sam.")
    anon_t.config(state="normal")
    anon_t.delete("1.0", "end")
    anon_t.insert("1.0", head + body)
    anon_t.see("1.0")
    anon_t.config(state="disabled")

def refresh():
    try:
        main, aux, hour = query()
        if main:
            label, color = classify(main[1], main[2], main[0])
            mts, mname = main[3], main[0]
            rt = router_latest()
            if rt and rt.get("ts", 0) >= (mts or 0) - 5:      # the router's pick is the real one
                label, color = classify(rt.get("provider"), "", rt.get("model"))
                mts, mname = max(rt["ts"], mts or 0), rt.get("model")
                label = f"{label} · {rt.get('tier', '?')}"
            live = mts and time.time() - mts < ACTIVE_S
            dot.config(fg=color); head.config(text=("NOW  " if live else "") + label)
            when.config(text=ago(mts)); model_l.config(text="main: " + short(mname))
        if aux and details["on"]:
            alabel, _ = classify(aux[1], aux[2], aux[0])
            aux_l.config(text=f"side task ({aux[4]}): {alabel.split(' ')[0].title()} · {ago(aux[3])}")
        if details["on"]:
            rs = router_hour()
            if rs:
                hour_l.config(text="last hour: " + " · ".join(f"{k} {v}" for k, v in rs.items()))
            else:
                paid = sum(n or 0 for p, u, n in hour if (p or "").lower() == "anthropic")
                free = sum(n or 0 for p, u, n in hour if (p or "").lower() != "anthropic")
                hour_l.config(text=f"last hour: {paid} Claude calls · {free} free calls")
    except Exception as e:
        head.config(text="Hermes (waiting)"); model_l.config(text=type(e).__name__)
    if details["on"]:
        try:
            n, last = filter_usage()
            pf_l.config(text=f"anonymizer: {n} calls/h" + (f" · {short(last[1])} · {ago(last[0])}" if last else ""))
        except Exception:
            pf_l.config(text="anonymizer: no calls logged")
    refresh_anon()
    root.after(REFRESH_MS, refresh)

def start_move(e): root._x, root._y = e.x, e.y
def do_move(e): root.geometry(f"+{root.winfo_x() + e.x - root._x}+{root.winfo_y() + e.y - root._y}")
def toggle():
    details["on"] = not details["on"]
    if details["on"]:
        aux_l.pack(fill="x", padx=10); hour_l.pack(fill="x", padx=10)
        pf_l.pack(fill="x", padx=10, pady=(0, 6)); apply_geom()
    else:
        aux_l.pack_forget(); hour_l.pack_forget(); pf_l.pack_forget(); apply_geom()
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
for w in (root, row1, dot, head, when, model_l, aux_l, hour_l, pf_l, anon_t):
    w.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
for w in (root, row1, dot, head, when, model_l, aux_l, hour_l, pf_l):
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
