import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { get } from '../api/client';
import { Spinner } from '../components/Spinner';
import { useAuth } from '../context/AuthContext';

interface VocabEntry {
  term: string;
  reading: string;
  meaningVi: string;
  exampleJa: string;
  exampleReading: string;
  exampleVi: string;
}

interface VocabCategory {
  categoryNo: number;
  categoryName: string;
  entries: VocabEntry[];
}

/** Student theory book: view-only embed, restricted to VIP/admin accounts. */
function TheoryPdfViewer({ code }: { code: string }) {
  const { isAuthenticated, user } = useAuth();
  const hasAccess = isAuthenticated && (user?.isAdmin || user?.isVip);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!hasAccess) return;
    let objectUrl: string | null = null;
    let cancelled = false;
    const base = import.meta.env.VITE_API_URL || '/api';
    fetch(`${base}/certificates/${code}/theory-pdf`, {
      headers: { Authorization: `Bearer ${localStorage.getItem('token') ?? ''}` },
    })
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => { if (!cancelled) setError(true); });
    return () => { cancelled = true; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [code, hasAccess]);

  if (!hasAccess) {
    return (
      <p className="certificate-subtitle">
        🔒 Lý thuyết dành cho tài khoản Pro. <Link to="/login">Đăng nhập</Link> bằng tài khoản Pro để xem.
      </p>
    );
  }
  if (error) return <div className="form-error">Không tải được tài liệu lý thuyết.</div>;
  if (!url) return <p className="loading-text"><Spinner /> Đang tải lý thuyết...</p>;
  return (
    <iframe
      title="Lý thuyết QC検定 3級"
      src={`${url}#toolbar=0&navpanes=0`}
      style={{ width: '100%', height: '85vh', border: '1px solid #ddd', marginBottom: '1rem' }}
      onContextMenu={(e) => e.preventDefault()}
    />
  );
}

export function CertificateVocabularyPage() {
  const { category, code } = useParams<{ category: string; code: string }>();
  const [categories, setCategories] = useState<VocabCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeCategory, setActiveCategory] = useState<number | null>(null);

  useEffect(() => {
    if (!code) return;
    setLoading(true);
    setError(null);
    get<{ categories: VocabCategory[] }>(`/certificates/${code}/vocabulary`)
      .then((data) => {
        setCategories(data.categories);
        setActiveCategory(data.categories[0]?.categoryNo ?? null);
      })
      .catch(() => setError('Failed to load vocabulary.'))
      .finally(() => setLoading(false));
  }, [code]);

  if (loading) {
    return (
      <div className="reading-posts-page certificate-page">
        <p className="loading-text"><Spinner /> Loading...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="reading-posts-page certificate-page">
        <div className="form-error">{error}</div>
      </div>
    );
  }

  const current = categories.find((c) => c.categoryNo === activeCategory);

  return (
    <div className="reading-posts-page certificate-page certificate-vocab-page">
      <Link to={`/certificates/${category}/${code}`} className="btn-back">← Quay lại</Link>
      <h2>Tổng hợp kiến thức</h2>
      {code === 'qc3' && <TheoryPdfViewer code={code} />}

      <div className="vocab-category-tabs">
        {categories.map((c) => (
          <button
            key={c.categoryNo}
            className={`vocab-category-tab ${activeCategory === c.categoryNo ? 'active' : ''}`}
            onClick={() => setActiveCategory(c.categoryNo)}
          >
            {c.categoryNo}. {c.categoryName}
          </button>
        ))}
      </div>

      {current && (
        <table className="result-table vocab-table">
          <thead>
            <tr>
              <th>Từ/cụm từ</th>
              <th>Cách đọc</th>
              <th>Nghĩa tiếng Việt</th>
              <th>Câu ví dụ</th>
            </tr>
          </thead>
          <tbody>
            {current.entries.map((e, idx) => (
              <tr key={idx}>
                <td className="word-cell">{e.term}</td>
                <td>{e.reading}</td>
                <td>{e.meaningVi}</td>
                <td className="vocab-example-cell">
                  {e.exampleJa && <div>{e.exampleJa}</div>}
                  {e.exampleReading && <div className="vocab-example-reading">{e.exampleReading}</div>}
                  {e.exampleVi && <div className="vocab-example-vi">Dịch: {e.exampleVi}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
