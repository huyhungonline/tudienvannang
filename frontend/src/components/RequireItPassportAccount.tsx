import type { ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { RequireVipOrAdmin } from './RequireVipOrAdmin';

const returnTo = '/certificates/itpp/itpp/mock-exam';

export function RequireItPassportAccount({ children }: { children: ReactNode }) {
  const { isAuthenticated } = useAuth();
  const { code } = useParams();
  if (code !== 'itpp') return <RequireVipOrAdmin featureName="thi thử chứng chỉ">{children}</RequireVipOrAdmin>;
  if (isAuthenticated) return <>{children}</>;

  return <div className="reading-posts-page certificate-page">
    <h2>Thi thử IT Passport miễn phí</h2>
    <p>Bạn cần có tài khoản để làm bài. Đăng ký tài khoản miễn phí, không cần thanh toán.</p>
    <p><Link to="/register" state={{ returnTo }}>Đăng ký tài khoản</Link> hoặc <Link to="/login" state={{ returnTo }}>Đăng nhập</Link> nếu đã có tài khoản.</p>
  </div>;
}
