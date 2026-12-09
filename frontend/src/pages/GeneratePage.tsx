import { useEffect, useMemo, useRef, useState } from 'react';
import { ApiError, apiClient } from '../api/client';
import { MonitorBand } from '../components/MonitorBand';
import { MonitorModal } from '../components/MonitorModal';
import { describeTaskStatus, type UseTaskResult } from '../hooks/useTask';
import type {
  GenerationMode,
  LoraInfo,
  MonitorSummary,
  PosterOverlayConfig,
  Txt2ImgParams,
} from '../types';
import { exportCanvasPng, renderPosterToCanvas } from '../utils/canvasPoster';

interface GeneratePageProps {
  mode: GenerationMode;
  setMode: (mode: GenerationMode) => void;
  initImage: string;
  setInitImage: (dataUrl: string) => void;
  strength: number;
  setStrength: (val: number) => void;
  templateName: string;
  params: Txt2ImgParams;
  setParams: React.Dispatch<React.SetStateAction<Txt2ImgParams>>;
  posterCfg: PosterOverlayConfig;
  setPosterCfg: React.Dispatch<React.SetStateAction<PosterOverlayConfig>>;
  defaultPosterCfg: PosterOverlayConfig;
  loras: LoraInfo[];
  monitor: MonitorSummary | null;
  taskCtrl: UseTaskResult;
  candidateUrls: string[];
  candidateSeeds: number[];
  selectedCandIdx: number;
  setSelectedCandIdx: (idx: number) => void;
  onGoTemplates: () => void;
}

