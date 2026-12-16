import {
  type ComponentProps,
  type ReactNode,
  useEffect,
  useEffectEvent,
  useRef,
  useState,
} from "react"
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CornerDownLeft,
  Delete,
  Eye,
  EyeOff,
  Keyboard,
  Minimize,
} from "lucide-react"
import { cn } from "cn"
import { TextForm } from "./ControlPanel"
import type { Control, GameKey, Held } from "./control"

/** Shorter is a tap, and a held key stays held after it. */
const TAP = 350
const REPEAT_AFTER = 300
const REPEAT = 60
const HINT_FOR = 5000

/**
 * The keys over the game, like those of a mobile game: the left thumb walks, the right one holds Cmd.
 * They act when they are touched, not when they are let go, because only then two thumbs work at once.
 */
export function GamePad({
  control,
  turned,
  problem,
  onLeave,
}: {
  control: Control
  /** The phone is upright, so all of it is drawn on its side. */
  turned: boolean
  problem: string | null
  onLeave: () => void
}) {
  const [hidden, setHidden] = useState(false)
  const [writing, setWriting] = useState(false)
  const [hint, setHint] = useState(true)
  useFullScreen(onLeave)
  useEffect(() => {
    const timer = setTimeout(() => setHint(false), HINT_FOR)
    return () => clearTimeout(timer)
  }, [])
  const key = (
    name: GameKey,
    label: string,
    icon: ReactNode,
    repeats = false,
    className?: string
  ) => (
    <PressKey
      label={label}
      className={className}
      press={(again) => control.press(name, [], again)}
      repeats={repeats}
    >
      {icon}
    </PressKey>
  )
  const hold = (name: Held, label: string, className?: string) => (
    <HoldKey
      label={label}
      held={control.held.includes(name)}
      hold={(on) => control.hold(name, on)}
      className={className}
    />
  )
  // Clear of the notch, which is at the left or the right of a phone on its side.
  const edge = (side: string) => `max(0.75rem, env(safe-area-inset-${side}))`
  return (
    <div
      role="group"
      aria-label="Control the game"
      className="pointer-events-none absolute inset-0 flex justify-between select-none [-webkit-touch-callout:none]"
      style={{
        paddingLeft: edge(turned ? "top" : "left"),
        paddingRight: edge(turned ? "bottom" : "right"),
        paddingTop: "0.5rem",
        paddingBottom: edge(turned ? "left" : "bottom"),
      }}
      onContextMenu={(e) => e.preventDefault()}
    >
      <div className="flex flex-col justify-between">
        <div className="flex gap-2">
          <Key aria-label="Leave full screen" onClick={onLeave}>
            <Minimize />
          </Key>
          <Key
            aria-label={hidden ? "Show the keys" : "Hide the keys"}
            onClick={() => setHidden(!hidden)}
          >
            {hidden ? <Eye /> : <EyeOff />}
          </Key>
          {!hidden && (
            <Key
              aria-label="Write"
              aria-pressed={writing}
              on={writing}
              onClick={() => setWriting(!writing)}
            >
              <Keyboard />
            </Key>
          )}
        </div>
        {!hidden && (
          <div className="grid w-max grid-cols-3 gap-1">
            {key("up", "Up", <ArrowUp />, true, "col-start-2 size-14")}
            {key("left", "Left", <ArrowLeft />, true, "col-start-1 size-14")}
            {key("right", "Right", <ArrowRight />, true, "col-start-3 size-14")}
            {key("down", "Down", <ArrowDown />, true, "col-start-2 size-14")}
          </div>
        )}
      </div>

      <div className="absolute top-2 left-1/2 flex w-[min(26rem,46%)] -translate-x-1/2 flex-col items-center gap-2 text-center text-xs">
        {writing && !hidden && (
          <div className="pointer-events-auto flex w-full gap-2 rounded-xl bg-background/80 p-1">
            <TextForm control={control} autoFocus className="min-w-0 flex-1" />
            {key("enter", "Enter in Tibia", <CornerDownLeft />)}
          </div>
        )}
        {(problem || (hint && !writing)) && (
          <p
            role="status"
            className={cn(
              "rounded-lg bg-background/80 px-2 py-1",
              problem && "text-needs"
            )}
          >
            {problem ??
              "Tap: left click. Hold: right click. The bot waits until 10 seconds after you last did something."}
          </p>
        )}
      </div>

      {!hidden && (
        <div className="flex flex-col items-end justify-between">
          <div className="flex gap-2">
            {key("escape", "Escape", "Esc")}
            {key("backspace", "Backspace", <Delete />, true)}
            {key("enter", "Enter", <CornerDownLeft />)}
          </div>
          <div className="flex items-end gap-2">
            <div className="flex flex-col gap-2">
              {hold("alt", "⌥ Alt", "text-[11px]")}
              {hold("shift", "⇧ Shift", "text-[11px]")}
            </div>
            {hold("command", "⌘ Cmd", "size-20 rounded-full text-base")}
          </div>
        </div>
      )}
    </div>
  )
}

