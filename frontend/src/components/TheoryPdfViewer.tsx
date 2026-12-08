import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import * as pdfjs from 'pdfjs-dist';
import type { PDFDocumentProxy } from 'pdfjs-dist';
import PdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?worker';
import { useAuth } from '../context/AuthContext';
import { Spinner } from './Spinner';

pdfjs.GlobalWorkerOptions.workerPort = new PdfWorker();

const PAGE_WIDTH = 900; // CSS px; canvas is rendered at devicePixelRatio for sharpness

/** One PDF page drawn onto a canvas, only once it nears the viewport. */
function PdfPage({ pdf, pageNo, label }: { pdf: PDFDocumentProxy; pageNo: number; label: string }) {
  const holder = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [ratio, setRatio] = useState(1.414);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = holder.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { rootMargin: '800px 0px' });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    let task: { cancel: () => void } | null = null;
    let cancelled = false;
    const el = canvas.current;
    if (!el) return;
    if (!visible) { el.width = 0; el.height = 0; return; } // free memory when far away
    pdf.getPage(pageNo).then((page) => {
      if (cancelled) return;
      const base = page.getViewport({ scale: 1 });
      const scale = (PAGE_WIDTH / base.width) * Math.min(window.devicePixelRatio || 1, 2);
      const vp = page.getViewport({ scale });
      setRatio(base.height / base.width);
      el.width = vp.width;
      el.height = vp.height;
      const ctx = el.getContext('2d');
      if (!ctx) return;
      const render = page.render({ canvasContext: ctx, viewport: vp });
      task = render;
      render.promise.catch(() => undefined);
    });
    return () => { cancelled = true; task?.cancel(); };
  }, [pdf, pageNo, visible]);

  return (
    <div ref={holder} className="theory-page" style={{ aspectRatio: `1 / ${ratio}` }}>
      <canvas ref={canvas} />
      <div className="theory-watermark" aria-hidden="true">
        {Array.from({ length: 6 }, (_, i) => <span key={i}>{label}</span>)}
      </div>
    </div>
  );
}

/** Student theory book: drawn page by page (no PDF file handed to the browser viewer), VIP/admin only. */
export function TheoryPdfViewer({ code }: { code: string }) {
  const { isAuthenticated, user } = useAuth();
  const hasAccess = isAuthenticated && (user?.isAdmin || user?.isVip);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!hasAccess) return;
    let cancelled = false;
    let doc: PDFDocumentProxy | null = null;
    const base = import.meta.env.VITE_API_URL || '/api';
    fetch(`${base}/certificates/${code}/theory-pdf`, {
      headers: { Authorization: `Bearer ${localStorage.getItem('token') ?? ''}` },
    })
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
      .then((data) => pdfjs.getDocument({ data }).promise)
      .then((d) => { doc = d; if (cancelled) d.destroy(); else setPdf(d); })
      .catch(() => { if (!cancelled) setError(true); });
    return () => { cancelled = true; doc?.destroy(); };
  }, [code, hasAccess]);

  // Block copy / save / print shortcuts while the book is on screen.
  useEffect(() => {
    if (!pdf) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && ['s', 'p', 'c', 'a', 'u'].includes(e.key.toLowerCase())) e.preventDefault();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [pdf]);

  if (!hasAccess) {
    return (
      <p className="certificate-subtitle">
        🔒 Lý thuyết dành cho tài khoản Pro. <Link to="/login">Đăng nhập</Link> bằng tài khoản Pro để xem.
      </p>
    );
  }
  if (error) return <div className="form-error">Không tải được tài liệu lý thuyết.</div>;
  if (!pdf) return <p className="loading-text"><Spinner /> Đang tải lý thuyết...</p>;

  const label = user?.email ?? '';
  return (
    <div
      ref={box}
      className="theory-viewer"
      onContextMenu={(e) => e.preventDefault()}
      onDragStart={(e) => e.preventDefault()}
      onCopy={(e) => e.preventDefault()}
    >
      <style>{`
        .theory-viewer { user-select: none; -webkit-user-select: none; display: flex; flex-direction: column; align-items: center; gap: 10px; margin-bottom: 1rem; }
        .theory-page { position: relative; width: 100%; max-width: ${PAGE_WIDTH}px; background: #fff; border: 1px solid #ddd; overflow: hidden; }
        .theory-page canvas { width: 100%; height: 100%; display: block; pointer-events: none; }
        .theory-watermark { position: absolute; inset: 0; display: flex; flex-direction: column; justify-content: space-around; align-items: center; pointer-events: none; transform: rotate(-30deg) scale(1.4); }
        .theory-watermark span { font-size: 22px; color: rgba(0,0,0,0.09); white-space: nowrap; }
        @media print { .theory-viewer { display: none !important; } }
      `}</style>
      {Array.from({ length: pdf.numPages }, (_, i) => (
        <PdfPage key={i} pdf={pdf} pageNo={i + 1} label={label} />
      ))}
    </div>
  );
}
