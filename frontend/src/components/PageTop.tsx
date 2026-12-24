import type { ReactNode } from "react";

/** The title every page starts with. */
export const PageTop = ({ title, children }: { title: string; children?: ReactNode }) => (
  <header className="page-top">
    <h1>{title}</h1>
    {children}
  </header>
);
