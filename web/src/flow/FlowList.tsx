import { useState } from "react"
import { ChevronRight, Plus } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { isEnd, ANY } from "@/model/flow"
import { stateOf } from "@/model/session"
import { span } from "@/model/words"
import { useStore } from "@/state/store"
import { actions } from "./actions"
import { PhaseTags, whatItDoes } from "./PhaseCard"
import { SortableRules } from "./SortableRules"
import { reachedOnlyFromAny, useShown } from "./useShown"

export function FlowList() {
  const { flow, live, spells, own, readOnly } = useShown()
  const { selection, select } = useStore()
  const [toggled, setToggled] = useState<Record<string, boolean>>({})
  const openAtFirst = (id: string) =>
    live ? live.phase === id : flow.phases.length <= 6 || flow.initial === id
  const add = (from: string) =>
    !readOnly && (
      <Button
        size="sm"
        variant="ghost"
        className="mt-1 text-muted-foreground"
        onClick={() => actions.addRule(from)}
      >
        <Plus /> Rule
      </Button>
    )
  return (
    <div className="mx-auto w-full max-w-3xl space-y-5">
      <section>
        <h2 className="mb-2 font-semibold">From any phase, checked first</h2>
        <SortableRules from={ANY} />
        {add(ANY)}
      </section>
      {flow.phases.map((p) => {
        const open = toggled[p.id] ?? openAtFirst(p.id)
        const now = live?.phase === p.id
        const selected =
          !!selection && "phase" in selection && selection.phase === p.id
        return (
          <section
            key={p.id}
            id={`phase-${p.id}`}
            aria-label={p.label}
            className={cn(
              "rounded-sm border bg-card",
              now &&
                (stateOf(live, flow, spells).role === "working"
                  ? "border-working"
                  : "border-waiting"),
              selected && "outline-2 outline-offset-2 outline-selection"
            )}
          >
            <div className="flex items-center gap-1 px-1 py-1.5">
              {isEnd(p) ? (
                <span className="w-7" />
              ) : (
                <Button
                  size="icon-sm"
                  variant="ghost"
                  aria-label={open ? `Close ${p.label}` : `Open ${p.label}`}
                  aria-expanded={open}
                  onClick={() => setToggled({ ...toggled, [p.id]: !open })}
                >
                  <ChevronRight
                    className={cn("transition-transform", open && "rotate-90")}
                  />
                </Button>
              )}
              <button
                type="button"
                data-item={p.id}
                className="flex min-h-7 min-w-0 flex-1 flex-wrap items-center gap-2 text-left max-[760px]:min-h-10"
                onClick={() => select({ phase: p.id })}
              >
                <span className="text-base font-semibold">
                  {p.label || "No name"}
                </span>
                <PhaseTags phase={p} flow={flow} />
                {now && live && (
                  <span className="text-muted-foreground">
                    for {span((live.now - live.enteredAt) / 1000)}
                  </span>
                )}
              </button>
            </div>
            {open && !isEnd(p) && (
              <div className="px-2 pb-2">
                <p className="px-7 pb-2 text-muted-foreground">
                  {whatItDoes(p, spells, own).join(" · ")}
                  {reachedOnlyFromAny(flow, p.id) &&
                    " · Reached from any phase"}
                </p>
                <SortableRules from={p.id} />
                {add(p.id)}
              </div>
            )}
          </section>
        )
      })}
    </div>
  )
}
