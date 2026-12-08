# Hermes provider overlay

A small always-on-top desktop widget (top-right of the screen) that shows which
AI provider and model were used last, plus — on demand — the **anonymized** text
that the local privacy filter actually sent upstream. It is the floating button
for the API-call anonymizer: a quick, glanceable confirmation that names, phone
numbers and other personal data were replaced with placeholders before any
request left the machine.

It reads only; it never sends anything anywhere.

## What it shows

- The provider/model of the most recent call (local, NVIDIA free tier, or paid
  Claude API), colour-coded, with "NOW" while a call is live.
- A one-hour tally of calls by tier.
- An expandable **"anonymized (last sent)"** box showing the last request after
  the privacy filter rewrote it, and a count of what was hidden — real values
  are never shown.

## Running it

Plain Python 3 with Tkinter — no third-party packages.

```
pythonw provider_overlay.pyw
```

- **Drag** it with the left mouse button.
- **Right-click** for the menu: show/hide details, show/hide the anonymized box,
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
