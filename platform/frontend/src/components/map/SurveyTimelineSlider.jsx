import { formatDateTimeCompact } from '../../utils/formatters';

/**
 * Discrete, index-based time slider shared by single-survey mode and
 * side-by-side comparison panels. Snaps cleanly to survey boundaries.
 */
export default function SurveyTimelineSlider({
  surveys = [],
  selectedId = '',
  onChange,
  accent = '#15803d',
  compact = true,
}) {
  const selectedIndex = surveys.findIndex((s) => s.id === selectedId);
  const selected = selectedIndex >= 0 ? surveys[selectedIndex] : null;

  const selectIndex = (index) => {
    if (surveys.length === 0) return;
    const clamped = Math.max(0, Math.min(index, surveys.length - 1));
    const survey = surveys[clamped];
    if (!survey) return;
    const t = survey.startedAt ? new Date(survey.startedAt).getTime() : null;
    onChange(survey.id, t);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: compact ? 8 : 12 }}>
      <span style={{ fontWeight: 600, fontSize: compact ? '0.85rem' : '0.9rem', color: '#374151' }}>
        Thời gian khảo sát
      </span>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <button
          type="button"
          className="btn btn-sm"
          style={{
            border: '1px solid #d1d5db',
            background: '#ffffff',
            color: '#374151',
            borderRadius: 6,
            padding: '2px 10px',
            fontSize: '0.9rem',
            lineHeight: 1.4,
          }}
          aria-label="Đợt khảo sát trước"
          disabled={selectedIndex <= 0 || surveys.length <= 1}
          onClick={() => selectIndex(selectedIndex - 1)}
        >
          ‹
        </button>

        <div style={{ flex: 1, minWidth: 0 }}>
          <input
            type="range"
            min={0}
            max={Math.max(surveys.length - 1, 0)}
            step={1}
            value={selectedIndex >= 0 ? selectedIndex : 0}
            disabled={surveys.length <= 1}
            style={{ width: '100%', accentColor: accent, cursor: 'pointer' }}
            onChange={(e) => selectIndex(Number(e.target.value))}
          />
          <div
            style={{
              marginTop: 2,
              textAlign: 'right',
              fontSize: '0.78rem',
              color: '#374151',
              lineHeight: 1.35,
            }}
          >
            {selected ? (
              <>
                <strong style={{ color: accent }}>{selected.surveyCode}</strong>
                {` · ${formatDateTimeCompact(selected.startedAt)}`}
                {` → ${
                  selected.endedAt
                    ? formatDateTimeCompact(selected.endedAt)
                    : 'Đang cập nhật'
                }`}
              </>
            ) : (
              '—'
            )}
          </div>
        </div>

        <button
          type="button"
          className="btn btn-sm"
          style={{
            border: '1px solid #d1d5db',
            background: '#ffffff',
            color: '#374151',
            borderRadius: 6,
            padding: '2px 10px',
            fontSize: '0.9rem',
            lineHeight: 1.4,
          }}
          aria-label="Đợt khảo sát sau"
          disabled={selectedIndex >= surveys.length - 1 || surveys.length <= 1}
          onClick={() => selectIndex(selectedIndex + 1)}
        >
          ›
        </button>
      </div>
    </div>
  );
}
