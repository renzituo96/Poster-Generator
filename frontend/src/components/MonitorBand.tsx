import type { MonitorSummary, TaskData } from '../types';

interface TaskStatusView {
  badge: string;
  detail: string;
  stageIndex: number;
  tone: 'muted' | 'warn' | 'teal' | 'ok' | 'err';
}

interface MonitorBandProps {
  summary: MonitorSummary | null;
  onOpenDetail: () => void;
  task: TaskData | null;
  statusInfo: TaskStatusView;
  progressPct: number;
  hasCandidates: boolean;
}

const STAGES = ['1.排队', '2.采样', '3.解码', '4.完成'];

export function MonitorBand({
  summary,
  onOpenDetail,
  task,
  statusInfo,
  progressPct,
  hasCandidates,
}: MonitorBandProps) {
  const queueLen = summary?.queue_len ?? 0;
  const queueMax = summary?.queue_max ?? 8;
  const queuePct = Math.min(100, Math.round((queueLen / Math.max(1, queueMax)) * 100));

  const gpu = summary?.gpu;
  const tempC = gpu?.temp_c ?? 0;
  const memUsedGb = gpu ? (gpu.mem_used_mb / 1024).toFixed(1) : '0.0';
  const memTotalGb = gpu ? (gpu.mem_total_mb / 1024).toFixed(1) : '8.0';
  const memPct = Math.min(100, Math.round(gpu?.mem_percent ?? 0));

  const failRate = summary?.fail_rate_pct ?? 0;
  const firingCount = summary?.alerts.filter((a) => a.firing).length ?? 0;
  const totalAlerts = summary?.alerts.length ?? 5;

  const series = summary?.series ?? [];
  const tempPts = (series.length >= 2 ? series : [{ temp_c: tempC }, { temp_c: tempC }])
    .slice(-14)
    .map((pt, i, arr) => {
      const x = arr.length > 1 ? (i / (arr.length - 1)) * 64 : 32;
      const clamped = Math.max(30, Math.min(90, pt.temp_c || tempC));
      const y = 20 - ((clamped - 30) / 60) * 18;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  const tempTone = tempC > 80 ? 'st-err' : tempC > 72 ? 'st-warn' : 'st-ok';

  const badgeColor =
    statusInfo.tone === 'ok'
      ? 'var(--ok)'
      : statusInfo.tone === 'warn'
        ? 'var(--warn)'
        : statusInfo.tone === 'teal'
          ? 'var(--teal)'
          : statusInfo.tone === 'err'
            ? 'var(--err)'
            : 'var(--muted)';

  return (
    <section className="panel mon-strip" aria-label="实时运行监控">
      <div className="mon-cell">
        <div className="lbl" style={{ marginBottom: 2 }}>
          <span>任务队列</span>
          <span className="mono" style={{ color: 'var(--ink)', fontWeight: 600 }}>
            {queueLen} / {queueMax}
          </span>
        </div>
        <div className="meter-track">
          <div className="meter-fill" style={{ width: `${queuePct}%` }} />
        </div>
      </div>

      <div className="mon-cell" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <div>
          <div className="muted" style={{ fontSize: 11.5 }}>GPU 温度</div>
          <div className={`mono ${tempTone}`} style={{ fontSize: 13, fontWeight: 600 }}>
            {tempC} ℃ <span className="muted" style={{ fontSize: 11, fontWeight: 400 }}>/ 80℃</span>
          </div>
        </div>
        <svg viewBox="0 0 64 22" style={{ width: 64, height: 22, flexShrink: 0 }}>
          <polyline
            points={tempPts}
            fill="none"
            stroke={tempC > 80 ? 'var(--err)' : 'var(--ok)'}
            strokeWidth="1.6"
          />
        </svg>
      </div>

      <div className="mon-cell">
        <div className="lbl" style={{ marginBottom: 2 }}>
          <span>显存占用</span>
          <span className="mono" style={{ color: 'var(--ink)', fontWeight: 600 }}>
            {memUsedGb} / {memTotalGb} GB
          </span>
        </div>
        <div className="meter-track">
          <div
            className="meter-fill"
            style={{
              width: `${memPct}%`,
              background: memPct > 90 ? 'var(--err)' : 'var(--teal)',
            }}
          />
        </div>
      </div>

      {/* 精简版任务进度（无冗余状态文字） */}
      <div className="mon-cell" style={{ display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontWeight: 600, fontSize: 12 }}>任务进度</span>
            {task && (
              <span className="badge" style={{ borderColor: badgeColor, color: badgeColor, fontSize: 10.5, padding: '0 5px' }}>
                {statusInfo.badge}
              </span>
            )}
          </div>
          <span className="mono" style={{ fontWeight: 700, fontSize: 12, color: 'var(--ink)' }}>
            {progressPct}%
          </span>
        </div>

        <div className="prog-track" style={{ height: 5 }} title={task ? statusInfo.detail : undefined}>
          <div
            className="prog-fill"
            style={{
              width: `${progressPct}%`,
              background:
                task?.status === 'failed'
                  ? 'var(--err)'
                  : progressPct >= 100
                    ? 'var(--ok)'
                    : 'var(--accent)',
            }}
          />
        </div>

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
          {STAGES.map((label, idx) => {
            const isFailed = task?.status === 'failed' && idx === 3;
            const cls = isFailed
              ? 'stage-item err'
              : task?.status === 'succeeded' || (!task && hasCandidates)
                ? 'stage-item done'
                : idx < statusInfo.stageIndex
                  ? 'stage-item done'
                  : idx === statusInfo.stageIndex && task
                    ? 'stage-item cur'
                    : 'stage-item';
            return (
              <span key={label} className={cls} style={{ fontSize: 11 }}>
                <i className="stage-dot" style={{ width: 6, height: 6, marginRight: 4 }} />
                {label}
              </span>
            );
          })}
        </div>
      </div>

      <div className="mon-cell" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <div>
          <div className="muted" style={{ fontSize: 11.5 }}>告警规则 · 失败率</div>
          <div style={{ fontSize: 12.5 }}>
            <span className={firingCount > 0 ? 'st-err' : 'st-ok'} style={{ fontWeight: 600 }}>
              {firingCount === 0 ? `${totalAlerts}/${totalAlerts} 正常` : `${firingCount} 项告警`}
            </span>
            <span className="muted mono" style={{ fontSize: 11, marginLeft: 6 }}>
              {failRate.toFixed(1)}%
            </span>
          </div>
        </div>
        <button type="button" className="btn btn-sm" onClick={onOpenDetail}>
          详细面板
        </button>
      </div>
    </section>
  );
}
