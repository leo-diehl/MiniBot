import { type ReactNode, useState } from "react"
import { ArrowLeft, ChevronRight, GripVertical, Plus, X } from "lucide-react"
import { DndContext, closestCenter } from "@dnd-kit/core"
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { useMedia } from "@/lib/useMedia"
import {
  type Activity,
  type Flow,
  type Spell,
  PAUSABLE,
  castWords,
  isEnd,
  newId,
  blockOf,
  has,
  spellOf,
  type Block,
  OWN_KINDS,
  type Own,
  phasesWith,
} from "@/model/flow"
import { areasOf, usedBy } from "@/model/screen"
import { type Food, type Range, type Setup } from "@/model/setup"
import { plural } from "@/model/words"
import { MessageList } from "@/parts/Conversation"
import { Field, LinkButton, ROLE_TEXT, Section } from "@/parts/basics"
import { HotkeyField } from "@/parts/HotkeyField"
import { NumberField } from "@/parts/NumberField"
import {
  BlankChoices,
  BootsChoices,
  EndChoices,
  OutChoices,
  SoulChoices,
  TalkChoices,
} from "@/parts/QuickChoices"
import { OwnForm } from "@/parts/OwnForm"
import { SpellForm } from "@/parts/SpellForm"
import { inEvery } from "@/flow/edits"
import { neededBags, refusedLines, seenIn } from "@/state/seen"
import { useStore } from "@/state/store"
import {
  type ActivityId,
  type ActivityLine,
  useActivities,
} from "@/state/useActivities"

export function ActivitiesPage() {
  const rows = useActivities()
  const { sub, open } = useStore()
  const narrow = useMedia("(max-width: 759px)")
  const chosen =
    rows.find((r) => r.id === sub) ?? (narrow ? undefined : rows[2])
  const groups = [...new Set(rows.map((r) => r.group))]
  const list = (
    <div className="space-y-4 p-4 max-[760px]:p-3">
      {groups.map((g) => (
        <section key={g} aria-label={g}>
          <h2 className="mb-1 px-2 text-xs text-muted-foreground">{g}</h2>
          <ul>
            {rows
              .filter((r) => r.group === g)
              .map((r) => (
                <li
                  key={r.id}
                  className={cn(
                    "flex items-center rounded-sm pr-2 hover:bg-card",
                    chosen?.id === r.id && "bg-muted hover:bg-muted"
                  )}
                >
                  <button
                    type="button"
                    aria-current={chosen?.id === r.id || undefined}
                    onClick={() => open("activities", r.id)}
                    className="min-h-12 min-w-0 flex-1 px-2 py-1 text-left"
                  >
                    <span className="block font-medium">{r.label}</span>
                    <span
                      className={cn(
                        "block truncate text-xs",
                        r.role === "needs"
                          ? "text-needs"
                          : "text-muted-foreground"
                      )}
                    >
                      {r.status}
                    </span>
                  </button>
                  {r.key || r.own ? (
                    <RowSwitch row={r} />
                  ) : (
                    <ChevronRight className="size-4 text-faint" aria-hidden />
                  )}
                </li>
              ))}
          </ul>
        </section>
      ))}
      <AddOwn first={!rows.some((r) => r.own)} />
    </div>
  )
  if (narrow)
    return chosen ? (
      <div className="p-3">
        <Button
          size="sm"
          variant="ghost"
          className="mb-2 -ml-2"
          onClick={() => open("activities", null)}
        >
          <ArrowLeft /> Activities
        </Button>
        <Detail row={chosen} key={chosen.id} />
      </div>
    ) : (
      list
    )
  return (
    <div className="flex h-full">
      <div className="w-[320px] shrink-0 overflow-auto border-r border-border min-[1200px]:w-[380px]">
        {list}
      </div>
      <div className="min-w-0 flex-1 overflow-auto p-6">
        <div className="max-w-2xl">
          {chosen && <Detail row={chosen} key={chosen.id} />}
        </div>
      </div>
    </div>
  )
}

