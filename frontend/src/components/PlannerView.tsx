import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Calendar as CalIcon,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Circle,
  Plus,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import type { HolidayItem, PlannerItem } from "../types";
import { getLocalTodayIso } from "../utils/date";
import { RadialGaugeRing } from "./Infographics";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  localToday?: string;
}

const HOLIDAY_BADGE: Record<HolidayItem["holiday_type"], { label: string; cls: string }> = {
  national: { label: "Public", cls: "rose" },
  festival: { label: "Festival", cls: "amber" },
  observance: { label: "Observance", cls: "violet" },
  personal: { label: "Day Off", cls: "teal" },
};

export function PlannerView({ refreshSignal, onChanged, localToday }: Props) {
  const today = localToday || getLocalTodayIso();
  const [selectedDate, setSelectedDate] = useState(today);
  const prevTodayRef = useRef(today);

  useEffect(() => {
    if (prevTodayRef.current !== today) {
      prevTodayRef.current = today;
      setSelectedDate(today);
    }
  }, [today]);
  const [monthOffset, setMonthOffset] = useState(0);
  const [items, setItems] = useState<PlannerItem[]>([]);
  const [holidays, setHolidays] = useState<HolidayItem[]>([]);

  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<"low" | "medium" | "high">("medium");
  const [itemKind, setItemKind] = useState<"task" | "event">("task");
  const [timeStr, setTimeStr] = useState("");
  const [recurrence, setRecurrence] = useState<"" | "daily" | "weekly" | "monthly">("");

  const [showHolidayForm, setShowHolidayForm] = useState(false);
  const [holName, setHolName] = useState("");
  const [holType, setHolType] = useState<HolidayItem["holiday_type"]>("personal");

  const viewMonth = useMemo(() => {
    const d = new Date();
    d.setDate(1);
    d.setMonth(d.getMonth() + monthOffset);
    return d;
  }, [monthOffset]);

  const monthStart = `${viewMonth.getFullYear()}-${String(viewMonth.getMonth() + 1).padStart(2, "0")}-01`;
  const daysInMonth = new Date(viewMonth.getFullYear(), viewMonth.getMonth() + 1, 0).getDate();
  const monthEnd = `${viewMonth.getFullYear()}-${String(viewMonth.getMonth() + 1).padStart(2, "0")}-${String(daysInMonth).padStart(2, "0")}`;

  async function load() {
    const [scheduled, backlog, hols] = await Promise.all([
      api.listPlannerItems(monthStart, monthEnd),
      api.listPlannerItems(undefined, undefined),
      api.listHolidays(monthStart, monthEnd),
    ]);
    const map = new Map<string, PlannerItem>();
    [...scheduled, ...backlog].forEach((i) => map.set(i.id, i));
    setItems(Array.from(map.values()));
    setHolidays(hols);
  }

  useEffect(() => {
    void load();
  }, [monthStart, monthEnd, refreshSignal]);

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    const start_at = timeStr ? `${selectedDate}T${timeStr}:00` : null;
    await api.createPlannerItem({
      title: title.trim(),
      priority,
      due_date: selectedDate,
      start_at,
      is_event: itemKind === "event",
      recurrence_rule: recurrence || null,
    });
    setTitle("");
    setTimeStr("");
    await load();
    onChanged();
  }

  function resetTaskForm() {
    setTitle("");
    setPriority("medium");
    setItemKind("task");
    setTimeStr("");
    setRecurrence("");
  }

  async function handleAddHoliday(e: FormEvent) {
    e.preventDefault();
    if (!holName.trim()) return;
    await api.createHoliday({
      holiday_date: selectedDate,
      name: holName.trim(),
      holiday_type: holType,
    });
    setHolName("");
    setShowHolidayForm(false);
    await load();
  }

  async function toggleDone(item: PlannerItem) {
    await api.patchPlannerItem(item.id, { status: item.status === "done" ? "pending" : "done" });
    await load();
    onChanged();
  }

  async function removeItem(id: string) {
    await api.deletePlannerItem(id);
    await load();
    onChanged();
  }

  const itemDateOf = (i: PlannerItem) => i.due_date || (i.start_at ? i.start_at.slice(0, 10) : null);

  const dayItems = items.filter((i) => itemDateOf(i) === selectedDate);
  const dayDone = dayItems.filter((i) => i.status === "done").length;
  const dayPct = dayItems.length > 0 ? Math.round((dayDone / dayItems.length) * 100) : 100;
  const dayHolidays = holidays.filter((h) => h.holiday_date === selectedDate);
  const backlogItems = items.filter((i) => !i.due_date && !i.start_at && i.status !== "done");

  const activeDatesInMonth = useMemo(() => {
    const grouped = new Map<string, { tasks: number; events: number }>();
    for (const item of items) {
      const d = itemDateOf(item);
      if (!d || d < monthStart || d > monthEnd) continue;
      const entry = grouped.get(d) ?? { tasks: 0, events: 0 };
      if (item.is_event) entry.events += 1;
      else entry.tasks += 1;
      grouped.set(d, entry);
    }
    return Array.from(grouped.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [items, monthStart, monthEnd]);

  const firstWeekday = new Date(viewMonth.getFullYear(), viewMonth.getMonth(), 1).getDay();
  const calCells: Array<string | null> = Array(firstWeekday).fill(null);
  for (let day = 1; day <= daysInMonth; day++) {
    calCells.push(
      `${viewMonth.getFullYear()}-${String(viewMonth.getMonth() + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`
    );
  }

  return (
    <div className="grid-2">
      <div className="card">
        <div className="card-header">
          <div>
            <h2>Agenda · {selectedDate}</h2>
            <span className="kpi-sub">{dayDone} of {dayItems.length} completed</span>
          </div>
          <div className="form-row">
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetTaskForm} title="Reset fields">
              <RotateCcw size={13} /> Reset
            </button>
            <RadialGaugeRing percent={dayPct} size={56} strokeWidth={6} valueText={`${dayPct}%`} />
          </div>
        </div>

        <form onSubmit={handleAdd} className="list" style={{ marginBottom: 16 }}>
          <div className="field-grid">
            <div className="field" style={{ gridColumn: "span 2" }}>
              <label className="field-label">Title</label>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Task or event..." />
            </div>
            <div className="field">
              <label className="field-label">Type</label>
              <select value={itemKind} onChange={(e) => setItemKind(e.target.value as "task" | "event")}>
                <option value="task">Task</option>
                <option value="event">Event</option>
              </select>
            </div>
          </div>

          <div className="field-grid">
            <div className="field">
              <label className="field-label">Priority</label>
              <select value={priority} onChange={(e) => setPriority(e.target.value as "low" | "medium" | "high")}>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <div className="field">
              <label className="field-label">Time</label>
              <input type="time" value={timeStr} onChange={(e) => setTimeStr(e.target.value)} />
            </div>
            <div className="field">
              <label className="field-label">Repeat</label>
              <select value={recurrence} onChange={(e) => setRecurrence(e.target.value as "" | "daily" | "weekly" | "monthly")}>
                <option value="">None</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </div>
            <div className="field">
              <label className="field-label">&nbsp;</label>
              <button className="btn btn-sm" type="submit"><Plus size={14} /> Add</button>
            </div>
          </div>
        </form>

        {dayHolidays.length > 0 && (
          <div className="list" style={{ marginBottom: 12 }}>
            {dayHolidays.map((h) => {
              const meta = HOLIDAY_BADGE[h.holiday_type];
              return (
                <div key={h.id} className="list-item">
                  <div>
                    <span className={`badge ${meta.cls}`}>{meta.label}</span> <strong>{h.name}</strong>
                  </div>
                  {h.source === "custom" && (
                    <button className="btn btn-danger btn-sm" onClick={() => api.deleteHoliday(h.id).then(() => { void load(); })}>
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}

        <div className="list">
          {dayItems.length === 0 ? (
            <div className="kpi-sub">Nothing scheduled for {selectedDate}.</div>
          ) : (
            dayItems.map((item) => (
              <div key={item.id} className="list-item">
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <button
                    type="button"
                    onClick={() => toggleDone(item)}
                    style={{ background: "none", border: "none", cursor: "pointer", padding: 0, display: "flex" }}
                  >
                    {item.status === "done" ? (
                      <CheckCircle2 size={18} color="var(--green)" />
                    ) : (
                      <Circle size={18} color="var(--muted)" />
                    )}
                  </button>
                  <div>
                    <div style={{ textDecoration: item.status === "done" ? "line-through" : "none" }}>{item.title}</div>
                    <div className="kpi-sub">
                      {item.is_event ? "Event" : "Task"}
                      {item.start_at ? ` · ${item.start_at.slice(11, 16)}` : ""}
                      {item.recurrence_rule ? ` · ${item.recurrence_rule}` : ""}
                    </div>
                  </div>
                </div>
                <div className="form-row">
                  <span className={`badge ${item.priority === "high" ? "red" : item.priority === "medium" ? "amber" : ""}`}>
                    {item.priority}
                  </span>
                  <button className="btn btn-danger btn-sm" onClick={() => removeItem(item.id)}>
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {backlogItems.length > 0 && (
          <>
            <div className="card-header" style={{ marginTop: 18 }}>
              <h3>Backlog</h3>
            </div>
            <div className="list">
              {backlogItems.map((b) => (
                <div key={b.id} className="list-item">
                  <span>{b.title}</span>
                  <button
                    className="btn btn-ghost btn-sm"
                    onClick={() => api.patchPlannerItem(b.id, { due_date: selectedDate }).then(load)}
                  >
                    Move {selectedDate.slice(5)}
                  </button>
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="card">
        <div className="cal-top-controls">
          <h2
            style={{ margin: 0, fontSize: "1rem", display: "inline-flex", alignItems: "center", gap: 7, cursor: "pointer" }}
            onClick={() => {
              setMonthOffset(0);
              setSelectedDate(today);
            }}
            title="Jump to today"
          >
            <CalIcon size={16} color="var(--accent)" />
            {viewMonth.toLocaleString("en-US", { month: "long", year: "numeric" })}
          </h2>

          <div className="cal-nav-cluster" style={{ flexWrap: "nowrap" }}>
            <select
              value={activeDatesInMonth.some(([d]) => d === selectedDate) ? selectedDate : ""}
              onChange={(e) => {
                if (e.target.value) setSelectedDate(e.target.value);
              }}
              aria-label="Dates with tasks or events"
              style={{ width: 175 }}
            >
              <option value="">
                {activeDatesInMonth.length === 0
                  ? "No scheduled dates"
                  : `Scheduled (${activeDatesInMonth.length})`}
              </option>
              {activeDatesInMonth.map(([d, counts]) => (
                <option key={d} value={d}>
                  {Number(d.slice(8))} {viewMonth.toLocaleString("en-US", { month: "short" })} — {counts.tasks + counts.events} {counts.events > 0 ? "event" : "task"}
                </option>
              ))}
            </select>

            <div className="form-row" style={{ gap: 4, flexShrink: 0, flexWrap: "nowrap" }}>
              <button type="button" className="btn-icon" aria-label="Previous month" onClick={() => setMonthOffset((m) => m - 1)}>
                <ChevronLeft size={16} />
              </button>
              <button type="button" className="btn-icon" aria-label="Next month" onClick={() => setMonthOffset((m) => m + 1)}>
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        </div>

        <div className="cal-grid" style={{ marginBottom: 6 }}>
          {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((wd) => (
            <div key={wd} className="kpi-label" style={{ textAlign: "center" }}>{wd}</div>
          ))}
        </div>

        <div className="cal-grid">
          {calCells.map((d, idx) => {
            if (!d) return <div key={`empty-${idx}`} />;

            const dayEntries = items.filter((i) => itemDateOf(i) === d);
            const dayHols = holidays.filter((h) => h.holiday_date === d);
            const hasEvents = dayEntries.some((i) => i.is_event);
            const tasksOnly = dayEntries.filter((i) => !i.is_event);
            const hasPendingTasks = tasksOnly.some((t) => t.status !== "done");
            const allTasksDone = tasksOnly.length > 0 && !hasPendingTasks;

            const primaryHol = dayHols[0];
            const classes = ["cal-day"];
            if (primaryHol) classes.push(`hol-${primaryHol.holiday_type}`);
            if (hasEvents) classes.push("has-events");
            else if (hasPendingTasks) classes.push("has-tasks");
            else if (allTasksDone) classes.push("all-done");
            if (d === selectedDate) classes.push("selected");

            const tooltipParts = [
              ...dayHols.map((h) => `${HOLIDAY_BADGE[h.holiday_type].label}: ${h.name}`),
              ...dayEntries.map((i) => `${i.is_event ? "Event" : "Task"}: ${i.title}`),
            ];

            return (
              <div key={d} className={classes.join(" ")} onClick={() => setSelectedDate(d)} title={tooltipParts.join("\n") || d}>
                <div className="cal-day-top">
                  <span className={`cal-day-num ${d === today ? "today-pill" : ""}`}>{Number(d.slice(8))}</span>
                  {primaryHol && <span className={`dot dot-${primaryHol.holiday_type}`} />}
                </div>
                <div className="cal-dots">
                  {hasEvents && <span className="dot dot-event" />}
                  {hasPendingTasks && <span className="dot dot-task" />}
                  {allTasksDone && <span className="dot dot-done" />}
                </div>
              </div>
            );
          })}
        </div>

        <div className="cal-legend">
          <span className="legend-item"><span className="dot dot-national" /> Public</span>
          <span className="legend-item"><span className="dot dot-festival" /> Festival</span>
          <span className="legend-item"><span className="dot dot-observance" /> Observance</span>
          <span className="legend-item"><span className="dot dot-personal" /> Day Off</span>
          <span className="legend-item"><span className="dot dot-event" /> Event</span>
          <span className="legend-item"><span className="dot dot-task" /> Task</span>
          <span className="legend-item"><span className="dot dot-done" /> Done</span>
          <button type="button" className="hint-chip" style={{ marginLeft: "auto" }} onClick={() => setShowHolidayForm((s) => !s)}>
            {showHolidayForm ? "Close" : "+ Holiday"}
          </button>
        </div>

        {showHolidayForm && (
          <form onSubmit={handleAddHoliday} className="field-grid" style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
            <div className="field">
              <label className="field-label">Holiday</label>
              <input value={holName} onChange={(e) => setHolName(e.target.value)} placeholder={`On ${selectedDate}`} />
            </div>
            <div className="field">
              <label className="field-label">Category</label>
              <select value={holType} onChange={(e) => setHolType(e.target.value as HolidayItem["holiday_type"])}>
                <option value="personal">Day Off</option>
                <option value="national">Public</option>
                <option value="festival">Festival</option>
                <option value="observance">Observance</option>
              </select>
            </div>
            <div className="field">
              <label className="field-label">&nbsp;</label>
              <button className="btn btn-sm" type="submit"><Plus size={14} /> Save</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
