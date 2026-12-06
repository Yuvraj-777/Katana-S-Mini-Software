"""Desktop lighting controls for the EvoFox Katana S Mini Wired keyboard."""

import ctypes as C
import json
import threading
import tkinter as tk
from ctypes import wintypes as W
from pathlib import Path
from tkinter import messagebox, ttk


BG, PANEL, TEXT, MUTED, ACCENT = "#10131b", "#1a1f2b", "#f3f5fa", "#a8b1c2", "#a78bfa"
STATE_FILE = Path(__file__).with_name("katana_settings.json")
VID, PID, REPORT_ID = 0x1A2C, 0x7F70, 7
EFFECTS = [(i, f"Effect {n:02d}") for n, i in enumerate(range(2, 20), 1)]


class GUID(C.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", C.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(C.Structure):
    _fields_ = [("cbSize", W.DWORD), ("InterfaceClassGuid", GUID), ("Flags", W.DWORD), ("Reserved", C.c_size_t)]


class HIDD_ATTRIBUTES(C.Structure):
    _fields_ = [("Size", W.ULONG), ("VendorID", W.USHORT), ("ProductID", W.USHORT), ("VersionNumber", W.USHORT)]


class HIDP_CAPS(C.Structure):
    _fields_ = [("Usage", W.USHORT), ("UsagePage", W.USHORT),
                ("InputReportByteLength", W.USHORT), ("OutputReportByteLength", W.USHORT),
                ("FeatureReportByteLength", W.USHORT), ("Reserved", W.USHORT * 17),
                ("NumberLinkCollectionNodes", W.USHORT),
                ("NumberInputButtonCaps", W.USHORT), ("NumberInputValueCaps", W.USHORT),
                ("NumberInputDataIndices", W.USHORT), ("NumberOutputButtonCaps", W.USHORT),
                ("NumberOutputValueCaps", W.USHORT), ("NumberOutputDataIndices", W.USHORT),
                ("NumberFeatureButtonCaps", W.USHORT), ("NumberFeatureValueCaps", W.USHORT),
                ("NumberFeatureDataIndices", W.USHORT)]


class KBDLLHOOKSTRUCT(C.Structure):
    _fields_ = [("vkCode", W.DWORD), ("scanCode", W.DWORD), ("flags", W.DWORD),
                ("time", W.DWORD), ("dwExtraInfo", C.c_size_t)]


class POINT(C.Structure):
    _fields_ = [("x", W.LONG), ("y", W.LONG)]


class MSG(C.Structure):
    _fields_ = [("hwnd", W.HWND), ("message", W.UINT), ("wParam", W.WPARAM),
                ("lParam", W.LPARAM), ("time", W.DWORD), ("pt", POINT), ("lPrivate", W.DWORD)]


LOW_LEVEL_KEYBOARD_PROC = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, W.WPARAM, W.LPARAM)


