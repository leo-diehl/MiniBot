# MiniBot web interface

Built from `docs/ui/02-ux-spec.md`. MiniBot serves the built page at http://localhost:8757 ("New interface" in its
window). **Now** is connected to the bot: what it does, Start, Stop and the switches. **Flow** shows the bot's routine but
cannot change it yet. Activities, Screen and History say that they are not connected.

After a change, build it for MiniBot: `npm run build`.

Served any other way (`npm run dev`) it is a prototype with fake data, on all five pages. The game picture on Screen and in
incidents is drawn, not a screenshot. To try the connected page without Tibia, run `python -m tests.fake_bot` in the
MiniBot folder: the real bot with a simulated game.

Run it (Node is in `../.tools/node` if it is not installed):

    npm install
    npm run dev

The "Prototype" button in the corner switches what the fake bot is doing, how fast time goes and how wide the window is.

- `src/model` – the flow (as in `src/flow.py`), quick choices, the fake bot and its scenarios. No React.
- `src/state/store.ts` – everything the pages share, and undo
- `src/state/live.ts` – the connection to the bot (`src/web_server.py`, `src/web_bridge.py`)
- `src/flow` – diagram, list and editor panels. `layout.ts` places the cards and draws the lines
- `src/screen` – the game picture, drawing and moving frames, and the panels beside it
- `src/pages`, `src/parts` – pages and shared pieces. `src/components/ui` is shadcn/ui on Base UI

Tests, all with `npm test`:

- `npm run test:unit` – the flow logic. `tests/shared/flows.json` holds examples that the bot's own tests run too
  (`tests/test_routine.py`), so both sides decide the same way. Add a case there when a rule of the flow changes
- `npm run test:e2e` – the pages, clicked through in the installed Chrome against the built app
