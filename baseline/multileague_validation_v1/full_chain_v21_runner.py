"""Full-chain EPL/Bundesliga retrospective runner and strict data audit.

OpenFootball match dates do not contain verified kickoff times or historical
pre-match observation timestamps. Timestamp fields emitted here are explicitly
synthetic placeholders solely to satisfy runner validation; results are NOT
a point-in-time-proven live forecast backtest.
"""
from __future__ import annotations
import json, hashlib, sys
from pathlib import Path
from datetime import date, timedelta
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT))
from expanding_window_model_runner_v21 import run_folds

SEASONS = [f"{y}-{str(y+1)[-2:]}" for y in range(2015, 2025)]
LEAGUES = {"epl": ("EPL", 380), "bundesliga": ("Bundesliga", 306)}

def season_start(s):
    y=int(s.split("-")[0]); return date(y,7,1)
def season_end(s):
    y=int(s.split("-")[0]); return date(y+1,6,30)

def load_archive(league, label, expected):
    rows=[]; audit=[]; all_ids=set()
    for season in SEASONS:
        path=DATA/f"{league}_{season}.json"
        if not path.exists(): raise FileNotFoundError(f"missing_source:{path.name}")
        payload=json.loads(path.read_text(encoding="utf-8"))
        matches=payload.get("matches")
        if not isinstance(matches,list): raise ValueError(f"{path.name}:matches_not_list")
        valid=0; errors=[]
        for ix,m in enumerate(matches,1):
            rawdate=m.get("date"); home=str(m.get("team1") or "").strip(); away=str(m.get("team2") or "").strip()
            ft=(m.get("score") or {}).get("ft")
            try:
                d=date.fromisoformat(str(rawdate)[:10])
                if not home or not away or home==away: raise ValueError("invalid_teams")
                if not isinstance(ft,list) or len(ft)!=2 or any(not isinstance(x,int) or isinstance(x,bool) or x<0 for x in ft): raise ValueError("invalid_or_missing_ft")
            except Exception as e:
                errors.append(f"row{ix}:{e}"); continue
            fid=f"{league}:{season}:{ix}"
            if fid in all_ids: raise ValueError(f"duplicate_id:{fid}")
            all_ids.add(fid); valid+=1
            # Synthetic times only; never claim source-observed timestamps.
            kickoff=(d.isoformat()+"T15:00:00+00:00")
            forecast=((d-timedelta(days=1)).isoformat()+"T12:00:00+00:00")
            rows.append({"fixture_id":fid,"date":d.isoformat(),"home_team":home,"away_team":away,
                         "ft_score":ft,"kickoff_at":kickoff,"forecast_at":forecast,
                         "league":label,"season":season,"timestamp_kind":"synthetic_date_proxy"})
        audit.append({"league":label,"season":season,"source_rows":len(matches),"valid_ft_rows":valid,
                      "invalid_rows":len(errors),"expected_matches":expected,"count_matches_expected":len(matches)==expected,
                      "all_scores_complete":valid==len(matches),"sample_errors":errors[:5]})
    return rows,audit

def main():
    out=ROOT/"full_chain_output"; out.mkdir(exist_ok=True)
    combined=[]
    audit_all=[]
    for league,(label,expected) in LEAGUES.items():
        rows,audit=load_archive(league,label,expected); audit_all.extend(audit)
        # Yearly expanding folds, held-out seasons 2018-19 through 2024-25.
        folds=[]
        for year in range(2018,2025):
            s=f"{year}-{str(year+1)[-2:]}"
            previous_season=f"{year-1}-{str(year)[-2:]}"
            previous_last_date=max(r["date"] for r in rows if r["season"]==previous_season)
            train_end=(date.fromisoformat(previous_last_date)+timedelta(days=1)).isoformat()
            folds.append({"fold_id":f"{league}_{s}","train_end":train_end,
                          "test_start":f"{year}-08-01","test_end":max(r["date"] for r in rows if r["season"]==s)})
        result=run_folds(rows,folds)
        (out/f"{league}_forecasts.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        for fold in result["folds"]:
            scores=[x["scoring"] for x in fold["forecasts"]]
            n=len(scores)
            combined.append({"league":label,"fold":fold["fold_id"],"train_n":fold["train_matches"],
                "test_n":n,"purged_n":fold["purged_boundary_matches"],
                "wdl_accuracy":sum(1 for x in scores if x["wdl_correct"])/n if n else None,
                "wdl_log_loss":sum(x["wdl_log_loss"] for x in scores)/n if n else None,
                "wdl_brier":sum(x["wdl_brier"] for x in scores)/n if n else None,
                "exact_score_log_loss":sum(x["exact_score_log_loss"] for x in scores)/n if n else None})
    report={"schema":"longpan_v21_full_chain_audit_v1","status":"experimental_backtest_completed_with_synthetic_forecast_timestamps",
        "timestamp_provenance":"UNVERIFIED: forecast/kickoff datetimes are synthetic date proxies; no source-capture timestamp or real kickoff time in archive",
        "features":"final scores only; no odds, lineup, injuries, news or tactical data",
        "score_grid":"0..10 goals, finite support, conditional renormalization",
        "source_audit":audit_all,"fold_metrics":combined,
        "production_promotion":"NOT AUTHORIZED; timestamp provenance and paired V1.6 comparison remain required"}
    (out/"full_chain_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"status":report["status"],"seasons":len(SEASONS),"leagues":len(LEAGUES),
        "source_rows":sum(x["source_rows"] for x in audit_all),"valid_rows":sum(x["valid_ft_rows"] for x in audit_all),
        "folds":len(combined),"report":"full_chain_output/full_chain_report.json"},indent=2))
if __name__=="__main__": main()
