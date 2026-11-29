"""Shared layout for feature cards and their optional setup controls."""

import customtkinter as ctk
from PIL import Image

BG = "#111720"
PANEL = "#1b2431"
BORDER = "#2d3a4c"
TEXT = "#eef3fb"
MUTED = "#a2b0c4"
ACCENT = "#83adff"
GREEN = "#83dbb6"
AMBER = "#f2c27b"


class Disclosure(ctk.CTkFrame):
    """A setup section that stays out of the way until it is needed."""

    def __init__(self, master, title="Setup"):
        super().__init__(master, fg_color="transparent")
        self.title = title
        self.expanded = False
        self.grid_columnconfigure(0, weight=1)
        self.button = ctk.CTkButton(
            self, text=f"▸  {title}", command=self.toggle, anchor="w",
            fg_color="transparent", hover_color=BORDER, text_color=MUTED, height=32,
        )
        self.button.grid(row=0, column=0, sticky="ew")
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid_columnconfigure(0, weight=1)

    def toggle(self):
        self.expanded = not self.expanded
        self.button.configure(text=f"{'▾' if self.expanded else '▸'}  {self.title}")
        if self.expanded:
            self.body.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        else:
            self.body.grid_remove()


class FeatureCard(ctk.CTkFrame):
    """Consistent heading, enable switch, status, and settings area."""

    def __init__(self, master, title, description, variable):
        super().__init__(master, fg_color=PANEL, border_color=BORDER, border_width=1,
                         corner_radius=12)
        self.variable = variable
        self.grid_columnconfigure(0, weight=1)
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 0))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text=title, font=ctk.CTkFont(size=19, weight="bold"),
                     text_color=TEXT).grid(row=0, column=0, sticky="w")
        self.switch = ctk.CTkSwitch(header, text="Off", width=82, variable=variable,
                                   progress_color=ACCENT, button_color=TEXT, text_color=MUTED)
        self.switch.grid(row=0, column=1, sticky="e")
        ctk.CTkLabel(self, text=description, text_color=MUTED, anchor="w",
                     wraplength=540, justify="left").grid(
            row=1, column=0, sticky="ew", padx=22, pady=(0, 4))
        self.status = ctk.CTkLabel(self, text="", text_color=GREEN, anchor="w",
                                  wraplength=525, justify="left")
        self.status.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 8))
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=3, column=0, sticky="ew", padx=22, pady=(0, 18))
        self.body.grid_columnconfigure(1, weight=1)

    def set_status(self, text, ready=True):
        self.status.configure(text=text, text_color=GREEN if ready else AMBER)
        self.switch.configure(text="On" if self.variable.get() else "Off", state="normal")


class CapturePreview(ctk.CTkFrame):
    """Keep the exact captured image beside its result and any teaching action."""

    def __init__(self, master):
        super().__init__(master, fg_color=BG, corner_radius=8)
        self.grid_columnconfigure(0, weight=1)
        self.picture = ctk.CTkLabel(self, text="No capture yet", text_color=MUTED)
        self.picture.grid(row=0, column=0, padx=12, pady=(12, 4))
        self.result = ctk.CTkLabel(self, text="Capture a region to preview it here.",
                                  text_color=MUTED, wraplength=470, justify="left")
        self.result.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        self.action = ctk.CTkButton(self, text="", fg_color=BORDER, hover_color="#3b4d65")
        self._image = None

    def show(self, image, message, action=None, action_label=""):
        # Enlarge tiny number/slot images without blurring their pixels.
        factor = min(4, 460 / image.width, 140 / image.height)
        size = (max(1, round(image.width * factor)), max(1, round(image.height * factor)))
        preview = image.convert("RGB").resize(size, Image.Resampling.NEAREST)
        self._image = ctk.CTkImage(light_image=preview, dark_image=preview, size=size)
        self.picture.configure(image=self._image, text="")
        self.result.configure(text=message)
        if action:
            self.action.configure(text=action_label, command=action)
            self.action.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 12))
        else:
            self.action.grid_remove()
