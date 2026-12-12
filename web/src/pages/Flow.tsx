import { type KeyboardEvent, useEffect, useState } from "react"
import {
  ChevronDown,
  LocateFixed,
  Plus,
  Redo2,
  SlidersHorizontal,
  TriangleAlert,
  Undo2,
  X,
} from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { ANY, type Problem, hintsOf, phaseOf, rulesFrom } from "@/model/flow"
import { usualFlow } from "@/model/samples"
import { plural } from "@/model/words"
import { useMedia } from "@/lib/useMedia"
import { LinkButton, Tip } from "@/parts/basics"
import { QuickChoices } from "@/parts/QuickChoices"
import { useStore } from "@/state/store"
import { actions } from "@/flow/actions"
import { Diagram, showInDiagram } from "@/flow/Diagram"
import { EditsBar } from "@/flow/EditsBar"
import { FlowList } from "@/flow/FlowList"
import { RuleRow } from "@/flow/PhaseCard"
import { PhasePanel } from "@/flow/PhasePanel"
import { RulePanel } from "@/flow/RulePanel"
import { useShown } from "@/flow/useShown"

export function FlowPage() {
  const wide = useMedia("(min-width: 1200px)")
  const narrow = useMedia("(max-width: 759px)")
  const {
    selection,
    select,
    view,
    setView,
    undo,
    redo,
    past,
    future,
    apply,
    focusField,
  } = useStore()
  const { flow, live, problems, running, readOnly, on } = useShown()
  const [quickOpen, setQuickOpen] = useState(false)
  const [showProblems, setShowProblems] = useState(false)
  const phase =
    selection && "phase" in selection
      ? phaseOf(flow, selection.phase)
      : undefined
  const rule =
    selection && "rule" in selection
      ? flow.rules.find((r) => r.id === selection.rule)
      : undefined
  const list = narrow || view === "list"
  const chosen = phase ?? rule
  const hints = hintsOf(flow, on)

  useEffect(() => {
    // Cmd Z works anywhere on this page, except while typing in a field.
    const key = (e: globalThis.KeyboardEvent) => {
      if (
        !e.metaKey ||
        e.key.toLowerCase() !== "z" ||
        (e.target as HTMLElement).matches("input, textarea")
      )
        return
      e.preventDefault()
      if (e.shiftKey) redo()
      else undo()
    }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  }, [undo, redo])

  const current = () => {
    if (!live) return
    if (list)
      document
        .getElementById(`phase-${live.phase}`)
        ?.scrollIntoView({ block: "center", behavior: "smooth" })
    else showInDiagram(live.phase)
  }
  const keys = (e: KeyboardEvent) => {
    if (
      (e.target as HTMLElement).matches(
        "input, textarea, [role=combobox], [role=option]"
      )
    )
      return
    const done = () => {
      e.preventDefault()
      e.stopPropagation()
    }
    if (e.metaKey && e.key === "Enter") {
      done()
      return apply()
    }
    if (e.metaKey && e.key.toLowerCase() === "d") {
      done()
      return actions.duplicate()
    }
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
      done()
      if (rule && !readOnly)
        actions.shiftRule(rule.id, e.key === "ArrowUp" ? -1 : 1)
      return
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return
    if (e.key.startsWith("Arrow")) {
      done()
      return actions.walk(e.key)
    }
    if (e.key === "Escape") {
      done()
      return select(null)
    }
    if (e.key === "c") {
      done()
      return current()
    }
    if (e.key === "0") {
      done()
      return showInDiagram("fit")
    }
    if (e.key === "+" || e.key === "=") {
      done()
      return showInDiagram("in")
    }
    if (e.key === "-") {
      done()
      return showInDiagram("out")
    }
    if (readOnly) return
    if (e.key === "Delete" || e.key === "Backspace") {
      done()
      return actions.remove()
    }
    if (e.key === "p") {
      done()
      return actions.addPhase("empty")
    }
    if (e.key === "r" && phase && !phase.ends) {
      done()
      actions.addRule(phase.id)
    }
  }
  const open = (p: Problem) => {
    setShowProblems(false)
    select(p.rule ? { rule: p.rule } : { phase: p.phase! }, p.field)
  }

  const panel = (
    <div className="relative p-4" key={phase?.id ?? rule?.id ?? "quick"}>
      {chosen || quickOpen ? (
        <div className="absolute top-3 right-2 z-10">
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label="Close"
            onClick={() => {
              select(null)
              setQuickOpen(false)
            }}
          >
            <X />
          </Button>
        </div>
      ) : null}
      {phase ? (
        <PhasePanel phase={phase} key={`${phase.id}${focusField}`} />
      ) : rule ? (
        <RulePanel rule={rule} key={`${rule.id}${focusField}`} />
      ) : (
        <>
          <h2 className="mb-4 text-lg font-semibold">Quick choices</h2>
          <QuickChoices />
          <p className="mt-2 border-t border-border pt-3 text-xs text-muted-foreground">
            These take effect at once. They are simple handles on the flow
            beside them.
          </p>
        </>
      )}
    </div>
  )
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-2 max-[760px]:px-3">
        {!narrow && (
          <ToggleGroup
            size="sm"
            variant="outline"
            spacing={0}
            aria-label="View"
            value={[view]}
            onValueChange={(v) =>
              v.length && setView(v[0] as "diagram" | "list")
            }
          >
            <ToggleGroupItem value="diagram">Diagram</ToggleGroupItem>
            <ToggleGroupItem value="list">List</ToggleGroupItem>
          </ToggleGroup>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger
            disabled={readOnly}
            render={<Button size="sm" variant="outline" />}
          >
            <Plus /> Add phase <ChevronDown className="text-muted-foreground" />
          </DropdownMenuTrigger>
          <DropdownMenuContent className="w-72">
            <DropdownMenuItem onClick={() => actions.addPhase("empty")}>
              Empty phase
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => actions.addPhase("resting")}>
              Resting
              <span className="ml-auto text-xs text-muted-foreground">
                alternate spell, ring and boots off
              </span>
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => actions.addPhase("ending")}>
              Ending
              <span className="ml-auto text-xs text-muted-foreground">
                logs out
              </span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <Tip
          text={past.length ? `Undo: ${past.at(-1)!.label}` : "Nothing to undo"}
        >
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label="Undo"
            disabled={!past.length}
            onClick={undo}
          >
            <Undo2 />
          </Button>
        </Tip>
        <Tip
          text={
            future.length ? `Redo: ${future.at(-1)!.label}` : "Nothing to redo"
          }
        >
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label="Redo"
            disabled={!future.length}
            onClick={redo}
          >
            <Redo2 />
          </Button>
        </Tip>
        {live && (
          <Button size="sm" variant="ghost" onClick={current}>
            <LocateFixed />{" "}
            <span className="max-[760px]:hidden">Go to current phase</span>
            <span className="min-[761px]:hidden">Current</span>
          </Button>
        )}
        <div className="ml-auto flex items-center gap-2">
          {problems.length > 0 && (
            <Button
              size="sm"
              variant="ghost"
              className="text-needs"
              aria-expanded={showProblems}
              onClick={() => setShowProblems(!showProblems)}
            >
              <TriangleAlert /> {plural(problems.length, "problem")}
            </Button>
          )}
          {!running && !problems.length && (
            <span className="text-xs text-muted-foreground">Saved</span>
          )}
          <Button
            size="sm"
            variant="ghost"
            className="text-muted-foreground max-[760px]:hidden"
            disabled={readOnly}
            onClick={() =>
              useStore
                .getState()
                .edit("start over from the usual flow", usualFlow)
            }
          >
            Start over
          </Button>
          {!wide && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                select(null)
                setQuickOpen(true)
              }}
            >
              <SlidersHorizontal /> Quick choices
            </Button>
          )}
        </div>
      </div>
      <EditsBar />
      {showProblems && problems.length > 0 && (
        <ul className="border-b border-border px-4 py-2" role="alert">
          {problems.map((p) => (
            <li
              key={p.text}
              className="flex min-h-8 flex-wrap items-center gap-x-3"
            >
              <LinkButton onClick={() => open(p)}>{p.text}</LinkButton>
              {p.fix === "add_rule_to" && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => actions.leadTo(p.phase!)}
                >
                  Add a rule to it
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {!problems.length && hints.length > 0 && (
        <div className="border-b border-border px-4 py-1.5 text-xs text-muted-foreground">
          {hints.map((h) => (
            <p key={h.text}>{h.text}</p>
          ))}
        </div>
      )}
      <div className="relative flex min-h-0 flex-1">
        <div
          className="flex min-w-0 flex-1 flex-col outline-none"
          onKeyDown={keys}
        >
          {list ? (
            <div className="min-h-0 flex-1 overflow-auto p-4 max-[760px]:p-3">
              <FlowList />
            </div>
          ) : (
            <>
              <AnyBand />
              <Diagram />
            </>
          )}
        </div>
        {wide ? (
          <aside
            className="w-[380px] shrink-0 overflow-auto border-l border-border bg-card"
            onKeyDown={(e) => {
              if (e.key === "Escape" && chosen) backToFlow()
            }}
          >
            {panel}
          </aside>
        ) : (
          (chosen || quickOpen) && (
            <aside
              className={cn(
                "z-20 overflow-auto bg-card",
                narrow
                  ? "fixed inset-x-0 top-[75px] bottom-14"
                  : "absolute inset-y-0 right-0 w-[380px] border-l border-border"
              )}
            >
              {panel}
            </aside>
          )
        )}
      </div>
    </div>
  )
  function backToFlow() {
    const item = document.querySelector<HTMLElement>(
      `[data-item="${phase?.id ?? rule?.id}"]`
    )
    if (item) item.focus()
    else select(null)
  }
}

/** Rules that hold in every phase. Outside the canvas, because they are checked first and lines from every phase would hide the rest. */
function AnyBand() {
  const { flow, readOnly } = useShown()
  const [all, setAll] = useState(false)
  const rules = rulesFrom(flow, ANY)
  const shown = all ? rules : rules.slice(0, 3)
  return (
    <section
      aria-label="From any phase"
      className="flex items-start gap-3 border-b border-border bg-card px-4 py-1.5"
    >
      <h2 className="w-32 shrink-0 pt-1.5 font-semibold">
        From any phase
        <span className="block text-xs font-normal text-muted-foreground">
          checked first
        </span>
      </h2>
      <div className="grid min-w-0 flex-1 grid-cols-[repeat(auto-fit,minmax(23rem,1fr))] gap-x-4">
        {shown.map((r) => (
          <div key={r.id} className="@container">
            <RuleRow rule={r} showTarget />
          </div>
        ))}
      </div>
      <div className="flex shrink-0 pt-0.5">
        {rules.length > 3 && (
          <Button
            size="sm"
            variant="ghost"
            aria-expanded={all}
            onClick={() => setAll(!all)}
          >
            {all ? "Less" : `${rules.length - 3} more`}
          </Button>
        )}
        {!readOnly && (
          <Button
            size="sm"
            variant="ghost"
            className="text-muted-foreground"
            onClick={() => actions.addRule(ANY)}
          >
            <Plus /> rule
          </Button>
        )}
      </div>
    </section>
  )
}
