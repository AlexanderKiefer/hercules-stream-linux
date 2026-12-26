"""welcome.py — window at the start: which sound devices to select, and where the quick guide is.

Started by firstrun.welcome() as its own process, at every start until the user ticks "Do not show
this again". It only shows what is selected and changes no sound setting.
"""
import os
import sys
import tkinter as tk
from tkinter import ttk

import audio
import configui
import daemonctl
import firstrun
import themes
from i18n import T


class Welcome:
    def __init__(self, root):
        self.th = themes.use(root)
        self.root, self.parent = root, os.getppid()
        root.title("Hercules Stream 200 XLR")
        root.resizable(False, False)
        f = ttk.Frame(root, padding=18)
        f.pack()
        head = ttk.Frame(f)
        head.pack(anchor="w", pady=(0, 10))
        try:
            from PIL import ImageTk
            self.icon = ImageTk.PhotoImage(configui.app_icon(48))
            root.iconphoto(True, self.icon)
            ttk.Label(head, image=self.icon).pack(side="left", padx=(0, 12))
        except Exception:                            # only decoration
            pass
        ttk.Label(head, text=T("Your Hercules is ready"), font=("TkDefaultFont", 14, "bold")).pack(side="left")

        def line(text, pady=(0, 10), **kw):
            ttk.Label(f, text=text, wraplength=520, justify="left", **kw).pack(anchor="w", pady=pady)

        line(T("Please select these two devices in the sound settings of Linux:"))
        grid = ttk.Frame(f)
        grid.pack(anchor="w", padx=12, pady=(0, 10))
        self.state = []
        for r, (kind, name) in enumerate(((T("Output"), firstrun.WANT[0]), (T("Input"), firstrun.WANT[1]))):
            ttk.Label(grid, text=kind).grid(row=r, column=0, sticky="w", padx=(0, 16), pady=2)
            ttk.Label(grid, text=name, font=("TkDefaultFont", 10, "bold")).grid(row=r, column=1, sticky="w")
            self.state.append(ttk.Label(grid))
            self.state[r].grid(row=r, column=2, sticky="w", padx=(16, 0))
        line(T("In Discord, select %s as microphone too.") % firstrun.WANT[1])
        line(T("The input \"Multichannel\" is not only your microphone: it also carries games and system sound."))
        line(T("This program does not change these settings itself."), foreground=self.th.muted)

        self.hide = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text=T("Do not show this again"), variable=self.hide).pack(anchor="w", pady=(4, 12))
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text=T("Open the quick guide"), command=self.guide).pack(side="left")
        ttk.Button(bar, text="OK", command=self.close).pack(side="right")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.update()

    def update(self):
        """Follows the sound settings while the window is open; closes when the program ends."""
        if os.getppid() != self.parent:
            self.root.destroy()
            return
        for lab, now, want in zip(self.state, firstrun.selected_devices(), firstrun.WANT):
            good = now == want
            lab.config(text="✓ " + T("selected") if good else T("please select"),
                       foreground=self.th.ok if good else self.th.warn)
        self.root.after(1500, self.update)

    def guide(self):
        import subprocess
        try:
            subprocess.Popen(["xdg-open", configui.guide_url()], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def close(self):
        if self.hide.get():
            firstrun.welcome_seen()
        self.root.destroy()


if __name__ == "__main__":
    if audio.toml is None:
        sys.exit("needs Python 3.11+ (tomllib)")
    lock = daemonctl.only_window("welcome")
    if lock is None:
        sys.exit()
    root = tk.Tk()
    Welcome(root)
    daemonctl.bring_up(root, lambda: True)       # the settings window opens at the same time
    root.mainloop()
