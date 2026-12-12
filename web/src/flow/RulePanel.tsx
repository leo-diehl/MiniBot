import { Plus, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import {
  isEnd,
  ANY,
  type Condition,
  type Rule,
  SENSORS,
  SENSOR_IDS,
  type SensorId,
  phaseOf,
  rulesFrom,
} from "@/model/flow"
import { readingsOf } from "@/model/session"
import { thousands } from "@/model/words"
import { Choice } from "@/parts/Choice"
import { LinkButton, Tag } from "@/parts/basics"
import { NumberField } from "@/parts/NumberField"
import { useStore } from "@/state/store"
import { actions } from "./actions"
import {
  addPhase,
  conditionFor,
  moveRuleTo,
  newPhase,
  setCondition,
  setRule,
} from "./edits"
import { nameOf, numberOf, useShown } from "./useShown"

const QUICK_MARKS = [
  "rest",
  "recover",
  "look_again",
  "session_end",
  "wound_down",
  "blanks_end",
]

export function RulePanel({ rule }: { rule: Rule }) {
  const { flow, live, problems, readOnly, skipped, on } = useShown()
  const { edit, select, focusField, setSwitch } = useStore()
  const readings = live ? readingsOf(live, flow) : {}
  const mine = problems.filter((p) => p.rule === rule.id)
  const set = (i: number, c: Condition) =>
    edit("change a condition", (f) => setCondition(f, rule.id, i, c))
  const why = skipped(rule.id)
  const goTo = (v: string) => {
    if (v !== "new")
      return edit("change where a rule leads", (f) =>
        setRule(f, rule.id, { to: v })
      )
    const phase = newPhase(flow)
    edit("add a phase", (f) =>
      setRule(addPhase(f, phase), rule.id, { to: phase.id })
    )
    select({ phase: phase.id }, "name")
  }
  return (
    <fieldset disabled={readOnly} className="min-w-0">
      <p className="text-muted-foreground">
        {rule.from === ANY ? (
          "Any phase"
        ) : (
          <LinkButton onClick={() => select({ phase: rule.from })}>
            {nameOf(flow, rule.from)}
          </LinkButton>
        )}
      </p>
      <div className="mt-1 flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">
          Rule {numberOf(flow, rule.id)} of {rulesFrom(flow, rule.from).length}
        </h2>
        <label className="flex items-center gap-2 text-muted-foreground">
          {rule.off ? "Off" : "On"}
          <Switch
            aria-label="Rule on"
            checked={!rule.off}
            onCheckedChange={(v) =>
              edit(v ? "switch a rule on" : "switch a rule off", (f) =>
                setRule(f, rule.id, { off: v ? undefined : true })
              )
            }
          />
        </label>
      </div>
      {why && why !== "Rule off" && (
        <p className="mt-2 flex items-center gap-2 text-muted-foreground">
          Skipped: {why}.
          <Button
            size="sm"
            variant="outline"
            className="text-foreground"
            onClick={() =>
              setSwitch(why.startsWith("Rest") ? "restock" : "boots", true)
            }
          >
            Turn on
          </Button>
        </p>
      )}
      {mine.map((p) => (
        <p key={p.text} className="mt-2 text-needs">
          {p.text}
        </p>
      ))}

      <div className="mt-5 space-y-4">
        {rule.when.map((c, i) => {
          const info = SENSORS[c.sensor]
          const now = readings[c.sensor]
          const tests =
            info.kind === "flag"
              ? [
                  { value: "yes", label: "yes" },
                  { value: "no", label: "no" },
                ]
              : [
                  { value: "<", label: "is below" },
                  { value: ">=", label: "is at least" },
                  ...(info.readable
                    ? [{ value: "unreadable", label: "can't be read" }]
                    : []),
                ]
          return (
            <div key={i}>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="font-semibold">{i ? "and" : "When"}</span>
                {rule.when.length > 1 && (
                  <Button
                    size="icon-xs"
                    variant="ghost"
                    aria-label="Remove this condition"
                    onClick={() =>
                      edit("remove a condition", (f) =>
                        setRule(f, rule.id, {
                          when: rule.when.filter((_, n) => n !== i),
                        })
                      )
                    }
                  >
                    <X />
                  </Button>
                )}
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Choice
                  label="What"
                  className="w-full"
                  value={c.sensor}
                  autoFocus={
                    i === rule.when.length - 1 && focusField === "sensor"
                  }
                  options={SENSOR_IDS.map((id) => ({
                    value: id,
                    label: SENSORS[id].label,
                    group: SENSORS[id].group,
                  }))}
                  onChange={(v) => set(i, conditionFor(v as SensorId, c))}
                />
                <Choice
                  label="Test"
                  className="w-full"
                  value={c.op === "is" ? (c.value ? "yes" : "no") : c.op}
                  options={tests}
                  onChange={(v) =>
                    set(
                      i,
                      v === "yes" || v === "no"
                        ? { ...c, op: "is", value: v === "yes" }
                        : {
                            ...c,
                            op: v as Condition["op"],
                            value: v === "unreadable" ? null : c.value,
                          }
                    )
                  }
                />
              </div>
              <div className="mt-2 flex min-h-7 flex-wrap items-start gap-x-5 gap-y-2">
                {(c.op === "<" || c.op === ">=") && (
                  <NumberField
                    label={`Value for ${info.label}`}
                    autoFocus={focusField === "value"}
                    value={c.value as number | null}
                    onSave={(v) => set(i, { ...c, value: v })}
                  />
                )}
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  for at least
                  <NumberField
                    label="Seconds it must last"
                    unit="s"
                    optional
                    value={c.forSeconds ?? null}
                    onSave={(v) => set(i, { ...c, forSeconds: v })}
                  />
                </span>
              </div>
              {now !== undefined && (
                <p className="mt-1.5 text-xs text-muted-foreground">
                  Now{" "}
                  {now === null
                    ? "can't be read"
                    : typeof now === "boolean"
                      ? now
                        ? "yes"
                        : "no"
                      : thousands(now)}
                </p>
              )}
              {info.group === "Boots" && !on.boots && (
                <p className="mt-1.5 text-xs text-muted-foreground">
                  Only known while Soft boots is on.
                </p>
              )}
            </div>
          )
        })}
        {!readOnly && (
          <div>
            <Button
              size="sm"
              variant="ghost"
              className="text-muted-foreground"
              onClick={() => {
                edit("add a condition", (f) =>
                  setRule(f, rule.id, {
                    when: [
                      ...rule.when,
                      {
                        sensor: rule.when.length ? "phase_minutes" : "soul",
                        op: rule.when.length ? ">=" : "<",
                        value: null,
                      },
                    ],
                  })
                )
                select({ rule: rule.id }, "value")
              }}
            >
              <Plus /> {rule.when.length ? "and" : "Add condition"}
            </Button>
            <p className="mt-1 text-xs text-muted-foreground">
              All must hold. For "or", add a second rule:{" "}
              <LinkButton onClick={() => actions.duplicateRule(rule.id)}>
                Duplicate this rule
              </LinkButton>
            </p>
          </div>
        )}
        <div>
          <span className="mb-1.5 block font-semibold">go to</span>
          <Choice
            label="Go to"
            className="w-full"
            placeholder="Choose a phase…"
            invalid={!rule.to}
            value={rule.to}
            onChange={goTo}
            options={[
              ...flow.phases
                .filter((p) => p.id !== rule.from)
                .map((p) => ({ value: p.id, label: p.label || "No name" })),
              { value: "new", label: "New phase…" },
            ]}
          />
          {rule.to && phaseOf(flow, rule.to) && (
            <LinkButton
              className="mt-1.5 text-xs"
              onClick={() => select({ phase: rule.to! })}
            >
              Open {nameOf(flow, rule.to)}
            </LinkButton>
          )}
        </div>
      </div>
      {rule.mark && QUICK_MARKS.includes(rule.mark) && (
        <p className="mt-5">
          <Tag role="selection">Also a quick choice</Tag>
        </p>
      )}
      {!readOnly && (
        <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-border pt-4">
          <Button
            size="sm"
            variant="outline"
            onClick={() => actions.duplicateRule(rule.id)}
          >
            Duplicate
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => actions.deleteRule(rule.id)}
          >
            Delete
          </Button>
          <Choice
            label="Move to"
            placeholder="Move to…"
            className="ml-auto"
            value={null}
            onChange={(v) =>
              edit("move a rule", (f) => moveRuleTo(f, rule.id, v))
            }
            options={[
              { value: ANY, label: "Any phase" },
              ...flow.phases
                .filter((p) => !isEnd(p))
                .map((p) => ({ value: p.id, label: p.label || "No name" })),
            ].filter((o) => o.value !== rule.from && o.value !== rule.to)}
          />
        </div>
      )}
    </fieldset>
  )
}