function RowSwitch({ row }: { row: ActivityLine }) {
  const { on, setSwitch, setOwn } = useStore()
  const { own } = row
  return own ? (
    <Switch
      aria-label={row.label}
      checked={!own.off}
      onCheckedChange={(v) => setOwn(own.id, { off: v ? undefined : true })}
    />
  ) : (
    <Switch
      aria-label={row.label}
      checked={on[row.key!]}
      onCheckedChange={(v) => setSwitch(row.key!, v)}
    />
  )
}

/** Potions, amulets: what a hotkey can do. */
function AddOwn({ first }: { first: boolean }) {
  const { addOwn, open } = useStore()
  return (
    <section aria-label="Add your own" className="px-2">
      {first && (
        <p className="mb-2 text-xs text-muted-foreground">
          Make a block for a potion, an amulet, any other hotkey or a
          notification to your phone, and add it to your phases.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {OWN_KINDS.map((k) => (
          <Button
            key={k.kind}
            size="sm"
            variant="outline"
            onClick={() => open("activities", `own:${addOwn(k.kind)}`)}
          >
            <Plus /> {k.short}
          </Button>
        ))}
      </div>
    </section>
  )
}

function OwnDetail({ own }: { own: Own }) {
  const { draft, go, deleteOwn, edit, open } = useStore()
  const used = phasesWith(draft, own)
  const block: Block = {
    kind: own.kind,
    own: own.id,
    ...(own.kind === "slot" && { keep: "on" }),
  }
  return (
    <>
      <OwnForm own={own} />
      <Section title="In your flow">
        {used.length ? (
          <p className="text-muted-foreground">
            In{" "}
            {used.map((p, i) => (
              <span key={p.id}>
                {i > 0 && ", "}
                <LinkButton onClick={() => go("flow", { phase: p.id })}>
                  {p.label}
                </LinkButton>
                {blockOf(p, own.kind, own.id)?.keep === "off" && " (off)"}
              </span>
            ))}
            . Remove it there before you delete it.
          </p>
        ) : (
          <p className="text-muted-foreground">
            No phase uses it yet. Add it to a phase on the Flow page, or here to
            all of them.
          </p>
        )}
        <div className="mt-3 flex gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              edit(`${own.name} in every phase`, (f) => inEvery(f, block))
            }
          >
            Add to every phase
          </Button>
          {!used.length && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                deleteOwn(own.id)
                open("activities", null)
              }}
            >
              Delete
            </Button>
          )}
        </div>
      </Section>
    </>
  )
}

function Detail({ row }: { row: ActivityLine }) {
  const { bot, session, tryNow } = useStore()
  const Content = row.own ? null : DETAILS[row.id as BuiltIn]
  // It tries again by itself, but not at once.
  const paused =
    (row.id === "ring" || row.id === "cast") &&
    session.mode === "running" &&
    bot?.activities?.[row.id].fine === false
  return (
    <div>
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-lg font-semibold">{row.label}</h1>
        {(row.key || row.own) && <RowSwitch row={row} />}
      </div>
      <p className={cn("mt-0.5", ROLE_TEXT[row.role])}>
        {row.status.charAt(0).toUpperCase() + row.status.slice(1)}
      </p>
      {paused && (
        <Button size="sm" variant="outline" className="mt-2" onClick={tryNow}>
          Try now
        </Button>
      )}
      <div className="mt-5 space-y-7">
        {row.own && <OwnDetail own={row.own} />}
        {Content && (
          <>
            <Content />
            <Needs id={row.id} />
            <InFlow id={row.id} />
          </>
        )}
      </div>
    </div>
  )
}

const Text = ({ children }: { children: ReactNode }) => (
  <p className="max-w-prose text-pretty text-muted-foreground">{children}</p>
)

