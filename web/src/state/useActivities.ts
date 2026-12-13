import {
  type Activity,
  castWords,
  isEnd,
  phaseOf,
  PAUSABLE,
  type Phase,
  bootsOf,
  has,
  ringOf,
  spellOf,
  type Own,
  ownAbout,
  phasesWith,
} from "@/model/flow"
import { readQuick } from "@/model/quick"
import { areasOf, usedBy } from "@/model/screen"
import { type Role, stateOf } from "@/model/session"
import { rangeWords } from "@/model/setup"
import { clock, countdown, plural, span } from "@/model/words"
import { neededBags, refusedLines, seenIn } from "./seen"
import { type ActivitySwitches, useStore } from "./store"

const isPaused = (p: Phase | undefined, id: string) =>
  PAUSABLE.some((a) => a.id === id) && !has(p, id as Activity)

/** The group of the blocks you made. */
export const YOURS = "Your own"

export type ActivityId =
  keyof ActivitySwitches | "always" | "end" | `own:${string}`
export interface ActivityLine {
  id: ActivityId
  label: string
  group: string
  /** The switch it has, if any. */
  key?: keyof ActivitySwitches
  /** The block you made, if it is one. */
  own?: Own
  status: string
  role: Role
}

/** The one line that says how each activity is doing. The same words on Now and Activities. */
export function useActivities(): ActivityLine[] {
  const s = useStore()
  const { session, on, setup, spells, own, inUse } = s
  const live = session.mode === "running"
  const phase = live ? phaseOf(inUse, session.phase) : undefined
  const spell = spells.find((x) => x.id === spellOf(phase))
  const state = stateOf(session, inUse, spells)
  const quiet = !session.front || !!session.away
  const uses = { flow: inUse, spells, setup, own, on }
  const casting = spells.filter((x) =>
    inUse.phases.some((p) => spellOf(p) === x.id)
  )
  const soon = (what: string, at: number) =>
    quiet
      ? "waits for the game"
      : `${what} in ${countdown((at - session.now) / 1000)}`

  /** The first thing on the screen this activity still needs. */
  const lacks = (id: string): string | null => {
    const mine = areasOf(setup, own).filter((a) =>
      id === "cast"
        ? ["mana", "soul"].includes(a.id)
        : id === "restock"
          ? a.id === "capacity"
          : id === "food"
            ? a.food
            : a.id === id
    )
    const gap = mine.find((a) => usedBy(a, uses).length && !seenIn(s, a).ok)
    if (gap) return `select the ${gap.label.toLowerCase()} area`
    if (id === "restock" && neededBags(s)) return `choose ${neededBags(s)}`
    if (id === "cast" && !casting.length) return "no phase casts a spell"
    if (id === "cast" && casting.some((x) => !x.hotkey))
      return "a spell has no hotkey"
    if (id === "food" && !setup.foods.some((f) => f.hotkey)) return "add a food"
    if (id === "ring" && !setup.ringOn) return "choose a hotkey"
    if (id === "chat" && !setup.messages.trim()) return "write a message"
    return null
  }
  const line = (
    id: keyof ActivitySwitches,
    label: string,
    group: string,
    words: string,
    ready: string
  ): ActivityLine => {
    const base = { id, label, group, key: id }
    if (!on[id]) return { ...base, status: "Off", role: "off" }
    const missing = lacks(id)
    if (missing)
      return { ...base, status: `Needs setup: ${missing}`, role: "needs" }
    if (!live) return { ...base, status: ready, role: "off" }
    if (isPaused(phase, id))
      return { ...base, status: "Paused in this phase", role: "off" }
    return { ...base, status: words, role: quiet ? "waiting" : "working" }
  }
  const bad = refusedLines(s).length
  const end = readQuick(inUse, "session_end")
  const limit =
    end.state === "in_step" && end.on && end.value ? end.value : null
  const rows = [
    line(
      "relog",
      "Reconnect",
      "Guards",
      "next break: server save, 09:55",
      "server save and dropped connections"
    ),
    line(
      "listen",
      "Listening",
      "Guards",
      session.heard?.length
        ? `${session.heard.at(-1)!.mine ? "you" : session.heard.at(-1)!.name} wrote at ${clock(session.heard.at(-1)!.at)}`
        : "nobody wrote to you",
      "notices when someone writes to you"
    ),
    {
      id: "always",
      label: "Always on",
      group: "Guards",
      status: "Focus, chat draft, pop-ups",
      role: "off",
    },
    line(
      "cast",
      "Casting",
      "Runes",
      !spell
        ? "nothing to cast in this phase"
        : session.trouble
          ? "the game refused the cast"
          : state.look === "waiting" && !state.front
            ? state.detail!.toLowerCase()
            : `${spell.name}, ${castWords(spell)}`,
      casting.map((x) => x.name).join(", ")
    ),
    line(
      "restock",
      "Restocking",
      "Runes",
      has(phase, "restock") ? "running" : "when blank runes run out",
      "when blank runes run out"
    ),
    line(
      "food",
      "Food",
      "Runes",
      soon("eats", session.next.food),
      `${setup.foods.map((f) => f.hotkey).join(", then ")} · ${rangeWords(setup.every.food, "s")}`
    ),
    line(
      "ring",
      "Ring",
      "Equipment",
      ringOf(phase) === "off"
        ? "taken off"
        : ringOf(phase) === "alone"
          ? "left alone"
          : `on since ${clock(session.enteredAt)}`,
      `on ${setup.ringOn}${setup.ringOff ? `, off ${setup.ringOff}` : ""}`
    ),
    line(
      "boots",
      "Soft boots",
      "Equipment",
      session.bootsOut
        ? "worn out, no spare pair"
        : bootsOf(phase) !== "on"
          ? bootsOf(phase) === "off"
            ? "taken off to save them"
            : "left alone"
          : "on, spare pair left",
      setup.spareFirst ? "spare pair first" : "no spare pair"
    ),
    line(
      "dance",
      "Turns",
      "Now and then",
      soon("turns", session.next.dance),
      rangeWords(setup.every.dance, "min")
    ),
    line(
      "chat",
      "Text",
      "Now and then",
      bad
        ? `${plural(bad, "line")} can't be used`
        : soon("writes", session.next.chat),
      `${plural(setup.messages.split("\n").filter((m) => m.trim()).length, "message")} · ${rangeWords(setup.every.chat, "min")}`
    ),
    {
      id: "end",
      label: "Session end",
      group: "Ending",
      status: !limit
        ? inUse.phases.some(isEnd)
          ? "when your flow says so"
          : "never by itself"
        : live
          ? `at ${clock(session.startedAt + limit * 60_000)}`
          : `after ${span(limit * 60)}`,
      role: "off",
    },
    ...own.map((o): ActivityLine => {
      const base = {
        id: `own:${o.id}` as const,
        label: o.name || "No name",
        group: YOURS,
        own: o,
      }
      if (o.off) return { ...base, status: "Off", role: "off" }
      if (!phasesWith(inUse, o).length)
        return { ...base, status: "No phase uses it yet", role: "off" }
      if (o.kind !== "notify" && !o.hotkey)
        return {
          ...base,
          status: "Needs setup: choose a hotkey",
          role: "needs",
        }
      return {
        ...base,
        status: ownAbout(o),
        role: live ? "working" : "off",
      }
    }),
  ] satisfies ActivityLine[] as ActivityLine[]
  const told = s.bot?.activities
  if (!told) return rows
  // The real bot says itself how each one is doing.
  return rows.map((row) => {
    const id = row.own ? row.id : row.key
    if (!id || (row.key && !on[row.key]) || !told[id]) return row
    const { text, fine } = told[id]
    if (row.own && (row.role === "off" || (fine && !live))) return row
    return {
      ...row,
      status: text,
      role: fine ? (live ? "working" : "off") : live ? "waiting" : "needs",
    }
  })
}
