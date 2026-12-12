/** Every way to change a flow. Pure functions, so undo and tests stay simple. */
import {
  type Activity,
  type Condition,
  type Flow,
  type Phase,
  type Rule,
  PAUSABLE,
  SENSORS,
  type SensorId,
  newId,
  phaseOf,
  rulesFrom,
} from "@/model/flow"
import { insertPhase } from "@/model/quick"

export type PhaseKind = "empty" | "resting" | "ending"
const freeName = (flow: Flow, name: string) => {
  const taken = new Set(flow.phases.map((p) => p.label))
  let n = 2
  if (!taken.has(name)) return name
  while (taken.has(`${name} ${n}`)) n++
  return `${name} ${n}`
}
export function newPhase(flow: Flow, kind: PhaseKind): Phase {
  const base: Phase = {
    id: newId("p"),
    label: "",
    spell: null,
    ring: "with_runes",
    boots: "on",
    paused: [],
  }
  if (kind === "resting")
    return {
      ...base,
      label: freeName(flow, "Resting"),
      spell: "alt",
      ring: "off",
      boots: "off",
    }
  if (kind === "ending")
    return { ...base, label: freeName(flow, "Ending"), ends: true }
  return { ...base, label: freeName(flow, "New phase") }
}
export const addPhase = (flow: Flow, phase: Phase): Flow => ({
  ...flow,
  phases: insertPhase(flow.phases, phase),
})
export const setPhase = (
  flow: Flow,
  id: string,
  change: Partial<Phase>
): Flow => ({
  ...flow,
  phases: flow.phases.map((p) => (p.id === id ? { ...p, ...change } : p)),
})
export const deletePhase = (flow: Flow, id: string): Flow => ({
  ...flow,
  phases: flow.phases.filter((p) => p.id !== id),
  rules: flow.rules.filter((r) => r.from !== id && r.to !== id),
})
export const makeEnding = (flow: Flow, id: string): Flow => ({
  ...setPhase(flow, id, {
    ends: true,
    spell: null,
    paused: [],
    task: null,
    minStay: null,
    untick: undefined,
  }),
  rules: flow.rules.filter((r) => r.from !== id),
})
export function duplicatePhase(flow: Flow, id: string, copy: string): Flow {
  const p = phaseOf(flow, id)!
  return {
    ...addPhase(flow, {
      ...p,
      id: copy,
      label: freeName(flow, p.label),
      mark: undefined,
    }),
    rules: [
      ...flow.rules,
      ...rulesFrom(flow, id).map((r) => ({
        ...r,
        id: newId("r"),
        from: copy,
        mark: undefined,
      })),
    ],
  }
}
export const onlyIn = (flow: Flow, id: string, activity: Activity): Flow => ({
  ...flow,
  phases: flow.phases.map((p) =>
    p.ends
      ? p
      : {
          ...p,
          paused:
            p.id === id
              ? p.paused.filter((a) => a !== activity)
              : [...new Set([...p.paused, activity])],
        }
  ),
})
export const togglePaused = (p: Phase, a: Activity, runs: boolean) =>
  PAUSABLE.map((x) => x.id).filter((x) =>
    x === a ? !runs : p.paused.includes(x)
  )

export const newRule = (from: string, to: string | null = null): Rule => ({
  id: newId("r"),
  from,
  to,
  when: [{ sensor: "soul", op: "<", value: null }],
})
export const addRule = (flow: Flow, rule: Rule): Flow => ({
  ...flow,
  rules: [...flow.rules, rule],
})
export const setRule = (
  flow: Flow,
  id: string,
  change: Partial<Rule>
): Flow => ({
  ...flow,
  rules: flow.rules.map((r) => (r.id === id ? { ...r, ...change } : r)),
})
export const deleteRule = (flow: Flow, id: string): Flow => ({
  ...flow,
  rules: flow.rules.filter((r) => r.id !== id),
})
export const setCondition = (
  flow: Flow,
  id: string,
  index: number,
  c: Condition
): Flow => {
  const rule = flow.rules.find((r) => r.id === id)!
  return setRule(flow, id, {
    when: rule.when.map((x, i) => (i === index ? c : x)),
  })
}
export function conditionFor(sensor: SensorId, old: Condition): Condition {
  if (SENSORS[sensor].kind === "flag") return { sensor, op: "is", value: true }
  if (old.op === "is" || (old.op === "unreadable" && !SENSORS[sensor].readable))
    return { sensor, op: ">=", value: null }
  return { ...old, sensor, value: null }
}
/** Put a rule at another place among the rules of the same phase. */
export function placeRule(flow: Flow, id: string, index: number): Flow {
  const rule = flow.rules.find((r) => r.id === id)!
  const own = rulesFrom(flow, rule.from).filter((r) => r.id !== id)
  own.splice(Math.max(0, Math.min(index, own.length)), 0, rule)
  let next = 0
  return {
    ...flow,
    rules: flow.rules.map((r) => (r.from === rule.from ? own[next++] : r)),
  }
}
export const moveRuleTo = (flow: Flow, id: string, from: string): Flow => {
  const rule = flow.rules.find((r) => r.id === id)!
  return {
    ...flow,
    rules: [...flow.rules.filter((r) => r.id !== id), { ...rule, from }],
  }
}
