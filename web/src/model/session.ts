/** A fake bot: one session that really follows its flow, so live values in the prototype behave like the real ones. */

import {
  isEnd,
  type Condition,
  type Flow,
  type Rule,
  type SensorId,
  type Spell,
  type Switches,
  SENSORS,
  describeCondition,
  exitsOf,
  phaseOf,
  skippedBecause,
  spellProblem,
  has,
  spellOf,
  BACK,
} from "./flow"
import type { Answer, Heard, Unanswered } from "./chat"
import type { Range, Setup } from "./setup"
import { clock } from "./words"

export interface Segment {
  phase: string
  label: string
  from: number
  to: number | null
}
export interface Happened {
  at: number
  text: string
  kind: "phase" | "incident" | "info"
}
export interface Trouble {
  title: string
  since: number
  nextTry: number
  tries: number
  check: { text: string; suspect?: boolean }[]
}

export interface Session {
  mode: "idle" | "countdown" | "running" | "ended"
  count: number
  now: number
  startedAt: number
  phase: string
  enteredAt: number
  reason: string
  held: Record<string, number>
  front: boolean
  /** Out of the game and coming back by itself. */
  away: { until: number | null; text: string } | null
  /** Why no key is sent although Tibia is in front. Only the real bot knows. */
  wait?: string | null
  /** What the real bot read. The fake one works it out from the fields below. */
  readings?: Readings
  /** The real bot is still checking that the last cast used mana. */
  confirming?: boolean
  trouble: Trouble | null
  soulReadable: boolean
  soulSeen: { value: number; at: number } | null
  mana: number
  soul: number
  blanks: number
  finished: number
  capacity: number
  bootsOut: boolean
  castAt: number | null
  next: { food: number; dance: number; chat: number }
  /** The phases before this one, the last one at the end: where "back" leads. Only the fake bot needs it. */
  path?: string[]
  /** Casts since this phase began. */
  phaseCasts?: number
  /** What was written lately, the newest last. */
  heard?: Heard[]
  unanswered?: Unanswered | null
  answer?: Answer | null
  track: Segment[]
  events: Happened[]
  casts: number
  runes: number
  manaSpent: number
  ended: { title: string; character: string; bad?: boolean } | null
}

export const MANA_FULL = 2310
const MANA_PER_SECOND = 985 / 48
const SOUL_PER_SECOND = 4 / 60
const RESTOCK_SECONDS = 70

export type Readings = Partial<Record<SensorId, number | boolean | null>>

/** What the bot reads in this phase: only what its spell and its ways out need. */
export function sensorsIn(
  flow: Flow,
  phaseId: string,
  spells: Spell[] = []
): Set<SensorId> {
  const phase = phaseOf(flow, phaseId)
  const needed = new Set(
    exitsOf(flow, phaseId).flatMap((r) => r.when.map((c) => c.sensor))
  )
  const spell = spells.find((s) => s.id === spellOf(phase))
  if (spell?.soul) needed.add("soul")
  if (spell?.mana) needed.add("mana")
  return needed
}

export function readingsOf(s: Session, flow: Flow): Readings {
  if (s.readings) return s.readings
  const all: Record<SensorId, number | boolean | null> = {
    soul: s.soulReadable ? Math.floor(s.soul) : null,
    mana: Math.floor(s.mana),
    capacity: s.capacity,
    blanks: s.blanks,
    finished_runes: s.finished,
    session_minutes: (s.now - s.startedAt) / 60000,
    phase_minutes: (s.now - s.enteredAt) / 60000,
    minutes_since_rune: s.castAt ? (s.now - s.castAt) / 60000 : 0,
    boots_worn: s.bootsOut,
    boots_out: s.bootsOut,
    restocked:
      has(phaseOf(flow, s.phase), "restock") &&
      s.now - s.enteredAt >= RESTOCK_SECONDS * 1000,
    restock_failed: false,
    session_runes: s.runes,
    phase_casts: s.phaseCasts ?? 0,
    casts_refused: !!s.trouble,
    ring_failed: false,
    out_minutes: 0,
    food_out: false,
    written_to: !!s.unanswered,
    staff_wrote: false,
    unanswered_minutes: s.unanswered ? (s.now - s.unanswered.since) / 60000 : 0,
    chat_unheard: false,
    quiet_minutes: s.heard?.length ? (s.now - s.heard.at(-1)!.at) / 60000 : 0,
  }
  const needed = sensorsIn(flow, s.phase)
  return Object.fromEntries(
    Object.entries(all).filter(([id]) => needed.has(id as SensorId))
  )
}