class KatanaHID:
    """Find the keyboard's vendor HID collection and send its 8-byte feature report."""
    def __init__(self):
        self.setup = C.WinDLL("setupapi")
        self.hid = C.WinDLL("hid")
        self.kernel = C.WinDLL("kernel32", use_last_error=True)
        self.hid.HidD_GetHidGuid.argtypes = [C.POINTER(GUID)]
        self.hid.HidD_GetAttributes.argtypes = [W.HANDLE, C.POINTER(HIDD_ATTRIBUTES)]
        self.hid.HidD_SetFeature.argtypes = [W.HANDLE, C.c_void_p, W.ULONG]
        self.hid.HidD_SetOutputReport.argtypes = [W.HANDLE, C.c_void_p, W.ULONG]
        self.hid.HidD_GetPreparsedData.argtypes = [W.HANDLE, C.POINTER(C.c_void_p)]
        self.hid.HidD_FreePreparsedData.argtypes = [C.c_void_p]
        self.hid.HidP_GetCaps.argtypes = [C.c_void_p, C.POINTER(HIDP_CAPS)]
        self.hid.HidP_GetCaps.restype = W.ULONG
        self.setup.SetupDiGetClassDevsW.restype = W.HANDLE
        self.setup.SetupDiEnumDeviceInterfaces.argtypes = [W.HANDLE, C.c_void_p, C.POINTER(GUID), W.DWORD, C.POINTER(SP_DEVICE_INTERFACE_DATA)]
        self.setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [W.HANDLE, C.POINTER(SP_DEVICE_INTERFACE_DATA), C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
        self.setup.SetupDiDestroyDeviceInfoList.argtypes = [W.HANDLE]
        self.kernel.CreateFileW.restype = W.HANDLE
        self.kernel.CloseHandle.argtypes = [W.HANDLE]

    def send(self, effect, speed, brightness, output_report=False):
        guid = GUID()
        self.hid.HidD_GetHidGuid(C.byref(guid))
        info = self.setup.SetupDiGetClassDevsW(C.byref(guid), None, None, 0x12)
        if info == W.HANDLE(-1).value:
            raise OSError("Windows could not enumerate HID devices")
        found_device = False
        found_lighting_interface = False
        try:
            index = 0
            while True:
                item = SP_DEVICE_INTERFACE_DATA()
                item.cbSize = C.sizeof(item)
                if not self.setup.SetupDiEnumDeviceInterfaces(info, None, C.byref(guid), index, C.byref(item)):
                    break
                index += 1
                needed = W.DWORD()
                self.setup.SetupDiGetDeviceInterfaceDetailW(info, C.byref(item), None, 0, C.byref(needed), None)
                buf = C.create_string_buffer(needed.value)
                C.cast(buf, C.POINTER(W.DWORD))[0] = 8 if C.sizeof(C.c_void_p) == 8 else 6
                if not self.setup.SetupDiGetDeviceInterfaceDetailW(info, C.byref(item), buf, needed.value, C.byref(needed), None):
                    continue
                path = C.wstring_at(C.addressof(buf) + 4)
                handle = self.kernel.CreateFileW(path, 0x40000000, 3, None, 3, 0, None)  # GENERIC_WRITE, shared
                if handle == W.HANDLE(-1).value:
                    continue
                try:
                    attrs = HIDD_ATTRIBUTES()
                    attrs.Size = C.sizeof(attrs)
                    if not self.hid.HidD_GetAttributes(handle, C.byref(attrs)) or (attrs.VendorID, attrs.ProductID) != (VID, PID):
                        continue
                    found_device = True
                    preparsed = C.c_void_p()
                    if not self.hid.HidD_GetPreparsedData(handle, C.byref(preparsed)):
                        continue
                    try:
                        caps = HIDP_CAPS()
                        if self.hid.HidP_GetCaps(preparsed, C.byref(caps)) != 0x110000:
                            continue
                        # The keyboard exposes several collections with the same VID/PID.
                        # Only col07 (usage page FF01) has the lighting feature report.
                        if not (caps.UsagePage == 0xFF01 and caps.FeatureReportByteLength == 8):
                            continue
                        found_lighting_interface = True
                    finally:
                        self.hid.HidD_FreePreparsedData(preparsed)
                    # The capture's config sequence changes brightness first, then speed.
                    report = (C.c_ubyte * 8)(REPORT_ID, 0xFF, 0xFF, effect, brightness, speed, 0, 0)
                    sender = self.hid.HidD_SetOutputReport if output_report else self.hid.HidD_SetFeature
                    if not sender(handle, report, len(report)):
                        report_kind = "output" if output_report else "feature"
                        raise OSError(C.get_last_error(), f"Keyboard rejected the {report_kind} lighting report")
                    return
                finally:
                    self.kernel.CloseHandle(handle)
        finally:
            self.setup.SetupDiDestroyDeviceInfoList(info)
        if not found_device:
            raise OSError("Katana S Mini HID lighting interface was not found. Reconnect the keyboard and try again.")
        if not found_lighting_interface:
            raise OSError("The keyboard is connected, but its lighting HID interface (report ID 7) was not found.")


class KatanaCompanion(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Katana S Mini • Lighting Control")
        self.geometry("900x820")
        self.minsize(760, 650)
        self.configure(bg=BG)
        try:
            settings = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            settings = {}
        effect = settings.get("effect", 2)
        self.effect = tk.IntVar(value=effect if effect in range(2, 20) else 2)
        self.speed = tk.IntVar(value=max(0, min(4, int(settings.get("speed", 3)))))
        self.brightness = tk.IntVar(value=max(0, min(4, int(settings.get("brightness", 3)))))
        self.lights_on = bool(settings.get("lights_on", True))
        self._slider_job = None
        self.win_key_locked = False
        self.platform_mode = "Windows"
        self._keyboard_hook = None
        self._hook_thread = None
        self._hook_thread_id = 0
        self._hook_ready = threading.Event()
        self._hook_error = None
        self._mapped_keys_down = {}
        self._wheel_delta_remainder = 0
        self._keyboard_hook_callback = LOW_LEVEL_KEYBOARD_PROC(self._keyboard_hook_proc)
        self.user32 = C.WinDLL("user32", use_last_error=True)
        self.kernel32 = C.WinDLL("kernel32", use_last_error=True)
        self.user32.SetWindowsHookExW.argtypes = [C.c_int, LOW_LEVEL_KEYBOARD_PROC, C.c_void_p, W.DWORD]
        self.user32.SetWindowsHookExW.restype = C.c_void_p
        self.user32.CallNextHookEx.argtypes = [C.c_void_p, C.c_int, W.WPARAM, W.LPARAM]
        self.user32.CallNextHookEx.restype = C.c_ssize_t
        self.user32.UnhookWindowsHookEx.argtypes = [C.c_void_p]
        self.user32.GetMessageW.argtypes = [C.POINTER(MSG), W.HWND, W.UINT, W.UINT]
        self.user32.GetMessageW.restype = W.BOOL
        self.user32.PeekMessageW.argtypes = [C.POINTER(MSG), W.HWND, W.UINT, W.UINT, W.UINT]
        self.user32.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
        self.user32.TranslateMessage.argtypes = [C.POINTER(MSG)]
        self.user32.DispatchMessageW.argtypes = [C.POINTER(MSG)]
        self.user32.keybd_event.argtypes = [W.BYTE, W.BYTE, W.DWORD, C.c_size_t]
        self.kernel32.GetModuleHandleW.argtypes = [W.LPCWSTR]
        self.kernel32.GetModuleHandleW.restype = C.c_void_p
        self.kernel32.GetCurrentThreadId.restype = W.DWORD
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.status = tk.StringVar(value="Connect the wired keyboard, then choose your lighting.")
        self.hid = KatanaHID()
        self._style()
        self._build()

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI Semibold", 22))
        style.configure("TButton", font=("Segoe UI Semibold", 10), padding=(11, 8))
        style.configure("Effect.TButton", font=("Segoe UI Semibold", 9), padding=(8, 10), background="#252c3b")
        style.configure("SelectedEffect.TButton", font=("Segoe UI Semibold", 9), padding=(8, 10), background="#6d55bb", foreground="white")
        style.map("SelectedEffect.TButton", background=[("active", "#8468df")])
        style.configure("TCombobox", padding=7)
        style.configure("Horizontal.TScale", background=PANEL, troughcolor="#303747")

    def _build(self):
        viewport = ttk.Frame(self)
        viewport.pack(fill="both", expand=True)
        self.page_canvas = tk.Canvas(viewport, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=self.page_canvas.yview)
        self.page_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.page_canvas.pack(side="left", fill="both", expand=True)
        root = ttk.Frame(self.page_canvas, padding=24)
        self._page_window = self.page_canvas.create_window((0, 0), window=root, anchor="nw")
        root.bind("<Configure>", lambda _event: self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all")))
        self.page_canvas.bind("<Configure>", lambda event: self.page_canvas.itemconfigure(self._page_window, width=event.width))
        self.bind_all("<MouseWheel>", self._scroll_main_page)
        ttk.Label(root, text="KATANA S MINI", style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, text="Lighting Control  ·  Control the keyboard from this window", foreground=MUTED).pack(anchor="w", pady=(3, 18))
        self._build_software_controls(root)
        card = ttk.Frame(root, style="Card.TFrame", padding=20)
        card.pack(fill="x")
        ttk.Label(card, text="Lighting power", style="Card.TLabel", font=("Segoe UI Semibold", 13)).pack(anchor="w")
        power = ttk.Frame(card, style="Card.TFrame")
        power.pack(fill="x", pady=(10, 20))
        self.on_button = ttk.Button(power, text="●  LIGHT ON", command=self.light_on)
        self.on_button.pack(side="left")
        self.off_button = ttk.Button(power, text="○  LIGHT OFF", command=self.light_off)
        self.off_button.pack(side="left", padx=9)
        self.power_state = ttk.Label(power, text="", style="Muted.TLabel")
        self.power_state.pack(side="left", padx=9)

        ttk.Label(card, text="Choose an effect", style="Card.TLabel", font=("Segoe UI Semibold", 13)).pack(anchor="w")
        ttk.Label(card, text="Click any effect to apply it immediately", style="Muted.TLabel").pack(anchor="w", pady=(3, 9))
        self.effect_grid = ttk.Frame(card, style="Card.TFrame")
        self.effect_grid.pack(fill="x", pady=(0, 16))
        self.effect_buttons = {}
        for position, (effect_id, _name) in enumerate(EFFECTS):
            button = ttk.Button(self.effect_grid, text=f"{position + 1:02d}\nEffect {position + 1:02d}",
                                style="Effect.TButton", command=lambda value=effect_id: self.choose_effect(value))
            button.grid(row=position // 6, column=position % 6, sticky="ew", padx=3, pady=3)
            self.effect_buttons[effect_id] = button
        for column in range(6):
            self.effect_grid.columnconfigure(column, weight=1)
        self._slider(card, "Effect speed", self.speed, ("Slow", "Fast"))
        self._slider(card, "Brightness", self.brightness, ("Low", "High"))
        ttk.Button(card, text="Apply speed and brightness", command=self.apply).pack(anchor="e", pady=(8, 0))
        foot = ttk.Frame(root, style="Card.TFrame", padding=14)
        foot.pack(fill="x", pady=(14, 0))
        ttk.Label(foot, textvariable=self.status, style="Card.TLabel", wraplength=730).pack(anchor="w")
        self._refresh_effect_buttons()
        self._refresh_power_buttons()

    def _scroll_main_page(self, event):
        if hasattr(self, "page_canvas"):
            self._wheel_delta_remainder += event.delta
            units = int(self._wheel_delta_remainder / 120)
            if units:
                self._wheel_delta_remainder -= units * 120
                self.page_canvas.yview_scroll(-units, "units")

    def _build_software_controls(self, parent):
        system = ttk.Frame(parent, style="Card.TFrame", padding=12)
        system.pack(fill="x", pady=(0, 12))
        ttk.Label(system, text="Software shortcuts", style="Card.TLabel", font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 7))
        ttk.Label(system, text="These buttons perform the actions from this app. No Fn key press is needed.", style="Muted.TLabel").pack(anchor="w", pady=(0, 7))
        row = ttk.Frame(system, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 5))
        self.win_lock_button = ttk.Button(row, text="Lock Windows key", command=self.toggle_windows_key_lock)
        self.win_lock_button.pack(side="left")
        self.windows_mode_button = ttk.Button(row, text="Windows layout", command=lambda: self.set_platform_mode("Windows"))
        self.windows_mode_button.pack(side="left", padx=(8, 0))
        self.mac_mode_button = ttk.Button(row, text="macOS layout", command=lambda: self.set_platform_mode("macOS"))
        self.mac_mode_button.pack(side="left", padx=(8, 0))
        self.mode_status = ttk.Label(system, text="", style="Muted.TLabel")
        self.mode_status.pack(anchor="w", pady=(3, 5))
        indicators = ttk.Frame(system, style="Card.TFrame")
        indicators.pack(fill="x", pady=(2, 7))
        self.win_lock_indicator = ttk.Label(indicators, text="WINDOWS KEY: UNLOCKED", style="Card.TLabel",
                                             font=("Segoe UI Semibold", 11), padding=(10, 7))
        self.win_lock_indicator.pack(side="left")
        self.layout_indicator = ttk.Label(indicators, text="Windows layout active", style="Card.TLabel",
                                           padding=(10, 7))
        self.layout_indicator.pack(side="left", padx=(8, 0))
        self.action_feedback = ttk.Label(system, text="Ready · software controls are shown here", style="Muted.TLabel")
        self.action_feedback.pack(anchor="w", pady=(0, 2))
        ttk.Label(system, text="The app cannot read the keyboard's Fn+Win lock light/state over USB; this indicator reports the app's own Windows-key lock only.", style="Muted.TLabel", wraplength=760).pack(anchor="w", pady=(3, 0))

        action_grid = ttk.Frame(system, style="Card.TFrame")
        action_grid.pack(fill="x")
        shortcuts = [
            ("Open Search", lambda: self._send_chord(0x5B, ord("S"))),
            ("Open Copilot", self._open_copilot),
            ("Open emoji picker", lambda: self._send_chord(0x5B, 0xBE)),
            ("Start screenshot", lambda: self._send_chord(0x5B, 0x10, ord("S"))),
            ("Previous track", lambda: self._tap_key(0xB1)),
            ("Play / pause", lambda: self._tap_key(0xB3)),
            ("Next track", lambda: self._tap_key(0xB0)),
            ("Mute", lambda: self._tap_key(0xAD)),
            ("Volume down", lambda: self._tap_key(0xAE)),
            ("Volume up", lambda: self._tap_key(0xAF)),
            ("Open display settings", lambda: self._open_uri("ms-settings:display")),
        ]
        for position, (label, action) in enumerate(shortcuts):
            ttk.Button(action_grid, text=label,
                       command=lambda name=label, callback=action: self._run_software_action(name, callback)).grid(
                           row=position // 6, column=position % 6, sticky="ew", padx=2, pady=2)
        for column in range(6):
            action_grid.columnconfigure(column, weight=1)
        self._refresh_software_status()

    def _run_software_action(self, label, action):
        try:
            succeeded = action()
            if succeeded is not False:
                self.action_feedback.configure(text=f"✓ {label} requested")
        except OSError as exc:
            self.action_feedback.configure(text=f"Could not run {label}.")
            messagebox.showerror("Software shortcut failed", str(exc), parent=self)

    def _send_chord(self, *keys):
        for key in keys:
            self.user32.keybd_event(key, 0, 0, 0)
        for key in reversed(keys):
            self.user32.keybd_event(key, 0, 0x0002, 0)
        return True

    def _tap_key(self, key):
        self.user32.keybd_event(key, 0, 0, 0)
        self.user32.keybd_event(key, 0, 0x0002, 0)
        return True

    def _open_uri(self, uri):
        shell = C.WinDLL("shell32", use_last_error=True)
        shell.ShellExecuteW.restype = C.c_void_p
        result = shell.ShellExecuteW(None, "open", uri, None, None, 1)
        if not result or result <= 32:
            messagebox.showerror("Could not open", f"Windows could not open {uri}", parent=self)
            return False
        return True

    def _open_copilot(self):
        self._open_uri("ms-copilot:")

    def _ensure_keyboard_hook(self):
        if self._hook_thread and self._hook_thread.is_alive():
            return
        self._hook_ready = threading.Event()
        self._hook_error = None
        self._hook_thread = threading.Thread(target=self._keyboard_hook_loop, name="KatanaKeyboardHook", daemon=True)
        self._hook_thread.start()
        if not self._hook_ready.wait(3):
            raise OSError("Keyboard hook thread did not start")
        if self._hook_error:
            raise self._hook_error

    def _keyboard_hook_loop(self):
        hook = None
        self._hook_thread_id = self.kernel32.GetCurrentThreadId()
        msg = MSG()
        # Create this thread's message queue before the UI thread posts WM_QUIT.
        self.user32.PeekMessageW(C.byref(msg), None, 0, 0, 0)
        try:
            hook = self.user32.SetWindowsHookExW(13, self._keyboard_hook_callback,
                                                  self.kernel32.GetModuleHandleW(None), 0)
            if not hook:
                self._hook_error = C.WinError(C.get_last_error())
                return
            self._keyboard_hook = hook
            self._hook_ready.set()
            while True:
                result = self.user32.GetMessageW(C.byref(msg), None, 0, 0)
                if result <= 0:
                    break
                self.user32.TranslateMessage(C.byref(msg))
                self.user32.DispatchMessageW(C.byref(msg))
        finally:
            self._release_mapped_keys()
            if hook:
                self.user32.UnhookWindowsHookEx(hook)
            self._keyboard_hook = None
            self._hook_thread_id = 0
            self._hook_ready.set()

    def _release_mapped_keys(self):
        extended = {0x5B, 0x5C, 0xA5}
        for mapped in self._mapped_keys_down.values():
            flags = 0x0002 | (0x0001 if mapped in extended else 0)
            self.user32.keybd_event(mapped, 0, flags, 0)
        self._mapped_keys_down.clear()

    def _refresh_keyboard_hook(self):
        if self.win_key_locked or self.platform_mode == "macOS":
            self._ensure_keyboard_hook()
        elif self._hook_thread and self._hook_thread.is_alive():
            self.user32.PostThreadMessageW(self._hook_thread_id, 0x0012, 0, 0)
            self._hook_thread.join(timeout=3)
            if self._hook_thread.is_alive():
                raise OSError("Keyboard hook thread did not stop cleanly")
            self._hook_thread = None

    def _keyboard_hook_proc(self, code, message, lparam):
        if code < 0:
            return self.user32.CallNextHookEx(self._keyboard_hook, code, message, lparam)
        event = C.cast(lparam, C.POINTER(KBDLLHOOKSTRUCT)).contents
        if event.flags & 0x10:  # allow software-injected actions through
            return self.user32.CallNextHookEx(self._keyboard_hook, code, message, lparam)
        vk = event.vkCode
        if self.win_key_locked and vk in (0x5B, 0x5C):
            return 1
        down = message in (0x0100, 0x0104)
        up = message in (0x0101, 0x0105)
        mapping = {0x5B: 0xA4, 0x5C: 0xA5, 0xA4: 0x5B, 0xA5: 0x5C}
        if self.platform_mode == "macOS" and vk in mapping and (down or up):
            if down:
                target = mapping[vk]
                self._mapped_keys_down[vk] = target
                flags = 0x0001 if target in (0x5B, 0x5C, 0xA5) else 0
                self.user32.keybd_event(target, 0, flags, 0)
            elif up:
                target = self._mapped_keys_down.pop(vk, mapping[vk])
                flags = 0x0002 | (0x0001 if target in (0x5B, 0x5C, 0xA5) else 0)
                self.user32.keybd_event(target, 0, flags, 0)
            return 1
        return self.user32.CallNextHookEx(self._keyboard_hook, code, message, lparam)

    def _refresh_software_status(self):
        if hasattr(self, "win_lock_button"):
            self.win_lock_button.configure(text="Unlock Windows key" if self.win_key_locked else "Lock Windows key")
        if hasattr(self, "windows_mode_button"):
            self.windows_mode_button.configure(style="SelectedEffect.TButton" if self.platform_mode == "Windows" else "TButton")
            self.mac_mode_button.configure(style="SelectedEffect.TButton" if self.platform_mode == "macOS" else "TButton")
        if hasattr(self, "mode_status"):
            lock_text = "locked" if self.win_key_locked else "unlocked"
            hook_text = "software hook active" if self._keyboard_hook else "default Windows keys"
            self.mode_status.configure(text=f"{self.platform_mode} layout · Windows key {lock_text} · {hook_text}; app must stay open")
        if hasattr(self, "win_lock_indicator"):
            self.win_lock_indicator.configure(
                text="WINDOWS KEY: LOCKED" if self.win_key_locked else "WINDOWS KEY: UNLOCKED",
                foreground="#10131b" if self.win_key_locked else TEXT,
                background="#6ee7a8" if self.win_key_locked else "#303747",
            )
            self.layout_indicator.configure(
                text=f"{self.platform_mode} layout active",
                foreground="#ffffff",
                background="#6d55bb" if self.platform_mode == "macOS" else "#303747",
            )

    def toggle_windows_key_lock(self):
        self.win_key_locked = not self.win_key_locked
        try:
            self._refresh_keyboard_hook()
            self._refresh_software_status()
            self.status.set("Windows key locked by the app." if self.win_key_locked else "Windows key unlocked.")
            self.action_feedback.configure(text="✓ Windows-key lock enabled" if self.win_key_locked else "✓ Windows-key lock disabled")
        except OSError as exc:
            self.win_key_locked = False
            self._refresh_software_status()
            messagebox.showerror("Windows key control failed", str(exc), parent=self)

    def set_platform_mode(self, mode):
        self.platform_mode = mode
        try:
            self._refresh_keyboard_hook()
            self._refresh_software_status()
            self.status.set(f"{mode} key layout enabled by the app.")
            self.action_feedback.configure(text=f"✓ {mode} layout active")
        except OSError as exc:
            self.platform_mode = "Windows"
            self._refresh_software_status()
            messagebox.showerror("Keyboard layout control failed", str(exc), parent=self)

    def _on_close(self):
        self.win_key_locked = False
        self.platform_mode = "Windows"
        try:
            self._refresh_keyboard_hook()
        except OSError:
            # Best effort cleanup if the message-loop thread has already failed.
            if self._keyboard_hook:
                self.user32.UnhookWindowsHookEx(self._keyboard_hook)
                self._keyboard_hook = None
            self._release_mapped_keys()
        self.destroy()

    def _slider(self, parent, label, variable, ends):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 15))
        ttk.Label(row, text=label, style="Card.TLabel", font=("Segoe UI Semibold", 11)).pack(anchor="w")
        line = ttk.Frame(row, style="Card.TFrame")
        line.pack(fill="x", pady=(5, 0))
        ttk.Label(line, text=ends[0], style="Muted.TLabel").pack(side="left")
        value = ttk.Label(line, text=f"Level {variable.get() + 1} / 5", style="Card.TLabel", width=12, anchor="center")
        value.pack(side="right")
        scale = ttk.Scale(line, from_=0, to=4, orient="horizontal", variable=variable)
        scale.pack(side="left", fill="x", expand=True, padx=10)
        ttk.Label(line, text=ends[1], style="Muted.TLabel").pack(side="right")
        variable.trace_add("write", lambda *_: self._slider_changed(variable, value))

    def _slider_changed(self, variable, value_label):
        value_label.configure(text=f"Level {int(round(variable.get())) + 1} / 5")
        if self._slider_job is not None:
            self.after_cancel(self._slider_job)
        self._slider_job = self.after(180, self._apply_slider_change)

    def _apply_slider_change(self):
        self._slider_job = None
        self.apply()

    def _refresh_effect_buttons(self):
        for effect_id, button in self.effect_buttons.items():
            button.configure(style="SelectedEffect.TButton" if effect_id == self.effect.get() else "Effect.TButton")

    def _refresh_power_buttons(self):
        self.power_state.configure(text="Lights are on" if self.lights_on else "Lights are off")
        self.on_button.state(["pressed"] if self.lights_on else ["!pressed"])
        self.off_button.state(["pressed"] if not self.lights_on else ["!pressed"])

    def choose_effect(self, effect):
        self.effect.set(effect)
        self._refresh_effect_buttons()
        self.apply()

    def light_off(self):
        self.lights_on = False
        self._refresh_power_buttons()
        try:
            speed = int(round(self.speed.get()))
            # Support both firmware off paths: zero brightness and its off mode.
            self.hid.send(self.effect.get(), speed, 0)
            self.hid.send(1, speed, 0)
            self._best_effort_output_report(1, speed, 0)
            self.apply()
        except OSError as exc:
            self.status.set("Could not turn the backlight off.")
            messagebox.showerror("Keyboard lighting failed", str(exc), parent=self)

    def light_on(self):
        self.lights_on = True
        self._refresh_power_buttons()
        try:
            # Wake from the keyboard's off state with steady mode, then restore the
            # effect and brightness selected in the app.
            speed = int(round(self.speed.get()))
            brightness = max(1, int(round(self.brightness.get())))
            self.hid.send(0, speed, brightness)
            self._best_effort_output_report(0, speed, brightness)
            self.status.set("Backlight wake command sent; restoring selected effect…")
            self.after(120, self._resume_selected_lighting)
        except OSError as exc:
            self.lights_on = False
            self._refresh_power_buttons()
            self.status.set("Could not turn the backlight on.")
            messagebox.showerror("Keyboard lighting failed", str(exc), parent=self)

    def _resume_selected_lighting(self):
        if self.winfo_exists() and self.lights_on:
            if self.apply():
                self._best_effort_output_report(self.effect.get(), int(round(self.speed.get())),
                                                int(round(self.brightness.get())))

    def _best_effort_output_report(self, effect, speed, brightness):
        try:
            self.hid.send(effect, speed, brightness, output_report=True)
            return True
        except OSError:
            # The Feature report remains the primary control path. Some revisions
            # advertise Output reports but ignore them; keep trying the Feature path.
            return False

    def apply(self):
        effect = self.effect.get()
        speed = int(round(self.speed.get()))
        brightness = int(round(self.brightness.get())) if self.lights_on else 0
        try:
            # Mode 0 is the steady effect. Mode 1 is reserved here for backlight off.
            # Keep the chosen effect so Light On restores it.
            self.hid.send(effect if self.lights_on else 1, speed, brightness)
            STATE_FILE.write_text(json.dumps({"effect": effect, "speed": speed, "brightness": int(round(self.brightness.get())), "lights_on": self.lights_on}, indent=2), encoding="utf-8")
            state = "lights on" if self.lights_on else "lights off"
            self.status.set(f"Sent Effect {self.effect.get() - 1:02d} · speed {speed + 1}/5 · {state} over USB.")
            return True
        except OSError as exc:
            self.status.set("Could not apply settings.")
            messagebox.showerror("Keyboard control failed", str(exc), parent=self)
            return False


if __name__ == "__main__":
    KatanaCompanion().mainloop()
