import { OctagonAlert, RotateCcw } from "lucide-react"

import { Button } from "@/components/ui/button"

export function ErrorPanel({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div
      role="alert"
      className="mx-auto mt-10 flex max-w-2xl flex-col items-center gap-4 rounded-3xl border bg-card p-8 text-center shadow-sm animate-in fade-in"
    >
      <OctagonAlert className="size-10 text-risky" aria-hidden />
      <div className="space-y-1">
        <h2 className="text-xl font-semibold">The scan could not be completed</h2>
        <p className="text-muted-foreground">{message}</p>
      </div>
      <Button variant="outline" onClick={onRetry}>
        <RotateCcw /> Try again
      </Button>
    </div>
  )
}
