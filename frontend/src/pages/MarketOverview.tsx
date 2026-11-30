import { useCallback, useEffect, useState } from 'react';
import { get } from '../api/client';
import { Spinner } from '../components/Spinner';

interface Quote {
  price: number;
  previous: number | null;
  change: number | null;
  changePercent: number | null;
  changeBps: number | null;
  ma: Record<string, number | null>;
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
const MA_PERIODS = ['5', '10', '20', '50', '200'];

function formatChange(item: MarketItem): string {
  const q = item.quote;
  if (!q || q.change == null) return '—';
  const sign = q.change > 0 ? '+' : '';
  if (item.isYield && q.changeBps != null) return `${sign}${q.changeBps} bps`;
  const pct = q.changePercent != null ? ` (${sign}${q.changePercent.toFixed(2)}%)` : '';
  return `${sign}${q.change.toFixed(2)}${pct}`;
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
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </section>
      ))}
      <p className="market-note">
        Dữ liệu tham khảo từ Yahoo Finance, có thể trễ vài phút (lợi suất trái phiếu cập nhật theo phiên giao dịch). MA là trung bình giá đóng cửa N phiên gần nhất; xanh = giá đang trên MA, đỏ = giá đang dưới MA.
      </p>
    </div>
  );
}
