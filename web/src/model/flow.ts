/** The bot's routine as data. Mirrors src/flow.py, with the "needs bot work" parts as if finished. */

export const ANY = "*"

export type NumberSensor =
  | "soul"
  | "mana"
  | "capacity"
  | "blanks"
  | "finished_runes"
  | "session_minutes"
  | "phase_minutes"
  | "minutes_since_rune"
export type FlagSensor =
  "boots_worn" | "boots_out" | "restocked" | "restock_failed"
export type SensorId = NumberSensor | FlagSensor
export type Op = "<" | ">=" | "unreadable" | "is"

export interface Condition {
  sensor: SensorId
  op: Op
  value: number | boolean | null
  forSeconds?: number | null
}

/** What a usual part of the flow is for, so quick choices find it after renames and moves. */
export type Mark =
  | "start"
  | "low_soul"
  | "restocking"
  | "no_blanks"
  | "winding_down"
  | "end"
  | "rest"
  | "recover"
  | "out_of_blanks"
  | "restocked"
  | "restock_failed"
  | "blanks_back"
  | "look_again"
  | "boots_out"
  | "session_end"
  | "wound_down"
  | "wound_down_unreadable"
  | "blanks_end"
  | "blanks_end_unreadable"

export interface Rule {
  id: string
  from: string
  to: string | null
  when: Condition[]
  off?: boolean
  mark?: Mark
}

export type SpellId = string
export interface Spell {
  id: SpellId
  name: string
  hotkey: string
  /** Cast whenever this much mana is there... */
  mana: number | null
  /** ...or, without a mana value, every so many seconds. */
  every: number | null
  /** Soul one cast uses. 0: the spell needs none, so soul need not be read for it. */
  soul: number
  makesRune: boolean
}
export const castWords = (s: Spell) =>
  s.mana
    ? `at ${s.mana.toLocaleString("en-US")} mana`
    : s.every
      ? `every ${s.every} s`
      : "mana not set"

export type Ring = "with_runes" | "on" | "off" | "alone"
export type Activity = "food" | "dance" | "chat"

/**
 * What a phase is made of. What it has no block for does not happen in it: nothing is cast,
 * the ring and the boots are left alone, nothing is eaten. The same kinds as BLOCKS in src/routine.py.
 */
export type BlockKind = "restock" | "cast" | "ring" | "boots" | Activity | "end"
export interface Block {
  kind: BlockKind
  /** cast: which spell. null: not chosen yet. */
  spell?: SpellId | null
  /** ring, boots: how to keep them. */
  keep?: Exclude<Ring, "alone">
  /** end: what follows the logout. */
  bed?: boolean
  sleep?: boolean
}
export interface Phase {
  id: string
  label: string
  mark?: Mark
  /** In the order of BLOCKS, which is also who goes first. */
  blocks: Block[]
  minStay?: number | null
}

interface BlockInfo {
  kind: BlockKind
  label: string
  /** What it does, for the menu that adds it. */
  about: string
  fresh: Block
}
/** Every block there is, the first one goes first. */
export const BLOCKS: BlockInfo[] = [
  {
    kind: "restock",
    label: "Restock runes",
    about: "Fetches blank runes, then leaves by a rule",
    fresh: { kind: "restock" },
  },
  {
    kind: "cast",
    label: "Cast",
    about: "One spell, at its mana or on a timer",
    fresh: { kind: "cast", spell: null },
  },
  {
    kind: "ring",
    label: "Ring",
    about: "Keeps it on, or takes it off",
    fresh: { kind: "ring", keep: "with_runes" },
  },
  {
    kind: "boots",
    label: "Soft boots",
    about: "Keeps them on, or takes them off",
    fresh: { kind: "boots", keep: "on" },
  },
  {
    kind: "food",
    label: "Food",
    about: "Eats every so often",
    fresh: { kind: "food" },
  },
  {
    kind: "dance",
    label: "Turns",
    about: "Turns around now and then",
    fresh: { kind: "dance" },
  },
  {
    kind: "chat",
    label: "Text",
    about: "Says something now and then",
    fresh: { kind: "chat" },
  },
  {
    kind: "end",
    label: "End the session",
    about: "Logs out. Nothing else runs here",
    fresh: { kind: "end" },
  },
]
export const blockInfo = (kind: BlockKind) =>
  BLOCKS.find((b) => b.kind === kind)!

