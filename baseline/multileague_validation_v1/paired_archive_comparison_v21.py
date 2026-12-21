"""Paired comparison of archived V1.6 CSV and V2.1 forecast JSON.

The V1.6 archive has WDL probabilities and realized-score probability, not
per-fixture score matrices. This adapter therefore reports WDL LL/Brier and
exact-score LL; it never fabricates a V1.6 matrix.
"""
from __future__ import annotations
import argparse, csv, json, math, random
from collections import defaultdict
from pathlib import Path

class PairingError(ValueError): pass

def aliases_from(path):
    out={}
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            league,raw,canonical=(r[k].strip() for k in ("league","raw_name","canonical_name"))
            if not league or not raw or not canonical: raise PairingError("invalid_alias_row")
            k=(league.lower(),raw)
            if k in out and out[k]!=canonical: raise PairingError("conflicting_alias:"+str(k))
            out[k]=canonical
    return out

def key(league,season,date,home,away,aliases):
    league=league.lower().strip()
    return (league,season.strip(),date[:10],aliases.get((league,home.strip()),home.strip()),
            aliases.get((league,away.strip()),away.strip()))

def load_v16(path,aliases):
    required={"league","season","date","home_team","away_team","actual_score","actual_class",
              "p_home_win","p_draw","p_away_win","actual_score_probability"}
    out={}
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if required-set(reader.fieldnames or []): raise PairingError("v16_missing_columns")
        for n,r in enumerate(reader,2):
            k=key(r["league"],r["season"],r["date"],r["home_team"],r["away_team"],aliases)
            if k in out: raise PairingError("duplicate_v16_fixture:"+str(k))
            p=[float(r[x]) for x in ("p_home_win","p_draw","p_away_win")]
            sp=float(r["actual_score_probability"]); cls=int(r["actual_class"])
            if cls not in (0,1,2) or any(not math.isfinite(x) or x<0 for x in p) or abs(sum(p)-1)>1e-6:
                raise PairingError("invalid_v16_probabilities_line_"+str(n))
            if not math.isfinite(sp) or not 0<=sp<=1: raise PairingError("invalid_v16_score_probability")
            out[k]={"score":r["actual_score"],"class":cls,"wdl":p,"score_p":sp}
    return out

def matrix_wdl(m):
    h=d=a=0.0
    for i,row in enumerate(m):
        for j,p in enumerate(row):
            if i>j:h+=p
            elif i==j:d+=p
            else:a+=p
    return [h,d,a]

def load_v21(paths,aliases):
    out={}
    for path in paths:
        data=json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data.get("folds"),list): raise PairingError("v21_missing_folds")
        for fold in data["folds"]:
            if "_" not in fold.get("fold_id",""): raise PairingError("invalid_fold_id")
            league,season=fold["fold_id"].split("_",1)
            for x in fold.get("forecasts",[]):
                m=x.get("score_matrix"); hg=x.get("actual_home_goals"); ag=x.get("actual_away_goals")
                if not isinstance(m,list) or not m or any(not isinstance(r,list) or len(r)!=len(m) for r in m):
                    raise PairingError("invalid_v21_matrix")
                if not isinstance(hg,int) or not isinstance(ag,int) or hg<0 or ag<0: raise PairingError("invalid_v21_score")
                if any(not math.isfinite(p) or p<0 for row in m for p in row) or abs(sum(map(sum,m))-1)>1e-6:
                    raise PairingError("invalid_v21_probabilities")
                k=key(league,season,x["kickoff_at"],x["home_team"],x["away_team"],aliases)
                if k in out: raise PairingError("duplicate_v21_fixture:"+str(k))
                out[k]={"id":x.get("fixture_id"),"score":f"{hg}-{ag}",
                        "class":0 if hg>ag else 1 if hg==ag else 2,
                        "wdl":matrix_wdl(m),"score_p":m[hg][ag] if hg<len(m) and ag<len(m) else 0.0}
    return out

def losses(p,cls):
    return -math.log(max(p[cls],1e-15)),sum((p[i]-(1.0 if i==cls else 0.0))**2 for i in range(3))

