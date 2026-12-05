import { useEffect, useRef, useState } from "react"

import { GRADE_LABEL } from "@/lib/scoring"
import type { Grade } from "@/lib/types"
import { GRADE_STROKE, GRADE_TEXT } from "@/lib/ui"
import { cn } from "@/lib/utils"

/** Animates a number towards `target` (ease-out), respecting reduced motion. */
function useCountUp(target: number | null, ms = 900): number | null {
  const [value, setValue] = useState<number | null>(target)
  const from = useRef<number>(target ?? 0)

  useEffect(() => {
    if (target == null) return
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    const start = from.current
    if (reduce || start === target) {
      from.current = target
      setValue(target)
      return
    }
    const t0 = performance.now()
    let raf = 0
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / ms)
      const eased = 1 - Math.pow(1 - p, 3)
      const v = Math.round(start + (target - start) * eased)
      setValue(v)
      from.current = v
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, ms])

  return target == null ? null : value
}

interface ScoreGaugeProps {
  score: number | null
  grade: Grade
  size?: number
  stroke?: number
  /** Show an indeterminate spinner while no score is available yet. */
  busy?: boolean
  className?: string
  numberClassName?: string
}

export function ScoreGauge({
  score,
  grade,
  size = 200,
  stroke,
  busy = false,
  className,
  numberClassName,
}: ScoreGaugeProps) {
  const sw = stroke ?? Math.max(4, Math.round(size / 18))
  const r = (size - sw) / 2
  const c = 2 * Math.PI * r
  const shown = useCountUp(score)
  const fraction = score == null ? 0 : score / 100
  const color = GRADE_STROKE[grade]

  return (
    <div
      className={cn("relative inline-grid place-items-center", className)}
      style={{ width: size, height: size }}
      role="img"
      aria-label={score == null ? "Score not available yet" : `Score ${score} out of 100: ${GRADE_LABEL[grade]}`}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill={`color-mix(in oklch, ${color} 9%, transparent)`}
          stroke={`color-mix(in oklch, ${color} 18%, transparent)`}
          strokeWidth={sw}
          style={{ transition: "fill 600ms, stroke 600ms" }}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={sw}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - fraction)}
          style={{
            transition: "stroke-dashoffset 1100ms cubic-bezier(0.22, 1, 0.36, 1), stroke 600ms",
          }}
        />
      </svg>
      {busy && score == null && (
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="absolute inset-0 animate-spin [animation-duration:1.4s]"
          aria-hidden
        >
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="var(--grade-unknown)"
            strokeWidth={sw}
            strokeLinecap="round"
            strokeDasharray={`${c * 0.18} ${c}`}
          />
        </svg>
      )}
      <span
        className={cn(
          "absolute font-semibold tabular-nums tracking-tight",
          GRADE_TEXT[grade],
          numberClassName,
        )}
        style={{ fontSize: size * 0.3 }}
      >
        {shown ?? "–"}
      </span>
    </div>
  )
}
