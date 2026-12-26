import { useEffect, useRef } from 'react';

/**
 * F14: 安全的 setInterval hook
 * 解决闭包陷阱:每次 render 都更新最新 callback
 * delay 为 null 时暂停定时器
 *
 * @example
 * // 每 60 秒刷新一次
 * useInterval(() => fetchData(), 60000);
 * // 暂停
 * useInterval(() => fetchData(), null);
 */
export function useInterval(callback: () => void, delay: number | null) {
  const savedCallback = useRef(callback);

  useEffect(() => {
    savedCallback.current = callback;
  }, [callback]);

  useEffect(() => {
    if (delay === null) return;
    const id = setInterval(() => savedCallback.current(), delay);
    return () => clearInterval(id);
  }, [delay]);
}
