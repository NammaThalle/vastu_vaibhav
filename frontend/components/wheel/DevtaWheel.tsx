"use client"

import * as React from "react"

import type { DevtaPosition } from "@/lib/api/client"
import { cn } from "@/lib/utils"

/** How well a position can be supplied: its remedy is not in the catalog, is out, is running low, or is in stock. */
export type Supply = "none" | "out" | "low" | "ok"

export type DevtaItem = DevtaPosition["items"][number]

export function itemSupply(item: DevtaItem): Exclude<Supply, "none"> {
    return item.in_stock <= 0 ? "out" : item.low ? "low" : "ok"
}

export function supplyOf(position: DevtaPosition): Supply {
    if (position.items.length === 0) return "none"
    if (position.items.every((item) => itemSupply(item) === "out")) return "out"
    if (position.items.every((item) => itemSupply(item) !== "ok")) return "low"
    return "ok"
}

export const SUPPLY_TEXT: Record<Supply, { label: string; dot: string }> = {
    ok: { label: "In stock", dot: "bg-emerald-500" },
    low: { label: "Running low", dot: "bg-amber-500" },
    out: { label: "Out of stock", dot: "bg-rose-500" },
    none: { label: "Not in the catalog", dot: "border border-dashed border-muted-foreground" },
}

/** "In stock: 4", "Running low: 2" or "Out of stock" for one remedy. */
export function stockText(item: DevtaItem): string {
    return `${SUPPLY_TEXT[itemSupply(item)].label}${item.in_stock > 0 ? `: ${item.in_stock}` : ""}`
}

/** Light and deep ends of each supply gradient, running from the centre of the wheel outwards. */
const TINTS: Record<Exclude<Supply, "none">, [string, string]> = {
    ok: ["#6ee7b7", "#059669"],
    low: ["#fcd34d", "#d97706"],
    out: ["#fda4af", "#e11d48"],
}

const COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

const C = 200
const rad = (deg: number) => (deg * Math.PI) / 180
const point = (r: number, deg: number) => `${(C + r * Math.sin(rad(deg))).toFixed(2)} ${(C - r * Math.cos(rad(deg))).toFixed(2)}`
const at = (r: number, deg: number) => ({ x: C + r * Math.sin(rad(deg)), y: C - r * Math.cos(rad(deg)) })

/** A ring segment from bearing a0 to a1 (clockwise from North), between radii r0 and r1. */
function sector(r0: number, r1: number, a0: number, a1: number) {
    const end = a1 <= a0 ? a1 + 360 : a1
    const large = end - a0 > 180 ? 1 : 0
    return `M ${point(r1, a0)} A ${r1} ${r1} 0 ${large} 1 ${point(r1, end)} L ${point(r0, end)} A ${r0} ${r0} 0 ${large} 0 ${point(r0, a0)} Z`
}

const middle = (p: DevtaPosition) => (p.end <= p.start ? (p.start + p.end + 360) / 2 : (p.start + p.end) / 2) % 360

/** Name along the radius, turned over on the left half so it always reads left to right. */
function radialLabel(r: number, deg: number) {
    const flip = deg > 180
    return `translate(${point(r, deg)}) rotate(${flip ? deg + 90 : deg - 90})`
}

const OUTER: [number, number] = [113, 167]
const INNER: [number, number] = [36, 109]

/** Fills, sheen and glow shared by every piece of the wheel. */
function Defs() {
    return (
        <defs>
            {(Object.keys(TINTS) as (keyof typeof TINTS)[]).map((supply) => (
                <radialGradient key={supply} id={`wheel-${supply}`} gradientUnits="userSpaceOnUse" cx={C} cy={C} r={170}>
                    <stop offset="0" stopColor={TINTS[supply][0]} stopOpacity={0.4} />
                    <stop offset="1" stopColor={TINTS[supply][1]} stopOpacity={0.3} />
                </radialGradient>
            ))}
            <radialGradient id="wheel-none" gradientUnits="userSpaceOnUse" cx={C} cy={C} r={170}>
                <stop offset="0" stopColor="#ffffff" stopOpacity={0.1} />
                <stop offset="1" stopColor="#ffffff" stopOpacity={0.03} />
            </radialGradient>
            {/* Light falling from the top left across every piece, like a pane of glass. */}
            <linearGradient id="wheel-sheen" gradientUnits="userSpaceOnUse" x1={50} y1={10} x2={330} y2={400}>
                <stop offset="0" stopColor="#ffffff" stopOpacity={0.42} />
                <stop offset="0.45" stopColor="#ffffff" stopOpacity={0.06} />
                <stop offset="1" stopColor="#000000" stopOpacity={0.14} />
            </linearGradient>
            <linearGradient id="wheel-sweep" gradientUnits="objectBoundingBox" x1={0} y1={0} x2={1} y2={0}>
                <stop offset="0" stopColor="#ffffff" stopOpacity={0} />
                <stop offset="1" stopColor="#ffffff" stopOpacity={0.16} />
            </linearGradient>
            <radialGradient id="wheel-disc" gradientUnits="userSpaceOnUse" cx={150} cy={110} r={300}>
                <stop offset="0" stopColor="#ffffff" stopOpacity={0.3} />
                <stop offset="0.6" stopColor="#ffffff" stopOpacity={0.04} />
                <stop offset="1" stopColor="#000000" stopOpacity={0.12} />
            </radialGradient>
            <radialGradient id="wheel-core" cx="0.35" cy="0.3" r="0.85">
                <stop offset="0" stopColor="#ffffff" stopOpacity={0.55} />
                <stop offset="0.55" stopColor="hsl(var(--primary))" stopOpacity={0.25} />
                <stop offset="1" stopColor="hsl(var(--primary))" stopOpacity={0.5} />
            </radialGradient>
            <filter id="wheel-glow" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="3.2" result="blur" />
                <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
        </defs>
    )
}

