import { useCallback, useEffect, useState } from 'react';
import { apiClient } from './api/client';
import rawTemplates from './data/templates.json';
import { useTask } from './hooks/useTask';
import { GeneratePage } from './pages/GeneratePage';
import { HistoryPage } from './pages/HistoryPage';
import { TemplateMarketPage } from './pages/TemplateMarketPage';
import type {
  GenerationMode,
  LoraInfo,
  MonitorSummary,
  PosterOverlayConfig,
  TaskData,
  TemplateItem,
  Txt2ImgParams,
} from './types';

type PageTab = 'gen' | 'tpl' | 'his';

const templates = rawTemplates as TemplateItem[];
const initialTpl = templates[0];

const INITIAL_CANDIDATES = [
  `/outputs/candidates/cand_seed${initialTpl.seed}.png`,
  `/outputs/candidates/cand_seed${initialTpl.seed + 1}.png`,
  `/outputs/candidates/cand_seed${initialTpl.seed + 2}.png`,
  `/outputs/candidates/cand_seed${initialTpl.seed + 3}.png`,
];

const INITIAL_SEEDS = [
  initialTpl.seed,
  initialTpl.seed + 1,
  initialTpl.seed + 2,
  initialTpl.seed + 3,
];

function buildOverlayFromTpl(tpl: TemplateItem): PosterOverlayConfig {
  return {
    tag: tpl.poster.tag,
    title: tpl.poster.title,
    subtitle: tpl.poster.subtitle,
    button: tpl.poster.button,
    footer: tpl.poster.footer,
    showWatermark: true,
    showQr: true,
  };
}

