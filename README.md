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
● nemo-3.5-super-120b   39m     dot green = free, red = paid; ▶ = a call in the last 20 s
NV·S  $1  ✓5  ◈16               provider·tier; last hour: $ paid, ✓ free, ◈ anonymizer calls (all tools)
↳ NV 1h   ◈ laguna-xs-2.1 6m    Hermes side task; last anonymized call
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
`last_sent.json`. Those paths are machine-specific and are set near the top of
`provider_overlay.pyw`; adjust them for your own setup. No credentials are
stored or read.
