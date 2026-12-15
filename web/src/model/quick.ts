/** Quick choices: simple controls that read from and write to one marked place in the flow. They store nothing. */

import {
  ANY,
  BACK,
  blockOf,
  isEnd,
  withBlock,
  withoutBlock,
  type Condition,
  type Own,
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
import { usualFlow, withTalk } from "./samples"

export type QuickNumber =
  | "rest_below"
  | "recover_at"
  | "look_again"
  | "session_end"
  | "wait_soul"
  | "no_answer"
  | "quiet"

interface NumberSpec {
  marks: Mark[]
  sensor: Rule["when"][number]["sensor"]
  /** What else belongs to the plain rule. */
  also?: Condition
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
  no_answer: {
    marks: ["not_answered"],
    sensor: "unanswered_minutes",
    missing: "Your flow doesn't end when you don't answer.",
  },
  quiet: {
    marks: ["talk_over"],
    sensor: "quiet_minutes",
    also: { sensor: "written_to", op: "is", value: false },
    missing: "Your flow has no way back after a conversation.",
  },
}

/** The flow that has every usual part. */
const usualParts = () => withTalk(usualFlow())
const alike = (a: Condition, b?: Condition) =>
  a.sensor === b?.sensor && a.op === b.op && a.value === b.value
/** The conditions, without the one that belongs to the plain rule. */
const own = (r: Rule, { also }: NumberSpec) =>
  r.when.filter((c) => !alike(c, also))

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
  const complex = rules.find((r) => {
    const [c, ...more] = own(r, spec)
    return (
      !c ||
      more.length ||
      c.sensor !== spec.sensor ||
      c.forSeconds ||
      !["<", ">="].includes(c.op)
    )
  })
  if (complex) {
    const extra = own(complex, spec).filter(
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
    value: own(r, spec)[0].value as number | null,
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
    own(r, QUICK[key]).length === 1
      ? {
          ...r,
          when: r.when.map((c) =>
            c.sensor === QUICK[key].sensor ? { ...c, value } : c
          ),
        }
      : r
  )

export function switchQuick(flow: Flow, key: QuickNumber, on: boolean): Flow {
  return eachRule(flow, QUICK[key].marks, (r) => ({
    ...r,
    off: on ? undefined : true,
  }))
}

export function makeSimple(flow: Flow, key: QuickNumber): Flow {
  const usual = usualParts()
  return eachRule(flow, QUICK[key].marks, (r) => {
    const { when } = usual.rules.find((u) => u.mark === r.mark)!
    const model = when.find((c) => c.sensor === QUICK[key].sensor)!
    const kept = r.when.find(
      (c) => c.sensor === model.sensor && c.op === model.op
    )
    return {
      ...r,
      when: when.map((c) =>
        c === model ? { ...c, value: kept?.value ?? c.value } : c
      ),
    }
  })
}

/** Puts the usual rule back, with its phase if that is gone too. */
export const addBack = (flow: Flow, key: QuickNumber) =>
  putBack(flow, QUICK[key].marks)
function putBack(flow: Flow, marks: Mark[]): Flow {
  const usual = usualParts()
  let next = flow
  const ensure = (id: string | null): string | null => {
    if (!id || id === ANY || id === BACK) return id
    const model = phaseOf(usual, id)!
    const there =
      next.phases.find((p) => p.mark === model.mark) ?? phaseOf(next, id)
    if (there) return there.id
    next = { ...next, phases: insertPhase(next.phases, model) }
    return model.id
  }
  for (const mark of marks) {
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

// --- when someone writes ------------------------------------------------------

/** The rule that leads to the phase you talk in, unless it is off. */
const talks = (flow: Flow) =>
  flow.rules.find((r) => r.mark === "wrote" && !r.off)
export const readTalk = (flow: Flow): "show" | "wait" =>
  talks(flow) ? "wait" : "show"
/** Those that say on your phone that somebody writes. */
const telling = (own: Own[]) =>
  own.filter(
    (o) =>
      o.kind === "notify" &&
      o.when.some((c) => c.sensor === "written_to" && c.value === true)
  )
export function writeTalk(
  flow: Flow,
  choice: "show" | "wait",
  own: Own[]
): Flow {
  if (choice === "show") return eachRule(flow, ["wrote"], off)
  if (flow.rules.some((r) => r.mark === "wrote"))
    return eachRule(flow, ["wrote"], (r) => ({ ...r, off: undefined }))
  const fresh = !flow.phases.some((p) => p.mark === "talking")
  const next = putBack(flow, ["wrote"])
  return fresh ? telling(own).reduce((f, o) => tellThere(f, o.id), next) : next
}
const off = (r: Rule): Rule => ({ ...r, off: true })

export const tellThere = (flow: Flow, own: string) =>
  setMarked(flow, "talking", (p) => withBlock(p, { kind: "notify", own }))
/** What tells you on your phone while somebody talks to you. */
export const toldBy = (flow: Flow, own: Own[]) => {
  const phase = flow.phases.find((p) => p.mark === "talking")
  return own.filter((o) => !o.off && phase && blockOf(phase, "notify", o.id))
}
/** What tells you on your phone when the character stays out of the game. */
export const outAlert = (own: Own[]) =>
  own.find(
    (o) =>
      o.kind === "notify" &&
      !o.off &&
      o.when.some((c) => c.sensor === "out_minutes")
  ) ?? null
/** Out of the game can happen in any phase: so it is in all of them, but an ending. */
export const tellOut = (flow: Flow, own: string, on: boolean): Flow => ({
  ...flow,
  phases: flow.phases.map((p) =>
    on && !isEnd(p)
      ? withBlock(p, { kind: "notify", own })
      : withoutBlock(p, "notify", own)
  ),
})
export const firstTelling = (own: Own[]) =>
  telling(own).find((o) => !o.off) ?? null

/** Seconds until this rule of the phase is true by itself, or null when it can't be. */
export function secondsUntil(
  flow: Flow,
  key: "no_answer" | "quiet",
  minutes: number | boolean | null | undefined
): number | null {
  const q = readQuick(flow, key)
  return q.state === "in_step" &&
    q.on &&
    q.value !== null &&
    typeof minutes === "number"
    ? Math.max(0, (q.value - minutes) * 60)
    : null
}
