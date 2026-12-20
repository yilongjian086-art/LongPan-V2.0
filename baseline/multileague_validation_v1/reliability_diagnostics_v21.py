"""Reliability diagnostics for frozen LongPan H/D/A forecasts."""
from __future__ import annotations
import math
from typing import Any, Iterable
CLASSES=("H","D","A")
class ReliabilityError(ValueError): pass
def _validate(row: Any):
    if not isinstance(row,dict): raise ReliabilityError("each forecast must be an object")
    p=row.get("probabilities"); y=row.get("actual_class")
    if not isinstance(p,(list,tuple)) or len(p)!=3: raise ReliabilityError("probabilities must contain H/D/A values")
    vals=[]
    for x in p:
        if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 or x>1:
            raise ReliabilityError("probabilities must be finite values in [0, 1]")
        vals.append(float(x))
    if not math.isclose(sum(vals),1,rel_tol=0,abs_tol=1e-8): raise ReliabilityError("probabilities must sum to 1.0")
    if isinstance(y,bool) or y not in (0,1,2): raise ReliabilityError("actual_class must be 0=H, 1=D, 2=A")
    return vals,y
def reliability_report(records: Iterable[dict[str,Any]], bins:int=10)->dict[str,Any]:
    if isinstance(bins,bool) or not isinstance(bins,int) or not 2<=bins<=100: raise ReliabilityError("bins must be an integer between 2 and 100")
    rows=[_validate(x) for x in records]
    if not rows: raise ReliabilityError("at least one forecast is required")
    n=len(rows); class_bins={}; ece={}
    for c,name in enumerate(CLASSES):
        summary=[]; gap=0.0
        for b in range(bins):
            lo,hi=b/bins,(b+1)/bins
            group=[(p[c],float(y==c)) for p,y in rows if p[c]>=lo and (p[c]<hi or (b==bins-1 and p[c]<=hi))]
            count=len(group); mp=sum(x[0] for x in group)/count if count else None
            freq=sum(x[1] for x in group)/count if count else None
            if count: gap+=count/n*abs(mp-freq)
            summary.append({"bin":b,"lower":lo,"upper":hi,"count":count,"mean_probability":mp,"observed_frequency":freq})
        class_bins[name]=summary; ece[name]=gap
    top=[]; top_ece=0.0
    for b in range(bins):
        lo,hi=b/bins,(b+1)/bins; group=[]
        for p,y in rows:
            pred=max(range(3),key=lambda i:p[i]); conf=p[pred]
            if conf>=lo and (conf<hi or (b==bins-1 and conf<=hi)): group.append((conf,float(pred==y)))
        count=len(group); conf=sum(x[0] for x in group)/count if count else None
        acc=sum(x[1] for x in group)/count if count else None
        if count: top_ece+=count/n*abs(conf-acc)
        top.append({"bin":b,"lower":lo,"upper":hi,"count":count,"mean_confidence":conf,"accuracy":acc})
    return {"n":n,"bin_count":bins,"classwise_ece":ece,"top_label_ece":top_ece,
            "classwise_bins":class_bins,"top_label_bins":top,
            "notes":["ECE depends on bin count; report binning convention.","Diagnostic only; does not calibrate probabilities.","Use frozen OOS forecasts; never tune on final test set."]}