export function App() {
  const [page, setPage] = useState<PageTab>('gen');
  const [theme, setTheme] = useState<'light' | 'dark'>(() =>
    document.documentElement.classList.contains('dark') ? 'dark' : 'light',
  );

  const [templateName, setTemplateName] = useState(initialTpl.name);
  const [defaultPosterCfg, setDefaultPosterCfg] = useState<PosterOverlayConfig>(() =>
    buildOverlayFromTpl(initialTpl),
  );
  const [posterCfg, setPosterCfg] = useState<PosterOverlayConfig>(() =>
    buildOverlayFromTpl(initialTpl),
  );

  const [params, setParams] = useState<Txt2ImgParams>({
    prompt: initialTpl.prompt,
    negative: initialTpl.negative,
    steps: initialTpl.steps,
    cfg: initialTpl.cfg,
    width: initialTpl.width,
    height: initialTpl.height,
    seed: initialTpl.seed,
    num_images: 4,
    template_id: initialTpl.id,
    lora_name: initialTpl.lora_name || null,
    lora_scale: initialTpl.lora_scale,
  });
  const [mode, setMode] = useState<GenerationMode>('txt2img');
  const [initImage, setInitImage] = useState<string>('');
  const [strength, setStrength] = useState<number>(0.65);

  const [loras, setLoras] = useState<LoraInfo[]>([]);
  const [monitor, setMonitor] = useState<MonitorSummary | null>(null);
  const [serviceOk, setServiceOk] = useState(true);
  const [candidateUrls, setCandidateUrls] = useState<string[]>(INITIAL_CANDIDATES);
  const [candidateSeeds, setCandidateSeeds] = useState<number[]>(INITIAL_SEEDS);
  const [selectedCandIdx, setSelectedCandIdx] = useState(0);
  const [historyRefreshTick, setHistoryRefreshTick] = useState(0);

  const handleTaskFinished = useCallback((finished: TaskData) => {
    setHistoryRefreshTick((n) => n + 1);
    if (finished.status === 'succeeded' && finished.image_urls.length > 0) {
      setCandidateUrls(finished.image_urls);
      setCandidateSeeds(finished.seeds);
      setSelectedCandIdx(0);
    }
  }, []);

  const taskCtrl = useTask(handleTaskFinished);

  // Fetch available LoRAs & latest succeeded task (if any) once on mount
  useEffect(() => {
    apiClient
      .listLoras()
      .then(setLoras)
      .catch(() => {});

    apiClient
      .listTasks({ status: 'succeeded', limit: 1 })
      .then((res) => {
        const latest = res.items[0];
        if (latest && latest.image_urls.length === 4) {
          setCandidateUrls(latest.image_urls);
          setCandidateSeeds(latest.seeds);
          setSelectedCandIdx(0);
        }
      })
      .catch(() => {});
  }, []);

  // Poll monitoring summary every 5 seconds
  useEffect(() => {
    let active = true;
    const loadMonitor = () => {
      apiClient
        .getMonitorSummary()
        .then((data) => {
          if (!active) return;
          setMonitor(data);
          setServiceOk(true);
        })
        .catch(() => {
          if (active) setServiceOk(false);
        });
    };
    loadMonitor();
    const timer = window.setInterval(loadMonitor, 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark';
    setTheme(next);
    document.documentElement.classList.toggle('dark', next === 'dark');
    try {
      localStorage.setItem('poster-theme', next);
    } catch {
      // Ignore storage error
    }
  }

  function handleApplyTemplate(tpl: TemplateItem) {
    setMode('txt2img');
    setTemplateName(tpl.name);
    setParams({
      prompt: tpl.prompt,
      negative: tpl.negative,
      steps: tpl.steps,
      cfg: tpl.cfg,
      width: tpl.width,
      height: tpl.height,
      seed: null,
      num_images: 4,
      template_id: tpl.id,
      lora_name: tpl.lora_name || null,
      lora_scale: tpl.lora_scale,
    });
    const nextOverlay = buildOverlayFromTpl(tpl);
    setDefaultPosterCfg(nextOverlay);
    setPosterCfg(nextOverlay);
    setPage('gen');
  }

  function handleReplayTask(task: TaskData) {
    const p = task.params;
    setMode(task.task_type);
    if (task.task_type === 'img2img') {
      if (typeof p.init_image_base64 === 'string') setInitImage(p.init_image_base64);
      if (typeof p.strength === 'number') setStrength(p.strength);
    }
    setTemplateName(p.template_id ? `复现 · ${p.template_id}` : `复现 · ${task.task_id}`);
    setParams({
      prompt: p.prompt,
      negative: p.negative ?? '',
      steps: p.steps,
      cfg: p.cfg,
      width: p.width,
      height: p.height,
      seed: p.seed ?? null,
      num_images: p.num_images ?? 4,
      template_id: p.template_id ?? null,
      lora_name: p.lora_name ?? null,
      lora_scale: p.lora_scale ?? 0.7,
    });
    if (task.image_urls.length > 0) {
      setCandidateUrls(task.image_urls);
      setCandidateSeeds(task.seeds);
      setSelectedCandIdx(0);
    }
    taskCtrl.setTaskSnapshot(task);
    setPage('gen');
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left">
          <div className="serif brand">
            海报工坊<span className="brand-sub">校园活动海报系统</span>
          </div>
          <nav className="nav-tabs" aria-label="主导航">
            <button
              type="button"
              className={`nav-tab ${page === 'gen' ? 'active' : ''}`}
              onClick={() => setPage('gen')}
            >
              生成
            </button>
            <button
              type="button"
              className={`nav-tab ${page === 'tpl' ? 'active' : ''}`}
              onClick={() => setPage('tpl')}
            >
              模板
            </button>
            <button
              type="button"
              className={`nav-tab ${page === 'his' ? 'active' : ''}`}
              onClick={() => setPage('his')}
            >
              历史
            </button>
          </nav>
        </div>

        <div className="topbar-right">
          <span className="muted">SD 1.5 · DPM++ 2M Karras</span>
          <span style={{ display: 'flex', alignItems: 'center' }}>
            <i
              className="status-dot"
              style={{ background: serviceOk ? 'var(--ok)' : 'var(--err)' }}
            />
            {serviceOk ? '服务正常' : '连接中断'}
          </span>
          <button type="button" className="btn btn-sm" onClick={toggleTheme}>
            {theme === 'dark' ? '亮色' : '暗色'}
          </button>
        </div>
      </header>

      {page === 'gen' && (
        <GeneratePage
          mode={mode}
          setMode={setMode}
          initImage={initImage}
          setInitImage={setInitImage}
          strength={strength}
          setStrength={setStrength}
          templateName={templateName}
          params={params}
          setParams={setParams}
          posterCfg={posterCfg}
          setPosterCfg={setPosterCfg}
          defaultPosterCfg={defaultPosterCfg}
          loras={loras}
          monitor={monitor}
          taskCtrl={taskCtrl}
          candidateUrls={candidateUrls}
          candidateSeeds={candidateSeeds}
          selectedCandIdx={selectedCandIdx}
          setSelectedCandIdx={setSelectedCandIdx}
          onGoTemplates={() => setPage('tpl')}
        />
      )}

      {page === 'tpl' && (
        <TemplateMarketPage templates={templates} onApplyTemplate={handleApplyTemplate} />
      )}

      {page === 'his' && (
        <HistoryPage onReplayTask={handleReplayTask} refreshTick={historyRefreshTick} />
      )}
    </div>
  );
}

export default App;
