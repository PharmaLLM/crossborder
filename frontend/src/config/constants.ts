/**
 * 前端集中配置常量。
 *
 * 将散落在各模块中的魔法数字(API 超时、分页默认值、WebSocket 重连间隔等)
 * 统一收敛到此处,便于统一调参。
 */

/** API 请求默认超时(毫秒) */
export const API_TIMEOUT_MS = 30000;

/** 长耗时请求(流式/批量)超时(毫秒) */
export const API_LONG_TIMEOUT_MS = 300000;

/** 列表分页默认条数 */
export const DEFAULT_PAGE_SIZE = 50;

/** 聊天历史默认条数 */
export const DEFAULT_CHAT_HISTORY_SIZE = 20;

/** WebSocket 最大重连次数 */
export const WS_MAX_RECONNECT_ATTEMPTS = 10;

/** WebSocket 基础重连延迟(毫秒),采用指数退避 */
export const WS_RECONNECT_BASE_DELAY_MS = 1000;
