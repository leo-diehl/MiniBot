import { useState } from "react"
import { ChevronRight, MoreHorizontal, Plus } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import {
  castWords,
  isEnd,
  ANY,
  PAUSABLE,
  type Phase,
  type Ring,
  rulesFrom,
} from "@/model/flow"
import { Choice } from "@/parts/Choice"
import { LinkButton, Tip } from "@/parts/basics"
import { SpellForm } from "@/parts/SpellForm"
import { NumberField } from "@/parts/NumberField"
import { useStore } from "@/state/store"
import { actions } from "./actions"
import { onlyIn, setPhase, togglePaused } from "./edits"
import { SortableRules } from "./SortableRules"
import { nameOf, numberOf, useShown } from "./useShown"

const Part = ({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) => (
  <section className="border-t border-border py-4">
    <h3 className="mb-2 font-semibold">{title}</h3>
    {children}
  </section>
)
const Line = ({
  label,
  children,
}: {
  label: string
  children: React.ReactNode
}) => (
  <div className="grid min-h-9 grid-cols-[6.5rem_minmax(0,1fr)] items-center gap-3">
    <span>{label}</span>
    {children}
  </div>
)

export function PhasePanel({ phase }: { phase: Phase }) {
  const { flow, spells, on, problems, readOnly } = useShown()
  const { edit, select, focusField, addSpell } = useStore()
  const [editing, setEditing] = useState(focusField === "spell")
  const set = (label: string, change: Partial<Phase>, key?: string) =>
    edit(
      `${label} of ${phase.label || "the phase"}`,
      (f) => setPhase(f, phase.id, change),
      key
    )
  const start = flow.initial === phase.id
  const spell = spells.find((s) => s.id === phase.spell)
  const usedIn = flow.phases.filter((p) => p.spell === phase.spell).length
  const [more, setMore] = useState(!!phase.minStay)
  const ways = flow.rules.filter((r) => r.to === phase.id)
  const mine = problems.filter((p) => p.phase === phase.id)
  return (
    <fieldset disabled={readOnly} className="min-w-0">
      <div className="pb-4">
        <Input
          autoFocus={focusField === "name"}
          onFocus={(e) => focusField === "name" && e.target.select()}
          aria-label="Phase name"
          value={phase.label}
          placeholder="Phase name"
          onChange={(e) =>
            set("rename", { label: e.target.value }, `name:${phase.id}`)
          }
          className="-ml-2 h-9 w-[calc(100%-1.5rem)] border-transparent bg-transparent px-2 text-lg font-semibold hover:border-control focus-visible:bg-field"
        />
        {mine.map((p) => (
          <p
            key={p.text}
            className="mt-1 flex flex-wrap items-center gap-2 text-needs"
          >
            {p.text}
            {p.fix === "add_rule_to" && (
              <Button
                size="sm"
                variant="outline"
                className="text-foreground"
                onClick={() => actions.leadTo(phase.id)}
              >
                Add a rule to it
              </Button>
            )}
          </p>
        ))}
        <div className="mt-3">
          <Line label="Job">
            <Choice
              label="Job"
              className="w-full"
              value={phase.job ?? "none"}
              options={[
                { value: "none", label: "None" },
                { value: "restock", label: "Restock runes" },
                ...(start ? [] : [{ value: "end", label: "End the session" }]),
              ]}
              onChange={(v) =>
                v === "end"
                  ? actions.makeEnding(phase.id)
                  : set("job", {
                      job: v === "none" ? null : "restock",
                      bed: undefined,
                      sleep: undefined,
                    })
              }
            />
          </Line>
        </div>
        <p className="text-xs text-muted-foreground">
          {isEnd(phase)
            ? "The session is over here, so nothing else runs."
            : phase.job
              ? 'Goes on until a rule for "restocked" or "restocking failed" leads out.'
              : start
                ? "The session starts here, so it can't end here."
                : "The phase goes on until a rule leads out."}
        </p>
      </div>

      {isEnd(phase) ? (
        <Part title="Log out, then">
          {(
            [
              ["bed", "Train in bed"],
              ["sleep", "Put the Mac to sleep"],
            ] as const
          ).map(([key, label]) => (
            <label
              key={key}
              className="flex min-h-9 items-center justify-between"
            >
              {label}
              <Switch
                checked={!!phase[key]}
                onCheckedChange={(v) => set(label, { [key]: v || undefined })}
              />
            </label>
          ))}
          <p className="mt-1 text-xs text-muted-foreground">
            Only for this ending. Another one can do something else.
          </p>
        </Part>
      ) : (
        <>
          <Part title="Cast">
            <Choice
              label="Spell"
              className="w-full"
              value={phase.spell ?? "none"}
              options={[
                { value: "none", label: "Nothing" },
                ...spells.map((s) => ({ value: s.id, label: s.name })),
                { value: "new", label: "New spell…" },
              ]}
              onChange={(v) => {
                set("spell", {
                  spell: v === "none" ? null : v === "new" ? addSpell() : v,
                })
                setEditing(v === "new")
              }}
            />
            {spell && (
              <>
                <p className="mt-1.5 text-xs text-muted-foreground">
                  {spell.hotkey || "No hotkey"}, {castWords(spell)} ·{" "}
                  {spell.soul ? `uses ${spell.soul} soul` : "uses no soul"} ·{" "}
                  {spell.makesRune ? "makes a rune" : "makes no rune"}
                </p>
                <LinkButton
                  aria-expanded={editing}
                  className="mt-1.5"
                  onClick={() => setEditing(!editing)}
                >
                  {editing ? "Done" : "Edit spell"}
                </LinkButton>
                {editing && (
                  <div className="mt-2 border-l-2 border-border pl-3">
                    <SpellForm spell={spell} />
                    <p className="mt-1 text-xs text-muted-foreground">
                      Takes effect at once, in{" "}
                      {usedIn > 1 ? `all ${usedIn} phases` : "every phase"} that{" "}
                      {usedIn > 1 ? "cast" : "casts"} it.
                    </p>
                  </div>
                )}
              </>
            )}
          </Part>
          <Part title="Wear">
            <Line label="Ring">
              <Choice
                label="Ring"
                className="w-full"
                value={phase.ring}
                onChange={(v) => set("ring", { ring: v as Ring })}
                options={[
                  { value: "with_runes", label: "On while making runes" },
                  { value: "on", label: "Always on" },
                  { value: "off", label: "Off" },
                  { value: "alone", label: "Leave it alone" },
                ]}
              />
            </Line>
            <Line label="Soft boots">
              <Choice
                label="Soft boots"
                className="w-full"
                value={phase.boots}
                onChange={(v) => set("boots", { boots: v as "on" | "off" })}
                options={[
                  { value: "on", label: "On" },
                  { value: "off", label: "Off, to save them" },
                ]}
              />
            </Line>
          </Part>
          <Part title="Runs in this phase">
            {PAUSABLE.map((a) => (
              <div key={a.id} className="group flex min-h-8 items-center gap-2">
                <label className="flex flex-1 items-center gap-2">
                  <Checkbox
                    checked={!phase.paused.includes(a.id)}
                    onCheckedChange={(v) =>
                      set(a.label, { paused: togglePaused(phase, a.id, v) })
                    }
                  />
                  {a.label}
                  {!on[a.id] && (
                    <span className="text-xs text-muted-foreground">
                      off everywhere
                    </span>
                  )}
                </label>
                <DropdownMenu>
                  <DropdownMenuTrigger
                    render={
                      <Button
                        size="icon-sm"
                        variant="ghost"
                        aria-label={`More for ${a.label}`}
                        className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100 aria-expanded:opacity-100"
                      />
                    }
                  >
                    <MoreHorizontal />
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="w-44">
                    <DropdownMenuItem
                      onClick={() =>
                        edit(`run ${a.label} only here`, (f) =>
                          onlyIn(f, phase.id, a.id)
                        )
                      }
                    >
                      Only in this phase
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            ))}
          </Part>
          <section className="border-t border-border py-2">
            <button
              type="button"
              aria-expanded={more}
              onClick={() => setMore(!more)}
              className="flex h-8 items-center gap-1 font-semibold"
            >
              <ChevronRight
                className={cn(
                  "size-4 transition-transform",
                  more && "rotate-90"
                )}
                aria-hidden
              />
              More
            </button>
            {more && (
              <div className="pt-1 pb-2">
                <Line label="Stay at least">
                  <NumberField
                    label="Stay at least"
                    unit="s"
                    optional
                    value={phase.minStay ?? null}
                    onSave={(v) => set("minimum stay", { minStay: v })}
                  />
                </Line>
                <p className="text-xs text-muted-foreground">
                  Stops quick back and forth. Rules that end the session don't
                  wait for it.
                </p>
              </div>
            )}
          </section>
          <Part title="Ways out">
            <SortableRules from={phase.id} />
            <Button
              size="sm"
              variant="ghost"
              className="mt-1.5 text-muted-foreground"
              onClick={() => actions.addRule(phase.id)}
            >
              <Plus /> Add rule
            </Button>
            {!rulesFrom(flow, phase.id).length && (
              <p className="mt-1 text-xs text-muted-foreground">
                No rule of its own leads out of this phase.
              </p>
            )}
          </Part>
        </>
      )}
      <Part title="Ways in">
        {ways.length ? (
          <ul className="space-y-1.5">
            {ways.map((r) => (
              <li key={r.id}>
                <LinkButton onClick={() => select({ rule: r.id })}>
                  {r.from === ANY ? "Any phase" : nameOf(flow, r.from)}, rule{" "}
                  {numberOf(flow, r.id)}
                </LinkButton>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">
            {start ? "The session starts here." : "Nothing leads here yet."}
          </p>
        )}
      </Part>
      {!readOnly && (
        <div className="flex gap-2 border-t border-border pt-4">
          {!start && !isEnd(phase) && (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                edit("change the start", (f) => ({ ...f, initial: phase.id }))
              }
            >
              Start here
            </Button>
          )}
          <Button
            size="sm"
            variant="outline"
            onClick={() => actions.duplicatePhase(phase.id)}
          >
            Duplicate
          </Button>
          {start ? (
            <Tip text="The session starts here. Make another phase the start first.">
              <Button
                size="sm"
                variant="outline"
                aria-disabled
                className="opacity-50"
                onClick={() => actions.deletePhase(phase.id)}
              >
                Delete
              </Button>
            </Tip>
          ) : (
            <Button
              size="sm"
              variant="outline"
              onClick={() => actions.deletePhase(phase.id)}
            >
              Delete
            </Button>
          )}
        </div>
      )}
    </fieldset>
  )
}
