"use client"

import { Empty } from "@/components/common"
import type { Report } from "@/lib/api/client"
import { rupees, shortDate } from "@/lib/format"
import { cn } from "@/lib/utils"

type Column = Report["columns"][number]

function cell(column: Column, value: unknown): string {
    if (value === null || value === undefined || value === "") return ""
    if (column.kind === "money") return rupees(Number(value))
    if (column.kind === "date") return shortDate(String(value))
    if (column.kind === "month") return new Date(Number(String(value).slice(0, 4)), Number(String(value).slice(5, 7)) - 1, 1).toLocaleDateString("en-IN", { month: "short", year: "numeric" })
    return String(value)
}

/** One report as a table: columns by kind, a totals row, and the notes that explain how it was worked out. */
export function ReportTable({ report }: { report: Report }) {
    const numeric = (c: Column) => c.kind === "money" || c.kind === "int"
    return (
        <div>
            {report.rows.length === 0 ? (
                <Empty>Nothing in this period.</Empty>
            ) : (
                <div className="glass-card overflow-x-auto">
                    <table className="w-full min-w-max text-sm">
                        <thead>
                            <tr className="border-b border-amber-900/10 text-xs uppercase tracking-wide text-muted-foreground dark:border-white/10">
                                {report.columns.map((c) => (
                                    <th key={c.key} className={cn("px-3 py-2 font-semibold", numeric(c) ? "text-right" : "text-left")}>{c.label}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-amber-900/5 dark:divide-white/[0.06]">
                            {report.rows.map((row, index) => (
                                <tr key={index}>
                                    {report.columns.map((c) => (
                                        <td key={c.key} className={cn("px-3 py-1.5", numeric(c) && "text-right tabular-nums")}>{cell(c, row[c.key])}</td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                        {Object.keys(report.totals).length > 0 && (
                            <tfoot>
                                <tr className="border-t-2 border-amber-900/20 font-semibold dark:border-white/20">
                                    {report.columns.map((c, i) => (
                                        <td key={c.key} className={cn("px-3 py-2", numeric(c) && "text-right tabular-nums")}>
                                            {i === 0 ? "Total" : cell(c, report.totals[c.key])}
                                        </td>
                                    ))}
                                </tr>
                            </tfoot>
                        )}
                    </table>
                </div>
            )}
            {report.notes.length > 0 && (
                <ul className="mt-2 space-y-0.5 px-1 text-xs text-muted-foreground">
                    {report.notes.map((note) => <li key={note}>{note}</li>)}
                </ul>
            )}
        </div>
    )
}
