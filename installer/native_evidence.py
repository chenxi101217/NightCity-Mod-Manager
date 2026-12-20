"""Read-only Windows RED4ext evidence. Treat all recovered facts as hypotheses.

This developer backend consumes only bytes and the public SDK layout. No DLL is
loaded. All addresses in the emitted evidence are image-relative.
"""
from bisect import bisect_right
from collections import deque
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import dll_recovery

LLVM = Path("/opt/homebrew/opt/llvm@21/bin")
STATES = ("BaseInitialization", "Initialization", "Running", "Shutdown")
PHASES = ("OnEnter", "OnUpdate", "OnExit")


def tool(data, program, *args):
    # LLVM gets stdin, never a path from the supplied archive.
    with tempfile.TemporaryFile() as stream:
        result = subprocess.run([LLVM/program, *args, "-"], input=data, stdout=stream,
                                stderr=subprocess.PIPE, timeout=12, env={"PATH":"/usr/bin:/bin"})
        if result.returncode or stream.tell() > 2**21:
            raise ValueError("LLVM could not produce bounded PE evidence")
        stream.seek(0)
        return stream.read().decode("utf-8", errors="replace")


class Image:
    def __init__(self, data):
        if len(data)>dll_recovery.LIMIT:
            raise ValueError("Oversize image")
        self.data = data
        self.exports = dict(dll_recovery.exports(data))
        if not {"Main", "Supports", "Query"} <= self.exports.keys():
            raise ValueError("Missing named RED4ext exports")
        opt = struct.unpack_from("<I",data,60)[0]+24
        self.base = struct.unpack_from("<Q",data,opt+24)[0]
        count = struct.unpack_from("<H",data,opt-18)[0]
        size = struct.unpack_from("<H",data,opt-4)[0]
        if size < 144 or struct.unpack_from("<I",data,opt+108)[0]<4:
            raise ValueError("Missing Windows exception directory")
        self.sections = []
        self.mutable_regions = []
        for i in range(count):
            p = opt+size+40*i+8
            virtual, address, raw, offset, attr = struct.unpack_from("<IIII12xI",data,p)
            self.sections.append((address, min(virtual or raw,raw), offset, attr))
            # Static counters can live in the zero-filled tail beyond SizeOfRawData.
            if attr & 0xE0000000 == 0xC0000000 and 0 < virtual <= 64 << 20 and address + virtual <= 2**32:
                self.mutable_regions.append((address,address+virtual))
        directory, length = struct.unpack_from("<II",data,opt+136)
        if not 0 < length <= 12*100000 or length%12:
            raise ValueError("Invalid exception table")
        self.runtime = {a:(b,u) for a,b,u in struct.iter_unpack("<III",self.read(directory,length)) if a < b}
        listing = tool(data,"llvm-readobj","--coff-imports","--coff-exports")
        self.imports = {}
        for block in re.findall(r"Import \{([^{}]+)\}", listing):
            name = re.search(r"Name: ([\w.\-]+)",block)
            if name:
                self.imports[name[1]] = re.findall(r"Symbol: ([^\s]+)",block)[:1024]
        self.entries = {}
        for name, address in re.findall(r"Name: ([\w@?$.-]+)\n  RVA: 0x([0-9A-Fa-f]+)",listing):
            if name in self.exports:
                self.entries[name] = self.follow(int(address,16))

    def read(self,rva,n,code=False):
        for start, length, offset, attr in self.sections:
            if 0 <= rva-start <= length-n and (not code or attr & 0xA0000000 == 0x20000000):
                i = offset+rva-start
                return self.data[i:i+n]
        raise ValueError("RVA lacks file-backed section")

    def follow(self, rva):
        for _ in range(4):
            if self.read(rva,1,True) != b"\xe9":
                return rva
            rva += 5 + int.from_bytes(self.read(rva+1,4,True),"little",signed=True)
        raise ValueError("Ambiguous jump chain")

    def function(self, start):
        end = self.runtime.get(start,(0,0))[0]
        # Contiguous fragments can point to their parent's UNWIND_INFO. Do not
        # merge neighboring, unrelated functions just because addresses touch.
        for _ in range(32):
            if end not in self.runtime:
                break
            stop, unwind = self.runtime[end]
            header = self.read(unwind,4)
            if not header[0] & 32:
                break
            parent = unwind + 4 + 2*((header[2]+1)&~1)
            owner, limit, table = struct.unpack("<III",self.read(parent,12))
            if owner < start or owner >= end or self.runtime.get(owner) != (limit,table):
                break
            end = stop
        if not start<end<=start+32768:
            raise ValueError("Function bounds unavailable")
        self.read(start,end-start,True)
        output = tool(self.data,"llvm-objdump","-d","--no-show-raw-insn","--x86-asm-syntax=intel",
                      "--start-address="+hex(self.base+start),"--stop-address="+hex(self.base+end))
        rows = {}
        for addr, text in re.findall(r"(?m)^([0-9a-f]+):[ \t]+(.+)$",output):
            rva = int(addr,16)-self.base
            if start <= rva < end:
                rows[rva] = " ".join(text.split()).split(" <")[0]
        if start not in rows:
            raise ValueError("Invalid instruction range")
        return rows

    def literals(self, rows):
        found = {}
        for pc,line in rows.items():
            match = re.search(r"# 0x([a-f0-9]+)",line)
            if not match:
                continue
            address = int(match[1],16)-self.base
            try:
                raw = self.read(address,192)
            except ValueError:
                continue
            lit = raw.split(b"\0",1)[0]
            if 3<=len(lit)<192 and lit.isascii() and lit.decode().isprintable():
                found[hex(pc)] = lit.decode()
        return found


