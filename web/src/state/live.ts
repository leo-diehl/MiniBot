/**
 * The real bot. Its state comes once a second; what you edit here goes to it by itself.
 *
 * Edits work as in the prototype: the store changes at once. Then they are sent, and until the bot has them
 * its answers don't touch what you edited. Without the bot (the prototype) nothing here runs.
 */

import { toast } from "sonner"
import type { Flow, Own, Spell } from "@/model/flow"
import { type Past, type ToldIncident, explained } from "@/model/history"
import { idle } from "@/model/scenarios"
import {
  type Areas,
  type Bag,
  type Needed,
  type Size,
  type Verdict,
} from "@/model/screen"
import type { Session } from "@/model/session"
import type { Setup } from "@/model/setup"
import {
  type ActivitySwitches,
  type Blocker,
  type Bot,
  type TestRun,
  useStore,
} from "./store"

interface Answer {
  session:
    | (Session & { mode: "running" | "ended" })
    | { mode: "idle" | "countdown"; count: number; now: number }
  flow: Flow
  draft: Flow | null
  spells: Spell[]
  own: Own[]
  setup: Setup
  refused: Bot["refused"]
  on: ActivitySwitches
  activities: Bot["activities"]
  issues: Blocker[]
  screen: {
    size: Size | null
    picture: number | null
    scale: number
    areas: Areas
    seen: Record<string, Verdict>
    kept: Record<string, number>
    missingDigits: Record<string, string[]>
    bags: Bag[]
    missingRoles: Needed[]
    test: TestRun | null
  }
  history: string
  notifyReady: boolean
  otherSizes: string[]
}

/** The object from before when nothing changed, so the diagram is not drawn again every second. */
const same = <T>(before: T, after: T): T =>
  JSON.stringify(before) === JSON.stringify(after) ? before : after

const set = useStore.setState
const get = useStore.getState
const setBot = (change: Partial<Bot>) =>
  set({ bot: { ...get().bot!, ...change } })

// --- your edits ----------------------------------------------------------------

/** Counts them, so an answer knows whether something was edited after its question. */
let edits = 0
let unsent = { routine: false, setup: false, areas: new Set<string>() }
let sending = false
/** The store changes because the bot said so, not because of you. */
let showing = false
let timer: ReturnType<typeof setTimeout> | undefined
let line: Promise<boolean> = Promise.resolve(true)

const waiting = () => unsent.routine || unsent.setup || unsent.areas.size > 0

function watchEdits() {
  useStore.subscribe((s, before) => {
    if (showing) return
    const routine =
      s.inUse !== before.inUse ||
      s.draft !== before.draft ||
      s.spells !== before.spells ||
      s.own !== before.own
    const setup = s.setup !== before.setup
    const areas = Object.keys(s.areas).filter(
      (id) => s.areas[id] !== before.areas[id]
    )
    if (!routine && !setup && !areas.length) return
    edits++
    unsent.routine ||= routine
    unsent.setup ||= setup
    areas.forEach((id) => unsent.areas.add(id))
    clearTimeout(timer)
    // Text is typed letter by letter; a frame should show at once what is in it.
    timer = setTimeout(() => void flush(), areas.length ? 100 : 400)
  })
}

/** What has to be sent, each on its own: one that is refused must not hold back the others. */
function parcels(what: typeof unsent): { path: string; body: object }[] {
  const s = get()
  return [
    ...[...what.areas].map((id) => ({
      path: "area",
      body: { id, area: s.areas[id] ?? null },
    })),
    ...(what.routine
      ? [
          {
            path: "save",
            body: {
              spells: s.spells,
              own: s.own,
              flow: s.inUse,
              draft: s.draft === s.inUse ? null : s.draft,
            },
          },
        ]
      : []),
    ...(what.setup ? [{ path: "save", body: { setup: s.setup } }] : []),
  ]
}

