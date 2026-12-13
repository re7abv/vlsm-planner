#!/usr/bin/env python3
"""Smart VLSM Planner — VLSM planning, full problems/self-test, subnetting
trainer, IP analyzer, and a network topology drawn from the current plan.
Python standard library only."""
import csv, ipaddress, math, os, random, tkinter as tk
from tkinter import ttk, filedialog, messagebox

# ---------- core logic (tested independently of the GUI) ----------
def allocate_vlsm(base_cidr, requirements):
    """requirements: list of (name, hosts). Largest-first VLSM allocation.
    Returns list of dicts. Raises ValueError if it does not fit."""
    base = ipaddress.ip_network(base_cidr, strict=False)
    if base.version != 4:
        raise ValueError("IPv4 only")
    reqs = sorted(requirements, key=lambda r: -r[1])
    cursor = int(base.network_address); end = int(base.broadcast_address)
    out = []
    for name, hosts in reqs:
        if hosts < 1: raise ValueError(f"{name}: hosts must be >= 1")
        size = 1
        while size < hosts + 2: size *= 2
        prefix = 32 - int(math.log2(size))
        # align cursor to block boundary
        if cursor % size: cursor += size - (cursor % size)
        if cursor + size - 1 > end:
            raise ValueError(f"Not enough space for {name} ({hosts} hosts) in {base}")
        net = ipaddress.ip_network((cursor, prefix))
        out.append(dict(name=name, hosts=hosts, network=str(net.network_address),
            prefix=prefix, mask=str(net.netmask), size=size,
            usable=size-2, first=str(net.network_address+1),
            last=str(net.broadcast_address-1), broadcast=str(net.broadcast_address),
            wasted=(size-2)-hosts))
        cursor += size
    return out

def analyze_ip(text, mask_text=None):
    """Manual check: accept an IP and/or a mask/prefix typed by the user.

    Forms: "255.255.255.192", "/26", "192.168.10.77/26",
    "192.168.10.77/255.255.255.192", "192.168.10.77 255.255.255.192",
    or separate ip / mask_text arguments. IP is optional: with a mask
    alone, network/range come back as "-".
    """
    text = (text or "").strip()
    mask_text = (mask_text or "").strip()
    ip = None; prefix = None
    parts = text.replace(",", " ").split()
    if len(parts) == 2 and not mask_text:
        text, mask_text = parts
    elif len(parts) > 1:
        raise ValueError("Enter an IP and a mask, e.g. 192.168.10.77 and 255.255.255.192")
    if "/" in text:
        addr, _, suffix = text.partition("/")
        if addr:
            ip = ipaddress.ip_address(addr)
        if not mask_text:
            mask_text = suffix
    elif text:
        # A lone dotted value with a mask field filled is the IP; a lone
        # value that is a valid netmask and no mask field is the mask.
        if mask_text:
            ip = ipaddress.ip_address(text)
        else:
            try:
                ipaddress.ip_network(("0.0.0.0", text))
                mask_text = text
            except ValueError:
                ip = ipaddress.ip_address(text)
    if mask_text:
        m = mask_text.lstrip("/")
        if m.isdigit():
            prefix = int(m)
            if not 0 <= prefix <= 32:
                raise ValueError("Prefix must be between 0 and 32")
        else:
            try:
                prefix = ipaddress.ip_network(("0.0.0.0", m)).prefixlen
            except ValueError:
                raise ValueError(f"{m} is not a valid subnet mask")
    if prefix is None:
        raise ValueError("Enter a subnet mask (e.g. 255.255.255.192) or a prefix (e.g. /26)")
    if ip is not None and ip.version != 4:
        raise ValueError("IPv4 only")
    net = ipaddress.ip_network((str(ip), prefix), strict=False) if ip else \
        ipaddress.ip_network(("0.0.0.0", prefix))
    size = net.num_addresses
    cls = scope = "-"
    if ip is not None:
        cls = "A" if ip.packed[0] < 128 else "B" if ip.packed[0] < 192 else \
              "C" if ip.packed[0] < 224 else "D (multicast)" if ip.packed[0] < 240 else "E (reserved)"
        scope = "Private" if ip.is_private else "Public" if ip.is_global else "Special/reserved"
    return dict(ip=str(ip) if ip else "-", prefix=prefix, mask=str(net.netmask),
        wildcard=str(net.hostmask),
        network=str(net.network_address) if ip else "-",
        broadcast=str(net.broadcast_address) if ip else "-",
        first=str(net.network_address+1) if ip and size > 2 else "-",
        last=str(net.broadcast_address-1) if ip and size > 2 else "-",
        total=size, usable=max(size-2, 0), cls=cls, scope=scope,
        host_bits=32-prefix,
        borrowed=prefix-24 if prefix >= 24 else "-",
        subnets24=2**(prefix-24) if prefix >= 24 else "-",
        mask_last=net.netmask.packed[3],
        binary=".".join(f"{b:08b}" for b in (ip.packed if ip else net.netmask.packed)))

def make_question(rng=random):
    kind = rng.choice(["network","broadcast","usable","mask","size"])
    prefix = rng.choice([24,25,26,27,28,29,30])
    base = ipaddress.ip_network(f"192.168.{rng.randint(0,50)}.0/24")
    subs = list(base.subnets(new_prefix=prefix))
    net = rng.choice(subs)
    host_ip = net.network_address + rng.randint(1, max(1, net.num_addresses-2))
    q = {"network":(f"What is the network address of {host_ip}/{prefix}?", str(net.network_address)),
         "broadcast":(f"What is the broadcast address of {host_ip}/{prefix}?", str(net.broadcast_address)),
         "usable":(f"How many usable hosts in a /{prefix} subnet?", str(net.num_addresses-2)),
         "mask":(f"What is the subnet mask for /{prefix}?", str(net.netmask)),
         "size":(f"What is the block size of a /{prefix} subnet?", str(net.num_addresses))}[kind]
    return q

# ---------- full problems / self-test ----------
PROBLEM_FIELDS=[("hosts","Hosts"),("valid_hosts","Valid hosts"),
    ("network","Network"),("prefix","Prefix"),("mask","Subnet mask"),
    ("gateway","Gateway / First usable"),("last","Last usable"),
    ("broadcast","Broadcast"),("wasted","Wasted")]

def generate_problem(difficulty="Medium", rng=None):
    """Generate a complete VLSM problem with every requirement stated.

    Requirements are deliberately presented out of allocation order so the
    learner must apply the largest-first rule.  The returned allocation is
    the checked answer key (largest first).
    """
    rng=rng or random
    difficulty=difficulty.capitalize()
    names=["Sales","IT","HR","Management","Guest Wi-Fi","Servers","Printers/IoT",
           "Finance","Support","Engineering","Operations","WAN Link"]
    if difficulty=="Easy":
        ranges=[(40,60),(18,30),(8,14)]
        scenario="A small company is opening one office and needs a separate subnet for each department."
    elif difficulty=="Hard":
        ranges=[(90,120),(45,60),(25,30),(10,14),(4,6),(2,2)]
        scenario="Fit every department and the WAN link into the base network. There is very little spare space."
    else:
        difficulty="Medium"
        ranges=[(45,60),(25,30),(15,20),(9,14),(3,6)]
        scenario="A company needs one subnet per department, sized to the number of hosts in each."
    chosen=rng.sample(names,len(ranges))
    # WAN, when present, is always the 2-host requirement.
    if difficulty=="Hard":
        chosen[-1]="WAN Link"
        pool=[n for n in names if n!="WAN Link"]
        chosen[:-1]=rng.sample(pool,len(ranges)-1)
    requirements=[(name,rng.randint(lo,hi)) for name,(lo,hi) in zip(chosen,ranges)]
    # Present out of order (but never accidentally already largest-first).
    presented=requirements[:]
    for _ in range(20):
        rng.shuffle(presented)
        if [h for _,h in presented]!=sorted((h for _,h in presented),reverse=True):
            break
    base=f"192.168.{rng.randint(1,250)}.0/24"
    allocation=allocate_vlsm(base,presented)
    return dict(difficulty=difficulty,base=base,scenario=scenario,
                requirements=presented,allocation=allocation)