export function GeneratePage({
  mode,
  setMode,
  initImage,
  setInitImage,
  strength,
  setStrength,
  templateName,
  params,
  setParams,
  posterCfg,
  setPosterCfg,
  defaultPosterCfg,
  loras,
  monitor,
  taskCtrl,
  candidateUrls,
  candidateSeeds,
  selectedCandIdx,
  setSelectedCandIdx,
  onGoTemplates,
}: GeneratePageProps) {
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [monModalOpen, setMonModalOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const activeUrl = candidateUrls[selectedCandIdx] ?? candidateUrls[0] ?? null;
  const activeSeed = candidateSeeds[selectedCandIdx] ?? candidateSeeds[0] ?? '—';

  // Redraw Canvas whenever selected base image or poster text/options change
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    void renderPosterToCanvas(canvas, activeUrl, posterCfg);
  }, [activeUrl, posterCfg]);

  const statusInfo = useMemo(() => describeTaskStatus(taskCtrl.task), [taskCtrl.task]);
  const progressPct = taskCtrl.task?.progress ?? (candidateUrls.length > 0 ? 100 : 0);

  async function handleSubmit() {
    setFormError(null);
    const trimmed = params.prompt.trim();
    if (!trimmed) {
      setFormError('请输入正向提示词');
      return;
    }
    if (trimmed.length > 300) {
      setFormError('正向提示词长度不能超过 300 字符');
      return;
    }
    if (params.width % 8 !== 0 || params.height % 8 !== 0) {
      setFormError('画幅宽高必须为 8 的倍数');
      return;
    }

    if (mode === 'img2img' && !initImage) {
      setFormError('图生图模式请先上传参考底图，或点击“引用当前底图”');
      return;
    }

    setSubmitting(true);
    try {
      const common = {
        ...params,
        prompt: trimmed,
        lora_name: params.lora_name || null,
      };
      const res =
        mode === 'img2img'
          ? await apiClient.submitImg2Img({
              ...common,
              init_image_base64: initImage,
              strength,
            })
          : await apiClient.submitTxt2Img(common);
      taskCtrl.watchTask(res.task_id);
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
      } else {
        setFormError('提交任务失败，请检查后端连接');
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleUploadRef(file: File | undefined) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setInitImage(reader.result);
        setFormError(null);
      }
    };
    reader.readAsDataURL(file);
  }

  async function handleUseCurrentCandidate() {
    if (!activeUrl) return;
    try {
      const resp = await fetch(activeUrl);
      const blob = await resp.blob();
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result === 'string') {
          setInitImage(reader.result);
          setFormError(null);
        }
      };
      reader.readAsDataURL(blob);
    } catch {
      setFormError('读取当前候选图失败');
    }
  }

  async function handleExport() {
    if (!canvasRef.current) return;
    setExporting(true);
    try {
      await renderPosterToCanvas(canvasRef.current, activeUrl, posterCfg);
      await exportCanvasPng(canvasRef.current, `poster_seed_${activeSeed}.png`);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Canvas 导出失败');
    } finally {
      setExporting(false);
    }
  }

  const sizeValue = `${params.width}x${params.height}`;

  return (
    <main className="page-wrap gen-stack">
      {/* 顶部精简实时监控状态带（第 4 格嵌入任务进度） */}
      <MonitorBand
        summary={monitor}
        onOpenDetail={() => setMonModalOpen(true)}
        task={taskCtrl.task}
        statusInfo={statusInfo}
        progressPct={progressPct}
        hasCandidates={candidateUrls.length > 0}
      />

      {/* 主体两栏工作台 */}
      <div className="workspace-grid">
        {/* 左栏：生成参数表单 */}
        <section className="panel param-panel">
          <div className="param-fields">
            <div className="section-head" style={{ marginBottom: 2, alignItems: 'center' }}>
              <h2 className="serif section-title">生成参数</h2>
              <div className="mode-switch" role="tablist" aria-label="生成模式">
                <button
                  type="button"
                  className={`mode-btn ${mode === 'txt2img' ? 'active' : ''}`}
                  onClick={() => setMode('txt2img')}
                >
                  文生图
                </button>
                <button
                  type="button"
                  className={`mode-btn ${mode === 'img2img' ? 'active' : ''}`}
                  onClick={() => setMode('img2img')}
                >
                  图生图
                </button>
              </div>
            </div>

            {mode === 'img2img' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div className="lbl" style={{ marginBottom: 0 }}>
                  <span>参考底图 (img2img)</span>
                  <span className="mono">{initImage ? '已载入' : '未选择'}</span>
                </div>
                <div className="ref-upload-box">
                  {initImage ? (
                    <img src={initImage} alt="参考底图" className="ref-thumb" />
                  ) : (
                    <div
                      className="ref-thumb muted"
                      style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10.5 }}
                    >
                      无图
                    </div>
                  )}
                  <div style={{ flex: 1, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      style={{ display: 'none' }}
                      onChange={(e) => handleUploadRef(e.target.files?.[0])}
                    />
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      上传本地图
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={!activeUrl}
                      onClick={handleUseCurrentCandidate}
                    >
                      引用当前底图
                    </button>
                    {initImage && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => setInitImage('')}
                      >
                        清除
                      </button>
                    )}
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12 }}>
                  <span className="muted" style={{ whiteSpace: 'nowrap' }}>重绘强度</span>
                  <input
                    type="range"
                    min={10}
                    max={95}
                    step={5}
                    value={Math.round(strength * 100)}
                    style={{ flex: 1, accentColor: 'var(--accent)' }}
                    onChange={(e) => setStrength(Number(e.target.value) / 100)}
                  />
                  <span className="mono" style={{ width: 34, textAlign: 'right' }}>
                    {strength.toFixed(2)}
                  </span>
                </div>
              </div>
            )}

            <div>
              <div className="lbl"><span>当前模板</span></div>
              <div className="tpl-box">
                <span style={{ fontWeight: 600 }}>{templateName}</span>
                <button
                  type="button"
                  onClick={onGoTemplates}
                  style={{
                    background: 'none',
                    border: 0,
                    padding: 0,
                    color: 'var(--accent)',
                    cursor: 'pointer',
                    fontSize: 12,
                  }}
                >
                  更换模板
                </button>
              </div>
            </div>

            <div>
              <div className="lbl">
                <span>正向提示词</span>
                <span className="mono">{params.prompt.length} / 300</span>
              </div>
              <textarea
                className="field mono prompt-area"
                maxLength={300}
                value={params.prompt}
                onChange={(e) => setParams((p) => ({ ...p, prompt: e.target.value }))}
              />
            </div>

            <div>
              <div className="lbl">
                <span>负面提示词</span>
                <span className="mono">{params.negative.length} / 300</span>
              </div>
              <textarea
                className="field mono prompt-area"
                maxLength={300}
                value={params.negative}
                onChange={(e) => setParams((p) => ({ ...p, negative: e.target.value }))}
              />
            </div>

            <div className="grid-2">
              <label>
                <div className="lbl"><span>采样步数 (8–40)</span></div>
                <input
                  type="number"
                  min={8}
                  max={40}
                  className="field mono"
                  value={params.steps}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, steps: Math.min(40, Math.max(8, Number(e.target.value) || 24)) }))
                  }
                />
              </label>

              <label>
                <div className="lbl"><span>CFG (1.0–15.0)</span></div>
                <input
                  type="number"
                  step={0.5}
                  min={1}
                  max={15}
                  className="field mono"
                  value={params.cfg}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, cfg: Math.min(15, Math.max(1, Number(e.target.value) || 7.0)) }))
                  }
                />
              </label>

              <label>
                <div className="lbl"><span>画幅尺寸</span></div>
                <select
                  className="field mono"
                  value={sizeValue}
                  onChange={(e) => {
                    const [w, h] = e.target.value.split('x').map(Number);
                    setParams((p) => ({ ...p, width: w, height: h }));
                  }}
                >
                  <option value="512x768">512 × 768 (2:3 竖版)</option>
                  <option value="576x768">576 × 768 (3:4 竖版)</option>
                  <option value="448x768">448 × 768 (9:16 竖屏)</option>
                  <option value="512x640">512 × 640 (4:5 社媒)</option>
                  <option value="512x512">512 × 512 (1:1 方形)</option>
                  <option value="640x640">640 × 640 (1:1 高清)</option>
                  <option value="768x576">768 × 576 (4:3 横版)</option>
                  <option value="768x512">768 × 512 (3:2 横版)</option>
                  <option value="768x448">768 × 448 (16:9 横幅)</option>
                </select>
              </label>

              <label>
                <div className="lbl"><span>候选张数</span></div>
                <select
                  className="field mono"
                  value={params.num_images}
                  onChange={(e) => setParams((p) => ({ ...p, num_images: Number(e.target.value) }))}
                >
                  <option value={4}>4 张（多 seed）</option>
                  <option value={2}>2 张</option>
                  <option value={1}>1 张</option>
                </select>
              </label>
            </div>

            <div className="grid-2">
              <label>
                <div className="lbl"><span>Seed（空则随机）</span></div>
                <input
                  type="number"
                  className="field mono"
                  placeholder="自动回写"
                  value={params.seed ?? ''}
                  onChange={(e) =>
                    setParams((p) => ({
                      ...p,
                      seed: e.target.value === '' ? null : Number(e.target.value),
                    }))
                  }
                />
              </label>

              <label>
                <div className="lbl"><span>风格 LoRA</span></div>
                <select
                  className="field mono"
                  value={params.lora_name ?? ''}
                  onChange={(e) => setParams((p) => ({ ...p, lora_name: e.target.value || null }))}
                >
                  <option value="">不使用</option>
                  {loras.map((l) => (
                    <option key={l.name} value={l.name}>
                      {l.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12 }}>
              <span className="muted" style={{ whiteSpace: 'nowrap' }}>LoRA 权重</span>
              <input
                type="range"
                min={0}
                max={120}
                value={Math.round(params.lora_scale * 100)}
                style={{ flex: 1, accentColor: 'var(--accent)' }}
                onChange={(e) => setParams((p) => ({ ...p, lora_scale: Number(e.target.value) / 100 }))}
              />
              <span className="mono" style={{ width: 34, textAlign: 'right' }}>
                {params.lora_scale.toFixed(2)}
              </span>
            </div>

            {formError && <div className="error-banner">{formError}</div>}
          </div>

          <div style={{ borderTop: '1px solid var(--line)', paddingTop: 12, marginTop: 14 }}>
            <button
              type="button"
              className="btn btn-main"
              style={{ width: '100%', padding: '8px 12px', fontWeight: 600 }}
              disabled={submitting}
              onClick={handleSubmit}
            >
              {submitting ? '正在提交队列…' : `开始生成（${params.num_images} 张候选）`}
            </button>
          </div>
        </section>

        {/* 右栏：2×2 候选 + Canvas 成品排版 */}
        <section className="right-col">
          {/* 双列工作面板：2×2 候选挑选 | Canvas 成品排版 */}
          <div className="panel studio-panel">
            <div style={{ display: 'flex', flexDirection: 'column' }}>
              <div className="section-head">
                <h3 className="serif section-title">
                  候选图挑选{' '}
                  <span className="muted" style={{ fontSize: 12, fontWeight: 400, marginLeft: 6 }}>
                    点击选为底图
                  </span>
                </h3>
                <span className="mono muted" style={{ fontSize: 11.5 }}>
                  {candidateSeeds.length > 0
                    ? `seed ${candidateSeeds[0]}–${candidateSeeds[candidateSeeds.length - 1]}`
                    : '暂无候选'}
                </span>
              </div>

              <div className="cand-grid">
                {candidateUrls.map((url, idx) => {
                  const seed = candidateSeeds[idx];
                  const isSel = idx === selectedCandIdx;
                  return (
                    <div
                      key={`${url}-${idx}`}
                      className={`cand-card ${isSel ? 'sel' : ''}`}
                      onClick={() => setSelectedCandIdx(idx)}
                    >
                      <div className="cand-img-wrap">
                        <img src={url} alt={`候选图 seed ${seed}`} />
                      </div>
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          marginTop: 6,
                          fontSize: 11.5,
                        }}
                      >
                        <span className="mono">seed {seed ?? idx + 1}</span>
                        <span style={{ color: isSel ? 'var(--accent)' : 'var(--muted)' }}>
                          {isSel ? '已选底图' : '选为底图'}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="canvas-col">
              <div className="section-head">
                <h3 className="serif section-title">Canvas 成品排版</h3>
                <span className="mono muted" style={{ fontSize: 11.5 }}>1080 × 1528 PNG</span>
              </div>

              <div className="canvas-editor-grid">
                <div>
                  <canvas ref={canvasRef} className="poster-canvas" />
                  <div className="muted mono" style={{ fontSize: 11, textAlign: 'center', marginTop: 6 }}>
                    当前底图：seed {activeSeed}
                  </div>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 12 }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    <label>
                      <div className="lbl"><span>顶部标签</span></div>
                      <input
                        className="field"
                        value={posterCfg.tag}
                        onChange={(e) => setPosterCfg((c) => ({ ...c, tag: e.target.value }))}
                      />
                    </label>
                    <label>
                      <div className="lbl"><span>主标题（可用 / 换行）</span></div>
                      <input
                        className="field"
                        value={posterCfg.title}
                        onChange={(e) => setPosterCfg((c) => ({ ...c, title: e.target.value }))}
                      />
                    </label>
                    <label>
                      <div className="lbl"><span>副标题</span></div>
                      <input
                        className="field"
                        value={posterCfg.subtitle}
                        onChange={(e) => setPosterCfg((c) => ({ ...c, subtitle: e.target.value }))}
                      />
                    </label>
                    <label>
                      <div className="lbl"><span>行动按钮</span></div>
                      <input
                        className="field"
                        value={posterCfg.button}
                        onChange={(e) => setPosterCfg((c) => ({ ...c, button: e.target.value }))}
                      />
                    </label>
                    <label>
                      <div className="lbl"><span>页脚品牌</span></div>
                      <input
                        className="field"
                        value={posterCfg.footer}
                        onChange={(e) => setPosterCfg((c) => ({ ...c, footer: e.target.value }))}
                      />
                    </label>
                    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, paddingTop: 2, fontSize: 12 }}>
                      <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer', whiteSpace: 'nowrap' }}>
                        <input
                          type="checkbox"
                          style={{ accentColor: 'var(--accent)' }}
                          checked={posterCfg.showWatermark}
                          onChange={(e) => setPosterCfg((c) => ({ ...c, showWatermark: e.target.checked }))}
                        />
                        叠加水印
                      </label>
                      <label style={{ display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer', whiteSpace: 'nowrap' }}>
                        <input
                          type="checkbox"
                          style={{ accentColor: 'var(--accent)' }}
                          checked={posterCfg.showQr}
                          onChange={(e) => setPosterCfg((c) => ({ ...c, showQr: e.target.checked }))}
                        />
                        二维码占位
                      </label>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 8, paddingTop: 12, borderTop: '1px solid var(--line)' }}>
                    <button
                      type="button"
                      className="btn"
                      style={{ flex: 1 }}
                      onClick={() => setPosterCfg(defaultPosterCfg)}
                    >
                      重置
                    </button>
                    <button
                      type="button"
                      className="btn btn-main"
                      style={{ flex: 1, fontWeight: 600 }}
                      disabled={exporting}
                      onClick={handleExport}
                    >
                      {exporting ? '导出中…' : '导出 PNG'}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>

      <MonitorModal open={monModalOpen} summary={monitor} onClose={() => setMonModalOpen(false)} />
    </main>
  );
}
