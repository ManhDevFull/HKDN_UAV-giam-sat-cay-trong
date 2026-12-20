import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  formatDateTimeCompact,
  formatDateTimeLocale,
  toLocalDateTimeInput,
} from './formatters.js';
import {
  getBoundsFromPlot,
  isBrowserImagePath,
  resolveOrthomosaicSource,
} from './orthomosaicUtils.js';

describe('formatters', () => {
  it('formats valid ISO strings and rejects invalid ones', () => {
    assert.equal(formatDateTimeCompact(''), '');
    assert.equal(formatDateTimeCompact('not-a-date'), '');
    assert.match(formatDateTimeCompact('2026-12-19T09:30:00+07:00'), /\d{2}:\d{2} \d{2}\/\d{2}\/2026/);
    assert.equal(formatDateTimeLocale(null), '—');
  });

  it('keeps local datetime input unchanged and converts ISO to YYYY-MM-DDTHH:mm', () => {
    assert.equal(toLocalDateTimeInput('2026-12-19T09:30'), '2026-12-19T09:30');
    assert.match(toLocalDateTimeInput('2026-12-19T02:30:00Z'), /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
    assert.equal(toLocalDateTimeInput('invalid'), '');
  });
});

describe('orthomosaicUtils', () => {
  const samplePlot = {
    boundary: {
      type: 'Polygon',
      coordinates: [[
        [108.2130, 16.0770],
        [108.2133, 16.0770],
        [108.2133, 16.0772],
        [108.2130, 16.0772],
        [108.2130, 16.0770],
      ]],
    },
  };

  it('computes WGS84 leaflet bounds from plot GeoJSON polygon', () => {
    assert.deepEqual(getBoundsFromPlot(samplePlot), [
      [16.077, 108.213],
      [16.0772, 108.2133],
    ]);
    assert.equal(getBoundsFromPlot(null), null);
  });

  it('excludes raw GeoTIFF paths and accepts browser image URLs', () => {
    assert.equal(isBrowserImagePath('/api/surveys/1/files/orthomosaic.tif'), false);
    assert.equal(isBrowserImagePath('/api/surveys/1/files/ortho-preview'), true);
    assert.equal(isBrowserImagePath('https://cdn.example.com/map.png'), true);
  });

  it('prioritizes orthoPreviewUrl, uses survey bounds, and returns null without real images', () => {
    const res = resolveOrthomosaicSource(
      {
        orthoPreviewUrl: '/api/surveys/abc/files/ortho-preview',
        ndviPreviewUrl: '/api/surveys/abc/files/ndvi-preview',
        orthomosaicBounds: [
          [16.0771, 108.2131],
          [16.0772, 108.2132],
        ],
      },
      samplePlot,
      'http://localhost:8080/api'
    );
    assert.equal(res.mode, 'image');
    assert.equal(res.preview, true);
    assert.equal(res.url, 'http://localhost:8080/api/surveys/abc/files/ortho-preview');
    assert.deepEqual(res.bounds, [
      [16.0771, 108.2131],
      [16.0772, 108.2132],
    ]);

    assert.equal(resolveOrthomosaicSource({}, samplePlot), null);
  });

  it('supports XYZ tile templates', () => {
    const tileRes = resolveOrthomosaicSource({
      orthomosaicUrl: 'https://tiles.example.com/{z}/{x}/{y}.png',
    }, samplePlot);
    assert.deepEqual(tileRes, {
      mode: 'tiles',
      url: 'https://tiles.example.com/{z}/{x}/{y}.png',
      preview: false,
    });
  });
});
