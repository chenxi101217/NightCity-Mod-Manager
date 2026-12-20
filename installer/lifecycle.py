"""Bounded extraction of callback state from SDK registrations and x64 evidence.

Only the control flow around opaque operations is represented. These facts
cannot authorize a plugin or stand in for the operations themselves.
"""
from collections import defaultdict, deque
import re

from native_evidence import STATES, PHASES

DIRECT = re.compile(r"call 0x([0-9a-f]+)$")
GLOBAL = re.compile(r"\[rip [+-] 0x[0-9a-f]+\]")
COMMENT = re.compile(r" # 0x([0-9a-f]+)$")


def slot(image, line, size):
    ref = COMMENT.search(line)
    if not ref or not GLOBAL.search(line):
        return None
    key = int(ref[1],16)-image.base
    if key%size or sum(lo<=key and key+size<=hi for lo,hi in image.mutable_regions)!=1:
        return None
    return key


def control(image, rows):
    """Find instructions reached on every normal return path, rejecting unknown edges."""
    pcs=list(rows)
    if not pcs or len(pcs)>1024:
        return None
    seen={}
    pending=deque([(pcs[0],frozenset())])
    exits={}
    following=dict(zip(pcs,pcs[1:]))
    budget=len(pcs)*24
    while pending:
        budget-=1
        pc,visited=pending.popleft()
        if budget<0 or pc not in rows:
            return None
        before=seen.get(pc)
        common=visited if before is None else before & visited
        if before==common:
            continue
        seen[pc]=common
        path=common|{pc}
        line=rows[pc]
        op=line.split()[0]
        if op=="ret":
            exits[pc]=path
            continue
        if op in ("int3","ud2"):
            continue
        if op.startswith(("loop","iret","sys","xbegin")) or "<unknown>" in line:
            return None
        if op.startswith("j"):
            branch=re.fullmatch(r"j\w+ 0x([a-f0-9]+)",line)
            if not branch:
                return None
            pending.append((int(branch[1],16)-image.base,path))
        if op!="jmp":
            pending.append((following.get(pc),path))
    return frozenset.intersection(*exits.values()) if exits else None


def counter(image, rows, common):
    """Match load, compare, skip, direct call and increment of the very same dword."""
    # Never assign one call per event to a block reachable through a back edge.
    if any(m and int(m[1],16)-image.base<=pc for pc,line in rows.items()
           if (m:=re.fullmatch(r"j\w+ 0x([a-f0-9]+)",line))):
        return
    ordered=list(rows.items())
    for pos in range(len(ordered)-5):
        chunk=ordered[pos:pos+6]
        (pc,load),(cmp_pc,compare),(branch_pc,branch),(call_pc,call),(inc_pc,inc),(end,_)=chunk
        read=re.fullmatch(r"mov (e[a-z]{2}|r(?:[89]|1[0-5])d), dword ptr \[rip [^]]+\] # 0x[0-9a-f]+",load)
        if not read or not {pc,cmp_pc,branch_pc,end} <= common:
            continue
        limit=re.fullmatch(r"cmp "+read[1]+r", (0x[0-9a-f]+)",compare)
        jump=re.fullmatch(r"(?:jge|jae) 0x([0-9a-f]+)",branch)
        invoke=DIRECT.fullmatch(call)
        address=slot(image,load,4)
        if (not limit or not jump or int(jump[1],16)-image.base!=end or not invoke or
                address is None or not inc.startswith("inc dword ptr [rip ") or slot(image,inc,4)!=address):
            continue
        maximum=int(limit[1],16)
        if not 0<maximum<=4096:
            continue
        # Do not claim a bounded effect if an alternate edge can bypass the guard.
        if any(m and pc<int(m[1],16)-image.base<end for m in
               (re.fullmatch(r"j\w+ 0x([a-f0-9]+)",s) for s in rows.values())):
            continue
        if any(slot(image,v,4)==address for k,v in ordered if k not in (pc,inc_pc)):
            continue
        target=image.follow(int(invoke[1],16)-image.base)
        yield dict(address=address,limit=maximum,operation=target,
                   sites=[hex(k) for k,_ in chunk[:5]])


def grouped(events):
    groups={}
    for i,e in enumerate(events):
        key=e["call"]
        state=STATES.index(e["state"])
        phase=PHASES.index(e["event"])
        entry=groups.setdefault(key,{"stage":state,"callbacks":[-1,-1,-1]})
        if entry["stage"]!=state or entry["callbacks"][phase]!=-1:
            raise ValueError("Conflicting registration evidence")
        entry["callbacks"][phase]=i
    return list(groups.values())


