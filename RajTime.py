import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import json
import os
import pystray
from PIL import Image
from playsound import playsound
from datetime import datetime, timedelta

# ---------------- Configuration ----------------
SETTINGS_FILE = "settings.json"
SOUNDS_DIR = "sounds"
NORMAL_SOUND = os.path.join(SOUNDS_DIR, "shinobu_moshi_moshi.mp3")
LOUD_SOUND = os.path.join(SOUNDS_DIR, "madarauchiha_wake_up.mp3")
APP_ICON = "app_icon.ico"  # Make sure your .ico file is in the same folder

# ---------------- Utility functions ----------------
def load_settings():
    default = {
        "mode": None,
        "work_interval_h": 2,
        "free_interval_h": 1,
        "running": False
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                s = json.load(f)
            default.update(s)
        except Exception:
            pass
    return default


def save_settings(s):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(s, f, indent=2)


def play_sound(path):
    """Play sound without blocking the UI."""
    if not os.path.exists(path):
        return
    try:
        threading.Thread(target=lambda: playsound(path), daemon=True).start()
    except Exception as e:
        print("Sound play error:", e)


# ---------------- Reminder Manager ----------------
class ReminderManager:
    def __init__(self, app):
        self.app = app
        self._stop_event = threading.Event()
        self._timer_thread = None
        self.next_time = None

    def start(self, interval_hours):
        """Start schedule repeating every interval_hours (float)."""
        self.stop()
        self._stop_event.clear()
        self._timer_thread = threading.Thread(target=self._run_loop, args=(interval_hours,), daemon=True)
        self._timer_thread.start()

    def stop(self):
        if self._timer_thread and self._timer_thread.is_alive():
            self._stop_event.set()
            self._timer_thread.join(timeout=0.1)
        self._timer_thread = None
        self.next_time = None

    def _run_loop(self, interval_hours):
        interval_seconds = interval_hours * 3600
        self.next_time = datetime.now() + timedelta(seconds=interval_seconds)
        while not self._stop_event.is_set():
            now = datetime.now()
            remaining = (self.next_time - now).total_seconds()
            if remaining <= 0:
                self.app.show_reminder_popup()
                self.next_time = datetime.now() + timedelta(seconds=interval_seconds)
            time.sleep(1)

    def snooze_once_after(self, minutes=5):
        threading.Thread(target=self._snooze_worker, args=(minutes,), daemon=True).start()

    def _snooze_worker(self, minutes):
        time.sleep(minutes * 60)
        self.app.root.after(0, self.app.show_strong_reminder)


# ---------------- Main App Class ----------------
class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Raj's Time - Work & Break Reminder")
        self.root.geometry("400x300")
        self.root.resizable(False, False)

        # Set custom icon if available
        if os.path.exists(APP_ICON):
            try:
                self.root.iconbitmap(APP_ICON)
            except Exception as e:
                print("Icon load error:", e)

        self.settings = load_settings()
        self.reminder = ReminderManager(self)
        self._build_ui()

        # Restore running state if active
        if self.settings.get("running"):
            mode = self.settings.get("mode")
            interval = self.settings.get("work_interval_h", 2) if mode == "Work" else self.settings.get("free_interval_h", 1)
            self.root.after(500, lambda: self.start_reminders(mode, interval, save=False))

    # ---------------- UI ----------------
    def _build_ui(self):
        frame = ttk.Frame(self.root, padding=10)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="💻 Raj'Time", font=("Segoe UI", 18, "bold")).pack(pady=(5, 10))
        ttk.Label(frame, text="What are you doing now?", font=("Segoe UI", 12)).pack(pady=5)

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Work", command=self._on_work).grid(row=0, column=0, padx=8)
        ttk.Button(btn_frame, text="Free Time", command=self._on_free).grid(row=0, column=1, padx=8)

        self.status_var = tk.StringVar(value="Status: Not running")
        ttk.Label(frame, textvariable=self.status_var).pack(pady=(15, 5))

        control_frame = ttk.Frame(frame)
        control_frame.pack(pady=6)
        self.stop_btn = ttk.Button(control_frame, text="Stop", command=self._on_stop, state="disabled")
        self.stop_btn.grid(row=0, column=0, padx=6)
        self.settings_btn = ttk.Button(control_frame, text="Settings", command=self._open_settings)
        self.settings_btn.grid(row=0, column=1, padx=6)

        self.next_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.next_var, foreground="gray").pack(pady=(8, 0))
        ttk.Label(frame, text="Snooze = 5 min. Popups stay until closed.", font=("Segoe UI", 8)).pack(side="bottom", pady=6)

    # ---------------- Mode Selection ----------------
    def _on_work(self):
        win = tk.Toplevel(self.root)
        win.title("Set break interval (hours)")
        win.geometry("280x230")
        ttk.Label(win, text="Remind me every:", font=("Segoe UI", 11)).pack(pady=8)

        options = [0.5, 1, 2, 3, 4]
        var = tk.DoubleVar(value=self.settings.get("work_interval_h", 2))
        for opt in options:
            label = f"{int(opt*60)} min" if opt < 1 else f"{int(opt)} hour{'s' if opt>1 else ''}"
            ttk.Radiobutton(win, text=label, variable=var, value=opt).pack(anchor="w", padx=18)

        def start():
            h = var.get()
            self.settings["work_interval_h"] = h
            save_settings(self.settings)
            self.start_reminders("Work", h)
            win.destroy()

        ttk.Button(win, text="Start Work Mode", command=start).pack(pady=10)

    def _on_free(self):
        h = self.settings.get("free_interval_h", 1)
        self.start_reminders("Free", h)
        messagebox.showinfo("Started", "Free time mode started: reminders every 1 hour.")

    # ---------------- Settings & Control ----------------
    def _on_stop(self):
        self.reminder.stop()
        self.settings["running"] = False
        save_settings(self.settings)
        self.stop_btn.config(state="disabled")
        self.status_var.set("Status: Not running")
        self.next_var.set("")

    def _open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Settings")
        win.geometry("320x200")
        ttk.Label(win, text="Settings", font=("Segoe UI", 12)).pack(pady=8)
        frm = ttk.Frame(win, padding=8)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Free time interval (hours):").grid(row=0, column=0, sticky="w")
        free_var = tk.DoubleVar(value=self.settings.get("free_interval_h", 1))
        ttk.Spinbox(frm, from_=0.25, to=8.0, increment=0.25, textvariable=free_var, width=6).grid(row=0, column=1, sticky="e")

        ttk.Label(frm, text="Work mode interval (hours):").grid(row=1, column=0, sticky="w", pady=(8,0))
        work_var = tk.DoubleVar(value=self.settings.get("work_interval_h", 2))
        ttk.Spinbox(frm, from_=0.25, to=8.0, increment=0.25, textvariable=work_var, width=6).grid(row=1, column=1, sticky="e", pady=(8,0))

        def save():
            self.settings["free_interval_h"] = float(free_var.get())
            self.settings["work_interval_h"] = float(work_var.get())
            save_settings(self.settings)
            win.destroy()
            messagebox.showinfo("Settings", "Settings saved successfully.")

        ttk.Button(frm, text="Save", command=save).grid(row=3, column=0, columnspan=2, pady=14)

    # ---------------- Reminder Logic ----------------
    def start_reminders(self, mode, interval_h, save=True):
        self.reminder.start(interval_h)
        self.settings["mode"] = mode
        self.settings["running"] = True
        if save:
            save_settings(self.settings)
        self.stop_btn.config(state="normal")
        self.status_var.set(f"Status: {mode} — every {interval_h} hour(s)")
        self._start_next_time_updater()

    def _start_next_time_updater(self):
        def updater():
            if self.reminder.next_time:
                nt = self.reminder.next_time.strftime("%Y-%m-%d %H:%M:%S")
                self.next_var.set(f"Next reminder at: {nt}")
            else:
                self.next_var.set("")
            if self.settings.get("running"):
                self.root.after(1000, updater)
        self.root.after(1000, updater)

    def show_reminder_popup(self):
        self.root.after(0, self._create_popup)

    # ---------------- Sliding Popup (bottom-right, stays until clicked) ----------------
    def _create_popup(self):
        popup = tk.Toplevel(self.root)
        popup.title("Break Reminder")
        popup.grab_set()  # lock until user clicks
        popup.attributes("-topmost", True)
        popup.resizable(False, False)

        # Size & bottom-right animation
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width, height = 300, 150
        x = screen_width - width - 20
        y = screen_height
        popup.geometry(f"{width}x{height}+{x}+{y}")

        ttk.Label(popup, text="💡 Time for a short break!", font=("Segoe UI", 11, "bold")).pack(pady=(16, 4))
        ttk.Label(popup, text="Relax your eyes or stretch for a bit.", font=("Segoe UI", 9)).pack(pady=(0, 10))

        btn_frame = ttk.Frame(popup)
        btn_frame.pack(pady=6)

        def snooze():
            popup.destroy()
            self.reminder.snooze_once_after(minutes=5)

        def ok():
            popup.destroy()

        ttk.Button(btn_frame, text="Snooze 5 min", command=snooze).grid(row=0, column=0, padx=8)
        ttk.Button(btn_frame, text="OK", command=ok).grid(row=0, column=1, padx=8)

        play_sound(NORMAL_SOUND)

        # Animate upward slide
        def slide_up():
            nonlocal y
            if y <= screen_height - height - 80:
                return
            y -= 10
            popup.geometry(f"{width}x{height}+{x}+{y}")
            popup.after(5, slide_up)
        slide_up()

        # Repeat reminder every 60 seconds if not closed
        def remind_again():
            if popup.winfo_exists():
                play_sound(NORMAL_SOUND)
                self.root.after(60000, remind_again)
        self.root.after(60000, remind_again)

    # ---------------- Second Popup (center, loud) ----------------
    def show_strong_reminder(self):
        popup = tk.Toplevel(self.root)
        popup.title("🚨 Urgent Break Reminder")
        popup.attributes("-topmost", True)
        popup.configure(bg="#ffe6e6")
        popup.resizable(False, False)

        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width, height = 350, 180
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        popup.geometry(f"{width}x{height}+{x}+{y}")

        ttk.Label(popup, text="🚨 Time for a break (again)!", font=("Segoe UI", 12, "bold")).pack(pady=(20, 6))
        ttk.Label(popup, text="You snoozed earlier — take a rest now.", font=("Segoe UI", 10)).pack(pady=(0, 10))

        def stop_alert():
            popup.destroy()

        ttk.Button(popup, text="Okay, taking break", command=stop_alert).pack(pady=8)
        play_sound(LOUD_SOUND)

        # Flashing background
        def flash_window():
            current = popup.cget("bg")
            new_color = "#ffcccc" if current == "#ffe6e6" else "#ffe6e6"
            popup.configure(bg=new_color)
            popup.after(400, flash_window)
        flash_window()

    # ---------------- Tray System ----------------
    def setup_tray_icon(self):
        try:
            image = Image.open(APP_ICON)
        except Exception:
            image = Image.new("RGB", (64, 64), color=(100, 149, 237))

        def on_show(icon, item):
            self.root.after(0, self.show_window)

        def on_exit(icon, item):
            icon.stop()
            self.root.after(0, self.exit_app)

        menu = pystray.Menu(
            pystray.MenuItem("Show App", on_show),
            pystray.MenuItem("Exit", on_exit)
        )

        self.tray_icon = pystray.Icon("FocusTime", image, "FocusTime", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide_to_tray(self):
        self.root.withdraw()
        messagebox.showinfo(
            "FocusTime",
            "App is now running in the background.\nRight-click the tray icon to reopen or exit."
        )
        self.setup_tray_icon()

    def exit_app(self):
        self.reminder.stop()
        self.settings["running"] = False
        save_settings(self.settings)
        self.root.destroy()

    def on_close(self):
        if messagebox.askyesno("Rajdeep", "Do you want to keep the app running in the background?"):
            self.hide_to_tray()
        else:
            self.exit_app()


# ---------------- Run the App ----------------
if __name__ == "__main__":
    if not os.path.exists(SOUNDS_DIR):
        os.makedirs(SOUNDS_DIR)
    root = tk.Tk()
    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
