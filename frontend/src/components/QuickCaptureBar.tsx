import { useEffect, useRef, useState, type FormEvent } from "react";
import { HelpCircle, Sparkles, X, Zap } from "lucide-react";
import { api } from "../api/client";
import type { CopilotResponse } from "../types";
import { SpendBarChart } from "./Infographics";

interface Props {
  onCaptured: () => void;
}

const EXAMPLES = [
  { label: "t: Task", text: "t: Pay electricity bill !high @today" },
  { label: "e: Event", text: "e: Gym session @today 18:30" },
  { label: "f: Meal", text: "f: Chicken rice bowl 620 kcal p42" },
  { label: "wo: Workout", text: "wo: Evening run 320 kcal 35m" },
  { label: "x: Spend", text: "x: coffee 180 @Cafe #morning" },
  { label: "i: Trade", text: "i: buy INFY 2@1100" },
  { label: "wish: Wish", text: "wish: Tokyo flight fund 45000 !high #trip" },
  { label: "stock: Alert", text: "stock: INFY <1550 #moat" },
  { label: "w: Weird", text: "w: mood 4/5 sharp focus #energy" },
  { label: "? Ask Data", text: "? weekends vs weekdays spend" },
];

export function QuickCaptureBar({ onCaptured }: Props) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ msg: string; isError?: boolean } | null>(null);
  const [copilotAns, setCopilotAns] = useState<CopilotResponse | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  async function submitText() {
    if (!text.trim() || busy) return;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.quickCapture(text.trim());
      setText("");
      if (res.module === "copilot") {
        setCopilotAns(res.record as CopilotResponse);
        setFeedback(null);
      } else {
        setCopilotAns(null);
        setFeedback({ msg: `Captured -> ${res.module} (${res.action})` });
        onCaptured();
      }
    } catch (err) {
      setFeedback({ msg: err instanceof Error ? err.message : "Capture failed", isError: true });
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void submitText();
  }

  return (
    <div className="quick-bar">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 700, fontSize: "0.92rem" }}>
          <Zap size={16} color="var(--accent)" />
          Quick Capture
        </span>
        <span className="badge">Ctrl+K</span>
      </div>

      <form className="quick-input-box" onSubmit={handleSubmit}>
        <textarea
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void submitText();
            }
          }}
          placeholder="Log ('x: coffee 180', 't: call bank @today') or ask ('? net worth', '? sell 10 INFY')..."
        />
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span className="kpi-sub" style={{ fontSize: "0.72rem" }}>Enter to run</span>
          <button className="btn btn-sm" type="submit" disabled={busy}>
            {text.trim().startsWith("?") ? <HelpCircle size={13} /> : <Sparkles size={13} />}
            {busy ? "Running..." : text.trim().startsWith("?") ? "Ask" : "Capture"}
          </button>
        </div>
      </form>

      <div>
        <div className="field-label" style={{ marginBottom: 6 }}>Templates</div>
        <div className="quick-hints">
          {EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              type="button"
              className="hint-chip"
              onClick={() => {
                setText(ex.text);
                inputRef.current?.focus();
              }}
            >
              {ex.label}
            </button>
          ))}
        </div>
      </div>

      {feedback && (
        <div className={`toast ${feedback.isError ? "error" : ""}`}>{feedback.msg}</div>
      )}

      {copilotAns && (
        <div className="cat-menu-panel" style={{ marginBottom: 0 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
            <span className="badge cyan"><HelpCircle size={11} /> Copilot</span>
            <button type="button" className="btn-icon" style={{ width: 22, height: 22 }} onClick={() => setCopilotAns(null)}>
              <X size={12} />
            </button>
          </div>
          <div style={{ fontSize: "0.8rem", fontWeight: 600, marginBottom: 8 }}>{copilotAns.answer}</div>
          {copilotAns.metrics.length > 0 && (
            <div className="form-row" style={{ gap: 5, marginBottom: 6 }}>
              {copilotAns.metrics.map((m) => (
                <span key={m.label} className="badge">
                  {m.label}: <strong className="mono">{m.value}</strong>
                </span>
              ))}
            </div>
          )}
          {copilotAns.chart.length > 0 && (
            <SpendBarChart
              height={76}
              bars={copilotAns.chart.map((c) => ({ label: c.label, amount: Math.max(0, c.value) }))}
            />
          )}
        </div>
      )}
    </div>
  );
}
