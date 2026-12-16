# MiniBot v2.0.1

MiniBot is a lightweight automation tool with a web interface for food, rings, rune making, and logout controls in browser-based MMOs.

This project is based on an unoffical classic version of the MMO game **"Tibia"**, but the code is designed to be reusable as a foundation for other MMO automation tools.

> ⚠️ This project is intended for educational purposes only. Use at your own risk.

---

# ✨ Features

## 🍗 AutoEat
Automatically presses selected hotkey for eating at a defined interval.

## 💍 Rings
Checks the equipment ring slot every second. After two captures match a learned empty slot, presses the configured equip hotkey. Waits at least five seconds between attempts. Supports single keys and combinations such as `Ctrl+F8`. After three tries without a ring it pauses: 2 min, then 5, 10, and 15 min from then on, until a ring goes on. Only the first pause is an incident, and *no ring went on* stays true meanwhile, so a rule or a notification can use it.

## 🔮 RuneMaker
Automatically presses selected hotkey for making rune at a defined interval.

## 🛑 AutoLogout
Logs out when the session time is over, or when your flow ends the session.

## 🥾 Worn Boots
When the soft boots wear out, drags a charged pair from an open backpack onto the boots slot and carries on. Once none is left, waits for soul if you want and logs out (**Today**, on the Now page). "None left" means the soft boots button on your action bar is greyed out, or no spare pair was in sight for a minute. Carry the spare: the game refuses the swap from a trunk.

While soul recovers (soul-aware Runes), the boots and the ring are taken off to save their charges. They go into the main backpack; at the soul you choose (100 by default) the boots go back on and runes resume. Keep that backpack open.

## ⏱️ Logout Timer
Logs out and stops the bot after a set number of minutes (**End after**, on the Now page).

---

# 📦 How to setup

1. Clone the project
2. Download the Python dependencies with: pip install -r requirements.txt
3. Build the interface, now and after each update (needs Node.js): cd web && npm install && npm run build

# ▶️ Running the Project 

Option 1 - IDE:

Open in:

VS Code

Run:

main.py

Option 2 - Terminal:

python main.py

# 📱 From your phone

