"""A dependency-free Windows system-tray icon (Shell_NotifyIcon via ctypes).

Why not pystray: the Hermes runtime that launches the overlay ships neither
pystray nor Pillow, and the overlay is meant to stay asset-free and
self-contained. So the icon, its hidden message window and its right-click
menu are all made with Win32 calls through ctypes -- no packages, no .ico file.

The icon runs on its own thread with its own message pump. When the user picks
a menu item or double-clicks the icon, the `on_command` callback is invoked
with a command string ("show" or "exit") ON THE TRAY THREAD. tkinter is not
thread-safe, so that callback must only hand the command to the GUI thread
(e.g. queue.put); it must never touch widgets itself.
"""
import ctypes
import threading
from ctypes import wintypes

# Pointer-sized integer types -- correct on 64-bit Python, where a plain c_int
# would truncate window/menu/icon handles and silently break everything.
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

# message ids and flags
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_NULL = 0x0000
WM_APP = 0x8000
TRAY_CALLBACK = WM_APP + 1
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04

IDI_APPLICATION = 32512
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800

ID_SHOW = 1001
ID_EXIT = 1002


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                ("wParam", WPARAM), ("lParam", LPARAM),
                ("time", wintypes.DWORD), ("pt", POINT)]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


class WNDCLASS(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


# restype/argtypes must be set or ctypes assumes 32-bit ints and mangles handles
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClassW.restype = wintypes.ATOM
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.LoadIconW.restype = wintypes.HICON
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, wintypes.LPVOID]
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATA)]


class TrayIcon:
    """A single tray icon with a Show / Exit right-click menu.

    start() spins up the thread; stop() can be called from any thread.
    """

    def __init__(self, tooltip, on_command, show_label="Show", exit_label="Exit"):
        self.tooltip = (tooltip or "")[:127]
        self.on_command = on_command
        self.show_label = show_label
        self.exit_label = exit_label
        self.hwnd = None
        self._nid = None
        self._thread = None
        self._wndproc = WNDPROC(self._wnd_proc)   # keep a ref: GC would crash the proc
        self._classname = "HermesOverlayTray_%d" % id(self)
        self._ready = threading.Event()

    def _dispatch(self, cmd):
        try:
            self.on_command(cmd)
        except Exception:
            pass

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == TRAY_CALLBACK:
            ev = lparam & 0xFFFF
            if ev in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._popup()
            elif ev == WM_LBUTTONDBLCLK:
                self._dispatch("show")
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _popup(self):
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        user32.AppendMenuW(menu, MF_STRING, ID_SHOW, self.show_label)
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_EXIT, self.exit_label)
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        # required so the menu closes when the user clicks elsewhere
        user32.SetForegroundWindow(self.hwnd)
        cmd = user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD,
                                    pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)
        if cmd == ID_SHOW:
            self._dispatch("show")
        elif cmd == ID_EXIT:
            self._dispatch("exit")

    def _run(self):
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASS()
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinst
        wc.lpszClassName = self._classname
        self._wc = wc                         # keep a ref
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, self._classname, "overlay-tray",
                                           0, 0, 0, 0, 0, None, None, hinst, None)

        nid = NOTIFYICONDATA()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATA)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = TRAY_CALLBACK
        nid.hIcon = user32.LoadIconW(None, ctypes.c_wchar_p(IDI_APPLICATION))
        nid.szTip = self.tooltip
        self._nid = nid
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._ready.set()

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._nid is not None:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            self._nid = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="wintray")
        self._thread.start()
        self._ready.wait(5)

    def stop(self):
        if self.hwnd:
            # remove the icon now, then tear the window (and pump) down
            if self._nid is not None:
                try:
                    shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
                    self._nid = None
                except Exception:
                    pass
            user32.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)


if __name__ == "__main__":
    # smoke test: show an icon, print commands for ~2s, then quit
    import time
    t = TrayIcon("wintray self-test", lambda c: print("command:", c, flush=True))
    t.start()
    print("tray started, hwnd=", t.hwnd, flush=True)
    time.sleep(2)
    t.stop()
    time.sleep(0.3)
    print("tray stopped", flush=True)
