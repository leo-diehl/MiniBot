# MiniBot: product brief for the new interface

This describes what the app does, for someone who designs its interface. It deliberately does
not describe the current window, so that its layout is not copied. Nothing here prescribes pages.

## 1. In one paragraph

MiniBot is a local macOS app for one person. It watches the window of the game Tibia and presses
keys and moves the mouse to run a long routine, mostly **runemaking**: wait for mana, cast a spell
that turns a blank rune into finished runes, eat, keep a ring and soft boots on, rest when a
resource runs low, fetch more blanks, and log out or train when done. A session lasts hours, mostly
unattended. The bot only sees pixels and sends input; it has no access to the game's internals.

## 2. The user and the moments that matter

One user: an experienced player and a React developer, on a MacBook (1728x1117 points) and sometimes
an external 1920 wide monitor. No accounts, no teams, no onboarding for strangers.

The moments, most frequent first:

1. **Glance** (many times a day, 2 seconds): is it working? What is it doing, how far along, will it
   need me soon?
2. **Something is wrong**: what happened, when, does it fix itself, what do I have to do?
3. **Start a session**: is everything ready? Turn on what I want today, press Start, switch to Tibia
   within a 5 s countdown.
4. **Come back after hours**: what happened while I was away? How many casts, which interruptions,
   why did it stop?
5. **Tune**: change a number (soul to rest until, session length, food interval), often mid-session.
6. **Shape the routine**: edit phases and rules. Occasional, but the most complex task.
7. **Calibrate**: teach the bot where things are on screen. Rare, fiddly, and everything depends on
   it. Needed again when the game window changes size or moves to another screen.

## 3. The core idea: a session is a flow

This is the newest part of the architecture and the direction the product is going. The interface
should be built around it.

- A **flow** is a set of **phases** and the **rules** that lead from one to another.
- The bot is always in exactly one phase. A phase says what is true while it lasts:
  - **Spell:** none, or one hotkey, cast either when mana reaches a cost or every N seconds
    (optionally a random range). It either makes a rune or does not.
  - **Ring:** on while making runes / always on / off. **Soft boots:** on / off.
  - **Paused activities:** any of food, ring, runes, tab switching, turns, text.
    Optionally "also turn their switches off until I am back".
  - **Task:** a job to carry out until done or failed. Today only "restock runes".
  - **Needs soul to be readable to cast** (yes/no), **minimum stay** in seconds.
  - **Ends the session** (a terminal phase), instead of all the above.
- A **rule** has a source phase (or *any phase*), a target phase, and one or more conditions that must
  all hold. "Or" is a second rule. Rules from any phase are checked first, then the phase's own rules
  from top to bottom; **the first that holds wins, so order matters**.
- A **condition** is sensor + test + value, optionally "for N seconds":

| Sensor | Kind | Can be unreadable |
|---|---|---|
| soul, mana, free capacity, blank runes, finished runes | number: is below / is at least | yes |
| session minutes, minutes in this phase, minutes since a rune | number | no |
| boots worn out, out of soft boots, restocked, restocking failed | yes / no | no |

- **"Unreadable" is a real third state.** A number that cannot be read is never treated as low or
  zero. It can be used in a rule ("soul cannot be read for 600 s"). The interface must never show an
  unreadable value as 0 or as the last known value without saying so.

### The usual flow

This is what most sessions run, and good sample data:

- **Making runes** (start): cast the rune at 985 mana, ring on while making runes, boots on.
  - soul below 5 → Low soul; blank runes below 1 → Restocking
- **Low soul**: alternate spell, ring and boots off to save their charges. soul at least 100 → Making runes
- **Restocking**: task; tabs, turns and text paused. Restocked → Making runes; failed → Out of blanks
- **Out of blanks**: alternate spell, ring off. Blanks at least 1 → Making runes; 15 min in this phase →
  Restocking; soul at least 200, or unreadable for 10 min → End of session
