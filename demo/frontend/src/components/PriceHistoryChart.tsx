import { useRef, useState, type PointerEvent } from "react"

import type { PricePoint } from "@/pages/agentData"

// Series colours validated for colour-blind separation on a white surface.
const MERCHANT = "#6b46d8"
const MARKET = "#00918a"

const W = 640
const H = 300
const M = { top: 34, right: 132, bottom: 30, left: 48 }
const Y_MIN = 340
const Y_MAX = 700
const Y_TICKS = [400, 500, 600, 700]

interface Props {
  data: PricePoint[]
  merchantName: string
  /** Seasonal sale window, as indexes into `data`. */
  sale: { from: number; to: number; label: string }
  /** Index of the day the anomaly starts. */
  breakAt: number
}

/** Merchant price against the market median for the same product, with hover read-out. */
export function PriceHistoryChart({ data, merchantName, sale, breakAt }: Props) {
  const [hover, setHover] = useState<number | null>(null)
  const svg = useRef<SVGSVGElement>(null)

  const last = data.length - 1
  const x = (i: number) => M.left + (i / last) * (W - M.left - M.right)
  const y = (v: number) => M.top + ((Y_MAX - v) / (Y_MAX - Y_MIN)) * (H - M.top - M.bottom)
  const path = (key: "merchant" | "market") =>
    data.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join(" ")

  const months = data.flatMap((p, i) => (p.date.startsWith("1 ") ? [{ i, label: p.date.slice(2) }] : []))
  const end = data[last]
  const after = data[breakAt]
  const drop = Math.round((1 - after.merchant / after.market) * 100)

  const onMove = (e: PointerEvent<SVGRectElement>) => {
    const box = svg.current?.getBoundingClientRect()
    if (!box) return
    const px = ((e.clientX - box.left) / box.width) * W
    const i = Math.round(((px - M.left) / (W - M.left - M.right)) * last)
    setHover(Math.max(0, Math.min(last, i)))
  }

  const h = hover == null ? null : data[hover]
  const gap = h ? Math.round((h.merchant / h.market - 1) * 100) : 0

  return (
    <figure>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
        <span className="flex items-center gap-2">
          <span className="h-0.5 w-5 rounded-full" style={{ background: MERCHANT }} aria-hidden />
          {merchantName}
        </span>
        <span className="flex items-center gap-2">
          <span className="h-0.5 w-5 rounded-full" style={{ background: MARKET }} aria-hidden />
          Market median, same product
        </span>
        <span className="flex items-center gap-2 text-muted-foreground">
          <span className="size-3 rounded-sm bg-foreground/8" aria-hidden />
          {sale.label}
        </span>
      </div>

      <div className="relative mt-3">
        <svg
          ref={svg}
          viewBox={`0 0 ${W} ${H}`}
          className="w-full"
          role="img"
          aria-label={`Price of the same product over 120 days. ${merchantName} follows the market until ${after.date}, then drops ${drop}% below it while the market returns to normal after the seasonal sale.`}
        >
          {/* seasonal window */}
          <rect
            x={x(sale.from)}
            y={M.top}
            width={x(sale.to) - x(sale.from)}
            height={H - M.top - M.bottom}
            className="fill-foreground/[0.06]"
          />
          <text x={(x(sale.from) + x(sale.to)) / 2} y={M.top - 10} textAnchor="middle" className="fill-muted-foreground text-[11px]">
            {sale.label}
          </text>

          {/* grid and axes */}
          {Y_TICKS.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={W - M.right} y1={y(t)} y2={y(t)} className="stroke-border" strokeWidth={1} />
              <text x={M.left - 8} y={y(t) + 4} textAnchor="end" className="fill-muted-foreground text-[11px] tabular-nums">
                {t} €
              </text>
            </g>
          ))}
          {months.map((m) => (
            <text key={m.i} x={x(m.i)} y={H - 8} textAnchor="middle" className="fill-muted-foreground text-[11px]">
              1 {m.label}
            </text>
          ))}

          {/* series */}
          <path d={path("market")} fill="none" stroke={MARKET} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          <path d={path("merchant")} fill="none" stroke={MERCHANT} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />

          {/* the break */}
          <circle cx={x(breakAt)} cy={y(after.merchant)} r={5} fill={MERCHANT} className="stroke-card" strokeWidth={2} />
          <text x={x(breakAt) - 10} y={y(after.merchant) + 4} textAnchor="end" className="fill-foreground text-[12px] font-medium">
            {after.date}: {drop}% below the market, no sale running
          </text>

          {/* direct labels at the line ends */}
          <circle cx={x(last)} cy={y(end.market)} r={4} fill={MARKET} className="stroke-card" strokeWidth={2} />
          <text x={x(last) + 10} y={y(end.market) + 4} className="fill-foreground text-[12px]">
            <tspan className="font-medium tabular-nums">{end.market} €</tspan>
            <tspan className="fill-muted-foreground"> market</tspan>
          </text>
          <circle cx={x(last)} cy={y(end.merchant)} r={4} fill={MERCHANT} className="stroke-card" strokeWidth={2} />
          <text x={x(last) + 10} y={y(end.merchant) + 4} className="fill-foreground text-[12px]">
            <tspan className="font-medium tabular-nums">{end.merchant} €</tspan>
            <tspan className="fill-muted-foreground"> {merchantName}</tspan>
          </text>

          {/* hover layer */}
          {h && hover != null && (
            <g pointerEvents="none">
              <line x1={x(hover)} x2={x(hover)} y1={M.top} y2={H - M.bottom} className="stroke-foreground/40" strokeWidth={1} />
              <circle cx={x(hover)} cy={y(h.market)} r={4} fill={MARKET} className="stroke-card" strokeWidth={2} />
              <circle cx={x(hover)} cy={y(h.merchant)} r={4} fill={MERCHANT} className="stroke-card" strokeWidth={2} />
            </g>
          )}
          <rect
            x={M.left}
            y={M.top}
            width={W - M.left - M.right}
            height={H - M.top - M.bottom}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
          />
        </svg>

        {h && hover != null && (
          <div
            className="pointer-events-none absolute top-0 z-10 w-44 rounded-lg border bg-popover p-2.5 text-xs shadow-md"
            style={{
              left: `${(x(hover) / W) * 100}%`,
              transform: hover > last * 0.6 ? "translateX(calc(-100% - 12px))" : "translateX(12px)",
            }}
          >
            <p className="font-medium">{h.date} 2026</p>
            <p className="mt-1.5 flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="size-2 rounded-full" style={{ background: MERCHANT }} aria-hidden />
                {merchantName}
              </span>
              <span className="tabular-nums font-medium">{h.merchant} €</span>
            </p>
            <p className="mt-1 flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="size-2 rounded-full" style={{ background: MARKET }} aria-hidden />
                Market
              </span>
              <span className="tabular-nums font-medium">{h.market} €</span>
            </p>
            <p className="mt-1.5 border-t pt-1.5 text-muted-foreground">
              Gap: <span className="tabular-nums text-foreground">{gap > 0 ? "+" : ""}{gap}%</span>
            </p>
          </div>
        )}
      </div>

      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted-foreground hover:text-foreground">View as table</summary>
        <div className="mt-2 max-h-56 overflow-auto rounded-lg border">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="sticky top-0 bg-card text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">Date</th>
                <th className="px-3 py-2 font-medium">{merchantName}</th>
                <th className="px-3 py-2 font-medium">Market median</th>
                <th className="px-3 py-2 font-medium">Gap</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data
                .filter((_, i) => i % 7 === 0 || i >= sale.from - 1)
                .map((p) => (
                  <tr key={p.day}>
                    <td className="px-3 py-1.5">{p.date}</td>
                    <td className="px-3 py-1.5">{p.merchant} €</td>
                    <td className="px-3 py-1.5">{p.market} €</td>
                    <td className="px-3 py-1.5">{Math.round((p.merchant / p.market - 1) * 100)}%</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </details>
      <figcaption className="mt-2 text-xs text-muted-foreground">
        Illustrative data. In production this series comes from the provider's own checkouts and product feeds.
      </figcaption>
    </figure>
  )
}