export function DevtaWheel({ positions, selected, matches, onSelect, marks, compact }: {
    positions: DevtaPosition[]
    selected: string | null
    matches: Set<string> | null   // null when nothing is being searched
    onSelect: (key: string) => void
    marks?: Map<string, number>   // pieces chosen per position, shown as a badge while picking remedies
    compact?: boolean             // calmer and a little larger lettering, for use inside a dialog
}) {
    const picked = positions.find((p) => p.key === selected)
    const pickedCompass = picked && picked.ring === "outer" ? Math.round(middle(picked) / 22.5) % 16 : null

    const piece = (p: DevtaPosition, [r0, r1]: [number, number]) => {
        const supply = supplyOf(p)
        const dim = matches !== null && !matches.has(p.key)
        const isSelected = selected === p.key
        const deg = middle(p)
        const shape = sector(r0, r1, p.start, p.end)
        const label = p.ring === "outer" ? p.code! : p.name
        const count = marks?.get(p.key) ?? 0
        const badge = count > 0 ? at(r1 - 6.5, deg) : null
        return (
            <g key={p.key} role="button" tabIndex={0} aria-label={`${p.name}, ${p.direction}`} aria-pressed={isSelected}
                className={cn("group cursor-pointer outline-none transition-opacity duration-300 [&:focus-visible>path:first-child]:stroke-primary [&:focus-visible>path:first-child]:stroke-[2.5]", dim && "opacity-25")}
                onClick={() => onSelect(p.key)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(p.key) } }}>
                <path d={shape} fill={`url(#wheel-${supply})`}
                    className={cn("transition-[filter,stroke] duration-200 group-hover:brightness-125",
                        count > 0 || matches?.has(p.key) ? "stroke-primary stroke-[1.6]" : cn("stroke-foreground/25 stroke-[0.6]", supply === "none" && "[stroke-dasharray:2_2]"))} />
                <path d={shape} fill="url(#wheel-sheen)" className="pointer-events-none" />
                {count > 0 && <path d={shape} className="pointer-events-none fill-primary/25" />}
                <text transform={p.ring === "outer" ? `translate(${point((r0 + r1) / 2, deg)})` : radialLabel((r0 + r1) / 2, deg)}
                    textAnchor="middle" dominantBaseline="central"
                    className={cn("pointer-events-none select-none fill-foreground",
                        p.ring === "outer" ? (compact ? "text-[10px]" : "text-[9px]") + " font-semibold tracking-wide" : (compact ? "text-[7.6px]" : "text-[6.8px]") + " font-medium tracking-wider",
                        supply === "none" && "fill-muted-foreground")}>
                    {label}
                </text>
                {badge && (
                    <g className="pointer-events-none">
                        <circle cx={badge.x} cy={badge.y} r={5.2} className="fill-primary stroke-background" strokeWidth={0.8} />
                        <text x={badge.x} y={badge.y + 0.3} textAnchor="middle" dominantBaseline="central" className="select-none fill-primary-foreground text-[6.6px] font-bold">{count}</text>
                    </g>
                )}
            </g>
        )
    }

    const centre = positions.find((p) => p.ring === "centre")
    const centreSupply = centre ? supplyOf(centre) : "none"
    const centreCount = centre ? marks?.get(centre.key) ?? 0 : 0
    const marker = picked && picked.ring !== "centre" ? at(picked.ring === "outer" ? 172.5 : 111, middle(picked)) : null

    return (
        <div className={cn("relative mx-auto aspect-square w-full rounded-full border border-white/70 bg-white/35 p-[1.5%] backdrop-blur-xl dark:border-white/[0.12] dark:bg-white/[0.045]",
            compact ? "max-w-[460px]" : "max-w-[680px] shadow-[0_24px_80px_rgba(146,84,26,0.16)] animate-breathing-brand dark:shadow-[0_24px_80px_rgba(0,0,0,0.5)]")}>
            <svg viewBox="0 0 400 400" className="h-full w-full overflow-visible" role="group" aria-label="Vastu wheel">
                <Defs />

                {/* The glass disc and the slow, faint things that make it feel alive. */}
                <circle cx={C} cy={C} r={197} className="fill-background/30 stroke-foreground/20" strokeWidth={0.8} />
                <circle cx={C} cy={C} r={197} fill="url(#wheel-disc)" className="pointer-events-none" />
                <circle cx={C} cy={C} r={193} className="wheel-spin pointer-events-none fill-none stroke-primary/40" strokeWidth={0.8} strokeDasharray="0.6 7" strokeLinecap="round" />
                <path d={sector(0, 197, 0, 38)} fill="url(#wheel-sweep)" className="wheel-sweep pointer-events-none" />

                {/* Sixteen compass directions, each with a tick, and finer ticks for the 32 padas. */}
                {Array.from({ length: 64 }, (_, i) => {
                    const deg = i * 5.625
                    const major = i % 4 === 0
                    const [a, b] = [at(major ? 170.5 : 171.5, deg), at(major ? 177 : 174.5, deg)]
                    return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={cn("pointer-events-none", major ? "stroke-foreground/50" : "stroke-foreground/20")} strokeWidth={major ? 0.9 : 0.5} />
                })}
                {COMPASS.map((name, i) => (
                    <text key={name} transform={`translate(${point(185, i * 22.5)})`} textAnchor="middle" dominantBaseline="central"
                        className={cn("pointer-events-none select-none font-serif text-[7.5px] font-medium transition-all duration-300", i % 4 === 0 ? "fill-foreground text-[9px] font-semibold" : "fill-muted-foreground",
                            pickedCompass === i && "fill-primary text-[10px] font-bold")}>
                        {name}
                    </text>
                ))}
                <circle cx={C} cy={C} r={170} className="pointer-events-none fill-none stroke-foreground/15" strokeWidth={0.6} />

                <g className="wheel-in" style={{ "--d": "0.05s" } as React.CSSProperties}>
                    {positions.filter((p) => p.ring === "outer").map((p) => piece(p, OUTER))}
                </g>
                <g className="wheel-in" style={{ "--d": "0.25s" } as React.CSSProperties}>
                    {positions.filter((p) => p.ring === "inner").map((p) => piece(p, INNER))}
                </g>

                {/* The chosen position lifts out with a glow, and a bead on the rim shows where it points. */}
                {picked && picked.ring !== "centre" && (
                    <path d={sector(...(picked.ring === "outer" ? OUTER : INNER), picked.start, picked.end)}
                        filter="url(#wheel-glow)" className="wheel-pulse pointer-events-none fill-primary/15 stroke-primary" strokeWidth={2.4} />
                )}
                {marker && (
                    <g className="pointer-events-none">
                        <circle cx={marker.x} cy={marker.y} r={2.4} className="fill-primary" />
                        <circle cx={marker.x} cy={marker.y} r={2.4} className="wheel-ping fill-primary" />
                    </g>
                )}

                {centre && (
                    <g role="button" tabIndex={0} aria-label="Brahma, centre" aria-pressed={selected === centre.key}
                        className={cn("group cursor-pointer outline-none transition-opacity duration-300 [&:focus-visible>circle:nth-of-type(2)]:stroke-primary", matches !== null && !matches.has(centre.key) && "opacity-25")}
                        onClick={() => onSelect(centre.key)}
                        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(centre.key) } }}>
                        <circle cx={C} cy={C} r={33} className="wheel-halo pointer-events-none fill-primary/30" />
                        {centreCount > 0 && <circle cx={C} cy={C} r={33} className="pointer-events-none fill-primary/25 stroke-primary" strokeWidth={1.6} />}
                        <circle cx={C} cy={C} r={33} fill={centreSupply === "none" ? "url(#wheel-none)" : `url(#wheel-${centreSupply})`}
                            className={cn("transition-[filter] duration-200 group-hover:brightness-125", selected === centre.key ? "stroke-primary stroke-[2.4]" : "stroke-foreground/30 stroke-[0.7]")}
                            filter={selected === centre.key ? "url(#wheel-glow)" : undefined} />
                        <circle cx={C} cy={C} r={33} fill="url(#wheel-core)" className="pointer-events-none" />
                        <ellipse cx={C - 6} cy={C - 17} rx={15} ry={6} fill="#ffffff" fillOpacity={0.35} className="pointer-events-none" />
                        <text x={C} y={C + 2} textAnchor="middle" dominantBaseline="central" className="pointer-events-none select-none fill-foreground font-serif text-[9px] font-semibold tracking-wide">Brahma</text>
                        {centreCount > 0 && (
                            <g className="pointer-events-none">
                                <circle cx={C + 22} cy={C - 22} r={5.6} className="fill-primary stroke-background" strokeWidth={0.8} />
                                <text x={C + 22} y={C - 21.7} textAnchor="middle" dominantBaseline="central" className="select-none fill-primary-foreground text-[7px] font-bold">{centreCount}</text>
                            </g>
                        )}
                    </g>
                )}
            </svg>
        </div>
    )
}
