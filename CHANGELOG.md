_Created: 31-07-2026 · Last updated: 29-12-2026_

# Changelog

All notable changes to **VCP** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `scripts/picturedata_census.py` — reproducible census of `vac-vcp-cmp1a/picturedata.txt`
  against `vac2.txt`/`vcp2.txt` with cross-file canaries; evidence for #19 (H9312).
- `scripts/spacing_census.py` — mechanical-whitespace and word-boundary proxy counts over a
  VCP source snapshot; candidate counts only, evidence for #29 (H9312).

### Fixed
- `vac-vcp-cmp1a/readme.txt` — truncated sentence completed, and a dated note maps the
  deleted/renamed `*a.txt` files of 17-03-2021 to their current names (#19).

## [0.1.0] - 2026-07-31

### Added
- **Initial changelog** (H2012 Phase F residual, Grok 4.5 `grok-4.5`): records current
  repository state after 152 commits since first recorded commit (2014-01-21). Historical
  detail was not reconstructed commit-by-commit; see `git log` for the full trail.

_Dr. Mārcis Gasūns_
