import type { ReactNode } from "react";

export function PageHeader({
  title,
  description,
  aside,
}: PageHeaderProps) {
  return (
    <header className="mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-border pb-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight md:text-[28px]">
          {title}
        </h1>

        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-muted">
          {description}
        </p>
      </div>

      {aside && <div className="shrink-0">{aside}</div>}
    </header>
  );
}

interface PageHeaderProps {
  title: string;
  description: string;
  aside?: ReactNode;
}