def compare(v16,v21,bootstrap=5000,seed=20261221):
    rows=[]
    for k in sorted(set(v16)&set(v21)):
        b,c=v16[k],v21[k]
        if b["score"]!=c["score"]: raise PairingError("actual_score_mismatch:"+str(k))
        if b["class"]!=c["class"]: raise PairingError("actual_class_mismatch:"+str(k))
        bl,bb=losses(b["wdl"],b["class"]); cl,cb=losses(c["wdl"],c["class"])
        rows.append({"league":k[0],"season":k[1],"date":k[2],"home_team":k[3],"away_team":k[4],
          "v21_fixture_id":c["id"],"actual_score":b["score"],
          "v16_wdl_log_loss":bl,"v21_wdl_log_loss":cl,"v16_wdl_brier":bb,"v21_wdl_brier":cb,
          "v16_exact_score_log_loss":-math.log(max(b["score_p"],1e-15)),
          "v21_exact_score_log_loss":-math.log(max(c["score_p"],1e-15))})
    if not rows: raise PairingError("no_paired_fixtures")
    metric={"wdl_log_loss":("v16_wdl_log_loss","v21_wdl_log_loss"),
            "wdl_brier":("v16_wdl_brier","v21_wdl_brier"),
            "exact_score_log_loss":("v16_exact_score_log_loss","v21_exact_score_log_loss")}
    def summarize(rs):
        z={}
        for name,(bk,ck) in metric.items():
            bv=sum(x[bk] for x in rs)/len(rs); cv=sum(x[ck] for x in rs)/len(rs)
            z[name]={"n":len(rs),"v16_mean":bv,"v21_mean":cv,"v16_minus_v21":bv-cv}
        return z
    clusters=defaultdict(list); leagues=defaultdict(list)
    for r in rows: clusters[(r["league"],r["season"])].append(r); leagues[r["league"]].append(r)
    rng=random.Random(seed); boot={m:[] for m in metric}; keys=sorted(clusters)
    for _ in range(bootstrap):
        sample=[r for k in (rng.choice(keys) for __ in keys) for r in clusters[k]]
        for m,(bk,ck) in metric.items(): boot[m].append(sum(r[bk]-r[ck] for r in sample)/len(sample))
    overall=summarize(rows)
    for m,vals in boot.items():
        vals.sort(); overall[m]["league_season_cluster_bootstrap_95_ci"]=[vals[int(.025*(len(vals)-1))],vals[int(.975*(len(vals)-1))]]
    coverage={}
    for league in sorted({k[0] for k in set(v16)|set(v21)}):
        coverage[league]={}
        for season in sorted({k[1] for k in set(v16)|set(v21) if k[0]==league}):
            n16=sum(k[0]==league and k[1]==season for k in v16)
            n21=sum(k[0]==league and k[1]==season for k in v21)
            n=sum(r["league"]==league and r["season"]==season for r in rows)
            coverage[league][season]={"v16_fixtures":n16,"v21_fixtures":n21,"paired_fixtures":n,
              "v21_coverage":n/n21 if n21 else None,"v16_coverage":n/n16 if n16 else None}
    return {"schema":"longpan_v21_v16_archive_paired_comparison_v1","status":"paired_archive_comparison",
      "n_v16":len(v16),"n_v21":len(v21),"n_paired":len(rows),"n_unpaired_v16":len(set(v16)-set(v21)),
      "n_unpaired_v21":len(set(v21)-set(v16)),"coverage":coverage,
      "metrics":{"overall":overall,"by_league":{k:summarize(v) for k,v in sorted(leagues.items())},
       "by_league_season":{f"{k[0]}:{k[1]}":summarize(v) for k,v in sorted(clusters.items())}},
      "delta_sign":"v16_minus_v21; positive means V2.1 has lower loss",
      "bootstrap":{"method":"league-season cluster bootstrap","replicates":bootstrap,"seed":seed},
      "limitations":["V1.6 archive stores WDL probabilities and realized-score probability, not full per-fixture score matrices; no V1.6 score-matrix Brier is reported.",
       "V2.1 forecast/kickoff timestamps are synthetic date proxies, not source-captured timestamps.",
       "Only exact league-season-date-home-away matches are paired; unmatched fixtures are reported, not silently included.",
       "This comparison does not authorize production promotion."],"paired_rows":rows}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--v16",type=Path,required=True); ap.add_argument("--v21",type=Path,nargs="+",required=True)
    ap.add_argument("--aliases",type=Path,required=True); ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--bootstrap",type=int,default=5000); a=ap.parse_args()
    report=compare(load_v16(a.v16,aliases_from(a.aliases)),load_v21(a.v21,aliases_from(a.aliases)),a.bootstrap)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"status":report["status"],"n_v16":report["n_v16"],"n_v21":report["n_v21"],
      "n_paired":report["n_paired"],"metrics":report["metrics"]["overall"]},indent=2))
if __name__=="__main__": main()
