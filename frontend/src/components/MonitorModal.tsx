import type { MonitorSummary, TelemetryPoint } from '../types';

interface MonitorModalProps {
  open: boolean;
  summary: MonitorSummary | null;
  onClose: () => void;
}

interface SeriesDef {
  values: number[];
  color: string;
  dashed?: boolean;
  label: string;
}

function SparkPanel({
  title,
  readout,
  series,
  maxVal,
  timestamps,
}: {
  title: string;
  readout: string;
  series: SeriesDef[];
  maxVal: number;
  timestamps: string[];
}) {
  const W = 400;
  const H = 90;
  const safeMax = Math.max(1, maxVal);
  const labelSlice =
    timestamps.length >= 3
      ? [timestamps[0], timestamps[Math.floor(timestamps.length / 2)], timestamps[timestamps.length - 1]]
      : timestamps;

  return (
    <div className="sunk" style={{ border: '1px solid var(--line)', padding: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 6 }}>
        <span style={{ fontWeight: 600, fontSize: 12 }}>{title}</span>
        <span className="mono" style={{ fontSize: 12 }}>{readout}</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 90 }} preserveAspectRatio="none">
        {[0.33, 0.66].map((g) => (
          <line key={g} x1={0} x2={W} y1={H * g} y2={H * g} stroke="var(--line)" strokeWidth={0.8} />
        ))}
        {series.map((s) => {
          const pts = (s.values.length >= 2 ? s.values : [s.values[0] ?? 0, s.values[0] ?? 0])
            .map((v, i, arr) => {
              const x = (i / Math.max(1, arr.length - 1)) * W;
              const y = H - Math.min(1, Math.max(0, v / safeMax)) * H;
              return `${x.toFixed(1)},${y.toFixed(1)}`;
            })
            .join(' ');
          return (
            <polyline
              key={s.label}
              points={pts}
              fill="none"
              stroke={s.color}
              strokeWidth={1.6}
              strokeDasharray={s.dashed ? '4 3' : undefined}
            />
          );
        })}
      </svg>
      <div className="mono muted" style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, marginTop: 4 }}>
        {labelSlice.map((t, idx) => (
          <span key={idx}>{t}</span>
        ))}
      </div>
      <div style={{ display: 'flex', gap: 12, marginTop: 6, fontSize: 11 }} className="muted">
        {series.map((s) => (
          <span key={s.label} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <i style={{ display: 'inline-block', width: 10, height: 2, background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}

export function MonitorModal({ open, summary, onClose }: MonitorModalProps) {
  if (!open || !summary) return null;

  const points: TelemetryPoint[] =
    summary.series.length > 0
      ? summary.series
      : [
          {
            ts: '--:--:--',
            req_per_min: summary.req_per_min,
            err_per_min: 0,
            p50_s: summary.p50_s,
            p95_s: summary.p95_s,
            queue_len: summary.queue_len,
            gpu_util: summary.gpu.gpu_util,
            mem_pct: summary.gpu.mem_percent,
            temp_c: summary.gpu.temp_c,
          },
        ];

  const timestamps = points.map((p) => p.ts.slice(0, 5));
  const maxReq = Math.max(10, ...points.map((p) => p.req_per_min));
  const maxLat = Math.max(30, ...points.map((p) => p.p95_s));

  return (
    <div
      className="modal-mask"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="panel modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="section-head" style={{ marginBottom: 0 }}>
          <div>
            <h3 className="serif section-title" style={{ display: 'inline', marginRight: 12 }}>
              详细运行监控
            </h3>
            <span className="muted" style={{ fontSize: 12 }}>
              Prometheus /metrics + pynvml（{summary.gpu.name}）· Grafana 四面板口径
            </span>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose}>
            关闭
          </button>
        </div>

        <div className="grid-2" style={{ gap: 12 }}>
          <SparkPanel
            title="请求量与错误率"
            readout={`${summary.req_per_min} req/min`}
            maxVal={maxReq}
            timestamps={timestamps}
            series={[
              { label: '请求/分', color: 'var(--ink)', values: points.map((p) => p.req_per_min) },
              { label: '5xx 错误', color: 'var(--err)', dashed: true, values: points.map((p) => p.err_per_min) },
            ]}
          />
          <SparkPanel
            title="延迟分位 p50 / p95"
            readout={`p95 ${summary.p95_s.toFixed(1)} s`}
            maxVal={maxLat}
            timestamps={timestamps}
            series={[
              { label: 'p50 (s)', color: 'var(--teal)', values: points.map((p) => p.p50_s) },
              { label: 'p95 (s)', color: 'var(--accent)', values: points.map((p) => p.p95_s) },
            ]}
          />
          <SparkPanel
            title="任务队列长度"
            readout={`${summary.queue_len} / ${summary.queue_max}`}
            maxVal={summary.queue_max + 2}
            timestamps={timestamps}
            series={[
              { label: 'poster_queue_length', color: 'var(--ink)', values: points.map((p) => p.queue_len) },
              {
                label: `上限 ${summary.queue_max}`,
                color: 'var(--err)',
                dashed: true,
                values: points.map(() => summary.queue_max),
              },
            ]}
          />
          <SparkPanel
            title="GPU 利用率 / 显存 / 温度"
            readout={`${summary.gpu.temp_c} ℃ · ${summary.gpu.mem_percent}%`}
            maxVal={100}
            timestamps={timestamps}
            series={[
              { label: '利用率 %', color: 'var(--teal)', values: points.map((p) => p.gpu_util) },
              { label: '显存 %', color: 'var(--ink)', values: points.map((p) => p.mem_pct) },
              { label: '温度 ℃', color: 'var(--accent)', values: points.map((p) => p.temp_c) },
            ]}
          />
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1.1fr minmax(0, 1fr)', gap: 12 }}>
          <div className="sunk" style={{ border: '1px solid var(--line)', padding: 12, minWidth: 0 }}>
            <div style={{ fontWeight: 600, fontSize: 12, marginBottom: 8 }}>5 条异常告警规则</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, minmax(0, 1fr))', gap: 6 }}>
              {summary.alerts.map((a) => (
                <div key={a.name} className="panel" style={{ padding: '8px 4px', textAlign: 'center', fontSize: 11 }}>
                  <div className="mono" style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{a.name}</div>
                  <div className="muted" style={{ fontSize: 10, marginTop: 2 }}>{a.window}</div>
                  <div className={a.firing ? 'st-err' : 'st-ok'} style={{ marginTop: 3, fontWeight: 600 }}>
                    {a.status}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="sunk" style={{ border: '1px solid var(--line)', padding: 12, minWidth: 0 }}>
            <div style={{ fontWeight: 600, fontSize: 12, marginBottom: 6 }}>
              最近结构化日志 <span className="muted" style={{ fontWeight: 400, marginLeft: 8 }}>logs/app.log</span>
            </div>
            <pre
              className="mono"
              style={{
                fontSize: 11,
                lineHeight: '17px',
                overflowX: 'auto',
                margin: 0,
                maxHeight: 90,
                overflowY: 'auto',
              }}
            >
              {summary.recent_logs.length > 0 ? summary.recent_logs.slice(-5).join('\n') : '{"event":"no_logs_yet"}'}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
