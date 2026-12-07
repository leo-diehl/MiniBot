# MiniBot v2.0.1

MiniBot is a lightweight automation tool with a built-in GUI for food, rings, fishing, rune making, tab switching, and logout controls in browser-based MMOs.

This project is based on an unoffical classic version of the MMO game **"Tibia"**, but the code is designed to be reusable as a foundation for other MMO automation tools.

> ⚠️ This project is intended for educational purposes only. Use at your own risk.

---

# ✨ Features

## 🍗 AutoEat
Automatically presses selected hotkey for eating at a defined interval.

## 💍 Rings
Checks the equipment ring slot every second. After two captures match a learned empty slot, presses the configured equip hotkey. Waits at least five seconds between attempts. Supports single keys and combinations such as `Ctrl+F8`.

## 🔮 RuneMaker
Automatically presses selected hotkey for making rune at a defined interval.

## 🎣 AutoFishing
Automates fishing by selecting a screen region and running a fishing cycle inside it.

## 🔄 AutoTab
Automatically switches between game browser tabs at a set interval.

## 🛑 AutoLogout
Uses OpenCV-based computer vision detection to monitor the screen and detect danger (e.g. nearby players).  
Triggers automatic logout when a threat is detected.

## ⏱️ Logout Timer
Logs out and stops the bot after a set number of minutes (Timer tab).

---

# 📦 How to setup

1. Clone the project
2. Download the Python dependencies with: pip install -r requirements.txt

# ▶️ Running the Project 

Option 1 - IDE:

Open in:

VS Code

Run:

main.py

Option 2 - Terminal:

python main.py

# 🧪 Running Tests

MiniBot uses pytest.

Run all tests:
pytest

Verbose mode:
pytest -v

Run specific test:
pytest tests/test_feature_manager.py

# 🖥️ Usage Guide

The sidebar groups features into three views:

| View | Features |
| --- | --- |
| Character | Food and rings |
| Activities | Runes and fishing |
| Session | Tab switching, danger detection, logout timer, and occasional turns/text |

Use each card's switch to enable a feature. The bottom bar shows the bot's state and enabled features; Start and Stop remain visible in every view. Expand **Activity** to see actions, capture results, and errors.

Settings save automatically after a short pause while editing, including food order, hotkeys, intervals, switches, and screen areas. Invalid numeric edits are highlighted and keep the last valid value. Enable **Randomize interval** to reveal the maximum interval.

### Screen setup

Expand a feature's **Setup** section for calibration tools. Area selection starts after three seconds: click the top-left and bottom-right corners of the requested area. Escape or Cancel aborts selection and keeps the previous area. Captures are previewed inside the feature. Keep the game layout and display scale consistent after calibration.

- **Food:** add food hotkeys in priority order. Count reading is optional; set each count area, teach its digits, and test reading before enabling it.
- **Rings:** bind an equip action to a hotkey in your game client, enter it in the card, and select the equipment ring slot. Remove the equipped ring, choose **Calibrate empty ring slot**, and select the equipment slot. This saves the selected area and its empty reference together. Use **Test detection** to verify it. Reselecting always replaces the reference for that crop; a reference from a different area cannot be used. An occupied or unrecognised slot does not trigger the hotkey. Nested backpack navigation is not included.

Ring matching tolerates up to one screen pixel of capture alignment, accounting for Retina scaling from the calibration metadata. It retains the 0.98 threshold, colour checks, full image edges, and two-frame confirmation. Detection logs report both the unaligned score and the chosen alignment so a tiny capture shift is distinguishable from an occupied slot.
- **Runes:** enable **Use soul-aware rune casting**, set **Soul needed per rune**, and select the low-soul behavior: wait, cast an alternate spell, or stop Runes and Rings. Wait and alternate modes resume normal rune casting once soul recovers; stop mode disables both features until you enable them again. Set the alternate hotkey and its interval when applicable. Unreadable soul pauses rune/alternate casting without treating the count as zero.
- **Mana-based casting:** enable **Cast when enough mana is available** and enter the actual mana costs for your rune and alternate spell. Select the number beside the blue mana bar under **Setup · mana reading**, then teach/test its digits. Mana replaces the interval trigger. The bot checks for a mana decrease after each cast, uses a two-second input guard, and pauses spells if no decrease is confirmed within five seconds. Use **Retry spells** after correcting the hotkey or cost.
- **Fishing:** select the game area containing water.
- **Danger detection:** select the battle list.

Use Ctrl+1/2/3 (Cmd+1/2/3 on macOS) to switch between views.

Start the bot and switch to the game during the five-second countdown. Stop also cancels a pending startup. Starting checks enabled features for required settings; errors in disabled features do not block startup. Live cards show action countdowns, soul/mana readings, and pauses. Fishing yields between casts while keeping rod selection and the water click together. Rings pause after three unsuccessful attempts and offer **Retry rings**.

On macOS, Food, Runes, Rings, and Fishing wait for fresh confirmation that Tibia is focused and its main game window is ready. Switching to MiniBot or another app does not spend ring retries. Waiting reasons appear on the cards and bottom bar. Ring pauses count unsuccessful equip attempts, not the number of rings in your inventory; check the hotkey and selected slot, click **Retry rings**, then return to Tibia.

