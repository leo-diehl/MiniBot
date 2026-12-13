import { Plus, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { type Own, USUAL_PAUSE } from "@/model/flow"
import { areasOf } from "@/model/screen"
import { seenIn } from "@/state/seen"
import { useStore } from "@/state/store"
import { Field, LinkButton } from "./basics"
import { Choice } from "./Choice"
import { ConditionFields } from "./ConditionFields"
import { HotkeyField } from "./HotkeyField"
import { NumberField } from "./NumberField"

/** A block you made. Changing it changes every phase that has it, at once. */
export function OwnForm({ own }: { own: Own }) {
  const setOwn = useStore((s) => s.setOwn)
  const set = (change: Partial<Own>) => setOwn(own.id, change)
  return (
    <div>
      <Field label="Name">
        <Input
          aria-label="Block name"
          value={own.name}
          onFocus={(e) => e.target.select()}
          onChange={(e) => set({ name: e.target.value })}
          className="h-7 w-44 border-control bg-field max-[760px]:h-9"
        />
      </Field>
      <Field label={own.kind === "slot" ? "Hotkey to put it on" : "Hotkey"}>
        <HotkeyField
          combos
          label={own.name}
          value={own.hotkey}
          onSave={(hotkey) => set({ hotkey })}
        />
      </Field>
      {own.kind === "slot" ? (
        <SlotFields own={own} set={set} />
      ) : (
        <PressFields own={own} set={set} />
      )}
    </div>
  )
}

type Set = (change: Partial<Own>) => void

function SlotFields({ own, set }: { own: Own; set: Set }) {
  const s = useStore()
  const area = areasOf(s.setup, [own]).find((a) => a.own === own.id)!
  return (
    <>
      <Field
        label="Hotkey to take it off (optional)"
        help={
          own.offHotkey
            ? undefined
            : "Without it the bot drags it to the backpack in phases with it off."
        }
      >
        <HotkeyField
          combos
          optional
          label={`${own.name}, take off`}
          value={own.offHotkey ?? ""}
          onSave={(offHotkey) => set({ offHotkey })}
        />
      </Field>
      <Field label="Slot on the screen" help={seenIn(s, area).text}>
        <LinkButton onClick={() => s.open("screen", area.id)}>
          {s.areas[area.id] ? "Change" : "Select"}
        </LinkButton>
      </Field>
    </>
  )
}

function PressFields({ own, set }: { own: Own; set: Set }) {
  const timer = !own.when.length
  return (
    <>
      <Field label="Press it">
        <Choice
          label="When to press it"
          className="w-44"
          value={timer ? "every" : "when"}
          options={[
            { value: "when", label: "when this is true" },
            { value: "every", label: "on a timer, every" },
          ]}
          onChange={(v) =>
            set(
              v === "when"
                ? {
                    when: [{ sensor: "mana", op: "<", value: null }],
                    every: null,
                  }
                : { when: [], every: 60 }
            )
          }
        />
      </Field>
      {own.when.map((c, i) => (
        <div key={i} className="py-1.5">
          {i > 0 && (
            <div className="mb-1.5 flex items-center justify-between">
              <span className="font-semibold">and</span>
              <Button
                size="icon-xs"
                variant="ghost"
                aria-label="Remove this condition"
                onClick={() =>
                  set({ when: own.when.filter((_, n) => n !== i) })
                }
              >
                <X />
              </Button>
            </div>
          )}
          <ConditionFields
            condition={c}
            onChange={(next) =>
              set({ when: own.when.map((x, n) => (n === i ? next : x)) })
            }
          />
        </div>
      ))}
      {!timer && (
        <Button
          size="sm"
          variant="ghost"
          className="text-muted-foreground"
          onClick={() =>
            set({
              when: [...own.when, { sensor: "soul", op: "<", value: null }],
            })
          }
        >
          <Plus /> and
        </Button>
      )}
      <Field label={timer ? "" : "Not again before"}>
        <NumberField
          label={timer ? "Seconds between presses" : "Not again before"}
          unit="s"
          value={own.every ?? (timer ? null : USUAL_PAUSE)}
          onSave={(every) => set({ every })}
        />
      </Field>
    </>
  )
}