const Key = ({
  on,
  className,
  ...props
}: ComponentProps<"button"> & { on?: boolean }) => (
  <button
    type="button"
    className={cn(
      "pointer-events-auto flex size-12 touch-none items-center justify-center rounded-2xl border border-foreground/30 text-xs font-medium select-none [&_svg]:size-5",
      on
        ? "bg-primary/85 text-primary-foreground"
        : "bg-background/50 active:bg-foreground/35",
      className
    )}
    {...props}
  />
)

/** Pressed again and again while the finger stays on it. No key stays down on the Mac. */
function PressKey({
  label,
  press,
  repeats,
  className,
  children,
}: {
  label: string
  press: (again: boolean) => void
  repeats: boolean
  className?: string
  children: ReactNode
}) {
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const latest = useRef(press)
  useEffect(() => {
    latest.current = press
  })
  const stop = () => clearTimeout(timer.current)
  useEffect(() => stop, [])
  const again = () => {
    latest.current(true)
    timer.current = setTimeout(again, REPEAT)
  }
  return (
    <Key
      aria-label={label}
      className={className}
      onPointerDown={(e) => {
        if (e.button) return
        stop()
        press(false)
        if (repeats) timer.current = setTimeout(again, REPEAT_AFTER)
      }}
      onPointerUp={stop}
      onPointerCancel={stop}
      onPointerLeave={stop}
      onClick={(e) => e.detail === 0 && press(false)} // by keyboard or screen reader
    >
      {children}
    </Key>
  )
}

/** Tap it and it stays held until the next tap; keep the finger on it and it is held just that long. */
function HoldKey({
  label,
  held,
  hold,
  className,
}: {
  label: string
  held: boolean
  hold: (on: boolean) => void
  className?: string
}) {
  const down = useRef<{ at: number; was: boolean } | null>(null)
  const up = () => {
    const d = down.current
    down.current = null
    if (d && (d.was || Date.now() - d.at > TAP)) hold(false)
  }
  return (
    <Key
      aria-label={label}
      aria-pressed={held}
      on={held}
      className={className}
      onPointerDown={(e) => {
        if (e.button) return
        down.current = { at: Date.now(), was: held }
        hold(true)
      }}
      onPointerUp={up}
      onPointerCancel={up}
      onPointerLeave={up}
      onClick={(e) => e.detail === 0 && hold(!held)}
    >
      {label}
    </Key>
  )
}

/**
 * Without the bars of the browser, and on its side, where the phone allows it (Android).
 * An iPhone allows neither; there the page at least goes up to the edges.
 */
function useFullScreen(onLeave: () => void) {
  const leave = useEffectEvent(onLeave)
  useEffect(() => {
    let [ours, over] = [false, false]
    const changed = () => {
      if (ours && !document.fullscreenElement) leave() // the phone's own "back"
    }
    document.addEventListener("fullscreenchange", changed)
    const enter = async () => {
      try {
        // Not only the game: messages are shown beside it.
        await document.documentElement.requestFullscreen({
          navigationUI: "hide",
        })
        if (over) return await document.exitFullscreen()
        ours = true
        const turn = screen.orientation as ScreenOrientation & {
          lock: (to: string) => Promise<void>
        }
        await turn.lock("landscape")
      } catch {
        // It is drawn on its side instead.
      }
    }
    void enter()
    const viewport = document.querySelector<HTMLMetaElement>(
      'meta[name="viewport"]'
    )
    const before = viewport?.content ?? ""
    if (viewport) viewport.content = `${before}, viewport-fit=cover`
    return () => {
      over = true
      document.removeEventListener("fullscreenchange", changed)
      if (viewport) viewport.content = before
      if (ours && document.fullscreenElement)
        void document.exitFullscreen().catch(() => {})
    }
  }, [])
}
