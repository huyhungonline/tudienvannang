import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { get } from '../api/client';
import { Spinner } from '../components/Spinner';

interface Chapter {
  no: number;
  name: string;
  words: number;
  quizSize: number;
  attempts: number;
  best: number | null;
  bestTotal: number | null;
}

/** Lists the chapters; each opens a 20-word quiz drawn from that chapter. */
export function CertificateVocabChaptersPage() {
  const { category, code } = useParams<{ category: string; code: string }>();
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!code) return;
    get<{ chapters: Chapter[] }>(`/certificates/${code}/vocab-quiz/chapters`)
      .then((d) => setChapters(d.chapters))
      .catch(() => setError('Không tải được danh sách chủ đề. Vui lòng thử lại.'))
      .finally(() => setLoading(false));
  }, [code]);

  return (
    <div className="reading-posts-page certificate-page">
      <Link to={`/certificates/${category}/${code}`} className="btn-back">← Quay lại</Link>
      <h2>Kiểm tra từ vựng theo chủ đề</h2>
      <p>Chọn một chủ đề để làm bài trắc nghiệm 20 câu, lấy ngẫu nhiên từ từ vựng của chủ đề đó.</p>
      {error && <div className="form-error">{error}</div>}
      {loading ? (
        <p className="loading-text"><Spinner /> Loading...</p>
      ) : (
        <div className="certificate-list">
          {chapters.map((c) => (
            <Link key={c.no} to={`/certificates/${category}/${code}/vocab-chapters/${c.no}`} className="certificate-choice-card">
              <h3>Chủ đề {c.no}</h3>
              <p lang="ja">{c.name}</p>
              <p>
                {c.words} từ · {c.quizSize} câu
                {c.best !== null && <> · Cao nhất: <strong>{c.best}/{c.bestTotal}</strong> ({c.attempts} lần)</>}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
