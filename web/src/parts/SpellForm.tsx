import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import type { Spell } from "@/model/flow"
import { useStore } from "@/state/store"
import { Field } from "./basics"
import { Choice } from "./Choice"
import { HotkeyField } from "./HotkeyField"
import { NumberField } from "./NumberField"

/** One spell. Changing it changes every phase that casts it, at once. */
export function SpellForm({ spell }: { spell: Spell }) {
  const setSpell = useStore((s) => s.setSpell)
  const timer = spell.every !== null
  return (
    <div>
      <Field label="Name">
        <Input
          aria-label="Spell name"
          value={spell.name}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setSpell(spell.id, { name: e.target.value })}
          className="h-7 w-44 border-control bg-field max-[760px]:h-9"
        />
      </Field>
      <Field label="Hotkey">
        <HotkeyField
          combos
          label={spell.name}
          value={spell.hotkey}
          onSave={(hotkey) => setSpell(spell.id, { hotkey })}
        />
      </Field>
      <Field label="Cast">
        <Choice
          label="When to cast"
          className="w-44"
          value={timer ? "every" : "mana"}
          options={[
            { value: "mana", label: "when mana reaches" },
            { value: "every", label: "on a timer, every" },
          ]}
          onChange={(v) =>
            setSpell(
              spell.id,
              v === "mana"
                ? { every: null }
                : { mana: null, every: spell.every ?? 30 }
            )
          }
        />
      </Field>
      <Field label="">
        {timer ? (
          <NumberField
            label="Seconds between casts"
            unit="s"
            value={spell.every}
            onSave={(every) => setSpell(spell.id, { every })}
          />
        ) : (
          <NumberField
            label="Mana to cast at"
            unit="mana"
            value={spell.mana}
            onSave={(mana) => setSpell(spell.id, { mana })}
          />
        )}
      </Field>
      <Field
        label="Soul per cast"
        help={
          spell.soul
            ? "Waits while soul is lower than this, or can't be read."
            : "Uses no soul, so it goes on when soul is low or can't be read."
        }
      >
        <NumberField
          label="Soul per cast"
          unit="soul"
          min={0}
          value={spell.soul}
          onSave={(soul) => setSpell(spell.id, { soul: soul ?? 0 })}
        />
      </Field>
      <Field
        label="Makes a rune"
        help={
          spell.makesRune
            ? "Uses a blank rune. The ring stays on while these are cast."
            : undefined
        }
      >
        <Switch
          aria-label="Makes a rune"
          checked={spell.makesRune}
          onCheckedChange={(makesRune) => setSpell(spell.id, { makesRune })}
        />
      </Field>
    </div>
  )
}