def canonical(register):
    return {"eax":"rax","ebx":"rbx","edx":"rdx","ecx":"rcx","esi":"rsi","edi":"rdi",
            "dl":"rdx","ebp":"rbp","esp":"rsp"}.get(register,re.sub(r"^(r\d+)d$",r"\1",register))


def location(operand, state):
    p = re.fullmatch(r"(?:\w+ ptr )?\[(\w+)(?: ([+-]) (0x[\da-f]+|\d+))?\]", operand)
    if p and (base:=state.get(canonical(p[1]))) and base[0] in ("stack","sdk","states"):
        return (base[0],base[1]+(-1 if p[2]=="-" else 1)*int(p[3] or "0",0))
    return None


def transfer(line, before, image):
    state = dict(before)
    op, _, rest = line.partition(" ")
    args = rest.split(" #")[0].split(", ")
    dst = canonical(args[0])
    src = args[1] if len(args)>1 else ""
    address = location(args[0],before)
    def store(key, value):
        if value is None:
            state.pop(key,None)
        else:
            state[key] = value
    if op == "push":
        if "rsp" in state:
            state["rsp"] = ("stack",state["rsp"][1]-8)
    elif op in ("sub","add") and dst=="rsp" and re.fullmatch("0x[0-9a-f]+|[0-9]+",src):
        if dst in state:
            state[dst] = ("stack",state[dst][1]+(-1 if op=="sub" else 1)*int(src,0))
    elif op=="lea":
        ref = re.search(r"# 0x([0-9a-f]+)",line)
        store(dst,("image",int(ref[1],16)-image.base) if ref else location(src,before))
    elif op=="mov":
        value = before.get(canonical(src))
        origin = location(src,before)
        if origin == ("sdk",24):
            value = ("states",0)
        elif origin == ("states",0):
            value = ("add",0)
        elif origin:
            value = before.get(origin)
        elif re.fullmatch("0x[0-9a-f]+|[0-9]+",src):
            value = ("int",int(src,0))
        store(address or dst,value)
    elif op=="xor" and args[0]==src:
        store(dst,("int",0))
    elif op=="call":
        for key in ("rax","rcx","rdx","r8","r9","r10","r11"):
            state.pop(key,None)
    elif not op.startswith("j") and op not in ("test","cmp","nop","ret"):
        store(address or dst,None)
        if address and args[0].startswith("xmmword"):
            store((address[0],address[1]+8),None)
    return state


def registration(image):
    """Join forward paths on equal facts only. Never use names or target-specific offsets."""
    start = image.entries["Main"]
    rows = image.function(start)
    next_pc = dict(zip(rows,list(rows)[1:]))
    incoming = {start:{"rcx":("handle",0),"rdx":("reason",0),"r8":("sdk",0),"rsp":("stack",0)}}
    queue = deque([start])
    steps = 0
    while queue:
        pc = queue.popleft()
        steps += 1
        if steps>16*len(rows):
            raise ValueError("Control flow limit")
        line = rows[pc]
        after = transfer(line,incoming[pc],image)
        op = line.partition(" ")[0]
        succ = [] if op in ("jmp","ret","int3","ud2") else [next_pc.get(pc)]
        if match:=re.match(r"j\w+ 0x([0-9a-f]+)",line):
            succ.append(int(match[1],16)-image.base)
        for target in succ:
            if target not in rows:
                continue
            old = incoming.get(target)
            merged = after if old is None else {k:v for k,v in old.items() if after.get(k)==v}
            if merged != old:
                incoming[target] = merged
                queue.append(target)
    registrations = []
    for pc, state in incoming.items():
        op,_,arg = rows[pc].partition(" ")
        if op!="call" or state.get(arg)!=("add",0) or state.get("rcx")!=("handle",0):
            continue
        phase, frame = state.get("rdx"),state.get("r8")
        if not phase or phase[0]!="int" or phase[1]>=len(STATES) or not frame or frame[0]!="stack":
            continue
        pointers = [state.get(("stack",frame[1]+8*i)) for i in range(3)]
        if any(not p or (p != ("int",0) and p[0]!="image") for p in pointers):
            continue
        for kind,p in zip(PHASES,pointers):
            if p[0]=="image":
                target = image.follow(p[1])
                registrations.append({"call":hex(pc),"state":STATES[phase[1]],"event":kind,
                                      "target":hex(target),"strings":image.literals(image.function(target))})
    return registrations, image.literals(rows)


