import {
  type PointerEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"
import { Maximize, Minus, Plus } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import {
  type Area,
  type AreaInfo,
  type Areas,
  type Rect,
  type Size,
} from "@/model/screen"

const STEPS = [0.25, 0.5, 1, 2, 4, 8, 16]
type Grip = { x: -1 | 0 | 1; y: -1 | 0 | 1 }
const GRIPS: Grip[] = [
  { x: -1, y: -1 },
  { x: 0, y: -1 },
  { x: 1, y: -1 },
  { x: -1, y: 0 },
  { x: 1, y: 0 },
  { x: -1, y: 1 },
  { x: 0, y: 1 },
  { x: 1, y: 1 },
]
const cursorOf = (g: Grip) =>
  !g.x
    ? "ns-resize"
    : !g.y
      ? "ew-resize"
      : g.x === g.y
        ? "nwse-resize"
        : "nesw-resize"

/** The frame after moving one of its edges, never inside out. */
export function pull(r: Rect, g: Grip, dx: number, dy: number): Rect {
  const left = g.x === -1 ? Math.min(r.x + dx, r.x + r.w - 4) : r.x
  const top = g.y === -1 ? Math.min(r.y + dy, r.y + r.h - 4) : r.y
  return {
    x: left,
    y: top,
    w: g.x === -1 ? r.x + r.w - left : Math.max(4, r.w + (g.x ? dx : 0)),
    h: g.y === -1 ? r.y + r.h - top : Math.max(4, r.h + (g.y ? dy : 0)),
  }
}
const whole = (r: Rect): Rect => ({
  x: Math.round(r.x),
  y: Math.round(r.y),
  w: Math.round(r.w),
  h: Math.round(r.h),
})

/** The game window to look at, and to draw frames on. All positions are points in the window. */
export function Picture({
  size,
  infos,
  areas,
  chosen,
  drawing,
  children,
  onChoose,
  onChange,
  onDrawn,
}: {
  size: Size
  infos: AreaInfo[]
  areas: Areas
  chosen: AreaInfo | undefined
  drawing: boolean
  children: ReactNode
  onChoose: (id: string) => void
  onChange: (area: Area) => void
  onDrawn: (area: Area) => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const [view, setView] = useState({ x: 0, y: 0, z: 0.5 })
  const [pointer, setPointer] = useState<{ x: number; y: number } | null>(null)
  const [draft, setDraft] = useState<Rect | null>(null)
  const held = useRef<
    | { kind: "pan"; x: number; y: number }
    | { kind: "draw"; x: number; y: number }
    | { kind: "move"; x: number; y: number; from: Rect }
    | { kind: "grip"; grip: Grip; x: number; y: number; from: Rect }
    | null
  >(null)
  const area = chosen ? areas[chosen.id] : null
  const frame = draft ?? area

  const fit = () => {
    const el = box.current
    if (!el) return
    const z = Math.min(el.clientWidth / size.w, el.clientHeight / size.h)
    setView({
      z,
      x: (el.clientWidth - size.w * z) / 2,
      y: (el.clientHeight - size.h * z) / 2,
    })
  }
  // Opening an area goes to it; without one the whole window is in view.
  const goTo = `${chosen?.id}${size.w}${area ? "" : "-"}`
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    if (!area || !chosen) return fit()
    const z = Math.min(8, Math.max(1, el.clientWidth / 3 / area.w))
    setView({
      z,
      x: el.clientWidth / 2 - (area.x + area.w / 2) * z,
      y: el.clientHeight / 2 - (area.y + area.h / 2) * z,
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [goTo])

  const zoomAt = (z: number, cx: number, cy: number) =>
    setView((v) => {
      const next = Math.min(16, Math.max(0.2, z))
      return {
        z: next,
        x: cx - ((cx - v.x) / v.z) * next,
        y: cy - ((cy - v.y) / v.z) * next,
      }
    })
  const step = (by: 1 | -1) => {
    const el = box.current!
    const next =
      by > 0
        ? STEPS.find((s) => s > view.z * 1.01)
        : STEPS.findLast((s) => s < view.z * 0.99)
    const at = frame
      ? {
          x: view.x + (frame.x + frame.w / 2) * view.z,
          y: view.y + (frame.y + frame.h / 2) * view.z,
        }
      : { x: el.clientWidth / 2, y: el.clientHeight / 2 }
    if (next) zoomAt(next, at.x, at.y)
  }
  useEffect(() => {
    const el = box.current!
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = el.getBoundingClientRect()
      if (e.metaKey || e.ctrlKey)
        setView((v) => {
          const z = Math.min(16, Math.max(0.2, v.z * Math.exp(-e.deltaY / 200)))
          const [cx, cy] = [e.clientX - r.left, e.clientY - r.top]
          return {
            z,
            x: cx - ((cx - v.x) / v.z) * z,
            y: cy - ((cy - v.y) / v.z) * z,
          }
        })
      else setView((v) => ({ ...v, x: v.x - e.deltaX, y: v.y - e.deltaY }))
    }
    el.addEventListener("wheel", wheel, { passive: false })
    return () => el.removeEventListener("wheel", wheel)
  }, [])

  const point = (e: PointerEvent) => {
    const r = box.current!.getBoundingClientRect()
    return {
      x: (e.clientX - r.left - view.x) / view.z,
      y: (e.clientY - r.top - view.y) / view.z,
    }
  }
  const take = (e: PointerEvent, what: NonNullable<typeof held.current>) => {
    e.stopPropagation()
    box.current!.setPointerCapture(e.pointerId)
    held.current = what
  }
  const down = (e: PointerEvent) => {
    const p = point(e)
    if (!drawing) return take(e, { kind: "pan", x: e.clientX, y: e.clientY })
    if (chosen?.kind === "point")
      return onDrawn(whole({ x: p.x - 15, y: p.y - 15, w: 30, h: 30 }))
    take(e, { kind: "draw", ...p })
  }
  const move = (e: PointerEvent) => {
    const p = point(e)
    setPointer(p)
    const h = held.current
    if (!h) return
    if (h.kind === "pan") {
      setView((v) => ({ ...v, x: v.x + e.movementX, y: v.y + e.movementY }))
    } else if (h.kind === "draw")
      setDraft(
        whole({
          x: Math.min(p.x, h.x),
          y: Math.min(p.y, h.y),
          w: Math.abs(p.x - h.x),
          h: Math.abs(p.y - h.y),
        })
      )
    else if (h.kind === "move")
      setDraft(
        whole({
          ...h.from,
          x: h.from.x + p.x - h.x,
          y: h.from.y + p.y - h.y,
        })
      )
    else setDraft(whole(pull(h.from, h.grip, p.x - h.x, p.y - h.y)))
  }
  const up = () => {
    const h = held.current
    held.current = null
    if (!h || h.kind === "pan" || !draft) return setDraft(null)
    // A click or a tiny frame is a slip of the hand.
    if (draft.w >= 4 && draft.h >= 4) {
      if (h.kind === "draw") onDrawn(draft)
      else onChange(draft)
    }
    setDraft(null)
  }
  const px = 1 / view.z
  return (
    <div
      ref={box}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerLeave={() => setPointer(null)}
      className={cn(
        "relative h-full touch-none overflow-hidden bg-field select-none",
        drawing ? "cursor-crosshair" : "cursor-grab active:cursor-grabbing"
      )}
    >
      <svg
        className="absolute inset-0 size-full"
        aria-label="Picture of the game window"
        role="img"
      >
        <g transform={`translate(${view.x} ${view.y}) scale(${view.z})`}>
          {/* Close up, the single pixels are what matters. */}
          <g style={{ imageRendering: view.z >= 2 ? "pixelated" : "auto" }}>
            {children}
          </g>
          {infos.map((info) => {
            const isChosen = info.id === chosen?.id
            const a = isChosen ? frame : areas[info.id]
            if (!a || (isChosen && drawing && !draft)) return null
            return (
              <g key={info.id} opacity={chosen && !isChosen ? 0.5 : 1}>
                <rect
                  x={a.x}
                  y={a.y}
                  width={a.w}
                  height={a.h}
                  fill="transparent"
                  stroke={isChosen ? "var(--selection)" : "#e5eae8"}
                  strokeDasharray={areas[info.id]?.guess ? "4 3" : undefined}
                  strokeWidth={isChosen ? 2 : 1}
                  vectorEffect="non-scaling-stroke"
                  style={{
                    cursor: drawing ? "inherit" : isChosen ? "move" : "pointer",
                  }}
                  onPointerDown={(e) => {
                    if (drawing) return
                    if (!isChosen) {
                      e.stopPropagation()
                      return onChoose(info.id)
                    }
                    take(e, { kind: "move", ...point(e), from: a })
                  }}
                />
                {(isChosen || view.z >= 1) && (
                  <text
                    x={a.x}
                    y={a.y - 5 * px}
                    fontSize={12 * px}
                    fill={isChosen ? "var(--selection)" : "#e5eae8"}
                    stroke="#0d1011"
                    strokeWidth={3 * px}
                    paintOrder="stroke"
                  >
                    {draft && isChosen ? `${a.w} × ${a.h}` : info.label}
                  </text>
                )}
                {isChosen && info.kind === "point" && (
                  <path
                    d={`M${a.x + a.w / 2} ${a.y + 4}v${a.h - 8}M${a.x + 4} ${a.y + a.h / 2}h${a.w - 8}`}
                    stroke="var(--selection)"
                    vectorEffect="non-scaling-stroke"
                    pointerEvents="none"
                  />
                )}
                {isChosen &&
                  !drawing &&
                  info.kind !== "point" &&
                  GRIPS.map((g) => (
                    <rect
                      key={`${g.x}${g.y}`}
                      x={a.x + ((g.x + 1) / 2) * a.w - 4 * px}
                      y={a.y + ((g.y + 1) / 2) * a.h - 4 * px}
                      width={8 * px}
                      height={8 * px}
                      fill="var(--background)"
                      stroke="var(--selection)"
                      vectorEffect="non-scaling-stroke"
                      style={{ cursor: cursorOf(g) }}
                      onPointerDown={(e) =>
                        take(e, { kind: "grip", grip: g, ...point(e), from: a })
                      }
                    />
                  ))}
              </g>
            )
          })}
        </g>
      </svg>
      {drawing && pointer && view.z < 4 && (
        <svg
          aria-hidden
          viewBox={`${pointer.x - 10} ${pointer.y - 10} 20 20`}
          style={{ imageRendering: "pixelated" }}
          className={cn(
            "pointer-events-none absolute top-3 size-36 border border-control bg-field",
            pointer.x * view.z + view.x < 200 ? "right-3" : "left-3"
          )}
        >
          {children}
          <path
            d={`M${pointer.x} ${pointer.y - 10}v20M${pointer.x - 10} ${pointer.y}h20`}
            stroke="var(--selection)"
            strokeWidth={0.15}
          />
        </svg>
      )}
      <div
        className="absolute bottom-3 left-3 flex cursor-default items-center rounded-sm border border-border bg-card"
        onPointerDown={(e) => e.stopPropagation()}
      >
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label="Zoom out"
          onClick={() => step(-1)}
        >
          <Minus />
        </Button>
        <span className="w-12 text-center text-xs">
          {Math.round(view.z * 100)}%
        </span>
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label="Zoom in"
          onClick={() => step(1)}
        >
          <Plus />
        </Button>
        <Button size="sm" variant="ghost" onClick={fit}>
          <Maximize /> Fit
        </Button>
      </div>
    </div>
  )
}