/** true, false, or null when the bot does not know. */
export function holdsNow(c: Condition, readings: Readings): boolean | null {
  if (!(c.sensor in readings)) return null
  const value = readings[c.sensor]!
  if (c.op === "unreadable") return value === null
  if (value === null) return null
  if (c.op === "is") return value === c.value
  if (c.value === null) return null
  return c.op === "<"
    ? (value as number) < (c.value as number)
    : (value as number) >= (c.value as number)
}

const holdKey = (r: Rule, i: number) => `${r.id}:${i}`

export interface Progress {
  condition: Condition
  holds: boolean
  value: number | boolean | null | undefined
  heldFor: number
}
export function progressOf(s: Session, flow: Flow, rule: Rule): Progress[] {
  const readings = readingsOf(s, flow)
  return rule.when.map((condition, i) => {
    const since = s.held[holdKey(rule, i)]
    const heldFor = since ? (s.now - since) / 1000 : 0
    return {
      condition,
      value: readings[condition.sensor],
      heldFor,
      holds:
        !!holdsNow(condition, readings) &&
        heldFor >= (condition.forSeconds ?? 0),
    }
  })
}

/** Would this rule fire now or within a minute? For "Ends now?". */
export function aboutToHold(s: Session, flow: Flow, rule: Rule): boolean {
  const readings = {
    ...readingsOf(s, flow),
    session_minutes: (s.now - s.startedAt) / 60000 + 1,
  }
  return (
    !rule.off &&
    rule.when.length > 0 &&
    rule.when.every((c) => holdsNow(c, readings) && !c.forSeconds)
  )
}

/** The phase that "back" leads to from here; the start if it is gone. */
export const before = (flow: Flow, path: string[]) =>
  path.findLast((id) => phaseOf(flow, id)) ?? flow.initial
/** The way here after this step. Back in a phase that is on it: what came after no longer counts. */
export const pathTo = (path: string[], from: string, to: string) =>
  path.includes(to) ? path.slice(0, path.indexOf(to)) : [...path, from]

function enter(s: Session, flow: Flow, to: string, reason: string): Session {
  const from = phaseOf(flow, s.phase)
  const target = phaseOf(flow, to)!
  const events: Happened[] = [
    {
      at: s.now,
      text: `${from?.label ?? "?"} → ${target.label}: ${reason}`,
      kind: "phase",
    },
    ...s.events,
  ]
  const track = [
    ...s.track.slice(0, -1),
    { ...s.track[s.track.length - 1], to: s.now },
  ]
  if (isEnd(target))
    return {
      ...s,
      mode: "ended",
      events,
      track,
      ended: {
        title: reason.charAt(0).toUpperCase() + reason.slice(1),
        character: "Logged out.",
      },
      phase: to,
    }
  return {
    ...s,
    phase: to,
    path: pathTo(s.path ?? [], s.phase, to),
    phaseCasts: 0,
    enteredAt: s.now,
    reason,
    held: {},
    events,
    track: [
      ...track,
      { phase: to, label: target.label, from: s.now, to: null },
    ],
  }
}

const REASONS: Partial<Record<string, string>> = {
  rest: "soul is low",
  recover: "soul recovered",
  out_of_blanks: "out of blank runes",
  restocked: "restocked",
  restock_failed: "could not restock",
  blanks_back: "blank runes are back",
  look_again: "looking for blanks again",
  boots_out: "out of soft boots",
  session_end: "session time reached",
  wound_down: "out of soft boots, and soul is restored",
  blanks_end: "out of blank runes, and soul is restored",
  wrote: "someone wrote to you",
  not_answered: "nobody answered",
  talk_over: "the conversation is over",
  not_heard: "Local Chat can't be read",
}

/** The rule that fires now, as FlowEngine.step in src/flow.py decides it, and since when each condition holds. */
export function nextRule(
  flow: Flow,
  phaseId: string,
  readings: Readings,
  since: Record<string, number>,
  now: number,
  enteredAt: number,
  on: Switches,
  path: string[] = []
): { rule: Rule | null; to: string | null; held: Record<string, number> } {
  const held = { ...since }
  let due: { rule: Rule; to: string } | null = null
  const staying =
    now - enteredAt < (phaseOf(flow, phaseId)?.minStay ?? 0) * 1000
  for (const rule of exitsOf(flow, phaseId)) {
    const all = rule.when.map((c, i) => {
      const holds = holdsNow(c, readings)
      const key = holdKey(rule, i)
      if (holds === false) delete held[key]
      if (!holds) return false
      held[key] ??= now
      return now - held[key] >= (c.forSeconds ?? 0) * 1000
    })
    const to = rule.to === BACK ? before(flow, path) : rule.to
    const works =
      !rule.off &&
      rule.to &&
      !skippedBecause(flow, rule, on) &&
      to !== phaseId &&
      (!staying || isEnd(phaseOf(flow, to)))
    if (!due && works && all.length && all.every(Boolean))
      due = { rule, to: to! }
  }
  return { rule: due?.rule ?? null, to: due?.to ?? null, held }
}

