import { create } from "zustand"
import { toast } from "sonner"
import {
  type Flow,
  type Spell,
  type Switches,
  phaseOf,
  problemsOf,
} from "@/model/flow"
import { SPELLS } from "@/model/samples"
import { SCENARIOS, idle } from "@/model/scenarios"
import { type Session, second, stopped, withFlow } from "@/model/session"

export type Page = "now" | "flow" | "activities" | "screen" | "history"
export type Selection = { phase: string } | { rule: string } | null
export interface ActivitySwitches extends Switches {
  food: boolean
  ring: boolean
  tab: boolean
  dance: boolean
  chat: boolean
  relog: boolean
  bed: boolean
  sleep: boolean
}

interface Step {
  label: string
  draft: Flow
  inUse: Flow
  quick: boolean
  key?: string
}

interface Store {
  page: Page
  scenario: string
  ready: "ready" | "blocked"
  speed: number
  session: Session
  inUse: Flow
  draft: Flow
  spells: Spell[]
  on: ActivitySwitches
  past: Step[]
  future: Step[]
  selection: Selection
  showInUse: boolean
  view: "diagram" | "list"
  focusField: string | null

  go: (page: Page, selection?: Selection) => void
  load: (id: string) => void
  setSpeed: (speed: number) => void
  tick: () => void
  start: () => void
  stop: () => void
  done: () => void
  toFront: () => void
  tryNow: () => void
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

function readPlace(): { page: Page; selection: Selection } {
  const [page, kind, id] = location.hash.slice(1).split("/")
  const known = ["now", "flow", "activities", "screen", "history"].includes(
    page
  )
  return {
    page: known ? (page as Page) : "now",
    selection:
      kind === "phase" ? { phase: id } : kind === "rule" ? { rule: id } : null,
  }
}
const writePlace = (page: Page, selection: Selection) => {
  const place = selection
    ? "phase" in selection
      ? `/phase/${selection.phase}`
      : `/rule/${selection.rule}`
    : ""
  history.replaceState(null, "", `#${page}${page === "flow" ? place : ""}`)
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
    scenario: scenario.id,
    ready: built.ready ?? "ready",
    speed: 1,
    session: built.session,
    inUse: built.inUse,
    draft: orSame(built.draft, built.inUse),
    spells: SPELLS,
    on: {
      rune: true,
      restock: true,
      boots: true,
      food: true,
      ring: true,
      tab: false,
      dance: true,
      chat: true,
      relog: true,
      bed: true,
      sleep: false,
    },
    past: [],
    future: [],
    showInUse: false,
    view: "diagram",
    focusField: null,

    go: (page, selection = null) => {
      writePlace(page, selection)
      set({ page, selection, focusField: null })
    },
    load: (id) => {
      const next = SCENARIOS.find((s) => s.id === id)!.build()
      set({
        scenario: id,
        ready: "ready",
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
      const { session, inUse, spells, on } = get()
      set({ session: second(session, inUse, spells, on) })
    },
    start: () => {
      const { draft, spells, ready, session } = get()
      if (ready === "blocked" || problemsOf(draft, spells).length) {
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
      const { draft, spells, session } = get()
      if (problemsOf(draft, spells).length) return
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
  return problemsOf(draft, spells)
}
