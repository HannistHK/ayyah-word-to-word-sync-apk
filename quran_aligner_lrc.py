#!/usr/bin/env python3
"""Desktop GUI: audio -> aligner API -> JSON + word-by-word Arabic .lrc.  pip install requests"""
import json
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from lrc_core import API_URL, build_lrc, call_aligner, save_json, save_lrc


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Quran Aligner → JSON → LRC")
        self.geometry("720x500")
        self.q = queue.Queue()
        self.audio, self.outdir, self.name = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.url, self.token, self.ttl = tk.StringVar(value=API_URL), tk.StringVar(), tk.StringVar()

        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        pad = {"padx": 8, "pady": 4}

        def row(r, label, var, browse=None, show=None):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", **pad)
            ttk.Entry(f, textvariable=var, show=show).grid(row=r, column=1, sticky="ew", **pad)
            if browse:
                ttk.Button(f, text="Browse…", command=browse).grid(row=r, column=2, **pad)

        row(0, "Audio file", self.audio, self.pick_audio)
        row(1, "Output folder", self.outdir, self.pick_outdir)
        row(2, "Output name", self.name)
        row(3, "API endpoint", self.url)
        row(4, "HF token (optional)", self.token, show="•")
        row(5, "LRC title (optional)", self.ttl)
        bar = ttk.Frame(f)
        bar.grid(row=6, column=0, columnspan=3, sticky="ew", pady=8)
        self.b1 = ttk.Button(bar, text="Align audio  →  JSON + LRC", command=self.run_full)
        self.b1.pack(side="left", padx=4)
        self.b2 = ttk.Button(bar, text="Convert existing JSON → LRC…", command=self.run_convert)
        self.b2.pack(side="left", padx=4)
        self.pb = ttk.Progressbar(f, mode="indeterminate")
        self.pb.grid(row=7, column=0, columnspan=3, sticky="ew", **pad)
        self.log = tk.Text(f, height=12, wrap="word", state="disabled")
        self.log.grid(row=8, column=0, columnspan=3, sticky="nsew", **pad)
        f.rowconfigure(8, weight=1)
        self.after(100, self.poll)

    def pick_audio(self):
        p = filedialog.askopenfilename(filetypes=[("Audio", "*.mp3 *.wav *.m4a *.ogg *.flac *.aac *.opus"), ("All", "*.*")])
        if p:
            self.audio.set(p)
            self.outdir.set(self.outdir.get() or str(Path(p).parent))
            self.name.set(Path(p).stem)

    def pick_outdir(self):
        p = filedialog.askdirectory()
        if p:
            self.outdir.set(p)

    def write(self, m):
        self.q.put(("log", m))

    def poll(self):
        try:
            while True:
                k, v = self.q.get_nowait()
                if k == "log":
                    self.log.config(state="normal"); self.log.insert("end", v + "\n")
                    self.log.see("end"); self.log.config(state="disabled")
                else:
                    self.pb.stop(); self.b1.config(state="normal"); self.b2.config(state="normal")
                    (messagebox.showinfo if k == "done" else messagebox.showerror)("Done" if k == "done" else "Error", v)
        except queue.Empty:
            pass
        self.after(100, self.poll)

    def busy(self):
        self.b1.config(state="disabled"); self.b2.config(state="disabled"); self.pb.start(12)

    def run_full(self):
        a = self.audio.get().strip()
        if not a or not Path(a).is_file():
            return messagebox.showwarning("Audio", "Please choose an audio file.")
        out = Path(self.outdir.get().strip() or Path(a).parent)
        self.busy()
        threading.Thread(target=self._full, daemon=True, args=(
            a, out, self.name.get().strip() or Path(a).stem, self.url.get().strip() or API_URL,
            self.token.get().strip() or None, self.ttl.get().strip() or None)).start()

    def _full(self, a, out, name, url, token, title):
        try:
            out.mkdir(parents=True, exist_ok=True)
            data = call_aligner(a, url, token, self.write)
            save_json(data, out / f"{name}.json"); self.write(f"Saved JSON → {out / (name + '.json')}")
            save_lrc(build_lrc(data, title, self.write), out / f"{name}.lrc")
            self.write(f"Saved LRC  → {out / (name + '.lrc')}")
            self.q.put(("done", f"Finished.\n\n{out / (name + '.json')}\n{out / (name + '.lrc')}"))
        except Exception as e:
            self.write(f"ERROR: {e}"); self.q.put(("error", str(e)))

    def run_convert(self):
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if not p:
            return
        self.busy()
        threading.Thread(target=self._conv, daemon=True, args=(Path(p), self.ttl.get().strip() or None)).start()

    def _conv(self, p, title):
        try:
            l = p.with_suffix(".lrc")
            save_lrc(build_lrc(json.loads(p.read_text(encoding="utf-8")), title, self.write), l)
            self.write(f"Saved LRC → {l}"); self.q.put(("done", f"Finished.\n\n{l}"))
        except Exception as e:
            self.write(f"ERROR: {e}"); self.q.put(("error", str(e)))


if __name__ == "__main__":
    App().mainloop()