/** One second of the bot's life. */
export function second(
  s: Session,
  flow: Flow,
  spells: Spell[],
  on: Switches,
  every: Setup["every"]
): Session {
  if (s.mode === "countdown") {
    const count = s.count - 1
    return count > 0
      ? { ...s, count, now: s.now + 1000 }
      : {
          ...s,
          mode: "running",
          count: 0,
          now: s.now + 1000,
          startedAt: s.now + 1000,
          enteredAt: s.now + 1000,
          track: [{ ...s.track[0], from: s.now + 1000 }],
          events: [{ at: s.now + 1000, text: "Session started", kind: "info" }],
        }
  }
  if (s.mode !== "running") return { ...s, now: s.now + 1000 }
  let n: Session = { ...s, now: s.now + 1000 }
  if (n.away) {
    if (n.now < (n.away.until ?? 0)) return n
    n = {
      ...n,
      away: null,
      held: {},
      events: [
        { at: n.now, text: "Back in the game", kind: "info" },
        ...n.events,
      ],
    }
  }
  n.mana = Math.min(MANA_FULL, n.mana + MANA_PER_SECOND)
  n.soul = Math.min(200, n.soul + SOUL_PER_SECOND)
  if (n.soulReadable) n.soulSeen = { value: Math.floor(n.soul), at: n.now }

  const phase = phaseOf(flow, n.phase) ?? phaseOf(flow, flow.initial)!
  const spell = spells.find((x) => x.id === spellOf(phase))
  const casting =
    on.cast &&
    n.front &&
    spell &&
    !soulMissing(n, spell) &&
    !spellProblem(spell)
  if (n.trouble) {
    if (n.now >= n.trouble.nextTry && n.front)
      n.trouble = {
        ...n.trouble,
        tries: n.trouble.tries + 1,
        title: `The game refused the cast ${n.trouble.tries + 1} times`,
        nextTry: n.now + 300_000,
      }
  } else if (
    casting &&
    n.mana >= (spell.mana ?? 0) &&
    n.now - (n.castAt ?? 0) >= (spell.mana ? 2 : spell.every!) * 1000 &&
    (!spell.makesRune || n.blanks > 0)
  ) {
    n = {
      ...n,
      mana: n.mana - (spell.mana ?? 0),
      castAt: n.now,
      phaseCasts: (n.phaseCasts ?? 0) + 1,
      soul: n.soul - spell.soul,
      manaSpent: n.manaSpent + (spell.mana ?? 0),
    }
    if (spell.makesRune)
      n = {
        ...n,
        blanks: n.blanks - 1,
        finished: n.finished + 3,
        casts: n.casts + 1,
        runes: n.runes + 3,
      }
  }
  if (n.front) {
    const again = (due: number, { from, to }: Range, unit = 60_000) =>
      n.now >= due
        ? n.now + (from + Math.random() * ((to ?? from) - from)) * unit
        : due
    n.next = {
      food: again(n.next.food, every.food, 1000),
      dance: again(n.next.dance, every.dance),
      chat: again(n.next.chat, every.chat),
    }
  }

  const {
    rule: due,
    to,
    held,
  } = nextRule(
    flow,
    n.phase,
    readingsOf(n, flow),
    n.held,
    n.now,
    n.enteredAt,
    on,
    n.path
  )
  n.held = held
  if (!due) return n
  if (has(phase, "restock")) n = { ...n, blanks: n.blanks + 60, finished: 0 }
  return enter(
    n,
    flow,
    to!,
    (due.mark && REASONS[due.mark]) ||
      due.when.map(describeCondition).join(" and ")
  )
}

/** You say that it is over: back to the phase before. */
export const goOn = (s: Session, flow: Flow): Session =>
  enter(
    { ...s, unanswered: null },
    flow,
    before(flow, s.path ?? []),
    "you said so"
  )
export const logOut = (s: Session, flow: Flow): Session => {
  const end = flow.phases.find(isEnd)
  return end ? enter(s, flow, end.id, "you ended it") : s
}

export const stopped = (s: Session, flow: Flow): Session => ({
  ...s,
  mode: "ended",
  track: [
    ...s.track.slice(0, -1),
    { ...s.track[s.track.length - 1], to: s.now },
  ],
  events: [
    {
      at: s.now,
      text: `You stopped it in ${phaseOf(flow, s.phase)?.label ?? "its phase"}`,
      kind: "info",
    },
    ...s.events,
  ],
  ended: {
    title: "You stopped it",
    character: s.away
      ? "Your character is logged out."
      : "Your character is still logged in.",
  },
})

