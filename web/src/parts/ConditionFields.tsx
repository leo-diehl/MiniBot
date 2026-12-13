import {
  type Condition,
  SENSORS,
  SENSOR_IDS,
  type SensorId,
  offFor,
} from "@/model/flow"
import { conditionFor } from "@/flow/edits"
import { useStore } from "@/state/store"
import { Choice } from "./Choice"
import { NumberField } from "./NumberField"

/** What is compared, how, and with which number. For rules and for the blocks you made. */
export function ConditionFields({
  condition: c,
  onChange,
  focus,
  lasting,
}: {
  condition: Condition
  onChange: (c: Condition) => void
  focus?: "sensor" | "value" | null
  /** Also ask how long it must last. */
  lasting?: boolean
}) {
  const on = useStore((s) => s.on)
  const info = SENSORS[c.sensor]
  const off = offFor(c.sensor, on)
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
    <>
      <div className="grid grid-cols-2 gap-2">
        <Choice
          label="What"
          className="w-full"
          value={c.sensor}
          autoFocus={focus === "sensor"}
          options={SENSOR_IDS.map((id) => ({
            value: id,
            label: SENSORS[id].label,
            group: SENSORS[id].group,
          }))}
          onChange={(v) => onChange(conditionFor(v as SensorId, c))}
        />
        <Choice
          label="Test"
          className="w-full"
          value={c.op === "is" ? (c.value ? "yes" : "no") : c.op}
          options={tests}
          onChange={(v) =>
            onChange(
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
      <div className="mt-2 flex flex-wrap items-start gap-x-5 gap-y-2">
        {(c.op === "<" || c.op === ">=") && (
          <NumberField
            label={`Value for ${info.label}`}
            autoFocus={focus === "value"}
            value={c.value as number | null}
            onSave={(value) => onChange({ ...c, value })}
          />
        )}
        {lasting && (
          <span className="flex min-h-7 items-center gap-1.5 text-muted-foreground">
            for at least
            <NumberField
              label="Seconds it must last"
              unit="s"
              optional
              value={c.forSeconds ?? null}
              onSave={(forSeconds) => onChange({ ...c, forSeconds })}
            />
          </span>
        )}
      </div>
      {off && (
        <p className="mt-1.5 text-xs text-muted-foreground">
          Only known while {off.label} is on.
        </p>
      )}
    </>
  )
}
