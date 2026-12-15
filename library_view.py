"""Bounded view-only columns. Sorting never modifies the package list."""
COLUMNS={"#0":(76,90,76),"name":(150,700,280),"type":(80,240,100),"files":(65,125,70),"source":(85,240,105),"update":(110,320,145)}
LABELS={"#0":"On/Off","name":"Name","type":"Type","files":"Files","source":"Source","update":"Status"}
def bounded(key,value):
    lo,hi,default=COLUMNS[key]
    try:return max(lo,min(hi,int(value)))
    except (ValueError,TypeError,OverflowError):return default
def widths(raw=None):
    raw=raw if isinstance(raw,dict) else {}
    return {k:bounded(k,raw.get(k,v[2])) for k,v in COLUMNS.items()}
def ordered_ids(tree,key,ascending):
    if key not in COLUMNS or key=="#0":return list(tree.get_children())
    def value(i):
        v=tree.set(i,key)
        if key=="files":
            try:return int(v)
            except ValueError:return 0
        return str(v).casefold()
    return sorted(tree.get_children(),key=value,reverse=not ascending)

def fit_widths(raw,total,preferred=None):
    """Allocate the viewport; no column is pushed offscreen by another."""
    result=widths(raw)
    total=max(sum(x[0] for x in COLUMNS.values()),int(total))
    if preferred in result:
        others=[k for k in result if k!=preferred]
        result[preferred]=min(result[preferred],total-sum(COLUMNS[k][0] for k in others))
    else:others=list(result)
    # Keep the requested column fixed first; adjust flexible neighbours.
    order=[k for k in ("name","update","source","type","files","#0") if k in others]
    delta=total-sum(result.values())
    for k in order:
        old=result[k];result[k]=bounded(k,old+delta);delta-=result[k]-old
        if not delta:break
    if delta and preferred in result:
        old=result[preferred];result[preferred]=bounded(preferred,old+delta);delta-=result[preferred]-old
    # Extremely wide windows may exceed all preferred maxima. Name fills surplus.
    if delta>0:result["name"]+=delta
    return result
