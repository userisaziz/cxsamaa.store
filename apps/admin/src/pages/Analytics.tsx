import { useMemo } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardHead, DemoNotice, PageHead } from "../components/ui";
import type { Range } from "../components/Topbar";
import { DEMO_STORE_PERF, DEMO_VOLUME } from "../data/demo";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "../components/TableTools";

const TREND = DEMO_VOLUME.map((d, i) => ({
  day: d.day,
  greeting: 78 + ((i * 7) % 12),
  discovery: 61 + ((i * 5) % 14),
  product: 70 + ((i * 3) % 9),
  objection: 20 + ((i * 11) % 9),
}));
const OBJECTIONS = [
  { category: "Price", count: 74 }, { category: "Timing", count: 31 }, { category: "Fit / size", count: 22 },
  { category: "Competitor", count: 19 }, { category: "Stock", count: 12 },
];

export default function Analytics({ range, scope }: { range: Range; scope: string }) {
  type StoreCol = "store" | "interactions" | "greeting" | "trend";
  const storeAccessors = useMemo(
    () => ({
      store: (s: (typeof DEMO_STORE_PERF)[number]) => s.store,
      interactions: (s: (typeof DEMO_STORE_PERF)[number]) => s.interactions,
      greeting: (s: (typeof DEMO_STORE_PERF)[number]) => s.greeting,
      trend: (s: (typeof DEMO_STORE_PERF)[number]) => s.trend,
    }),
    [],
  );
  const table = useTable<(typeof DEMO_STORE_PERF)[number], StoreCol>(DEMO_STORE_PERF, storeAccessors, { key: "store", dir: "asc" });
  return (
    <>
      <PageHead title="Analytics" sub={`Trends and comparisons for ${scope}.`} />
      <DemoNotice what="Every chart on this page" />
      <div className="grid split-even" style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Coaching signals over time" sub={`Share of interactions, ${range === "today" ? "today" : "in the selected range"}`} />
          <div style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={TREND} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="day" tick={{ fill: "#748179", fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#748179", fontSize: 12 }} axisLine={false} tickLine={false} unit="%" />
                <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid var(--border)", fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="greeting" name="Greeting" stroke="#3b8a65" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="discovery" name="Needs discovery" stroke="#748179" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="product" name="Product knowledge" stroke="#17251f" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="objection" name="Objection handling" stroke="#d59a32" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHead title="Objection categories" sub="How often each objection was detected" />
          <div style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={OBJECTIONS} layout="vertical" margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
                <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                <XAxis type="number" tick={{ fill: "#748179", fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="category" tick={{ fill: "#17251f", fontSize: 12 }} axisLine={false} tickLine={false} width={90} />
                <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid var(--border)", fontSize: 12 }} />
                <Bar dataKey="count" name="Detections" fill="#3b8a65" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
      <div style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Store comparison" sub="Interactions, greeting compliance and trend" />
          <TableSearch value={table.query} onChange={table.setQuery} label="Search stores" shown={table.shown} total={table.total} />
          {table.view.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <SortTh col="store" label="Store" sort={table.sort} onSort={table.toggle} />
                  <SortTh col="interactions" label="Interactions" sort={table.sort} onSort={table.toggle} num />
                  <SortTh col="greeting" label="Greeting" sort={table.sort} onSort={table.toggle} num />
                  <SortTh col="trend" label="Trend" sort={table.sort} onSort={table.toggle} num />
                </tr>
              </thead>
              <tbody>
                {table.view.map((s) => (
                  <tr key={s.store}><td>{s.store}</td><td className="num">{s.interactions}</td><td className="num">{s.greeting}%</td><td className="num"><span className="delta-up">+{s.trend}%</span></td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </>
  );
}
