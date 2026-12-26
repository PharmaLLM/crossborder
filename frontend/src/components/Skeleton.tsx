import { memo } from 'react';

export const TableSkeleton = memo(function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="animate-pulse space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex gap-4 p-4 bg-neutral-900 rounded-lg">
          <div className="w-24 h-4 bg-neutral-800 rounded" />
          <div className="flex-1 h-4 bg-neutral-800 rounded" />
          <div className="w-20 h-4 bg-neutral-800 rounded" />
          <div className="w-16 h-4 bg-neutral-800 rounded" />
        </div>
      ))}
    </div>
  );
});

export const CardSkeleton = memo(function CardSkeleton() {
  return (
    <div className="animate-pulse bg-neutral-900 rounded-xl p-5">
      <div className="w-16 h-4 bg-neutral-800 rounded mb-3" />
      <div className="w-32 h-8 bg-neutral-800 rounded mb-2" />
      <div className="w-24 h-3 bg-neutral-800 rounded" />
    </div>
  );
});
