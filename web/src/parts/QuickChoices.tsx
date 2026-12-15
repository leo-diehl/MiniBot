import { type ReactNode, useState } from "react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Switch } from "@/components/ui/switch"
import {
  type Flow,
  SENSORS,
  blockOf,
  bootsOf,
  isEnd,
  ringOf,
  spellOf,
  withBlock,
  withoutBlock,
} from "@/model/flow"
import {
  type QuickNumber,
  QUICK,
  addBack,
  firstTelling,
  outAlert,
  tellOut,
  readTalk,
  tellThere,
  toldBy,
  writeTalk,
  makeSimple,
  readNoBoots,
  readQuick,
  setMarked,
  switchQuick,
  writeNoBoots,
  writeQuick,
} from "@/model/quick"
import { aboutToHold } from "@/model/session"
import { useStore } from "@/state/store"
import { LinkButton, Tag } from "./basics"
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
  const { inUse, draft, session, quick, go } = useStore()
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
      !["session_end", "wait_soul", "no_answer"].includes(id)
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

export function SoulChoices() {
  const { inUse, quick, spells } = useStore()
  const low = inUse.phases.find((p) => p.mark === "low_soul")
  return (
    <>
      <QuickRow
        id="rest_below"
        label="Rest when soul is below"
        unit="soul"
        toggle
      />
      {low && (
        <>
          <Row label="Meanwhile cast">
            <Choice
              label="Meanwhile cast"
              className="w-52"
              value={spellOf(low) ?? "none"}
              onChange={(v) =>
                quick("change the spell while resting", (f) =>
                  setMarked(f, "low_soul", (p) =>
                    v === "none"
                      ? withoutBlock(p, "cast")
                      : withBlock(p, { kind: "cast", spell: v })
                  )
                )
              }
              options={[
                { value: "none", label: "Nothing" },
                ...spells
                  .filter((s) => !s.soul || s.id === spellOf(low))
                  .map((s) => ({ value: s.id, label: s.name })),
              ]}
            />
          </Row>
          <Row label="Take off">
            <span className="flex gap-4">
              <label className="flex items-center gap-2">
                <Checkbox
                  checked={ringOf(low) === "off"}
                  onCheckedChange={(v) =>
                    quick("change the ring while resting", (f) =>
                      setMarked(f, "low_soul", (p) =>
                        withBlock(p, {
                          kind: "ring",
                          keep: v ? "off" : "with_runes",
                        })
                      )
                    )
                  }
                />
                Ring
              </label>
              <label className="flex items-center gap-2">
                <Checkbox
                  checked={bootsOf(low) === "off"}
                  onCheckedChange={(v) =>
                    quick("change the boots while resting", (f) =>
                      setMarked(f, "low_soul", (p) =>
                        withBlock(p, { kind: "boots", keep: v ? "off" : "on" })
                      )
                    )
                  }
                />
                Soft boots
              </label>
            </span>
          </Row>
        </>
      )}
      <QuickRow id="recover_at" label="Back to runes at" unit="soul" />
    </>
  )
}

export function BlankChoices() {
  const { on, setSwitch } = useStore()
  return (
    <>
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
    </>
  )
}

export function BootsChoices() {
  const { inUse, quick } = useStore()
  const noBoots = readNoBoots(inUse)
  return (
    <>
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
    </>
  )
}

export function EndChoices() {
  const { inUse, quick } = useStore()
  const end = inUse.phases.find((p) => p.mark === "end" && isEnd(p))
  return (
    <>
      <QuickRow id="session_end" label="End after" unit="min" toggle />
      <QuickRow id="wait_soul" label="Before ending, wait for" unit="soul" />
      {end &&
        (
          [
            ["bed", "Train in bed"],
            ["sleep", "Put the Mac to sleep"],
          ] as const
        ).map(([key, label]) => (
          <label
            key={key}
            className="flex min-h-9 items-center gap-2.5 max-[760px]:min-h-11"
          >
            <Switch
              checked={!!blockOf(end, "end")?.[key]}
              onCheckedChange={(v) =>
                quick(label.toLowerCase(), (f) =>
                  setMarked(f, "end", (p) =>
                    withBlock(p, {
                      ...blockOf(p, "end")!,
                      [key]: v || undefined,
                    })
                  )
                )
              }
            />
            {label}
          </label>
        ))}
    </>
  )
}

