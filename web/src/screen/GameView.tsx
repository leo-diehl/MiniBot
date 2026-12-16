import {
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"
import {
  Gamepad2,
  Maximize,
  Minimize,
  Minus,
  Pause,
  Play,
  Plus,
} from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { useMedia } from "@/lib/useMedia"
import type { Size } from "@/model/screen"
import { clock } from "@/model/words"
import { reach } from "@/state/live"
import { ControlPanel } from "./ControlPanel"
import { GamePad } from "./GamePad"
import { useControl, useGestures } from "./control"

const PAUSE = 2000
/** While you control it. Each picture still waits for the one before, so a slow connection gets fewer. */
const QUICK = 80
const MOST = 3
/** From here on the small picture looks blurred. */
const SHARP = 0.8

/** The game as it is now, again and again while somebody looks at it. */
function useGame(on: boolean, sharp: boolean, quick: boolean) {
  const [shown, setShown] = useState<{ url: string; at: number } | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const tag = useRef<string | null>(null)
  useEffect(() => {
    if (!on) return
    let over = false
    let timer: ReturnType<typeof setTimeout>
    const look = async () => {
      let pause = quick && !document.hidden ? QUICK : PAUSE
      if (!document.hidden)
        try {
          const path = sharp ? "view/sharp" : "view"
          const answer = await reach(path, undefined, 15_000, tag.current)
          if (answer.status === 304) {
            if (over) return
            setShown((s) => s && { ...s, at: Date.now() })
          } else {
            const url = URL.createObjectURL(await answer.blob())
            if (over) return URL.revokeObjectURL(url)
            tag.current = answer.headers.get("ETag")
            setShown({ url, at: Date.now() })
          }
          setProblem(null)
        } catch (error) {
          if (over) return
          setProblem((error as Error).message)
          pause = PAUSE
        }
      if (!over) timer = setTimeout(look, pause)
    }
    void look()
    return () => {
      over = true
      clearTimeout(timer)
    }
  }, [on, sharp, quick])
  const url = shown?.url
  useEffect(() => () => void (url && URL.revokeObjectURL(url)), [url])
  return { shown, problem }
}

/** Tibia on a phone: swipe over it, pinch to zoom, or let it fill the screen. `scene` is the drawn game of the prototype. */
export function GameView({
  size: known,
  scene,
  fill,
}: {
  size: Size
  scene?: ReactNode
  /** As high as the place it is in. */
  fill?: boolean
}) {
  // The window may have changed its size since the areas were set.
  const [ratio, setRatio] = useState<number | null>(null)
  const size = ratio && !scene ? { w: known.w, h: known.w * ratio } : known
  const low = useMedia("(max-height: 500px)")
  const box = useRef<HTMLDivElement>(null)
  const [room, setRoom] = useState({ w: 0, h: 0 })
  /** Pixels for a point of the game; null: as high as the box, so one swipe sideways shows it all. */
  const [chosen, setChosen] = useState<number | null>(null)
  const [full, setFull] = useState(false)
  const [playing, setPlaying] = useState(true)
  const anchor = useRef<{ x: number; y: number; cx: number; cy: number }>(null)
  const high = room.h / size.h
  const whole = Math.min(high, room.w / size.w)
  const [controlling, setControlling] = useState(false)
  const touch = useMedia("(pointer: coarse)")
  const upright = useMedia("(orientation: portrait)")
  /** Like a mobile game: the picture fills a phone on its side, with the keys over it. */
  const pad = full && controlling && touch
  /** Held upright, or its turning is locked: draw it on its side. */
  const turned = pad && upright
  const z = Math.min(MOST, Math.max(whole, chosen ?? (pad ? whole : high)))
  const { shown, problem } = useGame(!scene && playing, z >= SHARP, controlling)
  const control = useControl()
  const gestures = useGestures(control, turned)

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

  const latest = useRef({ z, zoomAt, turned })
  useEffect(() => {
    latest.current = { z, zoomAt, turned }
  })
  useEffect(() => {
    const el = box.current!
    let from: { apart: number; z: number } | null = null
    const apart = (t: Touch[]) =>
      Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY)
    const touch = (e: TouchEvent) => {
      // Not the thumb that holds a key over the picture.
      const on = [...e.touches].filter((t) => el.contains(t.target as Node))
      if (on.length !== 2) return void (from = null)
      e.preventDefault() // else the whole page is zoomed
      from ??= { apart: apart(on), z: latest.current.z }
      const r = el.getBoundingClientRect()
      const x = (on[0].clientX + on[1].clientX) / 2
      const y = (on[0].clientY + on[1].clientY) / 2
      const side = latest.current.turned
      latest.current.zoomAt(
        (from.z * apart(on)) / from.apart,
        side ? y - r.top : x - r.left,
        side ? r.right - x : y - r.top
      )
    }
    const kinds = ["touchstart", "touchmove", "touchend"] as const
    kinds.forEach((k) => el.addEventListener(k, touch, { passive: false }))
    return () => kinds.forEach((k) => el.removeEventListener(k, touch))
  }, [])

  useEffect(() => {
    if (!full) return
    const key = (e: KeyboardEvent) =>
      e.key === "Escape" && !e.defaultPrevented && setFull(false)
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
        pad
          ? cn("fixed z-50", turned ? "top-0 left-[100vw]" : "inset-0")
          : full
            ? "fixed inset-0 z-50 pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]"
            : fill
              ? "h-full"
              : cn(
                  "border-b border-border",
                  controlling ? "h-[82dvh]" : "h-[58dvh]"
                )
      )}
      style={
        turned
          ? {
              width: "100dvh",
              height: "100vw",
              transform: "rotate(90deg)",
              transformOrigin: "0 0",
            }
          : undefined
      }
    >
      <div className={cn("flex min-h-0 flex-1", low ? "flex-row" : "flex-col")}>
        <div
          ref={box}
          tabIndex={0}
          aria-label={
            controlling
              ? "The game. Arrow keys, Enter, Escape and Backspace go to Tibia."
              : "Picture of the game. Swipe to move over it."
          }
          className="flex min-h-0 min-w-0 flex-1 overflow-auto bg-field"
          onKeyDown={controlling ? gestures.keyDown : undefined}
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
            <div className="relative m-auto shrink-0" style={picture}>
              <img
                src={shown.url}
                alt="Tibia"
                draggable={false}
                className={cn(
                  "size-full max-w-none object-contain",
                  controlling &&
                    "cursor-crosshair touch-pan-x touch-pan-y select-none [-webkit-touch-callout:none]"
                )}
                onLoad={(e) => {
                  const { naturalWidth: w, naturalHeight: h } = e.currentTarget
                  if (w) setRatio(h / w)
                }}
                {...(controlling && gestures.picture)}
              />
              {controlling && control.mark && (
                <span
                  key={control.mark.id}
                  aria-hidden
                  className={cn(
                    "pointer-events-none absolute size-6 -translate-1/2 animate-ping rounded-full border-2 [animation-fill-mode:forwards] [animation-iteration-count:2]",
                    control.mark.right ? "border-needs" : "border-selection"
                  )}
                  style={{
                    left: `${control.mark.x * 100}%`,
                    top: `${control.mark.y * 100}%`,
                  }}
                />
              )}
            </div>
          ) : (
            <p role="status" className="m-auto max-w-sm p-5 text-center">
              {problem ?? "Taking a picture of Tibia…"}
            </p>
          )}
        </div>
        {controlling && !pad && <ControlPanel control={control} low={low} />}
      </div>
      {pad && (
        <GamePad
          control={control}
          turned={turned}
          problem={shown && problem}
          onLeave={() => {
            setChosen(null)
            setFull(false)
          }}
        />
      )}
      {!pad && (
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
            <Button
              size="sm"
              variant={controlling ? "default" : "outline"}
              aria-pressed={controlling}
              className="h-11"
              onClick={() => {
                setControlling(!controlling)
                if (!controlling && touch) {
                  setChosen(null)
                  setFull(true)
                }
                control.release()
                setPlaying(true)
              }}
            >
              <Gamepad2 /> Control
            </Button>
          )}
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
      )}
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
