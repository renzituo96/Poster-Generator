import { useMemo, useState } from 'react';
import type { TemplateItem } from '../types';

interface TemplateMarketPageProps {
  templates: TemplateItem[];
  onApplyTemplate: (tpl: TemplateItem) => void;
}

const CATEGORIES = ['全部', '校园', '电商', '活动', '招聘', '我的收藏'];
const FAV_KEY = 'poster-fav-templates';

function loadFavorites(): string[] {
  try {
    const raw = localStorage.getItem(FAV_KEY);
    return raw ? (JSON.parse(raw) as string[]) : ['campus_coffee', 'club_recruit'];
  } catch {
    return ['campus_coffee'];
  }
}

export function TemplateMarketPage({ templates, onApplyTemplate }: TemplateMarketPageProps) {
  const [category, setCategory] = useState('全部');
  const [search, setSearch] = useState('');
  const [favorites, setFavorites] = useState<string[]>(loadFavorites);

  function toggleFav(id: string) {
    setFavorites((prev) => {
      const next = prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id];
      try {
        localStorage.setItem(FAV_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage error
      }
      return next;
    });
  }

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return templates.filter((t) => {
      if (category === '我的收藏' && !favorites.includes(t.id)) return false;
      if (category !== '全部' && category !== '我的收藏' && t.category !== category) return false;
      if (!q) return true;
      return (
        t.name.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        t.prompt.toLowerCase().includes(q)
      );
    });
  }, [templates, category, search, favorites]);

  return (
    <main className="page-wrap" style={{ padding: 20 }}>
      <div className="page-header">
        <div>
          <h1 className="serif" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>
            提示词模板市场
          </h1>
          <p className="muted" style={{ margin: '4px 0 0', fontSize: 12 }}>
            每张封面均为该组参数真实生成的底图；套用后自动回填生成页，可继续微调。
          </p>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
          <div style={{ display: 'flex', gap: 6, marginRight: 8 }}>
            {CATEGORIES.map((c) => (
              <button
                key={c}
                type="button"
                className={`chip ${category === c ? 'on' : ''}`}
                onClick={() => setCategory(c)}
              >
                {c}
              </button>
            ))}
          </div>
          <input
            className="field"
            style={{ width: 210 }}
            placeholder="搜索模板名称或标签"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <div className="tpl-grid">
        {filtered.map((t) => {
          const isFav = favorites.includes(t.id);
          return (
            <article key={t.id} className="panel tpl-card">
              <div className="tpl-cover">
                <img src={t.cover} alt={t.name} />
              </div>
              <div style={{ padding: 12, flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8 }}>
                    <h3 className="serif" style={{ margin: 0, fontSize: 14.5, fontWeight: 700 }}>
                      {t.name}
                    </h3>
                    <span className="tag">{t.category}</span>
                  </div>
                  <div className="mono muted" style={{ fontSize: 11.5, marginTop: 4 }}>
                    {t.steps} 步 · CFG {t.cfg} · {t.width}×{t.height}
                  </div>
                </div>

                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    marginTop: 12,
                    paddingTop: 10,
                    borderTop: '1px solid var(--line)',
                  }}
                >
                  <span className="muted" style={{ fontSize: 11.5 }}>套用 {t.uses} 次</span>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      style={isFav ? { color: 'var(--accent)', borderColor: 'var(--accent)' } : undefined}
                      onClick={() => toggleFav(t.id)}
                    >
                      {isFav ? '已收藏' : '收藏'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-main btn-sm"
                      onClick={() => onApplyTemplate(t)}
                    >
                      套用
                    </button>
                  </div>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </main>
  );
}
