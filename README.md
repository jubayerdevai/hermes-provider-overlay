# Hermes provider overlay

A small always-on-top desktop widget (top-right of the screen) that shows which
AI provider and model were used last, plus — on demand — the **anonymized** text
that the local privacy filter actually sent upstream. It is the floating button
for the API-call anonymizer: a quick, glanceable confirmation that names, phone
numbers and other personal data were replaced with placeholders before any
request left the machine.

It reads only; it never sends anything anywhere.

## What it shows

A compact box, top-right:

```
● ◈ laguna-xs-2.1        8m     newest call from ANY tool (◈ = not Hermes); green free, red paid, ▶ = now
H NV·S  $1  ✓5  ◈16             Hermes provider·tier; last hour: $ paid, ✓ free, ◈ anonymizer calls
H nemo-3.5-super-120b 41m       Hermes's own last call (else its side task and the last anonymized call)
▸ sent                          click: the last anonymized request (real values are never shown)
```

## Running it

Plain Python 3 with Tkinter — no third-party packages.

```
pythonw provider_overlay.pyw
```

- **Drag** it with the left mouse button.
- **Right-click** for the menu: show/hide details, show/hide the sent box,
  **Hide to tray** (keeps running), or **Quit**.
- A **system-tray icon** (dependency-free Win32, via `wintray.py`) has **Show
  overlay** and **Exit**. Double-clicking the tray icon shows the overlay again.

## Files

- `provider_overlay.pyw` — the overlay window, drawing and data refresh.
- `wintray.py` — a small, dependency-free Windows tray icon built on
  `Shell_NotifyIcon` through `ctypes` (no `pystray`/Pillow, no icon asset).

## Data sources (read-only, local)

The overlay reads a local Hermes usage database and the privacy filter's
`last_sent.json` and audit log. By default it looks for Hermes in
`%LOCALAPPDATA%\hermes` and for the filter in `~/privacy-filter` (then
`E:/privacy-filter`). Set `HERMES_HOME` or `PRIVACY_FILTER_DIR` to point
elsewhere. No credentials are stored or read.

## License

License: MIT. See [LICENSE](LICENSE).
