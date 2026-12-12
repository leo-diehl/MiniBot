"""MiniBot's grouped controls, autosaved settings, and session status."""

import queue
import threading
import time
import sys
import json
import traceback
from datetime import datetime

import tkinter as tk
import customtkinter as ctk
import pyautogui
from PIL import Image

from src import screen_reader
from src.auto_fishing import FishingBot
from src.auto_logout import green_bar_pixels
from src.auto_boots import WORN_THRESHOLD, load_worn_boots, save_worn_boots, worn_score
from src.auto_rings import (RingBot, empty_slot_score, load_empty_slot, rebind_empty_slot, save_empty_slot,
                            switch_empty_slot_setup, EMPTY_THRESHOLD)
from src.flow import FlowError
from src.flow_page import FlowPage
from src.flow_settings import flow_from_cards, saved_flow_areas, setup_issues
from src.food_list_frame import FoodListFrame
from src.managers import config_manager as config
from src.managers.feature_manager import FeatureManager
from src.managers.bot_runner import BotRunner, region_tuple
from src.managers.popup_manager import PopupManager
from src.managers.settings_manager import SettingsManager
from src.area_picker import AreaPicker
from src.window_capture import (capture_window, describe_signature, find_game_window, window_origin,
                                 window_signature)
from src.activity_messages import DEFAULT_MESSAGES, validate_messages
from src.game_context import GameObserver
from src.session_log import write_session_log
from src.containers import find_containers
from src.restock import ROLES, Done, Restock, capture_supplies, load_roles, role_of, save_role
from src import incidents
from src.game_keyboard import GameKeyboard
from src.ui_components import ACCENT, AMBER, BG, BORDER, GREEN, MUTED, TEXT, CapturePreview, Disclosure, FeatureCard
from version import __version__


FEATURE_NAMES = {
    "food": "Food", "ring": "Rings", "rune": "Runes", "fish": "Fishing",
    "tab": "Tab switching", "logout": "Danger detection", "timer": "Logout timer",
    "boots": "Worn boots", "restock": "Rune restocking",
    "relog": "Server save",
    "dance": "Occasional turns", "chat": "Occasional text",
}
PAGE_DESCRIPTIONS = {
    "Character": "Keep your character supplied and equipped.",
    "Activities": "Choose what your bot does while you are away.",
    "Session": "Control your tabs, safety checks, and session length.",
    "Flow": "See your routine as phases, and build your own.",
}
SOUL_MODES = {"wait": "Wait for soul", "alternate": "Cast another spell", "stop": "Stop runes and rings"}


