# MiniBot: UX specification

For the developer who builds the clickable prototype and then the real app. It is based on
`01-product-brief.md`. Words in "quotes" are interface wording: use them as written. Anything the bot
cannot do today is marked **[needs bot work]** and collected in section 13.

Contents: 1 Idea · 2 How it fits together · 3 Pages and navigation · 4 Pages in detail · 5 Flow view and
editor · 6 Calibration · 7 Components · 8 Status language · 9 Journeys · 10 Visual direction ·
11 Sample data · 12 Build order · 13 Bot work · 14 Open questions · 15 Coverage check

---

## Decisions after review (12 December 2026)

These win over anything below that says otherwise.

1. **Danger logout and Fishing are gone**, from the bot and the interface: no activity, guard, area (battle list,
   water), incident kind, check before Start or phase option. Reconnect is the only guard with a switch. Wherever
   fishing was the example of a new phase, use "Resting". The session bar shield only speaks up when Reconnect is off.
2. **Stop works while Tibia is in front**, with a system-wide shortcut. Needs bot work.
3. **"Switch to Tibia"** brings the running game forward when pressed, never by itself, and never relaunches it.
4. **History** keeps the last 100 sessions, with the full log for the last 10.
5. **Saved flows** come later. One flow with undo for now.
6. **Spells are a list the user manages** (Activities, Casting). There is no "rune spell" and "alternate spell". A spell
   has a name, a hotkey, when it is cast (mana reaches N, or every N s), the soul it uses per cast (0 is none) and
   whether it makes a rune. Each phase casts one of them or nothing, and can add or edit one in place. A spell that a phase
   casts cannot be deleted. Changing a spell takes effect at once.
7. **Soul belongs to the spell, not to the phase.** A spell that uses soul waits while soul is too low or can't be read; one
   that uses none goes on. The phase option "needs soul readable" is gone.
8. **No special kinds of phase.** "Add phase" is a plain button. Each phase has one "Job": "None", "Restock runes" or "End
   the session" (not for the start phase). With "End the session" everything that no longer matters is hidden: "The
   session is over here, so nothing else runs." It keeps its own look in the diagram.
9. **"Train in bed" and "Put the Mac to sleep" are settings of each ending**, so two endings can differ. "Session end" in
   the quick choices changes the usual ending.
10. **The switch "Runes" is called "Casting"** and covers every spell. It is not in the list a phase can pause, because
    choosing "Nothing" does the same.
11. **"Stop making runes" at low soul is gone**, and so is "Also switch them off until I turn them on again". Choose "Nothing"
    under "Meanwhile cast" to just wait.
12. **After a new window size**, a guessed number area that can't be read has no "Yes, use it": it must be moved or drawn.
13. **The kind of rune** (its picture, weight and 3 per blank) stays sudden death for now.

---

## 1. The design idea

A session is a route through phases, so every screen answers with the phase first: where the bot is, what
leads out of here, and how close that is. The flow is the only description of the routine. Simple choices
such as "rest until 100 soul" are handles on the flow, not a second set of settings beside it.

Everything else has one clear job: **the flow says when, activities say how, the screen setup says where.**

Principles. When two ideas conflict, the one higher in this list wins.

1. **Never look surer than the bot is.** A number that cannot be read is shown as "can't read", never as 0
   and never as the last value without its age. If the bot stops answering, the whole screen says so.
2. **One fact, one place.** A value may be shown and edited from several screens, but it is the same value
   with the same control. Nothing ever wins silently.
3. **The phase comes first.** Status is told as "phase, reason, ways out", not as twelve separate features.
4. **Say who has to act.** Every state says whether it fixes itself or needs the user. Only the second kind
   gets the "needs you" colour.
5. **Looking is free of guilt.** While the user is in MiniBot the bot waits, because Tibia is not in front. That is
   normal. It is stated once, calmly, and never as a warning.
6. **Nothing half-typed reaches the bot.** A value counts when it is finished (Enter or leaving the field).
7. **Undo instead of "Are you sure?".** Ask first only when an action would end the session or make the bot
   start its flow again.
8. **Only what changed moves.**

---

## 2. How it fits together

### 2.1 Four kinds of things

| Thing | Answers | Examples | Changes take effect |
|---|---|---|---|
| **Flow** | *When* does the bot do what? | phases, rules, what is paused, which spell is cast | on Apply (quick choices: at once) |
| **Activities** | *How* is it done, and is it allowed at all? | switch, hotkey, mana cost, food timer, messages | at once |
| **Guards** | What is never paused? | danger logout, reconnect, focus, chat draft, pop-ups | at once (the two that have a switch) |
| **Screen setup** | *Where* is it on the game window? | mana area, digits, container roles | at once |

They depend on each other in one direction: a phase uses activities, an activity needs parts of the screen setup.
The interface uses this chain to explain gaps: "Low soul casts the Alternate spell. The Alternate spell has
no hotkey." with a link to the exact field.

"Capability" is our word. In the interface the word is **activity**, and for the protective ones **guard**.

### 2.2 One place for each fact

