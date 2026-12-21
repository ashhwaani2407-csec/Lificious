import { useEffect, useState, type FormEvent } from "react";
import { Lock, Plus, RotateCcw, Search, Sparkles, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { WeirdEntry, WeirdFieldDef, WeirdTracker } from "../types";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
}

export function WeirdView({ refreshSignal, onChanged }: Props) {
  const [trackers, setTrackers] = useState<WeirdTracker[]>([]);
  const [entries, setEntries] = useState<WeirdEntry[]>([]);
  const [selectedTrackerId, setSelectedTrackerId] = useState<string>("");
  const [tagFilter, setTagFilter] = useState("");
  const [searchQ, setSearchQ] = useState("");

  const [title, setTitle] = useState("");
  const [fieldValues, setFieldValues] = useState<Record<string, unknown>>({});
  const [rawNote, setRawNote] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [encryptEntry, setEncryptEntry] = useState(false);

  const [trName, setTrName] = useState("");
  const [trFieldsText, setTrFieldsText] = useState("rating:rating, note:text");
  const [trEncrypt, setTrEncrypt] = useState(false);

  async function load() {
    const [trList, enList] = await Promise.all([
      api.listTrackers(),
      api.listWeirdEntries(tagFilter.trim() || undefined, searchQ.trim() || undefined),
    ]);
    setTrackers(trList);
    setEntries(enList);
    if (!selectedTrackerId && trList.length > 0) {
      setSelectedTrackerId(trList[0].id);
      setEncryptEntry(trList[0].encrypt_entries);
    }
  }

  useEffect(() => {
    void load();
  }, [refreshSignal, tagFilter, searchQ]);

  const activeTracker = trackers.find((t) => t.id === selectedTrackerId) ?? null;

  async function handleCreateTracker(e: FormEvent) {
    e.preventDefault();
    if (!trName.trim()) return;
    const fields_schema: WeirdFieldDef[] = trFieldsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((part) => {
        const [rawKey, rawType] = part.split(":").map((x) => x.trim());
        const type = (["text", "number", "rating", "boolean"].includes(rawType) ? rawType : "text") as WeirdFieldDef["type"];
        return { key: rawKey.toLowerCase().replace(/\s+/g, "_"), label: rawKey, type };
      });

    const created = await api.createTracker({
      name: trName.trim(),
      fields_schema,
      encrypt_entries: trEncrypt,
      pinned: true,
    });
    setTrName("");
    setSelectedTrackerId(created.id);
    setEncryptEntry(created.encrypt_entries);
    await load();
  }

  async function handleCreateEntry(e: FormEvent) {
    e.preventDefault();
    const payload = activeTracker && activeTracker.fields_schema.length > 0
      ? { ...fieldValues, ...(rawNote.trim() ? { note: rawNote.trim() } : {}) }
      : { note: rawNote.trim() };

    const tags = tagsText
      .split(",")
      .map((t) => t.trim().replace(/^#/, ""))
      .filter(Boolean);

    await api.createWeirdEntry({
      tracker_id: activeTracker?.id ?? null,
      title: title.trim() || activeTracker?.name || "Weird Note",
      payload,
      tags,
      encrypt: encryptEntry,
    });
    setTitle("");
    setFieldValues({});
    setRawNote("");
    setTagsText("");
    await load();
    onChanged();
  }

  return (
    <div className="grid-2">
      <div className="card">
          <div className="card-header">
            <h2><Sparkles size={16} color="var(--accent)" /> Weird Entry</h2>
            <div className="form-row">
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  setTitle("");
                  setFieldValues({});
                  setRawNote("");
                  setTagsText("");
                }}
              >
                <RotateCcw size={13} /> Reset
              </button>
              <div className="field" style={{ width: 170 }}>
                <label className="field-label">Template</label>
            <select
              value={selectedTrackerId}
              onChange={(e) => {
                const id = e.target.value;
                setSelectedTrackerId(id);
                const found = trackers.find((t) => t.id === id);
                setEncryptEntry(found ? found.encrypt_entries : false);
                setFieldValues({});
              }}
            >
              <option value="">Scratchpad</option>
              {trackers.map((t) => (
                <option key={t.id} value={t.id}>{t.name}</option>
              ))}
            </select>
              </div>
            </div>
          </div>

        <form onSubmit={handleCreateEntry} className="list">
          <div className="field">
            <label className="field-label">Title</label>
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Afternoon focus spike" />
          </div>

          {activeTracker?.fields_schema.map((f) => (
            <div key={f.key} className="field">
              <label className="field-label">{f.label}</label>
              {f.type === "boolean" ? (
                <label className="badge" style={{ cursor: "pointer", width: "fit-content", padding: "6px 10px" }}>
                  <input
                    type="checkbox"
                    checked={Boolean(fieldValues[f.key])}
                    onChange={(e) => setFieldValues((prev) => ({ ...prev, [f.key]: e.target.checked }))}
                  />
                  Yes
                </label>
              ) : f.type === "rating" || f.type === "number" ? (
                <input
                  type="number"
                  min={f.type === "rating" ? 1 : undefined}
                  max={f.type === "rating" ? 5 : undefined}
                  value={String(fieldValues[f.key] ?? "")}
                  onChange={(e) => setFieldValues((prev) => ({ ...prev, [f.key]: Number(e.target.value) }))}
                  placeholder={f.type === "rating" ? "1 - 5" : "0"}
                />
              ) : (
                <input
                  value={String(fieldValues[f.key] ?? "")}
                  onChange={(e) => setFieldValues((prev) => ({ ...prev, [f.key]: e.target.value }))}
                  placeholder={f.label}
                />
              )}
            </div>
          ))}

          {(!activeTracker || activeTracker.fields_schema.length === 0) && (
            <div className="field">
              <label className="field-label">Note</label>
              <textarea
                rows={3}
                value={rawNote}
                onChange={(e) => setRawNote(e.target.value)}
                placeholder="Dreams, habits, random ideas..."
              />
            </div>
          )}

          <div className="field-grid">
            <div className="field" style={{ gridColumn: "span 2" }}>
              <label className="field-label">Tags</label>
              <input value={tagsText} onChange={(e) => setTagsText(e.target.value)} placeholder="stress, sleep, idea" />
            </div>
            <div className="field">
              <label className="field-label">Privacy</label>
              <label
                className="badge"
                style={{ cursor: "pointer", padding: "7px 10px" }}
                title="AES-256-GCM encryption for entry body in SQLite"
              >
                <input type="checkbox" checked={encryptEntry} onChange={(e) => setEncryptEntry(e.target.checked)} />
                <Lock size={12} /> Encrypt
              </label>
            </div>
            <div className="field">
              <label className="field-label">&nbsp;</label>
              <button className="btn btn-sm" type="submit"><Plus size={14} /> Save</button>
            </div>
          </div>
          <div className="kpi-sub">
            <Lock size={11} /> <strong>Encrypt</strong> locks entry notes/fields with AES-256-GCM in SQLite; title, date &amp; tags stay searchable.
          </div>
        </form>

        <div className="card-header" style={{ marginTop: 22 }}>
          <h3>New Tracker</h3>
        </div>
        <form onSubmit={handleCreateTracker} className="list">
          <div className="field-grid">
            <div className="field">
              <label className="field-label">Name</label>
              <input value={trName} onChange={(e) => setTrName(e.target.value)} placeholder="Caffeine" />
            </div>
            <div className="field" style={{ gridColumn: "span 2" }}>
              <label className="field-label">Fields (key:type)</label>
              <input value={trFieldsText} onChange={(e) => setTrFieldsText(e.target.value)} placeholder="rating:rating, note:text" />
            </div>
          </div>
          <div className="form-row">
            <label className="badge" style={{ cursor: "pointer", padding: "6px 10px" }}>
              <input type="checkbox" checked={trEncrypt} onChange={(e) => setTrEncrypt(e.target.checked)} /> Auto-encrypt
            </label>
            <button className="btn btn-ghost btn-sm" type="submit"><Plus size={14} /> Create</button>
          </div>
        </form>
      </div>

      <div className="card">
        <div className="card-header">
          <h2>Feed</h2>
          <div className="field-grid" style={{ width: 260 }}>
            <div className="field">
              <label className="field-label">Tag</label>
              <input value={tagFilter} onChange={(e) => setTagFilter(e.target.value)} placeholder="#tag" />
            </div>
            <div className="field">
              <label className="field-label"><Search size={11} /> Search</label>
              <input value={searchQ} onChange={(e) => setSearchQ(e.target.value)} placeholder="Keyword" />
            </div>
          </div>
        </div>

        <div className="list" style={{ maxHeight: 540, overflowY: "auto" }}>
          {entries.length === 0 ? (
            <div className="kpi-sub">No entries found.</div>
          ) : (
            entries.map((entry) => (
              <div key={entry.id} className="list-item" style={{ alignItems: "flex-start" }}>
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <strong>{entry.title || "Entry"}</strong>
                    {entry.is_encrypted && <span className="badge green"><Lock size={11} /> Encrypted</span>}
                    <span className="mono kpi-sub">{entry.entry_date}</span>
                  </div>
                  <div className="kpi-sub" style={{ marginTop: 4 }}>
                    {Object.entries(entry.payload)
                      .map(([k, v]) => `${k}: ${String(v)}`)
                      .join(" · ")}
                  </div>
                  <div className="form-row" style={{ marginTop: 6 }}>
                    {entry.tags.map((t) => (
                      <button key={t} type="button" className="hint-chip" onClick={() => setTagFilter(t)}>
                        #{t}
                      </button>
                    ))}
                  </div>
                </div>
                <button className="btn btn-danger btn-sm" onClick={() => api.deleteWeirdEntry(entry.id).then(() => { void load(); onChanged(); })}>
                  <Trash2 size={13} />
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
