/** Quick choices: simple controls that read from and write to one marked place in the flow. They store nothing. */

import {
  isEnd,
  type Flow,
  type Mark,
  type Phase,
  type Rule,
  SENSORS,
  describeCondition,
  newId,
  phaseOf,
  targetLabel,
} from "./flow"
import { usualFlow } from "./samples"

export type QuickNumber =
  "rest_below" | "recover_at" | "look_again" | "session_end" | "wait_soul"

interface NumberSpec {
  marks: Mark[]
  sensor: Rule["when"][number]["sensor"]
  missing: string
}
export const QUICK: Record<QuickNumber, NumberSpec> = {
  rest_below: {
    marks: ["rest"],
    sensor: "soul",
    missing: "Your flow has no rule that starts resting.",
  },
  recover_at: {
    marks: ["recover"],
    sensor: "soul",
    missing: "Your flow has no way back from resting.",
  },
  look_again: {
    marks: ["look_again"],
    sensor: "phase_minutes",
    missing: "Your flow doesn't look for blank runes again.",
  },
  session_end: {
    marks: ["session_end"],
    sensor: "session_minutes",
    missing: "Your flow has no session end by time.",
  },
  wait_soul: {
    marks: ["wound_down", "blanks_end"],
    sensor: "soul",
    missing: "Your flow doesn't wait for soul before it ends.",
  },
}

export type QuickState =
  | { state: "in_step"; value: number | null; on: boolean; rules: Rule[] }
  | {
      state: "two_values"
      values: { value: number | null; phase: string }[]
      on: boolean
      rules: Rule[]
    }
  | { state: "own"; words: string; change: string; rules: Rule[] }
  | { state: "missing"; text: string }

export function readQuick(flow: Flow, key: QuickNumber): QuickState {
  const spec = QUICK[key]
  const rules = spec.marks.flatMap((m) =>
    flow.rules.filter((r) => r.mark === m)
  )
  if (!rules.length) return { state: "missing", text: spec.missing }
  const complex = rules.find(
    (r) =>
      r.when.length !== 1 ||
      r.when[0].sensor !== spec.sensor ||
      r.when[0].forSeconds ||
      !["<", ">="].includes(r.when[0].op)
  )
  if (complex) {
    const extra = complex.when.filter(
      (c, i) => i > 0 || c.sensor !== spec.sensor
    )
    return {
      state: "own",
      rules,
      words: `${phaseOf(flow, complex.from)?.label ?? "Any phase"} → ${targetLabel(flow, complex) ?? "nowhere"} when ${complex.when.map(describeCondition).join(" and ")}`,
      change: extra.length
        ? `Removes "${extra.map(describeCondition).join('" and "')}".`
        : `Goes back to a plain ${SENSORS[spec.sensor].label} number.`,
    }
  }
  const on = rules.some((r) => !r.off)
  const values = rules.map((r) => ({
    value: r.when[0].value as number | null,
    phase: phaseOf(flow, r.from)?.label ?? "Any phase",
  }))
  if (new Set(values.map((v) => v.value)).size > 1)
    return { state: "two_values", values, on, rules }
  return { state: "in_step", value: values[0].value, on, rules }
}

const eachRule = (
  flow: Flow,
  marks: Mark[],
  change: (r: Rule) => Rule
): Flow => ({
  ...flow,
  rules: flow.rules.map((r) =>
    r.mark && marks.includes(r.mark) ? change(r) : r
  ),
})

export const writeQuick = (flow: Flow, key: QuickNumber, value: number) =>
  eachRule(flow, QUICK[key].marks, (r) =>
    r.when.length === 1 ? { ...r, when: [{ ...r.when[0], value }] } : r
  )

export function switchQuick(flow: Flow, key: QuickNumber, on: boolean): Flow {
  return eachRule(flow, QUICK[key].marks, (r) => ({
    ...r,
    off: on ? undefined : true,
  }))
}

export function makeSimple(flow: Flow, key: QuickNumber): Flow {
  const usual = usualFlow()
  return eachRule(flow, QUICK[key].marks, (r) => {
    const model = usual.rules.find((u) => u.mark === r.mark)!.when[0]
    const kept = r.when.find(
      (c) => c.sensor === model.sensor && c.op === model.op
    )
    return { ...r, when: [{ ...model, value: kept?.value ?? model.value }] }
  })
}

/** Puts the usual rule back, with its phase if that is gone too. */
export function addBack(flow: Flow, key: QuickNumber): Flow {
  const usual = usualFlow()
  let next = flow
  const ensure = (id: string | null): string | null => {
    if (!id || id === "*") return id
    const model = phaseOf(usual, id)!
    const there =
      next.phases.find((p) => p.mark === model.mark) ?? phaseOf(next, id)
    if (there) return there.id
    next = { ...next, phases: insertPhase(next.phases, model) }
    return model.id
  }
  for (const mark of QUICK[key].marks) {
    if (next.rules.some((r) => r.mark === mark)) continue
    const model = usual.rules.find((r) => r.mark === mark)!
    const back = {
      ...model,
      id: newId("r"),
      from: ensure(model.from)!,
      to: ensure(model.to),
    }
    next = { ...next, rules: [...next.rules, back] }
    // A phase that came back needs its way out as well.
    for (const r of usual.rules.filter(
      (u) => u.from === model.to && !next.rules.some((n) => n.mark === u.mark)
    ))
      next = {
        ...next,
        rules: [
          ...next.rules,
          { ...r, id: newId("r"), from: back.to!, to: ensure(r.to) },
        ],
      }
  }
  return next
}

export const insertPhase = (phases: Phase[], phase: Phase) => {
  const at = isEnd(phase) ? phases.length : phases.findIndex((p) => isEnd(p))
  return at < 0
    ? [...phases, phase]
    : [...phases.slice(0, at), phase, ...phases.slice(at)]
}

export const readNoBoots = (flow: Flow): "wind_down" | "end" | null => {
  const rule = flow.rules.find((r) => r.mark === "boots_out")
  if (!rule) return null
  return isEnd(phaseOf(flow, rule.to)) ? "end" : "wind_down"
}
export function writeNoBoots(flow: Flow, choice: "wind_down" | "end"): Flow {
  const target = flow.phases.find(
    (p) => p.mark === (choice === "end" ? "end" : "winding_down")
  )
  return target
    ? eachRule(flow, ["boots_out"], (r) => ({ ...r, to: target.id }))
    : flow
}
/** Changes the phase that carries a mark, wherever it is and whatever it is called now. */
export const setMarked = (
  flow: Flow,
  mark: Mark,
  change: (p: Phase) => Phase
): Flow => ({
  ...flow,
  phases: flow.phases.map((p) => (p.mark === mark ? change(p) : p)),
})
