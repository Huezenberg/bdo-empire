# wizard.py
"""Assistente de Metas: a guided, playful way to build the Item Goals file, hosted by Blight.

Journey: boas-vindas -> 1 Mochila (what to make) -> 2 Ritmo (how many per day)
-> 3 Caravana (trade crates) -> 4 Mapa do tesouro (review) -> 5 Pergaminho (save).
Writes metas.json (the spec) and goals.json (what the optimizer's Item Goals reads).
"""

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from bdo_empire import blight
from bdo_empire.blight_art import render as render_blight

TITLE = "Assistente de Metas do Blight · BDO Empire"
STAGES = ["Mochila", "Ritmo", "Caravana", "Mapa", "Pergaminho"]
GRADE_COLORS = ["#c8c8c8", "#7dd35f", "#4ea3ff", "#f2c94c", "#ff8a3d", "#e5484d"]
ACCENT = "#d9a441"
MAX_RESULTS = 60
ICON = 44

REGIONS = ["sa", "na", "eu", "sea", "kr", "jp", "tw", "th", "mena", "ru"]


def trade_levels() -> list[tuple[str, int]]:
    """Labels in Portuguese with Workerman's numbering (Mestre 1 = 61, Guru 1 = 91)."""
    levels = [(f"Nível {i}", i) for i in range(1, 61)]
    levels += [(f"Mestre {i}", 60 + i) for i in range(1, 31)]
    levels += [(f"Guru {i}", 90 + i) for i in range(1, 81)]
    return levels


def default_output_dir() -> Path:
    base = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path.cwd()
    )
    return base / "planos"


