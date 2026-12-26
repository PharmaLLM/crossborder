import { memo, useMemo } from 'react';
import type { GraphData, NeighborGroup } from '../types';

interface EntityGraphProps {
  data: GraphData;
  height?: number;
}

interface GraphNode {
  id: string;
  label: string;
  type: string;
  x: number;
  y: number;
  isCenter: boolean;
}

interface GraphEdge {
  source: GraphNode;
  target: GraphNode;
  label: string;
}

const NODE_COLORS: Record<string, string> = {
  product: '#3b82f6',
  review: '#f59e0b',
  order: '#10b981',
  customer: '#ec4899',
  campaign: '#8b5cf6',
  default: '#06b6d4',
};

const NODE_RADIUS_CENTER = 32;
const NODE_RADIUS_NEIGHBOR = 22;

/**
 * F6: 实体关系图组件
 * 使用 SVG 绘制径向布局:中心节点为选中实体,周围节点按关系分组排列。
 * 不引入外部图可视化库,保持轻量。
 */
function EntityGraph({ data, height = 400 }: EntityGraphProps) {
  const { nodes, edges } = useMemo(() => {
    if (!data?.entity) return { nodes: [] as GraphNode[], edges: [] as GraphEdge[] };

    const width = 600;
    const centerX = width / 2;
    const centerY = height / 2;

    const allNodes: GraphNode[] = [];
    const allEdges: GraphEdge[] = [];

    // 中心节点
    const centerId = `${data.entity.type}:${data.entity.id}`;
    const centerNode: GraphNode = {
      id: centerId,
      label: String(data.entity.id).slice(0, 12),
      type: data.entity.type,
      x: centerX,
      y: centerY,
      isCenter: true,
    };
    allNodes.push(centerNode);

    // 收集所有邻居并按 link_name 分组,径向排列
    const neighbors = data.neighbors || [];
    const totalItems = neighbors.reduce((sum, g: NeighborGroup) => sum + (g.items?.length || 0), 0);

    if (totalItems === 0) {
      return { nodes: allNodes, edges: allEdges };
    }

    const radius = Math.min(height, width) * 0.38;
    let angleOffset = 0;
    const angleStep = (2 * Math.PI) / Math.max(totalItems, 1);

    neighbors.forEach((group: NeighborGroup) => {
      const items = group.items || [];
      items.slice(0, 8).forEach((item) => {
        const itemId = String(item.id || item[data.entity.type + '_id'] || JSON.stringify(item).slice(0, 8));
        const nodeLabel = String(item.name || item.title || itemId).slice(0, 14);
        const angle = angleOffset;
        angleOffset += angleStep;

        const neighborNode: GraphNode = {
          id: `${group.target_type}:${itemId}`,
          label: nodeLabel,
          type: group.target_type,
          x: centerX + radius * Math.cos(angle),
          y: centerY + radius * Math.sin(angle),
          isCenter: false,
        };

        allNodes.push(neighborNode);
        allEdges.push({
          source: centerNode,
          target: neighborNode,
          label: group.link_name,
        });
      });
    });

    return { nodes: allNodes, edges: allEdges };
  }, [data, height]);

  if (!data?.entity) {
    return (
      <div className="flex items-center justify-center text-neutral-500 text-sm" style={{ height }}>
        请选择实体以查看关系图
      </div>
    );
  }

  if (nodes.length <= 1) {
    return (
      <div className="flex items-center justify-center text-neutral-500 text-sm" style={{ height }}>
        该实体暂无关联关系
      </div>
    );
  }

  return (
    <div className="w-full overflow-hidden rounded-lg border border-neutral-800 bg-neutral-900/50" style={{ height }}>
      <svg width="100%" height={height} viewBox="0 0 600 400" preserveAspectRatio="xMidYMid meet">
        {/* 边 */}
        {edges.map((edge, i) => (
          <g key={`edge-${i}`}>
            <line
              x1={edge.source.x}
              y1={edge.source.y}
              x2={edge.target.x}
              y2={edge.target.y}
              stroke="#404040"
              strokeWidth={1}
              strokeDasharray="4 2"
            />
            <text
              x={(edge.source.x + edge.target.x) / 2}
              y={(edge.source.y + edge.target.y) / 2}
              fill="#737373"
              fontSize={8}
              textAnchor="middle"
              dy={-3}
            >
              {edge.label.length > 12 ? edge.label.slice(0, 10) + '…' : edge.label}
            </text>
          </g>
        ))}

        {/* 节点 */}
        {nodes.map((node) => {
          const color = NODE_COLORS[node.type] || NODE_COLORS.default;
          const r = node.isCenter ? NODE_RADIUS_CENTER : NODE_RADIUS_NEIGHBOR;
          return (
            <g key={node.id}>
              <circle
                cx={node.x}
                cy={node.y}
                r={r}
                fill={color}
                fillOpacity={node.isCenter ? 0.3 : 0.2}
                stroke={color}
                strokeWidth={node.isCenter ? 2 : 1}
              />
              <text
                x={node.x}
                y={node.y}
                fill="#e5e5e5"
                fontSize={node.isCenter ? 11 : 9}
                fontWeight={node.isCenter ? 600 : 400}
                textAnchor="middle"
                dominantBaseline="middle"
              >
                {node.label}
              </text>
              <text
                x={node.x}
                y={node.y + r + 10}
                fill="#737373"
                fontSize={8}
                textAnchor="middle"
              >
                {node.type}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default memo(EntityGraph);
