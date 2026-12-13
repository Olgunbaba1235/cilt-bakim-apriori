import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { display, Empty, type Point } from "./analytics";
const colors = ["#099472", "#3287b0", "#8067bd", "#c78543", "#358b84", "#bf6d87", "#5579ae", "#7c8844"];

const tooltipStyle = { background: "var(--surface)", borderColor: "var(--border)", color: "var(--ink)" };
const style = { fill: "var(--secondary)", fontSize: 11 };
export default function Chart({ kind, data, label, secondary }: { kind: "bar" | "line" | "donut" | "scatter"; data: Point[]; label: string; secondary?: string }) {
  if (!data.some((point) => point.value !== null) || (kind === "donut" && !data.some((point) => Number(point.value) > 0))) return <Empty>Grafik için yeterli veri yok.</Empty>;
  const tooltip = <Tooltip contentStyle={tooltipStyle} formatter={(value) => display(value)} />;
  let element;
  if (kind === "donut") element = <PieChart accessibilityLayer>{tooltip}<Legend wrapperStyle={{ color: "var(--ink)", fontSize: 12 }} />
    <Pie data={data} dataKey="value" nameKey="name" innerRadius="45%" outerRadius="75%" isAnimationActive={false}>
      {data.map((point, index) => <Cell key={point.name} fill={colors[index % colors.length]} />)}
    </Pie></PieChart>;
  else if (kind === "scatter") element = <ScatterChart accessibilityLayer margin={{ top: 8, right: 15, bottom: 24 }}>
    <CartesianGrid stroke="var(--border)" /><XAxis type="number" dataKey="second" name={secondary} label={{ value: secondary, position: "bottom", ...style }} tick={style} />
    <YAxis type="number" dataKey="value" name={label} tick={style} /><Tooltip contentStyle={tooltipStyle} labelFormatter={(_, entries) => entries[0]?.payload?.name ?? ""} />
    <Scatter name={label} data={data} fill="var(--accent)" isAnimationActive={false} />
  </ScatterChart>;
  else {
    const axis = <XAxis dataKey="name" tick={style} tickFormatter={(value: string) => value.length > 16 ? `${value.slice(0, 15)}…` : value} />;
    const yAxis = <YAxis tick={style} width={58} />;
    const grid = <CartesianGrid stroke="var(--border)" vertical={false} />;
    element = kind === "line" ? <LineChart data={data} accessibilityLayer>{grid}{axis}{yAxis}{tooltip}
      <Line name={label} dataKey="value" stroke="var(--accent)" strokeWidth={2} connectNulls={false} isAnimationActive={false} />
    </LineChart> : <BarChart data={data} accessibilityLayer>{grid}{axis}{yAxis}{tooltip}
      <Bar name={label} dataKey="value" fill="var(--accent)" radius={[5, 5, 0, 0]} isAnimationActive={false} />
      {secondary && <Bar name={secondary} dataKey="second" fill={colors[1]} radius={[5, 5, 0, 0]} isAnimationActive={false} />}
    </BarChart>;
  }
  return <figure className="module-chart" aria-label={label}><ResponsiveContainer width="100%" height={260} minWidth={0} initialDimension={{ width: 360, height: 260 }}>{element}</ResponsiveContainer></figure>;
}