class GoalsWizard(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(TITLE)
        self.geometry("1120x780")
        self.minsize(980, 680)

        self.data: dict | None = None
        self.images: dict[int, ctk.CTkImage] = {}
        self.icon_waiters: dict[int, list] = {}
        self.backpack: dict[int, float] = {}  # item -> per day
        self.crates: dict[str, float] = {}  # workshop recipe -> crates per day
        self.crate_rows: list[dict] = []
        self.buy: set[int] = set()
        self.result: dict | None = None
        self.stage = -1
        self.progress = blight.Progress()
        self.mood = "normal"
        self.blight_imgs = {}
        self.toasts: list = []
        self._rhythm_band: dict[int, str] = {}

        self.level_options = trade_levels()
        self.level_var = ctk.StringVar(value="Guru 1")
        self.region_var = ctk.StringVar(value="sa")
        self.category_var = ctk.StringVar(value="Sugestões")
        self.search_var = ctk.StringVar()
        self.search_var.trace_add(
            "write", lambda *_: self.after_idle(self.refresh_results)
        )

        self._queue: queue.Queue = queue.Queue()
        self.build_shell()
        self.show_welcome()
        self.after(50, self._drain)
        threading.Thread(target=self.load_data, daemon=True).start()

    def post(self, fn, *args):
        """Run fn(*args) on the Tk thread (safe to call from worker threads)."""
        self._queue.put((fn, args))

    def _drain(self):
        while True:
            try:
                fn, args = self._queue.get_nowait()
            except queue.Empty:
                break
            fn(*args)
        self.after(50, self._drain)

    # ---------- shell ----------
    def build_shell(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            header,
            text="🦝  Assistente do Blight",
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(side="left", padx=16, pady=10)
        xpbox = ctk.CTkFrame(header, fg_color="transparent")
        xpbox.pack(side="left", padx=20)
        self.xp_label = ctk.CTkLabel(xpbox, text="", font=ctk.CTkFont(size=12))
        self.xp_label.pack(anchor="w")
        self.xp_bar = ctk.CTkProgressBar(xpbox, width=220, progress_color=ACCENT)
        self.xp_bar.pack(anchor="w")
        self.stepper = ctk.CTkFrame(header, fg_color="transparent")
        self.stepper.pack(side="right", padx=16)
        self.step_labels = []
        for i, name in enumerate(STAGES):
            lbl = ctk.CTkLabel(self.stepper, text=f" {i + 1} {name} ", corner_radius=12)
            lbl.pack(side="left", padx=3)
            self.step_labels.append(lbl)

        bubble = ctk.CTkFrame(self, fg_color=("#f4e6c8", "#3a3022"), corner_radius=12)
        bubble.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 4))
        self.mascot = ctk.CTkLabel(bubble, text="", width=96, height=96, cursor="hand2")
        self.mascot.pack(side="left", padx=(10, 6), pady=(6, 6))
        self.mascot.bind("<Button-1>", lambda _e: self.poke())
        talk = ctk.CTkFrame(bubble, fg_color="transparent")
        talk.pack(side="left", fill="x", expand=True, padx=6, pady=8)
        ctk.CTkLabel(
            talk,
            text=f"{blight.NAME} diz:",
            font=ctk.CTkFont(weight="bold"),
            anchor="w",
        ).pack(anchor="w")
        self.tip = ctk.CTkLabel(
            talk, text="", justify="left", wraplength=900, anchor="w"
        )
        self.tip.pack(anchor="w", fill="x")
        self.set_mood("normal")
        self.after(2500, self._blink)
        self.after(90000, self._idle)
        self.refresh_xp()

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=2, column=0, sticky="nsew", padx=16, pady=6)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.status = ctk.CTkLabel(footer, text="", anchor="w")
        self.status.pack(side="left")
        self.next_btn = ctk.CTkButton(
            footer, text="Próximo ▶", width=140, command=self.next_stage
        )
        self.next_btn.pack(side="right")
        self.back_btn = ctk.CTkButton(
            footer,
            text="◀ Voltar",
            width=110,
            fg_color="gray30",
            command=self.prev_stage,
        )
        self.back_btn.pack(side="right", padx=8)

    # ---------- Blight ----------
    def blight_image(self, mood: str) -> ctk.CTkImage:
        if mood not in self.blight_imgs:
            img = render_blight(mood, 4)
            self.blight_imgs[mood] = ctk.CTkImage(
                light_image=img, dark_image=img, size=(96, 96)
            )
        return self.blight_imgs[mood]

    def set_mood(self, mood: str):
        self.mood = mood
        self.mascot.configure(image=self.blight_image(mood))

    def _blink(self):
        import random

        if self.mood in ("normal", "judge"):
            self.mascot.configure(image=self.blight_image("blink"))
            self.after(
                140, lambda: self.mascot.configure(image=self.blight_image(self.mood))
            )
        self.after(random.randint(2000, 5000), self._blink)

    def _idle(self):
        if self.stage in (0, 1):
            self.react("idle", "judge")
        self.after(120000, self._idle)

    def hop(self):
        steps = [2, 0, 4, 8, 4, 0, 6]

        def frame(i=0):
            if i < len(steps):
                self.mascot.pack_configure(pady=(6 + 6 - steps[i], 6 + steps[i]))
                self.after(40, frame, i + 1)

        frame()

    def speak(self, text: str, mood: str = "normal"):
        self.tip.configure(text=text)
        self.set_mood(mood)
        self.hop()

    def say(self, key: str, extra: str = ""):
        mood = {"welcome": "judge", "Mapa": "wow", "Pergaminho": "wink"}.get(
            key, "normal"
        )
        self.speak(blight.line(key) + (f"\n{extra}" if extra else ""), mood)

    def react(self, kind: str, mood: str = "happy"):
        self.speak(blight.line(kind), mood)

    def poke(self):
        self.progress.pokes += 1
        self.react("poke", "judge")
        if self.progress.pokes >= 5:
            self.show_toasts(self.progress.unlock("poke"))

    def reward(
        self, rule: str, once_key: str | None = None, achievement: str | None = None
    ):
        events = self.progress.gain(rule, once_key)
        if achievement:
            events += self.progress.unlock(achievement)
        self.refresh_xp()
        self.show_toasts(events)
        if any(kind == "level" for kind, _ in events):
            self.react("levelup", "wow")

    def refresh_xp(self):
        p = self.progress
        self.xp_label.configure(
            text=f"Nível {p.level + 1} · {p.title} · {p.xp} XP (faltam {100 - p.xp % 100})"
        )
        self.xp_bar.set((p.xp % 100) / 100)

    def show_toasts(self, events: list):
        for kind, text in events:
            color = ACCENT if kind == "achievement" else "#2f6f3e"
            toast = ctk.CTkLabel(
                self,
                text=f"  {text}  ",
                fg_color=color,
                text_color="black" if kind == "achievement" else "white",
                corner_radius=10,
                height=36,
                font=ctk.CTkFont(weight="bold"),
            )
            self.toasts.append(toast)
            self._place_toasts()
            self.after(3500, self._drop_toast, toast)

    def _place_toasts(self):
        for i, t in enumerate(self.toasts):
            t.place(relx=0.98, y=70 + i * 44, anchor="ne")
            t.lift()

    def _drop_toast(self, toast):
        if toast in self.toasts:
            self.toasts.remove(toast)
            toast.destroy()
            self._place_toasts()

    def coin_rain(self, seconds: float = 1.8):
        import random
        import tkinter as tk

        w, h = self.winfo_width(), self.winfo_height()
        canvas = tk.Canvas(self, width=w, height=h, highlightthickness=0, bg="#1d1a14")
        canvas.place(x=0, y=0)
        canvas.create_text(
            w // 2,
            h // 2 - 20,
            text="IMPÉRIO PLANEJADO!",
            fill=ACCENT,
            font=("Segoe UI", 34, "bold"),
        )
        canvas.create_text(
            w // 2,
            h // 2 + 24,
            text="(o Blight já está cobrando a comissão)",
            fill="#c8c8c8",
            font=("Segoe UI", 14),
        )
        coins = []
        for _ in range(50):
            x, y, r = random.randint(0, w), random.randint(-h, 0), random.randint(7, 13)
            oid = canvas.create_oval(
                x - r, y - r, x + r, y + r, fill=ACCENT, outline="#8a6a20", width=2
            )
            coins.append((oid, random.uniform(9, 18)))
        frames = int(seconds * 1000 / 30)

        def step(n=0):
            if n >= frames:
                canvas.destroy()
                return
            for oid, v in coins:
                canvas.move(oid, 0, v)
            self.after(30, step, n + 1)

        step()

    def clear_body(self):
        for w in self.body.winfo_children():
            w.destroy()

    def update_stepper(self):
        for i, lbl in enumerate(self.step_labels):
            if i < self.stage:
                lbl.configure(fg_color="#2f6f3e", text=f" ✓ {STAGES[i]} ")
            elif i == self.stage:
                lbl.configure(
                    fg_color=ACCENT, text_color="black", text=f" {i + 1} {STAGES[i]} "
                )
            else:
                lbl.configure(
                    fg_color="gray25",
                    text_color=("black", "white"),
                    text=f" {i + 1} {STAGES[i]} ",
                )
        self.back_btn.configure(state="normal" if self.stage >= 0 else "disabled")

    def set_status(self, text: str):
        self.status.configure(text=text)

    # ---------- data ----------
    def load_data(self):
        from bdo_empire.wizard_data import load_everything

        self.post(
            self.set_status,
            "Abrindo o baú de itens (na primeira vez demora uns minutos)...",
        )
        try:
            data = load_everything()
        except Exception as e:  # noqa: BLE001
            self.post(
                self.set_status,
                f"Não consegui baixar os dados: {e}. Verifique a internet.",
            )
            return
        self.data = data
        self.post(self.on_data_ready)

    def on_data_ready(self):
        self.set_status(
            f"Baú aberto: {len(self.data['catalog']):,} itens conhecidos.".replace(
                ",", "."
            )
        )
        if self.stage == 0:
            self.refresh_results()
        if self.stage == -1:
            self.start_btn.configure(state="normal", text="Começar a jornada ▶")

    def name(self, item) -> str:
        if self.data and str(item) in self.data["catalog"]:
            return self.data["catalog"][str(item)]["name"]
        return f"Item {item}"

    def grade_color(self, item) -> str:
        g = self.data["catalog"].get(str(item), {}).get("grade", 0) if self.data else 0
        return GRADE_COLORS[min(g, len(GRADE_COLORS) - 1)]

    def with_icon(self, item: int, widget):
        """Set the item's icon on a widget, downloading it in the background if needed."""
        if item in self.images:
            widget.configure(image=self.images[item])
            return
        waiters = self.icon_waiters.setdefault(item, [])
        waiters.append(widget)
        if len(waiters) == 1:
            threading.Thread(target=self._fetch_icon, args=(item,), daemon=True).start()

    def _fetch_icon(self, item: int):
        from PIL import Image

        from bdo_empire.wizard_data import icon_path

        path = icon_path(item, self.data["catalog"]) if self.data else None
        img = None
        if path:
            try:
                img = Image.open(path).convert("RGBA")
            except OSError:
                img = None
        self.post(self._icon_ready, item, img)

    def _icon_ready(self, item: int, img):
        if img is not None:
            self.images[item] = ctk.CTkImage(
                light_image=img, dark_image=img, size=(ICON, ICON)
            )
        for widget in self.icon_waiters.pop(item, []):
            if img is not None and widget.winfo_exists():
                widget.configure(image=self.images[item])

    # ---------- navigation ----------
    def goto(self, stage: int):
        self.stage = stage
        self.reward("visit", once_key=f"visit-{stage}")
        self.clear_body()
        self.update_stepper()
        [
            self.show_backpack,
            self.show_rhythm,
            self.show_caravan,
            self.show_map,
            self.show_scroll,
        ][stage]()

    def next_stage(self):
        if self.stage == 0 and not self.backpack:
            self.set_status(
                "A mochila está vazia! Escolha pelo menos um item (ou pule para as caixas)."
            )
            self.react("empty", "judge")
            if not messagebox_yes(
                "Mochila vazia",
                "Seguir sem itens e ir direto para as caixas de comércio?",
            ):
                return
        if self.stage == 2 and not self.backpack and not self.crates:
            self.set_status("Nada para planejar ainda: escolha itens ou caixas.")
            return
        if self.stage < len(STAGES) - 1:
            self.goto(self.stage + 1)

    def prev_stage(self):
        if self.stage > 0:
            self.goto(self.stage - 1)
        else:
            self.stage = -1
            self.clear_body()
            self.update_stepper()
            self.show_welcome()

    # ---------- welcome ----------
    def show_welcome(self):
        self.say("welcome")
        self.update_stepper()
        self.next_btn.configure(state="disabled")
        box = ctk.CTkFrame(self.body)
        box.pack(expand=True, fill="both", padx=40, pady=20)
        ctk.CTkLabel(
            box, text="Sua jornada", font=ctk.CTkFont(size=26, weight="bold")
        ).pack(pady=(30, 10))
        steps = [
            ("🎒", "Mochila", "escolha o que quer produzir"),
            ("⏱", "Ritmo", "quantos por dia"),
            ("🐫", "Caravana", "caixas de comércio que dão lucro"),
            ("🗺", "Mapa", "os materiais que os nodes precisam trazer"),
            ("📜", "Pergaminho", "salvar o arquivo para o Optimizer"),
        ]
        for icon, name, desc in steps:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(anchor="w", padx=120, pady=4)
            ctk.CTkLabel(row, text=icon, font=ctk.CTkFont(size=24), width=40).pack(
                side="left"
            )
            ctk.CTkLabel(
                row,
                text=name,
                font=ctk.CTkFont(size=16, weight="bold"),
                width=120,
                anchor="w",
            ).pack(side="left")
            ctk.CTkLabel(row, text=desc, anchor="w").pack(side="left")
        self.start_btn = ctk.CTkButton(
            box,
            text="Começar a jornada ▶" if self.data else "Carregando o baú de itens...",
            height=44,
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color=ACCENT,
            text_color="black",
            state="normal" if self.data else "disabled",
            command=lambda: (self.next_btn.configure(state="normal"), self.goto(0)),
        )
        self.start_btn.pack(pady=30)

    # ---------- 1 backpack ----------
    def show_backpack(self):
        self.say("Mochila")
        left = ctk.CTkFrame(self.body)
        left.pack(side="left", fill="both", expand=True)
        right = ctk.CTkFrame(self.body, width=300)
        right.pack(side="right", fill="y", padx=(10, 0))
        right.pack_propagate(False)

        bar = ctk.CTkFrame(left, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=8)
        ctk.CTkSegmentedButton(
            bar,
            values=["Sugestões", "Culinária", "Alquimia", "Materiais"],
            variable=self.category_var,
            command=lambda v: (
                self.reward("category", once_key=f"cat-{v}"),
                self.refresh_results(),
            ),
        ).pack(side="left")
        ctk.CTkEntry(
            bar,
            textvariable=self.search_var,
            placeholder_text="🔎 buscar pelo nome...",
            width=260,
        ).pack(side="right")
        self.results = ctk.CTkScrollableFrame(left)
        self.results.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        for c in range(4):
            self.results.grid_columnconfigure(c, weight=1)

        ctk.CTkLabel(
            right, text="🎒 Mochila", font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=(10, 4))
        self.pack_list = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.pack_list.pack(fill="both", expand=True, padx=6, pady=6)
        self.refresh_results()
        self.refresh_backpack()

    def candidates(self) -> list[tuple[int, str]]:
        from bdo_empire.wizard_data import SUGGESTIONS

        if not self.data:
            return []
        cat = self.category_var.get()
        query = self.search_var.get().strip().lower()
        if cat == "Sugestões" and not query:
            return list(SUGGESTIONS)
        key = {
            "Culinária": "culinaria",
            "Alquimia": "alquimia",
            "Materiais": "materiais",
        }.get(cat)
        pool = (
            self.data["categories"][key]
            if key
            else sorted(set().union(*self.data["categories"].values()), key=self.name)
        )
        out = []
        for item in pool:
            if not query or query in self.name(item).lower():
                out.append((item, ""))
                if len(out) >= MAX_RESULTS:
                    break
        return out

    def refresh_results(self):
        if (
            self.stage != 0
            or not hasattr(self, "results")
            or not self.results.winfo_exists()
        ):
            return
        for w in self.results.winfo_children():
            w.destroy()
        items = self.candidates()
        if not items:
            ctk.CTkLabel(
                self.results, text="Nada encontrado. Tente outra palavra."
            ).grid(row=0, column=0, pady=20)
            return
        for idx, (item, hint) in enumerate(items):
            chosen = item in self.backpack
            card = ctk.CTkButton(
                self.results,
                text=wrap(self.name(item), 24)
                + (f"\n· {wrap(hint, 26)}" if hint else ""),
                image=self.images.get(item),
                compound="top",
                width=200,
                height=110,
                border_width=2,
                border_color=ACCENT if chosen else self.grade_color(item),
                fg_color="#4a3b1f" if chosen else "gray20",
                hover_color="#5a4a2a",
                text_color=("black", "white"),
                command=lambda i=item: self.toggle(i),
            )
            card.grid(row=idx // 4, column=idx % 4, padx=6, pady=6, sticky="nsew")
            self.with_icon(item, card)
        if len(items) >= MAX_RESULTS:
            ctk.CTkLabel(
                self.results,
                text=f"Mostrando os {MAX_RESULTS} primeiros. Refine a busca.",
            ).grid(row=MAX_RESULTS // 4 + 1, column=0, columnspan=4, pady=8)

    def toggle(self, item: int):
        if item in self.backpack:
            del self.backpack[item]
            self.set_status(f"{self.name(item)} saiu da mochila.")
            self.react("remove", "judge")
        else:
            self.backpack[item] = 10.0
            self.set_status(
                f"✨ {self.name(item)} entrou na mochila! ({len(self.backpack)} itens)"
            )
            self.react("add", "happy")
            ach = (
                "first_item"
                if len(self.backpack) == 1
                else "five_items"
                if len(self.backpack) == 5
                else None
            )
            self.reward("add", once_key=f"add-{item}", achievement=ach)
        self.refresh_results()
        self.refresh_backpack()

    def refresh_backpack(self):
        for w in self.pack_list.winfo_children():
            w.destroy()
        if not self.backpack:
            ctk.CTkLabel(
                self.pack_list, text="Vazia por enquanto.\nClique nos itens ao lado."
            ).pack(pady=20)
            return
        for item in self.backpack:
            row = ctk.CTkFrame(self.pack_list)
            row.pack(fill="x", pady=3)
            icon = ctk.CTkLabel(row, text="", width=ICON)
            icon.pack(side="left", padx=4, pady=2)
            self.with_icon(item, icon)
            ctk.CTkLabel(
                row, text=self.name(item), wraplength=170, justify="left", anchor="w"
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                row,
                text="✕",
                width=28,
                fg_color="gray30",
                command=lambda i=item: self.toggle(i),
            ).pack(side="right", padx=4)

    # ---------- 2 rhythm ----------
    def show_rhythm(self):
        self.say("Ritmo")
        frame = ctk.CTkScrollableFrame(self.body)
        frame.pack(fill="both", expand=True)
        if not self.backpack:
            ctk.CTkLabel(
                frame,
                text="Mochila vazia: nada para definir aqui. Siga para a Caravana.",
            ).pack(pady=30)
            return
        for item, qty in list(self.backpack.items()):
            row = ctk.CTkFrame(frame)
            row.pack(fill="x", pady=5, padx=4)
            icon = ctk.CTkLabel(row, text="", width=ICON)
            icon.pack(side="left", padx=8, pady=6)
            self.with_icon(item, icon)
            ctk.CTkLabel(
                row,
                text=self.name(item),
                width=230,
                anchor="w",
                font=ctk.CTkFont(weight="bold"),
            ).pack(side="left")
            value = ctk.StringVar(value=fmt(qty))
            label = ctk.CTkLabel(row, text="", width=120, anchor="w")
            slider = ctk.CTkSlider(row, from_=0, to=3, number_of_steps=300, width=240)
            slider.set(_to_slider(qty))

            def on_slide(v, i=item, var=value, lbl=label):
                q = _from_slider(v)
                self.backpack[i] = q
                var.set(fmt(q))
                lbl.configure(text=mood(q))
                self.rhythm_reaction(i, q)

            def on_entry(_e=None, i=item, var=value, sl=slider, lbl=label):
                try:
                    q = max(0.0, float(var.get().replace(",", ".")))
                except ValueError:
                    q = self.backpack[i]
                    self.react("number", "judge")
                self.backpack[i] = q
                self.rhythm_reaction(i, q)
                var.set(fmt(q))
                sl.set(_to_slider(q))
                lbl.configure(text=mood(q))

            slider.configure(command=on_slide)
            slider.pack(side="left", padx=10)
            entry = ctk.CTkEntry(row, textvariable=value, width=80)
            entry.pack(side="left")
            entry.bind("<FocusOut>", on_entry)
            entry.bind("<Return>", on_entry)
            ctk.CTkLabel(row, text="por dia").pack(side="left", padx=6)
            label.pack(side="left", padx=6)
            label.configure(text=mood(qty))
            buy = ctk.CTkCheckBox(
                row,
                text="vou comprar pronto",
                command=lambda i=item: self.toggle_buy(i),
            )
            if item in self.buy:
                buy.select()
            buy.pack(side="right", padx=8)

    def rhythm_reaction(self, item: int, q: float):
        band = "tiny" if 0 < q < 5 else "huge" if q >= 300 else "ok"
        if self._rhythm_band.get(item, "ok") != band:
            self._rhythm_band[item] = band
            if band == "tiny":
                self.react("tiny", "judge")
            elif band == "huge":
                self.react("huge", "wow")
                self.reward("add", achievement="industry")

    def toggle_buy(self, item: int):
        self.buy.symmetric_difference_update({item})
        if item in self.buy:
            self.react("buy", "wink")
            self.reward("buy", once_key=f"buy-{item}", achievement="buy")

    # ---------- 3 caravan ----------
    def show_caravan(self):
        self.say("Caravana")
        top = ctk.CTkFrame(self.body)
        top.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(top, text="Seu nível de comércio:").pack(
            side="left", padx=(12, 6), pady=10
        )
        ctk.CTkComboBox(
            top,
            values=[label for label, _ in self.level_options],
            variable=self.level_var,
            width=150,
        ).pack(side="left")
        ctk.CTkLabel(top, text="Mercado:").pack(side="left", padx=(16, 6))
        ctk.CTkOptionMenu(top, values=REGIONS, variable=self.region_var, width=80).pack(
            side="left"
        )
        self.rank_btn = ctk.CTkButton(
            top,
            text="🐫 Calcular as melhores caixas",
            fg_color=ACCENT,
            text_color="black",
            command=self.rank,
        )
        self.rank_btn.pack(side="left", padx=16)
        ctk.CTkLabel(
            top, text="(opcional: pode só clicar em Próximo)", text_color="gray60"
        ).pack(side="left")
        self.crate_frame = ctk.CTkScrollableFrame(self.body)
        self.crate_frame.pack(fill="both", expand=True)
        if self.crate_rows:
            self.render_crates()
        else:
            ctk.CTkLabel(
                self.crate_frame,
                text="Clique em calcular para ver o ranking. Leva uns segundos na primeira vez.",
            ).pack(pady=30)

    def level_number(self) -> int:
        text = self.level_var.get().strip()
        for label, n in self.level_options:
            if label.lower() == text.lower():
                return n
        try:
            return int(text)
        except ValueError:
            return 91

    def rank(self):
        self.rank_btn.configure(state="disabled", text="Calculando... 🐪💨")
        level, region = self.level_number(), self.region_var.get()

        def work():
            from bdo_empire import trade_crates as tc

            try:
                wm = tc.load_workerman()
                needed = sorted(
                    {
                        i
                        for r in tc.crate_recipes(wm)
                        for i in wm["house_craft_inputs"][r]
                    }
                )
                rows = tc.rank_crates(wm, tc.fetch_market_prices(needed, region), level)
            except Exception as e:  # noqa: BLE001
                self.post(self.set_status, f"Falhou ao calcular: {e}")
                self.post(self.react, "error", "judge")
                rows = None
            self.post(self.rank_done, rows)

        threading.Thread(target=work, daemon=True).start()

    def rank_done(self, rows):
        if self.stage != 2:
            return
        self.rank_btn.configure(state="normal", text="🐫 Recalcular")
        if rows is None:
            return
        self.crate_rows = [r for r in rows if r["profit"] > 0][:30]
        self.set_status(
            f"{len(self.crate_rows)} caixas dão lucro com {self.level_var.get()}."
        )
        self.react("rank", "judge")
        self.reward("rank", once_key="rank", achievement="rank")
        self.render_crates()

    def render_crates(self):
        for w in self.crate_frame.winfo_children():
            w.destroy()
        if not self.crate_rows:
            ctk.CTkLabel(
                self.crate_frame, text="Nenhuma caixa dá lucro com esses preços."
            ).pack(pady=30)
            return
        for rank_no, row in enumerate(self.crate_rows, 1):
            item = int(row["crate"])
            card = ctk.CTkFrame(self.crate_frame)
            card.pack(fill="x", pady=4, padx=4)
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank_no, f"#{rank_no}")
            ctk.CTkLabel(card, text=medal, width=40, font=ctk.CTkFont(size=18)).pack(
                side="left", padx=4
            )
            icon = ctk.CTkLabel(card, text="", width=ICON)
            icon.pack(side="left", padx=4, pady=4)
            self.with_icon(item, icon)
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=6)
            ctk.CTkLabel(
                info, text=self.name(item), font=ctk.CTkFont(weight="bold"), anchor="w"
            ).pack(anchor="w")
            ctk.CTkLabel(
                info,
                text=f"Fazer em {row['craft_in']} → entregar em {row['deliver_to']}  "
                f"(+{row['distance_bonus'] * 100:.0f}% de distância)",
                anchor="w",
                text_color="gray70",
            ).pack(anchor="w")
            ctk.CTkLabel(
                card,
                text=f"💰 {silver(row['profit'])} por caixa",
                text_color="#7dd35f",
                font=ctk.CTkFont(weight="bold"),
                width=170,
            ).pack(side="left")
            value = ctk.StringVar(value=fmt(self.crates.get(row["recipe"], 0)))

            def on_change(_e=None, rcp=row["recipe"], var=value):
                try:
                    q = max(0.0, float(var.get().replace(",", ".")))
                except ValueError:
                    q = 0.0
                    self.react("number", "judge")
                if q > 0:
                    if rcp not in self.crates:
                        self.react("crate", "wink")
                        self.reward(
                            "crate", once_key=f"crate-{rcp}", achievement="first_crate"
                        )
                    self.crates[rcp] = q
                else:
                    self.crates.pop(rcp, None)
                var.set(fmt(q))
                self.set_status(f"🐫 {len(self.crates)} tipos de caixa na caravana.")

            entry = ctk.CTkEntry(card, textvariable=value, width=70)
            entry.pack(side="left", padx=6)
            entry.bind("<FocusOut>", on_change)
            entry.bind("<Return>", on_change)
            ctk.CTkLabel(card, text="caixas/dia").pack(side="left", padx=(0, 10))

    # ---------- 4 map ----------
    def spec(self) -> dict:
        return {
            "targets": {str(k): v for k, v in self.backpack.items() if v > 0},
            "crates": {str(k): v for k, v in self.crates.items() if v > 0},
            "buy": sorted(self.buy),
        }

    def show_map(self):
        self.say("Mapa")
        self.map_frame = ctk.CTkScrollableFrame(self.body)
        self.map_frame.pack(fill="both", expand=True)
        ctk.CTkLabel(self.map_frame, text="Desenhando o mapa do tesouro... 🗺").pack(
            pady=30
        )
        self.next_btn.configure(state="disabled")

        def work():
            from bdo_empire.craft_goals import build_goals

            try:
                result = build_goals(self.spec(), data=self.data["recipes"])
            except Exception as e:  # noqa: BLE001
                result = {"error": str(e)}
            self.post(self.map_done, result)

        threading.Thread(target=work, daemon=True).start()

    def map_done(self, result):
        if self.stage != 3:
            return
        self.next_btn.configure(state="normal")
        for w in self.map_frame.winfo_children():
            w.destroy()
        if "error" in result:
            ctk.CTkLabel(
                self.map_frame, text=f"Algo deu errado: {result['error']}"
            ).pack(pady=20)
            self.react("error", "judge")
            return
        self.result = result
        items, buy = result["items"], result["buy"]
        self.say(
            "Mapa",
            f"Resumo da desgraça: {len(items)} materiais de node e {len(result['crafts'])} etapas de crafting.",
        )
        self.reward("map", once_key="map", achievement="map")
        self.section(
            self.map_frame, "⛏ Seus nodes precisam trazer (por dia)", items, "#7dd35f"
        )
        self.section(
            self.map_frame, "🛒 Compre no NPC ou no mercado (por dia)", buy, "#4ea3ff"
        )
        if result.get("substitutable"):
            names = ", ".join(self.name(i) for i in result["substitutable"][:12])
            ctk.CTkLabel(
                self.map_frame,
                text=f"🔁 Aceitam substitutos no jogo: {names}",
                wraplength=1000,
                justify="left",
                text_color="gray70",
            ).pack(anchor="w", padx=8, pady=10)

    def section(self, parent, title: str, entries: dict, color: str):
        ctk.CTkLabel(
            parent,
            text=title,
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=color,
        ).pack(anchor="w", padx=8, pady=(12, 4))
        if not entries:
            ctk.CTkLabel(parent, text="Nada aqui.").pack(anchor="w", padx=16)
            return
        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x", padx=8)
        for c in range(3):
            grid.grid_columnconfigure(c, weight=1)
        for idx, (item, qty) in enumerate(entries.items()):
            cell = ctk.CTkFrame(grid)
            cell.grid(row=idx // 3, column=idx % 3, padx=4, pady=4, sticky="ew")
            icon = ctk.CTkLabel(cell, text="", width=ICON)
            icon.pack(side="left", padx=4, pady=4)
            self.with_icon(int(item), icon)
            ctk.CTkLabel(
                cell, text=self.name(item), anchor="w", wraplength=200, justify="left"
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                cell, text=fmt(qty), font=ctk.CTkFont(weight="bold"), width=70
            ).pack(side="right", padx=6)

    # ---------- 5 scroll ----------
    def show_scroll(self):
        self.say("Pergaminho")
        box = ctk.CTkFrame(self.body)
        box.pack(expand=True, fill="both", padx=40, pady=10)
        ctk.CTkLabel(
            box, text="📜 Pergaminho de metas", font=ctk.CTkFont(size=24, weight="bold")
        ).pack(pady=(24, 6))
        n_items = len(self.result["items"]) if self.result else 0
        ctk.CTkLabel(
            box,
            text=f"{len(self.backpack)} itens na mochila · {len(self.crates)} caixas na caravana · "
            f"{n_items} materiais para os nodes",
        ).pack(pady=4)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(pady=16)
        ctk.CTkLabel(row, text="Salvar em:").pack(side="left", padx=6)
        self.out_var = ctk.StringVar(value=str(default_output_dir()))
        ctk.CTkEntry(row, textvariable=self.out_var, width=460).pack(side="left")
        ctk.CTkButton(row, text="Escolher...", width=100, command=self.pick_dir).pack(
            side="left", padx=6
        )
        ctk.CTkButton(
            box,
            text="💾 Salvar pergaminho",
            height=44,
            fg_color=ACCENT,
            text_color="black",
            font=ctk.CTkFont(size=16, weight="bold"),
            command=self.save,
        ).pack(pady=10)
        self.saved_label = ctk.CTkLabel(box, text="", justify="left")
        self.saved_label.pack(pady=6)
        self.open_btn = ctk.CTkButton(
            box, text="🚀 Abrir o Empire Optimizer", command=self.open_optimizer
        )
        self.next_btn.configure(state="disabled")

    def pick_dir(self):
        path = filedialog.askdirectory(initialdir=self.out_var.get())
        if path:
            self.out_var.set(path)

    def save(self):
        if not self.result:
            self.set_status("Volte ao Mapa para gerar o resultado antes de salvar.")
            return
        out = Path(self.out_var.get())
        try:
            out.mkdir(parents=True, exist_ok=True)
            (out / "metas.json").write_text(
                json.dumps(self.spec(), indent=2, ensure_ascii=False), encoding="utf-8"
            )
            names = {
                k: self.name(k)
                for k in list(self.result["items"]) + list(self.result["buy"])
            }
            goals = dict(self.result, names=names)
            (out / "goals.json").write_text(
                json.dumps(goals, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as e:
            self.set_status(f"Não consegui salvar: {e}")
            self.react("error", "judge")
            return
        self.saved_label.configure(
            text=f"🎉 Missão cumprida! Salvei em {out}:\n"
            f"• goals.json → escolha este no campo Item Goals do Optimizer\n"
            f"• metas.json → suas escolhas, para editar depois"
        )
        self.set_status("Pergaminho salvo.")
        self.react("save", "happy")
        self.coin_rain()
        self.reward("save", once_key="save", achievement="save")
        if optimizer_exe():
            self.open_btn.pack(pady=8)

    def open_optimizer(self):
        exe = optimizer_exe()
        if exe:
            subprocess.Popen([str(exe)], cwd=str(exe.parent))


def optimizer_exe() -> Path | None:
    if not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve().parent / "bdo-empire.exe"
    return exe if exe.is_file() else None


def messagebox_yes(title: str, text: str) -> bool:
    from tkinter import messagebox

    return messagebox.askyesno(title, text)


def _to_slider(q: float) -> float:
    import math

    return math.log10(max(q, 0) + 1)


def _from_slider(v: float) -> float:
    q = 10**v - 1
    return float(round(q)) if q >= 10 else round(q, 1)


def wrap(text: str, width: int) -> str:
    import textwrap

    return "\n".join(textwrap.wrap(text, width)[:3])


def fmt(q: float) -> str:
    q = float(q)
    return f"{q:.0f}" if q >= 10 or q == int(q) else f"{q:.1f}".replace(".", ",")


def silver(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def mood(q: float) -> str:
    if q <= 0:
        return "😴 nada"
    if q < 5:
        return "🐢 tranquilo"
    if q < 50:
        return "🚶 ritmo bom"
    if q < 300:
        return "🏃 puxado"
    return "🔥 modo indústria"


def selftest() -> int:
    """Checks the frozen build without opening a window (exit code 0 = ok)."""
    from PIL import features

    import bdo_empire.data_store as ds
    from bdo_empire import craft_goals, trade_crates, wizard_data  # noqa: F401

    assert features.check("webp"), "Pillow without webp support"
    assert ds.is_file("plantzone_drops.json"), "bundled data missing"
    assert trade_levels()[-1] == ("Guru 80", 170)
    return 0


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    app = GoalsWizard()
    app.mainloop()


if __name__ == "__main__":
    main()
