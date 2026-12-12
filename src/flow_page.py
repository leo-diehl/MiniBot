"""The Flow page: the routine as phases and rules, live while running, editable when custom.

All editing rules live in src/flow_editor.py; this file only draws the draft
and passes on what was typed or chosen.
"""

import customtkinter as ctk

from src.flow import ANY, PAUSABLE, SENSORS, UNREADABLE, Flow, FlowError
from src.flow_editor import (BOOTS_NAMES, FEATURE_LABELS, RING_NAMES, SENSOR_NAMES, SPELL_MODES, FlowDraft, describe_phase,
                             describe_rule, test_name, tests_for)
from src.ui_components import ACCENT, AMBER, BG, BORDER, GREEN, MUTED, PANEL, TEXT

FROM_CARDS, CUSTOM = "From the cards", "Custom"
HOVER = "#3b4d65"
WRAP = 550          # fits the smallest window


def show_text(label, text, **options):
    """An empty label takes no space."""
    label.configure(text=text, **options)
    if text:
        label.grid()
    else:
        label.grid_remove()


def bottom_space(card, row):
    """Space below the last text, whichever that is; narrow, and clear of the card's border."""
    ctk.CTkFrame(card, fg_color="transparent", width=1, height=8).grid(row=row, column=0, pady=(0, 6))


def key_for(names, name):
    return next(key for key, value in names.items() if value == name)


class PhaseCard(ctk.CTkFrame):
    """One phase (or the rules of any phase): a summary, and its editor when open."""

    def __init__(self, page, source):
        super().__init__(page.cards, fg_color=PANEL, border_color=BORDER, border_width=1, corner_radius=12)
        self.page, self.source = page, source
        self.grid_columnconfigure(0, weight=1)
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 0))
        header.grid_columnconfigure(1, weight=1)
        self.title = ctk.CTkLabel(header, text="", text_color=TEXT, font=ctk.CTkFont(size=17, weight="bold"))
        self.title.grid(row=0, column=0, sticky="w")
        self.badge = ctk.CTkLabel(header, text="", text_color=MUTED, font=ctk.CTkFont(size=12))
        self.badge.grid(row=0, column=1, sticky="w", padx=12)
        if page.custom:
            ctk.CTkButton(header, text="Done" if page.editing == source else "Edit", width=64, height=28,
                          fg_color=ACCENT if page.editing == source else BORDER,
                          text_color=BG if page.editing == source else TEXT,
                          hover_color="#a3c2ff" if page.editing == source else HOVER,
                          command=lambda: page.edit(None if page.editing == source else source)).grid(row=0, column=2)
        self.summary = ctk.CTkLabel(self, text="", height=20, text_color=MUTED, anchor="w", justify="left", wraplength=WRAP)
        self.summary.grid(row=1, column=0, sticky="ew", padx=20)
        self.rules = ctk.CTkLabel(self, text="", height=20, text_color=TEXT, anchor="w", justify="left", wraplength=WRAP)
        self.rules.grid(row=2, column=0, sticky="ew", padx=20, pady=(4, 0))
        bottom_space(self, 4)
        if page.custom and page.editing == source:
            PhaseEditor(self, page, source).grid(row=3, column=0, sticky="ew", padx=20, pady=(12, 4))

    def describe(self, flow, names):
        rules = [describe_rule(t, names) for t in flow.transitions if t.source == self.source]
        if self.source == ANY:
            title, badge = "From any phase", "checked before each phase's own rules"
            summary, empty = "", "No rules"
        else:
            phase = flow.phase(self.source)
            title, badge = names[self.source], "starts here" if flow.initial == self.source else ""
            summary = describe_phase(phase)
            empty = "" if phase.ends_session else "Stays here unless a rule from any phase applies"
        self.title.configure(text=title)
        self.badge.configure(text=badge)
        show_text(self.summary, summary)
        show_text(self.rules, "\n".join(rules) or empty, text_color=TEXT if rules else MUTED)

    def set_current(self, current):
        self.configure(border_color=GREEN if current else BORDER)
        self.title.configure(text_color=GREEN if current else TEXT)


