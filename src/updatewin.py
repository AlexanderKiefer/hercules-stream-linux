"""updatewin.py — update window: updatewin.py <current version> [<latest version>]

Its own process, so neither the tray nor the device loop waits for the download.
"""
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk

import configui
import daemonctl
import updates
from i18n import T


class UpdateWindow:
    def __init__(self, root, current, latest=None):
        self.root, self.current, self.latest = root, current, latest
        self.appimage = os.environ.get("APPIMAGE")
        self.q = queue.Queue()                       # results of the worker thread
        root.title("Hercules Stream 200 XLR")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        f = ttk.Frame(root, padding=18)
        f.pack()
        self.head = ttk.Label(f, font=("TkDefaultFont", 14, "bold"))
        self.head.pack(anchor="w", pady=(0, 8))
        self.text = ttk.Label(f, wraplength=460, justify="left")
        self.text.pack(anchor="w", pady=(0, 12))
        self.bar = ttk.Progressbar(f, length=460, maximum=1.0)
        self.buttons = ttk.Frame(f)
        self.buttons.pack(fill="x", side="bottom")
        try:
            from PIL import ImageTk
            self.icon = ImageTk.PhotoImage(configui.app_icon(48))
            root.iconphoto(True, self.icon)
        except Exception:                            # only decoration
            pass
        self.busy = False
        if latest:
            self.offer()
        else:
            self.show(T("Searching for updates…"), T("Installed: %s") % current)
            self.work(updates.latest_release_version, self.searched)
        self.poll()

    def show(self, head, text, *buttons):
        self.head.config(text=head)
        self.text.config(text=text)
        self.bar.pack_forget()
        for w in self.buttons.winfo_children():
            w.destroy()
        for label, do in buttons:                     # the first one is the main button, on the right
            ttk.Button(self.buttons, text=label, command=do).pack(side="right", padx=(8, 0))

    # ---- worker thread; Tk is only touched here in the window's own thread

    def work(self, job, then):
        def run():
            try:
                self.q.put((then, job(), None))
            except Exception as e:
                print("update: %r" % e, file=sys.stderr, flush=True)
                self.q.put((then, None, e))
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        try:
            while True:
                then, result, error = self.q.get_nowait()
                then(result, error)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    # ---- steps

    def searched(self, latest, error):
        if error or not latest:
            self.show(T("The search failed"), T("Is the computer online?"), (T("Close"), self.close),
                      (T("Open the download page"), updates.open_page))
        elif not updates.newer(latest, self.current):
            self.show(T("No update available"), T("Installed: %s. Latest version: %s.") % (self.current, latest),
                      (T("Close"), self.close))
        else:
            self.latest = latest
            updates.found(latest)
            self.offer()

    def offer(self):
        self.show(T("Update available: %s") % self.latest,
                  T("Installed: %s. Your settings are kept.") % self.current,
                  (T("Update now"), self.start), (T("Not now"), self.close), (T("Skip this version"), self.skip))
        ttk.Button(self.buttons, text=T("What is new?"), command=updates.open_page).pack(side="left", padx=(0, 24))

    def skip(self):
        updates.skip(self.latest)
        self.close()

    def start(self):
        if not self.appimage:                        # source checkout: git pull is up to the user
            updates.open_page()
            self.close()
            return
        self.busy = True
        self.show(T("Loading %s…") % self.latest, T("The Hercules keeps working meanwhile."))
        self.bar.pack(anchor="w", pady=(0, 4))
        self.work(lambda: updates.download_latest_appimage(
            self.appimage, progress=lambda part: self.q.put((self.progress, part, None))), self.loaded)

    def progress(self, part, _error):
        self.bar.config(value=part)

    def loaded(self, tag, error):
        self.busy = False
        if error:
            self.show(T("The update failed"), T("Nothing was changed. You can try again or load the file yourself."),
                      (T("Try again"), self.start), (T("Close"), self.close),
                      (T("Open the download page"), updates.open_page))
        else:
            self.show(T("%s is installed") % tag, T("It is used after a restart. The sound stops for a moment."),
                      (T("Restart now"), self.restart), (T("Later"), self.close))

    def restart(self):
        if updates.relaunch(daemonctl.daemon_pid(), self.appimage):
            self.close()

    def close(self):
        if not self.busy:                            # the download cannot be interrupted halfway
            self.root.destroy()


if __name__ == "__main__":
    lock = daemonctl.only_window("update")
    if lock is None:                                 # already open
        sys.exit()
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except tk.TclError:
        pass
    UpdateWindow(root, *sys.argv[1:3])
    daemonctl.bring_up(root)
    root.mainloop()
