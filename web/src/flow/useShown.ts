import { create } from "zustand"
import {
  ANY,
  type Flow,
  differences,
  phaseOf,
  problemsOf,
  rulesFrom,
  skippedBecause,
  unusedPhases,
} from "@/model/flow"
import { useRunning, useStore } from "@/state/store"

/** The flow on screen: your edits, or the one in use. */
export function useShown() {
  const { inUse, draft, showInUse, session, spells, on, bot } = useStore()
  const running = useRunning()
  const flow = showInUse && running ? inUse : draft
  const changes =
    running && inUse !== draft ? differences(inUse, draft, spells) : []
  // The real bot cannot save a flow from here yet.
  const readOnly = flow !== draft || !!bot
  return {
    flow,
    running,
    changes,
    readOnly,
    session,
    spells,
    on,
    live: session.mode === "running" ? session : null,
    problems: readOnly ? [] : problemsOf(draft, spells),
    unused: unusedPhases(flow, on),
    skipped: (id: string) => {
      const r = flow.rules.find((x) => x.id === id)!
      return r.off ? "Rule off" : skippedBecause(flow, r, on)
    },
    changeOf: (key: "phase" | "rule", id: string) =>
      readOnly ? undefined : changes.find((c) => c[key] === id)?.kind,
  }
}

/** What the pointer is on. Kept apart from the bot's state, as it changes constantly. */
export const useHover = create<{ phase: string | null; rule: string | null }>(
  () => ({ phase: null, rule: null })
)

/** The rules that stand out: those of the selection and of what the pointer is on. */
export function lit(
  flow: Flow,
  selected: { phase?: string; rule?: string } | null
): { rules: Set<string>; phases: Set<string> } | null {
  if (!selected) return null
  const rules = selected.rule
    ? flow.rules.filter((r) => r.id === selected.rule)
    : flow.rules.filter(
        (r) => r.from === selected.phase || r.to === selected.phase
      )
  if (!rules.length && !selected.phase) return null
  const phases = new Set(
    rules.flatMap((r) => [r.from, ...(r.to ? [r.to] : [])])
  )
  if (selected.phase) phases.add(selected.phase)
  return { rules: new Set(rules.map((r) => r.id)), phases }
}

export const numberOf = (flow: Flow, id: string) => {
  const r = flow.rules.find((x) => x.id === id)!
  return rulesFrom(flow, r.from).indexOf(r) + 1
}
export const reachedOnlyFromAny = (flow: Flow, id: string) =>
  flow.initial !== id &&
  flow.rules.some((r) => r.to === id) &&
  flow.rules.filter((r) => r.to === id).every((r) => r.from === ANY)
export const nameOf = (flow: Flow, id: string | null) =>
  id === ANY ? "Any phase" : phaseOf(flow, id)?.label || "Unnamed phase"
