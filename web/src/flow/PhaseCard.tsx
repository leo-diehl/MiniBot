import { type ReactNode } from "react"
import { ArrowRight, Pause, Plus, Square, TriangleAlert } from "lucide-react"
import { cn } from "cn"
import {
  castWords,
  isEnd,
  ANY,
  BACK,
  type Flow,
  type Phase,
  type Rule,
  type Spell,
  ringWords,
  rulesFrom,
  PAUSABLE,
  blockOf,
  bootsOf,
  has,
  ringOf,
  spellOf,
  type Own,
} from "@/model/flow"
import { stateOf, timeIn } from "@/model/session"
import { span } from "@/model/words"
import { RuleWords, targetName } from "@/parts/RuleLine"
import { Tag } from "@/parts/basics"
import { useStore } from "@/state/store"
import { actions } from "./actions"
import { numberOf, reachedOnlyFromAny, useHover, useShown } from "./useShown"

export function whatItDoes(
  phase: Phase,
  spells: Spell[],
  own: Own[]
): string[] {
  if (!phase.blocks.length) return ["Only waits"]
  const spell = spells.find((s) => s.id === spellOf(phase))
  const out = [
    ...(has(phase, "restock") ? ["Restocks runes"] : []),
    ...(spell
      ? [`${spell.name} ${castWords(spell)}`]
      : has(phase, "restock")
        ? []
        : ["Casts nothing"]),
  ]
  const mine = own.flatMap((o) => {
    const block = blockOf(phase, o.kind, o.id)
    return block ? [{ ...o, keep: block.keep }] : []
  })
  const gear = [
    has(phase, "ring") && `Ring ${ringWords(ringOf(phase))}`,
    has(phase, "boots") && `boots ${bootsOf(phase)}`,
    ...mine.filter((o) => o.kind === "slot").map((o) => `${o.name} ${o.keep}`),
  ].filter(Boolean)
  if (gear.length) out.push(gear.join(" · "))
  const rest = [
    ...mine.filter((o) => o.kind === "press").map((o) => o.name),
    ...PAUSABLE.filter((a) => has(phase, a.id)).map((a) => a.label),
  ]
  if (rest.length) out.push(rest.join(" · "))
  return out
}

/** A rule as a row: its number, what it waits for, where it leads. The same in the card, the band and the list. */
export function RuleRow({
  rule,
  showTarget: always,
  big,
  grip,
}: {
  rule: Rule
  showTarget?: boolean
  big?: boolean
  grip?: ReactNode
}) {
  // No line can show where "back" leads.
  const showTarget = always || rule.to === BACK
  const { flow, live, skipped, changeOf, problems, readOnly } = useShown()
  const selection = useStore((s) => s.selection)
  const select = useStore((s) => s.select)
  const isSelected =
    !!selection && "rule" in selection && selection.rule === rule.id
  const off = skipped(rule.id)
  const change = changeOf("rule", rule.id)
  const isLive =
    !off && !change && live && (rule.from === ANY || rule.from === live.phase)
      ? live
      : null
  const wrong = problems.some((p) => p.rule === rule.id)
  const number = numberOf(flow, rule.id)
  return (
    <div className="flex min-w-0 items-stretch">
      {grip}
      <button
        type="button"
        data-item={rule.id}
        data-rule={rule.id}
        aria-pressed={isSelected}
        aria-label={`Rule ${number}${off ? `, ${off}` : ""}, goes to ${targetName(flow, rule)}`}
        onClick={(e) => {
          e.stopPropagation()
          select({ rule: rule.id })
        }}
        onPointerEnter={() => useHover.setState({ rule: rule.id })}
        onPointerLeave={() => useHover.setState({ rule: null })}
        className={cn(
          "flex min-h-8 w-full min-w-0 items-center gap-2 px-3 py-1.5 text-left outline-offset-[-2px]! hover:bg-muted",
          isSelected && "bg-muted ring-1 ring-selection ring-inset",
          off && "text-faint",
          showTarget && "max-[760px]:min-h-11"
        )}
      >
        <span
          className={cn(
            "w-3 shrink-0 self-start text-muted-foreground",
            off && "text-faint"
          )}
        >
          {number}
        </span>
        <span
          className={cn(
            "flex min-w-0 flex-1 flex-col",
            showTarget &&
              "@min-[22rem]:flex-row @min-[22rem]:items-center @min-[22rem]:gap-4"
          )}
        >
          <span className={cn("min-w-0 flex-1", big && "invisible")}>
            <RuleWords rule={rule} flow={flow} live={isLive} />
            {off && (
              <span className="block text-xs">
                {off === "Rule off" ? off : `Skipped: ${off}`}
              </span>
            )}
          </span>
          {(showTarget || big) && (
            <span
              className={cn(
                "flex items-center gap-1.5",
                big
                  ? "absolute right-3 left-8 text-[19px]"
                  : "shrink-0 text-muted-foreground @min-[22rem]:w-36",
                !rule.to && "text-needs"
              )}
            >
              <ArrowRight className="size-3.5 shrink-0" aria-hidden />
              <span className="truncate">{targetName(flow, rule)}</span>
            </span>
          )}
        </span>
        {change && !big && (
          <Tag role="selection">{change === "new" ? "new" : "edited"}</Tag>
        )}
        {wrong && !readOnly && (
          <TriangleAlert
            className="size-4 shrink-0 text-needs"
            aria-label="Has a problem"
          />
        )}
      </button>
    </div>
  )
}

