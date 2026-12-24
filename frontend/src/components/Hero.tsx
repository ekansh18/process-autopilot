import type { ReactNode } from "react";

interface Props {
  title: string;
  children?: ReactNode;
  /** Beside the title, on wide screens. */
  aside?: ReactNode;
  /** Across the full width, below the title. */
  below?: ReactNode;
}

/** The blue band every page starts with. */
export function Hero({ title, children, aside, below }: Props) {
  return (
    <div className="hero">
      <div className="hero-inner">
        <div className="hero-text">
          <h1>{title}</h1>
          {children}
        </div>
        {aside}
        {below}
      </div>
    </div>
  );
}

/** What the project is about in one picture: some orders skip a step, and a person closes that route. */
export function RoutePicture() {
  return (
    <svg className="route-picture" viewBox="0 0 540 210" role="img" aria-label="An order normally goes from order to goods, invoice and payment. Some orders are paid before the goods arrived. A person approves the fix that closes this route.">
      <path className="detour" pathLength={1} d="M60,70 V126 Q60,150 84,150 H316 Q340,150 340,126 V70" />
      <path className="usual" pathLength={1} d="M60,70 H480" />
      {([["Order", 60], ["Goods", 200], ["Invoice", 340], ["Payment", 480]] as const).map(([name, x]) => (
        <g key={name}>
          <circle className="stop" cx={x} cy={70} r={11} />
          <text x={x} y={42} textAnchor="middle">{name}</text>
        </g>
      ))}
      <g className="gate">
        <circle cx={200} cy={150} r={19} />
        <path d="M191.5,150.5 L197.5,156.5 L209,144.5" />
      </g>
      <text className="small" x={200} y={194} textAnchor="middle">Paid before the goods arrived, until you approve a fix</text>
    </svg>
  );
}
