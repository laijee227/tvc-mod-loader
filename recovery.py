"""Journal-backed recovery. No rollback deletes unrecognised live files."""
import json, shutil
from pathlib import Path

def manifest(path, tree):
    return {k:h for k,(_,_,h) in tree(path).items()}

def recover(manager, stage, tree, check_link):
    check_link(stage)
    for p in stage.rglob("*"):
        check_link(p)
    j=stage/"journal.json"
    if not j.is_file():
        raise ValueError("Unjournaled staging directory; inspect manually: "+str(stage))
    info=json.loads(j.read_text(encoding="utf-8"))
    if info.get("schema")!=1 or info.get("game")!=str(manager.game):
        raise ValueError("Unrecognised recovery journal: "+str(stage))
    prior,new=info["prior"],info["new"]
    current=manager.state["deployed"]
    if current==new:
        for k,target in manager.targets.items():
            check_link(target.parent)
            if manifest(target,tree)!=new[k]:
                raise ValueError("Committed deployment changed; recovery blocked: "+str(target))
        shutil.rmtree(stage)
        return "Finalised committed deployment"
    if current!=prior:
        raise ValueError("Deployment state does not match journal: "+str(stage))
    actions=[]
    for k,target in manager.targets.items():
        check_link(target.parent)
        actual=manifest(target,tree)
        expected=prior.get(k,{})
        old=stage/"old"/k
        if old.exists():
            if manifest(old,tree)!=expected or actual not in ({},new[k]):
                raise ValueError("Unknown files during rollback: "+str(target))
            actions.append((target,old))
        elif actual==expected:
            # Original still in place or already restored.
            continue
        elif not expected and actual==new[k]:
            actions.append((target,None))
        else:
            raise ValueError("Missing original or changed files: "+str(target))
    for target,old in actions:
        if target.exists():
            shutil.rmtree(target)
        if old is not None:
            target.parent.mkdir(parents=True,exist_ok=True)
            old.rename(target)
    shutil.rmtree(stage)
    return "Rolled back interrupted deployment"
