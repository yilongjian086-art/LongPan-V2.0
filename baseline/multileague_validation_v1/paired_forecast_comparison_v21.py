"""Strict paired comparison for two frozen forecast artifacts (V1.6 vs V2.1)."""
from __future__ import annotations
import argparse, json, math, random
from pathlib import Path

class CompareError(ValueError): pass

def load_forecasts(path):
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    rows=[]
    folds=data.get("folds")
    if not isinstance(folds,list): raise CompareError("artifact_missing_folds")
    for fold in folds:
        fid=fold.get("fold_id")
        forecasts=fold.get("forecasts")
        if not isinstance(fid,str) or not isinstance(forecasts,list): raise CompareError("invalid_fold_schema")
        for f in forecasts:
            matrix=f.get("score_matrix")
            actual=[f.get("actual_home_goals"),f.get("actual_away_goals")]
            if not isinstance(matrix,list) or len(matrix)<1 or not isinstance(actual[0],int) or not isinstance(actual[1],int):
                raise CompareError("forecast_missing_matrix_or_actual_score")
            if any(not isinstance(row,list) or len(row)!=len(matrix) for row in matrix): raise CompareError("matrix_not_square")
            if any(not math.isfinite(p) or p<0 for row in matrix for p in row): raise CompareError("invalid_matrix_probability")
            total=sum(sum(row) for row in matrix)
            if abs(total-1)>1e-6: raise CompareError("matrix_not_normalized")
            rows.append({"fixture_id":f.get("fixture_id"),"fold_id":fid,"league":f.get("league"),
                         "season":f.get("season"),"actual":actual,"matrix":matrix})
    ids=[r["fixture_id"] for r in rows]
    if any(not isinstance(x,str) or not x for x in ids): raise CompareError("missing_fixture_id")
    if len(ids)!=len(set(ids)): raise CompareError("duplicate_fixture_id")
    return {r["fixture_id"]:r for r in rows}

def wdl(matrix):
    h=d=a=0.0
    for i,row in enumerate(matrix):
        for j,p in enumerate(row):
            if i>j:h+=p
            elif i==j:d+=p
            else:a+=p
    return [h,d,a]

def losses(row):
    probs=wdl(row["matrix"]); hg,ag=row["actual"]; cls=0 if hg>ag else 1 if hg==ag else 2
    ll=-math.log(max(probs[cls],1e-15))
    brier=sum((probs[i]-(1.0 if i==cls else 0.0))**2 for i in range(3))
    score_ll=-math.log(max(row["matrix"][hg][ag],1e-15)) if hg<len(row["matrix"]) and ag<len(row["matrix"]) else None
    return {"wdl_log_loss":ll,"wdl_brier":brier,"exact_score_log_loss":score_ll}

def compare(base, challenger, bootstrap=5000, seed=20261220):
    common=sorted(set(base)&set(challenger))
    if not common: raise CompareError("no_common_fixture_ids")
    if set(base)!=set(challenger): raise CompareError(f"fixture_set_mismatch:baseline={len(base)} challenger={len(challenger)} paired={len(common)}")
    pairs=[]
    for fid in common:
        b,c=base[fid],challenger[fid]
        if b["actual"]!=c["actual"]: raise CompareError(f"actual_score_mismatch:{fid}")
        if b["league"] and c["league"] and b["league"]!=c["league"]: raise CompareError(f"league_mismatch:{fid}")
        pairs.append({"fixture_id":fid,"league":c["league"] or b["league"],"season":c["season"] or b["season"],
                      "baseline":losses(b),"challenger":losses(c)})
    metrics=["wdl_log_loss","wdl_brier","exact_score_log_loss"]
    summary={}
    for metric in metrics:
        valid=[p for p in pairs if p["baseline"][metric] is not None and p["challenger"][metric] is not None]
        delta=[p["baseline"][metric]-p["challenger"][metric] for p in valid]
        summary[metric]={"n":len(delta),"baseline_mean":sum(p["baseline"][metric] for p in valid)/len(valid),
                         "challenger_mean":sum(p["challenger"][metric] for p in valid)/len(valid),
                         "baseline_minus_challenger":sum(delta)/len(delta)}
    # Resample complete league-season clusters to preserve within-season dependence.
    clusters={}
    for p in pairs: clusters.setdefault((p["league"],p["season"]),[]).append(p)
    keys=sorted(clusters,key=str); rng=random.Random(seed); boot={m:[] for m in metrics}
    for _ in range(bootstrap):
        sampled=[rng.choice(keys) for __ in keys]
        batch=[p for k in sampled for p in clusters[k]]
        for m in metrics:
            vals=[p["baseline"][m]-p["challenger"][m] for p in batch if p["baseline"][m] is not None and p["challenger"][m] is not None]
            if vals: boot[m].append(sum(vals)/len(vals))
    for m in metrics:
        vals=sorted(boot[m])
        if vals:
            summary[m]["cluster_bootstrap_95_ci"]=[vals[int(.025*(len(vals)-1))],vals[int(.975*(len(vals)-1))]]
    return {"schema":"longpan_v21_paired_comparison_v1","status":"paired_artifact_comparison",
            "n_fixtures":len(pairs),"n_clusters":len(clusters),"delta_sign":"baseline_minus_challenger; positive favors challenger",
            "bootstrap_replicates":bootstrap,"metrics":summary,
            "promotion_decision":"NOT_AUTOMATIC; require timestamp provenance, league-season review, matrix/coverage audit and pre-registered gates",
            "paired_rows":pairs}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--baseline",required=True); ap.add_argument("--challenger",required=True)
    ap.add_argument("--out",required=True); ap.add_argument("--bootstrap",type=int,default=5000)
    args=ap.parse_args()
    report=compare(load_forecasts(args.baseline),load_forecasts(args.challenger),args.bootstrap)
    Path(args.out).write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"status":report["status"],"fixtures":report["n_fixtures"],"clusters":report["n_clusters"],"metrics":report["metrics"]},indent=2))
if __name__=="__main__": main()
