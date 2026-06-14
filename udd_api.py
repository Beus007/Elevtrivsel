from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests


DEFAULT_BASE_URL = "https://api.uddannelsesstatistik.dk"
DEFAULT_ENV_FILE = Path(__file__).with_name("env.local")


def _ensure_bearer(token: str) -> str:
	token = token.strip()
	if not token:
		return token
	if token.lower().startswith("bearer "):
		return token
	return f"Bearer {token}"

_ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def _strip_quotes(value: str) -> str:
	value = value.strip()
	if len(value) >= 2 and ((value[0] == value[-1] == '"') or (value[0] == value[-1] == "'")):
		return value[1:-1]
	return value


def _read_env_file(path: Path) -> Dict[str, str]:
	"""
	Very small .env-style parser.
	Supports lines like: KEY=value, optional quotes, optional leading 'export', and comments with '#'.
	"""
	if not path.exists():
		return {}

	env: Dict[str, str] = {}
	for raw_line in path.read_text(encoding="utf-8").splitlines():
		line = raw_line.strip()
		if not line or line.startswith("#"):
			continue
		# Remove inline comments (best effort; keep simple)
		if " #" in line:
			line = line.split(" #", 1)[0].rstrip()
		m = _ENV_LINE_RE.match(line)
		if not m:
			continue
		key = m.group(1)
		val = _strip_quotes(m.group(2))
		env[key] = val
	return env


def _resolve_token(cli_token: Optional[str], env_file: Optional[Path]) -> Optional[str]:
	# 1) CLI flag wins
	if cli_token:
		return cli_token
	# 2) process env
	token = os.getenv("UDD_API_TOKEN") or os.getenv("UDD_API_KEY")
	if token:
		return token
	# 3) env.local file (if present)
	if env_file:
		values = _read_env_file(env_file)
		return values.get("UDD_API_TOKEN") or values.get("UDD_API_KEY")
	return None


def _split_csv(s: Optional[str]) -> Optional[List[str]]:
	if s is None:
		return None
	items = [part.strip() for part in s.split(",")]
	items = [part for part in items if part]
	return items or None


def _parse_filter_args(pairs: Optional[List[str]]) -> Optional[Dict[str, List[str]]]:
	"""
	Parse repeated args like:
	  --filter "KØN=dreng,pige" --filter "KLASSETRIN=4,5"
	into:
	  {"KØN": ["dreng","pige"], "KLASSETRIN": ["4","5"]}
	"""
	if not pairs:
		return None
	filtre: Dict[str, List[str]] = {}
	for raw in pairs:
		if "=" not in raw:
			raise ValueError(f"Bad --filter value (expected KEY=V1,V2,...): {raw}")
		k, v = raw.split("=", 1)
		k = k.strip()
		vals = _split_csv(v) or []
		filtre[k] = vals
	return filtre or None


@dataclass(frozen=True)
class UddApiClient:
	base_url: str = DEFAULT_BASE_URL
	token: Optional[str] = None
	timeout_s: int = 60

	def _session(self) -> requests.Session:
		s = requests.Session()
		if self.token:
			s.headers["Authorization"] = _ensure_bearer(self.token)
		s.headers.setdefault("Accept", "application/json")
		return s

	def skema(
		self,
		*,
		omraade: Optional[str] = None,
		emne: Optional[str] = None,
		emne_filter: Optional[int] = None,
		underemne: Optional[str] = None,
		detalje: Optional[str] = None,
	) -> str:
		# Important: the API expects `emne_filter` as an int (not null),
		# so we only send it if provided.
		payload_raw: Dict[str, Any] = {
			"område": omraade,
			"emne": emne,
			"emne_filter": emne_filter,
			"underemne": underemne,
			"detalje": detalje,
		}
		payload = {k: v for k, v in payload_raw.items() if v is not None}
		url = f"{self.base_url}/Api/v1/skema"
		with self._session() as s:
			r = s.post(url, json=payload, timeout=self.timeout_s)
			r.raise_for_status()
			return r.text

	def statistik(self, *, payload: Dict[str, Any]) -> str:
		url = f"{self.base_url}/Api/v1/statistik"
		with self._session() as s:
			r = s.post(url, json=payload, timeout=self.timeout_s)
			r.raise_for_status()
			return r.text

	def metadata_dcat_ap_dk(self) -> str:
		url = f"{self.base_url}/Metadata/v1/DCAT-AP-DK"
		with self._session() as s:
			r = s.get(url, timeout=self.timeout_s)
			r.raise_for_status()
			return r.text


def _load_json(path: Path) -> Dict[str, Any]:
	return json.loads(path.read_text(encoding="utf-8"))

