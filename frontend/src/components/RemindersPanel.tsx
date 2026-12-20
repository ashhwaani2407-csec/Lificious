import { useEffect, useMemo, useRef, useState } from "react";
import { Bell, BellRing, CheckCircle2, Clock } from "lucide-react";
import { api } from "../api/client";
import type { DashboardToday, PlannerItem } from "../types";

export interface ReminderEntry {
  item: PlannerItem;
  kind: "overdue" | "soon" | "today";
  badgeText: string;
}

export function buildReminders(planner: DashboardToday["planner"] | undefined, nowMs: number): ReminderEntry[] {
  if (!planner) return [];
  const entries: ReminderEntry[] = [];

  for (const ov of planner.overdue) {
    if (ov.status === "done") continue;
    entries.push({
      item: ov,
      kind: "overdue",
      badgeText: `Overdue (${ov.due_date})`,
    });
  }

  const todayAll = [...planner.events_today, ...planner.tasks_today].filter((i) => i.status !== "done");
  for (const item of todayAll) {
    if (item.start_at) {
      const startMs = new Date(item.start_at).getTime();
      const diffMin = Math.round((startMs - nowMs) / 60000);
      if (diffMin <= 60 && diffMin >= -15) {
        const label =
          diffMin > 0 ? `In ${diffMin}m (${item.start_at.slice(11, 16)})` : `Now (${item.start_at.slice(11, 16)})`;
        entries.push({ item, kind: "soon", badgeText: label });
        continue;
      }
      entries.push({ item, kind: "today", badgeText: item.start_at.slice(11, 16) });
    } else {
      entries.push({ item, kind: "today", badgeText: "Due today" });
    }
  }

  const order = { soon: 0, overdue: 1, today: 2 };
  entries.sort((a, b) => order[a.kind] - order[b.kind]);
  return entries;
}

interface Props {
  planner: DashboardToday["planner"] | undefined;
  onRefresh: () => void;
  onOpenPlanner: () => void;
}

export function RemindersPanel({ planner, onRefresh, onOpenPlanner }: Props) {
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [alertsEnabled, setAlertsEnabled] = useState(
    () => typeof Notification !== "undefined" && Notification.permission === "granted"
  );
  const notifiedIds = useRef<Set<string>>(new Set());

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 30000);
    return () => window.clearInterval(timer);
  }, []);

  const reminders = useMemo(() => buildReminders(planner, nowMs), [planner, nowMs]);

  useEffect(() => {
    if (!alertsEnabled || typeof Notification === "undefined" || Notification.permission !== "granted") return;
    for (const r of reminders) {
      if (r.kind === "soon" && !notifiedIds.current.has(r.item.id)) {
        notifiedIds.current.add(r.item.id);
        new Notification(`LifeOS Reminder: ${r.item.title}`, {
          body: `${r.item.is_event ? "Event" : "Task"} · ${r.badgeText}`,
        });
      }
    }
  }, [reminders, alertsEnabled]);

  async function enableDesktopAlerts() {
    if (typeof Notification === "undefined") return;
    const perm = await Notification.requestPermission();
    setAlertsEnabled(perm === "granted");
  }

  async function markDone(id: string) {
    await api.patchPlannerItem(id, { status: "done" });
    onRefresh();
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, borderTop: "1px solid var(--border)", paddingTop: 14 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: "0.88rem" }}>
          <Bell size={15} color="var(--amber)" />
          Reminders
          <span className={`badge ${reminders.length > 0 ? "amber" : ""}`}>{reminders.length}</span>
        </span>
        {typeof Notification !== "undefined" && !alertsEnabled && (
          <button type="button" className="hint-chip" onClick={enableDesktopAlerts}>
            <BellRing size={11} /> Notify
          </button>
        )}
      </div>

      <div className="list" style={{ maxHeight: 280, overflowY: "auto" }}>
        {reminders.length === 0 ? (
          <div className="kpi-sub">All caught up! No pending tasks or upcoming events.</div>
        ) : (
          reminders.slice(0, 6).map(({ item, kind, badgeText }) => (
            <div key={item.id} className="list-item" style={{ padding: "8px 10px" }}>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontSize: "0.82rem", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {item.title}
                </div>
                <span className={`badge ${kind === "overdue" ? "red" : kind === "soon" ? "amber" : "cyan"}`}>
                  <Clock size={10} /> {badgeText}
                </span>
              </div>
              <button
                type="button"
                className="btn-icon"
                title="Mark done"
                onClick={() => markDone(item.id)}
              >
                <CheckCircle2 size={14} color="var(--green)" />
              </button>
            </div>
          ))
        )}
      </div>

      {reminders.length > 0 && (
        <button type="button" className="btn btn-ghost btn-sm" onClick={onOpenPlanner}>
          View all in Planner
        </button>
      )}
    </div>
  );
}