class PhaseEditor(ctk.CTkFrame):
    def __init__(self, master, page, source):
        super().__init__(master, fg_color=BG, corner_radius=8)
        self.page, self.draft, self.source = page, page.draft, source
        self.grid_columnconfigure(0, weight=1)
        self.next_row = 0
        self.variables = []
        if source != ANY:
            self._phase_fields(self.draft.phase(source))
        if source == ANY or not self.draft.phase(source).get("ends_session"):
            self._rule_fields()
        self._row(6)                # space below the last row

    # --- small pieces

    def _row(self, pady=4):
        row = ctk.CTkFrame(self, fg_color="transparent", height=1)
        row.grid(row=self.next_row, column=0, sticky="ew", padx=14, pady=pady)
        self.next_row += 1
        return row

    def _text(self, row, text, width=0, color=MUTED):
        label = ctk.CTkLabel(row, text=text, text_color=color, anchor="w", width=width)
        label.pack(side="left", padx=(0, 8))
        return label

    def _heading(self, text):
        self._text(self._row((12, 2)), text, color=TEXT).configure(font=ctk.CTkFont(size=13, weight="bold"))

    def _entry(self, row, value, changed, width=70):
        """Typing updates the draft without redrawing, so the cursor stays put."""
        variable = ctk.StringVar(self, value="" if value is None else str(value))
        entry = ctk.CTkEntry(row, textvariable=variable, width=width, height=28, fg_color=PANEL, border_color=BORDER,
                             text_color=TEXT)

        def typed(*args):
            changed(variable.get())
            self.page.typed()

        variable.trace_add("write", typed)
        self.variables.append(variable)     # Tk forgets a variable nobody holds
        entry.pack(side="left", padx=(0, 8))
        return entry

    def _menu(self, row, names, value, changed, width=150):
        """A choice between names; `changed` gets the key and the page is redrawn."""
        menu = ctk.CTkOptionMenu(row, values=list(names.values()), width=width, height=28, fg_color=BORDER,
                                 button_color=BORDER, button_hover_color=HOVER,
                                 command=lambda name: self.page.change(changed, key_for(names, name)))
        menu.set(names.get(value, "?"))
        menu.pack(side="left", padx=(0, 8))
        return menu

    def _check(self, row, text, value, changed):
        variable = ctk.BooleanVar(self, value=value)
        box = ctk.CTkCheckBox(row, text=text, variable=variable, text_color=TEXT, checkbox_width=18,
                              checkbox_height=18, fg_color=ACCENT, checkmark_color=BG, width=20,
                              command=lambda: self.page.change(changed, variable.get()))
        box.pack(side="left", padx=(0, 14))

    def _small_button(self, row, text, command, width=28, **pack):
        ctk.CTkButton(row, text=text, width=width, height=28, fg_color=BORDER, hover_color=HOVER, text_color=TEXT,
                      command=command).pack(**{"side": "left", "padx": (0, 8), **pack})

    # --- the phase

    def _phase_fields(self, phase):
        draft, phase_id, first = self.draft, phase["id"], self.draft.data["initial"] == phase["id"]
        row = self._row((12, 4))
        self._text(row, "Name", 60)
        self._entry(row, phase["label"], lambda text: draft.set_label(phase_id, text), width=220)
        if not first:
            self._small_button(row, "Remove phase", lambda: self.page.change(draft.remove_phase, phase_id), 110,
                               side="right", padx=0)
            if not phase.get("ends_session"):
                self._small_button(row, "Start here", lambda: self.page.change(draft.set_initial, phase_id), 90,
                                   side="right")
            row = self._row()
            self._check(row, "Log out and end the session", bool(phase.get("ends_session")),
                        lambda on: draft.set_ends_session(phase_id, on))
        if phase.get("ends_session"):
            self._text(self._row(), "Uses the bed and Mac sleep choices from the Session page.")
            return

        mode, spell = draft.spell_mode(phase_id), phase.get("spell") or {}
        row = self._row()
        self._text(row, "Spell", 60)
        self._menu(row, SPELL_MODES, mode, lambda choice: draft.set_spell_mode(phase_id, choice), 190)
        if mode != "none":
            self._entry(row, spell[mode], lambda text: draft.set_spell(phase_id, mode, text))
            if mode == "interval":
                self._text(row, "to")
                self._entry(row, spell.get("interval_max"), lambda text: draft.set_spell(phase_id, "interval_max", text))
                self._text(row, "(optional)")
            row = self._row()
            self._text(row, "Hotkey", 60)
            self._entry(row, spell["key"], lambda text: draft.set_spell(phase_id, "key", text), width=90)
            self._check(row, "Makes a rune", spell.get("makes_rune", True),
                        lambda on: draft.set_spell(phase_id, "makes_rune", on))
            row = self._row()
            self._text(row, "", 60)
            self._check(row, "Only cast while soul can be read", "soul" in phase.get("cast_needs", ()),
                        lambda on: draft.set_needs_soul(phase_id, on))
        row = self._row()
        self._text(row, "Ring", 60)
        self._menu(row, RING_NAMES, phase.get("ring", "with_runes"), lambda choice: draft.set_ring(phase_id, choice), 190)
        row = self._row()
        self._text(row, "Boots", 60)
        self._menu(row, BOOTS_NAMES, phase.get("boots", "on"), lambda choice: draft.set_boots(phase_id, choice), 190)
        row = self._row()
        self._text(row, "Task", 60)
        self._check(row, "Restock runes (leave with a rule on Restocked or Restocking failed)",
                    phase.get("task") == "restock", lambda on: draft.set_task(phase_id, "restock" if on else None))
        paused = phase.get("paused", ())
        for position, feature in enumerate(PAUSABLE):
            if position in (0, 4):
                row = self._row()
                self._text(row, "" if position else "Pause", 60)
            self._check(row, FEATURE_LABELS[feature], feature in paused,
                        lambda on, feature=feature: draft.set_paused(phase_id, feature, on))
        if paused:
            row = self._row()
            self._text(row, "", 60)
            self._check(row, "Also turn their switches off until I turn them on again",
                        bool(phase.get("untick_paused")), lambda on: draft.set_untick(phase_id, on))
        row = self._row()
        self._text(row, "Stay", 60)
        self._text(row, "at least")
        self._entry(row, phase.get("min_stay_seconds", 0), lambda text: draft.set_min_stay(phase_id, text))
        self._text(row, "seconds (ending the session never waits)")

    # --- its rules

    def _rule_fields(self):
        draft, source = self.draft, self.source
        self._heading("Go to another phase" if source != ANY else "In any phase, go to")
        targets = draft.targets(source)
        for place, (index, rule) in enumerate(draft.rules(source)):
            row = self._row((10, 2))
            self._text(row, "Go to", 46)
            self._menu(row, targets, rule["to"], lambda choice, i=index: draft.set_target(i, choice), 190)
            self._small_button(row, "✕", lambda i=index: self.page.change(draft.remove_rule, i), side="right", padx=0)
            if place:
                self._small_button(row, "↑", lambda i=index: self.page.change(draft.move_rule_up, i), side="right")
            for position, condition in enumerate(rule["when"]):
                self._condition(index, position, condition, len(rule["when"]) > 1)
            row = self._row(2)
            self._text(row, "", 46)
            self._small_button(row, "+ and", lambda i=index: self.page.change(draft.add_condition, i), 60)
        row = self._row((10, 4))
        if targets:
            self._small_button(row, "+ Add rule", lambda: self.page.change(draft.add_rule, source), 90)
        else:
            self._text(row, "Add another phase first; then rules can lead to it.")

    def _condition(self, index, position, condition, removable):
        draft = self.draft
        row = self._row(2)
        if removable:               # first, so a narrow window cannot push it out
            self._small_button(row, "✕", lambda: self.page.change(draft.remove_condition, index, position),
                               side="right", padx=0)
        self._text(row, "and" if position else "when", 46)
        self._menu(row, SENSOR_NAMES, condition["sensor"],
                   lambda choice: draft.set_sensor(index, position, choice), 170)
        tests = {name: name for name in tests_for(condition["sensor"])}
        self._menu(row, tests, test_name(condition), lambda name: draft.set_test(index, position, name), 115)
        if SENSORS[condition["sensor"]].kind == "number" and condition["op"] != UNREADABLE:
            self._entry(row, condition.get("value"), lambda text: draft.set_value(index, position, text), 60)
        self._text(row, "for")
        self._entry(row, condition.get("for_seconds", 0), lambda text: draft.set_duration(index, position, text), 48)
        self._text(row, "s")