def expected_answer(field, alloc):
    return {"hosts":alloc["hosts"],"valid_hosts":alloc["usable"],
            "network":alloc["network"],"prefix":alloc["prefix"],
            "mask":alloc["mask"],"gateway":alloc["first"],
            "last":alloc["last"],"broadcast":alloc["broadcast"],
            "wasted":alloc["wasted"]}[field]

def answer_is_correct(field, value, alloc):
    """Accept sensible equivalent formats (e.g. 26, /26, or the mask)."""
    text=str(value).strip().replace(" ","")
    if not text:
        return False
    expected=expected_answer(field,alloc)
    if field in ("hosts","valid_hosts","wasted"):
        try: return int(text)==int(expected)
        except ValueError: return False
    if field=="prefix":
        if text.startswith("/"): text=text[1:]
        if text==str(expected): return True
        return text==alloc["mask"]  # mask is an equivalent answer
    if field=="mask":
        if text==str(expected): return True
        t=text[1:] if text.startswith("/") else text
        return t==str(alloc["prefix"])
    # IP fields: full dotted-quad, compared numerically (leading zeros ok).
    try:
        return ipaddress.ip_address(text)==ipaddress.ip_address(str(expected))
    except ValueError:
        return False

def build_solution(problem):
    base=ipaddress.ip_network(problem["base"],strict=False)
    lines=[f'Step 1: Sort largest first: '+
           "  >  ".join(f'{a["name"]} ({a["hosts"]})' for a in problem["allocation"]),
           "Step 2: For each department: block size = smallest power of two that fits hosts + 2",
           "         (network + broadcast). Prefix = 32 - log2(size). Valid hosts = size - 2.",
           "Step 3: Each subnet starts right after the previous broadcast address.", ""]
    for i,a in enumerate(problem["allocation"],1):
        lines.append(
            f'{i}. {a["name"]}: {a["hosts"]} hosts -> need {a["hosts"]+2} addresses -> '
            f'size {a["size"]} -> /{a["prefix"]} (mask {a["mask"]}), valid hosts {a["usable"]}.')
        lines.append(
            f'   Network {a["network"]} | Gateway/First usable {a["first"]} | '
            f'Last usable {a["last"]} | Broadcast {a["broadcast"]} | '
            f'Wasted {a["usable"]} - {a["hosts"]} = {a["wasted"]}.')
    used=sum(a["size"] for a in problem["allocation"])
    lines += ["", f'Total allocated: {used} of {base.num_addresses} addresses; '
                  f'{base.num_addresses-used} remain free for future growth.']
    return "\n".join(lines)


def write_pdf(path, title, lines):
    def esc(s): return s.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
    content = ["BT /F1 16 Tf 50 790 Td (%s) Tj ET" % esc(title)]
    y = 760
    for ln in lines[:48]:
        content.append("BT /F1 10 Tf 50 %d Td (%s) Tj ET" % (y, esc(ln[:110]))); y -= 15
    stream = "\n".join(content).encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n"); offs=[]
    for i,o in enumerate(objs,1):
        offs.append(len(out)); out += b"%d 0 obj\n%s\nendobj\n" % (i,o)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs)+1)
    for o in offs: out += b"%010d 00000 n \n" % o
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs)+1, xref)
    open(path,"wb").write(out)

# ---------- GUI (redesigned: light, soft, modern) ----------
BG="#EDF1F7"; CARD="#FFFFFF"; INK="#16233B"; MUTED="#6B7A90"; LINE="#DEE6F0"
NAVY="#10233F"; NAVY2="#1B3357"; TEAL="#0E9F8A"; VIOLET="#6C6CE5"; SKY="#3E9BE9"
AMBER="#E9A23B"; CORAL="#EE6C7A"; GREEN="#2FA36B"; SOFT="#F4F7FC"
PALETTE=[TEAL,SKY,AMBER,VIOLET,CORAL,"#38B2A8","#E58BB1","#8A9BB5"]
OFFICE = [("Management",20),("IT Department",14),("Sales",50),("HR",10),
          ("Servers",6),("Guest Wi-Fi",28),("Printers/IoT",8),("WAN Link",2)]

def _font():
    import tkinter.font as tkfont
    fams=set(tkfont.families())
    for f in ("Segoe UI","Inter","Noto Sans","DejaVu Sans"):
        if f in fams: return f
    return "TkDefaultFont"
FONT=None  # resolved after root exists

def rr(c,x1,y1,x2,y2,r,**kw):
    pts=[x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1]
    return c.create_polygon(pts,smooth=True,**kw)

class Pill(tk.Canvas):
    def __init__(self,p,text,cmd,bg=TEAL,fg="white",w=None,fs=10,bold=True):
        self.text=text; self.cmd=cmd; self.bg=bg; self.fg=fg; self.fs=fs; self.bold=bold
        width=w or max(118,int(len(text)*7.6)+36)
        super().__init__(p,width=width,height=40,bg=p.cget("bg"),highlightthickness=0,cursor="hand2")
        self._draw(bg)
        self.bind("<Button-1>",lambda e:cmd())
        self.bind("<Enter>",lambda e:self._draw(self._shade(18)))
        self.bind("<Leave>",lambda e:self._draw(self.bg))
    def set_text(self,t):
        self.text=t; self._draw(self.bg)
    def _shade(self,d):
        h=self.bg.lstrip("#"); r,g,b=(int(h[i:i+2],16) for i in (0,2,4))
        return "#%02x%02x%02x"%tuple(max(0,min(255,v+d)) for v in (r,g,b))
    def _draw(self,bg):
        self.delete("all"); w=int(self.cget("width"))
        rr(self,1,1,w-1,39,19,fill=bg,outline="")
        self.create_text(w/2,20,text=self.text,fill=self.fg,
                         font=(FONT,self.fs,"bold" if self.bold else "normal"))

