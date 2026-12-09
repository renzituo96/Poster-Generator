export type TaskStatus = 'queued' | 'running' | 'succeeded' | 'failed';
export type TaskStage = 'queued' | 'sampling' | 'decoding' | 'succeeded' | 'failed';
export type GenerationMode = 'txt2img' | 'img2img';

export interface PosterOverlayConfig {
  tag: string;
  title: string;
  subtitle: string;
  button: string;
  footer: string;
  showWatermark: boolean;
  showQr: boolean;
}

export interface TemplateItem {
  id: string;
  name: string;
  category: string;
  cover: string;
  prompt: string;
  negative: string;
  steps: number;
  cfg: number;
  width: number;
  height: number;
  seed: number;
  lora_name: string;
  lora_scale: number;
  uses: number;
  poster: Omit<PosterOverlayConfig, 'showWatermark' | 'showQr'>;
}

export interface Txt2ImgParams {
  prompt: string;
  negative: string;
  steps: number;
  cfg: number;
  width: number;
  height: number;
  seed: number | null;
  num_images: number;
  template_id: string | null;
  lora_name: string | null;
  lora_scale: number;
}

export interface Img2ImgParams extends Txt2ImgParams {
  init_image_base64: string;
  strength: number;
}

export interface TaskSubmitResponse {
  task_id: string;
  status: TaskStatus;
  queue_position: number;
  cached: boolean;
  message: string;
}

export interface TaskData {
  task_id: string;
  task_type: 'txt2img' | 'img2img';
  status: TaskStatus;
  stage: TaskStage;
  progress: number;
  queue_position: number;
  params: Txt2ImgParams & Record<string, unknown>;
  image_urls: string[];
  seeds: number[];
  error: string | null;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  duration_ms: number | null;
  step_done?: number;
  total_steps?: number;
}

export interface LoraInfo {
  name: string;
  path: string;
  description: string;
}

export interface AlertRuleStatus {
  name: string;
  window: string;
  firing: boolean;
  status: string;
}

export interface TelemetryPoint {
  ts: string;
  req_per_min: number;
  err_per_min: number;
  p50_s: number;
  p95_s: number;
  queue_len: number;
  gpu_util: number;
  mem_pct: number;
  temp_c: number;
}

export interface MonitorSummary {
  queue_len: number;
  queue_max: number;
  req_per_min: number;
  req_10m: number;
  p50_s: number;
  p95_s: number;
  fail_rate_pct: number;
  gpu: {
    name: string;
    gpu_util: number;
    mem_used_mb: number;
    mem_total_mb: number;
    mem_percent: number;
    temp_c: number;
    available: boolean;
  };
  alerts: AlertRuleStatus[];
  series: TelemetryPoint[];
  recent_logs: string[];
}
