import {
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"
import { Maximize, Minimize, Minus, Pause, Play, Plus } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import type { Size } from "@/model/screen"
import { clock } from "@/model/words"
import { reach } from "@/state/live"

const PAUSE = 2000
const MOST = 3
/** From here on the small picture looks blurred. */
const SHARP = 0.8

/** The game as it is now, again and again while somebody looks at it. */
function useGame(on: boolean, sharp: boolean) {
  const [shown, setShown] = useState<{ url: string; at: number } | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  useEffect(() => {
    if (!on) return
    let over = false
    let timer: ReturnType<typeof setTimeout>
    const look = async () => {
      if (!document.hidden)
        try {
          const path = sharp ? "view/sharp" : "view"
          const answer = await reach(path, undefined, 15_000)
          const url = URL.createObjectURL(await answer.blob())
          if (over) return URL.revokeObjectURL(url)
          setShown({ url, at: Date.now() })
          setProblem(null)
        } catch (error) {
          if (over) return
          setProblem((error as Error).message)
        }
      timer = setTimeout(look, PAUSE)
    }
    void look()
    return () => {
      over = true
      clearTimeout(timer)
    }
  }, [on, sharp])
  const url = shown?.url
  useEffect(() => () => void (url && URL.revokeObjectURL(url)), [url])
  return { shown, problem }
}

/** Tibia on a phone: swipe over it, pinch to zoom, or let it fill the screen. `scene` is the drawn game of the prototype. */
export function GameView({ size, scene }: { size: Size; scene?: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [room, setRoom] = useState({ w: 0, h: 0 })
  /** Pixels for a point of the game; null: as high as the box, so one swipe sideways shows it all. */
  const [chosen, setChosen] = useState<number | null>(null)
  const [full, setFull] = useState(false)
  const [playing, setPlaying] = useState(true)
  const anchor = useRef<{ x: number; y: number; cx: number; cy: number }>(null)
  const high = room.h / size.h
  const whole = Math.min(high, room.w / size.w)
  const z = Math.min(MOST, Math.max(whole, chosen ?? high))
  const { shown, problem } = useGame(!scene && playing, z >= SHARP)

  useEffect(() => {
    const el = box.current!
    const seen = new ResizeObserver(() =>
      setRoom({ w: el.clientWidth, h: el.clientHeight })
    )
    seen.observe(el)
    return () => seen.disconnect()
  }, [])

  const zoomAt = (next: number, cx: number, cy: number) => {
    const el = box.current!
    anchor.current = {
      x: (el.scrollLeft + cx) / z,
      y: (el.scrollTop + cy) / z,
      cx,
      cy,
    }
    setChosen(Math.min(MOST, Math.max(whole, next)))
  }
  // What was under the fingers stays there.
  useLayoutEffect(() => {
    const a = anchor.current
    anchor.current = null
    if (a) box.current!.scrollTo(a.x * z - a.cx, a.y * z - a.cy)
  }, [z])

  const latest = useRef({ z, zoomAt })
  useEffect(() => {
    latest.current = { z, zoomAt }
  })
  useEffect(() => {
    const el = box.current!
    let from: { apart: number; z: number } | null = null
    const apart = (t: TouchList) =>
      Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY)
    const touch = (e: TouchEvent) => {
      if (e.touches.length !== 2) return void (from = null)
      e.preventDefault() // else the whole page is zoomed
      from ??= { apart: apart(e.touches), z: latest.current.z }
      const r = el.getBoundingClientRect()
      const [a, b] = e.touches
      latest.current.zoomAt(
        (from.z * apart(e.touches)) / from.apart,
        (a.clientX + b.clientX) / 2 - r.left,
        (a.clientY + b.clientY) / 2 - r.top
      )
    }
    const kinds = ["touchstart", "touchmove", "touchend"] as const
    kinds.forEach((k) => el.addEventListener(k, touch, { passive: false }))
    return () => kinds.forEach((k) => el.removeEventListener(k, touch))
  }, [])

  useEffect(() => {
    if (!full) return
    const key = (e: KeyboardEvent) => e.key === "Escape" && setFull(false)
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  }, [full])

  const stops = [whole, high, 1, 2, MOST].filter((s) => s >= whole)
  const step = (by: 1 | -1) => {
    const next =
      by > 0
        ? stops.filter((s) => s > z * 1.05).sort((a, b) => a - b)[0]
        : stops.filter((s) => s < z / 1.05).sort((a, b) => b - a)[0]
    if (next) zoomAt(next, room.w / 2, room.h / 2)
  }
  const picture = { width: size.w * z, height: size.h * z }
  return (
    <section
      aria-label="Tibia"
      className={cn(
        "flex flex-col bg-background",
        full
          ? "fixed inset-0 z-50 pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]"
          : "h-[58dvh] border-b border-border"
      )}
    >
      <div
        ref={box}
        tabIndex={0}
        aria-label="Picture of the game. Swipe to move over it."
        className="flex min-h-0 flex-1 overflow-auto bg-field"
      >
        {scene ? (
          <svg
            viewBox={`0 0 ${size.w} ${size.h}`}
            style={picture}
            className="m-auto shrink-0"
            aria-hidden
          >
            {scene}
          </svg>
        ) : shown ? (
          <img
            src={shown.url}
            alt="Tibia"
            draggable={false}
            style={picture}
            className="m-auto max-w-none shrink-0 object-contain"
          />
        ) : (
          <p role="status" className="m-auto max-w-sm p-5 text-center">
            {problem ?? "Taking a picture of Tibia…"}
          </p>
        )}
      </div>
      <div className="flex items-center gap-1 px-3 py-1">
        <p
          className={cn(
            "min-w-0 flex-1 text-xs",
            problem && shown ? "text-needs" : "text-muted-foreground"
          )}
        >
          {scene
            ? "Drawn game"
            : shown
              ? `${problem ?? (playing ? "Live" : "Paused")} · ${clock(shown.at, true)}`
              : ""}
        </p>
        {!scene && (
          <Tool
            label={playing ? "Pause" : "Go on"}
            icon={playing ? <Pause /> : <Play />}
            onClick={() => setPlaying(!playing)}
          />
        )}
        <Tool
          label="Zoom out"
          icon={<Minus />}
          disabled={z <= whole * 1.05}
          onClick={() => step(-1)}
        />
        <Tool
          label="Zoom in"
          icon={<Plus />}
          disabled={z >= MOST / 1.05}
          onClick={() => step(1)}
        />
        <Tool
          label={full ? "Leave full screen" : "Full screen"}
          icon={full ? <Minimize /> : <Maximize />}
          onClick={() => {
            setChosen(null)
            setFull(!full)
          }}
        />
      </div>
    </section>
  )
}

const Tool = ({
  label,
  icon,
  ...props
}: {
  label: string
  icon: ReactNode
  disabled?: boolean
  onClick: () => void
}) => (
  <Button
    size="icon-sm"
    variant="ghost"
    aria-label={label}
    className="size-11"
    {...props}
  >
    {icon}
  </Button>
)
