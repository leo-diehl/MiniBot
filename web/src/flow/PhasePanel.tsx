import { useState } from "react"
import { ChevronRight, MoreHorizontal, Plus } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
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
  type Phase,
  rulesFrom,
  BLOCKS,
  type Block,
  blockInfo,
  blockOf,
  has,
  spellOf,
} from "@/model/flow"
import { Choice } from "@/parts/Choice"
import { LinkButton, Tip } from "@/parts/basics"
import { SpellForm } from "@/parts/SpellForm"
import { NumberField } from "@/parts/NumberField"
import { useStore } from "@/state/store"
import { actions } from "./actions"
import { inEvery, onlyIn, removeBlock, setBlock, setPhase } from "./edits"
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

/** One block: its name, what there is to choose, and a way to take it out. */
function BlockRow({ phase, block }: { phase: Phase; block: Block }) {
  const { on } = useShown()
  const { edit, focusField } = useStore()
  const [editing, setEditing] = useState(focusField === "spell")
  const { kind, label } = blockInfo(block.kind)
  const set = (next: Block) =>
    edit(`${label} of ${phase.label || "the phase"}`, (f) =>
      setBlock(f, phase.id, next)
    )
  const choice =
    kind === "ring" ? (
      <Choice
        label="Ring"
        className="w-full"
        value={block.keep!}
        onChange={(v) => set({ kind, keep: v as Block["keep"] })}
        options={[
          { value: "with_runes", label: "On while making runes" },
          { value: "on", label: "Always on" },
          { value: "off", label: "Off" },
        ]}
      />
    ) : kind === "boots" ? (
      <Choice
        label="Soft boots"
        className="w-full"
        value={block.keep!}
        onChange={(v) => set({ kind, keep: v as Block["keep"] })}
        options={[
          { value: "on", label: "On" },
          { value: "off", label: "Off, to save them" },
        ]}
      />
    ) : null
  const switched = kind === "end" ? true : on[kind === "cast" ? "cast" : kind]
  return (
    <section
      aria-label={label}
      className="group border-b border-border/60 py-1.5 last-of-type:border-0"
    >
      <div className="grid min-h-9 grid-cols-[6.5rem_minmax(0,1fr)_auto] items-center gap-2">
        <span className={cn(!choice && kind !== "cast" && "col-span-2")}>
          {label}
          {!switched && (
            <span className="block text-xs text-muted-foreground">
              off everywhere
            </span>
          )}
        </span>
        {kind === "cast" ? (
          <CastChoice
            block={block}
            onChange={(next, isNew) => {
              set(next)
              setEditing(isNew)
            }}
          />
        ) : (
          choice
        )}
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                size="icon-sm"
                variant="ghost"
                aria-label={`More for ${label}`}
                className="text-muted-foreground"
              />
            }
          >
            <MoreHorizontal />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-48">
            {kind !== "end" && kind !== "restock" && (
              <>
                <DropdownMenuItem
                  onClick={() =>
                    edit(`${label} in every phase`, (f) => inEvery(f, block))
                  }
                >
                  The same in every phase
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() =>
                    edit(`${label} only here`, (f) =>
                      onlyIn(f, phase.id, block)
                    )
                  }
                >
                  Only in this phase
                </DropdownMenuItem>
              </>
            )}
            <DropdownMenuItem
              onClick={() =>
                edit(`take ${label} out`, (f) => removeBlock(f, phase.id, kind))
              }
            >
              Remove
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      {kind === "cast" && (
        <CastDetails block={block} editing={editing} onEdit={setEditing} />
      )}
      {kind === "restock" && (
        <p className="pb-1 text-xs text-muted-foreground">
          Goes on until a rule for "restocked" or "restocking failed" leads out.
        </p>
      )}
      {kind === "end" && (
        <>
          <p className="text-xs text-muted-foreground">
            The session is over here, so nothing else runs. After the logout:
          </p>
          {(
            [
              ["bed", "Train in bed"],
              ["sleep", "Put the Mac to sleep"],
            ] as const
          ).map(([key, words]) => (
            <label
              key={key}
              className="flex min-h-9 items-center justify-between"
            >
              {words}
              <Switch
                checked={!!block[key]}
                onCheckedChange={(v) =>
                  edit(words, (f) =>
                    setPhase(f, phase.id, {
                      blocks: [{ ...block, [key]: v || undefined }],
                    })
                  )
                }
              />
            </label>
          ))}
        </>
      )}
    </section>
  )
}

