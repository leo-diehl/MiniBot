import { create } from "zustand"
import { type Incident, type Past, PAST, incidentsOf } from "@/model/history"
import {
  type Area,
  type Areas,
  type Bag,
  type Needed,
  type Role,
  type Verdict,
  type Size,
  OTHER_SIZE,
  USUAL_SIZE,
  areasOf,
  guessedAreas,
  look,
  sampleAreas,
  sampleBags,
  usedBy,
} from "@/model/screen"
import { type Setup, sampleSetup } from "@/model/setup"
import { toast } from "sonner"
import {
  newId,
  type Flow,
  type Spell,
  type Switches,
  phaseOf,
  problemsOf,
  type Own,
  type OwnKind,
} from "@/model/flow"
import { SPELLS } from "@/model/samples"
import { SCENARIOS, idle } from "@/model/scenarios"
import { type Heard, hear } from "@/model/chat"
import {
  type Session,
  goOn,
  logOut,
  second,
  stopped,
  withFlow,
} from "@/model/session"

export type Page = "now" | "flow" | "activities" | "screen" | "history"
export type Selection = { phase: string } | { rule: string } | null
export interface ActivitySwitches extends Switches {
  food: boolean
  ring: boolean
  dance: boolean
  chat: boolean
  relog: boolean
  listen: boolean
}

/** Where things are on the screen, for a scenario. */
function screenOf(id: string): { size: Size; areas: Areas } {
  if (id === "newsize")
    return { size: OTHER_SIZE, areas: guessedAreas(sampleSetup()) }
  const areas = sampleAreas()
  return {
    size: USUAL_SIZE,
    areas: id === "blocked" ? { ...areas, soul: null, capacity: null } : areas,
  }
}

/** A test that clicks in the game. */
export interface TestRun {
  what: "bed" | "restock"
  /** Seconds left to switch to Tibia. */
  count: number
  done: boolean
  ok: boolean | null
  text: string
  at: number | null
}

/** The real bot, when the page is served by one. */
export interface Bot {
  /** Since when it does not answer. */
  lostAt: number | null
  /** It has answered at least once. */
  known: boolean
  /** For each switch, and "own:<id>" for the blocks you made. */
  activities: Record<string, { text: string; fine: boolean }> | null
  issues: Blocker[]
  /** The picture of the game the areas are drawn on. */
  picture: { at: number; url: string | null } | null
  pictureProblem: string | null
  takingPicture: boolean
  scale: number
  seen: Record<string, Verdict>
  missingRoles: Needed[]
  refused: { line: number; why: string }[]
  /** Both keys for notifications are in the Keychain. */
  notifyReady: boolean
  /** Window sizes of Tibia for which every area is set that is missing now. */
  otherSizes: string[]
}

export interface Blocker {
  text: string
  /** Without one it can't be fixed on this page. */
  action?: string | null
  page?: Page | null
  sub?: string | null
}
/** Everything that keeps a session from starting, each with the place to fix it. */
export function blockers(s: Store): Blocker[] {
  if (s.bot) return s.bot.issues
  const uses = {
    flow: s.draft,
    spells: s.spells,
    setup: s.setup,
    own: s.own,
    on: s.on,
  }
  const out: Blocker[] = areasOf(s.setup, s.own)
    .filter((a) => a.kind === "number" && !a.food && usedBy(a, uses).length)
    .flatMap((a): Blocker[] => {
      const area = s.areas[a.id]
      if (!area)
        return [
          {
            text: `Select the ${a.label.toLowerCase()} area.`,
            action: "Select it",
            page: "screen",
            sub: a.id,
          },
        ]
      const seen = look(a, area, s.size, "1", [])
      return area.guess
        ? [
            {
              text: `New window size: is the ${a.label.toLowerCase()} area right?`,
              action: "Check it",
              page: "screen",
              sub: a.id,
            },
          ]
        : seen.ok
          ? []
          : [
              {
                text: `${a.label}: ${seen.text.toLowerCase()}.`,
                action: "Fix it",
                page: "screen",
                sub: a.id,
              },
            ]
    })
  const count = problemsOf(s.draft, s.spells, s.own).length
  if (count)
    out.push({
      text: `Your flow has ${count === 1 ? "1 problem" : `${count} problems`}.`,
      action: "Show",
      page: "flow",
    })
  return out
}

