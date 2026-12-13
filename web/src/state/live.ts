/** The real bot: its state once a second, and the buttons that reach it. Without it (the prototype) nothing here runs. */

import { toast } from "sonner"
import type { Flow, Spell } from "@/model/flow"
import { idle } from "@/model/scenarios"
import type { Session } from "@/model/session"
import { type ActivitySwitches, useStore } from "./store"

interface Answer {
  session:
    | (Session & { mode: "running" | "ended" })
    | { mode: "idle" | "countdown"; count: number; now: number }
  flow: Flow
  spells: Spell[]
  on: ActivitySwitches
  activities: Record<keyof ActivitySwitches, { text: string; fine: boolean }>
  issues: string[]
}

/** The object from before when nothing changed, so the diagram is not drawn again every second. */
const same = <T>(before: T, after: T): T =>
  JSON.stringify(before) === JSON.stringify(after) ? before : after

function show({ session, ...rest }: Answer) {
  const s = useStore.getState()
  const flow = same(s.inUse, rest.flow)
  useStore.setState({
    session: {
      ...idle(session.now),
      ...session,
      ...("track" in session
        ? {
            track: same(s.session.track, session.track),
            events: same(s.session.events, session.events),
          }
        : {}),
    },
    inUse: flow,
    draft: flow,
    spells: same(s.spells, rest.spells),
    on: same(s.on, rest.on),
    bot: {
      lostAt: null,
      known: true,
      activities: rest.activities,
      issues: rest.issues,
    },
  })
}

let asked = 0
let shown = 0
/** Throws with a text for the user. Answers can overtake each other: an older one is not shown. */
async function ask(path: string, body?: object) {
  const number = ++asked
  let response: Response
  try {
    response = await fetch(`/api/${path}`, {
      signal: AbortSignal.timeout(6000),
      ...(body && {
        method: "POST",
        headers: { "X-MiniBot": "1", "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    })
  } catch {
    throw new Error("MiniBot doesn't answer. Is it open?")
  }
  const answer = await response.json()
  if (!response.ok) throw new Error(answer.error)
  if (number > shown) {
    shown = number
    show(answer)
  }
}

const command = async (path: string, body: object = {}) => {
  try {
    await ask(path, body)
    return true
  } catch (error) {
    toast.error((error as Error).message, { duration: 8000 })
    return false
  }
}

async function poll() {
  try {
    await ask("state")
  } catch {
    const { bot } = useStore.getState()
    useStore.setState({ bot: { ...bot!, lostAt: bot!.lostAt ?? Date.now() } })
  }
}

export function connect() {
  const nothing = () => {}
  useStore.setState({
    bot: { lostAt: null, known: false, activities: null, issues: [] },
    session: idle(Date.now()),
    tick: nothing,
    start: async () => {
      if (await command("start")) useStore.getState().go("now")
    },
    stop: async () => {
      if (await command("stop")) useStore.getState().go("now")
    },
    done: () => void command("done"),
    toFront: () => void command("front"),
    tryNow: () => void command("retry"),
    setSwitch: (name, on) => void command("switch", { name, on }),
    // Not saved by the bot yet, so they must not look as if they were.
    edit: nothing,
    quick: nothing,
    undo: nothing,
    redo: nothing,
    apply: nothing,
    discard: nothing,
    setSpell: nothing,
    addSpell: () => "",
    deleteSpell: nothing,
    setSetup: nothing,
    setArea: nothing,
    setRole: nothing,
    teach: nothing,
  })
  const again = async () => {
    await poll()
    setTimeout(again, 1000)
  }
  void again()
  // A hidden tab is slowed down by the browser: catch up at once.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void poll()
  })
}
