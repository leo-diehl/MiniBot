import { useState } from "react"
import { Copy, Plus, Smartphone, X } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { NOTIFY_PAUSE, type Own, USUAL_PAUSE } from "@/model/flow"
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
      {own.kind !== "notify" && (
        <Field label={own.kind === "slot" ? "Hotkey to put it on" : "Hotkey"}>
          <HotkeyField
            combos
            label={own.name}
            value={own.hotkey}
            onSave={(hotkey) => set({ hotkey })}
          />
        </Field>
      )}
      {own.kind === "slot" ? (
        <SlotFields own={own} set={set} />
      ) : own.kind === "notify" ? (
        <NotifyFields own={own} set={set} />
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
      <Conditions own={own} set={set} />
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

function Conditions({ own, set }: { own: Own; set: Set }) {
  return (
    <>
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
      {own.when.length > 0 && (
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
    </>
  )
}

function NotifyFields({ own, set }: { own: Own; set: Set }) {
  const { testNotification, bot } = useStore()
  const [testing, setTesting] = useState(false)
  const begins = !own.when.length
  return (
    <>
      <label className="block py-1.5">
        What it says
        <Input
          aria-label="What it says"
          value={own.text ?? ""}
          maxLength={200}
          onChange={(e) => set({ text: e.target.value })}
          className="mt-1 h-8 w-full border-control bg-field max-[760px]:h-9"
        />
        <span className="mt-1 block text-xs text-muted-foreground">
          Only this text leaves your Mac, through Pushover. Never a name or a
          message from the game.
        </span>
      </label>
      <Field label="Send it">
        <Choice
          label="When to send it"
          className="w-44"
          value={begins ? "begins" : "when"}
          options={[
            { value: "when", label: "when this is true" },
            { value: "begins", label: "when the phase begins" },
          ]}
          onChange={(v) =>
            set({
              when:
                v === "when"
                  ? [{ sensor: "written_to", op: "is", value: true }]
                  : [],
            })
          }
        />
      </Field>
      <Conditions own={own} set={set} />
      <label className="flex min-h-9 items-center justify-between gap-4 py-1 max-[760px]:min-h-11">
        <span>
          Urgent
          <span className="block text-xs text-muted-foreground">
            Repeats every 30 s until you confirm it, for 10 min at most. It
            stops by itself when{" "}
            {begins ? "the phase is over" : "this is no longer true"}.
          </span>
        </span>
        <Switch
          aria-label="Urgent"
          checked={!!own.urgent}
          onCheckedChange={(urgent) => set({ urgent })}
        />
      </label>
      {!begins && (
        <Field label="Not again before">
          <NumberField
            label="Not again before"
            unit="s"
            value={own.every ?? NOTIFY_PAUSE}
            onSave={(every) => set({ every })}
          />
        </Field>
      )}
      {bot && !bot.notifyReady && <NotifySetup />}
      <Button
        size="sm"
        variant="outline"
        className="mt-2 max-[760px]:h-11"
        disabled={testing || !own.text?.trim()}
        onClick={async () => {
          setTesting(true)
          await testNotification(own.id)
          setTesting(false)
        }}
      >
        <Smartphone /> {testing ? "Sending…" : "Send a test"}
      </Button>
    </>
  )
}

const COMMAND = (account: string) =>
  `security add-generic-password -U -s "MiniBot Pushover" -a ${account} -w`
function NotifySetup() {
  return (
    <section
      aria-label="Set up Pushover"
      className="my-3 border-l-3 border-needs py-1 pl-3"
    >
      <h3 className="font-semibold">Set up Pushover first, once</h3>
      <ol className="mt-1.5 list-decimal space-y-2 pl-5 text-muted-foreground">
        <li>
          Get the Pushover app on your phone and make an account. Your{" "}
          <b className="font-medium text-foreground">user key</b> is on the
          first page of pushover.net.
        </li>
        <li>
          There, choose Create an Application and call it MiniBot. It gets an{" "}
          <b className="font-medium text-foreground">API token</b>.
        </li>
        <li>
          Save both in the Keychain, in Terminal on the Mac. Each command asks
          for the key twice, and shows nothing while you paste it. First the
          user key, then the API token:
          {["user", "token"].map((account) => (
            <span key={account} className="mt-1.5 flex items-start gap-1">
              <code className="min-w-0 flex-1 rounded-sm bg-field px-2 py-1 font-mono text-xs [overflow-wrap:anywhere] text-foreground">
                {COMMAND(account)}
              </code>
              <Button
                size="icon-sm"
                variant="ghost"
                aria-label={`Copy the command for the ${account === "user" ? "user key" : "API token"}`}
                onClick={() =>
                  navigator.clipboard?.writeText(COMMAND(account)).then(
                    () => toast("Copied"),
                    () => toast("Could not copy")
                  )
                }
              >
                <Copy />
              </Button>
            </span>
          ))}
        </li>
        <li>
          To hear it in silent mode, switch on Critical Alerts for emergency
          priority in the Pushover app's settings.
        </li>
      </ol>
    </section>
  )
}
