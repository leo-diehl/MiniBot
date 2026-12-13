import { type Activity, castWords, isEnd, phaseOf } from "@/model/flow"
import { readQuick } from "@/model/quick"
import { areasOf, look, missingRoles, usedBy } from "@/model/screen"
import { type Role, stateOf } from "@/model/session"
import { rangeWords, refusedMessages } from "@/model/setup"
import { clock, countdown, plural, span } from "@/model/words"
import { type ActivitySwitches, useStore } from "./store"

export type ActivityId = keyof ActivitySwitches | "always" | "end"
export interface ActivityLine {
  id: ActivityId
  label: string
  group: string
  /** The switch it has, if any. */
  key?: keyof ActivitySwitches
  status: string
  role: Role
}

/** The one line that says how each activity is doing. The same words on Now and Activities. */
export function useActivities(): ActivityLine[] {
  const s = useStore()
  const { session, on, setup, spells, inUse } = s
  const live = session.mode === "running"
  const phase = live ? phaseOf(inUse, session.phase) : undefined
  const spell = spells.find((x) => x.id === phase?.spell)
  const state = stateOf(session, inUse, spells)
  const quiet = !session.front || !!session.away
  const uses = { flow: inUse, spells, setup, on }
  const casting = spells.filter((x) =>
    inUse.phases.some((p) => p.spell === x.id)
  )
  const soon = (what: string, at: number) =>
    quiet
      ? "waits for the game"
      : `${what} in ${countdown((at - session.now) / 1000)}`

  /** The first thing on the screen this activity still needs. */
  const lacks = (id: string): string | null => {
    const mine = areasOf(setup).filter((a) =>
      id === "cast"
        ? ["mana", "soul"].includes(a.id)
        : id === "restock"
          ? a.id === "capacity"
          : id === "food"
            ? a.food
            : a.id === id
    )
    const gap = mine.find(
      (a) =>
        usedBy(a, uses).length &&
        (!s.areas[a.id] ||
          !look(a, s.areas[a.id], s.size, "1", s.missingDigits).ok)
    )
    if (gap) return `select the ${gap.label.toLowerCase()} area`
    if (id === "restock" && missingRoles(s.bags).length)
      return `choose ${missingRoles(s.bags).join(" and ")}`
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
    if (phase!.paused.includes(id as Activity))
      return { ...base, status: "Paused in this phase", role: "off" }
    return { ...base, status: words, role: quiet ? "waiting" : "working" }
  }
  const bad = refusedMessages(setup.messages).length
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
      phase?.job === "restock" ? "running" : "when blank runes run out",
      "when blank runes run out"
    ),
    line(
      "food",
      "Food",
      "Runes",
      soon("eats", session.next.food),
      `${setup.foods.map((f) => f.hotkey).join(", then ")} · ${rangeWords(setup.every.food, "min")}`
    ),
    line(
      "ring",
      "Ring",
      "Equipment",
      phase?.ring === "off"
        ? "taken off"
        : phase?.ring === "alone"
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
        : phase?.boots === "off"
          ? "taken off to save them"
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
  ] satisfies ActivityLine[] as ActivityLine[]
  const told = s.bot?.activities
  if (!told) return rows
  // The real bot says itself how each one is doing.
  return rows.map((row) => {
    if (!row.key || !on[row.key]) return row
    const { text, fine } = told[row.key]
    return {
      ...row,
      status: text,
      role: fine ? (live ? "working" : "off") : live ? "waiting" : "needs",
    }
  })
}
