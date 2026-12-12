import { useState } from "react"
import { Check, CircleAlert, Info } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import { LinkButton, Section } from "@/parts/basics"
import { QuickChoices } from "@/parts/QuickChoices"
import { plural } from "@/model/words"
import {
  type ActivitySwitches,
  type Page,
  useProblems,
  useStore,
} from "@/state/store"

interface Fix {
  text: string
  action: string
  page: Page
}

const SIDE: { id: keyof ActivitySwitches; label: string; about: string }[] = [
  { id: "food", label: "Food", about: "F9, then F10 · every 4 to 5 min" },
  { id: "ring", label: "Ring", about: "on F8, off F11" },
  { id: "boots", label: "Soft boots", about: "spare pair first" },
  { id: "dance", label: "Turns", about: "every 4 to 7 min" },
  { id: "chat", label: "Text", about: "3 messages · every 15 to 30 min" },
  { id: "tab", label: "Tab switching", about: "every 30 s" },
  {
    id: "relog",
    label: "Reconnect",
    about: "server save and dropped connections",
  },
]

export function Start() {
  const { session, ready, start, stop, go, on, setSwitch } = useStore()
  const problems = useProblems()
  const [showAll, setShowAll] = useState(false)
  const fixes: Fix[] = [
    ...(ready === "blocked"
      ? [
          {
            text: "Teach the soul digits: 4 and 7 are missing.",
            action: "Teach them",
            page: "screen" as const,
          },
          {
            text: "Select the blank runes area.",
            action: "Select it",
            page: "screen" as const,
          },
        ]
      : []),
    ...(problems.length
      ? [
          {
            text: `Your flow has ${plural(problems.length, "problem")}.`,
            action: "Show them",
            page: "flow" as const,
          },
        ]
      : []),
  ]
  if (session.mode === "countdown")
    return (
      <div
        className="flex min-h-[60vh] flex-col items-center justify-center text-center"
        role="status"
      >
        <div className="text-[72px] leading-[72px] font-semibold">
          {session.count}
        </div>
        <p className="mt-4 text-lg">
          Switch to Tibia. The bot starts in {session.count}.
        </p>
        <Button variant="outline" className="mt-6" onClick={stop}>
          Stop
        </Button>
      </div>
    )
  const passed = [
    "macOS permissions: MiniBot may see the screen and press keys",
    "Tibia found, 1728 × 1084, a known window size",
    ...(ready === "ready"
      ? ["Read just now: mana 1,240, soul 100, blank runes 40"]
      : ["Read just now: mana 1,240"]),
    ...(problems.length ? [] : ["Flow has no problems"]),
    "Hotkeys set",
    "Work bag, deposit and supply found",
  ]
  return (
    <div className="@container">
      <div className="grid gap-x-12 gap-y-8 @min-[900px]:grid-cols-[1fr_1fr]">
        <div className="space-y-7">
          <header>
            <h1 className="text-[28px] leading-8 font-semibold max-[760px]:text-2xl">
              {fixes.length
                ? `${plural(fixes.length, "thing")} to fix before you can start`
                : "Ready to start"}
            </h1>
            {!fixes.length && (
              <p className="mt-1.5 text-muted-foreground">
                You have 5 seconds to switch to Tibia.
              </p>
            )}
            <Button className="mt-4 h-9 px-6" onClick={start}>
              Start
            </Button>
          </header>
          <Section title="Checks">
            <ul className="space-y-2">
              {fixes.map((f, i) => (
                <li
                  key={f.text}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1"
                >
                  <CircleAlert
                    className="size-4 text-needs"
                    aria-label="Blocks Start"
                  />
                  <span>{f.text}</span>
                  <Button
                    size="sm"
                    variant="outline"
                    data-fix={i === 0 ? "" : undefined}
                    onClick={() => go(f.page)}
                  >
                    {f.action}
                  </Button>
                </li>
              ))}
              {!on.restock && (
                <li className="flex items-center gap-3 text-muted-foreground">
                  <Info className="size-4 shrink-0" aria-hidden />
                  Restocking is off, so 2 phases of the usual flow are not used.
                </li>
              )}
              <li className="flex items-center gap-3">
                <Check className="size-4 text-working" aria-hidden />
                <span className="text-muted-foreground">
                  {passed.length} checks are fine
                </span>
                <LinkButton
                  aria-expanded={showAll}
                  onClick={() => setShowAll(!showAll)}
                >
                  {showAll ? "Hide" : "Show"}
                </LinkButton>
              </li>
              {showAll &&
                passed.map((p) => (
                  <li key={p} className="pl-7 text-muted-foreground">
                    {p}
                  </li>
                ))}
            </ul>
          </Section>
          <p className="text-muted-foreground">
            Last session: yesterday 20:10, 2 h 12 min, 375 runes. You stopped
            it.
          </p>
        </div>
        <div className="space-y-5">
          <Section title="Today" className="[&_h2]:text-lg">
            <QuickChoices />
          </Section>
          <Section title="Also running" className="border-t border-border pt-3">
            <ul>
              {SIDE.map((a) => (
                <li key={a.id}>
                  <label className="grid min-h-9 grid-cols-[7rem_minmax(0,1fr)_auto] items-center gap-x-3 max-[760px]:min-h-11">
                    <span>{a.label}</span>
                    <span className="truncate text-muted-foreground">
                      {on[a.id] ? a.about : "Off"}
                    </span>
                    <Switch
                      checked={on[a.id]}
                      onCheckedChange={(v) => setSwitch(a.id, v)}
                    />
                  </label>
                </li>
              ))}
            </ul>
          </Section>
        </div>
      </div>
    </div>
  )
}