class MiniBotGUI(ctk.CTk):
    """Three task-oriented views and the flow, with shared session controls."""

    def __init__(self):
        super().__init__()
        self.title("MiniBot")
        self.geometry(self._initial_geometry())
        self.minsize(850, 680)
        self.configure(fg_color=BG)
        self._area_note = self._migrate_areas()
        self._setup_note = self._switch_screen_setup()
        self.settings = SettingsManager()
        self.runtime_settings = self.settings.snapshot()
        self._keyboard = GameKeyboard()
        self.feature_manager = FeatureManager(controls=self._keyboard)
        self.ring_bot = RingBot(controls=self._keyboard, trace=write_session_log)
        self._game_observer = GameObserver()
        self._next_context_poll = 0
        self._last_focus_summary = None
        self._picker = None
        self.popup_manager = PopupManager(self)
        self._events = queue.Queue()
        self._stop_event = threading.Event()
        self._worker = None
        self._start_job = None
        self._save_job = None
        self._closing = False
        self._loading = True
        self._errors = {}
        self._runner = None
        self._live_status = {}
        self._verification = {}
        self._unticked = {}     # feature: why the bot turned its switch off
        self._operation_id = 0
        self._operation_job = None
        self._operation_cancel = None
        self._teacher_window = None
        self.setup_sections, self.previews, self.field_errors = {}, {}, {}
        self._save_failed = False
        self.bot_running = False
        self.bot_start_time = 0
        self.cards, self.entries, self.variables = {}, {}, {}
        self.randomize = {}

        for key, value in self.settings.values.items():
            if key.endswith("_enabled") or key == "food_read_counts":
                self.variables[key] = ctk.BooleanVar(self, value=bool(value))
            elif key in ("rune_key", "fish_key", "ring_key", "ring_unequip_key", "logout_timer_minutes",
                         "ring_stall_minutes", "boots_soul_target",
                         "rune_soul_minimum", "rune_soul_resume",
                         "rune_soul_mode", "rune_fallback_key", "rune_mana_cost", "rune_fallback_mana_cost") or "_interval" in key:
                self.variables[key] = ctk.StringVar(self, value="" if value is None else str(value))

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._create_navigation()
        self._create_pages()
        self._create_character()
        self._create_activities()
        self._create_session()
        self._apply_flow = False
        self.flow_page = FlowPage(self.pages["Flow"], self.runtime_settings, self._cards_flow,
                                  on_change=self.queue_autosave, on_apply=self.apply_flow)
        self.flow_page.grid(row=0, column=0, sticky="ew")
        self._create_controls()
        self.show_page("Character")
        for number, page in enumerate(PAGE_DESCRIPTIONS, 1):
            self.bind(f"<Control-Key-{number}>", lambda event, page=page: self.show_page(page))
            if sys.platform == "darwin":
                self.bind(f"<Command-Key-{number}>", lambda event, page=page: self.show_page(page))
        self._loading = False
        for variable in self.variables.values():
            variable.trace_add("write", self.queue_autosave)
        self._refresh_statuses()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self._drain_events)
        if self._area_note:
            self.log(self._area_note)
        if self._setup_note:
            self.log(self._setup_note)

    def _create_navigation(self):
        sidebar = ctk.CTkFrame(self, fg_color="#151e2a", corner_radius=0, width=172)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(2 + len(PAGE_DESCRIPTIONS), weight=1)
        sidebar.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(sidebar, text="MiniBot", font=ctk.CTkFont(size=25, weight="bold"),
                     text_color=TEXT).grid(row=0, column=0, sticky="w", padx=22, pady=(30, 3))
        ctk.CTkLabel(sidebar, text="YOUR GAME, ON REPEAT", font=ctk.CTkFont(size=10),
                     text_color=MUTED).grid(row=1, column=0, sticky="w", padx=22, pady=(0, 30))
        self.nav_buttons = {}
        for row, name in enumerate(PAGE_DESCRIPTIONS, 2):
            button = ctk.CTkButton(
                sidebar, text=name, anchor="w", height=42, corner_radius=8,
                fg_color="transparent", hover_color=BORDER, text_color=MUTED,
                font=ctk.CTkFont(size=14), command=lambda name=name: self.show_page(name),
            )
            button.grid(row=row, column=0, sticky="ew", padx=12, pady=4)
            self.nav_buttons[name] = button
        ctk.CTkButton(sidebar, text=f"About · v{__version__}", command=self.show_about,
                      fg_color="transparent", hover_color=BORDER, text_color=MUTED,
                      anchor="w").grid(row=3 + len(PAGE_DESCRIPTIONS), column=0, sticky="ew", padx=12, pady=18)

    def _create_pages(self):
        content = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        content.grid(row=0, column=1, sticky="nsew", padx=(20, 14), pady=(24, 10))
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(2, weight=1)
        self.page_title = ctk.CTkLabel(content, text="", text_color=TEXT,
                                      font=ctk.CTkFont(size=28, weight="bold"))
        self.page_title.grid(row=0, column=0, sticky="w", padx=8)
        self.save_status = ctk.CTkLabel(content, text="Changes save automatically", text_color=MUTED,
                                       font=ctk.CTkFont(size=11))
        self.save_status.grid(row=0, column=1, sticky="e", padx=8)
        self.page_description = ctk.CTkLabel(content, text="", text_color=MUTED)
        self.page_description.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 20))
        self.pages = {}
        self.page_scroll = ctk.CTkScrollableFrame(content, fg_color=BG, scrollbar_button_color=BORDER,
                                                 corner_radius=0)
        self.page_scroll.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.page_scroll.grid_columnconfigure(0, weight=1)
        # CustomTkinter 5.2 only handles <MouseWheel>, with Tk 8.6 deltas; Tk 9 on
        # macOS reports trackpads as <TouchpadScroll> and wheel notches as 120s.
        self.unbind_all("<MouseWheel>")
        self.bind_all("<MouseWheel>", self._on_mouse_wheel, add="+")
        if self.tk.call("info", "commands", "::tk::PreciseScrollDeltas"):
            self.bind_all("<TouchpadScroll>", self._on_touchpad_scroll, add="+")
        for name in PAGE_DESCRIPTIONS:
            page = ctk.CTkFrame(self.page_scroll, fg_color=BG, corner_radius=0)
            page.grid(row=0, column=0, sticky="nsew")
            page.grid_columnconfigure(0, weight=1)
            self.pages[name] = page

    def _initial_geometry(self):
        """Full usable height (below the menu bar, above the Dock), 1000 wide."""
        width, height, top = 1000, 820, 0
        try:
            if sys.platform == "darwin":
                import AppKit
                screen = AppKit.NSScreen.mainScreen()
                full, visible = screen.frame(), screen.visibleFrame()
                top = int(full.size.height - visible.origin.y - visible.size.height)
                height = int(visible.size.height) - 28        # the title bar
            else:
                height = self.winfo_screenheight() - 80
        except Exception:
            pass
        return f"{width}x{max(680, height)}+{max(0, (self.winfo_screenwidth() - width) // 2)}+{top}"

    def _over_page_scroll(self, widget):
        if isinstance(widget, str):
            try:
                widget = self.nametowidget(widget)
            except (KeyError, TypeError):
                return False
        canvas = self.page_scroll._parent_canvas
        while widget is not None:
            if widget is canvas or widget is self.page_scroll:
                return True
            if isinstance(widget, (ctk.CTkTextbox, tk.Text)):
                return False        # text boxes scroll themselves
            widget = getattr(widget, "master", None)
        return False

    def _scroll_page(self, pixels):
        canvas = self.page_scroll._parent_canvas
        region = canvas.bbox("all")
        total = region[3] - region[1] if region else 0
        if total <= canvas.winfo_height() or not pixels:
            return
        canvas.yview_moveto(max(0.0, min(1.0, canvas.yview()[0] + pixels / total)))

    def _on_mouse_wheel(self, event):
        if self._over_page_scroll(event.widget):
            delta = event.delta
            self._scroll_page(-delta * (0.5 if abs(delta) >= 120 else 20))

    def _on_touchpad_scroll(self, event):
        if self._over_page_scroll(event.widget):
            dx, dy = self.tk.splitlist(self.tk.call("::tk::PreciseScrollDeltas", event.delta))
            self._scroll_page(-float(dy))

    def show_page(self, name):
        self.current_page = name
        for page_name, page in self.pages.items():
            if page_name == name:
                page.grid(row=0, column=0, sticky="ew")
            else:
                page.grid_remove()
            self.nav_buttons[page_name].configure(
                fg_color=BORDER if page_name == name else "transparent",
                text_color=TEXT if page_name == name else MUTED,
            )
        self.page_scroll._parent_canvas.yview_moveto(0)
        self.page_title.configure(text=name)
        self.page_description.configure(text=PAGE_DESCRIPTIONS[name])
        self._refresh_statuses()
        # Cocoa/Tk can defer drawing controls restored by grid until mapping.
        self.after_idle(self._refresh_statuses)

    def _card(self, page, feature, description):
        card = FeatureCard(self.pages[page], FEATURE_NAMES[feature], description,
                           self.variables[f"{feature}_enabled"])
        card.grid(row=len(self.pages[page].grid_slaves()), column=0, sticky="ew", pady=(0, 14), padx=(0, 6))
        self.cards[feature] = card
        return card.body

    def _entry(self, parent, row, label, key, placeholder=""):
        ctk.CTkLabel(parent, text=label, text_color=MUTED).grid(row=row, column=0, sticky="w", pady=5)
        field = ctk.CTkFrame(parent, fg_color="transparent")
        field.grid(row=row, column=1, sticky="e", pady=5)
        entry = ctk.CTkEntry(field, textvariable=self.variables[key], width=150,
                             placeholder_text=placeholder, fg_color=BG, border_color=BORDER,
                             text_color=TEXT)
        entry.grid(row=0, column=0, sticky="e")
        error = ctk.CTkLabel(field, text="", text_color=AMBER, wraplength=210,
                             justify="right", font=ctk.CTkFont(size=11))
        self.entries[key] = entry
        self.field_errors[key] = error
        return entry

    def _interval(self, parent, row, prefix):
        self._entry(parent, row, "Interval (seconds)", f"{prefix}_interval")
        variable = ctk.BooleanVar(self, value=self.settings.values[f"{prefix}_interval_max"] is not None)
        self.randomize[prefix] = variable
        toggle = ctk.CTkCheckBox(parent, text="Randomize interval", variable=variable,
                                text_color=MUTED, checkbox_width=18, checkbox_height=18,
                                fg_color=ACCENT, checkmark_color=BG)
        toggle.grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=(7, 4))
        maximum = ctk.CTkFrame(parent, fg_color="transparent")
        maximum.grid(row=row + 2, column=0, columnspan=2, sticky="ew")
        maximum.grid_columnconfigure(1, weight=1)
        self._entry(maximum, 0, "Maximum (seconds)", f"{prefix}_interval_max")

        def changed(*args):
            if variable.get():
                if not self.variables[f"{prefix}_interval_max"].get().strip():
                    self.variables[f"{prefix}_interval_max"].set(self.variables[f"{prefix}_interval"].get())
                maximum.grid()
            else:
                maximum.grid_remove()
            self.queue_autosave()

        variable.trace_add("write", changed)
        if not variable.get():
            maximum.grid_remove()

    def _setup(self, parent, row, title="Setup"):
        section = Disclosure(parent, title)
        section.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        feature = next(name for name, card in self.cards.items() if card.body is parent)
        self.setup_sections[feature] = section
        preview = CapturePreview(section.body)
        preview.grid(row=99, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.previews[feature] = preview
        return section.body

    def _button(self, parent, text, command, row=0, column=0):
        button = ctk.CTkButton(parent, text=text, command=command, fg_color=BORDER,
                               hover_color="#3b4d65", text_color=TEXT, height=33)
        button.grid(row=row, column=column, sticky="w", padx=(0, 8), pady=5)
        return button

    def _note(self, parent, text, row):
        ctk.CTkLabel(parent, text=text, text_color=MUTED, wraplength=530, justify="left",
                     anchor="w", font=ctk.CTkFont(size=12)).grid(
            row=row, column=0, columnspan=2, sticky="ew", pady=(2, 6))

    def _create_character(self):
        food = self._card("Character", "food", "Eat on a schedule, using foods in the order below.")
        self._interval(food, 0, "food")
        ctk.CTkCheckBox(food, text="Read counts and skip empty foods", variable=self.variables["food_read_counts"],
                        text_color=TEXT, checkbox_width=18, checkbox_height=18,
                        fg_color=ACCENT, checkmark_color=BG).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(14, 5))
        self.food_list = FoodListFrame(food, on_setup_area=lambda name, done: self.setup_area(None, name, done),
                                       on_change=self.queue_autosave, fg_color=BG)
        self.food_list.grid(row=4, column=0, columnspan=2, sticky="ew", pady=5)
        self.food_list.set_foods(self.settings.values["foods"])
        self._button(food, "+ Add food", self.food_list.add_food, row=5)
        setup = self._setup(food, 6, "Setup · food counts")
        self._note(setup, "Set each food's count area using its row above. Teach the digits once, then test reading them.", 0)
        self._button(setup, "Teach digits", lambda: self.capture_numbers(self.food_targets, teach=True), row=1)
        self._button(setup, "Test reading", lambda: self.capture_numbers(self.food_targets), row=1, column=1)

        rings = self._card("Character", "ring", "Equip a ring with a hotkey when the ring slot becomes empty.")
        self._entry(rings, 0, "Equip hotkey", "ring_key", "e.g. F8 or Ctrl+F8")
        self._entry(rings, 1, "Stop re-equipping after no rune for (min)", "ring_stall_minutes")
        self._entry(rings, 2, "Unequip hotkey (optional)", "ring_unequip_key", "empty: leave the ring on")
        self._note(rings, "Rings follow rune making. While Runes is on but no rune was cast for the minutes "
                          "above (the alternate spell does not count), rings are not re-equipped; with an unequip "
                          "hotkey the ring is also taken off. Both resume with the next rune. While soul recovers and "
                          "once the soft boots wear out, the ring comes off at once, also without that hotkey. Checks every second; after 3 unsuccessful equip "
                          "attempts Rings pauses and tries again 2 minutes later.", 3)
        self.ring_retry_button = self._button(rings, "Retry rings", self.retry_rings, row=4)
        self.ring_retry_button.grid_remove()
        setup = self._setup(rings, 5, "Setup · ring slot")
        self._note(setup, "Remove the equipped ring, then select the equipment slot. Calibration saves that exact area and its empty image together. Enter your game's equip shortcut in the hotkey field above.", 0)
        self.ring_steps = ctk.CTkLabel(setup, text="", text_color=MUTED, anchor="w", justify="left", wraplength=510)
        self.ring_steps.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
        self._button(setup, "Calibrate empty ring slot", lambda: self.setup_area("ring_region", "EMPTY equipment ring slot"), row=2)
        self.ring_test_button = self._button(setup, "Test detection", self.capture_ring, row=3)

    def _create_activities(self):
        runes = self._card("Activities", "rune", "Cast your rune hotkey at a fixed or randomized interval.")
        self._entry(runes, 0, "Rune hotkey", "rune_key", "e.g. F11")
        timing = ctk.CTkFrame(runes, fg_color="transparent")
        timing.grid(row=1, column=0, columnspan=2, sticky="ew")
        timing.grid_columnconfigure(1, weight=1)
        self._interval(timing, 0, "rune")
        ctk.CTkCheckBox(runes, text="Cast when enough mana is available", variable=self.variables["rune_mana_enabled"],
                        text_color=TEXT, checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
                        checkmark_color=BG).grid(row=2, column=0, columnspan=2, sticky="w", pady=(14, 5))
        mana = ctk.CTkFrame(runes, fg_color="transparent")
        mana.grid(row=3, column=0, columnspan=2, sticky="ew")
        mana.grid_columnconfigure(1, weight=1)
        self._entry(mana, 0, "Mana needed per rune", "rune_mana_cost")
        self._note(mana, "Reads the number beside the blue mana bar. Waits for a mana decrease after casting; unreadable values pause spells.", 1)
        self.spell_retry_button = self._button(mana, "Retry spells", self.retry_spells, row=2)
        self.spell_retry_button.grid_remove()
        mana_setup = Disclosure(mana, "Setup · mana reading")
        mana_setup.grid(row=3, column=0, columnspan=2, sticky="ew", pady=8)
        self.setup_sections["mana"] = mana_setup
        self.mana_preview = CapturePreview(mana_setup.body)
        self.mana_preview.grid(row=99, column=0, columnspan=2, sticky="ew", pady=10)
        self.previews["mana"] = self.mana_preview
        self._button(mana_setup.body, "Select mana number", lambda: self.setup_area("mana_region", "mana number beside the blue bar"))
        self._button(mana_setup.body, "Teach digits", lambda: self.capture_numbers(self.mana_targets, teach=True), row=1)
        self._button(mana_setup.body, "Test reading", lambda: self.capture_numbers(self.mana_targets), row=1, column=1)
        ctk.CTkCheckBox(runes, text="Use soul-aware rune casting", variable=self.variables["rune_soul_enabled"],
                        text_color=TEXT, checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
                        checkmark_color=BG).grid(row=4, column=0, columnspan=2, sticky="w", pady=(14, 5))
        soul = ctk.CTkFrame(runes, fg_color="transparent")
        soul.grid(row=5, column=0, columnspan=2, sticky="ew")
        soul.grid_columnconfigure(1, weight=1)
        self._entry(soul, 0, "Soul needed per rune", "rune_soul_minimum")
        ctk.CTkLabel(soul, text="When soul is too low", text_color=MUTED).grid(row=1, column=0, sticky="w", pady=5)
        self.soul_mode_label = ctk.StringVar(self, value=SOUL_MODES.get(self.settings.values["rune_soul_mode"], SOUL_MODES["wait"]))
        ctk.CTkOptionMenu(soul, values=list(SOUL_MODES.values()), variable=self.soul_mode_label,
                          command=lambda label: self.variables["rune_soul_mode"].set(next(key for key, value in SOUL_MODES.items() if value == label)),
                          width=210, fg_color=BORDER, button_color=BORDER).grid(row=1, column=1, sticky="e", pady=5)
        fallback = ctk.CTkFrame(soul, fg_color="transparent")
        fallback.grid(row=2, column=0, columnspan=2, sticky="ew")
        fallback.grid_columnconfigure(1, weight=1)
        self._entry(fallback, 0, "Alternate spell hotkey", "rune_fallback_key")
        fallback_timing = ctk.CTkFrame(fallback, fg_color="transparent")
        fallback_timing.grid(row=1, column=0, columnspan=2, sticky="ew")
        fallback_timing.grid_columnconfigure(1, weight=1)
        self._entry(fallback_timing, 0, "Alternate interval (seconds)", "rune_fallback_interval")
        fallback_mana = ctk.CTkFrame(fallback, fg_color="transparent")
        fallback_mana.grid(row=2, column=0, columnspan=2, sticky="ew")
        fallback_mana.grid_columnconfigure(1, weight=1)
        self._entry(fallback_mana, 0, "Mana needed for alternate spell", "rune_fallback_mana_cost")
        self._note(fallback, "Choose a spell that does not consume soul. Also cast after the soft boots wear out, "
                             "while waiting for soul (Worn boots card).", 3)
        soul_behavior = ctk.CTkLabel(soul, text="", text_color=MUTED, wraplength=530, justify="left", anchor="w")
        soul_behavior.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 8))
        rest = ctk.CTkFrame(soul, fg_color="transparent")
        rest.grid(row=3, column=0, columnspan=2, sticky="ew")
        rest.grid_columnconfigure(1, weight=1)
        self._entry(rest, 0, "Make runes again when soul reaches", "rune_soul_resume", "e.g. 100")
        ctk.CTkCheckBox(rest, text="Until then, take off the soft boots and the ring",
                        variable=self.variables["rune_soul_rest_enabled"],
                        text_color=TEXT, checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
                        checkmark_color=BG).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 5))

        def update_soul_controls(*args):
            if self.variables["rune_mana_enabled"].get():
                timing.grid_remove()
                mana.grid()
                fallback_timing.grid_remove()
                fallback_mana.grid()
            else:
                timing.grid()
                mana.grid_remove()
                fallback_timing.grid()
                fallback_mana.grid_remove()
            # Worn boots' soul wait casts the alternate spell too: keep its hotkey reachable.
            # So does running out of blank runes.
            boots_wait = (self.variables["boots_enabled"].get() and self.variables["boots_soul_wait_enabled"].get()
                          or self.variables["restock_enabled"].get())
            if self.variables["rune_soul_enabled"].get() or boots_wait:
                soul.grid()
            else:
                soul.grid_remove()
            if self.variables["rune_soul_mode"].get() == "alternate" or boots_wait:
                fallback.grid()
            else:
                fallback.grid_remove()
            if self.variables["rune_soul_mode"].get() == "stop" or not self.variables["rune_soul_enabled"].get():
                rest.grid_remove()
            else:
                rest.grid()
            if self.variables["rune_soul_rest_enabled"].get():
                items = ("Both go into your main backpack: keep it open, with room for two items. The boots go back on "
                         "before runes resume, the ring with the next rune."
                         + ("" if self.variables["boots_enabled"].get() else
                            " Worn boots (Session page) is off, so the boots stay on."))
            else:
                items = ("The ring comes off after the Rings card's minutes without a rune and goes back on with "
                         "the next rune.")
            soul_behavior.configure(text={
                "wait": f"Waits for soul, then resumes rune casting. {items}",
                "alternate": f"Casts the alternate spell until soul recovers, then resumes runes. {items}",
                "stop": "Disables Runes and Rings until you enable them again. Other features continue.",
            }.get(self.variables["rune_soul_mode"].get(), "Choose a low-soul action"))

        self.variables["rune_soul_enabled"].trace_add("write", update_soul_controls)
        self.variables["rune_soul_mode"].trace_add("write", update_soul_controls)
        self.variables["rune_soul_rest_enabled"].trace_add("write", update_soul_controls)
        self.variables["rune_mana_enabled"].trace_add("write", update_soul_controls)
        self.variables["boots_enabled"].trace_add("write", update_soul_controls)
        self.variables["restock_enabled"].trace_add("write", update_soul_controls)
        self.variables["boots_soul_wait_enabled"].trace_add("write", update_soul_controls)
        update_soul_controls()
        setup = self._setup(runes, 6, "Setup · soul reading")
        self._note(setup, "Select the soul number, teach the digits from its capture, then Test reading. Rune casting resumes when soul reaches the number above.", 0)
        self._button(setup, "Select soul area", lambda: self.setup_area("soul_region", "soul points number"), row=1)
        self._button(setup, "Teach digits", lambda: self.capture_numbers(self.soul_targets, teach=True), row=2)
        self._button(setup, "Test reading", lambda: self.capture_numbers(self.soul_targets), row=2, column=1)
        self.soul_digits_label = ctk.CTkLabel(setup, text="", text_color=MUTED, wraplength=530, justify="left", anchor="w")
        self.soul_digits_label.grid(row=3, column=0, columnspan=2, sticky="ew", pady=5)

        restock = self._card("Activities", "restock", "When you run out of blank runes, put the finished runes away and "
                                                      "take new blanks.")
        self._note(restock, "Deposits full stacks of finished runes, then pulls the stacks of blanks that fit. If none "
                            "fits, the last, smaller stack of finished runes goes too. Every move is checked in the "
                            "containers and against the capacity number. If it cannot restock, it casts the alternate "
                            "spell and logs out when soul reaches the Worn boots card's number.", 0)
        self._note(restock, "Keep the containers open with every item in view, and stand next to the deposit and the "
                            "supply. Finished runes are Sudden Death runes for now.", 1)
        setup = self._setup(restock, 2, "Setup · containers and capacity")
        self._note(setup, "Select the capacity number (under Cap:). It uses the soul digits. Then open your containers, "
                          "find them, and say what each one is for.", 0)
        self._button(setup, "Select capacity", lambda: self.setup_area("capacity_region", "capacity number, under Cap:"), row=1)
        self._button(setup, "Test reading", lambda: self.capture_numbers(self.capacity_targets), row=1, column=1)
        self._button(setup, "Find open containers", self.find_containers, row=2)
        self._button(setup, "Test one move", self.test_restock, row=2, column=1)
        self._note(setup, "Test one move really moves one stack, the first one a restock would move.", 3)
        self.container_list = ctk.CTkFrame(setup, fg_color="transparent")
        self.container_list.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.container_list.grid_columnconfigure(1, weight=1)

        fish = self._card("Activities", "fish", "Find water in the selected game area and fish in cycles.")
        self._entry(fish, 0, "Fishing rod hotkey", "fish_key", "e.g. 0")
        setup = self._setup(fish, 1, "Setup · fishing area")
        self._note(setup, "Select the game area that contains the water you want to fish in.", 0)
        self._button(setup, "Select fishing area", lambda: self.setup_area("fishing_region", "game area"), row=1)
        self._button(setup, "Test water detection", lambda: self.test_area("fish"), row=2)

    def _create_session(self):
        tabs = self._card("Session", "tab", "Cycle through browser tabs with Ctrl+Tab.")
        self._interval(tabs, 0, "tab")
        danger = self._card("Session", "logout", "Log out when a green health bar appears in the battle list.")
        setup = self._setup(danger, 0, "Setup · battle list")
        self._note(setup, "Select only the battle list used to detect nearby players.", 0)
        self._button(setup, "Select battle list", lambda: self.setup_area("battlelist_region", "battle list"), row=1)
        self._button(setup, "Test detection", lambda: self.test_area("logout"), row=2)
        timer = self._card("Session", "timer", "Log out and stop the bot after a set amount of time.")
        self._entry(timer, 0, "Session length (minutes)", "logout_timer_minutes")
        self._note(timer, "Measured from session start. Edits update the remaining time immediately.", 1)
        if sys.platform == "darwin":
            ctk.CTkCheckBox(timer, text="Put the Mac to sleep after logging out",
                            variable=self.variables["timer_sleep_enabled"],
                            text_color=TEXT, checkbox_width=18, checkbox_height=18,
                            fg_color=ACCENT, checkmark_color=BG).grid(
                row=2, column=0, columnspan=2, sticky="w", pady=(8, 5))
            ctk.CTkCheckBox(timer, text="Train Magic level in bed when the session ends (timer and worn boots)",
                            variable=self.variables["bed_training_enabled"],
                            text_color=TEXT, checkbox_width=18, checkbox_height=18,
                            fg_color=ACCENT, checkmark_color=BG).grid(
                row=3, column=0, columnspan=2, sticky="w", pady=(0, 5))
            setup = self._setup(timer, 4, "Setup · bed")
            self._note(setup, "Stand on your runemaking spot, then select the head end (pillow) of your bed: "
                              "MiniBot right-clicks its centre and presses Train on the Magic row. If the "
                              "dialog does not show or the logout is not seen, it logs out with Cmd+L instead.", 0)
            self._button(setup, "Select the bed", lambda: self.setup_area("bed_region", "pillow end of your bed"), row=1)
            self._button(setup, "Test bed", self.test_bed, row=1, column=1)
            self._note(setup, "Test bed opens the training dialog and closes it with Escape (no training). "
                              "Tibia walks the character to the bed first, so walk back to your spot afterwards.", 2)
        boots = self._card("Session", "boots", "When the soft boots wear out (their sprite changes), put on "
                                               "a spare pair, or finish the session and log out.")
        self._note(boots, "Checks the boots slot every 10 seconds while in game; two matches in a row count as worn "
                          "out. The session ends like the logout timer, including bed training and the Mac sleep "
                          "if ticked there.", 0)
        swap = ctk.CTkFrame(boots, fg_color="transparent")
        swap.grid(row=1, column=0, columnspan=2, sticky="ew")
        swap.grid_columnconfigure(1, weight=1)
        ctk.CTkCheckBox(swap, text="Put on a spare pair first",
                        variable=self.variables["boots_swap_enabled"],
                        text_color=TEXT, checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
                        checkmark_color=BG).grid(row=0, column=0, columnspan=2, sticky="w", pady=(8, 5))
        self._note(swap, "Drags a charged pair from an open backpack onto the boots slot and carries on. The session "
                         "only winds down once none is left: the soft boots button on your action bar is greyed "
                         "out, or no spare pair is in sight for a minute. Keep the backpack with the spare open; from a trunk "
                         "the game refuses the swap.", 1)
        ctk.CTkCheckBox(boots, text="Before logging out, stop runes and the ring and wait for soul",
                        variable=self.variables["boots_soul_wait_enabled"],
                        text_color=TEXT, checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
                        checkmark_color=BG).grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 5))
        soul_wait = ctk.CTkFrame(boots, fg_color="transparent")
        soul_wait.grid(row=3, column=0, columnspan=2, sticky="ew")
        soul_wait.grid_columnconfigure(1, weight=1)
        self._entry(soul_wait, 0, "Log out when soul reaches", "boots_soul_target", "e.g. 200")
        self._note(soul_wait, "Until then: no runes and no ring; "
                              "the alternate spell from the Runes card keeps training mana, and food, danger "
                              "logout and the timer keep running. Reads the soul area from the Runes card; if soul "
                              "stays unreadable for 10 minutes, logs out anyway.", 1)

        def update_soul_wait(*args):
            if self.variables["boots_soul_wait_enabled"].get():
                soul_wait.grid()
            else:
                soul_wait.grid_remove()

        self.variables["boots_soul_wait_enabled"].trace_add("write", update_soul_wait)
        update_soul_wait()
        setup = self._setup(boots, 4, "Setup · boots slot")
        self._note(setup, "While your soft boots are worn out, select the boots slot (the inside of the slot, "
                          "like the ring slot). That capture is what MiniBot looks for.", 0)
        self._button(setup, "Capture worn boots", lambda: self.setup_area("boots_region", "boots slot with WORN soft boots"), row=1)
        self._button(setup, "Test detection", self.capture_boots, row=1, column=1)
        relog = self._card("Session", "relog", "Sit out the daily server save: log out at 09:55, "
                                               "back in at 10:15 (Berlin time, same as Stockholm).")
        self._note(relog, "Waits on the character list pressing Down and Up, then presses Enter until the "
                          "character is in game. Needs Tibia's \"stay logged in\", Tibia left in front, and "
                          "your character on the top row of the list.", 0)
        self._note(relog, "Also logs back in 30 s after any other disconnect (for example \"Connection lost\"), "
                          "closing the error box first; after 30 minutes it tries every 10. MiniBot's own logouts stop the bot, so they are never undone; "
                          "a logout you make yourself is.", 1)
        self._create_activity_controls()

    def _create_activity_controls(self):
        page = self.pages["Session"]
        ctk.CTkLabel(page, text="Activity", text_color=TEXT,
                     font=ctk.CTkFont(size=20, weight="bold")).grid(
            row=len(page.grid_slaves()), column=0, sticky="w", padx=6, pady=(10, 12))
        turns = self._card("Session", "dance", "Turn in 1–4 random directions with Cmd+arrow keys.")
        self._entry(turns, 0, "Min interval (minutes)", "dance_interval")
        self._entry(turns, 1, "Max interval (minutes)", "dance_interval_max")
        self._note(turns, "Waits for Tibia focus and 5 seconds without your input. Runs between other bot actions.", 2)
        text = self._card("Session", "chat", "Occasionally submit a message from your list to Local Chat.")
        self._entry(text, 0, "Min interval (minutes)", "chat_interval")
        self._entry(text, 1, "Max interval (minutes)", "chat_interval_max")
        self._note(text, "Messages, one per line. Known spell phrases are rejected; use intentional typos.", 2)
        field = ctk.CTkFrame(text, fg_color="transparent")
        field.grid(row=3, column=0, columnspan=2, sticky="ew", pady=5)
        field.grid_columnconfigure(0, weight=1)
        self.chat_messages = ctk.CTkTextbox(field, height=160, fg_color=BG, text_color=TEXT,
                                           border_color=BORDER, border_width=1)
        self.chat_messages.grid(row=0, column=0, sticky="ew")
        self.chat_messages.insert("1.0", "\n".join(self.settings.values["chat_messages"]))
        self.chat_messages.edit_modified(False)
        error = ctk.CTkLabel(field, text="", text_color=AMBER, wraplength=520, justify="left")
        self.entries["chat_messages"] = self.chat_messages
        self.field_errors["chat_messages"] = error

        def changed(event=None):
            if self.chat_messages.edit_modified():
                self.chat_messages.edit_modified(False)
                self.queue_autosave()

        self.chat_messages.bind("<<Modified>>", changed)
        self._button(text, "Restore suggested messages", self.restore_activity_messages, row=4)
        self._note(text, "Requires Chat On with its empty input focused. Uses #s for Local Chat. Interrupted drafts are left unsent and pause text/turns; plain function-key spells, rings, and food continue. Activity requires macOS input monitoring.", 5)

    def restore_activity_messages(self):
        self.chat_messages.delete("1.0", "end")
        self.chat_messages.insert("1.0", "\n".join(DEFAULT_MESSAGES))
        self.queue_autosave()

    def _create_controls(self):
        self.footer = ctk.CTkFrame(self, fg_color="#151e2a", corner_radius=0)
        self.footer.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.footer.grid_columnconfigure(0, weight=1)
        status = ctk.CTkFrame(self.footer, fg_color="transparent")
        status.grid(row=0, column=0, sticky="ew", padx=24, pady=(14, 2))
        self.session_status = ctk.CTkLabel(status, text="●  Stopped", text_color=MUTED,
                                          font=ctk.CTkFont(size=14, weight="bold"))
        self.session_status.pack(side="left")
        self.activity_toggle = ctk.CTkButton(status, text="▸ Activity", command=self.toggle_activity,
                                            fg_color="transparent", hover_color=BORDER, text_color=MUTED, width=90)
        self.activity_toggle.pack(side="right", padx=8)
        self.enabled_summary = ctk.CTkLabel(self.footer, text="", text_color=MUTED,
                                           anchor="w", font=ctk.CTkFont(size=11), wraplength=560)
        self.enabled_summary.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 14))
        buttons = ctk.CTkFrame(self.footer, fg_color="transparent")
        buttons.grid(row=0, column=1, rowspan=2, padx=(0, 24))
        self.stop_button = ctk.CTkButton(buttons, text="Stop", command=self.stop_bot, width=86,
                                        fg_color=BORDER, hover_color="#3b4d65", text_color=TEXT, state="disabled")
        self.stop_button.pack(side="left", padx=(0, 10))
        self.start_button = ctk.CTkButton(buttons, text="Start bot", command=self.start_bot, width=110,
                                         fg_color=ACCENT, hover_color="#a3c2ff", text_color=BG,
                                         font=ctk.CTkFont(size=13, weight="bold"))
        self.start_button.pack(side="left")
        self.activity_log = ctk.CTkTextbox(self.footer, height=135, fg_color=BG, text_color=MUTED,
                                          font=ctk.CTkFont(family="Menlo", size=11), state="disabled")
        self._activity_open = False

    def toggle_activity(self):
        self._activity_open = not self._activity_open
        self.activity_toggle.configure(text="▾ Activity" if self._activity_open else "▸ Activity")
        if self._activity_open:
            self.activity_log.grid(row=2, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 14))
        else:
            self.activity_log.grid_remove()

    def show_about(self):
        window = ctk.CTkToplevel(self)
        window.title("About MiniBot")
        window.geometry("350x180")
        window.resizable(False, False)
        window.transient(self)
        ctk.CTkLabel(window, text="MiniBot", font=ctk.CTkFont(size=24, weight="bold")).pack(pady=(24, 4))
        ctk.CTkLabel(window, text=f"Version {__version__}\nMade by j0k1m", text_color=MUTED).pack()

    def queue_autosave(self, *args):
        if self._loading or self._closing:
            return
        if any(self.variables[f"{feature}_enabled"].get() for feature in self._unticked):
            self._unticked = {}
        if self._save_job is not None:
            self.after_cancel(self._save_job)
        self.save_status.configure(text="Saving…", text_color=MUTED)
        self._save_job = self.after(400, self.flush_settings)

    def _raw_settings(self):
        raw = {key: variable.get() for key, variable in self.variables.items()}
        for prefix, variable in self.randomize.items():
            if not variable.get():
                raw[f"{prefix}_interval_max"] = ""
        raw["foods"] = self.food_list.get_foods(include_empty=True)
        raw["chat_messages"] = self.chat_messages.get("1.0", "end-1c")
        raw.update(self.flow_page.settings(apply=self._apply_flow or not self.bot_running))
        return raw

    def _saved_text(self):
        if self._errors:
            return "Fix highlighted fields"
        if not self.bot_running:
            return "All changes saved"
        # A running bot keeps its custom flow until Apply.
        held = self.runtime_settings["flow_custom"] and self.runtime_settings["flow_draft"] != self.runtime_settings["flow"]
        return "Saved · flow edits not applied yet" if held else "Saved · applied while running"

    def _cards_flow(self):
        values = self.runtime_settings
        return flow_from_cards(values, {feature for feature in FEATURE_NAMES if values[f"{feature}_enabled"]
                                        and self._feature_issue(feature, include_errors=False) is None})

    def apply_flow(self):
        """Let the running bot use the edited flow; it stays in its phase if that still exists."""
        self._apply_flow = True
        try:
            saved = self.flush_settings()
        finally:
            self._apply_flow = False
        if saved:
            self.log("Flow: edits applied")

    def flush_settings(self):
        if self._save_job is not None:
            self.after_cancel(self._save_job)
            self._save_job = None
        try:
            self._errors = self.settings.update(self._raw_settings())
            self._save_failed = False
            self.runtime_settings = self.settings.snapshot()
            self.save_status.configure(text=self._saved_text(), text_color=AMBER if self._errors else MUTED)
        except OSError as exc:
            self._save_failed = True
            self.save_status.configure(text="Could not save settings", text_color=AMBER)
            self.log(f"Settings could not be saved: {exc}")
        for key, entry in self.entries.items():
            entry.configure(border_color=AMBER if key in self._errors else BORDER)
            error = self.field_errors[key]
            if key in self._errors:
                error.configure(text=self._errors[key])
                error.grid(row=1, column=0, sticky="e")
            else:
                error.grid_remove()
        self._refresh_statuses()
        return not self._save_failed

    @staticmethod
    def _area_scale(area):
        """Screen scale an area was picked on (1 when unknown)."""
        window = area.get("window") if isinstance(area, dict) else None
        return round((window or {}).get("scale") or 1)

    @staticmethod
    def _valid_key(key, combinations=False):
        parts = key.lower().split("+") if combinations else [key.lower()]
        return all(part.strip() and part.strip() in pyautogui.KEYBOARD_KEYS for part in parts)

    def _feature_issue(self, feature, include_errors=True):
        values = self.runtime_settings
        fields = {
            "food": ("food_interval", "food_interval_max"),
            "rune": ("rune_interval", "rune_interval_max"),
            "tab": ("tab_interval", "tab_interval_max"),
            "timer": ("logout_timer_minutes",),
            "boots": ("boots_soul_target",),
            "dance": ("dance_interval", "dance_interval_max"),
            "chat": ("chat_interval", "chat_interval_max", "chat_messages"),
        }.get(feature, ())
        if feature == "restock":
            if not values.get("capacity_region"):
                return "Select the capacity number"
            if not screen_reader.can_read("capacity", self._area_scale(values.get("capacity_region"))):
                return "Teach the soul digits (Runes card); the capacity uses them too"
            roles = load_roles()
            missing = [name.lower() for role, name in ROLES.items() if not roles[role]]
            return f"Find open containers and choose the {', '.join(missing)}" if missing else None
        if feature == "rune" and values.get("flow_custom"):
            return None         # the spells come from the Flow page, which checks them itself
        if feature == "rune" and values["rune_mana_enabled"]:
            fields = ("rune_mana_cost",)
            if values["rune_mana_cost"] is None:
                return "Set the mana needed for your rune"
            if not values.get("mana_region"):
                return "Select the mana number beside the blue bar"
            if not screen_reader.can_read("mana", self._area_scale(values.get("mana_region"))):
                return "Teach mana digits, then test reading"
        if feature == "rune" and values["rune_soul_enabled"]:
            fields += ("rune_soul_minimum", "rune_soul_mode", "rune_soul_resume")
            if values["rune_soul_mode"] == "alternate":
                fields += (("rune_fallback_mana_cost",) if values["rune_mana_enabled"] else ("rune_fallback_interval",))
                if values["rune_mana_enabled"] and values["rune_fallback_mana_cost"] is None:
                    return "Set the mana needed for the alternate spell"
        for field in fields:
            if include_errors and field in self._errors:
                return self._errors[field]
        if feature in ("dance", "chat", "relog") and sys.platform != "darwin":
            return "Requires macOS" if feature == "relog" else "Session activity currently requires macOS"
        if feature == "chat":
            try:
                if not validate_messages(values["chat_messages"]):
                    return "Add at least one message"
            except ValueError as exc:
                return str(exc)
        if feature in ("rune", "fish", "ring"):
            key = values[f"{feature}_key"]
            if not key:
                return "Add a hotkey"
            if not self._valid_key(key, combinations=feature in ("ring", "rune")):
                return "Enter a valid hotkey"
        if feature == "rune" and values["rune_soul_enabled"]:
            if not values.get("soul_region"):
                return "Select the soul count area"
            if not screen_reader.can_read("soul", self._area_scale(values.get("soul_region"))):
                return "Teach the soul digits, then test reading"
            if values["rune_soul_mode"] == "alternate":
                if not values["rune_fallback_key"]:
                    return "Add an alternate spell hotkey"
                if not self._valid_key(values["rune_fallback_key"], combinations=True):
                    return "Enter a valid alternate spell hotkey"
        if feature == "food":
            foods = [food for food in values["foods"] if food["key"]]
            if not foods:
                return "Add a food hotkey"
            if any(not self._valid_key(food["key"]) for food in foods):
                return "Enter a valid hotkey for each food"
            if values["food_read_counts"] and any(not food.get("region") for food in foods):
                return "Set a count area for each food"
        region_key = {"fish": "fishing_region", "logout": "battlelist_region", "ring": "ring_region",
                      "boots": "boots_region"}.get(feature)
        if region_key and not values.get(region_key):
            return {"fish": "Select a fishing area", "logout": "Select the battle list", "ring": "Select the ring slot",
                    "boots": "Capture the worn boots"}[feature]
        if feature == "boots" and load_worn_boots(region_tuple(values.get("boots_region"))) is None:
            return "Capture the worn boots again (no image for this area)"
        if feature == "ring" and load_empty_slot(region_tuple(values.get("ring_region"))) is None:
            return "Calibrate the empty equipment ring slot"
        return None

    def _flow_issues(self):
        """What keeps a saved flow from running; always empty for the routine the cards describe."""
        try:
            return [f"Flow: {issue}" for issue in
                    setup_issues(self.runtime_settings, lambda key: self._valid_key(key, combinations=True),
                                 lambda font: screen_reader.can_read(
                                     font, self._area_scale(self.runtime_settings.get(f"{font}_region"))))]
        except FlowError as exc:
            return [f"Flow: {problem}" for problem in exc.problems]

    def _areas_in_use(self, enabled):
        """[(label, region, window signature)] for the areas enabled features read."""
        values = self.runtime_settings
        named = []
        if values.get("flow") is not None:
            named += [(label, key) for key, label in saved_flow_areas(values).items()]
        else:
            if (("rune" in enabled and values.get("rune_soul_enabled"))
                    or ("boots" in enabled and values.get("boots_soul_wait_enabled"))):
                named.append(("soul area", "soul_region"))
            if "rune" in enabled and values.get("rune_mana_enabled"):
                named.append(("mana area", "mana_region"))
        for feature, label, key in (("ring", "ring slot", "ring_region"), ("fish", "fishing area", "fishing_region"),
                                    ("logout", "battle list", "battlelist_region"),
                                    ("boots", "boots slot", "boots_region"),
                                    ("restock", "capacity area", "capacity_region")):
            if feature in enabled:
                named.append((label, key))
        areas = [(label, values.get(key), (values.get(key) or {}).get("window")) for label, key in named]
        if "food" in enabled and values.get("food_read_counts"):
            areas += [(f"food {food['key']} count area", food.get("region"), food.get("window"))
                      for food in values["foods"] if food.get("key")]
        return [area for area in areas if area[1]]

    def _area_window_issues(self, enabled):
        """Areas picked on a different Tibia window size or scale point at the wrong pixels."""
        areas = self._areas_in_use(enabled)
        if not areas:
            return []
        current = window_signature()
        if current is None:
            return ["Tibia window not found; open the client before starting"]
        from src import digit_reader
        in_use = {label for label, *_ in areas}
        unreadable = [font for font in ("soul", "mana")
                      if f"{font} area" in in_use
                      and current["scale"] != 1 and not digit_reader.load_models(font, current["scale"])
                      and not digit_reader.load_models(font, 1)]
        stale = [label for label, _, saved in areas if saved != current]
        issues = []
        if unreadable:
            issues.append(f"{' and '.join(unreadable).capitalize()} numbers cannot be read on "
                          f"{digit_reader.scale_name(current['scale'])} screens yet: collect samples "
                          f"(tools.collect_digits) and train (tools.train_digits)")
        if not stale:
            return issues
        return issues + [f"Tibia's window is now {describe_signature(current)}; select these again: {', '.join(stale)} "
                         f"(if you just moved Tibia to another screen, restart MiniBot to load that screen's setup)"]

    def _refresh_statuses(self):
        self._runnable_features = {feature for feature in FEATURE_NAMES
                                   if self._feature_issue(feature, include_errors=False) is None}
        self._feature_issues = {feature: self._feature_issue(feature) for feature in FEATURE_NAMES}
        enabled = [name for feature, name in FEATURE_NAMES.items() if self.variables[f"{feature}_enabled"].get()]
        self.enabled_summary.configure(text="Enabled: " + ", ".join(enabled) if enabled else "No features enabled")
        region = bool(self.runtime_settings.get("ring_region"))
        reference = load_empty_slot(region_tuple(self.runtime_settings.get("ring_region"))) is not None
        tested = self._verification.get("ring")
        self.ring_steps.configure(text=(
            f"{'✓' if region and reference else '○'} Empty slot calibrated    →    "
            f"{'✓' if tested else '○'} {'Tested this session' if tested else 'Test detection'}"))
        hints = [] if self.flow_page.problems else [issue.removeprefix("Flow: ") for issue in self._flow_issues()]
        self.flow_page.refresh(self.bot_running, self.runtime_settings.get("flow"), hints)
        self.ring_test_button.configure(state="normal" if region and reference else "disabled")
        known = sorted(screen_reader.load_templates("soul"))
        missing = sorted(set("0123456789") - set(known))
        self.soul_digits_label.configure(text=(
            f"Known digits: {', '.join(known) or 'none'}. " +
            (f"Still to teach: {', '.join(missing)}. Unreadable counts pause rune casting." if missing else "All digits taught; test reading next.")))
        self._render_statuses()

    def _render_statuses(self):
        for feature, card in self.cards.items():
            issue = self._feature_issues.get(feature)
            running = self.bot_running and self.runtime_settings[f"{feature}_enabled"]
            if issue:
                message, ready = issue, False
                if running and feature in self._runnable_features:
                    message += "; using the last saved settings"
            elif feature in self._unticked and not self.runtime_settings[f"{feature}_enabled"]:
                message, ready = self._unticked[feature], False
            elif running:
                message = self._live_status.get(feature, "Waiting for first action")
                ready = not (self._live_status.get(f"{feature}_paused") or message.startswith("Could not run:"))
            elif feature in self.previews:
                tested = self._verification.get(feature)
                message = f"Tested this session · {tested}" if tested else "Configured · not tested this session"
                ready = True
            else:
                message, ready = "Configured", True
            if (feature == "timer" and sys.platform == "darwin" and self.runtime_settings.get("bed_training_enabled")
                    and not self.runtime_settings.get("bed_region")):
                message += " · Bed training on, but no bed selected: logs out with Cmd+L"
                ready = False
            if self.runtime_settings.get("flow_custom") and feature in ("rune", "boots", "timer") and not issue:
                message, ready = self._custom_flow_status(feature, message, ready, running)
            elif feature == "boots" and not issue:
                warning = self._boots_soul_wait_warning()
                if warning:
                    message, ready = f"{message} · {warning}", False
            card.set_status(message, ready=ready)
        if self.bot_running and self._live_status.get("elapsed"):
            phase = (self._live_status.get("flow") or {}).get("label")
            self.session_status.configure(text=f"●  Running · {self._live_status['elapsed']}" + (f" · {phase}" if phase else ""),
                                          text_color=GREEN)
        if self.bot_running and self._live_status.get("game_waiting"):
            self.session_status.configure(text=f"●  {self._live_status['game_waiting']}", text_color=AMBER)
        if self.bot_running and self._live_status.get("activity_draft_pending"):
            self.session_status.configure(text="●  Unsent draft · text/turns paused", text_color=AMBER)
        self.flow_page.show_live(self._live_status.get("flow") if self.bot_running else None)
        if self.bot_running and self._live_status.get("ring_paused"):
            self.ring_retry_button.grid()
        else:
            self.ring_retry_button.grid_remove()
        if self.bot_running and self._live_status.get("mana_fault"):
            self.spell_retry_button.grid()
        else:
            self.spell_retry_button.grid_remove()

    def _custom_flow_status(self, feature, message, ready, running):
        """A custom flow replaces these cards' choices; say so instead of showing settings without effect."""
        if running:
            return message, ready
        if feature == "timer":
            data = self.runtime_settings.get("flow") or {}
            timed = any(condition["sensor"] == "session_minutes" for rule in data.get("transitions", ())
                        for condition in rule["when"])
            if timed:
                return "Session length is set in your custom flow (Flow page)", True
            # Harmless while its switch is off; on, it looks like a logout that will not come.
            return ("Your custom flow has no session time, so this timer does nothing (Flow page)",
                    not self.runtime_settings.get("timer_enabled"))
        return f"{message} · " + {
            "rune": "spells come from your custom flow (Flow page)",
            "boots": "what happens next comes from your custom flow (Flow page)"}[feature], ready

    def _boots_soul_wait_warning(self):
        """What keeps "wait for soul" from working as set, or None."""
        values = self.runtime_settings
        if not values.get("boots_soul_wait_enabled"):
            return None
        if not values.get("soul_region"):
            return "Soul wait on, but no soul area (Runes card): logs out at once"
        if not screen_reader.can_read("soul", self._area_scale(values.get("soul_region"))):
            return "Soul wait on: teach the soul digits (Runes card)"
        if values.get("rune_enabled") and not values.get("rune_fallback_key"):
            return "No alternate spell hotkey (Runes card): no spells while waiting for soul"
        if values.get("rune_enabled") and values.get("rune_mana_enabled") and values.get("rune_fallback_mana_cost") is None:
            return "Set the alternate spell's mana (Runes card) to cast it while waiting for soul"
        return None

    def retry_rings(self):
        if self._runner:
            self._runner.retry_rings.set()
            self.log("Rings retry requested")

    def retry_spells(self):
        if self._runner:
            self._runner.retry_spells.set()
            self.log("Spell retry requested")

    def _untick_features(self, features, reason):
        """The flow reached a phase that stops these features until the user is back."""
        for feature in features:
            self.variables[f"{feature}_enabled"].set(False)
        self.flush_settings()
        self._unticked = dict.fromkeys(features, f"Stopped because {reason}. Enable again when ready.")
        if not any(self.runtime_settings[f"{feature}_enabled"] for feature in FEATURE_NAMES):
            self.stop_bot()
        self._render_statuses()

    def log(self, message):
        write_session_log(message)
        self._events.put(("log", f"{datetime.now().strftime('%H:%M:%S')}  {message}"))

    def _post(self, callback, *args):
        self._events.put(("call", (callback, args)))

    def _drain_events(self):
        if self._closing:
            return
        now = time.monotonic()
        # A disabled text feature may still be holding an interrupted draft.
        # Keep observing until it is cleared so routine input can safely resume.
        activity_pending = self._runner is not None and (self._runner.activity.input_pending
                                                        or self._runner.activity.waiting_for_draft)
        game_features_on = any(self.runtime_settings.get(f"{feature}_enabled", False)
                               for feature in ("food", "rune", "ring", "fish"))
        if (self.bot_running and (game_features_on or self.runtime_settings["dance_enabled"] or self.runtime_settings["chat_enabled"]
                                  or self.runtime_settings.get("relog_enabled")
                                  or activity_pending)
                and now >= self._next_context_poll):
            context = self._game_observer.poll()
            summary = context.focus_summary()
            if summary != getattr(self, "_last_focus_summary", None):
                self._last_focus_summary = summary
                self.log(f"Game focus: {summary}")
            self._next_context_poll = now + 0.2
        for _ in range(100):
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "runtime":
                self._live_status = payload
                self._render_statuses()
            elif kind == "call":
                callback, args = payload
                callback(*args)
            else:
                self.activity_log.configure(state="normal")
                self.activity_log.insert("end", payload + "\n")
                if int(self.activity_log.index("end-1c").split(".")[0]) > 500:
                    self.activity_log.delete("1.0", "2.0")
                self.activity_log.see("end")
                self.activity_log.configure(state="disabled")
        self.after(100, self._drain_events)

    def _show_preview(self, feature, image, message, action=None, action_label=""):
        page = {"ring": "Character", "food": "Character", "rune": "Activities", "mana": "Activities",
                "fish": "Activities", "logout": "Session", "boots": "Session",
                "timer": "Session", "restock": "Activities"}[feature]
        if self.current_page != page:
            self.show_page(page)
        section = self.setup_sections[feature]
        if not section.expanded:
            section.toggle()
        self.previews[feature].show(image, message, action, action_label)
        self.after(150, self._reveal_setup, feature)

    def _reveal_setup(self, feature):
        if self._closing or not self.setup_sections[feature].winfo_ismapped():
            return
        self.update_idletasks()
        canvas = self.page_scroll._parent_canvas
        bounds = canvas.bbox("all")
        if bounds and bounds[3] > 0:
            y = self.setup_sections[feature].winfo_rooty() - self.page_scroll.winfo_rooty()
            canvas.yview_moveto(max(0, y / bounds[3]))

    def cancel_setup(self):
        self._operation_id += 1
        if self._operation_cancel is not None:
            self._operation_cancel.set()
        self._operation_cancel = None
        if self._operation_job is not None:
            self.after_cancel(self._operation_job)
            self._operation_job = None
        if self._teacher_window is not None:
            self._teacher_window.destroy()
            self._teacher_window = None
        if getattr(self, "_picker", None) is not None:
            self._picker.destroy()
            self._picker = None
        self.popup_manager.close_setup_popup()

    def _operation_current(self, operation):
        return not self._closing and operation == self._operation_id and self._operation_cancel is not None and not self._operation_cancel.is_set()

    def _start_operation(self):
        self.stop_bot()
        self.cancel_setup()
        self._operation_cancel = threading.Event()
        return self._operation_id, self._operation_cancel

    def _finish_operation(self, operation):
        if operation == self._operation_id:
            self._operation_cancel = None
            self._operation_job = None
            self.popup_manager.close_setup_popup()

    def _setup_prompt(self, operation, text):
        if self._operation_current(operation):
            self.popup_manager.show_setup_popup(text, self.cancel_setup)

    def setup_area(self, key, name, on_done=None):
        """Capture the Tibia window, then pick the area on that still image.

        Capturing runs on a worker thread (it waits on the screencapture
        process); the picker is a Tk window, so it opens on the main thread.
        """
        if not config.areas_in_window_space():
            self.log(self._area_note or "Restart MiniBot with Tibia open to convert saved areas first")
            return
        operation, cancel = self._start_operation()
        self._setup_prompt(operation, "Capturing the Tibia window…")

        def worker():
            try:
                window = find_game_window()
                if window is None:
                    raise RuntimeError("Tibia window not found. Open the client and try again.")
                shot, scale = capture_window(window)
                self._post(open_picker, shot, scale, window_signature(window, scale))
            except Exception as exc:
                self.log(f"Setup failed: {exc}")
                self._post(self._finish_operation, operation)

        def open_picker(shot, scale, signature):
            if not self._operation_current(operation):
                return
            self.popup_manager.close_setup_popup()
            current = config.load_region(key) if key else None
            initial = tuple(round(v * scale) for v in current) if current else None
            title = (f"Select the {name} (remove your ring first; Cancel and retry if it is still equipped)"
                     if key == "ring_region" else f"Select the {name}")
            self._picker = AreaPicker(self, shot, lambda area: picked(shot, scale, signature, area),
                                      title=title, initial=initial)

        def picked(shot, scale, signature, area):
            self._picker = None
            if not self._operation_current(operation):
                return
            if area is None:
                self._finish_operation(operation)
                self.log("Selection cancelled; previous area kept")
                return
            # The picker works in image pixels; saved areas are window points.
            region = tuple(max(1, round(v / scale)) if i >= 2 else round(v / scale) for i, v in enumerate(area))
            x, y, w, h = area
            image = shot.crop((x, y, x + w, y + h))
            self._complete_area_selection(key, name, region, image, on_done, operation, signature)

        threading.Thread(target=worker, daemon=True).start()

    def _complete_area_selection(self, key, name, region, image, on_done, operation, window=None):
        """Commit a selected area; ring selection also calibrates that exact crop."""
        if not self._operation_current(operation):
            return
        feature = {"ring_region": "ring", "soul_region": "rune", "mana_region": "mana", "fishing_region": "fish",
                   "battlelist_region": "logout", "boots_region": "boots",
                   "bed_region": "timer", "capacity_region": "restock"}.get(key, "food")
        if key:
            try:
                if key == "ring_region":
                    save_empty_slot(image, region)
                elif key == "boots_region":
                    save_worn_boots(image, region)
                config.save_region(region, key, window=window)
                self.settings.values[key] = config.load_config()[key]
                self.runtime_settings = self.settings.snapshot()
            except OSError as exc:
                self.log(f"Could not save calibration: {exc}")
                self._finish_operation(operation)
                self._refresh_statuses()
                return
        if on_done:
            on_done(region, window)
            self.flush_settings()
        self._verification.pop(feature, None)
        message = ("Empty ring slot calibrated: area and reference saved together. Next: Test detection."
                   if key == "ring_region" else f"Selected {name}: {region[2]} × {region[3]} window points. Saved automatically.")
        self._show_preview(feature, image, message)
        self._finish_operation(operation)
        self._refresh_statuses()
        self.log(f"{name.capitalize()} selected and saved")


    def _capture_later(self, worker):
        operation, cancel = self._start_operation()
        self._setup_prompt(operation, "Capturing in 3 seconds. Switch to the game; Cancel keeps your previous setup.")

        def capture():
            if not self._operation_current(operation):
                return
            try:
                worker(operation)
            except Exception as exc:
                self.log(f"Capture failed: {exc}")
            finally:
                self._post(self._finish_operation, operation)

        def begin():
            self._operation_job = None
            if not self._operation_current(operation):
                return
            self.popup_manager.close_setup_popup()
            self._operation_job = self.after(300, lambda: threading.Thread(target=capture, daemon=True).start())

        self._operation_job = self.after(3000, begin)

    def food_targets(self):
        return [(f"food_{food['key']}", "food", food["region"]) for food in self.food_list.get_foods()]

    def soul_targets(self):
        return [("soul", "soul", config.load_region("soul_region"))]

    def mana_targets(self):
        return [("mana", "mana", config.load_region("mana_region"))]

    def capacity_targets(self):
        return [("capacity", "capacity", config.load_region("capacity_region"))]

    def capture_numbers(self, targets_fn, teach=False):
        targets = targets_fn()
        if not targets or any(not region for _, _, region in targets):
            self.log("Select the number areas before capturing")
            if not self._activity_open:
                self.toggle_activity()
            return

        def worker(operation):
            captures = []
            for label, font, region in targets:
                path, image = screen_reader.save_debug_capture(label, region)
                mask = screen_reader.binarize(image, screen_reader.THRESHOLDS[font])
                boxes = screen_reader.split_number_digits(mask, font)
                screen_reader.save_debug_mask(path.replace(".png", "_seen.png"), mask, boxes)
                captures.append((label, font, image, mask, boxes))
                if not teach:
                    value, details, _ = screen_reader.read_image(image, font,
                                                                 scale=screen_reader.image_scale(image, region))
                    self._post(self._number_result, operation, font, image, label, value, details)
            if teach:
                self._post(self.ask_digits, operation, captures)

        self._capture_later(worker)

    def _number_result(self, operation, font, image, label, value, details):
        if not self._operation_current(operation):
            return
        feature = {"soul": "rune", "mana": "mana", "food": "food", "capacity": "restock"}[font]
        message = f"{label}: {value if value is not None else 'unknown'} ({details})"
        self._show_preview(feature, image, message)
        self._verification[feature] = str(value) if value is not None else "unreadable"
        self.log(message)
        self._refresh_statuses()

    def ask_digits(self, operation, captures):
        if not self._operation_current(operation) or not captures:
            return
        window = ctk.CTkToplevel(self)
        self._teacher_window = window
        window.title("Teach captured digits")
        window.geometry("540x390")
        window.transient(self)
        window.grab_set()
        preview = CapturePreview(window)
        preview.pack(fill="x", padx=20, pady=20)
        answer = ctk.StringVar(window)
        entry = ctk.CTkEntry(window, textvariable=answer, width=190, placeholder_text="Number in the image")
        entry.pack(pady=5)
        error = ctk.CTkLabel(window, text="", text_color=AMBER)
        error.pack()
        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(pady=10)
        pending = list(captures)

        def show_next():
            if not pending:
                window.destroy()
                self._teacher_window = None
                self._refresh_statuses()
                return
            label, font, image, mask, boxes = pending[0]
            preview.show(image, f"{label} · {len(boxes)} digits found. Enter the number shown above.")
            answer.set("")
            error.configure(text="")
            entry.focus_set()

        def save():
            label, font, image, mask, boxes = pending[0]
            text = answer.get().strip()
            if not text.isascii() or not text.isdigit() or len(text) != len(boxes):
                error.configure(text=f"Enter exactly {len(boxes)} captured digits, or Skip.")
                return
            try:
                for digit, box in zip(text, boxes):
                    screen_reader.save_template(font, digit, screen_reader.crop_box(mask, box))
            except OSError as exc:
                error.configure(text=f"Could not save digits: {exc}")
                return
            feature = {"soul": "rune", "mana": "mana", "food": "food", "capacity": "restock"}[font]
            self._show_preview(feature, image, f"{label}: taught {text}. Test reading next.")
            self.log(f"{label}: digit templates saved")
            pending.pop(0)
            show_next()

        def skip():
            pending.pop(0)
            show_next()

        ctk.CTkButton(buttons, text="Save digits", command=save).pack(side="left", padx=6)
        ctk.CTkButton(buttons, text="Skip", command=skip, fg_color=BORDER).pack(side="left", padx=6)
        entry.bind("<Return>", lambda event: save())
        window.protocol("WM_DELETE_WINDOW", lambda: (window.destroy(), setattr(self, "_teacher_window", None)))
        show_next()

    def capture_ring(self):
        region = config.load_region("ring_region")
        if not region:
            return

        def worker(operation):
            path, image = screen_reader.save_debug_capture("ring_slot", region)
            template = load_empty_slot(region)
            score = empty_slot_score(image, template) if template is not None else None
            self._post(self._ring_capture_result, operation, image, score, tuple(region))

        self._capture_later(worker)

    def capture_boots(self):
        region = config.load_region("boots_region")
        if not region:
            return

        def worker(operation):
            path, image = screen_reader.save_debug_capture("boots_slot", region)
            template = load_worn_boots(region)
            score = worn_score(image, template) if template is not None else None
            self._post(self._boots_capture_result, operation, image, score)

        self._capture_later(worker)

    def _boots_capture_result(self, operation, image, score):
        if not self._operation_current(operation):
            return
        if score is None:
            message = "No worn-boots image for this area. Use Capture worn boots."
        else:
            state = "Worn out: would log out" if score >= WORN_THRESHOLD else "Not worn out"
            message = f"{state} (match {score:.3f}, needs {WORN_THRESHOLD}). Test performs no key presses."
            self._verification["boots"] = "worn" if score >= WORN_THRESHOLD else "not worn"
        self._show_preview("boots", image, message)
        self.log(f"Boots test: {message}")
        self._refresh_statuses()

    def _ring_capture_result(self, operation, image, score, region):
        if not self._operation_current(operation):
            return
        if tuple(config.load_region("ring_region") or ()) != region:
            return
        state = "Empty slot matched" if score is not None and score >= EMPTY_THRESHOLD else "Does not match empty; no equip action"
        message = f"{state} (match {score:.3f}). Test performs no key presses." if score is not None else "This area has no matching calibration. Use Calibrate empty ring slot."
        self._show_preview("ring", image, message)
        if score is not None:
            self._verification["ring"] = "empty matched" if score >= EMPTY_THRESHOLD else "not empty or unknown"
        else:
            self._verification.pop("ring", None)
        self.log(f"Ring test: {message}")
        self._refresh_statuses()

    def find_containers(self):
        """List the open containers with a role menu each. Sends no input; Tibia may be covered."""
        operation, _ = self._start_operation()
        self._setup_prompt(operation, "Looking at the Tibia window…")

        def worker():
            try:
                pixels, _ = capture_supplies(None)
                found = [(c, pixels[c.top:c.top + 60, max(0, c.left - 150):c.left + 24]) for c in find_containers(pixels)]
                self._post(self._show_containers, operation, found)
            except Exception as exc:
                self.log(f"Could not look for containers: {exc}")
            finally:
                self._post(self._finish_operation, operation)

        threading.Thread(target=worker, daemon=True).start()

    def _show_containers(self, operation, found):
        if not self._operation_current(operation):
            return
        for child in self.container_list.winfo_children():
            child.destroy()
        roles, choices = load_roles(), {"Not used": None, **{name: role for role, name in ROLES.items()}}
        self._container_menus = []
        for row, (container, picture) in enumerate(found):
            image = Image.fromarray(picture)
            shown = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
            ctk.CTkLabel(self.container_list, image=shown, text="").grid(row=row, column=0, sticky="w", pady=4)
            menu = ctk.CTkOptionMenu(self.container_list, values=list(choices), width=150, fg_color=BORDER, button_color=BORDER,
                                     command=lambda name, title=container.title: self._set_role(title, choices[name]))
            menu.grid(row=row, column=1, sticky="e", pady=4)
            menu.set(ROLES.get(role_of(container.title, roles), "Not used"))
            self._container_menus.append((container.title, menu))
        self.log(f"Found {len(found)} open containers" if found else
                 "No open containers found. Open them in Tibia (not minimized) and try again.")
        self._refresh_statuses()

    def _set_role(self, title, role):
        if self.bot_running:
            self.log("Container roles apply from the next restock")
        roles = save_role(title, role)
        for other, menu in self._container_menus:       # there is one work bag: another one just lost its role
            menu.set(ROLES.get(role_of(other, roles), "Not used"))
        self._verification.pop("restock", None)
        self._refresh_statuses()

    def test_restock(self):
        """Do the first move of a restock for real, and check it."""
        if self.bot_running:
            self.log("Stop the bot before testing a move")
            return
        issue = self._feature_issue("restock")
        if issue:
            self.log(f"Rune restocking: {issue}")
            return
        region = region_tuple(self.runtime_settings["capacity_region"])

        def worker(operation):
            import AppKit
            app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None or app.bundleIdentifier() != "com.tibia.client":
                self._post(self._restock_result, operation, "Tibia was not in front, so nothing was moved. "
                                                            "Switch to Tibia during the countdown.", False)
                return
            restock, deadline = Restock(), time.monotonic() + 30

            def drag(start, end):
                if not restock.moves:           # one move only: the step that confirms it also picks the next
                    self.feature_manager.drag_item(start, end)

            while (not restock.moves and restock.result is None and time.monotonic() < deadline
                   and self._operation_current(operation)):
                restock.step(region, drag, time.monotonic())
                time.sleep(0.2)
            if restock.moves:
                self._post(self._restock_result, operation, f"Moved {restock.moves[0]}, and it arrived.", True)
            else:
                self._post(self._restock_result, operation, f"Nothing moved: {restock.status}",
                           isinstance(restock.result, Done))

        self._capture_later(worker)

    def _restock_result(self, operation, message, worked):
        if not self._operation_current(operation):
            return
        if worked:
            self._verification["restock"] = message
        self.log(f"Restock test: {message}")
        self._refresh_statuses()

    def test_bed(self):
        if self.bot_running:
            self.log("Stop the bot before testing the bed")
            return
        region = config.load_region("bed_region")
        if not region:
            self.log("Select the bed before testing it")
            return
        bed = (region[0] + region[2] / 2, region[1] + region[3] / 2)

        def worker(operation):
            import AppKit
            app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None or app.bundleIdentifier() != "com.tibia.client":
                message, image = "Tibia was not in front, so nothing was clicked. Switch to Tibia during the countdown.", None
            else:
                message, image = self.feature_manager.test_bed(bed)
            self._post(self._bed_test_result, operation, message, image)

        self._capture_later(worker)

    def _bed_test_result(self, operation, message, image):
        if not self._operation_current(operation):
            return
        if image is not None:
            self._verification["timer"] = "bed dialog found"
            self._show_preview("timer", image, message)
        self.log(f"Bed test: {message}")
        self._refresh_statuses()

    def test_area(self, feature):
        key = "fishing_region" if feature == "fish" else "battlelist_region"
        region = config.load_region(key)
        if not region:
            self.log("Select the area before testing detection")
            return

        def worker(operation):
            path, image = screen_reader.save_debug_capture(key, region)
            if feature == "fish":
                spots = FishingBot(region=region)._get_unique_water_tiles(image)
                message = f"Found {len(spots)} water spots. No keys or clicks were sent."
            else:
                count = green_bar_pixels(image)
                message = ("Green health bar detected" if count > 15 else "No green health bar detected")
                message += f" ({count} green pixels). Test does not log out."
            self._post(self._area_test_result, operation, feature, image, message)

        self._capture_later(worker)

    def _area_test_result(self, operation, feature, image, message):
        if not self._operation_current(operation):
            return
        self._verification[feature] = message
        self._show_preview(feature, image, message)
        self.log(message)
        self._refresh_statuses()

    @staticmethod
    def _switch_screen_setup():
        """Load the areas saved for the screen Tibia is on now (before any editor reads them)."""
        try:
            signature = window_signature()
        except Exception:
            signature = None
        if signature is None or not config.areas_in_window_space():
            return None
        name = config.setup_name(signature)
        previous = config.switch_area_setup(name)
        if previous is None:
            return None
        switch_empty_slot_setup(previous, name)
        return (f"Tibia is on a {describe_signature(signature)} window: loaded that screen's setup. "
                f"The previous setup ({previous}) is kept for when you switch back.")

    @staticmethod
    def _migrate_areas():
        """Convert areas saved as screen points (older versions) to window points once."""
        data = config.load_config()
        if config.areas_in_window_space(data):
            return None
        has_areas = any(k.endswith("_region") for k in data) or any(f.get("region") for f in data.get("foods") or [])
        if not has_areas:
            config.update_values({config.AREA_SPACE_KEY: "window"})
            return None
        try:
            origin = window_origin()
        except RuntimeError:
            return "Saved areas use the old screen positions. Open Tibia and restart MiniBot to convert them."
        moved = config.migrate_areas_to_window(origin)
        if "ring_region" in moved:
            rebind_empty_slot(*moved["ring_region"])
        return f"Converted saved areas to Tibia window positions ({len(moved)} areas plus food counts)"

    def start_bot(self):
        if getattr(self, "_area_note", None) and not config.areas_in_window_space():
            # Converting now would race the open editors, which still hold the old values.
            self.log(self._area_note)
            return
        if self.bot_running or self._start_job is not None or (self._worker and self._worker.is_alive()):
            return
        if self._operation_cancel is not None or self._teacher_window is not None:
            self.log("Finish or cancel setup before starting")
            return
        if not self.flush_settings():
            self.log("Fix invalid settings before starting")
            if not self._activity_open:
                self.toggle_activity()
            return
        enabled = [feature for feature in FEATURE_NAMES if self.runtime_settings[f"{feature}_enabled"]]
        issues = [f"{FEATURE_NAMES[feature]}: {issue}" for feature in enabled if (issue := self._feature_issue(feature))]
        issues += self._flow_issues()
        if not issues:
            issues = self._area_window_issues(enabled)
        if not enabled or issues:
            self.log("; ".join(issues) if issues else "Enable at least one feature before starting")
            if not self._activity_open:
                self.toggle_activity()
            return
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.log("Starting in 5 seconds. Switch to the game window.")
        self._countdown(5)

    def _countdown(self, seconds):
        self._start_job = None
        if seconds == 0:
            self.launch_bot_thread()
            return
        self.session_status.configure(text=f"●  Starting in {seconds}s", text_color=AMBER)
        self._start_job = self.after(1000, self._countdown, seconds - 1)

    def stop_bot(self):
        if self._start_job is not None:
            self.after_cancel(self._start_job)
            self._start_job = None
            self.log("Startup cancelled")
        self._stop_event.set()
        self.bot_running = False
        observer = getattr(self, "_game_observer", None)
        if observer:
            observer.close()
        if self._worker and self._worker.is_alive():
            self.session_status.configure(text="●  Stopping…", text_color=AMBER)
            self.start_button.configure(state="disabled")
        else:
            self._show_stopped()

    def _show_stopped(self):
        self.bot_running = False
        self._live_status = {}
        self.session_status.configure(text="●  Stopped", text_color=MUTED)
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        if not self._save_failed and not self._errors:
            self.save_status.configure(text="All changes saved", text_color=MUTED)
        self._refresh_statuses()

    def launch_bot_thread(self):
        # Edits made during the countdown must also be valid before any game input.
        if not self.flush_settings():
            self._show_stopped()
            return
        enabled = [feature for feature in FEATURE_NAMES if self.runtime_settings[f"{feature}_enabled"]]
        if not enabled or any(self._feature_issue(feature) for feature in enabled) or self._flow_issues():
            self.log("Startup cancelled: enabled features need setup")
            self._show_stopped()
            return
        self._stop_event.clear()
        self.bot_running = True
        self.bot_start_time = time.monotonic()
        self._live_status = {}
        self.feature_manager.fishing_bot.region = config.load_region("fishing_region")
        self.feature_manager.logout_bot.region = config.load_region("battlelist_region")
        self._runner = BotRunner(self.feature_manager, self.ring_bot, lambda: self.runtime_settings,
                                 lambda: self._runnable_features, self._stop_event, self.log,
                                 on_untick=lambda features, reason: self._post(self._untick_features, features, reason),
                                 get_context=(lambda: self._game_observer.context) if sys.platform == "darwin" else None,
                                 on_incident=lambda reason, kind, details: incidents.report(reason, details, kind=kind),
                                 game_state=incidents.game_state if sys.platform == "darwin" else None)
        self.session_status.configure(text="●  Running", text_color=GREEN)
        self._refresh_statuses()
        self._worker = threading.Thread(target=self.bot_loop, name='bot-loop', daemon=True)
        self._worker.start()
        threading.Thread(target=self._watchdog, args=(self._worker,), name='bot-watchdog', daemon=True).start()

    WATCHDOG_SECONDS = 60

    def _watchdog(self, worker):
        """A frozen bot logs nothing: record every thread's stack once it stalls."""
        reported = False
        while worker.is_alive() and not self._stop_event.is_set():
            time.sleep(5)
            stalled = time.monotonic() - getattr(self, '_last_tick', time.monotonic())
            if stalled >= self.WATCHDOG_SECONDS and not reported:
                reported = True
                incidents.dump_stacks(f'Bot loop frozen for {stalled:.0f} s')
                incidents.report(f'Bot loop frozen for {stalled:.0f} s (stacks in session.log)', kind='frozen')
            elif stalled < self.WATCHDOG_SECONDS and reported:
                reported = False
                write_session_log('Bot loop running again')

    def bot_loop(self):
        """Schedule inputs on one worker; publish status without touching Tk."""
        self.log("Bot running")
        next_status = 0
        next_diagnostic = 0
        next_game_check = 0
        game_watch = incidents.GameWatch()
        try:
            while not self._stop_event.is_set():
                self._last_tick = time.monotonic()
                self._runner.tick()
                now = time.monotonic()
                if now >= next_game_check and sys.platform == "darwin":
                    next_game_check = now + 5
                    try:
                        lost = game_watch.update(incidents.game_state())
                    except Exception as exc:
                        lost = None
                        write_session_log(f'Game watch failed: {exc!r}')
                    if lost:
                        self.log(lost)
                        incidents.report(lost, self._runner.diagnostic_snapshot(), kind='game_lost')
                if now >= next_status:
                    self._events.put(("runtime", self._runner.status_snapshot()))
                    next_status = now + 0.25
                if now >= next_diagnostic:
                    write_session_log('Scheduler: ' + json.dumps(self._runner.diagnostic_snapshot(), sort_keys=True))
                    next_diagnostic = now + 15
                self._stop_event.wait(0.05)
        except Exception as exc:
            self.log(f"Bot stopped after an error: {exc}")
            write_session_log("Bot loop traceback:\n" + traceback.format_exc())
            try:
                details = self._runner.diagnostic_snapshot()
            except Exception as snapshot_exc:
                details = {'snapshot_failed': repr(snapshot_exc)}
            details['traceback'] = traceback.format_exc()
            incidents.report(f"Bot stopped after an error: {exc!r}", details, kind='bot_crash')
        finally:
            self._stop_event.set()
            self._runner.activity.cancel('Bot stopped')
            self._keyboard.release_owned_keys()
            self._game_observer.close()
            self.feature_manager.fishing_bot.cancel()
            self.log("Bot stopped")
            self._post(self._show_stopped)

    def close(self):
        write_session_log("MiniBot closed by the user")
        self.flush_settings()
        self.stop_bot()
        self.cancel_setup()
        self._closing = True
        self.popup_manager.close_setup_popup()
        self.destroy()
