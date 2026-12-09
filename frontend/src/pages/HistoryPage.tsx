import { Fragment, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type { TaskData } from '../types';

interface HistoryPageProps {
  onReplayTask: (task: TaskData) => void;
  refreshTick: number;
}

function formatTime(ts: number): string {
  const d = new Date(ts * 1000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function HistoryPage({ onReplayTask, refreshTick }: HistoryPageProps) {
  const [items, setItems] = useState<TaskData[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState('');
  const [query, setQuery] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .listTasks({
        status: statusFilter || undefined,
        q: query.trim() || undefined,
        limit: 50,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);
      })
      .catch(() => {
        // Ignore transient poll error
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [statusFilter, query, refreshTick]);

  return (
    <main className="page-wrap" style={{ padding: 20 }}>
      <div className="page-header">
        <div>
          <h1 className="serif" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>
            生成历史记录
          </h1>
          <p className="muted" style={{ margin: '4px 0 0', fontSize: 12 }}>
            持久化保存 task_id、完整参数 JSON、结果地址与状态，支持一键“再来一次”复现。
          </p>
        </div>

        <div style={{ display: 'flex', gap: 8 }}>
          <select
            className="field"
            style={{ width: 120 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">全部状态</option>
            <option value="succeeded">已完成</option>
            <option value="failed">失败</option>
            <option value="running">生成中</option>
            <option value="queued">排队中</option>
          </select>
          <input
            className="field"
            style={{ width: 220 }}
            placeholder="按 task_id 或提示词搜索"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      <div className="panel" style={{ overflow: 'hidden' }}>
        <table className="his-table">
          <thead>
            <tr>
              <th style={{ width: 64 }}>缩略图</th>
              <th>task_id</th>
              <th>提示词摘要</th>
              <th>关键参数</th>
              <th>状态</th>
              <th>耗时</th>
              <th>时间</th>
              <th style={{ textAlign: 'right' }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={8} className="muted" style={{ textAlign: 'center', padding: 28 }}>
                  {loading ? '正在加载记录…' : '暂无匹配的历史记录'}
                </td>
              </tr>
            ) : (
              items.map((item) => {
                const isExpanded = expandedId === item.task_id;
                const p = item.params;
                const seedRange =
                  item.seeds.length > 1
                    ? `${item.seeds[0]}–${item.seeds[item.seeds.length - 1]}`
                    : item.seeds[0] ?? p.seed ?? '—';
                const statusLabel =
                  item.status === 'succeeded'
                    ? '已完成'
                    : item.status === 'failed'
                      ? '失败'
                      : item.status === 'running'
                        ? '生成中'
                        : '排队中';
                const statusCls =
                  item.status === 'succeeded'
                    ? 'st-ok'
                    : item.status === 'failed'
                      ? 'st-err'
                      : 'st-warn';

                return (
                  <Fragment key={item.task_id}>
                    <tr>
                      <td>
                        <div className="thumb-box">
                          {item.image_urls[0] ? (
                            <img src={item.image_urls[0]} alt={item.task_id} />
                          ) : (
                            <span className="muted" style={{ fontSize: 10.5 }}>无图</span>
                          )}
                        </div>
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        <span>{item.task_id}</span>
                        <span className="tag" style={{ marginLeft: 6 }}>{item.task_type}</span>
                      </td>
                      <td
                        className="mono muted"
                        style={{
                          fontSize: 12,
                          maxWidth: 320,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {p.prompt}
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {p.steps}步 · CFG {p.cfg} · {p.width}×{p.height} · seed {seedRange}
                      </td>
                      <td className={statusCls} style={{ fontWeight: 600 }}>
                        {statusLabel}
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {item.duration_ms ? `${(item.duration_ms / 1000).toFixed(1)} s` : '—'}
                      </td>
                      <td className="mono muted" style={{ fontSize: 12 }}>
                        {formatTime(item.created_at)}
                      </td>
                      <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ marginRight: 6 }}
                          onClick={() => setExpandedId(isExpanded ? null : item.task_id)}
                        >
                          {isExpanded ? '收起' : '参数'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-main btn-sm"
                          onClick={() => onReplayTask(item)}
                        >
                          再来一次
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr>
                        <td />
                        <td colSpan={7} className="sunk">
                          <div className="mono" style={{ fontSize: 11.5, lineHeight: '19px', whiteSpace: 'pre-wrap' }}>
                            {item.error && (
                              <div className="st-err" style={{ marginBottom: 4 }}>
                                error: {item.error}
                              </div>
                            )}
                            <span className="muted">
                              {JSON.stringify(
                                item.params.init_image_base64
                                  ? { ...item.params, init_image_base64: '<base64>' }
                                  : item.params,
                              )}
                            </span>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="muted" style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginTop: 12 }}>
        <span>共 {total} 条记录 · SQLite tasks.db</span>
        <span className="mono">按创建时间倒序</span>
      </div>
    </main>
  );
}