def recover(image, events):
    if not 2<=len(events)<=8:
        return None
    groups=grouped(events)
    writes=defaultdict(list)
    invokes=defaultdict(list)
    guards=[]
    returns=[]
    for index,e in enumerate(events):
        body=image.function(int(e["target"],16))
        common=control(image,body)
        if not common:
            return None
        ends=[pc for pc in common if body[pc]=="ret"]
        # For updates, the ABI consumes the return value. Require a fixed result
        # in the common epilogue, with no later writes to the result register.
        outcome=None
        if len(ends)==1:
            for pc in reversed(sorted(k for k in body if k<ends[0])):
                if pc not in common:
                    break
                line=body[pc]
                if line in ("xor al, al","xor eax, eax","mov al, 0x0"):
                    outcome=False
                    break
                if line in ("mov al, 0x1","mov eax, 0x1"):
                    outcome=True
                    break
                if not re.fullmatch(r"(?:add rsp, 0x[0-9a-f]+|pop r(?:bx|bp|si|di|1[2-5])|nop)",line):
                    break
        if e["event"]=="OnUpdate" and outcome is None:
            return None
        returns.append(outcome)
        for pc in sorted(common):
            line=body[pc]
            store=re.fullmatch(r"mov (byte|dword) ptr \[rip [^]]+\], (0x[01]) # 0x[0-9a-f]+",line)
            if store:
                width=1 if store[1]=="byte" else 4
                addr=slot(image,line,width)
                if addr is not None:
                    writes[(addr,width)].append((index,int(store[2],16),pc))
            if m:=DIRECT.fullmatch(line):
                invokes[image.follow(int(m[1],16)-image.base)].append((index,pc))
        for g in counter(image,body,common):
            guards.append((index,g))
    counters=[]
    for index,g in guards:
        # Multiple guards on one storage location have coupled semantics.
        if sum(other["address"]==g["address"] for _,other in guards)!=1:
            continue
        resets=writes[(g["address"],4)]
        if len(resets)!=1:
            continue
        init,value,site=resets[0]
        if init==index or value or events[init]["state"]!=events[index]["state"]:
            continue
        same=[i for i,pc in invokes[g["operation"]] if i==init and pc<site]
        if len(same)!=1:
            continue
        counters.append({"reset":init,"step":index,"limit":g["limit"],
                         "slot":hex(g["address"]),"operation":hex(g["operation"]),
                         "reset_site":hex(site),"sites":g["sites"]})
    flags=[]
    for (addr,size),changes in sorted(writes.items()):
        if size!=1 or {v for _,v,_ in changes}!={0,1} or len({i for i,_,_ in changes})!=len(changes):
            continue
        states=[-1]*len(events)
        for i,v,_ in changes:
            states[i]=v
        flags.append({"slot":hex(addr),"values":states})
    if not counters or len(counters)>4 or len(flags)>8:
        return None
    return {"registrations":groups,"returns":returns,"flags":flags,"counters":counters,
            "scope":"partial-control-flow","complete":False}


def numeric(n,low,high):
    if type(n) is not int or not low<=n<=high:
        raise ValueError("Invalid callback parameter")
    return str(n)


def render(plan):
    """Only validated integer fields reach the executable control-flow probe."""
    if plan["complete"] is not False or plan["scope"]!="partial-control-flow":
        raise ValueError("Only partial traces are supported")
    n=len(plan["returns"])
    numeric(n,2,8)
    groups=plan["registrations"]
    flags=plan["flags"]
    counters=plan["counters"]
    numeric(len(groups),1,n)
    numeric(len(flags),0,8)
    numeric(len(counters),1,4)
    rows=[]
    ids=[]
    for group in groups:
        stage=numeric(group["stage"],0,len(STATES)-1)
        slots=group["callbacks"]
        if len(slots)!=3 or slots==[-1,-1,-1]:
            raise ValueError("Invalid callback group")
        indices=",".join(numeric(v,-1,n-1) for v in slots)
        ids.extend(x for x in slots if x>=0)
        rows.append("nc::Registration{"+stage+",{"+indices+"}}")
    if sorted(ids)!=list(range(n)):
        raise ValueError("Incomplete registration table")
    ops=[]
    for c in counters:
        if c["reset"]==c["step"]:
            raise ValueError("Aliased events")
        ops.append("Counter{"+",".join([numeric(c["reset"],0,n-1),numeric(c["step"],0,n-1),
                                      numeric(c["limit"],1,4096)])+"}")
    moves=[]
    for flag in flags:
        if len(flag["values"])!=n:
            raise ValueError("Missing transition")
        moves.append("Flag{{"+",".join(numeric(v,-1,1) for v in flag["values"])+"}}")
    if any(type(v) is not bool and v is not None for v in plan["returns"]):
        raise ValueError("Invalid return")
    for row in groups:
        update=row["callbacks"][1]
        if update>=0 and plan["returns"][update] is None:
            raise ValueError("Missing update return")
    results=",".join("true" if x is not False else "false" for x in plan["returns"])
    return "\n".join([
        "constexpr size_t count="+str(n)+";",
        "constexpr std::array registrations={"+",".join(rows)+"};",
        "std::array counters={"+",".join(ops)+"};",
        "std::array<Flag<count>,"+str(len(flags))+"> flags={"+",".join(
            move.replace("Flag{","Flag<count>{") for move in moves)+"};",
        "constexpr std::array<bool,count> results={"+results+"};",
        "constexpr std::array<nc::Callback,count> callbacks={"+
        ",".join("notify<"+str(k)+">" for k in range(n))+"};",""])


def write_probe(plan,folder):
    from pathlib import Path
    from shutil import copyfile
    source=render(plan)
    folder.mkdir(exist_ok=False)
    runtime=Path(__file__).parent/"behavior_runtime"
    for name in ("Registration.hpp","StateProbe.cpp"):
        copyfile(runtime/name,folder/name)
    (folder/"Events.inc").write_text(source)
