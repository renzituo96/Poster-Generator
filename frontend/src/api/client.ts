import type {
  Img2ImgParams,
  LoraInfo,
  MonitorSummary,
  TaskData,
  TaskSubmitResponse,
  Txt2ImgParams,
} from '../types';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(url: string, init?: RequestInit, timeoutMs = 15000): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
      signal: controller.signal,
    });

    if (!res.ok) {
      let code = `HTTP_${res.status}`;
      let message = res.statusText || '请求失败';
      try {
        const body = await res.json();
        const detail = body?.detail ?? body;
        if (typeof detail === 'string') {
          message = detail;
        } else if (Array.isArray(detail) && detail[0]?.msg) {
          code = 'VALIDATION_ERROR';
          message = detail.map((d: { loc?: string[]; msg: string }) => `${(d.loc ?? []).slice(-1)[0] ?? 'field'}: ${d.msg}`).join('; ');
        } else if (detail && typeof detail === 'object') {
          code = detail.code || code;
          message = detail.message || JSON.stringify(detail);
        }
      } catch {
        // Ignore parse error on non-JSON error body
      }
      throw new ApiError(res.status, code, message);
    }

    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError(408, 'TIMEOUT', '请求超时，请检查后端服务是否正常运行');
    }
    throw new ApiError(0, 'NETWORK_ERROR', err instanceof Error ? err.message : '网络连接失败');
  } finally {
    window.clearTimeout(timer);
  }
}

export const apiClient = {
  submitTxt2Img(payload: Txt2ImgParams): Promise<TaskSubmitResponse> {
    return request<TaskSubmitResponse>('/api/txt2img', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  submitImg2Img(payload: Img2ImgParams): Promise<TaskSubmitResponse> {
    return request<TaskSubmitResponse>('/api/img2img', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  getTask(taskId: string): Promise<TaskData> {
    return request<TaskData>(`/api/tasks/${encodeURIComponent(taskId)}`);
  },

  listTasks(params?: { status?: string; q?: string; limit?: number }): Promise<{ items: TaskData[]; total: number }> {
    const query = new URLSearchParams();
    if (params?.status) query.set('status', params.status);
    if (params?.q) query.set('q', params.q);
    if (params?.limit) query.set('limit', String(params.limit));
    const qs = query.toString();
    return request<{ items: TaskData[]; total: number }>(`/api/tasks${qs ? `?${qs}` : ''}`);
  },

  listLoras(): Promise<LoraInfo[]> {
    return request<LoraInfo[]>('/api/loras');
  },

  getMonitorSummary(): Promise<MonitorSummary> {
    return request<MonitorSummary>('/api/monitor/summary');
  },
};