export function TalkChoices() {
  const { inUse, own, on, quick, setSwitch, addOwn, open } = useStore()
  const choice = readTalk(inUse)
  const told = toldBy(inUse, own)
  return (
    <div role="group" aria-label="When someone writes to you">
      {!on.listen && (
        <div className="flex flex-wrap items-center justify-between gap-2 py-1">
          <span className="text-muted-foreground">
            Listening is off, so the bot doesn't notice.
          </span>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setSwitch("listen", true)}
          >
            Switch it on
          </Button>
        </div>
      )}
      <Row label="The bot">
        <Choice
          label="When someone writes, the bot"
          className="w-52"
          value={choice}
          onChange={(v) =>
            quick("change what happens when someone writes", (f) =>
              writeTalk(f, v as "show" | "wait", own)
            )
          }
          options={[
            { value: "show", label: "goes on working" },
            { value: "wait", label: "stops and waits for you" },
          ]}
        />
      </Row>
      {choice === "wait" && (
        <>
          <QuickRow
            id="no_answer"
            label="Log out without an answer after"
            unit="min"
            toggle
          />
          <QuickRow id="quiet" label="Go on when it is quiet for" unit="min" />
          <Row
            label={
              <label className="flex items-center gap-2.5">
                <Switch
                  checked={!!told.length}
                  onCheckedChange={(v) => {
                    const id = v
                      ? (firstTelling(own)?.id ?? addOwn("notify"))
                      : null
                    quick("tell me on my phone", (f) =>
                      id
                        ? tellThere(f, id)
                        : setMarked(f, "talking", (p) =>
                            told.reduce(
                              (q, o) => withoutBlock(q, "notify", o.id),
                              p
                            )
                          )
                    )
                  }}
                />
                Tell me on my phone
              </label>
            }
          >
            {told.length > 0 && (
              <LinkButton
                onClick={() => open("activities", `own:${told[0].id}`)}
              >
                {told[0].name}
              </LinkButton>
            )}
          </Row>
        </>
      )}
    </div>
  )
}

/** A phone alert when the character stays out of the game: in every phase, so it is no step of the flow. */
export function OutChoices() {
  const { inUse, own, quick, addOwn, setOwn, open } = useStore()
  const alert = outAlert(own)
  const there = (id: string) =>
    inUse.phases.some((p) => !isEnd(p) && blockOf(p, "notify", id))
  const minutes = alert?.when.find((c) => c.sensor === "out_minutes")?.value
  const on = !!alert && there(alert.id)
  return (
    <div role="group" aria-label="When the character stays out of the game">
      <Row
        label={
          <label className="flex items-center gap-2.5">
            <Switch
              checked={on}
              onCheckedChange={(v) => {
                let id = alert?.id
                if (v && !id) {
                  id = addOwn("notify")
                  setOwn(id, {
                    name: "Out of the game",
                    when: [{ sensor: "out_minutes", op: ">=", value: 20 }],
                    text: "MiniBot: the character is out of the game",
                    urgent: false,
                  })
                }
                if (id) {
                  const which = id
                  quick("tell me when the character stays out", (f) =>
                    tellOut(f, which, v)
                  )
                }
              }}
            />
            Tell me on my phone when it stays out for
          </label>
        }
      >
        <NumberField
          label="Minutes out of the game before your phone is told"
          unit="min"
          value={typeof minutes === "number" ? minutes : null}
          disabled={!on}
          onSave={(value) =>
            alert &&
            setOwn(alert.id, {
              when: alert.when.map((c) =>
                c.sensor === "out_minutes" ? { ...c, value } : c
              ),
            })
          }
        />
      </Row>
      {on && alert && (
        <p className="text-xs text-muted-foreground">
          Server save doesn't count: it is planned. A disconnect does, and so
          does 10:15 for as long as it isn't back.{" "}
          <LinkButton onClick={() => open("activities", `own:${alert.id}`)}>
            {alert.name}
          </LinkButton>
        </p>
      )}
    </div>
  )
}

/** All of them. Activities shows each group with the activity it belongs to. */
export function QuickChoices() {
  return (
    <div>
      <Group title="Low soul">
        <SoulChoices />
      </Group>
      <Group title="Out of blank runes">
        <BlankChoices />
      </Group>
      <Group title="Out of soft boots">
        <BootsChoices />
      </Group>
      <Group title="When someone writes to you">
        <TalkChoices />
      </Group>
      <Group title="Session end">
        <EndChoices />
      </Group>
    </div>
  )
}
