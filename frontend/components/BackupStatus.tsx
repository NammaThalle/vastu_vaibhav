"use client"

import { DatabaseBackup } from "lucide-react"

import { Section } from "@/components/common"
import { ago } from "@/lib/format"
import { useBackupStatus } from "@/lib/queries"
import { cn } from "@/lib/utils"

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })

/** Settings: when the last backup was made and whether a restore of it was proven. Hidden when the
 *  server does not expose its backup folder (a developer machine). */
export function BackupStatus() {
    const status = useBackupStatus()
    if (!status.data?.enabled) return null
    const s = status.data
    const healthy = s.problem === null
    return (
        <Section title="Backups">
            <div className="glass-card space-y-2 p-4 text-sm">
                <div className="flex items-center gap-2.5">
                    <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-xl", healthy ? "bg-emerald-500/20 text-emerald-600 dark:text-emerald-300" : "bg-rose-500/20 text-rose-600 dark:text-rose-300")}>
                        <DatabaseBackup className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                        <div className="font-medium">{healthy ? "Backups are healthy" : "Backups need attention"}</div>
                        {s.problem && <div className="text-rose-600 dark:text-rose-300">{s.problem}</div>}
                    </div>
                </div>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-muted-foreground">
                    <dt>Last backup</dt>
                    <dd className="text-foreground">{s.last_backup_at ? `${when(s.last_backup_at)} (${ago(s.last_backup_at)})` : "None yet"}</dd>
                    <dt>Restore check</dt>
                    <dd className="text-foreground">
                        {s.restore_checked_at ? `${s.restore_ok ? "Passed" : "Failed"} ${ago(s.restore_checked_at)}` : "Not run yet"}
                    </dd>
                    <dt>Kept here</dt>
                    <dd className="text-foreground">{s.snapshots} daily snapshot{s.snapshots === 1 ? "" : "s"}, copied to the NAS every night</dd>
                </dl>
            </div>
        </Section>
    )
}
