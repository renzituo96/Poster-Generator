import { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import type { TaskData } from '../types';

export type WsState = 'idle' | 'connected' | 'reconnecting' | 'closed';

export interface UseTaskResult {
  task: TaskData | null;
  wsState: WsState;
  error: string | null;
  watchTask: (taskId: string) => void;
  setTaskSnapshot: (snapshot: TaskData) => void;
}

export function describeTaskStatus(task: TaskData | null): {
  badge: string;
  detail: string;
  stageIndex: number;
  tone: 'muted' | 'warn' | 'teal' | 'ok' | 'err';
} {
  if (!task) {
    return { badge: '就绪', detail: '选择模板或填写提示词后点击生成', stageIndex: 0, tone: 'muted' };
  }
  const elapsed =
    task.started_at && task.finished_at
      ? ((task.finished_at - task.started_at)).toFixed(1)
      : task.started_at
        ? Math.max(0.1, (Date.now() / 1000 - task.started_at)).toFixed(1)
        : '0.0';

  if (task.status === 'queued') {
    const ahead = Math.max(0, (task.queue_position || 1) - 1);
    return {
      badge: '排队中',
      detail: `排队中 · 前面 ${ahead} 位`,
      stageIndex: 0,
      tone: 'muted',
    };
  }
  if (task.status === 'running') {
    if (task.stage === 'decoding') {
      return {
        badge: 'VAE 解码',
        detail: `正在解码并保存原图 · 已用 ${elapsed} s`,
        stageIndex: 2,
        tone: 'teal',
      };
    }
    const steps = task.params?.steps ?? 24;
    const total = task.total_steps ?? steps * (task.params?.num_images ?? 4);
    const done = task.step_done ?? Math.round((task.progress / 90) * total);
    return {
      badge: '采样推理中',
      detail: `第 ${Math.min(done, total)} / ${total} 步 · 已用 ${elapsed} s`,
      stageIndex: 1,
      tone: 'warn',
    };
  }
  if (task.status === 'succeeded') {
    const sec = task.duration_ms ? (task.duration_ms / 1000).toFixed(1) : elapsed;
    return {
      badge: '已完成',
      detail: `已完成 · 总耗时 ${sec} s · 共 ${task.image_urls.length} 张候选`,
      stageIndex: 3,
      tone: 'ok',
    };
  }
  return {
    badge: '失败 · 可重试',
    detail: task.error || '推理执行失败',
    stageIndex: 3,
    tone: 'err',
  };
}

export function useTask(onFinished?: (task: TaskData) => void): UseTaskResult {
  const [task, setTask] = useState<TaskData | null>(null);
  const [wsState, setWsState] = useState<WsState>('idle');
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const activeIdRef = useRef<string | null>(null);
  const onFinishedRef = useRef(onFinished);
  onFinishedRef.current = onFinished;

  const cleanup = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onclose = null;
      wsRef.current.onerror = null;
      wsRef.current.onmessage = null;
      wsRef.current.close();
      wsRef.current = null;
    }
  }, []);

  const connectWs = useCallback(
    (taskId: string) => {
      cleanup();
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const ws = new WebSocket(`${proto}//${window.location.host}/ws/tasks/${encodeURIComponent(taskId)}`);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsState('connected');
        setError(null);
      };

      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data) as TaskData & { error?: string };
          if (!data.status) return;
          setTask(data);
          if (data.status === 'succeeded' || data.status === 'failed') {
            setWsState('closed');
            activeIdRef.current = null;
            cleanup();
            onFinishedRef.current?.(data);
          }
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onerror = () => {
        setError('WebSocket 连接中断，正在尝试重连');
      };

      ws.onclose = () => {
        if (activeIdRef.current !== taskId) {
          setWsState('closed');
          return;
        }
        setWsState('reconnecting');
        reconnectTimerRef.current = window.setTimeout(async () => {
          try {
            const latest = await apiClient.getTask(taskId);
            setTask(latest);
            if (latest.status === 'succeeded' || latest.status === 'failed') {
              setWsState('closed');
              activeIdRef.current = null;
              onFinishedRef.current?.(latest);
              return;
            }
          } catch {
            // Keep reconnecting
          }
          if (activeIdRef.current === taskId) {
            connectWs(taskId);
          }
        }, 1200);
      };
    },
    [cleanup],
  );

  const watchTask = useCallback(
    (taskId: string) => {
      activeIdRef.current = taskId;
      setError(null);
      apiClient
        .getTask(taskId)
        .then((snap) => {
          setTask(snap);
          if (snap.status === 'succeeded' || snap.status === 'failed') {
            setWsState('closed');
            activeIdRef.current = null;
            onFinishedRef.current?.(snap);
          } else {
            connectWs(taskId);
          }
        })
        .catch(() => {
          connectWs(taskId);
        });
    },
    [connectWs],
  );

  const setTaskSnapshot = useCallback(
    (snapshot: TaskData) => {
      cleanup();
      activeIdRef.current = null;
      setTask(snapshot);
      setWsState('closed');
      setError(null);
    },
    [cleanup],
  );

  useEffect(() => cleanup, [cleanup]);

  return { task, wsState, error, watchTask, setTaskSnapshot };
}
