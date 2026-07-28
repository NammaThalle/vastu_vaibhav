"use client"

import * as React from "react"
import Link from "next/link"
import { ChevronLeft, Download, FileText } from "lucide-react"

import { ErrorMessage, Loading, PageHeader, Section } from "@/components/common"
import { ReportTable } from "@/components/ReportTable"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { todayIso } from "@/lib/format"
import { periodChoices } from "@/lib/periods"
import { useReport } from "@/lib/queries"
import { cn } from "@/lib/utils"

const TABS = [
    { name: "summary", label: "Summary", extra: "monthly" },
    { name: "sales", label: "Sales" },
    { name: "receipts", label: "Receipts" },
    { name: "dues", label: "Dues" },
    { name: "purchases", label: "Purchases" },
    { name: "earnings", label: "Earnings" },
    { name: "stock", label: "Stock" },
    { name: "home_use", label: "Used at home" },
] as const

function Show({ name, from, to, title }: { name: string; from: string; to: string; title?: string }) {
    const report = useReport(name, from, to)
    if (report.isPending) return <Loading />
    if (report.isError) return <ErrorMessage error={report.error} />
    const link = (format: "pdf" | "csv") => `/api/v1/reports/${name}?from=${from}&to=${to}&format=${format}`
    return (
        <Section
            title={title ?? report.data.title}
            action={
                <div className="flex gap-2">
                    <Button asChild size="sm" variant="outline"><a href={link("pdf")} target="_blank" rel="noreferrer"><FileText className="mr-1 h-4 w-4" /> PDF</a></Button>
                    <Button asChild size="sm" variant="outline"><a href={link("csv")} download><Download className="mr-1 h-4 w-4" /> CSV</a></Button>
                </div>
            }
        >
            <ReportTable report={report.data} />
        </Section>
    )
}

export default function ReportsPage() {
    const choices = React.useMemo(() => periodChoices(todayIso()), [])
    const [choice, setChoice] = React.useState(choices[0].id)
    const [custom, setCustom] = React.useState({ from: choices[0].from, to: choices[0].to })
    const [tab, setTab] = React.useState<(typeof TABS)[number]["name"]>("summary")
    const period = choice === "custom" ? custom : choices.find((c) => c.id === choice)!
    const valid = period.from <= period.to
    const current = TABS.find((t) => t.name === tab)!

    return (
        <>
            <Link href="/" className="mb-2 inline-flex items-center text-sm text-muted-foreground"><ChevronLeft className="h-4 w-4" /> Home</Link>
            <PageHeader title="Reports" subtitle="Sales count on the charge date and collections on the payment date. Each report downloads as PDF or CSV." />

            <div className="mb-3 flex flex-wrap items-center gap-2">
                {[...choices, { id: "custom", label: "Dates" }].map((c) => (
                    <button key={c.id} onClick={() => setChoice(c.id)}
                        className={cn("press rounded-full border px-3 py-1 text-sm", choice === c.id ? "border-primary/50 bg-primary/10 font-medium" : "border-white/70 bg-white/40 dark:border-white/[0.08] dark:bg-white/[0.03]")}>
                        {c.label}
                    </button>
                ))}
                {choice === "custom" && (
                    <span className="flex items-center gap-2">
                        <Input type="date" aria-label="From" className="h-9 w-40" value={custom.from} onChange={(e) => setCustom({ ...custom, from: e.target.value })} />
                        to
                        <Input type="date" aria-label="To" className="h-9 w-40" value={custom.to} onChange={(e) => setCustom({ ...custom, to: e.target.value })} />
                    </span>
                )}
            </div>

            <div className="mb-4 flex gap-1 overflow-x-auto rounded-lg bg-secondary p-1">
                {TABS.map((t) => (
                    <button key={t.name} onClick={() => setTab(t.name)}
                        className={cn("shrink-0 rounded-md px-3 py-2 text-sm font-medium", tab === t.name ? "bg-background shadow-sm" : "text-muted-foreground")}>
                        {t.label}
                    </button>
                ))}
            </div>

            {!valid ? (
                <ErrorMessage error={new Error("The end date is before the start date.")} />
            ) : (
                <>
                    <Show key={`${tab}-${period.from}-${period.to}`} name={current.name} from={period.from} to={period.to} />
                    {"extra" in current && <Show name={current.extra} from={period.from} to={period.to} />}
                </>
            )}
        </>
    )
}
