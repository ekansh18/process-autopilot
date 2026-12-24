import {
  BaseEdge, Controls, EdgeLabelRenderer, Handle, Position, ReactFlow,
  type Edge, type EdgeProps, type Node, type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo, useState } from "react";
import { BOX, layout, path, type Line } from "../lib/map.ts";
import type { ProcessMap as Data } from "../lib/types.ts";
import { number } from "../lib/words.ts";

type BoxNode = Node<{ name: string; count: number; marked: boolean }>;
type LineEdge = Edge<{ line: Line; show: "count" | "days" }>;

function Box({ data }: NodeProps<BoxNode>) {
  return (
    <div className={data.marked ? "box marked" : "box"}>
      <Handle type="target" position={Position.Top} />
      <span title={data.name}>{data.name}</span>
      <small>{number(data.count)}</small>
      <Handle type="source" position={Position.Bottom} />
    </div>
  );
}

function Flow({ data, markerEnd }: EdgeProps<LineEdge>) {
  const { line, show } = data!;
  const d = path(line.points);
  return (
    <>
      <BaseEdge path={d} markerEnd={markerEnd} style={{ strokeWidth: line.thickness, stroke: colour(line) }} />
      {line.marked && <path className="travel" d={d} />}
      <EdgeLabelRenderer>
        <span
          className={line.marked ? "flow-label marked" : line.usual ? "flow-label usual" : "flow-label"}
          style={{ transform: `translate(-50%, -50%) translate(${line.label.x}px, ${line.label.y}px)` }}
        >
          {show === "count" ? number(line.count) : `${line.median_days} d`}
        </span>
      </EdgeLabelRenderer>
    </>
  );
}

const colour = (line: Line) => (line.marked ? "var(--alarm)" : line.usual ? "var(--fix)" : "var(--line)");

// Given up front, so the lines never have to wait for the boxes to be measured.
const HANDLES = [
  { type: "target" as const, position: Position.Top, x: BOX.width / 2, y: 0, width: 1, height: 1 },
  { type: "source" as const, position: Position.Bottom, x: BOX.width / 2, y: BOX.height, width: 1, height: 1 },
];
const nodeTypes = { box: Box };
const edgeTypes = { flow: Flow };

export function ProcessMap({ map, problem, title = "Process map" }: { map: Data; problem?: string; title?: string }) {
  const [all, setAll] = useState(false);
  const [show, setShow] = useState<"count" | "days">("count");
  const drawn = useMemo(() => layout(map, problem, all), [map, problem, all]);
  const nodes = useMemo(() => drawn.boxes.map((b): BoxNode => ({
    id: b.id, type: "box", data: { name: b.id, count: b.count, marked: b.marked },
    position: { x: b.x - BOX.width / 2, y: b.y - BOX.height / 2 },
    width: BOX.width, height: BOX.height, handles: HANDLES,
  })), [drawn]);
  const edges = useMemo(() => drawn.lines.map((line): LineEdge => ({
    id: line.id, type: "flow", source: line.from, target: line.to, data: { line, show },
    markerEnd: {
      type: "arrowclosed" as const, width: 17, height: 17, markerUnits: "userSpaceOnUse",
      color: colour(line),
    } as Edge["markerEnd"],
  })), [drawn, show]);

  return (
    <section className="map" aria-labelledby="map-title">
      <header>
        <h3 id="map-title">{title}</h3>
        <div className="row">
          <Toggle
            label="Numbers show"
            value={show}
            options={[["count", "How often"], ["days", "Median days"]]}
            onChange={setShow}
          />
          {(all || drawn.hidden > 0) && (
            <button type="button" className="quiet" aria-pressed={all} onClick={() => setAll(!all)}>
              {all ? "Main paths only" : `Show ${drawn.hidden} rare paths`}
            </button>
          )}
        </div>
      </header>
      <p className="legend">
        <span><i className="key way fix" />More than half go this way</span>
        <span><i className="key way line" />Other ways</span>
        {drawn.lines.some((l) => l.marked) && <span><i className="key way alarm" />Where this problem shows</span>}
      </p>
      <div className="canvas">
        <ReactFlow
          nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
          fitView fitViewOptions={{ padding: "20px" }} minZoom={0.2} maxZoom={2}
          nodesDraggable={false} nodesConnectable={false} elementsSelectable={false}
          nodesFocusable={false} edgesFocusable={false} zoomOnScroll={false} preventScrolling={false}
          attributionPosition="bottom-right"
        >
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <details className="as-table">
        <summary>Show as a table</summary>
        <table>
          <thead><tr><th>From</th><th>To</th><th className="n">How often</th><th className="n">Median days</th></tr></thead>
          <tbody>
            {map.flows.map((f) => (
              <tr key={`${f.from}>${f.to}`}>
                <td>{f.from}</td><td>{f.to}</td>
                <td className="n">{number(f.count)}</td><td className="n">{f.median_days}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}

export function Toggle<T extends string>(props: {
  label: string; value: T; options: [T, string][]; onChange: (value: T) => void;
}) {
  return (
    <div className="toggle" role="group" aria-label={props.label}>
      {props.options.map(([value, text]) => (
        <button key={value} type="button" aria-pressed={props.value === value} onClick={() => props.onChange(value)}>
          {text}
        </button>
      ))}
    </div>
  );
}
