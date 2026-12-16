import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Plus } from "lucide-react";
import { api } from "@/services/api";

export function AutomationPage() {
  const qc = useQueryClient();
  const [ruleName, setRuleName] = useState("");
  const [ruleType, setRuleType] = useState("below_reorder_point");
  const [autoDraft, setAutoDraft] = useState(false);

  const { data: rules = [] } = useQuery({
    queryKey: ["automation-rules"],
    queryFn: api.listAutomationRules,
  });

  const { data: logs = [] } = useQuery({
    queryKey: ["automation-logs"],
    queryFn: api.listAutomationLogs,
  });

  const createMut = useMutation({
    mutationFn: () =>
      api.createAutomationRule({
        rule_name: ruleName,
        rule_type: ruleType,
        auto_create_draft_po: autoDraft,
      }),
    onSuccess: () => {
      setRuleName("");
      void qc.invalidateQueries({ queryKey: ["automation-rules"] });
    },
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.toggleAutomationRule(id, enabled),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["automation-rules"] }),
  });

  const runMut = useMutation({
    mutationFn: api.runAutomation,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["automation-logs"] });
      void qc.invalidateQueries({ queryKey: ["purchase-orders"] });
      void qc.invalidateQueries({ queryKey: ["replenishment"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Autonomous Operations</h2>
          <p className="text-sm text-slate-500">
            Configure monitoring rules and draft-PO automation. Final PO approvals and GRNs always require human authorization.
          </p>
        </div>
        <button
          type="button"
          disabled={runMut.isPending}
          onClick={() => runMut.mutate()}
          className="btn-primary"
        >
          <Play className="h-4 w-4" />
          {runMut.isPending ? "Running..." : "Run Automation Cycle"}
        </button>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (ruleName.trim()) createMut.mutate();
        }}
        className="card flex flex-wrap items-end gap-3 p-4 text-xs"
      >
        <input
          className="form-input w-64"
          placeholder="Rule Name (e.g. Low Stock Draft PO)"
          value={ruleName}
          onChange={(e) => setRuleName(e.target.value)}
          required
        />
        <select
          className="form-input w-48"
          value={ruleType}
          onChange={(e) => setRuleType(e.target.value)}
        >
          <option value="below_reorder_point">Below Reorder Point</option>
          <option value="stockout_risk">Stockout Risk</option>
          <option value="excess_inventory">Excess Inventory</option>
          <option value="auto_draft_po">Auto-Draft Purchase Order</option>
        </select>
        <label className="flex items-center gap-2 text-slate-700">
          <input
            type="checkbox"
            checked={autoDraft}
            onChange={(e) => setAutoDraft(e.target.checked)}
          />
          Auto-create Draft POs
        </label>
        <button type="submit" className="btn-secondary">
          <Plus className="h-3.5 w-3.5" /> Add Rule
        </button>
      </form>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card p-5 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Configured Rules</h3>
          {rules.length === 0 ? (
            <p className="text-xs text-slate-500">No automation rules configured yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {rules.map((r) => (
                <li key={String(r.id)} className="flex items-center justify-between py-2.5">
                  <div>
                    <div className="font-semibold text-slate-900">{String(r.rule_name)}</div>
                    <div className="text-slate-500">
                      {String(r.rule_type)} · Draft PO: {r.auto_create_draft_po ? "Yes" : "No"}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      toggleMut.mutate({ id: String(r.id), enabled: !Boolean(r.is_enabled) })
                    }
                    className={`badge ${
                      r.is_enabled ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-600"
                    }`}
                  >
                    {r.is_enabled ? "Enabled" : "Disabled"}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card p-5 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Automation Run Audit Log</h3>
          {logs.length === 0 ? (
            <p className="text-xs text-slate-500">No automation runs executed yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {logs.map((l) => (
                <li key={String(l.id)} className="py-2.5">
                  <div className="font-medium text-slate-800">{String(l.summary)}</div>
                  <div className="text-slate-400">
                    {new Date(String(l.created_at)).toLocaleString()}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