export const blockOf = (p: Phase | undefined, kind: BlockKind) =>
  p?.blocks.find((b) => b.kind === kind)
export const has = (p: Phase | undefined, kind: BlockKind) => !!blockOf(p, kind)
export const isEnd = (p: Phase | undefined) => has(p, "end")
export const spellOf = (p: Phase | undefined): SpellId | null =>
  blockOf(p, "cast")?.spell ?? null
export const ringOf = (p: Phase | undefined): Ring =>
  blockOf(p, "ring")?.keep ?? "alone"
export const bootsOf = (p: Phase | undefined) =>
  (blockOf(p, "boots")?.keep ?? "alone") as "on" | "off" | "alone"

/** The phase with this block, instead of the one of its kind if there is one. */
export const withBlock = (p: Phase, block: Block): Phase => ({
  ...p,
  blocks: BLOCKS.flatMap(({ kind }) =>
    kind === block.kind ? [block] : (blockOf(p, kind) ?? [])
  ),
})
export const withoutBlock = (p: Phase, kind: BlockKind): Phase => ({
  ...p,
  blocks: p.blocks.filter((b) => b.kind !== kind),
})

export interface Flow {
  initial: string
  phases: Phase[]
  rules: Rule[]
}

export const PAUSABLE: { id: Activity; label: string }[] = [
  { id: "food", label: "Food" },
  { id: "dance", label: "Turns" },
  { id: "chat", label: "Text" },
]
export const activityLabel = (id: Activity) =>
  PAUSABLE.find((a) => a.id === id)!.label

interface SensorInfo {
  label: string
  group: string
  kind: "number" | "flag"
  readable?: boolean
  negative?: string
  /** The activity that looks at it: without that one nobody knows. */
  needs?: "restock" | "boots"
}
/** The same list as src/sensors.py; tests/shared/sensors.json keeps the two alike. */
export const SENSORS: Record<SensorId, SensorInfo> = {
  soul: { label: "soul", group: "Readings", kind: "number", readable: true },
  mana: { label: "mana", group: "Readings", kind: "number", readable: true },
  capacity: {
    label: "free capacity",
    group: "Readings",
    kind: "number",
    readable: true,
    needs: "restock",
  },
  blanks: {
    label: "blank runes",
    group: "Readings",
    kind: "number",
    readable: true,
    needs: "restock",
  },
  finished_runes: {
    label: "finished runes",
    group: "Readings",
    kind: "number",
    readable: true,
    needs: "restock",
  },
  session_minutes: { label: "session minutes", group: "Time", kind: "number" },
  phase_minutes: {
    label: "minutes in this phase",
    group: "Time",
    kind: "number",
  },
  minutes_since_rune: {
    label: "minutes since a rune",
    group: "Time",
    kind: "number",
  },
  boots_worn: {
    label: "boots worn out",
    group: "Boots",
    kind: "flag",
    negative: "boots not worn out",
    needs: "boots",
  },
  boots_out: {
    label: "out of soft boots",
    group: "Boots",
    kind: "flag",
    negative: "soft boots left",
    needs: "boots",
  },
  restocked: {
    label: "restocked",
    group: "Restocking",
    kind: "flag",
    negative: "not restocked yet",
  },
  restock_failed: {
    label: "restocking failed",
    group: "Restocking",
    kind: "flag",
    negative: "restocking has not failed",
  },
}
export const SENSOR_IDS = Object.keys(SENSORS) as SensorId[]

export const lasting = (s?: number | null) =>
  !s ? "" : s >= 60 && s % 60 === 0 ? ` for ${s / 60} min` : ` for ${s} s`

const shown = (v: Condition["value"]) =>
  v === null || v === undefined ? "…" : v.toLocaleString("en-US")

export function describeCondition(c: Condition): string {
  const s = SENSORS[c.sensor]
  if (c.op === "unreadable")
    return `${s.label} can't be read${lasting(c.forSeconds)}`
  if (c.op === "is")
    return (c.value ? s.label : s.negative!) + lasting(c.forSeconds)
  return `${s.label} ${c.op === "<" ? "below" : "at least"} ${shown(c.value)}${lasting(c.forSeconds)}`
}
export const describeRule = (r: Rule) =>
  r.when.map(describeCondition).join(" and ") || "no condition yet"