/** Sends what was edited. False: the bot does not have all of it. */
function flush(): Promise<boolean> {
  clearTimeout(timer)
  return (line = line.then(send))
}
async function send(): Promise<boolean> {
  let fine = true
  if (!waiting()) return fine
  sending = true
  while (waiting()) {
    const what = unsent
    unsent = { routine: false, setup: false, areas: new Set() }
    try {
      // New foods have to be known before their areas.
      const all = parcels(what)
      for (const { path, body } of what.setup ? all.toReversed() : all)
        try {
          await ask(path, body)
        } catch (error) {
          if (error instanceof NoAnswer) throw error
          fine = false
          toast.error((error as Error).message, { duration: 8000 })
        }
    } catch {
      unsent = {
        routine: unsent.routine || what.routine,
        setup: unsent.setup || what.setup,
        areas: new Set([...unsent.areas, ...what.areas]),
      }
      timer = setTimeout(() => void flush(), 2000)
      sending = false
      return false
    }
  }
  sending = false
  await poll()
  return fine
}

// --- the bot's answers -----------------------------------------------------------

let known = ""
function show(answer: Answer, untouched: boolean) {
  const s = get()
  const { session, screen } = answer
  const flow = same(s.inUse, answer.flow)
  const before = s.bot!
  showing = true
  set({
    session: {
      ...idle(session.now),
      ...session,
      ...("track" in session
        ? {
            track: same(s.session.track, session.track),
            events: same(s.session.events, session.events),
            heard: same(s.session.heard, session.heard),
          }
        : {}),
    },
    on: same(s.on, answer.on),
    size: screen.size ? same(s.size, screen.size) : s.size,
    bags: same(s.bags, screen.bags),
    kept: screen.kept,
    missingDigits: screen.missingDigits,
    test: screen.test,
    ...(untouched && {
      inUse: flow,
      draft: answer.draft ? same(s.draft, answer.draft) : flow,
      spells: same(s.spells, answer.spells),
      own: same(s.own, answer.own),
      setup: same(s.setup, answer.setup),
      areas: same(s.areas, screen.areas),
    }),
    bot: {
      ...before,
      lostAt: null,
      known: true,
      activities: answer.activities,
      issues: answer.issues,
      refused: answer.refused,
      notifyReady: answer.notifyReady,
      otherSizes: answer.otherSizes,
      scale: screen.scale,
      seen: untouched ? screen.seen : before.seen,
      missingRoles: screen.missingRoles,
      picture: screen.picture
        ? before.picture?.at === screen.picture
          ? before.picture
          : { at: screen.picture, url: before.picture?.url ?? null }
        : null,
    },
  })
  showing = false
  if (screen.picture && before.picture?.at !== screen.picture)
    void loadPicture(screen.picture)
  if (answer.history !== known) {
    known = answer.history
    void loadHistory()
  }
}

async function loadPicture(at: number) {
  try {
    const url = URL.createObjectURL(await (await reach("picture")).blob())
    const { bot } = get()
    if (bot?.picture?.at !== at) return URL.revokeObjectURL(url)
    const old = bot.picture.url
    setBot({ picture: { at, url } })
    if (old) setTimeout(() => URL.revokeObjectURL(old), 1000)
  } catch (error) {
    setBot({ picture: null, pictureProblem: (error as Error).message })
  }
}

const SEEN = "minibot.seen"
async function loadHistory() {
  try {
    const { sessions, incidents } = (await (await reach("history")).json()) as {
      sessions: Past[]
      incidents: ToldIncident[]
    }
    const ids = incidents.map((i) => i.id)
    const stored = localStorage.getItem(SEEN)
    // Nobody wants to go through everything from before this page existed.
    if (stored === null) localStorage.setItem(SEEN, JSON.stringify(ids))
    set({
      sessions,
      incidents: incidents.map((i) => explained(i, sessions)),
      seen: stored === null ? ids : JSON.parse(stored),
    })
  } catch {
    known = "" // at the next answer again
  }
}

// --- asking ------------------------------------------------------------------------

class NoAnswer extends Error {}

