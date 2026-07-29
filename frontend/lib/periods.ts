/** Periods for reports, in whole days with no time zone: YYYY-MM-DD strings. */

const pad = (n: number) => String(n).padStart(2, "0")
const iso = (y: number, m: number, d: number) => `${y}-${pad(m)}-${pad(d)}`
const lastDay = (y: number, m: number) => new Date(y, m, 0).getDate()

export type Period = { id: string; label: string; name: string; from: string; to: string }

/** Indian financial year (April to March) starting in the given calendar year. */
function financialYear(startYear: number, today: string): Period {
    const to = iso(startYear + 1, 3, 31)
    const name = `FY ${startYear}-${pad((startYear + 1) % 100)}`
    return { id: `fy${startYear}`, label: name, name, from: iso(startYear, 4, 1), to: today < to ? today : to }
}

/** The choices on the Reports page, as they stand on the given day. */
export function periodChoices(today: string): Period[] {
    const [y, m] = today.split("-").map(Number)
    const fyStart = m >= 4 ? y : y - 1
    const prevMonth = m === 1 ? { y: y - 1, m: 12 } : { y, m: m - 1 }
    const monthName = (year: number, month: number) => new Date(year, month - 1, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" })
    return [
        { id: "month", label: "This month", name: monthName(y, m), from: iso(y, m, 1), to: today },
        { id: "last-month", label: "Last month", name: monthName(prevMonth.y, prevMonth.m), from: iso(prevMonth.y, prevMonth.m, 1), to: iso(prevMonth.y, prevMonth.m, lastDay(prevMonth.y, prevMonth.m)) },
        { ...financialYear(fyStart, today), label: "This FY" },
        { ...financialYear(fyStart - 1, iso(fyStart, 3, 31)), label: "Last FY" },
    ]
}