With [Tailscale](https://tailscale.com) on this Mac and on the phone, run once on the Mac:

/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg --http=80 8757

Then open http://(name of the Mac).(your tailnet).ts.net on the phone. Only devices in your tailnet can open it. To stop: the same command with "serve reset".

# 🧪 Running Tests

MiniBot uses pytest.

Run all tests:
pytest

Verbose mode:
pytest -v

Run specific test:
pytest tests/test_feature_manager.py

# 🖥️ Usage Guide

`python main.py` opens a small window and the interface in your browser, at http://localhost:8757. Everything is set and
started on that page. Only this Mac can open it. The small window shows whether the bot runs, and has **Open MiniBot** and
**Stop**; closing it quits MiniBot.

| Page | What it is for |
| --- | --- |
| Now | Start and Stop, what the bot is doing and why, and the choices for today |
| Flow | The routine as phases and rules, live and editable |
| Activities | The settings of each activity: spells, food, ring, soft boots, turns, text, reconnecting |
| Screen | Where things are in the Tibia window |
| History | Past sessions with their log, and incidents with a picture of the game |

Edits save by themselves and take effect at once, also while the bot runs. Only changes to the flow wait for **Apply** then.
Cmd+K finds any page, phase, rule, activity or area; press ? for all keys.

**Start** first checks what is switched on, and lists what is missing with a button to the place to fix it. You then have
five seconds to switch to Tibia.

### Screen

The page works on a picture of the Tibia window, taken when you open it and with **New picture**. Tibia may be behind the
browser, but not minimized. Choose an area on the left, draw a frame on the picture, and read what the bot sees in it.

- **Numbers** (mana, soul, free capacity, food counts): frame the number only. Digits the bot does not know yet are taught
  on the same page, by typing what the picture says.
- **Pictures:** for the ring, frame the slot while it is empty and press **Keep this picture**; for soft boots, while
  worn-out boots are in it. The bot compares the slot with that picture. Another frame needs a new picture.
- **Containers:** open the bags you use, and choose which is the work bag, the deposit and the supply. Containers are
  recognised by the picture of their title.
- **Control:** on the live picture (a phone shows it at once, a computer under **Live game**), **Control** lets you use Tibia
  from the page. Tap for a left click, hold for a right click; a mouse and a computer's arrow keys work too. **Cmd**, **Shift**
  and **Alt** stay held for every click and arrow until you tap them again, so Cmd and the arrows turn your character. Text is
  typed only while a text field in Tibia has the focus, and Enter is yours to press. On a phone the game fills the screen on its
  side, with the keys over it: keep a thumb on an arrow to go on walking, and on Cmd to hold it just that long. On an iPhone, add
  the page to the Home Screen to get rid of Safari's bars. The bot waits until 10 seconds after you last did something; a session can still end and log out meanwhile. Whoever can open the page can do this.
- **Tests** (move one stack, open the bed dialog) use the mouse in Tibia, after a countdown.

Areas belong to one size of the Tibia window. In a window of another size the page offers the likely places, to confirm one
by one. The old areas are kept and come back with their window size.

### Casting and soul

A spell has a hotkey, and is cast at a mana value or on a timer. It can use soul and make a rune. Each phase of the flow
casts one spell, or none. After each cast the bot checks that mana dropped; if it did not, it says so, waits and tries again
(**Try now** does it at once). A soul count that cannot be read never counts as low: casting waits.

Rings pause after three tries that did not fill the slot. That is not the number of rings you have: check the hotkey and
the area.

On macOS, keys are only sent while Tibia is in front and its main game window is ready. Switching to another app pauses the
bot without spending tries, and the page says what it waits for.

Game hotkeys do not require the chat input to be enabled or its text to be readable; occasional text retains those stricter checks. On macOS, keyboard events use an isolated event source and [explicit event flags](https://developer.apple.com/documentation/coregraphics/cgeventsetflags): Cmd+arrow's keypad/function flags are cleared before subsequent ring or rune hotkeys. Bot-owned keys are released on errors and Stop.

Actions and focus changes are also saved in `debug/session.log` (up to three 1 MB files). Logs include each injected key's down/up flags, ring-match transitions, and a scheduler snapshot every 15 seconds showing pending chat/mana, ring retries, and time since the last input. Focus diagnostics include the foreground app, game window, focused field, and modifier flags, with chat draft length instead of its contents.

### Server save and disconnects

With **Reconnect** on, the bot logs out at 09:55 for the server save and back in from 10:15, Berlin time; after any other disconnect it logs back in after 30 s. If that doesn't work for 5 minutes, it restarts Tibia through its launcher, which installs an update first: a new client often comes with the server save, and the old one then can't connect (2026-12-15). It does that at most 3 times each time, 20 minutes apart, and never while the character is in the game.

While the character is out of the game, **Now** has **Log in now** (fills in the password from the Keychain and presses Enter, Reconnect on or off) and **Restart Tibia** (quits it and opens the launcher; it opens Tibia when it is closed). Both refuse while the character is in the game, and need the bot running.

On **Activities → Reconnect**, *Tell me on my phone when it stays out for … min* makes a notification for every phase but an ending. It uses *minutes out of the game*, which counts from a disconnect, or from 10:15 while it isn't back; the planned server save break doesn't count.

### When something goes wrong

Each problem leaves an incident report in `debug/incidents/`: a screenshot of the Tibia window (the main screen if the game window is gone) and a `.txt` with the reason, the bot's state, and the last 200 lines of `session.log`. Reports are written when:

- the bot loop stops after an error (with the full traceback), or any other part of the app hits an uncaught error;
- Tibia leaves the game (logged out, kicked, disconnected), its window disappears, or the client restarts;
- spells pause because mana did not drop, rings pause, soul stops or becomes unreadable, or no rune was cast for several minutes;
- a feature raises an error, or the session timer logs out;
- the bot loop freezes for 60 seconds (every thread's stack also goes to `session.log`).

The same kind of incident is reported at most once every 5 minutes, and only the newest 60 reports are kept. `session.log` marks every launch with `MiniBot started` and a normal exit with `MiniBot closed by the user`; a start with no close means the process died, and `debug/crash.log` then holds the stacks of a hard crash.

### Occasional turns and text

**Turns** and **Text** on the Activities page. Both start switched off. Turns use Cmd+arrow in 1–4 random directions, with a default interval of 4–7 minutes. Text defaults to 15–30 minutes and chooses from 20 editable spell typos without immediately repeating the same message. Each interval is sampled again after the action; enabling a feature starts its countdown.

The message list takes one message per line. Known spell formulas are rejected using the bundled [official Tibia spell list](https://www.tibia.com/library/?subtopic=spells), captured on 2026-11-28. Text uses the `#s` prefix to select Local Chat.

These features currently require macOS, Tibia in the foreground, and five seconds without physical keyboard or mouse input. Text also requires **Chat On** with an empty, focused chat input. The bot checks the input's contents as it types and before submitting. Brief accessibility read failures wait up to two seconds without typing. It never clears or submits an interrupted draft. Such a draft pauses turns/text and blocks printable/Enter hotkeys and tab changes; plain function-key runes, rings, and food continue. Clear the draft to resume the remaining features. The Activities page says what each one is waiting for.

Activity shares the input scheduler with other features: it waits for mana confirmation, and keeps its own short input sequence together. The logout timer retains priority.

### When somebody writes to you

**Listening** on the Activities page reads Local Chat and notices when somebody writes to you, nearby or privately (macOS only, switched off at first). It only reads: it presses nothing and answers nobody. Spells, your own lines, the texts of **Text** and the names you ignore don't count. Ignored names are saved in `setup.json`.

While somebody waits, every page says so at the top, with for how long, and **Now** shows the conversation. You can answer there too: see below. It is over when you answer, or press **No answer needed**. The messages are on the Listening page and, with each session, in History; they stay in `debug/` on your Mac.

Keep **Local Chat** open in Tibia. Your own casts show there, so when they stop showing, the page says it can't hear. That is not the same as nobody writing: rules then know nothing about the chat.

Rules can use *someone wrote to you* (until you answer), *a gamemaster wrote* (recognised by a name that begins with GM or CM) and *minutes since the last message*.

### Notifications on your phone

**Notification**, at the bottom of the Activities page or under **Add block** in a phase, makes a block that tells you something through [Pushover](https://pushover.net) (free for 30 days, then one payment). It is sent when its conditions become true, or when a phase begins, also in *End of session*. **Urgent** repeats it every 30 seconds until you confirm it on the phone, the reason is gone, or 10 minutes have passed.

Only the text you write there leaves your Mac, with your two Pushover keys. The page shows how to save the keys in the Keychain; they are in no file and no log. Nothing can be sent while the Mac sleeps, is offline, or MiniBot is closed.

### When someone writes to you

**Listening** on the Activities page reads Local Chat. Under *When someone writes to you* you choose what the bot does: it goes on working and only shows the message, or it **stops and waits for you**. Then it stands still and sends nothing to the game. If you answer in Tibia, it goes on where it was after 5 quiet minutes. If nobody answers within 2 minutes, it logs out. Both times can be changed, and **Tell me on my phone** adds a notification.

**Answering from your phone:** under the messages on Now, write your answer and press **Send**. It goes back the way the message came, privately or nearby, or to whom you choose. The bot brings Tibia to the front, types the text into its chat, reads it back, and presses Enter only when it is exactly yours. If you left half-typed text in Tibia's chat, it asks before erasing it. **Go on now** ends the wait at once, and **Log out…** ends the session the way your flow does. The bot never answers by itself.

This is an ordinary phase in your flow, *Someone is talking*, with ordinary rules, so you can change it like any other. In Tibia, answer in Local Chat: the bot doesn't see what you write in another tab. Try it first with **Dry run** on the Flow page: fill in *Someone writes after*.

The logout at the end of a session brings Tibia to the front and keeps trying for 2 minutes, because the game refuses it for a while after a fight.

### The routine as a flow

The **Flow** page shows the session as **phases** (which spell to cast, ring and soft boots on or off, what is paused) and **rules** that lead from one phase to another. While the bot runs, the current phase is highlighted, with how long it has lasted, why it started, and what it is waiting for.

It starts as the usual routine: *Making runes* → *Low soul* and back, *Restocking*, *Winding down* once you are out of soft
boots, and *End of session*. The choices under **Today** are simple handles on the same flow. Click a phase or a rule to
change it, drag from a phase to another to connect them, or press **Add phase**. The switches on the Activities page still
turn activities on and off: rules that need one that is off are skipped, and shown as such.

For example, to rest while mana refills: add a phase *Resting* with the ring off, give *Making runes* a rule to it when mana is below your rune's cost, and give *Resting* a rule back when mana is at least, say, 1600.

To keep going while you still have soft boots, use *out of soft boots* in a rule instead of *boots worn out* (the usual routine does).

How rules work:

- Rules from any phase are checked first, then the phase's own from top to bottom. **+ and** adds a condition that must also hold; for "or", add a second rule.
- A number that cannot be read never counts as low. Use *cannot be read* for that case, and *for … s* to require that a condition lasts.
- Two rules from any phase that lead to different phases would take turns while both are true. The page warns about it; **Only its own rules lead out**, under *More* of a phase, makes it wait for its own rules.
- *Makes a rune* decides whether a spell keeps the ring on when Ring is set to *On while making runes*.
- The Tibia focus and chat checks, and the server-save relog always run; a flow cannot pause them.

Edits save as you make them, also unfinished ones; **Undo** takes them back. The page lists what is missing, and Start
refuses an unfinished flow. A running bot keeps its flow until you press **Apply**. In `setup.json` the flow and the spells
are stored as `routine`, and edits that wait as `routine_draft`; the format is described in `src/routine.py`. Settings of
older versions are carried over once, and stay in the file.

# 💾 Configuration System

All settings are stored in:

setup.json

Includes:

- hotkeys
- intervals
- region coordinates
- enabled features and food order
- the spells and the flow

Learned digits live in `digit_templates/`; the empty ring reference lives in `item_templates/`. These local calibration images and debug captures are ignored by Git.

# 🚀 Build & Release (PyInstaller)
Build executable:

python -m PyInstaller --onedir --windowed --name MiniBot --add-data "src/data:src/data" --add-data "web/dist:web/dist" main.py

Output location:

dist/MiniBot/
