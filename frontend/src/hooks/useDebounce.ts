import { useState, useEffect } from 'react';

/**
 * F7: 防抖 Hook
 *
 * 用于搜索输入等高频变更场景,避免每次按键都触发过滤或请求。
 *
 * @param value 原始值
 * @param delay 防抖延迟(毫秒),默认 300ms
 * @returns 防抖后的值
 *
 * @example
 * const [search, setSearch] = useState('');
 * const debouncedSearch = useDebounce(search, 300);
 * // 使用 debouncedSearch 进行过滤/请求,而不是 search
 */
export function useDebounce<T>(value: T, delay: number = 300): T {
  const [debouncedValue, setDebouncedValue] = useState<T>(value);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedValue(value);
    }, delay);

    return () => {
      clearTimeout(handler);
    };
  }, [value, delay]);

  return debouncedValue;
}

export default useDebounce;
