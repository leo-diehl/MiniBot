import { useStore } from "@/state/store"
import { Ended } from "./NowEnded"
import { Running } from "./NowRunning"
import { Start } from "./NowStart"

export function Now() {
  const mode = useStore((s) => s.session.mode)
  return (
    <div className="mx-auto max-w-[1400px] p-5 max-[760px]:p-3">
      {mode === "running" ? (
        <Running />
      ) : mode === "ended" ? (
        <Ended />
      ) : (
        <Start />
      )}
    </div>
  )
}
