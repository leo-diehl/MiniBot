import { type ReactNode, useState } from "react"
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CornerDownLeft,
  Delete,
} from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import type { Control, GameKey, Held } from "./control"

const HOLD: [Held, string][] = [
  ["command", "⌘ Cmd"],
  ["shift", "⇧ Shift"],
  ["alt", "⌥ Alt"],
]

/** What a phone has no keys for. Beside the picture when the phone is held sideways. */
export function ControlPanel({
  control,
  low,
}: {
  control: Control
  low: boolean
}) {
  const key = (
    name: GameKey,
    label: string,
    icon: ReactNode,
    className?: string
  ) => (
    <Button
      variant="outline"
      aria-label={label}
      className={cn("h-11 min-w-11 touch-manipulation px-2", className)}
      onClick={() => control.press(name)}
    >
      {icon}
    </Button>
  )
  return (
    <div
      role="group"
      aria-label="Control the game"
      className={cn(
        "shrink-0 space-y-2 bg-background p-2",
        low
          ? "w-80 overflow-auto border-l border-border"
          : "border-t border-border"
      )}
    >
      <div className="flex items-end justify-between gap-2">
        <div className="min-w-0 flex-1 space-y-1">
          <div role="group" aria-label="Keep held" className="flex gap-1">
            {HOLD.map(([name, label]) => (
              <Button
                key={name}
                variant={control.held.includes(name) ? "default" : "outline"}
                aria-pressed={control.held.includes(name)}
                className="h-11 max-w-24 min-w-0 flex-1 touch-manipulation px-1 text-xs"
                onClick={() => control.hold(name)}
              >
                {low ? label.split(" ")[0] : label}
              </Button>
            ))}
          </div>
          <div className="flex gap-1">
            {key("escape", "Escape", "Esc", "max-w-24 flex-1")}
            {key("backspace", "Backspace", <Delete />, "max-w-24 flex-1")}
            {key("enter", "Enter", <CornerDownLeft />, "max-w-24 flex-1")}
          </div>
        </div>
        <div className="grid shrink-0 grid-cols-3 gap-1">
          {key("up", "Up", <ArrowUp />, "col-start-2")}
          {key("left", "Left", <ArrowLeft />, "col-start-1")}
          {key("down", "Down", <ArrowDown />)}
          {key("right", "Right", <ArrowRight />)}
        </div>
      </div>
      <TextForm control={control} />
      <p className="text-xs text-muted-foreground">
        Tap: left click. Hold: right click. The bot waits until 10 seconds after
        you last did something.
      </p>
    </div>
  )
}

export function TextForm({
  control,
  autoFocus,
  className,
}: {
  control: Control
  autoFocus?: boolean
  className?: string
}) {
  const [text, setText] = useState("")
  const [typing, setTyping] = useState(false)
  return (
    <form
      className={cn("flex gap-2", className)}
      onSubmit={async (e) => {
        e.preventDefault()
        if (!text || typing) return
        setTyping(true)
        const sent = text
        if (await control.type(sent))
          setText((now) => (now === sent ? "" : now))
        setTyping(false)
      }}
    >
      <Input
        aria-label="Text for the game"
        placeholder="Text to type in Tibia"
        className="h-11 md:text-base"
        autoFocus={autoFocus}
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="off"
        spellCheck={false}
        maxLength={200}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <Button
        type="submit"
        variant="outline"
        className="h-11"
        disabled={!text || typing}
      >
        Type
      </Button>
    </form>
  )
}
