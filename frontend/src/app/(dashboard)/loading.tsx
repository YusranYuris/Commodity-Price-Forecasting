export default function DashboardLoading() {
  return (
    <div role="status" aria-busy="true">
      <span className="sr-only">Loading dashboard data...</span>

      <div className="animate-pulse space-y-6">
        <div className="space-y-3">
          <div className="h-8 w-56 rounded bg-border" />
          <div className="h-4 w-full max-w-md rounded bg-border" />
        </div>

        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          {Array.from({ length: 4 }, (_, index) => (
            <div
              key={index}
              className="h-28 rounded-md border border-border bg-surface"
            />
          ))}
        </div>

        <div className="h-40 rounded-md border border-border bg-surface" />
      </div>
    </div>
  );
}