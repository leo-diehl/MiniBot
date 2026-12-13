"""MiniBot's window: whether it runs, and the way to the interface in the browser.

It is small on purpose, but not only for show: closing it is how MiniBot is
quit, and its event loop is what keeps macOS telling us which app is in front.
"""

import tkinter as tk
from tkinter import ttk
import webbrowser

from src.app import App
from src.web_bridge import WebBridge

PUMP_MS, STATUS_MS = 100, 500
OPEN_AFTER_MS = 2500            # a page that was still open asks within a second


class Window(tk.Tk):
    def __init__(self, port=None):
        super().__init__()
        self.title('MiniBot')
        self.resizable(False, False)
        frame = ttk.Frame(self, padding=18)
        frame.grid()
        self.status = ttk.Label(frame, font=('', 15, 'bold'), width=30)
        self.status.grid(row=0, column=0, columnspan=2, sticky='w')
        self.about = ttk.Label(frame, width=44, wraplength=330, justify='left')
        self.about.grid(row=1, column=0, columnspan=2, sticky='w', pady=(4, 14))
        self.open_button = ttk.Button(frame, text='Open MiniBot', command=self.open_page, default='active')
        self.open_button.grid(row=2, column=0, sticky='w')
        self.stop_button = ttk.Button(frame, text='Stop', command=lambda: self.app.stop_bot())
        self.stop_button.grid(row=2, column=1, sticky='e')
        self.app = App(self.after, self.after_cancel)
        self.web = WebBridge(self.app)
        self.web.start(*([] if port is None else [port]))
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.createcommand('tk::mac::Quit', self.close)
        self.bind('<Return>', lambda event: self.open_page())
        self.after(PUMP_MS, self._pump)
        self.after(OPEN_AFTER_MS, self._open_if_nobody_looks)
        self._show_status()

    def _pump(self):
        try:
            self.app.pump()
        finally:
            self.after(PUMP_MS, self._pump)

    def _show_status(self):
        app = self.app
        if app.starting:
            text = f'Starting in {app.countdown_left}'
        elif app.bot_running:
            label = (app.live_status.get('flow') or {}).get('label')
            text = f'Running: {label}' if label else 'Running'
        else:
            text = 'Not running'
        about = self.web.problem or 'Everything is set and started on the page in your browser. Closing this window quits MiniBot.'
        for label, wanted in ((self.status, text), (self.about, about)):
            if label.cget('text') != wanted:        # redrawing costs more than looking
                label.configure(text=wanted)
        state = 'normal' if app.active else 'disabled'
        if str(self.stop_button.cget('state')) != state:
            self.stop_button.configure(state=state)
        self.after(STATUS_MS, self._show_status)

    def _open_if_nobody_looks(self):
        if self.web.url and self.web.asked_at is None:
            self.open_page()

    def open_page(self):
        if self.web.url:
            webbrowser.open(self.web.url)

    def close(self):
        self.app.close()
        self.web.close()
        self.destroy()
