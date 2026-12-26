import { memo, useState } from 'react';
import { ThumbsUp, ThumbsDown, Check, X, MessageSquarePlus, DatabaseZap, CircleOff, OctagonX, TrendingDown } from 'lucide-react';
import { feedbackAPI } from '../services/api';
import { useAppStore } from '../store';
import type { FeedbackType } from '../types';

interface FeedbackButtonsProps {
  /** 消息 ID,作为 session_id 传给后端 */
  messageId: string;
  /** Agent 名称,如 marketing / customer_service */
  agent: string;
  /** 意图分类 */
  intent?: string;
  /** Agent 回复内容(作为 agent_summary) */
  agentSummary: string;
  /** 触发该回复的用户输入 */
  userInput: string;
  /** 已反馈的类型(用于高亮和禁用) */
  feedbackGiven?: FeedbackType;
  /** 反馈成功后的回调,用于更新消息状态 */
  onFeedback: (type: FeedbackType) => void;
}

interface ButtonConfig {
  type: FeedbackType;
  icon: typeof ThumbsUp;
  label: string;
  activeClass: string;
}

const buttonConfig: ButtonConfig[] = [
  { type: 'thumbs_up', icon: ThumbsUp, label: '赞', activeClass: 'text-green-400 bg-green-500/15' },
  { type: 'thumbs_down', icon: ThumbsDown, label: '踩', activeClass: 'text-red-400 bg-red-500/15' },
  { type: 'adopted', icon: Check, label: '采纳', activeClass: 'text-brand-400 bg-brand-500/15' },
  { type: 'rejected', icon: X, label: '拒绝', activeClass: 'text-orange-400 bg-orange-500/15' },
  { type: 'data_incorrect', icon: DatabaseZap, label: '数据不对', activeClass: 'text-red-400 bg-red-500/15' },
  { type: 'not_applicable', icon: CircleOff, label: '不适用', activeClass: 'text-orange-400 bg-orange-500/15' },
  { type: 'execution_failed', icon: OctagonX, label: '执行失败', activeClass: 'text-red-400 bg-red-500/15' },
  { type: 'outcome_poor', icon: TrendingDown, label: '效果不佳', activeClass: 'text-warning-400 bg-warning-500/15' },
];

function FeedbackButtons({
  messageId,
  agent,
  intent,
  agentSummary,
  userInput,
  feedbackGiven,
  onFeedback,
}: FeedbackButtonsProps) {
  const [submitting, setSubmitting] = useState(false);
  const [showComment, setShowComment] = useState(false);
  const [comment, setComment] = useState('');
  const addToast = useAppStore((s) => s.addToast);

  const handleClick = async (type: FeedbackType) => {
    if (submitting || feedbackGiven) return;
    setSubmitting(true);
    try {
      const res = await feedbackAPI.submit({
        session_id: messageId,
        user_id: 'default_user',
        agent_name: agent || 'general',
        intent: intent || '',
        user_input: userInput,
        agent_summary: agentSummary,
        feedback_type: type,
        comment,
      });
      if (res?.success) {
        onFeedback(type);
        addToast({
          type: 'action',
          title: '反馈已记录',
          message: '将用于优化后续回复',
        });
        setShowComment(false);
        setComment('');
      } else {
        addToast({
          type: 'alert',
          title: '反馈失败',
          message: res?.error || '请稍后重试',
        });
      }
    } catch (err) {
      console.error('Feedback submit failed:', err);
      addToast({
        type: 'alert',
        title: '反馈失败',
        message: '网络错误,请稍后重试',
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-2">
      <div className="flex items-center gap-1">
        {buttonConfig.map(({ type, icon: Icon, label, activeClass }) => {
          const isActive = feedbackGiven === type;
          return (
            <button
              key={type}
              onClick={() => handleClick(type)}
              disabled={!!feedbackGiven || submitting}
              className={`flex items-center gap-1 px-2 py-1 text-[11px] rounded-md transition-colors ${
                isActive
                  ? activeClass
                  : 'text-neutral-500 hover:text-neutral-300 hover:bg-neutral-800'
              } disabled:cursor-not-allowed`}
              title={label}
              aria-label={`反馈: ${label}`}
              aria-pressed={isActive}
            >
              <Icon size={12} />
              {label}
            </button>
          );
        })}
        {!feedbackGiven && (
          <button
            onClick={() => setShowComment(!showComment)}
            className="flex items-center gap-1 px-2 py-1 text-[11px] rounded-md text-neutral-500 hover:text-neutral-300 hover:bg-neutral-800 transition-colors"
            title="补充评论"
            aria-label="补充评论"
            aria-expanded={showComment}
          >
            <MessageSquarePlus size={12} />
          </button>
        )}
      </div>
      {showComment && !feedbackGiven && (
        <input
          type="text"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="补充说明(可选)..."
          className="mt-1.5 w-full px-2 py-1 text-xs bg-neutral-800 border border-neutral-700 rounded focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
          aria-label="反馈评论"
        />
      )}
      {feedbackGiven && (
        <p className="text-[10px] text-neutral-600 mt-1">已反馈 · 感谢您的评价</p>
      )}
    </div>
  );
}

export default memo(FeedbackButtons);
