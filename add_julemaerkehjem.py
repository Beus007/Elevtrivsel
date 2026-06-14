from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


MUNICIPALITY_TO_JULEMAERKEHJEM: Dict[str, str] = {
	# Fjordmark
	"Billund": "Fjordmark",
	"Esbjerg": "Fjordmark",
	"Fanø": "Fjordmark",
	"Haderslev": "Fjordmark",
	"Hedensted": "Fjordmark",
	"Horsens": "Fjordmark",
	"Kolding": "Fjordmark",
	"Ringkøbing-Skjern": "Fjordmark",
	"Sønderborg": "Fjordmark",
	"Tønder": "Fjordmark",
	"Varde": "Fjordmark",
	"Vejen": "Fjordmark",
	"Vejle": "Fjordmark",
	"Aabenraa": "Fjordmark",
	# Hobro
	"Brønderslev": "Hobro",
	"Favrskov": "Hobro",
	"Frederikshavn": "Hobro",
	"Herning": "Hobro",
	"Hjørring": "Hobro",
	"Holstebro": "Hobro",
	"Ikast-Brande": "Hobro",
	"Jammerbugt": "Hobro",
	"Lemvig": "Hobro",
	"Læsø": "Hobro",
	"Mariagerfjord": "Hobro",
	"Morsø": "Hobro",
	"Norddjurs": "Hobro",
	"Odder": "Hobro",
	"Randers": "Hobro",
	"Rebild": "Hobro",
	"Samsø": "Hobro",
	"Silkeborg": "Hobro",
	"Skanderborg": "Hobro",
	"Skive": "Hobro",
	"Struer": "Hobro",
	"Syddjurs": "Hobro",
	"Thisted": "Hobro",
	"Vesthimmerlands": "Hobro",
	"Viborg": "Hobro",
	"Aalborg": "Hobro",
	"Aarhus": "Hobro",
	# Kildemose
	"Allerød": "Kildemose",
	"Ballerup": "Kildemose",
	"Christiansø": "Kildemose",
	"Egedal": "Kildemose",
	"Fredensborg": "Kildemose",
	"Frederikssund": "Kildemose",
	"Furesø": "Kildemose",
	"Gentofte": "Kildemose",
	"Gladsaxe": "Kildemose",
	"Gribskov": "Kildemose",
	"Halsnæs": "Kildemose",
	"Helsingør": "Kildemose",
	"Herlev": "Kildemose",
	"Hillerød": "Kildemose",
	"Hørsholm": "Kildemose",
	"Lyngby-Taarbæk": "Kildemose",
	"Rudersdal": "Kildemose",
	# Liljeborg
	"Albertslund": "Liljeborg",
	"Bornholm": "Liljeborg",
	"Brøndby": "Liljeborg",
	"Dragør": "Liljeborg",
	"Faxe": "Liljeborg",
	"Frederiksberg": "Liljeborg",
	"Glostrup": "Liljeborg",
	"Greve": "Liljeborg",
	"Holbæk": "Liljeborg",
	"Hvidovre": "Liljeborg",
	"Høje-Taastrup": "Liljeborg",
	"Ishøj": "Liljeborg",
	"København": "Liljeborg",
	"Køge": "Liljeborg",
	"Lejre": "Liljeborg",
	"Odsherred": "Liljeborg",
	"Ringsted": "Liljeborg",
	"Roskilde": "Liljeborg",
	"Rødovre": "Liljeborg",
	"Solrød": "Liljeborg",
	"Stevns": "Liljeborg",
	"Tårnby": "Liljeborg",
	"Vallensbæk": "Liljeborg",
	# Skælskør
	"Assens": "Skælskør",
	"Fredericia": "Skælskør",
	"Faaborg-Midtfyn": "Skælskør",
	"Guldborgsund": "Skælskør",
	"Kalundborg": "Skælskør",
	"Kerteminde": "Skælskør",
	"Langeland": "Skælskør",
	"Lolland": "Skælskør",
	"Middelfart": "Skælskør",
	"Nordfyns": "Skælskør",
	"Nyborg": "Skælskør",
	"Næstved": "Skælskør",
	"Odense": "Skælskør",
	"Slagelse": "Skælskør",
	"Sorø": "Skælskør",
	"Svendborg": "Skælskør",
	"Vordingborg": "Skælskør",
	"Ærø": "Skælskør",
}