function CastChoice({
  block,
  onChange,
}: {
  block: Block
  onChange: (b: Block, isNew: boolean) => void
}) {
  const { spells } = useShown()
  const addSpell = useStore((s) => s.addSpell)
  return (
    <Choice
      label="Spell"
      className="w-full"
      value={block.spell ?? null}
      placeholder="Choose a spell"
      options={[
        ...spells.map((s) => ({ value: s.id, label: s.name })),
        { value: "new", label: "New spell…" },
      ]}
      onChange={(v) => {
        const isNew = v === "new"
        onChange({ kind: "cast", spell: isNew ? addSpell() : v }, isNew)
      }}
    />
  )
}

function CastDetails({
  block,
  editing,
  onEdit,
}: {
  block: Block
  editing: boolean
  onEdit: (v: boolean) => void
}) {
  const { flow, spells } = useShown()
  const spell = spells.find((s) => s.id === block.spell)
  const usedIn = flow.phases.filter((p) => spellOf(p) === block.spell).length
  if (!spell) return null
  return (
    <div className="pb-1">
      <p className="text-xs text-muted-foreground">
        {spell.hotkey || "No hotkey"}, {castWords(spell)} ·{" "}
        {spell.soul ? `uses ${spell.soul} soul` : "uses no soul"} ·{" "}
        {spell.makesRune ? "makes a rune" : "makes no rune"}
      </p>
      <LinkButton
        aria-expanded={editing}
        className="mt-1.5"
        onClick={() => onEdit(!editing)}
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
    </div>
  )
}

/** The blocks this phase does not have yet. */
function AddBlock({ phase, start }: { phase: Phase; start: boolean }) {
  const edit = useStore((s) => s.edit)
  const missing = BLOCKS.filter(
    (b) => !has(phase, b.kind) && !(b.kind === "end" && start)
  )
  if (!missing.length) return null
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            size="sm"
            variant="ghost"
            className="mt-1.5 text-muted-foreground"
          />
        }
      >
        <Plus /> Add block
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-72">
        {missing.map((b) => (
          <DropdownMenuItem
            key={b.kind}
            className="flex-col items-start gap-0"
            onClick={() =>
              b.kind === "end"
                ? actions.makeEnding(phase.id)
                : edit(`add ${b.label}`, (f) => setBlock(f, phase.id, b.fresh))
            }
          >
            {b.label}
            <span className="text-xs text-muted-foreground">{b.about}</span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function PhasePanel({ phase }: { phase: Phase }) {
  const { flow, problems, readOnly } = useShown()
  const { edit, select, focusField } = useStore()
  const set = (label: string, change: Partial<Phase>, key?: string) =>
    edit(
      `${label} of ${phase.label || "the phase"}`,
      (f) => setPhase(f, phase.id, change),
      key
    )
  const start = flow.initial === phase.id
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
      </div>

      <Part title="What it does">
        {BLOCKS.map(({ kind }) => {
          const block = blockOf(phase, kind)
          return block && <BlockRow key={kind} phase={phase} block={block} />
        })}
        {!phase.blocks.length && (
          <p className="text-muted-foreground">
            Nothing. The bot only waits for a rule.
          </p>
        )}
        {!isEnd(phase) && !readOnly && <AddBlock phase={phase} start={start} />}
      </Part>
      {!isEnd(phase) && (
        <>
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