export const phaseOf = (flow: Flow, id: string | null) =>
  flow.phases.find((p) => p.id === id)
export const rulesFrom = (flow: Flow, from: string) =>
  flow.rules.filter((r) => r.from === from)
/** In the order the bot checks them. */
export const exitsOf = (flow: Flow, id: string) =>
  isEnd(phaseOf(flow, id))
    ? []
    : [...rulesFrom(flow, ANY), ...rulesFrom(flow, id)].filter(
        (r) => r.to !== id
      )

// --- activities that are off -------------------------------------------------

export interface Switches {
  restock: boolean
  boots: boolean
  cast: boolean
}

/** Why a rule cannot happen right now because of a switch, or null. */
export function skippedBecause(
  flow: Flow,
  rule: Rule,
  on: Switches
): string | null {
  const needs = (activity: SensorInfo["needs"]) =>
    rule.when.some((c) => SENSORS[c.sensor].needs === activity)
  if (
    !on.restock &&
    (needs("restock") || has(phaseOf(flow, rule.to), "restock"))
  )
    return "Restocking is off"
  if (!on.boots && needs("boots")) return "Soft boots is off"
  if (!on.cast && (rule.mark === "rest" || rule.mark === "out_of_blanks"))
    return "Casting is off"
  return null
}

/** Phases that only skipped or switched-off rules lead to. */
export function unusedPhases(flow: Flow, on: Switches): Set<string> {
  const reached = reach(flow, (r) => !r.off && !skippedBecause(flow, r, on))
  const possible = reach(flow, () => true)
  return new Set(
    flow.phases
      .filter((p) => !reached.has(p.id) && (possible.has(p.id) || p.mark))
      .map((p) => p.id)
  )
}

function reach(flow: Flow, use: (r: Rule) => boolean): Set<string> {
  const found = new Set<string>()
  const waiting = [flow.initial]
  while (waiting.length) {
    const id = waiting.pop()!
    if (found.has(id) || !phaseOf(flow, id)) continue
    found.add(id)
    waiting.push(
      ...exitsOf(flow, id)
        .filter(use)
        .flatMap((r) => (r.to ? [r.to] : []))
    )
  }
  return found
}

// --- problems ------------------------------------------------------------------

export interface Problem {
  text: string
  phase?: string
  rule?: string
  condition?: number
  field?: "name" | "target" | "conditions" | "value" | "spell"
  fix?: "add_rule_to" | "add_condition"
}

export const ruleName = (flow: Flow, rule: Rule) =>
  `${rule.from === ANY ? "Any phase" : phaseOf(flow, rule.from)?.label || "Unnamed phase"}, rule ${rulesFrom(flow, rule.from).indexOf(rule) + 1}`

export const spellProblem = (s: Spell): string | null =>
  !s.hotkey
    ? "it has no hotkey"
    : !s.mana && !s.every
      ? "say when to cast it"
      : null