def _normalize_kommune(value: str) -> str:
	return value.strip()


def _find_kommune_col(header: List[str]) -> int:
	"""
	The first column in your export is the municipality name, but we still
	try to find it by name to be robust.
	"""
	for i, col in enumerate(header):
		if "Beliggenhedskommune" in col:
			return i
	return 0


def add_column(
	*,
	in_path: Path,
	out_path: Path,
	inplace: bool,
	progress_every: int,
) -> None:
	# When running inplace, always base temp file name on the input path
	# to avoid confusing output/locations.
	tmp_path = (in_path if inplace else out_path).with_suffix((in_path if inplace else out_path).suffix + ".tmp")

	missing_counts: Dict[str, int] = {}
	written_rows = 0

	with in_path.open("r", encoding="utf-8", newline="") as fin:
		reader = csv.reader(fin, delimiter=";")
		header = next(reader)
		kommune_idx = _find_kommune_col(header)
		out_header = [*header, "Julemærkehjem"]

		tmp_path.parent.mkdir(parents=True, exist_ok=True)
		with tmp_path.open("w", encoding="utf-8", newline="") as fout:
			writer = csv.writer(fout, delimiter=";")
			writer.writerow(out_header)

			for row_idx, row in enumerate(reader, start=1):
				kommune = _normalize_kommune(row[kommune_idx]) if kommune_idx < len(row) else ""
				jh = MUNICIPALITY_TO_JULEMAERKEHJEM.get(kommune, "")
				if not jh and kommune:
					missing_counts[kommune] = missing_counts.get(kommune, 0) + 1

				writer.writerow([*row, jh])
				written_rows += 1

				if progress_every and (row_idx % progress_every == 0):
					print(f"Processed {row_idx:,} rows...")

	print(f"Done. Wrote {written_rows:,} data rows to {tmp_path}")

	if missing_counts:
		top_missing = sorted(missing_counts.items(), key=lambda kv: (-kv[1], kv[0]))
		print(f"WARNING: {len(top_missing)} kommune(r) had no mapping.")
		print("Top missing:")
		for name, cnt in top_missing[:30]:
			print(f"- {name}: {cnt:,} rows")

	if inplace:
		backup = in_path.with_suffix(in_path.suffix + ".bak")
		if not backup.exists():
			os.replace(in_path, backup)
		else:
			# If backup already exists, keep it and overwrite original directly.
			in_path.unlink()
		os.replace(tmp_path, in_path)
		print(f"Replaced {in_path} (backup: {backup})")
	else:
		os.replace(tmp_path, out_path)
		print(f"Wrote {out_path}")


def build_parser() -> argparse.ArgumentParser:
	p = argparse.ArgumentParser(description="Add 'Julemærkehjem' column to trivsel CSV.")
	p.add_argument(
		"--in",
		dest="in_path",
		type=Path,
		default=Path("out/trivsel_alle_sider.csv"),
		help="Input CSV (semicolon separated). Default: out/trivsel_alle_sider.csv",
	)
	p.add_argument(
		"--out",
		dest="out_path",
		type=Path,
		default=Path("out/trivsel_alle_sider.csv"),
		help="Output CSV. Default: same as --in",
	)
	p.add_argument(
		"--inplace",
		action="store_true",
		help="Replace --in file (writes a .bak backup once).",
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
	inplace = bool(args.inplace) or (args.in_path.resolve() == args.out_path.resolve())

	if not args.in_path.exists():
		print(f"Input file not found: {args.in_path}")
		return 2

	add_column(
		in_path=args.in_path,
		out_path=args.out_path,
		inplace=inplace,
		progress_every=int(args.progress_every),
	)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())

