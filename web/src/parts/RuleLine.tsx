import { Check, EyeOff } from "lucide-react"
import { cn } from "cn"
import {
  type Condition,
  type Flow,
  type Rule,
  SENSORS,
  describeCondition,
  phaseOf,
} from "@/model/flow"
import { type Progress, type Session, progressOf } from "@/model/session"
import { span, thousands } from "@/model/words"
import { Bar } from "./basics"

/** A condition with what the bot sees right now. Bars only ever fill towards the rule's number. */
function Live({ p, tick }: { p: Progress; tick: boolean }) {
  const { condition: c, value } = p
  const label = SENSORS[c.sensor].label
  const readable = SENSORS[c.sensor].readable
  let text = describeCondition(c)
  let aside: string | null = null
  let bar: [number, number] | null = null
  if (c.op === "unreadable") {
    if (value === null) {
      text = `${label} can't be read`
      aside = `for ${span(p.heldFor)} of ${span(c.forSeconds ?? 0)}`
      bar = [p.heldFor, c.forSeconds || 1]
    } else aside = "reads fine"
  } else if (c.op === "is") aside = p.holds ? "yes" : "not yet"
  else if (value === undefined) aside = "reading…"
  else if (value === null) {
    aside = "can't be read"
  } else if (c.op === ">=") {
    text = `${label} ${thousands(value as number)} of ${c.value === null ? "…" : thousands(c.value as number)}`
    bar = [value as number, (c.value as number) || 1]
  } else {
    text = `${label} ${thousands(value as number)}`
    aside = `below ${c.value ?? "…"}`
  }
  if (c.forSeconds && c.op !== "unreadable")
    aside =
      `${aside ?? ""}${p.heldFor && !p.holds ? ` for ${span(p.heldFor)} of ${span(c.forSeconds)}` : ` for ${span(c.forSeconds)}`}`.trim()
  return (
    <span className="flex min-w-0 items-center gap-2">
      {tick && (
        <Check
          aria-label={p.holds ? "holds" : "does not hold"}
          className={cn(
            "size-3.5 shrink-0",
            p.holds ? "text-working" : "opacity-0"
          )}
        />
      )}
      <span className="min-w-0">{text}</span>
      {aside && (
        <span
          className={cn(
            "shrink-0",
            value === null && readable && c.op !== "unreadable"
              ? "flex items-center gap-1 text-waiting"
              : "text-muted-foreground"
          )}
        >
          {value === null && c.op !== "unreadable" && (
            <EyeOff className="size-3.5" aria-hidden />
          )}
          {aside}
        </span>
      )}
      {bar && !tick && (
        <Bar
          value={bar[0]}
          max={bar[1]}
          role={c.op === "unreadable" ? "waiting" : "working"}
          className="ml-auto w-14 shrink-0"
        />
      )}
    </span>
  )
}

export function RuleWords({
  rule,
  flow,
  live,
}: {
  rule: Rule
  flow: Flow
  live?: Session | null
}) {
  if (!rule.when.length)
    return <span className="text-needs">no condition yet</span>
  if (live) {
    const parts = progressOf(live, flow, rule)
    return (
      <span className="flex min-w-0 flex-col gap-0.5">
        {parts.map((p, i) => (
          <Live key={i} p={p} tick={parts.length > 1} />
        ))}
      </span>
    )
  }
  return (
    <span>
      {rule.when.map((c: Condition, i) => (
        <span
          key={i}
          className={cn(
            i > 0 && "block",
            c.value === null && c.op !== "unreadable" && "text-needs"
          )}
        >
          {i > 0 && "and "}
          {describeCondition(c)}
        </span>
      ))}
    </span>
  )
}

export const targetName = (flow: Flow, rule: Rule) =>
  phaseOf(flow, rule.to)?.label ||
  (rule.to ? "Unnamed phase" : "choose a phase")