- **Winding down**: alternate spell, ring off. soul at least 200, or unreadable for 10 min → End of session
- From **any phase**: out of soft boots → Winding down; session minutes at least 240 → End of session
- **End of session**: log out (optionally train in bed, optionally put the Mac to sleep)

### Two ways to own a flow, today

- **From settings:** the bot builds the flow above from simple choices (soul limits, what to do at low
  soul, wait for soul before logging out, session length, restocking on/off).
- **Custom:** a copy the user edits freely; it then replaces those choices completely. Switching back
  keeps the custom flow for later.

This split confuses: the same choice lives in two places and one silently wins. **The direction is one
model, where the flow is the truth and the simple choices are a quick way to edit it.** Propose how
that should feel. Say clearly where your proposal needs a change in the bot itself.

### Editing facts

- Edits save as they are made, also unfinished ones. Undo exists (100 steps).
- A flow is checked continuously and problems are given in words: a phase without name or hotkey, an
  empty number, a phase nothing leads to, a rule without condition or leading to itself, two phases
  whose rules can both be true at once so the bot would flip back and forth.
- An unfinished flow cannot start. A running bot keeps its flow until the user **applies** the edits;
  it stays in its current phase if that still exists, else starts again from the first.
- Real flows have 3 to 10 phases and up to about 20 rules.

### Live facts about the flow

Current phase, how long it has lasted, why it was entered ("soul is low"), and every way out with its
live progress ("soul 143/200", "session minutes 96/240").

## 4. Above the flow: guards that no phase can pause

- **Focus guard** (always, except tab switching today): keys are only sent while Tibia is the front app. Otherwise the bot waits,
  with a reason in words.
- **Draft guard** (always): if half-typed text sits in the game's chat, anything that could send it waits.
- **Pop-up guard** (always): a game pop-up that steals the keys is closed with Escape when the user is idle.
- **Reconnect and server save** (one switch): logs out at 09:55, back in at 10:15 Berlin time; after any
  other disconnect logs back in after 30 s, retries for as long as it takes (slower after 30 min).

## 5. Capabilities: what the bot can do, and what each needs

Each has a switch. Switches turn a capability on or off entirely; a phase can only pause it. "Areas" are
rectangles on the game window; "digits" means the bot was taught to read that number's font.

| Capability | Does | Settings | Needs calibrating |
|---|---|---|---|
| **Runes** | casts the rune spell | hotkey; mana cost, or interval (+ random max); soul per rune; alternate spell hotkey + its mana or interval; low-soul choice: wait / alternate spell / stop; soul to resume at; take boots and ring off meanwhile | mana area + digits; soul area + digits |
| **Restocking** | puts finished stacks in a deposit container, takes blank stacks from a supply, limited by free capacity | none besides the switch | capacity area; a role for each open container (work bag / deposit / supply) |
| **Food** | eats on a timer, in order of priority | list of foods (hotkey, order), interval (+ random max), skip empty foods | optional count area per food + digits |
| **Ring** | puts a new ring on when the slot is empty | equip hotkey, optional unequip hotkey, minutes without a rune before it stops replacing | empty ring slot picture |
| **Soft boots** | notices worn-out boots, puts on a spare pair | use spares first; when out: end now, or rest until soul reaches N first | picture of worn boots in the slot |
| **Session length** | ends the session after N minutes | minutes; put the Mac to sleep; train Magic in bed | bed position |
| **Tab switching** | presses Ctrl+Tab on a timer, for playing in browser tabs. Not held by the focus guard today: it goes to whatever app is in front | interval (+ random max) | none |
| **Turns** | turns the character now and then | interval range in minutes | none |
| **Text** | types an occasional message in local chat | interval range in minutes; list of messages, one per line, validated (real spells rejected) | none |
| **Reconnect** | see above | none | password kept in the macOS Keychain; never shown or asked for in the app |

