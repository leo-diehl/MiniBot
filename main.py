'''
MiniBot Entry Point
'''

import customtkinter as ctk
from src.gui import MiniBotGUI
from src.incidents import install_crash_logging, watch_tk

if __name__ == "__main__":

    # First, so even a failure while building the window is logged.
    install_crash_logging()

    ctk.set_appearance_mode("dark")

    app = MiniBotGUI()

    watch_tk(app)

    app.mainloop()
