import {
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
  useRef,
  useState,
} from "react"
import { toast } from "sonner"
import { control as send } from "@/state/live"

export type Held = "command" | "shift" | "alt"
export type GameKey =
  "up" | "down" | "left" | "right" | "enter" | "escape" | "backspace"

/** Taps that wait for the Mac. More would still walk when you have long stopped. */
const MOST_WAITING = 4
const LONG_PRESS = 450
const SLIP = 10

const KEYS: Record<string, GameKey> = {
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
  Enter: "enter",
  Escape: "escape",
  Backspace: "backspace",
}

const heldOn = (e: MouseEvent | KeyboardEvent): Held[] => [
  ...(e.metaKey ? (["command"] as const) : []),
  ...(e.shiftKey ? (["shift"] as const) : []),
  ...(e.altKey ? (["alt"] as const) : []),
]

/** Sends clicks, keys and text to the game, one after the other. */
export function useControl() {
  const [held, setHeld] = useState<Held[]>([])
  const [mark, setMark] = useState<{
    id: number
    x: number
    y: number
    right: boolean
  } | null>(null)
  const line = useRef<Promise<unknown>>(Promise.resolve())
  const waiting = useRef(0)

  /** Whether the game got it. */
  const tell = (body: object): Promise<boolean> => {
    if (waiting.current >= MOST_WAITING) return Promise.resolve(false)
    waiting.current++
    const done = line.current.then(async () => {
      const problem = await send(body)
      waiting.current--
      if (problem) toast.error(problem, { id: "control", duration: 6000 })
      return !problem
    })
    line.current = done
    return done
  }
  const both = (more: Held[]) => [...new Set([...held, ...more])]
  return {
    held,
    mark,
    /** It stays held for every click and arrow until you let go of it. */
    hold: (key: Held) =>
      setHeld(
        held.includes(key) ? held.filter((k) => k !== key) : [...held, key]
      ),
    release: () => setHeld([]),
    click: (x: number, y: number, right: boolean, more: Held[] = []) => {
      if (waiting.current >= MOST_WAITING) return
      setMark((m) => ({ id: (m?.id ?? 0) + 1, x, y, right }))
      void tell({
        do: "click",
        x,
        y,
        button: right ? "right" : "left",
        held: both(more),
      })
    },
    press: (key: GameKey, more: Held[] = [], repeated = false) => {
      // A key that repeats by itself must not run ahead of the game.
      if (repeated && waiting.current) return
      const arrow = ["up", "down", "left", "right"].includes(key)
      void tell({ do: "key", key, held: arrow ? both(more) : [] })
    },
    type: (text: string) => tell({ do: "text", text }),
  }
}
export type Control = ReturnType<typeof useControl>

/** Mouse: both buttons. Finger: tap for left, hold for right; swiping and pinching still move the picture. */
export function useGestures(control: Control) {
  const finger = useRef<{
    x: number
    y: number
    timer?: ReturnType<typeof setTimeout>
    /** This touch is over with: it was a right click, a swipe or a pinch. */
    done: boolean
  } | null>(null)

  const at = (el: Element, x: number, y: number) => {
    const r = el.getBoundingClientRect()
    const within = (n: number) => Math.min(1, Math.max(0, n))
    return [
      within((x - r.left) / r.width),
      within((y - r.top) / r.height),
    ] as const
  }
  const drop = () => {
    if (!finger.current) return
    clearTimeout(finger.current.timer)
    finger.current.done = true
  }
  return {
    picture: {
      onPointerDown: (e: PointerEvent) => {
        if (e.pointerType === "mouse") return void (finger.current = null)
        if (!e.isPrimary) return drop() // a second finger: a pinch
        const [el, x, y] = [e.currentTarget, e.clientX, e.clientY]
        const touch: NonNullable<typeof finger.current> = { x, y, done: false }
        touch.timer = setTimeout(() => {
          touch.done = true
          control.click(...at(el, x, y), true)
        }, LONG_PRESS)
        finger.current = touch
      },
      onPointerMove: (e: PointerEvent) => {
        const f = finger.current
        if (f && Math.hypot(e.clientX - f.x, e.clientY - f.y) > SLIP) drop()
      },
      onPointerCancel: drop,
      onPointerUp: () => clearTimeout(finger.current?.timer),
      onClick: (e: MouseEvent) => {
        if (finger.current?.done) return
        control.click(
          ...at(e.currentTarget, e.clientX, e.clientY),
          false,
          heldOn(e)
        )
      },
      onContextMenu: (e: MouseEvent) => {
        e.preventDefault()
        if (finger.current?.done) return
        drop() // Android says it before the timer does
        control.click(
          ...at(e.currentTarget, e.clientX, e.clientY),
          true,
          heldOn(e)
        )
      },
    },
    keyDown: (e: KeyboardEvent) => {
      const key = KEYS[e.key]
      if (!key || e.ctrlKey) return
      e.preventDefault()
      e.stopPropagation()
      control.press(key, heldOn(e), e.repeat)
    },
  }
}
