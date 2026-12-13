/** The areas the bot looks at, on a made-up game window. A frame in the wrong place really does not read. */

import {
  type Flow,
  type Own,
  type Spell,
  phasesWith,
  blockOf,
  spellOf,
} from "./flow"
import type { Session } from "./session"
import type { Food, Setup } from "./setup"

export interface Rect {
  x: number
  y: number
  w: number
  h: number
}
export interface Size {
  w: number
  h: number
}
/** `guess`: carried over from another window size and not confirmed yet. */
export interface Area extends Rect {
  guess?: boolean
}
export type Areas = Record<string, Area | null>

export const USUAL_SIZE: Size = { w: 1728, h: 1084 }
export const OTHER_SIZE: Size = { w: 1920, h: 1055 }

export interface AreaInfo {
  id: string
  label: string
  kind: "number" | "picture" | "point"
  /** Where it is in the usual window, and the edge it keeps its distance to. */
  at: Rect
  edge: "right" | "bottom" | "middle"
  how: string
  food?: string
  /** The equipment slot you made. */
  own?: string
}

const FIXED: AreaInfo[] = [
  {
    id: "mana",
    label: "Mana",
    kind: "number",
    edge: "right",
    at: { x: 1570, y: 150, w: 42, h: 11 },
    how: "Draw a frame around the number only. Leave about 2 points of space around it.",
  },
  {
    id: "soul",
    label: "Soul",
    kind: "number",
    edge: "right",
    at: { x: 1592, y: 264, w: 22, h: 9 },
    how: "Draw a frame around the number only. Leave about 2 points of space around it.",
  },
  {
    id: "capacity",
    label: "Free capacity",
    kind: "number",
    edge: "right",
    at: { x: 1588, y: 284, w: 26, h: 9 },
    how: "Draw a frame around the number only. Leave about 2 points of space around it.",
  },
  {
    id: "ring",
    label: "Empty ring slot",
    kind: "picture",
    edge: "right",
    at: { x: 1556, y: 330, w: 32, h: 32 },
    how: "Take your ring off, so the slot is empty. Then draw a frame around the slot.",
  },
  {
    id: "boots",
    label: "Worn boots",
    kind: "picture",
    edge: "right",
    at: { x: 1592, y: 366, w: 32, h: 32 },
    how: "Put worn-out boots in the slot. Then draw a frame around the slot.",
  },
  {
    id: "bed",
    label: "Bed",
    kind: "point",
    edge: "middle",
    at: { x: 797, y: 451, w: 30, h: 30 },
    how: "Click the middle of the bed.",
  },
]

export const areasOf = (setup: Setup, own: Own[] = []): AreaInfo[] => [
  ...FIXED.slice(0, 3),
  ...setup.foods.map((f, i): AreaInfo => ({
    id: `food_${f.id}`,
    label: `${f.name || f.hotkey || "Food"} count`,
    kind: "number",
    edge: "bottom",
    at: { x: 1402 + i * 36, y: 1051, w: 14, h: 8 },
    how: `Draw a frame around the small number on the ${f.hotkey || "food"} button.`,
    food: f.id,
  })),
  ...FIXED.slice(3, 5),
  ...own
    .filter((o) => o.kind === "slot")
    .map((o): AreaInfo => ({
      id: `slot_${o.id}`,
      label: `${o.name || "Your"} slot`,
      kind: "picture",
      edge: "right",
      at: { x: 1520, y: 294, w: 32, h: 32 },
      how: "Take it off, so the slot is empty. Then draw a frame around the slot.",
      own: o.id,
    })),
  ...FIXED.slice(5),
]

/** The place in a window of another size: the game's panels stick to its edges. */
export function placeIn(info: AreaInfo, size: Size): Rect {
  const dx = size.w - USUAL_SIZE.w
  const dy = size.h - USUAL_SIZE.h
  return {
    ...info.at,
    x:
      info.at.x +
      (info.edge === "right"
        ? dx
        : info.edge === "middle"
          ? Math.round(dx / 2)
          : 0),
    y:
      info.at.y +
      (info.edge === "bottom"
        ? dy
        : info.edge === "middle"
          ? Math.round(dy / 2)
          : 0),
  }
}

export const around = (r: Rect, by: number): Rect => ({
  x: r.x - by,
  y: r.y - by,
  w: r.w + 2 * by,
  h: r.h + 2 * by,
})

export const sampleAreas = (): Areas => ({
  ...Object.fromEntries(
    FIXED.map((a) => [a.id, a.kind === "number" ? around(a.at, 2) : a.at])
  ),
  food_f1: { x: 1400, y: 1049, w: 18, h: 12 },
  food_f2: null,
})

/** Old frames at their likely new place. One is a little off, as it would be. */
export const guessedAreas = (setup: Setup): Areas =>
  Object.fromEntries(
    areasOf(setup).map((a) => {
      const there = placeIn(a, OTHER_SIZE)
      const frame = a.kind === "number" ? around(there, 2) : there
      return [
        a.id,
        a.id === "food_f2"
          ? null
          : { ...frame, x: frame.x + (a.id === "soul" ? 9 : 0), guess: true },
      ]
    })
  )

