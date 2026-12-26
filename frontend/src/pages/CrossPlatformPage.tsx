import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Package, ShoppingCart, Warehouse, Star, Filter, ArrowUpDown } from 'lucide-react';
import { platformAPI } from '../services/api';
import StatCard from '../components/StatCard';

const PLATFORMS = ['amazon', 'shopify', 'shopee'] as const;
type Platform = (typeof PLATFORMS)[number];

const PLATFORM_LABELS: Record<Platform, string> = {
  amazon: 'Amazon',
  shopify: 'Shopify',
  shopee: 'Shopee',
};

const PLATFORM_COLORS: Record<Platform, string> = {
  amazon: 'bg-orange-500/15 text-orange-400',
  shopify: 'bg-green-500/15 text-green-400',
  shopee: 'bg-rose-500/15 text-rose-400',
};

type TabKey = 'products' | 'orders' | 'inventory' | 'reviews';

const TABS: { key: TabKey; label: string; icon: typeof Package }[] = [
  { key: 'products', label: '商品对比', icon: Package },
  { key: 'orders', label: '订单对比', icon: ShoppingCart },
  { key: 'inventory', label: '库存对比', icon: Warehouse },
  { key: 'reviews', label: '评论对比', icon: Star },
];

interface ProductRow {
  id: string;
  platform: Platform;
  name: string;
  sku: string;
  price: number;
  stock: number;
  rating: number;
}

interface OrderRow {
  id: string;
  platform: Platform;
  order_id: string;
  status: string;
  total: number;
  date: string;
}

interface InventoryRow {
  id: string;
  platform: Platform;
  sku: string;
  quantity: number;
  status: string;
  warehouse: string;
}

interface ReviewRow {
  id: string;
  platform: Platform;
  review_id: string;
  rating: number;
  sentiment: string;
  content: string;
}

type DataRow = ProductRow | OrderRow | InventoryRow | ReviewRow;

function extractProducts(raw: unknown, platform: Platform): ProductRow[] {
  if (!Array.isArray(raw)) {
    const obj = raw as { data?: unknown[]; products?: unknown[]; items?: unknown[] } | null;
    const items = (obj?.data || obj?.products || obj?.items || []) as Array<Record<string, unknown>>;
    return items.map((p, i) => ({
      id: `${platform}-product-${i}`,
      platform,
      name: (p.name as string) || (p.title as string) || (p.product_name as string) || '-',
      sku: (p.sku as string) || (p.id as string) || '-',
      price: Number(p.price ?? 0),
      stock: Number(p.stock ?? p.quantity ?? 0),
      rating: Number(p.rating ?? p.average_rating ?? 0),
    }));
  }
  return (raw as Array<Record<string, unknown>>).map((p, i) => ({
    id: `${platform}-product-${i}`,
    platform,
    name: (p.name as string) || (p.title as string) || (p.product_name as string) || '-',
    sku: (p.sku as string) || (p.id as string) || '-',
    price: Number(p.price ?? 0),
    stock: Number(p.stock ?? p.quantity ?? 0),
    rating: Number(p.rating ?? p.average_rating ?? 0),
  }));
}

function extractOrders(raw: unknown, platform: Platform): OrderRow[] {
  const items = (Array.isArray(raw) ? raw : (raw as { data?: unknown[]; orders?: unknown[]; items?: unknown[] } | null)?.data || (raw as { orders?: unknown[] })?.orders || (raw as { items?: unknown[] })?.items || []) as Array<Record<string, unknown>>;
  return items.map((o, i) => ({
    id: `${platform}-order-${i}`,
    platform,
    order_id: (o.order_id as string) || (o.id as string) || '-',
    status: (o.status as string) || (o.fulfillment_status as string) || '-',
    total: Number(o.total ?? o.total_price ?? 0),
    date: (o.date as string) || (o.order_date as string) || (o.created_at as string) || '-',
  }));
}