/** Throws with a text for the user. With the ETag of the picture you have, the answer is 304 while that is still right. */
export async function reach(
  path: string,
  body?: object,
  patience = 6000,
  tag?: string | null
): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api/${path}`, {
      signal: AbortSignal.timeout(patience),
      ...(tag && { headers: { "If-None-Match": tag }, cache: "no-store" }),
      ...(body && {
        method: "POST",
        headers: { "X-MiniBot": "1", "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    })
  } catch {
    throw new NoAnswer("MiniBot doesn't answer. Is it open?")
  }
  if (response.ok || (tag && response.status === 304)) return response
  const { error } = await response.json().catch(() => ({}))
  const text = error ?? "MiniBot could not do that."
  throw response.status >= 500 ? new NoAnswer(text) : new Error(text)
}

/** A click, a key or text for the game itself. Null when it got it, else why not. */
export async function control(body: object): Promise<string | null> {
  try {
    await reach("control", body, 12_000)
    return null
  } catch (error) {
    return (error as Error).message
  }
}

let asked = 0
let shown = 0
/** Answers can overtake each other: an older one is not shown. */
async function ask(path: string, body?: object, patience?: number) {
  const [number, count, clean] = [++asked, edits, !sending && !waiting()]
  const answer = await (await reach(path, body, patience)).json().catch(() => {
    throw new NoAnswer("Something else answers in MiniBot's place.")
  })
  if (number < shown) return
  shown = number
  show(answer, clean && count === edits && !sending)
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
/** For what depends on what was just edited. */
const afterEdits = async (path: string, body: object = {}) =>
  (await flush()) && (await command(path, body))

async function poll() {
  try {
    await ask("state")
  } catch {
    setBot({ lostAt: get().bot!.lostAt ?? Date.now() })
  }
}

export function connect() {
  set({
    bot: {
      lostAt: null,
      known: false,
      activities: null,
      issues: [],
      picture: null,
      pictureProblem: null,
      takingPicture: false,
      scale: 1,
      seen: {},
      missingRoles: [],
      refused: [],
      notifyReady: true,
      otherSizes: [],
    },
    session: idle(Date.now()),
    sessions: [],
    incidents: [],
    seen: [],
    areas: {},
    bags: [],
    missingDigits: {},
    kept: {},
    tick: () => {},
    start: async () => {
      await afterEdits("start")
      get().go("now")
    },
    stop: async () => {
      if (await command("stop")) get().go("now")
    },
    done: () => void command("done"),
    toFront: () => void command("front"),
    testNotification: async (id) => {
      if (!(await flush())) return
      try {
        await ask("notify_test", { id }, 25_000)
        toast("Sent. Is it on your phone?")
      } catch (error) {
        toast.error((error as Error).message, { duration: 8000 })
      }
    },
    tryNow: () => void command("retry"),
    noAnswer: () => void command("no_answer"),
    answer: async (text, to, erase = false) =>
      (await command("answer", { text, to, erase }))
        ? (get().session.answer?.id ?? null)
        : null,
    goOn: () => void command("go_on"),
    logIn: () => void command("log_in"),
    restartTibia: () => void command("restart_tibia"),
    logOut: () => void command("log_out"),
    setSwitch: (name, on) => void command("switch", { name, on }),
    setRole: (id, role) => void afterEdits("role", { id, role }),
    teach: (id, text) => void afterEdits("teach", { id, text }),
    keep: (id) => void afterEdits("keep", { id }),
    runTest: (what) => void afterEdits("test", { what }),
    cancelTest: () => void command("test_cancel"),
    takePicture: async () => {
      if (get().bot!.takingPicture) return
      setBot({ takingPicture: true, pictureProblem: null })
      try {
        await flush()
        await ask("picture", {})
      } catch (error) {
        setBot({ pictureProblem: (error as Error).message })
      }
      setBot({ takingPicture: false })
    },
    see: (ids) => {
      const { seen, incidents } = get()
      const all = new Set([...seen, ...ids])
      // Reports are removed after a while; their names need not be kept.
      const kept = incidents.map((i) => i.id).filter((id) => all.has(id))
      localStorage.setItem(SEEN, JSON.stringify(kept))
      set({ seen: kept })
    },
  })
  watchEdits()
  const again = async () => {
    await poll()
    setTimeout(again, 1000)
  }
  void again()
  // A hidden tab is slowed down by the browser: catch up at once.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void poll()
  })
  // Closing the tab right after an edit.
  window.addEventListener("pagehide", () => {
    for (const { path, body } of parcels(unsent))
      void fetch(`/api/${path}`, {
        method: "POST",
        keepalive: true,
        headers: { "X-MiniBot": "1", "Content-Type": "application/json" },
        body: JSON.stringify(body),
      })
    unsent = { routine: false, setup: false, areas: new Set() }
  })
}