def callee_literals(image, addr):
    result = {}
    visited = set()
    for pc,line in image.function(addr).items():
        call = re.fullmatch(r"call 0x([a-f0-9]+)",line)
        if not call:
            continue
        try:
            target = image.follow(int(call[1],16)-image.base)
            if target in visited or target not in image.runtime:
                continue
            if len(visited)>=48:
                break
            visited.add(target)
            values = list(dict.fromkeys(image.literals(image.function(target)).values()))
            if values:
                result[hex(target)] = values[:32]
        except ValueError:
            continue
    return result


def initializer_tokens(image, rows):
    # MSVC emits small ASCII strings as either several RIP-relative loads or
    # little-endian immediates. Exclude suffix loads in the middle of literals.
    strings = image.literals(rows)
    result = []
    for pc, op in rows.items():
        token = strings.get(hex(pc))
        if token:
            address = int(op.split("# 0x")[1],16)-image.base
            try:
                if image.read(address-1,1) != b"\0":
                    continue
            except ValueError:
                continue
        elif imm:=re.fullmatch(r"mov(?:abs)? .+, 0x([0-9a-f]{8}|[0-9a-f]{16})",op):
            token = bytes.fromhex(imm[1])[::-1].rstrip(b"\0").decode("ascii","replace")
        if token and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{2,47}",token):
            result.append(token)
    return list(dict.fromkeys(result))


def shared_constants(image, callees):
    # Find globals passed to a common helper and initialized by a separate
    # function. Confirm every potential xref using LLVM's decoded instruction.
    targets = {}
    for key, strings in callees.items():
        if len(strings)<2:
            continue
        for line in image.function(int(key,16)).values():
            m = re.match(r"lea \w+, \[rip [^\]]+\] # 0x([0-9a-f]+)",line)
            if m:
                target = int(m[1],16)-image.base
                if any(a<=target<a+n and flags & 0x80000000 for a,n,_,flags in image.sections):
                    targets.setdefault(target, set()).add(key)
    output = {}
    starts = sorted(image.runtime)
    visited = set()
    for start,length,offset,flags in image.sections:
        if not flags & 0x20000000:
            continue
        for m in re.finditer(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]",image.data[offset:offset+length]):
            pc = start+m.start()
            if pc+7>start+length:
                continue
            addr = pc+7+int.from_bytes(image.read(pc+3,4),"little",signed=True)
            if addr not in targets:
                continue
            idx = bisect_right(starts,pc)-1
            if idx<0 or pc>=image.runtime[starts[idx]][0] or hex(starts[idx]) in callees:
                continue
            if (addr,pc) in visited or len(visited)>=48:
                continue
            visited.add((addr,pc))
            try:
                rows = image.function(starts[idx])
                if not rows.get(pc,"").startswith("lea "):
                    continue
                tokens = initializer_tokens(image,rows)
                if 2<=len(tokens)<=64:
                    output[hex(addr)] = {"initializer":hex(starts[idx]),"referenced_by":sorted(targets[addr]),
                                         "strings":tokens}
            except ValueError:
                continue
    return output


def export_hints(image):
    result = {}
    for name,addr in image.entries.items():
        if name in ("Main","Query","Supports") or addr not in image.runtime:
            continue
        if len(result)>=8:
            break
        lines = image.function(addr)
        wide = []
        for line in lines.values():
            if match:=re.search(r"# 0x([0-9a-f]+)",line):
                try:
                    word = image.read(int(match[1],16)-image.base,160).decode("utf-16le",errors="replace").split("\0",1)[0]
                except ValueError:
                    continue
                if 4<=len(word)<80 and word.isascii() and word.isprintable():
                    wide.append(word)
        result[name] = {"literals":list(image.literals(lines).values())[:10],"wide_literals":wide[:10],
                        "entry":list(lines.values())[:44]}
    return result


def direct_calls(image, rows):
    calls = []
    for pc, line in rows.items():
        if call:=re.fullmatch(r"call 0x([a-f0-9]+)",line):
            try:
                calls.append((pc,image.follow(int(call[1],16)-image.base)))
            except ValueError:
                pass
    return calls


