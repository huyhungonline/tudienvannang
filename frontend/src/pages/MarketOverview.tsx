import { useCallback, useEffect, useState } from 'react';
import { get } from '../api/client';
import { Spinner } from '../components/Spinner';

type Trend = 'up' | 'down' | 'sideways';

type Divergence = 'bullish' | 'bearish';

interface Quote {
  price: number;
  previous: number | null;
  change: number | null;
  changePercent: number | null;
  changeBps: number | null;
  ma: Record<string, number | null>;
  trend: { short: Trend | null; medium: Trend | null };
  divergence: { rsi: Divergence | null; macd: Divergence | null };
  asOf: number | null;
}

interface MarketItem {
  symbol: string;
  label: string;
  unit: string;
  isYield: boolean;
  quote: Quote | null;
}

interface MarketGroup {
  id: string;
  title: string;
  items: MarketItem[];
}

interface Overview {
  fetchedAt: number;
  groups: MarketGroup[];
}

const REFRESH_MS = 60_000;
const MARKET_NOTE =
  'Dữ liệu tham khảo từ Yahoo Finance, có thể trễ vài phút (lợi suất trái phiếu cập nhật theo phiên giao dịch). MA là trung bình giá đóng cửa N phiên gần nhất; xanh = giá đang trên MA, đỏ = giá đang dưới MA. Xu hướng ngắn hạn: Tăng khi giá > MA20 và MA5 > MA20, Giảm khi cả hai đều thấp hơn; xu hướng trung hạn: Tăng khi giá > MA50 và MA50 > MA200, Giảm khi cả hai đều thấp hơn; còn lại là Đi ngang. Phân kì (RSI14, MACD 12-26, 40 phiên gần nhất): Âm = giá tạo đỉnh cao hơn nhưng chỉ báo tạo đỉnh thấp hơn; Dương = giá tạo đáy thấp hơn nhưng chỉ báo tạo đáy cao hơn; — = không có. Chỉ mang tính tham khảo.';
// MA50/MA200 are still computed by the backend for the medium-term trend, but
// are not shown as columns.
const MA_PERIODS = ['5', '10', '20'];

function formatChange(item: MarketItem): string {
  const q = item.quote;
  if (!q || q.change == null) return '—';
  const sign = q.change > 0 ? '+' : '';
  if (item.isYield && q.changeBps != null) return `${sign}${q.changeBps} bps`;
  const pct = q.changePercent != null ? ` (${sign}${q.changePercent.toFixed(2)}%)` : '';
  return `${sign}${q.change.toFixed(2)}${pct}`;
}

const TREND_LABEL: Record<Trend, string> = { up: '▲ Tăng', down: '▼ Giảm', sideways: '▬ Đi ngang' };
const TREND_CLASS: Record<Trend, string> = { up: 'market-up', down: 'market-down', sideways: '' };

function trendCell(trend: Trend | null | undefined) {
  return trend
    ? <td className={TREND_CLASS[trend]}>{TREND_LABEL[trend]}</td>
    : <td>—</td>;
}

const DIVERGENCE_LABEL: Record<Divergence, string> = { bearish: 'Âm', bullish: 'Dương' };

function divergenceCell(quote: Quote | null) {
  const d = quote?.divergence;
  const signals = d
    ? (['rsi', 'macd'] as const).flatMap((key) => (d[key] ? [{ key, kind: d[key] as Divergence }] : []))
    : [];
  if (signals.length === 0) return <td>—</td>;
  return (
    <td>
      {signals.map(({ key, kind }) => (
        <div key={key}>
          {DIVERGENCE_LABEL[kind]} ({key.toUpperCase()})
        </div>
      ))}
    </td>
  );
}

function changeClass(q: Quote | null): string {
  if (!q || q.change == null || q.change === 0) return '';
  return q.change > 0 ? 'market-up' : 'market-down';
}

export function MarketOverview() {
  const [data, setData] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (forceLatest = false) => {
    setLoading(true);
    try {
      setData(await get<Overview>(`/admin/market-overview${forceLatest ? '?refresh=true' : ''}`));
      setError(null);
    } catch {
      setError('Không tải được dữ liệu thị trường. Vui lòng thử lại.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(() => load(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  return (
    <div className="market-overview">
      <h3>Tổng quát thị trường</h3>
      <div className="market-toolbar">
        <button type="button" className="btn-back" onClick={() => load(true)} disabled={loading}>
          {loading ? 'Đang tải...' : '↻ Lấy dữ liệu mới nhất'}
        </button>
        {data && (
          <span className="market-updated">
            Cập nhật lúc {new Date(data.fetchedAt * 1000).toLocaleTimeString('vi-VN')}
          </span>
        )}
      </div>
      {error && <div className="form-error">{error}</div>}
      {!data && loading && <p className="loading-text"><Spinner /> Loading...</p>}
      {data?.groups.map((group) => (
        <section key={group.id} className="market-group">
          <h4>{group.title}</h4>
          <div className="market-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Chỉ tiêu</th><th>Giá hiện tại</th><th>Thay đổi so với phiên trước</th>
                {MA_PERIODS.map((n) => <th key={n}>MA{n}</th>)}
                <th>Xu hướng ngắn hạn</th><th>Xu hướng trung hạn</th><th>Phân kì (ngày)</th>
              </tr>
            </thead>
            <tbody>
              {group.items.map((item) => (
                <tr key={item.symbol}>
                  <td>{item.label}</td>
                  <td>
                    {item.quote
                      ? <strong>{item.quote.price.toFixed(item.isYield ? 3 : 2)} {item.unit}</strong>
                      : 'Không có dữ liệu'}
                  </td>
                  <td className={changeClass(item.quote)}>{formatChange(item)}</td>
                  {MA_PERIODS.map((n) => {
                    const value = item.quote?.ma?.[n];
                    if (value == null || !item.quote) return <td key={n}>—</td>;
                    return (
                      <td key={n} className={item.quote.price >= value ? 'market-up' : 'market-down'}>
                        {value.toFixed(item.isYield ? 3 : 2)}
                      </td>
                    );
                  })}
                  {trendCell(item.quote?.trend?.short)}
                  {trendCell(item.quote?.trend?.medium)}
                  {divergenceCell(item.quote)}
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </section>
      ))}
      <p className="market-note">{MARKET_NOTE}</p>
    </div>
  );
}