def _count_data_lines(csv_text: str) -> int:
	"""
	Best-effort line count for progress messages.
	We treat the first line as header when present.
	"""
	if not csv_text:
		return 0
	lines = csv_text.splitlines()
	if not lines:
		return 0
	# If only header line exists, count as 0 data lines.
	return max(0, len(lines) - 1)


def _append_csv_page(out: Path, csv_text: str, *, is_first_page: bool, header_line: Optional[str]) -> Optional[str]:
	"""
	Append CSV response to `out`.
	- For first page: write full text, capture header
	- For subsequent pages: skip header if it matches the first page's header
	Returns the detected header line (from first non-empty response).
	"""
	out.parent.mkdir(parents=True, exist_ok=True)

	if not csv_text:
		return header_line

	lines = csv_text.splitlines(keepends=True)
	if not lines:
		return header_line

	first_line = lines[0].lstrip("\ufeff")  # tolerate UTF-8 BOM

	if is_first_page and header_line is None:
		header_line = first_line.rstrip("\r\n")

	if is_first_page or header_line is None:
		with out.open("w", encoding="utf-8", newline="") as f:
			f.write(csv_text)
		return header_line

	# Append, skipping header if it matches exactly.
	if first_line.rstrip("\r\n") == header_line:
		lines_to_write = lines[1:]
	else:
		lines_to_write = lines

	if lines_to_write:
		with out.open("a", encoding="utf-8", newline="") as f:
			f.writelines(lines_to_write)
	return header_line


def _write_text(out: Optional[Path], text: str) -> None:
	if out is None:
		print(text)
		return
	out.parent.mkdir(parents=True, exist_ok=True)
	out.write_text(text, encoding="utf-8")
	print(f"Wrote {out}")

def _print_http_error_details(status_code: int, body_text: str, *, max_chars: int = 2000) -> None:
	print(f"HTTP {status_code} error")
	body_text = (body_text or "").strip()
	if not body_text:
		return
	if len(body_text) > max_chars:
		print(body_text[:max_chars] + "\n... (truncated)")
	else:
		print(body_text)


def _build_statistik_payload_from_args(args: argparse.Namespace) -> Dict[str, Any]:
	noegletal = _split_csv(args.noegletal) or []
	detaljering = _split_csv(args.detaljering) or []
	if not noegletal:
		raise ValueError("--noegletal is required (comma-separated)")
	if not detaljering:
		raise ValueError("--detaljering is required (comma-separated)")

	filtre = _parse_filter_args(args.filter)

	payload: Dict[str, Any] = {
		"område": args.omraade,
		"emne": args.emne,
		"underemne": args.underemne,
		"nøgletal": noegletal,
		"detaljering": detaljering,
		"filtre": filtre,
		"tomme_rækker": bool(args.tomme_raekker),
		"indlejret": bool(args.indlejret),
		"formattering": args.formattering,
		"side": int(args.side),
		"side_størrelse": int(args.side_stoerrelse),
	}

	# Drop optional keys if they are None (so we don't send null everywhere)
	return {k: v for k, v in payload.items() if v is not None}


def build_parser() -> argparse.ArgumentParser:
	p = argparse.ArgumentParser(
		prog="udd_api",
		description=(
			"Client/CLI for Uddannelsesstatistik API.\n"
			"Docs: https://api.uddannelsesstatistik.dk/api-docs/index.html#section/Eksempler"
		),
	)
	p.add_argument("--base-url", default=DEFAULT_BASE_URL)
	p.add_argument(
		"--token",
		default=None,
		help="API token. If omitted, reads UDD_API_TOKEN/UDD_API_KEY env var.",
	)
	p.add_argument(
		"--env-file",
		type=Path,
		default=DEFAULT_ENV_FILE,
		help="Optional env file (default: elevtrivsel/env.local). Used if --token and env vars are not set.",
	)
	p.add_argument("--timeout", type=int, default=60)

	sub = p.add_subparsers(dest="cmd", required=True)

	# skema
	sk = sub.add_parser("skema", help="POST /Api/v1/skema (discover available schema/dimensions)")
	sk.add_argument("--omraade", "--område", dest="omraade")
	sk.add_argument("--emne")
	sk.add_argument("--emne-filter", dest="emne_filter", type=int)
	sk.add_argument("--underemne")
	sk.add_argument("--detalje")
	sk.add_argument("--out", type=Path)

	# statistik
	st = sub.add_parser("statistik", help="POST /Api/v1/statistik (fetch data)")
	st.add_argument(
		"--payload",
		type=Path,
		help="Path to JSON payload file (if provided, overrides the individual flags).",
	)
	st.add_argument("--omraade", "--område", dest="omraade")
	st.add_argument("--emne")
	st.add_argument("--underemne")
	st.add_argument("--noegletal", "--nøgletal", dest="noegletal", help="Comma-separated")
	st.add_argument("--detaljering", help="Comma-separated")
	st.add_argument(
		"--filter",
		action="append",
		help='Repeatable: KEY=V1,V2,... (builds "filtre" object)',
	)
	st.add_argument("--tomme-raekker", action="store_true")
	st.add_argument("--indlejret", action="store_true")
	st.add_argument("--formattering", default="json", help='Usually "json" or "csv"')
	st.add_argument("--side", type=int, default=1)
	st.add_argument("--side-stoerrelse", type=int, default=100000)
	st.add_argument("--out", type=Path)

	# statistik paginate (CSV)
	stp = sub.add_parser(
		"statistik-paginate",
		help="POST /Api/v1/statistik for side=1..N, append CSV pages into one file (stops on HTTP 401).",
	)
	stp.add_argument("--payload", type=Path, required=True, help="Path to JSON payload template")
	stp.add_argument("--out", type=Path, required=True, help="Output CSV file (appended)")
	stp.add_argument("--start-side", type=int, default=1)
	stp.add_argument("--max-pages", type=int, default=100000)
	stp.add_argument("--verbose", action="store_true", help="Print a bit more request info")

	# metadata
	md = sub.add_parser("metadata", help="GET /Metadata/v1/DCAT-AP-DK")
	md.add_argument("--out", type=Path)

	return p


