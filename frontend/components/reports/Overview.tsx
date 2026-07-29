"use client"

import { ErrorMessage, Loading, Section } from "@/components/common"
import { ExportMenu } from "@/components/reports/ExportMenu"
import { MonthlyChart } from "@/components/reports/MonthlyChart"
import { ReportTable } from "@/components/ReportTable"
import { rupees, shortDate } from "@/lib/format"
import { useReport } from "@/lib/queries"
import { cn } from "@/lib/utils"

function Figure({ label, value, caption, tone }: { label: string; value: number; caption?: string; tone: "primary" | "emerald" | "rose" | "amber" }) {
    const glow = { primary: "bg-violet-400/25", emerald: "bg-emerald-400/25", rose: "bg-rose-400/25", amber: "bg-amber-400/25" }[tone]
    return (
        <div className="glass-card relative overflow-hidden p-4">
            <div aria-hidden className={cn("absolute -right-6 -top-6 h-20 w-20 rounded-full blur-2xl", glow)} />
            <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</div>
            <div className="mt-1 text-2xl font-bold tabular-nums sm:text-3xl">{rupees(value)}</div>
            {caption && <div className="mt-1 text-xs text-muted-foreground">{caption}</div>}
        </div>
    )
}

function Small({ label, value, hint }: { label: string; value: number; hint: string }) {
    return (
        <div className="min-w-0 rounded-2xl border border-white/70 bg-white/40 px-3 py-2.5 sm:px-4 sm:py-3 dark:border-white/[0.08] dark:bg-white/[0.03]">
            <div className="truncate text-xs text-muted-foreground">{label}</div>
            <div className="text-base font-semibold tabular-nums sm:text-lg">{rupees(value)}</div>
            <div className="hidden text-[11px] text-muted-foreground sm:block">{hint}</div>
        </div>
    )
}

/** The year at a glance: four figures, the month-by-month picture, and the tables behind them. */
export function Overview({ from, to }: { from: string; to: string }) {
    const summary = useReport("summary", from, to)
    const monthly = useReport("monthly", from, to)
    if (summary.isPending || monthly.isPending) return <Loading />
    if (summary.isError) return <ErrorMessage error={summary.error} />
    if (monthly.isError) return <ErrorMessage error={monthly.error} />

    const at = new Map(summary.data.rows.map((r) => [String(r.key), Number(r.amount)]))
    const get = (key: string) => at.get(key) ?? 0
    const methods = ["cash", "upi", "bank transfer"].map((m) => [m, get(`collected_${m}`)] as const).filter(([, v]) => v > 0)

    return (
        <>
            <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Figure label="Net sales" tone="primary" value={get("net_sales")}
                    caption={`Goods ${rupees(get("goods"))} · services ${rupees(get("services"))}`} />
                <Figure label="Collected" tone="emerald" value={get("collected")}
                    caption={methods.map(([m, v]) => `${m} ${rupees(v)}`).join(" · ") || "Nothing collected"} />
                <Figure label="Still to collect" tone="rose" value={get("dues")} caption={`As at ${shortDate(to)}`} />
                <Figure label="Earned on remedies" tone="amber" value={get("earned")} caption="Price less cost, before discounts" />
            </div>
            <div className="mb-6 grid grid-cols-3 gap-2 sm:gap-3">
                <Small label="Purchases" value={get("purchases")} hint="Bought from vendors, net of discounts" />
                <Small label="Stock in hand" value={get("stock_value")} hint="Closing stock at average cost" />
                <Small label="Used at home" value={get("home_use")} hint="Taken for own use, at cost" />
            </div>

            <Section title="Month by month">
                <div className="glass-card mb-3 p-4"><MonthlyChart rows={monthly.data.rows.map((r) => ({ month: String(r.month), net: Number(r.net), collected: Number(r.collected) }))} /></div>
                <ReportTable report={monthly.data} />
            </Section>

            <Section title="Summary for your accountant" action={<ExportMenu name="summary" from={from} to={to} />}>
                <ReportTable report={summary.data} />
            </Section>
        </>
    )
}
