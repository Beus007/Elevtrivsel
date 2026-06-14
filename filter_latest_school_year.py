from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


CSV_DELIMITER = ";"


_YEAR_RE = re.compile(r"^\s*(\d{4})\s*/\s*(\d{4})\s*$")


@dataclass(frozen=True, order=True)
class SchoolYearKey:
	"""
	Comparable key for skoleår strings like '2023/2024'.
	We primarily compare by end year, then start year.
	"""

	end_year: int
	start_year: int


def parse_school_year(value: str) -> Optional[SchoolYearKey]:
	m = _YEAR_RE.match(value or "")
	if not m:
		return None
	start = int(m.group(1))
	end = int(m.group(2))
	return SchoolYearKey(end_year=end, start_year=start)


def _find_col(header: List[str], *, contains: str) -> int:
	for i, col in enumerate(header):
		if contains in col:
			return i
	raise ValueError(f"Could not find column containing '{contains}' in header")


def _find_school_id_col(header: List[str]) -> int:
	"""
	Choose a stable identifier for a "school".

	The API exports are not always consistent; sometimes they include
	`[Institution].[Institution]` (name) and other times an
	`[Institution].[Institutionsnummer]` (id).

	We prefer a numeric id when available.
	"""
	preferred = [
		"[Institution].[Institutionsnummer]",
		"[Institution].[Institution]",
	]
	for needle in preferred:
		for i, col in enumerate(header):
			if needle in col:
				return i
	raise ValueError(
		"Could not find a school identifier column. Tried: "
		+ ", ".join(preferred)
	)


def find_indices(header: List[str]) -> Tuple[int, int]:
	institution_idx = _find_school_id_col(header)
	skoleaar_idx = _find_col(header, contains="[Skoleår]")
	return institution_idx, skoleaar_idx


def pass1_latest_year_per_school(
	in_path: Path, *, progress_every: int
) -> Dict[str, Tuple[SchoolYearKey, str]]:
	latest: Dict[str, Tuple[SchoolYearKey, str]] = {}
	bad_year_rows = 0

	with in_path.open("r", encoding="utf-8", newline="") as fin:
		reader = csv.reader(fin, delimiter=CSV_DELIMITER)
		header = next(reader)
		institution_idx, skoleaar_idx = find_indices(header)

		for row_idx, row in enumerate(reader, start=1):
			if progress_every and row_idx % progress_every == 0:
				print(f"[pass 1] scanned {row_idx:,} rows, schools={len(latest):,}, bad_year_rows={bad_year_rows:,}")

			if institution_idx >= len(row) or skoleaar_idx >= len(row):
				continue

			school = row[institution_idx].strip()
			sy_raw = row[skoleaar_idx].strip()
			if not school or not sy_raw:
				continue

			sy_key = parse_school_year(sy_raw)
			if sy_key is None:
				bad_year_rows += 1
				continue

			prev = latest.get(school)
			if prev is None or sy_key > prev[0]:
				latest[school] = (sy_key, sy_raw)

	print(f"[pass 1] done: schools={len(latest):,}, bad_year_rows={bad_year_rows:,}")
	return latest


def pass2_write_filtered(
	in_path: Path,
	out_path: Path,
	latest: Dict[str, Tuple[SchoolYearKey, str]],
	*,
	progress_every: int,
) -> None:
	out_path.parent.mkdir(parents=True, exist_ok=True)

	written = 0
	scanned = 0
	unknown_school = 0

	with in_path.open("r", encoding="utf-8", newline="") as fin:
		reader = csv.reader(fin, delimiter=CSV_DELIMITER)
		header = next(reader)
		institution_idx, skoleaar_idx = find_indices(header)

		with out_path.open("w", encoding="utf-8", newline="") as fout:
			writer = csv.writer(fout, delimiter=CSV_DELIMITER)
			writer.writerow(header)

			for row in reader:
				scanned += 1
				if progress_every and scanned % progress_every == 0:
					print(f"[pass 2] scanned {scanned:,} rows, wrote {written:,}, unknown_school_rows={unknown_school:,}")

				if institution_idx >= len(row) or skoleaar_idx >= len(row):
					continue
				school = row[institution_idx].strip()
				sy_raw = row[skoleaar_idx].strip()
				if not school or not sy_raw:
					continue

				target = latest.get(school)
				if target is None:
					unknown_school += 1
					continue
				if sy_raw == target[1]:
					writer.writerow(row)
					written += 1

	print(f"[pass 2] done: wrote {written:,} rows to {out_path}")


def build_parser() -> argparse.ArgumentParser:
	p = argparse.ArgumentParser(
		description="Keep only rows from the latest Skoleår per Institution (two-pass streaming)."
	)
	p.add_argument(
		"--in",
		dest="in_path",
		type=Path,
		default=Path("out/trivsel_alle_sider.csv"),
		help="Input CSV. Default: out/trivsel_alle_sider.csv",
	)
	p.add_argument(
		"--out",
		dest="out_path",
		type=Path,
		default=Path("out/trivsel_latest_per_school.csv"),
		help="Output CSV. Default: out/trivsel_latest_per_school.csv",
	)
	p.add_argument(
		"--progress-every",
		type=int,
		default=200000,
		help="Print progress every N rows (0 disables).",
	)
	return p


def main(argv: Optional[List[str]] = None) -> int:
	args = build_parser().parse_args(argv)

	if not args.in_path.exists():
		print(f"Input file not found: {args.in_path}")
		return 2

	latest = pass1_latest_year_per_school(args.in_path, progress_every=int(args.progress_every))
	pass2_write_filtered(
		args.in_path,
		args.out_path,
		latest,
		progress_every=int(args.progress_every),
	)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())

