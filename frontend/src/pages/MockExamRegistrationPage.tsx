import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, get, post } from '../api/client';

interface Props { cert?: string; title?: string }

export function MockExamRegistrationPage({ cert: CERT = 'qc-kentei-3', title = 'QC検定 3級 (Quản lý chất lượng)' }: Props) {
  const [examAt, setExamAt] = useState<string | null>(null);
  const [loadingSchedule, setLoadingSchedule] = useState(true);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [occupation, setOccupation] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const attempt = useRef<{ fingerprint: string; id: string } | null>(null);

  useEffect(() => {
    get<{ schedules: { cert: string; examAt: string | null }[] }>('/mock-exams/schedules')
      .then((d) => setExamAt(d.schedules.find((s) => s.cert === CERT)?.examAt ?? null))
      .catch(() => setError('Không tải được lịch thi thử.'))
      .finally(() => setLoadingSchedule(false));
  }, []);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (loading) return;
    setError('');
    const payload = { cert: CERT, full_name: fullName.trim(), email: email.trim(), occupation: occupation.trim() };
    if (!payload.full_name || !payload.occupation) { setError('Vui lòng nhập đầy đủ thông tin.'); return; }
    const fingerprint = JSON.stringify(payload);
    if (attempt.current?.fingerprint !== fingerprint) attempt.current = { fingerprint, id: crypto.randomUUID() };
    setLoading(true);
    try {
      await post('/mock-exams/registrations', { ...payload, request_id: attempt.current!.id });
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409
        ? 'Hiện chưa có lịch thi thử.'
        : 'Chưa thể xác nhận đăng kí. Vui lòng thử lại.');
    } finally { setLoading(false); }
  };

  return (
    <div className="class-registration-page">
      <Link to="/dang-ki-lop-hoc" className="btn-back">← Danh sách lớp học</Link>
      <h2>Thông tin đăng kí thi thử</h2>
      <h3>{title}</h3>
      {saved ? (
        <p className="subscribe-success" role="status">Đã nhận đăng kí của bạn. Email xác nhận đã được gửi; link thi thử sẽ được gửi qua email này.</p>
      ) : (
        <form className="class-registration-form" onSubmit={submit}>
          <label>Ngày giờ thi</label>
          <p className="mock-exam-datetime">{loadingSchedule ? 'Đang tải...' : examAt ? examAt.replace('T', ' ') : 'Chưa có lịch thi thử'}</p>
          <label htmlFor="mock-full-name">Họ tên</label>
          <input id="mock-full-name" name="name" autoComplete="name" required maxLength={150} value={fullName} onChange={e => setFullName(e.target.value)} />
          <label htmlFor="mock-email">Mail nhận link thi thử</label>
          <input id="mock-email" name="email" type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} />
          <label htmlFor="mock-occupation">Ngành nghề đang làm</label>
          <input id="mock-occupation" name="occupation" required maxLength={200} value={occupation} onChange={e => setOccupation(e.target.value)} />
          {error && <p className="form-error" role="alert">{error}</p>}
          <button type="submit" className="btn-submit" disabled={loading || loadingSchedule || !examAt}>{loading ? 'Đang đăng kí...' : 'Đăng kí thi thử'}</button>
        </form>
      )}
    </div>
  );
}
