"""Android app (Kivy): pick audio -> aligner API -> save JSON + word-by-word Arabic .lrc."""
import threading
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.utils import platform

from lrc_core import build_lrc, call_aligner, save_json, save_lrc


def out_dirs():
    """Preferred: public Download folder; fallback: app-specific storage."""
    dirs = []
    if platform == "android":
        dirs.append(Path("/storage/emulated/0/Download/QuranAligner"))
        try:
            from android.storage import app_storage_path  # type: ignore
            dirs.append(Path(app_storage_path()))
        except Exception:
            pass
    dirs.append(Path.home() / "QuranAligner")
    return dirs


class Root(BoxLayout):
    def __init__(self, **kw):
        super().__init__(orientation="vertical", padding=12, spacing=10, **kw)
        self.audio = None
        self.add_widget(Label(text="Quran Aligner → LRC", size_hint_y=None, height=48, font_size="20sp"))
        self.pick = Button(text="Choose audio file", size_hint_y=None, height=56, on_release=self.choose)
        self.add_widget(self.pick)
        self.sel = Label(text="No file selected", size_hint_y=None, height=40, shorten=True)
        self.add_widget(self.sel)
        self.run = Button(text="Align → JSON + LRC", size_hint_y=None, height=56,
                          disabled=True, on_release=self.start)
        self.add_widget(self.run)
        self.pb = ProgressBar(max=1, value=0, size_hint_y=None, height=12)
        self.add_widget(self.pb)
        sv = ScrollView()
        self.log = Label(text="", size_hint_y=None, halign="left", valign="top")
        self.log.bind(width=lambda *_: setattr(self.log, "text_size", (self.log.width, None)),
                      texture_size=lambda *_: setattr(self.log, "height", self.log.texture_size[1]))
        sv.add_widget(self.log)
        self.add_widget(sv)
        self._anim = None

    def say(self, msg):
        Clock.schedule_once(lambda dt: setattr(self.log, "text", self.log.text + msg + "\n"))

    def choose(self, *_):
        if platform == "android":
            try:
                from android.permissions import Permission, request_permissions  # type: ignore
                request_permissions([Permission.READ_EXTERNAL_STORAGE, "android.permission.READ_MEDIA_AUDIO"])
            except Exception:
                pass
        try:
            from plyer import filechooser
            filechooser.open_file(on_selection=self.selected, filters=[["Audio", "*.mp3", "*.wav", "*.m4a", "*.ogg", "*.flac", "*.aac", "*.opus"]])
        except Exception as e:
            self.say(f"File picker error: {e}")

    def selected(self, sel):
        if sel:
            self.audio = sel[0]
            Clock.schedule_once(lambda dt: self._after_select())

    def _after_select(self):
        self.sel.text = Path(self.audio).name
        self.run.disabled = False

    def start(self, *_):
        self.run.disabled = self.pick.disabled = True
        self._anim = Clock.schedule_interval(lambda dt: setattr(self.pb, "value", (self.pb.value + 0.03) % 1), 0.1)
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        try:
            data = call_aligner(self.audio, log=self.say)
            lrc = build_lrc(data, log=self.say)
            name = Path(self.audio).stem
            for d in out_dirs():
                try:
                    d.mkdir(parents=True, exist_ok=True)
                    save_json(data, d / f"{name}.json")
                    save_lrc(lrc, d / f"{name}.lrc")
                    self.say(f"Saved:\n{d / (name + '.json')}\n{d / (name + '.lrc')}")
                    break
                except Exception as e:
                    self.say(f"Could not write to {d}: {e}")
            else:
                self.say("ERROR: could not save files anywhere.")
        except Exception as e:
            self.say(f"ERROR: {e}")
        finally:
            Clock.schedule_once(lambda dt: self.finish())

    def finish(self):
        if self._anim:
            self._anim.cancel()
        self.pb.value = 0
        self.run.disabled = self.pick.disabled = False


class QuranAlignerApp(App):
    title = "Quran Aligner LRC"

    def build(self):
        Window.clearcolor = (0.08, 0.09, 0.11, 1)
        return Root()


if __name__ == "__main__":
    QuranAlignerApp().run()
