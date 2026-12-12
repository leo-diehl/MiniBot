import type { Page } from "@/state/store"
const ABOUT: Record<string, [string, string]> = {
  activities: [
    "Activities",
    "Hotkeys, timers and messages for runes, food, ring, boots, turns and text.",
  ],
  screen: [
    "Screen",
    "Teach the bot where mana, soul and the containers are, on a picture of the game.",
  ],
  history: [
    "History",
    "Past sessions, incidents with their screenshots, and the log.",
  ],
}
export const Later = ({ page }: { page: Page }) => (
  <div className="p-5">
    <h1 className="text-lg font-semibold">{ABOUT[page][0]}</h1>
    <p className="mt-1 max-w-prose text-muted-foreground">{ABOUT[page][1]}</p>
    <p className="mt-4">Not in the prototype yet. Now and Flow come first.</p>
  </div>
)