| Fact | Lives in | Why there |
|---|---|---|
| Which spell a phase casts | Flow | it depends on the phase |
| A spell's hotkey, its mana cost or interval, whether it makes a rune | Activities > Runes | it is the same spell in every phase |
| The soul at which resting starts and ends | Flow (two rules) | it decides when to move on |
| Soul per rune | Flow: it *is* the number in "soul is below 5 → Low soul" | two numbers for one fact would drift apart |
| What ring and boots do in a phase | Flow | it depends on the phase |
| Ring hotkeys, minutes without a rune | Activities > Ring | how, not when |
| Use spare boots first | Activities > Soft boots | how |
| What to do when no boots are left | Flow (the rule's target) | when |
| Session length | Flow (one rule from any phase) | when |
| Train in bed, put the Mac to sleep | Activities > Session end; shared by every ending | how to end |
| Restock now or not | the switch of Activities > Restocking; the flow says when | allowed at all |

**Spells are defined once [needs bot work].** Today every phase holds its own copy of hotkey and mana cost, so
the alternate spell exists three times in the usual flow. In the new model there is a short list of named
spells: "Rune spell", "Alternate spell", and any the user adds. A phase picks one by name. Changing F7 to F8 is
one edit, and it applies at once because it is an activity setting.

### 2.3 One flow, with quick choices as handles on it

There is always exactly one flow in use. "From settings" and "Custom" disappear.

A **quick choice** is a simple control tied to one known place in the flow. It reads its value from the
flow and writes it back there. It stores nothing itself. So the diagram and the quick choice can never
disagree: they are two views of the same number.

To find its place, the usual flow's phases and rules carry a fixed, invisible mark ("this is the rule that
starts resting"). The mark survives renaming, moving and reordering. Deleting the phase or rule removes it.
**[needs bot work: rules need a permanent id, and phases and rules a mark for what they are]**

The quick choices and their places:

| Group | Quick choice (exact wording) | Control | Place in the flow |
|---|---|---|---|
| **Low soul** | "Rest when soul is below" | switch + number | rule Making runes → Low soul, on/off and its number |
| | "Meanwhile" : "Cast the alternate spell" / "Just wait" / "Stop making runes" | select | Low soul phase: spell; for "Stop" see below |
| | "Take off" : "Ring", "Soft boots" | two checkboxes | Low soul phase: ring and boots |
| | "Back to runes at" ... "soul" | number | rule Low soul → Making runes |
| **Out of blank runes** | "Restock" | switch | the Restocking activity's switch |
| | "If that fails, look again every" ... "min" | number | rule Out of blanks → Restocking |
| **Out of soft boots** | "Then" : "Wind down first" / "End the session at once" | select | target of the rule Any phase → Winding down or End |
| **Session end** | "End after" ... "min" | switch + number | rule Any phase → End of session, on/off and its number |
| | "Before ending, wait for" ... "soul" | number | rules Winding down → End and Out of blanks → End |
| | "Train in bed", "Put the Mac to sleep" | two switches | Activities > Session end |

"Stop making runes" sets the Low soul phase to: no spell, runes and ring paused, "also turn their switches off",
and turns the way back off. Helper text: "Runes and Ring are switched off and stay off until you turn them
on again. The session keeps running." When the user turns Runes on again, the flow must go back to its start phase;
otherwise the bot would stay in Low soul for good. Today this works only because the flow is rebuilt from the
settings. **[needs bot work]**

Turning "Rest when soul is below" off also clears "Only cast while soul can be read" in Making runes, so soul need not be
set up at all. Turning it on sets it again.

### 2.4 When the flow goes beyond a quick choice

A quick choice is always in one of four states. The check runs per quick choice, so changing one part of
the flow never disables the others.

| State | When | What the user sees |
|---|---|---|
| **In step** | the place exists and has the simple form | the normal control, with the live value |
| **Two values** | one quick choice covers two rules that now differ | the field is empty with placeholder "200 and 150"; below it: "Winding down uses 200, Out of blanks 150. Typing a number sets both." |
| **Set in your flow** | the place exists but says more than the control can, for example a second condition was added | no control. The rule in words: "Rests when soul is below 5 and minutes in this phase is at least 10", the tag "Set in your flow", and the buttons "Open in flow" and "Make simple again" |
| **Not in your flow** | the phase or rule was deleted | "Your flow has no Low soul phase." and the button "Add it back" |

"Make simple again" and "Add it back" first show the change in words ("Removes the condition 'minutes in this
phase at least 10'.") with the buttons "Change" and "Cancel". Both can be undone.

Nothing is ever overwritten because a quick choice exists. The user's flow always stays as they made it.

### 2.5 What takes effect when

Two sentences, shown as helper text where they matter:

- **"Quick choices and activity settings take effect at once."**
- **"Flow edits wait until you press Apply."**

Why the difference: a quick choice is one finished change that cannot leave the flow broken. Shaping a flow
takes many steps that are broken in between.

While a session runs there can therefore be two versions: the flow **in use** and **your edits**. The details:

- A quick choice writes to both, so it is never lost when the edits are applied later. **[needs bot work]**
- Quick choices show the value in use. If the edits hold another value for the same place, a line below says: "Your
  edits that are not applied set this to 120." If that place was deleted in the edits, the quick choice only
  changes the flow in use and says: "Your edits that are not applied remove this."
- In the flow editor, a number that also is a quick choice carries the small note "Also a quick choice". Edited there, it
  waits for Apply like everything else in the editor.
- When no session runs there is only one version, without Apply. If it has problems, Start is blocked.

A quick choice or rule number that would end the session right now asks first. See "Ends now?" in 4.2.

### 2.6 Four ways for something not to run

These are easy to confuse, so each has its own word everywhere:

| Word | Set by | Means |
|---|---|---|
| **Off** | the activity's switch | does not run in any phase |
| **Paused in this phase** | the phase | runs again in the next phase that allows it |
| **Rule off** | the rule's own switch **[needs bot work]** | the rule is kept, but not checked |
| **Skipped** | worked out by the app | a rule or phase that cannot happen because an activity is off: "Skipped: Restocking is off" |

Skipping replaces today's behaviour, where a custom flow that mentions restocking cannot start while Restocking is
off. **[needs bot work]** The exact rules:

- Restocking off: skip rules that lead to a phase with the job "Restock runes", and rules that test blank runes, finished
  runes or free capacity (they are only counted while Restocking is on).
- Soft boots off: skip rules that test "boots worn out" or "out of soft boots".
- Runes off: nothing is skipped. Phases run, but cast nothing.
- A phase that only skipped or switched-off rules lead to is shown as "Not used now" and is **not** a problem. A phase no rule
  leads to at all is still a problem.
- If Restocking is turned off while the bot is restocking, the job counts as failed, as today.

So "turn on what I want today" never requires editing the flow.

### 2.7 Saved flows

There is one flow in use. Copies can be kept beside it under a name ("Runes", "Fishing day"). Loading a copy replaces the
flow in use; undo brings the old one back. **[needs bot work]** This replaces "switching back keeps the custom
flow for later".

**First start after the update:** the flow that would run today becomes the flow in use. If the user was on Custom, the flow the old
settings describe is kept as the saved copy "Usual flow (old settings)". If they were on settings, an existing custom
flow is kept as "Custom flow". **[needs bot work]**

---

## 3. Pages and navigation

### 3.1 The pages

| Page | Why it exists | Moments it serves |
|---|---|---|
| **Now** | one place that answers "is it working?" It is also where a session starts and where its result appears | 1 glance, 2 something is wrong, 3 start, 4 come back |
| **Flow** | see and shape the routine; quick choices | 5 tune, 6 shape |
| **Activities** | switches, hotkeys, timers and messages; guards | 5 tune, 3 start |
| **Screen** | teach the bot where things are | 7 calibrate |
| **History** | past sessions, incidents and the log | 4 come back, 2 something is wrong |

Five pages. Start is not a separate page: before a session Now shows the start panel, after a session the
result. The user never has to think about where to look.

There is no general "Settings" page. Everything that would be in it belongs to one of the five.

Addresses, so links, back button and reload work: now · flow (with the selected phase or rule and the view) ·
activities/one activity · screen/one area · history · history/one session · history/incident/one incident.

### 3.2 Always visible

1. **Session bar**, at the top of every page: state, phase, elapsed time, reason, guards, Start or Stop.
2. **Track line**, 3 points high, directly under the session bar: the session's phases over time (see 7, Session track).
   Only while a session runs. It is the quiet, wordless form of "how far along".
3. **Navigation.**

### 3.3 Layout by width

| Name | Width | Navigation | Side panels |
|---|---|---|---|
| **Narrow** | below 760 | bar at the bottom, 5 items, icon and word, 56 high | open as a full page with "Back" |
| **Medium** | 760 to 1199 | rail on the left, 72 wide, icon above word | slide over the content from the right |
| **Wide** | 1200 and up | the same rail | stand beside the content, 380 wide |

The smallest supported width is 400. Nothing scrolls sideways except the flow diagram and the calibration picture.
On wide windows content does not stretch beyond 1600, except the Flow and Screen pages, which use everything.

Navigation items: "Now", "Flow", "Activities", "Screen", "History". A small count sits on an item when there is something
to do there: Flow (problems), Activities (activities that are on and need setup), Screen (areas in use that are
missing), History (incidents not looked at yet). A count always has a text for screen readers: "3 new incidents".

### 3.4 The session bar

Left to right at wide: **state** (icon, word) · **phase and reason** · **elapsed** · space · **guards** · **main button**.

| State | Text | Main button |
|---|---|---|
| Not running | "Not running" and, if something blocks: "2 things to fix before you can start" | "Start" |
| Starting | "Starting in 4" · "Switch to Tibia now" | "Stop" |
| Working | "Working" · "Making runes" · "1 h 36 min of 4 h" | "Stop" |
| Waiting, Tibia not in front | "Waiting" · "Goes on when Tibia is in front" | "Switch to Tibia" and "Stop" |
| Waiting, other reason | "Waiting" · the reason, see 8.3 | "Stop" |
| Logged out | "Logged out" · "Server save. Back in at 10:15" | "Stop" |
| Needs you | "Needs you" · "The game refused the cast 3 times" | "Stop" |
| Ended | "Ended" · "Out of soft boots, 11:37" | "Start" |
| No answer | "No answer" · "Nothing heard from the bot for 8 s" | "Stop" |

- **Stop** acts at once, without a question, on every page, also during the countdown. It is never in a menu, never
  disabled and never moves when the state changes: it keeps the right-most place. Tooltip: "Stops the bot. Your character
  stays logged in. Cmd ." After pressing Stop the page shows the ended state with "You stopped it. Your character is still
  logged in."
- **Start** opens the countdown if nothing blocks; otherwise it goes to Now and puts focus on the first item to fix. It is never disabled, so it always explains itself.
- **Switch to Tibia** brings the running game to the front. **[needs bot work]** It must only activate the running
  game. It must never launch or reopen the app, because that restarts the client and drops the session.
- **Guards**: one shield icon. Both switched guards on: quiet, tooltip "Danger logout and Reconnect are on". Danger logout off:
  shield with a line through it and the words "Danger logout off". Clicking opens a small list of all five guards with their
  state.
- Elapsed shows minutes, not seconds. With a limit: "1 h 36 min of 4 h". Without: "1 h 36 min".

At narrow the bar has two lines, 72 high in total. First line: state and main button. Second line: phase · elapsed, or
the reason when it is not "Working". "Switch to Tibia" moves into the Now page.

The window title follows the state, so a glance at the window list is enough: "Working · Making runes · MiniBot",
"Needs you · The game refused the cast · MiniBot".

### 3.5 Search (Cmd K)

A box that finds any setting, phase, rule, area or page by name and opens it with the field focused: "food" → "Food: eat
every". It also offers "Start", "Stop" and "Switch to Tibia". This is the fastest way to change a number mid-session. It lists
synonyms (boots: "soft boots", "shoes"; log out: "session end").

### 3.6 Keys that work everywhere

| Keys | Action |
|---|---|
| Cmd . | Stop |
| Cmd Shift Enter | Start |
| Cmd K | Search |
| G then N, F, A, S, H | go to Now, Flow, Activities, Screen, History (only when no field has the focus) |
| ? | list of keys |
| Esc | close the top panel, or clear the selection |

These work only while MiniBot has the focus. A Stop key that works while Tibia is in front is open question 1.

---

## 4. Pages in detail

### 4.1 Now, while a session runs

**Purpose:** answer "is it working, what is it doing, how far along, will it need me soon?" in two seconds.

In order of importance:

1. Problem panel (only when the state is "Needs you")
2. Phase panel: the phase, why, and what it does right now
3. Ways out, with live progress
4. Session track
5. Readings
6. Activities
7. What happened

**Wide and medium from 1000** (two columns, 62 / 38):

```
+--------------------------------------------------------------------------------------------------+
| (o) Working   Making runes   1 h 36 min of 4 h                               [shield]   [ Stop ] |
+======|==============track line, 3 points high=================|==================================+
|Now   | Making runes                                         | READINGS                           |
|      | for 26 min · soul recovered                          | Soul 44        Blank runes 12      |
|Flow  |                                                      | Capacity 412   Finished runes 144  |
|      | Rune spell  F5                                       |                                    |
|Activ.| Mana 642 / 985  [=========|-----]                    | ACTIVITIES                         |
|      | Last cast 31 s ago · confirmed                       | Runes        cast at 985 mana      |
|Screen|------------------------------------------------------| Ring         on since 14:15        |
|      | WAYS OUT                                             | Soft boots   on, spare pair left   |
|Hist. | any 1  Out of soft boots   not yet    > Winding down | Food         eats in 1 min 50 s    |
|      | any 2  Session min 96 of 240 [==---]  > End of session| Turns        in 3 min              |
|      | 1      Soul 44, below 5               > Low soul     | Text         in 9 min              |
|      | 2      Blank runes 12, below 1        > Restocking   | Restocking   when blanks run out   |
|      |------------------------------------------------------| 2 off                              |
|      | SESSION TRACK  13:05 ..... 14:41 ..... 17:05         |                                    |
|      | [======|==|----|======^             ]                |                                    |
|      |------------------------------------------------------|                                    |
|      | WHAT HAPPENED                                        |                                    |
|      | 14:15  Low soul > Making runes: soul recovered       |                                    |
+--------------------------------------------------------------------------------------------------+
```

**Narrow (420):** one column in this order: problem panel · phase panel · ways out · session track · readings (two per row)
· activities · what happened (last 5, then "All of this session"). At 420 x 900 the phase panel, ways out and track are
visible without scrolling. This is the layout for beside the game.

**Phase panel**

- Phase name, large. Below it: "for 26 min · soul recovered". The reason is the one the bot gives. In the first phase of a
  session: "since the start".
- The spell line: spell name, hotkey, then
  - cast on mana: a bar with a mark at the cost, "Mana 642 / 985". When mana is above the cost: "Mana 1,680, ready".
  - cast on a timer: "Next cast in 3 s".
  - no spell: "No spell in this phase".
- The last cast: "Last cast 31 s ago · confirmed" / "Cast 2 s ago · checking that mana drops" / "The game refused the last
  cast. Next try in 2 min" with "Try now".
- If the phase pauses something: "Paused in this phase: Fishing, Tab switching, Turns, Text".
- If a job runs: "Restocking: moving finished runes to the deposit", the bot's own line of status.
- If a minimum stay is running: "Stays at least 60 s, 34 s left".
- Link "Show in flow".

**Ways out** are in the order the bot checks them, any-phase rules first. Each row: position, condition with live progress,
target phase. Clicking a row opens the rule in the flow. The rows look and behave as in the flow (component Rule row, section 7).

**Waiting** keeps the whole layout in place. The session bar carries the reason. The phase panel adds one line under the phase name, with the
waiting icon: "Nothing is cast or eaten now. Danger logout, session time and reading go on." with "Switch to Tibia". No other
change, because this is what the user sees nearly every time they click into MiniBot.

**What happened** lists signal only: phase changes, incidents, refusals, logouts and logins, ring and boots changes, edits
made by the user. Newest first, time and one sentence. Incidents carry their icon and open the incident. Link: "Full log" → History,
this session, tab Log. **[needs bot work: mark each log line as signal or routine; the prototype uses
hand-written lines]**

**Activities** here is a short list: name, status line, switch. Order: those that need the user, those that run, those paused in this phase,
then off ones folded into "5 off". Clicking a name opens it in Activities.

### 4.2 Now, before a session (start panel)

**Purpose:** show that everything is ready, set today's choices, start.

Content in order:

1. **Headline and Start**
   - Ready: "Ready to start" · button "Start" · "You have 5 seconds to switch to Tibia."
   - Blocked: "2 things to fix before you can start" · "Start" stays visible; pressing it puts the focus on the first thing to fix.
2. **Checks** (component Check list), see below. Passed checks fold into one line: "Flow, game window, 7 areas: all fine".
3. **Today**: the quick choices of the flow, all groups open, and the switches of the side activities (Food, Ring, Soft boots,
   Fishing, Tab switching, Turns, Text) and guards (Danger logout, Reconnect). Each switch row shows its one-line summary: "Food · F9, then F10 · every 4 to 5 min".
4. **Last session** in one line: "Yesterday 20:10, 2 h 12 min, 375 runes. You stopped it." → History.

Wide: headline and checks in the left column, Today in the right column. Narrow: headline, checks, Today, last session; Start is also in the
session bar.

**The checks.** They run by themselves when Now opens without a session and when the window gets the focus, at most once every 10 s, and on
"Check again". They only read the screen. **[needs bot work: one call that reads every area in use while no session runs]**

| Check | Passed | Blocks Start | Only a note |
|---|---|---|---|
| macOS permissions | "MiniBot may see the screen and press keys" | "macOS does not let MiniBot see the screen." / "...press keys." · "Open System Settings" | |
| Game window | "Tibia found, 1728 x 1084" | "Tibia is not open." | "You are not logged in." With Reconnect on: "The bot logs in by itself." Off: "Log in before you start." |
| Window size | "Known window size" | "New window size. 7 areas need selecting." · "Set up this size" | |
| Flow | "Flow has no problems" | "Your flow has 2 problems." · "Show them" | skipped rules: "Restocking is off, so 2 phases are not used." |
| Readings the flow uses | "Read just now: mana 1,240, soul 100" | "Select the soul area." / "Teach the soul digits: 4 and 7 are missing." | "Soul can't be read right now. Is something covering it?" |
| Spells the flow casts | "Hotkeys set" | "The Alternate spell has no hotkey." | |
| Containers (Restocking on) | "Work bag, deposit and supply found" | | "The work bag is not in sight. Open it, or restocking can't start." |
| Danger logout on, no battle list area | | "Danger logout is on but can't work yet: select the battle list." · "Select" / "Turn off" | |
| Other activities on, not set up | | | "Starts without Ring: the empty slot picture is missing." · "Set up" |
| Reconnect on, no password in Keychain | | | "Reconnect can't log in: no password in the Keychain." |

Why Danger logout blocks: it is the one case where the user believes to be protected and is not. Every other missing activity
only means less gets done.

**Countdown.** Pressing Start replaces the headline with a large number and "Switch to Tibia. The bot starts in 4." The main button
is "Stop". If Tibia is not in front when it reaches 0, the session starts in the state Waiting. Text: "Started. Waiting for Tibia to be in front."

**First use.** If nothing is calibrated the checks would be a long list of failures. Instead show one panel: "MiniBot doesn't know your game window
yet. Teach it where mana and soul are, then it can start." · "Set up the screen".

**"Ends now?"** When a changed number would make a rule to an ending true at this moment, or within a minute, the field keeps the old value and shows below it: "The session
has run 96 min. With 60 it ends now and logs you out." · "End now" · "Keep 240". The same applies to turning on the session end switch.
It applies to quick choices and, in the flow editor, to the Apply button.

### 4.3 Now, after a session (result)

**Purpose:** what happened while I was away, and why did it stop?

1. **Why it ended**, as the headline: "Out of soft boots, and soul is back at 200" · "Ended 11:37, after 3 h 17 min". A second line says where the character is:
   "Logged out." / "Your character is still logged in." / "The logout did not work. Your character may still be in the game." (this one is "Needs you").
2. **Numbers:** runes made, casts, mana spent, time per phase. **[needs bot work]**
3. **Session track**, full width.
4. **Incidents** of this session, oldest first, each with a thumbnail.
5. Buttons: "Start again" and "Done". "Done" brings the start panel back. Both leave the session in History.

Danger logout uses the same page with the headline "Danger logout" · "Someone appeared in the battle list at 14:22. You were logged out within a
second." and the incident's screenshot in large.

If the bot crashed: "The bot stopped unexpectedly at 03:12" · "Your character may still be logged in." · "Show the report".

### 4.4 Now, when something is wrong (problem panel)

The panel stands above the phase panel and stays until the problem is gone or the user does something about it. It has four parts, always in this order:

1. **What:** "The game refused the cast 3 times"
2. **Since:** "22:17, 5 min ago"
3. **Will it fix itself?** "Tries again in 2 min 27 s" with "Try now", or "The bot can't fix this."
4. **What to check:** up to three points with live readings next to them, the suspicious one first and marked:
   "Free capacity is 3. New runes may not fit." · "Blank runes: 23, fine" · "Rune spell hotkey: F5"

Plus links: "Screenshot and details" → the incident.

With several problems: the newest one that needs the user is open, the others are one line each below it. The full text for every
incident kind is in 8.4.

### 4.5 Flow

**Purpose:** see the routine, follow it live, change it.

On the page, in order: toolbar · problems (if any) · the flow (diagram or list) · side panel (quick choices, or the selected phase or rule).

Toolbar, left to right:

- "Diagram" / "List" (toggle; not at narrow, where it is always the list)
- "Add phase"
- "Undo", "Redo" (icons with tooltip naming the step: "Undo: delete Low soul")
- while running: "Go to current phase"
- space
- "Saved flows" (menu): "Save a copy…", the copies, "Start over from the usual flow"
- "2 problems" when there are any
- with edits that are not applied: the Edits bar, see 5.7

Side panel with nothing selected: title "Quick choices", the groups from 2.3, and at the bottom the helper text "These take effect at once." With
a selection: the phase or rule panel. Esc or the close button returns to the quick choices.

Narrow: top to bottom: toolbar (only "Add phase", undo, menu) · problems · a closed section "Quick choices" · the list. Selecting opens a full page.

States:

| State | What is different |
|---|---|
| Not running | no live marks; edits are simply saved. Text in the toolbar: "Saved" |
| Countdown | as running; the first phase is marked "Starts here" |
| Running / waiting | current phase marked, live progress on its ways out; waiting puts the waiting icon on the current phase |
| Running, with edits | Edits bar; switch "Your edits" / "In use" |
| Problems | list of problems; marks on the phases and rules concerned |
| Ended | no live marks; for the last session, time per phase stays visible until the next start |
| Empty | cannot happen: the first phase cannot be deleted. With one phase only: "A flow needs a way to end. Add a phase, or start over from the usual flow." |

Details in section 5.

### 4.6 Activities

**Purpose:** switch things on and off and say how they are done.

Wide: list on the left (420), the selected activity on the right. Medium: the same with a 320 list. Narrow: the list; tapping a row opens the activity as a full
page. The list never reorders itself, so each row stays where the user expects it.

List groups and rows:

- **Guards:** Danger logout · Reconnect · Always on (Focus, Chat draft, Pop-ups; one row, no switch)
- **Runes:** Runes · Restocking · Food
- **Equipment:** Ring · Soft boots
- **Now and then:** Fishing · Tab switching · Turns · Text
- **Ending:** Session end

Row: name, status line, switch. The whole row opens the activity, the switch only switches.

Every activity page has the same order: name, switch, **status** (icon, word, one line, time of the last action, "Try now" where possible) · **settings** ·
**on the screen** (what it needs, each with a thumbnail, state and "Change") · **in your flow** (sentences and, where they exist, its quick choices).

| Activity | Settings (exact labels) | On the screen | In your flow |
|---|---|---|---|
| **Danger logout** | none. Text: "If a player or creature shows up in the battle list, the bot logs you out within a second and stops. No phase can pause this." | battle list | "Always watching, in every phase" |
| **Reconnect** | none. "Logs out at 09:55 and back in at 10:15 for the server save (Berlin time). After any other disconnect it logs back in after 30 s and keeps trying." If the Mac is in another time zone, the local times are added | Keychain: "Password found in the Keychain" / "No password in the Keychain. Add it there; MiniBot never asks for it." | "Session time keeps counting while logged out" |
| **Always on** | none. "Focus: keys are only sent while Tibia is in front." "Chat draft: if you have half-typed text in the chat, anything that could send it waits." "Pop-ups: a pop-up that blocks the keys is closed with Escape when you are not using the Mac." | none | |
| **Runes** | the list of spells. Each: "Name", "Hotkey", "Cast" ("when mana reaches" + number / "every" + seconds + "up to (optional)"), "Makes a rune" | mana area and digits, soul area and digits | group Low soul; "Rune spell is cast in Making runes. Alternate spell in Low soul, Out of blanks, Winding down." |
| **Restocking** | none besides the switch. "Puts finished runes in the deposit and takes blank runes from the supply, as many as you can carry." | free capacity and digits, container roles | group Out of blank runes |
| **Food** | list of foods (hotkey, optional name **[needs bot work]**, order) · "Eat every" min "up to (optional)" · "Skip foods that have run out" | per food: count area; food digits. Only needed with "Skip foods that have run out" | phases where it is paused |
| **Ring** | "Hotkey to put a ring on" · "Hotkey to take it off (optional)" · "Stop replacing after" min "without a rune" | empty ring slot | "On while making runes in Making runes. Off in Low soul, Out of blanks, Winding down." |
| **Soft boots** | "Put on a spare pair first" | worn boots | group Out of soft boots; "Off in Low soul" |
| **Fishing** | "Rod hotkey" | water | phases where it is paused |
| **Tab switching** | "Switch every" s or min, "up to (optional)" | none | phases where it is paused |
| **Turns** | "Every" min "to" min | none | phases where it is paused |
| **Text** | "Every" min "to" min · "Messages, one per line" | none | phases where it is paused |
| **Session end** | quick choices "End after", "Before ending, wait for"; "Train in bed" (Magic); "Put the Mac to sleep" | bed | "5 rules lead to End of session" with links |

Notes:

- **Spells.** "Rune spell" and "Alternate spell" exist from the start. "Add spell" adds one. A spell in use cannot be deleted: "Used in 3 phases: Low soul,
  Out of blanks, Winding down." Each shows "Used in 3 phases".
- **Mana area.** Needed only if a phase casts a spell at a mana value or a rule tests mana. Spells on a timer work without it. The same goes for soul: the
  line "On the screen" lists only what the current flow really uses, the rest is marked "Not needed".
- **Interval units.** Food, tab switching and timer spells use seconds in the bot. Show and edit in the unit that fits, with a small unit select (s / min); the value keeps its meaning when the
  unit changes.
- **Food order.** Drag, or Option + Up/Down. First in the list is eaten first. Empty list: "No food yet. Add the hotkey of what you eat." · "Add food". With
  the count shown: "F9 · 34 left" / "F10 · can't read the count". Nothing available: status "No food left".
- **Messages.** Each line is checked by itself. A refused line keeps its place, with the reason next to it: "Line 3: 'exura' is a real spell." Valid lines stay in
  use. **[needs bot work: today one refused line rejects the whole list; until then say "None of the changes are used until line 3 is fixed."]**
- **Ring without a hotkey to take it off:** "Without this hotkey the bot drags the ring to the backpack in phases with the ring off. When runes merely stall, the ring stays on."
- **Status words for equipment.** Ring: "On since 14:15" · "Slot is empty, putting one on" · "Paused after 3 tries, again in 4 min" · "Off in Low soul". Soft boots: "On, spare pair left" · "Worn out, putting on a spare
  pair" · "Worn out, no pair left" · "Off in Low soul" · "Could not take them off. Is the backpack full?"
- **Train in bed:** "Works only if Tibia is in front when the session ends. Otherwise the bot logs out normally."
- **Put the Mac to sleep** while on: the session bar at wide shows "then sleep" after the limit, so it is never a surprise.
- **Same hotkey twice:** both fields show "F5 is also used by Ring." It is a warning, not an error.
- Turning on something not set up is allowed: the switch goes on, the status becomes "Needs setup" and names what is missing. The exception is Start (4.2).

States per activity: the eight in 8.2. Page states: no session: status shows "Ready", "Needs setup" or "Off". Running: live. No answer: the lines are dimmed with their age.

### 4.7 Screen

**Purpose:** show the bot where things are, and prove that it sees them correctly. Details in section 6.

In order: window size line · areas to fix · the list of areas · the picture.

Wide: list left (300), the picture in the middle with all areas drawn on it, the selected area's panel right (380). Medium: list and picture;
the panel slides over. Narrow: the list with thumbnails and readings; an area opens as a full page with the picture on top.

States: no game window: "Tibia is not open. Open it and log in, then come back." with the list still usable for looking. Unknown size: see 6.8. No macOS permission: as in the checks.
Running: allowed for looking, selecting and reading; tests that act on the game are disabled: "Stop the session first. This test uses your mouse." Nothing selected: the picture with all areas and "Select an area on the
left, or click one in the picture."

### 4.8 History

**Purpose:** look back.

Two tabs, "Sessions" and "Incidents".

**Sessions** [needs bot work]. A table, newest first, grouped by day. Columns at wide: Start · Length · Track (a small session track) · Runes · Incidents · Ended because. Narrow:
two lines per session: "Yesterday 20:10 · 2 h 12 min · 375 runes" and "You stopped it · 4 incidents". A running session is the first row with the tag "Running". Empty: "No
sessions yet. They appear here once you start one."

**One session:** the content of 4.3 plus two tabs, "What happened" (signal) and "Log" (everything).

**Log:** time, text. Filter by "Everything / Phases / Incidents / one activity", a search field, "Follow" (stays at the newest line; turns off when scrolling up, with the button "12 new lines"). Only the
rows in view are drawn. Buttons: "Copy", "Copy from here". Text in the fixed-width font.

**Incidents:** the newest 60 over all sessions, grouped by day: icon, time, title, phase, small screenshot, and a dot with the word "new" for those not opened yet. Filter by kind. "Mark all as seen". Text at the end: "The newest 60
are kept." Empty: "No incidents. Good." Works before the sessions exist.

**One incident** (slides over at wide and medium, full page at narrow):

- title, time, "Fixed itself after 1 min" / "Needed you" / "Still open" **[needs bot work: record when an incident is over]**
- the screenshot, click for full size
- "At that moment": phase and time in it, readings, last actions, what was waiting. Raw details folded under "All details" with "Copy as JSON" (the user also maintains the bot)
- "What it means" and "What to do", from the table in 8.4
- "Previous" and "Next" (also J and K)

---

## 5. The flow view and editor

### 5.1 Main decisions

1. **Rules are rows inside the phase they leave, not labels on lines.** Each phase card lists its ways out, numbered in the order
   the bot checks them. A line runs from the row to the target phase and carries no text. So the order is always visible and labels never overlap.
2. **"Any phase" rules are a band above the phases, without lines.** Lines from every phase would hide everything else. The band also sits where
   it is checked: first.
3. **The app does the layout.** Phases cannot be dragged around. A flow has no saved positions, and tidy-by-itself is worth more here than freedom. The only thing the user
   orders is rules, because only that has a meaning.
4. **Diagram and list are the same components** in two arrangements. The list is not a lesser version: everything can be edited in it, and it is the
   only view at narrow width.
5. **Editing happens in the side panel, not on the card.** Cards stay small and the same size whether looked at or edited. Exceptions on the card itself: select, add a rule,
   reorder.
6. **No separate edit mode.** The page can always be edited. While a session runs the Edits bar makes clear what is in use.

### 5.2 The diagram

```
+-- FROM ANY PHASE, CHECKED FIRST ------------------------------------------------------------+
|  1  out of soft boots   not yet         > Winding down     2  session 96/240 [==--]  > End  |
+---------------------------------------------------------------------------------------------+

+- Making runes ------- NOW -+      +- Low soul ---------------+
| > start        for 26 min  |      | 24 min · 1 time          |
| Rune spell at 985 mana     |      | Alternate spell          |
| ring while runes · boots   |      | ring off · boots off     |
|----------------------------|      |--------------------------|
| 1 soul  44, below 5       o------>| 1 soul at least 100     o---> (back to Making runes)
| 2 blank runes 12, below 1 o--+    +--------------------------+
| + rule                     | |    +- Restocking -------------+      +- Out of blanks ---------+
+----------------------------+ +--->| restocks · pauses 4      |      | Alternate spell         |
                                    |--------------------------|      | ring off · boots on     |
+- Winding down -------------+      | 1 restocked             o|      |-------------------------|
| reached from any phase     |      | 2 restocking failed     o------>| 1 blank runes at least 1|
| Alternate spell · ring off |      +--------------------------+      | 2 15 min in this phase  |
| 1 soul at least 200       o---                                      | 3 soul at least 200     o---> [End of session]
| 2 soul can't be read 10min o---                                     | 4 soul can't be read ...o---> [End of session]
+----------------------------+                                        +-------------------------+
```

**Phase card.** 288 wide, height by content. Top to bottom:

- name; tags: "Starts here", "Now", "Not used now"; a problem icon with the count
- what it does, in at most two lines, in words: "Rune spell at 985 mana" / "Ring while making runes · boots on" / "Pauses fishing, tabs, turns, text"
- ways out as rows, each with its number, condition and a connection point on the side facing its target
- "+ rule", visible when the card is selected or hovered, and always reachable by keyboard

An ending is a smaller card with a double border and the stop icon: "End of session" · "Logs out · trains in bed". It has no rows.

**The line of a rule** starts at its row, left or right, whichever side faces the target, and ends at the target card's nearest side. So lines back to an earlier phase do not loop around the
cards. Lines have soft corners and an arrow head.

**Any-phase band.** A fixed row over the diagram, outside of pan and zoom. Title "From any phase, checked first". Same rule rows with their own numbers (shown as "any 1", "any 2" elsewhere). Hovering or selecting one marks its target
card. A phase entered only this way shows "Reached from any phase". More than three rules: the band shows three and "2 more"; it opens to full height. "+ rule" at its end.

### 5.3 Layout rules

- Columns from left to right by the fewest rules needed to get there from the start phase. The start phase is top left.
- Phases reached only from any phase go to the first column, below the start phase. Endings always go to the last column.
- Within a column, phases keep the flow's phase order. New phases go before the endings. Order has no effect on the bot, so there is no control for it.
- Unused phases ("Not used now") keep their place. A phase nothing leads to goes to the bottom of the second column.
- 96 between columns, 32 between cards.
- Switched-off and skipped rules count for the layout, so turning something off does not move the cards.
- Use a layout library for layered graphs (ELK or Dagre) with fixed sides for the connection points. After an edit, cards glide to their new place in 150 ms.

### 5.4 Readable with 10 phases and 20 rules

- **Quiet lines, loud focus.** Lines are dim by default. The ways out of the current phase and everything connected to the selection are at full strength. With a selection, all unrelated
  cards drop to 45% strength.
- **Hover** on a row marks its line and target. Hover on a card marks all lines in and out.
- **Three levels by zoom.** From 80%: full cards. 50 to 79%: name, tags, what it casts, and only the row numbers with targets. Below 50%: name, state and lines. Text never gets smaller than 11 points on
  screen: at the low levels the name is drawn larger on the card.
- Opening the page fits the whole flow, but not below 60%; a larger flow starts with the current phase (or the start phase) in view.
- Controls in the lower left corner: zoom out, percent, zoom in, "Fit". No mini map: with 10 cards it costs more space than it helps.
- Scroll pans, pinch or Cmd-scroll zooms, dragging the background pans.
- **Search** (Cmd K) jumps to a phase or rule.
- If that still is too much, the list is one click away. The choice is remembered.

### 5.5 Live view

Only while a session runs, and only on the flow in use.

| What | How |
|---|---|
| Current phase | border in the working colour, tag "Now", "for 26 min". While waiting: the tag is "Now, waiting" with the waiting icon and colour |
| Why it was entered | line on the card: "soul recovered"; the line that led here is drawn at half strength |
| Ways out with live progress | in the rows of the current phase and the any-phase band. All other rows show only the rule |
| Numbers "at least" | "soul 44 of 100" with a bar |
| Numbers "below" | "soul 44, below 5", no bar: a bar that fills towards something bad would mislead |
| Yes / no | "not yet" / "yes" |
| Lasting "for N" | while it holds: "can't be read for 3 of 10 min" with a bar. While not: no bar |
| Several conditions | each on its own line, a tick in front of those that hold. The row's own bar is left out |
| A number that can't be read | "soul can't be read" with the crossed eye; no bar |
| A number not read in this phase | does not happen for ways out: the bot reads what the phase's rules need. Just after entering a phase: "reading…" |
| Minimum stay | under the phase name "stays 34 s more". Rows that hold but have to wait: "waits for the minimum stay". Rules that lead to an ending do not wait |
| Time spent | on every visited phase: "71 min · 3 times" **[needs bot work]** |

The bot today sends each way out as one finished text. The table needs per condition: sensor, test, value, reading, holds or not, seconds held. **[needs bot work]**

When the phase changes: the mark moves at once, the new card's border flashes once for 400 ms. The view does not move by itself, unless "Follow" is on (icon button next to "Go to current phase", off by default).

### 5.6 Editing

**Select:** click a card, a row or a line. The panel shows it; the address changes, so a link can point to a rule.

#### The phase panel

Title: the phase name as an editable field. Then, in this order:

1. **Kind:** "Runs" / "Ends the session". Switching to an ending drops what the phase did and its ways out. The undo message says so: "Now an ending. 2 rules and its settings were removed. Undo". The start phase cannot be an
   ending: "The session starts here, so it can't end here."
2. **Cast:** "Nothing" / the spells by name / "New spell…". Below the choice, a summary: "F5 at 985 mana · makes a rune · used in 1 phase" with "Edit spell". This opens the spell in a small panel with the note "Changes this spell
   in every phase that uses it, at once."
   - Checkbox "Only cast while soul can be read".
3. **Wear:**
   - Ring: "On while making runes" / "Always on" / "Off" / "Leave it alone". The last one is the bot's "pause ring": it neither puts a ring on nor takes it off. One control, because "off" and "paused" side by side is confusing.
   - Soft boots: "On" / "Off, to save them".
4. **Runs in this phase:** a row with a checkbox for each of Runes, Food, Fishing, Tab switching, Turns, Text. Ticked means it runs, unticked means paused. The bot stores the paused ones; the
   interface asks the positive question because "what happens in this phase?" is what the user thinks about. Each row has the menu entry "Only in this phase", which pauses it in all other phases. Activities that are switched off are marked "off everywhere".
   - If any is unticked: checkbox "Also switch them off until I turn them on again".
5. **Do a job:** "None" / "Restock runes". With a job, a hint if a way out is missing: "Add a rule for 'restocked' and one for 'restocking failed', or the bot stays here."
6. **Stay at least** ... s. Helper: "Stops quick back and forth. Rules that end the session don't wait for it."
7. **Ways out:** the rule rows, sortable, "Add rule".
8. **Ways in:** links, read only: "Making runes, rule 1", "Any phase, rule 1".
9. Footer: "Start here" (makes it the first phase), "Duplicate", "Delete".

5 and 6 are folded under "More" when they hold their usual values.

An ending's panel shows only the name, the kind, "What happens at the end": "Logs out", "Train in bed", "Put the Mac to sleep", with the note "The same for every ending", and ways in.

#### The rule panel

Reads like a sentence, because that is what a rule is:

> Making runes, rule 1 of 2
> **When** [soul] [is below] [5] for [ ] s
> **+ and**
> **go to** [Low soul]

- **Number:** one condition per line: what (Select with the 12 sensors, grouped "Readings", "Time", "Boots", "Restocking"), test, value, and "for at least" ... "s or min" (optional).
- **Tests by kind:** numbers "is below", "is at least"; numbers read from the screen also "can't be read" (no value field); yes/no "yes", "no".
- **Sensor wording:** "soul", "mana", "free capacity", "blank runes", "finished runes", "session minutes", "minutes in this phase", "minutes since a rune", "boots worn out", "out of soft boots", "restocked", "restocking failed".
- Below the value, the current reading if there is one: "Now 44". For a reading that only exists with Restocking or Soft boots on, a note if it is off.
- **"+ and"** adds a condition. Helper: "All must hold. For 'or', add a second rule." with the link "Duplicate this rule".
- **Go to:** all phases except the rule's own; last entry "New phase…", which creates the phase and opens it.
- **From:** shown as text; a menu "Move to" puts the rule under another phase or any phase, at the end of its list.
- **Rule on / off** switch **[needs bot work]**.
- **"Keep a report when this happens"**: writes an incident with a screenshot. On by default for rules to an ending. **[needs bot work: today only built-in rules can do this, and editing one removes it]**
- Footer: "Duplicate", "Delete".
- Both numbers "below 5" and "for 600 s" follow the normal number field rules.

#### Adding

- **Add phase** opens a small menu: "Empty phase", "Fishing", "Resting", "Ending". "Fishing": casts nothing, ring and boots off, fishing runs only in this phase. "Resting": the alternate spell, ring and boots off. They are ordinary
  phases with some fields filled in; nothing else is special about them. A new phase is selected with its name ready to type over. It has no rules, so the problem "Nothing leads to Fishing" shows immediately, with the button "Add a rule to it".
- **Add rule** under a phase: a new rule at the end of the list, with soul, is below, empty value, and the target not chosen. The focus is on the sensor. **[needs bot work: a draft rule may have an empty target; today the first phase is filled in]**
- **By pulling a line:** from a card's "+ rule" point to another card. The rule is created with that target and opens for its condition.

#### Deleting

Delete key or button, no question. A message stays 10 s: "Deleted Low soul and 2 rules. Undo". Deleting a rule: "Deleted rule 2 of Making runes. Undo". The start phase's Delete is disabled: "The session starts here. Make another phase the start
first."

#### Reordering rules

Drag a row by its number, in the card, the panel or the list. By keyboard: Option + Up/Down on a selected rule. Menu: "Check earlier", "Check later". The numbers change at once. Rules cannot be dragged to another phase
(use "Move to"), so a slip of the hand cannot change what a rule means.

**Undo** covers all flow edits, 100 steps, including quick choices, Make simple again, loading a copy and Discard edits. Typing in one field is one step. Cmd Z in a text field first undoes the typing. The tooltip names the step. Undoing a quick
choice takes effect at once, like making it did. **Redo [needs bot work]**.

### 5.7 Edits while a session runs

As soon as the edits differ from the flow in use, the **Edits bar** appears below the toolbar. It is a plain strip, not a warning:

> "3 edits, not in use yet" · [See what changes] [Discard] **[Apply]** · Show: (Your edits | In use)

- The diagram shows **your edits** by default. The current phase and live progress are still shown for phases and rules that are the same in both. Changed items carry a small dot and the word "edited"; new ones "new". Switch to "In use" to see the running flow,
  read only, with deleted phases too. Editing is not possible there: "This is the flow in use. Switch to Your edits to change it."
- **See what changes** lists every difference in words: "New phase Fishing" · "Low soul: new rule 2, after 10 min in this phase go to Fishing" · "Fishing paused in 4 phases". Below it, what happens on Apply:
  - current phase still exists: "The bot stays in Low soul."
  - it was deleted: "The bot is in Low soul, which you deleted. It will start again at Making runes. The session time goes on." The button then reads "Apply and go to Making runes".
  - a rule to an ending would hold at once: the "Ends now?" question from 4.2.
- **Apply** (Cmd Enter) takes effect at once. The strip says "In use" for 2 s and disappears.
- With problems Apply is disabled: "Fix 2 problems first". The bot simply goes on with the flow in use.
- **Discard** makes the edits equal to the flow in use; Undo brings them back.
- If the session ends with unapplied edits, they stay. Then there is only one version again: the edits. The result page says once: "Your flow edits were not used in this session. They will be in the next one."

### 5.8 Problems

Checked after every edit. Shown in three places: a strip above the flow ("2 problems", opens the list), a mark on the phase or rule, and a line at the field concerned. Clicking a problem selects the item and puts the focus
on the field. A new problem does not steal the focus and appears after the field is left, not while typing. **[needs bot work: problems must say which phase, rule and condition they belong to; today they are texts]**

| Problem | Text | Help |
|---|---|---|
| no name | "This phase has no name." | focus on the name |
| same name twice | "Two phases are called Resting." | |
| spell without hotkey | "The Alternate spell has no hotkey." | opens the spell |
| spell without cost or interval | "Say when to cast the Alternate spell: at a mana value or every few seconds." | |
| longest time below the shortest | "The longest time must be at least 5 s." | |
| empty or wrong number | "Enter a number for soul." | focus |
| duration not a number | "Enter the seconds, or leave it empty." | |
| rule without condition | "Making runes, rule 2 has no condition." | "Add condition" |
| rule without target | "Making runes, rule 2 leads nowhere yet." | focus |
| rule to itself | "This rule leads back to its own phase." | |
| nothing leads to a phase | "Nothing leads to Fishing." | "Add a rule to it" |
| back and forth | "Making runes and Resting would switch back and forth: both rules hold when soul is between 50 and 80." | shows both rules, opens the first |
| start phase missing or an ending | "Choose the phase the session starts in." | |

Hints, which never block: "No rule leads out of this phase." (not shown when the phase switches activities off, where that is intended) · "Rule 3 never gets its turn: rule 1 always holds first." **[needs bot work]** ·
"This flow never ends by itself." · "Skipped: Restocking is off" with "Turn on".

### 5.9 The list (narrow, or by choice)

```
FROM ANY PHASE, CHECKED FIRST
 1  Out of soft boots            not yet          > Winding down
 2  Session minutes              96 of 240 [==-]  > End of session

[NOW] Making runes                        starts here · 26 min
 Rune spell at 985 mana · ring while making runes · boots on
 1  soul  44, below 5                             > Low soul
 2  blank runes  12, below 1                      > Restocking
 + rule

 Low soul
 ...
```

- Phases in flow order, each a section that folds. While running, only the current phase is open at first; when stopped all are open up to 5 phases, otherwise only the start.
- At 420 a rule row takes two lines: condition and progress, then "> Low soul". Tapping the target jumps to that phase. Tapping the row opens the rule panel as a full page.
- Reordering at narrow: a handle on the number, or the row menu.
- The sticky line at the top shows the current phase: "Now: Making runes" and jumps there.
- At wide the list uses the same side panel as the diagram.

### 5.10 Keyboard

With the focus in the flow (diagram or list):

| Keys | Action |
|---|---|
| Tab | into the any-phase band, then the phases, then out |
| arrow keys | to the next phase in that direction; inside a card up/down goes through its rules |
| right arrow on a rule | go to its target |
| Enter | open the selection in the panel, focus on the first field |
| Esc | from the panel back to the card; again: clear the selection |
| P | add phase |
| R | add a rule to the selected phase |
| Option Up / Down | check the rule earlier / later |
| Delete or Backspace | delete the selection |
| Cmd D | duplicate |
| Cmd Z, Cmd Shift Z | undo, redo |
| Cmd Enter | apply |
| 0, +, - | fit, zoom in, zoom out |
| C | go to the current phase |

Single letters work only while the flow itself has the focus, never in a field. Screen readers get the list structure in both views: a phase is a group named "Low soul, current phase", a rule reads "Rule 1: soul below 5,
goes to Low soul". The lines are decoration.

---

## 6. Calibration (the Screen page)

### 6.1 The list of areas

Grouped by kind; each row has a small live picture of the area, the name, and what the bot sees there now.

| Group | Areas | The row shows |
|---|---|---|
| **Numbers** | Mana · Soul · Free capacity · Food counts (one per food) | the reading "642" or "can't read: the digit 4 is not taught" |
| **Pictures** | Empty ring slot · Worn boots | "Looks like the empty slot" / "Looks different now" |
| **Places** | Battle list · Water · Bed | "Empty" / "Someone is in the list" · "Water found" · the point |
| **Containers** | each open container the bot finds | name and role |

Row states: "Set" · "Not selected" · "Digits missing: 4, 7" · "Not selected for this window size" · "Not needed" (the activity that uses it is off and no phase needs it). Areas in use come first in "To do": a strip at the
top: "3 things to do for what you have turned on: Soul digits, Battle list, Worn boots". Its button "Do them one by one" walks through exactly these.

Under each area's name: "Used by Runes and 4 rules", so it is clear why it matters.

### 6.2 The picture

A still of the game window, taken on opening. MiniBot can see the game even when another window covers it, so the user stays in MiniBot while
selecting. Above it: "Picture from 14:41:03" · "New picture" (key N) · zoom.

- All selected areas are drawn as thin frames with their names. The current one is bright, the others dim. Names hide below 100% zoom, except on hover.
- **Zoom:** fit, then 100, 200, 400, 800, 1600%. Cmd-scroll or pinch zooms at the pointer; + and - zoom on the selection. From 400% single pixels are sharp squares, never blurred, and from 800% a fine pixel grid appears.
- **Pan:** scroll, or hold Space and drag.
- Opening a selected area zooms so that it fills about a third of the picture's width.
- A **magnifier** follows the pointer while drawing below 400%: 120 x 120, 8 times enlarged, with a cross at the exact point. It sits away from the pointer and never over the selection.

### 6.3 Choosing an area

1. The panel says what to select, with a small example drawing: "Soul: draw a frame around the number only. Leave about 2 points of space around it."
2. The pointer is a cross. Drag a rectangle. The size shows next to it: "30 x 11".
3. On release the area is saved, the reading appears at once, and the frame gets eight handles.
4. Adjust: drag a handle or the frame, or use the keys. The reading follows each change within a moment.

| Keys | Action |
|---|---|
| arrows | move by 1 point |
| Shift arrows | move by 10 |
| Option arrows | move the right or lower edge by 1 point |
| Option Shift arrows | move the left or upper edge by 1 point |
| Cmd Z | undo the last change of the area |
| Enter | done, next step |
| Esc | stop drawing, or leave the area |

In the panel there are also four number fields, "Left", "Top", "Width", "Height", with small step buttons. At narrow width the step buttons form a cross under the picture with the switch "Move / Resize"; nothing requires precise dragging.

**The live reading** stands directly under the enlarged cut-out of the area, large: "Reads 143". It comes from a fresh picture of that area twice a second, not from the still. States: "Reads 143" · "Can't read: something touches the edge" · "Can't
read: the digit 7 is not taught" · "Nothing here". Below it: "Does it match the game?" The verdict is the user's eyes; MiniBot cannot know the truth.

Areas save as they are made. An area that does not read is saved too, its state says so. A frame smaller than 4 x 4 points is ignored.

While a session runs, the new area is used at once. The panel says so: "A session is running. The bot uses this area from now on."

### 6.4 Teaching digits

**Correction after checking the bot:** on a Retina screen (2x) the mana, soul and capacity digits are built in. This section then shows one line, "Digits are built in for this screen", and no steps. Teaching is for an ordinary (1x) screen; journeys 7 and 8 and the sample "digits missing" states apply only there.

Below the reading, for number areas. Digits are taught per kind of number (mana, soul, capacity, food), because the game uses different fonts; "Food" digits are shared by all foods.

1. **What is known:** ten boxes 0 to 9. Known ones show the taught picture of the digit, missing ones are empty with a dashed border. Text: "Still to teach: 4, 7". All ten: "All digits taught".
2. **Teach:** the captured number in large, cut into its digits, each in its own box with an input below. Known digits are filled in as a guess, the user corrects or confirms. One field is enough for typing: "What does it say?" [143]. The digits spread over
   the boxes while typing. Button "Teach" (Enter).
3. **Cutting went wrong** (two digits in one box): the number of digits typed does not fit: "I see 2 digits, you typed 3. Make the area a little wider, or wait until the number changes."
4. **Result:** "Taught 1, 4 and 3. Reads 143." plus what is still missing.
5. **Missing digits** need a number that contains them. Text: "Wait until soul shows a 7, then press New picture." Switch: "Collect them for me": the bot keeps a picture whenever it sees an unknown digit, and
   the panel shows them later: "2 numbers to name". **[needs bot work]**

A wrong digit: click its box → "Forget this digit". Undo works.

Missing digits are a note, not a block, as long as the number in front of the user reads. But Start blocks if the number can't be read because of them.

### 6.5 Picture areas

The bot needs a picture of the exact state, so first the state, then the picture. Steps in the panel:

1. "Take your ring off, so the slot is empty." / "Put the worn boots in the slot." with the live cut-out beside it
2. "Draw a frame around the slot."
3. "Keep this picture" · shows "Saved 14:41"

After that the live comparison: the kept picture and what is there now, side by side, and the verdict: "The same: the slot is empty" / "Different: something is in the slot". Help: "Now put a ring on. This should change to
'Different'." Once both have been seen, a tick appears: "Works both ways". "Keep a new picture" replaces it (undo possible).

For worn boots: "No worn boots at hand? You can do this later. Until then the bot doesn't notice worn boots."

### 6.6 Places

- **Battle list:** "Draw a frame around the list, without its title." Verdict: "Empty. The bot would stay." / "Someone is in the list. The bot would log out now." If the second appears while Danger logout is on and a session runs, selecting is done on the still
  and the new area is used only after "Use this area". This is the one exception to saving at once, because a wrong frame would log the user out.
- **Water:** "Draw a frame around the part of the game with water." Verdict: "Water found in 14 places", marked in the picture / "No water found".
- **Bed:** "Click the middle of the bed." A single point with a cross; arrow keys move it by 1 point. The bot stores a small area and uses its middle. Verdict only by the test in 6.7.

### 6.7 Containers and tests

**Containers.** "Open the bags you want to use in the game, then press Look again." The bot lists what it finds: picture, title, "20 slots", a role select: "Work bag" · "Deposit" · "Supply" · "Not used". Hovering a row marks the container in the picture. With one line per role: "Work bag: holds your blank and finished runes
while you work." "Deposit: finished runes go here." "Supply: blank runes come from here." Missing roles are named: "Still needed: a supply." One work bag; choosing a second moves the role. A known container that is not in sight: "Supply: not in sight".

**Tests.** Every area has "Test". The result stays in the panel: picture, verdict in words, time. Failing results say what to try.

| Test | Touches the game? | Verdicts |
|---|---|---|
| Read the number | no | "Reads 143." / "Can't read: ..." |
| Compare the picture | no | see 6.5 |
| Look at the battle list | no | see 6.6 |
| Find water | no | see 6.6 |
| Count blanks and finished runes | no | "12 blank runes, 144 finished runes" |
| **Move one stack** | yes | "Moved one stack from the supply to the work bag." / "Nothing moved. Is the bag full?" |
| **Open the bed dialog, then close it** | yes | "The dialog opened and was closed again." / "No dialog. Are you next to the bed?" |

Tests that touch the game have the mouse icon and the text "Uses your mouse in Tibia for about 3 s". Pressing one starts the same 5 s countdown as a session: "Switch to Tibia. The test starts in 4." with "Cancel". Not in front at 0: "Not started: Tibia was not in
front." The result waits in MiniBot. "Test all that only look" runs the others in a row.

### 6.8 Another window size or screen

Setups are kept per window size and scale and change by themselves. The line at the top of the page: "Window 1728 x 1084, Retina · 9 of 10 areas set". A menu lists the known sizes with date and number of areas; "Delete this size".

When an unknown size appears, the state depends on the moment:

- **Without a session:** Screen and Now show: "New window size: 1920 x 1055. 7 areas in use need selecting." · "Set up this size".
- **During a session:** "Needs you": "The game window changed size. The bot can't find its numbers." · "The bot can't fix this." · "Make the window 1728 x 1084 again, or set up this size." The bot keeps its phase.

**Set up this size** is a guided run through only the areas in use. The old frames are shown as a suggestion at their likely new place (kept at the same distance from the nearest window edge, because the game's panels stick to the edges): "Is this right?" · "Yes, use it" (Enter) · "Draw it again". Where
the suggestion already reads a number, the reading is shown. With good guesses the whole run is a few presses of Enter. **[needs bot work: suggest areas from another size]** Without that work, the run is the same but starts each area empty.

Digits and pictures: if the scale is the same, they are kept and only tested. With another scale (Retina and an ordinary monitor) they are taught again; the run includes these steps. Progress: "Soul, 3 of 7". "Later" keeps
what is done.

Going back to a known size needs nothing: "Window 1728 x 1084 again. Using its 9 areas." in What happened.

---

## 7. Component inventory

shadcn/ui means its Base UI version. "Own" means built from plain elements.

### 7.1 Frame

| Component | Purpose and data | Variants and states | Interaction | Built on |
|---|---|---|---|---|
| **Session bar** | state, phase, reason, elapsed, limit, guards | all states in 3.4; one line / two lines | Start, Stop, Switch to Tibia, guards list | own; Button, Tooltip, Popover |
| **Stop button / Start button** | one slot, two faces | Start: solid, working colour; when something blocks it is only outlined and leads to the first thing to fix. Stop: solid light, not red (stopping is safe and normal) | click, key | Button |
| **Navigation** | 5 items with counts | rail / bottom bar; current, with count | arrow keys, G sequences | own with links; Badge |
| **Search** | pages, settings, phases, rules, areas, commands | empty, results, nothing found: "Nothing called 'xyz'." | type, arrows, Enter | Command in a Dialog |
| **Side panel** | holds a detail | beside (wide), over (medium), full page (narrow) | Esc, close, Back | own / Sheet |
| **Undo message** | what was done, "Undo" | 10 s; stays while hovered or focused; only one at a time | Undo, close | Sonner. Used for nothing else: status never appears as a passing message |

### 7.2 Status and numbers

| Component | Purpose and data | Variants and states | Interaction | Built on |
|---|---|---|---|---|
| **State label** | icon + word of one state | every state in section 8; sizes: bar, row, tag | tooltip with the reason | Badge, restyled: no filled pill, icon and word only |
| **Reading** | name, value, age, unit, optional target | value · can't read · not read in this phase · old · waiting for a second look | click → the area on the Screen page | own |
| **Progress line** | reading against a target | "at least" with bar · "below" without · time · holding for N · can't read | none | Progress, 4 high |
| **Mana bar** | mana, cost mark, cast state | filling · ready · checking the cast · refused, retry in · can't read | tooltip | Progress + own mark |
| **Session track** | phases over time, waiting and logged-out times, incidents, limit | full (40 high, with times and names) · table (12) · line (3) · running / ended / no limit | hover or arrow keys on a segment: "Low soul, 13:51 to 14:15, 24 min"; click an incident mark → incident | own (SVG) |
| **Countdown** | seconds left, instruction | start · test | Stop or Cancel | own |
| **Duration and time** | formats: "45 s", "12 min", "1 h 36 min"; clock 14:41, with seconds only in logs and incidents | live / fixed | tooltip with the exact value | own |

Session track, drawing: one continuous band, start at the left, limit at the right; the part ahead is an empty outline. Segments differ by what they do, not by a colour per phase, because 10 colours can't be told apart: **makes runes** = solid, **casts something else or waits for soul** = the same colour at 40%, **does a job** = diagonal
stripes, **logged out** = empty with a dashed edge. Time spent waiting for Tibia is a thin line under the band in the waiting colour. Incidents are small triangles above it. The limit is the lowest "session minutes" among the rules that lead from any phase to an ending. Without a limit the band grows and rescales at 1, 2, 4, 8 hours.
**[needs bot work: phase history]**

### 7.3 Flow

| Component | Purpose and data | Variants and states | Interaction | Built on |
|---|---|---|---|---|
| **Phase card** | name, tags, what it does, rules, problems, time spent | normal · current · current and waiting · selected · dimmed · not used now · problem · edited / new · ending; three zoom levels | select, add rule, drop a line on it | React Flow custom node |
| **Rule row** | position, conditions, progress, target | plain · live · holds · just used · off · skipped · problem · edited / new; one line / two lines; on card, in band, in panel, in list, on Now | select, drag by number, jump to target | own; dnd-kit for sorting |
| **Rule line** | connection row → target | dim · strong · part of selection · off (dashed) | hover, select | React Flow custom edge |
| **Any-phase band** | rules from any phase | folded with "2 more" · open · empty: "No rules from any phase" + "Add rule" | as Rule row | own, over the React Flow canvas |
| **Condition editor** | sensor, test, value, duration, reading now | number · number from screen · yes/no · only one left (no remove button) | edit, remove | Select, Number field, Input Group |
| **Phase panel, Rule panel** | section 5.6 | editable · read only ("In use") | | Field, Select, Checkbox, Radio Group, Collapsible |
| **Edits bar** | number of edits, changes in words | edits · with problems · just applied | see changes, discard, apply, show | own; Popover, Toggle Group |
| **Problem list** | problems and hints | none · some | go to the place | own; Popover |
| **Quick choice** | label, control, its place in the flow | the four states in 2.4; with "not applied" note | edit, open in flow, make simple, add back | Field + the control inside |
| **Flow tools** | zoom, fit, follow | | | React Flow Controls, restyled |

### 7.4 Settings

| Component | Purpose and data | Variants and states | Interaction | Built on |
|---|---|---|---|---|
| **Activity row** | name, status line, switch | eight states of 8.2; list / short (Now) / with summary (start panel) | open, switch | own; Switch |
| **Number field** | value, unit, limits | normal · editing · saved (tick for 1.5 s) · not valid, with reason and "Still using 100" · "Ends now?" question | Enter or leaving saves, Esc restores, arrows ±1, Shift ±10 | Number Field in Field |
| **Range field** | from, up to (optional) | as number; saved as a pair | | two Number fields |
| **Hotkey field** | one key | empty "Press a key" · listening · set "F5" · not possible: "Tibia can't be sent this key" · used twice (warning) | click or Enter, then press the key; Esc cancels; Backspace clears; menu "Type its name" | own; Kbd, Popover |
| **Spell picker** | spells by name | as Select, with summary | pick, edit, new | Select, Popover |
| **Food list** | hotkey, name, count, order | empty · count on · can't read | add, remove, reorder | own; dnd-kit |
| **Message list** | one message per line, check per line | fine · refused line with reason | type | Textarea with line marks |
| **Needs line** | what an activity needs from the screen, with thumbnail | set · missing · digits missing · not for this size | "Select" / "Change" → Screen | Item |
| **Check list** | the checks from 4.2 | checking · passed (folded) · blocks · note | go to the place, check again | own; Item |

### 7.5 Calibration and history

| Component | Purpose and data | Variants and states | Interaction | Built on |
|---|---|---|---|---|
| **Game picture** | still, areas, zoom | looking · drawing · adjusting · point · taking a new one · no window | 6.2, 6.3 | own (canvas or image with an SVG layer) |
| **Magnifier** | enlarged spot under the pointer | | follows the pointer | own |
| **Live cut-out** | fresh picture of one area, reading or verdict | reading states of 6.3 | | own |
| **Digit boxes** | 0 to 9, taught or missing | known · missing · to be named | teach, forget | own; Input OTP for typing |
| **Compare pictures** | kept and current picture, verdict | same · different · none kept | keep new | own |
| **Container row** | picture, title, role | in sight · not in sight · role missing | choose role | Item, Select |
| **Test button and result** | test, verdict, picture, time | only looks / touches the game · counting down · running · passed · failed | run, cancel | Button, own |
| **Incident row and detail** | time, kind, reason, state, screenshot | new / seen · fixed itself · needed you · open | open, previous, next | Item, Sheet, Dialog for the large picture |
| **Log** | lines, level | everything · filtered · following · paused | filter, search, copy | own with a virtual list |
| **Problem panel** | 4.4 | one · several · with retry | try now, open incident | Alert, restyled |
| **Empty state** | one sentence, one action | per page | | Empty |

---

## 8. Status language

Four colour roles carry meaning. Each is always paired with an icon of its own shape and a word.

| Role | Means | Used for |
|---|---|---|
| **working** | it runs, nothing to do | Working, current phase, progress |
| **waiting** | it will go on by itself, or when the user goes back to the game | Waiting, Logged out, retrying |
| **needs you** | it will not get better without the user | Needs you, errors, problems that block |
| **off** (neutral) | not running, on purpose | Off, Ready, paused in this phase, skipped, ended |

A fifth colour, **selection**, marks what the user selects or can click. It never means a state.

Wording rule: a status line is a state or a fact, up to about 45 characters, without a full stop. "Next: eats in 1 min 50 s", not "Food feature active". The rule for "needs you" versus "waiting": **if the bot has a next try planned, it is waiting; from the third failure in a row
it needs you**, even though it goes on trying.

### 8.1 Session

| State | Word | Icon idea | Role |
|---|---|---|---|
| Not running | "Not running" | empty ring | off |
| Countdown | "Starting in 4" | ring that empties | waiting |
| Running | "Working" | solid dot in a ring | working |
| Held back | "Waiting" | two bars | waiting |
| Out of the game, coming back | "Logged out" | door with arrow | waiting |
| Cannot go on alone | "Needs you" | triangle with mark | needs you |
| Over, in a planned way or by the user | "Ended" | square | off |
| Over, by danger logout, crash, or logout failed | "Ended" + reason in the needs-you colour | square + triangle | needs you |
| MiniBot gets no state from the bot | "No answer" | broken link | needs you |

If several apply, the first in this order is shown: No answer, Needs you, Logged out, Waiting, Working. The others appear as text in the second line: "also waiting: Tibia is not in front".

**No answer:** after 5 s without news every live value is dimmed and the time is stated: "Values from 14:02:11". Stop stays enabled. If Stop gets no answer within 3 s: "Can't reach the bot. Quit MiniBot to be sure that no keys are sent."

### 8.2 Activities

| State | Word and example | Icon idea | Role |
|---|---|---|---|
| Off | "Off" | dash | off |
| Needs setup | "Needs setup: select the soul area" | wrench | needs you if on and in use; otherwise off |
| Ready (no session) | "Ready" | empty ring | off |
| Working | "Next: eats in 1 min 50 s" | dot in ring | working |
| Waiting | "Waits for Tibia to be in front" / "Waits: half-typed text in the chat" | two bars | waiting |
| Paused by the phase | "Paused in Restocking" | bar in a circle | off |
| Paused after failures | "Paused after 3 tries, again in 4 min" + "Try now" (Ring, spells) | circular arrow | waiting; needs you from the third pause in a row |
| Error | "Could not run: ..." | triangle | needs you |

Paused by the phase is neutral on purpose: it is the plan, not a disturbance.

### 8.3 Reasons for waiting, in words

| Cause | Session bar |
|---|---|
| MiniBot has the focus | "Goes on when Tibia is in front" |
| another app has the focus | "Tibia is not in front" |
| mana or soul can't be read, and the phase needs it | "Soul can't be read. Casting waits". Needs you after 2 min |
| no fresh information about the focus | "Checking which window is in front" |
| a field or dialog is open in the game | "Close the open field or dialog in Tibia" |
| half-typed chat text | "Half-typed text in the chat. Send or clear it" |
| pop-up | "A pop-up blocks the keys. Closing it when you are not using the Mac" |
| just logged in | "Just logged in, starts in 12 s" |
| server save | "Server save. Back in at 10:15" |
| disconnected | "Disconnected. Logs in again in 24 s (try 2)" |
| disconnected for more than 30 min | Needs you: "Can't log in for 34 min. Next try in 4 min" |
| spells refused, 1st and 2nd time | "The game refused the cast. Next try in 2 min" |

### 8.4 Incidents

| Kind | Title | Level | Fixes itself? | What to do |
|---|---|---|---|---|
| spells paused | "The game refused the cast" | waiting, then needs you | tries again after 1, 2, 4, then every 5 min | check blank runes, free capacity, hotkey (with live readings) |
| ring paused | "The ring did not go on" | waiting, then needs you | tries again by itself | spare rings in the backpack? ring hotkey? slot picture? |
| soul unreadable | "Soul can't be read" | waiting; needs you after 2 min | when it is readable again; casting waits until then | is something covering it? → Test the soul area |
| no rune for N minutes | "No rune for 4 min" | waiting | goes away with the next rune; the ring is taken off or not replaced meanwhile | see why nothing is cast: the state just before is in the report |
| pop-up closed | "A pop-up was closed" | off | yes | nothing |
| game left or disconnected | "Disconnected" | waiting | logs in again, if Reconnect is on; otherwise needs you | nothing / log in |
| slow or repeated reconnect | "Logging in takes long" | needs you | goes on trying | is the server down? is the password in the Keychain right? |
| boots worn out | "Boots worn out" | off, or waiting | puts on a spare pair or follows the flow | get new boots before the next session |
| restocking failed | "Restocking failed" | needs you | the flow looks again every 15 min | reason from the bot, for example "The supply is empty" → refill, open the bags, check capacity |
| danger logout | "Danger logout" | needs you | the session is over | look at the screenshot, log in when it is safe |
| logout failed | "The logout did not work" | needs you | no | "Your character may still be in the game. Log out yourself." |
| bed failed | "Training in bed did not start" | off | logged out normally instead | test the bed point |
| session time reached | "Session time reached" | off | planned end | nothing |
| an ending or report from the flow | the rule in words: "Out of blank runes and soul at least 200" | off | planned | nothing |
| error in an activity | "Food could not run" | needs you | tries again in 5 s | the error text, "Copy details" |
| bot frozen or crashed | "The bot stopped unexpectedly" | needs you | no | "Start again" and the report |

### 8.5 Values that are not simply there

| Case | Looks like | Text |
|---|---|---|
| Normal | strong, large digits | "44" |
| **Can't be read** | crossed eye, hatched field, no digits, waiting colour | "Can't read". Below, small: "last read 47, 3 min ago". Never in the place or size of a current value |
| **Not read in this phase** | muted text, no field, no icon | "not read now", tooltip: "Low soul doesn't need this number." |
| **Old** (no new reading for 5 s; containers 30 s) | the digits dimmed, with the age | "44 · 12 s old" |
| **Checking** (a jump that waits for a second look) | the former value, small open dot behind it | tooltip: "Read 12, checking once more" |
| **Not set up** | link | "Select the area" |
| **Not counted** (Restocking off) | muted | "only with Restocking on" |

The age of each reading comes from the bot. **[needs bot work: send when each number was last read]**

### 8.6 What may move

Allowed: bars slide to their new length in 300 ms · a changed phase gets one 400 ms flash on its border · cards glide 150 ms after an edit · panels slide in 150 ms · the countdown number.
Not allowed: anything that pulses, blinks, spins or shimmers for as long as a state lasts; digits that roll; content that jumps. Seconds are shown only below one minute or for the next action, so most of the page stands still.
With "reduce motion" turned on in macOS, bars and cards change without sliding and the flash is left out.
A new problem is announced to screen readers; normal changes are not.

---

## 9. Key journeys

**1. Glance.** MiniBot stands beside the game or on the second screen, 420 wide. The user looks, without clicking: a working-colour dot, "Working · 1 h 36 min of 4 h", "Making runes", mana bar two thirds full, "Blank runes 12". Done. If they
do click into it, the state becomes "Waiting · Goes on when Tibia is in front", nothing moves, and "Switch to Tibia" brings them back.

**2. Start a session.** Now shows "Ready to start" and the checks have passed. Under Today the user turns Fishing off and sets "End after" to 240. Start (or Cmd Shift Enter) → "Starting in 5. Switch to Tibia now" → Cmd Tab (or the button) → the bot works. Forgot to switch: the session
waits and says so.

**3. A problem while away.** 22:17 the game refuses a cast. State Waiting, "Next try in 1 min". After the third refusal: "Needs you", the window title changes. The user returns and reads the panel: "The game refused the cast 3 times · since 22:17 · tries again in 2 min 27 s · Free capacity is 3, new runes may not
fit." They empty the bag in the game. The next try works: the panel disappears, the event list says "Casting again". The ring goes back on by itself.

**4. Come back after hours.** Now shows "Out of soft boots, and soul is back at 200 · Ended 11:37, after 3 h 17 min · Logged out." Below: 387 runes, the track with the server save gap, 3 incidents. The user opens "Training in bed did not start", sees the
screenshot, goes to "Test the bed point", later presses "Done".

**5. Change a number mid-session.** Cmd K, "soul" → "Low soul: back to runes at" → Enter → the quick choice has the focus → 120, Enter → tick "saved", it applies at once. The way out in Low soul now reads "53 of 120". If the new number is already reached, the phase changes at once, which is expected; only an ending asks first.

**6. Add a fishing phase.** Goal: when resting takes long, fish for the rest of it. A session is running, the bot is in Low soul.
1. Flow → "Add phase" → "Fishing". The card appears, its name selected; "Fishing paused in the other phases" is part of the same step. The Edits bar appears: "1 edit, not in use yet". Problem: "Nothing leads to Fishing."
2. On Low soul press "+ rule" and pull a line to Fishing. The rule panel opens: "When [minutes in this phase] [is at least] [10] go to Fishing". It is rule 2, after "soul at least 100 → Making runes", so recovered soul wins.
3. On Fishing "+ rule": "When [soul] [is at least] [100] go to Making runes". The problem count is gone.
4. A hint on Fishing: "Fishing is off." · "Turn on". The activity needs its rod hotkey and the water area; both are links. The flow edits wait meanwhile.
5. "See what changes" lists the new phase, two rules and the pauses. "The bot stays in Low soul." Apply. The card Low soul now shows rule 2 live: "4 of 10 min".

**7. First calibration.** Now: "MiniBot doesn't know your game window yet" → "Set up the screen". "3 things to do": Mana: draw the frame, "Can't read: no digits taught", type 642, "Reads 642", still to teach: 0, 1, 3, 5, 7, 8, 9. The user casts something in the game, "New
picture", teaches the rest. The same for Soul. Battle list: frame, "Empty. The bot would stay." Back to Now: "Ready to start".

**8. The game moves to another monitor.** The user drags Tibia to the 1920 wide screen. Without a session: Now says "New window size: 1920 x 1055. 7 areas in use need selecting." · "Set up this size". The run shows the first suggestion, "Mana, 1 of 7. Is this right?". The other monitor has another scale, so the digits are
taught again once. Five areas are confirmed with Enter, two drawn again. "All set for this size." Back on the MacBook later, the old setup returns by itself. During a session the state is "Needs you" until this is done or the old size is back.

---

## 10. Visual direction

**Character.** A measuring instrument, not a dashboard: one quiet surface, few lines, large exact numbers, and one memorable element, the session track. The subject is reading small digits reliably, so the typeface is chosen for exactly that.

**Type.** "Atkinson Hyperlegible Next" for everything, "Atkinson Hyperlegible Mono" for hotkeys, log lines and coordinates. Both were drawn so that similar characters (0 and O, 1 and l, 6 and 8) cannot be confused. Bundle the files, the app is
offline. Numbers always use figures of equal width, so they do not jitter.

| Use | Size / line | Weight |
|---|---|---|
| Phase name on Now, result headline | 28 / 32 (narrow 24 / 28) | 600 |
| Countdown number | 72 / 72 | 600 |
| Readings on Now | 22 / 26 | 500 |
| Page and panel titles | 18 / 24 | 600 |
| Body, rows, fields, buttons | 14 / 20 | 400, names 500 |
| Helper text, labels, times | 12 / 16 | 400 |
| Smallest, only on the diagram and track | 11 / 14 | 500 |

Section titles are normal sentences at 14 / 600 in the main text colour. (The capitals in the sketches of this document only mark sections.) No uppercase labels with wide letter spacing.

**Spacing.** Steps of 4. Rows are 36 high at wide, 44 at narrow. 12 inside rows, 16 inside panels, 24 between sections, 20 page margin (12 at narrow). Click targets at least 28 x 28, at narrow 44.

**Colours.** A dark green-grey like unpolished slate, no pure black, no blue tint.

| Role | Value | Use |
|---|---|---|
| ground | #121617 | page |
| panel | #1A1F20 | side panels, phase cards |
| raised | #232A2B | menus, selected rows, hover |
| field | #0D1011 | inputs, empty bars, picture background |
| line | #323B3C | separators (decoration only) |
| control border | #6F7C7B | borders of inputs, switches, checkboxes |
| text | #E5EAE8 | main text |
| text soft | #A3AEAC | helper text, labels |
| text faint | #7F8B89 | dimmed values, disabled; not for needed text on "raised" |
| working | #5FC9A3 | state, progress, Start |
| waiting | #DDBA62 | state |
| needs you | #F58467 | state, invalid fields |
| off | #A3AEAC | state |
| selection | #9DB8F5 | focus ring, selected card, links |

All text and state colours reach at least 4.5:1 on ground and panel, and the control border at least 3:1. The focus ring is 2 points wide with 2 points distance and always visible. On selected cards the border is the selection colour, on the current phase the working colour; if both, the working border stays and the selection
is drawn outside of it.

State colours appear on icons, words, bars and thin borders. They never fill large areas. The only filled coloured button is Start. An exception for attention: the problem panel has a 3-point bar at its left edge and the icon, still no filled background.

**How it avoids the default shadcn look:**

- no grid of equal cards with a title, a big number and a small grey line. Sections stand directly on the ground and are separated by space or one line. Boxes are used only for things that are objects: phase cards, side panels, menus
- one radius, 4, for everything; the state icons are the only round elements
- no shadows except under menus and dialogs, no gradients, no glow
- rows with aligned numbers in place of tiles
- no icon without a job. Navigation and states have icons; section titles and settings do not
- the session track as the recurring element: full on Now, small in History, a line under the session bar
- wording is concrete: "Show in flow", not "View details"

Icons: Lucide, 16 at 1.5 line width, with own drawings for the session states so that their shapes stay clearly different.

---

## 11. Sample data for the prototype

All numbers below fit together. Assumptions behind them, if more are needed: one rune cast costs 985 mana and 5 soul and makes 3 runes; mana comes back so that a cast is possible every 48 s; soul rises by 4 per minute;
the alternate spell costs 400 mana and is cast about 2.7 times per minute in phases that use it.

**Character:** Orla Venn (shown only in the fake game picture). **Today:** Saturday 12 December 2026.

### 11.1 Spells and activities

| Spell | Hotkey | Cast | Makes a rune | Used in |
|---|---|---|---|---|
| Rune spell | F5 | at 985 mana | yes | Making runes |
| Alternate spell | F7 | at 400 mana | no | Low soul, Out of blanks, Winding down |

| Activity | Switch | Settings | Status line in scenario "Working" |
|---|---|---|---|
| Danger logout | on | | "Watching the battle list" |
| Reconnect | on | password found in the Keychain | "Next break: server save, 09:55" |
| Runes | on | as above | "Next: cast at 985 mana" |
| Restocking | on | | "Next: when blank runes run out" |
| Food | on | F9 (Mushrooms), F10 (Ham); every 4 to 5 min; skip empty: off | "Next: eats in 1 min 50 s" |
| Ring | on | put on F8, take off F11, stop after 4 min | "On since 14:15" |
| Soft boots | on | spare pair first: on | "On, spare pair left" |
| Fishing | off | rod F6 | "Off" |
| Tab switching | off | every 30 s | "Off" |
| Turns | on | every 4 to 7 min | "Next: turns in 3 min" |
| Text | on | every 15 to 30 min; messages "hm", "brb", "almost done" | "Next: writes in 9 min" |
| Session end | after 240 min | train in bed on, Mac to sleep off | "Ends at 17:05" |

### 11.2 The flow

| Phase | Cast | Ring | Boots | Paused | Other |
|---|---|---|---|---|---|
| Making runes (start) | Rune spell | while making runes | on | | needs soul readable |
| Low soul | Alternate spell | off | off | | needs soul readable |
| Restocking | nothing | while making runes | on | Fishing, Tab switching, Turns, Text | job: restock runes |
| Out of blanks | Alternate spell | off | on | | |
| Winding down | Alternate spell | off | on | | |
| End of session | ending | | | | train in bed |

| Rule | From | When | Go to |
|---|---|---|---|
| any 1 | any phase | out of soft boots: yes | Winding down |
| any 2 | any phase | session minutes at least 240 | End of session |
| 1 | Making runes | soul below 5 | Low soul |
| 2 | Making runes | blank runes below 1 | Restocking |
| 1 | Low soul | soul at least 100 | Making runes |
| 1 | Restocking | restocked: yes | Making runes |
| 2 | Restocking | restocking failed: yes | Out of blanks |
| 1 | Out of blanks | blank runes at least 1 | Making runes |
| 2 | Out of blanks | minutes in this phase at least 15 | Restocking |
| 3 | Out of blanks | soul at least 200 | End of session |
| 4 | Out of blanks | soul can't be read for 600 s | End of session |
| 1 | Winding down | soul at least 200 | End of session |
| 2 | Winding down | soul can't be read for 600 s | End of session |

13 rules, 6 phases. All quick choices are "in step": 5, alternate spell, ring and boots off, 100; restock on, 15 min; wind down first; 240 min, 200 soul.

For testing readability add a **large flow**: these six plus Fishing, Resting, Training and "Wait for mana", with 20 rules, at least 4 of them from any phase.

### 11.3 Scenarios

**A. Working** (the default). 12 Dec, started 13:05:00, now 14:41:12, 1 h 36 min of 4 h, ends 17:05.

- Making runes for 26 min since 14:15:04, reason "soul recovered". Last cast 31 s ago, confirmed.
- Readings: mana 642, soul 44, blank runes 12, finished runes 144, free capacity 412.
- Ways out: any 1 "not yet" · any 2 "96 of 240" · 1 "soul 44, below 5" · 2 "blank runes 12, below 1".
- So far: 88 rune casts, 264 runes, 112,280 mana (86,680 on runes, 64 alternate casts for 25,600).

| Phase | From | To | Length |
|---|---|---|---|
| Making runes | 13:05:00 | 13:37:00 | 32:00 |
| Restocking | 13:37:00 | 13:38:10 | 1:10 |
| Making runes | 13:38:10 | 13:51:04 | 12:54 |
| Low soul | 13:51:04 | 14:15:04 | 24:00 |
| Making runes | 14:15:04 | now | 26:08 |

What happened, newest first: 14:15:12 "Ring and soft boots put on" · 14:15:04 "Low soul → Making runes: soul recovered (100)" · 13:51:10 "Ring and soft boots taken off" · 13:51:04 "Making runes → Low soul: soul is low (4)" · 13:38:10
"Restocking → Making runes: took 60 blank runes" · 13:37:00 "Making runes → Restocking: out of blank runes" · 13:20:31 "A pop-up was closed" (incident) · 13:05:00 "Session started".

**B. Waiting.** The same session earlier: now 14:03:20, 58 min of 4 h.

- Waiting since 14:01:55 (1 min 25 s): "Goes on when Tibia is in front".
- Low soul for 12 min since 13:51:04, reason "soul is low". Mana 1,680 (it piles up while waiting), soul 53.
- Blank runes, finished runes, free capacity: "not read now".
- Ways out: any 1 "not yet" · any 2 "58 of 240" · 1 "soul 53 of 100" with bar.
- Ring: "Off in Low soul". Soft boots: "Off in Low soul". So far: 56 rune casts, 168 runes.

**C. Needs you.** 11 Dec, started 20:10:00, now 22:22:30, 2 h 12 min of 4 h.

- Making runes for 9 min since 22:12:50, reason "restocked". Last good cast 22:16:50.
- Problem: "The game refused the cast 3 times", since 22:17:43, next try in 2 min 27 s.
- Readings: mana 2,310 (full), soul 104, blank runes 23, finished runes 15, **free capacity 3**.
- Ring: "Off until runes are made again". So far: 125 rune casts, 375 runes, 149,125 mana.
- Incidents: 22:17:43 first refusal, next try after 1 min · 22:18:50 second, after 2 min · 22:20:50 "No rune for 4 min" · 22:20:57 third, after 4 min.

| Phase | From | To |
|---|---|---|
| Making runes | 20:10:00 | 20:58:00 |
| Restocking | 20:58:00 | 20:59:15 |
| Making runes | 20:59:15 | 21:40:51 |
| Low soul | 21:40:51 | 22:05:06 |
| Making runes | 22:05:06 | 22:11:30 |
| Restocking | 22:11:30 | 22:12:50 |
| Making runes | 22:12:50 | now |

**D. Ended.** 10 Dec, 08:20:00 to 11:37:17, 3 h 17 min. "Out of soft boots, and soul is back at 200". "Logged out."

- 129 rune casts, 387 runes, 204,665 mana (127,065 on runes, 194 alternate casts for 77,600).
- Time: Making runes 103 min · Winding down 48 · Low soul 24 · logged out 21 · Restocking 1.
- Incidents: 08:47:12 "A pop-up was closed" · 10:49:32 "Boots worn out" · 11:37:30 "Training in bed did not start".

| Phase | From | To |
|---|---|---|
| Making runes | 08:20:00 | 09:20:48 |
| Low soul | 09:20:48 | 09:45:03 |
| Making runes | 09:45:03 | 09:48:15 |
| Restocking | 09:48:15 | 09:49:30 |
| Making runes | 09:49:30 | 09:55:00 |
| (logged out, server save) | 09:55:00 | 10:15:48 |
| Making runes | 10:15:48 | 10:49:32 |
| Winding down | 10:49:32 | 11:37:17 |

**E. Ready.** 12 Dec, 12:58. No session. All checks passed: "Read just now: mana 1,240, soul 100", 40 blank runes. Last session: C, ended 22:22:50, "You stopped it".

**F. Blocked.** As E, but: "Teach the soul digits: 7 is missing" and "Danger logout is on but can't work yet: select the battle list". Note: "Starts without Ring: the empty slot picture is missing."

**G. Edits not in use.** The session of A at 13:55:10, 50 min of 4 h. Low soul for 4 min, soul 20 of 100, working. Edits from journey 6: new phase Fishing, Low soul rule 2 "minutes in this phase at least 10 → Fishing",
Fishing rule 1 "soul at least 100 → Making runes", Fishing paused in 4 phases. Session bar without problems. A second version with a problem: Fishing has no rule leading to it.

**H. Others, small variations of A:** countdown · server save: "Back in at 10:15", 12 min left · soul can't be read for 3 of 10 min in Winding down, last read 112 · danger logout at 14:22 · no answer for 8 s · new window size 1920 x 1055 with 7 areas to select ·
flow with Restocking off (two phases "Not used now") · quick choice "Set in your flow" (Low soul starts only with the second condition "minutes in this phase at least 10") · nothing calibrated.

### 11.4 Screen setup

Window 1728 x 1084, Retina. Positions in points from the top left of the window.

| Area | Left, top | Size | Shows | Digits missing |
|---|---|---|---|---|
| Mana | 1560, 148 | 62 x 11 | 642 | none |
| Soul | 1588, 262 | 30 x 11 | 44 | none |
| Free capacity | 1584, 281 | 34 x 11 | 412 | none |
| Food F9 count | 1402, 1049 | 18 x 9 | 34 | 4, 7 in "to teach" variant |
| Food F10 count | not selected | | not needed | |
| Empty ring slot | 1556, 330 | 32 x 32 | Different: something is in the slot | |
| Worn boots | 1592, 366 | 32 x 32 | Different: not the worn boots | |
| Battle list | 1556, 420 | 168 x 210 | Empty | |
| Water | 420, 180 | 640 x 420 | Water found in 14 places | |
| Bed | 812, 466 | point | not tested today | |

Containers: "Backpack", Work bag · "Chest", Deposit · "Blank box", Supply · "Parcel", Not used. A second known size: 1512 x 945, Retina, 8 of 10 areas, 2 Nov.

The game picture must be drawn by hand or made of plain shapes with these numbers in the right places. Do not use a real screenshot.

### 11.5 History

| Start | Length | Runes | Incidents | Ended because |
|---|---|---|---|---|
| 12 Dec 13:05 | running | 264 | 1 | |
| 11 Dec 20:10 | 2 h 12 min | 375 | 4 | You stopped it |
| 10 Dec 08:20 | 3 h 17 min | 387 | 3 | Out of soft boots, and soul is back at 200 |
| 9 Dec 19:00 | 4 h 00 min | 630 | 1 | Session time reached |
| 8 Dec 21:30 | 47 min | 174 | 1 | Danger logout |
| 7 Dec 14:10 | 3 h 26 min | 480 | 2 | Out of blank runes, and soul is back at 200 |

Incidents not listed above: 9 Dec 20:41 "Logging in takes long", 34 min (count 1) · 8 Dec 22:17 "Danger logout" · 7 Dec 16:42 "Restocking failed: the supply is empty" · 7 Dec 15:03 "The ring did not go on".

---

## 12. Build order for the prototype

Build with one fake bot: a single state object per scenario and a clock that moves it, so that live behaviour is real. A small panel, visible only in the prototype, switches scenario, speed (1x, 60x) and width (420, 1000, full).

1. **Base:** colours, type, spacing, State label, Reading, Number field, durations; session bar, navigation, track line in three widths.
2. **Now, running:** scenarios A, B, C. Phase panel, Rule row, ways out, Session track, readings, activities, events, problem panel. *First check with the user: is it the right glance, at 420 beside a game window?*
3. **Flow, reading:** any-phase band, cards, lines, layout, live view, list; then the large flow.
4. **Flow, editing:** panels, conditions, add, delete, reorder, undo, problems, keyboard. Then the Edits bar with scenario G. *Second check: journey 6 without help.*
5. **Quick choices** with all four states, tied to the same flow data; "Ends now?".
6. **Now, before and after:** start panel, checks, countdown, result (E, F, D).
7. **Activities:** list, detail pages, Hotkey field, spells, food, messages.
8. **Screen:** Game picture with zoom, drawing, nudging, a fake live reading; digits; pictures; containers; tests; new size. *Third check: can a 30 x 11 area be set within 20 s?*
9. **History,** incidents, log, search, the remaining states of H.

In the prototype all **[needs bot work]** items behave as if finished. Saved flows, "Collect them for me" and "Never gets its turn" may stay as static pictures.

For the real app, one switch per item of section 13 decides whether the interface part is shown. Nothing may show invented data.

---

## 13. Everything that needs bot work

| # | What | Why | If missing |
|---|---|---|---|
| 1 | One flow always in use; marks on the usual phases and rules, permanent rule ids; old setups carried over | quick choices and diagram edit the same thing | no new model; this is the base |
| 2 | Quick choices change the flow in use and the edits at the same time | at once, and not lost on Apply | quick choices would have to wait for Apply |
| 3 | Spells defined once, used by name | one place per fact | edits write all copies |
| 4 | Rule on/off; back to the start phase when the user turns Runes on again after "Stop making runes" | session end, resting and "way back" without deleting | delete and "Add it back" |
| 5 | Skipping phases and rules of activities that are off; "out of soft boots" also true when spares are not used | switches for today without editing the flow | Start blocks, as today |
| 6 | Ways out as data: per condition sensor, test, target, reading, holds, seconds held | live progress | plain text as now |
| 7 | Problems with phase, rule and condition | mark them in place | a list of texts |
| 8 | Age of each reading; number of failures in a row; waiting reasons as fixed kinds | honest values, "needs you" from the third time | texts only |
| 9 | Session history: phases over time, waiting, logged-out time, casts, runes, mana, why it ended | track, result, History | Incidents and Log only |
| 10 | Log lines marked as signal or routine, with kind | "What happened" | filter by known texts |
| 11 | Incident: when it was over, which session | "Fixed itself after" | leave out |
| 12 | Reading all areas in use once without a session | checks before Start | checks say only "set", not "reads" |
| 13 | "Switch to Tibia": activate the running game, **never** launch or reopen it | fewer steps at every start | the user switches with Cmd Tab |
| 14 | Stop key that works while Tibia is in front | stop without leaving the game | only in MiniBot |
| 15 | Saved flows | keeps today's "for later" | one flow plus undo |
| 16 | Redo; empty rule target in an edit; report on/off per rule | editing | small gaps |
| 17 | Messages checked line by line; optional food names | clearer editing | whole list accepted or refused |
| 18 | Suggest areas for a new window size | a new monitor in a minute | draw each again |
| 19 | Collect numbers with unknown digits | teach without hunting | "New picture" by hand |
| 20 | Hint "rule never gets its turn" | understanding order | leave out |
| 21 | Start blocks when Danger logout is on but can't work | no false safety | a note only |
| 22 | Tab switching held back unless the game is in front | today it presses Ctrl+Tab in whatever app is in front | warn in its helper text |

Items 1, 2, 6, 7 and 8 matter most. They should be ready before the real flow page.

---

Added by the decisions after review:

- A list of spells in the settings, with phases naming one of them, in place of `rune_*` and `rune_fallback_*`. The two
  spells in use today are carried over as entries with the same hotkeys and mana.
- Soul per spell in place of the phase's `cast_needs`.
- Bed and sleep per ending, in place of one setting for all.
- One "Casting" switch in place of `rune`, and no "stop" mode at low soul.
- The flow saved as it is, with quick choices editing it, instead of being built from the cards at every start.

## 14. Open questions for the user

1. **A Stop key that works while Tibia is in front?** Recommended: yes, for example Control Option Cmd S. It is the fastest way to stop without leaving the game.
2. **May MiniBot bring Tibia to the front** on "Switch to Tibia", and by itself when the countdown ends? Recommended: yes for the button; not by itself at the end of the countdown, so the bot never takes over the screen.
3. **Should Start be blocked when Danger logout is on but its area is missing?** Recommended: yes, with "Turn off" as the quick way out.
4. Answered by the code: one work bag, any number of deposits and supplies (filled and emptied in order).
5. **How long should sessions be kept?** Recommended: the last 100 sessions with totals and phases; the full log for the last 10.
6. **Are saved flows worth it now?** Recommended: not in the first version of the real app; one flow with undo is enough to begin with, as long as the old custom flow is kept on the first start.

---

## 15. Coverage check against the brief

| Brief | Where |
|---|---|
| 7 moments | pages 3.1; journeys 9 |
| Phase: spell, makes a rune, interval or mana, random range | spells 2.2, 4.6; phase panel 5.6 |
| Phase: ring, boots, paused activities, turn switches off, job, needs soul, minimum stay, ends session | 5.6 |
| Rules, order, any phase, "or" as second rule | 5.1, 5.2, 5.6 |
| 12 sensors, tests, "for N seconds", unreadable | 5.6, 5.5, 8.5 |
| Two ways to own a flow | 2.3 to 2.7 |
| Edits saved as made, undo, problems, apply, stay or start again | 5.6, 5.7, 5.8 |
| Live facts | 4.1, 5.5 |
| Danger logout, focus, draft, pop-up, reconnect and server save | 3.4, 4.6, 8.3, 8.4 |
| 12 capabilities, settings and needs | 4.6 |
| Soul per rune, low-soul choice, resume, boots and ring off | 2.2, 2.3 |
| 8 capability states, "retry now" | 8.2 |
| Readings, last cast, awaiting confirmation | 4.1, 7.2, 8.5 |
| Boots and ring states | 4.1, 4.6 |
| Screenshot of window or area | 6.2, 6.3 |
| Log: noise and signal | 4.1, 4.8 |
| 15 kinds of incidents, newest 60 | 8.4, 4.8 |
| Session history (assumed) | 4.3, 4.8 |
| Number, picture and plain areas, containers, tests, digits, window sizes | 6 |
| Countdown, focus, honest without nagging | 3.4, 4.1, 4.2 |
| 420 wide to full size | 3.3, each page |
| No Save button, invalid field keeps the old value | 1 (6), 7.4 |
| At once versus Apply | 2.5, 5.7 |
| Stop always one click, does not log out | 3.4 |
| Not by colour alone, keyboard | 8, 3.6, 5.10, 6.3 |
| Password never shown or asked for | 4.6 |
| Dark only, plain words | 10 |
| Out of scope: phone, notifications, several characters, accounts, light theme | not designed; narrow layout prepares for the phone |