/** Applying edits: stay in the phase if it still exists, else start the flow again. */
export function withFlow(s: Session, flow: Flow): Session {
  if (s.mode !== "running") return s
  if (phaseOf(flow, s.phase) && !isEnd(phaseOf(flow, s.phase)))
    return { ...s, held: {} }
  const first = phaseOf(flow, flow.initial)!
  return {
    ...s,
    phase: first.id,
    enteredAt: s.now,
    reason: "your flow changed",
    held: {},
    events: [
      {
        at: s.now,
        text: `Back to ${first.label}: your flow changed`,
        kind: "phase",
      },
      ...s.events,
    ],
    track: [
      ...s.track.slice(0, -1),
      { ...s.track[s.track.length - 1], to: s.now },
      { phase: first.id, label: first.label, from: s.now, to: null },
    ],
  }
}

// --- what state is shown ------------------------------------------------------------------

export type Role = "working" | "waiting" | "needs" | "off"
export type Look =
  "idle" | "countdown" | "working" | "waiting" | "away" | "needs" | "ended"

export function stateOf(
  s: Session,
  flow: Flow,
  spells: Spell[]
): {
  look: Look
  role: Role
  word: string
  detail: string | null
  front?: boolean
} {
  if (s.mode === "idle")
    return { look: "idle", role: "off", word: "Not running", detail: null }
  if (s.mode === "countdown")
    return {
      look: "countdown",
      role: "waiting",
      word: `Starting in ${s.count}`,
      detail: "Switch to Tibia now",
    }
  if (s.mode === "ended")
    return {
      look: "ended",
      role: s.ended?.bad ? "needs" : "off",
      word: "Ended",
      detail: `${s.ended?.title}, ${clock(s.track.at(-1)?.to ?? s.now)}`,
    }
  if (s.away)
    return {
      look: "away",
      role: "waiting",
      word: "Logged out",
      detail: s.away.text,
    }
  // Nothing is sent to the game in it, so nothing else matters.
  if (phaseOf(flow, s.phase)?.mark === "talking")
    return {
      look: "waiting",
      role: "waiting",
      word: "Waiting",
      detail: null,
    }
  if (s.trouble && s.trouble.tries >= 3)
    return {
      look: "needs",
      role: "needs",
      word: "Needs you",
      detail: s.trouble.title,
    }
  if (unreadFor(s) >= 120)
    return {
      look: "needs",
      role: "needs",
      word: "Needs you",
      detail: "Soul can't be read",
    }
  if (!s.front)
    return {
      look: "waiting",
      role: "waiting",
      word: "Waiting",
      detail: "Goes on when Tibia is in front",
      front: true,
    }
  if (s.wait)
    return { look: "waiting", role: "waiting", word: "Waiting", detail: s.wait }
  if (s.trouble)
    return {
      look: "waiting",
      role: "waiting",
      word: "Waiting",
      detail: "The game refused the cast",
    }
  const spell = spells.find((x) => x.id === spellOf(phaseOf(flow, s.phase)))
  const missing =
    spell &&
    (soulMissing(s, spell) ??
      (spell.mana && s.readings?.mana === null
        ? "Mana can't be read. Casting waits"
        : null))
  if (missing)
    return {
      look: "waiting",
      role: "waiting",
      word: "Waiting",
      detail: missing,
    }
  return { look: "working", role: "working", word: "Working", detail: null }
}
/** Why a spell that uses soul has to wait, or null. Other spells never look at soul. */
export const soulMissing = (s: Session, spell: Spell): string | null =>
  !spell.soul
    ? null
    : !s.soulReadable
      ? "Soul can't be read. Casting waits"
      : !s.readings && Math.floor(s.soul) < spell.soul
        ? `Soul is ${Math.floor(s.soul)}. ${spell.name} uses ${spell.soul}`
        : null
export const unreadFor = (s: Session) =>
  s.soulReadable ? 0 : (s.now - (s.soulSeen?.at ?? s.enteredAt)) / 1000

/** Time spent per phase, for the result and the diagram. */
export function timeIn(
  s: Session,
  phaseId: string
): { minutes: number; times: number } {
  const parts = s.track.filter((t) => t.phase === phaseId)
  return {
    minutes: Math.round(
      parts.reduce((sum, t) => sum + ((t.to ?? s.now) - t.from), 0) / 60000
    ),
    times: parts.length,
  }
}

export const sensorLabel = (id: SensorId) => SENSORS[id].label
