import { useRef, useState } from "react"
import { FlaskConical } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"
import { SCENARIOS } from "@/model/scenarios"
import { useStore } from "@/state/store"
import { Choice } from "./Choice"

type BotStore = typeof useStore
declare global {
  interface Window {
    bot?: BotStore
  }
}
window.bot = useStore

/** Only in the prototype: choose what the fake bot is doing, how fast time goes and how wide the window is. */
export function Prototype({ children }: { children: React.ReactNode }) {
  const { scenario, speed } = useStore()
  const [width, setWidth] = useState("full")
  const frame = useRef<HTMLIFrameElement>(null)
  // A narrower window is a real one (a frame), so it behaves exactly like the app beside the game.
  const tell = (what: (bot: ReturnType<BotStore["getState"]>) => void) => {
    what(useStore.getState())
    const other = frame.current?.contentWindow?.bot
    if (other) what(other.getState())
  }
  return (
    <>
      {width === "full" ? (
        children
      ) : (
        <div className="flex h-dvh justify-center bg-black">
          <iframe
            ref={frame}
            title={`MiniBot at ${width}`}
            src={`?framed&scenario=${scenario}${location.hash}`}
            style={{ width: Number(width) }}
            className="h-full border-x border-border"
          />
        </div>
      )}
      <Popover>
        <PopoverTrigger
          render={
            <Button
              size="sm"
              variant="outline"
              className="fixed right-3 bottom-3 z-50 border-dashed bg-background! max-[760px]:bottom-16"
            />
          }
        >
          <FlaskConical /> Prototype
        </PopoverTrigger>
        <PopoverContent side="top" align="end" className="w-72 gap-3 p-4">
          <p className="text-xs text-muted-foreground">
            Fake data. This panel is not part of the app.
          </p>
          <label className="grid gap-1">
            The bot is…
            <Choice
              label="Scenario"
              className="w-full"
              value={scenario}
              options={SCENARIOS.map((s) => ({ value: s.id, label: s.name }))}
              onChange={(id) => tell((b) => b.load(id))}
            />
          </label>
          <label className="grid gap-1">
            Time goes
            <Choice
              label="Speed"
              className="w-full"
              value={String(speed)}
              options={[
                { value: "0", label: "Paused" },
                { value: "1", label: "Normal" },
                { value: "10", label: "10 times faster" },
                { value: "60", label: "60 times faster" },
              ]}
              onChange={(v) => tell((b) => b.setSpeed(Number(v)))}
            />
          </label>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                tell((b) =>
                  b.hear({
                    name: "Tarn Hollis",
                    text: "are you there?",
                    mine: false,
                    private: true,
                  })
                )
              }
            >
              Someone writes
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                tell((b) =>
                  b.hear({
                    name: "Orla Venn",
                    text: "yes, hi",
                    mine: true,
                    private: true,
                  })
                )
              }
            >
              You answer
            </Button>
          </div>
          <label className="grid gap-1">
            Window width
            <Choice
              label="Width"
              className="w-full"
              value={width}
              options={[
                { value: "full", label: "Full" },
                { value: "1000", label: "1000" },
                { value: "420", label: "420, beside the game" },
              ]}
              onChange={setWidth}
            />
          </label>
        </PopoverContent>
      </Popover>
    </>
  )
}
