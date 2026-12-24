"use client";

import { ApiError, type UsageDay } from "@tnc/shared";
import { useEffect, useState } from "react";
import { useApi } from "@/lib/api";

const KIND_LABEL: Record<UsageDay["kind"], string> = {
  try_on: "Try-on",
  suggestions: "Style suggestions",
};

/** Operator dashboard (TNC-42): calls, failure rate, latency and estimated cost per day. Only for ADMIN_USER_IDS. */
export default function AdminUsagePage() {
  const api = useApi();
  const [days, setDays] = useState(14);
  const [rows, setRows] = useState<UsageDay[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api
      .adminUsage(days)
      .then((r) => current && setRows(r.days))
      .catch(
        (e: unknown) =>
          current &&
          setError(
            e instanceof ApiError && e.status === 403
              ? "You don't have access to this page."
              : "Couldn't load usage.",
          ),
      );
    return () => {
      current = false;
    };
  }, [api, days]);

  function changeDays(next: number) {
    setRows(null);
    setError(null);
    setDays(next);
  }

  const totalCost = rows?.reduce((sum, r) => sum + r.costUsd, 0) ?? 0;

  return (
    <div className="card">
      <h1 style={{ marginTop: 0 }}>Usage dashboard</h1>
      <p className="muted">
        Try-on and stylist calls across all users. Counts only: no photos, URLs
        or prompts are stored.
      </p>
      <label htmlFor="usage-days">Period</label>
      <select
        id="usage-days"
        value={days}
        onChange={(e) => changeDays(Number(e.target.value))}
        style={{ maxWidth: 200 }}
      >
        <option value={7}>Last 7 days</option>
        <option value={14}>Last 14 days</option>
        <option value={30}>Last 30 days</option>
        <option value={90}>Last 90 days</option>
      </select>

      {error && (
        <p role="alert" style={{ color: "var(--accent)" }}>
          {error}
        </p>
      )}
      {!error && rows === null && <p role="status">Loading…</p>}
      {rows && rows.length === 0 && <p>No calls in this period yet.</p>}
      {rows && rows.length > 0 && (
        <>
          <p>
            Estimated cost in this period:{" "}
            <strong>${totalCost.toFixed(2)}</strong>
          </p>
          <div style={{ overflowX: "auto" }}>
            <table aria-label="Usage per day">
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Calls</th>
                  <th scope="col">Failures</th>
                  <th scope="col">Failure rate</th>
                  <th scope="col">Avg latency</th>
                  <th scope="col">Cost</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={`${r.date}-${r.kind}`}>
                    <td>{r.date}</td>
                    <td>{KIND_LABEL[r.kind]}</td>
                    <td>{r.calls}</td>
                    <td>{r.failures}</td>
                    <td>{(r.failureRate * 100).toFixed(1)}%</td>
                    <td>{r.avgLatencyMs} ms</td>
                    <td>${r.costUsd.toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
