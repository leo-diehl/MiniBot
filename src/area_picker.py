"""Select an area on a captured screenshot instead of on the live client.

Two coordinate spaces meet here:
- image pixels: positions inside the captured screenshot
- canvas pixels: positions inside the zoomable view on screen

The view is described by (zoom, origin): origin is the image pixel shown at
the canvas top-left, and one image pixel covers `zoom` canvas pixels.

    image = origin + canvas / zoom
    canvas = (image - origin) * zoom

Every mouse event arrives in canvas pixels and is converted to image pixels
before anything is stored, so the selection never depends on the zoom.
"""

import tkinter as tk

from PIL import Image, ImageTk

MIN_ZOOM, MAX_ZOOM = 0.25, 32
HELP = ("Drag: draw area   Scroll: pan   Cmd/Ctrl+scroll or +/-: zoom   "
        "Arrows: move 1px   Shift+arrows: resize   Enter: save   Esc: cancel")


class AreaPicker(tk.Toplevel):

    def __init__(self, master, image, on_done, title="Select area", initial=None):
        super().__init__(master)
        self.title(title)
        self.image = image
        self.on_done = on_done
        # (left, top, width, height) in image pixels. An area saved for a
        # different window size can lie outside this capture: start fresh.
        inside = initial and initial[0] >= 0 and initial[1] >= 0 and \
            initial[0] + initial[2] <= image.width and initial[1] + initial[3] <= image.height
        self.selection = tuple(initial) if inside else None
        self.zoom = 1.0
        self.origin = [0.0, 0.0]
        self.drag_start = None
        self._photo = None            # Tk only draws images we keep a reference to

        self.canvas = tk.Canvas(self, bg="#111", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        bar = tk.Frame(self)
        bar.pack(fill="x")
        self.info = tk.Label(bar, anchor="w")
        self.info.pack(side="left", fill="x", expand=True, padx=8)
        tk.Button(bar, text="Cancel", command=self.cancel).pack(side="right", padx=4, pady=4)
        tk.Button(bar, text="Save", command=self.save).pack(side="right", pady=4)
        tk.Label(self, text=HELP, anchor="w", fg="#888").pack(fill="x", padx=8, pady=(0, 4))

        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._drag)
        self.canvas.bind("<Motion>", lambda e: self._show_info(e))
        # macOS trackpads send vertical scroll as MouseWheel and horizontal as Shift+MouseWheel
        self.canvas.bind("<MouseWheel>", lambda e: self._pan(0, -e.delta))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self._pan(-e.delta, 0))
        for modifier in ("Command", "Control"):
            self.canvas.bind(f"<{modifier}-MouseWheel>",
                             lambda e: self._zoom_at(1.15 if e.delta > 0 else 1 / 1.15, e.x, e.y))
        self.bind("<plus>", lambda e: self._zoom_at(1.5))
        self.bind("<equal>", lambda e: self._zoom_at(1.5))
        self.bind("<minus>", lambda e: self._zoom_at(1 / 1.5))
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            self.bind(f"<{key}>", lambda e, dx=dx, dy=dy: self._nudge(dx, dy, resize=False))
            self.bind(f"<Shift-{key}>", lambda e, dx=dx, dy=dy: self._nudge(dx, dy, resize=True))
        self.bind("<Return>", lambda e: self.save())
        self.bind("<Escape>", lambda e: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        # Fill the screen without macOS native full screen, which moves the
        # window to its own Space with a slide animation on open and close.
        # (Tk's "zoomed" state is accepted but ignored on macOS, so set the size.)
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")
        # Fit only after the window manager has applied the new size.
        self.after(150, self._fit)
        self.focus_force()

    # --- coordinate conversion -------------------------------------------

    def to_image(self, x, y):
        return self.origin[0] + x / self.zoom, self.origin[1] + y / self.zoom

    def to_canvas(self, x, y):
        return (x - self.origin[0]) * self.zoom, (y - self.origin[1]) * self.zoom

    # --- view -------------------------------------------------------------

    def _fit(self):
        width, height = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        self.zoom = min(width / self.image.width, height / self.image.height)
        self.origin = [0.0, 0.0]
        if self.selection:   # start zoomed in on an existing area
            left, top, w, h = self.selection
            self.zoom = min(MAX_ZOOM, width / (w * 6), height / (h * 6))
            self.origin = [left + w / 2 - width / 2 / self.zoom, top + h / 2 - height / 2 / self.zoom]
        self.redraw()

    def _zoom_at(self, factor, x=None, y=None):
        # Keep the image pixel under the cursor in place while zooming.
        if x is None:
            x, y = self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2
        before = self.to_image(x, y)
        self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom * factor))
        self.origin = [before[0] - x / self.zoom, before[1] - y / self.zoom]
        self.redraw()

    def _pan(self, dx, dy):
        self.origin[0] += dx / self.zoom * 4
        self.origin[1] += dy / self.zoom * 4
        self.redraw()

    def redraw(self):
        """Crop the visible part of the image and scale only that.

        Scaling the whole 2560px capture on every scroll would be slow.
        NEAREST keeps hard pixel edges so you can see individual pixels.
        """
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 2 or height < 2:
            return
        left, top = self.origin
        right, bottom = self.to_image(width, height)
        box = (int(left) - 1, int(top) - 1, int(right) + 2, int(bottom) + 2)
        crop = self.image.crop(box)   # areas outside the image become black
        scaled = crop.resize((max(1, round(crop.width * self.zoom)), max(1, round(crop.height * self.zoom))),
                             Image.Resampling.NEAREST)
        self._photo = ImageTk.PhotoImage(scaled)
        self.canvas.delete("all")
        offset = self.to_canvas(box[0], box[1])
        self.canvas.create_image(offset[0], offset[1], image=self._photo, anchor="nw")
        if self.selection:
            x, y, w, h = self.selection
            x0, y0 = self.to_canvas(x, y)
            x1, y1 = self.to_canvas(x + w, y + h)
            self.canvas.create_rectangle(x0, y0, x1, y1, outline="#ff3b30", width=2)
        self._show_info()

    def _show_info(self, event=None):
        parts = [f"zoom {self.zoom:.2f}x"]
        if event is not None:
            x, y = self.to_image(event.x, event.y)
            if 0 <= x < self.image.width and 0 <= y < self.image.height:
                r, g, b = self.image.getpixel((int(x), int(y)))[:3]
                parts.append(f"pixel ({int(x)}, {int(y)}) rgb({r}, {g}, {b})")
        if self.selection:
            parts.append("area x={} y={} w={} h={}".format(*self.selection))
        self.info.configure(text="   ".join(parts))

    # --- selection --------------------------------------------------------

    def _clamp(self, x, y):
        return (min(max(round(x), 0), self.image.width), min(max(round(y), 0), self.image.height))

    def _press(self, event):
        self.drag_start = self._clamp(*self.to_image(event.x, event.y))

    def _drag(self, event):
        if self.drag_start is None:
            return
        x0, y0 = self.drag_start
        x1, y1 = self._clamp(*self.to_image(event.x, event.y))
        if x1 != x0 and y1 != y0:
            self.selection = (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
        if event.type == tk.EventType.ButtonRelease:
            self.drag_start = None
        self.redraw()

    def _nudge(self, dx, dy, resize):
        if not self.selection:
            return
        x, y, w, h = self.selection
        if resize:
            self.selection = (x, y, max(1, w + dx), max(1, h + dy))
        else:
            self.selection = (x + dx, y + dy, w, h)
        self.redraw()

    def save(self):
        if not self.selection:
            return
        selection = self.selection
        self.destroy()
        self.on_done(selection)

    def cancel(self):
        self.destroy()
        self.on_done(None)


if __name__ == "__main__":
    from src.window_capture import capture_window, find_game_window

    window = find_game_window()
    if window is None:
        raise SystemExit("Tibia window not found")
    shot, scale = capture_window(window)

    root = tk.Tk()
    root.withdraw()

    def done(area):
        if area:
            print(f"area in image pixels: {area}; in window points: "
                  f"{tuple(round(v / scale) for v in area)} (scale {scale:g})")
        else:
            print("cancelled")
        root.destroy()

    AreaPicker(root, shot, done)
    root.mainloop()