interface Step {
  label: string
  draft: Flow
  inUse: Flow
  quick: boolean
  key?: string
}

interface Store {
  /** null: the prototype with its fake bot. */
  bot: Bot | null
  page: Page
  scenario: string
  /** What is open on the pages that have a list: one activity, area, session or incident. */
  sub: string | null
  setup: Setup
  size: Size
  areas: Areas
  bags: Bag[]
  /** Digits that are not taught, for each font. */
  missingDigits: Record<string, string[]>
  /** When the pictures of the ring and boots slots were kept. */
  kept: Record<string, number>
  test: TestRun | null
  sessions: Past[]
  incidents: Incident[]
  seen: string[]
  speed: number
  session: Session
  inUse: Flow
  draft: Flow
  spells: Spell[]
  own: Own[]
  on: ActivitySwitches
  past: Step[]
  future: Step[]
  selection: Selection
  showInUse: boolean
  view: "diagram" | "list"
  focusField: string | null

  go: (page: Page, selection?: Selection) => void
  open: (page: Page, sub: string | null) => void
  setSetup: (change: Partial<Setup>) => void
  setSpell: (id: string, change: Partial<Spell>) => void
  addSpell: () => string
  deleteSpell: (id: string) => void
  setOwn: (id: string, change: Partial<Own>) => void
  addOwn: (kind: OwnKind) => string
  deleteOwn: (id: string) => void
  setArea: (id: string, area: Area | null) => void
  setRole: (id: string, role: Role) => void
  teach: (id: string, text: string) => void
  keep: (id: string) => void
  runTest: (what: TestRun["what"]) => void
  cancelTest: () => void
  takePicture: () => void
  see: (ids: string[]) => void
  load: (id: string) => void
  setSpeed: (speed: number) => void
  tick: () => void
  start: () => void
  stop: () => void
  done: () => void
  toFront: () => void
  tryNow: () => void
  testNotification: (id: string) => Promise<void>
  /** You have seen what somebody wrote, and that is enough. */
  noAnswer: () => void
  /** Writes it in the game. The number of the answer, or null when the bot can't. `erase`: also half-typed text of yours. */
  answer: (
    text: string,
    to: string | null,
    erase?: boolean
  ) => Promise<number | null>
  goOn: () => void
  /** Out of the game: fill in the password and press Enter now. */
  logIn: () => void
  /** Out of the game: quit Tibia and open its launcher, which installs an update first. */
  restartTibia: () => void
  logOut: () => void
  /** Only in the prototype: somebody writes, or you do. */
  hear: (message: Omit<Heard, "at">) => void
  setSwitch: (key: keyof ActivitySwitches, value: boolean) => void
  select: (selection: Selection, field?: string) => void
  setView: (view: "diagram" | "list") => void
  setShowInUse: (value: boolean) => void
  /** A flow edit: waits for Apply while a session runs. Edits with the same key are one undo step. */
  edit: (label: string, change: (flow: Flow) => Flow, key?: string) => void
  /** A quick choice: takes effect at once, in the flow in use and in the edits. */
  quick: (label: string, change: (flow: Flow) => Flow) => void
  undo: () => void
  redo: () => void
  apply: () => void
  discard: () => void
}

const running = (s: Session) => s.mode === "running" || s.mode === "countdown"
const STEPS = 100
/** One object when both are equal, so "are there edits?" is a plain comparison. */
const orSame = (draft: Flow, inUse: Flow) =>
  JSON.stringify(draft) === JSON.stringify(inUse) ? inUse : draft

