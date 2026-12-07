"""Group B command line interface; paths are relative to the current directory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agriscan.anomalies.temporal import compare_survey_outputs
from agriscan.calibration.band_extractor import extract_bands_from_raw
from agriscan.io.image_validator import validate_survey_folder
from agriscan.io.metadata_reader import read_metadata
from agriscan.io.raw_reader import read_raw
from agriscan.pipeline.runner import analyze_existing, run_demo, run_pipeline
from agriscan.pipeline.steps import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description='AgriScan: RAW → ODM → NDVI/grid → alerts A/B')
    commands = parser.add_subparsers(dest='command', required=True)
    process = commands.add_parser('process', aliases=['run'], help='Run the complete RAW survey pipeline')
    process.add_argument('--input', type=Path, default=Path('assets'))
    process.add_argument('--output', type=Path)
    process.add_argument('--config', type=Path, help='Optional workflow YAML override')
    process.add_argument('--boundary', type=Path, help='Optional WGS84 plot Polygon GeoJSON')
    process.add_argument('--experimental', action='store_true', help='Allow unvalidated relative NDVI; no cross-survey comparison')
    analyze = commands.add_parser('analyze', help='Analyze an existing verified 3-band linear float32 mosaic')
    analyze.add_argument('mosaic', type=Path)
    analyze.add_argument('--survey-id', required=True)
    analyze.add_argument('--plot-id', required=True)
    analyze.add_argument('--output', type=Path)
    analyze.add_argument('--config', type=Path)
    analyze.add_argument('--boundary', type=Path)
    analyze.add_argument('--experimental', action='store_true')
    demo = commands.add_parser('demo', help='Synthetic GIS demo; does not run ODM')
    demo.add_argument('--output', type=Path)
    demo.add_argument('--config', type=Path)
    validate = commands.add_parser('validate', help='Validate a Group A survey directory')
    validate.add_argument('survey_dir', type=Path)
    raw = commands.add_parser('read-raw', help='Decode and inspect a MAPIR RAW image')
    raw.add_argument('raw_path', type=Path)
    raw.add_argument('--metadata', type=Path)
    bands = commands.add_parser(
        'extract-bands',
        help='Extract confirmed RGN spectral bands (red.tif, green.tif, nir.tif) from a RAW file',
    )
    bands.add_argument('raw_path', type=Path, help='Path to .RAW file')
    bands.add_argument('--output', type=Path, default=None)
    bands.add_argument('--metadata', type=Path, default=None)
    bands.add_argument('--camera-config', type=Path, default=Path('configs/camera.yaml'))
    bands.add_argument('--full-res', action='store_true')

    compare = commands.add_parser(
        'compare-surveys',
        help='Method C: detect temporal NDVI drops between two processed survey directories',
    )
    compare.add_argument('--current', type=Path, required=True, help='Current processed survey directory')
    compare.add_argument('--reference', type=Path, required=True, help='Reference (previous) processed survey directory')
    compare.add_argument('--output', type=Path, required=True, help='Output directory for temporal alerts')
    compare.add_argument('--config', type=Path, default=None, help='Optional workflow YAML override')

    args = parser.parse_args()
    try:
        if args.command == 'validate':
            report = validate_survey_folder(args.survey_dir)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            if not report['is_valid']:
                raise SystemExit(1)
        elif args.command == 'read-raw':
            metadata = read_metadata(args.metadata, strict=False) if args.metadata else None
            _, report = read_raw(args.raw_path, survey_metadata=metadata)
            print(json.dumps(report, indent=2, ensure_ascii=False))
        elif args.command == 'extract-bands':
            survey_meta = read_metadata(args.metadata, strict=False) if args.metadata else None
            cam_cfg = load_config(args.camera_config) if args.camera_config and args.camera_config.exists() else None
            out_dir = args.output or (Path('data/intermediate') / args.raw_path.stem)
            keep_half = False if args.full_res else None
            band_report = extract_bands_from_raw(
                args.raw_path,
                out_dir,
                camera_config=cam_cfg,
                survey_metadata=survey_meta,
                keep_half_resolution=keep_half,
            )
            print(json.dumps(band_report, indent=2, ensure_ascii=False))
        elif args.command == 'compare-surveys':
            from agriscan.pipeline.workflow_config import load_workflow_config

            cfg = load_workflow_config(args.config)
            report = compare_survey_outputs(args.current, args.reference, args.output, config=cfg)
            print(json.dumps(report, indent=2, ensure_ascii=False))
        elif args.command == 'demo':
            run_demo(output_dir=args.output, config_path=args.config)
        elif args.command == 'analyze':
            analyze_existing(args.mosaic, survey_id=args.survey_id, plot_id=args.plot_id,
                             output_dir=args.output, config_path=args.config,
                             experimental=args.experimental, boundary_path=args.boundary)
        else:
            run_pipeline(args.config, args.input, output_dir=args.output,
                         experimental=args.experimental, boundary_path=args.boundary)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        print('Cancelled; prior successful output is preserved.', file=sys.stderr)
        raise SystemExit(130) from None


if __name__ == '__main__':
    main()