class FlowPage(ctk.CTkFrame):
    """cards_flow() gives the routine the cards describe; on_change() saves; on_apply() also updates a running bot."""

    def __init__(self, master, values, cards_flow, on_change, on_apply):
        super().__init__(master, fg_color="transparent")
        self.cards_flow, self.on_change, self.on_apply = cards_flow, on_change, on_apply
        self.custom = bool(values.get("flow_custom"))
        self.draft, self.broken = None, None
        if values.get("flow_draft") is not None:
            try:
                self.draft = FlowDraft(values["flow_draft"])
            except FlowError as exc:
                self.broken = str(exc)      # edited by hand; kept as it is until "Start over"
        self.editing = None
        self.running = False
        self.applied = values.get("flow")
        self.hints = []
        self.phase_cards = {}
        self._drawn = None
        self._buttons = None
        self._live_phase = None
        self.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(self, fg_color=PANEL, border_color=BORDER, border_width=1, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=(0, 14))
        top.grid_columnconfigure(0, weight=1)
        self.now = ctk.CTkLabel(top, text="", anchor="w", justify="left", wraplength=WRAP,
                                font=ctk.CTkFont(size=15, weight="bold"))
        self.now.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 0))
        self.next = ctk.CTkLabel(top, text="", text_color=MUTED, anchor="w", justify="left", wraplength=WRAP)
        self.next.grid(row=1, column=0, sticky="ew", padx=20)
        controls = ctk.CTkFrame(top, fg_color="transparent")
        controls.grid(row=2, column=0, sticky="ew", padx=20, pady=(10, 0))
        self.mode = ctk.CTkSegmentedButton(controls, values=[FROM_CARDS, CUSTOM], command=self._mode_chosen,
                                           fg_color=BG, selected_color=BORDER, selected_hover_color=HOVER,
                                           unselected_color=BG, unselected_hover_color=BORDER, text_color=TEXT)
        self.mode.pack(side="left")
        self.apply_button = self._button(controls, "Apply to running bot", self.on_apply, ACCENT, BG, "#a3c2ff")
        self.restart_button = self._button(controls, "Start over from the cards", self._start_over)
        self.undo_button = self._button(controls, "Undo", self._undo)
        self.note = ctk.CTkLabel(top, text="", text_color=MUTED, anchor="w", justify="left", wraplength=WRAP)
        self.note.grid(row=3, column=0, sticky="ew", padx=20, pady=(8, 0))
        self.issues = ctk.CTkLabel(top, text="", text_color=AMBER, anchor="w", justify="left", wraplength=WRAP)
        self.issues.grid(row=4, column=0, sticky="ew", padx=20, pady=(6, 0))
        bottom_space(top, 5)

        self.cards = ctk.CTkFrame(self, fg_color="transparent")
        self.cards.grid(row=1, column=0, sticky="ew")
        self.cards.grid_columnconfigure(0, weight=1)
        self.add_button = ctk.CTkButton(self, text="+ Add phase", width=110, height=33, fg_color=BORDER,
                                        hover_color=HOVER, text_color=TEXT, command=self._add_phase)
        self.add_button.grid(row=2, column=0, sticky="w", pady=(0, 14))
        self.redraw()
        self.show_live(None)

    @staticmethod
    def _button(parent, text, command, color=BORDER, text_color=TEXT, hover=HOVER):
        return ctk.CTkButton(parent, text=text, command=command, height=28, width=60, fg_color=color,
                             text_color=text_color, hover_color=hover)

    # --- what is saved

    @property
    def problems(self):
        if not self.custom:
            return []
        return [self.broken] if self.broken else self.draft.problems()

    @property
    def unapplied(self):
        """A finished draft that the running bot does not use yet."""
        return (self.running and self.custom and not self.broken
                and self.draft.data != self.applied and not self.problems)

    def settings(self, apply):
        """The settings to save. The flow the bot runs changes only with `apply`, and only to a finished one."""
        values = {"flow_custom": self.custom}
        if self.draft is not None and not self.broken:
            values["flow_draft"] = self.draft.data
        if not self.custom:
            values["flow"] = None
        elif apply and not self.problems:
            values["flow"] = self.draft.data
        return values

    # --- actions

    def change(self, action, *args):
        """Anything but typing: do it, then redraw the cards."""
        action(*args)
        self.redraw()
        self.on_change()

    def typed(self):
        self._describe()
        self.on_change()

    def edit(self, source):
        self.editing = source
        self.redraw()

    def _mode_chosen(self, name):
        self.custom, self.editing = name == CUSTOM, None
        if self.custom and self.draft is None and not self.broken:
            self.draft = FlowDraft.from_flow(self.cards_flow())
        self.redraw()
        self.on_change()

    def _start_over(self):
        self.editing = None
        if self.draft is None or self.broken:
            self.draft, self.broken = FlowDraft.from_flow(self.cards_flow()), None
            self.change(lambda: None)
        else:
            self.change(self.draft.replace, self.cards_flow())

    def _undo(self):
        self.change(self.draft.undo)

    def _add_phase(self):
        self.editing = self.draft.add_phase()
        self.change(lambda: None)

    # --- drawing

    def shown_flow(self):
        if not self.custom:
            return self.cards_flow()
        return Flow("", ()) if self.broken else self.draft.flow()

    def redraw(self):
        flow = self.shown_flow()
        if self.editing not in (None, ANY) and flow.phase(self.editing) is None:
            self.editing = None
        # The editor closes with its card, and a focused entry must not outlive it.
        if self.cards.winfo_children():
            self.cards.focus_set()
        for card in self.cards.winfo_children():
            card.destroy()
        self.phase_cards = {}
        sources = [ANY] if self.custom or any(t.source == ANY for t in flow.transitions) else []
        for row, source in enumerate([] if self.broken and self.custom else sources + [p.id for p in flow.phases]):
            card = PhaseCard(self, source)
            card.grid(row=row, column=0, sticky="ew", padx=(0, 6), pady=(0, 12))
            card.set_current(source == self._live_phase)
            self.phase_cards[source] = card
        if self.custom and not self.broken:
            self.add_button.grid()
        else:
            self.add_button.grid_remove()
        self._describe()

    def _describe(self):
        """Bring every text up to date without touching the editor."""
        flow = self._drawn = self.shown_flow()
        names = self.draft.names() if self.custom and self.draft else {phase.id: phase.label for phase in flow.phases}
        for card in self.phase_cards.values():
            card.describe(flow, names)
        self._describe_top()

    def _describe_top(self):
        self.mode.set(CUSTOM if self.custom else FROM_CARDS)
        self.mode.configure(state="disabled" if self.running else "normal")
        editable = self.custom and not self.broken
        buttons = (self.unapplied, self.custom, editable and self.draft.can_undo)
        if buttons != self._buttons:        # not on every key press
            self._buttons = buttons
            for button, shown, side, padx in ((self.apply_button, buttons[0], "left", (12, 0)),
                                              (self.restart_button, buttons[1], "right", 0),
                                              (self.undo_button, buttons[2], "right", (0, 8))):
                button.pack_forget()
                if shown:
                    button.pack(side=side, padx=padx)
        if not self.custom:
            note = "Built from the Runes, Worn boots and Logout timer cards. Choose Custom to change it here."
        else:
            note = ("Your own routine: it replaces the spell, soul, worn boots and session time choices on the cards. "
                    "Danger detection and the server save break always run.")
        if self.running:
            note += (" The bot uses your edits only after Apply." if self.custom else
                     " Stop the bot to switch to Custom.")
        self.note.configure(text=note)
        problems = self.problems
        lines = [f"•  {problem[:1].upper()}{problem[1:]}" for problem in problems or ([] if self.running else self.hints)]
        title = ("This saved flow cannot be read. Start over from the cards, or repair setup.json:" if self.broken
                 else "To finish before it can run:" if problems else "Before you start:")
        show_text(self.issues, "\n".join([title] + lines) if self.custom and lines else "")

    def refresh(self, running, applied, hints):
        """Called when settings or the session state changed outside this page."""
        changed = (running, applied, hints) != (self.running, self.applied, self.hints)
        self.running, self.applied, self.hints = running, applied, hints
        if not self.custom and self.cards_flow() != self._drawn:
            self.redraw()
        elif changed:
            self._describe_top()

    def show_live(self, live):
        """`live`: the runner's flow snapshot, or None while stopped."""
        if live:
            minutes, seconds = divmod(int(live["seconds"]), 60)
            why = f" · {live['reason']}" if live["reason"] else ""
            now = f"●  {live['label']} · {minutes} min {seconds:02d} s{why}"
            following = "\n".join(f"→ {step['label']} when {step['when']}" for step in live["exits"])
        else:
            now, following = "●  Not running", ""
        phase = live["phase"] if live else None
        if self.now.cget("text") != now:
            self.now.configure(text=now, text_color=GREEN if live else MUTED)
        if self.next.cget("text") != following or not following:
            show_text(self.next, following)
        if phase != self._live_phase:
            self._live_phase = phase
            for source, card in self.phase_cards.items():
                card.set_current(source == phase)
