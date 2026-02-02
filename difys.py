import os
import warnings
import customtkinter as ctk
import tkinter as tk
from tkinter import colorchooser, simpledialog
import time, threading, json, ctypes, os, random, sys, winsound
import keyboard  
import pydirectinput 

# Подавление уведомлений
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1" 
warnings.filterwarnings("ignore", category=DeprecationWarning) 

try:
    import pygame
    PYGAME_READY = True
except ImportError:
    PYGAME_READY = False

pydirectinput.PAUSE = 0
if PYGAME_READY:
    pygame.mixer.init()

# Фикс ID процесса для корректного отображения иконки в панели задач
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Difys.Macro.v2")
except: pass

# --- Конфигурация ---
APP_DATA_PATH = os.path.join(os.environ['APPDATA'], "Difys")
CONF_DIR = os.path.join(APP_DATA_PATH, "configs")
BIND_FILE = os.path.join(APP_DATA_PATH, "binds.json")
SETT_FILE = os.path.join(APP_DATA_PATH, "settings.json")

def get_res(path):
    try: base = sys._MEIPASS
    except: base = os.path.abspath(".")
    return os.path.join(base, path)

SND_START, SND_END = get_res("start.wav"), get_res("end.wav")
ICON_PATH = get_res("bat.ico")

for d in [CONF_DIR]: 
    if not os.path.exists(d): os.makedirs(d)

