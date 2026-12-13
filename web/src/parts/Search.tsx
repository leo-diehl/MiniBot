import { useEffect, useState } from "react"
import {
  CommandDialog,
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command"
import { ANY, describeRule } from "@/model/flow"
import { areasOf } from "@/model/screen"
import { useActivities } from "@/state/useActivities"
import { nameOf, numberOf } from "@/flow/useShown"
import { type Page, useRunning, useStore } from "@/state/store"

export const PAGES: { id: Page; label: string; key: string }[] = [
  { id: "now", label: "Now", key: "n" },
  { id: "flow", label: "Flow", key: "f" },
  { id: "activities", label: "Activities", key: "a" },
  { id: "screen", label: "Screen", key: "s" },
  { id: "history", label: "History", key: "h" },
]
/** Other words people look for. */
const ALSO: Partial<Record<string, string>> = {
  cast: "spell rune mana hotkey",
  boots: "shoes",
  end: "log out time limit bed sleep",
  relog: "login server save",
  chat: "message",
  listen: "chat gamemaster private message somebody wrote afk",
  dance: "turn",
}
const KEYS = [
  ["Cmd .", "Stop"],
  ["Cmd Shift Enter", "Start"],
  ["Cmd K", "Search"],
  ["G, then N F A S H", "Go to a page"],
  ["Arrows", "Walk through the flow"],
  ["P / R", "Add a phase / a rule"],
  ["Option Up, Down", "Check a rule earlier, later"],
  ["Cmd Z, Cmd Shift Z", "Undo, redo"],
  ["Cmd Enter", "Apply edits"],
  ["C", "Go to the current phase"],
  ["0, +, -", "Fit, zoom"],
  ["?", "This list"],
]

/** Cmd K, and the keys that work everywhere. */
export function Search() {
  const [open, setOpen] = useState<"search" | "keys" | null>(null)
  const { go, open: openPage, start, stop, draft, setup, own } = useStore()
  const activities = useActivities()
  const running = useRunning()
  useEffect(() => {
    let g = 0
    const key = (e: KeyboardEvent) => {
      if (e.metaKey && e.key === ".") {
        e.preventDefault()
        if (running) stop()
      } else if (e.metaKey && e.shiftKey && e.key === "Enter") {
        e.preventDefault()
        if (!running) start()
      } else if (e.metaKey && e.key.toLowerCase() === "k") {
        e.preventDefault()
        setOpen("search")
      }
      if (
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        (e.target as HTMLElement).matches(
          "input, textarea, [role=combobox], [role=option]"
        )
      )
        return
      if (e.key === "?") setOpen("keys")
      if (e.key === "g") g = Date.now()
      else if (Date.now() - g < 1200) {
        g = 0
        const page = PAGES.find((p) => p.key === e.key)
        if (page) {
          e.preventDefault()
          e.stopPropagation()
          go(page.id)
        }
      }
    }
    window.addEventListener("keydown", key, true)
    return () => window.removeEventListener("keydown", key, true)
  }, [running, start, stop, go])
  const run = (what: () => void) => () => {
    setOpen(null)
    what()
  }
  return (
    <CommandDialog
      open={!!open}
      onOpenChange={(v) => !v && setOpen(null)}
      title={open === "keys" ? "Keys" : "Search"}
      description="Find a page, phase or rule"
    >
      {open === "keys" ? (
        <dl className="grid grid-cols-[11rem_1fr] gap-y-2 p-5">
          {KEYS.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="font-mono text-xs leading-5 text-muted-foreground">
                {k}
              </dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <Command>
          <CommandInput placeholder="Find a page, phase or rule" />
          <CommandList>
            <CommandEmpty>Nothing found</CommandEmpty>
            <CommandGroup heading="Session">
              <CommandItem onSelect={run(running ? stop : start)}>
                {running ? "Stop" : "Start"}
              </CommandItem>
            </CommandGroup>
            <CommandGroup heading="Pages">
              {PAGES.map((p) => (
                <CommandItem key={p.id} onSelect={run(() => go(p.id))}>
                  {p.label}
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandGroup heading="Activities">
              {activities.map((a) => (
                <CommandItem
                  key={a.id}
                  value={`${a.label} ${ALSO[a.id] ?? ""} activity`}
                  onSelect={run(() => openPage("activities", a.id))}
                >
                  {a.label}
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandGroup heading="Screen">
              {areasOf(setup, own).map((a) => (
                <CommandItem
                  key={a.id}
                  value={`${a.label} area ${a.id}`}
                  onSelect={run(() => openPage("screen", a.id))}
                >
                  {a.label} area
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandGroup heading="Phases">
              {draft.phases.map((p) => (
                <CommandItem
                  key={p.id}
                  value={`${p.label} ${p.id}`}
                  onSelect={run(() => go("flow", { phase: p.id }))}
                >
                  {p.label}
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandGroup heading="Rules">
              {draft.rules.map((r) => (
                <CommandItem
                  key={r.id}
                  value={`${nameOf(draft, r.from)} ${describeRule(r)} ${r.id}`}
                  onSelect={run(() => go("flow", { rule: r.id }))}
                >
                  <span className="text-muted-foreground">
                    {r.from === ANY ? "Any phase" : nameOf(draft, r.from)},{" "}
                    {numberOf(draft, r.id)}
                  </span>{" "}
                  {describeRule(r)}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      )}
    </CommandDialog>
  )
}
