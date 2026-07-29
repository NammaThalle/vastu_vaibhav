"use client"

import * as React from "react"
import { BarChart3, Boxes, CircleDollarSign, Clock, Home, LayoutDashboard, PackageCheck, ReceiptText, TrendingUp, type LucideIcon } from "lucide-react"

import { ErrorMessage, Loading, PageHeader } from "@/components/common"
import { Overview } from "@/components/reports/Overview"
import { ExportMenu } from "@/components/reports/ExportMenu"
import { PeriodPicker } from "@/components/reports/PeriodPicker"
import { ReportTable } from "@/components/ReportTable"
import { Input } from "@/components/ui/input"
import { shortDate, todayIso } from "@/lib/format"
import { periodChoices } from "@/lib/periods"
import { useReport } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Item = { name: string; label: string; icon: LucideIcon; about: string }

const GROUPS: { title: string | null; items: Item[] }[] = [
    { title: null, items: [{ name: "overview", label: "Overview", icon: LayoutDashboard, about: "" }] },
    {
        title: "Money",
        items: [
            { name: "sales", label: "Sales", icon: CircleDollarSign, about: "Every charge by date: goods, services and discounts." },
            { name: "receipts", label: "Receipts", icon: ReceiptText, about: "Every payment received, with its receipt number." },
            { name: "dues", label: "Dues", icon: Clock, about: "What each property owes at the end of the period, by how old it is." },
        ],
    },
    {
        title: "Stock and purchases",
        items: [
            { name: "purchases", label: "Purchases", icon: PackageCheck, about: "What was bought from vendors, by order date." },
            { name: "earnings", label: "Profit", icon: TrendingUp, about: "Profit on the remedies sold, month by month: what they sold for, less what they cost." },
            { name: "stock", label: "Stock", icon: Boxes, about: "Opening, received, sold, used at home and closing stock, valued at average cost." },
            { name: "home_use", label: "Used at home", icon: Home, about: "Remedies taken for your own use, valued at cost." },
        ],
    },
]

const ALL: Item[] = GROUPS.flatMap((g) => g.items)

function One({ name, from, to }: { name: string; from: string; to: string }) {
    const report = useReport(name, from, to)
    if (report.isPending) return <Loading />
    if (report.isError) return <ErrorMessage error={report.error} />
    return <ReportTable report={report.data} />
}

export default function ReportsPage() {
    const choices = React.useMemo(() => periodChoices(todayIso()), [])
    const [choice, setChoice] = React.useState(choices[0].id)
    const [custom, setCustom] = React.useState({ from: choices[0].from, to: choices[0].to })
    const [tab, setTab] = React.useState("overview")
    const period = choice === "custom" ? { ...custom, label: "Chosen dates" } : choices.find((c) => c.id === choice)!
    const valid = period.from <= period.to
    const current = ALL.find((i) => i.name === tab)!

    return (
        <>
            <PageHeader
                title="Reports"
                subtitle={`${shortDate(period.from)} to ${shortDate(period.to)}`}
                action={<PeriodPicker choices={choices} choice={choice} label={period.label} from={period.from} to={period.to} onChoice={setChoice} />}
            />

            {choice === "custom" && (
                <div className="glass-card mb-4 flex flex-wrap items-center gap-2 p-3 text-sm">
                    <span className="text-muted-foreground">From</span>
                    <Input type="date" aria-label="From" className="h-9 w-40" value={custom.from} onChange={(e) => setCustom({ ...custom, from: e.target.value })} />
                    <span className="text-muted-foreground">to</span>
                    <Input type="date" aria-label="To" className="h-9 w-40" value={custom.to} onChange={(e) => setCustom({ ...custom, to: e.target.value })} />
                </div>
            )}

            <div className="md:grid md:grid-cols-[13.5rem_1fr] md:items-start md:gap-6">
                {/* The report list: a side column on wide screens, a scrolling row on phones. */}
                <nav aria-label="Reports" className="mb-4 md:sticky md:top-20 md:mb-0">
                    <div className="-mx-4 flex gap-1 overflow-x-auto px-4 pb-1 md:hidden">
                        {ALL.map((item) => (
                            <button key={item.name} onClick={() => setTab(item.name)} aria-current={tab === item.name ? "page" : undefined}
                                className={cn("shrink-0 rounded-full border px-3.5 py-1.5 text-sm font-medium",
                                    tab === item.name ? "border-primary/40 bg-primary/10 text-primary" : "border-white/70 bg-white/40 text-muted-foreground dark:border-white/[0.08] dark:bg-white/[0.03]")}>
                                {item.label}
                            </button>
                        ))}
                    </div>
                    <div className="glass-card hidden p-2 md:block">
                        {GROUPS.map((group, index) => (
                            <div key={group.title ?? "top"} className={cn(index > 0 && "mt-2 border-t border-amber-900/10 pt-2 dark:border-white/10")}>
                                {group.title && <div className="px-3 pb-1 pt-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{group.title}</div>}
                                {group.items.map(({ name, label, icon: Icon }) => (
                                    <button key={name} onClick={() => setTab(name)} aria-current={tab === name ? "page" : undefined}
                                        className={cn("press flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm transition-colors",
                                            tab === name ? "bg-primary/10 font-medium text-primary ring-1 ring-primary/15" : "text-muted-foreground hover:bg-white/60 hover:text-foreground dark:hover:bg-white/[0.06]")}>
                                        <Icon className="h-4 w-4 shrink-0" /> {label}
                                    </button>
                                ))}
                            </div>
                        ))}
                    </div>
                </nav>

                <div className="min-w-0">
                    {!valid ? (
                        <ErrorMessage error={new Error("The end date is before the start date.")} />
                    ) : tab === "overview" ? (
                        <Overview from={period.from} to={period.to} />
                    ) : (
                        <>
                            <div className="mb-3 flex items-start justify-between gap-3">
                                <div className="min-w-0">
                                    <h2 className="flex items-center gap-2 text-lg font-semibold"><BarChart3 className="h-5 w-5 text-primary" /> {current.label}</h2>
                                    <p className="mt-0.5 text-sm text-muted-foreground">{current.about}</p>
                                </div>
                                <ExportMenu name={current.name} from={period.from} to={period.to} />
                            </div>
                            <One key={`${tab}-${period.from}-${period.to}`} name={current.name} from={period.from} to={period.to} />
                        </>
                    )}
                </div>
            </div>
        </>
    )
}