Game hotkeys do not require the chat input to be enabled or its text to be readable; occasional text retains those stricter checks. On macOS, keyboard events use an isolated event source and [explicit event flags](https://developer.apple.com/documentation/coregraphics/cgeventsetflags): Cmd+arrow's keypad/function flags are cleared before subsequent ring or rune hotkeys. Bot-owned keys are released on errors and Stop.

Actions and focus changes are also saved in `debug/session.log` (up to three 1 MB files). Logs include each injected key's down/up flags, ring-match transitions, and a scheduler snapshot every 15 seconds showing pending chat/mana, ring retries, and time since the last input. Focus diagnostics include the foreground app, game window, focused field, and modifier flags, with chat draft length instead of its contents.

### When something goes wrong

Each problem leaves an incident report in `debug/incidents/`: a screenshot of the Tibia window (the main screen if the game window is gone) and a `.txt` with the reason, the bot's state, and the last 200 lines of `session.log`. Reports are written when:

- the bot loop stops after an error (with the full traceback), or any other part of the app hits an uncaught error;
- Tibia leaves the game (logged out, kicked, disconnected), its window disappears, or the client restarts;
- spells pause because mana did not drop, rings pause, soul stops or becomes unreadable, or no rune was cast for several minutes;
- a feature raises an error, danger detection or the session timer logs out;
- the bot loop freezes for 60 seconds (every thread's stack also goes to `session.log`).

The same kind of incident is reported at most once every 5 minutes, and only the newest 60 reports are kept. `session.log` marks every launch with `MiniBot started` and a normal exit with `MiniBot closed by the user`; a start with no close means the process died, and `debug/crash.log` then holds the stacks of a hard crash.

### Occasional turns and text

Under **Session → Activity**, enable either feature independently. Both start disabled. Turns use Cmd+arrow in 1–4 random directions, with a default interval of 4–7 minutes. Text defaults to 15–30 minutes and chooses from 20 editable spell typos without immediately repeating the same message. Each interval is sampled again after the action; enabling a feature starts its countdown.

The message list saves automatically, accepts one message per line, and has a **Restore suggested messages** button. Known spell formulas are rejected using the bundled [official Tibia spell list](https://www.tibia.com/library/?subtopic=spells), captured on 2026-11-28. Text uses the `#s` prefix to select Local Chat.

These features currently require macOS, Tibia in the foreground, and five seconds without physical keyboard or mouse input. Text also requires **Chat On** with an empty, focused chat input. The bot checks the input's contents as it types and before submitting. Brief accessibility read failures wait up to two seconds without typing. It never clears or submits an interrupted draft. Such a draft pauses turns/text and blocks printable/Enter hotkeys, fishing, and tab changes; plain function-key runes, rings, and food continue. Clear the draft to resume the remaining features. Countdown and waiting reasons appear on the cards; actions appear in the activity log.

Activity shares the input scheduler with other features: it waits for fishing clicks and mana confirmation, and keeps its own short input sequence together. Danger detection and the logout timer retain priority.

### The routine as a flow

Internally a session is a flow of **phases** (which spell to cast, ring on or off, what is paused) and **transitions** (when to move to another phase). By default MiniBot builds it from the Runes, Worn boots and Timer cards: *Making runes* → *Low soul* → back, *Winding down* after the boots wear out, and *End of session*. Phase changes and their reasons appear in the activity log, and the scheduler snapshots in `session.log` show the current phase and what it is waiting for.

There is no editor yet, but a `"flow"` in `setup.json` (edit it while MiniBot is closed) replaces that routine. This one fishes while mana refills:

```json
"flow": {
    "version": 1,
    "initial": "cast",
    "phases": [
        {"id": "cast", "label": "Casting", "spell": {"key": "F11", "mana": 985}, "paused": ["fish"]},
        {"id": "fish", "label": "Fishing", "ring": "off"},
        {"id": "end", "label": "End of session", "ends_session": true}
    ],
    "transitions": [
        {"from": "*", "to": "end", "when": [{"sensor": "session_minutes", "op": ">=", "value": 240}]},
        {"from": "cast", "to": "fish", "when": [{"sensor": "mana", "op": "<", "value": 985}]},
        {"from": "fish", "to": "cast", "when": [{"sensor": "mana", "op": ">=", "value": 2000}]}
    ]
}
```

- Transitions are tried in order and need all their conditions; for "or", add a second one. `"*"` means from any phase.
- Sensors: `soul`, `mana`, `boots_worn`, `session_minutes`, `phase_minutes`, `minutes_since_rune`. Compare numbers with `<` or `>=`, `boots_worn` with `is`. `soul` and `mana` also accept `unreadable`; a failed read never counts as a low number. Add `for_seconds` to require that a condition lasts.
- `ring` is `with_runes` (default), `on` or `off`. A spell has `mana` or `interval` (with an optional `interval_max`); set `makes_rune` to false for spells that should not keep the ring on.
- A saved flow replaces the cards' rune, soul, worn-boots and session-timer rules completely, so include your own ending. The cards' switches still turn features on and off.
- Danger detection, the Tibia focus and chat checks, and the server-save relog always run; a flow cannot pause them. Start refuses a flow with mistakes and lists them.

All options are in `src/flow.py`.

# 💾 Configuration System

All settings are stored in:

setup.json

Includes:

- hotkeys
- intervals
- region coordinates
- enabled features and food order

Learned digits live in `digit_templates/`; the empty ring reference lives in `item_templates/`. These local calibration images and debug captures are ignored by Git.

# 🚀 Build & Release (PyInstaller)
Build executable:

python -m PyInstaller --onedir --windowed --name MiniBot --add-data "src/data:src/data" main.py

Output location:

dist/MiniBot/
