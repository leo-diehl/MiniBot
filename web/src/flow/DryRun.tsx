import { useState } from "react"
import { FlaskConical } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { capital, plural, span } from "@/model/words"
import { NumberField } from "@/parts/NumberField"
import { Track } from "@/parts/Track"
import { reach } from "@/state/live"
import { useStore } from "@/state/store"
import { useShown } from "./useShown"

/** What src/dry_run.py answers. */
interface Answer {
  steps: { phase: string; label: string; at: number; why: string }[]
  more: number
  seconds: number
  ended: boolean
  runes: number
  count: Record<string, number>
  left: { mana: number; soul: number; blanks: number; supply: number }
  errors: string[]
}

const START = {
  soul: 100,
  blanks: 60,
  supply: 300,
  manaPerMinute: 900,
  bootsMinutes: 240,
  spareBoots: 0,
  writesAfter: 0,
  answerAfter: 0,
}
const FIELDS: [keyof typeof START, string, string][] = [
  ["soul", "Soul", ""],
  ["manaPerMinute", "Mana you gain", "per min"],
  ["blanks", "Blank runes in the bag", ""],
  ["supply", "Blank runes in the supply", ""],
  ["bootsMinutes", "Soft boots left", "min"],
  ["spareBoots", "Spare pairs", ""],
]
/** Only with Listening on: nobody notices it otherwise. */
const TALK: typeof FIELDS = [
  ["writesAfter", "Someone writes after", "min"],
  ["answerAfter", "You answer after", "min"],
]

/** The flow on screen, played by the real bot code in a made-up game. */
export function DryRun() {
  const { flow, problems } = useShown()
  const { spells, own, on } = useStore()
  const [start, setStart] = useState(START)
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [wrong, setWrong] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    setWrong(null)
    try {
      const body = { flow, spells, own, start }
      setAnswer(await (await reach("dry_run", body, 65_000)).json())
    } catch (error) {
      setAnswer(null)
      setWrong((error as Error).message)
    }
    setBusy(false)
  }
  return (
    <Dialog onOpenChange={() => setAnswer(null)}>
      <DialogTrigger
        render={
          <Button size="sm" variant="outline" disabled={!!problems.length} />
        }
      >
        <FlaskConical /> Dry run
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Dry run</DialogTitle>
          <DialogDescription>
            Plays this flow in a made-up game, hours in seconds. Nothing is sent
            to Tibia.
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-2 gap-x-8 gap-y-2 max-[760px]:grid-cols-1">
          {[...FIELDS, ...(on.listen ? TALK : [])].map(([key, label, unit]) => (
            <label
              key={key}
              className="flex min-h-8 items-center justify-between gap-3"
            >
              {label}
              <NumberField
                label={label}
                unit={unit}
                min={0}
                value={start[key]}
                onSave={(v) => setStart((s) => ({ ...s, [key]: v ?? 0 }))}
              />
            </label>
          ))}
        </div>
        {on.listen && (
          <p className="text-xs text-muted-foreground">
            With 0 nobody writes, or you never answer.
          </p>
        )}
        <div>
          <Button size="sm" disabled={busy} onClick={run}>
            {busy ? "Playing…" : answer ? "Run again" : "Run"}
          </Button>
        </div>
        {wrong && (
          <p role="alert" className="text-needs">
            {wrong}
          </p>
        )}
        {answer && <Result answer={answer} />}
      </DialogContent>
    </Dialog>
  )
}

function Result({ answer: a }: { answer: Answer }) {
  const [began] = useState(() => Date.now())
  // The last step of a session that ended is the ending itself.
  const phases = a.ended ? a.steps.slice(0, -1) : a.steps
  const at = (i: number) =>
    began + 1000 * (a.steps[i]?.at ?? (a.more ? a.steps.at(-1)!.at : a.seconds))
  return (
    <section aria-label="Result" className="space-y-4">
      <p className="text-lg font-medium">
        {a.ended
          ? `Ends after ${span(a.seconds)}`
          : `Still going after ${span(a.seconds)}`}
        , {plural(a.runes, "rune")}
      </p>
      {a.errors.map((e) => (
        <p key={e} className="text-needs">
          {e}
        </p>
      ))}
      <Track
        over
        now={at(a.steps.length)}
        track={phases.map((p, i) => ({
          phase: p.phase,
          label: p.label,
          from: at(i),
          to: at(i + 1),
        }))}
      />
      <ol className="max-h-64 overflow-auto border-y border-border">
        {a.steps.map((s, i) => (
          <li
            key={i}
            className="flex gap-4 border-b border-border/60 py-1.5 last:border-0"
          >
            <span className="w-20 shrink-0 text-right text-muted-foreground">
              {s.at ? span(s.at) : "start"}
            </span>
            <span className="min-w-0">
              <span className="font-medium">{s.label}</span>
              <span className="block text-xs text-muted-foreground">
                {capital(s.why)}
              </span>
            </span>
          </li>
        ))}
        {a.more > 0 && (
          <li className="py-1.5 text-muted-foreground">
            and {plural(a.more, "more change")}
          </li>
        )}
      </ol>
      <dl className="grid grid-cols-2 gap-x-8 gap-y-1 max-[760px]:grid-cols-1">
        {[
          ...Object.entries(a.count),
          ["Blank runes left", a.left.blanks + a.left.supply],
          ["Soul at the end", a.left.soul],
        ].map(([what, n]) => (
          <div key={what} className="flex justify-between gap-3">
            <dt className="text-muted-foreground">{what}</dt>
            <dd>{n.toLocaleString("en-US")}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted-foreground">
        Made up: 4 soul a minute, rings last 20 min, soft boots 4 h, a potion
        gives 150 mana, restocking brings 60 blanks. Server save and lost
        connections are left out.
      </p>
    </section>
  )
}
