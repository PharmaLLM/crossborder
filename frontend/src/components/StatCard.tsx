import { memo } from 'react';
import { LucideIcon } from 'lucide-react';

interface StatCardProps {
  title: string;
  value: string | number;
  icon: LucideIcon;
  color: string;
  bgColor?: string;
  trend?: { value: number; isPositive: boolean };
}

const StatCard = memo(function StatCard({ title, value, icon: Icon, color, bgColor, trend }: StatCardProps) {
  return (
    <div className="card-medical p-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs font-medium text-neutral-400 uppercase tracking-wide">{title}</p>
          <p className="text-2xl font-bold text-neutral-100 mt-1">{value}</p>
          {trend && (
            <p className={`text-xs mt-1 ${trend.isPositive ? 'text-success-500' : 'text-danger-400'}`}>
              {trend.isPositive ? '↑' : '↓'} {Math.abs(trend.value)}%
            </p>
          )}
        </div>
        <div className={`p-2.5 rounded-xl ${bgColor || 'bg-brand-500/15'}`}>
          <Icon size={20} className={color} />
        </div>
      </div>
    </div>
  );
});

export default StatCard;
