"""
Food list widget

Ordered list of food hotkeys, each with its own count area.
Foods are eaten top to bottom.
"""

import customtkinter as ctk
from src.ui_components import BG, BORDER, MUTED, TEXT


class FoodListFrame(ctk.CTkFrame):
    """
    Editable, ordered list of foods.
    on_setup_area(name, on_done) starts an area selection and
    calls on_done(region) when it is finished.
    """

    def __init__(self, master, on_setup_area, on_change=None, **kwargs):
        super().__init__(master, **kwargs)

        self.on_setup_area = on_setup_area
        self.on_change = on_change or (lambda: None)
        self.foods = []
        self.key_entries = []
        self.key_variables = []

    def get_foods(self, include_empty=False):
        """Returns [{"key", "region"}] in eating order, skipping empty hotkeys"""

        self.sync_keys()

        return [
            dict(food) for food in self.foods
            if include_empty or food["key"]
        ]

    def set_foods(self, foods):
        """Replaces the list"""

        self.foods = [
            {
                "key": food.get("key", ""),
                "region": tuple(food["region"]) if food.get("region") else None,
                "window": food.get("window")
            }
            for food in foods
        ]

        self.rebuild()

        self.on_change()

    def add_food(self):
        """Adds an empty row at the bottom"""

        self.sync_keys()

        self.foods.append({"key": "", "region": None})

        self.rebuild()
        self.on_change()

    def sync_keys(self):
        """Copies typed hotkeys into the food list"""

        for food, entry in zip(self.foods, self.key_entries):
            food["key"] = entry.get().strip()

    def move_up(self, index):
        """Moves a food one place earlier in the eating order"""

        self.sync_keys()

        if index > 0:
            self.foods[index - 1], self.foods[index] = self.foods[index], self.foods[index - 1]

        self.rebuild()
        self.on_change()

    def remove(self, index):
        """Removes a food"""

        self.sync_keys()

        del self.foods[index]

        self.rebuild()
        self.on_change()

    def setup_area(self, index):
        """Selects the count area for one food"""

        self.sync_keys()

        food = self.foods[index]

        def on_done(region, window=None):
            food["region"] = region
            food["window"] = window
            self.rebuild()
            self.on_change()

        self.on_setup_area(
            f"food hotkey {food['key'] or index + 1} count",
            on_done
        )

    def rebuild(self):
        """Redraws all rows"""

        for widget in self.winfo_children():
            widget.destroy()

        self.key_entries = []
        self.key_variables = []

        if not self.foods:
            ctk.CTkLabel(self, text="No foods yet - click Add Food").grid(
                row=0,
                column=0,
                padx=10,
                pady=10
            )

        for i, food in enumerate(self.foods):

            ctk.CTkLabel(self, text=f"{i + 1}.").grid(
                row=i,
                column=0,
                padx=(10, 5),
                pady=5
            )

            variable = ctk.StringVar(value=food["key"])
            entry = ctk.CTkEntry(
                self,
                width=60,
                placeholder_text="hotkey",
                textvariable=variable,
                fg_color=BG,
                border_color=BORDER,
                text_color=TEXT,
            )

            entry.grid(
                row=i,
                column=1,
                padx=5,
                pady=5
            )

            self.key_entries.append(entry)
            self.key_variables.append(variable)
            variable.trace_add("write", lambda *args: self.on_change())

            ctk.CTkButton(
                self,
                text="Set count area",
                width=80,
                fg_color=BORDER,
                hover_color="#3b4d65",
                command=lambda i=i: self.setup_area(i)
            ).grid(
                row=i,
                column=2,
                padx=5,
                pady=5
            )

            ctk.CTkLabel(
                self,
                text="area set" if food["region"] else "no area",
                text_color=MUTED,
            ).grid(
                row=i,
                column=3,
                padx=5,
                pady=5
            )

            ctk.CTkButton(
                self,
                text="↑",
                width=30,
                fg_color=BORDER,
                hover_color="#3b4d65",
                state="normal" if i > 0 else "disabled",
                command=lambda i=i: self.move_up(i)
            ).grid(
                row=i,
                column=4,
                padx=5,
                pady=5
            )

            ctk.CTkButton(
                self,
                text="✕",
                width=30,
                fg_color=BORDER,
                hover_color="#3b4d65",
                command=lambda i=i: self.remove(i)
            ).grid(
                row=i,
                column=5,
                padx=(5, 10),
                pady=5
            )