class App(tk.Tk):
    def __init__(self,demo=False):
        global FONT
        super().__init__(); FONT=_font()
        self.title("Smart VLSM Planner"); self.geometry("1440x900")
        self.minsize(1180,760); self.configure(bg=BG); self.demo=demo
        self.alloc=[]; self.alloc_base=""; self.topology_source="example"; self.topology_note=""
        self.flow_on=True; self.flow_phase=0.0; self.flow_paths=[]; self._flow_job=None; self.score=0; self.asked=0; self.streak=0; self.answer=None
        self.current_question=""; self.history=[]; self.answered=False
        self.problem=None; self.problem_entries={}; self.problem_difficulty="Medium"; self.problem_diff_btns={}
        st=ttk.Style(self); st.theme_use("clam")
        st.configure("Treeview",background=CARD,fieldbackground=CARD,foreground=INK,
                     rowheight=25,font=(FONT,10),borderwidth=0)
        st.configure("Treeview.Heading",background=SOFT,foreground=MUTED,
                     font=(FONT,9,"bold"),borderwidth=0,padding=(6,8))
        st.map("Treeview",background=[("selected","#E2F3F0")],foreground=[("selected",INK)])
        self._build(); self.load_office(); self.new_question(); self.analyze(); self.new_problem("Medium")
        if demo: self.after(900,self._tour,0)
    # ----- building blocks -----
    def card(self,p,**kw):
        f=tk.Frame(p,bg=CARD,highlightbackground=LINE,highlightthickness=1,**kw); return f
    def label(self,p,t,fs=10,color=INK,bold=False,bg=CARD,**kw):
        return tk.Label(p,text=t,bg=bg,fg=color,font=(FONT,fs,"bold" if bold else "normal"),**kw)
    def entry(self,p,var,w=22,fs=11):
        e=tk.Entry(p,textvariable=var,width=w,bg=SOFT,fg=INK,insertbackground=INK,
                   relief="flat",font=(FONT,fs),highlightbackground=LINE,highlightthickness=1)
        return e
    def head(self,p,title,sub):
        self.label(p,title,24,INK,True,BG).pack(anchor="w")
        self.label(p,sub,11,MUTED,False,BG).pack(anchor="w",pady=(3,16))
    # ----- shell -----
    def _build(self):
        side=tk.Frame(self,bg=NAVY,width=248); side.pack(side="left",fill="y"); side.pack_propagate(False)
        logo=tk.Canvas(side,width=210,height=64,bg=NAVY,highlightthickness=0)
        logo.pack(anchor="w",padx=20,pady=(24,6))
        rr(logo,0,4,46,50,13,fill=TEAL,outline="")
        logo.create_text(23,27,text="◈",fill="white",font=(FONT,19,"bold"))
        logo.create_text(58,18,anchor="w",text="NetPlan",fill="white",font=(FONT,17,"bold"))
        logo.create_text(58,40,anchor="w",text="Smart VLSM Planner",fill="#93A9C7",font=(FONT,9))
        self.label(side,"WORKSPACE",8,"#6E86A8",True,NAVY).pack(anchor="w",padx=24,pady=(20,8))
        main=tk.Frame(self,bg=BG); main.pack(side="right",fill="both",expand=True)
        self.pages={}; self.nav={}
        for key,icon,label in [("planner","▦","VLSM Planner"),("problems","✦","Problems / Self-Test"),
                               ("trainer","✎","Subnetting Trainer"),
                               ("analyzer","◎","IP Analyzer"),("office","⬡","Network Topology")]:
            c=tk.Canvas(side,width=208,height=46,bg=NAVY,highlightthickness=0,cursor="hand2")
            c.pack(padx=20,pady=3); c.bind("<Button-1>",lambda e,k=key:self.show(k))
            self.nav[key]=(c,icon,label); self.pages[key]=tk.Frame(main,bg=BG)
        foot=self.card(side); foot.configure(bg=NAVY2,highlightbackground=NAVY2)
        foot.pack(side="bottom",fill="x",padx=20,pady=22)
        self.label(foot,"CCNA study",10,"white",True,NAVY2).pack(anchor="w",padx=14,pady=(12,2))
        self.label(foot,"Subnetting and VLSM\npractice",9,"#93A9C7",False,NAVY2,justify="left").pack(anchor="w",padx=14,pady=(0,12))
        self._planner(self.pages["planner"]); self._problems(self.pages["problems"]); self._trainer(self.pages["trainer"])
        self._analyzer(self.pages["analyzer"]); self._office(self.pages["office"])
        self.show("planner")
    def _draw_nav(self):
        for key,(c,icon,label) in self.nav.items():
            c.delete("all"); active=(key==self.current)
            if active: rr(c,0,1,208,45,13,fill="white",outline="")
            fg=NAVY if active else "#C6D4E8"; ic=TEAL if active else "#7E97B8"
            c.create_text(20,23,text=icon,fill=ic,font=(FONT,13,"bold"))
            c.create_text(46,23,anchor="w",text=label,fill=fg,font=(FONT,10,"bold" if active else "normal"))
            if active: c.create_oval(194,19,202,27,fill=TEAL,outline="")
    def show(self,key):
        self.current=key
        for k,f in self.pages.items(): f.pack_forget()
        self.pages[key].pack(fill="both",expand=True,padx=30,pady=20)
        self._draw_nav()
        if key=="office":
            self.sync_topology()
            self.after(80,self.draw_office); self.after(140,self._flow_tick)
        if key=="planner": self.after(80,self.draw_chart)
    # ----- planner -----
    def _planner(self,p):
        top=tk.Frame(p,bg=BG); top.pack(fill="x")
        left=tk.Frame(top,bg=BG); left.pack(side="left")
        self.label(left,"VLSM Planner",24,INK,True,BG).pack(anchor="w")
        self.label(left,"Enter the departments. Largest subnet gets allocated first.",11,MUTED,False,BG).pack(anchor="w",pady=(3,0))
        btns=tk.Frame(top,bg=BG); btns.pack(side="right")
        Pill(btns,"Export CSV",self.export_csv,"white",INK,124).pack(side="left",padx=4)
        Pill(btns,"Export PDF",self.export_pdf,NAVY,"white",124).pack(side="left",padx=4)
        # stat cards
        stats=tk.Frame(p,bg=BG); stats.pack(fill="x",pady=(14,12))
        self.stat_vals=[]
        for i,(lab,sub,col) in enumerate([("Addresses allocated","of base network",TEAL),
                ("Still free","for future growth",SKY),("Subnets planned","departments",VIOLET),
                ("Efficiency","hosts vs. block size",AMBER)]):
            c=self.card(stats); c.pack(side="left",fill="both",expand=True,padx=(0 if i==0 else 12,0))
            bar=tk.Canvas(c,width=34,height=5,bg=CARD,highlightthickness=0); bar.pack(anchor="w",padx=16,pady=(11,6))
            rr(bar,0,0,34,5,2,fill=col,outline="")
            v=self.label(c,"—",18,INK,True); v.pack(anchor="w",padx=16)
            self.label(c,lab,10,MUTED,True).pack(anchor="w",padx=16,pady=(2,0))
            self.label(c,sub,9,MUTED).pack(anchor="w",padx=16,pady=(0,10))
            self.stat_vals.append(v)
        mid=tk.Frame(p,bg=BG); mid.pack(fill="x")
        inp=self.card(mid); inp.pack(side="left",fill="y")
        self.label(inp,"Plan inputs",13,INK,True).pack(anchor="w",padx=18,pady=(16,2))
        self.label(inp,"Base network",9,MUTED,True).pack(anchor="w",padx=18,pady=(10,4))
        self.base=tk.StringVar(value="192.168.10.0/24")
        self.entry(inp,self.base,26).pack(anchor="w",padx=18,ipady=7)
        self.label(inp,"Departments: name, hosts (one per line)",9,MUTED,True).pack(anchor="w",padx=18,pady=(14,4))
        self.reqs=tk.Text(inp,height=5,width=34,bg=SOFT,fg=INK,insertbackground=INK,relief="flat",
                          font=(FONT,11),highlightbackground=LINE,highlightthickness=1,padx=10,pady=8)
        self.reqs.pack(anchor="w",padx=18)
        Pill(inp,"Calculate VLSM  →",self.calculate,TEAL,"white",196).pack(anchor="w",padx=18,pady=12)
        chart_card=self.card(mid); chart_card.pack(side="left",fill="both",expand=True,padx=(14,0))
        self.label(chart_card,"Address space usage",13,INK,True).pack(anchor="w",padx=18,pady=(16,2))
        self.label(chart_card,"Block size per department, largest first",10,MUTED).pack(anchor="w",padx=18)
        self.chart=tk.Canvas(chart_card,bg=CARD,highlightthickness=0,height=176)
        self.chart.pack(fill="both",expand=True,padx=10,pady=8)
        tbl=self.card(p); tbl.pack(fill="both",expand=True,pady=(14,0))
        self.label(tbl,"Allocation plan",13,INK,True).pack(anchor="w",padx=18,pady=(14,8))
        cols=("Department","Hosts","Network","Prefix","Subnet mask","Usable range","Broadcast","Wasted")
        self.tree=ttk.Treeview(tbl,columns=cols,show="headings",height=8)
        widths={"Department":170,"Hosts":70,"Network":150,"Prefix":76,"Subnet mask":150,
                "Usable range":250,"Broadcast":150,"Wasted":80}
        for c in cols:
            self.tree.heading(c,text=c.upper())
            self.tree.column(c,width=widths[c],anchor="w" if c=="Department" else "center")
        self.tree.tag_configure("odd",background=SOFT)
        self.tree.pack(fill="both",expand=True,padx=14,pady=(0,6))
        self.status=self.label(tbl,"",10,TEAL,True); self.status.pack(anchor="w",padx=18,pady=(0,12))
    def parse_reqs(self):
        out=[]
        for ln in self.reqs.get("1.0","end").strip().splitlines():
            if not ln.strip(): continue
            name,hosts=ln.rsplit(",",1); out.append((name.strip(),int(hosts)))
        return out
    def calculate(self,source="planner"):
        try: alloc=allocate_vlsm(self.base.get(),self.parse_reqs())
        except Exception as e: messagebox.showerror("VLSM",str(e)); return False
        self._apply_allocation(alloc,self.base.get(),source)
        return True
    def _apply_allocation(self,alloc,base_text,source):
        self.alloc=alloc
        self.alloc_base=str(ipaddress.ip_network(base_text,strict=False))
        self.topology_source=source; self.topology_note=""
        for i in self.tree.get_children(): self.tree.delete(i)
        for n,a in enumerate(self.alloc):
            self.tree.insert("","end",tags=("odd",) if n%2 else (),values=(
                a["name"],a["hosts"],a["network"],"/"+str(a["prefix"]),a["mask"],
                f'{a["first"]}  –  {a["last"]}',a["broadcast"],a["wasted"]))
        total=sum(a["size"] for a in self.alloc); hosts=sum(a["hosts"] for a in self.alloc)
        base=ipaddress.ip_network(self.alloc_base)
        vals=[f"{total} / {base.num_addresses}",str(base.num_addresses-total),
              str(len(self.alloc)),f"{100*hosts/total:.0f}%" if total else "—"]
        for v,t in zip(self.stat_vals,vals): v.configure(text=t)
        self.status.configure(text=f"✓  Allocated {total} of {base.num_addresses} addresses "
            f"({100*total/base.num_addresses:.0f}% used)  •  {base.num_addresses-total} still free")
        self._update_topology_subtitle()
        self.after(60,self.draw_chart)
        if getattr(self,"current","")=="office": self.after(60,self.draw_office)
    def sync_topology(self):
        """Topology always reflects the planner inputs: recalculate from
        whatever is typed there now, even if Calculate was not pressed.
        Invalid inputs keep the last good plan, with a visible note."""
        try:
            reqs=self.parse_reqs()
            if not reqs: raise ValueError("no departments entered in the planner")
            alloc=allocate_vlsm(self.base.get(),reqs)
        except Exception as e:
            self.topology_note=f"Planner inputs need fixing ({e}); showing the last calculated plan."
            self._update_topology_subtitle(); return
        is_example=(str(ipaddress.ip_network(self.base.get(),strict=False))=="192.168.10.0/24"
                    and reqs==OFFICE and self.topology_source=="example")
        self._apply_allocation(alloc,self.base.get(),
                               "example" if is_example else "planner")
    def _update_topology_subtitle(self):
        if not hasattr(self,"topology_sub"): return
        if self.topology_note:
            self.topology_sub.configure(text=self.topology_note,fg=CORAL); return
        if self.topology_source=="example":
            text=(f"EXAMPLE — office plan on {self.alloc_base}. "
                  "Edit the planner and this drawing follows.")
        else:
            text=(f"From your VLSM Planner — {self.alloc_base}, "
                  f"{len(self.alloc)} subnets. Each link shows its subnet and gateway.")
        self.topology_sub.configure(text=text,fg=MUTED)
    def draw_chart(self):
        c=self.chart; c.delete("all"); w=c.winfo_width()
        if w<200 or not self.alloc: return
        maxsize=max(a["size"] for a in self.alloc); y=8
        for i,a in enumerate(self.alloc):
            bw=max(26,(w-400)*a["size"]/maxsize)
            c.create_text(12,y+8,anchor="w",text=a["name"],fill=INK,font=(FONT,10))
            rr(c,158,y,158+bw,y+17,8,fill=PALETTE[i%len(PALETTE)],outline="")
            c.create_text(168+bw,y+8,anchor="w",fill=MUTED,font=(FONT,10),
                          text=f'{a["network"]}/{a["prefix"]} · {a["size"]} addresses')
            y+=21
    def export_csv(self):
        if not self.alloc: self.calculate()
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if not path: return
        with open(path,"w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(self.alloc[0])); w.writeheader(); w.writerows(self.alloc)
        self.status.configure(text="✓  Saved "+os.path.basename(path))
    def export_pdf(self):
        if not self.alloc: self.calculate()
        path=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("PDF","*.pdf")])
        if not path: return
        lines=[f'Base network: {self.base.get()}','']+[
            f'{a["name"]}: {a["network"]}/{a["prefix"]} mask {a["mask"]} usable {a["first"]}-{a["last"]} broadcast {a["broadcast"]}'
            for a in self.alloc]
        write_pdf(path,"Smart VLSM Planner: Allocation",lines)
        self.status.configure(text="✓  Saved "+os.path.basename(path))

    # ----- problems / self-test -----
    def _problems(self,p):
        top=tk.Frame(p,bg=BG); top.pack(fill="x")
        left=tk.Frame(top,bg=BG); left.pack(side="left")
        self.label(left,"Problems / Self-Test",24,INK,True,BG).pack(anchor="w")
        self.label(left,"Full VLSM problems. Fill in every field, then check your answers.",
                   11,MUTED,False,BG).pack(anchor="w",pady=(3,0))
        btns=tk.Frame(top,bg=BG); btns.pack(side="right")
        for diff in ("Easy","Medium","Hard"):
            b=Pill(btns,diff,lambda d=diff:self.new_problem(d),"white",INK,86,9)
            b.pack(side="left",padx=3); self.problem_diff_btns[diff]=b
        Pill(btns,"New problem  ↻",lambda:self.new_problem(self.problem_difficulty),
             TEAL,"white",150).pack(side="left",padx=(8,0))
        # --- requirements card: ALL requirements, nothing hidden ---
        req=self.card(p); req.pack(fill="x",pady=(10,10))
        rtop=tk.Frame(req,bg=CARD); rtop.pack(fill="x",padx=20,pady=(10,0))
        self.label(rtop,"PROBLEM REQUIREMENTS",9,TEAL,True).pack(side="left")
        self.problem_meta=self.label(rtop,"",10,MUTED,True); self.problem_meta.pack(side="right")
        self.problem_scenario=self.label(req,"",12,INK,False,CARD,wraplength=1060,justify="left")
        self.problem_scenario.pack(anchor="w",padx=20,pady=(4,1))
        self.problem_base=self.label(req,"",15,NAVY,True); self.problem_base.pack(anchor="w",padx=20,pady=(1,6))
        self.problem_chips=tk.Frame(req,bg=CARD); self.problem_chips.pack(fill="x",padx=20)
        self.label(req,"For each department, calculate:  hosts  •  valid hosts (usable)  •  "
                       "network address  •  prefix  •  subnet mask  •  gateway (= first usable)  •  "
                       "last usable  •  broadcast  •  wasted addresses.   "
                       "Allocate largest-first; subnets must not overlap.",
                   10,MUTED,False,CARD,wraplength=1060,justify="left").pack(anchor="w",padx=20,pady=(8,10))
        # --- answers grid ---
        ans=self.card(p); ans.pack(fill="x")
        ahead=tk.Frame(ans,bg=CARD); ahead.pack(fill="x",padx=20,pady=(10,6))
        self.label(ahead,"Your answers",13,INK,True).pack(side="left")
        self.label(ahead,"Full IP addresses · prefix as 26 or /26",9,MUTED).pack(side="right")
        self.problem_grid=tk.Frame(ans,bg=CARD); self.problem_grid.pack(fill="x",padx=14,pady=(0,8))
        # --- actions + score ---
        act=tk.Frame(p,bg=BG); act.pack(fill="x",pady=8)
        Pill(act,"Check all answers  ✓",self.check_problem,TEAL,"white",196).pack(side="left")
        Pill(act,"Show solution",self.show_solution,NAVY,"white",150).pack(side="left",padx=8)
        Pill(act,"Clear answers",self.clear_problem,"white",INK,140).pack(side="left")
        self.problem_score=self.label(act,"",12,INK,True,BG); self.problem_score.pack(side="right")
        # --- step-by-step solution ---
        sol=self.card(p); sol.pack(fill="both",expand=True)
        self.label(sol,"Step-by-step solution",13,INK,True).pack(anchor="w",padx=20,pady=(10,6))
        wrap=tk.Frame(sol,bg=CARD); wrap.pack(fill="both",expand=True,padx=14,pady=(0,10))
        self.solution_text=tk.Text(wrap,height=4,bg=SOFT,fg=INK,relief="flat",wrap="word",
            font=(FONT,10),highlightbackground=LINE,highlightthickness=1,padx=12,pady=10)
        sb=ttk.Scrollbar(wrap,orient="vertical",command=self.solution_text.yview)
        self.solution_text.configure(yscrollcommand=sb.set)
        self.solution_text.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y")
        self._set_solution("Solve the problem above, press “Check all answers”, "
                           "then “Show solution” to compare with the full working.")
    def _set_solution(self,text):
        self.solution_text.configure(state="normal")
        self.solution_text.delete("1.0","end"); self.solution_text.insert("1.0",text)
        self.solution_text.configure(state="disabled")
    def _paint_diff_btns(self):
        for diff,b in self.problem_diff_btns.items():
            active=(diff==self.problem_difficulty)
            b.bg=TEAL if active else "white"; b.fg="white" if active else INK
            b._draw(b.bg)
    def new_problem(self,difficulty="Medium"):
        self.problem_difficulty=difficulty
        self.problem=generate_problem(difficulty)
        self._paint_diff_btns()
        pr=self.problem
        total_hosts=sum(h for _,h in pr["requirements"])
        self.problem_meta.configure(text=f'{difficulty}  •  {len(pr["requirements"])} departments  •  {total_hosts} hosts required')
        self.problem_scenario.configure(text=pr["scenario"])
        self.problem_base.configure(text=f'Base network:  {pr["base"]}')
        for w in self.problem_chips.winfo_children(): w.destroy()
        chip_texts=[f"{n}: {h} hosts" for n,h in pr["requirements"]]
        wrap_chips=sum(40+len(t)*6.4 for t in chip_texts)>1040
        for i,(name,hosts) in enumerate(pr["requirements"]):
            chip=tk.Frame(self.problem_chips,bg=SOFT,highlightbackground=LINE,highlightthickness=1)
            if wrap_chips: chip.grid(row=i//3,column=i%3,sticky="w",padx=(0,6),pady=2)
            else: chip.pack(side="left",padx=(0,6),pady=2)
            dot=tk.Canvas(chip,width=12,height=12,bg=SOFT,highlightthickness=0)
            dot.pack(side="left",padx=(8,3),pady=7)
            dot.create_oval(2,2,10,10,fill=PALETTE[i%len(PALETTE)],outline="")
            self.label(chip,f"{name}: {hosts} hosts",9,INK,True,SOFT).pack(side="left",padx=(0,9),pady=7)
        # rebuild answer grid
        for w in self.problem_grid.winfo_children(): w.destroy()
        self.problem_entries={}
        widths=[124,50,64,130,56,130,142,130,130,60]
        header=["Department"]+[lab for _,lab in PROBLEM_FIELDS]
        hrow=tk.Frame(self.problem_grid,bg=CARD); hrow.pack(fill="x",pady=(0,4))
        for j,(h,w) in enumerate(zip(header,widths)):
            lab=self.label(hrow,h.upper(),8,MUTED,True,CARD,wraplength=w-6,justify="center")
            lab.grid(row=0,column=j,sticky="ew",padx=3)
            hrow.columnconfigure(j,minsize=w)
        charw={"hosts":6,"valid_hosts":7,"network":16,"prefix":6,"mask":16,
               "gateway":16,"last":16,"broadcast":16,"wasted":7}
        for i,(name,hosts) in enumerate(pr["requirements"]):
            rowbg=SOFT if i%2 else CARD
            row=tk.Frame(self.problem_grid,bg=rowbg); row.pack(fill="x",pady=1)
            self.label(row,name,10,INK,True,rowbg,wraplength=124,justify="left").grid(
                row=0,column=0,sticky="w",padx=(8,3),pady=3)
            row.columnconfigure(0,minsize=widths[0])
            for j,(field,_) in enumerate(PROBLEM_FIELDS,1):
                var=tk.StringVar(); self.problem_entries[(name,field)]=var
                e=self.entry(row,var,charw[field],10)
                e.grid(row=0,column=j,sticky="ew",padx=3,pady=3,ipady=4)
                row.columnconfigure(j,minsize=widths[j])
        self.problem_score.configure(text="")
        self._set_solution("Solve the problem above, press “Check all answers”, "
                           "then “Show solution” to compare with the full working.")
    def check_problem(self):
        if not self.problem: return
        by_name={a["name"]:a for a in self.problem["allocation"]}
        correct=total=0
        for (name,field),var in self.problem_entries.items():
            ok=answer_is_correct(field,var.get(),by_name[name])
            total+=1; correct+=ok
            # find the entry widget through its variable trace-free lookup:
            for row in self.problem_grid.winfo_children()[1:]:
                for w in row.winfo_children():
                    if isinstance(w,tk.Entry) and str(w.cget("textvariable"))==str(var):
                        w.configure(bg="#E3F4EC" if ok else "#FDE8EA",
                                    highlightbackground=GREEN if ok else CORAL,
                                    highlightthickness=2)
        pct=100*correct/total if total else 0
        verdict=("Perfect! 🎉" if correct==total else
                 "Check the red fields." if pct>=80 else
                 "Check the red fields." if pct>=50 else
                 "Compare with the solution below.")
        self.problem_score.configure(
            text=f"Score {correct}/{total} ({pct:.0f}%)  •  {verdict}",
            fg=GREEN if correct==total else INK)
    def clear_problem(self):
        for var in self.problem_entries.values(): var.set("")
        for row in self.problem_grid.winfo_children()[1:]:
            for w in row.winfo_children():
                if isinstance(w,tk.Entry):
                    w.configure(bg=SOFT,highlightbackground=LINE,highlightthickness=1)
        self.problem_score.configure(text="")
    def show_solution(self):
        if self.problem: self._set_solution(build_solution(self.problem))
    # ----- trainer -----
    def _trainer(self,p):
        self.head(p,"Subnetting Trainer","One question at a time.")
        card=self.card(p); card.pack(fill="x")
        self.q_label=self.label(card,"",21,INK,True,wraplength=980,justify="left")
        self.q_label.pack(anchor="w",padx=30,pady=(24,18))
        row=tk.Frame(card,bg=CARD); row.pack(anchor="w",padx=30,pady=(0,14))
        self.q_entry_var=tk.StringVar()
        e=self.entry(row,self.q_entry_var,34,14); e.pack(side="left",ipady=9)
        e.bind("<Return>",lambda ev:self.check())
        Pill(row,"Check answer",self.check,TEAL,"white",164).pack(side="left",padx=12)
        Pill(row,"Next question",self.new_question,SOFT,INK,164).pack(side="left")
        self.feedback=self.label(card,"",14,GREEN,True)
        self.feedback.pack(anchor="w",padx=30,pady=(0,20))
        chips=tk.Frame(p,bg=BG); chips.pack(fill="x",pady=12)
        self.score_label=None
        for i,(lab,col) in enumerate([("Score",TEAL),("Streak",AMBER)]):
            c=self.card(chips); c.pack(side="left",fill="x",expand=True,padx=(0 if i==0 else 16,0))
            v=self.label(c,"0",22,INK,True); v.pack(anchor="w",padx=22,pady=(12,0))
            self.label(c,lab,10,MUTED,True).pack(anchor="w",padx=22,pady=(2,12))
            if i==0: self.score_val=v
            else: self.streak_val=v
        # --- history: every question tried, with the correction ---
        hist=self.card(p); hist.pack(fill="both",expand=True)
        self.label(hist,"History",12,INK,True).pack(anchor="w",padx=20,pady=(12,8))
        cols=("num","question","yours","correct","result")
        self.history_tree=ttk.Treeview(hist,columns=cols,show="headings",height=8)
        for col,title,w,anchor in [("num","#",40,"center"),("question","Question",520,"w"),
                ("yours","Your answer",180,"w"),("correct","Correct answer",180,"w"),
                ("result","Result",120,"center")]:
            self.history_tree.heading(col,text=title)
            self.history_tree.column(col,width=w,anchor=anchor,stretch=(col=="question"))
        self.history_tree.tag_configure("ok",foreground=GREEN)
        self.history_tree.tag_configure("bad",foreground=CORAL)
        self.history_tree.pack(fill="both",expand=True,padx=14,pady=(0,12))
        # Formulas stay hidden until asked for, so the trainer can be used
        # as a real test first.
        self.formulas_shown=False
        toggle_row=tk.Frame(p,bg=BG); toggle_row.pack(fill="x",pady=(12,0))
        self.formulas_btn=Pill(toggle_row,"Show formulas",self.toggle_formulas,SOFT,INK,164)
        self.formulas_btn.pack(side="left")
        self.formula_strip=self.card(p)
        self.formula_strip.configure(bg="#FFF7E8",highlightbackground="#F3DFB8")
        self.label(self.formula_strip,
                   "Size = 2^(32 − Prefix)      Size = 256 − Mask last octet      "
                   "Usable = Size − 2      Mask last octet = 256 − Size\n"
                   "VLSM: sort largest first  •  Need = hosts + 2  •  "
                   "Size = smallest power of 2 ≥ hosts + 2\n"
                   "Prefix = 32 − log2(Size)  •  Next network = current network + Size  •  "
                   "Wasted = Usable − hosts",
                   10,"#8A6116",True,"#FFF7E8",justify="center").pack(padx=14,pady=8)
    def toggle_formulas(self):
        self.formulas_shown=not self.formulas_shown
        if self.formulas_shown:
            self.formula_strip.pack(fill="x",pady=(10,0))
            self.formulas_btn.set_text("Hide formulas")
        else:
            self.formula_strip.pack_forget()
            self.formulas_btn.set_text("Show formulas")
    def new_question(self):
        q,self.answer=make_question(); self.current_question=q; self.answered=False
        self.q_label.configure(text=q)
        self.q_entry_var.set(""); self.feedback.configure(text="")
    def check(self):
        if self.answered or self.answer is None: return
        self.answered=True; self.asked+=1
        yours=self.q_entry_var.get().strip()
        ok=(yours==self.answer)
        if ok:
            self.score+=1; self.streak+=1
            self.feedback.configure(text="✓  Correct.",fg=GREEN)
        else:
            self.streak=0
            self.feedback.configure(text=f"✗  Not quite. Correct answer: {self.answer}",fg=CORAL)
        self.history.append((self.current_question,yours or "—",self.answer,ok))
        item=self.history_tree.insert("","end",values=(self.asked,self.current_question,
            yours or "—",self.answer,"✓ Correct" if ok else "✗ Wrong"),
            tags=("ok" if ok else "bad",))
        self.history_tree.see(item)
        self.score_val.configure(text=f"{self.score} / {self.asked}")
        self.streak_val.configure(text=str(self.streak))
    # ----- analyzer -----
    def _analyzer(self,p):
        self.head(p,"IP Analyzer — Check Your Own",
                  "Type your own IP and mask (or prefix), then press Check.")
        card=self.card(p); card.pack(fill="x")
        self.label(card,"MANUAL CHECK",8,TEAL,True).pack(anchor="w",padx=24,pady=(16,2))
        row=tk.Frame(card,bg=CARD); row.pack(anchor="w",padx=24,pady=(0,6))
        self.label(row,"IP address (optional)",10,MUTED,True).pack(side="left",padx=(0,10))
        self.ip_var=tk.StringVar(value="192.168.10.77")
        e=self.entry(row,self.ip_var,20,13); e.pack(side="left",ipady=9)
        e.bind("<Return>",lambda ev:self.analyze())
        self.label(row,"Subnet mask / prefix",10,MUTED,True).pack(side="left",padx=(18,10))
        self.mask_var=tk.StringVar(value="255.255.255.192")
        e2=self.entry(row,self.mask_var,20,13); e2.pack(side="left",ipady=9)
        e2.bind("<Return>",lambda ev:self.analyze())
        Pill(row,"Check  →",self.analyze,TEAL,"white",130).pack(side="left",padx=12)
        self.label(card,"Examples:  mask 255.255.255.192   •   prefix /26   •   "
                        "leave the IP empty to check the mask alone.",
                   10,MUTED,False).pack(anchor="w",padx=24,pady=(0,16))
        grid=tk.Frame(p,bg=BG); grid.pack(fill="x",pady=16)
        self.tiles={}
        fields=[("Prefix","prefix",TEAL),("Block size","total",SKY),
                ("Usable hosts","usable",SKY),("Subnets in a /24","subnets24",SKY),
                ("Subnet mask","mask",VIOLET),("Wildcard mask","wildcard",VIOLET),
                ("Mask last octet","mask_last",VIOLET),("Host bits","host_bits",VIOLET),
                ("Network address","network",TEAL),("First usable","first",GREEN),
                ("Last usable","last",GREEN),("Broadcast","broadcast",CORAL),
                ("IP address","ip",NAVY),("Borrowed bits (from /24)","borrowed",AMBER),
                ("Class","cls",AMBER),("Scope","scope",AMBER)]
        for i,(lab,k,col) in enumerate(fields):
            c=self.card(grid); c.grid(row=i//4,column=i%4,sticky="nsew",padx=7,pady=7)
            self.label(c,lab.upper(),8,MUTED,True).pack(anchor="w",padx=16,pady=(10,3))
            v=self.label(c,"—",15,col,True); v.pack(anchor="w",padx=16,pady=(0,10))
            self.tiles[k]=v
        for i in range(4): grid.columnconfigure(i,weight=1)
        bin_card=self.card(p); bin_card.pack(fill="x")
        self.label(bin_card,"BINARY (IP, OR MASK IF NO IP)",8,MUTED,True).pack(anchor="w",padx=18,pady=(12,4))
        self.binary_val=self.label(bin_card,"—",14,INK,True); self.binary_val.pack(anchor="w",padx=18,pady=(0,14))
    def analyze(self):
        try: d=analyze_ip(self.ip_var.get(),self.mask_var.get())
        except Exception as e: messagebox.showerror("IP Analyzer",str(e)); return
        for k,v in self.tiles.items():
            v.configure(text=("/"+str(d[k])) if k=="prefix" else str(d[k]))
        self.binary_val.configure(text=d["binary"])
    # ----- office -----
    def _office(self,p):
        top=tk.Frame(p,bg=BG); top.pack(fill="x")
        left=tk.Frame(top,bg=BG); left.pack(side="left")
        self.label(left,"Network Topology Diagram",24,INK,True,BG).pack(anchor="w")
        self.topology_sub=self.label(left,"Drawn from your VLSM Planner allocation.",
                   11,MUTED,False,BG)
        self.topology_sub.pack(anchor="w",pady=(3,0))
        btns=tk.Frame(top,bg=BG); btns.pack(side="right")
        self.flow_btn=Pill(btns,"Packet flow: On",self.toggle_flow,"white",INK,134,9)
        self.flow_btn.pack(side="left",padx=4)
        Pill(btns,"Load office example",lambda:self.load_office(stay=True),
             "white",INK,158,9).pack(side="left",padx=4)
        Pill(btns,"Open Planner  \u2192",lambda:self.show("planner"),TEAL,"white",138,9).pack(side="left",padx=4)
        card=self.card(p); card.pack(fill="both",expand=True,pady=(16,0))
        self.office_canvas=tk.Canvas(card,bg=CARD,highlightthickness=0)
        self.office_canvas.pack(fill="both",expand=True,padx=8,pady=8)
    def load_office(self,stay=False):
        self.base.set("192.168.10.0/24")
        self.reqs.delete("1.0","end")
        self.reqs.insert("1.0","\n".join(f"{n}, {h}" for n,h in OFFICE))
        self.calculate(source="example")
        if stay and getattr(self,"current","")=="office":
            self.after(60,self.draw_office)
    def toggle_flow(self):
        self.flow_on=not self.flow_on
        self.flow_btn.set_text("Packet flow: On" if self.flow_on else "Packet flow: Off")
        if self.flow_on: self._flow_tick()
        else: self.office_canvas.delete("packet")
    def _flow_tick(self):
        if self.current!="office" or not self.flow_on:
            self._flow_job=None; return
        self.flow_phase=(self.flow_phase+0.011)%1.0
        self._draw_packets()
        self._flow_job=self.after(55,self._flow_tick)
    def _draw_packets(self):
        c=self.office_canvas; c.delete("packet")
        for idx,(pts,col) in enumerate(self.flow_paths):
            for off in (0.0,0.5):
                t=(self.flow_phase+off+idx*0.07)%1.0
                u=t*2 if t<0.5 else (1-t)*2   # out to department, then back
                x,y=self._along(pts,u)
                c.create_oval(x-5,y-5,x+5,y+5,fill=col,outline="white",width=1.5,tags="packet")
    @staticmethod
    def _along(pts,u):
        segs=[((pts[i+1][0]-pts[i][0])**2+(pts[i+1][1]-pts[i][1])**2)**0.5 for i in range(len(pts)-1)]
        total=sum(segs); d=u*total
        for i,L in enumerate(segs):
            if d<=L or i==len(segs)-1:
                f=0 if L==0 else min(d/L,1)
                return (pts[i][0]+(pts[i+1][0]-pts[i][0])*f, pts[i][1]+(pts[i+1][1]-pts[i][1])*f)
            d-=L
        return pts[-1]
    def _device(self,c,cx,cy,kind,col,label):
        if kind=="server":
            for k in range(3):
                y=cy-16+k*13
                rr(c,cx-20,y,cx+20,y+10,3,fill=SOFT,outline=LINE)
                c.create_oval(cx-15,y+3,cx-11,y+7,fill=col,outline="")
                c.create_line(cx-6,y+5,cx+14,y+5,fill="#C9D6E6",width=2)
        elif kind=="printer":
            rr(c,cx-13,cy-18,cx+13,cy-4,3,fill="white",outline="#B9C8DC")
            rr(c,cx-21,cy-6,cx+21,cy+12,5,fill=SOFT,outline="#B9C8DC")
            c.create_oval(cx+12,cy-1,cx+17,cy+4,fill=col,outline="")
            rr(c,cx-12,cy+8,cx+12,cy+18,2,fill="white",outline="#B9C8DC")
        elif kind=="ap":
            c.create_oval(cx-4,cy+6,cx+4,cy+14,fill=col,outline="")
            for r in (10,17,24):
                c.create_arc(cx-r,cy+10-r,cx+r,cy+10+r,start=35,extent=110,style="arc",outline=col,width=2.5)
            c.create_line(cx,cy+14,cx,cy+20,fill="#B9C8DC",width=2)
        else:  # pc
            rr(c,cx-21,cy-16,cx+21,cy+10,5,fill=SOFT,outline="#B9C8DC")
            rr(c,cx-16,cy-11,cx+16,cy+5,3,fill="white",outline="")
            c.create_oval(cx-3,cy-6,cx+3,cy,fill=col,outline="")
            c.create_line(cx,cy+10,cx,cy+16,fill="#B9C8DC",width=3)
            c.create_line(cx-11,cy+17,cx+11,cy+17,fill="#B9C8DC",width=3)
        c.create_text(cx,cy+30,text=label,fill=MUTED,font=(FONT,8))
    def draw_office(self):
        """Draw the topology from the current planner allocation.

        Departments, subnets, gateways and host counts all come from
        self.alloc (kept in sync with the planner inputs by
        sync_topology/calculate). A department whose name contains
        "WAN" becomes the Internet link instead of a card. Layout
        adapts to the department count; beyond 12 cards the rest are
        summarised in one "+N more" card.
        """
        c=self.office_canvas; c.delete("all"); self.flow_paths=[]
        W,H=c.winfo_width(),c.winfo_height()
        if W<700:
            if getattr(self,"current","")=="office": self.after(150,self.draw_office)
            return
        for x in range(24,W,34):
            for y in range(24,H,34): c.create_oval(x,y,x+3,y+3,fill="#E4EBF4",outline="")
        alloc=self.alloc
        if not alloc:
            rr(c,W/2-300,H/2-60,W/2+300,H/2+60,18,fill="white",outline=LINE)
            c.create_text(W/2,H/2-18,text="No allocation yet",fill=INK,font=(FONT,15,"bold"))
            c.create_text(W/2,H/2+14,text="Enter departments in the VLSM Planner, "
                          "or load the office example.",fill=MUTED,font=(FONT,11))
            return
        base=ipaddress.ip_network(self.alloc_base) if self.alloc_base else None
        wan=next((a for a in alloc if "wan" in a["name"].lower()),None)
        depts=[a for a in alloc if a is not wan]
        hidden=[]
        if len(depts)>12:
            hidden=depts[11:]; depts=depts[:11]
        n=len(depts)+(1 if hidden else 0)
        cx=W/2
        # ---- adaptive grid ----
        cols=1 if n<=1 else 2 if n<=4 else 3 if n<=6 else 4
        rows=max(1,math.ceil(n/cols)) if n else 1
        gx,gy=22,34
        cw=min(300,(W-44-(cols-1)*gx)/cols)
        top_y,bottom=190,H-100
        ch=min(172,(bottom-top_y-(rows-1)*gy)/rows) if rows else 172
        ch=max(ch,96)
        grid_w=cols*cw+(cols-1)*gx; x0=(W-grid_w)/2
        def dept_xy(i):
            return x0+(i%cols)*(cw+gx), top_y+(i//cols)*(ch+gy)
        def trunc(text,limit):
            return text if len(text)<=limit else text[:max(1,limit-1)]+"…"
        # ---- links (drawn first, cards cover their ends) ----
        bus_y=154
        for i,a in enumerate(depts):
            x,y=dept_xy(i); mx=x+cw/2; col=PALETTE[i%len(PALETTE)]
            if i<cols:
                pts=[(cx,106),(cx,bus_y),(mx,bus_y),(mx,y+10)]
            else:
                route_x=(x0-18) if i%cols==0 else (x0+(i%cols)*(cw+gx)-gx/2)
                chan=y-gy/2
                pts=[(cx,106),(cx,bus_y),(route_x,bus_y),(route_x,chan),(mx,chan),(mx,y+10)]
            self.flow_paths.append((pts,col))
            c.create_line(*[v for pt in pts for v in pt],fill="#C4D3E6",width=2.5)
        # WAN / Internet link
        wan_pts=[(200,64),(cx-138,64)]
        self.flow_paths.append((wan_pts,"#8A9BB5"))
        c.create_line(*[v for pt in wan_pts for v in pt],fill="#C4D3E6",width=2.5)
        # ---- Internet / WAN cloud ----
        for (ox,oy,ow,oh) in [(38,34,86,52),(82,22,96,62),(128,36,80,50)]:
            c.create_oval(ox,oy,ox+ow,oy+oh,fill="#F4F8FD",outline="#C9D6E6",width=1.5)
        c.create_text(122,52,text="Internet",fill=INK,font=(FONT,12,"bold"))
        c.create_text(122,72,text="WAN",fill=MUTED,font=(FONT,9,"bold"))
        lx=min((200+cx-138)/2,258)
        if wan:
            wan_txt=f'WAN {wan["network"]}/{wan["prefix"]} · GW {wan["first"]}'
        else:
            wan_txt="Internet / WAN link"
        half=min(104,max(78,len(wan_txt)*3.1))
        rr(c,lx-half,80,lx+half,104,12,fill="white",outline=LINE)
        c.create_text(lx,92,text=wan_txt,fill=MUTED,font=(FONT,8,"bold"))
        # ---- Core Router ----
        rr(c,cx-138,24,cx+138,104,22,fill=NAVY,outline="")
        rr(c,cx-138,24,cx+138,66,22,fill=NAVY2,outline="")
        c.create_rectangle(cx-138,52,cx+138,68,fill=NAVY2,outline="")
        c.create_oval(cx-116,42,cx-76,82,fill=TEAL,outline="")
        c.create_text(cx-96,62,text="\u25c8",fill="white",font=(FONT,16,"bold"))
        c.create_text(cx-62,48,anchor="w",text="Core Router",fill="white",font=(FONT,15,"bold"))
        c.create_text(cx-62,72,anchor="w",text="Gateway for every subnet",fill="#9FB4D0",font=(FONT,10))
        src="EXAMPLE" if self.topology_source=="example" else "PLANNER"
        c.create_text(cx-62,90,anchor="w",text=f"{self.alloc_base} \u00b7 VLSM \u00b7 {src}",
                      fill="#7E97B8",font=(FONT,9))
        c.create_oval(cx-4,100,cx+4,108,fill=TEAL,outline="white",width=2)
        # how-to-read note (right of router)
        nx=W-268
        rr(c,nx,28,W-22,100,16,fill="#FFF7E8",outline="#F3DFB8")
        c.create_text(nx+16,46,anchor="w",text="How to read it",fill="#8A6116",font=(FONT,11,"bold"))
        c.create_text(nx+16,66,anchor="w",text="Each colour = one subnet",fill="#8A6116",font=(FONT,9))
        c.create_text(nx+16,84,anchor="w",text="Gateway = first usable IP",fill="#8A6116",font=(FONT,9))
        # ---- department clusters: switch + devices ----
        def kind_of(name):
            low=name.lower()
            if "guest" in low or "wi-fi" in low or "wifi" in low: return "ap","Access Point"
            if "print" in low: return "printer","Printer"
            if "server" in low: return "server","Server"
            return "pc","PC"
        for i,a in enumerate(depts):
            x,y=dept_xy(i); col=PALETTE[i%len(PALETTE)]
            rr(c,x+3,y+5,x+cw+3,y+ch+5,16,fill="#E7EDF5",outline="")
            rr(c,x,y,x+cw,y+ch,16,fill="white",outline=LINE,width=1)
            rr(c,x,y,x+cw,y+7,3,fill=col,outline="")
            c.create_rectangle(x,y+4,x+cw,y+8,fill=col,outline="")
            c.create_oval(x+16,y+16,x+28,y+28,fill=col,outline="")
            c.create_text(x+36,y+22,anchor="w",text=trunc(a["name"],int(cw/8.5)),
                          fill=INK,font=(FONT,12,"bold"))
            c.create_text(x+16,y+42,anchor="w",text=f'{a["network"]}/{a["prefix"]}',
                          fill=col,font=(FONT,12,"bold"))
            c.create_text(x+16,y+ch-12,anchor="w",text=f'Bcast {a["broadcast"]}',
                          fill=MUTED,font=(FONT,8))
            # switch + gateway/hosts
            rr(c,x+16,y+54,x+96,y+80,9,fill=NAVY,outline="")
            c.create_text(x+28,y+67,anchor="w",text="SW",fill="white",font=(FONT,9,"bold"))
            for k in range(4):
                px=x+56+k*10
                c.create_oval(px,y+64,px+6,y+70,fill=col if k<3 else "#44597A",outline="")
            gw_fs=9 if cw>=230 else 8
            c.create_text(x+104,y+61,anchor="w",text=f'GW {a["first"]}',
                          fill=INK,font=(FONT,gw_fs,"bold"))
            c.create_text(x+104,y+76,anchor="w",
                          text=f'{a["hosts"]} hosts \u00b7 {a["usable"]} usable',
                          fill=MUTED,font=(FONT,9))
            if ch>=152:  # room for devices under the switch
                kind,lab=kind_of(a["name"])
                dev_y=y+ch-58
                for k,frac in enumerate((0.19,0.5,0.81)):
                    dcx=x+cw*frac
                    c.create_line(x+56,y+80,dcx,dev_y-14,fill="#D5E0EE",width=1.5)
                    self._device(c,dcx,dev_y,kind,col,lab if k==1 and ch>=150 else "")
                if a["hosts"]>3:
                    c.create_text(x+cw-14,y+ch-12,anchor="e",text=f'+{a["hosts"]-3} more',
                                  fill=MUTED,font=(FONT,8,"bold"))
        if hidden:
            i=len(depts); x,y=dept_xy(i)
            rr(c,x,y,x+cw,y+ch,16,fill=SOFT,outline=LINE,width=1)
            c.create_text(x+cw/2,y+ch/2-16,text=f"+{len(hidden)} more departments",
                          fill=INK,font=(FONT,12,"bold"))
            c.create_text(x+cw/2,y+ch/2+8,text="See the Planner table for the full list",
                          fill=MUTED,font=(FONT,9))
            c.create_text(x+cw/2,y+ch/2+28,
                          text=trunc(", ".join(a["name"] for a in hidden),int(cw/6)),
                          fill=MUTED,font=(FONT,8))
        # ---- link labels (subnet + gateway on every router link) ----
        for i,a in enumerate(depts):
            x,y=dept_xy(i); mx=x+cw/2; ly=y-gy/2
            txt=f'{a["network"]}/{a["prefix"]} \u00b7 GW {a["first"]}'
            half=min(cw/2+16,max(86,len(txt)*3.3))
            rr(c,mx-half,ly-12,mx+half,ly+12,12,fill="white",outline=LINE)
            c.create_oval(mx-half+8,ly-4,mx-half+16,ly+4,fill=PALETTE[i%len(PALETTE)],outline="")
            c.create_text(mx+8,ly,text=txt,fill=INK,font=(FONT,9,"bold"))
        # ---- legend / explanation strip ----
        ly0=H-86
        rr(c,22,ly0,W-22,H-18,16,fill=SOFT,outline=LINE)
        steps=[("1","Core Router routes traffic","between subnets (gateway)"),
               ("2","Each switch connects devices","inside one department subnet"),
               ("3","Devices send outside traffic","to their gateway first")]
        colw=(W-300)/3
        for i,(n,t1,t2) in enumerate(steps):
            sx=44+i*colw
            c.create_oval(sx,ly0+18,sx+26,ly0+44,fill=TEAL,outline="")
            c.create_text(sx+13,ly0+31,text=n,fill="white",font=(FONT,11,"bold"))
            c.create_text(sx+36,ly0+24,anchor="w",text=t1,fill=INK,font=(FONT,10,"bold"))
            c.create_text(sx+36,ly0+42,anchor="w",text=t2,fill=MUTED,font=(FONT,9))
        used=sum(a["size"] for a in alloc)
        px=W-252
        c.create_oval(px,ly0+22,px+16,ly0+38,fill=TEAL,outline="white",width=2)
        c.create_text(px+26,ly0+24,anchor="w",text="Packet flow",fill=INK,font=(FONT,10,"bold"))
        if base:
            c.create_text(px+26,ly0+42,anchor="w",
                          text=f"{used}/{base.num_addresses} used \u00b7 {base.num_addresses-used} free",
                          fill=MUTED,font=(FONT,9))
        if self.flow_on: self._draw_packets()
    def _tour(self,step):
        steps=["office","planner","problems","trainer","analyzer","office"]
        if step<len(steps):
            self.show(steps[step])
            if steps[step]=="planner":
                # Demo-tour only: replace the office example with a
                # different plan, so the final topology proves it is
                # drawn from the planner, not a fixed picture.
                self.after(1000,self._demo_custom_plan)
            if steps[step]=="problems": self.after(1500,self._demo_problem_answers)
            if steps[step]=="trainer":
                self.after(700,self._demo_trainer_answer,8)
                # Reveal the hidden formulas briefly at the end.
                self.after(5700,lambda: None if self.formulas_shown else self.toggle_formulas())
            wait=4600 if steps[step]=='office' else 5200 if steps[step]=='problems' else 6400 if steps[step]=='trainer' else 3400 if steps[step]=='planner' else 2300
            self.after(wait,self._tour,step+1)
    def _demo_custom_plan(self):
        self.base.set("172.16.4.0/22")
        self.reqs.delete("1.0","end")
        self.reqs.insert("1.0","Engineering, 180\nSales, 95\nSupport, 40\n"
                               "HR, 17\nPrinters, 6\nWAN Link, 2")
        self.calculate()
    def _demo_problem_answers(self):
        # Demo-tour only: fill two rows correctly and one field wrong so the
        # per-field correction, score and solution are visible on video.
        if not self.problem: return
        by_name={a["name"]:a for a in self.problem["allocation"]}
        for i,(name,hosts) in enumerate(self.problem["requirements"][:2]):
            a=by_name[name]
            for field,_ in PROBLEM_FIELDS:
                self.problem_entries[(name,field)].set(str(expected_answer(field,a)))
        if len(self.problem["requirements"])>2:
            name=self.problem["requirements"][2][0]
            self.problem_entries[(name,"network")].set("192.168.0.0")
        self.check_problem(); self.show_solution()
    def _demo_trainer_answer(self,left=1):
        # Demo-tour only: answer 8 questions so the history fills up.
        # One answer (the 3rd) is wrong on purpose, to show the correction.
        if self.answer is None: return
        if left==6:  # 3rd of 8: a plausible wrong answer
            wrong=self.answer[:-1]+("0" if self.answer[-1]!="0" else "1")
            self.q_entry_var.set(wrong)
        else:
            self.q_entry_var.set(self.answer)
        self.check()
        if left>1:
            self.after(520,self.new_question)
            self.after(650,self._demo_trainer_answer,left-1)

if __name__=="__main__":
    import sys
    App(demo="--demo-tour" in sys.argv).mainloop()