def unlink_evidence(rows):
    """Look for reciprocal sibling writes followed by clearing both links.

    No library-specific struct offsets, symbol identity or executable addresses.
    This is evidence for a candidate transformation, never an acceptance check.
    """
    loaded = {}
    reciprocal = set()
    zero = set()
    cleared = set()
    for line in rows.values():
        if line=="ret":
            break
        if m:=re.fullmatch(r"mov (\w+), qword ptr \[rcx \+ (0x[0-9a-f]+)\]",line):
            loaded[m[1]] = m[2]
        if m:=re.fullmatch(r"xor (\w+), (\w+)",line):
            if m[1]==m[2]:
                zero.add(canonical(m[1]))
        if m:=re.fullmatch(r"mov qword ptr \[(\w+) \+ (0x[0-9a-f]+)\], (\w+)",line):
            a,slot,b = m.groups()
            if a=="rcx" and b in zero:
                cleared.add(slot)
            if a in loaded and b in loaded and loaded[b]==slot and loaded[a]!=slot:
                reciprocal.add((loaded[a],slot))
    return any((y,x) in reciprocal and {x,y} <= cleared for x,y in reciprocal)


def mutation_evidence(image, worker):
    calls = direct_calls(image,image.function(worker))
    # A repeated insert operation straddling a shorter helper which detaches a
    # linked node is a possible replace path. Keep all call locations auditable.
    attempts = 0
    for i,(pc,fn) in enumerate(calls):
        if not (0 < image.runtime.get(fn,(0,))[0]-fn <= 192):
            continue
        before = {target for _,target in calls[max(0,i-12):i]}
        after = [(site,target) for site,target in calls[i+1:i+5] if target in before]
        # Require the same accessor immediately before and after the mutation.
        if i==0 or i+1>=len(calls) or calls[i-1][1]!=calls[i+1][1] or len(after)<2:
            continue
        for _,child in direct_calls(image,image.function(fn)):
            attempts+=1
            if attempts>24:
                return None
            span = min(192, next((a-child for a in sorted(image.runtime) if a>child),192))
            if span<24:
                continue
            code = tool(image.data,"llvm-objdump","-d","--no-show-raw-insn","--x86-asm-syntax=intel",
                        "--start-address="+hex(image.base+child),"--stop-address="+hex(image.base+child+span))
            rows = {a:" ".join(b.split()).split(" <")[0]
                    for a,b in re.findall(r"(?m)^([0-9a-f]+):[ \t]+(.+)$",code)}
            if unlink_evidence(rows):
                return {"worker":hex(worker),"parent_call":hex(pc),"unlink":hex(child),
                        "subsequent_repeated_calls":[hex(site) for site,_ in after]}
    return None


def ordering_evidence(image,event):
    logs = event["strings"]
    markers = [int(k,16) for k,v in logs.items() if "dynamic" in v.casefold()]
    extensions = [int(k,16) for k,v in logs.items() if re.fullmatch(r"\.[A-Za-z0-9]+",v)]
    if len(markers)!=1 or len(extensions)!=1:
        return None
    calls = direct_calls(image,image.function(int(event["target"],16)))
    workers = {int(c,16) for group in event["constant_groups"].values() for c in group["referenced_by"]}
    candidates = []
    earlier, later = sorted((extensions[0], markers[0]))
    for worker in sorted(workers):
        sites = sorted(pc for pc, addr in calls if addr == worker)
        if len(sites) == 2 and earlier < sites[0] < later < sites[1]:
            candidates.append({"worker": hex(worker), "extension": hex(extensions[0]),
                               "calls": list(map(hex, sites)), "dynamic_marker": hex(markers[0]),
                               "first": "directory" if earlier == extensions[0] else "dynamic"})
    return candidates[0] if len(candidates) == 1 else None


def collect(blob):
    img = Image(blob)
    calls, logs = registration(img)
    main_helpers = callee_literals(img,img.entries["Main"])
    if len(calls)>8:
        raise ValueError("Too many callback targets for this evaluation")
    for event in calls:
        helpers = callee_literals(img,int(event["target"],16))
        event["helpers"] = helpers
        event["constant_groups"] = shared_constants(img, helpers)
        event["ordering"] = ordering_evidence(img,event)
        if event["ordering"]:
            event["mutation"] = mutation_evidence(img,int(event["ordering"]["worker"],16))
    lifecycle = None
    if len(calls)>1:
        from lifecycle import recover
        lifecycle = recover(img,calls)
    return {"lifecycle":lifecycle, "additional_exports":export_hints(img), "load_helpers":main_helpers, "sha256":sha256(blob).hexdigest(),"exports":sorted(img.exports),"imports":img.imports,
            "registration_candidates":calls,"main_literals":logs,"path_hints":dll_recovery.references(blob)}
