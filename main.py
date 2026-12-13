'''
MiniBot Entry Point
'''

from src.incidents import install_crash_logging, watch_tk

if __name__ == "__main__":

    # First, so even a failure while starting is logged.
    install_crash_logging()

    from src.window import Window

    window = Window()

    watch_tk(window)

    window.mainloop()
