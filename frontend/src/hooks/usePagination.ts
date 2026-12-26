import { useState, useMemo, useCallback } from 'react';

interface UsePaginationResult<T> {
  currentPage: number;
  pageSize: number;
  totalPages: number;
  totalItems: number;
  pageItems: T[];
  setPage: (page: number) => void;
  nextPage: () => void;
  prevPage: () => void;
  setPageSize: (size: number) => void;
}

/**
 * F14: 分页 hook
 * 对任意数组进行分页,返回当前页数据和控制函数
 *
 * @example
 * const { pageItems, currentPage, totalPages, nextPage, prevPage } = usePagination(items, 20);
 */
export function usePagination<T>(items: T[], pageSize: number = 20): UsePaginationResult<T> {
  const [currentPage, setCurrentPage] = useState(1);
  const [currentPageSize, setPageSize] = useState(pageSize);

  const totalPages = Math.max(1, Math.ceil(items.length / currentPageSize));

  const pageItems = useMemo(() => {
    const start = (currentPage - 1) * currentPageSize;
    return items.slice(start, start + currentPageSize);
  }, [items, currentPage, currentPageSize]);

  const setPage = useCallback((page: number) => {
    setCurrentPage(Math.max(1, Math.min(page, totalPages)));
  }, [totalPages]);

  const nextPage = useCallback(() => {
    setCurrentPage((p) => Math.min(p + 1, totalPages));
  }, [totalPages]);

  const prevPage = useCallback(() => {
    setCurrentPage((p) => Math.max(1, p - 1));
  }, []);

  const handleSetPageSize = useCallback((size: number) => {
    setPageSize(size);
    setCurrentPage(1);
  }, []);

  return {
    currentPage,
    pageSize: currentPageSize,
    totalPages,
    totalItems: items.length,
    pageItems,
    setPage,
    nextPage,
    prevPage,
    setPageSize: handleSetPageSize,
  };
}
