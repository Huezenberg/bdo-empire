# wizard.py
"""Assistente de Metas: a guided, playful way to build the Item Goals file, hosted by Blight.

Journey: boas-vindas -> 1 Mochila (what to make) -> 2 Ritmo (share of all nodes, up to every node)
-> 3 Caravana (trade crates to add) -> 4 Compras (optional shopping list) -> 5 Pergaminho (save).
Writes metas.json (the choices) and goals.json ({"shares": {material: fraction}} for the optimizer).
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
STAGES = ["Mochila", "Ritmo", "Caravana", "Compras", "Pergaminho"]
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
        self.backpack: dict[int, float] = {}  # item -> share of all nodes (0..1)
        self.crates: dict[str, float] = {}  # workshop recipe -> share of all nodes
        self.extra_shares: dict[
            int, float
        ] = {}  # node materials added from the shopping list
        self.craft_qty: dict[
            int, float
        ] = {}  # item -> total units to craft (shopping list)
        self.shopping: dict | None = None
        self.wm: dict | None = None
        self.ranking = False
        self._materials: dict = {}
        self._crate_mats: dict = {}
        self.crate_rows: list[dict] = []
        self.buy: set[int] = set()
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
        self.crate_search = ctk.StringVar()
        self.crate_search.trace_add(
            "write", lambda *_: self.after_idle(self.render_crates)
        )
        self.craft_search = ctk.StringVar()
        self.craft_search.trace_add(
            "write", lambda *_: self.after_idle(self.refresh_craft_hits)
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
            try:
                fn(*args)
            except Exception:  # noqa: BLE001
                self.report_callback_exception(*sys.exc_info())
        self.after(50, self._drain)

    def report_callback_exception(self, exc, val, tb):
        """Errors in a windowed exe are invisible: log them and say so on screen."""
        import traceback

        text = "".join(traceback.format_exception(exc, val, tb))
        try:
            with open(error_log_path(), "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
        try:
            self.set_status(f"Erro: {val} (detalhes em {error_log_path().name})")
            self.react("error", "judge")
        except Exception:  # noqa: BLE001, S110
            pass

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
        self.mascot = ctk.CTkLabel(
            bubble, text="", width=100, height=112, cursor="hand2"
        )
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
            img = render_blight(mood, 224)
            self.blight_imgs[mood] = ctk.CTkImage(
                light_image=img, dark_image=img, size=(100, 112)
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
        mood = {"welcome": "judge", "Compras": "judge", "Pergaminho": "wink"}.get(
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
            self.show_shopping,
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
            ("⏱", "Ritmo", "quanto dos nodes você quer, de pouco até todos"),
            ("🐫", "Caravana", "as caixas de comércio mais rentáveis para o seu nível"),
            (
                "🧾",
                "Compras",
                "opcional: lista de compras e custo de uma leva de crafting",
            ),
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
            self.backpack[item] = 0.5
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
    def materials_of(self, item: int) -> list[int]:
        """Node materials needed to make one `item` (the item itself when a node drops it)."""
        from bdo_empire.craft_goals import expand_targets

        key = (item, frozenset(self.buy))
        if key not in self._materials:
            drops = set(self.data["node_counts"])
            if item in drops:
                self._materials[key] = [item]
                return [item]
            res = expand_targets(
                {item: 1}, self.data["recipes"]["recipes"], drops, buy=self.buy
            )
            self._materials[key] = [int(i) for i in res["items"]]
        return self._materials[key]

    def crate_materials(self, rcp: str) -> list[int]:
        from bdo_empire.craft_goals import expand_targets
        from bdo_empire.trade_crates import crate_material_targets

        if rcp not in self._crate_mats and self.wm is not None:
            targets = crate_material_targets(self.wm, {rcp: 1})
            res = expand_targets(
                targets, self.data["recipes"]["recipes"], set(self.data["node_counts"])
            )
            self._crate_mats[rcp] = [int(i) for i in res["items"]]
        return self._crate_mats.get(rcp, [])

    def goal_shares(self) -> dict[str, float]:
        shares: dict[int, float] = {}

        def put(mat: int, share: float):
            shares[mat] = max(shares.get(mat, 0.0), share)

        for item, share in self.backpack.items():
            if share > 0 and item not in self.buy:
                for mat in self.materials_of(item):
                    put(mat, share)
        for rcp, share in self.crates.items():
            for mat in self.crate_materials(rcp):
                put(mat, share)
        for mat, share in self.extra_shares.items():
            put(mat, share)
        return {
            str(k): round(v, 2) for k, v in sorted(shares.items(), key=lambda x: -x[1])
        }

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
        ctk.CTkLabel(
            frame,
            text="Arraste a barra: no máximo, o Optimizer tenta pegar TODOS os nodes que dão os materiais desse item. "
            "No meio, metade deles. Ele cuida do resto.",
            text_color="gray70",
            wraplength=1000,
            justify="left",
        ).pack(anchor="w", padx=8, pady=(4, 8))
        counts = self.data["node_counts"]
        for item, share in list(self.backpack.items()):
            row = ctk.CTkFrame(frame)
            row.pack(fill="x", pady=5, padx=4)
            icon = ctk.CTkLabel(row, text="", width=ICON)
            icon.pack(side="left", padx=8, pady=6)
            self.with_icon(item, icon)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                info, text=self.name(item), anchor="w", font=ctk.CTkFont(weight="bold")
            ).pack(anchor="w")
            mats = self.materials_of(item)
            n_nodes = sum(counts.get(m, 0) for m in mats)
            names = ", ".join(f"{self.name(m)} ({counts.get(m, 0)})" for m in mats[:4])
            more = f" e mais {len(mats) - 4}" if len(mats) > 4 else ""
            ctk.CTkLabel(
                info,
                text=f"{len(mats)} materiais de node, {n_nodes} nodes no mapa: {names}{more}"
                if mats
                else "Nenhum node dá esse item ou os materiais dele (só NPC ou mercado).",
                anchor="w",
                justify="left",
                wraplength=520,
                text_color="gray70",
            ).pack(anchor="w")
            label = ctk.CTkLabel(row, text=share_label(share), width=200, anchor="w")
            slider = ctk.CTkSlider(row, from_=0, to=100, number_of_steps=20, width=220)
            slider.set(share * 100)

            def on_slide(v, i=item, lbl=label):
                s = round(v) / 100
                self.backpack[i] = s
                lbl.configure(text=share_label(s))
                self.rhythm_reaction(i, s)

            slider.configure(command=on_slide)
            buy = ctk.CTkCheckBox(
                row,
                text="vou comprar pronto",
                command=lambda i=item: self.toggle_buy(i),
            )
            if item in self.buy:
                buy.select()
            buy.pack(side="right", padx=8)
            label.pack(side="right", padx=6)
            slider.pack(side="right", padx=6)

    def rhythm_reaction(self, item: int, s: float):
        band = (
            "tiny"
            if 0 < s <= 0.15
            else "huge"
            if s >= 1.0
            else "zero"
            if s == 0
            else "ok"
        )
        if self._rhythm_band.get(item, "ok") != band:
            self._rhythm_band[item] = band
            if band == "tiny":
                self.react("tiny", "judge")
            elif band == "huge":
                self.react("huge", "wow")
                self.reward("add", achievement="industry")
            elif band == "zero":
                self.react("remove", "judge")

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
            width=130,
        ).pack(side="left")
        ctk.CTkLabel(top, text="Mercado:").pack(side="left", padx=(12, 6))
        ctk.CTkOptionMenu(top, values=REGIONS, variable=self.region_var, width=70).pack(
            side="left"
        )
        self.rank_btn = ctk.CTkButton(
            top,
            text="🐫 Mostrar as caixas mais rentáveis",
            fg_color=ACCENT,
            text_color="black",
            command=self.rank,
        )
        self.rank_btn.pack(side="left", padx=12)
        search = ctk.CTkEntry(top, textvariable=self.crate_search, width=200)
        search.pack(side="right", padx=(4, 10))
        search.bind("<Return>", lambda _e: self.render_crates())
        search.bind("<KeyRelease>", lambda _e: self.after_idle(self.render_crates))
        ctk.CTkLabel(top, text="🔎 Buscar caixa:").pack(side="right")
        ctk.CTkLabel(
            self.body,
            text="Opcional. Marque as caixas que quer fazer: os materiais delas entram nas metas dos nodes.",
            text_color="gray70",
        ).pack(anchor="w", padx=8)
        self.crate_frame = ctk.CTkScrollableFrame(self.body)
        self.crate_frame.pack(fill="both", expand=True)
        if self.crate_rows:
            self.render_crates()
        else:
            ctk.CTkLabel(
                self.crate_frame, text="Calculando as caixas para o seu nível... 🐪💨"
            ).pack(pady=30)
            self.rank()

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
        if self.ranking:
            return
        self.ranking = True
        self.rank_btn.configure(state="disabled", text="Calculando... 🐪💨")
        level, region = self.level_number(), self.region_var.get()
        recipes = self.data["recipes"]["recipes"]
        drops = set(self.data["node_counts"])

        def work():
            from bdo_empire import trade_crates as tc
            from bdo_empire.craft_goals import expand_targets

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
                for r in rows:
                    exp = expand_targets(
                        tc.crate_material_targets(wm, {r["recipe"]: 1}), recipes, drops
                    )
                    r["n_nodes"], r["n_steps"], r["n_buy"] = (
                        len(exp["items"]),
                        len(exp["crafts"]),
                        len(exp["buy"]),
                    )
                assign_ease(rows)
            except Exception as e:  # noqa: BLE001
                self.post(self.set_status, f"Falhou ao calcular: {e}")
                self.post(self.react, "error", "judge")
                wm, rows = None, None
            self.post(self.rank_done, wm, rows)

        threading.Thread(target=work, daemon=True).start()

    def rank_done(self, wm, rows):
        self.ranking = False
        if rows is not None:
            self.wm = wm
            self.crate_rows = rows
        if self.stage != 2:
            return
        self.rank_btn.configure(state="normal", text="🐫 Recalcular")
        if rows is None:
            return
        n_profit = sum(1 for r in rows if r["profit"] > 0)
        self.set_status(
            f"{n_profit} caixas dão lucro com {self.level_var.get()} "
            f"(a busca mostra também as {len(rows) - n_profit} que dão prejuízo)."
        )
        self.react("rank", "judge")
        self.reward("rank", once_key="rank", achievement="rank")
        self.render_crates()

    def render_crates(self):
        if (
            self.stage != 2
            or not hasattr(self, "crate_frame")
            or not self.crate_frame.winfo_exists()
        ):
            return
        for w in self.crate_frame.winfo_children():
            w.destroy()
        query = fold(self.crate_search.get())
        rows = [
            (n, r)
            for n, r in enumerate(self.crate_rows, 1)
            if (not query and r["profit"] > 0)
            or (
                query
                and (
                    query in fold(self.name(int(r["crate"])))
                    or query in fold(r["name"])
                )
            )
        ]
        self.crate_cards = {}
        if not rows:
            text = (
                "Ainda calculando as caixas, a busca aparece em seguida... 🐪💨"
                if self.ranking
                else "Nenhuma caixa encontrada."
            )
            ctk.CTkLabel(self.crate_frame, text=text).pack(pady=30)
            return
        for rank_no, row in rows[:MAX_RESULTS]:
            item = int(row["crate"])
            card = ctk.CTkFrame(self.crate_frame, border_width=2)
            card.configure(border_color=self.card_border(row["recipe"], card))
            card.pack(fill="x", pady=4, padx=4)
            self.crate_cards[row["recipe"]] = card
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank_no, f"#{rank_no}")
            ctk.CTkLabel(card, text=medal, width=44, font=ctk.CTkFont(size=16)).pack(
                side="left", padx=(10, 4), pady=8
            )
            icon = ctk.CTkLabel(card, text="", width=ICON)
            icon.pack(side="left", padx=4, pady=8)
            self.with_icon(item, icon)
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=6, pady=8)
            ctk.CTkLabel(
                info, text=self.name(item), font=ctk.CTkFont(weight="bold"), anchor="w"
            ).pack(anchor="w")
            ctk.CTkLabel(
                info,
                text=f"🏭 Fazer em {row['craft_in']}   🚚 Entregar em {row['deliver_to']} "
                f"(+{row['distance_bonus'] * 100:.0f}% pela distância)",
                anchor="w",
                text_color="gray75",
            ).pack(anchor="w")
            label, color = EASE[row.get("ease", 1)]
            ctk.CTkLabel(
                info,
                text=f"{label}: {row.get('n_nodes', 0)} materiais de node, {row.get('n_steps', 0)} etapas de "
                f"processamento, {row.get('n_buy', 0)} do NPC/mercado",
                anchor="w",
                text_color=color,
            ).pack(anchor="w")
            profit = row["profit"]
            ctk.CTkLabel(
                card,
                text=f"💰 {silver(profit)}\npor caixa"
                if profit > 0
                else f"📉 {silver(profit)}\nprejuízo",
                text_color="#7dd35f" if profit > 0 else "#e5484d",
                font=ctk.CTkFont(weight="bold"),
                width=130,
            ).pack(side="left", pady=6)
            switch = ctk.CTkSwitch(
                card,
                text="Nas metas",
                command=lambda r=row["recipe"]: self.toggle_crate(r),
            )
            if row["recipe"] in self.crates:
                switch.select()
            switch.pack(side="left", padx=(12, 14), pady=8)
        if len(rows) > MAX_RESULTS:
            ctk.CTkLabel(
                self.crate_frame,
                text=f"Mostrando {MAX_RESULTS} de {len(rows)}. Use a busca.",
            ).pack(pady=8)

    def toggle_crate(self, rcp: str):
        if rcp in self.crates:
            del self.crates[rcp]
            self.react("remove", "judge")
        else:
            self.crates[rcp] = 0.5
            self.react("crate", "wink")
            self.reward("crate", once_key=f"crate-{rcp}", achievement="first_crate")
        self.set_status(f"🐫 {len(self.crates)} tipos de caixa nas metas.")
        card = getattr(self, "crate_cards", {}).get(rcp)
        if card is not None and card.winfo_exists():
            card.configure(border_color=self.card_border(rcp, card))

    def card_border(self, rcp: str, card) -> str | tuple:
        return ACCENT if rcp in self.crates else card.cget("fg_color")

    # ---------- 4 shopping list ----------
    def show_shopping(self):
        self.say("Compras")
        top = ctk.CTkFrame(self.body)
        top.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(
            top,
            text="Opcional: diga quantos vai craftar no total e eu monto a lista de compras com o custo.",
            anchor="w",
        ).pack(side="left", padx=12, pady=8)
        ctk.CTkButton(
            top,
            text="🧾 Gerar lista de compras",
            fg_color=ACCENT,
            text_color="black",
            command=self.make_shopping,
        ).pack(side="right", padx=10)

        pick = ctk.CTkFrame(self.body)
        pick.pack(fill="x", pady=(0, 6))
        self.craft_list = ctk.CTkFrame(pick, fg_color="transparent")
        self.craft_list.pack(fill="x", padx=8, pady=4)
        add = ctk.CTkFrame(pick, fg_color="transparent")
        add.pack(fill="x", padx=8, pady=(0, 6))
        ctk.CTkEntry(
            add,
            textvariable=self.craft_search,
            placeholder_text="🔎 adicionar outra receita...",
            width=260,
        ).pack(side="left")
        self.craft_hits = ctk.CTkFrame(add, fg_color="transparent")
        self.craft_hits.pack(side="left", padx=6)
        for item in self.backpack:
            if self.data["recipes"]["recipes"].get(str(item)):
                self.craft_qty.setdefault(item, 0)
        self.render_craft_list()

        self.shop_frame = ctk.CTkScrollableFrame(self.body)
        self.shop_frame.pack(fill="both", expand=True)
        if self.shopping:
            self.render_shopping()
        else:
            ctk.CTkLabel(
                self.shop_frame,
                text="Pode pular: clique em Próximo se não quiser a lista.",
            ).pack(pady=20)

    def render_craft_list(self):
        for w in self.craft_list.winfo_children():
            w.destroy()
        if not self.craft_qty:
            ctk.CTkLabel(
                self.craft_list,
                text="Nenhuma receita na lista. Busque abaixo.",
                text_color="gray70",
            ).pack(anchor="w")
        for idx, (item, qty) in enumerate(self.craft_qty.items()):
            cell = ctk.CTkFrame(self.craft_list)
            cell.grid(row=idx // 3, column=idx % 3, padx=4, pady=3, sticky="ew")
            icon = ctk.CTkLabel(cell, text="", width=ICON)
            icon.pack(side="left", padx=4)
            self.with_icon(item, icon)
            ctk.CTkLabel(
                cell,
                text=self.name(item),
                width=170,
                anchor="w",
                wraplength=170,
                justify="left",
            ).pack(side="left")
            var = ctk.StringVar(value=fmt(qty) if qty else "")

            def on_change(_e=None, i=item, v=var):
                text = v.get().strip().replace(".", "").replace(",", ".")
                try:
                    self.craft_qty[i] = max(0.0, float(text)) if text else 0.0
                except ValueError:
                    self.react("number", "judge")
                    v.set("")
                    self.craft_qty[i] = 0.0

            entry = ctk.CTkEntry(
                cell, textvariable=var, width=80, placeholder_text="qtd"
            )
            entry.pack(side="left", padx=4)
            entry.bind("<FocusOut>", on_change)
            entry.bind("<KeyRelease>", on_change)

    def refresh_craft_hits(self):
        if not hasattr(self, "craft_hits") or not self.craft_hits.winfo_exists():
            return
        for w in self.craft_hits.winfo_children():
            w.destroy()
        query = self.craft_search.get().strip().lower()
        if len(query) < 3:
            return
        cats = self.data["categories"]
        hits = [
            i
            for i in cats["culinaria"] + cats["alquimia"]
            if query in self.name(i).lower()
        ][:5]
        for item in hits:
            ctk.CTkButton(
                self.craft_hits,
                text=f"+ {short(self.name(item), 30)}",
                width=10,
                fg_color="gray25",
                command=lambda i=item: (
                    self.craft_qty.setdefault(i, 0),
                    self.craft_search.set(""),
                    self.render_craft_list(),
                ),
            ).pack(side="left", padx=2)

    def make_shopping(self):
        self.focus_set()
        crafts = {i: q for i, q in self.craft_qty.items() if q > 0}
        if not crafts:
            self.set_status("Diga quantos vai craftar em pelo menos uma receita.")
            self.react("empty", "judge")
            return
        for w in self.shop_frame.winfo_children():
            w.destroy()
        msg = ctk.CTkLabel(
            self.shop_frame, text="Consultando preços de NPC e do mercado... 🧮"
        )
        msg.pack(pady=20)
        shares, region, recipes, buy = (
            self.goal_shares(),
            self.region_var.get(),
            self.data["recipes"]["recipes"],
            set(self.buy),
        )

        def progress(n, total):
            self.post(
                lambda: (
                    msg.winfo_exists()
                    and msg.configure(
                        text=f"Consultando preços de NPC... {n}/{total} 🧮"
                    )
                )
            )

        def work():
            from bdo_empire.shopping import build_shopping

            try:
                result = build_shopping(
                    crafts, recipes, shares, buy=buy, region=region, progress=progress
                )
            except Exception as e:  # noqa: BLE001
                result = {"error": str(e)}
            self.post(self.shopping_done, result)

        threading.Thread(target=work, daemon=True).start()

    def shopping_done(self, result):
        if "error" in result:
            self.set_status(f"Não consegui montar a lista: {result['error']}")
            self.react("error", "judge")
            return
        self.shopping = result
        self.shopping_for = {i: q for i, q in self.craft_qty.items() if q > 0}
        self.reward("map", once_key="map", achievement="map")
        missing = sum(1 for n in result["nodes"] if not n["covered"])
        self.speak(
            blight.line("shopping")
            + f"\nTotal: {silver(result['total'])} de prata."
            + (
                f" E {missing} materiais de node estão fora das suas metas."
                if missing
                else ""
            ),
            "judge",
        )
        if self.stage == 3:
            self.render_shopping()

    def render_shopping(self):
        for w in self.shop_frame.winfo_children():
            w.destroy()
        res = self.shopping
        ctk.CTkLabel(
            self.shop_frame,
            text=f"🛒 Lista de compras · total {silver(res['total'])} prata",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#4ea3ff",
        ).pack(anchor="w", padx=8, pady=(8, 4))
        table = ctk.CTkFrame(self.shop_frame, fg_color="transparent")
        table.pack(fill="x", padx=8)
        heads = ["", "Item", "Quantidade", "Onde", "Preço un.", "Subtotal"]
        widths = [ICON, 300, 110, 110, 110, 140]
        for c, (h, w) in enumerate(zip(heads, widths)):
            ctk.CTkLabel(
                table, text=h, width=w, anchor="w", font=ctk.CTkFont(weight="bold")
            ).grid(row=0, column=c, sticky="w")
        where = {"npc": "NPC", "market": "Mercado", "unknown": "?"}
        for r, line in enumerate(res["buy"], 1):
            icon = ctk.CTkLabel(table, text="", width=ICON)
            icon.grid(row=r, column=0, pady=2)
            self.with_icon(line["item"], icon)
            vals = [
                self.name(line["item"]),
                silver(line["qty"]),
                where[line["source"]],
                silver(line["unit"]) if line["unit"] else "-",
                silver(line["cost"]) if line["unit"] else "-",
            ]
            for c, v in enumerate(vals, 1):
                ctk.CTkLabel(table, text=v, width=widths[c], anchor="w").grid(
                    row=r, column=c, sticky="w"
                )

        ctk.CTkLabel(
            self.shop_frame,
            text="⛏ Materiais que vêm dos nodes",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#7dd35f",
        ).pack(anchor="w", padx=8, pady=(14, 4))
        missing = [n for n in res["nodes"] if not n["covered"]]
        if missing:
            ctk.CTkButton(
                self.shop_frame,
                text=f"➕ Colocar os {len(missing)} que faltam nas metas (metade dos nodes)",
                fg_color="#2f6f3e",
                command=self.add_missing,
            ).pack(anchor="w", padx=8, pady=4)
        ctk.CTkLabel(
            self.shop_frame,
            text="Os que estão fora das metas aparecem primeiro. 🏪 indica que dá para comprar no NPC "
            "(às vezes compensa mais do que gastar um node).",
            text_color="gray70",
        ).pack(anchor="w", padx=8)
        nodes = ctk.CTkFrame(self.shop_frame, fg_color="transparent")
        nodes.pack(fill="x", padx=8)
        heads = ["", "Material", "Total", "NPC", "Metas", ""]
        widths = [ICON, 300, 110, 150, 140, 150]
        for c, (h, w) in enumerate(zip(heads, widths)):
            ctk.CTkLabel(
                nodes, text=h, width=w, anchor="w", font=ctk.CTkFont(weight="bold")
            ).grid(row=0, column=c, sticky="w")
        for r, n in enumerate(res["nodes"], 1):
            icon = ctk.CTkLabel(nodes, text="", width=ICON)
            icon.grid(row=r, column=0, pady=2)
            self.with_icon(n["item"], icon)
            vals = [
                (self.name(n["item"]), None),
                (silver(n["qty"]), None),
                (
                    f"🏪 sim, {silver(n['npc_price'])} un."
                    if n.get("npc_price")
                    else "não",
                    None,
                ),
                (
                    "✓ nas metas" if n["covered"] else "✗ fora das metas",
                    "#7dd35f" if n["covered"] else "#e5484d",
                ),
            ]
            for c, (v, color) in enumerate(vals, 1):
                ctk.CTkLabel(
                    nodes,
                    text=v,
                    width=widths[c],
                    anchor="w",
                    **({"text_color": color} if color else {}),
                ).grid(row=r, column=c, sticky="w")
            if not n["covered"]:
                ctk.CTkButton(
                    nodes,
                    text="➕ Pôr nas metas",
                    width=130,
                    height=26,
                    fg_color="#2f6f3e",
                    command=lambda i=n["item"]: self.add_one(i),
                ).grid(row=r, column=5, sticky="w", padx=4)

    def add_one(self, item: int):
        self.extra_shares[item] = 0.5
        for n in self.shopping["nodes"]:
            if n["item"] == item:
                n["covered"] = True
        self.react("add", "happy")
        self.reward("add", once_key=f"extra-{item}")
        self.render_shopping()

    def add_missing(self):
        for n in self.shopping["nodes"]:
            if not n["covered"]:
                self.extra_shares[n["item"]] = 0.5
                n["covered"] = True
        self.react("add", "happy")
        self.render_shopping()

    # ---------- 5 scroll ----------
    def spec(self) -> dict:
        return {
            "backpack": {str(k): v for k, v in self.backpack.items()},
            "crates": {str(k): v for k, v in self.crates.items()},
            "buy": sorted(self.buy),
            "extra": {str(k): v for k, v in self.extra_shares.items()},
            "crafts": {str(k): v for k, v in self.craft_qty.items() if v > 0},
        }

    def show_scroll(self):
        self.say("Pergaminho")
        shares = self.goal_shares()
        box = ctk.CTkFrame(self.body)
        box.pack(expand=True, fill="both", padx=40, pady=10)
        ctk.CTkLabel(
            box, text="📜 Pergaminho de metas", font=ctk.CTkFont(size=24, weight="bold")
        ).pack(pady=(24, 6))
        ctk.CTkLabel(
            box,
            text=f"{len(self.backpack)} itens na mochila · {len(self.crates)} caixas · "
            f"{len(shares)} materiais de node nas metas"
            + (
                f" · lista de compras de {silver(self.shopping['total'])} prata"
                if self.shopping
                else ""
            ),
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
        shares = self.goal_shares()
        if not shares:
            self.set_status("Nada nas metas ainda: escolha itens ou caixas.")
            self.react("empty", "judge")
            return
        out = Path(self.out_var.get())
        try:
            out.mkdir(parents=True, exist_ok=True)
            (out / "metas.json").write_text(
                json.dumps(self.spec(), indent=2, ensure_ascii=False), encoding="utf-8"
            )
            goals = {
                "items": {},
                "shares": shares,
                "names": {k: self.name(k) for k in shares},
            }
            (out / "goals.json").write_text(
                json.dumps(goals, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            if self.shopping:
                write_shopping_csv(
                    out / "lista_de_compras.csv", self.shopping, self.name
                )
        except OSError as e:
            self.set_status(f"Não consegui salvar: {e}")
            self.react("error", "judge")
            return
        self.saved_label.configure(
            text=f"🎉 Missão cumprida! Salvei em {out}:\n"
            f"• goals.json → escolha este no campo Item Goals do Optimizer\n"
            f"• metas.json → suas escolhas, para editar depois"
            + ("\n• lista_de_compras.csv → abre no Excel" if self.shopping else "")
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


def share_label(s: float) -> str:
    pct = f"{s * 100:.0f}% dos nodes"
    if s <= 0:
        return "😴 nada"
    if s <= 0.25:
        return f"🐢 {pct}"
    if s <= 0.5:
        return f"🚶 {pct}"
    if s < 1:
        return f"🏃 {pct}"
    return "🔥 todos os nodes possíveis"


EASE = {
    0: ("🟢 Fácil", "#7dd35f"),
    1: ("🟡 Médio", "#f2c94c"),
    2: ("🔴 Trabalhoso", "#ff8a3d"),
}


def assign_ease(rows: list[dict]) -> None:
    """Easy / medium / laborious by thirds of all crates (processing steps weigh the most)."""
    if not rows:
        return

    def score(r):
        return r["n_steps"] + 0.5 * r["n_nodes"] + 0.3 * r["n_buy"]

    scores = sorted(score(r) for r in rows)
    low, high = scores[len(scores) // 3], scores[2 * len(scores) // 3]
    for r in rows:
        r["ease"] = 0 if score(r) <= low else 1 if score(r) <= high else 2


def fold(text: str) -> str:
    """Lowercase without accents, so "valencia" finds "Valência"."""
    import unicodedata

    norm = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in norm if not unicodedata.combining(c))


def short(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def write_shopping_csv(path: Path, shopping: dict, name) -> None:
    import csv

    where = {"npc": "NPC", "market": "Mercado", "unknown": "?"}
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Item", "Quantidade", "Onde", "Preço unitário", "Subtotal"])
        for line in shopping["buy"]:
            w.writerow(
                [
                    name(line["item"]),
                    round(line["qty"]),
                    where[line["source"]],
                    line["unit"] or "",
                    line["cost"],
                ]
            )
        w.writerow(["TOTAL", "", "", "", shopping["total"]])
        w.writerow([])
        w.writerow(["Material de node", "Quantidade", "Nas metas"])
        for n in shopping["nodes"]:
            w.writerow(
                [name(n["item"]), round(n["qty"]), "sim" if n["covered"] else "não"]
            )


def wrap(text: str, width: int) -> str:
    import textwrap

    return "\n".join(textwrap.wrap(text, width)[:3])


def fmt(q: float) -> str:
    q = float(q)
    return f"{q:.0f}" if q >= 10 or q == int(q) else f"{q:.1f}".replace(".", ",")


def silver(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def selftest() -> int:
    """Checks the frozen build without opening a window (exit code 0 = ok)."""
    from PIL import features

    import bdo_empire.data_store as ds
    from bdo_empire import craft_goals, trade_crates, wizard_data  # noqa: F401

    assert features.check("webp"), "Pillow without webp support"
    assert ds.is_file("plantzone_drops.json"), "bundled data missing"
    assert trade_levels()[-1] == ("Guru 80", 170)
    from bdo_empire import shopping  # noqa: F401
    from bdo_empire.blight_art import render

    assert render("normal", 112).size[1] == 112
    assert fold("Valência Calpheon") == "valencia calpheon"
    return 0


def error_log_path() -> Path:
    base = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path.cwd()
    )
    return base / "assistente-erros.log"


def main():
    # A windowed exe has no console: give print() somewhere to go.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115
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