function readPlace(): { page: Page; selection: Selection; sub: string | null } {
  const [page, kind, id] = location.hash.slice(1).split("/")
  const known = ["now", "flow", "activities", "screen", "history"].includes(
    page
  )
  return {
    page: known ? (page as Page) : "now",
    sub:
      known && page !== "flow" && page !== "now"
        ? [kind, id].filter(Boolean).join("/") || null
        : null,
    selection:
      kind === "phase" ? { phase: id } : kind === "rule" ? { rule: id } : null,
  }
}
/** Back goes to the page before. Moving around inside a page is not a step, except in History. */
const goPlace = (page: Page, rest: string) => {
  const place = `#${page}${rest}`
  if (place === location.hash) return
  if (readPlace().page === page && page !== "history")
    history.replaceState(null, "", place)
  else history.pushState(null, "", place)
}
const writePlace = (page: Page, selection: Selection) => {
  const place = selection
    ? "phase" in selection
      ? `/phase/${selection.phase}`
      : `/rule/${selection.rule}`
    : ""
  goPlace(page, page === "flow" ? place : "")
}

export const useStore = create<Store>((set, get) => {
  const first =
    new URLSearchParams(location.search).get("scenario") ?? "working"
  const scenario = SCENARIOS.find((s) => s.id === first) ?? SCENARIOS[0]
  const built = scenario.build()

  const remember = (label: string, quick: boolean, key?: string) => {
    const { past, draft, inUse } = get()
    const last = past.at(-1)
    if (key && last?.key === key) return { past, future: [] }
    return {
      past: [...past, { label, draft, inUse, quick, key }].slice(-STEPS),
      future: [],
    }
  }

  return {
    ...readPlace(),
    bot: null,
    scenario: scenario.id,
    setup: sampleSetup(),
    ...screenOf(scenario.id),
    bags: sampleBags(),
    missingDigits: { food: ["4", "7"] },
    kept: {
      ring: new Date(2026, 11, 12, 10, 40).getTime(),
      boots: new Date(2026, 11, 12, 10, 40).getTime(),
    },
    test: null,
    sessions: PAST,
    incidents: PAST.flatMap(incidentsOf),
    seen: PAST.slice(1).flatMap((p) => incidentsOf(p).map((i) => i.id)),
    speed: 1,
    session: built.session,
    inUse: built.inUse,
    draft: orSame(built.draft, built.inUse),
    spells: SPELLS,
    own: [],
    on: {
      cast: true,
      restock: true,
      boots: true,
      food: true,
      ring: true,
      dance: true,
      chat: true,
      relog: true,
      listen: true,
    },
    past: [],
    future: [],
    showInUse: false,
    view: "diagram",
    focusField: null,

    go: (page, selection = null) => {
      writePlace(page, selection)
      set({ page, selection, sub: null, focusField: null })
    },
    open: (page, sub) => {
      goPlace(page, sub ? `/${sub}` : "")
      set({ page, sub, selection: null, focusField: null })
    },
    setSetup: (change) => set({ setup: { ...get().setup, ...change } }),
    setSpell: (id, change) =>
      set({
        spells: get().spells.map((s) =>
          s.id === id ? { ...s, ...change } : s
        ),
      }),
    addSpell: () => {
      const id = newId("s")
      const spell: Spell = {
        id,
        name: "New spell",
        hotkey: "",
        mana: null,
        every: null,
        soul: 0,
        makesRune: false,
      }
      set({ spells: [...get().spells, spell] })
      return id
    },
    deleteSpell: (id) => {
      const { spells } = get()
      const name = spells.find((s) => s.id === id)?.name
      set({ spells: spells.filter((s) => s.id !== id) })
      toast(`Deleted ${name}.`, {
        duration: 10_000,
        action: { label: "Undo", onClick: () => set({ spells }) },
      })
    },
    setOwn: (id, change) =>
      set({
        own: get().own.map((o) => (o.id === id ? { ...o, ...change } : o)),
      }),
    addOwn: (kind) => {
      const id = newId("o")
      const name = {
        slot: "Amulet",
        press: "Mana potion",
        notify: "Someone writes",
      }[kind]
      const names = get().own.map((o) => o.name)
      let n = 1
      while (names.includes(n > 1 ? `${name} ${n}` : name)) n++
      const own: Own = {
        id,
        kind,
        name: n > 1 ? `${name} ${n}` : name,
        hotkey: "",
        when: {
          slot: [],
          press: [{ sensor: "mana" as const, op: "<" as const, value: null }],
          notify: [
            { sensor: "written_to" as const, op: "is" as const, value: true },
          ],
        }[kind],
        every: null,
        ...(kind === "notify" && {
          text: "Someone is talking to you",
          urgent: true,
        }),
      }
      set({ own: [...get().own, own] })
      return id
    },
    deleteOwn: (id) => {
      const { own } = get()
      const name = own.find((o) => o.id === id)?.name
      set({ own: own.filter((o) => o.id !== id) })
      toast(`Deleted ${name}.`, {
        duration: 10_000,
        action: { label: "Undo", onClick: () => set({ own }) },
      })
    },
    setArea: (id, area) => set({ areas: { ...get().areas, [id]: area } }),
    setRole: (id, role) =>
      set({
        // There is one work bag: choosing a second moves the role.
        bags: get().bags.map((b) =>
          b.id === id
            ? { ...b, role }
            : role === "work" && b.role === "work"
              ? { ...b, role: "none" }
              : b
        ),
      }),
    teach: (_, text) => {
      const food = get().missingDigits.food.filter((d) => !text.includes(d))
      set({ missingDigits: { food } })
    },
    keep: (id) => set({ kept: { ...get().kept, [id]: get().session.now } }),
    runTest: (what) => {
      const test = { what, count: 5, done: false, ok: null, text: "", at: null }
      set({ test })
      const timer = setInterval(() => {
        const now = get().test
        if (!now || now.done) return clearInterval(timer)
        set({
          test:
            now.count > 1
              ? { ...now, count: now.count - 1 }
              : {
                  ...now,
                  done: true,
                  ok: true,
                  at: get().session.now,
                  text:
                    what === "bed"
                      ? "The dialog opened and was closed again."
                      : "Moved one stack from the supply to the work bag.",
                },
        })
      }, 1000)
    },
    cancelTest: () => set({ test: null }),
    takePicture: () => {},
    see: (ids) => set({ seen: [...new Set([...get().seen, ...ids])] }),
    load: (id) => {
      const next = SCENARIOS.find((s) => s.id === id)!.build()
      set({
        scenario: id,
        ...screenOf(id),
        ...next,
        draft: orSame(next.draft, next.inUse),
        past: [],
        future: [],
        selection: null,
        showInUse: false,
      })
    },
    setSpeed: (speed) => set({ speed }),
    tick: () => {
      const { session, inUse, spells, on, setup } = get()
      set({ session: second(session, inUse, spells, on, setup.every) })
    },
    start: () => {
      const { draft, session } = get()
      if (blockers(get()).length) {
        get().go("now")
        if (session.mode === "ended") get().done()
        requestAnimationFrame(() =>
          document.querySelector<HTMLElement>("[data-fix]")?.focus()
        )
        return
      }
      const now = session.now
      const start = phaseOf(draft, draft.initial)!
      set({
        page: "now",
        inUse: draft,
        showInUse: false,
        session: {
          ...idle(now),
          mode: "countdown",
          count: 5,
          phase: start.id,
          enteredAt: now,
          reason: "since the start",
          track: [{ phase: start.id, label: start.label, from: now, to: null }],
        },
      })
      writePlace("now", null)
    },
    stop: () => {
      const { session, inUse } = get()
      set({
        session:
          session.mode === "countdown"
            ? { ...session, mode: "idle" }
            : stopped(session, inUse),
        page: "now",
        selection: null,
      })
      writePlace("now", null)
    },
    done: () => set({ session: idle(get().session.now), inUse: get().draft }),
    toFront: () => set({ session: { ...get().session, front: true } }),
    tryNow: () => {
      const { session } = get()
      set({
        session: {
          ...session,
          trouble: null,
          capacity: 212,
          finished: 0,
          castAt: session.now,
          events: [
            { at: session.now, text: "Casting again", kind: "info" },
            ...session.events,
          ],
        },
      })
    },
    testNotification: async () => {
      toast("The prototype sends nothing.")
    },
    noAnswer: () => set({ session: { ...get().session, unanswered: null } }),
    answer: async (text, to) => {
      const id = (get().session.answer?.id ?? 0) + 1
      const tell = (state: "sending" | "sent") =>
        set({
          session: {
            ...get().session,
            answer: { id, state, why: null, draft: null },
          },
        })
      tell("sending")
      setTimeout(() => {
        get().hear({ name: "Orla Venn", text, mine: true, private: !!to })
        tell("sent")
      }, 1000)
      return id
    },
    goOn: () => set({ session: goOn(get().session, get().inUse) }),
    logIn: () => {
      const { session } = get()
      if (session.away)
        set({
          session: {
            ...session,
            away: { until: session.now + 3000, text: "Logging in" },
          },
        })
    },
    restartTibia: () => {
      const { session } = get()
      if (session.away)
        set({
          session: {
            ...session,
            away: { until: session.now + 12_000, text: "Restarting Tibia" },
          },
        })
    },
    logOut: () => set({ session: logOut(get().session, get().inUse) }),
    hear: (message) => set({ session: hear(get().session, message) }),
    setSwitch: (key, value) => set({ on: { ...get().on, [key]: value } }),
    select: (selection, field) => {
      if (get().page === "flow") writePlace("flow", selection)
      set({ selection, focusField: field ?? null })
    },
    setView: (view) => set({ view }),
    setShowInUse: (showInUse) => set({ showInUse }),
    edit: (label, change, key) => {
      toast.dismiss()
      const step = remember(label, false, key)
      const draft = orSame(change(get().draft), get().inUse)
      set({
        ...step,
        draft,
        ...(running(get().session) ? {} : { inUse: draft }),
      })
    },
    quick: (label, change) => {
      toast.dismiss()
      const { draft, inUse, session } = get()
      const next = change(inUse)
      set({
        ...remember(label, true),
        draft: draft === inUse ? next : orSame(change(draft), next),
        inUse: next,
        session: withFlow(session, next),
      })
    },
    undo: () => step(set, get, "past", "future"),
    redo: () => step(set, get, "future", "past"),
    apply: () => {
      const { draft, spells, own, session } = get()
      if (problemsOf(draft, spells, own).length) return
      set({ inUse: draft, session: withFlow(session, draft), showInUse: false })
      toast("Your edits are in use")
    },
    discard: () => {
      set({
        ...remember("discard edits", false),
        draft: get().inUse,
        selection: null,
        showInUse: false,
      })
      toast("Edits discarded", {
        action: { label: "Undo", onClick: get().undo },
        duration: 10_000,
      })
    },
  }
})

