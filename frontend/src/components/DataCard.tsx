interface DataCardProps {
  data: unknown;
}

/** 渲染 Agent 返回的结构化数据(让结论可验证而非纯文字)。支持表格 / 键值 / 纯文本。 */
export default function DataCard({ data }: DataCardProps) {
  if (data == null) return null;

  // 结构化对象 → 表格(数组 of 对象) 或 键值对
  if (Array.isArray(data)) {
    if (data.length === 0) return null;
    const first = data[0];
    if (first && typeof first === 'object') {
      const cols = Object.keys(first as Record<string, unknown>);
      return (
        <div className="mt-2 overflow-x-auto bg-neutral-900/70 border border-neutral-700/70 rounded-xl">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-neutral-800/60">
                {cols.map((c) => (
                  <th key={c} className="text-left px-3 py-1.5 text-neutral-400 font-medium">{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.map((row, i) => (
                <tr key={i} className="border-t border-neutral-800">
                  {cols.map((c) => (
                    <td key={c} className="px-3 py-1.5 text-neutral-200">{String((row as Record<string, unknown>)[c] ?? '')}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    return (
      <ul className="mt-2 space-y-0.5 bg-neutral-900/70 border border-neutral-700/70 rounded-xl px-3 py-2">
        {data.map((item, i) => <li key={i} className="text-xs text-neutral-300">• {String(item)}</li>)}
      </ul>
    );
  }

  if (typeof data === 'object') {
    const entries = Object.entries(data as Record<string, unknown>);
    return (
      <div className="mt-2 grid grid-cols-2 gap-1.5 bg-neutral-900/70 border border-neutral-700/70 rounded-xl px-3 py-2">
        {entries.map(([k, v]) => (
          <div key={k} className="flex flex-col">
            <span className="text-[10px] text-neutral-500">{k}</span>
            <span className="text-xs text-neutral-200 truncate">{String(v)}</span>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="mt-2 bg-neutral-900/70 border border-neutral-700/70 rounded-xl px-3 py-2 text-xs text-neutral-300 whitespace-pre-wrap break-all">
      {String(data)}
    </div>
  );
}
