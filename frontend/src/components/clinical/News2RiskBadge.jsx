import React from 'react';
import { WarningCircle, ShieldCheck, Siren } from '@phosphor-icons/react';

export default function News2RiskBadge({ riskProfile }) {
  if (!riskProfile) return null;

  const { score, tier, action, single_parameter_max } = riskProfile;

  // Determine styling based on the strict NEWS2 tiers
  let bgClass, textClass, Icon;
  
  if (tier === 'High') {
    bgClass = 'bg-red-50 border-red-200';
    textClass = 'text-red-700';
    Icon = Siren;
  } else if (tier === 'Medium') {
    bgClass = 'bg-orange-50 border-orange-200';
    textClass = 'text-orange-700';
    Icon = WarningCircle;
  } else {
    bgClass = 'bg-green-50 border-green-200';
    textClass = 'text-green-700';
    Icon = ShieldCheck;
  }

  return (
    <div className={`flex flex-col p-3 rounded-xl border ${bgClass} ${textClass} max-w-sm`}>
      <div className="flex justify-between items-start mb-2">
        <div className="flex items-center gap-2">
          <Icon size={20} weight="fill" />
          <span className="font-bold text-sm tracking-wide uppercase">NEWS2 Risk: {tier}</span>
        </div>
        <div className="flex items-baseline gap-1">
          <span className="text-2xl font-black">{score}</span>
          <span className="text-xs opacity-70">pts</span>
        </div>
      </div>
      
      <div className="text-xs space-y-1">
        <p><strong>Action required:</strong> {action}</p>
        {single_parameter_max && tier === 'Medium' && (
          <p className="opacity-80 italic flex items-center gap-1">
            * Triggered by a critical single-parameter variance.
          </p>
        )}
      </div>
    </div>
  );
}