type BuiltIn = Exclude<ActivityId, `own:${string}`>
const DETAILS: Record<BuiltIn, () => ReactNode> = {
  relog: () => (
    <div className="space-y-3">
      <Text>
        Logs out at 09:55 and back in at 10:15 for the server save, Berlin time.
        After any other disconnect it logs back in after 30 s and keeps trying.
        If that doesn't work for 5 min, it restarts Tibia through its launcher,
        which installs an update first; at most 3 times. Never while you are in
        the game. The password stays in the macOS Keychain. MiniBot never asks
        for it.
      </Text>
      <OutChoices />
    </div>
  ),
  listen: Listening,
  always: () => (
    <dl className="space-y-3">
      {[
        ["Focus", "Keys are only sent while Tibia is in front."],
        [
          "Chat draft",
          "If you have half-typed text in the chat, anything that could send it waits.",
        ],
        [
          "Pop-ups",
          "A pop-up that blocks the keys is closed with Escape when you are not using the Mac.",
        ],
      ].map(([name, about]) => (
        <div key={name}>
          <dt className="font-medium">{name}</dt>
          <dd className="text-muted-foreground">{about}</dd>
        </div>
      ))}
    </dl>
  ),
  cast: Spells,
  restock: () => (
    <Text>
      Puts finished runes in the deposit and takes blank runes from the supply,
      as many as you can carry. It uses the mouse in Tibia for about a minute.
    </Text>
  ),
  food: Foods,
  ring: RingSettings,
  boots: BootsSettings,
  dance: () => <Every id="dance" unit="min" label="Turn every" />,
  chat: Messages,
  end: () => null,
}

function Every({
  id,
  unit,
  label,
}: {
  id: keyof Setup["every"]
  unit: string
  label: string
}) {
  const { setup, setSetup } = useStore()
  const range = setup.every[id]
  const save = (change: Partial<Range>) => {
    const next = { ...range, ...change }
    if (next.to !== null && next.to < next.from) next.to = null
    setSetup({ every: { ...setup.every, [id]: next } })
  }
  return (
    <Field
      label={label}
      help={
        range.to
          ? "A random time in between, so it looks less regular."
          : "Add a longest time to make it less regular."
      }
    >
      <span className="flex items-center gap-2">
        <NumberField
          label={`${label}, at least`}
          value={range.from}
          onSave={(v) => save({ from: v! })}
        />
        <span className="text-muted-foreground">to</span>
        <NumberField
          label={`${label}, at most`}
          unit={unit}
          optional
          min={range.from}
          value={range.to}
          onSave={(to) => save({ to })}
        />
      </span>
    </Field>
  )
}

// --- casting -------------------------------------------------------------------

const phasesCasting = (flow: Flow, s: Spell) =>
  flow.phases.filter((p) => spellOf(p) === s.id)

