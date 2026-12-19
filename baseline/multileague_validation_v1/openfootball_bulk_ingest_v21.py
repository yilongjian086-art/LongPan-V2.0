"""Bulk downloader and canonicalizer for pinned OpenFootball club archives."""
from __future__ import annotations
import argparse, hashlib, json, re, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from openfootball_ingest_v21 import parse_football_json
from openfootball_txt_ingest_v21 import parse_football_txt

SOURCE_COMMITS = {
 "openfootball/football.json":"254520874b77d916d77ce64888e7889963b4efc6",
 "openfootball/england":"6e4993ec11ef5f5951ad0d6406f2c98eafa57c34",
 "openfootball/deutschland":"c34532ab6950aa0089ef1c736ffdb8c818c3356f",
 "openfootball/espana":"2a585f770010c88d2bd9875f7ab9ecbcf8a9d5dd",
 "openfootball/italy":"a2397b0ffd9cbbb609c77950f9e496de28f4db99",
 "openfootball/europe":"ad0889ecbffdeee33bb2681cb9c7c4e72f1b76ab",
 "openfootball/champions-league":"abfaeddc2ee3d14f99ecc163c9ddb46cb4d67cef",
}

def _seasons(start: int, end: int) -> list[str]:
 return [f"{year}-{str(year+1)[-2:]}" for year in range(start,end+1)]

def build_source_plan() -> list[dict[str,str]]:
 plan=[]
 leagues={"ENG-PL":"en.1.json","ESP-LL":"es.1.json","GER-BUN":"de.1.json","ITA-SA":"it.1.json","FRA-L1":"fr.1.json"}
 for comp,filename in leagues.items():
  for season in _seasons(2015,2026):
   plan.append({"competition_id":comp,"season":season,"repository":"openfootball/football.json","commit_sha":SOURCE_COMMITS["openfootball/football.json"],"path":f"{season}/{filename}","format":"json"})
 specs=[
  ("ENG-FA","openfootball/england","facup.txt",2018,2024),
  ("ENG-EFL","openfootball/england","eflcup.txt",2018,2024),
  ("GER-DFB","openfootball/deutschland","cup.txt",2018,2025),
  ("ESP-CDR","openfootball/espana","cup.txt",2020,2024),
  ("ITA-CI","openfootball/italy","cup.txt",2020,2024),
  ("UEFA-UCL","openfootball/champions-league","cl.txt",2015,2025),
  ("UEFA-UEL","openfootball/champions-league","el.txt",2020,2024),
  ("UEFA-UECL","openfootball/champions-league","conf.txt",2021,2024),
 ]
 for comp,repo,filename,start,end in specs:
  for season in _seasons(start,end):
   plan.append({"competition_id":comp,"season":season,"repository":repo,"commit_sha":SOURCE_COMMITS[repo],"path":f"{season}/{filename}","format":"football_txt"})
 plan.append({"competition_id":"FRA-CDF","season":"2024-25","repository":"openfootball/europe","commit_sha":SOURCE_COMMITS["openfootball/europe"],"path":"france/2024-25_frcup.txt","format":"football_txt"})
 return sorted(plan,key=lambda row:(row["competition_id"],row["season"]))

def _safe(value: str) -> str:
 return re.sub(r"[^A-Za-z0-9._-]+","-",value).strip("-")

def _atomic_write(path: Path, content: bytes) -> None:
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_name(path.name+".staging")
 if temp.exists(): raise FileExistsError(temp)
 with temp.open("xb") as handle:
  handle.write(content); handle.flush()
 temp.replace(path)