function extractInventory(raw: unknown, platform: Platform): InventoryRow[] {
  const items = (Array.isArray(raw) ? raw : (raw as { data?: unknown[]; inventory?: unknown[]; items?: unknown[] } | null)?.data || (raw as { inventory?: unknown[] })?.inventory || (raw as { items?: unknown[] })?.items || []) as Array<Record<string, unknown>>;
  return items.map((inv, i) => {
    const quantity = Number(inv.quantity ?? 0);
    return {
      id: `${platform}-inventory-${i}`,
      platform,
      sku: (inv.sku as string) || (inv.product_id as string) || '-',
      quantity,
      status: (inv.status as string) || (quantity > 0 ? 'in_stock' : 'out_of_stock'),
      warehouse: (inv.warehouse as string) || (inv.location as string) || '-',
    };
  });
}

function extractReviews(raw: unknown, platform: Platform): ReviewRow[] {
  const items = (Array.isArray(raw) ? raw : (raw as { data?: unknown[]; reviews?: unknown[]; items?: unknown[] } | null)?.data || (raw as { reviews?: unknown[] })?.reviews || (raw as { items?: unknown[] })?.items || []) as Array<Record<string, unknown>>;
  return items.map((r, i) => ({
    id: `${platform}-review-${i}`,
    platform,
    review_id: (r.id as string) || (r.review_id as string) || '-',
    rating: Number(r.rating ?? 0),
    sentiment: (r.sentiment as string) || (r.sentiment_label as string) || '-',
    content: ((r.content as string) || (r.text as string) || (r.body as string) || '').slice(0, 80),
  }));
}

function PlatformBadge({ platform }: { platform: Platform }) {
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${PLATFORM_COLORS[platform]}`}>
      {PLATFORM_LABELS[platform]}
    </span>
  );
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    in_stock: 'bg-green-500/15 text-green-400',
    low_stock: 'bg-yellow-500/15 text-yellow-400',
    out_of_stock: 'bg-red-500/15 text-red-400',
    active: 'bg-green-500/15 text-green-400',
    pending: 'bg-yellow-500/15 text-yellow-400',
    completed: 'bg-blue-500/15 text-blue-400',
    shipped: 'bg-indigo-500/15 text-indigo-400',
    cancelled: 'bg-red-500/15 text-red-400',
    positive: 'bg-green-500/15 text-green-400',
    neutral: 'bg-yellow-500/15 text-yellow-400',
    negative: 'bg-red-500/15 text-red-400',
  };
  const cls = map[status.toLowerCase()] || 'bg-neutral-500/15 text-neutral-400';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${cls}`}>
      {status}
    </span>
  );
}

function SkeletonTable() {
  return (
    <div className="animate-pulse space-y-3">
      <div className="flex gap-4 px-4 py-3 bg-neutral-800/50 rounded-lg">
        <div className="w-20 h-3 bg-neutral-700 rounded" />
        <div className="w-32 h-3 bg-neutral-700 rounded" />
        <div className="w-16 h-3 bg-neutral-700 rounded" />
        <div className="w-16 h-3 bg-neutral-700 rounded" />
        <div className="w-16 h-3 bg-neutral-700 rounded" />
      </div>
      {Array.from({ length: 6 }).map((_, i) => (
        <div key={i} className="flex gap-4 px-4 py-3">
          <div className="w-20 h-3 bg-neutral-800 rounded" />
          <div className="w-32 h-3 bg-neutral-800 rounded" />
          <div className="w-16 h-3 bg-neutral-800 rounded" />
          <div className="w-16 h-3 bg-neutral-800 rounded" />
          <div className="w-16 h-3 bg-neutral-800 rounded" />
        </div>
      ))}
    </div>
  );
}

