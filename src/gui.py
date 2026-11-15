'''
MiniBot GUI

'''
import customtkinter as ctk
import time
import threading
import src.managers.config_manager
from datetime import datetime
from version import __version__
from src.managers.setup_manager import SetupManager
from src.managers.feature_manager import FeatureManager
from src.managers.popup_manager import PopupManager
import src.screen_reader


class MiniBotGUI(ctk.CTk):
    """
    Main GUI window for MiniBot.
    Contains:
    - Feature tabs
    - Settings inputs
    - Save functionality
    - Bot controls
    """
    def __init__(self):
        """
        Initializes the GUI window and all widgets.
        """
        super().__init__()
        self.title("MiniBot")
        self.geometry("800x500")
        self.feature_manager = FeatureManager()
        self.setup_manager = SetupManager()
        self.popup_manager = PopupManager(self)
        self.last_food_time = 0
        self.last_rune_time = 0
        self.last_fish_time = 0
        self.last_tab_time = 0
        self.bot_start_time = 0
        self.next_food_interval = 0
        self.next_rune_interval = 0
        self.next_tab_interval = 0
        self.setup_label = None
        self.bot_running = False

        # =========================================
        # MAIN WINDOW GRID
        # =========================================

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # =========================================
        # TABVIEW
        # =========================================

        self.tabs = ctk.CTkTabview(self)

        self.tabs.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=10,
            pady=10
        )

        # Create tabs
        self.tabs.add("AutoEat")
        self.tabs.add("RuneMaker")
        self.tabs.add("AutoFishing")
        self.tabs.add("AutoTab")
        self.tabs.add("AutoLogout")
        self.tabs.add("Timer")
        self.tabs.add("Soul & Food")
        self.tabs.add("About")

        # =========================================
        # CREATE TABS
        # =========================================

        self.create_food_tab()
        self.create_rune_tab()
        self.create_fish_tab()
        self.create_autotab_tab()
        self.create_logout_tab()
        self.create_timer_tab()
        self.create_vision_tab()
        self.create_about_tab()

        # =========================================
        # GLOBAL BUTTONS
        # =========================================

        self.create_global_controls()

    # ==================================================
    # TAB CREATION
    # ==================================================

    def create_food_tab(self):
        """
        Creates the AutoEat settings tab.
        """
        food_tab = self.tabs.tab("AutoEat")
        food_tab.grid_columnconfigure(0, weight=1)
        food_tab.grid_rowconfigure(0, weight=1)

        food_frame = ctk.CTkFrame(food_tab)

        food_frame.grid(
            row=0,
            column=0,
            pady=20
        )

        self.food_enabled = ctk.CTkCheckBox(
            food_frame,
            text="Enable AutoEat"
        )

        self.food_enabled.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=20,
            pady=(20, 20)
        )

        # =========================================
        # FOOD HOTKEY
        # =========================================

        food_hotkey_label = ctk.CTkLabel(
            food_frame,
            text="Food Hotkey:"
        )

        food_hotkey_label.grid(
            row=1,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.food_hotkey = ctk.CTkEntry(
            food_frame,
            width=120
        )

        self.food_hotkey.grid(
            row=1,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # FOOD INTERVAL
        # =========================================

        food_interval_label = ctk.CTkLabel(
            food_frame,
            text="Min interval (sec):"
        )

        food_interval_label.grid(
            row=2,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.food_interval = ctk.CTkEntry(
            food_frame,
            width=120
        )

        self.food_interval.grid(
            row=2,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # FOOD MAX INTERVAL (OPTIONAL, RANDOMIZES)
        # =========================================

        food_interval_max_label = ctk.CTkLabel(
            food_frame,
            text="Max interval (sec):"
        )

        food_interval_max_label.grid(
            row=3,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.food_interval_max = ctk.CTkEntry(
            food_frame,
            width=120,
            placeholder_text="optional"
        )

        self.food_interval_max.grid(
            row=3,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # LOAD SAVED VALUES
        # =========================================

        saved_food_key = src.managers.config_manager.load_value("food_key")

        if saved_food_key:
            self.food_hotkey.insert(0, saved_food_key)

        saved_food_interval = src.managers.config_manager.load_value("food_interval")

        if saved_food_interval:
            self.food_interval.insert(
                0,
                str(saved_food_interval)
            )

        saved_food_interval_max = src.managers.config_manager.load_value("food_interval_max")

        if saved_food_interval_max:
            self.food_interval_max.insert(
                0,
                str(saved_food_interval_max)
            )

        # =========================================
        # SAVE BUTTON
        # =========================================

        self.food_save = ctk.CTkButton(
            food_frame,
            text="Save Food Settings",
            command=self.save_food_settings
        )

        self.food_save.grid(
            row=4,
            column=0,
            columnspan=2,
            pady=(20, 20)
        )

    def create_rune_tab(self):
        """
        Creates the RuneMaker settings tab.
        """

        rune_tab = self.tabs.tab("RuneMaker")

        rune_tab.grid_columnconfigure(0, weight=1)
        rune_tab.grid_rowconfigure(0, weight=1)

        rune_frame = ctk.CTkFrame(rune_tab)

        rune_frame.grid(
            row=0,
            column=0,
            pady=20
        )

        self.rune_enabled = ctk.CTkCheckBox(
            rune_frame,
            text="Enable RuneMaker"
        )

        self.rune_enabled.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=20,
            pady=(20, 20)
        )

        # =========================================
        # RUNE HOTKEY
        # =========================================

        rune_hotkey_label = ctk.CTkLabel(
            rune_frame,
            text="Rune Hotkey:"
        )

        rune_hotkey_label.grid(
            row=1,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.rune_hotkey = ctk.CTkEntry(
            rune_frame,
            width=120
        )

        self.rune_hotkey.grid(
            row=1,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # RUNE INTERVAL
        # =========================================

        rune_interval_label = ctk.CTkLabel(
            rune_frame,
            text="Min interval (sec):"
        )

        rune_interval_label.grid(
            row=2,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.rune_interval = ctk.CTkEntry(
            rune_frame,
            width=120
        )

        self.rune_interval.grid(
            row=2,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # RUNE MAX INTERVAL (OPTIONAL, RANDOMIZES)
        # =========================================

        rune_interval_max_label = ctk.CTkLabel(
            rune_frame,
            text="Max interval (sec):"
        )

        rune_interval_max_label.grid(
            row=3,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.rune_interval_max = ctk.CTkEntry(
            rune_frame,
            width=120,
            placeholder_text="optional"
        )

        self.rune_interval_max.grid(
            row=3,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # LOAD SAVED VALUES
        # =========================================

        saved_rune_key = src.managers.config_manager.load_value("rune_key")

        if saved_rune_key:
            self.rune_hotkey.insert(0, saved_rune_key)

        saved_rune_interval = src.managers.config_manager.load_value("rune_interval")

        if saved_rune_interval:
            self.rune_interval.insert(
                0,
                str(saved_rune_interval)
            )

        saved_rune_interval_max = src.managers.config_manager.load_value("rune_interval_max")

        if saved_rune_interval_max:
            self.rune_interval_max.insert(
                0,
                str(saved_rune_interval_max)
            )

        # =========================================
        # SAVE BUTTON
        # =========================================

        self.rune_save = ctk.CTkButton(
            rune_frame,
            text="Save Rune Settings",
            command=self.save_rune_settings
        )

        self.rune_save.grid(
            row=4,
            column=0,
            columnspan=2,
            pady=(20, 20)
        )

    def create_fish_tab(self):
        """
        Creates the AutoFishing settings tab.
        """

        fish_tab = self.tabs.tab("AutoFishing")

        fish_tab.grid_columnconfigure(0, weight=1)
        fish_tab.grid_rowconfigure(0, weight=1)

        fish_frame = ctk.CTkFrame(fish_tab)

        fish_frame.grid(
            row=0,
            column=0,
            pady=20
        )

        self.fish_enabled = ctk.CTkCheckBox(
            fish_frame,
            text="Enable AutoFishing"
        )

        self.fish_enabled.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=20,
            pady=(20, 20)
        )

        # =========================================
        # FISH HOTKEY
        # =========================================

        fish_hotkey_label = ctk.CTkLabel(
            fish_frame,
            text="Fishing Hotkey:"
        )

        fish_hotkey_label.grid(
            row=1,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.fish_hotkey = ctk.CTkEntry(
            fish_frame,
            width=120
        )

        self.fish_hotkey.grid(
            row=1,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # LOAD SAVED VALUES
        # =========================================

        saved_fish_key = src.managers.config_manager.load_value("fish_key")

        if saved_fish_key:
            self.fish_hotkey.insert(0, saved_fish_key)

        # =========================================
        # BUTTONS
        # =========================================

        self.fish_setup = ctk.CTkButton(
            fish_frame,
            text="Setup Fishing Area",
            command=self.setup_fishing_area
        )

        self.fish_setup.grid(
            row=2,
            column=0,
            columnspan=2,
            pady=(20, 10)
        )

        self.fish_save = ctk.CTkButton(
            fish_frame,
            text="Save Fishing Settings",
            command=self.save_fish_settings
        )

        self.fish_save.grid(
            row=3,
            column=0,
            columnspan=2,
            pady=(10, 20)
        )

    def create_logout_tab(self):
        """
        Creates the AutoLogout settings tab.
        """

        logout_tab = self.tabs.tab("AutoLogout")

        logout_tab.grid_columnconfigure(0, weight=1)
        logout_tab.grid_rowconfigure(0, weight=1)

        logout_frame = ctk.CTkFrame(logout_tab)

        logout_frame.grid(
            row=0,
            column=0,
            pady=20
        )

        self.logout_enabled = ctk.CTkCheckBox(
            logout_frame,
            text="Enable AutoLogout"
        )

        self.logout_enabled.grid(
            row=0,
            column=0,
            sticky="w",
            padx=20,
            pady=(20, 20)
        )

        self.logout_setup = ctk.CTkButton(
            logout_frame,
            text="Setup Battlelist",
            command=self.setup_battlelist
        )

        self.logout_setup.grid(
            row=1,
            column=0,
            padx=20,
            pady=(0, 20)
        )

    def create_vision_tab(self):
        """
        Creates the Soul & Food screen reading tab.
        """

        vision_tab = self.tabs.tab("Soul & Food")

        vision_tab.grid_columnconfigure(0, weight=1)
        vision_tab.grid_rowconfigure(0, weight=1)

        vision_frame = ctk.CTkFrame(vision_tab)

        vision_frame.grid(
            row=0,
            column=0,
            pady=20
        )

        self.soul_setup = ctk.CTkButton(
            vision_frame,
            text="Setup Soul Area",
            command=lambda: self.setup_area("soul_region", "soul points number")
        )

        self.soul_setup.grid(
            row=0,
            column=0,
            padx=20,
            pady=(20, 10)
        )

        self.food_setup = ctk.CTkButton(
            vision_frame,
            text="Setup Food Area",
            command=lambda: self.setup_area("food_region", "food hotkey count")
        )

        self.food_setup.grid(
            row=1,
            column=0,
            padx=20,
            pady=10
        )

        self.capture_test = ctk.CTkButton(
            vision_frame,
            text="Test Capture",
            command=self.test_capture
        )

        self.capture_test.grid(
            row=2,
            column=0,
            padx=20,
            pady=10
        )

        self.teach_digits_button = ctk.CTkButton(
            vision_frame,
            text="Teach Digits",
            command=self.teach_digits
        )

        self.teach_digits_button.grid(
            row=3,
            column=0,
            padx=20,
            pady=(10, 20)
        )

    def create_about_tab(self):
        """
        Creates About tab.
        """

        about_tab = self.tabs.tab("About")

        about_tab.grid_columnconfigure(0, weight=1)
        about_tab.grid_rowconfigure(0, weight=1)

        about_frame = ctk.CTkFrame(about_tab)

        about_frame.grid(
            row=0,
            column=0,
            pady=20
        )

        title = ctk.CTkLabel(
            about_frame,
            text="MiniBot",
            font=("Arial", 28, "bold")
        )

        title.grid(
            row=0,
            column=0,
            pady=(30, 10),
            padx=40
        )

        version = ctk.CTkLabel(
            about_frame,
            text=f"Version {__version__}"
        )

        version.grid(
            row=1,
            column=0,
            pady=5
        )

        author = ctk.CTkLabel(
            about_frame,
            text="Made by j0k1m"
        )

        author.grid(
            row=2,
            column=0,
            pady=(5, 30)
        )

    def create_autotab_tab(self):
        """
        Creates the AutoTab settings tab.
        """

        autotab_tab = self.tabs.tab("AutoTab")

        # =========================================
        # TAB RESIZE CONFIGURATION
        # =========================================

        autotab_tab.grid_rowconfigure(0, weight=1)
        autotab_tab.grid_columnconfigure(0, weight=1)

        # =========================================
        # CENTER FRAME
        # =========================================

        tab_frame = ctk.CTkFrame(autotab_tab)

        tab_frame.grid(
            row=0,
            column=0,
            padx=20,
            pady=20
        )

        tab_frame.grid_columnconfigure(0, weight=0)
        tab_frame.grid_columnconfigure(1, weight=0)

        # =========================================
        # ENABLE CHECKBOX
        # =========================================

        self.tab_enabled = ctk.CTkCheckBox(
            tab_frame,
            text="Enable AutoTab"
        )

        self.tab_enabled.grid(
            row=0,
            column=0,
            columnspan=2,
            padx=20,
            pady=(10, 20),
            sticky="w"
        )

        # =========================================
        # TAB INTERVAL
        # =========================================

        tab_interval_label = ctk.CTkLabel(
            tab_frame,
            text="Min interval (sec):"
        )

        tab_interval_label.grid(
            row=1,
            column=0,
            padx=(20, 10),
            pady=10,
            sticky="w"
        )

        self.tab_interval = ctk.CTkEntry(
            tab_frame,
            width=120
        )

        self.tab_interval.grid(
            row=1,
            column=1,
            padx=(0, 20),
            pady=10,
            sticky="w"
        )

        # =========================================
        # TAB MAX INTERVAL (OPTIONAL, RANDOMIZES)
        # =========================================

        tab_interval_max_label = ctk.CTkLabel(
            tab_frame,
            text="Max interval (sec):"
        )

        tab_interval_max_label.grid(
            row=2,
            column=0,
            sticky="w",
            padx=(20, 10),
            pady=10
        )

        self.tab_interval_max = ctk.CTkEntry(
            tab_frame,
            width=120,
            placeholder_text="optional"
        )

        self.tab_interval_max.grid(
            row=2,
            column=1,
            sticky="w",
            padx=(0, 20),
            pady=10
        )

        # =========================================
        # LOAD SAVED VALUE
        # =========================================

        saved_tab_interval = src.managers.config_manager.load_value("tab_interval")

        if saved_tab_interval:
            self.tab_interval.insert(
                0,
                str(saved_tab_interval)
            )

        saved_tab_interval_max = src.managers.config_manager.load_value("tab_interval_max")

        if saved_tab_interval_max:
            self.tab_interval_max.insert(
                0,
                str(saved_tab_interval_max)
            )

        # =========================================
        # SAVE BUTTON
        # =========================================

        self.tab_save = ctk.CTkButton(
            tab_frame,
            text="Save AutoTab Settings",
            command=self.save_autotab_settings
        )

        self.tab_save.grid(
            row=3,
            column=0,
            columnspan=2,
            pady=(20, 10)
        )

    def create_timer_tab(self):
        """
        Creates the logout timer settings tab.
        """

        timer_tab = self.tabs.tab("Timer")

        timer_tab.grid_rowconfigure(0, weight=1)
        timer_tab.grid_columnconfigure(0, weight=1)

        timer_frame = ctk.CTkFrame(timer_tab)

        timer_frame.grid(
            row=0,
            column=0,
            padx=20,
            pady=20
        )

        # =========================================
        # ENABLE CHECKBOX
        # =========================================

        self.timer_enabled = ctk.CTkCheckBox(
            timer_frame,
            text="Logout and stop bot after time limit"
        )

        self.timer_enabled.grid(
            row=0,
            column=0,
            columnspan=2,
            padx=20,
            pady=(10, 20),
            sticky="w"
        )

        # =========================================
        # TIME LIMIT
        # =========================================

        timer_minutes_label = ctk.CTkLabel(
            timer_frame,
            text="Time limit (min):"
        )

        timer_minutes_label.grid(
            row=1,
            column=0,
            padx=(20, 10),
            pady=10,
            sticky="w"
        )

        self.timer_minutes = ctk.CTkEntry(
            timer_frame,
            width=120
        )

        self.timer_minutes.grid(
            row=1,
            column=1,
            padx=(0, 20),
            pady=10,
            sticky="w"
        )

        # =========================================
        # LOAD SAVED VALUE
        # =========================================

        saved_timer_minutes = src.managers.config_manager.load_value("logout_timer_minutes")

        if saved_timer_minutes:
            self.timer_minutes.insert(
                0,
                str(saved_timer_minutes)
            )

        # =========================================
        # SAVE BUTTON
        # =========================================

        self.timer_save = ctk.CTkButton(
            timer_frame,
            text="Save Timer Settings",
            command=self.save_timer_settings
        )

        self.timer_save.grid(
            row=2,
            column=0,
            columnspan=2,
            pady=(20, 10)
        )

    def create_global_controls(self):
        """
        Creates global bot control buttons.
        """

        button_frame = ctk.CTkFrame(self)

        button_frame.grid(
            row=1,
            column=0,
            pady=(0, 10)
        )

        self.start_button = ctk.CTkButton(
            button_frame,
            text="Start Bot",
            command=self.start_bot
        )

        self.start_button.grid(
            row=0,
            column=0,
            padx=10,
            pady=10
        )

        self.stop_button = ctk.CTkButton(
            button_frame,
            text="Stop Bot",
            command=self.stop_bot
        )

        self.stop_button.grid(
            row=0,
            column=1,
            padx=10,
            pady=10
        )

    # ==================================================
    # SAVE FUNCTIONS
    # ==================================================

    def save_food_settings(self):
        """
        Saves AutoEat settings to config.
        """

        src.managers.config_manager.save_value(
            "food_key",
            self.food_hotkey.get()
        )

        src.managers.config_manager.save_value(
            "food_interval",
            int(self.food_interval.get())
        )

        src.managers.config_manager.save_value(
            "food_interval_max",
            self.optional_int(self.food_interval_max)
        )

        print("[GUI] Food settings saved")

    def save_rune_settings(self):
        """
        Saves RuneMaker settings to config.
        """

        src.managers.config_manager.save_value(
            "rune_key",
            self.rune_hotkey.get()
        )

        src.managers.config_manager.save_value(
            "rune_interval",
            int(self.rune_interval.get())
        )

        src.managers.config_manager.save_value(
            "rune_interval_max",
            self.optional_int(self.rune_interval_max)
        )

        print("[GUI] Rune settings saved")

    def save_fish_settings(self):
        """
        Saves AutoFishing settings to config.
        """

        src.managers.config_manager.save_value(
            "fish_key",
            self.fish_hotkey.get()
        )

        print("[GUI] Fishing settings saved")

    def save_autotab_settings(self):
        """
        Saves AutoTab settings to config.
        """

        src.managers.config_manager.save_value(
            "tab_interval",
            int(self.tab_interval.get())
        )

        src.managers.config_manager.save_value(
            "tab_interval_max",
            self.optional_int(self.tab_interval_max)
        )

        print("[GUI] AutoTab settings saved")

    def save_timer_settings(self):
        """
        Saves logout timer settings to config.
        """

        src.managers.config_manager.save_value(
            "logout_timer_minutes",
            int(self.timer_minutes.get())
        )

        print("[GUI] Timer settings saved")

    # ==================================================
    # SETUP FUNCTIONS
    # ==================================================

    def setup_fishing_area(self):
        """Starts fishing setup in a background thread."""

        def update(step):
            # STEP 2: bottom-right instruction
            if step in ("bottom_right_prompt", "second_click"):
                self.after(0, lambda: self.popup_manager.show_setup_popup(
                    "Click BOTTOM-RIGHT corner of game window"
                ))

            # STEP 3: DONE
            elif step == "done":
                self.after(0, lambda: self.popup_manager.show_setup_popup(
                    "Fishing Setup Complete!"
                ))

                # auto close after 2 seconds
                self.after(2000, self.popup_manager.close_setup_popup)

        # STEP 0: countdown popup
        self.popup_manager.show_setup_popup("Setup starting in 5 seconds...")

        def delayed_start():
            time.sleep(5)

            # STEP 1: first instruction
            self.after(0, lambda: self.popup_manager.show_setup_popup(
                "Click TOP-LEFT corner of game window"
            ))

            # start backend AFTER delay
            self.setup_manager.setup_region("fishing_region", on_step=update)

        threading.Thread(
            target=delayed_start,
            daemon=True
        ).start()

    def setup_battlelist(self):
        """
        Starts battlelist setup.
        """

        def update(step):
            # STEP 2: bottom-right instruction
            if step in ("bottom_right_prompt", "second_click"):
                self.after(0, lambda: self.popup_manager.show_setup_popup(
                    "Click BOTTOM-RIGHT corner of battlelist"
                ))

            # STEP 3: DONE
            elif step == "done":
                self.after(0, lambda: self.popup_manager.show_setup_popup(
                    "Logout Setup Complete!"
                ))

                # auto close after 2 seconds
                self.after(2000, self.popup_manager.close_setup_popup)

                # STEP 0: countdown popup
        self.popup_manager.show_setup_popup("Setup starting in 5 seconds...")

        def delayed_start():
            time.sleep(5)

            # STEP 1: first instruction
            self.after(0, lambda: self.popup_manager.show_setup_popup(
                "Click TOP-LEFT corner of battlelist"
            ))

            # start backend AFTER delay
            self.setup_manager.setup_region("battlelist_region", on_step=update)

        threading.Thread(
            target=delayed_start,
            daemon=True
        ).start()

    def setup_area(self, key, name):
        """
        Starts a two-click area setup for any region key.
        """

        def update(step):
            if step in ("bottom_right_prompt", "second_click"):
                self.after(0, lambda: self.popup_manager.show_setup_popup(
                    f"Click BOTTOM-RIGHT corner of the {name}"
                ))

            elif step == "done":
                self.after(0, lambda: self.popup_manager.show_setup_popup(
                    "Area Setup Complete!"
                ))

                self.after(2000, self.popup_manager.close_setup_popup)

        self.popup_manager.show_setup_popup("Setup starting in 5 seconds...")

        def delayed_start():
            time.sleep(5)

            self.after(0, lambda: self.popup_manager.show_setup_popup(
                f"Click TOP-LEFT corner of the {name}"
            ))

            self.setup_manager.setup_region(key, on_step=update)

        threading.Thread(
            target=delayed_start,
            daemon=True
        ).start()

    def test_capture(self):
        """
        Saves captures of the soul and food areas to debug/.
        """

        self.popup_manager.show_setup_popup(
            "Capturing in 3 seconds - make sure the game is visible"
        )

        def delayed_capture():
            time.sleep(3)

            self.after(0, self.popup_manager.close_setup_popup)

            time.sleep(0.5)

            for key in ("soul_region", "food_region"):

                region = src.managers.config_manager.load_region(key)

                if not region:
                    print(f"[Capture] {key} not set up yet")
                    continue

                try:
                    path, im = src.screen_reader.save_debug_capture(
                        key.replace("_region", ""),
                        region
                    )

                    print(
                        f"[Capture] {key} {region} -> {im.width}x{im.height} px "
                        f"(scale {im.width / region[2]:.1f}x) saved to {path}"
                    )

                    mask = src.screen_reader.binarize(
                        im,
                        src.screen_reader.THRESHOLDS[key]
                    )

                    boxes = src.screen_reader.split_digits(mask)

                    seen_path = path.replace(".png", "_seen.png")

                    src.screen_reader.save_debug_mask(seen_path, mask, boxes)

                    print(
                        f"[Capture] {key} found {len(boxes)} digit(s), "
                        f"reader view saved to {seen_path}"
                    )

                    value, details = src.screen_reader.read_number(
                        mask,
                        boxes,
                        src.screen_reader.load_templates(key.replace("_region", ""))
                    )

                    print(
                        f"[Capture] {key} read: "
                        f"{value if value is not None else 'unknown'} ({details})"
                    )

                except Exception as e:
                    print("[Capture Error]", e)

        threading.Thread(
            target=delayed_capture,
            daemon=True
        ).start()

    def teach_digits(self):
        """
        Captures the soul and food areas and asks which number
        each shows, saving every digit as a template.
        """

        self.popup_manager.show_setup_popup(
            "Capturing in 3 seconds - make sure the game is visible"
        )

        def delayed_capture():
            time.sleep(3)

            self.after(0, self.popup_manager.close_setup_popup)

            time.sleep(0.5)

            captures = []

            for key in ("soul_region", "food_region"):

                region = src.managers.config_manager.load_region(key)

                if not region:
                    print(f"[Teach] {key} not set up yet")
                    continue

                try:
                    im = src.screen_reader.capture_region(region)

                    mask = src.screen_reader.binarize(
                        im,
                        src.screen_reader.THRESHOLDS[key]
                    )

                    captures.append(
                        (key, mask, src.screen_reader.split_digits(mask))
                    )

                except Exception as e:
                    print("[Teach Error]", e)

            self.after(0, lambda: self.ask_digits(captures))

        threading.Thread(
            target=delayed_capture,
            daemon=True
        ).start()

    def ask_digits(self, captures):
        """
        Asks the user for each captured number and saves the digits.
        """

        for key, mask, boxes in captures:

            name = key.replace("_region", "")

            answer = ctk.CTkInputDialog(
                text=f"Which number is shown in the {name} area? "
                     f"({len(boxes)} digit(s) found, leave empty to skip)",
                title="Teach Digits"
            ).get_input()

            if not answer or not answer.strip():
                print(f"[Teach] {name} skipped")
                continue

            answer = answer.strip()

            if not answer.isdigit() or len(answer) != len(boxes):
                print(
                    f"[Teach] {name}: '{answer}' does not match "
                    f"{len(boxes)} digit(s) found, nothing saved"
                )
                continue

            saved = 0

            for digit, box in zip(answer, boxes):
                path = src.screen_reader.save_template(
                    name,
                    digit,
                    src.screen_reader.crop_box(mask, box)
                )

                if path:
                    saved += 1

            known = sorted(src.screen_reader.load_templates(name))

            print(
                f"[Teach] {name}: saved {saved} new digit image(s), "
                f"known digits: {' '.join(known)}"
            )

    # ==================================================
    # BOT CONTROL
    # ==================================================

    def bot_loop(self):
        """Bot loop"""

        print("Bot loop started")

        while self.bot_running:

            now = time.time()

            # =========================================
            # LOGOUT TIMER
            # =========================================

            if self.timer_reached(now):

                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] "
                    f"[Timer] Time limit reached"
                )

                try:
                    self.feature_manager.timed_logout()

                except Exception as e:
                    print("[Timer Error]", e)

                self.bot_running = False

                self.after(0, lambda: self.start_button.configure(state="normal"))

                break

            # =========================================
            # AUTO FOOD
            # =========================================

            if self.food_enabled.get():

                try:
                    key = self.food_hotkey.get().strip()
                    low, high = self.interval_range(
                        self.food_interval,
                        self.food_interval_max
                    )

                    if now - self.last_food_time >= self.next_food_interval:

                        print(
                            f"[{datetime.now().strftime('%H:%M:%S')}] "
                            f"[Food] Pressing: {key}"
                        )

                        self.feature_manager.eat_food(key)

                        self.last_food_time = now

                        self.next_food_interval = (
                            self.feature_manager.random_interval(low, high)
                        )

                        print(f"[Food] Next in {self.next_food_interval:.0f}s")

                except Exception as e:
                    print("[Food Error]", e)

            # =========================================
            # RUNEMAKER
            # =========================================

            if self.rune_enabled.get():

                try:
                    key = self.rune_hotkey.get().strip()
                    low, high = self.interval_range(
                        self.rune_interval,
                        self.rune_interval_max
                    )

                    if now - self.last_rune_time >= self.next_rune_interval:

                        print(
                            f"[{datetime.now().strftime('%H:%M:%S')}] "
                            f"[Rune] Pressing: {key}"
                        )

                        self.feature_manager.make_rune(key)

                        self.last_rune_time = now

                        self.next_rune_interval = (
                            self.feature_manager.random_interval(low, high)
                        )

                        print(f"[Rune] Next in {self.next_rune_interval:.0f}s")

                except Exception as e:
                    print("[Rune Error]", e)

            # =========================================
            # AUTO FISH
            # =========================================

            if self.fish_enabled.get():

                try:
                    key = self.fish_hotkey.get().strip()

                    self.feature_manager.auto_fish(
                        key,
                        lambda: self.bot_running and not self.timer_reached(time.time())
                    )

                except Exception as e:
                    print("[Fishing Error]", e)

            # =========================================
            # AUTO TAB
            # =========================================

            if self.tab_enabled.get():

                try:
                    low, high = self.interval_range(
                        self.tab_interval,
                        self.tab_interval_max
                    )

                    if now - self.last_tab_time >= self.next_tab_interval:

                        print(
                            f"[{datetime.now().strftime('%H:%M:%S')}] "
                            f"[AutoTab] Pressing CTRL+TAB"
                        )

                        self.feature_manager.auto_tab()

                        self.last_tab_time = now

                        self.next_tab_interval = (
                            self.feature_manager.random_interval(low, high)
                        )

                        print(f"[AutoTab] Next in {self.next_tab_interval:.0f}s")

                except Exception as e:
                    print("[AutoTab Error]", e)

            # =========================================
            # AUTO LOGOUT
            # =========================================

            if self.logout_enabled.get():

                try:

                    danger_detected = (
                        self.feature_manager.check_safety()
                    )

                    if danger_detected:

                        print(
                            f"[{datetime.now().strftime('%H:%M:%S')}] "
                            f"[!!!] PLAYER DETECTED"
                        )

                        self.feature_manager.check_safety()

                        self.bot_running = False

                        break

                except Exception as e:
                    print("[Logout Error]", e)

            time.sleep(0.1)

    def optional_int(self, entry):
        """Returns the entry as int, or None when it is empty"""

        text = entry.get().strip()

        if not text:
            return None

        return int(text)

    def interval_range(self, min_entry, max_entry):
        """
        Returns (min, max) interval in seconds.
        Max falls back to min when empty or lower.
        """

        low = int(min_entry.get())

        high = self.optional_int(max_entry)

        if high is None or high < low:
            high = low

        return low, high

    def timer_reached(self, now):
        """Returns True when the logout timer is enabled and has run out"""

        if not self.timer_enabled.get():
            return False

        try:
            minutes = int(self.timer_minutes.get())

        except ValueError:
            return False

        if minutes <= 0:
            return False

        return self.feature_manager.timer_expired(
            self.bot_start_time,
            minutes,
            now
        )

    def start_bot(self):
        """
        Starts bot thread.
        """

        if self.bot_running:
            return

        print("[GUI] Bot starting in 5 seconds...")

        self.start_button.configure(state="disabled")

        self.after(5000, self.launch_bot_thread)

    def stop_bot(self):
        """Stops bot loop"""

        print("[GUI] Stopping bot...")

        self.bot_running = False

        self.start_button.configure(state="normal")

    def launch_bot_thread(self):
        """Launches bot loop thread"""

        self.bot_running = True

        self.bot_start_time = time.time()

        if self.timer_enabled.get():
            print(
                f"[{datetime.now().strftime('%H:%M:%S')}] "
                f"[Timer] Logging out in {self.timer_minutes.get()} min"
            )

        threading.Thread(
            target=self.bot_loop,
            daemon=True
        ).start()
