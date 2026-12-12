import { type ReactNode, useState } from "react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Switch } from "@/components/ui/switch"
import { type Flow, SENSORS } from "@/model/flow"
import {
  type Meanwhile,
  type QuickNumber,
  QUICK,
  addBack,
  makeSimple,
  readMeanwhile,
  readNoBoots,
  readQuick,
  setLowSoul,
  switchQuick,
  writeMeanwhile,
  writeNoBoots,
  writeQuick,
} from "@/model/quick"
import { aboutToHold } from "@/model/session"
import { useStore } from "@/state/store"
import { Tag } from "./basics"
import { Choice } from "./Choice"
import { NumberField } from "./NumberField"

const Row = ({
  label,
  children,
}: {
  label: ReactNode
  children: ReactNode
}) => (
  <div className="flex min-h-9 flex-wrap items-center justify-between gap-x-3 py-1 max-[760px]:min-h-11">
    <span>{label}</span>
    <div className="ml-auto flex justify-end has-[[role=alert]]:basis-full">
      {children}
    </div>
  </div>
)

/** One number, or switch and number, tied to its place in the flow, in one of four states. */
function QuickRow({
  id,
  label,
  unit,
  toggle,
}: {
  id: QuickNumber
  label: string
  unit: string
  toggle?: boolean
}) {
  const { inUse, draft, session, quick, go, setSwitch } = useStore()
  const [preview, setPreview] = useState<{
    words: string
    change: (f: Flow) => Flow
  } | null>(null)
  const q = readQuick(inUse, id)
  const edited = readQuick(draft, id)

  if (q.state === "missing" || q.state === "own")
    return (
      <div className="py-2">
        <div className="flex items-center justify-between gap-2">
          <span>{label}</span>
          <Tag role="selection">
            {q.state === "own" ? "Set in your flow" : "Not in your flow"}
          </Tag>
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          {q.state === "own" ? q.words : q.text}
        </p>
        {preview ? (
          <div className="mt-2 border-l-2 border-selection pl-3">
            <p>{preview.words}</p>
            <div className="mt-2 flex gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  quick(
                    q.state === "own" ? "make simple again" : "add it back",
                    preview.change
                  )
                  setPreview(null)
                }}
              >
                Change
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setPreview(null)}
              >
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <div className="mt-2 flex gap-2">
            {q.state === "own" && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => go("flow", { rule: q.rules[0].id })}
              >
                Open in flow
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                setPreview(
                  q.state === "own"
                    ? { words: q.change, change: (f) => makeSimple(f, id) }
                    : {
                        words:
                          "Puts the usual rule back, and its phase if that is gone too.",
                        change: (f) => addBack(f, id),
                      }
                )
              }
            >
              {q.state === "own" ? "Make simple again" : "Add it back"}
            </Button>
          </div>
        )}
      </div>
    )

  const value = q.state === "in_step" ? q.value : null
  const ends = (v: number) => {
    if (
      session.mode !== "running" ||
      !["session_end", "wait_soul"].includes(id)
    )
      return null
    const next = writeQuick(inUse, id, v)
    if (
      !next.rules.some(
        (r) =>
          r.mark &&
          QUICK[id].marks.includes(r.mark) &&
          (r.from === "*" || r.from === session.phase) &&
          aboutToHold(session, next, r)
      )
    )
      return null
    return {
      yes: "End now",
      text:
        id === "session_end"
          ? `The session has run ${Math.floor((session.now - session.startedAt) / 60000)} min. With ${v} it ends now and logs you out.`
          : `With ${v} the session ends now and logs you out.`,
    }
  }
  const name = `${label} ${unit}`
  return (
    <div>
      <Row
        label={
          toggle ? (
            <label className="flex items-center gap-2.5">
              <Switch
                checked={q.on}
                onCheckedChange={(on) => {
                  quick(`turn ${on ? "on" : "off"} "${label}"`, (f) =>
                    switchQuick(f, id, on)
                  )
                  if (id === "rest_below" && on) setSwitch("rune", true)
                }}
              />
              {label}
            </label>
          ) : (
            label
          )
        }
      >
        <NumberField
          label={name}
          unit={unit}
          value={value}
          ask={ends}
          disabled={!q.on}
          placeholder={
            q.state === "two_values"
              ? q.values.map((v) => v.value).join(" and ")
              : undefined
          }
          onSave={(v) => quick(`${label} ${v}`, (f) => writeQuick(f, id, v!))}
        />
      </Row>
      {q.state === "two_values" && (
        <p className="pb-1 text-xs text-muted-foreground">
          {q.values.map((v) => `${v.phase} uses ${v.value}`).join(", ")}. Typing
          a number sets both.
        </p>
      )}
      {draft !== inUse &&
        edited.state === "in_step" &&
        edited.value !== value && (
          <p className="pb-1 text-xs text-selection">
            Your edits that are not applied set this to {edited.value}.
          </p>
        )}
      {draft !== inUse && edited.state === "missing" && (
        <p className="pb-1 text-xs text-selection">
          Your edits that are not applied remove this.
        </p>
      )}
    </div>
  )
}