export default function CrossPlatformPage() {
  const [activeTab, setActiveTab] = useState<TabKey>('products');
  const [platformFilter, setPlatformFilter] = useState<Platform | 'all'>('all');
  const [sortField, setSortField] = useState<string>('');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [products, setProducts] = useState<ProductRow[]>([]);
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [inventory, setInventory] = useState<InventoryRow[]>([]);
  const [reviews, setReviews] = useState<ReviewRow[]>([]);

  const fetchAllData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const listed = await platformAPI.list();
      const states = Array.isArray(listed) ? listed : listed.data || [];
      const available = (capability: string): Platform[] => states.filter((item: { platform: Platform; connected?: boolean; capabilities?: Record<string, { implemented?: boolean }> }) =>
        item.connected && item.capabilities?.[capability]?.implemented).map((item: { platform: Platform }) => item.platform);
      const productPlatforms = available('get_products');
      const orderPlatforms = available('get_orders');
      const inventoryPlatforms = available('get_inventory');
      const reviewPlatforms = available('get_reviews');
      const results = await Promise.allSettled([
        Promise.all(productPlatforms.map((p) => platformAPI.getProducts(p).catch(() => []))),
        Promise.all(orderPlatforms.map((p) => platformAPI.getOrders(p).catch(() => []))),
        Promise.all(inventoryPlatforms.map((p) => platformAPI.getInventory(p).catch(() => []))),
        Promise.all(reviewPlatforms.map((p) => platformAPI.getReviews(p).catch(() => []))),
      ]);

      const allProducts: ProductRow[] = [];
      const allOrders: OrderRow[] = [];
      const allInventory: InventoryRow[] = [];
      const allReviews: ReviewRow[] = [];

      if (results[0].status === 'fulfilled') {
        results[0].value.forEach((data, i) => {
          allProducts.push(...extractProducts(data, productPlatforms[i]));
        });
      }
      if (results[1].status === 'fulfilled') {
        results[1].value.forEach((data, i) => {
          allOrders.push(...extractOrders(data, orderPlatforms[i]));
        });
      }
      if (results[2].status === 'fulfilled') {
        results[2].value.forEach((data, i) => {
          allInventory.push(...extractInventory(data, inventoryPlatforms[i]));
        });
      }
      if (results[3].status === 'fulfilled') {
        results[3].value.forEach((data, i) => {
          allReviews.push(...extractReviews(data, PLATFORMS[i]));
        });
      }

      setProducts(allProducts);
      setOrders(allOrders);
      setInventory(allInventory);
      setReviews(allReviews);
    } catch (err) {
      setError('数据加载失败，请稍后重试');
      console.error('CrossPlatformPage fetch error:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAllData();
  }, [fetchAllData]);

  const handleSort = (field: string) => {
    if (sortField === field) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir('asc');
    }
  };

  const sortData = <T extends DataRow>(data: T[]): T[] => {
    if (!sortField) return data;
    return [...data].sort((a, b) => {
      const va = (a as unknown as Record<string, unknown>)[sortField];
      const vb = (b as unknown as Record<string, unknown>)[sortField];
      if (typeof va === 'number' && typeof vb === 'number') {
        return sortDir === 'asc' ? va - vb : vb - va;
      }
      const sa = String(va ?? '');
      const sb = String(vb ?? '');
      return sortDir === 'asc' ? sa.localeCompare(sb) : sb.localeCompare(sa);
    });
  };

  const filterByPlatform = <T extends { platform: Platform }>(data: T[]): T[] => {
    if (platformFilter === 'all') return data;
    return data.filter((d) => d.platform === platformFilter);
  };

  const filteredProducts = filterByPlatform(sortData(products));
  const filteredOrders = filterByPlatform(sortData(orders));
  const filteredInventory = filterByPlatform(sortData(inventory));
  const filteredReviews = filterByPlatform(sortData(reviews));

  const totalProducts = products.length;
  const totalOrders = orders.length;
  const avgInventory =
    inventory.length > 0
      ? Math.round(inventory.reduce((s, i) => s + i.quantity, 0) / inventory.length)
      : 0;
  const avgRating =
    products.length > 0
      ? (products.reduce((s, p) => s + p.rating, 0) / products.length).toFixed(1)
      : '0.0';

  const SortHeader = ({ field, children }: { field: string; children: React.ReactNode }) => (
    <th
      className="px-4 py-3 text-left text-xs font-medium text-neutral-400 uppercase tracking-wider cursor-pointer hover:text-neutral-200 transition-colors select-none"
      onClick={() => handleSort(field)}
    >
      <span className="inline-flex items-center gap-1">
        {children}
        <ArrowUpDown
          size={12}
          className={sortField === field ? 'text-indigo-400' : 'text-neutral-600'}
        />
      </span>
    </th>
  );

  const renderProductsTable = () => (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="border-b border-neutral-800">
            <SortHeader field="platform">平台</SortHeader>
            <SortHeader field="name">商品名称</SortHeader>
            <SortHeader field="sku">SKU</SortHeader>
            <SortHeader field="price">价格</SortHeader>
            <SortHeader field="stock">库存</SortHeader>
            <SortHeader field="rating">评分</SortHeader>
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-800/50">
          {filteredProducts.map((row, idx) => (
            <motion.tr
              key={row.id}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.02 }}
              className="hover:bg-neutral-800/30 transition-colors"
            >
              <td className="px-4 py-3"><PlatformBadge platform={row.platform} /></td>
              <td className="px-4 py-3 text-sm text-neutral-200 max-w-[200px] truncate">{row.name}</td>
              <td className="px-4 py-3 text-sm text-neutral-400 font-mono">{row.sku}</td>
              <td className="px-4 py-3 text-sm text-neutral-200">${row.price.toFixed(2)}</td>
              <td className="px-4 py-3 text-sm text-neutral-200">{row.stock}</td>
              <td className="px-4 py-3 text-sm">
                <span className="inline-flex items-center gap-1">
                  <Star size={12} className="text-yellow-400 fill-yellow-400" />
                  <span className="text-neutral-200">{row.rating.toFixed(1)}</span>
                </span>
              </td>
            </motion.tr>
          ))}
        </tbody>
      </table>
      {filteredProducts.length === 0 && !loading && (
        <div className="text-center py-12 text-neutral-500 text-sm">暂无商品数据</div>
      )}
    </div>
  );

  const renderOrdersTable = () => (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="border-b border-neutral-800">
            <SortHeader field="platform">平台</SortHeader>
            <SortHeader field="order_id">订单 ID</SortHeader>
            <SortHeader field="status">状态</SortHeader>
            <SortHeader field="total">金额</SortHeader>
            <SortHeader field="date">日期</SortHeader>
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-800/50">
          {filteredOrders.map((row, idx) => (
            <motion.tr
              key={row.id}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.02 }}
              className="hover:bg-neutral-800/30 transition-colors"
            >
              <td className="px-4 py-3"><PlatformBadge platform={row.platform} /></td>
              <td className="px-4 py-3 text-sm text-neutral-200 font-mono">{row.order_id}</td>
              <td className="px-4 py-3"><StatusBadge status={row.status} /></td>
              <td className="px-4 py-3 text-sm text-neutral-200">${row.total.toFixed(2)}</td>
              <td className="px-4 py-3 text-sm text-neutral-400">{row.date}</td>
            </motion.tr>
          ))}
        </tbody>
      </table>
      {filteredOrders.length === 0 && !loading && (
        <div className="text-center py-12 text-neutral-500 text-sm">暂无订单数据</div>
      )}
    </div>
  );

  const renderInventoryTable = () => (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="border-b border-neutral-800">
            <SortHeader field="platform">平台</SortHeader>
            <SortHeader field="sku">SKU</SortHeader>
            <SortHeader field="quantity">数量</SortHeader>
            <SortHeader field="status">状态</SortHeader>
            <SortHeader field="warehouse">仓库</SortHeader>
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-800/50">
          {filteredInventory.map((row, idx) => (
            <motion.tr
              key={row.id}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.02 }}
              className="hover:bg-neutral-800/30 transition-colors"
            >
              <td className="px-4 py-3"><PlatformBadge platform={row.platform} /></td>
              <td className="px-4 py-3 text-sm text-neutral-200 font-mono">{row.sku}</td>
              <td className="px-4 py-3 text-sm text-neutral-200">{row.quantity}</td>
              <td className="px-4 py-3"><StatusBadge status={row.status} /></td>
              <td className="px-4 py-3 text-sm text-neutral-400">{row.warehouse}</td>
            </motion.tr>
          ))}
        </tbody>
      </table>
      {filteredInventory.length === 0 && !loading && (
        <div className="text-center py-12 text-neutral-500 text-sm">暂无库存数据</div>
      )}
    </div>
  );

  const renderReviewsTable = () => (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="border-b border-neutral-800">
            <SortHeader field="platform">平台</SortHeader>
            <SortHeader field="review_id">ID</SortHeader>
            <SortHeader field="rating">评分</SortHeader>
            <SortHeader field="sentiment">情感</SortHeader>
            <SortHeader field="content">内容预览</SortHeader>
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-800/50">
          {filteredReviews.map((row, idx) => (
            <motion.tr
              key={row.id}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.02 }}
              className="hover:bg-neutral-800/30 transition-colors"
            >
              <td className="px-4 py-3"><PlatformBadge platform={row.platform} /></td>
              <td className="px-4 py-3 text-sm text-neutral-400 font-mono">{row.review_id}</td>
              <td className="px-4 py-3 text-sm">
                <span className="inline-flex items-center gap-1">
                  <Star size={12} className="text-yellow-400 fill-yellow-400" />
                  <span className="text-neutral-200">{row.rating.toFixed(1)}</span>
                </span>
              </td>
              <td className="px-4 py-3"><StatusBadge status={row.sentiment} /></td>
              <td className="px-4 py-3 text-sm text-neutral-400 max-w-[240px] truncate">{row.content}</td>
            </motion.tr>
          ))}
        </tbody>
      </table>
      {filteredReviews.length === 0 && !loading && (
        <div className="text-center py-12 text-neutral-500 text-sm">暂无评论数据</div>
      )}
    </div>
  );

  const renderActiveTable = () => {
    switch (activeTab) {
      case 'products': return renderProductsTable();
      case 'orders': return renderOrdersTable();
      case 'inventory': return renderInventoryTable();
      case 'reviews': return renderReviewsTable();
    }
  };

  return (
    <div className="space-y-5">
      {/* Page Header */}
      <div>
        <h2 className="text-lg font-semibold text-neutral-200">跨平台对比</h2>
        <p className="text-xs text-neutral-500 mt-0.5">统一视图对比各平台商品、订单、库存与评论数据</p>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard
          title="商品总数"
          value={totalProducts}
          icon={Package}
          color="text-indigo-400"
          bgColor="bg-indigo-500/15"
        />
        <StatCard
          title="订单总数"
          value={totalOrders}
          icon={ShoppingCart}
          color="text-emerald-400"
          bgColor="bg-emerald-500/15"
        />
        <StatCard
          title="平均库存"
          value={avgInventory}
          icon={Warehouse}
          color="text-amber-400"
          bgColor="bg-amber-500/15"
        />
        <StatCard
          title="平均评分"
          value={avgRating}
          icon={Star}
          color="text-yellow-400"
          bgColor="bg-yellow-500/15"
        />
      </div>

      {/* Tab Navigation + Filter */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-1 bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-1">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => {
                  setActiveTab(tab.key);
                  setSortField('');
                }}
                className={`relative flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'text-white'
                    : 'text-neutral-400 hover:text-neutral-200'
                }`}
              >
                {isActive && (
                  <motion.div
                    layoutId="crossPlatformTab"
                    className="absolute inset-0 bg-indigo-500/20 border border-indigo-500/30 rounded-lg"
                    transition={{ type: 'spring', bounce: 0.2, duration: 0.5 }}
                  />
                )}
                <Icon size={14} className="relative z-10" />
                <span className="relative z-10">{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          <Filter size={14} className="text-neutral-500" />
          <select
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value as Platform | 'all')}
            className="px-3 py-1.5 text-sm bg-neutral-900 border border-neutral-800 rounded-lg text-neutral-200 focus:outline-none focus:ring-1 focus:ring-indigo-500/30 focus:border-indigo-500/30"
          >
            <option value="all">全部平台</option>
            {PLATFORMS.map((p) => (
              <option key={p} value={p}>{PLATFORM_LABELS[p]}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Error State */}
      {error && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-sm text-red-300"
        >
          {error}
        </motion.div>
      )}

      {/* Data Table */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <AnimatePresence mode="wait">
          {loading ? (
            <motion.div
              key="skeleton"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="p-4"
            >
              <SkeletonTable />
            </motion.div>
          ) : (
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.2 }}
            >
              {renderActiveTable()}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
