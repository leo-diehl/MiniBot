import {
  type KeyboardEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react"
import { cn } from "cn"
import { Check } from "lucide-react"

interface Props {
  value: number | null
  onSave: (value: number | null) => void
  label: string
  unit?: string
  min?: number
  optional?: boolean
  placeholder?: string
  /** Say why a finished value needs a second thought. The field then keeps the old one until it is confirmed. */
  ask?: (value: number) => { text: string; yes: string } | null
  autoFocus?: boolean
  disabled?: boolean
  className?: string
  after?: ReactNode
}

/** A number counts when it is finished: Enter or leaving the field. Nothing half-typed reaches the bot. */
export function NumberField({
  value,
  onSave,
  label,
  unit,
  min = 1,
  optional,
  placeholder,
  ask,
  autoFocus,
  disabled,
  className,
  after,
}: Props) {
  const [text, setText] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [question, setQuestion] = useState<{
    text: string
    yes: string
    value: number
  } | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const leaving = useRef(false)
  const shown = text ?? (value === null ? "" : String(value))
  const bad = text === null ? null : invalid(text)

  function invalid(t: string) {
    if (!t.trim()) return optional ? null : "Enter a whole number"
    if (!/^\d+$/.test(t.trim())) return "Enter a whole number"
    return Number(t) < min ? `Must be at least ${min}` : null
  }
  useEffect(() => {
    if (autoFocus) {
      input.current?.focus()
      input.current?.select()
    }
  }, [autoFocus])
  useEffect(() => {
    if (!saved) return
    const timer = setTimeout(() => setSaved(false), 1500)
    return () => clearTimeout(timer)
  }, [saved])

  const finish = (t = text) => {
    if (t === null || invalid(t)) return
    const next = t.trim() ? Number(t) : null
    if (next === value) return setText(null)
    const doubt = next !== null && ask?.(next)
    if (doubt) {
      setText(null)
      return setQuestion({ ...doubt, value: next! })
    }
    onSave(next)
    setText(null)
    setSaved(true)
  }
  const keys = (e: KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault()
      finish()
    }
    if (e.key === "Escape") {
      e.stopPropagation()
      leaving.current = true
      setText(null)
      input.current?.blur()
      leaving.current = false
    }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault()
      const now = Number(shown) || 0
      setText(
        String(
          Math.max(
            min,
            now + (e.key === "ArrowUp" ? 1 : -1) * (e.shiftKey ? 10 : 1)
          )
        )
      )
    }
  }
  return (
    <span className={cn("inline-flex flex-col items-end gap-1", className)}>
      <span className="relative inline-flex items-center gap-1.5">
        <input
          ref={input}
          aria-label={label}
          aria-invalid={!!bad || undefined}
          inputMode="numeric"
          disabled={disabled}
          value={shown}
          placeholder={placeholder}
          onChange={(e) => {
            setText(e.target.value)
            setQuestion(null)
          }}
          onFocus={(e) => e.target.select()}
          onBlur={() => {
            if (!leaving.current) finish()
          }}
          onKeyDown={keys}
          className={cn(
            "h-7 w-16 rounded-sm border border-control bg-field px-2 text-right outline-none placeholder:text-faint focus-visible:border-selection focus-visible:ring-2 focus-visible:ring-selection/50 disabled:opacity-50 max-[760px]:h-9",
            bad && "border-needs",
            placeholder && value === null && "w-28 text-left"
          )}
        />
        {unit && <span className="min-w-7 text-muted-foreground">{unit}</span>}
        {after}
        <Check
          className={cn(
            "pointer-events-none absolute size-4 text-working transition-opacity",
            unit ? "right-full mr-1.5" : "left-full ml-0.5",
            saved ? "opacity-100" : "opacity-0"
          )}
          aria-hidden
        />
        <span className="sr-only" aria-live="polite">
          {saved ? "Saved" : ""}
        </span>
      </span>
      {bad && (
        <span role="alert" className="text-xs text-needs">
          {bad}.{value !== null && ` Still using ${value}.`}
        </span>
      )}
      {question && (
        <span
          role="alert"
          className="flex max-w-80 flex-col gap-2 border-l-3 border-needs py-1 pl-3 text-left"
        >
          <span>{question.text}</span>
          <span className="flex gap-2">
            <button
              type="button"
              className="h-7 rounded-sm border border-needs px-2.5 text-needs hover:bg-needs/10"
              onClick={() => {
                onSave(question.value)
                setQuestion(null)
              }}
            >
              {question.yes}
            </button>
            <button
              type="button"
              autoFocus
              className="h-7 rounded-sm border border-control px-2.5 hover:bg-muted"
              onClick={() => setQuestion(null)}
            >
              Keep {value}
            </button>
          </span>
        </span>
      )}
    </span>
  )
}
