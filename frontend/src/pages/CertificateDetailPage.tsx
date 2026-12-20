import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { get } from '../api/client';
import { Spinner } from '../components/Spinner';

interface Certificate {
  id: number;
  code: string;
  category: string;
  name_ja: string;
  name_vi: string | null;
  related_occupations: string | null;
}

export function CertificateDetailPage() {
  const { category, code } = useParams<{ category: string; code: string }>();
  const [certificate, setCertificate] = useState<Certificate | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!code) return;
    setLoading(true);
    setError(null);
    get<Certificate>(`/certificates/${code}`)
      .then(setCertificate)
      .catch(() => setError('Failed to load certificate.'))
      .finally(() => setLoading(false));
  }, [code]);

  if (loading) {
    return (
      <div className="reading-posts-page certificate-page">
        <p className="loading-text"><Spinner /> Loading...</p>
      </div>
    );
  }

  if (error || !certificate) {
    return (
      <div className="reading-posts-page certificate-page">
        <div className="form-error">{error || 'Certificate not found.'}</div>
      </div>
    );
  }

  return (
    <div className="reading-posts-page certificate-page">
      <h2>{certificate.name_ja}</h2>
      {certificate.name_vi && <p className="certificate-subtitle">{certificate.name_vi}</p>}
      {certificate.related_occupations && (
        <p className="certificate-occupations">
          <strong>Ngành nghề liên quan:</strong> {certificate.related_occupations}
        </p>
      )}

      <div className="certificate-choice">
        <Link to={`/certificates/${category}/${code}/vocabulary`} className="certificate-choice-card">
          <h3>📚 Tổng hợp kiến thức</h3>
          <p>Knowledge summary</p>
        </Link>
        <Link to={`/certificates/${category}/${code}/exam`} className="certificate-choice-card">
          <h3>📝 Giải đề các năm</h3>
          <p>Practice exams</p>
        </Link>
        {code === 'qc3' && (
          <Link to={`/certificates/${category}/${code}/vocab-quiz`} className="certificate-choice-card">
            <h3>✅ Kiểm tra từ vựng tổng hợp</h3>
            <p>Vocabulary test (100 câu)</p>
          </Link>
        )}
        {code === 'qc3' && (
          <Link to={`/certificates/${category}/${code}/vocab-chapters`} className="certificate-choice-card">
            <h3>🗂️ Kiểm tra từ vựng theo chủ đề</h3>
            <p>10 chủ đề, mỗi bài 20 câu</p>
          </Link>
        )}
        <Link to={`/certificates/${category}/${code}/mock-exam`} className="certificate-choice-card">
          <h3>⏱ Thi thử</h3>
          <p>Mock exam</p>
        </Link>
      </div>
    </div>
  );
}