Every capability reports: off / needs setup (what exactly) / ready / working (what it does next and
when) / waiting (why) / paused by the phase / paused after failures (when it retries, with a "retry now"
for ring and spells) / error.

## 6. Live information available

- Session: stopped, countdown, running, waiting; elapsed time.
- Phase, reason, time in phase, ways out with progress.
- Readings: soul, mana, capacity, blank runes, finished runes; each with value / unreadable / not being read
  (a sensor is only read while the current phase needs it). Time since the last cast, and whether a cast is
  awaiting confirmation (mana must drop within 5 s).
- Boots: worn / fine / off / no pair left. Ring: slot empty / on / paused after 3 tries.
- Per capability: one line of status in words, next action countdown, time of last input.
- A fresh screenshot of the game window on request (about 0.1 s), or of any one area.
- The log: timestamped lines in words, many per minute. Includes noise (every key press) and signal (phase
  changes, refusals, relogs).
- **Incidents:** things worth a report, each with time, reason, kind, the bot's state and a screenshot.
  Kinds: spells paused (game refused the cast), ring paused, soul unreadable, no rune for N minutes, pop-up
  closed, game left / disconnected, slow or repeated reconnect, boots worn out, restocking failed, logout failed, bed failed, session time reached, error in a capability, bot loop frozen or
  crashed. The newest 60 are kept.

Not recorded today, but cheap to add: per-session history (phases over time, casts, mana spent, runes made,
interruptions). Assume it exists and mark it as "needs bot work".

## 7. Calibration

The bot finds things by position and picture, so each area must be set once per window size:

- **Number areas:** mana, soul, capacity, food counts. Then **teach digits**: show the captured digits, the
  user types what they say; afterwards a test shows what the bot reads. Some digits can be missing
  ("still to teach: 4, 7"). On a Retina screen (2x) mana, soul and capacity digits are already built in, so there is
  nothing to teach; teaching is for an ordinary (1x) screen.
- **Picture areas:** empty ring slot, worn boots; captured while the game shows that exact state.
- **Plain areas:** bed (a single point matters).
- **Containers:** the bot finds the open containers by itself and lists them; the user gives each a role: one work bag, any number of deposits and supplies.
- **Tests:** each can be tested and gives a picture plus a verdict in words. Two tests act on the game: "move
  one stack" and "open the bed dialog, then close it".
- Setups are stored per window size and scale and swap automatically. After an unknown size, areas in use must
  be selected again.

**New possibility:** the interface can show a screenshot of the game window and let the user drag a rectangle
on it, zoom in, see the live reading at once, and adjust by single points. Areas are small: a soul number is
about 30x11 points.

## 8. Hard constraints

- **Tibia must be the front app to be played.** While the user is in MiniBot the bot sends nothing (it still reads
  the screen). So: starting needs a 5 s countdown to switch over; every look at MiniBot pauses the work; tests that
  act on the game need a countdown too. The interface should be honest about this without nagging.
- It may sit beside or behind the game, or on a second screen. It must work in a narrow window (about 420 wide)
  as well as full size. A narrow layout is also the basis for a phone view some day (not now).
- Settings save as they are edited; there is no Save button. An invalid field says why and keeps its last valid value.
- Changes to switches and numbers apply to a running session at once. Flow edits wait for Apply.
- Stop must always be one click away, and works during the countdown too. Stopping does not log the character out.
- Local app: instant, offline, no login. It reads the bot's state several times a second; only what changed should move.
- Status is never by colour alone. Keyboard use matters: the user is a developer.

## 9. Look and stack

- React, TypeScript, Vite, Tailwind, **shadcn/ui on Base UI**, React Flow for the flow diagram.
- **Dark mode only.** Calm and dense, closer to a good developer tool than to a game. Colours carry meaning:
  working, waiting, needs you, off.
- Plain, short words. No jargon from the code (never "fallback", "sensor region", "threshold").

## 10. Out of scope

Phone access, notifications, several characters, accounts, a light theme.