export interface Verdict {
  ok: boolean
  text: string
  value?: string | number
}

/** What the bot would see in this frame right now. */
export function look(
  info: AreaInfo,
  area: Area | null | undefined,
  size: Size,
  shown: string,
  missingDigits: string[]
): Verdict {
  if (!area) return { ok: false, text: "Not selected" }
  const t = placeIn(info, size)
  if (info.kind === "point") return { ok: true, text: "Place chosen" }
  const inside =
    area.x <= t.x &&
    area.y <= t.y &&
    area.x + area.w >= t.x + t.w &&
    area.y + area.h >= t.y + t.h
  const apart =
    area.x > t.x + t.w ||
    area.x + area.w < t.x ||
    area.y > t.y + t.h ||
    area.y + area.h < t.y
  if (info.kind === "picture")
    return !apart && Math.abs(area.x - t.x) < 5 && Math.abs(area.y - t.y) < 5
      ? {
          ok: true,
          text:
            info.id === "boots"
              ? "Different: not the worn boots"
              : "Different: something is in the slot",
        }
      : { ok: false, text: "This is not the slot in your picture" }
  if (apart) return { ok: false, text: "Nothing to read here" }
  if (!inside)
    return { ok: false, text: "Can't read: the frame cuts the number" }
  if (area.w > t.w + 24 || area.h > t.h + 14)
    return {
      ok: false,
      text: "Can't read: there is more than the number in the frame",
    }
  const unknown = info.food
    ? [...new Set(shown)].filter((d) => missingDigits.includes(d))
    : []
  if (unknown.length)
    return {
      ok: false,
      text: `Can't read: the digit ${unknown.join(" and ")} is not taught`,
    }
  return { ok: true, text: `Reads ${shown}`, value: shown }
}

export interface Uses {
  flow: Flow
  spells: Spell[]
  setup: Setup
  own: Own[]
  on: { restock: boolean; food: boolean; ring: boolean; boots: boolean }
}
/** Who needs this area, in words. Nobody: it does not have to be selected. */
export function usedBy(info: AreaInfo, u: Uses): string[] {
  /** Yours that are on and that a phase has. */
  const mine = u.own.filter((o) => !o.off && phasesWith(u.flow, o).length)
  if (info.own) return mine.filter((o) => o.id === info.own).map((o) => o.name)
  if (info.food) return u.on.food && u.setup.skipEmpty ? ["Food"] : []
  if (info.id === "ring") return u.on.ring ? ["Ring"] : []
  if (info.id === "boots") return u.on.boots ? ["Soft boots"] : []
  if (info.id === "bed")
    return u.flow.phases
      .filter((p) => blockOf(p, "end")?.bed)
      .map((p) => p.label)
  const out: string[] = []
  if (info.id === "capacity" && u.on.restock) out.push("Restocking")
  const sensor = info.id as "mana" | "soul" | "capacity"
  const casts = u.spells.filter(
    (s) =>
      u.flow.phases.some((p) => spellOf(p) === s.id) &&
      (sensor === "mana" ? s.mana : sensor === "soul" && s.soul)
  )
  out.push(...casts.map((s) => s.name))
  out.push(
    ...mine
      .filter((o) => o.when.some((c) => c.sensor === sensor))
      .map((o) => o.name)
  )
  const rules = u.flow.rules.filter((r) =>
    r.when.some((c) => c.sensor === sensor)
  ).length
  if (rules) out.push(rules === 1 ? "1 rule" : `${rules} rules`)
  return out
}

export type Role = "work" | "deposit" | "supply" | "none"
export interface Bag {
  id: string
  title: string
  slots: number
  role: Role
  /** Its header, as seen in the game. */
  picture?: string
}
export const sampleBags = (): Bag[] => [
  { id: "backpack", title: "Backpack", slots: 20, role: "work" },
  { id: "chest", title: "Chest", slots: 30, role: "deposit" },
  { id: "box", title: "Blank box", slots: 20, role: "supply" },
  { id: "parcel", title: "Parcel", slots: 10, role: "none" },
]
export const ROLE_WORDS = {
  work: "a work bag",
  deposit: "a deposit",
  supply: "a supply",
}
export type Needed = keyof typeof ROLE_WORDS
export const missingRoles = (bags: Bag[]): Needed[] =>
  (Object.keys(ROLE_WORDS) as Needed[]).filter(
    (role) => !bags.some((b) => b.role === role)
  )

/** The number a frame shows, as the made-up game has it now. */
export const shownIn = (id: string, s: Session, foods: Food[]): string =>
  id === "mana"
    ? String(Math.floor(s.mana))
    : id === "soul"
      ? String(Math.floor(s.soul))
      : id === "capacity"
        ? String(s.capacity)
        : String(foods.find((f) => `food_${f.id}` === id)?.left ?? 27)
