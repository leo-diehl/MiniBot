import { useRef, useState } from "react"
import { cn } from "cn"
import { useStore } from "@/state/store"

const NAMES: Record<string, string> = {
  " ": "Space",
  Enter: "Enter",
  Tab: "Tab",
  Insert: "Insert",
  Delete: "Delete",
  Home: "Home",
  End: "End",
  PageUp: "PageUp",
  PageDown: "PageDown",
}

/** Press the key instead of typing its name. */
export function HotkeyField({
  value,
  label,
  onSave,
  optional,
}: {
  value: string
  label: string
  onSave: (key: string) => void
  optional?: boolean
}) {
  const [listening, setListening] = useState(false)
  const [refused, setRefused] = useState<string | null>(null)
  const button = useRef<HTMLButtonElement>(null)
  const { spells, setup } = useStore()
  const users = [
    ...spells.map((s) => [s.hotkey, s.name]),
    ...setup.foods.map((f) => [f.hotkey, f.name || "a food"]),
    [setup.ringOn, "Ring, put on"],
    [setup.ringOff, "Ring, take off"],
  ].filter(([key]) => value && key === value)
  return (
    <span className="inline-flex flex-col items-end gap-1">
      <button
        ref={button}
        type="button"
        aria-label={`${label}: ${value || "not set"}`}
        onClick={() => {
          setListening(true)
          setRefused(null)
        }}
        onBlur={() => setListening(false)}
        onKeyDown={(e) => {
          if (!listening) return
          e.preventDefault()
          e.stopPropagation()
          if (e.key === "Escape") return setListening(false)
          if (e.key === "Backspace") {
            onSave("")
            return setListening(false)
          }
          if (["Shift", "Meta", "Control", "Alt", "CapsLock"].includes(e.key))
            return
          const key = /^F\d+$/.test(e.key)
            ? e.key
            : /^[\x21-\x7e]$/.test(e.key)
              ? e.key.toUpperCase()
              : NAMES[e.key]
          if (!key || e.metaKey || e.ctrlKey) {
            setRefused("The bot can't send this key")
            return setListening(false)
          }
          onSave(key)
          setListening(false)
        }}
        className={cn(
          "h-7 min-w-24 rounded-sm border border-control bg-field px-2.5 text-center max-[760px]:h-9",
          listening
            ? "border-selection text-selection"
            : value
              ? "font-mono"
              : "text-faint"
        )}
      >
        {listening
          ? "Press a key…"
          : value || (optional ? "None" : "Choose a key")}
      </button>
      {listening && (
        <span className="text-xs text-muted-foreground">
          Esc keeps it, Backspace clears it
        </span>
      )}
      {refused && <span className="text-xs text-needs">{refused}</span>}
      {users.length > 1 && !listening && (
        <span className="text-xs text-waiting">
          Also used by{" "}
          {users
            .map(([, name]) => name)
            .filter((name) => !label.startsWith(name))
            .join(", ")}
        </span>
      )}
    </span>
  )
}