def _canonical_json_bytes(payload: dict[str, Any]) -> bytes:
 return (json.dumps(payload,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8")

def _download(url: str) -> bytes:
 request=urllib.request.Request(url,headers={"User-Agent":"LongPan-V2.1-data-audit/1.0"})
 with urllib.request.urlopen(request,timeout=45) as response:
  if response.status!=200: raise RuntimeError(f"unexpected HTTP status {response.status}: {url}")
  return response.read()

def run_bulk_ingest(output_dir: str | Path) -> dict[str,Any]:
 output=Path(output_dir); output.mkdir(parents=True,exist_ok=False)
 captured=datetime.now(timezone.utc).isoformat(timespec="seconds")
 plan=build_source_plan()
 manifest={"schema_version":"longpan.openfootball.bulk_ingest.v21.0","captured_at_utc":captured,"source_plan_count":len(plan),"completed_count":0,"errors":[],"entries":[],"strict_notice":"captured_at_utc is retrieval provenance only; no observed_at_utc or kickoff_utc is inferred."}
 for item in plan:
  repo=item["repository"]; sha=item["commit_sha"]; path=item["path"]
  url=f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"
  seed=f"{item['competition_id']}|{item['season']}|{repo}|{sha}|{path}"
  snapshot_id="of-"+hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
  raw_path=None; raw_sha=None
  try:
   raw=_download(url); raw_sha=hashlib.sha256(raw).hexdigest()
   raw_path=Path("raw")/_safe(item["competition_id"])/item["season"]/Path(path).name
   canonical_path=Path("canonical")/_safe(item["competition_id"])/f"{item['season']}.json"
   # Preserve exact source bytes even when strict parsing rejects the file.
   _atomic_write(output/raw_path,raw)
   common={"competition_id":item["competition_id"],"season":item["season"],"source_snapshot_id":snapshot_id,"source_repository":repo,"source_commit_sha":sha,"source_path":path,"captured_at_utc":captured}
   if item["format"]=="json": parsed=parse_football_json(raw,**common)
   else: parsed=parse_football_txt(raw.decode("utf-8"),**common)
   parsed["raw_source_sha256"]=raw_sha; parsed["source_url"]=url
   canonical=_canonical_json_bytes(parsed)
   _atomic_write(output/canonical_path,canonical)
   fixtures=parsed["fixtures"]
   unresolved=sum(1 for row in fixtures if row.get("full_time_score") is None and row.get("regulation_score") is None and row.get("extra_time_score") is None and row.get("penalties_score") is None)
   manifest["entries"].append({**item,"source_snapshot_id":snapshot_id,"source_url":url,"raw_source_sha256":raw_sha,"raw_bytes":len(raw),"fixture_rows":len(fixtures),"unresolved_outcome_rows":unresolved,"raw_output_path":raw_path.as_posix(),"canonical_output_path":canonical_path.as_posix(),"status":"ingested"})
   manifest["completed_count"]+=1
  except Exception as exc:
   manifest["errors"].append({**item,"source_url":url,"status":"failed","raw_output_path":raw_path.as_posix() if raw_path is not None and (output/raw_path).is_file() else None,"raw_source_sha256":raw_sha,"error_type":type(exc).__name__,"error":str(exc)})
 manifest_path=output/"ingestion_manifest.json"
 _atomic_write(manifest_path,(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
 if manifest["errors"] or manifest["completed_count"]!=len(plan):
  details="; ".join(f"{row['competition_id']} {row['season']} {row['path']}: {row['error_type']} {row['error']}" for row in manifest["errors"])
  raise RuntimeError(f"Bulk ingest incomplete: {manifest['completed_count']}/{len(plan)} files; {len(manifest['errors'])} errors. {details}. See {manifest_path}")
 return manifest

def main() -> None:
 parser=argparse.ArgumentParser(); parser.add_argument("--output-dir",required=True); args=parser.parse_args()
 report=run_bulk_ingest(args.output_dir)
 print(json.dumps({"source_files":report["completed_count"],"fixtures":sum(x["fixture_rows"] for x in report["entries"]),"unresolved_outcome_rows":sum(x["unresolved_outcome_rows"] for x in report["entries"]),"manifest":str(Path(args.output_dir)/"ingestion_manifest.json"),"captured_at_utc":report["captured_at_utc"]},ensure_ascii=False))

if __name__=="__main__": main()