class MacroEngine:
    def __init__(self, volume_ref):
        self.running, self.abort, self.volume_ref = False, False, volume_ref

    def play(self, path):
        if os.path.exists(path) and PYGAME_READY:
            try:
                s = pygame.mixer.Sound(path)
                s.set_volume(self.volume_ref())
                s.play()
            except: pass
        elif os.path.exists(path):
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)

    def execute(self, script):
        if self.running: self.abort = True; return
        self.running, self.abort = True, False
        self.play(SND_START)
        threading.Thread(target=self.run_sequence, args=(script,), daemon=True).start()

    def run_sequence(self, sequence):
        for action in sequence:
            if self.abort: break
            if action.get('type') == "Цикл":
                try: count = int(action.get('value', 1))
                except: count = 1
                for _ in range(count):
                    if self.abort: break
                    self.run_sequence(action.get('items', []))
            else: self.run_cmd(action)
        self.running = False
        if not self.abort: self.play(SND_END)

    def run_cmd(self, action):
        cmd, val = action.get('type'), str(action.get('value', '')).lower()
        try:
            if cmd == "Клавиша" and val: pydirectinput.press(val)
            elif cmd == "Пауза" and val: time.sleep(float(val.replace(',', '.')))
            elif cmd == "ЛКМ": pydirectinput.click(button='left')
            elif cmd == "ПКМ": pydirectinput.click(button='right')
        except: pass

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("Dark")
        self.settings = self.load_settings()
        self.accent_color = self.settings.get("accent", "#E11D48")
        self.volume = self.settings.get("volume", 0.5)
        
        # Маскировка в диспетчере (Title процесса)
        self.title("Host Process for Windows Services")
        
        # Установка иконки
        if os.path.exists(ICON_PATH):
            self.iconbitmap(ICON_PATH)
            self.after(200, lambda: self.iconbitmap(ICON_PATH))

        w, h = 1300, 850
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth()-w)//2}+{(self.winfo_screenheight()-h)//2}")
        self.overrideredirect(True)
        self.configure(fg_color="#050505")
        
        self.engine = MacroEngine(lambda: self.volume)
        self.active_binds = self.load_binds()
        self.recording_bind_for = None
        self.current_file = None
        self.macro_script = []
        self.color_buttons = {}

        self.setup_layout()
        self.refresh_configs()
        
        self.after(10, self.apply_winapi_fixes)
        if self.settings.get("anti_spy", False): 
            self.after(100, lambda: self.set_anti_spy(True))
            
        keyboard.on_press(self.handle_input)

    def load_settings(self):
        if os.path.exists(SETT_FILE):
            try: return json.load(open(SETT_FILE, "r"))
            except: pass
        return {"accent": "#E11D48", "anti_spy": False, "volume": 0.5}

    def save_settings(self):
        self.settings.update({"volume": self.volume, "accent": self.accent_color})
        with open(SETT_FILE, "w") as f: json.dump(self.settings, f)

    def apply_winapi_fixes(self):
        try:
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, ctypes.windll.user32.GetWindowLongW(hwnd, -20) | 0x00040000)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        except: pass

    def set_anti_spy(self, state):
        self.settings["anti_spy"] = state
        self.save_settings()
        try:
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            # Скрытие от записи экрана
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11 if state else 0)
            
            # Убирание из панели задач (ToolWindow стиль)
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if state: style |= WS_EX_TOOLWINDOW
            else: style &= ~WS_EX_TOOLWINDOW
            
            ctypes.windll.user32.ShowWindow(hwnd, 0) # Скрыть
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            ctypes.windll.user32.ShowWindow(hwnd, 5) # Показать
        except: pass

    def on_hover_spy(self, event):
        if self.settings.get("anti_spy", False): self.attributes("-alpha", 0.2)

    def on_leave_spy(self, event):
        self.attributes("-alpha", 1.0)

    def load_binds(self): return json.load(open(BIND_FILE, "r")) if os.path.exists(BIND_FILE) else {}
    def save_binds(self): 
        with open(BIND_FILE, "w") as f: json.dump(self.active_binds, f)

    def handle_input(self, event):
        k = event.name.lower()
        if self.recording_bind_for:
            self.active_binds = {kb: v for kb, v in self.active_binds.items() if v != self.recording_bind_for}
            self.active_binds[k] = self.recording_bind_for
            self.recording_bind_for = None; self.save_binds(); self.after(0, self.refresh_bind_view); return
        if k in self.active_binds and not self.engine.running:
            path = os.path.join(CONF_DIR, self.active_binds[k])
            if os.path.exists(path): self.engine.execute(json.load(open(path, 'r')).get('script', []))

    def setup_layout(self):
        self.sidebar = ctk.CTkFrame(self, width=260, fg_color="#0D0D0D", corner_radius=0); self.sidebar.pack(side="left", fill="y")
        self.logo_label = ctk.CTkLabel(self.sidebar, text="DIFYS", font=("Arial Black", 42), text_color=self.accent_color); self.logo_label.pack(pady=(50, 60))
        
        self.nav_f = ctk.CTkFrame(self.sidebar, fg_color="transparent"); self.nav_f.pack(fill="both", expand=True, padx=20)
        self.btn_lib = self.create_nav_button("🏠  БИБЛИОТЕКА", self.show_main)
        self.btn_edit = self.create_nav_button("📝  РЕДАКТОР", self.show_editor)
        self.btn_sett = self.create_nav_button("⚙  НАСТРОЙКИ", self.show_settings)
        
        self.main_content = ctk.CTkFrame(self, fg_color="transparent"); self.main_content.pack(side="right", expand=True, fill="both")
        self.top_bar = ctk.CTkFrame(self.main_content, height=50, fg_color="transparent"); self.top_bar.pack(fill="x", padx=30, pady=(15, 0))
        
        ctk.CTkButton(self.top_bar, text="✕", width=35, height=35, fg_color="#2A0A0E", hover_color="#3D0F14", text_color="#FF4B4B", corner_radius=10, command=self.quit).pack(side="right")
        btn_min = ctk.CTkButton(self.top_bar, text="—", width=35, height=35, fg_color="#151515", hover_color="#222222", corner_radius=10, command=lambda: ctypes.windll.user32.ShowWindow(ctypes.windll.user32.GetParent(self.winfo_id()), 6))
        btn_min.pack(side="right", padx=10)
        
        self.view_container = ctk.CTkFrame(self.main_content, fg_color="#0A0A0A", corner_radius=30); self.view_container.pack(expand=True, fill="both", padx=30, pady=30)
        self.view_main, self.view_editor, self.view_settings = [ctk.CTkFrame(self.view_container, fg_color="transparent") for _ in range(3)]
        
        self.init_main_view(); self.init_editor_view(); self.init_settings_view(); self.show_main()

    def create_nav_button(self, text, command):
        btn = ctk.CTkButton(self.nav_f, text=text, height=55, fg_color="transparent", hover_color="#1A1A1A", anchor="w", font=("Arial Bold", 14), corner_radius=15, command=command)
        btn.bind("<Enter>", self.on_hover_spy)
        btn.bind("<Leave>", self.on_leave_spy)
        btn.pack(fill="x", pady=4); return btn

    def init_main_view(self):
        t = ctk.CTkFrame(self.view_main, fg_color="transparent"); t.pack(fill="x", padx=40, pady=(40, 20))
        ctk.CTkLabel(t, text="Библиотека", font=("Arial Black", 30), text_color="#FFF").pack(side="left")
        ctk.CTkButton(t, text="📂", width=45, height=45, fg_color="#151515", hover_color="#222222", corner_radius=12, command=lambda: os.startfile(CONF_DIR)).pack(side="right")
        self.bind_scroll = ctk.CTkScrollableFrame(self.view_main, fg_color="transparent"); self.bind_scroll.pack(expand=True, fill="both", padx=25, pady=10)

    def init_editor_view(self):
        s = ctk.CTkFrame(self.view_editor, width=220, fg_color="#0F0F0F", corner_radius=25); s.pack(side="left", fill="y", padx=15, pady=15)
        self.btn_new = ctk.CTkButton(s, text="+ НОВЫЙ", font=("Arial Black", 12), height=45, corner_radius=15, fg_color=self.accent_color, hover_color="#222222", command=self.create_new)
        self.btn_new.pack(fill="x", padx=15, pady=20)
        self.f_scroll = ctk.CTkScrollableFrame(s, fg_color="transparent"); self.f_scroll.pack(expand=True, fill="both", padx=5)
        w = ctk.CTkFrame(self.view_editor, fg_color="transparent"); w.pack(side="right", expand=True, fill="both", padx=(0, 15), pady=15)
        self.ed_title = ctk.CTkLabel(w, text="ВЫБЕРИТЕ МАКРОС", font=("Arial Black", 18), text_color="#333"); self.ed_title.pack(pady=10, anchor="w", padx=20)
        self.block_scroll = ctk.CTkScrollableFrame(w, fg_color="#080808", corner_radius=25, border_width=1, border_color=self.accent_color); self.block_scroll.pack(expand=True, fill="both", pady=10)
        self.toolbar = ctk.CTkFrame(w, height=85, fg_color="#0D0D0D", corner_radius=25); self.toolbar.pack(fill="x", pady=(10, 0))

    def init_settings_view(self):
        b = ctk.CTkScrollableFrame(self.view_settings, fg_color="transparent"); b.pack(expand=True, fill="both", padx=60, pady=20)
        ctk.CTkLabel(b, text="Настройки Difys", font=("Arial Black", 30)).pack(anchor="w", pady=(20, 40))
        
        # Акцентный цвет
        ctk.CTkLabel(b, text="Акцентный цвет интерфейса", font=("Arial Bold", 18)).pack(anchor="w")
        ctk.CTkLabel(b, text="Выберите основной цвет для кнопок, рамок и индикаторов", font=("Arial", 12), text_color="#777").pack(anchor="w", pady=(2, 10))
        cf = ctk.CTkFrame(b, fg_color="transparent"); cf.pack(anchor="w", pady=5)
        self.palette = ["#E11D48", "#2563EB", "#16A34A", "#D97706", "#9333EA", "#06B6D4"]
        for c in self.palette:
            btn = ctk.CTkButton(cf, text="", width=40, height=40, fg_color=c, hover_color=c, corner_radius=10, command=lambda x=c: self.update_accent(x))
            btn.pack(side="left", padx=5); self.color_buttons[c] = btn
        ctk.CTkButton(b, text="Выбрать свой цвет...", width=240, height=40, fg_color="#1A1A1A", hover_color="#222222", corner_radius=12, command=lambda: self.update_accent(colorchooser.askcolor(initialcolor=self.accent_color))).pack(anchor="w", pady=10)
        
        # Громкость
        ctk.CTkLabel(b, text="Громкость сигналов", font=("Arial Bold", 18)).pack(anchor="w", pady=(40, 0))
        ctk.CTkLabel(b, text="Громкость звукового подтверждения запуска и остановки макроса", font=("Arial", 12), text_color="#777").pack(anchor="w", pady=(2, 10))
        self.vol_slider = ctk.CTkSlider(b, from_=0, to=1, width=300, button_color=self.accent_color, progress_color=self.accent_color, command=self.update_volume)
        self.vol_slider.set(self.volume); self.vol_slider.pack(anchor="w", pady=5)
        
        # Приватность
        ctk.CTkLabel(b, text="Конфиденциальность", font=("Arial Bold", 18)).pack(anchor="w", pady=(40, 0))
        ctk.CTkLabel(b, text="Анти-шпион: скрывает окно из панелей записи, убирает иконку из трея и маскирует процесс", font=("Arial", 12), text_color="#777").pack(anchor="w", pady=(2, 10))
        self.spy_val = tk.BooleanVar(value=self.settings.get("anti_spy", False))
        ctk.CTkSwitch(b, text="Режим Анти-шпион", progress_color=self.accent_color, variable=self.spy_val, command=lambda: self.set_anti_spy(self.spy_val.get())).pack(anchor="w", pady=10)
        
        self.update_palette_highlight()

    def update_accent(self, c):
        if not c: return
        if isinstance(c, tuple): c = c[1]
        self.accent_color = c; self.save_settings()
        self.logo_label.configure(text_color=c)
        self.update_palette_highlight(); self.refresh_ui_colors()

    def update_palette_highlight(self):
        for c, b in self.color_buttons.items(): b.configure(border_width=2 if c.lower()==self.accent_color.lower() else 0, border_color="#FFF")

    def refresh_ui_colors(self):
        self.btn_new.configure(fg_color=self.accent_color)
        self.vol_slider.configure(button_color=self.accent_color, progress_color=self.accent_color)
        self.block_scroll.configure(border_color=self.accent_color)
        if self.current_file: self.render_blocks()

    def update_volume(self, v):
        self.volume = float(v); self.save_settings()

    def render_blocks(self, script=None, container=None, indent=0, parent_script=None, focus_idx=None):
        if script is None: script = self.macro_script; [w.destroy() for w in self.block_scroll.winfo_children()]; container = self.block_scroll
        for i, b in enumerate(script):
            bt = b.get('type')
            f = ctk.CTkFrame(container, fg_color="#121212" if indent==0 else "#181214", height=65, corner_radius=12, border_width=1, border_color=self.accent_color)
            f.pack(fill="x", pady=3, padx=(10 + indent*35, 10)); f.pack_propagate(False)
            ctk.CTkLabel(f, text="🔄" if bt=="Цикл" else "⚡", text_color=self.accent_color).pack(side="left", padx=15)
            ent = ctk.CTkEntry(f, width=100, height=28, fg_color="#000", border_width=0)
            ent.insert(0, b.get('value', '')); ent.pack(side="left", padx=5)
            ent.bind("<KeyRelease>", lambda e, s=script, idx=i: self.update_val(s, idx, e.widget.get()))
            ctk.CTkButton(f, text="✕", width=30, fg_color="transparent", hover_color="#2A0A0E", text_color="#FF4B4B", command=lambda s=script, idx=i: self.del_block(s, idx)).pack(side="right", padx=10)
            ctk.CTkButton(f, text="↓", width=25, fg_color="#151515", hover_color="#222222", command=lambda s=script, idx=i: self.move_block(s, idx, 1)).pack(side="right", padx=2)
            ctk.CTkButton(f, text="↑", width=25, fg_color="#151515", hover_color="#222222", command=lambda s=script, idx=i: self.move_block(s, idx, -1)).pack(side="right", padx=2)
            if indent > 0: ctk.CTkButton(f, text="⟲", width=35, height=28, fg_color="#1E1B1B", command=lambda s=script, p=parent_script, idx=i: self.pull_out(s, p, idx)).pack(side="right", padx=5)
            if bt != "Цикл": ctk.CTkButton(f, text="➥", width=35, height=28, fg_color="#1B1E1B", text_color="#6BAF6B", command=lambda s=script, idx=i: self.push_in_smart(s, idx)).pack(side="right", padx=5)
            ctk.CTkLabel(f, text=bt, font=("Arial Bold", 13)).pack(side="left", padx=10)
            if bt == "Цикл": self.render_blocks(b.get('items', []), container, indent + 1, script)

    def move_block(self, s, idx, dr):
        if 0 <= idx+dr < len(s): s[idx], s[idx+dr] = s[idx+dr], s[idx]; self.render_blocks(); self.save_macro()

    def push_in_smart(self, s, idx):
        t = next((j for j in range(idx-1, -1, -1) if s[j]['type']=="Цикл"), -1)
        if t != -1: s[t].setdefault('items', []).append(s.pop(idx)); self.render_blocks(); self.save_macro()

    def pull_out(self, c, p, idx):
        if p is not None: p.append(c.pop(idx)); self.render_blocks(); self.save_macro()

    def update_val(self, s, i, v): s[i]['value'] = v; self.save_macro()
    def del_block(self, s, i): s.pop(i); self.render_blocks(); self.save_macro()

    def refresh_configs(self):
        [w.destroy() for w in self.f_scroll.winfo_children()]
        if os.path.exists(CONF_DIR):
            for f in sorted(os.listdir(CONF_DIR)):
                if f.endswith(".json"): ctk.CTkButton(self.f_scroll, text=f.replace(".json","").upper(), fg_color="#151515", hover_color="#222222", height=40, anchor="w", command=lambda x=f: self.load_macro(x)).pack(fill="x", pady=2, padx=5)

    def load_macro(self, fn):
        self.current_file = fn; self.ed_title.configure(text=f"ФАЙЛ: {fn.upper()}", text_color=self.accent_color); self.macro_script = json.load(open(os.path.join(CONF_DIR, fn), 'r')).get('script', [])
        [w.destroy() for w in self.toolbar.winfo_children()]
        for t in ["Клавиша", "Пауза", "ЛКМ", "ПКМ", "Цикл"]: 
            btn = ctk.CTkButton(self.toolbar, text=t, width=100, height=45, fg_color="#1A1A1A", hover_color="#222222", command=lambda x=t: self.add_block_simple(x))
            btn.bind("<Enter>", self.on_hover_spy); btn.bind("<Leave>", self.on_leave_spy)
            btn.pack(side="left", padx=8, pady=20)
        self.render_blocks()

    def add_block_simple(self, bt):
        if not self.current_file: return
        self.macro_script.append({"type": bt, "value": "1" if bt in ["Пауза", "Цикл"] else "", "items": [] if bt=="Цикл" else None})
        self.render_blocks(); self.save_macro()

    def save_macro(self):
        if self.current_file: 
            with open(os.path.join(CONF_DIR, self.current_file), 'w') as f: json.dump({"script": self.macro_script}, f)

    def create_new(self):
        n = f"macro_{random.randint(1000,9999)}.json"
        with open(os.path.join(CONF_DIR, n), 'w') as f: json.dump({"script": []}, f)
        self.refresh_configs(); self.load_macro(n)

    def rename_macro(self, old_name):
        new = simpledialog.askstring("Difys - ✎", f"Новое имя для {old_name}:")
        if new:
            if not new.endswith(".json"): new += ".json"
            try:
                os.rename(os.path.join(CONF_DIR, old_name), os.path.join(CONF_DIR, new))
                for k, v in list(self.active_binds.items()):
                    if v == old_name: self.active_binds[k] = new
                self.save_binds(); self.refresh_configs(); self.refresh_bind_view()
            except: pass

    def refresh_bind_view(self):
        [w.destroy() for w in self.bind_scroll.winfo_children()]
        for f in sorted([f for f in os.listdir(CONF_DIR) if f.endswith(".json")]):
            row = ctk.CTkFrame(self.bind_scroll, fg_color="#0F0F0F", height=70, corner_radius=15, border_width=1, border_color=self.accent_color); row.pack(fill="x", pady=4, padx=10); row.pack_propagate(False)
            ctk.CTkLabel(row, text=f.replace(".json","").upper(), font=("Arial Bold", 15)).pack(side="left", padx=20)
            key = next((k for k, v in self.active_binds.items() if v == f), "NONE")
            ctk.CTkButton(row, text="✎", width=35, fg_color="transparent", hover_color="#1A1A1A", command=lambda x=f: self.rename_macro(x)).pack(side="right", padx=5)
            btn_txt = "ЖМИТЕ..." if self.recording_bind_for == f else f"КЛАВИША: {key.upper()}"
            ctk.CTkButton(row, text=btn_txt, width=140, fg_color="#1A1A1A", hover_color="#222222", border_width=1, border_color=self.accent_color, command=lambda x=f: setattr(self, 'recording_bind_for', x) or self.refresh_bind_view()).pack(side="right", padx=10)

    def show_main(self): self.hide_all(); self.view_main.pack(expand=True, fill="both"); self.btn_lib.configure(fg_color=self.accent_color); self.refresh_bind_view()
    def show_editor(self): self.hide_all(); self.view_editor.pack(expand=True, fill="both"); self.btn_edit.configure(fg_color=self.accent_color); self.render_blocks()
    def show_settings(self): self.hide_all(); self.view_settings.pack(expand=True, fill="both"); self.btn_sett.configure(fg_color=self.accent_color); self.update_palette_highlight()
    def hide_all(self): [v.pack_forget() for v in [self.view_main, self.view_editor, self.view_settings]]; [b.configure(fg_color="transparent") for b in [self.btn_lib, self.btn_edit, self.btn_sett]]

if __name__ == "__main__":
    App().mainloop()