export function problemsOf(flow: Flow, spells: Spell[]): Problem[] {
  const found: Problem[] = []
  const names = new Map<string, number>()
  for (const p of flow.phases) {
    const name = p.label.trim()
    if (!name)
      found.push({ text: "A phase has no name.", phase: p.id, field: "name" })
    else names.set(name, (names.get(name) ?? 0) + 1)
    const spell = spells.find((s) => s.id === spellOf(p))
    // Undoing a change to the flow can bring back a phase whose spell was deleted since.
    if (has(p, "cast") && !spell)
      found.push({
        text: spellOf(p)
          ? `${name || "A phase"} casts a spell that was deleted.`
          : `${name || "A phase"}: choose the spell to cast.`,
        phase: p.id,
        field: "spell",
      })
    const missing = spell && spellProblem(spell)
    if (missing)
      found.push({
        text: `${name || "A phase"} casts ${spell.name || "a spell without a name"}: ${missing}.`,
        phase: p.id,
        field: "spell",
      })
  }
  for (const [name, count] of names)
    if (count > 1)
      found.push({
        text: `${count === 2 ? "Two" : count} phases are called ${name}.`,
        phase: flow.phases.findLast((p) => p.label.trim() === name)!.id,
        field: "name",
      })
  for (const r of flow.rules) {
    const name = ruleName(flow, r)
    if (!r.to)
      found.push({
        text: `${name} leads nowhere yet.`,
        rule: r.id,
        field: "target",
      })
    else if (r.to === r.from)
      found.push({
        text: `${name} leads back to its own phase.`,
        rule: r.id,
        field: "target",
      })
    if (!r.when.length)
      found.push({
        text: `${name} has no condition.`,
        rule: r.id,
        field: "conditions",
        fix: "add_condition",
      })
    r.when.forEach((c, i) => {
      if ((c.op === "<" || c.op === ">=") && c.value === null)
        found.push({
          text: `${name}: enter a number for ${SENSORS[c.sensor].label}.`,
          rule: r.id,
          condition: i,
          field: "value",
        })
    })
  }
  const reached = reach(flow, () => true)
  // The usual phases may be unused: a quick choice can lead past them, and back later.
  for (const p of flow.phases)
    if (!reached.has(p.id) && !p.mark)
      found.push({
        text: `Nothing leads to ${p.label || "the unnamed phase"}.`,
        phase: p.id,
        fix: "add_rule_to",
      })
  if (found.length) return found
  flow.phases.forEach((a, i) =>
    flow.phases.slice(i + 1).forEach((b) => {
      const there = exitsOf(flow, a.id).filter((r) => r.to === b.id && !r.off)
      const back = exitsOf(flow, b.id).filter((r) => r.to === a.id && !r.off)
      for (const x of there)
        for (const y of back) {
          const clash = bothHold(x.when, y.when)
          if (clash) {
            found.push({
              text: `${a.label} and ${b.label} would switch back and forth: both rules hold when ${clash}.`,
              rule: x.id,
            })
            return
          }
        }
    })
  )
  return found
}

function bothHold(a: Condition[], b: Condition[]): string | null {
  const all = [...a, ...b]
  const sensors = new Set(all.map((c) => c.sensor))
  if (
    sensors.size !== 1 ||
    sensors.has("phase_minutes") ||
    sensors.has("minutes_since_rune")
  )
    return null
  const label = SENSORS[all[0].sensor].label
  if (all.some((c) => c.op === "unreadable"))
    return all.every((c) => c.op === "unreadable")
      ? `${label} can't be read`
      : null
  if (all.some((c) => c.op === "is"))
    return new Set(all.map((c) => c.value)).size === 1
      ? describeCondition(all[0])
      : null
  const low = Math.max(
    0,
    ...all.filter((c) => c.op === ">=").map((c) => c.value as number)
  )
  const high = Math.min(
    Infinity,
    ...all.filter((c) => c.op === "<").map((c) => c.value as number)
  )
  if (low >= high) return null
  return high === Infinity
    ? `${label} is ${low} or more`
    : low === 0
      ? `${label} is below ${high}`
      : `${label} is between ${low} and ${high}`
}

// --- hints: worth knowing, never blocking ------------------------------------------

export function hintsOf(
  flow: Flow,
  on: Switches
): { text: string; phase?: string }[] {
  const hints: { text: string; phase?: string }[] = []
  for (const p of flow.phases) {
    if (!isEnd(p) && !rulesFrom(flow, p.id).length)
      hints.push({
        text: `No rule of its own leads out of ${p.label}.`,
        phase: p.id,
      })
    if (
      has(p, "restock") &&
      !["restocked", "restock_failed"].every((s) =>
        rulesFrom(flow, p.id).some((r) => r.when.some((c) => c.sensor === s))
      )
    )
      hints.push({
        text: `${p.label} needs a rule for "restocked" and one for "restocking failed", or the bot stays there.`,
        phase: p.id,
      })
  }
  if (!flow.phases.some((p) => isEnd(p)))
    hints.push({ text: "This flow never ends by itself." })
  const unused = unusedPhases(flow, on)
  if (unused.size)
    hints.push({
      text: `Not used right now: ${flow.phases
        .filter((p) => unused.has(p.id))
        .map((p) => p.label)
        .join(", ")}.`,
    })
  return hints
}

// --- what changed between two flows, in words ------------------------------------------