function Spells() {
  const { spells, draft, addSpell, deleteSpell } = useStore()
  const [open, setOpen] = useState<string | null>(null)
  return (
    <Section
      title="Spells"
      aside={
        <Button size="sm" variant="outline" onClick={() => setOpen(addSpell())}>
          <Plus /> Add spell
        </Button>
      }
    >
      <ul className="border-y border-border">
        {spells.map((s) => {
          const used = phasesCasting(draft, s)
          const isOpen = open === s.id
          return (
            <li key={s.id} className="border-b border-border last:border-0">
              <button
                type="button"
                aria-expanded={isOpen}
                onClick={() => setOpen(isOpen ? null : s.id)}
                className="flex min-h-12 w-full items-center gap-3 py-1.5 text-left hover:bg-card"
              >
                <ChevronRight
                  className={cn(
                    "size-4 shrink-0 text-muted-foreground transition-transform",
                    isOpen && "rotate-90"
                  )}
                  aria-hidden
                />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">
                    {s.name || "No name"}
                  </span>
                  <span className="block text-xs text-muted-foreground">
                    {castWords(s)} ·{" "}
                    {s.soul ? `uses ${s.soul} soul` : "uses no soul"}
                    {s.makesRune && " · makes a rune"}
                  </span>
                </span>
                <span className="text-xs text-muted-foreground">
                  {used.length
                    ? `in ${plural(used.length, "phase")}`
                    : "not used"}
                </span>
                <kbd
                  className={cn(
                    "w-12 rounded-sm border py-0.5 text-center font-mono text-xs",
                    s.hotkey
                      ? "border-border"
                      : "border-needs/60 font-sans text-needs"
                  )}
                >
                  {s.hotkey || "no key"}
                </kbd>
              </button>
              {isOpen && (
                <div className="pb-4 pl-7">
                  <SpellForm spell={s} />
                  <div className="mt-2 flex items-center justify-between gap-3">
                    <span className="text-xs text-muted-foreground">
                      {used.length
                        ? `Cast in ${used.map((p) => p.label).join(", ")}. Choose another spell there before you delete this one.`
                        : "No phase casts it yet. Choose it in a phase on the Flow page."}
                    </span>
                    {!used.length && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => deleteSpell(s.id)}
                      >
                        Delete
                      </Button>
                    )}
                  </div>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      <p className="mt-2 text-xs text-muted-foreground">
        Each phase of your flow chooses one of these, or nothing. Changes take
        effect at once.
      </p>
    </Section>
  )
}

// --- food ------------------------------------------------------------------------

function Foods() {
  const { setup, setSetup } = useStore()
  const move = (from: number, to: number) =>
    to >= 0 &&
    to < setup.foods.length &&
    setSetup({ foods: arrayMove(setup.foods, from, to) })
  return (
    <>
      <Section
        title="Foods"
        aside={
          <span className="text-xs text-muted-foreground">
            the first one is eaten first
          </span>
        }
      >
        {setup.foods.length ? (
          <DndContext
            collisionDetection={closestCenter}
            onDragEnd={({ active, over }) =>
              over &&
              move(
                setup.foods.findIndex((f) => f.id === active.id),
                setup.foods.findIndex((f) => f.id === over.id)
              )
            }
          >
            <SortableContext
              items={setup.foods.map((f) => f.id)}
              strategy={verticalListSortingStrategy}
            >
              <ul className="border-y border-border">
                {setup.foods.map((f, i) => (
                  <FoodRow
                    key={f.id}
                    food={f}
                    onMove={(by) => move(i, i + by)}
                  />
                ))}
              </ul>
            </SortableContext>
          </DndContext>
        ) : (
          <Text>No food yet. Add the hotkey of what you eat.</Text>
        )}
        <Button
          size="sm"
          variant="outline"
          className="mt-3"
          onClick={() =>
            setSetup({
              foods: [...setup.foods, { id: newId("f"), hotkey: "", name: "" }],
            })
          }
        >
          <Plus /> Add food
        </Button>
      </Section>
      <div>
        <Every id="food" unit="s" label="Eat every" />
        <Field
          label="Skip foods that have run out"
          help="Reads the count on each food's button, so each needs an area on the Screen page."
        >
          <Switch
            aria-label="Skip foods that have run out"
            checked={setup.skipEmpty}
            onCheckedChange={(skipEmpty) => setSetup({ skipEmpty })}
          />
        </Field>
      </div>
    </>
  )
}

function FoodRow({
  food,
  onMove,
}: {
  food: Food
  onMove: (by: 1 | -1) => void
}) {
  const store = useStore()
  const { setup, setSetup } = store
  const left = store.bot ? store.bot.seen[`food_${food.id}`]?.value : food.left
  const set = (change: Partial<Food>) =>
    setSetup({
      foods: setup.foods.map((f) =>
        f.id === food.id ? { ...f, ...change } : f
      ),
    })
  const { setNodeRef, transform, transition, listeners, setActivatorNodeRef } =
    useSortable({ id: food.id })
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className="flex min-h-11 items-center gap-2 border-b border-border py-1.5 last:border-0"
    >
      <button
        type="button"
        ref={setActivatorNodeRef}
        {...listeners}
        aria-label={`Move ${food.name || "food"}: drag, or Option with the up and down arrows`}
        onKeyDown={(e) => {
          if (!e.altKey || !["ArrowUp", "ArrowDown"].includes(e.key)) return
          e.preventDefault()
          onMove(e.key === "ArrowUp" ? -1 : 1)
        }}
        className="flex h-7 w-5 cursor-grab! touch-none items-center text-faint hover:text-foreground"
      >
        <GripVertical className="size-3.5" aria-hidden />
      </button>
      <Input
        aria-label="Food name"
        placeholder="Name (optional)"
        value={food.name}
        onChange={(e) => set({ name: e.target.value })}
        className="h-7 min-w-0 flex-1 border-transparent bg-transparent hover:border-control focus-visible:bg-field max-[760px]:h-9"
      />
      {setup.skipEmpty && (
        <span className="text-xs text-muted-foreground">
          {left == null ? "no count" : `${left} left`}
        </span>
      )}
      <HotkeyField
        label={food.name || "a food"}
        value={food.hotkey}
        onSave={(hotkey) => set({ hotkey })}
      />
      <Button
        size="icon-sm"
        variant="ghost"
        aria-label={`Remove ${food.name || "food"}`}
        onClick={() =>
          setSetup({ foods: setup.foods.filter((f) => f.id !== food.id) })
        }
      >
        <X />
      </Button>
    </li>
  )
}

// --- listening ------------------------------------------------------------------

function Listening() {
  const { setup, setSetup, session } = useStore()
  const heard = session.heard ?? []
  return (
    <>
      <Text>
        Reads Local Chat and notices when somebody writes to you, nearby or
        privately. Spells and your own lines don't count. It reads on your Mac;
        nothing of it is sent anywhere. Keep Local Chat open in Tibia.
      </Text>
      <Section title="When someone writes to you">
        <TalkChoices />
      </Section>
      <Section title="Lately">
        {heard.length ? (
          <MessageList messages={heard} choose className="max-h-96" />
        ) : (
          <Text>Nobody wrote to you in this session.</Text>
        )}
      </Section>
      <Section title="Ignored names">
        <Textarea
          aria-label="Ignored names"
          placeholder="One on each line"
          value={setup.ignoreNames}
          onChange={(e) => setSetup({ ignoreNames: e.target.value })}
          className="min-h-20 border-control bg-field"
        />
      </Section>
    </>
  )
}

// --- ring and text -----------------------------------------------------------------

function RingSettings() {
  const { setup, setSetup } = useStore()
  return (
    <div>
      <Field label="Hotkey to put a ring on">
        <HotkeyField
          label="Ring, put on"
          combos
          value={setup.ringOn}
          onSave={(ringOn) => setSetup({ ringOn })}
        />
      </Field>
      <Field
        label="Hotkey to take it off (optional)"
        help={
          setup.ringOff
            ? undefined
            : "Without it the bot drags the ring to the backpack in phases with the ring off."
        }
      >
        <HotkeyField
          label="Ring, take off"
          combos
          optional
          value={setup.ringOff}
          onSave={(ringOff) => setSetup({ ringOff })}
        />
      </Field>
      <Field
        label="Stop replacing after"
        help="Saves rings when, for some reason, no rune is made."
      >
        <NumberField
          label="Stop replacing after minutes without a rune"
          unit="min without a rune"
          value={setup.ringStall}
          onSave={(v) => setSetup({ ringStall: v! })}
        />
      </Field>
    </div>
  )
}

function BootsSettings() {
  const { setup, setSetup } = useStore()
  return (
    <Field
      label="Put on a spare pair first"
      help="Looks for soft boots in the open bags before it counts you as out of boots."
    >
      <Switch
        aria-label="Put on a spare pair first"
        checked={setup.spareFirst}
        onCheckedChange={(spareFirst) => setSetup({ spareFirst })}
      />
    </Field>
  )
}

function Messages() {
  const store = useStore()
  const { setup, setSetup } = store
  const refused = refusedLines(store)
  return (
    <>
      <Every id="chat" unit="min" label="Write every" />
      <Section title="Messages, one per line">
        <Textarea
          aria-label="Messages, one per line"
          rows={6}
          value={setup.messages}
          onChange={(e) => setSetup({ messages: e.target.value })}
          aria-invalid={!!refused.length || undefined}
          className="border-control bg-field font-mono text-sm"
        />
        {refused.map((r) => (
          <p key={r.line} role="alert" className="mt-1 text-needs">
            Line {r.line}: {r.why}. It is left out.
          </p>
        ))}
        <p className="mt-1.5 text-xs text-muted-foreground">
          One of these is written at random.
        </p>
      </Section>
    </>
  )
}

// --- what it needs, and where the flow uses it ------------------------------------------

const AREAS_FOR: Partial<Record<ActivityId, string[]>> = {
  cast: ["mana", "soul"],
  restock: ["capacity"],
  ring: ["ring"],
  boots: ["boots"],
  end: ["bed"],
}

function Needs({ id }: { id: ActivityId }) {
  const s = useStore()
  const uses = {
    flow: s.draft,
    spells: s.spells,
    setup: s.setup,
    own: s.own,
    on: s.on,
  }
  const areas = areasOf(s.setup).filter((a) =>
    id === "food" ? a.food : AREAS_FOR[id]?.includes(a.id)
  )
  if (!areas.length) return null
  return (
    <Section title="On the screen">
      <ul className="border-y border-border">
        {areas.map((a) => {
          const users = usedBy(a, uses)
          const seen = seenIn(s, a)
          return (
            <li
              key={a.id}
              className="flex min-h-11 items-center gap-3 border-b border-border last:border-0"
            >
              <span className="w-36 shrink-0">{a.label}</span>
              <span
                className={cn(
                  "min-w-0 flex-1 truncate",
                  users.length && !seen.ok
                    ? "text-needs"
                    : "text-muted-foreground"
                )}
              >
                {users.length || s.areas[a.id] ? seen.text : "Not needed"}
              </span>
              <Button
                size="sm"
                variant="outline"
                onClick={() => s.open("screen", a.id)}
              >
                {s.areas[a.id] ? "Change" : "Select"}
              </Button>
            </li>
          )
        })}
        {id === "restock" && (
          <li className="flex min-h-11 items-center gap-3">
            <span className="w-36 shrink-0">Containers</span>
            <span className="min-w-0 flex-1 text-muted-foreground">
              {neededBags(s)
                ? `Still needed: ${neededBags(s)}`
                : "Work bag, deposit and supply chosen"}
            </span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => s.open("screen", "containers")}
            >
              Change
            </Button>
          </li>
        )}
      </ul>
    </Section>
  )
}

function InFlow({ id }: { id: ActivityId }) {
  const { inUse, go } = useStore()
  const phases = inUse.phases.filter((p) => !isEnd(p))
  const links = (list: { id: string; label: string }[]) =>
    list.map((p, i) => (
      <span key={p.id}>
        {i > 0 && ", "}
        <LinkButton onClick={() => go("flow", { phase: p.id })}>
          {p.label}
        </LinkButton>
      </span>
    ))
  const gear = id === "ring" || id === "boots" ? id : null
  const off = phases.filter((p) => gear && blockOf(p, gear)?.keep === "off")
  const alone = phases.filter((p) => gear && !has(p, gear))
  const paused = phases.filter((p) => !has(p, id as Activity))
  const choices =
    id === "cast" ? (
      <SoulChoices />
    ) : id === "restock" ? (
      <BlankChoices />
    ) : id === "boots" ? (
      <BootsChoices />
    ) : id === "end" ? (
      <EndChoices />
    ) : null
  const words = gear ? (
    off.length || alone.length ? (
      <>
        {off.length > 0 && <>Off in {links(off)}. </>}
        {alone.length > 0 && <>Left alone in {links(alone)}.</>}
      </>
    ) : (
      "On in every phase."
    )
  ) : PAUSABLE.some((a) => a.id === id) ? (
    paused.length ? (
      <>Not in {links(paused)}.</>
    ) : (
      "Runs in every phase."
    )
  ) : null
  if (!choices && !words) return null
  return (
    <Section title="In your flow">
      {words && <p className="text-muted-foreground">{words}</p>}
      {choices && <div className={cn(words && "mt-3")}>{choices}</div>}
    </Section>
  )
}