const Group = ({ title, children }: { title: string; children: ReactNode }) => (
  <fieldset className="border-t border-border py-3 first:border-0 first:pt-0">
    <legend className="float-left mb-1 w-full font-semibold">{title}</legend>
    <div className="clear-both">{children}</div>
  </fieldset>
)

export function QuickChoices() {
  const { inUse, quick, on, setSwitch } = useStore()
  const low = inUse.phases.find((p) => p.mark === "low_soul")
  const meanwhile = readMeanwhile(inUse)
  const noBoots = readNoBoots(inUse)
  return (
    <div>
      <Group title="Low soul">
        <QuickRow
          id="rest_below"
          label="Rest when soul is below"
          unit="soul"
          toggle
        />
        {low && meanwhile && (
          <>
            <Row label="Meanwhile">
              <Choice
                label="Meanwhile"
                className="w-52"
                value={meanwhile}
                onChange={(v) =>
                  quick("change what happens meanwhile", (f) =>
                    writeMeanwhile(f, v as Meanwhile)
                  )
                }
                options={[
                  { value: "alternate", label: "Cast the alternate spell" },
                  { value: "wait", label: "Just wait" },
                  { value: "stop", label: "Stop making runes" },
                ]}
              />
            </Row>
            {meanwhile === "stop" ? (
              <p className="pb-2 text-xs text-muted-foreground">
                Runes and Ring are switched off and stay off until you turn them
                on again. The session keeps running.
              </p>
            ) : (
              <Row label="Take off">
                <span className="flex gap-4">
                  <label className="flex items-center gap-2">
                    <Checkbox
                      checked={low.ring === "off"}
                      onCheckedChange={(v) =>
                        quick("change the ring while resting", (f) =>
                          setLowSoul(f, { ring: v ? "off" : "with_runes" })
                        )
                      }
                    />
                    Ring
                  </label>
                  <label className="flex items-center gap-2">
                    <Checkbox
                      checked={low.boots === "off"}
                      onCheckedChange={(v) =>
                        quick("change the boots while resting", (f) =>
                          setLowSoul(f, { boots: v ? "off" : "on" })
                        )
                      }
                    />
                    Soft boots
                  </label>
                </span>
              </Row>
            )}
          </>
        )}
        {meanwhile !== "stop" && (
          <QuickRow id="recover_at" label="Back to runes at" unit="soul" />
        )}
      </Group>
      <Group title="Out of blank runes">
        <Row
          label={
            <label className="flex items-center gap-2.5">
              <Switch
                checked={on.restock}
                onCheckedChange={(v) => setSwitch("restock", v)}
              />
              Restock
            </label>
          }
        >
          <span />
        </Row>
        <QuickRow
          id="look_again"
          label="If that fails, look again every"
          unit="min"
        />
      </Group>
      <Group title="Out of soft boots">
        {noBoots ? (
          <Row label="Then">
            <Choice
              label="Out of soft boots, then"
              className="w-52"
              value={noBoots}
              onChange={(v) =>
                quick("change what happens without boots", (f) =>
                  writeNoBoots(f, v as "wind_down" | "end")
                )
              }
              options={[
                { value: "wind_down", label: "Wind down first" },
                { value: "end", label: "End the session at once" },
              ]}
            />
          </Row>
        ) : (
          <p className="text-xs text-muted-foreground">
            Your flow has no rule for {SENSORS.boots_out.label}.
          </p>
        )}
      </Group>
      <Group title="Session end">
        <QuickRow id="session_end" label="End after" unit="min" toggle />
        <QuickRow id="wait_soul" label="Before ending, wait for" unit="soul" />
        <Row
          label={
            <label className="flex items-center gap-2.5">
              <Switch
                checked={on.bed}
                onCheckedChange={(v) => setSwitch("bed", v)}
              />
              Train in bed
            </label>
          }
        >
          <span />
        </Row>
        <Row
          label={
            <label className="flex items-center gap-2.5">
              <Switch
                checked={on.sleep}
                onCheckedChange={(v) => setSwitch("sleep", v)}
              />
              Put the Mac to sleep
            </label>
          }
        >
          <span />
        </Row>
      </Group>
    </div>
  )
}
