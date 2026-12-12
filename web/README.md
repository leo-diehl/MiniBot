# MiniBot web interface

A prototype with fake data, built from `docs/ui/02-ux-spec.md`. All five pages are there; the connection to the bot comes
next. The game picture on Screen and in incidents is drawn, not a screenshot.

Run it (Node is in `../.tools/node` if it is not installed):

    npm install
    npm run dev

The "Prototype" button in the corner switches what the fake bot is doing, how fast time goes and how wide the window is.

- `src/model` – the flow (as in `src/flow.py`), quick choices, the fake bot and its scenarios. No React.
- `src/state/store.ts` – everything the pages share, and undo
- `src/flow` – diagram, list and editor panels. `layout.ts` places the cards and draws the lines
- `src/screen` – the game picture, drawing and moving frames, and the panels beside it
- `src/pages`, `src/parts` – pages and shared pieces. `src/components/ui` is shadcn/ui on Base UI