type Get = () => Store
type Set = (part: Partial<Store>) => void
function step(
  set: Set,
  get: Get,
  from: "past" | "future",
  to: "past" | "future"
) {
  const s = get()
  const back = s[from].at(-1)
  if (!back) return
  // An older "Undo" message would now undo the wrong step.
  toast.dismiss()
  const here: Step = { ...back, draft: s.draft, inUse: s.inUse, key: undefined }
  const live = running(s.session) && !back.quick
  const inUse = live ? s.inUse : back.inUse
  const gone =
    s.selection &&
    ("phase" in s.selection
      ? !phaseOf(back.draft, s.selection.phase) && s.selection.phase !== "*"
      : !back.draft.rules.some(
          (r) => r.id === (s.selection as { rule: string }).rule
        ))
  set({
    [from]: s[from].slice(0, -1),
    [to]: [...s[to], here],
    draft: back.draft,
    inUse,
    session: live ? s.session : withFlow(s.session, inUse),
    ...(gone ? { selection: null } : {}),
  } as Partial<Store>)
}

export const useRunning = () => useStore((s) => running(s.session))
export const useProblems = () => {
  const draft = useStore((s) => s.draft)
  const spells = useStore((s) => s.spells)
  const own = useStore((s) => s.own)
  return problemsOf(draft, spells, own)
}

window.addEventListener("popstate", () => useStore.setState(readPlace()))