export function PhaseTags({ phase, flow }: { phase: Phase; flow: Flow }) {
  const { live, unused, changeOf, problems, spells } = useShown()
  const now = live?.phase === phase.id
  const waiting = now && stateOf(live, flow, spells).role !== "working"
  const change = changeOf("phase", phase.id)
  const count = problems.filter((p) => p.phase === phase.id).length
  return (
    <>
      {now && (
        <Tag role={waiting ? "waiting" : "working"}>
          {waiting && <Pause className="size-3" aria-hidden />}
          {waiting ? "Now, waiting" : "Now"}
        </Tag>
      )}
      {flow.initial === phase.id && <Tag>Starts here</Tag>}
      {unused.has(phase.id) && <Tag>Not used now</Tag>}
      {change && (
        <Tag role="selection">{change === "new" ? "new" : "edited"}</Tag>
      )}
      {count > 0 && (
        <span className="flex items-center gap-1 text-xs text-needs">
          <TriangleAlert className="size-4" aria-hidden />
          {count > 1 && count}
          <span className="sr-only">{count} problems</span>
        </span>
      )}
    </>
  )
}

/** What a phase is and does, without its frame. Level 3 shows everything, 2 the names and targets, 1 only the name. */
export function PhaseBody({
  phase,
  level = 3,
}: {
  phase: Phase
  level?: 1 | 2 | 3
}) {
  const { flow, live, spells, own, readOnly, session } = useShown()
  const now = live?.phase === phase.id
  const spent =
    session.mode !== "idle" && session.mode !== "countdown"
      ? timeIn(session, phase.id)
      : null
  const rules = rulesFrom(flow, phase.id)
  const hide = level < 3 && "invisible"
  return (
    <>
      <div className="relative px-3 pt-2.5 pb-2">
        <div className="flex min-h-5 flex-wrap items-center gap-x-2 gap-y-1">
          {isEnd(phase) && level === 3 && (
            <Square
              className="size-3.5 fill-current text-muted-foreground"
              aria-hidden
            />
          )}
          <h3
            className={cn(
              "min-w-0 truncate text-base leading-5 font-semibold",
              hide,
              !phase.label && "text-needs"
            )}
          >
            {phase.label || "No name"}
          </h3>
          <span
            className={cn(
              "ml-auto flex items-center gap-1.5",
              level === 1 && "invisible"
            )}
          >
            {level === 3 && <PhaseTags phase={phase} flow={flow} />}
          </span>
        </div>
        <div
          className={cn(
            "mt-1 text-[13px] leading-[18px] text-muted-foreground",
            hide
          )}
        >
          {isEnd(phase) ? (
            <p>
              Logs out{blockOf(phase, "end")?.bed && " · trains in bed"}
              {blockOf(phase, "end")?.sleep && " · Mac sleeps"}
            </p>
          ) : (
            whatItDoes(phase, spells, own).map((t) => <p key={t}>{t}</p>)
          )}
          {reachedOnlyFromAny(flow, phase.id) && <p>Reached from any phase</p>}
          {now && live ? (
            <p className="text-foreground">
              for {span((live.now - live.enteredAt) / 1000)} · {live.reason}
            </p>
          ) : spent && spent.times > 0 ? (
            <p className="text-foreground">
              {spent.minutes} min ·{" "}
              {spent.times === 1 ? "once" : `${spent.times} times`}
            </p>
          ) : null}
        </div>
        {level < 3 && (
          <div
            className={cn(
              "absolute inset-x-3 top-2 font-semibold",
              level === 2 ? "text-[22px] leading-7" : "text-[34px] leading-9"
            )}
          >
            <span className="line-clamp-2">{phase.label || "No name"}</span>
            {now && (
              <span className="text-[18px] leading-6 text-working">Now</span>
            )}
          </div>
        )}
      </div>
      {!isEnd(phase) && (
        <div className="border-t border-border">
          {rules.map((r) => (
            <div
              key={r.id}
              className={cn(
                "relative border-b border-border/60 last:border-0",
                level === 1 && "invisible"
              )}
            >
              <RuleRow rule={r} big={level === 2} />
            </div>
          ))}
          {!readOnly && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                actions.addRule(phase.id)
              }}
              className={cn(
                "flex h-7 w-full items-center gap-1.5 px-3 text-xs text-muted-foreground outline-offset-[-2px]! hover:bg-muted hover:text-foreground",
                hide
              )}
            >
              <Plus className="size-3.5" aria-hidden /> rule
            </button>
          )}
        </div>
      )}
    </>
  )
}
