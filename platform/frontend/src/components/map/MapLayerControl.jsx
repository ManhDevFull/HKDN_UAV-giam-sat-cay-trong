export default function MapLayerControl({
  layers,
  onToggle,
  orthomosaicOpacity = 0.85,
  onOpacityChange,
  orthomosaicStatus = 'DEMO',
  alertsStatus = 'DEMO',
  horizontal = false,
}) {
  return (
    <div className={`layer-control-card ${horizontal ? 'horizontal' : ''}`}>
      <h4>Lớp bản đồ (Layers)</h4>

      <label className="layer-toggle">
        <input
          type="checkbox"
          checked={layers.plots}
          onChange={() => onToggle('plots')}
        />
        <span>Ranh giới Plot (GeoJSON)</span>
      </label>

      <div className="layer-group">
        <label className="layer-toggle">
          <input
            type="checkbox"
            checked={layers.orthomosaic}
            onChange={() => onToggle('orthomosaic')}
          />
          <span>
            Lớp ảnh Orthomosaic{' '}
            <span className={`badge-inline ${orthomosaicStatus === 'LIVE' ? 'live' : orthomosaicStatus === 'PREVIEW' ? 'preview' : orthomosaicStatus === 'NONE' ? 'none' : 'demo'}`}>
              {orthomosaicStatus === 'LIVE' ? 'LIVE' : orthomosaicStatus === 'PREVIEW' ? 'XEM TRƯỚC' : orthomosaicStatus === 'NONE' ? 'CHƯA CÓ' : 'DEMO'}
            </span>
          </span>
        </label>

        {layers.orthomosaic && (
          <div className="opacity-control">
            <div className="opacity-header">
              <span>Độ mờ (Opacity)</span>
              <span>{Math.round(orthomosaicOpacity * 100)}%</span>
            </div>
            <input
              type="range"
              min="0.1"
              max="1"
              step="0.05"
              value={orthomosaicOpacity}
              onChange={(e) => onOpacityChange?.(parseFloat(e.target.value))}
            />
          </div>
        )}
      </div>

      <label className="layer-toggle">
        <input
          type="checkbox"
          checked={layers.alerts}
          onChange={() => onToggle('alerts')}
        />
        <span>
          Cảnh báo sàng lọc{' '}
          <span className={`badge-inline ${alertsStatus === 'LIVE' ? 'live' : alertsStatus === 'NONE' ? 'none' : 'demo'}`}>
            {alertsStatus === 'NONE' ? 'CHƯA CÓ' : alertsStatus}
          </span>
        </span>
      </label>

      <div className="map-legend">
        <h5>Chú giải</h5>
        <div className="legend-item">
          <span className="legend-swatch" style={{ borderColor: '#16a34a', background: 'rgba(34,197,94,0.25)' }} />
          <span>Ranh giới vùng trồng</span>
        </div>
        <div className="legend-item">
          <span className="legend-swatch" style={{ borderColor: '#dc2626', background: 'rgba(220,38,38,0.4)' }} />
          <span>Cảnh báo mức cao</span>
        </div>
        <div className="legend-item">
          <span className="legend-swatch" style={{ borderColor: '#f59e0b', background: 'rgba(245,158,11,0.4)' }} />
          <span>Cảnh báo mức trung bình</span>
        </div>
      </div>
    </div>
  );
}
