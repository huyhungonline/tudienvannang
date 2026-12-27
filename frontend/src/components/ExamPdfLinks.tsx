export interface ExamPdfAsset {
  type: string;
  url: string;
  pages: number[];
  alt?: string;
}

export interface ExamPdfReferences {
  assets?: ExamPdfAsset[];
  passage?: { assets?: ExamPdfAsset[]; text?: { ja: string; vi?: string } } | null;
}

export function ExamPdfLinks({ assets, passage }: ExamPdfReferences) {
  const links = [...(assets ?? []), ...(passage?.assets ?? [])];
  const images = links.filter(asset => asset.type === 'image');
  const pages = new Map<string, { url: string; page: number }>();
  for (const asset of links.filter(item => item.type !== 'image')) {
    for (const page of asset.pages) {
      pages.set(`${asset.url}#page=${page}`, { url: asset.url, page });
    }
  }
  if (images.length && !pages.size) {
    return (
      <div className="exam-images">
        {images.map(image => <img key={image.url} src={image.url} alt={image.alt || 'Hình đề bài'} style={{ maxWidth: '100%' }} />)}
      </div>
    );
  }
  if (!pages.size) return null;
  return (
    <p className="exam-pdf-links">
      Xem hình/bảng trong đề gốc:{' '}
      {[...pages].map(([href, item]) => (
        <a key={href} href={href} target="_blank" rel="noreferrer" style={{ marginRight: 12 }}>
          Trang {item.page}
        </a>
      ))}
    </p>
  );
}
