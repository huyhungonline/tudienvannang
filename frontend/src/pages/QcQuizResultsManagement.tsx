import { Fragment, useEffect, useState } from 'react';
import { get } from '../api/client';
import { Spinner } from '../components/Spinner';

interface Score { attempts: number; best: number; total: number }
interface Attempt { chapterNo: number | null; correct: number; total: number; submittedAt: string }
interface Learner {
  userId: string;
  email: string;
  overall: Score | null;
  chapters: Record<string, Score>;
  attempts: Attempt[];
  lastAt: string;
}
interface Results { chapters: { no: number; name: string }[]; learners: Learner[] }

const fmt = (iso: string) => new Date(iso).toLocaleString('vi-VN', { hour12: false });
const cell = (s: Score | null | undefined) => (s ? `${s.best}/${s.total}` : '—');

/** Admin report: vocabulary quiz scores of the QC class learners. */
export function QcQuizResultsManagement() {
  const [data, setData] = useState<Results | null>(null);
  const [error, setError] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let disposed = false;
    setError('');
    get<Results>('/admin/qc-quiz-results')
      .then((d) => { if (!disposed) setData(d); })
      .catch(() => { if (!disposed) setError('Không thể tải kết quả kiểm tra.'); });
    return () => { disposed = true; };
  }, [reload]);

  const chapterLabel = (no: number | null) => (no === null ? 'Tổng hợp (100 câu)' : `Chủ đề ${no}`);

  return (
    <div>
      <div className="admin-header">
        <h2>Kết quả kiểm tra lớp QC{data ? ` (${data.learners.length} học viên)` : ''}</h2>
        <button type="button" onClick={() => setReload((v) => v + 1)}>Tải lại</button>
      </div>
      <p>Mỗi ô là điểm cao nhất của học viên ở bài đó (số câu đúng / tổng số câu). Bấm vào một dòng để xem tất cả các lần làm.</p>
      {error && <p className="form-error">{error}</p>}
      {!data && !error && <p className="loading-text"><Spinner /> Loading...</p>}
      {data && data.learners.length === 0 && <p>Chưa có học viên nào nộp bài.</p>}
      {data && data.learners.length > 0 && (
        <div className="class-registrations-scroll">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Email</th>
                <th>Tổng hợp /100</th>
                {data.chapters.map((c) => <th key={c.no} title={c.name}>CĐ {c.no}</th>)}
                <th>Lần cuối</th>
              </tr>
            </thead>
            <tbody>
              {data.learners.map((l) => (
                <Fragment key={l.userId}>
                  <tr style={{ cursor: 'pointer' }} onClick={() => setOpenId(openId === l.userId ? null : l.userId)}>
                    <td>{l.email}</td>
                    <td>{cell(l.overall)}{l.overall && l.overall.attempts > 1 ? ` (${l.overall.attempts} lần)` : ''}</td>
                    {data.chapters.map((c) => {
                      const s = l.chapters[String(c.no)];
                      return <td key={c.no}>{cell(s)}{s && s.attempts > 1 ? ` (${s.attempts})` : ''}</td>;
                    })}
                    <td>{fmt(l.lastAt)}</td>
                  </tr>
                  {openId === l.userId && (
                    <tr>
                      <td colSpan={data.chapters.length + 3}>
                        <table className="admin-table">
                          <thead><tr><th>Bài</th><th>Kết quả</th><th>Thời gian nộp</th></tr></thead>
                          <tbody>
                            {l.attempts.map((a, i) => (
                              <tr key={i}>
                                <td>{chapterLabel(a.chapterNo)}</td>
                                <td>{a.correct}/{a.total}</td>
                                <td>{fmt(a.submittedAt)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p style={{ fontSize: 13, color: '#666' }}>CĐ = chủ đề. Di chuột lên tiêu đề cột để xem tên chủ đề.</p>
    </div>
  );
}
