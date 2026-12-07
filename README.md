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

## 🥾 Worn Boots
When the soft boots wear out, drags a charged pair from an open backpack onto the boots slot and carries on. Once none is left, waits for soul if you want and logs out (Session page). "None left" means the soft boots button on your action bar is greyed out, or no spare pair was in sight for a minute. Carry the spare: the game refuses the swap from a trunk.

While soul recovers (soul-aware Runes), the boots and the ring are taken off to save their charges. They go into the main backpack; at the soul you choose (100 by default) the boots go back on and runes resume. Keep that backpack open.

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

The sidebar has four views:

| View | Features |
| --- | --- |
| Character | Food and rings |
| Activities | Runes and fishing |
| Session | Tab switching, danger detection, logout timer, and occasional turns/text |
| Flow | The routine as phases and rules, live and editable |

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

Use Ctrl+1/2/3/4 (Cmd+1/2/3/4 on macOS) to switch between views.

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

The **Flow** page shows the session as **phases** (which spell to cast, ring and soft boots on or off, what is paused) and **rules** that lead from one phase to another. While the bot runs, the current phase is highlighted, with how long it has lasted, why it started, and what it is waiting for.

- **From the cards** shows the routine your Runes, Worn boots and Logout timer cards describe: *Making runes* → *Low soul* and back, *Winding down* once you are out of soft boots, and *End of session*. Change it on the cards.
- **Custom** starts as a copy of that routine. Press **Edit** on a phase to change it, or **+ Add phase**. It then replaces the cards' spell, soul, worn-boots and session-time choices, so include your own ending (for example *From any phase → End of session when session minutes is at least 240*). The cards' switches still turn features on and off.

For example, to fish while mana refills: add a phase *Fishing*, give *Making runes* a rule to it when mana is below your rune's cost, and give *Fishing* a rule back when mana is at least, say, 2000. Tick **Fishing** under *Pause* in *Making runes*.

To keep going while you still have soft boots, use *out of soft boots* in a rule instead of *boots worn out* (the cards do this when **Put on a spare pair first** is ticked).

How rules work:

- Rules from any phase are checked first, then the phase's own from top to bottom. **+ and** adds a condition that must also hold; for "or", add a second rule.
- A number that cannot be read never counts as low. Use *cannot be read* for that case, and *for … s* to require that a condition lasts.
- *Makes a rune* decides whether a spell keeps the ring on when Ring is set to *On while making runes*.
- Danger detection, the Tibia focus and chat checks, and the server-save relog always run; a flow cannot pause them.

Edits save as you make them, also unfinished ones; **Undo** takes them back. The page lists what is missing, and Start refuses an unfinished flow. A running bot keeps its flow until you press **Apply to running bot**. Switching back to *From the cards* keeps your custom flow for later. In `setup.json` it is stored as `flow_draft` (the page) and `flow` (what runs); the format is described in `src/flow.py`.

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