def main(argv: Optional[List[str]] = None) -> int:
	parser = build_parser()
	args = parser.parse_args(argv)

	token = _resolve_token(args.token, args.env_file)
	client = UddApiClient(base_url=args.base_url, token=token, timeout_s=args.timeout)

	try:
		if args.cmd == "skema":
			text = client.skema(
				omraade=args.omraade,
				emne=args.emne,
				emne_filter=args.emne_filter,
				underemne=args.underemne,
				detalje=args.detalje,
			)
			_write_text(args.out, text)
			return 0

		if args.cmd == "statistik":
			if args.payload:
				payload = _load_json(args.payload)
			else:
				# Basic validation for required fields when building from flags
				missing = [k for k in ("omraade", "emne", "underemne") if not getattr(args, k)]
				if missing:
					raise ValueError(f"Missing required flags: {', '.join('--' + m for m in missing)}")
				payload = _build_statistik_payload_from_args(args)

			text = client.statistik(payload=payload)
			_write_text(args.out, text)
			return 0

		if args.cmd == "metadata":
			text = client.metadata_dcat_ap_dk()
			_write_text(args.out, text)
			return 0

		if args.cmd == "statistik-paginate":
			payload_template = _load_json(args.payload)
			if str(payload_template.get("formattering", "")).lower() != "csv":
				print('Note: payload "formattering" is not "csv" (you may want to set it).')

			out: Path = args.out
			side = int(args.start_side)
			header_line: Optional[str] = None

			print(f"Writing CSV to: {out}")
			for i in range(int(args.max_pages)):
				payload = dict(payload_template)
				payload["side"] = side

				if args.verbose:
					print(f"[side {side}] POST /Api/v1/statistik payload keys={sorted(payload.keys())}")
				else:
					print(f"[side {side}] requesting...")

				try:
					text = client.statistik(payload=payload)
					data_lines = _count_data_lines(text)
					header_line = _append_csv_page(
						out,
						text,
						is_first_page=(side == int(args.start_side)),
						header_line=header_line,
					)
					print(f"[side {side}] OK, appended ~{data_lines} rows")
					side += 1
				except requests.HTTPError as e:
					resp = getattr(e, "response", None)
					if resp is not None and resp.status_code == 401:
						print(f"[side {side}] HTTP 401 -> stopping pagination")
						# The body often contains useful info (title/traceId).
						_print_http_error_details(resp.status_code, resp.text)
						return 0
					if resp is not None:
						print(f"[side {side}] HTTP {resp.status_code} error -> stopping")
						_print_http_error_details(resp.status_code, resp.text)
					else:
						print(f"[side {side}] HTTP error -> stopping: {e}")
					return 2

			print(f"Reached max-pages={args.max_pages} -> stopping")
			return 0

		raise ValueError(f"Unknown command: {args.cmd}")

	except requests.HTTPError as e:
		resp = getattr(e, "response", None)
		if resp is not None:
			_print_http_error_details(resp.status_code, resp.text)
		else:
			print(str(e))
		return 2
	except Exception as e:
		print(f"Error: {e}")
		return 2


if __name__ == "__main__":
	raise SystemExit(main())

