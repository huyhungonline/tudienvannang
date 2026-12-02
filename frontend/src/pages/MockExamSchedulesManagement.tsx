import { useCallback, useEffect, useState } from 'react';
import { get, put } from '../api/client';
import { Spinner } from '../components/Spinner';

interface Schedule { cert: string; name: string; examAt: string | null }
interface Registration { id: string; cert: string; exam_at: string | null; full_name: string; email: string; occupation: string; created_at: string }

export function MockExamSchedulesManagement() {
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [registrations, setRegistrations] = useState<Registration[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingCert, setSavingCert] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, r] = await Promise.all([
        get<{ schedules: Schedule[] }>('/mock-exams/schedules'),
        get<{ registrations: Registration[] }>('/mock-exams/registrations'),
      ]);
      setSchedules(s.schedules);
      setValues(Object.fromEntries(s.schedules.map((x) => [x.cert, x.examAt ?? ''])));
      setRegistrations(r.registrations);
    } catch {
      setError('Không tải được dữ liệu.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async (cert: string) => {
    setSavingCert(cert);
    setError(null);
    try {
      await put(`/mock-exams/schedules/${cert}`, { exam_at: values[cert] || null });
      await load();
    } catch {
      setError('Không lưu được thời gian thi thử.');
    } finally {
      setSavingCert(null);
    }
  };

  const nameOf = (cert: string) => schedules.find((s) => s.cert === cert)?.name ?? cert;
  const fmt = (v: string | null) => (v ? v.replace('T', ' ') : '—');

  if (loading) return <Spinner />;

  return (
    <div className="admin-section">
      <h2>Cài đặt thời gian thi thử</h2>
      {error && <p className="form-error" role="alert">{error}</p>}
      <table className="admin-table">
        <thead><tr><th>Chứng chỉ</th><th>Ngày giờ thi thử</th><th /></tr></thead>
        <tbody>
          {schedules.map((s) => (
            <tr key={s.cert}>
              <td>{s.name}</td>
              <td>
                <input type="datetime-local" aria-label={`Ngày giờ thi thử ${s.name}`}
                       value={values[s.cert] ?? ''}
                       onChange={(e) => setValues({ ...values, [s.cert]: e.target.value })} />
              </td>
              <td><button className="btn-submit" disabled={savingCert === s.cert} onClick={() => save(s.cert)}>Lưu</button></td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Danh sách đăng kí thi thử</h3>
      {registrations.length === 0 ? <p>Chưa có đăng kí nào.</p> : (
        <table className="admin-table">
          <thead><tr><th>Chứng chỉ</th><th>Ngày giờ thi</th><th>Họ tên</th><th>Email</th><th>Ngành nghề</th><th>Đăng kí lúc</th></tr></thead>
          <tbody>
            {registrations.map((r) => (
              <tr key={r.id}>
                <td>{nameOf(r.cert)}</td><td>{fmt(r.exam_at)}</td><td>{r.full_name}</td>
                <td>{r.email}</td><td>{r.occupation}</td><td>{new Date(r.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
