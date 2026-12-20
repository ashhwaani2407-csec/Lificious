import { useEffect, useRef, useState, type FormEvent } from "react";
import { Dumbbell, Flame, Plus, RotateCcw, Search, Trash2, Utensils } from "lucide-react";
import { api } from "../api/client";
import type { FitnessSummary, FoodPreset } from "../types";
import { getLocalTodayIso } from "../utils/date";
import { MacroBalanceBars, RadialGaugeRing } from "./Infographics";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  localToday?: string;
}

export function FitnessView({ refreshSignal, onChanged, localToday }: Props) {
  const today = localToday || getLocalTodayIso();
  const [date, setDate] = useState(today);
  const prevTodayRef = useRef(today);

  useEffect(() => {
    if (prevTodayRef.current !== today) {
      prevTodayRef.current = today;
      setDate(today);
    }
  }, [today]);
  const [summary, setSummary] = useState<FitnessSummary | null>(null);
  const [presets, setPresets] = useState<FoodPreset[]>([]);
  const [logType, setLogType] = useState<"intake" | "workout">("intake");
  const [name, setName] = useState("");
  const [calories, setCalories] = useState("");
  const [protein, setProtein] = useState("");
  const [carbs, setCarbs] = useState("");
  const [fat, setFat] = useState("");
  const [duration, setDuration] = useState("");

  const [presetName, setPresetName] = useState("");
  const [presetCal, setPresetCal] = useState("");
  const [presetProt, setPresetProt] = useState("");

  const [searchQ, setSearchQ] = useState("");
  const [onlineSearch, setOnlineSearch] = useState(false);
  const [searchResults, setSearchResults] = useState<FoodPreset[]>([]);

  async function load() {
    const [sum, pre] = await Promise.all([api.getFitnessSummary(date), api.listFoodPresets()]);
    setSummary(sum);
    setPresets(pre);
  }

  useEffect(() => {
    void load();
  }, [date, refreshSignal]);

  async function handleLogSubmit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || !calories) return;
    await api.createFitnessLog({
      log_date: date,
      log_type: logType,
      name: name.trim(),
      calories: Number(calories),
      protein_g: Number(protein || 0),
      carbs_g: Number(carbs || 0),
      fat_g: Number(fat || 0),
      duration_min: Number(duration || 0),
    });
    setName("");
    setCalories("");
    setProtein("");
    setCarbs("");
    setFat("");
    setDuration("");
    await load();
    onChanged();
  }

  async function handleAddPreset(e: FormEvent) {
    e.preventDefault();
    if (!presetName.trim() || !presetCal) return;
    await api.createFoodPreset({
      name: presetName.trim(),
      calories: Number(presetCal),
      protein_g: Number(presetProt || 0),
    });
    setPresetName("");
    setPresetCal("");
    setPresetProt("");
    await load();
  }

  async function handleFoodSearch(e: FormEvent) {
    e.preventDefault();
    if (!searchQ.trim()) return;
    const res = await api.searchFoods(searchQ.trim(), onlineSearch);
    setSearchResults(res);
  }

  if (!summary) return <div className="card">Loading fitness tracker...</div>;

  const { targets, macros_in } = summary;
  const intakePct = targets.required_calories
    ? Math.min(100, Math.round((summary.calories_in / targets.required_calories) * 100))
    : 0;

  return (
    <>
      <div className="card card-hero">
        <div className="card-header">
          <h2><Flame size={18} color="var(--amber)" /> Energy &amp; Macros</h2>
          <div className="form-row">
            <span className={`badge ${summary.on_target ? "green" : "amber"}`}>
              {summary.on_target ? "On Target" : "Active"}
            </span>
            {date !== today && (
              <button type="button" className="hint-chip" onClick={() => setDate(today)}>
                Today ({today.slice(5)})
              </button>
            )}
            <div className="field" style={{ width: 150 }}>
              <label className="field-label">Date</label>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            </div>
          </div>
        </div>

        <div className="grid-2" style={{ alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22, flexWrap: "wrap" }}>
            <RadialGaugeRing
              percent={intakePct}
              size={126}
              strokeWidth={11}
              valueText={`${summary.remaining_calories}`}
              subLabel="kcal left"
              colorStart="var(--amber)"
              colorEnd="var(--green)"
            />
            <div className="grid-2" style={{ gap: 14, flex: 1, minWidth: 200 }}>
              <div>
                <div className="kpi-label">Required ({targets.goal})</div>
                <div className="kpi-val" style={{ fontSize: "1.35rem" }}>{targets.required_calories}</div>
                <div className="kpi-sub">TDEE {targets.tdee}</div>
              </div>
              <div>
                <div className="kpi-label">Intake / Burn</div>
                <div className="kpi-val" style={{ fontSize: "1.35rem" }}>{summary.calories_in}</div>
                <div className="kpi-sub">Burned {summary.calories_burned} kcal</div>
              </div>
            </div>
          </div>

          <MacroBalanceBars
            items={[
              { label: "Protein", current: macros_in.protein_g, target: targets.protein_target_g, color: "var(--accent)" },
              { label: "Carbs", current: macros_in.carbs_g, target: targets.carbs_target_g, color: "var(--cyan)" },
              { label: "Fat", current: macros_in.fat_g, target: targets.fat_target_g, color: "var(--amber)" },
            ]}
          />
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3><Utensils size={16} color="var(--cyan)" /> Quick Log</h3>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setName("");
                setCalories("");
                setProtein("");
                setCarbs("");
                setFat("");
                setDuration("");
              }}
            >
              <RotateCcw size={13} /> Reset
            </button>
          </div>
          <form onSubmit={handleLogSubmit} className="list">
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Type</label>
                <select value={logType} onChange={(e) => setLogType(e.target.value as "intake" | "workout")}>
                  <option value="intake">Meal</option>
                  <option value="workout">Workout</option>
                </select>
              </div>
              <div className="field" style={{ gridColumn: "span 2" }}>
                <label className="field-label">{logType === "intake" ? "Meal" : "Activity"}</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={logType === "intake" ? "Paneer Bowl" : "5K Run"}
                />
              </div>
              <div className="field">
                <label className="field-label">Kcal</label>
                <input type="number" value={calories} onChange={(e) => setCalories(e.target.value)} placeholder="450" />
              </div>
            </div>

            <div className="field-grid">
              {logType === "intake" ? (
                <>
                  <div className="field">
                    <label className="field-label">Protein (g)</label>
                    <input type="number" value={protein} onChange={(e) => setProtein(e.target.value)} placeholder="0" />
                  </div>
                  <div className="field">
                    <label className="field-label">Carbs (g)</label>
                    <input type="number" value={carbs} onChange={(e) => setCarbs(e.target.value)} placeholder="0" />
                  </div>
                  <div className="field">
                    <label className="field-label">Fat (g)</label>
                    <input type="number" value={fat} onChange={(e) => setFat(e.target.value)} placeholder="0" />
                  </div>
                </>
              ) : (
                <div className="field">
                  <label className="field-label">Minutes</label>
                  <input type="number" value={duration} onChange={(e) => setDuration(e.target.value)} placeholder="30" />
                </div>
              )}
              <div className="field">
                <label className="field-label">&nbsp;</label>
                <button className="btn btn-sm" type="submit"><Plus size={14} /> Log</button>
              </div>
            </div>
          </form>

          <div className="card-header" style={{ marginTop: 18 }}>
            <h3>Logs · {date}</h3>
          </div>
          <div className="list">
            {[...summary.intake_logs, ...summary.workout_logs].map((log) => (
              <div key={log.id} className="list-item">
                <div>
                  <span className={`badge ${log.log_type === "workout" ? "green" : "accent"}`}>
                    {log.log_type === "workout" ? <Dumbbell size={12} /> : <Utensils size={12} />} {log.log_type}
                  </span>{" "}
                  <strong>{log.name}</strong>
                  <div className="mono kpi-sub">
                    {log.calories} kcal
                    {log.log_type === "intake" ? ` · P ${log.protein_g}g C ${log.carbs_g}g F ${log.fat_g}g` : ` · ${log.duration_min}m`}
                  </div>
                </div>
                <button className="btn btn-danger btn-sm" onClick={() => api.deleteFitnessLog(log.id).then(() => { void load(); onChanged(); })}>
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3>1-Click Presets</h3>
          </div>
          <form onSubmit={handleAddPreset} className="field-grid" style={{ marginBottom: 12 }}>
            <div className="field" style={{ gridColumn: "span 2" }}>
              <label className="field-label">Meal</label>
              <input value={presetName} onChange={(e) => setPresetName(e.target.value)} placeholder="Oats + Whey" />
            </div>
            <div className="field">
              <label className="field-label">Kcal</label>
              <input type="number" value={presetCal} onChange={(e) => setPresetCal(e.target.value)} placeholder="400" />
            </div>
            <div className="field">
              <label className="field-label">Protein</label>
              <input type="number" value={presetProt} onChange={(e) => setPresetProt(e.target.value)} placeholder="25" />
            </div>
            <div className="field">
              <label className="field-label">&nbsp;</label>
              <button className="btn btn-sm" type="submit">Save</button>
            </div>
          </form>

          <div className="list" style={{ marginBottom: 18 }}>
            {presets.length === 0 ? (
              <div className="kpi-sub">Save repeat meals for 1-click daily logging.</div>
            ) : (
              presets.map((p) => (
                <div key={p.id} className="list-item">
                  <span>
                    <strong>{p.name}</strong> <span className="mono kpi-sub">({p.calories} kcal · {p.protein_g}g P)</span>
                  </span>
                  <button className="btn btn-sm" onClick={() => api.logFoodPreset(p.id, 1).then(() => { void load(); onChanged(); })}>
                    +1 Log
                  </button>
                </div>
              ))
            )}
          </div>

          <div className="card-header">
            <h3>Food Lookup</h3>
          </div>
          <form onSubmit={handleFoodSearch} className="field-grid" style={{ marginBottom: 10 }}>
            <div className="field" style={{ gridColumn: "span 2" }}>
              <label className="field-label">Query</label>
              <input value={searchQ} onChange={(e) => setSearchQ(e.target.value)} placeholder="Greek yogurt" />
            </div>
            <div className="field">
              <label className="field-label">Source</label>
              <label className="badge" style={{ cursor: "pointer", padding: "7px 10px" }}>
                <input type="checkbox" checked={onlineSearch} onChange={(e) => setOnlineSearch(e.target.checked)} /> Web DB
              </label>
            </div>
            <div className="field">
              <label className="field-label">&nbsp;</label>
              <button className="btn btn-ghost btn-sm" type="submit"><Search size={14} /> Find</button>
            </div>
          </form>
          <div className="list">
            {searchResults.map((r, i) => (
              <div key={`${r.name}-${i}`} className="list-item">
                <span>
                  {r.name} <span className="kpi-sub">({r.calories} kcal / {r.serving_label})</span>
                </span>
                <button
                  className="btn btn-sm"
                  onClick={() =>
                    api
                      .createFitnessLog({
                        log_date: date,
                        log_type: "intake",
                        name: r.name,
                        calories: r.calories,
                        protein_g: r.protein_g,
                        carbs_g: r.carbs_g,
                        fat_g: r.fat_g,
                      })
                      .then(() => { void load(); onChanged(); })
                  }
                >
                  Log
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
