"use client"

import { Coins, Hourglass, TrendingUp, Wallet, type LucideIcon } from "lucide-react"

import { ErrorMessage, Loading, Section } from "@/components/common"
import { ExportMenu } from "@/components/reports/ExportMenu"
import { MonthlyChart } from "@/components/reports/MonthlyChart"
import { ReportTable } from "@/components/ReportTable"
import { rupees, shortDate } from "@/lib/format"
import { useReport } from "@/lib/queries"
import { cn } from "@/lib/utils"

const METHOD_NAMES: Record<string, string> = { cash: "Cash", upi: "UPI", "bank transfer": "Bank transfer", cheque: "Cheque" }

const TONES = {
    sales: "bg-violet-500/20 text-violet-600 dark:text-violet-300",
    received: "bg-emerald-500/20 text-emerald-600 dark:text-emerald-300",
    pending: "bg-rose-500/20 text-rose-600 dark:text-rose-300",
    profit: "bg-amber-500/20 text-amber-700 dark:text-amber-300",
}

function Figure({ icon: Icon, label, value, lines, tone }: { icon: LucideIcon; label: string; value: number; lines: string[]; tone: keyof typeof TONES }) {
    return (
        <div className="glass-card p-4">
            <div className="flex h-9 items-center gap-2.5">
                <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-xl", TONES[tone])}><Icon className="h-4 w-4" /></span>
                <span className="text-[13px] font-medium leading-tight text-muted-foreground">{label}</span>
            </div>
            <div className="mt-3 text-2xl font-bold tabular-nums tracking-tight sm:text-[1.7rem]">{rupees(value)}</div>
            <div className="mt-2 space-y-0.5 text-xs text-muted-foreground">
                {lines.map((line) => <div key={line}>{line}</div>)}
            </div>
        </div>
    )
}

function Small({ label, value, hint }: { label: string; value: number; hint: string }) {
    return (
        <div className="min-w-0 px-3 py-3 sm:px-5">
            <div className="truncate text-xs text-muted-foreground">{label}</div>
            <div className="mt-0.5 text-base font-semibold tabular-nums sm:text-lg">{rupees(value)}</div>
            <div className="mt-0.5 hidden text-[11px] text-muted-foreground sm:block">{hint}</div>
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
    const methods = ["cash", "upi", "bank transfer", "cheque"].map((m) => [m, get(`collected_${m}`)] as const).filter(([, v]) => v > 0)

    return (
        <>
            <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Figure icon={TrendingUp} tone="sales" label="Sales" value={get("net_sales")}
                    lines={[`Goods ${rupees(get("goods"))}`, `Services ${rupees(get("services"))}`,
                        ...(get("discounts") ? [`After ${rupees(Math.abs(get("discounts")))} of discounts`] : [])]} />
                <Figure icon={Wallet} tone="received" label="Money received" value={get("collected")}
                    lines={methods.length ? methods.map(([m, v]) => `${METHOD_NAMES[m] ?? m} ${rupees(v)}`) : ["Nothing received"]} />
                <Figure icon={Hourglass} tone="pending" label="Money pending" value={get("dues")}
                    lines={["Not yet paid by clients", `As at ${shortDate(to)}`]} />
                <Figure icon={Coins} tone="profit" label="Profit on remedies" value={get("earned")}
                    lines={["What remedies sold for,", "less what they cost"]} />
            </div>
            <div className="glass-card mb-6 grid grid-cols-3 divide-x divide-amber-900/10 dark:divide-white/10">
                <Small label="Purchases" value={get("purchases")} hint="Bought from vendors" />
                <Small label="Stock in hand" value={get("stock_value")} hint="At average cost" />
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
