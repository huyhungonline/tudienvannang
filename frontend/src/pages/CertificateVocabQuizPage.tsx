import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError, get, post } from '../api/client';
import { Spinner } from '../components/Spinner';

interface QuizQuestion { no: number; term: string; reading: string; options: string[] }
interface Quiz { attemptId: string; total: number; questions: QuizQuestion[] }
interface WrongItem { no: number; term: string; reading: string; selected: string | null; correct: string }
interface QuizResult { correct: number; total: number; percent: number; wrong: WrongItem[] }
interface HistoryItem { id: string; correct: number; total: number; submittedAt: string }

const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];

function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString('vi-VN', { hour12: false });
}

export function CertificateVocabQuizPage() {
  const { category, code, chapter } = useParams<{ category: string; code: string; chapter?: string }>();
  // Set when taking a 20-word chapter quiz; undefined for the full 100-word test.
  const chapterNo = chapter ? Number(chapter) : null;
  const query = chapterNo ? `?chapter=${chapterNo}` : '';
  const [chapterName, setChapterName] = useState<string | null>(null);
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [answers, setAnswers] = useState<(number | null)[]>([]);
  const [result, setResult] = useState<QuizResult | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = () => {
    if (!code) return;
    get<{ attempts: HistoryItem[] }>(`/certificates/${code}/vocab-quiz/history${query}`)
      .then((d) => setHistory(d.attempts))
      .catch(() => undefined);
  };
  useEffect(loadHistory, [code, query]);

  useEffect(() => {
    setQuiz(null);
    setResult(null);
    setChapterName(null);
    if (!code || !chapterNo) return;
    get<{ chapters: { no: number; name: string }[] }>(`/certificates/${code}/vocab-quiz/chapters`)
      .then((d) => setChapterName(d.chapters.find((c) => c.no === chapterNo)?.name ?? null))
      .catch(() => undefined);
  }, [code, chapterNo]);

  const start = async () => {
    if (!code) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const q = await get<Quiz>(`/certificates/${code}/vocab-quiz/start${query}`);
      setQuiz(q);
      setAnswers(new Array(q.total).fill(null));
      window.scrollTo(0, 0);
    } catch {
      setError('Không tạo được bài kiểm tra. Vui lòng thử lại.');
    } finally {
      setLoading(false);
    }
  };

  const answered = answers.filter((a) => a !== null).length;

  const submit = async () => {
    if (!quiz || !code || submitting) return;
    const missing = answers.length - answered;
    if (missing > 0 && !window.confirm(`Còn ${missing} câu chưa trả lời (tính là sai). Bạn vẫn muốn nộp bài?`)) return;
    setSubmitting(true);
    setError(null);
    try {
      const r = await post<QuizResult>(`/certificates/${code}/vocab-quiz/${quiz.attemptId}/submit`, { answers });
      setResult(r);
      setQuiz(null);
      loadHistory();
      window.scrollTo(0, 0);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 400 ? e.message : 'Nộp bài chưa thành công. Vui lòng thử lại.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="reading-posts-page certificate-page vocab-quiz-page">
      <Link to={chapterNo ? `/certificates/${category}/${code}/vocab-chapters` : `/certificates/${category}/${code}`} className="btn-back">← Quay lại</Link>
      <h2>{chapterNo ? `Kiểm tra từ vựng — Chủ đề ${chapterNo}` : 'Kiểm tra từ vựng tổng hợp'}</h2>
      {chapterNo && chapterName && <p lang="ja"><strong>{chapterName}</strong></p>}

      {error && <div className="form-error">{error}</div>}

      {!quiz && !result && (
        <>
          {chapterNo ? (
            <p>
              Bài kiểm tra gồm <strong>20 câu</strong> chọn ngẫu nhiên từ các từ vựng của chủ đề này. Mỗi câu có một từ
              tiếng Nhật và 6 đáp án nghĩa tiếng Việt, chọn 1 đáp án đúng. Sau khi nộp bài, kết quả được lưu lại.
            </p>
          ) : (
            <p>
              Bài kiểm tra gồm <strong>100 câu</strong> chọn ngẫu nhiên từ kho từ vựng QC検定 3級. Mỗi câu có một từ tiếng Nhật
              và 6 đáp án nghĩa tiếng Việt, chọn 1 đáp án đúng. Sau khi nộp bài, kết quả (số câu đúng trên 100) được lưu lại
              và gửi về email của bạn.
            </p>
          )}
          <button className="btn-submit" onClick={start} disabled={loading}>
            {loading ? <><Spinner /> Đang tạo đề...</> : 'Bắt đầu làm bài'}
          </button>
          {history.length > 0 && (
            <>
              <h3 style={{ marginTop: '1.5rem' }}>Kết quả các lần làm gần đây</h3>
              <table className="result-table">
                <thead><tr><th>Thời gian</th><th>Kết quả</th></tr></thead>
                <tbody>
                  {history.map((h) => (
                    <tr key={h.id}><td>{formatDate(h.submittedAt)}</td><td>{h.correct}/{h.total}</td></tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </>
      )}

      {quiz && (
        <>
          <div className="vocab-quiz-progress">Đã trả lời {answered}/{quiz.total}</div>
          {quiz.questions.map((q, i) => (
            <div key={q.no} className="vocab-quiz-question">
              <p className="vocab-quiz-term">
                <strong>Câu {q.no}.</strong> <span lang="ja">{q.term}</span>
                <span lang="ja" className="vocab-quiz-reading">（{q.reading}）</span> có nghĩa là gì?
              </p>
              {q.options.map((opt, j) => (
                <label key={j} className={`vocab-quiz-option${answers[i] === j ? ' selected' : ''}`}>
                  <input
                    type="radio"
                    name={`q${q.no}`}
                    checked={answers[i] === j}
                    onChange={() => setAnswers((prev) => prev.map((a, k) => (k === i ? j : a)))}
                  />
                  <span>{LETTERS[j]}. {opt}</span>
                </label>
              ))}
            </div>
          ))}
          <button className="btn-submit" onClick={submit} disabled={submitting}>
            {submitting ? <><Spinner /> Đang nộp bài...</> : `Nộp bài (${answered}/${quiz.total})`}
          </button>
        </>
      )}

      {result && (
        <>
          <div className="vocab-quiz-score">
            <div>Kết quả của bạn</div>
            <div className="vocab-quiz-score-number">{result.correct}/{result.total}</div>
            <p>{chapterNo ? 'Kết quả đã được lưu.' : 'Kết quả đã được lưu và gửi về email của bạn.'}</p>
          </div>
          {result.wrong.length > 0 && (
            <>
              <h3>Các từ làm sai ({result.wrong.length})</h3>
              <table className="result-table">
                <thead><tr><th>Câu</th><th>Từ vựng</th><th>Bạn chọn</th><th>Đáp án đúng</th></tr></thead>
                <tbody>
                  {result.wrong.map((w) => (
                    <tr key={w.no}>
                      <td>{w.no}</td>
                      <td lang="ja">{w.term}（{w.reading}）</td>
                      <td>{w.selected ?? '(chưa trả lời)'}</td>
                      <td>{w.correct}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          <button className="btn-submit" style={{ marginTop: '1rem' }} onClick={start} disabled={loading}>
            {loading ? <><Spinner /> Đang tạo đề...</> : 'Làm bài mới'}
          </button>
        </>
      )}
    </div>
  );
}
