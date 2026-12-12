/** Places the phases and draws the lines between them. Nothing here is stored: the same flow always looks the same. */
import { isEnd, ANY, type Flow, phaseOf } from "@/model/flow"

export const CARD = 288
const COLUMN_GAP = 96
const CARD_GAP = 40
// Lines arrive at two heights, so a line in and a line out between the same cards never lie on each other.
const ENTRY = { left: 16, right: 34 }

export interface Size {
  height: number
  rows: Record<string, number>
}
export interface Placed {
  id: string
  x: number
  y: number
  height: number
  column: number
}
type Point = [number, number]
export interface Layout {
  cards: Placed[]
  lines: Record<string, string>
}

export function columnsOf(flow: Flow): string[][] {
  const column = new Map<string, number>()
  const walk = (starts: string[]) => {
    let edge = starts.filter((id) => phaseOf(flow, id) && !column.has(id))
    for (let depth = 0; edge.length; depth++) {
      edge.forEach((id) => column.set(id, depth))
      edge = [
        ...new Set(
          edge
            .filter((id) => !isEnd(phaseOf(flow, id)))
            .flatMap((id) =>
              flow.rules
                .filter((r) => r.from === id && r.to && phaseOf(flow, r.to))
                .map((r) => r.to!)
            )
        ),
      ].filter((id) => !column.has(id))
    }
  }
  walk([flow.initial])
  walk(flow.rules.filter((r) => r.from === ANY && r.to).map((r) => r.to!))
  const columns: string[][] = []
  const runs = flow.phases.filter((p) => !isEnd(p))
  for (const p of runs.filter((p) => column.has(p.id)))
    (columns[column.get(p.id)!] ??= []).push(p.id)
  for (const p of runs.filter((p) => !column.has(p.id)))
    (columns[1] ??= []).push(p.id)
  // The start phase is always on top of the first column.
  columns[0] = [
    flow.initial,
    ...(columns[0] ?? []).filter((id) => id !== flow.initial),
  ]
  const endings = flow.phases
    .filter((p) => isEnd(p) && p.id !== flow.initial)
    .map((p) => p.id)
  return [...columns.filter(Boolean), ...(endings.length ? [endings] : [])]
}

export function layoutOf(flow: Flow, sizes: Record<string, Size>): Layout {
  const columns = columnsOf(flow)
  const cards: Placed[] = []
  columns.forEach((ids, column) => {
    let y = 0
    for (const id of ids) {
      const height = sizes[id]?.height ?? 160
      cards.push({ id, x: column * (CARD + COLUMN_GAP), y, height, column })
      y += height + CARD_GAP
    }
  })
  const placed = new Map(cards.map((c) => [c.id, c]))

  // Lines to the same phase share a lane, so many ways in read as one.
  const lanes = new Map<number, string[]>()
  const passing = new Map<string, string[]>()
  const share = (
    map: Map<number, string[]> | Map<string, string[]>,
    key: never,
    who: string
  ) => {
    const list = (map as Map<unknown, string[]>).get(key) ?? []
    if (!list.includes(who))
      (map as Map<unknown, string[]>).set(key, [...list, who])
  }
  interface Route {
    id: string
    to: string
    start: Point
    gaps: number[]
    through: { column: number; slot: number }[]
    end: Point
  }
  const routes: Route[] = []
  const taken = new Map<string, number>()
  for (const r of flow.rules) {
    const a = placed.get(r.from)
    const b = r.to ? placed.get(r.to) : undefined
    if (!a || !b || a === b) continue
    const right = b.column >= a.column
    const startY = a.y + (sizes[a.id]?.rows[r.id] ?? a.height - 20)
    const enterLeft = b.column > a.column
    const endY =
      b.y + Math.min(enterLeft ? ENTRY.left : ENTRY.right, b.height / 2)
    const gaps: number[] = []
    const through: Route["through"] = []
    if (b.column === a.column) gaps.push(a.column)
    else if (right)
      for (let g = a.column; g < b.column; g++) {
        gaps.push(g)
        if (g + 1 < b.column) through.push({ column: g + 1, slot: 0 })
      }
    else
      for (let g = a.column - 1; g >= b.column; g--) {
        gaps.push(g)
        if (g > b.column) through.push({ column: g, slot: 0 })
      }
    let y = startY
    for (const t of through) {
      const own = cards.filter((c) => c.column === t.column)
      const slots = [
        -CARD_GAP / 2,
        ...own.map((c) => c.y + c.height + CARD_GAP / 2),
      ]
      const cost = (s: number) => Math.abs(s - y) + Math.abs(s - endY) * 0.5
      const way = `${a.id}>${b.id}:${t.column}`
      t.slot =
        taken.get(way) ??
        slots.reduce((best, s) => (cost(s) < cost(best) ? s : best))
      taken.set(way, t.slot)
      y = t.slot
      share(passing, `${t.column}:${t.slot}` as never, b.id)
    }
    gaps.forEach((g) => share(lanes, g as never, b.id))
    routes.push({
      id: r.id,
      to: b.id,
      start: [right ? a.x + CARD : a.x, startY],
      gaps,
      through,
      end: [enterLeft ? b.x : b.x + CARD, endY],
    })
  }
  const laneX = (gap: number, to: string) => {
    const all = lanes.get(gap)!
    const step = Math.min(14, (COLUMN_GAP - 36) / Math.max(1, all.length - 1))
    return (
      gap * (CARD + COLUMN_GAP) +
      CARD +
      COLUMN_GAP / 2 +
      (all.indexOf(to) - (all.length - 1) / 2) * step
    )
  }
  const channelY = (column: number, slot: number, to: string) => {
    const all = passing.get(`${column}:${slot}`)!
    return (
      slot +
      (all.indexOf(to) - (all.length - 1) / 2) *
        Math.min(8, (CARD_GAP - 12) / Math.max(1, all.length))
    )
  }
  const lines: Record<string, string> = {}
  for (const r of routes) {
    const points: Point[] = [r.start]
    let y = r.start[1]
    r.gaps.forEach((gap, i) => {
      const x = laneX(gap, r.to)
      const next =
        i < r.through.length
          ? channelY(r.through[i].column, r.through[i].slot, r.to)
          : r.end[1]
      points.push([x, y], [x, next])
      y = next
    })
    points.push(r.end)
    lines[r.id] = rounded(points)
  }
  return { cards, lines }
}

function rounded(raw: Point[]): string {
  const points = raw.filter(
    (p, i) => i === 0 || p[0] !== raw[i - 1][0] || p[1] !== raw[i - 1][1]
  )
  let d = `M${points[0][0]},${points[0][1]}`
  for (let i = 1; i < points.length - 1; i++) {
    const [p, c, n] = [points[i - 1], points[i], points[i + 1]]
    const step = (to: Point): Point => {
      const length = Math.hypot(to[0] - c[0], to[1] - c[1])
      const r = Math.min(7, length / 2) / (length || 1)
      return [c[0] + (to[0] - c[0]) * r, c[1] + (to[1] - c[1]) * r]
    }
    const [from, to] = [step(p), step(n)]
    d += `L${from[0]},${from[1]}Q${c[0]},${c[1]} ${to[0]},${to[1]}`
  }
  const last = points.at(-1)!
  return `${d}L${last[0]},${last[1]}`
}
