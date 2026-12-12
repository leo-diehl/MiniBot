import { useState } from "react"
import { Button } from "@/components/ui/button"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { isEnd, exitsOf, phaseOf } from "@/model/flow"
import { aboutToHold } from "@/model/session"
import { plural } from "@/model/words"
import { useProblems, useStore } from "@/state/store"
import { useShown } from "./useShown"

/** Edits made while a session runs wait here until they are applied. */
export function EditsBar() {
  const { changes, session } = useShown()
  const { inUse, draft, apply, discard, showInUse, setShowInUse } = useStore()
  const problems = useProblems().length
  const [open, setOpen] = useState(false)
  const [sure, setSure] = useState(false)
  if (!changes.length) return null
  const gone = !phaseOf(draft, session.phase)
  const start = phaseOf(draft, draft.initial)?.label
  const ends =
    !gone &&
    exitsOf(draft, session.phase).find(
      (r) => isEnd(phaseOf(draft, r.to)) && aboutToHold(session, draft, r)
    )
  return (
    <div className="border-b border-border bg-card px-4 py-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="font-medium">
          {plural(changes.length, "edit")}, not in use yet
        </span>
        <Button
          size="sm"
          variant="ghost"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? "Hide what changes" : "See what changes"}
        </Button>
        <Button size="sm" variant="outline" onClick={discard}>
          Discard
        </Button>
        <Button
          size="sm"
          variant="outline"
          className="border-selection text-selection"
          disabled={problems > 0}
          onClick={() =>
            ends && !sure ? setSure(true) : (apply(), setSure(false))
          }
        >
          {problems
            ? `Fix ${plural(problems, "problem")} first`
            : gone
              ? `Apply and go to ${start}`
              : "Apply"}
        </Button>
        <div className="ml-auto flex items-center gap-2 text-muted-foreground max-[760px]:ml-0">
          Show
          <ToggleGroup
            size="sm"
            variant="outline"
            spacing={0}
            value={[showInUse ? "use" : "edits"]}
            onValueChange={(v) => v.length && setShowInUse(v[0] === "use")}
          >
            <ToggleGroupItem value="edits">Your edits</ToggleGroupItem>
            <ToggleGroupItem value="use">In use</ToggleGroupItem>
          </ToggleGroup>
        </div>
      </div>
      {sure && ends && (
        <div
          role="alert"
          className="mt-2 flex flex-wrap items-center gap-3 border-l-3 border-needs pl-3"
        >
          With these edits the session ends now and logs you out.
          <Button
            size="sm"
            variant="outline"
            className="border-needs text-needs"
            onClick={() => {
              apply()
              setSure(false)
            }}
          >
            Apply and end
          </Button>
          <Button size="sm" variant="outline" onClick={() => setSure(false)}>
            Not yet
          </Button>
        </div>
      )}
      {open && (
        <div className="mt-2 max-h-56 overflow-auto pb-1">
          <ul className="space-y-1">
            {changes.map((c) => (
              <li key={c.text}>{c.text}</li>
            ))}
          </ul>
          <p className="mt-2 text-muted-foreground">
            {gone
              ? `The bot is in ${phaseOf(inUse, session.phase)?.label}, which you deleted. It will start again at ${start}. The session time goes on.`
              : `The bot stays in ${phaseOf(draft, session.phase)?.label}.`}
          </p>
        </div>
      )}
      {showInUse && (
        <p className="mt-2 text-muted-foreground">
          This is the flow in use. Switch to Your edits to change it.
        </p>
      )}
    </div>
  )
}