const RING_WORDS: Record<Ring, string> = {
  with_runes: "on while making runes",
  on: "always on",
  off: "off",
  alone: "left alone",
}
export const ringWords = (r: Ring) => RING_WORDS[r]
/** A block as part of a sentence about its phase. */
export function blockWords(b: Block, spells: Spell[]): string {
  if (b.kind === "cast")
    return `casts ${spells.find((s) => s.id === b.spell)?.name ?? "a spell that is not chosen yet"}`
  if (b.kind === "ring") return `ring ${RING_WORDS[b.keep!]}`
  if (b.kind === "boots") return `soft boots ${b.keep}`
  if (b.kind === "restock") return "restocks runes"
  if (b.kind === "end")
    return `ends the session${b.bed ? ", trains in bed" : ""}${b.sleep ? ", puts the Mac to sleep" : ""}`
  return { food: "eats", dance: "turns around", chat: "says something" }[b.kind]
}
const GONE: Record<BlockKind, string> = {
  restock: "restocks",
  cast: "casts",
  ring: "minds the ring",
  boots: "minds the soft boots",
  food: "eats",
  dance: "turns around",
  chat: "says something",
  end: "ends the session",
}
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export interface Difference {
  text: string
  phase?: string
  rule?: string
  kind: "new" | "edited" | "removed"
}

export function differences(
  before: Flow,
  after: Flow,
  spells: Spell[]
): Difference[] {
  const out: Difference[] = []
  for (const p of after.phases) {
    const old = phaseOf(before, p.id)
    if (!old) {
      out.push({
        text: `New phase ${p.label || "without a name"}`,
        phase: p.id,
        kind: "new",
      })
      continue
    }
    const changes: string[] = []
    if (old.label !== p.label) changes.push(`renamed from ${old.label}`)
    for (const { kind } of BLOCKS) {
      const [was, is] = [blockOf(old, kind), blockOf(p, kind)]
      if (same(was, is)) continue
      changes.push(is ? blockWords(is, spells) : `no longer ${GONE[kind]}`)
    }
    if ((old.minStay ?? 0) !== (p.minStay ?? 0))
      changes.push(`stays at least ${p.minStay ?? 0} s`)
    if (changes.length)
      out.push({
        text: `${p.label}: ${changes.join(", ")}`,
        phase: p.id,
        kind: "edited",
      })
  }
  for (const p of before.phases)
    if (!phaseOf(after, p.id))
      out.push({
        text: `Phase ${p.label} removed`,
        phase: p.id,
        kind: "removed",
      })
  for (const r of after.rules) {
    const old = before.rules.find((o) => o.id === r.id)
    const target = phaseOf(after, r.to)?.label ?? "nowhere"
    if (!old)
      out.push({
        text: `New: ${ruleName(after, r)}, ${describeRule(r)} → ${target}`,
        rule: r.id,
        kind: "new",
      })
    else if (
      !same(
        [old.when, old.to, old.from, !!old.off],
        [r.when, r.to, r.from, !!r.off]
      )
    )
      out.push({
        text: `${ruleName(after, r)}: ${r.off ? "switched off" : `${describeRule(r)} → ${target}`}`,
        rule: r.id,
        kind: "edited",
      })
  }
  for (const r of before.rules)
    if (
      !after.rules.some((a) => a.id === r.id) &&
      phaseOf(after, r.from === ANY ? after.initial : r.from)
    )
      out.push({
        text: `Removed: ${ruleName(before, r)}, ${describeRule(r)}`,
        rule: r.id,
        kind: "removed",
      })
  for (const from of [ANY, ...after.phases.map((p) => p.id)]) {
    const ids = (f: Flow, other: Flow) =>
      rulesFrom(f, from)
        .map((r) => r.id)
        .filter((id) => other.rules.some((o) => o.id === id && o.from === from))
    if (!same(ids(before, after), ids(after, before)))
      out.push({
        text: `${from === ANY ? "Any phase" : phaseOf(after, from)!.label}: rules in another order`,
        phase: from,
        kind: "edited",
      })
  }
  if (before.initial !== after.initial)
    out.push({
      text: `The session starts in ${phaseOf(after, after.initial)?.label}`,
      phase: after.initial,
      kind: "edited",
    })
  return out
}

export const newId = (prefix: string) =>
  `${prefix}_${Math.random().toString(36).slice(2, 8)}`
