/** The steps a person takes in the editor, each with its undo message. Shared by the diagram, the list, the panels and the keyboard. */
import { toast } from "sonner"
import { ANY, newId, phaseOf, rulesFrom } from "@/model/flow"
import { plural } from "@/model/words"
import { useStore } from "@/state/store"
import * as edits from "./edits"
import { nameOf, numberOf } from "./useShown"

const store = () => useStore.getState()
const undoable = (text: string) =>
  toast(text, {
    duration: 10_000,
    action: { label: "Undo", onClick: () => store().undo() },
  })

export const actions = {
  addPhase() {
    const phase = edits.newPhase(store().draft)
    store().edit(`add ${phase.label}`, (f) => edits.addPhase(f, phase))
    store().select({ phase: phase.id }, "name")
  },
  addRule(from: string, to: string | null = null) {
    const rule = edits.newRule(from, to)
    store().edit("add a rule", (f) => edits.addRule(f, rule))
    store().select({ rule: rule.id }, "sensor")
  },
  /** "Nothing leads to Resting": a rule from the start phase, as a first guess. */
  leadTo(id: string) {
    actions.addRule(
      store().draft.initial === id ? ANY : store().draft.initial,
      id
    )
  },
  ownRules(id: string) {
    store().edit("only its own rules lead out", (f) =>
      edits.setPhase(f, id, { ownRules: true })
    )
  },
  duplicateRule(id: string) {
    const { draft, edit, select } = store()
    const rule = draft.rules.find((r) => r.id === id)!
    const copy = { ...rule, id: newId("r"), mark: undefined }
    edit("duplicate a rule", (f) =>
      edits.placeRule(edits.addRule(f, copy), copy.id, numberOf(f, id))
    )
    select({ rule: copy.id }, "sensor")
  },
  duplicatePhase(id: string) {
    const copy = newId("p")
    store().edit(`duplicate ${nameOf(store().draft, id)}`, (f) =>
      edits.duplicatePhase(f, id, copy)
    )
    store().select({ phase: copy }, "name")
  },
  deleteRule(id: string) {
    const { draft, edit, select } = store()
    const rule = draft.rules.find((r) => r.id === id)!
    const name = `rule ${numberOf(draft, id)} of ${nameOf(draft, rule.from)}`
    edit(`delete ${name}`, (f) => edits.deleteRule(f, id))
    select(rule.from === ANY ? null : { phase: rule.from })
    undoable(`Deleted ${name}.`)
  },
  deletePhase(id: string) {
    const { draft, edit, select } = store()
    if (draft.initial === id)
      return void toast(
        "The session starts here. Make another phase the start first."
      )
    const rules = draft.rules.filter((r) => r.from === id || r.to === id).length
    const name = nameOf(draft, id)
    edit(`delete ${name}`, (f) => edits.deletePhase(f, id))
    select(null)
    undoable(`Deleted ${name}${rules ? ` and ${plural(rules, "rule")}` : ""}.`)
  },
  makeEnding(id: string) {
    const rules = rulesFrom(store().draft, id).length
    store().edit("make it an ending", (f) => edits.makeEnding(f, id))
    undoable(
      `Now an ending. ${rules ? `${plural(rules, "rule")} and its` : "Its"} settings were removed.`
    )
  },
  shiftRule(id: string, by: 1 | -1) {
    store().edit(by < 0 ? "check a rule earlier" : "check a rule later", (f) =>
      edits.placeRule(f, id, numberOf(f, id) - 1 + by)
    )
  },
  remove() {
    const { selection } = store()
    if (!selection) return
    if ("phase" in selection) actions.deletePhase(selection.phase)
    else actions.deleteRule(selection.rule)
  },
  duplicate() {
    const { selection } = store()
    if (!selection) return
    if ("phase" in selection) actions.duplicatePhase(selection.phase)
    else actions.duplicateRule(selection.rule)
  },
  /** Arrow keys: down a card and its rules, right along a rule to its target, left back to where it comes from. */
  walk(key: string) {
    const { draft, selection, select, session } = store()
    const order = [ANY, ...draft.phases.map((p) => p.id)].flatMap((id) => [
      ...(id === ANY ? [] : [{ phase: id }]),
      ...rulesFrom(draft, id).map((r) => ({ rule: r.id })),
    ])
    const same = (a: object, b: object) =>
      JSON.stringify(a) === JSON.stringify(b)
    const here = selection ? order.findIndex((o) => same(o, selection)) : -1
    if (here < 0)
      return focusItem({
        phase: phaseOf(draft, session.phase) ? session.phase : draft.initial,
      })
    if (key === "ArrowDown")
      return focusItem(order[Math.min(order.length - 1, here + 1)])
    if (key === "ArrowUp") return focusItem(order[Math.max(0, here - 1)])
    const rule =
      "rule" in selection!
        ? draft.rules.find((r) => r.id === selection.rule)!
        : null
    const phase = rule ? null : (selection as { phase: string }).phase
    const next =
      key === "ArrowRight"
        ? (rule ?? rulesFrom(draft, phase!)[0])?.to
        : rule
          ? rule.from
          : draft.rules.find((r) => r.to === phase && r.from !== ANY)?.from
    if (next && next !== ANY) focusItem({ phase: next })
    function focusItem(item: { phase: string } | { rule: string }) {
      select(item)
      requestAnimationFrame(() =>
        document
          .querySelector<HTMLElement>(
            `[data-item="${"phase" in item ? item.phase : item.rule}"]`
          )
          ?.focus({ preventScroll: false })
      )
    }
  },
}
