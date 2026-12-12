import { useSyncExternalStore } from "react"
export function useMedia(query: string) {
  return useSyncExternalStore(
    (changed) => {
      const m = matchMedia(query)
      m.addEventListener("change", changed)
      return () => m.removeEventListener("change", changed)
    },
    () => matchMedia(query).matches
  )
}
