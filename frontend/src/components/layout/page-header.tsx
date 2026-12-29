export function PageHeader({
  title,
  description,
}: PageHeaderProps) {
  return (
    <header className="mb-8 border-b border-border pb-5">
      <h1 className="text-2xl font-semibold tracking-tight md:text-[28px]">
        {title}
      </h1>

      <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-muted">
        {description}
      </p>
    </header>
  );
}

interface PageHeaderProps {
  title: string;
  description: string;
}